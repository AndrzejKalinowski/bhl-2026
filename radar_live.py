#!/usr/bin/env python3
"""Podglad radaru na zywo w przegladarce: http://<adres Pi>:8080

Zrodlo: mostek rtl_tcp (./radar_up.sh) albo nagranie z record.py odtwarzane w czasie
rzeczywistym (--file, w petli). Przetwarzanie: RadarDSP w blokach 0,1 s -> spektrogram
Dopplera (okno --win probek, domyslnie 128 = 0,26 s, krok 25 = 50 ms), energia po stronie
+ / -, amplituda |z| (oddech), stan toru (przeciek, dryf, PLL, clip). Strona dostaje dane
przez Server-Sent Events zaraz po kazdym bloku.

Opoznienie ~ blok (0,1 s) + pol okna (0,13 s) + obliczenia; okno 256 = lepsza rozdzielczosc
predkosci (ok. 0,1 m/s zamiast 0,2 m/s), ale +0,13 s opoznienia.

Mostek obsluguje jednego klienta naraz - gdy dziala podglad, record.py nie polaczy sie;
nagrywaj przyciskiem na stronie (zapis do recordings/ jak record.py).

Uzycie:  python3 radar_live.py [--gain 0]                       # na zywo
         python3 radar_live.py --file recordings/..._reka.npy   # odtwarzanie
"""
import argparse
import json
import os
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

from radar_dsp import RadarDSP
from rtltcp import RtlTcp

FD = 500.0                   # probkowanie po decymacji [S/s]
HOP = 25                     # krok spektrogramu: 50 ms
HERE = os.path.dirname(os.path.abspath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument("--file", default="", help="odtwarzanie nagrania .npy zamiast mostka")
ap.add_argument("--http", type=int, default=8080)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1234)
ap.add_argument("--tx", type=float, default=2483e6)
ap.add_argument("--offset", type=float, default=100e3)
ap.add_argument("--fs", type=float, default=250e3)
ap.add_argument("--gain", type=int, default=None, help="tylko do opisu nagran")
ap.add_argument("--fmax", type=float, default=60)
ap.add_argument("--fmin", type=float, default=4)
ap.add_argument("--block", type=float, default=0.1, help="dlugosc bloku przetwarzania [s]")
ap.add_argument("--win", type=int, default=128, help="okno spektrogramu [probki 500 S/s]")
ap.add_argument("--pll", type=float, default=5.0,
                help="pasmo PLL [Hz]: wiecej = mniej resztki przecieku, mniej = slabszy duch (lustro)")
a = ap.parse_args()
LAM = 3e8 / a.tx
WIN = a.win
NFFT = max(256, 2 * WIN)


class LiveSource:
    name = "na zywo (rtl_tcp)"

    def __init__(self):
        self.fs = a.fs
        self.B = int(a.block * self.fs)
        self.sdr = RtlTcp(a.host, a.port)
        self.sdr.set_sample_rate(int(self.fs))
        self.sdr.set_freq(int(a.tx - a.offset))
        self.sdr.flush(1.0)

    def read(self):
        u = self.sdr.read_u8(self.B)
        return RtlTcp.u8_to_iq(u), 100 * float(np.mean((u == 0) | (u == 255)))


class FileSource:
    def __init__(self, path):
        meta_path = path[:-4] + ".json"
        meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
        self.fs = meta.get("fs", a.fs)
        self.B = int(a.block * self.fs)
        self.x = np.load(path, mmap_mode="r")
        self.k, self.t_next = 0, time.time()
        self.name = "nagranie " + os.path.basename(path)

    def read(self):
        if (self.k + 1) * self.B > len(self.x):
            self.k = 0                                  # w petli
        blk = np.asarray(self.x[self.k * self.B:(self.k + 1) * self.B])
        self.k += 1
        self.t_next += self.B / self.fs                 # tempo czasu rzeczywistego
        time.sleep(max(0.0, self.t_next - time.time()))
        return blk, None


class Recorder:
    def __init__(self):
        self.lock, self.blocks, self.label, self.t0 = threading.Lock(), None, "", 0

    def start(self, label):
        with self.lock:
            self.blocks, self.label, self.t0 = [], label or "live", time.time()

    def add(self, x):
        with self.lock:
            if self.blocks is not None:
                self.blocks.append(x.copy())

    def stop(self, fs):
        with self.lock:
            blocks, self.blocks = self.blocks, None
        if not blocks:
            return None
        os.makedirs(os.path.join(HERE, "recordings"), exist_ok=True)
        base = os.path.join(HERE, "recordings",
                            time.strftime("%Y%m%d-%H%M%S", time.localtime(self.t0)) + "_" + self.label)
        x = np.concatenate(blocks)
        np.save(base + ".npy", x)
        json.dump(dict(label=self.label, fs=fs, tx=a.tx, offset=a.offset, rx_freq=a.tx - a.offset,
                       gain=a.gain, seconds=len(x) / fs, note="nagrane z radar_live.py",
                       start=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.t0))),
                  open(base + ".json", "w"), indent=1, ensure_ascii=False)
        return os.path.relpath(base + ".npy", HERE)

    @property
    def on(self):
        return self.blocks is not None


