"""Static material partitions on C01 retained surfaces. World lengths in this script are 0.001 Blender units."""
from sample import *
from preview import sheet,view

keys=np.array(['coat','lining','motif','hem','belt','buckle','skirt','skirt_inner','skin','leg'])
cp=np.array([[50,73,100],[151,25,68],[245,166,24],[113,53,31],[180,91,37],[78,194,210],[251,158,189],[161,90,164],[253,211,165],[168,198,185]],np.uint8)
def legs(ids,source=None):
 if source is None:source=D.parent/'legs/regions.npz'
 body=np.zeros(len(ids),bool)
 with np.load(source) as d:
  idx=d['ids']
  assert np.array_equal(ids[idx],idx)
  body[idx]=True
 return body
def initial(p,norm,rgb,rough,metal,adj,dead,leg):
 x,y,z=p.T;Y=abs(y);nx,ny,nz=norm.T
 r,g,b=rgb.T.astype('f')
 zone=np.zeros(len(p),'b')
 zone[(r-g-.22*(b-42)>55)&(b>g+8)]=1
 zone[(r>144)&(r-g>60)&(g>b+15)&(Y>106)&(z<459)]=2
 waist=(z>640)&(z<710)&(x>40)&(Y<85)
 trim=(z>518)&(z<586)&(x>-37)&(Y<120)
 brown=(g-b>=-3)&(r-b>28)&(g<85)&(b<84)
 zone[trim&brown]=3; zone[waist&brown]=4
 pink=(z>511)&(z<720)&(Y<119)&(g>=80)&(b>87)&(r>131)
 zone[pink]=7
 # Pink outer panels vs shadow-pink cloth folded behind them.
 zone[pink&((r+g+b)>486)&(nx>-.1)&(x>65)]=6
 zone[pink&(z>688)&(x>69)]=6
 zone[waist&(x>76)&(Y<37)&(metal>105)]=5
 zone[z>900]=8;zone[leg]=9
 # Keep bright outward-facing folds contiguous despite the baked occlusion line.
 zone[(zone==7)&(Y>23)&(x>86)&(z>553)&(z<652)&(nx>.27)]=6
 return zone
def islands(zone,p,adj,dead,thresholds):
 c,n=components(adj,zone)
 clear=(n[c]<np.asarray(thresholds)[zone])&(~dead)
 out=zone.copy();out[clear]=-1
 # Simultaneous growth along mesh edges. Ties go to the closest centre.
 for step in range(300):
  ix=np.flatnonzero(out<0)
  if not len(ix):break
  a=adj[ix]
  live=(out[a]>=0)&(out[a]!=9)
  ok=live.any(1)
  if not ok.any():out[ix]=zone[ix];break
  cost=np.linalg.norm(p[a[ok]]-p[ix[ok],None],axis=2)
  cost[~live[ok]]=np.inf
  out[ix[ok]]=out[a[ok,np.argmin(cost,axis=1)]]
 assert np.min(out)>=0
 return out
def smooth(zone,p,adj,dead,leg,n=2):
 out=zone.copy()
 for k in range(n):
  w=out[adj]
  t=(w!=out[:,None]).sum(1)>=2
  ix=np.flatnonzero(t&(~dead)&(~leg))
  if not len(ix):break
  a,b,c=w[ix].T
  r=np.where((a==b)|(a==c),a,np.where(b==c,b,out[ix]))
  valid=(r!=9)&(r!=out[ix])
  old=ix[valid]
  if len(old)==0:break
  # Independent set among mutual neighbours to avoid alternating slivers.
  alt=np.zeros(len(out),bool);alt[old]=True
  take=~np.any(alt[adj[old]]&(adj[old]<old[:,None]),axis=1)
  out[old[take]]=r[valid][take]
 return out
def clean(raw,p,adj,dead,leg):
 thresholds=[50000,12000,5000,7000,1600,1500,1750,1500,0,0]
 zone=islands(raw,p,adj,dead,thresholds)
 zone=smooth(zone,p,adj,dead,leg,8)
 return zone
def describe(zone,p,rgb,adj):
 c,n=components(adj,zone)
 nz=np.argsort(-n)
 for i,key in enumerate(keys):
  ix=(zone==i);cc=nz[np.isin(nz,np.unique(c[ix]))];tmp=p[ix]
  if not ix.any():continue
  print(key,ix.sum(),'bbox',tmp.min(0).round(2),tmp.max(0).round(2),'RGB',np.median(rgb[ix],0),'pctiles',np.percentile(rgb[ix],(5,95),axis=0).astype(int).tolist(),'comps',len(cc),n[cc[:14]])
 return c,n


