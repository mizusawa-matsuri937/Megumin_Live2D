from world import *
from ground import clearance
def simulate():
    from scipy.spatial.transform import Rotation
    rows=json.loads((P/'records/poses.json').read_text())
    current=json.loads((P/'records/states.json').read_text())
    p=items('L');bind(p)
    out={}
    for rec in rows:
        v=rec.get('legs')
        if not isinstance(v,dict):continue
        if rec['id'].startswith('Lout'):continue
        print(rec['id'],end=' ')
        phases={}
        for step,t in [('quarter',.25),('mid',.5),('late',.75),('target',1.)]:
            side,x=clearance(v,t)
            state=current[str(rec['frames'][step])].copy()
            state['q']=dict(state['q'])
            h,k=x.get('hip',0.),x.get('knee',0.)
            h0=x['foot']
            state['q'].update({bone+'.'+side:Rotation.from_rotvec([0,a,0],degrees=True).as_quat(scalar_first=True)
                    for bone,a in [('thigh',-h),('shin',k),('foot',h-k-h0)]})
            tt=fk(state)
            z=[]
            for kind,base in [('Skin',.018),('Last',0.)]:
                d=p[kind]
                z.append(float(coordinates(d,side,tt)[:,2].min()-base))
            phases[step]=dict(pose=x,min_bare_shod=z)
            print(*np.round(z,6),end='; ')
        print()
        out[rec['id']]=phases
    dump('correction_tests.json',out)
if __name__=='__main__':simulate()
