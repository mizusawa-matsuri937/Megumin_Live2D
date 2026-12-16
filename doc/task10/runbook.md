# Task 10：惠惠 macOS 原生悬浮桌宠壳、混合分层看屏感知（L0–L3）、事件主动吐槽、抽象习惯沉淀与 EventKit 系统日程桥接 运行说明

本文档封装 Task 10 在 Apple Silicon macOS（`arm64`，`macOS 26.5.1`，`zsh`）下的实施前只读基线备份（`task10_baseline/`）、`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（`Xcode 26.6`）原生 `.app` 编译打包与签名、macOS 26 TCC（屏幕录制 / 日历 / 提醒事项）授权与重编译 `CDHash` 排障、**全程零中断在线生产 `:8790`（PID `89285`）并复用常驻 `:18761`（PID `42204`）的独立端口 `:8791`（`MEGUMIN_STUDIO_PORT=8791`）+ `/tmp` 隔离三库真机 E2E 规程**、隔离实例清理核验及四级应急回滚步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（实施与归档收口态 · `2026-12-15`）**：Task 10 全部 `T10-00..T10-09` 已实施完成，[checklist.md](checklist.md) `AC00..AC13` 与 `AC15` 共 `15/16` 项已实测勾选 `[x]`，仅 `AC14` 保持 `- [ ]`（部分通过：`:8791` 自动化 E2E 有效 `28/30`、`layer == 25` 探针、`SIGTERM`/`SIGINT` 优雅退出与 `4/4` 截图目视均通过，保留 `3` 项上游 `gemini-4-hydrogen` 超时/EventKit TCC 授权/交互式桌面人工子项待复核）。现役在线生产进程为 **`:8790`（PID `25114`，Task 9.5 热重载升级并已免重启热提供 `T10-02` 前端）** 与 **`:18761`（PID `42204`）**（注：规划期文档曾记旧 PID `89285`）。**最高安全红线**：全程严禁读取或回显 `Megumin_Live2D_Studio/.env`；未经授权严禁执行 `git commit` / `git push`；**严禁向当前正在运行的宿主机生产服务 `:8790`（PID `25114`）与 `:18761`（PID `42204`）发送 `SIGTERM`/`SIGKILL` 或任何重启干扰**；所有 `swift` / `swiftc` / `xcodebuild` 命令必须显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（禁止 `sudo xcode-select -s` 修改宿主全局环境）；回环 `curl` 一律携带 `--noproxy 127.0.0.1`。

| 步骤 | 前置条件 | 命令章节 | 当前状态 |
|---|---|---|---|
| 现网 `:8790` / `:18761` 只读巡检与正式三库逻辑哈希快照 | 实施开始前 / E2E 启动前 | §1.1 | 已完成（`2026-12-15`） |
| 创建 `task10_baseline/`（`8` 份 `0o444` `.bak`，零 `.py` 后缀）与正式双库只读一致性热备 | `T10-01` 修改任何受控 Studio 文件前执行一次 | §1.2、§1.3 | 已完成（`2026-12-15`） |
| `DEVELOPER_DIR` 编译打包并签名 `MeguminDesktopPet.app`（`b3` `2.4M` `arm64` ad-hoc） | `T10-01`–`T10-07` 代码就绪 | §2.1、§2.2 | 已完成（`2026-12-15`） |
| 离线全量回归（Swift `74/74` + 双 Python `233×2` + `suite_task9` `39×2` + `suite_task10` `10×2` + `8/8` `jsc -m` = `638/638`） | `T10-08` 测试编写完成 | §3 | 已完成（`2026-12-15`） |
| 独立端口 `:8791` + `/tmp` 隔离三库零停机启动（不碰生产 `:8790`，复用 `:18761`）与 `MeguminDesktopPet.app` 双端 E2E | §3 全绿且 `.env` 密钥有效 | §4.1–§4.3 | 部分完成（`2026-12-15`，自动化通过，余 `AC14` 3 项待复核） |
| 清理 `:8791` 隔离实例（核验生产 `:8790`/`:18761` 与正式三库零污染）及四级隔离回滚演练（`4/4`） | E2E 结束或线上应急处置时 | §5、§6 | 已完成（`2026-12-15`） |

---

## 1. 现网只读巡检与实施前基线备份（`T10-01` / `AC01`，已完成 `2026-12-15`）

### 1.1 现网 `:8790` / `:18761` 与正式双库只读巡检（零写盘、零写库）

在任何实施动作前记录当前在线生产 `:8790`、`:18761` 的监听 PID 以及正式 `data/memory.sqlite3`（精确 `4` 表）与 `data/memory_ltm.sqlite3`（精确 `7` 表）的只读完整性与 `logical_sha256`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, sqlite3

studio = pathlib.Path("Megumin_Live2D_Studio")
main_db = (studio / "data/memory.sqlite3").resolve()
with contextlib.closing(sqlite3.connect(f"file:{main_db}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    t1 = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    assert t1 == ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"], t1
    h = hashlib.sha256()
    for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
        col = "rowid" if tbl == "user_profile_facts" else "id"
        rows = c.execute(f"SELECT * FROM {tbl} ORDER BY {col} ASC").fetchall()
        h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    print("MAIN_DB_RO_OK", "tables=4", "logical_sha256=" + h.hexdigest()[:16])

ltm_db = (studio / "data/memory_ltm.sqlite3").resolve()
if ltm_db.is_file():
    with contextlib.closing(sqlite3.connect(f"file:{ltm_db}?mode=ro", uri=True)) as c2:
        assert c2.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        t2 = sorted(r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        assert len(t2) == 7, t2
        print("LTM_DB_RO_OK", "tables=7")
PY
```

