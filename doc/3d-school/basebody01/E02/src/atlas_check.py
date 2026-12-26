"""Reconstruct exactly the per-loop atlas Blender read back. Bound cross-region pairs separately."""
from field import *
import runpy
from itertools import combinations
def reconstruct():
 d=masterdata();layers,stat=pack(d);assert stat['channels']==readj('records/atlas.json')['channels'] and json.loads(json.dumps(stat['layout']))==readj('records/atlas.json')['layout']
 assert stat['channels']==readj('qa/reopened.json')['UV']
 uv=layers['E02 Atlas'];q=d['body_q'];t=d['F'][:nq*2]
 key=(q[:,:,None]==t.reshape(-1,6)[:,None,:]).argmax(1)
 tri=uv[:4*nq].reshape(nq,4,2)[np.arange(nq)[:,None],key].reshape(-1,3,2)
 assert np.array_equal(uv_corner(q,t,tri),uv[:4*nq])
 out={}
 for key,span in sp.items():
  a,b=span['f'];out[key]=tri if not a else uv[a*3-2*nq:b*3-2*nq].reshape(-1,3,2)
  assert len(out[key])==b-a
 return out,stat
def check(uvs,stat):
 scan=runpy.run_path(str(R/'uv/check_uv.py'))['scan']
 data={'sha256':stat['channels']['E02 Atlas'],'triangles':nt,'occupied_fraction':stat['coverage'],'regions':{},'between':{}}
 split={'body':uvs['body'],'neck':np.concatenate([uvs['collar'],uvs['neck']])}
 for side in 'LR':
  for key in ['wrist','hand']:split[key+side]=uvs[key+side]
 boxes={}
 for name,v in split.items():
  a,b=v.min((0,1)),v.max((0,1));boxes[name]=a,b
  if name.startswith('hand'):
   side=name[-1];proof=readj('research/hand/v2_verified.json')[side]
   assert proof['sha256']==sha(R/'hand'/proof['path'])
   q=np.load(R/'hand'/proof['path'])*np.float32(proof['scale'])+np.array(proof['offset'],'f')
   assert np.array_equal(q,v) and proof['zero_or_reversed']==0 and sum(proof['forbidden_pairs'].values())==0
   result={'triangles':len(v),'overlaps':sum(proof['forbidden_pairs'].values()),'bbox_pairs':proof['triangle_bbox_pairs'],'min_area':proof['min_signed_area_float32'],'chart_gap_4096px':proof['gap_at_4096_final']}
  else:
   # Translate and scale by powers of 2, no new rounding of the float32 input.
   u=(v.astype(float)-a)*2**np.floor(-np.log2(b.astype(float)-a));result=scan(u)
   assert result['negative_or_flat']==result['positive_area_overlap_pairs']==0
   result['min_area_packed']=float(uvstats(v)['area_min']);result['normalized_for_scan']=True
  data['regions'][name]=result
 for i,j in combinations(boxes,2):
  l,h=boxes[i];u,v=boxes[j];gap=np.maximum(0,np.maximum(l-v,u-h))
  data['between'][i+'--'+j]=float(np.linalg.norm(gap))
  assert np.any(gap>0)
 data['all_positive']=True;data['positive_area_overlaps']=0;data['pair_tests']=sum(r.get('bbox_pairs',r.get('strict_bbox_candidates',0)) for r in data['regions'].values())
 assert sum(r['triangles']for r in data['regions'].values())==nt
 writej('qa/atlas.json',data)
 print('UV PASS',data['triangles'],data['pair_tests'],min(data['between'].values()))
if __name__=='__main__':check(*reconstruct())
