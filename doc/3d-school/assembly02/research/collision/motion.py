"""Map measured rigid-angle samples. Positions are ordered categories, not interpolated."""
import plate as p
from PIL import Image,ImageDraw
from pathlib import Path
import json,argparse

def draw(data,dst):
    W,H=2300,1370
    p.canvas=Image.new('RGB',(W*p.SS,H*p.SS),p.BG)
    p.draw=ImageDraw.Draw(p.canvas)
    p.text(62,67,'转头、俯仰与歪头时的几何接触',47,p.FG,bold=True)
    p.text(2230,68,'A02    /    刚性姿态抽查      ·      不含物理模拟',29,p.TEXT,'rm')
    rows=data['rotations']
    angles=sorted(set(abs(r['angle'])for r in rows))
    assert len(angles)==17 and len(rows)==102
    pivot=',  '.join(f'{v:.3f}' for v in data['pivot'])
    p.text(65,147,f'以颈部 ( {pivot} ) BU 为转轴中心。身体固定，整个头部相对正姿旋转。每个圆点代表一个实测姿态。',29,p.TEXT)
    p.rect(50,221,2200,880)
    blue=p.ACCENT
    alert='#B23D45'
    ochre='#9B6000'
    p.text(90,284,'相对角度',29,p.FG,bold=True)
    left=405;step=78
    for i,a in enumerate(angles):p.text(left+i*step,284,f'{a:g}°',26,p.TEXT,'mm')
    p.text(1752,283,'首次检出相交的样本',28,p.FG,bold=True)
    p.line(90,326,2205,326,p.GUIDE)
    codes={'R / shawl':'右鬓发与披肩','L / shawl':'左鬓发与披肩','L / braid_a':'左鬓发与编绳','R / ribbon_R':'右鬓发与垂带','L / ribbon_L':'左鬓发与垂带','hair / neck':'发区与颈部'}
    codes.update({'hair / collar':'后发与翻领','R / host':'右鬓发与衣身','L / host':'左鬓发与衣身','R / braid_a':'右鬓发与编绳','R / braid_b':'右鬓发与编绳','L / braid_b':'左鬓发与编绳','R / collar':'右鬓发与翻领','L / collar':'左鬓发与翻领','face / collar':'下颌与翻领'})
    for i,(axis,s,name) in enumerate([('z',-1,'往右转'),('z',1,'往左转'),('y',-1,'抬头'),('y',1,'低头'),('x',1,'往右歪头'),('x',-1,'往左歪头')]):
        y=392+i*108
        p.text(92,y,name,30,p.FG,bold=True)
        p.text(332,y,('+' if s==1 else '−')+axis.upper(),25,p.TEXT,'rm')
        row=[r for r in rows if r['axis']==axis and r['angle']*s>0]
        assert [abs(r['angle']) for r in row]==angles
        first=None
        for j,r in enumerate(row):
            hits=r['unwanted_contacts']
            other=set(hits)-{'hair / neck'}
            x=left+j*step
            if not hits:p.disk(x,y,16,blue)
            elif not other:p.disk(x,y,16,ochre)
            else:
                p.disk(x,y,16,alert)
                if 'hair / neck' in hits:
                    p.disk(x,y,10,'white');p.disk(x,y,8,ochre)
            if hits and first is None:
                desc=codes[next(iter(hits))]
                if {'L / shawl','R / shawl'}<=set(hits):
                    desc='双鬓与披肩'
                elif {'L / host','L / shawl'}<=set(hits):
                    desc='左鬓与衣身、披肩'
                elif {'R / host','R / shawl'}<=set(hits):
                    desc='右鬓与衣身、披肩'
                first=(abs(r['angle']),desc)
        if first:
            p.text(1752,y,f'{first[0]:g}°',29,alert if first[1]!='发区与颈部' else ochre,bold=True)
            p.text(1877,y,first[1],29,p.FG)
        else:p.text(1752,y,'≤10° 内未检出',28,p.FG)
        if i in (1,3,5):p.line(90,y+54,2205,y+54,p.GUIDE)
    for x,c,s in [(110,blue,'未见意外相交'),(588,alert,'头发与衣物相交'),(1120,ochre,'发区与颈部相交'),(1653,alert,'衣物、颈部均相交')]:
        p.disk(x,1039,15,c)
        if x==1653:p.disk(x,1039,10,'white');p.disk(x,1039,8,ochre)
        p.text(x+34,1039,s,27,p.TEXT)
    keep=sum(1 for r in rows if r['face_neck_contacts'])
    assert not any(p['contacts'] for k,a in data['static'].items() for n,p in a.items() if (k,n)!=('face','neck'))
    p.text(60,1179,f'静态正姿未见上述相交。发区按内嵌分区图判定，含耳后凹腔内壁。下颌与颈部皮肤在 {keep} / 102 个样本中保持接触。',29,p.FG)
    p.text(60,1254,'角度按角色自身左右标记，列间距不代表角度大小。只抽查单轴姿态，不推断连续动作范围。绑定阶段需要单独处理颈部和发束变形。',28,p.TEXT)
    p.canvas.resize((W,H),Image.Resampling.LANCZOS).save(dst)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input',nargs='?',type=Path,default=p.ROOT/'final.json')
    parser.add_argument('--out',type=Path,default=p.ROOT/'motion.png')
    args=parser.parse_args()
    draw(json.loads(args.input.read_text()),args.out)
