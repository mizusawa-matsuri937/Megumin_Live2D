# 2026-12-10 · Task 1 惠惠桌宠大模型结构化对话实现与全链路验收完成 交接

- 当前范围、阶段与完成项：
  - **Task 1 全部工程阶段与验收项已完成（`T1-00..T1-06`、`AC00..AC16` 全部于 `2026-12-10` 独立实测通过）**：
    - `T1-01`（静态配置与人设）：新建 `Megumin_Live2D_Studio/config/llm_config.json`、`config/emotion_map.json`（8 类情绪与 `Megumin_School_Outfit` 19 动作/9 表情 100% 对齐，零 `.exp3.json` 引用）、`prompts/persona.txt` 与默认空值 `DEEPSEEK_API_KEY=` 的 `.env.example`。
    - `T1-02`（纯标准库 LLM 客户端与 10 轮记忆）：新建 `Megumin_Live2D_Studio/llm_client.py`（857 行，支持 `LLM_ENV_FILE` 动态读取且不污染 `os.environ`、BOM/`export`/引号/行内 `#` 解析、占位 Key 拦截、3 分支 `base_url` 规范化与 scheme 白名单、主机名代理分流、7 步严格校验与 6 种舞台动作括号清洗、仅限 HTTP `200` 格式/空 `choices` 失败的单次修正重试与 `fallback: true` 降级、正则密钥脱敏、确定性 `mock` 提供方及 `persona.txt` 内存 `"json"` 尾注防呆）、`memory_store.py`（107 行，线程安全 10 轮滑窗，暴露 `append_turn` / `get_context_messages` / `get_history` / `clear` 四方法边界）及 `tests/test_task1_llm.py`。
    - `T1-03`（网关 HTTP 路由与断连保护）：增量扩展 `Megumin_Live2D_Studio/server.py`（1067 行），挂载实例级 `memory_store`/`chat_lock`/`chat_epoch`/`llm_client`（兼容 `MagicMock` 回退），接入 `GET /api/llm/config`、`POST /api/chat`（`<=65536` 体积与 `>2000` 截断、`chat_epoch` 抢占与 `MSG_PEEK` 断连校验、写回成功后提交历史）、`GET/DELETE /api/chat/history` 与 CORS `DELETE` 预检，保持静态白名单严禁直读 `/config/*`、`/prompts/*`、`/.env`，并补齐 `/api/synth/qwen*` 的 `BrokenPipeError`/`headers_sent` 及 `resp.fp.peek(1)` + `select.select` 断连传播保护；扩展 `tests/test_task1_llm.py` 至 17 项单元/集成测试。
    - `T1-04`（前端核心 ES Modules 与 `AC10` 播毕口型衰减修复）：更新 `js/lipsync-engine.js`（新增 `_mutedUntilSpeaking` 强制停止静默闩锁；并于 `T1-06` `AC10` 实测捕获播毕 `+0.2s` 口型尾音残留缺陷后增补 `postSpeechSilent` 平滑快速收口，保持发声期 `isSpeaking === true` 行为不变）、`js/live2d-stage.js`（`_motionSeq` 乱序防护、默认情绪表与幂等 `setExpressionOverlay`/`applyEmotion`）、`js/tts-audio-bus.js`（`800ms` `resume()` 超时、`AutoplayBlockedError`、`_playbackWaiters`、非破坏性 `synthesizeWav`、`playDecodedBuffer`、`waitForPlaybackEnd`），新建零顶层 DOM 依赖的 `js/dialogue-controller.js`（同步手势解锁、`settle()` 防 `unhandledrejection`、单锁 N 段混合流水线、`1.8s` 单段失败垫片、`fallback: true` 纯字幕、`interrupt()` 及 `turnId` 门控 `3.5s` 字幕淡出）。
    - `T1-05`（双模式工作台 UI、防遮挡字幕与 19 钩子）：更新 `index.html`（1626 行）与 `style.css`（1611 行），实现 `💬 AI 对话模式` / `🎙️ 直接配音模式` 并存及跨入口互斥打断、`#stageSubtitleBar` 桌面布局（`left: 436px; right: 24px; bottom: 48px;`）、全量 `createElement` + `textContent` 防 XSS 渲染（`innerHTML_hits=0`）与硬化 `escapeHtml`，完整保留原有 12 个并新增 7 个 `window.__MEGUMIN_STUDIO__` 自动化钩子（共 19 个）。
    - `T1-06`（全链路实测验收与文档交接）：完成宿主机 Apple MLX `8bit` + 真实 Chrome `1440×900` 全链路 E2E 实测、只读目录 SHA-256 与静态扫描核查，并回填 `doc/task1/{tasks,checklist,runbook}.md`、`README.md` 与本交接记录。

