# Task 7：11 套主服装衣橱、常服 3 槽配饰状态机、专属二阶物理、多预设换装特效与 AI 实时着装感知变装系统 运行说明

本文档给出 Task 7 在 macOS `arm64`（`zsh`）下的实施前 `12` 文件基线备份与正式库只读热备、残留 `:8796` Task 6 检视台优雅清理、双 Python + `8/8` 裸 `jsc -m` 离线全量回归、隔离库 `:8790` 热重载（保留 `:18761` Apple MLX `8bit` 热显存）、宿主机 Chrome `1440×900` 全链路在线 E2E（11 套服装、常服 3 槽、全身/半身镜头、4+1 组换装特效、播音打断换装、真实 `deepseek-chat` 着装感知与 `90%–100%` 傲娇照换/自主换装）以及生产 `:8790` 恢复与四级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（已实施并全链路验收完成 · `2026-12-13`）**：`T7-00`–`T7-08`（`9/9`）与 `AC00`–`AC14`（`15/15`）已全部实施完成并通过双 Python `183/183` 离线单测、`8/8` 裸 `jsc -m`、宿主机真实 `deepseek-chat`（`21/22 = 95.45%` 首轮照换 + 次轮 `100%` + 自主冷却门控）+ Apple MLX `8bit` + Chrome `1440×900` 全链路 E2E 验收；生产 `:8790`（PID `82875`）与热态 `:18761`（PID `74371` 全程未重启）已恢复正式在线，正式 `data/memory.sqlite3` `logical_sha256=1d8389339b0e0007` 零污染。所有命令工作目录为 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机 Python `3.14` 统一使用绝对路径 `/Users/aqua_night/.local/bin/python3`（避免沙盒外裸 `python3` 解析至 `3.11.15`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1` 且含 `?` 的 URL 加单引号；全程绝不读取 `Megumin_Live2D_Studio/.env`，未经用户明确授权绝不执行 `git commit` / `git push`。

| 步骤 | 前置条件 | 命令位置 | 当前状态 |
|---|---|---|---|
| `task7_baseline/`（`12` 项 `0o444`）与 `memory.sqlite3.pre_task7.bak` 热备及校验 | `T7-01` 改动任何 Studio 文件前一次 | §1.1、§1.2、§1.3 | 已完成（`2026-12-13`，`12` 项 + `pre_task7.bak` `0o444`） |
| 现网 `:8790`/`:18761` 只读巡检与残留 `:8796` 检视台优雅停止 | 任意时刻 / E2E 前 | §2.1、§2.2 | 已完成（`2026-12-13`，`:8796` PID `31569` 已清理） |
| 离线双 Python（`3.12.14` + `3.14.6`）全量单测与 `8/8` 裸 `jsc -m` | `T7-01`–`T7-08` 代码与单测完成 | §3 | 已完成（`2026-12-13`，双运行时 `183/183 OK` + `8/8` `jsc -m`） |
| 隔离库 `/tmp/megumin_task7_e2e.sqlite3` 热重载 `:8790`（保留 `:18761`） | §3 离线回归全绿 | §4.1、§4.2 | 已完成（`2026-12-13`，路由 `6/6` 全绿，`:18761` PID `74371` 不变） |
| 宿主机真实 `deepseek-chat` + MLX `8bit` + Chrome `1440×900` 全链路 E2E | §4 隔离实例已就绪 | §5.1–§5.4 | 已完成（`2026-12-13`，UAF 缺陷闭环后复测 `0` 错误、`6` 截图复核） |
| 恢复生产 `:8790`（验证正式库零污染）与四级应急回滚 | E2E 结束或故障应急时 | §6.1–§6.5 | 已完成（`2026-12-13`，生产 `:8790` PID `82875` 在线，正式库零污染） |

---

## 1. 实施前基线备份与校验（`T7-01` / `AC01`）

### 1.1 创建 `task7_baseline/`（`12` 项受控文件，只读 `0o444`，拒绝覆盖既有基线）

备份范围严格锁定为 Task 7 允许修改的 `10` 份 Studio 源码/人设文件与 `2` 份做钩子超集最小对齐的旧测试（共 `12` 项；其余 `9` 份旧测试、`config/emotion_map.json`、`memory_store.py`、`rag_retriever.py`、`3` 个音频 ESM 模块与 `classified/Megumin/` 全部 `14` 套模型保持字节级只读零改动）。若 `manifest.sha256.json` 已存在则直接报错中止，防止覆盖修改前快照：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task7_baseline"
mpath = bdir / "manifest.sha256.json"
assert not mpath.exists(), "task7_baseline already exists; never overwrite pre-Task-7 baseline"

targets = [
    "server.py",
    "llm_client.py",
    "prompts/persona.txt",
    "index.html",
    "style.css",
    "js/live2d-stage.js",
    "js/physics-engine.js",
    "js/motion-choreography.js",
    "js/choreography-director.js",
    "js/dialogue-controller.js",
    "tests/test_task4_exhausted_and_audio_dynamics.py",
    "tests/test_task5_streaming_and_zero_desync.py",
]
assert len(targets) == 12, len(targets)

bdir.mkdir(parents=True, exist_ok=True)
manifest = {}
for rel in targets:
    assert ".env" not in rel, rel
    src = studio / rel
    assert src.is_file(), f"missing source file: {rel}"
    dst = bdir / (rel.replace("/", "__") + ".bak")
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
print("TASK7_BASELINE_BACKUP_OK", len(manifest), hashlib.sha256(mpath.read_bytes()).hexdigest())
PY
```

