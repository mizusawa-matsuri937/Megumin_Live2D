# Task 8：惠惠桌宠智能长期记忆系统升级（四层分层记忆、睡眠期深度整合、按需情景召回与可撤销记忆管理） 运行说明

本文档给出 Task 8 在 macOS `arm64`（`zsh`）下的实施前 `5` 文件只读基线备份（`task8_baseline/`）与正式库一致性热备（`memory.sqlite3.pre_task8.bak`）、现网 `:8790`/`:18761` 只读巡检、双 Python（`3.12.14` + `3.14.6`）离线全量回归与 `8/8` 裸 `jsc -m`、隔离库 `:8790` 热重载（保留 `:18761` Apple MLX `8bit` 热显存）、宿主机三模型（`deepseek` / `gemini_flash` / `gemini_hydrogen`）共享记忆与真实 `gemini-4-hydrogen`（`medium`，`flex -> standard`）L2 睡眠整理在线冒烟、Chrome `1440×900` 三视图面板验收，以及生产 `:8790` 恢复（`logical_sha256` 零污染核验）与四级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（已实施并全链路验收完成 · `2026-12-14`）**：全部 `9` 阶段 `T8-00`–`T8-08` 与 [checklist.md](checklist.md) `AC00`–`AC14`（`15/15`）已全部实施并验收闭环：`task8_baseline/`（`5` 项 `0o444` `.bak`）与 `memory.sqlite3.pre_task8.bak`（`0o444`）只读备份完好，双 Python（`3.12.14` / `3.14.6`）`228/228 OK` 与 `8/8` 裸 `jsc -m` 全绿，宿主机三模型 + 真实 `gemini-4-hydrogen`（`flex -> standard` 自动回退与直连 `flex` 均实测通过）L2 整理/撤销 + Apple MLX `8bit` + Chrome `1440×900` 全链路 E2E（`48+7` 钩子、`overlapPx2=0`、`0` 错误、`4` 截图目视复核）及四级隔离回滚演练全部通过；生产 `:8790`（PID `44344`）与独立常驻 `:18761`（PID `42204`）持续在线，正式 `data/memory.sqlite3`（精确 `4` 表、`logical_sha256=809074800517cb2f`）零污染。所有命令工作目录为 `/Users/aqua_night/codex_project/Megumin_Live2D`；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1` 且含 `?` 的 URL 加单引号；全程严禁读取或回显 `Megumin_Live2D_Studio/.env`，未经用户明确授权严禁执行 `git commit` / `git push`。

| 步骤 | 前置条件 | 命令位置 | 当前状态 |
|---|---|---|---|
| `task8_baseline/`（`5` 项 `0o444` `.bak`）与 `memory.sqlite3.pre_task8.bak` 热备及校验 | `T8-01` 修改任何受控 Studio 文件前执行一次 | §1.1、§1.2、§1.3 | 已完成（`2026-12-14`，`5` 项 `.bak` + `pre_task8.bak` `0o444`，`logical_sha256=809074800517cb2f`） |
| 现网 `:8790` / `:18761` 只读巡检与正式记忆库 `4` 表 / `logical_sha256` 快照记录 | 任意时刻 / E2E 热重载前 | §2 | 已完成（`2026-12-14`，正式库 `4` 表 `integrity=ok`，`logical_sha256=809074800517cb2f`） |
| 离线双 Python（`3.12.14` + `3.14.6`）全量单测（`202` + Task 8 新增 `26`）与 `8/8` 裸 `jsc -m` | `T8-01`–`T8-07` 代码与单测完成 | §3 | 已完成（`2026-12-14`，双运行时 `228/228 OK` + `8/8` `jsc -m`） |
| 隔离库 `/tmp/megumin_task8_e2e.sqlite3` 热重载 `:8790`（复用独立常驻 `:18761` MLX Worker） | §3 离线全量回归通过 | §4.1、§4.2 | 已完成（`2026-12-14`，独立 `:18761` PID `42204` 全程稳定，路由与 `404` 门禁通过） |
| 宿主机三模型共享记忆 + 真实 `gemini-4-hydrogen`（`flex`/`standard`）L2 整理 + Chrome `1440×900` E2E | §4 隔离实例已就绪且 `.env` 含有效密钥 | §5.1–§5.3 | 已完成（`2026-12-14`，Schema 缺陷闭环后复测 `0` 错误、`4` 截图目视复核、日志 `0` 泄露） |
| 恢复生产 `:8790`（核验正式库零污染）与四级应急回滚演练 | E2E 结束或线上故障应急时 | §6.1–§6.5 | 已完成（`2026-12-14`，生产 `:8790` PID `44344` 与 `:18761` PID `42204` 在线，四级隔离演练全绿，正式库零污染） |

---

## 1. 实施前基线备份与只读完整性校验（`T8-01` / `AC01`）

### 1.1 创建 `task8_baseline/`（精确 `5` 份受控文件，`0o444` `.bak`，拒绝覆盖既有基线）

备份范围严格锁定为 Task 8 实施期允许修改的 `5` 份受控文件（`config/llm_config.json`、`server.py`、`index.html`、`style.css`、`js/dialogue-controller.js`；基于工作区当前已包含三模型切换的版本备份）。注意：**备份文件后缀必须统一为 `.bak`（严禁使用 `.py` 后缀）**，以确保 `test_task5_streaming_and_zero_desync.py` 对 `Megumin_Live2D_Studio/**/*.py` 的全目录扫描零干扰；其余核心文件（`memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json`、`.env.example`、`7` 个未涉及 `js/*.js`）及全部 `13` 份既有测试保持字节级只读零改动：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task8_baseline"
mpath = bdir / "manifest.sha256.json"
assert not mpath.exists(), "task8_baseline already exists; never overwrite pre-Task-8 baseline"

targets = [
    "config/llm_config.json",
    "server.py",
    "index.html",
    "style.css",
    "js/dialogue-controller.js",
]
assert len(targets) == 5, len(targets)

bdir.mkdir(parents=True, exist_ok=True)
manifest = {}
for rel in targets:
    assert ".env" not in rel, rel
    src = studio / rel
    assert src.is_file(), f"missing source file: {rel}"
    dst = bdir / (rel.replace("/", "__") + ".bak")
    assert dst.suffix == ".bak", dst
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    assert raw == src.read_bytes(), rel
    os.chmod(dst, 0o444)
    lines = raw.count(b"\n") + (0 if raw.endswith(b"\n") or not raw else 1)
    manifest[rel] = {
        "backup_file": dst.name,
        "bytes": len(raw),
        "lines": lines,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.chmod(mpath, 0o444)
print("TASK8_BASELINE_BACKUP_OK", len(manifest), hashlib.sha256(mpath.read_bytes()).hexdigest())
PY
```

### 1.2 创建正式记忆库只读一致性热备（`memory.sqlite3.pre_task8.bak`）

正式库 `Megumin_Live2D_Studio/data/memory.sqlite3` 运行于 SQLite `WAL` 模式，严禁直接裸 `cp`；统一以只读 URI 打开源库，通过 `sqlite3.Connection.backup()` 在线热备后切为 `DELETE` 日志模式、校验精确 `4` 张既有表与 `PRAGMA integrity_check == 'ok'`，最后锁为 `0o444` 只读：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, sqlite3, stat

src = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve()
dst = pathlib.Path("Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task8.bak").resolve()
assert src.is_file(), f"missing formal SQLite DB: {src}"
assert not dst.exists(), "memory.sqlite3.pre_task8.bak already exists; never overwrite pre-Task-8 DB snapshot"

def logical_digest(conn):
    tbls = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    assert tbls == ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"], f"unexpected formal DB tables: {tbls}"
    h = hashlib.sha256()
    counts = {}
    for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
        order_col = "rowid" if tbl == "user_profile_facts" else "id"
        rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
        counts[tbl] = len(rows)
        h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    max_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM dialogue_turns").fetchone()[0]
    return h.hexdigest(), counts, max_id

with contextlib.closing(sqlite3.connect(f"file:{src}?mode=ro", uri=True)) as s, contextlib.closing(sqlite3.connect(str(dst))) as d:
    s.backup(d)
    d.execute("PRAGMA journal_mode=DELETE").fetchall()
    d.commit()

with contextlib.closing(sqlite3.connect(f"file:{dst}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    ldig, counts, max_id = logical_digest(c)

os.chmod(dst, 0o444)
print(
    "TASK8_SQLITE_SNAPSHOT_OK",
    "bytes=" + str(dst.stat().st_size),
    "mode=" + oct(stat.S_IMODE(dst.stat().st_mode)),
    "sha256=" + hashlib.sha256(dst.read_bytes()).hexdigest(),
    "logical_sha256=" + ldig[:16],
    "counts=" + json.dumps(counts),
    "max_id=" + str(max_id),
)
PY
```

### 1.3 基线备份、受锁核心文件、`13` 份既有测试与 `14` 套模型只读核验（只读，任意时刻可复跑）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task8_baseline"
mpath = bdir / "manifest.sha256.json"
assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444, "manifest missing or not 0444"
manifest = json.loads(mpath.read_text(encoding="utf-8"))
assert set(manifest) == {"config/llm_config.json", "server.py", "index.html", "style.css", "js/dialogue-controller.js"}

changed = []
for rel, meta in manifest.items():
    assert ".env" not in rel and meta["backup_file"].endswith(".bak")
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"corrupted {rel}"
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"bak not 0444: {rel}"
    live = studio / rel
    if not live.is_file() or hashlib.sha256(live.read_bytes()).hexdigest() != meta["sha256"]:
        changed.append(rel)

snap = studio / "data/backups/memory.sqlite3.pre_task8.bak"
assert snap.is_file() and stat.S_IMODE(snap.stat().st_mode) == 0o444, "pre_task8 DB snapshot missing or not 0444"
with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

locked_core = {
    "memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "llm_client.py": "2dd9eff6dd54de36b3e0d4440361a8e697fa95ce7028eacccab6ae0fe0d8e314",
    "prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
    "config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    ".env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
}
for rel, sha in locked_core.items():
    assert hashlib.sha256((studio / rel).read_bytes()).hexdigest() == sha, f"locked core altered: {rel}"

models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
assert len(models) == 14, len(models)
print("TASK8_BASELINE_VERIFY_OK", "entries=" + str(len(manifest)), "changed=" + str(len(changed)), "models=" + str(len(models)))
PY
```

---

## 2. 现网 `:8790` / `:18761` 与正式记忆库只读巡检（零写盘、零写库）

在热重载前记录 `:8790`、`:18761` 监听 PID、静态敏感路由 `404` 门禁以及正式库 `data/memory.sqlite3` 的精确 `4` 表与 `logical_sha256`（§6.1 恢复生产后必须逐项一致）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'ltm_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory_ltm.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task7.bak'
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3

p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve()
with contextlib.closing(sqlite3.connect(f"file:{p}?mode=ro", uri=True)) as c:
    ok = c.execute("PRAGMA integrity_check").fetchone()[0]
    tbls = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    assert tbls == ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"], tbls
    h = hashlib.sha256()
    counts = {}
    for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
        order_col = "rowid" if tbl == "user_profile_facts" else "id"
        rows = c.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
        counts[tbl] = len(rows)
        h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    max_id = c.execute("SELECT COALESCE(MAX(id), 0) FROM dialogue_turns").fetchone()[0]
print("FORMAL_DB_STATUS", "integrity=" + ok, "tables=" + str(len(tbls)), "counts=" + json.dumps(counts), "max_id=" + str(max_id), "logical_sha256=" + h.hexdigest()[:16])
PY
```

---

## 3. 离线双 Python 全量回归与 `8/8` 裸 `jsc -m`（`T8-07` / `AC12`）

无需重启现网服务、不触碰正式记忆库；同时在 `.venv_qwen`（CPython `3.12.14`）与宿主机 `/Users/aqua_night/.local/bin/python3`（CPython `3.14.6`）下运行全部 `14` 份测试文件（既有 `13` 份 `202` 用例 + `test_task8_long_term_memory.py` 新增用例）及 `8` 个前端纯 ESM 模块的裸 `jsc -m` 校验，并核对前后正式库文件哈希一致：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
echo "TASK8_OFFLINE_DUAL_PYTHON_AND_JSC_OK"
```

---

## 4. 隔离库热重载 `:8790`（保持 `:18761` Apple MLX `8bit` Worker 热显存）

### 4.1 仅优雅停止 `:8790` 上的 `server.py`（严禁终止 `:18761`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8790", "-sTCP:LISTEN"], text=True, capture_output=True).stdout
for raw in out.split():
    pid = int(raw)
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "Megumin_Live2D_Studio/server.py" in cmd:
        os.kill(pid, signal.SIGTERM)
        print("SIGTERM :8790 server.py PID", pid)
time.sleep(1.0)
for port in ("8790", "18761"):
    pids = subprocess.run(["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], text=True, capture_output=True).stdout.split()
    print(f"port_{port}_pids", pids)
PY
```

预期：`port_8790_pids []`，且 `port_18761_pids` 与 §2 一致（保留已加载至 Metal GPU 的 Qwen3-TTS `8bit` 权重）。

### 4.2 以隔离库 `/tmp/megumin_task8_e2e.sqlite3` 启动 `:8790` 并执行路由冒烟

在一个宿主机终端前台拉起隔离 E2E 实例（`resolve_ltm_db_path` 会自动将四层伴生库派生至 `/tmp/megumin_task8_e2e_ltm.sqlite3`，与正式 `data/` 目录完全物理隔离）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task8_e2e.sqlite3 /tmp/megumin_task8_e2e.sqlite3-wal /tmp/megumin_task8_e2e.sqlite3-shm
rm -f /tmp/megumin_task8_e2e_ltm.sqlite3 /tmp/megumin_task8_e2e_ltm.sqlite3-wal /tmp/megumin_task8_e2e_ltm.sqlite3-shm
LLM_MEMORY_DB_PATH=/tmp/megumin_task8_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh > /tmp/megumin_task8_e2e_8790.log 2>&1
```

在另一终端执行长期记忆画像接口向后兼容（旧 `9` 键 + 新增 `ltm`）与敏感静态路径 `404` 冒烟：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, sys

d = json.load(sys.stdin)
legacy_9 = {"ok", "backend", "degraded", "turn_count", "max_turns", "default_voice_lang", "facts", "explosion_scores", "l1_token_estimate"}
assert legacy_9.issubset(d.keys()), f"missing legacy keys: {legacy_9 - set(d.keys())}"
ltm = d["ltm"]
for k in ("enabled", "core_profile", "open_loops", "episodic_memories", "status", "can_undo"):
    assert k in ltm, f"missing ltm key: {k}"
print("MEMORY_PROFILE_COMPAT_OK", ltm["enabled"], ltm["can_undo"])
PY
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'ltm_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory_ltm.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup8_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/task8_baseline/manifest.sha256.json'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
```

预期：`MEMORY_PROFILE_COMPAT_OK True False`，且 `ltm_db_http=404`、`backup8_http=404`、`env_http=404`。

---

## 5. 宿主机三模型共享记忆、真实 `gemini-4-hydrogen` L2 整理与 Chrome `1440×900` E2E（`T8-08` / `AC13`）

### 5.1 终端 API 在线冒烟：三模型共享记忆 + L2 `gemini-4-hydrogen`（`flex -> standard`）整理与一键撤销

在隔离实例在线且 `Megumin_Live2D_Studio/.env` 已配置真实 `DEEPSEEK_API_KEY` 与 `GEMINI_API_KEY` 的宿主机终端运行以下非侵入冒烟脚本（全程经 `http://127.0.0.1:8790/api/*` 交互，不直接读取 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, time, urllib.error, urllib.request

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api_call(method, path, payload=None, timeout=90):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:8790{path}", data=data, headers=headers, method=method)
    with opener.open(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))

# 1. 用 deepseek 注入称呼、状态演进、近期约定与共同经历
turns = [
    ("deepseek", "惠惠，以后就叫我『阿克塞尔的观测者』吧！我前阵子一直在紧张备战魔导工学答辩。"),
    ("deepseek", "好消息！今天的魔导工学答辩我已经顺利通过拿到第一名啦，而且刚才还陪你在河畔放了一发超漂亮的爆裂魔法，我给 98 分！"),
    ("gemini_flash", "对了惠惠，这周五晚上我们约好一起去红魔之里看流星雨，到时候记得提醒我带烤红薯哦！"),
]
for prof, msg in turns:
    st, res = api_call("POST", "/api/chat", {"message": msg, "model_profile": prof})
    assert st == 200 and res.get("segments"), (prof, st, res)

time.sleep(0.8)

# 2. 触发真实 L2 gemini-4-hydrogen (medium, flex -> standard fallback) 同步整理冒烟
st_c, c_res = api_call("POST", "/api/memory/consolidate", {"mode": "sync"}, timeout=120)
assert st_c == 200 and c_res.get("ok") and c_res.get("triggered") is True, c_res

st_p, prof_after = api_call("GET", "/api/memory/profile")
ltm = prof_after["ltm"]
assert ltm["can_undo"] is True, ltm
print(
    "L2_CONSOLIDATE_LIVE_OK",
    "tier=" + str(ltm["status"].get("last_service_tier")),
    "core=" + str(len(ltm["core_profile"])),
    "loops=" + str(len(ltm["open_loops"])),
    "episodic=" + str(len(ltm["episodic_memories"])),
)

# 2.5 测试手动录入 POST /api/memory/item（置顶共同回忆即时刷新 BM25 + 密钥拦截 400 SECRET_REJECTED）
st_add, add_res = api_call("POST", "/api/memory/item", {
    "tier": "episodic",
    "topic": "阿克塞尔冬夜烤红薯之约",
    "summary": "和惠惠在阿克塞尔城墙边分吃热腾腾的黄油烤红薯，约定下次下雪再去。",
    "keywords": ["黄油烤红薯", "阿克塞尔城墙"],
    "importance": 5,
    "pinned": True,
})
assert st_add == 200 and add_res.get("ok") and add_res.get("pinned") is True, add_res

fake_secret = "sk" + "-liveSmokeSecretRejectCheck99887766"
try:
    api_call("POST", "/api/memory/item", {
        "tier": "core",
        "category": "preference",
        "display_label": "测试凭据",
        "value_text": fake_secret,
    })
    raise AssertionError("expected 400 SECRET_REJECTED")
except urllib.error.HTTPError as exc:
    err_body = json.loads(exc.read().decode("utf-8"))
    assert exc.code == 400 and err_body.get("error_code") == "SECRET_REJECTED", (exc.code, err_body)

# 3. 切至 gemini_hydrogen 验证清空短期 (scope=session, 25轮滑窗) 后仍能跨模型召回 L2 提炼与手填共同回忆
st_clr, _ = api_call("DELETE", "/api/chat/history?scope=session")
assert st_clr == 200
st_h, h_res = api_call("POST", "/api/chat", {
    "message": "你还记得该怎么称呼我、我们在阿克塞尔城墙边分吃过什么、还有这周五约了去哪儿吗？",
    "model_profile": "gemini_hydrogen",
})
assert st_h == 200 and h_res.get("segments"), h_res
print("CROSS_MODEL_RECALL_OK", "segments=" + str(len(h_res["segments"])))

# 4. 测试一键撤销（验证快照之后手填的置顶记忆完好保留不被误删）并再次整理恢复，供后续 Chrome UI 检查
st_u, u_res = api_call("POST", "/api/memory/undo", {})
assert st_u == 200 and u_res.get("ok"), u_res
assert any("阿克塞尔冬夜烤红薯之约" in str(ep.get("topic", "")) for ep in u_res["ltm"]["episodic_memories"]), "post-snapshot manual item lost after undo"
st_c2, c_res2 = api_call("POST", "/api/memory/consolidate", {"mode": "sync"}, timeout=120)
assert st_c2 == 200 and c_res2.get("ok"), c_res2
print("UNDO_PRESERVED_MANUAL_ITEM_AND_RECONSOLIDATE_OK")
PY
```

### 5.2 Chrome `1440×900` 三视图面板、`+ 手动添加` 轻表单、`48` 可枚举 + `7` 不可枚举钩子与零重叠校验

启动独立 `1440×900` Chrome 窗口：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
open -na 'Google Chrome' --args --user-data-dir=/tmp/megumin_task8_chrome --window-size=1440,900 --autoplay-policy=no-user-gesture-required --new-window 'http://127.0.0.1:8790/'
```

打开 `#memoryProfileDetails`（`🧠 长期记忆画像`），在 DevTools Console 执行以下自动化验收脚本，校验 `48` 个可枚举契约钩子零回归、`7` 个不可枚举长期记忆钩子（含 `createMemoryItem` 手动录入）、三标签页切换、置顶豁免及手动添加表单展开状态下 `1440×900` 舞台零重叠（`overlapPx2 === 0`）：

```js
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const enumFnKeys = Object.keys(api).filter((k) => typeof api[k] === 'function');
  if (enumFnKeys.length !== 48) {
    throw new Error('expected 48 enumerable hooks, got ' + enumFnKeys.length);
  }

  const nonEnumHooks = [
    'getLongTermMemoryState',
    'triggerMemoryConsolidation',
    'undoLastConsolidation',
    'createMemoryItem',
    'setMemoryItemPinned',
    'deleteMemoryItem',
    'setMemoryPanelTab',
  ];
  for (const name of nonEnumHooks) {
    const desc = Object.getOwnPropertyDescriptor(api, name);
    if (!desc || typeof api[name] !== 'function' || desc.enumerable !== false) {
      throw new Error('invalid non-enumerable hook descriptor: ' + name);
    }
  }

  const created = await api.createMemoryItem({
    tier: 'core',
    category: 'habit',
    display_label: '深夜饮品偏好',
    value_text: '深夜写代码喜欢喝无糖热可可',
    pinned: true,
  });
  if (!created || created.ok !== true) {
    throw new Error('createMemoryItem failed');
  }

  for (const tab of ['core', 'episodic', 'loops']) {
    api.setMemoryPanelTab(tab);
    await new Promise((r) => setTimeout(r, 80));
  }
  api.setMemoryPanelTab('core');

  const st0 = await api.getLongTermMemoryState();
  if (st0 && Array.isArray(st0.core_profile) && st0.core_profile.length > 0) {
    const firstId = st0.core_profile[0].item_id || st0.core_profile[0].profile_key || st0.core_profile[0].id;
    await api.setMemoryItemPinned('core', firstId, true);
  }

  const addToggle = document.getElementById('btnToggleAddMemoryForm') || document.getElementById('btnToggleAddMemory');
  if (addToggle && typeof addToggle.click === 'function') {
    addToggle.click();
    await new Promise((r) => setTimeout(r, 60));
  }

  const rectOf = (el) => (el ? el.getBoundingClientRect() : null);
  const overlapArea = (a, b) => (
    !a || !b
      ? 0
      : Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
        Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top))
  );
  const sub = rectOf(document.getElementById('stageSubtitleBar'));
  const topHud = rectOf(document.querySelector('.hud-top-right'));
  const te = rectOf(document.getElementById('telemetryCard'));
  const hud = rectOf(document.querySelector('.hud-bottom-right'));
  const pill = rectOf(document.getElementById('overlayPill'));
  const panel = rectOf(document.querySelector('.studio-panel'));
  const overlapPx2 =
    overlapArea(sub, te) + overlapArea(sub, hud) + overlapArea(sub, pill) + overlapArea(sub, topHud) +
    overlapArea(topHud, te) + overlapArea(topHud, hud) + overlapArea(topHud, pill) +
    overlapArea(sub, panel) + overlapArea(te, panel);

  return {
    viewport: [window.innerWidth, window.innerHeight],
    enumHookCount: enumFnKeys.length,
    nonEnumHookCount: nonEnumHooks.length,
    overlapPx2,
    ltmStatus: st0 ? st0.status : null,
  };
})();
```

判定：`viewport` 为 `[1440, 900]`、`enumHookCount === 48`、`nonEnumHookCount === 7`、`overlapPx2 === 0`、Console 与 Network `0` 错误。

### 5.3 运行日志零密钥泄露与 `:18761` 热进程未重启核验

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

sk_pat = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
ai_pat = re.compile(r"(?<![A-Za-z0-9_])AI" + r"za[0-9A-Za-z\-_]{20,}")
kv_pat = re.compile(r"\b(?:DEEPSEEK|GEMINI|GOOGLE|OPENAI|LLM)" + r"_API_KEY\s*=\s*['\"]?[A-Za-z0-9._-]{8,}")

for raw_p in ("/tmp/megumin_task8_e2e_8790.log", "Megumin_Live_Playground/logs/worker_qwen.log"):
    p = pathlib.Path(raw_p)
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="replace")
        hits = len(sk_pat.findall(txt)) + len(ai_pat.findall(txt)) + len(kv_pat.findall(txt))
        assert hits == 0, f"secret-like token leaked in {raw_p}: hits={hits}"
print("LOG_SECRET_SCAN_ZERO_HITS_OK")
PY
lsof -nP -iTCP:18761 -sTCP:LISTEN
```

---

## 6. 恢复生产 `:8790`、正式库零污染核验与四级应急回滚

### 6.1 E2E 收尾：清理临时隔离库、恢复生产 `:8790` 并校验正式 `logical_sha256` 零污染

1. 按 §4.1 优雅停止 `:8790` 隔离实例（保留 `:18761` 热态 Worker），清理 `/tmp` 隔离数据库与临时 Chrome 目录：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task8_e2e.sqlite3 /tmp/megumin_task8_e2e.sqlite3-wal /tmp/megumin_task8_e2e.sqlite3-shm
rm -f /tmp/megumin_task8_e2e_ltm.sqlite3 /tmp/megumin_task8_e2e_ltm.sqlite3-wal /tmp/megumin_task8_e2e_ltm.sqlite3-shm
rm -rf /tmp/megumin_task8_chrome
```

2. 以正式配置重新启动生产 `:8790`（自动复用 `:18761`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
./Megumin_Live2D_Studio/start.sh > /tmp/megumin_studio_8790_prod.log 2>&1
```

3. 另开终端执行 §2 只读巡检：确认 `:8790` 与 `:18761` 均在线（`:18761` PID 全程未变），且正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 严格维持精确 `4` 表、`PRAGMA integrity_check == 'ok'`、`logical_sha256` 与 E2E 前及 `memory.sqlite3.pre_task8.bak` 100% 一致。

### 6.2 第一级应急回滚（Level 1 · `Undo snapshot`）：零停机事务快照一键撤销

当某次 L2 睡眠整理产出的画像合并或约定归档不符合用户心意时，无需重启任何服务、无需改动配置，直接点击右栏 **`撤销上次整理`** 按钮或在终端调用 `POST /api/memory/undo` 即可在单个 SQLite `BEGIN IMMEDIATE` 事务内恢复至整理前 `memory_snapshots` 快照及 `last_consolidated_turn_id` 游标（支持按环形栈连续回退最近 `20` 次整理）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST -H 'Content-Type: application/json' -d '{}' 'http://127.0.0.1:8790/api/memory/undo' && echo ""
```

### 6.3 第二级应急回滚（Level 2 · `Disable L2/L1 config`）：免重启热关闭智能长期记忆层

当上游 Gemini 端点波动或需临时退回 Task 2 纯本地 L0 `SQLiteMemoryStore` 模式时，无需停止 `:8790`，直接原子更新 `config/llm_config.json` 将 `long_term_memory.enabled`、`enable_l1_micro_extract`、`l2_enabled` 设为 `false`（通过 `STAT_MTIME_CACHE` 下一轮请求即刻生效，保留伴生库历史数据不丢失）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib

cfg_path = pathlib.Path("Megumin_Live2D_Studio/config/llm_config.json")
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
ltm = cfg.setdefault("long_term_memory", {})
ltm["enabled"] = False
ltm["enable_l1_micro_extract"] = False
ltm["l2_enabled"] = False
tmp = cfg_path.parent / ".llm_config.json.disable_ltm"
tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
tmp.replace(cfg_path)
print("TASK8_LEVEL2_CONFIG_DISABLE_OK", cfg["long_term_memory"]["enabled"])
PY
```

### 6.4 第三级应急回滚（Level 3 · `Restore task8_baseline`）：原子还原 `5` 份受控源码并归档新增模块

若需将代码完整退回 Task 8 实施前的三模型 `202/202` 工作区基线：先按 §4.1 停止 `:8790`（保留 `:18761`），再执行以下脚本校验 `task8_baseline/manifest.sha256.json` 原子恢复全部 `5` 份受控文件，并将 `memory_consolidator.py` 与 `tests/test_task8_long_term_memory.py` 只增归档至 `data/backups/task8_rollback/`（遵循只归档不删除原则，注意归档后缀统一加 `.archived` 以避免 `test_task5` 扫描 `backups/**/*.py`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil, time

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task8_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert set(manifest) == {"config/llm_config.json", "server.py", "index.html", "style.css", "js/dialogue-controller.js"}
stamp = time.strftime("%Y%m%d-%H%M%S")

for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"checksum mismatch: {rel}"
    dst = studio / rel
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copy2(bak, tmp)
    os.chmod(tmp, 0o644)
    tmp.replace(dst)
    assert hashlib.sha256(dst.read_bytes()).hexdigest() == meta["sha256"], rel

arch_dir = studio / f"data/backups/task8_rollback/{stamp}"
archived = []
for extra_rel in ("memory_consolidator.py", "tests/test_task8_long_term_memory.py"):
    p = studio / extra_rel
    if p.is_file():
        arch_dir.mkdir(parents=True, exist_ok=True)
        dst_arch = arch_dir / (extra_rel.replace("/", "__") + ".archived")
        shutil.move(str(p), str(dst_arch))
        archived.append(dst_arch.name)

print("TASK8_LEVEL3_BASELINE_RESTORE_OK", "restored=" + str(len(manifest)), "archived=" + json.dumps(archived))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
```

