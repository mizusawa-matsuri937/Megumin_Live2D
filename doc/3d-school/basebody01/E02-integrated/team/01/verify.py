"""Check the approved R2 ankle and calf from six local patches and compact records."""
from __future__ import annotations

from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
BASE = OUT.parents[2]
R1 = BASE/'E02-F01'
R2 = R1/'continuation'
FILES = {}


def digest(data):
    return sha256(data).hexdigest()


def tracked(p):
    FILES[str(p.relative_to(BASE))] = digest(p.read_bytes())
    return p


def read(p):
    return json.loads(tracked(p).read_text())


def patch(root, side, source=False):
    prefix = "" if source else "reopen"
    p = root/"work"/f"{prefix}{side}.npz"
    with np.load(tracked(p), allow_pickle=False) as z:
        return {key:z[key] for key in z.files}


def require(flag, detail):
    if not flag:
        raise ValueError(detail)


def equal(a,b):
    return a.shape==b.shape and a.dtype==b.dtype and a.tobytes()==b.tobytes()


def unit(x):
    n = np.linalg.norm(x,axis=-1,keepdims=True)
    require((n>0).all(), 'invalid normal')
    return x/n


def angles(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),(a*b).sum(-1)))


def one_cycle(edges, where):
    neighbors = {}
    for a,b in edges:
        neighbors.setdefault(a,[]).append(b)
        neighbors.setdefault(b,[]).append(a)
    require(len(neighbors)>=3 and all(len(row)==2 and row[0]!=row[1] for row in neighbors.values()),
            f'{where} is not a regular closed cycle')
    start = next(iter(neighbors))
    prev,node = None,start
    visited = 0
    while True:
        visited += 1
        a,b = neighbors[node]
        prev,node = node,b if a==prev else a
        if node==start:
            break
    require(visited==len(neighbors),f'multiple contours at {where}')
    return visited


