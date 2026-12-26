"""Render measurement plates directly from the triangle/plane intersections.
There is no source image or Blender render involved in these geometry plots.
"""
import sys
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from cuff import (WORK, OUT, E, frame, transform, subset, hand_and_shell, slice_segments,
                  contours, distance_2d)

INK = '#252b39'
MUTED = '#5d6573'
SOFT = '#919aaa'
WINE = '#92314d'
PLUM = '#494055'
BUR = '#aa495f'
PINE = '#076c65'
SAND = '#fdfbfa'
NAVY = '#4b527a'
BLUE = '#205381'
LINE = '#d7dde5'
PAPER = '#ffffff'
MINT = '#d2eeeb'
BLUSH = '#f2cdbb'
PEACH = '#a05338'
GRID = '#edf0f4'
WIDTH, HEIGHT, SS = 2880, 1760, 2

@lru_cache(None)
def typeface(size, heavy, mono):
    path = '/System/Library/Fonts/' + ('SFNSMono.ttf' if mono else 'Hiragino Sans GB.ttc')
    return ImageFont.truetype(path, size * SS, 2 if heavy and not mono else 0)


class Paper:
    def __init__(self, no, title, subtitle):
        self.im = Image.new('RGB', (WIDTH * SS, HEIGHT * SS), PAPER)
        self.draw = ImageDraw.Draw(self.im)
        self.box((86, 70, 102, 193), WINE)
        self.label((138, 96), title, 57, INK, True)
        self.label((139, 177), subtitle, 32, MUTED)
        self.label((2791, 94), 'E01  /  WRIST  '+no, 35, WINE, True, True, 'rm')
        self.label((2791, 170), '世界单位 BU', 31, MUTED, anchor='rm')
        self.line([(88, 246), (2792, 246)], LINE, 2)
        self.line([(88, 1490), (2792, 1490)], LINE, 2)
        self.line([(1440, 288), (1440, 1440)], LINE, 2)

    def label(self, xy, text, size=32, color=INK, heavy=False, mono=False, anchor='lm'):
        font = typeface(size, heavy, mono)
        p = tuple(np.rint(np.array(xy)*SS).astype(int))
        self.draw.text(p, text, font=font, fill=color, anchor=anchor)

    def box(self, xy, fill):
        self.draw.rectangle(tuple(np.array(xy)*SS), fill=fill)

    def line(self, xy, color=LINE, width=2, closed=False):
        xy = [tuple(p) for p in np.rint(np.asarray(xy)*SS).astype(int)]
        self.draw.line(xy + ([xy[0]] if closed else []), fill=color,
                       width=max(1,int(width*SS)), joint='curve')

    def circle(self, xy, size, color):
        x, y = xy
        self.draw.ellipse(tuple(np.rint(np.array([x-size,y-size,x+size,y+size])*SS).astype(int)),
                          fill=color)

    def polygon(self, xy, fill, stroke=INK, width=4):
        p = np.rint(np.asarray(xy)*SS).astype(int)
        if fill is not None:
            self.draw.polygon([tuple(q) for q in p],fill=fill)
        self.line(xy, stroke, width, True)

    def grid(self, rect, center, step):
        x1,y1,x2,y2 = rect
        x0,y0 = center
        for x in np.arange(x0 - (int((x0 - x1)/step))*step, x2, step):
            self.line([(x,y1), (x,y2)], GRID, 2)
        for y in np.arange(y0 - (int((y0 - y1)/step))*step, y2, step):
            self.line([(x1,y), (x2,y)], GRID, 2)

    def distance(self, xy, color=WINE):
        self.line(xy, PAPER, 11)
        self.line(xy, color, 6)
        for p in xy:
            self.circle(p, 11, PAPER)
            self.circle(p, 8, color)

    def legend(self, x, text, color, mode='outline'):
        y = 1568
        if mode == 'outline':
            self.line([(x,y),(x+52,y)], color, 8)
        if mode == 'distance':
            self.distance([(x,y),(x+54,y)], color)
        if mode == 'dash':
            for i in range(3):
                self.line([(x+i*21,y),(x+12+i*21,y)], color, 5)
        self.label((x+77,y), text, 32, color, True)

    def marker(self, x, y, side, label, subtitle):
        self.box((x, y-31, x+65, y+34), INK)
        self.label((x+32,y+1),side,40,PAPER,True,True,'mm')
        self.label((x+90,y),label,40,INK,True)
        self.label((x+1252,y),subtitle,31,MUTED,anchor='rm')

    def metric(self, x, y, name, value, color):
        self.label((x,y), name, 32, color, True)
        self.label((x,y+67), f'{value:.6f}', 48, color, True, True)

    def scale(self, x, y, pixels, label='0.010'):
        self.line([(x,y-12),(x,y+10),(x,y),(x+pixels,y),(x+pixels,y-12),(x+pixels,y+10)],INK,4)
        self.label((x+pixels+16,y),label,26,MUTED,mono=True)

    def axes(self, x, y):
        self.line([(x,y-68), (x,y), (x+68,y)], MUTED, 4)
        self.line([(x-7,y-58), (x,y-69), (x+7,y-58)], MUTED, 4)
        self.line([(x+58,y-7), (x+69,y), (x+58,y+7)], MUTED, 4)
        self.label((x+83,y),'X',27,MUTED,True,True)
        self.label((x,y-93),'Y',27,MUTED,True,True,'mm')

    def finish(self, filename):
        image = self.im.resize((WIDTH,HEIGHT),Image.Resampling.LANCZOS)
        image.save(OUT / filename, 'PNG', optimize=True)


