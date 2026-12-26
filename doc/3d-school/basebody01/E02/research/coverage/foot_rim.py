"""Trace the original shoe collar control edge through one subdivision.
Runs in a clean background scene, loading only the small procedural test shoes.
"""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
E1=here.parents[2]/'E01'
sys.path.insert(0,str(E1/'src'))
import bpy,numpy as np
import shoes
source=np.load(E1/'research/shoes/testmesh.npz')
obj=shoes.build(bpy.context.scene.collection)
def read(collection,name,n=1,dtype='i'):
    a=np.empty(len(collection)*n,dtype)
    collection.foreach_get(name,a)
    return a if n==1 else a.reshape(-1,n)
out={}
for ob in obj:
    if 'Last' not in ob.name:continue
    side=ob['E01_side']; m=ob.data
    tag=m.attributes.new('E02 rim group','INT','FACE')
    # Outer sole has 20 rings. 47 rings lead to the collar. The next ring
    # starts the return to the lining. Restrict by control quad IDs.
    cut=(20+47-1)*112
    tag.data.foreach_set('value',(np.arange(len(m.polygons))<cut).astype('i'))
    m.update()
    bpy.context.view_layer.update()
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    v=read(ev.vertices,'co',3,'f')
    f=read(ev.loop_triangles,'vertices',3)
    p=read(ev.loop_triangles,'polygon_index')
    a=read(ev.attributes['E02 rim group'].data,'value')[p]
    prefix={'L':'L_Last2','R':'R_Last10'}[side]
    assert np.array_equal(f,source[prefix+'_f']) and np.array_equal(v,source[prefix+'_v'])
    t=f[a==1]
    ed=np.concatenate([t[:,[i,(i+1)%3]]for i in range(3)])
    ed,n=np.unique(np.sort(ed,1),return_counts=True,axis=0)
    ed=ed[(n==1)&(v[ed,2].min(1)>.045)]
    assert len(ed)==224 and np.all(np.unique(ed,return_counts=True)[1]==2)
    out[side]=ed
    print(side,len(ed),v[ed,2].min(),v[ed,2].max())
np.savez_compressed(here/'shoe_rims.npz',**out)
