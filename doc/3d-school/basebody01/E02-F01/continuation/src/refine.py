"""Evaluate the roots separately from the support and the approved distal arc."""
from combine import *
def smoother(x,a,b):
    y=np.clip((x-a)/(b-a),0,1)
    return y**3*(10-15*y+6*y*y)
def extras(side,style):
    t=np.load(R/'team/01/tip.npz')[side].copy()
    if style==0:return t
    sg=1 if side=='L' else -1
    r=np.load(W/('refine'+side+'.npz'))
    x,y,z=(r['v'].astype('d')*[1000.,sg*1000.,1000.]-[0,66.7 if sg>0 else 67.4,18]).T
    delta=np.zeros((len(x),3))
    for i,(cx,cy,change) in enumerate([(84.9,-8.38,1.),(84.8,.6,.65),(81.4,8.5,.36),(78.,15.24,.24)]):
        dy=y-cy-.124*(x-cx)
        window=smoother(z,7.35,11.5)*smoother(x,cx-11,cx-4)*smoother(x,cx+7.5,cx+3.2)
        weight=change*window*np.exp(-((x-cx)/4.9)**2-(dy/3.04)**2)
        if style==1:
            delta[:,0]+=.33*weight
            delta[:,1]-=.165*dy*weight
            delta[:,2]-=.32*weight
        if style==2:
            delta[:,0]+=.46*weight
            delta[:,1]-=.19*dy*weight
            delta[:,2]+=.20*weight
    mask=r['uvw'][:,2]>0
    delta[mask]=0.
    # Diffuse changes along connected quads only. Preserve the nail region and all pads.
    q=r['q'];i=q.ravel();j=np.roll(q,1,1).ravel()
    for _ in range(7):
        n=np.bincount(i,minlength=len(x))
        b=np.column_stack([np.bincount(i,weights=channel[j],minlength=len(x)) for channel in delta.T])
        delta=.43*delta+.57*b/np.maximum(1,n)[:,None]
        delta[mask|(z<5.6)|(x<65)]=0
    return (t+delta*[.001,.001*sg,.001]).astype('f')
def merge(tag,style,web='refine',nail='nail'):
    np.savez_compressed(W/(tag+'-extra.npz'),**{k:extras(k,style)for k in 'LR'})
    mix(tag,web,'outline',nail,extra=tag+'-extra')
if __name__=='__main__':
    for tag,i in [('bound',0),('blend',1),('lite',2)]:merge(tag,i)
