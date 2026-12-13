# Task 6：KonoFan 同源 8 套缺腿/缺脚 Live2D 模型补全、异源 c001 清理与多姿态视觉检视 验收记录

验收输入与预期见 [spec.md](spec.md)，设计见 [design.md](design.md)，阶段见 [tasks.md](tasks.md)，备份/清理/回滚/检视台/Hold-Point 操作见 [runbook.md](runbook.md)。本清单与 `spec.md` `AC00..AC12` 严格 1:1 同序、`Rule` 列一致。证据分层：**L0** 方案与只读门禁（`AC00`）、**L1** 备份/文件/结构离线校验（`AC01..AC07`）、**L2** 裸 `jsc` + Cubism Core 全动作解算与确定性离线渲染（`AC08`、`AC09`）、**L3** 宿主机 `:8796` Chrome `1440×900` 实拍与用户视觉审阅（`AC10`）、**L4** 双 Python 全量回归与现网零扰动（`AC11`）、文档归档（`AC12`）。截至 `2026-12-13`：**`AC00`–`AC12`（`13/13`）已全部实测通过并闭环**（`AC08` `14/14` 全通含和服外推带 `[-1838.43, -1775.15]`，`AC09` 跨 Python 3.12/3.14 确定性图集字节一致，`AC10` 已登记用户视觉 Hold-Point 签收原话并按要求完成新年和服 `00_Wait_01` 与其余 `13` 套服装 `1:1` 同步及真实 Chrome 158 WebGL 1:1 复审通过，`AC11` 双 Python `151/151` + `8/8` `jsc -m` 全绿）。

- [x] AC00 · 方案五文件、入口同步与规划期只读门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) `T6-00` 门禁（下方命令从 `tasks.md` 提取同一脚本运行，避免两份副本漂移）：五文件 + `4` 份入口文档的代码块（`zsh -n`、双 Python `compile`、`jsc` 模块语法、`json.loads`、Mermaid 类型）、链接/占位符/密钥扫描；`spec.md` 五个 H2、`R01..R14`、`AC00..AC12` 与 board `#1` 锁定的 AC→Rule 映射；`tasks.md` `T6-00..T6-07` 覆盖锁定与生命周期；`checklist.md` 字段与映射；`design.md` 引用全部 R/AC/T、三态事实标签与 Task 7 关键词；`52` 处只读/历史锚点；`doc/handoffs/README.md` `14` 条历史行 + 末尾追加行；R03 保护的 `6` 套模型目录摘要；规划期 `8` 套目标模型 + `c001` 目录摘要、`15` 个模型目录与 `Megumin_Live2D_Studio/` `97` 个受控文件摘要零改动、`task6_baseline/` 不存在；`memory.sqlite3.pre_task5.bak` `0o444` + `integrity_check`；`eea6243` 仍在 `HEAD` 历史中且规划期新增提交数为 `0`（基线提交只可由经用户授权的提交者推进）；恰好 `8` 个 `js/*.js`。
  - **执行环境与前置条件**：宿主机 `zsh`，`.venv_qwen`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）、macOS `jsc`、`git`（只读子命令 `merge-base` / `rev-list`）；只读，不启动服务，不读 `.env`，不打开正式 `data/memory.sqlite3`。
  - **预期输出**：末行 `T6_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=14 acs=13 stages=8 readonly_anchors=52 handoff_rows=14+1 phase=planning models=15 protected=6 target_changed=0 studio_changed=0 backups=0 git_new_commits=0 blocks={...}`，退出码 `0`。`T6-01` 创建 `task6_baseline/` 后门禁自动切换为 `phase=implementation`，改为校验 `38` 项备份完整性并如实报告 `target_changed` / `studio_changed`（大于 `0` 属预期）。
  - **实测日期与结果**：`2026-12-12` `ops-author` 自检实跑下方命令退出码 `0`（输出见本节末尾「自检记录」）；`verifier` 独立复核结论以 board 记录为准。
  - **证据路径**：`doc/task6/`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-12-task6-plan-finalized.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task6/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T6_00_GATE'\n([\s\S]*?)\nT6_00_GATE\n", txt)
