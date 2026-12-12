# 2026-12-12 · Task 3 缺陷回炉加固（Task A）与低延迟流式 TTS 优化（Task B）验收交接

- 当前范围、阶段与完成项：
  - **Task 3 缺陷回炉加固（Task A #1–#5）与 ~0.2s 级低延迟流式语音链路优化（Task B #1–#4）全部完成并通过双独立对抗审计（`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）及宿主机真机 Chrome `1440×900` 全链路在线验收（`2026-12-12`）**：在完整保留既有 Task 1–3 全量能力、`100%` Python 标准库（双运行时 `3.12` / `3.14` 零新增 `pip` 包）、Vanilla ES Modules 零构建链、`0` XSS 静态门禁、`30` 处只读/历史锚点 SHA-256 零改动及正式 SQLite 零测试污染的前提下，一次性关闭首轮复查暴露的全部前端/后端/门禁缺陷，并将真实对话起播延迟（`onTurnReply -> onAudioStart / isSpeaking`）压至 `218ms–344ms`（稳态 `242ms–264ms`、HTML5 双元素微 WAV 接力 `218ms`）。
  - **完整代码与文档变更清单（均基于实盘文件逐项核验）**：
    - **Task A #1 [BLOCKER] · `#chkExprOnly` 说话中与预演台无损实时动态切换**：
      - [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)（`62,647 B` / `1,921` 行）：新增 `this._rawActiveDirectorPlan`（在 `clearAppliedDirectorPlan` / `_settleStageToNeutral` / `interrupt` / `sendMessage` 抢占时同步清零）；`planTurn` 与常规 `previewDirectorPlan` 保留未降级原始全身计划，由 `_resolveEffectivePlan()` 按实时 `this._exprOnlyMode || rawPlan.forceExprOnly` 无损投影（不篡改原计划、零 PRNG 副作用）；`setExprOnlyMode(enabled)` 实时驱动舞台动作/表情、刷新活跃非错误/非降级字幕徽章并同步下一段预载；`buildBilingualTtsPayload` 默认 `streaming_interval` 由 `0.5` 调优至 `0.32`（尊重显式调用值）。
      - [index.html](../../Megumin_Live2D_Studio/index.html)（`145,533 B` / `3,731` 行）：统一 `handleExprOnlyToggle()` 经由 `dialogueController.setExprOnlyMode(next)` + `refreshOverlayPillFromStage()` + `refreshDirectorReadout()`，移除 `lab` 分支重跑 `previewDirectorPlanUI` 导致的 PRNG 步进、表情改写与第 2 段红瞳丢失缺陷；同步完成 Task B #1（`AUDIO_DRIVER_STORAGE_KEY = 'megumin_audio_driver_v2'` 默认 `'auto'` 淘汰旧 v1 `'html5'`、`#btnAudioDriver` 初始 `⚡ 通道: 极速流式` 无 `gold` 类、`#streamInterval` 默认 `0.32`、`updateChatStatusLine` 凝聚语音准备态提示）。
    - **Task A #2 [MAJOR + MINOR] · 防复读老化、混合池防饥饿与 PRNG/白名单一致性**：
      - [choreography-director.js](../../Megumin_Live2D_Studio/js/choreography-director.js)（`37,067 B` / `1,062` 行）：`planSegment` 换姿抽中 `'00_Wait_01'` 且 `_recentMotions` 非空时同步入队老化窗口；`pickMotionWithAntiRepeat` 在 `k > 1` 收缩循环中要求混合候选池至少保留一个正权重非待机动作（消除连续抽签退化为纯待机饥饿，同时在 `k === 1` 保持相邻防复读）；`createMulberry32` 暴露 `getState()`/`setState()` 使 `previewPlan(..., { commit: false })` 通过 `try/finally` 无损回滚种子状态；`_resolvePoolAndRecipe` 输出白名单过滤后的 `effectiveFlavor` 传入 `shouldHoldBodyAcrossSegments`。
    - **Task A #3 [MAJOR] · 离散眼/口网格切换零穿模与互斥归零双守卫**：
      - [live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)（`88,717 B` / `2,565` 行）：`_applyPoseTransition` 在 `scurve` 与 `spring` 双分支对 `p.role === 'discrete'` 改为中点阶跃切换（退出 `00_Anger_02` 全程 `0` 帧出现眼/口网格重叠）；`stepOverlaysAndLightGate` 增设互斥归零双守卫（`!hasAltEyeMesh` 写 `PARAM_EYE_01 >= 0.5` 时清零 `PARAM_EYE_02`，`!hasAltMouthMesh` 写 `PARAM_MOUTH_01 >= 0.5` 时清零 `PARAM_MOUTH_02`）。
    - **Task A #4 · 轻 RAG 单调双守卫、`fierce` 冷却全链与配置/强度归一加固**：
      - [rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)（`71,874 B` / `1,789` 行）：`_use_header(l_lines, f_lines)` 在空 Lore/Few-Shot 时恒返 `False`，彻底消除 `token_budget = 140..154` 区间 `_L2_HEADER` 挤出 `COOLDOWN_GUARD_TEXT` 的非单调断崖；`_EXPLOSION_COOLDOWN_TRIGGERS` 增补 `"威慑"`/`"底线"`/`"冷厉"`/`"瞪"`/`"fierce"`（配 `"红眼"`/`"红瞳"`）并扩展守卫注入条件覆盖孤儿 Few-Shot；`_downgrade_segment_for_cooldown` 对任意情绪统一降级 `fierce -> serious`、`chant -> smug`、`excited -> proud`；新增 `_strip_markdown_fences` 兼容围栏 JSON；`_build_snapshot` 预计算 `has_red_eye`（覆盖 `excited` 与 `angry+fierce`）接入 Stage 2 `0.3x` 降权与 `trim_notes`；`_cli_main` 新增 `--fierce` 且 `--lang zh` 置 `ja=""`。
      - [llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)（`57,035 B` / `1,456` 行）：`normalize_emotion` 与 `normalize_intensity` 支持可选 `valid_emotions` 参数（100% 向后兼容），合法非 `"neutral"` 情绪缺省强度稳定归一为 `"mid"`，并透传接入 `resolve_segment_choreography` 与 `parse_and_validate_segments`。
      - [emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)（`17,323 B` / `444` 行）：为 `flavorRecipes` 中 `bluff`、`flustered`、`smug` 显式配置排除 `"angry"` 的 `allowedEmotions`，杜绝 `angry+smug` 误抽笑眼 `00_Happy_02`，并经穷举证明 `19` 动作 × `9` 表情 100% 正权重可达。
    - **Task B #2/#3/#4 · 极速并发首块起播、`65ms` 死锁看门狗、双 `<audio>` 微 WAV 接力与流式即时中止**：
      - [tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)（`106,950 B` / `3,360` 行）：`speakStream()` 在 `t = 0ms` 并行发出 `fetch('/api/synth/qwen/stream')` 与 `ensureAudioReady()`，首块调度偏移收紧至 `0.012`；首块落地启动受 `AbortSignal`/`stop()` 托管的 `65ms` 硬件时钟冻结看门狗（捕获蓝牙静默冻钟并热切换 HTML5 接力，单次 `onAudioStart` 铁律）；升级纯 `'html5'` 通道与热降级为双 `<audio>` 池 `[elA, elB]` 首块（`>= 0.24s` 或提前 `done`）微 WAV 即时起播与无缝乒乓接力（拼接边界 `<= 48` 采样微斜坡、无损 `fullWavBlob` 供回放、`waitForPlaybackEnd` 守到末跳 `ended`、冻结时钟降级走纯 JS 波形口型估算、抢占隔离 `_streamTurnToken`）；`synthesizeWav()` 内部优先走 `/api/synth/qwen/stream`（`streaming_interval >= 0.5`，`404`/`405` 自动回退 `/api/synth/qwen`）实现毫秒级中止释放锁。
      - [server.py](../../Megumin_Live2D_Studio/server.py)（`61,207 B` / `1,663` 行）：`/api/synth/qwen/stream` 为客户端与上游套接字安全设置 `TCP_NODELAY`（兼容 `BytesIO` 单测桩），在 `client_aborted` 时通过 `SO_LINGER(1, 0)` 与显式关闭 `resp`/`conn` 令上游只读 `worker_qwen.py` 在下一块立抛 `BrokenPipeError` 并在 `< 0.25s` 释放全局单锁。
    - **Task A #5 · 文档与门禁对齐**：
      - 更新 [spec.md](../task3/spec.md)、[design.md](../task3/design.md)、[tasks.md](../task3/tasks.md)、[checklist.md](../task3/checklist.md) 与 [runbook.md](../task3/runbook.md)：将追加式 `doc/handoffs/README.md` 移出不可变 SHA-256 哈希表改为存在性 + 全部既有历史行逐行 SHA-256 完整保留断言，并将 `models/qwen3_tts_megumin_ep4_8bit/config.json` 补入 `T3-00`，使 `T3-00`、`AC00`、`AC01` 精确统一锁定相同 `30` 处只读/历史锚点；同步 `spec.md` `## 假设` 至实施闭环态、`design.md` 双 Tier-1 守卫单调预算表述、`tasks.md` `T3-00` `studio_files` 实时计数语义及 `checklist.md` 分层验收实测记录。
    - **自动化测试套件增量（`+20` 个用例，全套 `87 -> 107`）**：
      - 扩展 [test_task3_choreography_director.py](../../Megumin_Live2D_Studio/tests/test_task3_choreography_director.py)（`153,124 B` / `3,658` 行，新增 `test_23`–`test_26` 共 `26` 用例）
      - 新建 [test_task3_backend_rework.py](../../Megumin_Live2D_Studio/tests/test_task3_backend_rework.py)（`46,063 B` / `1,021` 行，`9` 用例）
      - 新建 [test_tts_low_latency.py](../../Megumin_Live2D_Studio/tests/test_tts_low_latency.py)（`69,574 B` / `1,816` 行，`7` 用例）

