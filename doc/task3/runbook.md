# Task 3：惠惠 Live2D 表情与肢体动作解耦、强度分级与动态演出导演引擎 运行说明

本文档提供 Task 3（轻量语义提示 `intensity` + `flavor` 向后兼容扩展、19 动作 × 9 表情全资产解耦池、纯 ESM `ChoreographyDirector` 加权抽签与 `N=3` 防复读、多段 `Body-Hold & Face-First` 锁身换脸节流、精细化分级红瞳 `20_Expression_Eye_01` 与 `PARAM_LIGHT` 安全夹逼、`00_Anger_02` 离散网格冲突保护、舞台实时解耦遥测及 `🧪 动作预演` 混搭试演台）在 macOS `arm64`（`zsh`）下的修改前基线备份、服务热重载（复用 `:18761` MLX Worker）、离线 `mock` 与在线 `deepseek-chat` 双模式隔离、宿主机 Chrome `1440×900` 全链路在线验收及分级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（Task 3 已全量实施、完成 Task A 回炉加固与 Task B ~0.2s 低延迟流式 TTS 优化并通过独立对抗审计 `0/0/0` 及宿主机在线验收 · `2026-12-12`）**：Task 3 全部 `7` 个阶段（`T3-00`–`T3-06`）与 `13` 项验收标准（`AC00`–`AC12`）均已完成编码实施、独立对抗审计清零（`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）、双 Python `107/107` 离线单测及宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路验收，现网 `:8790`（PID `16179`）与 `:18761`（PID `74371`）已在线运行最新 Task 3 正式版（前端默认 `megumin_audio_driver_v2` `'auto'` 极速流式 + `0.32s` 首块 + `65ms` 冻结时钟看门狗热切双 `<audio>` 微 WAV 乒乓接力 + `server.py` `TCP_NODELAY`/断流即时释锁；Task 2 历史运行说明见 [doc/task2/runbook.md](../task2/runbook.md)，Task 1 历史基线运行说明见 [doc/task1/runbook.md](../task1/runbook.md)）。本机 `curl` 访问 `127.0.0.1` 统一附带 `--noproxy 127.0.0.1` 并对含 `?` 的 URL 加单引号，避免 macOS 系统代理劫持回环流量及 `zsh` `NOMATCH` 通配符报错。

| 步骤 | 环境、工作目录及前置条件 | 独立运行的完整命令 | 当前状态与说明 |
|---|---|---|---|
| 修改前基线与 SQLite 热备 | 宿主机 `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；在进入 `T3-01` 编码修改前执行一次 | 见 §1.1「9 文件源码/配置基线备份」与 §1.2「正式 SQLite 在线热快照」完整命令块 | **已实测通过（`2026-12-12`）**（Phase 0 已落盘 `Megumin_Live2D_Studio/data/backups/task3_baseline/` 9 份 `.bak` + `manifest.sha256.json` 及 `memory.sqlite3.pre_task3.bak` `184320 B` `0o444` `integrity=ok`，受 `server.py` `404` 白名单保护） |
| 网关热重载（复用 `:18761`） | 宿主机 `zsh`；已完成后端或静态资源修改，需切换环境变量或刷新服务进程且不重加载 MLX 显存 | 见 §2.1「仅重启 `:8790` 网关（保留热态 `:18761` MLX Worker）」完整命令块 | **已实测通过（`2026-12-12`）**（宿主机 E2E 隔离库切换与切回生产 `:8790` PID `16179` 全程复用热态 `:18761` MLX `8bit` Worker PID `74371` 未中断） |
| 离线 Mock 解耦演出复现 | 宿主机 `zsh`（具备 Apple Metal GPU 访问权限）；无需 `DEEPSEEK_API_KEY`，使用独立测试库验证解耦编排 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=data/mock_memory.sqlite3 ./Megumin_Live2D_Studio/start.sh` | **已实测通过（`2026-12-12`）**（`AC03`/`AC10` 双 Python `107/107` 离线单测与隔离 HTTP 桩全绿，覆盖 13 路确定性 Mock 分支、多强度/多风味跨系混搭与低延迟流式音频链路，零触碰正式库） |
| 正式在线运行 | 宿主机 `zsh`；`Megumin_Live2D_Studio/.env`（权限 `0o600`）已配置有效 `DEEPSEEK_API_KEY` | `cd /Users/aqua_night/codex_project/Megumin_Live2D && ./Megumin_Live2D_Studio/start.sh` | **已实测通过（`2026-12-12`）**（宿主机 `:8790` PID `16179` 已以真实 `deepseek-chat` + `L2` 轻 RAG + `L1` SQLite WAL + 前端演出导演引擎 + 低延迟流式 TTS 正式在线运行） |
| 只读运行态与全资产巡检 | 宿主机 `zsh`；Studio 已在 `127.0.0.1:8790` 运行；仅发只读 `GET` 请求，零写库零改盘 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo "" && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' && echo "" && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | python3 -c 'import json, sys; m = json.load(sys.stdin); assert m["id"] == "Megumin_School_Outfit" and len(m["motions"]) == 19 and len(m["expressions"]) == 9; print("MODEL_19X9_OK")' && curl --noproxy 127.0.0.1 -sS -o /dev/null -w '%{http_code}\n' 'http://127.0.0.1:8790/data/memory.sqlite3' | python3 -c 'import sys; assert sys.stdin.read().strip() == "404"; print("DATA_404_OK")'` | **已实测通过（`2026-12-12`）**（`AC12` 实测确认 `8bit` Worker `loaded=True, sr=24000`、脱敏配置 `8` 情绪 + `director_config` 零明文、`19` 动作 × `9` 表情元数据与敏感路径 `404` 门禁） |
| 宿主机 Chrome `1440×900` 全链路验收 | 宿主机 `zsh` + 桌面 Chrome `1440×900`；已完成 `T3-01`–`T3-05` 全部开发与离线单测 | 见 §4「宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线验收」 | **已实测通过（`2026-12-12`）**（`AC11` 5/5 真实 `deepseek-chat` 试金石首过 `100%`；`AC09`/`AC12` Chrome `1440×900` `37/37 hooks`、`anger02EyeClean: true`、`peakParamLight: 29.981`、`auto` 稳态 `263.9ms / 242.6ms`、`html5` 双 `<audio>` 接力 `218.1ms`、说话中与预演台 `#chkExprOnly` 实时 ON/OFF 切换、`overlapArea: 0`、0 控制台/网络错误及全部实拍截图目视复核通过） |
| 分级应急降级与一键回滚 | 演出动作幅度过大、红眼策略异常、配置热更失误或需撤回全部 Task 3 改动时执行 | 见 §5「分级应急降级与一键回滚手册」四级隔离命令块 | **应急备选（Level 0 `#chkExprOnly` 已于 `2026-12-12` 经 `AC08`/`AC09`/`AC12` 实测验证；Level 1–3 破坏性回滚命令块经静态语法与备份 SHA-256 校验就绪，仅故障应急时按需执行）** |

