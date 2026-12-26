"""Geometry-based colour continuity on the assembled C26B neck only.
Call after apply_neck and all geometry/pose edits. Recompute for a new pose.
"""
import numpy as np
import hashlib
from pathlib import Path

ATTRIBUTE = 'A01 · Jaw continuity'


def _world_points(obj):
    mesh = obj.data
    xyz = np.empty((len(mesh.vertices),3),dtype=np.float32)
    mesh.vertices.foreach_get('co', xyz.ravel())
    m = np.asarray(obj.matrix_world,dtype=np.float32)
    return xyz @ m[:3,:3].T + m[:3,3]


def _jaw_tree(head, subset):
    from mathutils.bvhtree import BVHTree
    xyz = _world_points(head)
    me=head.data
    assert len(me.loops)==len(me.polygons)*3
    face=np.empty((len(me.polygons),3),dtype=np.int32)
    me.loops.foreach_get('vertex_index',face.ravel())
    face=face[subset['heads']]
    assert hashlib.sha256(face.tobytes()).hexdigest()==str(subset['head_topology'])
    indices,inverse=np.unique(face,return_inverse=True)
    tree=BVHTree.FromPolygons(xyz[indices].tolist(),inverse.reshape(-1,3).tolist(),all_triangles=True)
    return tree,len(face)


def apply_jaw(bpy, radius=.009, strength=.92, tint=(.781,.357,.289)):
    bpy.context.view_layer.update()
    scene=bpy.context.scene
    host=next(o for o in scene.objects if o.type=='MESH' and '红魔校服与腿靴' in o.name)
    head=next(o for o in scene.objects if o.type=='MESH' and len(o.data.vertices)==2477769)
    assert host.data.materials[22].name.endswith('| neck')
    pts=_world_points(host)
    with np.load(Path(__file__).with_name('jaw_subset.npz')) as subset:
        assert 0 < radius <= float(subset['radius_max'])
        # The original C26B vertex list excludes every vertex shared with the shirt.
        ids=subset['neck']
        assert (pts[ids].min(0)-radius >= subset['low']-1e-6).all()
        assert (pts[ids].max(0)+radius <= subset['high']+1e-6).all()
        tree,nf = _jaw_tree(head,subset)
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
        mask.label='A02 · D02 下颌实际距离'
        mask.location=(mix.location.x-270,mix.location.y-240)
    mix.label='A02 · 近下颌肤色过渡'
    # Blend physical skin pigments before the shared diffuse/emission branches.
    # Keep the existing diffuse, specular, lighting and contour response.
    mix.inputs[2].default_value=tuple(tint)+(1.,)
    ng.links.new(mask.outputs[2],mix.inputs[0])
    return dict(attribute=ATTRIBUTE, radius=radius, strength=strength, tint=list(tint),
                n_faces=int(nf),n_candidates=len(ids),n_weighted=int(np.count_nonzero(w)),max_weight=float(w.max()),
                sha256=hashlib.sha256(w.tobytes()).hexdigest())
