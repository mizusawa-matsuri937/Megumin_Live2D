# 2026-12-12 · Task 6 KonoFan 同源 8 套缺腿/缺脚 Live2D 模型补全、异源 c001 清理与多姿态视觉检视方案定稿（AC00 通过） 交接

- 当前范围、阶段与完成项：
  - **Task 6 五文件方案定稿（仅 `T6-00` / `AC00` 完成）**：`doc/task6/{spec,design,tasks,checklist,runbook}.md` 由 `spec-author`、`design-author`、`ops-author` 依据 `forensics` 只读取证（board `#11`）分工编制，`verifier` 负责独立对抗复核；本交接、[README.md](../../README.md) 当前任务入口、[doc/project-config.md](../project-config.md) 事实校正与 [doc/handoffs/README.md](README.md) 追加行同步完成。
  - **实施阶段状态（严格未提前执行）**：`T6-01`–`T6-07` 与 `AC01`–`AC12` 全部未勾选（`计划，未执行`）；规划期未创建 `Megumin_Live2D_Studio/data/backups/task6_baseline/`、未创建 `tools/task6/`，`classified/` 与 `Megumin_Live2D_Studio/` 零改动；生产 `:8790`（Task 5 正式版）与 `:18761`（Apple MLX `8bit` Worker）未触碰。
  - **用户确认的 Task 6 决策（锁定于 `R01`–`R14`）**：
    1. **原位双贴图补腿（`R04`、`R09`）**：沿用校服版参考补丁（`Megumin_Live2d.zip` 原件与现役 `Megumin_School_Outfit` 同为 `586112 B`，差异仅 `2164 B`，落在 SOT#41 `textureNos`、#69 `drawOrders`、#71 `xys`、#78 `uvs`、#79 `positionIndices`），对 `8` 套模型做 Cubism `.moc3` v2 零偏移修补：文件长度、Header、SOT `102` 项、CountInfo `23` 项不变，只改 `PartFoot` 网格 `textureNo 0 -> 1`、局部顶点、UV、同容量三角形索引与必要遮挡 `drawOrder`，`.model3.json` 追加 `textures/texture_01.png`；`texture_01.png` 为 `2048×2048` 8-bit RGBA，空白区 Alpha `0`，衔接带 `ΔRGB_mean <= 6.0`；默认姿态脚底 `minY ∈ [-1813, -1783]`（对齐校服 `-1797.6`）。
    2. **逐套服装方案（`R05`–`R08`）**：常服 4 形态（`Megumin_Standard`、`Megumin_No_Hat_or_Cape`、`Megumin_Standard_Eyepatch`、`Megumin_Standard_BeastEars_Variant`）选项 A 共用贴图——画面 −X 腿白绷带（衔接 `#F7F4F6`）、+X 腿深灰紫过膝袜（衔接 `#5D4D5C`）、暖橙棕靴筒 + 明黄翻口长靴；冬装 `Megumin_Winter_Outfit` 用户选定 `W2`——黑短裤（`#25232F`）→ 裸腿 → `#5A332B` 系深巧克力棕冬靴 + 米白羊羔毛翻口 + 外侧金色小皮扣；泳装 `Megumin_Swimsuit` 与浴巾 `Megumin_Bath` 赤脚（`#FDEEE2` 系）；新年和服 `Megumin_New_Year_Kimono` 的 `ArtMesh208/209/210` 本身就是藏青行灯袴三片（最低 `-1450.6`，无足袋/草履几何），采用复合 `texture_01.png`（袴片原像素 + 袴摆下白色分趾足袋与红/绯鼻绪草履），`ArtMesh210` 全部 `9` 个 keyform 改写，warp 外推（`ly ≈ -0.09..-0.10`）的动作稳定性交由 `AC08` 实测。
    3. **异源 c001 清理（`R02`、`R03`）**：先把 `8` 套目标模型 `.moc3` + `.model3.json`（`16` 份）、`c001` 全部 `19` 个文件、`3` 份含 `.git` 断言的测试共 `38` 项备份到 `task6_baseline/`（`0o444` + `manifest.sha256.json`），再删除 `classified/Megumin/04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001` 与空父目录，活跃模型收敛为 `14` 个；`Megumin_School_Outfit` 与 `5` 套原生全身款全程零改动。
    4. **全动作压测、确定性图集与 Hold-Point（`R10`、`R11`）**：`14` 套模型全部 `00_*` 与 `20_Expression_*` 以 `>= 10 fps` 经裸 `jsc` + Cubism Core 解算（`0` NaN/Infinity、`0` 翻转/撕裂、遮挡一致）；`Megumin_Live2D_Studio/data/task6_review/` 交付 `before_after_8.png`、`overview_14.png`、`motion_8x5.png`、`chrome_1440x900.png`、`report.json`；独立只读检视台 `127.0.0.1:8796`（不占用 `:8790` / `:18761`）；**用户审阅反馈记录之前 Task 6 不宣告完成**。
    5. **工具位置与依赖**：实施期工具位于仓库根 `tools/task6/`（`moc3_graft.py`、`seam_calibrate.py`、`texture_synth.py`、`cubism_validate.py`、`cubism_headless.mjs`、`render_sheets.py`、`preview_server.py`、`preview/`），标准库优先（PNG 用 `zlib` + `struct`），numpy 仅作 `.venv_qwen` 下可选加速；既有测试对 `Megumin_Live2D_Studio/**/*.py` 做标准库白名单 AST 扫描、`js/` 必须恰好 `8` 个模块、仓库根不得出现 `data/`，因此工具不进 Studio；新增测试 `Megumin_Live2D_Studio/tests/test_task6_leg_graft.py` 以 `importlib.util.spec_from_file_location` 加载工具。
  - **Task 7 已确认规格（`R12`，完整锁定于 [design.md](../task6/design.md) 与 [project-config.md](../project-config.md)）**：
    1. `14` 套同源模型归并为 `11` 套主服装衣橱；
    2. 常服统一入口默认「无帽 + 无披风 + 无眼罩」，3 槽配饰状态机（头饰 / 披风 / 眼罩），魔导帽⊥兽耳且禁止二者直接跳变；
    3. 每套服装专属二阶物理链 Profile（`physics-engine.js` TypedArray 零 GC）；
    4. 导演与预演台开放 `00_Excite_02`（兽耳）与 `102_めぐみん`（晚礼服）；
    5. 全身/半身镜头切换按钮与统一脚底基线取景；
    6. 换装时立即打断当前语音；
    7. 提供多组不同风格换装特效（如红魔法阵与红金粒子、星光烟雾、火焰爆发等）及可选提示音供用户挑选；
    8. AI 实时感知服装与配饰状态，被要求换装时 `90%~100%` 傲娇害羞地照换，并可按情境自主换装（结构化 `costume_action` 输出）。
  - **定稿交付物**：
    - [spec.md](../task6/spec.md)：五个 H2 按序；`R01`–`R14` 共 `14` 条规则、`AC00`–`AC12` 共 `13` 项验收（AC→Rule 映射按 board `#1` 锁定，双向零孤儿）。
    - [design.md](../task6/design.md)：总体管线、`.moc3` v2 零偏移修补协议与坐标反算、`8` 套模型逐套蓝图与色卡、离线渲染与 `:8796` 检视台、异常与回滚、Task 7 路线图专章（含 3 槽 `stateDiagram-v2`）及三态事实区分表。
    - [tasks.md](../task6/tasks.md)：`T6-00`（`[x]` / `AC00`）→ `T6-01`（`38` 项备份与 `c001` 清理）→ `T6-02`（修补器、色差标定、无头校验）→ `T6-03`（常服 4 形态）→ `T6-04`（冬装 `W2`）→ `T6-05`（泳装/浴巾赤脚、和服足袋草履）→ `T6-06`（全动作压测、图集与 `:8796` 实拍）→ `T6-07`（`.git` 断言最小对齐、双 Python 回归、现网零扰动、Hold-Point 与交接）。
    - [checklist.md](../task6/checklist.md)：与 `spec.md` `AC00..AC12` 1:1 同序（`AC00` 已勾选，`AC01..AC12` 保持 `计划，未执行` 并附可复制命令）。
    - [runbook.md](../task6/runbook.md)：`task6_baseline/` 备份（拒绝覆盖）与完整性校验、`c001` 清理/恢复、单模型与整体回滚（`texture_01.png` 归档到 `data/backups/task6_rollback/` 而非删除）、`:8796` 启停（只停自身 PID，复核现网 PID 不变）与用户审阅 Hold-Point 流程。