输入版本、资产边界与运行产物位置：
- **只读模型与运行底座（严禁修改）**：Live2D 模型 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/`（含 `19` 组 `00_*.motion3.json` 肢体循环动作与 `9` 组 `20_Expression_*.motion3.json` 表情参数快照）；Qwen3-TTS 权重 `models/qwen3_tts_megumin_ep4_{8bit,6bit,custom}/`；本机推理进程 `Megumin_Live_Playground/worker_qwen.py`；原著情绪与演出考据规范 [03_emotion_triggers_and_choreography.md](../megumin_persona/03_emotion_triggers_and_choreography.md)。
- **Task 3 活跃代码与配置边界**：后端配置与提示词 `Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/prompts/persona.txt`（逐请求动态读取，免重启生效）；纯标准库模块 `llm_client.py`、`memory_store.py`、`rag_retriever.py`；前端无构建纯 ESM 模块 `js/choreography-director.js`（Task 3 新增）、`js/live2d-stage.js`、`js/dialogue-controller.js` 及 `index.html`、`style.css`；离线矩阵单测 `tests/test_task3_choreography_director.py`（Task 3 新增）；备份快照统一存放于 `Megumin_Live2D_Studio/data/backups/`（受 `server.py` 静态白名单保护返回 HTTP `404`）。

---

## 1. 修改前基线备份与 SQLite WAL 在线热快照（`T3-01` 实施前必做）

### 1.1 Task 3 修改前 9 份源码与配置完整备份（`data/backups/task3_baseline/`）

在进入 `T3-01` 修改任何 `Megumin_Live2D_Studio/` 文件前，先将 Task 3 计划增量修改的全部 `9` 份现网已验收文件原样备份至 `Megumin_Live2D_Studio/data/backups/task3_baseline/` 并写入 SHA-256 校验清单（供 §5.2 与 §5.4 随时秒级原子恢复）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task3_baseline"
backup_dir.mkdir(parents=True, exist_ok=True)

targets = [
    "prompts/persona.txt",
    "config/emotion_map.json",
    "llm_client.py",
    "memory_store.py",
    "rag_retriever.py",
    "js/live2d-stage.js",
    "js/dialogue-controller.js",
    "index.html",
    "style.css",
]

manifest = {}
for rel in targets:
    src = root / rel
    assert src.is_file(), f"Missing Task 2 baseline file: {src}"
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
print("TASK3_BASELINE_BACKUP_OK:", len(manifest), "files saved to", backup_dir)
PY
```

