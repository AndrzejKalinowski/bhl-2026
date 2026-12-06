#!/usr/bin/env python3
"""Rendery części z plików STEP (eksport Onshape) do PNG: katalog części + widok poglądowy.

Użycie:  python docs/render_cad.py            (wymaga: pip install gmsh matplotlib numpy)
Wynik:   docs/rysunki/cad_*.png

Eksport STEP „po jednym pliku na część” traci pozycje ze złożenia, dlatego widok poglądowy
składa tylko części leżące w jednym układzie (oś obrotu = Y) i jest orientacyjny.
"""
import glob
import hashlib
import os

import gmsh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "cad", "Assembly_main")
OUT = os.path.join(HERE, "rysunki")

# Opis części (nazwy nadane na podstawie geometrii; do potwierdzenia przez autora CAD)
NAMES = {
    "Assembly 1 - Part 1 (3).step": "Podstawa (tarcza Ø230 mm)",
    "Assembly 1 - Part 1 (8).step": "Reflektor kątowy 90° (A)",
    "Assembly 1 - Part 3.step": "Reflektor kątowy 90° (B)",
    "Assembly 1 - Part 1 (1).step": "Żebro / maszt (×3)",
    "Assembly 1 - Part 1 (10).step": "Noga / ramię (×3)",
    "Assembly 1 - Part 1 (14).step": "Tuleja dystansowa (×2)",
    "Assembly 1 - Part 1.step": "Sworzeń (×3)",
    "Assembly 1 - Part 1 (9).step": "Tarcza Ø84 mm",
    "Assembly 1 - Part 1 (4).step": "Pokrywa z okienkiem Ø84 mm",
    "Assembly 1 - Part 2.step": "Wieniec zębaty wewn. Ø190 mm",
    "Assembly 1 - Spur gear (16 teeth).step": "Zębnik 16 z (silnik)",
    "Assembly 1.step": "Silnik krokowy NEMA17 (model)",
}
# Części w układzie wspólnym (Y = oś obrotu); reszta ma własny układ
ASSEMBLED = ["Assembly 1 - Part 1 (3).step", "Assembly 1 - Part 1 (8).step", "Assembly 1 - Part 3.step",
             "Assembly 1 - Part 1 (1).step", "Assembly 1 - Part 1 (10).step", "Assembly 1 - Part 1 (14).step",
             "Assembly 1 - Part 1.step", "Assembly 1 - Part 1 (9).step", "Assembly 1 - Part 1 (4).step"]


def mesh(path, size):
    gmsh.clear()
    gmsh.model.add("m")
    gmsh.model.occ.importShapes(path)
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size / 4)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)
    gmsh.model.mesh.generate(2)
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    P = xyz.reshape(-1, 3)
    idx = {t: i for i, t in enumerate(tags)}
    tris = []
    for et, _, nodes in zip(*gmsh.model.mesh.getElements(2)):
        if et == 2:
            tris.append(np.array([idx[n] for n in nodes]).reshape(-1, 3))
    T = np.vstack(tris)
    return P[T]          # (n, 3, 3)


def shade(tri, base):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    light = np.array([0.4, 0.8, 0.5]); light /= np.linalg.norm(light)
    k = 0.45 + 0.55 * np.abs(n @ light)
    return np.clip(np.outer(k, base), 0, 1)


def draw(ax, tris, base, yup=True):
    t = tris[:, :, [0, 2, 1]] if yup else tris          # Y-up -> Z-up dla matplotlib
    pc = Poly3DCollection(t, facecolors=shade(t, base), edgecolors="none", linewidths=0)
    ax.add_collection3d(pc)
    return t.reshape(-1, 3)


def frame(ax, pts, elev=22, azim=-55):
    lo, hi = pts.min(0), pts.max(0)
    c, r = (lo + hi) / 2, (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1)); ax.view_init(elev, azim); ax.set_axis_off()


def main():
    os.makedirs(OUT, exist_ok=True)
    gmsh.initialize(); gmsh.option.setNumber("General.Terminal", 0)
    files, seen = [], set()
    for f in sorted(glob.glob(os.path.join(SRC, "*.step"))):
        with open(f, "rb") as fh:
            body = fh.read()
        h = hashlib.md5(body[body.find(b"DATA;"):]).hexdigest()   # pomija nagłówek z datą
        key = (round(os.path.getsize(f), -2), h)
        if os.path.basename(f) in NAMES:
            files.append(f)
    meshes = {}
    for f in files:
        size = 6.0 if os.path.getsize(f) > 500_000 else 3.0
        meshes[os.path.basename(f)] = mesh(f, size)
    gmsh.finalize()

    palette = [np.array(c) for c in ([0.20, 0.45, 0.85], [0.93, 0.45, 0.20], [0.10, 0.70, 0.55],
                                     [0.75, 0.30, 0.60], [0.55, 0.55, 0.60], [0.85, 0.70, 0.15])]
    # katalog części
    names = [n for n in NAMES if n in meshes]
    cols = 4; rows = int(np.ceil(len(names) / cols))
    fig = plt.figure(figsize=(cols * 3.2, rows * 3.3), dpi=160)
    for i, n in enumerate(names):
        ax = fig.add_subplot(rows, cols, i + 1, projection="3d")
        yup = n not in ("Assembly 1 - Part 2.step", "Assembly 1 - Spur gear (16 teeth).step")
        pts = draw(ax, meshes[n], palette[i % len(palette)], yup=yup)
        frame(ax, pts)
        ext = meshes[n].reshape(-1, 3); d = ext.max(0) - ext.min(0)
        ax.set_title(f"{NAMES[n]}\n{d[0]:.0f}×{d[1]:.0f}×{d[2]:.0f} mm", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "cad_czesci.png"), facecolor="white")
    plt.close(fig)

    # widok poglądowy (części we wspólnym układzie)
    for tag, (elev, azim) in {"izo": (22, -55), "bok": (0, -90), "gora": (89, -90)}.items():
        fig = plt.figure(figsize=(6.5, 6.5), dpi=170)
        ax = fig.add_subplot(projection="3d")
        allp = []
        for i, n in enumerate(ASSEMBLED):
            if n in meshes:
                allp.append(draw(ax, meshes[n], palette[i % len(palette)]))
        frame(ax, np.vstack(allp), elev, azim)
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, f"cad_zlozenie_{tag}.png"), facecolor="white")
        plt.close(fig)
    print("OK:", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
