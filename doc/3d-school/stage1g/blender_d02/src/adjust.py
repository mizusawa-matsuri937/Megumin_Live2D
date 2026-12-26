import bpy as b,numpy as np, math, hashlib, sys
from pathlib import Path
def sha(x):return hashlib.sha256(x).hexdigest()
path=Path(b.data.filepath)
assert sha(path.read_bytes())=='84230d6e413d9cf352167d4344fa41599d90623ba565def93ce046f40bcb42b2'
s=b.context.scene
assert s.name.startswith("D01")
obj=next(q for q in s.objects if q.type=='MESH')
me=obj.data
def arrayof(items,prop,shape,kind='f'):
    t=np.empty(shape,kind);items.foreach_get(prop,t.ravel());return t
v=arrayof(me.vertices,'co',(len(me.vertices),3))
f=arrayof(me.loops,'vertex_index',(len(me.polygons),3),'i')

args=sys.argv[sys.argv.index('--')+1:]
dst=Path(args[0]).absolute()
assert dst.suffix=='.blend' and not dst.exists()
assert len(v)==2477769 and len(f)==4823456
ref=next(q for q in b.data.scenes if q.name.startswith('R3'))
other=next(q for q in ref.objects if q.type=='MESH')
assert obj.data!=other.data and not obj.modifiers and not me.shape_keys
# D01 contains a second, byte-identical mesh that carried R3's old shader.
# Use that mesh as the D01 control, giving it a private copy of the D01 finish.
assert np.array_equal(v,arrayof(other.data.vertices,'co',v.shape))
assert np.array_equal(f,arrayof(other.data.loops,'vertex_index',f.shape,'i'))
archive_color=next(n.image for n in other.active_material.node_tree.nodes if n.type=='TEX_IMAGE')
look=obj.active_material
copy=look.copy()
copy.name='04   D01   |   Reference finish'
for n in copy.node_tree.nodes:
    if n.type=='GROUP':
        n.node_tree=n.node_tree.copy()
    if n.type=='TEX_IMAGE':
        if n.image.colorspace_settings.name=='sRGB':
            assert n.image.packed_file.data==archive_color.packed_file.data
            n.image=archive_color
        else:
            im=n.image.copy()
            if not im.packed_file:
                im.pack(data=n.image.packed_file.data,data_len=len(n.image.packed_file.data))
            im.filepath_raw='//textures/D01_control_regions.png'
            for pf in im.packed_files:pf.filepath=im.filepath_raw
            assert im.packed_file.data==n.image.packed_file.data
            n.image=im
other.data.materials[0]=copy
other.name='04   D01   |   Approved head'
other.data.name='04   D01   |   Reference mesh'
other.users_collection[0].name='01   D01   |   Reference'
ref.name='D01   |   Approved'
s.name='D02   |   Chin transition'
obj.name='04   D02   |   Editable head'
me.name='04   D02   |   Local chin edit'
obj.users_collection[0].name='01   D02   |   Editable'

def smooth(a,b,t):
    r=np.clip((t-a)/(b-a),0.,1.)
    return r*r*(3.-2.*r)
def fall(t):return np.maximum(0.,1.-t*t)**2

def shape(p):
    # Static displacement in the actual head's coordinate system. Scale 1000
    # is numeric convenience, no change to Blender units. No camera or driver.
    x,y,z=(p.astype('d')*1000.).T
    d=y-.68
    u=np.abs(d)
    # Track the arc of the chin over the lower jaw. Fade the flank correction
    # completely before the front undercut, and never extend it onto the lips.
    ridge=219.95-.71*(np.hypot(d,8.)-8.)
    pad=smooth(70.,20.,u)*smooth(422.,394.,z)*(1.-fall(d/29.))*fall((x-ridge)/15.)
    core=smooth(202.,229.,x)*smooth(248.,227.,x)*fall(d/31.)*smooth(411.,385.,z)
    amount=.85*core-1.88*pad
    return p+(amount/1000.)[:,None]*[-.420,0.,.907]
x,y,z=v.T
area=(x>.120)&(x<.268)&(np.abs(y)<.104)&(z<.438)&(z>.347)
candidate=v.copy()
candidate[area]=shape(v[area])
changed=(candidate!=v).any(axis=1)
affected=changed[f].any(axis=1)
indices=f[affected]
assert area[indices].all() and not changed[z>=.422].any()
def normal_at(points):
    triangles=points[indices].astype('d')
    return np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
a0=normal_at(v);a1=normal_at(candidate)
assert (np.sum(a0*a0,axis=1)>0).all()
ratio=np.sum(a0*a1,axis=1)/np.sum(a0*a0,axis=1)
assert ratio.min()>.90 and ratio.max()<1.10
assert np.all(candidate[:,1]==v[:,1])
me.vertices.foreach_set('co',candidate.ravel());me.update();obj.update_tag()
b.context.view_layer.update()
print('base digest',sha(v),'new',sha(candidate),'vertices',changed.sum(),'triangles',len(indices))
print('range',v[changed].min(axis=0),v[changed].max(axis=0),'max move',np.linalg.norm(candidate[changed]-v[changed],axis=1).max())
print('min/max ratio',float(ratio.min()),float(ratio.max()))
for sc in (s,ref):
    sc.frame_set(6)
    assert sc.camera==next(t.camera for t in sc.timeline_markers if t.frame==6)
    sc['02 limits']='D01 materials. Local static chin update in D02 only. No rig, no remesh.'
    sc['05 parent SHA256']=sha(path.read_bytes())
    sc.render.filepath='//../review/manual/'
b.context.window.scene=s
b.context.view_layer.objects.active=obj
b.context.view_layer.update()
for area in b.context.screen.areas:
    if area.type=='VIEW_3D':
        rv=area.spaces.active.region_3d
        rv.view_rotation=s.camera.matrix_world.to_quaternion()
        rv.view_location=(0,.000244140625,.4903564453125)
        rv.view_perspective='ORTHO'
        rv.view_distance=1.47
note=next(t for t in b.data.texts if t.name.startswith('READ ME'))
note.clear()
note.write('''惠惠 04 ｜ D02 下巴微调

默认第 6 帧为 25° 俯视，F12 查看 Cycles 实际渲染。
D01 是已选材质与原轮廓的对照，D02 为仅调整下巴过渡的版本。两场景共用灯与相机。
网格固定，不随相机、时间或视角切换。沿用 D01 皮肤、眼白、红瞳与深棕色头发材质。
1 正面　2 −45°　3 +45°　4 −90°　5 +90°　6 俯视　7 仰视　8 背面　9 正脸特写　10 下颌复核
''')
b.context.preferences.filepaths.file_preview_type='NONE'
assert not b.utils.blend_paths(absolute=False,packed=False)
b.ops.wm.save_as_mainfile(filepath=str(dst),compress=True,check_existing=False,relative_remap=False)
