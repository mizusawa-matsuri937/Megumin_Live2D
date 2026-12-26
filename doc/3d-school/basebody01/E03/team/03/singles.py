"""Shoulder-only check of the 140 degree forward and 145 degree lateral limits."""
from integrated import *
import poses

def run():
    results=[]
    for plane,a in [('front',140),('side',145)]:
        for side in 'LR':
            rec={'id':'isolated',side:dict(plane=plane,elev=a)}
            for t in [0.,.25,.5,.75,1.,0.]:
                q,root=poses.pose(rec,t)
                T=poses.fk(q,root)
                r=eval_pose(T)
                r.update(plane=plane,elev=a,side=side,t=t)
                results.append(r)
                print(plane,a,side,t,report(r),'shirt gap',round(r['locks'][side]['shirt']['distance_BU'],7),round(r['shirt']['distance_BU'],7),flush=True)
    (HERE/'single-raise.json').write_text(json.dumps(results,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':run()
