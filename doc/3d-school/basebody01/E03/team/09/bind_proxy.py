"""Replace the ankle-region rigid constraint only, retaining original mesh and parent.
Call bind(rig) once in the owner process after attach_proxies. No scene loading or saving.
"""
from pathlib import Path
import json, runpy
import numpy as np
HERE=Path(__file__).resolve().parent
B=HERE.parents[2]

def proxy_weights(p,key):
    p=np.asarray(p,dtype=float)
    kind,side=key.split('.')
    if kind=='foot':
        return runpy.run_path(str(HERE/'feet.py'))['weights'](p,side)
    assert kind=='shin'
    # The lowest ring is a sparse chord approximation to a curved surface.
    # Move 85% with the heel on that ring, pivot from the next circle upward.
    w=runpy.run_path(str(HERE.parent/'08/legs.py'))['bilateral'](p)
    q=(p[:,2]<.065).astype(float)*.85
    for name in w:w[name]*=1-q
    w['foot.'+side]=q
    return w

def bind(rig):
    import bpy
    data=json.loads((B/'E02-neck/records/joints.json').read_text())
    specs={p['key']:p for p in data['proxies'] if p['key'].split('.')[0] in ('shin','foot')}
    api=runpy.run_path(str(B/'E01/research/rig/reopened.py'))
    proxies={o['E01_key']:o for o in bpy.context.scene.objects if o.get('E01_kind')=='proxy'}
    out={}
    for key,spec in specs.items():
        o=proxies[key]
        assert o.parent['E01_key']==spec['parent'] and o.hide_render
        world=api['_world'](o)
        p=api['_co'](o)@world[:3,:3].T+world[:3,3]
        error=float(np.linalg.norm(p-api['_mesh'](spec),axis=1).max())
        assert error<2.e-6,(key,error)
        old=o.constraints.get('E03 · 随骨')
        assert old and old.type=='CHILD_OF' and old.target==rig
        assert not o.modifiers and not o.vertex_groups
        w=proxy_weights(p,key)
        assert np.abs(sum(w.values())-1.).max()<1.e-6
        o.constraints.remove(old)
        for name,a in w.items():
            if not (a>0).any():continue
            assert rig.data.bones[name].use_deform
            g=o.vertex_groups.new(name=name)
            for i in np.flatnonzero(a>0):g.add([int(i)],float(a[i]),'REPLACE')
        m=o.modifiers.new('E03 · 足踝代理随动','ARMATURE')
        m.object=rig;m.use_deform_preserve_volume=True
        m.use_vertex_groups=True;m.use_bone_envelopes=False
        o['E03_proxy']='分区足踝代理，保持体积，测量以外层原网格为准。'
        out[key]=dict(vertices=len(p),max_rest_BU=error,groups=list(o.vertex_groups.keys()))
    assert len(out)==4
    bpy.context.view_layer.update()
    return out
