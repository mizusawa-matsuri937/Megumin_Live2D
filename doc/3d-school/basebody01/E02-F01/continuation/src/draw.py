"""R2 Cycles stages. Read R1 code without changing the R1 output or camera policy."""
import sys,os
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]; ORIG=ROOT.parent
sys.dont_write_bytecode=True;sys.path.insert(0,str(ORIG/'src'))
import frames,detail,bpy
W=ROOT/'work'
frames.P=detail.P=ROOT
frames.W=detail.W=W
# R1 template addresses the original index table independently from candidate coordinates.
old_prep=detail.prepare
def prepare(prev,tag):
    if tag=='master':
        scene,ob,digest=old_prep(prev,tag)
    else:
        scene,ob,digest=old_prep(None,tag)
    if mode=='base':return scene,ob,digest
    # A smoother graduation at grazing angles, with a narrow line at the silhouette.
    mat=ob.data.materials[0];t=mat.node_tree
    n=t.nodes
    ramp=next(z for z in n if z.type=='VALTORGB').color_ramp
    ramp.interpolation='EASE'
    for el,pos,rgb in zip(list(ramp.elements),[0.,.52,.875,.979],[(.54,.452,.391),(.482,.389,.332),(.433,.339,.28),(.285,.194,.152)]):
        el.position=pos;el.color=(*rgb,1)
    if mode in ('soft','soft2','soft3','soft4'):
        # Raise the reflected fill in the regions turned away from the viewer.
        # Equal studio settings for all azimuths. No screen-coordinate masks.
        for el,pos,col in zip(list(ramp.elements),[.0,.55,.88,.98],
            [(.543,.455,.395),(.509,.416,.364),(.459,.375,.326),(.287,.190,.135)]):
            el.position=pos;el.color=(*col,1)
        if mode=='soft2':
            ramp.elements[2].position=.91
            ramp.elements[2].color=(.467,.378,.321,1)
        # Large soft source in front, lifting the recess between the digits.
        l=bpy.data.lights.new('F01 • 反光板','AREA')
        l.shape='DISK';l.size=.47;l.energy=.235 if mode=='soft' else .188
        box=bpy.data.objects.new(l.name,l);scene.collection.objects.link(box)
        box.location=(.355,-.016,.098)
        box.rotation_euler=(frames.Vector((.063,0,.022))-box.location).to_track_quat('-Z','Y').to_euler()
        m=next(z for z in n if z.type=='MAP_RANGE')
        m.inputs['To Min'].default_value=.578 if mode=='soft' else .547
        m.inputs['To Max'].default_value=.365
        if mode in ('soft3','soft4'):
            l.energy=.151
            m.inputs['To Min'].default_value=.523
            for el,pos,rgb in zip(list(ramp.elements),[0.,.39,.82,.983],
                [(.515,.43,.374),(.496,.407,.353),(.480,.396,.341),(.296,.191,.153)]):
                el.position=pos;el.color=(*rgb,1)
            # Gentle reflected light in the form shadow. Keep the nail plate matte.
            n0=mat.node_tree.nodes['F01 · 趾甲'].node_tree
            chips=sorted([a for a in n0.nodes if a.type=='MIX_RGB'],key=lambda a:a.location.x)
            chips[0].inputs[2].default_value=(.979,.933,.905,1)
            chips[1].inputs[2].default_value=(.65,.474,.39,1)
            chips[2].inputs[2].default_value=(1.148,1.115,1.103,1)
            if mode=='soft4':
                l.energy=.148
                m.inputs['To Min'].default_value=.559
                m.inputs['To Max'].default_value=.363
                for el,pos,rgb in zip(list(ramp.elements),[0.,.51,.832,.975],
                      [(.517,.436,.379),(.496,.414,.361),(.471,.384,.325),(.310,.204,.151)]):
                    el.position=pos;el.color=(*rgb,1)
                chips[0].inputs[2].default_value=(.967,.913,.908,1)
                chips[1].inputs[2].default_value=(.595,.413,.34,1)
                chips[2].inputs[2].default_value=(1.148,1.136,1.129,1)
    return scene,ob,digest
detail.prepare=prepare
if __name__=='__main__':
    tag,kind,mode,*targets=sys.argv[sys.argv.index('--')+1:]
    assert kind in ('release','draft') and mode in ('base','rim','soft','soft2','soft3','soft4')
    if tag=='r1match':
        # Read the separately saved first file. Only output paths change.
        frames.P=ORIG
        prev,source=frames.load()
        frames.P=ROOT
        detail.P=ORIG;detail.W=ORIG/'work'
        scene,ob,digest=prepare(prev,'master')
        assert digest==source
        cams={o['F01']:o for o in scene.objects if o.type=='CAMERA'}
        for name in ('front','inner','back','sweep','dorsal','top','stride'):
            c=cams[name];clip=detail.cropped(scene,ob,c) if name in detail.studio.AX else None
            scene.cycles.adaptive_min_samples=12
            frames.still(scene,c,name,tag,digest,(c['w']*2,c['h']*2),32,'cut' if clip else 'full')
            if clip:
                me=clip.data;bpy.data.objects.remove(clip,do_unlink=True);bpy.data.meshes.remove(me);ob.hide_render=False
        scene.render.use_persistent_data=False
    elif tag in ('color','clay'):
        frames.whole(False,tag=='clay',targets)
    else:
        detail.run(tag,kind=='draft',targets)
