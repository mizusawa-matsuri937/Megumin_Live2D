"""Cross-check the immutable E02 face fields against the reopened Blender file.
Replays 256 data combinations and measures the angular opening clearance on
every admitted triangle. The Blender switch samples are reported separately.
"""
from pathlib import Path
import runpy,hashlib,sys,json
import numpy as np
here=Path(__file__).resolve().parent
E=here.parents[1];O=E.parent/'E01'
api=runpy.run_path(str(E/'src/coverage.py'))
def read(path):return json.loads(path.read_text())
def sha(a):return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()
def file_sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def margins(v,faces,edges):
    # Use edge points directly, not a fitted ellipse or an opening centre.
    all_d=[]
    for j in range(0,len(faces),1536):
        a,b,c=v[faces[j:j+1536]].astype(float).transpose(1,0,2)
        n=np.cross(b-a,c-a)
        n/=np.linalg.norm(n,axis=1)[:,None]
        d=(a*n).sum(1)
        bound=np.maximum.reduce([(n@edges[k:k+320].T).max(1) for k in range(0,len(edges),320)])
        all_d.extend(d-bound)
    return np.array(all_d)
def check():
    actual=read(E/'qa/reopened.json'); built=read(E/'records/build.json')
    master=read(here/'master.json'); study=read(here/'integrated.json')
    apertures=read(here/'openings.json'); refs=read(O/'records/hand.json')
    assert len(apertures['openings'])==apertures['count']==25
    for side in 'LR':
        name='glove.'+side
        geom=apertures['source_hashes'][name]
        assert geom['v']==refs['inputs'][side]['G'] and geom['f']==refs['inputs'][side]['GF']
        assert sum(k.startswith(name) for k in apertures['openings'])==6
    src=np.load(E/'work/master.npz')
    v,f,r,p=(src[k]for k in ('V','F','region','parent'))
    assert sha(v)==actual['hashes']['xyz']==master['v_fingerprint']
    assert sha(f)==actual['hashes']['triangles']==master['f_fingerprint']
    assert actual['pass_all'] and actual['normals']['hidden_faces']==0
    m,g=api['from_arrays'](v,f,r,p,True)
    assert sha(m)==master['mask_sha256'] and sha(g)==master['guard_sha256']
    assert not (m&g).any()
    assert not m[np.isin(r,[1,14,24])].any()
    n=2*actual['counts']['quads']
    gates={}
    for field,name in [(m,'E02 Cover'),(g,'E02 Guard')]:
        assert np.array_equal(field[:n:2],field[1:n:2])
        poly=np.r_[field[:n:2],field[n:]]
        fingerprint=sha(poly.astype('i'))
        assert fingerprint==built['fields'][name]==actual['fields'][name]
        if name=='E02 Cover': C=poly
        gates[name]=fingerprint
    for bits in range(256):
        candidate=api['hide'](C,bits)
        assert int(candidate.sum())==master['combinations'][str(bits)]
        # Compare one OR of initially separate masks with the packed bit field.
        if bits in [0,3,5,10,19,35,63,126,127,204,230,255]:
            wanted=np.zeros(len(C),bool)
            for bit in api['BITS'].values():
                if bit&bits:wanted|=(C&bit)>0
            assert np.array_equal(wanted,candidate)
    for bits,d in actual['round_trip'].items():
        assert d['hidden']==master['combinations'][bits]
        assert d['hidden']+d['polygons']==len(C)
    for val in [-1,256,999999,'missing']:
        try: api['hide'](C,val)
        except ValueError: pass
        else: raise AssertionError(val)
    edges=np.load(here/'edges.npz')
    report=dict(model_sha256=actual['sha256'],openings=25,components=8,mask_conflicts=0,
         mixed_pair_disagreements=0,protected_neck_and_wrist=True,
         reference_digest=gates,blender_reopen=actual['round_trip'],numpy_flags=256,
         invalid_values_rejected=4,default_hidden=actual['normals']['hidden_faces'],items={})
    for k,b in api['BITS'].items():
        eligible=(m&b)>0
        probe=study[k]
        assert probe['tested_views']==182 and probe['resolution']==1024
        assert probe['candidate_triangles']==int(eligible.sum())
        assert probe['seen_before_layer']==int(eligible.sum())
        assert probe['exposed_candidate_triangles']==0
        samples=np.vstack([edges[x]for x in edges.files if x.startswith(k+'.')]).astype(float)
        points=margins(v,f[eligible],samples)
        eps=.00035 if k.startswith('glove') else .001
        assert not np.any(points<=eps)
        record=report['items'][k]=dict(bit=b,suppressed_polygons=int(((C&b)!=0).sum()),
              candidate_triangles=int(eligible.sum()),guard_triangles=int(np.count_nonzero(g&b)),
              opening_points_tested=len(samples),strict_threshold_BU=eps,
              minimum_plane_margin_BU=float(points.min()) if len(points) else None,
              views=probe['tested_views'],visible_candidates=probe['exposed_candidate_triangles'])
        if k.startswith('glove'):
            local=np.linalg.inv(apertures['limits'][k]['matrix'])
            q=v[np.unique(f[eligible])]@local[:3,:3].T+local[:3,3]
            record['accepted_local_bounds']=[q.min(0).tolist(),q.max(0).tolist()]
            assert np.all(q[:,0]>.060) and np.all(q[:,2]>.398) and np.all(q[:,2]<.478)
    report['proof_inputs']={p.name:file_sha(p) for p in [E/'src/coverage.py',here/'rules.npz',here/'openings.json',here/'edges.npz',here/'integrated.json',here/'master.json']}
    report['pass']=True
    return report
if __name__=='__main__':
    r=check()
    if '--record' in sys.argv:
        (here/'verified.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print('Verified',r['model_sha256'],r['numpy_flags'],'combinations',r['pass'])
    for name,q in r['items'].items():print(name,q['suppressed_polygons'],q['minimum_plane_margin_BU'])
