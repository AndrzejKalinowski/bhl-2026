"""DSP radaru CW na Raspberry Pi - wersja strumieniowa (stan zachowany miedzy blokami).

Wejscie: bloki IQ 250 kS/s (complex64) z rtl_tcp. Lancuch:
  IQ fix -> mieszanie sledzace (ton przecieku -> 0 Hz, co blok) -> decymacja 500x -> PLL na przecieku
  -> (a) MTI + spektrogram Dopplera  (b) amplituda |y| do oddechu
"""
import math

import numpy as np
from scipy import signal as sg


def iq_fix(x):
    """Korekcja niezrownowazenia IQ (Gram-Schmidt). Bez niej cel ma 'ducha' przy -f_d."""
    I, Q = x.real - x.real.mean(), x.imag - x.imag.mean()
    Q = Q - np.mean(I * Q) / np.mean(I * I) * I
    Q *= np.sqrt(np.mean(I * I) / np.mean(Q * Q))
    return (I + 1j * Q).astype(np.complex64)


def find_tone(x, fs, n=None):
    """Czestotliwosc najsilniejszego tonu (przecieku), interpolacja paraboliczna.
    n = liczba probek z poczatku x (domyslnie caly x)."""
    n = len(x) if n is None else min(n, len(x))
    X = 20 * np.log10(np.abs(np.fft.fft(x[:n] * np.hanning(n))) + 1e-12)
    i = int(np.argmax(X))
    a, b, c = X[i - 1], X[i], X[(i + 1) % n]
    d = 0.5 * (a - c) / (a - 2 * b + c)
    return np.fft.fftfreq(n, 1 / fs)[i] + d * fs / n


class Mixer:
    """Mieszacz sledzacy przeciek: mnozenie przez exp(-j*phi(t)) z ciagla faza miedzy blokami.

    Ton przecieku dryfuje (zmierzone 1-5 kHz/min = do ok. 80 Hz/s po wlaczeniu nadajnika),
    wiec staly f0 z pierwszego bloku po kilku sekundach wyprowadza go poza filtr 200 Hz,
    a PLL o pasmie 2 Hz nie nadaza za takim narostem. Dlatego w kazdym bloku czestotliwosc
    mierzona jest osobno w obu polowkach i mieszacz odejmuje liniowy chirp f(t) = f_a + rate*t;
    PLL dostaje tylko male resztki.
    """
    def __init__(self, fs):
        self.fs, self.ph = fs, 0.0
        self.f0 = None      # ostatnia zmierzona czestotliwosc przecieku [Hz] (diagnostyka)
        self.rate = 0.0     # ostatni narost czestotliwosci [Hz/s] (diagnostyka)

    def __call__(self, x):
        n, h = len(x), len(x) // 2
        fa, fb = find_tone(x[:h], self.fs), find_tone(x[h:], self.fs)
        self.rate = (fb - fa) / (h / self.fs)
        t = np.arange(n) / self.fs - h / 2 / self.fs           # czas wzgledem srodka 1. polowki
        ph = self.ph + 2 * np.pi * np.cumsum(fa + self.rate * t) / self.fs
        self.ph = float(ph[-1] % (2 * np.pi))
        self.f0 = fb
        return x * np.exp(-1j * ph)


class Decim:
    """Filtr antyaliasingowy + co q-ta probka, ze stanem filtra i fazy decymacji."""
    def __init__(self, f_stop, fs, q, order=8):
        self.sos = sg.cheby2(order, 80, f_stop, fs=fs, output='sos')
        self.zi = np.zeros((self.sos.shape[0], 2), complex)
        self.q, self.g = q, 0

    def __call__(self, x):
        y, self.zi = sg.sosfilt(self.sos, x, zi=self.zi)
        out = y[(-self.g) % self.q::self.q]
        self.g += len(x)
        return out


class PLL:
    """PLL 2. rzedu zatrzaskujacy faze przecieku (dryf kwarcow TX/RX + wolny szum fazowy).
    Ponizej pasma bw usuwa tez skladowa kwadraturowa celu -> tam zostaje tylko AM."""
    def __init__(self, bw, fs, zeta=0.707):
        wn = 2 * bw / (zeta + 1 / (4 * zeta))          # rad/s z pasma szumowego Bn [Hz]
        T = 1 / fs
        self.kp, self.ki = 2 * zeta * wn * T, (wn * T) ** 2
        self.th = self.w = 0.0

    def __call__(self, y):
        out = np.empty_like(y)
        th, w, kp, ki = self.th, self.w, self.kp, self.ki
        for i, s in enumerate(y):
            v = s * complex(math.cos(th), -math.sin(th))
            out[i] = v
            e = math.atan2(v.imag, v.real)
            w += ki * e
            th += w + kp * e
        self.th, self.w = th % (2 * np.pi), w
        return out


class HP:
    """MTI: gornoprzepustowy ze stanem - wycina przeciek i nieruchomy clutter."""
    def __init__(self, fc, fs):
        self.sos = sg.butter(2, fc, 'highpass', fs=fs, output='sos')
        self.zi = np.zeros((self.sos.shape[0], 2), complex)

    def __call__(self, x):
        y, self.zi = sg.sosfilt(self.sos, x, zi=self.zi)
        return y


class RadarDSP:
    def __init__(self, fs=250e3, pll_bw=2.0, mti_fc=3.0):
        self.fs, self.fd = fs, fs / 500                # 500 S/s po decymacji
        self.mix = Mixer(fs)
        self.d1 = Decim(10e3, fs, 10)                  # 250k -> 25k
        self.d2 = Decim(200, fs / 10, 50)              # 25k  -> 500
        self.pll = PLL(pll_bw, self.fd)
        self.hp = HP(mti_fc, self.fd)

    def process(self, x):
        """Blok IQ 250 kS/s -> (z: zespolony po PLL, m: po MTI), oba 500 S/s."""
        x = iq_fix(x)
        y =self.d2(self.d1(self.mix(x)))
        z = self.pll(y)
        return z, self.hp(z)
