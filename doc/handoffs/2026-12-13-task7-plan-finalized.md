# 2026-12-13 · Task 7 惠惠 11 套主服装变装衣橱、常服 3 槽配饰状态机、14 模型专属物理与 AI 着装感知互动系统方案定稿（AC00 通过）交接

- 当前范围、阶段与完成项：
  - **Task 7 五文件方案定稿（仅 `T7-00` / `AC00` 完成）**：`doc/task7/{spec,design,tasks,checklist,runbook}.md` 由 `t7-spec`、`t7-design`、`t7-ops` 依据 `t7-forensics` 只读取证事实表（board `#48`）与三方接口锁定（board `#49`–`#51`）协同编制；同步完成 [README.md](../../README.md) 当前任务入口、[doc/project-config.md](../project-config.md) 状态更新、[doc/handoffs/README.md](README.md) 末尾追加行及本交接记录。
  - **实施阶段状态（严格未提前执行）**：`T7-01`–`T7-08` 与 `AC01`–`AC14` 全部保持未勾选（`计划，未执行`）；规划期未创建 `Megumin_Live2D_Studio/data/backups/task7_baseline/` 与 `memory.sqlite3.pre_task7.bak`，`Megumin_Live2D_Studio/`、`classified/Megumin/`（`14` 套已验收同源模型）、`tools/task6/`、`doc/task1/`–`doc/task6/` 及既有 `16` 份历史交接 100% 零改动；生产 `:8790`、`:18761` 与正式 `data/memory.sqlite3` 全程零触碰。
  - **三方锁定的 Task 7 核心架构契约（`R01`–`R16`）**：
    1. **模块与 `12` 文件基线备份边界（`R01`、`R02`）**：历史只读门禁 `doc/task6/tasks.md` `T6-00` L351 硬锁 `len(Megumin_Live2D_Studio/js/*.js) == 8`，故 `js/*.js` 严格维持 **`8` 个模块（`8 -> 8`）**（仅增量修改 `live2d-stage.js`、`physics-engine.js`、`motion-choreography.js`、`choreography-director.js`、`dialogue-controller.js`，其余 `3` 个音频/口型模块零改动）；`config/emotion_map.json`、`memory_store.py`、`rag_retriever.py` 与 `9/11` 份既有单测保持 SHA-256 零改动。`T7-01` 实施前将 `10` 份源码/人设与 `2` 份做钩子超集最小对齐的旧测试（共 `12` 项）备份至只读 `0o444` `task7_baseline/`，并在线热备 `memory.sqlite3.pre_task7.bak`（`0o444`）。
    2. **`14` 模型归并 `11` 套主服装与分段防穿越路由（`R03`）**：`11` 个规范服装 ID 锁定为 `standard`（统合 `4` 套常服变体）、`school_outfit`（首启默认）、`winter_outfit`、`swimsuit`、`bath`、`pajamas`、`cafe_worker`、`evening_dress`、`legendary_adventurer`、`maid`、`new_year_kimono`；新增 `GET /api/costumes`（返回 `outfits` `11` 项、`carriers` `14` 项、`vfx_presets` `5` 项），无参 `GET /api/model` 保持 `Megumin_School_Outfit` `19×9` 向后兼容并扩展 `?costume=<outfitId>&carrier=<carrierId>`，静态路由 `/models/<carrierId>/<relPath>`（兼容 `/model/<carrierId>/<relPath>`）按 URL 解码后路径段 `".." in parts` + `os.path.realpath` 闭合校验（兼容 `Cafe_Worker`/`Evening_Dress`/`Legendary_Adventurer` 的 `..model3.json` 双点文件名），并在响应内存中对 `5` 套只读原生全身款完成 `.motion3.json` `Curves` 排序、垂手 `PARAM_ARM_*_ORDER` 提升及女仆 `ArtMesh240` `4B` 修补（`classified/` 零写盘）。
    3. **常服 `3` 槽配饰状态机与 `12` 组合零穿帮遮罩（`R04`）**：切入 `standard` 默认裸基底 `{ headgear: 'none', cape: 'off', eyepatch: 'off' }`；`planSlotTransition()` 禁止 `wizard_hat <-> beast_ears` 直接跳变，程序/AI 请求自动拆解为 `via_none` 两步有序过渡（UI 佩戴其一时锁止另一项）；锁定 `12`（`3×2×2`）组合载体与遮罩（`PartsHat` 部件遮罩、`PartUpperBody` `10` 个披风网格 Drawable 遮罩、严禁在左眼 `13` 网格已烘焙隐藏的 `Eyepatch.moc3` 反向隐藏眼罩、`beast_ears + eyepatch: 'on'` 在 `BeastEars` 上遮罩 `13` 个左眼球网格并挂载伴随 Core `11` 骨骼参数驱动的零误差眼罩 `PIXI.SimpleMesh`）。
    4. **`14` 模型二阶物理 `PHYSICS_PROFILES` 与专属动作动态解锁（`R05`、`R06`）**：基于实测位移极性建立 `MAX_BODY_DOFS = 20` 定容 TypedArray 零 GC 物理链（含 `Evening_Dress` `PARAM_HAIR_BACK_02` 直驱、`Legendary_Adventurer` `7` 个 `[-10, 10]` 参数 `halfSpan = 10.0` 缩放、冬装排除离散开关 `PARAM_CLOAK_CHANGE_R/L`、和服 `PARAM_SLEEVE_SHAKE` 双臂耦合及常服槽位 `Uint8Array` 动态掩码，稳态 `< 0.15ms/帧`）；按承载模型动态解锁 `00_Excite_02`（兽耳 `2.33s`）与 `102_めぐみん`（晚礼服 `0.10s` 左闭右睁 Wink + `PARAM_LIGHT = 26.457` 星光定格，抑制 `eyeBlink` 防冲掉 Wink），`14/14` 模型保持 `00_Skill_02` 闭眼保护。
    5. **统一脚底基线镜头、打断换装、`switchSeq` 热切与 `4+1` 零 GC 特效（`R07`、`R08`、`R09`、`R15`）**：利用 `14` 模型恒定 `PartHead.cy = 1492.63` 与固定身体世界跨度（`full` `4320×2500` 对齐逐模型 `min_y_default` 地板线、摘帽零缩放跳变；`half` `2390×2200`）配合 `#btnFrameFull` / `#btnFrameHalf` `320ms`（`>= 250ms`）三次缓动；用户手动换装必先调用 `DialogueController.interrupt()` 停音归零，单调 `switchSeq` 串行化加载并以 `destroy({ children: true, texture: true, baseTexture: true })` 彻底释放 `2048×2048` WebGL 纹理，连续 `>= 15` 次热切保持 `AudioContext`/`voiceSourceBus`/`wlipsyncNode` 单实例零重建；内置 `crimson_magic_circle`、`starry_smoke`、`flame_burst`、`petal_swirl`、`none` 五档零 GC 特效预设（峰值遮蔽换模）与默认关闭的纯 WebAudio 程序化魔力音效。
    6. **AI 实时着装感知、顶层 `costume_action` 流式解析、`90%–100%` 傲娇照换与 `48` 钩子超集（`R10`、`R11`、`R12`）**：`POST /api/chat[/stream]` 支持可选 `costume_state` 注入 `dynamic_context`（保持 `messages[0]` `persona.txt` 静态前缀缓存）与 `StudioHTTPServer` 会话台账；`IncrementalSegmentStreamParser` 扩展 `st = 10/11` 支持前置/后置顶层 `costume_action` 且语音段保持 `0ms` 闭合即出；`persona.txt` 严守 `cp932` 与零 `'べ、別に'` 禁词红线，实现 `90%–100%` 害羞嘴硬照换、上一轮 `refuse_tsundere` 后连续要求服务端确定性 `100%` 保底照换及 `>= 10 min` & `>= 3` 轮冷却的情境自主换装（AI 当轮换装**绝不调用 `interrupt()` 自我打断当轮 TTS**）；`window.__MEGUMIN_STUDIO__` 超集新增 `8` 钩子至精确 `48` 项（仅对齐 `test_task4` `test_12` 方法体与 `test_task5` `ALIGNED_LEGACY_METHODS`/`test_ac01`）。

