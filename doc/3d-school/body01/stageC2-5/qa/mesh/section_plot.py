"""Real cuts of the assembled clothing parts. No source textures or pictures are used."""
from carrier import *
from diagram import cut,paths
from draw_sections import Plot,red,ink,muted,outline,tint,subprocess
from sections import ray

COLORS={
    'carrier':(0xDAE7EB,0x46616F),
    'stand':(0xDF7982,0x8A2A3A),
    'knot':(0xAC4057,0x68213B),
    'blade':(0xAC4057,0x68213B),
    'collar':(0xF7C5D4,0x943758),
    'gold':(0xF0B650,0x8D5015),
    'binding':(0x596277,0x23324A),
    'seat':(0xB8A7DE,0x503374),
    'tailR':(0xDF7982,0x8A2A3A),
    'tailL':(0xDF7982,0x8A2A3A),
    'mantle':(0xFFE2A1,0xAB6619),
    'cord':(0x843E58,0x56152C)
}
def render(page):
    source=(BODY/'stageC2/geometry/plot.swift').read_text().replace('URL(fileURLWithPath:#filePath).deletingLastPathComponent()', 'URL(fileURLWithPath:FileManager.default.currentDirectoryPath)')
    assert '#filePath' not in source
    subprocess.run(['swift','-e',source],input=json.dumps([page.data]).encode(),check=True,cwd=D)

def cross(sources,spec):
    out=[{} for _ in spec]
    for name,obj in sources.items():
        geom=cut(obj)
        for k,(mode,level) in enumerate(spec):
            coord={'x':0,'y':1,'z':2}[mode]
            if obj.p[:,coord].min()>=level or obj.p[:,coord].max()<=level:continue
            if mode=='z':loops=geom.horizontal(level)
            elif mode=='x':loops=geom.plane((1.,0.,0.),level,(0.,1.,0.),(0.,0.,1.))
            else:loops=geom.side(level)
            out[k][name]=loops
    return out

def panel(P,cuts,box,ctr,scale,direction=1):
    x,y,width,height=box
    xy=lambda a,b:(x+width/2+scale*(a-ctr[0]),y+height/2+direction*scale*(b-ctr[1]))
    for name,loops in cuts.items():
        fill,edge=COLORS[name.split('.')[0]]
        paths(P,loops,xy,box,fill,edge,2.7)
    return xy

def legend(P,items,y):
    x=64
    for name,label in items:
        fill,edge=COLORS[name]
        P.box(x,y-15,46,30,edge);P.box(x+2,y-13,42,26,fill)
        P.label(x+60,y,label,27,ink,True)
        x+=118+len(label)*29


def run():
    pa=json.loads((D/'p5_c7b042e3399a.json').read_text())
    parts,files=add_parts([STAGE/v['file'] for v in pa['inputs'].values()])
    assert all(files[str((STAGE/v['file']).relative_to(BODY))]==v['sha256'] for v in pa['inputs'].values())
    spec=[('y',.01410),('y',.00051),('y',.00769),('x',.03301)]
    body,rec=assemble()
    out=cross({'carrier':body,**parts},spec)
    del body
    P=Plot('sections_P5',2100,2048,'P5   红魔校服上身截面','四个实测切面    /    单位 BU')
    legend(P,[('carrier','衣身与颈部'),('collar','翻领'),('stand','系带与垂带'),('knot','领结与领带'),('mantle','披肩'),('binding','内贴边'),('cord','编绳'),('seat','承托'),('gold','圆扣')],161)
    cells=[
      ('翻领的回折',(.0665,.921),22100,'翻领与领座由同一曲面折回，顶端的弧形连接连续。','翻领至衣身最小 0.000361。'),
      ('系带、领结与领带',(.067,.913),18300,'浅红为领下系带，深红为领结及下垂的领带。','系带至领结最小 0.000213，领带至衣身最小 0.000273。'),
      ('圆扣背面与承托',(.098,.843),18400,'淡紫区域是圆扣后的承托，位于披肩与扣面之间。','承托至圆扣最小 0.000140，至披肩最小 0.000280。'),
      ('左肩贴边与编绳',(.139,.803),22200,'灰色贴边向内折回，两股编绳沿披肩下缘交织。','贴边至编绳最小 0.000273，两股间最小 0.000070。')]
    for k,(title,center,scale,note,dist) in enumerate(cells):
        x=56+(k%2)*1006;y=218+(k//2)*855
        P.box(x,y,982,831)
        P.label(x+37,y+54,title,36,ink,True)
        P.label(x+949,y+54,'%s = %.5f'%(spec[k][0].upper(),spec[k][1]),28,muted,False,1)
        panel(P,out[k],(x+36,y+107,910,544),center,scale,-1)
        P.scale(x+42,y+684,.005,scale)
        P.label(x+946,y+685,'上方为头顶     '+('朝前 →' if k<3 else '角色左侧 →'),24,muted,False,1)
        P.label(x+36,y+742,note,28,ink,True,0,918)
        P.label(x+36,y+792,dist,27,muted,False,0,918)
    P.label(56,1951,'每条轮廓均取自网格与切平面的交线，未夸大厚度或间距。颜色用于区分零件，各图取景尺度不同。',28,ink,True)
    P.label(56,2004,'标注的最小值来自各部件完整表面之间的测量，最近点可能位于切面之外。仅检查静态姿态。',26,muted)
    render(P)

if __name__=='__main__':run()
