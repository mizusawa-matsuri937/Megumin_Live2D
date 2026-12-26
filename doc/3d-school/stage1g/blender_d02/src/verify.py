import bpy as b,numpy as np, math, hashlib, sys
from pathlib import Path
def sha(x):return hashlib.sha256(x).hexdigest()
path=Path(b.data.filepath)
import json
s=b.context.scene
assert s.name.startswith("D02")
obj=next(q for q in s.objects if q.type=='MESH')
me=obj.data
def arrayof(items,prop,shape,kind='f'):
    t=np.empty(shape,kind);items.foreach_get(prop,t.ravel());return t
v=arrayof(me.vertices,'co',(len(me.vertices),3))
f=arrayof(me.loops,'vertex_index',(len(me.polygons),3),'i')

destination=Path(sys.argv[sys.argv.index('--')+1])
assert s.frame_current==6 and s.camera.name.startswith('06')
assert not b.data.actions and not b.data.shape_keys and not obj.modifiers
assert not b.utils.blend_paths(absolute=False,packed=False)
base=next(q for q in b.data.scenes if q.name.startswith('D01'))
assert all(a.camera==q.camera for a,q in zip(sorted(base.timeline_markers,key=lambda n:n.frame),sorted(s.timeline_markers,key=lambda n:n.frame)))
assert s.world==base.world
assert {l for l in s.objects if l.type=='LIGHT'}=={l for l in base.objects if l.type=='LIGHT'}
control=next(q for q in base.objects if q.type=='MESH')
source=control.data
original=arrayof(source.vertices,'co',v.shape)
assert sha(original)=='cdee463c8d198739a6fe98c17cb998ffce5ebf03ac44eba697dcc85147fdcc0b'
assert np.array_equal(f,arrayof(source.loops,'vertex_index',f.shape,'i'))
uv=lambda m:sha(arrayof(m.uv_layers[0].uv,'vector',(len(m.loops),2)))
assert uv(me)==uv(source)
def materials(q):
    nodes=q.active_material.node_tree.nodes
    regions=sorted([sha(n.image.packed_file.data) for n in nodes if n.type=='TEX_IMAGE'])
    controls=sorted((n.label,tuple(str(i.default_value) if i.type=='VALUE' else tuple(i.default_value) for i in n.inputs if not i.is_linked)) for n in nodes if n.type=='GROUP')
    assert len(regions)==2 and len(controls)==4
    return regions,controls
assert materials(obj)==materials(control)
changed=(original!=v).any(axis=1)
affected=f[changed[f].any(axis=1)]
def normals(q):
    pts=q[affected].astype('d')
    return np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
n0=normals(original);n1=normals(v)
assert np.isfinite(v).all() and np.all(v[:,1]==original[:,1])
ratio=np.sum(n1*n0,axis=1)/np.sum(n0*n0,axis=1)
assert np.all(ratio>.90) and np.all(ratio<1.10)
audit={'blender':b.app.version_string,'location_digest_D01':sha(original),'location_digest_D02':sha(v),
       'vertices':len(v),'triangles':len(f),'modified_vertices':int(changed.sum()),'affected_faces':len(affected),
       'bounds_changed':[original[changed].min(0).tolist(),original[changed].max(0).tolist()],
       'max_shift':float(np.linalg.norm(v-original,axis=1).max()),'signed_area_ratio':[float(ratio.min()),float(ratio.max())],
       'reversed_or_collapsed':int(np.count_nonzero(ratio<=0)),
       'uv_match':True,'indices_match':True,'material_controls_match':True,'texture_hashes':materials(obj)[0]}
