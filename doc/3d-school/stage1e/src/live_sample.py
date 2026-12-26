"""Read a single school model from disk. Deterministic Cubism stills and separate diagnostic passes."""
from pathlib import Path
import json, hashlib, subprocess as sp
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[2]
SCHOOL = ROOT / 'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit'
OUT = BASE / 'samples'
TEMP = BASE / 'work/live'
JSC = '/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc'
TOOL = ROOT / 'tools/task6/cubism_headless.mjs'
CORE = ROOT / 'Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js'
REFERENCE = BASE.parent / 'stage0/reference/neutral.png'
AXES = (-30, -15, 0, 15, 30)
POSES = [(x, y) for y in reversed(AXES) for x in AXES]
FACE = ['ArtMesh150']
LIP = ['ArtMesh104', 'ArtMesh126']
# Left, right, bottom, top in Cubism units and raster pixels per unit.
VIEWS = {
    'full': (-1500, 1500, -2250, 2250, 0.5),
    'head': (-360, 360, 1000, 1660, 1),
    'detail': (-235, 235, 1130, 1360, 4),
}


def key(x, y):
    return f'x{x:+03d}_y{y:+03d}'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dump(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def rel(p):
    return str(p.relative_to(ROOT))


def raster(k):
    x0, x1, y0, y1, s = VIEWS[k]
    return dict(viewport=dict(xMin=x0, xMax=x1, yMin=y0, yMax=y1),
                width=int((x1-x0)*s), height=int((y1-y0)*s))


def run(name, jobs, tc):
    job, res = TEMP / (name + '_job.json'), TEMP / (name + '_res.json')
    dump(job, dict(mode='batch', jobs=jobs, textureCache=tc))
    sp.run([JSC, '-m', rel(TOOL), '--', rel(job), rel(res)], cwd=ROOT,
           check=True, stdout=sp.DEVNULL)
    results = json.loads(res.read_text())['results']
    assert len(results) == len(jobs) and all(r['ok'] for r in results)
    return results


def inspect(moc):
    jobs = [dict(mode='inspect', mocPath=rel(moc), includeParams=True, includeDrawables=FACE+LIP,
                 paramOverrides=dict(PARAM_ANGLE_X=x, PARAM_ANGLE_Y=y)) for x, y in POSES]
    reports = run('readback', jobs, {})
    index = {}
    for (x, y), rec in zip(POSES, reports):
        pars = {par['id']: par for par in rec['parameters']}
        assert rec['counts'] == dict(parameters=103, parts=18, drawables=186)
        assert all(par['value'] == dict(PARAM_ANGLE_X=x, PARAM_ANGLE_Y=y).get(p, par['default'])
                   for p, par in pars.items())
        draws = {d['id']: d for d in rec['drawables']}
        assert draws[FACE[0]]['parentPartId'] == 'PartHead'
        assert all(draws[p]['parentPartId'] == 'PartMouth2' for p in LIP)
        assert all(draws[p]['visible'] and draws[p]['opacity'] == 1 for p in FACE+LIP)
        assert {d['textureIndex'] for d in draws.values() if d['visible']} == {0, 1}
        idx = key(x, y)
        index[idx] = dict(x=pars['PARAM_ANGLE_X']['value'], y=pars['PARAM_ANGLE_Y']['value'],
                          z=pars['PARAM_ANGLE_Z']['value'], other_params_default=True,
                          visible_bbox=rec['visible_bbox'],
                          drawable_bbox={p: draws[p]['bbox'] for p in FACE+LIP},
                          face_vertex_sha256=hashlib.sha256(np.asarray(
                              draws[FACE[0]]['vertexPositions'], dtype='<f4').tobytes()).hexdigest())
    assert len({v['face_vertex_sha256'] for v in index.values()}) == 25
    return index, reports[0], [d['id'] for d in reports[0]['drawables']
                               if d['parentPartId']=='PartFrontHair']


def render_set(moc, textures, pose_index, passes, tag):
    for y in reversed(AXES):
        jobs, labels = [], []
        for x in AXES:
            idx = key(x, y)
            for layer, view, ids in passes:
                raw = TEMP / f'{layer}_{x:+03d}.rgba'
                j = dict(mode='render', mocPath=rel(moc), **raster(view),
                         textures=[{'cacheKey':k} for k in textures],
                         paramOverrides=dict(PARAM_ANGLE_X=x, PARAM_ANGLE_Y=y),
                         outputRgbaPath=rel(raw), background=[0,0,0,0])
                if ids is not None:
                    j['onlyDrawables'] = ids
                jobs.append(j)
                labels.append((idx,layer,raw))
        data = run(f'{tag}_{y:+03d}', jobs, textures)
        for (idx,layer,raw), rec in zip(labels, data):
            assert rec['visible_bbox']==pose_index[idx]['visible_bbox']
            img = Image.frombytes('RGBA',(rec['width'],rec['height']),raw.read_bytes())
            if layer in ('full','head'):
                file = OUT / layer / f'{idx}.png'
                if layer=='full':
                    xa, ya, xb, yb = img.getbbox()
                    assert 0 < xa < xb < img.width and 0 < ya < yb < img.height, (idx,img.getbbox())
                    pose_index[idx]['full_alpha_box_pillow'] = [xa,ya,xb,yb]
                img.save(file, compress_level=5)
                assert np.array_equal(np.asarray(Image.open(file)), np.asarray(img))
                pose_index[idx][layer] = dict(file=str(file.relative_to(OUT)),sha256=digest(file))
            else:
                # Diagnostic alpha masks are stored without colour data.
                file = OUT / 'masks' / f'{idx}_{layer}.png'
                if layer != 'composite':
                    img = img.getchannel('A')
                else:
                    file = TEMP / f'{idx}_{layer}.png'
                img.save(file, compress_level=3)
        print(f'{tag}  Y={y:+d}  |  {len(jobs)} outputs',flush=True)


def font(size, bold=False):
    return ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial'+
                              (' Bold' if bold else '')+'.ttf', size)


