"""Original technical diagrams computed from the anonymous local trial arrays.
No camera or beauty render is consumed. Same coordinates and triangle intersections in SVG and PNG.
"""
import sys
sys.dont_write_bytecode=True
from common import *
from PIL import Image, ImageFont, ImageDraw
import html
from functools import lru_cache

BG='#f4f4ee'; FG='#182f38'; MUTED='#5a7175'; GRID='#e2e6df'; CARD='#fffffc'; TEAL='#006961'; ORANGE='#ba4d2e'; STEEL='#376577'
S=2
W,H=1720,1090
@lru_cache
def font(size,bold,latin):
    if latin:
        return ImageFont.truetype('/System/Library/Fonts/Menlo.ttc',size*S,index=1 if bold else 0)
    return ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',size*S,index=2 if bold else 0)
def rgb(col):
    if isinstance(col,str): return col
    return '#%02x%02x%02x'%tuple(int(v) for v in col)
class Board:
    def __init__(self):
        self.im=Image.new('RGB',(W*S,H*S),BG)
        self.ctx=ImageDraw.Draw(self.im)
        self.buf=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Hiragino Sans GB, PingFang SC, sans-serif"><rect width="100%" height="100%" fill="{BG}"/>']
    def box(self,x,y,w,h,c):
        self.ctx.rectangle([x*S,y*S,(x+w)*S,(y+h)*S],fill=c)
        self.buf.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')
    def txt(self,x,y,val,size,c=FG,bold=False,latin=False,align='start'):
        f=font(size,bold,latin)
        self.ctx.text((x*S,y*S),val,fill=c,font=f,anchor={'start':'ls','middle':'ms','end':'rs'}[align])
        key=' font-family="Menlo, monospace"' if latin else ''
        self.buf.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{600 if bold else 400}" fill="{c}" text-anchor="{align}"{key}>{html.escape(val)}</text>')
    def poly(self,q,c=None,stroke=None,width=1,closed=False):
        q=np.asarray(q)
        raw=[tuple(k) for k in np.round(q*S).astype(int)]
        if c:self.ctx.polygon(raw,fill=c)
        if stroke:self.ctx.line(raw+([raw[0]] if closed else []),fill=stroke,width=max(1,round(width*S)),joint='curve')
        shape='polygon' if closed else 'polyline'
        pts=' '.join('%.1f,%.1f'%(u,v) for u,v in q)
        args='' if not stroke else f' stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"'
        self.buf.append(f'<{shape} points="{pts}" fill="{c or "none"}"{args}/>')
    def line(self,x,y,u,v,c,w=1):
        self.poly([(x,y),(u,v)],stroke=c,width=w)
    def save(self,name):
        self.buf.append('</svg>')
        path=HERE/'images'
        (path/(name+'.svg')).write_text('\n'.join(self.buf))
        self.im.resize((W,H),Image.Resampling.LANCZOS).save(path/(name+'.png'))
