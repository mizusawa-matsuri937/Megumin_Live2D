"""Shape a C26B upper neck copy against the D02 jaw and occipital hair.""" 
from pathlib import Path
import numpy as np
import json

BASE=Path(__file__).resolve().parent
WORK=BASE.parents[1]/'work'
M=np.array(json.loads((WORK.parent/'records'/'transforms.json').read_text())['fit'])
LOW=[.005,-.030,.933]
HIGH=[.115,.030,.992]

def smooth(a,b,x):
    x=np.clip((x-a)/(b-a),0,1)
    return x*x*(3.-2*x)

def spline(data,x):
    u,v=np.array(data,float).T
    h=np.diff(u)
    slope=np.diff(v)/h
    tangent=np.r_[0.,(slope[:-1]*h[1:]+slope[1:]*h[:-1])/(h[1:]+h[:-1]),slope[-1]]
    i=np.clip(np.searchsorted(u,x)-1,0,len(h)-1)
    t=np.clip((x-u[i])/h[i],0,1)
    return v[i]+t*t*(3.-2*t)*(v[i+1]-v[i])+h[i]*t*(1.-t)*((1-t)*tangent[i]-t*tangent[i+1])

def form(v):
    # Piecewise C1 curves, coordinates in 10^-3 BU.
    x,y,z=(1000.*v).T
    a=(x-21.)/47.
    nape=spline([(938,0),(940,2.9),(943,10.4),(945,14.7),(948,19.5),(951,24.2),(954,25.0),(958,24.9),(962,25.25),(966,27.5),(971,34),(976,42.5),(981,50.5)],z)
    throat=spline([(938,0),(943,.55),(948,2.55),(952,5.6),(956,10.2),(960,16.6),(963,21.5),(967,24.0),(981,25.0)],z)
    xnew=x + nape*(1-a)+throat*a
    ynew=y*(1-.025*smooth(939,950,z)-.08*smooth(955,979,z))
    return np.column_stack((xnew,ynew,z))*.001

def part(name,lo,hi):
    d=np.load(WORK/(name+'.npz'))
    v,f=d['v'].astype(float),d['f']
    if name=='head':v=v@M[:3,:3].T+M[:3,3]
    k=np.ones(len(f),bool)
    for i in range(3):
        k&=((v[:,i]>=lo[i])[f].any(1)&(v[:,i]<=hi[i])[f].any(1))
    fi=f[k]
    vertices=np.unique(fi)
    return v[vertices],np.searchsorted(vertices,fi),d['ids'][vertices],np.flatnonzero(k),d['mat'][k]

def normals(v,f):
    a,b,c=v[f].transpose((1,0,2))
    return np.cross(b-a,c-a)

def contour(v):
    b=form(v)
    x,y,z=(v*1000).T
    a=(
        smooth(942.5,946.9,z)*(1-smooth(951.7,956.6,z))*
        smooth(22,31,x)*(1-smooth(42,52,x))*
        smooth(13.7,17,np.abs(y))
    )
    delta=x-(36.5+.55*(z-944))
    target=19.45+.009*(z-947)+np.sign(y)*.054-delta*delta*(.020-.003*np.tanh(delta/6))
    b[:,1]+=a*(np.sign(y)*target*.001-b[:,1])
    return b

def build(fair=True):
    """No topology operation. The C26B material-22 skin is continuous across the blend."""
    v,f,vid,_,mat=part('body01',LOW,HIGH)
    mat4=np.load(WORK/'body01.npz')['matrix']
    # Emulate the float32 location write to the Blender object.
    world_target=contour(v) if fair else form(v)
    co=((world_target-mat4[:3,3])@np.linalg.inv(mat4[:3,:3]).T).astype('f')
    world=(co@mat4[:3,:3].T+mat4[:3,3]).astype('f')
    sel=(v[:,2]>.938)&np.any(world!=v,axis=1)
    assert np.all(mat[sel[f].any(axis=1)]==22)
    return dict(ids=vid[sel],v=world[sel],co=co[sel])

def main():
    import os
    for name,fair in [('patch1.npz',False),('patch2.npz',True)]:
        patch=build(fair)
        path=BASE/name
        if path.exists():
            d=np.load(path)
            for key,value in patch.items():
                assert np.array_equal(value,d[key]),key
            print(name,'verified against the reconstructed arrays')
        else:
            np.savez_compressed(path,**patch)
    if not (BASE/'patch.npz').exists():
        os.link(BASE/'patch2.npz',BASE/'patch.npz')
    assert (BASE/'patch.npz').read_bytes()==(BASE/'patch2.npz').read_bytes()

if __name__=='__main__':
    main()
