"""Measure far-side belt silhouette against the visible coat in the exact oblique camera."""
from cover import *

def camera(exact=True,angle=(52,-9)):
    spec=json.loads((STAGE/'records/cameras.json').read_text())['side']
    center=np.array(spec['target']); w,h=spec['px'];w=int(w*.55);h=int(h*.55)
    if exact:d=np.array(spec['pos'])-center;d=d/np.linalg.norm(d)
    else:d=directions([angle])[0]
    u=np.cross([0,0,1],d);u/=np.linalg.norm(u);v=np.cross(d,u)
    return center,w,h,spec['ortho']/w,d,u,v

def analyze(obj,parts,camera_spec=None):
    m=cuts_near(obj,parts['strap'].p,.05)
    center,w,h,unit,d,u,v=camera_spec or camera()
    r=np.arange(186,414);c=np.arange(80,215)
    i,j=np.meshgrid(c,r)
    origin=(center+.5*d+(i[...,None]+.5-w/2)*unit*u-(j[...,None]+.5-h/2)*unit*v).reshape(-1,3)
    models=[m,*parts.values()]
    out=trace(models,origin,np.array([-d]))[0]
    mat=np.full(len(m.f),'host',dtype='U13')
    q=np.load(STAGE/'cloth/regions.npz')
    labels=np.full(3613897,'other',dtype='U13');labels[q['ids']]=q['keys'][q['zone']]
    mp=m.zone==0;mat[mp]=labels[m.ids[mp]]
    mat[m.zone==10]='lapel';mat[m.zone==11]='pink'
    names=np.concatenate([mat,*[np.repeat(name,len(a.f)) for name,a in parts.items()],np.array(['none'])])
    desc=names[out].reshape(i.shape)
    # Intersect each ray with the plane of the triangle whose projected footprint it hit.
    t=np.concatenate([a.p[a.f] for a in models])
    e,b,g=t[out].astype(float).transpose(1,0,2)
    n=np.cross(b-e,g-e)
    xyz=(origin+(((e-origin)*n).sum(1)/(n@d))[:,None]*d).reshape(*i.shape,3)
    fid=np.concatenate([a.ids if a.ids is not None else np.arange(len(a.f)) for a in models])[out].reshape(i.shape)
    return c,r,desc,xyz,fid

def outline(c,r,desc,xyz,fid):
    gaps=[];lines=[]
    for j,row in enumerate(desc):
        groups=np.r_[0,np.flatnonzero(row[1:]!=row[:-1])+1,len(row)]
        spans=[(str(row[a]),int(c[a]),int(c[b-1])) for a,b in zip(groups[:-1],groups[1:])]
        if r[j]%20==0:print(r[j],spans)
        if 'strap' not in row:continue
        i=np.flatnonzero(row=='strap')[0];k=i
        while k>0 and row[k-1] in ('pink','skirt','skirt_inner'):k-=1
        if i<=k:continue
        gaps.append((int(r[j]),int(c[k]),int(c[i]),int(i-k)))
        lines.append(dict(y=int(r[j]),pink_starts_at=int(c[k]),strap_starts_at=int(c[i]),gap_px=int(i-k),
             last_before_pink=str(row[k-1]),pink_face=int(fid[j,k]),strap_face=int(fid[j,i]),
             xyz_first_pink=xyz[j,k].tolist(),xyz_last_pink=xyz[j,i-1].tolist(),xyz_first_strap=xyz[j,i].tolist()))
    if len(gaps):
        print('Gap rows',len(gaps),'range',gaps[0],gaps[-1],'peak',max(gaps,key=lambda p:p[-1]))
        for sample in [lines[0],lines[len(lines)//2],lines[-1]]:print(sample)
    return lines
if __name__=='__main__':
    patch=Path(sys.argv[1]).resolve()
    mesh,h=assembled(patch)
    parts,inputs=load_parts(sorted((STAGE/'belt').glob('*.npz')))
    rows=outline(*analyze(mesh,parts))
    key=sha(patch)
    if len(sys.argv)>2:
        dest=D/(sys.argv[2]+'_'+key[:10]+'.json')
        assert dest.parent==D
        dest.write_text(json.dumps(dict(inputs=inputs,patch=key,rows=rows),indent=2)+'\n')

