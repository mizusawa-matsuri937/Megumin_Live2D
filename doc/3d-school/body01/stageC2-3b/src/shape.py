"""C2-3b. Apply the calibrated, stationary cross-section field to a copy of H02.
No resampling of UVs, no change to height, topology, joints, original files or materials."""
from pathlib import Path
import numpy as np
import hashlib,struct,json,sys
D=Path(__file__).resolve().parents[1]
P=D.parent/'stageC2-3'
SRC=P/'compatible/H02_blender.glb'
DST=D/'model/H02-S.glb'
N=2048
CUT=.558
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def gl(p):
 with p.open('rb') as f:
  sig,v,total,size,typ=struct.unpack('<4sIII4s',f.read(20))
  assert sig==b'glTF' and v==2 and total==p.stat().st_size
  j=json.loads(f.read(size))
  size,typ=struct.unpack('<I4s',f.read(8))
  assert typ==b'BIN\0'
  b=bytearray(f.read(size))
 def attr(k):
  a=j['accessors'][k];t=j['bufferViews'][a['bufferView']]
  c={'VEC3':3,'VEC2':2,'SCALAR':1}[a['type']]
  return np.ndarray((a['count'],c),buffer=b,dtype='<f4' if k<3 else '<u4',offset=t['byteOffset']+a.get('byteOffset',0))
 return j,b,attr
def ease(x,a,b):
 t=np.clip((x-a)/(b-a),0,1)
 return t*t*t*(10+t*(-15+6*t))
# z towards wrist, u across fingertips (pinky to thumb), d towards back.
# Centre samples measured in thousandths of H02 units. Cubic C1 interpolation.
axes=[
 [[135,-152,15],[153,-152,12],[178,-151,12],[200,-152,16],[223,-150,18],[241,-148,19],[263,-144,19],[290,-138,16]],
 [[40,-85,14],[70,-85,12],[96,-86,15],[131,-88,20],[162,-88,27],[190,-87,32],[221,-84,36],[247,-81,39],[268,-79,40]],
 [[-5,-15,8],[18,-15,5],[36,-15,4],[70,-15,9],[115,-15,18],[150,-15,22],[188,-15,29],[221,-14,31],[260,-14,35],[276,-14,36]],
 [[50,54,-3],[75,55,-4],[93,55,-7],[119,57,-5],[151,59,1],[176,60,7],[200,61,15],[227,59,20],[249,57,22],[270,55,22]],
 [[257,159,-39],[272,157,-39],[285,153,-39],[305,144,-39],[340,137,-37],[362,132,-34],[384,124,-31]]
]
def cubic(t,d):
 x,y=np.array(d,dtype=float).T/1000
 m=np.gradient(y,x)
 k=np.clip(np.searchsorted(x,t,side='right')-1,0,len(x)-2)
 h=x[k+1]-x[k];u=np.clip((t-x[k])/h,0,1)
 return (1-u)**2*((1+2*u)*y[k]+u*h*m[k])+u**2*((3-2*u)*y[k+1]+(u-1)*h*m[k+1])
