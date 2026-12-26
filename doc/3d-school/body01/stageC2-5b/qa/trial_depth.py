"""Transient numerical sensitivity test on actual prototypes. Never exports alternative pieces."""
from cover import *
old=lambda y:682.54-.014*y-.00017*y*y
def level(y):
    d=np.maximum(0.,abs(y)-28.)
    e=np.where(d>0,28.+3.*np.tanh(d/3.),abs(y))
    return 682.89-.012*y-.00166*e**2
def offset(obj,delta):
    v=obj.p.astype(float)*1e3;x,y,z=v.T.copy()
    dy=np.clip((abs(y)-30.)/6.,0.,1.)
    slope=np.where(y<0,-.286,.25)
    dy=(np.sign(y)*delta-slope*(level(y)-old(y)))*dy
    v[:,0]=x-.00235*((y+dy)**2-y*y)
    v[:,1]=y+dy
    v[:,2]=z+level(y+dy)-old(y)
    return Object(obj.name,v*.001,obj.f,zone=obj.zone)
def main():
    m,_=assembled(STAGE/'fit/trial.npz');p=load_parts([STAGE/'belt/strap.npz',STAGE/'belt/frame.npz'])[0]
    s=p['strap'];stub=cuts_near(m,s.p,.035);del m
    f=p['frame'];v=f.p*1e3;v[:,2]+=level(v[:,1])-old(v[:,1])
    print('orig strap extent',s.p.min(0),s.p.max(0),flush=True)
    with Engine() as e:
        pair(e,stub,Object('frame',v*.001,f.f))
        for d in [.5,1.,1.5,2.,2.5,3.,3.5]:
            g=offset(s,d)
            for k in (-1.,1.):
                rr=e.collide(stub,g.subset((g.p[g.f,1].mean(1)*k>.030)))
                print(d,k,rr['crossings'],round(rr['min_gap_BU']*1000,5),rr.get('examples',[{}])[0].get('near'),flush=True)
if __name__=='__main__':main()