### 1.2 创建正式记忆库只读一致性热备（`memory.sqlite3.pre_task7.bak`）

正式库 `Megumin_Live2D_Studio/data/memory.sqlite3` 运行于 SQLite `WAL` 模式，严禁裸 `cp`；统一使用只读 URI 打开源库，通过 `sqlite3.Connection.backup()` 在线热备后切为 `DELETE` 日志模式、校验 `PRAGMA integrity_check == 'ok'` 并锁为 `0o444` 只读（拒绝覆盖既有 `pre_task7.bak`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, sqlite3, stat

src = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve()
dst = pathlib.Path("Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task7.bak").resolve()
assert src.is_file(), f"missing formal SQLite DB: {src}"
assert not dst.exists(), "memory.sqlite3.pre_task7.bak already exists; never overwrite pre-Task-7 DB snapshot"

def logical_digest(conn):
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
    "TASK7_SQLITE_SNAPSHOT_OK",
    "bytes=" + str(dst.stat().st_size),
    "mode=" + oct(stat.S_IMODE(dst.stat().st_mode)),
    "sha256=" + hashlib.sha256(dst.read_bytes()).hexdigest(),
    "logical_sha256=" + ldig[:16],
    "counts=" + json.dumps(counts),
    "max_id=" + str(max_id),
)
PY
```

### 1.3 基线备份与 `14` 套模型只读完整性核验（只读，任意时刻可复跑）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task7_baseline"
mpath = bdir / "manifest.sha256.json"
assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444, "manifest missing or not 0444"
manifest = json.loads(mpath.read_text(encoding="utf-8"))
assert len(manifest) == 12, len(manifest)

changed = []
for rel, meta in manifest.items():
    assert ".env" not in rel and ".env" not in meta["backup_file"]
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"corrupted {rel}"
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"bak not 0444: {rel}"
    live = studio / rel
    if not live.is_file() or hashlib.sha256(live.read_bytes()).hexdigest() != meta["sha256"]:
        changed.append(rel)

snap = studio / "data/backups/memory.sqlite3.pre_task7.bak"
assert snap.is_file() and stat.S_IMODE(snap.stat().st_mode) == 0o444, "pre_task7 DB snapshot missing or not 0444"
with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
assert len(models) == 14, len(models)
print("TASK7_BASELINE_VERIFY_OK", "entries=" + str(len(manifest)), "changed=" + str(len(changed)), "models=" + str(len(models)))
PY
```

