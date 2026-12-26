"""Headless Blender. N01-local real Armature and Surface Deform with actual CPU evaluation."""
import bpy, sys, os, gc, time, resource, platform
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

def rss():
    return round(resource.getrusage(0).ru_maxrss / 2**20,3)
def putmesh(name,v,f):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(v.tolist(), [],f.tolist())
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj

def point_values(d,k,vals):
    x=d.attributes.new(k, 'INT', 'POINT')
    x.data.foreach_set('value', np.ascontiguousarray(vals,dtype=np.int32))
def object_for(data,cage=False):
    prefix='c_' if cage else ''
    obj = putmesh('Design' if cage else 'N01',data[prefix+'v'],data[prefix+'f'])
    point_values(obj.data,'N01_global_vid',data[prefix+'ids'])
    x=obj.data.attributes.new('N01_global_face','INT','FACE')
    x.data.foreach_set('value',np.ascontiguousarray(data[prefix+'faces'],dtype=np.int32))
    obj.data.polygons.foreach_set('use_smooth',np.ones(len(obj.data.polygons),dtype=bool))
    return obj
def rig(part):
    a,b,c,x,t,r,z=frame(part)
    ob=bpy.data.objects.new('Hinge',bpy.data.armatures.new('Hinge'))
    scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active=ob
    bpy.ops.object.mode_set(mode='EDIT')
    parent=ob.data.edit_bones.new('Proximal')
    parent.head=a
    parent.tail=b
    parent.align_roll(Vector(r))
    child=ob.data.edit_bones.new('Distal')
    child.head=b
    child.tail=c
    child.align_roll(Vector(z))
    child.parent=parent
    child.use_connect=True
    bpy.ops.object.mode_set(mode='OBJECT')
    assert np.linalg.norm(np.asarray(ob.data.bones['Distal'].matrix_local)[:3,0]-x)<1e-6
    return ob

def skin(ob,arm,weights,mode):
    vals=np.clip(weights,0,1).astype(np.float32)
    for name,w in [('Proximal',1.-vals),('Distal',vals)]:
        vg=ob.vertex_groups.new(name=name)
        full=np.flatnonzero(w==1.)
        if full.size: vg.add(full.tolist(),1.,'REPLACE')
        for i in np.flatnonzero((w>0)&(w<1)):
            vg.add([int(i)],float(w[i]),'REPLACE')
    md=ob.modifiers.new('Skin','ARMATURE')
    md.object=arm
    md.use_vertex_groups=True
    md.use_bone_envelopes=False
    md.use_deform_preserve_volume=mode!='A_LBS'
    return md
def bind(display,cage):
    md=display.modifiers.new('Cage surface','SURFACE_DEFORM')
    md.target=cage
    bpy.context.view_layer.objects.active=display
    bpy.context.view_layer.update()
    bpy.ops.object.surfacedeform_bind(modifier=md.name)
    bpy.context.view_layer.update()
    assert md.is_bound
    return md
def eval_mesh(display):
    g=bpy.context.evaluated_depsgraph_get()
    evaluated=display.evaluated_get(g)
    co=np.empty((len(evaluated.data.vertices),3),'f')
    evaluated.data.vertices.foreach_get('co',co.ravel())
    return co
def presentation(part,mode,arm,obj,samples):
    # Match the orthographic side camera, light and material used by render.py.
    from render import setup,clay
    cam=setup(scene,part,'side',samples[-2],1024,40)
    obj.data.materials.append(clay())
    for ob in scene.objects:
        if ob.type in ('LIGHT','CAMERA'):
            ob.hide_set(True)
    arm.show_in_front=True
    arm.data.display_type='STICK'
    arm.select_set(True)
    bpy.context.view_layer.objects.active=arm
    scene['route']=mode
    scene['scope']='N01 局部关节试件。蓝图点号与三角面序号保存在 N01_global_vid 和 N01_global_face。'
    scene['control']='第 1 帧为原姿，第 6 帧为压力试弯，第 7 帧为复位。隐藏 Hinge 可查看网格。'
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            sp=area.spaces.active
            sp.region_3d.view_location=cam.matrix_world@Vector((0,0,-.5))
            sp.region_3d.view_rotation=cam.rotation_euler.to_quaternion()
            sp.region_3d.view_distance=.18 if part=='elbow' else .26
            sp.region_3d.view_perspective='ORTHO'
            sp.overlay.show_floor=False
            sp.overlay.show_axis_x=sp.overlay.show_axis_y=False
            sp.overlay.show_cursor=False
            sp.clip_start=.001
            sp.shading.type='SOLID'
            sp.shading.color_type='SINGLE'
            sp.shading.single_color=(.78,.76,.71)
