"""High abduction supplementary deltoid profile key; evaluated before the armature."""
import numpy as np
import shoulder
from shoulder import _ease as e
from crown import delta as crown_delta

def _reference(points,side):
    s=1 if side=='L' else -1
    clamp=np.array([.049,.018*s,.892])
    scap=np.array([.009,.051*s,.864])
    centre=np.array([.032,.082*s,.877])
    theta=s*np.deg2rad(143.-np.degrees(np.arctan2(.065,.146)))
    c=theta*.205
    def rot(p,t):
        return complex(p[1],p[2])*np.exp(1j*t)
    tc=rot(clamp,0)-rot(clamp,c)
    ts=rot(scap,c)+tc-rot(scap,c*1.24)
    ta=rot(centre,c)+tc-rot(centre,theta)
    # Blended dual quaternion in a coaxial YZ plane.
    w=np.stack(list(shoulder.weights(points,side).values()),1)
    half=np.exp(.5j*np.array([0,c,c*1.24,theta]))
    a=w@half
    rot2=a/np.conj(a)
    off=(w@(np.array([0j,tc,ts,ta])*np.conj(half)))/np.conj(a)
    posed=rot2*(points[:,1]+1j*points[:,2])+off
    return s*posed.real,posed.imag,rot2


def delta(points,side,amplitude=.51):
    s=1 if side=='L' else -1
    x,y,z=points.T
    ids=np.flatnonzero((s*y>.026)&(s*y<.17)&(z>.774)&(z<.924))
    p=points[ids].astype(float)
    u,h,r=_reference(p,side)
    # Reduce radial extension around the shoulder while retaining collar and sleeve openings.
    extent=np.maximum(0.,u-.043)
    frac=e((h-.784)/.034)*e((.956-h)/.064)
    shift=-amplitude*extent*frac*e((u-.043)/.052)
    shift*=e((p[:,2]-.774)/.021)*e((.924-p[:,2])/.026)
    offset=(s*shift)/r
    return ids,np.column_stack((offset.real*0,offset.real,offset.imag))

def gain(v,side):
    s=1 if side=='L' else -1
    return e((v[2]-.02)/.755)*e((s*v[1]-.18)/.34)*e((.62-abs(v[0]))/.34)
