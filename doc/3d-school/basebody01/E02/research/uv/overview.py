"""E02 主体 UV 坐标图。仅使用 body_keep 留用面，所有轮廓和内部线均取自数据。"""
from pathlib import Path
from functools import lru_cache
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from check_uv import scan

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
keep=np.load(ROOT/'work'/'master.npz')['body_keep']
inp=np.load(ROOT/'work'/'cage.npz')
uv=np.load(OUT/'body.npz')['uv'][keep]
f=inp['f'][keep]
parent=inp['parent'][keep]
stat=scan(uv)
all_stat=json.loads((OUT/'metrics.json').read_text())
assert stat['positive_area_overlap_pairs']==stat['negative_or_flat']==0
assert len(np.unique(keep))==len(keep)


def chart(i):
    # 在展开的 UV 平面重新枚举闭环，下列编号仅给闭环分配身体分区名称。
    if i<304:return 'Neck'
    if i<1040:return 'Trunk'
    tag='L' if i<3792 else 'R'
    i-=0 if tag=='L' else 2752
    if i>=2940:return tag+'_Arm'
    if i>=2480:return tag+'_Toe'+str(1+(i-2480)//92)
    if i<1952:return tag+'_Leg'
    return tag+('_Dorsal' if (i-1832+5)%24<12 else '_Sole')


def contours():
    pts,ids=np.unique(uv.reshape(-1,2),axis=0,return_inverse=True)
    ids=ids.reshape(-1,3)
    a=ids.ravel().astype(np.int64)
    b=ids[:,[1,2,0]].ravel()
    key=np.minimum(a,b)*len(pts)+np.maximum(a,b)
    order=np.argsort(key)
    _,start,count=np.unique(key[order],return_index=True,return_counts=True)
    assert count.max()==2
    # 只画控制四边面间的分界，不画二级细分内部的三角对角线。
    i=order[start[count==2]]
    j=order[start[count==2]+1]
    inner=i[parent[i//3]!=parent[j//3]]
    contour=order[start[count==1]]
    link={int(a[i]):i for i in contour}
    assert len(link)==len(contour)
    rings={}
    while link:
        j=next(iter(link))
        ii=[]
        while j in link:
            i=link.pop(j)
            ii.append(i)
            j=int(b[i])
        assert j==a[ii[0]]
        name=chart(parent[ii[0]//3])
        assert name not in rings and all(chart(parent[i//3])==name for i in ii)
        rings[name]=np.array(ii)
    assert set(all_stat['charts'])-set(rings)=={'L_Wrist_cap','R_Wrist_cap','Neck_cap'}
    assert len(rings)==20
    return pts.astype(float),a,b,inner,rings


pts,a,b,inner,rings=contours()
stat.update(retained_islands=len(rings),source_islands=all_stat['chart_count'],
    excluded_charts=sorted(set(all_stat['charts'])-set(rings)))
(OUT/'retained.json').write_text(json.dumps(stat,indent=2)+'\n')
strong='#182e44';muted='#4b6176';grey='#8a9aaa'
palette=[
    ('#bed3f2','#476d9e','躯干与颈根',2),
    ('#f3d2a8','#925a24','双臂',2),
    ('#ace1d4','#296c61','双腿',2),
    ('#d6caeb','#6a538f','足背与足底',4),
    ('#f0b7ad','#993f3a','脚趾',10)]
def kind(name):
    if 'Arm' in name:return 1
    if 'Leg' in name:return 2
    if 'Toe' in name:return 4
    return 3 if '_' in name else 0

S=2
W,H=2880,2048
im=Image.new('RGB',(W*S,H*S),'#f5f7f9')
pen=ImageDraw.Draw(im)
def box(x,y,w,h,color,r=0):
    pen.rounded_rectangle((x*S,y*S,(x+w)*S,(y+h)*S),radius=r*S,fill=color)
def rule(x,y,x1,y1,color,width=1):
    pen.line((x*S,y*S,x1*S,y1*S),color,width=round(width*S))
@lru_cache(maxsize=None)
def face(size,bold,latin):
    path='Avenir Next.ttc' if latin else 'Hiragino Sans GB.ttc'
    idx=(0 if bold else 2) if latin else (2 if bold else 0)
    return ImageFont.truetype('/System/Library/Fonts/'+path,S*size,index=idx)
def label(x,y,text,size=32,bold=False,color=strong,anchor='lm',latin=False,halo=0):
    pen.text((x*S,y*S),text,font=face(size,bold,latin),fill=color,anchor=anchor,
        stroke_width=halo*S,stroke_fill='#f6f8fa')
def polypath(data,color,w=1):
    p=[tuple(x) for x in np.rint(data*S).astype(int)]
    pen.line(p,color,width=round(w*S),joint='curve')
def segment_set(data,indices,color,w):
    z=np.rint(data*S).astype(int)
    for i in indices:
        pen.line([tuple(z[a[i]]),tuple(z[b[i]])],color,width=round(w*S))
def transform(pt,start,d):
    return np.array(start)+np.array([1,-1])*d*pt

# 坐标表
x,y,d=107,214,1700
label(82,72,'E02    /    BODY UV',27,True,'#376a70',latin=True)
label(80,139,'标准身体 · UV 展开',59,True)
label(x+d,143,'保留面   /   控制网格与岛边界',30,False,muted,'rm')
box(x,y,d,d,'#ffffff')
for i in range(17):
    c='#dae2e8' if i%4==0 else '#edf1f5'
    rule(x,y+i*d/16,x+d,y+i*d/16,c,1.4)
    rule(x+i*d/16,y,x+i*d/16,y+d,c,1.4)
for i in range(5):
    v=i/4
    label(x+v*d,y+d+36,f'{v:.2f}',22,False,muted,'mm',True)
    label(x-16,y+(1-v)*d,f'{v:.2f}',22,False,muted,'rm',True)
draw=transform(pts,(x,y+d),d)
for name,ii in rings.items():
    q=draw[a[ii]]
    fill,edge,_,_=palette[kind(name)]
    pen.polygon([tuple(x) for x in np.rint(q*S).astype(int)],fill=fill)
segment_set(draw,inner,'#8298a8',.65)
for name,ii in rings.items():
    q=draw[a[ii]]
    fill,edge,_,_=palette[kind(name)]
    polypath(np.vstack((q,q[0])),edge,2)
    if name in ['Trunk','L_Arm','R_Arm','L_Leg','R_Leg']:
        tag={'Trunk':'躯干','L_Arm':'左臂','R_Arm':'右臂','L_Leg':'左腿','R_Leg':'右腿'}[name]
        center=(q.min(0)+q.max(0))/2
        label(*center,tag,34,True,strong,'mm',halo=3)
    elif name=='Neck':
        label(558,688,'颈根',20,True,strong,'mm',halo=2)
    elif name.endswith(('Sole','Dorsal')):
        tag=('左' if name[0]=='L' else '右')+('足底' if name.endswith('Sole') else '足背')
        label(*q.mean(0),tag,22,True,strong,'mm',halo=2)
label(108,2002,'+U  →      +V  ↑',25,False,muted)
label(1807,2002,'图中保留身体自身的颈根区域，不含独立手部、上颈和接续带。',25,False,muted,'rm')

# 分区与验证数字
u=1890
rule(u-30,74,u-30,1990,'#d6e0e7',2)
label(u+20,75,'01   /   保留范围',29,True,'#376a70')
label(u+20,147,'原始 23 岛，拼接后保留 20 岛',43,True)
label(u+20,226,'移除颈端封口与双腕封口，原坐标保持不变。',32,False,muted)
for i,(fill,edge,title,n) in enumerate(palette):
    yy=315+61*i
    box(u+22,yy-13,34,26,fill,5)
    label(u+84,yy,title,32,False,strong)
    label(2784,yy,f'{n} 岛',30,True,edge,'rm')
rule(u+20,620,2788,620,'#d6e0e7',2)
label(u+20,687,'02   /   全量检查',29,True,'#376a70')
for xx,num,tag in [(u+20,f"{len(uv):,}","三角面"),(u+367,f"{stat['sum_signed_area']:.2%}","图集占用"),(u+679,"0","重叠对数")]:
    label(xx,783,num,57,True,strong,latin=True)
    label(xx,845,tag,28,False,muted)
label(u+20,928,f"复核 {stat['strict_bbox_candidates']:,} 对三角形，未见倒置、退化或重叠。",30,False,muted)
rule(u+20,996,2788,996,'#d6e0e7',2)

# 左足第一趾在 UV 边界的两股重复边，按控制面相邻关系识别横缝和纵缝。
label(u+20,1057,'03   /   趾端拆缝',29,True,'#376a70')
label(u+20,1123,'每趾独立，趾背连续',43,True)
box(u+20,1182,880,543,'#ffffff',18)
ii=rings['L_Toe1']
src=pts[a[ii]]
scale=min(618/np.ptp(src[:,0]),446/np.ptp(src[:,1]))
big=transform(pts,(u+372,1450),scale)-np.array([1,-1])*scale*(src.min(0)+src.max(0))/2
outline=big[a[ii]]
pen.polygon([tuple(x) for x in np.rint(outline*S).astype(int)],fill='#f7dcd6')
toe_inner=inner[(parent[inner//3]>=2480)&(parent[inner//3]<2572)]
segment_set(big,toe_inner,'#bd9d99',1.2)
polypath(np.vstack((outline,outline[0])),'#9e6762',2.4)
# 缝的两岸对应同一 3D 边，图上不凭手绘推断。
m=f.ravel()[ii]
n=f[:,[1,2,0]].ravel()[ii]
key=np.minimum(m,n).astype(np.int64)*len(inp['v'])+np.maximum(m,n)
order=np.argsort(key)
_,start,count=np.unique(key[order],return_index=True,return_counts=True)
rep=start[count==2]
assert count.max()==2
one,two=ii[order[rep]],ii[order[rep+1]]
dist=np.abs(parent[one//3]-parent[two//3])
assert set(dist.tolist())=={1,8}
for value,col in [(1,'#1674a2'),(8,'#c43831')]:
    segment_set(big,np.r_[one[dist==value],two[dist==value]],col,5)
label(2750,1681,'左足第一趾 · 局部放大',25,False,muted,'rm')
for x0,col,text in [(u+40,'#1674a2','趾腹纵缝'),(u+428,'#c43831','趾端横缝')]:
    rule(x0,1786,x0+77,1786,col,6)
    label(x0+101,1786,text,31,True,col)
label(u+20,1881,'沿趾腹纵向展开，在趾端转为 T 形短缝。',32,False,strong)
label(u+20,1944,'这样能分散趾尖拉伸，避免相邻趾面重叠。',32,False,muted)
# 双倍栅格绘制数值图，输出 2880 × 2048。
im.resize((W,H),Image.Resampling.LANCZOS).save(OUT/'overview.png')
print(stat)
