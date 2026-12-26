"""Generate the E03 rest-state reference from whitelisted text records only.

No Blender import, project file access, or network use. All writes stay here.
"""
import collections
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
N = "E02-neck/"
SHA = {
    "A03": "847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439",
    "E01": "439d6586ed64239334195e0c232a51d75ea0ac28bb72154ccde76fc60e227a82",
    "E02": "8ae6c065e8ac81a0be5eba8b9a99c7cc38d9032317ea87f4b381065bde7dfe69",
    "E02-F01/continuation": "33f0779fa74a98ce8a5ffbf30a1133e49dcc9ab92e6e8f3c9dead0ce380f7e50",
    "E02-integrated": "27c57d74321fcfece7f550393c7dfb2293350cf309fa2debfc568d300dcfeff4",
    "E02-neck": "4adcf54e57a2561b6677c9d545cbe837c9e6876bdce745cf8a8524ca31050676",
}
SURFACE = '9d56aeda2da1ef3a3815fcd27edf18d4add075de62693c1bd49e08a70a81afc1'
TRIS = '64e00d7d2f08dbf13712932bb4a8bdbafc549cb5567824453b136fcdadca45bf'
J = 'e42c49deea96f43789fd9ea796016154e86098b71bd55bb913d360d14aba6e2d'
inputs = {}

def read(name):
    assert name.endswith('.json')
    raw = (BASE / name).read_bytes()
    inputs[name] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)

def angle(a,b,c):
    # Turning angle of the center line. Zero means straight, independent of world axes.
    u,v = [[x-y for x,y in zip(q,p)] for p,q in ((a,b),(b,c))]
    cosine = sum(x*y for x,y in zip(u,v)) / (math.dist(a,b)*math.dist(b,c))
    return math.degrees(math.acos(min(1.,max(-1.,cosine))))