- 已有改动、分支与提交：
  - 当前目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），按 [doc/project-config.md](../project-config.md) 策略保留工作区文件状态，未执行 `git init` 或提交。
  - **改动范围严格限定在可写目录**：
    - 新增：`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/.env.example`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`doc/handoffs/2026-12-10-task1-implemented.md`。
    - 修改：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`doc/task1/tasks.md`、`doc/task1/checklist.md`、`doc/task1/runbook.md`、`doc/handoffs/README.md`、`README.md`。
    - 保留只读零改动：`doc/task1/spec.md`、`doc/task1/design.md`、历史交接 [2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md) 与 [2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)，以及全部只读资产目录（`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`*.zip`）。

- 分层验收与实测证据（`2026-12-10`，macOS `arm64` / Apple M4 Pro 24 GB / `zsh`）：
  1. **计划完整性门禁（`T1-00` / `AC00`）**：
     - `AC00_PLAN_CHECK_OK: 10 docs, 15 impl rules, 17 ACs`（退出码 `0`）。
  2. **单元测试、静态核验与隔离本地桩验收（`T1-01`–`T1-05`、`AC02`–`AC05`/`AC07`/`AC11` 及混合项后端段）**：
     - `T1-01`：`T1_01_CONFIG_OK: 8 emotions verified against Megumin_School_Outfit`（退出码 `0`）。
     - `T1-02` & `T1-03`：`py_compile` 退出码 `0`；AST 纯标准库扫描 `T1_03_STDLIB_AND_ROUTES_OK files= 4`；`.venv_qwen`（Python `3.12.14`）`unittest discover` `Ran 17 tests in 5.765s — OK`；系统 `python3` `unittest discover` `Ran 17 tests in 6.244s — OK`（退出码均为 `0`）。
     - `T1-04`（含 `AC10` 播毕衰减修复后复验）：全部 4 个 ES Modules 通过 `jsc -m` + 符号核验输出 `T1_04_ESM_AND_SYMBOLS_OK`（退出码 `0`）。
     - `T1-05`：`T1_05_UI_XSS_AND_19_HOOKS_OK used_ids= 100 innerHTML_hits= 0`（退出码 `0`）。
     - 独立后端 AC 精确输出（均退出码 `0`）：
       - `AC02`：`AC02_PROVIDER_4URLS_TIMEOUT30_OK paths= ['/v1/chat/completions', '/v1/chat/completions', '/v1/chat/completions', '/v1beta/openai/chat/completions'] timeouts= [30.0, 30.0, 30.0, 30.0]`
       - `AC03`：`AC03_DOTENV_REDACTION_AND_LOOPBACK_PROXY_OK ext_proxy= 1 loopback_direct= 2`
       - `AC04`：`AC04_JSON_MODE_FENCE_AND_EMPTY_CHOICES_OK calls= 3 fallback= True`
       - `AC05`：`AC05_SEGMENTS_VALIDATION_OK total_stub_calls= 7 mock_3seg= 3`
       - `AC06`（后端）：`AC06_EMOTION_MAP_BACKEND_OK verified_motions= 19 verified_exprs= 9`
       - `AC07`：`AC07_PERSONA_DYNAMIC_RELOAD_AND_JSON_GUARD_OK sha256= 1a79ccaa22dd`
       - `AC11`：`AC11_MEMORY_STORE_4METHODS_AND_10TURNS_OK upstream_msgs= 22 after_delete= 0`
       - `AC12`（后端）：`AC12_RETRY_FALLBACK_NO_POLLUTION_OK calls= 5 ctx_msgs_after_fb= 4`
       - `AC13`（后端）：`AC13_ISOLATED_ERRORS_AND_HOT_RECOVERY_OK codes= ('MISSING_API_KEY', 'UPSTREAM_TIMEOUT', 'UPSTREAM_ERROR') timeout_calls= 1`
  3. **宿主机 Apple MLX `8bit` + 真实 Chrome `1440×900` 全链路 E2E 与只读哈希扫描（`T1-06`）**：
     - 运行态服务：`LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790`），复用切换至 `8bit` 精度的 `:18761` MLX Qwen3-TTS Worker（`loaded=true`、`reachable=true`、`load_time_s=1.42s`、`rss_mb=2997.2 MB`）。
     - 全局浏览器审计：`ALL_BROWSER_AC_SCRIPTS_AND_ZERO_ERRORS_OK`（`passed_count=10, failed_count=0, console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`，退出码 `0`）：
       - `AC01`：`AC01_STDLIB_AND_READONLY_HASH_OK files= 4` + `AC01_HTTP_ESM_OK` + `{"ok": true, "modelId": "Megumin_School_Outfit", "loadedModules": ["/js/tts-audio-bus.js", "/js/live2d-stage.js", "/js/lipsync-engine.js", "/js/dialogue-controller.js"]}`
       - `AC06`（浏览器）：`{"ok": true, "verifiedEmotions": 8, "exprOnlyOverlays": ["20_Expression_Shame_01"]}`
       - `AC08`：`AC08_PRECONDITION_QWEN_READY precision= 8bit rss_mb= 2997.2` + `{"ok": true, "ttsCount": 2, "maxMouthOpenY": 0.9919, "minMouthOpenY": 0.0001, "lipEngine": "wlipsync", "wlipsyncReady": true}`
       - `AC09`：`AC09_MOCK_MULTISEG_READY segments= 3` + `{"ok": true, "lockReleaseToPrefetchMs": 0, "prefetchLeadBeforeSeg0EndMs": 2771, "interSegmentGapMs": 14}`
       - `AC10`（首轮捕获播毕 `+0.2s` `OPEN_Y=0.0768` 缺陷并修复复验通过）：`AC10_FADE_CONFIG_OK subtitle_fade_delay_ms= 3500` + `{"ok": true, "resetMotion": "00_Wait_01", "fadedAt4s": true, "samplesChecked": 90}`（零闪断、截图确认 `OPEN 0.00`）
       - `AC12`（浏览器）：`{"ok": true, "ttsCalled": 0, "xssTriggered": false, "motion": "00_Wait_01"}`
       - `AC13`（浏览器）：`{"ok": true, "chatState": "error", "motion": "00_Wait_01", "bubbleAndSubtitleVerified": true}`
       - `AC14`：`AC14_TTS_ERROR_HOLD_CONFIG_OK tts_error_hold_ms= 1800` + `{"ok": true, "unhandledCount": 0, "seg2HoldMs": 1771, "seg3Spoke": true, "endMotion": "00_Wait_01"}`
       - `AC15`：`AC15_PRECONDITION_READY` + `{"ok": true, "thinkingAborted": true, "openYAt130ms": 0.0027, "newTurnSpoke": true, "leakedStaleSubtitle": false}`
       - `AC16`：`AC16_SERVER_AND_DEMO_SAMPLE_OK` + `{"ok": true, "viewport": [1440, 900], "hooksVerified": 19, "overlapArea": 0, "demoSpeakingOpenY": 0.867, "historyTurnsPreserved": 11}`（实测矩形：`#telemetryCard` `[12..330, 779..888]`、`#stageSubtitleBar` `[436..956, 763..852]`、`.hud-bottom-right` `[797..968, 860..888]`）
     - 只读基线哈希、依赖边界与静态密钥扫描：`T1_06_READONLY_HASH_AND_SECRET_SCAN_OK`（退出码 `0`；全部 5 处只读锚点文件字节数与 SHA-256 精确匹配、`.venv_qwen` 零禁止第三方包、`Megumin_Live2D_Studio/**/*.py` 100% 标准库导入、全目录零明文密钥泄露）。
     - 宿主机最终端口状态：验收用临时 Studio 服务（`:8790`）已优雅停止（`PORT_8790_CLEANLY_STOPPED`）；既有 `:18761` MLX Qwen3-TTS Worker 保持健康运行（`8bit`、`loaded=True`、`rss_mb=2997.2`）。
  4. **未运行项（如实披露）**：
     - **真实 DeepSeek 云端在线 API 冒烟未运行**：宿主机 `Megumin_Live2D_Studio/.env` 不存在（`False`），且环境中未配置 `DEEPSEEK_API_KEY`（`False`）或 `LLM_API_KEY`（`False`）。OpenAI 兼容请求格式、URL 规范化、`.env` 读取、代理分流与脱敏已在本地 HTTP 桩与代理探针中全量实测通过，真实云端响应质量待用户填入真实密钥后实测。

