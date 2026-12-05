#!/usr/bin/env python3
"""Pomiar odleglosci przemiataniem czestotliwosci (SFCW, tylko amplitudy).

Nadajnik nRF24 i odbiornik ESP32-S3 skacza razem po kanalach 2401..2483 MHz (krok 1 MHz).
W kazdym kroku mierzymy moc tonu (przeciek + echa). Echo z opoznieniem tau dodaje do mocy
skladnik 2|a||b|cos(2*pi*f*tau), wiec moc zmienia sie z f okresowo; FFT po krokach daje
profil odleglosci, pik przy tau = 2R/c. Tlo (pusta scena) usuwa przeciek i nieruchome
odbicia: liczymy P/P_tla - 1.

Rozdzielczosc c/2B = 1,8 m (B = 82 MHz), zasieg jednoznaczny c/2df = 150 m.
Cel musi stac w miejscu podczas przemiatania (kilka s): ruch o 1 cm zmienia faze echa o ~1 rad.

Odbiornik: bezposrednio protokol ESP-SDR (bez esp-sdr-bridge, ktory musi byc wtedy zatrzymany):
FREQ <MHz> -> OK, CAP16 <n> <kod> -> DATA <n> <crc32> <us> + 2n bajtow (I, -Q) int8.
Nadajnik: firmware esp-nosna, komenda CH <kanal> (odpowiedz OK).

Uzycie (test bez podgladu):  python3 range_sfcw.py --sweeps 3 [--gain 20]
"""
import argparse
import json
import os
import time
import zlib

import numpy as np
import serial

C = 3e8
RX_PORT = os.environ.get(
    "RX_PORT", "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_44:1B:F6:90:A1:10-if00")
TX_PORT = os.environ.get(
    "TX_PORT", "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_14:63:93:BD:94:A0-if00")
SPURS_MHZ = (2400, 2440, 2480)          # spury ESP: kroki pomijamy i interpolujemy
CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "range_cal.json")


def read_some(s):
    """Czeka na pierwszy bajt (do timeoutu portu), potem zabiera wszystko, co juz przyszlo.
    s.read(256) czekaloby pelny timeout (50 ms) na kazda krotka odpowiedz typu "OK"."""
    d = s.read(1)
    if d and s.in_waiting:
        d += s.read(s.in_waiting)
    return d


class EspSdr:
    """ESP32-S3 z firmware ESP-SDR, bezposrednio po USB (2 Mbaud jak w esp-sdr-bridge)."""

    def __init__(self, port=RX_PORT):
        self.s = serial.Serial(port, 2_000_000, timeout=0.05)
        time.sleep(0.4)
        self.quiet()

    def quiet(self, max_s=3.0):
        """Zatrzymuje ewentualny strumien IQS/SPEC (dowolny bajt) i czeka na cisze na linii."""
        self.s.write(b"\n")
        t_end, t_last = time.time() + max_s, time.time()
        while time.time() < t_end and time.time() - t_last < 0.3:
            if self.s.read(65536):
                t_last = time.time()
        self.s.reset_input_buffer()

    def cmd(self, c, pre=b"OK", t=1.5):
        self.s.write((c + "\n").encode())
        end, buf = time.time() + t, b""
        while time.time() < end:
            buf += read_some(self.s)
            for line in buf.split(b"\n")[:-1]:
                line = line.strip()
                if line.startswith(b"ERR"):
                    raise RuntimeError(f"{c}: {line.decode(errors='replace')}")
                if line.startswith(pre):
                    return line.decode(errors="replace")
        raise TimeoutError(f"{c}: brak odpowiedzi")

    def capture(self, n=4096, rate=6, t=2.0):
        """Zrzut n probek (CAP16) -> (zespolone IQ w standardzie I+jQ, czas zrzutu [us])."""
        self.s.write(f"CAP16 {n} {rate}\n".encode())
        end, buf = time.time() + t, b""
        while time.time() < end:
            buf += read_some(self.s)
            i = buf.find(b"DATA ")
            if i < 0:
                j = buf.find(b"ERR")
                if j >= 0 and buf.find(b"\n", j) > 0:
                    raise RuntimeError(buf[j:buf.find(b"\n", j)].decode(errors="replace"))
                continue
            nl = buf.find(b"\n", i)
            if nl < 0:
                continue
            f = buf[i:nl].split()
            ns, crc = int(f[1]), int(f[2], 16)
            us = int(f[3]) if len(f) > 3 else 0
            need = nl + 1 + 2 * ns
            while len(buf) < need and time.time() < end:
                buf += self.s.read(need - len(buf))
            payload = buf[nl + 1:need]
            if len(payload) < 2 * ns:
                raise TimeoutError("CAP16: niepelne dane")
            if zlib.crc32(payload) & 0xFFFFFFFF != crc:
                raise IOError("CAP16: zla suma CRC")
            a = np.frombuffer(payload, np.int8).astype(np.float32)
            clip = float(np.mean(np.abs(a) >= 127))
            return a[0::2] - 1j * a[1::2], us, clip        # para (I, -Q) -> I + jQ
        raise TimeoutError("CAP16: brak DATA")

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass


