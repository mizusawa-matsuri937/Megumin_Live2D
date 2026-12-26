"""Recheck actual vertex and face correspondence in the independently assembled body."""
import hashlib
from pathlib import Path
import json, sys
import numpy as np
R=Path(__file__).resolve().parent
E=R.parents[1]
sys.path.insert(0,str(E/'src'))
from wrist_join import W,OUT,E1,frame,keys,edges,dump,SHA


def main():
    meta=json.loads((E/'records/merge.json').read_text())
    master=np.load(W/'master.npz')
    v,f=master['V'],master['F']
    tint,region=master['tint'],master['region']
    cg=np.load(W/'cage.npz')
    spans=meta['spans']
    assert SHA(v)==meta['sha256']['V'] and SHA(f)==meta['sha256']['F']
    def scope(label,domain):
        return slice(*spans[label][domain])
    def original_to_merged(name,count):
        m=np.full(count,-1,'i4')
        m[master['v_'+name]]=np.arange(*spans[name]['v'])
        return m
    out=dict(vertices=len(v),faces=len(f),hash_v=SHA(v),hash_f=SHA(f),wrists={})
    map_b=original_to_merged('body',len(cg['v']))
    assert np.array_equal(v[scope('body','v')],cg['v'][master['v_body']])
    assert np.array_equal(f[scope('body','f')],map_b[cg['f'][master['body_keep']]])
    src=json.loads((E1/'records/hand.json').read_text())
    for side,zone in [('L',14),('R',24)]:
        label='wrist'+side
        hand='hand'+side
        j=np.load(OUT/f'join_{side}.npz')
        h=np.load(W/f'Hand.{side}.npz')
        hv,hf=h['v'],h['f']
        map_h=original_to_merged(hand,len(hv))
        map_w=np.arange(*spans[label]['v'],dtype='i4')
        imap=np.concatenate((map_b,map_h,map_w))
        assert np.array_equal(v[scope(hand,'v')],hv[master['v_'+hand]])
        assert np.array_equal(f[scope(hand,'f')],map_h[hf[j['hand_keep']]])
        assert np.array_equal(v[scope(label,'v')],j['bridge_v'])
        assert np.array_equal(f[scope(label,'f')],imap[j['bridge_f']])
        assert np.all(region[scope(label,'f')]==zone)
        assert np.array_equal(master[label+'_rings'],imap[j['ring_indices']])
        assert np.all(tint[master[label+'_rings']]==0)
        assert np.array_equal(tint[scope(hand,'v')],h['tint'][master['v_'+hand]])
        hkeep=j['hand_keep']
        uvbind=h['uv']
        assert src['inputs'][side]['H']==SHA(hv)
        assert src['inputs'][side]['HF']==SHA(hf)
        assert src['inputs'][side]['uv']==SHA(uvbind)
        kept_uv=uvbind[hkeep]
        # A continuous transition must use the very same point IDs, not two
        # equal-position rings connected only by coincident coordinates.
        idx=master[label+'_rings'];offsets=j['ring_offsets']
        edges_ok={}
        for source,ring in [('body',idx[offsets[0]:offsets[1]]),(hand,idx[offsets[-2]:])]:
            faces=f[scope(source,'f')]
            tag=np.zeros(len(v),bool);tag[ring]=True
            near=faces[tag[faces].sum(1)>=2]
            e=edges(near)
            target=np.stack((ring,np.roll(ring,-1)),axis=1)
            if source=='body':target=target[:,::-1]
            assert np.isin(keys(target,len(v)),keys(e,len(v))).all()
            ring_edge=edges(f[scope(label,'f')])
            assert np.isin(keys(target[:,::-1],len(v)),keys(ring_edge,len(v))).all()
            edges_ok[source]=len(ring)
        o,a=frame(side)
        # All moving points of H02-S lie farther distal than this joining band.
        d=hv@a[:,2]-o@a[:,2]
        assert np.all(map_h[d>.0676]>=0)
        assert np.max(d[map_h<0])<.0381
        out['wrists'][side]=dict(region=zone,vertices_matched=True,faces_matched=True,
                original_hand_hash=SHA(hv),source_uv_hash=SHA(uvbind),
                preserved_face_uv_reference_hash=SHA(kept_uv),original_uv_compared_to_E01=True,
                forearm_shared=edges_ok['body'],hand_shared=edges_ok[hand],
                shared_ring_tint_zero=True,band_vertices=len(map_w),
                max_removed_d_BU=d[map_h<0].max(),min_preserved_d_BU=d[map_h>=0].min(),
                retained_h02_vertices=int((map_h>=0).sum()),retained_h02_faces=len(hkeep))
    dump('master_check.json',out)
    print('shared indices, UV provenance and geometry checked',out['vertices'],out['faces'])


if __name__=='__main__':main()
