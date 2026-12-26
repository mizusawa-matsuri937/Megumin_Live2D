from head import *
def sweep(a,side='L',var='roll',vals=range(-15,35,5)):
    skull,*_=static()
    m=matrices(a)
    p=obstacle('shirt',m)
    h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
    s=1 if side=='L' else -1
    print('start',a,side,h)
    for val in vals:
        u={k:v.copy() for k,v in h.items()}
        if var=='roll':
            u['hair.'+side][0]+=s*val
            u['hair_tip.'+side][0]-=s*val*.8
        if var=='pitch':
            u['hair.'+side][1]-=val
            u['hair_tip.'+side][1]+=val*.8
        if var=='yaw':
            u['hair.'+side][2]+=s*val
        if var=='mix':
            u['hair.'+side][0]+=s*val
            u['hair_tip.'+side][0]-=s*val*.9
            u['hair.'+side][1]-=val*.45
            u['hair_tip.'+side][1]+=val*.36
        v,f,mt=bent(side,m[-1],u)
        # Bounding-box selection in rigid head frame outside fixed root ring.
        q=mesh_class()(v,f).check(p)
        r=lock_check(side,m[-1],u,skull)
        print(val,'shirt',q['contacts'],round(1000*q['distance_BU'],2),'head',r['contacts'],np.around(r.get('sample_min',[]),4),'tip',np.around(v[v[:,2].argmin()],4),flush=True)
if __name__=='__main__':
    for ang in [[0,0,30],[0,0,45],[0,30,0],[0,10,30]]:
        sweep(ang)
    sweep([-20,0,0],var='pitch')
