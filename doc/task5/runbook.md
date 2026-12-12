# Task 5：音频零失步口型修复、端到端亚秒级流式对话与 120fps 零 GC 渲染 运行说明

本文档给出 Task 5 在 macOS `arm64`（`zsh`）下的基线备份、只读巡检、离线回归、隔离库 `:8790` 热重载（保留 `:18761` MLX `8bit` Worker）、宿主机真实链路在线验收、生产恢复与分级回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md)、[checklist.md](checklist.md) 使用。

> **当前状态（已完成验收 · `2026-12-12`）**：Task 5 全部 `8` 个阶段（`T5-00`–`T5-07`）与 `14` 项验收标准（`AC00`–`AC13`）已全部实施并通过独立核验（双 Python `3.12.14` / `3.14.6` `137/137` 离线单测、`8/8` 裸 `jsc -m`、E2E 后两项加固闭环、宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` CDP E2E 与 `5` 张实拍截图目视复核）；生产 `:8790`（PID `68390`）与 `:18761`（PID `74371`）恢复在线且正式 `data/memory.sqlite3` 逻辑数据零污染（`logical_sha256=b7557ff6186fdabe` 与 `memory.sqlite3.pre_task5.bak` 一致）。全部回环 `curl` 带 `--noproxy 127.0.0.1`，含 `?` 的 URL 加单引号；任何步骤都不读取 `Megumin_Live2D_Studio/.env`。

| 步骤 | 前置条件 | 命令位置 | 状态 |
|---|---|---|---|
| 修改前基线备份与 SQLite 只读热备 | 实施前一次 | §1.1、§1.2 | 已完成（`14` 份 + 清单 `fc9bbe8b…`；快照 `184320 B` `0o444` `integrity=ok`） |
| 只读巡检 | 任意时刻 | §2 | 已验收通过（随时可只读复检） |
| 离线双 Python + `8` 模块 `jsc -m` | `T5-01..T5-06` 完成 | §3 | 已验收通过（`3.12.14` / `3.14.6` 均 `137/137 OK`，`8/8` 裸 `jsc -m`） |
| 隔离库 `:8790` 热重载 | 离线全绿 | §4 | 已验收通过（已切回生产 `:8790` PID `68390`，`:18761` PID `74371` 零中断） |
| 宿主机真实链路 E2E | §4 已启动隔离实例 | §5 | 已验收通过（`HTML5_MULTITURN` `893.3ms` / `1018.0ms`、`0` 错误/`0` 重叠/`5` 张截图复核） |
| 生产恢复与分级回滚 | E2E 结束或故障时 | §6 | 已恢复生产（§6.2–§6.5 应急备用） |

---

## 1. 修改前基线备份（`T5-00`，已执行）

### 1.1 `14` 份修改前文件与清单（`data/backups/task5_baseline/`）

`2026-12-12` 已执行：先备份 `11` 份源码，随后按 `coordinator` 裁定（board `#9`、`#13`）追加 `3` 份待对齐旧测试。若需在新环境复现（会覆盖同名快照，仅在实施前执行）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil
studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task5_baseline"
bdir.mkdir(parents=True, exist_ok=True)
targets = [
    "server.py", "llm_client.py", "rag_retriever.py", "index.html", "style.css",
    "js/tts-audio-bus.js", "js/lipsync-engine.js", "js/audio-dynamics.js",
    "js/dialogue-controller.js", "js/live2d-stage.js", "js/physics-engine.js",
    "tests/test_tts_low_latency.py", "tests/test_task4_exhausted_and_audio_dynamics.py",
    "tests/test_task2_rag_eval_matrix.py",
]
manifest = {}
for rel in targets:
    assert ".env" not in rel, rel
    dst = bdir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(studio / rel, dst)
    raw = dst.read_bytes()
    manifest[rel] = {"backup_file": dst.name, "bytes": len(raw), "lines": raw.count(b"\n") + (0 if raw.endswith(b"\n") or not raw else 1), "sha256": hashlib.sha256(raw).hexdigest()}
