"""Section plot generated directly from the three meshes and the R/L placements."""
from inspect_surfaces import *
from check import Cuts
from actual import actual_body, local_hand
from draw_sections import Plot,ink,red,muted,outline,tint
skin,skin_line=0xF5C7AA,0x995034
glove,glove_line=0x63445C,0x452939
def cut(obj):
    p=obj.p
    ix=np.lexsort((p[:,2],p[:,1],p[:,0]))
    first=np.r_[True,(p[ix[1:]]!=p[ix[:-1]]).any(1)]
    index=np.empty(len(p),dtype=np.uint32);index[ix]=first.cumsum()-1
    f=index[obj.f]
    ok=(f[:,0]!=f[:,1])&(f[:,1]!=f[:,2])&(f[:,2]!=f[:,0])
    return Cuts(p[ix[first]].astype(float),f[ok])

def paths(P,loops,xy,rect,color,edge,width):
    P.op('clip',ink,*rect)
    P.op('cut',color,width,edge,paths=[np.column_stack(xy(*p.T)).round(4).tolist() for p in loops])
    P.op('endclip',ink)

def run():
    cuff=ROOT/'cuff/body.npz';gf=ROOT/'records/glove.npz'
    assembly=ROOT/'records/assembly.json'
    ainfo=json.loads(assembly.read_text())
    assert sha(gf)==ainfo['glove_sha256']=='11ac99694557048e82918ef7813c155caaca5a80496dd651eee3638bd7ea2df9'
    rec=json.loads((D/('actual_'+sha(assembly)[:10]+'.json')).read_text())
    assert rec['inputs']['glove.npz']==sha(gf) and rec['inputs']['body.npz']==sha(cuff)
    cfg=json.loads((ROOT/'fit/placement.json').read_text())
    P=Plot('sections_G02',2100,2070,'G02   右手指孔与两侧袖里','实测网格截面    /    静态装配')
    for x,c,lab in [(57,skin,'手与前臂'),(303,glove,'手套'),(500,tint,'校服与袖里')]:
        P.box(x,150,40,30,c)
        P.label(x+57,165,lab,28,ink,True)
    P.label(2040,165,'白色表示空隙。下方标注距离来自全表面搜索，最近点可在切面之外。',26,muted,False,1)
    P.box(56,224,1988,686)
    P.label(96,274,'右手横切',34,ink,True)
    P.label(2006,275,'Z = 0.23710  /  手模原始单位    ·    从腕端看向指尖，下方为手背',27,muted,False,1)
    h=load_hand();g=load_glove(gf)
    hc=cut(h);gc=cut(g)
    plane=.2371
    hp=sorted(hc.horizontal(plane),key=lambda a:a[:,0].mean())
    gp=gc.horizontal(plane)
    assert len(hp)==4 and len(gp)==5
    # Uniform physical scale within the transverse section.
    xy=lambda y,x:(1277+y*6010,527+(x-.023)*6010)
    region=[85,302,1930,532]
    paths(P,gp,xy,region,glove,glove_line,2)
    paths(P,hp,xy,region,skin,skin_line,2)
    for i,loop in enumerate(hp):
        x,y=xy(*((loop.min(0)+loop.max(0))*.5))
        P.label(x,y,['小指','无名指','中指','食指'][i],29,ink,True,.5)
    P.label(96,864,'此处无名指与中指之间已有布料相连，三指内侧仍各有净空。小指开口更靠腕侧。',27,ink,True)
    P.scale(1610,864,.03,6010)
    del hc,gc,h,g
    slots={}
    body,_=actual_body(cuff)
    C=cut(body)
    for s in ('R','L'):
        a=cfg[s]
        slots[s]=C.plane(a['axis_toward_thumb'],0.,a['axis_dorsal'],a['axis_ascending'],a['fitted_wrist'])
    del C,body
    h,_=local_hand();g=load_glove(gf)
    for i,(s,m) in enumerate(fit().items()):
        a=cfg[s]
        def profile(obj):
            mat=ainfo['transform'][s]['hand' if obj is h else 'glove']
            c=cut(obj.placed(s,np.array(mat)))
            return c.plane(a['axis_toward_thumb'],0.,a['axis_dorsal'],a['axis_ascending'],a['fitted_wrist'])
        limb=profile(h);cloth=profile(g)
        x=56+1006*i
        P.box(x,934,982,973)
        P.label(x+37,988,'角色'+('右' if s=='R' else '左')+'腕纵剖',35,ink,True)
        P.label(x+949,988,'肘方向 ↑     手背方向 →',27,muted,False,1)
        k=5950
        xy=lambda a,b:(x+491+k*a,1612-k*b)
        region=[x+35,1044,912,729]
        paths(P,slots[s],xy,region,tint,outline,3)
        paths(P,cloth,xy,region,glove,glove_line,2)
        paths(P,limb,xy,region,skin,skin_line,2)
        P.label(x+41,1826,'裸手及前臂 → 新袖里',26,ink,True)
        P.label(x+333,1826,'%.6f BU'%rec[s]['hand_sleeve']['lining']['min_gap_BU'],27,outline,True)
        P.label(x+41,1871,'手套 → 原袖口',26,ink,True)
        P.label(x+333,1871,'%.6f BU'%rec[s]['glove_sleeve']['retained']['min_gap_BU'],27,outline,True)
        P.scale(x+659,1850,.020,k)
    P.label(56,1962,'手套与皮肤的全表面最小净距左右均约 0.00019575 BU。五个指孔与腕口的包边各自形成独立环带。',29,ink,True)
    P.label(56,2018,'两幅纵剖等尺度，切平面经过各自腕心。测量未涉及握拳、张指或转腕时的动态碰撞。',26,muted)
    source=(BODY/'stageC2/geometry/plot.swift').read_text().replace('URL(fileURLWithPath:#filePath).deletingLastPathComponent()', 'URL(fileURLWithPath:FileManager.default.currentDirectoryPath)')
    assert '#filePath' not in source
    subprocess.run(['swift','-e',source],input=json.dumps([P.data]).encode(),check=True,cwd=D)
if __name__=='__main__':run()

