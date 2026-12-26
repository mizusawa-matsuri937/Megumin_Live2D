"""Independent rotations of each lower-limb edit-bone axis, isolated per joint."""
from draw_rig import *
from math import pi
from math import atan2
colors=['#bd4259','#127676','#3b69ab']

def arrow(a,b,c,w=4,r=15):
    a,b=map(np.array,(a,b))
    u=b-a;u=u/np.linalg.norm(u)
    v=np.array([-u[1],u[0]])
    line(*a,*(b-u*(r*.32)),c,w)
    poly([b,b-u*r+v*r*.48,b-u*r-v*r*.48],c)

def rotate(key,deg):
    rec=index[key]
    m=np.array(rec['axes_xyz']).T
    a=m@rec['local_flex_axis']
    assert np.abs(m.T@m-np.eye(3)).max()<1e-10 and np.linalg.det(m)>0
    assert abs(np.linalg.norm(a)-1)<1e-10
    v=np.array(rec['tail'])-rec['head']
    t=np.radians(np.linspace(0,deg,19))[:,None]
    offsets=v*np.cos(t)+np.cross(a,v)*np.sin(t)+a*(a@v)*(1-np.cos(t))
    assert np.max(abs(np.linalg.norm(offsets,axis=1)-np.linalg.norm(v)))<1e-12
    return m,a,offsets

def axes():
    rows=[('thigh','髋部前屈',35),('shin','膝部后屈',35),('foot','踝背屈',18),('toes','趾部上弯',20)]
    header('髋膝旋向与足底支点',3,'LOWER LIMB   /   LOCAL AXES','基于骨表的独立旋转试算    ·    角度为功能轴增量')
    P=projection(-57,18)
    metrics={}
    for i,(name,title,deg) in enumerate(rows):
        x=48+i*511
        rect(x,148,490,621,paper,22)
        label(x+34,203,title,29,ink,True)
        label(x+454,203,name+'.L',23,soft,True,'r',True)
        line(x+35,244,x+452,244,faint)
        center=np.array([x+233 if i<2 else x+153,367 if i<2 else 468])
        m,ax,vs=rotate(name+'.L',deg)
        for side in 'LR':
            key=name+'.'+side
            mat,axis,lines=rotate(key,deg)
            delta=lines[-1]-lines[0]
            assert delta[0]>0 if name=='thigh' else delta[0]<0 if name=='shin' else delta[2]>0
            metrics[key]=dict(delta_deg=deg,local_axis=index[key]['local_flex_axis'],
                world_axis=axis.tolist(),world_tip_delta_BU=delta.tolist(),
                length_error_BU=abs(np.linalg.norm(lines[0])-np.linalg.norm(lines[-1])))
        proj=lambda vector,scale:center+(P@vector)[:2]*np.array([scale,-scale])
        norm=np.linalg.norm(vs[0])
        length=233 if i<2 else 254
        points=[proj(v,length/norm) for v in vs]
        bone(center,points[0],muted,11)
        bone(center,points[-1],ink,9)
        for a,b in zip(points,points[1:]):line(*a,*b,ochre,3)
        arrow(points[-3],points[-1],ochre,3,11)
        for j,(v,c,k) in enumerate(zip(m.T,colors,'XYZ')):
            end=proj(v,86)
            arrow(center,end,c,4,13)
            label(*(proj(v,115)+np.array([0,(-12 if k=='X' and i==1 else 0)])),k,21,c,True,'m',True)
        dot(*center,6,ink)
        label(x+36,674,f'+{deg}°',29,ochre,True,'l',True)
        delta=metrics[name+'.L']['world_tip_delta_BU']
        j=0 if i<2 else 2
        label(x+450,673,('骨尾 X 变化  ' if i<2 else '骨尾 Z 变化  ')+f'{delta[j]:+.5f}',21,soft,True,'r')
        label(x+34,727,f'原骨长    {norm:.6f} BU',19,soft)
    rect(48,790,1020,598,paper,22)
    rect(1090,790,982,598,paper,22)
    label(87,850,'弯曲轴的局部分量',28,ink,True)
    for x,c,k in zip((645,754,862),colors,'XYZ'):
        dot(x,850,7,c);label(x+19,850,'局部 '+k,18,c,True)
    label(87,914,'骨名',20,soft)
    label(527,914,'左侧   (X, Y, Z)',20,teal,True,'r')
    label(979,914,'右侧   (X, Y, Z)',20,red,True,'r')
    for i,(name,t,deg) in enumerate(rows):
        y=980+i*65
        line(87,y-33,1022,y-33,faint)
        label(88,y,name,23,ink,True,'l',True)
        for s,x in [('L',527),('R',979)]:
            axis=np.array(metrics[name+'.'+s]['local_axis'])
            label(x,y,'   '.join(f'{v:+.4f}' if abs(v)>.00005 else ' 0.0000' for v in axis),23,ink,False,'r',True)
    line(87,1215,1022,1215,faint)
    label(86,1267,'膝部的功能轴接近局部 -X。髋、踝和趾部则接近局部 +X。',22,ink,True)
    label(86,1324,'图中灰线为初始骨，深线为只旋转该骨的结果，金色弧线为骨尾路径。',20,soft)
    label(1134,849,'双足俯视',28,ink,True)
    label(2025,849,'+X 朝上    /    +Y 角色左侧朝左',20,soft,False,'r')
    mid=1576; sc=3680; base=1297
    xy=lambda v:np.array([mid-v[1]*sc,base-v[0]*sc])
    for s,colr in [('L',teal),('R',red)]:
        nodes=['foot','ball','toes']+['toe%d'%j for j in range(1,6)]
        for k in nodes:
            h=index[k+'.'+s]
            bone(xy(h['head']),xy(h['tail']),colr if h['deform'] else muted,7 if h['deform'] else 4)
        for k in ('heel','ball'):
            u=xy(q[k+'.'+s]);dot(*u,10,ochre);dot(*u,5,paper)
        label(mid+(-246 if s=='L' else 246),1334,('左足  L' if s=='L' else '右足  R'),22,colr,True,'m')
    for k,title,y in [('toe','趾根总轴',959),('ball','前掌承重点',1087),('ankle','踝部中心',1207),('heel','足跟支点',1275)]:
        label(mid,y,title,20,ochre if k in ('heel','ball') else ink,True,'m')
        for s,sign in [('L',-1),('R',1)]:
            p=xy(q[k+'.'+s])
            line(mid+sign*80,y,p[0]-sign*15,p[1],muted,1.4)
    label(49,1441,'四图独立缩放，只验证骨轴与方向。分趾骨为定位参考。',20,soft)
    label(2070,1441,'数据来源    team/02/bones.json   ·   E02 N01 / joints.json    /    BU',20,soft,False,'r')
    save('axes')
    (HERE/'axis_trials.json').write_text(json.dumps(metrics,indent=1)+'\n')

if __name__=='__main__':axes()
