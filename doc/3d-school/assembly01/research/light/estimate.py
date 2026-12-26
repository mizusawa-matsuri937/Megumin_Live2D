"""Relative Lambertian proxy for the two rigs. Final decisions require real Cycles frames.
Assume a normalized finite planar emitter radiating into its front hemisphere.
No transport, occlusion, specular response, stylized falloff or texture is modeled here.
"""
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
d,c=[json.loads((ROOT/'records'/fn).read_text()) for fn in ('D02.json','C26B.json')]

def diffuse(rig,p,n=(1,0,0),samples=80):
    n = np.asarray(n)/np.linalg.norm(n)
    p = np.asarray(p)
    w=rig['world']['Background']['inputs']
    rgb=np.array(w['0Color'][:3])*w['1Strength']
    u=(np.arange(samples,dtype=float)+.5)/samples-.5
    us,vs=np.meshgrid(u,u)
    for name,light in rig['light'].items():
        assert light['type']=='AREA' and light['normalize']
        M=np.array(light['m'])
        sx=light['size']
        if light['shape']=='DISK':
            inside=us**2+vs**2<=.25
            A,B=us[inside]*sx,vs[inside]*sx
        elif light['shape']=='RECTANGLE':
            A,B=us.ravel()*sx,vs.ravel()*light['size_y']
        else:
            raise ValueError(light['shape'])
        delta=M[:3,3]-p + np.outer(A,M[:3,0]) + np.outer(B,M[:3,1])
        d2=(delta**2).sum(axis=1)
        etendue=(delta@M[:3,2]).clip(0)*(delta@n).clip(0)/d2**2
        rgb+=np.array(light['color'])*light['energy']*etendue.mean()/np.pi**2
    return rgb

def estimate(k=.3372,chin_x=.009,chin_z=.95):
    probes={
        'face':([.245,0,.55],[1,0,0]),
        'right cheek':([.21,-.11,.49],[1,-.65,-.25]),
        'left cheek':([.21,.11,.49],[1,.65,-.25]),
        'chin':([.229,0,.38],[1,0,-.8]),
        'crown':([.03,0,.97],[0,0,1]),
        'hair left':([0,.26,.66],[0,1,0]),
        'hair right':([0,-.26,.66],[0,-1,0]),
        'back':([-.3,0,.66],[-1,0,0]),
    }
    result={}
    for label,(p,n) in probes.items():
        pnew=np.array(p)*k+[chin_x,0,chin_z-k*.372956]
        old=diffuse(d,p,n)
        new=diffuse(c,pnew,n)
        result[label]={'D02':old.round(4).tolist(),'C26B':new.round(4).tolist(),'ratio':(new/old).round(4).tolist()}
    return result
if __name__=='__main__':
    print(json.dumps(estimate(),indent=2))
