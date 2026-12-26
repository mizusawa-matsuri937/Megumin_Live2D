"""Rigid hand/sleeve clearance probes. Only temporary arrays. No mesh edits or pose files."""
from pathlib import Path
import json,sys
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Matrix
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D/'interfaces'))
from slices import load,unit
P,F=load()
A=json.loads((D/'interfaces/anchors.json').read_text())
M=json.loads((D/'hands/metrics.json').read_text())
def single(side,sgn):
 arm=A[side]
 pivot=np.asarray(arm['stations']['0']['wrist_proxy']['world'])
 n=np.asarray(arm['axis_to_elbow']);o=np.array(arm['origin'])
 loc=(P-o)@n
 keep=(sgn*P[:,1]>.12)&(P[:,2]>.47)&(loc<.030)&(np.abs(P[:,0]-.045)<.095)
 idx=F[keep[F].all(axis=1)]
 p,back=np.unique(P[idx.ravel()],axis=0,return_inverse=True)
 tri=back.reshape(-1,3)
 tri=tri[(tri[:,0]!=tri[:,1])&(tri[:,1]!=tri[:,2])&(tri[:,0]!=tri[:,2])]
 # Flood from the middle tip, below a cut where wrist and inner sleeve remain separate.
 seed=np.linalg.norm(p-np.asarray(M[side]['origin_BU']),axis=1).argmin()
 mask=np.zeros(len(p),bool);mask[seed]=True
 edges=np.unique(np.sort(tri[:,[[0,1],[1,2],[0,2]]].reshape(-1,2),axis=1),axis=0)
 adj=[[] for i in range(len(p))]
 for a,b in edges.tolist():adj[a].append(b);adj[b].append(a)
 q=[seed]
 while q:
  j=q.pop()
  for i in adj[j]:
   if not mask[i]:mask[i]=True;q.append(i)
 arm_s=(p-o)@n
 hand=tri[mask[tri].all(axis=1)&(arm_s[tri]<=0).all(axis=1)]
 shell=tri[~mask[tri].any(axis=1)]
 assert 40000<len(hand)<145000 and len(shell)>10000,(len(hand),len(shell))
 # Only the portion distal to the wrist proxy rotates. No invented closing caps.
 shell_tree=BVHTree.FromPolygons(p.tolist(),shell.tolist(),all_triangles=True,epsilon=0)
 ids,inv=np.unique(hand.ravel(),return_inverse=True)
 x=p[ids];t=inv.reshape(-1,3).tolist()
 def at(R,piv):
  y=(x-piv)@R.T+piv
  hit=BVHTree.FromPolygons(y.tolist(),t,all_triangles=True,epsilon=0).overlap(shell_tree)
  return len(hit)
 base=at(np.eye(3),pivot)
 assert not base
 r={'wrist_center_BU':pivot.tolist(),'mobile_triangles':len(hand),'fixed_triangles':len(shell),'rest_intersecting_triangle_pairs':base,'tests':{}}
 for label,vector in M[side]['axes'].items():
  if label=='toward_wrist':continue
  # positive direction means deflect the fingertip towards this vector.
  axis=unit(np.cross(-n,vector))
  for mult in [1,-1]:
   direction={'toward_little':['little','thumb'],'dorsal':['back','palm']}[label][int(mult<0)]
   row={'axis':(mult*axis).tolist(),'degrees_to_pair_count':{}}
   def test_angle(ang,offset=0):
    return at(np.array(Matrix.Rotation(np.deg2rad(ang*mult),3,axis)),pivot+n*offset)
   for a in ([10,20,30,40,50] if label=='toward_little' else [10,20,30,40,50,60,70,80]):
    row['degrees_to_pair_count'][a]=test_angle(a)
   if any(row['degrees_to_pair_count'].values()):
    first=min(a for a,v in row['degrees_to_pair_count'].items() if v>0)
    row['sensitivity_at_first']={str(o):test_angle(first,o) for o in [-.003,.003]}
   print(side,direction,row,flush=True)
   r['tests'][direction]=row
 return r
data={'source_sha256':A['source_sha256'],'units':'BU','method':'Static rigid deflections of the connected hand distal to its wrist center plane. Sleeve fixed, truncated at proximal 0.030 BU. No caps or rig. BVHTree overlap, epsilon=0. No contact here does not imply clearance outside the sample. Tests one direction at a time.'}
for side,sign in [('right',-1),('left',1)]:data[side]=single(side,sign)
(D/'records/wrist_sweep.json').write_text(json.dumps(data,indent=2))

