"""Wireframe views from the isolated design cage and N01 broadphase lofts."""
from plates import *
from ortho import render,rgb
import numpy as np
from hashlib import sha256
from collections import Counter
P=HERE.parents[1]

def verify_and_build_loft(record):
    n=record['segments']
    theta=np.arange(n)*2*np.pi/n
    u,v=[np.asarray(record[k],float) for k in ['axis_u','axis_v']]
    rings=np.asarray(record['sections'],float)
    taper=rings[1:-1]
    vertices=(taper[:,None,:3]+taper[:,None,3,None]*np.cos(theta)[None,:,None]*u+
              taper[:,None,4,None]*np.sin(theta)[None,:,None]*v)
    xyz=np.vstack([rings[0,:3],vertices.reshape(-1,3),rings[-1,:3]])
    tri=[]
    for j in range(len(taper)):
        a=1+j*n
        for i in range(n):
            lo=a+i;hi=a+(i+1)%n
            if j==0:tri.append([0,hi,lo])
            else:tri.extend([[lo-n,hi-n,hi],[lo-n,hi,lo]])
    for i in range(n):tri.append([len(xyz)-1,a+i,a+(i+1)%n])
    f=np.array(tri,'i')
    a,bb,c=xyz[f].transpose(1,0,2)
    volume=np.sum(np.cross(bb,c)*a)/6.
    assert len(xyz)==record['vertices'] and len(f)==record['triangles']
    assert abs(volume-record['signed_volume_BU3'])<1e-12
    return xyz,f

def proxies():
    source=P.parent/'E02-neck/records/joints.json';bind=HERE.parent/'02/bindings.json'
    J=json.loads(source.read_text())
    proxy=J['proxies']
    attachment=json.loads(bind.read_text())['proxies']
    assert len(attachment)==len(proxy)==18
    vs=[];fs=[];cs=[]
    colors=['#d5cbac','#a4b6cc','#8b9fbd','#b2bccd','#e1bc89','#78bab2','#a0d8cd','#ced8be','#79aab5','#9dcbd1','#d0c9ae']
    labels=['颈部','胸廓','腰部','骨盆','肩部','上臂','前臂','手掌','大腿','小腿','足部']
    rows=[]
    for rec in proxy:
        v,f=verify_and_build_loft(rec)
        i=len(vs)
        c=colors[i if i<11 else i-7]
        if i<11:
            rows.append([rec['key'],attachment[rec['key']],len(f),c])
        cs.extend([rgb(c)]*len(f));fs.append(f+sum(map(len,vs)));vs.append(v)
    v=np.vstack(vs); f=np.vstack(fs); cs=np.asarray(cs)
    assert len(v)==1368 and len(f)==2664
    header('碰撞代理与骨骼对应',4,'CONTACT   /   BROAD PHASE','N01 静态代理重建    ·    E03 随动映射表')
    rect(48,148,1159,1240,paper,24);rect(1230,148,842,1240,paper,24)
    label(388,205,'正面',26,ink,True,'m')
    label(948,205,'右前方 60°',26,ink,True,'m')
    cameras=[]
    for coords,yaw in [((72,259,608,1081),0),((699,259,483,1081),-60)]:
        cameras.append(render(coords,v,f,yaw=yaw,wire=1.1,fill=cs,edges='#46515d',scale=1075))
    label(1273,209,'18 个独立代理',31,ink,True)
    label(2028,210,f'{len(v):,} 点    /    {len(f):,} 三角面',21,soft,False,'r')
    label(1274,291,'部位',20,soft);label(1407,291,'代理名',20,soft)
    label(1650,291,'挂接骨',20,soft);label(2025,291,'三角面',20,soft,False,'r')
    for i,(key,anchor,count,color) in enumerate(rows):
        y=352+64*i
        line(1275,y-33,2029,y-33,faint)
        dot(1284,y,9,color)
        label(1306,y,labels[i],22,ink)
        label(1407,y,key,23,ink,True,'l',True)
        label(1650,y,anchor,23,ink,True,'l',True)
        label(2025,y,str(count),22,soft,True,'r',True)
    line(1275,1027,2029,1027,faint)
    label(1276,1071,'成对代理以左侧 .L 为例，右侧 .R 使用同名右骨。',20,soft)
    rect(1265,1125,770,219,'#f5f3ee',16)
    label(1296,1175,'用于快速筛查接近区域',25,ink,True)
    label(1296,1231,'粗代理省略指缝、足弓和趾尖等细节。',21,soft)
    label(1296,1280,'定位后需用姿态下的真实高模与衣料三角面复测。',21,soft)
    label(48,1441,'工程辅助图    /    各体积与原记录逐个比对',20,soft)
    label(2071,1441,'数据来源    E02 N01 / joints.json  ·  team/02/bindings.json',20,soft,False,'r')
    save('proxies',False)
    return dict(points=len(v),triangles=len(f),proxies=attachment,volume_error_per_proxy_below=1e-12,cameras=cameras,
        inputs={x.name:sha256(x.read_bytes()).hexdigest() for x in [source,bind]})

