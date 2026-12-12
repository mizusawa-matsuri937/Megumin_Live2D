# 2026-12-10 · Task 1 真实 DeepSeek 云端全链路实测通过（Layer 3 验收完成） 交接

- 当前范围、阶段与完成项：
  - **凭据安全迁移与模板复原（零读取、零打印任何密钥明文）**：
    - 将宿主机 `Megumin_Live2D_Studio/.env.example` 安全迁移至未追踪文件 `Megumin_Live2D_Studio/.env` 并收紧文件权限为 `0o600`，同时将 `Megumin_Live2D_Studio/.env.example` 恢复为标准空值模板 `DEEPSEEK_API_KEY=`（验证 `example_has_potential_sk: False`）。全程未读取、未输出、未落盘任何密钥明文。
  - **Layer 3 真实 DeepSeek（`deepseek-chat`）在线全链路实测通过**：
    - 在不触碰用户运行中 `:8790`（`PID 97367`，`mock` 模式）及既有 `:18761` MLX Qwen3-TTS Worker（`PID 74371`）的前提下，于临时端口 `:8791` 以正式模式启动 Studio（`./Megumin_Live2D_Studio/start.sh --port 8791 --worker-port 18761`，无 `LLM_PROVIDER=mock`），独立完成脱敏配置核验、真实两轮多轮 API 冒烟、真实 Chrome `1440×900` 线上 E2E、服务端日志零泄露检查以及 `T1-06` 只读锚点哈希/密钥静态复扫；验收完毕后已优雅停止 `:8791` 并删除临时日志。
  - **文档与验收记录同步归档**：
    - 更新 [doc/task1/tasks.md](../task1/tasks.md)、[doc/task1/checklist.md](../task1/checklist.md)、[doc/task1/runbook.md](../task1/runbook.md)、[README.md](../../README.md) 与 [doc/handoffs/README.md](README.md)，并追加本交接记录（严守只增不改原则，未修改任何历史交接、方案规范或业务代码）。

- 已有改动、分支与提交：
  - 当前目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），按 [doc/project-config.md](../project-config.md) 策略保留工作区状态，未执行 `git init` 或提交。
  - **本次变更范围**：
    - 凭据与模板：`Megumin_Live2D_Studio/.env`（未追踪，权限 `0o600`，已迁移就绪）、`Megumin_Live2D_Studio/.env.example`（已恢复标准空值 `DEEPSEEK_API_KEY=`）。
    - 新增交接：`doc/handoffs/2026-12-10-task1-deepseek-live-verified.md`。
    - 更新文档：`doc/task1/tasks.md`、`doc/task1/checklist.md`、`doc/task1/runbook.md`、`README.md`、`doc/handoffs/README.md`。
  - **只读零改动确认**：全部 Task 1 业务源码（`Megumin_Live2D_Studio/{server,llm_client,memory_store}.py`、`js/*`、`index.html`、`style.css`、`config/*`、`prompts/persona.txt`、`tests/test_task1_llm.py`）、`doc/task1/spec.md`、`doc/task1/design.md`、历史三份交接（[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md)）及全部只读资产目录均保持零改动。

