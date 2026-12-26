"""Read-only C2-6 studio comparison. All points use upper-left pixel coordinates."""
from pathlib import Path
import hashlib,json
import numpy as np
from PIL import Image

D=Path(__file__).resolve().parent.parent
REC=D/'records'
OLD=D.parent/'stageC2-5c/review'
ART=D.parents[3]/'Megumin_3D_Reference/00_live2d_originals'
def read(path):
    return json.loads(path.read_text())
def rgb(path):
    with Image.open(path) as image:return np.asarray(image.convert('RGB'))
def path(model,shot):
    return D/'review'/model/'color'/(shot+'.png')
def sample(im,xy,r=2):
    x,y=xy
    q=im[y-r:y+r+1,x-r:x+r+1]
    assert q.shape==(2*r+1,2*r+1,3)
    return '#%02X%02X%02X'%tuple(np.median(q,axis=(0,1)).astype(int))

models=('C01','C25C')
meta=[read(REC/(m+'_1.json'))for m in models]
shots=read(REC/'shots.json')
cam=read(REC/'cameras.json')
total=np.zeros((2,3),dtype=int)
for name,title in shots[:10]:
    older,newer=[x['color/'+name]for x in meta]
    rig=newer['rig']
    assert older['rig']==rig and older['frame']==newer['frame']==cam[name]['frame']
    assert rig['management']==['sRGB','Standard','None',1.,0.]
    assert len(rig['lights'])==4 and rig['render'][:3]==['CYCLES','CPU',16]
    assert rig['override'] is None
    row=[]
    for i,(model,rec)in enumerate(zip(models,(older,newer))):
        f=path(model,name)
        assert hashlib.sha256(f.read_bytes()).hexdigest()==rec['sha256']
        a=rgb(f)
        assert a.shape==(2000,1120,3)
        n=np.array([np.sum(a[:,:,0]==255),np.sum(np.all(a>=250,axis=2)),np.sum(np.all(a==255,axis=2))])
        total[i]+=n
        row.append(n.tolist())
        if name=='front' and i==0:
            y,x=np.where(np.all(a==255,axis=2))
            print('原正面纯白范围',int(x.min()),int(y.min()),int(x.max()),int(y.max()))
        if i==1 and n[2]:
            y,x=np.where(np.all(a==255,axis=2))
            print(name,'纯白点',np.c_[x,y].tolist()[:5])
        if name=='l90' and i==1:
            y,x=np.where(np.all(a[:,:,:2]==255,axis=2))
            print('左侧红绿均为 255',len(x),'范围',x.min(),y.min(),x.max(),y.max(),'蓝通道',a[y,x,2].min(),a[y,x,2].max())
    print(title,'R=255 / 三色均≥250 / 纯白',row)
print('共 10 对 C01 与 C25C',total.tolist())
print('灯光名称、功率、尺寸',[(k,v[1],round(v[3],2))for k,v in rig['lights'].items()])

for model in models:
    a=rgb(path(model,'back'))
    for xy in [(410,220,710,285),(416,769,707,1380)]:
        x,y,w,h=xy
        q=a[y:h,x:w]
        print(model,'背面',xy,'R=255',int(np.sum(q[:,:,0]==255)),round(100*np.mean(q[:,:,0]==255),2),
              'P05/50/95',np.percentile(q,[5,50,95],axis=(0,1)).tolist())

a,b=[rgb(path(m,'front'))for m in models]
old=rgb(OLD/'overall.png')
def previous_xy(x,y):
    # The approved orthographic crop is closer. Use centres and the two camera scales.
    ratio=(1660/1.065)/(2000/cam['front']['ortho'])
    return round((x+.5-560)*ratio+445-.5),round((y+.5-1000)*ratio+830-.5)
for xy in [(556,149),(465,259),(518,715),(561,715),(604,715),(453,976),(653,976),(457,1040),(457,1160),(653,1160)]:
    prev=previous_xy(*xy)
    print('正面',xy,'C01',sample(a,xy),'C25C',sample(b,xy),'定稿',prev,sample(old,prev))
def bright_count(pic,y,x0,x1,mid):
    g=pic[y,x0:x1,1].astype(float)
    l=np.argmin(g[:mid])
    r=np.argmin(g[mid:])+mid
    return int(np.count_nonzero(g[l:r+1]>=(g[0]+g[-1])/2-20))
def full_width(y):return bright_count(b,y,518,605,43)
tip=max(y for y in range(715,820) if full_width(y))
print('中央亮褶宽',[(y,full_width(y))for y in [715,741,759,tip,tip+1]],'沿褶长比例',round((tip+1-680)/168,3))
old_waist=rgb(OLD/'waist.png')
waist=rgb(path('C25C','waist'))
for old_y,new_y in [(615,570),(830,790)]:
    print('腰部同一位置',
          [sample(old_waist,(x,old_y),3)for x in (539,642,748)],
          [sample(waist,(x,new_y),3)for x in (521,626,734)])
def close_width(y):return bright_count(waist,y,522,734,104)
end=max(y for y in range(633,791) if close_width(y))
print('腰部特写收尖',[(y,close_width(y))for y in (end-1,end,end+1)],round((end+1-483)/411,3))

for name,locations in [('halfbody_front',[(160,397),(180,397),(179,430)]),
                       ('legs_boots_highres',[(125,65),(125,224),(135,282),(496,340)])]:
    ref=rgb(ART/('live2d_'+name+'.png'))
    print('官方',name,[(p,sample(ref,p,1))for p in locations])
details=read(REC/'C25C_2.json')
for name,pts in [('handR',[(521,846),(496,979)]),('handL',[(728,846),(773,979)]),
                 ('palmR',[]),('palmL',[]),('upper',[]),('waist',[]),('belt',[]),('cuffL',[])]:
    f=path('C25C',name)
    detail=details['color/'+name]
    assert hashlib.sha256(f.read_bytes()).hexdigest()==detail['sha256']
    assert all(detail['rig'][k]==rig[k] for k in ('lights','management','world','render','override'))
    img=rgb(f)
    print(name,'三色均≥250',int(np.sum(np.all(img>=250,axis=2))),[(p,sample(img,p,3))for p in pts])