- 分层独立验收证据（严格区分离线单测/集成、双独立对抗审计、宿主机真机 Chrome E2E 与人工截图目视复核）：
  1. **离线单测、静态安全门禁与裸 `jsc -m`（全部退出码 `0`）**：
     - 全量 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py"` 双 Python 实跑：
       - `Megumin_Live_Playground/.venv_qwen/bin/python`（CPython `3.12.14`）：**`Ran 107 tests in 26.336s — OK`**
       - 宿主机 `python3`（CPython `3.14.6`）：**`Ran 107 tests in 26.117s — OK`**
       - 明细：`65` Task 1/2 基线用例零改动零削弱 + `26` `test_task3_choreography_director.py` + `9` `test_task3_backend_rework.py` + `7` `test_tts_low_latency.py`。
     - 裸 macOS `jsc -m` 全部 `7/7` `Megumin_Live2D_Studio/js/*.js` 无 DOM 加载：**`7/7 PASS`**。
     - `test_21` / 静态 XSS 正则扫描（`innerHTML`/`outerHTML`/`insertAdjacentHTML`/`createContextualFragment`，含注释）：**`0` 命中**。
     - 双 Python `py_compile` 与纯标准库 AST 扫描：**`0` 非标准库导入**；`30` 处只读/历史锚点 SHA-256 零篡改。
  2. **双独立对抗审计清零记录（全票 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）**：
     - **后端/配置/文档独立审计（`backend-auditor`）**：首轮检出 `test_task3_backend_rework.py` 2 项测试缺陷（`1 [BLOCKER]` `MEMORY_DB_PATH` 误写导致 `test_09` 未正确隔离 `LLM_MEMORY_DB_PATH`、`1 [MINOR]` `TCP_NODELAY` 断言未按独立套接字 `id`/`fd` 计数），作者修复并复核后签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**（含 `token_budget = 1..350` 穷举、`8×3×12×40` 穷举 `0` 违例与 Phase 1 文档门禁终审）。
     - **前端/导演/音频总线独立审计（`frontend-auditor`）**：Stage/Director/UI 首轮即通过 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**；Audio Bus 首轮检出 `tts-audio-bus.js` 4 项问题（`2 [MAJOR]` 冻结时钟热降级仍走 `silentTap` 导致口型冻结、抢占轮次 `finally` 覆盖新轮 `_busy`/`_streamingActive`；`2 [MINOR]` 首跳启动前过早预载导致拆跳、短句已结束热降级多加尾部斜坡），作者全部修复并追加 `test_07` 回归测试，复核签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**。
  3. **宿主机真机在线 Chrome `1440×900` E2E（真实 `deepseek-chat` + `:18761` Apple MLX `8bit` Qwen3-TTS）**：
     - 隔离策略：以 `LLM_MEMORY_DB_PATH=/tmp/megumin_task3_fix_e2e.sqlite3` 热重载隔离实例 `:8790`（E2E PID `15437`），全程零中断复用热态 `:18761` MLX `8bit` Worker（PID `74371`）；验毕切回生产 `:8790`（PID `16179`）并删除 `/tmp/megumin_task3_fix_e2e.sqlite3*`。
     - 控制台、异常与几何：`0` console errors、`0` page exceptions、`0` log errors、`0` network failures、`0` HTTP `>= 400`；`37/37` `__MEGUMIN_STUDIO__` hooks；`19` 动作 × `9` 表情；`1440×900` `overlapPx2 = 0`。
     - v2 通道迁移与默认配置：预置旧版 `localStorage.megumin_audio_driver = 'html5'` 硬刷新后，自动迁移并忽略旧键，`outputDriver = 'auto'`、`#btnAudioDriver = '⚡ 通道: 极速流式'`（`gold = false`）、`#streamInterval = '0.32'`。
     - 真实对话端到端起播延迟（`onTurnReply -> onAudioStart / isSpeaking`）：
       - `'auto'` 冷启动首标签页（含 `AudioContext` + `wLipSync` AudioWorklet 初始化）：`onAudioStart = 344.2ms`、`isSpeaking = 327.0ms`（`< 350ms`；观测到准备态提示 `⚡ 正在凝聚第 1/3 段语音中…`；`/api/synth/qwen/stream` 于 `/api/chat` 返回后 `2.8ms` 即发出；`peakMouthOpenY = 0.9954`、`restingMouthOpenY = 0`、`maxActiveSources = 21`、`wlipsyncReady = true`）。
       - `'auto'` 预热稳态：`onAudioStart = 263.9ms`、`isSpeaking = 242.6ms`（`< 350ms`；`peakMouthOpenY = 0.9999`、`afterInterruptRestingOpenY = 0`）。
       - `'html5'` 微 WAV 双 `<audio>` 乒乓接力：`onAudioStart = 218.1ms`、`isSpeaking = 218.2ms`（`peakMouthOpenY = 0.9932`、`restingMouthOpenY = 0`、`blobPlayCount = 7`、`distinctBlobAudioEls = 2` 交替 `el1 -> el2 -> el1 -> el2 -> el1`）；切换 `#btnAudioDriver` 至 `'🔊 通道: 原生稳定'`（`gold=true`, `lsV2='html5'`）后再切回 `'auto'`（`'⚡ 通道: 极速流式'`, `gold=false`, `lsV2='auto'`）完全正常。
     - 说话中与预演台 `#chkExprOnly` 实时 ON/OFF 验证：
       - 对话段 `0` 发声中：`00_Appeal_01 + Puzzle_02(0.88)`（徽章 `happy · 开心微笑 · smug`）→ 开 `ON` 瞬切 `00_Wait_01`（`exprOnly=true, bodyHeld=true`、保留 `Puzzle_02(0.88)`、徽章更新 `happy · 开心微笑 · smug · 锁身`、`isSpeaking=true`）→ 关 `OFF` 瞬时恢复 `00_Appeal_01`（`exprOnly=false`、徽章移除 `· 锁身`、`isSpeaking=true`）。
       - 预演台第 2 段红瞳（`segmentIndex=1`, seed `7`, `excited/high/chant`, `turnRedEyeCount=2`）：`00_Skill_02 + Serious_01(1.0) + eyeGlowWeight=1.0` → 开 `ON` 锁 `00_Wait_01` 且完整保留 `Serious_01(1.0)` 与 `eyeGlowWeight=1.0` → 关 `OFF` 精确还原 `00_Skill_02`（`prngExactMatch=true`、`0` 次 PRNG 重抽）。
  4. **7 张 `1440×900` 实拍截图人工目视复核（由真机验证员逐张确认）**：
     - `e2e_01_initial_auto_default.png`（默认 `auto` 通道忽略旧版 v1 `html5`）
     - `e2e_02_chat_auto_speaking.png`（真实 DeepSeek + `auto` 流式 + `wLipSync` 与解耦姿态）
     - `e2e_03_chat_expr_only_on.png`（说话中开启 `#chkExprOnly` 锁死 `00_Wait_01` 并更新徽章 `锁身`）
     - `e2e_04_chat_expr_only_off_restored.png`（说话中关闭 `#chkExprOnly` 实时恢复 `00_Appeal_01` 全身动作）
     - `e2e_05_lab_redeye2_expr_only_on.png`（预演台第 2 段红瞳开启 `#chkLabDirectorExprOnly` 保留红瞳发光）
     - `e2e_06_lab_redeye2_restored.png`（预演台第 2 段红瞳关闭后无重抽还原 `00_Skill_02`）
     - `e2e_07_chat_html5_relay.png`（`html5` 通道双 `<audio>` 微 WAV 接力发声与口型驱动）
     - 归档位置：验证会话产物目录 `/Users/aqua_night/.gemini/antigravity/brain/acf3baf5-c827-4faa-8d5b-ac58a325b60d/e2e_0*.png`。

