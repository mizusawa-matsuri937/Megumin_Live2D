"""E03 · 肩带局部权重。输入 N×3 BU 世界坐标。纯 numpy，无 bpy 或磁盘依赖。"""
import numpy as np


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


def weights(p, side):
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
