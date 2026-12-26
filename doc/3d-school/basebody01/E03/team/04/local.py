"""Blender 5.3 standalone N01 shoulder patch. No linked files or other .blend input."""
import sys,os,json,time,hashlib,resource
from pathlib import Path
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P))
import shoulder,crown
import bpy, numpy as np
from mathutils import Matrix,Vector

W=P.parents[1]/'work'
ARGS=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
CASES={'A':shoulder.basic,'B':shoulder.analytic,'C':shoulder.weights,'D':shoulder.weights,'E':shoulder.weights}
labels=['upper_chest','clavicle.L','scapula.L','upper_arm.L','clavicle.R','scapula.R','upper_arm.R']
rig=[k for k in json.loads((P.parent/'02/bones.json').read_text()) if k['name'] in labels]
requests=json.loads((P/'requests.json').read_text())
def blank():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene
def newobj(scene,data,key):
    obj=bpy.data.objects.new(key,data)
    scene.collection.objects.link(obj)
    return obj
def armature(scene):
    arm=bpy.data.armatures.new('04 · Shoulder')
    o=newobj(scene,arm,'04 · Rig')
    bpy.context.view_layer.objects.active=o
    o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for d in rig:
        b=arm.edit_bones.new(d['name']);b.head=d['head'];b.tail=d['tail'];b.align_roll(Vector(d['roll_axis']))
        if d['parent'] in labels:
            b.parent=arm.edit_bones[d['parent']]
            b.use_connect=d['connected']
    bpy.ops.object.mode_set(mode='OBJECT')
    return o
def request(r,pose):
    for d in rig:
        b=r.pose.bones[d['name']]
        if Matrix(pose[b.name]).is_identity: b.matrix_basis=Matrix.Identity(4)
        else: b.matrix=Matrix(pose[b.name])@b.bone.matrix_local
        bpy.context.view_layer.update()

def patch(scene,r,name,fn):
    d=np.load(W/(name+'.npz'))
    p=d['v'].astype(float)
    m=bpy.data.meshes.new(name)
    f=d['f']
    if name.startswith('shirt'):
        fs=f.reshape(-1,2,3)
        assert (fs[:,0,0]==fs[:,1,0]).all() and (fs[:,0,2]==fs[:,1,1]).all()
        f=np.column_stack((fs[:,0,:],fs[:,1,-1]))
    m.from_pydata(p.tolist(),[],f.tolist());m.update()
    m.polygons.foreach_set('use_smooth',np.ones(len(m.polygons),bool))
    o=newobj(scene,m,name)
    groups={k:o.vertex_groups.new(name=k) for k in labels}
    for side,sg in zip('LR',[1,-1]):
        ids=np.flatnonzero(p[:,1]>=0 if sg==1 else p[:,1]<0)
        weights=fn(p[ids],side)
        assert np.max(np.abs(sum(weights.values())-1.))<1e-10
        for key,w in weights.items():
            grp=groups[key]
            for i,x in zip(ids,w):
                if x>0:grp.add([int(i)],float(x),'REPLACE')
    mod=o.modifiers.new('E03 · Dual Quaternion','ARMATURE');mod.object=r;mod.use_deform_preserve_volume=True
    if name=='shirt':
        cc=o.modifiers.new('K · Catmull-Clark','SUBSURF');cc.levels=cc.render_levels=2
        st=o.modifiers.new('K · Thickness','SOLIDIFY');st.thickness=.0012;st.offset=.35;st.use_even_offset=False
    return o

def sample(o):
    g=bpy.context.evaluated_depsgraph_get();m=o.evaluated_get(g).data
    p=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',p)
    return p.reshape(-1,3)
def repair(keys,pose):
    for side in 'LR':
        vec=np.array([-.006,.065 if side=='L' else -.065,-.146])
        axis=np.array(pose['upper_arm.'+side])[:3,:3]@vec/np.linalg.norm(vec)
        gain=crown.axis_gain(axis,side)
        for kk in keys:kk[side].value=gain

def run(case):
    scene=blank(); r=armature(scene)
    fn=CASES[case]
    skin=patch(scene,r,'shoulder',fn);shirt=patch(scene,r,'shirt' if case=='D' else 'shirt_eval',fn)
    bpy.context.view_layer.update()
    keys=[crown.install(o) for o in (skin,shirt)] if case=='E' else []
    log={'case':case,'blender':bpy.app.version_string,'armature':len(r.data.bones),'skin_modifiers':[m.type for m in skin.modifiers],'shirt_modifiers':[m.type for m in shirt.modifiers],'timing':{}}
    for key,pose in requests.items():
        if case not in ('C','E') and key not in ['start','side8','side45','side90','side120','side155','front45','front90','front120','front155','rest']:continue
        start=time.perf_counter()
        if keys:repair(keys,pose)
        request(r,pose)
        a,b=sample(skin),sample(shirt)
        log['timing'][key]=time.perf_counter()-start
        np.savez(P/'cache'/(case+'_'+key+'.npz'),skin=a,shirt=b)
    log['peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print('Eval',case,len(a),len(b),np.mean(list(log['timing'].values())),flush=True)
    return log
if __name__=='__main__':
    (P/'cache').mkdir(exist_ok=True)
    data=[run(k) for k in CASES if not ARGS or k in ARGS]
    if ARGS:data=[k for k in json.loads((P/'actual.json').read_text()) if k['case'] not in ARGS]+data
    (P/'actual.json').write_text(json.dumps(data,indent=1)+'\n')
