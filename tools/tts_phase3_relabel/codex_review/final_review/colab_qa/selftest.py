"""Offline CPU regression. No speech input, output to temporary test directories only."""
import ast
from collections import Counter
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import patch
import zipfile

import numpy as np
import torch
from torch import nn
from safetensors.torch import load_file
from transformers import AutoTokenizer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE/'payload'))
import setup_training as setup
from recipe import PROMPTS, split, schedule, counts
import audition

def read(name):
    return list(map(json.loads, (HERE/'payload'/name).read_text().splitlines()))

def upstream(tmp):
    sources = {k:Path('/tmp/megumin_'+v+'_909e.py') for k,v in
               [('dataset.py','ds'),('prepare_data.py','prep'),('sft_12hz.py','sft')]}
    if not all(f.exists() for f in sources.values()):
        # Explicitly use local cache for offline checking.
        sources = {k: HERE/'upstream'/k for k in setup.FILES}
    setup.setup(tmp, sources)
    for name in setup.FILES:
        try: setup.adapt(name,b"invalid")
        except ValueError: pass
        else: raise AssertionError(name)
    for path in tmp.glob('*.py'):
        compile(path.read_text(),str(path),'exec')
    src=(tmp/'patched_sft_12hz.py').read_text()
    for expr in ['torch_dtype=torch.float32','mixed_precision="bf16"','attn_implementation="sdpa"',
                 'torch.bfloat16','accelerator.autocast()','accelerator.clip_grad_norm_', 'torch.isfinite(loss)']:
        assert expr in src,expr
    assert 'target_speaker_embedding_sum' not in src and 'flash_attention_2' not in src
    # Substitute only unavailable Qwen runtime imports and real audio front-end.
    names=['librosa','qwen_tts.core.models.configuration_qwen3_tts','qwen_tts.core.models.modeling_qwen3_tts',
           'qwen_tts.inference.qwen3_tts_model']
    mods={n:ModuleType(n) for n in names}
    mods[names[1]].Qwen3TTSConfig=object
    mods[names[2]].mel_spectrogram=None
    mods[names[3]].Qwen3TTSModel=object
    sys.path.insert(0,str(tmp))
    with patch.dict(sys.modules,mods):
        import patched_dataset as ds
        import patched_sft_12hz as sft
    return ds,sft

def inspect_split():
    for profile in ('expanded','train_raw','all'):
        rows=read('qwen3_'+profile+'.jsonl')
        orig,val,aug=split(rows)
        assert split(rows)==split(list(reversed(rows)))
        assert split(rows,43)[1]!=val
        assert split(rows,42,0)[2]==orig==split(rows,42,30,0)[2]
        assert not any(r['uid']=='NEW_218' or r['uid'].count('_')>1 for r in val)
        assert max(Counter(r['uid'] for r in aug).values())<=3
        print(profile,'train/val/oversampled',len(orig),len(val),len(aug))
        if profile=='expanded':
            assert (len(orig),len(val),len(aug))==(571,19,641)
            print('class     full train val sampled')
        for name,p in PROMPTS.items():
            n,t,v,k=[counts(x)[p] for x in [rows,orig,val,aug]]
            assert t+v==n and k==max(t,min(30,t*3))
            if n>=10: assert v in (1,2)
            if profile=='expanded':print(f'{name:10} {n:3} {t:3} {v:3} {k:3}')
    rates=[schedule(i,966,.05,.1) for i in range(1,967)]
    assert rates[48]==1 and rates[-1]==.1 and rates[:49]==sorted(rates[:49]) and rates[48:]==sorted(rates[48:],reverse=True)

def mlx_function():
    root=ROOT/'Megumin_Live_Playground/.venv_qwen/lib'
    path=next(root.glob('python*/site-packages/mlx_audio/tts/models/qwen3_tts/qwen3_tts.py'))
    node=next(n for n in ast.walk(ast.parse(path.read_text())) if isinstance(n,ast.FunctionDef)
              and n.name=='_prepare_generation_inputs')
    env={'mx':np}
    exec('from __future__ import annotations\n'+ast.unparse(node),env)
    return env[node.name]

class TokenTrace:
    # Separate text and codec channels let every input token be compared exactly.
    def get_text_embeddings(self):
        return lambda x: np.stack([x,np.zeros_like(x)],-1)
    def get_input_embeddings(self):
        return lambda x: np.stack([np.zeros_like(x),x],-1)
    def text_projection(self,x):
        return x * np.array([2,1])

