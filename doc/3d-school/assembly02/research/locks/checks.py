"""Geometric audit of the actual local coordinate patch, measured after float32 storage."""
from bend import *
import hashlib,csv

def normals(t):
    return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
def area(t):
    return np.linalg.norm(normals(t),axis=1)/2
def report_dist(v,res,f,changed):
    affected=changed[f].any(1)
    p0,p1=[to_body(w[f[affected]].astype('f8')) for w in [v,res]]
    n0,n1=normals(p0),normals(p1)
    l0,l1=[np.linalg.norm(n,axis=1) for n in [n0,n1]]
    length_before=[];length_after=[]
    for a,b in [(0,1),(0,2),(1,2)]:
        length_before.append(np.linalg.norm(p0[:,a]-p0[:,b],axis=1))
        length_after.append(np.linalg.norm(p1[:,a]-p1[:,b],axis=1))
    edge=(np.concatenate(length_after)/np.concatenate(length_before))
    cos=np.einsum('ij,ij->i',n0,n1)/(l0*l1)
    perc=[0,1,5,50,95,99,100]
    result=dict(changed_vertices=int(changed.sum()),affected_triangles=int(affected.sum()),
        hair_red_min=float(np.load(WORK/'head_hair.npy')[affected].min()),
        zero_area_before_after=[int((l==0).sum()) for l in [l0,l1]],
        flipped_or_perpendicular=int((cos<=0).sum()),min_cos=float(cos.min()),
        percentiles=perc,area_ratio=np.percentile(l1/l0,perc).tolist(),
        edge_ratio=np.percentile(edge,perc).tolist(),surface_area_ratio=float(l1.sum()/l0.sum()),
        max_z_changed_source=float(v[changed,2].max()),max_z_changed_after=float(res[changed,2].max()))
    for name,w in [('before',v),('after',res)]:
        mesh=Mesh(*compact(w,f[affected]))
        rest=Mesh(*compact(w,f[(~affected)&(v[:,2][f]<.431).any(1)]))
        result[name]=dict(
            self=mesh.check(mesh,ignore_shared=True,overlap_only=True),
            adjacent_head=mesh.check(rest,ignore_shared=True,overlap_only=True))
    return result

def volume(t,zcut):
    # Truncate each oriented triangle at the same unmoved height. All cap faces have zero
    # determinant relative to the reference plane, so an explicit cap tessellation is unnecessary.
    d=zcut-t[:,:,2]
    weight=(d.min(1)>=0).astype(float)
    pos=np.argmax(d,axis=1)
    neg=np.argmin(d,axis=1)
    for count,ix in [(1,pos),(2,neg)]:
        k=np.where((d>=0).sum(1)==count)[0]
        a,b,c=[d[k,(ix[k]+j)%3] for j in range(3)]
        ratio=a**2/((a-b)*(a-c))
        weight[k]=ratio if count==1 else 1-ratio
    q=t-[0.,0.,zcut]
    det=np.einsum('ij,ij->i',q[:,0],np.cross(q[:,1],q[:,2]))
    return float(np.dot(det,weight)/6)

def cuts(a,b,intervals=30):
    lo=a[:,:,2].min(1);hi=a[:,:,2].max(1)
    for z in np.linspace(.398,.004,intervals):
        keep=(lo<z)&(hi>=z)
        p,q=a[keep],b[keep]
        refs=np.array([[0,1],[1,2],[2,0]])
        ok=(p[:,refs[:,0],2]<z)!=(p[:,refs[:,1],2]<z)
        ii,jj=np.where(ok);assert len(ii)==len(p)*2
        j,k=refs[jj].T
        t=(z-p[ii,j,2])/(p[ii,k,2]-p[ii,j,2])
        u,v=[(r[ii,j]+t[:,None]*(r[ii,k]-r[ii,j])).reshape(-1,2,3) for r in [p,q]]
        l0,l1=[np.linalg.norm(r[:,1]-r[:,0],axis=1) for r in [u,v]]
        yield [float(z),*np.average(to_body(u.mean(1)),axis=0,weights=l0),*np.average(to_body(v.mean(1)),axis=0,weights=l0),l0.sum()*S,l1.sum()*S]
def audit(version=2):
    v,f,ids,m,l=get()
    if version==1:
        raw=apply(v,l,params)
        patch_data=patch(v,f,ids,m,l,raw)
        path=ROOT/'patch1.npz'
        verify(path,patch_data)
    else:
        path=ROOT/'patch2.npz'
        patch_data=np.load(path)
    # Use stored Blender local float32 coordinates; v entries are convenient world-space copies.
    sel=np.searchsorted(ids,patch_data['ids'])
    res=v.copy()
    res[sel]=(patch_data['co']@m[:3,:3].T+m[:3,3]).astype('f')
    delta=np.abs(res[sel]-patch_data['v'])
    changed=np.any(res!=v,axis=1)
    out=report_dist(v,res,f,changed)
    out.update(matrix=M.tolist(),params=(params if version==1 else 'equilibrium.json'),world_float_roundoff_max=delta.max(0).tolist(),
               patch_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    out['sides']={}
    cloth=Mesh(*garment())
    with (ROOT/('cuts1.csv' if version==1 else 'cuts2.csv')).open('w',newline='') as fp:
        writer=csv.writer(fp)
        writer.writerow(['side','D02_source_z','rigid_x','rigid_y','rigid_z','bent_x','bent_y','bent_z','perimeter_rigid','perimeter_bent'])
        for side,label in [(-1,'R'),(1,'L')]:
            ff=f[(l[f]==side).all(1)]
            assert v[ff][:,:,2].max(1)[v[ff][:,:,2].min(1)<.4].max()<.405
            i=np.flatnonzero(l==side)
            a,b=v[ff].astype(float),res[ff].astype(float)
            points=np.asarray(list(cuts(a,b)))
            for row in points:writer.writerow([label,*['%.9f'%x for x in row]])
            tips=[to_body(w[i][np.argmin(w[i,2])]) for w in [v,res]]
            arc=[float(np.linalg.norm(np.diff(pts,axis=0),axis=1).sum()) for pts in [points[:,1:4],points[:,4:7]]]
            volumes=[volume(w,.3995)*S**3 for w in [a,b]]
            h=Mesh(*compact(to_body(res),ff))
            out['sides'][label]=dict(total_vertices=len(i),moved_vertices=int(changed[i].sum()),
               tip_before=tips[0].tolist(),tip_after=tips[1].tolist(),
               tip_delta=(tips[1]-tips[0]).tolist(),tip_below_chin_H=float((.9505-tips[1][2])/.205),
               max_abs_delta=np.abs(to_body(res[i])-to_body(v[i])).max(0).tolist(),
               centroid_polyline_length_BU=arc,centroid_length_ratio=arc[1]/arc[0],
               perimeter_ratio=np.percentile(points[:,8]/points[:,7],[0,50,100]).tolist(),
               volume_under_z03995_BU3=volumes,volume_ratio=volumes[1]/volumes[0],
               closest_clothing=h.check(cloth),projected_gap=h.xgap(cloth))
    (ROOT/('checks1.json' if version==1 else 'checks2.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(out,indent=2))
if __name__=='__main__':audit(1 if '--v1' in sys.argv else 2)

