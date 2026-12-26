"""Measure static C01 sections only. No material, topology, pose or scene operations."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from slices import Cutter, load, unit, D, INPUT
import numpy as np
import json, hashlib

def clean(x): return np.round(x,8).tolist()
def shape(l): return {k:clean(l[k]) for k in ('world','span','area','perimeter')}
def rings_for_plot(loops):
    return [clean(l["q"]) for l in loops if l['area']>2e-7]

def nearest_vertex_edge(a,b):
    # Exact point-to-segment projection on full closed polylines, without decimation.
    end=np.roll(b,-1,axis=0)
    edge=end-b
    uu=np.sum(edge*edge,axis=1)
    best=np.inf
    for i in range(0,len(a),96):
        x=a[i:i+96]
        # Cheap AABB rejection.
        if best < np.inf:
            mins=np.minimum(b,end)
            maxes=np.maximum(b,end)
            take=np.nonzero(((maxes>=x.min(0)-best)&(mins<=x.max(0)+best)).all(axis=1))[0]
            if not len(take): continue
        else: take=np.arange(len(b))
        v=x[:,None,:]-b[take][None,:,:]
        dot=np.sum(v*edge[take][None,:,:],axis=2)
        t=np.clip(dot/uu[take],0,1)
        dist2=np.sum((v-edge[take][None,:,:]*t[:,:,None])**2,axis=2)
        j,k=np.unravel_index(dist2.argmin(),dist2.shape)
        candidate=np.sqrt(dist2[j,k])
        if candidate<best:
            best=candidate
            pair=np.stack((x[j],b[take[k]]+t[j,k]*edge[take[k]]))
    return best,pair

def gap(a,b):
    qa,qb=a['q'],b['q']
    d,p=nearest_vertex_edge(qa,qb)
    e,u=nearest_vertex_edge(qb,qa)
    if d>e: d,p=e,u[::-1]
    return {'clearance':clean(d),'pair_uv':clean(p)}

def contains(poly,point):
    p=poly-point
    q=np.roll(p,-1,axis=0)
    mask=(p[:,1]>0)!=(q[:,1]>0)
    p=p[mask];q=q[mask]
    xx=p[:,0]-(q[:,0]-p[:,0])*p[:,1]/(q[:,1]-p[:,1])
    return bool(np.count_nonzero(xx>0)%2)

def ring3(ls):
    if len(ls)<3: return False
    shell,inner,b=ls[:3]
    return bool(.00045<b['area']<.0011 and contains(shell['q'],b['center']) and contains(inner['q'],b['center']))

def arm(side):
    o=np.asarray([.049,side*.201,.59])
    axis=unit([-.122,-side*.375,.915])
    cut=Cutter(p,f,axis,o)
    def sample(m):
        return [l for l in cut.loops(m*.001) if l['world'][1]*side>.117]
    def scan(axis_cut):
        valid=[]
        for j in range(4*4,4*46+1):
            ls=[l for l in axis_cut.loops(j*.00025) if l['world'][1]*side>.117]
            if ring3(ls): valid.append(j)
        assert valid and list(range(min(valid),max(valid)+1))==valid
        return [min(valid)*.00025,max(valid)*.00025]
    out={'origin':clean(o),'axis_to_elbow':clean(cut.n),'U':clean(cut.u),'V':clean(cut.v),'stations':{},'last_three_ring_scan':scan(cut)}
    atx=[]
    for m in [0,12,16,18,20,22,24,26,28,30,32,34,36,37,38,39,40,44,46,60]:
        ls=sample(m)
        rec={'raw_loops':len(ls),'significant_loops':[shape(l) for l in ls if l['area']>2e-7],'three_nested':ring3(ls)}
        if m==0: rec['wrist_proxy']=shape(min(ls,key=lambda l:np.linalg.norm(l['center'])))
        if rec['three_nested']:
            outer,inner,b=ls[:3]
            rec['wrist_sleeve']=gap(b,inner)
            if m==20:
                rec['rim']=gap(inner,outer)
                out['registration']=shape(b)
                out['outer']=shape(outer)
                out['inner']=shape(inner)
            if m in [18,20,22]:atx.append(b['span'])
        out['stations'][str(m)]=rec
        if m in [20,37,46]:
            plots[('R' if side<0 else 'L')+str(m)]=dict(lines=rings_for_plot(ls),nearest=rec.get('wrist_sleeve',{}).get('pair_uv',[]))
    out['span_range_18to22']=clean(np.stack((np.min(atx,axis=0),np.max(atx,axis=0))))
    # Perturb plane inclination by +/- 3 degrees in the frontal plane.
    out['inclination_sensitivity']={}
    del cut
    for angle in [-3,3]:
        t=np.deg2rad(angle)
        a=np.array([axis[0],axis[1]*np.cos(t)-axis[2]*np.sin(t),axis[1]*np.sin(t)+axis[2]*np.cos(t)])
        alt=Cutter(p,f,a,o)
        ls=[l for l in alt.loops(.02) if l['world'][1]*side>.117]
        assert ring3(ls)
        out['inclination_sensitivity'][str(angle)]={'axis':clean(a),'registration':shape(ls[2]),'clearance':gap(ls[2],ls[1])['clearance']}
        del alt
    return out

def add_horizontal():
    c=Cutter(p,f)
    out={}
    for m in [960,950,940,910,880,850,788,787.5,787,786.5,786,780,760,740,720,700,680,660,640,620,500,410,380,370,360,350,330,300,200,100,90,80,40,10]:
        ls=c.loops(m*.001)
        rec={'surfaces_over_0.0003_BU2':[shape(l) for l in ls if l['area']>.0003]}
        if m in [940,880,788,780,740,640,370,90]:
            plots['z'+str(m)]=dict(lines=rings_for_plot(ls))
        if 620<=m<=786:
            for side,k in [(-1,'right'),(1,'left')]:
                arm=next(l for l in ls if l['world'][1]*side>.11)
                rec[k]={'sleeve':shape(arm),'sleeve_to_trunk_outline':gap(arm,ls[0])}
        if 300<=m<=500:
            coat=next(l for l in ls if l['span'][1]>.15)
            for side,k in [(-1,'right'),(1,'left')]:
                leg=next(l for l in ls if .03<l['world'][1]*side<.09 and l['span'][1]<.1)
                rec[k]={'leg':shape(leg),'leg_to_coat':gap(leg,coat)}
        if m<=200:
            for side,k in [(-1,'right'),(1,'left')]:
                leg=next(l for l in ls if .03<l['world'][1]*side<.09)
                rec[k]={'boot':shape(leg)}
        out[str(m)]=rec
    return out

def neck():
    o=[.0459,.0001,.96]
    c=Cutter(p,f,[.2,0,1],o)
    out={'origin':o,'axis':clean(c.n),'U':clean(c.u),'V':clean(c.v),'sections':{}}
    for m in [-20,-12,-10,-9,-8,-6,-4,-2,0,2,4,8,10,12,15,17]:
        ls=c.loops(m*.001)
        out['sections'][str(m)]=shape(ls[0])
        if m==0:plots['neck']=dict(lines=rings_for_plot(ls))
    return out

def scale():
    anchors=[('shoulder',160,1.170),('brooch',263,1.511),('buckle',490,2.290),('brown_hem',693,2.989),('boot_top',1057,4.261),('lining',1115,4.466),('side_tail',1235,4.875)]
    out={}
    for k,y,r in anchors:
        z=.492+(760-y)*1.075/1520
        out[k]=dict(front_y=y,from_crown_H=r,z=clean(z),H_in_C01_BU=clean(z/(5.631-r)))
    h=[r['H_in_C01_BU'] for r in out.values()]
    return dict(landmarks=out,median_H=clean(np.median(h)),least_squares_H=clean(sum((5.631-l['from_crown_H'])*l['z'] for l in out.values())/sum((5.631-l['from_crown_H'])**2 for l in out.values())),source='C01 front.png, render.py, body01/README.md design A')

if __name__=='__main__':
    with INPUT.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
    assert digest=='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'
    p,f=load()
    assert p.shape==(2553363,3) and f.shape==(4984276,3)
    plots={}
    out={'source_sha256':digest,'coordinates':'Blender BU, +X front, +Y character left, +Z up. Section keys are in 0.001 BU. Other lengths and coordinates use BU. Areas use BU^2. Measured clothing envelopes, not bones.', 'bounds':clean(np.stack((p.min(0),p.max(0)))),'scale_estimate':scale(),'neck':neck(),'joint_stations':add_horizontal(),'right':arm(-1),'left':arm(1)}
    from sweep import evaluate
    out['sleeve_stress_test']={'description':'Rigid inward rotation of the sleeve about an estimated shoulder, torso fixed. Keys are shoulder angle degrees, then Z in 0.001 BU. Not animated or rigged.', 'axis':[1,0,0], 'right_pivot':[.03,-.078,.88], 'left_pivot':[.03,.078,.88], 'sampled':evaluate(p,f,plots)}
    (D/'anchors.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    # A peripheral drawing command can consume projected native section polylines in memory.
    if '--draw' in sys.argv:
        import subprocess, tempfile
        with tempfile.TemporaryDirectory(dir=D) as cache:
            subprocess.run(['swift','-module-cache-path',cache,'plots.swift'],cwd=D,input=json.dumps(plots).encode(),check=True)
