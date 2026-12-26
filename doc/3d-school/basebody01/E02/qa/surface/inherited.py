"""Backtrace the flagged E02 folds to the E01 H02-S input, without opening a .blend or master.npz."""
from pathlib import Path
import json
import hashlib
import struct
import zipfile
import numpy as np

HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
O=E.parent/'E01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def selected(path, name, ids, expected_hash=None):
    # Seek only the affected rows of the uncompressed array. When checking a
    # source digest the rest of the member is streamed in 1 MiB chunks.
    with zipfile.ZipFile(path) as archive:
        entry=archive.getinfo(name+'.npy')
        assert entry.compress_type==zipfile.ZIP_STORED
    with path.open('rb') as fp:
        fp.seek(entry.header_offset+26)
        a,b=struct.unpack('<HH',fp.read(4))
        fp.seek(a+b,1)
        version=np.lib.format.read_magic(fp)
        assert version==(1,0)
        shape,fortran,dtype=np.lib.format.read_array_header_1_0(fp)
        assert len(shape)==2 and shape[1]==3 and not fortran
        pos=fp.tell()
        size=dtype.itemsize*shape[1]
        if expected_hash:
            rem=shape[0]*size
            h=hashlib.sha256()
            while rem:
                chunk=fp.read(min(rem,1<<20))
                assert chunk
                h.update(chunk);rem-=len(chunk)
            assert h.hexdigest()==expected_hash
        out=np.empty((np.size(ids),3),dtype=dtype)
        for at,key in enumerate(np.ravel(ids)):
            assert 0<=int(key)<shape[0]
            fp.seek(pos+int(key)*size)
            out[at]=np.frombuffer(fp.read(size),dtype=dtype)
        return out.reshape(np.shape(ids)+(3,))


def screen(points,cam):
    z=np.asarray(points).reshape(-1,3)
    inv=np.linalg.inv(cam['m'])
    q=(z@inv[:3,:3].T+inv[:3,3])[:,:2]
    k=max(cam['w'],cam['h'])/cam['scale']
    xy=q*np.array([k,-k])+[cam['w']/2,cam['h']/2]
    return {'min_xy':xy.min(0).tolist(),'max_xy':xy.max(0).tolist(),'span':np.ptp(xy,axis=0).tolist()}


def measure(x):
    u=x[:,1]-x[:,0]
    w=x[:,2]-x[:,0]
    normal=np.cross(u,w)
    d=np.linalg.norm(normal,axis=1)
    cosine=normal[0]@normal[1]/np.prod(d)
    return float(np.degrees(np.arccos(np.clip(cosine,-1,1)))),(d*.5).tolist()


def main():
    report=read(HERE/'report.json')
    merge=read(E/'records/merge.json')
    assert report['vertex_sha256']==merge['sha256']['V'] and report['face_sha256']==merge['sha256']['F']
    re=read(E/'records/source.json')
    models=read(O/'records/model.json')
    assert re['source']==models['sha256']
    refs=read(O/'records/hand.json')['inputs']
    shots=read(O/'records/shots.json')
    plane=read(O/'research/wrist/remeasured.json')
    indices=report['locations']['fold_over_150']
    assert len(indices)==report['dihedral_over_150']==6
    summary={'source':re['source'],'E02_vertex_sha256':report['vertex_sha256'],
             'E02_face_sha256':report['face_sha256'],'sides':{}}
    for side in 'LR':
        start,end=merge['spans']['hand'+side]['f']
        rows=[x for x in indices if start<=min(x['faces']) and max(x['faces'])<end]
        assert len(rows)==3
        all_ids=np.array([x['faces']for x in rows])
        with np.load(E/f'research/wrist/join_{side}.npz') as z:
            keep=z['hand_keep']
            assert len(keep)==end-start
            old_faces=keep[all_ids-start]
        source=E/f'work/Hand.{side}.npz'
        old_ids=selected(source,'f',old_faces,refs[side]['HF'])
        world=selected(source,'v',old_ids,refs[side]['H'])
        old_raw=O/'work/hand.npz'
        raw_faces=selected(old_raw,'HF',old_faces)[:,:,refs[side]['winding']]
        local=selected(old_raw,'H',raw_faces).astype(np.float64)
        with np.load(old_raw)as a:mat=a[side]
        expected=(local@mat[:3,:3].T+mat[:3,3]).astype(np.float32)
        assert np.array_equal(expected,world)
        world=world.astype(np.float64)
        shift=np.array(plane[side]['plane_origin'])
        normal=np.array(plane[side]['axes_columns'])[:,2]
        reference=read(E/'research/wrist/cuts.json')['selected']
        details=[]
        for j,row in enumerate(rows):
            edge=np.intersect1d(*old_ids[j])
            assert len(edge)==2
            locs=np.where(np.isin(old_ids[j,0],edge))[0]
            edge_xyz=world[j,0,locs]
            origin=edge_xyz.mean(0)
            midpoint=local[j,0,locs].mean(0)
            angle,areas=measure(world[j])
            assert np.allclose(origin,row['xyz_BU'],atol=1e-14,rtol=0.)
            assert abs(angle-row['value'])<1.e-9
            heights=[]
            for k in range(2):
                a,b,c=world[j,k]
                n=np.cross(b-a,c-a)
                tip=world[j,1-k,~np.isin(old_ids[j,1-k],edge)][0]
                heights.append(float((tip-a)@n/np.linalg.norm(n)))
            assert min(heights)>0
            order=[int(np.flatnonzero(ids==edge[0])[0]-np.flatnonzero(ids==edge[1])[0])%3 for ids in old_ids[j]]
            assert sorted(order)==[1,2]
            # Check that the reported E02 corner order also retains the same directed incidence.
            pair=np.array(row['vertex_ids'])
            assert np.array_equal(old_ids[j,0,:,None]==old_ids[j,1,None,:],pair[0,:,None]==pair[1,None,:])
            details.append(dict(faces_E02=row['faces'],faces_E01=old_faces[j].tolist(),
                                vertices_E01=edge.tolist(),world_midpoint_BU=origin.tolist(),
                                H02S_local_midpoint=midpoint.tolist(),dihedral_deg=angle,
                                edge_length_BU=float(np.linalg.norm(edge_xyz[1]-edge_xyz[0])),
                                incident_areas_BU2=areas,opposite_winding=True,
                                opposite_tip_signed_heights_BU=heights,
                                d_from_forearm_BU=float(-(origin-shift)@normal),
                                min_axial_gap_to_wrist_BU=float(-(origin-shift)@normal-reference['d_max']*.001)))
        summary['sides'][side]=dict(source_positions_and_faces_sha256_match=True,
                source_hand_transform_bit_exact=True,raw_face_permutation=refs[side]['winding'],
                points=details,front_footprint_px=screen(world,shots['front']))
        if side=='L':
            summary['sides'][side]['handL_footprint_px']=screen(world,shots['handL'])
            summary['sides'][side]['palmL_footprint_px']=screen(world,shots['palmL'])
    (HERE/'inherited.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for k,s in summary['sides'].items():
        for row in s['points']:
            print(k,row)
        print(k,{key:v for key,v in s.items() if 'footprint' in key})


if __name__=='__main__':
    main()
