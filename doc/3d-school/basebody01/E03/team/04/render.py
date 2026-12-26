"""Cycles technical clay comparison on the same N01 shoulder patch assembly."""
import sys,os,json,time,math
from pathlib import Path
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P))
from local import *

def material(name,col):
    m=bpy.data.materials.new(name);m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*col,1.)
    b.inputs['Roughness'].default_value=.74
    b.inputs['Specular IOR Level'].default_value=.2
    return m

def setup(scene,skin,shirt,draft=False):
    s=scene
    s.render.engine='CYCLES'
    s.cycles.device='CPU'
    s.cycles.samples=4 if draft else 20
    s.cycles.use_denoising=True
    s.cycles.seed=104
    s.cycles.max_bounces=3
    s.cycles.diffuse_bounces=2
    s.cycles.glossy_bounces=1
    s.render.resolution_x=s.render.resolution_y=480 if draft else 1000
    s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'
    s.render.image_settings.color_mode='RGB'
    s.render.film_transparent=False
    s.render.image_settings.color_depth='8'
    s.world=bpy.data.worlds.new('Neutral ambient')
    s.world.use_nodes=True
    n=s.world.node_tree.nodes.get('Background')
    n.inputs['Color'].default_value=(.17,.19,.23,1)
    n.inputs['Strength'].default_value=.70
    s.view_settings.view_transform='AgX'
    s.view_settings.look='AgX - Medium High Contrast'
    s.view_settings.exposure=.15
    target=Vector((.032,.084,.875))
    skin.data.materials.append(material('04 · N01 clay',(.47,.31,.29)))
    shirt.data.materials.append(material('04 · shirt clay',(.78,.79,.81)))
    for j,(point,energy,size) in enumerate([((.29,-.09,1.22),5.,.30),((.19,.42,1.03),1.8,.26),((-.29,.22,1.14),4.1,.26),((-.21,-.12,.8),1.2,.25)]):
        d=bpy.data.lights.new('Softbox '+str(j),'AREA');d.energy=energy;d.shape='DISK';d.size=size
        o=newobj(s,d,d.name);o.location=point
        o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()
    c=bpy.data.cameras.new('04 · Shoulder orthographic')
    c.type='ORTHO';c.lens=50;c.clip_start=.01;c.clip_end=10.
    o=newobj(s,c,c.name);s.camera=o
    bpy.context.view_layer.update()
    return o
def frame(cam,plane,angle):
    rot=math.radians(angle)
    look=Vector((math.cos(rot),math.sin(rot),-.14))
    target=Vector((.045,.086,.867))
    if plane=='front': target=Vector((.073,.082,.864))
    cam.location=target+look.normalized()*.6
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale=.156
    bpy.context.view_layer.update()

def draw(case,key,angle,draft=False):
    scene=blank(); r=armature(scene)
    fn=CASES[case]
    skin=patch(scene,r,'shoulder',fn);shirt=patch(scene,r,'shirt' if case=='D' else 'shirt_eval',fn)
    cam=setup(scene,skin,shirt,draft)
    if case=='E':repair([crown.install(o) for o in (skin,shirt)],requests[key])
    request(r,requests[key])
    frame(cam,'front' if key.startswith('front') else 'side',angle)
    out=P/('draft' if draft else 'review')/(case+'_'+key+'_'+str(angle)+'.png')
    out.parent.mkdir(exist_ok=True)
    scene.render.filepath=str(out)
    with np.load(P/'cache'/(case+'_'+key+'.npz')) as cache:
        err=[float(np.max(np.abs(sample(o)-cache[name]))) for name,o in zip(['skin','shirt'],[skin,shirt])]
        assert max(err)<1.e-6
    bpy.ops.render.render(write_still=True)
    return dict(path=str(out.relative_to(P)),case=case,key=key,angle=angle,engine='Cycles CPU',size=scene.render.resolution_x,spp=scene.cycles.samples,cam=np.array(cam.matrix_world).tolist(),scale=cam.data.ortho_scale,source_max_delta_BU=err,sha256=hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':
    if 'angles' in ARGS:
        for c,k,a in [('E','side90',145),('D','front90',65),('B','side8',10),('E','start',0)]:draw(c,k,a,True)
    elif 'corrective' in ARGS:
        for key in ['side45','side72','side90','side120','side145']:draw('E',key,0,True)
    elif 'test' in ARGS:
        for c,p,a in [('A','side90',0),('C','side90',0),('C','front90',65),('C','side155',0),('C','side8',10)]:
            draw(c,p,a,True)
    else:
        ledger=[]
        for key,a in [('side90',0),('side90',145),('side8',10),('side155',0),('front90',65)]:
            for c in 'CABD':
                ledger.append(draw(c,key,a))
                (P/'renders.json').write_text(json.dumps(ledger,indent=1,ensure_ascii=False)+'\n')
