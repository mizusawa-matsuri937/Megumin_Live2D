"""Read-only sampling of A02 and C26B. Coordinates are actual render pixels."""
import json
from pathlib import Path
from statistics import mean
from hashlib import sha256
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
A = ROOT / 'assembly02' / 'review'
C = ROOT / 'body01' / 'stageC2-6b' / 'review'
ZONES = [
 # id, frame, x, y, axis, radius, sample halfwidth, halfheight, crop width
 ('01','belt',976,349,'x',42,3,3,218),
 ('02','belt',775,358,'x',42,3,3,218),
 ('03','waist',563,683,'x',16,2,12,118),
 ('04','hem',718,517,'x',12,1,10,118),
 ('05','waist',668,606,'x',12,1,10,118),
 ('06','belt',922,448,'y',24,3,3,180),
 ('07','coat',927,858,'x',16,2,12,136),
 ('08','cuffR',558,689,'x',8,1,1,140),
 ('09','handL',666,621,'x',17,2,5,150),
 ('10','palmL',845,288,'y',15,2,3,162),
]
SAME_SHOT_OTHER_VIEWS = [
 ('01b','waist',803,298,'x',18,1,2,120),
 ('02b','waist',714,299,'x',18,1,2,120),
 ('03b','front',673,1170,'x',9,1,5,90),
 ('01c','front',776,1005,'x',8,1,1,90),
 ('02c','front',738,1006,'x',8,1,1,90),
]
READS={}
@lru_cache(maxsize=4)
def read(root,mode,shot):
    f = root / mode / (shot+'.png')
    im = Image.open(f).convert('RGB')
    READS[str(f.relative_to(ROOT))] = {'sha256':sha256(f.read_bytes()).hexdigest(), 'dimensions':im.size}
    if root == A:
        return im
    assert im.size == (1248,1248)
    return im.resize((1344,1344), Image.Resampling.LANCZOS)

def sample(im,x,y,axis,r,s,t):
    rgb=[]
    for d in (-r,0,r):
        u = x + (d if axis=='x' else 0)
        v = y + (d if axis=='y' else 0)
        block = np.array(im.crop((u-s,v-t,u+s+1,v+t+1)),dtype=float)
        rgb.append(block.mean((0,1)).round(3).tolist())
    q = [round(mean(v),2) for v in rgb]
    return {'sRGB':rgb,'means':q,'mean_of_flanks_minus_center':round((q[0]+q[2])/2-q[1],2)}

def main():
    font=ImageFont.truetype('/System/Library/Fonts/Monaco.ttf',19)
    mini=ImageFont.truetype('/System/Library/Fonts/Monaco.ttf',16)
    board=Image.new('RGB',(1588,1514),'#F2F6FA')
    d=ImageDraw.Draw(board)
    for col,label in enumerate(('A02  |  candidate patches','A02  |  creases and seams')):
        left=col*780+22
        d.text((left,16),label,font=font,fill='#222F48')
        for j,h in enumerate(('A02 color','A02 clay','C26B color')):
            d.text((left+j*258,50),h,font=mini,fill='#374254')
    report=[]
    for i,(label,shot,x,y,axis,r,s,t,w) in enumerate(ZONES+SAME_SHOT_OTHER_VIEWS):
        rec=dict(label=label,shot=shot,x=x,y=y,direction=axis,spacing_px=r,sample_wh_px=[2*s+1,2*t+1])
        images=[('A02_color',A,'color'),('A02_clay',A,'clay')]
        if i<len(ZONES):images.append(('C26B_color',C,'color'))
        for j,(key,root,mode) in enumerate(images):
            im=read(root,mode,shot)
            rec[key]=sample(im,x,y,axis,r,s,t)
            if i<len(ZONES):
                ix,iy=(i//5)*780+22+258*j,(i%5)*284+82
                patch = im.crop((x-w//2,y-w//2,x+w//2,y+w//2)).resize((246,246), Image.Resampling.LANCZOS)
                board.paste(patch,(ix,iy))
                d.line((ix+123,iy-5,ix+123,iy-1),fill='#AC1840',width=2)
                d.line((ix+123,iy+246,ix+123,iy+250),fill='#AC1840',width=2)
                for p in (ix-5,ix+246):
                    d.line((p,iy+123,p+4,iy+123),fill='#AC1840',width=2)
                if j==0:
                    d.text((ix,iy+254),f'{label}  {shot}  ({x}, {y})   |   {w} x {w} px',font=mini,fill='#1C3650')
        print(label,shot,(x,y),*[rec[key]['mean_of_flanks_minus_center'] for key,*_ in images])
        report.append(rec)
    board.save(HERE/'regions.png')
    (HERE/'samples.json').write_text(json.dumps({
        'origin':'top left, zero based, right and down positive. Coordinates in A02 pixels. C26B detail views resampled 1248 to 1344 using Lanczos.',
        'basis':'Arithmetic mean of raw display RGB, per side versus center. Not a lighting decomposition or a distance in Lab.',
        'files':READS,'points':report},indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
