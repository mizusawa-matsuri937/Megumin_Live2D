from pathlib import Path
import bpy,sys,numpy as np,json
from mathutils import Vector
from mathutils.bvhtree import BVHTree
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parents[1]/'src'),str(here)]
from feet import *
from boot_sections import boot,plane
from geometry_qa import _inspect,_read
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.world=bpy.data.worlds.new("Neutral")
scene.world.color=(.58,.65,.74)
def look(o):
    o.rotation_euler=(Vector((.047,.067,.06))-o.location).to_track_quat('-Z','Y').to_euler()
def light(p,w,s):
    d=bpy.data.lights.new('Key','AREA');d.energy=w;d.shape='DISK';d.size=s
    o=bpy.data.objects.new(d.name,d);scene.collection.objects.link(o);o.location=p;look(o)
light((.1,-.13,.4),3,.1)
light((.28,.28,.19),1,.14)
light((-.15,.1,.28),1,.12)
light((-.016,.15,-.33),1.8,.15)
cam=bpy.data.cameras.new('Inspection');cam.type='ORTHO';cam.ortho_scale=.166;cam.clip_start=.01
camera=bpy.data.objects.new('Inspection',cam);scene.collection.objects.link(camera);scene.camera=camera
scene.render.engine='CYCLES';scene.cycles.samples=8;scene.cycles.use_denoising=True
scene.render.resolution_x=800;scene.render.resolution_y=720;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
for sign in (1,-1):
    name='L' if sign>0 else 'R'
    V,F=foot(sign)
    m=bpy.data.meshes.new(name);m.from_pydata(V,[],F);m.update();ob=bpy.data.objects.new(name,m);scene.collection.objects.link(ob)
    m.polygons.foreach_set('use_smooth',np.ones(len(m.polygons),bool))
    sub=ob.modifiers.new('2','SUBSURF');sub.levels=sub.render_levels=2
    bpy.context.view_layer.update()
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    checks={}
    X,f,J=boot(sign);tree=BVHTree.FromPolygons(X.tolist(),f.tolist(),all_triangles=True)
    for label,mesh in [('control',m),('subdiv2',ev.data)]:
        d=checks[label]=_inspect(mesh,ob.matrix_world)
        p=_read(mesh.vertices,'co',3,np.float32)
        tri=_read(mesh.loop_triangles,'vertices',3)
        field=np.array([tree.find_nearest(q)[-1] for q in p])
        d['closest_sample_to_boot']=dict(index=int(field.argmin()),position=p[field.argmin()].tolist(),distance_BU=float(field.min()))
        d['boot_crossings']=len(tree.overlap(BVHTree.FromPolygons(p.tolist(),tri.tolist(),all_triangles=True)))
        print(name,label,d['issues'],d['warnings'],d['max_adjacent_angle_deg'],d['closest_sample_to_boot'],d['boot_crossings'],d['bbox_BU'])
        if d['self_intersections']:print(d['locations']['self_intersections'][:1])
        d['flat_sole']={}
        for section,(x0,x1) in dict(heel=(-.02,.03),arch=(.039,.045),ball=(.06,.075),toes=(.085,.12)).items():
            pts=p[(p[:,0]>=x0)&(p[:,0]<=x1)]
            q=pts[pts[:,2]<pts[:,2].min()+.00001]
            d['flat_sole'][section]=dict(min_z=float(pts[:,2].min()),samples=len(q),center_BU=q.mean(0).tolist(),bounds_BU=[q.min(0).tolist(),q.max(0).tolist()])
    (here/(name+'.json')).write_text(json.dumps(checks,indent=2))
    if sign>0 and 'render' in sys.argv:
        for label,p in [('outside',(.047,.48,.06)),('inside',(.047,-.36,.06)),('front',(.4,.067,.131)),('threequarter',(.34,.26,.36)),('top',(.051,.067,.59)),('sole',(.051,.067,-.51)),('rear',(-.5,.067,.07))]:
            camera.location=p;look(camera)
            scene.render.filepath=str(here/(label+'.png'))
            bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(ob,do_unlink=True)
