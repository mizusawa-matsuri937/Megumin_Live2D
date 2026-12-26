"""Test E01 display coverage without masking or deleting any skin.
Blender --background --factory-startup -P coverage.py
The garment-to-cage correspondence comes from actual mesh attributes set by
outfit.body_parts. No original full-size Blender file is opened.
"""
from pathlib import Path
from collections import Counter,defaultdict
import bpy,numpy as np
import sys,json,hashlib
here=Path(__file__).resolve().parent
E=here.parents[1]
sys.path.insert(0,str(E/'src'))
import outfit,hair_check

def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()

def obj_data(o):
    me=o.data
    p=np.empty(len(me.vertices)*3,'f')
    me.vertices.foreach_get('co',p)
    f=np.array([list(poly.vertices) for poly in me.polygons],'i')
    n=np.array([list(poly.normal) for poly in me.polygons])
    return p.reshape(-1,3),f,n

def face_ids(o,name):
    m=o.data
    a=m.attributes[name]
    assert a.domain=='FACE' and a.data_type=='INT'
    arr=np.empty(len(m.polygons),'i')
    a.data.foreach_get('value',arr)
    return arr

def edges(F):
    table=defaultdict(list)
    for j,(a,b,c,d) in enumerate(F):
        for u,v in [(a,b),(b,c),(c,d),(d,a)]:
            table[tuple(sorted((int(u),int(v))))].append(j)
    return table

def openings(table,vertices,what):
    # Polygon strips at the collar, hem, sleeves, waistband and both legs.
    adj=defaultdict(set)
    for (a,b),faces in table.items():
        if len(faces)==1:
            adj[a].add(b);adj[b].add(a)
    assert all(len(x)==2 for x in adj.values())
    todo=set(adj)
    result={}
    while todo:
        root=min(todo);seq=[root];todo.remove(root)
        while True:
            others=sorted(adj[seq[-1]] & todo)
            if not others: break
            seq.append(others[0]); todo.remove(others[0])
        assert seq[-1] in adj[root]
        xyz=vertices[seq]; c=xyz.mean(0); perimeter=np.linalg.norm(xyz-np.roll(xyz,1,0),axis=1).sum()
        side='L' if c[1]>0 else 'R'
        if what=='shirt':
            name=('sleeve.'+side if abs(c[1])>.075 else 'neck' if c[2]>.84 else 'hem')
        else:
            name=('leg.'+side if abs(c[1])>.03 else 'belt')
        assert name not in result
        result[name]=dict(vertices=seq,perimeter_BU=float(perimeter),center_BU=c.tolist())
    return result

