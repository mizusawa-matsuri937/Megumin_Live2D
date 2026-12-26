"""E03 K hips and knees, world-space rest points in BU. NumPy only.

Use bilateral() over both legs, lower pelvis and the shorts. Never include the arms
or hands at the same height. For smaller callers, weights() is a strict single
leg variant without opposite-thigh support. The two methods coincide below the
central saddle. Clip/blend against spine and feet externally.
"""
import numpy as np

HIP = {'L': (.031,.049,.619), 'R': (.031,-.049,.619)}
KNEE = {'L': (.038,.053,.369), 'R': (.038,-.053,.369)}
ANKLE = {'L': (.0185,.0668,.054), 'R': (.0185,-.0675,.054)}

def _blend(u, ramp=.21):
    """Monotone C1 ease with trapezoidal speed, slope capped at 1/(1-ramp)."""
    u=np.clip(u,0.,1.)
    v=np.minimum(u,1-u)
    core=np.where(v<ramp, v*v/(2*ramp),v-.5*ramp)/(1-ramp)
    return np.where(u<=.5,core,1-core)

def _switch(s,halfwidth,ramp=.21):
    return _blend(.5+.5*s/halfwidth,ramp)

def _hip(p):
    x,y,z=p.T
    # Widen the compressive (front) quadrant, retain a distinct back contour.
    span=.081+.024*_blend((x+.017)/.099)
    return _switch(.617-z,span,.15)

def _shin(p,side):
    # Team 10 C3. A narrower flexion core within the load-sharing outer band
    # closes the circular popliteal silhouette observed in C2 at 120 degrees.
    h,k,a=(np.asarray(points[side]) for points in (HIP,KNEE,ANKLE))
    unit=lambda v:v/np.linalg.norm(v)
    t=(p-k)@unit(unit(k-h)+unit(a-k))
    def smooth(halfwidth):
        u=np.clip(.5+.5*t/halfwidth,0.,1.)
        return u*u*(3.-2.*u)
    return .60*smooth(.094)+.40*smooth(.04324)

def _side(p):
    # Split the lower legs completely, then share the central saddle. The
    # proximal medial thigh gives part of its rotation to the pelvis before
    # the two thigh fields meet. This reduces shear during single-leg raises.
    x,y,z=p.T
    radius=np.hypot(x-.031,z-.619)
    u=.43*z+.57*(.619-radius)
    saddle=_blend((u-.550)/.021,.19)
    support=.58*_blend((u-.510)/.040,.19)
    near=_switch(y,.0012,.19)
    far=_switch(y,.039,.19)
    left=(1-saddle)*near*(1-support*(1-far))+saddle*far
    right=(1-saddle)*(1-near)*(1-support*far)+saddle*(1-far)
    return left,right

def weights(p,side):
    """Single-leg test only. Fails at the pelvic seam. Use bilateral() there."""
    if side not in KNEE: raise ValueError(side)
    p=np.asarray(p,dtype=float)
    x,y,z=p.T
    s=1. if side=='L' else -1.
    width=.001+.032*_blend((z-.532)/.082)
    h=_hip(p)*_blend(s*y/width)
    b=h*_shin(p,side)
    return {'pelvis':1-h,'thigh.'+side:h-b,'shin.'+side:b}

def bilateral(p):
    """Joint partition of unity, preserving a continuous midline in sitting."""
    p=np.asarray(p,dtype=float)
    h=_hip(p)
    left,right=_side(p)
    out={'pelvis':np.maximum(1-h*(left+right),0.)}
    for side,r in [('L',left),('R',right)]:
        a=h*r
        b=a*_shin(p,side)
        out['thigh.'+side]=a-b
        out['shin.'+side]=b
    return out
