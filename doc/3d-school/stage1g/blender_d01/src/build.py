"""Blender 5.3, background factory session. Args: approved R3.glb, packed mask PNG, destination.blend."""
import bpy as b, math, sys, json, hashlib
from pathlib import Path
from mathutils import Vector, Matrix
SOURCE='a017f1d17baa429fc72e21dac2c29ab8dcbfc5aaf3692d08f1835bc775104708'
ATLAS='5c97715d9b6cb15e3868bc552c879bccefa2f47f4abb27bec58eea4d8ba72e46'
def sha(x):return hashlib.sha256(x).hexdigest()
glb,regions,dst=[Path(x).resolve() for x in sys.argv[sys.argv.index('--')+1:]]
assert not dst.exists() and dst.suffix=='.blend' and dst.parent.is_dir()
assert sha(glb.read_bytes())==SOURCE
assert sha(regions.read_bytes())=='a1aa14c56791beffff82223d75ec956829d0e26561435c177da22f6596c5c122'
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
r=b.ops.import_scene.gltf(filepath=str(glb),import_pack_images=True,merge_vertices=False,import_shading='NORMALS',import_select_created_objects=True)
assert 'FINISHED' in r
o=next(x for x in s.objects if x.type=='MESH')
m=o.data
original=o.material_slots[0].material
atlas=next(n.image for n in original.node_tree.nodes if n.type=='TEX_IMAGE')
assert m.has_custom_normals and (len(m.vertices),len(m.polygons),len(m.loops))==(2477769,4823456,14470368)
assert sha(atlas.packed_file.data)==ATLAS and atlas.colorspace_settings.name=='sRGB'

def collection(name):
    col=b.data.collections.new(name);s.collection.children.link(col)
    return col

def setup(s,common_world=None):
    s.render.engine='CYCLES';s.cycles.device='CPU'
    r=s.render;r.resolution_x=1100;r.resolution_y=1350;r.resolution_percentage=100
    r.image_settings.file_format='PNG';r.image_settings.color_mode='RGB';r.image_settings.color_depth='8';r.film_transparent=False
    r.threads_mode='FIXED';r.threads=10
    s.cycles.samples=24;s.cycles.use_denoising=True;s.cycles.denoising_use_gpu=False
    s.cycles.use_adaptive_sampling=True;s.cycles.adaptive_threshold=.026;s.cycles.adaptive_min_samples=8
    s.cycles.preview_samples=16;s.cycles.use_preview_denoising=True
    s.cycles.max_bounces=2;s.cycles.diffuse_bounces=1;s.cycles.glossy_bounces=1;s.cycles.transmission_bounces=0
    s.cycles.sample_clamp_indirect=2.5;s.cycles.use_animated_seed=False;s.cycles.seed=71
    s.view_settings.view_transform='Standard';s.view_settings.look='None'
    if common_world:
        s.world=common_world
        return common_world
    world=b.data.worlds.new('Studio • neutral fill');s.world=world
    nt=world.node_tree;nd=nt.nodes;nd.clear()
    light=nd.new('ShaderNodeLightPath');light.location=(-540,40)
    env=nd.new('ShaderNodeBackground');env.location=(-240,0);env.inputs[0].default_value=(1,.962,.945,1);env.inputs[1].default_value=.58;env.label='Soft fill'
    bg=nd.new('ShaderNodeBackground');bg.location=(-240,-165);bg.inputs[0].default_value=(.703,.731,.790,1);bg.label='Studio grey'
    mx=nd.new('ShaderNodeMixShader');mx.location=(0,40)
    out=nd.new('ShaderNodeOutputWorld');out.location=(260,40)
    nt.links.new(light.outputs['Is Camera Ray'],mx.inputs[0]);nt.links.new(env.outputs[0],mx.inputs[1]);nt.links.new(bg.outputs[0],mx.inputs[2]);nt.links.new(mx.outputs[0],out.inputs[0])
    return world

def light(target,name,pos,energy,size,col,h=0):
    lamp=b.data.lights.new(name,'AREA')
    lamp.energy=energy;lamp.color=col;lamp.shape='RECTANGLE' if h else 'DISK'
    lamp.size=size
    if h:lamp.size_y=h
    ob=b.data.objects.new(name,lamp);lights.objects.link(ob);ob.location=pos
    ob.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    ob.hide_select=True
    return ob

