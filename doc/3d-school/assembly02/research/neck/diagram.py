"""Draw measured A02 cuts in SVG. No Blender image is composited or modified."""
from collections import defaultdict
from pathlib import Path
import json
import numpy as np
from fit import BASE, WORK, M, part
from sections import cut
from verify import read_patch,jaw_ring

FG='#243143'
BG='#F0F4F8'
TEXT='#50637A'
ACCENT='#007475'
GUIDE='#DDE6EE'
PALETTE={'hair':'#4A3443','collar':'#AC6D96','jaw':'#D4704C','old':'#8493A8','new':ACCENT,'joint':'#09464E'}
W,H=2400,1600
svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
     '<title>惠惠 A02 · 颈部与下颌的实际剖面</title>',
     '<desc>三组纵切和三组横切。颈线自衣领向上伸入下颌与后发间的凹槽。</desc>']
add=svg.append

def text(x,y,s,sz=28,color=FG,anchor='start',weight=400):
    add(f'<text x="{x}" y="{y}" fill="{color}" font-size="{sz}" font-family="PingFang SC, Hiragino Sans GB, Heiti SC, sans-serif" font-weight="{weight}" text-anchor="{anchor}">{s}</text>')

def rect(x,y,w,h,color='white',r=24):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

def line(x,y,a,b,c,w=2,dash=False):
    opt=' stroke-dasharray="10 7"' if dash else ''
    add(f'<path d="M{x:.2f},{y:.2f}L{a:.2f},{b:.2f}" fill="none" stroke="{c}" stroke-width="{w}"{opt}/>')

def disk(x,y,r=7):
    add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{PALETTE["joint"]}" stroke="white" stroke-width="2"/>')

def chain(segments):
    # Deduplicate identical shared-edge hits. Joins permit continuous dashes.
    graph=defaultdict(set)
    for p,q in np.round(segments,3):
        a,b=tuple(p),tuple(q)
        if a==b: continue
        graph[a].add(b)
        graph[b].add(a)
    for origin in sorted(graph,key=lambda x:(len(graph[x])!=1,x)):
        while graph[origin]:
            path=[origin]
            x=origin
            while graph[x]:
                y=min(graph[x])
                graph[x].remove(y)
                graph[y].remove(x)
                path.append(y)
                x=y
            yield path

def path(segments,key):
    d=''.join('M'+'L'.join(f'{x:.2f},{y:.2f}' for x,y in curve) for curve in chain(segments))
    if not d:return
    dash=' stroke-dasharray="10 7"' if key=='old' else ''
    width={'hair':3.8,'jaw':4.1,'collar':3,'new':5,'old':3.2}[key]
    add(f'<path fill="none" d="{d}" stroke="{PALETTE[key]}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"{dash}/>')

def section(index,x,y,w,h,axis,at,title):
    longitudinal=axis==1
    a=x+24; b=y+80; width=w-48; height=h-156
    origin=np.array([.044,0.,.967]) if longitudinal else np.array([.042,0.,0.])
    orientation=np.array([[1,0,0],[0,0,-1]]) if longitudinal else np.array([[0,1,0],[1,0,0]])
    scale=width/.117 if longitudinal else width/.079
    def project(data):
        return (data-origin) @ orientation.T * scale + [a+width/2,b+height/2]
    rect(x,y,w,h)
    text(a,y+52,title,32,FG,'start',600)
    num=('Y = ' if longitudinal else 'Z = ')+f'{at:.4f} BU'.replace('-','−')
    text(x+w-24,y+51,num,25,TEXT,'end')
    rect(a,b,width,height,'#F9FBFD',6)
    add(f'<defs><clipPath id="c{index}"><rect x="{a}" y="{b}" width="{width}" height="{height}"/></clipPath></defs>')
    add(f'<g clip-path="url(#c{index})">')
    for step in np.arange(-.12,1.1,.01):
        ab=project(np.full(3,step))
        if a<ab[0]<a+width:line(ab[0],b,ab[0],b+height,GUIDE,1.4)
        if b<ab[1]<b+height:line(a,ab[1],a+width,ab[1],GUIDE,1.4)
    S,idx=cut(u,g,axis,at)
    hair_here=hair[idx]
    path(project(cut(pilot,f,axis,at)[0]),'old')
    path(project(cut(c,hc,axis,at)[0]),'collar')
    path(project(S[hair_here]),'hair')
    path(project(S[~hair_here]),'jaw')
    path(project(cut(neck,f,axis,at)[0]),'new')
    sides=ring[:,:,axis]>at
    edges=ring[sides[:,0]!=sides[:,1]]
    for e0,e1 in edges:
        t=(at-e0[axis])/(e1[axis]-e0[axis])
        disk(*project(e0+(e1-e0)*t),8)
    add('</g>')
    if longitudinal:
        text(a,y+h-30,'后方',24,TEXT)
        text(x+w/2,y+h-30,'上方为发顶方向',24,TEXT,'middle')
        text(x+w-24,y+h-30,'前方  +X',24,TEXT,'end')
    else:
        text(a,y+h-30,'角色右侧',23,TEXT)
        text(x+w/2,y+h-30,'下方为前方',23,TEXT,'middle')
        text(x+w-24,y+h-30,'角色左侧',23,TEXT,'end')

