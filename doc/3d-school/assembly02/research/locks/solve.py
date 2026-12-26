"""Static equilibrium with fixed guide segment lengths. See README.md for conventions."""
from rod import *
import hashlib
def stats(B,q):
    E,g,H=B.energy(q);c,R=B.F(q);D=np.diff(c,axis=0)
    m=np.diff(B.rest,axis=0);t=D/B.ds[:,None]
    ang=np.degrees(np.arccos(np.clip(np.sum(t[1:]*t[:-1],axis=1),-1.,1.)))
    turn=(B.bs@q.reshape(-1,2))
    sk=np.linalg.norm(np.diff(turn,axis=0),axis=1)/B.ds
    gravity=B.load@(D[:,2]-m[:,2])
    return dict(gravity_acceleration_m_s2=GRAVITY,EI_over_Mg_BU2=(B.B*1.e-6).tolist(),
      rest_length_BU=float(B.arc[-1]*1e-3),length_BU=float(np.linalg.norm(D,axis=1).sum()*1e-3),
      max_relative_segment_strain=float(abs(np.linalg.norm(D,axis=1)/B.ds-1.).max()),
      max_turn_deg=float(ang.max()),max_turn_at=int(ang.argmax()+1),max_curvature_change_per_BU=float(sk.max()*1000.),
      potential_per_weight_BU=float(gravity*.001),bend_energy_per_weight_BU=float((E-gravity)*.001),
      gravity_direction=[0.,0.,-1.],support_skin_BU=.00030,
      solver_length_units_per_BU=1000.,q_rad=q.reshape(-1,2).tolist(),centres_BU=(c*.001).tolist(),source_centre_BU=(B.rest*.001).tolist(),
      orientation_frames=R.tolist(),mass_fraction=B.mass.tolist())
def run():
    v,f,ids,m,l=get()
    q0={}
    for side,letter in [(-1,'R'),(1,'L')]:
        q,B=solve(v,f,l,side,iterations=16)
        q0[letter]=q.reshape(K,2).tolist()
    (ROOT/'start.json').write_text(json.dumps(q0,indent=1)+'\n')
if __name__=='__main__':run()
