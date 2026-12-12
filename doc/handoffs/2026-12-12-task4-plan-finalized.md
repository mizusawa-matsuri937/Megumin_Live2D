# 2026-12-12 · Task 4 `00_Skill_02` 爆裂虚脱语义拨乱反正、第 13 风味 `exhausted` 与情绪驱动动态语音响度/保调语速引擎方案终审定稿（AC00 通过） 交接

- 当前范围、阶段与完成项：
  - **Task 4 工程方案编制与两轮独立对抗终审定稿（`T4-00` / `AC00` 已完成并签发通过）**：已完成 `doc/task4/{spec,design,tasks,checklist,runbook}.md` 五份规划与运维文档编制，并经独立只读对抗审计员 `gate-auditor` 两轮审查闭环（看板 `#9` 初审检出 `4 [BLOCKER] / 2 [MAJOR] / 2 [MINOR]` → `#11`–`#13` 全量修复并实跑 `jsc -m` 与双门禁 → `#14` 终审签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**）。
  - **实施阶段状态（严格未提前执行）**：业务实施阶段 `T4-01`–`T4-06` 与业务验收项 `AC01`–`AC12` 全部保持未勾选（`- [ ]`、`计划，未执行`），未提前修改或新增 `Megumin_Live2D_Studio/` 下任何代码、配置或数据文件；宿主机现网 `:8790`（PID `16179`）与 `:18761`（Apple MLX `8bit` Qwen3-TTS Worker PID `74371`）继续稳定运行已验收的 Task 3 正式版基线。
  - **用户确认的四大核心工程决策（已 100% 锁定至 `R01`–`R12`）**：
    1. **`00_Skill_02` 爆裂虚脱语义拨乱反正与第 13 风味 `"exhausted"`（`R03`, `R04`, `R05`）**：经只读 `00_Skill_02.motion3.json` 实盘曲线取证（`3.33s`、`PARAM_LIGHT=0`、`PARAM_EYE_R/L_OPEN: 1.50 -> 0.005` 闭眼、`PARAM_ANGLE_Y -> -25.373` 低头、`PARAM_STRETCH -> -0.374` 瘫软缩身、`PARAM_SHOLDER_POSITION: 10 -> 6` 垂肩、`PARAM_BROW_*_ANGLE -> +0.2` 八字眉），将 `server.py` 与 `index.html` 中 `00_Skill_02` 标签由 `"爆炎咏唱 02"` 更正为 `"爆裂虚脱"`，将其彻底移出 `flavorRecipes.chant` 与 `directorPools.excited.{mid,high}`；扩展 `VALID_FLAVORS` 至 `13` 值（新增 `"exhausted"`，未传可选键时保持 4 键精确兼容），新增 `flavorRecipes.exhausted`（主力 `00_Skill_02`、`eyeGlowRange: [0.0, 0.0]`、禁 `Serious_01`/`Anger_01` 锐利怒眉、播放及 `t >= 3.33s` 驻留期抑制 `im.eyeBlink`/`_blinkMask`/`blinkOnStart` 保住闭眼态、保留 `CLIMAX_RELEASE_MOTIONS` 跨情绪自动释放），确保 `19` 动作 × `9` 表情 100% 正权重可达。
    2. **句间有声帧门控 RMS 响度均衡、双向情绪 dB 偏移、`-1.0 dBFS` 软限幅与口型前置解耦（`R06`, `R07`）**：新建零顶层 DOM 全局依赖的纯 ESM `Megumin_Live2D_Studio/js/audio-dynamics.js`（`js/*.js` 由 `7 -> 8` 个），以 `20ms`（`480` 采样点 @ `24kHz`）、`-42.0 dBFS` 有声门控将不同句原始语音均衡至 `-18.0 dBFS` 基准（最大补偿夹逼 `[-9.0, +9.0] dB` 防呼吸底噪抽吸），叠加双向情绪 dB 偏移（`chant`/`fierce` `+4.5 dB`、`excited`/`angry` `high` `+4.0 dB` / `mid` `+2.5 dB`、`surprised+high` `+2.5 dB`、`gentle`/`sad+low`/`shy+low` `-1.8 dB`、`exhausted` `-2.5 dB`）与用户 `masterVolume`（`0.0..1.5`），经 `-3.0 dBFS` 起控、`-1.0 dBFS`（`0.8913` / `PCM_16 <= 29205`）天花板的 $C^1$ Soft-Knee 软限幅根除削波破音；WebAudio 流式、HTML5 双 `<audio>` 微 WAV 接力与回放 WAV 三路同源一致，并将 `MeguminLipSyncEngine`（`getSilentAnalysisNode()` / 波形包络）锚定在情绪增益与总音量缩放之前的 `-18.0 dBFS` 均衡信号。
    3. **毫秒级 24kHz WSOLA 时域保调变速与 Qwen3 `temperature` 采样表现力联动（`R08`, `R09`）**：在 `js/audio-dynamics.js` 实现零依赖 `WsolaStreamer`（`20ms` 周期汉宁窗 Exact COLA、`50%` `240` 采样步进、`±6ms`=`±144` 采样两级归一化互相关相位对齐、流式跨块残余与半窗尾缓冲无缝续接、`|rate - 1.0| < 0.01` 旁路快路径，实测单 `0.32s` 块约 `0.34~0.48ms < 2.0ms`），高燃/愤怒/惊讶提速至 `1.06x..1.14x` 且保持惠惠女声基频 $F_0$ 不变无“花栗鼠音”，`exhausted`/`sad+low`/`gentle`/`shy+low` 微缓至 `0.93x..0.96x`；`buildBilingualTtsPayload()` 仅在动态音频开启且非直接配音模式下按情绪微调 `temperature`（`0.66..0.78`，安全夹逼 `[0.55, 0.85]`）与 `top_p`。
    4. **工作台音频动态控件、预演台 `exhausted` 一键试演与 `37 -> 40` 自动化钩子（`R10`, `R11`, `R12`）**：新增 `#chkDynamicAudio`（默认开启，`localStorage` 持久化，关闭即 0ms 旁路 Stage 1–3 与采样联动）与 `#masterVolume`（`0%..150%`，默认 `100%`），`#labModePanel` 新增第 `13` 风味下拉项与 `💥➡️😴 爆裂虚脱` 一键试演预设；全前端严守 `0` 危险 HTML 注入 API 与 `1440×900` `0 px²` 重叠；`window.__MEGUMIN_STUDIO__` 新增 `getAudioDynamicsState`、`setDynamicAudioEnabled`、`setMasterVolume`（总方法 `37 -> 40`，核心契约钩子 `26 -> 29`）；`CORE_SNAPSHOT_PARAM_IDS` 扩至 `8` 项（新增 `PARAM_EYE_L_OPEN`、`PARAM_EYE_R_OPEN`），配套新增离线测试套件 `tests/test_task4_exhausted_and_audio_dynamics.py`。
  - **定稿交付物与双向覆盖矩阵**：
    - [spec.md](../task4/spec.md)：严格按序 5 个二级标题（`目标`、`范围`、`规则`、`AC测试`、`假设`），定义 `R01`–`R12` 共 `12` 条规则与 `AC00`–`AC12` 共 `13` 项验收标准（100% 双向零孤儿映射）。
    - [design.md](../task4/design.md)：`00_Skill_01` vs `00_Skill_02` 实盘曲线对比表、完整 `19×9×13` `config/emotion_map.json` JSON 块、`im.eyeBlink` 驻留期闭眼保护与 `8` 项 `CORE_SNAPSHOT_PARAM_IDS`、`js/audio-dynamics.js` 四阶纯 ESM 参考架构、双通道口型解耦接线图、Qwen3 `temperature` 联动表、`40` 钩子精确 Schema、`test_task3_choreography_director.py` 耦合行号对齐清单及三态事实区分总表。
    - [tasks.md](../task4/tasks.md)：`T4-00`（`[x]` / `AC00`）→ `T4-01`（`00_Skill_02` 重命名、13 风味后端协议、`persona.txt` 与 `emotion_map.json`）→ `T4-02`（`ChoreographyDirector` 与 `MeguminLive2DStage` 闭眼保护及释放）→ `T4-03`（纯 ESM `js/audio-dynamics.js` 研发与离线声学核验）→ `T4-04`（双通道动态管线、口型解耦与 `temperature` 联动）→ `T4-05`（工作台 UI 控件、预演台预设与 `40` 钩子）→ `T4-06`（双 Python + `8` 模块裸 `jsc -m` 离线回归矩阵与宿主机在线 E2E 验收）。
    - [checklist.md](../task4/checklist.md)：与 [spec.md](../task4/spec.md) `AC00..AC12` 严格 1:1 同序映射（`AC00` 已勾选通过，`AC01..AC12` 保持 `计划，未执行` 并附自包含复核脚本）。
    - [runbook.md](../task4/runbook.md)：隔离 `14` 文件 `data/backups/task4_baseline/` 备份与 `memory.sqlite3.pre_task4.bak`（`0o444`）只读热快照、只读曲线与解耦池巡检、离线声学核验、复用热态 `:18761` MLX Worker + 隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 网关热重载、Chrome `1440×900` E2E 及四级应急回滚手册。

