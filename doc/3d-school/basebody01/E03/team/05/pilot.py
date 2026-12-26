from arm_eval import *

def main():
 data=load('arms')
 for s in 'LR':
  mesh=section(data,s,lambda t,r,a,u: (t>-.085)&(t<.085))
  v,f,ids,fids=mesh
  print(s,v.shape,f.shape,v.min(0),v.max(0))
  probe=Probe(mesh,s)
  t,r,a,u=arm.project(v,s)
  for x in np.arange(-.08,.09,.01):
   m=np.abs(t-x)<.004
   if m.sum(): print(round(x,3),round(r[m].min(),5),round(r[m].max(),5),m.sum())
  for variant in ('LBS-A','DQ-A','DQ-B'):
   method,candidate=variant.split('-')
   for angles in [(0,),(60,),(90,),(110,),(120,),(130,),(120,60),(130,60),(130,-60)]:
    z,q=deform(v,s,angles,method=method,candidate=candidate)
    r=probe.measure(z,q)
    print(s,variant,angles,*(round(r[k],4) for k in ['volume_ratio','min_singular','max_singular','dihedral_max','normal_vs_rigid_min_cos','opposed_local_normal','contacts','cross']))
if __name__=='__main__':main()
