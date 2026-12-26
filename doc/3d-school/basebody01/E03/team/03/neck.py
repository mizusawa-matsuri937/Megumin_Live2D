"""World-space FK weights for N01 in Blender. Runtime baking only needs numpy."""
from pathlib import Path
import hashlib, json
import numpy as np

B = Path(__file__).resolve().parents[3]
R = B/'E02-neck'
G = B.parent/'assembly02/research/locks/guides2.npz'
BONES = ('upper_chest','neck_lower','neck_upper','head')
PIVOTS = np.array([[.037,0,.921],[.04374,.00004,.950],[.04036,.00007,.976]])
# A narrow chain as a comparison. B extends the flexion bandwidth. No remeshing.
BANDS = {
    'A': ((.909,.933),(.936,.954),(.946,.956)),
    'B': ((.900,.936),(.916,.956),(.925,.956)),
    'C': ((.896,.940),(.912,.956),(.917,.956)),
}
# Fractions of the requested total rotation vector, in the rest-world axes.
SHARES = np.array([[.44,.44,.36],[.43,.43,.43],[.13,.13,.21]])

def smooth(z,lo,hi):
    x = np.clip((z-lo)/(hi-lo),0.,1.)
    return x*x*(3.-2.*x)

def candidate(p,label='B'):
    x,y,z=np.asarray(p,dtype=np.float64).T
    # Local soft gate excludes the clavicles and upper arms at the same height.
    radius=np.hypot((x-.038)*.85,y)
    mask=(1.-smooth(radius,.029,.058))
    a,b,c=(smooth(z,*q)*mask for q in BANDS[label])
    return dict(zip(BONES,(1.-a,a-b,b-c,c)))

def weights(p,side=None):
    """Input N x 3 in world BU. Below the neck, returns upper_chest=1."""
    return candidate(p,'B')

def neck_angles(roll=0.,pitch=0.,yaw=0.):
    """Degrees, positive X tilts right, Y looks down, Z looks left."""
    return dict(zip(BONES[1:],SHARES*np.array([roll,pitch,yaw])))

# Only D02's two material-coordinate lock zones can move relative to the skull.
SIG='ddee4e8875625471a1855f3aef145f2a4916981a288cc0f76ca5718a6a0c7aeb'
def _hair_weights(t,off):
    q=smooth(off[:,0],-.014,.014)
    a=smooth(t,0,13.+18*q)
    b=smooth(t,15,47)
    return np.stack((1.-a,a-b,b),axis=1)

def hair_weights(nverts):
    """N01 D02 indices. One DQ modifier on the head, without additional bone parenting."""
    assert hashlib.sha256(G.read_bytes()).hexdigest()==SIG
    group={'head':np.ones(nverts,dtype=np.float32)}
    with np.load(G) as data:
        t=data['interval'].astype(float)+data['fraction']
        for side,sign in [('L',1),('R',-1)]:
            keep=(data['labels']==sign)
            ids=data['ids'][keep]
            w=_hair_weights(t[keep],data["offset_BU"][keep])
            group['head'][ids]=w[:,0]
            for name,x in zip(('hair.','hair_tip.'),w[:,1:].T):
                a=np.zeros(nverts,dtype=np.float32)
                a[ids]=x
                group[name+side]=a
    return group

def _vector(m):
    d=np.array([m[2,1]-m[1,2],m[0,2]-m[2,0],m[1,0]-m[0,1]])
    n=np.linalg.norm(d)
    return np.rad2deg(np.arctan2(n,np.trace(m)-1.))*d/max(1.e-12,n)

def hair_angles(head_R, shoulder_L_R, shoulder_R_R, chest_R=None):
    """Return hair and tip rotation vectors (degrees), expressed in each rest world frame."""
    torso=np.eye(4) if chest_R is None else np.asarray(chest_R)
    base=torso[:3,:3].T
    h=base@np.asarray(head_R)[:3,:3]
    x,y,z=_vector(h)
    out={}
    for side,s,arm in [('L',1.,shoulder_L_R),('R',-1.,shoulder_R_R)]:
        arm=np.asarray(arm)
        turn=max(s*z,0.)
        dip=max(-s*x,0.)
        pitch=max(y,0.)
        lift=0.
        if np.asarray(arm).shape==(4,4) and torso.shape==(4,4):
            shoulder=np.array([.032,.082*s,.877])
            # Recover the physical shoulder pivot relative to the upper chest.
            delta=base@(arm[:3,:3]@shoulder+arm[:3,3]-torso[:3,3])-shoulder
            lift=np.clip(425*delta[2]+555*delta[0],0.,25.)
            lift=min(25.,lift+.18*max(0.,lift-5.))
        offset=lift+.90*turn+1.43*dip-.05*pitch+.25*max(-y,0.)-.23*max(-s*z,0.)
        out['hair.'+side]=np.array([-.70*x+s*(.25*turn+.62*dip),-.97*y-offset,-.76*z+s*.48*turn])
        out['hair_tip.'+side]=np.array([-.13*x-s*(.2*turn+.51*dip),.72*offset-.03*y,.13*z])
    return out
