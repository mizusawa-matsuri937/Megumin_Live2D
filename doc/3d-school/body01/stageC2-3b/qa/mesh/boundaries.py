"""Inspect both limiting field values on H02 triangles crossing finger-mask boundaries."""
from verify import D,ROOT,SRC,Mesh,sha,np,normalized,dot,json,argparse

def analyze_boundaries(model,field):
    a,b=Mesh(SRC),Mesh(model)
    table=np.fromfile(field,'<f8').reshape(5,-1,8)
    n=table.shape[1]-1
    def xyz(p):return ((p+a.t)[[0,2,1]]*[1,-1,1]).tolist()
    def apply(p,j):
        x,z,w=p.T.astype(float)
        h=z*n
        i=np.floor(h).astype(int)
        r=(h-i)[:,None]
        sx,dx,sw,dw=(((1-r)*table[j,i]+r*table[j,i+1])[:,:4]).T
        return np.stack([sx*x+dx,z,sw*w-dw],1)
    out=dict(model=model.name,sha256=b.sha,field_sha256=sha(field),boundaries=[])
    assert np.array_equal(a.f,b.f)
    mask0=a.p[:,1]>=.558
    out["unchanged_above_0558"]=bool(np.array_equal(a.p[mask0],b.p[mask0]) and np.array_equal(a.n[mask0],b.n[mask0]))
    out["identical_z"]=bool(np.array_equal(a.p[:,1],b.p[:,1]))
    spans=[-.118,-.048,.020,.094]
    hits=0
    for k in range(0,len(a.p),110000):
        end=k+110000
        p=a.p[k:end].astype(float)
        new=b.p[k:end]
        br=np.searchsorted(spans,-p[:,2],side='right')
        hits+=int(np.count_nonzero(np.any(apply(p,br).astype(np.float32)!=new,axis=1)))
    out['field_mismatch_rows']=hits
    assert hits==0,'GLB and field differ'
    for j,u in enumerate(spans):
        mask=-a.p[:,2].astype(float)>=u
        J=mask[a.f]
        idx=np.flatnonzero(J.any(1)&~J.all(1));tri=a.f[idx]
        J=J[idx]
        i,k=np.nonzero(J!=J[:,[1,2,0]])
        left,right=tri[i,k],tri[i,(k+1)%3]
        x,y=a.p[left].astype(float),a.p[right].astype(float)
        t=(-u-x[:,2])/(y[:,2]-x[:,2])
        p=x+(y-x)*t[:,None]
        q,r=apply(p,j),apply(p,j+1)
        d=np.linalg.norm(q-r,axis=1)
        ratio=np.linalg.norm((b.p[left]-b.p[right]).astype(float),axis=1)/np.linalg.norm(x-y,axis=1)
        record=dict(u=u,faces=len(idx),min_corner_z=float(a.p[tri,1].min()),max_field_jump=float(d.max()),
                    crossing_edge_samples_with_jump=int(np.count_nonzero(d>1e-12)),edge_ratio=[float(ratio.min()),float(ratio.max())])
        first_row=int(n*a.p[tri,1].min())
        last_row=np.flatnonzero((table[j]!=table[j+1]).any(1))
        record.update(first_interpolated_row=first_row,
                      last_row_with_different_coefficients=int(last_row[-1]) if len(last_row) else None,
                      all_coefficients_and_derivatives_equal_at_and_above_first_row=bool(np.array_equal(table[j,first_row:],table[j+1,first_row:])))
        if d.max()>0:
            m=int(np.argmax(d))
            record.update(point_before=xyz(p[m]),face_at_max_jump=int(idx[i[m]]),
                          limit_left=xyz(q[m]),limit_right=xyz(r[m]))
        out['boundaries'].append(record)
    rotated=[];clashes=[[],[]]
    for k in range(0,len(a.f),110000):
        f=a.f[k:k+110000]
        def normals(m,which):
            p,q,r=m.p[f.T].astype(float)
            g,s=normalized(np.cross(q-p,r-p))
            clash=dot(g,m.n[f].astype(float).mean(1))<0
            clashes[which].extend((k+np.flatnonzero(clash)).tolist())
            return g
        n0=normals(a,0);n1=normals(b,1)
        angle=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(n0,n1),axis=1),dot(n0,n1)))
        for idx in np.argpartition(-angle,10)[:10]:
            rotated.append((float(angle[idx]),k+int(idx),xyz(a.p[f[idx]].astype(float).mean(0)),xyz(b.p[f[idx]].astype(float).mean(0))))
    out['largest_rotations']=[dict(degrees=x,face_id=y,base_center=z,candidate_center=w) for x,y,z,w in sorted(rotated,reverse=True)[:10]]
    out['opposed_averaged_shading_normals']=dict(base=clashes[0][:25],new=clashes[1][:25])
    return out

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('model',type=type(D),nargs='?',default=ROOT/'model/H02-S.glb')
    args.add_argument('field',type=type(D),nargs='?',default=ROOT/'records/field.f64')
    cfg=args.parse_args()
    for path in [cfg.model,cfg.field]:assert path.resolve().is_relative_to(ROOT)
    result=analyze_boundaries(cfg.model,cfg.field)
    report=D/(cfg.model.stem+'_boundaries_'+result['sha256'][:10]+'.json')
    report.write_text(json.dumps(result,indent=2)+'\n')
    print(report.name,result['boundaries'],result['largest_rotations'][0])