def aim(name,yaw,pitch,fov=1.065,center=(0,.000244140625,.4903564453125)):
    a,h=map(math.radians,(yaw,pitch))
    ca,sa=math.cos(a),math.sin(a);ch,sh=math.cos(h),math.sin(h)
    x=Vector((-sa,ca,0));y=Vector((-ca*sh,-sa*sh,ch));z=Vector((ca*ch,sa*ch,sh))
    mat=Matrix((x,y,z)).transposed().to_4x4();mat.translation=Vector(center)+z*2.15
    lens=b.data.cameras.new(name);lens.type='ORTHO';lens.ortho_scale=fov;lens.lens=72;lens.clip_start=.02;lens.clip_end=15;lens.display_size=.07;lens.passepartout_alpha=1.
    cam=b.data.objects.new(name,lens);cameras.objects.link(cam);cam.matrix_world=mat;cam.hide_select=True
    return cam

def rig():
    global lights,cameras
    lights=collection('02   Studio   |   Softboxes')
    cameras=collection('03   Cameras   |   Ortho')
    target=(.085,0,.57)
    light(target,'01   Key   |   Soft overhead',(1.58,-.87,1.74),21.0,2.3,(1,.965,.947))
    light(target,'02   Fill   |   Eye level',(1.45,.94,.68),10.0,1.85,(.91,.951,1))
    light(target,'03   Edge   |   Crown',(-1.0,.94,1.65),12.5,1.95,(1,.902,.854),1.10)
    light(target,'04   Edge   |   Locks',(-.92,-1.14,.84),10.0,.58,(.79,.858,1),1.4)
    views=[('front', '01    Front',0,0),('m45','02    Left camera   −45',-45,0),('p45','03    Right camera   +45',45,0),('m90','04    Left camera   −90',-90,0),('p90','05    Right camera   +90',90,0),('up','06    From above   25',0,25),('down','07    From below   25',0,-25),('back','08    Back   180',180,0)]
    cams={k:aim(name,yaw,pitch) for k,name,yaw,pitch in views}
    cams['face']=aim('09    Portrait',0,0,.658,(.21,.000244,.568))
    cams['look']=aim('10    Cheek   −13 / −14',-13,-14,.644,(.21,.000244,.548))
    s.camera=cams['front']
    return cams

# Each finish is real shading on the same static model and the same texture coordinates.
def node(tree,kind,name,xy,w=175):
    n=tree.nodes.new(kind);n.name=name;n.label=name;n.location=xy;n.width=w
    return n

def link(tree,src,out,dst,inp):
    tree.links.new(src.outputs[out],dst.inputs[inp])

def shadegroup(tree,key,title,loc,tint,gamma,fill,rough,spec,sat=1.,aniso=0):
    # Balance ambient colour with diffuse reflectance instead of double lighting the illustration.
    g=b.data.node_groups.new('04 | '+key+' | '+title,'ShaderNodeTree')
    inf=g.interface
    def io(label,kind,default=None,limit=1.):
        a=inf.new_socket(name=label,in_out='INPUT',socket_type=kind)
        if default!=None:a.default_value=default
        if kind=='NodeSocketFloat':a.min_value=0.;a.max_value=limit
        return a
    io('R3 Color','NodeSocketColor')
    io('Tint','NodeSocketColor',tuple(tint)+(1.,))
    io('Contrast','NodeSocketFloat',gamma,2.)
    io('Saturation','NodeSocketFloat',sat,2.)
    io('Soft fill','NodeSocketFloat',fill)
    io('Roughness','NodeSocketFloat',rough)
    io('Specular','NodeSocketFloat',spec)
    if aniso:io('Anisotropy','NodeSocketFloat',aniso)
    inf.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
    pin=node(g,'NodeGroupInput','Original + controls',(-1000,225),195)
    tintn=node(g,'ShaderNodeMixRGB','Pigment tint',(-720,260));tintn.blend_type='MULTIPLY';tintn.inputs[0].default_value=1.
    link(g,pin,'R3 Color',tintn,1);link(g,pin,'Tint',tintn,2)
    vib=node(g,'ShaderNodeHueSaturation','Chroma',(-480,260))
    link(g,tintn,0,vib,'Color');link(g,pin,'Saturation',vib,'Saturation')
    gn=node(g,'ShaderNodeGamma','Colour curve',(-250,260))
    link(g,vib,0,gn,'Color');link(g,pin,'Contrast',gn,'Gamma')
    basal=node(g,'ShaderNodeMixRGB','Diffuse share',(-20,260))
    basal.blend_type='MIX';basal.inputs[2].default_value=(0,0,0,1)
    link(g,pin,'Soft fill',basal,0);link(g,gn,0,basal,1)
    bs=node(g,'ShaderNodeBsdfPrincipled','04  '+title,(280,260),255)
    link(g,basal,0,bs,'Base Color');link(g,pin,'Roughness',bs,'Roughness')
    link(g,pin,'Specular',bs,'Specular IOR Level')
    link(g,gn,0,bs,'Emission Color');link(g,pin,'Soft fill',bs,'Emission Strength')
    if aniso:
        bs.inputs['Specular Tint'].default_value=(.67,.56,.58,1.)
        t=node(g,'ShaderNodeTangent','Around crown  /  Z',(-30,-245))
        t.direction_type='RADIAL';t.axis='Z'
        link(g,t,0,bs,'Tangent');link(g,pin,'Anisotropy',bs,'Anisotropic')
    out=node(g,'NodeGroupOutput','Shaded',(635,255));link(g,bs,0,out,0)
    block=node(tree,'ShaderNodeGroup',title,loc,228);block.node_tree=g
    block.use_custom_color=True
    block.color={'01':(.39,.24,.21),'02':(.24,.30,.37),'03':(.39,.12,.15),'04':(.25,.16,.16)}[key]
    return block

