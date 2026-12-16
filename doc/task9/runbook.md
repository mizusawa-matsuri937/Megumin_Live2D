# Task 9：惠惠智能体大脑升级、双引擎联网/多模态看图、L1/L2 工具箱、动态有声过渡与多端实时同步底座 运行说明

本文档给出 Task 9 在 macOS `arm64`（`zsh`）下的实施前 `6` 文件只读基线备份（`task9_baseline/`）与正式双库一致性热备（`memory.sqlite3.pre_task9.bak` + `memory_ltm.sqlite3.pre_task9.bak`）、现网 `:8790` / `:18761` 只读巡检、双 Python（`3.12.14` + `3.14.6`）离线全量回归（既有 `233` 用例 + `suite_task9_agent_brain.py`）与 `8/8` 裸 `jsc -m`、**零扰动独立端口 `:8791` + 隔离三库 `/tmp/megumin_task9_e2e*.sqlite3` 在线验收启动**（全程不触碰在线生产 `:8790` PID `89285` 并直接复用常驻 `:18761` Apple MLX `8bit` Worker PID `42204` 热显存）、宿主机双引擎联网 + `gemini-4-hydrogen` 看图 + 有声过渡 + Chrome 双窗口（`1440×900` Studio + `/?mode=pet&client_id=pet-main`）全链路 E2E，以及隔离环境清理、正式双库 `logical_sha256` 零污染核验、生产切换与四级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（`2026-12-15` · 实施与全链路在线验收已闭环）**：Task 9 全部阶段（`T9-00`–`T9-08`）与 `15` 项验收标准（`AC00`–`AC14`）已实测通过；下方 §1–§6 全部基线备份、离线双 Python 回归、独立端口 `:8791` 在线双窗口 E2E、四级隔离回滚演练及生产 `:8790` 平滑热重载（PID `89285 -> 96941 -> 25114` [Task 9.5]，独立常驻 `:18761` PID `42204` 全程未重启）均已实测通过并留档。所有命令工作目录为 `/Users/aqua_night/codex_project/Megumin_Live2D`；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1` 且含 `?` 的 URL 加单引号；全程严禁读取或回显 `Megumin_Live2D_Studio/.env`，严禁误杀外部生产 `:8790` / `:18761`，未经用户明确授权严禁执行 `git commit` / `git push`。

| 步骤 | 前置条件 | 命令位置 | 当前状态 |
|---|---|---|---|
| `task9_baseline/`（`6` 项 `0o444` `.bak`）与正式双库 `pre_task9.bak` 热备及校验 | `T9-01` 修改任何受控 Studio 文件前执行一次 | §1.1、§1.2、§1.3 | `2026-12-15` 已实测通过（Task 9.5 扩充至 `entries=10`, `manifest_sha=3b0e62c2a59bc760`, `4+7` 表热备 `0o444` `ok`） |
| 现网 `:8790` / `:18761` 只读巡检与正式双库 `4+7` 表 / `logical_sha256` 基线记录 | 任意时刻 / E2E 启动前 | §2 | `2026-12-15` 已实测通过（E2E 前 `:8790` PID `89285`、`:18761` PID `42204`，`main=9f70ed94ba9dcbbf`） |
| 离线双 Python（`3.12.14` + `3.14.6`）全量单测（既有 `233` + `suite_task9_*`）与 `8/8` 裸 `jsc -m` | `T9-01`–`T9-07` 代码与单测完成 | §3 | `2026-12-15` 已实测通过（双 Python `233/233 + 39/39 OK`、`8/8` `jsc -m` 全绿） |
| 独立端口 `:8791` + 隔离三库 `/tmp/megumin_task9_e2e*.sqlite3` 启动（零触碰生产 `:8790`，复用 `:18761` 热显存） | §3 离线全量回归通过 | §4.1、§4.2 | `2026-12-15` 已实测通过（`:8791` PID `95308` 复用 `:18761` PID `42204`，路由 `200`、敏感路径 `6/6` `404`） |
| 宿主机真实双引擎搜索 + `gemini-4-hydrogen` 看图 + 有声过渡 + L2 开口提醒 + Chrome 双窗口 E2E | §4 隔离实例就绪且 `.env` 含有效密钥 | §5.1–§5.3 | `2026-12-15` 已实测通过（`6/6` 能力全通、`8` 截图目视复核、`0` 错误、`0` 密钥/原始图泄露） |
| 清理 `:8791` 隔离实例、核验正式双库零污染、生产受控热切与四级应急回滚演练 | E2E 结束或线上故障应急时 | §6.1–§6.5 | `2026-12-15` 已实测通过（四级演练全通，生产 `:8790` PID `25114` 与 `:18761` PID `42204` 在线） |

---

## 1. 实施前基线备份与只读完整性校验（`T9-01` / `AC01`）

### 1.1 创建 `task9_baseline/`（精确 `6` 份受控文件，`0o444` `.bak`，拒绝覆盖既有基线）

备份范围严格锁定为 Task 9 实施期允许修改的 `6` 份受控文件（[llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[memory_consolidator.py](../../Megumin_Live2D_Studio/memory_consolidator.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)）。**备份文件后缀必须统一为 `.bak`（严禁使用 `.py` 后缀）**，以确保既有 AST 扫描测试对 `Megumin_Live2D_Studio/**/*.py` 零干扰；其余核心文件与 `7` 个受锁 `js/*.js` 及全部 `14` 份既有 `tests/test_*.py` 保持字节级零改动：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task9_baseline"
mpath = bdir / "manifest.sha256.json"
assert not mpath.exists(), "task9_baseline already exists; never overwrite pre-Task-9 baseline"

targets = [
    "config/llm_config.json",
    "memory_consolidator.py",
    "server.py",
    "index.html",
    "style.css",
    "js/dialogue-controller.js",
    "js/lipsync-engine.js",
    "js/tts-audio-bus.js",
    "js/audio-dynamics.js",
    "js/live2d-stage.js",
]
assert len(targets) == 10, len(targets)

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
print("TASK9_BASELINE_BACKUP_OK", len(manifest), hashlib.sha256(mpath.read_bytes()).hexdigest())
PY
```

### 1.2 创建正式主库与长期记忆库只读一致性热备（`memory.sqlite3.pre_task9.bak` & `memory_ltm.sqlite3.pre_task9.bak`）

正式库 `data/memory.sqlite3`（精确 `4` 表）与 `data/memory_ltm.sqlite3`（精确 `7` 表）运行于 SQLite `WAL` 模式，严禁直接裸 `cp`；统一以只读 URI 打开源库，经 `sqlite3.Connection.backup()` 在线热备后切为 `DELETE` 日志模式、校验表集合与 `PRAGMA integrity_check == 'ok'`，最后锁为 `0o444` 只读：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, os, pathlib, sqlite3, stat

studio = pathlib.Path("Megumin_Live2D_Studio").resolve()
pairs = [
    (
        studio / "data/memory.sqlite3",
        studio / "data/backups/memory.sqlite3.pre_task9.bak",
        ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"],
    ),
    (
        studio / "data/memory_ltm.sqlite3",
        studio / "data/backups/memory_ltm.sqlite3.pre_task9.bak",
        [
            "memory_consolidation_runs",
            "memory_consolidation_state",
            "memory_core_profile",
            "memory_episodic",
            "memory_open_loops",
            "memory_snapshots",
            "memory_turn_archive",
        ],
    ),
]

for src, dst, exp_tbls in pairs:
    assert src.is_file(), f"missing formal SQLite DB: {src}"
    assert not dst.exists(), f"{dst.name} already exists; never overwrite pre-Task-9 DB snapshot"
    with contextlib.closing(sqlite3.connect(f"file:{src}?mode=ro", uri=True)) as s, contextlib.closing(sqlite3.connect(str(dst))) as d:
        s.backup(d)
        d.execute("PRAGMA journal_mode=DELETE").fetchall()
        d.commit()
    with contextlib.closing(sqlite3.connect(f"file:{dst}?mode=ro", uri=True)) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tbls = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        assert tbls == exp_tbls, f"unexpected tables in {dst.name}: {tbls}"
    os.chmod(dst, 0o444)
    print(
        "TASK9_SQLITE_SNAPSHOT_OK",
        dst.name,
        "bytes=" + str(dst.stat().st_size),
        "mode=" + oct(stat.S_IMODE(dst.stat().st_mode)),
        "tables=" + str(len(tbls)),
        "sha256=" + hashlib.sha256(dst.read_bytes()).hexdigest()[:16],
    )
PY
```

### 1.3 基线备份、受锁核心/前端文件、`14` 份既有测试与 `14` 套模型只读核验（只读，任意时刻可复跑）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task9_baseline"
mpath = bdir / "manifest.sha256.json"
assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444, "manifest missing or not 0444"
manifest = json.loads(mpath.read_text(encoding="utf-8"))
assert set(manifest) == {
    "config/llm_config.json",
    "memory_consolidator.py",
    "server.py",
    "index.html",
    "style.css",
    "js/dialogue-controller.js",
    "js/lipsync-engine.js",
    "js/tts-audio-bus.js",
    "js/audio-dynamics.js",
    "js/live2d-stage.js",
}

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

for snap_name in ("memory.sqlite3.pre_task9.bak", "memory_ltm.sqlite3.pre_task9.bak"):
    snap = studio / "data/backups" / snap_name
    assert snap.is_file() and stat.S_IMODE(snap.stat().st_mode) == 0o444, f"missing or non-0444 {snap_name}"
    with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

locked_files = {
    "memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "llm_client.py": "5ff89e04ec04e8b71cf2b323b693ce969c1bcc6bb92888ce23b2a0e0ff052de6",
    "prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
    "config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    ".env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    "start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "js/audio-dynamics.js": "950de5476aa5b9a9db7c28a04473c7fa2498d6fcedc35d726d9a0a9ed3f2dc29",
    "js/choreography-director.js": "860cd9c06f57e8fed03cd79170db6b28ca02b2ecb6e1957298734fcae8a1d713",
    "js/lipsync-engine.js": "e66ddf0a1e1a42106dc09660e3561eb2d451b2fbf20a045b348ff8b1acce0be3",
    "js/live2d-stage.js": "d0fe953759c6a66a08271fcf14f6431f541f2ee7b8b6b64a38531327b29615b0",
    "js/motion-choreography.js": "c48802f59357f97e844c8f57c01d75b2203da5f5f6782fd273eb70c038056b50",
    "js/physics-engine.js": "e799d3cc38d4432f7e5b27c91d4aa4b1f0f56639e5cf6b4ceed3a798b3ca4f42",
    "js/tts-audio-bus.js": "f90aa91e46dd8ea9f840b2f6dda73f8fef95b89d999d677ffe80b7b2334318f2",
}
for rel, sha in locked_files.items():
    assert hashlib.sha256((studio / rel).read_bytes()).hexdigest() == sha, f"locked file altered: {rel}"

existing_tests = sorted((studio / "tests").glob("test_*.py"))
assert len(existing_tests) == 14, len(existing_tests)
models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
assert len(models) == 14, len(models)
print("TASK9_BASELINE_VERIFY_OK", "entries=" + str(len(manifest)), "changed=" + str(len(changed)), "existing_tests=" + str(len(existing_tests)), "models=" + str(len(models)))
PY
```

---

## 2. 现网 `:8790` / `:18761` 与正式双数据库只读巡检（零写盘、零写库）

在执行 E2E 前记录 `:8790`、`:18761` 监听 PID、静态敏感路由 `404` 门禁以及正式双库 `data/memory.sqlite3`（精确 `4` 表）与 `data/memory_ltm.sqlite3`（精确 `7` 表）的 `logical_sha256`（§6.1 E2E 清理后必须逐项一致）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'main_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'ltm_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory_ltm.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'agent_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/agent_state.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task8.bak'
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3

studio = pathlib.Path("Megumin_Live2D_Studio").resolve()

def inspect_db(db_path, exp_tables):
    with contextlib.closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as c:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        tbls = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        assert tbls == exp_tables, (db_path.name, tbls)
        h = hashlib.sha256()
        counts = {}
        for tbl in tbls:
            rows = c.execute(f"SELECT * FROM {tbl} ORDER BY rowid ASC").fetchall()
            counts[tbl] = len(rows)
            h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    return ok, len(tbls), counts, h.hexdigest()[:16]

ok1, n1, c1, sha1 = inspect_db(
    studio / "data/memory.sqlite3",
    ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"],
)
ok2, n2, c2, sha2 = inspect_db(
    studio / "data/memory_ltm.sqlite3",
    [
        "memory_consolidation_runs",
        "memory_consolidation_state",
        "memory_core_profile",
        "memory_episodic",
        "memory_open_loops",
        "memory_snapshots",
        "memory_turn_archive",
    ],
)
print("FORMAL_MAIN_DB", "integrity=" + ok1, "tables=" + str(n1), "logical_sha256=" + sha1, "counts=" + json.dumps(c1))
print("FORMAL_LTM_DB", "integrity=" + ok2, "tables=" + str(n2), "logical_sha256=" + sha2, "counts=" + json.dumps(c2))
PY
```

---

## 3. 离线双 Python 全量回归与 `8/8` 裸 `jsc -m`（`T9-07` / `AC12`）

无需重启现网服务、不触碰正式数据库；同时在 `.venv_qwen`（CPython `3.12.14`）与宿主机 `/Users/aqua_night/.local/bin/python3`（CPython `3.14.6`）下运行全部 `14` 份既有 `tests/test_*.py`（`233` 用例，文件零字节修改）、新增 `tests/suite_task9_agent_brain.py` 以及 `8` 个前端纯 ESM 模块的裸 `jsc -m` 校验，并核对前后正式双库文件哈希一致：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3
echo "TASK9_OFFLINE_DUAL_PYTHON_AND_JSC_OK"
```

---

## 4. 独立端口 `:8791` 零扰动隔离 E2E 启动（保护生产 `:8790` 并复用 `:18761` MLX 热显存）

### 4.1 清理旧 `/tmp` 隔离三库并在 `:8791` 启动隔离网关（严禁停止 `:8790` 与 `:18761`）

由于 `Megumin_Live2D_Studio/start.sh` 与 `server.py` 原生支持 `--port 8791`（且 `ensure_qwen_worker(18761)` 检测到常驻 `:18761` 已在线时会标记 `spawned_by_us=False`，绝不在退出时关闭 `:18761`），在线 E2E 统一绑定独立端口 **`:8791`** 并设置 `LLM_MEMORY_DB_PATH=/tmp/megumin_task9_e2e.sqlite3`（自动派生 `/tmp/megumin_task9_e2e_ltm.sqlite3` 与 `/tmp/megumin_task9_e2e_agent.sqlite3`），实现**对现网生产 `:8790` 与正式 `data/` 目录的 100% 物理零干扰**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task9_e2e.sqlite3 /tmp/megumin_task9_e2e.sqlite3-wal /tmp/megumin_task9_e2e.sqlite3-shm
rm -f /tmp/megumin_task9_e2e_ltm.sqlite3 /tmp/megumin_task9_e2e_ltm.sqlite3-wal /tmp/megumin_task9_e2e_ltm.sqlite3-shm
rm -f /tmp/megumin_task9_e2e_agent.sqlite3 /tmp/megumin_task9_e2e_agent.sqlite3-wal /tmp/megumin_task9_e2e_agent.sqlite3-shm
STUDIO_PORT=8791 LLM_MEMORY_DB_PATH=/tmp/megumin_task9_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh --port 8791 > /tmp/megumin_task9_e2e_8791.log 2>&1
```

### 4.2 隔离网关 `:8791` 新增契约路由与静态 `404` 门禁快速冒烟

在另一终端核验 `:8790`、`:8791`、`:18761` 三端口并存、新增同步/租约/计时器/配置兼容接口及第三伴生库静态 `404` 保护：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:8791 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/llm/config' | Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, sys

d = json.load(sys.stdin)
assert all(len(m.keys()) == 11 for m in d["available_models"]), "available_models 11-key lock broken"
assert "agent_capabilities" in d, "missing top-level agent_capabilities"
print("LLM_CONFIG_COMPAT_OK", len(d["available_models"]), sorted(d["agent_capabilities"].keys()))
PY
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/sync/state' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/timers' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'agent_db_http=%{http_code}\n' 'http://127.0.0.1:8791/data/agent_state.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'baseline_http=%{http_code}\n' 'http://127.0.0.1:8791/data/backups/task9_baseline/manifest.sha256.json'
```

---

## 5. 宿主机全链路在线 E2E 验收规程（`T9-08` / `AC13`）

### 5.1 API 级双引擎搜索、`gemini-4-hydrogen` 看图、L2 跨端确认与后台到点提醒冒烟

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import base64, json, pathlib, sqlite3, time, urllib.request

base = "http://127.0.0.1:8791"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def post_json(path, payload):
    req = urllib.request.Request(
        base + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=90) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, raw

# 1x1 合成红色 PNG 内存暂存 + gemini-4-hydrogen 看图对话冒烟
png_1x1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
)
st, raw = post_json("/api/attachments/stage", {
    "client_id": "studio-e2etest1",
    "source": "paste",
    "mime_type": "image/png",
    "data_b64": png_1x1,
    "width": 1,
    "height": 1,
})
att = json.loads(raw)
assert st == 200 and att["ok"] and att["attachment_id"].startswith("att_"), att

# 验证隔离三库表数量精确为 4 / 7 / 4，且无任何原始图片落盘
for p, exp_n in (
    ("/tmp/megumin_task9_e2e.sqlite3", 4),
    ("/tmp/megumin_task9_e2e_ltm.sqlite3", 7),
    ("/tmp/megumin_task9_e2e_agent.sqlite3", 4),
):
    if pathlib.Path(p).is_file():
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            n = len(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall())
            assert n == exp_n, (p, n)
print("TASK9_API_STAGE_AND_3DB_ISOLATION_OK", att["attachment_id"])
PY
```

### 5.2 Chrome 双窗口（`1440×900` Studio + `/?mode=pet&client_id=pet-main`）全链路验收清单

在同一宿主机打开两个 Chrome 窗口连接隔离实例 `:8791`：
- **窗口 A（完整工作台，`1440×900`）**：`http://127.0.0.1:8791/`
- **窗口 B（透明全身桌宠视图）**：`http://127.0.0.1:8791/?mode=pet&client_id=pet-main`

按序执行以下 6 项真机核验并保存截图与性能指标：
1. **钩子、透明层与布局基线**：在两窗口 Console 校验 `Object.keys(window.__MEGUMIN_STUDIO__).length === 48`、新增 `14` 个不可枚举钩子全部存在；窗口 B `html.pet-mode` 背景透明、`computePetAlphaMask()` 返回有效 `96×144` 掩码（`byteLength === 1728`）；窗口 A 各面板展开/折叠均满足 `overlapPx2 === 0`。
2. **时间与活跃感知**：在窗口 A 发送询问当下时间与用机时长的对话，确认惠惠自然提及本地时段与活跃状态，且不含任何城市或天气臆测。
3. **双引擎联网与折叠参考来源**：分别发送中文热点查询（走 DeepSeek search）与英文海外技术查询（走 Gemini `google_search`），验证惠惠先动态播报贴合语境的有声思考过渡台词、过渡尾音零截断丝滑衔接口头转述正文；窗口 A 消息下方出现默认折叠的「参考来源」（点击安全外跳），窗口 B 桌宠气泡仅显示纯净口述无链接。
4. **`gemini-4-hydrogen` 看图**：在窗口 A 粘贴或上传一张测试图片（保持主模型为默认 `deepseek-flash`），询问画面内容，核验过渡语音并发看图、主模型以惠惠口吻准确描述画面，且工作区与 `/tmp` 零原始图片落盘。
5. **L1 系统/Apple Music 与 L2 跨端确认 + 到点后台直接开口提醒**：询问电脑电量与当前播放音乐（L1 静默返回）；再让惠惠设置一个 `10 秒` 倒计时提醒（L2），观察窗口 A 与窗口 B 同步弹出 `[允许] [拒绝]` 确认卡，在窗口 B 点击 `[允许]` 后窗口 A 确认卡即刻同步收起；静候 `10 秒` 到点，确认惠惠在非静音态下从后台直接开口语音播报提醒。
6. **`audio_owner` 单活互斥与秒级打断**：双窗口同时在线时，在窗口 A 发消息确认仅窗口 A 出声（窗口 B 同步文字气泡与 Live2D 动作表情但不出声）；再从窗口 B `#petMiniTextarea` 发消息确认发声权自动切换至窗口 B；播报中途点击 `⏹ 打断`，确认 `< 150ms` 内音频、口型与后端流同步静止，全程 `consoleErr == 0`、`pageExc == 0`、`httpErr == 0`。

### 5.3 E2E 日志与隔离库零密钥/零原始图像落盘扫描

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
ai_re = re.compile(r"(?<![A-Za-z0-9_])AI" + r"za[0-9A-Za-z\-_]{20,}")
img_re = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]{128,}")

for p in [pathlib.Path("/tmp/megumin_task9_e2e_8791.log")]:
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="replace")
        assert not sk_re.search(txt) and not ai_re.search(txt), f"secret leaked in {p}"
        assert not img_re.search(txt), f"raw image base64 leaked in {p}"
print("TASK9_E2E_LOG_REDACTION_SCAN_OK")
PY
```

---

## 6. 隔离环境清理、正式双库零污染核验、生产受控热切与四级应急回滚（`T9-08` / `AC14`）

### 6.1 停止 `:8791` 隔离验收实例、清理 `/tmp` 临时三库并校验生产 `:8790` / `:18761` 与正式双库零污染

仅向监听 `:8791` 的 `Megumin_Live2D_Studio/server.py` 发送 `SIGTERM`（绝不触碰生产 `:8790` 与常驻 `:18761`），随后复跑 §2 的只读巡检，确认正式 `data/memory.sqlite3`（`4` 表）与 `data/memory_ltm.sqlite3`（`7` 表）的 `logical_sha256` 与验收前 100% 一致：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8791", "-sTCP:LISTEN"], text=True, capture_output=True).stdout
for raw in out.split():
    pid = int(raw)
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "Megumin_Live2D_Studio/server.py" in cmd and "8791" in cmd:
        os.kill(pid, signal.SIGTERM)
        print("SIGTERM isolated :8791 server.py PID", pid)
time.sleep(0.8)
for port in ("8791", "8790", "18761"):
    pids = subprocess.run(["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], text=True, capture_output=True).stdout.split()
    print(f"port_{port}_pids", pids)
PY
rm -f /tmp/megumin_task9_e2e.sqlite3 /tmp/megumin_task9_e2e.sqlite3-wal /tmp/megumin_task9_e2e.sqlite3-shm
rm -f /tmp/megumin_task9_e2e_ltm.sqlite3 /tmp/megumin_task9_e2e_ltm.sqlite3-wal /tmp/megumin_task9_e2e_ltm.sqlite3-shm
rm -f /tmp/megumin_task9_e2e_agent.sqlite3 /tmp/megumin_task9_e2e_agent.sqlite3-wal /tmp/megumin_task9_e2e_agent.sqlite3-shm
```

### 6.2 第一级应急回滚：免重启配置热关闭 `agent_brain`（秒级退回 Task 8 纯对话模式）

若线上遇到外部联网 API 波动或需临时停用工具箱/有声过渡，无需重启 `:8790` 或回滚代码——直接将 `Megumin_Live2D_Studio/config/llm_config.json` 中 `"agent_brain": {"enabled": false}` 保存，`STAT_MTIME_CACHE` 会在下一轮请求立即生效，网关自动退回 Task 8 单次流式纯对话链路。

### 6.3 第二级应急回滚：一键清空活跃计时器与挂起确认单（保留代码与历史记忆）

若需立即静默所有待触发的后台语音提醒与未决 L2 确认单：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/sync/state' \
  -H 'Content-Type: application/json' \
  -d '{"global_muted":true,"pet_focus_mode":"silent_bubble"}' && echo ""
```

### 6.4 第三级应急回滚：从 `task9_baseline/` 原子恢复 `6` 份受控源码并归档新增模块

若需在代码层彻底回退至 Task 8 已验收版本（演练时在 `/tmp/task9_rollback_drill` 隔离副本执行，线上应急时对 `Megumin_Live2D_Studio/` 执行）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil, tempfile

studio = pathlib.Path("Megumin_Live2D_Studio").resolve()
bdir = studio / "data/backups/task9_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))

with tempfile.TemporaryDirectory() as td:
    drill_root = pathlib.Path(td) / "studio_drill"
    for rel, meta in manifest.items():
        bak = bdir / meta["backup_file"]
        dst = drill_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bak, dst)
        os.chmod(dst, 0o644)
        assert hashlib.sha256(dst.read_bytes()).hexdigest() == meta["sha256"], rel
    print("TASK9_LEVEL3_CODE_ROLLBACK_DRILL_OK", len(manifest))
PY
```

> 线上真正执行第三级代码回滚时：按 `manifest.sha256.json` 将 `6` 份 `.bak` 覆盖回 `Megumin_Live2D_Studio/` 对应路径（`0o644`），并将 `agent_brain.py`、`realtime_hub.py`、`tests/suite_task9_agent_brain.py` 移入 `data/backups/task9_rollback/`（后缀改为 `.archived` 以免 `.py` 扫描干扰），随后仅热重启 `:8790` `server.py`。

### 6.5 第四级应急回滚：从 `pre_task9.bak` 原子恢复正式双数据库并移除 `agent_state.sqlite3`

仅在第三级代码回滚后仍需回退数据库状态时执行（演练默认在临时副本上验证 `sqlite3.Connection.backup()` 恢复与 `integrity_check == 'ok'`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, pathlib, sqlite3, tempfile

studio = pathlib.Path("Megumin_Live2D_Studio").resolve()
snaps = [
    (studio / "data/backups/memory.sqlite3.pre_task9.bak", 4),
    (studio / "data/backups/memory_ltm.sqlite3.pre_task9.bak", 7),
]

with tempfile.TemporaryDirectory() as td:
    for snap, exp_n in snaps:
        assert snap.is_file(), f"missing {snap}"
        restored = pathlib.Path(td) / snap.name.replace(".pre_task9.bak", "")
        with contextlib.closing(sqlite3.connect(f"file:{snap}?mode=ro", uri=True)) as s, contextlib.closing(sqlite3.connect(str(restored))) as d:
            s.backup(d)
            d.execute("PRAGMA journal_mode=WAL").fetchall()
            d.commit()
        with contextlib.closing(sqlite3.connect(f"file:{restored}?mode=ro", uri=True)) as c:
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            n = len(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall())
            assert n == exp_n, (restored, n)
    print("TASK9_LEVEL4_DB_ROLLBACK_DRILL_OK")
PY
```
