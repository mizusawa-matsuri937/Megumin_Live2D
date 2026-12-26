"""Run exact self tests on local and translated points read from the saved P5 .blend."""
from carrier import *

def read(p):return json.loads(Path(p).read_text())
def digest(x):return hashlib.sha256(memoryview(x).cast('B')).hexdigest()
def witness(s):
    return sorted(sorted(pair['face_ids']) for entry in s['self']['examples'].values() for pair in entry['largest_bbox_pairs'])
def compare(q,ref):
    # JSON object keys are strings, including the integer edge multiplicities.
    q=json.loads(json.dumps(q))
    return (witness(q)==witness(ref)
        and q['self']['counts_by_number_of_shared_xyz_0_1_2']==ref['self']['counts_by_number_of_shared_xyz_0_1_2']
        and q['self']['abnormal_pairs']==ref['self']['abnormal_pairs']
        and q['zero_area']==ref['zero_area'] and q['topology']==ref['topology']
        and q['duplicate_faces']==ref['duplicate_faces'])
def run_checks(path):
    spec=read(STAGE/'records/reopened.json')
    blend=STAGE/'model'/spec['file']
    assert sha(blend)==spec['sha256']
    with np.load(path,allow_pickle=False) as a:
        local,faces,mat,starts=a['verts'],a['faces'],a['transform'],list(map(int,a['starts']))
        objname=str(a['name']);ver=str(a['version'])
    assert np.array_equal(mat[:3,:3],np.eye(3))
    assert ver==spec['blender'] and local.dtype==np.float32
    tr=mat[:3,3]
    world=local+tr
    rnd=world.astype(float)-(local.astype(float)+tr)
    rep=dict(file=spec['file'],sha256=spec['sha256'],blender=ver,object=objname,
        stored_local_xyz_f32_sha256=digest(local),triangles_i32_sha256=digest(faces),world_xyz_f32_sha256=digest(world),
        matrix_world=mat.tolist(),starts=starts,world_addition_rounded_vertices=int((rnd!=0).any(1).sum()),
        world_addition_rounding_max=float(abs(rnd).max()),source_difference={})
    del rnd
    old=read(D/'carrier_9d96df681bd3.json');ref=old['self_check']
    sources,meta=assemble()
    assert meta['inputs']==old['inputs']
    rep['reference_files']=meta['inputs']
    assert faces.shape==sources.f.shape
    # Compare at every triangle corner, retaining the source face and region ordering.
    for label,start,stop in zip(['C01','lining','core','bridge'],starts,starts[1:]+[len(faces)]):
        delta=0.;refmax=0.;n=0;nv=0; l2=0.
        touched=np.zeros(len(local),bool)
        for i in range(start,stop,100000):
            k=min(stop,i+100000);r=faces[i:k]
            expect=sources.p[sources.f[i:k]]
            err=world[r].astype(float)-expect
            precise=local[r].astype(float)+tr-expect
            delta=max(delta,float(abs(err).max()));refmax=max(refmax,float(abs(precise).max()))
            l2=max(l2,float(np.linalg.norm(precise,axis=2).max()))
            affected=(err!=0).any(2); touched[r[affected]]=True
            n+=int(affected.sum())
        rep['source_difference'][label]=dict(triangles=stop-start,changed_corners=n,changed_vertices=int(touched.sum()),
            f32_world_max_axis_BU=delta,local_plus_translation_max_axis_BU=refmax,local_plus_translation_max_l2_BU=l2)
    print(rep['source_difference'],flush=True)
    ids,zones=sources.ids,sources.zone
    del sources
    with Engine() as engine:
        for name,points in [('local',local),('world_float32',world)]:
            obj=Object('carrier',points,faces,ids,zones)
            print('Starting',name,flush=True)
            q=adaptive.checked_shell(engine,exact,obj,shell_check)
            rep[name]=q
            identical=compare(q,ref)
            rep[name+'_same_topology_anomalies_as_source']=identical
            print(name,'abnormal',q['self']['abnormal_pairs'],'same topology and witnesses',identical,flush=True)
        prev=read(D/'carrier_713a01a63fa2.json')
        parts,files=add_parts([BODY/k for k in prev['inputs'] if k not in meta['inputs']])
        assert all(prev['inputs'][k]==h for k,h in files.items())
        rep['accessory_files']=files
        assert len(parts)==12
        margin=.04
        near=cuts_near(obj,np.vstack([m.p for m in parts.values()]),margin)
        rep['world_float32_vs_parts']={}
        for name,g in parts.items():
            row=engine.collide(near,g)
            assert row['min_gap_BU']<margin
            row.update(omitted_faces_lower_bound_BU=margin,change_vs_source_BU=row['min_gap_BU']-prev['parts'][name]['min_gap_BU'])
            rep['world_float32_vs_parts'][name]=row
            print(name,'contacts',row['contact_pairs'],'gap',row['min_gap_BU'],'delta',row['change_vs_source_BU'],flush=True)
    assert sha(blend)==spec['sha256']
    target=D/('reopened_'+spec['sha256'][:12]+'.json')
    target.write_text(json.dumps(rep,ensure_ascii=False,indent=2)+'\n')
    print('Saved',target.name)
if __name__=='__main__':run_checks(sys.argv[1])
