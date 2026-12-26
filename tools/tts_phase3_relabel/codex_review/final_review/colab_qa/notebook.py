import json,hashlib
from pathlib import Path
p=Path('payload')
cells=[]
def cell(s,md=False):
 d=dict(cell_type='markdown' if md else 'code',metadata={},id='megumin-%02d'%len(cells),source=s.strip().splitlines(True))
 if not md:
  d.update(execution_count=None,outputs=[])
  compile(s,'cell','exec')
 cells.append(d)
cell("""# 惠惠｜G4 日语单人情绪 SFT
使用全新 Colab G4 运行时。把配套 ZIP 原样上传到左侧文件栏的 /content，再按顺序运行。默认 expanded 覆盖全部 13 种指令，strict 是缺少 Cheerful 的历史档。模型为 Qwen3-TTS 1.7B Base，日语单人，SDPA，FP32 主权重，BF16 混合精度。
默认每轮写入一个约 3.8 GB 主权重及配套文件。开启云盘备份后会请求授权并在每轮结束时复制检查点。临时断线后如需重新连接，重新运行配置与安装单元，设置 out 指向已保存目录后再执行试听或导出。检查点不含优化器状态。
""",True)
cell('''from pathlib import Path
import sys, json, hashlib, zipfile, subprocess, shutil, time
PROFILE = "expanded" # @param ["expanded","strict"]
SEED = 42 # @param {type:"integer"}
EMPTY_INSTRUCT_PROB = 0.10 # @param {type:"number"}
OVERSAMPLE_TARGET = 30 # @param {type:"integer"}
OVERSAMPLE_MAX_MULT = 3 # @param {type:"integer"}
LR = 2e-6 # @param {type:"number"}
EPOCHS = 6 # @param {type:"integer"}
BATCH_SIZE = 1 # @param {type:"integer"}
GRAD_ACCUM = 4 # @param {type:"integer"}
WARMUP_RATIO = 0.05 # @param {type:"number"}
MIN_LR_RATIO = 0.10 # @param {type:"number"}
EVAL_SEED = 42 # @param {type:"integer"}
TEMPERATURE = 0.70 # @param {type:"number"}
TOP_P = 0.85 # @param {type:"number"}
BACKUP_DRIVE = False # @param {type:"boolean"}
EXPORT_EPOCH = None # @param {type:"raw"}
assert PROFILE in ("expanded","strict") and min(EPOCHS, BATCH_SIZE, GRAD_ACCUM) >= 1 and LR > 0
assert 0<=EMPTY_INSTRUCT_PROB<=1 and 0<=WARMUP_RATIO<1 and 0<=MIN_LR_RATIO<=1
assert min(OVERSAMPLE_TARGET,OVERSAMPLE_MAX_MULT,SEED,EVAL_SEED)>=0 and 0<TOP_P<=1 and TEMPERATURE>0
assert EXPORT_EPOCH is None or type(EXPORT_EPOCH) is int and 0<=EXPORT_EPOCH<EPOCHS
home=Path("/content")
archive=home/"Megumin_Qwen3_Colab.zip"
data=home/"megumin_data"
if not archive.is_file():
    raise FileNotFoundError("请在左侧文件栏上传 Megumin_Qwen3_Colab.zip 到 /content")
def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024), b""): h.update(block)
        return h.hexdigest()
if digest(archive) != "__SHA__":
    raise ValueError("压缩包与此版笔记本不匹配，请检查上传是否完整")
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist())==len(set(z.namelist()))
    for name in z.namelist():
        target=data/name
        assert target.resolve().is_relative_to(data.resolve()) and not target.is_symlink()
        if target.exists() and digest(target)!=hashlib.sha256(z.read(name)).hexdigest():
            raise FileExistsError(f"已有同名不同内容的文件 {target}，请使用新运行时，避免混用旧数据集")
    z.extractall(data)
def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]
index=read(data/"audit/wav_index.jsonl")
assert len(index)==664
for item in index:
    assert digest(data/"wavs_24k"/(item["uid"]+".wav"))==item["sha256"]
train=data/{"strict":"qwen3_train_raw.jsonl","expanded":"qwen3_expanded.jsonl"}[PROFILE]
rows=read(train)
summary=json.loads((data/"summary.json").read_text())[PROFILE]
assert len(rows)==len({r["uid"] for r in rows})==summary["count"]
assert {r["ref_audio"] for r in rows}=={str(data/"wavs_24k/NEW_218.wav")}
assert all(Path(r["audio"]).is_file() and r["language"]=="Japanese" and r["instruct"] and r["text"] for r in rows)
from collections import Counter
assert Counter(r["instruct"] for r in rows)==Counter(summary["instruct"])
if PROFILE == "expanded":
    assert len(summary["instruct"]) == 13 and min(summary["instruct"].values()) > 0
else:
    print("历史 strict 档缺少 Cheerful")
print(PROFILE,summary)''')
cell('''# 安装和模型下载都在 Colab 运行时内完成
def run(*args,timeout=1800):
    subprocess.run([str(a) for a in args],check=True,timeout=timeout)
py=sys.executable
run(py,"-c","import torch; assert torch.cuda.is_available() and torch.cuda.is_bf16_supported(), '请启用支持 BF16 的 GPU，例如 G4'; print(torch.cuda.get_device_name(), torch.__version__); x=torch.eye(8,device='cuda',dtype=torch.bfloat16); assert (x@x).sum().item()==8")
if not shutil.which("sox"):
    run("apt-get","-qq","update")
    run("apt-get","-qq","install","-y","sox")
run(py,"-m","pip","install","-q","qwen-tts==0.1.1","accelerate==1.12.0","safetensors")
scripts=home/"megumin_sft"
run(py,data/"setup_training.py",scripts)
run(py,scripts/"patched_sft_12hz.py","--help")
base=home/"megumin_base_1_7b"
run(py,"-c",f"from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen3-TTS-12Hz-1.7B-Base',local_dir={str(base)!r},max_workers=4)",timeout=3600)
assert json.loads((base/"config.json").read_text())["talker_config"]["codec_language_id"]["japanese"]==2058''')
cell('''# 提取 12 Hz 编码。已有同一清单的合格编码会自动复用。
codes=home/f"megumin_{PROFILE}_{digest(train)[:12]}_codes.jsonl"
def check_codes(path):
    coded=read(path)
    assert len(coded)==len(rows)
    for raw,row in zip(rows,coded):
        matrix=row.pop("audio_codes")
        assert row==raw and len(matrix)>0 and all(len(frame)==16 for frame in matrix)
if not codes.exists():
    temp=codes.with_suffix(".partial")
    run(py,scripts/"prepare_data.py","--device","cuda:0","--tokenizer_model_path","Qwen/Qwen3-TTS-Tokenizer-12Hz","--input_jsonl",train,"--output_jsonl",temp,timeout=5400)
    check_codes(temp)
    temp.replace(codes)
check_codes(codes)
print("编码已校验",len(rows))''')
cell('''# 每次启动训练均使用独立目录。执行本格会使用 GPU。
out=home/("megumin_"+PROFILE+"_"+time.strftime("%Y%m%d_%H%M%S"))
backup=None
if BACKUP_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    backup=home/"drive/MyDrive/Megumin_Qwen3"/out.name
    backup.mkdir(parents=True,exist_ok=False)
print("输出目录",out,"备份目录",backup,flush=True)
options=dict(init_model_path=base,output_model_path=out,train_jsonl=codes,num_epochs=EPOCHS,
             seed=SEED,empty_prob=EMPTY_INSTRUCT_PROB,target=OVERSAMPLE_TARGET,max_mult=OVERSAMPLE_MAX_MULT,
             batch_size=BATCH_SIZE,grad_accum=GRAD_ACCUM,lr=LR,warmup=WARMUP_RATIO,min_ratio=MIN_LR_RATIO)
if backup: options["backup"]=backup
run(py,scripts/"patched_sft_12hz.py",*[v for k,value in options.items() for v in ("--"+k,value)],timeout=43200)
for item in json.loads((out/"metrics.json").read_text()):
    print(item)''')
