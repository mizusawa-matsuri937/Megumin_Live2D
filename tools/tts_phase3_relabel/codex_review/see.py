import json,glob,re,sys,collections
from pathlib import Path
a={r['uid']:r for p in sorted(glob.glob('shards/*.jsonl')) for r in map(json.loads,open(p))}
base={r['uid']:r for r in map(json.loads,open('../merged_691.jsonl'))}
anc=[u for u,x in base.items() if x['neutral_anchor_candidate'] or a[u]['neutral_anchor_candidate'] and 3<=x['duration_s']<=6]
