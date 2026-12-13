# Task 6：KonoFan 同源 8 套缺腿/缺脚 Live2D 模型补全、异源 c001 清理与多姿态视觉检视 运行说明

本文档给出 Task 6 在 macOS `arm64`（`zsh`）下的基线备份与完整性校验、异源 `c001` 清理与恢复、单模型/整体 `.moc3` 回滚、独立 `:8796` 只读检视台启停（不触碰生产 `:8790` 与 `:18761`）以及 Task 6 → Task 7 用户视觉审阅 Hold-Point 流程，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md)、[checklist.md](checklist.md) 使用。

> **当前状态（Task 6 全部实施与用户 Hold-Point 验收闭环 · `2026-12-13`）**：`T6-00`–`T6-07` 与 `AC00`–`AC12`（`13/13`）已全部实施并验收通过（`38` 项 `task6_baseline/` 与 `161` 项 `task6_motion_baseline/` 只读备份完好，异源 `c001` 已清理收敛为 `14` 套同源模型，`14/14` 全动作 Cubism Core 压测通过，确定性离线图集与双 Python `151/151` 回归 + `8/8` 裸 `jsc -m` 全绿；用户已给出 Hold-Point 原话签收并完成新年和服 `00_Wait_01` 待机姿态与其他 `13` 套服装 `1:1` 同步及真实 Chrome 158 WebGL 1:1 复审通过）。仓库基线提交为 `eea6243`（Task 6 新增提交 `0`），`.gitignore` 忽略 `classified/` 与 `data/backups/`，Git **不能**回滚模型资产，唯一回滚依据是 §1 的 `task6_baseline/`。全部回环 `curl` 带 `--noproxy 127.0.0.1`，任何步骤都不读取 `Megumin_Live2D_Studio/.env`，不执行 `git commit` / `git push`。

| 步骤 | 前置条件 | 命令位置 | 状态 |
|---|---|---|---|
| `task6_baseline/` 基线备份（`38` 项）与完整性校验 | 修改 `classified/` 或测试前一次 | §1.1、§1.2 | 已完成（`2026-12-13`） |
| 异源 `c001` 清理 / 恢复 | §1 校验通过 | §2.1、§2.2 | 已清理（`14` 套模型） |
| 单模型 / 整体回滚 | 修补效果不合格或故障时 | §3.1、§3.2 | 应急备用 |
| 独立 `:8796` 检视台启停与 Chrome `1440×900` 实拍 | `T6-03..T6-05` 完成 | §4 | 已在线（PID `31569`，1:1 复审通过） |
| 用户视觉审阅 Hold-Point（Task 6 → Task 7） | `T6-06` 审阅包齐全 | §5 | 已通过签收并完成和服待机同步（`2026-12-13`） |
| 现网只读巡检 | 任意时刻 | §6 | 已核验（`:8790` / `:18761` 零扰动） |

---

## 1. 修改前基线备份（`T6-01`）

### 1.1 创建 `task6_baseline/`（`38` 项，拒绝覆盖既有基线）

备份范围：`8` 套目标模型的 `.moc3` + `.model3.json`（`16` 份）、`c001` 目录全部 `19` 个文件、`3` 份含 `.git` 不存在断言的测试（board `#8`）。`.bak` 与清单均设 `0o444`；若清单已存在则直接报错退出，保证基线永远是修改前快照。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
cls = root / "classified/Megumin"
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
assert not (bdir / "manifest.sha256.json").exists(), "task6_baseline already exists; never overwrite the pre-Task-6 baseline"
targets8 = [
    "01_Standard_Variants/Megumin_Standard",
    "01_Standard_Variants/Megumin_No_Hat_or_Cape",
    "01_Standard_Variants/Megumin_Standard_Eyepatch",
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
    "02_Casual_Seasonal/Megumin_Winter_Outfit",
    "02_Casual_Seasonal/Megumin_Swimsuit",
    "02_Casual_Seasonal/Megumin_Bath",
    "03_Event_Limited/Megumin_New_Year_Kimono",
]
srcs = []
for rel in targets8:
    d = cls / rel
    mocs, jsons = sorted(d.glob("*.moc3")), sorted(d.glob("*.model3.json"))
    assert len(mocs) == 1 and len(jsons) == 1, rel
    assert not (d / "textures/texture_01.png").exists(), f"{rel} already has texture_01.png"
    srcs += [mocs[0], jsons[0]]