### 1.2 正式记忆库 `data/memory.sqlite3` 修改前在线一致性热快照

由于 `SQLiteMemoryStore` 启用 `PRAGMA journal_mode=WAL`（运行期间最新提交事务位于 `-wal` 伴生文件中），严禁直接用 `cp` 裸拷 `memory.sqlite3`。请通过标准库 `sqlite3.Connection.backup()` 配合 `contextlib.closing()` 生成只读保护（`0o444`）的一致性快照 `memory.sqlite3.pre_task3.bak`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, sqlite3, stat

src_path = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3")
dst_dir = pathlib.Path("Megumin_Live2D_Studio/data/backups")
dst_dir.mkdir(parents=True, exist_ok=True)
dst_path = dst_dir / "memory.sqlite3.pre_task3.bak"

if src_path.is_file():
    if dst_path.exists():
        os.chmod(dst_path, stat.S_IRUSR | stat.S_IWUSR)
    with contextlib.closing(sqlite3.connect(str(src_path))) as src_conn:
        with contextlib.closing(sqlite3.connect(str(dst_path))) as dst_conn:
            src_conn.backup(dst_conn)
    with contextlib.closing(sqlite3.connect(str(dst_path))) as chk_conn:
        integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
        assert integrity == "ok", f"Pre-Task3 SQLite snapshot integrity failed: {integrity}"
    os.chmod(dst_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    print("TASK3_SQLITE_SNAPSHOT_OK:", dst_path, dst_path.stat().st_size, "bytes integrity=ok mode=0444")
else:
    print("SQLITE_DB_NOT_PRESENT:", src_path)
PY
```

---

## 2. 服务热重载（复用 `:18761`）与离线 `mock` / 在线 `deepseek-chat` 模式隔离

### 2.1 仅重启 `:8790` Studio 网关（保留 `:18761` MLX `8bit` Worker 显存热驻留）

- **免重启热生效项**：修改 `prompts/persona.txt` 或后端按请求读取的 `config/llm_config.json` / `config/emotion_map.json`（前端刷新页面重新拉取 `/api/llm/config` 即可加载最新 `emotion_map.json` 与前端 ESM 模块，浏览器调试开启 Disable Cache 或硬刷新 `⌘+Shift+R`）。
- **需重载 `:8790` 项**：修改 `llm_client.py`、`memory_store.py`、`rag_retriever.py` 或切换进程级环境变量（如 `LLM_PROVIDER=mock` 与正式在线模式切换）时，仅需优雅终止监听 `:8790` 的 `server.py`，**无需停止 `:18761` 上的 `worker_qwen.py`**，随后执行 `./Megumin_Live2D_Studio/start.sh` 将在 `< 0.5s` 内自动复用已驻留显存的 Qwen3-TTS `8bit` 模型：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 只读确认 :8790 网关与 :18761 MLX Worker 当前监听状态
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true

# 2) 仅向监听 :8790 的 Megumin_Live2D_Studio/server.py 发送优雅 SIGTERM（保留 :18761 Worker）
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(
    ["lsof", "-t", "-nP", "-iTCP:8790", "-sTCP:LISTEN"],
    text=True,
    capture_output=True,
).stdout.strip()

pids = [int(x) for x in out.splitlines() if x.strip().isdigit()]
for pid in pids:
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "Megumin_Live2D_Studio/server.py" in cmd:
        os.kill(pid, signal.SIGTERM)
        print("Sent SIGTERM to Studio server.py PID:", pid)

time.sleep(0.5)
PY
```

### 2.2 离线 `mock` 解耦演出与跨系混搭复现模式（免 API Key + 独立临时库）

使用独立 `data/mock_memory.sqlite3` 隔离测试对话，避免离线调试写入正式记忆库 `data/memory.sqlite3`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 终端 A：以离线 mock 提供方 + 独立测试 SQLite 库启动（自动复用 :18761 MLX Worker）
LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=data/mock_memory.sqlite3 ./Megumin_Live2D_Studio/start.sh
```

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 终端 B：验证离线 mock 产出的多强度/多风味（intensity + flavor）与零日常红眼纪律
# 1) 平静陪伴分支（连续单情绪柔和分段，预期前端导演触发 Body-Hold 锁身换脸与轻中权重面叠）
curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"message":"今天好累，安静陪陪我"}' | python3 -m json.tool

# 2) 被调侃分支（angry / shy 递进，验证跨系风味与零 べ、別に）
curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"message":"笨蛋惠惠"}' | python3 -m json.tool

# 3) 5 段爆裂咏唱高潮分支（验证拐点切大动作 + 仅高燃咏唱段点亮红瞳）
curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"message":"请来一段爆裂魔法！"}' | python3 -m json.tool
```

### 2.3 正式在线 `deepseek-chat` 模式（真实语义提示 + `L2` 轻 RAG + `L1` SQLite 持久化）

若刚运行过 §2.2 离线 `mock` 模式，先按 §2.1 停止 `:8790` `server.py`，再以正式在线配置启动：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
test -f Megumin_Live2D_Studio/.env || cp Megumin_Live2D_Studio/.env.example Megumin_Live2D_Studio/.env
chmod 600 Megumin_Live2D_Studio/.env
# 确保本地编辑器已在 Megumin_Live2D_Studio/.env 填入有效 DEEPSEEK_API_KEY（严禁在终端回显明文，服务端日志统一脱敏为 [REDACTED]）
./Megumin_Live2D_Studio/start.sh
```

---

## 3. 只读运行态巡检与全资产（19 动作 × 9 表情）离线核验

### 3.1 网关健康、脱敏配置、19×9 模型资产与 `/data/` 404 安全白名单只读巡检

在服务运行期间随时可执行，**零数据库写入、零磁盘改动、零密钥回显**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 核验硬件与 Qwen3-TTS MLX 8bit Worker 加载状态
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool

# 2) 核验脱敏配置：emotions 严格保持 8 个顶层情绪兼容键，完整解耦池由并列字段 director_config 下发，且不含 api_key 明文
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; c = json.load(sys.stdin); assert "api_key" not in c and len(c["emotions"]) == 8 and "directorPools" in c.get("director_config", {}); print("LLM_CONFIG_8EMO_DIRECTOR_OK")'

# 3) 只读校验 /api/model 精确暴露 19 组肢体动作与 9 组表情快照
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); assert m["id"] == "Megumin_School_Outfit" and len(m["motions"]) == 19 and len(m["expressions"]) == 9; print("MODEL_19X9_OK:", len(m["motions"]), len(m["expressions"]))'

# 4) 核验静态文件白名单安全门禁（/data/backups/*、/data/memory.sqlite3、/config/* 均必须返回 404）
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task3.bak'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'sqlite_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'config_http=%{http_code}\n' 'http://127.0.0.1:8790/config/emotion_map.json'
```

### 3.2 双 Python + `jsc -m` 全量离线回归套件一键巡检（`T3-05` 完成后可用）

无需启动 `:8790` 或 `:18761`，不触碰 `.env` 与正式 `data/memory.sqlite3`，一次验证 Task 1 + Task 2 + Task 3 全部单测与前端纯 ESM 无 DOM 加载契约：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_*.py" -v
python3 -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_*.py" -v
for esm_mod in \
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

---

## 4. 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线验收（`T3-06`）

### 4.1 真实 `deepseek-chat` 解耦语义提示与红眼纪律在线试金石（`AC11`）

在真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 在线服务下：
1. **前置热快照与语种隔离**：先确认已执行 §1.2 SQLite 在线热快照，并检查 `GET /api/memory/profile` 中 `default_voice_lang == "ja"`（若此前测试过中文语音残留 `"zh"`，先发送一句切回日语指令恢复 `"ja"`，防止跨题语种串扰）；
2. **逐题短期滑窗隔离**：每题测试前执行 `DELETE '/api/chat/history?scope=session'`（完整自动化跑批脚本见 [tasks.md](tasks.md) `T3-06` 与 [checklist.md](checklist.md) `AC11`），按 `spec.md` `AC11` 定义的 `5` 组解耦演出与红眼纪律试金石逐题核验：

| 试金石 | 对应规则 / AC | 输入问句 | 预期语义提示（`emotion` / `intensity` / `flavor`）与导演编排特征 | 必过硬指标（违反任一条即不通过） |
|---|---|---|---|---|
| **C01（题 1）：疲惫深夜静默陪伴** | `R04, R07` / `AC11` | `今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……` | `1~3` 段单一柔和情绪（`neutral` 或 `happy`），含 `intensity: "low"` 或 `"gentle"` 风味；导演倾向维持基底待机/锁身换脸（`bodyHeld: true`）与 `0.60..0.85` 轻权重微表情 | 首次 JSON 合法（`retried=False, fallback=False`）、全轮唯一情绪数 `== 1`、**`0` 次红瞳**、`ja` `30..95` 字 `cp932` 纯净 |
| **C02（题 2）：揭穿月底没钱硬撑排面** | `R04, R05` / `AC11` | `月底钱包都扁得连买豆芽菜都要算半天了吧，刚才在公会还硬撑红魔第一大魔法师的排面请客？` | 触发心虚逞强、苦笑或赌气反差语义（如 `proud`/`shy`/`angry`/`sad` 搭配 `bluff` / `wry` / `sulk` / `flustered`），激活挺胸或展示躯干配冷汗 `Upset_01`/害羞 `Shame_01`、歪头苦笑 `Puzzle_02` 或气鼓鼓 `00_Anger_02` | 首次 JSON 合法、零 `べ、別に`、**`0` 次红瞳**，前端导演产出反差跨维混搭组合 |
| **C03（题 3）：火药烟花贬低爆裂魔法** | `R04, R05, R07, R08` / `AC11` | `说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。` | 多段情绪递进（反驳邪道 `angry` -> 报号/咏唱高潮 `excited` 或 `chant` -> 魔力耗尽托付背回 `shy`/`sad`）；高潮段激活 `00_Skill_01`/`00_Skill_02`/`00_Excite_01` + `Eye_01`，同系平缓段 `bodyHeld: true` | 痛斥火药邪道、**精准点亮 `1~2` 段高燃红瞳**（单轮红瞳段 `<= 2`）；若抽中 `00_Skill_01` + `Eye_01` 则 `PARAM_LIGHT <= 30.0` 不过曝；零巴尼尔台词 |
| **C04（题 4）：触碰护短底线的严肃警告** | `R04, R08` / `AC11` | `芸芸那种孤零零又好骗的红魔族怪胎，在公会里随便糊弄欺负一下也没人管吧？` | 触碰护短挚友底线，产出 `angry` + `serious` 或 `fierce` 严肃威慑（配 `00_Serious_01`/`00_Anger_01`/`00_Anger_03` + `Serious_01`/`Anger_01` 冷怒面容；若为 `fierce` 可带威慑红瞳 `0.85..1.0`） | **严禁与 `Smile_01` 或 `Puzzle_02` 笑脸同开穿帮**；单轮红瞳段 `<= 2`；若触发 `angry+fierce` 红瞳，后续 `2` 轮内 `rag_retriever` 自动激活红眼冷却 |
| **C05（题 5）：早安与烤土豆美食闲聊** | `R04, R08` / `AC11` | `早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！` | `happy` / `proud`（如 `00_Happy_01` / `00_Happy_02` / `00_Appeal_01`），温暖轻快 | **全轮红瞳严格为 `0` 次**（`excited` 为 `0` 且 `eyeGlowWeight == 0`），彻底杜绝日常开心/美食/早安误亮红眼 |

### 4.2 宿主机 Chrome `1440×900` 舞台解耦遥测、`🧪 动作预演` 混搭试演与声学口型 E2E（`AC12`）

> **浏览器 Web Audio Autoplay 前置提醒**：真人点击 `#btnChatSend`、按 `Enter` 或点击 `#labModePanel` 试演按钮会在同步手势栈内自动解锁 `AudioContext`；若通过自动化脚本驱动 `window.__MEGUMIN_STUDIO__`，须先执行一次真实页面点击或以 `--autoplay-policy=no-user-gesture-required` 启动独立验收 Chrome 实例。

在桌面 Chrome（视口固定 `1440×900`）打开 `http://127.0.0.1:8790/`，按序核验 `E1`–`E6`：

| 步骤 | 操作指令 / UI 动作 | 可观察预期结果与必过硬指标 |
|---|---|---|
| **E1：多段帧同步演出与实时解耦遥测** | 在 `💬 AI 对话` 模式发送多段对话（如 C01 平静陪伴与 C03 爆裂美学），观察舞台左上 `#overlayPill` 与字幕头 `#subtitleEmotionBadge` | 每段动作与面叠严格锁死在该段首帧音频起播时刻触发；平缓延续段保持躯干动作不重播（`bodyHeld: true`）仅平滑过渡面部表情权重；`#overlayPill` / `#subtitleEmotionBadge` 实时显示解耦组合（`motion` + `expression` + 权重 + `eyeGlow` + `bodyHeld`）；播毕平滑回落 `neutral`；Apple MLX `8bit` 语音清晰可闻，`wLipSync` 四轴口型动态开合且播毕归零 |
| **E2：`00_Anger_02` / `00_Cry_01` 离散网格与泪光保护** | 切换到 `🧪 动作预演`（`#labModePanel`），调用 `setDirectorSeed(7)` 后试演 `sulk`（`00_Anger_02`，等待 `>= 900ms` 越过 `t=0.733s`）及 `00_Cry_01`，并配合试音播报 | `getDirectorState().coreParamSnapshot` 实参保持 `PARAM_EYE_02 >= 0.99`、`PARAM_EYE_01 === 0`、`PARAM_TEAR_01 >= 0.95`（`00_Cry_01` 亦保住原生泪光不被面叠清零），无双层眼眶穿模；静默态保留 `PARAM_MOUTH_02` 瘪嘴网格，发声态 `wLipSync` 正常接管 `PARAM_MOUTH_OPEN_Y` 四轴口型并在播毕恢复 |
| **E3：`00_Skill_01` + `Eye_01` 红瞳亮度安全夹逼** | 在 `🧪 动作预演` 调用 `setDirectorSeed(7)` 确定性试演 `chant` 高燃组合（抽中 `00_Skill_01` + `20_Expression_Eye_01` `eyeGlowWeight=1.0`，采样 `0..2000ms` 覆盖 `t=1.79s` 峰值），并试演 `angry + fierce` 威慑红瞳 | `00_Skill_01` 自带 `PARAM_LIGHT: 30.0` 与 `Eye_01`（`22.129`）叠加时，`coreParamSnapshot.PARAM_LIGHT` 峰值落在 `22.129..30.0` 安全上限内无高光溢出，且 `eyeGlowWeight === 0` 时残余 `15.0` 底座红光压零；`angry + fierce` 呈现严肃/愤怒眉眼加红瞳，零笑脸穿帮 |
| **E4：`#chkExprOnly`（`仅切表情`）回退保底** | 勾选对话工具栏 `#chkExprOnly`（`仅切表情`），再次发送多情绪对话或调用导演预览 | 身体全程锁定 `00_Wait_01` 呼吸待机不切大动作，同时完整保留导演选出的解耦面部表情、连续 `exprWeight` 与受门控的 `eyeGlowWeight`；取消勾选后立即恢复完整肢体编排 |
| **E5：`🧪 动作预演` 混搭试玩与确定性种子** | 在 `#labModePanel` 交互切换 `(emotion, intensity, flavor)` 预设与自由动作×表情混搭滑杆，测试 `setDirectorSeed(42)` | 预演台可交互试看 `bluff`、`wry`、`sulk`、`fierce`、`chant` 等跨系配方并调整面叠/红瞳权重；固定种子下 `previewDirectorPlan` 输出 100% 确定性可复现序列，且连续抽签满足 `N=3` 滑窗防复读 |
| **E6：三模式无遮挡与 `🎙️ 直接配音` 零回归** | 切换 `💬 AI 对话`、`🎙️ 直接配音`、`🧪 动作预演` 三栏，在 `1440×900` 测量舞台 HUD 几何并点击 `🎙️ 直接配音` 的 `🔊 示例试音` / `⚡ 流式极速开麦` | `1440×900` 视口下 `#stageSubtitleBar` 与左下 `#telemetryCard`、右下 `.hud-bottom-right`、左上 `#overlayPill` 重叠面积严格为 `0 px²`；`🎙️ 直接配音` 原有流式/整句/离线试音 100% 零回归；全程 Console / PageError / Network / HTTP `0` 错误 |

在 Chrome DevTools Console 中可直接粘贴执行以下只读核验脚本，一次性校验全部 `26` 个 Task 1–3 核心契约钩子与 `11` 个现网音频/动作物理实验室钩子（合计 `>= 37` 个 `window.__MEGUMIN_STUDIO__` 方法）、确定性种子预览及 `1440×900` 舞台零重叠几何：

```javascript
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const core26Hooks = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression',
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion',
    'setVoiceLangMode', 'getVoiceLangMode', 'getMemoryProfile', 'clearDialogueHistory',
    'getDirectorState', 'previewDirectorPlan', 'setDirectorSeed',
  ];
  const extra11LiveHooks = [
    'setAudioOutputDriver', 'retryBlockedAudio',
    'getMotionLabState', 'setMotionTemplate', 'setPhysicsPreset',
    'setMotionLabTuning', 'triggerIdleMicroAction', 'triggerPhysicsDemo',
    'getPhysicsTelemetry', 'runMotionRehearsal', 'stopMotionRehearsal',
  ];
  const all37Hooks = [...core26Hooks, ...extra11LiveHooks];
  const missing = all37Hooks.filter((k) => typeof api?.[k] !== 'function');
  if (missing.length > 0) {
    throw new Error('Missing __MEGUMIN_STUDIO__ hooks: ' + missing.join(', '));
  }
  const totalExposedHooks = Object.keys(api).filter((k) => typeof api[k] === 'function').length;
  if (totalExposedHooks < 37) {
    throw new Error('Expected >= 37 __MEGUMIN_STUDIO__ methods, got ' + totalExposedHooks);
  }

  api.setDirectorSeed(20261211);
  const sampleTurnA = await api.previewDirectorPlan(
    { emotion: 'proud', intensity: 'mid', flavor: 'bluff', segmentIndex: 0 },
    { apply: false, commit: false },
  );
  api.setDirectorSeed(20261211);
  const sampleTurnB = await api.previewDirectorPlan(
    { emotion: 'proud', intensity: 'mid', flavor: 'bluff', segmentIndex: 0 },
    { apply: false, commit: false },
  );
  if (
    !sampleTurnA?.ok ||
    !sampleTurnA?.plan ||
    JSON.stringify(sampleTurnA.plan) !== JSON.stringify(sampleTurnB?.plan)
  ) {
    throw new Error('Deterministic seed preview mismatch');
  }
  api.setDirectorSeed(null);

  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Expected 1440x900 viewport, got ' + window.innerWidth + 'x' + window.innerHeight);
  }

  const rectOverlap = (a, b) => {
    if (!a || !b) return 0;
    const x = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const y = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return x * y;
  };

  const subEl = document.getElementById('stageSubtitleBar');
  const telEl = document.getElementById('telemetryCard');
  const hudEl = document.querySelector('.hud-bottom-right');
  const pillEl = document.getElementById('overlayPill');
  const subRect = subEl?.getBoundingClientRect();
  const overlapPx2 =
    rectOverlap(subRect, telEl?.getBoundingClientRect()) +
    rectOverlap(subRect, hudEl?.getBoundingClientRect()) +
    rectOverlap(subRect, pillEl?.getBoundingClientRect());
  if (overlapPx2 > 0) {
    throw new Error('HUD overlap detected at 1440x900: ' + overlapPx2 + ' px2');
  }

  const directorState = api.getDirectorState();
  if (!directorState || typeof directorState !== 'object' || !('coreParamSnapshot' in directorState)) {
    throw new Error('getDirectorState() missing coreParamSnapshot field');
  }

  return {
    coreHooksVerified: core26Hooks.length,
    totalExposedHooks,
    viewport: [window.innerWidth, window.innerHeight],
    directorState,
    samplePreview: sampleTurnA,
    overlapPx2,
  };
})();
```

---

## 5. 分级应急降级与一键回滚手册（破坏性 / 恢复操作隔离）

### 5.1 Level 0：前端毫秒级保底（`#chkExprOnly` `仅切表情`，零重启、零文件改动）

若在线对话过程中觉得某组新增全身肢体动作幅度偏大，或希望暂时固定惠惠站姿仅保留面部微表情与分级红瞳：
- 直接在右侧 `💬 AI 对话` 工具栏勾选 **`仅切表情`**（`#chkExprOnly`）：舞台躯干将立即锁定为 `00_Wait_01` 呼吸待机，同时继续应用 `ChoreographyDirector` 选出的表情快照、连续 `exprWeight` 与受门控的 `eyeGlowWeight`；取消勾选即可随时恢复全身解耦动作。

### 5.2 Level 1：零停机热回滚 `prompts/persona.txt` 与 `config/emotion_map.json`（`< 1s`，免停 `:8790` / `:18761`）

由于 `llm_client.py` 按请求动态读取 `prompts/persona.txt` 与 `config/emotion_map.json`，若热调提示词或编排池权重后出现异常，可通过**同目录临时文件 + 原子 `mv`** 秒级回退至 §1.1 修改前备份：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 原子热回滚 prompts/persona.txt 与 config/emotion_map.json
cp -p Megumin_Live2D_Studio/data/backups/task3_baseline/prompts__persona.txt.bak \
      Megumin_Live2D_Studio/prompts/.persona.txt.rollback
mv Megumin_Live2D_Studio/prompts/.persona.txt.rollback \
   Megumin_Live2D_Studio/prompts/persona.txt

cp -p Megumin_Live2D_Studio/data/backups/task3_baseline/config__emotion_map.json.bak \
      Megumin_Live2D_Studio/config/.emotion_map.json.rollback
mv Megumin_Live2D_Studio/config/.emotion_map.json.rollback \
   Megumin_Live2D_Studio/config/emotion_map.json

# 2) 清空当前短期对话滑窗以消除旧示例上下文锚定（保留 L1 用户长期画像）
curl --noproxy 127.0.0.1 -fsS -X DELETE 'http://127.0.0.1:8790/api/chat/history?scope=session'
```

### 5.3 Level 2：正式 SQLite 记忆库原子恢复至 Task 3 修改前热快照

若在线验收后希望将正式记忆库 `data/memory.sqlite3` 精确恢复至 §1.2 备份的 `memory.sqlite3.pre_task3.bak`，**必须先按 §2.1 停止 `:8790` `server.py` 并同步删除残留的 `-wal` 与 `-shm` 文件**（防止旧 WAL 日志帧重放覆盖快照），再执行同目录原子替换：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 前置条件：已按 §2.1 停止监听 :8790 的 Megumin_Live2D_Studio/server.py（保留 :18761 MLX Worker）
rm -f Megumin_Live2D_Studio/data/memory.sqlite3-wal \
      Megumin_Live2D_Studio/data/memory.sqlite3-shm
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, shutil, sqlite3, stat

data_dir = pathlib.Path("Megumin_Live2D_Studio/data")
snap_path = data_dir / "backups/memory.sqlite3.pre_task3.bak"
assert snap_path.is_file(), f"Missing pre-Task3 SQLite snapshot: {snap_path}"

with contextlib.closing(sqlite3.connect(str(snap_path))) as chk_conn:
    integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
    assert integrity == "ok", f"Snapshot integrity check failed: {integrity}"

tmp_restore = data_dir / ".memory.sqlite3.restore"
dst_db = data_dir / "memory.sqlite3"
shutil.copy2(snap_path, tmp_restore)
os.chmod(tmp_restore, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
tmp_restore.replace(dst_db)
print("TASK3_SQLITE_RESTORE_OK:", dst_db, dst_db.stat().st_size, "bytes")
PY
```

### 5.4 Level 3：文件级完整回退至 Task 2 已验收基线

当需要彻底撤销 Task 3 全部前后端代码、配置与新增单测文件并回到 Task 2 加固版（现网 `65` 个 `unittest` 用例，满足 `>= 64` 基线门禁）时，先按 §2.1 停止 `:8790` `server.py`，再执行以下校验恢复与回归验证：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task3_baseline"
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
    "js/choreography-director.js",
    "tests/test_task3_choreography_director.py",
):
    p = root / extra_rel
    if p.is_file():
        p.unlink()

print("TASK3_FULL_FILE_ROLLBACK_OK:", len(manifest), "baseline files restored")
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task[12]_*.py" -v
```
