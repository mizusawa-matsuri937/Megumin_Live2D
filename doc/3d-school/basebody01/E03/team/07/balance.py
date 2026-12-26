"""E03 quasi-static balance heuristic for visual review, no anthropometry claim.

Each segment is a point mass placed at a chosen fraction of the corresponding
rest-head to rest-tail line. Inputs are world deformation matrices, *not*
PoseBone.matrix: pass armature_world @ pose @ rest.inverted() @
armature_world.inverted() when the armature is not an identity transform.
All mass shares and anchor locations are experiment assumptions. They exclude
gear, props, hair inertia, support other than supplied points, and acceleration.
"""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np

BONE_FILE = Path(__file__).resolve().parent.parent / '02' / 'bones.json'
MODEL = 'E03-segment-01'
# Unitless percent, fractional distance from bone head to tail.
SEGMENTS = {
    'pelvis':(13.,.17), 'lumbar':(5.5,.50),'spine':(8.,.50),
    'chest':(10.,.45),'upper_chest':(6.,.30),
    'neck_lower':(.75,.50),'neck_upper':(.75,.50),'head':(10.,.52)
}
LIMBS = {
    'upper_arm':(2.4,.45),'forearm':(1.5,.43),'hand':(.30,.60),'palm':(.30,1.),
    'thigh':(12.,.44),'shin':(5.,.44),'foot':(1.,.50),'ball':(.30,.50),'toes':(.20,.45)
}
for _side in ('L','R'):
    SEGMENTS.update({f'{k}.{_side}':v for k,v in LIMBS.items()})
assert abs(sum(p for p,t in SEGMENTS.values())-100.) < 1e-10


@lru_cache(None)
def _anchors():
    bones={b['name']:b for b in json.loads(BONE_FILE.read_text())}
    a=[]
    for k,(p,t) in SEGMENTS.items():
        b = bones[k]
        a.append(np.r_[np.array(b['head'])*(1-t)+np.array(b['tail'])*t,1.])
    return np.array(a)


def _positions(bone_transform):
    m = np.stack([np.asarray(bone_transform[k],dtype=float) for k in SEGMENTS])
    if m.shape[1:] != (4,4) or not np.all(np.isfinite(m)):
        raise ValueError('Expected a finite 4x4 world deformation matrix per segment.')
    return np.einsum('ijk,ik->ij',m[:,:3],_anchors())


def _estimate(positions,head_pct):
    # Scale all non-head point masses together to retain total mass = 1.
    weights = np.array([p*(100.-head_pct)/90. if k!='head' else head_pct
                        for k,(p,t) in SEGMENTS.items()])*.01
    return weights@positions


def estimate(bone_transform, head_pct=10.):
    """Return [X,Y,Z] in BU. Required bone keys are SEGMENTS.keys()."""
    if not 0.<head_pct<100.:
        raise ValueError('Invalid head share')
    return _estimate(_positions(bone_transform),head_pct).tolist()


def _hull(xy):
    pts = np.unique(xy,axis=0)
    if len(pts)<3:
        return pts
    def side(pts):
        stack=[]
        for p in pts:
            while len(stack)>1:
                dx,dy=stack[-1]-stack[-2]
                ex,ey=p-stack[-1]
                if dx*ey-dy*ex>0.:
                    break
                stack.pop()
            stack.append(p)
        return stack[:-1]
    return np.array(side(pts)+side(pts[::-1]))


def _margin(xy,hull):
    if len(hull)<3:
        return None
    a=xy-hull
    e=np.roll(hull,-1,axis=0)-hull
    s=e[:,0]*a[:,1]-e[:,1]*a[:,0]
    t=np.clip(np.sum(a*e,axis=1)/np.sum(e*e,axis=1),0.,1.)
    d=np.linalg.norm(a-e*t[:,None],axis=1).min()
    return float(d if s.min()>=0. else -d)


def assess(bone_transform,support_xyz):
    """Estimate support margins for samples independently selected as contacts.

    supply a filtered Nx3 (or Nx2) collection of ground contacts from current
    posed feet/shoes. Do not supply airborne feet or every point of the foot.
    Return None margin where contact data are missing or collinear.
    """
    points = np.asarray(support_xyz,dtype=float)
    if not points.size:
        points=np.empty((0,2))
    if points.ndim!=2 or points.shape[1] not in (2,3) or not np.all(np.isfinite(points)):
        raise ValueError('Expected finite ground contacts in Nx2 or Nx3 format')
    h = _hull(points[:,:2])
    q = _positions(bone_transform)
    trials = {}
    for pct in (7,10,13):
        c=_estimate(q,pct)
        trials[str(pct)]={'xyz_BU':c.tolist(),'margin_BU':_margin(c[:2],h)}
    return {'model':MODEL, **trials['10'], 'sensitivity_head_pct':trials,
            'contact_points':len(points),'hull_xy_BU':h.tolist()}


def specification():
    return {'model':MODEL, 'segments':{k:{'pct':p,'fraction':t,'rest_BU':list(a[:3])}
            for (k,(p,t)),a in zip(SEGMENTS.items(),_anchors())},
            'scope':'分段点质量静态近似，质量和段内位置均为造型试验设定。衣物、手持物、头发惯性、加速度和未提供的接触力不计。支撑面为调用方提供的接地点水平凸包，正距代表投影在内。无有效接触面时不返回边距。坐姿须另提供座面，跨步仅供姿态诊断。',
            'head_variation':'头部取 7%、10%、13% 时，其他质量按比例缩放，总和固定为 1。'}


if __name__=='__main__':
    m={k:np.eye(4) for k in SEGMENTS}
    p0 = np.array(estimate(m))
    ctrl=np.array([[-.1,-.2],[.1,-.2],[-.1,.2],[.1,.2]])
    assert abs(assess(m,ctrl)['margin_BU']-(.1-p0[0]))<1e-12
    assert assess(m,[])['margin_BU'] is None
    assert assess(m,ctrl[:2])['margin_BU'] is None
    delta=np.array([.19,.35,.03])
    t={k:np.eye(4) for k in SEGMENTS}
    for a in t.values():
        a[:3,3]=delta
    assert np.allclose(estimate(t),p0+delta)
    assert np.isclose(assess(t,ctrl)['margin_BU'],-np.linalg.norm((p0+delta)[:2]-[.1,.2]))
    static=specification()
    static['identity_xyz_BU']=p0.tolist()
    static['unit_tests']=['identity','rigid displacement','inside edge distance','outside corner distance',
                          'empty support','two point support']
    Path(__file__).with_name('mass_model.json').write_text(json.dumps(static,indent=2,ensure_ascii=False)+'\n')
    print(MODEL,len(SEGMENTS),'anchors',p0)
