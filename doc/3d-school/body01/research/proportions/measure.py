"""Probe the supplied stills. Run with Python + NumPy + Pillow, stdout only."""

import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[5]
LIVE = ROOT / "Megumin_3D_Reference/00_live2d_originals"
LOCK = ROOT / "doc/3d-school/stage1g"


def read(path):
    with Image.open(path) as source:
        return np.asarray(source.convert("RGB"), dtype=float)


def register(full, detail, bounds, guess):
    """Fit local magnification and translation, without changing either image."""
    x0, y0, x1, y1 = bounds
    fy, fx = np.mgrid[y0:y1, x0:x1].reshape(2, -1)
    observed = full[fy, fx]
    p = np.array(guess, dtype=float)

    def sample(x, y):
        x = np.clip(x, 0, detail.shape[1] - 1.00001)
        y = np.clip(y, 0, detail.shape[0] - 1.00001)
        i, j = x.astype(int), y.astype(int)
        tx, ty = (x-i)[:, None], (y-j)[:, None]
        upper = detail[j, i] * (1-tx) + detail[j, i+1] * tx
        lower = detail[j+1, i] * (1-tx) + detail[j+1, i+1] * tx
        return (1-ty) * upper + ty * lower

    for _ in range(12):
        x, y = p[0]*fx+p[1], p[0]*fy+p[2]
        dx = (sample(x+0.7, y) - sample(x-0.7, y)) / 1.4
        dy = (sample(x, y+0.7) - sample(x, y-0.7)) / 1.4
        jac = np.stack([dx*fx[:, None]+dy*fy[:, None], dx, dy], axis=2).reshape(-1, 3)
        diff = (observed - sample(x, y)).ravel()
        p += np.linalg.lstsq(jac, diff, rcond=None)[0]
    return dict(scale_dx_dy=p.round(5).tolist(), mean_abs_rgb=round(float(abs(diff).mean()), 2))


def row_runs(img, y, left, right, test):
    mask = test(*img[y, left:right].T)
    changes = np.flatnonzero(np.diff(np.r_[0, mask, 0]))
    return [[int(l+left), int(r+left-1)] for l, r in changes.reshape(-1, 2) if r-l >= 5]


def main():
    full, half, legs, close = (read(LIVE / ("live2d_" + f + ".png"))
                               for f in ("fullbody_front", "halfbody_front",
                                         "legs_boots_highres", "face_hat_closeup"))
    assert full.shape[:2] == (567, 247) and half.shape[:2] == (600, 345)
    assert legs.shape[:2] == (1226, 654) and close.shape[:2] == (295, 335)
    for path, size in (("blender_d02/review/d02/front.png", (1100, 1350)),
                       ("blender_d02/review/d02/face.png", (1100, 1350)),
                       ("refined/04/front.png", (1254, 1254))):
        with Image.open(LOCK/path) as im:
            assert im.size == size

    fits = {
        "half": register(full, half, (26, 14, 220, 380), (1.57, -19.5, -15.4)),
        "close": register(full, close, (23, 12, 220, 197), (1.57, -24, -15.4)),
        "viewer_left_boot": register(full, legs, (79, 455, 111, 540), (4.73, -310, -1376)),
        "viewer_right_boot": register(full, legs, (136, 455, 165, 540), (4.73, -198, -1376)),
    }
    # Manual landmarks on the enlarged half-body, D02 orthographic still, and 04.
    marks = {
        "pupils": ((146.8, 150), (189.5, 147.5), 247, 223),
        "eyes_to_chin": ((168.15, 148.75), (171, 197), 267.3, 239.5),
        "hair_tips_above_ears": ((98.5, 171.8), (254.5, 163.5), 884, 809),
        "mouth_to_chin": ((169, 180), (171, 197), 94.8, 89),
    }
    scale, dx, dy = fits["half"]["scale_dx_dy"]
    estimates = {}
    for name, (a, b, d02, ref04) in marks.items():
        d = np.linalg.norm(np.subtract(a, b)) / scale
        estimates[name] = {
            "distance_in_full_px": round(float(d), 2),
            "H_d02_px": round(float(d * 770.4 / d02), 2),
            "H_04_px": round(float(d * 706.5 / ref04), 2),
        }
    y_chin = (197 - dy) / scale
    h = 88
    dark = lambda r, g, b: r < 160
    rows = {
        "full_neck_y137": row_runs(full, 137, 106, 143, lambda r, g, b: (r>200) & (r>b+40)),
        "full_thigh_y330": row_runs(full, 330, 80, 170, lambda r, g, b: r > 165),
        "full_white_y385": row_runs(full, 385, 75, 120, lambda r, g, b: r > 165),
        "full_dark_y385": row_runs(full, 385, 130, 172,
                                  lambda r, g, b: (r<106) & (b>=67) & (g>=54) & (r>g+7)),
        "full_boot_y533": row_runs(full, 533, 70, 170, dark),
        "detail_boot_y1140": row_runs(legs, 1140, 0, 654, dark),
    }
    ys = np.nonzero(full[:, :, 0] < 210)[0]
    bottom = int(ys.max()) + 0.5
    result = dict(registration=fits, face_scales=estimates, row_spans_inclusive=rows,
                  hat_top=int(ys.min()), boot_bottom=bottom, chin_px=round(y_chin, 2),
                  working_H_px=h, inferred_crown_px=round(y_chin-h, 2),
                  head_counts={v: round(1+(bottom-y_chin)/v, 3) for v in (85, 88, 90)})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
