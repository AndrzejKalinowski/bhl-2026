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


def tone(x, fs, f_lo, f_hi, snr=False):
    """Moc najsilniejszego tonu w pasmie [f_lo, f_hi] (dBFS, 0 = pelnoskalowy ton) i jego f.
    snr=True: dodatkowo wysokosc piku nad mediana widma [dB]."""
    n = len(x)
    w = np.hanning(n)
    X = np.abs(np.fft.fft((x - x.mean()) * w)) ** 2
    f = np.fft.fftfreq(n, 1 / fs)
    idx = np.flatnonzero((f >= f_lo) & (f <= f_hi))
    i = idx[np.argmax(X[idx])]
    p = X[max(i - 2, 0):i + 3].sum() / (w.sum() * 127.0) ** 2
    if snr:
        return 10 * np.log10(p + 1e-20), f[i], 10 * np.log10(X[i] / (np.median(X) + 1e-20))
    return 10 * np.log10(p + 1e-20), f[i]


def plan_segments(k_min=1, k_max=83, span=6, spacing=11, first_lo=2407):
    """Odbiornik stoi w kilku polozeniach (LO, MHz); w kazdym nadajnik przechodzi przez kanaly
    LO-span..LO+span (bez samego LO - tam jest DC odbiornika). Sasiednie segmenty maja 2 wspolne
    kanaly do zszycia skoku wzmocnienia po przestrojeniu odbiornika (zmierzone ~1 dB)."""
    segs, lo = [], first_lo
    while lo - span <= 2400 + k_max:
        ks = [m - 2400 for m in range(lo - span, lo + span + 1)
              if m != lo and k_min <= m - 2400 <= k_max and m not in SPURS_MHZ]
        if ks:
            segs.append((lo, ks))
        lo += spacing
    return segs


class Sweeper:
    def __init__(self, sdr, tx, power=0, n=2048, rate=6, fs=16e6, if_mhz=2, settle=0.005,
                 avg=5, chans=range(1, 84)):
        self.sdr, self.tx, self.power = sdr, tx, power
        self.n, self.rate, self.fs, self.if_mhz, self.settle, self.avg = n, rate, fs, if_mhz, settle, avg
        self.plan = plan_segments(min(chans), max(chans))
        self.chans = np.array(sorted({k for _, ks in self.plan for k in ks}))
        self.gain = None
        self.sign = 1                     # +1: ton na +IF; -1: widmo odwrocone (wykrywane w auto_gain)
        self.f_ref = None                 # polozenie tonu przy IF = if_mhz [Hz] (z auto_gain)
        self.off = None                   # odchylka kwarcow TX-RX [Hz] (ton = IF + off)
        self.seg_off = []                 # ostatnie skoki wzmocnienia miedzy segmentami [dB]
        self.t = dict(tx=0.0, freq=0.0, cap=0.0, n=0, retry=0, bad=0)

    def setup(self, gain):
        self.sdr.cmd("FOFS 0")
        self.sdr.cmd(f"GAIN MANUAL {gain}")
        self.gain = gain

    def auto_gain(self, gains=(40, 35, 30, 25, 20, 15, 10, 5, 0), chans=(5, 25, 45, 65, 83), max_dbfs=-20.0):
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
                break
        self.f_ref = float(np.median(fs_))
        self.off = self.sign * self.f_ref - self.if_mhz * 1e6
        return g, worst

    def measure(self, k, lo):
        """Krok przy stojacym odbiorniku: CH k, mediana z avg poprawnych zrzutow (ton w oknie
        +-40 kHz wokol oczekiwanego miejsca, bez obcinania, wyraznie nad szumem)."""
        t0 = time.perf_counter()
        self.tx.cmd(f"CH {k}")
        t1 = time.perf_counter()
        time.sleep(self.settle)
        if_hz = (2400 + k - lo) * 1e6
        if self.off is None:                                  # bez auto_gain: szukaj szeroko
            fe, win = self.sign * if_hz, 400e3
        else:
            fe, win = self.sign * (if_hz + self.off), 40e3
        good, clip_max = [], 0.0
        for _ in range(self.avg + 3):
            x, _, clip = self.sdr.capture(self.n, self.rate)
            p, f, snr = tone(x, self.fs, fe - win, fe + win, snr=True)
            clip_max = max(clip_max, clip)
            if clip == 0 and snr > 25:
                good.append(p)
                if self.off is None:
                    self.off = self.sign * f - if_hz
                    fe, win = f, 40e3
                if len(good) >= self.avg:
                    break
            else:
                self.t["retry"] += 1
                time.sleep(0.003)
        self.t["tx"] += t1 - t0; self.t["cap"] += time.perf_counter() - t1; self.t["n"] += 1
        if not good:
            self.t["bad"] += 1
            return None, clip_max
        return float(np.median(good)), clip_max

    def sweep(self, progress=None, abort=None):
        t0 = time.time()
        self.tx.cmd(f"CW {int(self.chans[0])} {self.power}")
        vals, clips, done = {}, [0.0], 0
        nsteps = sum(len(ks) for _, ks in self.plan)
        for j, (lo, ks) in enumerate(self.plan):
            tf = time.perf_counter()
            self.sdr.cmd(f"FREQ {lo}")
            self.sdr.cmd(f"GAIN MANUAL {self.gain}")
            time.sleep(0.01)
            self.t["freq"] += time.perf_counter() - tf
            for k in ks:
                if abort is not None and abort():
                    return None
                p, clip = self.measure(k, lo)
                clips.append(clip)
                vals.setdefault(k, []).append((j, p))
                done += 1
                if progress is not None and done % 10 == 0:
                    progress(done, nsteps)
        # zszywanie: skok wzmocnienia segmentu j wzgledem j-1 z kanalow wspolnych
        off = np.zeros(len(self.plan))
        for j in range(1, len(self.plan)):
            dif = [dict(lst).get(j - 1) - dict(lst).get(j) for lst in vals.values()
                   if dict(lst).get(j - 1) is not None and dict(lst).get(j) is not None]
            off[j] = off[j - 1] + (float(np.median(dif)) if dif else 0.0)
        self.seg_off = np.diff(off).tolist()
        P = []
        for k in self.chans:
            v = [p + off[j] for j, p in vals.get(int(k), []) if p is not None]
            P.append(float(np.mean(v)) if v else np.nan)
        P = np.array(P)
        bad = int(np.isnan(P).sum())
        if bad > len(P) // 2:
            raise RuntimeError(f"za malo poprawnych krokow ({len(P) - bad}/{len(P)}): sprawdz wzmocnienie i nadajnik")
        # odrzucone kroki zostaja na swoich miejscach jako NaN - scena i tlo maja te same kanaly
        return dict(chans=self.chans.tolist(), p_db=P.tolist(), clip=float(max(clips)),
                    seconds=time.time() - t0, bad=bad, seg_off=[round(x, 2) for x in self.seg_off])

    def timing(self):
        n = max(1, self.t["n"])
        return (f"na krok: nadajnik {1e3 * self.t['tx'] / n:.0f} ms, zrzuty {1e3 * self.t['cap'] / n:.0f} ms; "
                f"przestrojenia odbiornika lacznie {self.t['freq']:.1f} s; powtorzone zrzuty {self.t['retry']}, "
                f"kroki odrzucone {self.t['bad']}; skoki miedzy segmentami (ostatnie): "
                + " ".join(f"{x:+.1f}" for x in self.seg_off) + " dB")


