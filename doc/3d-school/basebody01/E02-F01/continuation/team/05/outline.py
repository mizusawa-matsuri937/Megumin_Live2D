"""R1 forefoot outline, measured in world BU. No writes outside this directory."""
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def local(v, side):
    p = v.astype(np.float64).copy()
    p[:, 1] = p[:, 1] - .0667 if side == "L" else -p[:, 1] - .0674
    p[:, 2] -= .018
    return p


def rise(t, lo, hi):
    """C2 unit ramp. Both ends have zero slope and zero curvature."""
    f = np.clip((t - lo) / (hi - lo), 0., 1.)
    return f**3 * (10. + f * (-15. + f*6.))


def band(t, a, b, c, d):
    return rise(t, a, b) * rise(-t, -d, -c)


def weights(v, side):
    x, y, z = (1000. * local(v, side)).T
    medial = (band(x, 38., 57., 61., 72.) * rise(-y, 7., 18.)
              * band(z, 3., 12., 13.8, 22.))
    lateral = (band(x, 36., 53., 55., 72.) * rise(y, 8., 18.)
               * band(z, 7., 14., 14.2, 21.))
    return medial, lateral


def delta(v, side, medial=.000530, lateral=.000155):
    wm, wl = weights(v, side)
    d = np.zeros_like(v, dtype=np.float64)
    d[:, 1] = (1 if side == "L" else -1) * (medial*wm - lateral*wl)
    return d


def build():
    out = {}
    for side in "LR":
        with np.load(ROOT / "work" / f"reopen{side}.npz") as data:
            v = data["v"]
            p = local(v, side)
            d = delta(v, side)
            assert v.shape == d.shape == (22385, 3) and np.isfinite(d).all()
            assert np.array_equal(v, data["Basis"]) and np.array_equal(v, data["half"]) and np.array_equal(v, data["rod"])
            fixed = ((p[:, 0] >= .072) | (p[:, 0] <= .036) | (p[:, 2] <= .003)
                     | (p[:, 2] >= .022) | data["nail"].any(axis=1))
            assert not d[fixed].any() and not d[:, (0, 2)].any()
            out[side] = d
            print(side, "peak |dy|", np.abs(d).max(), "moved after f32", np.count_nonzero((d+v).astype(v.dtype) != v))
    np.savez_compressed(HERE / "outline.npz", **out)


if __name__ == "__main__":
    build()