def sha(file):
 with file.open('rb') as stream:
  return hashlib.file_digest(stream,'sha256').hexdigest()

def patch_fit(ids,zone,p,rgb,adj,dead,leg):
 """Classify only the retained host. Labels on removed IDs stay as an audit trail."""
 patch=D.parent/'fit/patch.npz'
 patch_sha=sha(patch)
 with np.load(patch) as src:
  # Geometry inside the patch may be adjusted independently. Only the boundary mask matters here.
  assert hashlib.sha256(src['removed'].tobytes()).hexdigest()=='a01e39c97be9b99d0ef70a535894aed4add73432ef332fa8c2baeeee5cb9efd0'
  cut=np.isin(ids,src['removed'])
  assert cut.sum()==len(src['removed'])==42163
 zone=zone.copy()
 cc,size=components(adj,zone)
 # Three minute disconnected areas left out of the legs mask, surrounded only by leg.
 small=(size[cc]<100)&~dead
 assert small.sum()==21 and np.all(small[adj[small]] | leg[adj[small]])
 zone[small]=8
 # Inner-facing edge of the character's right lapel. Its neighbours on the retained
 # side are only the coat itself. Do not carry any of the former belt into the join.
 remnant=((zone==4)|(zone==5))&~cut
 surroundings=adj[remnant]
 outside=surroundings[~cut[surroundings]&~remnant[surroundings]]
 assert remnant.sum()==24 and len(outside)==11 and (zone[outside]==0).all()
 zone[remnant]=0
 # Remove the two disconnected red fringe segments and resolve the left corner
 # where the exposed pink panel meets the wine-coloured underside of the coat.
 post=zone.copy();post[cut]=20
 cc,size=components(adj,post)
 tiny=(size[cc]<300)&~dead&~cut
 red=tiny&(post==1)
 corner=tiny&(post==0)
 assert red.sum()==172 and corner.sum()==201
 zone[red]=0
 zone[corner]=np.where((rgb[corner,0]>137)&(rgb[corner,1]>80),6,1)
 record={'patch_sha256':patch_sha,'removed_face_count':int(cut.sum()),
         'legacy_belt_reassigned_to_coat':int(remnant.sum()),
         'retained_lapel_neighbour_edges':len(outside),
         'leg_surrounded_skin_faces':int(small.sum()),
         'red_fringe_to_coat':int(red.sum()),
         'left_corner_to_lining':int(np.sum(zone[corner]==1)),
         'left_corner_to_skirt':int(np.sum(zone[corner]==6))}
 assert np.array_equal(zone==9,leg)
 assert not np.any(((zone==4)|(zone==5))&~cut)
 return zone,cut,record

