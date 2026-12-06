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
BG_FILE = os.path.join(HERE, "range_bg.npz")      # tlo trybu odleglosci (lokalne, nie w repo)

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

# Ustawienia zmieniane suwakami na stronie (POST /set?k=v). SPEC: (min, max, krok).
S = dict(dop_gain=a.gain, power=a.power, pll=a.pll, mot_thr=8.0, dir_thr=6.0,
         snr=a.snr, rng_gain=-1 if a.range_gain is None else a.range_gain, rmin=1.0, alpha=0.25, avg=5,
         scan_min=-180, scan_max=180, scan_step=20, scan_settle=0.4, scan_dwell=0.6, scan_thr=6.0,
         rot_inv=1, aim=0, det_avg=0.5, det_hold=0.8,
         br_win=30, br_thr=10.0, br_min=6, br_max=36, br_apnea=12, br_dist=1.5)
SPEC = dict(dop_gain=(0, 50, 1), power=(0, 3, 1), pll=(1, 15, 0.5), mot_thr=(2, 20, 0.5), dir_thr=(1, 15, 0.5),
            snr=(3, 30, 0.5), rng_gain=(-1, 60, 1), rmin=(0.3, 6, 0.1), alpha=(0.05, 0.8, 0.05), avg=(1, 9, 1),
            scan_min=(-180, 0, 5), scan_max=(0, 180, 5), scan_step=(2, 45, 1), scan_settle=(0.2, 2.0, 0.1),
            scan_dwell=(0.3, 4.0, 0.1), scan_thr=(2, 20, 0.5),
            rot_inv=(0, 1, 1), aim=(-180, 180, 5), det_avg=(0.1, 2.0, 0.1), det_hold=(0, 3.0, 0.1),
            br_win=(15, 60, 5), br_thr=(5, 25, 0.5), br_min=(4, 20, 1), br_max=(20, 60, 1),
            br_apnea=(5, 30, 1), br_dist=(0.3, 4.0, 0.1))
# Obrotnica: jedno polaczenie wspolne dla skanu i ustawiania kierunku (suwak "aim")
ROT = dict(r=None, lock=threading.RLock(), busy=False)


def rot_get():
    from obrotnica import Rotator
    if ROT["r"] is None:
        r = Rotator()
        for c in ("SPEED 120", "ACCEL 360", "LIMIT -1000000 1000000", "HOLD 0"):   # szybko, w kolko, bez pradu na postoju
            r.cmd(c)
        ROT["r"] = r
    return ROT["r"]


def rot_sign():
    return -1.0 if S["rot_inv"] else 1.0              # kierunek obrotu odwracany programowo


def rot_call(fn):
    with ROT["lock"]:
        try:
            return fn(rot_get())
        except Exception:
            if ROT["r"] is not None:
                try:
                    ROT["r"].close()
                except Exception:
                    pass
            ROT["r"] = None
            raise


def rot_pos():
    a, mv, homed, reed = rot_call(lambda r: r.pos())
    return rot_sign() * a, mv, homed, reed


def rot_goto(deg, **kw):
    return rot_sign() * rot_call(lambda r: r.goto(rot_sign() * deg, **kw))


def rot_aim(wait=False):
    """Reflektor na kat S["aim"] (najkrotsza droga). W tle, zeby nie blokowac strony."""
    def job():
        ROT["busy"] = True
        try:
            if not rot_pos()[2]:
                rot_call(lambda r: r.home(timeout=120))
            cur = rot_pos()[0]
            rot_goto(S["aim"] + 360.0 * round((cur - S["aim"]) / 360.0), timeout=60)
        except FileNotFoundError:
            pass                                          # obrotnica niepodlaczona - nic nie robimy
        except Exception as e:
            publish(dict(type="error", msg=f"obrotnica: {e}"))
        finally:
            ROT["busy"] = False
    if wait:
        job()
    else:
        threading.Thread(target=job, daemon=True).start()
