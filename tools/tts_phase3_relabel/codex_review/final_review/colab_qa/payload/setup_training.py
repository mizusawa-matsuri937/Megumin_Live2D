"""Fetch pinned upstream code, check hashes, then adapt it for one Japanese speaker."""
from pathlib import Path
from hashlib import sha256
from urllib.request import urlopen
import sys

REV = '909e1529c49a563fec801cac48ddd884c791eb9e'
FILES = {
    'dataset.py':'cb839aa383ba3e727718bebadddf1d07bbb211f16be0c66e9a533d66c76cc60e',
    'prepare_data.py':'d5ed3611e85aadae0ade2b2ab4fa921bb0fdcd8dad8f62c518b75497fcb02b9c',
    'sft_12hz.py':'185f33ff422da04f64a2b71ee62df7cf3ce9ae7cd6c8bc499f0587d05f148a45',
}
def replace(code, old, new):
    if code.count(old)!=1:
        raise ValueError('Upstream mismatch: '+old)
    return code.replace(old,new)

def adapt(name,raw):
    if sha256(raw).hexdigest()!=FILES[name]:
        raise ValueError('Source hash mismatch: '+name)
    code=raw.decode()
    if name=='prepare_data.py':
        code=replace(code,'BATCH_INFER_NUM = 32','BATCH_INFER_NUM = 4')
    here=Path(__file__).resolve().parent
    # Keep the pinned text/mel utilities. Replace the multilingual collation and
    # multi-speaker training paths rather than splicing new logic into dead branches.
    if name=='dataset.py':
        code=code[:code.index('    def __getitem__')]+(here/'ja_dataset.py').read_text()
    if name=='sft_12hz.py':
        code=code[:code.index('target_speaker_embedding = None')]
        code=replace(code,'from dataset import TTSDataset','from patched_dataset import JapaneseDataset')
        code=code.replace('from transformers import AutoConfig','')
        code+=(here/'ja_train.py').read_text()
    compile(code,name,'exec')
    return code

def setup(destination, cache=None):
    destination.mkdir(parents=True,exist_ok=True)
    here=Path(__file__).resolve().parent
    for name in FILES:
        if cache is None:
            with urlopen(f'https://raw.githubusercontent.com/vspeech/Qwen3-TTS-Train/{REV}/finetuning/{name}',timeout=45) as response:
                raw=response.read()
        else:
            raw=cache[name].read_bytes()
        code=adapt(name,raw)
        filename=name if name=='prepare_data.py' else 'patched_'+name
        (destination/filename).write_text(code)
        print('Verified and prepared',filename)
    (destination/'recipe.py').write_bytes((here/'recipe.py').read_bytes())

if __name__=='__main__':
    setup(Path(sys.argv[1]))
