"""Read-only sample and RGB checks, except for a new immutable metrics.json."""
from pathlib import Path
from collections import Counter
from PIL import Image
import numpy as np
import json,hashlib,ast
D=Path(__file__).resolve().parent
ROOT=D.parents[4]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(name):return json.loads((D/name).read_text())
def lab(c):
    x=np.array(c,dtype=float)/255
    rgb=np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
    xyz=np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])@rgb/[.95047,1,1.08883]
    q=6/29
    a,b,c=np.where(xyz>q**3,np.cbrt(xyz),xyz/(3*q*q)+4/29)
    return np.array([116*b-16,500*(a-b),200*(b-c)])
def srgb(a):return '#'+''.join('%02X'%int(round(x)) for x in a)
def rgb(s):return tuple(bytes.fromhex(s[1:]))
def img(x):return np.asarray(Image.open(x).convert('RGBA'))
model=ROOT/'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json'
atlas=model.parent/json.loads(model.read_text())['FileReferences']['Textures'][0]
half=ROOT/'Megumin_3D_Reference/00_live2d_originals/live2d_halfbody_front.png'
a,b=img(atlas),img(half)
assert a.shape==(2048,2048,4) and b.shape==(600,345,4)
fields={
 'shirt':[(773,337,84,68),'#FDC6CC',(135,232,30,30),'#F5C8CD'],
 'collar':[(1688,929,132,106),'#FDC6CC',(151,207,19,15),'#F5C8CD'],
 'tie':[(86,1960,405,77),'#BB3133',(172,330,15,22),'#AD3D39'],
 'stripe':[(86,1960,405,77),'#F99770',(172,330,15,22),'#EC9C78'],
 'shawl':[(952,117,268,118),'#F5BE6C',(93,264,29,26),'#EDC079'],
 'braid':[(711,76,242,119),'#CC3261',(88,282,42,12),'#BC4062'],
 'ribbon':[(549,76,137,145),'#CC3261',(160,276,43,43),'#BC4062'],
 'coat':[(1090,235,220,414),'#4F494D',(231,412,34,33),'#4E494D'],
 'gold':[(584,11,66,61),'#F5BE6C',(170,258,19,18),'#EDC079'],
 'gold_highlight':[(584,11,66,61),'#FAF0B1',(170,258,19,18),'#F8F1B7']}
def sample(arr,box,target):
    x,y,w,h=box
    p=arr[y:y+h,x:x+w].reshape(-1,4)
    colors=Counter(map(tuple,p[p[:,3]>239,:3]))
    assert colors[rgb(target)]>0
    return dict(box_xywh=box,reference=target,exact_pixels=colors[rgb(target)],top_five={srgb(k):v for k,v in colors.most_common(5)})
refs={key:dict(atlas=sample(a,box,col),halfbody=sample(b,hr,hrc)) for key,(box,col,hr,hrc) in fields.items()}
def swatches(tag):
    im=img(D/(tag+'.png'))[:,:,:3]
    layout=load(tag+'.json')['order']
    out=[]
    for j,row in enumerate(layout):
        for i,key in enumerate(row):
            y,x=125+250*j,150+300*i
            block=im[y-72:y+72,x-110:x+110]
            if j==3 and i<3:
                dy,dx=np.mgrid[-72:72,-110:110]
                p=block[dx*dx+dy*dy<84**2]
            else:p=block.reshape(-1,3)
            q=np.percentile(p,[5,50,95],axis=0)
            record=dict(row=j+1,column=i+1,kind=key,p05_p50_p95=[srgb(c) for c in q],
                channels_at_255_pct=(100.*np.mean(p==255,axis=0)).round(4).tolist(),
                all_three_at_255_pct=round(100.*np.mean((p==255).all(axis=1)),4))
            if key in fields and key!='gold':
                sr=fields[key][-1]
                record['dE76_vs_half_principal']=round(float(np.linalg.norm(lab(q[1])-lab(rgb(sr)))),2)
            out.append(record)
    return out
record=dict(sources={str(p.relative_to(ROOT)):sha(p) for p in [model,atlas,half,D.parents[1]/'stageC2-4/src/cameras.py']},reference=refs,tests={n:swatches(n) for n in ['trial01','trial02','swatches']})
inventory=ast.parse((D/'fabric.py').read_text())
palette=next(ast.literal_eval(n.value) for n in inventory.body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='PALETTE')
saved=load('swatches.json')['settings']
assert json.loads(json.dumps(palette))==saved
realtime=load('realtime.json')
assert len(saved)==13 and realtime.keys()==saved.keys()
for k,v in realtime.items():
    for value in ('color','emissive'):
        assert len(rgb(v[value]))==3
    assert all(0<=v[t]<=1 for t in ('roughness','metalness','specularIntensity','emissiveIntensity'))
m=D/'metrics.json';s=json.dumps(record,indent=2,ensure_ascii=False)+'\n'
if m.exists():assert m.read_text()==s
else:m.write_text(s)
for item in record['tests']['swatches']:
    print(item['kind'],item['p05_p50_p95'][1],item.get('dE76_vs_half_principal','-'),item['channels_at_255_pct'])
print('13 materials and 4 source hashes checked')

