"""C2-1. Read C01 mesh streams and intersect horizontal scan planes in Blender coordinates.
Run with Python -B. C01 inputs are opened read-only. No generated model or edited image."""
from pathlib import Path
import sys
import json
import math
import hashlib
from functools import lru_cache
import numpy as np
from PIL import Image
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
C01=BASE.parents[1]/"stageC"
sys.path.insert(0,str(C01/"src"))
import finger_check as f
S=1.075/1520
VIEW={0:'front', -45:'right45',45:'left45', -90:'right90',90:'left90'}
def Z(y):
    return .492+(759.5-y)*S
def t_tex(uv,tex):
    # Sample native 8-bit texels. UV coordinates in the GLB start at the upper left.
    h,w=tex.shape[:2]
    q=np.floor(uv*np.array([w,h])).astype(int)
    return tex[q[...,1]%h,q[...,0]%w]
def html_color(rgb):
    return '#%02x%02x%02x'%tuple(rgb)
def rotate(a):
    r=math.radians(a);c,s=math.cos(r),math.sin(r)
    return np.array([[-s,c],[c,s]])
class Mesh:
    def __init__(self):
        with f.INPUT.open('rb') as inp:
            self.sha256=hashlib.file_digest(inp,'sha256').hexdigest()
        assert self.sha256==json.loads((C01/'records/decoded.json').read_text())['sha256']
        argv=sys.argv;sys.argv=argv+['--color']
        try:self.p,self.f,self.t,(self.uv,im)=f.mapped_arrays()
        finally:sys.argv=argv
        self.tex=np.asarray(im.convert('RGB'))
        self.floor=np.empty(len(self.f),dtype='float32')
        self.ceil=np.empty_like(self.floor)
        for j in range(0,len(self.f),250000):
            sl=slice(j,j+250000)
            zz=self.p[self.f[sl],1]
            self.floor[sl]=zz.min(1)
            self.ceil[sl]=zz.max(1)
    @lru_cache(maxsize=12)
    def section(self,y):
        z=Z(y)
        h=z-self.t[1]
        ids=np.flatnonzero((self.floor<=h)&(self.ceil>=h))
        tri=self.f[ids]
        pts=(self.p[tri].astype(float)+self.t)[...,[0,2,1]]*[1,-1,1]
        above=pts[:,:,2]>z
        eid,ci=np.nonzero(above!=above[:,[1,2,0]])
        ci1=(ci+1)%3
        a,b=pts[eid,ci],pts[eid,ci1]
        w=(z-a[:,2])/(b[:,2]-a[:,2])
        xy=(a[:,:2]+(b[:,:2]-a[:,:2])*w[:,None]).reshape((-1,2,2))
        ua,ub=self.uv[tri[eid,ci]].astype(float),self.uv[tri[eid,ci1]].astype(float)
        uv=(ua+(ub-ua)*w[:,None]).reshape((-1,2,2))
        return ids[eid[::2]],xy,uv
    def plane(self,y,angle):
        ids,xy,uv=self.section(y)
        return ids,xy@rotate(angle),uv
    @lru_cache(maxsize=5)
    def image(self,angle):
        return np.asarray(Image.open(C01/'review/C01'/(VIEW[angle]+'.png')).convert('RGB'))
    def rays(self,y,angle,xs):
        ids,p,uv=self.plane(y,angle)
        xx=p[:,:,0]/S+429.5
        start,stop=xx.min(1),xx.max(1)
        for x in xs:
            sel=(start<=x)&(stop>x)
            w=(x-xx[sel,0])/(xx[sel,1]-xx[sel,0])
            ps,uvs=p[sel],uv[sel]
            hits=ps[:,0]+(ps[:,1]-ps[:,0])*w[:,None]
            uvw=uvs[:,0]+(uvs[:,1]-uvs[:,0])*w[:,None]
            rgb=t_tex(uvw,self.tex)
            p3=hits@rotate(angle).T
            order=np.argsort(-hits[:,1])
            yield dict(x=int(x),y=y,a=angle,z=round(Z(y),8),
                render=html_color(self.image(angle)[y,x]),
                intersections=[dict(id=int(ids[sel][i]),depth=round(float(hits[i,1]),8),
                    xy=np.round(p3[i],8).tolist(),base=html_color(rgb[i]))
                    for i in order])


