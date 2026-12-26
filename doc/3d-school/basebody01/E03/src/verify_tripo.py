import os,sys
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
from tripo_tests import MODEL
from mathutils import Vector
s,b,h=load(MODEL)
s.view_layers[1].layer_collection.children['72 · Tripo P2.0 网格与原权重'].collection.hide_viewport=False
bpy.context.window.view_layer=s.view_layers[1]
r=find(s,'Tripo · Mixamo');o=find(s,'Tripo · P2.0')
bpy.context.view_layer.update()
v=coord(b)
def groups(ob,i):return {ob.vertex_groups[g.group].name[10:]:round(g.weight,3)for g in ob.data.vertices[i].groups if g.weight>.005}
from mathutils.kdtree import KDTree
raw=coord(o);tree=KDTree(len(raw))
for i,vv in enumerate(raw):tree.insert(vv,i)
tree.balance()
for name in ['wrist.L','elbow.L','index.tip.L','shoulder.L','pelvis','ankle.L','knee.L','toe.L','head']:
 j=J['joints'][name]['xyz'];ix=np.argmin(np.sum((v[::20]-j)**2,axis=1))*20
 nearest,k,di=tree.find(v[ix])
 print(name,ix,v[ix],groups(b,ix),groups(o,k),flush=True)
samples=read(P/'tripo/samples.json');checks=[]
for item in samples:
 s.frame_set(item['frame']);g=bpy.context.evaluated_depsgraph_get()
 frame=item['frame']
 T={p.name:np.array(p.matrix)for p in r.pose.bones};delta=max(abs(T[k]-M).max()for k,M in item['matrix'].items())
 pv=field(b.evaluated_get(g).data.vertices)
 low=coord(o.evaluated_get(g))
 print(item['id'],'bones',delta,'BODY',pv.min(0).round(3),pv.max(0).round(3),'P2',low.min(0).round(3),low.max(0).round(3),flush=True)
 row=dict(tag=item['id'],mismatch=delta,body=[pv.min(0),pv.max(0)],tripo=[low.min(0),low.max(0)],sig=sig(pv))
 checks.append(row)
save(P/'qa/round_trip.json',checks)
