"""Scale-preserving sections directly through the actual triangle surfaces."""
from waist_check import *
import subprocess
from draw_sections import Plot,ink,muted,red
PAL={
 'carrier':(0xD1E5E9,0x326875,'校服与衣襟'),
 'strap':(0xBA7457,0x68372B,'带身'),
 'tab':(0x855237,0x482713,'内折衬'),
 'frame':(0xB9C5DC,0x354868,'扣框'),
 'pin':(0xF2BA6B,0x734817,'扣针'),
 'hinge':(0x9985BE,0x46336C,'铰座')}
def render(page):
    swift=(BODY/'stageC2/geometry/plot.swift').read_text().replace(
        'URL(fileURLWithPath:#filePath).deletingLastPathComponent()',
        'URL(fileURLWithPath:FileManager.default.currentDirectoryPath)')
    assert '#filePath' not in swift
    subprocess.run(['swift','-e',swift],input=json.dumps([page.data]).encode(),check=True,cwd=D)
def slice_all(meshes,planes):
    out=[{} for _ in planes]
    for name,mesh in meshes.items():
        geom=cut(mesh)
        for k,(axis,value) in enumerate(planes):
            idx='xyz'.index(axis)
            if not mesh.p[:,idx].min()<value<mesh.p[:,idx].max():continue
            if axis=='z':loops=geom.horizontal(value)
            elif axis=='x':loops=geom.plane((1.,0.,0.),value,(0.,1.,0.),(0.,0.,1.))
            else:loops=geom.side(value)
            out[k][name]=loops
    return out
def draw(P,chart,rect,center,scale,sign=1):
    x,y,w,h=rect
    proj=lambda a,b:(x+w/2+scale*(a-center[0]),y+h/2+sign*scale*(b-center[1]))
    for name,loops in chart.items():
        fill,stroke,_=PAL[name]
        paths(P,loops,proj,rect,fill,stroke,2.3)
    return proj

def build(patch,tag):
    files=sorted((STAGE/'belt').glob('*.npz'))
    parts,inputs=load_parts(files)
    patch_sha=sha(patch)
    q,h=assembled(patch)
    old=host()[0]
    level=.68332
    before=slice_all({'carrier':old},[('z',level)])[0]
    del old
    charts=slice_all({'carrier':q,**parts},[('z',level),('x',.08198),('y',-.00894)])
    front,hole,tip=charts
    mid=.00025
    tip_gap=ray(front['pin'],-.00894)[-1]-ray(front['tab'],-.00894)[0]
    s=ray(front['strap'],mid)
    t=ray(front['tab'],mid)
    assert len(s)==len(t)==2 and len(ray(before['carrier'],mid))==2
    assert not len(ray(front['strap'],-.00894)) and len(ray(front['pin'],-.00894))==2
    hole_width=np.ptp(hole['strap'][1],axis=0);metal=np.ptp(hole['pin'][0],axis=0)
    assert len(hole['strap'])==2 and len(hole['pin'])==1 and (hole_width>metal).all()
    P=Plot(tag,2100,2460,'腰带与银扣   /   网格截面','C2-5b     同一中性站姿    ·    单位 BU')
    x=57
    for name in ('carrier','strap','tab','frame','pin','hinge'):
        if name not in front:continue
        fill,edge,label=PAL[name]
        P.box(x,145,48,29,edge);P.box(x+2,147,44,25,fill)
        P.label(x+61,159,label,28,ink,True);x+=126+len(label)*31
    P.label(2040,159,'白色代表间隙，颜色仅区分网格。',27,muted,False,1)
    rows=[('C25    原腰带',before,'扣框、带身和衣身仍在同一个连续表面。中央只切到一层前表面，角色右侧扣下有小空腔。'),
          ('C25b    独立带身与扣件',front,'带身两端藏入衣襟。腰带中央厚 %.6f，内折衬厚 %.6f，沿 X 测量。'%(s[0]-s[1],t[0]-t[1]))]
    scale=15600
    for k,(title,loops,note) in enumerate(rows):
        y=211+k*566
        P.box(56,y,1988,542);P.label(93,y+52,title,36,ink,True)
        P.label(2005,y+52,'水平切面    Z = %.5f    ·    下方为前，左为角色右侧'%level,27,muted,False,1)
        xy=draw(P,loops,(94,y+103,1912,336),(0,.0825),scale)
        P.scale(96,y+490,.010,scale);P.label(2006,y+490,note,27,ink,True,1,1570)
    # Pin and punched hole, two independently scaled close-ups.
    for idx,(title,data,center,k,cap,txt,note) in enumerate([
      ('带孔与扣针',hole,(-.00894,.68325),118000,'X = 0.08198',
       '孔壁横向间距 %.6f，扣针横宽 %.6f。'%(hole_width[0],metal[0]),
       '沿 X 剖开，剖面内的孔边与针身之间留有间隙。'),
      ('针尖与内折衬',tip,(.08225,.68325),85000,'Y = −0.00894',
       '沿 Y 剖开，针尖穿入带孔，后方另有一层内折衬。',
       '在本图横切位置，针尖至内折衬的轴向间隙为 %.6f。'%tip_gap)]):
        x=56+1006*idx;y=1343
        P.box(x,y,982,794)
        P.label(x+35,y+54,title,36,ink,True)
        P.label(x+948,y+54,cap,28,muted,False,1)
        draw(P,data,(x+35,y+105,912,474),center,k,-1)
        P.scale(x+35,y+618,.001,k)
        P.label(x+947,y+618,'上方为头顶     '+('角色左侧 →' if not idx else '朝前 →'),24,muted,False,1)
        P.label(x+35,y+677,txt,27,ink,True,0,912);P.label(x+35,y+729,note,26,muted,False,0,912)
    P.box(56,2161,1988,240)
    P.label(92,2214,'如何读这张图',32,ink,True)
    P.label(92,2272,'上下两张横切图用相同平面与倍率。下排为局部放大，轮廓均来自三角网格与切平面的交线。',28,ink)
    P.label(92,2332,'中央厚度取 Y = +0.00025。各图只显示切面经过的部分。静态留缝不能保证未来动作时也有足够间隙。',27,muted)
    assert sha(patch)==patch_sha and all(sha(STAGE/name)==h for name,h in inputs.items())
    render(P)
    (D/(tag+'.json')).write_text(json.dumps(dict(inputs=inputs,patch=sha(patch),z=level,center_y=mid,
      hole_extent_yz=hole_width.tolist(),pin_extent_yz=metal.tolist(),
      tip_gap_x=float(tip_gap),center_strap_thickness_x=float(s[0]-s[1]),center_tab_thickness_x=float(t[0]-t[1])),indent=2)+'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('patch',type=Path)
    ap.add_argument('--tag',default='waist_sections')
    a=ap.parse_args()
    assert a.tag.replace('_','').isalnum()
    build(a.patch.resolve(),a.tag)

