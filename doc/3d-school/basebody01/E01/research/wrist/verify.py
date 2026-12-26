"""Check E01 wrist evidence without Blender and without changing upstream files."""
import hashlib, json, re
from pathlib import Path
from PIL import Image

P=Path(__file__).resolve().parent


def read(name):
    return json.loads((P/(name+'.json')).read_text())


def sha(file):
    return hashlib.sha256((P/file).read_bytes()).hexdigest()


def run():
    cuff=read('cuff')
    arm=read('seam')
    alt=read('seam_S')
    legacy=read('legacy')
    profiles=read('remeasured')
    poses=read('poses')
    lineage=read('lineage')
    trials=read('trials')
    motion=read('motion')
    signed=read('audit_turn')
    shade=read('shading')
    checks={}
    def check(label,result):
        checks[label]=bool(result)
    check('Cuff data SHA-256',sha('cuff.npz')==cuff['sha256'])
    check('Original mixed colors',cuff['mixed_weight_source']=='source corner weights' and cuff['material_counts']['34']==1296)
    check('Through-shell manifold',cuff['components']==1 and cuff['euler']==0 and
          all(cuff[k]==0 for k in ['boundary_edges','nonmanifold_edges','winding_conflicts']))
    check('Positive face areas and volume',cuff['min_area_BU2']>0 and cuff['signed_volume_BU3']>0)
    check('No cuff self-contact away from adjacent triangles',cuff['self_check']['contacts']==0)
    check('Same body K in static, motion and legacy trials',arm['body_sha256']==motion['body_sha256']==legacy['body_sha256'])
    check('Fixture clear of both candidates',all(r['cuff']['contacts']==0 and r['cuff']['distance_BU']>0 for r in [arm,alt]))
    for side in 'LR':
        check(f'{side} 5 reference sections',len(profiles[side]['sections'])==5 and all(
            s['arm_loops']==1 and s['concentric_garment_loops']==2 and
            s['minimum_section_distance_BU']>=s['clearance_lower_bound']>0
            for s in profiles[side]['sections']))
        check(f'{side} original lining intersects',legacy[side]['blind_end']['single_loop'] and
              set(legacy[side]['intersections_by_source_mat'])=={'4'})
        for label,candidate in [('K',arm),('S',alt)]:
            check(f'{side} {label} 1 skin loop',candidate[side]['single_loop'] and
                  candidate[side]['degree_count']=={'2':candidate[side]['cross_count']})
        check(f'{side} assembly match',lineage[side]['assembly_match'] and lineage[side]['maximum_welded_coordinate_error_BU']==0)
        check(f'{side} five alternatives and one baseline',len([r for r in trials if r['side']==side])==6)
        q=shade[side]
        check(f'{side} local normal transfer',q['post']['single_loop'] and q['post']['cross_count']==arm[side]['cross_count'] and
              q['after']['angle_deg_median_p95_max'][1]<q['before']['angle_deg_median_p95_max'][1])
        check(f'{side} stationary wrist and active distal test',max(q['transfer']['stationary_keys_max_delta'].values())==0 and q['outer_moved_corners']>0)
    check('All static finger poses',set(poses)=={'open','half','rod'})
    for label,row in poses.items():
        check(label+' welded coordinates',lineage[label]['assembly_match'] and lineage[label]['envelope_match'])
        for item in ['cuff_hand','cuff_glove','body_glove']+(['cuff_rod'] if label=='rod' else []):
            check(label+' '+item,row[item]['contacts']==0 and row[item]['distance_BU']>0)
    check('All six pose samples',set(signed)==set(motion['angles_deg']) and len(signed)==6)
    for label,row in motion['angles_deg'].items():
        check(label+' clearance',all(row[k]['contacts']==0 and row[k]['distance_BU']>0
                                     for k in ['cuff_body','cuff_hand','cuff_glove','body_glove']))
        check(label+' strict loop',row['arm_hand_seam']['single_loop'] and
              signed[label]['crossing_pairs']==row['arm_hand_seam']['pairs'] and
              all(v['strictly_separated'] for v in signed[label]['other_near_pairs']))
    for name in ['section','fit','motion']:
        with Image.open(P/(name+'.png')) as im:
            check(name+' diagram size',im.size==(2880,1760))
            im.verify()
    # The README also links this report. Write the report first, then verify
    # every link including the new file on both a clean and a repeat run.
    def write():
        report=dict(scope='E01 wrist extraction and local static samples, separate from the Blender project read-back',
                    checks=checks,passed=sum(checks.values()),count=len(checks),
                    failed=[k for k,v in checks.items() if not v],
                    files={f.name:sha(f.name) for f in sorted(P.iterdir()) if f.is_file() and f.name!='proof.json'})
        (P/'proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        return report
    write()
    check('Local document links',all((P/f).is_file() for f in re.findall(r'\]\(([^)]+)\)',(P/'README.md').read_text())))
    report=write()
    print(report['passed'],report['count'],report['failed'])
    assert not report['failed']


if __name__=='__main__':
    run()