x,y,z=original.T
near=(x>.120)&(x<.268)&(abs(y)<.104)&(z<.438)&(z>.347)
assert near[affected].all()
lookup=np.full(len(near),-1,'i');lookup[near]=np.arange(int(near.sum()))
f=lookup[f[near[f].all(axis=1)]]
v0=original[near].astype('d')*1000;v1=v[near].astype('d')*1000
ref=1350/1065
def sd(a):return np.sin(np.deg2rad(a))
def cd(a):return np.cos(np.deg2rad(a))
def outline(v, yaw=0, pitch=25, step=.25, radius=77,center=216,side=False):
    x,y,z=v.T
    width=y*cd(yaw)-(x-center)*sd(yaw)
    height=z*cd(pitch)-(x*cd(yaw)+y*sd(yaw))*sd(pitch)
    if side:width,height=z-375,-x
    a=f.ravel();b=f[:,[1,2,0]].ravel()
    good=width[a]<width[b]
    a=a[good];b=b[good]
    low=np.ceil(width[a]/step).astype(int)
    high=np.floor(width[b]/step).astype(int)
    rep=np.maximum(0,high-low+1)
    edge=np.repeat(np.arange(len(a)),rep)
    ia=a[edge];ib=b[edge]
    cols=np.arange(len(ia))+np.repeat(low+rep-np.cumsum(rep),rep)
    t=(cols*step-width[ia])/(width[ib]-width[ia])
    val=height[ia]+t*(height[ib]-height[ia])
    R=round(radius/step);valid=np.abs(cols)<=R
    inds=cols[valid]+R
    h=np.full(2*R+1,1.e5)
    np.minimum.at(h,inds,val[valid])
    pick=np.full(2*R+1,0,dtype=int)
    win=valid.copy();win[valid]=val[valid]<=h[inds]
    pick[cols[win]+R]=np.where(win)[0]
    p=v[ia[pick]]*(1-t[pick,None])+v[ib[pick]]*t[pick,None]
    return np.arange(-R,R+1)*step,h,p

def displacement(h1,h2,step=.05):
    # Distance to the other outline instead of vertical distance on steep slopes.
    good=(h1<1e4)&(h2<1e4)
    def one(a,b):
        d=(a-b)**2
        n=int(np.ceil(max(abs(a[good]-b[good]))/step))+2
        for j in range(1,n):
            d[:-j]=np.minimum(d[:-j],(a[:-j]-b[j:])**2+(j*step)**2)
            d[j:]=np.minimum(d[j:],(a[j:]-b[:-j])**2+(j*step)**2)
        return float(np.sqrt(d[good]).max()*ref)
    return max(one(h1,h2),one(h2,h1))
proj={}
for key,yaw,pit,side in [('front',0,0,False),('m45',-45,0,False),('p45',45,0,False),
                         ('up',0,25,False),('down',0,-25,False),('check',-13,-14,False),('m30',-30,0,False),('p30',30,0,False)]:
    u,h0,_=outline(v0,yaw,pit,.05,76,216,side)
    _,h1,_=outline(v1,yaw,pit,.05,76,216,side)
    proj[key]=round(displacement(h0,h1),4)
    if key=='up':
        def sample(h,r):return float((np.interp(r,u,h)+np.interp(-r,u,h))*.5)
        def slopes(h):
            y=np.array([sample(h,i) for i in range(0,41,4)])
            return (np.diff(y)/4).round(3).tolist()
        audit['up_recession_px']=float((h1.min()-h0.min())*ref)
        audit['up_prominence_reduction_px_at_28']=float((sample(h0,28)-h0.min()-sample(h1,28)+h1.min())*ref)
        audit['up_slope_per_5px']={'D01':slopes(h0),'D02':slopes(h1)}
# Profile on both left/right uses the same XZ projection. Compute the distance
# between the two curves using their support values for all lower-facing normals.
def profile(q):
    x,y,z=q.T
    return np.asarray([np.min(z*cd(a)-x*sd(a)) for a in np.arange(0,70.1,.10)])
proj['both_profiles_support']=round(float(np.max(abs(profile(v0)-profile(v1)))*ref),4)
audit['local_silhouette_shift_px_at_1350h']=proj
print(audit,flush=True)
destination.write_text(json.dumps(audit,indent=2)+'\n')
