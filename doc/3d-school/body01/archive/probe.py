"""Phase A, costume scale maquettes only. Execute in a clean Blender 5.3 background process.
Coordinates below are drawing units across, toward the camera, down, with chin at 135.
No actions, skeletons, texture painting or edits to the D02 source.
"""
import bpy, sys, math, json, os, argparse, hashlib
from math import sin, cos, pi, radians, sqrt, atan2
from mathutils import Vector
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parents[1]
FILE=D.parent/'stage1g/blender_d02/model/Megumin_04_D02.blend'
H=0.6077567636966705
Z=0.980712890625
MID=.000244140625
S=H/88
# Comparison A follows the projection, B shifts the shoulder line and allows for boot foreshortening.
MARKS=[(135,135),(139,140),(150,153),(180,183),(220,223),(248.5,250.5),(310,311),(337,337),(385,382),(422,418),(440,435),(476,469.5),(502,496),(542.5,533)]
def height(v):
    if style=='A' or v<=135: return v
    for (a,x),(b,y) in zip(MARKS,MARKS[1:]):
        if v<=b:return x+(y-x)*(v-a)/(b-a)
    return v-9.5
def xyz(p):
    u,v,q=p
    return (v*S,MID+u*S,Z-(height(q)-47)*S)
def mix(a,b,t):
    return tuple(x+t*(y-x) for x,y in zip(a,b))
def profile(rows,q):
    if q<=rows[0][0]:return rows[0][1:]
    for a,b in zip(rows,rows[1:]):
        if q<=b[0]:return mix(a[1:],b[1:],(q-a[0])/(b[0]-a[0]))
    return rows[-1][1:]
def lin(hexcode):
    return tuple(((int(hexcode[i:i+2],16)/255+.055)/1.055)**2.4 for i in (0,2,4))+(1,)
colors=dict(blouse='fac8ce',turn='ffd6db',lining='852f40',outer='504b52',edge='38343f',trim='714e4a',
        glove='504963',stocking='564755',sock='fcf9fc',sole='432e26',boot='775338',leather='925f40',
        cord='402925',sash='be3457',sash2='e54864',gold='ffca79',ochre='c38b4c',clasp='ffdc87',
        enamel='ffedb1',tie='ad3b39',stripe='ff9b73',orange='ff9049',skin='ffdecf',belt='6d4841',silver='cdcbd6',
        welt='bcb4bf',gloveedge='383448')
paint={}
def materials():
    for k,color in colors.items():
        m=bpy.data.materials.new('Study · '+k);m.use_nodes=True;paint[k]=m
        bs=m.node_tree.nodes.get('Principled BSDF')
        m.diffuse_color=bs.inputs['Base Color'].default_value=lin(color)
        metal=k in ('clasp','enamel','silver','ochre')
        bs.inputs['Roughness'].default_value=.36 if metal else .67
        bs.inputs['Specular IOR Level'].default_value=.27 if metal else .075
        bs.inputs['Metallic'].default_value=.20 if metal else 0
        bs.inputs['Emission Color'].default_value=lin(color)
        bs.inputs['Emission Strength'].default_value=.20 if k not in ('sock','skin') else .24
def obj(tag,data,mat):
    ob=bpy.data.objects.new(style+'  /  '+tag,data)
    group.objects.link(ob)
    if mat:data.materials.append(paint[mat])
    return ob
def mesh(tag,verts,faces,mat,smooth=True,sub=0,thick=0,bevel=0,inside=None):
    me=bpy.data.meshes.new(tag);me.from_pydata([xyz(p) for p in verts],[],faces);me.update()
    if smooth:me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),dtype=bool))
    ob=obj(tag,me,mat)
    if sub:
        mod=ob.modifiers.new('Limit surface','SUBSURF');mod.levels=mod.render_levels=sub
    if thick:
        mod=ob.modifiers.new('Cloth depth','SOLIDIFY');mod.thickness=thick*S;mod.offset=-1
        if inside:
            me.materials.append(paint[inside]);mod.material_offset=1
    if bevel:
        mod=ob.modifiers.new('Rounded edge','BEVEL');mod.width=bevel*S;mod.segments=3;mod.limit_method='ANGLE'
    return ob
