"""Draw the same technical plate as a local PNG for review tools lacking SVG.
Only uses paths and text from diagram.py. No render or user image is loaded."""
from functools import lru_cache
import re
from xml.etree import ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fit import BASE

SS=2
root=ET.parse(BASE/'sections.svg').getroot()
W,H=(int(root.attrib[x]) for x in ('width','height'))
canvas=Image.new('RGB',(SS*W,SS*H),'white')
clip={}
for node in root.findall('.//{*}clipPath'):
    rect=node[0]
    clip[node.attrib['id']]=tuple(int(rect.attrib[k]) for k in ('x','y','width','height'))

@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if bold else 'Light')+'.ttc',size*SS)

def draw(parent,frame,x=0,y=0):
    pen=ImageDraw.Draw(frame)
    for node in parent:
        kind=node.tag.split('}')[-1]
        attrib=node.attrib
        get=lambda k:float(attrib[k])
        if kind=='rect':
            a,b=get('x'),get('y')
            pen.rounded_rectangle((a*SS,b*SS,(a+get('width'))*SS,(b+get('height'))*SS),
                                  get('rx')*SS,fill=attrib['fill'])
        elif kind=='circle':
            a,b=get('cx')-x,get('cy')-y
            r=get('r')
            pen.ellipse(((a-r)*SS,(b-r)*SS,(a+r)*SS,(b+r)*SS),fill=attrib['fill'],outline='white',width=2*SS)
        elif kind=='g':
            a,b,w,h=clip[attrib['clip-path'][5:-1]]
            layer=Image.new('RGB',(w*SS,h*SS),'#F9FBFD')
            draw(node,layer,a,b)
            frame.paste(layer,(a*SS,b*SS))
        elif kind=='path':
            width=round(get('stroke-width')*SS)
            color=attrib['stroke']
            for curve in attrib['d'].split('M')[1:]:
                coords=np.array([float(k) for k in re.split('[L,]',curve)]).reshape(-1,2)
                xy=(coords-[x,y])*SS
                if 'stroke-dasharray' not in attrib:
                    pen.line(list(map(tuple,xy)),fill=color,width=width,joint='curve')
                    continue
                start=0
                for a,b in zip(xy[:-1],xy[1:]):
                    dist=np.linalg.norm(b-a)
                    if dist<1e-12:continue
                    end=start+dist
                    while start<end-1e-10:
                        phase=start%(17*SS)
                        if phase<10*SS:
                            z=min(end,start+10*SS-phase)
                            pen.line((tuple(b-(end-start)/dist*(b-a)),tuple(b-(end-z)/dist*(b-a))),fill=color,width=width)
                        else:z=min(end,start+17*SS-phase)
                        if z<=start:break
                        start=z
                    start=end
        elif kind=='text':
            anchor=dict(start='ls',middle='ms',end='rs')[attrib['text-anchor']]
            pen.text((get('x')*SS,get('y')*SS),node.text,font=font(int(get('font-size')),get('font-weight')>=500),anchor=anchor,fill=attrib['fill'])

draw(root,canvas)
canvas.resize((W,H),Image.Resampling.LANCZOS).save(BASE/'sections.png')