def sheet():
    cell, h, gap, side, top, bottom = 564, 517, 12, 112, 195, 86
    w = side + 5*(cell+gap) + 26
    height = top + 5*(h+gap) + bottom
    paper, ink, accent = '#f4f4f0','#262535','#9b3448'
    canvas=Image.new('RGB',(w,height),paper)
    draw=ImageDraw.Draw(canvas)
    draw.text((40,24), 'SCHOOL   /   HEAD STUDY', font=font(39,True), fill=accent)
    draw.text((w-40,24), '25   /   25',font=font(39,True), fill=accent,anchor='ra')
    draw.text((40,82),'Megumin_School_Outfit      /      Cubism Core 5.1.0      /      PARAM_ANGLE_X   across     +     PARAM_ANGLE_Y   down the rows',
              font=font(30),fill=ink)
    for i in range(5):
        x0=side+i*(cell+gap)
        y0=top+i*(h+gap)
        draw.text((x0+cell//2,155),f'X  {AXES[i]:+d}' if i!=2 else 'X  0',
                  font=font(34,True),anchor='mm',fill=ink if i!=2 else accent)
        draw.text((54,y0+h//2),f'Y {AXES[4-i]:+d}' if i!=2 else 'Y 0',
                  font=font(30,True),anchor='mm',fill=ink if i!=2 else accent)
    for i,(x,y) in enumerate(POSES):
        file=OUT/'head'/f'{key(x,y)}.png'
        picture=Image.open(file)
        tile=Image.new('RGB',picture.size,'#dedfdf')
        tile.paste(picture,(0,0),picture)
        px, py = side+(i%5)*(cell+gap),top+(i//5)*(h+gap)
        if x==y==0:
            draw.rectangle((px-5,py-5,px+cell+4,py+h+4),outline=accent,width=5)
        canvas.paste(tile.resize((cell,h),Image.Resampling.LANCZOS),(px,py))
    draw.text((40,height-62),'Cubism parameter values, not camera angles.    Fixed viewport.    All other controls at defaults.    Centre = neutral.',
              font=font(29),fill=ink)
    canvas.save(OUT / 'live_grid.png',compress_level=5)


def sample():
    for path in [TEMP, OUT/'full', OUT/'head', OUT/'masks']:
        path.mkdir(parents=True,exist_ok=True)
    model = next(SCHOOL.glob('*.model3.json'))
    refs = json.loads(model.read_text())['FileReferences']
    moc, textures = SCHOOL/refs['Moc'], [SCHOOL/f for f in refs['Textures']]
    tracked = [model, moc, *textures, CORE, TOOL, REFERENCE]
    def lock():
        return {rel(p):digest(p) for p in tracked}
    before = lock()
    assert len(textures)==2
    tex = {}
    for i,file in enumerate(textures):
        raw = TEMP / f'tex{i}.rgba'
        sp.run(['ffmpeg','-loglevel','error','-y','-i',file,'-frames:v','1','-pix_fmt','rgba',
                '-f','rawvideo',raw],check=True)
        assert Image.open(file).size == (2048,2048) and raw.stat().st_size==2048*2048*4
        tex[str(i)] = dict(width=2048,height=2048,rgbaPath=rel(raw))
    index,info,hair=inspect(moc)
    render_set(moc,tex,index,[('full','full',None),('head','head',None)],'visible')
    for k in ('full','head'):
        assert len({r[k]['sha256'] for r in index.values()})==25
    new = np.asarray(Image.open(OUT/'full'/f'{key(0,0)}.png'))
    neutral = np.asarray(Image.open(REFERENCE).convert('RGBA'))
    assert np.array_equal(new,neutral), 'Neutral pixel mismatch'
    sheet()
    dump(OUT/'manifest.json',dict(source_sha256=before,canvas=info['canvasinfo'],
         coreVersion=info['coreVersion'],counts=info['counts'],
         default_values={p['id']:p['default'] for p in info['parameters']},
         views={k:raster(k) for k in VIEWS},face=FACE,lip=LIP,front_hair=hair,
         comparison=dict(reference=rel(REFERENCE),neutral_rgba_unequal_pixels=0,
                         neutral_rgba_sha256=hashlib.sha256(new.tobytes()).hexdigest()),
         ordered_x=list(AXES),ordered_y=list(reversed(AXES)),observations=index))
    print('PASS 25 distinct projections, neutral RGBA equal to stage0',flush=True)
    render_set(moc,tex,index,[('face','detail',FACE),('lip','detail',LIP),
                             ('hair','detail',hair),('composite','detail',None)],'measure')
    assert lock()==before
    print('PASS inputs unchanged')


if __name__=='__main__':
    sample()