### 1.2 创建 `task10_baseline/` 受控文件只读备份（`0o444` `.bak`，严禁 `.py` 后缀）

实施期 `T10-01` 修改任何受控 Studio 文件前执行一次（备份后缀统一为 `.bak`，杜绝 `rglob("*.py")` AST 扫描干扰）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task10_baseline"
mpath = bdir / "manifest.sha256.json"
assert not mpath.exists(), "task10_baseline already exists; never overwrite baseline"

candidates = [
    "config/llm_config.json",
    "server.py",
    "memory_consolidator.py",
    "index.html",
    "style.css",
    "js/dialogue-controller.js",
    "agent_brain.py",
    "realtime_hub.py",
]
targets = [rel for rel in candidates if (studio / rel).is_file()]
bdir.mkdir(parents=True, exist_ok=True)
manifest = {}
for rel in targets:
    assert ".env" not in rel, rel
    src = studio / rel
    dst = bdir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    os.chmod(dst, 0o444)
    manifest[rel] = {
        "backup_file": dst.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.chmod(mpath, 0o444)
print("TASK10_BASELINE_BACKUP_OK", len(manifest))
PY
```

### 1.3 创建正式记忆库一致性只读热备（`sqlite3.Connection.backup()`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, sqlite3

studio = pathlib.Path("Megumin_Live2D_Studio")
pairs = [
    (studio / "data/memory.sqlite3", studio / "data/backups/memory.sqlite3.pre_task10.bak"),
    (studio / "data/memory_ltm.sqlite3", studio / "data/backups/memory_ltm.sqlite3.pre_task10.bak"),
]
for src, dst in pairs:
    if not src.is_file():
        continue
    assert not dst.exists(), f"snapshot already exists: {dst}"
    with contextlib.closing(sqlite3.connect(f"file:{src.resolve()}?mode=ro", uri=True)) as s, contextlib.closing(sqlite3.connect(str(dst.resolve()))) as d:
        s.backup(d)
        d.execute("PRAGMA journal_mode=DELETE").fetchall()
        d.commit()
    with contextlib.closing(sqlite3.connect(f"file:{dst.resolve()}?mode=ro", uri=True)) as check_conn:
        assert check_conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    os.chmod(dst, 0o444)
    print("SQLITE_HOT_BACKUP_OK", dst.name)
PY
```

---

## 2. Xcode 26 原生构建签名与 macOS 26 TCC 权限排障（已完成 `2026-12-15`，宿主机采用 ad-hoc 签名）

### 2.1 使用 `DEVELOPER_DIR` 构建并签名 `MeguminDesktopPet.app`

宿主机默认 CommandLineTools SDK（`Swift 6.3.2`）与 `swiftc`（`Swift 6.3.3`）不匹配，统一通过 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` 调用 `Xcode 26.6` 工具链：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
file Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/MacOS/MeguminDesktopPet
codesign -dv --verbose=2 Megumin_Desktop_Pet/build/MeguminDesktopPet.app 2>&1 | head -n 15
```

### 2.2 macOS 26 TCC（屏幕录制 / 日历 / 提醒事项）授权与重编译 `CDHash` 说明

1. **首次授权路径**：
   - **日历与提醒事项**：桌宠首次执行 EventKit 同步或 L2 创建日程/提醒时，macOS 自动弹出系统授权框（对应 `Info.plist` 的 `NSCalendarsFullAccessUsageDescription` 与 `NSRemindersFullAccessUsageDescription`）；
   - **屏幕录制（`L1`–`L3` 看屏与框选区域截图）**：首次切入 `L1`–`L3` 或点击框选截图时，按提示在「系统设置 -> 隐私与安全性 -> 录屏与系统音频录音」中勾选 `MeguminDesktopPet.app`。
2. **Ad-hoc 签名重编译后的 `CDHash` 刷新（排障备忘）**：
   - 若本机钥匙串存在 `Apple Development` 证书，`scripts/build_app.sh` 会自动优先采用开发者证书签名，跨重编译永久保留 TCC 授权；
   - 若使用 Ad-hoc 签名（`--sign - --identifier com.megumin.desktop-pet`），重新编译修改二进制后 `CDHash` 改变，macOS `tccd` 可能视旧授权失效（显示开关已开但 `CGPreflightScreenCaptureAccess()` 返回 `false`）。此时可在终端执行下方定向重置后重新授权一次（仅重置 `com.megumin.desktop-pet` 自身，不影响其他应用）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
tccutil reset ScreenCapture com.megumin.desktop-pet
tccutil reset Calendar com.megumin.desktop-pet
tccutil reset Reminders com.megumin.desktop-pet
```

---

## 3. 离线全量回归（Swift 原生测试 + 双 Python `233` 既有单测 + `suite_task9/10` + `8/8` `jsc -m`，已完成 `2026-12-15`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

---

## 4. 独立端口 `:8791` 零停机隔离三库启动与 `MeguminDesktopPet.app` 双端真机 E2E（部分完成 `2026-12-15`，自动化已通过，余 `AC14` 3 项待复核）

### 4.1 零触碰生产 `:8790` / `:18761`，在独立端口 `:8791` 启动 `/tmp` 隔离三库网关

利用 `start.sh` 原生 `--port 8791` 与 `LLM_MEMORY_DB_PATH=/tmp/megumin_task10_e2e.sqlite3`（自动派生 `/tmp/megumin_task10_e2e_ltm.sqlite3` 与 `/tmp/megumin_task10_e2e_agent.sqlite3`，并自动识别常驻 `:18761` 为外部已在线 Worker 直接复用），**全程不停止、不重启在线生产 `:8790`（PID `89285`）与 `:18761`（PID `42204`）**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
rm -f /tmp/megumin_task10_e2e.sqlite3 /tmp/megumin_task10_e2e.sqlite3-wal /tmp/megumin_task10_e2e.sqlite3-shm
rm -f /tmp/megumin_task10_e2e_ltm.sqlite3 /tmp/megumin_task10_e2e_ltm.sqlite3-wal /tmp/megumin_task10_e2e_ltm.sqlite3-shm
rm -f /tmp/megumin_task10_e2e_agent.sqlite3 /tmp/megumin_task10_e2e_agent.sqlite3-wal /tmp/megumin_task10_e2e_agent.sqlite3-shm
STUDIO_PORT=8791 LLM_MEMORY_DB_PATH=/tmp/megumin_task10_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh --host 127.0.0.1 --port 8791 > /tmp/megumin_task10_e2e_8791.log 2>&1
```

### 4.2 以 `MEGUMIN_STUDIO_PORT=8791` 拉起 `MeguminDesktopPet.app`

在另一终端核验 `:8790`（生产）、`:8791`（隔离 E2E）、`:18761`（常驻 MLX TTS）三端口并存后，传入 `MEGUMIN_STUDIO_PORT=8791` 启动打包好的原生桌宠（`BackendSupervisor` 自动探测 `:8791` 与 `:18761` 为 `.externalPreExisting` 直接复用）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:8791 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/status' && echo ""
MEGUMIN_STUDIO_PORT=8791 MEGUMIN_TTS_PORT=18761 ./Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/MacOS/MeguminDesktopPet
```

### 4.3 真机 E2E 核验清单（执行完毕退出桌宠验证外部进程零误杀）

1. **透明壳与像素穿透**：人物全身无黑边无灰色矩形阴影、无窄屏压扁、无 `.stage-loading` 黑框；点击惠惠身旁透明空白处 100% 穿透选中底层窗口；单击惠惠本体展开 `#petMiniInputBar`，按住本体顺滑拖拽移动；
2. **三重缩放、全屏置顶与中日文输入法**：测试 `⌥ + 滚轮`、双指捏合、右键“调整大小”边框脚底锚定缩放；切入全屏应用确认惠惠置顶悬浮于上方，点击 `#petMiniTextarea` 使用中文拼音/日文假名输入法完整选词并回车上屏不断词、不误发、不跳出全屏 Space；
3. **本地选图/框选截图与多端 L2 / 音频单活协同**：点击上传图（弹出原生 `NSOpenPanel`）与框选截图按钮截取屏幕局部提问，验证菜单栏指示灯 `380ms` 微闪、`gemini-4-hydrogen` 准确看图回复且 `/tmp` 与工作区 `0` 临时截图文件残留；同时打开 Chrome `http://127.0.0.1:8791/`，验证双端仅唯一活跃指派端发声，L2 `[允许]/[拒绝]` 在任一端点击后另一端毫秒级同步收起；
4. **EventKit（创建/更新/完成/删除）与 `L0`–`L3` 看屏吐槽**：让惠惠创建并更新一条系统提醒事项并在桌宠气泡点击 `[允许]`，在 macOS 原生「提醒事项」App 中核实条目已生成并更新；依次切换 `L0`、`L1`、`L2`、`L3` 验证冷却、全屏静默气泡/出声指导及未理会吐槽 `6s` 淡出不污染 `25` 轮历史、点击气泡可无缝接话；
5. **退出安全校验**：从右键菜单或状态栏点击「退出惠惠桌宠」，验证隔离 `:8791`、生产 `:8790`（PID `89285`）与常驻 `:18761`（PID `42204`）进程均 `100%` 存活未被误杀。

---

## 5. 清理 `:8791` 隔离实例并核验生产 `:8790` / `:18761` 与正式双库零污染（已完成 `2026-12-15`）

仅优雅关闭端口 `:8791` 上的隔离网关实例（**严禁触碰 `:8790` 与 `:18761`**），删除 `/tmp/megumin_task10_e2e*` 临时文件，并复核在线生产 `:8790`、`:18761` 健康及正式 `data/memory.sqlite3`（`4` 表）与 `data/memory_ltm.sqlite3`（`7` 表）的 `logical_sha256` 与 §1.1 100% 一致：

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
        print("STOPPED_ISOLATED_8791_PID", pid)
time.sleep(0.8)
PY
rm -f /tmp/megumin_task10_e2e.sqlite3 /tmp/megumin_task10_e2e.sqlite3-wal /tmp/megumin_task10_e2e.sqlite3-shm
rm -f /tmp/megumin_task10_e2e_ltm.sqlite3 /tmp/megumin_task10_e2e_ltm.sqlite3-wal /tmp/megumin_task10_e2e_ltm.sqlite3-shm
rm -f /tmp/megumin_task10_e2e_agent.sqlite3 /tmp/megumin_task10_e2e_agent.sqlite3-wal /tmp/megumin_task10_e2e_agent.sqlite3-shm /tmp/megumin_task10_e2e_8791.log
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
```

---

## 6. 四级应急回滚手册（从轻量热关停到完整基线复原，已于 `2026-12-15` 隔离沙盒演练 `4/4` 通过）

1. **第一级（0 秒热降级：立即停止看屏与主动吐槽）**：
   - 在顶部菜单栏或右键菜单将看屏档位切至 **`L0 · 闭眼`**（或调用 `POST /api/sync/state` 设 `{"screen_mode": "L0"}`），即刻停止一切屏幕捕获、Vision OCR 与主动吐槽，保留纯手动桌面对话。
2. **第二级（卸载原生桌宠壳，无缝退回纯浏览器工作台）**：
   - 在菜单栏关闭“开机自动启动”并点击“退出惠惠桌宠”（`BackendSupervisor` 不触碰外部 `:8790` / `:18761`），浏览器访问 `http://127.0.0.1:8790/` 即刻恢复完整工作台体验。
3. **第三级（恢复 `task10_baseline/` Studio 受控源码备份）**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil

studio = pathlib.Path("Megumin_Live2D_Studio")
bdir = studio / "data/backups/task10_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    dst = studio / rel
    assert hashlib.sha256(bak.read_bytes()).hexdigest() == meta["sha256"], rel
    shutil.copy2(bak, dst)
    os.chmod(dst, 0o644)
print("RESTORED_TASK10_BASELINE_FILES", len(manifest))
PY
```

4. **第四级（数据库级完整还原）**：
   - 优雅停止 `:8790`（保留 `:18761`），移除伴生 `-wal`/`-shm` 后将只读 `memory.sqlite3.pre_task10.bak` 与 `memory_ltm.sqlite3.pre_task10.bak` 还原回 `Megumin_Live2D_Studio/data/`（设 `0o644`），校验 `PRAGMA integrity_check == 'ok'` 后重启 `:8790`。
