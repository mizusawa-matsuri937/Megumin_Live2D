"""Blender 5.3.0, VRM extension 4.10.5. Standalone neutral robot fixture, no character data."""
import bpy, bmesh, math, json, sys, hashlib
from pathlib import Path
from mathutils import Vector
D=Path(__file__).resolve().parents[1]/'probe'
D.mkdir(exist_ok=True)
F=D/'Relay.vrm'
def write(file,obj):
    (D/file).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
assert not bpy.data.filepath and '--factory-startup' in sys.argv
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o,do_unlink=True)
assert not bpy.data.objects
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.vrm')
sc=bpy.context.scene
sc.unit_settings.system='METRIC'
sc.view_settings.view_transform='Standard'
sc.render.film_transparent=True
sc.render.resolution_percentage=100
def readback():
    r=bpy.ops.import_scene.vrm(filepath=str(F),use_addon_preferences=False,enable_mtoon_outline_preview=False)
    assert 'FINISHED' in r
    arm=next(o for o in sc.objects if o.type=='ARMATURE')
    ext=arm.data.vrm_addon_extension
    names=[k for k in ext.vrm1.humanoid.human_bones.bl_rna.properties.keys() if hasattr(getattr(ext.vrm1.humanoid.human_bones,k),'node')]
    def bone(k):return getattr(ext.vrm1.humanoid.human_bones,k).node.bone_name
    pts={k:list(arm.matrix_world@arm.data.bones[bone(k)].head_local) for k in names if bone(k)}
    meshes=[m for m in sc.objects if m.type=='MESH']
    zs=[(m.matrix_world@v.co).z for m in meshes for v in m.data.vertices]
    def morph(ex):
        return [[b.node.mesh_object_name,b.index,b.weight] for b in ex.morph_target_binds]
    metrics=dict(height=max(zs)-min(zs),minZ=min(zs),maxZ=max(zs),bones=pts,vrm=ext.spec_version,meshes=len(meshes),
        expressions={n:morph(getattr(ext.vrm1.expressions.preset,n)) for n in ['blink_right','aa']},
        springs=[[j.node.bone_name for j in s.joints] for s in ext.spring_bone1.springs],
        masks=[m.name for m in bpy.data.materials if m.vrm_addon_extension.mtoon1.enabled and m.vrm_addon_extension.mtoon1.alpha_mode=='MASK'])
    ref=json.loads((D/'source.json').read_text())
    metrics['maxBoneErrorMm']=max((Vector(pts[k])-Vector(v)).length*1000 for k,v in ref['bones'].items())
    metrics['sha256']=hashlib.sha256(F.read_bytes()).hexdigest()
    write('roundtrip.json',metrics)
    print('ROUNDTRIP',metrics['height'],metrics['meshes'],metrics['maxBoneErrorMm'],metrics['masks'])
    assert len(meshes)==47 and all(not m.name.startswith('Cube') for m in meshes)
    assert abs(metrics['height']-1.64)<.001 and abs(min(zs))<.001 and metrics['maxBoneErrorMm']<1
    assert len(pts)==len(ref['bones']) and pts['right_hand'][0]<0<pts['left_hand'][0] and metrics['masks']
    assert all(metrics['expressions'].values()) and len(metrics['springs'][0])==3
    return
