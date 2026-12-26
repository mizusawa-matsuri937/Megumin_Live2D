"""Actual left rod cross sections normal to its axis, from complete N01 hand and G02."""
from sections import *
from grip_check import check
def prepare_rod():
    report=json.loads((HERE/'rod_L.json').read_text())
    c,u,r,_=rod('L')
    lateral=frame('L')[0][:,0].copy();lateral-=u*(lateral@u);lateral/=np.linalg.norm(lateral)
    up=np.cross(u,lateral)
    T=np.stack((u,lateral,up),axis=1)
    curves={}
    for part in ['hand','glove']:
        m=part+'L'
        v=(points(part,'L','key_rod')-c)@T
        f=get(m,'f'); ids=get(m,'faces')
        for tag in ('pinky','middle','thumb'):
            if part=='hand':
                face=report[part]['rod']['regions'][tag]['original_triangle']
                ix=np.flatnonzero(ids==face)[0]
                curves[tag+'_origin']=np.mean(v[f[ix],0])
            curves[tag+'_'+part]=cut(v,f,curves[tag+'_origin'])
        del v,f,ids
    np.savez_compressed(HERE/'rod_section.npz',**curves)
    rs=check(points('hand','R','key_rod'),np.eye(4),'R',points('glove','R','key_rod'))
    (HERE/'rod_R.json').write_text(json.dumps(rs,indent=2)+'\n')
if __name__=='__main__':prepare_rod()
def direct_candidate():
    rs=check(points('hand','L','rod'),np.eye(4),'L',points('glove','L','rod'))
    (HERE/'rod_FK_trial.json').write_text(json.dumps(rs,indent=2)+'\n')
if __name__=='__main__':direct_candidate()
