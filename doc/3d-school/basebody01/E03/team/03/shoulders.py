"""Stress test against N01 upper-body geometry with Agent 04's shoulder pose."""
from head import *
T=HERE.parent/'04'
sys.path.insert(0,str(T))
lab=module(T/'lab.py')

def arm_pose(side,plane,angle):
    q,t=lab.pose(side,plane,angle)
    A=np.stack([np.eye(4)]*4)
    A[:,:3,:3]=Rotation.from_quat(q).as_matrix()
    A[:,:3,3]=t
    return A

def merge(v,m,arm,side):
    n=neck.weights(v)
    s=lab.shoulder.weights(v,side)
    w=np.stack([a*n['upper_chest'] for a in s.values()]+[n[k] for k in BONES[1:]],1)
    mat=np.concatenate([arm,m[1:]])
    return dual(v,w,mat)

def pose_shoulder(k,side,m,arm):
    v,f=fixture(k)
    x=dual(v,np.stack(list(neck.weights(v).values()),1),m)
    active=v[:,1]*(1. if side=='L' else -1.)>0.
    x[active]=merge(v[active],m,arm,side)
    return x,f

def run(plane,angle,side='L',a=(0.,0.,0.)):
    m=matrices(a)
    arm=arm_pose(side,plane,angle)
    head=m[-1]
    hair=neck.hair_angles(head,arm[-1] if side=='L' else np.eye(4),arm[-1] if side=='R' else np.eye(4))
    v,f=pose_shoulder('body',side,m,arm)
    sv,sf=pose_shoulder('shirt',side,m,arm)
    res=head_check(head,v,f,sv,sf)
    lv,lf,mt=bent(side,head,hair)
    M=mesh_class()
    strand=M(lv,lf)
    hb=strand.check(M(v,f))
    hs=strand.check(M(sv,sf))
    hh=lock_check(side,head,hair,static()[0])
    ss=strand.check(strand,ignore_shared=True,overlap_only=True)
    return dict(plane=plane,angle=angle,head_motion=list(a),side=side,arm=arm[-1].tolist(),
                lift=transform(arm[-1],np.array([.032,.082*(1. if side=='L' else -1.),.877])).tolist(),head=res,
                hair_to_body=hb,hair_to_shirt=hs,hair_to_head=hh,hair_self=ss,hair=[hair['hair.'+side].tolist(),hair['hair_tip.'+side].tolist()])

def show(r):
    print(r['plane'],r['angle'],np.round(r['lift'],4),np.around(r['hair'][0],2),'hair',
        [r[k]['contacts'] for k in ('hair_to_body','hair_to_shirt','hair_to_head','hair_self')],round(1000*r['hair_to_shirt']['distance_BU'],2),
        'head',r['head']['contacts_body'],r['head']['shirt']['contacts'],round(1000*r['head']['shirt']['distance_BU'],2),flush=True)

if __name__=='__main__':
    result=[]
    for plane,angles in [('side',[5,15,24,35,45,60,75,90,110,120,130,145,160]),('front',[15,30,45,60,75,90,110,120,140,160])]:
        for a in angles:
            r=run(plane,a)
            result.append(r)
            show(r)
    (HERE/'shoulder-pilot.json').write_text(json.dumps(result,indent=1,ensure_ascii=False)+'\n')
