"""F01 surface correction from the registered H3.5 projection and approved contours.

Run this module with the project's NumPy/SciPy environment. All internally
computed lengths are in 0.001 BU. Exported offsets are in world BU.
"""
import json
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import LinearNDInterpolator, RectBivariateSpline
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.append(str(ROOT / 'src'))
from geometry import base, source, local, world, section, relax, adjacency, norms, unit, W

K = np.sqrt(.5)


def fade(x, lo, hi):
    u = np.clip((x-lo)/(hi-lo), 0., 1.)
    return u**3 * (10.-15.*u+6.*u*u)


def bell(x, center, width):
    return np.exp(-np.square((x-center)/width))


def top_profile(s):
    # In a 45-degree frame, both shin and dorsal ridge are single-valued.
    z = np.arange(8., 105., .25)
    x = (source['inner_row'][(794-z*4).astype(int), 1]+1-96.5)*.25
    path = np.interp(s, ((x-z)*K)[::-1], ((x+z)*K)[::-1])
    return gaussian_filter(path, 1.22/(s[1]-s[0]))


def dorsal_field(v, f):
    x, y, z = v.T
    n = norms(v, f)
    ok = ((n[:, 0]+n[:, 2] > .09) & (z < 100.) & (x > 14.) & (x < 84.))
    return LinearNDInterpolator(np.c_[(x-z)*K, y][ok], ((x+z)*K)[ok])


def instep(v, raw, f, strength):
    x, y, z = v.T
    s, h = (x-z)*K, (x+z)*K
    u, t = np.arange(-34., 55.01, .25), np.arange(-15., 15.01, .25)
    # Sample the inner SHAPE of the registered H3.5 dorsum independently of
    # the somewhat low profile of its crest. Fit is retained near the sides.
    fields = []
    for k in (raw, v):
        a = dorsal_field(k, f)(u[:, None], t[None, :])
        for row in a:
            valid = np.isfinite(row)
            row[:] = np.interp(t, t[valid], row[valid])
        fields.append(a)
    raw_h, fit_h = fields
    overlay = .26+.60*bell(u[:, None], 5., 11.)
    a = overlay*raw_h+(1.-overlay)*fit_h
    a = gaussian_filter(a, sigma=(4.9*4, 1.58*4), mode='nearest')
    a -= a.max(axis=1, keepdims=True)
    profile = top_profile(u)
    a += profile[:, None]
    wanted = RectBivariateSpline(u, t, a).ev(s, y)
    # Exclude the lateral walls and taper across the malleoli.
    sel = fade(s, -23., -5.)*fade(s, 51., 38.)*fade(h, 34., 46.)
    sel *= fade(np.abs(y), 15., 8.)*fade(x, 15., 27.)*fade(z, 5., 14.)
    sel *= fade(x, 75., 64.)
    shift = np.clip(wanted-h, -3., 3.)*sel*strength*K
    return v + np.c_[shift, 0.*shift, shift]


def support_and_ball(v, strength):
    p = v.copy()
    x, y, z = v.T
    # Square off the low heel very gradually. Preserve the E02 floor height
    # and broad contact, and roll the rear edge into the plantar surface.
    heel = fade(x,-6.,7.)*fade(x,29.,17.)
    under = fade(z, 14., 5.)
    lateral = fade(abs(y+.22), 2., 10.5)
    p[:, 2] -= (.846*strength*heel*lateral*bell(z,0.,5.25))*np.maximum(z, 0.)
    p[:, 1] += (.055*y-.10)*strength*heel*under
    p[:, 0] -= .41*strength*bell(x,-2.8,3.65)*bell(z,2.,3.4)
    # Fit the rise of the inner arch. Keep the outside support continuous.
    rise = .47*bell(x,24.4,6.)-.232*bell(x,46.,7.)-.088*bell(x,58.,4.8)
    p[:, 2] += rise*fade(z,0.,.72)*fade(z,14.,5.)*strength
    # Round the upper metatarsal wall to meet the measured front/back width.
    scale = fade(abs(y), 6., 18.)*bell(x,59.,14.)*fade(x,75.,64.)
    outward = (1.74+.22*np.tanh(y/6.))*bell(z,12.5,5.8)
    inward = .45*bell(z,3.5,4.3)
    p[:, 1] += strength*np.sign(y)*(outward-inward)*scale
    return p