- 已有改动、分支与提交：
  - 当前根目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），遵循 [project-config.md](../project-config.md) 仅新增 `doc/task4/{spec,design,tasks,checklist,runbook}.md`、本交接文件并更新 [README.md](../../README.md) 与追加式索引 [doc/handoffs/README.md](README.md)。
  - `Megumin_Live2D_Studio/` 全部 `63` 个受控文件（`.env` 未读未改）及全部 `39` 处只读/历史锚点（`classified/`、`models/`、`Megumin_Live_Playground/worker_qwen.py`、`viewer/serve.py`、`doc/megumin_persona/`、`doc/task1/`、`doc/task2/`、`doc/task3/` 与既有 `11` 份历史交接文件）经 SHA-256 逐一校验 **100% 零改动**。

- 验收与证据（两轮独立对抗终审闭环与 `T4-00` / `AC00` / `T3-00` 实测）：
  - **两轮对抗收敛轨迹**：
    - Round 1（`#9`）：`gate-auditor` 实跑 `jsc -m` 与源码交叉审计检出 8 项问题并逐一闭环——B1 修正 `tasks.md`/`runbook.md` 在线 TTS 路由至现网 `POST /api/synth/qwen`；B2 校准 `AC04`/`T4-03` 合成测试波真实有声 RMS 至 `[-27, -9] dBFS` 增益窗内并拆分 `+9.0 dB` 上限与 `-42.0 dBFS` 底噪门控断言；B3 对齐 `checklist.md` 5 处现网 API（`resetTurnState()`、`RagResult.cooldown_active`、`api_key_configured`、`qwen.loaded`、`previewDirectorPlan().plan`）；B4 补齐 `00_Skill_02` `t >= 3.33s` 播毕驻留期 `im.eyeBlink`/`_blinkMask`/`blinkOnStart` 抑制与 `CORE_SNAPSHOT_PARAM_IDS` 8 参数扩展（`+PARAM_EYE_L_OPEN`, `+PARAM_EYE_R_OPEN`）；M1 补全 `test_task3_choreography_director.py` 全部 6 处枚举/模块数耦合行号；M2 对齐 `gentle`/`shy+low` `0.96x` 慢速档、`excited`/`angry+low` `1.00x` 与 `#chkDynamicAudio` OFF 全旁路语义；m1/m2 对齐 `39` 锚点计数与 `DIRECTOR_MOTION_LABELS` 并完成 `T4-00`/`AC00` 实跑勾选。
    - Round 2（`#14`）：`gate-auditor` 复跑全部门禁与参考 `js/audio-dynamics.js` 裸 `jsc -m` 声学实测（`AC04` `peak=0.8911 spanDb=7.00`、`AC05` `f0=240.0Hz avgChunkMs=0.340`、`T4-03` `avgChunkMs=0.480`），正式签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**。
  - **确定性规划门禁终态实测（`2026-12-12`，macOS `arm64` + `zsh` + `.venv_qwen` Python `3.12.14` & 宿主机 `python3` `3.14.6`）**：
    - `doc/task4/tasks.md` `T4-00` 退出码 `0`：`T4_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=63 readonly_anchors=39 handoffs_rows=12 blocks={'bash': 35, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 5}`。
    - `doc/task4/checklist.md` `AC00` 退出码 `0`：`AC00_TASK4_PLAN_CHECK_OK docs=5 headings=5 rules=12 acs=13 stages=7 studio_files=63 readonly_anchors=39 handoffs_rows=12 blocks={'bash': 35, 'inline_cmd': 4, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2}`。
    - 历史 `doc/task3/tasks.md` `T3-00` 回归门禁同步复跑退出码 `0`（确认 `README.md` 与追加式 `doc/handoffs/README.md` 第 12 行完全兼容历史门禁）。

