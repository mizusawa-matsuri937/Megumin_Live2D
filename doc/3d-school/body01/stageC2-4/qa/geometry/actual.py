"""Use Blender's recorded object matrices with the original local vertices.
Rounding happens only at float32 surface coordinates; no edits to the scene or mesh files.
"""
from inspect_surfaces import *

def max_delta(p,q):
    assert p.shape==q.shape
    return max(float(np.linalg.norm(p[i:i+100000].astype(float)-q[i:i+100000],axis=1).max()) for i in range(0,len(p),100000))

def local_hand():
    h=Mesh(BODY/'stageC2-3b/model/H02-S.glb');assert h.sha==BASE_HASH
    T=np.eye(4);T[:3,3]=h.t[[0,2,1]]*[1,-1,1]
    return Object('H02-S',h.p[:,[0,2,1]]*[1,-1,1],h.f),T

def actual_body(path):
    body,_=load_body(path)
    c=Mesh(BODY/'stageC/compatible/C01_blender.glb')
    with np.load(path,allow_pickle=False) as a:
        v=a['verts'];seam=a['seam_local'];orig=a['seam_original']
    q=(v[:,[0,2,1]]*[1,1,-1]-c.t).astype('f')
    q[seam]=c.p[orig]
    world=np.vstack([c.p,q])+c.t.astype('f')
    world[:,[1,2]]=world[:,[2,1]]
    world[:,1]*=-1
    assert np.all(world[len(c.p)+seam]==world[orig])
    err=max_delta(body.p,world)
    body.p=world
    return body,err

def placed_check(engine,part,side,body):
    out={}
    near=cuts_near(body,part.p,.05)
    for zone,k in (('retained',0),('lining',1 if side=='R' else 2)):
        patch=near.subset(near.zone==k)
        assert patch is not None
        row=engine.collide(part,patch)
        assert row['min_gap_BU']<.05
        row['excluded_bbox_floor_BU']=.05
        out[zone]=row
        print(side,part.name,zone,row['min_gap_BU'],row['contact_pairs'],flush=True)
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--report',type=Path,default=ROOT/'records/assembly.json')
    ap.add_argument('--matrices-only',action='store_true')
    cfg=ap.parse_args()
    assert cfg.report.resolve().is_relative_to(ROOT)
    files=[cfg.report,ROOT/'fit/placement.json',ROOT/'cuff/body.npz',ROOT/'records/glove.npz']
    inputs={p.name:sha(p) for p in files}
    assembly=json.loads(cfg.report.read_text())
    assert assembly['body']['cuff']==inputs['body.npz'] and assembly['body']['C01']==C01_HASH
    if 'glove_sha256' in assembly:assert assembly['glove_sha256']==inputs['glove.npz']
    body,body_err=actual_body(files[2])
    hand,T=local_hand();glove=load_glove(files[3])
    out=dict(inputs=inputs,hand=BASE_HASH,body_vertex_change_bound_BU=body_err,blender_version=assembly['blender'],
             precision='Recorded hand matrix operates on H02-S local vertices before node translation. Glove matrix operates on its stored vertices. World points rounded to float32.')
    with Engine() as engine:
        for s,target in fit().items():
            A=assembly['transform'][s]
            C={k:np.array(A[k]) for k in ('hand','glove')}
            intended=dict(hand=target@T,glove=target)
            parts={}
            row={}
            for name,mesh in [('hand',hand),('glove',glove)]:
                M=C[name];task=intended[name]
                actual=mesh.placed(s,M)
                determinant=float(np.linalg.det(M[:3,:3]))
                assert (determinant>0)==(s=='R')
                row[name]=dict(determinant=determinant,axis_scales=np.linalg.svd(M[:3,:3],compute_uv=False).tolist(),
                      max_abs_matrix_difference=float(np.abs(M-task).max()),
                      max_vertex_shift_BU=max_delta(actual.p,mesh.placed(s,task).p))
                assert row[name]['max_abs_matrix_difference']<1e-6
                parts[name]=actual
            row['relative_after_unapplying_hand_node']=float(np.abs(C['hand']@np.linalg.inv(T)-C['glove']).max())
            print(s,row,flush=True)
            if not cfg.matrices_only:
                q=engine.collide(parts['hand'],parts['glove'])
                print(s,'skin_glove',q['min_gap_BU'],q['contact_pairs'],flush=True)
                row['skin_glove']=q
                for name,obj in parts.items():
                    row[name+'_sleeve']=placed_check(engine,obj,s,body)
            out[s]=row
            del parts
    assert inputs=={p.name:sha(p) for p in files}
    tag='matrices' if cfg.matrices_only else 'actual'
    path=D/(tag+'_'+inputs[cfg.report.name][:10]+'.json')
    path.write_text(json.dumps(out,indent=2)+'\n')
    print('Saved',path.name,flush=True)
if __name__=='__main__':main()

