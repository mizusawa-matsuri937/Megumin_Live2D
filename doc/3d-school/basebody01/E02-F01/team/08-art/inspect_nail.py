"""Compare the projected nail limits without modifying any images or meshes."""
import json
import sys

import numpy as np
from inspect_tone import ROOT, panel_rgb


def sample(image, mesh=None):
    rgb = panel_rgb(image)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    y = lum[:, 220:236].mean(axis=1)
    result = dict(
        image=str(image.relative_to(ROOT)),
        upper_valley_px=int(y[755:766].argmin()+755),
        lower_valley_px=int(y[769:775].argmin()+769),
    )
    if mesh is not None:
        data = np.load(mesh)
        v = data["v"].astype(float) - [0, .0667, .018]
        h, u, gate = data["uvw"].T
        radius = (np.abs(h)**2.71 + np.abs(u)**2.71)**(1/2.71)
        mask = (v[:, 1] < -.007) & (gate > .5) & (radius < 1.02)
        x = v[mask, 0]
        result.update(
            file=str(mesh.relative_to(ROOT)),
            approximate_vertex_span_px=round(float(np.ptp(x)/.00025), 2),
            count=int(len(x)),
        )
    return result


if __name__ == "__main__":
    names = sys.argv[1:] or ["arc", "curve", "polish", "finish", "satin"]
    out = [sample(ROOT / "input/front.png")]
    for name in names:
        out.append(sample(ROOT / f"work/tests/{name}/front.png", ROOT / f"work/{name}L.npz"))
    print(json.dumps(out, indent=2))
