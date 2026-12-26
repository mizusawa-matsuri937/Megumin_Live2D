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
colors=dict(blouse='eab9bf',turn='f7c8ce',fold='ad7e8f',lining='852f40',outer='49454c',edge='38343f',trim='714e4a',
        glove='4b435c',stocking='51434f',sock='dddce2',sole='3e2a22',boot='715239',leather='845e40',
        cord='402925',sash='ac2f51',sash2='c63c58',gold='d4a563',ochre='c38b4c',clasp='f6c773',
        enamel='ecc477',tie='ad3b39',stripe='ff9b73',orange='ff9049',skin='eabda9',throat='fcd6c0',belt='6d4841',silver='cdcbd6',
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
        bs.inputs['Emission Strength'].default_value=.06 if k not in ('outer','stocking','lining') else .114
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
    rings('Throat',[(120.6,0,2.25,4.9,1.45),(121.5,0,2.64,6.5,2.37),(122.5,0,2.5,7.95,3.7),(126,0,2.6,8.5,5.2),(130,0,2.9,8.5,7.06),(133.5,0,2.58,8.55,8.42),(137,0,.86,8.7,8.72),(143,0,-2.62,9.2,10.11),(150,0,-6,12.5,11.5),(156,0,-8,16,11.8)],'throat',sub=2)
    sh=1 if style=='A' else .966
    blouse=[(142,11,-6.4,10),(144,15,-7,10),(147,24,-8.7,11.1),(150,36*sh,-10,12.4),(154,40*sh,-10.8,13.3),(160,40.4*sh,-11,14.3),(171,37*sh,-10.4,16.4),(180,35,-9.9,18),(192,34,-9,18.5),(205,31,-8,17),(220,27,-8,15.6),(228,26.6,-8,15.6),(242,28,-7.6,16.6),(258,34,-7,19.5)]
    rings('Rose shirt',[(q,0,c,w,d) for q,w,c,d in blouse],'blouse',sub=2)
    for side in (-1,1):
        # Collar sits well inside the lateral locks.
        points=[(8,7.6,137.8),(12.0,1.2,139.2),(15.1,.1,148),(6.3,8,158.5),(2.2,9.9,149)]
        panel('Collar leaf',[(side*u,v,q) for u,v,q in points],'turn',.88,.26)
    group_for('02  Tie and ribbon')
    # Front wedges with real colour boundaries. Third column is forward reach.
    tie=[(150,3.7,9.6),(157,2.9,4.6),(171.5,4.2,7.02),(180,4.8,10.8),(196,6.3,10.9),(212,7.2,10.05),(228,8.1,9.3),(235.3,.05,10.2)]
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
      (263,42,-7.9,28.2,20.7),(282,46.2,-7.8,33.55,24.8),(306,51,-8,36,32.7),
      (325,55,-8.2,35.5,37.8),(348,60.5,-8.9,36,43.4),(383,68.5,-10.8,40,50.9),
      (417,76.2,-13.5,44.9,58),(435,80.1,-15,47.5,61.5),(476,84,-16,52.5,68)]
    def drape(q,t):
        w,c,d,g=profile(cape,q)
        ang=math.asin(g/w);a=ang+t*(2*pi-2*ang)
        fullness=max(0,(q-258)/218)
        fl=fullness*(2.65*cos(10*a)+1.4*cos(6*a))+max(0,1-abs((q-322)/123))*1.55*cos(9*a)
        return (w*sin(a)+.48*fl*sin(a),c+d*cos(a)+fl*cos(a),q)
    def bottom(t):return 440+36*max(0,1-min(t,1-t)/.23)**1.45-2.4*sin(4*pi*t)**2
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
            alpha=math.asin(g/w)
            a=alpha+(pi*.5-alpha)*(.41+.13*(q-379)/74)
            dia=.241*max(.005,1-abs((q-416)/37))
            def raised(k):
                t=(k-alpha)/(2*pi-2*alpha);u,v,y=drape(q,t)
                return ((-1 if h else 1)*(u+.63*sin(k)),v+.66*cos(k),q)
            return [raised(k) for k in [a+dia*f/10 for f in range(-10,11)]]
        loft('Tapered insert',[insert(i) for i in range(379,454)],'orange',closed=False,reverse=h==1,thick=.36)
    # A wrap only as broad as the upper arms. Shape the front span explicitly.
    def band(a,f):
        r=abs(sin(a));w=(57.6-(1-sh)*31.5+7.65*f+.89*sin(pi*f))
        dip=(1-r)**3 if cos(a)>0 else 0
        q=169+6.6*r**2+5*dip + (14.8+5.2*r-4*dip)*f
        v=-10.5+(19.55+3.1*f)*cos(a)+(10.2+1.45*f)*r**2*cos(a)+1.35*sin(pi*f)*cos(a)
        if cos(a)>0:v+=.82*dip-(.65+.94*f)*math.exp(-((r-.19)/.207)**2)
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
        panel('Forked ribbon',[(sgn*x,v,q) for x,v,q in [(0.1,13.74,181),(4.1,13.8,182),(14.9,13.44,216.5),(8,13.6,212.6),(6.3,13.56,218.2),(1.2,13.7,197)]],'sash',1.1,.27)
    ellipse('Round brooch rim',(0,13.62,180),(7.65,2.55,7.4),'ochre')
    ellipse('Round brooch centre',(0,15.42,180),(5.88,2.2,5.75),'clasp')
    ellipse('Enamel',(0,17.1,179.1),(3.4,1.1,3.6),'enamel')

