"""C2-3 GLB read-only geometry checks. Never saves model data or alters the input."""
import hashlib,json,sys,struct,io
from pathlib import Path
import numpy as np
from PIL import Image
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
A=D.parents[1]/'stageC2/geometry'
sys.path.insert(0,str(A))
from connectivity import components,edge_graph
from sections import Geometry

def read():
    regression='--check-c01' in sys.argv
    base=D.parents[1]/'stageC' if regression else D.parent
    record=json.loads((base/'records/decoded.json' if regression else D/'decoded.json').read_text())
    path=base/'compatible'/record['file']
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==record['sha256']
    with path.open('rb') as f:
        assert f.read(4)==b'glTF'
        version,size,length,typ=struct.unpack('<III4s',f.read(16))
        assert version==2 and size==path.stat().st_size and typ==b'JSON'
        g=json.loads(f.read(length))
        assert f.read(8)[4:]==b'BIN\0'
        base_offset=f.tell()
        images=[]
        for im in g['images']:
            v=g['bufferViews'][im['bufferView']]
            f.seek(base_offset+v.get('byteOffset',0))
            b=f.read(v['byteLength'])
            with Image.open(io.BytesIO(b)) as pic:
                images.append(dict(px=pic.size,format=pic.format,bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    node,=g['nodes']
    assert not set(node)&{'matrix','rotation','scale'}
    prim,=g['meshes'][node['mesh']]['primitives']
    def array(a):
        rec=g['accessors'][a];view=g['bufferViews'][rec['bufferView']]
        dtype=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[rec['componentType']])
        n={'SCALAR':1,'VEC3':3,'VEC2':2}[rec['type']]
        delta=base_offset+view.get('byteOffset',0)+rec.get('byteOffset',0)
        return np.memmap(path,mode='r',dtype=dtype,offset=delta,shape=(rec['count'],n),order='C') if view.get('byteStride',n*dtype.itemsize)==n*dtype.itemsize else np.ndarray((rec['count'],n),dtype=dtype,buffer=np.memmap(path,mode='r',dtype='u1'),offset=delta,strides=(view['byteStride'],dtype.itemsize))
    v=array(prim['attributes']['POSITION'])
    n=array(prim['attributes']['NORMAL'])
    uv=array(prim['attributes']['TEXCOORD_0'])
    f=array(prim['indices']).reshape(-1,3)
    assert len(v)==len(n)==len(uv) and np.isfinite(v).all() and np.isfinite(n).all() and np.isfinite(uv).all()
    assert f.max()<len(v) and prim.get('mode',4)==4
    t=np.asarray(node.get('translation',[0.,0.,0.]))[[0,2,1]]*[1,-1,1]
    order=np.lexsort((v[:,2],v[:,1],v[:,0]))
    first=np.r_[True,(v[order[1:]]!=v[order[:-1]]).any(1)]
    idx=np.empty(len(v),np.uint32);idx[order]=first.cumsum()-1
    local=v[order[first]][:,[0,2,1]].astype(float)*[1,-1,1]
    woven=idx[f]
    good=np.empty(len(f),dtype=bool)
    surface=0.
    for i in range(0,len(f),180000):
        a,b,c=local[woven[i:i+180000].T]
        cross=np.cross(b-a,c-a)
        good[i:i+len(a)]=(cross!=0).any(1)
        surface+=.5*np.linalg.norm(cross,axis=1).sum()
    info=dict(sha256=record['sha256'],vertices=len(v),triangles=len(f),distinct_positions=len(local),images=images,
              materials=len(g['materials']),attributes=list(prim['attributes']),area_BU2=float(surface),
              zero_area=int((~good).sum()),blender_min=(local.min(0)+t).tolist(),blender_max=(local.max(0)+t).tolist(),
              size_BU=np.ptp(local,axis=0).tolist(),local_to_world_translation_BU=t.tolist(),axes='Blender XYZ')
    return f,woven[good],np.flatnonzero(good),local,t,info

def adjacency(f):
    n=len(f)
    key=np.empty((3,n),dtype=np.uint64)
    for i in range(3):
        a,b=f[:,i],f[:,(i+1)%3]
        key[i]=(np.minimum(a,b).astype(np.uint64)<<32)|np.maximum(a,b)
    key=key.ravel();ix=np.argsort(key).astype(np.uint32);key=key[ix]
    starts=np.r_[0,1+np.flatnonzero(key[1:]!=key[:-1])]
    degree=np.diff(np.r_[starts,len(key)])
    histogram={int(k):int(v) for k,v in zip(*np.unique(degree,return_counts=True))}
    pair=key[:-1]==key[1:]
    a,b=ix[:-1][pair],ix[1:][pair]
    boundary=ix[starts[degree==1]]%n
    del starts,degree,ix,pair,key
    bad=0
    for i in range(0,len(a),200000):
        def direction(idx):
            row,col=idx%n,idx//n
            return f[row,col]<f[row,(col+1)%3]
        bad+=int(np.sum(direction(a[i:i+200000])==direction(b[i:i+200000])))
    groups=components(n,a%n,b%n)
    labels,counts=np.unique(groups,return_counts=True)
    return dict(edge_incidence=histogram,components=len(labels),largest=sorted(map(int,counts),reverse=True)[:8],
                with_open_boundary=int(len(np.unique(groups[boundary]))),same_direction_pairs=bad),groups

class Cuts(Geometry):
    def __init__(self,p,g):
        self.p=p;self.g=g;self.basis=None
        self.z0=float(p[:,2].min());self.h=float(np.ptp(p[:,2]))
    def spans(self,r):
        z=self.z0+self.h*r
        try:loops=self.horizontal(z)
        except AssertionError:
            if not np.any(self.p[:,2]==z):raise
            loops=self.horizontal(z+self.h*1e-8)
        bounds=sorted([np.r_[a.min(0),a.max(0)] for a in loops if np.ptp(a[:,0])>.004*self.h],key=lambda b:b[0])
        return np.array(bounds)

def sections(p,g):
    cutter=Cuts(p,g);h=cutter.h
    dims=lambda a:np.array([a[:,2].max()-a[:,0].min(),a[:,3].max()-a[:,1].min()])
    trial=np.arange(.5251,.7301,.002)
    widths=np.array([dims(cutter.spans(r))[0] for r in trial])
    # Center of the contiguous narrow band around the minimum.
    middle=int(np.argmin(widths))
    i=j=middle
    while i>0 and widths[i-1]<=widths[middle]*1.003:i-=1
    while j<len(widths)-1 and widths[j+1]<=widths[middle]*1.003:j+=1
    wr=float((trial[i]+trial[j])*.5)
    wrist=cutter.spans(wr)
    hl=wr*h
    rows={}
    for ratio in (.28,.324,.36,.40,.45,.50,.55,.60,.80,.95,1.):
        spans=cutter.spans(wr*ratio)
        rows[str(ratio)]=dict(z_BU=cutter.z0+ratio*hl,loops=len(spans),ymin_xmin_ymax_xmax=spans.round(7).tolist(),
                              projected_gaps_over_hand_length=((spans[1:,0]-spans[:-1,2])/hl).round(6).tolist())
    return dict(axis='Z up, fingers down, projected gaps along +Y, not closest 3D distances',
                extent_BU=h,wrist_fraction=wr,length_BU=hl,forearm_fraction=1-wr,
                whole_y_span_over_hand_length=float(np.ptp(p[:,1])/hl),wrist_yx_widths_BU=dims(wrist).tolist(),
                equivalent_wrist_yx_at_00925_BU=(dims(wrist)*.0925/hl).tolist(),equivalent_arm_at_00925_BU=(h-hl)*.0925/hl,
                wrist_center_xyz=[float((wrist[:,1].min()+wrist[:,3].max())*.5),float((wrist[:,0].min()+wrist[:,2].max())*.5),cutter.z0+hl],rows=rows)

def main():
    f,g,ids,local,t,out=read()
    print('Input',len(f),len(local),out['size_BU'],out['zero_area'],flush=True)
    out['raw_index_graph']=adjacency(f)[0]
    graph,labels=adjacency(g)
    if set(graph['edge_incidence'])=={2} and graph["same_direction_pairs"]==0:
        fan,_=edge_graph(g,check_fans=True)
        graph.update(fans_per_position=fan["fans_per_position"],euler_characteristic=len(local)-graph['edge_incidence'][2]+len(g))
        assert fan['components']==graph['components']
    out['exact_xyz_excluding_zero_area']=graph
    order,count=np.unique(labels,return_counts=True)
    out['components_by_faces']=[]
    world=local+t
    for k in order[np.argsort(-count)[:10]]:
        subset=g[labels==k];points=world[np.unique(subset)]
        out['components_by_faces'].append(dict(faces=len(subset),min_BU=points.min(0).tolist(),max_BU=points.max(0).tolist()))
    if '--check-c01' in sys.argv:
        assert out['raw_index_graph']['components']==435 and graph['largest']==[4984064,10]
        print('C01 topology regression OK. No files written.')
        return
    print('Topology',graph,flush=True)
    (D/'geometry.json').write_text(json.dumps(out,indent=2)+'\n')
    if set(graph['edge_incidence'])=={2}:
        sampled=sections(world,g)
        (D/'sections.json').write_text(json.dumps(sampled,indent=2)+'\n')
        print('Cut results',sampled['forearm_fraction'],sampled['wrist_yx_widths_BU'],sampled['rows']['0.324'])
    else:print('Non-manifold edge or open boundary. Inspect before using closed loops.')

if __name__=='__main__':main()