class Tx:
    """Nadajnik nRF24 na XIAO (esp-nosna). Otwarcie portu resetuje XIAO: czekamy na READY."""

    def __init__(self, port=TX_PORT):
        self.s = serial.Serial(port, 115200, timeout=0.05)
        t_end, buf = time.time() + 4, b""
        while b"READY" not in buf and time.time() < t_end:
            buf += self.s.read(256)
        self.s.reset_input_buffer()

    def cmd(self, c, t=1.0):
        self.s.write((c + "\n").encode())
        end, buf = time.time() + t, b""
        while time.time() < end:
            buf += read_some(self.s)
            if b"OK" in buf:
                return True
            if b"ERR" in buf and b"\n" in buf[buf.find(b"ERR"):]:
                raise RuntimeError(f"TX {c}: {buf.decode(errors='replace').strip()}")
        raise TimeoutError(f"TX {c}: brak odpowiedzi")

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass


def tone(x, fs, f_lo, f_hi):
    """Moc najsilniejszego tonu w pasmie [f_lo, f_hi] (dBFS, 0 = pelnoskalowy ton) i jego f."""
    n = len(x)
    w = np.hanning(n)
    X = np.abs(np.fft.fft((x - x.mean()) * w)) ** 2
    f = np.fft.fftfreq(n, 1 / fs)
    idx = np.flatnonzero((f >= f_lo) & (f <= f_hi))
    i = idx[np.argmax(X[idx])]
    p = X[max(i - 2, 0):i + 3].sum() / (w.sum() * 127.0) ** 2
    return 10 * np.log10(p + 1e-20), f[i]


