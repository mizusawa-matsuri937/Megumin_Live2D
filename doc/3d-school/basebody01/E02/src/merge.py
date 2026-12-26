"""Close the three interfaces directly in world space, without joining overlaps."""
from pathlib import Path
import hashlib,json,numpy as np
E=Path(__file__).resolve().parents[1];O=E.parent/'E01'
def sig(x):return hashlib.sha256(np.ascontiguousarray(x)).hexdigest()
w=E/'work';r=E/'research'
b=np.load(w/'cage.npz');n=np.load(r/'neck/join.npz');p=np.load(O/'research/neck/socket_tangent.npz')
j={s:np.load(r/('wrist/join_'+s+'.npz')) for s in 'LR'}
keep=n['body_keep']
for side in 'LR':keep=np.intersect1d(keep,j[side]['body_keep'])
V=[];F=[];T=[];R=[];P=[];S=[];ext={};spans={}
def verts(name,v,f,t=None):
 used=np.zeros(len(v),bool);used[f]=True
 src=np.flatnonzero(used).astype('i');l=sum(map(len,V));ii=np.full(len(v),-1,'i');ii[src]=l+np.arange(len(src),dtype='i')
 V.append(v[src].astype('f'));T.append(np.zeros(len(src),'f') if t is None else t[src])
 spans[name]=dict(v=[l,l+len(src)]);ext['v_'+name]=src
 return ii
def add(name,f,region,parent=-1):
 assert f.min()>=0 and f.max()<sum(map(len,V)),name
 l=sum(map(len,F));spans[name]['f']=[l,l+len(f)];spans[name]['source']=len(F)
 F.append(f.astype('i'));S.append(np.full(len(f),len(S),'u1'));R.append(np.broadcast_to(region,(len(f),)).astype('u1'));P.append(np.broadcast_to(parent,(len(f),)).astype('i'))
bf=b['f'][keep];ib=verts('body',b['v'],bf);add('body',ib[bf],b['region'][keep],b['parent'][keep]);ext['body_keep']=keep
q,c=np.unique(b['pi'][keep],return_counts=True);assert (c==2).all() and (np.repeat(q,2)==b['pi'][keep]).all()
ext['body_q']=ib[b['q'][q]]
assert (ext['body_q']>=0).all()
def join(name,df,other,reg):
 x=df['bridge_v'];f=df['bridge_f'];l=sum(map(len,V));ex=np.arange(len(x),dtype='i')+l
 ii=np.hstack((ib,other,ex));assert np.min(ii[f])>=0
 V.append(x.astype('f'));T.append(np.zeros(len(x),'f'));spans[name]=dict(v=[l,l+len(x)])
 add(name,ii[f],reg)
 if 'ring_indices' in df:ext[name+'_rings']=ii[df['ring_indices']]
 else:
  for k in ['upper_ring','lower_ring']:ext[name+'_'+k]=ii[df[k]]
nf=p['F'][n['neck_keep']];inu=verts('neck',p['V'],nf);add('neck',inu[nf],1);join('collar',n,inu,1)
for side,code in zip('LR',[10,20]):
 h=np.load(w/('Hand.'+side+'.npz'));d=j[side];hf=h['f'][d['hand_keep']]
 ih=verts('hand'+side,h['v'],hf,h['tint']);add('hand'+side,ih[hf],code+9);join('wrist'+side,d,ih,code+4)
V=np.vstack(V);F=np.vstack(F);T=np.concatenate(T);R=np.concatenate(R);P=np.concatenate(P);S=np.concatenate(S)
assert len(F)==2*len(V)-4 and np.isfinite(V).all()
for k in ext:
 if 'ring'in k:assert min(ext[k])>=0,k
data=dict(V=V,F=F,tint=T,region=R,parent=P,source=S,**ext)
np.savez(w/'master.npz',**data)
rep={'vertices':len(V),'triangles':len(F),'quads':len(q),'spans':spans,'sha256':{k:sig(v) for k,v in data.items()}}
(E/'records/merge.json').write_text(json.dumps(rep,indent=1));print(spans,len(V),len(F),len(q),flush=True)
