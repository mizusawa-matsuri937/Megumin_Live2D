"""Reproduce the archived C2-2 C01/H01/H02 measurements and optional PNG diagnostics.

Uses only existing local assets. The default check runs in an isolated temporary
directory. Add --charts for the Swift plots, --keep to retain the new files.
"""
import sys, json, tempfile, subprocess, base64, hashlib, argparse, shutil
from pathlib import Path
import numpy as np
from PIL import Image
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
prior=here.parents[2]/'stageC2'/'hands'
sys.path.insert(0,str(prior))
import audit as a
from plot import Page,ink,muted,pale,red,teal,white

# All internal distances use 0.001 BU, matching stage C2-1.
height=92.5
extension=55
orig=json.loads((prior/'metrics.json').read_text())



def raw_projection(m,side,sg):
    p,f,c,o,A=a.prepare(m,sg)
    sec=a.sectioner(p,f)
    # Hand shell down to the specified wrist station. There is an empty radial margin before any sleeve shell.
    pick=(np.linalg.norm(p[:,:2],axis=1)<31)&(p[:,2]<=height)
    faces=f[pick[f].any(1)]
    assert np.linalg.norm(p[faces,:2],axis=2).max()<30
    tip={}
    for name,w in orig[side]['fingers'].items():
        tmp=(np.asarray(w['tip_world_BU'])*1000-o)@A
        tip[name]=[tmp[0]*sg,w['tip_s']]
    def intervals(s):
        seq=[q for q in sec(s) if np.linalg.norm(q,axis=1).max()<31]
        return [[float((q[:,0]*sg).min()),float((q[:,0]*sg).max())] for q in seq]
    wrist=intervals(92.5)[0]
    xdata={}
    for s in [25.,30.,34.,38.,50.,52.,92.5]:
        seq=sorted(intervals(s))
        xdata[s]=seq
    handW=np.ptp(p[pick,0])
    palmW=max(q[1]-q[0] for q in xdata[50.])
    def projected_gap(s):
        seq=sorted(intervals(s))
        # Exterior projection at palm-thumb station. May occlude before web physically joins.
        if len(seq)<2: return 0
        return seq[-1][0]-max(q[1] for q in seq[:-1]) if sg<0 else seq[1][0]-seq[0][1]
    thumb_web=next(s for s in np.arange(48,65,.025) if projected_gap(s)<=0)
    data=dict(tip=tip,palm=palmW,wrist=wrist[1]-wrist[0],width=handW,wristCenter=np.mean(wrist),thumbweb=thumb_web,thumbopening=thumb_web-tip['thumb'][1],spans=xdata)
    return p,faces,c,data


def ranges(mask):
    diff=np.diff(np.r_[False,mask,False].astype(int))
    return [(int(l),int(r)) for l,r in zip(np.where(diff>0)[0],np.where(diff<0)[0])]
def read_mask(stem,tag,t=0):
    pp=here.parents[1]/stem/'front'/(tag+'.png')
    with Image.open(pp) as src:
        x=np.asarray(src.convert('RGB'),dtype=np.int16)
    return x[:,:,0]-x[:,:,2]>=t
def reference(mask):
    y=np.where(mask.any(axis=1))[0]
    top,bottom=y[0],y[-1]+1
    h=bottom-top
    xx=mask.sum(axis=1); ys=y[(y>=top+.25*h)&(y<top+.48*h)]
    wmin=xx[ys].min(); best=ys[xx[ys]<=wmin+1]
    wrist=int(round(np.mean(best)))
    return top,bottom,wrist,xx[wrist],wmin,best[0],best[-1]

def front_metrics(stem,tag,t=0):
    mask=read_mask(stem,tag,t)
    top,bottom,yw,ww,wmn,minl,minr=reference(mask)
    H=float(bottom-yw)
    arm=float(yw-top)
    def at(s):
        y=round(bottom-s/height*H)
        return ranges(mask[y])
    def gaps(n):
        return [j[0]-i[1] for i,j in zip(n,n[1:])]
    bands={s:at(s) for s in [25.,30.,34.,38.,50.,52.,92.5]}
    width=np.ptp(np.where(mask[yw:])[1])+1
    counts=np.asarray([len(ranges(row)) for row in mask])
    start=np.flatnonzero((counts>=2) & (np.arange(len(mask))>yw))[0]
    tips={}
    # Find distal boundary tracked from all separated fingers.
    # In H02 v03 the thumb terminates two rows after the first 5-run scanline.
    y0=np.flatnonzero((counts==5)&(np.arange(len(mask))>yw))[0]+(3 if tag=="v01" else 0)
    assert len(ranges(mask[y0]))==5
    for finger,(l,r) in zip(('little','ring','middle','index','thumb'),ranges(mask[y0])):
        for v in range(y0+1,len(mask)):
            matches=[(ll,rr) for ll,rr in ranges(mask[v]) if min(rr,r)>max(ll,l)]
            if not matches:break
            assert len(matches)==1
            l,r=matches[0]
        tips[finger]=[.5*(l+r),bottom-v]
    palmW=at(50)[0][1]-at(50)[0][0]
    return dict(frame=[top,bottom,yw,H,arm,arm/(bottom-top)],wrist_zone=[minl,minr], wrist=ww, wrist_frac=ww/(bottom-top), width=width,palm=palmW,tip=tips,
        thumbweb=bottom-start,thumbopening=bottom-start-tips["thumb"][1],spans=bands,
        gaps={s:gaps(q) for s,q in bands.items()})