assert m, "T6-00 gate script not found in tasks.md"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root))
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · 实施边界、`38` 项基线备份、`404` 保护与 `.git` 断言最小对齐
  - **映射规则**：R01, R02
  - **验证方式**：读取 `task6_baseline/manifest.sha256.json` 逐项比对；`test_ac01_*`（进程内假套接字请求备份 URL 及编码变体、R01 禁区清单比对）；Studio 内 `.py` 第三方导入扫描、`js/` 恰好 `8` 个、根目录无 `data/`；宿主机 `python3`（无 numpy）可运行 `tools/task6/*.py`；`T6-07` 后对 `3` 份对齐测试与备份 `diff`。
  - **执行环境与前置条件**：`T6-01` 备份完成（diff 部分需 `T6-07` 完成）；离线、不启动服务。
  - **预期输出**：`T6_01_MANIFEST_OK 38`；`STUDIO_STDLIB_SCAN_OK`；`test_ac01_*` 全部 `ok`；`diff` 只出现在 `test_task3` `test_01`、`test_task4` `test_01`、`test_task5` `test_ac01` 的 `.git` 断言与 `test_task5` 模块常量 `UNTOUCHED_6_TEST_SHA256` / `ALIGNED_LEGACY_METHODS`。
  - **实测日期与结果**：`2026-12-13` 双 Python（`.venv_qwen` `3.12` 与 `/Users/aqua_night/.local/bin/python3` `3.14` 无 numpy）复核通过：`TASK6_BASELINE_BACKUP_OK 38 99e1082e3d7b9114dfe017d8ae0b6d975d4173cf11e54dea041b18593b4461d5`（16 份模型文件 + 19 份 c001 + 3 份测试，全部 `0o444`；`BASELINE_INTEGRITY_OK 38 changed=19 missing=19`），另增独立不可变 `task6_motion_baseline/` 备份（`TASK6_MOTION_BASELINE_BACKUP_OK 161`，manifest `736ac2ac39799479b2634086f332533106e58c8066c8ff70a9f840790e3d9772`，全部 `0o444`）；`STUDIO_STDLIB_SCAN_OK`；`js/` 恰好 `8` 个；仓库根无 `data/`；`52` 处只读锚点零改动；临时 Version B（`tight_sleeve`）/A-B 残留全部清零（`test_ac01_*` 含零残留断言）；`tools/task6/*.py`（`7` 个核心工具）在双 Python 下 `py_compile` 与 `--help` 全通过，两个 `.mjs` 通过 `jsc checkModuleSyntax`；`T6-07` 三份测试最小 `.git` 对齐完成（仅改 `test_task3` `test_01`、`test_task4` `test_01`、`test_task5` `test_ac01` 与两处模块常量，断言数增加不减，其余 `7` 份既有测试 SHA-256 零改动），`test_ac01_*` 双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task6_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`（`test_ac01_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, stat
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert len(manifest) == 38, len(manifest)
assert sum(rel.endswith((".moc3", ".model3.json")) and "_c001/" not in rel for rel in manifest) == 16
assert sum("/Megumin_Kouma_FullBody_c001/" in rel for rel in manifest) == 19
assert sum(rel.startswith("Megumin_Live2D_Studio/tests/") for rel in manifest) == 3
for rel, meta in manifest.items():
    assert ".env" not in rel
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], rel
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, rel
assert not (root / "data").exists(), "repo root must not contain data/"
assert len(list((root / "Megumin_Live2D_Studio/js").glob("*.js"))) == 8
print("T6_01_MANIFEST_OK", len(manifest))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import ast, pathlib, sys; bad = [(str(p), a.name) for p in pathlib.Path("Megumin_Live2D_Studio").rglob("*.py") if "backups" not in p.parts and "__pycache__" not in p.parts for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, ast.Import) for a in n.names if a.name.split(".")[0] in ("numpy", "PIL")]; assert not bad, bad; print("STUDIO_STDLIB_SCAN_OK")'
/Users/aqua_night/.local/bin/python3 tools/task6/seam_calibrate.py --help
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac01 -v
diff Megumin_Live2D_Studio/data/backups/task6_baseline/Megumin_Live2D_Studio__tests__test_task3_choreography_director.py.bak Megumin_Live2D_Studio/tests/test_task3_choreography_director.py || true
diff Megumin_Live2D_Studio/data/backups/task6_baseline/Megumin_Live2D_Studio__tests__test_task4_exhausted_and_audio_dynamics.py.bak Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py || true
diff Megumin_Live2D_Studio/data/backups/task6_baseline/Megumin_Live2D_Studio__tests__test_task5_streaming_and_zero_desync.py.bak Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py || true
```

- [x] AC02 · 异源 `c001` 清理后精确 `14` 个同源模型、保护模型零改动
  - **映射规则**：R03
  - **验证方式**：遍历 `classified/Megumin/*/*/*.model3.json` 并按分类计数；校验 `c001` `19` 份备份；复跑 [tasks.md](tasks.md) `T6-00` 门禁（其中 R03 保护的 School_Outfit 与 `5` 套原生全身款目录摘要恒定断言）；`test_ac02_*`。
  - **执行环境与前置条件**：`T6-01` 清理完成（[runbook.md](runbook.md) §2.1）。
  - **预期输出**：`C001_CLEANUP_OK 14 {'01_Standard_Variants': 4, '02_Casual_Seasonal': 5, '03_Event_Limited': 5} c001_backups=19`；`T6_00_AC00_PLAN_GATE_OK ... phase=implementation models=14 protected=6 ... backups=38`；`test_ac02_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 双 Python 复核通过：`C001_REMOVED_OK 19 active_models= 14`，`T6_01_BACKUP_AND_C001_CLEANUP_OK 38 14`，`C001_CLEANUP_OK 14 {'01_Standard_Variants': 4, '02_Casual_Seasonal': 5, '03_Event_Limited': 5} c001_backups=19`；`T6-00` 门禁实测 `phase=implementation models=14 protected=6 backups=38`（School_Outfit 与 `5` 套原生全身款 SHA-256 零改动）；`test_ac02_*` 双 Python `1/1 ok`。
  - **证据路径**：`classified/Megumin/`、`Megumin_Live2D_Studio/data/backups/task6_baseline/manifest.sha256.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import collections, hashlib, json, pathlib
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
cls = root / "classified/Megumin"
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert not (cls / "04_Other_Source_FullBody").exists()
models = sorted(cls.glob("*/*/*.model3.json"))
by_cat = dict(sorted(collections.Counter(p.parent.parent.name for p in models).items()))
assert len(models) == 14 and by_cat == {"01_Standard_Variants": 4, "02_Casual_Seasonal": 5, "03_Event_Limited": 5}, by_cat
c001 = {rel: meta for rel, meta in manifest.items() if "/Megumin_Kouma_FullBody_c001/" in rel}
for rel, meta in c001.items():
    assert hashlib.sha256((bdir / meta["backup_file"]).read_bytes()).hexdigest() == meta["sha256"], rel
print("C001_CLEANUP_OK", len(models), by_cat, "c001_backups=" + str(len(c001)))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac02 -v
```