def run(part,mode,save_local,package_only=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene
    scene=bpy.context.scene
    raw=np.load(HERE/(part+'.npz'))
    arm=rig(part)
    obj=object_for(raw)
    pose=arm.pose.bones['Distal']
    pose.rotation_mode='XYZ'
    if mode.endswith('_Cage'):
        cage=object_for(raw,True)
        cage.hide_render=True
        cage.display_type='WIRE'
        cage.show_in_front=True
    start=time.perf_counter()
    if mode.endswith('_Cage'):
        skin(cage,arm,raw['wc2' if mode=='B2_Cage' else 'wc'],mode)
        bind(obj,cage)
    else:
        skin(obj,arm,raw['w_'+mode],mode)
    bpy.context.view_layer.update()
    setup=time.perf_counter()-start
    samples=SAMPLES[part]
    results={}
    acc=[]
    outpath=HERE/f'{part}_{mode}.npz'
    for i,deg in enumerate(samples):
        k='a'+str(deg) if i<len(samples)-1 else 'return'
        pose.rotation_euler[0]=np.deg2rad(deg)
        bpy.context.view_layer.update()
        results[k]=eval_mesh(obj)
        if mode.endswith('_Cage'): results['control_'+k]=eval_mesh(cage)
        assert len(results[k])==len(raw['v'])
        if deg==0: acc.append(float(norm(results[k]-raw['v']).max()))
    # alternate angles and force evaluation before reading all evaluated vertices
    times=[]
    for k in range(17):
        t=time.perf_counter()
        pose.rotation_euler[0]=np.deg2rad(60 if k%2 else 90)
        bpy.context.view_layer.update()
        eval_mesh(obj)
        times.append((time.perf_counter()-t)*1e3)
    if save_local:
        scene.frame_start=1
        scene.frame_end=len(samples)
        scene['scope']='Local N01 hinge only. Verts/faces carry original indices.'
        for i,deg in enumerate(samples):
            scene.timeline_markers.new(f'{deg}°', frame=i+1)
            pose.rotation_euler[0]=np.deg2rad(deg)
            pose.keyframe_insert(data_path='rotation_euler',index=0, frame=i+1)
        presentation(part,mode,arm,obj,samples)
        errors=[]
        ref=np.load(outpath) if package_only else results
        for j,deg in enumerate(samples):
            scene.frame_set(j+1)
            target=ref['a'+str(deg) if j<len(samples)-1 else 'return']
            errors.append(float(norm(eval_mesh(obj)-target).max()))
            assert errors[-1] < 1e-6
        scene.frame_set(len(samples)-1)
        bpy.context.preferences.filepaths.save_version=0
        path=HERE/f'local_{part}_{mode}.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
        info=dict(model=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),angles=samples,frame_vs_benchmark_max_BU=errors,default_frame=scene.frame_current,peak_mib=rss())
        print('PACKAGE',info,flush=True)
        assert rss()<700
        if package_only: return info
    np.savez_compressed(outpath,**results)
    stats=dict(setup_ms=setup*1000,median_ms=float(np.median(times[2:])),p95_ms=float(np.quantile(times[2:],.95)),process_high_water_mib=rss(),max_bind_error_BU=acc[0],max_return_error_BU=acc[-1],samples=samples,version=bpy.app.version_string)
    if mode.endswith('_Cage'):
        tree=BVHTree.FromPolygons(raw['c_v'].tolist(), raw['c_f'].tolist())
        separation=np.array([tree.find_nearest(Vector(x))[3] for x in raw['v']])
        stats['design_to_display_gap_BU']={k:float(np.quantile(separation,f)) for k,f in [('median',.5),('p95',.95),('max',1.)]}
        stats['surface_deform_bound']=True
    out(f'{part}_{mode}.json',stats)
    print('DONE',part,mode,stats,flush=True)
    assert rss()<700

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    deliveries=[]
    for part in SAMPLES:
        if args[0] in ('all',part):
            for m in ROUTES:
                if args[1] in ('all',m):
                    deliveries.append(run(part,m,'--save' in args,'--package-only' in args))
                    gc.collect()

    if '--package-only' in args: out('local_projects.json', deliveries)