- 遗留问题与下一步（新会话启动 Task 4 编码实施接力指令）：
  1. 开启新实施会话后，**严禁在备份前改动 `Megumin_Live2D_Studio/`**；第一步先执行 [doc/task4/runbook.md](../task4/runbook.md) §1.1 与 §1.2 完成 `14` 文件基线备份（`Megumin_Live2D_Studio/data/backups/task4_baseline/manifest.sha256.json`）与正式 SQLite 只读热快照（`memory.sqlite3.pre_task4.bak`，`0o444`，零触碰 `.env`），并只读检查当前服务状态：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' || true
```

  2. 严格按 [doc/task4/tasks.md](../task4/tasks.md) 顺序逐阶段小步开发、实测并勾选：`T4-01`（`00_Skill_02` 重命名、13 风味后端协议、`persona.txt` 与 `emotion_map.json`）→ `T4-02`（导演与舞台 `00_Skill_02` 闭眼保护及释放、`CORE_SNAPSHOT_PARAM_IDS` 8 参数）→ `T4-03`（纯 ESM `js/audio-dynamics.js` WSOLA + 有声 RMS + 情绪 dB + `-1.0 dBFS` 软限幅）→ `T4-04`（双通道总线、口型前置解耦与 Qwen3 `temperature` 联动）→ `T4-05`（`#chkDynamicAudio`、`#masterVolume`、预演台 `exhausted` 一键试演与 `40` 钩子）→ `T4-06`（新建 `tests/test_task4_exhausted_and_audio_dynamics.py` + 对齐 `test_task3_choreography_director.py` 枚举断言，双 Python `> 107` 全绿 + `8/8` 裸 `jsc -m` + 隔离库 `/tmp/megumin_task4_e2e.sqlite3` 宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` 全链路验收，验毕切回生产 `:8790`）。
  3. 每通过一项 AC 即按四层证据规范回填 [doc/task4/checklist.md](../task4/checklist.md)，全部完成后更新 [README.md](../../README.md) 并追加新的 `task4-implemented` 交接记录（严禁覆盖历史交接）。

- 接手文件：
  - 项目入口与配置约束：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/2026-12-12-task3-rework-and-fast-tts.md](2026-12-12-task3-rework-and-fast-tts.md)
  - Task 4 终审定稿五文件方案：[doc/task4/spec.md](../task4/spec.md)、[doc/task4/design.md](../task4/design.md)、[doc/task4/tasks.md](../task4/tasks.md)、[doc/task4/checklist.md](../task4/checklist.md)、[doc/task4/runbook.md](../task4/runbook.md)
  - 待增量改造与新增目标目录：[Megumin_Live2D_Studio/](../../Megumin_Live2D_Studio/)