class Sweeper:
    def __init__(self, sdr, tx, power=0, n=4096, rate=6, fs=16e6, if_mhz=2, settle=0.005,
                 avg=2, chans=range(1, 84)):
        self.sdr, self.tx, self.power = sdr, tx, power
        self.n, self.rate, self.fs, self.if_mhz, self.settle, self.avg = n, rate, fs, if_mhz, settle, avg
        self.chans = np.array([k for k in chans if 2400 + k not in SPURS_MHZ])
        self.gain = None
        self.sign = 1                     # +1: ton na +IF; -1: widmo odwrocone (wykrywane w auto_gain)
        self.f_ref = None                 # oczekiwane polozenie tonu [Hz] (IF + odchylka kwarcow)
        self.t = dict(tx=0.0, freq=0.0, cap=0.0, n=0, retry=0, bad=0)

    def setup(self, gain):
        self.sdr.cmd("FOFS 0")
        self.sdr.cmd(f"GAIN MANUAL {gain}")
        self.gain = gain

    def _measure(self, x):
        lo, hi = (self.if_mhz - 0.4) * 1e6, (self.if_mhz + 0.4) * 1e6
        return tone(x, self.fs, lo, hi) if self.sign > 0 else tone(x, self.fs, -hi, -lo)

    def step(self, k):
        """Jeden krok: moc tonu (mediana z avg poprawnych zrzutow). Zrzut jest odrzucany, gdy
        ma obciete probki albo ton nie lezy tam, gdzie powinien (nadajnik/odbiornik jeszcze
        nie ustawiony na nowej czestotliwosci)."""
        t0 = time.perf_counter()
        self.tx.cmd(f"CH {k}")
        t1 = time.perf_counter()
        self.sdr.cmd(f"FREQ {2400 + k - self.if_mhz}")
        t2 = time.perf_counter()
        time.sleep(self.settle)
        good, clip_max, f = [], 0.0, None
        for attempt in range(self.avg + 3):
            x, us, clip = self.sdr.capture(self.n, self.rate)
            p, f = self._measure(x)
            clip_max = max(clip_max, clip)
            ok = clip == 0 and (self.f_ref is None or abs(f - self.f_ref) < 30e3)
            if ok:
                good.append(p)
                if len(good) >= self.avg:
                    break
            else:
                self.t["retry"] += 1
                time.sleep(0.003)
        t3 = time.perf_counter()
        self.t["tx"] += t1 - t0; self.t["freq"] += t2 - t1; self.t["cap"] += t3 - t2; self.t["n"] += 1
        if not good:
            self.t["bad"] += 1
            return None, f, clip_max
        return float(np.median(good)), f, clip_max

    def auto_gain(self, gains=(40, 35, 30, 25, 20, 15, 10, 5, 0), chans=(5, 25, 45, 65, 83), max_dbfs=-15.0):
        """Najwieksze wzmocnienie, przy ktorym na kilku kanalach w pasmie nie ma obcinania,
        a ton jest <= max_dbfs (zapas na zmiany poziomu w pasmie i na odbicia od celu)."""
        self.tx.cmd(f"CW {chans[0]} {self.power}")
        for g in gains:
            self.setup(g)
            worst, clip_any, fs_ = -200.0, 0.0, []
            for k in chans:
                self.tx.cmd(f"CH {k}")
                self.sdr.cmd(f"FREQ {2400 + k - self.if_mhz}")
                time.sleep(0.02)
                x, _, clip = self.sdr.capture(self.n, self.rate)
                lo, hi = (self.if_mhz - 0.4) * 1e6, (self.if_mhz + 0.4) * 1e6
                pp, fp = tone(x, self.fs, lo, hi)
                pn, fn = tone(x, self.fs, -hi, -lo)
                self.sign = 1 if pp >= pn else -1
                worst, clip_any = max(worst, pp, pn), max(clip_any, clip)
                fs_.append(fp if pp >= pn else fn)
            if clip_any == 0 and worst <= max_dbfs:
                self.f_ref = float(np.median(fs_))
                return g, worst
        self.f_ref = float(np.median(fs_))
        return gains[-1], worst

    def sweep(self, progress=None, abort=None):
        P, F, clips = [], [], []
        t0 = time.time()
        self.tx.cmd(f"CW {int(self.chans[0])} {self.power}")
        for i, k in enumerate(self.chans):
            if abort is not None and abort():
                return None
            p, f, clip = self.step(int(k))
            P.append(p); F.append(f); clips.append(clip)
            if progress is not None and i % 10 == 9:
                progress(i + 1, len(self.chans))
        ok = np.array([p is not None for p in P])
        if ok.sum() < len(P) // 2:
            raise RuntimeError(f"za malo poprawnych krokow ({ok.sum()}/{len(P)}): sprawdz wzmocnienie i nadajnik")
        # odrzucone kroki zostaja na swoich miejscach jako NaN - scena i tlo maja te same kanaly
        return dict(chans=self.chans.tolist(), p_db=[np.nan if p is None else p for p in P], f_hz=F,
                    clip=float(max(clips)), seconds=time.time() - t0, bad=int((~ok).sum()))

    def timing(self):
        n = max(1, self.t["n"])
        return (f"na krok: nadajnik {1e3 * self.t['tx'] / n:.0f} ms, FREQ {1e3 * self.t['freq'] / n:.0f} ms, "
                f"zrzuty {1e3 * self.t['cap'] / n:.0f} ms; powtorzone zrzuty {self.t['retry']}, "
                f"kroki odrzucone {self.t['bad']}")


