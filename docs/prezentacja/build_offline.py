#!/usr/bin/env python3
"""Składa slajdy z project/ w jedną stronę offline.html i drukuje ją do PDF (zapas bez internetu).

Użycie:  python docs/prezentacja/build_offline.py
Obrazki /_blob/<id> zamieniane są na lokalne pliki z docs/rysunki (mapa w BLOBS).
"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "project")
BLOBS = {
    "aa03cb83ad25ae6dc594062301bde92c": "../rysunki/mapa_zasiegu_ciemny.png",
    "a9c9fcc3a8b931ce2f2fcb83e7dc8831": "../rysunki/zasieg_cele_ciemny.png",
    "f6d47a71f956cf21bfc942f674f64636": "../rysunki/schemat_blokowy_ciemny.png",
    "84bdf23e47372a6f2b211671790c4feb": "../rysunki/cad_czesci.png",
    "87a54af8e7c0d3f02b60e70cb04bea33": "../rysunki/cad_zlozenie_izo2.png",
}
BASE = """* { margin: 0 }
body { font: 32px/1.2 sans-serif; margin:0 }
body > section { width: 1920px !important; height: 1080px !important; overflow: hidden !important; box-sizing: border-box !important; position: relative; isolation: isolate; break-after: page }
section[hidden], aside, noscript { display: none !important }
h1 { font-size: 96px; font-weight: 600 } h2 { font-size: 64px; font-weight: 600 } h3 { font-size: 44px; font-weight: 600 }
table { width: 100%; border-collapse: separate; border-spacing: 0; border: solid #0003; border-width: 2px 0 0 2px }
th, td { padding: .35em .6em; text-align: left; border: solid #0003; border-width: 0 2px 2px 0 }
x-shape, x-icon { display: block }
x-shape[kind=arrow-right] { clip-path: polygon(0 30%, 60% 30%, 60% 0, 100% 50%, 60% 100%, 60% 70%, 0 70%) }
.rise, .fade { animation: none !important }
@page { size: 1920px 1080px; margin: 0 }
"""


def main():
    deck = json.load(open(os.path.join(P, "deck.json"), encoding="utf-8"))
    css = open(os.path.join(P, "deck.css"), encoding="utf-8").read()
    links = "".join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck["faces"].values() if "href" in f)
    slides = []
    for sid in deck["order"]:
        s = open(os.path.join(P, "slides", f"{sid}.html"), encoding="utf-8").read()
        for k, v in BLOBS.items():
            s = s.replace(f"/_blob/{k}", v)
        slides.append(s)
    html = (f'<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>{deck["title"]}</title>{links}'
            f"<style>{BASE}\n{css}</style></head><body>{''.join(slides)}</body></html>")
    out = os.path.join(HERE, "offline.html")
    open(out, "w", encoding="utf-8").write(html)
    pdf = os.path.join(HERE, "Rabyte_prezentacja.pdf")
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=8000",
                    f"--print-to-pdf={pdf}", "file:///" + out.replace("\\", "/")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("ok", pdf)


if __name__ == "__main__":
    main()
