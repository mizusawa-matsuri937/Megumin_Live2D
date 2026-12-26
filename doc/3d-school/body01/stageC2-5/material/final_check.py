"""Read-only C2-4/C2-5 PNG comparison. Writes final_* records only when requested.
The colour source is the designated Live2D half-body image, never a trial cloth.
"""
from pathlib import Path
from functools import lru_cache
import hashlib,math,json,sys
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parent
S=D.parent
R=D.parents[4]
V=S/'review'
BEFORE='before'
AFTER='after'
STATES=(BEFORE,AFTER)
def read(path):return json.loads(path.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def hex8(v):return '#'+''.join('%02X'%int(round(float(a))) for a in v)
def rgb(c):return np.asarray(list(bytes.fromhex(c[1:])),float)
def lab(v):
    c=np.asarray(v,float)/255.
    l=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
    m=np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])
    xyz=np.matmul(l,m.T)/[.95047,1,1.08883]
    q=6/29
    t=np.where(xyz>q**3,np.cbrt(xyz),xyz/(3*q*q)+4/29)
    x,y,z=np.moveaxis(t,-1,0)
    return np.stack([116*y-16,500*(x-y),200*(y-z)],axis=-1)
def de(a,b):return float(np.linalg.norm(lab(a)-lab(b)))
def rs(x):return round(float(x),3)
def mid(p):return np.median(p.reshape(-1,3),axis=0)
refs=read(D/'metrics.json')['reference']
cameras=read(S/'records/cameras.json')
registration=np.load(S/'fit/cut.npz',allow_pickle=False)
src=R/'Megumin_3D_Reference/00_live2d_originals/live2d_halfbody_front.png'
half=np.asarray(Image.open(src).convert('RGB'))
assert half.shape==(600,345,3)
for name,f in refs.items():
    x,y,w,h=f['halfbody']['box_xywh']
    q=half[y:y+h,x:x+w]
    assert np.sum(np.all(q==rgb(f['halfbody']['reference']),axis=-1))==f['halfbody']['exact_pixels']
inputs={str(p.relative_to(R)):sha(p) for p in (src,S/'records/cameras.json',S/'fit/cut.npz',D/'metrics.json')}
@lru_cache(maxsize=16)
def view(state,key):
    p=V/state/(key+'.png')
    a=np.asarray(Image.open(p).convert('RGB'))
    assert a.shape[:2][::-1]==tuple(cameras[key]['px']),p
    inputs[str(p.relative_to(R))]=sha(p)
    return a
# Fixed windows chosen on the same material in both front views.
# Separate gold sampling because its position-dependent specular response is intentional.
patches=[
 ('上衣','shirt',454,298,9),('翻领','collar',570,236,9),
 ('领带','tie',660,886,9),('橙斜纹','stripe',650,953,6),
 ('黄披肩','shawl',322,480,9),('编绳','braid',405,592,5),
 ('垂带','ribbon',611,719,9),('外套','coat',456,725,9),
 ('金扣中部','gold',660,506,5),('金扣左上','gold_highlight',642,494,5)]
def sample(name,k,x,y,r):
    ref=refs[k]['halfbody']['reference']
    out=dict(name=name,key=k,reference=ref,view='front',center_xy=[x,y],radius=r)
    for state in STATES:
        v=view(state,'front')[y-r:y+r+1,x-r:x+r+1]
        assert v.shape==(2*r+1,2*r+1,3)
        v=v.reshape(-1,3)
        med=mid(v)
        out[state]=dict(median=hex8(med),median8=med.astype(int).tolist(),
            dE76=rs(de(med,rgb(ref))),p05_p95=[hex8(q) for q in np.percentile(v,[5,95],axis=0)],
            channel_at_255_pct=(100.*(v==255).mean(0)).round(3).tolist())
    return out

# Use only the established interface polylines to project sampling positions.
# Each local column is registered to the nearest camera-side branch.
def seam_row(cam,key,x):
    C=cameras[cam];w,h=C['px'];scale=max(w,h)/C['ortho']
    a,b=C['angles'];assert b==0
    angle=math.radians(a);u=np.array([-math.sin(angle),math.cos(angle),0])
    normal=np.array([math.cos(angle),math.sin(angle),0])
    p=np.asarray(registration[key],float)-np.array(C['target'])
    sx=scale*(p@u)+w/2-.5;sy=-scale*p[:,2]+h/2-.5;d=p@normal
    j=np.roll(np.arange(len(sx)),-1)
    i=np.flatnonzero((sx>x)!=(sx[j]>x))
    assert len(i)>=2,(cam,key,x)
    t=(x-sx[i])/(sx[j[i]]-sx[i]);f=i[np.argmax(d[i]+t*(d[j[i]]-d[i]))]
    return sy[f]+(x-sx[f])*(sy[j[f]]-sy[f])/(sx[j[f]]-sx[f])
