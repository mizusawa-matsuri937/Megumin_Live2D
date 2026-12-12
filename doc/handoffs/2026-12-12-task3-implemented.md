# 2026-12-12 · Task 3（惠惠 Live2D 表情与肢体动作解耦、强度分级与动态演出导演引擎）全阶段实施与四层在线验收交接

- 当前范围、阶段与完成项：
  - **Task 3 全阶段编码实施、三轮三方独立对抗审计清零与四层在线验收全部完成（`2026-12-12`）**：在严格遵守 `100%` Python 标准库（双运行时 `3.12.14` / `3.14.6` 零新增 `pip` 包）、原生 Vanilla ES Modules 零构建链、`server.py` 零改动复用、`"[REDACTED]"` 凭据脱敏、正式 SQLite 零测试污染及全部只读/历史资产零改动红线的前提下，Task 3 全部 `7` 个实施阶段（`T3-00`–`T3-06`）与全部 `13` 项验收标准（`AC00`–`AC12`）均已闭环并通过独立实测验证。
  - **完整交付物清单（`9` 份增量修改 + `2` 份新建，`server.py` 与 `5` 份基线前端/测试文件零改动复用）**：
    - **后端协议、`L0` 人设与轻 RAG 红眼冷却（`4` 份修改）**：
      - [llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)（`56,664 B`）：向后兼容扩展可选 `intensity`（`"low" | "mid" | "high"`）与 `12` 值 `flavor`（`"default" | "gentle" | "smug" | "serious" | "doubt" | "puzzle" | "wry" | "bluff" | "sulk" | "fierce" | "flustered" | "chant"`）；省略可选键及双次失败 `fallback` 严格保持精确 4 键 `{"ja", "zh", "emotion", "lang"}`，非法枚举与非字符串平滑回落默认规则；新增 `resolve_segment_choreography()` 统一水合 6 键；`get_public_config()` 严格保持 `len(emotions) == 8` 向后兼容并以并列字段 `director_config` 下发完整解耦编排池；升级 `build_retry_correction_prompt()` 与 `13` 路 `generate_mock_segments()`。
      - [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)（`56,857 B`）：`MemoryStore` 与 `SQLiteMemoryStore` 滑窗无损透传 4~6 键段落，免迁移兼容既有 4 键 SQLite 历史行。
      - [persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)（`12,960 B`）：保持 L1–L22 原著 29 卷考据锚点及 `trailing_system` 下 `messages[0]` 字节级静态前缀缓存，增量补充 `intensity` + `flavor` 与分级红眼纪律及 `6` 组内嵌 JSON 示例（覆盖全 8 情绪与双语、`cp932` 纯净、零禁词/古风错接）。
      - [rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)（`68,433 B`）：近 `2` 轮红眼冷却扩展至 `excited` 与 `angry + fierce`，双 Tier-1 守卫渲染体 `107 <= 120` tokens 不溢出；冷却期将 Few-Shot 中 `excited+chant` 降级为 `proud+smug`、`angry+fierce` 降级为 `angry+serious`，并导出 `sanitize_fewshot_json_for_cooldown()`。
    - **全资产解耦池、纯 ESM 导演引擎、舞台混音守卫与前端工作台（`5` 份修改 + `1` 份新建）**：
      - [emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)（`17,041 B`）：顶层 8 大情绪既有 5 键字节级不变，新增 `directorPools`、`flavorRecipes`（含 `bluff`/`wry`/`sulk`/`doubt`/`fierce`/`chant` 六大反差配方与 `allowedEmotions` 白名单）及 `redEyeRule`，100% 激活 `19` 组 `00_*` 肢体动作（含全部 `11` 组原闲置动作）与全部 `9` 组 `20_Expression_*` 表情。
      - [choreography-director.js](../../Megumin_Live2D_Studio/js/choreography-director.js)（**新建**，`35,973 B`）：零顶层 DOM 依赖、100% 兼容裸 `jsc -m` 的纯 ES Module，实现可设种确定性 PRNG（`setSeed`）、三档强度权重区间（`low 0.60..0.85` / `mid 0.85..1.00` / `high 1.00`）、滑动窗口 `N=3` 防复读、多段 `Body-Hold & Face-First` 锁身换脸与高燃/离散跨情绪强制释放、单轮红眼 `<= 2` 封顶、`angry` 全风味禁笑脸及 `resolveExprOnlyFallback`。
      - [live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)（`88,301 B`）：支持无参 headless 构造、`preloadDirectorPlan()`/`applyDirectorPlan()`、连续权重 `exprWeight`/`eyeGlowWeight` 混音、`coreParamSnapshot` 实时读取、红瞳与愤怒禁笑脸二次硬守卫、`PARAM_LIGHT` 实时 0-门控与 `_clampParamLightSafety <= 30.0` 双点安全夹逼、`00_Anger_02`/`00_Cry_01` 离散眼/口/泪光保护与 `wLipSync` 共存，以及 `#chkExprOnly` 开关后 `bodyHeld` 目标动作恢复和手动关闭红瞳同步清理 `M-4_crimson_twinkle`。
      - [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)（`60,158 B`）：接入 `ChoreographyDirector` 实现首帧音频锁死（`preloadDirectorPlan -> onAudioStart -> applyDirectorPlan`）、兼容 `auto`/`ja`/`zh` 播音中途切档不重抽导演、`#chkExprOnly` 锁身 `00_Wait_01` 并保留兜底表情与分档权重、`interrupt()` 瞬时归位 `neutral` 与 4/6 键历史水合。
      - [index.html](../../Megumin_Live2D_Studio/index.html)（`145,455 B`）与 [style.css](../../Megumin_Live2D_Studio/style.css)（`40,921 B`）：在 `#overlayPill` 与 `#subtitleEmotionBadge` 展示实时解耦遥测，在 `#labModePanel` 新增「演出导演与反差混搭试演」交互台，全链路 `createElement` + `textContent` 防 XSS，扩展 `getDirectorState`/`previewDirectorPlan`/`setDirectorSeed` 共 `3` 个钩子使 `window.__MEGUMIN_STUDIO__` 达 `37` 方法（含 `26` 个 Task 1–3 核心契约钩子 + `11` 个现网音频/物理实验室钩子）。
    - **离线矩阵单测套件（`1` 份新建）与零改动基线模块**：
      - [test_task3_choreography_director.py](../../Megumin_Live2D_Studio/tests/test_task3_choreography_director.py)（**新建**，`122,026 B`，`2,900` 行 / `8` 类 / `22` 用例）：全临时目录隔离 `.env`/SQLite + 动态假密钥 + 裸 `jsc -m` 子进程，覆盖全部 Task 3 契约与三轮审计回归断言。
      - **零改动复用**：[server.py](../../Megumin_Live2D_Studio/server.py)（`59,022 B`, `ab9c63dcaea7...`）、`js/{motion-choreography,physics-engine,lipsync-engine,tts-audio-bus}.js` 及全部 `5` 份既有基线测试 `tests/test_task[12]_*.py`（`65` 用例）SHA-256 100% 不变。

