"""Geometry-based colour continuity on the assembled C26B neck only.
Call after apply_neck and all geometry/pose edits. Recompute for a new pose.
"""
import numpy as np
import hashlib

ATTRIBUTE = 'A01 · Jaw continuity'


def _world_points(obj):
    mesh = obj.data
    xyz = np.empty((len(mesh.vertices),3),dtype=np.float32)
    mesh.vertices.foreach_get('co', xyz.ravel())
    m = np.asarray(obj.matrix_world,dtype=np.float32)
    return xyz @ m[:3,:3].T + m[:3,3]


def _jaw_tree(head):
    from mathutils.bvhtree import BVHTree
    xyz = _world_points(head)
    # D02 underside only. Exclude the posterior haircut and the hanging locks.
    x,y,z=xyz.T
    keep=(x>.059)&(x<.118)&(np.abs(y)<.033)&(z>.948)&(z<.999)
    me=head.data
    assert len(me.loops)==len(me.polygons)*3
    face=np.empty((len(me.polygons),3),dtype=np.int32)
    me.loops.foreach_get('vertex_index',face.ravel())
    face=face[keep[face[:,0]] & keep[face[:,1]] & keep[face[:,2]]]
    indices=np.flatnonzero(keep)
    remap=np.full(len(xyz),-1,dtype=np.int32)
    remap[indices]=np.arange(len(indices))
    tree=BVHTree.FromPolygons(xyz[indices].tolist(),remap[face].tolist(),all_triangles=True)
    return tree,len(face)


def apply_jaw(bpy, radius=.009, strength=.92, tint=(.781,.357,.289)):
    bpy.context.view_layer.update()
    scene=bpy.context.scene
    host=next(o for o in scene.objects if o.type=='MESH' and '红魔校服与腿靴' in o.name)
    head=next(o for o in scene.objects if o.type=='MESH' and len(o.data.vertices)==2477769)
    tree, nf = _jaw_tree(head)
    pts = _world_points(host)
    x,y,z=pts.T
    ids=np.flatnonzero((x>.045)&(x<.101)&(np.abs(y)<.024)&(z>.946))
    w=np.zeros(len(pts),dtype=np.float32)
    for i in ids:
        q,_,_,dist=tree.find_nearest(pts[i].tolist(),radius)
        if q is None:
            continue
        t=max(0.,min(1.,1.-dist/radius))
        w[i]=strength*t*t*(3.-2.*t)
    assert w.max()>.75*strength and np.count_nonzero(w)>100
    attr=host.data.attributes.get(ATTRIBUTE)
    if attr is None:
        attr=host.data.attributes.new(ATTRIBUTE,'FLOAT','POINT')
    attr.data.foreach_set('value',w)
    host.data.update()
    ng=bpy.data.node_groups['C26B · neck']
    mix=ng.nodes['Complexion · Soft fit end']
    mask=ng.nodes.get(ATTRIBUTE)
    if mask is None:
        mask=ng.nodes.new('ShaderNodeAttribute')
        mask.name=ATTRIBUTE
        mask.attribute_name=ATTRIBUTE
        mask.label='A01 · D02 下颌实际距离'
        mask.location=(mix.location.x-270,mix.location.y-240)
    mix.label='A01 · 近下颌肤色过渡'
    # Blend physical skin pigments before the shared diffuse/emission branches.
    # Keep the existing diffuse, specular, lighting and contour response.
    mix.inputs[2].default_value=tuple(tint)+(1.,)
    ng.links.new(mask.outputs[2],mix.inputs[0])
    return dict(attribute=ATTRIBUTE, radius=radius, strength=strength, tint=list(tint),
                n_faces=int(nf),n_weighted=int(np.count_nonzero(w)),max_weight=float(w.max()),
                sha256=hashlib.sha256(w.tobytes()).hexdigest())