def rings(data):
    q = data['q']
    n = len(data['v'])
    require(n==22385 and q.shape==(22336,4), 'unexpected counts')
    require(q.min()>=0 and q.max()<n and (np.diff(np.sort(q,axis=1),axis=1)>0).all(),
            'invalid quad indices')
    u,t = q.ravel(), np.roll(q,-1,axis=1).ravel()
    key = np.minimum(u,t)*n+np.maximum(u,t)
    ordered = np.argsort(key)
    keys,at,count = np.unique(key[ordered],return_index=True,return_counts=True)
    require(count.max()==2,'nonmanifold edge')
    twice = at[count==2]
    a,b = ordered[twice], ordered[twice+1]
    require(np.array_equal(u[a],t[b]) and np.array_equal(t[a],u[b]),'bad winding')
    boundary = ordered[at[count==1]]
    rim = np.column_stack((u[boundary],t[boundary]))
    require(one_cycle(rim.tolist(),'calf cut')==96 and len(np.unique(rim[:,0]))==96,
            'wrong calf boundary')
    edges = np.column_stack(divmod(keys,n))
    require(n-len(edges)+len(q)==1,'Euler mismatch')
    links = [[] for _ in range(n)]
    for x,y in edges.tolist():
        links[x].append(y)
        links[y].append(x)
    rows = np.full(n,-1,np.int32)
    rows[rim[:,0]] = 0
    todo = deque(rim[:,0].tolist())
    while todo:
        x = todo.popleft()
        for y in links[x]:
            if rows[y]==-1:
                rows[y]=rows[x]+1
                todo.append(y)
    require((rows>=0).all(),'disconnected component')
    stop = int(np.flatnonzero(np.bincount(rows)!=96)[0])
    require(stop>100,'unexpected branching above foot transition')
    d = rows[edges]
    same = edges[d[:,0]==d[:,1]]
    longitudinal = edges[d[:,0]!=d[:,1]]
    levels = rows[longitudinal].min(axis=1)
    quad_level = rows[q].min(axis=1)
    for k in range(stop):
        loop = same[rows[same[:,0]]==k]
        require(one_cycle(loop.tolist(),k)==96,'broken ring')
        if k==stop-1:
            break
        bridges = longitudinal[levels==k]
        block = rows[q[quad_level==k]]
        require(len(bridges)==96 and len(np.unique(bridges))==192 and block.shape==(96,4)
                and ((block==k).sum(1)==2).all() and ((block==k+1).sum(1)==2).all(),
                f'missing or branched row {k}')
    return rows, np.column_stack((a//4,b//4)), dict(
        vertices=n,quads=len(q),edges=len(edges),euler=1,boundary_loops=1,cut_edges=len(rim),
        oriented_cut_point_ids_sha256=digest(data['ids'][rim].tobytes()),regular_96_point_loops=stop,
        one_to_one_bands=stop-1, verified_joining_quads=(stop-1)*96,
        cut_world_z_BU=[float(data['v'][rim,2].min()),float(data['v'][rim,2].max())])


def sections(v,f,lower=.053,upper=.3488):
    """Check the critical points of the piecewise-linear height function too.

    Slice intersections have node IDs from edges or exact vertices. Critical
    heights deduplicate horizontal edges shared by the two incident faces.
    Between consecutive vertex heights the graph cannot change combinatorially.
    """
    n=len(v)
    z=v[:,2]
    by_z=np.take_along_axis(f,np.argsort(z[f],axis=1),axis=1)
    heights=z[by_z]
    require(not ((heights[:,0]==heights[:,2]) & (heights[:,0]>=lower) & (heights[:,0]<=upper)).any(), 'horizontal face in calf')
    critical=np.unique(z[(z>=lower)&(z<=upper)])
    borders=np.unique(np.r_[lower,critical,upper])
    middle=(borders[:-1]+borders[1:])*.5
    samples=np.arange(53,349)/1000
    grid=np.unique(np.r_[borders,middle,samples])
    measure=set(samples)
    starts,ends=np.argsort(heights[:,0]),np.argsort(heights[:,2])
    low,high=heights[starts,0],heights[ends,2]
    inside=set()
    before=after=0
    sizes=[]
    spans=[]
    horizontal=0
    def edge(a,b):
        return n+np.minimum(a,b)*n+np.maximum(a,b)
    for h in grid:
        i=np.searchsorted(low,h,side='right')
        j=np.searchsorted(high,h,side='left')
        inside.update(starts[before:i].tolist())
        inside.difference_update(ends[after:j].tolist())
        before,after=i,j
        current=np.fromiter(inside,dtype='i')
        a,b,c=by_z[current].T
        x,y,w=heights[current].T
        p=np.where(h==x,a,np.where(h==w,c,edge(a,c)))
        s=np.where(h==y,b,np.where(h<y,np.where(h==x,a,edge(a,b)),np.where(h==w,c,edge(b,c))))
        pairs=[(min(i,j),max(i,j)) for i,j in zip(p.tolist(),s.tolist()) if i!=j]
        unique=set(pairs)
        if len(unique)!=len(pairs):
            horizontal+=len(pairs)-len(unique)
            require(all(b<n and count==2 for (a,b),count in Counter(pairs).items() if count>1),'invalid section edge')
        exact=set(by_z[current][heights[current]==h].tolist())
        require(not exact or exact=={p for edge_pair in unique for p in edge_pair if p<n},'isolated vertex')
        sizes.append(one_cycle(unique,h))
        if h in measure:
            # Each segment contributes one node on the lowest-to-highest edge.
            # Include both endpoints to cover extrema exactly.
            ids=np.unique(np.array(list(unique)).ravel())
            direct=v[ids[ids<n],:2]
            ia,ib=divmod(ids[ids>=n]-n,n)
            t=(h-z[ia])/(z[ib]-z[ia])
            points=np.vstack((direct,v[ia,:2]+t[:,None]*(v[ib,:2]-v[ia,:2])))
            span=np.ptp(points,axis=0)
            spans.append([float(h),float(span[0]),float(span[1])])
    ankle=min((item for item in spans if .068<=item[0]<=.123),key=lambda p:p[2])
    return dict(world_z_limits_BU=[lower,upper],critical_heights=len(critical),
                open_intervals=len(middle),all_tested_heights=len(grid),
                shared_horizontal_edges=horizontal,one_cycle_everywhere=True,
                min_max_segment_count=[min(sizes),max(sizes)],
                sample_columns=['z_BU','depth_BU','width_BU'],width_sample_step_BU=.001,
                narrowest_sample_ankle=ankle,
                sample_rows=[p for p in spans if p[0] in (.053,.060,.070,.080,.09,.10,.12,.15,.20,.25,.28,.30,.34,.348)])


def compare(old, new, rows, f):
    changed=(old!=new).any(axis=1)
    size=np.linalg.norm(new.astype('d')-old,axis=1)
    incident=changed[f].any(1)
    return dict(changed=int(changed.sum()),first_changed_ring=int(rows[changed].min()),
                changed_old_world_z_BU=[float(old[changed,2].min()),float(old[changed,2].max())],
                changed_new_world_z_BU=[float(new[changed,2].min()),float(new[changed,2].max())],
                max_incident_triangle_world_z_BU=float(max(new[f[incident],2].max(),old[f[incident],2].max())),
                max_vertex_distance_BU=float(size.max()),max_top_19_distance_BU=float(size[rows<19].max()))


def selftest():
    # A tube with one exact horizontal ring in the scanned interval.
    points=np.array([[x,y,h] for h in (.025,.2,.355)
                     for x,y in [(0,0),(.035,0),(.035,.024),(0,.024)]])
    triangles=[]
    for i in range(8):
        j=(i//4)*4+(i+1)%4
        triangles.extend(((i,j,j+4),(i,j+4,i+4)))
    faces=np.array(triangles,'i')
    sample=sections(points,faces)
    require(sample['critical_heights']==1 and sample['shared_horizontal_edges']==4 and
            abs(sample['narrowest_sample_ankle'][2]-.024)<1.e-12,'tube section regression')
    for key,v,f in [('cut',points,faces[:-2]),
                    ('two_tubes',np.vstack((points,points+[.07,0,0])),np.vstack((faces,faces+len(points))))]:
        try:
            sections(v,f)
        except ValueError as exc:
            require('cycle' in str(exc) or 'multiple contours' in str(exc),'unexpected selftest error')
        else:
            raise AssertionError(f'{key} incorrectly accepted')
    return dict(horizontal_ring=True,open_strip_rejected=True,extra_contour_rejected=True)


def normals(v,f,q):
    tri=v[f]
    tn=unit(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]))
    quad=v[q]
    qn=unit(np.cross(quad[:,2]-quad[:,0],quad[:,3]-quad[:,1]))
    return tn,qn


