"""Application test against original exported states. Consumes no Blender project."""
from stance import *
import support
from scipy.spatial import ConvexHull
def as_record(q,root,src):
    return dict(src,q={k:np.roll(v.as_quat(),1).tolist() for k,v in q.items()},root=root.tolist())
def test():
    parts=sole_points()
    states=(P/'base_states.json').read_bytes()
    data=json.loads(states)
    outputs={'source':hashlib.sha256(states).hexdigest(),'cases':{}}
    for n,r in data.items():
        if int(n)<101 or r['id'] not in ('P13','P15','P16','P09','Bcounter','Ffore','Flight') or not r['t']:
            continue
        q={k:Rotation.from_quat(np.roll(v,-1)) for k,v in r['q'].items()}
        root=np.array(r['root'])
        ref=solve(r)
        qt,rt=support.fix(q,root,r,r['t'])
        data2=as_record(qt,rt,r)
        mats=solve(data2)
        out=report(data2,parts)
        out['root']=rt
        out['ankle_frame_error']={s:np.max(abs(mats['foot.'+s]-(np.eye(4) if r['id']=='Bcounter' else ref['foot.'+s])))for s in 'LR'}
        outputs['cases'][n]=out
        def fmt(m):
            return None if m is None else round(float(m)*1000,3)
        print(r['id'],r['t'],np.round(out['xyz_BU'],4),
               *[[fmt(e) for e in out[k]['minZ_minus_floor_LR']]+[fmt(out[k][n]['margin_BU'])for n in ['floor','minimum','tangent']]for k in ['bare','shod']],flush=True)
    save('support_trial.json',outputs)
if __name__=='__main__':
    test()
