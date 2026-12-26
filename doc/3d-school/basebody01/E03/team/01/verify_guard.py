"""Non-Blender negative controls and consistency checks."""
import json
from math import sin,cos
from pathlib import Path
import proportion_guard as g
from build_baseline import build

assert build()==g.B
p=g.REF
rest=g.compare_points(p,True)
assert rest['ok']
def rotate(v):
    x,y,z=v
    return [x*cos(.54)-y*sin(.54)+.05,x*sin(.54)+y*cos(.54),z-.018]
pose={k:rotate(v) for k,v in p.items()}
assert g.compare_points(pose)['ok'] and not g.compare_points(pose,True)['ok']
mirrored={k:[p[k[:-1]+'L'][0],-p[k[:-1]+'L'][1],p[k[:-1]+'L'][2]]
          if k.endswith('.R') else v for k,v in p.items()}
wrong=g.compare_points(mirrored)
assert not wrong['ok']
assert all(abs(wrong['segment_delta_BU'][k+'.R'])>g.EPS for k in ('forearm','shin'))
bad={**p,'head':[float('nan'),0,0]}
assert not g.compare_points(bad)['ok']
assert not g.compare_points({})['ok']
assert not g.compare_points({**p,'elbow.L':[0.,0.,0.]})['ok']
report={'scope':'N01 定位表和合成扰动测试。没有加载 Blender。','input':rest,'rotated_translated':g.compare_points(pose),
 'mirrored_R':wrong,'rejects_invalid_missing_dislocated':True}
before=g.HERE.parent.parent/'records/before.sha256'
if before.exists():
    sha=[x.split()[0] for x in before.read_text().splitlines() if x]
    expected=list(g.B['model_hashes_as_recorded'].values())+[g.B['inputs_sha256'][k] for k in ['E02-neck/records/joints.json','CURRENT.json']]
    assert sorted(sha)==sorted(expected)
    report['matches_owner_preflight_records']=True
(g.HERE/'guard_test.json').write_text(json.dumps(report,ensure_ascii=False,indent=1)+'\n')
print('Rest, rigid motion, mirror rejection, invalid, missing, displaced tests passed.')
