from choose import *
def expanded(front=6.0,span=2.5,lead=1.4,sharp=.93,fr=.42,side=.65):
 return soft(morph(sharp=sharp,start=67,end=94,front=front,span=span,lead=lead),fr,side)
if __name__=='__main__':
 for front in [4.5,5.5,6.5,7.5]:
  for span,lead in [(2.5,1.7),(3.5,1.4),(4.,1.4),(4.8,1.4)]:
   v=expanded(front,span,lead);trial(v)
   x=section(v,sf,0)
   ok=x[(x[:,0]>22)&(x[:,1]>945)]
   print(front,span,lead,'X (mm)',np.round(ok[np.argmin(abs(ok[:,1]-H(ok[:,0],np.zeros(len(ok))))),0]+43,3))
