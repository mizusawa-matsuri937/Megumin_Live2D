import highfix as F
from lab import *
from crown import axis_gain
from verify import hinge,data,to_unit,area_proxy
def axis(tr,side):
    v=point('elbow.'+side)-point('shoulder.'+side)
    return R.from_quat(tr[0][-1]).apply(v/length(v))
def test(amp=.51):
    Mesh=mesh_class()
    side='L'
    sets=[]
    for k in ('skin','shirt'):
        d,ix,ed,adj=data(side,k)
        p,f=d['v'],d['f']
        ids,cor=F.crown_delta(p,side)
        dc=np.zeros_like(p);dc[ids]=cor
        ids,off=F.delta(p,side,amp)
        dh=np.zeros_like(p);dh[ids]=off
        u,h,r=F._reference(p,side)
        w=np.stack(list(shoulder.weights(p,side).values()),1)
        v=deform(p,w,pose(side,'side',143))
        print('dq',np.max(np.abs(v[:,1]-u)),np.max(np.abs(v[:,2]-h)))
        sets.append((p,f,w,ed,adj,dc,dh))
    for a in [90,96,105,112,120,129,135,143,145,155,160]:
        tr=pose('L','side',a)
        v=axis(tr,side)
        c,h=axis_gain(v,side),F.gain(v,side)
        meshes=[];row=[];minima=[]
        for p,f,w,ed,adj,dc,dh in sets:
            q=deform(p+c*dc+h*dh,w,tr)
            r,t=dq(*tr,w[f].mean(1))
            n=to_unit(r.apply(normal(p,f)));m=to_unit(normal(q,f))
            dots=(n*m).sum(1)
            i,j=ed.T
            ratios=length(q[i]-q[j])/length(p[i]-p[j])
            obj=Mesh(q,f);meshes.append(obj)
            it=obj.check(obj,ignore_shared=True,overlap_only=True)
            dd=np.abs(hinge(q,f,adj)-hinge(p,f,adj))
            row.append([dots.min(),ratios.min(),ratios.max(),(dots<=0).sum(),it['contacts'],dd.max()])
            minima.append((p[f[dots.argmin()]].mean(0)*1e3).round(1).tolist())
        contact=meshes[0].check(meshes[1])
        print(a,round(h,2),np.round(row,2).ravel(),contact['contacts'],minima if min(r[0] for r in row)<.05 else '',flush=True)
if __name__=='__main__':test(float(sys.argv[1]) if len(sys.argv)>1 else .51)