rec = Recorder()
subs, subs_lock = [], threading.Lock()
f_all = np.fft.fftshift(np.fft.fftfreq(NFFT, 1 / FD))
sel = np.abs(f_all) <= a.fmax
pos = (f_all >= a.fmin) & (f_all <= a.fmax)
neg = (f_all <= -a.fmin) & (f_all >= -a.fmax)
CONFIG = dict(type="config", f=np.round(f_all[sel], 2).tolist(), hop_s=HOP / FD, lam=LAM,
              fmin=a.fmin, fmax=a.fmax, live=not a.file, block_s=a.block, win_s=WIN / FD)
state = dict(src="start...", fs=a.fs)


def publish(msg):
    data = json.dumps(msg, separators=(",", ":"))
    with subs_lock:
        for q in subs:
            try:
                q.put_nowait(data)
            except queue.Full:
                pass


def worker():
    while True:
        try:
            src = FileSource(a.file) if a.file else LiveSource()
        except Exception as e:                           # mostek nie dziala - probuj dalej
            state["src"] = f"brak zrodla: {e}"
            publish(dict(type="error", msg=state["src"]))
            time.sleep(2)
            continue
        state.update(src=src.name, fs=src.fs)
        dsp = RadarDSP(src.fs, pll_bw=a.pll)
        w = np.hanning(WIN).astype(np.float32)
        wnorm = float(w.sum()) ** 2
        tail = np.zeros(0, np.complex64)
        hist = deque(maxlen=int(30 / (HOP / FD)))        # 30 s historii energii -> poziom tla
        nblk, warmup = 0, int(round(2.0 / a.block))      # 2 s rozbiegu filtrow i PLL
        wait_avg = None
        try:
            while True:
                t_w = time.perf_counter()
                x, clip = src.read()
                wait = time.perf_counter() - t_w             # ~blok = na biezaco; ~0 = zalegle dane w buforze
                wait_avg = wait if wait_avg is None else 0.9 * wait_avg + 0.1 * wait
                rec.add(x)
                t0 = time.perf_counter()
                z, m = dsp.process(x)
                nblk += 1
                leak = float(np.mean(np.abs(z) ** 2)) + 1e-20
                buf = np.concatenate([tail, m])
                cols, ep, en = [], [], []
                i = 0
                while i + WIN <= len(buf):
                    S = np.abs(np.fft.fftshift(np.fft.fft(buf[i:i + WIN] * w, NFFT))) ** 2 / wnorm / leak
                    cols.append(np.round(10 * np.log10(S[sel] + 1e-30), 1).tolist())
                    ep.append(round(10 * np.log10(S[pos].sum() + 1e-30), 1))
                    en.append(round(10 * np.log10(S[neg].sum() + 1e-30), 1))
                    i += HOP
                tail = buf[i:]
                if nblk <= warmup:
                    continue
                emax = [max(p, n) for p, n in zip(ep, en)]
                hist.extend(emax)
                floor = float(np.percentile(hist, 20)) if len(hist) > 20 else None
                det = "brak"
                if floor is not None and emax:
                    p, n = np.mean(ep), np.mean(en)
                    if max(p, n) > floor + 8:
                        det = "zbliza" if p > n + 6 else "oddala" if n > p + 6 else "ruch"
                am = 20 * np.log10(np.abs(z[::5]) + 1e-9)      # 100 S/s
                publish(dict(
                    type="data", cols=cols, ep=ep, en=en, am=np.round(am, 2).tolist(),
                    leak=round(10 * np.log10(leak), 1), f0=round(dsp.mix.f0, 1), rate=round(dsp.mix.rate, 1),
                    pll=round(float(np.degrees(np.angle(z).std())), 1),
                    clip=None if clip is None else round(clip, 3), ms=round(1e3 * (time.perf_counter() - t0)),
                    wait=round(1e3 * wait_avg),
                    floor=None if floor is None else round(floor, 1), det=det, src=src.name,
                    rec=rec.on, rec_s=round(time.time() - rec.t0, 1) if rec.on else 0))
        except Exception as e:
            state["src"] = f"zrodlo przerwane: {e}"
            publish(dict(type="error", msg=state["src"]))
            time.sleep(1)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body = open(os.path.join(HERE, "radar_live.html"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            q = queue.Queue(maxsize=40)
            with subs_lock:
                subs.append(q)
            try:
                self.wfile.write(f"data: {json.dumps(CONFIG)}\n\n".encode())
                self.wfile.flush()
                while True:
                    try:
                        data = q.get(timeout=5)
                    except queue.Empty:
                        data = None
                    self.wfile.write(f"data: {data}\n\n".encode() if data else b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with subs_lock:
                    subs.remove(q)
        else:
            self.send_error(404)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/record":
            if a.file:
                return self._json(dict(ok=False, msg="nagrywanie tylko na zywo"), 400)
            label = "".join(c for c in parse_qs(u.query).get("label", ["live"])[0] if c.isalnum() or c in "-_")
            rec.start(label)
            self._json(dict(ok=True))
        elif u.path == "/stop":
            path = rec.stop(state["fs"])
            self._json(dict(ok=bool(path), path=path))
        else:
            self.send_error(404)


threading.Thread(target=worker, daemon=True).start()
srv = ThreadingHTTPServer(("0.0.0.0", a.http), Handler)
srv.daemon_threads = True
print(f"Podglad: http://<adres Pi>:{a.http}   zrodlo: {a.file or 'rtl_tcp ' + a.host + ':' + str(a.port)}")
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