def raster_projection(p,faces,c,sg,w=680,h=999):
    # Barycentric projection of original triangles in their shared anatomical frame.
    # No synthesis of occluded surfaces or arm extension. Colors are vertex samples.
    ss=2
    W,H=w*ss,h*ss
    xy=np.stack((W/2+p[:,0]*sg*H/height,H-p[:,2]*H/height),axis=1)
    buffer=np.zeros((H,W,4),np.uint8)
    depth=np.full((H,W),-np.inf)
    for j in range(0,len(faces),1500):
        indices=faces[j:j+1500]
        corners=xy[indices]
        box=np.floor(corners.min(1)).astype(int)
        ends=np.ceil(corners.max(1)).astype(int)
        wh=ends-box
        sizes=wh.prod(axis=1)
        sel=np.repeat(np.arange(len(indices)),sizes)
        offsets=np.arange(len(sel))-(sizes.cumsum()-sizes)[sel]
        columns=offsets%wh[sel,0]+box[sel,0]
        rows=offsets//wh[sel,0]+box[sel,1]
        v0=corners[:,0]
        u=corners[:,1]-v0
        v=corners[:,2]-v0
        det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
        X=columns+.5-v0[sel,0];Y=rows+.5-v0[sel,1]
        with np.errstate(divide='ignore',invalid='ignore'):
            b=(X*v[sel,1]-Y*v[sel,0])/det[sel]
            d=(u[sel,0]*Y-u[sel,1]*X)/det[sel]
        a=1-b-d
        keep=(a>=-1.e-8)&(b>=-1.e-8)&(d>=-1.e-8)&(columns>=0)&(columns<W)&(rows>=0)&(rows<H)
        R=rows[keep];C=columns[keep]
        f=indices[sel[keep]]
        weights=np.stack([a[keep],b[keep],d[keep]],1)
        z=(p[f,1]*weights).sum(1)
        np.maximum.at(depth,(R,C),z)
        front=z>=depth[R,C]
        rgb=(c[f[front]]*weights[front,:,None]).sum(1)
        buffer[R[front],C[front],:3]=np.clip(rgb,0,255).astype(np.uint8)
        buffer[R[front],C[front],3]=255
    rgba=buffer.reshape(h,ss,w,ss,4).mean(axis=(1,3)).round().astype('uint8')
    return base64.b64encode(rgba.tobytes()).decode()



def ratio_row(data,den):
    return dict(full_width=data['width']/den,wrist_width=data['wrist']/den,palm_width_excluding_thumb_at_54pct=data['palm']/den,
                tip_offsets={n:q[1]/den for n,q in data['tip'].items()},thumb_gap_start=data['thumbweb']/den,
                exposed_thumb_height=data['thumbopening']/den,projected_gap_at_32pct=np.array([j[0]-i[1] for i,j in zip(data['spans'][30.],data['spans'][30.][1:])])/den,
                thumb_gap_at_56pct=max(0,(data['spans'][52.][-1][0]-data['spans'][52.][0][1])/den))