- 现网在线进程、正式 SQLite 零 E2E 污染核验与非阻塞观察：
  - **现网在线进程**：宿主机 `:8790` 生产 `server.py`（PID `16179`，指向 `Megumin_Live2D_Studio/data/memory.sqlite3`，`/api/status`、`/api/llm/config` 8 情绪 + `director_config` 零明文、`/api/model` `19×9` 全正常，`/tmp/megumin_studio_8790_prod.log` `0` 条 `sk-` 泄露）与 `:18761` Apple MLX `8bit` Qwen3-TTS Worker（PID `74371`，全程零中断，`loaded=true, model=qwen3_sft_ep4_8bit, sr=24000, rss_mb=3028.0`）均处于健康运行态。
  - **正式库零 E2E 污染核验（`Megumin_Live2D_Studio/data/memory.sqlite3`）**：`PRAGMA integrity_check == ok`，表行数 `dialogue_turns=50`、`user_profile_facts=1`、`explosion_scores=0`、`schema_meta=1`、`sqlite_sequence=1`，`e2e_pollution_hits=0`。说明：旧生产进程 PID `5518` 在 Phase 2 重载窗口（`11:37:30+`）之前承接了真实用户对话（`id=196..218`，最晚时间 `2026-12-12 11:37:23`）并在 `SIGTERM` 退出时完成 WAL checkpoint，因而文件 SHA-256 由 `b6f3ab0686...` 更新为 `f3922af6e082a47cc34e0ba20eda08818bd652475cf05dd857048b25e7924663`；全表最大 `created_at = 11:37:23` 早于 E2E 启动且 E2E 关键词检索严格为 `0`，证实零测试污染。
  - **非阻塞轻度观察（留待后续可选打磨）**：真机目视观察到在 WebAudio 最后一块音频播毕时，若 `_emitState` 触发略早于 `audibleEndTime + 40ms`，顶部 `#speechPill` 指示胶囊可能短暂多停留一拍（音频本身、口型与导演状态均已正常归位 `isSpeaking=false, restingMouthOpenY=0`，不影响功能与口型归零）。
  - **文档门禁最终复跑（全部文档与本交接落盘后逐字实跑，退出码均为 `0`）**：
    - `T3-00`（`doc/task3/tasks.md`）：`T3_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=63 readonly_anchors=30 handoffs_rows=11 blocks={'bash': 31, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 6}`
    - `AC00`（`doc/task3/checklist.md`）：`AC00_TASK3_PLAN_CHECK_OK docs=5 headings=5 rules=12 acs=13 stages=7 studio_files=48 readonly_anchors=30 handoffs_rows=11 blocks={'bash': 31, 'inline_cmd': 5, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2}`
    - 统一锁定 `30` 处不可变只读/历史锚点零改动，并校验追加式 `doc/handoffs/README.md` 全部 `10` 条既有历史行逐行 SHA-256 完整保留 + 新增第 `11` 条索引指向有效文件。

- 接手文件：
  - 项目入口与索引：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - Task 3 五份文档：[spec.md](../task3/spec.md)、[design.md](../task3/design.md)、[tasks.md](../task3/tasks.md)、[checklist.md](../task3/checklist.md)、[runbook.md](../task3/runbook.md)
  - 本轮核心改动源码与单测：[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[choreography-director.js](../../Megumin_Live2D_Studio/js/choreography-director.js)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[server.py](../../Megumin_Live2D_Studio/server.py)、[test_task3_choreography_director.py](../../Megumin_Live2D_Studio/tests/test_task3_choreography_director.py)、[test_task3_backend_rework.py](../../Megumin_Live2D_Studio/tests/test_task3_backend_rework.py)、[test_tts_low_latency.py](../../Megumin_Live2D_Studio/tests/test_tts_low_latency.py)
  - 前序交接快照：[2026-12-12-task3-implemented.md](2026-12-12-task3-implemented.md)（只读历史交接，原样保留）、[2026-12-10-task2-oos-polish.md](2026-12-10-task2-oos-polish.md)
