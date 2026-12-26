"""Fit image-space rulers only. Pixel origins are top left, endpoints are inclusive coordinates."""
from pathlib import Path
import json, csv, math, numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1]
R=D.parents[2]/'Megumin_3D_Reference'
refs=R/'01_views_and_details'
def read(f):return np.asarray(Image.open(f).convert('RGB'),dtype=int)
def sheet(k):return read(next(refs.glob(k+'_*')))
def data(f):return json.loads(f.read_text())
a=sheet('01');b=sheet('02');c=sheet('03');n=read(D/'reference/neutral.png')
poses=data(D/'reference/poses.json')['poses']
spec=data(R/'character_spec.json')['proportions_and_scale']
H=round(1000*spec['reference_height_with_hat_apex_m'])
def bounds(img,x0,x1,y0,y1,thr=190):
    y,x=np.where(img[y0:y1,x0:x1].max(axis=2)<thr)
    return list(map(int,[x.min()+x0,y.min()+y0,x.max()+x0,y.max()+y0]))
def iris(im,rois):
    xy=[]
    for x,y,u,v in rois:
        block=im[y:v,x:u]
        rr,gg,bb=block.transpose(2,0,1)
        yy,xx=np.where((rr-gg>45)&(gg<125)&(rr-bb>30))
        assert len(xx)>8
        xy.append([round(float(ss),3) for ss in [xx.mean()+x,yy.mean()+y]])
    return xy
def eye_metrics(im,rois,chin,mouth,mm):
    e=iris(im,rois)
    mid=(e[0][1]+e[1][1])/2
    gap=math.dist(e[0],e[1])
    return dict(iris_px=e,eye_y=mid,chin_y=chin,mouth_y=mouth,ipd_px=round(gap,3),
        ipd_mm=round(gap*mm,2) if mm else None,ipd_over_eye_to_chin=round(gap/(chin-mid),4),
        mouth_from_eye_fraction=round((mouth-mid)/(chin-mid),4))
# Registration with a common physical ground. For each side the axis is the supporting ankle.
views={}
for name,x0,x1,axis in [('front',21,366,194),('right',370,667,506),('back',671,1004,839.5),('left',1020,1303,1170)]:
    samples={}
    for t in (160,190,206):
        x,y,X,Y=bounds(a,x0,x1,25,714,t)
        l,_,r,_=bounds(a,x0,x1,25,193,t)
        unit=H/(Y-y)
        samples[t]=dict(box=[x,y,X,Y],edges=[l,r],mm_per_px=unit,span_mm=round(unit*(r-l),2))
    views[name]=dict(samples[190],axis=axis,xrange=[x0,x1],threshold_scan=samples)
f=views['front'];fp=f['mm_per_px'];fy=f['box'][3]
s=poses['neutral']['samples']['128'];npix=H/(s['sole']-s['top'])
eye={
 'live':eye_metrics(n,[(677,399,716,445),(784,399,823,445)],527,487,npix),
 'front':eye_metrics(a,[(170,160,185,177),(205,160,221,177)],205,191,fp),
 'inner':eye_metrics(b,[(255,122,275,143),(296,122,317,143)],172,157,None),
 'detail':eye_metrics(c,[(136,215,169,241),(201,215,234,241)],296,269,None)}
# Constrain hidden crown independently from three spans. These correlated estimates are not a CI.
ix,it,ix1,ib=bounds(b,108,462,38,708)
crown={}
for k,orig,inner in [('eye',eye['front']['eye_y'],eye['inner']['eye_y']),('chin',205,172),('buckle',352,323)]:
    ratio=(fy-orig)/(ib-inner)
    crown[k]=dict(relative_scale=ratio,hair_top_mm=round((ib-it)*ratio*fp,2))
