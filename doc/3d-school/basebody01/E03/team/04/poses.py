"""Generate bone-space requests on the measured N01 shoulder joint centres."""
from lab import *
names=['upper_chest','clavicle','scapula','upper_arm']
poses={}
for family,angles in [('side',[8,16,24,34.5,45,57,72,77,84.5,89.5,90,92,96,120,129,145,155,160]),('front',[22.5,45,60,70,77.5,80,90,120,140,155,160])]:
    for a in angles:
        data={}
        for side in 'LR':
            q,t=pose(side,family,a)
            for i,k in enumerate(names):
                m=np.eye(4);m[:3,:3]=R.from_quat(q[i]).as_matrix();m[:3,3]=t[i]
                data[k+('.'+side if i else '')]=m.tolist()
        title=family+str(a)
        poses[title]=data
identity={k:np.eye(4).tolist() for k in data}
poses={'start':identity,**poses,'rest':identity}
(HERE/'requests.json').write_text(json.dumps(poses,indent=1)+'\n')