- 已有改动、分支与提交：
  - 仓库已由用户初始化 Git：`main` = `origin/main` = `eea6243`（`feat: initial public release of Megumin Live2D Studio (Tasks 1–5)`）；`.gitignore` 忽略 `classified/`、`models/`、`Megumin_Live2D_Studio/data/backups/`、`Megumin_Live2D_Studio/data/*.sqlite3`、`.env`、`*.zip`，因此模型资产回滚只依赖 `task6_baseline/`。
  - 本轮仅新增 `doc/task6/` 五文件与本交接文件，并修改 [README.md](../../README.md)、[doc/project-config.md](../project-config.md)（校正「未初始化 Git」、写明 Task 6 对 `classified/` 的限定授权与 `tools/task6/` 位置、补充 Task 7 路线摘要）与 [doc/handoffs/README.md](README.md)（末尾追加 `1` 行，原 `14` 行逐行不变）。**未执行任何 `git add` / `git commit` / `git push`**，上述改动保留在工作区等待用户决定。

- 验收与证据：
  - **规划期基线事实（只读实测）**：用户 Git 初始化后，`doc/task5/tasks.md` `T5-00` 门禁在 `assert not (root / ".git").exists()` 处退出码 `1`；全量单测 `134/137`（`2026-12-12` 宿主机实跑 `.venv_qwen` `3.12.14` 与 `/Users/aqua_night/.local/bin/python3` `3.14.6` 均为 `Ran 137 tests ... FAILED (failures=3)`），失败仅为 `test_task3_choreography_director.py:215`、`test_task4_exhausted_and_audio_dynamics.py:217`、`test_task5_streaming_and_zero_desync.py:292` 三处 `.git` 不存在断言（coordinator board `#8` 裁定：`T6-01` 备份、`T6-07` 最小非削弱对齐，并同步 `test_task5` 的 `UNTOUCHED_6_TEST_SHA256` 与 `ALIGNED_LEGACY_METHODS`）。`doc/task4/tasks.md` `T4-00` 与 `doc/task3/tasks.md` `T3-00` 门禁退出码 `0`。
  - **`T6-00` / `AC00` 门禁**（`2026-12-12` `ops-author` 自检，`tasks.md` 与 `checklist.md` 两个入口均退出码 `0`）：`T6_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=14 acs=13 stages=8 readonly_anchors=52 handoff_rows=14+1 phase=planning models=15 protected=6 target_changed=0 studio_changed=0 backups=0 git_new_commits=0 blocks={'bash': 36, 'python': 19, 'js': 1, 'json': 2, 'mermaid': 3}`；历史 `T1`–`T4` 门禁复跑退出码 `0`。`verifier` 独立复核结论以 board 记录为准。
  - **环境提醒**：沙盒外裸 `python3` 解析为 `/Users/aqua_night/.venvs/global/bin/python3`（`3.11.15`），Task 6 命令一律用 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）。