c001 = cls / "04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001"
srcs += sorted(p for p in c001.rglob("*") if p.is_file() and p.name != ".DS_Store")
for name in ("test_task3_choreography_director.py", "test_task4_exhausted_and_audio_dynamics.py", "test_task5_streaming_and_zero_desync.py"):
    srcs.append(root / "Megumin_Live2D_Studio/tests" / name)
assert len(srcs) == 38, len(srcs)
bdir.mkdir(parents=True, exist_ok=True)
manifest = {}
for src in srcs:
    rel = src.relative_to(root).as_posix()
    assert ".env" not in rel, rel
    dst = bdir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    assert raw == src.read_bytes(), rel
    os.chmod(dst, 0o444)
    manifest[rel] = {"backup_file": dst.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
mpath = bdir / "manifest.sha256.json"
mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.chmod(mpath, 0o444)
print("TASK6_BASELINE_BACKUP_OK", len(manifest), hashlib.sha256(mpath.read_bytes()).hexdigest())
PY
```

预期：`TASK6_BASELINE_BACKUP_OK 38 <清单 SHA-256>`；把清单 SHA-256 回填到 [checklist.md](checklist.md) `AC01`。随后复跑 [tasks.md](tasks.md) `T6-00` 门禁，应输出 `phase=implementation backups=38`。

### 1.2 完整性校验与当前差异报告（只读，任意时刻）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, stat
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
changed, missing = [], []
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not read-only {rel}"
    live = root / rel
    if not live.exists():
        missing.append(rel)
    elif hashlib.sha256(live.read_bytes()).hexdigest() != meta["sha256"]:
        changed.append(rel)
print("TASK6_BASELINE_INTEGRITY_OK", len(manifest), "changed=", len(changed), "missing=", len(missing))
for rel in changed:
    print("  changed:", rel)
for rel in missing:
    print("  missing:", rel)
PY
```

预期：`TASK6_BASELINE_INTEGRITY_OK 38`；`T6-01` 刚备份时 `changed=0 missing=0`；`c001` 清理后 `missing=19`；全部修补与测试对齐完成后 `changed` 为 `8` 个 `.moc3` + `8` 个 `.model3.json` + `3` 份测试（`19`）。

---

## 2. 异源 `c001` 清理与恢复

### 2.1 清理（`T6-01`，§1 校验通过后）

逐文件确认现存文件与备份 SHA-256 一致后再删除；删除后活跃模型精确为 `14` 个。根目录原始包 `c001_f_costume_kouma_minimal.zip` 属只读原始资产，保持不动。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
c001 = root / "classified/Megumin/04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001"
files = sorted(p for p in c001.rglob("*") if p.is_file() and p.name != ".DS_Store")
assert len(files) == 19, len(files)
for p in files:
    meta = manifest[p.relative_to(root).as_posix()]
    assert hashlib.sha256(p.read_bytes()).hexdigest() == meta["sha256"], p
    assert hashlib.sha256((bdir / meta["backup_file"]).read_bytes()).hexdigest() == meta["sha256"], p
shutil.rmtree(c001)
parent = c001.parent
for junk in parent.glob(".DS_Store"):
    junk.unlink()
parent.rmdir()
models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
assert len(models) == 14, len(models)
print("C001_REMOVED_OK", len(files), "active_models=", len(models))
PY
```

### 2.2 恢复 `c001`（应急）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
n = 0
for rel, meta in manifest.items():
    if "/Megumin_Kouma_FullBody_c001/" not in rel:
        continue
    dst = root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / (".restore." + dst.name)
    shutil.copyfile(bdir / meta["backup_file"], tmp)
    os.chmod(tmp, 0o644)
    tmp.replace(dst)
    assert hashlib.sha256(dst.read_bytes()).hexdigest() == meta["sha256"], rel
    n += 1
assert n == 19, n
print("C001_RESTORED_OK", n)
PY
```

---

## 3. 回滚

被回滚模型新增的 `textures/texture_01.png` 不直接删除，而是归档到 `Megumin_Live2D_Studio/data/backups/task6_rollback/`（受 `data/` `404` 保护且被 `.gitignore` 忽略），便于对比后续重调结果。

### 3.1 单模型回滚（只改 `MODEL_REL` 一行）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil, time
MODEL_REL = "02_Casual_Seasonal/Megumin_Winter_Outfit"
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
prefix = f"classified/Megumin/{MODEL_REL}/"
items = {rel: meta for rel, meta in manifest.items() if rel.startswith(prefix)}
assert len(items) == 2, f"expected .moc3 + .model3.json for {MODEL_REL}, got {sorted(items)}"
for rel, meta in items.items():
    dst = root / rel
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copyfile(bdir / meta["backup_file"], tmp)
    os.chmod(tmp, 0o644)
    tmp.replace(dst)
    assert hashlib.sha256(dst.read_bytes()).hexdigest() == meta["sha256"], rel
tex = root / prefix / "textures/texture_01.png"
if tex.exists():
    arch = studio / "data/backups/task6_rollback" / MODEL_REL.replace("/", "__")
    arch.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tex), str(arch / time.strftime("texture_01.%Y%m%d-%H%M%S.png")))
