"""Shared E03 route definitions. All points are N01 rest BU arrays, no .blend inputs."""
from pathlib import Path
import hashlib, json, sys
import numpy as np
sys.dont_write_bytecode=True
HERE = Path(__file__).resolve().parent
N01 = HERE.parents[2]/'E02-neck'
WORK = HERE.parents[1]/'work'
JPATH = N01/'records/joints.json'
assert hashlib.sha256(JPATH.read_bytes()).hexdigest()=='e42c49deea96f43789fd9ea796016154e86098b71bd55bb913d360d14aba6e2d'
J = json.loads(JPATH.read_text())['joints']
ROUTES = ['A_LBS','A_DQ','B_Cage','C_DQ','B2_Cage','C2_DQ','C3_DQ']
SAMPLES = dict(elbow=[0,30,60,90,120,130,0], knee=[0,15,30,60,90,120,0])
def unit(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)
def frame(part):
    chain = ('shoulder','elbow','wrist') if part=='elbow' else ('hip','knee','ankle')
    a,b,c = [np.array(J[i+'.L']['xyz']) for i in chain]
    x,y,z = np.array(J[part+'.L']['axes_xyz'])
    t = unit(unit(c-b)+unit(b-a))
    r = unit(np.cross(x,t))
    return a,b,c,x,t,r,z
def smooth(x):
    u = np.clip(x,0,1)
    return u*u*(3.-2.*u)
def span(part,p):
    a,b,c,x,t,r,z = frame(part)
    return (p-b)@t, (p-b)@r, (p-b)@x
def blend(part,p,method):
    t,r,x = span(part,p)
    if method=='C3_DQ':
        h,k=(.066,.376) if part=='elbow' else (.094,.400)
        return (1-k)*smooth(.5+.5*t/h)+k*smooth(.5+.5*t/(.46*h))
    if method in ('B2_Cage','C2_DQ'):
        if part=='elbow':
            return smooth(.5+.5*t/.065)
        return ramp(np.clip(.5+.5*(.379-p[:,2])/.09,0,1),.2)
    if method.startswith('A'):
        h = .028 if part=='elbow' else .042
        return smooth(.5+.5*t/h)
    if part=='elbow':
        h = .044 + .021*smooth((r+.014)/.028)
        return smooth(.5+.5*t/h)
    # Freeze team/08 knee candidate (16:18). Preserve the local knee origin.
    x,_,z = (p-frame(part)[1]).T
    v=np.clip((.024-x)/.065,0.,1.)
    h=.052+.045*ramp(v,.21)
    t=-z
    # C1 piecewise quadratic ramp, width .2 in normalized coordinates.
    return ramp(np.clip(.5+.5*t/h,0,1),.2)
def ramp(u,d):
    s=np.minimum(u,1-u)
    b=np.where(s<d,s*s/(2*d),s-.5*d)/(1-d)
    return np.where(u<=.5,b,1-b)
def out(name,data):
    path=HERE/name
    path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
def norm(a):
    return np.linalg.norm(a,axis=-1)
def edges(f):
    return np.stack([f.ravel(), np.roll(f,-1,axis=1).ravel()],axis=1)
def boundary(f):
    e = edges(f)
    unique,idx,cnt = np.unique(np.sort(e,axis=1),axis=0,return_index=True,return_counts=True)
    assert np.all(cnt<=2)
    return e[idx[cnt==1]]
def get_part(part,design=False):
    filename = 'design' if design else ('arms' if part=='elbow' else 'legs')
    with np.load(WORK/(filename+'.npz')) as z:
        v,f = z['v'],z['f']
        ids = z['ids'] if 'ids' in z else np.arange(len(v))
        faces = z['faces'] if 'faces' in z else np.arange(len(f))
        t,r,x=span(part,v)
        half = (.100 if part=='elbow' else .138) + (.035 if design else 0)
        near = (np.abs(t)<half)&(np.hypot(r,x)<(.05 if part=='elbow' else .067))&(v[:,1]>.001)
        if part=='elbow': near &= v[:,1]>.077
        take = near[f].all(axis=1)
        vid,inv = np.unique(f[take].ravel(),return_inverse=True)
        loc = inv.reshape(-1,f.shape[1]).astype('i')
        data = dict(v=v[vid],f=loc,ids=ids[vid],faces=faces[take])
        if not design:
            data.update(polys=z['polys'][take],cage_face=z['Cage Face'][take],region=z['E02 Region'][take])
        return data
def prepare():
    rec = {}
    for part in SAMPLES:
        data=get_part(part)
        cage=get_part(part,True)
        a,b,c,x,t,r,z=frame(part)
        for src in (data,cage):
            v,f=src['v'],src['f']
            ed=boundary(f)
            ends=(v[ed]-b)@t
            print(part,len(v),len(f),len(ed),'ends',np.round(np.quantile(ends,[0,.25,.5,.75,1]),5))
            assert (ends[:,0]*ends[:,1]>0).all() and np.abs(ends).min()>(.065 if part=='elbow' else .095), 'bad boundary'
            assert np.unique(src['ids']).size==len(v) and np.unique(src['faces']).size==len(f)
        assert data['f'].shape[1]==3 and cage['f'].shape[1]==4
        rec[part]={key:{'points':len(p['v']),'faces':len(p['f']),'position_sha256':hashlib.sha256(p['v']).hexdigest(),'faces_sha256':hashlib.sha256(p['f']).hexdigest()} for key,p in [('display',data),('design',cage)]}
        data.update({'c_'+k:w for k,w in cage.items()})
        for method in ROUTES:
            data['w_'+method]=blend(part,data['v'],method)
        data['wc']=blend(part,cage['v'],'B_Cage')
        data['wc2']=blend(part,cage['v'],'B2_Cage')
        np.savez_compressed(HERE/(part+'.npz'),**data)
    out('source.json',rec)
if __name__=='__main__': prepare()
