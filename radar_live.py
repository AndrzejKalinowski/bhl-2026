#!/usr/bin/env python3
"""Podglad radaru w przegladarce: http://<adres Pi>:8080 - dwa tryby pracy, przelaczane ze strony.

Doppler: mostek esp-sdr-bridge (rtl_tcp) -> RadarDSP w blokach 0,1 s -> spektrogram Dopplera
  (okno --win probek, domyslnie 128 = 0,26 s, krok 50 ms), energia + / -, amplituda |z| (oddech).
Odleglosc: przemiatanie 2401..2483 MHz (range_sfcw.py), profil odleglosci wzgledem tla.
  Wariant "statyczny": tlo zapisywane recznie (pusta scena). Wariant "sledzacy": tlo samo
  dochodzi do sceny (srednia z poprzednich przemiatan), widac co sie pojawilo / przestawilo.

Podglad sam zarzadza sprzetem: trzyma port nadajnika (CW 83 w trybie Dopplera, CH k przy
przemiataniu) i uruchamia / zatrzymuje mostek (w trybie odleglosci odbiornik jest sterowany
bezposrednio). radar_up.sh i tx.py nie sa wtedy potrzebne - nie uruchamiaj ich rownolegle.

Uzycie:  python3 radar_live.py --gain 7 [--power 0]                 # na zywo
         python3 radar_live.py --file recordings/..._reka.npy      # odtwarzanie (tylko Doppler)
"""
import argparse
import json
import os
import queue
import subprocess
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
BRIDGE = os.path.expanduser("~/.local/bin/esp-sdr-bridge")

ap = argparse.ArgumentParser()
ap.add_argument("--file", default="", help="odtwarzanie nagrania .npy zamiast mostka")
ap.add_argument("--http", type=int, default=8080)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1234)
ap.add_argument("--tx", type=float, default=2483e6)
ap.add_argument("--offset", type=float, default=100e3)
ap.add_argument("--fs", type=float, default=250e3)
ap.add_argument("--gain", type=int, default=7, help="wzmocnienie odbiornika w trybie Dopplera")
ap.add_argument("--power", type=int, default=0, help="moc nRF24 0..3 (-18/-12/-6/0 dBm)")
ap.add_argument("--fmax", type=float, default=60)
ap.add_argument("--fmin", type=float, default=4)
ap.add_argument("--block", type=float, default=0.1, help="dlugosc bloku przetwarzania [s]")
ap.add_argument("--win", type=int, default=128, help="okno spektrogramu [probki 500 S/s]")
ap.add_argument("--pll", type=float, default=5.0,
                help="pasmo PLL [Hz]: wiecej = mniej resztki przecieku, mniej = slabszy duch (lustro)")
ap.add_argument("--range-gain", type=int, default=None, help="wzmocnienie przy przemiataniu (domyslnie auto)")
ap.add_argument("--snr", type=float, default=10.0, help="prog wykrycia celu w profilu odleglosci [dB]")
a = ap.parse_args()
LAM = 3e8 / a.tx
WIN = a.win
NFFT = max(256, 2 * WIN)
TX_CH = int(round(a.tx / 1e6)) - 2400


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

    def close(self):
        self.sdr.close()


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

    def close(self):
        pass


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
MODE = dict(want="doppler", cur=None)
RANGE = dict(variant="static", bg=None, bg_gain=None, last=None, gain=a.range_gain, offset=0.0,
             want_bg=False, peaks=deque(maxlen=20))
hw = dict(tx=None, bridge=None)


def publish(msg):
    data = json.dumps(msg, separators=(",", ":"))
    with subs_lock:
        for q in subs:
            try:
                q.put_nowait(data)
            except queue.Full:
                pass


def nn(arr, nd=2):
    """Tablica -> lista do JSON; NaN (odrzucone kroki) -> null, bo NaN psuje JSON w przegladarce."""
    return [round(float(v), nd) if np.isfinite(v) else None for v in np.asarray(arr, float)]


def status(msg):
    state["src"] = msg
    publish(dict(type="error", msg=msg))


# ---------------- sprzet ----------------
def tx_get():
    from range_sfcw import Tx
    if hw["tx"] is None:
        hw["tx"] = Tx()
    return hw["tx"]


def tx_cmd(c):
    try:
        return tx_get().cmd(c)
    except Exception as e:                                   # port zniknal / reset - otworz od nowa
        if hw["tx"] is not None:
            hw["tx"].close()
        hw["tx"] = None
        status(f"nadajnik: {e}")
        return tx_get().cmd(c)