def sections(hand, shell):
    report = json.loads((OUT/'remeasured.json').read_text())
    p = Paper('01', '腕口接续处的袖腔余量', 'A03 双腕同尺度截面　·　沿 H02-S 近肘端向指尖量取 0.035 BU')
    for index, (side, name) in enumerate([('R','角色右腕'),('L','角色左腕')]):
        x = 100+1360*index
        o, axes, hs, _, (sv, sf, _) = hand_and_shell(hand, shell, side)
        row=report[side]['sections'][2]
        d=row['d']
        soft, _ = slice_segments(*hs,-d)
        cloth, _ = slice_segments(sv,sf,-d)
        center = (soft.reshape(-1,2).min(0)+soft.reshape(-1,2).max(0))*.5
        inner, outer = contours(cloth)
        arm = contours(soft)[0]
        scale = 7200
        origin = np.array([x+659,833])
        project = lambda xy: origin + (xy-center)*np.array([scale,-scale])
        p.marker(x,326,side,name,f"截面中心高程   Z = {row['center'][2]:.6f}")
        p.grid((x+5,395,x+1254,1260),origin,scale*.010)
        p.polygon(project(outer),'#e1dfe7',PLUM,5)
        p.polygon(project(inner),PAPER,BUR,6)
        p.polygon(project(arm),MINT,PINE,5)
        p.line([origin-[16,0],origin+[16,0]],PINE,4)
        p.line([origin-[0,16],origin+[0,16]],PINE,4)
        p.distance(project(np.array(row['pair_local_xy'])),WINE)
        p.axes(x+42,1217)
        p.scale(x+1060,1217,scale*.010)
        p.metric(x,1338,'最短净距',row['minimum_section_distance_BU'],WINE)
        p.metric(x+394,1338,'保守下界',row['clearance_lower_bound'],MUTED)
        p.metric(x+820,1338,'最大手臂半径',row['hand_max_radius'],PINE)
    p.legend(100,'外袖边界',PLUM)
    p.legend(495,'内衬边界',BUR)
    p.legend(883,'H02-S 前臂',PINE)
    p.legend(1364,'最短净距',WINE,'distance')
    p.label((2788,1568),'局部 +X 朝手背，+Y 朝拇指',32,MUTED,anchor='rm')
    p.label((100,1667),'两侧截面均约 0.023395 × 0.029463 BU。最短净距取两条剖面曲线间的距离，保守下界取内衬最小半径减去前臂最大半径。',33,INK)
    p.finish('section.png')



def segments(p, seg, color, width=4, ymin=400, ymax=1250, dashed=False):
    for a,b in seg:
        if min(a[1],b[1])>ymax or max(a[1],b[1])<ymin:
            continue
        if dashed and int(a[0]+.33*a[1])%28>15:continue
        if a[1] < ymin or a[1] > ymax:
            a=a+(b-a)*(np.clip(a[1],ymin,ymax)-a[1])/(b[1]-a[1])
        if b[1] < ymin or b[1] > ymax:
            b=b+(a-b)*(np.clip(b[1],ymin,ymax)-b[1])/(a[1]-b[1])
        p.line([a,b],color,width)
        p.circle(a,width/2,color)
        p.circle(b,width/2,color)