def token_test(ds,sft,tokenizer,processor,cfg):
    fn=mlx_function()
    mlx=NS(tokenizer=tokenizer,config=cfg,talker=TokenTrace())
    rows=read('qwen3_all.jsonl')
    rows.extend(dict(rows[0],instruct=k) for k in ['',None])
    codes=[[3]*16,[4]*16,[9]*16]
    data=ds.JapaneseDataset([dict(r,audio_codes=codes) for r in rows],processor,cfg)
    trace=NS(text_projection=lambda z:z*torch.tensor([2,1]),
             get_text_embeddings=lambda:lambda x:torch.stack([x,torch.zeros_like(x)],-1),
             get_input_embeddings=lambda:lambda x:torch.stack([torch.zeros_like(x),x],-1),
             code_predictor=NS(get_input_embeddings=lambda:[]))
    for i,r in enumerate(rows):
        item=data[i]
        n=item['instruction'].numel()
        if r['instruct']:
            ids=tokenizer.encode("<|im_start|>user\n"+r['instruct']+"<|im_end|>\n")
            assert item['instruction'][0].tolist()==ids
        else: assert n==0
        batch=data.collate_fn([item])
        expected=fn(mlx,r['text'],language='Japanese',speaker='megumin',instruct=r['instruct'])[0]
        actual=sft.embed(trace,batch,torch.tensor([[0,3000]]))
        length=expected.shape[1]
        np.testing.assert_array_equal(actual[:,:length].numpy(),expected)
        assert batch['codec'][0,n+5]==2058 and batch['codec'][0,n+7]==3000
        assert not batch['codec_on'][0,:n+3].any()
        assert batch['labels'][0,:length].eq(-100).all()
        assert batch['labels'][0,length:].tolist()==[3,4,9,cfg.talker_config.codec_eos_token_id]
        assert batch['frames'].sum()==3 and batch['attention'].all()
    dropped=ds.JapaneseDataset(data.data_list,processor,cfg,1.0)
    assert dropped[0]['instruction'].numel()==0 and data[0]['instruction'].numel()>0
    partial=ds.JapaneseDataset(data.data_list,processor,cfg,.10,42)
    assert 40<sum(partial[0]['instruction'].numel()==0 for _ in range(1000))<150
    print('MLX method + real tokenizer: 664/664 + empty + None; mixed input dropout OK')

