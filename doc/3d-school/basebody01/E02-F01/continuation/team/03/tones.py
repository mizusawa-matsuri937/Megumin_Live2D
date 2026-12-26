"""Read the controller's Cycles trials. No rendering or image writes."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
C = ROOT/'continuation'
sys.dont_write_bytecode = True
sys.path.insert(0,str(ROOT/'team/08-art'))
from inspect_tone import evaluate, panel_rgb


def measurement(p):
    r = evaluate(p)
    y = panel_rgb(p) @ np.array([.2126,.7152,.0722])
    # The five columns immediately inward of R1's wider measurement band.
    inward = .5*(y[719:745,214:219]+y[739:765,214:219]) - y[729:755,214:219]
    return dict(path=str(p.relative_to(ROOT)),sha256=r['sha256'],
                hallux_root_p50_p90=r['hallux_root_valley_p50_p90'],
                hallux_medial_214_218_max=float(np.round(np.max(inward),2)),
                cleft_dark_eq_width_px=[item['dark_equivalent_px'] for item in r['clefts']])


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    records = {r['path']:r for r in map(json.loads,(C/'records/studies.jsonl').read_text().splitlines())}
    reference = records['work/tests/soft4/front.png']
    samples = dict(reference=measurement(ROOT/'input/front.png'),R1=measurement(ROOT/'review/color/front.png'))
    original = np.load(ROOT/'work/reopenL.npz')
    data = {}
    for name in ('soft4','web','mix','refine','chosen'):
        path = 'work/tests/'+name+'/front.png'
        meta = records[path]
        points = C/'work'/(name+'L.npz')
        assert all(meta[k]==reference[k] for k in ('matrix','scale','camera','w','h','samples','engine'))
        assert sha(C/path) == meta['sha256'] and sha(points) == meta['source_sha256']
        samples[name] = measurement(C/path)
        samples[name]['source_sha256'] = meta['source_sha256']
        with np.load(points,allow_pickle=False) as a:
            data[name] = {k:a[k] for k in ('v','uvw','nail')}
    selected = json.loads((C/'records/chosen.json').read_text())
    assert selected['web']=='finish'
    finish = np.load(HERE/'finish.npz')['L']
    assert selected['L']['patches']['web']==hashlib.sha256(np.ascontiguousarray(finish)).hexdigest()
    assert selected['L']['xyz']==hashlib.sha256(np.ascontiguousarray(data['chosen']['v'])).hexdigest()
    samples['chosen']['components'] = {k:selected[k] for k in ('web','nail','outline','extra')}
    for k in ('v','uvw','nail'):
        assert np.array_equal(original[k],data['soft4'][k])
    for k in ('uvw','nail'):
        assert np.array_equal(data['web'][k],original[k])
        assert np.array_equal(data['mix'][k],data['refine'][k])
    web = np.load(HERE/'web.npz')['L']
    refine = np.load(HERE/'refine.npz')['L']
    assert np.array_equal(data['web']['v'],original['v']+web)
    err = data['refine']['v'].astype(float)-data['mix']['v']-(refine-web)
    assert np.max(np.abs(err)) < 2.e-8
    report = dict(front_studies=dict(engine=reference['engine'],camera=reference['camera'],
                                     width=reference['w'],height=reference['h'],samples=reference['samples']),
                  mix_to_refine_shift_max_noise_BU=float(np.max(np.abs(err))),
                  frames=samples)
    (HERE/'tones.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    for name,r in samples.items():
        print(name,r['hallux_root_p50_p90'],r['hallux_medial_214_218_max'],r['cleft_dark_eq_width_px'])


if __name__=='__main__':
    main()
