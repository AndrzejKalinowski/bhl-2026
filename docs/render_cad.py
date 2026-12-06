#!/usr/bin/env python3
"""Rendery CAD z plików STEP (eksport Onshape): złożenie (izometria, bok, góra) + katalog części.

Użycie:  python docs/render_cad.py        (wymaga: pip install gmsh pyvista numpy)
Wynik:   docs/rysunki/cad_zlozenie_{izo,izo2,bok,gora}.png, docs/rysunki/cad_czesci.png

Eksport „część na plik” zapisuje każdą kopię części w tym samym miejscu i gubi położenie
wieńca, zębnika i silnika. Złożenie odtwarzamy tu z geometrii (sprawdzone ze screenami z Onshape):
  * łuki, nogi i sworznie: wzór kołowy co 120° wokół osi Y,
  * tuleje: dwa z trzech otworów na okręgu R = 100 mm,
  * wieniec 80 z (m = 2) leży na podstawie (Y 2..15), zębnik 16 z na wałku silnika,
  * silnik: oś w otworze podstawy (-53,2; -35,6), czyli 64 mm od środka = m(80-16)/2,
    korpus pod podstawą.
Układ modelu: Y w górę, podstawa Y -12..2.
"""
import os

import gmsh
import numpy as np
import pyvista as pv

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "cad", "Assembly_main")
OUT = os.path.join(HERE, "rysunki")

PRINT = "#dfe2e7"     # nieruchoma rama (druk 3D)
ROT = "#1f3a68"       # wieniec zębaty (obraca się z reflektorem)
CAP = "#d6336c"       # głowica TX (akcent)
METAL = "#b9c0c9"     # aluminium
REFL_W = "#f3f3f0"    # reflektor: biały stelaż
REFL_B = "#2a2c31"    # reflektor: czarne ścianki
GEAR = "#5b6470"      # zębnik
MOTOR = "#26282c"

MOTOR_XZ = (-53.2, -35.6)  # oś silnika w podstawie

# plik: (nazwa, kolor, lista transformacji); transformacja = (kąt wokół Y [deg], przesunięcie xyz, Z-up->Y-up)
PARTS = {
    "Assembly 1 - Part 1 (3).step": ("Podstawa Ø230 mm", PRINT, [(0, (0, 0, 0), False)]),
    "Assembly 1 - Part 1 (10).step": ("Noga (×3)", PRINT, [(a, (0, 0, 0), False) for a in (0, 120, 240)]),
    "Assembly 1 - Part 1 (1).step": ("Łuk nośny (×3)", PRINT, [(a, (0, 0, 0), False) for a in (0, 120, 240)]),
    "Assembly 1 - Part 1 (14).step": ("Tuleja (×2)", PRINT, [(a, (0, 0, 0), False) for a in (0, 120)]),
    "Assembly 1 - Part 2.step": ("Wieniec zębaty 80 z, Ø190", ROT, [(0, (0, -6, 0), True)]),
    "Assembly 1 - Spur gear (16 teeth).step": ("Zębnik 16 z (m = 2)", GEAR, [(0, (MOTOR_XZ[0], 3, MOTOR_XZ[1]), True)]),
    "Assembly 1.step": ("Silnik krokowy NEMA17", MOTOR, [(0, (MOTOR_XZ[0], -54, MOTOR_XZ[1]), False)]),
    "Assembly 1 - Part 1 (8).step": ("Reflektor kątowy 90° (stelaż)", REFL_W, [(0, (0, 0, 0), False)]),
    "Assembly 1 - Part 3.step": ("Reflektor kątowy 90° (ścianki)", REFL_B, [(0, (0, 0, 0), False)]),
    "Assembly 1 - Part 1 (9).step": ("Półka z ekranem Ø84 mm", METAL, [(0, (0, 0, 0), False)]),
    "Assembly 1 - Part 1.step": ("Sworzeń (×3)", PRINT, [(a, (0, 0, 0), False) for a in (0, 120, 240)]),
    "Assembly 1 - Part 1 (4).step": ("Głowica TX Ø84 mm", CAP, [(0, (0, 0, 0), False)]),
}


