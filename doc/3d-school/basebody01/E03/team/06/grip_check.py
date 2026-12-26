"""Hand-rod clearance in world BU. Requires NumPy and source reader only.
check(V,hand_delta,side,glove=None,rod_center=None,rod_axis=None,radius=None)
takes the evaluated unmasked body V (N01 order) and optional original-order G02.
The inverse-BVH test compares the five separated distal portions, excluding webs.
"""
import hashlib, importlib.util, os, sys, tempfile
from pathlib import Path
from functools import lru_cache
import numpy as np
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]
WORK=HERE.parents[1]/'work'
def _read(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    old=sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode=True
        spec.loader.exec_module(m)
    finally:sys.dont_write_bytecode=old
    return m
h=_read('hands06_fields',HERE/'hands.py')

@lru_cache(None)
def kernel():
    checker=_read('hands06_bvh',SOURCE/'E01/src/hair_check.py')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='bvh-') as tmp:
        before=tempfile.tempdir
        environment={k:os.environ.get(k) for k in ('TMPDIR','TEMP','TMP','CLANG_MODULE_CACHE_PATH')}
        try:
            tempfile.tempdir=tmp
            os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/cache')
            return checker._geom().Mesh
        finally:
            tempfile.tempdir=before
            for k,val in environment.items():
                if val is None:os.environ.pop(k,None)
                else:os.environ[k]=val

def _read_mesh(kind,side):
    with np.load(WORK/(kind+side+'.npz')) as d:
        return d['ids'],d['v'],d['f'],d['faces']

def _region(q):
    """Same broad rest bands as the historical left trial, plus an isolated
    volar subset of each long finger and the distal half of the thumb."""
    x,y,z=q.T
    b=np.searchsorted([-.110,-.049,.016,.091],y)
    b[(z>.4)|((b!=4)&(z>.332))]=5
    pad=np.zeros(len(b),bool)
    for i,d in enumerate(h.DIGITS):
        sel=np.flatnonzero(b==i)
        chain=h.local(h.pivots('L')[d],'L')
        x0=np.interp(z[sel],chain[::-1,2],chain[::-1,0])
        pad[sel]=(z[sel]<chain[1 if i!=4 else 2,2])&(x[sel]<x0)
    return b,pad

def cylinder(P,q,f,ids,c,u,r):
    """Project all triangles onto the transverse plane. Distance is zero where
    projected oriented edges enclose the axis; otherwise use the nearest edge."""
    n=np.eye(3)[np.argmin(abs(u))]
    e=np.cross(u,n); e/=np.linalg.norm(e)
    uv=(np.asarray(P,dtype=float)-c)@np.stack((e,np.cross(u,e)),axis=1)
    b,pad=_region(q)
    near=np.full(11,np.inf)
    near_ids=np.full(11,-1)
    ntr=np.zeros(11,int)
    axis_hits=0
    intrusion=0
    for start in range(0,len(f),65536):
        ff=f[start:start+65536]
        a=uv[ff]
        b1=a[:,(1,2,0)]
        signed=a[:,:,0]*b1[:,:,1]-a[:,:,1]*b1[:,:,0]
        hit=(signed>0).all(axis=1)|(signed<0).all(axis=1)
        axis_hits+=int(hit.sum())
        e=b1-a
        t=np.clip(-np.einsum('ijk,ijk->ij',a,e)/np.maximum(np.einsum('ijk,ijk->ij',e,e),1.e-35),0.,1.)
        s=a+t[:,:,None]*e
        gap=np.sqrt(np.einsum('ijk,ijk->ij',s,s).min(axis=1))-r
        gap[hit]=-r
        intrusion+=int((gap<0).sum())
        label=b[ff[:,0]]
        for bands,offset in ((label,0),(np.where(pad[ff].all(axis=1),label,-1),6)):
            for k in np.unique(bands):
                if k<0:continue
                ix=np.flatnonzero(bands==k)
                ix1=ix[gap[ix].argmin()]
                ntr[k+offset]+=len(ix)
                if gap[ix1]<near[k+offset]:
                    near[k+offset]=gap[ix1]
                    near_ids[k+offset]=ids[start+ix1]
    parts=list(h.DIGITS)+['palm']+['volar_'+d for d in h.DIGITS]
    return dict(n=int(len(f)),axis_hits=axis_hits,inside_radius_triangles=intrusion,minimum_BU=float(near.min()),
                regions={k:dict(gap_BU=float(x),original_triangle=int(tid),count=int(n))
                        for k,x,tid,n in zip(parts,near,near_ids,ntr) if n})