def geometry_checks(v,f,zone,p,norm,adj,dead,leg,cut):
 x,y,z=p.T
 boundary=(adj==np.arange(len(f))[:,None]).any(1)&~dead
 # Identify sleeves from their outer-most Y sample, never from UV island numbering.
 group,size=components(adj,np.zeros(len(f),'b'))
 right=group==group[np.argmin(y)]
 left=group==group[np.argmax(y)]
 cuffs=(right|left)&boundary&(z<650)
 upper=(right|left)&boundary&(z>650)
 rear=(x<0)&(norm[:,0]>.35)&(np.abs(y)<100)&(z<490)&~leg
 assert cuffs.sum()==746 and (zone[cuffs]==1).all()
 assert upper.sum()==640 and (zone[upper]==0).all()
 assert rear.sum()==170346 and (zone[rear]==1).all()
 # Use only the first opaque intersection of each orthographic ray.
 hit=view(v,f,o=(0,0,615),height=180,w=1100,h=900)
 visible=np.zeros(len(f),bool);visible[hit[hit>=0]]=True
 stray=visible&(zone==7)&(np.abs(y)>25)&(z>565)&(z<650)
 assert not stray.any()
 # Distinguish the genuine narrow opening from a painted line or sampler bleed.
 exposed={}
 upper_leg=leg&(np.abs(y)<32)&(x>30)&(z>550)
 for angle in (-60,-45,-32,-20,-10,0,10,20,32,45,60):
  hit=view(v,f,az=angle,o=(38,0,620),height=189,w=620,h=426)
  seen=np.unique(hit[hit>=0])
  samples=seen[upper_leg[seen]]
  exposed[str(angle)]={'distinct_triangles':len(samples),
                       'highest_centroid_bu':round(float(z[samples].max())*.001,5) if len(samples) else None}
 post=zone.copy();post[cut]=20
 c,n=components(adj,post)
 rec={}
 for i,k in enumerate(keys):
  sel=zone==i
  groups=np.unique(c[sel&~cut&~dead])
  rec[str(k)]={'source':int(sel.sum()),'retained':int(np.sum(sel&~cut)),
               'retained_components_excluding_degenerate':sorted(n[groups].tolist(),reverse=True),
               'id_colour':cp[i].tolist()}
 for k,expected in {'coat':3,'lining':3,'motif':2,'hem':2,'leg':2}.items():
  assert len(rec[k]['retained_components_excluding_degenerate'])==expected
 report={'source_faces':len(f),'degenerate_retained_for_indexing':int(dead.sum()),
         'retained_legacy_belt_and_buckle':int(np.sum((~cut)&np.isin(zone,[4,5]))),
         'cuff_faces_all_lining':int(cuffs.sum()),'upper_sleeve_faces_all_coat':int(upper.sum()),
         'rear_central_interior_samples_all_lining':int(rear.sum()),
         'front_projection_stray_dark_faces_outside_central_fold':int(stray.sum()),
         'source_central_opening_orthographic_distinct_leg_faces_by_azimuth_deg':exposed,
         'regions':rec}
 return right,left,report

def projections(v,f,p,rgb,zone,right,left,leg):
 z=p[:,2];q=cp[zone]
 waist=[[dict(az=a,el=0,o=(38,0,620),height=189,w=620,h=426)] for a in (0,-45,45)]
 tails=[[dict(az=a,el=0,o=(0,0,310),height=348,w=650,h=460,sel=(z<530)&(~leg))] for a in (0,35,180)]
 cuffs=[[dict(az=a,el=e,o=(ox,oy,oz),height=dh,w=550,h=355,sel=s)]
         for a,e,ox,oy,oz,dh,s in ((-35,-40,40,-198,607,154,right),(35,-40,43,194,607,154,left),
                                    (-121,-20,42,-194,596,145,right),(115,-20,44,195,595,145,left))]
 overview=[[dict(o=(0,0,485),height=1030,w=540,h=928,az=a) for a in (0,-45,180)]]
 underside=[[dict(az=a,el=e,o=(15,0,580),height=266,w=640,h=442,sel=~leg&~right&~left&(z>536)&(z<680))]
             for a,e in ((0,-80),(52,-39),(-52,-39))]
 sheet(D/'overview.png',v,f,overview,[q])
 for name,grid in [('waist',waist),('underside',underside),('tails',tails),('cuffs',cuffs)]:
  sheet(D/(name+'.png'),v,f,grid,[rgb,q])

def main():
 ids,v,f,p,norm,rgb,rough,metal,area=read()
 adj,dead=graph(v,f)
 leg=legs(ids)
 raw=initial(p,norm,rgb,rough,metal,adj,dead,leg)
 zone=clean(raw,p,adj,dead,leg)
 zone,cut,info=patch_fit(ids,zone,p,rgb,adj,dead,leg)
 right,left,qa=geometry_checks(v,f,zone,p,norm,adj,dead,leg,cut)
 dest=D/'regions.npz'
 if '--check' in sys.argv:
  with np.load(dest) as result:
   for key,val in [('ids',ids),('zone',zone),('keys',keys)]:
    assert np.array_equal(result[key],val),key
 else:
  tmp=D/'final.tmp.npz'
  np.savez_compressed(tmp,ids=ids,zone=zone,keys=keys)
  tmp.replace(dest)
 hashes={'source_c01_sha256':sha(GLB),'legs_sha256':sha(D.parent/'legs/regions.npz'),
         'host_sha256':sha(INPUT),'regions_sha256':sha(dest)}
 if '--no-plots' not in sys.argv:
  projections(v,f,p,rgb,zone,right,left,leg)
 (D/'checks.json').write_text(json.dumps({**hashes,**info,**qa},indent=2)+'\n')
 print('Checks passed:',hashes['regions_sha256'],flush=True)
if __name__=='__main__':main()