# The centre of each strip is the old cut boundary. Each sample covers 9 x 5 px.
# Fields are aligned to each row of the projected edge over columns x-4...x+4.
seam_fields=[
 ('颈前','front','neck',657),('右袖正面','front','R',196),('左袖正面','front','L',1120),
 ('右袖斜侧','m45','R',316),('左袖斜侧','p45','L',1005),('右袖侧面','m90','R',632),('左袖侧面','p90','L',697),
 ('右门襟','front','torso',461),('左门襟','front','torso',856),
 ('腰后中部','back','torso',663)]
def band(name,cam,key,x):
    xx=np.arange(x-4,x+5)
    yy=np.array([seam_row(cam,key,i) for i in xx])
    yi=np.rint(yy).astype(int)
    toward_new=1 if key=='neck' else -1
    samples={}
    for state in STATES:
        im=view(state,cam)
        colors=[]
        for step in range(-16,17):
            points=im[yi+step*toward_new+np.arange(-2,3)[:,None],xx]
            colors.append(mid(points))
        colors=np.array(colors)
        p=lab(colors)
        local_steps=np.linalg.norm(p[4:]-p[:-4],axis=1)
        samples[state]=dict(colors={str(i):hex8(colors[i+16]) for i in (-16,-4,0,4,16)},
            across_8px_dE76=rs(de(colors[12],colors[20])),
            across_32px_dE76=rs(de(colors[0],colors[-1])),
            peak_4px_dE76=rs(local_steps.max()),
            peak_center_offset_px=int(np.argmax(local_steps)-14))
    return dict(name=name,view=cam,tag=key,column=x,projected_y=rs(yy[4]),rows=yi.tolist(),**samples)
def dark(cam,x0,y0,x1,y1):
    out=dict(view=cam,box_xyxy=[x0,y0,x1,y1])
    for state in STATES:
        p=view(state,cam)[y0:y1,x0:x1,:]
        out[state]=dict(pixels=int(p.shape[0]*p.shape[1]),
            all_channels_below_16=int((p.max(axis=2)<16).sum()),all_channels_below_8=int((p.max(axis=2)<8).sum()),
            min_max_channel=int(p.max(axis=2).min()),median=hex8(mid(p)))
    return out
def exposure(cam,x0,y0,x1,y1,label):
    rec=dict(name=label,view=cam,box_xyxy=[x0,y0,x1,y1])
    for state in STATES:
        p=view(state,cam)[y0:y1,x0:x1,:].reshape(-1,3)
        rec[state]=dict(pixels=len(p),median=hex8(mid(p)),
            p05_p95=[hex8(q) for q in np.percentile(p,[5,95],axis=0)],
            at_255_pct=(100.*(p==255).mean(0)).round(3).tolist())
    return rec
def collect():
    table=[sample(*a) for a in patches]
    bands=[band(*a) for a in seam_fields]
    darks=[dark('m45',1029,628,1057,680),dark('p45',268,629,288,671)]
    backs=[exposure('back',526,248,821,366,'背部上衣'),exposure('back',551,430,715,480,'背部披肩')]
    return dict(inputs=inputs,notes='Production PNG samples only. D65 sRGB ΔE76 vs registered half-body colour. No cloth test result substituted. x,y are zero-based from top left. Band offsets are positive towards the new side. Background/occlusion differences may affect oblique samples.',patches=table,seams=bands,binding=darks,exposure=backs)
def show(record):
    for it in record['patches']:
        print(it['name'],it['reference'],*[s for st in STATES for s in (it[st]['median'],it[st]['dE76'])])
    for it in record['seams']:
        print(it['name'],it['column'],it['projected_y'],*[s for st in STATES for s in (it[st]['across_8px_dE76'],it[st]['peak_4px_dE76'])])
    print('binding',record['binding'])
    print('back',record['exposure'])
if __name__=='__main__':
    data=collect()
    show(data)
    contents=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    target=D/'final_samples.json'
    if '--record' in sys.argv:
        if target.exists():assert target.read_text()==contents,'Existing record differs'
        else:target.write_text(contents)
    elif '--verify' in sys.argv:
        assert contents==target.read_text()
        print('All hashes and RGB samples verified')