def material(region_file):
    mask=b.data.images.load(str(region_file),check_existing=False)
    mask.colorspace_settings.name='Non-Color';mask.name='04  Regions  |  Hair . Iris . Sclera'
    mask.pack()
    paint=b.data.materials.new('04  D01   |   Soft studio')
    paint.cycles.emission_sampling='NONE'
    nt=paint.node_tree;nt.nodes.clear()
    uv=node(nt,'ShaderNodeUVMap','R3  UV',(-1270,120));uv.uv_map=m.uv_layers[0].name
    pigment=node(nt,'ShaderNodeTexImage','R3  •  original colour',(-1020,540),240)
    pigment.image=atlas;pigment.interpolation='Linear'
    reg=node(nt,'ShaderNodeTexImage','D01  •  regions',(-1020,55),240);reg.image=mask
    link(nt,uv,'UV',pigment,'Vector');link(nt,uv,'UV',reg,'Vector')
    rgb=node(nt,'ShaderNodeSeparateColor','Hair / Iris / Sclera',(-690,-250),192)
    rgb.mode='RGB';link(nt,reg,0,rgb,0)
    params=[
        ('01','Skin & lines',(.998,.998,.997),1.002,.30,.765,.12,1.,0.),
        ('02','Eye whites',(1.,1.,1.),1.,.385,.57,.085,.98,0.),
        ('03','Ruby irises',(1.01,.978,1.),1.01,.415,.4,.098,1.03,0.),
        ('04','Chestnut hair',(.764,.842,.895),1.084,.105,.525,.225,.90,.41)]
    groups=[]
    for i,row in enumerate(params):
        k,title,*p=row
        n=shadegroup(nt,k,title,(-370,745-i*345),*p)
        link(nt,pigment,0,n,0);groups.append(n)
    surf=groups[0]
    for j,(r,title) in enumerate([(2,'Eye whites'),(1,'Iris'),(0,'Hair')]):
        mx=node(nt,'ShaderNodeMixShader',title+'  mask',(15+234*j,420-235*j))
        link(nt,rgb,r,mx,0);link(nt,surf,0,mx,1);link(nt,groups[j+1],0,mx,2)
        surf=mx
    target=node(nt,'ShaderNodeOutputMaterial','D01   Output',(735,-50));link(nt,surf,0,target,'Surface')
    for n in nt.nodes:n.select=False
    nt.nodes.active=pigment;pigment.select=True
    return paint,groups,mask

def arrange(scenes,main,base,cams,mask):
    b.context.preferences.filepaths.file_preview_type='NONE'
    b.context.preferences.filepaths.save_version=0
    for sc in scenes:
        sc.unit_settings.system='NONE'
        sc.render.filepath='//../review/manual/'
        sc.render.use_persistent_data=False
        sc.frame_start=1;sc.frame_end=10;sc.frame_set(1)
        sc.camera=cams['front']
        for i,(key,camera) in enumerate(cams.items(),1):
            mark=sc.timeline_markers.new(camera.name,frame=i);mark.camera=camera
        sc['01 source']='Megumin_04_Head_R3.glb  /  '+SOURCE
        sc['02 limits']='Original dimensions. No physical scale assignment. No rig. No topology change.'
        sc['03 views']='1 Front | 2–3 oblique | 4–5 side | 6 above | 7 below | 8 back | 9 face | 10 user angle'
    atlas.filepath_raw='//textures/R3_color.png'
    mask.filepath_raw='//textures/D01_regions.png'
    for im in (atlas,mask):
        assert im.packed_file and im.size[:]==(4096,4096)
        for item in im.packed_files:item.filepath=im.filepath_raw
    b.context.window.scene=s
    b.context.view_layer.objects.active=main
    main.select_set(True)
    for area in b.context.screen.areas:
        if area.type=='VIEW_3D':
            space=area.spaces.active
            space.clip_start=.008;space.clip_end=35
            space.overlay.show_overlays=False;space.show_gizmo=True
            vr=space.region_3d
            vr.view_location=Vector((0,.000244140625,.4903564))
            vr.view_distance=1.47
            vr.view_rotation=cams['front'].matrix_world.to_quaternion()
            vr.view_perspective='ORTHO'
            space.shading.type='MATERIAL'
            space.shading.use_scene_world_render=True
            space.shading.use_scene_lights_render=True
            space.shading.use_scene_world=True
            space.shading.use_scene_lights=True
            space.shading.color_type='TEXTURE'
        elif area.type=='PROPERTIES':
            area.spaces.active.context='MATERIAL'
    b.context.view_layer.update()
    assert base.data!=main.data

