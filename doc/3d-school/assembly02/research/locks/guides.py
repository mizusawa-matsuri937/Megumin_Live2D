"""Export the relaxed section frames, incident vertices and support-load record for candidate 2."""
from rod import *
import hashlib
def force_result(d):
    last=d['iterations'][-1]
    active=[p for p in last['support'] if p['reaction_over_weight']>1.e-7]
    w=np.array([p['reaction_over_weight'] for p in active])
    f=w[:,None]*np.array([p['normal'] for p in active])
    r=np.array([p['position_BU'] for p in active]);origin=np.array(d['centres_BU'][0])
    centres=np.array(d['centres_BU']);rest=np.array(d['source_centre_BU']);m=np.array(d['mass_fraction'])
    centre=np.average(.5*(centres[1:]+centres[:-1]),axis=0,weights=m)
    before=np.average(.5*(rest[1:]+rest[:-1]),axis=0,weights=m)
    up=np.array([0.,0.,1.])
    G=-GRAVITY*up
    root=up-f.sum(0)
    torque=-(np.cross(r-origin,f).sum(0)+np.cross(centre-origin,-up))
    u0=-G@before;u=-G@centre
    assert abs((u-u0)/GRAVITY-d['potential_per_weight_BU'])<1.e-12
    by_group={}
    for i,s in [(1,'shirt'),(11,'shawl')]:
        mask=np.array([p['piece']==i for p in active])
        by_group[s]=dict(active=int(mask.sum()),reaction_per_Mg=f[mask].sum(0).tolist(),
                     vertical_support_fraction=float(f[mask,2].sum()))
    return dict(total_normal_load_per_Mg=w.sum(),normal_support_force_per_Mg=f.sum(0).tolist(),
        vertical_support_fraction=float(f[:,2].sum()),normal_contacts=by_group,
        root_force_from_balance_per_Mg=root.tolist(),root_torque_from_balance_per_Mg_BU=torque.tolist(),
        source_center_of_mass_BU=before.tolist(),assembled_center_of_mass_BU=centre.tolist(),
        gravity_m_s2=G.tolist(),gravitational_potential_change_per_mass_BU_m_per_s2=u-u0,
        bending_energy_per_Mg_BU=d['bend_energy_per_weight_BU'],
        gravity_potential_change_per_Mg_BU=d['potential_per_weight_BU'],
        generalized_gradient_residual=last['residual_fraction'],max_correction_rad=last['max_q_step'],
        tangent_change_between_guide_segments_max_deg=d['max_turn_deg'],
        mechanics_passes=len(d['iterations']),support_offset_BU=d['support_skin_BU'])
def main():
    d=json.loads((ROOT/'equilibrium.json').read_text())
    p=np.load(ROOT/'patch2.npz')
    v,f,ids,m,l=get()
    i=np.searchsorted(ids,p['ids'])
    assert np.array_equal(ids[i],p['ids'])
    v0=to_body(v[i]);v1=to_body((p['co'].astype('f8')@m[:3,:3].T+m[:3,3]))
    out=dict(ids=p['ids'],labels=p['labels'],interval=np.zeros(len(i),np.uint8),
             fraction=np.zeros(len(i),np.float32),offset_BU=np.zeros((len(i),3),np.float32),
             d02_to_body=M)
    audit={}
    for side,label in [(-1,'R'),(1,'L')]:
        r=d[label];c=np.array(r['centres_BU']);q=np.array(r['source_centre_BU'])
        Q=np.array(r['orientation_frames'])
        assert np.max(abs(np.linalg.det(Q)-1))<1.e-12
        assert np.max(abs(np.einsum('nji,njk->nik',Q,Q)-np.eye(3)))<1.e-12
        assert np.max(abs(Q[0]-np.eye(3)))<1.e-13
        out[label+'_rest']=q
        out[label+'_guide']=c
        out[label+'_frames']=Q
        out[label+'_mass']=np.array(r['mass_fraction'])
        out[label+'_segment_BU']=np.linalg.norm(np.diff(q,axis=0),axis=1)
        which=(p['labels']==side)
        s=np.clip((q[0,2]-v0[which,2])/(q[0,2]-q[-1,2])*N,0.,N)
        k=np.minimum(s.astype(int),N-1)
        t=(s-k)[:,None]
        off=v0[which]-(q[k]+t*(q[k+1]-q[k]))
        out['interval'][which]=k
        out['fraction'][which]=t.ravel()
        out['offset_BU'][which]=off
        t=out['fraction'][which,None].astype(float)
        off=out['offset_BU'][which].astype(float)
        w=(1-t)*(c[k]+matvec(Q[k],off))+t*(c[k+1]+matvec(Q[k+1],off))
        err=np.linalg.norm(w-v1[which],axis=1)
        assert err.max()<1.e-7
        audit[label]=dict(force_result(r),n=int(which.sum()),attachment_replay_BU_max=float(err.max()),
            attachment_replay_BU_rms=float(np.mean(err**2)**.5),centreline_length_BU=out[label+'_segment_BU'].sum())
    np.savez_compressed(ROOT/'guides2.npz',**out)
    audit['sha256']={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in ['patch2.npz','guides2.npz','equilibrium.json']}
    audit['stiffness']={'pitch_EI_per_Mg_BU2':PITCH_B*1.e-6,'roll_EI_per_Mg_BU2':ROLL_B*1.e-6,
           'scale':'0.15 + 0.85*(local mean cross-sectional area / mean area)^1.8'}
    audit['angles']='R = Rx(roll) Ry(-pitch), no independent axial twist control'
    audit['axis_order']='x forward, y character left, z up, D02 transformed by fit'
    audit['topology']='No skeleton, dynamic constraints or live collision system in this record'
    (ROOT/'loads2.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps(audit,indent=2))
if __name__=='__main__':main()