def bridge_start():
    from range_sfcw import RX_PORT
    if hw["bridge"] is not None and hw["bridge"].poll() is None:
        return
    subprocess.run(["pkill", "-f", "esp-sdr-bridge --port"], check=False)
    time.sleep(0.5)
    hw["bridge"] = subprocess.Popen(
        [BRIDGE, "--port", RX_PORT, "--rtltcp", f"{a.host}:{a.port}", "--spyserver", "", "--gain", str(a.gain)],
        stdout=open("/tmp/bridge.log", "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)


def bridge_stop():
    if hw["bridge"] is not None and hw["bridge"].poll() is None:
        hw["bridge"].terminate()
        try:
            hw["bridge"].wait(3)
        except subprocess.TimeoutExpired:
            hw["bridge"].kill()
    hw["bridge"] = None
    subprocess.run(["pkill", "-f", "esp-sdr-bridge --port"], check=False)   # tez uruchomiony recznie
    time.sleep(0.5)


# ---------------- tryb Dopplera ----------------
def run_doppler(src, keep_going):
    state.update(src=src.name, fs=src.fs)
    dsp = RadarDSP(src.fs, pll_bw=a.pll)
    w = np.hanning(WIN).astype(np.float32)
    wnorm = float(w.sum()) ** 2
    tail = np.zeros(0, np.complex64)
    hist = deque(maxlen=int(30 / (HOP / FD)))        # 30 s historii energii -> poziom tla
    nblk, warmup = 0, int(round(2.0 / a.block))      # 2 s rozbiegu filtrow i PLL
    wait_avg = None
    while keep_going():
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
            type="data", mode="doppler", cols=cols, ep=ep, en=en, am=np.round(am, 2).tolist(),
            leak=round(10 * np.log10(leak), 1), f0=round(dsp.mix.f0, 1), rate=round(dsp.mix.rate, 1),
            pll=round(float(np.degrees(np.angle(z).std())), 1),
            clip=None if clip is None else round(clip, 3), ms=round(1e3 * (time.perf_counter() - t0)),
            wait=round(1e3 * wait_avg),
            floor=None if floor is None else round(floor, 1), det=det, src=src.name,
            rec=rec.on, rec_s=round(time.time() - rec.t0, 1) if rec.on else 0))


def doppler_session():
    tx_cmd(f"CW {TX_CH} {a.power}")
    bridge_start()
    src = None
    for _ in range(20):                                  # mostek startuje kilka sekund
        if MODE["want"] != "doppler":
            return
        try:
            src = LiveSource()
            break
        except OSError:
            time.sleep(0.5)
    if src is None:
        raise RuntimeError("mostek rtl_tcp nie odpowiada (log: /tmp/bridge.log)")
    MODE["cur"] = "doppler"
    try:
        run_doppler(src, lambda: MODE["want"] == "doppler")
    finally:
        src.close()


# ---------------- tryb odleglosci ----------------
def range_session():
    from range_sfcw import EspSdr, Sweeper, range_profile, load_cal
    bridge_stop()
    sdr = EspSdr()
    try:
        sw = Sweeper(sdr, tx_get(), power=a.power)
        RANGE["offset"] = load_cal()
        if RANGE.pop("regain", False):
            RANGE["gain"] = None
        if RANGE["gain"] is None:
            publish(dict(type="range_progress", mode="range", msg="dobieram wzmocnienie..."))
            g, lvl = sw.auto_gain()
            RANGE["gain"] = g
        sw.setup(RANGE["gain"])
        if RANGE["bg_gain"] != RANGE["gain"]:            # tlo z innym wzmocnieniem jest bezuzyteczne
            RANGE["bg"], RANGE["bg_gain"] = None, None
        tx_cmd(f"CW {int(sw.chans[0])} {a.power}")
        MODE["cur"] = "range"
        state.update(src="przemiatanie 2401-2483 MHz")
        while MODE["want"] == "range" and not RANGE.get("regain"):
            r = sw.sweep(progress=lambda i, n: publish(dict(type="range_progress", mode="range", i=i, n=n)),
                         abort=lambda: MODE["want"] != "range" or RANGE.get("regain", False))
            if r is None:
                break
            RANGE["last"] = r
            p = np.array(r["p_db"])
            if RANGE["want_bg"]:                         # tlo = srednia z 2 przemiatan (mniej szumu)
                RANGE.setdefault("bg_acc", []).append(10 ** (p / 10))
                if len(RANGE["bg_acc"]) >= 2:
                    RANGE["bg"] = 10 * np.log10(np.nanmean(RANGE.pop("bg_acc"), axis=0))
                    RANGE["bg_gain"], RANGE["want_bg"] = RANGE["gain"], False
                else:
                    publish(dict(type="range_progress", mode="range", msg="zapisuje tlo: 1/2 przemiatan"))
            elif RANGE["variant"] == "track" and RANGE["bg"] is None:
                RANGE["bg"], RANGE["bg_gain"] = p.copy(), RANGE["gain"]
            msg = dict(type="range", mode="range", chans=r["chans"], p_db=nn(p), bad=r["bad"],
                       seconds=round(r["seconds"], 2), clip=round(100 * r["clip"], 3), gain=RANGE["gain"],
                       variant=RANGE["variant"], offset=round(RANGE["offset"], 3), has_bg=RANGE["bg"] is not None,
                       snr_thr=a.snr)
            if RANGE["bg"] is not None:
                R, prof, rpk, snr = range_profile(p, RANGE["bg"], r["chans"], offset=RANGE["offset"])
                det = snr >= a.snr
                if det:
                    RANGE["peaks"].append((time.time(), rpk))
                msg.update(bg_db=nn(RANGE["bg"]), r0=round(float(R[0]), 3),
                           dr=round(float(R[1] - R[0]), 4), prof=np.round(prof, 1).tolist(),
                           peak=round(rpk, 2), snr=round(snr, 1), det=bool(det),
                           raw_peak=round(rpk - RANGE["offset"], 3))
                if RANGE["variant"] == "track":          # tlo powoli dochodzi do sceny
                    bg = RANGE["bg"]
                    mix = 10 * np.log10(0.75 * 10 ** (bg / 10) + 0.25 * 10 ** (p / 10))
                    RANGE["bg"] = np.where(np.isnan(p), bg, np.where(np.isnan(bg), p, mix))
            publish(msg)
    finally:
        sdr.close()
        MODE["cur"] = None