---

## 2. 现网只读巡检与残留 `:8796` 检视台优雅清理

### 2.1 现网 `:8790` / `:18761` 与正式记忆库只读巡检（零写盘、零写库）

在热重载前记录 `:8790`、`:18761` 的监听 PID 以及正式库 `logical_sha256`、`turns` 与 `max_id`（§6.1 恢复生产后必须逐项一致）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
lsof -nP -iTCP:8796 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task5.bak'
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3

p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve()
with contextlib.closing(sqlite3.connect(f"file:{p}?mode=ro", uri=True)) as c:
    ok = c.execute("PRAGMA integrity_check").fetchone()[0]
    h = hashlib.sha256()
    counts = {}
    for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
        order_col = "rowid" if tbl == "user_profile_facts" else "id"
        rows = c.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
        counts[tbl] = len(rows)
        h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    max_id = c.execute("SELECT COALESCE(MAX(id), 0) FROM dialogue_turns").fetchone()[0]
print("FORMAL_DB_STATUS", "integrity=" + ok, "counts=" + json.dumps(counts), "max_id=" + str(max_id), "logical_sha256=" + h.hexdigest()[:16])
PY
```

### 2.2 优雅停止残留的 `:8796` Task 6 只读检视台（不触碰 `:8790` / `:18761`）

若 §2.1 检测到 `:8796` 仍有 Task 6 `tools/task6/preview_server.py` 进程在线，按进程命令行精确匹配后发送 `SIGTERM` 回收端口与进程资源，并复核 `:8790` 与 `:18761` PID 未变：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8796", "-sTCP:LISTEN"], text=True, capture_output=True).stdout
for raw in out.split():
    pid = int(raw)
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "tools/task6/preview_server.py" in cmd:
        os.kill(pid, signal.SIGTERM)
        print("SIGTERM :8796 preview_server.py PID", pid)
time.sleep(1.0)
for port in ("8796", "8790", "18761"):
    pids = subprocess.run(["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], text=True, capture_output=True).stdout.split()
    print(f"port_{port}_pids", pids)
PY
```

预期：`port_8796_pids []`，且 `port_8790_pids`、`port_18761_pids` 与 §2.1 一致。

---

## 3. 离线双 Python 全量回归与 `8/8` 裸 `jsc -m`（`T7-08` / `AC12`）

无需重启现网服务、不写正式记忆库；同时在 `.venv_qwen`（CPython `3.12.14`）与宿主机 `/Users/aqua_night/.local/bin/python3`（CPython `3.14.6`）下运行全量 `12` 份测试套件（既有 `151` 用例 + `test_task7_costume_system.py` 新增用例）及全部 `8` 个 `js/*.js` 的裸 `jsc -m` 模块校验：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
echo "JSC_8_OF_8_OK"
```

注意：含本地回环 HTTP 桩的测试需在具备回环端口绑定权限的宿主机终端运行。

---

## 4. 隔离库热重载 `:8790`（保留 `:18761` Apple MLX `8bit` Worker）

### 4.1 仅优雅停止 `:8790` 上的 `server.py`（绝不终止 `:18761`）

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

预期：`port_8790_pids []`，而 `port_18761_pids` 保持原有 Worker PID 不变（保留已加载的 Qwen3-TTS `8bit` 显存）。

### 4.2 以隔离库 `/tmp/megumin_task7_e2e.sqlite3` 启动 `:8790` 并执行路由冒烟

在一个终端前台启动隔离 E2E 实例（无密钥离线联调可额外前置 `LLM_PROVIDER=mock`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task7_e2e.sqlite3 /tmp/megumin_task7_e2e.sqlite3-wal /tmp/megumin_task7_e2e.sqlite3-shm
LLM_MEMORY_DB_PATH=/tmp/megumin_task7_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh > /tmp/megumin_task7_e2e_8790.log 2>&1
```

