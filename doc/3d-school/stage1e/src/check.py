"""Read-only 1E integrity, calibration, coverage and packaging checks. Use Python with Pillow."""
from pathlib import Path
from PIL import Image
import re,json,hashlib,base64,zlib,itertools
from urllib.parse import unquote
D=Path(__file__).resolve().parents[1]
def read(name):return json.loads((D/name).read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(p):
    lines=p.read_text().splitlines()
    for line in lines:
        digest,f=line.split('  ',1)
        assert sha(p.parent/f)==digest,f
    return len(lines)
def matrix(key,mesh):
    files=sorted((D/'proof/grid'/key).glob('*.png'))
    assert len(files)==12
    seen=set()
    for f in files:
        with Image.open(f) as im:
            m=json.loads(im.info['inspection'])
            assert m['version']==key and m['tri_sha256']==mesh,f
            assert m['yaw_deg']==list(range(-90,91,15)) and m['elevation_deg']==[0,10,15,25,35,-15]
            assert m['first_xy']==[6,118] and m['stride']==[518,578] and m['tile']==[512,536]
            assert im.size==(6740,3550)
            assert f.name.startswith('%02d_'%m['mode']) and f.name.endswith('_'+m['camera']+'.png')
            seen.add((m['mode'],m['camera']))
            cells=set()
            for i,j in itertools.product(range(6),range(13)):
                x,y=6+j*518,118+i*578
                cell=im.crop((x,y,x+512,y+536))
                assert max(b-a for a,b in cell.getextrema())>25,(f,i,j)
                cells.add(zlib.crc32(cell.tobytes()))
            assert len(cells)==78,(f,len(cells))
    assert seen==set(itertools.product(range(1,7),('ortho','85mm')))

def links():
    count=0
    for f in D.rglob('*.md'):
        if 'work' in f.relative_to(D).parts:continue
        for ref in re.findall(r'\]\(([^)]+)\)',f.read_text()):
            if ref.startswith(('http://','https://','#')):continue
            assert (f.parent/unquote(ref.split('#')[0])).exists(),(f,ref)
            count+=1
    page=(D/'review.html').read_text()
    for f in re.findall(r'href="([^"]+)"',page)+[q+'.png' for q in re.findall(r"\['[^']+','((?:review|samples)/[a-z0-9_]+)'",page)]:
        assert (D/f).is_file(),f
        count+=1
    return count

def main():
    assert __debug__
    protected=read('review/preservation.json')
    assert protected['stage1_manifest']==sha(D.parent/'stage1/SHA256SUMS')
    for f,count in [('../stage0/SHA256SUMS',42),('../stage1/SHA256SUMS',380),('samples/live_SHA256SUMS',131)]:
        assert manifest(D/f)==count
    samples=read('samples/manifest.json')
    for f,d in samples['source_sha256'].items():assert sha(D.parents[2]/f)==d
    assert samples['comparison']['neutral_rgba_unequal_pixels']==0
    q=samples['observations'].values()
    assert len(q)==25 and all(v['other_params_default'] for v in q)
    assert {(v['x'],v['y']) for v in q}==set(itertools.product(range(-30,31,15),repeat=2))
    assert len({v['face_vertex_sha256'] for v in q})==25
    assert len(read('samples/live_measurements.json')['rows'])==25
    with Image.open(D/'samples/full/x+00_y+00.png') as a, Image.open(D.parent/'stage0/reference/neutral.png') as b:
        assert a.convert('RGBA').tobytes()==b.convert('RGBA').tobytes()
    print('Baseline 42 + 380 files preserved. 131 Cubism hashes, 25 distinct poses, neutral identical.')
    opens=read('review/reopened.json')
    assert opens['regenerated_tri']==protected['baked_tri']==opens['files']['final']['tri']
    assert sum(v['changed'] for v in protected['objects'].values())==39
    assert all(v['group'] in ('face','hair') or v['before']==v['after'] for v in protected['objects'].values())
    assert len(protected['objects'])==221 and len(protected['cameras'])==7
    assert len(opens['files'])==7
    for key,file in opens['files'].items():
        assert sha(D/file['path'])==file['sha256'] and len(file['cameras'])==7
        assert file['mesh_drivers']==0 and file['linked_libraries']==0
        maps=protected['triangles'][key]
        assert maps['readback_or_study']==file['tri']==read('review/measure_'+key+'.json')['source']['tri_sha256']
        if key!='base':
            check=read('review/mesh'+('_'+key if len(key)==1 else '')+'.json')
            assert check['sha256']==file['sha256']
            s=check['summary']
            assert s['objects']==file['meshes']
            for k in ('self_crossing_pairs','self_bvh_pairs','nonmanifold_edges','boundary','nonmanifold_vertices',
                      'inward','degenerate_triangles','duplicate_faces','folded_face_candidates','shape_key_meshes','armatures'):
                assert not s[k],(key,k,s[k])
        sweep=read('review/turn_'+key+'.json')
        assert file['tri']==sweep['source']['tri_sha256']
        assert set(sweep['samples'])=={'0','15','25','35'}
        assert all([s[0] for s in row]==list(range(-90,91)) for row in sweep['samples'].values())
        if key=='final':
            for pitch in sweep['summary'].values():
                for side in ('negative','positive'):
                    event=pitch[side]
                    assert not event['teeth_peak'] and not event['tongue_peak'] and not event['seam']['zero']
                    assert not event['dark']['split_ge_1mm2'] and not event['near_iris']['zero']
        matrix('1E' if key=='final' else key,maps['matrix_input'])
        print(key,file['meshes'],'meshes, 12 sheets x 78 unique frames, 724 yaw samples')
    for label,name,n in [('1D','base',16),('1E','final',29)]:
        folder='proof/native/'+label+'/'
        photo=read(folder+'cameras.json')
        assert photo['sha256']==opens['files'][name]['sha256'] and len(photo['views'])==n
        for k,v in photo['views'].items():
            with Image.open(D/folder/(k+'.png')) as im:
                assert list(im.size)==v['resolution']
                im.verify()
    assert all(v==photo['views'][k] for k,v in read('proof/native/1D/cameras.json')['views'].items())
    assert len([k for k in photo['views'] if k.endswith('_85mm')])==6
    assert read('review/turn_Z.json')['source']['tri_sha256']==opens['regenerated_tri']
    assert all(read('review/sections.json')[k]['source']['tri_sha256']==opens['files'][k]['tri'] for k in ['base','final'])
    html=(D/'School_1E.html').read_text()
    scenes=json.loads(re.search(r'const scenes = (.+);',html)[1])
    data=zlib.decompress(base64.b64decode(re.search(r"const payload = '([^']+)';",html)[1]))
    assert len(data)==int(re.search(r'const expectedLength = (\d+);',html)[1])
    assert [sum(v[1] for v in o.values())//3 for o in scenes]==[181712,184720]
    for label in ('body','hat'):assert scenes[0][label]==scenes[1][label]
    assert all(0<=a<a+b<=len(data)//24 for o in scenes for a,b in o.values())
    assert '%%BYTES%%' not in html
    print('Native stills 16 + 29, 7 calibrated cameras, offline A/B, local references',links())
    if (D/'SHA256SUMS').is_file():print('1E package checksums verified',manifest(D/'SHA256SUMS'))
    print('PASS for recorded data and files. Aesthetic approval remains with the user.')
if __name__=='__main__':main()