def fair_surface(v, f, g, sigma, influence):
    """Approximate each local patch by a quadratic in its smooth tangent frame.

    Vertices are not relaxed toward a shrinking centroid. Move in the normal
    direction only, sampling by physical area so different quad widths do not
    create changes in highlight flow.
    """
    n = unit(relax(norms(v, f),g,5))
    a,b,c = v[f].transpose(1,0,2)
    area = np.linalg.norm(np.cross(b-a,c-a),axis=1)
    weights = np.bincount(f.ravel(), weights=area.repeat(3), minlength=len(v))
    iu = np.flatnonzero(influence>1.e-6)
    nd = n[iu]
    ua = np.eye(3)[np.argmin(np.abs(nd),axis=1)]
    u = unit(np.cross(nd,ua))
    w = np.cross(nd,u)
    frame = np.stack([u,w,nd],axis=2)
    tree = cKDTree(v)
    out = v.copy()
    for k in range(0, len(iu), 96):
        sl = slice(k, k+96)
        section_ids = iu[sl]
        p = v[section_ids]
        inds = tree.query_ball_point(p, 3.15*sigma, return_sorted=False)
        size = np.array([len(item) for item in inds])
        a = np.repeat(np.arange(len(p)), size)
        b = np.concatenate(inds)
        r = (v[b]-p[a])/sigma
        x,y,z = np.einsum('ni,nij->nj', r, frame[sl][a]).T
        d2 = np.einsum('ij,ij->i',r,r)
        cos = np.einsum('ij,ij->i',nd[sl][a],n[b])
        wt = np.exp(-.5*d2)*weights[b]*fade(cos,.20,.85)*fade(d2,3.15**2,2.5**2)
        A = np.c_[np.ones_like(x), x, y, x*x, x*y, y*y]
        C = np.c_[A,z]*wt[:,None]
        i0 = np.r_[0,size.cumsum()[:-1]]
        bmat = np.add.reduceat(A[:,:,None]*C[:,None,:],i0,axis=0)
        height = np.linalg.solve(bmat[:,:,:6], bmat[:,:,6:])[:,0,0]
        out[section_ids] += (height*sigma*influence[section_ids])[:,None]*nd[sl]
    return out


def refine(v, raw, f, q, strong):
    x, y, z = v.T
    g = adjacency(v, q)
    p = instep(v, raw, f, 1. if strong else .84)
    p = support_and_ball(p, 1. if strong else .65)
    # Smooth adjoining curvature without erasing the natural ankle widths.
    fadeout = fade(x,75.,64.)*fade(z,76.,47.)*fade(z,.00,1.4)
    upper = fadeout*fade(z,9.,19.)
    ankle = upper*fade(x,8.,25.)*fade(z,60.,39.)
    p = fair_surface(p,f,g,4.6 if strong else 3.5, .75*upper+.22*ankle)
    p = fair_surface(p,f,g,3.35 if strong else 2.65, .94*fadeout)
    p = fair_surface(p,f,g,2.1, .83*fadeout)
    p[v[:,2] < .001] = v[v[:,2] < .001]
    p[v[:,0] >= 75.] = v[v[:,0] >= 75.]
    return p


