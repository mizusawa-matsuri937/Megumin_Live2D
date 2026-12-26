"""Independent comparison of E02 / approved R2 records and existing PNGs.
No model, archive, mesh array, or interactive application is opened.
"""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
I = HERE.parents[1]
B = I.parent
E = B/'E02'
F = B/'E02-F01'
R = F/'continuation'
sources = {}
R2 = '33f0779fa74a98ce8a5ffbf30a1133e49dcc9ab92e6e8f3c9dead0ce380f7e50'
E02 = '8ae6c065e8ac81a0be5eba8b9a99c7cc38d9032317ea87f4b381065bde7dfe69'

def read(path):
    assert path.suffix in ('.json','.jsonl','.png','.py')
    raw = path.read_bytes()
    sources[str(path.relative_to(B))] = hashlib.sha256(raw).hexdigest()
    if path.suffix=='.json':
        return json.loads(raw)
    if path.suffix=='.jsonl':
        return {e['path']:e for e in map(json.loads,raw.splitlines())}
    return sources[str(path.relative_to(B))]

def check_surface(root,record,readback):
    data = read(root/record)
    assert data['ok'] and data['face_sha256']==readback['hashes']['triangles']
    assert data['vertex_sha256']==readback['hashes']['xyz']
    assert data['euler']==2 and data['face_components']==1
    keys=['boundary_edges','nonmanifold_edges','inconsistent_winding_edges','zero_area_faces','self_intersections']
    assert not any(data[k] for k in keys)
    return {k:data[k] for k in keys+['vertices','faces','dihedral_over_150','faces_opposing_one_or_more_vertex_averages']}

def check_records():
    e = read(E/'qa/reopened.json')
    eb = read(E/'records/build.json')
    er = read(E/'records/merge.json')
    r = read(R/'qa/reopened.json')
    rb = read(R/'records/build.json')
    g = read(E/'qa/gestures.json')
    cross = read(R/'team/06/crosscheck.json')
    proof = read(R/'team/06/reopen-proof.json')
    assert e['sha256']==read(E/'records/model.json')['sha256']==g['model']==rb['base']==E02
    assert r['sha256']==read(R/'records/model.json')['sha256']==R2
    assert e['pass_all'] and r['pass_all'] and g['ok'] and proof['ok'] and cross['ok']
    assert all(cross['tests'].values())
    assert e['counts']==r['counts']
    assert e['hashes']['corner_indices']==r['corner_indices']==eb['loophash']
    assert r['original_triangle_order'] and e['hashes']['triangles']==r['hashes']['triangles']==er['sha256']['F']==eb['triangulation']
    assert r['hashes']['xyz']==rb['pose_hashes']['surface']==rb['pose_hashes']['Basis']
    assert e['hashes']['xyz']==er['sha256']['V']
    surf={'E02':check_surface(E,'qa/surface/report.json',e),'R2':check_surface(R,'team/06/reopen-body.json',r)}
    assert surf['E02']==surf['R2']
    parts=rb['unchanged_parts']
    assert r['unchanged_parts']==len(parts)==39
    gl=parts['Glove.L  |  G02']
    assert not parts['Glove.R  |  G02']['keys']
    assert all(parts[k]['hidden']==[True,True] for k in ('Glove.L  |  G02','Glove.R  |  G02','E01 | Grip · 验证杆','E01 | Cuff · 校服左袖口'))
    before=read(R/'qa/poses_before.json')
    assert set(before)==set(r['keys'])==set(g['checks'])==set(gl['keys'])=={'Basis','half','rod'}
    poses={}
    for k,value in [('Basis',1),('half',0),('rod',0)]:
        original=e['hashes']['xyz'] if k=='Basis' else e['poses'][k]
        key=r['keys'][k]
        arm=g['checks'][k]
        assert before[k]['relative']=='Basis' and key['value']==value==before[k]['value']
        assert key['all_other_points_equal_E02'] and key['restored_hash']==before[k]['hash']==original==arm['vertices']
        assert key['full_hash']==rb['pose_hashes'][k]
        assert all(proof[s]['actual_pose_coordinates'][k] for s in 'LR')
        assert gl['keys'][k]==[arm['G02'],value]
        assert not arm['body_self_intersections']
        distances={}
        for part in ['glove']+(['body_rod','glove_rod'] if k=='rod' else []):
            pair=arm[part]
            assert pair['contacts']==pair['cross']==0 and pair['distance_BU']>0
            distances[part]=pair['distance_BU']
        count=0
        if k!='Basis':
            assert eb['poses'][k]['hash']==original and eb['poses'][k]['wrist_delta']==0
            count=eb['poses'][k]['changed_vertices']
        assert key['changed_vs_basis']==count
        poses[k]={'default':value,'body_relative':'Basis','body_E02_and_restored_R2':original,
                  'body_R2':key['full_hash'],'Glove.L':arm['G02'],'moving_points':count,
                  'E02_legacy_distances_BU':distances}
    w=read(E/'research/wrist/master_check.json')
    v=read(E/'research/wrist/validation.json')
    assert w['hash_v']==er['sha256']['V'] and w['hash_f']==er['sha256']['F']
    a=read(E/'qa/atlas.json')
    assert a['sha256']==r['uv']['E02 Atlas'] and a['all_positive'] and not a['positive_area_overlaps']
    assert e['UV']==r['uv']==eb['uv']==read(E/'records/atlas.json')['channels']
    wrists={}
    for s,code in [('L',14),('R',24)]:
        d=w['wrists'][s]
        band=v['hands'][s]
        assert d['region']==code and d['vertices_matched'] and d['faces_matched']
        assert d['original_uv_compared_to_E01'] and d['shared_ring_tint_zero'] and band['paired_edges']
        assert d['forearm_shared']==band['arm_vertices_shared']==96
        assert d['hand_shared']==band['hand_vertices_shared']==1121
        assert len(band['surface']['cross_sections'])==24
        for name,n,m in [('wrist',8105,17427),('hand',1875883,3750643)]:
            spans=er['spans'][name+s]
            assert spans['v'][1]-spans['v'][0]==n and spans['f'][1]-spans['f'][0]==m
            assert a['regions'][name+s]['triangles']==m
        assert not band['collision']['contacts'] and not band['collision']['crossings']
        wrists[s]={'wrist_region':code,'hand_region':code+5,'arm_points':96,'hand_points':1121,
                   'bridge_rings':24,'bridge_points':8105,'bridge_triangles':17427,
                   'hand_vertex_range':er['spans']['hand'+s]['v'],'wrist_vertex_range':er['spans']['wrist'+s]['v'],
                   'shared_tint_zero':True,'hand_uv_reference':d['preserved_face_uv_reference_hash']}
    assert sorted(e['packed'])==sorted(r['packed']) and e['linked_libraries']==r['linked_libraries']==0
    assert e['fields']==eb['fields']
    changed=[k for k in e['fields'] if e['fields'][k]!=r['fields'][k]]
    assert set(changed)=={'E02 Cover','E02 Guard'}
    assert r['fields']=={**e['fields'],**rb['gear']['fields']}
    assert r['palette_unchanged'] and rb['attrs']==r['nail_channels']==proof['expected_channel_sha256']
    assert cross['tests']['no_nail_data_outside_patches']
    tags={'uv':r['uv'],'render':'UVMap','active':'E02 Atlas','fields':r['fields'],
          'fields_changed_from_E02':changed,'palette':read(E/'records/palette.json'),
          'fingertip_detail':er['sha256']['tint'],'foot_channels':r['nail_channels'],'packed':r['packed'],
          'atlas_E02_pair_tests':a['pair_tests'],'atlas_E02_overlap':a['positive_area_overlaps']}
    return {'models':{'E02':E02,'R2':R2},'surface':surf,'poses':poses,'wrists':wrists,'channels':tags,
            'R2_corner_indices':r['corner_indices'],'R2_triangles':r['hashes']['triangles']}