def lower():
    group_for('04  Belt and hem')
    # Broad facings, a centre fold and a segmented hem, no inferred crotch seam.
    folds=[(245,30,-7,17.3),(254,32,-7.2,19.5),(272,39,-7.3,24.5),(290,44.6,-7.6,28.5),(302,47.4,-7.7,29.7),(312,49,-7.9,30.4)]
    def hem(q,a):
        w,c,d=profile(folds,q);u=w*sin(a)
        nu=abs(sin(a));t=max(0,min(1,(q-248)/55))
        k=min(abs(nu-.54),nu,abs(nu-.933))
        fn=1.62*t*max(0,1-k/.08)
        shift=0 if nu<.54 else 1.65
        dz=t*t*(shift-1.7*(nu if nu<.54 else nu-.54)+.88*cos(a*7))
        return (u-fn*sin(a),c+(d-fn)*cos(a),q+dz)
    qs=[246,250,255,261,268,274,280,288,294,298,301,302,303,306,309,310]
    for tag,mat,y in [('Pink panels','blouse',qs[:12]),('Chocolate facing','trim',qs[11:])]:
        loft(tag,[[hem(q,2*pi*j/216) for j in range(216)] for q in y],mat,thick=1.12,bevel=.28)
    for side in (-1,1):
        panel('Centre overlap',[(side*x,v,y) for x,v,y in [(0,13.2,255),(8.5,13.7,255),(0,21.52,291)]],'fold',.52)
    rings('Chestnut belt',[(241.3,0,-7.3,30.4,18.9),(242,0,-7.3,30.7,19.3),(254.9,0,-7.5,34.5,21.6),(255.7,0,-7.5,34.6,21.7)],'belt',sub=0,caps=False,thick=1.7,bevel=.41)
    def frame(u,q):return (u,13.45+(q-241)*.16-.009*u*u,q)
    # Brushed silver buckle.
    for xx,qq,ww,hh in ((0,241,23,2),(0,256,23,2),(-11,248.5,3,17),(11,248.5,3,17),(-6.2,248.5,9.3,1.6)):
        panel('Buckle',[frame(xx+sx*ww/2,qq+sy*hh/2) for sx,sy in [(-1,-1),(1,-1),(1,1),(-1,1)]],'silver',1.5,.36)
    group_for('05  Leg silhouettes')
    for side in (-1,1):
        # Negative Y is her RIGHT, in white. Positive Y is her LEFT, in dark plum.
        white=side==-1
        leg=[(275,18,-7,13.1,15),(290,20.6,-7,17.15,16.8),(304,21.2,-5.8,19.4,19.1),(320,22.1,-4.7,18.6,18.3),(332,22.7,-3.9,17.3,17.9),
             (348,22.95,-3,15.45,16),(363,22.94,-2.3,13.65,14.5),(375,22.76,-1.4,12.05,12.9),(382,22.62,-1.05,11.48,12.8),
             (387,22.77,-1.4,11.55,12.4),(395,23.88,-3.6,11.45,12.55),(406,25.8,-6,12.6,14.1),(421,27,-8.25,13.1,14.55),(436,27.5,-9.5,12.7,13.3)]
        def point(q,a,pad=0):
            x,v,w,d=profile(leg,q);return (side*x+(w+pad)*sin(a),v+(d+pad)*cos(a),q)
        def cut(q,a):return q+(1.55*cos(a)+.62*sin(a)) if white else q+.41*cos(a)-.31*sin(a)
        q0=341 if white else 337
        def surface(tag,mat,qs,fn):
            loft(tag,[[point(*fn(i,q,t),) for t in [j*2*pi/64 for j in range(64)]] for i,q in enumerate(qs)],mat,sub=1)
        surface('Knee axis | upper','skin',[275,284,294,306,317,329,q0+2.8],lambda i,q,a:(q,a,0))
        if white:
            # Successive overlapping edges following the leg, rather than painted bands.
            def seam(i,a):return [cut(341,a),354+2.15*cos(a)-1.3*sin(a),361-1.56*sin(a)+.43*cos(a),375+.65*sin(a)+2.12*cos(a),396+2.18*sin(a)+1.26*cos(a),405+3.5*sin(a),416-1.53*sin(a)+1.91*cos(a),421+2.35*sin(a),435][i]
            for i in range(8):
                pts=[]
                for t,pad in [(0,.45),(.02,.54),(.09,.61),(.88,.66),(.985,.82),(1,.95)]:
                    row=[]
                    for j in range(56):
                        a=2*pi*j/56;q=(1-t)*seam(i,a)+t*(seam(i+1,a)+.35)
                        row.append(point(q,a,pad))
                    pts.append(row)
                loft('R | diagonal wrap '+str(i+1),pts,'sock',thick=.48,sub=1)
                line('R | fold',pts[-1][::3],.143,'welt',loop=True)
        else:
            surface('L | long stocking','stocking',[337,338,341,350,361,372,379,384,387,395,405,416,425,433],lambda i,q,a:(cut(q,a) if i<2 else q,a,.49 if i!=1 else .69))
    group_for('06  Boot masses')
    for side in (-1,1):
        # The ankle is behind the toe in side view. A and B keep the same forward length.
        foot=[(426,27.5,-8.6,14.1,15.6),(429,27.5,-8.8,14.25,15.6),(440,27.6,-9.5,14.3,15.35),(456,28,-10.8,13.35,13.9),(480,28.6,-12.5,9.85,11.4),(495,28.7,-13.4,8.1,10.3),
             (499,28.7,-13.4,8.75,10.65),(502,28.7,-13.2,9.52,11.82),(504,28.7,-12.8,7.95,9.97),(507,28.7,-12.15,9.2,11.57),(510,28.7,-11.4,9.15,11.45),
             (516,28.85,-10.1,9.4,12.6),(521,28.9,-7.2,9.93,15.4),(525,29,-3.3,10.53,19.3),(527.5,29,-1.7,11.08,21.75),(531,29,-.7,12.25,22.6),(535,29,-.55,12.32,22.64),(538.4,29,-.55,12.08,22.6)]
        def tilt(i,a,u,v,q):
            return (u,v,q+2.7*sin(2*a+.9)*math.exp(-((q-504)/5.3)**2)-1.48*cos(a)*max(0,(q-524)/12))
        rings('Tapered boot',[(q,side*x,v,w,d) for q,x,v,w,d in foot],'boot',warp=tilt,sub=2)
        rings('Sole',[(q,29*side,-.55,w,d) for q,w,d in [(534.5,12.35,22.85),(535.98,12.72,23.15),(539,12.57,23.1),(541,11.87,21.8),(542.25,10.05,20.3),(542.5,9.33,19.9)]],'sole')
        def notch(i,a,u,v,q):
            t=(1+cos(a))*.5;dip=max(0,1-abs(sin(a))/.177) if cos(a)>0 else 0
            return (u,v,q+3*t*t+6.42*dip*max(0,1-(q-422)/11))
        rings('Notched cuff',[(q,side*27.5,-8.8,w,d) for q,w,d in [(422,15,16.15),(422.8,15.55,16.4),(432,15.85,16.52),(439.6,16.98,17.1),(440,16.85,17.05)]],'leather',n=96,warp=notch,caps=False,thick=1,bevel=.36)
        x0=27.5*side
        for k in (-1,1):
            line('Bow loop',[(x0+k*x,v,q) for x,v,q in [(0,8.3,431),(4,9.7,435),(6.35,9.5,438.5),(4.7,10.4,439.2),(1,10.45,433),(0,9.57,431)]],.87,'cord')
            line('Bow tail',[(x0,9.54,431),(x0+1.8*k,10.3,438),(x0+2.74*k,9.5,447+(1 if k<0 else 0))],1,'cord')
        ellipse('Knot',(x0,10,431),(1.98,1.93,1.91),'cord')

