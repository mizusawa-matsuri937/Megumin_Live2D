"""Follow fold valleys in C25C, export local point attributes for the master shader."""
from solve import *
# Guide windows picked at measured extrema of C25C radial relief on the left-to-right
# unrolled scan. x is periodic across 800 columns. The projected line location is
# fitted independently to the underlying radial surface in every column.
seeds={
'upper':[(355,175),(380,178),(440,163),(510,150),(590,132),(670,115),(735,102),(800,80),(850,67),(895,62),(930,56),(970,52),(1000,53),(1060,61),(1120,68),(1160,68),(1200,67),(1245,64)],
'overlap':[(690,195),(755,180),(800,173),(860,164),(900,164),(940,166),(1000,172),(1060,178),(1110,179),(1140,176),(1180,178)],
'overlap_return':[(140,165),(176,163),(215,163),(250,165),(290,168),(325,171),(361,175)],
'under_knee':[(680,197),(695,201),(730,210),(800,228),(860,241),(920,250),(1000,259),(1080,265),(1120,263),(1180,255),(1260,241),(1320,228),(1400,210),(1460,200),(1510,191)],
'knee':[(0,355),(60,351),(110,346),(145,349),(200,357),(270,370),(335,383),(390,391),(420,393),(460,391),(530,384),(590,377),(665,367),(725,361),(800,355)],
'knee_lower':[(0,439),(65,443),(120,449),(200,458),(280,468),(350,476),(410,480),(465,476),(520,468),(600,456),(690,444),(760,439),(800,439)],
'calf_outer':[(90,515),(150,519),(200,526),(265,538),(315,550),(350,561),(375,568),(395,571)],
'calf_inner':[(349,584),(387,586),(410,581),(450,580),(510,578),(560,573),(615,567),(675,556),(735,549),(800,542),(845,537),(883,534),(930,535)],
'calf':[(0,619),(40,609),(100,597),(140,595),(200,600),(265,613),(320,630),(390,651),(440,664),(500,673),(560,675),(600,672),(650,660),(700,649),(750,633),(800,619)],
'ankle':[(0,729),(65,746),(145,756),(204,760),(280,763),(334,762),(365,757),(410,751),(465,742),(520,732),(570,718),(620,707),(655,705),(690,709),(730,716),(800,729)],
'ankle_return':[(323,762),(367,772),(410,784),(460,794),(520,802),(583,808)],
'ankle_back':[(14,776),(45,767),(84,760),(110,756)]
}
periodic={'knee','knee_lower','calf','ankle'}
alt='--alt' in sys.argv
suffix='_alt' if alt else ''
if alt:
    # At the calf the concave valley switches from one side to the other
    # of the *same* lip. Follow the measured radial slope through this turn.
    del seeds['calf_inner'],seeds['calf_outer']
    seeds['calf_turn']=[(0,542),(45,535),(70,528),(86,523),(110,516),
         (150,519),(200,526),(265,538),(315,550),(350,561),(379,568),
         (396,575),(410,581),(450,580),(510,578),(560,573),(615,567),
         (675,556),(735,549),(800,542)]
    periodic.add('calf_turn')
    seeds['upper'] += [(1260,59),(1275,58)]
def ease(x):
    t=np.clip(x,0.,1.)
    return t*t*(3-2*t)
