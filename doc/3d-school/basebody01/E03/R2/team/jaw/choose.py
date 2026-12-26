from blend import *
def soft(V,front=.24,side=.56):
 r,a,z=cylindrical(sv)
 w=(front**2+(side**2-front**2)*ease(abs(a),48,68))*ease(z,946,953)*ease(z,986,980)*ease(abs(a),99,89)
 R=diags(np.ones(len(w)))+diags(w)@L
 return sv+spsolve(R.tocsc(),V-sv)
if __name__=='__main__':
 for sharp in [.87,.9,.92,.94,.96]:
  for u in [.2,.34,.5]:
   print(sharp,u)
   trial(soft(morph(sharp=sharp,start=67,end=94),u,.64))
