"""A01 static colour review. Run with python3 -B final.py after the Cycles renders."""
from pathlib import Path
from trial import *
from subprocess import run
from hashlib import sha256
import tempfile


def collect(shots,transform,ident,view,omit=()):
    shot=shots[ident]
    path=ASSEMBLY/'review/color'/(ident+'.png')
    with Image.open(path) as im:
        assert im.size==(shot['w'],shot['h']), (path,im.size,shot)
    cam=dict(type='ORTHO',m=shot['m'],ortho_scale=shot['scale'],shift_x=0,shift_y=0)
    sample=sample_frame(path,cam,view,transform,omit)
    sample['camera']=cam
    return sample


def datatable(head,body,ref):
    rows=[]
    areas=(
        ('面部向光处','face_lit'),('右颊','cheek_R'),('左颊','cheek_L'),
        ('下巴','chin'),('颈根','neck_base'),('右手手指','hand_R'),
        ('左手手指','hand_L'),('右腿裙下','leg_R'),('左腿裙下','leg_L'),('绷带上方亮带','leg_lit'),
    )
    for area,key in areas:
        group = head if key in {'face_lit','cheek_R','cheek_L','chin','neck_base'} else body
        diff = group['change_vs_ref'][key]
        p = group['spots'][key]
        baseline = ref[diff['ref']]['spots'][key]
        rows.append(dict(label=area,before=baseline,now=p,dE=diff['delta_E76'],source=group['source']))
    profile=[]
    for name,dz in [('下巴','-0.0060'),('颏缘','-0.0015'),('颏下','0.0030'),('颈中','0.0120'),('领口上方','0.0210')]:
        p=head['chin_scan'][dz]
        profile.append(dict(label=name,now=p,source=head['source'],offset=float(dz)))
    notes=['ΔE76 越小，颜色越接近。','合体后下巴遮光，颈部材质也有调整。','因此颈根比单独展示时偏暗。']
    footer='原图取自 D02 与 C26B。合体取自 A01 半身及全身正面。色块为局部 sRGB 中位数，坐标与取样窗口见 final.json。'
    return dict(rows=rows,profile=profile,notes=notes,footer=footer)


def draw(data,dest):
    with tempfile.TemporaryDirectory(dir=HERE) as td:
        td=Path(td)
        (td/'chart.json').write_text(json.dumps(data,ensure_ascii=False))
        run(['clang++','-std=c++17','-fobjc-arc','-framework','Cocoa','-framework','ImageIO',str(HERE/'chart.mm'),'-o',str(td/'draw')],check=True)
        run([str(td/'draw'),str(td/'chart.json'),str(dest)],check=True)
    # Validate that the displayed swatches match their measured sRGB values.
    with Image.open(dest) as im:
        for i,row in enumerate(data['rows']):
            for x,key in [(432,'before'),(735,'now')]:
                c=im.getpixel((x,415+72*i))[:3]
                assert list(c)==row[key]['rgb'],(c,row[key]['rgb'])
        for i,row in enumerate(data['profile']):
            c=im.getpixel((1520,464+88*i))[:3]
            assert list(c)==row['now']['rgb'],(c,row['now']['rgb'])


def final():
    shots={s['id']:s for s in json.loads((RECORDS/'shots.json').read_text())}
    transform=np.array(json.loads((RECORDS/'transforms.json').read_text())['fit'])
    ref=json.loads((HERE/'baseline.json').read_text())['shots']
    measurements={}
    for key in ['front','half_front']:
        measurements[key]=collect(shots,transform,key,'front',omit=('neck','neck_side','cord','shawl'))
    result=datatable(measurements['half_front'],measurements['front'],ref)
    for row in result['rows']:
        print(row['label'],row['before']['hex'],row['now']['hex'],row['dE'],row['now']['xy'])
    for row in result['profile']:
        print(row['label'],row['now']['hex'],row['now']['Lab'][0],row['now']['xy'])
    draw(result,HERE/'skin.png')
    result.update(transform=transform.tolist(),images=measurements,chart_sha256=sha256((HERE/'skin.png').read_bytes()).hexdigest())
    (HERE/'final.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    final()
