"""Small Blender experiment. Isolate only the arm and wrist contact strips."""
import bpy,sys,numpy as np,json
from pathlib import Path
sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
E=OUT.parents[1]
sys.path.insert(0,str(E/'src'))
import cuff
from cuff import _read,_unit,_angles,_weights,subset
bpy.ops.wm.read_factory_settings(use_empty=True)

def mesh(name,v,f):
    m=bpy.data.meshes.new(name)
    m.from_pydata(v.tolist(),[],f.tolist());m.update()
    m.polygons.foreach_set('use_smooth',np.ones(len(f),dtype=bool))
    ob=bpy.data.objects.new(name,m)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def geometry(side,body,h):
    o,axis=cuff._local_wrist_reference(side)
    bv=body['body_v'];bf=body['body_f']
    bv,bf,_=subset(bv,bf,np.linalg.norm(bv-o,axis=1)<.068)
    b=mesh('forearm',bv,bf)
    hv=cuff.baked(h,side,'H')
    hf=h['HF'][:,::-1] if side=='L' else h['HF']
    d=(o-hv)@axis
    hv,hf,_=subset(hv,hf,(d>.028)&(d<.045))
    hv,hfi=np.unique(hv[hf].reshape(-1,3),axis=0,return_inverse=True)
    hf=hfi.reshape(-1,3)
    obj=mesh('hand',hv,hf)
    obj.shape_key_add(name='basis')
    trial=obj.shape_key_add(name='distal bend')
    d=(o-hv)@axis
    bending=hv.copy()
    bending[:,0]+=.10*np.maximum(d-.042,0)
    trial.data.foreach_set('co',bending.ravel());trial.value=0
    bpy.context.view_layer.update()
    return b,obj


def evaluate(ob):
    bpy.context.view_layer.update()
    q=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=q.data
    v=_read(m.vertices,'co').astype('f8')
    f=_read(m.loops,'vertex_index',1,'i4').reshape(-1,3)
    n=_read(m.corner_normals,'vector').reshape(-1,3,3).astype('f8')
    return v,f,n


def joins(engine,b,h):
    bv,bf,bn=evaluate(b);hv,hf,hn=evaluate(h)
    pairs=engine.intersections(bv,bf,hv,hf)
    i,j=pairs[:,0].astype(int),pairs[:,1].astype(int)
    t0,t1=bv[bf[i]],hv[hf[j]]
    a,x=cuff.contact_endpoints(t0,t1)
    b,y=cuff.contact_endpoints(t1,t0)
    allrows=np.r_[a,b]
    assert (np.bincount(allrows)==2).all()
    pts=np.concatenate((x,y),axis=0)[np.argsort(allrows)].reshape(-1,2,3)
    body_n,hand_n=[],[]
    for p in (pts[:,0],pts[:,1],pts.mean(1)):
        body_n.append(np.einsum('ij,ijk->ik',_weights(p,t0),bn[i]))
        hand_n.append(np.einsum('ij,ijk->ik',_weights(p,t1),hn[j]))
    return dict(samples=3*len(i),angle_deg_median_p95_max=_angles(np.vstack(body_n),np.vstack(hand_n)))


def run():
    body=np.load(E/'work/support_K.npz');h=np.load(E/'work/hand.npz')
    result={}
    engine=cuff.Distance()
    for side in 'LR':
        b,ob=geometry(side,body,h)
        key=ob.data.shape_keys.key_blocks['distal bend']
        key.value=1.
        before=evaluate(ob)
        key.value=0.
        record=dict(before=joins(engine,b,ob))
        record['transfer']=cuff.match_normals(ob,b,side)
        record['after']=joins(engine,b,ob)
        record['post']=cuff.verify_normals(ob,b,side)
        key.value=1.
        after=evaluate(ob)
        o,axis=cuff._local_wrist_reference(side)
        assert np.array_equal(before[0],after[0])
        assert np.array_equal(before[1],after[1])
        sample=((o-before[0])@axis)[before[1]]>.0425
        record['outer_moved_corners']=int(sample.sum())
        record['distal_bend_corner_error_p95_max']=_angles(before[2][sample],after[2][sample])[1:]
        result[side]=record
        print(side,record,flush=True)
    (OUT/'shading.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':run()