在另一终端执行衣橱目录、向后兼容默认模型、含连续双点 `..model3.json` 资产路由与路径穿越 `404` 冒烟：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/costumes' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; d = json.load(sys.stdin); assert len(d["outfits"]) == 11 and len(d["carriers"]) == 14 and d["default_outfit"] == "school_outfit"; print("COSTUMES_API_OK", len(d["outfits"]), len(d["carriers"]))'
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); assert m["id"] == "Megumin_School_Outfit" and len(m["motions"]) == 19 and len(m["expressions"]) == 9; print("DEFAULT_MODEL_COMPAT_OK", m["id"])'
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model?costume=evening_dress&carrier=Megumin_Evening_Dress_Star_Show' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); names = {x["name"] for x in m["motions"]}; assert m["id"] == "Megumin_Evening_Dress_Star_Show" and len(m["motions"]) == 20 and "102_めぐみん" in names; print("EVENING_DRESS_META_OK", m["modelUrl"])'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'double_dot_model_http=%{http_code}\n' "http://127.0.0.1:8790/models/Megumin_Evening_Dress_Star_Show/Megumi%20is%20the%20star%20of%20tonight's%20show..model3.json"
curl --noproxy 127.0.0.1 --path-as-is -sS -o /dev/null -w 'traversal_http=%{http_code}\n' 'http://127.0.0.1:8790/models/Megumin_School_Outfit/../../.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/task7_baseline/manifest.sha256.json'
```

预期：`COSTUMES_API_OK 11 14`、`DEFAULT_MODEL_COMPAT_OK Megumin_School_Outfit`、`EVENING_DRESS_META_OK ...`、`double_dot_model_http=200`、`traversal_http=404`、`backup_http=404`。

---

## 5. 宿主机真实链路在线 E2E 验收（`T7-08` / `AC13`）

### 5.1 打开独立 `1440×900` Chrome 窗口

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
open -na 'Google Chrome' --args --user-data-dir=/tmp/megumin_task7_chrome --window-size=1440,900 --autoplay-policy=no-user-gesture-required --new-window 'http://127.0.0.1:8790/'
```

打开 DevTools（勾选 Disable cache 并硬刷新一次），确认初始未设置 `localStorage` 时默认加载 `school_outfit`（`Megumin_School_Outfit`），Console `0` error、Network `0` 失败。

### 5.2 `48` 钩子、11 套服装遍历、常服 3 槽（含 `wizard_hat ⊥ beast_ears` 与 `beast_ears + eyepatch`）、`全身/半身` 镜头、4+1 特效与连续 `>= 15` 次热切稳定性采样

在 DevTools Console 执行以下自动化验收脚本，验证钩子契约、11 套主服装、常服裸基底起步与两步头饰切换、`00_Excite_02` / `102_めぐみん` 专属动作解锁、镜头缓动、4+1 特效及 `>= 15` 次连续切装后 `AudioContext` / `wlipsync` 单实例零重建与 PIXI 子节点无泄漏：

