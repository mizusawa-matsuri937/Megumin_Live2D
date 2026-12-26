"""Technical illustrations from actual transverse cuts of the deforming N01 mesh.
No older render is used. Positive twist is defined about the elbow-to-wrist axis.
"""
from arm_eval import *
from trial import save,digest
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache

INK='#292538'; MUTED='#615973'; RED='#a03758'; TEAL='#107e77'; WARM='#b7664a'; GRID='#eae9ed'
VARIANTS={'preserve':'分摊旋转 · 保体积', 'linear':'分摊旋转 · 线性', 'local':'集中扭腕 · 线性'}
DEFS={'preserve':'肘后 0.052 至 0.132 BU 渐转，腕带与手掌同步。', 'linear':'保持同一分摊权重，关闭保体积，检查前臂中段收缩。', 'local':'把扭转集中在腕心前后 0.016 BU，检查腕部缩细。'}
SZ=2

@lru_cache(None)
def font(size,bold=False,mono=False):
    path='SFNSMono.ttf' if mono else ('STHeiti Medium.ttc' if bold else 'STHeiti Light.ttc')
    return ImageFont.truetype('/System/Library/Fonts/'+path,size*SZ,index=0 if mono else 1)

class Board:
    def __init__(self):
        self.img=Image.new('RGB',(1600*SZ,1040*SZ),'#f7f5f2')
        self.d=ImageDraw.Draw(self.img)
    def write(self,x,y,t,size=23,color=INK,bold=False,align='l',mono=False):
        self.d.text((x*SZ,y*SZ),str(t),anchor=align+'m',font=font(size,bold,mono),fill=color)
    def line(self,points,color,width=2):
        self.d.line([tuple(z) for z in np.rint(np.array(points)*SZ).astype(int)],fill=color,width=int(width*SZ),joint='curve')
    def pane(self,x,y,w,h):
        self.d.rounded_rectangle([x*SZ,y*SZ,(x+w)*SZ,(y+h)*SZ],14*SZ,fill='white',outline='#dfdce2',width=SZ)
    def marker(self,x,y,r=5,color=INK):
        self.d.ellipse(((x-r)*SZ,(y-r)*SZ,(x+r)*SZ,(y+r)*SZ),fill=color)
    def export(self,path):
        self.img.resize((1600,1040),Image.Resampling.LANCZOS).save(ROOT/path)

def arm_basis(side):
    e,w,hinge,T,U,t,h=arm.frame(side)
    dorsal=np.array(json.loads((BASE/'E02-neck/records/joints.json').read_text())['hands'][side]['dorsal'])
    X=arm.unit(dorsal - (dorsal@t)*t)
    Y=np.cross(t,X)
    return e,t,np.column_stack([X,Y]),np.linalg.norm(w-e)

def axial(side,mesh,stations):
    e,t,P,length=arm_basis(side)
    p,f,ids,fids=mesh
    s=(p-e)@t
    a=s[f]
    lo,hi=a.min(1),a.max(1)
    patches=[]
    for u in stations:
        ok=(lo<=u)&(hi>u)
        unique,ix=np.unique(f[ok],return_inverse=True)
        patches.append((p[unique],ix.reshape(-1,3),ids[unique],fids[ok]))
    return patches

def closed(projected,f,z):
    # Stitch intersections by the original crossed edge, not by rounded positions.
    zi=z[f]
    positive=zi>0.
    i,j=np.where(positive!=positive[:,[1,2,0]])
    assert len(i)==2*len(f)
    a,b=f[i,j],f[i,(j+1)%3]
    lo,hi=np.minimum(a,b),np.maximum(a,b)
    eid=lo.astype('i8')*len(z)+hi
    order=np.argsort(eid)
    assert np.array_equal(eid[order[::2]],eid[order[1::2]])
    link=np.empty(len(i),dtype='i8')
    link[order]=order.reshape(-1,2)[:,::-1].ravel()
    traced=[0]
    for n in range(len(f)):
        traced.append(int(link[traced[-1]^1]))
    assert traced[-1]==0 and len(set(traced[:-1]))==len(f)
    coords=projected[a]+(projected[b]-projected[a])*(z[a]/(z[a]-z[b]))[:,None]
    poly=coords[np.asarray(traced)]
    area=.5*abs(np.sum(poly[:-1,0]*poly[1:,1]-poly[1:,0]*poly[:-1,1]))
    return poly,area

