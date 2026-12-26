"""Recompute A01 finished and A02 rigid baseline against the freshly exported source data."""
from run import *
from verify import digest

D=ROOT.parents[2]/'assembly01'/'research'/'neck'/'patch.npz'
M=ROOT.parents[1]/'records'/'transforms.json'
mats=json.loads(M.read_text())
h=head(uv=True)
cases={}
for name,path in [('A01',D),('fit',None)]:
    b=body(patch=path)
    m=np.array(mats[name])
    q=check(h,b,m,True,False,False)
    cases[name]=dict(matrix=m.tolist(),checks=q,neck_sha256=digest(path) if path else None)
    print(name,{side:{k:r['contacts'] for k,r in d.items()if r['contacts']} for side,d in q.items()})
    del b
(ROOT/'unpatched.json').write_text(json.dumps(cases,indent=1)+'\n')