- Phase 0 修改前基线热备与 SQLite WAL 快照清单：
  - **9 份现网基线备份（`Megumin_Live2D_Studio/data/backups/task3_baseline/`）**：已于实施前完成 `prompts/persona.txt`、`config/emotion_map.json`、`llm_client.py`、`memory_store.py`、`rag_retriever.py`、`js/live2d-stage.js`、`js/dialogue-controller.js`、`index.html`、`style.css` 原样备份与 `manifest.sha256.json`（`1,572 B`，共 `10` 文件），100% 校验吻合并受 `server.py` `404` 白名单保护。
  - **SQLite WAL 在线热快照（`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task3.bak`）**：`184,320 B`，权限 `0o444` 只读，`PRAGMA integrity_check == ok`，SHA-256 `8120d34d229a06f9264b978e5fb2ea1d5c5c67cc09dbc41d2a70f5a8ac6e46ca`（`dialogue_turns=50`, `user_profile_facts=1`, `explosion_scores=0`, `schema_meta=1`, `sqlite_sequence=1`）。

- 四层分层验收证据与人工目视复核（`2026-12-12`，macOS `arm64` / Apple M4 Pro 24 GB / `zsh`）：
  1. **Layer 0 计划完整性与多语言语法安全门禁（终态复跑退出码均为 `0`）**：
     - `T3-00`（`doc/task3/tasks.md`）：`T3_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=61 readonly_anchors=30 blocks={'bash': 31, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 6}`
     - `AC00`（`doc/task3/checklist.md`）：`AC00_TASK3_PLAN_CHECK_OK docs=5 headings=5 rules=12 acs=13 stages=7 studio_files=48 readonly_anchors=31 blocks={'bash': 31, 'inline_cmd': 5, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2}`
  2. **Layer 1 双 Python 纯标准库离线单测、AST 白名单与 19×9 可达性（全部退出码 `0`）**：
     - `AC01`：`AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.12.14 / 3.14.6 py_files= 11`（零第三方包、无 `.git`/根 `data/`/`package.json`）。
     - `AC02`：`AC02_PROTOCOL_4KEY_6KEY_AND_SQLITE_COMPAT_OK`（`.venv_qwen` `3.12.14` / 宿主机 `3.14.6` / `3.11.15` 全部通过）。
     - `AC04`：`AC04_EMOTION_MAP_19_MOTIONS_9_EXPRESSIONS_REACHABLE_OK motions=19 expressions=9 newly_unlocked=11 public_emotions=8`。
     - `AC10` / `T3-05`：`AC10_DUAL_PYTHON_FULL_UNITTEST_AND_SQLITE_CLEAN_OK {'py312_venv_qwen': 87, 'py314_host': 87}`、`T3_05_DUAL_PYTHON_JSC_MATRIX_AND_SECURITY_OK: 11 py_files`（显式 Python `3.14.6` `unittest discover`：`Ran 87 tests in 19.627s — OK`，65 基线 + 22 Task 3）。
  3. **Layer 2 裸 `jsc -m` 无 DOM 状态机与隔离本地 HTTP 桩（全部退出码 `0`）**：
     - 全部 `7` 个 `/js/*.js` 裸 `jsc -m` 通过 + `AC01_BARE_JSC_ESM_INSTANTIATION_OK` + `AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404= 15`；`index.html` 双内嵌脚本（`classic` + `module`）语法通过。
     - `AC02_CONTROLLER_HYDRATE_4KEY_6KEY_OK`、`AC03_PERSONA_PREFIX_CACHE_MOCK_AND_COOLDOWN_OK examples= 6`（`T3_01_PROTOCOL_PERSONA_AND_COOLDOWN_OK: 6 examples`）、`AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK`（`T3_02_FULL_19X9_POOLS_AND_DIRECTOR_OK`）、`AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK`、`AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK`（`T3_03_ALL_STAGE_GUARDS_OK`）、`AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK`、`AC09_STATIC_ZERO_XSS_SINK_AND_37_HOOKS_OK core_hooks=26 total_hooks=37`（`T3_04_FRONTEND_TELEMETRY_LAB_AND_HOOKS_OK: 37 hooks`，`170` DOM ID 零缺失零重复、零危险 HTML 注入词、`style.css` 花括号配平）。
  4. **Layer 3 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路验收与人工目视复核（全部退出码 `0`）**：
     - 隔离策略：验收全程使用临时隔离库 `/tmp/megumin_task3_e2e.sqlite3` 热重载 `:8790` 并保留 `:18761` MLX `8bit` Worker（PID `74371`）热态不中断，验毕已切回正式库 `:8790`（PID `5518`）并彻底清理 `/tmp/megumin_task3_e2e*`。
     - 服务预检：`AC12_HOST_SERVICES_AND_LOG_REDACTION_OK {'loaded': True, 'sr': 24000, 'motions': 19, 'expressions': 9, 'blocked_404_count': 5}`。
     - `AC11` 真实 `deepseek-chat` 5/5 试金石（首次 JSON 合法率 `100%`，`retried=False, fallback=False`，全部日语段 `ja_len` `25..68` 且 `cp932` 纯净零禁词）：`AC11_LIVE_DEEPSEEK_CHOREOGRAPHY_TOUCHSTONES_OK {'c01_emos': ['neutral', 'neutral'], 'c02_flavors': ['bluff', 'smug', 'wry'], 'c03_red': 1, 'c04_red': 1}`（`C01` 2 段 `neutral/low/gentle` 锁身 0 红眼、`C02` 3 段 `smug`/`wry`/`bluff` 跨系混搭 0 红眼、`C03` 5 段痛斥火药「旁门左道」并触发 1 段 `00_Skill_02` 咏唱红眼、`C04` 4 段 `angry/high/fierce` 威慑红眼零笑脸穿帮、`C05` 4 段 0 次 `excited`/0 红眼）。
     - `AC09` Chrome `1440×900` CDP：`ok=true`、`coreHooksVerified=26`、`totalExposedHooks=37`、`xssTriggered=false`、`overlapArea=0`、直接配音 `demoSpeakingOpenY=0.813`。
     - `AC12` Chrome `1440×900` CDP：`ok=true`、`modelLoaded=true`、`anger02EyeClean=true`、`skill01LightClamped=true`、`peakParamLight=29.981`（∈ `[22.129, 30.0]`，`00_Skill_01 + Serious_01(1.0) + Eye_01(1.0)`）、`bluffPlan`（`00_Appeal_01 + Shame_01(0.878), eyeGlowWeight=0`）、真实语音 `wLipSync` `peakMouthOpenY=0.927`、播毕 `restingMouthOpenY=0`、`exprOnlyLockedWait01=true`、`overlapArea=0`，浏览器零错误（`console_errors: []`, `page_errors: []`, `http_errors: []`, `loading_failures: []`）。
     - **人工目视复核（5 张 `1440×900` 实拍截图）**：独立 E2E 审计员逐张核验 `chrome_1440x900_sulk_anger02.png`、`chrome_1440x900_chant_skill01.png`、`chrome_1440x900_chat_mode.png`、`step_18_shot_1.png`、`step_12_shot_2.png`，确认 `00_Anger_02` 眼部红瞳与双泪清澈零双层眼眶穿模、`00_Skill_01 + Eye_01` 开眼红瞳鲜亮不过曝、`#overlayPill` 与 `#subtitleEmotionBadge`（`happy · 开心微笑 · gentle · 锁身`）清晰可读且 `1440×900` 四区 HUD 零重叠。

