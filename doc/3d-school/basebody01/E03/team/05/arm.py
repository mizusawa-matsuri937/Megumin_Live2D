"""E03 elbow/forearm/carpal weights on the N01 rest surface.

Coordinates in BU, +X forward, +Y left, +Z up. Pass only one arm's points.
Proximal blend with shoulder, distal blend with hand/finger weights are caller-owned.
Maps unchanged onto the cuff/gauntlet where needed. No Blender dependency.
"""
import numpy as np

# N01 joints.json, SHA256 e42c49deea96f43789fd9ea796016154e86098b71bd55bb913d360d14aba6e2d
# Per-side shoulder, elbow, wrist, palm and positive elbow flexion axis.
LANDMARKS = {
    "L": ((.032, .082, .877), (.026, .147, .731),
          (.05047994954420433, .20362951700560955, .586286848820551),
          (.05602299658209085, .21464470144361258, .5602934474349022),
          (0., -.9312370326153919, -.3644140352479299)),
    "R": ((.032, -.082, .877), (.026, -.147, .731),
          (.05021949446046017, -.20177134461117877, .5860518129762953),
          (.055826731398701666, -.21268595433980225, .5600297695547343),
          (0., -.9354440545252419, .3534747810712618)),
}

def unit(v):
    return v / np.linalg.norm(v)

def frame(side):
    shoulder, elbow, wrist, palm, hinge = np.asarray(LANDMARKS[side])
    fore = unit(wrist - elbow)
    tangent = unit(fore + unit(elbow - shoulder))
    inner = unit(np.cross(hinge, tangent))
    hand = unit(fore + unit(palm - wrist))
    return elbow, wrist, hinge, tangent, inner, fore, hand

def smooth(x, lo, hi):
    u = np.clip((x - lo)/(hi - lo), 0., 1.)
    return u*u*(3. - 2.*u)

def project(p, side):
    p = np.asarray(p)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError("arm.weights expects world coordinates N×3 in BU")
    elbow, wrist, hinge, tangent, inner, fore, hand = frame(side)
    # Strided dots avoid large matrix-product thread pools during batch builds.
    q = p - elbow
    dot = lambda a,b: np.einsum('ij,j->i',a,b)
    return dot(q,tangent), dot(q,inner), dot(q,fore), dot(p-wrist,hand)

def elbow_blend(t, r):
    half = .044 + .021*smooth(r, -.014, .014)
    return smooth(t, -half, half)

def components(p, side, candidate='D'):
    t,r,s,u = project(p,side)
    if candidate == 'A':
        # Short conventional envelopes, deliberately recorded as a comparator.
        b = smooth(t, -.028, .028)
        a = smooth(s, .011, .149)
        w = smooth(u, -.009, .009)
    elif candidate == 'B':
        b = elbow_blend(t,r)
        a = smooth(s, .052, .132)
        w = smooth(u, -.016, .016)
    elif candidate == 'C':
        # Measured on the N01 left and right elbow at +130 degrees.
        # Keep 100% upper arm toward shoulder, avoid the 24-row wrist seam.
        b = smooth(t, -.065, .065)
        a = smooth(s, .052, .132)
        w = smooth(u, -.016, .016)
    elif candidate == 'D':
        # Team 10 C3: preserve a narrow flexion crease without an inner fold.
        b = .624*smooth(t,-.066,.066) + .376*smooth(t,-.03036,.03036)
        a = smooth(s, .052, .132)
        w = smooth(u, -.016, .016)
    else:
        raise ValueError(candidate)
    return (1.-b, b*(1.-a), b*a*(1.-w), b*a*w)

def weights(p, side):
    """Normalized raw weights. Use Armature Preserve Volume and twist compensation on hand."""
    names = ('upper_arm', 'forearm', 'twist', 'hand')
    return {name+'.'+side: w for name,w in zip(names,components(p,side))}
