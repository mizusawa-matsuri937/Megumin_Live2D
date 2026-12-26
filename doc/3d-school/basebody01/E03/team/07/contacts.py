"""Restricted non-adjacent self and pairwise triangle tests for the torso study."""
import os, sys, tempfile
import hashlib
from test_spine import P,B,W,load,w_for,TESTS,SAMPLES,METHODS,deform,fk,save,np
sys.dont_write_bytecode = True
sys.path.insert(0,str(B/'E01'/'src'))
import hair_check as hc


def run(Mesh):
    tags=('spine','shirt_eval','shorts_eval')
    meshes={k:load(k) for k in tags}
    kernel=hc.A02/'collision'/'tri.cpp'
    results={'kernel':'assembly02/research/collision/tri.cpp','sha256':hashlib.sha256(kernel.read_bytes()).hexdigest(),
             'local_scope':'Torso skin region 2/3/4. Extracted evaluated shirt and shorts, triangles fully inside .635 < rest Z < .803, abs(rest Y) < .098. Same z-based skin field on all layers. Self excludes shared vertices. No modifiers re-evaluated after deformation.',
             'parts':{k:{'vertices':len(m['v']),'triangles':len(m['f']),'sha256':hashlib.sha256((W/(k+'.npz')).read_bytes()).hexdigest()}for k,m in meshes.items()},
             'samples':SAMPLES,'tests':TESTS,'cases':{}}
    print(results['parts'],flush=True)
    for key in METHODS:
        w={k:w_for(m['v'],key) for k,m in meshes.items()}
        res=results['cases'][key]={}
        cache={}
        for name,angles in TESTS.items():
            if key!='C' and name not in ('pitch30','sideL20','turnL30','combo'):
                continue
            res[name]=[]
            for t in SAMPLES:
                pose_key=tuple(np.array(angles)*t)
                if pose_key not in cache:
                    pose=fk(pose_key)
                    geom={k:Mesh(deform(m['v'],w[k],pose,key)[0],m['f'])for k,m in meshes.items()}
                    checks=cache[pose_key]={}
                    for i,x in enumerate(tags):
                        for y in tags[i:]:
                            self_test=x==y
                            q=geom[x].check(geom[y],ignore_shared=self_test,overlap_only=self_test)
                            if 'face_ids' in q:
                                q['global_tri']=[int(meshes[k]['faces'][j]) for k,j in zip((x,y),q.pop('face_ids'))]
                            checks[x+'_'+y]=q
                res[name].append(cache[pose_key])
        print(key,len(cache),'unique',flush=True)
        for pair in next(iter(cache.values())):
            print(pair,'max contacts',max(r[pair]['contacts'] for r in cache.values()),'min distance',
                min(r[pair].get('distance_BU',float('inf')) for r in cache.values()),flush=True)
    save('contacts.json',results)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=P,prefix='kernel-') as tmp:
        tempfile.tempdir=tmp
        os.environ.update(TMPDIR=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
        run(hc._geom().Mesh)
