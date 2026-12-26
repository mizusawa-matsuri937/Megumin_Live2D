from expanded import *
def advanced(strength=2.,hi=956,angle=35.):
 v=expanded(7.45,3.5,1.2)
 ix=np.flatnonzero((v[:,2]>.946)&(v[:,2]<.98)&(v[:,0]>.043))
 r,a,z=cylindrical(v[ix]);h=H(r,a);d=z-h
 f=ease(abs(a),10.,angle)*ease(abs(a),70.,49.)*ease(z,946.8,hi)*ease(d,9.,1.0)*ease(r,14,18)
 R=r+strength*f
 Z=H(R,a)+d
 ang=np.deg2rad(a)
 v[ix]=np.stack([43+R*np.cos(ang),R*np.sin(ang),Z],axis=1)*.001
 return v
if __name__=='__main__':
 for name,amp,hi,a in [('jaw_H',1.65,956.,35.),('jaw_I',2.55,955.5,37.),('jaw_J',3.2,955.5,42.)]:
  V=advanced(amp,hi,a);trial(V)
  deliver(name,V)
