"""Compensation margin sensitivity, paired on the same shoulder posture."""
from integrated import *
def estimate(k,lab,extra):
    rec=next(d for d in POSES if d['id']==k)
    st=STATES[str(rec['frames'][lab])]
    T=fk(st)
    m=T['head']
    u=T['upper_chest']
    bs=mesh_class()(*deform('shirt',T))
    side='L'
    s=np.array([.032,.082,.877])
    delta=u[:3,:3].T@(transform(T['upper_arm.L'],s)-u[:3,3])-s
    lift=np.clip(425*delta[2]+555*delta[0],0.,25.)
    h=neck.hair_angles(m,T['upper_arm.L'],T['upper_arm.R'],u)
    h['hair.L'][1]-=(extra-.18)*max(0,lift-5.)
    h['hair_tip.L'][1]+=.72*(extra-.18)*max(0,lift-5.)
    v,f,mat=bent(side,m,h)
    tree=mesh_class()(v,f)
    gap=tree.check(bs)
    sc=lock_check(side,m,h,static()[0])
    return dict(name=k,step=lab,offset=extra,base_deg=lift,gap_BU=gap['distance_BU'],shirt_contacts=gap['contacts'],skull_contacts=sc['contacts'])
if __name__=='__main__':
    out=[]
    for k in ['P05','P08','Sside145','Sfront145']:
        for lab in ['quarter','mid','late','target']:
            r=[estimate(k,lab,f)for f in [0.,.18,.32]]
            print(k,lab,round(r[0]['base_deg'],2),[(round(x['gap_BU']*1000,4),x['shirt_contacts'],x['skull_contacts']) for x in r],flush=True)
            out.extend(r)
    (HERE/'margin.json').write_text(json.dumps(out,indent=1)+'\n')
