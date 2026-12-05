#!/usr/bin/env python3
"""Etap 0/1: test toru CW nRF24 -> ESP32-S3 (esp-sdr-bridge, rtl_tcp).

Odbiornik stroi sie --offset ponizej nadajnika, wiec ton powinien wyjsc na +offset
(daleko od resztkowego DC). Skrypt mierzy na blokach 0,5 s:
  - czestotliwosc tonu (interpolacja paraboliczna) -> dryf kwarcow w Hz/min
  - poziom tonu w dBFS i SNR na bin
  - procent probek obcietych (0 lub 255) -> saturacja
  - czy widmo nie jest odwrocone (ton na -offset zamiast +offset)

Uzycie:
  esp-sdr-bridge --port /dev/ttyACM0 --rtltcp 0.0.0.0:1234 --gain 60   # w osobnym terminalu
  python3 phase0_check.py --save cw_test.npy
"""
import argparse
import time

import numpy as np

from rtltcp import RtlTcp

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1234)
ap.add_argument("--tx", type=float, default=2483e6, help="czestotliwosc nadajnika [Hz]")
ap.add_argument("--offset", type=float, default=50e3, help="odstrojenie RX ponizej TX [Hz]")
ap.add_argument("--fs", type=float, default=250e3, help="probkowanie [S/s]")
ap.add_argument("--blocks", type=int, default=20)
ap.add_argument("--block", type=float, default=0.5, help="dlugosc bloku [s]")
ap.add_argument("--save", default="", help="zapis surowego IQ do .npy")
a = ap.parse_args()

sdr = RtlTcp(a.host, a.port)
print(f"Polaczono: tuner={sdr.tuner}, gains={sdr.ngains}")
sdr.set_sample_rate(int(a.fs))
sdr.set_freq(int(a.tx - a.offset))
sdr.flush(0.5)

N = int(a.fs * a.block)
w = np.hanning(N).astype(np.float32)
f = np.fft.fftshift(np.fft.fftfreq(N, 1 / a.fs))
df = a.fs / N
rows, raw = [], []
t0 = time.time()

print(f"{'t[s]':>6} {'f_ton[Hz]':>12} {'P[dBFS]':>8} {'SNR/bin':>8} {'clip[%]':>8}")
for k in range(a.blocks):
    u = sdr.read_u8(N)
    t = k * N / a.fs          # czas z licznika probek (strumien bez przerw), nie z zegara
    clip = 100 * np.mean((u == 0) | (u == 255))
    x = RtlTcp.u8_to_iq(u)
    if a.save:
        raw.append(x)
    X = np.fft.fftshift(np.fft.fft(x * w))
    P = 20 * np.log10(np.abs(X) / w.sum() + 1e-12)   # 0 dBFS = pelnoskalowy ton zespolony
    i = int(np.argmax(P))
    if 0 < i < N - 1:                                  # interpolacja paraboliczna piku
        y0, y1, y2 = P[i - 1], P[i], P[i + 1]
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    else:
        d = 0.0
    f_tone = f[i] + d * df
    snr = P[i] - np.median(P)
    rows.append((t, f_tone, P[i], snr, clip))
    print(f"{t:6.1f} {f_tone:12.1f} {P[i]:8.1f} {snr:8.1f} {clip:8.3f}")

sdr.close()
r = np.array(rows)
drift = np.polyfit(r[:, 0], r[:, 1], 1)[0] * 60

print("\n=== Podsumowanie ===")
print(f"Ton srednio: {r[:, 1].mean():+.1f} Hz (oczekiwane ok. {+a.offset:+.0f} Hz +/- offset kwarcow)")
print(f"Dryf: {drift:+.1f} Hz/min, rozrzut: {r[:, 1].std():.1f} Hz")
print(f"Poziom: {r[:, 2].mean():.1f} dBFS, SNR/bin: {r[:, 3].mean():.1f} dB, clip max: {r[:, 4].max():.3f}%")

ok = True
if abs(r[:, 1].mean() + a.offset) < abs(r[:, 1].mean() - a.offset):
    print("UWAGA: ton blizej -offset -> widmo odwrocone, w DSP uzywaj np.conj(x)")
if r[:, 4].max() > 0.1:
    print("FAIL: saturacja - zmniejsz --gain mostka, moc nRF24 albo oddal anteny"); ok = False
if r[:, 2].mean() > -6:
    print("FAIL: ton za blisko pelnej skali (> -6 dBFS)"); ok = False
if r[:, 2].mean() < -40:
    print("UWAGA: ton slaby (< -40 dBFS) - zwieksz --gain albo moc"); ok = False
if r[:, 3].mean() < 40:
    print("UWAGA: SNR/bin < 40 dB - sprawdz czy to na pewno ton nRF24 (wylacz nadajnik: OFF)")
print("G1:", "ZALICZONE" if ok else "do poprawy")

if a.save:
    np.save(a.save, np.concatenate(raw))
    print(f"Zapisano {a.save} ({a.fs:.0f} S/s, complex64)")
