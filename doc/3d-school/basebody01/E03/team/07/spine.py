"""Temporary E03 torso skin, N01 rest-world BU (+X front, +Y left, +Z up).

Input is already restricted to the torso by the caller.  Shoulder, arm, neck
and thigh envelopes replace a *fraction* of this partition. This module does
not classify those regions. All coefficients concern rotations of the named
bones relative to their parents, about axes of the undeformed armature space.
No Blender dependency, no scene access, and no I/O at import time.
"""
from __future__ import annotations
import numpy as np

BONES = ('pelvis', 'lumbar', 'spine', 'chest', 'upper_chest')
N01 = ('pelvis', 'spine', 'waist', 'chest', 'thorax')
# Successive angular transitions, in ascending order at BOTH ends.  Wider near
# the waist where the two lowest axes are only .047 BU apart. The last ramp
# anticipates the high thorax pivot to meet the neck-root envelope by .918.
INTERVALS = ((.625, .757), (.666, .804), (.747, .885), (.817, .917))
# Pelvis stays under independent support control, so an isolated torso lean
# does not move planted feet or apply an extra rotation to the thigh.
SHARES = {
    'pitch': (0., .24, .34, .28, .14),
    'side':  (0., .22, .34, .30, .14),
    'turn':  (0., .16, .29, .34, .21),
}


def _partition(z, intervals):
    """Turn monotonic cumulative revolutions into a partition of unity."""
    prev = np.ones_like(z)
    out = {}
    for name, (low, high) in zip(BONES, intervals):
        f = np.clip((z - low) / (high - low), 0., 1.)
        # Quintic smoothstep, evaluating the upper branch as 1 - S(1-f)
        # avoids negative roundoff near the upper end.
        t = np.minimum(f, 1. - f)
        s = t * t * t * (10. + t * (-15. + 6. * t))
        s = np.where(f < .5, s, 1. - s)
        out[name] = prev - s
        prev = s
    out[BONES[-1]] = prev
    return out


def weights(p, side=None):
    """Return {name: Nx1 flattened weights} for rest Nx3 torso points."""
    p = np.asarray(p)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError('Expected N x 3 rest-world points')
    return _partition(np.asarray(p[:, 2], dtype=np.float64), INTERVALS)


def rotations(pitch=0., side=0., turn=0.):
    """Rest-world rotation vectors (degrees) for each relative rotation.

    pitch positive leans forward, side positive bends left, turn positive
    turns left. For mixed poses the vector is one exponential-map rotation
    per bone, not a triple of Euler angles.
    """
    return {
        b: (-float(side)*SHARES['side'][i],
             float(pitch)*SHARES['pitch'][i],
             float(turn)*SHARES['turn'][i])
        for i,b in enumerate(BONES)
    }

# Additional candidate measured after evaluating the neighboring skin fields.
# Retain rotations() above for reproducing the isolated comparison.
COORDINATED_SHARES = {
    'pitch': (0., .17, .40, .25, .18),
    'side':  (0., .28, .40, .25, .07),
    'turn':  (0., .27, .40, .27, .06),
}


def coordinated_rotations(pitch=0.,side=0.,turn=0.):
    """Same convention as rotations(), accounting for shoulder-band coupling."""
    return {bone: (-float(side)*COORDINATED_SHARES['side'][i],
                    float(pitch)*COORDINATED_SHARES['pitch'][i],
                    float(turn)*COORDINATED_SHARES['turn'][i])
            for i,bone in enumerate(BONES)}
