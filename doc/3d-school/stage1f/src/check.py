"""Read-only delivery verification. Run with python3 -B src/check.py."""
from pathlib import Path
import hashlib,json,re,sys

D=Path(__file__).resolve().parents[1]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(name):
    return json.loads((D/name).read_text())

def verify_manifest(folder):
    lines=(folder/'SHA256SUMS').read_text().splitlines()
    for line in lines:
        expected,item=line.split('  ',1)
        assert sha(folder/item)==expected,item
    return len(lines)

def verify():
    print('1F manifest:',verify_manifest(D))
    old=read('review/preservation.json')['inventory']
    for name,item in old.items():
        folder=D.parent/name
        if item['manifest_sha256']:
            assert sha(folder/'SHA256SUMS')==item['manifest_sha256']
            print(name,'original manifest:',verify_manifest(folder))
        rows=sorted((sha(file)+'  ../'+name+'/'+file.relative_to(folder).as_posix()+'\n').encode()
                    for file in folder.rglob('*') if file.is_file())
        assert item['before']==item['after'] and item['identical']
        if hashlib.sha256(b''.join(rows)).hexdigest()!=item['before']:
            raise RuntimeError('Original directory changed since capture, including possible Finder metadata: '+name)
        print(name,'all recorded files:',len(rows))
    audit=read('review/integrity.json')
    obs=read('review/visibility.json')
    view=read('review/viewer.json')
    assert view['html_sha256']==sha(D/'School_1F.html')
    assert not view['errors'] and not view['external_requests']
    assert sum(map(len,view['poses'].values()))==30 and len(view['interaction'])==14
    assert audit['protected']['exact_match'] and audit['protected']['count']==66
    frames=[]
    for idx,version in enumerate(('1E','1F')):
        model=audit[version]
        report=read('proof/native/'+version+'/cameras.json')
        root=D if idx else D.parent/'stage1e'
        assert sha(root/model['blend'])==report['sha256']==model['blend_sha256']
        assert report['script_sha256']==sha(D/'src/photos.py')
        assert model['exact_reopen'] and not model['topology']['issues']
        assert len(model['cameras_match_stage0'])==7 and not any(model['static'].values())
        assert model['tri_sha256']==view['mesh_sha256'][idx]==obs[version]['source']['tri_sha256']
        assert len(obs['samples'][version])==obs['sampling']['poses_per_model']==247
        data=report['views']
        assert len(data)==30
        for frame,item in data.items():
            assert sha(D/'proof/native'/version/(frame+'.png'))==item.pop('sha256')
            assert item['type']=='ORTHO'
        frames.append(data)
    assert frames[0]==frames[1]
    f=obs['1F']['summary']
    assert f['head']['last_positive_yaw_with_far_iris_deg']==68
    assert f['head']['level_views']['90']['iris_L']['width_mm']<8
    for pitch in ('15','20'):
        for yaw in ('0','45'):
            assert min(f['vertical_eye_to_hat_gap_mm'][pitch][yaw].values())>0
            assert all(v==100 for v in f['iris_retained_percent'][pitch][yaw].values())
    assert not any(f[mode]['oral_interior_visible'] for mode in ('bare','head','hat'))
    geom=audit['1F']['geometry']
    assert not geom['hat_vs_hair'] and not geom['hat_vs_head_crossings']
    x,y,z=geom['hat']['apex_to_tip_xyz_mm']
    assert x<0<y and z<0
    for md in (D/'README.md',D/'src/README.md'):
        for link in re.findall(r'\]\(([^)#]+)\)',md.read_text()):
            assert (md.parent/link).exists(),link
    if '--streams' in sys.argv:
        from studio import read as load_mesh,R
        for label,stem in [('1E','base'),('1F','final')]:
            assert sha(R/(stem+'.tri'))==audit[label]['tri_sha256']
            assert sha(R/(stem+'.json'))==audit[label]['index_sha256']
        isolated=load_mesh('skullF')
        full=load_mesh('final')
        assert len(isolated)==9
        assert all(full[key][1].tobytes()==data.tobytes() for key,(group,data) in isolated.items())
        assert hashlib.sha256(b''.join(v.tobytes() for g,v in isolated.values())).hexdigest()==read('review/skull.json')['mesh_sha256']
        print('Verified 9 isolated skull meshes against the full assembly.')
    print('PASS: 30 matched camera pairs, 60 stills, 247 sampled poses per version, protected outfit, mesh hashes, offline viewer and local links.')
if __name__=='__main__':verify()
