"""E03 hand fields. Points and rotation axes live in the rest world (BU).
Only numpy is required. Neither shape-key values nor Blender state are changed.
"""
from pathlib import Path
from functools import lru_cache
import json
import numpy as np

HERE = Path(__file__).resolve().parent
N01 = json.loads((HERE.parents[2]/'E02-neck/records/joints.json').read_text())
DIGITS = ('pinky','ring','middle','index','thumb')
SCALE = .1514507173328
# H02-S measurements inherited by N01. Only the units and stations are shared
# across hands. Frames, parity, wrist, palm and digit pivots remain side-specific.
MCP = (.352,.321,.308,.303)
PIP = (.231,.172,.147,.169)
DIP = (.183,.100,.070,.109)
WIDTH = np.array([[.157,.158,.152,.145],[.089,.097,.098,.089],[.054,.068,.067,.061]])
@lru_cache(None)
def frame(side):
    h=N01['hands'][side]
    u=np.asarray(h['dorsal'])
    v=np.asarray(h['radial'])
    parity=np.sign(h['source_determinant'])
    w=parity*np.cross(u,v)
    v=parity*np.cross(w,u)
    F=np.column_stack((u,v,w))
    origin=np.asarray(N01['joints']['palm.'+side]['xyz']) - (F @ np.array([.021,-.014,.403]))*SCALE
    return F,origin,parity

def local(p,side):
    F,o,_=frame(side)
    return ((np.asarray(p,dtype=float)-o) @ F) / SCALE

def world(q,side):
    F,o,_=frame(side)
    return (np.asarray(q) @ F.T)*SCALE + o

def rod(side):
    h=N01['hands'][side]
    return (np.array(h['rod_center_world']),np.array(h['rod_axis_world']),
            h['rod_radius_BU'], h['rod_length_BU'])

def _smooth(x, lo, hi):
    t=np.clip((x-lo)/(hi-lo),0,1)
    return t*t*(3.-2.*t)

def _fields(q):
    """Smooth partition on the palm at the base, isolated distal branches."""
    x,y,z=q.T
    web=_smooth(z,.315,.416)
    thumb=_smooth(z,.535,.440)*_smooth(y-.15*(x+.025),.087-.060*web,.103+.024*web)
    thumb*=1.-_smooth(x,-.005,.062)*(1.-_smooth(y,.079,.122))
    palm=_smooth(z,.54,.416)
    # y runs pinky to index. At the interfinger webs, leave a broad and continuous
    # partition which contracts into the actual air gap toward the terminals.
    blend=_smooth(z,.185,.284)
    h=.0035+.0155*blend
    cuts=[-.113+.017*_smooth(z,.25,.355),-.049+.004*_smooth(z,.20,.28),.019-.0015*_smooth(z,.20,.28)]
    gates=[_smooth(y,c-h,c+h) for c in cuts]
    slots=[1.-gates[0],gates[0]-gates[1],gates[1]-gates[2],gates[2]]
    w={}
    cm=_smooth(z,.55,.42)
    mp=_smooth(z,.445,.337)
    ip=_smooth(z,.351,.292)
    w['thumb.01']=thumb*(cm-mp)
    w['thumb.02']=thumb*(mp-ip)
    w['thumb.03']=thumb*ip
    assigned=thumb*cm
    fingers=(1.-thumb)*_smooth(y,.125,.085)
    for i,d in enumerate(DIGITS[:4]):
        slot=slots[i]*fingers
        a,b,c=(_smooth(z,r[i]+width*.5,r[i]-width*.5)
               for r,width in zip((MCP,PIP,DIP),WIDTH[:,i]))
        w[d+'.01']=slot*(a-b)
        w[d+'.02']=slot*(b-c)
        w[d+'.03']=slot*c
        assigned+=slot*a
    free=np.maximum(1.-assigned,0.)
    w['hand']=free*(1.-palm)
    w['palm']=free*palm
    return w

def weights(p,side):
    """Same continuous field on skin and G02. Input must be this hand's points."""
    w=_fields(local(p,side))
    return {k+'.'+side:v.astype(np.float32) for k,v in w.items()}

