"""Independent, read-only sRGB measurements on reference and Blender PNGs.
Pass --record once to write metrics.json; the default check does not change it.
"""
import hashlib,json,sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import palette,silver
root=D.parents[4]
art=root/'Megumin_3D_Reference/00_live2d_originals'
suit=root/'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit'
def read(path):
    return json.loads(path.read_text())
def image(path):
    with Image.open(path) as i:return np.asarray(i.convert('RGBA'))
def patch(a,box):
    x,y,x1,y1=box
    c=a[y:y1,x:x1]
    assert c.shape==(y1-y,x1-x,4)
    return c[c[...,3]==255,:3]
def box(x,y,w,h):return (x-w,y-h,x+w,y+h)
def point(x,y):return (x-1,y-1,x+2,y+2)
def hexcolor(rgb):return '#'+bytes(np.rint(rgb).astype('uint8')).hex().upper()
def lab(rgb):
    v=np.array(rgb,dtype=float)/255
    l=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
    xyz=np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.119192,.9503041]])@l/[.95047,1.,1.08883]
    t=6./29
    x,y,z=np.where(xyz>t**3,np.cbrt(xyz),xyz/(3*t*t)+4/29)
    return np.array([116*y-16,500*(x-y),200*(y-z)])
def sample(pixels):
    return dict(n=len(pixels),median=hexcolor(np.median(pixels,axis=0)),
                p05=hexcolor(np.percentile(pixels,5,axis=0)),p95=hexcolor(np.percentile(pixels,95,axis=0)),
                clipped_any_pct=round(100*float(np.any(pixels==255,axis=1).mean()),3),
                pure_white_pct=round(100*float(np.all(pixels==255,axis=1).mean()),3))
def source_paths():
    name='Megumin (Explosive Devotion).model3.json'
    texture=read(suit/name)['FileReferences']['Textures'][0]
    assert texture=='textures/texture_00.png'
    return dict(half=art/'live2d_halfbody_front.png',full=art/'live2d_fullbody_front.png',
                legs=art/'live2d_legs_boots_highres.png',atlas=suit/texture)

