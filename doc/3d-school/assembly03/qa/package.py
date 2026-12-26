"""Audit model provenance, files, relative documentation links and the completed site."""
from pathlib import Path
import hashlib, json, re
from urllib.parse import unquote, urlsplit
A=Path(__file__).resolve().parents[1]; PRE=A.parent/'assembly02'
def read(path):return json.loads((A/path).read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 model=read('records/model.json'); init=read('records/edits.json'); source=read('records/source_check.json')
 proof=read('qa/proof.json');coverage=read('qa/gallery_report.json')['summary'];chrome=read('qa/chrome.json')
 assert sha(A/'model'/model['file'])==model['sha256']==coverage['model_sha256']==read('qa/reopened.json')['sha256']
 assert sha(A/init['source'])==init['source_sha256']==read('../assembly02/records/delivery.json')['model_sha256']
 for k,c in source['reference_paths'].items():
  assert sha(A.parents[2]/k)==c['now']==c['a02_review_path']
 assert sha(PRE/'recovery/Megumin_School_C26B.blend')==source['a02_body_input']
 assert proof['pass_all'] and proof['passed']==proof['count'] and not proof['failed']
 assert proof['evidence']['changed_materials']==sorted(init['materials'])
 assert not proof['evidence']['ambient_occlusion']['changed']
 assert proof['evidence']['head_material_exact']
 for rec in init['attribute_records']:
  p=proof['evidence']['new_attributes'][rec['mesh']][rec['name']]
  assert rec['sha256']==p['sha256'] and rec['nonzero']==p['nonzero']
 assert chrome['passed'] and all(t['pass'] for t in chrome['tests'])
 assert not chrome['errors'] and not chrome['assets']['failed'] and chrome['fullscreen']['element']=='app'
 assert coverage['passed'] and not coverage['errors'] and coverage['cameras_checked']==95
 assert coverage['archival_camera_matches']==24 and coverage['a02_comparisons']==95
 assert coverage['render_count']==190 and coverage['decoded_assets']==chrome['assets']['count']
 assert coverage['black_in_color']==coverage['new_clay_black']==0
 assert coverage['black_in_clay']==133
 isolated=read('qa/isolated/report.json')
 assert isolated['passed'] and isolated['examined'][isolated['selected']]['digest']==sha(A/'review/color/claspL.png')
 assert coverage['thumbs']==coverage['gallery_count'] and coverage['checks']>=5000
 assert not chrome['routeTest']['failures'] and not chrome['pairs']['failures']
 assert chrome['routeTest']['total']>=250 and chrome['pairs']['total']>=240
 delta=read('qa/delta.json')['summary']
 cohorts=read('qa/contour_report.json')
 assert len(cohorts['full'])==26 and len(cohorts['body'])==16
 assert delta['color']['views']==delta['clay']['views']==95
 c=read('research/collar/report.json')['results']
 for v in ['baseline','final']:
  assert sha(A/c[v]['image'])==c[v]['sha256']
 old,new=[c[v]['luma_deltas'] for v in ('baseline','final')]
 assert new['main_band']<old['main_band']*.1 and abs(new['seam_to_shirt']-old['seam_to_shirt'])<2
 assert read('research/upper/a03.json')['paired']['l120']['dark_mauve_px']==0
 assert read('qa/detail.json')['motif_relative_RMS_drop']>.4
 manifest=A/'records/delivery.json'
 ds=dict(name='Megumin School A03',status='Pending user review',model=model['file'],sha256=model['sha256'],
    bytes=model['bytes'],base=init['source'],base_sha256=init['source_sha256'],edits=init['materials'],
    engineering_checks=proof['count'],preserved_ao_materials=proof['evidence']['ambient_occlusion']['materials_with_ao'],
    render_count=coverage['render_count'],shots=coverage['cameras_checked'],matching_A02=coverage['a02_comparisons'],
    archive_positions=coverage['archival_camera_matches'],inspection_closeups=2,temporary_visibility_views=2,
    gallery_items=coverage['gallery_count'],asset_checks=coverage['checks'],image_assets=coverage['decoded_assets'],
    rerendered={'frame':87,'device':isolated['selected'],'cause':'First pass contained a black strip on the tie edge.'},
    color_pure_black_pixels=coverage['black_in_color'],existing_pure_black_in_clay=coverage['black_in_clay'],
    warnings=coverage['notes'],browser=chrome['version'],browser_checks=len(chrome['tests']),
    routes=chrome['routeTest']['total'],paired_views=chrome['pairs']['total'],observed_pixel_change=delta)
 manifest.write_text(json.dumps(ds,ensure_ascii=False,indent=2)+'\n')
 md=[]
 dest=A/'records/delivery.sha256'
 for file in sorted(A.rglob('*.md')):
  if file.is_relative_to(A/'work'):continue
  for uri in re.findall(r'\]\(([^)]*)\)',file.read_text()):
   u=urlsplit(uri)
   if u.scheme or not u.path:continue
   ref=(file.parent/unquote(u.path)).resolve()
   assert not set(ref.parts).intersection({'stage0','stage1','stage1e','stage1f','head-reference-pack'})
   if ref!=dest:assert ref.exists(),(file,ref)
   md.append(ref)
 ds['documentation_links']=len(md)
 manifest.write_text(json.dumps(ds,ensure_ascii=False,indent=2)+'\n')
 entries=[p for p in sorted(A.rglob('*'))if p.is_file() and p!=dest and not {'work','__pycache__','.DS_Store'}.intersection(p.relative_to(A).parts)]
 assert all(not p.is_symlink() and not p.name.endswith('.blend1') for p in entries)
 dest.write_text(''.join(sha(p)+'  '+str(p.relative_to(A))+'\n'for p in entries))
 assert all(p.exists() for p in md)
 print(len(entries),'checksum entries,',sum(p.stat().st_size for p in entries),'bytes')
 print({k:v for k,v in ds.items()if k!='observed_pixel_change'})
if __name__=='__main__':main()
