"""Verify A02 skin contact, original top coverage and local geometry."""
import hashlib
import json
from collections import defaultdict
import numpy as np
from fit import BASE, WORK, LOW, HIGH, M, build, normals, part
from sections import intersect, pair_ranges, cut, scan


def read_patch(v,vid,path=BASE/"patch.npz"):
    p=np.load(path)
    idx=np.searchsorted(vid,p['ids'])
    assert np.array_equal(vid[idx],p['ids'])
    b=v.copy()
    b[idx]=p['v']
    return b


def jaw_ring(b,f,u,g):
    # Each properly crossing face pair contributes a line segment, bounded
    # by one or two edges from each mesh. Link these segments by position.
    pairs=intersect(b,f,u,g)
    p=b[f[pairs[:,0]]]
    q=u[g[pairs[:,1]]]
    segments=defaultdict(list)
    for s,t in ((p,q),(q,p)):
        edges=t[:,[1,2,0]]-t
        n=np.cross(edges[:,0],-edges[:,2])
        dist=np.einsum('ijk,ik->ij',s-t[:,:1],n)
        for k in range(3):
            a,c=dist[:,k],dist[:,(k+1)%3]
            mask=np.flatnonzero(a*c<0)
            z=s[mask,k]+(a[mask]/(a[mask]-c[mask]))[:,None]*(s[mask,(k+1)%3]-s[mask,k])
            inside=np.einsum('ijk,ik->ij',np.cross(edges[mask],z[:,None]-t[mask]),n[mask])
            for i,point in zip(mask[np.all(inside>=0,axis=1)],z[np.all(inside>=0,axis=1)]):
                segments[int(i)].append(tuple(np.round(point,10)))
    assert len(segments)==len(pairs)
    assert all(len(s)==2 for s in segments.values())
    graph=defaultdict(set)
    for a,c in segments.values():
        graph[a].add(c)
        graph[c].add(a)
    components=0
    seen=set()
    for origin in graph:
        if origin in seen:continue
        components+=1
        todo=[origin]
        while todo:
            x=todo.pop()
            seen.add(x)
            todo.extend(graph[x]-seen)
    points=np.array(list(graph))
    result=dict(proper_triangle_pairs=len(pairs),ring_points=len(points),
                connected_components=components,open_or_branched_nodes=sum(len(v)!=2 for v in graph.values()),
                min_BU=points.min(0).tolist(),max_BU=points.max(0).tolist(),
                length_BU=float(sum(np.linalg.norm(np.subtract(a,c)) for a,c in segments.values())))
    assert components==1 and not result['open_or_branched_nodes']
    return result,np.asarray(list(segments.values()))


def cap(v,b,u,g):
    # First skin hit in +X for each vertex in the slanted top region. The
    # inspection box ends before the outer cheek, so we measure inlet depth.
    mask=v[:,2]+.28*v[:,0]>=.987
    a=b[mask]
    a0=a.copy();a0[:,0]=0
    r=u.copy();r[:,0]=0
    idx,j=pair_ranges(a0,np.arange(len(a))[:,None].repeat(3,axis=1),r,g).T
    v0,v1,v2=u[g[j]].transpose((1,0,2))
    d=a[idx,1:]-v0[:,1:]
    e1=(v1-v0)[:,1:];e2=(v2-v0)[:,1:]
    det=lambda x,y:x[:,0]*y[:,1]-x[:,1]*y[:,0]
    D=det(e1,e2)
    with np.errstate(divide='ignore',invalid='ignore'):
        t1=det(d,e2)/D;t2=det(e1,d)/D
    valid=(t1>=0)&(t2>=0)&(t1+t2<=1)
    x=v0[:,0]+(v1-v0)[:,0]*t1+(v2-v0)[:,0]*t2
    depth=np.full(len(a),-np.inf)
    np.maximum.at(depth,idx[valid],a[idx[valid],0]-x[valid])
    assert np.all(depth>0)
    return dict(original_cap='Z + 0.28 X >= 0.987 BU',vertices=len(a),
                behind_skin_surface=int(np.sum(depth>0)),depth_X_BU=[float(depth.min()),float(depth.max())])


def self_hits(v,f):
    verts,ids=np.unique(v,axis=0,return_inverse=True)
    faces=ids[f]
    return len(intersect(verts,faces,verts,faces,same=True))


def main(suffix=""):
    path=BASE/("patch"+suffix+".npz")
    v,f,vid,_,mat=part('body01',LOW,HIGH)
    b=read_patch(v,vid,path)
    u,g,_,fi,_=part('head',LOW,HIGH)
    hair=np.load(WORK/'head_hair.npy')[fi]>.5
    c,h,*_=part('body07',LOW,HIGH)
    changed=np.any(v!=b,axis=1)
    moving=changed[f].any(axis=1)
    n0,n1=normals(v,f[moving]),normals(b,f[moving])
    area=np.linalg.norm(n0,axis=1)
    signed=np.sum(n0*n1,axis=1)/(area*area)
    ratio=np.linalg.norm(n1,axis=1)/area
    ring,_=jaw_ring(b,f,u,g[~hair])
    report=dict(matrix_D02_world_to_body=M.tolist(),local_bounds_BU=[LOW,HIGH],
        patch_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        moved_vertices=int(changed.sum()),affected_triangles=int(moving.sum()),
        material_ids=np.unique(mat[moving]).tolist(),
        original_bounds_BU=[v[changed].min(0).tolist(),v[changed].max(0).tolist()],
        final_bounds_BU=[b[changed].min(0).tolist(),b[changed].max(0).tolist()],
        original_and_new_degenerate=[int(np.sum(area==0)),int(np.sum(ratio==0))],
        signed_area_ratio=[float(signed.min()),float(signed.max())],
        area_ratio=[float(ratio.min()),float(ratio.max())],
        triangles_over_90_degrees=int(np.sum(signed<=0)),
        proper_crossings=dict(original_self=self_hits(v,f),final_self=self_hits(b,f),
          neck_collar=len(intersect(b,f,c,h)),original_nape_hair=len(intersect(v,f,u,g[hair])),
          refined_nape_hair=len(intersect(b,f,u,g[hair]))),
        skin_contact=ring,upper_cap=cap(v,b,u,g[~hair]),transverse_sections=[])
    for z in [.939,.9415,.946,.950,.954,.958,.962,.966,.970,.974,.978]:
        segments,_=cut(b,f,2,z)
        x=scan(segments,1,0)[0]
        q=segments.reshape(-1,3)
        report['transverse_sections'].append(dict(z_BU=z,span_Y_BU=float(np.ptp(q[:,1])),
            depth_midline_X_BU=float(x[-1]-x[0]),posterior_X_BU=float(x[0]),anterior_X_BU=float(x[-1])))
    assert report['material_ids']==[22] and signed.min()>0 and ratio.min()>0
    assert all(report['proper_crossings'][key]==0 for key in ['final_self','neck_collar','refined_nape_hair'])
    (BASE/('check'+suffix+'.json')).write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='transverse_sections'},indent=2))

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--candidate',default='',choices=['1','2','3',''])
    main(ap.parse_args().candidate)
