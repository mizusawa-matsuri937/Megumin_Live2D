"""Orthographic direction check. Keep the hat and the hair on the final mesh."""
from PIL import Image,ImageDraw
from studio import D,draw,select,read
import numpy as np
from plates import font,header_mark,PAPER,FIELD,RED,MUTED,INK,LINE,GOLD
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from hashlib import sha256

def main():
    rec=json.loads((D/'review/integrity.json').read_text())['1F']
    assert sha256((D/'work/root/final.tri').read_bytes()).hexdigest()==rec['tri_sha256']
    hat=rec['geometry']['hat']
    tip=hat['tip_xyz_mm']
    assert tip[0]<0<tip[1]
    n=820
    canvas=Image.new('RGB',(n*3+126,n+326),PAPER)
    pen=ImageDraw.Draw(canvas)
    logo=header_mark(37)
    canvas.paste(logo,(44,24),logo)
    def label(x,y,text,pt=25,c=INK,align='ms',family='cn'):
        pen.text((x,y),text,font=font(family,pt),fill=c,anchor=align)
    label(86,52,'惠惠   /   红魔校服',23,RED,'ls','cnm')
    label(325,52,'HAT STUDY',21,MUTED,'ls','latin')
    label(46,122,'帽尖方向与帽背',46,INK,'ls','cnm')
    label(canvas.width-46,115,'1F   /   正交网格预览      ·      顶视仅显示帽体。左侧为角色右方，画面上方为角色后方。',25,MUTED,'rs')
    pen.line((46,146,canvas.width-46,146),fill=LINE,width=2)
    with TemporaryDirectory() as td:
        f=Path(td)/'model.tri'
        select('final','all').tofile(f)
        for i,(a,p,text) in enumerate([(-135,0,'-135°    后右侧'),(180,0,'180°    正背面'),(0,90,'+90°    顶视')]):
            x=45+i*(n+18)
            y=230
            label(x+n/2,y-29,text,28,family='cnm')
            pen.rectangle((x,y,x+n-1,y+n-1),fill=FIELD)
            if p:
                np.vstack([v for name,(group,v) in read('final').items() if group=='hat']).tofile(f)
            part=Image.fromarray(draw(f,n,a,p,1326,735,0,3,Path(td)/'out.rgba'))
            canvas.paste(part,(x,y),part)
            if p:
                label(x+n/2,y+44,'+Y   后',23,MUTED)
                label(x+n/2,y+n-29,'-Y   前',23,MUTED)
                label(x+13,y+n/2,'-X',23,MUTED,'ls','mono')
                label(x+n-13,y+n/2,'+X',23,MUTED,'rs','mono')
                a1,b1=x+n/2+tip[0]*(n/735),y+n/2-tip[1]*(n/735)
                pen.ellipse((a1-10,b1-10,a1+10,b1+10),outline='#fff5de',width=3)
                pen.line((a1-8,b1-8,x+137,y+105,x+54,y+105),fill=GOLD,width=3)
                label(x+60,y+89,'帽尖',23,RED,'ls','cnm')
    label(46,canvas.height-39,'两组交叉饰件均位于前侧。黄色穗饰连接帽尖，正背面只见折锥、穗饰和锯齿帽带。',24,MUTED,'ls')
    label(canvas.width-45,canvas.height-39,'帽尖中心  (X, Y, Z) = (%+.1f, %+.1f, %.1f) mm'%tuple(tip),25,RED,'rs','cnm')
    canvas.save(D/'review/hat_axis.png')
if __name__=='__main__':main()