s.name='D01   |   Studio finish'
world=setup(s)
cams=rig()
# Keep the original mesh and material as a second, protected scene. The light
# rig and the cameras alone are linked, giving both heads the same conditions.
reference=b.data.scenes.new('R3   |   Imported material')
setup(reference,common_world=world)
refcol=b.data.collections.new('01   R3   |   Original')
reference.collection.children.link(refcol)
for col in [cameras,lights]:reference.collection.children.link(col)
base=o.copy();base.data=m.copy()
base.name='04   R3   |   Original head';base.data.name='04   R3   |   Imported triangles'
refcol.objects.link(base)
base.hide_select=True
original.name='04   R3   |   Tripo original'
o.name='04   D01   |   Editable head';m.name='04   D01   |   Native triangles'
if o.users_collection[0]!=s.collection:
    o.users_collection[0].name='01   D01   |   Editable'
else:
    root=collection('01   D01   |   Editable')
    root.objects.link(o);s.collection.objects.unlink(o)
paint,groups,mask=material(regions)
m.materials[0]=paint
# Freeze the reference image independently from the active painting slots.
baselineImage=atlas.copy()
baselineImage.name='R3   |   Archived colour'
if not baselineImage.packed_file:
    baselineImage.pack(data=atlas.packed_file.data,data_len=len(atlas.packed_file.data))
baselineImage.filepath_raw='//textures/R3_reference.png'
for f in baselineImage.packed_files:f.filepath=baselineImage.filepath_raw
next(x for x in original.node_tree.nodes if x.type=='TEX_IMAGE').image=baselineImage
assert sha(baselineImage.packed_file.data)==ATLAS
assert base.material_slots[0].material==original and o.material_slots[0].material==paint
arrange((s,reference),o,base,cams,mask)
for sc in (s,reference):
    sc.cycles.preview_samples=12
    sc.render.use_persistent_data=False
    sc.render.resolution_percentage=100
    sc.view_layers[0].name='Head'
info=b.data.texts.new('READ ME   •   04')
info.write('''惠惠 04 ｜ 红魔校服脱帽头部 ｜ Blender 精修 D01

场景选择器可切换 D01（编辑版）和 R3（导入对照）。二者的网格、材质、底色各自独立，共用相机与布光。
默认使用正交观察。按 Z 选择渲染可预览 Cycles，F12 查看当前机位。按小键盘 0 切换相机。

在时间线上选择 1 到 10 帧即可换机位。数字代表观察位置，不改变头部造型。
1 正面    2 −45°    3 +45°    4 −90°    5 +90°    6 俯视    7 仰视    8 背面    9 正面特写    10 下颌检查

D01 着色器包含 Skin & lines、Eye whites、Ruby irises 和 Chestnut hair 四组参数。
在着色器编辑器按 Home 看完整节点。Soft fill 用于抬升深阴影。头发可单独调节 Anisotropy。
原图与分区蒙版已经打包。D01 底色在本轮未重绘。尚未拆分眼球或发束，也没有改动轮廓和拓扑。
工程沿用导入尺度，无现实身高含义。保留 R3 原生高密网格，编辑前建议另存副本。
''')
s['04 region_mask_sha256']=sha(mask.packed_file.data)
print('Project ready:',[(sc.name,len(sc.objects),sc.camera.name) for sc in b.data.scenes],flush=True)
assert not b.utils.blend_paths(absolute=False,packed=False)
b.ops.wm.save_as_mainfile(filepath=str(dst),check_existing=False,compress=True,relative_remap=False)