def field():
 z=np.arange(N+1)/N
 # Gentle contraction of finger spacing. Palm fans into a stationary proximal band.
 wy=.080-.026*ease(z,.187,.332)-.020*ease(z,.285,.465)-.034*ease(z,.397,CUT)
 wd=.053-.017*ease(z,.188,.344)-.036*ease(z,.335,CUT)
 wy[z>=CUT]=wd[z>=CUT]=0
 u0=-.020+.010*ease(z,.27,.55)
 d0=.019-.014*ease(z,.28,.55)
 # Far-tip, mid, depth-tip and depth-mid fractional reductions by anatomical digit.
 # The long fingers taper most. Taper returns to the common field before each web.
 specs=[(.143127,.080,.038,.058,.036,.072,.213,.261),
        (.047180,.165,.094,.105,.069,.108,.172,.261),
        (0,      .190,.138,.118,.088,.114,.160,.261),
        (.057892,.185,.123,.107,.079,.096,.167,.261),
        (.268036,.110,.075,.076,.054,.069,.321,.369)]
 out=[]
 for i,(tip,w1,w2,h1,h2,reach,fade,end) in enumerate(specs):
  t=ease(z,tip+.020,tip+reach)
  strength=1-ease(z,fade,end)
  if i==4:strength*=ease(z,.251,.266)
  u1=cubic(z,[(m,u) for m,u,d in axes[i]])
  d1=cubic(z,[(m,d) for m,u,d in axes[i]])
  du=((1-t)*w1+t*w2-wy)*strength
  dd=((1-t)*h1+t*h2-wd)*strength
  terms=np.stack([1-wd-dd,wd*d0+dd*d1,1-wy-du,wy*u0+du*u1],axis=1)
  # Use finite differences of the spatial field for inverse-transpose normal transport.
  out.append(np.c_[terms,np.gradient(terms,1/N,axis=0)])
 out=np.stack(out)
 out[:,z>=CUT,:]=[1,0,1,0,0,0,0,0]
 return out
def apply(p,n,tab):
 # Original mesh units. The web region uses one shared transform per section.
 s=np.flatnonzero(p[:,1]<CUT)
 for i in range(0,len(s),140000):
  ix=s[i:i+140000]
  d,z,m=p[ix].astype(np.float64).T;u=-m
  br=np.searchsorted([-.118,-.048,.020,.094],u,side='right')
  h=z*N;lo=h.astype(int);r=(h-lo)[:,None]
  a,b,c,e,az,bz,cz,ez=((1-r)*tab[br,lo]+r*tab[br,lo+1]).T
  p[ix,0]=a*d+b;p[ix,2]=-(c*u+e)
  nd,nz,nm=n[ix].astype(np.float64).T
  nd/=a;nm/=c;nz+=nm*(cz*u+ez)-nd*(az*d+bz)
  nn=np.stack([nd,nz,nm],axis=1)
  n[ix]=nn/np.linalg.norm(nn,axis=1,keepdims=True)
def run():
 assert sha(SRC)==json.loads((P/'analysis/decoded.json').read_text())['sha256']
 j,b,at=gl(SRC);p,n=at(0),at(1)
 tab=field()
 (D/'records/field.f64').write_bytes(tab.astype('<f8').tobytes())
 orig=p.copy();oldnorm=n.copy()
 apply(p,n,tab)
 assert np.array_equal(orig[:,1],p[:,1])
 stable=orig[:,1]>=CUT
 assert np.array_equal(p[stable],orig[stable]) and np.array_equal(n[stable],oldnorm[stable])
 j['accessors'][0].update(min=p.min(0).tolist(),max=p.max(0).tolist())
 j['nodes'][0]['name']='H02-S | Right hand'
 j['asset']['generator']='C2-3b - H02 measured right hand refinement'
 meta=json.dumps(j,separators=(',',':')).encode();meta+=b' '*(-len(meta)%4)
 assert not len(b)%4
 buf=struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+len(b),len(meta),b'JSON')+meta+struct.pack('<I4s',len(b),b'BIN\0')
 if DST.exists() and '--replace-test' not in sys.argv:raise FileExistsError(DST)
 with DST.open('wb') as f:f.write(buf);f.write(b)
 rec=dict(input_sha256=sha(SRC),output_sha256=sha(DST),field_sha256=sha(D/'records/field.f64'),field_rows=N+1,
  stable_from_y=CUT,stable_vertex_records=int(stable.sum()),longitudinal_max_change=float(np.abs(orig[:,1]-p[:,1]).max()),
  vertices=len(p),triangles=at(3).size//3,position_sha256=hashlib.sha256(p).hexdigest(),normal_sha256=hashlib.sha256(n).hexdigest(),
  ranges_before=np.ptp(orig,axis=0).tolist(),ranges_after=np.ptp(p,axis=0).tolist())
 (D/'records/shape.json').write_text(json.dumps(rec,indent=2)+'\n')
 print(rec)
if __name__=='__main__':run()
