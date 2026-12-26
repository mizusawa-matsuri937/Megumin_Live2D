"""Read-only right-hand world to C01 transforms. Blender coordinates, column vectors."""
import hashlib,json,sys,struct
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BODY=HERE.parents[1]
sys.path.insert(0,str(BODY/'stageC2'/'hands'))
sys.path.insert(0,str(BODY/'stageC2-3'/'qa'))
import audit as c
import check_hand as h
SRC=BODY/'stageC2-3b'/'model'/'H02-S.glb'
MASTER=BODY/'stageC'/'compatible'/'C01_blender.glb'
DIGITS=('little','ring','middle','index','thumb')
WIDTHS=(.030,.034,.052,.070,.090,.0925,.110,.120,.128)
SW=0.0925
shape=json.loads((BODY/'stageC2-3b'/'records'/'shape.json').read_text())
orig=json.loads((BODY/'stageC2-3'/'qa'/'hand_geometry.json').read_text())
assert h.sha(SRC)==shape['output_sha256']=='22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5'
assert c.verify_source()==h.sha(MASTER)

def read_h():
    with SRC.open('rb') as fp:
        magic,vers,n,njson,kind=struct.unpack('<4sIII4s',fp.read(20))
        assert magic==b'glTF' and vers==2 and kind==b'JSON'
        doc=json.loads(fp.read(njson))
        size,bt=struct.unpack('<I4s',fp.read(8))
        assert bt==b'BIN\0' and n==fp.tell()+size
        pos0=fp.tell()
    def mapped(index,typ,cols):
        a=doc['accessors'][index]
        view=doc['bufferViews'][a['bufferView']]
        assert a['componentType']==(5126 if typ=='<f4' else 5125) and view.get('byteStride',cols*4)==cols*4
        start=pos0+view.get('byteOffset',0)+a.get('byteOffset',0)
        return np.memmap(SRC,dtype=typ,mode='r',offset=start,shape=(a['count'],cols))
    node,=doc['nodes']
    assert not {'matrix','rotation','scale'}.intersection(node)
    prim,=doc['meshes'][node['mesh']]['primitives']
    pts=mapped(prim['attributes']['POSITION'],'<f4',3)
    tri=mapped(prim['indices'],'<u4',1).reshape(-1,3)
    gl=pts+np.asarray(node['translation'])
    return gl[:,[0,2,1]]*[1,-1,1],tri,node['translation']

def unit(p):
    return p/np.linalg.norm(p)
def mid(q):
    return (q.min(0)+q.max(0))/2
def center(q):
    # area centroid of section contour
    a,b=q[:-1],q[1:]
    s=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    return ((a+b)*s[:,None]).sum(0)/(3*s.sum())

def landmarks(p,f):
    k=SW/(orig['arm']['wrist']['s']*np.ptp(p[:,2]))
    pp,ff,_=h.weld(p,f)
    sec=h.make_sectioner(pp,ff)
    feat={}
    records={}
    for name in DIGITS:
        tip=orig['branches']['tips'][name]['blender']
        keep=np.abs(p[:,1]-tip[1])<.029
        z=p[keep,2].min()
        assert abs(tip[2]-z)<1e-7
        feat[name]=p[keep&(p[:,2]==z)].mean(0)
    for s in (*WIDTHS,.14,.148):
        q,extra=sec(s/k)
        assert extra==0
        if s<.04:
            assert len(q)==4
            for name,r in zip(DIGITS[:4],sorted(q,key=lambda a:mid(a)[1])):
                feat[(s,name)]=np.r_[center(r),s/k]
        else:
            r=max(q,key=h.area)
            feat[s]=np.r_[center(r),s/k]
            if s==.052:
                r2=min(q,key=h.area)
                feat[(s,'thumb')]=np.r_[center(r2),s/k]
            records[s]=dict(center=feat[s],width_depth=np.ptp(r,0)[::-1]*k)
    return feat,records,k

def targets(mapped,sign):
    # C01 local p uses +x toward little, +y dorsal, +z proximal. Convert to BU.
    p,f,_,o,A=c.prepare(mapped,sign)
    p=p/1000
    origin=o/1000
    sec=c.sectioner(p,f)
    qdir=np.column_stack([A[:,1],-A[:,0],A[:,2]])
    def world(u):return origin+A@u
    feat={}
    records={}
    expected=json.loads((BODY/'stageC2'/'hands'/'metrics.json').read_text())['right' if sign<0 else 'left']
    for name in DIGITS:
        old=np.array(expected['fingers'][name]['tip_world_BU'])
        actual=world(p[np.argmin(np.linalg.norm(p-((old-origin)@A),axis=1))])
        assert np.linalg.norm(actual-old)<1e-6
        feat[name]=actual
    for s in WIDTHS:
        q=sec(s)
        if s<.040:
            assert len(q)==4
            for name,r in zip(DIGITS[:4],reversed(q)):
                feat[(s,name)]=world(np.r_[center(r),s])
        else:
            # Isolate closest ring to the wrist when the sleeve is also cut.
            if s<=.0925:
                r=max([q0 for q0 in q if np.linalg.norm(mid(q0))<.020 and np.ptp(q0[:,0])<.060],key=h.area)
            else:
                r=min([q0 for q0 in q if np.ptp(q0[:,0])>.018],key=h.area)
            feat[s]=world(np.r_[center(r),s])
            if s==.052:
                r2=min(q,key=h.area)
                feat[(s,'thumb')]=world(np.r_[center(r2),s])
            records[s]=dict(center=feat[s],width_depth=np.ptp(r,0))
    return feat,records,qdir