def range_profile(p_db, bg_db, chans, nfft=2048, rmax=15.0, rmin=1.0, offset=0.0):
    """Profil odleglosci z dwoch przemiatan (dB). Zwraca (R [m], profil [dB], R_piku, SNR_piku)."""
    chans = np.asarray(chans)
    k = np.arange(chans[0], chans[-1] + 1)
    d = 10 ** ((np.asarray(p_db, float) - np.asarray(bg_db, float)) / 10) - 1   # wzgledna zmiana mocy
    ok = np.isfinite(d)
    d = np.interp(k, chans[ok], d[ok])                              # spury i odrzucone kroki
    d = d - np.polyval(np.polyfit(k, d, 1), k)                      # powolny dryf poziomu w czasie przemiatania
    d = d * np.hanning(len(d))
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
        delta = 0.5 * (y0 - y2) / den if den < 0 else 0.0          # tylko prawdziwe maksimum
        r_pk = R[i] + float(np.clip(delta, -0.5, 0.5)) * (R[1] - R[0])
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
    ap.add_argument("--n", type=int, default=2048)
    ap.add_argument("--settle", type=float, default=0.005)
    ap.add_argument("--avg", type=int, default=5, help="zrzutow na krok (mediana)")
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
        sweeps, t_start = [], time.time()
        for s in range(a.sweeps):
            r = sw.sweep()
            sweeps.append(r)
            p = np.array(r["p_db"])
            print(f"przemiatanie {s + 1} (t = {time.time() - t_start:.0f} s): {r['seconds']:.2f} s, "
                  f"moc srednia {np.nanmean(p):.1f} dBFS ({np.nanmin(p):.1f}..{np.nanmax(p):.1f}), "
                  f"clip {100 * r['clip']:.2f}%, odrzucone kroki {r['bad']}", flush=True)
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