# row order: top to bottom. angular progression in a row: front towards viewer's right.
def loft(tag,rows,mat,closed=True,caps=False,reverse=False,**kw):
    n=len(rows[0]);last=n*(len(rows)-1);faces=[]
    for i in range(0,last,n):
        for j in range(n if closed else n-1):
            k=(j+1)%n
            faces.append((i+j,i+n+j,i+n+k,i+k))
    if caps: faces.extend([tuple(range(n)),tuple(last+j for j in reversed(range(n)))])
    if reverse:faces=[tuple(reversed(f)) for f in faces]
    return mesh(tag,[p for row in rows for p in row],faces,mat,**kw)
def rings(tag,spec,mat,n=48,warp=None,caps=True,sub=1,**kw):
    rows=[]
    for i,(q,x,v,w,d) in enumerate(spec):
        row=[]
        for j in range(n):
            a=2*pi*j/n;p=(x+w*sin(a),v+d*cos(a),q)
            row.append(warp(i,a,*p) if warp else p)
        rows.append(row)
    return loft(tag,rows,mat,caps=caps,sub=sub,**kw)
def ellipse(tag,p,r,mat,n=32):
    u,v,y=p;a,b,c=r
    return rings(tag,[(y-c*cos(t*pi/16),u,v,a*sin(t*pi/16),b*sin(t*pi/16)) for t in [.05,*range(1,16),15.95]],mat,n,sub=0)
def line(tag,pts,r,mat,loop=False,soft=True):
    cu=bpy.data.curves.new(tag,'CURVE');cu.dimensions='3D';cu.resolution_u=5;cu.bevel_depth=S*r;cu.bevel_resolution=3;cu.use_fill_caps=True
    sp=cu.splines.new('BEZIER' if soft else 'POLY')
    seq=sp.bezier_points if soft else sp.points
    seq.add(len(pts)-1);sp.use_cyclic_u=loop
    for point,p in zip(seq,pts):
        if soft:
            point.co=xyz(p);point.handle_left_type=point.handle_right_type='AUTO'
        else:point.co=(*xyz(p),1)
    return obj(tag,cu,mat)
def panel(tag,points,mat,thick=.55,bev=.18):
    # outlines in clockwise order, viewed from the front
    pts=list(points)
    if sum(p[0]*q[2]-p[2]*q[0] for p,q in zip(pts,pts[1:]+pts[:1]))>0:pts.reverse()
    return mesh(tag,pts,[tuple(range(len(pts)))],mat,False,thick=thick,bevel=bev)
def front(row,u):
    w,c,d=row[:3];return c+d*sqrt(max(0,1-(u/w)**2))
def subdivide(p,step=4):
    return [mix(a,b,k/step) for a,b in zip(p,p[1:]) for k in range(step)]+[p[-1]]
def group_for(name):
    global group
    group=bpy.data.collections.new(style+'  /  '+name);scene.collection.children.link(group)