def prog(side,s,variant):
    e,t,P,L=arm_basis(side)
    return arm.smooth(s,L-.016,L+.016) if variant=='local' else arm.smooth(s,.052,.132)

def theta(side,s,variant,angle):
    r=prog(side,s,variant)
    # Actual rotation of a transverse radial vector in the continuum, prior to triangulation.
    k=2. if variant=='preserve' else 1.
    v=np.deg2rad(angle)/k
    return np.arctan2(r*np.sin(v),1-r+r*np.cos(v))*k

def measure(side,patch,u,variant,angle):
    e,t,P,L=arm_basis(side)
    p,f,ids,fids=patch
    z=(p-e)@t-u
    rest,a=closed((p-e)@P,f,z)
    if variant=='local':
        roll=prog(side,z+u,variant)
        weights=np.column_stack((np.zeros(len(z)),1-roll,roll,np.zeros(len(z))))
    else: weights=np.asarray(arm.components(p,side,'D')).T
    v,q=deform(p,side,(0,angle),weights=weights,method='DQ' if variant=='preserve' else 'LBS')
    z1=(v-e)@t-u
    assert np.max(abs(z-z1))<1.e-13 and np.array_equal(z>0.,z1>0.)
    new,b=closed((v-e)@P,f,z1)
    beta=theta(side,u,variant,angle)
    expected=rest@np.array([[np.cos(beta),np.sin(beta)],[-np.sin(beta),np.cos(beta)]])
    result=dict(station_BU=float(u),angle_deg=float(np.rad2deg(beta)),rest_area_BU2=float(a),
        posed_area_BU2=float(b),area_ratio=float(b/a),loops=1,segments=len(f),
        distance_to_rigid_max_BU=float(np.linalg.norm(expected-new,axis=1).max()),
        vertex_ids_sha256=digest(ids),triangles_sha256=digest(fids))
    return result,(expected,new)