预期：`TASK8_LEVEL3_BASELINE_RESTORE_OK restored=5 ...` 且 `Ran 202 tests ... OK`，随后按 §6.1 第 2 步拉起 `:8790`。

### 6.5 第四级应急回滚（Level 4 · `Restore pre_task8.bak`）：正式记忆库与伴生库物理级还原

仅当需将正式主库与伴生长期记忆库一并回退至 Task 8 实施前快照时执行：先按 §4.1 停止 `:8790`（确保无活跃 SQLite WAL 句柄），再将现有 `data/memory.sqlite3*` 与 `data/memory_ltm.sqlite3*` 完整归档至 `data/backups/task8_rollback/db_<timestamp>/`，校验 `memory.sqlite3.pre_task8.bak` `PRAGMA integrity_check == 'ok'` 后原子替换回 `data/memory.sqlite3`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, shutil, sqlite3, stat, subprocess, time

pids = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8790", "-sTCP:LISTEN"], text=True, capture_output=True).stdout.split()
assert not pids, f"stop :8790 before Level 4 DB restore; active PIDs: {pids}"

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
snap = studio / "data/backups/memory.sqlite3.pre_task8.bak"
assert snap.is_file() and stat.S_IMODE(snap.stat().st_mode) == 0o444, "missing or non-0444 pre_task8.bak"
with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

stamp = time.strftime("%Y%m%d-%H%M%S")
db_arch = studio / f"data/backups/task8_rollback/db_{stamp}"
db_arch.mkdir(parents=True, exist_ok=True)
for base in ("memory.sqlite3", "memory_ltm.sqlite3"):
    for ext in ("", "-wal", "-shm"):
        f = studio / "data" / f"{base}{ext}"
        if f.exists():
            shutil.move(str(f), str(db_arch / f.name))

tmp_db = studio / "data/.memory.sqlite3.restore"
shutil.copy2(snap, tmp_db)
os.chmod(tmp_db, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
tmp_db.replace(studio / "data/memory.sqlite3")

with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
print("TASK8_LEVEL4_DB_RESTORE_OK", "archived_to=" + str(db_arch.relative_to(studio)))
PY
```

还原后按 §6.1 第 2 步启动生产 `:8790` 并执行 §2 只读巡检确认恢复完成。
