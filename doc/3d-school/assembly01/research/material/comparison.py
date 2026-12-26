"""Recompute the lighting and neck checks. This script only reads rendered PNGs."""
from pathlib import Path
from trial import *
from hashlib import sha256

GROUPS={
    'head':('face_lit','cheek_R','cheek_L','jaw_R','jaw_L','chin','chin_edge','lock_R','lock_L','iris_R','iris_L'),
    'hands_legs':('hand_R','hand_L','leg_lit','leg_R','leg_L'),
    'apparel':('glove','uniform','tie','shawl','cord','coat','wrap','stocking','boot'),
}

def projected(path,k):
    transform=np.array(json.loads((RECORDS/'transforms.json').read_text())['fit'])
    measurement=sample_frame(path,CAMS[k],'front',transform,skip=('neck','neck_side'))
    vals=measurement['change_vs_ref']
    means={}
    for g,names in GROUPS.items():
        if (g=='head') != (k=='half') or not all(i in vals for i in names):
            continue
        means[g]=round(float(np.mean([vals[i]['delta_E76'] for i in names])),2)
    return dict(means=means,measurement=measurement)


def boundary(path,pose):
    with Image.open(path) as im:
        assert im.width==im.height
        h=im.height
        array=np.array(im.convert('RGB'))
    def scaled(value):
        return round((value+.5)*h/1040-.5)
    def choose(x,y):
        return patch(array,[scaled(x),scaled(y),scaled(2)])
    locations = [(530,342),(565,352),(605,369)] if pose=='low' else [(520,425.5)]
    dy=4 if pose=='low' else 1.5
    result=[]
    for x,y in locations:
        p,q = choose(x,y-dy),choose(x,y+dy)
        result.append(dict(above=p,below=q,change=delta(p,q)))
    return {'file':str(path.resolve().relative_to(ASSEMBLY)), 'sha256':sha256(path.read_bytes()).hexdigest(), 'patches':result}

def compare():
    out={'groups':GROUPS,'lighting':{},'interface':{}}
    for label,half,full in [
        ('C26B','first/body_half','first/body_full'),
        ('D02','first/d02_half','first/d02_full'),
        ('trial','first/trial_half','first/trial_full'),
        ('extra','fine/extra_half_front','fine/extra_front'),
        ('tint','fine/tint_half_front',None),
        ('unified','unified/adjusted_half_front',None),
        ('A01','../review/color/half_front','../review/color/front')]:
        out['lighting'][label]={}
        for k,name in [('half',half),('full',full)]:
            if not name:continue
            p=HERE.parent/(name+'.png')
            if not p.is_file():continue
            check=projected(p,k)
            out['lighting'][label][k]=check
            print(label,k,check['means'])
    for prefix in ['refine/base_','refine/trial_','fine/tint_','unified/adjusted_','../review/color/']:
        for key in ('low','jaw'):
            name=prefix+key
            p=HERE.parent/(name+'.png')
            if not p.is_file():continue
            check=boundary(p,key)
            out['interface'][name]=check
            print(name,[x['change']['delta_E76'] for x in check['patches']])
    (HERE/'comparison.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__': compare()
