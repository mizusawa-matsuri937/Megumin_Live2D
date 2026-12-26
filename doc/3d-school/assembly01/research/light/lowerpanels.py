"""Research candidate. Place the D02 key lighting at assembly scale and solve two
low softboxes facing downwards to restore the body without directly striking the face."""
from fit_rig import np,json,d,c,irradiance,probes,unit,Path
import copy
import fit_rig

def extended_rig(x):
    k=x[-1]
    r=copy.deepcopy({a:d[a] for a in ('light','world')})
    r['world']['Background.001']=c['world']['Background.001']
    for lamp in r['light'].values():
        m=np.array(lamp['m']);m[:3,3]=(m[:3,3]-np.array([.02,0,.62]))*k+[.017,0,1.035]
        lamp['m']=m.tolist()
        lamp['size']*=k
        if lamp['shape']=='RECTANGLE':lamp['size_y']*=k
        lamp['energy']*=k*k
    for i,l in enumerate(('Apron fill','Train fill')):
        a,b,cut,theta,width,depth,W=x[i*7:i*7+7]
        rad=np.hypot(a,b)
        R=np.array([-b,a,0])/rad
        L=unit([a/rad*theta,b/rad*theta,1])
        Up=np.cross(L,R)
        M=np.eye(4);M[:3,:]=np.array([R,Up,L,[a,b,cut-theta*rad]]).T
        r['light'][l]={'type':'AREA','shape':'RECTANGLE','size':float(width),'size_y':float(depth),'m':M.tolist(),'energy':float(W),
                       'color':[.913,.987,1],'normalize':True,'spread':float(np.pi),'use_shadow':True}
    return r

initial=np.array([.604,-.16,.945,.14,1.22,.405,7., -.61,.11,.93,.09,1.28,.35,6.,.337])
scale=np.array([.125,.15,.027,.08,.29,.12,3., .125,.15,.027,.08,.29,.12,3.,0.])

def solve(iterations=18):
    q,t,w=probes()
    def cost(dx):
        x=initial+scale*dx
        r=extended_rig(x)
        illum=irradiance(q,r)
        lower=x[:-1].reshape(2,7)
        safe=np.minimum(0,np.abs(lower[:,0])-.34-lower[:,5]/2)
        low=np.minimum(0,lower[:,3])
        high=np.maximum(0,lower[:,2]-.961)
        return np.r_[((illum-t)*w).ravel(),dx*.045,30*safe,2*low,36*high]
    v=np.zeros_like(initial);f=cost(v);damp=.009
    for it in range(iterations):
        h=.00005
        J=np.array([(cost(v+e)-f)/h for e in np.eye(len(v))*h]).T
        dv=np.linalg.solve(J.T@J+np.eye(len(v))*damp,-J.T@f)
        y=cost(v+dv)
        if y@y<f@f:
            v+=dv; f=y; damp*=.61
        else: damp*=4
    return initial+scale*v

if __name__=='__main__':
    fit_rig.UV=fit_rig.samples(10)
    x=solve();print('solution',x)
    r=extended_rig(x)
    fit_rig.UV=fit_rig.samples(48)
    q,t,w=probes()
    for name,p in [('proposed',r)]:
        result=irradiance(q,p)
        for part,t0,t1 in [('head',0,32),('face',32,44),('body',44,164),('gold',164,None)]:
            diff=result[t0:t1]-t[t0:t1]
            print(name,part,'mean',diff.mean(axis=0).round(3),'MAE/max',round(np.abs(diff).mean(),4),round(np.abs(diff).max(),4))
        for z in [.95,.88,.83,.78,.65,.45,.25,.10]:
            from estimate import diffuse
            print('front',z,diffuse(r,[.082,0,z]).round(3),diffuse(c,[.082,0,z]).round(3))
    Path(__file__).with_name('extended.json').write_text(json.dumps(r,indent=2)+'\n')