def inspect(side):
    e02=patch(R1,side,True)
    r1=patch(R1,side)
    r2=patch(R2,side)
    require(all(equal(e02[k],r1[k]) and equal(r1[k],r2[k]) for k in ('ids','q','f','faces','parent')),
            'original topology and ID mismatch')
    v0,v1,v2=[x['v'].astype('d') for x in (e02,r1,r2)]
    n1,n2=[x['vn'].astype('d') for x in (r1,r2)]
    require(all(np.isfinite(a).all() for a in (v0,v1,v2,n1,n2)),'nonfinite input')
    require(all(equal(r2[k],r2['v']) for k in ('Basis','half','rod')),'local pose mismatch')
    f,q=r2['f'],r2['q']
    rows,adj,top=rings(r2)
    require(len(np.unique(r2['ids']))==len(v2) and len(np.unique(r2['faces']))==len(f),'duplicate IDs')
    require(f.shape==(44672,3) and f.min()>=0 and f.max()<len(v2),'bad triangle table')
    d02=compare(v0,v2,rows,f)
    d12=compare(v1,v2,rows,f)
    require(d02['first_changed_ring']>=19 and equal(v0[rows<19],v2[rows<19]),'E02 high rings moved')
    require(d12['first_changed_ring']>=100 and d12['max_incident_triangle_world_z_BU']<.053,
            'R2 edit reaches the joint')
    # Include faces straddling the height plane from either side, including their lower vertices.
    above02=np.unique(f[((v0[f,2]>=.28)|(v2[f,2]>=.28)).any(1)])
    above12=np.unique(f[((v1[f,2]>=.053)|(v2[f,2]>=.053)).any(1)])
    near_floor=v1[:,2]<.01801
    require(equal(v0[above02],v2[above02]),'changed E02 upper calf surface')
    require(equal(v1[above12],v2[above12]) and equal(n1[above12],n2[above12]),'changed R1 calf coordinates or normals')
    require(equal(v1[near_floor],v2[near_floor]),'floor vertices moved')
    require(equal(v1[rows<100],v2[rows<100]) and equal(n1[rows<99],n2[rows<99]),'proximal ring change')
    tn0,qn0=normals(v0,f,q)
    tn2,qn2=normals(v2,f,q)
    nlen_error=np.abs(np.linalg.norm(n2,axis=1)-1)
    facing=np.einsum('ij,ikj->ik',tn2,unit(n2)[f])
    require(nlen_error.max()<1.e-4 and facing.min()>0,'backward or nonunit vertex normal')
    require((tn0*tn2).sum(1).min()>0 and (qn0*qn2).sum(1).min()>0,'reversed relative to E02')
    changed_normals=(n1!=n2).any(1)
    incident_normals=f[changed_normals[f].any(1)]
    a,b=adj.T
    qrows=rows[q].min(1)
    hinge0=angles(qn0[a],qn0[b])
    hinge2=angles(qn2[a],qn2[b])
    strips={}
    for name,low,high in [('original_seam',17,20),('calf',18,48),('ankle',48,80),('distal_transition',98,102)]:
        keep=(qrows>=low)&(qrows<high)
        edge=keep[a]&keep[b]
        strips[name]=dict(first_ring=low,last_ring=high,quads=int(keep.sum()),edges=int(edge.sum()),
                           max_quad_normal_rotation_from_e02_deg=float(angles(qn0[keep],qn2[keep]).max()),
                           max_hinge_e02_deg=float(hinge0[edge].max()),max_hinge_r2_deg=float(hinge2[edge].max()))
    checks=dict(index_arrays_unchanged=True,local_pose_data_exact=True,
                support_points_r1_unchanged=int(near_floor.sum()),
                e02_top_19_fixed_vertices=int((rows<19).sum()),
                e02_all_triangles_touching_z_ge_028_unchanged=True,e02_protected_corner_vertices=len(above02),
                r1_top_100_fixed_vertices=int((rows<100).sum()),r1_top_99_fixed_normals=int((rows<99).sum()),
                r1_count_z_ge_006=int((v1[:,2]>=.06).sum()),r1_unchanged_vertices_and_normals_at_or_above_006=True,
                r1_all_triangle_positions_and_normals_touching_z_ge_0053_unchanged=True,
                r1_protected_corner_vertices=len(above12))
    nn=dict(changed_vs_r1=int(changed_normals.sum()),first_changed_ring=int(rows[changed_normals].min()),
            max_changed_world_z_BU=float(v2[changed_normals,2].max()),
            max_incident_triangle_world_z_BU=float(v2[incident_normals,2].max()),
            max_r1_rotation_deg=float(angles(n1,n2).max()),
            min_face_normal_dot=float(facing.min()),backfacing_corners=int((facing<=0).sum()),
            max_unit_error=float(nlen_error.max()))
    return dict(topology=top,sections=sections(v2,f),checks=checks,normal_check=nn,
        displacement_from_e02=d02,displacement_from_r1=d12,quad_bands=strips,
        channels_sha256={k:digest(r2[k].tobytes()) for k in sorted(r2)}),r2['ids']


