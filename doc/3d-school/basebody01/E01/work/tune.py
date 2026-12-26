from pathlib import Path
p=Path('src/render.py');s=p.read_text().replace('     set_state(s,state)','     s.render.use_persistent_data=state!="wire"\n     set_state(s,state)').replace("    shot(s,cam,a['w'],a['h'],n,p)",'''    deep=mode=='clay' and k in ('cuffL','rod','rod_side')
    s.cycles.max_bounces=6 if deep else 3
    s.cycles.diffuse_bounces=4 if deep else 1
    s.cycles.adaptive_min_samples=24 if deep else 8
    s.cycles.adaptive_threshold=.006 if deep else .014
    if deep:n=72
    shot(s,cam,a['w'],a['h'],n,p)''').replace("state=state,seconds=round", "state=state,diffuse_bounces=s.cycles.diffuse_bounces,seconds=round")
p.write_text(s)
