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
    wiec staly f0 po kilku sekundach wyprowadza go poza filtr 200 Hz, a PLL o pasmie 2 Hz nie
    nadaza za takim narostem. Mieszacz odejmuje wiec chirp f(t) = f0 + rate*t, a f0 i rate
    bierze z bezwzglednej fazy przecieku: faza mieszacza w chwilach probek po decymacji
    + resztkowa faza sygnalu po decymacji = faza przecieku. Do ostatnich hist_s sekund tej fazy
    dopasowuje parabole i ekstrapoluje ja na nastepny blok (bez petli i bez sumowania
    poprawek, wiec nie ma sie co rozbujac). Dziala dla dowolnej dlugosci bloku (takze 0,1 s
    do podgladu na zywo), bo nie mierzy tonu w samym bloku.
    Akwizycja (pierwszy blok albo zgubiony ton): FFT surowego bloku.
    """
    def __init__(self, fs, fd=500.0, hist_s=1.0):
        self.fs, self.fd = fs, fd
        self.q = int(round(fs / fd))   # musi zgadzac sie z decymacja RadarDSP (10 * 50)
        self.ph = 0.0                  # faza mieszacza [rad], bez zawijania (float64)
        self.f0 = None                 # czestotliwosc przecieku na poczatku nastepnego bloku [Hz]
        self.rate = 0.0                # narost czestotliwosci [Hz/s]
        self.k = 0                     # licznik surowych probek (wyrownanie z decymacja)
        self.nhist = int(hist_s * fd)
        self.mph = np.zeros(0)         # faza mieszacza w chwilach probek po decymacji
        self.pend = np.zeros(0)        # j.w. dla biezacego bloku, czeka na feedback()
        self.hist = np.zeros(0, np.complex64)

    def __call__(self, x):
        if self.f0 is None:                                       # akwizycja
            self.f0, self.rate = find_tone(x, self.fs), 0.0
            self.mph, self.hist = self.mph[:0], self.hist[:0]
        n = len(x)
        f = self.f0 + self.rate * (np.arange(n) / self.fs)
        ph = self.ph + 2 * np.pi * np.cumsum(f) / self.fs
        self.pend = ph[(-self.k) % self.q::self.q]                # te same probki co w Decim
        self.k += n
        self.ph = float(ph[-1])
        self.f0 += self.rate * n / self.fs
        return x * np.exp(-1j * ph)

    def feedback(self, y):
        """y: sygnal po mieszaniu i decymacji (fd S/s) z biezacego bloku."""
        m = min(len(y), len(self.pend))
        self.mph = np.concatenate([self.mph, self.pend[:m]])[-self.nhist:]
        self.hist = np.concatenate([self.hist, y[:m]])[-self.nhist:]
        if len(self.hist) < self.nhist // 4:
            return
        absph = self.mph + np.unwrap(np.angle(self.hist))        # bezwzgledna faza przecieku
        absph -= absph[-1]                                        # duze wartosci psuja polyfit
        t = (np.arange(len(absph)) - (len(absph) - 1)) / self.fd  # <= 0, ostatnia probka = 0
        t_next = ((self.k - 1) % self.q + 1) / self.fs            # od ostatniej probki do nast. bloku
        if len(absph) < self.nhist // 2:                          # krotka historia: tylko prosta
            a2, (a1, _) = 0.0, np.polyfit(t, absph, 1)
        else:
            a2, a1, _ = np.polyfit(t, absph, 2)
        f_new = (a1 + 2 * a2 * t_next) / (2 * np.pi)
        if abs(f_new - self.f0) > 100:                            # ton uciekl - akwizycja od nowa
            self.f0 = None
            return
        self.f0, self.rate = f_new, a2 / np.pi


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
    def __init__(self, fs=250e3, pll_bw=5.0, mti_fc=3.0):
        self.fs, self.fd = fs, fs / 500                # 500 S/s po decymacji
        self.mix = Mixer(fs, self.fd)
        self.d1 = Decim(10e3, fs, 10)                  # 250k -> 25k
        self.d2 = Decim(200, fs / 10, 50)              # 25k  -> 500
        self.pll = PLL(pll_bw, self.fd)
        self.hp = HP(mti_fc, self.fd)

    def process(self, x):
        """Blok IQ 250 kS/s -> (z: zespolony po PLL, m: po MTI), oba 500 S/s.
        Dlugosc bloku dowolna, byle wielokrotnosc 500 probek (np. 0,1 s do podgladu na zywo)."""
        x = iq_fix(x)
        y = self.d2(self.d1(self.mix(x)))
        self.mix.feedback(y)
        z = self.pll(y)
        return z, self.hp(z)