- 三轮三方独立对抗审计清零记录：

| 审计轮次 | 后端审计（`audit-backend`） | 前端审计（`audit-frontend`） | E2E 独立审定（`e2e-verifier`） | 合计与闭环修复摘要 |
|---|---|---|---|---|
| **Round 1** | `0 / 0 / 1` | `0 / 2 / 1` | 环境沙盒阻塞后由主会话承接真机实跑并交由其独立审定 | 合计 **`0 [BLOCKER] / 2 [MAJOR] / 2 [MINOR]`**：修复过期 `_lastDirectorPlan` 残留幽灵红瞳/动作；统一 `handleExprOnlyToggle` 走控制器单真值源并移除硬编码 `0.88` 与死分支；修正 `previewPlan(commit:false)` 独立段 0 红眼配额误封顶；补全 `test_10` 对 `excited+chant -> proud+smug` 与 `sanitize_fewshot_json_for_cooldown` 断言。 |
| **Round 2** | **`0 / 0 / 0`** | `0 / 0 / 3` | — | 合计 **`0 [BLOCKER] / 0 [MAJOR] / 3 [MINOR]`**：后端零缺陷签发；前端修复 `#chkExprOnly` 开→关后 `bodyHeld` 段卡死 `00_Wait_01`、`triggerIdleMicroActionUI` 归位待机遗漏清导演态、手动关闭 `20_Expression_Eye_01` 未清零运行中 `M-4_crimson_twinkle` 并追加 `test_17` Block 7–8 回归断言。 |
| **Round 3 & E2E 终审** | **`0 / 0 / 0`** | **`0 / 0 / 0`** | **`0 / 0 / 0`** | **三方一致签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**，Task 3 全量放行归档。 |