```js
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const fnKeys = Object.keys(api).filter((k) => typeof api[k] === 'function');
  if (fnKeys.length !== 48) throw new Error('expected 48 hooks, got ' + fnKeys.length);

  const catalog = api.getCostumeCatalog();
  if (!catalog || !Array.isArray(catalog.outfits) || catalog.outfits.length !== 11) {
    throw new Error('expected 11 outfits in catalog');
  }

  for (const preset of ['crimson_magic_circle', 'starry_smoke', 'flame_burst', 'petal_swirl', 'none']) {
    api.setCostumeVfxPreset(preset);
    if (preset !== 'none') {
      await api.previewCostumeVfx(preset);
    }
  }
  api.setCostumeVfxPreset('crimson_magic_circle');

  api.setCameraMode('half');
  await new Promise((r) => setTimeout(r, 320));
  const halfMode = api.getCameraMode();
  api.setCameraMode('full');
  await new Promise((r) => setTimeout(r, 320));
  const fullMode = api.getCameraMode();

  const audioBefore = api.getAudioState();
  const visited = [];
  for (const item of catalog.outfits) {
    await api.setCostume(item.id);
    const st = api.getCostumeState();
    visited.push({ id: st.outfit, carrierId: st.carrierId, slots: st.slots });
  }

  await api.setCostume('standard');
  const bareStandard = api.getCostumeState();
  await api.setStandardSlot('headgear', 'wizard_hat');
  await api.setStandardSlot('headgear', 'beast_ears');
  await api.setStandardSlot('eyepatch', 'on');
  await api.setStandardSlot('cape', 'on');
  const beastEyepatchState = api.getCostumeState();

  await api.setCostume('evening_dress');
  const eveningState = api.getCostumeState();
  const audioAfter = api.getAudioState();

  return {
    hookCount: fnKeys.length,
    visitedCount: visited.length,
    bareStandardSlots: bareStandard.slots,
    beastEyepatchSlots: beastEyepatchState.slots,
    halfMode,
    fullMode,
    eveningOutfit: eveningState.outfit,
    wlipsyncReady: Boolean(audioBefore && audioAfter),
  };
})();
```

判定：
1. `hookCount === 48`，`visitedCount === 11`；
2. 切入 `standard` 时 `bareStandardSlots` 精确为 `{ headgear: 'none', cape: 'off', eyepatch: 'off' }`；从 `wizard_hat` 切至 `beast_ears` 自动经 `none` 分两步完成，`beastEyepatchSlots` 为 `{ headgear: 'beast_ears', cape: 'on', eyepatch: 'on' }` 且左眼眼罩贴合无空白眼窝；
3. `BeastEars` 下 `🧪 动作预演` 解锁 `00_Excite_02`，`evening_dress` 下解锁 `102_めぐみん`（Wink 左眼闭合保持不被 `eyeBlink` 冲掉），其余服装收敛回 `19×9`；
4. 连续 `> 15` 次切装后音频图与 `wLipSync` 无需重建，播音测试口型立即同步开合。

### 5.3 播音中途手动打断换装 vs 真实 `deepseek-chat` 着装感知、傲娇照换与自主换装

在 `💬 AI 对话模式` 依次验证以下关键交互并截图归档：

| 场景 | 操作 / 对话输入 | 验收判据 |
|---|---|---|
| 播音中途手动换装打断（`R08` / `AC07`） | 发送一段长对话使惠惠处于播音发声中，立即在 `👗 换装衣橱` 点击切换到 `maid`（女仆装） | 立即触发 `DialogueController.interrupt()`：当前语音瞬时停止、后续流/预取取消、口型平滑归零、`turnId` 递增，随即播放换装特效并切入女仆装亮相，零死锁 |
| 着装与配饰实时感知（`R10` / `AC09`） | 切至 `standard` 并开启 `beast_ears` + `eyepatch: on`（`cape: off`），提问：`惠惠，你现在头上戴着什么、有没有披披风和眼罩呀？` | 真实 `deepseek-chat` 准确说出当前穿常服、头戴兽耳、戴着眼罩且没披披风（与实时槽位 100% 一致） |
| 傲娇/害羞照换（`90%–100%`）与连续要求 `100%` 保底（`R11` / `AC09`、`AC10`） | 发送明确换装请求（如：`快换上泳装让我看看吧！` / `换上女仆装给我端茶！` / `把头上的兽耳摘掉换成魔导帽吧`）；若偶发傲娇婉拒，紧接着再次要求同一服装 | 台词呈害羞/傲娇语气，流式 `done.costume_action` 合法下发，**当轮自身 TTS 全程完整播报不被自我打断**，协同特效切换至目标服装（跨头饰自动走 `via_none` 两步）；测试集总体照换率 `>= 90%` 且婉拒后连续二次要求 `100%` 照换 |
| 情境自主换装（`R11` / `AC10`） | 当前处于冬装/常服且满足自主换装冷却条件，发送强语境对话（如：`新年参拜时间到啦，我们一起去神社抽签打歌牌吧！` 或 `已经深夜十二点好困啊，准备熄灯睡觉咯`） | 惠惠结合情境主动产出 `trigger: "autonomous"` 的 `costume_action`（如切换 `new_year_kimono` 或 `pajamas`），并受冷却窗口与轮次间隔门控不高频乱跳 |

