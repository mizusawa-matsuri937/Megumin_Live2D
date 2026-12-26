"""Verify input and output provenance before exporting static distance checks."""
from waist_check import *
from itertools import combinations
import csv,math
def read(f):return json.loads((D/f).read_text())
def main():
    world=read('final_world_30212063ebc0.json');local=read('final_local_6ba577fe7158.json')
    for path,h in world['inputs'].items():assert sha(STAGE/path)==h
    for path,h in local['inputs'].items():assert world['inputs'][path]==h
    for doc in (world,local):
        check=doc['body_self']
        assert check['all_abnormal_pairs_match_host'] and not check['new_body_degenerates']
        assert check['self']['abnormal_pairs']==4 and check['zero_area']==74
        assert len(check['old_degenerates_removed'])==22
        assert doc['join']['removed_degenerate_host_ids']==check['old_degenerates_removed']
        assert not check['topology']['with_open_boundary'] and not check['topology']['same_direction_pairs']
    for item in world['self_checks'].values():
        assert item['zero_area']==item['duplicate_faces']==item['self']['abnormal_pairs']==item['uv']['zero_area']==0
        assert item['topology']['components']==1 and not item['topology']['with_open_boundary']
        assert set(item['topology']['edge_incidence'])=={'2'} and set(item['edge_loops']['fans_per_position'])=={'1'}
    allrows=world['pair_checks']+list(world['body_vs_parts'].values())+world['blade_vs_parts']+[world['body_vs_blade']]
    legend=dict(pleat='内搭折片',frame='扣框',pin='扣针',strap='带身',tab='内折衬',blade='领带',carrier='校服宿主')
    assert len(allrows)==21 and {frozenset(z['test']) for z in allrows}=={frozenset(t)for t in combinations(legend,2)}
    with (D/'distances.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['最小距离_BU','穿插','共面重叠','贴触']+[a+'_'+s for a in 'AB' for s in ('部件','区域','源面号','X','Y','Z')])
        for row in sorted(allrows,key=lambda x:x['min_gap_BU']):
            d=row['min_gap_BU']
            assert row['contact_pairs']==0 and d>0 and abs(math.dist(*row['points'])-d)<1e-11
            names=row['test']
            values=[f'{d:.12f}',row['crossings'],row['coplanar_overlap'],row['touch']]
            for name,point,ix in zip(names,row['points'],row['closest_pair']):
                values.extend([legend[name],ix['zone'],ix['face'],*[f'{k:.12f}' for k in point]])
            w.writerow(values)
    print('21 distances verified. All source files match the inputs.')
if __name__=='__main__':main()

