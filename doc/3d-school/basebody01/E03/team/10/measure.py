"""Evaluate N01 local skinning and cage routes with the original project triangle kernel."""
import json, os, sys, tempfile, hashlib
from pathlib import Path
sys.dont_write_bytecode=True
from common import *
sys.path.insert(0,str(HERE.parents[2]/'E02-F01'/'team'/'09-geometry'))
import inspect_mesh as qa

def dot(a,b):
    return np.einsum('...j,...j->...',a,b)
def tri(v,f):
    a,b,c=v[f].transpose(1,0,2)
    return np.cross(b-a,c-a)
def closed_volume(v,f,ed,tip):
    # Close the two *local* cut loops by fan caps solely for numerical integration.
    g=v.mean(0)
    v=v-g
    total=dot(v[f[:,0]],tri(v,f)).sum()
    for e in [ed[tip],ed[~tip]]:
        c = v[e[:,0]].mean(0)
        total += dot(np.cross(v[e[:,1]],v[e[:,0]]),c).sum()
    return float(total/6)
def local_rotation(n,axis,angle):
    c=np.cos(angle)[:,None];s=np.sin(angle)[:,None]
    return n*c + np.cross(axis,n)*s + (dot(n,axis)[:,None]*axis)*(1-c)
def face_pairs(f,v):
    e=edges(f)
    i=np.lexsort(np.sort(e,axis=1).T)
    same=(e[i][:-1]==e[i][1:,::-1]).all(1)
    j,k=i[:-1][same]//3,i[1:][same]//3
    assert len(j)*2+len(boundary(f))==3*len(f)
    return j,k
def dihedral(n,adj):
    return np.rad2deg(np.arccos(np.clip(dot(n[adj[0]],n[adj[1]]),-1,1)))
def stats(a):
    return dict(zip(('min','p01','median','p95','p99','max'),[float(z) for z in np.quantile(a,[0,.01,.5,.95,.99,1])]))
def run(lib,part,mode):
    d=np.load(HERE/(part+'.npz'))
    raw=np.load(HERE/f'{part}_{mode}.npz')
    v,f,ids,faces=d['v'].astype(float),d['f'],d['ids'],d['faces']
    ed=boundary(f)
    a,b,c,x,t,r,z=frame(part)
    tip=((v[ed[:,0]]-b)@t)>0
    basevol=closed_volume(v,f,ed,tip)
    assert basevol>0
    e=np.unique(np.sort(edges(f),axis=1),axis=0)
    adj=face_pairs(f,v)
    baset=tri(v,f); n=unit(baset)
    basefold=dihedral(n,adj)
    tang,radial,_=span(part,v)
    # joint core for derivative metrics, fallback full patch for all extrema.
    center=.040 if part=='elbow' else .057
    core=np.abs(tang[e].mean(1))<=center
    baseedge=norm(v[e[:,0]]-v[e[:,1]])
    w=d['w_'+mode]
    info=json.loads((HERE/f'{part}_{mode}.json').read_text())
    info.update(base_volume_BU3=basevol,core_half_span_BU=center,weight_jump=stats(np.abs(w[e[:,0]]-w[e[:,1]])),cases={})
    for i,deg in enumerate(SAMPLES[part]):
        key='a'+str(deg) if i<len(SAMPLES[part])-1 else 'return'
        p=raw[key].astype(float)
        faceset=tri(p,f)
        normals=unit(faceset)
        ratio=norm(faceset)/norm(baset)
        stretch=norm(p[e[:,0]]-p[e[:,1]])/baseedge
        fold=dihedral(normals,adj)
        refw=w[f].mean(1)
        phi=np.deg2rad(deg)
        if mode=='A_LBS':
            local=np.arctan2(refw*np.sin(phi),1-refw+refw*np.cos(phi))
        else:
            local=2*np.arctan2(refw*np.sin(phi/2),1-refw+refw*np.cos(phi/2))
        ref=local_rotation(n,x,local)
        misalignment=np.rad2deg(np.arccos(np.clip(dot(ref,normals),-1,1)))
        volume=closed_volume(p,f,ed,tip)
        q=qa.scan(lib,raw[key],f,False)
        samples=q['locations'].get('cross',[])
        conflicts=[faces[x['faces']].tolist() for x in samples[:4] if 'faces' in x]
        predicted=b+local_rotation(v-b,x,np.full(len(v),phi))
        rigid=(np.abs(tang)>(.082 if part=='elbow' else .12))
        predicted[tang<0]=v[tang<0]
        residual=norm(p[rigid]-predicted[rigid])
        warnings=[k for k in q['issues'] if k not in {'expected_sphere_topology','boundary_edges'}]
        case=dict(angle=deg,volume_BU3=volume,signed_volume_pct=(volume/basevol-1)*100,area_ratio=stats(ratio),edge_ratio=stats(stretch),core_edge_ratio=stats(stretch[core]),dihedral_deg=stats(fold),absolute_dihedral_delta_deg=stats(np.abs(fold-basefold)),normal_to_local_frame_deg=stats(misalignment),normal_to_local_frame_over_90=int((misalignment>90).sum()),self_intersections=q['all_intersections'],strict_crossings=q['strict_crossings'],extra_vertex_contacts=q['shared_check']['extra_vertex_contacts'],extra_edge_overlaps=q['shared_check']['extra_edge_overlaps'],first_global_conflict_triangles=conflicts,zero_area=q['zero_area_faces'],multiple_face_edges=q['more_than_two_faces'],boundary=q['boundary_edges'],components=q['vertex_components'],kernel_issues_beyond_open_cut=warnings,rigid_end_deviation_BU=stats(residual),worst_stretch_global_edge=ids[e[np.argmax(stretch)]].tolist(),worst_compression_global_edge=ids[e[np.argmin(stretch)]].tolist(),worst_normal_global_triangle=int(faces[np.argmax(misalignment)]))
        if not deg:
            case['return_deviation_BU']=stats(norm(p-v))
            case['return_equals_evaluated_rest']=np.array_equal(raw['a0'],raw[key])
        if deg>=90:
            print(part,mode,deg,'x',q['all_intersections'],'vol%',round(case['signed_volume_pct'],2),'edge',np.round([stretch.min(),stretch.max()],2),'fold',round(fold.max(),2),'normal',round(misalignment.max(),2),'err',warnings,flush=True)
        info['cases'][key]=case
    return info
if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='kernel-',dir=HERE) as work:
        os.environ.update(TMPDIR=work,TMP=work,TEMP=work,CLANG_MODULE_CACHE_PATH=work+'/modules')
        qa.audit.QA=Path(work)
        with qa.audit.kernel() as lib:
            results={part:{m:run(lib,part,m) for m in ROUTES} for part in SAMPLES}
    out('routes.json',results)
