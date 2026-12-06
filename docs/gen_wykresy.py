#!/usr/bin/env python3
"""Wykresy zasięgu radaru z docs/parametry.json -> docs/rysunki/*.png + *.svg (wersja jasna i ciemna).

Użycie:  python docs/gen_wykresy.py
Model:   E = K − C + 10·log σ − 40·log R  [dBc względem przecieku];  cel widoczny, gdy E > próg.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HERE, "parametry.json"), encoding="utf-8"))
OUT = os.path.join(HERE, "rysunki")
os.makedirs(OUT, exist_ok=True)

THEMES = {
    "jasny": dict(bg="#ffffff", ink="#0b1630", muted="#55607a", rule="#d9deea", acc="#d0105a",
                  s=["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]),
    "ciemny": dict(bg="#0a1124", ink="#e8edf7", muted="#9aa6c0", rule="#24345e", acc="#ff4f8f",
                   s=["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]),
}
C = P["stala_C_db"]
K = {k: v["wartosc"] for k, v in P["K_db"].items()}
T = {k: v["T"] for k, v in P["progi_dbc"].items()}


def echo(Kdb, sigma, R):
    return Kdb - C + 10 * np.log10(sigma) - 40 * np.log10(R)


def rmax(Kdb, sigma, thr):
    return 10 ** ((Kdb - C + 10 * np.log10(sigma) - thr) / 40)


def fmt(x):
    return f"{x:.1f}".replace(".", ",")


def style(th):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": th["rule"],
                         "axes.labelcolor": th["muted"], "xtick.color": th["muted"], "ytick.color": th["muted"],
                         "text.color": th["ink"], "axes.facecolor": th["bg"], "figure.facecolor": th["bg"],
                         "savefig.facecolor": th["bg"]})


def save(fig, name):
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_echo(tn, th):
    style(th)
    fig, ax = plt.subplots(figsize=(9, 5.2))
    R = np.logspace(np.log10(0.5), np.log10(30), 300)
    ax.axhspan(-10, 10, color=th["acc"], alpha=0.08, lw=0)
    ax.text(0.55, 5, "strefa przechwycenia PLL (echo > −10 dBc)", color=th["muted"], fontsize=9)
    for key, thr in T.items():
        ax.axhline(thr, color=th["muted"], lw=1, ls=(0, (5, 4)))
        ax.text(31, thr, "próg: " + P["progi_dbc"][key]["opis"].split(" ")[0] + " " +
                P["progi_dbc"][key]["opis"].split(" ")[1], va="center", fontsize=9, color=th["muted"])
    series = [("Człowiek, dziś", K["dzis"], 1.0, th["s"][0]),
              ("Człowiek, z ekranem", K["ekran"], 1.0, th["s"][1]),
              ("Dłoń, z ekranem", K["ekran"], 0.015, th["s"][2]),
              ("Mały dron, z ekranem", K["ekran"], 0.01, th["s"][3])]
    for name, Kd, sg, col in series:
        y = echo(Kd, sg, R)
        ax.plot(R, y, color=col, lw=2.2)
        thr = T["szybki"] if "dron" in name else T["chod"]
        rc = rmax(Kd, sg, thr)
        ax.plot([rc], [thr], "o", ms=8, color=col, mec=th["bg"], mew=2, zorder=5)
        off = {"Człowiek, dziś": (-10, 12, "right"), "Człowiek, z ekranem": (8, 10, "left"),
               "Dłoń, z ekranem": (-10, -20, "right"), "Mały dron, z ekranem": (8, -20, "left")}[name]
        ax.annotate(f"{name}: {fmt(rc)} m", (rc, thr), xytext=off[:2], ha=off[2],
                    textcoords="offset points", fontsize=9.5, color=th["ink"])
    ax.set_xscale("log")
    ax.set_xticks([0.5, 1, 2, 3, 5, 8, 13, 20, 30])
    ax.set_xticklabels(["0,5", "1", "2", "3", "5", "8", "13", "20", "30"])
    ax.set_xlim(0.5, 30); ax.set_ylim(-60, 10)
    ax.set_xlabel("odległość od radaru [m]"); ax.set_ylabel("echo względem przecieku [dBc]")
    ax.grid(axis="y", color=th["rule"], lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("Echo słabnie jak R⁴; cel widać, dopóki linia leży nad progiem", loc="left", fontsize=12.5,
                 color=th["ink"], pad=12)
    fig.text(0.01, -0.02, f"Model kalibrowany pomiarem z {P['data_kalibracji']}: K = {K['dzis']} dB (dziś), "
             f"{K['ekran']} dB (z ekranem). Kropki: zasięg wykrycia. Wartości wstępne.", fontsize=8.5,
             color=th["muted"])
    save(fig, f"echo_odleglosc_{tn}")


def chart_mapa(tn, th):
    """Widok z góry: wiązka anteny, obrót obrotnicy, pierścienie zasięgu dla celów."""
    style(th)
    fig = plt.figure(figsize=(8.4, 7.2))
    ax = fig.add_subplot(projection="polar")
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    rings = [
        ("Człowiek idący — dziś", rmax(K["dzis"], 1, T["chod"]), th["s"][0], "-"),
        ("Człowiek idący — z ekranem", rmax(K["ekran"], 1, T["chod"]), th["s"][1], "-"),
        ("Człowiek idący — roadmapa", rmax(K["roadmapa"], 1, T["chod"]), th["s"][4], "--"),
        ("Oddech (zmierzone)", P["oddech_zasieg_m"][1], th["s"][2], "-"),
        ("Mały dron — z ekranem", rmax(K["ekran"], 0.01, T["szybki"]), th["s"][3], "-"),
    ]
    rlim = max(r for _, r, _, _ in rings) * 1.08
    bw = np.radians(P["wiazka_deg"])
    beam_c = np.radians(35)
    th_ = np.linspace(beam_c - bw / 2, beam_c + bw / 2, 60)
    ax.fill_between(th_, 0, rlim, color=th["s"][0], alpha=0.10, lw=0)
    ax.text(beam_c, rlim * 0.93, f"wiązka ~{P['wiazka_deg']}°", ha="center", fontsize=9, color=th["muted"])
    full = np.linspace(0, 2 * np.pi, 361)
    for i, (name, r, col, ls) in enumerate(rings):
        ax.plot(full, np.full_like(full, r), color=col, lw=2.2, ls=ls)
        ang = np.radians([200, 160, 200, 250, 110][i % 5])
        ax.text(ang, r, f"{fmt(r)} m", color=th["ink"], fontsize=9, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.15", fc=th["bg"], ec="none"))
    ax.annotate("", xy=(np.radians(80), rlim * 0.6), xytext=(np.radians(40), rlim * 0.6),
                arrowprops=dict(arrowstyle="->", color=th["muted"], lw=1.5, connectionstyle="arc3,rad=-0.25"))
    ax.text(np.radians(62), rlim * 0.66, "obrót\n360°", fontsize=9, color=th["muted"], ha="center")
    ax.set_ylim(0, rlim)
    ax.set_yticklabels([]); ax.set_xticklabels([])
    ax.grid(color=th["rule"], lw=0.8)
    ax.plot([0], [0], "o", color=th["ink"], ms=7)
    handles = [plt.Line2D([], [], color=c, lw=2.2, ls=ls) for _, _, c, ls in rings]
    ax.legend(handles, [n for n, *_ in rings], loc="upper left", bbox_to_anchor=(0.98, 1.02), frameon=False,
              fontsize=9.5, labelcolor=th["ink"])
    ax.set_title("Zasięg wykrycia — widok z góry (radar w środku, reflektor obraca się o 360°)", loc="left",
                 fontsize=12, color=th["ink"], pad=18)
    fig.text(0.02, 0.02, "Pierścienie: maksymalny zasięg wykrycia na osi wiązki (model + kalibracja "
             f"{P['data_kalibracji']}). Wiązka: założenie. Wartości wstępne, do aktualizacji.",
             fontsize=8.5, color=th["muted"])
    save(fig, f"mapa_zasiegu_{tn}")


def chart_cele(tn, th):
    """Słupki: zasięg dla celów przy trzech wariantach K."""
    style(th)
    cele = [("czlowiek", "Człowiek idący"), ("dlon", "Ruch dłoni"), ("dron_sredni", "Dron σ≈0,1 m²"),
            ("dron_maly", "Dron σ≈0,01 m²")]
    warianty = [("dzis", "dziś", th["s"][0]), ("ekran", "z ekranem", th["s"][1]),
                ("roadmapa", "roadmapa (+16 dB)", th["s"][4])]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    y = np.arange(len(cele))
    h = 0.26
    for j, (kk, lab, col) in enumerate(warianty):
        vals = [rmax(K[kk], P["cele"][c]["sigma_m2"], T[P["cele"][c]["prog"]]) for c, _ in cele]
        pos = y + (j - 1) * (h + 0.02)
        ax.barh(pos, vals, height=h, color=col, label=lab)
        for p, v in zip(pos, vals):
            ax.text(v + 0.3, p, f"{fmt(v)} m", va="center", fontsize=9, color=th["ink"])
    ax.set_yticks(y); ax.set_yticklabels([n for _, n in cele], color=th["ink"])
    ax.invert_yaxis()
    ax.set_xlabel("zasięg wykrycia [m]")
    ax.grid(axis="x", color=th["rule"], lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, loc="lower right", labelcolor=th["ink"])
    ax.set_title("Zasięg rośnie z izolacją i zyskiem anten, nie z mocą", loc="left", fontsize=12.5,
                 color=th["ink"], pad=10)
    fig.text(0.01, -0.03, "Dziś: zmierzone/kalibracja. Z ekranem: model. Roadmapa: plan (reflektory narożne). "
             "Dron: próg szybkiego ruchu; σ z literatury, do weryfikacji.", fontsize=8.5, color=th["muted"])
    save(fig, f"zasieg_cele_{tn}")


if __name__ == "__main__":
    for tn, th in THEMES.items():
        chart_echo(tn, th)
        chart_mapa(tn, th)
        chart_cele(tn, th)
    print("zasiegi [m]:")
    for kk in K:
        for c, v in P["cele"].items():
            print(f"  K={K[kk]:>3} {c:12s} {rmax(K[kk], v['sigma_m2'], T[v['prog']]):6.2f}")
