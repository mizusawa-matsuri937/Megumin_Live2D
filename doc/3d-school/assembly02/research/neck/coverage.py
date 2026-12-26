"""Check ear-to-nape projected background apertures without relying on the long locks."""
import numpy as np, hashlib, json
from fit import BASE,WORK,M
from sections import cut
from verify import read_patch

def field(v,f,x0,x1,z0,z1):
    overlap=((v[:,2]>z0)[f].any(1)&(v[:,2]<z1)[f].any(1))
    t=f[overlap]
    faces=t[((v[:,0]>x0)[t].any(1)&(v[:,0]<x1)[t].any(1))]
    ids=np.unique(faces)
    w=v[ids]
    g=np.searchsorted(ids,faces)
    zz=w[g,2]
    a,zmax=zz.min(1),zz.max(1)
    def at(z):
        t=g[(a<=z)&(zmax>z)]
        return cut(w,t,2,z)[0]
    return at

def intervals(seg,cot,x0,x1):
    # The signed coordinate is an equivalent X-coordinate on the plane Y=0.
    x=seg[:,:,0]-cot*seg[:,:,1]
    a,b=x.min(1),x.max(1)
    keep=(a<x1)&(b>x0)
    if not keep.any():
        return []
    a,b=a[keep],b[keep]
    p=np.argsort(a)
    last=x0
    free=[]
    for i in p:
        if a[i]>last+1e-8:free.append((last,a[i]))
        last=max(last,b[i])
    if last<x1-1e-8:free.append((last,x1))
    return free

def measure(patches, step=.00005):
    window=[.024,.037,.966,.991]
    x0,x1,z0,z1=window
    d=np.load(WORK/'head.npz')
    v=d['v'].astype(float)@M[:3,:3].T+M[:3,3]
    f=d['f'];fi=d['fi']
    drape=np.load(BASE.parent/'locks'/'patch.npz')
    mask=~np.isin(fi,drape['fi'])
    hh=field(v,f[mask],-.018,.092,z0,z1)
    body=np.load(WORK/'body01.npz')
    h=body['f'][body['mat']==22]
    versions={}
    for name,patch in patches.items():
        b=read_patch(body['v'],body['ids'],patch)
        versions[name]=field(b,h,-.018,.092,z0,z1)
    angles=[90, -90, 87.5,-87.5,92.5,-92.5,95,-95,100,-100,105,-105]
    planes={a:1/np.tan(np.radians(a)) for a in angles}
    summary={k:{a:{'slices_with_aperture':0,'area_BU2':0.,'largest_gap_BU':0.} for a in angles} for k in patches}
    zs=np.arange(z0+.5*step,z1,step)
    for z in zs:
        head=hh(z)
        for name,field_at in versions.items():
            merged=np.vstack([head,field_at(z)])
            for a,c in planes.items():
                gaps=intervals(merged,c,x0,x1)
                if gaps:
                    r=summary[name][a];r['slices_with_aperture']+=1
                    r['area_BU2']+=sum(q-p for p,q in gaps)*step
                    r['largest_gap_BU']=max(r['largest_gap_BU'],max(q-p for p,q in gaps))
    return dict(section_window_xz_BU=window,z_step=step,z_sections=len(zs),
                description='X projection on Y=0. Includes short hair and face. Excludes both hanging locks and all clothes.',
                long_lock_faces_excluded=int((~mask).sum()),
                patch_sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in patches.items()},
                projections=summary)
if __name__=='__main__':
    r=measure({'pilot':BASE/'patch1.npz','final':BASE/'patch.npz'})
    (BASE/'coverage.json').write_text(json.dumps(r,indent=2)+'\n')
    for k,v in r['projections'].items():
        print(k,[(a,f['slices_with_aperture'],round(f['largest_gap_BU'],6)) for a,f in v.items()])