def measure(mode):
    col=bpy.data.collections.new('Coverage '+mode)
    bpy.context.scene.collection.children.link(col)
    body,shirt,shorts=outfit.body_parts(col,mode,outfit.palette())
    bpy.context.view_layer.update()
    v,f,n=obj_data(body)
    regions=face_ids(body,'E01 Region')
    assert all(len(x)==2 for x in edges(f).values())
    lookup={'shirt':shirt,'shorts':shorts}
    supported=np.load(E/f'work/support_{mode}.npz')
    output={};arrays={'region_by_face':regions}
    rest=[]
    for key,obj in [('body',body),*lookup.items()]:
        dg=bpy.context.evaluated_depsgraph_get()
        real=obj.evaluated_get(dg)
        v1,f1,_=hair_check._mesh(real)
        assert np.array_equal(supported[key+'_f'],f1)
        assert np.max(np.abs(supported[key+'_v']-v1))<1e-6
        rest.append(dict(object=key,vertex_count=len(v1),triangle_count=len(f1),vertices_sha256=sha(v1),faces_sha256=sha(f1)))
    for key,obj in lookup.items():
        vv,ff,nn=obj_data(obj)
        ids=face_ids(obj,'Cage Face')
        assert len(np.unique(ids))==len(ids) and ids.min()>=0 and ids.max()<len(f)
        map_v={}
        for i,j in zip(ff,f[ids]):
            for a,b in zip(i,j):
                assert map_v.setdefault(int(a),int(b))==b
        assert len(map_v)==len(vv) and len(set(map_v.values()))==len(vv)
        idx=np.array([map_v[j] for j in range(len(vv))],'i')
        assert np.array_equal(idx[ff],f[ids])
        cos=(n[ids]*nn).sum(1)
        assert cos.min()>0 and np.min(np.linalg.norm(vv-v[idx],axis=1))>0
        table=edges(ff);op=openings(table,vv,key)
        assert len(op)==(4 if key=='shirt' else 3)
        # Two face rings measured along adjacent edges. Preserve every opening.
        neighbor=defaultdict(set);rim=set()
        for owners in table.values():
            if len(owners)==1:rim.update(owners)
            else:
                assert len(owners)==2
                a,b=owners;neighbor[a].add(b);neighbor[b].add(a)
        protected=rim.union(*(neighbor[j] for j in rim))
        guard=np.zeros(len(f),bool)
        guard[ids[sorted(protected)]]=True
        fits=np.zeros(len(f),bool);fits[ids]=True
        safe=fits & ~guard
        assert not np.any(safe & guard) and np.all(guard<=fits)
        arrays[key+'_control_vertices']=vv
        arrays[key+'_control_faces']=ff
        arrays[key+'_cage_face']=ids
        arrays[key+'_cage_vertex']=idx
        arrays[key+'_guard']=guard
        arrays[key+'_interior']=safe
        anchors={}
        # Four reproducible control-cage samples per actual edge. They are
        # registration references, not pins. Hem and cuffs remain unpinned.
        for tag,opening in op.items():
            boundary=np.asarray(opening['vertices'])
            for direction,axis,sign in [('front',0,1),('back',0,-1),('left',1,1),('right',1,-1)]:
                j=int(boundary[np.argmax(vv[boundary,axis]*sign)])
                u=int(idx[j])
                z=np.array(body.data.vertices[u].normal)
                z=z/np.linalg.norm(z)
                x=np.cross([0.,0.,1.] if abs(z[2])<.95 else [1.,0.,0.],z)
                x=x/np.linalg.norm(x)
                R=np.array([x,np.cross(z,x),z])
                assert abs(np.linalg.det(R)-1)<1e-6
                p=v[u].astype(float);q=vv[j].astype(float);offset=R@(q-p)
                assert np.linalg.norm(p+R.T@offset-q)<1e-9
                anchors[tag+'.'+direction]=dict(garment_vertex=j,body_vertex=u,
                  body_xyz=p.tolist(),garment_xyz=q.tolist(),frame_rows_xyz=R.tolist(),
                  initial_delta_local=offset.tolist())
        output[key]=dict(inner_to_body='Cage Face',face_count=len(ids),vertex_count=len(vv),edge_anchors=anchors,
          coverage_region_counts={int(i):int(q) for i,q in sorted(Counter(regions[ids]).items())},
          face_map_sha256=sha(ids),corner_correspondence=True,minimum_normal_cosine=float(cos.min()),
          boundary_edges=sum(len(e['vertices']) for e in op.values()),openings=op,
          open_edge_guard_faces=int(guard.sum()),interior_candidate_faces=int(safe.sum()),
          solidity=dict(offset=float(obj.modifiers[-1].offset),thickness_BU=float(obj.modifiers[-1].thickness)))
    def mask(keys):
        a=np.zeros(len(f),bool)
        for key in keys: a|=arrays[key+'_interior']
        return a
    path=[[],['shirt'],['shirt','shorts'],['shorts'],[],['shorts','shirt'],[]]
    tests=[dict(keys=seq,mask_sha256=sha(mask(seq)),candidate_faces=int(mask(seq).sum())) for seq in path]
    assert tests[0]['mask_sha256']==tests[4]['mask_sha256']==tests[6]['mask_sha256']
    assert tests[2]['mask_sha256']==tests[5]['mask_sha256']
    assert not np.any(mask([]))
    new_v,new_f,_=obj_data(body)
    assert np.array_equal(v,new_v) and np.array_equal(f,new_f)
    assert all(q.type=='SUBSURF' for q in body.modifiers)
    np.savez_compressed(here/f'masks_{mode}.npz',**arrays)
    report=dict(cage=dict(vertices=len(v),faces=len(f),vertex_sha256=sha(v),faces_sha256=sha(f),
        region_sha256=sha(regions),area_count_by_region={int(i):int(q) for i,q in sorted(Counter(regions).items())}),
        evaluated=rest,pieces=output,round_trip=tests,restored=True,
        other_layer_may_cover_own_guard=int(((arrays['shirt_guard']&arrays['shorts_interior'])|
                                             (arrays['shorts_guard']&arrays['shirt_interior'])).sum()),
        n_faces_hidden_in_scene=0)
    return report

if __name__=='__main__':
    d={mode:measure(mode) for mode in 'KS'}
    assert d['K']['cage']['faces_sha256']==d['S']['cage']['faces_sha256']
    assert d['K']['cage']['region_sha256']==d['S']['cage']['region_sha256']
    assert d['K']['cage']['vertex_sha256']!=d['S']['cage']['vertex_sha256']
    d['scope']='按真实控制网格与衣片构造静态候选覆盖区，只检查数据往返。工程、渲染及身体母体始终保留所有面。动作与穿透另测。'
    (here/'coverage.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    for mode in 'KS':
        print(mode,d[mode]['cage'])
        print({n:(p['face_count'],p['open_edge_guard_faces'],p['interior_candidate_faces'],p['minimum_normal_cosine'],list(p['openings'])) for n,p in d[mode]['pieces'].items()})
        print([r['candidate_faces'] for r in d[mode]['round_trip']],d[mode]['other_layer_may_cover_own_guard'])
