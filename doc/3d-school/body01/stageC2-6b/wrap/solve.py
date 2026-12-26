"""C25C bandage curves on the 3D surface. Only the supplied mesh arrays are read."""
from pathlib import Path
import numpy as np
import json,sys,os
root=Path(__file__).resolve().parent
arg=next((s for s in sys.argv[1:] if not s.startswith('-')),os.getenv('C26B_TMP'))
if arg is None: raise SystemExit('Supply the C25C .npy directory as argument or set C26B_TMP.')
data=Path(arg)
def array(k):return np.load(data/(k+'.npy'),mmap_mode='r')
co,offset,faces,mat,zone,mix=map(array,('co','offset','faces','mat','zone','mix'))
slots=json.loads((data/'slots.json').read_text())
wrap=slots.index('C25b · 白色缠带 | wrap')
involving=[i for i,s in enumerate(slots) if 'wrap' in s and 'edge' not in s]
assert co.shape==(2636464,3) and faces.shape==(5199434,3) and involving==[9,38,41,42]
idx=np.flatnonzero(np.isin(mat,involving))
ids,rev=np.unique(faces[idx].ravel(),return_inverse=True)
assert len(ids)==102289 and len(idx)==199379
ft=rev.reshape(-1,3)
p=(co[ids].astype(float)+offset)*1000
# Smooth estimate from several transverse rings of C25C. It is used to unwrap radius only.
def smooth(arr,sig,axis,period=False):
    if sig<0.001:return arr
    n=int(np.ceil(3*sig));t=np.arange(-n,n+1)
    k=np.exp(-0.5*(t/sig)**2);k/=k.sum()
    x=np.swapaxes(arr,axis,0)
    x=np.pad(x,[(n,n)]+[(0,0)]*(x.ndim-1),mode='wrap' if period else 'edge')
    m=x.shape[0]-2*n
    return np.swapaxes(sum(f*x[i:i+m] for i,f in enumerate(k)),0,axis)
def centerline(p):
    zs=np.arange(250.,484.)
    near=zs[(zs>=288)&(zs<=464)]
    q=[]
    for t in near:
        x=p[np.abs(p[:,2]-t)<1.0,:2]
        c=np.linalg.lstsq(np.c_[2*x,np.ones(len(x))],np.sum(x*x,axis=1),rcond=None)[0][:2]
        q.append(c)
    q=np.array(q)
    vals=np.stack([np.interp(zs,near,q[:,i]) for i in [0,1]],1)
    vals[zs<288]+=np.outer(zs[zs<288]-288,[.1,.09])
    c=smooth(vals,4.5,0)
    return np.column_stack([np.interp(p[:,2],zs,c[:,i]) for i in [0,1]])
rxy=p[:,:2]-centerline(p)
theta=np.arctan2(rxy[:,1],rxy[:,0])
rho=np.linalg.norm(rxy,axis=1)
W=800
H=904
NZ=480
unit=0.25 # 0.00025 BU / row
u=(.5+theta/(2*np.pi))*W
v=(NZ-p[:,2])/unit
def raster():
    a=u[ft]
    a=np.where(a-a[:,0:1]>W/2,a-W,np.where(a-a[:,0:1]<-W/2,a+W,a))
    b=v[ft]
    l,r=np.ceil(a.min(1)).astype(int),np.floor(a.max(1)).astype(int)
    t,d=np.ceil(b.min(1)).astype(int),np.floor(b.max(1)).astype(int)
    nu=np.maximum(r-l+1,0);nv=np.maximum(d-t+1,0)
    times=nu*nv
    faces_idx=np.repeat(np.arange(len(times)),times)
    q=np.arange(len(faces_idx))-np.repeat(np.cumsum(times)-times,times)
    x=l[faces_idx]+q%nu[faces_idx];y=t[faces_idx]+q//nu[faces_idx]
    du=a[:,1]-a[:,0];dv=b[:,1]-b[:,0];eu=a[:,2]-a[:,0];ev=b[:,2]-b[:,0]
    den=du*ev-dv*eu
    good=np.abs(den)>1e-12
    xp=x-a[faces_idx,0];yp=y-b[faces_idx,0]
    safe=np.where(good,den,1)
    s=(ev[faces_idx]*xp-eu[faces_idx]*yp)/safe[faces_idx]
    f=(du[faces_idx]*yp-dv[faces_idx]*xp)/safe[faces_idx]
    valid=(s>=-1e-7)&(f>=-1e-7)&(s+f<=1+1e-7)&good[faces_idx]
    ii=faces_idx[valid]
    rv=rho[ft]
    val=rv[ii,0]+s[valid]*(rv[ii,1]-rv[ii,0])+f[valid]*(rv[ii,2]-rv[ii,0])
    out=np.zeros((H,W))
    np.maximum.at(out,(y[valid],x[valid]%W),val)
    return out
def png(name,a):
    import struct,zlib
    ar=np.uint8(np.clip(a,0,255))
    def i(n):return struct.pack('>I',n)
    def chunk(s,b):return i(len(b))+s+b+i(zlib.crc32(s+b))
    t,u=ar.shape[:2]
    payload=b''.join(b'\0'+row.tobytes() for row in ar)
    (root/(name+'.png')).write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',i(u)+i(t)+bytes([8,2 if ar.ndim==3 else 0,0,0,0]))+chunk(b'IDAT',zlib.compress(payload,6))+chunk(b'IEND',b''))
def blur(x,sig,sx=None):
    return smooth(smooth(x,sig/unit,0), (sig if sx is None else sx)/unit,1,True)
D=raster()
valid=D>0
def G(s,sx=None):
    return blur(D,s,sx)/np.maximum(blur(valid*1.,s,sx),1e-8)
d1=G(.31)
d2=G(1.13)
d3=G(2.0)
diff=d1-d2
if __name__=='__main__' and '--lab' in sys.argv:
    print('P',p.shape,'tri',ft.shape,'nv',valid.sum(),'diff',np.percentile(np.abs(diff[valid]),[50,75,90,95,97,99,100]))
    for i in range(0,800,100):
        row=diff[:,i]
        m=(row[1:-1]<row[:-2])&(row[1:-1]<row[2:])&(row[1:-1]<-.032)&valid[1:-1,i]
        print((i-400)*.45,[(NZ-y*unit,round(float(row[y]),3)) for y in np.flatnonzero(m)+1])
    a=np.where(valid,128+diff*560,32)
    a[np.arange(H)%40==0]+=15
    a[:,np.arange(W)%100==0]+=15
    png('relief',a)
    png('slope',np.where(valid,128+np.gradient(d1,axis=0)*460,32))
