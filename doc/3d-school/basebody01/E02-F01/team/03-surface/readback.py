"""Re-measure the real exported E02-F01 lower-limb vertices without opening a .blend."""
import hashlib
from satin import *


def report(name):
    if name not in ('selected','reopen','fine'):
        raise ValueError('Use fine, selected or reopen')
    result={}
    for i,side in enumerate('LR'):
        data=np.load(W/f'{name}{side}.npz')
        v=data['v']
        g=base[i]
        ref=np.load(W/f'fit{side}.npz')['v']
        nominal=ref+np.load(HERE/'sole.npz')[side]
        assert v.shape==nominal.shape
        k=local(v,1-2*i)
        # Local coordinates reflect the R mesh. Reverse its traversal for
        # the outward normals used to identify the front-facing arc.
        f=g['f'] if i==0 else g['f'][:,::-1].copy()
        profile=profile_report(k,f)
        zz=local(nominal,1-2*i)
        compare=(zz[:,0]<55.)&(zz[:,2]<75.)
        delta=np.linalg.norm(v[compare]-nominal[compare],axis=1)
        xx=np.arange(18.,65.,.0625)
        h=section(k,f[np.all(k[f,2]<75.,axis=1)],xx,0)[:,2]
        result[side]=dict(
            world_vertex_sha256=hashlib.sha256(np.ascontiguousarray(v)).hexdigest(),
            profile=profile,
            arch_x_and_height_BU=np.round([xx[h.argmax()]*.001,h.max()*.001],8).tolist(),
            heel_max_diagonal_deg=maxima(k,g)['diagonal']['heel'][0],
            sole_comparison_local_x_lt_55_z_lt_75_mBU=dict(
                compared=len(delta),max_change_BU=float(delta.max())))
    (HERE/f'{name}_profile.json').write_text(json.dumps(result,indent=2)+'\n')
    print(name,json.dumps(result),flush=True)


if __name__=='__main__':
    report(sys.argv[1] if len(sys.argv)>1 else 'reopen')
