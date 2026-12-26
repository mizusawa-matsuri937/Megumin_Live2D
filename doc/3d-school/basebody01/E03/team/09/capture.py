"""Read-only capture called inside the owner's existing Blender process.
Call capture(tag,V) in footwear layer with all masks off. V is the complete
evaluated body's (N,3) world xyz ndarray. Pass None to read it here.
"""
import numpy as np
from pathlib import Path
import re
HERE = Path(__file__).resolve().parent
P=HERE.parents[1]

def capture(tag,V=None,F=None):
    import bpy
    from common import coord, tri, find
    assert re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',tag),tag
    s=bpy.context.scene
    assert bpy.context.view_layer==s.view_layers[1], "Use the shod layer"
    graph=bpy.context.evaluated_depsgraph_get()
    body=find(s,'E02 | K').evaluated_get(graph)
    if V is None:
        V=coord(body)
    V=np.asarray(V)
    assert V.shape==(3886575,3), "Masks must be disabled"
    with np.load(P/'work/feet.npz') as d:
        z={'feet':np.ascontiguousarray(V[d['ids']],dtype='f'),'ids':d['ids'],
           'faces':d['faces'],'f':d['f'],'polys':d['polys'],'frame':np.array(s.frame_current)}
    if F is None:
        tris=body.data.loop_triangles
        fs=np.asarray([tris[int(i)].vertices[:] for i in z['faces']],dtype='i')
    else:
        fs=F[z['faces']]
    z['f']=np.searchsorted(z['ids'],fs).astype('i')
    assert np.array_equal(z['ids'][z['f']],fs)
    from json import loads
    names=loads((P/'records/input.json').read_text())['gear']
    for k,name in names.items():
        if not k.startswith('shoe'): continue
        o=s.objects[name]
        e=o.evaluated_get(graph)
        z[k]=coord(e)
        z[k+'_f']=tri(e.data)
        assert len(z[k])>len(o.data.vertices), ('Missing Subsurf',k)
    assert len(z)==38
    out=HERE/'samples'
    out.mkdir(exist_ok=True)
    result=out/(tag+'.npz')
    np.savez(result,**z)
    print('09 FOOT',tag,s.frame_current,result.stat().st_size,flush=True)
    return result