def measure(hands,tag):
    hr=[ratio_row(q[2],height) for q in hands]
    cands=[front_metrics(q,tag) for q in ('H01','H02')]
    names=['H01','H02']
    hr.extend([ratio_row(z,z['frame'][3]) for z in cands])
    row={'basis':'C01 projected dorsal orthographic, digits down. H is middle fingertip to nominal s=0.0925 BU. Candidate H uses middle of wrist band within 1 px of minimum width. Ratios use H as denominator, not full length.',
         'source':orig['source_sha256'],'extension_target_BU':extension/1000,'target_forearm_fraction':extension/(height+extension),'wrist_ref_BU':[.090,.095],'labels':['C01_right','C01_left','H01_'+tag,'H02_'+tag],
         'ratios_to_H':dict(zip(['C01_right','C01_left','H01_'+tag,'H02_'+tag],hr)),
         'gaps':'Anatomical right, H01 and H02 from little finger toward index. C01 left from index toward little. 32pct sample s=0.030 BU, 54pct s=0.050 BU, 56pct s=0.052 BU.',
         'candidate_px':{}}
    for i,item in enumerate(cands):
        nm=names[i]
        row['candidate_px'][nm]=dict(raw_sha=hashlib.sha256((here.parents[1]/nm/'front'/(tag+'.png')).read_bytes()).hexdigest(),
             top_bottom_exclusive_wrist_y_H_arm_forearm_fraction=item['frame'],near_min_wrist_rows=item['wrist_zone'],min_wrist=item['wrist'],wrist_fraction_of_full=item['wrist_frac'],
             little_to_index_gap_widths_at_32pct=item['gaps'][30.],tip_offsets_from_middle={key:q[1] for key,q in item['tip'].items()},
             threshold_perturbation={str(t):reference(read_mask(nm,tag,t))[:4] for t in (-6,0,6)})
    return names,hr,cands,a.rounded(row)


def make_pages(hands,tag,names,hr,cands):
    page=Page('01_ortho','C01  双手原始轮廓','诊断专用    ·    真实网格正交投影，手背朝前、指端向下。手套和长甲均为 C01 原有几何，色彩采样自原模型底色。',1460)
    for j,(side,rot,ds) in enumerate(hands):
        x=40+j*840
        h=hr[j]
        page.text(x+5,205,['角色右手   /   拇指在画面右','角色左手   /   拇指在画面左'][j],32,ink,face="Semibold")
        page.text(x+810,205,"全宽   "+format(h['full_width'],'.1%')+" H",25,muted,"right")
        page.box(x,245,820,1094,white)
        x0=x+410
        page.cmd('map',[[x0-340,290],[680,999]],ink,label=rot)
        for s,label in ((92.5,'腕'),(50.,'掌'),(30.,'指'),(0.,'尖')):
            y=290+(height-s)*10.8
            page.text(x+28,y,label,22,muted)
            page.line([[x+60,y],[x+92,y]],pale,2)
            page.line([[x+733,y],[x+778,y]],pale,2)
            if s in (50.,92.5):
                q=max(ds['spans'][s],key=lambda e:e[1]-e[0])
                l=x0+q[0]*10.8
                r=x0+q[1]*10.8
                page.line([[l,y-5],[l,y+5],[l,y],[r,y],[r,y-5],[r,y+5]],teal if s==92.5 else "E5D4CC",2)
                page.text((l+r)/2,y+(-21 if s==92.5 else 24),format((q[1]-q[0])/height,'.1%')+' H',22,teal if s==92.5 else "FCEBE1","center")
        page.scale(x+64,1300,10.8,10)
    page.text(42,1382,"H 取中指尖至腕参考面的 0.0925 BU。掌宽量在距中指尖 0.050 BU 处，排除拇指。",25,ink)
    page.text(42,1425,"腕部参考范围 0.090 至 0.095 BU。前臂目标另延长 0.055 BU，本图不补画该段。原模戴手套，裸腕可更窄。",23,muted)

    tab=Page('02_comparison' if tag=='v01' else '03_comparison_v03','H01 与 H02  等手长比较','诊断专用    ·    同为右手背。以中指端和腕部对齐，轮廓来自 C01 真实投影或候选前景边界。图中不含前臂。',1480)
    dorsal_indices=[0,2,3]
    labels=['C01    /    手套与原甲缘','H01 '+tag+'   /   无手套','H02 '+tag+'   /   无手套']
    for col,idx in enumerate(dorsal_indices):
        x0=42+560*col
        center=x0+270
        tab.text(x0+5,203,labels[col],29,ink,face="Semibold")
        tab.box(x0,236,536,771,white)
        if idx==0:
            # exact silhouette mask of the depth-buffered original projection
            mask=np.frombuffer(base64.b64decode(hands[0][1]),np.uint8).reshape(999,680,4)[:,:,3]>=128
            ref0=0; length=999; ax=340
            shade='527086'
        else:
            d=cands[idx-2]
            mask=read_mask(names[idx-2],tag)
            ref0=d['frame'][2];length=int(d['frame'][3]);ax=d['tip']['middle'][0]
            shade='6E9495' if idx==2 else '1D746D'
        base=271;HH=696
        for y in range(HH):
            row_index=ref0+int((y+.5)*length/HH)
            for lo,hi in ranges(mask[row_index]):
                tab.box(center+(lo-ax)*HH/length,base+y,(hi-lo)*HH/length,1,shade)
        for k in (0.,hr[0]['thumb_gap_start'],hr[0]['tip_offsets']['thumb'],1.):
            y=base+(1-k)*HH
            if k in (0.,1.):
                tab.line([[x0+25,y],[x0+512,y]],pale,1.5)
            else:
                for x in range(325,505,12):
                    tab.line([[x0+x,y],[x0+x+4,y]],'C47263',2)
        for n,(key,caption) in enumerate([('full_width','全宽'),('palm_width_excluding_thumb_at_54pct','掌宽'),('wrist_width','腕宽'),('thumb_gap_start','虎口开口点'),('thumb','拇指末端'),('exposed_thumb_height','开口高度'),('gap','中指与无名指间隙')]):
            val=hr[idx]['tip_offsets']['thumb'] if key=='thumb' else hr[idx]['projected_gap_at_32pct'][1] if key=='gap' else hr[idx][key]
            y=1047+n*43
            tab.text(x0+15,y,caption,24,muted)
            tab.text(x0+510,y,f'{val:.1%} H',25,red if key in ('wrist_width','thumb_gap_start','thumb') else ink,'right',face='Semibold')
    tab.line([[43,1336],[1697,1336]],pale,2)
    tab.text(42,1371,"橙色虚线为 C01 原始虎口与拇指端高度。拇指位置和开口点都从中指尖向腕部量，背景缝隙取距中指尖 32.4% H 处。",22,muted)
    if tag=="v01":
        tab.text(42,1415,"H01 与 H02 虎口及拇指都靠下，建议一起移向腕部。H02 指缝更清楚，适合作为下一版起点。",25,ink)
        tab.text(42,1455,"H 取最窄腕带中央到中指尖。裸腕与戴手套腕的轮廓有差异，比例用于比较，不按原手套直接放宽。",22,muted)
    else:
        tab.text(42,1415,"H02 第三版的虎口位置与 C01 接近，三处长指缝隙更清晰，建议作为主选，侧面再确认指腹及甲缘。",25,ink)
        tab.text(42,1455,"H 取最窄腕带中央到中指尖。H01 和 H02 裸腕宽占完整组件高度的 17.5% 和 17.7%，C01 另有手套。",22,muted)
    for obj,title in [(page.obj,"C2-2    /    C01 网格投影"),(tab.obj,"C2-2    /    轮廓与开口")]:
        for cmd in obj['commands']:
            if "C2-1" in cmd.get("label",""): cmd["label"]=title
    return [page.obj,tab.obj] if tag=='v01' else [tab.obj]


