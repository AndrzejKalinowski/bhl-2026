#!/usr/bin/env python3
"""Wykrywanie oddechu z amplitudy przecieku |z| (tryb "Oddech" podgladu).

Echo klatki piersiowej B dodaje sie do przecieku C: |C + B e^{j phi(t)}| ~ |C| (1 + eps |sin a| ...),
gdzie phi = 4 pi d(t) / lambda zmienia sie z oddechem, eps = |B|/|C|, a - kat miedzy wektorami.
Faza |z| jest bezuzyteczna (szum fazy oscylatorow 0,1-2 Hz >> faza oddechu), wiec liczymy tylko
amplitude: modulacja 0,1-0,6 Hz = oddech.

Tempo: widmo z okna (domyslnie 30 s) pasma 0,08-0,8 Hz, szczyt w zakresie tempa, interpolacja.
Pewnosc: szczyt wzgledem mediany widma w 0,05-1,5 Hz (dB).
Ruch klatki: d_pp >= lambda/(4 pi) * m_pp / eps (rowne przy |sin a| = 1; typowo ~1,5x wiecej),
eps z rownania radarowego dla podanej odleglosci osoby (K kalibrowane z zasiegu ~5 m).
"""
import numpy as np
from scipy import signal as sg

LAM = 3e8 / 2483e6
K_DB = 55.0                    # izolacja + zyski anten [dB] - zgrubnie z obserwacji zasiegu (52..61)
SIGMA_CHEST = 0.3              # skuteczna powierzchnia odbicia klatki piersiowej [m^2]


def eps_model(r_m):
    """Echo klatki wzgledem przecieku (amplitudowo) z rownania radarowego."""
    e_dbc = K_DB - 51.34 + 10 * np.log10(SIGMA_CHEST) - 40 * np.log10(max(r_m, 0.2))
    return 10 ** (e_dbc / 20)


class Breath:
    def __init__(self, fs=10.0, keep_s=120):
        self.fs = fs
        self.amp = np.zeros(0)                     # |z| usrednione do fs
        self.keep = int(keep_s * fs)
        self.t = 0.0
        self.state = "szukam"
        self.last_ok = None                        # czas ostatniego pewnego oddechu
        self.seen = False                          # czy oddech byl juz wykryty (warunek alarmu)
        self.hist = []                             # (t, bpm, q)
        self.sos = sg.butter(2, [0.08, 0.8], "bandpass", fs=fs, output="sos")

    def add(self, z, fd=500.0):
        """z: zespolony sygnal po DSP (fd S/s) z jednego bloku."""
        q = int(fd / self.fs)
        a = np.abs(z[: len(z) // q * q]).reshape(-1, q).mean(1)
        self.amp = np.concatenate([self.amp, a])[-self.keep:]
        self.t += len(a) / self.fs

    def analyse(self, win_s=30.0, bpm_min=6.0, bpm_max=36.0, thr_db=10.0, apnea_s=12.0, r_m=1.5):
        n = int(win_s * self.fs)
        if len(self.amp) < max(n // 2, int(10 * self.fs)):
            return dict(state="zbieram dane", ready=False, need_s=round((max(n // 2, 100) - len(self.amp)) / self.fs, 1))
        x = self.amp[-n:]
        m = x / x.mean() - 1.0                             # modulacja wzgledna
        m = sg.detrend(m)
        y = sg.sosfiltfilt(self.sos, m)                    # pasmo oddechu
        nfft = 4096
        w = np.hanning(len(m))
        P = np.abs(np.fft.rfft(m * w, nfft)) ** 2
        f = np.fft.rfftfreq(nfft, 1 / self.fs)
        band = (f >= bpm_min / 60) & (f <= bpm_max / 60)
        ref = (f >= 0.05) & (f <= 1.5)
        i = np.flatnonzero(band)[np.argmax(P[band])]
        if 0 < i < len(P) - 1:                             # interpolacja paraboliczna (w dB)
            y0, y1, y2 = 10 * np.log10(P[i - 1:i + 2] + 1e-30)
            den = y0 - 2 * y1 + y2
            di = float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5)) if den < 0 else 0.0
        else:
            di = 0.0
        f_pk = f[i] + di * (f[1] - f[0])
        q_db = float(10 * np.log10(P[i] / (np.median(P[ref]) + 1e-30)))
        m_pp = float(2 * np.sqrt(2) * y.std())             # glebokosc modulacji p-p (sinusoida)
        ok = q_db >= thr_db
        now = self.t
        if ok:
            self.last_ok, self.seen = now, True
            self.state = "oddycha"
            self.hist.append((round(now, 1), round(60 * f_pk, 1), round(q_db, 1)))
            self.hist = self.hist[-600:]
        elif self.seen and self.last_ok is not None and now - self.last_ok > apnea_s:
            self.state = "BEZDECH"
        elif not self.seen:
            self.state = "szukam"
        eps = eps_model(r_m)
        d_min = LAM / (4 * np.pi) * m_pp / eps * 1e3          # mm, przy |sin a| = 1
        sel = f <= 1.0
        nw = min(len(y), int(30 * self.fs))
        return dict(state=self.state, ready=True, bpm=round(60 * f_pk, 1), q=round(q_db, 1), ok=bool(ok),
                    m_pp=round(100 * m_pp, 3), d_min=round(d_min, 2), d_typ=round(1.5 * d_min, 2),
                    eps_db=round(20 * np.log10(eps), 1), apnea_in=None if self.last_ok is None else
                    round(max(0.0, apnea_s - (now - self.last_ok)), 1),
                    wave=np.round(100 * y[-nw:], 3).tolist(),
                    spec_f=np.round(f[sel][::4], 3).tolist(),
                    spec=np.round(10 * np.log10(P[sel][::4] / (np.median(P[ref]) + 1e-30)), 1).tolist(),
                    hist=self.hist[-300:])


if __name__ == "__main__":                                 # test na sygnale syntetycznym
    rng = np.random.default_rng(0)
    fd = 500.0
    for bpm, depth, noise in [(15, 0.02, 0.005), (24, 0.01, 0.005), (12, 0.0, 0.005)]:
        b = Breath()
        t = np.arange(int(60 * fd)) / fd
        amp = 1 + depth * np.sin(2 * np.pi * bpm / 60 * t) + 0.003 * np.sin(2 * np.pi * 0.01 * t)
        z = amp * np.exp(1j * rng.normal(0, 0.3, len(t))) + noise * (rng.normal(size=len(t)) + 1j * rng.normal(size=len(t)))
        for k in range(len(t) // 50):
            b.add(z[k * 50:(k + 1) * 50])
        r = b.analyse()
        print(f"prawda {bpm} /min, gleb. {100 * depth:.1f}%: wynik {r['bpm']} /min, pewnosc {r['q']} dB, "
              f"stan {r['state']}, m_pp {r['m_pp']}%, ruch klatki >= {r['d_min']} mm")