def render_proof():
    er=read(E/'records/render.jsonl')
    rr=read(R/'records/frames.jsonl')
    shots=read(E/'records/shots.json')
    joints=read(E/'records/joints.json')['joints']
    out={}
    for k in ['handL','handR','wrist','wristR','glove','gloveR','half','rod','cuffL','uv_handL','uv_wrist']:
        file='review/color/'+k+'.png'
        assert er[file]['model_sha256']==E02 and read(E/file)==er[file]['sha256']
    for k in ['front','back','l45','r45']:
        a='review/color/'+k+'.png'
        b='review/color/shoe_'+k+'.png'
        f,g=er[a],rr[b]
        assert f['model_sha256']==E02 and g['source_sha256']==R2
        assert f['sha256']==read(E/a) and g['sha256']==read(R/b)
        assert f['camera']==g['camera'] and f['samples']==g['samples']==24
        assert f['engine']==g['engine']=='CYCLES'
        shot=shots[k]
        assert (shot['w'],shot['h'])==(f['w'],f['h'])==(g['w'],g['h'])
        m=np.array(shot['m'])
        assert np.abs(m-np.array(g['matrix'])).max()<1.e-6 and abs(shot['scale']-g['scale'])<1.e-6
        with Image.open(E/a) as im: orig=np.asarray(im)[:,:,:3]
        with Image.open(R/b) as im: new=np.asarray(im)[:,:,:3]
        assert orig.shape==new.shape==(shot['h'],shot['w'],3)
        out[k]={}
        scale=shot['h']/shot['scale']
        for side in 'LR':
            xyz=np.array([v['xyz'] for name,v in joints.items() if name.endswith('.'+side)
                          and name.split('.')[0] in ('wrist','palm','thumb','index','middle','ring','little')])
            xy=(xyz-m[:3,3])@m[:3,:2]*[scale,-scale]+np.array([shot['w'],shot['h']])*.5
            x,y=np.floor(xy.min(0)-34).astype(int)
            x2,y2=np.ceil(xy.max(0)+34).astype(int)
            assert min(x,y)>0 and x2<shot['w'] and y2<shot['h']
            p=orig[y:y2,x:x2].astype(int)
            q=new[y:y2,x:x2].astype(int)
            warm=(p[:,:,0]-p[:,:,2]>14)|(q[:,:,0]-q[:,:,2]>14)
            diff=abs(p-q)
            out[k][side]={'box_xyxy':[int(t) for t in (x,y,x2,y2)],'warm_count':int(warm.sum()),
                          'full_rgb_mae':float(diff.mean()),'warm_rgb_mae':float(diff[warm].mean()),
                          'warm_channel_p95':float(np.percentile(diff[warm],95)),'max':int(diff.max())}
    return out

if __name__=='__main__':
    data=check_records()
    data['registered_hand_windows']=render_proof()
    for q in [E/'src/build.py',E/'src/reopen.py',E/'src/recheck_hands.py',E/'src/merge.py',E/'research/wrist/master_check.py',
              F/'src/assemble.py',F/'src/finish.py',F/'src/verify.py',R/'src/integrate.py']:
        read(q)
    data['sources']=sources
    data['scope']='E02 / R2 metadata and existing renders, no model load or new collision checks.'
    (HERE/'baseline.json').write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('E02/R2 baseline OK',len(sources),'sources')
    for k,q in data['registered_hand_windows'].items():
        print(k,[(s,round(a['warm_rgb_mae'],4),a['warm_channel_p95']) for s,a in q.items()])
