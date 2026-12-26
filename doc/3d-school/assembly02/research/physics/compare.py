from pathlib import Path
import sys,json
def summary(stem):
 print(stem)
 d=json.load(open(stem+'.json'))
 for key,s in d['sides'].items():
  q=s['sections_96']
  fmt=lambda x:round(float(x),6)
  print(key,'arc%',fmt(100*(q['midline_ratio']-1)), 'interval',list(map(fmt,q['interval_ratio_p0_5_50_95_100'])),'perimeter',list(map(fmt,q['perimeter_ratio_range'])))
  print('edge',list(map(fmt,s['edge_ratio_p0_1_5_50_95_99_100'])),'turn',*[fmt(s[k]) for k in ('peak_turn_deg','peak_axial_turn_deg','accumulated_twist_deg','peak_tangent_change_deg')])
  print('vol%',fmt((s['volume_ratio']-1)*100), 'tip',list(map(fmt,s['tip'])), 'h',fmt(s['tip_below_chin_H']),'rise',s['upward_intervals'],'qty',len(s['less_than_0005_BU']))
  print([(k,fmt(z)) for k,z in s['min_by_nearest_group_BU'].items()])
if __name__=='__main__':
 for t in sys.argv[1:]:summary(t)
