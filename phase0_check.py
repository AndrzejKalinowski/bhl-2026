#!/usr/bin/env python3
"""Etap 0/1: test toru CW nRF24 -> ESP32-S3 (esp-sdr-bridge, rtl_tcp).

Odbiornik stroi sie --offset ponizej nadajnika, wiec ton wychodzi w okolicy +offset,
przesuniety o sumaryczna odchylke kwarcow (zmierzona: ok. -51 kHz, ok. 21 ppm).
Domyslne 100 kHz trzyma ton z dala od DC; przy 50 kHz ton wypadal przy 0 Hz.

Skrypt mierzy na blokach 0,5 s:
  - czestotliwosc tonu (interpolacja paraboliczna) -> dryf kwarcow w Hz/min
  - poziom tonu w dBFS i SNR na bin
  - procent probek obcietych (0 lub 255) -> saturacja
Na koniec sprawdza orientacje widma: przestraja odbiornik o --flip-step w dol
i patrzy, w ktora strone przesunie sie ton (pojedynczy pomiar tego nie rozstrzyga,
bo odchylka kwarcow moze byc wieksza niz offset).

Uzycie:
  esp-sdr-bridge --port /dev/ttyACM1 --rtltcp 127.0.0.1:1234 --spyserver "" --gain 15   # osobny terminal
  python3 tx.py "CW 83 0"
  python3 phase0_check.py --save cw_test.npy
"""
import argparse

import numpy as np

from rtltcp import RtlTcp

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1234)
ap.add_argument("--tx", type=float, default=2483e6, help="czestotliwosc nadajnika [Hz]")
ap.add_argument("--offset", type=float, default=100e3, help="odstrojenie RX ponizej TX [Hz]")
ap.add_argument("--fs", type=float, default=250e3, help="probkowanie [S/s]")
ap.add_argument("--blocks", type=int, default=20)
ap.add_argument("--block", type=float, default=0.5, help="dlugosc bloku [s]")
ap.add_argument("--flip-step", type=float, default=20e3,
                help="przestrojenie do testu orientacji widma [Hz], 0 = bez testu")
ap.add_argument("--save", default="", help="zapis surowego IQ do .npy")
a = ap.parse_args()

sdr = RtlTcp(a.host, a.port)
print(f"Polaczono: tuner={sdr.tuner}, gains={sdr.ngains}")
sdr.set_sample_rate(int(a.fs))
rx_freq = a.tx - a.offset
sdr.set_freq(int(rx_freq))
sdr.flush(0.5)

N = int(a.fs * a.block)
w = np.hanning(N).astype(np.float32)
f = np.fft.fftshift(np.fft.fftfreq(N, 1 / a.fs))
df = a.fs / N


def measure(u):
    """Czestotliwosc i poziom najsilniejszego tonu, SNR na bin, % obcietych probek."""
    clip = 100 * np.mean((u == 0) | (u == 255))
    x = RtlTcp.u8_to_iq(u)
    X = np.fft.fftshift(np.fft.fft(x * w))
    P = 20 * np.log10(np.abs(X) / w.sum() + 1e-12)   # 0 dBFS = pelnoskalowy ton zespolony
    i = int(np.argmax(P))
    if 0 < i < N - 1:                                  # interpolacja paraboliczna piku
        y0, y1, y2 = P[i - 1], P[i], P[i + 1]
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    else:
        d = 0.0
    return x, f[i] + d * df, P[i], P[i] - np.median(P), clip


rows, raw = [], []
print(f"{'t[s]':>6} {'f_ton[Hz]':>12} {'P[dBFS]':>8} {'SNR/bin':>8} {'clip[%]':>8}")
for k in range(a.blocks):
    t = k * N / a.fs          # czas z licznika probek (strumien bez przerw), nie z zegara
    x, f_tone, p, snr, clip = measure(sdr.read_u8(N))
    if a.save:
        raw.append(x)
    rows.append((t, f_tone, p, snr, clip))
    print(f"{t:6.1f} {f_tone:12.1f} {p:8.1f} {snr:8.1f} {clip:8.3f}")

# Orientacja widma: RX nizej o step -> przy normalnym widmie ton rosnie o +step
flip = None
if a.flip_step:
    def tone_now():
        return np.median([measure(sdr.read_u8(N))[1] for _ in range(3)])
    sdr.flush(0.2)
    f_a = tone_now()
    sdr.set_freq(int(rx_freq - a.flip_step)); sdr.flush(0.5)
    f_b = tone_now()
    sdr.set_freq(int(rx_freq)); sdr.flush(0.5)
    f_c = tone_now()
    shift = f_b - (f_a + f_c) / 2      # srednia przed/po kompensuje dryf w trakcie testu
    flip = (shift, abs(shift - a.flip_step) < 0.25 * a.flip_step,
            abs(shift + a.flip_step) < 0.25 * a.flip_step)

sdr.close()
r = np.array(rows)
drift = np.polyfit(r[:, 0], r[:, 1], 1)[0] * 60
level = r[:, 2].mean()

print("\n=== Podsumowanie ===")
print(f"Ton srednio: {r[:, 1].mean():+.1f} Hz -> odchylka kwarcow {r[:, 1].mean() - a.offset:+.0f} Hz "
      f"({(r[:, 1].mean() - a.offset) / a.tx * 1e6:+.1f} ppm)")
print(f"Dryf: {drift:+.1f} Hz/min, rozrzut: {r[:, 1].std():.1f} Hz")
print(f"Poziom: {level:.1f} dBFS, SNR/bin: {r[:, 3].mean():.1f} dB, clip max: {r[:, 4].max():.3f}%")

ok = True
if flip:
    shift, normal, inverted = flip
    if normal:
        print(f"Widmo: normalne (przestrojenie o -{a.flip_step / 1e3:.0f} kHz przesunelo ton o {shift:+.0f} Hz)")
    elif inverted:
        print(f"UWAGA: widmo odwrocone (ton przesunal sie o {shift:+.0f} Hz) - w DSP uzywaj np.conj(x)")
    else:
        print(f"UWAGA: test orientacji niejednoznaczny (przesuniecie {shift:+.0f} Hz) - "
              f"czy to na pewno ton nRF24?")
if abs(r[:, 1].mean()) < 5e3:
    print("UWAGA: ton blisko DC (< 5 kHz) - zmien --offset")
if r[:, 4].max() > 0.1:
    print("FAIL: saturacja - zmniejsz --gain mostka, moc nRF24 albo oddal anteny"); ok = False
if level > -6:
    print("FAIL: ton za blisko pelnej skali (> -6 dBFS)"); ok = False
elif level > -12:
    print("UWAGA: malo zapasu (> -12 dBFS) - poziom rosnie przy nagrzewaniu, rozwaz nizszy --gain")
if level < -40:
    print("UWAGA: ton slaby (< -40 dBFS) - zwieksz --gain albo moc"); ok = False
if r[:, 3].mean() < 40:
    print("UWAGA: SNR/bin < 40 dB - sprawdz czy to na pewno ton nRF24 (wylacz nadajnik: OFF)")
if abs(drift) > 600:
    print("UWAGA: dryf > 10 Hz/s - nadajnik pewnie sie jeszcze nagrzewa (odczekaj 10-15 min)")
print("G1:", "ZALICZONE" if ok else "do poprawy")

if a.save:
    np.save(a.save, np.concatenate(raw))
    print(f"Zapisano {a.save} ({a.fs:.0f} S/s, complex64)")
