"""Independent local first-variation check for the selected 80-segment lock solution.
No solver routines imported. Finite differences on 28 controls, triangulated supports."""
from audit import *
ROOT=Q.parent/'locks'
P=C.c_void_p
D.nearest.argtypes=[P,P,P,C.c_int,P];D.nearest.restype=C.c_int

def find_face(p,v,f):
    p=np.array(p,dtype='d')
    v=np.ascontiguousarray(v,dtype='d')
    f=np.ascontiguousarray(f,dtype='i')
    near=np.zeros(3,'d')
    i=D.nearest(p.ctypes.data,v.ctypes.data,f.ctypes.data,len(f),near.ctypes.data)
    assert 0<=i<len(f)
    tri=v[f[i]]
    bc=np.linalg.lstsq((tri[:2]-tri[2]).T,near-tri[2],rcond=None)[0]
    w=np.r_[bc,1.-bc.sum()]
    assert w.min()>-1.e-6
    assert norm(w@tri-near)<1.e-8
    return f[i],w,float(norm(p-near))

def curve(t,q):
    """Hermite interpolation with zero endpoint derivative and central inner tangents."""
    q=np.vstack([np.zeros((1,2)),q])
    slopes=np.zeros_like(q)
    slopes[1:-1]=(q[2:]-q[:-2])/2
    u=t*(len(q)-1)
    i=np.clip(np.floor(u).astype(int),0,len(q)-2)
    a=(u-i)[:,None];b=1-a
    return ((1+2*a)*b*b*q[i]+(1+2*b)*a*a*q[i+1]+b*b*a*slopes[i]-b*a*a*slopes[i+1])

def rotate(v,q):
    x,y,z=v.T; p,h=q.T
    a=np.cos(p)*x-np.sin(p)*z
    b=np.cos(p)*z+np.sin(p)*x
    return np.stack([a,np.cos(h)*y-np.sin(h)*b,np.sin(h)*y+np.cos(h)*b],axis=1)

def derivative(f,q,eps):
    rows=[]
    for j in range(q.size):
        vec=np.zeros_like(q);vec.ravel()[j]=eps
        rows.append((f(q+vec)-f(q-vec))/(2*eps))
    return np.asarray(rows)

