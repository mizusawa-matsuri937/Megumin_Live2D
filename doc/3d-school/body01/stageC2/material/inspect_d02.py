"""Read the approved D02 material graph in a temporary Blender process. No geometry writes."""
from pathlib import Path
import bpy, json, sys, hashlib, numpy as np
D=Path(__file__).resolve().parent
HEAD=D.parents[2]/'stage1g/blender_d02/model/Megumin_04_D02.blend'
assert Path(bpy.data.filepath).resolve()==HEAD
scene=bpy.context.scene
assert 'D02' in scene.name
def digest(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def aslist(x):
    return [round(float(y),7) for y in x]
def val(x):
    if isinstance(x,(float,int,str,bool)): return x
    try: return aslist(x)
    except (TypeError,ValueError): return None
def node_graph(nt):
    if not nt:return {}
    nlist=[]
    for n in nt.nodes:
        info=dict(name=n.name,type=n.type,label=n.label,mute=n.mute)
        for k in ('operation','blend_type','space','data_type','interpolation','use_clamp','uv_map'):
            if hasattr(n,k):info[k]=val(getattr(n,k))
        if getattr(n,'image',None):
            im=n.image
            info['image']=dict(is_float=im.is_float,channels=im.channels,packed_format=im.packed_file.data[:10].hex(),name=im.name,dimensions=list(im.size),space=im.colorspace_settings.name,packed=bool(im.packed_file),depth_bits=im.depth)
        if hasattr(n,'color_ramp'): info['ramp']=[dict(at=e.position,rgba=aslist(e.color)) for e in n.color_ramp.elements]
        if n.type=='GROUP': info['tree']=node_graph(n.node_tree)
        info['inputs']={str(i)+' '+sock.name:([link.from_node.name+' / '+link.from_socket.name for link in sock.links] if sock.is_linked else val(getattr(sock,'default_value',None))) for i,sock in enumerate(n.inputs) if sock.enabled or sock.is_linked}
        if n.type in {'RGB','VALUE'}: info['out']=[val(s.default_value) for s in n.outputs]
        nlist.append(info)
    return nlist
d=dict(blender=bpy.app.version_string,blend_file=HEAD.name,sha256=digest(HEAD),scene=scene.name,available_scenes=[s.name for s in bpy.data.scenes],frame=scene.frame_current,engine=scene.render.engine,samples=scene.cycles.samples,display=scene.display_settings.display_device,color={k:val(getattr(scene.view_settings,k)) for k in ('view_transform','look','exposure','gamma','use_curve_mapping')},lights=[],world=node_graph(scene.world.node_tree),material={},mesh=[],cam={})
for obj in scene.objects:
    if obj.type=='MESH':
        m=obj.data
        rec=dict(name=obj.name,matrix=[aslist(r) for r in obj.matrix_world],bbox=[aslist(q) for q in obj.bound_box],vertices=len(m.vertices),polygons=len(m.polygons),uv_layers=[u.name for u in m.uv_layers],modifiers=[mo.type for mo in obj.modifiers],materials=[s.name for s in m.materials])
        d['mesh'].append(rec)
        for mat in m.materials: d['material'][mat.name]=node_graph(mat.node_tree)
    if obj.type=='LIGHT': d['lights'].append(dict(name=obj.name,type=obj.data.type,energy=obj.data.energy,size=getattr(obj.data,'size',None),color=aslist(obj.data.color),location=aslist(obj.matrix_world.translation),rotation=aslist(obj.rotation_euler),shape=getattr(obj.data,"shape",None),size_y=getattr(obj.data,"size_y",None),matrix_world=[aslist(r) for r in obj.matrix_world],facing=aslist(-obj.matrix_world.to_3x3().col[2].normalized()),normalize=obj.data.normalize,hidden=obj.hide_render))
d['cam']=dict(name=scene.camera.name,type=scene.camera.data.type,scale=scene.camera.data.ortho_scale,matrix=[aslist(r) for r in scene.camera.matrix_world],dimensions=[scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage])
def output():
    (D/'d02_graph.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print(d['scene'],d['frame'],d['color'],d['mesh'])
    print({k:[n['type'] for n in v] for k,v in d['material'].items()})

from mathutils import Vector
from mathutils.geometry import barycentric_transform
assert d['sha256']=='033e97962948264667fcb476c0c2f42f2b9d3dda43eada6c52d6d823c259d360'
front=[x.camera for x in scene.timeline_markers if x.frame==1 and x.camera]
print('camera',front,flush=True)
assert len(front)==1
camera=front[0]
assert camera.data.type=='ORTHO' and camera.data.shift_x==0 and camera.data.shift_y==0
d['front']=dict(name=camera.name,scale=camera.data.ortho_scale,matrix=[aslist(r) for r in camera.matrix_world])
obj,=[o for o in scene.objects if o.type=='MESH']
m=obj.data
assert not obj.modifiers and not m.shape_keys
origin=obj.matrix_world.inverted()@camera.matrix_world
direction=(origin.to_3x3()@Vector((0,0,-1))).normalized()
uv_layer=m.uv_layers.active.data
coords=[
 ('chin',550,773),('jaw_screenL',458,699),('jaw_screenR',642,699),('bridge',548,595),
 ('flushed_cheek_control',403,640),('hair_control',539,353),
 ('iris_control',655,561)]
W,H=d['cam']['dimensions'][:2]
pitch=camera.data.ortho_scale/max(W,H)
groups={}
for name,x,y in coords:
    samples=[]
    for py in range(y-9,y+10):
        for px in range(x-9,x+10):
            point=origin@Vector(((px+.5-W/2)*pitch,(H/2-py-.5)*pitch,0))
            hit,loc,normal,pid=obj.ray_cast(point,direction)
            assert hit
            poly=m.polygons[pid]
            vs=[m.vertices[i].co for i in poly.vertices]
            vt=[Vector((*uv_layer[i].uv,0)) for i in poly.loop_indices]
            uv=barycentric_transform(loc,*vs,*vt)
            samples.append((uv[0],uv[1],pid,*loc))
    arr=np.array(samples)
    groups[name]=dict(origin_px=[x,y],radius_px=9,samples=len(samples),face_center=int(arr[len(arr)//2,2]),point_center_BU=aslist(arr[len(arr)//2,3:6]),uv_center=aslist(arr[len(arr)//2,:2]),_uv=arr[:,:2])
print('samples ready',flush=True)
for n in obj.data.materials[0].node_tree.nodes:
    if n.type!='TEX_IMAGE':continue
    im=n.image
    role='base' if im.colorspace_settings.name=='sRGB' else 'mask'
    w,h=im.size
    assert (w,h)==(4096,4096) and im.channels==4
    buf=np.empty(w*h*4,np.float32)
    im.pixels.foreach_get(buf)
    buf=buf.reshape((h,w,4))
    print(role,'sample',buf[200,200],im.is_float,im.packed_file.data[:10])
    for name,g in groups.items():
        uv=(g['_uv']*[w,h]).astype(int)
        col=buf[uv[:,1],uv[:,0],:3].astype(float)
        if role=='base':
            assert not im.is_float
            col=col*255
            g['unique_texels']=len(np.unique(uv,axis=0))
        g[role+'_p10_p50_p90']=np.percentile(col,[10,50,90],axis=0).round(3).tolist()
    del buf
for g in groups.values():del g['_uv']
d['front_samples']=groups
for lamp in d['lights']:
    p=np.array(lamp['location']); f=np.array(lamp['facing'])
    center=np.array([0.,.0002441,0.])
    lm=np.argmin(abs(f[:2]))
    delta=(center[:2]-p[:2])@f[:2]/(f[:2]@f[:2])
    lamp['axis_near_head_center']=aslist(p+delta*f)
    lamp['target_at_x0']=aslist(p-p[0]/f[0]*f)
    print(lamp['name'],lamp['shape'],lamp['target_at_x0'],lamp['normalize'])
print({k:v['base_p10_p50_p90'][1] for k,v in groups.items()})
output()