RESTART = dict(bridge=False, dsp=False)          # zmiana wzmocnienia / PLL / mocy w trybie Dopplera
# Skan: obrotnica ustawia reflektor, DSP Dopplera zbiera energie ruchu tylko w fazie "pomiar"
SCAN = dict(phase="bezczynny", angle=None, acc=None, hist={}, latest={}, sweep=0, t_status=0.0, err=None)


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
        [BRIDGE, "--port", RX_PORT, "--rtltcp", f"{a.host}:{a.port}", "--spyserver", "", "--gain", str(int(S["dop_gain"]))],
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
def run_doppler(src, keep_going, on_block=None):
    """on_block(ep, en, leak, z): tryby skanu i oddechu - zamiast spektrogramu oddaje dane bloku."""
    state.update(src=src.name, fs=src.fs)
    dsp = RadarDSP(src.fs, pll_bw=S["pll"])
    w = np.hanning(WIN).astype(np.float32)
    wnorm = float(w.sum()) ** 2
    tail = np.zeros(0, np.complex64)
    hist = deque(maxlen=int(30 / (HOP / FD)))        # 30 s historii energii -> poziom tla
    nblk, warmup = 0, int(round(2.0 / a.block))      # 2 s rozbiegu filtrow i PLL
    sm = dict(p=None, n=None, state="brak", pend=None, since=0.0)   # stabilizacja wykrycia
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
            Sp = np.abs(np.fft.fftshift(np.fft.fft(buf[i:i + WIN] * w, NFFT))) ** 2 / wnorm / leak
            cols.append(np.round(10 * np.log10(Sp[sel] + 1e-30), 1).tolist())
            ep.append(round(10 * np.log10(Sp[pos].sum() + 1e-30), 1))
            en.append(round(10 * np.log10(Sp[neg].sum() + 1e-30), 1))
            i += HOP
        tail = buf[i:]
        if nblk <= warmup:
            continue
        if on_block is not None:
            on_block(ep, en, leak, z)
            continue
        emax = [max(p, n) for p, n in zip(ep, en)]
        hist.extend(emax)
        floor = float(np.percentile(hist, 20)) if len(hist) > 20 else None
        # Wykrycie stabilizowane: energia + / - usredniona wykladniczo (det_avg), a zmiana stanu
        # dopiero gdy nowy stan trwa (wejscie w ruch: 0,3*det_hold, wyjscie / zmiana: det_hold).
        al = min(1.0, (HOP / FD) / max(0.05, S["det_avg"]))
        for p_db, n_db in zip(ep, en):
            lp, ln = 10 ** (p_db / 10), 10 ** (n_db / 10)
            sm["p"] = lp if sm["p"] is None else (1 - al) * sm["p"] + al * lp
            sm["n"] = ln if sm["n"] is None else (1 - al) * sm["n"] + al * ln
        cand = "brak"
        if floor is not None and sm["p"] is not None:
            p, n = 10 * np.log10(sm["p"]), 10 * np.log10(sm["n"])
            if max(p, n) > floor + S["mot_thr"]:
                cand = "zbliza" if p > n + S["dir_thr"] else "oddala" if n > p + S["dir_thr"] else "ruch"
        now = time.time()
        if cand == sm["state"]:
            sm["pend"] = None
        elif sm["pend"] != cand:
            sm["pend"], sm["since"] = cand, now
        elif now - sm["since"] >= (S["det_hold"] * 0.3 if sm["state"] == "brak" else S["det_hold"]):
            sm["state"], sm["pend"] = cand, None
        det = sm["state"]
        am = 20 * np.log10(np.abs(z[::5]) + 1e-9)      # 100 S/s
        publish(dict(
            type="data", mode="doppler", cols=cols, ep=ep, en=en, am=np.round(am, 2).tolist(),
            leak=round(10 * np.log10(leak), 1), f0=round(dsp.mix.f0, 1), rate=round(dsp.mix.rate, 1),
            pll=round(float(np.degrees(np.angle(z).std())), 1),
            clip=None if clip is None else round(clip, 3), ms=round(1e3 * (time.perf_counter() - t0)),
            wait=round(1e3 * wait_avg),
            floor=None if floor is None else round(floor, 1), det=det, src=src.name,
            rec=rec.on, rec_s=round(time.time() - rec.t0, 1) if rec.on else 0))