def interp_curve(name,guide):
    per=name in periodic
    ax,ay=np.asarray(guide).T
    xx=np.arange(ax[0],ax[-1]+int(not per))
    col=xx%W
    prior=smooth(np.interp(xx,ax,ay),4.2,0,per)
    ref=prior.round().astype(int)
    # Find narrow grooves first, then weight the recessed lip and steepest local relief.
    ix=np.arange(-9,10)[:,None]+ref
    inside=valid[ix,col]
    valley=np.clip(-diff[ix,col],0,.32)*inside
    tail=np.abs(np.gradient(d1-d3,axis=0)[ix,col])*inside
    corr=.89*valley+.45*np.clip(tail,0,.25)
    if alt:
        corr=.80*valley+.86*np.clip(tail,0,.23)
    # Angular filtering reduces sensitivity to the irregular tessellation.
    energy=smooth(corr,1.3,1,per)
    j=energy*np.exp(-.5*((ix-prior)/3.15)**2)
    mean=(j*ix).sum(0)/(j.sum(0)+1e-12)
    mean=np.where(j.max(0)>.018,mean,prior)
    cy=smooth(.12*prior+.88*mean,3.8,0,per)
    # Accept only folds supported by actual local radial variation. A weakening
    # relief gradually removes the line rather than creating parallel stripes.
    evidence=(energy*np.exp(-.5*((ix-cy)/3.2)**2)).max(0)
    strength=smooth(ease((evidence-.013)/.053),8.5,0,per)
    if alt:
        # Let the positive side of the same fold contribute to the local
        # evidence, even where a shallow recess nearly disappears.
        pos=(inside*np.maximum(diff[ix,col],0)*np.exp(-.5*((ix-cy)/6.0)**2)).max(0)
        real=np.maximum(evidence,.74*pos)
        strength=smooth(ease((real-.010)/.052),9.5,0,per)
    strength*=.81+.19*ease(smooth((evidence-.060)/.105,6.,0,per))
    if not per:
        strength*=ease(np.minimum(xx-xx[0],xx[-1]-xx)/16)
    return xx,cy,strength,evidence
curves={k:interp_curve(k,g) for k,g in seeds.items()}
def measure(x,y):
    c1=np.zeros_like(y,dtype=float)
    c2=c1.copy()
    for name,(a,b,c,e) in curves.items():
        if name in periodic:
            samples=[x]
            cx=np.r_[a,a[-1]+1]
            cy=np.r_[b,b[0]]
            cw=np.r_[c,c[0]]
        else:
            cx=a;cy=b;cw=c
            samples=[x+i*W for i in range(int(cx[-1])//W+1)]
        for at in samples:
            center=np.interp(at,cx,cy)
            weight=np.interp(at,cx,cw,left=0,right=0)
            slope=np.interp(at,cx,np.gradient(cy))
            dz=(y-center)*unit/np.sqrt(1.+slope*slope)
            # Vertex density is uneven. The nominal width is broad enough for
            # continuous interpolation across tessellated fold boundaries.
            line=np.exp(-.5*(dz/.385)**2)
            shadow=np.exp(-.5*((dz-.76)/.91)**2)*ease((dz+1.23)/1.65)
            c1=np.maximum(c1,weight*line)
            c2=np.maximum(c2,np.sqrt(weight)*shadow)
    return c1,c2
def build():
    ink,shade=measure(u,v)
    # Transition to skin and boot materials remains under their own shading.
    permitted=np.zeros(len(ids),bool)
    permitted[ft[mat[idx]==wrap].ravel()]=True
    ink[~permitted]=0;shade[~permitted]=0
    ink[ink<.0005]=0;shade[shade<.0005]=0
    keep=permitted&((ink>0)|(shade>0))
    assert np.isfinite(ink).all() and np.isfinite(shade).all()
    assert (ink>=0).all() and (shade>=0).all() and max(ink.max(),shade.max())<=1.00001
    assert (p[keep,1]<0).all()
    print('active',keep.sum(),'ink',int((ink>.05).sum()),'shade',int((shade>.05).sum()),'ranges',p[keep].min(axis=0),p[keep].max(axis=0))
    out=root/('lines'+suffix+'.pending.npz')
    np.savez_compressed(out,ids=ids[keep].astype(np.int32),ink=ink[keep].astype(np.float32),shade=shade[keep].astype(np.float32))
    out.replace(root/('lines'+suffix+'.npz'))
    print('verifying active rows')
    for key,(a,b,c,e) in curves.items():
        print(key, np.round(np.percentile(c,[0,10,50,90,100]),3))
    return ink,shade
if __name__=='__main__':
    ink,shade=build()
    if '--lab' in sys.argv:
        y0,x0=np.indices((H,W),dtype=float)
        i,s=measure(x0,y0)
        gray=np.where(valid,126+diff*350,30)
        raw=np.stack([gray]*3,axis=2)
        png('paths'+suffix,raw*(1.-.82*i[:,:,None])+np.array([247,53,60])[None,None,:]*.82*i[:,:,None])
        if not alt:png('maps',np.stack([i,np.zeros_like(i),s],axis=2)*255)

