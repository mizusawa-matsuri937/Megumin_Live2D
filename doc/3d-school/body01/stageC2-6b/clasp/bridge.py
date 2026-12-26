"""Cold-formed channel around both ribbon roots. Units here are 0.001 Blender units."""
from pathlib import Path
import hashlib,numpy as np
D=Path(__file__).resolve().parent
def blank():
    # Three pattern coordinates follow the fold, the width and stock thickness.
    teeth=np.array([0.,.104,.177,.229,.27,.297,.316,.331,.342,.349,.353,.355,.357,.359,.361,.363,.365,.367,.369,.371,.373,.375,.377,.379,.381,.384,.389,.396,.407,.424,.447,.480,.525,.590])
    side_y=np.sin(np.linspace(0.,1.22,72))/np.sin(1.22)*(11.33-.59)+.59
    samples=np.r_[teeth[:-1],side_y]
    positions=np.r_[-samples[:0:-1],samples]
    steps=np.array([116,len(positions)-1,10])
    half=np.array([4.0,11.33,.227])
    ijk=np.indices(steps+1,dtype='i')
    live=np.any((ijk==0)|(ijk==steps[:,None,None,None]),axis=0)
    vi=np.full(live.shape,-1,dtype='i')
    vi[live]=np.arange(live.sum(),dtype='i')
    q=ijk[:,live].T/steps*2-1
    # Refine the final two edge rows around the polished returns.
    q[:,1]=positions[ijk[1][live]]/half[1]
    q[:,0]=.80*q[:,0]+.20*np.sin(q[:,0]*np.pi*.5)
    q=q*half
    rad=.201
    inset=np.clip(q,-half+rad,half-rad)
    offset=q-inset
    q=inset+offset*(rad/np.linalg.norm(offset,axis=1))[:,None]
    param=.5+.5*q/half
    islands=[((.02,.016),(.44,.023)),((.481,.016),(.44,.023)),
             ((.938,.075),(.022,.39)),((.938,.523),(.022,.39)),
             ((.017,.067),(.438,.906)),((.484,.067),(.438,.906))]
    faces=[];uv=[]
    for side in range(6):
        dim=side//2;up=side%2
        a,b=(dim+1)%3,(dim+2)%3
        grid=np.take(vi,-1 if up else 0,axis=dim)
        if dim==1:grid=grid.T
        i,j,k,l=(s.ravel() for s in [grid[:-1,:-1],grid[1:,:-1],grid[1:,1:],grid[:-1,1:]])
        tri=np.concatenate([np.column_stack([i,j,k]),np.column_stack([i,k,l])])
        if not up:tri=tri[:,::-1]
        assert np.all(tri>=0)
        tx=param[:,a] if up else 1-param[:,a]
        source=np.stack((tx,param[:,b]),axis=1)
        base,size=islands[side]
        faces.append(tri);uv.append(source[tri]*size+base)
    return q,np.vstack(faces).astype('<i4'),np.vstack(uv).astype('<f4')
def fold(q):
    s,y,w=q.T
    hand=np.sign(s)
    a=np.hypot(y,.22)
    crown=839.831+1.175*(y/10.50)**6
    wave=np.cos((a-.52)*(11.2/11.70))
    front=107.42+.012*wave
    rear=103.57+.128*wave
    mid=.5*(front+rear)
    bend=.505
    half=(front-rear)*.5-.227
    # Flat upper web, tangent quarter-circle returns and tapered curled lips.
    arm=np.clip(abs(s)/1.14,0,1)
    phi=np.clip((abs(s)-1.14)/.78,0,1)*np.pi*.5
    lip=np.maximum((abs(s)-1.92)/2.08,0)
    width=.227+.096*np.cos(phi)**2
    offset=w*width/.227
    low=837.97-.145*a+.06*np.cos(y*.48)
    x=mid+hand*(arm*(half-bend)+(bend+offset)*np.sin(phi))
    z=crown-.323-bend+(bend+offset)*np.cos(phi)
    z+=lip*(low-(crown-.323-bend))
    # A central raised lug enters the unused space between the two ribbon roots.
    # Its lower edge is curled into both returns. Monotonic in z along each y slice.
    peak=839.831
    delta=np.logaddexp(0.,(z-839.26)/.057)
    f=836.218+.138*(z-839.185)+delta*((peak-836.218-.138*(peak-839.185))/np.logaddexp(0.,(peak-839.26)/.057))
    alpha=.5*(1.-np.tanh((abs(y)-.366)/.018))
    alpha+=.024*np.exp(-(y/.275)**2)
    alpha=np.minimum(alpha,1.)
    z+=alpha*(f-z)
    return np.stack((x,y,z),axis=1)*.001
def build():
    q,faces,uv=blank()
    verts=fold(q).astype('<f4')
    zone=np.zeros(len(faces),'u1')
    p=verts[faces].astype(float)
    cross=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    vol=np.einsum('ij,ij',cross,p[:,0])/6
    du=uv[:,1]-uv[:,0];dv=uv[:,2]-uv[:,0]
    jac=du[:,0]*dv[:,1]-du[:,1]*dv[:,0]
    print('vertices',len(verts),'faces',len(faces),'signed volume',vol,'min area',np.linalg.norm(cross,axis=1).min()/2,'min UV det',jac.min())
    print('bounds',verts.min(0),verts.max(0))
    assert vol>0 and np.all(jac>0) and np.all(np.linalg.norm(cross,axis=1)>0)
    return dict(verts=verts,faces=faces,uv=uv,zone=zone)
def save(name='bridge.npz'):
    model=build();fp=D/name
    if fp.exists():
        saved=np.load(fp)
        assert all(np.array_equal(saved[k],v) for k,v in model.items())
    else: np.savez_compressed(fp,**model)
    print(fp.name,hashlib.sha256(fp.read_bytes()).hexdigest())
if __name__=='__main__':save()

