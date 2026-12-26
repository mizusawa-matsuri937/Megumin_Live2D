"""Measure alternative silver finishes on the existing belt data via ../src/isolated.py."""
import sys,os,runpy,json
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
SRC=ROOT.parent/'src'
sys.path[:0]=[str(ROOT),str(SRC)]
os.environ['C25B_TMP']=str(ROOT)
import bpy, palette,build
tests={
 'stock':{},
 's1':{'buckle':('银色带扣','AD9FB6',.855,.038,.414,.34,0.,.14,.61,0.,'silver')},
 's2':{'buckle':('银色带扣','AC9DB5',.847,.038,.48,.32,0.,.14,.78,0.,'silver')},
 's3':{'buckle':('银色带扣','AD9DB2',.862,.035,.334,.34,0.,.14,.32,0.,'silver')},
 's4':{'buckle':('银色带扣','AEA1AE',.869,.029,.319,.35,0.,.14,.51,0.,'silver')},
 's5':{'buckle':('银色带扣','AE9FB1',.878,.033,.353,.35,0.,.14,.47,0.,'silver')},
 's6':{'buckle':('银色带扣','A398AA',.872,.027,.314,.32,0.,.14,.70,0.,'silver')},
 's7':{'buckle':('银色带扣','B0A6B2',.884,.014,.245,.24,0.,.14,.398,0.,'silver')},
 's8':{'buckle':('银色带扣','B9AEBB',.895,.014,.174,.25,0.,.14,.270,0.,'silver')},
 's9':{'buckle':('银色带扣','B2A7B3',.886,.016,.287,.28,0.,.14,.48,0.,'silver')}
}
raw_hardware=build.hardware
def measure(name,views,tag=''):
    assert not tag or tag.isalnum()
    folder=ROOT/('silver_'+name+('_'+tag if tag else ''))
    assert not folder.exists(), folder
    if name=='approved':
        import silver
        settings=silver.FINISH
        maker=silver.make
    else:
        settings=tests[name].copy()
        if settings:
            settings['buckle_dark']=('带扣内侧','796985',.88,.045,.42,.35,0.,.14,.64,0.,'silver')
        cache={}
        def maker(k):
            if k not in settings: return palette.make(k)
            if k not in cache: cache[k]=palette._create(k,settings[k],'probe_'+name)
            if k=='buckle' and name=='s5':
                bs=next(n for n in cache[k].node_tree.nodes if n.type=='BSDF_PRINCIPLED')
                bs.inputs['Coat Weight'].default_value=.56
                bs.inputs['Coat Roughness'].default_value=.179
                bs.inputs['Coat IOR'].default_value=1.45
            return cache[k]
    def isolated_finish():
        raw_hardware()
        for obj in bpy.context.scene.objects:
            if obj.get('belt_part') in ('frame','pin'):
                assert len(obj.data.materials)==2
                for j,key in enumerate(('buckle','buckle_dark')):
                    obj.data.materials[j]=maker(key)
    sys.argv=['silver_probe','--',folder.name,*views]
    build.hardware=isolated_finish
    try:runpy.run_path(str(SRC/'isolated.py'),run_name='__main__')
    finally:build.hardware=raw_hardware
    objects={o['belt_part']:o['source_sha256'] for o in bpy.context.scene.objects if 'belt_part' in o}
    assert set(objects)=={'frame','pin','strap','tab'}
    summary=dict(tag=name,metal={k:settings.get(k,palette.PALETTE[k]) for k in ['buckle','buckle_dark']},
        parts=objects,rig='C25',samples=9,views=views,blender=bpy.app.version_string)
    (folder/'test.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
names=sys.argv[sys.argv.index('--')+1:]
tag=names.pop(0)[4:] if names and names[0].startswith('tag=') else ''
for name in names: measure(name,['belt','buckle','side'],tag)
