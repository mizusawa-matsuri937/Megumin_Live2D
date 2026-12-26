"""Static geometric finger tests, local H02-S / G02. Blender-independent NumPy.
Axes X dorsum, Y radial, Z proximal. All coordinates here are in local hand units."""
import numpy as np

W=0.1514507173328
# Native Z ascending by landmark. Each column follows a digit transverse station.
MCP=np.array([.352,.321,.308,.303])
PIP=np.array([.231,.172,.147,.169])
DIP=np.array([.183,.100,.070,.109])
ANG=np.array([[41.3644035886, 66.4280958452, 62.0861995245, 44.4937531781], [78.5764188544, 77.4775767474, 87.5428305884, 89.8343710923], [52.3723687361, 53.5898568755, 55.3637501681, 52.9638905652]])
WIDTH=np.array([[0.154, 0.158, 0.147, 0.143], [0.085, 0.097, 0.096, 0.087], [0.054, 0.066, 0.067, 0.057]])
B=np.array([.018,.029,.027,.018])

# Centreline anchors measured from H02-S profiles and anatomical estimates.
REST={
    'wrist':[.002755,-.008331,.592],
    'palm':[.021,-.014,.403],
    'little':[[.010,-.111,.352],[.018,-.140,.231],[.013,-.141,.183],[.01233279,-.14198086,.14312744]],
    'ring':[[.024,-.075,.321],[.029,-.081,.172],[.016,-.080,.100],[.01458508,-.07955486,.04718018]],
    'middle':[[.032,-.014,.308],[.022,-.015,.147],[.010,-.015,.070],[.00857815,-.01530681,.000]],
    'index':[[.022,.054,.303],[.006,.055,.169],[-.004,.054,.109],[-.00200971,.04848487,.05789185]],
    'thumb':[[-.026,.059,.502],[-.031,.115,.390],[-.038,.137,.323],[-.03628585,.1461102,.2680359]]
}

def _ease(x,a,b):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def _path(strength):
    # Integrated tangent through MCP, PIP and DIP. All digits use one continuous
    # field across the glove, with independent bend locations along each ray.
    y=np.arange(-.18,.111,.001)[:,None]
    z=np.arange(-2,523)[None,:]*.001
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
    # Catmull-Rom interpolation avoids steps in the differential. Both hand
    # and glove evaluate the same C1 field, including across the finger webs.
    v=np.clip(y*1000+180,1,288.99999)
    w=np.clip(z*1000+2,1,522.99999)
    i=v.astype(int)
    j=w.astype(int)
    def coeff(t):
        return (-.5*t*(1.-t)**2,1.+t*t*(1.5*t-2.5),
                t*(.5+t*(2.-1.5*t)),.5*t*t*(t-1.))
    a=coeff((v-i)[:,None])
    b=coeff((w-j)[:,None])
    field=np.zeros((len(x),4),float)
    for row,wa in enumerate(a):
        line=np.zeros_like(field)
        for col,wb in enumerate(b):
            line+=table[i+row-1,j+col-1]*wb
        field+=line*wa
    c,s,tx,tz=field.T
    return np.column_stack([x*c+tx,y,z-x*s+tz])

PIV=np.array([-0.0306684174, 0.0812098199, 0.4333841261])
U=np.array([-0.2778545597, 0.79, 0.5789933806])
TH=67.6311514013
TIP=31.2800996526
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
    k=np.array([.03,-.91,.42])
    k/=np.linalg.norm(k)
    return bent+np.cross(k,bent-dst)*np.sin(aa)+np.cross(k,np.cross(k,bent-dst))*(1.-np.cos(aa))

def _move(P,table,strength):
    Q=_curl(P,table)
    return _thumb(P,Q,strength)

AXIS=np.array([0.0442307631, 1.0, -0.2259011909])
CENTER=np.array([-0.0793572597, -0.015, 0.33460379])
RADIUS=0.048664525
LENGTH=.60

STRENGTH={'open':0.,'half':.46,'rod':1.}

def deform(H,G,pose):
    """Return independent local position arrays and grip metadata. No topology edits.
    H and G are the original hand and glove positions, before their own world matrices.
    Axis, center, radius and length refer to the rod in H02-S space, used only in rod.
    """
    strength=STRENGTH[pose]
    table=_path(strength) if strength else None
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


def _jacobian(P,table,strength,eps=.000025):
    # Rows are derivatives with respect to each input coordinate, i.e. J^T.
    return np.stack([_move(P+delta,table,strength)-_move(P-delta,table,strength)
                     for delta in eps*np.eye(3)],axis=1)/(2.*eps)

def transport_normals(P,N,pose):
    """Inverse-transpose smooth normals in hand- or glove-local space.
    One normal per sample. Transform to world only after this step.
    """
    if P.shape!=N.shape or N.ndim!=2 or N.shape[1]!=3:
        raise ValueError('Use matching Nx3 arrays in native coordinates.')
    strength=STRENGTH[pose]
    out=N.copy()
    if not strength:
        return out
    table=_path(strength)
    active=np.flatnonzero(P[:,2]<.535)
    for j in range(0,len(active),65536):
        k=active[j:j+65536]
        d=_jacobian(P[k].astype(float),table,strength)
        # Cofactor columns = cross products of mapped basis vectors.
        a,b,c=d.transpose(1,0,2)
        comb=np.stack([np.cross(b,c),np.cross(c,a),np.cross(a,b)],axis=1)
        q=np.einsum('ni,nij->nj',N[k],comb)
        out[k]=q/np.maximum(np.linalg.norm(q,axis=1,keepdims=True),1.e-20)
    return out