def distal(P,q,f,ids):
    """Mutually disjoint skin submeshes; all faces inside each measured free segment."""
    Mesh=kernel()
    x,y,z=q.T
    b=np.searchsorted([-.11,-.047,.018,.09],y)
    lim=np.array([.25,.243,.243,.243,.33])
    b[z>=lim[b]]=5
    mask=b[f[:,0]]
    mask[(b[f[:,1]]!=mask)|(b[f[:,2]]!=mask)]=5
    groups=[]
    for i,d in enumerate(h.DIGITS):
        at=np.flatnonzero(mask==i)
        if not len(at):continue
        tri=f[at]
        v=np.unique(tri)
        groups.append((d,Mesh(P[v],np.searchsorted(v,tri)),ids[at]))
    result={}
    for i,(a,ma,fa) in enumerate(groups):
        for b,mb,fb in groups[i+1:]:
            r=ma.check(mb)
            if 'face_ids' in r:
                i1,i2=r.pop('face_ids')
                r['original_triangles']=[int(fa[i1]),int(fb[i2])]
            result[a+'-'+b]=r
    return dict(faces={a:int(len(ia)) for a,_,ia in groups},
                minimum_BU=min(v['distance_BU'] for v in result.values()),pairs=result)

def check(V,hand_delta,side,glove=None,rod_center=None,rod_axis=None,radius=None,
          measure_distal=True,measure_rod=True):
    """Unmasked evaluated world body, optional G02. If supplied, the rod center
    and axis should be those of the actual common rod; otherwise derive from hand.
    """
    M=np.asarray(hand_delta,dtype=float)
    assert M.shape==(4,4) and side in ('L','R')
    c0,u0,r0,_=h.rod(side)
    ref_c=M[:3,:3]@c0+M[:3,3]
    ref_u=M[:3,:3]@u0;ref_u/=np.linalg.norm(ref_u)
    c=ref_c if rod_center is None else np.array(rod_center,dtype=float)
    u=ref_u if rod_axis is None else np.array(rod_axis,dtype=float)
    u/=np.linalg.norm(u)
    r=float(r0 if radius is None else radius)
    res={'side':side,'units':'BU'}
    if measure_rod:
        res['rod']=dict(center=c.tolist(),axis=u.tolist(),radius=r,
            reference_center_offset_BU=float(np.linalg.norm(np.cross(ref_c-c,u))),
            reference_center_station_BU=float((ref_c-c)@u),
            reference_axis_error_deg=float(np.degrees(np.arccos(np.clip(abs(ref_u@u),0,1)))),
            method='Infinite cylinder. All triangles projected. Volar subset is x<rest centerline, distal to PIP or thumb IP.')
    for kind,arr in [('hand',V),('glove',glove)]:
        if arr is None:continue
        ids,rest,f,fids=_read_mesh(kind,side)
        q=h.local(rest,side)
        v=np.asarray(arr)
        if len(v)==3886575 and kind=='hand':p=v[ids]
        elif len(v)==len(ids):p=v
        else:raise ValueError(f'{kind} {side}: expected N01 unmasked vertex order, got {len(v)} points')
        res[kind]={}
        if measure_rod:res[kind]['rod']=cylinder(p,q,f,fids,c,u,r)
        if measure_distal and kind=='hand':res[kind]['distal']=distal(p,q,f,fids)
        del q,p,f,fids,ids,rest
    return res
