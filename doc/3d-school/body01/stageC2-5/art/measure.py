"""Read-only checks on the designated Live2D art. Print the measured table."""
from pathlib import Path
from collections import Counter
import json
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[5]
OFFICIAL = ROOT / "Megumin_3D_Reference/00_live2d_originals"
TEX = ROOT / "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png"


def read(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGBA"), dtype=np.int32)


def runs(mask):
    diff = np.diff(np.r_[0, mask, 0])
    return list(zip(np.flatnonzero(diff == 1).tolist(), (np.flatnonzero(diff == -1) - 1).tolist()))


def groups(mask, x=0, y=0):
    # Connectivity of foreground pixels in a texture, not 3D surface connectivity.
    visited = np.zeros_like(mask, dtype=bool)
    h, w = mask.shape
    for j, i in np.column_stack(np.nonzero(mask)):
        if visited[j, i]:
            continue
        visited[j, i] = True
        pts = [(int(i), int(j))]
        for a, b in pts:
            for s, t in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if 0 <= s < w and 0 <= t < h and mask[t, s] and not visited[t, s]:
                    visited[t, s] = True
                    pts.append((s, t))
        yield np.array(pts) + [x, y]


def bounds(px):
    return np.r_[px.min(0), px.max(0)].tolist()


def palette(a, rect, n):
    x, y, w, h = rect
    area = a[y:y + h, x:x + w]
    rgb = area[area[:, :, 3] == 255, :3]
    freq = Counter((rgb @ [65536, 256, 1]).tolist())
    return [[f"#{key:06X}", count] for key, count in freq.most_common(n)]


def orange(y):
    r, g, b, a = atlas[y, :525].T
    return [(l, end) for l, end in runs((2*g > r) & (r - b > 50) & (a > 170))
            if 80 <= l and end - l > 7]


def tie():
    # x = 453 marks the knot stem. x = 83 is the visible tip.
    bands = list(reversed(orange(1989)))
    assert len(bands) == 7
    result = []
    # Sample inside the progressively widening tie and avoid the outer outline.
    for j, ((l, r), offset) in enumerate(zip(bands, (13, 9, 13, 17, 22, 27, 18))):
        samples = []
        for y in range(1989 - offset, 1990 + offset):
            choices = sorted(orange(y), key=lambda q: abs(q[1] - r))
            if choices and abs(choices[0][1] - r) <= offset + 2:
                samples.append((y - 1989, choices[0][1]))
        slope = -np.polyfit(*np.array(samples).T, 1)[0]
        result.append({
            "part": "knot" if j == 0 else f"band_{j}",
            "x_span_at_1989": [l, r],
            "fraction_from_stem": None if not j else [round((453 - v) / 370, 3) for v in (r, l)],
            "upper_edge_slope_screen": round(float(slope), 3),
        })
    return result


def braid():
    r, g, b, a = atlas[50:208, 695:1000].transpose(2, 0, 1)
    mask = (a > 185) & (b > 1.6*g) & (r > 2.5*g) & (r > 184)
    patches = sorted([p.mean(0).tolist() for p in groups(mask, 695, 50) if len(p) >= 32])
    centers = np.array(patches)
    distances = np.linalg.norm(np.diff(centers, axis=0), axis=1)
    return {"bright_centers": centers.round(1).tolist(), "light_to_light_px": distances.round(1).tolist(),
            "shadow_at_958_92": atlas[92, 958, :3].tolist()}


def eligibility(mask, y, ranges, n):
    x0, x1 = ranges
    components = [g for g in groups(mask[y[0]:y[1], x0:x1], x0, y[0]) if len(g) >= n]
    return [bounds(p) for p in sorted(components, key=len, reverse=True)]


atlas = read(TEX)
half = read(OFFICIAL / "live2d_halfbody_front.png")
full = read(OFFICIAL / "live2d_fullbody_front.png")
report = {"texture_islands": {}, "texture_palette": {}, "front_projections": {}}
for key, rect, n in [
    ("collars", (1670, 950, 167, 105), 2000), ("tie", (71, 1921, 460, 126), 20000),
    ("fold", (940, 105, 300, 130), 16000), ("braid", (696, 50, 309, 152), 6000),
    ("clasp_and_tails", (540, 0, 160, 238), 13000),
]:
    x, y, w, h = rect
    report["texture_islands"][key] = [bounds(g) for g in
        groups(atlas[y:y + h, x:x + w, 3] > 127, x, y) if len(g) >= n]
for key, rect in [
    ("shirt", (747, 285, 273, 205)), ("tie", (82, 1965, 410, 76)), ("fold", (965, 117, 250, 108)),
    ("braid", (711, 111, 195, 88)), ("tails", (548, 73, 139, 159)),
    ("clasp", (584, 12, 68, 60)), ("coat", (1060, 236, 165, 304)),
]:
    report["texture_palette"][key] = {"rect_xywh": rect, "counts": palette(atlas, rect, 8)}
report["tie"] = tie()
report["braid"] = braid()
r, g, b, a = atlas.astype(np.int32, copy=False)[10:72, 582:652].transpose(2, 0, 1)
report["clasp_highlights"] = [bounds(z) for z in groups((a > 127) & (g > 232) & (b > 148), 582, 10)
                              if len(z) >= 8]
for name, im, yrange, slit, size in [
    ("half", half, (215, 360), (157, 204), 120), ("full", full, (146, 239), (114, 140), 46)
]:
    r, g, b, a = im.transpose(2, 0, 1)
    berry = (r > 104) & (r > 1.9*g) & (b > g*1.25) & (g < 98)
    gold = (r > 138) & (g > 117) & (r > g + 13) & (g > b + 23)
    report["front_projections"][name] = {
        "combined_yellow_regions": eligibility(gold, yrange, (0, im.shape[1]), size),
        "berry_regions": eligibility(berry, yrange, (0, im.shape[1]), size),
        "tie_yellow_also_included": eligibility(gold, yrange, slit, 10),
    }
print(json.dumps(report, indent=2, ensure_ascii=False))
