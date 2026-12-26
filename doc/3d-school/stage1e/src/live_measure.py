"""Measure the school-model projections made by live_sample.py. No DCC mesh or hand-fit target is read."""
import csv
from itertools import product
from live_sample import (OUT,TEMP,POSES,VIEWS,Image,ImageDraw,font,key,np,dump,digest,json)

XMIN, XMAX, YMIN, YMAX, RES = VIEWS['detail']
SITES = (25, 50, 75, 100)
RATIOS = ('H_W', 'W25_W', 'W50_W', 'W75_W')


def lip_center(lip, fraction=.04):
    ys,xs=np.nonzero(lip>=128)
    x=(int(xs.min())+int(xs.max()))*.5
    rad=round((int(xs.max())-int(xs.min()))*fraction)
    cols=np.arange(round(x)-rad,round(x)+rad+1)
    stripe=lip[:,cols].astype(float)
    usable=stripe.sum(axis=0)>0
    assert usable.mean()>.8
    cy=(stripe[:,usable]*np.arange(lip.shape[0])[:,None]).sum(axis=0)/stripe[:,usable].sum(axis=0)
    return x,float(np.median(cy)),(int(ys.min()),int(ys.max()))


def chin(mask,cutoff):
    row_max=mask.max(axis=1).astype(float)
    last=int(np.flatnonzero(row_max>=cutoff)[-1])
    assert last < mask.shape[0]-1
    xs=np.flatnonzero(mask[last]>=cutoff)
    # Pixel-centre coordinates. Estimate the crossing between the last row and the next.
    return float(np.median(xs)),last+(row_max[last]-cutoff)/(row_max[last]-row_max[last+1])


def span(mask,y,cutoff):
    j=int(y)
    line=mask[j].astype(float)*(1-y+j)+mask[j+1].astype(float)*(y-j)
    hit=np.flatnonzero(line>=cutoff)
    a,b=int(hit[0]),int(hit[-1])
    assert 0<a<b<len(line)-1 and b-a+1==len(hit), (y,a,b,len(hit))
    xl=a-(line[a]-cutoff)/(line[a]-line[a-1])
    xr=b+(line[b]-cutoff)/(line[b]-line[b+1])
    return float(xl),float(xr)


def sections(mask,cy,ly,cutoff=128):
    H=cy-ly
    assert H>0
    lines={}
    for s in SITES:
        yy=cy-s*.01*H
        a,b=span(mask,yy,cutoff)
        lines[s]=[a,b,float(yy)]
    w={k:v[1]-v[0] for k,v in lines.items()}
    return lines,[H/w[100]]+[w[k]/w[100] for k in SITES[:-1]]


def skin(image,lx,band,cutoff):
    # The composite has the same view. The mouth ROI locates the stroke, but the
    # dark centre, bright skin and jaw limit below are solved on colour alone.
    g=image[:,:,1]
    u=int(round(lx))
    a,b=band
    ly=int(np.median(np.argmin(g[a-4:b+5,u-12:u+13],axis=0))+a-4)
    row=g[ly]
    left_trace=row[:u-180][::-1]
    right_trace=row[u+180:]
    assert left_trace[0]>cutoff and right_trace[0]>cutoff
    left=u-180-int(np.flatnonzero(left_trace<=cutoff)[0])
    right=u+180+int(np.flatnonzero(right_trace<=cutoff)[0])
    below=g[ly+40:,u-60:u+61]
    assert (below[0]>cutoff).all() and (below<=cutoff).any(axis=0).all()
    cj=ly+40+int(np.argmax(below<=cutoff,axis=0).max())
    return ly,cj,left,right,(cj-ly)/(right-left)


def measure(x,y):
    k=key(x,y)
    face,lip,hair=[np.asarray(Image.open(OUT/'masks'/f'{k}_{layer}.png'))
                   for layer in ('face','lip','hair')]
    image=np.asarray(Image.open(TEMP/f'{k}_composite.png'))
    lx,ly,band=lip_center(lip)
    cx,cy=chin(face,128)
    lines,ratios=sections(face,cy,ly)
    # No hair in any reported row, the lip or the chin. Record even minor alpha.
    occlusion=max([int(hair[round(yy),int(a):int(b)+2].max()) for a,b,yy in lines.values()]
                  +[int(hair[round(cy),round(cx)]),int(hair[round(ly),round(lx)])])
    delta=[sections(face,chin(face,t)[1],lip_center(lip,f)[1],t)[1]
           for t,f in product([64,128,192],[.02,.04,.08])]
    # Deliberately perturb chin and mouth independently by one original stage0 pixel.
    marker=[sections(face,cy+dc,ly+dl)[1]
            for dc,dl in product([-2*RES,0,2*RES],repeat=2)]
    cross={t:skin(image,lx,band,t) for t in (155,180,200)}
    out=dict(X=x,Y=y,H=(cy-ly)/RES,W=(lines[100][1]-lines[100][0])/RES)
    for s in SITES[:-1]:
        out[f'W{s}']=(lines[s][1]-lines[s][0])/RES
    out.update(zip(RATIOS,ratios))
    out.update(lip_x=XMIN+(lx+.5)/RES,lip_y=YMAX-(ly+.5)/RES,
               chin_x=XMIN+(cx+.5)/RES,chin_y=YMAX-(cy+.5)/RES,
               chin_minus_lip_x=(cx-lx)/RES,front_hair_max_alpha=occlusion)
    for s,(a,b,yy) in lines.items():
        out[f'W{s}_left']=XMIN+(a+.5)/RES
        out[f'W{s}_right']=XMIN+(b+.5)/RES
        out[f'W{s}_y']=YMAX-(yy+.5)/RES
    for name,cases in [('mask',delta),('point',marker)]:
        for i,label in enumerate(RATIOS):
            out[f'{name}_{label}_min']=min(z[i] for z in cases)
            out[f'{name}_{label}_max']=max(z[i] for z in cases)
    for t,(ym,yc,left,right,hw) in cross.items():
        out[f'G{t}_H_W']=hw
        out[f'G{t}_H']=(yc-ym)/RES
        out[f'G{t}_W']=(right-left)/RES
    return {n:float(round(v,6)) if isinstance(v,float) else v for n,v in out.items()},(lx,ly,cx,cy,lines)


