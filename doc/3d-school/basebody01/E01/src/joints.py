"""E01 review-only frames, segment links and collision proxies.

build(collection) writes only to the supplied collection and records/joints.json.
The data-only path runs in regular Python with numpy. No .blend file is opened.
Frames are right-handed. +Y aims along the chain, +Z points towards the
projected preferred bend. The two source hand matrices are used ONLY on points
and directions. A negative scale is never inherited by a locator.
"""
from pathlib import Path
import importlib.util
import json
import hashlib
import numpy as np

E = Path(__file__).resolve().parents[1]
OUT = E/'records/joints.json'
I = np.eye(3)
X,Y,Z = I

def module(stem):
    spec = importlib.util.spec_from_file_location('e01_'+stem,E/('src/'+stem+'.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def read(path):
    return json.loads((E/path).read_text())

def digest(path):
    return hashlib.sha256((E/path).read_bytes()).hexdigest()

def unit(a):
    a=np.asarray(a,float)
    n=np.linalg.norm(a)
    if n<1e-12:
        raise ValueError('zero axis')
    return a/n

def right_frame(aim,bend):
    y=unit(aim)
    z=np.asarray(bend,float)-y*np.dot(y,bend)
    if np.linalg.norm(z)<1e-8:
        p=I[np.argmin(abs(y))]
        z=p-y*np.dot(y,p)
    z=unit(z)
    x=unit(np.cross(y,z))
    z=unit(np.cross(x,y))
    return np.column_stack((x,y,z))

def mm(*pt):
    """Convenience grid of 0.001 BU, without assuming a physical height."""
    return np.array(pt,dtype=float)*.001

def record():
    hand,foot=module('hand'),module('feet')
    objs=read('records/objects.json')
    matrices={side:np.asarray(next(o['matrix'] for o in objs
               if o['name'].startswith('Hand.'+side))) for side in 'LR'}
    measured=read('research/hand/wrist.json')['min_perimeter']
    baselines=read('research/wrist/remeasured.json')
    joints={};aims={};pref={}
    collision=[];pose_data={};aux={}
    confidence={
      'survey':'几何实测点，可复算。用途仍需试弯确认。',
      'estimate':'依据可见表面或设计形体推估。试弯后再定旋心。',
      'design':'由衣层下的推断或控制需求设定。尚无直接关节测量。',
      'socket':'装配或试杆坐标。只作定位。'}
    def add(key,label,pos,parent,aim,bend,src,conf='estimate',kind='joint',region=None):
        assert key not in joints and (parent is None or parent in joints)
        joints[key]=dict(label=label,xyz=np.asarray(pos).tolist(),parent=parent,
                         kind=kind,confidence=conf,source=src,region=region)
        aims[key]=aim
        pref[key]=bend
    def at(key):
        return np.array(joints[key]['xyz'])
    def reference(key,label,xyz,parent,axis,bend,src,conf='socket',region=None):
        add(key,label,xyz,parent,axis,bend,src,conf,'socket',region)
    def control(key,label,xyz,parent,axis,bend,src,region=None):
        add(key,label,xyz,parent,axis,bend,src,'design','guide',region)
    sole={s:read('research/feet/'+s+'.json')['subdiv2']['flat_sole'] for s in 'LR'}
    floor=min(sole[s][q]['min_z'] for s in 'LR' for q in ('heel','ball'))
    floor=round(floor,8)
    ground_xy=np.array([.032,0.])
    add('ground','独立足底基准',np.r_[ground_xy,floor],None,Z,X,
        '双足细分 2 支点最低高程，平移 X 沿 A03 装配轴','survey','root')
    add('pelvis','骨盆中心',mm(31,0,630),'ground','spine',X,
        '髋间中点上方，预留腰带与坐姿分摊','design',region=4)
    add('spine','腰椎下段',mm(33,0,688),'pelvis','waist',X,
        '骨盆至窄腰过渡，独立于腰扣','design',region=3)
    add('waist','腰椎上段',mm(35,0,735),'spine','chest',X,
        'A03 躯干穿衣窄处 Z 约 0.74','design',region=3)
    add('chest','胸廓',mm(32,0,818),'waist','thorax',X,
        '胸扣下方，按躯干中心定位','design',region=2)
    add('thorax','胸椎上段',mm(31,0,884),'chest','neck',X,
        '锁骨分支与抬肩起点','design',region=2)
    add('neck','颈根',mm(37,0,921),'thorax','upper_neck',X,
        '肩斜与上颈截面下延的过渡','estimate',region=1)
    add('upper_neck','上颈',mm(43.74,.04,950),'neck','head',X,
        'A03 Z=0.950 颈部截面前后、左右极值中点','estimate',region=1)
    add('head','颅底参考旋心',mm(40.36,.07,976),'upper_neck',Z,X,
        'A03 耳下窗口内 Z=0.976 内接截面中点，待转头验证','estimate',region=1)
    reference('shoe_ground','校靴外底基准',np.r_[ground_xy,0.],'ground',Z,X,'A03 靴底 Z=0','survey')
    reference('head_mount','原头部装配基点',mm(32,0,950.5),'head',Z,X,'A03 装配记录 pivot')
    reference('crown','发顶最高点',mm(33.4617142,-8.7291102,1155.5),'head',Z,X,
              'A03 assembly.json 的 top','survey')
    reference('chin','下颏最低点',mm(101.4978219,.02068196,950.5),'head',Z,X,
              'A03 assembly.json 的 chin','survey')
    reference('brim','帽体对准轴起点',mm(33.46,0,1155.5),'head',Z,X,
              '预留帽体对准轴，帽内壁仍需按发量拟合')
    def proxy(name,parent,region,kind,stations,axis1,axis2,notes):
        # Each row stores an ellipse centre and two radii in world BU.
        a=unit(axis1); b=unit(axis2-a*np.dot(a,axis2)); n=np.cross(a,b)
        C=np.array([p for p,u,v in stations])
        if np.dot(C[-1]-C[0],n)<0: b=-b; n=-n
        if not np.all(np.diff(C@n)>0): raise ValueError('unordered '+name)
        collision.append(dict(key=name,parent=parent,region=region,shape=kind,
             axis_u=a.tolist(),axis_v=b.tolist(),segments=12,
             sections=[[*(np.asarray(p).tolist()),float(u),float(v)] for p,u,v in stations],
             use=notes))
    def loft(name,parent,region,rows,note):
        proxy(name,parent,region,'section_loft',[(mm(x,y,z),u*.001,v*.001) for x,y,z,u,v in rows],X,Y,note)
    loft('neck','neck',[1],[(37,0,913,0,0),(38,0,917,18,17),(41,0,932,21,18),
          (43.7,0,949,20.2,17),(45,0,962,20,17),(45,0,969,0,0)],'领座和颈根，后发另用上颈原表面')
    loft('chest','chest',[2],[(35,0,747,0,0),(34,0,764,38,57),(32,0,800,43.5,62),
          (31,0,829,45,65),(31,0,858,41.5,64),(32,0,888,32,65),
          (33,0,903,24,59),(35,0,914,0,0)],'上衣内侧，肩前鬓发另用当期衣料外层')
    loft('waist','spine',[3],[(33,0,674,0,0),(34,0,685,42,68),(35,0,716,37,59),
          (35,0,741,36,57),(34,0,762,38,58),(33,0,785,0,0)],'上衣下摆与腰头')
    loft('pelvis','pelvis',[4],[(32,0,579,0,0),(32,0,591,41,75),(31,0,617,49,86),
          (32,0,639,51,85),(33,0,661,48,77),(34,0,684,42,68),(34,0,706,0,0)],'短裤和裙装，坐姿须另测')
    poses={}
    for pose in ['open','half','rod']:
        blank=np.empty((0,3))
        poses[pose]=hand.deform(blank,blank,pose)[2]
    for side,sign,offset in [('L',1,10),('R',-1,20)]:
        suffix='.'+side
        def k(stem): return stem+suffix
        lab='左' if sign>0 else '右'
        m=matrices[side]; r=m[:3,:3]; t=m[:3,3]; scale=np.linalg.norm(r[:,0])
        def point(p):return np.asarray(p)@r.T+t
        dorsal,radial,proximal=[unit(d) for d in r.T]
        joints0=poses['open']['joints']
        palm=point(joints0['palm']); wrist=np.array(measured[side])
        assert np.linalg.norm(point(joints0['wrist'])-wrist)<5e-6
        elbow=mm(26,147*sign,731); shoulder=mm(32,82*sign,877)
        clav=mm(49,18*sign,892)
        add(k('clavicle'),lab+'锁骨内端',clav,'thorax',k('shoulder'),Z,
            '沿上胸前侧设置，锁骨独立抬升','design',region=2)
        control(k('scapula'),lab+'肩胛滑移',mm(9,51*sign,864),'thorax',k('shoulder'),Z,
                '肩胛带随动参考，不额外拉长肩宽',2)
        add(k('shoulder'),lab+'肩',shoulder,k('clavicle'),k('elbow'),X,
            '以肩峰内侧、上臂中心及肩斜推定，避开披肩外沿','design',region=offset+1)
        add(k('elbow'),lab+'肘',elbow,k('shoulder'),k('wrist'),X,
            '依据肩腕连线微后置，预留前屈','design',region=offset+2)
        control(k('twist_1'),lab+'前臂旋转近端',elbow+(wrist-elbow)*.33,k('elbow'),k('wrist'),dorsal,
                '前臂轴 33% 处，分摊旋前旋后',offset+3)
        control(k('twist_2'),lab+'前臂旋转远端',elbow+(wrist-elbow)*.70,k('twist_1'),k('wrist'),dorsal,
                '前臂轴 70% 处，试弯后决定权重',offset+3)
        add(k('wrist'),lab+'腕',wrist,k('twist_2'),k('palm'),-dorsal,
            'H02-S 近最小周长带截面形心（步长 0.003 粗采最小），腕旋心候选','estimate',region=offset+9)
        reference(k('seam'),lab+'前臂接续参考',baselines[side]['sections'][2]['center'],
            k('twist_2'),-proximal,-dorsal,'A03 复测 d=0.035 的横截面矩形中心','survey',offset+4)
        add(k('palm'),lab+'掌心',palm,k('wrist'),k('middle.mcp'),-dorsal,
            'H02-S 掌骨中心线','estimate',region=offset+9)
        thumb_axis=unit(r@getattr(hand,'U',np.array([0.,.66,.75])))
        for digit,name in [('thumb','拇'),('index','食'),('middle','中'),('ring','无名'),('little','小')]:
            tags=['cmc','mcp','ip','tip'] if digit=='thumb' else ['mcp','pip','dip','tip']
            pts=point(joints0[digit])
            for j,tag in enumerate(tags):
                key=k(digit+'.'+tag)
                parent=k(digit+'.'+tags[j-1]) if j else k('wrist' if digit=='thumb' else 'palm')
                aim=k(digit+'.'+tags[j+1]) if j<3 else pts[j]-pts[j-1]
                bend=-dorsal
                if digit=='thumb':
                    bend=np.cross(thumb_axis,pts[min(j+1,3)]-pts[max(j-1,0)])*np.sign(np.linalg.det(r))
                add(key,lab+name+'指 '+tag.upper(),pts[j],parent,aim,bend,
                    'H02-S 开掌中心线与静态试验关节估计','estimate','tip' if j==3 else 'digit',offset+9)
        cue=poses['rod']
        center=point(cue['center']); shaft=unit(r@np.array(cue['axis']))
        reference(k('staff'),lab+'持杖轴定位',center,k('palm'),shaft,-dorsal,
                  '左掌试杆，右侧由共享局部坐标映射，未握持实测' if side=='R' else '左掌静态握杆轴心，随握姿重新标定',
                  region=offset+9)
        aux[side]=dict(source_determinant=float(np.linalg.det(r)),dorsal=dorsal.tolist(),
           radial=radial.tolist(),rod_axis_world=shaft.tolist(),rod_center_world=center.tolist(),
           rod_radius_BU=float(cue['radius']*scale),rod_length_BU=float(cue['length']*scale),
           reference_to_wrist_BU=float(np.linalg.norm(at(k('seam'))-wrist)),
           status='左手三种几何姿态的骨点' if side=='L' else '只将开掌及器械参考点变换到右侧，未作右手试握')
        if side=='L':
            for pose,cue in poses.items():
                pose_data[pose]={tag:point(vals).tolist() for tag,vals in cue['joints'].items()}
        ankle=mm(18.5,66.8 if sign==1 else -67.5,54)
        y0=66.7 if sign==1 else -67.4
        add(k('hip'),lab+'髋',mm(31,49*sign,619),'pelvis',k('knee'),X,
            '沿大腿主轴回推至骨盆内，坐姿尚未验证','design',region=offset+5)
        add(k('knee'),lab+'膝',mm(38,53*sign,369),k('hip'),k('ankle'),-X,
            'A03 近膝截面与 E01 前弓形成的弯折向','estimate',region=offset+6)
        add(k('ankle'),lab+'踝',ankle,k('knee'),k('toe'),Z,
            '新足内外踝高度之间，近 A03 靴筒中心','estimate',region=offset+8)
        add(k('toe'),lab+'趾根总轴',mm(74,y0,25.2),k('ankle'),X,Z,
            '独立足前掌承重区前缘','estimate',region=offset+8)
        metatarsals=[(74,-15.7,25.4),(75,-5.0,25.3),(72.3,3.7,25.1),
                     (68.5,11.6,24.9),(64.5,18.9,24.6)]
        for j,(tx,ty,radius,h) in enumerate(foot.TOES):
            sx,sy,sz=metatarsals[j]
            start=mm(sx,y0+sign*sy,sz)
            tip=mm(tx,y0+sign*ty,18+h*.415)
            add(k(f'toe{j+1}'),lab+f'第{j+1}趾根',start,k('toe'),k(f'toe{j+1}.tip'),Z,
                '依据足部组跖趾候选轴心，五趾由内向外','estimate','toe',offset+8)
            add(k(f'toe{j+1}.tip'),lab+f'第{j+1}趾端',tip,k(f'toe{j+1}'),tip-start,Z,
                '足部控制网格 TOES 末端参考','estimate','tip',offset+8)
        for key,name in [('heel','足跟'),('ball','前掌')]:
            reference(k(key),lab+name+'支点',sole[side][key]['center_BU'],k('ankle'),X,Z,
                '细分 2 足底近地取样点均值','survey',offset+8)
        # Each proxy has a specific target and an independent attachment key.
        loft(k('shoulder'),k('shoulder'),[2,offset+1],
             [(32,sign*83,845,0,0),(32,sign*83,856,20,17),(32,sign*80,877,23.0,18.6),
              (32,sign*78,893,18,15),(32,sign*76,902,10,7),(32,sign*74,905,0,0)],'短袖与披肩内侧')
        def limb(name,parent,a,b,region,profile,axis,note):
            n=unit(b-a); u=unit(axis-n*np.dot(axis,n)); v=np.cross(n,u)
            proxy(k(name),k(parent),region,'tapered_capsule',
                  [(a+(b-a)*f,ru*.001,rv*.001) for f,ru,rv in profile],u,v,note)
        limb('upper_arm','shoulder',shoulder,elbow,[offset+1,offset+2],
             [(-.06,0,0),(0,19,17),(.18,19.2,17.5),(.38,17.9,16.2),(.67,17,15),
              (.89,15,13),(1,12.5,11.5),(1.07,0,0)],X,'袖子上段')
        limb('forearm','elbow',elbow,wrist,[offset+2,offset+3,offset+4],
             [(-.06,0,0),(0,11.8,11.8),(.22,13.0,13.0),(.38,14,14),(.6,11.7,13),
              (.8,10.7,13.2),(.92,9.5,12.5),(1,8.8,11.8),(1.045,0,0)],dorsal,
             '袖下段，袖口需再用手侧真实表面测距')
        proxy(k('palm'),k('palm'),[offset+9],'section_loft',
              [(point((dx,dy,z)),a*.001,b*.001) for dx,dy,z,a,b in
               [(.0,-.008,.605,0,0),(.005,-.008,.56,8,11),(.017,-.008,.49,7.6,14.5),
                (.031,-.018,.42,5.8,14),(.032,-.022,.34,5,13.5),(.032,-.025,.295,0,0)]],
              dorsal,radial,'手掌主体，拇指和指套另查')
        loft(k('thigh'),k('hip'),[offset+5,offset+6],
          [(38,sign*53,353,0,0),(38,sign*53,368,21,21),(40,sign*53,400,25,24),
           (40,sign*54,440,31,30),(40,sign*54,490,37,36),(40,sign*53,530,41,42),
           (37,sign*52,558,43,43),(31,sign*49,594,40,39),(31,sign*49,619,38,37),
           (31,sign*49,649,0,0)],'短裤、裙摆与后摆，髋部独立')
        loft(k('shin'),k('knee'),[offset+6,offset+7],
          [(18.5,y0,44,0,0),(18.5,y0,55,14,12),(18.5,y0,78,15,11),
           (20,y0,120,17,13),(22,sign*66,170,21,17),(24,sign*65,216,24,21),
           (24,sign*64,261,27,25),(24.5,sign*63,300,26,26),(30,sign*58.5,340,22,22),
           (38,sign*53,369,21,21),(39,sign*53,384,0,0)],'袜套与靴筒，膝后伸缩区另查')
        proxy(k('foot'),k('ankle'),[offset+8],'section_loft',
           [(mm(x,y0,z),a*.001,b*.001) for x,z,a,b in
             [(-5,36,0,0),(3,36,9,12),(14,36,13,17),(25,36,13,16),
              (42,32,10,5.5),(51,30,12,5.0),(58,28,15,6.1),(69,25.5,18,5.8),(75,25,12,4),(80,24,0,0)]],Y,Z,
           '鞋内包络粗测，脚趾、足弓、承重点另查')
    for key,data in joints.items():
        aim=aims[key]
        along=at(aim)-at(key) if isinstance(aim,str) else aim
        R=right_frame(along,pref[key])
        parent=data['parent']
        data.update(aim_at=aim if isinstance(aim,str) else None,
                    axes_xyz=R.T.tolist(),bend_xyz=R[:,2].tolist(),
                    edge_BU=float(np.linalg.norm(at(key)-at(parent))) if parent else 0)
    metrics={}
    for side in 'LR':
        keys=['shoulder','elbow','wrist','palm','middle.tip','hip','knee','ankle','toe']
        p={n:at(n+'.'+side) for n in keys}
        def dist(a,b):return float(np.linalg.norm(p[a]-p[b]))
        metrics[side]=dict(upper_arm=dist('shoulder','elbow'),forearm=dist('elbow','wrist'),
             hand_chord=dist('wrist','middle.tip'),thigh=dist('hip','knee'),
             shin=dist('knee','ankle'),foot_chord=dist('ankle','toe'))
    centers={key:float(np.linalg.norm(at(key+'.L')-at(key+'.R')))
             for key in ['shoulder','elbow','wrist','palm','hip','knee','ankle','toe']}
    z_neck=read('records/slices.json')
    def nx(z):return np.asarray(z_neck['neck'+str(z)][0][2:]).tolist()
    slope=(nx(.96)[0][0]-nx(.94)[0][0])/.02
    result=dict(version='E01',units='BU',axes=['+X 前','+Y 角色左侧','+Z 向上'],
       pose='A-Pose · A03 世界坐标，原靴底 Z=0',
       purpose='静态定位与代理几何。肩髋等隐藏旋心、握持和变形待后续验证。',
       frame='axes_xyz 依次存三条单位轴的世界分量。+Y 沿指向，+Z 为偏好弯曲方向在法平面上的投影，+X 为两者叉积。导向参考不等同于铰链限位。',
       confidence=confidence,joints=joints,centers_BU=centers,distances_BU=metrics,
       head=dict(A03_mount=at('head_mount').tolist(),historical_test_axis=[.043,0,.96],
                 section_z_0950=nx(.95),section_z_0976=nx(.976),
                 neck_tilt_deg=float(np.degrees(np.arctan(slope))),
                 crown_top_Z=1.1555,chin_Z=.9505,H=.205,with_school_boot_H=1.1555/.205,
                 independent_H=(1.1555-floor)/.205),
       support=dict(ground_Z=floor,root_offset_bare_to_ground=[0,0,-floor],
         root_offset_original_boot=[0,0,0],support_samples=sole,
         basis='脚跟及前掌各自最低区域的样本中心，双侧均为细分 2。换鞋重求接地，不缩放骨长。'),
       hands=aux,left_hand_landmarks=pose_data,proxies=collision,
       proxy_format='sections 每一行是 [x, y, z, 半轴 u, 半轴 v]，全部为世界 BU。两端为极点，其余为等角截圈。分区编号对应身体区域。仅用作宽相位初筛。',
       sources={p:digest(p) for p in ['src/joints.py','src/feet.py','src/hand.py','records/objects.json',
          'research/feet/L.json','research/feet/R.json','research/hand/wrist.json','research/wrist/remeasured.json',
          'records/slices.json','../A03-baseline.json']})
    return result

def proxy_mesh(d):
    n=d['segments']
    q=np.arange(n)*2*np.pi/n
    u,v=np.asarray(d['axis_u']),np.asarray(d['axis_v'])
    rings=np.asarray(d['sections'])
    vertices=[rings[0,:3].tolist()]; faces=[]
    for j,(x,y,z,ru,rv) in enumerate(rings[1:-1]):
        start=len(vertices)
        vertices.extend(([x,y,z]+ru*np.outer(np.cos(q),u)+rv*np.outer(np.sin(q),v)).tolist())
        for i in range(n):
            a=start+i; b=start+(i+1)%n
            if j==0: faces.append((0,b,a))
            else: faces.extend(((a-n,b-n,b),(a-n,b,a)))
    end=len(vertices)
    vertices.append(rings[-1,:3].tolist())
    for i in range(n):
        faces.append((end,start+i,start+(i+1)%n))
    return np.asarray(vertices),np.asarray(faces,dtype=np.int32)

def validate(r):
    pts=r['joints']; shapes=r['proxies']
    assert len(shapes)==18 and len({p['key'] for p in shapes})==18
    assert len([d for d in pts.values() if d['parent'] is None])==1
    ortho=0.; det=[]; counts=[0,0]
    for key,d in pts.items():
        axes=np.asarray(d['axes_xyz'])
        ortho=max(ortho,float(np.abs(axes@axes.T-I).max()))
        det.append(float(np.linalg.det(axes)))
        if d['parent']:
            assert d['parent'] in pts and d['edge_BU']>0
        assert np.isfinite(d['xyz']).all()
        assert np.allclose(axes[2],d['bend_xyz'])
        n=key
        for depth in range(len(pts)+1):
            n=pts[n]['parent']
            if n is None:break
        else:raise AssertionError('cyclic hierarchy')
    assert ortho<1e-10 and min(det)>.9999999
    for p in shapes:
        assert p['parent'] in pts
        v,f=proxy_mesh(p)
        assert np.isfinite(v).all()
        a,b,c=v[f].transpose(1,0,2)
        n=np.cross(b-a,c-a)
        area=np.linalg.norm(n,axis=1)*.5
        vol=float(np.sum(a*n)/6.)
        edges=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
        directed=set(map(tuple,edges))
        assert len(directed)==len(edges) and directed==set(map(tuple,edges[:,::-1]))
        assert area.min()>1e-13 and vol>0
        p.update(vertices=len(v),triangles=len(f),signed_volume_BU3=vol,min_area_BU2=float(area.min()))
        counts[0]+=len(v);counts[1]+=len(f)
    r['checks']=dict(markers=len(pts),links=len(pts)-1,det_min=min(det),det_max=max(det),
          max_orthogonality_error=ortho,proxies=len(shapes),proxy_vertices=counts[0],
          proxy_triangles=counts[1],closed_oriented_positive_volume=True,
          parent_chains_acyclic=True,physical_simulation=False)
    return r

def save(r):
    payload=json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2)+'\n'
    if not OUT.exists() or OUT.read_text()!=payload:
        OUT.write_text(payload)
    return r

def build(collection):
    """Create E01 frames and links with no selected-object or scene changes."""
    import bpy
    from mathutils import Matrix
    r=validate(record())
    worlds={}; markers={}
    def register(obj,kind,key,parent,world):
        obj.hide_render=True
        obj['E01_kind']=kind; obj['E01_key']=key
        if parent:
            obj.parent=markers[parent]
            obj.matrix_basis=worlds[parent].inverted_safe()@world
        else:
            obj.matrix_basis=world
        collection.objects.link(obj)
        return obj
    for key,d in r['joints'].items():
        mat=Matrix(np.asarray(d['axes_xyz']).T.tolist()).to_4x4()
        mat.translation=d['xyz']
        o=bpy.data.objects.new('E01.P • '+key,None)
        markers[key]=register(o,'marker',key,d['parent'],mat)
        worlds[key]=mat
        o.empty_display_type='ARROWS' if d['kind'] in ['socket','root'] else 'SPHERE'
        small=d['kind'] in ['digit','tip','toe']
        o.empty_display_size=.00135 if small else (.007 if o.empty_display_type=='ARROWS' else .004)
        o.show_in_front=True
        o['label']=d['label']; o['confidence']=d['confidence'];o['source']=d['source']
        if d['region'] is not None:o['E01_region']=d['region']
        if d['parent']:
            # Each edge is parent's local geometry. Changing a locator's rotation
            # moves its entire subtree, with no action, rig or driver attached.
            parent=d['parent']; local=worlds[parent].inverted_safe()@mat
            path=bpy.data.curves.new('E01.B • '+key,'CURVE')
            path.dimensions='3D';path.resolution_u=1
            line=path.splines.new('POLY');line.points.add(1)
            line.points[0].co=(0,0,0,1);line.points[1].co=(*local.translation,1)
            edge=register(bpy.data.objects.new(path.name,path),'link',key,parent,worlds[parent])
            edge.show_in_front=True
            edge['length_BU']=d['edge_BU']
    for p in r['proxies']:
        v,f=proxy_mesh(p); key=p['key']; parent=p['parent']
        # Keep the origin at the driving landmark. All transforms have scale +1.
        R=np.asarray(r['joints'][parent]['axes_xyz'])
        local=(v-np.asarray(r['joints'][parent]['xyz']))@R.T
        mesh=bpy.data.meshes.new('E01.C • '+key)
        mesh.from_pydata(local.tolist(),[],f.tolist());mesh.update()
        o=register(bpy.data.objects.new(mesh.name,mesh),'proxy',key,parent,worlds[parent])
        o.display_type='WIRE'; o.show_in_front=False
        o['E01_regions']=p['region'];o['use']=p['use']
    return save(r)

if __name__=='__main__':
    data=save(validate(record()))
    print(data['checks'])
