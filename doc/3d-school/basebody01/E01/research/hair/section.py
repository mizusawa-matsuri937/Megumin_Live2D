"""Offline geometric cut through each candidate's left closest shoulder witness."""
from fit import hc, Lock, read_surfaces
import json
import numpy as np
from html import escape

INK = '#273241'
MUTED = '#5c6879'
BG = '#f5f3ef'
BODY = '#84909f'
BASE = '#bc5462'
HAIR = '#1d424b'
CLOTH = '#168475'
SPOT = '#b06e20'
STUDY=hc.STUDY


def section(x,f,y):
    outer = x[:,1]>y
    t = x[f[outer[f].any(1)&~outer[f].all(1)]]
    side = t[:,:,1]>y
    i,j = np.nonzero(side!=side[:,[1,2,0]])
    p,q = t[i,j],t[i,(j+1)%3]
    cut = p+(q-p)*((y-p[:,1])/(q[:,1]-p[:,1]))[:,None]
    return cut[:,[0,2]].reshape(-1,2,2)


def plot():
    cmds = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1664 1148" width="1664" height="1148" role="img" aria-labelledby="t d">
<title id="t">惠惠 E01 两种运动服的肩前支撑剖面</title>
<desc id="d">两幅图分别经过 K、S 方案左鬓最近支撑点。原校服发型会穿进短袖，重新静力求解后留有三维间隙。</desc>
<style>text{font-family:"PingFang SC","Source Han Sans SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}</style>''']
    add=cmds.append
    def rect(x,y,w,h,color,r=0):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')
    def text(x,y,label,size=21,color=INK,wt=400,align='start'):
        add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" font-weight="{wt}" text-anchor="{align}">{escape(str(label))}</text>')
    def line(x,y,x1,y1,color,w=1):
        add(f'<path d="M{x:.2f} {y:.2f}L{x1:.2f} {y1:.2f}" stroke="{color}" stroke-width="{w}" fill="none" stroke-linecap="round"/>')
    rect(0,0,1664,1148,BG)
    text(52,53,'E01   /   双鬓静力复验',23,CLOTH,600)
    text(52,112,'左肩接触截面',45,INK,650)
    text(430,108,'同尺度  ·  角色左侧观察  ·  正前方朝左  ·  单位 BU',23,MUTED)
    for i,(color,name) in enumerate([(BASE,'A03 校服发型'),(HAIR,'E01 再平衡发束'),(CLOTH,'运动上衣内外层'),(BODY,'肩部表面')]):
        col = 54+379*i
        line(col,166,col+52,166,color,5)
        text(col+68,174,name,23,INK,500)
    lock = Lock('L')
    for i,key in enumerate(('K','S')):
        path = STUDY/f'sports_{key}.json'
        chosen = json.loads(path.read_text())
        audit = json.loads((STUDY/f'verification_{key}.json').read_text())
        support = hc.ROOT/f'work/support_{key}.npz'
        assert chosen['source_support_sha256']==hc._digest(support)
        assert audit['solution_sha256']==hc._digest(path)
        surfaces = read_surfaces(support)
        X = lock.surface(np.array(chosen['L']['q_rad']).ravel(),cast=True)
        near = audit['L']['balanced_80']['shirt']
        cx,cy,cz = near['point_a']
        base = 45+800*i
        rect(base,210,774,817,'#ffffff',26)
        text(base+36,265,key+'   /   角色左侧',28,INK,650)
        text(base+738,264,f'Y = +{cy:.6f}',22,MUTED,400,'end')
        left,top = base+98,299
        zoom = 9230
        right,bottom = left+.070*zoom,top+.060*zoom
        xp = lambda x: left+(.088-x)*zoom
        zp = lambda z: top+(.942-z)*zoom
        rect(left,top,right-left,bottom-top,'#f9fafb')
        for x in np.arange(.020,.09,.010):
            line(xp(x),top,xp(x),bottom,'#dfe4e9')
            text(xp(x),bottom+32,f'{x:.3f}',17,MUTED,400,'middle')
        for z in np.arange(.89,.95,.01):
            line(left,zp(z),right,zp(z),'#dfe4e9')
            text(left-14,zp(z)+6,f'{z:.3f}',17,MUTED,400,'end')
        text(left-79,top+25,'Z',18,MUTED,600)
        text(left-39,bottom+32,'X',18,MUTED,600)
        add(f'<clipPath id="view{key}"><rect x="{left}" y="{top}" width="{right-left}" height="{bottom-top}"/></clipPath>')
        add(f'<g clip-path="url(#view{key})">')
        for v,f,c,w in [(*surfaces['body'],BODY,2.4),(*surfaces['shirt'],CLOTH,2.15),
                        (lock.fixed,lock.F,BASE,2.8),(X,lock.F,HAIR,2.4)]:
            rows = section(v,f,cy)
            inside = ((rows[:,:,0].min(1)<.088)&(rows[:,:,0].max(1)>.018)&
                      (rows[:,:,1].min(1)<.942)&(rows[:,:,1].max(1)>.882))
            d = ''.join(f'M{xp(x):.2f} {zp(z):.2f}L{xp(xx):.2f} {zp(zz):.2f}' for (x,z),(xx,zz) in rows[inside])
            add(f'<path d="{d}" stroke="{c}" fill="none" stroke-linecap="round" stroke-width="{w}"/>')
        add('</g>')
        x,z = xp(cx),zp(cz)
        add(f'<circle cx="{x}" cy="{z}" r="17" fill="none" stroke="{SPOT}" stroke-width="2.6"/>')
        line(x+12,z-12,x+150,z-112,SPOT,2)
        line(x+150,z-112,x+287,z-112,SPOT,2)
        text(x+154,z-127,'最近支撑点',20,SPOT,550)
        text(base+38,945,'左鬓与上衣相交面对数',19,MUTED)
        text(base+38,989,str(audit['L']['A03_shape']['shirt']['contacts'])+'   →   '+str(near['contacts']),31,INK,600)
        text(base+425,945,'重新求解后的三维间距',19,MUTED)
        text(base+425,989,f"{near['distance_BU']:.8f}",31,CLOTH,600)
    text(52,1079,'两张截面各经过对应左鬓最近点，线条来自三角面与等 Y 平面的交线。相交数量和间距按完整三维表面计算。',21,MUTED)
    text(52,1118,'固定发根，发尾自由。每侧沿用 81 个导向点和 80 个定长段。图示为静态平衡，尚未验证运动中的滑动与阻尼。',21,MUTED)
    add('</svg>')
    (STUDY/'support.svg').write_text('\n'.join(cmds)+'\n')


if __name__=='__main__':
    plot()
