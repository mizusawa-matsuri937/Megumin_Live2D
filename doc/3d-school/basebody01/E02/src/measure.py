"""Quantify the retained left/right offsets and center of uniform volume in static BU."""
from field import *
def hull(uv):
 pts=sorted(set(tuple(x) for x in uv))
 def turn(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
 def chain(xs):
  q=[]
  for p in xs:
   while len(q)>1 and turn(q[-2],q[-1],p)<=0:q.pop()
   q.append(p)
  return q[:-1]
 return np.asarray(chain(pts)+chain(pts[::-1]))
def cross(V,F,z):
 f=F[(V[F,2].min(axis=1)<=z)&(V[F,2].max(axis=1)>z)]
 a=V[f];b=np.roll(a,-1,axis=1)
 c=(a[:,:,2]<=z)&(b[:,:,2]>z)
 a,b=a[c].astype(float),b[c].astype(float);t=((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
 return (a+t*(b-a))[:,:2]
def report(a):
 lo,hi=a.min(0),a.max(0);return dict(min=lo.tolist(),max=hi.tolist(),mid=((hi+lo)/2).tolist(),depth=float(hi[0]-lo[0]),width=float(hi[1]-lo[1]))
def main():
 rep=readj('qa/reopened.json');assert rep['pass_all']
 d=np.load(W/'master.npz');V,F,r=d['V'],d['F'],d['region']
 assert sig(V)==rep['hashes']['xyz'] and sig(F)==rep['hashes']['triangles']
 old=readj('../E01/records/joints.json');J=old['joints']
 def point(k):return np.array(J[k]['xyz'])
 q=readj('qa/surface/report.json');c=np.asarray(q['uniform_volume_center_BU'])
 floor=float(V[:,2].min());s=V[V[:,2]<=floor+.00001].astype(float)
 H=hull(s[:,:2]);u=np.roll(H,-1,axis=0)-H;v=c[:2]-H;dist=(u[:,0]*v[:,1]-u[:,1]*v[:,0])/np.linalg.norm(u,axis=1)
 assert dist.min()>0
 res=dict(model=rep['sha256'],units='BU',head=.205,barefoot=(1.1555-floor)/.205,shod=1.1555/.205,stance={'foot_plane':floor,'sole_vertices':len(s),'hull':H.tolist(),'uniform_body_centroid':c.tolist(),'margin':float(dist.min()),'note':'均匀体密度，含完整上颈、双手。不含可拆头与外部衣层。'},joints={},segments={},sections={},foot={})
 for k in ('shoulder','elbow','seam','wrist','palm','middle.tip','hip','knee','ankle','toe'):
  a,b=point(k+'.L'),point(k+'.R');res['joints'][k]={'L':a.tolist(),'R':b.tolist(),'L_minus_reflected_R':(a-b*[1,-1,1]).tolist(),'span_Y':float(a[1]-b[1])}
 for k,l in [('shoulder','elbow'),('elbow','wrist'),('wrist','middle.tip'),('hip','knee'),('knee','ankle')]:
  z={x:float(np.linalg.norm(point(k+'.'+x)-point(l+'.'+x)))for x in 'LR'};z['L_minus_R']=z['L']-z['R'];res['segments'][k+'--'+l]=z
 for k,z,regions in [('upper_neck',.95,[1]),('neck_base',.936,[1]),('shoulder',.89,[2,11,21]),('waist',.75,[3]),('pelvis',.64,[4])]:
  faces=F[np.isin(r,regions)];res['sections'][k]={'z':z,**report(cross(V,faces,z))}
 for side,base in [('L',10),('R',20)]:
  for k,z,reg in [('upper_arm',.81,[1]),('elbow',.731,[1,2,3]),('forearm',.66,[3,4]),('interface',.6085,[4,9]),('thigh',.5,[5]),('knee',.369,[6]),('calf',.30,[7]),('ankle',.074,[8])]:
   faces=F[np.isin(r,np.array(reg)+base)];res['sections'][k+'.'+side]=dict(z=z,**report(cross(V,faces,z)))
  toe=V[np.unique(F[r==base+8])].astype(float)
  res['foot'][side]=dict(z_min=float(toe[:,2].min()),**report(toe))
 j=readj('../E01/records/joints.json');j.update(version='E02',source='../E01/records/joints.json',reopened=rep['rig']);writej('records/joints.json',j)
 writej('records/bilateral.json',res);print(res['stance']);print(res['segments']);print(res['foot'])
if __name__=='__main__':main()