def mesh(path, size):
    gmsh.clear()
    gmsh.model.add("m")
    gmsh.model.occ.importShapes(path)
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size / 6)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 16)
    gmsh.model.mesh.generate(2)
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    P = xyz.reshape(-1, 3)
    idx = np.zeros(int(tags.max()) + 1, dtype=np.int64)
    idx[tags.astype(np.int64)] = np.arange(len(tags))
    tris = [idx[nodes.astype(np.int64)].reshape(-1, 3)
            for et, _, nodes in zip(*gmsh.model.mesh.getElements(2)) if et == 2]
    return P, np.vstack(tris)


def place(P, angle, shift, zup):
    Q = P[:, [0, 2, 1]] * np.array([1, 1, -1]) if zup else P.copy()   # (x, y, z) -> (x, z, -y)
    a = np.radians(angle)
    R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    return Q @ R.T + np.array(shift)


def polydata(P, T):
    faces = np.hstack([np.full((len(T), 1), 3), T]).ravel()
    return pv.PolyData(P, faces).compute_normals(split_vertices=True, feature_angle=35)


def plotter(size):
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background("white")
    pl.enable_anti_aliasing("ssaa")
    pl.enable_lightkit()
    return pl


def add(pl, pd, color, metal=False):
    pl.add_mesh(pd, color=color, smooth_shading=True, specular=0.5 if metal else 0.15,
                specular_power=30, ambient=0.18, diffuse=0.85)
    edges = pd.extract_feature_edges(boundary_edges=False, feature_edges=True, manifold_edges=False,
                                     non_manifold_edges=False, feature_angle=40)
    if edges.n_points:
        pl.add_mesh(edges, color="#1c2a3a", line_width=1.2, opacity=0.55)


# opisy na rysunku z opisami: punkt zaczepienia (model, mm), strona etykiety
LABELS = {
    "Antena nadawcza (TX) w głowicy: krążek Al\n(reflektor) + ekran od góry": ((0, 245, -30), "R"),
    "Półka z ekranem: oddziela TX od RX\n(mniejszy przeciek nadajnik → odbiornik)": ((30, 167, 25), "R"),
    "Antena odbiorcza (RX), w połowie\nwysokości, skierowana w dół": ((0, 150, 0), "L"),
    "Obrotowy reflektor kątowy 90°:\nkierunek wiązki = kąt obrotu": ((-45, 110, -10), "L"),
    "Wieniec zębaty 80 z\n(obraca się z reflektorem)": (("LEFTMOST", [(88 * np.cos(a), 15, 88 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 72)]), "L"),
    "NEMA17 + zębnik 16 z\n(przełożenie 1:5)": ((-53.2, -40, -35.6), "L"),
    "Łuki nośne (×3) i nogi (×3):\nnieruchoma rama, druk 3D": ((-95, 150, 60), "R"),
}


def project(pl, p):
    import vtk
    pts = p[0][1] if isinstance(p[0][0], str) else [p[0]]   # ("LEFTMOST", kandydaci) -> najbardziej lewy
    best = None
    for q in pts:
        c = vtk.vtkCoordinate()
        c.SetCoordinateSystemToWorld()
        c.SetValue(*q)
        x, y = c.GetComputedDoubleDisplayValue(pl.renderer)
        if best is None or x < best[0]:
            best = (x, pl.window_size[1] - y)
    return best[0], best[1], p[1]


