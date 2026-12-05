#!/usr/bin/env python3
"""Spektrogram Dopplera z nagrania (record.py) przez RadarDSP -> PNG + metryki bramki G2.

Os pionowa: czestotliwosc Dopplera po MTI (+ = cel sie zbliza, - = oddala) i predkosc.
Poziomy w dBc = wzgledem mocy przecieku (echo czlowieka z 5 m spodziewane ok. -37 dBc).

Metryki:
  - szum: mediana widma w pasmie ruchu (dBc/bin)
  - ruch: ramki, w ktorych pik w pasmie |f| 4..fmax Hz jest > 10 dB nad szumem
  - znak: ile ramek z ruchem ma pik po + / po -
  - duch: o ile dB lustro (-f) jest nizej niz pik (G2: mediana >= 20 dB)

Uzycie: python3 doppler_view.py recordings/*_chod.npy [--fmax 60] [--skip 2]
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal as sg

from radar_dsp import RadarDSP

LAM = 3e8 / 2483e6          # dlugosc fali [m]
FD = 500.0                  # probkowanie po decymacji [S/s]

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--fmax", type=float, default=60, help="zakres osi Dopplera [Hz]")
ap.add_argument("--fmin", type=float, default=4, help="dolna granica pasma ruchu [Hz] (MTI tnie < 3 Hz)")
ap.add_argument("--skip", type=float, default=2.0, help="pominiety rozbieg filtrow i PLL [s]")
ap.add_argument("--thr", type=float, default=10, help="prog detekcji ruchu nad szumem [dB]")
a = ap.parse_args()


def analyse(path):
    meta = {}
    if os.path.exists(path[:-4] + ".json"):
        meta = json.load(open(path[:-4] + ".json"))
    fs = meta.get("fs", 250e3)
    x = np.load(path, mmap_mode="r")
    B = int(0.1 * fs)                     # bloki jak w podgladzie na zywo
    dsp = RadarDSP(fs)
    zs, ms, f0 = [], [], []
    for k in range(len(x) // B):
        z, m = dsp.process(np.asarray(x[k * B:(k + 1) * B]))
        zs.append(z); ms.append(m); f0.append(dsp.mix.f0)
    n0 = int(a.skip * FD)
    z, m = np.concatenate(zs)[n0:], np.concatenate(ms)[n0:]
    leak = np.mean(np.abs(z) ** 2)

    # Okno 256 probek (0,51 s), nakladanie 75 %, zero-padding x4 - jak w specyfikacji
    win = sg.get_window("hann", 256)
    f, t, S = sg.spectrogram(m, FD, window=win, noverlap=192, nfft=1024,
                             return_onesided=False, scaling="spectrum", mode="psd")
    f, S = np.fft.fftshift(f), np.fft.fftshift(S, axes=0)
    t = t + a.skip
    SdB = 10 * np.log10(S / leak + 1e-30)                       # dBc

    band = (np.abs(f) >= a.fmin) & (np.abs(f) <= a.fmax)
    noise = np.median(SdB[band])
    fb, Sb = f[band], SdB[band]
    ipk = np.argmax(Sb, axis=0)
    pk = Sb[ipk, np.arange(Sb.shape[1])]
    fpk = fb[ipk]
    moving = pk > noise + a.thr
    mirror = np.array([SdB[np.argmin(np.abs(f + fp)), j] for j, fp in enumerate(fpk)])
    ghost = (pk - mirror)[moving]
    pos = int(np.sum(moving & (fpk > 0))); neg = int(np.sum(moving & (fpk < 0)))

    name = os.path.basename(path)[:-4]
    print(f"\n=== {name} ({meta.get('note', '')})")
    print(f"czas {len(m) / FD + a.skip:.1f} s, przeciek |z|^2 = {10 * np.log10(leak):.1f} dBFS, "
          f"clip {meta.get('clip_max_pct', '?')}%, gain {meta.get('gain', '?')}")
    print(f"szum: {noise:.1f} dBc/bin, pik max: {pk.max():.1f} dBc "
          f"({pk.max() - noise:.1f} dB nad szumem) przy {fpk[np.argmax(pk)]:+.1f} Hz "
          f"= {fpk[np.argmax(pk)] * LAM / 2:+.2f} m/s")
    print(f"ramki z ruchem: {moving.sum()}/{len(moving)}  (+ zbliza sie: {pos}, - oddala sie: {neg})")
    if moving.any():
        print(f"duch (lustro nizej o): mediana {np.median(ghost):.1f} dB, 10. percentyl {np.percentile(ghost, 10):.1f} dB"
              f"  -> G2 {'OK' if np.median(ghost) >= 20 else 'za slabo (< 20 dB)'}")

    fig, ax = plt.subplots(3, 1, figsize=(11, 9), sharex=True,
                           gridspec_kw=dict(height_ratios=[3, 1, 1]))
    sel = np.abs(f) <= a.fmax
    im = ax[0].pcolormesh(t, f[sel], SdB[sel], shading="nearest", cmap="viridis",
                          vmin=noise - 3, vmax=max(noise + 40, pk.max()))
    ax[0].axhline(0, color="w", lw=0.5, alpha=0.5)
    ax[0].set_ylabel("Doppler [Hz]  (+ zbliza sie)")
    sec = ax[0].secondary_yaxis("right", functions=(lambda fd: fd * LAM / 2, lambda v: 2 * v / LAM))
    sec.set_ylabel("predkosc [m/s]")
    cax = ax[0].inset_axes([1.09, 0, 0.02, 1])          # nie zabiera miejsca -> osie czasu rowno
    fig.colorbar(im, cax=cax, label="dBc (wzgl. przecieku)")
    ax[0].set_title(f"{name}   gain {meta.get('gain', '?')}   {meta.get('note', '')}")

    Ep = 10 * np.log10(np.sum(10 ** (SdB[(f >= a.fmin) & (f <= a.fmax)] / 10), axis=0))
    En = 10 * np.log10(np.sum(10 ** (SdB[(f <= -a.fmin) & (f >= -a.fmax)] / 10), axis=0))
    ax[1].plot(t, Ep, label="energia +  (zbliza sie)")
    ax[1].plot(t, En, label="energia -  (oddala sie)")
    ax[1].set_ylabel("dBc"); ax[1].legend(loc="upper right", fontsize=8); ax[1].grid(alpha=0.3)

    tz = a.skip + np.arange(len(z)) / FD
    ax[2].plot(tz, 20 * np.log10(np.abs(z) + 1e-9), lw=0.5)
    ax[2].set_ylabel("|z| [dBFS]"); ax[2].set_xlabel("czas [s]"); ax[2].grid(alpha=0.3)
    fig.tight_layout()
    png = path[:-4] + ".png"
    fig.savefig(png, dpi=90)
    plt.close(fig)
    print(f"wykres: {png}")


for p in a.files:
    analyse(p)