def doppler_session(mode="doppler"):
    if RESTART["bridge"]:
        bridge_stop()                                    # nowe wzmocnienie = nowy mostek
    RESTART["bridge"] = RESTART["dsp"] = False
    tx_cmd(f"CW {TX_CH} {int(S['power'])}")
    bridge_start()
    src = None
    for _ in range(20):                                  # mostek startuje kilka sekund
        if MODE["want"] != mode:
            return
        try:
            src = LiveSource()
            break
        except OSError:
            time.sleep(0.5)
    if src is None:
        raise RuntimeError("mostek rtl_tcp nie odpowiada (log: /tmp/bridge.log)")
    MODE["cur"] = mode
    stop = threading.Event()
    rot_thread = None
    if mode != "scan":
        rot_aim()                                        # reflektor na kierunek z suwaka
    if mode == "scan":
        rot_thread = threading.Thread(target=scan_worker, args=(stop,), daemon=True)
        rot_thread.start()
    try:
        if mode == "breath":
            BR["obj"], BR["t_pub"] = None, 0.0
        run_doppler(src, lambda: MODE["want"] == mode and not RESTART["bridge"] and not RESTART["dsp"],
                    on_block={"scan": scan_block, "breath": breath_block}.get(mode))
    finally:
        stop.set()
        src.close()
        if rot_thread is not None:
            rot_thread.join(40)


# ---------------- tryb skanu (obrotnica + Doppler) ----------------
def scan_status(force=False):
    now = time.time()
    if force or now - SCAN["t_status"] > 0.3:
        SCAN["t_status"] = now
        publish(dict(type="scan_status", mode="scan", phase=SCAN["phase"], angle=SCAN["angle"], err=SCAN["err"]))


def scan_block(ep, en, leak, z=None):
    if SCAN["phase"] == "pomiar" and SCAN["acc"] is not None:
        SCAN["acc"].append((ep, en, leak))
    scan_status()


def scan_record(ang, acc):
    """Energia ruchu na kacie: srednia mocy z kolumn spektrogramu, osobno strona + i -."""
    ep = np.concatenate([np.asarray(e) for e, _, _ in acc])
    en = np.concatenate([np.asarray(n) for _, n, _ in acc])
    Ep, En = 10 * np.log10(np.mean(10 ** (ep / 10))), 10 * np.log10(np.mean(10 ** (en / 10)))
    E = max(Ep, En)
    leak = 10 * np.log10(np.mean([lk for _, _, lk in acc]))
    key = round(float(ang), 1)
    h = SCAN["hist"].setdefault(key, deque(maxlen=10))
    h.append(E)
    # tlo kata: 20. percentyl historii tego kata (pusty kierunek), a na poczatku mediana wszystkich katow
    others = [v["E"] for v in SCAN["latest"].values()] + [E]
    base = float(np.percentile(h, 20)) if len(h) >= 4 else float(np.median(others))
    ex = E - base
    det = ex >= S["scan_thr"]
    direction = ("zbliza" if Ep > En + S["dir_thr"] else "oddala" if En > Ep + S["dir_thr"] else "ruch") if det else "brak"
    SCAN["latest"][key] = dict(a=key, E=round(E, 1), ex=round(ex, 1), dir=direction, sweep=SCAN["sweep"],
                               leak=round(leak, 1), t=time.time())
    publish(dict(type="scan", mode="scan", angle=key, sweep=SCAN["sweep"], step=S["scan_step"],
                 lo=S["scan_min"], hi=S["scan_max"], thr=S["scan_thr"],
                 map=sorted(SCAN["latest"].values(), key=lambda v: v["a"])))


