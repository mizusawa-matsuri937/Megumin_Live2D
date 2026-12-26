"""Check the approved reference masks against the local continuous geometry. No render or image writes."""
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
F=HERE.parents[1]
VIEW={'front':(278.5,799.5,1,95.),'back':(283.5,797.5,-1,10.),'inner':(96.5,794.5,0,0.)}
A=np.load(F/'work/L.npz')
REF=np.load(F/'records/reference.npz')
V=np.load(F/'work/fitL.npz')['v'].astype(float)*1000-[0.,66.7,18.]
Q=A['f']
def edge_table(faces):
    assert faces.shape==Q.shape and 0<=faces.min() and faces.max()<len(V)
    return np.unique(np.sort(np.column_stack([faces.ravel(),np.roll(faces,1,axis=1).ravel()]),axis=1),axis=0)
E=edge_table(Q)
def crossings(x,y,coords,edges=None):
    # Exact envelope on a specified set of rays, both triangles sharing an edge are treated once.
    if edges is None: edges=E
    e=edges[(np.maximum(x[edges[:,0]],x[edges[:,1]])>=coords[0])&(np.minimum(x[edges[:,0]],x[edges[:,1]])<=coords[-1])]
    lo=np.argmin(x[e],axis=1); j=np.arange(len(lo))
    a,b=e[j,lo],e[j,1-lo]
    st,en=np.searchsorted(coords,x[a]),np.searchsorted(coords,x[b])
    count=en-st
    k=np.repeat(j,count);i=np.arange(len(k))+np.repeat(st-(np.cumsum(count)-count),count)
    p,q=a[k],b[k]
    cut=y[p]+(coords[i]-x[p])*(y[q]-y[p])/(x[q]-x[p])
    lower=np.full(len(coords),np.inf);upper=-lower
    np.minimum.at(lower,i,cut);np.maximum.at(upper,i,cut)
    return np.c_[lower,upper]
def projection(view,pitch=0.,yaw=0.,v=V):
    cx,cy,sg,ax=VIEW[view]
    xy=v[:,:2]-[ax,0]
    a,b=np.radians([pitch,yaw])
    cb,sb=np.cos(b),np.sin(b)
    if sg:
        depth=(xy[:,0]*cb+xy[:,1]*sb)*sg
        right=(xy[:,1]*cb-xy[:,0]*sb)*sg
    else:
        depth=xy[:,0]*sb-xy[:,1]*cb
        right=xy[:,0]*cb+xy[:,1]*sb
    u=cx+4*right
    h=cy+4*(np.sin(a)*depth-np.cos(a)*v[:,2])
    return u,h
def errors(view,pitch=0.,yaw=0.,v=V,ymin=40):
    u,h=projection(view,pitch,yaw,v)
    js=np.arange(ymin,int(VIEW[view][1])-2)
    xs=np.arange(203,362) if view!='inner' else np.arange(73,496)
    rows=crossings(h,u,js+.5)-REF[view+'_row'][js]-[0,1]
    low=crossings(u,h,xs+.5)[:,1]-REF[view+'_col'][xs,1]-1
    return js,rows,xs,low
def profile(view,t=0,yaw=0,v=V):
    js,rows,xs,low=errors(view,t,yaw,v)
    p=np.abs(rows)
    q=np.abs(low)
    bands=[js<650,(js>=650)&(js<760),(js>=760)&(js<780),js>=780]
    return dict(yaw=yaw,pitch=t,row_abs_mean=p.mean(),row_abs_max=p.max(),
                calf_abs_mean=p[js<650].mean(),foot_abs_mean=p[js>=650].mean(),
                near_floor_row_abs_mean=p[js>=780].mean(),lower_col_abs_mean=q.mean(),lower_col_abs_max=q.max(),
                **{f'range_{k}':rows[m].mean(axis=0).tolist() for k,m in enumerate(bands)})
if __name__=='__main__':
    for view in ['front','back','inner']:
        print(view)
        print(' pitch    mean⎜  max    leg   foot floor   col    max    rows<650  650—759 760—779 780—end')
        for t in np.arange(0,4.51,.25) if view!='inner' else [0]:
            d=profile(view,t)
            print(''.join(f'{x:6.2f}' for x in list(d.values())[1:9]),' '.join(''.join(f'{y:5.1f}' for y in x) for x in list(d.values())[9:]))
