"""Planar sections of A02's source triangles. All arithmetic in world BU."""

import numpy as np


def cut(v, f, axis, pos):
    """Intersect triangles with a plane. Return world segments and face numbers."""
    d = v[:, axis] - pos
    mask = d[f] > 0
    idx = np.flatnonzero(np.any(mask, axis=1) & ~np.all(mask, axis=1))
    if not len(idx):
        return np.empty((0, 2, 3)), idx
    facets = f[idx]
    # Exactly two oriented edges straddle the plane in each intersecting triangle.
    i, j = np.where(mask[idx] != mask[idx][:, [1, 2, 0]])
    a, b = facets[i, j], facets[i, (j + 1) % 3]
    t = d[a] / (d[a] - d[b])
    edges = (v[a] + t[:, None] * (v[b] - v[a])).reshape((-1, 2, 3))
    ok = np.any(edges[:, 0, :] != edges[:, 1, :], axis=1)
    return edges[ok], idx[ok]


def scan(seg, axis, pos, output=0):
    """Evaluate intersections of a planar section with another plane."""
    inside = seg[:, :, axis] > pos
    idx = np.flatnonzero(inside[:, 0] != inside[:, 1])
    a, b = seg[idx, 0], seg[idx, 1]
    t = (pos-a[:, axis]) / (b[:, axis] - a[:, axis])
    values = a[:, output] + t * (b[:, output] - a[:, output])
    order = np.argsort(values)
    return values[order], idx[order]


def tri_box(v, f, lo, hi):
    """Return numbers of triangles whose world AABBs touch a query box."""
    return np.flatnonzero(~(np.any(np.all((v < lo)[f], axis=1), axis=1) |
                            np.any(np.all((v > hi)[f], axis=1), axis=1)))


def pair_ranges(v, f, w, g, width=.0010):
    """Broad phase over two small triangle soups, using a sorted regular grid."""
    p, q = v[f], w[g]
    a, b = np.min(p, axis=1), np.max(p, axis=1)
    c, d = np.min(q, axis=1), np.max(q, axis=1)
    lo, hi = np.maximum(np.min(a, axis=0), np.min(c, axis=0)), np.minimum(np.max(b, axis=0), np.max(d, axis=0))
    if (lo > hi).any():
        return np.empty((0, 2), dtype=int)
    dims = 1 + ((hi - lo) / width).astype(int)
    stride = np.array([1, dims[0], dims[0] * dims[1]])
    def encode(low, high):
        valid = np.flatnonzero(np.all((low <= hi) & (high >= lo), axis=1))
        L = ((np.maximum(lo, low[valid]) - lo) / width).astype(int)
        H = ((np.minimum(hi, high[valid]) - lo) / width).astype(int)
        counts = H-L+1
        rep = np.prod(counts, axis=1)
        selected = np.repeat(np.arange(len(rep)), rep)
        counter = np.arange(len(selected)) - np.repeat(np.cumsum(rep)-rep, rep)
        I, J, _ = counts[selected].T
        bins = (L[selected] @ stride + counter % I
                + counter // I % J * stride[1] + counter // (I*J) * stride[2])
        perm = np.argsort(bins)
        return bins[perm], valid[selected[perm]]
    s, si = encode(a, b)
    t, ti = encode(c, d)
    l = np.searchsorted(t, s, 'left')
    r = np.searchsorted(t, s, 'right')
    n = r-l
    i = np.repeat(si, n)
    j = ti[np.arange(len(i)) + np.repeat(r-np.cumsum(n), n)]
    valid = np.all((a[i] <= d[j]) & (b[i] >= c[j]), axis=1)
    encoded = np.unique(i[valid] * len(g) + j[valid])
    return np.stack([encoded // len(g), encoded % len(g)], axis=1)


def intersect(v, f, w, g, same=False):
    """Proper crossings, excluding triangle pairs sharing any vertex in a self test.
    Coplanar-only contacts are outside the scope of this diagnostic."""
    pairs = pair_ranges(v, f, w, g)
    if same:
        i, j = pairs.T
        pairs = pairs[(i < j) & ~np.any(f[i, :, None] == g[j, None, :], axis=(1, 2))]
    def test(s, t):
        e0, e1 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        normal = np.cross(e0, e1)
        dist = np.einsum("ijk,ik->ij", s - t[:, :1], normal)
        ans = np.zeros(len(s), bool)
        for k in range(3):
            p, q = dist[:, k], dist[:, (k+1)%3]
            o = np.flatnonzero(p*q < 0)
            if len(o):
                point = s[o, k] + (p[o]/(p[o]-q[o]))[:, None] * (s[o, (k+1)%3] - s[o, k])
                directions = np.roll(t[o], -1, axis=1)-t[o]
                inside = np.einsum("ijk,ik->ij", np.cross(directions,point[:,None]-t[o]), normal[o])
                ans[o] |= np.all(inside >= 0, axis=1)
        return ans
    i, j = pairs.T
    return pairs[test(v[f[i]],w[g[j]]) | test(w[g[j]],v[f[i]])]
