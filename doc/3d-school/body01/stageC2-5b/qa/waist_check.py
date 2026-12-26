"""Read-only C25b waist verification in Blender XYZ. Output stays in this QA folder."""
from pathlib import Path
import sys,os,hashlib,json,argparse
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
STAGE=D.parent
BODY=STAGE.parent
PREV=BODY/'stageC2-5'
QA=PREV/'qa/mesh'
sys.path.insert(0,str(QA))
import geometry_check as cg
from geometry_check import Object,Engine,sha,adaptive,exact,shell_check,flat_filter,cuts_near
from boundary import establish
from diagram import cut,paths
from sections import ray
# Reuse the earlier routines while keeping all compiler scratch in this folder.
cg.D=exact.D=D
cg.STAGE=STAGE
HOST=Path(os.environ.get('C25B_TMP','/private/tmp/meg-c25b.iFsuDe'))/'host.npz'
BASELINE=json.loads((QA/'reopened_c34ae5bb6419.json').read_text())
PIECES=json.loads((QA/'p5_c7b042e3399a.json').read_text())

def digest(a):
    return hashlib.sha256(memoryview(a).cast('B')).hexdigest()

def host(local=False):
    with np.load(HOST,allow_pickle=False) as h:
        p=h['local' if local else 'verts'];f=h['faces'];t=h['translation'];z=h['zone']
    assert digest(p)==BASELINE['stored_local_xyz_f32_sha256' if local else 'world_xyz_f32_sha256']
    assert digest(f)==BASELINE['triangles_i32_sha256']
    assert np.array_equal(t,np.array(BASELINE['matrix_world'])[:3,3])
    return Object('carrier',p,f,zone=z),t

def edge_map(tris,remap):
    # Compare geometric boundaries, including points split at UV seams.
    q=remap[tris].astype(np.int64)
    a=q.ravel();b=np.roll(q,-1,axis=1).ravel()
    assert not np.any(a==b)
    key=np.minimum(a,b)<<32|np.maximum(a,b)
    ix=np.argsort(key);key=key[ix]
    starts=np.flatnonzero(np.r_[True,key[1:]!=key[:-1]])
    size=np.diff(np.r_[starts,len(key)])
    assert size.max()==2
    i=starts[size==2];l,r=ix[i],ix[i+1]
    assert np.array_equal(a[l],b[r]) and np.array_equal(b[l],a[r])
    sel=ix[starts[size==1]]
    return np.column_stack([a[sel],b[sel]])

