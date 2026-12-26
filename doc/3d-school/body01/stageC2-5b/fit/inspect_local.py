from carrier import *
def seam_eval(a,k):
    v=k['verts'].astype(float)*1000
    f=k['faces']
    orig=a['t'][~np.isin(a['ids'],k['removed'])]
    pp=np.vstack((v,a['p'].astype('f4').astype('d')))
    pp[len(v):]=np.round(a['p']*.001,13).astype('f4').astype('d')*1e3
    p,w=weld(pp)
    t=w[np.vstack((f,orig+len(v)))]
    de,co,pr=edges(t)
    aa,bb,cc=p[t].transpose(1,0,2);N=norm(np.cross(bb-aa,cc-aa))
    pp=pr%len(t);m=pp.min(1)<len(f)
    pp=pp[m]
    ang=np.rad2deg(np.arccos(np.clip((N[pp[:,0]]*N[pp[:,1]]).sum(1),-1,1)))
    print('angles',np.quantile(ang,[0,.5,.95,.99,.999,1]))
    badset=set()
    for i in np.nonzero(ang>75)[0]:
       idx=pp[i].min()
       inds=f[idx];mb=int((inds<len(k['seam_local'])).sum())
       if idx in badset:continue
       badset.add(idx)
       print('bad',idx,round(ang[i],1),mb,inds,N[idx].round(2),v[inds].round(3).ravel())
    print('bad facing central')
    sel=np.where((N[:len(f),0]<0)&(abs(v[f,1].mean(1))<36))[0]
    print(len(sel))
    for i in sel[::max(len(sel)//10,1)]:print(i,v[f[i]].mean(0).round(3),N[i].round(2))
    return ang
if __name__=='__main__':seam_eval(read_host(),dict(np.load(D/'patch.npz')))
