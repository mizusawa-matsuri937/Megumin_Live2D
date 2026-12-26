"""CPU-only Blender check with a small, in-memory leg and footwear sample.

This starts from an empty scene, creates no file and invokes no renderer.
Elevated isolated quads stand in for unused array indices, as in R1. They
never enter foot, shoe or support geometry measurements. The production
verify() entry remains exclusive to the complete, re-opened R2 blend.
"""
import argparse
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def launch():
    """Keep the executable's runtime directories separate from project files."""
    import os
    import subprocess
    import tempfile
    blender = '/Applications/Blender.app/Contents/MacOS/Blender'
    with tempfile.TemporaryDirectory(prefix='smoke-',dir=HERE) as tmp:
        env = os.environ.copy()
        for key in ('TMPDIR','TMP','TEMP','HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME',
                    'BLENDER_USER_RESOURCES','BLENDER_USER_CONFIG','BLENDER_USER_SCRIPTS',
                    'BLENDER_USER_DATAFILES','BLENDER_USER_EXTENSIONS'):
            folder = Path(tmp)/key
            folder.mkdir()
            env[key] = str(folder)
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        subprocess.run([blender,'--background','--factory-startup','--disable-autoexec',
                        '--offline-mode','--threads','2','--python-exit-code','2',
                        '-P',str(Path(__file__).resolve()),'--',*sys.argv[1:]],
                       check=True, env=env, cwd=tmp)


def sample(argv):
    import bpy
    import numpy as np
    sys.path.insert(0,str(HERE))
    import footwear as fw
    import proof
    sys.path.insert(0,str(fw.F01.parent/'E01/src'))
    import shoes

    parser = argparse.ArgumentParser()
    parser.add_argument('label',nargs='?',default='reopen')
    parser.add_argument('--r2',action='store_true')
    opt = parser.parse_args(argv)
    assert opt.label and opt.label.isalnum()
    assert not bpy.data.filepath
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shoes.build(bpy.context.scene.collection)
    bpy.context.view_layer.update()
    inputs = fw.R2/'work' if opt.r2 else fw.W
    source = {s:fw.data_for(s) for s in fw.SIDES}
    npoly = max(d['faces'].max()//2 for d in source.values())+1
    nvert = max(d['ids'].max() for d in source.values())+1
    q = np.full((npoly,4),-1,'i')
    v = np.full((nvert,3),.35,'f')
    mask = np.zeros((npoly,2),'i')
    with np.load(fw.COV/'rules.npz') as rules:
        flags = rules['flags']
    for s,d in source.items():
        with np.load(inputs/f'{opt.label}{s}.npz') as case:
            if 'ids' in case:
                assert np.array_equal(case['ids'],d['ids'])
            leg = case['v']
        assert leg.shape==d['v'].shape and np.isfinite(leg).all()
        rows = d['faces'][::2]//2
        v[d['ids']] = leg
        q[rows] = d['ids'][d['q']]
        mask[rows] = flags[d['parent'][::2]+fw.SIDES[s][1],1:]
    fill = np.flatnonzero(q[:,0]<0)
    extra = np.tile([[0,0,.5],[1,0,.5],[1,1,.5],[0,1,.5]],(len(fill),1))
    extra[:,0] += np.repeat(3*fill,4)
    unused = np.setdiff1d(np.arange(nvert),np.r_[source['L']['ids'],source['R']['ids']])
    needed = len(extra)-len(unused)
    slots = np.r_[unused,nvert+np.arange(needed)]
    q[fill] = slots.reshape(-1,4)
    v = np.vstack([v,np.zeros((needed,3),'f')])
    v[slots] = extra
    m = bpy.data.meshes.new('Local footwear test')
    m.from_pydata(v.tolist(),[],q.tolist())
    m.update()
    body = bpy.data.objects.new('Leg regions only',m)
    bpy.context.scene.collection.objects.link(body)
    for i,key in enumerate(fw.MASKS):
        m.attributes.new(key,'INT','FACE').data.foreach_set('value',mask[:,i].copy())
    runpy.run_path(str(fw.F01.parent/'E02/src/build.py'))['add_mask'](body)
    m.update()
    bpy.context.view_layer.update()
    # Capture the production call's result without creating integration.json.
    def in_memory(name,result):
        assert name=='integration.json'
        return result
    with patch.object(fw,'save',in_memory):
        applied = fw.apply(body,socks=True)
    gear,parts = fw.evaluate_items()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    legs = fw.leg_data(ev)
    changes,coverage = fw.plan(legs,gear)
    assert coverage==applied['coverage'] and fw.update_fields(body,changes)==applied['fields']
    for item in applied['socks'].values():
        assert item['control_position_sha256']==parts[item['name']]['control_position_sha256']
    geometry = proof.check(legs,gear,changes,True)
    gates = fw.test_switches(body)
    report = dict(kind='Blender local exercise only; no blend loaded or saved',stage=opt.label,
                  inputs=str(inputs.relative_to(fw.F01)),blender=bpy.app.version_string,
                  socks=applied['socks'],coverage=coverage,parts=parts,geometry=geometry,switches=gates)
    if not opt.r2 and opt.label=='reopen':
        ref = json.loads((fw.F01/'team/06-contact/reopened.json').read_text())
        assert coverage==ref['coverage']
        for s in fw.SIDES:
            a,b = geometry[s],ref['geometry'][s]
            for key in ('visibility','support','minimum_skin_to_sock_BU','minimum_sock_to_shoe_BU',
                        'minimum_skin_to_last_BU','outsole_min_z_BU','shoe_join_contacts'):
                assert a[key]==b[key],(s,key)
        report['matched_r1_coverage_visibility_support_distances_shoe_joins'] = True
    stage = ('r2-' if opt.r2 else 'r1-')+opt.label
    fw.save('sample-'+stage+'.json',report)
    assert geometry['ok'] and gates['restored']
    print('BLENDER LOCAL PASSED',flush=True)


if __name__=='__main__':
    if 'bpy' in sys.modules:
        sample(sys.argv[sys.argv.index('--')+1:])
    else:
        launch()
