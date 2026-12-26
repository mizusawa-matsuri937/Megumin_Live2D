"""Compose the selected version from the measured control trials."""
from refine import *
def final_delta(k):
    edge=extras(k,0)
    arch=extras(k,1)-edge
    v=np.load(W/('refine'+k+'.npz'))['v'].astype('d')
    y=(v[:,1]-.0667 if k=='L' else -v[:,1]-.0674)*1000
    # Keep the gentler profile near the hallux. Leave the third web and
    # the lateral edge to the independently optimized quad patch.
    retained=.68*smoother(y,7,1.6)
    return (.86*edge+retained[:,None]*arch).astype('f')
if __name__=='__main__':
    assert not (R/'model/Megumin_BaseBody_E02_F01_R2.blend').exists()
    np.savez_compressed(W/'chosen-extra.npz',**{k:final_delta(k) for k in 'LR'})
    mix('chosen','finish','outline','round',extra='chosen-extra')
    for k in 'LR':
        before=np.load(P/'work'/('reopen'+k+'.npz'))['v']
        after=np.load(W/('chosen'+k+'.npz'))['v']
        assert np.array_equal(after[before[:,2]>=.060],before[before[:,2]>=.060])
        assert np.array_equal(after[before[:,2]<=.0197],before[before[:,2]<=.0197])
        print(k,'max changed z',after[(before!=after).any(1),2].max())
