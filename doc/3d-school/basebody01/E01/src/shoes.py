"""E01 removable court shoes and ribbed ankle sleeves. +X front; sign*Y lateral.
All local drafting values use 0.001 BU. No character geometry is touched.
"""
from math import sin, cos, exp, pi, tau
import numpy as np
import bpy,bmesh
from outfit import shader

# Heel, toe and progressively narrower throat with a shallow scalloped collar.
# z, back x, front x, half width, medial arch relief, toe squareness, front taper
LAST=np.array([
 (14.2,-13.0,111.7,28.5,5.3,.38,.15),
 (19.2,-13.1,112.1,28.5,5.2,.37,.15),
 (25.7,-13.2,111.5,28.2,5.0,.37,.15),
 (31.8,-13.4,109.2,27.5,4.5,.35,.14),
 (35.9,-13.4,104.1,26.5,3.9,.32,.12),
 (39.2,-13.3,93.0,25.1,2.9,.30,.09),
 (42.4,-12.9,77.0,24.0,2.1,.26,.07),
 (46.7,-12.4,65.6,23.1,1.4,.21,.04),
 (51.8,-11.5,57.6,22.5,.7,.15,.01),
 (56.2,-10.5,52.7,22.0,.3,.11,0),
 (60.4,-9.4,49.4,21.1,.1,.08,0),
 (64.5,-8.3,47.7,20.4,.0,.06,0),
 (66.4,-7.7,47.0,20.1,.0,.05,0)
],float)
def _ease(x):
    x=np.clip(x,0.,1.)
    return x*x*(3-2*x)
def _cubic(table,t):
    u=np.clip(t,0,len(table)-1)
    k=np.minimum(np.floor(u).astype(int),len(table)-2)
    a=table[np.maximum(0,k-1)];b=table[k];c=table[k+1];d=table[np.minimum(k+2,len(table)-1)]
    z=(u-k)[...,None]
    return b+.5*z*(c-a+z*(2*a-5*b+4*c-d+z*(3*(b-c)+d-a)))
def _last(u,v):
    u,v=np.broadcast_arrays(u,v)
    z,back,front,w,arch,sq,tr=np.moveaxis(_cubic(LAST,v),-1,0)
    a=np.cos(u);b=np.sin(u)
    x=(front+back)*.5+(front-back)*.5*a
    y=w*b*(1+sq*a*a+tr*a-.245*np.minimum(a,0)**2*_ease((9-v)/6))
    y+=np.where(b<0,1.,-.37)*arch*np.exp(-((x-33.)/18)**2)*np.abs(b)
    y-=2.25*np.maximum(0,a)**2*_ease((7-v)/4)
    z+=_ease((v-6)/6)*(-8.1*b*b+.25*a-1.75)
    z-=3.2*_ease((x-56)/41)*_ease((v-.4)/4)
    x+=2.1*_ease((v-7.0)/5)*np.maximum(0,-a)**2
    y*=1.+.012*_ease((v-7.)/5)
    return np.stack((x,y,z),-1)
def _offset(u,v,d):
    p=_last(u,v)
    cross=np.cross(_last(u+.001,v)-_last(u-.001,v),_last(u,v+.001)-_last(u,v-.001))
    return p+cross*(np.broadcast_to(d,p.shape[:-1])/np.maximum(np.linalg.norm(cross,axis=-1),1e-10))[...,None]
def _palette():
    return [shader('E01 · Court | '+name,c,edge,em) for name,c,edge,em in [
        ('01 Aubergine · 鞋身',(64,53,73),.28,.37),('02 Oat · 羊皮白',(201,190,175),.25,.22),
        ('03 Berry · 莓红',(158,53,75),.32,.32),('04 Parchment · 中底',(177,159,144),.22,.23),
        ('05 Umber · 止滑胶',(48,38,55),.26,.34),('06 Honey · 淡金',(222,176,115),.28,.24),
        ('07 Damson · 罗口',(89,72,96),.24,.39),('08 Ink · 内衬',(38,29,46),.25,.31),
        ('09 Edge · 织边',(116,39,62),.26,.37),('10 Mist · 袜身',(73,61,82),.23,.40),
    ]]

