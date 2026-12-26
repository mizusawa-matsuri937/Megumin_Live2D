"""Measure fitted forearms in the original C01 oblique section planes, without modifying either mesh."""
import json
import numpy as np
import fit

HERE=fit.HERE
def inside(points,q):
    a,b=q[:-1],q[1:]
    below=a[:,1]
    above=b[:,1]
    inv=np.divide(b[:,0]-a[:,0],above-below,out=np.zeros(len(a)),where=(above!=below))
    for x,y in points:
        ray=((below>y)!=(above>y))&(x<a[:,0]+(y-below)*inv)
        if not bool(ray.sum()%2):return False
    return True

def measure():
    data=json.loads((HERE/'placement.json').read_text())
    hand,faces,translation=fit.read_h()
    palm,tri,_=fit.h.weld(hand,faces)
    mapped=fit.c.read()
    result={'units':'C01 Blender units, s on original C01 axis from distal middle tip toward wrist',
            'source_sha256':fit.shape['output_sha256'],'c01_sha256':fit.h.sha(fit.MASTER),
            'source_node_translation_gltf':translation,
            'source_coordinate_conversion':'glTF position + translation, then Blender XYZ = X, -Z, Y. Apply placement matrix once.',
            'caveat':'Point-to-segment distances in discrete cross sections only. C01 original cavity, pre-extension. No dynamic collision test.'}
    for key,sign in [('R',-1),('L',1)]:
        xyz,f,col,o,A=fit.c.prepare(mapped,sign)
        old=fit.c.sectioner(xyz*.001,f)
        M=np.array(data[key]['matrix'])
        linear=M[:3,:3]
        k=data[key]['scale']
        assert np.allclose(linear.T@linear,k*k*np.eye(3),atol=1e-11,rtol=0)
        assert np.sign(np.linalg.det(linear))==-sign
        q=(palm@linear.T+M[:3,3]-.001*o)@A
        assert np.allclose(np.ptp(palm[:,2])*k*fit.orig['arm']['wrist']['s'],fit.SW)
        new=fit.h.make_sectioner(q,tri)
        record={'origin':o/1000,'axis':A[:,2],'axis_side_toward_little':A[:,0],'axis_dorsal':A[:,1],
                'min_s':q[:,2].min(),'max_s':q[:,2].max(),'samples':{}}
        for s in [.0925,.105,.110,.115,.120,.125,.128,.129,.130,.140,.147,.149,.150]:
            cc=sorted(old(s),key=fit.h.area)
            rings,count_open=new(s)
            assert count_open==0
            out={'s':s,'new_closed_sections':len(rings)}
            record['samples'][str(s)]=out
            if not rings:continue
            # A slanted cap may intersect a plane in multiple small pieces. Report
            # every area and restrict the single-loop test to unambiguous shaft cuts.
            out['ring_areas_BU2']=sorted([float(fit.h.area(w)) for w in rings],reverse=True)
            if s<=.140:assert len(rings)==1
            r=max(rings,key=fit.h.area)
            m=fit.center(r)
            out.update(width_depth=np.ptp(r,0),center_world=o/1000+A@np.r_[m,s])
            if .104<s<=.130:
                assert len(cc)==3 and inside(r[:-1],cc[1])
                out.update(gap_to_original_sleeve=fit.h.gap(cc[1],r),
                           center_shift_from_old_wrist=np.linalg.norm(m-fit.center(cc[0])))
        result[key]=record
    return fit.clean(result)
if __name__=='__main__':
    result=measure()
    filename=HERE/'clearance.json'
    if filename.exists():assert result==json.loads(filename.read_text())
    else:filename.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    for key in ['R','L']:
        print(key,result[key]['min_s'],result[key]['max_s'])

