"""Audit the E02 offline package, the independent Cycles plates and version boundaries."""
from pathlib import Path
import json,sys,os,hashlib,re
from html.parser import HTMLParser
from collections import Counter
from urllib.parse import urlsplit,unquote
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from field import E,O,sha,writej,readj
A=E.parents[1]/'assembly03';OFFICIAL=E.parents[3]/'Megumin_3D_Reference/00_live2d_originals'
def sources():
 data=readj('qa/reopened.json')['sources']
 for p in [O/'model/Megumin_BaseBody_E01.blend',A/'model/Megumin_School_A03.blend',E.parent/'A03-baseline.json']:
  assert p.stat().st_size==data[p.name]['size'] and sha(p)==data[p.name]['sha256']
 return data
def gallery():
 data=(E/'records/gallery.js').read_text()
 return json.loads(data.removeprefix('window.E02=').rstrip(';\n'))
def additional(digest):
 result={};files={}
 for group in ('wire','objects'):
  rec=readj('qa/'+group+'.json')
  assert rec['model']==digest and rec['engine']=='CYCLES' and rec['device']=='GPU'
  for k,info in rec['passes'].items():
   p=E/info['path'];assert info['sha256']==sha(p)
   with Image.open(p)as im:im.verify()
   with Image.open(p)as im:
    assert im.size==(info['w'],info['h'])
    a=np.asarray(im);assert a[:,:,:3].std()>12
    row=dict(**info,mode=im.mode)
    if group=='objects':
     assert a.shape[2]==4
     colors=rec['colors'];det={}
     for key,value in colors.items():
      det[key]=int(np.all(a[:,:,:3]==value,axis=2).sum())
     row['pixels']=det;row['unclassified_opaque']=int((a[:,:,3]==255).sum())-sum(det.values())
     assert min(det.values())>0 and row['unclassified_opaque']==0,row
    else:
     row['black_pixels']=int((a[:,:,:3].max(2)==0).sum());assert row['black_pixels']<30
    result[group+'_'+k]=row
    files[info['path']]=info['sha256']
 assert len(files)==10
 writej('qa/diagnostics.json',result)
 return files
class Read(HTMLParser):
 def __init__(self):
  super().__init__();self.paths=[];self.ids=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if 'id'in a:self.ids.append(a['id'])
  for key in ('href','src'):
   if key in a and not a[key].startswith('#'):self.paths.append(a[key])
def links(data,preflight=False):
 urls=set();refs=0;shoot={x['id']for x in data['shots']}
 assert len(shoot)==len(data['shots'])
 def valid(owner,u):
  url=urlsplit(u);assert not url.scheme and not url.netloc,u
  loc=(owner.parent/unquote(url.path)).resolve()
  assert loc in (E.parent/"index.html",E.parent/"README.md") or any(loc.is_relative_to(allow) for allow in (E,O,A,OFFICIAL)),(owner,u,loc)
  if preflight and loc in (E/'records/delivery.json',E/'records/SHA256SUMS'):return
  assert loc.is_file(),(owner,u)
  if loc==E/'index.html' and url.fragment:assert url.fragment.split('/')[0]in shoot,u
 for s in data['shots']:
  for key in ('color','clay','compare','compareClay','compareAlt','compareAltClay','thumb'):
   if key not in s:continue
   u=s[key];valid(E/'index.html',u);urls.add(u);refs+=1
 for p in [E/'index.html',E/'qa/resources.html',E/'report.html']:
  html=Read();html.feed(p.read_text());assert len(html.ids)==len(set(html.ids))
  for u in html.paths:
   valid(p,u);refs+=1
 for p in [E/'README.md',E/'records/team.md',E/'src/README.md',E/'research/critique.md']:
  for u in re.findall(r'\]\(([^ )]+)\)',p.read_text()):
   valid(p,u);refs+=1
 return {'unique_gallery_resources':len(urls),'local_references_tested':refs,'views':len(shoot),'groups':dict(Counter(x['group']for x in data['shots'])),'horizontal':sum(1 for x in data['shots']if 'angle'in x)}
def run():
 data=gallery();g=readj('qa/gallery_proof.json');m=readj('records/model.json');digest=m['sha256']
 assert sha(E/'model'/m['file'])==digest==g['model_sha256']
 assert g['full_pass'] and g['decoded']==data['ready']==data['total']==134
 assert readj('qa/reopened.json')['pass_all'] and readj('qa/surface/report.json')['ok'] and readj('qa/hair.json')['static_geometry_ok']
 assert readj('qa/gestures.json')['ok'] and readj('qa/gestures.json')['model']==digest
 assert readj('qa/atlas.json')['sha256']==readj('qa/reopened.json')['UV']['E02 Atlas']
 f=additional(digest)
 checked=links(data,preflight=True);assert checked['horizontal']==24
 proof=dict(stage='E02',status='等待本人验收，未进入 E03',approved_input='E01 K',model=m,render_engine='Cycles / Metal',camera_renders=g['decoded'],breakdown=g['expected_per_mode'],standard_pairs=61,UV_and_guard=12,wire=7,objects=3,all_cycles_png=g['decoded']+len(f),plots=7,gallery=checked,aligned=readj('qa/registered.json')['matched'],warnings=g['warnings'],sources_unchanged=sources(),credits=readj('records/tripo.json')['credits_spent'])
 for item in g['results'].values():f[item['path']]=item['sha256']
 for k in ['model/'+m['file'],'records/gallery.js','index.html','art/viewer.js','art/viewer.css','art/viewer-emblem.svg','report.html','README.md','qa/resources.html','records/render.jsonl','records/shots.json']:f[k]=sha(E/k)
 for item in data['shots']:
  for label in ('thumb','color'):
   k=item[label]
   if k not in f:f[k]=sha(E/k)
 (E/'records/SHA256SUMS').write_text(''.join(v+'  '+k+'\n'for k,v in sorted(f.items())))
 if (E/'qa/chrome.json').exists():proof['chrome']=readj('qa/chrome.json')
 writej('records/delivery.json',proof)
 assert links(data)==checked
 print(checked,proof['all_cycles_png'],'Cycles, warnings',proof['warnings'])
if __name__=='__main__':run()