def build():
    bones={}
    def joint(n,p,a,b):
        bones[n]=(p,Vector(a),Vector(b))
    joint('hips',None,(0,0,.75),(0,0,.835))
    joint('spine','hips',(0,0,.835),(0,0,1.00))
    joint('chest','spine',(0,0,1.00),(0,0,1.17))
    joint('neck','chest',(0,0,1.17),(0,0,1.225))
    joint('head','neck',(0,0,1.225),(0,0,1.46))
    for s,h in [(-1,'right_'),(1,'left_')]:
        joint(h+'upper_leg','hips',(.103*s,0,.742),(.103*s,-.008,.408))
        joint(h+'lower_leg',h+'upper_leg',(.103*s,-.008,.408),(.103*s,0,.108))
        joint(h+'foot',h+'lower_leg',(.103*s,0,.108),(.103*s,-.151,.062))
        joint(h+'shoulder','chest',(.047*s,0,1.128),(.171*s,0,1.128))
        joint(h+'upper_arm',h+'shoulder',(.171*s,0,1.128),(.407*s,0,1.128))
        joint(h+'lower_arm',h+'upper_arm',(.407*s,0,1.128),(.635*s,0,1.128))
        joint(h+'hand',h+'lower_arm',(.635*s,0,1.128),(.773*s,0,1.128))
    humanoid=list(bones)
    joint('Pin_Base','head',(-.077,0,1.454),(-.091,0,1.535))
    joint('Pin_Mid','Pin_Base',(-.091,0,1.535),(-.105,0,1.616))
    joint('Pin_Tip','Pin_Mid',(-.105,0,1.616),(-.108,0,1.635))
    ad=bpy.data.armatures.new('RelayRig')
    rig=bpy.data.objects.new('Relay',ad)
    sc.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for k,(parent,a,b) in bones.items():
        eb=ad.edit_bones.new(k)
        eb.head=a; eb.tail=b
        if parent: eb.parent=ad.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    ext=ad.vrm_addon_extension
    ext.spec_version='1.0'
    h=ext.vrm1.humanoid; h.pose='restPositionPose'
    h.human_bones.initial_automatic_bone_assignment=False
    for n in humanoid:
        node=getattr(h.human_bones,n).node
        node.bone_name=n
        assert node.bone_name==n,n
    meta=ext.vrm1.meta
    meta.vrm_name='Relay / T-pose validation dummy';meta.version='1.0'
    meta.authors.add().value='Stage 0 Lab'
    spring=ext.spring_bone1.springs.add()
    spring.vrm_name='Antenna'
    for k in ['Pin_Base','Pin_Mid','Pin_Tip']:
        j=spring.joints.add()
        j.node.bone_name=k
        j.hit_radius=.01;j.drag_force=.30;j.stiffness=.86;j.gravity_power=.03;j.gravity_dir=(0,0,-1)
    def material(n,rgb):
        m=bpy.data.materials.new(n)
        mt=m.vrm_addon_extension.mtoon1;mt.enabled=True
        c=tuple(((v/255+.055)/1.055)**2.4 if v>10 else v/3294.6 for v in bytes.fromhex(rgb))
        mt.pbr_metallic_roughness.base_color_factor=(*c,1)
        mt.extensions.vrmc_materials_mtoon.shade_color_factor=tuple(v*.69 for v in c)
        return m
    shell=material('Porcelain','ECF1EB');dark=material('Ink','25324B')
    jointmat=material('Mech','4D6074');amber=material('RightAmber','FFAC42')
    aqua=material('LeftMint','24D6BD');snow=material('Optic','E0FFF5'); lip=material('Vowel','FF8BAD')
    def skin(n,mesh,mat,k):
        ob=bpy.data.objects.new(n,mesh);sc.collection.objects.link(ob)
        mesh.materials.append(mat)
        vg=ob.vertex_groups.new(name=k);vg.add(list(range(len(mesh.vertices))),1,'REPLACE')
        ob.parent=rig
        ob.modifiers.new('Skin','ARMATURE').object=rig
        return ob
    def shape(n,loc,dim,mat,k,rad=0):
        b=bmesh.new()
        if rad<0:bmesh.ops.create_uvsphere(b,u_segments=24,v_segments=14,radius=.5)
        else:bmesh.ops.create_cube(b,size=1.0)
        for v in b.verts:v.co=Vector(loc)+Vector([x*y for x,y in zip(v.co,dim)])
        if rad>0:bmesh.ops.bevel(b,geom=list(b.edges),offset=rad,segments=5,affect='EDGES',profile=.5)
        b.normal_update()
        mesh=bpy.data.meshes.new(n);b.to_mesh(mesh);b.free()
        if rad<0:
            for p in mesh.polygons:p.use_smooth=True
        return skin(n,mesh,mat,k)
    shape('Pelvis',(0,0,.750),(.326,.211,.136),dark,'hips',.054)
    shape('Waist',(0,0,.841),(.227,.176,.124),jointmat,'spine',.042)
    shape('Chest',(0,0,1.015),(.342,.231,.292),shell,'chest',.078)
    shape('Collar',(0,0,1.178),(.154,.147,.077),dark,'neck',.023)
    shape('Helmet',(0,0,1.337),(.396,.263,.268),shell,'head',.092)
    shape('Screen',(0,-.101,1.337),(.344,.118,.199),dark,'head',.052)
    shape('Core',(0,-.114,1.023),(.179,.034,.085),dark,'chest',.016)
    for i in range(3):
        shape('LED'+str(i),(-.045+i*.045,-.135,1.024),(.023,.011,.032),[amber,snow,aqua][i],'chest',.005)
    def expr(obj,preset,center,factor):
        obj.shape_key_add(name='Basis')
        key=obj.shape_key_add(name=preset)
        for pt in key.data:
            pt.co.z=center+(pt.co.z-center)*factor
        bind=getattr(ext.vrm1.expressions.preset,preset).morph_target_binds.add()
        bind.node.mesh_object_name=obj.name;bind.index=key.name;bind.weight=1
    for s,h in [(-1,'right_'),(1,'left_')]:
        tint=amber if s==-1 else aqua
        eye=shape(h+'eye',(.073*s,-.163,1.357),(.036,.017,.063),tint,'head',-.1)
        if s<0:expr(eye,'blink_right',1.357,.12)
        shape(h+'speaker',(.195*s,0,1.33),(.042,.104,.133),tint,'head',.02)
        shape(h+'socket',(.191*s,0,1.128),(.117,.145,.140),tint,h+'shoulder',.048)
        shape(h+'sleeve',(.321*s,0,1.128),(.153,.106,.105),shell,h+'upper_arm',.028)
        shape(h+'hinge',(.409*s,0,1.128),(.085,.094,.089),jointmat,h+'lower_arm',-1)
        shape(h+'gauntlet',(.531*s,0,1.128),(.182,.130,.122),shell,h+'lower_arm',.032)
        shape(h+'band',(.604*s,0,1.128),(.028,.134,.127),tint,h+'lower_arm',.012)
        shape(h+'mitten',(.703*s,-.004,1.128),(.166,.112,.084),dark,h+'hand',.039)
        shape(h+'thumb',(.675*s,-.057,1.102),(.063,.058,.053),dark,h+'hand',-1)
        x=.103*s
        shape(h+'upper',(x,-.005,.566),(.134,.158,.287),shell,h+'upper_leg',.049)
        shape(h+'knee',(x,-.008,.409),(.12,.142,.132),jointmat,h+'lower_leg',-1)
        shape(h+'shin',(x,-.002,.261),(.144,.158,.245),shell,h+'lower_leg',.043)
        shape(h+'bootBand',(x,-.003,.177),(.148,.168,.046),tint,h+'lower_leg',.015)
        shape(h+'sock',(x,0,.12),(.115,.135,.092),dark,h+'foot',.025)
        shape(h+'boot',(x,-.038,.078),(.168,.261,.103),shell,h+'foot',.046)
        shape(h+'sole',(x,-.04,.024),(.173,.262,.048),dark,h+'foot',.020)
    mouth=shape('Mouth',(0,-.164,1.293),(.061,.014,.011),lip,'head',-1)
    expr(mouth,'aa',1.293,4.8)
    for k in ['Pin_Base','Pin_Mid']:
        p,a,b=bones[k];mesh=bmesh.new()
        from mathutils import Matrix
        axis=(b-a)
        m=Matrix.Translation((a+b)/2)@axis.to_track_quat('Z','Y').to_matrix().to_4x4()
        bmesh.ops.create_cone(mesh,cap_ends=True,cap_tris=False,segments=12,radius1=.009,radius2=.009,depth=axis.length+.004,matrix=m)
        data=bpy.data.meshes.new(k);mesh.to_mesh(data);mesh.free()
        skin(k+'Stem',data,dark,k)
    shape('Tip',(-.105,0,1.616),(.048,.048,.048),amber,'Pin_Tip',-1)
    # Cutout signal flag on character's left wrist. A round through-hole and a clipped corner.
    mask=material('FlagMask','14C4AD')
    img=bpy.data.images.new('Aperture',width=128,height=128,alpha=True)
    img.pixels=[p for j in range(128) for i in range(128) for p in (1.,1.,1.,float((i-64)**2+(j-65)**2>27**2 and i+j>25 and j-i>-103))]
    img.pack()
    mt=mask.vrm_addon_extension.mtoon1
    mt.pbr_metallic_roughness.base_color_texture.index.source=img
    mt.alpha_mode='MASK';mt.alpha_cutoff=.5;mt.double_sided=True
    m=bpy.data.meshes.new('Flag')
    m.from_pydata([(.48,.013,.856),(.63,.013,.856),(.63,.013,1.08),(.48,.013,1.08)],[],[(0,1,2,3)])
    uv=m.uv_layers.new(name='UVMap')
    for l,co in zip(uv.data,[(0,0),(1,0),(1,1),(0,1)]):l.uv=co
    skin('Flag',m,mask,'left_lower_arm')
    bpy.context.view_layer.update()
    for o in sc.objects:o.select_set(True)
    src=dict(bones={n:list(bones[n][1]) for n in humanoid},height=1.64,spring=['Pin_Base','Pin_Mid','Pin_Tip'],right='amber',left='mint',vrm_addon='4.10.5',blender=bpy.app.version_string)
    write('source.json',src)
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            sp=area.spaces.active;sp.overlay.show_overlays=False;sp.shading.color_type='MATERIAL'
            sp.region_3d.view_distance=3.05;sp.region_3d.view_location=(0,0,.82);sp.region_3d.view_perspective='ORTHO'
            sp.region_3d.view_rotation=(.70710678,.70710678,0,0)
    bpy.context.preferences.filepaths.save_version=0
    bpy.context.preferences.filepaths.file_preview_type='NONE'
    bpy.ops.wm.save_as_mainfile(filepath=str(D/'Relay.blend'))
    result=bpy.ops.export_scene.vrm(filepath=str(F),armature_object_name=rig.name,use_addon_preferences=False,export_invisibles=False,export_gltf_animations=False,ignore_warning=True)
    assert 'FINISHED' in result
    print('Written',F,F.stat().st_size)
if '--readback' in sys.argv:readback()
else:build()
