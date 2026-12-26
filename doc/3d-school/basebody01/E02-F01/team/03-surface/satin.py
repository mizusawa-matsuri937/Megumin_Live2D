"""Reflow the lateral transitions on measured horizontal cross-sections."""
from polish import *
from scipy.interpolate import CubicSpline


def horizontal_vault(v, f, g):
    x, y, z = v.T
    zz = np.arange(12.,52., .25)
    sections = section(v,f,zz)
    X = np.interp(z, zz, gaussian_filter1d(sections[:,3], 4.8))
    low = np.interp(z, zz, gaussian_filter1d(sections[:,1], 4.8))
    high = np.interp(z, zz, gaussian_filter1d(sections[:,4], 4.8))
    # Center the widest part on the ankle below the tibia. As the dorsal
    # wall broadens, its maximum shifts slightly toward the forefoot.
    xp = [12.,16.,18.,20.,22.,25.,28.,30.,34.,38.,42.,48.,52.]
    cp = [52.,47.,41.,34.,30.,27.5,25.9,24.9,23.,21.,19.4,18.,17.]
    yp = [-2.,-2.,-1.9,-1.85,-1.75,-1.65,-1.5,-1.35,-.85,-.35,-.12,0.,0.]
    center = CubicSpline(xp,cp)(np.clip(z,12.,52.))
    crest_y = CubicSpline(xp,yp)(np.clip(z,12.,52.))
    span = np.maximum(X-center, .01)
    t = (x-center)/span
    # Preserve both the crest and the silhouette. The interpolated vault
    # removes abrupt changes of the apparent light angle at either side.
    y0=np.where(y>crest_y,high,low)
    ref = crest_y + (y0-crest_y)*np.sqrt(np.maximum(0.,1.-np.square(np.minimum(1.,np.maximum(0.,t)))))
    w=fade(z,16.8,25.5)*fade(z,44.,33.)*fade(t,-.07,.23)*fade(t,.992,.75)
    w*=fade(x,62.,47.)*fade(abs(y-crest_y),2.,7.)
    d = np.clip(ref-y,-1.9,1.9)*w
    p = v.copy()
    p[:,1] += d
    mask = fade(z,14.,23.)*fade(z,45.,34.)*fade(x,14.,23.)*fade(x,66.,55.)*fade(abs(y),2.,8.)
    p = fair_surface(p,f,g,4.3,.98*mask)
    p = fair_surface(p,f,g,3.5,.85*mask)
    return p


def roll(v, f, g):
    # Preserve heel contact; broaden the support transition into the arch,
    # remove isolated high diagonal angles beside the leading edge.
    p=v.copy()
    x,y,z=v.T
    w=fade(x,14.,22.)*fade(x,44.,33.)*fade(z,18.,10.)*fade(abs(y),3.,10.)
    min_z=fade(z,.001,.9)
    for _ in range(16):
        p+=.48*(w*min_z)[:,None]*(g@p-p)
    return p


def export(p, file):
    original=[local(g['v'],s) for g,s in zip(base,[1,-1])]
    vertices = [np.load(W/f'fit{k}.npz')['v'] for k in 'LR']
    left,right=[local(v,s) for v,s in zip(vertices,[1,-1])]
    _,mirror=cKDTree(original[0]).query(original[1])
    g=base[0]
    d=p-left
    result=dict(max_offset_mBU=round(np.linalg.norm(d,axis=1).max(),4),
                profile=profile_report(p,g['f']))
    deltas={}
    for k,s,fit,before,g0,o,shift in zip('LR',[1,-1],vertices,[left,right],base,original,[d,d[mirror]]):
        world_v=world(before+shift,s)
        delta=world_v-fit
        assert not delta[before[:,2]>80.].any()
        assert not delta[before[:,0]>75.01].any()
        assert not delta[before[:,2]<.001].any()
        assert world_v[:,2].min()==fit[:,2].min()
        deltas[k]=delta
        result[k]=geometry_report(local(fit+delta,s),g0,o)
        result[k]['peaks']=maxima(local(fit+delta,s),g0)
        assert result[k]['flipped']==0
    print(file,json.dumps(result,ensure_ascii=False),flush=True)
    (HERE/f'{file}.json').write_text(json.dumps(result,indent=2)+'\n')
    np.savez_compressed(HERE/f'{file}.npz',**deltas)


def main():
    g=base[0]
    v=local(np.load(W/'fitL.npz')['v'] + np.load(HERE/'polish.npz')['L'])
    graph=adjacency(v,g['q'])
    p=horizontal_vault(v,g['f'],graph)
    p=roll(p,g['f'],graph)
    export(p,'satin')


if __name__=='__main__':
    main()