cell("""## 同句盲听
下一格遍历每个检查点，每轮合成 14 条同句和 4 条角色句。相同 test 编号使用同一台词和指令，voice 编号跨测试保持一致。先听 wav，再看 answer_key.csv 选零起算的 epoch。""",True)
cell('''run(py,data/"audition.py",out,EPOCHS,"--seed",EVAL_SEED,"--temperature",TEMPERATURE,"--top_p",TOP_P,timeout=14400)
audition=out/"eval_audition_all_epochs.zip"
if BACKUP_DRIVE and out.parent==home:
    shutil.copy2(audition,backup/audition.name)
from google.colab import files
files.download(str(audition))''')
cell("""## 导出选中的一轮
默认选择验证损失最低的一轮。手动挑选时在下格首行去掉注释并填写编号，首轮为 0。只需重跑本格。浏览器大文件下载不稳定时，可在左侧文件栏下载，或使用云盘中对应的检查点目录。""",True)
cell('''# EXPORT_EPOCH = 2
metrics=json.loads((out/"metrics.json").read_text())
assert metrics and all(0<=m["val_loss"]<float("inf") for m in metrics)
selected=min(metrics,key=lambda m:m["val_loss"])["epoch"] if EXPORT_EPOCH is None else EXPORT_EPOCH
assert type(selected) is int and selected in {m["epoch"] for m in metrics}
folder=out/f"checkpoint-epoch-{selected}"
config=json.loads((folder/"config.json").read_text())
tc=config["talker_config"]
assert config["tts_model_type"]=="custom_voice" and tc["spk_id"]=={"megumin":3000} and tc["spk_is_dialect"]=={"megumin":False}
assert (folder/"speech_tokenizer/config.json").is_file() and (folder/"model.safetensors").is_file()
checkpoint_zip=home/f"{out.name}_epoch-{selected}.zip"
with zipfile.ZipFile(checkpoint_zip,"w",zipfile.ZIP_STORED,allowZip64=True) as z:
    for f in sorted(folder.rglob("*")):
        if f.is_file():z.write(f,f.relative_to(folder))
print("已选 epoch",selected,checkpoint_zip)
from google.colab import files
files.download(str(checkpoint_zip))''')
archive=Path('../Megumin_Qwen3_Colab.zip')
# Keep the notebook external to the archive whose bytes it authenticates.
import sys
sha=hashlib.sha256(archive.read_bytes()).hexdigest()
if len(sys.argv)>1 and sys.argv[1]!=sha:
 raise ValueError("Wrong archive checksum")
Path("bundle.sha256").write_text(sha+"  "+str(archive)+"\n")
assert len(sha)==64 and int(sha,16)
doc={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3','name':'python3'},'accelerator':'GPU','colab':{'name':'Megumin_Qwen3_Colab.ipynb'}},'cells':cells}
dest=archive.with_suffix('.ipynb')
dest.write_text(json.dumps(doc,ensure_ascii=False,indent=1).replace('__SHA__',sha))
for c in json.loads(dest.read_text())['cells']:
 if c['cell_type']=='code':compile(''.join(c['source']),'colab','exec')
print('Notebook code compiled',dest)
