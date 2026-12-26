from test_shape import *
A=data['H'][::16];B=data['G'][::6];P=np.vstack([A,B]);P=P[P[:,2]<.54]
def calc(params=False):
    Q,_,info=m.deform(P,np.zeros((0,3)),'rod')
    for k,val in info['joints'].items():print(k,np.array(val).round(4))
    measure(P,Q)
    visual(P,Q,info)
    pts,s=jac(P)
    print(pts[np.argsort(s)[:3]],pts[np.argsort(s)[-3:]])
    return Q, info
def params():
    m.ANG[:]=np.array([[42,58,59,45],[67,80,86,90],[50,54,55,53]])
    m.WIDTH[1]+=0.002
    m.WIDTH[2]-=0.006
    m.CENTER[:]=[-.081,-.015,.326]
    m.AXIS[:]=[.045,1.,-.18]
    m.PIV[:]=[-.030,.081,.437]
    m.U[:]=[-.27,.79,.57]
    m.TH=69.
    m.RADIUS=.0435
if __name__=='__main__':params();Q,info=calc()
