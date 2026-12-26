"""E03 · 肩带局部权重。输入 N×3 BU 世界坐标。依赖 numpy 与本目录 band.npy，独立于 bpy。"""
from pathlib import Path
import numpy as np
_BAND = np.load(Path(__file__).with_name("band.npy"))


def _ease(x):
    t = np.clip(x, 0., 1.)
    return t*t*(3.-2.*t)


def _ramp(x, softness=.14):
    """Linear middle with C1-softened ends. Input is a linear influence."""
    v = np.minimum(x, 1.-x)
    r = np.clip((v+softness)/(2.*softness), 0., 1.)
    y = np.where(v < softness, softness*r*r, v)
    return np.where(x < .5, y, 1.-y)


def _split(p, side, upper, band):
    x,y,z = p.T
    # Scapular contribution fades toward the anterior deltoid and collar.
    blade = .58*_ease((.046-x)/.036)*_ease((.919-z)/.045)
    rest = 1.-upper
    return {'upper_chest':rest*(1.-band),
            'clavicle.'+side:rest*band*(1.-blade),
            'scapula.'+side:rest*band*blade,
            'upper_arm.'+side:upper}


def analytic(p, side):
    """upper_chest is the residual available for the spine/neck weight field."""
    if side not in ('L','R'):
        raise ValueError("side must be 'L' or 'R'")
    p = np.asarray(p,dtype=float)
    x,u,z = p.T * 1000
    u = u if side=='L' else -u
    d = 877.-z
    # Broader transition around the cap, narrower across the axial saddle.
    slope = _ramp(.385 + .0064*d + .009*(u-82.))
    pit = _ease((d-22.)/58.)
    gap = _ease((u-(37.+36.*pit))/(47.-28.*pit))
    arm = gap*slope
    band = _ease((u-21.)/54.)*_ease((z-799.)/82.)
    return _split(p,side,arm,band)


def basic(p,side):
    """Reference sleeve test with only a lateral influence gradient."""
    p=np.asarray(p,dtype=float)
    x,u,z=p.T*1000
    u=u if side=='L' else -u
    return _split(p,side,_ease((u-68.)/32.),np.zeros(len(p)))


def _correction(y,z):
    """Cubic tensor-product residual, shared by both sides and both layers."""
    window = (_ease((y-32.)/27.)*_ease((126.-y)/27.)
              *_ease((z-777.)/29.)*_ease((899.-z)/27.))
    out = np.zeros(len(y),dtype=float)
    idx = np.flatnonzero(window)
    if not len(idx):
        return out
    def stencil(values):
        i = np.floor(values).astype(int)
        u = values-i
        blend = np.column_stack(((1-u)**3, 4-6*u*u+3*u**3,
                                  1+3*u+3*u*u-3*u**3, u**3))/6.
        return i[:,None]+np.arange(-1,3), blend
    iy, by = stencil((y[idx]-29.)/6.)
    iz, bz = stencil((z[idx]-766.)/6.)
    g = np.pad(_BAND, 2)
    patch = g[2+iy[:,:,None], 2+iz[:,None,:]]
    out[idx] = .25*window[idx]*np.einsum('ij,ijk,ik->i',by,patch,bz)
    return out


def weights(p, side):
    """Return E03 shoulder weights. Apply upper_chest as a residual mask."""
    if side not in ('L','R'):
        raise ValueError("side must be 'L' or 'R'")
    p = np.asarray(p,dtype=float)
    x,u,z = p.T * 1000.
    u = u if side=='L' else -u
    arm = analytic(p,side)['upper_arm.'+side]
    arm = np.clip(arm+_correction(u,z),0.,1.)
    band = _ease((u-21.)/54.)*_ease((z-799.)/82.)
    return _split(p,side,arm,band)
