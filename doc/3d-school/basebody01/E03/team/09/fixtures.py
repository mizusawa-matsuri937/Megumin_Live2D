"""Read only N01 local meshes exported by E03/src/extract.py."""
from pathlib import Path
from hashlib import sha256
import itertools, json, os, runpy, sys, tempfile
from types import SimpleNamespace as Part
import numpy as np
from feet import _field, planar, support_offset
HERE=Path(__file__).resolve().parent
P=HERE.parents[1]
B=P.parent
W=P/'work'
N=B/'E02-neck'
NAMES=json.loads((P/'records/input.json').read_text())['gear']
QA=json.loads((N/'qa/footwear.json').read_text())
LABELS=['Sock','Cap','Heel','Last','Strap','Tongue','Trim1','Trim2']
def dump(name,obj):
    (HERE/name).write_text(json.dumps(obj,indent=1,allow_nan=False,ensure_ascii=False,default=lambda x:x.tolist())+'\n')
def sig(a):
    return sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()
def bvh():
    # Same local triangle kernel as N01. The compiler's temporary files stay here.
    with tempfile.TemporaryDirectory(dir=HERE,prefix='bvh_') as tmp:
        keys=['TMP','TEMP','TMPDIR','CLANG_MODULE_CACHE_PATH']
        oldenv={k:os.environ.get(k) for k in keys}
        oldtmp,oldpyc=tempfile.tempdir,sys.dont_write_bytecode
        try:
            tempfile.tempdir=tmp;sys.dont_write_bytecode=True
            for k in keys:os.environ[k]=tmp
            return runpy.run_path(str(B/'E01/src/hair_check.py'))['_geom']().Mesh
        finally:
            tempfile.tempdir=oldtmp;sys.dont_write_bytecode=oldpyc
            for k,v in oldenv.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v
def read(name):
    with np.load(W/(name+'.npz')) as d:
        return Part(**{k:d[k] for k in ['v','f','ids','faces','polys','mat']},file=name)
def cut(side):
    d=read('feet')
    m=d.v[:,1]>0 if side=='L' else d.v[:,1]<0
    t=m[d.f].all(1)
    assert np.array_equal(t,m[d.f].any(1))
    f=np.cumsum(m,dtype='i')[d.f[t]]-1
    return Part(v=d.v[m],f=f,ids=d.ids[m],faces=d.faces[t],polys=d.polys[t],mat=d.mat[t],file='feet')
def items(side):
    parts={'Skin':cut(side)}
    for i,k in enumerate(LABELS):
        name='shoe'+side+str(i)
        c=read(name)
        d=read(name+'_eval')
        rec=QA['evaluated'][NAMES[name]]
        assert sig(c.v)==rec['control_position_sha256']
        d.checks=dict(control_hash=sig(c.v),eval_hash=sig(d.v),triangles_hash=sig(d.f),
                      eval_order_same=(sig(d.v)==rec['positions_sha256'] and sig(d.f)==rec['triangles_sha256']))
        d.control=c
        parts[k]=d
    return parts
def transfer(d,w):
    """Vertex, edge midpoint and face-center bilinear group interpolation, Subsurf level 1.
    Use the measured evaluated order, including any threaded edge reordering.
    """
    n=len(d.control.v)
    f=d.f
    assert np.array_equal(f[::2,:][:,[0,2]],f[1::2,:][:,:2])
    q=np.column_stack([f[::2],f[1::2,2]])
    adj=np.vstack([q[:,[0,1]],q[:,[1,2]],q[:,[2,3]],q[:,[3,0]]])
    neighbors=adj[(adj[:,0]<n)|(adj[:,1]<n)]
    src,dst=np.sort(neighbors,axis=1).T
    m=len(d.v)
    count=np.bincount(dst,minlength=m)
    edge=count==4
    assert (src<n).all() and edge[dst].all()
    a,b=adj[(adj[:,0]>=n)&(adj[:,1]>=n)].T
    src2=np.where(edge[a],a,b);dst2=np.where(edge[a],b,a)
    assert edge[src2].all() and not edge[dst2].any()
    count=np.bincount(dst2,minlength=m)
    assert np.all(count[dst2]==8) and ((count>0)|edge).sum()==m-n
    out=np.zeros((m,w.shape[1]))
    out[:n]=w
    np.add.at(out,dst,out[src]*.25)
    np.add.at(out,dst2,out[src2]*.125)
    assert np.max(abs(out.sum(1)-1))<1e-12
    return out
def bind(parts, version='B', interpolation='bilinear'):
    for k,d in parts.items():
        if k=='Skin' or interpolation=='field':
            d.w=_field(d.v.astype(float),version)
        else:
            d.w=transfer(d,_field(d.control.v.astype(float),version))
        assert abs(d.w.sum(1)-1).max()<1e-10 and d.w.min()>=0
def pose(parts,angles,method='DQ'):
    for d in parts.values():
        d.q=planar(d.v,d.w,angles,method)
def support(d, mode):
    delta,i,lo=support_offset(d.v,d.q,mode)
    x=d.v[:,0]
    z=d.q[:,2]-d.q[lo,2]
    out=dict(offset_BU=delta,lowest_vertex=int(d.ids[lo]),contact_X_BU=float(d.v[lo,0]),
             near_1e5=int((z<=1e-5).sum()),min_Z_BU=float(d.q[lo,2]),anchor_drift_BU=np.linalg.norm((d.q[i]+delta-d.v[i])[:2]))
    for k,mask in [('heel',x<.026),('arch',(x>=.026)&(x<.055)),
                   ('ball',(x>=.055)&(x<.081)),('toes',x>=.081)]:
        out[k+'_clearance_BU']=z[mask].min()
    return out