# Original pixel picks on central gold trim, hem and contact points. Authoring units are mm.
# confidence: V visible feature / J joint estimate / I inferred hidden structure.
picks=[
('hat_crown_apex','帽顶',41,45,1640,'V','项目等高基准'),
('bare_head_crown_est','脱帽发顶',None,None,1510,'I','图02多基线对齐，原值另作头骨顶参考，非同一个地标'),
('hat_brim_front_center','前檐金边中点',122,300,1440,'V','前缘抬高，单独看低头时露眼情况'),
('hat_brim_widest_wing','帽檐外翼',158.5,401,1350,'V','左右外翼取中，与前檐中心分开'),
('eye_line','虹膜中心',eye['front']['eye_y'],eye['live']['eye_y'],1330,'V','按红色区域质心，非眼骨'),
('lip','闭口线',191,487,1270,'V','嘴角高度可随表情变化'),
('chin','下巴底端',205,527,1237,'V','下颏收尖'),
('collar_neck_base','颈根与翻领',220,567,1200,'J','领口内的颈根推定，不当骨点'),
('gold_chest_clasp','胸前金扣',261,687,1100,'V','两侧鬓发接近中心，不盖住圆扣'),
('waist_belt_center','腰带方扣',352,936,875,'V','扣中心，保留倾斜'),
('pink_skirt_hem','裙底棕边',431,1168,685,'V','前摆左右中部约 y 429–434，不取单个褶尖'),
('legwear_top_edge','腿装上沿',460,1266,610,'V','左右装束不同，参考两侧上沿中值'),
('knee_center','膝中心',519,1436,465,'J','绷带褶和腿轮廓推定'),
('boot_fold_cuff_top','翻折靴口外缘',568,1561,345,'V','取外缘上沿，不取中央V缺口'),
('coat_back_lining_hem','大衣后中',576,1625,320,'V','正面腿间红里衬，背视另测'),
('coat_outer_tail_tips','大衣前尖',626,1760,202,'V','比较两侧最下端'),
('ankle_crease','踝褶',660,1864,118,'J','褶线位置不等于踝轴'),
('boot_sole_ground','靴底',708,1997,0,'V','双靴共同支撑面')]
marks=[]
for key,title,y,z,u,grade,note in picks:
    pre=spec['vertical_landmarks'].get(key,{}).get('height_m_blender_z')
    marks.append(dict(id=key,label=title,grade=grade,source01_y=y,live_y=z,old_mm=None if pre is None else round(pre*1000),
                      sheet_mm=None if y is None else round((fy-y)*fp,1),live_mm=None if z is None else round((s['sole']-z)*npix,1),
                      candidate_mm=u,note=note))
for key,title,old,val,live,target,note in [
 ('brim_width','帽檐投影宽',560,f['span_mm'],s['width_mm'],625,'图01主轮廓，后续与610对照'),
 ('brim_depth','帽檐侧投影深',500,(views['right']['span_mm']+views['left']['span_mm'])/2,None,590,'两侧均值，前后倾角尚未解算'),
 ('ipd','虹膜中心距',None,eye['front']['ipd_mm'],eye['live']['ipd_mm'],90,'面部清晰度基准，非真实解剖尺寸')]:
    marks.append(dict(id=key,label=title,grade='V',source01_y=None,live_y=None,old_mm=old,sheet_mm=round(val,1),live_mm=None if live is None else round(live,1),candidate_mm=target,note=note))
arm={}
for side,xy in [('R',[(149,240),(119,314),(76,392)]),('L',[(239,240),(269,314),(312,392)])]:
    arm[side]={}
    for part,(x,y),tol in zip(['shoulder','elbow','wrist'],xy,[6,8,4]):
        arm[side][part]=dict(pixel=[x,y],xz_mm=[round((x-f['axis'])*fp,1),round((fy-y)*fp,1)],estimated_pick_radius_px=tol)
    arm[side]['from_vertical_deg']=round(math.degrees(math.atan2(abs(xy[0][0]-xy[-1][0]),xy[-1][1]-xy[0][1])),2)
    arm[side]['projected_lengths_mm']=[round(math.dist(i,j)*fp,1) for i,j in zip(xy,xy[1:])]
back=views['back']
extra=dict(back_hem_mm=round((back['box'][3]-577)*back['mm_per_px'],2),
           depth_delta_mm=round(views['left']['span_mm']-views['right']['span_mm'],2),
           front_back_delta_mm=round(f['span_mm']-back['span_mm'],2),
           head_count_hair_outline=round((ib-it)/(172-it),3))
payload=dict(version='s0.1',status='awaiting_review',height_mm=H,views=views,eyes=eye,inner_crown=crown,extra=extra,
             arms_xz=arm,landmarks=marks,axes={'world_m':'Z up, -Y forward, -X character right','pixels':'top left, end minus start','lateral_y':'unknown for arms'})
out=D/'rig'
(out/'calibration.json').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
with (out/'landmarks.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(marks[0]));writer.writeheader();writer.writerows(marks)
print({k:v['span_mm'] for k,v in views.items()},eye,crown,extra,arm['R'])
