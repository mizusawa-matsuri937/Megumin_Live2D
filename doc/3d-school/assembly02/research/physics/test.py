"""Control cases independent of A02. Closed cylinders give analytic centres, volume and rotation."""
from audit import *
import math
def cylinder(n=72,m=13):
    a=np.arange(n)*np.pi*2/n
    h=np.linspace(0,.405,m)
    x=np.stack([.02*np.cos(a),.018*np.sin(a),a*0],1)
    v=(x[None]+h[:,None,None]*[0.,0.,1.]).reshape(-1,3)
    f=[]
    for j in range(m-1):
        for i in range(n):
            p=j*n+i;q=j*n+(i+1)%n
            f.extend([[p,q,p+n],[q,q+n,p+n]])
    for i in range(1,n-1):f.extend([[0,i+1,i]])
    return v,np.array(f,dtype='i')
def main():
    a,f=cylinder()
    theta=np.pi/8
    rotation=np.array([[np.cos(theta),-np.sin(theta),0.],[np.sin(theta),np.cos(theta),0.],[0.,0.,1.]])
    z=a[:,2]
    m=a.copy();m[:,2]=M[2,3]+M[2,2]*a[:,2]
    b=m@rotation.T+np.array([.25,.06,0.])
    expected=.4*S*.02*.018*72*.5*np.sin(np.pi*2/72)
    qr=cut(m,b,f,z,[.399,.201,.004])
    for t in qr:
        assert abs(t['center'][0])<1e-12 and abs(t['center'][1])<1e-12
        assert np.max(np.abs(t['rotation']-rotation))<1e-10
        assert np.max(np.abs(t['placed'][:2]-[.25,.06]))<1e-10
        assert t['rms']<1e-12
    sa=vol(m,f,z);sb=vol(b,f,z)
    assert max(abs(sa-expected),abs(sb-expected))<1.e-12
    stretch=m.copy();stretch[:,2]=.12+1.2*m[:,2]
    qs=cut(m,stretch,f,z,[.399,.201,.004])
    ratio=arc(np.array([q['placed'] for q in qs]))/arc(np.array([q['center']for q in qs]))
    assert abs(ratio-1.2)<1.e-10
    twist_angle,_=twist(np.array([np.eye(3),rotation]),np.array([[0.,0.,1.],[0.,0.,0.]]))
    assert abs(twist_angle[0]+22.5)<1.e-9
    i=Mesh(m,f);j=Mesh(m+[.050,0.,0.],f)
    cnt,d,*_=i.closest(j)
    assert cnt==0 and abs(d-.01)<1e-9
    cnt2,d2,*_=i.closest(Mesh(m+[.015,0.,0.],f))
    assert cnt2>0 and d2<1e-9
    print('Synthetic cylinders: area centroid, rigid transform, clipped volume, length, twist, separation, crossing all passed.')
if __name__=='__main__':main()
