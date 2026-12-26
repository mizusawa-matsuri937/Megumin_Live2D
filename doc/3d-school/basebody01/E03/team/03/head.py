"""Evaluate N01 upper body, hair and detachable head together in the moving skull frame."""
from locks import *
import importlib.util
def module(file):
    spec=importlib.util.spec_from_file_location('local_'+file.stem,file)
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    return lib
hc=module(B/'E01/src/hair_check.py')
@lru_cache(None)
def static():
    with np.load(HERE.parents[1]/'work/head.npz') as d:
        xyz=d['v'].astype(float)
        faces=d['faces']
        f=d['f']
    skip=np.load(G.parent/'mask.npz')['fi']
    x=np.searchsorted(faces,skip)
    assert np.array_equal(faces[x],skip)
    keep=np.ones(len(f),bool)
    keep[x]=False
    f=f[keep]
    return mesh_class()(xyz,f),xyz,f,faces[keep]

def head_check(m, V,F, SV,SF):
    M=mesh_class()
    inv=np.linalg.inv(m)
    v=transform(inv,V)
    s=transform(inv,SV)
    skull,xyz,f,fi=static()
    shirt=M(s,SF)
    body=M(v,F)
    d,pairs=skull.check(body,contact_cap=20000)
    assert d['contacts']==len(pairs)
    i,j=pairs[:,:2].astype(int).T
    seam=hc._seam(xyz[f[i]],v[F[j]]) if len(i) else dict(single_loop=False,pairs=0)
    c=skull.check(shirt)
    return dict(seam=seam,shirt=c,contacts_body=d['contacts'])

def lock_check(side,m,h,skull):
    v,f,mat=bent(side,m,h)
    tree=mesh_class()(transform(np.linalg.inv(m),v),f)
    return tree.check(skull,ignore_shared=True,overlap_only=True)

def probe():
    tic=perf_counter()
    rows=[]
    skull,*_=static()
    for angles in [(0,0,0),(0,0,15),(0,0,30),(0,0,45),(0,10,0),(0,20,0),(0,30,0),(0,-10,0),(0,-20,0),(10,0,0),(20,0,0),(0,10,30)]:
        m=matrices(angles)
        a=obstacle('shirt',m);b=obstacle('body',m)
        result=head_check(m[-1],b.v,fixture('body')[1],a.v,fixture('shirt')[1])
        h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
        r=test(angles)
        for d in r:
            d['skull']=lock_check(d['side'],m[-1],h,skull)
        rows.append(dict(rot=angles,head=result,locks=r))
        print(angles,result['contacts_body'],result['seam']['single_loop'],round(1000*result['shirt']['distance_BU'],2),[(d['side'],d['shirt'],d['body'],d['skull']['contacts'],round(1000*d['shirt_gap_BU'],2)) for d in r],round(perf_counter()-tic,2),flush=True)
    (HERE/'head-pilot.json').write_text(json.dumps(rows,indent=1,ensure_ascii=False)+'\n')
if __name__=='__main__': probe()
