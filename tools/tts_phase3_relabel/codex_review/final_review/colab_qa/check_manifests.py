from pathlib import Path
import json,collections,sys
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent/'payload'
def getrows(f):return list(map(json.loads,(base/f).read_text().splitlines()))
def table(path):
 rows=getrows(path)
 data={r['uid']:r for r in rows}
 assert len(data)==len(rows)
 return data
raw=table('qwen3_train_raw.jsonl')
expanded=table('qwen3_expanded.jsonl')
allrows=table('qwen3_all.jsonl')
st=table('audit/segments.jsonl')
changes=table('audit/transcripts.jsonl')
index=table('audit/wav_index.jsonl')
h=table('../../human_review/round3_human_reviewed_691.jsonl')
assert (len(raw),len(expanded),len(allrows))==(334,590,664)
assert st.keys()<=raw.keys()<expanded.keys()<allrows.keys()==index.keys()
assert len(st)==5 and len(changes)==15
assert not allrows.keys() & {u for u,r in h.items() if r['emotion']=='drop'}
assert not {'NEW_016','NEW_608'}&allrows.keys()
for u,r in allrows.items():
 assert r['audio']==f'/content/megumin_data/wavs_24k/{u}.wav'
 assert r['ref_audio']=='/content/megumin_data/wavs_24k/NEW_218.wav'
 assert r['language']=='Japanese' and r['speaker']=='megumin'
 assert abs(index[u]['frames']/24000-r['duration_s'])<.000001
 if u in st:assert r['text']==st[u]['text'] and r['emotion']==st[u]['emotion']
 else:
  assert r['text']==(changes[u]['text'] if u in changes else h[u]['transcript_ja'])
  assert all(r[k]==h[u][k] for k in ['emotion','intensity','flavor_hint','instruct'])
 if u in expanded:
  assert expanded[u]==r
  assert u not in changes or not changes[u]['uncertain']
  if u not in raw:assert r['intensity']=='mid'
 if u in raw:
  assert raw[u]==r
  assert r['intensity']==('low' if r['emotion'] in ('neutral','happy','sad','shy') else 'high')
assert sum(x['frames']for x in index.values())==76803735
print('OK 691 reviewed, 30 drops, 15 transcripts, 2 -> 5 segments, 334 / 590 / 664 rows')

from hashlib import sha256
from zipfile import ZipFile
from payload.recipe import counts, PROMPTS, split
from wavpack import FINAL, verify

def digest(file):
 return sha256(file.read_bytes()).hexdigest()

qa=base.parent
for line in (qa/'originals.sha256').read_text().splitlines():
 want,filename=line.split('  ',1)
 assert digest(qa/filename)==want,filename
stats=json.loads((base/'summary.json').read_text())
assert stats['default_profile']=='expanded'
profiles={'strict':raw,'expanded':expanded,'all':allrows}
for name,items in profiles.items():
 rows=list(items.values())
 dist=counts(rows)
 assert stats[name]['instruct']==dist and stats[name]['count']==len(items)
 if name in ('expanded','all'):
  assert len(dist)==13 and min(dist.values())>0
 else:
  assert [p for p,n in dist.items() if n==0]==[PROMPTS['happy']]
 print(name,len(rows),'instruct',sum(v>0 for v in dist.values()),'/ 13')
readme=(base/'README.md').read_text()
for p in PROMPTS.values():
 assert '| '+p+' | '+' | '.join(str(stats[k]['instruct'][p])for k in ('expanded','strict','all'))+' |' in readme
rows=list(expanded.values())
train,val,sampled=split(rows)
assert (len(train),len(val),len(sampled))==(571,19,641)
print('Expanded full/train/val/sampled')
for k,p in PROMPTS.items():
 print(f'{k:10}',*(counts(s)[p] for s in (rows,train,val,sampled)))
