"""Tidy only the tiny strip beside the heel support on the satin surface."""
from satin import *


def main():
    left,right=[local(g['v'],s) for g,s in zip(base,[1,-1])]
    _,link=cKDTree(left).query(right)
    raw=np.load(HERE/'satin.npz')
    g=base[0]
    fit=np.load(W/'fitL.npz')['v']
    k=local(fit + raw['L'])
    graph=adjacency(k,g['q'])
    x,y,z=k.T
    w=fade(x,5.,13.)*fade(x,30.,21.)*fade(abs(y),2.,7.)*fade(z,4.5,1.7)
    dist=cKDTree(k[z<.001]).query(k)[0]
    w*=fade(z,.001,.30)*fade(dist,0.,3.)
    p=k.copy()
    for _ in range(3):
        p=fair_surface(p,g['f'],graph,1.85,.8*w)
    # Export is against fit, as in all other variants. The right offsets
    # outside the area of influence must remain bit-identical to satin.
    d=p-k
    deltas={}
    result=dict(profile=profile_report(p,g['f']))
    for side,sign,shift,g0,o in zip('LR',[1,-1],[d,d[link]],base,[left,right]):
        fit=np.load(W/f'fit{side}.npz')['v']
        satin=fit+raw[side]
        prev=local(satin,sign)
        out=world(prev+shift,sign)
        actual=local(out,sign)
        delta=out-fit
        delta[~shift.any(1)]=raw[side][~shift.any(1)]
        assert np.array_equal(fit+delta,out)
        assert not (out[prev[:,2]<.001]!=satin[prev[:,2]<.001]).any()
        assert out[:,2].min()==satin[:,2].min()
        moved=(out!=satin).any(1)
        assert (prev[moved,0]>5.).all() and (prev[moved,0]<30.).all()
        assert (prev[moved,2]<4.5).all()
        assert np.max(abs(shift))<.000065*1000
        deltas[side]=delta
        row=geometry_report(actual,g0,o)
        row['peaks']=maxima(actual,g0)
        row['vs_satin']=dict(
            moved=int(moved.sum()),
            maximum_change_BU=float(np.linalg.norm(out-satin,axis=1).max()),
            minimum_BU=satin[moved].min(axis=0).astype(float).round(8).tolist(),
            maximum_BU=satin[moved].max(axis=0).astype(float).round(8).tolist())
        result[side]=row
        assert row['flipped']==0
        assert row['peaks']['diagonal']['heel'][0]<13.
    (HERE/'sole.json').write_text(json.dumps(result,indent=2)+'\n')
    np.savez_compressed(HERE/'sole.npz',**deltas)
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
