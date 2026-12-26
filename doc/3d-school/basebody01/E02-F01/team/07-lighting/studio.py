"""Local F01 studio. Cycles only, no compositing, no edits to input meshes or source scenes.

All camera dimensions in BU after subtracting (0,.0667,.018) from the left limb.
The comparison views share the F01 source scale of 0.00025 BU per pixel.
"""
import sys
from math import radians, sin, cos
from pathlib import Path

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
P=HERE.parents[1]
W=P/'work'
sys.path.insert(0,str(P/'src'))
import plate as base

AX=base.AX
CROP=base.CROP
PITCH={'front':1.25,'back':2.25,'inner':0.}
PIVOT={'front':.095,'back':.010,'inner':0.}
angles=base.angles
BG=(.891,.884,.9,1)

def metal(s):
    prefs=bpy.context.preferences.addons['cycles'].preferences
    devices=prefs.get_devices_for_type('METAL')
    assert any(d.type=='METAL' for d in devices), 'Metal device unavailable'
    prefs.compute_device_type='METAL'
    for d in devices:
        d.use=d.type=='METAL'
    s.cycles.device='GPU'
    print('METAL',[d.name for d in devices if d.use], flush=True)

def scenestudy(name):
    s=bpy.data.scenes.new(name)
    s.render.engine='CYCLES'
    s.render.image_settings.file_format='PNG'
    s.render.image_settings.color_mode='RGB'
    s.cycles.max_bounces=5
    s.cycles.diffuse_bounces=3
    s.cycles.use_denoising=True
    s.cycles.adaptive_threshold=.010
    s.cycles.adaptive_min_samples=8
    s.render.resolution_percentage=100
    s.render.use_persistent_data=True
    s.view_settings.view_transform='Standard'
    s.world=bpy.data.worlds.new(name+' · studio')
    s.world.use_nodes=True
    nt=s.world.node_tree
    bg=nt.nodes.get('Background')
    bg.inputs[0].default_value=BG
    bg.inputs[1].default_value=1
    for key,co,power,size in [
        ('Key',(.40,-.42,.41),1.49,.78),
        ('Fill',(.38,.42,.31),1.30,.81),
        ('Lift',(-.38,-.34,.38),1.28,.83),
        ('Return',(-.44,.34,.32),1.11,.86)]:
        l=bpy.data.lights.new('F01 • '+key,'AREA')
        l.shape='DISK'
        l.size=size
        l.energy=power
        ob=bpy.data.objects.new(l.name,l)
        s.collection.objects.link(ob)
        ob.location=co
        ob.rotation_euler=(Vector((.034,0,.08))-ob.location).to_track_quat('-Z','Y').to_euler()
    return s

def shader(name,white=False):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    t=mat.node_tree
    n=t.nodes
    link=t.links.new
    bs=n.get('Principled BSDF')
    bs.inputs['Roughness'].default_value=.78
    bs.inputs['Specular IOR Level'].default_value=.095
    if white:
        bs.inputs['Base Color'].default_value=(.64,.655,.671,1)
        return mat
    def node(ty,x,y):
        a=n.new('ShaderNode'+ty)
        a.location=(x,y)
        return a
    attr=node('Attribute',-1150,280)
    attr.attribute_name='F01 Nail'
    split=node('SeparateXYZ',-950,280)
    link(attr.outputs['Vector'],split.inputs[0])
    edge=node('LayerWeight',-1180,-80)
    ramp=node('ValToRGB',-940,-80)
    pts=[(0,(.551,.463,.398,1)),(.63,(.478,.376,.314,1)),
         (.76,(.455,.35,.287,1)),(.94,(.27,.194,.149,1))]
    for k,(pos,color) in enumerate(pts):
        e=ramp.color_ramp.elements[k] if k<2 else ramp.color_ramp.elements.new(pos)
        e.position=pos
        e.color=color
    link(edge.outputs['Facing'],ramp.inputs[0])
    value=ramp.outputs[0]
    for i,c in enumerate([(.541,.420,.358,1),(.373,.236,.171,1),(.566,.465,.382,1)]):
        m=node('MixRGB',-590+i*174,220-i*55)
        link(split.outputs[i],m.inputs[0])
        link(value,m.inputs[1])
        m.inputs[2].default_value=c
        value=m.outputs[0]
    link(value,bs.inputs['Base Color'])
    link(value,bs.inputs['Emission Color'])
    # Reference-style flat fill on primary rays only. It cannot cast colored light on the set.
    ray=node('LightPath',-590,-380)
    strength=node('Math',-280,-390)
    strength.operation='MULTIPLY'
    # A smooth vertical studio fill compensates for the darkening by the floor.
    geo=node('NewGeometry',-1220,-460)
    split_pos=node('SeparateXYZ',-1040,-460)
    fill=node('MapRange',-800,-440)
    fill.interpolation_type='SMOOTHSTEP'
    fill.inputs['From Min'].default_value=.006
    fill.inputs['From Max'].default_value=.104
    fill.inputs['To Min'].default_value=.58
    fill.inputs['To Max'].default_value=.385
    link(geo.outputs['Position'],split_pos.inputs[0])
    link(split_pos.outputs['Z'],fill.inputs['Value'])
    link(fill.outputs[0],strength.inputs[1])
    link(ray.outputs['Is Camera Ray'],strength.inputs[0])
    link(strength.outputs[0],bs.inputs['Emission Strength'])
    return mat

