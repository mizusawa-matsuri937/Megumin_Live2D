# Task 7：11 套主服装衣橱、常服 3 槽配饰状态机、专属二阶物理、多预设换装特效与 AI 实时着装感知变装系统 验收记录

验收输入与预期见 [spec.md](spec.md)，技术设计见 [design.md](design.md)，执行阶段见 [tasks.md](tasks.md)，备份/热重载/在线 E2E/生产恢复/四级回滚见 [runbook.md](runbook.md)。本清单与 `spec.md` `AC00..AC14` 严格 1:1 同序且 `Rule` 映射完全一致。证据分层：**L0** 方案与只读门禁（`AC00`）、**L1** 备份/标准库/路由白名单与静态契约校验（`AC01`、`AC02`、`AC11`、`AC12`）、**L2** 裸 `jsc -m` 与进程内假套接字/本地桩单测（`AC03`–`AC10`）、**L3** 宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` 全链路在线验收与正式库零污染核验（`AC13`）、**L4** 文档归档与门禁收口（`AC14`）。当前为**实施验收完成态（`2026-12-13`）**：`AC00..AC14`（`15/15`）已全部实测通过并勾选。

- [x] AC00 · 五文件方案、入口交接同步、`14` 模型与 Studio 规划期只读门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) `T7-00` 门禁（下方命令从 `tasks.md` 提取同一 `T7_00_GATE` 脚本运行，杜绝副本漂移）：校验 `5` 份 Task 7 文档 + `4` 份入口/交接文档存在且无占位符/密钥/断链；全部代码块通过 `zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`.venv_qwen` `3.12.14` 与 `/Users/aqua_night/.local/bin/python3` `3.14.6`）`SyntaxWarning=error` 编译、`jsc checkModuleSyntax`、`json.loads` 与 Mermaid 语法校验；`spec.md` 精确五个 H2、`R01..R16`、`AC00..AC14` 与锁定映射双向零孤儿；`tasks.md` `T7-00..T7-08` 覆盖锁定与生命周期；`checklist.md` 1:1 字段与勾选纪律；`59` 处只读文件锚点（含全部 `16` 份历史交接与 `doc/task1`–`doc/task6`）、`16+1` 条交接索引行、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、规划期 `Megumin_Live2D_Studio/` `310` 个受控文件摘要零改动、`js/` 精确 `8` 个模块以及 `git rev-list --count eea6243..HEAD == 0`；并同步复跑历史 `doc/task6/tasks.md` `T6-00` 与 `doc/task4/tasks.md` `T4-00` 门禁确认退出码 `0`。
  - **执行环境与前置条件**：宿主机或沙盒 `zsh`，`Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）、`/Users/aqua_night/.local/bin/python3`（`3.14.6`）、macOS `jsc`、`git`（只读子命令）；全程只读，不启动服务，不读 `.env`，不打开正式 `data/memory.sqlite3`。
  - **预期输出**：末行打印 `T7_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=16 acs=15 stages=9 readonly_anchors=59 handoff_rows=16+1 phase=planning models=14 studio_changed=0 backups=0 git_new_commits=0 blocks={...}`，退出码 `0`（`T7-01` 创建 `task7_baseline/` 后自动切换为 `phase=implementation` 并校验 `12` 项备份与 `pre_task7.bak`）。
  - **实测日期与结果**：`2026-12-13` `t7-ops` 自检实跑下方命令及历史 `T6-00` / `T4-00` 门禁均退出码 `0`（完整终端输出见本文件末尾「自检记录」）；`t7-verifier` 独立对抗复核结论以 board 记录为准。
  - **证据路径**：`doc/task7/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-13-task7-plan-finalized.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task7/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T7_00_GATE'\n([\s\S]*?)\nT7_00_GATE\n", txt)
assert m, "T7-00 gate script not found in doc/task7/tasks.md"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root))
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · 工程边界、`12` 项只读基线备份、`pre_task7` 数据库热备与既有默认契约兼容
  - **映射规则**：R01, R02
  - **验证方式**：按 [runbook.md](runbook.md) §1.3 校验 `task7_baseline/manifest.sha256.json`（`12` 项 `.bak` `0o444` + SHA-256）与 `memory.sqlite3.pre_task7.bak`（`0o444` + `integrity_check == ok`）；双 Python 标准库 AST 导入白名单扫描、`8/8` 裸 `jsc -m`、危险 HTML API `0` 命中；`test_ac01_*` 验证无参 `GET /api/model` 仍返回 `Megumin_School_Outfit`（`19×9`、`00_Skill_02 == "爆裂虚脱"`）、敏感路径与备份目录 `404`、`classified/` `14` 套模型与 `59` 处只读锚点零改动。
  - **执行环境与前置条件**：`T7-01` 完成；离线双 Python + `jsc`，不触碰正式库写入。
  - **预期输出**：`STDLIB_AND_BOUNDARIES_OK` 两行、`8` 个 ESM 模块 `jsc -m` 退出码 `0`、`test_ac01_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L1）：`TASK7_BASELINE_BACKUP_OK 12 9caf30ffbc155da0...`、`TASK7_SQLITE_SNAPSHOT_OK bytes=184320 mode=0o444 sha256=adc4d798... logical_sha256=1d8389339b0e0007`、`TASK7_BASELINE_VERIFY_OK entries=12 changed=12 models=14`；双 Python `3.12.14` / `3.14.6` 标准库 AST 白名单、`8/8` 裸 `jsc -m`、`0` 危险 HTML API 及 `test_ac01_*`（`3/3`）双运行时全绿。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task7_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task7.bak`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac01_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" - <<'PY'
