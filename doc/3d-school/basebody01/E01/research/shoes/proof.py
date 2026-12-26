"""Validate topology type, all object pairs and contact plane from saved arrays."""
from pathlib import Path
import hashlib,json,numpy as np
from PIL import Image
D=Path(__file__).resolve().parent
shapes=json.loads((D/'parts.json').read_text())
contacts=json.loads((D/'contacts.json').read_text())
qa=json.loads((D/'quality.json').read_text())
meshes=np.load(D/'testmesh.npz')
issues=[];warnings=[]
measure={}
def check(k,ok):
    if not ok:issues.append(k)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
for n,q in qa.items():
    wanted=0 if 'Ankle' in n else 2
    for tag,d in q.items():
        check(n+' '+tag+' boundary group',d['components']==1 and d['euler']==wanted)
        check(n+' '+tag+' topology',d['faces']==d['quads'] and d['signed_volume_BU3']>0 and d['nonmanifold_edges']==d['boundary_edges']==d['overfull_edges']==d['inconsistent_winding_edges']==0)
        check(n+' '+tag+' normals',d['backfacing_corner_normals']==d['invalid_corner_normals']==0)
        check(n+' '+tag+' geometry',d['degenerate_faces']==d['opposed_tessellation']==d['self_intersections']==0)
        check(n+' '+tag+' additional',not d['issues'] if wanted==2 else d['issues']==['unexpected_euler'])
        if d['warnings']:
            warnings.append(dict(part=n,mesh=tag,warnings=d['warnings'],sharp_edges=d['sharp_folds'],angle_deg=d['max_adjacent_angle_deg']))
for s in ('L','R'):
    keys=[k for k in shapes if k.startswith(s+'_')]
    last=next(k for k in keys if 'Last' in k)
    sock=next(k for k in keys if 'Ankle' in k)
    v,f=meshes[last+'_v'],meshes[last+'_f']
    floor=v[f[v[f,2].max(1)<1e-8]]
    areas=.5*np.linalg.norm(np.cross(floor[:,1]-floor[:,0],floor[:,2]-floor[:,0]),axis=1)
    check(s+' ground',len(floor)>0 and v[:,2].min()==0)
    check(s+' heel and forefoot',np.any(floor[:,:,0].max(1)<.025) and np.any(floor[:,:,0].min(1)>.055))
    allshoe=np.concatenate([meshes[k+'_v'] for k in keys if k!=sock])
    measure[s]=dict(ground_triangles=len(floor),ground_area_BU2=float(areas.sum()),shoe_extents_BU=np.ptp(allshoe,axis=0).tolist(),
                    ankle_sleeve_Z=[min(meshes[sock+'_v'][:,2]),max(meshes[sock+'_v'][:,2])],
                    sock_to_skin=contacts[sock+'/K']['distance_BU'],insole_to_skin=contacts[last+'/K']['distance_BU'],
                    shoe_to_sock=contacts[sock+'/'+last]['distance_BU'])
check('object pair count',len(contacts)==152)
check('contacts',sum(v['contacts'] for v in contacts.values())==0)
check('parts',len(qa)==16)
png={}
for key in ('front','iso','detail','top','outer','rear','sole'):
    path=D/(key+'.png')
    with Image.open(path) as img:
        check(key+' size', img.size==(1040,920))
        img.verify()
    png[key]=digest(path)
out=dict(issues=issues,warnings=warnings,leg_crop='Evaluated K, all triangles intersecting Z<.240 BU retained. Geometry untouched.',
         topology='Each ankle sleeve is a closed annulus, Euler 0. All 14 remaining regular solids have Euler 2.',
         controls_quads=sum(q['base']['faces'] for q in qa.values()),triangles=sum(q['sub']['triangles'] for q in qa.values()),
         pair_count=len(contacts),placed=measure,stage_images=png,source=digest(D.parents[1]/'src/shoes.py'),
         body_crop_sha256=hashlib.sha256(meshes['K_v'].tobytes()+meshes['K_f'].tobytes()).hexdigest())
(D/'proof.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='stage_images'},ensure_ascii=False,indent=2))
assert not issues
