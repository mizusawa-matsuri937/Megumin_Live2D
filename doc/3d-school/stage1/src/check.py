"""Check the packaged review, saved reports and evidence without Blender or network access."""
from pathlib import Path
import base64, hashlib, json, math, re, struct, zlib, shlex
D=Path(__file__).resolve().parents[1]
def data(f):return json.loads((D/f).read_text())
def digest(f):return hashlib.sha256((D/f).read_bytes()).hexdigest()
def size(p):
    raw=p.open('rb').read(26)
    assert raw[:8]==b'\x89PNG\r\n\x1a\n',p
    return struct.unpack('>II',raw[16:24])
a,c,v,m,s=[data('review/'+k+'.json') for k in ['mesh','cameras','versions','proportions','scan']]
source=digest(a['source'])
assert all(x['sha256']==source for x in [a,c,v,m,s])
if (D/'review/reproduction.json').exists():
    replication=data('review/reproduction.json')
    assert replication['master_sha256']==source
    assert replication['identical']['School_Review.html']==digest('School_Review.html')
    assert replication['identical']['final.tri']==m['reopen_identical']['.tri']
    assert replication['matched_image_count']==282
assert len(v['versions'])==3
for key,x in v['versions'].items():
    assert x['matches'] and digest('versions/'+key+'.blend')==x['sha256']
assert len(c['views'])==14 and c['packed_files']==5 and not c['unpacked_images'] and not c['linked_libraries']
for k in c['views']:assert size(D/'proof/cycles'/(k+'.png'))==(1536,2048)
for cam in data('../stage0/rig/cameras.json')['cameras']:
    b=c['views'][cam['name']]
    assert b['type']==cam['type'] and math.dist(b['position'],cam['location_m'])<1e-6
    assert abs(b['scale']-cam.get('ortho_height_m',cam.get('lens_mm')))<1e-6
    x,y,z=b['rotation']
    assert abs(y)<1e-5
    axis=[-math.sin(z)*math.sin(x),math.cos(z)*math.sin(x),-math.cos(x)]
    assert math.dist(axis,cam['view_axis'])<1e-5
q=a['summary']
assert len(a['visibility_combinations'])==8
assert all(g['separate_collection'] and not g['other_links'] and not g['mismatched_members'] for g in a['collections'].values())
for k in ('inward','zero_volume','nonmanifold_edges','boundary','wire','overfull','winding','collapsed','nonmanifold_vertices','loose_vertices','degenerate_triangles','folded_face_candidates','degenerate_faces','duplicate_faces','missing_material_faces','self_bvh_pairs','self_crossing_pairs','interpart_review_pairs','armatures','shape_key_meshes'):
    assert q[k]==0,(k,q[k])
for x in m['static_mm']:
    err=abs(x['error_mm'])
    assert err<=dict(brim_width=12.5,boot_sole_ground=2).get(x['id'],16.4)
assert all(abs(z)<=2 for z in m['ground']) and len(m['static_mm'])==18
assert s['face']==s['assembled'] and s['face']['45']==s['face']['-45']
assert all(x>0 for x in m['sRGB_pixels_in_flat_full'].values())
hair=m['hair']
assert not hair['outside_contacts'] and hair['core']==hair['attached_to_crown_direct_or_indirect']==55
assert hair['decorative']==hair['inlaid']==52
cams=data('../stage0/rig/calibration.json')
for tag,arm in s['arms_xz_mm'].items():
    for key,xz in arm.items():assert math.dist(xz,cams['arms_xz'][tag][key]['xz_mm'])<.01
assert m['belt_z_at_right_and_left_extremes'][0]>m['belt_z_at_right_and_left_extremes'][1]
assert m['hat_tassel_xy'][0][1]<0<m['hat_tassel_xy'][1][0]
for folder in ['','arc/','seal/']:
    face=data('proof/probe_face/'+folder+'report.json')
    assert face['sha256']==v['versions']['1A_Head']['sha256']
    for k in ('UpperTeeth','Tongue'):assert face['contacts'][k]['crossing_pairs']==0
    if folder:
        assert face['contacts']['Head']['crossing_pairs']==0 and not face['folds']['count']
assert len(face['views'])==11 and all(i['eye']==i['glint']==0 for i in face['views'].values())
arm=data('proof/probe_arm/clearance.json')
assert arm['sha256']==source and len(arm['poses'])==8
for side in 'LR':
    assert [[x,z] for x,_,z in arm['poses']['baseline'+side]['axes']]==[s['arms_xz_mm'][side][k] for k in ('shoulder','elbow','wrist')]
shots=set()
for batch in data('src/shots.json').values():
    for cmd in batch:
        args=shlex.split(cmd);base=args[args.index('--out')+1]
        if not base.startswith('proof/'):continue
        assert (D/(base+'.json')).exists()
        match=re.search(r'--angles[= ]([^ ]+)',cmd)
        angles=match.group(1) if match else '0'
        for angle in angles.split(','):
            p=D/(base+'_'+angle+'.png')
            assert size(p)[1]==int(args[args.index('--height')+1]),p
            shots.add(p)
for i in range(8):
    parts=data('proof/config/set'+str(i)+'.json')
    mask=next(g for g in a['visibility_combinations'] if [g['enabled'][n] for n in ('hat','coat','shawl')]==[bool(i&j) for j in (1,2,4)])
    assert len(parts)==mask['objects'] and sum(t['tri'] for t in parts.values())==mask['triangles']
assert len(list((D/'proof/spin').glob('view_*.png')))==24
html=(D/'School_Review.html').read_text()
buf=zlib.decompress(base64.b64decode(re.search("payload='([^']+)'",html).group(1)))
sizes=json.loads(re.search(r'const sizes=(\[[^\]]+\])',html).group(1))
assert sum(sizes)==3*q['triangles']==len(buf)//16 and '%%' not in html
assert sizes==[a['pieces'][part]['triangles']*3 for part in ('face','hair','hat','body','boots','uniform','coat','shawl')]
plates=re.findall(r"\['(\d\d_[\w]+)','",(D/'review.html').read_text())
assert len(set(plates))==len(plates)==16
for k in plates:assert size(D/'review'/(k+'.png'))[0]>1100
for doc in [D/'README.md',D.parent/'README.md']:
    for ref in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
        if ':' not in ref:assert (doc.parent/ref.split('#')[0]).exists(),ref
manifest=D/'SHA256SUMS'
if manifest.exists():
    for line in manifest.read_text().splitlines():
        h,f=line.split('  ',1)
        assert h==digest(f),f
print('PASS: stored reports and package consistency')
print('1A–D, 7 calibrated cameras, 14 native renders,',len(shots),'inspection stills, 16 plates, 8 layer sets, 24 orbit angles')
print(q['objects'],'meshes,',q['triangles'],'triangles. Master SHA256',source)
