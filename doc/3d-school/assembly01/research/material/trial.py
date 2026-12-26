"""Measure the D2-D4 low-resolution Cycles previews. No output images are edited."""
from project import *
from sample import lab, patch

def ortho(target,yaw,span,elevation=0):
    a,b=np.deg2rad([yaw,elevation])
    back=np.array([np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),np.sin(b)])
    x=np.array([-np.sin(a),np.cos(a),0.])
    y=np.cross(back,x)
    m=np.eye(4)
    m[:3,:3]=np.stack([x,y,back],axis=1)
    m[:3,3]=np.asarray(target)+2.7*back
    return dict(type='ORTHO',m=m.tolist(),ortho_scale=span,shift_x=0,shift_y=0)

CAMS = {
    'full':ortho((.035,0,.578),0,1.227),
    'half':ortho((.038,0,.905),0,.556),
    'side':ortho((.038,0,.905),-90,.556),
    'face':ortho((.052,0,1.043),0,.275),
}

def chin_scan(path,camera,world):
    # Samples are along the centreline projected from the D02 reference.
    with Image.open(path) as im:
        span=max(im.size)/camera['ortho_scale']
        a=np.array(im.convert('RGB'))
        H,W=a.shape[:2]
    pt=np.array([.20603791,.00030545576,.37295612693,1.0])
    x,y=(proj(camera,(W,H))@world@pt)[:2].round().astype(int)
    xr=max(1,round(span*.001))
    p={}
    for dz in [-.006,-.003,-.0015,0,.0015,.003,.006,.009,.012,.015,.018,.021,.024,.027,.030]:
        yy=y+round(dz*span)
        if 1<=yy<H-1:
            p[f'{dz:.4f}'] = patch(a,[x,yy,min(xr,2)])
    return p

def sample_frame(path,cam,view,transform,skip=(),scan=True):
    res=matched(path,view,cam,transform,exclude=skip)
    if scan and view=='front':
        res['chin_scan']=chin_scan(path,cam,transform)
    return res

def trial(directory,out,transforms):
    frames={}
    for p in sorted(directory.glob('*.png')):
        name=p.stem
        mode,angle=name.rsplit('_',1)
        if angle not in CAMS:
            continue
        cam=CAMS[angle]
        view='r90' if angle=='side' else 'front'
        t=np.array(transforms['initial' if mode=='initial' else 'fit'])
        res=sample_frame(p,cam,view,t,skip=('neck','neck_side','neck_base'))
        frames[name]=res
        print(name)
        print(' '.join(f"{k} {v['hex']} Δ{res['change_vs_ref'][k]['delta_E76']}" for k,v in res['spots'].items()))
        if 'chin_scan' in res:
            print(' '.join(f"{k} {v['hex']}" for k,v in res['chin_scan'].items()))
    if frames:
        out.write_text(json.dumps({'transforms':transforms,'cameras':CAMS,'frames':frames},indent=2,ensure_ascii=False)+'\n')

if __name__=='__main__':
    trial(HERE.parent/'first',HERE/'trials.json',json.loads((RECORDS/'transforms.json').read_text()))