import ast, pathlib, py_compile, sys
studio = pathlib.Path("Megumin_Live2D_Studio")
local = {p.stem for p in studio.glob("*.py")} | {"server", "llm_client", "memory_store", "rag_retriever", "build_knowledge"} | {p.stem for p in (studio / "tests").glob("*.py")}
bad = []
for p in sorted(studio.rglob("*.py")):
    if "__pycache__" in p.parts or "backups" in p.parts:
        continue
    py_compile.compile(str(p), doraise=True)
    for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else ([node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else [])
        for n in names:
            top = n.split(".")[0]
            if top not in sys.stdlib_module_names and top not in local:
                bad.append((str(p), n))
assert not bad, bad
assert len(list((studio / "js").glob("*.js"))) == 8
print("STDLIB_AND_BOUNDARIES_OK", sys.version.split()[0])
PY
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac01 -v
```

- [x] AC02 · `11` 套主服装目录、`GET /api/costumes` 与安全白名单资产路由（兼容 `..model3.json` 双点文件名）
  - **映射规则**：R03
  - **验证方式**：`test_ac02_*` 进程内假套接字请求 `GET /api/costumes`（断言精确 `11` 套主服装、`14` 套承载模型、`5` 组特效预设、`default_outfit == "school_outfit"`）、`GET /api/model?costume=<id>&carrier=<carrierId>`、以及 `14` 套模型的 `.model3.json` / `.moc3` / `.physics3.json` / `textures/*.png` / `motions/*.motion3.json`（含 `Cafe_Worker`、`Evening_Dress`、`Legendary_Adventurer` 含连续双点 `..model3.json`、单引号 `'`、右方括号 `]` 与 `102_めぐみん.motion3.json` 的真实路径）；同时对抗测试未知 ID、跨服装/载体错配、`..` / `%2e%2e` 路径段穿越、反斜杠与非白名单后缀一律返回 `404`。
  - **执行环境与前置条件**：`T7-01` 完成；离线进程内假套接字，无需绑定端口。
  - **预期输出**：`14/14` 模型真实资产路由 `200`（含 `5` 套原生全身款内存规范化零写盘），全部越界/未知/穿越请求 `404`；`test_ac02_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L1/L2）：`T7_01_BACKUP_AND_CATALOG_OK 12 11 14`、`14/14` 载体资产（含 `..model3.json`、`'`、`]`、`102_めぐみん.motion3.json`）及 Native-5 内存规范化/女仆 `0x14E1C` `710->810` 内存修补（磁盘保持 `710.0`）全部 `200`，穿越/错配/非法后缀全 `404`，`test_ac02_*`（`4/4`）双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac02_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac02 -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac02 -v
```

- [x] AC03 · 常服 `3` 槽配饰状态机（裸基底起步、`wizard_hat ⊥ beast_ears` 两步过渡）与 `12` 组合无缺发/无残影遮罩
  - **映射规则**：R04
  - **验证方式**：`test_ac03_*` 在裸 `jsc -m` 下穷举测试 `DEFAULT_STANDARD_SLOTS`（`{ headgear: 'none', cape: 'off', eyepatch: 'off' }`）、`planSlotTransition()` 全边表（同态 `noop`、相邻 `direct`、`wizard_hat <-> beast_ears` 自动拆解 `via_none` 两步、非法槽位拒绝）以及全部 `12`（`3 × 2 × 2`）种槽位组合的载体选择与 Cubism Core 实模参数/遮罩解算（`PartsHat` Part 遮罩、斗篷 `10` 网格 Drawable 遮罩、绝不在 `Eyepatch.moc3` 隐藏眼罩露空白左眼窝、`beast_ears + eyepatch: 'on'` 隐藏 `BeastEars` `13` 个左眼球网格并同步眼罩贴片顶点零漂移）。
  - **执行环境与前置条件**：`T7-02` 完成；离线裸 `jsc -m` + `vendor/live2dcubismcore.min.js`。
  - **预期输出**：`12/12` 组合载体与可见 Drawable 集合精确匹配预期、跨头饰请求 100% 经 `none` 两步过渡；`test_ac03_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实拍）：`test_ac03_*`（`2/2`）双 Python + 裸 `jsc -m` 穷举 `12` 组合 / `84` 状态转移与实模 Cubism Core 遮罩全绿；实机 Chrome `1440×900` 确认裸基底起步、`wizard_hat <-> beast_ears` 锁止提示与 `via_none` 两步拆解、`beast_ears + eyepatch` 伴生 `ArtMesh144` 眼罩贴合无空白眼窝。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac03_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac03 -v
```

- [x] AC04 · `14` 模型专属二阶物理链 `PHYSICS_PROFILES`、动态自由度掩码与 `< 0.15ms/帧` 零 GC 预算
  - **映射规则**：R05
  - **验证方式**：`test_ac04_*` 结合裸 `jsc -m` 与 `14` 套真实 `.moc3` 参数表，逐模型核验 `PHYSICS_PROFILES` 声明的每个 `PARAM_*` 在对应 `.moc3` 中真实存在、极性与量程一致（含 `Evening_Dress` `PARAM_HAIR_BACK_02`、`Legendary_Adventurer` `7` 个 `[-10, 10]` 参数半量程缩放、`Winter_Outfit` 绝不触碰离散显隐开关 `PARAM_CLOAK_CHANGE_R/L`、`New_Year_Kimono` 宽振袖 `PARAM_SLEEVE_SHAKE` 双臂耦合、以及常服隐藏帽/斗篷时的 `Uint8Array` 掩码归零），并对每套 Profile 执行 `10,000` 帧稳态热循环压测与 AST 零分配扫描。
  - **执行环境与前置条件**：`T7-03` 完成；离线裸 `jsc -m` + `14` 套只读 `.moc3`。
  - **预期输出**：`14/14` 模型物理绑定 `0` 缺失/`0` 越界/`0` NaN，`P-0..P-3` 四档手感生效，稳态单帧均值 `< 0.15ms` 且热循环 `0` 逐帧对象分配；`test_ac04_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2）：`14/14` 真实 `.moc3` 绑定 `0` 缺失/`0` 零位移，`Legendary_Adventurer` 半量程 `10.0`、`Winter` 零触碰 `PARAM_CLOAK_CHANGE_R/L`、`Kimono` `armX` 耦合、`P-0..P-3` 单调递增、`10,000` 帧 `17-DOF` `0.00183ms/帧`（`< 0.15ms`）；已增补已销毁 `coreModel` UAF 守卫回归 `test_ac04_destroyed_coremodel_uaf_guard_in_setProfile_and_setSlotMask`，`test_ac04_*`（`3/3`）双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/physics-engine.js`、`Megumin_Live2D_Studio/js/motion-choreography.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac04_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac04 -v
```

- [x] AC05 · 专属动作（`00_Excite_02` / `102_めぐみん`）按模型动态解锁与 `14` 模型 `00_Skill_02` 闭眼保护
  - **映射规则**：R06
  - **验证方式**：`test_ac05_*` 验证导演引擎与预演台动作池按激活承载模型动态切换：`Megumin_Standard_BeastEars_Variant` 解锁 `00_Excite_02`（`2.33s`），`Megumin_Evening_Dress_Star_Show` 解锁 `102_めぐみん`（`0.1s` Wink 姿态平滑插值定格、定格期抑制自动 `eyeBlink` 保持 `PARAM_EYE_L_OPEN == 0` 且放行原生星光 `PARAM_LIGHT`），切回其余 `12` 套模型自动收敛为标准 `19×9`；同时在全部 `14` 套模型上校验 `00_Skill_02` 爆裂虚脱闭眼保护（`PARAM_EYE_L/R_OPEN -> 0.005`、`PARAM_LIGHT == 0`）与 `wLipSync` 口型参数应用一致。
  - **执行环境与前置条件**：`T7-03` 完成；离线裸 `jsc -m` + `14` 套只读模型动作资产。
  - **预期输出**：专属动作仅在对应承载模型正权重可达且切装后零悬空引用，`102_めぐみん` Wink 定格不破功，`14/14` 模型 `00_Skill_02` 闭眼保护通过；`test_ac05_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac05_*`（`2/2`）双 Python + 裸 `jsc -m` 全绿；Chrome WebGL 实测 `BeastEars` 解锁 `00_Excite_02`（`20` 动作并自动亮相播放）、`Evening_Dress` 解锁 `102_めぐみん`（`20` 动作，`PARAM_EYE_L_OPEN=0`、`PARAM_EYE_R_OPEN=1.5`、`PARAM_LIGHT=26.457` 稳定保持 `> 960ms`）、其余 `12` 载体收敛回 `19×9`，`config/emotion_map.json` SHA-256 零改动。
  - **证据路径**：`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac05_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac05 -v
```

- [x] AC06 · `14` 模型统一脚底基线归一化取景与 `全身 / 半身` 平滑镜头切换
  - **映射规则**：R07
  - **验证方式**：`test_ac06_*` 在 `1440×900` 舞台画布尺寸下代入 `14` 套模型实测 `min_y_default`、`PartHead.cy = 1492.63` 与最大帽尖/法袍包围盒计算 `full` 与 `half` 镜头参数：断言 `full` 模式下 `14/14` 模型默认脚底对齐同一屏幕像素地板线（误差 `< 1px`）、常服切换帽/兽耳时 `scale` 恒定零缩放跳变、`Legendary_Adventurer` 帽尖与宽法袍四边零裁切，`half` 模式下 `14/14` 模型头部像素高度一致且 `full <-> half` 切换经过 `>= 250ms` 平滑单调插值并持久化至 `localStorage`。
  - **执行环境与前置条件**：`T7-04` 完成；离线裸 `jsc -m`。
  - **预期输出**：`14/14` 模型 `full` 地板线对齐、`0` 裁边、`>= 250ms` 缓动单调收敛；`test_ac06_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac06_*`（`2/2`）双 Python 全绿；Chrome `1440×900` 实测 `11/11` 服装 `full` 地板线精确对齐 `805.6px`（`floorSpreadPx=0.0`），`half -> full` `320ms` 缓动单调收敛（`0.319331 -> 0.312523 -> 0.253666 -> 0.189134 -> 0.180593`），`Legendary_Adventurer` 高帽与大法袍完整入画零裁切。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac06_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac06 -v
```

- [x] AC07 · 播音中途手动换装立即 `interrupt()` 打断、`switchSeq` 并发互斥与连续 `>= 15` 次热切零泄漏
  - **映射规则**：R08, R15
  - **验证方式**：`test_ac07_*` 模拟流式对话与 TTS 播音进行中用户手动调用换装：断言严格先触发 `DialogueController.interrupt()`（`turnId` 递增、流/预取取消、音频总线停音、口型归零）再开始加载新模型；模拟快速连点并发换装，断言单调 `switchSeq` 丢弃过期加载且仅最新服装挂载舞台，旧模型执行 `removeChild` + `destroy({ children: true, texture: true, baseTexture: true })` 与 `beforeModelUpdate` 解绑；连续执行 `20`（`>= 15`）次跨服装与槽位热切，断言舞台活跃模型子节点恒为 `1`、`AudioContext` 与 `voiceSourceBus`/`wlipsyncNode` 重建次数恒为 `0`。
  - **执行环境与前置条件**：`T7-04` 完成；离线裸 `jsc -m` 桩环境。
  - **预期输出**：手动换装 100% 先 `interrupt()`、并发竞态 `0` 僵尸实例、`20` 次热切纹理销毁 `20` 次且音频硬件图重建 `0` 次；`test_ac07_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac07_*`（`4/4`，含实机 WebGL UAF 回归 `test_ac07_standard_slot_uaf_bare_to_wizard_hat_to_beast_ears`）双 Python 全绿；Chrome 实测播音中手动切女仆装 `interrupted=true`（停音、口型归零 `0`、`turnId 0->2`），连续 `21` 次热切 `20/20` 完整纹理销毁、`pixiAppCount=1`、`pixiChildren=2`、`audioCtxDeltaDuringSwaps=0`、切后 `wLipSync` `openY=0.9389`。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac07_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac07 -v
```

- [x] AC08 · `4+1` 组可选零 GC 换装视觉特效、峰值遮罩换模时序与纯 WebAudio 合成音效
  - **映射规则**：R09
  - **验证方式**：`test_ac08_*` 逐一驱动 `crimson_magic_circle`、`starry_smoke`、`flame_burst`、`petal_swirl` 与 `none` 五种预设完成全生命周期帧步进：断言整套换装在特效遮罩峰值窗口触发底层模型替换回调、常服单槽切换走紧凑局部特效、`none` 模式立即切换、粒子/图形对象池容量恒定且热循环 `0` 逐帧堆分配；验证合成魔力音效默认关闭、开启时仅使用原生 WebAudio 节点合成且不发起任何外部音频文件请求。
  - **执行环境与前置条件**：`T7-05` 完成；离线裸 `jsc -m`。
  - **预期输出**：`5/5` 预设时序与峰值回调准确、对象池零扩容零逐帧分配、默认静音且无外部音频依赖；`test_ac08_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac08_*`（`2/2`）双 Python + 裸 `jsc -m` 全绿（`5,000` 帧 `0.0012ms/帧` 零重分配）；Chrome 实测 `5/5` 预设试演与切换全 `ok`、`sfxEnabled=false` 默认关闭、无外部音频请求。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac08_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac08 -v
```

- [x] AC09 · `L0/L1` 实时着装上下文注入与 `IncrementalSegmentStreamParser` 顶层 `costume_action` 流式协议
  - **映射规则**：R10, R11
  - **验证方式**：`test_ac09_*` 验证 `POST /api/chat/stream` 与 `POST /api/chat`：（1）缺省 `costume_state` 回退 `school_outfit` 100% 向后兼容，传入合法主服装与常服 `3` 槽时将精确外观与槽位明细注入 `dynamic_context` 且 `messages[0]` `persona.txt` 保持字节不变；（2）任意字节切分 SSE 下，无论顶层 `"costume_action"` 位于 `"segments"` 之前或之后（以及触发 `max_segments` 截断时），每个语音段都在自身 `}` 闭合瞬间流式吐出，`done` 事件携带经白名单与 `planSlotTransition` 校验归一化后的 `costume_action`；（3）未知服装、非法槽位或格式损坏的 `costume_action` 静默降级为 `null` 且绝不丢失已解析的语音段，`mock` 模式支持确定性触发。
  - **执行环境与前置条件**：`T7-06` 完成；离线双 Python + 临时隔离 SQLite（不触正式库）。
  - **预期输出**：段落流式吐出零延迟回退、前置/后置/非法 `costume_action` 全部符合契约；`test_ac09_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac09_*`（`2/2`）双 Python 全绿（`messages[0]` 静态前缀缓存与 `SQLiteMemoryStore` 4 表结构不变，前置/后置/截断/非法 `costume_action` 全部符合契约）；真实 `deepseek-chat` 在 `standard`（兽耳+眼罩、无披风）下准确说出实时着装与 3 槽明细。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac09_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac09 -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac09 -v
```

- [x] AC10 · `90%–100%` 傲娇照换、婉拒后连续请求 `100%` 保底、情境自主换装冷却门控与当轮 TTS 零自我打断
  - **映射规则**：R11
  - **验证方式**：`test_ac10_*` 校验：（1）`prompts/persona.txt` 完整声明 `90%–100%` 傲娇/害羞照换规则、连续坚持强制照换与情境自主换装触发条件，且全部示例通过 `cp932`、`30..95` 字长、`eyeGlow:true` 与 `BAD_JA_WORDS`（零 `'べ、別に'`）门禁；（2）服务端 `L1` 会话账本在检测到上一轮 `compliance == "refuse_tsundere"` 且用户连续要求换装时强制注入 `100%` 照换指令并在必要时兜底补齐目标 `costume_action`，在 `trigger == "autonomous"` 未满冷却（`< 10 min` 或间隔 `< 3` 轮）时自动抑制高频自发换装；（3）前端 `DialogueController` 执行当轮响应产出的 `costume_action` 时，`interrupt()` 调用次数严格为 `0`，当轮全部语音段正常播完且模型协同特效完成切换。
  - **执行环境与前置条件**：`T7-06` 完成；离线双 Python + 裸 `jsc -m`。
  - **预期输出**：人设禁词零违规、连续二次请求 `100%` 照换、自主换装冷却门控准确、当轮自身 TTS 自我打断 `0` 次；`test_ac10_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L2 + L3 实测）：`test_ac10_*`（`3/3`）与 `test_task2_bilingual_persona.py` 双 Python 全绿（`0` 禁词违规、当轮 `interrupt()` 调用 `0` 次）；真实 `deepseek-chat` `22` 样本实测首轮照换 **`21/22 = 95.45%`**、自然未满额样本（`S16_hat_to_ears`）次轮坚持 `100%`（`1/1`）两步照换、自主换装 T1 触发 + T2 冷却抑制全通过。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac10_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac10 -v
```

- [x] AC11 · 工作台衣橱/槽位/镜头/特效 UI 控件与 `48` 个 `window.__MEGUMIN_STUDIO__` 超集契约钩子
  - **映射规则**：R12
  - **验证方式**：`test_ac11_*` 静态与裸 `jsc -m` 校验 `index.html` / `style.css` 衣橱卡片 `#wardrobeCard`、常服 `#standardSlotBar` `3` 槽互斥锁止交互、舞台 `#btnFrameFull`/`#btnFrameHalf`、`#costumeVfxSelect`/`#btnPreviewCostumeVfx`/`#chkCostumeSfx` 及 `0` 处危险 HTML API；核验 `window.__MEGUMIN_STUDIO__` 完整保留既有 `40` 个方法名与返回语义，并精确新增 `8` 个方法（`getCostumeCatalog`、`getCostumeState`、`setCostume`、`setStandardSlot`、`getCameraMode`、`setCameraMode`、`setCostumeVfxPreset`、`previewCostumeVfx`）共 `48` 个钩子。
  - **执行环境与前置条件**：`T7-07` 完成；离线双 Python + 裸 `jsc -m`。
  - **预期输出**：`40` 既有钩子 + `8` 新增钩子 = `48` 钩子全部可调用且契约结构一致、危险 HTML API `0` 处；`test_ac11_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-13` 通过（L1 + L3 实测）：`STUDIO_UI_AND_48_HOOKS_OK 48`、`0` 危险 HTML API、`test_ac11_*`（`2/2`）双 Python 全绿；Chrome `1440×900` 实测 `window.__MEGUMIN_STUDIO__` 精确 `48` 个函数钩子且展开全部衣橱/槽位栏 `overlapPx2 === 0`。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（`test_ac11_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac11 -v
```

- [x] AC12 · 双 Python 全量回归（`151` + 新增用例）、`8/8` 裸 `jsc -m`、`9/11` 旧测试零改动与正式库零污染
  - **映射规则**：R02, R13
  - **验证方式**：校验 `9` 份未对齐旧测试文件 SHA-256 100% 零改动；用 AST 比对 `test_task4_exhausted_and_audio_dynamics.py` 与 `test_task5_streaming_and_zero_desync.py` 相对于 `task7_baseline/` 的差异严格仅限于 `test_12` 方法体、`ALIGNED_LEGACY_METHODS` 与 `test_ac01` 钩子数超集断言（断言数不减）；在 `.venv_qwen`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）下运行 `unittest discover` 全量套件及 `8/8` 裸 `jsc -m`；比对回归前后正式 `data/memory.sqlite3` SHA-256 与 `integrity_check`。
  - **执行环境与前置条件**：`T7-01..T7-08` 代码与单测完成；具备回环端口绑定权限的宿主机终端。
  - **预期输出**：`UNTOUCHED_9_TESTS_OK 9`、`ALIGNED_2_TESTS_SCOPE_OK`、双运行时 `Ran N tests ... OK`（`N > 151`，`0` 失败、`0` 跳过）、`8/8` `jsc -m` 退出码 `0`、正式库前后字节哈希与 `integrity_check == ok` 不变。
  - **实测日期与结果**：`2026-12-13` 通过（L1/L2，独立 `verifier` 实跑）：`UNTOUCHED_9_TESTS_OK 9`，`test_task4`/`test_task5` AST 差异仅限 `3` 处允许锚点且断言数递增（`2->3`、`1->3`）；Python `3.12.14` `Ran 183 tests in 59.541s — OK`，Python `3.14.6` `Ran 183 tests in 59.759s — OK`（`151` 既有 + `32` 新增，`0` 失败 `0` 跳过），`ALL_8_JSC_ESM_OK 8`；正式 `data/memory.sqlite3` 前后字节哈希与 `logical_sha256=1d8389339b0e0007`（`integrity=ok`）不变。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`、`Megumin_Live2D_Studio/data/backups/task7_baseline/manifest.sha256.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, pathlib

tdir = pathlib.Path("Megumin_Live2D_Studio/tests")
untouched_9 = {
    "test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "test_task2_rag_eval_matrix.py": "2549a248f2b2d675c91283b4f01e449f0dfb146a00d3e8191efe34513672587d",
    "test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "test_tts_low_latency.py": "cc5d35252b0618e866fed2f77437291b2c8756861ece20a0d031ed60f1311e7a",
}
for name, sha in untouched_9.items():
    assert hashlib.sha256((tdir / name).read_bytes()).hexdigest() == sha, name
print("UNTOUCHED_9_TESTS_OK", len(untouched_9))
PY
diff Megumin_Live2D_Studio/data/backups/task7_baseline/tests__test_task4_exhausted_and_audio_dynamics.py.bak Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py || true
diff Megumin_Live2D_Studio/data/backups/task7_baseline/tests__test_task5_streaming_and_zero_desync.py.bak Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py || true
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] AC13 · 宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` 全链路在线 E2E 与生产恢复零污染
  - **映射规则**：R14
  - **验证方式**：按 [runbook.md](runbook.md) §2.2（清理残留 `:8796`）、§4（保留热态 `:18761` 并以 `/tmp/megumin_task7_e2e.sqlite3` 热重载 `:8790`）、§5（Chrome `1440×900` 实测 `11` 套主服装遍历与发声口型、常服 `3` 槽含 `wizard_hat ⊥ beast_ears` 两步过渡与 `beast_ears + eyepatch`、`00_Excite_02` 与 `102_めぐみん` 专属动作、`全身/半身` 镜头缓动、`4` 组换装特效、播音中途手动打断换装、真实 `deepseek-chat` 着装感知问答 + `>= 20` 样本 `>= 90%` 傲娇照换率及婉拒后二次请求 `100%` 照换 + 情境自主换装不自我打断 TTS、`overlapPx2 === 0`、Console/Network `0` 错误、日志 `0` 条 `sk-`）及 §6.1（恢复生产 `:8790` 指向正式库并核验正式库 `logical_sha256` 零变化）。
  - **执行环境与前置条件**：`AC12` 通过；宿主机 Apple Silicon Metal GPU、真实 `DEEPSEEK_API_KEY`（`.env` `0o600`，全程不读取明文）与 Chrome `1440×900`。
  - **预期输出**：`11/11` 服装 WebGL 零报错加载且口型同步、真实 DeepSeek 傲娇照换率 `>= 90%`（连续坚持 `100%`）、`overlapPx2 === 0`、`:18761` PID 全程未变、生产 `:8790` 恢复在线且正式库 `logical_sha256` 与 `pre_task7.bak` 100% 一致、实拍截图人工目视复核登记完成。
  - **实测日期与结果**：`2026-12-13` 通过（L3，含实机 WebGL UAF 缺陷闭环后完整复跑）：
    - 清理残留 `:8796`（PID `31569` -> `[]`），隔离库 `:8790` 路由 `6/6` 全绿；
    - 真实 Chrome `1440×900`：`CHROME_E2E_DONE hooks=48 outfits=11 floorSpreadPx=0.0 swaps=21 destroys=20 interruptOk=True aiOutfit=swimsuit autoOutfit=new_year_kimono autoTrigger=autonomous overlapPx2=0 consoleErr=0 pageExc=0 netFail=0 httpErr=0 shots=6`（`rHatOk=true`、`rEarsOk=true` `via_none` 两步并自动播放 `00_Excite_02`、`102_めぐみん` Wink 定格 `eyeL=0 / PARAM_LIGHT=26.457` 保持 `> 960ms`、`audioCtxDeltaDuringSwaps=0`、切后 `wLipSync` `openY=0.9389`、AI 变装与自主换装当轮 `turnDelta=1` 零自我打断）；
    - 真实 `deepseek-chat` `22` 样本压测：首轮照换 **`21/22 = 95.45%`**，自然未满额样本（`S16_hat_to_ears`）次轮坚持 **`100%`（`1/1`）**，自主换装 T1 触发 + T2 冷却抑制全通过；
    - 生产恢复复验：`:8790`（PID `82875`）与 `:18761`（PID `74371` 全程未重启）在线，`LIVE_COSTUMES_OK 11 14`、`LIVE_DEFAULT_MODEL_OK Megumin_School_Outfit`、`env_http=404`、`backup_http=404`、`backup7_http=404`，全部日志 `sk-` 为 `0`，正式库 `FORMAL_DB_STATUS integrity=ok counts={"dialogue_turns": 50, "user_profile_facts": 1, "explosion_scores": 0} max_id=318 logical_sha256=1d8389339b0e0007` 零污染；
    - `6` 张 `1440×900` 实拍截图均已逐张人工目视复核无穿帮/无裁切/零重叠：
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/01_school_default_wardrobe.png | Cold-start default school_outfit at 1440x900 with #wardrobeCard expanded (0 overlap)
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/02_standard_beast_ears_eyepatch.png | Standard beast_ears + cape + eyepatch mid 00_Excite_02 debut pose, companion eyepatch fit, #standardSlotBar locked wizard_hat (overlapPx2=0)
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/03_evening_dress_wink_pose.png | Evening dress exclusive 102_めぐみん Wink pose (PARAM_EYE_L_OPEN=0 held >960ms, PARAM_LIGHT=26.457 starlight)
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/04_legendary_full_floor_align.png | Legendary Adventurer full view with tall hat tip & wide robe in-frame on 805.6px floor baseline
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/05_ai_costume_change_subtitle.png | Real deepseek-chat AI swimsuit switch with active wLipSync vowel bar mid-speech (turnDelta=1, zero self-interrupt)
      - Screenshot: /Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/06_autonomous_context_change.png | Real deepseek-chat autonomous New Year shrine -> new_year_kimono full view (trigger=autonomous, petal_swirl, turnDelta=1)
  - **证据路径**：[runbook.md](runbook.md) §4–§6.1、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task7.bak`、`/Users/aqua_night/.gemini/antigravity/brain/0840341a-77fe-44d7-bd1e-d2650332fa9b/scratch/e2e_shots/{chrome_e2e_report.json,deepseek_benchmark_report.json,01..06*.png}`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:18761 -sTCP:LISTEN
lsof -nP -iTCP:8790 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/costumes' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; d = json.load(sys.stdin); assert len(d["outfits"]) == 11 and len(d["carriers"]) == 14; print("LIVE_COSTUMES_OK", len(d["outfits"]), len(d["carriers"]))'
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); assert m["id"] == "Megumin_School_Outfit" and len(m["motions"]) == 19 and len(m["expressions"]) == 9; print("LIVE_DEFAULT_MODEL_OK")'
grep -c 'sk-' /tmp/megumin_studio_8790_prod.log Megumin_Live_Playground/logs/worker_qwen.log || true
```

- [x] AC14 · 规划/实施归档同步、追加式交接索引与历史门禁全绿收口
  - **映射规则**：R16
  - **验证方式**：确认 `doc/task7/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（保留全部 `16` 条历史行不变并仅在末尾追加 Task 7 交接行）及 `doc/handoffs/2026-12-13-task7-*.md` 完整一致；复跑 `doc/task7/tasks.md` `T7-00`、历史 `doc/task6/tasks.md` `T6-00` 与 `doc/task4/tasks.md` `T4-00` 门禁脚本，并核验 `git rev-list --count eea6243..HEAD == 0`（无未授权提交）。
  - **执行环境与前置条件**：`T7-08` 收尾完成；只读门禁复核。
  - **预期输出**：`T7_00_AC00_PLAN_GATE_OK ... phase=implementation ...`、`T6_00_AC00_PLAN_GATE_OK ...`、`T4_00_AC00_PLAN_GATE_OK ...` 三项门禁退出码均为 `0`。
  - **实测日期与结果**：`2026-12-13` 通过（L4）：`doc/task7/{tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（保留 `16` 条历史行 + 规划行，末尾追加 `2026-12-13-task7-implemented.md`）同步完成；实跑 `T7-00`（`phase=implementation backups=12 readonly_anchors=59 models=14 git_new_commits=0`）、`T6-00`、`T4-00`、`T3-00`、`T2-00`、`T1-00` 全退出码 `0`。
  - **证据路径**：`doc/task7/`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-13-task7-plan-finalized.md`、`doc/handoffs/2026-12-13-task7-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
gates = [
    ("doc/task7/tasks.md", r"<<'T7_00_GATE'\n([\s\S]*?)\nT7_00_GATE\n"),
    ("doc/task6/tasks.md", r"<<'T6_00_GATE'\n([\s\S]*?)\nT6_00_GATE\n"),
    ("doc/task4/tasks.md", r"Megumin_Live_Playground/\.venv_qwen/bin/python - <<'PY'\n([\s\S]*?)\nPY\n"),
]
for rel, pat in gates:
    m = re.search(pat, (root / rel).read_text(encoding="utf-8"))
    assert m, f"gate not found in {rel}"
    r = subprocess.run([py, "-"], input=m.group(1), text=True, cwd=str(root), capture_output=True)
    assert r.returncode == 0, f"{rel} failed:\n{r.stdout}\n{r.stderr}"
    print(rel, "->", r.stdout.strip().splitlines()[-1])
PY
```

## 自检记录

- `2026-12-13` `t7-ops` 实跑 [tasks.md](tasks.md) `T7-00` 与本文件 `AC00` 门禁（Layer 0 规划门禁自检，双 Python `3.12.14` / `3.14.6` + `jsc`，不替代 `t7-verifier` 独立对抗复核）：
- `T7-00` / `AC00` 实测输出（退出码 `0`）：`T7_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=16 acs=15 stages=9 readonly_anchors=59 handoff_rows=16+1 phase=planning models=14 studio_changed=0 backups=0 git_new_commits=0 blocks={'bash': 42, 'python': 23, 'js': 7, 'json': 2, 'mermaid': 3}`。
- 同次历史只读门禁兼容性复跑（全部退出码 `0`）：
  - `doc/task6/tasks.md` `T6-00`：`T6_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=14 acs=13 stages=8 readonly_anchors=52 handoff_rows=14+1 phase=implementation models=14 protected=6 target_changed=9 studio_changed=1 backups=38 git_new_commits=0 blocks={'bash': 36, 'python': 19, 'js': 1, 'json': 2, 'mermaid': 3}`（`doc/task6/checklist.md` `AC12`：`TASK7_SPEC_ARCHIVED_OK 3`）；
  - `doc/task4/tasks.md` `T4-00`：`T4_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=311 readonly_anchors=39 handoffs_rows=17 blocks={'bash': 35, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 5}`；
  - `doc/task3/tasks.md` `T3-00`（`handoffs_rows=17`）、`doc/task2/tasks.md` `T2-00`、`doc/task1/tasks.md` `T1-00`（`AC00_PLAN_CHECK_OK: 25 docs, 15 impl rules, 18 ACs`）均退出码 `0`。
