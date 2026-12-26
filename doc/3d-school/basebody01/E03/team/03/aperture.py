"""Projection closure in the moving head frame, plus a conservative chin-region distance."""
from head import *

def main():
    skull,xyz,f,fi=static()
    v,body=fixture('body')
    rigid=neck.weights(v)['head']==1.
    fixed=body[rigid[body].all(1)]
    assert (rigid==(v[:,2]>=.956)).all()
    coverage=hc._ear_window([(xyz,f),(v,fixed)])
    # Only the head-rigid core is needed to cover the historical aperture.
    # A superset of those triangles cannot open a hole in that projection.
    x,y,z=xyz.T
    region=(x>.075)&(abs(y)<.035)&(z<.981)
    jaw=f[region[f].all(1)]
    M=mesh_class()
    j=M(xyz,jaw)
    areas=dict(fixed_vertices=int(rigid.sum()),fixed_triangles=len(fixed),coverage=coverage,
               jaw_triangles=len(jaw),head_frame='x > .075, |y| < .035, z < .981 BU, all triangle corners, long locks excluded',gaps={})
    study=json.loads((HERE/'head-trials.json').read_text())
    for k,t in study['poses'].items():
        m=matrices(t['angles'])
        b=obstacle('shirt',m)
        b.pose(np.linalg.inv(m[-1]))
        r=j.check(b)
        r['original_head_triangle']=int(fi[region[f].all(1)][r['face_ids'][0]])
        areas['gaps'][k]=r
    print('ear',coverage['failed_slices'],'rigid',int(rigid.sum()),len(fixed),'jaw',len(jaw),'minimum',min((d['distance_BU'],k) for k,d in areas['gaps'].items()))
    (HERE/'aperture.json').write_text(json.dumps(areas,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':main()
