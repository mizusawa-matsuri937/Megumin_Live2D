"""World-space FK replication from E03/records/states.json, before Blender re-open.
Captured evaluated geometry remains authoritative when supplied. No .blend I/O.
"""
from fixtures import *
from check import pair_tests
from scipy.spatial.transform import Rotation
import feet
BONES=json.loads((P/'team/02/bones.json').read_text())
def qmul(a,b):
    x,y,z,w=np.moveaxis(a,-1,0)
    i,j,k,l=np.moveaxis(b,-1,0)
    return np.stack([w*i+x*l+y*k-z*j,w*j-x*k+y*l+z*i,w*k+x*j-y*i+z*l,w*l-x*i-y*j-z*k],axis=-1)
def fk(state):
    matrices={}
    for d in BONES:
        if d['parent'] not in matrices and d['parent'] is not None:raise ValueError('hierarchy')
        h=np.array(d['head']);k=d['name']
        r=Rotation.from_quat(state['q'].get(k,[1.,0.,0.,0.]),scalar_first=True).as_matrix()
        t=np.eye(4)
        t[:3,:3]=r;t[:3,3]=h-r@h
        if k=='root':t[:3,3]+=state['root']
        if d['parent'] is not None:t=matrices[d['parent']]@t
        matrices[k]=t
    return matrices
def mkdq(tt):
    qt=Rotation.from_matrix(tt[:,:3,:3]).as_quat()
    qt[qt@qt[0]<0]*=-1
    aux=.5*qmul(np.column_stack([tt[:,:3,3],np.zeros(len(qt))]),qt)
    return np.column_stack([qt,aux])
def dual(v,weights,dq):
    x=weights@dq
    q,a=np.split(x/np.linalg.norm(x[:,:4],axis=1,keepdims=True),2,axis=1)
    c=q*np.array([-1,-1,-1,1])
    return qmul(qmul(q,np.column_stack([v,np.zeros(len(v))]))+2*a,c)[:,:3]
def coordinates(p,side,tt):
    tr=np.stack([tt[name+'.'+side] for name in feet.BONES])
    return dual(p.v,p.w,mkdq(tr))

def report(d,mode):
    f=feet.FLOOR[mode];z=d.q[:,2]-f
    lo=int(z.argmin())
    i=d.ids[lo];r=d.v[:,0]
    zones=dict(heel=r<.026,arch=(r>=.026)&(r<.055),forefoot=(r>=.055)&(r<.081),toes=r>=.081)
    low=z.min()
    return dict(min_z_rel_BU=low,below_1e5=int((z< -1.e-5).sum()),near_1e5=int((abs(z)<=1.e-5).sum()),
                lowest_vertex=int(i),lowest_xyz=d.q[lo],lowest_rest_x=r[lo],xy_drift=d.q[lo,:2]-d.v[lo,:2],
                zone_low_BU={k:z[m].min() for k,m in zones.items()})
def analyse(side,states,include_pairs=True):
    parts=items(side)
    bind(parts)
    table={}
    candidates=[]
    for frame,s in states.items():
        if int(frame)>=101 and s['step'] in ('quarter','mid','late','target'):
            if s['id'] in ['P00','P09','P11','P12','P13','P14','P15','P16','P19'] or s['id'].startswith(('F','K','L')):
                candidates.append((frame,s))
    Mesh=bvh() if include_pairs else None
    unique={}
    for frame,s in candidates:
        tt=fk(s)
        key=tuple(tt[n+'.'+side].round(8).tobytes() for n in feet.BONES)
        if key in unique:
            table[frame]=dict(table[unique[key]],reuse=unique[key],id=s['id'],step=s['step']);continue
        unique[key]=frame
        for k in ('Skin','Last'):
            parts[k].q=coordinates(parts[k],side,tt)
        a=report(parts['Skin'],'bare')
        b=report(parts['Last'],'shod')
        table[frame]=dict(id=s['id'],step=s['step'],bare=a,shod=b)
        if min(a['min_z_rel_BU'],b['min_z_rel_BU'])< -1.e-5 or s['step']=='target':
            print(side,frame,s['id'],s['step'],'Z',round(a['min_z_rel_BU'],6),round(b['min_z_rel_BU'],6),
                'dx',round(a['xy_drift'][0],6),round(b['xy_drift'][0],6),flush=True)
        if include_pairs and s['step']=='target' and s['id'].startswith(('P','F')):
            for k,d in parts.items():
                d.q=coordinates(d,side,tt)
            pairs=pair_tests(parts,Mesh)
            table[frame]['pairs']=pairs
            if pairs['contacts']:print('CONTACT',side,frame,s['id'],{k:v['contacts'] for k,v in pairs['contacts'].items()},flush=True)
    return table

def main():
    path=P/'records/states.json'
    states=json.loads(path.read_text())
    quick='--quick' in sys.argv
    summary=dict(states_sha256=sha256(path.read_bytes()).hexdigest(),quick=quick)
    for side in 'LR':summary[side]=analyse(side,states,not quick)
    dump('world_quick.json' if quick else 'world.json',summary)
if __name__=='__main__':main()