print("TASK6_MODEL_ROLLBACK_OK", MODEL_REL)
PY
```

预期：`TASK6_MODEL_ROLLBACK_OK <MODEL_REL>`；浏览器硬刷新 `:8796` 检视台即可看到原始缺腿状态。生产 `:8790` 只加载只读 `Megumin_School_Outfit`，无需重启。

### 3.2 整体回滚（`8` 套模型 + `c001`，测试对齐可选）

`RESTORE_TESTS` 默认 `False`：`.git` 断言对齐与模型修补无关，整体回滚模型时保留对齐；只有确需回到 Task 6 之前的测试字节时改为 `True`（此时 `test_task6_leg_graft.py` 一并归档，全量回归回到 `134/137` 基线）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil, time
RESTORE_TESTS = False
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
stamp = time.strftime("%Y%m%d-%H%M%S")
restored = 0
for rel, meta in manifest.items():
    is_test = rel.startswith("Megumin_Live2D_Studio/tests/")
    if is_test and not RESTORE_TESTS:
        continue
    dst = root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copyfile(bdir / meta["backup_file"], tmp)
    os.chmod(tmp, 0o644)
    tmp.replace(dst)
    assert hashlib.sha256(dst.read_bytes()).hexdigest() == meta["sha256"], rel
    restored += 1
graft_models = sorted({"/".join(rel.split("/")[2:4]) for rel in manifest if rel.endswith(".moc3") and "_c001/" not in rel})
assert len(graft_models) == 8, graft_models
archived = 0
for model_rel in graft_models:
    tex = root / "classified/Megumin" / model_rel / "textures/texture_01.png"
    if not tex.exists():
        continue
    arch = studio / "data/backups/task6_rollback" / model_rel.replace("/", "__")
    arch.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tex), str(arch / f"texture_01.{stamp}.png"))
    archived += 1
extra = studio / "tests/test_task6_leg_graft.py"
if RESTORE_TESTS and extra.is_file():
    arch = studio / "data/backups/task6_rollback/tests"
    arch.mkdir(parents=True, exist_ok=True)
    shutil.move(str(extra), str(arch / f"test_task6_leg_graft.{stamp}.py"))
models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
print("TASK6_FULL_ROLLBACK_OK restored=", restored, "textures_archived=", archived, "active_models=", len(models), "restore_tests=", RESTORE_TESTS)
PY
```

预期：`RESTORE_TESTS = False` 时 `restored= 35`（`16` 模型文件 + `19` 个 `c001` 文件）、`textures_archived= 8`、`active_models= 15`；随后 §1.2 应报告 `changed=` 仅剩 `3` 份已对齐测试。`Megumin_School_Outfit` 校服基线（含其 `texture_01.png`）不在清单内，回滚脚本不会触碰。

---

## 4. 独立 `:8796` 只读检视台（`T6-06` / `AC10`）

