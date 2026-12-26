"""Check constrained-gravity force balance, projected clearance gradients and static reserves."""
from solve import *
def inspect(r,meta):
    beta=np.array(meta['angles_rad'])
    r.update(beta)
    jac,b=r.contacts()
    active=b>-.00003
    lam=np.zeros(len(b))
    lam[active]=np.linalg.lstsq(jac[active].T,r.grad,rcond=None)[0]
    force=jac.T@lam
    dr=np.max(np.abs(force-r.grad))/np.max(np.abs(r.grad))
    p=r.q0.copy();tip=np.argmin(r.v[:,2])
    x=r.shape(r.v)[tip]
    total_weight=float(np.sum((r.station[1:,3]+r.station[:-1,3])*.5/r.station[:,3].max()*(-r.z)))
    reactions=[{'body_index':int(r.gid[int(row[6])]),'x':float(value),'z':float(row[4]*value),
                'XYZ_BU':(row[1:4]/1000).tolist(),'shell_px_2560':float(row[0]*2.56/1.227)} for row,value in zip(r.con[active],lam[active])]
    anchor=[-sum(i['x'] for i in reactions),total_weight-sum(i['z'] for i in reactions)]
    flex=max(abs(np.diff(r.theta)/r.ds))
    gradients=[]
    # Evaluate 5 independent unit-coefficient perturbations. For every case check the
    # potential and all active-contact gradients directly on actual mesh envelopes.
    for delta in np.r_[np.eye(len(beta))[[0,4,10,14]],np.sin(np.arange(len(beta)))[None,:]]:
        target=np.r_[r.grad@delta,jac[active]@delta]
        records=[]
        for h in [1e-8,-1e-8]:
            r.update(beta+h*delta)
            j,slack=r.contacts()
            records.append(np.r_[r.grav+r.bend,-slack[active]])
        finite=(records[0]-records[1])/(2.e-8)
        rel=(finite-target)/np.maximum(1,np.abs(target))
        gradients.append(dict(analytic=target.tolist(),measured=finite.tolist(),scaled_error=rel.tolist()))
        r.update(beta)
    answer=dict(dual_positive=bool(np.all(lam[active]>=0)),max_penetration_BU=float(max(b.max(),0)/1.e3),
                active_contacts=reactions,vertex_at_original_tip_BU=(.001*x).tolist(),
                total_weight=total_weight,fraction_supported_by_garment=sum(i['z'] for i in reactions)/total_weight,
                anchor_reaction_xz=anchor,force_residual_inf_relative=float(dr),maximum_turn_increment_per_BU=float(1.e3*flex),
                minimum_incremental_bending_radius_BU=float(.001/flex),finite_differences=gradients)
    return answer
def main():
    g,j,obj=garment()
    cloth=Mesh(1000*g,j)
    v,f,ids,m,l=get()
    solution=json.loads((ROOT/'solve.json').read_text())
    checks={}
    for sign,key in [(-1,'R'),(1,'L')]:
        a,b=compact(to_body(v)*1000,f[(l[f]==sign).all(1)])
        r=Rod(a,b,cloth,obj,key,31.,margin=.25)
        checks[key]=inspect(r,solution[key])
        c=checks[key];print(key, c['fraction_supported_by_garment'],c['force_residual_inf_relative'],
              c['minimum_incremental_bending_radius_BU'],np.abs([g['scaled_error'] for g in c['finite_differences']]).max())
    (ROOT/'balance.json').write_text(json.dumps(checks,indent=2)+'\n')
if __name__=='__main__':main()
