"""Generate a local digest manifest only after the final gallery and independent checks pass."""
import hashlib,json,re
from pathlib import Path
from urllib.parse import unquote,urlsplit
A=Path(__file__).resolve().parents[1]
def load(p):return json.loads((A/p).read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 q=load('qa/verification.json');w=load('qa/gallery_report.json')['summary'];c=load('qa/chrome.json')
 assert q['pass_all'] and w['passed'] and c['passed'] and not c['errors'] and not c['assets']['failed']
 assert c['fullscreen']['element']=='app' and c['routeTest']['total']==212 and not c['routeTest']['failures']
 assert w['render_count']==182 and w['cameras_checked']==91 and w['thumbs']==109
 assert w['model_sha256']==q['evidence']['model']['sha256']==sha(A/'model/Megumin_School_A01.blend')
 assert not [i for i in (A/'model').iterdir() if i.suffix=='.blend1']
 for line in (A/'records/source.sha256').read_text().splitlines():
  expected,p=line.split('  ',1)
  assert sha(A.parents[2]/p)==expected,p
 links=0;refs=[]
 for md in A.rglob('*.md'):
  if 'work' in md.relative_to(A).parts:continue
  for link in re.findall(r'\]\(([^)]*)\)',md.read_text()):
   u=urlsplit(link)
   if u.scheme or not u.path:continue
   p=(md.parent/unquote(u.path)).resolve()
   assert not set(p.parts).intersection({'stage0','stage1','stage1e','stage1f','head-reference-pack'})
   refs.append((p,md,link))
   links+=1
 ledger=[json.loads(row) for row in (A/'records/render.jsonl').read_text().splitlines()]
 audit={'version':'A01','model_sha256':w['model_sha256'],'blender_checks':q['count'],'mesh_objects':24,'triangles':25057798,'cameras':91,'renders':w['render_count'],'gallery_entries':w['gallery_count'],'image_checks':w['checks'],'chrome':c['version'],'chrome_assets':c['assets']['count'],'chrome_states':c['routeTest']['total'],'markdown_links':links,'seconds_render':{mode:round(sum(x['seconds'] for x in ledger if x['mode']==mode),2) for mode in ['color','clay']},'human_review':'pending'}
 (A/'records/delivery.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
 for p,md,link in refs:assert p.exists(),(md,link)
 dest=A/'records/delivery.sha256'
 files=[p for p in sorted(A.rglob('*')) if p.is_file() and not p.is_symlink() and not {'work','__pycache__'}.intersection(p.relative_to(A).parts) and p not in (dest,A/'check-site.html') and p.name!='.DS_Store']
 dest.write_text(''.join(sha(p)+'  '+str(p.relative_to(A))+'\n' for p in files))
 print(len(files),sum(p.stat().st_size for p in files),audit)
if __name__=='__main__':main()
