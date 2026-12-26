"""Check local N01 foot, ankle and gear candidates; no Blender I/O."""
import itertools, resource, time, sys
import numpy as np
from fixtures import *
import feet

def geom_stats(d,angles,method):
    p=d.v.astype(float);q=d.q.astype(float);f=d.f
    p0,p1,p2=p[f].transpose(1,0,2)
    q0,q1,q2=q[f].transpose(1,0,2)
    norm=lambda x:np.linalg.norm(x,axis=1)
    n0=np.cross(p1-p0,p2-p0);n1=np.cross(q1-q0,q2-q0)
    A=norm(n0);B=norm(n1)
    r=np.exp(.5j*np.deg2rad(np.r_[0,np.cumsum(np.array(angles))]))
    u=d.w[f].mean(1)@(r if method=='DQ' else r*r)
    rot=u/np.conj(u) if method=='DQ' else u/abs(u)
    local=n0.copy()
    ref=(n0[:,0]+1j*n0[:,2])*rot
    local[:,0]=ref.real; local[:,2]=ref.imag
    dot=np.einsum('ij,ij->i',local,n1)/(A*np.maximum(1.e-30,B))
    stretch=np.concatenate((norm(q1-q0)/norm(p1-p0),norm(q2-q1)/norm(p2-p1),norm(q0-q2)/norm(p0-p2)))
    cap=np.array([.0185,p[:,1].mean(),.15])
    vol=lambda n,pos:np.einsum('ij,ij->',n,pos-cap)/6
    before=vol(n0,p0)
    after=vol(n1,q0)
    return dict(edge_ratio_min_p01_median_p99_max=np.quantile(stretch,[0,.01,.5,.99,1]),
        min_area_ratio=(B/A).min(),max_area_ratio=(B/A).max(),collapsed_faces=int((B<=2.e-15).sum()),
        local_reversal=int((dot<=0).sum()),worst_face=int(d.faces[dot.argmin()]),
        worst_normal_angle_deg=np.rad2deg(np.arccos(np.clip(dot.min(),-1,1))),
        volume_ratio_fixed_cap=after/before, volume_rest_BU3=before)

def pair_tests(parts,Mesh,full=True):
    meshes={k:Mesh(d.q,d.f) for k,d in parts.items()}
    contacts={};gaps={}
    for k,l in itertools.combinations(parts.keys(),2):
        gap=(k=='Skin' or (k=='Sock' and l=='Last'))
        r=meshes[k].check(meshes[l],overlap_only=not gap)
        if r['contacts']: contacts[k+'-'+l]=r
        if gap: gaps[k+'-'+l]=[r['distance_BU'],int(parts[k].faces[r['face_ids'][0]]),int(parts[l].faces[r['face_ids'][1]])]
    for k,m in meshes.items():
        if full or k in ['Skin','Sock','Last']:
            r=m.check(m,ignore_shared=True,overlap_only=True)
            if r['contacts']:contacts[k+'-self']=r
    return dict(contacts=contacts,gaps_and_face_ids=gaps,pairs=36,self=len(meshes) if full else 3)

def check(part,Mesh,angles,method):
    a=time.perf_counter()
    pose(part,angles,method)
    ms=(time.perf_counter()-a)*1.e3
    cells=pair_tests(part,Mesh)
    cells.update(angles=angles,ms=ms,bare=support(part['Skin'],'bare'),
        shod=support(part['Last'],'shod'),skin=geom_stats(part['Skin'],angles,method),
        shoe=geom_stats(part['Last'],angles,method))
    return cells

def samples():
    targets=[('up', (18,0,0)), ('down',(-22,0,0)), ('tip',(-16,12,4)),
             ('heel',(-24,18,6)), ('toe_curl',(0,0,-12)), ('toe_lift',(0,0,15)),
             ('ball',(0,10,0)), ('front_heel',(8,0,0)), ('stress_up',(28,0,0)),
             ('stress_down',(-34,0,0))]
    return [("start",(0,0,0))]+[(k+"_"+str(fr),tuple(fr*.01*i for i in a)) for k,a in targets for fr in [50,100]]+[("return",(0,0,0))]

def main():
    Mesh=bvh()
    for side in "LR":
        parts=items(side)
        record=dict(source='E03/work/feet.npz and shoe'+side+'[0-7]{,_eval}.npz',
            xyz_sha256=sig(parts['Skin'].v),triangles_sha256=sig(parts['Skin'].f),
            global_vertices_sha256=sig(parts['Skin'].ids),global_triangles_sha256=sig(parts['Skin'].faces),
            shoe_sha256={k:d.checks for k,d in parts.items() if k!='Skin'})
        for version,method in [('A','DQ'),('B','DQ'),('B','LBS')]:
            bind(parts,version)
            group=version+'_'+method
            rows=record[group]={}
            for name,angles in samples():
                if group!='B_DQ' and name not in ('up_100','down_100','tip_100','heel_100','toe_curl_100','toe_lift_100','ball_100'):
                    continue
                cell=rows[name]=check(parts,Mesh,angles,method)
                z=cell['skin'];g=cell['gaps_and_face_ids'];c=cell['contacts']
                print(side,group,name,'coll',[(k,v['contacts']) for k,v in c.items()],
                      'min gap',round(min(a[0] for a in g.values()),7),'inv',z['local_reversal'],
                      'min/max',np.round(z['edge_ratio_min_p01_median_p99_max'][[0,4]],3),
                      'vol',round(z['volume_ratio_fixed_cap'],4),
                      'shoe inv',cell['shoe']['local_reversal'],flush=True)
            record['process_maxrss_bytes_macos']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            dump('candidate_'+side+'.json',record)

if __name__=='__main__':
    main()