def arms():
    group_for('07  A-pose sleeves')
    for side in (-1,1):
        sh=1 if style=='A' else .966
        theta=radians(22);sw=sin(theta);cw=cos(theta)
        def arm(t,u,v):
            # u positive outside. Elbows relaxed. Same length on both sides.
            forward=-11+max(0,t-70)*.133
            return (side*(33.5*sh+sw*t+cw*u),forward+v,160+cw*t-sw*u)
        def sleeve(tag,rows,mat,**kw):
            pts=[]
            for t,w,d in rows:
                row=[]
                for i in range(64):
                    a=i*2*pi/64;u=w*sin(a)*side;r=max(0,(t-86)/60)
                    fold=(.42*cos(5*a+.1*t)+.37*sin(4*a))*r
                    row.append(arm(t+max(0,min(1,r))*(1.5*cos(a)-2.2*sin(a)**2),u+fold*sin(a)*side,(d+fold)*cos(a)))
                pts.append(row)
            return loft(tag,pts,mat,sub=2,**kw)
        sleeve('Pink shoulders',[(-10.3,1,1),(-10.3,5,4.5),(-8,8,8),(-4,10.4,10.1),(6,11.75,11.75),(22,11.75,11.9),(32,11.45,11.58),(37,10.72,10.56)],'blouse',caps=True)
        sleeve('Wide sleeve',[(23,11.75,12.17),(28,12.61,12.81),(42,12.42,12.64),(63,12.01,12.42),(70,13.15,13.7),(73,14.43,14.22),(76,14.01,13.93),(80,14.84,14.2),(94,16.71,15.6),(112,18.74,17.69),(132,20.72,19.55),(139,21.8,20.57),(140,21.83,20.58)],'outer',thick=1.05,inside='edge',bevel=.3)
        sleeve('Cuff piping',[(138.3,21.92,20.8),(139.85,22.05,20.96)],'edge',thick=.68,bevel=.22)
        sleeve('Glove | palm',[(117,6.35,6.28),(134,5.8,5.4),(141,5.25,5),(146,6.5,5.35),(151,7.35,5.1),(158,7.32,4.52),(161,6.42,4.23)],'glove',caps=True)
        # Five rounded indications for spacing checks. No hand topology at this stage.
        def finger(tag,t,u,v,tt,uu,vv,r):
            start=Vector(arm(t,u,v));end=Vector(arm(tt,uu,vv))
            d=(end-start).normalized();a=d.cross(Vector((0,1,0))).normalized();b=d.cross(a).normalized()
            rows=[]
            for k,scale in [(0,.72),(.12,1),(.35,.98),(.72,.87),(.9,.78),(.98,.5),(1,.12)]:
                p=start.lerp(end,k)+Vector((0,sin(pi*k)*.53,0))
                rows.append([tuple(p+(a*cos(j*pi/10)+b*sin(j*pi/10))*r*scale) for j in range(20)])
            loft(tag,rows,'skin',caps=True,reverse=True,sub=1)
        for u,le in [(-4.75,13.5),(-1.55,15.1),(1.68,13.65),(4.73,10.55)]:
            finger('Finger spacing',158,u,-u*.38,160+le,1.29*u-.38,-u*.42-.72,1.52 if u<4 else 1.34)
        finger('Thumb spacing',149,-4.8,2.69,163,-10.47,3.84,2.07)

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
    dest=Vector((-6*S if close else -8*S,MID,Z-((133 if close else 295)-47)*S))
    data=bpy.data.cameras.new(style+' / '+name);data.type='ORTHO'
    data.ortho_scale=(200 if close else 550)*S
    cam=obj('Camera '+name,data,None)
    cam.location=dest+Vector((5*cos(radians(angle)),5*sin(radians(angle)),0))
    cam.rotation_euler=(dest-cam.location).to_track_quat('-Z','Y').to_euler()
    return cam
def render(name):
    close=name in ('throat','side','turn')
    scene.render.resolution_x=int((188 if close else 308)*args.scale*(2 if close else 1));scene.render.resolution_y=int((200 if close else 550)*args.scale*(2 if close else 1))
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
        s.render.resolution_x=924;s.render.resolution_y=1650;s.cycles.samples=20
        s.frame_set(1);s.camera=next(m.camera for m in s.timeline_markers if m.frame==1)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type!='VIEW_3D':continue
            a=area.spaces.active;a.overlay.show_overlays=False
            a.region_3d.view_distance=4.95;a.region_3d.view_location=(0,0,-.70)
            a.region_3d.view_perspective='CAMERA';a.region_3d.view_camera_zoom=12
            a.shading.type='SOLID';a.shading.color_type='TEXTURE';a.shading.light='STUDIO'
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