def verify():
    tested=selftest()
    left,li=inspect('L')
    right,ri=inspect('R')
    require(not np.intersect1d(li,ri).size,'left and right patches overlap')
    source=read(BASE/'E02/qa/reopened.json')
    before=read(R1/'qa/reopened.json')
    accepted=read(R2/'qa/reopened.json')
    parent=read(R2/'team/06/reopen-body.json')
    proof=read(R2/'team/06/reopen-proof.json')
    model=read(R2/'records/model.json')
    joined=dict(
        approved_export_matches_model=accepted['pass_all'] and accepted['sha256']==model['sha256'],
        complete_xyz_record_matches=accepted['hashes']['xyz']==parent['vertex_sha256'],
        original_counts_and_indices=source['counts']==before['counts']==accepted['counts'] and
            source['hashes']['triangles']==before['hashes']['triangles']==accepted['hashes']['triangles']==parent['face_sha256']
            and source['hashes']['corner_indices']==before['corner_indices']==accepted['corner_indices'],
        local_hashes=all(item['channels_sha256']==proof[s]['readout_hashes'] for s,item in [('L',left),('R',right)]),
        stored_patch_embedding=parent['patch_embedding']['ok'] and parent['patch_embedding']['restored_xyz_hash_identical'],
        stored_closed_body=parent['ok'] and parent['face_components']==1 and parent['vertex_components']==1 and
            parent['euler']==2 and parent['boundary_edges']==0 and parent['all_intersections']==0)
    require(all(joined.values()),'body and local record mismatch')
    return dict(ok=True,selftest=tested,scope='由 E02、R1、R2 三组局部导出独立复算双侧几何。整身项目只核对既有轻量记录。',
        coordinate_system='世界 BU，自小腿切口向下按四边面边距编号，最上圈为 0。',
        input_model_record=model,records_only=joined,L=left,R=right,files_sha256=FILES,
        script_sha256=digest(Path(__file__).read_bytes()))


if __name__=='__main__':
    report=verify()
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    for s in 'LR':
        r=report[s]
        print(s,r['topology'],r['normal_check'])
        print(s,r['displacement_from_e02'],r['displacement_from_r1'])
        print(s,r['checks'],r['sections']['all_tested_heights'],r['sections']['critical_heights'])
    print('PASS',report['records_only'])
