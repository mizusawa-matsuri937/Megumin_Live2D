"""Measure the local waist geometry and source UV along +X without Blender."""
from pathlib import Path
import sys,os,hashlib,json
import numpy as np
D=Path(__file__).resolve().parent
S=D.parents[1]/'stageC2-5'/'fit'
sys.dont_write_bytecode=True
sys.path.insert(0,str(S))
from source import read
from sample import gather_buffers,spans,gather,shade
tmp=Path(os.environ.get('C25B_TMP',str(D.parent/'records')))
def sample(p,f,uv,tex):
    z=np.arange(1240,1431,dtype='d')*.0005
    y=np.arange(-260,261,dtype='d')*.00025
    m=(p[:,2]>.618)&(p[:,2]<.718)&(abs(p[:,1])<.070)&(p[:,0]>.043)
    selected=np.flatnonzero(m[f].any(axis=1));f=f[selected]
    if uv.ndim==3:uv=uv[selected]
    lo=p[:,2][f].min(1);hi=p[:,2][f].max(1)
    bufs=gather_buffers(len(z),len(y))
    max_depth=np.zeros((len(z),len(y),12));C=np.zeros((*max_depth.shape,3),dtype="u1")
    for i,z0 in enumerate(z):
        k=z0+2.11e-11
        hit=(lo<k)&(hi>k);ff=f[hit]
        g=p[:,2][ff]>k
        row,col=np.nonzero(g!=g[:,[1,2,0]])
        a=ff[row,col];b=ff[row,(col+1)%3]
        t=(k-p[a,2])/(p[b,2]-p[a,2])
        q=p[a,:2]+(p[b,:2]-p[a,:2])*t[:,None]
        if uv.ndim==3:
            uu=uv[hit]
            uva,uvb=uu[row,col],uu[row,(col+1)%3]
        else:uva,uvb=uv[a],uv[b]
        st=uva+(uvb-uva)*t[:,None]
        xy=q[::2];duv=st[1::2]-st[::2];d=q[1::2]-q[::2]
        ya=(xy[:,1]-y[0])/.00025
        yb=ya+d[:,1]/.00025
        ll,it=spans(np.minimum(ya,yb),np.maximum(ya,yb))
        t=(y[0]+.00025*it-xy[ll,1])/d[ll,1]
        depth=xy[ll,0]+d[ll,0]*t
        hit=st[::2][ll]+duv[ll]*t[:,None]
        gather([v[i]for v in bufs],it,depth,hit,tex,len(y))
        sel=(it>=0)&(it<len(y));arr=it[sel];dp=depth[sel]
        order=np.lexsort((-dp,arr))
        rows=arr[order]
        bins=np.bincount(rows,minlength=len(y));cols=np.arange(len(arr))-(bins.cumsum()-bins)[rows]
        max_depth[i,rows,cols]=dp[order];C[i,rows,cols]=shade(tex,hit[sel][order])
    return dict(x=bufs[2],rgb=bufs[3],count=bufs[4],depth=max_depth,z=z,y=y,all_rgb=C)
def load(which):
    if which=='archive':return read()
    p,f,uv,tex=read()
    del p,f,uv
    host=np.load(tmp/'host.npz');uv=host['uv'].astype('f4')
    uv[:,:,1]=1.-uv[:,:,1]
    return host['verts'].astype(float),host['faces'],uv,tex
if __name__=='__main__':
 name='archive' if '--archive' in sys.argv else 'host'
 g=sample(*load(name));np.savez_compressed(D/(name+'_profile.npz'),**g)
