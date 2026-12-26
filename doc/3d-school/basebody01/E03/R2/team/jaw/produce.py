from choose import *
if __name__=='__main__':
 for name,sharp,front,side in [('jaw_D',.94,.29,.68),('jaw_E',.89,.34,.85)]:
  v=soft(morph(sharp=sharp,start=67,end=94),front,side)
  deliver(name,v);trial(v.astype('f'))
if __name__=='__main__':
 from expanded import expanded
 for name,front,span,lead in [('jaw_F',6.8,4.1,1.4),('jaw_G',7.45,3.5,1.2)]:
  v=expanded(front,span,lead)
  deliver(name,v);trial(v.astype('f'))