def worker():
    if a.file:
        while True:
            try:
                MODE["cur"] = "doppler"
                run_doppler(FileSource(a.file), lambda: True)
            except Exception as e:
                status(f"zrodlo przerwane: {e}")
                time.sleep(1)
    while True:
        try:
            if MODE["want"] == "range":
                range_session()
            else:
                doppler_session()
        except Exception as e:
            MODE["cur"] = None
            status(f"{MODE['want']}: {e}")
            time.sleep(2)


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
                cfg = dict(CONFIG, mode=MODE["want"], variant=RANGE["variant"])
                self.wfile.write(f"data: {json.dumps(cfg)}\n\n".encode())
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
        qs = parse_qs(u.query)
        if u.path == "/record":
            if a.file or MODE["cur"] != "doppler":
                return self._json(dict(ok=False, msg="nagrywanie tylko na zywo w trybie Dopplera"), 400)
            label = "".join(c for c in qs.get("label", ["live"])[0] if c.isalnum() or c in "-_")
            rec.start(label)
            self._json(dict(ok=True))
        elif u.path == "/stop":
            path = rec.stop(state["fs"])
            self._json(dict(ok=bool(path), path=path))
        elif u.path == "/mode":
            m = qs.get("m", [""])[0]
            if m not in ("doppler", "range") or (a.file and m == "range"):
                return self._json(dict(ok=False, msg="nieznany / niedostepny tryb"), 400)
            if rec.on:
                rec.stop(state["fs"])
            MODE["want"] = m
            publish(dict(type="mode", mode=m))
            self._json(dict(ok=True, mode=m))
        elif u.path == "/range/variant":
            v = qs.get("v", [""])[0]
            if v not in ("static", "track"):
                return self._json(dict(ok=False), 400)
            RANGE["variant"] = v
            if v == "track":
                RANGE["bg"] = None                       # sledzacy: tlo zbuduje sie samo
            self._json(dict(ok=True, variant=v))
        elif u.path == "/range/bg":
            RANGE["want_bg"] = True                      # 2 nastepne pelne przemiatania = tlo
            RANGE.pop("bg_acc", None)
            self._json(dict(ok=True))
        elif u.path == "/range/gain":
            RANGE["regain"] = True                       # ponowny dobor wzmocnienia (i tla)
            self._json(dict(ok=True))
        elif u.path == "/range/cal":
            from range_sfcw import save_cal
            try:
                r_true = float(qs.get("r", [""])[0].replace(",", "."))
            except ValueError:
                return self._json(dict(ok=False, msg="podaj odleglosc w metrach"), 400)
            if RANGE["bg"] is None or RANGE["last"] is None:
                return self._json(dict(ok=False, msg="najpierw tlo i przemiatanie z celem"), 400)
            from range_sfcw import range_profile
            _, _, raw, snr = range_profile(RANGE["last"]["p_db"], RANGE["bg"], RANGE["last"]["chans"], offset=0.0)
            if snr < a.snr:
                return self._json(dict(ok=False, msg=f"cel za slaby (SNR {snr:.1f} dB)"), 400)
            RANGE["offset"] = r_true - raw
            save_cal(RANGE["offset"])
            self._json(dict(ok=True, offset=round(RANGE["offset"], 3)))
        else:
            self.send_error(404)


threading.Thread(target=worker, daemon=True).start()
srv = ThreadingHTTPServer(("0.0.0.0", a.http), Handler)
srv.daemon_threads = True
print(f"Podglad: http://<adres Pi>:{a.http}   zrodlo: {a.file or 'sprzet (Doppler / odleglosc)'}")
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    if not a.file:
        bridge_stop()
