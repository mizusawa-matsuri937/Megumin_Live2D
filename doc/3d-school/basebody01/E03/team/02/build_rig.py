"""Blender 5.x FK construction, no model loading or file writes.

Use create() in Object mode. The return value is an active Armature object.
The original marker hierarchy stays a separate, static reference.
"""
from pathlib import Path
import json
import bpy
from mathutils import Vector, Quaternion

HERE=Path(__file__).resolve().parent
GROUPS={
    'control':('01 · 世界与接地','THEME09'),
    'trunk':('02 · 中轴与头颈','THEME03'),
    'arm':('03 · 双臂与腕掌',None),
    'hand':('04 · 手指',None),
    'leg':('05 · 双腿与足趾',None),
    'helper':('06 · 肩胛与前臂扭转','THEME04'),
    'hair':('07 · 鬓发','THEME06'),
    'reference':('08 · 接触与装配参考','THEME13')
}
CONSTRAINT='E03 · 随骨'

def records():
    return json.loads((HERE/'bones.json').read_text())

def create(collection=None,name='E03 · 全身 FK'):
    """Create one permanent, unscaled native armature, independent of Python."""
    table=records()
    context=bpy.context
    assert context.mode=='OBJECT'
    if collection is None: collection=context.scene.collection
    if context.scene.objects.get(name):
        raise ValueError('Rig already present: '+name)
    arm=bpy.data.armatures.new(name)
    rig=bpy.data.objects.new(name,arm)
    collection.objects.link(rig)
    rig.show_in_front=True
    rig.hide_render=True
    rig.rotation_mode='QUATERNION'
    arm.display_type='STICK'
    arm.show_axes=False
    arm.show_names=False
    arm.pose_position='POSE'
    rig['E03 rig']='临时 FK。world 和 root 以世界轴位移。骨骼集合 06、08 默认隐藏，可分别检查辅助与标记。'
    rig['E03 coordinates']='BU · +X前 · +Y左 · +Z上 · axes_xyz 每行一条世界轴'
    rig['E03 table']=json.loads((HERE/'transport.json').read_text())['stats']['spec_sha256']
    for obj in list(context.selected_objects):
        obj.select_set(False)
    rig.select_set(True)
    context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for d in table:
            b=arm.edit_bones.new(d['name'])
            b.head=d['head']
            b.tail=d['tail']
            if d['parent']:
                b.parent=arm.edit_bones[d['parent']]
                b.use_connect=d['connected']
            b.align_roll(Vector(d['roll_axis']))
            b.use_deform=d['deform']
            b.use_inherit_rotation=True
            b.inherit_scale='FULL'
            b.head_radius=.04*d['length_BU']
            b.tail_radius=.03*d['length_BU']
            b.envelope_distance=.0
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    slots={k:arm.collections.new(title) for k,(title,_) in GROUPS.items()}
    for d in table:
        b=arm.bones[d['name']]
        for old in list(b.collections):
            old.unassign(b)
        slots[d['group']].assign(b)
        b.color.palette=GROUPS[d['group']][1] or ('THEME02' if d['name'].endswith('.L') else 'THEME01')
        b['label']=d['label']
        b['role']=d['group']
        b['source_marker']=d['marker'] or ''
        b['local_flex_axis']=d['local_flex_axis']
        pb=rig.pose.bones[b.name]
        pb.rotation_mode='QUATERNION'
        pb.lock_scale=(True,True,True)
        pb.lock_location=(d['group'] not in ('control',),)*3
        if d['group']=='reference':
            pb.lock_rotation=(True,True,True)
            pb.lock_rotation_w=True
            pb.lock_rotations_4d=True
    for old in list(arm.collections):
        if old not in slots.values() and not old.bones and not old.children:
            arm.collections.remove(old)
    slots['helper'].is_visible=False
    slots['reference'].is_visible=False
    arm.collections.active=slots['control']
    arm.bones.active=arm.bones['root']
    context.view_layer.update()
    return rig

def attach_proxies(rig,objects=None):
    """Optionally animate the existing 18 wire proxies; locators stay static.

    Each proxy first resolves its original rigid parent chain. The constraint
    subsequently applies the attached bone's rest-to-pose world transform.
    No new mesh is made. Disable constraints to inspect original positions.
    """
    anchors=json.loads((HERE/'bindings.json').read_text())['proxies']
    if objects is None: objects=bpy.context.scene.objects
    proxies={o['E01_key']:o for o in objects if o.get('E01_kind')=='proxy'}
    assert set(proxies)==set(anchors)
    for key,obj in proxies.items():
        name=anchors[key]
        c=obj.constraints.get(CONSTRAINT)
        if c is None:
            c=obj.constraints.new('CHILD_OF')
            c.name=CONSTRAINT
        assert c.type=='CHILD_OF'
        c.target=rig
        c.subtarget=name
        c.owner_space='WORLD'
        c.target_space='WORLD'
        c.inverse_matrix=(rig.matrix_world@rig.data.bones[name].matrix_local).inverted()
        if hasattr(c,'set_inverse_pending'):
            c.set_inverse_pending=False
    bpy.context.view_layer.update()
    return anchors

def world_local(rig,name,axis,angle):
    """Rest world-axis rotation, radians. Compose this after parent FK."""
    R=rig.data.bones[name].matrix_local.to_3x3().normalized()
    return Quaternion(R.transposed()@Vector(axis).normalized(),angle)

def functional(rig,name,angle):
    """Functional flexion respecting N01's bend direction, radians."""
    return Quaternion(Vector(rig.data.bones[name]['local_flex_axis']).normalized(),angle)
