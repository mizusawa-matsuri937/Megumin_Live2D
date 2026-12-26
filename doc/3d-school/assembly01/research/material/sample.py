"""Read the approved material renders and measure small sRGB patches. No image is changed."""
from pathlib import Path
from hashlib import sha256
import json
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
D = HERE.parents[2]
ASSEMBLY = HERE.parents[1]
PATHS = {
    'D02': D/'stage1g/blender_d02/review/d02',
    'C26B': D/'body01/stageC2-6b/review/color',
}
FRONT_HEAD = {
    'face_lit': (570,625), 'cheek_R': (430,650), 'cheek_L': (670,650),
    'jaw_R': (470,760), 'jaw_L': (630,760), 'chin': (550,784),
    'chin_edge': (550,820), 'hair': (480,260), 'lock_R': (342,892),
    'lock_L': (755,892), 'iris_R': (425,590), 'iris_L': (675,590),
}
FRONT_BODY = {
    'neck': (559,144), 'neck_base': (560,172), 'neck_side': (585,144),
    'hand_R': (139,944), 'hand_L': (983,944), 'leg_R': (457,957),
    'leg_L': (651,975), 'leg_lit': (457,1036), 'glove': (156,882),
    'collar': (507,211), 'uniform': (393,270), 'tie': (559,304),
    'shawl': (423,329), 'cord': (400,396), 'clasp': (558,343), 'coat': (216,710),
    'buckle': (559,618), 'wrap': (450,1084), 'stocking': (663,1124), 'boot': (441,1657),
}
BASE = {
    'D02/front': FRONT_HEAD,
    'D02/m45': {'cheek':(650,650), 'jaw':(680,760), 'chin':(742,788), 'lock':(452,900)},
    'D02/p45': {'cheek':(450,650), 'jaw':(420,760), 'chin':(358,788), 'lock':(648,900)},
    'D02/m90': {'cheek':(825,650), 'jaw':(762,760), 'chin':(822,788), 'lock':(612,900)},
    'D02/p90': {'cheek':(275,650), 'jaw':(338,760), 'chin':(278,788), 'lock':(488,900)},
    'D02/up': {'cheek':(450,760), 'chin':(550,900)},
    'D02/down': {'cheek':(450,530), 'chin':(550,655), 'underside':(550,720)},
    'D02/face': {'cheek':(339,786), 'chin':(550,1015)},
    'D02/check': {'cheek':(330,741), 'chin':(550,994)},
    'D02/back': {'hair':(500,375), 'lock':(350,920)},
    'C26B/front': FRONT_BODY,
    'C26B/r45': {'neck':(615,144), 'hand_R':(343,950), 'leg_R': (595,950), 'leg_L': (689,950)},
    'C26B/l45': {'neck':(504,144), 'hand_L':(779,950), 'leg_R': (415,950), 'leg_L': (516,950)},
    'C26B/r90': {'neck':(641,144), 'hand_R':(671,950)},
    'C26B/l90': {'neck':(478,144), 'hand_L':(449,950)},
    'C26B/back': {'neck':(560,144), 'hand_R':(980,950), 'hand_L':(135,950)},
    'C26B/collar': {'neck':(602,301), 'collar':(497,543)},
}

def lab(rgb):
    c = np.asarray(rgb,dtype=float)/255
    lin = np.where(c<=.04045, c/12.92, ((c+.055)/1.055)**2.4)
    xyz = lin @ np.array([[.4124564,.3575761,.1804375], [.2126729,.7151522,.0721750], [.0193339,.1191920,.9503041]]).T
    xyz /= np.array([.95047,1,1.08883])
    d = 6/29
    x,y,z = np.moveaxis(np.where(xyz>d**3,np.cbrt(xyz),xyz/(3*d**2)+4/29),-1,0)
    return np.stack((116*y-16,500*(x-y),200*(y-z)), axis=-1)

def delta(p,q):
    c = lab(p['rgb'])-lab(q['rgb'])
    return {'delta_E76': round(float(np.linalg.norm(c)),2), 'delta_Lab': c.round(2).tolist()}

def patch(a,xy):
    x,y = xy[:2]
    r = xy[2] if len(xy)==3 else 2
    height,width = a.shape[:2]
    assert (0<=x-r<=x+r<width and 0<=y-r<=y+r<height)
    block = a[y-r:y+r+1,x-r:x+r+1,:3]
    rgb = np.median(block,axis=(0,1)).astype('i4')
    L = lab(block)[...,0]
    return {'xy': [int(x),int(y)], 'width': int(2*r+1), 'rgb':rgb.tolist(),
            'hex':'#%02X%02X%02X'%tuple(rgb), 'Lab':lab(rgb).round(2).tolist(),
            'L10_L90': np.percentile(L,[10,90]).round(2).tolist()}

def measure(path,spots):
    with Image.open(path) as im:
        a = np.array(im.convert('RGB'))
        return {'source':str(path.resolve().relative_to(D)), 'sha256':sha256(path.read_bytes()).hexdigest(),
                'size':list(im.size), 'spots':{name:patch(a,xy) for name,xy in spots.items()}}

def base():
    shots = {}
    for k,v in BASE.items():
        source,view = k.split('/')
        shots[k] = measure(PATHS[source]/(view+'.png'),v)
    left,right = shots['D02/front']['spots'],shots['C26B/front']['spots']
    diff = {x+' minus '+y:delta(left[x],right[y]) for x,y in (
        ('face_lit','neck'),('face_lit','hand_R'),('face_lit','hand_L'),
        ('face_lit','leg_lit'),('chin','neck'),('chin_edge','neck_side'),
        ('cheek_R','leg_R'),('cheek_L','leg_L'),('hair','coat'),('lock_R','coat'))}
    result = {'method':'PNG sRGB 8 bit. Zero-based (x,y) from top left. Channel medians per square patch. CIE Lab D65. R/L = character right/left. Different lighting and occlusion in separate renders. These are reference measurements, not limits.',
              'shots':shots, 'comparisons':diff}
    (HERE/'baseline.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    return result

if __name__=='__main__':
    data = base()
    for k,d in data['shots'].items():
        print(k,' '.join(x+' '+p['hex'] for x,p in d['spots'].items()))
    for k,v in data['comparisons'].items(): print(k,v)