def profile_report(v, f):
    # The dorsal height is measured at exact triangle intersections.
    xx = np.arange(32., 74.5,.25)
    slice_f = f[np.all(v[f,2]<78.,axis=1)]
    apex = section(v,slice_f,xx,0)[:,5]
    xcol = (xx*4+96).astype(int)
    ref = (794.5-source['inner_mask'][530:,xcol].argmax(axis=0)-530)*.25
    delta = (apex-ref)*4.
    z0 = np.arange(8.,19.01,.25)
    spans = section(v,f,z0)[:,[1,4]]
    front = source['front_row'][(799-4*z0).astype(int)]
    back = source['back_row'][(797-4*z0).astype(int)][:,::-1]
    ideal = ((front+[0.,1.]-278.5)+(283.5-back-[1.,0.]))*.125
    widths = np.abs(4*(spans-ideal)).mean(axis=0)
    heel = section(v, f[np.all(v[f,0]<24.,axis=1)],np.array([.5, 1.,2.]))[:,[1,4]]
    s = np.arange(-10.,20.1, .25)
    h = dorsal_field(v,f)(s[:,None],np.arange(-10,10.1,.5)[None,:])
    curv = np.abs(np.gradient(np.gradient(h,.25,axis=0),.25,axis=0))
    return dict(dorsum_mean_abs_px=round(abs(delta).mean(),3),
                dorsum_max_abs_px=round(abs(delta).max(),3),
                dorsum_every_4_mBU_px=delta[::16].round(2).tolist(),
                metatarsal_sides_px=widths.round(3).tolist(),
                heel_width_mBU=np.diff(heel,axis=1).ravel().round(3).tolist(),
                ankle_curvature_raw95=round(np.percentile(curv,95),4))


def geometry_report(v, g, original):
    f, q = g['f'],g['q']
    def fn(k):
        a,b,c = k[f].transpose(1,0,2)
        return np.cross(b-a,c-a)
    n = fn(v)
    fold = np.sum(unit(n)*unit(fn(original)),axis=1)
    qn = unit(np.cross(v[q[:,2]]-v[q[:,0]],v[q[:,3]]-v[q[:,1]]))
    edges = np.sort(np.c_[q.ravel(),np.roll(q,1,axis=1).ravel()], axis=1)
    idx = np.argsort(edges[:,0]*len(v)+edges[:,1])
    pairs = np.flatnonzero(np.all(edges[idx[:-1]]==edges[idx[1:]],axis=1))
    angle = np.degrees(np.arccos(np.clip((qn[idx[pairs]//4]*qn[idx[pairs+1]//4]).sum(axis=1),-1.,1.)))
    x,y,z = v[edges[idx[pairs]]].mean(axis=1).T
    def angles(sel):
        return np.percentile(angle[sel],[95,99,100]).round(3).tolist()
    return dict(min_area_mBU2=float(np.linalg.norm(n,axis=1).min()*.5),
                flipped=int((fold<=0).sum()),
                min_normal_dot=round(fold.min(),5),
                instep_deg=angles((x>24)&(x<54)&(z>24)&(z<51)),
                arch_deg=angles((x>25)&(x<55)&(z>1)&(z<24)),
                ankle_deg=angles((x>4)&(x<25)&(z>31)&(z<66)),
                heel_deg=angles((x<=23)&(z<21)))


def main():
    vertices = [np.load(W/f'fit{k}.npz')['v'] for k in 'LR']
    left, right = [local(v,s) for v,s in zip(vertices,[1,-1])]
    original = [local(g['v'],s) for g,s in zip(base,[1,-1])]
    distance, mirror = cKDTree(original[0]).query(original[1])
    assert np.unique(mirror).size == len(left)
    assert distance[original[1][:,2]<80.].max() < .001
    g = base[0]
    raw = np.load(W/'projection.npz')['k']
    report = {}
    for name in ['fit', 'strong', 'soft']:
        u = left if name=='fit' else refine(left,raw,g['f'],g['q'],name=='strong')
        d = u-left
        result = dict(max_offset_mBU=round(np.linalg.norm(d,axis=1).max(),4),
                      profile=profile_report(u,g['f']))
        deltas = {}
        for k, s, fit, before, g0, o, shift in zip('LR',[1,-1],vertices,[left,right],base,original,[d,d[mirror]]):
            world_v = world(before+shift,s)
            delta = world_v-fit
            assert not delta[before[:,2]>80.].any()
            assert not delta[before[:,0]>75.01].any()
            assert not delta[before[:,2]<.001].any()
            assert world_v[:,2].min()==fit[:,2].min()
            deltas[k] = delta
            result[k] = geometry_report(local(fit+delta,s), g0, o)
            assert result[k]['flipped']==0
        report[name] = result
        print(name, json.dumps(result, ensure_ascii=False),flush=True)
        if name!='fit':
            np.savez_compressed(HERE/(name+'.npz'),**deltas)
    (HERE/'local.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()
