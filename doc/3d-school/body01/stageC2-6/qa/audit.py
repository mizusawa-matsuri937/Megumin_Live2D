"""C2-6 independent static surface audit. All temporary work is within C26_QA_TMP."""
import hashlib,json,sys,os
from itertools import combinations
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
B=D.parents[1]
S=Path(os.environ['C26_QA_TMP']).resolve()
assert S.parent==Path('/private/tmp') and S.name.startswith('c26qa.')
sys.path.insert(0,str(B/'stageC2-5/qa/mesh'))
import geometry_check as geom
from geometry_check import Object,Engine,adaptive,exact,shell_check,sha
geom.D=exact.D=S

def read(p):return Path(p).read_text()
def get(p):return json.loads(read(p))
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def digest(a):return hashlib.sha256(memoryview(a).cast('B')).hexdigest()
def arr(p):return np.load(S/p,mmap_mode='r',allow_pickle=False)
def load(x):
    p=arr(x['pos_file']);f=arr(x['face_file'])
    return Object(x['name'],p,f)
meta=get(S/'mesh.json')
spec=meta['objects']
base=get(B/'stageC2-5b/qa/reopened_fe14115348b6.json')
assert base['world_xyz_f32_sha256']==spec[0]['world_sha256']
assert base['local_xyz_sha256']==spec[0]['local_pos_sha256']
assert base['triangles_sha256']==spec[0]['faces_sha256']
assert len(spec)==22
for i,item in enumerate(spec):assert i==item['id']

def bounds(rows,lo,hi):
    return np.linalg.norm(np.maximum(0,np.maximum(rows.min(axis=1).astype(float)-hi,lo-rows.max(axis=1))),axis=1)
def flats(obj):
    out=[]
    for i in range(0,len(obj.f),80000):
        a,b,c=obj.p[obj.f[i:i+80000].T].astype(float)
        out.extend((i+np.flatnonzero((np.cross(b-a,c-a)==0).all(1))).tolist())
    return out
def check_arrays():
    checked={}
    for x in spec:
        raw=load(x)
        assert digest(raw.p)==x['world_sha256'] and digest(raw.f)==x['faces_sha256']
        zero=flats(raw)
        if x['id']==0:
            assert zero==base['source_comparison']['world_float32']['zero_area_faces']
            flat_rows=raw.p[raw.f[zero]]
            solo=[dict(face=k,bounds=[v.min(0).tolist(),v.max(0).tolist()])for k,v in zip(zero,flat_rows)]
            lower=[dict(other=y['id'],lower_bound_BU=float(bounds(flat_rows,np.array(y['minimum']),np.array(y['maximum'])).min())) for y in spec[1:]]
            assert all(v['lower_bound_BU']>0 for v in lower)
        elif zero:
            print('Unexpected zero area',x['name'],len(zero),flush=True)
        checked[str(x['id'])]=zero
    return dict(zero_area=checked,host_zero_bounds=solo,host_zero_vs_other_AABBs=lower)

def recheck_host():
    data=check_arrays()
    obj=load(spec[0])
    print('All input arrays and degenerate IDs checked',flush=True)
    with Engine() as engine:
        s=adaptive.checked_shell(engine,exact,obj,shell_check)
    data['host']=s
    old=base['source_comparison']['world_float32']
    prior=sorted(sorted(pair)for pair in old['witness_face_ids'])
    now=sorted(sorted(item['face_ids'])for item in s['self']['examples']['strict_crossing']['largest_bbox_pairs'])
    assert prior==now and len(now)==s['self']['abnormal_pairs']==4
    assert s['self']['bbox_pairs']==33940034 and s['zero_area']==74
    print('Host',s['topology'],'self',now,flush=True)
    data['source']=meta['sha256']
    data['C25B_geometry_match']=dict(file=base['sha256'],same_local=True,same_world=True,same_faces=True,
        same_zero_ids=True,same_four_pairs=True)
    save(D/'host.json',data)

if __name__=='__main__':recheck_host()
