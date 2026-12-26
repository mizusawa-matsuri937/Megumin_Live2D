"""Offline examination of a single H02 decoded GLB. No scene or triangle output.

Run python3 -B check_hand.py <path/to/uncompressed/H02.glb>.
No service calls or source writes. Coordinates (right, dorsal, proximal) are
relative to the model's full vertical span. Projection assumption is configurable.
"""
from pathlib import Path
import argparse, hashlib, json, struct, time
import numpy as np

HERE=Path(__file__).resolve().parent
STAGE=HERE.parent
TARGET=0.0925
LONG=('little','ring','middle','index')
ALL=LONG+('thumb',)

def sha(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def load_input(path):
    path=path.resolve()
    if STAGE not in path.parents or path.suffix.lower()!='.glb':
        raise ValueError('Expected a local stageC2-3 H02 GLB')
    with path.open('rb') as fp:
        h=fp.read(20)
        magic,version,size,n,kind=struct.unpack('<4sIII4s',h)
        assert magic==b'glTF' and version==2 and size==path.stat().st_size and kind==b'JSON'
        doc=json.loads(fp.read(n))
        n,kind=struct.unpack('<I4s',fp.read(8))
        assert kind==b'BIN\0' and fp.tell()+n<=size
        offset=fp.tell()
    if 'EXT_meshopt_compression' in doc.get('extensionsUsed',[]):
        raise ValueError('Provide the decoded compatible GLB, not the compressed export.')
    def mapped(idx):
        acc=doc['accessors'][idx]
        assert 'sparse' not in acc
        view=doc['bufferViews'][acc['bufferView']]
        assert view.get('buffer',0)==0
        dtype=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[acc['componentType']])
        columns={'SCALAR':1,'VEC3':3}[acc['type']]
        stride=view.get('byteStride',columns*dtype.itemsize)
        start=view.get('byteOffset',0)+acc.get('byteOffset',0)
        assert start+(acc['count']-1)*stride+columns*dtype.itemsize<=n
        buf=np.memmap(path,'u1','r',offset=offset,shape=n)
        return np.ndarray((acc['count'],columns),dtype=dtype,buffer=buf,
                          strides=(stride,dtype.itemsize),offset=start)
    def node_matrix(node):
        if 'matrix' in node:
            return np.asarray(node['matrix']).reshape(4,4).T
        x,y,z,w=node.get('rotation',[0.,0.,0.,1.])
        rot=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                      [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                      [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
        m=np.eye(4)
        m[:3,:3]=rot*np.asarray(node.get('scale',[1.,1.,1.]))
        m[:3,3]=node.get('translation',[0.,0.,0.])
        return m
    parts=[]
    def scan(node_index,parent):
        node=doc['nodes'][node_index]
        matrix=parent@node_matrix(node)
        if 'mesh' in node:
            assert 'skin' not in node
            for prim in doc['meshes'][node['mesh']]['primitives']:
                assert prim.get('mode',4)==4 and 'targets' not in prim
                v=mapped(prim['attributes']['POSITION'])
                assert v.dtype.kind=='f'
                f=mapped(prim['indices']).reshape(-1,3) if 'indices' in prim else np.arange(len(v)).reshape(-1,3)
                assert f.max()<len(v)
                parts.append((v@matrix[:3,:3].T+matrix[:3,3],f))
        for child in node.get('children',[]):scan(child,matrix)
    for node_index in doc['scenes'][doc.get('scene',0)]['nodes']:
        scan(node_index,np.eye(4))
    assert parts
    if len(parts)==1:
        return *parts[0],1
    starts=np.cumsum([0]+[len(p) for p,_ in parts[:-1]])
    return np.concatenate([v for v,_ in parts]),np.concatenate([f+offset for offset,(_,f) in zip(starts,parts)]),len(parts)

def axis(key):
    return np.eye(3)['XYZ'.index(key[-1].upper())]*(-1 if key.startswith('-') else 1)

def frame(world,front,up):
    d=axis(front)
    s=axis(up)
    assert not d@s
    a=np.column_stack([np.cross(s,d),d,s])
    local=world@a
    span=np.ptp(local,axis=0)
    anchor=(local.min(0)+local.max(0))/2
    anchor[2]=local[:,2].min()
    scale=span[2]
    def blender(q):
        v=a@(q*scale+anchor)
        return [v[0],-v[2],v[1]]
    return (local-anchor)/scale,span,blender

def weld(p,f):
    # Sorted by longitudinal distance first. Exact UV seam closure only.
    order=np.lexsort((p[:,0],p[:,1],p[:,2]))
    q=p[order]
    first=np.r_[True,(q[1:]!=q[:-1]).any(1)]
    index=np.empty(len(p),dtype=np.uint32)
    index[order]=np.cumsum(first)-1
    q=q[first]
    t=index[f]
    keep=np.ones(len(f),dtype=bool)
    for i in range(0,len(f),150000):
        tri=t[i:i+150000]
        # Test exact degeneracy in original coordinate ratios.
        x,y,z=q[tri.T]
        keep[i:i+len(tri)]=(np.cross(y-x,z-x)!=0).any(1)
    return q,t[keep],int((~keep).sum())

def edges_of(t,p,full=True):
    # Key = upper vertex then lower vertex. Welded ids increase in s order.
    raw=np.empty(3*len(t),dtype=np.uint64)
    for slot,(i,j) in enumerate(((0,1),(1,2),(2,0))):
        hi=np.maximum(t[:,i],t[:,j]).astype(np.uint64)
        lo=np.minimum(t[:,i],t[:,j]).astype(np.uint64)
        raw[slot*len(t):(slot+1)*len(t)]=(hi<<32)|lo
    raw.sort()
    start=np.r_[0,1+np.flatnonzero(raw[1:]!=raw[:-1])]
    cnt=np.diff(np.r_[start,len(raw)])
    def bounds(mask):
        if not np.any(mask):return None
        key=raw[start[mask]]
        idx=np.r_[key>>32,key&0xffffffff]
        xyz=p[idx]
        return [xyz.min(0),xyz.max(0)]
    out={'vertex_count':len(p),'triangles':len(t),'edges':len(cnt),
         'boundary_edges':int((cnt==1).sum()),'edges_with_over_2_faces':int((cnt>2).sum()),
         'boundary_bounds':bounds(cnt==1) if full else None,
         'over_2_bounds':bounds(cnt>2) if full else None,
         'euler_v_minus_e_plus_f':len(p)-len(cnt)+len(t)}
    if not full:return out
    keys=raw[start]
    del raw,start,cnt
    return out,keys

def roots_in_order(edges,p):
    """Distal-to-proximal filtration. Track substantial born components as fingers."""
    parent=np.arange(len(p),dtype=np.int32).tolist()
    size=[1]*len(p)
    stations=p[:,2]
    born=stations.tolist()
    records=[]
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for j in range(0,len(edges),130000):
        block=edges[j:j+130000]
        for hi,lo in zip((block>>32).tolist(),(block&0xffffffff).tolist()):
            u,v=root(hi),root(lo)
            if u==v:continue
            if u>v:u,v=v,u
            if size[v]>=40 and born[hi]-born[v]>.002:
                records.append((u,v,hi,size[v],born[hi]-born[v]))
            parent[v]=u
            size[u]+=size[v]
    ids=[i for i,x in enumerate(parent) if x==i and size[i]>1]
    ids.sort(key=lambda i:-size[i])
    return records,ids,size,parent

def find_fingers(records,p,blender):
    # A peak must be large, distal, and persist for >=2.5% of the whole shape.
    prominent=[r for r in records if r[-1]>=.025 and r[3]>=250 and p[r[1],2]<.50]
    tips={j for r in prominent for j in r[:2]}
    report={'major_distal_peak_count':len(tips),
         'secondary_births':len(records)-len(prominent),
         'substantial_births':[{'winning_tip':p[u],'other_tip':p[v],'merge_s':p[hi,2],
            'merged_vertices':sz,'prominence':length} for u,v,hi,sz,length in prominent[:12]]}
    if len(tips)!=5:return report,{}
    ordered=sorted(tips,key=lambda i:p[i,0])
    finger_names=ALL if np.argmax(p[ordered,2])==4 else tuple(reversed(ALL))
    labels=dict(zip(ordered,finger_names))
    report['label_order_screen_left_to_right']=list(finger_names)
    report['shortest_branch_on_outer_side']=np.argmax(p[ordered,2]) in (0,4)
    report['tips']={labels[i]:{'local':p[i],'blender':blender(p[i])} for i in ordered}
    groups={j:{labels[j]} for j in ordered}
    joins=[]
    for u,v,k,n,prom in prominent:
        before=sorted(groups[u],key=ALL.index)
        other=sorted(groups[v],key=ALL.index)
        joins.append({'branches':[before,other],'s':p[k,2],'local':p[k],'blender':blender(p[k])})
        groups[u]|=groups[v]
    report['joins']=joins
    return report,{labels[i]:p[i] for i in ordered}

def make_sectioner(p,faces):
    # Hold only the min/max z range for full triangles. Intersections are local to each station.
    low=np.empty(len(faces),float)
    high=np.empty(len(faces),float)
    for start in range(0,len(faces),200000):
        block=faces[start:start+200000]
        heights=p[block,2]
        low[start:start+len(block)]=heights.min(1)
        high[start:start+len(block)]=heights.max(1)
    def cut(s):
        f=faces[(low<=s)&(s<high)]
        active=p[f,2]<=s
        sel=active!=np.roll(active,1,axis=1)
        i=f[sel]
        j=np.roll(f,1,axis=1)[sel]
        key=np.minimum(i,j).astype(np.uint64)*len(p)+np.maximum(i,j)
        key,back=np.unique(key,return_inverse=True)
        a=key//len(p)
        b=key%len(p)
        t=(s-p[a,2])/(p[b,2]-p[a,2])
        xy=p[a,:2]+t[:,None]*(p[b,:2]-p[a,:2])
        adj=[[] for _ in key]
        for i,j in back.reshape(-1,2).tolist():
            adj[i].append(j)
            adj[j].append(i)
        open_count=0
        loops=[]
        for v in sorted(range(len(adj)),key=lambda k:len(adj[k])):
            if not adj[v]:continue
            route=[v]
            while adj[route[-1]]:
                u=adj[route[-1]].pop()
                adj[u].remove(route[-1])
                route.append(u)
                if u==v:break
            if route[-1]==v:
                q=xy[route]
                loops.append(q)
            else:open_count+=1
        return sorted(loops,key=lambda q:q[:,0].min()),open_count
    return cut

def outline(q):
    return (q.min(0)+q.max(0))/2,np.ptp(q,axis=0)

def area(q):
    return abs(((q[:-1,0]*q[1:,1])-(q[:-1,1]*q[1:,0])).sum()/2)

def gap(x,y):
    def directed(x,y):
        q=y[:-1]
        v=np.diff(y,axis=0)
        denom=np.maximum(1.e-24,(v*v).sum(axis=1))
        dist=np.inf
        for j in range(0,len(x),64):
            d=x[j:j+64,None,:]-q
            t=np.clip((d*v).sum(2)/denom,0,1)
            dist=min(dist,((d-t[:,:,None]*v)**2).sum(axis=2).min())
        return np.sqrt(dist)
    return min(directed(x,y),directed(y,x))

def before_arm(cut,blender):
    # Same height band as the original image analysis, measured from the forearm end.
    samples=[]
    for s in np.arange(.52,.75001,.005):
        loops,opened=cut(float(s))
        if not loops:continue
        q=max(loops,key=area)
        m,w=outline(q)
        samples.append((s,w[0],w[1],m))
    if not samples:
        raise ValueError('No valid sections across the expected wrist band')
    min_w=min(q[1] for q in samples)
    near=[q[0] for q in samples if q[1]<min_w+.0007]
    wrist=float(np.mean(near))
    factor=TARGET/wrist
    def sample(s):
        loops,opened=cut(s)
        if not loops:return {'s':s,'closed':0,'open':opened}
        q=max(loops,key=area)
        m,w=outline(q)
        return {'s':s,'closed':len(loops),'open':opened,'width_depth':w,'center_blender':blender(np.r_[m,s]),
                'perimeter':np.linalg.norm(np.diff(q,axis=0),axis=1).sum(),'width_depth_if_H_0.0925_BU':w*factor}
    return wrist,{'min_width_band_s':[min(near),max(near)],'wrist':sample(wrist),
         'arm_extension_if_H_0.0925_BU':(1-wrist)*factor,
         'if_scaled_to_H_0.0925_BU':{f'{s:.4f}':sample(s/factor) for s in [.09,.0925,.095,.11,.12,.13,.14] if s/factor<1},
         'near_connector':[sample(s) for s in [.85,.95,.985,.995,.999]]}

def analyze_sections(cut,wrist,tips):
    def sig(s):
        loops,opened=cut(s)
        primary=[q for q in loops if np.ptp(q,0).max()>.003]
        out={'s':s,'closed':len(loops),'open':opened,'substantial':len(primary),
             'width_depth':[outline(q)[1] for q in primary[:8]]}
        if len(primary)>1 and len(primary)<=7:
            out['outline_gap']=[q[:,0].min()-p[:,0].max() for p,q in zip(primary,primary[1:])]
            out['section_gap']=[gap(p,q) for p,q in zip(primary,primary[1:])]
        return out
    stations=[.16,.18,.2,.215,.230,.24,.25,.265,.28,.3,.32,.35,.38,.40,.43,.45]
    report={'fixed_stations':[sig(s) for s in stations],
            'if_scaled_to_H_0.0925_BU':{f'{s:.4f}':sig(s/TARGET*wrist) for s in [.025,.03,.034,.036,.038,.05,.052,.057,.060]}}
    if len(tips)!=5:return report
    profile={}
    for name,pt in tips.items():
        rows={}
        for offset in [.001,.002,.004,.008]:
            s=pt[2]+offset/TARGET*wrist
            rings,_=cut(s)
            good=[q for q in rings if np.ptp(q,0).max()>.002]
            if good:
                q=min(good,key=lambda r:np.linalg.norm(outline(r)[0]-pt[:2]))
                rows[f'{offset:.4f}']=np.ptp(q,axis=0)*TARGET/wrist
        info={'width_depth_BU_at_offset':rows}
        if '0.0020' in rows and '0.0080' in rows:
            info['depth_2_to_8_ratio']=rows['0.0020'][1]/rows['0.0080'][1]
        profile[name]=info
    report['terminal_sections_if_H_0.0925_BU']=profile
    return report

def compact(v):
    if isinstance(v,(bool,np.bool_)):return bool(v)
    if isinstance(v,(int,np.integer)):return int(v)
    if isinstance(v,(float,np.floating)):return round(float(v),8)
    if isinstance(v,np.ndarray):return compact(v.tolist())
    if isinstance(v,dict):return {str(k):compact(value) for k,value in v.items()}
    if isinstance(v,(tuple,list)):return [compact(q) for q in v]
    return v

def inspect(path,front,up):
    digest=sha(path)
    world,t,npieces=load_input(path)
    p,span,blender=frame(world,front,up)
    del world
    report={'file':str(path.relative_to(STAGE)),'sha256':digest,'primitive_count':npieces,
        'gltf_dorsal_axis_assumption':front,'gltf_proximal_axis_assumption':up,
        'extents_width_depth_length':span,'fractions':'s=0 at longest fingertip, 1 at upper forearm. All sections in fractions of full component height unless explicitly BU. Local axes point toward screen right, the dorsal observer and wrist. Blender coordinates are original input units.',
        'index_mesh':edges_of(t,p,full=False)}
    q,f,degenerate=weld(p,t)
    del p,t
    report['zero_area_after_exact_weld']=degenerate
    welded,edges=edges_of(f,q)
    report['exact_position_mesh']=welded
    print('Topology',welded,flush=True)
    records,components,sizes,roots=roots_in_order(edges,q)
    del edges
    report['surface_components']=len(components)
    report['largest_component_vertex_counts']=[sizes[k] for k in components[:12]]
    report['unused_vertices_after_zero_area_removed']=len(q)-sum(sizes[k] for k in components)
    del roots,sizes
    branches,tips=find_fingers(records,q,blender)
    report['branches']=branches
    print('Major distal peaks',len(tips),'components',len(components),flush=True)
    cut=make_sectioner(q,f)
    wrist,arm=before_arm(cut,blender)
    report['arm']=arm
    report['sections']=analyze_sections(cut,wrist,tips)
    report['interpretation_limits']=[
        'Coincident positions only. UV seams can account for raw index boundary edges. This is not full nonmanifold vertex or self-intersection certification.',
        'Digit names assume an aligned dorsal view with fingers down. Confirm orientation visually. A long-lived distal branch is an analytical candidate, not biological segmentation.',
        'Same-plane nearest distances do not certify full 3D clearance or motion. Their 2D projected gaps may differ.',
        'The wrist station is an estimate from the narrowest transverse band. BU values using H=0.0925 are proposed fit scales, not the original units.']
    assert digest==sha(path)
    return compact(report)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path',type=Path)
    ap.add_argument('--front',default='+X',help='glTF axis toward dorsal observer, e.g. +X')
    ap.add_argument('--up',default='+Y',help='glTF axis toward the forearm, e.g. +Y')
    ap.add_argument('--out',default='hand_geometry.json')
    args=ap.parse_args()
    out=(HERE/args.out).resolve()
    assert out.parent==HERE and out.suffix=='.json'
    path=args.path.resolve()
    assert STAGE in path.parents
    t0=time.monotonic()
    data=inspect(path,args.front,args.up)
    raw=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    if out.exists():
        assert raw==out.read_text(), 'Existing output differs; choose a new --out'
    else:
        out.write_text(raw)
    print(out.name,'seconds',round(time.monotonic()-t0,1))

if __name__=='__main__':
    main()