- 关键架构决策：
  1. **语义与表演职责解耦**：LLM 协议仅增量输出可选 `intensity`（3 档）与 `flavor`（12 值），严禁在提示词泄露底层动作/表情文件名；向后兼容 4 键输入与 `GET /api/llm/config` 顶层 8 键 `emotions`，完整编排池由并列字段 `director_config` 下发，使 `server.py` 与 Task 1/2 全部 `65` 个既有单测实现零改动复用。
  2. **纯 ESM 导演 + 5 阶舞台安全混音**：将抽签、防复读与 `Body-Hold` 逻辑封装进零 DOM 依赖的 `ChoreographyDirector` 便于裸 `jsc -m` 穷举测试；舞台层独立落实红瞳二次硬守卫、`PARAM_LIGHT <= 30.0` 双点安全夹逼及 `00_Anger_02`/`00_Cry_01` 离散网格与 `wLipSync` 双分支防覆盖掩码。
  3. **隔离库真机在线验收**：Layer 3 在线验收统一使用 `/tmp/megumin_task3_e2e.sqlite3` 热重载 `:8790` 并热态复用 `:18761` MLX `8bit` Worker，既保证真实端到端链路与零显存冷启动，又确保正式 SQLite 零测试污染。

- 正式 SQLite 零测试污染核验与现网运行态：
  - **正式库核验（`Megumin_Live2D_Studio/data/memory.sqlite3`）**：`PRAGMA integrity_check == ok`；`dialogue_turns=50`、`user_profile_facts=1`、`explosion_scores=0`、`sqlite_sequence=1` 四张业务/序列表逐行与 `memory.sqlite3.pre_task3.bak` 100% 字节级一致（仅 `schema_meta.updated_at` 随生产 `:8790` 重启刷新时间戳，文件 SHA-256 `b6f3ab0686a087f1e14511470ab997f026f839c88252cf3ce3cdf4bf0348bd5e`）；`AC11`/`AC12`/XSS/单测词条检索严格 `0` 命中。
  - **现网在线进程**：宿主机 `:8790`（生产 `server.py` PID `5518`，正式 `deepseek-chat` + `L2` 轻 RAG + `L1` SQLite WAL + Task 3 演出导演引擎，`/tmp/megumin_studio_8790_prod.log` 与 `Megumin_Live2D_Studio/logs/` 零 `sk-` 泄露）与 `:18761`（Apple MLX `8bit` Qwen3-TTS Worker PID `74371`，全程未中断，`loaded=True, sr=24000`）均处于就绪运行态。
  - **安全与 Git 边界**：未读取 `.env` 明文（保持 `0o600`）；未执行 `git init` 或 `git commit`；除按追加规范更新索引的 `doc/handoffs/README.md` 外，全部 `30` 处历史与只读锚点 SHA-256 100% 零变动。