lo=[-.006,-.04,.913]
hi=[.134,.04,1.002]
v,f,vid,_,mat=part('body01',lo,hi)
pilot=read_patch(v,vid,BASE/'patch1.npz')
neck=read_patch(v,vid)
u,g,_,fi,_=part('head',lo,hi)
hair=np.load(WORK/'head_hair.npy')[fi]>.5
c,hc,*_=part('body07',lo,hi)
info,ring=jaw_ring(neck,f,u,g[~hair])
report=json.loads((BASE/'check.json').read_text())
qa=None
for candidate in ('final.json','stage3.json'):
    report_path=BASE.parent/'collision'/candidate
    if report_path.exists():
        qa=json.loads(report_path.read_text())
        if report['patch_sha256']==qa['sha256_patch']:break
assert qa is not None
gap=json.loads((BASE/'gap3.json').read_text())
assert gap['patch_sha256']==report['patch_sha256'] and gap['gap_count']==0
assert np.allclose(qa['matrix'],M)
assert report['patch_sha256']==qa['sha256_patch']

rect(0,0,W,H,BG,0)
text(64,84,'耳下颈线与下颌内接',52,FG,'start',600)
text(2336,78,'A02     /     三角网格截面        ·        静态正姿',30,TEXT,'end')
for x,key,label in [(70,'hair','D02 后发'),(404,'jaw','D02 下颌'),(746,'collar','C26B 翻领'),
                    (1118,'old','A02 首次试装'),(1534,'new','A02 修订后'),(1905,'joint','皮肤相接位置')]:
    if key=='joint':disk(x+23,151,10)
    else:line(x,151,x+46,151,PALETTE[key],7,key=='old')
    text(x+62,161,label,30,TEXT)
for i,(at,title) in enumerate([(-.010,'角色右侧纵切'),(0.,'颈部中线纵切'),(.010,'角色左侧纵切')]):
    section(i,52+774*i,206,748,562,1,at,title)
for i,(at,title) in enumerate([(.9440,'翻领横切'),(.9720,'耳下横切'),(.9860,'下颌横切')]):
    section(i+3,52+571*i,794,545,656,2,at,title)

x,y=1765,794
rect(x,y,583,656)
text(x+30,y+57,'三维测量',34,FG,'start',600)
text(x+553,y+56,'单位  BU',26,TEXT,'end')
line(x+30,y+90,x+553,y+90,GUIDE,2)
items=[('头发分区至颈部',f"{qa['static']['hair']['neck']['distance_BU']:.7f}"),
       ('翻领至颈部间距',f"{qa['neck']['after']['collar']['distance_BU']:.7f}"),
       ('颈深  ·  Z = 0.950',f"{report['transverse_sections'][3]['depth_midline_X_BU']:.6f}"),
       ('皮肤交线长度',f"{info['length_BU']:.6f}"),
       ('皮肤交线闭环',f"{info['connected_components']} 个"),
       ('封顶顶点在下颌内',f"{report['upper_cap']['behind_skin_surface']:,} / {report['upper_cap']['vertices']:,}")]
for i,(label,value) in enumerate(items):
    text(x+30,y+147+68*i,label,27,TEXT)
    text(x+553,y+147+68*i,value,28,ACCENT if i<2 else FG,'end',500)
rect(x+25,y+548,533,77,'#E6F5F2',14)
text(x+291,y+597,'耳下横切未见透底    2,500 / 2,500',27,ACCENT,'middle',500)
text(62,1513,'每格 0.010 BU。虚线是 A02 首次试装的颈部。后颈沿后发向上伸展后进入下颌，交线闭合，原封顶藏于内部。',28,TEXT)
text(62,1561,'正侧投影复核区域为 X = 0.024–0.037、Z = 0.966–0.991 BU，逐层横切。间距为三维最近值，可能落在剖面之外。',28,TEXT)
add('</svg>')
(BASE/'sections.svg').write_text('\n'.join(svg)+'\n')
