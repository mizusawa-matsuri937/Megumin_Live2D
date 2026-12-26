"""Draw only the actual orthographic marker projections and measured sectional spans."""
from pathlib import Path
import json
from functools import lru_cache
from html import escape
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).resolve().parent
b=json.loads((HERE/'baseline.json').read_text())
q=b['markers']['xyz']
H=b['stature']['head_height_Z_BU']
segs=b['segments_BU'];sections=b['sections_BU']
W,T=2120,1490
bg='#f4f2ee';paper='#fffefa';ink='#2e2b3a';soft='#686571';faint='#e8e5e3'
red='#b53755';teal='#127676';ochre='#a45e18';muted='#a5a8b4';bar='#d8c698'
svg=[]
def start(title,desc):
    global d,im
    im=Image.new('RGB',(W*2,T*2),bg)
    d=ImageDraw.Draw(im)
    svg.clear()
    svg.extend([f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{T}" viewBox="0 0 {W} {T}">',
                f'<title>{escape(title)}</title>', f'<desc>{escape(desc)}</desc>'])
def save(name,vector=True):
    if vector:
        svg.append('</svg>')
        (HERE/(name+'.svg')).write_text(chr(10).join(svg)+chr(10))
    im.resize((W,T),Image.Resampling.LANCZOS).save(HERE/(name+'.png'))
def header(title,n,tag,sub):
    start('惠惠 / '+title,sub)
    rect(0,0,W,T,bg)
    rect(48,43,9,68,red,4)
    label(79,74,'惠惠   /   '+title,45,ink,True)
    label(2070,64,'E03     •     %02d    /    '%n+tag,26,red,True,'r',True)
    label(2070,104,sub,21,soft,False,'r')
def poly(pts,c):
    d.polygon([(x*2,y*2) for x,y in pts],c)
    coords=' '.join('%.3f,%.3f'%(x,y) for x,y in pts)
    svg.append(f'<polygon points="{coords}" fill="{c}"/>')
def rect(x,y,w,h,c,r=0):
    d.rounded_rectangle((x*2,y*2,(x+w)*2,(y+h)*2),r*2,fill=c)
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>')
def line(x0,y0,x1,y1,c,w=2):
    d.line((2*x0,2*y0,2*x1,2*y1),c,width=int(w*2))
    svg.append(f'<line x1="{x0:.3f}" y1="{y0:.3f}" x2="{x1:.3f}" y2="{y1:.3f}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')
def dot(x,y,r,c):
    d.ellipse(((x-r)*2,(y-r)*2,(x+r)*2,(y+r)*2),c)
    svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{c}"/>')
@lru_cache(None)
def font(sz,weight,numeric):
    name='HelveticaNeue.ttc' if numeric else 'Hiragino Sans GB.ttc'
    return ImageFont.truetype('/System/Library/Fonts/'+name,sz*2,index=(1 if numeric else 2) if weight else 0)
def label(x,y,s,sz=22,c=ink,bold=False,anchor='l',num=False):
    ff=font(sz,bold,num)
    d.text((x*2,y*2),s,font=ff,fill=c,anchor=anchor+'m')
    align={'l':'start','r':'end','m':'middle'}[anchor]
    family='Helvetica Neue, Arial, sans-serif' if num else 'Hiragino Sans GB, PingFang SC, sans-serif'
    svg.append(f'<text x="{x}" y="{y}" font-size="{sz}" font-weight="{600 if bold else 400}" text-anchor="{align}" dominant-baseline="central" font-family="{family}" fill="{c}">{escape(s)}</text>')
