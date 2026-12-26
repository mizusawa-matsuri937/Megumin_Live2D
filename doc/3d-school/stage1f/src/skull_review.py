"""Compare raw orthographic mesh silhouettes to the four cells of sheet 02.
Single mm/px for all cells. Use one translation per head, no shape warp.
"""
from studio import R,D,read
from pathlib import Path
import sys,hashlib,subprocess,tempfile,json
from PIL import Image, ImageDraw
from plates import header_mark, font, PAPER, CLAY, INK, MUTED, LINE, PREV, RED
import numpy as np
angles=(0,45,90,135)
S=.89
SIZE=590
scale=SIZE/305
z0=1343
frames=[(167.5,462),(510,461),(856,460),(1181,456)]
def contour(lum,i):
    # Trace outer ink crossings, avoiding panel rules and text.
    a=i*336+21
    ends=[]
    for j in range(182,frames[i][1]+1):
        r=lum[j,a:a+294]
        dark=np.flatnonzero(r<min(198,int(np.median(r[:15]))-18))
        if len(dark)<4:continue
        xx=(dark[[0,-1]]+a-frames[i][0])*S
        z=(frames[i][1]-j)*S+1237
        # Ignore the neckline where it is inseparable from the hidden jaw.
        ends.append((z,xx[0],xx[1]))
    return ends
def build(out):
    path=D/'../head-reference-pack/02_bare_skull_clay_orthographic.jpg'
    lum=np.array(Image.open(path).convert('L'))
    pad=32
    canvas=Image.new('RGB',(SIZE*4+2*pad,2*SIZE+279),PAPER)
    draw=ImageDraw.Draw(canvas)
    logo=header_mark(36)
    canvas.paste(logo,(pad,22),logo)
    draw.text((pad+43,52),'惠惠   /   红魔校服',anchor='ls',font=font('cnm',23),fill=RED)
    draw.text((pad+271,52),'SKULL STUDY',anchor='ls',font=font('latin',22),fill=MUTED)
    draw.text((pad,118),'裸头与参照轮廓',anchor='ls',font=font('cnm',44),fill=INK)
    draw.text((canvas.width-pad,111),'绿线为参照 02 的可见外缘。四个方向共用一个比例，保留空眼眶和原颈部。',anchor='rs',font=font('cn',25),fill='#007C6B')
    draw.line((pad,142,canvas.width-pad,142),fill=LINE,width=2)
    report={'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'mm_per_px':S,'frames':frames,
            'method':'Horizontal silhouette error in mm at visible reference contours. Single scale, fixed per-cell origins, no per-model fit. Stops above shared neck. No 3D ground truth.', 'views':{}}
    for row,src in enumerate(['base',out]):
        objects=read(src)
        mesh=np.vstack([q for k,(p,q) in objects.items() if k.startswith(('Face.Head','Face.Ear','Face.Antihelix'))])
        assert not row or len(objects)==sum(k.startswith(('Face.Head','Face.Ear','Face.Antihelix')) for k in objects)
        neck=read('base')['01_Neck'][1]
        results={}
        with tempfile.TemporaryDirectory() as t:
            srcfile=Path(t)/'head.tri'
            np.vstack([mesh,neck]).tofile(srcfile)
            for i,yaw in enumerate(angles):
                file=Path(t)/'image.rgba'
                subprocess.run(list(map(str,[D/'work/preview',srcfile,file,SIZE,SIZE,2,0,z0,305,yaw,0,1])),check=True)
                pic=Image.frombytes('RGBA',(SIZE,SIZE),file.read_bytes())
                ox=pad+SIZE*i
                oy=165+row*(SIZE+14)
                draw.rectangle((ox,oy,ox+SIZE-9,oy+SIZE-1),fill=CLAY)
                canvas.paste(pic,(ox,oy),pic)
                alpha=np.asarray(pic)[:,:,3]
                draw.text((ox+8,oy+7),('1E' if not row else '1F')+'     '+str(yaw)+'°',font=font('bold',26),fill=RED if row else PREV)
                cur=contour(lum,i)
                delta=[]
                for k in (1,2):
                    pts=[]
                    for z,x1,x2 in cur:
                        if z>1485.55:continue
                        if z<[(1252,1252),(1243,1291),(1237,1275),(1248,1287)][i][k-1]:continue
                        x=x1 if k==1 else x2
                        u=SIZE*.5+x*scale
                        v=SIZE*.5+(z0-z)*scale
                        pts.append((ox+u,oy+v))
                        ii=np.flatnonzero(alpha[int(v)]>127)
                        if len(ii) and z<1480:
                            dx=(ii[0 if k==1 else -1]+.5-u)/scale
                            delta.append(abs(dx))
                    draw.line(pts,fill='#008977',width=3)
                results[yaw]=dict(samples=len(delta),mae_mm=round(float(np.mean(delta)),3),p95_mm=round(float(np.percentile(delta,95)),3))
                if row:
                    a=report['views']['1E'][yaw]['mae_mm']
                    draw.text((ox+SIZE/2,oy+SIZE+51),'平均横向差   %.2f  →  %.2f mm'%(a,np.mean(delta)),anchor='ms',font=font('cnm',24),fill=INK)
        report['views']['1F' if row else '1E']=results
    report['mesh_sha256']=hashlib.sha256(mesh.tobytes()).hexdigest()
    report['selection']='Samples below Z=1480 on the visible sides. For each yaw stop at Z [left,right] = [1252,1252], [1243,1291], [1237,1275], [1248,1287]. Crown contour remains visible in the image.'
    print(report['views'])
    canvas.save(D/'review/00_skull.png')
    (D/'review/skull.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':build(sys.argv[1])
