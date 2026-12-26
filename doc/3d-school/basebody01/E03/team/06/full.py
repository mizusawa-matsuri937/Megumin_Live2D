"""Serial local checks over N01 extracted hand/glove triangles and DQ test frames.
A02 BVH skips shared points on each shell. This is not the global QA scan.
"""
import gc,resource,time,hashlib,sys
from study import *
from grip_check import kernel,distal
from hands import transfer_key
from original_fields import original_fields
import hands

def peak():return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**20,1)
def points(part,side,pose,t=1.,candidate='B'):
    s=part+side
    p=get(s)
    if pose=='open':return p
    if pose in ('key_rod','key_half'):
        if side=='L':return get(s,pose[4:])
        left=get(part+'L')
        left_key=get(part+'L',pose[4:])
        il=ir=0; n=len(p)
        if part=='hand':
            il=int(np.searchsorted(get('handL','ids'),118599))
            ir=int(np.searchsorted(get('handR','ids'),2002587))
            n=1875883
        p[ir:ir+n]=transfer_key(left[il:il+n],left_key[il:il+n],p[ir:ir+n])
        return p
    if pose=='half_rod':
        start=points(part,side,'key_half')
        key=points(part,side,'key_rod')
        return (start+t*(key-start)).astype('f')
    if pose=='base_half':
        key=points(part,side,'key_half')
        return (p+t*(key-p)).astype('f')
    if pose=='linear_rod':
        key=points(part,side,'key_rod')
        return (p+t*(key-p)).astype('f')
    for i in range(0,len(p),65536):
        block=p[i:i+65536]
        block[:]=deform(block,side,pose,t,linear=candidate=='LBS')[0]
    return p

def pair_some(mesh,b,first,other,**kwargs):
    report,samples=mesh.check(b,contact_cap=6,**kwargs)
    if 'face_ids' in report:
        fa,fb=report.pop('face_ids')
        report['original_triangles']=[int(get(first,'faces')[fa]),int(get(other,'faces')[fb])]
    if report['contacts']:
        ids=get(first,'faces')
        ids2=ids if other==first else get(other,'faces')
        report['examples']=[dict(original_triangles=[int(ids[int(x[0])]),int(ids2[int(x[1])])],position_BU=x[2:5].tolist()) for x in samples]
    return report

def run(side,pose,t=1.,candidate='B',recheck_distal=True):
    Mesh=kernel()
    start=time.monotonic()
    hp=points('hand',side,pose,t,candidate)
    gv=points('glove',side,pose,t,candidate)
    hand='hand'+side;glove='glove'+side
    hf=get(hand,'f'); gf=get(glove,'f')
    report={'pose':pose,'side':side,'fraction':t,'candidate':candidate,'hand_vertices':len(hp),'hand_triangles':len(hf),
            'glove_vertices':len(gv),'glove_triangles':len(gf),'inputs':'E03/work/',
            'space':'N01 rest wrist. Skin and G02 only. Nonadjacent self contacts exclude all shared-coordinate pairs.'}
    if recheck_distal:
        q=local(get(hand),side)
        report['distal']=distal(hp,q,hf,get(hand,'faces'))
        del q
        gc.collect()
    H=Mesh(hp,hf)
    del hp,hf
    G=Mesh(gv,gf)
    del gv,gf
    gc.collect()
    print(pose,side,'BVH ready',round(time.monotonic()-start,2),peak(),flush=True)
    report['glove_skin']=pair_some(H,G,hand,glove)
    print('glove-skin',report['glove_skin'].get('distance_BU'),report['glove_skin']['contacts'],flush=True)
    report['glove_self']=pair_some(G,G,glove,glove,ignore_shared=True,overlap_only=True)
    del G
    report['hand_self']=pair_some(H,H,hand,hand,ignore_shared=True,overlap_only=True)
    del H
    report['elapsed']=round(time.monotonic()-start,3)
    report['peak_MiB']=peak()
    filename=HERE/f'full_{side}_{pose}_{round(100*t):03d}_{candidate}.json'
    filename.write_text(json.dumps(report,indent=2)+'\n')
    print('self hand/glove',report['hand_self']['contacts'],report['glove_self']['contacts'],'elapsed',report['elapsed'],'peak',peak(),flush=True)
    return report

if __name__=='__main__':
    for name in sys.argv[1:]:
        side,pose,strength,candidate=name.split(':')
        current=hands._fields
        if candidate=='A':hands._fields=original_fields
        run(side,pose,float(strength),candidate)
        hands._fields=current
        gc.collect()
