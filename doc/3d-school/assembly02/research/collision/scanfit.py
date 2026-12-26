from run import *
def restrict(v,f,x,y,z):
    mask=(abs(v[:,1])<y)&(v[:,0]<x)&(v[:,2]<z)
    return Mesh(*compact(v,f[mask[f].any(1)]))
def measure(xvals,zvals,H=.205):
    with np.load(WORK/'head.npz') as d:
        v=d['v'].astype('f8');f=d['f']
    c=np.load(WORK/'body07.npz')
    collar=Mesh(c['v'],c['f'])
    b=np.load(WORK/'body01.npz');neck=Mesh(*compact(b['v'],b['f'][b['mat']==22]))
    hair=(np.load(WORK/'head_hair.npy')>.5)
    h=restrict(v,f[hair],.02,.14,.465)
    face=restrict(v,f[~hair],.22,.10,.49)
    print('z x rearHair/collar rearHair/neck neck/face')
    rows=[]
    for z in zvals:
        for x in xvals:
            M=fit(x,z,H,-.000244140625*H/.6077567637,0)
            h.pose(M);face.pose(M)
            a1,a2,a3=h.check(collar),h.check(neck),face.check(neck)
            print(round(z,6),round(x,6),*[(round(r['distance_BU'],6),r['contacts']) for r in (a1,a2,a3)],flush=True)
            rows.append([x,z,a1,a2,a3])
    return rows
if __name__=='__main__':
    rows=measure(np.arange(.026,.041,.002),np.arange(.948,.956,.001))
    (ROOT/'scanfit.json').write_text(json.dumps(rows,indent=1))