def section(p,f):
    # Plane x=0 in the hinge basis; no rasterization or smoothing of the curves.
    tri=p[f]
    u=tri.reshape(-1,3)
    v=np.roll(tri,-1,axis=1).reshape(-1,3)
    cut=(u[:,2]<0)!=(v[:,2]<0)
    ids,n=np.unique(np.nonzero(cut)[0]//3,return_counts=True)
    assert np.all(n==2)
    u,v=u[cut],v[cut]
    pts=(u+(v-u)*(u[:,2:3]/(u[:,2:3]-v[:,2:3])))[:,:2]
    return pts.reshape(-1,2,2),ids
def palette(x):
    return np.stack([np.interp(x,[0,.25,.5,.75,1],cols) for cols in [(41,48,224,227,192),(86,155,188,128,66),(116,156,106,65,47)]],axis=-1)
def make(part):
    name='左肘' if part=='elbow' else '左膝'
    deg=SAMPLES[part][-2]
    k='a'+str(deg)
    data=np.load(HERE/(part+'.npz'))
    f,q=data['f'],data['c_f']
    d={m:np.load(HERE/(part+'_'+m+'.npz')) for m in ['C2_DQ','C3_DQ','B2_Cage']}
    met=json.loads((HERE/'routes.json').read_text())[part]
    def tolocal(v):
        t,r,x=span(part,v)
        return np.column_stack([r,t,x])
    v=tolocal(d['C3_DQ'][k])
    cage=tolocal(d['B2_Cage']['control_'+k])
    spans=np.vstack((cage,v))[:,:2]
    lo=spans.min(0); hi=spans.max(0)
    mid=.5*(lo+hi)
    scale=420/np.max(hi-lo)
    board=Board()
    board.txt(63,57,'E03   /   TEST 10      ·      '+('ELBOW' if part=='elbow' else 'KNEE')+'   /   LEFT',22,TEAL,True,True)
    board.txt(62,126,f'{name} {deg}°    权重、控制笼与弯曲截面',46,FG,True)
    board.txt(1656,70,'N01     /     Blender 5.3',20,MUTED,False,True,'end')
    board.txt(1656,119,'工程图  ·  同尺度正投影',23,MUTED,False,False,'end')
    centers=[310,860,1410]
    headings=['C3   远端骨权重','B2   设计笼变形','C2 / C3   内弯截面']
    for i,x in enumerate(centers):
        board.box(x-255,170,510,620,CARD)
        board.txt(x-224,225,headings[i],27,FG,True)
        board.line(x-224,245,x+224,245,GRID,1.5)
        for tick in np.arange(-.25,.25,.01):
            gx=x+scale*(tick-mid[0]); gy=480+scale*(tick-mid[1])
            if abs(gx-x)<224:board.line(gx,258,gx,703,GRID,.65)
            if abs(gy-480)<220:board.line(x-224,gy,x+224,gy,GRID,.65)
    def coord(v,i):
        return (v[...,:2]-mid)*scale+np.array([centers[i],480])
    # Back-to-front projection of the actual triangles, color = 3-vertex mean distal weight.
    weights=data['w_C3_DQ'][f].mean(1)
    colors=palette(weights)
    centers_v=v[f,2].mean(1)
    for idx in np.argsort(centers_v):
        pt=coord(v[f[idx]],0)
        board.poly(pt,rgb(colors[idx]),closed=True)
    # The actual four-corner design patch deformed by B2. Different from the high-res C3 surface.
    for idx in np.argsort(cage[q,2].mean(1)):
        pt=coord(cage[q[idx]],1)
        board.poly(pt,'#dcebe6',TEAL,.95,True)
    traces={}
    for mode,color in [('C2_DQ',ORANGE),('C3_DQ',TEAL)]:
        seg,ids=section(tolocal(d[mode][k]),f)
        traces[mode+'_segments']=seg
        traces[mode+'_triangles']=data['faces'][ids]
        for points in coord(seg,2):
            board.poly(points,stroke=color,width=3)
    np.savez_compressed(HERE/f'section_{part}.npz',**traces)
    for j in range(180):
        board.box(centers[0]-144+1.6*j,739,1.6,11,rgb(palette(j/179)))
    board.txt(centers[0]-161,755,'0',21,MUTED,False,True,'end')
    board.txt(centers[0]+163,755,'1',21,MUTED,False,True)
    board.txt(centers[1],756,f'{len(q):,} 个原始四边面  ·  Surface Deform',19,MUTED,False,False,'middle')
    for j,(title,color) in enumerate([('C2  单宽',ORANGE),('C3  双宽',TEAL)]):
        x=centers[2]+(j-.5)*189
        board.line(x-64,745,x-21,745,color,4)
        board.txt(x-8,752,title,20,color,True)
    board.txt(64,843,'C3  局部试件',23,TEAL,True)
    t=met['C3_DQ']['cases'][k]
    for j,(label,s) in enumerate([('自交面片对',str(t['self_intersections'])),('封口体积保留',f"{100+t['signed_volume_pct']:.2f}%"),('最短边长比',f"{t['edge_ratio']['min']:.3f}"),('最大相邻面夹角',f"{t['dihedral_deg']['max']:.2f}°")]):
        x=65+j*414
        board.txt(x,913,s,40,FG,True,True)
        board.txt(x,956,label,21,MUTED)
    board.line(64,988,1656,988,'#cbd3cc',2)
    board.txt(64,1037,f'网格每格 0.01 BU。取穿过旋心且垂直铰链轴的平面，与 {len(f):,} 个实际三角面求交。弯曲方向向右，远端指向上方。',22,MUTED)
    board.save('diagnostic_'+part)
if __name__=='__main__':
    for part in SAMPLES:make(part)