- 后续可选演进建议：
  1. 在不破坏既有 HTTP 接口、纯标准库与零构建链前提下，按需增量演进本地 ASR/VAD 麦克风语音输入；
  2. 为 `classified/Megumin/` 其余只读服装模型扩展独立资产目录与自定义 `directorPools` 主题包；
  3. 待用户明确授权后执行 `git init` 与分阶段基线提交归档。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - Task 3 完整五文件归档：[spec.md](../task3/spec.md)、[design.md](../task3/design.md)、[tasks.md](../task3/tasks.md)、[checklist.md](../task3/checklist.md)、[runbook.md](../task3/runbook.md)
  - Task 3 核心源码与单测：[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[choreography-director.js](../../Megumin_Live2D_Studio/js/choreography-director.js)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[test_task3_choreography_director.py](../../Megumin_Live2D_Studio/tests/test_task3_choreography_director.py)
  - 历史交接快照：[2026-12-10-task2-oos-polish.md](2026-12-10-task2-oos-polish.md)、[2026-12-10-task2-rag-and-edge-hardening.md](2026-12-10-task2-rag-and-edge-hardening.md)、[2026-12-10-task2-implemented.md](2026-12-10-task2-implemented.md)、[2026-12-10-task1-flexible-length-emotions.md](2026-12-10-task1-flexible-length-emotions.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
