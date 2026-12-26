"""Fit one four-lamp rig. Read-only offline estimator using finite emitter integration.
Use the returned numbers for a Cycles trial only. No shadows, occlusion or specular
transport are included in the fit. A01 uses C26B coordinates.
"""
from estimate import np,json,ROOT,d,c
from pathlib import Path

def unit(x):
    x=np.asarray(x)
    return x/np.linalg.norm(x,axis=-1,keepdims=True)

def samples(m):
    u=(np.arange(m,dtype=float)+.5)/m-.5
    u,v=np.meshgrid(u,u)
    return {mode:np.stack((u[k],v[k]),axis=1) for mode,k in [('DISK',u*u+v*v<=.25),('RECTANGLE',u*u+v*v>=0)]}
UV=samples(8)

def light(M,shape,diameter,height):
    return UV[shape]@((M[:3,:2]*[diameter,height]).T)+M[:3,3]

def irradiance(q,rig):
    P,N=q
    w=rig['world']['Background']['inputs']
    out=np.tile(np.array(w['0Color'][:3])*w['1Strength'],(len(P),1))
    for lamp in rig['light'].values():
        M=np.array(lamp['m'])
        p=light(M,lamp['shape'],lamp['size'],lamp['size'] if lamp['shape']=='DISK' else lamp['size_y'])
        L=p[None,:,:]-P[:,None,:]
        d2=np.einsum('ijk,ijk->ij',L,L)
        emit=np.einsum('ijk,k->ij',L,M[:3,2])
        recv=np.einsum('ijk,ik->ij',L,N)
        a=(np.maximum(0,emit)*np.maximum(0,recv)/(d2*d2)).mean(axis=1)/np.pi**2
        out += np.outer(a,np.array(lamp['color'])*lamp['energy'])
    return out

def dirs(phi):
    a=np.arange(8)*np.pi/4
    return np.array([[np.cos(t)*np.cos(phi),np.sin(t)*np.cos(phi),np.sin(phi)] for t in a])
def probes():
    h=np.concatenate([dirs(a) for a in (0,.65,-.55,1.14)])
    hu=np.array([.00,0,.652])+h*[.27,.278,.31]
    f=unit(np.array([[1,y,z] for z in (-.6,-.23,0,.38) for y in (0,.38,-.38)]))
    fu=[.22,0,.544]+np.array([.035,.225,.155])*f
    o=np.vstack([hu,fu]); n=np.vstack([h,f])
    tar_h=irradiance((o,n),d)
    new=o*.337+[.012,0,.8246]
    b=np.concatenate([dirs(a) for a in (0,.62,-.56)])
    nparts=[b,b,b,b,b]
    P=np.concatenate([[0,0,z]+[.075,.115,.095]*b for z in (.83,.64,.47,.29,.112)])
    N=np.vstack(nparts)
    g=unit(np.array([[1,y,z] for z in (-.25,0,.25,.65) for y in (0,.55,-.55)]))
    G=[.1,0,.842]+g*.012
    P=np.vstack([P,G]);N=np.vstack([N,g])
    tar_b=irradiance((P,N),c)
    X=np.vstack([new,P]); Ns=np.vstack([n,N]); target=np.vstack([tar_h,tar_b])
    weights=np.array([1]*len(h)+[1.65]*len(f)+[.31]*len(b)*len(nparts)+[.47]*len(g))
    return (X,Ns),target,weights[:,None]

def make_rig(p):
    # x,y,z,tilt expressed by elevation in degrees, width, height, W
    lamps={}
    for i,(name,v) in enumerate(zip(('key','fill','crown','back'),p)):
        x,y,z,elev_deg,w,h,energy = v
        elev=elev_deg*np.pi/180
        L=unit([x,y,0])*np.cos(elev)+[0,0,np.sin(elev)]
        R=unit([-y,x,0]); Up=np.cross(L,R)
        M=np.eye(4)
        M[:3,:]=np.array([R,Up,L,[x,y,z]]).T
        lamps[name]={'type':'AREA','shape':'DISK' if i<2 else 'RECTANGLE','size':float(w),'size_y':float(h if i>=2 else .25),'m':M.tolist(),'energy':float(energy),
           'color':[[1,.965,.947],[.93,.963,1],[1,.951,.927],[.895,.929,1]][i],'normalize':True,'spread':float(np.pi),'use_shadow':True}
    return {'light':lamps,'world':{'Background':{'inputs':{'0Color':[1,.975,.963,1],'1Strength':.594}}}}

initial=np.array([[.90,-.61,1.50,40,1.40,1.,12.],
                  [.95,.7,.55,14,1.25,1.,6.],
                  [-.80,.56,1.43,41,1.47,.91,10.],
                  [-.84,-.7,.62,10,.90,1.22,7.]])
sc=np.array([.185,.152,.20,19,.30,.30,3.])
def solve(iterations=20):
    q,tar,w=probes()
    def cost(delta):
        p=initial+sc*delta.reshape(4,-1)
        rg=make_rig(p)
        irr=irradiance(q,rg)
        # Preserve soft key and warm edge geometry around the head.
        spec=[]
        for j in (0,2):
            m=np.array(rg['light'][('key','fill','crown','back')[j]]['m'])
            vec=m[:3,3]-[.02,0,1.027]
            m0=np.array(list(d['light'].values())[j]['m'])
            vec0=m0[:3,3]-[.03,0,.60]
            spec.extend((unit(vec)-unit(vec0))*1.3)
            spec.extend([.52*(p[j,4]/np.linalg.norm(vec)-initial[j,4]/1.23)])
        # Avoid grazing-angle softboxes for excessive numerical sensitivity.
        below=np.minimum(0,np.abs(p[:,:2])-.44)
        low_power=np.minimum(0,p[:,6]-2)
        grazing=np.maximum(0,p[:,3]-[55,18,55,33])
        angles=np.maximum(0,p[:,3]-56)
        return np.r_[((irr-tar)*w).ravel(),.135*delta,spec,below.ravel()*4,low_power*.25,.04*angles,.05*grazing]
    x=np.zeros(28); f=cost(x); damp=.023
    for it in range(iterations):
        h=.0001
        J=np.array([(cost(x+e)-f)/h for e in np.eye(len(x))*h]).T
        dx=np.linalg.solve(J.T@J+np.eye(len(x))*damp,-J.T@f)
        y=cost(x+dx)
        if y@y<f@f:
            x+=dx; f=y; damp*=.6
        else:
            damp*=4
    return make_rig(initial+sc*x.reshape(4,-1))

if __name__=='__main__':
    from estimate import diffuse
    r=solve()
    UV=samples(48)
    q,t,w=probes(); exact=irradiance(q,r)
    for name,p in [('C26B',c),('proposed',r)]:
        result=irradiance(q,p)
        for part,t0,t1 in [('head',0,32),('face',32,44),('body',44,164),('gold',164,None)]:
            diff=result[t0:t1]-t[t0:t1]
            print(name,part,'mean',diff.mean(axis=0).round(3),'MAE/max',round(np.abs(diff).mean(),4),round(np.abs(diff).max(),4))
    print(json.dumps(r, indent=2))
    Path(__file__).with_name('trial.json').write_text(json.dumps(r,indent=2)+'\n')
