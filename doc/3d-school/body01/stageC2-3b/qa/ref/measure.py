"""Station-wise C2-3b comparison. Input fills read only. Internal 2D units are halfbody pixels."""
from pathlib import Path
import numpy as np,json,struct,sys
from PIL import Image
here=Path(__file__).resolve().parent
ref=here.parents[5]/'Megumin_3D_Reference'/'00_live2d_originals'
imgs={name: np.array(Image.open(ref/f'live2d_{name}_front.png').convert('RGB'),dtype=float) for name in ['halfbody','fullbody']}
reg=1.56369
dst=np.array([-19.45505,-14.16201])
axes={
'R1':((109.25,427.0),(111.7,444.7)),
'R2':((118.0,423.6),(126.8,444.35)),
'R3':((126.1,418.7),(134.6,439.6)),
'R4':((132.5,411.3),(139.8,427.5)),
'L1':((237.0,483.0),(241.1,495.7)),
'L2':((254.3,490.5),(264.1,506.7)),
'L3':((259.9,487.0),(272.6,503.1))}
def at(img,pts):
 i=np.floor(pts).astype(int)
 d=pts-i
 u=i[:,0]
 v=i[:,1]
 return sum(img[v+b,u+a]*np.prod(abs(1.-d-[a,b]),1)[:,None] for a in (0,1) for b in (0,1))
def profile(img,seg,t,half=True,r=5,step=.1):
 x,y=axes[seg]
 d=np.subtract(y,x)
 tloc=x+d*t
 perp=np.array([d[1],-d[0]])/np.linalg.norm(d)
 a=np.arange(-r,r+step*.1,step)
 pts=tloc+perp*a[:,None]
 if not half:pts=(pts-dst)/reg
 return a,at(img,pts)

def width(name,seg,t,f=.5,offset=0.):
 x,pix=profile(imgs[name],seg,t,half=name=='halfbody',r=5,step=.025)
 g=pix[:,1]
 tone=178. if seg=='L2' else 239.
 bounds=[]
 for side in (-1,1):
  subset=np.where((x-offset)*side>=-.001)[0]
  if side==-1: subset=subset[::-1]
  z=g[subset]
  bg=float(z.min())
  if bg>tone-13:return None
  q=bg+(tone-bg)*f
  ids=np.flatnonzero(z<=q)
  if not len(ids) or ids[0]==0: return None
  i=ids[0]
  a,b=subset[i-1:i+1]
  b0=float(x[a]+(x[b]-x[a])*(q-z[i-1])/(z[i]-z[i-1]))
  bounds.append(b0)
 return round(bounds[1]-bounds[0],4)
body=here.parents[2]
sys.path.insert(0,str(body/'stageC2-3'/'qa'))
import check_hand as ch
hgeom=json.loads((body/'stageC2-3'/'qa'/'hand_geometry.json').read_text())
path=body/'stageC2-3'/hgeom['file']
assert ch.sha(path)==hgeom['sha256']
candidate='--slim' in sys.argv
if candidate:
 revised=here.parents[1]/'model'/'H02-S.glb'
 report=json.loads((here.parents[1]/'records'/'shape.json').read_text())
 assert report['input_sha256']==hgeom['sha256'] and report['output_sha256']==ch.sha(revised)
 with revised.open('rb') as fp:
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
    return np.memmap(revised,dtype=typ,mode='r',offset=start,shape=(a['count'],cols))
 node,=doc['nodes']
 assert not {'matrix','rotation','scale'}.intersection(node)
 prim,=doc['meshes'][node['mesh']]['primitives']
 world=mapped(prim['attributes']['POSITION'],'<f4',3)+np.asarray(node['translation'])
 raw=mapped(prim['indices'],'<u4',1).reshape(-1,3)
else:
 world,raw,_=ch.load_input(path)
q,_,_=ch.frame(world,'+X','+Y')
del world
p,f,_=ch.weld(q,raw)
del q,raw
tips={k:v['local'] for k,v in hgeom['branches']['tips'].items()}
wrist=hgeom['arm']['wrist']['s']
if candidate:
 # Finger Y values must remain unchanged to reuse identical axial stations.
 for label,tip in tips.items():
    region=(np.abs(p[:,0]-tip[0])<.031)&(p[:,2]<tip[2]+.012)
    assert region.any() and abs(p[region,2].min()-tip[2])<1e-6,label
    tip[0]=float(p[np.argmin(np.where(region,p[:,2],np.inf)),0])
scale=88*reg/.20493*.0925/wrist
def ring_method(p,f):
 views={}
 for finger,pt in tips.items():
  # select triangles in a 3D neighborhood without running all ~5 M faces per cut.
  lo=max(0.,pt[2]-.005)
  hi=min(.40,pt[2]+.260)
  mask=(abs(p[:,0]-pt[0])<.10)&(p[:,2]<hi)&(p[:,2]>lo-.005)
  batches=[]
  for j in range(0,len(f),160000):
   rows=f[j:j+160000]
   batches.append(rows[mask[rows].any(1)])
  near=np.concatenate(batches)
  views[finger]=ch.make_sectioner(p,near)
 return views
