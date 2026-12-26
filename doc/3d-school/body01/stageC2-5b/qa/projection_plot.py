"""First-visible triangle charts and true sections for the same right-side coat edge."""
from side_gap import *
from waist_sections import render,slice_all,draw,Plot,ink,muted,red
OLD=STAGE/'fit/draft/patch_50a762cc4fd7.npz'
NEW=STAGE/'fit/patch.npz'
COL={'none':0xE8EDEE,'coat':0x42404B,'host':0x42404B,'belt':0x42404B,'buckle':0x42404B,
     'lining':0x833548,'lapel':0x42404B,'pink':0xF5ABBF,'skirt':0xF5ABBF,'skirt_inner':0xEA9FB4,
     'frame':0xB0C3DC,'strap':0xA3664F,'pin':0xF2BA6B,'tab':0x734739}
def panel(P,parts,x,path,title):
    model,meta=assembled(path);c,r,desc,xyz,fid=analyze(model,parts)
    gaps=outline(c,r,desc,xyz,fid)
    h=slice_all(dict(carrier=model,strap=parts['strap']),[('z',.68212)])[0]
    P.box(x,222,968,1460)
    P.label(x+34,271,title,36,ink,True)
    P.label(x+936,271,'首个可见三角面',25,muted,False,1)
    l=111;last=212;b=210;e=410;scale=4
    px=x+73;py=331
    # This is a categorical chart generated from original triangle ID rays. No render is used.
    for k,row in zip(r,desc):
        if k<b or k>=e:continue
        crop=row[(c>=l)&(c<last)]
        starts=np.r_[0,np.flatnonzero(crop[1:]!=crop[:-1])+1,len(crop)]
        for first,end in zip(starts[:-1],starts[1:]):
            P.box(px+scale*int(first),py+(int(k)-b)*scale,int(end-first)*scale,scale,COL[crop[first]])
    mark=314
    for edge in [px,px+scale*(last-l)]:
        sign=-1 if edge==px else 1
        P.line(edge+sign*6,py+(mark-b+.5)*scale,edge+sign*28,py+(mark-b+.5)*scale,red,5)
    gap=next((row['gap_px'] for row in gaps if row['y']==mark),0)
    x0=x+551
    P.label(x0,425,'标记行的粉色宽度',27,muted)
    P.label(x0,504,str(gap)+' px',63,red if gap else ink,True)
    P.label(x0,609,'相机方位 +52°',27,ink,True)
    P.label(x0,655,'从下方仰视 9°',27,ink,True)
    P.label(x0,744,'试渲尺寸 759 × 544',25,muted)
    P.label(x0,789,'取样行 Y = 314 px',25,muted)
    P.label(x0,841,'图中每格放大 4 倍',25,muted)
    P.label(x0,969,'角色右侧    /    画面左边',24,muted)
    P.label(x+34,1197,'衣襟内侧横切',32,ink,True)
    P.label(x+936,1197,'Z = 0.68212    ·    下方为前',25,muted,False,1)
    draw(P,h,(x+34,1244,900,324),(-.04680,.07985),32900)
    P.scale(x+39,1620,.004,32900)
    P.label(x+936,1620,'蓝灰为衣身与衣襟，棕色为皮带。',25,muted,False,1)
    return dict(patch=sha(path),row=mark,gap_px=gap,
       rows_with_pink_above_or_below=[row['y'] for row in gaps if row['y']<236 or row['y']>395],
       rows_with_pink_in_236_to_395=[row['y'] for row in gaps if 236<=row['y']<=395])
if __name__=='__main__':
    P=Plot('side_coverage',2072,1876,'带端与衣襟   /   斜视遮挡检查','沿相机射线取首个可见面')
    for x,k,t in [(56,'coat','黑色外套'),(313,'pink','粉色校服'),(570,'strap','腰带'),(786,'frame','扣框'),(1002,'pin','扣针'),(1218,'lining','内衬')]:
        P.box(x,145,45,29,COL[k]);P.label(x+61,159,t,28,ink,True)
    P.label(2010,159,'色块用于标识部件，未加光照。',26,muted,False,1)
    parts,inputs=load_parts(sorted((STAGE/'belt').glob('*.npz')))
    old=panel(P,parts,56,OLD,'试版    带端旁露出粉衫')
    new=panel(P,parts,1048,NEW,'修订版    衣襟向内压住带端')
    assert old['gap_px']==9 and new['gap_px']==0
    P.label(56,1743,'两图采用相同正交相机与测量范围。压边后，第 236 至 395 行不再出现连贯粉缝，上缘仍能看到衣服。',29,ink,True)
    P.label(56,1809,'下排取自真实网格与水平面的交线。带身与衣襟继续保留间隙。此检查只覆盖静态站姿。',27,muted)
    render(P)
    (D/'side_coverage.json').write_text(json.dumps(dict(inputs=inputs,before=old,after=new),indent=2)+'\n')
