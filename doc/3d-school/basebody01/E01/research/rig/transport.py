"""Parallel-transport frames for next-stage rest-axis tests.
The Blender locators are semantic reference frames, not a production armature.
R is a world-from-local frame. A maps the transported frame to the function
frame, so a function-space rotation Q acts as A @ Q @ A.T in transported space.
"""
import json,numpy as np
from pathlib import Path
here=Path(__file__).resolve().parent
E=here.parents[1]
j=json.loads((E/'records/joints.json').read_text())
obj=json.loads((E/'records/objects.json').read_text())
data=j['joints']
O={k:np.array(v['axes_xyz']).T for k,v in data.items()}
P={k:np.array(v['xyz']) for k,v in data.items()}
I=np.eye(3)

def cross(a):
    x,y,z=a
    return np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
def axis_rot(a,d):
    a=a/np.linalg.norm(a)
    K=cross(a)
    return I+np.sin(np.radians(d))*K+(1.-np.cos(np.radians(d)))*K@K
def move(B,axis):
    """Minimum rotation, preserving local roll from B. No near-antipodal inputs."""
    a=B[:,1];cos=float(np.dot(a,axis))
    assert 1.+cos>1e-5
    K=cross(np.cross(a,axis))
    return (I+K+K@K/(1+cos))@B
def signed_turn(x,y,n):
    x=x-n*np.dot(x,n);y=y-n*np.dot(y,n)
    return float(np.degrees(np.arctan2(n@np.cross(x,y),x@y)))
def roll(a,b):
    return signed_turn(move(a,b[:,1])[:,0],b[:,0],b[:,1])

T={};segments={}
def chain(root,order):
    T[root]=O[root]
    i=order.index(root)
    for path in [order[i:],order[:i+1][::-1]]:
        for a,b in zip(path,path[1:]):
            T[b]=move(T[a],O[b][:,1])
    for a,b in zip(order,order[1:]):
        segments[a+' / '+b]=dict(function_roll_deg=roll(O[a],O[b]),
                                transported_roll_deg=roll(T[a],T[b]))
chain('waist',['ground','pelvis','spine','waist','chest','thorax','neck','upper_neck','head'])
for side in ('L','R'):
    suffix='.'+side
    chain('wrist'+suffix,[k+suffix for k in ('shoulder','elbow','twist_1','twist_2','wrist','palm')])
    chain('knee'+suffix,[k+suffix for k in ('hip','knee','ankle','toe')])
    for digit in ('thumb','index','middle','ring','little'):
        tags=['cmc','mcp','ip','tip'] if digit=='thumb' else ['mcp','pip','dip','tip']
        fingers=[digit+'.'+tag+suffix for tag in tags]
        chain(fingers[0],fingers)
    for n in range(1,6):
        key='toe'+str(n)
        chain(key+suffix,[key+suffix,key+'.tip'+suffix])

audit={}
for k,R in T.items():
    A=R.T@O[k]
    assert np.linalg.det(R)>.999999 and np.max(abs(R.T@R-I))<1e-10
    assert np.max(abs(R@A-O[k]))<1e-10 and np.max(abs(A[:,1]-I[:,1]))<1e-10
    test=axis_rot(np.array([1.,.3,.2]),27.)
    assert abs(R@A@test@A.T@R.T-O[k]@test@O[k].T).max()<1e-10
    audit[k]=dict(axes_xyz=R.T.tolist(),function_to_transport=A.tolist(),local_roll_deg=roll(R,O[k]))

twist={}
for side in ('L','R'):
    s='.'+side
    a=P['wrist'+s]-P['elbow'+s];a/=np.linalg.norm(a)
    M=np.array(next(x['matrix'] for x in obj if x['name'].startswith('Hand'+s)))[:3,:3]
    # Polar factor includes the original mirror. An angular vector is axial.
    u,_,vt=np.linalg.svd(M)
    R=u@vt
    axis_local=np.linalg.det(R)*(R.T@a)
    assert np.max(abs(T['twist_2'+s][:,1]-a))<1e-10
    samples={}
    for degrees in (-60.,-30.,0.,30.,60.):
        dst={};err=[]
        for node,frac in [('elbow',0.),('twist_1',.33),('twist_2',.70),('wrist',1.)]:
            base=T[node+s]
            Q=axis_rot(a,frac*degrees)
            test=base@axis_rot(base.T@a,frac*degrees)@base.T
            err.append(float(abs(Q-test).max()))
            got=signed_turn(base[:,0],Q@base[:,0],a)
            assert abs(got-frac*degrees)<1e-9
            dst[node]=got
        local_err=float(abs(R@axis_rot(axis_local,degrees)@R.T-axis_rot(a,degrees)).max())
        assert max(err+[local_err])<1e-10
        samples[str(int(degrees))]=dict(measured_world_angle_deg=dst,
              max_frame_matrix_error=max(err),prebake_reflection_conversion_error=local_err)
    twist[side]=dict(positive_axis_world=a.tolist(),source_determinant=float(np.linalg.det(R)),
             axial_vector_before_bake=axis_local.tolist(),samples=samples)
assert max(abs(x['transported_roll_deg']) for x in segments.values())<1e-9
result=dict(scope='分支内使用最小旋转平行移动局部架。保留腕屈伸、膝和各指根的功能轴。只验证参考坐标变换，未修改蒙皮、动作、原点或几何。',
  formula='T 为平行移动后的世界架，O 为功能世界架，均以列表示三轴。A=TᵀO。功能空间旋转 Q 在平行移动架中为 A Q Aᵀ。axes_xyz 每行列出一条世界轴。',
  limits='分支之间保留独立轴定义，各末端对准实际功能。此转换为未来绑定准备，不能替代肩胛、前臂和髋膝试弯。',
  frames=audit,chain_roll=segments,twist=twist)
(here/'transport.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print('frames',len(T),'segments',len(segments),'max roll',max(abs(x['transported_roll_deg']) for x in segments.values()))
for k,v in segments.items():
    if abs(v['function_roll_deg'])>130: print(k,round(v['function_roll_deg'],4))