def run_charts(output,pages):
    with tempfile.TemporaryDirectory(dir=output) as cache:
        subprocess.run(['swift','-module-cache-path',cache,str(here/'project.swift')],
                       cwd=output,input=json.dumps(pages).encode(),check=True)


def verify(output,filename):
    expected=here/filename
    current=output/filename
    if not expected.exists():
        print('No archived file; regenerated',filename)
        return
    a1=expected.read_bytes()
    a2=current.read_bytes()
    if a1==a2:
        print(filename, 'bytes match', hashlib.sha256(a2).hexdigest())
        return
    if current.suffix=='.png':
        with Image.open(expected) as ref,Image.open(current) as test:
            same=np.array_equal(np.asarray(ref.convert('RGB')),np.asarray(test.convert('RGB')))
        if same:
            print(filename, 'all RGB pixels match, encoding differs')
            return
    raise ValueError('Reproduction differs from archive: '+filename)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--charts', action='store_true',help='Regenerate all three diagnostic charts using Swift and macOS AppKit')
    cli.add_argument('--keep', action='store_true',help='Keep newly generated files in a unique replay-* directory')
    args=cli.parse_args()
    assert a.verify_source()==orig['source_sha256']
    mapped=a.read()
    hands=[]
    for side,sg in (('right',-1),('left',1)):
        p,f,c,baseline=raw_projection(mapped,side,sg)
        rot=raster_projection(p,f,c,sg) if args.charts else None
        hands.append((side,rot,baseline))
    with tempfile.TemporaryDirectory(dir=here,prefix='check-') as tmp:
        output=Path(tmp)
        pages=[]
        files=[]
        for tag,filename in [('v01','baseline.json'),('v03','baseline_v03.json')]:
            names,hr,cands,row=measure(hands,tag)
            (output/filename).write_text(json.dumps(row,indent=2,ensure_ascii=False)+'\n')
            files.append(filename)
            if args.charts:
                pages.extend(make_pages(hands,tag,names,hr,cands))
        if args.charts:
            run_charts(output,pages)
            files.extend(page['name']+'.png' for page in pages)
        if args.keep:
            dst=Path(tempfile.mkdtemp(dir=here,prefix='replay-'))
            for name in files:
                shutil.copyfile(output/name,dst/name)
            print('Results retained in',dst)
        for name in files:
            verify(output,name)


if __name__=='__main__':
    main()