- [x] AC03 · `.moc3` v2 原位零偏移修补、Core 加载与 `texture_01.png` 规格/色差门禁
  - **映射规则**：R04, R09
  - **验证方式**：`8` 套 `.moc3` 与 `task6_baseline` 比对字节长度及 Header + SOT（前 `472` 字节）逐字节一致；`.model3.json` `FileReferences.Textures`；纯标准库解析 `texture_01.png` IHDR；`tools/task6/seam_calibrate.py` 衔接带 `ΔRGB_mean`；`test_ac03_*`（越界 diff `0` 字节、`textureNo == 1`、Core `Moc.fromArrayBuffer` / `Model.fromMoc` 加载、空白区 Alpha）。
  - **执行环境与前置条件**：`T6-02..T6-05` 完成；离线。
  - **预期输出**：`MOC3_ZERO_SHIFT_OK 8`；`seam_calibrate.py` 退出码 `0` 且每套 `ΔRGB_mean <= 6.0`；`test_ac03_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 双 Python 复核通过：`MOC3_ZERO_SHIFT_OK 8`（8 套 `.moc3` 字节长度、Header/SOT 前 `472 B` 与 CountInfo `23` 项逐字节一致，越界差异 `0 B`，对齐填充未改；显式白名单含 `Megumin_Bath` `ArtMesh18 kf1 @ 0x010C00` `709.0 -> 809.0` 与 `Megumin_New_Year_Kimono` 正式版全宽袖振袖 `137` 区间表——`9` 个 `tex_no=1` 网格、`14` 个窄袖线稿条带中性化、`14` 个局部 XY 重塑网格含 `ArtMesh17/73` 肘端内收、`6` 个 `sot[53]` 默认手型参数；偏移与 [design.md](design.md) §3.1 及 `moc3_graft.FIXTURE_TABLE` 完全一致，Cubism Core 加载计数一致，`.model3.json` 仅追加 `textures/texture_01.png`）；8 份 `texture_01.png` 均为 `2048×2048` 8-bit RGBA 且 UV+8px 出血带外非零 alpha 为 `0`；`seam_calibrate.py --models all` 通过，`TASK6_SEAM_CALIBRATE_OK models=8 max_delta=3.52`（和服 `1.01 <= 6.0`）；`test_ac03_*` 双 Python 全绿。
  - **证据路径**：`classified/Megumin/*/*/*.moc3`、`classified/Megumin/*/*/textures/texture_01.png`、`Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`（`test_ac03_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, struct
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
n = 0
for rel, meta in manifest.items():
    if not rel.endswith(".moc3") or "_c001/" in rel:
        continue
    live = (root / rel).read_bytes()
    base = (bdir / meta["backup_file"]).read_bytes()
    assert len(live) == len(base), f"length changed {rel}"
    assert live[:472] == base[:472], f"header/SOT changed {rel}"
    d = (root / rel).parent
    mj = json.loads(next(d.glob("*.model3.json")).read_text(encoding="utf-8"))
    assert mj["FileReferences"]["Textures"] == ["textures/texture_00.png", "textures/texture_01.png"], rel
    head = (d / "textures/texture_01.png").read_bytes()[:33]
    assert head[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]) and struct.unpack(">IIBB", head[16:26]) == (2048, 2048, 8, 6), rel
    n += 1
