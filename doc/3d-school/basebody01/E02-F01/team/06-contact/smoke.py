"""Blender local exercise. No character file open, no file saved, no render.

The unrelated numerical positions are filled with isolated, elevated quads
strictly to preserve the partial mesh's original Blender vertex/quad indices.
No filler geometry is used in any reported collision or support measurements.
"""
import sys,runpy,bpy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from footwear import *
sys.path.insert(0,str(F01.parent/'E01/src'))
import shoes
import proof
bpy.ops.wm.read_factory_settings(use_empty=True)
shoes.build(bpy.context.scene.collection)
bpy.context.view_layer.update()
gear=pieces()
controls=change_socks(gear)
actual,rx=evaluate_items()
print('SOCKS',controls,flush=True)
ds={s:data_for(s) for s in SIDES}
npoly=max(d['faces'].max()//2 for d in ds.values())+1
nvert=max(d['ids'].max() for d in ds.values())+1
idx=np.arange(npoly)
q=np.full((npoly,4),-1,'i')
v=np.full((nvert,3),.35,'f')
mask=np.zeros((npoly,2),'i')
label=sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'fit'
for s,d in ds.items():
    if label=='lateral':
        leg=np.load(W/f'satin{s}.npz')['v']+np.load(HERE/'lateral.npz')[s]
    elif label=='strong':
        leg=np.load(W/f'fit{s}.npz')['v']+np.load(HERE.parent/'03-surface/strong.npz')[s]
    else:
        leg=np.load(W/f'{label}{s}.npz')['v']
    src=d['faces'][::2]//2
    v[d['ids']]=leg
    q[src]=d['ids'][d['q']]
    mask[src]=np.load(COV/'rules.npz')['flags'][d['parent'][::2]+SIDES[s][1],1:]
fill=idx[q[:,0]<0]
extra=np.tile([[0,0,.5],[1,0,.5],[1,1,.5],[0,1,.5]],(len(fill),1))
extra[:,0]+=np.repeat(3*fill,4)
unused=np.setdiff1d(np.arange(nvert),np.r_[ds['L']['ids'],ds['R']['ids']])
needed=len(extra)-len(unused)
slots=np.r_[unused,nvert+np.arange(needed)]
q[fill]=slots.reshape(-1,4)
v=np.vstack([v,np.zeros((needed,3),'f')])
v[slots]=extra
m=bpy.data.meshes.new('Local exercise')
m.from_pydata(v.tolist(),[],q.tolist())
m.update()
body=bpy.data.objects.new('Partial foot regions only',m)
bpy.context.scene.collection.objects.link(body)
for i,key in enumerate(MASKS):
    m.attributes.new(key,'INT','FACE').data.foreach_set('value',mask[:,i].copy())
runpy.run_path(str(F01.parent/'E02/src/build.py'))['add_mask'](body)
m.update()
bpy.context.view_layer.update()
legs=leg_data(body)
changes,coverage=plan(legs,actual)
h=update_fields(body,changes,True)
bpy.context.view_layer.update()
ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
reread=leg_data(ev)
changes2,coverage2=plan(reread,actual)
assert coverage==coverage2 and update_fields(body,changes2)==h
summary=proof.check(reread,actual,changes2,'--views' in sys.argv)
gates=test_switches(body)
save('blender-'+Path(label).name+'.json',dict(kind='local Blender exercise only',stage=label,
    blender=bpy.app.version_string,socks=controls,coverage=coverage,parts=rx,
    geometry=summary,switches=gates))
assert summary['ok']
print('BLENDER LOCAL PASSED',flush=True)