- 分层验收与实测证据（`2026-12-10`，macOS `arm64` / Apple M4 Pro 24 GB / `zsh`）：
  1. **既有基线证据（Layer 0–2，保持完整有效）**：
     - 计划门禁 `AC00`、纯标准库 `17` 项单元/隔离本地桩测试及 Mock + Apple MLX `8bit` + Chrome `1440×900` `10/10` 确定性浏览器 AC 全部通过，详见 [2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md) 与 [doc/task1/checklist.md](../task1/checklist.md)。
  2. **Layer 3 真实 DeepSeek 云端在线实测（`2026-12-10`，临时端口 `:8791` + 复用 `:18761` MLX `8bit` Worker）**：
     - **环境、Worker 状态与脱敏配置核查（`STEP3_API_CHECKS_OK`）**：
       - 凭据状态：`Megumin_Live2D_Studio/.env` 存在（`True`，mode `0o600`）；`.env.example` 洁净（`example_has_potential_sk: False`）。
       - `GET /api/status`：`qwen.reachable=true`、`qwen.loaded=true`、`precision="8bit"`、`model="qwen3_sft_ep4_8bit"`、`load_time_s=1.42`、`rss_mb=2997.2`、`sr=24000`。
       - `GET /api/llm/config`：`provider="openai_compatible"`、`model="deepseek-chat"`、`endpoint="https://api.deepseek.com/v1/chat/completions"`、`api_key_configured=true`、`emotions=8`；脱敏核查 `status_has_sk=False`、`cfg_has_sk=False`、`cfg_has_api_key_field=False`。
     - **真实 DeepSeek 两轮多轮 API 冒烟（`POST /api/chat` -> `https://api.deepseek.com/v1/chat/completions`，`STEP4_LIVE_DEEPSEEK_MULTITURN_SMOKE_OK`）**：
       - **Turn 1**（`"你好惠惠！今天天气真好，适合一起去放爆裂魔法吗？"`）：HTTP `200`、`ok=true`、`provider="openai_compatible"`、`model="deepseek-chat"`、`fallback=false`、`retried=false`、`latency_ms=1597`、`turn_count=1`、`3` 段无舞台动作括号纯日文与合法 8 类情绪：
         - `[proud]` `ja`: `"ふふん、いい提案ですね、我が名はめぐみん！"` / `zh`: `"哼哼，这个提议不错呢，吾名惠惠！"`
         - `[excited]` `ja`: `"こんな晴天こそ爆裂魔法の出番です！"` / `zh`: `"正是这样的晴天才是爆裂魔法登场的时候！"`
         - `[neutral]` `ja`: `"ただし一日一発、それだけは譲れませんよ。"` / `zh`: `"不过一天一发，这一点我可不会让步哦。"`
       - **Turn 2**（`"那我们刚才约定好要去做什么来着？"`）：HTTP `200`、`ok=true`、`provider="openai_compatible"`、`model="deepseek-chat"`、`fallback=false`、`retried=false`、`latency_ms=2014`、`turn_count=2`、`3` 段连贯回忆 Turn 1 晴天一日一发爆裂魔法约定：
         - `[surprised]` `ja`: `"もう忘れたんですか？爆裂魔法の散歩ですよ！"` / `zh`: `"你已经忘了吗？是爆裂魔法散步啊！"`
         - `[excited]` `ja`: `"一日一発、晴天の空に芸術を咲かせるんです。"` / `zh`: `"一天一发，在晴空上绽放艺术！"`
         - `[proud]` `ja`: `"ほら、早くついてきなさい、相棒。"` / `zh`: `"喂，快点跟上来，搭档。"`
       - **会话记忆核查**：`GET /api/chat/history` 返回 `turn_count=2`、`turns_len=2`，两条 `assistant_raw` 经验证均为无代码围栏合法 JSON（`len=255, segments=3` 与 `len=245, segments=3`）；浏览器实测前通过 `DELETE /api/chat/history` 成功清零（`turn_count=0`）。
     - **真实 Chrome `1440×900` 线上 DeepSeek + Apple MLX `8bit` Qwen3-TTS + `wLipSync` E2E（`http://127.0.0.1:8791/`，`STEP5_LIVE_CHROME_E2E_OK`）**：
       - 页面状态：视口 `[1440, 900]`、模型 `Megumin_School_Outfit`、激活 `chat` 模式、LLM 状态胶囊 `"deepseek-chat · 已就绪"`（`llm-status-pill ready`，非 Mock）。
       - 交互与回复：经真实点击 `#btnChatSend` 发送 `"惠惠，快用最帅气的中二台词介绍一下你自己吧！"`，`deepseek-chat` 返回 HTTP `200`、`ok=true`、`fallback=false`、`retried=false`、`latency_ms=1937`、`turn_count=1`、`3` 段结构化台词：
         - `[proud]` `我が名はめぐみん！紅魔族随一の天才魔法使いなり！` / `吾名惠惠！红魔族第一的天才魔法师！`
         - `[excited]` `操るは爆裂魔法のみ、それ以外は語るに値せぬ！` / `我所掌握的唯有爆裂魔法，其余皆不值一提！`
         - `[proud]` `ふっ、震えるがいい、我が名を刻むがいい！` / `哼，尽管颤抖吧，把我的名字铭刻于心吧！`
       - 语音、口型与情绪动作：`3/3` 次 Qwen3-TTS `8bit` 合成全部 HTTP `200` 且 `lang="ja"`（段 `0` 走 `/api/synth/qwen/stream`，段 `1`/`2` 走 `/api/synth/qwen`）；`lipEngine="wlipsync"`（UI 激活 `wLipSync MFCC`），`peakMouthOpenY=0.9253`（`> 0.25`）、`minMouthOpenY=0`；动作轨迹 `["00_Wait_01", "00_Pride_01", "00_Excite_01", "00_Pride_01", "00_Wait_01"]`，`excited` 段叠加红瞳 `["20_Expression_Eye_01"]`。
       - 字幕布局、复位与人工视觉审阅：`#stageSubtitleBar` 三段全程可见（`[436..956, 763.3..852]`），与 `#telemetryCard`（`[12..330, 779..888]`）及 `.hud-bottom-right`（`[796.7..968, 860..888]`）重叠面积均为 `0.0`；播毕 `+0.5s` 归位 `playingMotion="00_Wait_01"`、`activeOverlays=[]`、`mouthOpenY=0`、`chatState.state="idle"`、`turnBadge="1/10 轮"`，`+4.0s` 字幕自动淡出（`opacity=0, visible=false`）；全局 `console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`；人工审阅全窗 `1440×900` 实测截图，确认模型、`deepseek-chat · 1937ms` 双语气泡、`deepseek-chat · 已就绪` 胶囊、`wLipSync MFCC` 遥测与 `#stageSubtitleBar` 渲染清晰且零遮挡、零密钥泄露。
     - **服务端日志零泄露、`T1-06` 只读锚点复扫与临时环境清理**：
       - 服务端运行日志（`46` 行）：`log_has_sk=False`、`log_has_bearer=False`（`SERVER_LOG_SECRET_CHECK_OK`）。
       - `T1-06` 只读锚点 SHA-256、依赖边界与静态密钥复扫：`env_present_and_ignored_by_scan: True`、`scanned_files: 19` -> `T1_06_READONLY_HASH_AND_SECRET_SCAN_OK`（退出码 `0`）。
       - 端口与进程清理：经 `lsof` 确认临时 `:8791` 服务已优雅停止且临时日志已删除；用户既有 `:8790`（`PID 97367`）与 `:18761` MLX Worker（`PID 74371`）保持在线未受任何影响。
  3. **全量文档确定性核验（`2026-12-10`）**：
     - 扫描全部 `12` 份项目与 Task 1 文档（`README.md`、`doc/project-config.md`、`doc/handoffs/*.md` 共 `5` 份、`doc/task1/*.md` 共 `5` 份）：全部 `169` 处文档内相对链接有效、`0` 模板占位符、`0` 明文密钥匹配、`T1-00..T1-06` 与 `AC00..AC16` 严格 1:1 完整对应，且 `doc/task1/runbook.md` 全部 `6` 段 `bash` 代码块通过 `zsh -n` 语法校验（`DOC_VALIDATION_OK docs=12 links=169 stages=7 acs=17 runbook_bash_blocks=6 secrets=0 placeholders=0`，退出码 `0`）。