def fit(hand, shell, body):
    from cuff import baked, save_json
    import hashlib
    seams=json.loads((OUT/'seam.json').read_text())
    poses=json.loads((OUT/'poses.json').read_text())
    j=json.loads((E/'records/joints.json').read_text())['joints']
    raw=np.load(OUT/'cuff.npz')
    o,axes,_,_,(sv,sf,sm)=hand_and_shell(hand,shell,'L')
    d=seams['cuff']
    assert hashlib.sha256(body['body_v'].tobytes()).hexdigest()==seams['body_sha256']
    points=(np.asarray([d['point_cuff'],d['point_other']])-o)@axes
    x=points[0]-points[1];x[2]=0;x/=np.linalg.norm(x)
    y=np.array([0.,0.,1.])
    z=np.cross(x,y)
    plane=np.stack((x,y,z),axis=1)
    offset=(points@plane)[0,2]
    assert abs((points@plane)[1,2]-offset)<1e-11
    bv=(body['body_v']-o)@axes
    bv,bf,_=subset(bv,body['body_f'],(np.linalg.norm(bv[:,:2],axis=1)<.033)&(abs(bv[:,2])<.060))
    hv=(baked(hand,'L','H')-o)@axes
    hv,hf,_=subset(hv,hand['HF'],hv[:,2]>-.110)
    gv=(baked(hand,'L','G')-o)@axes
    cv,cf=(raw['V']-o)@axes,raw['F']
    gf=hand['GF']
    pivot=np.asarray(j['wrist.L']['xyz'])
    center=(pivot-o)@axes
    p=Paper('02', '左腕纵剖与手背开口', 'E01 新前臂　·　H02-S 双手母版　·　G02 左手套　·　A03 左袖口试件')
    p.marker(100,326,'A','袖腔纵剖', '过袖口与前臂的三维最近点')
    p.marker(1460,326,'B','腕心横截', f'候选旋心高程   Z = {pivot[2]:.6f}')
    scale=7400.
    origin=np.array([805,682])
    proj=lambda xy:origin+xy*np.array([scale,-scale])
    p.grid((105,395,1354,1260),origin,scale*.010)
    sleeve,_=slice_segments(cv@plane,cf,offset)
    loops=contours(sleeve)
    for loop in loops:
        p.polygon(proj(loop),'#ebe7ed',PLUM,5)
    old,take=slice_segments(sv@plane,sf,offset)
    old=old[sm[take]==4]
    old=old[old[:,:,1].mean(axis=1)>.01519]
    segments(p,proj(old),SOFT,5,dashed=True)
    p.label((130,430),'原内衬封底',28,MUTED,True)
    near=proj(old.reshape(-1,2)[np.argmax(old.reshape(-1,2)[:,1])])
    p.line([(308,430),(356,430),near],SOFT,2)
    p.circle(near,5,SOFT)
    for v,f,ink,w in [(hv,hf,PEACH,5),(bv,bf,PINE,5),(gv,gf,NAVY,8)]:
        cut,_=slice_segments(v@plane,f,offset)
        segments(p,proj(cut),ink,w)
    short=proj((points@plane)[:,:2])
    p.distance(short,WINE)
    p.line([short.mean(0),(990,468),(1080,468)],WINE,3)
    p.label((1100,468),'最近点',29,WINE,True)
    p.label((115,850),'局部 +Z',27,MUTED)
    p.label((115,898),'向肘',27,MUTED)
    p.line([(155,806),(155,700)],MUTED,3)
    p.line([(145,712),(155,700),(165,712)],MUTED,3)
    y0=proj(np.array([0.,center[2]]))[1]
    for a in np.arange(339,1246,24):
        p.line([(a,y0),(a+13,y0)],WINE,2.5)
    p.label((1270,y0),'B',32,WINE,True,True)
    p.scale(1140,1215,scale*.010)
    p.metric(100,1338,'新前臂至袖口',d['distance_BU'],WINE)
    p.metric(518,1338,'H02-S 至袖口',poses['open']['cuff_hand']['distance_BU'],PEACH)
    p.metric(939,1338,'G02 至袖口',poses['open']['cuff_glove']['distance_BU'],NAVY)

    cen=np.array([2071,829])
    zoom=27400
    proj2=lambda xy:cen+(xy-center[:2])*np.array([zoom,-zoom])
    p.grid((1465,395,2715,1260),cen,zoom*.005)
    face,_=slice_segments(hv,hf,center[2])
    skin=contours(face)[0]
    glove,_=slice_segments(gv,gf,center[2])
    border=contours(glove)[0]
    p.polygon(proj2(skin),'#fae7dc',PEACH,4)
    p.polygon(proj2(border),'#9598c1',NAVY,4)
    p.line([cen-[16,0],cen+[16,0]],PEACH,4)
    p.line([cen-[0,16],cen+[0,16]],PEACH,4)
    p.label((cen[0],cen[1]+55),'腕心',27,PEACH,True,anchor='mm')
    gap=[q for q in border if q[0]>center[0]]
    high=min((q for q in gap if q[1]>center[1]),key=lambda q:q[1])
    low=max((q for q in gap if q[1]<center[1]),key=lambda q:q[1])
    assert high[1]-low[1]>.010
    a,b=proj2(np.array([high,low]))
    p.line([a,(2520,a[1])],WINE,3)
    p.line([b,(2520,b[1])],WINE,3)
    p.distance([(2510,a[1]),(2510,b[1])],WINE)
    p.label((2545,(a[1]+b[1])/2-27),'露肤开口',29,WINE,True)
    p.label((2545,(a[1]+b[1])/2+22),'沿局部 Y',27,MUTED)
    p.axes(1515,1217)
    p.scale(2490,1215,zoom*.005,'0.005')
    p.metric(1460,1338,'腕深 X',np.ptp(skin[:,0]),PEACH)
    p.metric(1820,1338,'腕宽 Y',np.ptp(skin[:,1]),PEACH)
    p.metric(2220,1338,'开口净宽 Y',high[1]-low[1],WINE)
    p.legend(100,'E01 前臂',PINE)
    p.legend(545,'H02-S',PEACH)
    p.legend(950,'G02',NAVY)
    p.legend(1300,'袖口试件',PLUM)
    p.legend(1810,'原内衬',SOFT,'dash')
    p.legend(2220,'三维最近点',WINE,'distance')
    p.label((100,1667),'原内衬在近肘侧封闭。试件保留袖口至环形切边的外料与里衬，让新前臂通过。横截放大显示手背开口，中心为候选腕关节。',33,INK)
    p.finish('fit.png')
    save_json('section_fit.json',dict(
        nearest_plane_basis_columns=(axes@plane).tolist(), section_d_BU=float(-center[2]),
        plane_origin=(o+offset*(axes@plane[:,2])).tolist(), max_blind_extent_BU=old[:,:,1].max(),
        wrist_center_world=pivot.tolist(), wrist_span=np.ptp(skin,axis=0).tolist(),
        opening_lips_local_xy=[high.tolist(),low.tolist()], opening_projected_width_BU=high[1]-low[1],
        opening_method='Y span of the unobstructed portion across the dorsal half-plane X > wrist X'
    ))