def annotate(path, anchors):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    img = plt.imread(path)[..., :3]
    rows = np.where((img < 0.97).any(axis=(1, 2)))[0]
    top, bot = max(rows[0] - 30, 0), min(rows[-1] + 30, img.shape[0])
    img = img[top:bot]
    anchors = {k: (x, y - top, s) for k, (x, y, s) in anchors.items()}
    h, w = img.shape[:2]
    pad = 620
    fig = plt.figure(figsize=((w + 2 * pad) / 200, h / 200), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(img, extent=(pad, pad + w, h, 0))
    ax.set_xlim(0, w + 2 * pad); ax.set_ylim(h, 0); ax.axis("off")
    for side in "LR":
        items = sorted([(v[1], k, v[0]) for k, v in anchors.items() if v[2] == side])
        prev = -1e9
        for y, text, x in items:
            ty = min(max(y, prev + 0.13 * h, 0.06 * h), 0.94 * h)   # na wysokości punktu, bez nakładania
            prev = ty
            tx = 30 if side == "L" else w + 2 * pad - 30
            ax.annotate(text, xy=(x + pad, y), xytext=(tx, ty), fontsize=14, color="#1c2a3a",
                        ha="left" if side == "L" else "right", va="center",
                        arrowprops=dict(arrowstyle="-", color="#d6336c", lw=1.2, shrinkA=4, shrinkB=0))
            ax.plot(x + pad, y, "o", ms=5, color="#d6336c")
    fig.savefig(path.replace(".png", "_opis.png"), facecolor="white")
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    raw = {}
    for f in PARTS:
        size = 5.0 if os.path.getsize(os.path.join(SRC, f)) > 500_000 else 2.5
        raw[f] = mesh(os.path.join(SRC, f), size)
    gmsh.finalize()

    placed = []   # (pd, color, metal)
    for f, (_, color, tfs) in PARTS.items():
        P, T = raw[f]
        for ang, shift, zup in tfs:
            placed.append((polydata(place(P, ang, shift, zup), T), color, color == METAL))

    views = {
        # pozycja kamery (kierunek od środka), widok w górę Y
        "izo": (np.array([0.9, 0.55, 1.0]), False),
        "izo2": (np.array([-1.0, 0.5, -0.55]), False),
        "bok": (np.array([0.0, 0.0, 1.0]), True),
        "gora": (np.array([0.0, 1.0, 0.0001]), True),
    }
    center = np.array([0.0, 80.0, 0.0])
    anchors = {}
    for tag, (d, ortho) in views.items():
        pl = plotter((1400, 1400))
        for pd, color, metal in placed:
            add(pl, pd, color, metal)
        d = d / np.linalg.norm(d)
        pl.camera.focal_point = center
        pl.camera.position = center + d * 900
        pl.camera.up = (0, 0, -1) if tag == "gora" else (0, 1, 0)
        if ortho:
            pl.enable_parallel_projection()
        pl.reset_camera()
        pl.camera.zoom(1.1)
        pl.render()
        if tag == "izo2":
            anchors = {k: project(pl, p) for k, p in LABELS.items()}
        pl.screenshot(os.path.join(OUT, f"cad_zlozenie_{tag}.png"))
        pl.close()
    annotate(os.path.join(OUT, "cad_zlozenie_izo2.png"), anchors)

    # katalog części: każda część osobno, siatka i podpisy w matplotlib
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(PARTS)
    cols, rows = 4, int(np.ceil(len(names) / 4))
    fig = plt.figure(figsize=(cols * 3.0, rows * 3.1), dpi=200)
    for i, f in enumerate(names):
        title, color, tfs = PARTS[f]
        P, T = raw[f]
        Q = place(P, 0, (0, 0, 0), tfs[0][2])
        dims = Q.max(0) - Q.min(0)
        pl = plotter((700, 700))
        add(pl, polydata(Q, T), color, color in (METAL, REFL_W))
        c = (Q.max(0) + Q.min(0)) / 2
        pl.camera.focal_point = c
        pl.camera.position = c + np.array([0.9, 0.6, 1.0]) * 500
        pl.camera.up = (0, 1, 0)
        pl.reset_camera()
        img = pl.screenshot(None, return_img=True)
        pl.close()
        ax = fig.add_subplot(rows, cols, i + 1)
        ax.imshow(img); ax.axis("off")
        ax.set_title(f"{title}\n{dims[0]:.0f} × {dims[1]:.0f} × {dims[2]:.0f} mm", fontsize=9.5, color="#1c2a3a")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "cad_czesci.png"), facecolor="white")
    plt.close(fig)
    print("OK:", sorted(p for p in os.listdir(OUT) if p.startswith("cad_")))


if __name__ == "__main__":
    main()