def upper():
    group_for('01  Shoulder envelope')
    # The throat is a tapered insertion proxy. It is intentionally not welded to the head.
    rings('Throat',[(116,0,1.6,4,2.1),(119,0,1.65,7,3.2),(122.5,0,2,8.2,4),(126,0,2.4,8.5,5.4),(130,0,2.55,8.5,7.5),(133.5,0,1.95,8.55,9.1),(137,0,.1,8.7,9.5),(143,0,-2.9,9.2,10.4),(150,0,-6,12.5,11.5),(156,0,-8,16,11.8)],'skin',sub=2)
    sh=1 if style=='A' else .966
    blouse=[(142,11,-6.4,10),(144,15,-7,10),(147,24,-8.7,11.1),(150,36*sh,-10,12.4),(154,40*sh,-10.8,13.3),(160,40.4*sh,-11,14.3),(171,37*sh,-10.4,16.4),(180,35,-9.9,18),(192,34,-9,18.5),(205,31,-8,17),(220,27,-8,15.6),(228,26.6,-8,15.6),(242,28,-7.6,16.6),(258,34,-7,19.5)]
    rings('Rose shirt',[(q,0,c,w,d) for q,w,c,d in blouse],'blouse',sub=2)
    for side in (-1,1):
        # Collar sits well inside the lateral locks.
        points=[(8,7.6,137.8),(12.0,1.2,139.2),(15.1,.1,148),(6.3,8,158.5),(2.2,9.9,149)]
        panel('Collar leaf',[(side*u,v,q) for u,v,q in points],'turn',.88,.26)
    group_for('02  Tie and ribbon')
    # Front wedges with real colour boundaries. Third column is forward reach.
    tie=[(150,3.7,9.6),(157,2.9,9),(171.5,4.2,9.5),(180,4.8,10.8),(196,6.3,11.9),(212,7.2,11.9),(228,8.1,11.55),(235.3,.05,11.4)]
    def tiepos(q,f):
        w,v=profile(tie,q);return (f*w,v-.42*abs(f),q)
    def cut(q,slope):
        row=[]
        for f in [-1,-.48,0,.48,1]:
            y=q
            for k in range(8):y=q+f*profile(tie,y)[0]*slope
            row.append(tiepos(y,f))
        return row
    sr=[(150,0),(158,-.47),(164,-.55),(171,-.6),(181,-.7),(191,-.78),(200,-.78),(210,-.82),(220,-.78),(228,0),(235.3,0)]
    for i,(r1,r2) in enumerate(zip(sr,sr[1:])):
        loft('Regimental stripe',[cut(*r1),cut(*mix(r1,r2,.5)),cut(*r2)],'tie' if i%2==0 else 'stripe',closed=False,thick=.65)
    panel('Knot',[(-5,10,148),(0,10.6,146),(5,10,148),(3,10.1,155),(-3,10.1,155)],'tie',2,.46)
    # Low trim following the tops of the sleeves, touching the centre brooch.
    group_for('03  Mantle and clasp')
    cape=[(174,39,-10.2,20,4.5),(180,38,-10.2,21,5),(190,36.9,-9.5,21.8,6.6),(205,33.9,-8.3,20.4,10.1),
      (220,30.4,-8,18.8,13.2),(226,30.15,-8,18.6,14),(240,33.5,-8,20,16.7),(250,37.4,-7.8,22.7,18.3),
      (263,42,-7.9,25.5,20.7),(282,46.2,-7.8,28.9,24.8),(306,51,-8,31.7,30.6),
      (325,55,-8.2,33.4,36.4),(348,60.5,-8.9,36,43.4),(383,68.5,-10.8,40,50.9),
      (417,76.2,-13.5,44.9,58),(435,80.1,-15,47.5,61.5),(476,84,-16,52.5,68)]
    def drape(q,t):
        w,c,d,g=profile(cape,q)
        ang=math.asin(g/w);a=ang+t*(2*pi-2*ang)
        fullness=max(0,(q-258)/218)
        fl=fullness*(1.9*cos(10*a)+1.1*cos(6*a))
        return (w*sin(a)+.48*fl*sin(a),c+d*cos(a)+fl*cos(a),q)
    def bottom(t):return 440+36*max(0,1-min(t,1-t)*8.75)**1.65
    ts=np.linspace(0,1,193)
    rows=[]
    for yy,*_ in subdivide(cape[:-1],3):
        rows.append([drape(yy,t) for t in ts])
    for s in np.linspace(.02,1,14):
        rows.append([drape(435+(bottom(t)-435)*s,t) for t in ts])
    loft('Open coat | two lengths',rows,'outer',closed=False,thick=1.05,inside='lining',bevel=.32)
    for h in (0,1):
        line('Facing',[(drape(q,h)) for q in range(180,477,5)],.64,'edge')
        def insert(q):
            w,c,d,g=profile(cape,q)
            a=math.asin(g/w);a+=(pi*.5-a)*.56
            dia=.274*max(.005,1-abs((q-416)/37))
            return [( (-1 if h else 1)*(w+1.25)*sin(k),c+(d+1.85)*cos(k),q) for k in (a-dia,a-dia*.5,a,a+dia*.5,a+dia)]
        loft('Tapered insert',[insert(i) for i in range(379,454)],'orange',closed=False,reverse=h==1,thick=.55)
    # A wrap only as broad as the upper arms. Shape the front span explicitly.
    def band(a,f):
        r=abs(sin(a));w=(61.4*sh+5.4*f)
        dip=(1-r)**3 if cos(a)>0 else 0
        q=169.8+3.5*r+4*dip + (15+3*r-4*dip)*f
        v=-10.5+(20.4+3.5*f)*cos(a)+(.5+2.35*f)*cos(a)*r+1.15*sin(pi*f)*cos(a)
        if cos(a)>0:v+=1.8*dip
        return (w*sin(a),v,q)
    for name,m,fr in [('Gold shoulder facing','gold',[0,.05,.14,.53,.8,.95]),('Lower piping','ochre',[.93,1,1.07])]:
        loft(name,[[band(2*pi*j/144,f) for j in range(144)] for f in fr],m,thick=1.65,bevel=.4)
    for sgn in [-1,1]:
        for phase,col in [(0,'sash'),(pi,'sash2')]:
            braid=[]
            for i in range(285):
                a=pi*i/284;x,v,q=band(a,1.05)
                wave=phase+round(16*(a+.23*sin(2*a)),6)
                braid.append((sgn*(x+.86*sin(a)*cos(wave)),v+.81*cos(a)*cos(wave),q+1.15+1.22*sin(wave)))
            line('Twisted braid',braid,1.14,col,soft=False)
        panel('Forked ribbon',[(sgn*x,v,q) for x,v,q in [(0.1,14.35,181),(4,14,182),(14.9,14,216.5),(8,14,212.6),(6.3,14,218.2),(1.2,14.5,197)]],'sash',1.1,.27)
    ellipse('Round brooch rim',(0,14.35,180),(7.65,2.55,7.4),'ochre')
    ellipse('Round brooch centre',(0,16.3,180),(5.88,2.2,5.75),'clasp')
    ellipse('Enamel',(0,18,179.1),(3.4,1.1,3.6),'enamel')