class _Workshop:
    def __init__(self,collection,sign,materials):
        self.col=collection;self.s=sign;self.m=materials;self.objects=[]
    def make(self,label,P,F,I,sub=1):
        p=np.array(P,float).reshape(-1,3)
        p[:,1]=self.s*(p[:,1]+(66.7 if self.s>0 else 67.4))
        name='E01.Court.'+('L' if self.s>0 else 'R')+' | '+label
        mesh=bpy.data.meshes.new(name);mesh.from_pydata(p*.001,[],F);mesh.update()
        for mat in self.m:mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index',np.array(I,'i'))
        bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
        if bm.calc_volume(signed=True)<0:bmesh.ops.reverse_faces(bm,faces=bm.faces[:])
        bm.to_mesh(mesh);bm.free()
        mesh.polygons.foreach_set('use_smooth',np.ones(len(mesh.polygons),bool));mesh.update()
        ob=bpy.data.objects.new(name,mesh);self.col.objects.link(ob);self.objects.append(ob)
        ob['E01_layer']='socks' if label.startswith('Ankle') else 'shoes'
        ob['E01_side']='L' if self.s>0 else 'R'
        if sub:
            q=ob.modifiers.new('E01 · 柔边','SUBSURF');q.levels=q.render_levels=sub
        return ob
    def loft(self,label,rows,closed=False):
        n=len(rows[0][0]);P=[r for r,m in rows];F=[];I=[]
        for k,(r,m) in enumerate(rows):
            if k==0 and not closed:continue
            start=(k-1)%len(rows)*n
            for i in range(n):
                j=(i+1)%n
                F.append([start+i,start+j,k*n+j,k*n+i]);I.append(m)
        points=np.vstack(P).tolist()
        if not closed:
            # A transfinite quad grid spans the insole and outsole without a fan pole.
            for ring,m in ((0,4),(len(rows)-1,7)):
                b=ring*n
                W,H=18,n//2-18
                ids=np.zeros((H+1,W+1),int)
                ids[0,:]=b+np.arange(-W//2,W//2+1)%n
                ids[-1,:]=b+np.arange(n//2+W//2,n//2-W//2-1,-1)
                ids[:,0]=b+(-W//2-np.arange(H+1))%n
                ids[:,-1]=b+W//2+np.arange(H+1)
                p=np.array(points)[ids]
                x,y=np.meshgrid(np.linspace(0,1,W+1),np.linspace(0,1,H+1))
                x=x[...,None];y=y[...,None]
                strip=(1-x)*p[:,0:1]+x*p[:,-1:]
                grid=strip+(1-y)*(p[0]-strip[0])+y*(p[-1]-strip[-1])
                for _ in range(36):
                    grid[1:-1,1:-1]=.25*(grid[2:,1:-1]+grid[:-2,1:-1]+grid[1:-1,2:]+grid[1:-1,:-2])
                count=(W-1)*(H-1)
                ids[1:-1,1:-1]=np.arange(count).reshape((H-1,W-1))+len(points)
                points.extend(grid[1:-1,1:-1].reshape(-1,3).tolist())
                for i in range(H):
                    for j in range(W):
                        F.append([ids[i,j],ids[i,j+1],ids[i+1,j+1],ids[i+1,j]])
                        I.append(m)
        self.make(label,points,F,I)
    def patch(self,label,u,v,z1,z2,mat,edge):
        if not label.startswith('Strap'):
            def refine(arr):
                a=np.concatenate([arr[:1],.83*arr[:1]+.17*arr[1:2],arr[1:-1],
                                  .83*arr[-1:]+.17*arr[-2:-1],arr[-1:]])
                return np.concatenate([a[:,:1],.8*a[:,:1]+.2*a[:,1:2],a[:,1:-1],
                                       .8*a[:,-1:]+.2*a[:,-2:-1],a[:,-1:]],axis=1)
            u,v=refine(u),refine(v)
            if not np.isscalar(z1):
                z1,z2=refine(z1),refine(z2)
        R,C=u.shape
        inside=_offset(u,v,z1);outside=_offset(u,v,z2)
        F=[];I=[];n=R*C
        for k in [0,n]:
            for j in range(R-1):
                for i in range(C-1):
                    a=k+j*C+i
                    F.append([a,a+1,a+C+1,a+C])
                    I.append(mat(j,i,R,C) if callable(mat) else mat)
        rim=list(range(C))+list(range(2*C-1,n,C))+list(range(n-2,n-C-1,-1))+list(range(n-2*C,0,-C))
        for i,a in enumerate(rim):
            b=rim[i-1]
            F.append([b,a,a+n,b+n]);I.append(edge)
        self.make(label,[inside,outside],F,I)
    def sleeve(self):
        t=np.arange(96)*tau/96
        rows=[]
        def row(z,lo,hi,w,m,rib=0):
            mod=1+rib*np.cos(t*32)
            x=(lo+hi)*.5+(hi-lo)*.5*np.cos(t)*mod
            y=w*np.sin(t)*mod-.13
            rows.append((np.stack((x,y,np.full_like(x,z)),1),m))
        shaft=[
            (52.5,-6.5,49.9,18.20),(52.98,-6.38,49.61,18.15),(53.75,-6.14,49.12,18.04),(56,-5.4,47.5,17.72),(60,-3.65,44.1,17.5),
            (65,-2.2,41.0,16.4),(70,-1.65,39.5,15.4),(77,-1.35,39.0,14.9),
            (84,-1.4,39.15,15.3),(92,-1.48,39.9,15.75),(103,-1.58,40.63,16.4),
            (115,-1.8,41.7,17.25),(124,-2.,42.6,17.85),(129,-2.15,43.2,18.3),
            (132,-2.27,43.44,18.56),(134,-2.34,43.67,18.72),(135,-2.38,43.8,18.82),
            (136,-2.42,43.9,18.91),(140,-2.59,44.4,19.29),(143,-2.76,44.75,19.65),
            (145.2,-2.88,45.15,19.98),(146,-2.9,45.23,20.04)]
        for z,a,b,w in shaft:
            narrow=.78*_ease((z-74)/24)
            a+=narrow;b-=narrow;w-=narrow
            edge=.32 if z>=132 else .0
            col=9 if z<=132 else 6 if z<=134 else 5 if z<=135 else 6 if z<=136 else 2 if z<=140 else 1 if z<=143 else 6
            row(z,a-edge,b+edge,w+edge,col,.011 if edge else .003)
        for z,a,b,w in shaft[::-1]:
            n=.74+.78*_ease((z-74)/24)
            row(z,a+n,b-n,w-n,6 if z>=145 else 9)
        def lip(a,b,h,m):
            for k in range(1,6):
                t=k*pi/6
                p=a+.5*(1-cos(t))*(b-a)
                p[:,2]+=h*sin(t)
                yield p,m
        k=len(shaft)
        rows=rows[:k]+list(lip(rows[k-1][0],rows[k][0],.54,6))+rows[k:]+list(lip(rows[-1][0],rows[0][0],-.37,9))
        self.loft('Ankle · 短袜',rows,True)
    def shoe(self):
        t=np.arange(112)*tau/112
        rows=[]
        base=_last(t,0)
        x=base[:,0];y=base[:,1]
        rise=1.25*np.exp(-((x-39)/12)**2)+3.3*_ease((x-88)/27)+.55*_ease((-6-x)/9)
        rise=np.maximum(0,rise-.09)
        def sole(h,d,w,m):
            z=h+rise*w
            rows.append((np.stack((49+(x-49)*(1+d/62),y*(1+d/26),z),axis=1),m))
        for h,d,w,m in [(0,-2,0,4),(0,-1.55,0,4),(0,-1.3,0,4),(.18,-.83,.18,4),
                        (.55,-.41,.49,4),(1.45,.04,.85,4),(2.35,.37,1,4),(2.72,.56,1,4),
                        (2.93,.71,1,3),(3.65,1.07,.95,3),(5.15,1.32,.9,1),
                        (8.3,1.37,.86,1),(8.62,1.35,.86,1),(8.85,1.36,.86,2),
                        (10.09,1.38,.78,2),(10.42,1.4,.78,1),(13.17,1.28,.56,1),
                        (13.55,1.15,.53,1),(13.93,.71,.44,1),(14.21,.3,.3,3)]:
            sole(h,d,w,m)
        for v in np.linspace(.33,12,47):
            d=.69*_ease((v-9.8)/.7)
            rows.append((_offset(t,v,d),0 if v<=9.6 else 6 if v<=9.96 else 2 if v<=10.62 else 0))
        for v,d,m in [(12,-.1,0),(11.95,-1.1,6),(11.68,-1.45,7),(11.38,-1.5,7),(10.5,-1.4,7)]:
            rows.append((_offset(t,v,d),m))
        for v in np.linspace(10,1,25):
            rows.append((_offset(t,v,-1.08),7))
        sole(17.7,-1.75,.0,7);sole(17.75,-2.1,.0,7);sole(17.75,-2.88,.0,7)
        self.loft('Last · 鞋楦与分层外底',rows)
        # Ivory cap wrapped over the toe and a ribbed, removable hook-and-loop closure.
        U,T=np.meshgrid(np.linspace(-1.045,1.045,63),np.linspace(0,1,29))
        V=.38+T*(4.97*np.sqrt(np.maximum(0,1-(U/1.07)**2))+.04)
        self.patch('Cap · 暖白包头',U,V,.23,.88,lambda j,i,r,c:3 if j==r-3 else 1,3)
        U,T=np.meshgrid(np.linspace(-.48,.48,29),np.linspace(0,1,19))
        V=5.9+T*(5.85-.88*(U/.48)**4)
        self.patch('Tongue · 鞋舌',U,V,.14+.75*_ease((V-9.8)/.7),.95+.75*_ease((V-9.8)/.7),0,7)
        U,T=np.meshgrid(np.linspace(-1,1,65),[0,.025,.055,.12,.18,.25,.33,.43,.50,.57,.67,.75,.82,.88,.945,.975,1])
        center=6.36+2.42*T
        v0=1.23+.12*T
        V=center-(center-v0)*U**2
        x0=_last(0,center)[...,0]-3.25*U**2
        bounds=_cubic(LAST,V)
        U=np.sign(U)*np.arccos(np.clip((2*x0-bounds[...,1]-bounds[...,2])/(bounds[...,2]-bounds[...,1]),-1,1))
        lift=.17+1.16*_ease((.785-np.abs(U))/.282)
        self.patch('Strap · 莓红搭带',U,V,lift,lift+1.06,
            lambda j,i,r,c:8 if j in (0,r-2) else 1 if j in (1,r-3) else 2,8)
        U,T=np.meshgrid(np.linspace(pi-.29,pi+.29,19),np.linspace(0,1,24))
        V=.47+9.05*T
        self.patch('Heel · 后跟补强',U,V,.085,.79,
            lambda j,i,r,c:8 if i in (0,c-2) else 2,8)
        for d in [1,-1]:
            U,T=np.meshgrid(np.linspace(1.66,2.72,35),[0,.055,.23,.50,.88,.94,1])
            f=(U-1.66)/1.06
            V=2.4+f*3.42+T*(1.21+.44*f)
            self.patch('Trim · 侧面滚边 '+str(d),d*(U-.073*(T-.5)),V,.095,.63,
                lambda j,i,r,c:5 if j==r-3 else 6,0)

def build(collection):
    objects=[];materials=_palette()
    for sign in (1,-1):
        bench=_Workshop(collection,sign,materials)
        bench.sleeve();bench.shoe()
        objects.extend(bench.objects)
    return objects
