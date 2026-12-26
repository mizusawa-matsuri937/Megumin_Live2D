"""Fit checks at the five G02 finger openings and the wrist/back cutout."""
from pathlib import Path
import runpy,json
import numpy as np
here=Path(__file__).resolve().parent
qa=runpy.run_path(str(here/'verify.py'),run_name='left_hand_qa')
pair,hand,E=qa['pair'],qa['hand'],qa['E']
D=np.load(E/'work/hand.npz')
H,G,HF,GF,L,LG=(D[k] for k in ['H','G','HF','GF','L','LG'])
legacy=np.load(E.parents[1]/'body01/stageC2-4/records/glove.npz')
assert np.array_equal(legacy['verts'],G) and np.array_equal(legacy['faces'],GF)
ids=np.flatnonzero(legacy['zone']==2)
def components(edges):
    graph={}
    for a,b in edges:
        graph.setdefault(a,[]).append(b)
        graph.setdefault(b,[]).append(a)
    labels={};n=0
    for a in graph:
        if a in labels:continue
        stack=[a]
        while stack:
            i=stack.pop()
            if i in labels: continue
            labels[i]=n
            stack.extend(graph[i])
        n+=1
    return labels,n
edges=np.vstack([GF[ids][:,[j,(j+1)%3]] for j in range(3)])
u,n=components(edges.tolist())
assert n==6
k=np.array([u[i] for i in GF[ids,0]])
rows=[]
for j in range(6):
    f=ids[k==j]
    v=np.unique(GF[f]);pts=G[v]
    edge=np.vstack([GF[f][:,[l,(l+1)%3]] for l in range(3)])
    edge,count=np.unique(np.sort(edge,axis=1),axis=0,return_counts=True)
    border=edge[count==1]
    assert count.max()==2 and np.all(np.unique(border,return_counts=True)[1]==2)
    loops,num=components(border.tolist())
    assert num==2 and len(v)-len(edge)+len(f)==0
    rows.append((pts[:,2].min()>.45,pts[:,1].mean(),f,border))
rows.sort(key=lambda t:t[:2])
def world(p,M):
    M=M.astype(float)
    return (p.astype(float)@M[:3,:3].T+M[:3,3]).astype('f')
out={'source_G02_field_matches_export':True,'role':'Static proximity, no dynamic stretching claim. Each of six bands has two closed boundary loops and Euler characteristic zero.','poses':{}}
with qa['Engine']() as engine:
    for pose in ['open','half','rod']:
        h,g,meta=hand.deform(H,G,pose)
        h=world(h,L);g=world(g,LG)
        d=out['poses'][pose]={}
        for name,(_,_,f,border) in zip(['little','ring','middle','index','thumb','wrist_back'],rows):
            lo,hi=g[np.unique(GF[f])].min(0),g[np.unique(GF[f])].max(0)
            margin=.002
            keep=np.ones(len(HF),bool)
            for j in range(3):
                low=h[:,j]<lo[j]-margin
                high=h[:,j]>hi[j]+margin
                keep &= ~(low[HF].all(1)|high[HF].all(1))
            a=pair.Object('H',h,HF[keep,::-1],np.flatnonzero(keep))
            b=pair.Object('band',g,GF[f,::-1],f)
            r=engine.collide(a,b)
            assert r['contact_pairs']==0 and r['min_gap_BU']<margin
            vi=np.unique(GF[f])
            diff=np.linalg.norm(g[vi]-world(G[vi],LG),axis=1)
            original=G[border[:,0]]-G[border[:,1]]
            moved=g[border[:,0]]-g[border[:,1]]
            stretch=np.linalg.norm(moved,axis=1)/(hand.W*np.linalg.norm(original,axis=1))
            d[name]=dict(faces=len(f),vertices=len(vi),vertices_moved=int((diff>0).sum()),max_world_displacement_BU=float(diff.max()),loops=2,nearest_BU=r['min_gap_BU'],face_ids=r['closest_pair'],contacts=0,
               border_edge_length_ratio_q01_q50_q99=np.quantile(stretch,[.01,.50,.99]).tolist())
            print(pose,name,len(f),round(r['min_gap_BU'],8),np.quantile(stretch,[.01,.50,.99]).round(3),flush=True)
(here/'opening.json').write_text(json.dumps(out,indent=2)+'\n')
