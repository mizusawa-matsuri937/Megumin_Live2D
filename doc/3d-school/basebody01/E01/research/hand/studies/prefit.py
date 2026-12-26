"""Static geometric finger tests, local H02-S / G02. Blender-independent NumPy.
Axes X dorsum, Y radial, Z proximal. All coordinates here are in local hand units."""
import numpy as np

W=0.1514507173328
# Native Z ascending by landmark. Each column follows a digit transverse station.
Y=np.array([-.145,-.081,-.015,.055])
MCP=np.array([.352,.321,.308,.303])
PIP=np.array([.231,.172,.147,.169])
DIP=np.array([.183,.100,.070,.109])
ANG=np.array([[67.,64.,62.,60.],[68.,76.,76.,74.],[33.,42.,43.,39.]])
WIDTH=np.array([[.154,.158,.147,.143],[.083,.095,.094,.085],[.06,.072,.073,.063]])
B=np.array([.018,.029,.027,.018])

# Centreline anchors measured from H02-S profiles and anatomical estimates.
REST={
    'wrist':[.002755,-.008331,.592],
    'palm':[.021,-.014,.403],
    'little':[[.010,-.111,.352],[.018,-.140,.231],[.013,-.141,.183],[.014,-.141,.14313]],
    'ring':[[.024,-.075,.321],[.029,-.081,.172],[.016,-.080,.100],[.014,-.080,.04718]],
    'middle':[[.032,-.014,.308],[.022,-.015,.147],[.010,-.015,.070],[.008,-.015,.000]],
    'index':[[.022,.054,.303],[.006,.055,.169],[-.004,.054,.109],[-.003,.052,.05789]],
    'thumb':[[-.026,.059,.502],[-.031,.115,.390],[-.038,.137,.323],[-.036,.147,.26804]]
}

def _ease(x,a,b):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def _path(strength):
    # Integrated tangent through MCP, PIP and DIP. All digits use one continuous
    # field across the glove, with independent bend locations along each ray.
    y=np.arange(-.18,.111,.001)[:,None]
    z=np.arange(521)[None,:]*.001
    def station(arr):
        return arr[0]+sum(a*_ease(y,s,e) for a,s,e in zip(np.diff(arr),[-.129,-.064,.003],[-.100,-.032,.035]))
    theta=0.
    weight=strength*(1.-_ease(y,.087,.099))
    for joint,amplitudes,widths in zip([MCP,PIP,DIP],ANG,WIDTH):
        loc=station(joint)
        width=station(widths)
        theta=theta+np.radians(station(amplitudes))*_ease(z,loc+.5*width,loc-.5*width)
    theta*=weight
    cs=np.cos(theta)
    sn=np.sin(theta)
    def integral(f):
        return .001*(np.cumsum(f[:,::-1],axis=1)[:,::-1]-.5*f-.5*f[:,-1:])
    # Neutral axis follows each measured finger, including its original slight flexion.
    pivot=station(B)+station(np.array([.000,-.001,-.005,-.012]))*_ease(z,station(MCP),station(PIP))
    pivot+=station(np.array([-.005,-.012,-.013,-.010]))*_ease(z,station(PIP),station(DIP))
    speed=1.+pivot*np.gradient(theta,.001,axis=1)
    return np.stack([cs,sn,-integral(sn*speed),integral(1-cs*speed)],axis=-1)

def _curl(P,table):
    x,y,z=P.T
    v=np.clip(y*1000+180,0,288.99999)
    w=np.clip(z*1000,0,519.99999)
    i=v.astype(int)
    j=w.astype(int)
    a,b=(v-i)[:,None],(w-j)[:,None]
    c,s,tx,tz=((1.-a)*((1.-b)*table[i,j]+b*table[i,j+1])+
                    a*((1.-b)*table[i+1,j]+b*table[i+1,j+1])).T
    return np.column_stack([x*c+tx,y,z-x*s+tz])

PIV=np.array([-.050,.080,.422])
U=np.array([0.,.66,.75])
TH=64.
TIP=31.
IP_AXIS=[.03,-.91,.42]
def _thumb(P,Q,strength):
    # Oppose around a local oblique axis. Fade into the thenar eminence,
    # web and proximal carpus without moving the wrist or index finger.
    x,y,z=P.T
    fade=_ease(z,.535,.440)
    web=_ease(z,.315,.416)
    t=fade*_ease(y-.15*(x+.025),.087-.079*web,.103+.013*web)
    t*=1.-_ease(x,-.005,.062)*(1.-_ease(y,.079,.122))
    u=U/np.linalg.norm(U)
    a=(t*np.radians(TH)*strength)[:,None]
    D=P-PIV
    bent=Q+np.cross(u,D)*np.sin(a)+np.cross(u,np.cross(u,D))*(1.-np.cos(a))
    # Flex the distal thumb pad toward the cylinder after the opposition.
    ip=np.array(REST["thumb"][2])
    d=ip-PIV
    a0=np.radians(TH)*strength
    dst=ip+np.cross(u,d)*np.sin(a0)+np.cross(u,np.cross(u,d))*(1.-np.cos(a0))
    s=(P-ip)@np.array([.025,.18,-.982])
    w=_ease(y,.087,.104)*_ease(s,-.034,.029)
    aa=(np.radians(TIP)*strength*w)[:,None]
    k=np.array(IP_AXIS)
    k/=np.linalg.norm(k)
    return bent+np.cross(k,bent-dst)*np.sin(aa)+np.cross(k,np.cross(k,bent-dst))*(1.-np.cos(aa))

def _move(P,table,strength):
    Q=_curl(P,table)
    return _thumb(P,Q,strength)

AXIS=np.array([.0,1.,-.12])
CENTER=np.array([-.080,-.015,.279])
RADIUS=.048
LENGTH=.60

def deform(H,G,pose):
    strength={'open':0.,'half':.46,'rod':1.}[pose]
    table=_path(strength)
    def matrix(p):
        out=p.copy()
        if strength:
            selected=np.flatnonzero(p[:,2]<.535)
            for j in range(0,len(selected),160000):
                ix=selected[j:j+160000]
                out[ix]=_move(p[ix].astype(np.float64),table,strength)
        return out
    joints={}
    for label,pts in REST.items():
        P=np.asarray(pts)
        joints[label]=matrix(P.reshape(-1,3)).reshape(P.shape).tolist()
    return matrix(H),matrix(G),dict(axis=(AXIS/np.linalg.norm(AXIS)).tolist(),center=CENTER.tolist(),
                         radius=RADIUS,length=LENGTH,pose=pose,joints=joints)
