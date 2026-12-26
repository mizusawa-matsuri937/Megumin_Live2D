"""Connected quad cage. Private construction dimensions are 10^-3 BU. World space on output."""
import numpy as np, math
from math import cos,sin,pi,exp
from pathlib import Path
from measure import sec
from feet import foot
E=Path(__file__).resolve().parents[1]
A=E.parents[1]/'assembly03'
def ease(x):
 x=max(0,min(1,x));return x*x*(3-2*x)
def polar(n):
 return [(cos(2*pi*i/n),sin(2*pi*i/n)) for i in range(n)]
def close_cap(add,face,ring,C,zone):
 # A supported flat fan with paired quads. All poles reside inside sockets.
 c=add([C])[0];n=len(ring)
 for j in range(0,n,2):face([ring[j-1],ring[j],ring[(j+1)%n],c],zone,'cap')
def wrist_loops():
 tmp=E/'work/wrist_loops2.npy'
 if tmp.exists():return np.load(tmp)
 h=np.load(E/'work/hand.npz')
 V=h['H'].astype(float);F=h['HF'];F=F[V[F[:,0],2]>.6]
 k=np.linalg.norm(h['L'][:3,2]);rings=[]
 for d in [3,9,15,21,26,30,32,34,35,36,37,39,41,43,45]:
  z=V[:,2].max()-d*.001/k; p=sec(V,F,z);c=(p.min(0)+p.max(0))/2
  q=p-c;angles=np.arctan2(q[:,1],q[:,0]);rs=np.linalg.norm(q,axis=1)
  target=.555-np.arange(24)*pi/12
  r=np.interp(target,angles,rs,period=2*pi)*k*1000
  delta=np.interp(d,[3,9,15,21,26,30,32,34,35,36,37,39,41,43,45],[1.25,.80,.39,.21,.13,.12,.11,.082,.025,-.035,-.100,-.28,-.8,-2.2,-6])
  flat=np.c_[np.cos(target),np.sin(target)]*(r+delta)[:,None]
  # inverse convolution of a smooth closed cubic B-spline
  corr=(2*flat-np.roll(flat,1,0)-np.roll(flat,-1,0))*.162
  rings.append(np.c_[c+(flat+corr)/(k*1000),np.full(24,z)])
 np.save(tmp,rings);return np.asarray(rings)
