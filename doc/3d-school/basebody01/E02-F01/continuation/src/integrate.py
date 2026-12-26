"""R2 uses the measured R1 positions and original E02 face identifiers.
The established E02 builder, its tests and the working files stay read-only.
Call 'build' and 'read' in separate Blender background processes.
"""
from pathlib import Path
import sys,shutil,json,hashlib
sys.dont_write_bytecode=True
C=Path(__file__).resolve().parents[1]
R=C.parent
sys.path.insert(0,str(R/'src'))
import frames,assemble,verify,numpy as np,bpy
from frames import read,save,sha,sig
W=C/'work';FNAME='Megumin_BaseBody_E02_F01_R2.blend'
for lib in (frames,assemble,verify):
    lib.P=C;lib.W=W
    lib.MODEL=C/'model'/FNAME
    lib.FW=C/'team/08/footwear.py'
assert frames.E==R.parent/'E02'
def inputs():
    for kind in ('before','poses_before'):
        old=R/'qa'/(kind+'.json');new=C/'qa'/old.name
        if not new.exists():shutil.copyfile(old,new)
        assert read(old)==read(new)
    for side in 'LR':
        orig=R/'work'/(side+'.npz')
        if not (W/orig.name).exists() or sha(W/orig.name)!=sha(orig):
            shutil.copyfile(orig,W/orig.name)
    assert sha(R/'model/Megumin_BaseBody_E02_F01.blend')==read(R/'records/model.json')['sha256']
    assert sha(R/'../E02/model/Megumin_BaseBody_E02.blend')==read(C/'qa/before.json')['../E02/model/Megumin_BaseBody_E02.blend']['sha256']
    assert not (C/'model'/FNAME).exists()
def before_save(*_):
    s=bpy.context.scene
    s.name='01  E02-F01 · R2 · 标准身体'
    s['F01']='R2 静态精修。沿用 K、原头及双手。07 控制鞋袜。'
    s['F01_R1_sha256']=read(R/'records/model.json')['sha256']
    text=bpy.data.texts.get('E02-F01 · 阅读说明')
    if text:
        text.write('\nR2 追加精修 · 调整前掌两侧、外侧趾间过渡和拇趾甲的曲面参数。未进入 E03。\n')
    tree=bpy.data.node_groups['F01 · 甲面与边缘']
    mix=sorted([n for n in tree.nodes if n.type=='MIX_RGB'],key=lambda n:n.location.x)
    assert len(mix)==3
    mix[0].inputs[2].default_value=(.967,.913,.908,1)
    mix[1].inputs[2].default_value=(.595,.413,.34,1)
    mix[2].inputs[2].default_value=(1.148,1.136,1.129,1)
    print('R2 MATERIAL AND METADATA',flush=True)
def build():
    inputs()
    def before_write(path,data):
        if path==C/'records/build.json':
            before_save()
        save(path,data)
    assemble.save=before_write
    assemble.build()
    assert read(C/'records/model.json')['file']==FNAME
def verify_again():
    verify.verify()
    r=read(C/'qa/reopened.json')
    prev=read(R/'qa/reopened.json')
    s=bpy.context.scene
    assert s['F01_R1_sha256']==prev['sha256']
    assert 'R2' in s.name
    mix=sorted([n for n in bpy.data.node_groups['F01 · 甲面与边缘'].nodes if n.type=='MIX_RGB'],key=lambda n:n.location.x)
    assert np.allclose(mix[0].inputs[2].default_value,[.967,.913,.908,1])
    assert r['pass_all'] and r['original_triangle_order'] and r['footwear']
    assert read(C/'records/build.json')['unchanged_parts']==read(R/'records/build.json')['unchanged_parts']
    for k in ('uv','counts','corner_indices','rig','visible','packed'):
        assert r[k]==prev[k],k
    for k in prev['fields']:
        if k not in ('E02 Cover','E02 Guard'):assert r['fields'][k]==prev['fields'][k]
    q={'R1':prev['sha256'],'R2':r['sha256'],'unchanged_non_foot_parts':r['unchanged_parts'],'sides':{}}
    for side in 'LR':
        a=np.load(R/'work'/('reopen'+side+'.npz'));b=np.load(W/('reopen'+side+'.npz'))
        for key in ['ids','q','f','faces','parent']:assert np.array_equal(a[key],b[key])
        for key in ['Basis','half','rod']:assert np.array_equal(b['v'],b[key])
        changed=(a['v']!=b['v']).any(1)
        assert np.all(a['v'][changed,2]<.06)
        assert np.array_equal(a['v'][a['v'][:,2]<.01801],b['v'][a['v'][:,2]<.01801])
        q['sides'][side]=dict(moved=int(changed.sum()),max_bu=float(np.linalg.norm(b['v']-a['v'],axis=1).max()),
            zmax_old=float(a['v'][changed,2].max()),zmax_new=float(b['v'][changed,2].max()),
            nails_changed=int((a['uvw']!=b['uvw']).any(1).sum()),fixed_near_floor=True)
    save(C/'qa/compare.json',q);print('R2 OK',q,flush=True)
def complete_staging():
    # Only completes our unpublished initial build. A different digest is never replaced.
    s,previous=frames.load()
    assert previous=='45febffc4f8d28f0b84861968f3288c366cc9648503364a15e036ce741968610'
    assert 'F01_R1_sha256' not in s
    out=C/'model'/FNAME
    save(C/'records/preflight.json',read(C/'records/model.json'))
    before_save()
    assert 'R2' in s.name and s['F01_R1_sha256']==read(R/'records/model.json')['sha256']
    stage=W/'render-ready.blend'
    assert not stage.exists()
    bpy.context.preferences.filepaths.save_version=0
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(stage),compress=True,relative_remap=False)
    assert stage.stat().st_size>650000000 and sha(out)==previous
    info=dict(file=FNAME,bytes=stage.stat().st_size,sha256=sha(stage),blender=bpy.app.version_string)
    stage.replace(out)
    save(C/'records/model.json',info)
    print('STAGED',info,flush=True)
if __name__=='__main__':
    {'build':build,'read':verify_again,'stage':complete_staging}[sys.argv[-1]]()
