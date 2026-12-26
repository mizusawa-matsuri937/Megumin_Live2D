"""Technical diagram only. Straight segments come from triangle-plane intersections."""
from hands import *
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
S=2
@lru_cache(None)
def font(size,bold):
    path='/System/Library/Fonts/STHeiti '+('Medium' if bold else 'Light')+'.ttc'
    return ImageFont.truetype(path,size*S)
W,H=1920,1260
bg='#f4f2ed'; ink='#282730'; pale='#757279'; white='#fffdf9'; green='#17635c'; gray='#dedbd4'
coral='#d76845'; teal='#277c91'
im=Image.new('RGB',(W*S,H*S),bg)
d=ImageDraw.Draw(im)
def point(x,y):return (round(x*S),round(y*S))
def label(x,y,s,sz=30,color=ink,b=False):
    d.text(point(x,y),s,font=font(sz,b),fill=color,anchor='lt')
def line(x,y,a,b,color,width):
    d.line((*point(x,y),*point(a,b)),fill=color,width=round(width*S))
def text_at(x,y,s,sz=30,color=ink,b=False):label(x,y,s,sz,color,b)
def box(x0,y0,x1,y1,color,r=16):
    d.rounded_rectangle((*point(x0,y0),*point(x1,y1)),radius=r*S,fill=color)
