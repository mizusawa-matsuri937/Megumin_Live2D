"""Build or verify the reference-only Blender stage. No character mesh, animation or armature."""
import bpy,json,sys,math
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
D=Path(__file__).resolve().parents[1]/'rig'
rig=D/'School_S0.blend'
m=json.loads((D/'calibration.json').read_text())
s=bpy.context.scene
def save(name,payload):
    (D/name).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
def axes(loc,aim):
    return (Vector(aim)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
defs=[
    ('01_FRONT',(0,-4,.820),.820,1.80,'front'),
    ('02_RIGHT',(-4,0,.820),.820,1.80,'right'),
    ('03_BACK',(0,4,.820),.820,1.80,'back'),
    ('04_LEFT',(4,0,.820),.820,1.80,'left'),
    ('05_TOP',(0,0,5),.82,1.08,'top'),
    ('06_FULL',(0,-3.72,.82),.82,0,None),
    ('07_HALF',(0,-2.12,1.205),1.205,0,None)]
def build():
    assert '--factory-startup' in sys.argv and not bpy.data.filepath
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    for collection in list(bpy.data.collections):bpy.data.collections.remove(collection)
    for assets in (bpy.data.meshes,bpy.data.cameras,bpy.data.lights):
        for x in list(assets):assets.remove(x)
    def group(name):
        g=bpy.data.collections.new(name);s.collection.children.link(g);return g
    cams,lights,guides=group('01   Fixed cameras'),group('02   Studio lighting'),group('03   Candidate landmarks  (XZ only)')
    s.name='S0   School uniform   |   MEASURE ONLY'
    s.unit_settings.system='METRIC';s.unit_settings.scale_length=1.;s.unit_settings.length_unit='METERS'
    s.render.resolution_x=1536;s.render.resolution_y=2048;s.render.resolution_percentage=100
    s.render.pixel_aspect_x=1;s.render.pixel_aspect_y=1
    s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='8'
    s.render.film_transparent=True;s.render.engine='BLENDER_EEVEE'
    s.view_settings.view_transform='Standard';s.view_settings.exposure=0;s.view_settings.gamma=1
    s.view_settings.look='None';s.display_settings.display_device='sRGB'
    s.world=bpy.data.worlds.new('Neutral ambience')
    s.world.use_nodes=True
    s.world.node_tree.nodes.get('Background').inputs['Color'].default_value=(1,1,1,1)
    s.world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.45
    s.frame_start=1;s.frame_end=7
    def obj(n,data,group,loc):
        o=bpy.data.objects.new(n,data);group.objects.link(o);o.location=loc
        o.lock_location=o.lock_rotation=o.lock_scale=(True,True,True)
        return o
    for i,(name,loc,z,span,pic) in enumerate(defs,1):
        ca=bpy.data.cameras.new(name)
        ca.type='ORTHO' if span else 'PERSP';ca.sensor_fit='VERTICAL';ca.sensor_height=36;ca.lens=70
        if span:ca.ortho_scale=span
        ca.clip_start=.01;ca.clip_end=40;ca.passepartout_alpha=.98;ca.display_size=.1
        o=obj(name,ca,cams,loc);o.rotation_euler=axes(loc,(0,0,z)) if i!=5 else (0,0,0)
        o['target_z_m']=z
        if pic:
            path=D/(pic+'.png')
            im=bpy.data.images.load(str(path));im.pack();im.filepath='//'+path.name
            ca.show_background_images=True
            b=ca.background_images.new();b.image=im;b.alpha=1;b.frame_method='FIT';b.display_depth='BACK'
        mk=s.timeline_markers.new(name,frame=i);mk.camera=o
    for n,loc,power,diameter,color in [
        ('Key',(-2.5,-3.6,4),320,3.2,(1,.94,.89)),
        ('Fill',(2.4,-2.2,2.3),140,3,(.90,.95,1)),
        ('Rim',(.5,2.4,3.25),210,2.2,(1,.96,.92))]:
        light=bpy.data.lights.new(n,type='AREA');light.energy=power;light.shape='DISK';light.size=diameter;light.color=color
        o=obj(n,light,lights,loc);o.rotation_euler=axes(loc,(0,0,.95))
    for row in m['landmarks']:
        if row['id'] in ('ipd','brim_depth','brim_width'):continue
        o=obj('Z%04d  %s'%(row['candidate_mm'],row['label']),None,guides,(0,0,row['candidate_mm']/1000))
        o.empty_display_type='PLAIN_AXES';o.empty_display_size=.022;o['source']=row['grade'];o['note']=row['note']
    for side in ['R','L']:
        for part in ['shoulder','elbow','wrist']:
            pt=m['arms_xz'][side][part];x,z=pt['xz_mm']
            o=obj('PROJECTED '+part+'.'+side,None,guides,(x/1000,0,z/1000))
            o.empty_display_type='CIRCLE';o.rotation_euler=(math.pi/2,0,0)
            o.empty_display_size=.001*pt['estimated_pick_radius_px']*m['views']['front']['mm_per_px']
            o['depth']='Y unknown. Not a bone joint.'
    guides.hide_render=True;guides.hide_viewport=True
    s.camera=bpy.data.objects['01_FRONT'];s.frame_set(1)
    notes=bpy.data.texts.new('READ ME | Stage 0')
    notes.write('校服第 0 阶段 / 仅供相机和标定复核\n时间轴第 1…5 帧分别为正面、角色右、背、角色左、顶视。前四张为图 01 的等高标尺，顶视只示跨度。\n第 6 和 7 帧为预留的透视镜头，无模型时为空。背景图只在相机视图可见。F12 不输出参考板。\n数值为候选。03 集合只含二维投影位置，未推断骨架深度。保留此文件，后续在副本中工作。')
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                v=area.spaces.active;v.overlay.show_overlays=False;v.show_gizmo=False;v.camera=s.camera
                v.region_3d.view_perspective='CAMERA';v.region_3d.view_camera_zoom=0
    bpy.context.preferences.filepaths.file_preview_type='NONE';bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(rig),relative_remap=False)
