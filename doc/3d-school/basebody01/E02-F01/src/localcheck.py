from fit import *
g=base[0];v=local(g['v']);k=local(np.load(W/'fitL.npz')['v']);f=g['f']
a,b,c=k[f].transpose(1,0,2);d,e,h=v[f].transpose(1,0,2);fn=unit(np.cross(b-a,c-a));on=unit(np.cross(e-d,h-d));fold=np.sum(fn*on,axis=1)
print('reversed',np.sum(fold<0), 'angles >70',np.sum(fold<.34))
print(np.unique(g['parent'][fold<0],return_counts=True))
sel=np.where(fold<0)[0];print(np.c_[v[f[sel[:4],0]],k[f[sel[:4],0]]].round(2))
