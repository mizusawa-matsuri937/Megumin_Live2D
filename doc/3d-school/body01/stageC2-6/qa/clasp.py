"""Orthographic first-hit audit of the bright line beneath clasp support in r90/l90."""
from audit import *
from PIL import Image
import subprocess,tempfile,struct
from collections import Counter

# Reuse just the self-contained static ray runner, with the temporary directory redirected.
prior=read(B/'stageC2-5b/qa/cover.py')
scope=dict(np=np,struct=struct,tempfile=tempfile,subprocess=subprocess,os=os,D=S)
(S/'occlusion.cpp').write_text(read(B/'stageC2-5b/qa/occlusion.cpp'))
exec(prior[prior.index('def trace('):prior.index('def ends(')],scope)
trace=scope['trace']

def camera(key):
    view=get(D.parent/'records/C25C_1.json')['color/'+key]
    rig=view['rig'];w,h=rig['size'][:2]
    m=np.array(rig['xf']);rot=m[:3,:3]
    loc=m[:3,3];p=np.array(rig['projection']);inv=np.linalg.inv(rot)
    scale=np.array([w*.5*p[0,0],-.5*h*p[1,1]])
    off=np.array([w/2,h/2])
    def rays(xy):return ((xy-off)/scale)@rot[:,:2].T+loc
    def proj(pt):return (np.asarray(pt,dtype=float)-loc)@inv[:2,:].T*scale+off
    return proj,rays,-rot[:,2]/np.linalg.norm(rot[:,2]),view['sha256'],float(1./scale[0])

def projected_models(proj,box):
    lst=[];lookup=[]
    lo=np.array(box[:2]);hi=np.array(box[2:])
    for m in spec:
        a,b=m['minimum'],m['maximum']
        corners=np.array([[x,y,z] for x in (a[0],b[0]) for y in (a[1],b[1]) for z in (a[2],b[2])])
        q=proj(corners)
        if np.any(q.min(0)>hi) or np.any(q.max(0)<lo):continue
        ob=load(m);q=proj(ob.p);f=ob.f
        use=np.ones(len(f),bool)
        for k in (0,1):
            low=q[:,k]<lo[k];high=q[:,k]>hi[k];i,j,l=f.T
            use&=~((low[i]&low[j]&low[l])|(high[i]&high[j]&high[l]))
        if use.any():
            lst.append(ob.subset(use,drop_flat=True))
            lookup.append(np.full(len(lst[-1].f),m['id']))
    return lst,np.concatenate([*lookup,[-1]])
def examine(key,mid):
    proj,rays,d,sha_in,scale=camera(key)
    src=D.parent/'review/C25C/color'/(key+'.png')
    assert sha(src)==sha_in
    im=Image.open(src)
    projected,lookup=projected_models(proj,[mid-6,346,mid+7,363])
    nx,ny=13,17
    xs=np.arange(mid-6,mid+7);ys=np.arange(346,363)
    x,y=np.meshgrid(xs,ys)
    samples=16;u=(np.arange(samples)+.5)/samples
    offsets=np.stack(np.meshgrid(u,u),axis=-1).reshape(-1,2)
    c=np.stack([x,y],axis=-1).reshape(-1,1,2)
    # Pixel centers separately, then a 16x16 intra-pixel grid. Dense column profile at 1/512 px.
    dense_y=346+(np.arange(ny*512)+.5)/512
    scan=np.stack(np.meshgrid(xs+.5,dense_y),axis=-1).reshape(-1,2)
    allpoints=np.vstack([c[:,0]+.5,(c+offsets).reshape(-1,2),scan])
    hits=trace(projected,rays(allpoints),d[None,:])[0];labels=lookup[hits]
    centers=labels[:nx*ny].reshape(ny,nx)
    grid=labels[nx*ny:-len(scan)].reshape(ny,nx,-1)
    dense=labels[-len(scan):].reshape(-1,nx)
    cols=[];region=[]
    for i,col in enumerate(xs):
        labels=dense[:,i]
        ix=np.r_[0,np.flatnonzero(labels[1:]!=labels[:-1])+1,len(labels)]
        spans=[dict(id=int(labels[a]),start_y=346+a/512.,end_y=346+b/512.) for a,b in zip(ix,ix[1:])]
        cols.append(dict(x=int(col),spans=spans))
    for j,row in enumerate(ys):
        for i,col in enumerate(xs):
            if abs(col-mid)>2 or not 352<=row<=356:continue
            region.append(dict(x=int(col),y=int(row),first_id=int(centers[j,i]),counts_per_256={str(k):int(n) for k,n in zip(*np.unique(grid[j,i],return_counts=True))},rgb=list(im.getpixel((int(col),int(row))))))
    print(key,'unit',scale,'mid',cols[6],flush=True)
    print(key,'patch',[(i['x'],i['y'],i['first_id'],i['counts_per_256']) for i in region if i['y'] in [353,354]],flush=True)
    return dict(view=key,file_sha256=sha_in,unit_BU_per_pixel=scale,center_x=mid,columns=cols,central_5x5=region)

def main():
    out=dict(sha256=meta['sha256'],label_key={str(m['id']):m['name']for m in spec}|{'-1':'background'},
             views=[examine('r90',755),examine('l90',364)])
    with Engine() as e:
        out['distances']=[e.collide(load(spec[i]),load(spec[j])) for i,j in [(14,20),(15,20),(14,15)]]
    save(D/'clasp.json',out)
    print([q['min_gap_BU'] for q in out['distances']])
if __name__=='__main__':main()

