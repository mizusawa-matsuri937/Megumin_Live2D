"""Static dimensions and projection readback. No mesh changes."""
from pathlib import Path
from hashlib import sha256
from PIL import Image
import numpy as np,json
d=Path(__file__).resolve().parents[1]
base=d/'work/root'
def load(path):return json.loads((d/path).read_text())
def digest(path):return sha256(path.read_bytes()).hexdigest()
audit=load('review/mesh.json')
scan=load('review/scan.json')
camera=load('review/cameras.json')
targets=load('../stage0/rig/calibration.json')
model=d/audit['source']
assert digest(model)==scan['sha256']==audit['sha256']==camera['sha256']
hashes={}
for ext in ['.json','.tri','_0.png']:
    hashes[ext]=digest(base/('final'+ext))
    assert hashes[ext]==digest(base/('master'+ext))
a=np.fromfile(base/'final.tri',dtype='<f4').reshape(-1,23)
items=load(base/'final.json')
geo={};n=0
for k,item in items.items():
    geo[k]=a[n:n+item['tri']]
    n+=item['tri']
assert len(a)==n==audit['summary']['triangles']
def pts(k):return geo[k][:,:9].reshape(-1,3)
def mid(k,i=2):return (min(pts(k)[:,i])+max(pts(k)[:,i]))/2
def width(k,z):
    q=geo[k][:,:9].reshape(-1,3,3);r=np.roll(q,-1,axis=1)
    hit=(q[:,:,2]<=z)&(r[:,:,2]>z)
    rev=(q[:,:,2]>z)&(r[:,:,2]<=z)
    q,r=q[hit|rev],r[hit|rev]
    x=q[:,0]+(r[:,0]-q[:,0])*(z-q[:,2])/(r[:,2]-q[:,2])
    return np.ptp(x)
def pair(k,x=0):return [float(pts(k)[:,x].min()),float(pts(k)[:,x].max())]
def rgb(k):return tuple(bytes.fromhex(k))
def colors(k,h):
    t=geo[k];return t[np.all(np.round(t[:,18:21])==rgb(h),axis=1),:9].reshape(-1,3)
def eye_pixels():
    a=np.asarray(Image.open(d/'proof/study/rgb_0.png').convert('RGBA'),dtype=np.int16)
    h,w=a.shape[:2]
    y,x=np.ogrid[0:h,0:w]
    x=(x+.5-w/2)*350/h
    z=1358-(y+.5-h/2)*350/h
    r,g,b,alpha=a.transpose(2,0,1)
    ok=(alpha>245)&(r>g+45)&(r>b+30)&(g<125)
    out={}
    for key,lo,hi,bot,top in [('eye',26,63,1310,1348),('inc_lashes',21,68,1308,1349),('below_lashes',23,66,1308,1343)]:
        pos=[]
        for sign in [-1,1]:
            yy,xx=np.nonzero(ok&(sign*x>=lo)&(sign*x<=hi)&(z>bot)&(z<top))
            pos.append([float(x[0,xx].mean()),float(z[yy,0].mean())])
        out[key]={'resolution':[w,h],'roi_abs_x_z':[lo,hi,bot,top],'red_centroids_xz':pos,'ipd_px':(pos[1][0]-pos[0][0])*h/350,'ipd_mm':pos[1][0]-pos[0][0],'z_mm':np.mean([p[1] for p in pos])}
    return out
head='Face.Head'
iris='Face.Iris.'
ipd=mid(iris+'L',0)-mid(iris+'R',0)
eye=mid(iris+'L')
chin=min(pts(head)[:,2])
lip=colors(head,'602A28')
lip=lip[abs(lip[:,0])<.1,2]
zlip=(max(lip)+min(lip))/2
W=width(head,zlip)
H=zlip-chin
hat=pts('Hat • Hollow crown & gold edged brim')
coat=pts('Coat_WoolAndLining')
skirt=pts('Uniform / Pleated skirt')
belt=pts('Uniform / Angled leather belt')
boots=['Boot.Leather.'+i for i in ['L','R']]
socks=[]
for k in ['06_Leg_Wrapped.R','06_Leg_Stocking.L']:
    leg=colors(k,'FCEEE2')
    socks.append(np.median(np.unique(np.round(leg[leg[:,2]<620,2],2))))
