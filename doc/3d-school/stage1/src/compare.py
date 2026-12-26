"""Compare frozen 1A–C geometry with the corresponding sections of the reopened 1D."""
from pathlib import Path
from hashlib import sha256
import json
d=Path(__file__).resolve().parents[1]
def digest(p):return sha256(p.read_bytes()).hexdigest()
def sections(base):
    raw=(d/'work/root'/(base+'.tri')).read_bytes()
    start=0;out={}
    for name,rec in json.loads((d/'work/root'/(base+'.json')).read_text()).items():
        end=start+rec['tri']*23*4
        out[name]=(rec['part'],sha256(raw[start:end]).hexdigest())
        start=end
    assert start==len(raw)
    return out
full=sections('final')
report={'sha256':digest(d/'Megumin_School_Outfit_S1.blend'),'versions':{},
        'comparison':'Byte comparison by object of evaluated triangles, per-corner normals, base color and preview shading coefficients.'}
for name,parts in [('1A_Head',['face']),('1B_Hair',['face','hair','hat']),('1C_Silhouette',['face','hair','body','boots','uniform'])]:
    sub=sections(name)
    expected={obj:info for obj,info in full.items() if info[0] in parts}
    assert sub==expected,name
    report['versions'][name]=dict(parts=parts,matches=True,objects=len(sub),sha256=digest(d/'versions'/(name+'.blend')))
print([(k,v['objects']) for k,v in report['versions'].items()])
(d/'review/versions.json').write_text(json.dumps(report,indent=2))