- 已有改动、分支与提交：
  - Git 基线提交保持 `eea62436e870ad9198cb7510a8378cf1aa01c2ee`（`git rev-list --count eea6243..HEAD == 0`，**零未授权 `git commit` / `git push`**）。
  - 本轮仅新增 `doc/task7/{spec,design,tasks,checklist,runbook}.md` 与本交接文件，更新 [README.md](../../README.md)、[doc/project-config.md](../project-config.md) 并在 [doc/handoffs/README.md](README.md) 末尾追加 `1` 行（原 `16` 条历史行逐字节不变）。

- 验收与证据（L0 规划门禁）：
  - **`T7-00` / `AC00` 门禁实测**（`2026-12-13` `t7-ops` 自检，[tasks.md](../task7/tasks.md) 与 [checklist.md](../task7/checklist.md) 双入口均退出码 `0`）：`T7_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=16 acs=15 stages=9 readonly_anchors=59 handoff_rows=16+1 phase=planning models=14 studio_changed=0 backups=0 git_new_commits=0 blocks={'bash': 42, 'python': 23, 'js': 7, 'json': 2, 'mermaid': 3}`。
  - **历史只读门禁兼容性复跑**（全部退出码 `0`）：`doc/task6/tasks.md` `T6-00`（`phase=implementation models=14 protected=6 backups=38 git_new_commits=0`）与 `AC12`（`TASK7_SPEC_ARCHIVED_OK 3`）、`doc/task4/tasks.md` `T4-00`（`handoffs_rows=17`）、`doc/task3/tasks.md` `T3-00`（`handoffs_rows=17`）、`doc/task2/tasks.md` `T2-00`、`doc/task1/tasks.md` `T1-00`（`25 docs`）。`t7-verifier` 独立对抗复核结论以 board 记录为准。