def verify():
    assert Path(bpy.data.filepath).resolve()==rig.resolve()
    assert not [o for o in s.objects if o.type in ('MESH','ARMATURE')]
    assert len(s.timeline_markers)==7 and len(bpy.data.cameras)==7
    assert s.render.resolution_x==1536 and s.render.resolution_y==2048
    assert s.unit_settings.scale_length==1 and s.unit_settings.system=='METRIC'
    checks=[]
    for i,(name,loc,z,span,pic) in enumerate(defs,1):
        s.frame_set(i);bpy.context.view_layer.update();o=s.camera;d=o.data
        assert o.name==name,(o.name,name)
        assert all(o.lock_rotation) and all(o.lock_location) and d.sensor_fit=='VERTICAL'
        assert (o.location-Vector(loc)).length<1e-5
        def uv(x,y,z):
            p=world_to_camera_view(s,o,Vector((x,y,z)))
            return [round(p.x*1536,4),round((1-p.y)*2048,4)]
        center=uv(0,0,z);assert math.dist(center,(768,1024))<.01
        r=dict(name=o.name,frame=i,type=d.type,location_m=list(loc),target_m=[0,0,z],
               view_axis=list(o.matrix_world.to_quaternion()@Vector((0,0,-1))),sensor_fit=d.sensor_fit,center_px=center)
        if pic:
            img=d.background_images[0].image
            assert img.packed_file and tuple(img.size)==(1536,2048)
            assert abs(d.ortho_scale-span)<1e-6 and d.background_images[0].frame_method=='FIT'
            r.update(packed=img.name,ortho_height_m=span,ortho_width_m=span*.75)
        if i<=4:
            foot=uv(0,0,0);top=uv(0,0,1.64)
            assert abs(foot[1]-2048*1.72/1.8)<.01 and abs(top[1]-2048*.08/1.8)<.01
            delta=[(-.10,0),(0,-.10),(.10,0),(0,.10)][i-1]
            sample=uv(*delta,z)[0];assert (sample<768 if i in (1,3) else sample>768)
            r.update(sole_px=foot,apex_px=top,mm_per_pixel=1800/2048)
        if i==5:
            assert uv(.1,0,0)[0]>768 and uv(0,.1,0)[1]<1024
        if i>=6:
            r.update(lens_mm=d.lens,sensor_height_mm=d.sensor_height,apex_px=uv(0,0,1.64),sole_px=uv(0,0,0))
            assert d.lens==70 and d.sensor_height==36 and 0<r['apex_px'][1]<400
            assert r['sole_px'][1]<2048 if i==6 else r['sole_px'][1]>2048
        checks.append(r)
    assert len([x for x in s.objects if x.type=='EMPTY'])==24
    save('cameras.json',dict(resolution=[1536,2048],engine=s.render.engine,film_transparent=s.render.film_transparent,
        display=s.display_settings.display_device,view=s.view_settings.view_transform,look=s.view_settings.look,
        exposure=s.view_settings.exposure,gamma=s.view_settings.gamma,world_strength=s.world.node_tree.nodes.get('Background').inputs['Strength'].default_value,
        lights={o.name:dict(location=list(o.location),power_w=o.data.energy,size=o.data.size,color_linear=list(o.data.color)) for o in s.objects if o.type=='LIGHT'},
        cameras=checks,projection_verified=True,character_meshes=0))
    print('PASS 7 cameras / 5 packed plates / 24 registration marks / no model geometry')
if '--verify' in sys.argv:verify()
else:build()