def solvecheck(mats,data,side,a,b,f,z,guides):
    rec=data[side]
    rest=np.array(rec['source_centre_BU']);q=np.array(rec['q_rad'])
    upper=np.linspace(.399,float(z.min()),81)
    raw=cut(a,b,f,z,upper[:-1])
    area=np.r_[[i['area']for i in raw],0.]
    centers=np.vstack([[i['center']for i in raw],a[z.argmin()]])
    for _ in range(3):
        area[1:-1]=(area[2:]+area[:-2]+2*area[1:-1])/4
        centers[1:-1]=(centers[2:]+centers[:-2]+2*centers[1:-1])/4
    assert norm(rest-centers).max()<1.e-8
    delta=np.diff(rest,axis=0)
    ds=norm(delta)
    s=np.r_[0,np.cumsum(ds)];s/=s[-1]
    mid=(s[1:]+s[:-1])/2
    section=(area[1:]+area[:-1])/2
    m=section*(-delta[:,2]);m/=m.sum()
    stiff=.15+.85*(section/area.mean())**1.8
    rigidity=stiff[:,None]*np.array(rec['EI_over_Mg_BU2'])/ds[:,None]
    def guide(q):
        angles=curve(s,q);step=rotate(delta,curve(mid,q))
        return np.cumsum(np.vstack([rest[0],step]),0),angles
    center,angles=guide(q)
    assert np.max(abs(center-np.array(rec['centres_BU'])))<1.e-10
    intervals=np.clip((rest[0,2]-a[:,2])*80./(rest[0,2]-rest[-1,2]),0,80)
    i=np.minimum(79,intervals.astype(int));t=(intervals-i)[:,None]
    off=a-((1-t)*rest[i]+t*rest[i+1])
    def sample(c,theta,vertices):
        k=i[vertices];u=t[vertices];r=off[vertices]
        return (1-u)*(c[k]+rotate(r,theta[k]))+u*(c[k+1]+rotate(r,theta[k+1]))
    workset=[]
    contacts=[]
    for d in rec['iterations'][-1]['support']:
        mu=float(d['reaction_over_weight'])
        assert mu>=-1.e-9
        if mu<1.e-8:continue
        n=np.array(d['normal']);p=np.array(d['position_BU'])
        j,w,error=find_face(p,b,f)
        y=p-d['distance_BU']*n
        _,_,other_error=find_face(y,*mats[d['piece']])
        assert error<2e-8 and other_error<2e-8
        workset.append((mu*n,j,w))
        contacts.append(dict(piece=CLOTH[d['piece']],normal=n.tolist(),load_over_Mg=mu,
            clearance_BU=d['distance_BU'],local_hair_triangle=j.tolist(),barycentric=w.tolist(),
            replay_to_hair_BU=error,replay_to_cloth_BU=other_error,material_point_BU=p.tolist()))
    def fields(q):
        c,theta=guide(q)
        dy=(c-rest)[:,2]
        gravity=m@((dy[:-1]+dy[1:])/2)
        bend=np.sum(rigidity*np.diff(theta,axis=0)**2)/2
        support=sum(F.dot(w@sample(c,theta,k))for F,k,w in workset)
        return np.array([gravity,bend,support])
    e=fields(q);J=derivative(fields,q,1.e-6);K=derivative(fields,q,5.e-7)
    elastic=J[:,0]+J[:,1];external=J[:,2]
    residual=norm(elastic-external)/norm(elastic)
    expected=rec['iterations'][-1]['residual_fraction']
    replay=sample(center,angles,np.arange(len(a)))
    errors=norm(replay-b)
    vertical=sum(F[2]for F,k,w in workset)
    raw=dict(n_controls=int(q.size),n_segments=len(delta),n_active_contacts=len(workset),
        rest_centroid_error_BU_max=float(norm(centers-rest).max()),
        mass_fraction_error_max=float(abs(m-np.array(rec['mass_fraction'])).max()),
        guide_length_ratio=float(arc(center)/arc(rest)),vertex_replay_BU_max=float(errors.max()),
        vertex_replay_BU_p95=float(np.quantile(errors,.95)),
        gravity_over_weight_BU=float(e[0]),bend_over_weight_BU=float(e[1]),
        gravity_energy_error_BU=float(abs(e[0]-rec['potential_per_weight_BU'])),
        bend_energy_error_BU=float(abs(e[1]-rec['bend_energy_per_weight_BU'])),
        vertical_cloth_support_fraction=float(vertical),implied_vertical_root_fraction=float(1.-vertical),
        norm_elastic_and_gravity_BU_rad=float(norm(elastic)),norm_support_BU_rad=float(norm(external)),
        residual_ratio=float(residual),reference_residual_ratio=expected,
        finite_difference_max_delta_BU_rad=float(abs(J-K).max()), support=contacts,
        virtual_derivatives_per_weight_BU_rad=['gravity','elastic','supports'],
        virtual_derivatives=J.tolist())
    print(side,'profile error',raw['rest_centroid_error_BU_max'],'mesh replay',errors.max(),'energy error',raw['gravity_energy_error_BU'],raw['bend_energy_error_BU'],'residual',residual,'reference',expected,'vertical',vertical)
    return raw

def main():
    patch=ROOT/'patch2.npz'
    data=json.loads((ROOT/'equilibrium.json').read_text())
    out={'patch_sha256':sha(patch),'equilibrium_sha256':sha(ROOT/'equilibrium.json'),'sides':{}}
    mats={}
    for k in [1,11]:
        d=np.load(W/f'body{k:02d}.npz');f=d['f']
        if k==1:f=f[d['mat']!=22]
        mats[k]=(d['v'].astype('d'),f.astype('i'))
    for side,a,b,f,z,_ in mesh_source(patch):
        out['sides'][side]=solvecheck(mats,data,side,a,b,f,z,None)
    (Q/'virtual_work.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
