"""Compare the saved proxy to ONLY the D02 scene in the locked original. No saves to Blender."""
from pathlib import Path
import hashlib,json,bpy,numpy as np
D=Path(__file__).resolve().parents[1]
study=Path(bpy.data.filepath)
assert study.parent==D/'study'
source=D.parent/'stage1g/blender_d02/model/Megumin_04_D02.blend'
def digest(buf): return hashlib.sha256(buf).hexdigest()
def array(seq,attr,count,T):
    a=np.empty(count*len(seq),T);seq.foreach_get(attr,a)
    return a
def raw(o):
    a=o.data
    return dict(coords=digest(array(a.vertices,'co',3,np.float32)),
      loops=digest(array(a.loops,'vertex_index',1,np.int32)),ntri=len(a.polygons),nverts=len(a.vertices),
      uv=digest(array(a.uv_layers.active.data,'uv',2,np.float32)),
      transform=[list(row) for row in o.matrix_world],
      materials=[p.name.split('.')[0] for p in a.materials],
      tex=sorted((tuple(n.image.size),digest(n.image.packed_file.data)) for n in a.materials[0].node_tree.nodes if n.type=='TEX_IMAGE'),
      shader=nodes(a.materials[0].node_tree))
def canon(v):
    if isinstance(v,(bool,int,float,str,type(None))):return v
    try:return list(v)
    except TypeError:return type(v).__name__
def nodes(tree):
    value=[sorted((k.from_node.name,k.from_socket.identifier,k.to_node.name,k.to_socket.identifier) for k in tree.links),sorted((n.name,n.bl_idname,n.mute,[(p.identifier,canon(getattr(p,'default_value',None))) for p in n.inputs],nodes(n.node_tree) if n.type=='GROUP' else None) for n in tree.nodes)]
    return digest(json.dumps(value,sort_keys=True,default=str).encode())
def frames(s):
    objs=[m for m in s.objects if 'D02' in m.name and m.type=='MESH'];assert len(objs)==1
    obj=objs[0];assert obj.hide_select and not obj.modifiers and obj.data.shape_keys is None
    assert len(s.timeline_markers)==9
    bpy.context.window.scene=s
    cams=[]
    for m in sorted(s.timeline_markers,key=lambda m:m.frame):
        s.frame_set(m.frame);bpy.context.view_layer.update()
        cam=s.camera;assert cam==m.camera and cam.data.type=='ORTHO'
        cams.append((m.frame,m.name,cam.data.ortho_scale,[list(row) for row in cam.matrix_world]))
    s.frame_set(1)
    lights=sorted((ob.data.energy,ob.data.size,list(ob.location)) for ob in s.objects if ob.type=='LIGHT')
    deps=bpy.context.evaluated_depsgraph_get()
    parts={}
    for ob in s.objects:
        if ob==obj or ob.type not in ('MESH','CURVE'):continue
        ev=ob.evaluated_get(deps)
        me=ev.to_mesh()
        p=array(me.vertices,'co',3,np.float32).reshape(-1,3)
        mat=np.array(ev.matrix_world,np.float64)
        p=p @ mat[:3,:3].T+mat[:3,3]
        ev.to_mesh_clear()
        tag=ob.name.split('  /  ')[-1].split('.')[0]
        if tag not in parts:parts[tag]=[]
        parts[tag].append(p)
    lo=min(float(p[:,2].min()) for p in parts['Sole'])
    def middle(name):return [round((.980712890625-(p[:,2].max()+p[:,2].min())/2)/.6077567637,6) for p in parts[name]]
    assert max(p[:,1].max() for k in parts if k.startswith('R | diagonal') for p in parts[k])<0
    assert min(p[:,1].min() for p in parts['L | long stocking'])>0
    shoeX=sorted((p[:,1].max()+p[:,1].min())/2 for p in parts['Sole'])
    return raw(obj),dict(scene=s.name,cameras=cams,lights=lights,sole_z_BU=lo,body_height_BU=.980712890625-lo,
      head_count=(.980712890625-lo)/.6077567637,brooch_H=middle('Round brooch rim'),buckle_H=middle('Buckle'),
      boot_separation_H=(shoeX[-1]-shoeX[0])/.6077567637,
      wrap='-Y / character right',stocking='+Y / character left')
assert len(bpy.data.scenes)==2
one,two=[frames(s) for s in bpy.data.scenes]
assert one[0]==two[0] and one[1]['cameras']==two[1]['cameras'] and one[1]['lights']==two[1]['lights']
assert abs(one[1]['head_count']-5.631)<.002 and abs(two[1]['head_count']-5.523)<.002
for name in (source,study):
    with name.open('rb') as f:print(name.name,hashlib.file_digest(f,'sha256').hexdigest())
with bpy.data.libraries.load(str(source),link=False) as (a,b):
    b.scenes=[next(s for s in a.scenes if s.startswith('D02'))]
bpy.context.window.scene=b.scenes[0]
bpy.context.view_layer.update()
ref=raw(next(o for o in b.scenes[0].objects if o.type=='MESH'))
diff=[k for k,v in ref.items() if v!=one[0][k]]
print('Differences',diff,ref['transform'],one[0]['transform'])
assert not diff
out=dict(identical=ref,checked='A vs B vs D02',studies=[one[1],two[1]])
(D/'records'/'verified.json').write_text(json.dumps(out,indent=2,ensure_ascii=False))
for study in out['studies']:print({k:v for k,v in study.items() if k not in ('cameras','lights')})

