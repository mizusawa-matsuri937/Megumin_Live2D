"""Independent world-DQ replay using the E03 integrated controls, no Blender data mutation."""
from head import *
from qualification import contour
import time
E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
import skin
RCD=E/'records'
read=lambda f:json.loads((RCD/f).read_text())
TABLE=json.loads((E/'team/02/bones.json').read_text())
STATES=read('states.json')
TRANSFORMS=read('transforms.json')
POSES=read('poses.json')
def fk(rec):
    d={}
    for b in TABLE:
        k=b['name']
        v=rec['q'].get(k,[1,0,0,0])
        m=np.eye(4)
        m[:3,:3]=Rotation.from_quat(v,scalar_first=True).as_matrix()
        pivot=np.asarray(b['head'])
        m[:3,3]=pivot-m[:3,:3]@pivot
        if k=='root':m[:3,3]+=rec['root']
        d[k]=d[b['parent']]@m if b['parent'] else m
    return d

@lru_cache(None)
def patches(k):
    v,f=fixture(k)
    return v,f,list(skin.batches(v,k))

def deform(k,T):
    v,f,batches=patches(k)
    ret=v.copy()
    for i,w in batches:
        mt=np.stack([T[x] for x in w])
        weight=np.stack(list(w.values()),axis=1)
        ret[i]=dual(v[i],weight,mt)
    return ret,f

def eval_pose(T,*,check_seam=True,check_self=True):
    v,f=deform('body',T)
    sv,sf=deform('shirt',T)
    head=T['head']; inv=np.linalg.inv(head)
    out=head_check(head,v,f,sv,sf) if check_seam else {}
    M=mesh_class()
    body,shirt=M(v,f),M(sv,sf)
    skull,*_=static()
    trees=[]
    out['locks']={}
    for side in 'LR':
        u,q,idx,fi,w,g=lock(side)
        mt=np.stack([head,T['hair.'+side],T['hair_tip.'+side]])
        x=dual(u,w.astype('f').astype(float),mt)
        t=M(x,q);trees.append(t)
        lock_to_head=M(transform(inv,x),q).check(skull,ignore_shared=True,overlap_only=True)
        y=t.check(shirt)
        z=t.check(body)
        a=dict(body=z,shirt=y,skull=lock_to_head)
        if check_self:a.update(self_contacts=t.check(t,ignore_shared=True,overlap_only=True)['contacts'])
        if y.get('face_ids'):a['shirt']['hair_triangle_global']=int(fi[y['face_ids'][0]])
        out['locks'][side]=a
    out['left_to_right_locks']=trees[0].check(trees[1])
    return out

def report(r):
    return [r['contacts_body'],r['shirt']['contacts']]+[sum(x[k]['contacts'] for k in ['body','shirt','skull'])+x.get('self_contacts',0) for x in r['locks'].values()]+[r['left_to_right_locks']['contacts']]

def run(fracs=False,selection=None,out='integrated.json'):
    tic=time.monotonic()
    book={'versions':{n:hashlib.sha256((RCD/n).read_bytes()).hexdigest() for n in ['transforms.json','states.json','poses.json']},'poses':{}}
    for rec in POSES:
        k=rec['id']
        if selection and k not in selection: continue
        if not selection and not k.startswith(('P','S','N')): continue
        for lab in (['quarter','mid','late','target'] if fracs else ['target']):
            st=STATES[str(rec['frames'][lab])]
            T=fk(st)
            err=0.
            if lab=='target':
                err=max(float(np.max(abs(T[b]-mat))) for b,mat in TRANSFORMS[k].items())
                assert err<1.e-7,(k,err)
            r=eval_pose(T)
            r.update(name=k,step=lab,frame=rec['frames'][lab],solver_delta=err)
            book['poses'][f'{k}-{lab}']=r
            print(k,lab,report(r),'shirt gap',*[round(1000*l['shirt']['distance_BU'],3) for l in r['locks'].values()],round(time.monotonic()-tic,1),flush=True)
    (HERE/out).write_text(json.dumps(book,indent=1,allow_nan=False)+'\n')

if __name__=='__main__':run('--steps' in sys.argv)
