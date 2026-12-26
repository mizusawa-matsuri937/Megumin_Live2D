from sweep import *
def trial(a,side='L',bank=None):
    skull,*_=static()
    m=matrices(a)
    p=obstacle('shirt',m)
    h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
    s=1 if side=='L' else -1
    print('start',a,side,h)
    for item in bank:
        u={k:v.copy() for k,v in h.items()}
        x,y,z=item
        u['hair.'+side]=np.array([s*x,-y,-s*z])
        u['hair_tip.'+side]+=np.array([-s*.75*(x-h['hair.'+side][0]*s),.8*(y+h['hair.'+side][1]),s*.7*(z+h['hair.'+side][2]*s)])
        v,f,mt=bent(side,m[-1],u)
        q=mesh_class()(v,f).check(p)
        r=lock_check(side,m[-1],u,skull)
        print(item,'shirt',q['contacts'],round(1000*q['distance_BU'],2),'head',r['contacts'],np.around(r.get('sample_min',[]),4),'tip',np.around(v[v[:,2].argmin()],4),flush=True)
def set_w(t0,t1,t2=15,t3=47):
    def w(t,off):
        a=neck.smooth(t,t0,t1)
        b=neck.smooth(t,t2,t3)
        return np.stack((1.-a,a-b,b),axis=1)
    neck._hair_weights=w
    lock.cache_clear()
if __name__=='__main__':
    cases=[([0,0,45],[(x,y,z) for z in (15,35,55) for x in (0,10,20) for y in (35,42,50)]),
           ([0,30,0],[(x,y,0) for x in (0,10) for y in (25,30,35)]),
           ([-20,0,0],[(x,y,0) for x in (20,30,40) for y in (15,25,35,45)])]
    cases=[([-20,0,0],[(x,y,z) for x in (10,25,40) for y in (15,30,45) for z in (-30,0,30)])]
    for a,b in cases:trial(a,bank=b)