def mesh(s,v,q,plate=None,cut=True):
    ob=base.mesh(s,v,q,plate,cut)
    ob.data.materials[0]=shader('F01 • Neutral')
    return ob

def floor(s):
    # An actual opaque ground plane receives geometry-limited soft contact shading.
    ob=base.floor(s)
    t=ob.data.materials[0].node_tree
    n=t.nodes
    link=t.links.new
    bs=n.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(.79,.787,.797,1)
    bs.inputs['Specular IOR Level'].default_value=.03
    ao=n.new('ShaderNodeAmbientOcclusion')
    ao.inputs['Distance'].default_value=.009
    ao.samples=8
    mix=n.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value=(.455,.427,.415,1)
    mix.inputs[2].default_value=BG
    link(ao.outputs['AO'],mix.inputs[0])
    glow=n.new('ShaderNodeEmission')
    link(mix.outputs[0],glow.inputs['Color'])
    ray=n.new('ShaderNodeLightPath')
    shader_mix=n.new('ShaderNodeMixShader')
    link(ray.outputs['Is Camera Ray'],shader_mix.inputs[0])
    link(bs.outputs[0],shader_mix.inputs[1])
    link(glow.outputs[0],shader_mix.inputs[2])
    link(shader_mix.outputs[0],n.get('Material Output').inputs[0])
    return ob

def camera(s,k,pitch=None):
    cam=base.camera(s,k)
    if k in ('front','back'):
        sg=1 if k=='front' else -1
        cx,cy=AX[k]
        a=PITCH[k] if pitch is None else pitch
        b=radians(a)
        d=Vector((sg*cos(b),0,sin(b)))
        up=Vector((-sg*sin(b),0,cos(b)))
        right=Vector((0,sg,0))
        pt=Vector((PIVOT[k],0,0))+(283-cx)*.00025*right+(cy-443.5)*.00025*up
        cam.location=pt+d*.65
        cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        cam['pitch_deg']=a
        cam['pivot_x']=PIVOT[k]
    return cam

def setup(s,v,q,plate=None,cut=True):
    ob=mesh(s,v,q,plate,cut)
    floor(s)
    cams={k:camera(s,k) for k in angles}
    s.camera=cams['sweep']
    s.render.resolution_x=s.render.resolution_y=2100
    return ob

def run(s,k,path,mul=1,samples=24):
    base.run(s,k,path,mul=mul,samples=samples)
    assert Path(path).is_file(),str(path)

def test():
    args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    mode=args.pop(0) if args else 'test'
    x=np.load(W/'L.npz')
    g=np.load(W/'fitL.npz')
    v=g['v']-[0,.0667,.018]
    s=scenestudy('F01 · Studio')
    metal(s)
    ob=setup(s,v,x['q'],g['nail'])
    if mode=='white':
        ob.data.materials[0]=shader('F01 • Clay',white=True)
    for k in (args or ('front','inner','back','sweep')):
        if k.startswith('white-'):
            ob.data.materials[0]=shader('F01 • Clay',white=True)
            mode='white'
            k=k[6:]
        run(s,k,HERE/(mode+'_'+k+'.png'),samples=24)
    s.render.use_persistent_data=False

if __name__=='__main__':
    test()