def diagram(side,variant,angle,step,filename,records,curves):
    e,t,P,L=arm_basis(side)
    caption={'start':'起始','mid':'中间','target':'目标','return':'复位'}[step]
    b=Board()
    b.write(52,47,'E03    /    05      •      前臂与手腕',23,RED,True)
    b.write(1548,47,'N01     /     左侧横截面     /     '+caption,22,MUTED,align='r')
    b.write(52,109,'旋转时的截面收缩',42,INK,True)
    b.write(52,158,DEFS[variant],23,MUTED)
    b.write(1548,109,VARIANTS[variant]+'    '+f'{angle:+d}°',32,TEAL if variant=='preserve' else RED,True,'r')
    b.write(1548,158,'浅色为同角度刚性参考，实线为蒙皮后实切轮廓',21,MUTED,False,'r')
    labels=['前臂扭转中段','原前臂接续参考处','腕心']
    for i,(m,(expected,new)) in enumerate(zip(records,curves)):
        x=52+i*504
        b.pane(x,194,488,570)
        b.write(x+25,236,f'0{i+1}',21,RED,True,mono=True)
        b.write(x+71,236,labels[i],24,INK,True)
        b.write(x+462,236,f"{m['station_BU']:.5f} BU",19,MUTED,align='r',mono=True)
        center=np.array([x+244,458])
        scale=9020
        for j in range(-4,5):
            rx,ry=center[0]+j*.005*scale,center[1]+j*.005*scale
            g=GRID if j else '#c9c5d0'
            b.line([(rx,274),(rx,642)],g,1.0)
            b.line([(center[0]-184,ry),(center[0]+184,ry)],g,1.0)
        color=TEAL if m['area_ratio']>.98 else RED
        px=lambda a:a*[scale,-scale]+center
        b.line(px(expected),'#c4c1c9',6)
        b.line(px(new),color,3)
        angle_i=np.deg2rad(m['angle_deg'])
        end=center+np.array([np.cos(angle_i),-np.sin(angle_i)])*77
        b.line([center,end],WARM,2.5);b.marker(*end,4,WARM);b.marker(*center,4,INK)
        b.write(x+29,675,'面积保留',18,MUTED);b.write(x+459,675,'截面旋角',18,MUTED,align='r')
        b.write(x+27,720,f"{100*m['area_ratio']:.2f}%",32,color,True,mono=True)
        b.write(x+459,720,f"{m['angle_deg']:+.1f}°",28,INK,False,'r',True)
    b.pane(52,783,1496,175)
    b.write(81,820,'前臂旋转分配',22,INK,True)
    b.write(81,862,'从肘心沿肘腕轴量取',18,MUTED)
    b.write(81,895,'横截面网格  0.005 BU',18,MUTED)
    start,end=.0,.176
    px=lambda a:378.+a/(end-start)*1110
    py=lambda a:908.-np.rad2deg(a)/60.*86.
    s=np.linspace(start,end,250)
    b.line([(px(start),py(0)),(px(end),py(0))],'#d2ced7',1.5)
    b.line([(px(start),822),(px(end),822)],GRID,1.)
    b.write(355,821,'60°',18,MUTED,align='r');b.write(355,909,'0°',18,MUTED,align='r')
    for i,m in enumerate(records):
        a=m['station_BU'];xx=px(a)
        b.line([(xx,814),(xx,912)],'#d2ced7',1.5)
        b.write(xx,935,f'0{i+1}',16,MUTED,align='m',mono=True)
    b.write(px(0.),935,'肘',17,MUTED,align='m')
    tone=TEAL if variant=='preserve' else RED
    b.line(np.stack([px(s),py(theta(side,s,variant,angle))],axis=1),tone,3.)
    for m in records:
        b.marker(px(m['station_BU']),py(np.deg2rad(m['angle_deg'])),5,tone)
    b.write(53,996,'工程图  ·  基于 N01 原三角面与实测肘腕轴的局部数值求值，按横切闭环积分。截面旋角取该平面的连续权重场。',19,MUTED)
    b.write(1548,996,'E03   /   05',18,MUTED,align='r',mono=True)
    b.export(filename)

def main():
    data=load('arms')
    frames=[]; results={}
    for side in 'LR':
        e,t,P,L=arm_basis(side)
        seam=np.array(J['seam.'+side]['xyz'])
        stations=[.092,float((seam-e)@t),float(L)]
        patches=axial(side,section(data,side,lambda t,r,a,u:(a>.07)&(u<.010)),stations)
        results[side]=[]
        for variant in VARIANTS:
            for step,angle in [('target',60),('mid',30),('start',0),('return',0),('negative',-60)]:
                measures,curves=zip(*(measure(side,p,u,variant,angle) for p,u in zip(patches,stations)))
                results[side].append(dict(variant=variant,step=step,axial_deg=angle,sections=measures))
                if side=='L' and step!='negative':
                    file=f'roll_{variant}_{step}.png'
                    diagram(side,variant,angle,step,file,measures,curves)
                    frames.append(dict(src='team/05/'+file,angle=0,label='左腕横剖',mode='section',step=step,
                        variant=VARIANTS[variant],pair='arm05_twist_transverse'))
                print(side,variant,angle,[round(m['area_ratio'],5) for m in measures])
    save('wrist_sections.json',results)
    save('gallery.json',[dict(id='arm05_twist',title='扭腕时的截面收缩',group='compare',frames=frames)])

if __name__=='__main__':main()
