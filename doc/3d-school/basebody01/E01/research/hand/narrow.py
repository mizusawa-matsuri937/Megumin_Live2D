"""Refine the perimeter grid around the minimum of the .003 wrist survey."""
import json, numpy as np
from wrist import section,here
survey=json.loads((here/'wrist.json').read_text())
a=survey['min_perimeter']
b=[section(t) for t in np.arange(a['z']-.004,a['z']+.0041,.00025)]
w=min(b,key=lambda q:q['perimeter_BU'])
out=dict(coarse=a,refined=w,refine_step_native=.00025,perimeter_delta_BU=a['perimeter_BU']-w['perimeter_BU'],
        left_drift_BU=float(np.linalg.norm(np.array(a['L'])-w['L'])),by_z=b)
(here/'narrow.json').write_text(json.dumps(out,indent=2)+'\n')
print(w)