def report(m):
    from itertools import groupby
    # Each ray starts on camera side. The first point is the nearest surface.
    def sample(x,y,a=0):
        return next(m.rays(y,a,[x]))
    def scan(y,x0,x1):
        return [[s[0]['x'],s[-1]['x'],n] for n,g in groupby(
            m.rays(y,0,range(x0,x1+1)),lambda h:len(h['intersections'])) if (s:=list(g)) and n]
    def skin(y):
        def is_tone(h):
            r,g,b=bytes.fromhex(h['intersections'][0]['base'][1:])
            return r>220 and g>159 and b<g
        return [h['x'] for h in m.rays(y,-45,range(499,526)) if is_tone(h)]
    spans={}
    for y in (638,642,646,650,654,660,666,670,678,686,690):
        q=skin(y);spans[y]=[min(q),max(q),len(q)] if q else None
    # The two center fold ends lie in disjoint depth bands. Project their actual
    # cut endpoints onto the horizontal axis, no screen-space dilation or offsets.
    row=678
    ids,p,uv=m.section(row)
    points=p.reshape(-1,2)
    inner=points[(abs(points[:,1])<.011)&(points[:,0]>.065)&(points[:,0]<.083)]
    outer=points[(abs(points[:,1])<.011)&(points[:,0]>.084)]
    cover={}
    for angle in (0,-15,-20,-30,-45,45):
        d=rotate(angle)[:,0]
        r=(inner@d).max()
        l=(outer@d).min()
        cover[angle]=dict(inner_last_px=round(float(r/S+429.5),4),
                          outer_first_px=round(float(l/S+429.5),4),
                          overlap_BU=round(float(r-l),8))
    assert spans[678]==[505,516,12]
    assert cover[0]['overlap_BU']>0>cover[-45]['overlap_BU']
    samples=[
        ("翻领",403,165),("披肩外缘",535,243),("披肩中段",335,265),
        ("圆扣中心",430,265),("圆扣嵌边",405,265),("编绳外段",330,307),
        ("编绳近扣",354,290),("垂带侧",410,385),("垂带另一侧",448,385),
        ("领带中线",430,385),("领带外缘",406,420),("领带尖部",430,445),
        ("右侧门襟",384,413),("扣针近框",403,490),("扣针中段",411,490),
        ("扣眼",448,490),("皮带",477,490),
        ("右袖上段",168,546),("右袖口",153,603),("左袖上段",691,546),("左袖口",706,603),
        ("裙摆重叠",430,678),("裙摆与前腿",400,680),("裙摆外侧",503,680),
        ("右侧外套",280,743),("外套后摆中心",430,960),("橘色菱形",220,960)
    ]
    front={label:sample(x,y) for label,x,y in samples}
    right={x:sample(x,row,-45) for x in (502,504,505,511,516,517,520)}
    for x,h in right.items():
        assert (len(h['intersections'])==4)==(505<=x<=516)
    for side in ('左','右'):
        r=front[side+'袖口']['intersections']
        assert len(r)==6
        front[side+'袖口']['wrist_gaps_BU']=[
            round(r[i]['depth']-r[i+1]['depth'],8) for i in (1,3)]
    counts={}
    for y in (165,265,385,420,490,678):
        counts[f'front_center_y{y}']=scan(y,382,477)
    for y in (530,546,550,555,570,603):
        counts[f'right_sleeve_y{y}']=scan(y,70,272)
        counts[f'left_sleeve_y{y}']=scan(y,588,789)
    return dict(compatible_sha=m.sha256, unit="Blender units",
                projection="860x1520 orthographic, scale 1.075, center Z .492. Zero-based pixel centers. Positive depth toward camera. Angle -45 is character right.",
                section="row 678. center fold ends within |Y| < .011. Inner piece .065<X<.083, outer piece X>.084.",
                texture="sRGB nearest GLB base texel at ray intersection, render is corresponding Cycles pixel. Positions XY are Blender coordinates.",
                overlap=cover,
                first_tone_x_min_max_count=spans, right45=right, front=front,
                front_intersection_runs_x_first_last_count=counts)
