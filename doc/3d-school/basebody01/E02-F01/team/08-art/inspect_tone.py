"""Read-only visual diagnostics. Run with optional additional front PNG paths.

No PNG output. All statistics are sampled in the approved panel frame, anchored
to (566, 887). The foot must face forward with the hallux on the image left.
"""
from pathlib import Path
import json
import hashlib
import sys
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def panel_rgb(path):
    with Image.open(path) as image:
        w, h = image.size
        scale = w // 566
        if not (scale and w == 566 * scale and h == 887 * scale):
            raise ValueError(f"{path.name}: expected whole-number 566 x 887 multiple")
        rgb = np.asarray(image)[..., :3]
        if rgb.dtype != np.uint8:
            raise ValueError(f"{path.name}: expected 8-bit PNG channels from decoder")
        # Bin samples over each reference pixel. Never save the result as an image.
        binned = rgb.reshape(887, scale, 566, scale, 3).mean(axis=(1, 3))
    return binned


def evaluate(path):
    rgb = panel_rgb(path)
    y = rgb @ np.array([0.2126, 0.7152, 0.0722])
    # Darker than 10 px either side vertically. Find the strongest valley on
    # each column in two bands where the second transfer showed hard seams.
    def valley(x1, x2, y1, y2):
        v = (y[y1-10:y2-10, x1:x2] + y[y1+10:y2+10, x1:x2]) / 2 - y[y1:y2, x1:x2]
        return np.percentile(v.max(axis=0), [50, 90]).round(2).tolist()

    # Compare fractional brightness deficit across projected toe clefts.
    # No thresholding by skin tone and no identification of geometric voids.
    clefts = []
    for x in (252, 284, 313, 340):
        band = y[770:785, x-10:x+11]
        ratios = band / np.percentile(band, 90, axis=1)[:, None]
        eqwidth = np.clip(1 - ratios, 0, None).sum(axis=1)
        clefts.append(dict(
            x=x,
            median_relative_minimum=round(float(np.median(ratios.min(axis=1))), 3),
            dark_equivalent_px=round(float(np.median(eqwidth)), 3),
        ))
    low = y[786:794, 214:344]
    return dict(
        file=str(path.relative_to(ROOT)),
        ankle_valley_p50_p90=valley(237, 316, 638, 698),
        hallux_root_valley_p50_p90=valley(221, 241, 729, 755),
        calf_centre_mean=round(float(y[220:301, 268:292].mean()), 2),
        instep_centre_mean=round(float(y[684:721, 257:296].mean()), 2),
        toe_pad_p10_p50=np.percentile(low, [10, 50]).round(2).tolist(),
        clefts=clefts,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        nail1_rgb=np.round(rgb[765:771, 219:237].mean((0, 1)), 1).tolist(),
        nail2_rgb=np.round(rgb[779:785, 266:276].mean((0, 1)), 1).tolist(),
    )


if __name__ == "__main__":
    files = [ROOT / s for s in ["input/front.png", "work/raw_front.png", "work/fit_front.png"]]
    files += [Path(s).resolve() for s in sys.argv[1:]]
    print(json.dumps([evaluate(p) for p in files], ensure_ascii=False, indent=2))
