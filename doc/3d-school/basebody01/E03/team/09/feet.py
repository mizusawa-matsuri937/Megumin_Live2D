"""E03 foot deformation, N01 coordinates in BU. No Blender dependency.
All layers share a smooth spatial field. Positive rotations raise toes (-Y axis).
The three hinges are not the measured heel and forefoot support markers.
"""
import numpy as np

BONES = ("shin", "foot", "ball", "toes")
HINGES_XZ = np.array([[.0185,.054], [.06290,.03096], [.074,.0252]])
FLOOR = {"bare":.018, "shod":0.}


def _cubic(t):
    u = np.clip(t,0.,1.)
    return (3. - 2.*u)*u*u


def _field(p, version="B"):
    x,z = p[:,0], p[:,2]
    if version=="A":
        # Narrow independent cross-sections. Retained as a failure control.
        a = _cubic((z-.046)/.016)
        b = _cubic((x-.0589)/.008)
        c = _cubic((x-.070)/.008)
    elif version=="B":
        # On the shin the transition is level. The anterior boundary follows
        # the instep instead of cutting horizontally into the upper and strap.
        dx = x-.023
        centre = .054 + .43*(dx + np.sqrt(dx*dx+.006**2))
        a = _cubic((z-centre+.028)/.056)
        # The two transitions overlap and preserve the same transverse axis
        # across all five toes and the sole. Distal points move as a group.
        b = _cubic((x-.0629+.019)/.038)
        c = _cubic((x-.0740+.019)/.038)
    else:
        raise ValueError(version)
    return np.column_stack((a,(1.-a)*(1.-b),(1.-a)*(b-c),(1.-a)*c))


def weights(p,side):
    """Input N × 3 world coordinates of a single foot/gear; output four groups."""
    if side not in ("L","R"):
        raise ValueError(side)
    w = _field(np.asarray(p, dtype=float))
    return {f"{key}.{side}":w[:,i] for i,key in enumerate(BONES)}


def planar(p, w, angles, method="DQ"):
    """Independent sagittal evaluator. Supply relative angles [foot, ball, toes].
    All rotations use -Y in world rest; the upstream shin transform is external.
    For parallel axes, a point x+i*z and a rotor r=exp(i*theta/2) represent
    the planar subset of a rigid dual quaternion. Blend both halves before
    transforming, including the per-hinge translations.
    """
    ang = np.deg2rad(np.r_[0.,np.cumsum(np.asarray(angles,dtype=float))])
    r = np.exp(.5j*ang)
    h = HINGES_XZ[:,0]+1j*HINGES_XZ[:,1]
    t = np.r_[0j,np.cumsum(h*(r[:-1]**2-r[1:]**2))]
    p = np.asarray(p,dtype=float)
    point = p[:,0]+1j*p[:,2]
    mix = lambda v: np.einsum('ni,i->n',w,v)
    if method=="DQ":
        u = mix(r)
        out = (point*u + mix(t*r.conjugate()))/u.conjugate()
    elif method=="LBS":
        out = point*mix(r*r)+mix(t)
    else:
        raise ValueError(method)
    return np.column_stack((out.real,p[:,1],out.imag))


def support_offset(rest, posed, mode="bare", anchor="lowest"):
    """World translation for one foot, relative to the unchanged N01 floor.
    A pitch pose can roll. Pin one actual contact sample horizontally, and use
    the minimum over the full skin or sole to enforce no ground penetration.
    For simultaneous support solve joint angles and offsets jointly upstream.
    """
    p,q = np.asarray(rest),np.asarray(posed)
    floor = FLOOR[mode]
    lo = np.argmin(q[:,2])
    if anchor=="lowest":
        i = lo
    else:
        keep = {"heel":p[:,0]<.026, "forefoot":(p[:,0]>=.055)&(p[:,0]<.081),
                "tips":p[:,0]>=.081}[anchor]
        ids = np.flatnonzero(keep)
        i = ids[q[ids,2].argmin()]
    d = np.array(p[i]-q[i],dtype=float)
    d[2] = floor-q[lo,2]
    return d,int(i),int(lo)
