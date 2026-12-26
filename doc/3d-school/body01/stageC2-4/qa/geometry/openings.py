"""Quantify the six binding bands and how far the cloth extends into the finger webs."""
from inspect_surfaces import *
from connectivity import components
import audit

def annulus(tris):
    flat=np.unique(tris)
    directed=np.concatenate([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]])
    code=(directed.min(1).astype(np.uint64)<<32)|directed.max(1)
    distinct,idx,num=np.unique(code,return_counts=True,return_index=True)
    boundary=directed[idx[num==1]]
    vertices,edge=np.unique(boundary.ravel(),return_inverse=True)
    edge=edge.astype(np.uint32).reshape(-1,2)
    roots=components(len(vertices),edge[:,0],edge[:,1])
    return dict(euler=len(flat)-len(distinct)+len(tris),boundary_loops=len(np.unique(roots)),every_boundary_degree_two=bool((np.bincount(edge.ravel())==2).all()))

def here(source,bufs):
    with tempfile.TemporaryDirectory(dir=D) as path:
        app=Path(path)/'tips'
        subprocess.run(['clang++','-std=c++17','-O3',str(source),'-o',str(app)],check=True,env={**os.environ,'TMPDIR':path})
        with subprocess.Popen([str(app)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=path) as child:
            for b in bufs:child.stdin.write(memoryview(b).cast('B'))
            child.stdin.close()
            raw=child.stdout.read()
            assert child.wait()==0
        return raw

def main():
    gf=ROOT/'records/glove.npz'
    g=load_glove(gf)
    f=g.f.astype(np.uint32)
    ids=np.flatnonzero(g.zone==2)
    _,labels=adjacency(f[ids])
    pieces=[]
    for key in np.unique(labels):
        group=f[ids[labels==key]];pts=g.p[np.unique(group)]
        row=annulus(group)
        row.update(faces=len(group),xyz_min=pts.min(0).tolist(),xyz_max=pts.max(0).tolist(),center_y=float(pts[:,1].mean()))
        pieces.append(row)
    pieces=sorted(pieces,key=lambda d:(d['xyz_min'][2]>.45,d['center_y']))
    audit.run_cpp=here
    branch=audit.branches(f,g.p.astype(float),np.zeros(3))
    names=['little','ring','middle','index','thumb','wrist'] if len(pieces)==6 else list(range(len(pieces)))
    out=dict(sha256=sha(gf),zones={'2':'rolled binding'},bands={str(name):piece for name,piece in zip(names,pieces)},lower_star=branch)
    print([(name,piece['euler'],piece['boundary_loops'],piece['every_boundary_degree_two']) for name,piece in zip(names,pieces)])
    print([(np.round(b['tip_xyz'],5).tolist(),np.round(b.get('join_xyz',[0,0,0]),5).tolist()) for b in branch['branches']])
    (D/('openings_'+out['sha256'][:10]+'.json')).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()

