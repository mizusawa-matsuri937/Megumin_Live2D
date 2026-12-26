"""A diagnostic strip from the exact reopened triangles. Not a Cycles plate."""
import json
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw
from studio import D, draw, select
from plates import header_mark,font,PAPER,FIELD,INK,MUTED,PREV,RED,LINE,GOLD

def main():
    vis=json.loads((D/'review/visibility.json').read_text())
    angles=[45,50,55,58,60,65,70,90]
    size=336
    start=158
    step=size+12
    width=step*len(angles)+start+26
    sheet=Image.new('RGB',(width,1670),PAPER)
    g=ImageDraw.Draw(sheet)
    def txt(x,y,t,n=26,color=INK,alignment='ls',face='cn'):
        g.text((x,y),t,anchor=alignment,font=font(face,n),fill=color)
    logo=header_mark(36)
    sheet.paste(logo,(41,26),logo)
    txt(83,54,'惠惠   /   红魔校服',23,RED,face='cnm')
    txt(314,53,'ORBITAL STUDY',22,MUTED,face='latin')
    txt(40,125,'从斜侧到正侧，远眼如何被遮住',48,face='cnm')
    txt(width-45,116,'脱帽平视   /   同尺度正交网格预览   /   图下百分比为远侧虹膜相对本版正面的可见投影面积',25,MUTED,'rs')
    g.line((40,149,width-40,149),fill=LINE,width=2)
    for i,yaw in enumerate(angles):
        txt(start+i*step+size/2,206,f'{yaw}°',32,alignment='ms',face='bold')
    chart=(200,1190,width-112,1570)
    l,t,r,b=chart
    txt(40,1130,'远侧虹膜可见比例',34,face='cnm')
    txt(width-810,1125,'每 1° 采样，正交视图 6 px/mm',25,MUTED)
    for y in (0,20,40,60,80):
        yy=b-(b-t)*y/80
        g.line((l,yy,r,yy),fill=LINE,width=2)
        txt(l-29,yy+8,f'{y}%',24,MUTED,'rs','mono')
    for yaw in range(30,81,5):
        x=l+(yaw-30)*(r-l)/50
        txt(x,b+48,f'{yaw}°',25,MUTED,'ms','mono')
    for row,(label,model,col) in enumerate((('1E','base',PREV),('1F','final',RED))):
        x=width-295+row*129
        g.line((x-10,1117,x+33,1117),fill=col,width=7)
        txt(x+48,1127,label,29,col,face='bold')
        values={v[1]:v[vis['columns'].index('head_iris_R_area_px')] for v in vis['samples'][label] if v[0]==0}
        perc={a:100.*n/values[0] for a,n in values.items()}
        pts=[(l+(a-30)*(r-l)/50,b-(b-t)*perc[a]/80) for a in range(30,81)]
        g.line(pts,fill=col,width=6,joint='curve')
        for a,(xx,yy) in enumerate(pts,30):
            if a%5==0 and perc[a]>0:g.ellipse((xx-6,yy-6,xx+6,yy+6),col)
        first=next(a for a in range(30,91) if not values[a])
        xx=l+(first-30)*(r-l)/50
        g.line((xx,b-40,xx,b),fill=col,width=3)
        txt(xx+10,b-48,f'{first}° 起为 0',25,col,face='cnm')
        yy=233+row*419
        txt(41,yy+size/2,label,48,col,face='bold')
        with tempfile.TemporaryDirectory() as tmp:
            tri=Path(tmp)/'turn.tri'
            select(model,'hair').tofile(tri)
            for i,yaw in enumerate(angles):
                x=start+i*step
                v=draw(tri,size,yaw,0,1327,142,0,3,Path(tmp)/'frame.rgba',-70)
                img=Image.fromarray(v)
                g.rectangle((x,yy,x+size,yy+size),fill=FIELD)
                sheet.paste(img,(x,yy),img)
                txt(x+size/2,yy+size+47,f'{perc[yaw]:.1f}%',28,col,'ms','mono')
    sheet.save(D/'review/orbit.png')
if __name__=='__main__':main()
