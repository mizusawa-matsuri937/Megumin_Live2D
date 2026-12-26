"""Cross-check the removable foot meshes and the assembled E01 support study."""
from pathlib import Path
from collections import Counter
import json,hashlib,sys,numpy as np
HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
from feet import foot
from fit import foot_surface
def read(p):return json.loads(p.read_text())
d=read(HERE/'support.json')
summary={}
def record(k,q):
    summary[k]=bool(q)
    if not q:raise ValueError(k)
m=read(E/'qa/mesh/K.json')
for k in ('base','evaluated'):
    record(k+'_assembled_K',m[k]['ok'] and m[k]['boundary_edges']==m[k]['nonmanifold_edges']==0)
surfaces={}
for sign,side in ((1,'L'),(-1,'R')):
    V,F=foot(sign);A=np.array(V);F=np.array(F)
    record(side+'_foot_control',len(V)==1121 and F.shape==(1108,4))
    record(side+'_rim_planar',np.max(np.abs(A[:24,2]-.120))<1e-12)
    e=Counter(tuple(sorted((x[i-1],u))) for x in F for i,u in enumerate(x))
    record(side+'_single_24_edge_opening',max(e.values())==2 and
        set(k for k,v in e.items() if v==1)==set(tuple(sorted(((i-1)%24,i))) for i in range(24)))
    q=read(HERE/(side+'.json'))
    for k,b in q.items():
        record(side+'_'+k+'_standalone_open',b['nonmanifold_edges']==b['boundary_edges']==(24 if k=='control' else 96) and b['components']==1)
        record(side+'_'+k+'_standalone_checks',all(b[key]==0 for key in (
            'degenerate_faces','degenerate_triangles','backfacing_corner_normals','invalid_corner_normals',
            'inconsistent_winding_edges','opposed_tessellation','sharp_folds','overfull_edges',
            'self_intersections','duplicate_vertices','loose_vertices','loose_edges','boot_crossings')))
    r=d[side]
    for k in ['stand','boot_probe',*r['angle_comparison']]:
        probe=k if isinstance(k,dict) else r[k]
        tag=str(probe['pitch_deg']) if isinstance(k,dict) else k
        record(side+'_'+tag+'_no_contact',probe['outer_shell']['contacts']==probe['self_contact']['contacts']==0 and probe['outer_shell']['distance_BU']>0)
    record(side+'_rest_support_heel_and_ball',all(abs(r['stand']['supports'][k]['minz']-.018)<1e-7 for k in ('heel','ball')))
    record(side+'_space',r['stand']['front_ray']['forward_clearance_BU']>0 and r['stand']['toe_to_boot']['distance_BU']>0)
    p=Path(sys.argv[1]) if len(sys.argv)>1 else E/'work'/d['surface']
    if p.is_file():
        pts,faces=foot_surface(p,sign)
        surfaces[side]=dict(xyz_f64=hashlib.sha256(pts.tobytes()).hexdigest(),tri_i32=hashlib.sha256(faces.tobytes()).hexdigest())
record('plate', (HERE/'support.png').stat().st_size>8192)
out=dict(checks=summary,passed=sum(summary.values()),total=len(summary),region_hashes=surfaces,
    source_sha256=hashlib.sha256((E/'src/feet.py').read_bytes()).hexdigest(),
    assembled_K=hashlib.sha256((E/'qa/mesh/K.json').read_bytes()).hexdigest())
(HERE/'proof.json').write_text(json.dumps(out,indent=2)+'\n')
print(out['passed'],out['total'])
