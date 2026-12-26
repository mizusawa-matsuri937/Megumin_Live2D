"""Sample sagittal contours where the front-facing V-shaped crease appears.

Reads only local L.npz/fitL.npz or additional v arrays in E02 world BU.
For surface candidates a key L is treated as a world BU offset added to fitL.
No scene, model editing, or image output. X is depth toward the camera.
"""
from pathlib import Path
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
COLS = (238, 245, 250, 260, 272, 285, 296, 304, 312)
ROWS = np.arange(616, 720)
DEPTH_WINDOW = (638, 697)
PX = .00025


def evaluate(path):
    candidate = np.load(path)
    if "v" in candidate.files:
        vertices = candidate["v"].astype(float)
    else:
        vertices = np.load(ROOT / "work/fitL.npz")["v"].astype(float) + candidate["L"]
    faces = np.load(ROOT / "work/L.npz")["f"]
    tris = vertices[faces]
    edges = np.roll(tris, 1, axis=1)
    out = []
    for col in COLS:
        yw = .0667 + PX * (col + .5 - 278.5)
        zw = .018 + PX * (799.5 - ROWS - .5)
        crossing = (tris[..., 1] > yw) != (edges[..., 1] > yw)
        a, b = tris[crossing], edges[crossing]
        c = a + (b-a) * ((yw-a[:, 1]) / (b[:, 1]-a[:, 1]))[:, None]
        p, q = c[0::2], c[1::2]
        dz = q[:, 2] - p[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (zw[:, None] - p[:, 2]) / dz
            x = p[:, 0] + t * (q[:, 0] - p[:, 0])
        x = np.where((t >= 0) & (t <= 1), x, -np.inf).max(axis=1)
        if not np.isfinite(x).all():
            raise ValueError(f"Missing section in column {col}")
        tangent = np.rad2deg(np.arctan(np.gradient(x, PX)))
        delta = tangent[8:] - tangent[:-8]
        line = ROWS[4:-4]
        window = (line >= DEPTH_WINDOW[0]) & (line < DEPTH_WINDOW[1])
        i = int(np.where(window, delta, -np.inf).argmax())
        out.append(dict(
            x_px=col,
            y_px=int(line[i]),
            xyz_BU=np.round([x[i+4], yw, zw[i+4]], 7).tolist(),
            tangent_change_deg=round(float(delta[i]), 2),
            subsequent_min_deg=round(float(delta[i+1:i+16].min()), 2),
        ))
    return dict(file=str(path.relative_to(ROOT)), sample=out)


if __name__ == "__main__":
    files = [ROOT / "work/fitL.npz"] + [Path(s).resolve() for s in sys.argv[1:]]
    print(json.dumps([evaluate(p) for p in files], ensure_ascii=False, indent=2))
