"""Trace retained exceptions back to original C01 face IDs, including the tiny reversed shell."""
from carrier import *
from inspect_surfaces import cuts_near
def x_ray(m,y,z):
    f=m.f;p=m.p
    mask=np.ones(len(f),dtype=bool)
    for dim,s in [(1,y),(2,z)]:
        cmp=p[:,dim].astype(float)>s
        a,b,c=[cmp[f[:,k]] for k in range(3)]
        mask &= (a!=b)|(b!=c)
    ids=np.flatnonzero(mask)
    a,b,c=p[f[ids].T].astype(float)
    point=np.array([0.,y,z])
    det=lambda v,w:v[:,1]*w[:,2]-v[:,2]*w[:,1]
    d=det(b-a,c-a)
    with np.errstate(divide='ignore',invalid='ignore'):
        u=det(point-a,c-a)/d;v=det(b-a,point-a)/d
        w=np.c_[1-u-v,u,v]
    ok=(w>=0).all(1)&(d!=0)
    assert (w[ok]>1.e-12).all()
    xx=(w[ok]*np.column_stack([a[ok,0],b[ok,0],c[ok,0]])).sum(1)
    return [dict(x=float(xx[j]),face=m.ident(ids[ok][j])) for j in np.argsort(-xx)]

def main():
    b,r=assemble(keep_fragment=True)
    flat=[]
    for i in range(0,len(b.f),120000):
        p,q,t=b.p[b.f[i:i+120000].T].astype(float)
        bad=(np.cross(q-p,t-p)==0).all(1)
        flat.extend(i+np.flatnonzero(bad))
    flat=np.asarray(flat,dtype=int)
    r['zero_area_by_source']={str(k):int(v) for k,v in zip(*np.unique(b.zone[flat],return_counts=True))}
    r['zero_area_original_face_ids']=b.ids[flat].tolist()
    xyz=np.array([-.02735,.05372,.822785])
    tiny=np.all(np.abs(b.p-xyz)<[.000053,.000057,.000157],axis=1)
    select=tiny[b.f[:,0]]&tiny[b.f[:,1]]&tiny[b.f[:,2]]
    r['small_original_faces']=b.ids[select].tolist()
    if select.any():
        assert len(r['small_original_faces'])==10
        frag=b.subset(select);frag.name='fragment'
        assert np.all(b.zone[select]==0)
        assert not np.any(tiny[b.f[~select]])
        samples=x_ray(b,*xyz[1:])
        r['ray_x_descending']=samples
        exterior=sum(1 for item in samples if item['face']['face'] not in r['small_original_faces'] and item['x']>xyz[0])%2==0
        r['outside_main_surface']=exterior
        near=cuts_near(b,frag.p,.02)
        nearby=near.subset(~((near.zone==0)&np.isin(near.ids,b.ids[select])))
        with Engine() as e:
            r['component_gap']=e.collide(frag,nearby)
            assert r['component_gap']['min_gap_BU']<.02
    key=hashlib.sha256(json.dumps(r['inputs'],sort_keys=True).encode()).hexdigest()[:12]
    (D/('retained_'+key+'.json')).write_text(json.dumps(r,indent=2)+'\n')
    print('degenerates',r['zero_area_by_source'],'small',r['small_original_faces'],r.get('ray_x_descending'),r.get('outside_main_surface'),r.get('component_gap'))
if __name__=='__main__':main()