def make(mode='K'):
 # K = measured, S = alternate lighter shoulder and upper limb.
 slim=mode=='S'
 V=[];F=[];R=[];tags=[];seams={};H=np.load(E/'work/hand.npz')
 def add(p):
  i=len(V);V.extend(np.array(p,dtype=float));return list(range(i,len(V)))
 def face(f,r,tag):F.append(f);R.append(r);tags.append(tag)
 def span(a,b,r,tag='',holes=()):
  assert len(a)==len(b)
  for j in range(len(a)):
   if j in holes:continue
   k=(j+1)%len(a);face([a[j],a[k],b[k],b[j]],r,tag)
 def row(z,x,rx,ry,dz=0):
  res=[]
  for c,u in polar(32):
   y=ry*u
   xx=x+rx*c
   zz=z+dz*(abs(u)**2) - (1.7 if not slim else .4)*ease((z-876)/28)*ease((926-z)/10)*abs(u)**2
   if 807<=z<=921:
    xx+=.90*math.exp(-((abs(y)-31)/20)**2 - ((z-866)/31)**2)*min(c,0)
    xx+=.62*math.exp(-((abs(y)-33)/24)**2-((z-900)/11)**2)*max(0,c)
   if z<675:xx-=2.5*min(1,abs(u)*3)*exp(-((z-621)/30)**2)*max(0,-c)
   res.append([xx,y,zz])
  return add(res)
 sock=E/'research/neck/socket.npz'
 if sock.exists():top=np.load(sock)['rings']*1000
 else:top=np.asarray([[[x+rx*c,ry*u,z] for c,u in polar(32)] for z,x,rx,ry in [(938,42,23.1,20.6),(936,41.6,23.5,21.8),(934,41,24,22.7),(932,40.4,24.3,23.4)]])
 c=(top[0].min(0)+top[0].max(0))/2;j=(top[0]-c)
 prev=None
 for z,k in [(941,.38),(940.5,.88),(939.5,.96)]:
  pts=add(j*k+[c[0],c[1],z])
  if prev is None:close_cap(add,face,pts,[c[0],c[1],941],1)
  else:span(prev,pts,1)
  prev=pts
 for t in top:
  pts=add(t);span(prev,pts,1);prev=pts
 rows={}
 stations=[
 (930,39.8,24.55,24.40,0),(927,38.4,25.0,26.8,0),(924,36.5,26.2,32.5,0),
 (921,34.8,27.6,44,-1),(917,33.0,29.7,61.5,-1.5),
 (912,32.2,32,76,-1.3),(895,31.5,35,78,-2),(872,31.6,42,76,-1),(851,31.4,47.1,74,0),(830,31.4,50.6,73.2,-5),
 (817,31.9,50.7,72.8,-1),(804,32.5,49.2,71,0),(784,33.0,45.9,66.3,0),
 (762,34.2,42.3,63,0),(743,34.9,40.9,62.4,0),(735,35.1,41.1,63,0),
 (727,35.3,42.0,64.7,0),(720,35.3,43.5,66.5,0),(710,35.3,45.7,69.0,0),(703,35.1,47.2,71.3,0),
 (696,34.7,48.7,73.5,0),(690,34.3,50.1,75.5,0),(680,33.6,51.7,79.5,0),(660,32.0,54.3,87.3,0),
 (640,30.8,56.7,93.0,0),(622,30.2,57.2,96.4,0),(607,30.5,55.1,97.5,0),(596,30.5,51.2,98,1)]
 cut=list(range(4,12))+list(range(20,28))
 for z,x,a,b,dz in stations:
  d=(1-0.055*float(slim)*min(ease((z-615)/80),ease((930-z)/30)))
  cur=row(z,x,a*d,b*d,dz-3*slim*ease((z-850)/55))
  rows[z]=cur
  region=1 if z>=921 else 2 if z>=784 else 3 if z>=696 else 4
  span(prev,cur,region,'T'+str(z),cut if z in [895,872,851,830] else [])
  prev=cur
 # Shared pelvic saddle from posterior to anterior, before thighs divide.
 saddle=add([[30.5+50.9*cos(pi-i*pi/8),0,596-21.8*sin(pi*i/8)**1.6] for i in range(1,8)])
 for side in (1,-1):
  off=10 if side>0 else 20
  def idx(z,j):return rows[z][j*side%32]
  ring=[idx(596,i) for i in range(17)]+saddle
  last=ring[2:]+ring[:2]
  limb=[
   (582,34.0,50.6,49.5,46.9),(570,35.6,51.4,48.3,48.4),(560,37.3,52.0,47.0,47.5),
   (550,38.5,52.45,46.0,46.7),(543,39.0,52.45,45.3,46.25),(537,39.4,52.44,44.75,45.8),
   (530,39.83,52.55,44.1,45.3),(520,39.92,52.79,43.3,43.96),(510,39.91,53.11,42.37,42.64),
   (500,39.89,53.35,41.44,41.37),(490,39.77,53.57,40.5,40.03),(470,39.84,53.91,38.13,37.4),
   (450,39.78,53.72,35.6,34.6),(425,39.9,53.50,31.3,31.0),(406,40.3,52.9,28.65,28.24),
   (392,40.15,52.54,27.55,26.81),(381,39.2,52.45,27.4,26.16),(373,38.0,52.9,27.55,25.72),
   (366,36.98,53.65,27.3,25.38),(359,35.8,54.68,26.76,25.11),(349,32.55,56.64,25.26,25.04),
   (338,29.45,58.75,25.44,25.83),(323,26.55,60.67,26.96,27.52),(304,24.55,62.3,28.99,29.66),
   (286,23.80,63.8,30.05,30.2),(267,23.96,64.18,30.50,30.42),(244,24.1,64.70,29.5,29.4),
   (220,24.07,65.22,28.11,26.22),(200,23.2,65.7,26.43,23.95),(175,22.0,66.23,24.4,21.1),
   (155,21.5,66.45,22.8,18.6),(140,21.0,66.5,21.8,17.1)]
  for z,x,y,rx,ry in limb:
   p=[]
   for c,u in polar(24):
    t=ease((z-559)/23);sl=1-float(slim)*.047*ease((493-z)/89)*ease((z-134)/53)
    xx=x+rx*sl*c+.81*max(c,0)**6*exp(-((z-372)/16)**2)
    xx-=1.6*max(-c,0)**5*exp(-((z-268)/48)**2)
    yy=y+ry*sl*u+(0 if side>0 else (.6+.10*ease((400-z)/140)))
    zz=z-12.65*t*max(-u,0)**3
    p.append([xx,side*yy,zz])
   cur=add(p)
   span(last,cur,off+(5 if z>392 else 6 if z>=349 else 7),'L'+str(z));last=cur
  fv,ff=foot(side);inds=add(np.array(fv)*1000)
  span(last,inds[:24],off+7,'L120')
  for f in ff:face([inds[i] for i in f],off+8,'foot')
  # Shoulder socket replaces a rectangular 8 x 4 patch, loop zero anterior.
  ring=[idx(872,4),idx(895,4)]+[idx(912,i) for i in range(4,13)]+[idx(z,12) for z in (895,872,851)]+[idx(830,i) for i in range(12,3,-1)]+[idx(851,4)]
  assert len(ring)==24
  last=ring
  for n,(x,y,z,rx,ry,dy,dz) in enumerate([
   (31.4,79,868,30.0,17.9,17.8,39.8),(31.2,88,862,27.4,21.8,21.3,36.1),
   (31.5,95.8,851,24.86,22.0,21.4,26.0),(31.2,103,836,23.1,21.3,20.71,15.4),
   (30.1,110.7,819,22.15,20.3,19.44,10.75),(29.5,116.5,805,21.48,19.45,18.2,8.79),
   (29.1,120,797,21.0,19.03,18.02,8.34),(28.5,123.55,789,20.65,18.9,17.94,8.08),
   (27.7,129.3,776,20.1,18.65,17.52,7.72),(26.5,135.91,759,19.65,18.31,17.32,7.34),
   (25.92,140.52,747,19.0,17.72,16.54,6.96),(25.67,144.02,738,18.65,17.19,16.12,6.52),
   (25.71,146.36,731,18.4,16.99,15.89,6.11),(26.34,148.86,724,18.42,17.10,15.89,6.05),
   (28.12,152.04,715,18.5,17.54,16.36,6.23),(30.24,156.77,703,18.93,18.23,17.33,6.41),
   (33.8,164.65,686,18.95,18.1,17.83,6.25),(37.65,172.75,669,18.38,18.21,17.99,6.01),
   (40.23,178.75,655,17.29,18.12,17.87,5.89),(41.45,181.59,648,16.68,17.8,17.63,5.72)]):
   p=[]
   for c,u in polar(24):
    sl=1-.068*slim*ease((z-650)/60)
    xx=x+rx*c*sl-.85*exp(-((z-730)/8)**2)*max(0,-c)**5
    yy=y+dy*u*sl-(1.73 if side<0 else 0)*ease((801-z)/135)-slim*3*ease((z-669)/100)
    zz=z+dz*u*sl+3.25*ease((740-z)/75)*c-2.5*slim*ease((z-810)/45)
    if not slim:
     zz-=1.55*ease((z-836)/27)*max(0,u)**1.5
     yy-=4.8*ease((z-810)/48)*max(0,u)**1.5
    if n<3:
     yy+=max(0,-u)**2*[14.4,12.8,7.2][n];zz+=max(0,-u)**1.8*[3.1,5.0,2.5][n]
    if z<715:
     v=ease((715-z)/76)
     xx-=.42*u*v;yy-=.02*c*v
     xx-=3.29*u*c*c*v;yy-=3.27*c*u*u*v
     zz-=1.2*c*v
    shoulder=ease((yy-74)/24)
    yy-=shoulder*np.interp(zz,[796,814,840,860,879,890,900,907,915],[0,2,6,7.85,7.8,6.75,4.15,.45,0])*(.74 if slim else 1)
    p.append([xx,side*yy,zz])
   cur=add(p);span(last,cur,off+(1 if z>747 else 2 if z>715 else 3),'A'+str(z));last=cur
  M=H['L' if side==1 else 'R']
  for idx0,r in enumerate(wrist_loops()):
   p=(r@M[:3,:3].T+M[:3,3])*1000
   cur=add(p);span(last,cur,off+4,'wrist');last=cur
   if idx0==8:seams[side]=np.array(p)/1000
  close_cap(add,face,last,p.mean(0),off+4)
 # Cull unused shoulder lattice nodes and transfer topology and stable face zones.
 ix,inv=np.unique(np.concatenate(F),return_inverse=True)
 ff=[];k=0
 for f in F:ff.append(inv[k:k+len(f)].tolist());k+=len(f)
 return np.array(V)[ix]*.001,ff,np.array(R),tags,seams
