"""Compare the same face, hand and leg patches after repositioning D02."""
from pathlib import Path
import json,numpy as np,sys,hashlib,tempfile,subprocess
from PIL import Image
ROOT=Path(__file__).resolve().parent
A=ROOT.parents[1]
OLD=A.parent/'assembly01/research/material'
sys.path.insert(0,str(OLD))
from trial import sample_frame,CAMS
from sample import delta
def sha(file):return hashlib.sha256(file.read_bytes()).hexdigest()
def load(file):return json.loads(file.read_text())
def draw(data,dest):
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        td=Path(td)
        (td/'chart.json').write_text(json.dumps(data,ensure_ascii=False))
        subprocess.run(['clang++','-std=c++17','-fobjc-arc','-framework','Cocoa','-framework','ImageIO',str(ROOT/'chart.mm'),'-o',str(td/'draw')],check=True)
        subprocess.run([str(td/'draw'),str(td/'chart.json'),str(dest)],check=True)
    with Image.open(dest) as im:
        for i,row in enumerate(data['rows']):
            for x,key in [(432,'before'),(735,'now')]:
                assert list(im.getpixel((x,415+72*i))[:3])==row[key]['rgb']
        for i,row in enumerate(data['profile']):
            assert list(im.getpixel((1520,464+88*i))[:3])==row['now']['rgb']
def main(label):
    final=label=='A02'
    folder=A/'review/color' if final else A/'research'/label
    if final:
        shots={s['id']:s for s in load(A/'records/shots.json')}
        model=load(A/'records/reopened.json')['sha256']
        records={s['id']:s for s in (json.loads(line) for line in (A/'records/render.jsonl').read_text().splitlines()) if s['mode']=='color' and s['model_sha256']==model}
    transform=np.array(load(A/'records/transforms.json')['fit'])
    before=load(OLD/'final.json')
    images={}
    for key,cam in [('half_front','half'),('front','full')]:
        path=folder/(key+'.png')
        if not path.exists() and not final:continue
        camera=CAMS[cam]
        if final:
            shot=shots[key]
            assert abs(camera['ortho_scale']-shot['scale'])<1e-6 and np.allclose(camera['m'],shot['m'],atol=1e-6)
            assert sha(path)==records[key]['sha256']
        images[key]=sample_frame(path,camera,'front',transform,skip=('neck','neck_side','lock_R','lock_L','cord','shawl'))
        assert before['images'][key]['sha256']==sha(A.parent/'assembly01/review/color'/(key+'.png'))
    slots=[('面部向光处','face_lit'),('右颊','cheek_R'),('左颊','cheek_L'),('下巴','chin'),('颈根','neck_base'),
           ('右手手指','hand_R'),('左手手指','hand_L'),('右腿裙下','leg_R'),('左腿裙下','leg_L'),('绷带上方亮带','leg_lit')]
    rows=[]
    for i,(caption,slot) in enumerate(slots):
        key='half_front' if i<5 else 'front'
        if key not in images:continue
        v=images[key]['spots'][slot]
        u=before['images'][key]['spots'][slot]
        rows.append(dict(label=caption,before=u,now=v,dE=delta(v,u)['delta_E76'],source=images[key]['source']))
    profile=[]
    for name,dz in [('下巴','-0.0060'),('颏缘','-0.0015'),('颏下','0.0030'),('颈中','0.0120'),('领口上方','0.0210')]:
        group=images['half_front']
        profile.append(dict(label=name,now=group['chin_scan'][dz],source=group['source'],offset=float(dz)))
    for row in rows:print(row['label'],row['before']['hex'],row['now']['hex'],row['dE'])
    print('profile',[(p['label'],p['now']['hex'],p['now']['Lab'][0]) for p in profile])
    notes=['ΔE76 越小，两次取样的颜色越接近。','脸部按头位重新投影，身体按原机位。','颈根同时受新轮廓和遮光变化影响。']
    data=dict(rows=rows,profile=profile,notes=notes,images=images,transform=transform.tolist(),
             footer='两版均使用 Cycles 实渲。色块取自正面半身及全身的局部 sRGB 中位数，像素位置和窗口见 skin.json。')
    if final:
        data['model_sha256']=model
        draw(data,ROOT/'skin.png')
        data['chart_sha256']=sha(ROOT/'skin.png')
    (ROOT/('skin.json' if final else label+'_skin.json')).write_text(json.dumps(data,indent=1,ensure_ascii=False)+'\n')
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else 'A02')