class Predictor(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.ModuleList(nn.Embedding(16,4) for _ in range(15))
        self.linear=nn.Linear(4,16)
    def get_input_embeddings(self):return self.layers
    def forward_finetune(self,inputs_embeds,**kwargs):
        return NS(logits=self.linear(inputs_embeds.cumsum(1)[:,1:]))

class Talker(nn.Module):
    def __init__(self):
        super().__init__()
        self.model=nn.Module()
        self.model.codec_embedding=nn.Embedding(3072,4)
        self.text_projection=nn.Linear(4,4)
        self.linear=nn.Linear(4,3072)
        self.code_predictor=Predictor()
    def get_input_embeddings(self):return self.model.codec_embedding
    def get_text_embeddings(self):
        return lambda ids:(ids%9).float().unsqueeze(-1).expand(-1,-1,4)/9
    def forward(self,inputs_embeds,**kwargs):
        h=inputs_embeds.cumsum(dim=1)/30
        return NS(logits=self.linear(h),hidden_states=([h],None))

def mini_train(tmp,ds,sft,processor,cfg):
    model=nn.Module()
    model.config=cfg
    model.speaker_encoder=nn.Linear(4,4,bias=False)
    model.talker=Talker()
    base=tmp/'base'
    (base/'speech_tokenizer').mkdir(parents=True)
    (base/'speech_tokenizer/config.json').write_text('{}')
    (base/'config.json').write_text('{"talker_config":{}}')
    spk=torch.tensor([[.125,-.02,.4,.6]])
    expected=model.speaker_encoder(spk).detach()
    orig=model.talker.linear.weight.detach().clone()
    calls=[]
    model.speaker_encoder.register_forward_hook(lambda m,x,y:calls.append(y.dtype))
    codes=[[1]*16,[2]*16,[3]*16]
    rows=[dict(r,audio_codes=codes) for r in read('qwen3_expanded.jsonl')]
    dataset=ds.JapaneseDataset(rows,processor,cfg)
    with patch.object(ds.JapaneseDataset,'_load_audio_to_np',return_value=(None,24000)) as load, \
         patch.object(ds.JapaneseDataset,'extract_mels',return_value=spk) as mel:
        for _ in range(1600):assert dataset.reference_mel() is spk
        assert load.call_count==mel.call_count==1
        load.reset_mock();mel.reset_mock()
        args=NS(seed=42,grad_accum=4,batch_size=16,num_epochs=2,lr=2e-6,warmup=.05,min_ratio=.1,
                empty_prob=.1,target=30,max_mult=3,backup=str(tmp/'backup'),output_model_path=str(tmp/'out'),
                init_model_path=str(base),train_jsonl=str(tmp/'codes.jsonl'))
        Path(args.train_jsonl).write_text(''.join(json.dumps(r)+'\n' for r in rows))
        def mock_load(*a,**kw):
            assert kw==dict(attn_implementation='sdpa',torch_dtype=torch.float32)
            return NS(model=model,processor=processor)
        real=sft.Accelerator
        sft.Accelerator=lambda **kw:real(cpu=True,**kw)
        sft.Qwen3TTSModel=NS(from_pretrained=mock_load)
        sft.train(args)
        assert load.call_count==mel.call_count==1 and calls==[torch.float32]
    assert (model.talker.linear.weight!=orig).any()
    assert model.talker.linear.weight.dtype==torch.float32
    for epoch in [0,1]:
        folder=tmp/'out'/f'checkpoint-epoch-{epoch}'
        state=load_file(folder/'model.safetensors')
        assert all(v.dtype==torch.bfloat16 and not k.startswith('speaker_encoder') for k,v in state.items())
        assert torch.equal(state['talker.model.codec_embedding.weight'][3000],expected[0].bfloat16())
        assert (folder/'speech_tokenizer/config.json').exists()
        assert (tmp/'backup'/folder.name/'model.safetensors').read_bytes()==(folder/'model.safetensors').read_bytes()
        assert json.loads((folder/'config.json').read_text())==dict(tts_model_type='custom_voice',talker_config=dict(spk_id={'megumin':3000},spk_is_dialect={'megumin':False}))
    metrics=json.loads((tmp/'out/metrics.json').read_text())
    assert [r['updates'] for r in metrics]==[11,22] and all(math.isfinite(r['val_loss'])for r in metrics)
    assert metrics[-1]['lr']==2e-7
    delta=(model.talker.linear.weight.detach()!=orig).float().mean()
    print('CPU tiny model with mock reference and codes, updated fraction',float(delta),'speaker calls',len(calls))

def audio_plan_test(tmp):
    # Synthetic data only. Never decode, synthesize or play project audio.
    calls=[]
    def mock_voice(**kw):
        calls.append(kw)
        return [np.linspace(-0.05,0.05,240)],24000
    load=lambda path:NS(generate_custom_voice=mock_voice)
    out=tmp/'out'
    audition.render(out,6,42,.70,.85,load)
    assert len(calls)==108
    for e in range(6):
        group=calls[18*e:18*e+18]
        assert {r['instruct'] for r in group[:14]}==set(PROMPTS.values())|{''}
        assert {r['text'] for r in group[:14]}=={audition.SAME}
        assert [r['text']for r in group[14:]]==list(audition.LINES.values())
    with zipfile.ZipFile(out/'eval_audition_all_epochs.zip') as z:
        assert len([x for x in z.namelist()if x.endswith('.wav')])==108
    print('108 synthetic files, 6-epoch blinded index, PCM16/24k and archive OK')

if __name__=='__main__':
    torch.set_num_threads(1)
    torch.manual_seed(42)
    inspect_split()
    local=ROOT/'models/qwen3_tts_megumin_ep4_8bit'
    tokenizer=AutoTokenizer.from_pretrained(str(local),local_files_only=True)
    def processor(text,**kw):
        return dict(input_ids=torch.tensor([tokenizer.encode(text)]))
    cfg=NS(**json.loads((local/'config.json').read_text()))
    cfg.talker_config=NS(**cfg.talker_config)
    with tempfile.TemporaryDirectory(dir=HERE) as wd:
        tmp=Path(wd)
        ds,sft=upstream(tmp)
        token_test(ds,sft,tokenizer,processor,cfg)
        mini_train(tmp,ds,sft,processor,cfg)
        audio_plan_test(tmp)
    print('PASS offline regression')