def assembled(path,local=False):
    old,t=host(local)
    p=old.p;f=old.f
    with np.load(path,allow_pickle=False) as a:
        rem=a['removed'];q=a['verts'];nf=a['faces'];seam=a['seam_local'];orig=a['seam_original']
        z=a['zone'];uv=a['uv']
    assert rem.ndim==1 and rem.min()>=0 and rem.max()<len(f) and len(np.unique(rem))==len(rem)
    assert q.dtype==np.float32 and q.shape[1:]==(3,) and uv.shape==(len(nf),3,2)
    assert z.shape==(len(nf),) and set(np.unique(z))<={0,1}
    assert np.isfinite(uv).all()
    kept=np.ones(len(f),bool);kept[rem]=False
    assert len(seam)==len(np.unique(seam)) and orig.shape==seam.shape
    ref=p[orig]+t if local else p[orig]
    delta=float(np.max(np.abs(q[seam]-ref)))
    assert delta==0,('seam coordinate mismatch',delta)
    ql=q-t
    seam_local_error=float(abs(ql[seam]-(p[orig] if local else p[orig]-t)).max())
    moved=ql if local else ql+t
    # Always use the original seam index. Preserve coincident UV splits on the C25 side.
    retained=np.zeros(len(p),bool);retained[f[kept].ravel()]=True
    missing=~retained[orig]
    if missing.any():
        h=p+t if local else p
        valid=np.flatnonzero(retained&(h[:,2]>.65)&(h[:,2]<.71))
        keys={tuple(row):int(n) for row,n in zip(h[valid],valid)}
        orig[missing]=[keys[tuple(pt)] for pt in h[orig[missing]]]
    assert retained[orig].all()
    add=np.ones(len(q),bool);add[seam]=False
    lookup=add.cumsum(dtype=np.int32)-1+len(p)
    lookup[seam]=orig
    vertices=np.vstack([p,moved[add]])
    faces=np.vstack([f[kept],lookup[nf]])
    label=np.r_[np.flatnonzero(kept).astype('i4'),np.arange(len(nf),dtype='i4')]
    zones=np.r_[old.zone[kept],10+z]
    out=Object('carrier',vertices,faces,ids=label,zone=zones)
    touch=np.unique(np.r_[f[rem].ravel(),lookup[nf].ravel()])
    pts,remap=np.unique(vertices[touch],axis=0,return_inverse=True)
    lut=np.full(len(vertices),-1,'i4');lut[touch]=remap.ravel()
    a,b,c=p[f[rem].T].astype(float)
    was_flat=(np.cross(b-a,c-a)==0).all(1)
    boundary_a=edge_map(f[rem[~was_flat]],lut)
    boundary_b=edge_map(lookup[nf],lut)
    assert np.array_equal(boundary_a,boundary_b),('patch boundary differs',boundary_a.shape,boundary_b.shape)
    assert np.array_equal(np.unique(lut[orig]),np.unique(boundary_b))
    info=dict(reassigned_seam_ids=int(missing.sum()),removed=len(rem),removed_degenerate_host_ids=np.sort(rem[was_flat]).tolist(),added=len(nf),vertices_added=int(add.sum()),seam_local=len(seam),
              seam_exact_world_max=delta,seam_local_rounding_before_snap=seam_local_error,
              exact_oriented_boundary_matches=len(boundary_a),world_patch_reconstruction_max_error=float(abs((ql+t)-q).max()),
              body_triangles=len(faces),bounds_xyz_patch=[q.min(0).tolist(),q.max(0).tolist()],
              id_convention='Zone 0..4: C25 host face ID. Zone 10/11: patch face ID for lapel/shirt.')
    out=lean(out)
    info.update(body_vertices=len(out.p),actual_xyz_sha256=digest(out.p),triangles_sha256=digest(out.f))
    return out, info

def load_parts(paths):
    comp={};meta={}
    for raw in paths:
        path=Path(raw).resolve()
        h=sha(path);name=path.stem
        assert name not in comp and name not in ('carrier','blade')
        comp.update(cg.load_npz(path,name))
        assert h==sha(path)
        meta[str(path.relative_to(STAGE))]=h
    return comp,meta

def tie():
    rec=PIECES['inputs']['blade'];path=PREV/rec['file']
    assert sha(path)==rec['sha256']
    with np.load(path,allow_pickle=False) as a:return Object('blade',a['verts'],a['faces'],zone=a['zone'])

def piece_bounds(parts):
    if not parts:return {}
    low=np.min([x.p.min(0) for x in parts.values()],axis=0).astype(float)
    high=np.max([x.p.max(0) for x in parts.values()],axis=0).astype(float)
    gaps={}
    for k,v in PIECES['self_checks'].items():
        a,b=np.array(v['bounds_xyz'])
        gaps[k]=float(np.linalg.norm(np.maximum(0,np.maximum(a-high,low-b))))
    return gaps

def lean(obj):
    pts=np.zeros(len(obj.p),dtype=bool);pts[obj.f.ravel()]=True
    if pts.all():return obj
    lut=np.cumsum(pts,dtype=np.int32)-1
    return Object(obj.name,obj.p[pts],lut[obj.f],obj.ids,obj.zone)