# Rotation vectors, one row per digit (pinky, ring, middle, index) and one
# column per joint. Positive about native y flexes towards the palm on both sides.
ANGLES={
 'open':np.zeros((4,3)),
 'relaxed':[[8,14,8],[9,15,8],[8,12,6],[6,10,5]],
 'half':[[18,35,25],[29,36,25],[28,39,26],[20,40,25]],
 'fist':[[69,83,53],[81,88,59],[81,88,59],[65,85,54]],
 'index':[[0,0,0],[0,0,0],[0,0,0],[14,56,32]],
 'tip':[[0,8,19],[0,10,22],[0,11,24],[0,9,21]],
 'thumb':np.zeros((4,3)),
 'spread':np.zeros((4,3)),
 'rod':[[41,78,53],[66,77,54],[62,87,55],[44,89,53]],
}
THUMB={'open':0.,'relaxed':.12,'half':.46,'fist':1.,'index':0.,
       'thumb':.76,'spread':-.06,'rod':1.,'tip':0.}

def _angles(pose):
    a=np.zeros((5,3,3))
    a[:4,:,1]=ANGLES[pose]
    if pose=='spread':
        a[:4,0,0]=(-5.,-2.,1.,5.)
    a[4]=np.array([[-11.,27.,17.],[-7.,39.,23.],[3.,-22.,13.]])*THUMB[pose]
    return a

def rotations(side,pose,strength=1.):
    """Relative, parent-rest world-space axes, degrees. Blender call site uses
    pb.rotation_quaternion = local_rest.inverted() @ q(rotvec) @ local_rest.
    Existing half and rod key values must be zero for all of these recipes.
    """
    F,_,parity=frame(side)
    a=(_angles(pose) @ F.T)*(float(strength)*parity)
    return {f'{d}.{j+1:02d}.{side}':a[i,j].copy() for i,d in enumerate(DIGITS)
            for j in range(3)}

@lru_cache(None)
def pivots(side):
    o=N01['joints']
    out={}
    for d in DIGITS:
        src='little' if d=='pinky' else d
        joints=('cmc','mcp','ip','tip') if d=='thumb' else ('mcp','pip','dip','tip')
        out[d]=np.array([o[f'{src}.{k}.{side}']['xyz'] for k in joints])
    return out

@lru_cache(None)
def _sample_field(pose):
    # E01's hand.py is a pure NumPy formula for the approved left form. No
    # Blender state, output file or older reconstructed mesh is read here.
    import importlib.util
    path=HERE.parents[2]/'E01/src/hand.py'
    spec=importlib.util.spec_from_file_location('_e03_h02_field',path)
    source=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(source)
    value=source.STRENGTH[pose]
    return source,source._path(value),value

def shape_target(p,side,pose='rod'):
    """Use only with the named hand/glove points. Returns absolute WORLD points.
    For isolated-key tests, finger rotations (and the other sample key) are zero.
    Keep N01's actual half/rod left data. For new right-hand and G02.R points this
    replays the same reference field on each right point in its own measured frame.
    """
    base=np.asarray(p)
    out=base.copy()
    if pose=='open':return out
    source,table,value=_sample_field(pose)
    for lo in range(0,len(base),32768):
        pp=base[lo:lo+32768]
        xyz=local(pp,side)
        sel=np.flatnonzero(xyz[:,2]<.535)
        if len(sel):
            q=xyz[sel]
            delta=source._move(q,table,value)-q
            out[lo+sel]=pp[sel]+(delta @ frame(side)[0].T)*SCALE
    return out

def grip_target(p,side='R'):
    return shape_target(p,side,'rod')

def transfer_key(base_L, key_L, base_R):
    """Absolute world-space output for the verified 1:1 left/right hand or G02.
    Hand IDs [118599,1994482) to [2002587,3878470); glove IDs 0..561114.
    """
    if not (base_L.shape==base_R.shape==key_L.shape):raise ValueError('point correspondence')
    J=frame('L')[0] @ frame('R')[0].T
    return (base_R+(key_L.astype(float)-base_L) @ J).astype(base_R.dtype)