def orient(src,dst,template,k,wx=1):
    weights={'little':.70,'ring':1.,'middle':1.75,'index':1.,'thumb':2.,
             .052:1.5,.070:1.,.090:6.,.0925:10.,.110:7.,.120:4.,(.052,'thumb'):1.5}
    for s in (.030,.034):
        for name in DIGITS[:4]:
            weights[s,name]=.40
    x=np.array([src[t] for t in weights])*k
    y=np.array([dst[t] for t in weights])
    w=np.array(list(weights.values()))
    cx=np.average(x,axis=0,weights=w)
    cy=np.average(y,axis=0,weights=w)
    cov=(w[:,None]*(y-cy)).T@(x-cx)
    # Soft angular prior on dorsal and forearm axes (in BU squared)
    cov+=template@np.diag([.0008,.0002,.002])*wx
    U,_,Vt=np.linalg.svd(cov)
    R=U@np.diag([1,1,np.sign(np.linalg.det(template)*np.linalg.det(U@Vt))])@Vt
    t=cy-R@cx
    M=np.eye(4);M[:3,:3]=k*R;M[:3,3]=t
    return M,R,t

def angle(a,b):
    return np.rad2deg(np.arccos(np.clip(unit(a)@unit(b),-1,1)))
def summary(p,source,sections,k,dest,target,prior,side):
    M,R,t=orient(source,dest,prior,k)
    assert np.allclose(R.T@R,np.eye(3),atol=1e-9)
    assert abs(np.linalg.det(R)-(1 if side=="R" else -1))<1e-8
    project=lambda v:k*R@v+t
    err=lambda key:np.linalg.norm(project(source[key])-dest[key])
    mapped={key:project(source[key]) for key in DIGITS}
    tips={key:dict(center=mapped[key],original=dest[key],distance=err(key)) for key in DIGITS}
    angle_thumb=angle(R@(source['thumb']-source[.052]),dest['thumb']-dest[.052])
    angle_prox=angle(R@(source[.120]-source[SW]),dest[.120]-dest[SW])
    landmarks={}
    for s,section in sections.items():
        rec=dict(center=project(section['center']),bare_width_depth=section['width_depth'])
        if s in target:rec.update(c01_center=dest[s],c01_outer_width_depth=target[s]['width_depth'],distance=err(s))
        landmarks[str(s)]=rec
    placed=p@(k*R.T)+t
    assert np.all(placed[:,1]*(-1 if side=='R' else 1)>0.)
    return dict(matrix=M,determinant=np.linalg.det(M[:3,:3]),scale=k,
                axis_dorsal=R[:,0],axis_toward_thumb=R[:,1],axis_ascending=R[:,2],
                fitted_wrist=project(source[SW]),target_wrist=dest[SW],wrist_error=err(SW),
                tip_rms=np.sqrt(np.mean([err(n)**2 for n in DIGITS])),tips=tips,
                angle_difference_deg=dict(dorsal=angle(R[:,0],prior[:,0]),
                                          palm_to_thumb_tip=angle_thumb,wrist_to_forearm=angle_prox),
                shell_bounds=[placed.min(0),placed.max(0)],
                arm_extension=k*np.ptp(p[:,2])-SW,
                sections=landmarks)

def clean(o):
    if isinstance(o,dict):return {k:clean(v) for k,v in o.items()}
    if isinstance(o,(tuple,list)):return [clean(v) for v in o]
    if isinstance(o,np.ndarray):return clean(o.tolist())
    if isinstance(o,(float,np.floating)):return round(float(o),13)
    return o

def run():
    p,f,tr=read_h()
    src,sections,k=landmarks(p,f)
    m=c.read()
    out={}
    for side,sign in (('R',-1),('L',1)):
        dst,targets_c,base=targets(m,sign)
        out[side]=summary(p,src,sections,k,dst,targets_c,base,side)
    return clean(out)
if __name__=='__main__':
    out=run()
    result=HERE/'placement.json'
    if result.exists():assert json.loads(result.read_text())==out
    else:result.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    for side,rec in out.items():print(side,rec['determinant'],rec['tip_rms'],rec['wrist_error'],rec['angle_difference_deg'])
