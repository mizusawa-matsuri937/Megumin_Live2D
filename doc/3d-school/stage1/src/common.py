"""Small shared mesh primitives. Dimensions enter in mm; the saved data is in metres."""
import math,bpy
from mathutils import Vector
from math import sin,cos,pi
_CURRENT=None
_PALETTE={}
def set_group(col):
    global _CURRENT
    _CURRENT=col
def srgb(c):
    return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
def mat(name,color,shade=1.0,ink=1.0):
    if isinstance(color,str):
        color=color.strip('#')
        if len(color)==3:color=''.join(c+c for c in color)
        rgb=tuple(int(color[i:i+2],16)/255 for i in (0,2,4))
    else:
        rgb=tuple(float(v) for v in color[:3]); rgb=tuple(v/255 for v in rgb) if max(rgb)>1 else rgb
    k=(name,rgb,shade,ink)
    if k in _PALETTE:return _PALETTE[k]
    m=bpy.data.materials.new(name)
    m.diffuse_color=tuple(map(srgb,rgb))+(1.,)
    m['base_sRGB']=list(rgb);m['shade_strength']=float(shade);m['line_strength']=float(ink)
    _PALETTE[k]=m
    return m
def coerce(m):
    return m if isinstance(m,bpy.types.Material) else mat(str(m),m)
def mesh(name,verts,faces,material,smooth=True,sub=0,mids=None,**kwargs):
    vs=[tuple(float(x)*.001 for x in v) for v in verts]
    fs=[tuple(int(i) for i in f) for f in faces]
    if not vs or not fs:raise ValueError(name+' missing topology')
    data=bpy.data.meshes.new(name)
    data.from_pydata(vs,[],fs)
    data.update()
    mats=material if isinstance(material,(list,tuple)) and not isinstance(material[0],(int,float)) else [material]
    for m in mats:data.materials.append(coerce(m))
    if mids is not None:
        if len(mids)!=len(fs) or min(mids)<0 or max(mids)>=len(mats): raise ValueError(('mids',name,len(mids),len(fs),len(mats)))
        data.polygons.foreach_set('material_index',list(map(int,mids)))
    data.polygons.foreach_set('use_smooth',[bool(smooth)]*len(fs))
    obj=bpy.data.objects.new(name,data)
    (_CURRENT or bpy.context.collection).objects.link(obj)
    if sub:
        mod=obj.modifiers.new('Smooth surface','SUBSURF');mod.levels=mod.render_levels=int(sub)
    return obj
def ball(name,center,radii,material,seg=24,rings=14):
    if isinstance(radii,(int,float)): radii=(radii,)*3
    cx,cy,cz=center;rx,ry,rz=radii
    vs=[(cx,cy,cz-rz)];fs=[]
    for i in range(1,rings):
        a=pi*(i/rings-.5)
        for j in range(seg):
            b=j*2*pi/seg
            vs.append((cx+rx*cos(a)*cos(b),cy+ry*cos(a)*sin(b),cz+rz*sin(a)))
    vs.append((cx,cy,cz+rz))
    for j in range(seg):
        n=(j+1)%seg
        fs.append((0,n+1,j+1))
        for i in range(rings-2):
            s=1+seg*i
            fs.append((s+j,s+n,s+n+seg,s+j+seg))
        s=1+seg*(rings-2)
        fs.append((s+j,s+n,len(vs)-1))
    return mesh(name,vs,fs,material)
def tube(name,points,radius,material,sides=8,closed=False,caps=True):
    path=[];rs=[]
    for i,x in enumerate(points):
        p=Vector(x)
        if path and (path[-1]-p).length<.00001:continue
        path.append(p)
        rs.append(max(.001,float(radius if isinstance(radius,(int,float)) else radius[i])))
    if closed and (path[0]-path[-1]).length<.00001:path.pop();rs.pop()
    count=len(path);vs=[];fs=[];normals=[];axes=[]
    for i,p in enumerate(path):
        q=(path[(i+1)%count] if closed or i<count-1 else p)-(path[i-1] if closed or i else p)
        t=q.normalized()
        if t.length<.1:t=axes[-1] if axes else Vector((0,0,1))
        n=t.orthogonal().normalized() if not i else (axes[-1].rotation_difference(t)@normals[-1]).normalized()
        axes.append(t);normals.append(n)
    twist=0.
    if closed:
        last=axes[-1].rotation_difference(axes[0])@normals[-1]
        twist=math.atan2(axes[0].dot(last.cross(normals[0])),last.dot(normals[0]))
    for i,(p,n,t,r) in enumerate(zip(path,normals,axes,rs)):
        b=t.cross(n).normalized()
        for j in range(sides):
            angle=j*(2*pi/sides)+twist*i/count
            vs.append(p+(n*cos(angle)+b*sin(angle))*r)
    for i in range(count if closed else count-1):
        a=i*sides;b=((i+1)%count)*sides
        for j in range(sides):
            k=(j+1)%sides
            fs.append((a+j,a+k,b+k,b+j))
    if caps and not closed:
        fs.extend([tuple(reversed(range(sides))),tuple(range(len(vs)-sides,len(vs)))])
    obj=mesh(name,vs,fs,material)
    if caps and not closed:
        for p in obj.data.polygons[-2:]:p.use_smooth=False
    return obj
