"""Intersect original C01 triangles at axial stations; sample the active UV bilinearly."""
from source import *

def shade(tex,u):
    height,width=tex.shape[:2]
    uv=u*np.array([width,height])-.5
    a,b=np.floor(uv).astype(int).T
    i,j=(uv-np.floor(uv)).T
    def pixel(x,y):return tex[y%height,x%width].astype(float)
    mix=lambda x,y,t:x+(y-x)*t[:,None]
    return np.clip(np.rint(mix(mix(pixel(a,b),pixel(a+1,b),i),mix(pixel(a,b+1),pixel(a+1,b+1),i),j)),0,255).astype('u1')

def spans(mn,mx):
    a=np.ceil(mn).astype('i4')
    b=np.ceil(mx).astype('i4')
    h=b-a
    k=np.repeat(np.arange(len(a)),h)
    return k,(a[k]+np.arange(len(k))-(h.cumsum()-h)[k]).astype('i4')

def gather(rows,index,depth,uv,tex,limit):
    good=np.isfinite(depth)&(index>=0)&(index<limit)
    q=np.where(good)[0]
    order=np.lexsort((depth[q],index[q]));q=q[order]
    bins=np.bincount(index[q],minlength=limit)
    active=np.flatnonzero(bins)
    c=bins.cumsum()
    first=q[(c-bins)[active]]
    last=q[c[active]-1]
    firstrow,firstclr,lastrow,lastclr,count=rows
    firstrow[active]=depth[first]
    lastrow[active]=depth[last]
    firstclr[active]=shade(tex,uv[first])
    lastclr[active]=shade(tex,uv[last])
    count[active]=bins[active]
def gather_buffers(n,m):
    return [np.full((n,m),np.nan,'f4'),np.zeros((n,m,3),'u1'),np.full((n,m),np.nan,'f4'),np.zeros((n,m,3),'u1'),np.zeros((n,m),'u1')]

def sample():
    p,f,uv,tex=read()
    z=np.arange(1360,1963,dtype='d')*.0005
    y=np.arange(-430,431,dtype='d')*.0005
    n=720;delta=2*np.pi/n
    theta=np.arange(n)*delta
    cos=np.cos(theta);sin=np.sin(theta)
    o=np.array([.033,0.])
    radial=gather_buffers(len(z),n)
    front=gather_buffers(len(z),len(y))
    m=p[:,2]>.679
    f=f[m[f[:,0]]|m[f[:,1]]|m[f[:,2]]]
    levels=p[:,2][f]
    lo=levels.min(1)
    hi=levels.max(1)
    for ii,level in enumerate(z):
        h=level+3.87e-11
        ff=f[(lo<h)&(hi>h)]
        u=p[:,2][ff]>h
        i,j=np.nonzero(u!=u[:,[1,2,0]])
        a=ff[i,j];b=ff[i,(j+1)%3]
        t=(h-p[a,2])/(p[b,2]-p[a,2])
        q=p[a,:2]+(p[b,:2]-p[a,:2])*t[:,None]
        st=uv[a].astype(float)+(uv[b].astype(float)-uv[a])*t[:,None]
        xy=q[::2]-o;uv0=st[::2]
        d=q[1::2]-q[::2];duv=st[1::2]-st[::2]
        alpha=np.arctan2(xy[:,1],xy[:,0])
        beta=np.arctan2((xy+d)[:,1],(xy+d)[:,0])
        beta=alpha+(beta-alpha+np.pi)%(2*np.pi)-np.pi
        k,it=spans(np.minimum(alpha,beta)/delta,np.maximum(alpha,beta)/delta)
        it%=n
        c=cos[it];s=sin[it]
        t=(xy[k,1]*c-xy[k,0]*s)/(d[k,0]*s-d[k,1]*c)
        loc=xy[k]+d[k]*t[:,None]
        signed=loc[:,0]*c+loc[:,1]*s
        hit=uv0[k]+duv[k]*t[:,None]
        gather([v[ii] for v in radial],it,signed,hit,tex,n)

        ya=(xy[:,1]-y[0])/.0005
        yb=ya+d[:,1]/.0005
        k,it=spans(np.minimum(ya,yb),np.maximum(ya,yb))
        t=(y[0]+.0005*it-xy[k,1])/d[k,1]
        depth=xy[k,0]+o[0]+d[k,0]*t
        hit=uv0[k]+duv[k]*t[:,None]
        gather([v[ii] for v in front],it,depth,hit,tex,len(y))
    out=dict(z=z,theta=theta,origin=o,y=y)
    out.update(zip(('r','rgb','R','RGB','count'),radial))
    out.update(zip(('back_x','back_rgb','front_x','front_rgb','front_count'),front))
    return out
if __name__=='__main__':
    d=sample()
    np.savez_compressed(D/'upper.npz',**d)
    print('Wrote',len(d['z']),len(d['theta']),len(d['y']),'rays', np.count_nonzero(d['count']), np.count_nonzero(d['front_count']))
