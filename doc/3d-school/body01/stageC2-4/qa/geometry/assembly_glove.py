"""Check both G02 glove surfaces after their recorded world transforms and float32 rounding."""
from inspect_surfaces import *
def run():
    table=ROOT/'records/assembly.json'
    src=ROOT/'records/glove.npz'
    setup=json.loads(table.read_text())
    check=sha(table)
    h=sha(src)
    assert h==setup['glove_sha256']
    glove=load_glove(src)
    out=dict(assembly=check,glove=h)
    for s in ('R','L'):
        m=np.array(setup['transform'][s]['glove'])
        item=glove.placed(s,m)
        r=shell_check(item)
        sign=1 if s=='R' else -1
        assert np.linalg.det(m[:3,:3])*sign>0 and r['signed_volume']*sign>0
        print(s,r['triangles'],r['zero_area'],r['duplicate_faces'],r['self']['abnormal_pairs'])
        out[s]=r
    assert h==sha(src) and check==sha(table)
    (D/('assembled_self_'+check[:10]+'.json')).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()

