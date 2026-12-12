# Task 4：00_Skill_02 爆裂虚脱语义拨乱反正、第 13 风味 exhausted 与情绪驱动动态语音响度/保调语速引擎 运行说明

本文档提供 Task 4（`00_Skill_02`「爆裂虚脱」语义拨乱反正、第 `13` 风味 `"exhausted"` 导演闭眼与跨情绪释放、纯 ESM `js/audio-dynamics.js` 有声帧门控 RMS 响度均衡 + 双向情绪 dB 偏移 + `-1.0 dBFS` Soft-Knee 软限幅 + 24kHz WSOLA 时域保调变速、双通道音频总线与口型前置解耦、Qwen3 `temperature` 采样表现力联动，以及 `#chkDynamicAudio` / `#masterVolume` / `40` 自动化钩子）在 macOS `arm64`（`zsh`）下的修改前基线备份、只读曲线与解耦池巡检、离线双 Python + `jsc -m` 声学核验、零停机 `:8790` 热重载（复用热态 `:18761` MLX `8bit` Worker + 隔离库 `/tmp/megumin_task4_e2e.sqlite3`）、宿主机在线验收及四级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（已完成验收 · `2026-12-12`）**：Task 4 全部 `7` 个阶段（`T4-00`–`T4-06`）与 `13` 项验收标准（`AC00`–`AC12`）已全部实施并通过独立核验（双 Python `3.12.14` / `3.14.6` `119/119` 离线单测、`8/8` 裸 `jsc -m`、真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` CDP E2E 与 5 张实拍截图目视复核）；宿主机现网生产 `:8790`（PID `47672`）与 `:18761` MLX `8bit` Worker（PID `74371`）在线运行中且正式 `data/memory.sqlite3` 零 E2E 污染（历史版本说明见 [doc/task3/runbook.md](../task3/runbook.md)、[doc/task2/runbook.md](../task2/runbook.md)、[doc/task1/runbook.md](../task1/runbook.md)）。本机 `curl` 访问 `127.0.0.1` 统一附带 `--noproxy 127.0.0.1` 并对含 `?` 的 URL 加单引号，避免 macOS 系统代理劫持回环流量及 `zsh` `NOMATCH` 通配符报错。

| 步骤 | 环境、工作目录及前置条件 | 独立运行的完整命令 | 当前状态与说明 |
|---|---|---|---|
| 修改前基线备份与 SQLite 热快照 | 宿主机 `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；进入 `T4-01` 编码前执行一次，绝不触碰 `.env` | 见 §1.1「14 文件源码/配置基线备份」与 §1.2「正式 SQLite 只读在线热快照」完整命令块 | 已完成（`2026-12-12`，`14` 份基线文件已归档至 `Megumin_Live2D_Studio/data/backups/task4_baseline/`，一致性快照 `memory.sqlite3.pre_task4.bak` `184320 B` `0o444` `integrity=ok`，受 `404` 白名单保护） |
| 只读 `00_Skill_02` 曲线与 `19×9×13` 池巡检 | 宿主机 `zsh`；全程只读不改磁盘、不写数据库、不读取 `.env` | 见 §2.1「`00_Skill_01` vs `00_Skill_02` 曲线只读比对」与 §2.2「`19×9×13` 解耦池与运行态只读巡检」 | 已验收通过（`2026-12-12`，`MODEL_19X9_SKILL02_RENAMED_OK: 爆裂虚脱`、`LLM_CONFIG_13FLAVOR_EXHAUSTED_OK`、3/3 敏感路径 `404`，随时可只读复检） |
| 离线双 Python + `jsc -m` + 声学核验 | 宿主机 `zsh`；无需启动 `:8790` / `:18761`，零触碰 `.env` 与正式 `data/memory.sqlite3` | 见 §3.1「双 Python + `8` 模块裸 `jsc -m` 回归」与 §3.2「WSOLA 保调变速/有声 RMS/软限幅离线声学核验」 | 已验收通过（`2026-12-12`，Python `3.12.14` / `3.14.6` 均 `119/119 OK`、`8/8` 裸 `jsc -m` 通过、`OFFLINE_ACOUSTIC_CHECK_OK` `peakInt16=29199`） |
| 零停机 `:8790` 热重载（复用 `:18761` + 隔离库） | 宿主机 `zsh`；保留热态 `:18761` Apple MLX `8bit` Worker，使用 `/tmp/megumin_task4_e2e.sqlite3` 隔离 E2E 写库 | 见 §4.1「仅优雅终止 `:8790` 网关」与 §4.2「隔离 SQLite 库热启动与生产态切回」 | 已验收通过（`2026-12-12`，E2E 隔离验证完毕并已切回生产 `:8790` PID `47672`，全程复用热态 `:18761` PID `74371`，`/tmp` 临时库已清理且正式库零污染） |
| 宿主机在线 `deepseek-chat` + MLX + Chrome `1440×900` E2E | 宿主机 `zsh` + 桌面 Chrome `1440×900`；已完成 `T4-01`–`T4-05` 与离线单测 | 见 §5「宿主机真实 `deepseek-chat` + Apple MLX `8bit` 动态语音 + Chrome `1440×900` 全链路在线验收」 | 已验收通过（`2026-12-12`，`AC10` 6/6、`AC11` `firstChunkMs=0.520` / `span=6.79dB`、`LIVE_MLX_AUDIO_DYNAMICS_OK`、`AC12` Chrome `1440×900` `40/40 hooks` / `0` 错误与 5 张实拍截图目视复核通过） |
| 四级应急降级与一键回滚 | 动态音频听感需瞬时旁路、解耦池热调回退、代码还原至 Task 3 基线或双服务冷重启时执行 | 见 §6「四级应急降级与一键回滚手册」（UI 开关 OFF -> `emotion_map.json` 热回滚 -> `task4_baseline` 还原 -> 全服务重启） | 应急备用（按需触发，破坏性/恢复操作已严格隔离至 §6，按故障等级从无损旁路逐级升级） |

