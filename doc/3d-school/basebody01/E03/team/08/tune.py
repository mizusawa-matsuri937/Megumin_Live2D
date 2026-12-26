"""Choose a compact transition near the pelvic saddle using a local parameter sweep."""
from search import *
import itertools
def tune():
 scores=[test(*read(tag)[:2]) for tag in ['legs','shorts_eval']]
 rows=[]
 for a,b,w,k,s in itertools.product([.54,.543,.546,.549,.552],[.567,.5685,.5695,.570],[.034,.039,.044,.049,.054],[.40,.55,.68,.78],[.11,.17,.21]):
  kw=dict(a=a,b=b,w=w,k=k,s=s,variant='coord')
  P=scores[0](kw)
  if P[0]>0 or P[3]>3.5:continue
  Q=scores[1](kw)
  if Q[0]>0 or Q[3]>3.85:continue
  cost=max(P[3],Q[3])+1/min(P[2],Q[2])*.5+.8*(1-min(P[1],Q[1]))+.04*max(P[5],Q[5])+.02*max(P[6],Q[6])
  rows.append((float(cost),kw,np.array(P).tolist(),np.array(Q).tolist()))
 rows.sort(key=lambda q:q[0])
 print('admissible',len(rows),flush=True)
 for cost,K,P,Q in rows[:8]:print(round(cost,3),K,np.round(P,2),np.round(Q,2))
 (D/'sweep.json').write_text(json.dumps(rows,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':tune()
