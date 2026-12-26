"""Deform only the two D02 long side locks in their own units, without moving the head."""
from shape import *
def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3.-2*t)
def ramp(x,a,b):
    t=np.clip((x-a)/(b-a),0,1)
    return (b-a)*t**3*(1.-.5*t)+np.maximum(0,x-b),ease(t)
def field(w,p):
    x,y,z=w.T*1000
    d=950.5-z
    xx=x-(48.5+25.0*ease((d+6)/110))
    inc=np.zeros_like(x)
    slope=np.zeros_like(x)
    for a,b,mag in p['r']:
        value,deriv=ramp(d,a,b)
        inc+=mag*value
        slope+=mag*deriv
    turn=p['turn']*slope
    lateral=p['out']*ease((d+3)/43)*(1-ease((d-70)/52))
    dz=p['lift']*ease((d+8)/138)
    xnew=x+inc-xx*(1.-np.cos(turn))
    znew=z+dz+xx*np.sin(turn)
    return 0.001*np.column_stack((xnew,y+np.sign(y)*lateral,znew))
def apply(v,labels,p):
    sel=np.where((labels!=0)&(v[:,2]<.400))[0]
    before=to_body(v[sel])
    moved=field(before,p)
    res=v.copy()
    res[sel]=to_d02(moved).astype('f')
    return res
params={'r':[(-7,17,.435),(27,71,-.138),(80,127,-.236)],'lift':5.,'turn':.63,'out':2.}

def patch(v,f,ids,m,labels,res):
    changed=np.any(v!=res,axis=1)
    assert np.all(labels[changed]!=0)
    c=np.flatnonzero(changed)
    a=np.flatnonzero(changed[f].any(1))
    fi=np.load(WORK/'head.npz')['fi']
    assert np.all(np.load(WORK/'head_hair.npy')[a]==1)
    assert np.array_equal(m[:3,:3],np.eye(3))
    co=(res[c].astype(float)-m[:3,3]).astype('f')
    return dict(ids=ids[c],co=co,v=res[c],fi=fi[a],labels=labels[c])

def verify(name,d):
    if name.exists():
        with np.load(name) as old:
            for key,val in d.items():
                assert np.array_equal(old[key],val),key
        print('Patch matches existing data',name)
    else:
        np.savez_compressed(name,**d)
        print('Saved',name)
if __name__=='__main__':
    v,f,ids,m,labels=get()
    res=apply(v,labels,params)
    verify(ROOT/'patch1.npz',patch(v,f,ids,m,labels,res))