- 使用方式：
  1. **离线 Mock 体验（无需 API Key）**：
     - 在宿主机 `zsh` 执行 `cd /Users/aqua_night/codex_project/Megumin_Live2D && LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`，打开 `http://127.0.0.1:8790/` 即可在 `💬 AI 对话模式` 体验 1~3 段日语配音 + 中文字幕 + 8 情绪动作 + 口型同步，或切至 `🎙️ 直接配音模式` 使用原有全部配音功能。
  2. **接入真实 DeepSeek API（支持免重启热生效）**：
     - 执行 `cp Megumin_Live2D_Studio/.env.example Megumin_Live2D_Studio/.env`，用本地编辑器将 `DEEPSEEK_API_KEY=` 填入真实密钥后保存（或通过终端环境变量导出 `DEEPSEEK_API_KEY`），运行 `./Megumin_Live2D_Studio/start.sh`；运行期间修改 `.env`、`config/llm_config.json` 或 `prompts/persona.txt` 均在下一条对话请求自动生效。
  3. **只读复核与故障排障**：
     - 使用 `curl --noproxy 127.0.0.1` 调用 `/api/status`、`/api/model`、`/api/llm/config`、`/api/chat/history`；完整排障与浏览器 Autoplay 说明见 [doc/task1/runbook.md](../task1/runbook.md)。