assert n == 8, n
print("MOC3_ZERO_SHIFT_OK", n)
PY
Megumin_Live_Playground/.venv_qwen/bin/python tools/task6/seam_calibrate.py --models all
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac03 -v
```

- [x] AC04 · 常服 4 形态选项 A：共用贴图、绷带/过膝袜/橙棕明黄翻口长靴与接地
  - **映射规则**：R05
  - **验证方式**：四套 `texture_01.png` SHA-256 相同；`test_ac04_*`（默认姿态 `ArtMesh27` / `ArtMesh63` 世界 `minY`、四套补丁顶点/UV/索引逐值相同、调色板区域采样）；结合 `AC09` `before_after_8.png` 人工复核。
  - **执行环境与前置条件**：`T6-03` 完成。
  - **预期输出**：`STANDARD_TEXTURE_SHARED_OK 1`（四份同一哈希）；`test_ac04_*` 全部 `ok`；人工复核结论（绷带在画面 −X、过膝袜在画面 +X、靴色正确）。
  - **实测日期与结果**：`2026-12-13` 双 Python 复核通过：`STANDARD_TEXTURE_SHARED_OK 1`（四套 `texture_01.png` 共享 SHA-256 `cf9eac4e908557b84d4c4c283485b26adb88f9008119f9b3c0c05ac19a957751`），`ArtMesh27/63` 补丁顶点/UV/索引逐值相同（各改 `2162 B`），默认姿态 `min_y_default=-1797.62 ∈ [-1813, -1783]`，`−X` 白绷带亮度 `> 200`、`+X` 深灰紫过膝袜亮度 `< 110`，各材质中位色均满足 `ΔRGB_mean <= 10.0`；`test_ac04_*` 双 Python `1/1 ok`；`verifier` v2 1:1 实渲与 `before_after_8.png` 视觉审计确认不对称方向正确、外膝无重影（用户最终审美签收见 `AC10` Hold-Point）。
  - **证据路径**：`classified/Megumin/01_Standard_Variants/*/textures/texture_01.png`、`Megumin_Live2D_Studio/data/task6_review/before_after_8.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, pathlib
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
names = ["Megumin_Standard", "Megumin_No_Hat_or_Cape", "Megumin_Standard_Eyepatch", "Megumin_Standard_BeastEars_Variant"]
shas = {hashlib.sha256((root / "classified/Megumin/01_Standard_Variants" / n / "textures/texture_01.png").read_bytes()).hexdigest() for n in names}
assert len(shas) == 1, shas
print("STANDARD_TEXTURE_SHARED_OK", len(shas))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac04 -v
```

- [x] AC05 · 冬装 `W2`：黑短裤 → 裸腿 → 深巧克力棕毛绒翻口冬靴与斗篷遮挡
  - **映射规则**：R06
  - **验证方式**：`test_ac05_*`（默认姿态 `ArtMesh27` / `ArtMesh57` `minY`、`W2` 调色板采样、`ArtMesh143` / `ArtMesh88` / 手臂 `ArtMesh18/25` 相对 `renderOrder`）；对照用户选定的 `W2` 参考图人工复核。
  - **执行环境与前置条件**：`T6-04` 完成。
  - **预期输出**：`test_ac05_*` 全部 `ok`；人工复核结论与 `W2` 一致。
  - **实测日期与结果**：`2026-12-13` 双 Python 复核通过：`Megumin_Winter_Outfit`（改 `1619 B`、`texture_01.png` SHA-256 `d6c6746ad26964af8d2fdd13adbbd4a832693ba3d836f26a909e166b2c7ce709`）左右独立槽位，默认姿态 `min_y_default=-1800.15 ∈ [-1813, -1783]`，`delta_rgb_mean=2.663`（`seam_calibrate=2.77`），黑短裤 → 裸腿 → 米白羊羔毛翻口 → 深巧克力棕冬靴与外侧金色皮扣调色板全通过，`ArtMesh143/88/18/25` `renderOrder` 严格在腿之上；`test_ac05_*` 双 Python `1/1 ok`；`verifier` v2 1:1 实渲与 `before_after_8.png` 视觉审计确认膝部过渡平滑且与 `W2` 一致（用户最终审美签收见 `AC10` Hold-Point）。
  - **证据路径**：`classified/Megumin/02_Casual_Seasonal/Megumin_Winter_Outfit/`、`Megumin_Live2D_Studio/data/task6_review/before_after_8.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac05 -v
```

- [x] AC06 · 泳装与浴巾赤脚：素足裸腿零断层与接地
  - **映射规则**：R07
  - **验证方式**：`test_ac06_*`（泳装 `ArtMesh27` / `ArtMesh33`、浴巾 `ArtMesh27` / `ArtMesh63` 默认姿态 `minY`、衔接带透明缝隙像素行计数、`#FDEEE2` 系采样）；人工复核膝踝脚趾阴影与描边。
  - **执行环境与前置条件**：`T6-05` 完成。
  - **预期输出**：`test_ac06_*` 全部 `ok`；衔接带透明缝隙行 `0`；人工复核结论。
  - **实测日期与结果**：`2026-12-13` 双 Python 复核通过：`Megumin_Swimsuit`（改 `1948 B`、`min_y_default=-1801.68`、`delta_rgb_mean=0.899`、`texture_01.png` `73401942cb8e2f7f390e8783a3e9a9960e729289608e98eb044668ec8ab44253`）与 `Megumin_Bath`（改 `1809 B` 含白名单 `ArtMesh18 kf1 @ 0x10c00 709->809` 交叉臂修复、`min_y_default=-1801.66`、`delta_rgb_mean=0.965`、`texture_01.png` `eebfe087905d4a41f3f9d17e0a8792e5be7aa991dc980ce56784d54b9e4010da`）四条腿均在 `[-1813, -1783]`，`#FDEEE2` 肤色采样通过，`y ∈ [-780, -640]` 衔接带透明缝隙像素行 `0`，`ArtMesh57/56` 与 `ArtMesh82` 遮挡正确；`test_ac06_*` 双 Python `1/1 ok`；`verifier` v2 1:1 实渲与 `00_Sad_01`/`00_Appeal_01` 特写复核确认内膝平滑、交叉臂零反向穿模（用户最终审美签收见 `AC10` Hold-Point）。
  - **证据路径**：`classified/Megumin/02_Casual_Seasonal/Megumin_Swimsuit/`、`classified/Megumin/02_Casual_Seasonal/Megumin_Bath/`、`Megumin_Live2D_Studio/data/task6_review/before_after_8.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac06 -v
```

- [x] AC07 · 新年和服：袴片像素保真 + 白足袋 + 绯鼻绪草履延伸至接地
  - **映射规则**：R08
  - **验证方式**：`test_ac07_*`（`ArtMesh208/209/210` 容量 `20/20/19` 顶点、`66` 索引不变；`ArtMesh210` `9` 个 keyform `xys` 全部改写且 Core 可加载；袴区与 `texture_00` 原袴 UV 区 `ΔRGB_mean <= 6.0`；`y > -1451` 无足袋像素露出；默认姿态 `minY`）；人工复核。
  - **执行环境与前置条件**：`T6-05` 完成。
  - **预期输出**：`test_ac07_*` 全部 `ok`；人工复核结论。
  - **实测日期与结果**：`2026-12-13` 双 Python 与真实 Chrome WebGL 1:1 复核通过：`Megumin_New_Year_Kimono` 正式版全宽袖振袖最终版（`.moc3` `801216 B` 零偏移、`changed_bytes=29963`、SHA-256 `e156d9197d7a3bb8089738612431cd951c92dd3683844cca4cb5cd7d7b0e8cce`，`texture_01.png` SHA-256 `86aa763a9de2ea3c2562f9ad8162058e17e73f631645ebd75c78ab0214331b58`，含 `ArtMesh21/34` 内侧圆弧肘穹顶与细腻深绯轮廓线，双 Python 3.12/3.14 字节一致）：`ArtMesh208/209/210` 容量 `20/20/19` 与 `66` 索引不变，`ArtMesh210` 全部 `9` 个 keyform 改写且 Core 可加载，袴区原像素保真 `seam_calibrate=1.01 <= 6.0`、中央箱褶无缝且 5 瓣白樱完整，`y > -1445` 无足袋像素露出，默认姿态 `min_y_default=-1787.20 ∈ [-1813, -1783]`，白足袋与红鼻绪草履调色板全通过；同步完成真实日式二尺袖全宽袖振袖重制与待机动作 `00_Wait_01` 同步，`test_ac07_*` 双 Python `1/1 ok`（用户签收见 `AC10`）。
  - **证据路径**：`classified/Megumin/03_Event_Limited/Megumin_New_Year_Kimono/`、`Megumin_Live2D_Studio/data/task6_review/before_after_8.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac07 -v
```

- [x] AC08 · `14` 模型全动作 Cubism Core 压测：`0` NaN、`0` 翻转/撕裂、遮挡一致
  - **映射规则**：R10
  - **验证方式**：`tools/task6/cubism_validate.py` 对 `14` 套模型全部 `00_*` 与 `20_Expression_*` 以 `>= 10 fps`（含首末帧）解算，报告写入临时 JSON；`test_ac08_*` 复核报告结构与阈值（和服 warp 外推 `minY` 带见 [design.md](design.md)）。
  - **执行环境与前置条件**：`T6-03..T6-05` 完成；离线（裸 `jsc` + `vendor/live2dcubismcore.min.js`）。
  - **预期输出**：`TASK6_CUBISM_VALIDATE_OK models=14 ...`、退出码 `0`；`test_ac08_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 全量 `14/14` 复跑通过：`TASK6_CUBISM_VALIDATE_OK models=14 frames=34773 nan=0 flipped=0 stretch_violations=0 order_violations=0`（退出码 `0`，`/tmp/megumin_task6_validate.json` 已原样嵌入 `report.json`）：全部 `14` 套 `0` NaN/Infinity、`0` 翻转、`0` 拉伸违规、`0` 遮挡 `renderOrder` 违规、`0` 浴巾交叉臂违规（`1359` 帧）；`School_Outfit` + `8` 套目标模型强制检查 `enforced_unsorted=0`、`enforced_arm_order_0=0`（`45/45` 垂手达标；和服 `00_Wait_01` 与 `Megumin_School_Outfit` 及其他 `13` 套服装 `1:1` 同步标志性右手叉腰待机姿态 `SH_R=-24..-23, ARM_R=15, HAND_R_09=1, HAND_R_ROTATE=20..19, ARM_R_ORDER=1` + 左垂手 `SH_L=11..10.7, ARM_L_ORDER=0.5, HAND_L_06=1, HAND_L_ROTATE +4°`，其余 `5` 组前叉腰动作保持零 `HAND_09` 爪），`5` 套 R03 原生全身款磁盘保持零改动（`native_r03_raw_unsorted=101`、`native_r03_raw_arm_order_0=25`，在 `:8796` 内存规范化）；新年和服最终版 `min_y_default=-1787.20`、全动作外推带 `extrap=[-1838.43, -1775.15] ⊆ [-1840, -1755]`、`band_v=0`、`jump_v=0`（`max_jump=22.52 <= 40.0`），不改父变形器即满足 §4.2/§4.3 硬门禁；`test_ac08_*`（含 `test_ac08_kimono_warp_extrapolation_band_decision_gate` 与 `00_Wait_01` 同步严格断言）双 Python `3/3 ok`。
  - **证据路径**：`/tmp/megumin_task6_validate.json`（复制归档至 `Megumin_Live2D_Studio/data/task6_review/report.json` 对应字段）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python tools/task6/cubism_validate.py --models all --fps 10 --report /tmp/megumin_task6_validate.json
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac08 -v
```

- [x] AC09 · 确定性离线图集：补腿前后、`14` 模型统一接地总览、`8×5` 代表动作
  - **映射规则**：R11
  - **验证方式**：记录 `:8790` / `:18761` PID → 运行 `tools/task6/render_sheets.py` 两次并比对产物 SHA-256 → 再次记录 PID；`test_ac09_*`（`overview_14.png` 按 `dy = -1798 - min_y_default` 对齐接地线，`8` 套修补模型 + `Megumin_School_Outfit` 断言 `minY ∈ [-1813, -1783]`，`5` 套 `R03` 只读原生全身款仅如实记录 `min_y_default`）。
  - **执行环境与前置条件**：`AC08` 通过；离线。
  - **预期输出**：两次 `TASK6_RENDER_SHEETS_OK`；`RENDER_DETERMINISTIC_OK 4`；两次 `lsof` PID 一致；`test_ac09_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 新年和服 `00_Wait_01` 待机同步及内侧圆弧肘穹顶贴图更新后重渲并双运行实测通过：`TASK6_RENDER_SHEETS_OK`、`RENDER_DETERMINISTIC_OK 4`，最新 SHA-256 为 `before_after_8.png` `2173b297107ee69a1f0279c3c92e9c0b97fa8f567f3832f88bfbd52098beb5e2`、`overview_14.png` `303600d06fb4c136b5d2ab7ca6a2892aa3f54435314425b435eb592da746fc77`、`motion_8x5.png` `55077361e8bae0b429c9b616deafd58e1c565bc79a42c5f3bdce1b860f5b6cd8`、`report.json` `4904f3c1392c788af4d281d154b50e26bc0a5ce7d8229cb0b39da386de925f35`；`9` 套断言模型均在 `[-1801.68, -1787.20] ⊆ [-1813, -1783]`，`5` 套原生全身款如实记录 `min_y_default` 并按 `dy=-1798.0-min_y_default` 对齐；`:8790`（PID `68390`）与 `:18761`（PID `74371`）PID 不变；`test_ac09_*` 双 Python `1/1 ok`。
  - **证据路径**：`Megumin_Live2D_Studio/data/task6_review/{before_after_8.png,overview_14.png,motion_8x5.png,report.json}`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -t -nP -iTCP:8790 -sTCP:LISTEN; lsof -t -nP -iTCP:18761 -sTCP:LISTEN
Megumin_Live_Playground/.venv_qwen/bin/python tools/task6/render_sheets.py --out Megumin_Live2D_Studio/data/task6_review
shasum -a 256 Megumin_Live2D_Studio/data/task6_review/before_after_8.png Megumin_Live2D_Studio/data/task6_review/overview_14.png Megumin_Live2D_Studio/data/task6_review/motion_8x5.png Megumin_Live2D_Studio/data/task6_review/report.json > /tmp/megumin_task6_render_run1.sha256
Megumin_Live_Playground/.venv_qwen/bin/python tools/task6/render_sheets.py --out Megumin_Live2D_Studio/data/task6_review
shasum -a 256 -c /tmp/megumin_task6_render_run1.sha256 && echo 'RENDER_DETERMINISTIC_OK 4'
lsof -t -nP -iTCP:8790 -sTCP:LISTEN; lsof -t -nP -iTCP:18761 -sTCP:LISTEN
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac09 -v
```

- [x] AC10 · 独立 `:8796` 检视台 Chrome `1440×900` 实拍与用户视觉审阅 Hold-Point
  - **映射规则**：R11
  - **验证方式**：按 [runbook.md](runbook.md) §4 启动 `tools/task6/preview_server.py`（`127.0.0.1:8796`），冒烟敏感路径 `404`，Chrome `1440×900` 逐一加载 `14` 套模型与 `5` 个代表动作并截图；`test_ac10_*`（预览服务路由白名单与穿越防护）；按 §5 交付审阅包，记录用户原话。
  - **执行环境与前置条件**：`AC09` 通过；宿主机端口绑定与 Chrome；`:8790` / `:18761` 不重启。
  - **预期输出**：`preview_http=200`、`env_http=404`、`backup_http=404`、穿越变体 `404`；Console `0` error、Network `0` 失败；`Screenshot: <abs path> | <description>` 登记；用户反馈原文（通过或返工点）已记录后才可勾选。
  - **实测日期与结果**：`2026-12-13` 全部完成并通过用户视觉 Hold-Point 闭环：
    - **首轮实拍与两轮反馈处理**：用户先后反馈 (1) 手臂穿模与动作异常（RC#1–RC#4 全部修复），(2) 新年和服外肘 V 型凹陷/折角、前臂窄袖横向切断线、待机右手僵硬爪等问题并要求按真实和服结构重制全宽袖振袖（彻底清除临时 `tight_sleeve`/A-B 方案）。
    - **用户 Hold-Point 原话签收**：审阅全宽袖振袖重制版后，用户原话反馈：**「很不错，服饰基本没有问题了，就是待机动作我希望和其他服装同步，动作同步一下就行了」**。
    - **新年和服 `00_Wait_01` 待机同步与内侧圆弧肘穹顶精修**：按用户要求将 `Megumin_New_Year_Kimono/motions/00_Wait_01.motion3.json` 自 `task6_motion_baseline` 恢复并按 Cubism 4 排序 + `PARAM_ARM_L_ORDER=0.5`，与 `Megumin_School_Outfit` 及全部其余 `13` 套服装实现 `92/95` 曲线逐字节 `1:1` 同步（保留标志性右手叉腰 `SH_R=-24..-23, ARM_R=15, HAND_R_09=1, HAND_R_ROTATE=20..19, ARM_R_ORDER=1` 与左垂手 `SH_L=11..10.7, ARM_L_ORDER=0.5` 及完全一致的头身呼吸节奏；仅左垂手采用 `HAND_L_06` + `ROTATE +4.0` 使指尖自然垂落宽振袖内侧）；同步在纯 `tools/task6/texture_synth.py`（零 `.moc3` 改动）为 `ArtMesh21/34` 顶内缘雕刻平滑椭圆圆弧穹顶与细腻深绯轮廓线（消除 `SH_L=+11` 时在深蓝袴上沿的多边形折角），重生成 `texture_01.png`（`86aa763a9de2ea3c2562f9ad8162058e17e73f631645ebd75c78ab0214331b58`，双 Python 字节一致），其余 `13` 套模型与和服 `.moc3` 及另 `30` 个动作 SHA-256 零改动。
    - **独立 `:8796` 检视台与真实 Chrome 158 WebGL 1:1 终审（`wait-verifier` 独立通过）**：`:8796`（PID `31569`，日志 `/tmp/megumin_task6_preview_8796.log` 含 `TASK6_PREVIEW_SERVER_READY http://127.0.0.1:8796/`，`test_ac10_*` 双 Python 全绿）在真实 Chrome 158 WebGL（Metal ANGLE M4 Pro、`2200×1638` 2x Retina、`60 FPS`、`0` console/page/log/network/HTTP 错误）对同步后 `00_Wait_01`（`t=0.0` 与 `t=3.25s`，`Live minY -1790.2`）与 `Megumin_School_Outfit` 并排 1:1 审阅并抽检 `DEFAULT`/`00_Happy_02`/`00_Skill_01`/`00_Shame_01`/`00_Appeal_01`/`00_Serious_01`/下半身全部通过；最新 `1440×900` 实拍已归档至 `Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png`（`1,837,232 B`，SHA-256 `7df221e07817615fac051e7716554a780e5f6df2952e6a6bd1be9229692653b0`），并排 1:1 对比拼图归档于 scratch `compare_05_wait01_sync_1to1.png`（`2616×2154`，`2,348,023 B`，SHA-256 `e1d29db3a3cde2ea0b7ee02948d189e203e47ad739418ec3e7834526e7b1b5da`）。`:8790`（PID `68390`）、`:18761`（PID `74371`）与正式库（`integrity ok turns 50 max_id 318`）全程零扰动。
    - Screenshot: /Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png | 1440x900 live :8796 Chrome 158 WebGL capture of Megumin_New_Year_Kimono playing synced 00_Wait_01 (0 errors, 60 FPS, Live minY -1790.5)
  - **证据路径**：`Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png`、`/tmp/megumin_task6_preview_8796.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'preview_http=%{http_code}\n' 'http://127.0.0.1:8796/'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8796/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'backup_http=%{http_code}\n' 'http://127.0.0.1:8796/data/backups/task6_baseline/manifest.sha256.json'
curl --noproxy 127.0.0.1 --path-as-is -sS -o /dev/null -w 'traversal_http=%{http_code}\n' 'http://127.0.0.1:8796/../Megumin_Live2D_Studio/.env'
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac10 -v
```

- [x] AC11 · 双 Python 全量回归、`8/8` 裸 `jsc -m`、现网 PID 与正式库零扰动
  - **映射规则**：R01, R13
  - **验证方式**：实施前后各记录 `:8790` / `:18761` PID、`/api/status`、正式库只读 `integrity_check` 与 `dialogue_turns` 计数；双运行时 `unittest discover`；`8/8` 裸 `jsc -m`；`git rev-list --count eea6243..HEAD` 只读复核 Task 6 期间无未授权提交。
  - **执行环境与前置条件**：`T6-07` 测试对齐完成；宿主机（含回环桩端口绑定）。
  - **预期输出**：两次 `Ran N tests ... OK`（`N >= 137`，`0` 失败、`0` 跳过）；`8` 次 `jsc` 退出码 `0`；两端口 PID 前后一致；`integrity ok` 且计数只随用户真实对话变化；新增提交数为 `0`（或全部为用户明确授权的提交）。
  - **实测日期与结果**：`2026-12-13` 新年和服 `00_Wait_01` 同步终版宿主机双 Python 全量回归通过：`Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）`Ran 151 tests in 52.879s — OK`（`0` 失败、`0` 跳过）；`/Users/aqua_night/.local/bin/python3`（`3.14.6`，无 numpy/PIL）`Ran 151 tests in 52.799s — OK`（`0` 失败、`0` 跳过）；`8/8` 裸 `jsc -m` 全绿（`JSC_8_OF_8_OK`）；生产 `:8790`（PID `68390`）与 `:18761`（PID `74371`）PID 前后零变动，正式库只读核验 `integrity ok turns=50 max_id=318` 零污染；`git rev-list --count eea62436e870ad9198cb7510a8378cf1aa01c2ee..HEAD == 0`；全部 `52` 处只读锚点、`6` 套 R03 保护模型及 `7` 套其他已补腿模型 SHA-256 零改动。
  - **证据路径**：`Megumin_Live2D_Studio/data/task6_review/report.json`、`Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`、`doc/handoffs/2026-12-13-task6-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0])'
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
git rev-list --count eea62436e870ad9198cb7510a8378cf1aa01c2ee..HEAD
```

- [x] AC12 · Task 7 规格三处归档、入口与追加式交接
  - **映射规则**：R12, R14
  - **验证方式**：在 `doc/task6/design.md`、`doc/project-config.md`、规划交接（及实施交接）中扫描 Task 7 `8` 类关键词；`README.md` 指向 Task 6 五文件与最新交接；`doc/handoffs/README.md` 历史行只追加；复跑 [tasks.md](tasks.md) `T6-00` 门禁。
  - **执行环境与前置条件**：`T6-07` 收尾（实施交接已追加）；只读。
  - **预期输出**：`TASK7_SPEC_ARCHIVED_OK 3` 与 `T6_00_AC00_PLAN_GATE_OK ...`，退出码 `0`。
  - **实测日期与结果**：`2026-12-13` 实测通过：`TASK7_SPEC_ARCHIVED_OK 3`（且追加的 `doc/handoffs/2026-12-13-task6-implemented.md` 同步包含全部 `8` 类 Task 7 规格）；[README.md](../../README.md) 指向 Task 6 五文件与最新交接；[doc/handoffs/README.md](../handoffs/README.md) `14` 条历史行与 `2026-12-12-task6-plan-finalized.md` 行逐字节不变、末尾追加 `2026-12-13-task6-implemented.md`；复跑 `T6-00` 门禁退出码 `0`（`phase=implementation models=14 protected=6 backups=38 git_new_commits=0`）。
  - **证据路径**：`doc/task6/design.md`、`doc/project-config.md`、`doc/handoffs/2026-12-12-task6-plan-finalized.md`、`doc/handoffs/2026-12-13-task6-implemented.md`、`README.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
regex_groups = {
    "wardrobe_11": [r"11`?\s*套"],
    "three_slot_state_machine": [r"无帽", r"3\s*槽", r"魔导帽"],
    "physics_profile": [r"Profile"],
    "unlock_motions": [r"00_Excite_02", r"102_めぐみん"],
    "camera_toggle": [r"半身"],
    "interrupt_tts": [r"打断"],
    "vfx_presets": [r"特效"],
    "ai_costume_awareness": [r"90%", r"自主换装"],
}
files = ["doc/task6/design.md", "doc/project-config.md", "doc/handoffs/2026-12-12-task6-plan-finalized.md"]
for rel in files:
    txt = (root / rel).read_text(encoding="utf-8")
    missing = [g for g, pats in regex_groups.items() if not all(re.search(p, txt) for p in pats)]
    assert not missing, f"{rel} missing Task 7 groups {missing}"
readme = (root / "README.md").read_text(encoding="utf-8")
assert "doc/task6/tasks.md" in readme and "doc/handoffs/2026-12-12-task6-plan-finalized.md" in readme
print("TASK7_SPEC_ARCHIVED_OK", len(files))
PY
```

## 自检记录

- `2026-12-12` `ops-author` 实跑 [tasks.md](tasks.md) `T6-00` 门禁（Layer 0 自检，不替代 `verifier` 独立复核）：输出记录于下一行。
- 自检输出（退出码 `0`）：`T6_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=14 acs=13 stages=8 readonly_anchors=52 handoff_rows=14+1 phase=planning models=15 protected=6 target_changed=0 studio_changed=0 backups=0 git_new_commits=0 blocks={'bash': 36, 'python': 19, 'js': 1, 'json': 2, 'mermaid': 3}`。
- 同次兼容性复跑：历史门禁 `doc/task1/tasks.md`（`AC00_PLAN_CHECK_OK: 23 docs`）、`doc/task2/tasks.md` `T2-00`、`doc/task3/tasks.md` `T3-00`（`handoffs_rows=15`）、`doc/task4/tasks.md` `T4-00`（`handoffs_rows=15`）退出码均为 `0`；`doc/task5/tasks.md` `T5-00` 退出码 `1`，失败点为门禁第 `244` 行 `assert not (root / ".git").exists() ...`（其前 `46` 处锚点与 `13` 条历史交接行断言全部通过），属用户 Git 初始化导致的既有失效，按 board `#8` 留待 `T6-07`。
- 同日全量单测基线（宿主机，需回环端口绑定）：`.venv_qwen` `3.12.14` `Ran 137 tests in 44.351s — FAILED (failures=3)`；`/Users/aqua_night/.local/bin/python3` `3.14.6` `Ran 137 tests in 43.274s — FAILED (failures=3)`；两者失败均仅为 `test_task3` `test_01`、`test_task4` `test_01`、`test_task5` `test_ac01` 的 `.git` 断言（`134/137`）。注意：沙盒外裸 `python3` 解析为 `/Users/aqua_night/.venvs/global/bin/python3`（`3.11.15`，同样 `134/137`），故 Task 6 命令写绝对路径。
