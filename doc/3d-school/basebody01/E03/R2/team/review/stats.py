from seam import *
def summarise(n):
 rec=json.loads((P/(n+'.json')).read_text())
 d=np.load(P/(n+'.npz'));aa,a,w=d['heading'],d['angle'],d['segment_length']
 h=d['mid'];p=d['points'];q=p[(p[:,0,1]*p[:,1,1]<=0)&(p[:,:,0].mean(1)>.05)]
 t=-q[:,0,1]/(q[:,1,1]-q[:,0,1]);pt=q[:,0]+t[:,None]*(q[:,1]-q[:,0])
 print(n,rec['single_loop'],rec['pairs'],pt)
 for lim in [0,60,70,80,90]:
  b=(abs(aa)>=lim)&(abs(aa)<(lim+10 if lim else 60));print(lim,b.sum(),np.round([(w[b]@a[b])/w[b].sum(),quant(a[b],w[b])['p95'],np.max(a[b])],2))
if __name__=='__main__':
 for n in sys.argv[1:]:summarise(n)
