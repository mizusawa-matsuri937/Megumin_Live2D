"""A03 light coordinates plus compact K leg geometry. No high-poly input."""
import bpy,sys,json,numpy as np
from pathlib import Path
from mathutils import Matrix,Vector
HERE=Path(__file__).resolve().parent;E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
from shoes import build
from outfit import shader
from hair_check import _mesh,_compact
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.engine='CYCLES';s.view_settings.view_transform='Standard'
s.cycles.samples=10;s.cycles.use_denoising=True;s.cycles.max_bounces=2
s.render.resolution_x=1040;s.render.resolution_y=920;s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG';s.render.filepath=str(HERE)
s.world=bpy.data.worlds.new('Neutral');s.world.use_nodes=True;s.world.node_tree.nodes.get('Background').inputs[0].default_value=(.68,.73,.8,1.)
rig=json.load(open(E.parents[1]/'assembly03/qa/reopened.json'))['rig']['scenes']['01']
for name,d in rig['lights'].items():
    L=d['light'];lt=bpy.data.lights.new(name,L['type'])
    for k in ('shape','energy','size','size_y','color','spread','shadow_soft_size'):
        if hasattr(lt,k) and k in L:setattr(lt,k,L[k])
    ob=bpy.data.objects.new(name,lt);s.collection.objects.link(ob);ob.matrix_world=Matrix(d['matrix'])
x=np.load(E/'work/support_K.npz');v=x['body_v'];f=x['body_f']
v,f=_compact(v,f[v[f,2].min(1)<.24])
m=bpy.data.meshes.new('K');m.from_pydata(v,[],f.tolist());m.update()
m.polygons.foreach_set('use_smooth',np.ones(len(m.polygons),bool))
ob=bpy.data.objects.new('K',m);s.collection.objects.link(ob)
m.materials.append(shader('Skin',(225,180,159),.17,.34))
obs=build(s.collection)
dg=bpy.context.evaluated_depsgraph_get()
out={};meta={}
for i,o in enumerate([ob]+obs):
    e=o.evaluated_get(dg)
    a,b,c=_mesh(e)
    key='K' if i==0 else o['E01_side']+'_'+o.name.split('| ')[-1].split(' ')[0]+str(i)
    out[key+'_v']=a;out[key+'_f']=b
    meta[key]=dict(name=o.name,verts=len(a),tris=len(b),lo=a.min(0).tolist(),hi=a.max(0).tolist())
np.savez(HERE/'testmesh.pending.npz',**out)
(HERE/'testmesh.pending.npz').replace(HERE/'testmesh.npz')
(HERE/'parts.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
print('FILES',len(meta),flush=True)
if 'qa' in sys.argv:
    from geometry_qa import _inspect
    qa={}
    for o in obs:
        qa[o.name]={}
        for kind,ob in [('base',o),('sub',o.evaluated_get(dg))]:
            d=_inspect(ob.data,ob.matrix_world)
            qa[o.name][kind]=d
            print(o.name,kind,d['issues'],d['warnings'],d['signed_volume_BU3'],flush=True)
    (HERE/'quality.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2))
if 'render' in sys.argv:
    c=bpy.data.cameras.new('Test');c.type='ORTHO';c.clip_start=.005;c.ortho_scale=.227
    cam=bpy.data.objects.new('Camera',c);s.collection.objects.link(cam);s.camera=cam
    for k,eye,tar,scale in [
        ('front',(1,0,.13),(.043,0,.085),.25),
        ('iso',(1,1,.58),(.043,.067,.071),.234),
        ('outer',(0,1,0),(.047,.067,.078),.202),
        ('top',(1,.03,1.34),(.045,0,.031),.253),
        ('rear',(-1,0,.1),(.043,0,.08),.24),
        ('detail',(.57,1,.74),(.050,.067,.034),.175),
        ('sole',(0,0,-1),(.045,0,.0),.253)]:
        if k not in sys.argv and 'all' not in sys.argv:continue
        v=Vector(eye).normalized()
        cam.location=Vector(tar)+v*1.8;cam.rotation_euler=(-v).to_track_quat('-Z','Y').to_euler();c.ortho_scale=scale
        s.render.filepath=str(HERE/(k+'.png'))
        bpy.ops.render.render(write_still=True,scene=s.name)
