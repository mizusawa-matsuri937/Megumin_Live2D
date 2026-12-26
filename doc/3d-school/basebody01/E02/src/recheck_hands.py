"""Verify only the three shape samples already inherited from E01, no new poses."""
import sys,os,bpy,gc
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from reopen import *
from audit import kernel,scan
def recheck(s):
 sys.path.insert(0,str(O/'src'))
 import hair_check as hc
 Mesh=hc._geom().Mesh;ob=find(s,'E02 | K');glove=find(s,'Glove.L');rod=find(s,'E01 | Grip')
 f=field(ob.data.loop_triangles,'vertices',3);gf=field(glove.data.loop_triangles,'vertices',3)
 assert sig(f)==readj('qa/reopened.json')['hashes']['triangles']
 old=readj('../E01/records/hand.json')
 assert sig(gf)==old['inputs']['L']['GF']
 rod_tree=Mesh(*hc._mesh(rod)[:2])
 rep={'model':readj('records/model.json')['sha256'],'checks':{}}
 with kernel() as lib:
  for pose in ['Basis','half','rod']:
   v=field(ob.data.shape_keys.key_blocks[pose].data,'co',3,'f')
   g=field(glove.data.shape_keys.key_blocks[pose].data,'co',3,'f')
   if pose=='Basis':
    assert sig(v)==meta['sha256']['V'] and sig(g)==old['inputs']['L']['G']
    test=readj('qa/surface/report.json')
   else:
    assert sig(v)==readj('qa/reopened.json')['poses'][pose] and sig(g)==old['poses'][pose]['G']
    test=scan(v,f,lib);writej('qa/surface/'+pose+'.json',test)
   assert test['ok'],test['issues']
   controls=Mesh(v,f);gloves=Mesh(g,gf)
   data=dict(vertices=sig(v),G02=sig(g),body_self_intersections=test['self_intersections'],glove=controls.check(gloves))
   if pose=='rod':data.update(body_rod=controls.check(rod_tree),glove_rod=gloves.check(rod_tree))
   del controls,gloves;gc.collect()
   print('POSE CHECK',pose,{n:r['distance_BU'] for n,r in data.items()if isinstance(r,dict)},flush=True)
   rep['checks'][pose]=data;writej('qa/gestures.json',rep)
   assert all(r['contacts']==0 for r in data.values() if isinstance(r,dict))
 rep['ok']=True;writej('qa/gestures.json',rep)
if __name__=='__main__':recheck(openmodel())