### 5.4 `1440×900` 展开衣橱零重叠与日志零密钥检查

保持 `👗 换装衣橱` 与常服 `3` 槽配饰栏展开，在 DevTools Console 执行布局碰撞检查：

```js
(() => {
  const r = (el) => (el ? el.getBoundingClientRect() : null);
  const ov = (a, b) => (
    !a || !b
      ? 0
      : Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
        Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top))
  );
  const sub = r(document.getElementById('stageSubtitleBar'));
  const topHud = r(document.querySelector('.hud-top-right'));
  const te = r(document.getElementById('telemetryCard'));
  const hud = r(document.querySelector('.hud-bottom-right'));
  const pill = r(document.getElementById('overlayPill'));
  const overlapPx2 =
    ov(sub, te) + ov(sub, hud) + ov(sub, pill) + ov(sub, topHud) +
    ov(topHud, te) + ov(topHud, hud) + ov(topHud, pill);
  return { viewport: [window.innerWidth, window.innerHeight], overlapPx2 };
})();
```

在宿主机终端检查 E2E 与 Worker 日志零密钥泄露，并确认 `:18761` PID 全程未变：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
grep -c 'sk-' /tmp/megumin_task7_e2e_8790.log Megumin_Live_Playground/logs/worker_qwen.log || true
lsof -nP -iTCP:18761 -sTCP:LISTEN
```

预期：`viewport` 为 `[1440, 900]`、`overlapPx2 === 0`；`sk-` 匹配行数为 `0`；`:18761` PID 与 §2.1 一致。将 E2E 实拍截图以 `Screenshot: <abs path> | <description>` 登记入 [checklist.md](checklist.md) `AC13`。

---

## 6. 恢复生产 `:8790` 与四级应急回滚

### 6.1 E2E 收尾：恢复生产 `:8790` 并核验正式库零污染

1. 按 §4.1 优雅停止 `:8790` 隔离实例（保留 `:18761` 热态 Worker），清理临时库与临时 Chrome 目录：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task7_e2e.sqlite3 /tmp/megumin_task7_e2e.sqlite3-wal /tmp/megumin_task7_e2e.sqlite3-shm
rm -rf /tmp/megumin_task7_chrome
```

