"""C26B clasp and ribbon geometry in the fitted A01. Technical section, no image retouching."""
from gap import geometry, here,work,intersect,selftest
from pathlib import Path
from functools import lru_cache
import numpy as np
import json,subprocess,tempfile,struct

@lru_cache(None)
def parts(n):
    return geometry(n)

def cut(n,axis,value):
    m=parts(n)
    v,f=m['v'],m['f']
    mask=(v[:,axis]>value)[f]
    cut=f[mask.any(1)&~mask.all(1)]
    idx0,idx1=cut,np.roll(cut,1,axis=1)
    sides=(v[:,axis]>value)
    i=(sides[idx0]!=sides[idx1])
    edge=np.sort(np.stack([idx0[i],idx1[i]],axis=-1),axis=1)
    e,idx=np.unique(edge,axis=0,return_inverse=True)
    A,B=v[e[:,0]],v[e[:,1]]
    pts=A+(value-A[:,axis])[:,None]*(B-A)/(B[:,axis]-A[:,axis])[:,None]
    rest=set(range(len(e)))
    links=[[] for _ in range(len(e))]
    for i,j in idx.reshape(-1,2):
        links[i].append(j);links[j].append(i)
    assert all(len(k)==2 for k in links),(n,len(links))
    loops=[]
    while rest:
        first=rest.pop();seq=[first]
        curr=links[first][0]
        while curr!=first:
            rest.remove(curr)
            seq.append(curr)
            a,b=links[curr];curr=b if a==seq[-2] else a
        loops.append(pts[seq])
    return loops

def camera(shot,tool,head,oversample=1):
    s=oversample
    width=shot['w']*s
    height=shot['h']*s
    m=np.linalg.inv(np.array(shot['m']))
    def project(v):
        p=v@m[:3,:3].T+m[:3,3]
        p*=np.array([width/shot['scale'],-height/shot['scale'],-1])
        p+=np.array([width/2,height/2,0])
        return p
    pc=project(parts(18)['v'])
    lo=np.floor(pc[:,:2].min(axis=0)).astype(int)-1
    hi=np.ceil(pc[:,:2].max(axis=0)).astype(int)+1
    w,h=hi-lo
    assert (lo>=0).all() and (hi<[width,height]).all()
    def raster(v,f):
        p=project(v)
        p[:,:2]-=lo
        t=p[f]
        x=t[:,:,0]
        y=t[:,:,1]
        mask=(x.max(1)>=0)&(x.min(1)<=w)&(y.max(1)>=0)&(y.min(1)<=h)
        t=np.ascontiguousarray(t[mask],dtype='d')
        data=struct.pack('iii',w,h,len(t))+t.tobytes()
        return np.frombuffer(subprocess.check_output([tool],input=data),'d').reshape(h,w)
    def render_part(n):
        o=parts(n)
        return raster(o['v'],o['f'])
    clip=render_part(18)
    others=np.minimum.reduce([render_part(n) for n in (10,15,16,17)])
    visible=(clip<others)&(clip<1.e18)
    locks=raster(*head)
    hidden=visible&(locks<clip)
    if s==4:
        np.savez_compressed(here/f"{shot['id']}_projection.npz",mask=visible.astype(np.uint8)+hidden)
    return dict(shot=shot['id'],frame=shot['frame'],samples_per_pixel=s*s,
                clip_alone_samples=int((clip<1.e18).sum()),visible_before_hair=int(visible.sum()),
                visible_with_hair=int((visible&~hidden).sum()),blocked_by_hair=int(hidden.sum()),
                ratio=float(hidden.sum()/visible.sum()),sight_depth_min_BU=float((clip-locks)[hidden].min()),
                sight_depth_max_BU=float((clip-locks)[hidden].max()))

def extract():
    records=here.parents[1]/'records'
    assy=json.loads((records/'assembly.json').read_text())
    shots=json.loads((records/'shots.json').read_text())
    for n in (10,11,15,16,17,18):
        assert parts(n)['names'].size>0
    report={'pairs':{},'cameras':{},'planes':{},'objects':{}}
    source=json.loads((records/'C26B.json').read_text())
    # Check the entire clip footprint, enlarged by 0.0003 BU, against every
    # object's X/Z extents. Includes the viewpoint's small numerical tilt.
    m=parts(18)['v']
    valid=[]
    for i,mesh in enumerate(source['mesh'].values(),1):
        lo,hi=np.array(mesh['bb'])
        if i==1:
            # The host below the probe's Z threshold cannot reach the footprint.
            lo,hi=parts(1)['v'].min(0),parts(1)['v'].max(0)
        if all(hi[k]>m[:,k].min()-.0003 and lo[k]<m[:,k].max()+.0003 for k in (0,2)):
            valid.append(i)
    assert valid==[10,15,16,17,18],valid
    report['clip_line_of_sight_body_candidates']=valid
    with np.load(work/'head.npz') as d:
        # z <= 0.85 in A01 excludes everything but the loose tips.
        v=d['v'].astype(float); f=d['f']
        mat=np.array(assy['head_local_to_world'])@np.linalg.inv(d['matrix'].astype(float))
        v=v@mat[:3,:3].T+mat[:3,3]
        f=f[(v[:,2]<.850)[f].any(1)]
        vi,fi=np.unique(f,return_inverse=True)
        head=(v[vi],fi.reshape(-1,3))
        del v,f
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        tool=Path(tmp)/'gap'
        subprocess.check_call(['clang++','-O3','-std=c++17',here/'gap.cpp','-o',tool])
        selftest(tool)
        for a,b in [(17,10),(10,18),(18,15),(18,16),(18,17),(10,11),(15,16)]:
            info=intersect(tool,parts(a),parts(b))
            info['first']=info.pop('neck');info['second']=info.pop('garment')
            assert info['strict_crossings']==0 and info['distance_BU']>0
            report['pairs'][f'{a}-{b}']=info
            print(a,b,round(info['distance_BU'],10),flush=True)
        tool=Path(tmp)/'sight'
        subprocess.check_call(['clang++','-O3','-std=c++17',here/'sight.cpp','-o',tool])
        for shot in shots:
            if shot['id'] not in ('claspR','claspL'):continue
            rr=[camera(shot,tool,head,s) for s in (1,4)]
            report['cameras'][shot['id']]=rr
            print(rr,flush=True)
    for n in (10,11,15,16,17,18):
        d=np.load(work/f'body{n:02d}.npz')
        assert assy['objects'][n-1]==str(d['name'])
        report['objects'][n]=dict(name=str(d['name']),triangles=len(d['f']))
    for name,axis,value in [('side',1,-.00734),('horizontal',2,.83710)]:
        contours={}
        for n in (10,15,16,17,18):
            loops=cut(n,axis,value)
            if loops:
                contours[n]=[p.round(9).tolist() for p in loops]
        report['planes'][name]=dict(axis=axis,value=value,contours=contours)
    (here/'clasp.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n')
    return report

if __name__=='__main__':
    extract()
