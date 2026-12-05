#!/usr/bin/env python3
"""Nagranie sceny radaru do recordings/<czas>_<etykieta>.npy (+ .json z parametrami).

Wymaga dzialajacego mostka (./radar_up.sh). Odliczanie z dzwiekiem terminala,
potem ciagly odczyt IQ; postep co 5 s, zeby osoba w scenie wiedziala, kiedy co robic.

Uzycie: python3 record.py chod --seconds 30 --gain 5
"""
import argparse
import json
import os
import time

import numpy as np

from rtltcp import RtlTcp

ap = argparse.ArgumentParser()
ap.add_argument("label", help="etykieta sceny, np. pusta / reka / chod")
ap.add_argument("--seconds", type=float, default=30)
ap.add_argument("--countdown", type=int, default=5)
ap.add_argument("--gain", type=int, default=None, help="tylko do opisu (gain ustawia mostek)")
ap.add_argument("--tx", type=float, default=2483e6)
ap.add_argument("--offset", type=float, default=100e3)
ap.add_argument("--fs", type=float, default=250e3)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1234)
ap.add_argument("--note", default="", help="dowolny opis ustawienia anten itp.")
a = ap.parse_args()

sdr = RtlTcp(a.host, a.port)
sdr.set_sample_rate(int(a.fs))
sdr.set_freq(int(a.tx - a.offset))
sdr.flush(1.0)

for k in range(a.countdown, 0, -1):
    print(f"\aStart za {k}...", flush=True)
    time.sleep(1)
print("\a>>> NAGRYWAM", flush=True)

blk = int(a.fs * 0.5)
nblk = int(round(a.seconds / 0.5))
x = np.empty(nblk * blk, np.complex64)
clip = 0.0
start = time.time()
sdr.flush(0)
for k in range(nblk):
    u = sdr.read_u8(blk)
    clip = max(clip, 100 * np.mean((u == 0) | (u == 255)))
    x[k * blk:(k + 1) * blk] = RtlTcp.u8_to_iq(u)
    if (k + 1) % 10 == 0:
        print(f"  t = {(k + 1) * 0.5:4.0f} s", flush=True)
sdr.close()
print("\a<<< KONIEC", flush=True)

os.makedirs("recordings", exist_ok=True)
base = os.path.join("recordings", time.strftime("%Y%m%d-%H%M%S") + "_" + a.label)
np.save(base + ".npy", x)
meta = dict(label=a.label, fs=a.fs, tx=a.tx, offset=a.offset, rx_freq=a.tx - a.offset,
            gain=a.gain, seconds=a.seconds, start=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(start)),
            clip_max_pct=round(float(clip), 3), note=a.note)
with open(base + ".json", "w") as f:
    json.dump(meta, f, indent=1, ensure_ascii=False)
print(f"Zapisano {base}.npy  (clip max {clip:.3f}%)")
if clip > 0.1:
    print("UWAGA: przesterowanie - zmniejsz gain (./radar_up.sh <gain>) i nagraj jeszcze raz")