def scan_worker(stop):
    SCAN["err"] = None
    try:
        homed = rot_pos()[2]
    except Exception as e:
        SCAN.update(err=f"obrotnica: {e}", phase="brak obrotnicy")
        scan_status(True)
        return
    try:
        if not homed:
            SCAN["phase"] = "bazowanie"
            scan_status(True)
            try:
                rot_call(lambda r: r.home(timeout=120))
            except Exception as e:
                SCAN["err"] = f"bazowanie nieudane ({e}) - skanuje od biezacego zera"
        direction = 1
        cum = rot_pos()[0]                                      # kat ciagly (bez zawijania)
        while not stop.is_set():
            full = S["scan_max"] - S["scan_min"] >= 359.9
            if full:                                            # obrot w kolko, krok dzielacy 360 st.
                step = 360.0 / max(1, round(360.0 / S["scan_step"]))
                start = np.ceil(cum / step - 1e-6) * step
                targets = [start + i * step for i in range(int(round(360 / step)))]
            else:                                               # wahadlo tam i z powrotem
                angles = np.arange(S["scan_min"], S["scan_max"] + 1e-6, S["scan_step"])
                turn = round(cum / 360.0) * 360.0               # zostajemy przy biezacym obrocie
                targets = list(turn + (angles if direction > 0 else angles[::-1]))
            for tgt in targets:
                if stop.is_set():
                    break
                ang = (tgt + 180.0) % 360.0 - 180.0             # kat wyswietlany: -180..180
                SCAN.update(phase="ruch", angle=float(ang), acc=None)
                scan_status(True)
                rot_goto(float(tgt), settle=False, timeout=60)
                cum = float(tgt)
                SCAN["phase"] = "ustalanie"                     # drgania reflektora i rozbieg PLL/MTI
                scan_status(True)
                if stop.wait(S["scan_settle"]):
                    break
                SCAN.update(acc=[], phase="pomiar")
                scan_status(True)
                if stop.wait(S["scan_dwell"]):
                    break
                acc, SCAN["acc"] = SCAN["acc"], None
                if acc:
                    scan_record(ang, acc)
            if not full:
                direction = -direction
            SCAN["sweep"] += 1
    except Exception as e:
        SCAN["err"] = f"obrotnica: {e}"
        scan_status(True)
    finally:
        SCAN.update(phase="bezczynny", acc=None)
        try:
            rot_aim(wait=True)                                  # po skanie: kierunek z suwaka
        except Exception:
            pass

# ---------------- tryb oddechu (amplituda przecieku) ----------------
BR = dict(obj=None, t_pub=0.0, ehist=deque(maxlen=1200), t_motion=None)


def breath_block(ep, en, leak, z):
    from breath import Breath
    if BR["obj"] is None:
        BR["obj"], BR["t_motion"] = Breath(), None
        BR["ehist"].clear()
    b = BR["obj"]
    b.add(z)
    # bramkowanie ruchem: energia Dopplera (>= 0,24 m/s) ponad tlo = ktos sie rusza, oddechu nie mierzymy
    emax = [max(p, n) for p, n in zip(ep, en)]
    BR["ehist"].extend(emax)
    if len(BR["ehist"]) > 100 and np.mean(emax) > np.percentile(BR["ehist"], 20) + S["mot_thr"]:
        BR["t_motion"] = b.t
    now = time.time()
    if now - BR["t_pub"] < 0.5:                          # analiza i wysylka 2x na sekunde
        return
    BR["t_pub"] = now
    r = b.analyse(win_s=S["br_win"], bpm_min=S["br_min"], bpm_max=S["br_max"], thr_db=S["br_thr"],
                  apnea_s=S["br_apnea"], r_m=S["br_dist"])
    since = None if BR["t_motion"] is None else b.t - BR["t_motion"]
    if r.get("ready") and since is not None and since < S["br_win"]:     # ruch w oknie analizy
        r.update(state="ruch", ok=False, motion_wait=round(S["br_win"] - since, 1))
    r.update(type="breath", mode="breath", leak=round(10 * np.log10(leak), 1), thr=S["br_thr"],
             t=round(b.t, 1), bpm_min=S["br_min"], bpm_max=S["br_max"])
    publish(r)


