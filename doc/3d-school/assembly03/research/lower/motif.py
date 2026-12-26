"""Analyse and locally refine 3-D dye masks on the two orange coat insets."""
from scan import *
from diagnose import load, camera
def load35():
 d=load('motif')
 d['v']=d['v'].astype(float)
 u=d['mat']==35; f=d['f'][u]; b=d['Dye blend'][u]
 n=len(d['v'])
 d['w']=np.full(n,np.nan);d['w'][f]=b
 assert np.all(d['w'][f]==b)
 for k in (3,5):
  adj=np.zeros(n,bool);adj[d['f'][d['mat']==k]]=True;d['adj'+str(k)]=adj
 assert not np.any(d['adj3']&d['adj5'])
 d['t']=f
 return d

def paths(d,w=None,l=.5):
 w=d['w'] if w is None else w
 f=d['t']
 k=f[((w[f]<l).sum(1)!=3)&((w[f]<l).sum(1)>0)]
 h={}
 for tri in k.tolist():
  a,b=[tuple(sorted((i,j))) for i,j in zip(tri,tri[1:]+tri[:1]) if (w[i]<l)!=(w[j]<l)]
  h.setdefault(a,[]).append(b);h.setdefault(b,[]).append(a)
 seen=set();out=[]
 while len(seen)<len(h):
  p=next((x for x in h if len(h[x])==1 and x not in seen),None)
  if p is None:p=next(x for x in h if x not in seen)
  line=[p];seen.add(p)
  while True:
   q=next((i for i in h[line[-1]] if i not in seen),None)
   if q is None:break
   line.append(q);seen.add(q)
  a,b=np.array(line).T
  t=(l-w[a])/(w[b]-w[a])
  pts=d['v'][a]*(1-t[:,None])+d['v'][b]*t[:,None]
  out.append(dict(points=pts,ia=a,ib=b,t=t,closed=(len(line)>2 and line[0] in h[line[-1]])))
 return sorted(out,key=lambda x:-len(x['ia']))
def proj(s,v):
 wh,c,o,scale=camera(s)
 p=(v-c)@o
 return p[:,:2]*[scale,-scale]+wh
def desc(d):
 print('adj3',np.nanmax(d['w'][d['adj3']]),'adj5',np.nanmin(d['w'][d['adj5']]))
 h=paths(d)
 print('paths',len(h))
 for g in h[:12]:
  v=g['points']; print(len(v),g['closed'],np.round(v.min(0),5),np.round(v.max(0),5))
  if len(v)>100:
   b=proj('boots',v)
   for j in range(0,len(v),len(v)//16):
    print(j,v[j].round(5),b[j].round(1))
if __name__=='__main__':desc(load35())