def lower():pass
def arms():pass
def make_scene(which):
    global style,scene,head
    style=which
    scene=bpy.data.scenes.new('Study '+style+('   |   Projection' if style=='A' else '   |   Compact'))
    bpy.context.window.scene=scene
    scene.world=master.world
    scene.view_settings.view_transform='Standard'
    scene.render.engine='CYCLES'; scene.cycles.device='CPU';scene.cycles.samples=args.samples
    scene.cycles.use_denoising=True;scene.cycles.max_bounces=3;scene.cycles.diffuse_bounces=1
    scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB';scene.render.image_settings.color_depth='8'
    scene.render.film_transparent=False
    group_for('00  D02 • frozen')
    head=next(o for o in master.objects if o.type=='MESH').copy()
    assert 'D02' in head.name and len(head.data.polygons)==4823456
    group.objects.link(head);head.hide_select=True
    head.lock_location=head.lock_rotation=head.lock_scale=(True,True,True)
    group_for('Lights')
    for ob in master.objects:
        if ob.type=='LIGHT':group.objects.link(ob.copy())
    # Low softboxes give lower garments an equivalent studio illumination.
    for i,(pos,energy,size) in enumerate([((1.34,-1.24,-.97),24,2.65),((1,1.25,-1.4),9,2.4),((-.84,.74,-1.08),10.5,2)]):
        data=bpy.data.lights.new('Body softbox','AREA');data.shape='DISK';data.energy=energy;data.size=size
        lamp=obj('Lower fill '+str(i),data,None);lamp.location=pos
        lamp.rotation_euler=(Vector((-.07,0,-1.4))-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    upper()
    lower()
    arms()
    group_for('Cameras')
    scene.frame_start=1;scene.frame_end=9
    for frame,name in enumerate(['front','m45','m90','back','p90','p45','throat','turn','side'],1):
        cam=camera(name,False);marker=scene.timeline_markers.new(name,frame=frame);marker.camera=cam
        if frame==1:scene.camera=cam
    scene.frame_set(1)
    scene.render.resolution_x=924;scene.render.resolution_y=1650
    bpy.context.view_layer.update()
def camera(name,linked=True):
    angle=dict(front=0,m45=-45,m90=-90,back=180,p45=45,p90=90,throat=0,side=-90,turn=-45)[name]
    close=name in ('throat','side','turn')
    dest=Vector((-6*S if close else -8*S,MID,Z-((148 if close else 295)-47)*S))
    data=bpy.data.cameras.new(style+' / '+name);data.type='ORTHO'
    data.ortho_scale=(186 if close else 550)*S
    cam=obj('Camera '+name,data,None)
    cam.location=dest+Vector((5*cos(radians(angle)),5*sin(radians(angle)),0))
    cam.rotation_euler=(dest-cam.location).to_track_quat('-Z','Y').to_euler()
    return cam
def render(name):
    close=name in ('throat','side','turn')
    scene.render.resolution_x=int((174 if close else 308)*args.scale*(2 if close else 1));scene.render.resolution_y=int((186 if close else 550)*args.scale*(2 if close else 1))
    path=out/(style+'_'+name+'.png')
    if path.exists():print('Kept',path);return
    scene.frame_set(next(m.frame for m in scene.timeline_markers if m.name==name))
    scene.camera=next(m.camera for m in scene.timeline_markers if m.name==name)
    scene.render.filepath=str(path)
    print('RENDER',scene.name,name,scene.camera.name,flush=True)
    bpy.ops.render.render(write_still=True,scene=scene.name)
def save(scenes):
    target=D/'study'/(args.save+'.blend')
    assert not target.exists() and target.parent==D/'study'
    bpy.context.window.scene=scenes[0]
    for old in list(bpy.data.scenes):
        if old not in scenes:bpy.data.scenes.remove(old)
    bpy.data.orphans_purge(do_recursive=True)
    for s in scenes:
        s.render.filepath='//../review/'+s.name[:7].replace(' ','_')+'_'
        s.render.resolution_x=924;s.render.resolution_y=1650;s.cycles.samples=24
        s.frame_set(1);s.camera=next(m.camera for m in s.timeline_markers if m.frame==1)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type!='VIEW_3D':continue
            a=area.spaces.active;a.overlay.show_overlays=False
            a.region_3d.view_distance=4.95;a.region_3d.view_location=(0,0,-.70)
            a.region_3d.view_perspective='CAMERA';a.region_3d.view_camera_zoom=6
            a.shading.type='SOLID';a.shading.color_type='TEXTURE'
    bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True,copy=True)
ap=argparse.ArgumentParser();ap.add_argument('--out',default='probe');ap.add_argument('--styles',default='AB')
ap.add_argument('--scale',type=float,default=1.5);ap.add_argument('--samples',type=int,default=5)
ap.add_argument('--views',default='front,m90');ap.add_argument('--save')
args=ap.parse_args(sys.argv[sys.argv.index('--')+1:])
assert not bpy.data.filepath, 'Start from factory defaults'
out=D/'review'/args.out;assert out.resolve().is_relative_to((D/'review').resolve());out.mkdir(exist_ok=True)
with bpy.data.libraries.load(str(FILE),link=False) as (old,new):
    new.scenes=[next(n for n in old.scenes if n.startswith('D02'))]
master=new.scenes[0]
materials()
scenes=[]
for st in args.styles:
    make_scene(st);scenes.append(scene)
    for view in args.views.split(','):
        if view:render(view)
if args.save:save(scenes)

