"""C2-5b geometry and albedo input. No writes to model or image sources."""
from pathlib import Path
from io import BytesIO
import numpy as np,struct,json
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
D=Path(__file__).resolve().parent
BODY=D.parents[1]
BASE=BODY/'stageC'/'compatible'/'C01_blender.glb'
def colors(uv):
    with open(BASE,'rb') as f:
        f.seek(12); n,_=struct.unpack('<II',f.read(8)); d=json.loads(f.read(n))
        t=d['materials'][0]['pbrMetallicRoughness']['baseColorTexture']['index']
        img=d['images'][d['textures'][t]['source']]
        src=d['bufferViews'][img['bufferView']]
        f.seek(8+src['byteOffset'],1)
        a=np.asarray(Image.open(BytesIO(f.read(src['byteLength']))).convert('RGB'))
    u,v=uv.T
    x=(u*a.shape[1]-.5).clip(0,a.shape[1]-1.001)
    y=((1-v)*a.shape[0]-.5).clip(0,a.shape[0]-1.001)
    xx=x.astype('i');yy=y.astype('i')
    x=(x-xx)[:,None];y=(y-yy)[:,None]
    return np.round((a[yy,xx]*(1-x)+a[yy,xx+1]*x)*(1-y)+(a[yy+1,xx]*(1-x)+a[yy+1,xx+1]*x)*y).astype('uint8')
def mesh(host):
    d=np.load(host)
    v=d['verts'];f=d['faces']
    ids=np.flatnonzero((d['zone']==0)&(v[f[:,0],2]<.649)&(abs(v[f[:,0],1])<.123)&(v[f[:,0],0]>-.055)).astype('i')
    tris=f[ids]
    uv=d['uv'][ids].mean(1)
    uniq,ind=np.unique(tris,return_inverse=True)
    s=v[uniq]
    _,first,equiv=np.unique(s.view('V12').ravel(),return_inverse=True,return_index=True)
    return ids,s[first],equiv[ind].reshape(-1,3).astype('i'),colors(uv)
def graph(t):
    lo=np.minimum(t,t[:,[1,2,0]]);hi=np.maximum(t,t[:,[1,2,0]])
    e=((lo.astype(np.int64)<<32)+hi).reshape(-1)
    seq=e.argsort()
    sorted_e=e[seq]
    matched=sorted_e[1:]==sorted_e[:-1]
    # Equal-position edges also link pre-existing collapsed triangles.
    # The audit rebuilds adjacency after excluding these from its sample.
    i=seq[:-1][matched]//3;j=seq[1:][matched]//3
    edge=sorted_e[1:][matched]
    return i.astype('i'),j.astype('i'),(edge>>32).astype('i'),(edge&0xffffffff).astype('i')
def comp(n,i,j,mask):
    use=mask[i]&mask[j]
    mat=coo_matrix((np.ones(np.count_nonzero(use),np.uint8),(i[use],j[use])),shape=(n,n)).tocsr()
    _,labels=connected_components(mat,directed=False)
    return labels
def load(host):
    ids,v,t,c=mesh(host)
    i,j,e,f=graph(t)
    return dict(ids=ids,v=v,t=t,c=c,p=v[t].mean(1),i=i,j=j,e=e,f=f)