- 遗留问题与下一步（新会话实施接力）：
  1. 新会话开始实施前先只读复跑 [tasks.md](../task7/tasks.md) `T7-00` 门禁与 [runbook.md](../task7/runbook.md) §2.1 现网巡检，确认 `phase=planning` 且 `:8790` / `:18761` 与正式库完好：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true
lsof -nP -iTCP:8796 -sTCP:LISTEN || true
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' || true
```

  2. **改动任何 `Megumin_Live2D_Studio/` 文件前**，必须先按 [runbook.md](../task7/runbook.md) §1.1–§1.3 创建并校验只读 `0o444` `task7_baseline/`（`12` 项）与 `memory.sqlite3.pre_task7.bak`（`0o444`），随后按 `T7-01` → `T7-08` 顺序小步推进并逐项回填 [checklist.md](../task7/checklist.md)。
  3. 宿主机在线 E2E（`T7-08` / `AC13`）必须按 [runbook.md](../task7/runbook.md) §2.2、§4–§6.1 优雅清理残留 `:8796`、保留 `:18761` MLX `8bit` 热显存、使用隔离库 `/tmp/megumin_task7_e2e.sqlite3` 热重载 `:8790`，验毕恢复生产 `:8790` 并证明正式 `data/memory.sqlite3` 逐表 `logical_sha256` 零变化；`git commit` / `git push` 仅在用户明确授权时执行。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)、前序交接 [2026-12-13-task6-implemented.md](2026-12-13-task6-implemented.md)
  - Task 7 五文件方案：[spec.md](../task7/spec.md)、[design.md](../task7/design.md)、[tasks.md](../task7/tasks.md)、[checklist.md](../task7/checklist.md)、[runbook.md](../task7/runbook.md)
