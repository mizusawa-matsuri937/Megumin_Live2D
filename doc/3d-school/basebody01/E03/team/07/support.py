"""Optional E03 offline FK solves for planted-leg weight shifts.

Pass the current rest-world scipy Rotation dictionary, world root offset,
recipe and sample progress to fix() after the leg controls are set.
No Blender runtime constraint or driver is introduced.
"""
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R
from scipy.optimize import brentq
import balance,spine

_B={b['name']:b for b in json.loads((Path(__file__).resolve().parent.parent/'02/bones.json').read_text())}
_P={k:np.array(b['head']) for k,b in _B.items()}
_ID=R.identity()
def _matrices(q,root):
    # Ancestors in bone order. Skip finger and hair chains in the mass proxy.
    out={}
    for k,b in _B.items():
        if k not in balance.SEGMENTS and k not in ('world','root','clavicle.L','clavicle.R'):
            continue
        a=q.get(k,_ID).as_matrix()
        m=np.eye(4)
        m[:3,:3]=a
        m[:3,3]=_P[k]-a@_P[k]
        if k=='root':
            m[:3,3]+=root
        out[k]=m if not b['parent'] else out[b['parent']]@m
    return out


def _point(key,m):
    return m[:3,:3]@_P[key]+m[:3,3]


def _unit(v):
    return v/np.linalg.norm(v)


def _align(a,b):
    a,b=_unit(a),_unit(b)
    c=np.cross(a,b)
    return R.from_rotvec(c*np.arctan2(np.linalg.norm(c),a@b)/max(1.e-14,np.linalg.norm(c)))


def _pelvis(q,root):
    # Rotating the pelvis displaces both hip origins. Opposite thigh rotations
    # alone cancel orientation but do not pin the ankles. Solve both triangles
    # using the N01 anterior knee as pole, retaining the original lengths.
    p=q['pelvis']
    center=_P['pelvis']
    for s in 'LR':
        H,K,F=[k+'.'+s for k in ('thigh','shin','foot')]
        h,k,f=(_P[a] for a in (H,K,F))
        origin=center+root+p.apply(h-center)
        ray=f-origin
        d=np.linalg.norm(ray)
        axis=ray/d
        l1,l2=np.linalg.norm(k-h),np.linalg.norm(f-k)
        radius=(d*d+l1*l1-l2*l2)/(2*d)
        pole=k-origin
        pole-=(pole@axis)*axis
        target=origin+radius*axis+_unit(pole)*np.sqrt(l1*l1-radius*radius)
        upper=_align(k-h,target-origin)
        lower=_align(f-k,f-target)
        q[H]=p.inv()*upper
        q[K]=upper.inv()*lower
        q[F]=lower.inv()


def _shift(q,root,s,extra):
    """Rotate a support thigh while preserving its foot's global rigid frame."""
    H,K,F=[k+'.'+s for k in ('thigh','shin','foot')]
    h,k,f=(_P[a] for a in (H,K,F))
    u,b,a=(q.get(k,_ID) for k in (H,K,F))
    r=extra*u
    q[H]=r
    q[F]=(r*b).inv()*u*b*a
    link=k-h+b.apply(f-k)
    return root+u.apply(link)-r.apply(link)


def _tip(q,root,xgoal):
    # Find a common thigh inclination while preserving both ankle frames.
    def phase(angle):
        qt=q.copy()
        rot=R.from_rotvec([0.,angle,0.],degrees=True)
        left=_shift(qt,root,'L',rot)
        right=_shift(qt,root,'R',rot)
        assert np.linalg.norm(left-right)<1.e-8
        return qt,left
    def equation(angle):
        return balance.estimate(_matrices(*phase(angle)))[0]-xgoal
    return phase(brentq(equation,-6.,8.,xtol=1e-9))


def fix(q,root,rec,t):
    """Return corrected copies. Does not mutate the caller's pose dictionary."""
    q=q.copy()
    root=np.array(root,dtype=float)
    tag=rec['id']
    if not t:
        return q,root
    if tag=='Bcounter':
        _pelvis(q,root)
    elif tag=='P13':
        # Transfer weight to the right leg while lifting the left.
        target=8.*(1.-(1.-t)**7)
        delta=R.from_rotvec([target,0.,0.],degrees=True)*q['thigh.R'].inv()
        root=_shift(q,root,'R',delta)
    elif tag in ('P09','P15'):
        # The secondary contact moves forward to the metatarsal region.
        pitch=(4.5*(1.-t) if tag=='P09' else 7.5)*(1.-(1.-t)**6)
        for k,v in spine.coordinated_rotations(pitch=pitch).items():
            if k!='pelvis':
                q[k]=q.get(k,_ID)*R.from_rotvec(v,degrees=True)
    elif tag in ('P16','Ffore','Flight'):
        # Move over the forefoot before the first loaded tiptoe sample.
        # The control samples are independent poses, not a walk cycle.
        xgoal=np.interp(t,[0.,.25,.5,.75,1.],[.03426,.0728,.0730,.07366,.07364])
        q,root=_tip(q,root,xgoal)
    return q,root
