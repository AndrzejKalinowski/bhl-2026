#!/usr/bin/env python3
"""Schemat połączeń elektrycznych i schemat blokowy radaru -> docs/rysunki/*.png + *.svg.

Piny wzięte z firmware: esp-nosna/main/main.ino (XIAO ESP32-C3 + nRF24),
obrotnica/obrotnica.ino (Pico W + L298N + kontaktron), lokalizator/src/main.cpp (Pico W + GPS + MPU6050).
Użycie:  python docs/gen_schematy.py
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "rysunki")
os.makedirs(OUT, exist_ok=True)

THEMES = {
    "jasny": dict(bg="#ffffff", ink="#0b1630", muted="#55607a", box="#eef2fb", edge="#9fb0d0",
                  pwr="#d0105a", sig="#257de0", rf="#f47230", usb="#55607a", sens="#e6f7f2", act="#fff1e8",
                  mcu="#eef2fb"),
    "ciemny": dict(bg="#0a1124", ink="#e8edf7", muted="#9aa6c0", box="#14213f", edge="#3a4f80",
                   pwr="#ff4f8f", sig="#338ced", rf="#e76624", usb="#9aa6c0", sens="#0f3a35", act="#3d2414",
                   mcu="#14213f"),
}


def box(ax, x, y, w, h, title, sub, th, fill=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fill or th["box"], ec=th["edge"], lw=1.3))
    ax.text(x + 0.12, y + h - 0.22, title, fontsize=10.5, weight="bold", color=th["ink"], va="top")
    if sub:
        ax.text(x + 0.12, y + h - 0.55, sub, fontsize=8.3, color=th["muted"], va="top", linespacing=1.35)


def wire(ax, pts, col, lw=1.6, ls="-"):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=col, lw=lw, ls=ls, solid_capstyle="round")


def pins(ax, x, y0, labels, th, side="right", dy=0.32, col=None):
    """Lista etykiet pinów przy krawędzi bloku; zwraca współrzędne końców."""
    ends = []
    for i, lab in enumerate(labels):
        y = y0 - i * dy
        ha = "right" if side == "right" else "left"
        ax.text(x - 0.08 if side == "right" else x + 0.08, y, lab, fontsize=7.8, color=th["ink"], ha=ha,
                va="center", family="DejaVu Sans Mono")
        ax.plot([x], [y], "o", ms=3.2, color=col or th["ink"])
        ends.append((x, y))
    return ends


def schemat_elektryczny(tn, th):
    fig, ax = plt.subplots(figsize=(16, 10.5))
    ax.set_xlim(0, 16.6); ax.set_ylim(-0.3, 10.5); ax.axis("off")
    fig.patch.set_facecolor(th["bg"])
    ax.text(0.2, 10.25, "Radar 2,4 GHz (Rabyte) — schemat połączeń elektrycznych", fontsize=14, weight="bold",
            color=th["ink"], va="top")
    ax.text(0.2, 9.85, "Numery pinów z firmware w repozytorium. Kolory: czerwony = zasilanie, niebieski = sygnały "
            "cyfrowe, pomarańczowy = tor RF (koncentryk), szary = USB.", fontsize=9, color=th["muted"], va="top")

    # Raspberry Pi (środek)
    box(ax, 6.4, 3.6, 3.0, 3.0, "Raspberry Pi", "Linux, Python + NumPy\nDSP, serwer WWW :8080\n"
        "4× USB (zasilanie + dane)\nWi-Fi / Ethernet → przeglądarka", th, th["mcu"])

    # --- Nadajnik: XIAO ESP32-C3 + nRF24 (lewa góra)
    box(ax, 0.3, 6.3, 2.6, 2.9, "XIAO ESP32-C3", "esp-nosna: CW / CH / OFF", th, th["mcu"])
    xe = pins(ax, 2.9, 8.15, ["D4 GPIO6 SCK", "D5 GPIO7 MISO", "D10 GPIO10 MOSI", "D3 GPIO5 CSN",
                              "D2 GPIO4 CE", "3V3", "GND"], th, "right")
    box(ax, 3.9, 6.3, 2.0, 2.9, "nRF24L01+", "CW 2483 MHz, −18 dBm", th, th["act"])
    ne = pins(ax, 3.9, 8.15, ["SCK", "MISO", "MOSI", "CSN", "CE", "VCC", "GND"], th, "left")
    for (a, b), i in zip(zip(xe, ne), range(7)):
        col = th["pwr"] if i == 5 else (th["ink"] if i == 6 else th["sig"])
        wire(ax, [(a[0] + 0.05, a[1]), (b[0] - 0.05, b[1])], col)
    # antena TX
    wire(ax, [(5.9, 8.6), (6.5, 8.6), (6.5, 9.2)], th["rf"], lw=2.4)
    ax.plot([6.35, 6.5, 6.65], [9.35, 9.2, 9.35], color=th["rf"], lw=2.4)
    ax.text(6.75, 9.25, "antena TX", fontsize=8.5, color=th["ink"])
    wire(ax, [(1.6, 6.3), (1.6, 5.9), (6.4, 5.9)], th["usb"], lw=2.2)
    ax.text(2.0, 5.98, "USB-C (zasilanie 5 V + szeregowy 115200)", fontsize=8, color=th["muted"])

    # --- Odbiornik ESP32-S3 (prawa góra)
    box(ax, 10.6, 6.6, 2.8, 2.4, "ESP32-S3-DevKit", "firmware ESP-SDR\nodbiornik IQ 2,4 GHz\n"
        "250 kS/s, 8 bit", th, th["sens"])
    wire(ax, [(13.4, 8.3), (14.2, 8.3), (14.2, 9.0)], th["rf"], lw=2.4)
    ax.plot([14.05, 14.2, 14.35], [9.15, 9.0, 9.15], color=th["rf"], lw=2.4)
    ax.text(13.55, 9.3, "antena RX\n(przed reflektorem kątowym)", fontsize=8.5, color=th["ink"])
    wire(ax, [(10.6, 7.2), (9.4, 7.2), (9.4, 6.6)], th["usb"], lw=2.2)
    ax.text(9.55, 7.3, "USB (natywny)\nstrumień IQ", fontsize=8, color=th["muted"])

    # --- Obrotnica: Pico W + L298N + silnik + kontaktron (lewy dół)
    box(ax, 0.3, 0.3, 2.6, 3.9, "Pico W (obrotnica)", "firmware obrotnica.ino\nHOME / GOTO / MOVE", th, th["mcu"])
    pe = pins(ax, 2.9, 3.05, ["GP2  ENA (PWM)", "GP3  IN1", "GP4  IN2", "GP6  IN3", "GP7  IN4", "GP8  ENB (PWM)",
                              "GP5  kontaktron", "GND"], th, "right")
    box(ax, 3.9, 0.95, 2.1, 2.95, "L298N", "", th, th["act"])
    ax.text(4.0, 1.1, "mostek H ×2, zworki\nENA/ENB zdjęte", fontsize=7.5, color=th["muted"])
    le = pins(ax, 3.9, 3.05, ["ENA", "IN1", "IN2", "IN3", "IN4", "ENB"], th, "left")
    for a, b in zip(pe[:6], le):
        wire(ax, [(a[0] + 0.05, a[1]), (b[0] - 0.05, b[1])], th["sig"])
    # kontaktron
    wire(ax, [(2.95, pe[6][1]), (3.4, pe[6][1]), (3.4, 0.75)], th["sig"])
    ax.add_patch(FancyBboxPatch((3.05, 0.45), 0.7, 0.3, boxstyle="round,pad=0.02", fc=th["sens"], ec=th["edge"]))
    ax.text(3.4, 0.6, "kontaktron", fontsize=7.5, ha="center", va="center", color=th["ink"])
    ax.text(3.85, 0.6, "→ GND (pull-up wewn.)\nmagnes = pozycja 0°", fontsize=7.5, color=th["muted"], va="center")
    # silnik
    box(ax, 7.0, 0.3, 2.4, 2.0, "Silnik krokowy", "bipolarny 1,8° (NEMA17)\nzębnik 16 z → wieniec\n"
        "obraca reflektor", th, th["act"])
    wire(ax, [(6.0, 2.6), (7.0, 2.0)], th["pwr"], lw=2); ax.text(6.05, 2.75, "OUT1/2 → cewka A", fontsize=7.5,
                                                                  color=th["muted"])
    wire(ax, [(6.0, 1.6), (7.0, 1.2)], th["pwr"], lw=2); ax.text(6.05, 0.95, "OUT3/4\n→ cewka B", fontsize=7.5,
                                                                  color=th["muted"])
    wire(ax, [(5.75, 0.95), (5.75, -0.05)], th["pwr"], lw=2.2)
    ax.text(5.85, -0.05, "+V silnika (zasilacz / akumulator) + wspólna GND", fontsize=7.8, color=th["pwr"])
    wire(ax, [(1.6, 4.2), (1.6, 4.6), (6.4, 4.6)], th["usb"], lw=2.2)
    ax.text(2.0, 4.68, "USB (szeregowy 115200: komendy, DONE <kąt>)", fontsize=8, color=th["muted"])

    # --- Lokalizator: Pico W + GPS + MPU6050 (prawy dół)
    box(ax, 10.6, 0.3, 2.6, 3.9, "Pico W (lokalizator)", "firmware lokalizator\nWi-Fi + strona WWW\n"
        "log CSV (IMU + GPS)", th, th["mcu"])
    ge = pins(ax, 13.2, 2.8, ["GP16 UART TX", "GP17 UART RX", "GP26 SDA", "GP27 SCL", "GP28 INT", "3V3", "GND"], th,
              "right")
    box(ax, 14.0, 2.35, 1.8, 0.85, "GPS GY-GPS6MU2", "NMEA 9600", th, th["sens"])
    box(ax, 14.0, 0.75, 1.8, 1.15, "IMU MPU6050", "akcel. + żyroskop\nI²C 0x68", th, th["sens"])
    wire(ax, [(ge[0][0] + 0.05, ge[0][1]), (14.0, 2.85)], th["sig"]); ax.text(13.35, 2.92, "→RX", fontsize=7,
                                                                              color=th["muted"])
    wire(ax, [(ge[1][0] + 0.05, ge[1][1]), (14.0, 2.5)], th["sig"]); ax.text(13.35, 2.38, "←TX", fontsize=7,
                                                                             color=th["muted"])
    for i, yy in zip((2, 3, 4), (1.65, 1.4, 1.05)):
        wire(ax, [(ge[i][0] + 0.05, ge[i][1]), (14.0, yy)], th["sig"])
    wire(ax, [(ge[5][0] + 0.05, ge[5][1]), (13.75, ge[5][1]), (13.75, 0.55), (14.9, 0.55), (14.9, 0.75)], th["pwr"])
    ax.text(14.95, 0.58, "3V3 / GND do obu modułów", fontsize=7, color=th["muted"])
    ax.text(10.65, 4.35, "Wi-Fi 2,4 GHz → telefon / tablet", fontsize=8, color=th["muted"])

    # Pi -> przeglądarka
    wire(ax, [(9.4, 5.1), (10.4, 5.1)], th["sig"], lw=2, ls=(0, (4, 3)))
    ax.text(10.5, 5.1, "Wi-Fi / Ethernet → przeglądarka\nhttp://<Pi>:8080 (podgląd radaru)", fontsize=8.5,
            color=th["ink"], va="center")
    # zasilanie Pi
    wire(ax, [(7.9, 3.6), (7.9, 2.95), (9.6, 2.95)], th["pwr"], lw=2.2)
    ax.text(9.7, 2.95, "5 V / 3 A\npowerbank lub akumulator", fontsize=8, color=th["pwr"], va="center")
    fig.savefig(os.path.join(OUT, f"schemat_elektryczny_{tn}.png"), dpi=170, bbox_inches="tight",
                facecolor=th["bg"])
    fig.savefig(os.path.join(OUT, f"schemat_elektryczny_{tn}.svg"), bbox_inches="tight", facecolor=th["bg"])
    plt.close(fig)


def schemat_blokowy(tn, th):
    fig, ax = plt.subplots(figsize=(15, 6.2))
    ax.set_xlim(0, 15); ax.set_ylim(0, 6.2); ax.axis("off")
    fig.patch.set_facecolor(th["bg"])
    ax.text(0.1, 6.05, "Przepływ sygnału: od nadajnika do ekranu", fontsize=14, weight="bold", color=th["ink"],
            va="top")
    top = [("Raspberry Pi", "steruje nadajnikiem", th["mcu"]), ("XIAO ESP32-C3", "USB → SPI", th["mcu"]),
           ("nRF24L01+", "fala ciągła 2483 MHz", th["act"]), ("Scena", "człowiek, dron, ściany", th["box"]),
           ("ESP32-S3 (SDR)", "IQ 250 kS/s", th["sens"]), ("Raspberry Pi", "DSP co 0,1 s", th["mcu"])]
    for i, (t, s, f) in enumerate(top):
        x = 0.2 + i * 2.45
        box(ax, x, 3.9, 2.1, 1.25, t, s, th, f)
        if i < len(top) - 1:
            ax.annotate("", xy=(x + 2.43, 4.52), xytext=(x + 2.12, 4.52),
                        arrowprops=dict(arrowstyle="-|>", color=th["muted"], lw=1.6))
    ax.text(7.55, 5.45, "echo: f + 2v/λ  (16,6 Hz na 1 m/s)", fontsize=9.5, color=th["rf"], ha="center")
    ax.text(7.55, 3.62, "przeciek TX→RX = referencja fazy", fontsize=8.5, color=th["muted"], ha="center")
    dsp = [("①", "Korekcja IQ"), ("②", "Mieszacz\n→ 0 Hz"), ("③", "Decymacja\n250k→500 S/s"),
           ("④", "PLL 5 Hz\nfaza przecieku"), ("⑤", "MTI 3 Hz\ntylko ruch"), ("⑥", "Spektrogram\n0,26 s"),
           ("⑦", "Detekcja\n+ / −"), ("⑧", "Przeglądarka\n10 klatek/s")]
    for i, (n, t) in enumerate(dsp):
        x = 0.2 + i * 1.84
        ax.add_patch(FancyBboxPatch((x, 1.5), 1.6, 1.3, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=th["act"] if i >= 5 else th["box"], ec=th["edge"], lw=1.2))
        ax.text(x + 0.1, 2.6, n, fontsize=11, color=th["ink"], va="top")
        ax.text(x + 0.1, 2.2, t, fontsize=8.8, color=th["ink"], va="top", linespacing=1.3)
        if i < len(dsp) - 1:
            ax.annotate("", xy=(x + 1.83, 2.15), xytext=(x + 1.62, 2.15),
                        arrowprops=dict(arrowstyle="-|>", color=th["muted"], lw=1.4))
    ax.text(0.2, 3.15, "PRZETWARZANIE NA RASPBERRY PI (tryb Dopplera)", fontsize=9, weight="bold",
            color=th["muted"])
    ax.text(0.2, 1.05, "Tryb odległości (SFCW): nadajnik skacze po kanałach 2401–2483 MHz, odbiornik mierzy moc tonu; "
            "FFT po kanałach względem tła daje profil odległości (rozdzielczość ~1,8 m).", fontsize=9,
            color=th["ink"])
    ax.text(0.2, 0.6, "Obrotnica: Pi wysyła GOTO <kąt> do Pico W, pomiar na postoju → mapa energii ruchu w funkcji "
            "kierunku.", fontsize=9, color=th["ink"])
    fig.savefig(os.path.join(OUT, f"schemat_blokowy_{tn}.png"), dpi=170, bbox_inches="tight", facecolor=th["bg"])
    fig.savefig(os.path.join(OUT, f"schemat_blokowy_{tn}.svg"), bbox_inches="tight", facecolor=th["bg"])
    plt.close(fig)


if __name__ == "__main__":
    for tn, th in THEMES.items():
        schemat_elektryczny(tn, th)
        schemat_blokowy(tn, th)
    print("ok")
