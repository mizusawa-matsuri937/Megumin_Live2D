"""Full-figure camera rough-in from the solved rigid FK axes. No high-poly surface is loaded."""
from pathlib import Path
import json
import numpy as np
P=Path(__file__).resolve().parents[2]
read=lambda name: json.loads((P/name).read_text())
B=read('team/02/bones.json')
state=read('records/states.json')

def rotation(q):
    w,x,y,z=q
    M=np.array([[0,-z,y],[z,0,-x],[-y,x,0.]])
    return np.eye(3)+2*w*M+2*M@M

def points(row):
    out={}
    cloud={}
    for bone in B:
        key=bone['name']
        h=np.asarray(bone['head'])
        A=np.eye(4)
        if key=='root':
            A[:3,3]=row['root']
        if key in row['q']:
            Q=rotation(row['q'][key])
            A[:3,:3]=Q
            A[:3,3]+=h-Q@h
        M=out[key]=out.get(bone['parent'],np.eye(4))@A
        if key in ('root','world') or key.startswith('staff.'):
            continue
        cloud[key]=M[:3,:3]@h+M[:3,3]
        if key.startswith(('toe','foot.','heel_')):
            cloud[key+'.tip']=M[:3,:3]@bone['tail']+M[:3,3]
    if row['pole']=='both':
        c=(.242,0,1.129) if row['id']=='P08' else (.304,0,.815)
        for sign in (-1,1):
            cloud['rod'+str(sign)]=np.asarray(c)+[0,.215*sign,0]
    return cloud

def camera_report(scale=1.44,center=(.035,0,.594)):
    cases=[]
    w=scale*9/16
    for n in range(1,21):
        row=state[str(n)]
        cloud=points(row)
        xyz=np.asarray(list(cloud.values()))-center
        for degree in range(-165,181,15):
            a=np.deg2rad(degree)
            x=xyz@np.asarray([-np.sin(a),np.cos(a),0])
            j=np.argmax(abs(x))
            m=w*.5-abs(x[j])
            cases.append({'id':row['id'],'camera_deg':degree,'margin_BU':round(m,7),'fraction_canvas':round(m/w,5),
                          'critical':list(cloud)[j],'margin_vertical_BU':round(float(scale*.5-abs(xyz[:,2]).max()),7)})
    return {'note':'使用 20 个已求解骨架的骨头、部分末端和验证杆两端预测水平取景。没有使用高模、衣片或鞋底轮廓。正负角为角色自身左右。负余量表示按试片取景会越界。',
            'ortho':scale,'center':center,'case_count':len(cases),'at_risk':[s for s in cases if s['fraction_canvas']<.055],
            'by_pose':{f'P{i:02}':min((r for r in cases if r['id']==f'P{i:02}'),key=lambda r:r['margin_BU']) for i in range(20)}}

if __name__=='__main__':
    print(json.dumps(camera_report(),ensure_ascii=False,indent=1))