# ---------------- tryb odleglosci ----------------
def range_session():
    from range_sfcw import EspSdr, Sweeper, range_profile, load_cal
    bridge_stop()
    rot_aim(wait=True)                                   # tlo zalezy od ustawienia reflektora: najpierw kierunek
    sdr = EspSdr()
    try:
        sw = Sweeper(sdr, tx_get(), power=int(S["power"]))
        RANGE["offset"] = load_cal()
        if RANGE["bg"] is None and os.path.exists(BG_FILE):          # tlo zapisane przed restartem
            try:
                f = np.load(BG_FILE)                     # starsze pliki mialy gain=None -> pomijane
                same_aim = "aim" in f and float(f["aim"]) == S["aim"] and int(f["rot_inv"]) == S["rot_inv"]
                if list(f["chans"]) == sw.chans.tolist() and f["gain"].dtype.kind in "iuf" and same_aim:
                    RANGE["bg"], RANGE["bg_gain"] = f["bg"], int(f["gain"])
            except Exception:
                pass
        if RANGE.pop("regain", False):
            RANGE["auto"] = None
            RANGE["bg"], RANGE["bg_gain"] = None, None
        elif RANGE.get("auto") is None and RANGE["bg"] is not None and RANGE["bg_gain"] is not None:
            RANGE["auto"] = RANGE["bg_gain"]             # jest zapisane tlo: zostan przy jego wzmocnieniu
        if RANGE.get("auto") is None:                    # brak tla: auto-dobor wzmocnienia
            publish(dict(type="range_progress", mode="range", msg="dobieram wzmocnienie..."))
            RANGE["auto"], _ = sw.auto_gain()
        MODE["cur"] = "range"
        state.update(src="przemiatanie 2401-2483 MHz")
        while MODE["want"] == "range" and not RANGE.get("regain"):
            g = int(S["rng_gain"]) if S["rng_gain"] >= 0 else RANGE["auto"]
            if sw.gain != g:
                sw.setup(g)
            RANGE["gain"] = g                            # zawsze (auto_gain ustawia sw.gain sam)
            if RANGE["bg"] is not None and RANGE["bg_gain"] != g:   # tlo z innym wzmocnieniem jest bezuzyteczne
                RANGE["bg"], RANGE["bg_gain"] = None, None
                publish(dict(type="range_progress", mode="range", msg="zmiana wzmocnienia: zapisz tlo od nowa"))
            sw.power, sw.avg = int(S["power"]), int(S["avg"])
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
                    np.savez(BG_FILE, bg=RANGE["bg"], gain=RANGE["gain"], chans=r["chans"],   # przetrwa restart
                             aim=S["aim"], rot_inv=S["rot_inv"])
                else:
                    publish(dict(type="range_progress", mode="range", msg="zapisuje tlo: 1/2 przemiatan"))
            elif RANGE["variant"] == "track" and RANGE["bg"] is None:
                RANGE["bg"], RANGE["bg_gain"] = p.copy(), RANGE["gain"]
            msg = dict(type="range", mode="range", chans=r["chans"], p_db=nn(p), bad=r["bad"],
                       seconds=round(r["seconds"], 2), clip=round(100 * r["clip"], 3), gain=RANGE["gain"],
                       variant=RANGE["variant"], offset=round(RANGE["offset"], 3), has_bg=RANGE["bg"] is not None,
                       snr_thr=S["snr"], rmin=S["rmin"])
            if RANGE["bg"] is not None:
                R, prof, rpk, snr = range_profile(p, RANGE["bg"], r["chans"], offset=RANGE["offset"], rmin=S["rmin"])
                det = snr >= S["snr"]
                if det:
                    RANGE["peaks"].append((time.time(), rpk))
                msg.update(bg_db=nn(RANGE["bg"]), r0=round(float(R[0]), 3),
                           dr=round(float(R[1] - R[0]), 4), prof=np.round(prof, 1).tolist(),
                           peak=round(rpk, 2), snr=round(snr, 1), det=bool(det),
                           raw_peak=round(rpk - RANGE["offset"], 3))
                if RANGE["variant"] == "track":          # tlo powoli dochodzi do sceny
                    bg = RANGE["bg"]
                    al = S["alpha"]
                    mix = 10 * np.log10((1 - al) * 10 ** (bg / 10) + al * 10 ** (p / 10))
                    RANGE["bg"] = np.where(np.isnan(p), bg, np.where(np.isnan(bg), p, mix))
            publish(msg)
    finally:
        sdr.close()
        MODE["cur"] = None


