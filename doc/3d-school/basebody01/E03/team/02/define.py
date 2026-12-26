"""Generate the E03 rig specification, rest-axis transport and N01 bindings.

Run in regular Python with numpy. Inputs are deliberately limited to current
marker coordinates, the static sports-hair guides and the workflow manifest.
Writes exclusively into the directory containing this script.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
EXPECTED="e42c49deea96f43789fd9ea796016154e86098b71bd55bb913d360d14aba6e2d"
HAIR=BASE/"E01/research/hair/sports_K.json"
A=np.eye(3)
X,Y,Z=A

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(name,data):
    s=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    path=HERE/name
    if not path.exists() or path.read_text()!=s:
        path.write_text(s)

def unit(v):
    v=np.asarray(v,float)
    assert np.isfinite(v).all() and np.linalg.norm(v)>1e-10
    return v/np.linalg.norm(v)

def frame(y,z):
    y=unit(y)
    x=unit(np.cross(y,z))
    return np.column_stack([x,y,np.cross(x,y)])

def transport(m,y):
    """Shortest rotation taking m[:,1] onto unit vector y."""
    y=unit(y)
    a=m[:,1]
    d=a@y
    assert d>-.9999
    x1,x2,x3=np.cross(a,y)
    K=np.array([[0,-x3,x2],[x3,0,-x1],[-x2,x1,0]])
    return (A+K+K@K/(1+d))@m

def roll_degrees(m,n):
    x=transport(m,n[:,1])[:,0]
    return float(np.degrees(np.arctan2(n[:,1]@np.cross(x,n[:,0]),x@n[:,0])))

def generate():
    source=BASE/"E02-neck/records/joints.json"
    ref=json.loads((BASE/"CURRENT.json").read_text())
    assert ref['joints']=='E02-neck/records/joints.json'
    assert sha(source)==ref['joints_sha256']==EXPECTED
    data=json.loads(source.read_text())
    assert data['calibration']['surface_sha256']==ref['surface_sha256']
    j=data['joints']
    p={k:np.array(v['xyz']) for k,v in j.items()}
    old_axes={k:np.array(v['axes_xyz']).T for k,v in j.items()}
    assert len(j)==106
    links=0
    length_error=ortho=0.
    for k,d in j.items():
        assert np.isfinite(p[k]).all()
        R=old_axes[k]
        assert np.isfinite(R).all() and np.linalg.det(R)>.999999
        ortho=max(ortho,float(np.max(abs(R.T@R-A))))
        if d['parent']:
            length_error=max(length_error,abs(np.linalg.norm(p[k]-p[d['parent']])-d['edge_BU']))
            links+=1
        chain=set()
        a=k
        while a is not None:
            assert a not in chain
            chain.add(a)
            a=j[a]['parent']
        assert 'ground' in chain
    assert links==105 and ortho<1.e-9 and length_error<1.e-8
    guides=json.loads(HAIR.read_text())
    table={}
    F={}
    T={}
    anchors={}
    paths={}
    def bone(name,parent,head,tail,marker=None,bend=None,group='trunk',deform=True,label=None):
        assert name not in table
        assert parent in table or (name=='world' and parent is None)
        if isinstance(head,str):
            marker=head if marker is None else marker
            head=p[head]
        if isinstance(tail,str):
            tail=p[tail]
        head,tail=np.array(head,float),np.array(tail,float)
        z=old_axes[marker][:,2] if bend is None else bend
        length=float(np.linalg.norm(tail-head))
        assert length>.0001 and len(name.encode())<64
        F[name]=frame(tail-head,z)
        T[name]=F[name]
        conn=parent is not None and np.linalg.norm(head-table[parent]['tail'])<1e-9
        table[name]=dict(name=name,parent=parent,head=head.tolist(),tail=tail.tolist(),
            roll_axis=None,deform=bool(deform),connected=bool(conn),length_BU=length,
            group=group,marker=marker,label=label or j[marker]['label'],
            confidence=j[marker]['confidence'] if marker else 'design')
        if marker:
            assert marker not in anchors
            anchors[marker]=name
    def path(name,order,anchor):
        i=order.index(anchor)
        for seq in (order[i:],order[:i+1][::-1]):
            for a,b in zip(seq,seq[1:]):
                T[b]=transport(T[a],F[b][:,1])
        paths[name]=dict(anchor=anchor,bones=order)
    # Identical world and local bases on the two translation controls.
    bone('world',None,[0,0,0],Y*.145,bend=Z,group='control',deform=False,label='世界根')
    bone('root','world','ground',p['ground']+Y*.084,bend=Z,group='control',deform=False,label='身体根及接地')
    centers=['pelvis','spine','waist','chest','thorax','neck','upper_neck','head']
    trunk=['pelvis','lumbar','spine','chest','upper_chest','neck_lower','neck_upper','head']
    for i,(a,b) in enumerate(zip(centers,trunk)):
        end=centers[i+1] if i+1<len(centers) else p['head']+Z*.145
        bone(b,trunk[i-1] if i else 'root',a,end)
    path('spine',trunk,'chest')
    bone('head_mount','head','head_mount',p['head_mount']+Z*.011,group='reference',deform=False)
    anchors.update(crown='head',chin='head',brim='head',shoe_ground='root')
    for side in 'LR':
        def s(k):
            return k+'.'+side
        def limb(name,parent,a,b,**kw):
            bone(s(name),parent if parent in trunk else s(parent),s(a) if isinstance(a,str) else a,
                 s(b) if isinstance(b,str) else b,**kw)
        limb('clavicle','upper_chest','clavicle','shoulder',group='arm')
        limb('scapula','clavicle','scapula','shoulder',group='helper')
        limb('upper_arm','clavicle','shoulder','elbow',group='arm')
        limb('forearm','upper_arm','elbow','wrist',group='arm')
        # Parallel branch. The distal point is exactly the wrist. It overlaps the
        # forearm by design, so the active helper can be hidden as a collection.
        limb('twist','forearm',p[s('elbow')],p[s('wrist')],bend=F[s('forearm')][:,2],
             group='helper',label='前臂旋转分摊')
        limb('hand','forearm','wrist','palm',group='arm')
        limb('palm','hand','palm','middle.mcp',group='arm')
        path(s('arm'),[s(a) for a in ('upper_arm','forearm','hand','palm')],s('forearm'))
        for k in ('twist_1','twist_2','seam'):
            anchors[s(k)]=s('twist')
        for finger in ('thumb','index','middle','ring','pinky'):
            m='little' if finger=='pinky' else finger
            labels=('cmc','mcp','ip','tip') if m=='thumb' else ('mcp','pip','dip','tip')
            parts=[m+'.'+x for x in labels]
            names=[finger+'.'+n for n in ('01','02','03','tip')]
            for i in range(3):
                par=names[i-1] if i else 'hand' if m=='thumb' else 'palm'
                limb(names[i],par,parts[i],parts[i+1],group='hand')
            point=p[s(parts[-1])]
            limb(names[-1],names[-2],parts[-1],point+F[s(names[-2])][:,1]*.0035,
                 group='reference',deform=False)
            path(s(finger),[s(a) for a in names],s(names[0]))
        shaft=p[s('staff')]
        limb('staff','palm','staff',shaft+old_axes[s('staff')][:,1]*.03,group='reference',deform=False)
        # N01 'ball' is a contact sample. It is intentionally not an axis
        # of rotation. The metatarsal axis lies inside the foot instead.
        ankle=p[s('ankle')]
        toe=p[s('toe')]
        ball=ankle+.80*(toe-ankle)
        limb('thigh','pelvis','hip','knee',group='leg')
        limb('shin','thigh','knee','ankle',group='leg')
        limb('foot','shin','ankle',ball,bend=Z,group='leg')
        limb('ball','foot',ball,'toe',bend=Z,group='leg',label='前掌屈伸')
        limb('toes','ball','toe',toe+X*.022,bend=Z,group='leg')
        path(s('leg'),[s(a) for a in ('thigh','shin','foot','ball','toes')],s('foot'))
        for n in range(1,6):
            k='toe'+str(n)
            limb(k,'toes',k,k+'.tip',group='reference',deform=False)
            anchors[s(k+'.tip')]=s(k)
        for k,parent in (('heel','foot'),('ball','ball')):
            limb(k+'_contact',parent,k,p[s(k)]+X*.008,group='reference',deform=False)
        G=np.asarray(guides[side]['guide_BU'])
        limb('hair','head',G[0],G[28],group='hair',label='鬓发根段',bend=X)
        limb('hair_tip','hair',G[28],G[70],group='hair',label='鬓发末段',bend=X)
    assert set(anchors)==set(j)
    assert len(data['proxies'])==18
    proxies={a['key']:anchors[a['parent']] for a in data['proxies']}
    max_err=0.
    for name,b in table.items():
        t=T[name]
        f=F[name]
        convert=t.T@f
        err=max(abs(np.linalg.det(t)-1),np.max(abs(t.T@t-A)),np.max(abs(t@convert-f)))
        max_err=max(max_err,float(err))
        b.update(roll_axis=t[:,2].tolist(),axes_xyz=t.T.tolist(),function_to_local=convert.tolist(),
                 local_flex_axis=convert[:,0].tolist(),function_roll_degrees=roll_degrees(t,f))
        if name.endswith('.L'):assert name[:-1]+'R' in table
        if name.endswith('.R'):assert name[:-1]+'L' in table
        assert (b['deform'] and b['group'] not in ('control','reference')) or not b['deform']
    assert max_err<1e-10
    follow={}
    for key,info in paths.items():
        seq=info['bones']
        for a,b in zip(seq,seq[1:]):
            follow[a+' / '+b]=dict(functional_deg=roll_degrees(F[a],F[b]),rig_deg=roll_degrees(T[a],T[b]))
    worst=max(abs(v['rig_deg']) for v in follow.values())
    assert worst<1e-9
    write('bones.json',list(table.values()))
    write('bindings.json',dict(markers=anchors,proxies=proxies,chains=paths,
        note='marker 映射用于取所属骨的静止到姿态变换。未改变 N01 原有空物体或父子参考连线。'))
    stats=dict(source_joints_sha256=sha(source),source_surface_sha256=ref['surface_sha256'],
        hair_guide_sha256=sha(HAIR),spec_sha256=sha(HERE/'bones.json'),
        markers=len(j),links=links,proxies=len(proxies),edge_error_BU=float(length_error),
        original_axes_error=ortho,max_basis_error=max_err,max_transport_roll_deg=worst,
        bones=len(table),deforming_bones=sum(b['deform'] for b in table.values()),
        groups=Counter(b['group'] for b in table.values()))
    write('transport.json',dict(stats=stats,rolls=follow))
    print(json.dumps(stats,ensure_ascii=False,indent=2))
if __name__=='__main__':
    generate()
