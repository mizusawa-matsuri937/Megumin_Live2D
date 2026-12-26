"""Rerun the original 90-degree line-of-sight audit with C26B's extra clasp part."""
from baseline import *
import subprocess,struct
def trace(items,points,d):
    # Reuse the same compiler, ray algorithm and tolerance as C26. Scratch stays here.
    src=B/'stageC2-5b/qa/cover.py'
    src=src.read_text()
    with tempfile.TemporaryDirectory(dir=D) as name:
        scratch=Path(name)
        (scratch/'occlusion.cpp').write_text((B/'stageC2-5b/qa/occlusion.cpp').read_text())
        ns=dict(D=scratch,os=os,np=np,struct=struct,subprocess=subprocess,tempfile=tempfile)
        exec(src[src.index('def trace('):src.index('def ends(')],ns)
        ids=ns['trace'](list(items.values()),points,d[None,:])[0]
    lookup=np.concatenate([*[np.full(len(m.f),k,dtype='i4') for k,m in items.items()],[-1]])
    return lookup[ids]

def project(key):
    rig=read(C26/'records/C25C_1.json')['color/'+key]['rig']
    w,h=rig['size'][:2];m=np.array(rig['xf']);p=np.array(rig['projection'])
    R=m[:3,:3];loc=m[:3,3];inv=np.linalg.inv(R)
    s=np.array([w*.5*p[0,0],-h*.5*p[1,1]])
    off=np.array([w/2,h/2])
    def xy_to_ray(a):return ((a-off)/s)@R[:,:2].T+loc
    def to_xy(a):return (np.asarray(a,dtype=float)-loc)@inv[:2,:].T*s+off
    return to_xy,xy_to_ray,-R[:,2]/np.linalg.norm(R[:,2]),float(1/s[0])

def in_region(key,x0,bridge):
    project_to,origin,d,scale=project(key)
    lo=np.array([x0-6,346.]);hi=np.array([x0+7,363.])
    items={22:bridge}
    for k,m in enumerate(spec):
        a,b=m['minimum'],m['maximum']
        corners=np.array([[x,y,z]for x in(a[0],b[0])for y in (a[1],b[1])for z in(a[2],b[2])])
        q=project_to(corners)
        if np.any(q.min(0)>hi) or np.any(q.max(0)<lo):continue
        ob=existing(k);q=project_to(ob.p);f=ob.f
        valid=np.ones(len(f),bool)
        u,v,w=f.T
        for j in range(2):
            below=q[:,j]<lo[j];above=q[:,j]>hi[j]
            valid&=~((below[u]&below[v]&below[w])|(above[u]&above[v]&above[w]))
        if valid.any():items[k]=ob.subset(valid,drop_flat=True)
    x,y=np.meshgrid(np.arange(x0-2,x0+3),np.arange(352,357))
    p=np.stack([x,y],axis=-1).reshape(25,1,2)
    u=(np.arange(16)+.5)/16
    offsets=np.stack(np.meshgrid(u,u),axis=-1).reshape(-1,2)
    # Every 1/512 pixel along the same 13 pixel-center columns as C26.
    lines=np.arange(x0-6,x0+7)
    scan=np.stack(np.meshgrid(lines+.5,346+(np.arange(17*512)+.5)/512),axis=-1).reshape(-1,2)
    # Additional 64 x 64 grid per pixel throughout the adjacent central 5 by 2 patch.
    sx=x0-2+(np.arange(5*64)+.5)/64;sy=353+(np.arange(2*64)+.5)/64
    wide=np.stack(np.meshgrid(sx,sy),axis=-1).reshape(-1,2)
    allpts=np.vstack([p[:,0]+.5,(p+offsets).reshape(-1,2),wide,scan])
    hits=trace(items,origin(allpts),d)
    dense=hits[-len(scan):].reshape(-1,len(lines))
    flat=hits[25:25+25*256].reshape(25,256)
    grid=hits[25+25*256:-len(scan)].reshape(2*64,-1)
    columns=[]
    for k,col in enumerate(lines):
        v=dense[:,k];ends=np.r_[0,1+np.flatnonzero(np.diff(v)),len(v)]
        spans=[dict(id=int(v[a]),start_y=float(346+a/512),end_y=float(346+b/512)) for a,b in zip(ends[:-1],ends[1:])]
        columns.append(dict(x=int(col),spans=spans))
    ref=next(z for z in read(C26/'qa/clasp.json')['views'] if z['view']==key)
    region=[]
    for i,row in enumerate(ref['central_5x5']):
        assert np.array_equal([row['x'],row['y']],p[i,0])
        region.append(dict(x=row['x'],y=row['y'],first_id=int(hits[i]),old_background=row['counts_per_256'].get('-1',0),
               new_background=int((flat[i]<0).sum()),bridge=int((flat[i]==22).sum())))
    before=ref['columns'][6]['spans'];gap=next(z for z in before if z['id']==-1)
    ry=346+(np.arange(len(dense))+.5)/512
    was=(ry>=gap['start_y'])&(ry<gap['end_y'])
    center_holes=int((dense[was,6]<0).sum())
    center_rows=[x for x in region if x['y']==354]
    rec=dict(view=key,unit_BU_per_pixel=scale,center_x=x0,mesh_candidates=list(items),
        before_center_gap_px=gap['end_y']-gap['start_y'],after_center_gap_px=center_holes/512,
        before_y354_background=sum(x['old_background'] for x in center_rows),
        after_y354_background=sum(x['new_background'] for x in center_rows),
        central_5x2_background_64x64=int((grid<0).sum()),central_5x2_total=int(grid.size),
        columns=columns,central_5x5=region)
    print(key,'center residual',center_holes/512,'row354 background',rec['after_y354_background'],
          'patch 5x2 background',rec['central_5x2_background_64x64'],'spans',columns[6],flush=True)
    return rec

def main():
    path=STAGE/'clasp/bridge.npz';h=sha(path)
    g=cg.load_npz(path,'bridge')['bridge']
    data=dict(source=BASEHASH,bridge=h,labels={'-1':'background','22':'clasp bridge'},
               views=[in_region(k,x,g) for k,x in [('r90',755),('l90',364)]])
    assert sha(path)==h
    write('screen_'+h[:12]+'.json',data)
if __name__=='__main__':main()