- 遗留项与下一步：
  1. **真实 DeepSeek 云端冒烟**：待用户配置真实 `DEEPSEEK_API_KEY` 后，按 [doc/task1/runbook.md](../task1/runbook.md) §2 启动服务并发送多轮对话验证线上 `deepseek-chat` 延迟、JSON 合规率与日语口语自然度。
  2. **版本控制（按需授权）**：工作区目前无 `.git`，如需初始化 Git 与提交基线，须先获用户明确授权并确认 `.env` 与 `logs/` 已被忽略。
  3. **后续演进（Task 2 预留）**：可沿 `MemoryStore` 四方法接口平滑接入 SQLite / Mem0 / RAG 长期记忆，或在前端增量接入本地 ASR/VAD 语音输入。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
  - Task 1 方案、验收记录与运行说明：[spec.md](../task1/spec.md)、[design.md](../task1/design.md)、[tasks.md](../task1/tasks.md)、[checklist.md](../task1/checklist.md)、[runbook.md](../task1/runbook.md)
  - Task 1 后端交付物：[server.py](../../Megumin_Live2D_Studio/server.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[test_task1_llm.py](../../Megumin_Live2D_Studio/tests/test_task1_llm.py)、[llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[.env.example](../../Megumin_Live2D_Studio/.env.example)
  - Task 1 前端交付物：[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[lipsync-engine.js](../../Megumin_Live2D_Studio/js/lipsync-engine.js)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)
