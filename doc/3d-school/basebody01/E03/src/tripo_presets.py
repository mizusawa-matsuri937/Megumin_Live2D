from studio_mcp import *
from tripo_job import field
with Studio() as s:
 for n in ('tripo_list_motion_presets','tripo_retarget_model'):
  t=s.tools[n]
  print(n,t['description'][:570],json.dumps(t['inputSchema'])[:1500],flush=True)
 opts=s.tools['tripo_list_motion_presets']['inputSchema']['properties']
 kw={'topology':'biped'}
 if 'page_size'in opts:kw['page_size']=min(100,opts['page_size'].get('maximum',30))
 rows=[]
 for _ in range(8):
  d=s.call('tripo_list_motion_presets',**kw)
  m=field(d,'presets') or field(d,'motions') or field(d,'items')
  if not m:
   print(list(d.keys()) if isinstance(d,dict) else type(d));break
  for r in m:
   rows.append({k: r[k] for k in ['motion_id','id','title','action_type','duration','topology'] if k in r})
  if not field(d,'next_page_token'):break
  kw['page_token']=field(d,'next_page_token')
 print('available',len(rows),flush=True)
 print([r for r in rows if re.search(r'wave|waving|greet|hello|rais|hand.?up|idle|victory|salute|招手|挥手|举手|问好|站立',str(r),re.I)][:16] or rows[:4])
 (P/'tripo/presets.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1))
