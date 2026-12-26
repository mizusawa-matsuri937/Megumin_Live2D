"""Horizontal physical cross sections at the central hem. x points forward."""
import numpy as np

def bind(data,cloth):
    global tri,z0,z1,slot,ids,keys
    v,t,ids=(data[k] for k in ['v','t','ids'])
    slot=np.full(5173784,-1,'i')
    slot[cloth['ids']]=cloth['zone']
    keys=cloth['keys']
    tri=v[t].astype(float)
    z0,z1=tri[:,:,2].min(1),tri[:,:,2].max(1)

def section(height):
    mask=(z0<=height)&(z1>height)
    points=tri[mask];z=points[:,:,2]
    a,b=np.where((z>height)!=(z[:,[1,2,0]]>height))
    lo=points[a,b];hi=points[a,(b+1)%3]
    u=(height-lo[:,2])/(hi[:,2]-lo[:,2])
    ends=(lo[:,:2]*(1-u)[:,None]+hi[:,:2]*u[:,None]).reshape(-1,2,2)
    return ends,slot[ids[mask]],ids[mask]
def probe(height,yy):
    lines,code,faces=section(height)
    result=[]
    for y in yy:
        use=(lines[:,0,1]>y)!=(lines[:,1,1]>y)
        a,b=lines[use].transpose(1,0,2)
        q=a+(b-a)*((y-a[:,1])/(b[:,1]-a[:,1]))[:,None]
        front=np.argsort(-q[:,0]);front=front[q[front,0]>.041]
        result.append((y,[(q[k,0],str(keys[code[use][k]]),faces[use][k]) for k in front]))
    return result
