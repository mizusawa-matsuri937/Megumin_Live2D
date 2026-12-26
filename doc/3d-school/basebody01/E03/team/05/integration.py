"""Check team 10's Blender candidate and the owner's E03 pose table on actual elbow cuts."""
import sys,hashlib
from arm_eval import *
from trial import save,digest
sys.path.insert(0,str(E03/'src'))
import skin

def blender_compare():
    ten=ROOT.parent/'10'
    geo=np.load(ten/'elbow.npz')
    actual=np.load(ten/'elbow_C3_DQ.npz')
    v=geo['v'].astype('f8')
    a=1.-arm.weights(v,'L')['upper_arm.L']
    w_error=np.abs(a-geo['w_C3_DQ'])
    samples={}
    for step in actual.files:
        angle=float(step[1:]) if step!='return' else 0.
        predicted,_=deform(v,'L',(angle,))
        error=np.linalg.norm(actual[step]-predicted,axis=1)
        samples[step]=dict(angle=angle,max_BU=float(error.max()),p99_BU=float(np.percentile(error,99)),
                           mean_BU=float(error.mean()),vid=int(geo['ids'][error.argmax()]))
    return dict(count=len(v),faces=len(geo['f']),ids_sha256=digest(geo['ids']),faces_sha256=digest(geo['faces']),
                weights_max_abs_error=float(w_error.max()),samples=samples)

def global_frames(bones,state):
    q={}; tr={}; dq={}
    zero=np.array([1.,0.,0.,0.])
    for bone in bones:
        k=bone['name']; parent=bone['parent']
        a=np.asarray(state['q'].get(k,zero))
        h=np.array(bone['head'])
        b=h-rotate(a,h)
        if k=='root': b+=state['root']
        if parent:
            b=rotate(q[parent],b)+tr[parent]
            a=qmul(q[parent],a)
        q[k],tr[k]=a,b
        dq[k]=qmul(np.r_[0.,b],a)*.5
    return q,dq

class Layer:
    def __init__(self,mesh,kind):
        self.mesh=mesh
        v=mesh[0]
        wp={}
        for idx,w in skin.batches(v,kind):
            for key,val in w.items():
                wp.setdefault(key,np.zeros(len(v)))[idx]=val
        self.groups=list(wp)
        self.w=np.column_stack(tuple(wp.values()))
        self.n=np.argmax(self.w,axis=1)
        assert np.allclose(self.w.sum(1),1.,rtol=0,atol=1.e-6)
    def solve(self,frames):
        q,dq=frames
        qr=np.array([q[k] for k in self.groups]); qd=np.array([dq[k] for k in self.groups])
        w=self.w
        dots=qr@qr.T
        if np.min(dots)<0:
            w=np.where(dots[self.n]<0.,-w,w)
        a=w@qr
        length=np.linalg.norm(a,axis=1,keepdims=True)
        a/=length
        d=w@qd/length
        t=2*qmul(d,a*np.array([1.,-1.,-1.,-1.]))[:,1:]
        return rotate(a,self.mesh[0])+t,a
    def split_gap(self):
        v,f,ids,fids=self.mesh
        def field(cut):
            z=v[:,2]
            gate=(z<cut)
            e=np.concatenate([f[:,[k,k-1]] for k in range(3)])
            e=e[gate[e].sum(1)==1]
            q=self.w[:,self.groups.index('upper_arm.'+('L' if v[0,1]>0 else 'R'))]
            k=np.argmax(np.abs(q[e[:,1]]-q[e[:,0]]))
            return dict(cut_z=cut,edges=len(e)//2,max_change=float(np.ptp(q[e[k]])),vertices=ids[e[k]].tolist())
        return field(.773)

def run():
    states=E03/'records/states.json'
    source_files=[states,E03/'src/skin.py',ROOT/'arm.py',ROOT.parent/'04/shoulder.py',ROOT.parent/'02/bones.json']
    records=json.loads(states.read_text())
    bones=json.loads(source_files[-1].read_text())
    result=dict(blender=blender_compare(),sha256={str(f.relative_to(E03)):hashlib.sha256(f.read_bytes()).hexdigest() for f in source_files},sides={})
    base=load('arms')
    shirt=Layer(load('shirt_eval'),'shirt')
    selected={k:r for k,r in records.items() if int(k)>100 and
              (r['id'].startswith(('P','E','T','S','W')) or r['step']=='target')}
    for side in 'LR':
        patch=section(base,side,lambda t,r,a,u:(t>-.085)&(t<.085))
        probe=Probe(patch,side)
        layer=Layer(patch,'body')
        aa,ff,ids,faces=patch
        out=result['sides'][side]=dict(vertices=len(aa),triangles=len(ff),groups=layer.groups,
             arm_shoulder_split=layer.split_gap(),samples=[])
        # AABB + triangle contact with the full evaluated shirt. Same independent
        # weight evaluation on its spatial sample positions as in the parent build.
        cache={}
        for frame,r in selected.items():
            key=json.dumps([r['q'],r['root']],sort_keys=True)
            if key not in cache:
                xf=global_frames(bones,r)
                v,q=layer.solve(xf)
                info=probe.measure(v,q)
                sv,_=shirt.solve(xf)
                info['short_sleeve']=Surface(v,ff,ids,faces).check(Surface(sv,*shirt.mesh[1:]))
                if not r['q']:info['rest_abs_max_BU']=float(np.linalg.norm(v-aa,axis=1).max())
                cache[key]=info
            out['samples'].append(dict(frame=int(frame),pose=r['id'],step=r['step'],**cache[key]))
        print(side,len(out['samples']),'motions',len(cache),'transforms',flush=True)
        saves=[m for m in out['samples'] if m['contacts'] or m['short_sleeve']['contacts'] or m['opposed_local_normal'] or m['degenerate']]
        for a in saves[:10]: print(a['pose'],a['step'],a['contacts'],a['opposed_local_normal'],a['short_sleeve']['contacts'],flush=True)
        print('max contact sample count',len(saves),'min sleeve distance',min(m['short_sleeve']['distance_BU'] for m in out['samples']),flush=True)
        save('integration.json',result)

if __name__=='__main__':run()