def worker():
    if a.file:
        while True:
            try:
                m = MODE["want"]
                MODE["cur"] = m
                BR["obj"] = None
                run_doppler(FileSource(a.file), lambda: MODE["want"] == m,
                            on_block=breath_block if m == "breath" else None)
            except Exception as e:
                status(f"zrodlo przerwane: {e}")
                time.sleep(1)
    while True:
        try:
            if MODE["want"] == "range":
                range_session()
            elif MODE["want"] in ("scan", "breath"):
                doppler_session(MODE["want"])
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
                cfg = dict(CONFIG, mode=MODE["want"], variant=RANGE["variant"], settings=S, spec=SPEC)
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
            if m not in ("doppler", "range", "scan", "breath") or (a.file and m not in ("doppler", "breath")):
                return self._json(dict(ok=False, msg="nieznany / niedostepny tryb"), 400)
            if rec.on:
                rec.stop(state["fs"])
            MODE["want"] = m
            publish(dict(type="mode", mode=m))
            self._json(dict(ok=True, mode=m))
        elif u.path == "/scan/clear":
            SCAN["hist"].clear(); SCAN["latest"].clear()     # nowe tlo katow od zera
            publish(dict(type="scan", mode="scan", angle=None, sweep=SCAN["sweep"], step=S["scan_step"],
                         lo=S["scan_min"], hi=S["scan_max"], thr=S["scan_thr"], map=[]))
            self._json(dict(ok=True))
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
            S["rng_gain"] = -1
            publish(dict(type="settings", settings=S))
            self._json(dict(ok=True))
        elif u.path == "/set":
            changed = {}
            for k, vals in qs.items():
                if k not in SPEC:
                    return self._json(dict(ok=False, msg=f"nieznany parametr {k}"), 400)
                lo, hi, st = SPEC[k]
                try:
                    v = float(vals[0].replace(",", "."))
                except ValueError:
                    return self._json(dict(ok=False, msg=f"{k}: to nie liczba"), 400)
                v = min(hi, max(lo, round(v / st) * st))
                v = int(round(v)) if float(st).is_integer() else round(v, 3)
                if S[k] != v:
                    S[k] = changed[k] = v
            if "dop_gain" in changed and MODE["want"] == "doppler":
                RESTART["bridge"] = True                 # mostek z nowym wzmocnieniem (~3 s przerwy)
            if ("pll" in changed or "power" in changed) and MODE["want"] == "doppler":
                RESTART["dsp"] = True                    # nowy DSP / nowa moc nadajnika (~2 s rozbiegu)
            if ("aim" in changed or "rot_inv" in changed) and MODE["want"] != "scan":
                rot_aim()
                if MODE["want"] == "range" and RANGE["bg"] is not None:
                    RANGE["bg"], RANGE["bg_gain"] = None, None     # tlo bylo dla innego kierunku
                    publish(dict(type="range_progress", mode="range", msg="zmiana kierunku: zapisz tlo od nowa"))
            publish(dict(type="settings", settings=S))
            self._json(dict(ok=True, settings=S))
        elif u.path == "/range/cal":
            from range_sfcw import save_cal
            try:
                r_true = float(qs.get("r", [""])[0].replace(",", "."))
            except ValueError:
                return self._json(dict(ok=False, msg="podaj odleglosc w metrach"), 400)
            if RANGE["bg"] is None or RANGE["last"] is None:
                return self._json(dict(ok=False, msg="najpierw tlo i przemiatanie z celem"), 400)
            from range_sfcw import range_profile
            _, _, raw, snr = range_profile(RANGE["last"]["p_db"], RANGE["bg"], RANGE["last"]["chans"], offset=0.0,
                                           rmin=S["rmin"])
            if snr < S["snr"]:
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
