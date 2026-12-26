"""Parity spot-check when one entire object AABB lies within another."""
from audit import *
from inspect_surfaces import trace_outside
def enclosing(a,b):
    return np.all(np.array(a['minimum'])<=b['minimum']) and np.all(np.array(a['maximum'])>=b['maximum'])
def probe(shell,inner):
    out=[]
    for i in np.linspace(0,len(inner.f)-1,5,dtype=int):
        for bary in ((.31472,.20628,.479),(.11214,.41627,.47159),(.31653,.47321,.21026)):
            p=np.asarray(bary)@inner.p[inner.f[i]]
            answer=trace_outside(shell,p)
            if answer is not None:
                out.append(dict(**answer,face=int(i)))
                break
    return out
def main():
    rows=[]
    for a in spec:
        others=[b for b in spec if a!=b and enclosing(a,b)]
        if not others:continue
        outer=load(a)
        zero=get(D/'host.json')['zero_area'][str(a['id'])]
        if zero:
            good=np.ones(len(outer.f),bool);good[zero]=False
            outer=Object(outer.name,outer.p,outer.f[good])
        for b in others:
            pts=probe(outer,load(b))
            row=dict(outer=a['id'],possible_inner=b['id'],tests=len(pts),inside=sum(not p['outside'] for p in pts),points=pts)
            rows.append(row)
            print(row['outer'],row['possible_inner'],row['tests'],row['inside'],flush=True)
    result=dict(sha256=meta['sha256'],box_containments=len(rows),samples=sum(q['tests'] for q in rows),inside=sum(q['inside'] for q in rows),rows=rows)
    save(D/'parity.json',result)
    print({k:v for k,v in result.items() if k!='rows'})
if __name__=='__main__':main()