def design():
    source=P/'work/design.npz'
    data=np.load(source)
    v=data['v'];f=data['f']
    assert len(v)==6546 and f.shape==(6544,4)
    e=np.sort(np.column_stack([f.ravel(),f[:,[1,2,3,0]].ravel()]),axis=1)
    edges,num=np.unique(e,axis=0,return_counts=True)
    assert np.array_equal(data['faces'],np.arange(len(f))) and np.array_equal(data['ids'],np.arange(len(v)))
    high=b['rest_body']['bounds_BU'][1][-1]
    ymin,ymax=v[:,1].min(),v[:,1].max()
    short=float(high-v[:,2].max())
    header('设计笼线框与接续范围',5,'ARCHIVE   /   DESIGN MESH','N01 内保留的历史设计数据块    ·    仅用于对照')
    rect(48,148,1280,1240,paper,24)
    label(92,210,'正面',26,ink,True)
    label(1278,210,'右前方 50°',26,ink,True,'r')
    label(698,210,f'{len(v):,} 点    /    {len(edges):,} 边    /    {len(f):,} 四边面',23,soft,False,'m')
    cameras=[]
    for bounds,yaw in [((74,259,595,1087),0),((700,259,595,1087),-50)]:
        cameras.append(render(bounds,v,f,yaw=yaw,wire=1.0,fill='#bbd7d3',edges='#234c58',scale=1116))
    for i,(title,center,sc,yaw,pitch) in enumerate([('左侧肩腋',(.031,.082,.863),3290,10,2),('手部接口',(.047,.192,.618),4930,24,9)]):
        x=1350;y=148+i*408
        rect(x,y,722,386,paper,22)
        cameras.append(render((x+34,y+19,652,348),v,f,yaw=yaw,pitch=pitch,center=center,scale=sc,wire=1.4,fill='#bbd7d3',edges='#234c58'))
        rect(x+23,y+22,166,52,ink,9)
        label(x+106,y+47,title,22,paper,True,'m')
    rect(1350,966,722,422,paper,24)
    label(1390,1024,'仅供拓扑对照',29,red,True)
    label(1390,1083,'低密度设计笼保留早期颈肩环线和前臂封口。',21,ink)
    label(1390,1129,'手指与后续修订的足部、后颈须以 N01 为准。',21,ink)
    line(1390,1174,2029,1174,faint)
    for title,value,y in [('设计笼上界',float(v[:,2].max()),1222),('N01 连续体上界',high,1281),('两者高度差',short,1340)]:
        label(1391,y,title,21,soft);label(2028,y,f'{value:.6f}  BU',24,ink,True,'r',True)
    label(48,1441,'工程辅助图    /    四边面内部的对角线未描边',20,soft)
    label(2071,1441,'数据来源    E03 / work / design.npz   ·   N01 / qa / body.json',20,soft,False,'r')
    save('design',False)
    return dict(points=len(v),faces=len(f),edges=len(edges),incidence=dict(Counter(map(int,num))),bounds=[v.min(0).tolist(),v.max(0).tolist()],
        N01_top=high,delta_BU=short,cameras=cameras,inputs={source.name:sha256(source.read_bytes()).hexdigest()})

if __name__=='__main__':
    out={'proxies':proxies(),'design':design()}
    (HERE/'mesh_plates.json').write_text(json.dumps(out,indent=1,ensure_ascii=False)+'\n')
