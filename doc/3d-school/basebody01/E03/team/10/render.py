"""Static local Cycles evidence for the Blender-evaluated N01 patches, in a neutral test material."""
import bpy, sys, os, resource, gc, time
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from trial import object_for, rss
from mathutils import Vector, Quaternion
IMAGE=HERE/'images'
def pointz(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
def setup(scene,part,view,deg,size,samples):
    a,b,c,x,t,r,z=frame(part)
    m=.018 if part=='elbow' else .024
    s=1. if part=='elbow' else -1.
    arm=Vector(t)
    delta=Quaternion(Vector(x),np.deg2rad(deg))@arm
    mid=np.array((delta-arm).normalized())
    center=b+m*mid
    # Looking along the hinge itself, and from +30 degrees around the vertical.
    direction=Vector(x if x[1]>0 else -x)
    if view=='oblique': direction=Quaternion(Vector((0,0,1)),np.deg2rad(-30*s))@direction
    cam=bpy.data.objects.new('Ortho | '+part,bpy.data.cameras.new('Review'))
    scene.collection.objects.link(cam)
    scene.camera=cam
    cam.data.type='ORTHO'
    cam.location=Vector(center)+.5*direction
    pointz(cam,center)
    cam.data.ortho_scale=.098 if part=='elbow' else .136
    cam.data.clip_start=.001
    # Same local lighting rig for all variants within a part, in BU.
    for name,offset,power,col,diameter in [
        ('Key',(.38*s,.38,.55),8.0,(1.,.93,.87),.50),
]:
        obj=bpy.data.objects.new(name,bpy.data.lights.new(name,'AREA'))
        scene.collection.objects.link(obj)
        obj.location=center+offset
        pointz(obj,b)
        obj.data.shape='DISK'
        obj.data.size=diameter
        obj.data.energy=power
        obj.data.color=col
    w=bpy.data.worlds.new('Slate')
    w.use_nodes=True
    w.cycles.sampling_method='NONE'
    w.node_tree.nodes.get('Background').inputs[0].default_value=(.052,.069,.104,1)
    w.node_tree.nodes.get('Background').inputs[1].default_value=.64
    scene.world=w
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.samples=samples
    scene.cycles.seed=107
    scene.cycles.use_denoising=False
    scene.cycles.use_adaptive_sampling=False
    scene.cycles.max_bounces=1
    scene.cycles.diffuse_bounces=0
    scene.cycles.glossy_bounces=0
    scene.render.resolution_percentage=100
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.color_depth='8'
    scene.render.image_settings.compression=32
    scene.render.threads_mode='FIXED';scene.render.threads=2
    scene.view_settings.view_transform='AgX'
    scene.render.film_transparent=False
    scene.render.use_persistent_data=False
    return cam
def clay():
    m=bpy.data.materials.new('E03 neutral clay')
    m.use_nodes=True
    sh=m.node_tree.nodes.new('ShaderNodeBsdfDiffuse')
    add=m.node_tree.nodes.new('ShaderNodeAddShader')
    fill=m.node_tree.nodes.new('ShaderNodeEmission')
    fill.inputs[0].default_value=(.105,.121,.15,1)
    m.node_tree.links.new(sh.outputs[0],add.inputs[0])
    m.node_tree.links.new(fill.outputs[0],add.inputs[1])
    m.node_tree.links.new(add.outputs[0],m.node_tree.nodes.get('Material Output').inputs[0])
    sh.inputs['Color'].default_value=(.76,.735,.68,1.)
    sh.inputs['Roughness'].default_value=.61
    return m

def render(part,modes,views,size,samples,test):
    deg=SAMPLES[part][-2]
    records=[]
    for view in views:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene=bpy.context.scene
        cam=setup(scene,part,view,deg,size,samples)
        ob=object_for(np.load(HERE/(part+'.npz')))
        ob.data.materials.append(clay())
        bpy.context.view_layer.update()
        for mode in modes:
            raw=np.load(HERE/f'{part}_{mode}.npz')
            posed=raw['a'+str(deg)]
            ob.data.vertices.foreach_set('co',posed.ravel())
            ob.data.update()
            bpy.context.view_layer.update()
            check=np.empty_like(posed)
            ob.data.vertices.foreach_get('co',check.ravel())
            assert np.array_equal(check,posed)
            name=f'{part}_{deg}_{mode}_{view}.png'
            path=(HERE/('proof_'+name)) if test else IMAGE/name
            scene.render.filepath=str(path)
            start=time.perf_counter()
            bpy.ops.render.render(write_still=True)
            records.append(dict(part=part,angle=deg,view=view,route=mode,file=path.relative_to(HERE).as_posix(),camera=np.array(cam.matrix_world).tolist(),ortho_scale=cam.data.ortho_scale,resolution=[size,size],samples=samples,seed=scene.cycles.seed,seconds=time.perf_counter()-start,process_peak_mib=rss(),geometry_sha256=hashlib.sha256(check).hexdigest(),png_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            print('RENDER',path.name,rss(),records[-1]['seconds'],flush=True)
            assert rss()<700
            gc.collect()
    return records
if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    IMAGE.mkdir(exist_ok=True)
    test='--test' in args
    records=[]
    for part in SAMPLES:
        if args[0] not in ('all',part): continue
        modes=['C3_DQ'] if test else ['C3_DQ','C2_DQ','A_LBS','A_DQ','B2_Cage','C_DQ','B_Cage']
        records+=render(part,modes,['side','oblique'],360 if test else 1024,16 if test else 40,test)
        out('proof.json' if test else 'renders_'+args[0]+'.json',records)
