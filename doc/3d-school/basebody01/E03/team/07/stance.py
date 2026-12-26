"""Offline E03 support measurements from the actual exported quaternion states."""
import hashlib,json
import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from test_spine import P,rig,W,qmul,blend,save
import balance
sys.path.insert(0,str(P.parent/'09'))
import feet,fixtures
from scipy.spatial import ConvexHull
records=P.parents[1]/'records'
STEPS=('start','quarter','mid','late','target','return')
PRIMARY=.00001
ENVELOPE=.00025

def solve(data):
    out={}
    for k,b in rig.items():
        q=np.asarray(data['q'].get(k,[1.,0.,0.,0.]))
        pivot=np.array(b['head'])
        m=np.eye(4)
        m[:3,:3]=Rotation.from_quat(np.roll(q,-1)).as_matrix()
        m[:3,3]=pivot-m[:3,:3]@pivot
        if k=='root':
            m[:3,3]+=np.asarray(data['root'])
        if b['parent']:
            m=out[b['parent']]@m
        out[k]=m
    return out


def sole_points():
    out={}
    foot=np.load(W/'feet.npz')['v'].astype(float)
    for side,sign in [('L',1),('R',-1)]:
        bare=foot[foot[:,1]*sign>0.]
        last=fixtures.items(side)['Last']
        shoe=last.v.astype(float)
        for k,v in [('bare',bare),('shod',shoe)]:
            w=feet.weights(v,side)
            weight=np.column_stack(list(w.values())) if k=='bare' else fixtures.transfer(
                last,feet._field(last.control.v.astype(float)))
            out[k,side]=v,list(w),weight
    return out


def evaluate(mats,part):
    v,bones,w=part
    m=np.stack([mats[k] for k in bones])
    # Take a fast exact-rigid path only when all four transforms are identical.
    if abs(m[0]-m).max()<1e-12:
        return v@m[0,:3,:3].T+m[0,:3,3]
    q=Rotation.from_matrix(m[:,:3,:3]).as_quat()
    q[(q@q[0])<0.]*=-1.
    d=qmul(np.column_stack((m[:,:3,3],np.zeros(len(q)))),q)*.5
    r,t=blend(w,(None,None,q,d),'C')
    return np.einsum('ijk,ik->ij',r,v)+t


def report(data,parts):
    mats=solve(data)
    out={'id':data['id'],'step':data['step'],'t':data['t'],'xyz_BU':balance.estimate(mats)}
    for k,floor in feet.FLOOR.items():
        p={s:evaluate(mats,parts[k,s]) for s in 'LR'}
        cloud=np.vstack(list(p.values()))
        z0=cloud[:,2].min()
        s=np.array([p[side][:,2].min()-floor for side in 'LR'])
        delta=z0-floor
        info=out[k]={'minZ_minus_floor_LR':s,'floor_offset_BU':delta}
        for label,base,tol in [('floor',floor,PRIMARY),('minimum',z0,PRIMARY),('tangent',z0,ENVELOPE)]:
            q=cloud[abs(cloud[:,2]-base)<=tol]
            hull=q[ConvexHull(q[:,:2]).vertices] if len(q)>100 else q
            test=balance.assess(mats,hull)
            info[label]=dict(count=len(q),margin_BU=test['margin_BU'],
                sensitivity_BU={i:e['margin_BU'] for i,e in test['sensitivity_head_pct'].items()})
            if label=='minimum':
                info[label]['xy']=test['hull_xy_BU']
        info['drift_of_current_lowest_material_point_LR']=[
            float(np.linalg.norm((p[side]-parts[k,side][0])[p[side][:,2].argmin(),:2])) for side in 'LR']
    return out


def run():
    original='--base' in sys.argv
    states=(P/'base_states.json' if original else records/'states.json').read_bytes()
    data=json.loads(states)
    trans={} if original else json.loads((records/'transforms.json').read_text())
    parts=sole_points()
    result={'source':hashlib.sha256(states).hexdigest(),'model':balance.MODEL,
            'modes':feet.FLOOR,'primary_BU':PRIMARY,'sensitivity_band_BU':ENVELOPE,
            'body':'N01 foot extract, DQ numerical deformation',
            'shoe':'N01 shoe L3 and R3 evaluated mesh, bilinear group transfer from control vertices before DQ numerical deformation',
            'support':'floor relative to original datum, minimum relative to the current global minimum, tangent for support-band sensitivity only. Contacts are a geometric model, not a pressure measurement.',
            'poses':{},'max_fk_error':0.}
    for i in range(20):
        state=data[str(i+1)]
        tag=state['id']
        assert data[str(101+i*6+4)]==state
        mats=solve(state)
        if not original: result['max_fk_error']=max(result['max_fk_error'],max(
            np.max(abs(mats[k]-np.array(v))) for k,v in trans[tag].items()))
        seq=result['poses'][tag]=[report(data[str(101+i*6+j)],parts) for j in range(6)]
        q=seq[4]
        def fmt(m):
            return None if m is None else round(m*1000,2)
        print(tag, np.round(np.array(q['xyz_BU']),5),
               *[[fmt(e) for e in q[k]['minZ_minus_floor_LR']]+[fmt(q[k][n]['margin_BU'])for n in ['floor','minimum','tangent']]for k in ['bare','shod']])
    if original: result['max_fk_error']=None
    save('stance_before.json' if original else 'stance.json',result)


if __name__=='__main__':
    run()