- 遗留问题与下一步（新会话实施接力）：
  1. 新会话先只读复跑 [tasks.md](../task6/tasks.md) `T6-00` 门禁与 [runbook.md](../task6/runbook.md) §6 现网巡检，确认仍为 `phase=planning`；**任何删改 `classified/` 或测试之前**，先执行 runbook §1.1 备份并以 §1.2 校验：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' || true
```

  2. 按 `T6-01` → `T6-07` 顺序小步实施，每通过一项 AC 按分层证据回填 [checklist.md](../task6/checklist.md)；和服 warp 外推若在 `AC08` 全动作压测中超出外推带或拉伸阈值，按 [design.md](../task6/design.md) §4.3 决策门带 `report.json` 数据交用户二选一裁定（不得擅自改父变形器索引），不降低 `minY` 区间、`ΔRGB_mean <= 6.0` 与 `0` NaN 门槛。
  3. `T6-06` 完成后按 runbook §5 把审阅包交给用户，逐模型记录「通过 / 重调」原话；用户 `8/8` 明确通过后再执行 `T6-07` 收尾，更新 [README.md](../../README.md) 并追加 `task6-implemented` 交接（不覆盖历史交接）。
  4. Task 7 在新会话按 design.md 路线图新建 `doc/task7/` 并先过 `AC00`；提交与推送只在用户明确授权时执行。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)、前序交接 [2026-12-12-task5-implemented.md](2026-12-12-task5-implemented.md)
  - Task 6 五文件方案：[spec.md](../task6/spec.md)、[design.md](../task6/design.md)、[tasks.md](../task6/tasks.md)、[checklist.md](../task6/checklist.md)、[runbook.md](../task6/runbook.md)