def cross_check(m,r):
    """Recheck selected probes directly in 3D by ray/triangle intersection."""
    probes=list(r['front'].values())+list(r['right45'].values())
    err=0.0
    count=0
    for rec in probes:
        z=rec["z"]
        # Recover full precision by projection for the independent ray.
        z=.492+(760-(rec["y"]+.5))*1.075/1520
        h=z-m.t[1]
        ids=np.flatnonzero((m.floor<=h)&(m.ceil>=h))
        ti=m.f[ids]
        tri=(m.p[ti].astype(float)+m.t)[...,[0,2,1]]*[1,-1,1]
        th=math.radians(rec["a"])
        camera=np.array([math.cos(th),math.sin(th),0.])
        horizontal=np.array([-math.sin(th),math.cos(th),0.])
        origin=np.array([0,0,z])+camera*2.7+horizontal*((rec["x"]+.5-430)*1.075/1520)
        d=-camera
        a,b,c=tri.transpose(1,0,2)
        e1=b-a;e2=c-a
        p=np.cross(d,e2);det=np.einsum("ij,ij->i",e1,p)
        d_ok=np.abs(det)>1e-16
        inv=np.divide(1.0,det,where=d_ok,out=np.zeros_like(det))
        tv=origin-a
        u=inv*np.einsum("ij,ij->i",tv,p)
        q=np.cross(tv,e1)
        v=inv*(q@d)
        t=inv*np.einsum("ij,ij->i",e2,q)
        good=np.flatnonzero(d_ok & (u>=0.) & (v>=0.) & (u+v<=1.) & (t>0.))
        good=good[np.argsort(t[good])]
        expected=rec["intersections"]
        assert ids[good].tolist()==[hit["id"] for hit in expected]
        assert np.all(det[good[::2]]>0.) and np.all(det[good[1::2]]<0.)
        bary=np.stack([1-u[good]-v[good],u[good],v[good]],axis=1)
        uv=np.einsum("ni,nij->nj",bary,m.uv[ti[good]])
        rgbs=t_tex(uv,m.tex)
        assert [html_color(rgb) for rgb in rgbs]==[hit["base"] for hit in expected]
        err=max(err,float(np.max(abs(2.7-t[good]-[hit["depth"] for hit in expected]))))
        count+=len(expected)
    assert err<1e-8
    return dict(method="Independent 3D Moller-Trumbore triangle tests against plane clipping",
        sample_rays=len(probes),intersections=count,agreed_faces_colors_and_alternating_crossings=True,max_depth_difference_BU=err)

def plot_data(m,r):
    # A stack of ray intervals is a direct cross-section. Only filled spans
    # inside the plot window are returned. No source artwork is altered.
    ids,xy,uv=m.section(678)
    span=[]
    y0,y1=-.025,.031
    for y in np.linspace(y0,y1,841):
        a,b=xy[:,:,1].min(1),xy[:,:,1].max(1)
        ns=np.where((a<=y)&(b>y))[0]
        c=xy[ns]
        f=(y-c[:,0,1])/(c[:,1,1]-c[:,0,1])
        xs=c[:,0,0]+f*(c[:,1,0]-c[:,0,0])
        order=np.argsort(-xs)
        colors=t_tex(uv[ns,0]+(uv[ns,1]-uv[ns,0])*f[:,None],m.tex)
        assert len(order)%2==0
        for i,j in order.reshape(-1,2):
            if xs[i]>.05 and xs[j]<.1:
                span.append([round(float(y),7), round(float(min(.1,xs[i])),7),
                             round(float(max(.05,xs[j])),7),html_color(colors[i])])
    depth=[[a['x'],a['intersections'][0]['depth'],a['intersections'][0]['base']]
           for a in m.rays(678,-45,range(490,531))]
    rows=[]
    for label in ('翻领','圆扣中心','编绳外段','垂带侧','领带中线','扣针中段','右袖口','左袖口','右袖上段'):
        a=r['front'][label]
        rows.append(dict(name=label,x=a['x'],y=a['y'],hits=[h['depth'] for h in a['intersections']]))
    return dict(span=span,depth=depth,rows=rows,
                front=r['front']['裙摆重叠']['intersections'][0]['xy'],
                right=r['right45'][511]['intersections'][0]['xy'])
if __name__=="__main__":
    model=Mesh()
    data=report(model)
    data['cross_check']=cross_check(model,data)
    if "--plot" in sys.argv:
        print(json.dumps(plot_data(model,data),ensure_ascii=False))
    else:
        (BASE/"rays.json").write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
        print("Verified C01 and saved",len(data['front']),"+",len(data['right45']),"sample rays")