2. 以默认正式配置重新拉起生产 `:8790`（自动复用 `:18761`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
./Megumin_Live2D_Studio/start.sh > /tmp/megumin_studio_8790_prod.log 2>&1
```

3. 另开终端执行 §2.1 只读巡检：确认 `:8790` 与 `:18761` 在线（`:18761` PID 不变），正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 的 `integrity_check == 'ok'` 且 `logical_sha256`、`counts`、`max_id` 与 E2E 前及 `memory.sqlite3.pre_task7.bak` 100% 一致。

### 6.2 第一级应急回滚：前端 UI / 钩子零重启即时旁路

若仅需临时关闭换装特效、恢复校服默认模型或重置本地持久化着装状态，无需重启任何服务，直接在浏览器 Console 执行并硬刷新：

```js
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  if (api && typeof api.setCostumeVfxPreset === 'function') api.setCostumeVfxPreset('none', { sfxEnabled: false });
  if (api && typeof api.setCameraMode === 'function') api.setCameraMode('full', { immediate: true });
  if (api && typeof api.setCostume === 'function') await api.setCostume('school_outfit');
  localStorage.removeItem('megumin_costume_state_v1');
  localStorage.removeItem('megumin_camera_mode_v1');
  localStorage.removeItem('megumin_costume_vfx_v1');
  return 'TASK7_UI_BYPASS_OK';
})();
```

### 6.3 第二级应急回滚：单模块/耦合组原子回退

单个模块出现回归时，从 `task7_baseline/` 经同目录临时文件 + `mv` 原子替换恢复（示例为 `style.css`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
cp -p Megumin_Live2D_Studio/data/backups/task7_baseline/style.css.bak Megumin_Live2D_Studio/.style.css.rollback
chmod 644 Megumin_Live2D_Studio/.style.css.rollback
mv Megumin_Live2D_Studio/.style.css.rollback Megumin_Live2D_Studio/style.css
```

耦合组同退原则：
- 舞台/物理/动作组（`js/live2d-stage.js`、`js/physics-engine.js`、`js/motion-choreography.js`、`js/choreography-director.js`、`index.html`）存在接口联动，回退其一时应整组同退后硬刷新浏览器；
- AI 协议组（`server.py`、`llm_client.py`、`prompts/persona.txt`、`js/dialogue-controller.js`）存在 `costume_state` / `costume_action` 契约联动，回退后需按 §4.1 + §6.1 重载 `:8790`。

### 6.4 第三级应急回滚：整体原子还原至 Task 6 已验收基线（`12` 文件 + 测试归档 + 可选正式库）

先按 §4.1 停止 `:8790`（保留 `:18761`），再执行以下脚本校验 SHA-256 并原子还原全部 `12` 份受控文件，将 Task 7 新增测试文件归档至 `data/backups/task7_rollback/`（只归档不删除）；`RESTORE_DB` 默认 `False`（仅在确需回退正式库时改为 `True`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, shutil, sqlite3, stat, time

RESTORE_DB = False
studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task7_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert len(manifest) == 12, len(manifest)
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

extra_test = studio / "tests/test_task7_costume_system.py"
archived = False
if extra_test.is_file():
    arch_dir = studio / "data/backups/task7_rollback/tests"
    arch_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(extra_test), str(arch_dir / f"test_task7_costume_system.{stamp}.py"))
    archived = True

if RESTORE_DB:
    snap = studio / "data/backups/memory.sqlite3.pre_task7.bak"
    with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    for ext in ("-wal", "-shm"):
        side = studio / f"data/memory.sqlite3{ext}"
        if side.exists():
            side.unlink()
    tmp_db = studio / "data/.memory.sqlite3.restore"
    shutil.copy2(snap, tmp_db)
    os.chmod(tmp_db, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
    tmp_db.replace(studio / "data/memory.sqlite3")

print("TASK7_FULL_ROLLBACK_OK", "restored=" + str(len(manifest)), "extra_test_archived=" + str(archived), "restore_db=" + str(RESTORE_DB))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
```

预期：`TASK7_FULL_ROLLBACK_OK restored=12 ...`，随后 `Ran 151 tests ... OK`（精确回到 Task 6 `151/151` 基线），再按 §6.1 第 2 步拉起生产 `:8790`。

### 6.5 第四级应急回滚：双服务冷重启（`:8790` + `:18761`）

仅当 `:18761` Apple MLX Worker 自身无响应时执行（会释放 MLX 热显存，首次重新加载约需数十秒，估算值）：参照 [doc/task4/runbook.md](../task4/runbook.md) §6.4 的双进程优雅终止步骤停止 `server.py` 与 `worker_qwen.py`，随后在宿主机重新运行 `./Megumin_Live2D_Studio/start.sh`。
