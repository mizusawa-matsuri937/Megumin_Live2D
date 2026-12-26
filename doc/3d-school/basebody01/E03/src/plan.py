from pathlib import Path
import json
P=Path(__file__).resolve().parents[1]
src=(P/'src/tripo_render.py').read_text()
exec(src[src.index('def sample'):src.index("if __name__")])
jobs=[]
for i in [9,1,14,6,5,18,0,19,2,3,4,7,8,10,11,12,13,15,16,17]:
 cams=['front','r45','l90']
 if i==0:cams=['front','r45','r90','r135','back','l135','l90','l45','above','below']
 if i in (6,9):cams=['r45','front','l45','l90','l135','back','r135','r90']
 for k in cams:jobs.append(sample(i,k))
 if i in (6,9,14,18,1,0):jobs.append(sample(i,'front' if i in (0,1,6) else 'r45',clay=True))
for i,cams in [(0,['front','r45','r90','r135','back','l135','l90','l45','above','below']),(9,['front','r45','l90']),(1,['front']),(19,['front'])]:
 for k in cams:jobs.append(sample(i,k,shoe=False))
(P/'records/plan.json').write_text(json.dumps(jobs,indent=1)+'\n')
print(len(jobs))
# Diagnostic subset only. The full beauty set is blocked by the motion QA.
keep={0:['front','r45','l90','back'],1:['front'],5:['front'],6:['front','l90'],9:['front','l90','r45','l45','back'],14:['r45'],18:['r45'],19:['front']}
part=[j for j in jobs if j['cam'] in keep.get(j['frame']-1,[]) and (not j['clay'] or j['frame'] in (10,7)) and (j['shoe'] or j['frame'] in (1,10) and j['cam']=='front')]
(P/'records/plan.json').write_text(json.dumps(part,indent=1)+'\n')
print('diagnostic',len(part))
