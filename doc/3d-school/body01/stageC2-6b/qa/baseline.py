"""Read-only C26 data. All audit output, including transient compiler data, stays in qa/."""
from pathlib import Path
import os,sys,hashlib,json,tempfile
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
STAGE=D.parent;B=STAGE.parent;C26=B/'stageC2-6'
TMP=Path(os.environ['C26B_TMP']).resolve()
sys.path.insert(0,str(B/'stageC2-5/qa/mesh'))
import geometry_check as cg
from geometry_check import Object,Engine,sha,adaptive,exact,shell_check,cuts_near
cg.STAGE=STAGE;cg.D=exact.D=D
def read(path):return json.loads(Path(path).read_text())
def write(path,data):
    out=(D/path).resolve();assert out.parent==D
    out.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def digest(a):return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast('B')).hexdigest()
def ar(n):return np.load(TMP/(n+'.npy'),mmap_mode='r',allow_pickle=False)
spec=read(C26/'qa/objects.json')['objects']
verified=read(C26/'records/reopened.json')
hostref=read(C26/'records/C25C_source.json')['meshes'][spec[0]['data']]
assert verified['geometry_audit_input_match'] and verified['unchanged']
BASEHASH=verified['sha256']
def get_host():
    co,f,t=ar('co'),ar('faces'),ar('offset')
    assert digest(co)==spec[0]['local_pos_sha256']==hostref['positions']
    assert digest(f)==spec[0]['faces_sha256']==hostref['triangles']
    assert np.array_equal(t,np.array(spec[0]['matrix'])[:3,3])
    assert digest(co+t)==spec[0]['world_sha256']
    return co,f,t
def check_source():
    co,f,t=get_host()
    assert digest(ar('zone'))==hostref['extra']['Uniform region'][2]
    assert digest(ar('mat'))==hostref['material_index']
    assert digest(ar('mix'))==hostref['extra']['Dye blend'][2]
    assert sha(C26/'model/Megumin_School_C26.blend')==BASEHASH
    return dict(sha256=BASEHASH,positions=digest(co),triangles=digest(f),translation=t.tolist(),
        world=digest(co+t),uv=hostref['uv'],faces=len(f),vertices=len(co),zone=digest(ar('zone')),
        materials=digest(ar('mat')),mix=digest(ar('mix')))
def existing(k):
    if k==0:
        co,f,t=get_host()
        return Object('host',co+t,f)
    names={5:'mantle',6:'collar',8:'blade',9:'binding',14:'tailL',15:'tailR',
           18:'knot',19:'gold',20:'seat',21:'stand'}
    path=(B/'stageC2-5/braid/cord.npz') if k in (11,12) else B/'stageC2-5/records'/(names[k]+'.npz')
    with np.load(path,allow_pickle=False) as a:
        p,f=a['verts'],a['faces']
        if k in (11,12):
            take=a['part']==(12-k)
            unique,f0=np.unique(f[take].ravel(),return_inverse=True)
            p=p[unique];f=f0.reshape(-1,3).astype('i4')
    assert digest(p)==spec[k]['world_sha256'] and digest(f)==spec[k]['faces_sha256']
    return Object(spec[k]['name'],p,f)
def xyz_bounds(p):
    return p.min(0).astype(float),p.max(0).astype(float)
def aabb_gap(bounds,k):
    return float(np.linalg.norm(np.maximum(0,np.maximum(bounds[0]-spec[k]['maximum'],spec[k]['minimum']-bounds[1]))))
def zero_faces(v,f):
    ids=[]
    for i in range(0,len(f),80000):
        a,b,c=v[f[i:i+80000].T].astype(float)
        ids.extend((i+np.flatnonzero((np.cross(b-a,c-a)==0).all(1))).tolist())
    return ids
if __name__=='__main__':
    data=check_source()
    for k in (5,6,8,9,11,12,14,15,18,19,20,21):
        v=existing(k)
        print(k,len(v.f),v.name)
    write('baseline.json',data)