(bdir / "manifest.sha256.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("TASK5_BASELINE_BACKUP_OK:", len(manifest))
PY
```

### 1.2 正式库只读一致性热备（`memory.sqlite3.pre_task5.bak`）

正式库为 WAL 模式（`2026-12-12` 实测存在 `-wal` `94792 B`），禁止裸 `cp`；以只读 URI 打开源库并用 `sqlite3.Connection.backup()` 生成快照，快照转为 `DELETE` 日志模式后设 `0o444`。已执行结果：`184320 B`、`integrity=ok`、SHA-256 `8ff4a8f7edc9f26bd5d7ea61a27ad5367bcb508245b920cbb686c3aab2411842`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, os, pathlib, sqlite3, stat
src = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve()
dst = pathlib.Path("Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task5.bak").resolve()
if dst.exists():
    os.chmod(dst, stat.S_IRUSR | stat.S_IWUSR)
    dst.unlink()
with contextlib.closing(sqlite3.connect(f"file:{src}?mode=ro", uri=True)) as s, contextlib.closing(sqlite3.connect(str(dst))) as d:
    s.backup(d)
    d.execute("PRAGMA journal_mode=DELETE").fetchall()
    d.commit()
with contextlib.closing(sqlite3.connect(f"file:{dst}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
os.chmod(dst, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
print("TASK5_SQLITE_SNAPSHOT_OK", dst.stat().st_size, oct(stat.S_IMODE(dst.stat().st_mode)), hashlib.sha256(dst.read_bytes()).hexdigest())
PY
```

---

## 2. 只读巡检（任意时刻，零写盘、零写库）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8790/data/backups/memory.sqlite3.pre_task5.bak'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0], "max_id", c.execute("SELECT MAX(id) FROM dialogue_turns").fetchone()[0])'
```

预期：两端口均在监听；`backup_http=404`、`env_http=404`；`integrity ok`。记下 `turns` 与 `max_id` 作为 E2E 前基线（§6.1 复核用）。

Phase 2 实施后可额外只读核验流式端点头部（`mock` 与真实模式均会产生一次对话，**仅在 §4 隔离实例上执行**）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -sS -N -D - -X POST -H 'Content-Type: application/json' --data '{"message":"早上好"}' 'http://127.0.0.1:8790/api/chat/stream'
```

预期：响应头含 `Content-Type: application/x-ndjson`、`Cache-Control: no-cache`、`Connection: close`；体为若干 `{"type":"segment",...}` 行后接一行 `{"type":"done",...}`。

---

## 3. 离线回归（`T5-06`，无需启动服务、不触正式库）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
```

注意：含回环 HTTP 桩的用例需要宿主机端口绑定权限（board `#8`），沙盒内失败不代表代码缺陷，须在宿主机复跑后记录。

---

## 4. 隔离库热重载 `:8790`（保留 `:18761` MLX `8bit` Worker）

### 4.1 仅优雅停止 `:8790` 上的 `server.py`

修改 `server.py` / `llm_client.py` / `rag_retriever.py` 或切换 `LLM_MEMORY_DB_PATH` 时需重载 `:8790`；前端文件修改只需浏览器硬刷新。**绝不终止 `:18761` 的 `worker_qwen.py`**：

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
w = subprocess.run(["lsof", "-t", "-nP", "-iTCP:18761", "-sTCP:LISTEN"], text=True, capture_output=True).stdout.split()
print("worker_18761_pids", w)
PY
```

### 4.2 以隔离库启动 E2E 实例（自动复用 `:18761`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task5_e2e.sqlite3 /tmp/megumin_task5_e2e.sqlite3-wal /tmp/megumin_task5_e2e.sqlite3-shm
LLM_MEMORY_DB_PATH=/tmp/megumin_task5_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh > /tmp/megumin_task5_e2e_8790.log 2>&1
```

该命令前台运行（另开终端执行 §5）。离线联调可改用 `LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=/tmp/megumin_task5_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh`。启动后先执行 §2 巡检，确认 `:18761` PID 仍为 `74371`。

---

## 5. 宿主机真实链路在线验收（`T5-07` / `AC13`）

### 5.1 准备

- 独立 Chrome 窗口固定视口 `1440×900`，打开 `http://127.0.0.1:8790/`，DevTools 勾选 Disable cache 并硬刷新；Network 面板保留日志。
- 首次点击任意按钮解锁音频（或以 `--autoplay-policy=no-user-gesture-required` 启动独立验收 Chrome）。
- 在 `💬 AI 对话模式` 确认 `#chkDynamicAudio` 开启、`#masterVolume` `100%`、驱动 `'auto'`。

### 5.2 五轮连续对话与一次打断

| 轮次 | 输入 | 关注点 |
|---|---|---|
| 1 | `惠惠，对着远处的荒野来一发最华丽的爆裂魔法吧！` | `excited/high+chant`（约 `1.14x` 提速）；首段 `clause0a` 快起播；段 `1..K-1` 无缝接续 |
| 2 | `芸芸那种孤零零又好骗的红魔族，随便欺负一下也没人管吧？` | `angry/high+fierce`；高增益段零破音、口型不死撑 |
| 3 | `放完魔法动不了了吧？要我背你回去吗？` | `shy/low+exhausted`；低音量段口型仍清晰开合 |
| 4 | `早安惠惠！今天请你吃奶油酱油烤土豆！` | 日常段；`00_Skill_02` 释放、`0` 红瞳 |
| 5 | `给我讲讲你和阿克婭第一次见面的事情吧，说长一点。` | 播放段 `1` 期间点击打断或立即发送新消息，验证 `0` 死锁、旧音频立即停止、新回合正常起播 |

每轮在 DevTools Console 粘贴以下只读采样脚本（发送前粘贴，返回 Promise 结果）：

```js
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const keys = Object.keys(api).filter((k) => typeof api[k] === 'function');
  if (keys.length !== 40) throw new Error('expected 40 hooks, got ' + keys.length);
  const t0 = performance.now();
  let firstAudibleMs = null;
  let mouthFrames = 0;
  let maxGapMs = 0;
  let lastMouthTs = null;
  const deadline = t0 + 30000;
  while (performance.now() < deadline) {
    const st = api.getAudioState();
    const mouth = api.getMouthParams();
    const now = performance.now();
    if (firstAudibleMs === null && st && st.speaking) firstAudibleMs = now - t0;
    if (mouth && mouth.PARAM_MOUTH_OPEN_Y > 0.02) {
      mouthFrames += 1;
      if (lastMouthTs !== null) maxGapMs = Math.max(maxGapMs, now - lastMouthTs);
      lastMouthTs = now;
    }
    if (firstAudibleMs !== null && st && !st.speaking && now - t0 > firstAudibleMs + 1500) break;
    await new Promise((r) => setTimeout(r, 16));
  }
  return { firstAudibleMs, mouthFrames, maxMouthGapMs: maxGapMs, audio: api.getAudioDynamicsState() };
})();
```

判定（`AC13`）：`firstAudibleMs < 1000`（从脚本启动到发送需立即衔接，或以 Network 中 `/api/chat/stream` 请求发起时刻为 `t0` 校正）；有声期间 `maxMouthGapMs` 不出现 `>= 1300ms` 的冻结空窗；Network 中聊天请求为 `/api/chat/stream`（非 `/api/chat`）；Console `0` error、Network `0` 失败请求。

### 5.3 布局与日志收尾检查

```js
(() => {
  const r = (el) => (el ? el.getBoundingClientRect() : null);
  const ov = (a, b) => (!a || !b ? 0 : Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)));
  const sub = r(document.getElementById('stageSubtitleBar'));
  const overlapPx2 = ov(sub, r(document.getElementById('telemetryCard'))) + ov(sub, r(document.querySelector('.hud-bottom-right'))) + ov(sub, r(document.getElementById('overlayPill')));
  return { viewport: [window.innerWidth, window.innerHeight], overlapPx2 };
})();
```

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
grep -c 'sk-' /tmp/megumin_task5_e2e_8790.log Megumin_Live_Playground/logs/worker_qwen.log || true
lsof -nP -iTCP:18761 -sTCP:LISTEN
```

预期：视口 `[1440, 900]`、`overlapPx2 === 0`；日志 `sk-` 计数 `0`；`:18761` PID 仍为 `74371`。截图保存在 `verifier` 会话目录，并在 [checklist.md](checklist.md) `AC13` 以 `Screenshot: <abs path> | <description>` 登记。

---

## 6. 生产恢复与分级回滚

### 6.1 E2E 结束：恢复生产 `:8790` 并证明零污染

1. 按 §4.1 停止隔离实例（保留 `:18761`）。
2. 清理临时库并以正式配置拉起生产实例：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task5_e2e.sqlite3 /tmp/megumin_task5_e2e.sqlite3-wal /tmp/megumin_task5_e2e.sqlite3-shm
./Megumin_Live2D_Studio/start.sh > /tmp/megumin_studio_8790_prod.log 2>&1
```

3. 另开终端执行 §2 巡检：`turns` / `max_id` 必须等于 E2E 前记录值，`integrity ok`，`:18761` PID 不变。

### 6.2 第一级：UI 旁路（零重启）

动态音频听感异常时在工作台取消 `#chkDynamicAudio` 并把 `#masterVolume` 拨回 `100%`（或 Console 执行 `window.__MEGUMIN_STUDIO__.setDynamicAudioEnabled(false); window.__MEGUMIN_STUDIO__.setMasterVolume(1.0);`）；输出驱动异常时执行 `window.__MEGUMIN_STUDIO__.setAudioOutputDriver('html5')`。

### 6.3 第二级：按文件回退到 Task 4 基线

单个模块回归时，仅还原该文件（示例为 `js/lipsync-engine.js`；同目录临时文件 + 原子 `mv`，前端文件还原后硬刷新浏览器，Python 文件还原后按 §4.1 重载 `:8790`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
cp -p Megumin_Live2D_Studio/data/backups/task5_baseline/js__lipsync-engine.js.bak Megumin_Live2D_Studio/js/.lipsync-engine.js.rollback
mv Megumin_Live2D_Studio/js/.lipsync-engine.js.rollback Megumin_Live2D_Studio/js/lipsync-engine.js
```

注意：音频三件套（`tts-audio-bus.js`、`lipsync-engine.js`、`audio-dynamics.js`）与 `dialogue-controller.js` 之间有 §2.4 接口依赖，回退其一时应一并回退其余三份。

### 6.4 第三级：整体还原 Task 4 基线（含测试与可选正式库）

先按 §4.1 停止 `:8790`，再按清单校验并原子还原全部 `14` 份文件、删除 Task 5 新增测试；`RESTORE_DB` 段仅在确需回退正式库时把 `False` 改为 `True`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, shutil, sqlite3, stat
studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task5_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    assert hashlib.sha256(bak.read_bytes()).hexdigest() == meta["sha256"], f"checksum mismatch {bak}"
    dst = studio / rel
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copy2(bak, tmp)
    tmp.replace(dst)
extra = studio / "tests/test_task5_streaming_and_zero_desync.py"
if extra.is_file():
    extra.unlink()
RESTORE_DB = False
if RESTORE_DB:
    snap = studio / "data/backups/memory.sqlite3.pre_task5.bak"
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
print("TASK5_FULL_RESTORE_OK", len(manifest), "restore_db=", RESTORE_DB)
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
```

预期：`TASK5_FULL_RESTORE_OK 14`，随后 `Ran 119 tests ... OK`（回到 Task 4 基线）；再按 §6.1 第 2 步拉起生产实例。

### 6.5 第四级：双服务冷重启

仅当 `:18761` 本身异常时执行（会丢失 MLX 热显存，重新加载约需数十秒，估算值）：参照 [doc/task4/runbook.md](../task4/runbook.md) §6.4 的双进程优雅终止脚本，再执行 `./Megumin_Live2D_Studio/start.sh`。
