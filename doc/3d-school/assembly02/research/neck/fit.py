"""A02 upper neck, C26B coordinates with a level D02 head."""
from pathlib import Path
import numpy as np
import json
BASE=Path(__file__).resolve().parent
WORK=BASE.parents[1]/'work'
M=np.array(json.loads((WORK.parent/'records'/'transforms.json').read_text())['fit'])
LOW=[.005,-.030,.933]
HIGH=[.115,.030,.996]
def smooth(a,b,x):
    t=np.clip((x-a)/(b-a),0,1)
    return t*t*(3.-2*t)

def part(name,lo,hi):
    d=np.load(WORK/(name+'.npz'))
    v,f=d['v'].astype(float),d['f']
    if name=='head':
        patch=BASE.parent/'locks'/'patch.npz'
        if patch.exists():
            locks=np.load(patch)
            ids=d['ids']
            idx=np.searchsorted(ids,locks['ids'])
            assert np.array_equal(ids[idx],locks['ids'])
            v[idx]=locks['v']
        v=v@M[:3,:3].T+M[:3,3]
    k=np.ones(len(f),bool)
    for i in range(3):
        k&=((v[:,i]>=lo[i])[f].any(1)&(v[:,i]<=hi[i])[f].any(1))
    fi=f[k]
    vertices=np.unique(fi)
    return v[vertices],np.searchsorted(vertices,fi),d['ids'][vertices],np.flatnonzero(k),d['mat'][k]

def normals(v,f):
    a,b,c=v[f].transpose((1,0,2))
    return np.cross(b-a,c-a)

def column(v):
    # Construct an elliptical guide section at every level. Units here are 1e-3 BU.
    x,y,z=(1000.*v).T
    back=20.4+.096*(z-944.)+.18*smooth(944.,953.,z)
    front=66.18+.04*(z-944.)+.003*(z-950.)**2+.96*smooth(953.,961.,z)
    radius_y=19.46-.13*smooth(944.,951.,z)+.26*smooth(952.,962.,z)
    a=(x-(42.4+.195*(z-940)))/23.
    b=(y-.04)/20.
    r=np.maximum(1e-8,np.hypot(a,b))
    target_x=(front+back)*.5+(front-back)*.5*(a/r)
    target_y=.04+radius_y*(b/r)
    base=.96*smooth(938.0,948.,z)*(1.-smooth(958.,967.5,z))
    px=x+base*(target_x-x)
    py=y+base*(target_y-y)
    return px,py,z

def form(v):
    # First pilot. Preserve here for the shorter cap that left the air gap by the ear.
    px,py,z=column(v)
    taper=smooth(960.,979.,z)**1.5
    px+=taper*(72.-px)*.46
    py*=1-.084*taper
    return np.stack([px,py,z],axis=1)*.001

def build():
    v,f,vid,_,mat=part('body01',LOW,HIGH)
    mat4=np.load(WORK/'body01.npz')['matrix']
    world_target=form(v)
    co=((world_target-mat4[:3,3])@np.linalg.inv(mat4[:3,:3]).T).astype('f')
    world=(co@mat4[:3,:3].T+mat4[:3,3]).astype('f')
    sel=(v[:,2]>.938)&np.any(world!=v,axis=1)
    assert np.all(mat[sel[f].any(axis=1)]==22)
    return dict(ids=vid[sel],v=world[sel],co=co[sel])

def saved_candidate(path, data):
    if path.exists():
        old=np.load(path)
        assert set(old.files)==set(data)
        for name,v in data.items():
            assert np.array_equal(v,old[name]), f"{path.name} differs at {name}"
        print(path.name, 'all arrays identical')
    else:
        np.savez_compressed(path,**data)
        print('written',path)

if __name__=='__main__':
    from curve import build2
    from margin import build3
    import os
    for n, generate in [(1,build),(2,build2),(3,build3)]:
        saved_candidate(BASE/('patch%d.npz'%n),generate())
    if not (BASE/'patch.npz').exists():
        os.link(BASE/'patch3.npz',BASE/'patch.npz')
    assert (BASE/'patch.npz').read_bytes()==(BASE/'patch3.npz').read_bytes()