def motion(hand):
    from cuff import baked, rotated
    angles=json.loads((OUT/'motion.json').read_text())
    seams=json.loads((OUT/'seam.json').read_text())
    poses=json.loads((OUT/'poses.json').read_text())
    bank = {'zero':dict(cuff_body=seams['cuff'],**poses['open']),**angles['angles_deg']}
    samples = [('twist-60','−60°'),('twist-30','−30°'),('zero','0°'),('twist+30','+30°'),
               ('twist+60','+60°'),('flexion-20','−20°'),('flexion+20','+20°')]
    assert len(bank)==len(samples)
    for k in angles['angles_deg']:
        assert bank[k]['arm_hand_seam']['single_loop']
    p=Paper('03','左腕试摆时的袖口净距', '静态几何抽样　·　袖口固定，伸掌与 G02 同步试摆　·　各姿态均保留单一腕部接环')
    p.marker(100,326,'A','手背开口随前臂扭转','从手腕看向肘部')
    p.marker(1460,326,'B','袖口与各表面的最短距离','横轴为三维净距')
    wrist=np.asarray(angles['wrist'])
    elbow=np.asarray(angles['elbow'])
    axis=np.asarray(angles['positive_axis_elbow_to_wrist'])
    _,axes=frame(hand,'L')
    ux=axes[:,0]-axis*(axis@axes[:,0])
    ux/=np.linalg.norm(ux)
    uy=np.cross(axis,ux)
    rot=np.stack((ux,uy,axis),axis=1)
    for n,angle in enumerate([-60,60]):
        center=np.array([393+660*n,790])
        p.grid((108+660*n,545,680+660*n,1040),center,86)
        proj=lambda xy:center+xy*np.array([17200,-17200])
        for part,bg,fg in [('H','#fae7dc',PEACH),('G','#9598c1',NAVY)]:
            world=baked(hand,'L',part)
            f=hand[part+'F']
            # Restrict only to the cut itself. Twist is a rotation about this
            # section normal, so axial coordinates are invariant before rounding.
            v,f,_=subset(world,f,np.abs((world-wrist)@axis)<.010)
            v=(rotated(v,elbow,axis,angle)-wrist)@rot
            cut,_=slice_segments(v,f,0)
            loop=contours(cut)
            assert len(loop)==1
            p.polygon(proj(loop[0]),bg,fg,5)
        p.line([center- [8,0], center+[8,0]],INK,4)
        p.line([center- [0,8], center+[0,8]],INK,4)
        a=np.linspace(0,np.radians(angle),80)
        tip=center+138*np.stack([np.cos(a),-np.sin(a)],axis=1)
        p.line(tip,WINE,5)
        head=tip[-1]
        direction=tip[-1]-tip[-3]
        direction/=np.linalg.norm(direction)
        wing=np.array([-direction[1],direction[0]])
        p.line([head-14*direction+7*wing,head,head-14*direction-7*wing],WINE,5)
        for x in range(23,130,22):
            p.line([center+[x,0],center+[x+11,0]],SOFT,3)
        p.label(center+[0,-331],'−60°' if angle<0 else '+60°',48,WINE,True,True,'mm')
        p.label(center+[0,324],'G02 至袖口',32,NAVY,True,anchor='mm')
        result=bank[f'twist{angle:+d}']['cuff_glove']['distance_BU']
        p.label(center+[0,396],f"{result:.6f}",45,NAVY,True,True,'mm')
    p.line([(104,1263),(1356,1263)],LINE,2)
    p.label((105,1340),'扭转轴从左肘指向左腕，正向遵循世界右手系。',33,INK)
    p.label((105,1406),'图中虚线为中立位手背方向，箭头标出旋转方向。',33,MUTED)
    groups=[('cuff_body',PINE),('cuff_hand',PEACH),('cuff_glove',NAVY)]
    x0=1770
    w=914
    x=lambda q:x0+q/.022*w
    for tick in [0,.005,.010,.015,.020]:
        xp=x(tick)
        p.line([(xp,455),(xp,1294)],LINE,2)
        p.label((xp,421),f'{tick:.3f}',27,MUTED,mono=True,anchor='mm')
    p.label((1463,753),'扭转',31,MUTED,True)
    p.label((1463,1197),'屈伸',31,MUTED,True)
    for i,(key,label) in enumerate(samples):
        yc=520+111*i+65*(i>=5)
        p.label((1694,yc),label,34,INK,True,True,'rm')
        p.line([(x0,yc),(x0+w,yc)],GRID,3)
        for (item,ink),dy in zip(groups,[-22,0,22]):
            distance=bank[key][item]['distance_BU']
            assert bank[key][item]['contacts']==0
            p.line([(x0,yc+dy),(x(distance),yc+dy)],ink,10)
            p.circle((x(distance),yc+dy),8,ink)
            if key=='twist+60' and item=='cuff_body':
                p.circle((x(distance),yc+dy),15,WINE)
                p.circle((x(distance),yc+dy),8,PAPER)
                p.label((x(distance)+27,yc+dy-2),f'{distance:.6f}',26,WINE,True,True)
    p.line([(1462,1041),(2712,1041)],LINE,2)
    for i,(label,(key,ink)) in enumerate(zip(['前臂最小值','H02-S 最小值','G02 最小值'],groups)):
        p.metric(1462+i*418,1338,label,min(q[key]['distance_BU'] for q in bank.values()),ink)
    p.legend(100,'新前臂',PINE)
    p.legend(540,'H02-S',PEACH)
    p.legend(965,'G02',NAVY)
    p.label((2785,1568),'腕心横截面　·　每格 0.005 BU',32,MUTED,anchor='rm')
    p.label((100,1667),'前臂从肘向腕逐渐扭转，屈伸沿腕部候选轴分摊。正姿和六个试摆点均未碰到袖口。连续动作、蒙皮稳定性与布料滑移仍需后续验证。',32,INK)
    p.finish('motion.png')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--body',type=Path,default=WORK/'support_K.npz')
    args=parser.parse_args()
    hands=np.load(WORK/'hand.npz'); garment=np.load(WORK/'shell.npz')
    sections(hands,garment)
    fit(hands,garment,np.load(args.body))
    motion(hands)
