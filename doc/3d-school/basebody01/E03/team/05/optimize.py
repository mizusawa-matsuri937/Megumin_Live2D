from arm_eval import *
import itertools

def bweight(p,s,out,inn,method='smooth'):
    t,r,a,u=arm.project(p,s)
    width=out+(inn-out)*arm.smooth(r,-.018,.018)
    if method=='smooth': beta=arm.smooth(t,-width,width)
    elif method=='cos': beta=(np.sin(np.pi*.5*np.clip(t/width,-1,1))+1.)*.5
    elif method=='tanh':
        t0=np.clip(t/width,-1,1)
        beta=.5+.5*np.tanh(t0*(1.0+np.abs(t0)**5)*1.8)/np.tanh(3.6)
    elif method=='quartic':
        z=np.clip(t/width,-1,1)
        beta=.5+(.5+0.25*(1.-z*z)+.10*(1.-z*z)**2)*z
    elif method=='ex':
        d=1.8
        z=np.clip(t/width,-1,1)
        m=np.sqrt(1+d)+.5/(1+d)
        beta=.5+.5*z*(np.sqrt((1+d)/(1+d*z*z))+.5/(1+d)*(1-z*z))/1.
    w=np.zeros((len(p),4));w[:,0]=1.-beta; w[:,1]=beta
    return w

def main():
 m=load('arms')
 side='L'
 patch=section(m,side,lambda t,r,a,u:(t>-.083)&(t<.083))
 p,f,*_=patch
 print('points',len(p),len(f),p.min(0),p.max(0))
 probe=Probe(patch,side)
 summ=[]
 for mode in ['smooth','cos','quartic','ex','tanh']:
  for outer,inner in [(i,i+j) for i in [.042,.046,.05,.054,.058,.062,.066,.070,.074] for j in [0,.004,.008,.012] if .052<=i+j<=.075]:
   w=bweight(p,side,outer,inner,mode)
   a=probe.measure(*deform(p,side,(130,),weights=w),check=False)
   sig=1.-a['normal_vs_rigid_min_cos']
   score=abs(a['volume_ratio']-1.)*3.5+a['max_singular']*.10+a['dihedral_max']*.005+.1*(1-a['min_singular'])+sig*.12
   summ.append((round(score,4),mode,outer,round(inner,3),*(round(a[k],4) for k in ['volume_ratio','min_singular','max_singular','dihedral_max','normal_vs_rigid_min_cos'])))
 print('score mode outer inner V min max dihedr cos')
 for line in sorted(summ)[:15]:print(*line)
 for line in summ:
  if line[1]=='smooth' and abs(line[2]-line[3])<.0001: print(*line)
if __name__=='__main__':main()