def inspect_body(obj,e,local=False):
    rep=adaptive.checked_shell(e,exact,lean(obj),shell_check)
    s=rep['self']
    def flat_indices(m):
        ids=[]
        for k in range(0,len(m.f),100000):
            a,b,c=m.p[m.f[k:k+100000].T].astype(float)
            ids.extend((k+np.flatnonzero((np.cross(b-a,c-a)==0).all(1))).tolist())
        return ids
    q=np.array(flat_indices(obj),int)
    src,_=host(local)
    old_flat=np.array(flat_indices(src),int)
    assert len(old_flat)==96
    rep['original_degenerates_retained']=np.sort(obj.ids[q][obj.zone[q]<10]).tolist()
    rep['new_body_degenerates']=[obj.ident(i) for i in q if obj.zone[i]>=10 or obj.ids[i] not in old_flat]
    rep['old_degenerates_removed']=np.setdiff1d(old_flat,obj.ids[q][obj.zone[q]<10]).tolist()
    print('Body',rep['triangles'],'flat',rep['zero_area'],'topology',rep['topology'],'abnormal',s['abnormal_pairs'],flush=True)
    pairs=sorted(sorted(i['face'] for i in pair['source_faces']) for block in s['examples'].values() for pair in block['largest_bbox_pairs'])
    expected=sorted(sorted(pair['face_ids']) for block in BASELINE['local' if local else 'world_float32']['self']['examples'].values() for pair in block['largest_bbox_pairs'])
    rep['all_abnormal_pairs_match_host']=bool(pairs==expected and len(pairs)==s['abnormal_pairs']==4)
    if not rep['all_abnormal_pairs_match_host']:print(s['examples'],flush=True)
    return rep

def pair(e,a,b):
    row=e.collide(a,b)
    print(a.name,b.name,'min',row['min_gap_BU'],'contact',row['touch'],row['coplanar_overlap'],row['crossings'],row.get('examples',[])[:1],flush=True)
    return row

def analyze_body_parts(obj,parts,e):
    margin=.030
    near=cuts_near(obj,np.vstack([m.p for m in parts.values()]),margin)
    assert near is not None
    report={}
    for name,g in parts.items():
        v=flat_filter(g)
        row=pair(e,near,v)
        if row['min_gap_BU']>=margin:row=pair(e,flat_filter(obj),v)
        else:row['omitted_face_distance_lower_bound_BU']=margin
        report[name]=row
    return report

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--patch',type=Path)
    ap.add_argument('--full',action='store_true')
    ap.add_argument('--local',action='store_true')
    ap.add_argument('--no-pairs',action='store_true')
    ap.add_argument('--no-self',action='store_true')
    ap.add_argument('--tag',default='check')
    ap.add_argument('parts',nargs='*',type=Path)
    a=ap.parse_args()
    assert a.tag.replace('_','').isalnum()
    assert not a.local or a.full and not a.parts
    assert a.parts or a.patch
    parts,inputs=load_parts(a.parts)
    info=dict(inputs=inputs,C25_blend=BASELINE['sha256'],space='stored local' if a.local else 'world float32')
    if a.patch:
        path=a.patch.resolve()
        inputs[str(path.relative_to(STAGE))]=sha(path)
        obj,report=assembled(path,a.local)
        info['join']=report;print('Join',report,flush=True)
    with Engine() as e:
        if a.patch and a.full:info['body_self']=inspect_body(obj,e,a.local)
        if parts:
            if a.patch:info['body_vs_parts']=analyze_body_parts(obj,parts,e)
            info.update(cg.run(parts,e,not a.no_self,not a.no_pairs))
            info['old_accessories_AABB_min_gap_BU']=piece_bounds(parts)
            if not a.no_pairs:info['blade_vs_parts']=[pair(e,tie(),flat_filter(g)) for g in parts.values()]
        if a.patch and not a.local:
            info['body_vs_blade']=analyze_body_parts(obj,{'blade':tie()},e)['blade']
            info['patch_vs_old_accessories_AABB_min_gap_BU']=piece_bounds({'patch':cg.load_npz(a.patch,'patch')['patch']})
    assert all(sha(STAGE/k)==h for k,h in inputs.items())
    code=hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest()[:12]
    dst=D/(a.tag+'_'+code+'.json')
    dst.write_text(json.dumps(info,indent=2,ensure_ascii=False)+'\n')
    print('Saved',dst.name)
if __name__=='__main__':main()