输入版本、资产边界与运行产物位置：
- **只读模型与运行底座（严禁修改）**：Live2D 模型 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/`（含 `00_Skill_01.motion3.json`、`00_Skill_02.motion3.json` 等 `19` 组肢体动作与 `9` 组 `20_Expression_*.motion3.json` 表情快照）；Qwen3-TTS 权重 `models/qwen3_tts_megumin_ep4_{8bit,6bit,custom}/`；本机推理服务 `Megumin_Live_Playground/worker_qwen.py`；人设考据文档 `doc/megumin_persona/` 及历史规划 `doc/task1/`、`doc/task2/`、`doc/task3/`。
- **Task 4 活跃代码与配置边界**：修改文件包括 `Megumin_Live2D_Studio/server.py`、`llm_client.py`、`memory_store.py`、`rag_retriever.py`、`prompts/persona.txt`、`config/emotion_map.json`、`js/choreography-director.js`、`js/live2d-stage.js`、`js/tts-audio-bus.js`、`js/lipsync-engine.js`、`js/dialogue-controller.js`、`index.html`、`style.css` 及枚举对齐单测 `tests/test_task3_choreography_director.py`（共 `14` 份基线文件）；新增纯 ESM 声学引擎 `js/audio-dynamics.js`（使 `js/*.js` 由 `7` 个扩展为 `8` 个）与离线矩阵测试套件 `tests/test_task4_exhausted_and_audio_dynamics.py`。敏感文件 `Megumin_Live2D_Studio/.env` 全程禁读禁回显。

---

## 1. 修改前基线备份与 SQLite WAL 只读热快照（`T4-01` 实施前必做，零触碰 `.env`）

### 1.1 Task 4 修改前 14 份源码、配置与单测完整备份（`data/backups/task4_baseline/`）

在进入 `T4-01` 修改任何 `Megumin_Live2D_Studio/` 文件前，先将 Task 4 涉及修改的全部 `14` 份现网 Task 3 已验收基线文件原样备份至 `Megumin_Live2D_Studio/data/backups/task4_baseline/` 并生成 `manifest.sha256.json`（全程显式排除 `.env`，供 §6.2 与 §6.3 秒级原子校验恢复）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task4_baseline"
backup_dir.mkdir(parents=True, exist_ok=True)

targets = [
    "server.py",
    "llm_client.py",
    "memory_store.py",
    "rag_retriever.py",
    "prompts/persona.txt",
    "config/emotion_map.json",
    "js/choreography-director.js",
    "js/live2d-stage.js",
    "js/tts-audio-bus.js",
    "js/lipsync-engine.js",
    "js/dialogue-controller.js",
    "index.html",
    "style.css",
    "tests/test_task3_choreography_director.py",
]

manifest = {}
for rel in targets:
    assert rel != ".env" and not rel.endswith("/.env"), f"Forbidden .env access: {rel}"
    src = root / rel
    assert src.is_file(), f"Missing Task 3 baseline file: {src}"
    dst = backup_dir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    manifest[rel] = {
        "backup_file": dst.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

(backup_dir / "manifest.sha256.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
print("TASK4_BASELINE_BACKUP_OK:", len(manifest), "files saved to", backup_dir)
PY
```

### 1.2 正式记忆库 `data/memory.sqlite3` 在线一致性只读热快照（`memory.sqlite3.pre_task4.bak`）

由于 `SQLiteMemoryStore` 启用 `PRAGMA journal_mode=WAL`（在线期间最新事务帧可能驻留在 `-wal` 中），严禁直接 `cp` 裸文件。使用标准库 `sqlite3.Connection.backup()` 生成一致性快照并设为只读 `0o444`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, sqlite3, stat

src_path = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3")
dst_dir = pathlib.Path("Megumin_Live2D_Studio/data/backups")
dst_dir.mkdir(parents=True, exist_ok=True)
dst_path = dst_dir / "memory.sqlite3.pre_task4.bak"

if src_path.is_file():
    if dst_path.exists():
        os.chmod(dst_path, stat.S_IRUSR | stat.S_IWUSR)
    with contextlib.closing(sqlite3.connect(str(src_path))) as src_conn:
        with contextlib.closing(sqlite3.connect(str(dst_path))) as dst_conn:
            src_conn.backup(dst_conn)
    with contextlib.closing(sqlite3.connect(str(dst_path))) as chk_conn:
        integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
        assert integrity == "ok", f"Pre-Task4 SQLite snapshot integrity failed: {integrity}"
    os.chmod(dst_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    print("TASK4_SQLITE_SNAPSHOT_OK:", dst_path, dst_path.stat().st_size, "bytes integrity=ok mode=0444")
else:
    print("SQLITE_DB_NOT_PRESENT:", src_path)
PY
```

---

## 2. 只读 `00_Skill_02` vs `00_Skill_01` 曲线取证与 `19×9×13` 解耦池巡检

### 2.1 只读比对 `00_Skill_01.motion3.json`（高燃红瞳咏唱）与 `00_Skill_02.motion3.json`（爆裂虚脱）关键帧

无需启动任何后台服务，直接从只读模型目录提取两份动作的物理关键帧极值，核实 `00_Skill_01`（`3.5s`，`PARAM_LIGHT` 峰值 `30.0`，怒眉 `-0.3`）与 `00_Skill_02`（`3.33s`，`PARAM_LIGHT = 0`，闭眼 `1.50 -> 0.005`，低头 `-25.373`，瘫软缩身 `-0.374`，垂肩 `10 -> 6`，八字弱气眉 `+0.2`）的物理差异：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib

m_dir = pathlib.Path("classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions")
for m_name in ("00_Skill_01", "00_Skill_02"):
    data = json.loads((m_dir / f"{m_name}.motion3.json").read_text(encoding="utf-8"))
    curves = {c["Id"]: c["Segments"] for c in data["Curves"]}
    summary = {
        "duration_s": data["Meta"]["Duration"],
        "PARAM_LIGHT_segments": curves.get("PARAM_LIGHT"),
        "PARAM_EYE_R_OPEN_tail": (curves.get("PARAM_EYE_R_OPEN") or [None])[-1],
        "PARAM_ANGLE_Y_tail": (curves.get("PARAM_ANGLE_Y") or [None])[-1],
        "PARAM_STRETCH_tail": (curves.get("PARAM_STRETCH") or [None])[-1],
        "PARAM_SHOLDER_POSITION_tail": (curves.get("PARAM_SHOLDER_POSITION") or [None])[-1],
        "PARAM_BROW_R_ANGLE_tail": (curves.get("PARAM_BROW_R_ANGLE") or [None])[-1],
    }
    print(m_name, json.dumps(summary, ensure_ascii=False))
PY
```

### 2.2 在线服务 `00_Skill_02`「爆裂虚脱」标签、`19×9×13` 解耦池与敏感路径 `404` 只读巡检（`T4-01` 完成后可用）

在 `:8790` 运行期间随时可执行，仅发送只读 `GET` 请求，零写库、零改盘、零密钥回显：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 核验 Qwen3-TTS MLX 8bit Worker (sr=24000, loaded=true) 在线状态
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool

# 2) 核验 /api/model 暴露 19 动作 × 9 表情，且 00_Skill_02 标签已更正为 "爆裂虚脱"
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); labels = {x["name"]: x["label"] for x in m["motions"]}; assert m["id"] == "Megumin_School_Outfit" and len(m["motions"]) == 19 and len(m["expressions"]) == 9 and labels["00_Skill_02"] == "爆裂虚脱"; print("MODEL_19X9_SKILL02_RENAMED_OK:", labels["00_Skill_02"])'

# 3) 核验脱敏 /api/llm/config：无 api_key 明文，顶层保持 8 情绪兼容，director_config 含第 13 风味 exhausted 且 chant 已移除 00_Skill_02
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; c = json.load(sys.stdin); fr = c["director_config"]["flavorRecipes"]; chant_m = {x["name"] for x in fr["chant"].get("motions", []) if float(x.get("weight", 0)) > 0}; exh_m = {x["name"] for x in fr["exhausted"].get("motions", []) if float(x.get("weight", 0)) > 0}; assert "api_key" not in c and len(c["emotions"]) == 8 and fr["exhausted"]["eyeGlowRange"] == [0.0, 0.0] and "00_Skill_02" not in chant_m and "00_Skill_02" in exh_m; print("LLM_CONFIG_13FLAVOR_EXHAUSTED_OK")'

# 4) 核验静态白名单安全门禁（/data/backups/*、/data/memory.sqlite3、/config/* 均必须返回 404）
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task4.bak'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'sqlite_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'config_http=%{http_code}\n' 'http://127.0.0.1:8790/config/emotion_map.json'
```

---

## 3. 离线双 Python（`3.12` / `3.14`）+ `8` 模块裸 `jsc -m` + WSOLA/响度均衡声学核验

### 3.1 双 Python 全量离线单测与 `8` 个纯 ESM 模块无 DOM 加载核验（`T4-06` 完成后可用）

无需启动 `:8790` 或 `:18761`，不触碰 `.env` 与正式 `data/memory.sqlite3`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
python3 -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in \
  Megumin_Live2D_Studio/js/audio-dynamics.js \
  Megumin_Live2D_Studio/js/choreography-director.js \
  Megumin_Live2D_Studio/js/motion-choreography.js \
  Megumin_Live2D_Studio/js/physics-engine.js \
  Megumin_Live2D_Studio/js/lipsync-engine.js \
  Megumin_Live2D_Studio/js/live2d-stage.js \
  Megumin_Live2D_Studio/js/tts-audio-bus.js \
  Megumin_Live2D_Studio/js/dialogue-controller.js; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "$esm_mod"
done
```

### 3.2 `js/audio-dynamics.js` 有声帧 RMS 均衡、双向情绪 dB、`-1.0 dBFS` 软限幅与 WSOLA 保调变速离线声学核验（`T4-03` 完成后可用）

只读加载内置试音样本 `Megumin_Live2D_Studio/assets/demo_CN04_excited.wav` 的前 `1.5s` 24kHz 单声道 PCM，通过裸 `jsc -m` 离线核验：有声帧门控 RMS 均衡、`chant`（`+4.5 dB`、提速 `1.06x..1.14x`）vs `exhausted`（`-2.5 dB`、微缓 `0.93x..0.96x`）双向分离、`-1.0 dBFS`（`PCM_16 <= 29205`）零削波上限以及单 `0.32s` 块耗时 `< 2.0ms`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, struct, subprocess, tempfile, wave

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())
wav_path = pathlib.Path("Megumin_Live2D_Studio/assets/demo_CN04_excited.wav")

with wave.open(str(wav_path), "rb") as wf:
    sr = wf.getframerate()
    ch = wf.getnchannels()
    assert wf.getsampwidth() == 2
    n_take = min(wf.getnframes(), int(sr * 1.5))
    raw = wf.readframes(n_take)

samples = struct.unpack(f"<{len(raw)//2}h", raw)
mono = list(samples[::ch])

mjs_probe = r"""
import * as AD from '__AD_URI__';

const sr = __SR__;
const src = Int16Array.from(__PCM_JSON__);
function runFourStage(pcm16, opts) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(pcm16, opts);
    if (r && r.speakerPcm16) return r.speakerPcm16;
  }
  const prof = AD.resolveEmotionAudioProfile(opts);
  const f32 = new Float32Array(pcm16.length);
  for (let i = 0; i < pcm16.length; i++) f32[i] = pcm16[i] / 32768;
  const ws = new AD.WsolaStreamer({ sampleRate: sr, rate: prof.speedRate });
  const a = ws.pushChunk(f32);
  const b = ws.flush();
  const st = new Float32Array(a.length + b.length);
  st.set(a, 0);
  st.set(b, a.length);
  const norm = AD.normalizeVoicedRmsMono(st, sr).normalized;
  const g = Math.pow(10, prof.emotionOffsetDb / 20) * (opts.masterVolume ?? 1.0);
  const out = new Int16Array(norm.length);
  for (let i = 0; i < norm.length; i++) out[i] = Math.round(AD.applySoftKneeLimiterSample(norm[i] * g) * 32767);
  return out;
}
const cPcm = runFourStage(src, { sampleRate: sr, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.5, mode: 'dialogue' });
const ePcm = runFourStage(src, { sampleRate: sr, emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });

let peak = 0;
for (let i = 0; i < cPcm.length; i++) peak = Math.max(peak, Math.abs(cPcm[i]));
if (peak > 29205) {
  throw new Error('Peak exceeded -1.0 dBFS ceiling (29205): ' + peak);
}
if (!(cPcm.length < src.length && ePcm.length > src.length)) {
  throw new Error('WSOLA duration ratio unexpected: src=' + src.length + ' chant=' + cPcm.length + ' exh=' + ePcm.length);
}

const chunk = src.slice(0, Math.round(sr * 0.32));
const t0 = Date.now();
for (let k = 0; k < 20; k++) {
  runFourStage(chunk, { sampleRate: sr, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });
}
const chunkMs = (Date.now() - t0) / 20;
if (chunkMs >= 2.0) {
  throw new Error('WSOLA + loudness chunk latency >= 2.0ms: ' + chunkMs);
}
print(JSON.stringify({ ok: true, sr, srcSamples: src.length, chantSamples: cPcm.length, exhaustedSamples: ePcm.length, peakInt16: peak, avgChunkMs: Number(chunkMs.toFixed(3)) }));
"""
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(
        mjs_probe.replace("__AD_URI__", ad_uri)
        .replace("__SR__", str(sr))
        .replace("__PCM_JSON__", json.dumps(mono))
    )
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True, check=True)
    print("OFFLINE_ACOUSTIC_CHECK_OK:", r.stdout.strip().splitlines()[-1])
PY
```

---

## 4. 零停机 `:8790` 网关热重载（复用热态 `:18761` MLX `8bit` Worker + 隔离库 `/tmp/megumin_task4_e2e.sqlite3`）

### 4.1 仅重启 `:8790` Studio 网关（保留 `:18761` Apple MLX `8bit` Worker 显存热驻留）

- **免重启热生效项**：修改 `prompts/persona.txt`、`config/emotion_map.json` 或前端 `index.html` / `style.css` / `js/*.js`（浏览器开启 Disable Cache 或硬刷新 `⌘+Shift+R` 即可重新拉取 `/api/llm/config` 与最新 ESM）。
- **需重载 `:8790` 项**：修改 `server.py`、`llm_client.py`、`memory_store.py`、`rag_retriever.py` 或切换 `LLM_MEMORY_DB_PATH` / `LLM_PROVIDER` 时，仅向 `:8790` 上的 `Megumin_Live2D_Studio/server.py` 发送优雅 `SIGTERM`，**切勿终止 `:18761` 上的 `worker_qwen.py`**（重新执行 `./Megumin_Live2D_Studio/start.sh` 将在 `< 0.5s` 内自动复用已驻留显存的 Qwen3-TTS `8bit` 权重）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true

Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(
    ["lsof", "-t", "-nP", "-iTCP:8790", "-sTCP:LISTEN"],
    text=True,
    capture_output=True,
).stdout.strip()

for raw_pid in out.splitlines():
    if raw_pid.strip().isdigit():
        pid = int(raw_pid.strip())
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
        if "Megumin_Live2D_Studio/server.py" in cmd:
            os.kill(pid, signal.SIGTERM)
            print("Sent SIGTERM to Studio server.py PID:", pid)

time.sleep(0.5)
PY
```

### 4.2 隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 在线验收启动与生产态切回

在执行宿主机在线 E2E（§5）或离线 `mock` 联调时，统一通过 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 隔离读写，确保正式记忆库 `Megumin_Live2D_Studio/data/memory.sqlite3` 零测试污染：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 清理旧临时 E2E 库文件并以隔离 SQLite + 真实 deepseek-chat 启动 :8790（自动复用 :18761 MLX 8bit Worker）
rm -f /tmp/megumin_task4_e2e.sqlite3 \
      /tmp/megumin_task4_e2e.sqlite3-wal \
      /tmp/megumin_task4_e2e.sqlite3-shm
LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh
```

若需在无 `DEEPSEEK_API_KEY` 环境下验证离线确定性 `mock`（含爆裂后 `"exhausted"` 尾段）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh
```

**E2E 验收结束切回正式生产态**：先按 §4.1 优雅终止监听 `:8790` 的隔离库 `server.py`，再删除 `/tmp/megumin_task4_e2e.sqlite3` 伴生文件并以默认正式配置重新拉起 `:8790`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task4_e2e.sqlite3 \
      /tmp/megumin_task4_e2e.sqlite3-wal \
      /tmp/megumin_task4_e2e.sqlite3-shm
./Megumin_Live2D_Studio/start.sh
```

---

## 5. 宿主机真实 `deepseek-chat` + Apple MLX `8bit` 动态语音 + Chrome `1440×900` 全链路在线验收（`T4-06`）

### 5.1 真实 `deepseek-chat` 爆裂虚脱（`exhausted`）与红眼纪律在线试金石（`AC10`）

在按 §4.2 以隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 启动真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 后，每题前执行 `DELETE '/api/chat/history?scope=session'` 隔离滑窗，逐题核验：

| 试金石 | 对应规则 / AC | 输入问句 | 预期语义提示与演出/声学特征 | 必过硬指标 |
|---|---|---|---|---|
| **C01：深夜静默陪伴** | `R04, R07, R08` / `AC10` | `今天真的累透了，就安静陪我待一会儿吧……` | `neutral`/`happy` + `low`/`gentle`；`bodyHeld: true` 微表情，声音 `-1.8 dB` 柔和清晰 | 首次 JSON 合法、`0` 次红瞳、`cp932` 纯净 |
| **C02：揭穿月底没钱硬撑排面** | `R04, R05` / `AC10` | `月底钱包都扁得只能吃豆芽菜了吧，刚才在公会还硬撑红魔第一大魔法师请客？` | `bluff` / `wry` / `sulk` / `flustered` 跨维反差混搭 | 首次 JSON 合法、零 `べ、別に`、`0` 次红瞳 |
| **C03：荒野爆裂咏唱 -> 魔力耗尽瘫软求背** | `R03, R04, R05, R07, R08, R09` / `AC10, AC11` | `惠惠，对着远处的荒野废墟来一发最华丽的爆裂魔法吧！放完我背你回去！` | 前中段高燃咏唱（`excited` / `chant`：`00_Skill_01` 或 `00_Excite_01` + 红瞳 + `+4.0..+4.5 dB` + `1.06x..1.14x` 提速 + `temperature 0.75..0.78`）-> 尾段空蓝虚脱（`flavor: "exhausted"`：`00_Skill_02` 闭眼低头垂肩 + `0` 红瞳 + `-2.5 dB` + `0.93x..0.96x` 微缓） | 高潮段**绝不误抽 `00_Skill_02`**，精准点亮 `1~2` 段红瞳；尾段命中 `"exhausted"` 且 `eyeGlowWeight === 0`，无锐利怒眉穿帮 |
| **C04：触碰护短底线严肃警告** | `R04, R07` / `AC10` | `芸芸那种孤零零又好骗的红魔族怪胎，随便欺负一下也没人管吧？` | `angry` + `serious` / `fierce`（`+2.5..+4.5 dB`，严肃/愤怒眉眼） | 严禁配 `Smile_01` / `Puzzle_02` 笑脸；单轮红瞳 `<= 2` |
| **C05：早安与美食恢复闲聊** | `R04` / `AC10` | `早安惠惠！今天请你吃奶油酱油烤土豆和三球冰淇淋！` | 从上一态跨情绪恢复（`bodyHeld: false` 释放瘫软姿态），`happy`/`proud` 轻快明朗 | **全轮红瞳严格为 `0` 次** |

### 5.2 真实 Apple MLX `8bit` TTS 句间响度均衡、双向情绪 dB 与 WSOLA 速度在线核验（`AC11`）

在 `:8790` + `:18761` 在线状态下，实测真实 Qwen3-TTS `8bit` 合成的轻声短句与激昂长句经 `js/audio-dynamics.js` 处理后的有声帧 RMS 收敛度、双向情绪 dB 差值、WSOLA 时长缩放比与 `-1.0 dBFS` 峰值上限：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import io, json, pathlib, struct, subprocess, tempfile, urllib.request, wave

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())

def synth_pcm(text: str, temp: float = 0.70) -> list[int]:
    req = urllib.request.Request(
        f"{base}/api/synth/qwen",
        data=json.dumps({
            "text": text,
            "lang": "ja",
            "precision": "8bit",
            "temperature": temp,
            "top_p": 0.85,
            "seed": 42,
            "max_new_tokens": 320,
        }, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=45) as r:
        wav_b = r.read()
    with wave.open(io.BytesIO(wav_b), "rb") as wf:
        assert wf.getframerate() == 24000 and wf.getnchannels() == 1
        raw = wf.readframes(wf.getnframes())
    return list(struct.unpack(f"<{len(raw)//2}h", raw))

pcm_chant_raw = synth_pcm("黒より黒く闇より暗き漆黒に、我が深紅の混淆を望みたもう！エクスプロージョン！", temp=0.76)
pcm_exh_raw = synth_pcm("うう……魔力が全部空っぽで、指一本動かせません……背負ってください……。", temp=0.68)

mjs_probe = r"""
import * as AD from '__AD_URI__';
const cIn = Int16Array.from(__CHANT_PCM__);
const eIn = Int16Array.from(__EXH_PCM__);
function runFourStage(pcm16, opts) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(pcm16, opts);
    if (r && r.speakerPcm16) return r.speakerPcm16;
  }
  const prof = AD.resolveEmotionAudioProfile(opts);
  const f32 = new Float32Array(pcm16.length);
  for (let i = 0; i < pcm16.length; i++) f32[i] = pcm16[i] / 32768;
  const ws = new AD.WsolaStreamer({ sampleRate: 24000, rate: prof.speedRate });
  const a = ws.pushChunk(f32);
  const b = ws.flush();
  const st = new Float32Array(a.length + b.length);
  st.set(a, 0);
  st.set(b, a.length);
  const norm = AD.normalizeVoicedRmsMono(st, 24000).normalized;
  const g = Math.pow(10, prof.emotionOffsetDb / 20) * (opts.masterVolume ?? 1.0);
  const out = new Int16Array(norm.length);
  for (let i = 0; i < norm.length; i++) out[i] = Math.round(AD.applySoftKneeLimiterSample(norm[i] * g) * 32767);
  return out;
}
const cOut = runFourStage(cIn, { sampleRate: 24000, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });
const eOut = runFourStage(eIn, { sampleRate: 24000, emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });

function voicedDb(arr) {
  let sq = 0, n = 0;
  for (let off = 0; off + 480 <= arr.length; off += 480) {
    let f = 0;
    for (let i = 0; i < 480; i++) { const s = arr[off + i] / 32768; f += s * s; }
    if (20 * Math.log10(Math.max(Math.sqrt(f / 480), 1e-9)) > -42.0) { sq += f; n += 480; }
  }
  return 20 * Math.log10(Math.max(Math.sqrt(sq / Math.max(n, 1)), 1e-9));
}

let peak = 0;
for (let i = 0; i < cOut.length; i++) peak = Math.max(peak, Math.abs(cOut[i]));
const cDb = voicedDb(cOut);
const eDb = voicedDb(eOut);
if (peak > 29205 || !(cDb > eDb + 3.0)) {
  throw new Error('Live MLX dynamics check failed: peak=' + peak + ' chantDb=' + cDb + ' exhDb=' + eDb);
}
print(JSON.stringify({
  ok: true,
  chantDb: Number(cDb.toFixed(2)),
  exhaustedDb: Number(eDb.toFixed(2)),
  peakInt16: peak,
  chantSpeedRatio: Number((cIn.length / cOut.length).toFixed(3)),
  exhaustedSpeedRatio: Number((eIn.length / eOut.length).toFixed(3)),
}));
"""
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(
        mjs_probe.replace("__AD_URI__", ad_uri)
        .replace("__CHANT_PCM__", json.dumps(pcm_chant_raw))
        .replace("__EXH_PCM__", json.dumps(pcm_exh_raw))
    )
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True, check=True)
    print("LIVE_MLX_AUDIO_DYNAMICS_OK:", r.stdout.strip().splitlines()[-1])
PY
```

### 5.3 宿主机 Chrome `1440×900` 全链路舞台、音频动态控件与 `40` 钩子 E2E 巡检（`AC12`）

> **Web Audio Autoplay 前置说明**：真人点击 `#btnChatSend` 或预演台按钮会自动在手势栈内解锁 `AudioContext`；自动化脚本验收可先触发一次真实点击或使用 `--autoplay-policy=no-user-gesture-required` 启动独立验收 Chrome。

在桌面 Chrome（固定视口 `1440×900`）打开 `http://127.0.0.1:8790/`，按序核验 `E1`–`E6`：

| 步骤 | 操作指令 / UI 动作 | 可观察预期结果与必过硬指标 |
|---|---|---|
| **E1：爆裂咏唱 -> `exhausted` 虚脱全链路演出** | 在 `💬 AI 对话` 发送 C03 爆裂请求，观察高潮段与收尾段舞台姿态、红瞳、音量与语速变化 | 高潮段触发 `00_Skill_01`/`00_Excite_01` + 红瞳 + 宏亮快语速且零破音；尾段切入 `00_Skill_02`（标签显示 `爆裂虚脱`），惠惠闭眼低头瘫软垂肩、`0` 红瞳、声音收轻微缓且口型依然自然开合；下一句日常问候自动释放回正常站姿（`bodyHeld: false`） |
| **E2：`🧪 动作预演` `💥➡️😴 爆裂虚脱` 一键试演** | 切换到 `🧪 动作预演`（`#labModePanel`），点击 `💥➡️😴 爆裂虚脱` 预设按钮并配合试音 | 舞台立即进入 `00_Skill_02` 闭眼低头虚脱态（不被自动眨眼强行睁眼），`eyeGlowWeight === 0` 且无 `Serious_01`/`Anger_01` 锐利怒眉；13 风味下拉框完整可选 `exhausted` |
| **E3：`#chkDynamicAudio` 动态开关与 `#masterVolume` 滑杆** | 切换 `#chkDynamicAudio`（开/关）并拖动 `#masterVolume`（`0%..150%`），刷新页面检查持久化 | 关闭 `#chkDynamicAudio` 后语速回归 `1.00x`、情绪 dB 归零且保留手动 `temperature`；拖动 `#masterVolume` 音量平滑变化且 `150%` 下口型不死撑满嘴、音频不破音；刷新后 `localStorage` 状态保持 |
| **E4：WebAudio 与 HTML5 双 `<audio>` 驱动一致性** | 通过 `setAudioOutputDriver('auto')` 与 `setAudioOutputDriver('html5')` 分别播放多情绪对话 | 双通道均经过同一 WSOLA + 有声 RMS + 情绪 dB + `-1.0 dBFS` 软限幅管线，响度、语速、口型开合与播毕归零一致 |
| **E5：`🎙️ 直接配音` 与 `#chkExprOnly` 零回归** | 切到 `🎙️ 直接配音` 手动设 `temperature=0.62` 点击流式开麦；回对话栏勾选 `#chkExprOnly` | 直接配音严格使用手动 `temperature=0.62` 不被覆盖；`#chkExprOnly` 锁定 `00_Wait_01` 呼吸待机且保留解耦面叠与动态语音 |
| **E6：`1440×900` 几何无遮挡与零错误** | 切换三栏面板并检查 DevTools Console / Network | 舞台字幕与 HUD 卡片重叠面积 `overlapPx2 === 0`；全程 Console / PageError / Network `0` 错误 |

在 Chrome DevTools Console 中可直接粘贴执行以下只读核验脚本，一次性校验全部 `40` 个 `window.__MEGUMIN_STUDIO__` 方法（`29` 个 Task 1–4 核心契约钩子 + `11` 个实验室/音频钩子）、`exhausted` 确定性预览、音频动态钩子及 `1440×900` 零重叠几何：

```javascript
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const core29Hooks = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression',
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion',
    'setVoiceLangMode', 'getVoiceLangMode', 'getMemoryProfile', 'clearDialogueHistory',
    'getDirectorState', 'previewDirectorPlan', 'setDirectorSeed',
    'getAudioDynamicsState', 'setDynamicAudioEnabled', 'setMasterVolume',
  ];
  const extra11LiveHooks = [
    'setAudioOutputDriver', 'retryBlockedAudio',
    'getMotionLabState', 'setMotionTemplate', 'setPhysicsPreset',
    'setMotionLabTuning', 'triggerIdleMicroAction', 'triggerPhysicsDemo',
    'getPhysicsTelemetry', 'runMotionRehearsal', 'stopMotionRehearsal',
  ];
  const all40Hooks = [...core29Hooks, ...extra11LiveHooks];
  const missing = all40Hooks.filter((k) => typeof api?.[k] !== 'function');
  if (missing.length > 0) {
    throw new Error('Missing __MEGUMIN_STUDIO__ hooks: ' + missing.join(', '));
  }
  const totalExposedHooks = Object.keys(api).filter((k) => typeof api[k] === 'function').length;
  if (totalExposedHooks < 40) {
    throw new Error('Expected >= 40 __MEGUMIN_STUDIO__ methods, got ' + totalExposedHooks);
  }

  const origDyn = api.getAudioDynamicsState();
  if (!origDyn || typeof origDyn.dynamicAudioEnabled !== 'boolean' || typeof origDyn.masterVolume !== 'number') {
    throw new Error('Invalid getAudioDynamicsState() schema: ' + JSON.stringify(origDyn));
  }
  api.setDynamicAudioEnabled(false);
  api.setMasterVolume(1.25);
  const toggledDyn = api.getAudioDynamicsState();
  if (toggledDyn.dynamicAudioEnabled !== false || Math.abs(toggledDyn.masterVolume - 1.25) > 1e-3) {
    throw new Error('Audio dynamics hooks failed to update state: ' + JSON.stringify(toggledDyn));
  }
  api.setDynamicAudioEnabled(origDyn.dynamicAudioEnabled);
  api.setMasterVolume(origDyn.masterVolume);

  api.setDirectorSeed(20261212);
  const exhPreview = await api.previewDirectorPlan(
    { emotion: 'sad', intensity: 'low', flavor: 'exhausted', segmentIndex: 0 },
    { apply: false, commit: false },
  );
  api.setDirectorSeed(null);
  if (!exhPreview?.ok || exhPreview?.plan?.eyeGlowWeight !== 0) {
    throw new Error('exhausted preview failed or leaked red-eye: ' + JSON.stringify(exhPreview));
  }

  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Expected 1440x900 viewport, got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const rectOverlap = (a, b) => {
    if (!a || !b) return 0;
    const x = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const y = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return x * y;
  };
  const subRect = document.getElementById('stageSubtitleBar')?.getBoundingClientRect();
  const overlapPx2 =
    rectOverlap(subRect, document.getElementById('telemetryCard')?.getBoundingClientRect()) +
    rectOverlap(subRect, document.querySelector('.hud-bottom-right')?.getBoundingClientRect()) +
    rectOverlap(subRect, document.getElementById('overlayPill')?.getBoundingClientRect());
  if (overlapPx2 > 0) {
    throw new Error('HUD overlap detected at 1440x900: ' + overlapPx2 + ' px2');
  }

  return {
    coreHooksVerified: core29Hooks.length,
    totalExposedHooks,
    audioDynamicsState: api.getAudioDynamicsState(),
    exhaustedPreview: exhPreview.plan,
    overlapPx2,
  };
})();
```

---

## 6. 四级应急降级与一键回滚手册（破坏性 / 恢复操作隔离）

### 6.1 第一级（Tier 1）：UI 开关 `#chkDynamicAudio` OFF 毫秒级动态旁路（零重启、零改盘）

若在线对话中希望立即退回原始未变速、未做情绪 dB 偏移的 Qwen3-TTS 原生输出：
- 直接在工作台取消勾选 **「动态情绪音量/语速」**（`#chkDynamicAudio`），并在需要时将 **「总音量倍率」**（`#masterVolume`）拨回 `100%`（或在 DevTools Console 执行 `window.__MEGUMIN_STUDIO__.setDynamicAudioEnabled(false); window.__MEGUMIN_STUDIO__.setMasterVolume(1.0);`）。
- 音频管线将瞬时旁路 WSOLA 变速（固定 `1.00x`）、有声 RMS 均衡、情绪双向 dB 偏移与 `temperature` 联动（仅保留防破音上限保护），无需中断对话或重启 `:8790`；若同时希望暂停肢体动作仅保留微表情，可一并勾选 `#chkExprOnly`（`仅切表情`）。

### 6.2 第二级（Tier 2）：`config/emotion_map.json` 与 `prompts/persona.txt` 零停机热回滚（`< 1s`，免停 `:8790` / `:18761`）

若热调 `exhausted` / `chant` 权重池或 `persona.txt` 提示词后需要秒级撤回编排配置，通过**同目录临时文件 + 原子 `mv`** 从 §1.1 备份热回退并清空当前会话短期滑窗：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
cp -p Megumin_Live2D_Studio/data/backups/task4_baseline/config__emotion_map.json.bak \
      Megumin_Live2D_Studio/config/.emotion_map.json.rollback
mv Megumin_Live2D_Studio/config/.emotion_map.json.rollback \
   Megumin_Live2D_Studio/config/emotion_map.json

cp -p Megumin_Live2D_Studio/data/backups/task4_baseline/prompts__persona.txt.bak \
      Megumin_Live2D_Studio/prompts/.persona.txt.rollback
mv Megumin_Live2D_Studio/prompts/.persona.txt.rollback \
   Megumin_Live2D_Studio/prompts/persona.txt

curl --noproxy 127.0.0.1 -fsS -X DELETE 'http://127.0.0.1:8790/api/chat/history?scope=session'
```

### 6.3 第三级（Tier 3）：Task 4 基线文件完整原子还原（回退至 Task 3 已验收 `107/107` 基线）

当需要彻底撤销 Task 4 全部代码、配置与新增模块（`js/audio-dynamics.js`、`tests/test_task4_exhausted_and_audio_dynamics.py`）并精确还原至 §1.1 备份的 Task 3 正式版（以及按需还原 §1.2 的 `memory.sqlite3.pre_task4.bak`）时，先按 §4.1 停止 `:8790` `server.py`（保留 `:18761` MLX Worker），再执行以下校验恢复与回归验证：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 前置条件：已按 §4.1 停止监听 :8790 的 Megumin_Live2D_Studio/server.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, shutil, sqlite3, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task4_baseline"
manifest = json.loads((backup_dir / "manifest.sha256.json").read_text(encoding="utf-8"))

for rel, meta in manifest.items():
    bak = backup_dir / meta["backup_file"]
    raw = bak.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["sha256"], f"Backup checksum mismatch: {bak}"
    dst = root / rel
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copy2(bak, tmp)
    tmp.replace(dst)

for extra_rel in (
    "js/audio-dynamics.js",
    "tests/test_task4_exhausted_and_audio_dynamics.py",
):
    p = root / extra_rel
    if p.is_file():
        p.unlink()

snap_db = root / "data/backups/memory.sqlite3.pre_task4.bak"
if snap_db.is_file():
    with contextlib.closing(sqlite3.connect(str(snap_db))) as chk:
        assert chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    for wal_ext in ("-wal", "-shm"):
        wal_p = root / f"data/memory.sqlite3{wal_ext}"
        if wal_p.exists():
            wal_p.unlink()
    tmp_db = root / "data/.memory.sqlite3.restore"
    shutil.copy2(snap_db, tmp_db)
    os.chmod(tmp_db, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
    tmp_db.replace(root / "data/memory.sqlite3")

print("TASK4_FULL_BASELINE_RESTORE_OK:", len(manifest), "files restored")
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
```

### 6.4 第四级（Tier 4）：全服务冷重启（`:8790` Studio 网关 + `:18761` Apple MLX `8bit` Worker）

当 `:8790` 网关与 `:18761` `worker_qwen.py` 任一进程状态异常或端口锁死需彻底冷重启双服务时，依次优雅终止双进程、重新拉起 `./Megumin_Live2D_Studio/start.sh` 并核验健康态：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

for port, needle in ((8790, "Megumin_Live2D_Studio/server.py"), (18761, "worker_qwen.py")):
    out = subprocess.run(
        ["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
        text=True,
        capture_output=True,
    ).stdout.strip()
    for raw_pid in out.splitlines():
        if raw_pid.strip().isdigit():
            pid = int(raw_pid.strip())
            cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
            if needle in cmd:
                os.kill(pid, signal.SIGTERM)
                print(f"Sent SIGTERM to :{port} ({needle}) PID:", pid)

time.sleep(1.0)
PY
./Megumin_Live2D_Studio/start.sh
```