def overlay(result):
    w,h,span_h,gap,margin=752,368,458,12,32
    top,foot=166,77
    width=2*margin+5*w+4*gap
    height=top+5*span_h+4*gap+foot
    paper,ink,muted='#f7f6f1','#232233','#4e5768'
    card=Image.new('RGB',(width,height),paper)
    p=ImageDraw.Draw(card)
    p.text((margin,25),'LOWER FACE     /     25 CUBISM PROJECTIONS',font=font(42,True),fill=ink)
    p.text((width-margin,28),'MEGUMIN   /   SCHOOL',font=font(34,True),fill='#963b42',anchor='ra')
    p.text((margin,93),'Blue     lip level W        /        Teal     75%, 50%, 25% H above chin        /        Amber     vertical H        /        Red     chin tip',
           font=font(33),fill=muted)
    for i,((x,y),(r,(lx,ly,cx,cy,lines))) in enumerate(zip(POSES,result)):
        x0=margin+i%5*(w+gap)
        y0=top+i//5*(span_h+gap)
        im=Image.open(TEMP/f'{key(x,y)}_composite.png')
        tile=Image.new('RGB',im.size,'#e0e3e6')
        tile.paste(im,(0,0),im)
        draw=ImageDraw.Draw(tile,'RGBA')
        for s,(a,b,yy) in lines.items():
            rgb=(26,100,170) if s==100 else (2,126,126)
            for xx in (a,b):
                draw.line((xx,yy-14,xx,yy+14),rgb+(255,),width=6)
                draw.ellipse((xx-7,yy-7,xx+7,yy+7),rgb+(255,))
            if s==100:
                for left,right in [(a,lx-182),(lx+182,b)]:
                    draw.line((left,yy,right,yy),rgb+(215,),width=6)
            else:
                draw.line((a,yy,b,yy),rgb+(180,),width=5)
        draw.line((lx,ly,lx,cy,cx,cy),(218,117,32,235),width=5)
        for xx,yy,col in [(lx,ly,(26,100,170)),(cx,cy,(168,25,51))]:
            draw.ellipse((xx-10,yy-10,xx+10,yy+10),col+(255,),outline=(255,255,255,255),width=3)
        card.paste(tile.resize((w,h),Image.Resampling.LANCZOS),(x0,y0))
        p.text((x0+3,y0+h+8),f'X {x:+d}     Y {y:+d}',font=font(28,True),fill=ink)
        p.text((x0+w-3,y0+h+8),f'H / W     {r["H_W"]:.4f}',font=font(28,True),fill='#963b42',anchor='ra')
        p.text((x0+3,y0+h+47),'W25, W50, W75   /   W      '+'    '.join(f'{r[v]:.3f}' for v in RATIOS[1:]),
               font=font(25),fill=muted)
    p.text((margin,height-56),'Fixed 470 x 230 Cubism units.     Face contour = ArtMesh150, alpha 128.     Lip centre = ArtMesh104 + 126.     X and Y are control values.',
           font=font(28),fill=muted)
    card.save(OUT/'live_jaw.png',compress_level=5)


def main():
    source=json.loads((OUT/'manifest.json').read_text())
    assert len(source['observations'])==25
    results=[measure(x,y) for x,y in POSES]
    rows=[r[0] for r in results]
    assert all(row['front_hair_max_alpha']==0 for row in rows)
    with (OUT/'live_measurements.csv').open('w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    dump(OUT/'live_measurements.json',dict(units='Cubism model units, X right Y up',
         contour_alpha=128,coordinate_convention='image pixel centres at (i+0.5,j+0.5)',
         mask_alpha=[64,128,192],lip_window_half_fraction=[.02,.04,.08],
         marker_offset_model_units=[-2,0,2],composite_G=[155,180,200],rows=rows))
    overlay(results)
    for row in rows:
        print(' '.join(str(row[z]) for z in list(row)[:11]))
    files=sorted(p for p in OUT.rglob('*') if p.is_file() and p.name!='live_SHA256SUMS')
    (OUT/'live_SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(OUT)}\n' for p in files))


if __name__=='__main__':
    main()