### 4.1 启动前记录现网 PID 并确认端口空闲

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
lsof -nP -iTCP:8796 -sTCP:LISTEN && echo 'port 8796 busy: stop and investigate' || echo 'port 8796 free'
```

记下 `:8790` 与 `:18761` 的 PID，§4.4 收尾时必须一致。

### 4.2 前台启动检视台（另开终端）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python tools/task6/preview_server.py --host 127.0.0.1 --port 8796 > /tmp/megumin_task6_preview_8796.log 2>&1
```

### 4.3 冒烟与 Chrome `1440×900` 实拍

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'preview_http=%{http_code}\n' 'http://127.0.0.1:8796/'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8796/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8796/data/backups/task6_baseline/manifest.sha256.json'
open -na 'Google Chrome' --args --user-data-dir=/tmp/megumin_task6_chrome --window-size=1440,900 --new-window 'http://127.0.0.1:8796/'
```

预期：`preview_http=200`、`env_http=404`、`backup_http=404`。在独立 Chrome 窗口（视口 `1440×900`，DevTools Console `0` error、Network `0` 失败）逐一切换 `14` 套模型与 `00_Wait_01`、`00_Happy_02`、`00_Skill_01`、`00_Skill_02`、`00_Shame_01` 五个代表动作，确认脚底接地、接缝无断层、遮挡层级正确；截图保存为 `Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png` 并在 [checklist.md](checklist.md) `AC10` 以 `Screenshot: <abs path> | <description>` 登记。

### 4.4 收尾：只停止 `:8796`，核验现网 PID 不变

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
rm -rf /tmp/megumin_task6_chrome
```

预期：`port_8796_pids []`；`:8790`、`:18761` 的 PID 与 §4.1 记录一致。

---

## 5. 用户视觉审阅 Hold-Point（Task 6 → Task 7）

Task 6 的完成以**用户亲眼确认首版腿部效果**为准，自动化门禁只证明「无破面、无回归」，不替代审美判断。

1. **交付审阅包**（`T6-06` 完成后）：确认 `Megumin_Live2D_Studio/data/task6_review/` 下 `before_after_8.png`、`overview_14.png`、`motion_8x5.png`、`chrome_1440x900.png`、`report.json` 齐全，并在宿主机打开：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
ls -la Megumin_Live2D_Studio/data/task6_review/
open Megumin_Live2D_Studio/data/task6_review/before_after_8.png Megumin_Live2D_Studio/data/task6_review/overview_14.png Megumin_Live2D_Studio/data/task6_review/motion_8x5.png Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png
```

2. **逐模型给出结论**：对 `8` 套补腿模型分别标注「通过」或「重调」（重调需说明部位与方向，如靴筒颜色、袜口高度、接缝色差、脚型/长度、遮挡层级），可同时按 §4 打开 `:8796` 检视台动态复看。
3. **重调回路**（仅针对被标「重调」的模型）：§3.1 单模型回滚 → 按 [design.md](design.md) 调整 `tools/task6/texture_synth.py` / `moc3_graft.py` 参数 → 重新嫁接 → 复跑 [tasks.md](tasks.md) 对应阶段与 `T6-06` 子集 → 重新交付。`R03` 保护的 `6` 套模型任何回路都不得改动。
4. **放行**：用户对 `8/8` 明确表示通过后，执行 `T6-07`（双 Python 全量回归、`8/8` 裸 `jsc -m`、§6 现网核验），更新 [README.md](../../README.md) 并追加 Task 6 实施交接（不覆盖历史交接）。
5. **进入 Task 7**：在新会话按 [design.md](design.md) Task 7 路线图专章新建 `doc/task7/` 方案并先过 `AC00`；`git commit` / `git push` 只在用户明确授权时执行。

---

## 6. 现网只读巡检（任意时刻，零写盘、零写库）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0], "max_id", c.execute("SELECT MAX(id) FROM dialogue_turns").fetchone()[0])'
```

预期：两端口均在监听、`env_http=404`、`integrity ok`；Task 6 全程不重启 `:8790` / `:18761`，`turns` / `max_id` 只随用户真实对话变化，Task 6 工具与测试不写正式库。
