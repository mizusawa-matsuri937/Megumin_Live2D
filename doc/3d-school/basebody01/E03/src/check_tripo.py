import sys,os,json,hashlib,numpy as np
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
d=P/'tripo'
tag=sys.argv[-1];assert tag in ('P2','P2_rig')
f=d/f'E03_{tag}.fbx'
meta=read(d/'tasks.json')['export_'+tag];assert sha(f)==meta['digest']
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(f),use_anim=False,automatic_bone_orientation=False)
s=bpy.context.scene
res={'source':meta['digest'],'objects':{}}
for o in s.objects:
 if o.type=='ARMATURE':
  rig=o
  bones={b.name:{'parent':b.parent.name if b.parent else None,'head':list(o.matrix_world@b.head_local),'tail':list(o.matrix_world@b.tail_local),'deform':b.use_deform} for b in o.data.bones}
  res['bones']=bones;res['armature']=o.name
  print('RIG',o.name,len(bones),list(bones)[:40])
 if o.type!='MESH':continue
 m=o.data;v=coord(o)
 values,cnt=np.unique(field(m.polygons,'loop_total',1,'i'),return_counts=True)
 polys={str(a):int(b)for a,b in zip(values,cnt)}
 sums=[sum(g.weight for g in p.groups)for p in m.vertices]
 row=dict(vertices=len(v),polygons=len(m.polygons),types=polys,tris=len(m.loop_triangles),bounds=[v.min(0),v.max(0)],groups=len(o.vertex_groups),unweighted=sum(x<1e-5 for x in sums),max_error=max(abs(x-1) for x in sums),mods=[q.type for q in o.modifiers])
 res['objects'][o.name]=row
 print(o.name,row)
 print('BOUNDS',np.round(v.min(0),6),np.round(v.max(0),6))
save(d/(tag+'_readback.json'),res)