vals={'hat_crown_apex':max(hat[:,2]),'bare_head_crown_est':max(pts(k)[:,2].max() for k,v in items.items() if v['part']=='hair'),
      'hat_brim_front_center':hat[np.argmin(hat[:,1]),2],'hat_brim_widest_wing':hat[np.argmax(hat[:,0]),2],
      'eye_line':eye,'lip':zlip,'chin':chin,'gold_chest_clasp':mid('Shawl_Clasp'),'waist_belt_center':mid('Uniform / Silver buckle'),
      'pink_skirt_hem':min(skirt[:,2]),'legwear_top_edge':np.mean(socks),'boot_fold_cuff_top':max(pts(k)[:,2].max() for k in boots),
      'coat_back_lining_hem':min(coat[(abs(coat[:,0])<2)&(coat[:,1]>200),2]),'coat_outer_tail_tips':min(coat[:,2]),
      'boot_sole_ground':min(pts(k)[:,2].min() for k in boots),'brim_width':np.ptp(hat[:,0]),'brim_depth':np.ptp(hat[:,1]),'ipd':ipd}
rows=[]
for row in targets['landmarks']:
    k=row['id'];v=vals.get(k);t=row['candidate_mm']
    if v is None:continue
    rows.append(dict(id=k,label=row['label'],target=t,mm=v,error_mm=v-t))
assert len(rows)==18

active={k for k,v in items.items() if v['part']=='hair'}
core={k for k in active if not k.startswith(('H.Shine.','H.Trace.'))}
pairs=[x['objects'] for x in audit['contacts'] if all(n in active for n in x['objects'])]
chain={next(k for k in core if k.startswith('H.Crown'))}
while True:
    add={k for a,b in pairs if a in core and b in core and (a in chain or b in chain) for k in (a,b)}-chain
    if not add:break
    chain.update(add)
inlaid={n for p in pairs if set(p)&chain for n in p if n not in core}
hairs={'core':len(core),'attached_to_crown_direct_or_indirect':len(chain),'inlaid':len(inlaid),'decorative':len(active-core),
       'x_range':(min(pts(k)[:,0].min() for k in active),max(pts(k)[:,0].max() for k in active)),
       'tip_z':[min(pts('H.Sidelock.'+i)[:,2]) for i in ['R','L']],
       'outside_contacts':[q['objects'] for q in audit['contacts'] if 'hair' in q['parts'] and len(set(q['parts']))>1]}
flat=np.asarray(Image.open(d/'proof/study/palette_0.png').convert('RGBA'))
chips=['FCEEE2','413C45','FDC6CC','F5BE6C','4F494D','983B41','732729','8F3949','FA565E']
counts={h:int(np.all(flat==(*rgb(h),255),axis=2).sum()) for h in chips}
out={'sha256':audit['sha256'],'reopen_identical':hashes,'static_mm':rows,'other_landmarks':'No anatomical claims for neck base, knee or ankle. Sleeve joint targets are projected controls.',
     'face':{'W':W,'H':H,'H_over_W':H/W,'ipd_over_eye_to_chin':ipd/(eye-chin),'mouth_fraction':(eye-zlip)/(eye-chin),
     'neck_width':{z:width('01_Neck',z) for z in [1215,1220,1223,1230,1235,1250]},'neck_over_ipd_at_1230':width('01_Neck',1230)/ipd,'orthographic':eye_pixels()},
     'hair':hairs,'belt_z_at_right_and_left_extremes':[np.mean(belt[belt[:,0]*i>119,2]) for i in [-1,1]],
     'hat_tassel_xy':[pair('Hat • Tassel 1',i) for i in [0,1]],
     'ground':[pts(k)[:,2].min() for k in boots],'legwear_skin_boundary_medians':socks,
     'sRGB_pixels_in_flat_full':counts,'arms_xz_mm':scan['arms_xz_mm']}
def conv(v):
    if isinstance(v,dict):return {k:conv(x) for k,x in v.items()}
    if isinstance(v,(list,tuple)):return [conv(x) for x in v]
    if isinstance(v,(np.floating,float)):return round(float(v),5)
    return v
(d/'review/proportions.json').write_text(json.dumps(conv(out),ensure_ascii=False,indent=2))
print(json.dumps(conv(out),ensure_ascii=False))
for p in (d/'proof').glob('**/*.png'):
    if p.parent.name=='probe_arm':continue # opaque section diagram, separate from model previews
    with Image.open(p) as im:
        assert im.mode=='RGBA' and im.getchannel('A').getbbox(),p
        if p.parent.name=='spin':
            x,y,X,Y=im.getchannel('A').getbbox()
            assert x*y>0 and X<im.width and Y<im.height,p
