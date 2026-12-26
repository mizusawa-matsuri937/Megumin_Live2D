"""Measure a few visible silhouette landmarks on unmodified, full-resolution source PNGs."""
from pathlib import Path
import json

import numpy as np
from PIL import Image


OUT = Path(__file__).resolve().parent
BASE = OUT.parents[2]
SOURCES = {"A03": "../assembly03", "K": "E01", "E02": "E02", "R2": "E02-F01/continuation"}


def interval(bits):
    found = np.flatnonzero(bits)
    return [int(found[0]), int(found[-1])]


def span(bits):
    a, b = interval(bits)
    return b - a + 1


def read(version, view, shoes):
    prefix = ("shoe_" if shoes else "bare_") if version == "R2" else ("" if shoes else "flat_")
    p = BASE / SOURCES[version] / "review" / "color" / (prefix + view + ".png")
    with Image.open(p) as im:
        assert im.size == (1440, 2560) and im.mode == "RGB"
        rgb = np.asarray(im, dtype=np.int16)
    return np.max(np.abs(rgb - rgb[0, 0]), axis=-1) > 10


def sample(mask, view):
    result = {
        "height_px": span(mask.any(axis=1)),
        "head_span_px": span(mask[:480].any(axis=0)),
        "foot_span_px": span(mask[2330:].any(axis=0)),
    }
    if view == "front":
        result["sleeves_y625"] = interval(mask[625])
        result["fingertip_rows"] = [interval(mask[:1500, x:x+350].any(axis=1))[1] for x in (90, 1000)]
        result["lower_leg_spans"] = {
            y: [interval(mask[y, :720]), [x + 720 for x in interval(mask[y, 720:])]]
            for y in (1680, 1910, 2040, 2080, 2120, 2160, 2280, 2350, 2420)
        }
    elif view in ("l90", "r90"):
        result["profile_rows"] = {y: interval(mask[y]) for y in (1910, 2030, 2070, 2110, 2180, 2300)}
    return result


if __name__ == "__main__":
    results = {}
    for version in SOURCES:
        for shoes in ((True,) if version == "A03" else (True, False)):
            label = version + ("_shoe" if shoes else "_bare")
            results[label] = {}
            for view in ("front", "l45", "l90", "r90", "back"):
                record = sample(read(version, view, shoes), view)
                if version == "A03":
                    # The cape and cuffs cover the lower limbs and shoulders.
                    record = {key: val for key, val in record.items() if key.endswith("_px")}
                results[label][view] = record
            print(label, results[label]["front"], results[label]["l90"])
    (OUT / "rows.json").write_text(json.dumps(results, indent=2) + "\n")