- 运行提醒与关键决策：
  - **`:8790` 切换至真实 DeepSeek 模式提示**：用户当前在 `:8790` 运行的 Studio 进程（`PID 97367`）此前是以 `LLM_PROVIDER=mock` 环境变量启动的（`LLM_PROVIDER` 环境变量优先级高于 `config/llm_config.json`）。现 `Megumin_Live2D_Studio/.env`（`0o600`）已就绪且真实 DeepSeek 全链路已实测通过；若希望在默认 `http://127.0.0.1:8790/` 使用真实 `deepseek-chat` 对话，请先停止旧 `:8790` 进程，再于宿主机 `zsh` 执行不带 `LLM_PROVIDER=mock` 的启动命令：
    - `cd /Users/aqua_night/codex_project/Megumin_Live2D && ./Megumin_Live2D_Studio/start.sh`
    - 启动时会自动检测并复用已在线的 `:18761` Apple MLX `8bit` Worker（免重新加载模型），打开 `http://127.0.0.1:8790/` 见右上胶囊显示 `deepseek-chat · 已就绪` 即可。

- 遗留项与下一步：
  1. **切换默认 `:8790` 至正式在线模式（用户按需执行）**：停止 `mock` 模式的旧 `:8790`（`PID 97367`）并执行 `./Megumin_Live2D_Studio/start.sh` 即可直接在 `:8790` 使用真实 DeepSeek 对话。
  2. **版本控制（按需授权）**：工作区目前未初始化 Git；如需初始化并提交 Task 1 基线，须先获用户明确授权并确保 `.gitignore` 忽略 `Megumin_Live2D_Studio/.env` 与 `logs/`。
  3. **Task 2 后续演进**：可沿 `MemoryStore` 四方法边界平滑升级 SQLite / Mem0 / RAG 长期记忆，或在前端增量接入本地 ASR/VAD 语音输入。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - 历史交接快照：[2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
  - Task 1 方案、验收记录与运行说明：[spec.md](../task1/spec.md)、[design.md](../task1/design.md)、[tasks.md](../task1/tasks.md)、[checklist.md](../task1/checklist.md)、[runbook.md](../task1/runbook.md)
  - Task 1 后端交付物：[server.py](../../Megumin_Live2D_Studio/server.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[test_task1_llm.py](../../Megumin_Live2D_Studio/tests/test_task1_llm.py)、[llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[.env.example](../../Megumin_Live2D_Studio/.env.example)
  - Task 1 前端交付物：[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[lipsync-engine.js](../../Megumin_Live2D_Studio/js/lipsync-engine.js)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)