cut=ring_method(p,f)
def span(finger,px):
 pt=tips[finger]
 q,_=cut[finger](pt[2]+px/scale)
 if not q:return None
 h=min(q,key=lambda k:abs(ch.outline(k)[0][0]-pt[0]))
 return np.array([*ch.outline(h)[0],*ch.outline(h)[1]])*scale
def corrected(finger,px):
 d=span(finger,px)
 before=span(finger,px-.25)[0]
 after=span(finger,px+.25)[0]
 slope=(after-before)/.5
 return np.r_[d,d[2]/np.sqrt(1+slope*slope),slope]

def length_estimate(img,seg,is_half=True,f=.5):
 p,q=np.asarray(axes[seg])
 d=q-p
 n=np.linalg.norm(d)
 l=np.arange(-3.0,n+3.0,.05)
 pts=p+l[:,None]*d/n
 if not is_half:pts=(pts-dst)/reg
 g=at(img,pts)[:,1]
 val=178 if seg=='L2' else 239
 bg1=g[l<0].min()
 bg2=g[l>n].min()
 m1=g<bg1+f*(val-bg1)
 m2=g<bg2+f*(val-bg2)
 y1=l[m1 & (l<.30*n)]
 y2=l[m2 & (l>.70*n)]
 if not len(y1) or not len(y2):return None
 return float(y2.min()-y1.max()-.05)

def med(values):
 x=[v for v in values if v is not None]
 return np.median(x) if x else None

def group_width(nm,key,ts,f=.5,off=0.):
 return med([width(nm,key,t,f,off) for t in ts])

def measure(nm,key):
 is_half=nm=='halfbody'
 k=1. if is_half else reg
 axis=np.asarray(axes[key]) if is_half else (np.asarray(axes[key])-dst)/reg
 out={'axis_px':axis,'axis_length_px':np.linalg.norm(axis[0]-axis[1]),'auto_chord_px':None}
 if not (not is_half and key=='L3'):
    observed=length_estimate(imgs[nm],key,is_half)
    out['auto_chord_px']=None if observed is None else observed/k
 for station,ts in bands.items():
    nominal=group_width(nm,key,ts)
    samples=[group_width(nm,key,ts,f,off) for f in [.35,.50,.65] for off in [-.35,0.,.35]]
    samples=[v for v in samples if v is not None]
    if not samples or nominal is None or (key=='L3' and not is_half and station=='tip'):
        out[station]=None
        continue
    out[station]=dict(nominal_px=nominal/k,nominal_head=nominal/(88*reg),nominal_BU=nominal/(88*reg)*.20493,
        edge_sensitivity_px=[min(samples)/k,max(samples)/k],
        edge_and_scale_sensitivity_BU=[min(samples)/(90*reg)*.20416,max(samples)/(85*reg)*.20681])
 if out['tip'] and out['mid']:out['distal_to_mid']=out['tip']['nominal_px']/out['mid']['nominal_px']
 return out

if __name__=='__main__':
 bands={'prox':(.22,.25,.28),'mid':(.4,.5,.6),'tip':(.82,.85,.88)}
 data={'source':'Official visible skin only. R1..4 and L1..3 in screen order within each hand. Pixel origin at top-left. Right-hand R1..4 correspondence assumed little, ring, middle, index. Left digits not assigned.',
       'head_px':{'halfbody':88*reg,'fullbody':88},
       'head_BU':.20493,'H02_hand_BU':.0925,
       'model_sha':hgeom['sha256'],'station_fractions':bands}
 for nm in imgs:
    data[nm]={key:measure(nm,key) for key in axes}
 data['H02']={}
 for key,name in zip(('R1','R2','R3','R4'),('little','ring','middle','index')):
    L=data['halfbody'][key]['axis_length_px']
    block={'finger':name}
    for station,ts in bands.items():
        vals=np.stack([corrected(name,(1.-t)*L) for t in ts])
        w=float(np.median(vals[:,4]))
        fg=data['halfbody'][key][station]
        block[station]=dict(equivalent_px=w,projected_BU=w*.20493/(88*reg),
           original_unadjusted_px=np.median(vals[:,2]),sample_offsets_from_tip_BU=[(1.-t)*L*.20493/(88*reg) for t in ts],
           official_vs_H02=fg['nominal_px']/w)
    block['distal_to_mid']=block['tip']['equivalent_px']/block['mid']['equivalent_px']
    data['H02'][key]=block
 if candidate:
    data['model_sha']=report['output_sha256']
    data['H02-S']=data.pop('H02')
    for label,info in data['H02-S'].items():
        for station in bands:
            info[station]['official_vs_H02-S']=info[station].pop('official_vs_H02')
 result=here/('measurements_s.json' if candidate else 'measurements.json')
 payload=json.dumps(ch.compact(data),ensure_ascii=False,indent=2)+'\n'
 if result.exists(): assert result.read_text()==payload
 else:result.write_text(payload)
 for key in axes:
    print(key,end=' ')
    for nm in ('halfbody','fullbody','H02-S' if candidate else 'H02'):
        if key not in data[nm]:continue
        x=data[nm][key]
        print(nm, [round(v,2) if v is not None else None for v in [x.get('axis_length_px'),x.get('auto_chord_px'),*[x[z].get('nominal_px',x[z].get('equivalent_px')) if x[z] else None for z in bands],x.get('distal_to_mid')]],end=' ')
    print()