def build():
    a=read('A03-baseline.json')
    cur=read('CURRENT.json')
    models={"A03":a["sha256"],**{k:read(k+'/records/model.json')['sha256'] for k in list(SHA)[1:]}}
    assert models==SHA and cur['sha256']==SHA['E02-neck'] and cur['input_sha256']==SHA['E02-integrated']
    assert cur['revision']=='N01' and cur['accepted_feet']=='F01 R2' and cur['proportion']=='E01 K'
    e1=read("E01/records/delivery.json")
    assert e1['A03_before']==e1['A03_after']==SHA['A03'] and e1['recommended']=='K'
    r2=read("E02-F01/continuation/records/build.json")
    links=[e1["A03_after"],read('E02/records/source.json')['source'],
           r2['base'],read('E02-integrated/records/build.json')['input'],
           read(N+'records/build.json')['input']]
    assert links==list(SHA.values())[:-1]
    refs=read(N+'qa/reopened.json')
    assert refs["pass_all"] and refs['sha256']==cur['sha256']
    assert refs["hashes"]==dict(xyz=SURFACE,triangles=TRIS) and cur['surface_sha256']==SURFACE
    joints=read(N+'records/joints.json')
    assert J==cur['joints_sha256']==inputs[N+'records/joints.json']
    m=joints['joints']
    assert joints['calibration']['surface_sha256']==SURFACE
    coords={k:p['xyz'] for k,p in m.items()}
    integrated=read('E02-integrated/records/joints.json')
    assert integrated['joints']==m and integrated['proxies']==joints['proxies']
    assert len(m)==106 and len(joints['proxies'])==18
    before=read('E01/records/joints.json')['joints']
    original=read('E02/records/joints.json')['joints']
    assert set(m)==set(before)==set(original)
    assert all(p['xyz']==original[k]['xyz'] for k,p in before.items())
    changed={k:math.dist(before[k]['xyz'],p) for k,p in coords.items() if before[k]['xyz']!=p}
    assert set(changed)==set(joints['calibration']['changes'])
    for k,d in changed.items():
        assert abs(joints['calibration']['changes'][k]['distance_BU']-d)<1e-12
    parents={k:p['parent'] for k,p in m.items()}
    assert [k for k,v in parents.items() if v is None]==['ground']
    for k in parents:
        path=set()
        while k is not None:
            assert k not in path
            path.add(k)
            k=parents[k]
    bi=read(N+'records/bilateral.json')
    b=read(N+'qa/body.json')
    assert bi['model']==b['source_sha256']==refs['sha256']
    assert b['vertex_sha256']==SURFACE and b['face_sha256']==TRIS
    # Compare homogeneous sections. Arm-inclusive horizontal spans are excluded at the waist.
    k0=read('E01/records/proportions.json')['K']
    comparison={}
    for k,s in bi['sections'].items():
        z=str(s['z'])
        if z not in k0: continue
        part={'shoulder':'all','waist':'central'}.get(k,k[-1])
        ref=k0[z]['body'][part]
        comparison[k]=dict(z=s['z'],part=part,width_BU=s['width'],depth_BU=s['depth'],
            width_delta_BU=s['width']-ref['span'][1],depth_delta_BU=s['depth']-ref['span'][0])
    assert len(comparison)==8 and all(v['width_delta_BU']==v['depth_delta_BU']==0 for v in comparison.values())
    segments={}
    sides={}
    for side in 'LR':
        def p(k): return coords[k+'.'+side]
        def dist(a,b): return math.dist(p(a),p(b))
        seg={'upper_arm':dist('shoulder','elbow'),'forearm':dist('elbow','wrist'),
             'hand_chord':dist('wrist','middle.tip'),'thigh':dist('hip','knee'),
             'shin':dist('knee','ankle'),'foot_chord':dist('ankle','toe')}
        assert max(abs(v-joints['distances_BU'][side][k]) for k,v in seg.items())<1e-12
        seg['hip_to_ankle_chain']=seg['thigh']+seg['shin']
        seg['shoulder_to_wrist_chain']=seg['upper_arm']+seg['forearm']
        segments[side]=seg
        seam=a['腕部研究']['样本'][side]['sections'][2]
        assert seam['d']==0.035
        sides[side]=dict(
            elbow_rest_turn_deg=angle(p('shoulder'),p('elbow'),p('wrist')),
            knee_rest_turn_deg=angle(p('hip'),p('knee'),p('ankle')),
            upper_arm_outward_deg=math.degrees(math.atan2(abs(p('elbow')[1]-p('shoulder')[1]),p('shoulder')[2]-p('elbow')[2])),
            thigh_outward_deg=math.degrees(math.atan2(abs(p('knee')[1]-p('hip')[1]),p('hip')[2]-p('knee')[2])),
            seam_to_wrist_BU=dist('seam','wrist'),A03_seam_error_BU=math.dist(seam['center'],p('seam')),
            toe_root_to_support_BU=dist('toe','ball'))
        assert sides[side]['A03_seam_error_BU']<1e-6
    segments['L_minus_R']={k:v-segments['R'][k] for k,v in segments['L'].items()}
    widths={k:dict(Y=coords[k+'.L'][1]-coords[k+'.R'][1],
             distance=math.dist(coords[k+'.L'],coords[k+'.R'])) for k in bi['joints']}
    assert all(abs(widths[k]['Y']-v['span_Y'])<1e-10 for k,v in bi['joints'].items())
    h=coords['crown'][2]-coords['chin'][2]
    assert abs(h-.205)<1e-10 and coords['ground'][2]==.018 and coords['shoe_ground'][2]==0.
    hair=read(N+'qa/hair.json')
    assert hair['A03_basis_unchanged'] and hair['changed_outside_locks']==0
    f=read(N+'qa/footwear.json')
    pieces={k:v for k,v in r2['unchanged_parts'].items() if not k.startswith('E01.C • ')}
    for name,d in f['evaluated'].items():
        if name in pieces: assert d['control_position_sha256']==pieces[name]['xyz']
        else:
            assert '短袜' in name
            pieces[name]={'xyz':d['control_position_sha256']}
    profile=read(N+'qa/profile.json')
    return dict(version='E03 / 01',units='BU',axes=joints['axes'],
        scope='主线台账与定位数据复算。母版文件二进制核验由主进程单独执行。此表只代表 N01 静态基准。',
        inputs_sha256=inputs,model_hashes_as_recorded=models,model_chain=list(models),
        markers={'count':len(coords),'links':len(coords)-1,'proxies':len(joints['proxies']),
                 'kinds':dict(collections.Counter(x['kind'] for x in m.values())),
                 'confidence':dict(collections.Counter(x['confidence'] for x in m.values())),
                 'E01_to_E02_delta_count':0,'E02_to_N01_changes_BU':changed,
                 'integrated_to_N01_equal':True,'integrated_to_N01_proxies_equal':True,
                 'xyz':coords,'parents':parents},
        stature={'head_height_Z_BU':h,'shoe_heads':(coords['crown'][2]-coords['shoe_ground'][2])/h,
                 'bare_heads':(coords['crown'][2]-coords['ground'][2])/h,
                 'bare_root_delta_BU':joints['support']['root_offset_bare_to_ground'],
                 'head_pivot_to_mount_BU':math.dist(coords['head'],coords['head_mount']),
                 'head_pivot_to_old_test_axis_BU':math.dist(coords['head'],joints['head']['historical_test_axis'])},
        widths_BU=widths,segments_BU=segments,pose=sides,sections_BU=bi['sections'],
        homogeneous_E01_K_comparison=comparison,
        rest_foot=bi['foot'],support=bi['stance'],
        neck={'profile':profile,'skin_seam':hair['skin_seam'],'A03_basis_preserved':True,
              'adjusted_lock_vertices':hair['shape_key_changed_vertices']},
        rest_body={k:b[k] for k in ('zero_area_faces','euler','vertex_components','face_components',
            'nonmanifold_edges','self_intersections','all_intersections','dihedral_over_150',
            'dihedral_over_90','max_dihedral_deg','faces_opposing_one_or_more_vertex_averages',
            'min_triangle_area_BU2','signed_volume_BU3','area_BU2','bounds_BU')},
        inherited_folds=b['locations']['fold_over_150'],mesh_reference={k:refs[k] for k in (
            'hashes','counts','keys','corner_indices','uv','fields','nail_channels','finger','views')},
        body_name=cur['body'],part_references=pieces,
        tolerances={'marker_or_bone_BU':2e-6,'matrix_entry':2e-6,'raw_sha256':'exact',
            'basis':'N01 重开定位点最大误差 4.66e-7 BU。保留浮点层级累计余量，2e-6 BU 小于小腿既有左右差异的 1/15。原始网格、属性和形态键逐字节比较。'})

if __name__=='__main__':
    x=build()
    (HERE/'baseline.json').write_text(json.dumps(x,ensure_ascii=False,indent=1)+'\n')
    print("Record links, points, arm and leg lengths, sections, widths verified.")
    print(x['markers']['kinds'],x['stature'],x['pose'])
