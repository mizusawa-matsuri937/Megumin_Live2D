from arm_eval import *
from trial import save,stats,baseline

def weightsD(p,s,blend=.376):
    t,r,a,u = arm.project(p,s)
    b = (1-blend)*arm.smooth(t,-.066,.066)+blend*arm.smooth(t,-.03036,.03036)
    roll=arm.smooth(a,.052,.132)
    w=arm.smooth(u,-.016,.016)
    return np.column_stack([1-b,b*(1-roll),b*roll*(1-w),b*roll*w])

def main():
    data=load('arms')
    rec=baseline()
    for s in 'LR':
        patch=section(data,s,lambda t,r,a,u:(t>-.085)&(t<.085))
        p,f,ids,fids=patch
        probe=Probe(patch,s)
        trial=rec['sides'][s]=dict(info=stats(patch,s),probes=[])
        for blend in [.275,.315,.345,.376,.395,.415]:
            w=weightsD(p,s,blend)
            runs=[]
            for a in [(30,), (60,), (90,), (109,), (119,), (120,), (125,), (130,), (130,60),(130,-60), (131,), (132,), (133,)]:
                v,q=deform(p,s,a,weights=w)
                info=probe.measure(v,q)
                left=crop((v,f,ids,fids),probe.t<-.022)
                right=crop((v,f,ids,fids),probe.t>.022)
                info['gap']=Surface(*left).check(Surface(*right))
                runs.append(dict(FK=a,**info))
            trial['probes'].append(dict(blend=blend,tests=runs))
            m=runs[7]
            print(s,blend,'130°',*(round(m[k],5) for k in ['volume_ratio','min_singular','max_singular','dihedral_max','normal_vs_rigid_min_cos','contacts']), 'min_gap',round(m['gap']['distance_BU'],7),'extra130+',[(r['FK'],r['contacts']) for r in runs[8:]])
    save('dual.json',rec)
if __name__=='__main__':main()