def range_profile(p_db, bg_db, chans, nfft=2048, rmax=15.0, rmin=0.8, offset=0.0):
    """Profil odleglosci z dwoch przemiatan (dB). Zwraca (R [m], profil [dB], R_piku, SNR_piku)."""
    chans = np.asarray(chans)
    k = np.arange(chans[0], chans[-1] + 1)
    d = 10 ** ((np.asarray(p_db, float) - np.asarray(bg_db, float)) / 10) - 1   # wzgledna zmiana mocy
    ok = np.isfinite(d)
    d = np.interp(k, chans[ok], d[ok])                              # spury i odrzucone kroki
    d = (d - d.mean()) * np.hanning(len(d))
    D = np.abs(np.fft.rfft(d, nfft))
    R = C * np.fft.rfftfreq(nfft, 1e6) / 2 + offset
    sel = (R <= rmax) & (R >= 0)
    R, D = R[sel], D[sel]
    prof = 20 * np.log10(D + 1e-12)
    search = np.flatnonzero(R >= rmin)
    i = search[np.argmax(D[search])]
    if 0 < i < len(D) - 1:                                          # interpolacja paraboliczna
        y0, y1, y2 = prof[i - 1], prof[i], prof[i + 1]
        den = y0 - 2 * y1 + y2
        r_pk = R[i] + (0.5 * (y0 - y2) / den if den else 0) * (R[1] - R[0])
    else:
        r_pk = R[i]
    snr = prof[i] - np.median(prof[search])
    return R, prof, float(r_pk), float(snr)


def load_cal():
    try:
        return float(json.load(open(CAL_FILE)).get("offset_m", 0.0))
    except Exception:
        return 0.0


def save_cal(offset):
    json.dump(dict(offset_m=offset, saved=time.strftime("%Y-%m-%d %H:%M:%S")), open(CAL_FILE, "w"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweeps", type=int, default=3)
    ap.add_argument("--gain", type=int, default=None, help="indeks wzmocnienia (domyslnie automatycznie)")
    ap.add_argument("--power", type=int, default=0, help="moc nRF24 0..3")
    ap.add_argument("--n", type=int, default=4096)
    ap.add_argument("--settle", type=float, default=0.005)
    ap.add_argument("--avg", type=int, default=2, help="zrzutow na krok (mediana)")
    a = ap.parse_args()
    sdr, tx = EspSdr(), Tx()
    try:
        print("INFO:", sdr.cmd("INFO", pre=b""), flush=True)
        sw = Sweeper(sdr, tx, power=a.power, n=a.n, settle=a.settle, avg=a.avg)
        if a.gain is None:
            g, lvl = sw.auto_gain()
            print(f"wzmocnienie {g}: ton max {lvl:.1f} dBFS na 5 kanalach, znak widma {sw.sign:+d}, "
                  f"ton przy {sw.f_ref / 1e3:.1f} kHz")
        else:
            sw.setup(a.gain)
        sweeps = []
        for s in range(a.sweeps):
            r = sw.sweep()
            sweeps.append(r)
            p = np.array(r["p_db"])
            print(f"przemiatanie {s + 1}: {r['seconds']:.2f} s ({1e3 * r['seconds'] / len(p):.0f} ms/krok), "
                  f"moc {np.nanmin(p):.1f}..{np.nanmax(p):.1f} dBFS, clip {100 * r['clip']:.2f}%, "
                  f"odrzucone kroki {r['bad']}")
        print(sw.timing())
        if len(sweeps) >= 2:
            dd = [np.array(sweeps[i + 1]["p_db"]) - np.array(sweeps[i]["p_db"]) for i in range(len(sweeps) - 1)]
            print("powtarzalnosc (rms roznicy kolejnych przemiatan): "
                  + ", ".join(f"{np.nanstd(x):.2f} dB" for x in dd))
            R, prof, rpk, snr = range_profile(sweeps[-1]["p_db"], sweeps[0]["p_db"], sweeps[0]["chans"])
            print(f"profil (scena wzgledem 1. przemiatania): pik {rpk:.2f} m, {snr:.1f} dB nad mediana")
    finally:
        try:
            tx.cmd("OFF")
        except Exception:
            pass
        sdr.close(); tx.close()