def measures():
    cfg=read(D/'calibration.json')
    assert len(cfg['palette'])==22
    assert cfg['palette']==json.loads(json.dumps(palette.PALETTE))
    assert cfg['shadow']==json.loads(json.dumps(palette.SHADOW))
    assert read(D/'realtime.json').keys()==palette.PALETTE.keys()
    assert read(D/'silver_realtime.json').keys()==silver.FINISH.keys()
    files=source_paths()
    refs={k:image(p)for k,p in files.items()}
    report=dict(source={k:str(p.relative_to(root)) for k,p in files.items()},
                space='sRGB, D65, 8-bit, opaque pixels, half-open [left, top, right, bottom], CIE76',
                scope='Material proxies and isolated real metal only. Not garment or assembly approval.',
                sheet={},stack={},silver={},residual={})
    sheet=image(D/'calibration_sheet.png')
    for j,row in enumerate(cfg['order']):
        for i,key in enumerate(row):
            area=box(105+i*210,150+j*300,67,92)
            report['sheet'][f'{j+1}.{i+1}']=dict(key=key,box=area,**sample(patch(sheet,area)))
    # These boxes come from the STANDALONE shadow mockup, not from a garment.
    stack=image(D/'calibration_stack.png')
    ranges=[
      ('belt',315,150,16,12,'half',(160,360,203,385),'735A4F'),
      ('buckle',359,158,3,13,'atlas',(1135,790,1245,944),'C7BDC6'),
      ('skirt',394,281,30,49,'half',(153,397,169,441),'F5C8CD'),
      ('hem',388,402,30,8,'half',(146,457,175,464),'70534E'),
      ('thigh_L',526,470,30,30,'legs',point(125,65),'EAAF9D'),
      ('thigh_R',274,470,30,30,'legs',(96,58,215,153),'EAAF9D'),
      ('bright_R',274,528,30,11,'legs',(152,225,218,241),'FDEFE3'),
      ('wrap',274,651,26,37,'legs',(98,258,216,296),'F8F5F6'),
      ('stocking',526,653,26,47,'legs',(434,248,525,390),'594A58'),
      ('lining_shade',400,678,24,34,'atlas',(110,362,550,934),'6C2830'),
      ('motif',90,870,13,42,'full',(44,405,58,438),'E58A4B'),
      ('boot_cuff',247,978,14,12,'legs',(67,651,107,701),'826347'),
      ('lace',274,1000,2,13,'legs',point(113,739),'3F2F25'),
      ('shaft_high',274,1130,26,46,'legs',(91,759,157,888),'7B5D45'),
      ('shaft_low',274,1130,26,46,'legs',(91,759,157,888),'71553F'),
      ('sole',274,1410,34,7,'legs',point(135,1181),'3F2E22')
    ]
    for name,x,y,w,h,ref,area,hexval in ranges:
        draw=list(bytes.fromhex(hexval))
        evidence=patch(refs[ref],area)
        exact=int(np.sum(np.all(evidence==draw,axis=1)))
        method='3x3 median' if len(evidence)==9 else 'exact opaque pixel count'
        if len(evidence)==9:
            assert hexcolor(np.median(evidence,axis=0))=='#'+hexval,(name,ref,area,hexval)
        else:assert exact>0,(name,ref,area,hexval)
        rect=box(x,y,w,h)
        data=patch(stack,rect)
        med=np.median(data,axis=0)
        report['stack'][name]=dict(source=ref,ref_box=area,ref='#'+hexval,method=method,exact_px=exact,box=rect,
            **sample(data),deltaE76=round(float(np.linalg.norm(lab(med)-lab(draw))),2))
    for variant in ('trial02','calibration'):
        pixels=image(D/(variant+'_stack.png'))[461:479,249:300,:3].astype(float)
        neighbors=(pixels[2:,1:-1]+pixels[:-2,1:-1]+pixels[1:-1,2:]+pixels[1:-1,:-2])/4.
        residual=pixels[1:-1,1:-1]-neighbors
        report['residual'][variant]=dict(box=[249,461,300,479],rgb_std=np.std(residual,axis=(0,1)).round(2).tolist())
    # Fixed interior patches of the real buckle in the three isolated views.
    # Deliberately exclude background, leather and bevel transition pixels.
    views={'belt':{'left':(207,124,265,193),'right':(610,144,674,320),'top':(352,92,563,118),
                   'tongue':(269,213,343,220)},
           'buckle':{'left':(225,208,277,265),'right':(625,138,675,334)},
           'side':{'left':(201,232,222,268),'right':(380,188,407,328),'wall':(418,200,424,325)}}
    reference=read(D/'silver_stock/test.json')
    report['silver_geometry_sha256']=reference['parts']
    for kind in ['stock','approved']:
        folder=D/('silver_'+kind)
        meta=read(folder/'test.json')
        assert all(meta[k]==reference[k]for k in ['parts','rig','samples','views','blender'])
        expected=palette.PALETTE if kind=='stock' else silver.FINISH
        assert all(meta['metal'][k]==list(expected[k]) for k in ('buckle','buckle_dark'))
        report['silver'][kind]={}
        for view,rois in views.items():
            pic=image(folder/(view+'.png'))
            report['silver'][kind][view]={name:dict(box=area,**sample(patch(pic,area)))for name,area in rois.items()}
    paths=[D/'calibration_sheet.png',D/'calibration_stack.png',D/'trial02_stack.png']
    paths+=[D/('silver_'+kind)/(view+'.png') for kind in ('stock','approved') for view in views]
    report['files_sha256']={str(f.relative_to(D)):hashlib.sha256(f.read_bytes()).hexdigest()for f in paths}
    return report
if __name__=='__main__':
    results=measures()
    out=D/'metrics.json'
    text=json.dumps(results,ensure_ascii=False,indent=2)+'\n'
    if '--record' in sys.argv:
        with out.open('x') as f:f.write(text)
    else:
        assert out.read_text()==text, 'Measurements changed'
    for n,v in results['stack'].items():
        print(n,v['ref'],v['median'],v['deltaE76'])
    for trial,vs in results['silver'].items():
        for view,slots in vs.items():
            print(trial,view,[(k,v['median'],v['clipped_any_pct'],v['pure_white_pct'])for k,v in slots.items()])
    print('Local residual SD',results['residual'])

