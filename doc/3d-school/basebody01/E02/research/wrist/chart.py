"""Plot the original and joined longitudinal sections and merged wire topology.

All lines come from three-dimensional data. No rendered image is used as input.
"""
from pathlib import Path
import importlib.util
import json, sys
import numpy as np
from PIL import Image,ImageDraw
R=Path(__file__).resolve().parent
E=R.parents[1]
sys.path.insert(0,str(E/'src'))
sys.dont_write_bytecode=True
from wrist_join import E1,W,OUT,frame,local,edges
from validate import sections
spec=importlib.util.spec_from_file_location('e01_wrist_plot',E1/'research/wrist/chart.py')
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
SS=old.SS
PINE=old.PINE;PEACH=old.PEACH;WINE=old.WINE;MUTED=old.MUTED;LINE=old.LINE;INK=old.INK


class Figure(old.Paper):
    def __init__(self):
        self.im=Image.new('RGB',(2880*SS,1760*SS),'white')
        self.draw=ImageDraw.Draw(self.im)
        self.box((86,70,102,193),WINE)
        self.label((138,96),'双腕接续与表面连续性',57,INK,True)
        self.label((139,177),'E02　·　保留原前臂和 H02-S 的边界点，移除两个内部封口并连接新曲面',32,MUTED)
        self.label((2791,94),'E02  /  WRIST',35,WINE,True,True,'rm')
        self.label((2791,170),'世界单位 BU',31,MUTED,anchor='rm')
        self.line([(88,246),(2792,246)],LINE,2)
        self.line([(88,1490),(2792,1490)],LINE,2)
        self.line([(1440,288),(1440,1440)],LINE,2)

    def finish(self):
        self.im.resize((2880,1760),Image.Resampling.LANCZOS).save(OUT/'continuous.png',optimize=True)


def clipped(v,f,side):
    # Conservatively retain all vertices within the displayed longitudinal range.
    o,a=frame(side)
    t=v@a[:,2]-o@a[:,2]
    mask=(t>-.009)&(t<.060)&(np.linalg.norm(v-o,axis=1)<.075)
    sub=f[mask[f].any(1)]
    ids,rev=np.unique(sub,return_inverse=True)
    return local(v[ids],side),rev.reshape(-1,3)


def plot():
    s='L'
    obj=np.load(W/'master.npz')
    b=np.load(W/'cage.npz');h=np.load(W/'Hand.L.npz')
    raw=json.loads((E/'records/merge.json').read_text())
    section=json.loads((R/'validation.json').read_text())['hands']
    v,f=obj['V'],obj['F']
    fig=Figure()
    fig.marker(100,326,'A','左腕同尺度纵剖','图上方向肘部')
    fig.marker(1460,326,'B','左腕接带布线','手背侧局部正投影')
    original=[clipped(b['v'],b['f'],s),clipped(h['v'],h['f'],s)]
    blocks=[clipped(v,f[slice(*raw['spans'][name]['f'])],s) for name in ('body','handL','wristL')]
    y0=575
    scale=12.45
    for index,parts in enumerate([original,blocks]):
        xc=391+660*index
        fig.label((xc,428),'E01　闭合搭接' if not index else 'E02　共享顶点',34,INK,True,anchor='mm')
        fig.grid((115+660*index,477,665+660*index,1248),(xc,y0),scale*10)
        for n,((q,face),ink) in enumerate(zip(parts,[PINE,PEACH,WINE])):
            a,c=sections(q[:,[0,2,1]],face,-1.15)
            line=np.stack((a,c),axis=1)*scale+[xc,y0]
            old.segments(fig,line,ink,9 if n==2 else 5,ymin=477,ymax=1248)
        fig.scale(xc-85,1307,scale*10)
    for z,tag in [(0,'0'),(32,'0.032'),(37.86,'0.038'),(45,'0.045')]:
        y=y0+scale*z
        for i in [1,-1]:
            fig.line([(720+i*65,y),(720+i*117,y)],'#929aaa',2)
        fig.label((720,y),tag,26,MUTED,True,True,'mm')
    fig.label((720,500),'d',31,MUTED,True,True,'mm')
    fig.label((391,1410),'两段皮肤在腕内重叠',31,MUTED,True,anchor='mm')
    fig.label((1051,1410),'原有封口已移除',31,WINE,True,anchor='mm')
    # Rasterise only edges of front-facing triangles; the chart aperture limits
    # the view without modifying any point or omitting any in-frame rim edge.
    aw,ah=1240,842
    sheet=Image.new('RGB',(aw*SS,ah*SS),'#fbfcfe')
    grid=ImageDraw.Draw(sheet)
    sx=105
    top=30.88
    def proj(p):
        return np.column_stack((aw*.5+sx*(p[:,1]+1.15),sx*(p[:,2]-top)))
    for k,(q,face) in enumerate(blocks):
        tri=q[face]
        keep=(tri[:,:,0].min(1)>5)&(tri[:,:,1].min(1)<5.8)&(tri[:,:,1].max(1)>-8)&(
              tri[:,:,2].max(1)>=top)&(tri[:,:,2].min(1)<39.2)
        face=face[keep]
        edge=np.unique(np.sort(edges(face),axis=1),axis=0)
        xy=np.rint(proj(q)*SS).astype(int)
        stroke=[PINE,PEACH,WINE][k]
        width=[4,2,3][k]
        for i,j in edge:
            grid.line([tuple(xy[i]),tuple(xy[j])],fill=stroke,width=width)
    ids=obj['wristL_rings']
    o=np.load(R/'join_L.npz')['ring_offsets']
    for row in [ids[o[0]:o[1]],ids[o[-2]:]]:
        q=local(v[row],s)
        active=(q[:,0]>5)
        e=np.stack((np.arange(len(row)),np.roll(np.arange(len(row)),-1)),axis=1)
        xy=np.rint(proj(q)*SS).astype(int)
        for i,j in e[active[e].all(1)]:
            grid.line([tuple(xy[i]),tuple(xy[j])],fill=INK,width=7)
        for p in xy[active]:
            x,y=p;r=10 if len(row)<100 else 5
            grid.ellipse((x-r,y-r,x+r,y+r),INK)
    fig.im.paste(sheet,(1484*SS,409*SS))
    fig.label((1493,1331),'臂侧共边点',31,PINE,True)
    fig.label((1493,1406),'96',49,PINE,True,True)
    fig.label((1883,1331),'手侧共边点',31,PEACH,True)
    fig.label((1883,1406),'1,121',49,PEACH,True,True)
    fig.label((2280,1331),'每侧新增三角面',31,WINE,True)
    fig.label((2280,1406),'17,427',49,WINE,True,True)
    fig.legend(100,'原前臂',PINE)
    fig.legend(485,'H02-S',PEACH)
    fig.legend(837,'新接带',WINE)
    fig.legend(1190,'共享边',INK)
    fig.label((2780,1568),'d 从 H02-S 近肘端沿手指方向量取',32,MUTED,anchor='rm')
    mx=max(q['silhouette_delta']['worst_projected_px_at_A03'] for q in section.values())
    fig.label((100,1667),f'左右各取 97 层，每层测 1,440 个方向。接续前后最大半径差约 0.0000445 BU，折合 A03 全身正面像素尺度约 {mx:.3f} px。',32,INK)
    fig.finish()


if __name__=='__main__':plot()