files={f.relative_to(base).as_posix() for f in base.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'}
assert not any('__pycache__' in f for f in files)
refs=verify(FINAL,index,files)
assert refs==2*sum(map(len,profiles.values()))
with ZipFile(FINAL) as z:
 for f in files:
  assert z.read(f)==(base/f).read_bytes(),f
sha=digest(FINAL)
assert (qa/'bundle.sha256').read_text().strip().split()[0]==sha
nb=json.loads(FINAL.with_suffix('.ipynb').read_text())
assert nb['nbformat']==4
cells=[''.join(c['source'])for c in nb['cells']if c['cell_type']=='code']
assert len(cells)==6 and sha in cells[0] and 'PROFILE = "expanded"' in cells[0]
for c in cells:compile(c,'colab_cell','exec')
assert 'patched_sft_12hz.py' in cells[3] and 'eval_audition_all_epochs.zip' in cells[4] and 'min(metrics' in cells[5]
print('OK',refs,'paths, 664 WAV SHA-256, ZIP CRC and payload, 6 notebook cells, immutable inputs')
print(FINAL.stat().st_size,sha)

def test_notebook():
 from tempfile import TemporaryDirectory
 from unittest.mock import patch
 from types import ModuleType
 import contextlib,io
 with TemporaryDirectory(dir=qa) as tmp:
  home=Path(tmp)
  (home/FINAL.name).symlink_to(FINAL)
  for profile,want in [('expanded',590),('strict',334)]:
   # Simulate /content locally. The uploaded bytes and JSONL files are unchanged.
   first=cells[0].replace('home=Path("/content")',f'home=Path({str(home)!r})')
   if profile=='strict':
    first=first.replace('PROFILE = "expanded"','PROFILE = "strict"')
   first=first.replace('rows=read(train)','''rows=read(train)
for row in rows:
    for key in ("audio","ref_audio"):
        row[key]=str(home/Path(row[key]).relative_to("/content"))''')
   env={}
   with contextlib.redirect_stdout(io.StringIO()):
    exec(first,env)
   assert len(env['rows'])==want and env['PROFILE']==profile
   assert (env['EPOCHS'],env['BATCH_SIZE'],env['GRAD_ACCUM'],env['SEED'],env['EMPTY_INSTRUCT_PROB'])==(6,1,4,42,.10)
   assert env['EXPORT_EPOCH'] is None and not env['BACKUP_DRIVE']
   assert (env['LR'],env['MIN_LR_RATIO'],env['WARMUP_RATIO'],env['OVERSAMPLE_TARGET'],env['OVERSAMPLE_MAX_MULT'])==(2e-6,.1,.05,30,3)
   assert (env['EVAL_SEED'],env['TEMPERATURE'],env['TOP_P'])==(42,.7,.85)
   print('Notebook simulated upload',profile,want)
  downloads=[]
  colab=ModuleType('google.colab')
  colab.files=type('Files',(),{'download':downloads.append})
  out=home/'mini'
  out.mkdir()
  (out/'metrics.json').write_text(json.dumps([dict(epoch=i,val_loss=x)for i,x in enumerate([3,1,2])]))
  for i in range(3):
   f=out/f'checkpoint-epoch-{i}'
   (f/'speech_tokenizer').mkdir(parents=True)
   (f/'model.safetensors').write_text(str(i))
   (f/'speech_tokenizer/config.json').write_text('{}')
   (f/'config.json').write_text(json.dumps(dict(tts_model_type='custom_voice',talker_config=dict(spk_id=dict(megumin=3000),spk_is_dialect=dict(megumin=False)))))
  with patch.dict(sys.modules,{'google.colab':colab}),contextlib.redirect_stdout(io.StringIO()):
   for manual,expected in [(None,1),(0,0)]:
    env.update(out=out,EXPORT_EPOCH=manual)
    exec(cells[5],env)
    with ZipFile(downloads[-1]) as z:
     assert z.read('model.safetensors').decode()==str(expected)
     assert set(z.namelist())=={'config.json','model.safetensors','speech_tokenizer/config.json'}
  print('Mock checkpoint ZIP: auto-selected lowest loss (epoch 1), manual epoch 0 OK')
test_notebook()
