# Task 1：惠惠桌宠大模型结构化对话接入 设计

规格见 [spec](spec.md)，运行与排障命令见 [runbook](runbook.md)，项目环境约束见 [project-config](../project-config.md)。

## 实现思路与选择理由

### 1. 纯标准库 `urllib.request` 与按主机名代理分流 vs 第三方 SDK / FastAPI 重写（`R01`、`R02`、`R03` / `AC01`、`AC02`、`AC03`）

- **现状约束**：本机语音推理环境 `Megumin_Live_Playground/.venv_qwen`（CPython `3.12.14`）由 `uv` 创建，环境内**不含 `pip` 二进制**，且未安装 `openai`、`httpx`、`aiohttp`、`fastapi`、`uvicorn` 或 `python-dotenv`；而 `start.sh` 兜底使用的宿主机 `python3`（`3.14.6`）连 `requests` 亦未安装。现有网关 `Megumin_Live2D_Studio/server.py`（725 行）完全基于标准库 `http.server.ThreadingHTTPServer` 与 `urllib.request`。
- **方案选择**：在 `Megumin_Live2D_Studio/` 内以 100% Python 标准库（`urllib.request`、`urllib.parse`、`json`、`ssl`、`select`、`socket`、`os`、`threading`）实现无状态客户端 `llm_client.py`、滑动上下文 `memory_store.py` 与内存态 `.env` 解析器，并在 `server.py` 增量挂载 `/api/chat`、`/api/chat/history` 与 `/api/llm/config`，确保在 `.venv_qwen/bin/python` 与宿主机 `python3` 下零安装一致运行。
- **URL 协议校验与按主机名代理分流（`R03`、`AC02`、`AC03`）**：
  1. **协议白名单**：`llm_client.py` 对规范化后的 `endpoint` 强制校验 `urlsplit(endpoint).scheme in {"http", "https"}` 且 `netloc` 非空，阻断 `urllib` 默认 `file://` / `ftp://` 处理器隐患。
  2. **回环直连 vs 公网继承系统代理**：macOS 开启 Clash / Surge 且未设 `NO_PROXY=127.0.0.1` 时，默认 `urlopen` 会把本地回环流量发往代理导致 `400`/`502`。因此按目标 `hostname` 精确分流：凡 `hostname in {"127.0.0.1", "localhost", "::1"}`（涵盖 `:18761` Qwen3 Worker、本地 OpenAI 兼容测试桩及本机 Ollama `127.0.0.1:11434`）一律走 `LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))` 直连；凡非回环外部主机（如 `api.deepseek.com` 及 `AC03` 代理探针域名 `llm-upstream.example`）一律调用默认 `urllib.request.urlopen(req, timeout=timeout_s, context=ssl_ctx)` 继承系统 `HTTPS_PROXY`/`HTTP_PROXY`（HTTPS 固定使用校验证书的 `ssl.create_default_context()`，并显式携带 `User-Agent: MeguminLive2DStudio/1.0` 与 `Accept: application/json` 避免公网网关 Cloudflare WAF `403 Error 1010`）。
- **备选方案与放弃理由**：
  - *引入 `openai` / `httpx` + `FastAPI` + `WebSocket`*：需向只读 `.venv_qwen` 强行注入新包并重写现有全部静态资源、`Range` 音频流与 NDJSON 代理，违反 `R01` 只读与零依赖边界。

### 2. `Open-LLM-VTuber` 架构吸收与反模式裁剪（`R01`、`R02`、`R04`–`R06`、`R08`、`R11`、`R14` / `AC02`、`AC04`–`AC06`、`AC08`、`AC11`、`AC15`）

对照 `Open-LLM-VTuber/Open-LLM-VTuber`（后端 MIT）源码，按单用户高响应桌宠场景取舍如下：

| 架构维度 | 采纳的 `Open-LLM-VTuber` 核心设计 | 拒绝盲目照搬的反模式及原因 | 关联规则 / AC |
|---|---|---|---|
| 大模型与记忆分层 | 借鉴 `StatelessLLMInterface` + `OpenAICompatibleLLM` 与 `BasicMemoryAgent` 解耦：传输层只负责无状态 `/chat/completions` 调用，滑动会话独立封装于 `MemoryStore` | 不引入多角色 `conf.yaml` 树、Letta/MCP 插件总线与 `group_conversation` 群聊编排，单文件 `config/llm_config.json` 即可零代码切换 DeepSeek / OpenAI / Gemini / Ollama | `R02`、`R11` / `AC02`、`AC11` |
| 多通道段落队列与容错 | 借鉴 `SentenceOutput`（语音文本 + `DisplayText` + `Actions`）三通道与 `TTSTaskManager` 单段失败静默垫片：每段拆为 `ja`（仅送 TTS）、`zh`（字幕/气泡）、`emotion`（舞台动作），单段 TTS 报错时停留字幕 `1.8s` 继续推进不死锁 | 不采用行内 `[joy]` 正则标签剥离（流式纯文本易漏切标签导致 TTS 朗读括号词），直接启用 DeepSeek `response_format={"type":"json_object"}` + 围栏清洗 + 单次修正重试 | `R04`、`R05`、`R12`、`R13` / `AC04`、`AC05`、`AC12`、`AC14` |
| 单源情绪表与 XSS 安全 | 借鉴 `model_dict.json` 的 `emotionMap`/`actionMap` 单源驱动：由 `config/emotion_map.json` 统一约束 8 情绪键名与 Live2D 动作映射 | 不引用 `Open-LLM-VTuber-Web` 前端代码（v1.2+ 自定义许可证）；所有字幕、气泡与错误文本强制使用 DOM `textContent` 渲染（禁用 `innerHTML` 拼接防 XSS） | `R01`、`R06`、`R12` / `AC01`、`AC06`、`AC12` |
| 口型同步与硬停止闭嘴 | 保留浏览器端 `wLipSync`（`mrxz/wLipSync` MIT，AudioWorklet + WASM MFCC 4 轴元音口型）与共享 Web Audio `GainNode` 总线，并在 `reset()` 增加静音门闩隔绝 Worklet 残余尾音 | 拒绝回退为后端 `pydub` 切片计算 1D RMS `volumes` 数组（仅单轴上下开合、易因 PCM 编码失配静默失效且存在前后端时钟漂移） | `R08`、`R14` / `AC08`、`AC15` |
| 打断门控与防串音 | 借鉴 `TTSTaskManager.clear()` 与 Issue #384 并发教训，用单调 `turnId` + 全链路 `AbortController` + 服务端断连/世代检测门控所有异步恢复点与写库动作 | 不引入麦克风 Silero VAD 常驻唤醒与 ASR 识别栈，打断由停止按钮、跨模式切换或新消息发送确定性触发 | `R01`、`R11`、`R14` / `AC11`、`AC15` |

### 3. 适配 `worker_qwen.py` 单锁特性的混合流水线预取与手势保活（`R09`、`R14` / `AC08`、`AC09`、`AC14`、`AC15`）

- **底层实测约束**：
  1. `Megumin_Live_Playground/worker_qwen.py:29` 使用全局单一 `threading.Lock()` 串行保护 Apple MLX 推理（实测 8-bit `RTF ~0.42x`，合成 `4.0s` 语音仅需 `~1.68s`）。并发请求多段只会在锁外排队，无法提速首包。
  2. 现有 `MeguminTTSAudioBus.speakStream()` 在读到 NDJSON 流末尾 `{"type":"done"}` 时即 `resolve`（此时 Worker 锁已释放，而浏览器 `AudioContext` 仍剩约 `55%` 时长的已调度缓冲正在发声）；现有 `speakFull()` 首行会调用 `this.stop()` 清空音频总线，不能用于后台预取。
  3. **浏览器 Autoplay 手势保活约束**：`POST /api/chat` 等待大模型耗时 `~1–3s+`，若等 `/api/chat` 返回后才首次创建/恢复 `AudioContext`，Safari/Chrome 的瞬态用户手势令牌（Transient User Activation）会过期，且无手势时 `audioCtx.resume()` 可能无限 pending。因此 `DialogueController.sendMessage()` 必须在发起 `await fetch('/api/chat')` **之前的同步手势调用栈内**立即启动 `const audioReadyPromise = this.audioBus.ensureAudioReady()`（并为 `resume()` 加 `800ms` 有界超时保护）。
- **N 段（`0..K-1`）单锁混合流水线设计**：
  1. **无损总线原语 + 结果盒包装**：在 `MeguminTTSAudioBus` 新增不触碰当前播放状态的 `synthesizeWav(payload, { signal })`、精确校准 `_nextPlayTime` 的 `playDecodedBuffer(audioBuffer, { signal, wavBlob })`、以及在 `stop()` 时由 `_playbackWaiters` 主动唤醒的 `waitForPlaybackEnd(signal)`。所有后台预取 Promise 创建瞬间立即通过 `settle(p) = p.then(value => ({ ok: true, value }), error => ({ ok: false, error }))` 封装为永不裸 reject 的结果对象，杜绝后台预取快速返回 HTTP `500` 时在 `waitForPlaybackEnd` 期间触发浏览器 `unhandledrejection`（`AC14`）。
  2. **严格串行拿锁、并行播音时序**：
     - `i = 0`：应用第 `0` 段情绪与字幕，执行 `speakStream(seg0, { signal })`（`TTFA ~0.14–0.28s`）；无论 `speakStream` 正常 `done` 还是抛错返回（此时 Worker 单锁均已释放），立即在后台启动 `nextPrefetch = K > 1 ? settle(synthesizeWav(seg1, { signal })) : null`，随后正常段走 `await waitForPlaybackEnd(signal)`、失败段走可中断 `await abortableDelay(1800, signal)`；
     - `i = 1..K-1`：**先** `const pref = await nextPrefetch`（确保绝不双发抢锁，且即使第 `0` 段是 `0.4s` 极短句也能平滑等待第 `1` 段解码完毕而不会提前切字幕干张嘴），校验 `turnId`/`signal` 后立即启动 `i + 1` 段后台预取，随即同步切换第 `i` 段情绪与中文字幕，成功则 `await playDecodedBuffer(pref.value.audioBuffer, ...)`（`~0ms` 间隙），失败则停留字幕 `1.8s` 继续推进。
  3. **硬停止 Worklet 尾音门闩（`AC15`）**：`wlipsync-single.js` 的 `WLipSyncAudioNode` 在独立音频线程内以 `SmoothDamp`（`smoothness = 0.042`）衰减 `wlipsyncNode.volume`，主线程 `lipSyncEngine.reset()` 无法直接清零 Worklet 异步属性，否则在 `stop()` 后 `130ms` 会把嘴部重新顶开至 `~0.12`。为此在 `MeguminLipSyncEngine.reset()` 中置位 `this._mutedUntilSpeaking = true`（仅当 `update(dt, isSpeaking)` 收到 `isSpeaking === true` 时解除），确保打断后首帧（`~16ms << 150ms`）口型即锁定 `< 0.004` 闭合态，同时不影响自然播毕（不调 `reset()`）的柔和收口曲线。

### 4. `Megumin_School_Outfit` 实测 8 情绪映射与幂等复位机制（`R06`、`R08`、`R10` / `AC06`、`AC08`、`AC10`）

- **模型资产实测依据**：`Megumin_School_Outfit` 的 `.model3.json` 中 `Expressions: []`（**零 `.exp3.json` 文件**），包含 `19` 个全身动作 `00_*.motion3.json`（全部 `Loop: true`）和 `9` 个静态表情快照 `20_Expression_*.motion3.json`（其中 `8` 个覆盖 `37~38` 条面部参数，唯独 `20_Expression_Eye_01` 仅含单参数 `PARAM_LIGHT: 22.13` 红瞳发光）。
- **四项关键防坑设计**：
  1. **避免静态快照抹除动态眼神曲线**：`00_Surprise_01` 自带睁眼与瞳孔骤缩曲线（`PARAM_EYE_L/R_OPEN: 1.3`、`PARAM_EYE_SCALE: -0.8`），`00_Excite_01` 自带星瞳闪烁曲线（`EYE_TWINKLE_01: 1.35`）。若默认叠加 `37~38` 参数的 `20_Expression_*` 快照会直接覆盖动态眼神；因此全身动作模式下 `expression` 统一设 `null`，仅在 `excited` 上安全叠加单参数 `eyeGlow: true`（`20_Expression_Eye_01`），并保留 `exprOnly` 字段供「仅切面部快照、保持 `00_Wait_01` 身体待机」可选模式使用。
  2. **规避 `00_Anger_02` 段间静态嘴陷阱**：段间静音过渡帧（`blendWeight <= 0.002`）`00_Anger_02` 会切回静态嘴贴图 `PARAM_MOUTH_02 = 1`，故 `angry` 默认绑定 `00_Anger_01`。
  3. **幂等情绪写入与异步动作序号防乱序（`R08`、`AC08`）**：新增幂等 `setExpressionOverlay(name, { eyeGlow })` 与 `applyEmotion(emotion, { exprOnly })` 替代翻转式 `toggleExpressionOverlay`，并在 `playMotion()` 内引入单调递增 `_motionSeq` 防止 `motionPreload: 'NONE'` 首次异步加载动作 JSON 乱序覆盖最新姿态。
  4. **循环动作播毕与打断双路强制归位（`R10`、`R14` / `AC10`、`AC15`）**：因所有 `00_*` 均为 `Loop: true`，正常播毕、降级/错误收尾与主动 `interrupt()` 均负责切回 `neutral`（`00_Wait_01` + `clearOverlays()`），且 `3.5s` 字幕淡出定时器严格校验 `turnId === this.turnId`。

### 5. 多段长回答、单/多情绪去锚定与长句 TTS 余量设计（`R02`、`R05`、`R07`、`R08` / `AC02`、`AC05`、`AC07`、`AC17`）

- **“短句 + 固定双情绪”根因与去锚定策略**：
  1. **Few-Shot 多样化去锚定（`R05`、`R07` / `AC07`、`AC17`）**：`deepseek-chat` 在 `json_object` 模式下对 `system` 提示词中的示例结构极度敏感——若仅给 1 条「2 短段 + 2 种情绪」示例，模型会将所有回复机械套入双段双情绪模板。因此 `prompts/persona.txt` 显式提供 **3 组结构迥异的 JSON 示例**（示例 A：`3` 段全程保持单一 `"happy"` 的温柔陪伴长回复；示例 B：`5` 段跨越 `surprised -> angry -> proud -> excited -> shy` 5 种情绪的戏剧化争辩长回复；示例 C：`1` 段 `"neutral"` 简明回应），并明确指示情绪既可通篇保持单一情绪，也可在 `1~6` 段内随话锋展开 `3~5+` 次多层次转折。
  2. **放宽配置天花板与历史记忆去锚定（`R02`、`R05`、`R11` / `AC02`、`AC05`、`AC17`）**：将 `max_segments` 提升至 `6`（支持 `LLM_MAX_SEGMENTS` 环境变量覆盖）、`ja_max_chars_hint` 提升至 `100`（引导每段 `1~2` 句完整日语表达约 `25~95` 字，且后端校验不按字数拒绝合法非空长句以避免无效重试）、`max_tokens` 提升至 `2048`（为 6 段充实双语 JSON 预留充足输出预算）。同时注意运行态 `MemoryStore` 会将最近 10 轮历史拼入上下文自回归强化，热更新 `persona.txt` 后需执行一次 `DELETE /api/chat/history`（或点击 UI「清空」）清除旧短句样本锚定。
  3. **单段长句 Qwen3-TTS 解码余量（`R08` / `AC17`）**：只读 `worker_qwen.py:202` 默认 `max_new_tokens = 360`（`@ 12.5 Hz` 约 `28.8s`），夹逼上限为 `[80, 600]`（最大 `48.0s`）。为确保 `80~100` 字慢速戏剧化日语长句绝不尾音截断，`DialogueController._buildTtsPayload()` 显式传递 `max_new_tokens: 520`（约 `41.6s` 音频余量，完全落在 Worker 原生 `[80, 600]` 范围内，零改动只读 `worker_qwen.py`）；同时更充实的首段音频（`~6–14s`）进一步拉宽了第 `0` 段流式 `done` 后后台 WAV 预取第 `1` 段的零间隙缓冲窗口。
  4. **单情绪持续幂等与多行字幕上向生长（`R08`、`R15` / `AC08`、`AC16`、`AC17`）**：当整轮 3~5 段全部保持同一情绪（如全程 `"happy"`）时，`stage.applyEmotion()` 的 `this.playingMotion?.name !== targetMotion` 幂等守卫保证首段起播循环动作后后续段绝不重置第 0 帧抽动；`#stageSubtitleBar` 以 `bottom: 48px` 锚定向上折行生长并配 `max-height: 36vh; overflow-y: auto;` 极端长文保护，长句折 2~4 行仍与 `#telemetryCard` 及 `.hud-bottom-right` 保持 `0 px²` 重叠。

---

## 组件、流程与关键结构

### 1. 组件职责总表

| 组件或文件 | 负责的行为 | 输入 → 输出 | 关联规则 |
|---|---|---|---|
| `Megumin_Live2D_Studio/config/llm_config.json` | 声明大模型提供方（`openai_compatible` / `mock`）、端点、模型、采样超参、超时、历史轮数与错误/降级文案常量 | JSON 配置文件 + 每请求环境变量/`.env` 动态覆盖 → `LLMRuntimeConfig` | `R01`, `R02`, `R10`, `R11`, `R12`, `R13` |
| `Megumin_Live2D_Studio/config/emotion_map.json` | 8 类标准情绪到 `Megumin_School_Outfit` 实测 `00_*` 动作、`eyeGlow` 与 `exprOnly` 快照的顶层单源映射表 | 情绪键或任意值 → 归一化情绪配置项（越界回退 `neutral`） | `R01`, `R06`, `R08`, `R10` |
| `Megumin_Live2D_Studio/prompts/persona.txt` | 独立外置的桌宠惠惠系统人设、语言边界、8 情绪枚举说明及 3 组去锚定多样化 JSON 示例（单情绪多段 / 5 段多情绪 / 1 段简明；每请求动态读取，缺 `"json"` 字样时内存自动补尾注） | UTF-8 文本文件 → `messages[0]` (`role: "system"`) | `R01`, `R04`, `R05`, `R07` |
| `Megumin_Live2D_Studio/.env.example`（及未追踪 `.env`） | 提供空值 `DEEPSEEK_API_KEY=` 与注释示例模板；运行时支持 `LLM_ENV_FILE` 路径覆盖并仅在内存解析，绝不污染 `os.environ` | `.env` 文件 / 进程环境变量 → 内存凭据与脱敏布尔值 `api_key_configured` | `R01`, `R03` |
| `Megumin_Live2D_Studio/llm_client.py` | 纯标准库无状态 OpenAI 兼容客户端、按主机名代理分流、4 分支确定性 `mock` 生成器、三分支 URL 规范化、围栏/`<think>`/动作括号清洗、`segments[:cfg.max_segments]`（默认 `6`）校验、动态 `build_retry_correction_prompt(max_segments)` 单次重试与密钥正则脱敏 | `(user_message, context_messages, persona_text, config)` → `ChatTurnResult` 或脱敏 `LLMClientError` | `R01`, `R02`, `R03`, `R04`, `R05`, `R06`, `R07`, `R12`, `R13` |
| `Megumin_Live2D_Studio/memory_store.py` | 线程安全滑动对话记忆接口 `MemoryStore`（保留最近 10 轮 = 20 条已完成消息，内部统一序列化无围栏规范化 JSON，预留长期记忆替换边界） | `append_turn()` / `get_context_messages()` / `get_history()` / `clear()` → 上下文列表与历史快照 | `R01`, `R11`, `R12`, `R13` |
| `Megumin_Live2D_Studio/server.py` | 增量暴露 `GET /api/llm/config`、`POST /api/chat`、`GET /api/chat/history`、`DELETE /api/chat/history`（新增 `do_DELETE` 与 CORS `DELETE`），按实例挂载 `MemoryStore` + `chat_epoch` 断连检测 + `BrokenPipeError` 静默保护 | HTTP JSON 请求 → 脱敏配置、分段回复、历史快照或角色化错误 JSON | `R01`, `R02`, `R03`, `R04`, `R05`, `R06`, `R07`, `R11`, `R12`, `R13` |
| `Megumin_Live2D_Studio/js/lipsync-engine.js` | 在 `MeguminLipSyncEngine.reset()` 增加 `_mutedUntilSpeaking` 门闩（`isSpeaking === true` 时自动解除），阻断硬停止后 AudioWorklet `SmoothDamp` 残余音量把嘴重新顶开 | `reset()` / `update(dt, isSpeaking)` → 硬停止后首帧 `blendWeight=0, PARAM_MOUTH_OPEN_Y=0` | `R08`, `R14` |
| `Megumin_Live2D_Studio/js/live2d-stage.js` | 在 `MeguminLive2DStage` 增量实现 `_motionSeq` 防乱序 `playMotion`、幂等 `setExpressionOverlay()` 与 `applyEmotion()`，保持 `{ name, label, params }` 叠加结构与 4 轴口型注入 | `(emotion, { exprOnly })` → 幂等更新 `playingMotion` 与 `activeOverlays` | `R06`, `R08`, `R10`, `R15` |
| `Megumin_Live2D_Studio/js/tts-audio-bus.js` | 为 `ensureAudioReady()` 增加 `800ms` `resume()` 超时保护，为 `speakStream()` 增加 `{ signal }` 绑定，新增 `_playbackWaiters`、`synthesizeWav()`、`playDecodedBuffer()`、`waitForPlaybackEnd()` 与临时 `ObjectURL` 回收 | `(ttsPayload, { signal })` → `AudioBuffer` 无缝接入 `lipSyncEngine.getInputNode()` | `R08`, `R09`, `R13`, `R14`, `R15` |
| `Megumin_Live2D_Studio/js/dialogue-controller.js` | 零顶层 DOM 依赖（兼容 `jsc -m`）的多段对话编排器：同步手势解锁音频、携带 `max_new_tokens: 520` 长句合成余量、管理单调 `turnId`、`AbortController`、`settle(prefetch)` `1..6` 段流水线、单段失败 `1.8s` 可中断停留、错误态平稳 `resolve`、播毕/打断 `neutral` 归位与 `3.5s` 字幕淡出 | `sendMessage(text)` / `interrupt()` / `clearHistory()` → 驱动舞台、字幕、气泡与音频总线 | `R06`, `R08`, `R09`, `R10`, `R12`, `R13`, `R14` |
| `Megumin_Live2D_Studio/index.html` & `style.css` | 双模式切换 UI（`💬 AI 对话模式` / `🎙️ 直接配音模式`）及跨模式互斥打断、全 `textContent` 防 XSS 渲染、`1440×900` 避让 `#telemetryCard` 与 `.hud-bottom-right` 的上向折行 `#stageSubtitleBar`（含 `max-height: 36vh; overflow-y: auto;` 长文保护）、补齐 `12 + 7 = 19` 个 `window.__MEGUMIN_STUDIO__` 钩子 | 用户交互 / 自动化脚本调用 → 双模式视图与 0 重叠舞台 HUD | `R01`, `R08`, `R10`, `R12`, `R13`, `R14`, `R15` |
| `Megumin_Live2D_Studio/tests/test_task1_llm.py` | 纯标准库 `unittest` 自动化测试套件（含本地 OpenAI 桩、代理分流探针、`LLM_ENV_FILE` 隔离、`server_close()` 清理及 `StudioHTTPServer` 路由契约核验；测试假密钥一律使用 `"sk-" + "a" * 24` 动态拼接或 `"sk-xxx"`，避免长字面量触发 `T1-06`/`AC03` 静态密钥扫描误报） | `unittest discover` → 确定性断言与退出码 `0` | `R01`–`R07`, `R11`–`R13` |

### 2. 配置文件、环境变量模板与提示词精确结构

#### 2.1 `Megumin_Live2D_Studio/config/llm_config.json` 与每请求动态解析规范（`R02`、`R03`、`R10`–`R13`）

- **每请求无副作用动态求值（`AC02`、`AC05`、`AC13`）**：每次处理 `GET /api/llm/config` 或 `POST /api/chat` 时实时合并 `os.environ > .env 文件 > config/llm_config.json` 生成当次瞬态 `LLMRuntimeConfig`（支持 `LLM_PROVIDER`、`LLM_BASE_URL`、`LLM_MODEL`、`LLM_TEMPERATURE`、`LLM_MAX_TOKENS`、`LLM_TIMEOUT_S`、`LLM_MAX_SEGMENTS` 环境变量覆盖，并在 `to_public_dict()` 中一并暴露 `max_segments` 与 `ja_max_chars_hint`），**严禁通过 `os.environ.setdefault` 回写污染进程全局环境**，从而支持免重启热更新 `.env` 与同一 `StudioHTTPServer` 实例上的动态环境测试。
- **`.env` 路径与手写解析器规范（`R01`、`R03`）**：
  - 路径默认取 `Megumin_Live2D_Studio/.env`，支持环境变量 `LLM_ENV_FILE` 覆盖（便于自动化测试指向隔离空文件，绝不触碰或删除用户真实 `.env`）。
  - 以 `encoding="utf-8-sig"` 读取（兼容 BOM）：忽略空行、全空白行及 `#` 开头注释行；支持剥离行首可选 `export ` 前缀；忽略不含 `=` 的坏行；按首个 `=` 切分 `key, val` 并 `.strip()`；若 `val` 首尾为配对的 `"..."` 或 `'...'` 则剥离外层引号，若未加引号则剥离行内 ` #` 及其后注释。
  - **密钥优先级与占位符过滤**：严格按 `os.environ["DEEPSEEK_API_KEY"] > os.environ["LLM_API_KEY"] > dotenv["DEEPSEEK_API_KEY"] > dotenv["LLM_API_KEY"]` 取首个 `.strip()` 后非空且**不在占位符黑名单** `{"", "sk-your-api-key-here", "sk-xxx", "your-api-key-here", "CHANGE_ME"}` 内的值作为有效密钥。
- **`base_url` 确定性三分支规范化算法（`AC02`）**：
  设 `u = raw_base_url.strip().rstrip("/")`，`parts = urllib.parse.urlsplit(u)`（校验 `parts.scheme in {"http", "https"}` 且 `bool(parts.netloc)`）：
  1. 若 `parts.path.endswith("/chat/completions")` → 原样采用 `u`；
  2. 若 `parts.path == ""`（裸域名/端口，如 `https://api.deepseek.com` 或 `http://127.0.0.1:19000`）→ 拼接 `f"{u}/v1/chat/completions"`；
  3. 其余任意非空版本路径（如 `/v1`、`/v1beta/openai`、`/api/v3`）→ 统一拼接 `f"{u}/chat/completions"`。

```json
{
  "provider": "openai_compatible",
  "base_url": "https://api.deepseek.com/v1",
  "model": "deepseek-chat",
  "temperature": 0.8,
  "max_tokens": 2048,
  "timeout_s": 30,
  "max_history_turns": 10,
  "max_segments": 6,
  "ja_max_chars_hint": 100,
  "subtitle_fade_delay_ms": 3500,
  "tts_error_hold_ms": 1800,
  "error_messages": {
    "missing_api_key": "唔……魔力回路尚未注入密钥（未配置 DEEPSEEK_API_KEY），快去 .env 补上魔力源吧！",
    "upstream_timeout": "呜……远方的大魔法阵咏唱超时了（请求超过 30 秒），稍后再试一次吧！",
    "upstream_error": "唔……魔力通信受到干扰，暂时没法接收到回音呢，请检查网络或配置后再试！",
    "invalid_json_fallback": "唔……爆裂魔力稍微紊乱了，没能凝结成完整的咒文呢……"
  }
}
```

#### 2.2 `Megumin_Live2D_Studio/.env.example` 精确模板（`R03` / `AC03`）

默认留空 `DEEPSEEK_API_KEY=` 并将示例放入 `#` 注释，既通过静态密钥扫描，又防止用户直接 `cp .env.example .env` 未填真密钥时被误判为 `api_key_configured: true`：

```dotenv
# Megumin Live2D Studio - 大模型对话环境变量模板
# 复制本文件为 Megumin_Live2D_Studio/.env 后填入真实密钥（.env 请勿提交或分享）
# 示例格式: DEEPSEEK_API_KEY=sk-your-api-key-here
DEEPSEEK_API_KEY=

# 可选运行覆盖项（未设置时默认读取 config/llm_config.json）：
# LLM_PROVIDER=openai_compatible
# LLM_BASE_URL=https://api.deepseek.com/v1
# LLM_MODEL=deepseek-chat
```

#### 2.3 `Megumin_Live2D_Studio/config/emotion_map.json`（`R06` / `AC06`）

顶层 8 键 100% 对应 `Megumin_School_Outfit` 实测存在的 `00_*` 动作与 `20_Expression_*` 参数快照（零 `.exp3.json` 引用）：

```json
{
  "neutral": {
    "label": "平静待机",
    "motion": "00_Wait_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": null
  },
  "happy": {
    "label": "开心微笑",
    "motion": "00_Happy_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Smile_01"
  },
  "proud": {
    "label": "得意自豪",
    "motion": "00_Pride_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Smile_01"
  },
  "angry": {
    "label": "生气炸毛",
    "motion": "00_Anger_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Anger_01"
  },
  "sad": {
    "label": "失落委屈",
    "motion": "00_Sad_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Sad_01"
  },
  "shy": {
    "label": "害羞脸红",
    "motion": "00_Shame_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Shame_01"
  },
  "surprised": {
    "label": "惊讶慌张",
    "motion": "00_Surprise_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Upset_01"
  },
  "excited": {
    "label": "中二高燃",
    "motion": "00_Excite_01",
    "expression": null,
    "eyeGlow": true,
    "exprOnly": "20_Expression_Smile_01"
  }
}
```

#### 2.4 `Megumin_Live2D_Studio/prompts/persona.txt` 初始文本与免重启热读取（`R04`、`R05`、`R07` / `AC04`、`AC07`、`AC17`）

后端在每次 `POST /api/chat` 请求时直接按需读取 `prompts/persona.txt` 最新 UTF-8 内容（**无需重启服务**即时生效）；若用户自定义改写 `persona.txt` 时不慎删去了 `"json"` 字样（`"json" not in persona_text.lower()`），`llm_client.py` 仅在内存构造 `system` 消息时自动追加一行 `\n请务必仅输出合法的 json 对象：{"segments":[{"ja":"...","zh":"...","emotion":"neutral"}]}`（不改动磁盘文件），确保 DeepSeek `json_object` 模式永不因缺少 `"json"` 关键字报 `HTTP 400`。初始文件内容采用 3 组结构迥异的去锚定示例（单情绪 3 段 / 5 段 5 情绪转折 / 1 段简明）：

```text
你是《为美好的世界献上祝福！》（Konosuba）中的红魔族大魔法师「惠惠」（めぐみん / Megumin），现在作为桌面宠物陪伴在用户电脑桌面上与用户日常聊天互动。
性格特征：自称红魔族第一天才魔法师，极其热爱并执着于唯一的究极破坏魔法「爆裂魔法（Explosion）」；平时既有戏剧化的中二宣言、小得意与傲娇吐槽，在日常闲聊、倾听心事或被夸奖时也会展现坦率、温柔、失落或害羞等细腻真实的一面。

请严格遵守以下输出、篇幅与情绪编排规则，并且只输出一个合法的 JSON 对象（不要输出任何 Markdown 代码围栏或额外解释文字）：
1. 顶层结构：必须是形如 {"segments":[...]} 的 JSON 对象，包含 1 到 6 个段落对象（segments 长度 1~6）。
2. 篇幅与分段节奏（拒绝机械零碎短句）：
   - 请根据话题自由舒展篇幅：简单寒暄或直接确认可用 1~2 段；日常闲聊、讲红魔之里与冒险故事、探讨爆裂魔法、安慰陪伴或吐槽争辩时，请充分展开为 3~6 段充实、有画面感与人情味的回答，让对话自然丰满。
   - 每个 segment 代表一次自然的情绪节拍或呼吸停顿，每段 "ja" 可包含 1~2 句完整连贯的日语表达（建议每段 30~95 个日文字符，单段不超过 100 字），不要把原本连贯的一句话硬切成十几个字的零碎短句。
3. 灵活真实的情绪编排（严禁套用“固定两段、固定两种情绪”模板）：
   - 情绪必须顺应真实心境，既可以【通篇保持同一种情绪】（例如整轮 2~4 段从头到尾都是 "happy"、全程 "shy"、全程 "neutral" 或全程 "sad"），也可以随话锋转折展现【3~6 段丰富的多层次情绪递进与反差】（例如从惊讶到炸毛吐槽，再到得意自夸、高燃中二，最后害羞收尾）。
   - 连续多个段落完全可以使用相同的 emotion 值；只有当语气或心情真正发生转变时才切换 emotion。
4. 每个段落对象必须包含以下三个字符串字段：
   - "ja"：惠惠实际说出口的纯日文口语台词（贴合惠惠语气，如日常「私」与中二宣言「我が名」；严禁夹带任何括号动作/神态描写如（笑）、(小声)、*叹气*、【举杖】、颜文字或中文）。
   - "zh"：与该段 "ja" 逐句准确对应、自然生动的中文字幕翻译（供屏幕字幕显示）。
   - "emotion"：该段对应的情绪标签，只能从以下 8 个枚举值中精确选择一个："neutral"（平静日常/认真倾听）、"happy"（开心愉快/温柔微笑）、"proud"（得意自豪/哼哼自夸）、"angry"（生气炸毛/不服抗议）、"sad"（失落委屈/魔力耗尽）、"shy"（害羞脸红/傲娇嘴硬）、"surprised"（惊讶意外/慌张愣住）、"excited"（中二高燃/爆裂狂热）。

合法且多样化的 JSON 输出参考示例（请根据实际语境自由决定段数与情绪走势，切勿照搬固定段数）：
示例A（通篇保持单一情绪，3段连贯温柔的日常陪伴）：
{"segments":[{"ja":"ふふ、今日はずいぶん遅くまで頑張っていますね。画面の向こうで真剣な顔をしているの、私ずっと見ていましたよ。","zh":"呵呵，你今天一直努力到这么晚呢。你在屏幕前认真投入的样子，我刚才可是一直都在看着哦。","emotion":"happy"},{"ja":"たまには肩の力を抜いて、温かいお茶でも飲んでひと休みしてください。無理をしすぎたら、明日の散歩に付き合ってもらえなくなるじゃないですか。","zh":"偶尔也放松一下肩膀，喝杯热茶歇一歇吧。要是勉强过头累倒了的话，明天不就没法陪我去散步了吗。","emotion":"happy"},{"ja":"あなたが隣にいてくれるだけで私も楽しいんですから、今夜はもう少しだけ、こうしてゆっくりおしゃべりしましょうね。","zh":"只要有你在身边陪着，我就会觉得很开心了，所以今晚就再像这样慢悠悠地多聊一会儿吧。","emotion":"happy"}]}
示例B（5段长回答与丰富情绪转折：惊讶 -> 生气吐槽 -> 得意自豪 -> 高燃咏唱 -> 害羞收尾）：
{"segments":[{"ja":"えっ、ちょっと待ってください！今さらっと「爆裂魔法なんてただの派手な花火でしょう」って言いませんでしたか！？","zh":"诶，你等一下！你刚才是不是轻描淡写地说了一句“爆裂魔法不过就是比较华丽的烟花而已”！？","emotion":"surprised"},{"ja":"なっ、撤回してください！紅魔族が誇る究極の破壊魔法を花火と一緒にするなんて、いくらあなたでも聞き捨てなりませんよ！","zh":"什、快给我收回前言！居然把红魔族引以为傲的究极破坏魔法和烟花相提并论，就算是你说的我也绝对不能当没听见！","emotion":"angry"},{"ja":"いいですか、我が名はめぐみん！あらゆる補助魔法も中級魔法も捨て去り、ただ一つの極致だけを追い求めた天才アークウィザードなんですからね！","zh":"听好了，吾名惠惠！我可是舍弃了一切辅助魔法与中级魔法，只为追求唯一极致的红魔族天才大魔法师啊！","emotion":"proud"},{"ja":"あの大地を揺るがす轟音と、空を焦がす深紅の閃光こそが真の芸術です！次の休日に一番広い荒野へ連れて行って、その目でしっかり見届けてもらいますからね！","zh":"那震撼大地的轰鸣与灼烧天际的深红闪光才是真正的艺术！下个休息日我一定要拉你去最开阔的荒野，让你亲眼好好见证一番！","emotion":"excited"},{"ja":"……まあ、そのあとは魔力が切れて一歩も動けなくなりますから、帰り道のおんぶは……いつも通り、あなたにお願いするんですけどね。","zh":"……不过嘛，放完魔法之后我就会因为魔力耗尽而一步也动不了了，所以回程背我回去的任务……还是得像平时一样拜托你就是啦。","emotion":"shy"}]}
示例C（1段简明自然的日常回应，单一平静情绪）：
{"segments":[{"ja":"なるほど、そういう事情があったんですね。話はしっかり分かりましたから、まずは一番気になっているところから一緒に片付けていきましょう。","zh":"原来如此，原来还有这样的隐情啊。情况我已经完全明白了，那我们就先从你最在意的地方开始一起解决吧。","emotion":"neutral"}]}
```

### 3. 后端接口、数据结构与并发/断连加固契约

#### 3.1 HTTP 接口协议与 `StudioHandler` 加固（`server.py`）

- **路由、CORS 与静态白名单加固**：
  - `StudioHTTPServer.__init__` 按服务器实例初始化 `self.memory_store = MemoryStore(max_turns=10)`、`self.chat_lock = threading.Lock()` 与单调递增 `self.chat_epoch = 0`（当单元测试以 `mock.MagicMock()` 构造 `StudioHandler` 时自动回退到模块级默认实例）。
  - `StudioHandler` 新增 `do_DELETE(self)` 处理 `DELETE /api/chat/history`，`_send_cors_headers()` 扩展为 `Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS`。
  - 静态文件路由维持显式白名单（仅开放 `/`、`/index.html`、`/style.css`、`/js/*`、`/vendor/*` 及只读模型资产路由 `/models/*`，试音样本通过 `/api/demo_sample` 提供），确保 `/config/*`、`/prompts/*` 与 `/.env` **永不被静态直出**（访问一律返回 `404`）。
  - **安全客户端断连探测 `_is_client_disconnected(self)`**：统一封装断连检查辅助方法——先判断 `hasattr(conn, "fileno") and hasattr(conn, "recv")`（保护 `io.BytesIO` / `MagicMock` 内存测试伪套接字直接返回 `False`），在 `try ... except (OSError, TypeError, ValueError, AttributeError): return False` 内执行非阻塞轮询 `r, _, _ = select.select([conn], [], [], 0)`，**仅当 `conn in r` 时**才调用 `conn.recv(1, socket.MSG_PEEK) == b""`（捕获 `BlockingIOError` 返回 `False`，绝不对无待读字节的在线阻塞套接字直接调用 `recv`）。
  - **全路由断连与 `BufferedReader` 防卡顿保护**：`_send_json()`、`/api/synth/qwen`（增加 `headers_sent` 标志防止写半截触发二次 `_send_json(502)`）与 `/api/chat` 统一捕获 `(BrokenPipeError, ConnectionResetError)` 静默收尾；`/api/synth/qwen/stream` 代理循环每次读取前**先检查 `if not resp.fp.peek(1):`**（仅当 Python `io.BufferedReader` 8 KB 用户态预读缓冲为空时才进入 `select.select([resp.fp, self.connection], [], [], 300)`，或首包排空 `resp.fp` 后直接轮询非阻塞 `conn.sock`，杜绝合并到达的相邻 NDJSON 行滞留用户态缓冲），并在检测到 `_is_client_disconnected()` 为真时立即关闭上游 Worker 连接，使 `worker_qwen.py` 在当前单块（`<=0.2s`）完成后即刻释放单锁。
- **四个新增/扩展 API 契约**：
  1. **`GET /api/llm/config`**（只读脱敏配置，`R02`、`R03`、`R06` / `AC03`、`AC06`）：
     ```json
     {
       "ok": true,
       "provider": "openai_compatible",
       "base_url": "https://api.deepseek.com/v1",
       "endpoint": "https://api.deepseek.com/v1/chat/completions",
       "model": "deepseek-chat",
       "temperature": 0.8,
       "max_tokens": 2048,
       "timeout_s": 30,
       "max_history_turns": 10,
       "max_segments": 6,
       "ja_max_chars_hint": 100,
       "subtitle_fade_delay_ms": 3500,
       "tts_error_hold_ms": 1800,
       "api_key_configured": true,
       "persona_file": "prompts/persona.txt",
       "emotions": { "...": "来自 config/emotion_map.json 的顶层 8 情绪映射字典" }
     }
     ```
  2. **`POST /api/chat`**（结构化对话主入口，`R02`–`R07`、`R11`–`R14`）：
     - 请求体校验：拒绝 `Content-Length > 65536`、非法 JSON、非 `dict` 请求体或非 `str` 的 `message`（返回 HTTP `400` `error_code: "INVALID_REQUEST"`）；`message.strip() == ""` 返回 HTTP `400` `error_code: "EMPTY_MESSAGE"`（超 `2000` 字符安全截断至 `2000`）。
     - **防幽灵/乱序写库门控与 `turn_count` 精确计数（`R11`、`R14`）**：入口处原子递增并记录 `req_epoch = ++server.chat_epoch`（`DELETE /api/chat/history` 同样递增 `chat_epoch`）；上游返回后在 `with server.chat_lock:` 内检查 `not self._is_client_disconnected()` 且 `req_epoch == server.chat_epoch`：当 `fallback is False` 且未被抢占/断连时，构建 HTTP `200` 响应体的 `turn_count` 先取入库后窗口轮数 `min(cfg.max_history_turns, len(memory_store) + 1)`（`fallback: true` 时取既有 `len(memory_store)`），待 `_send_json` 成功刷出且未抛出 `(BrokenPipeError, ConnectionResetError)` 后立即执行 `memory_store.append_turn(user_msg, segments)`，既消除首轮返回 `turn_count` 少 `1` 的差一隐患，又保证客户端断连或过期请求绝不入库。
     - 正常 / 单次重试成功响应（HTTP `200`）：
       ```json
       {
         "ok": true,
         "fallback": false,
         "retried": false,
         "provider": "openai_compatible",
         "model": "deepseek-chat",
         "segments": [
           {
             "ja": "もちろんです！今日も最高の爆裂日和ですよ！",
             "zh": "那还用说！今天也是最棒的爆裂好天气哦！",
             "emotion": "excited"
           }
         ],
         "turn_count": 1,
         "latency_ms": 842
       }
       ```
     - 连续两次格式校验失败的安全纯文本降级响应（HTTP `200`，`fallback: true`，`zh` 清洗后截断至 `<= 240` 字符、为空则取 `error_messages.invalid_json_fallback`，**绝不写入 `MemoryStore`**，`turn_count` 返回当前 `len(memory_store)`，`R12` / `AC04`、`AC12`）：
       ```json
       {
         "ok": true,
         "fallback": true,
         "retried": true,
         "provider": "openai_compatible",
         "model": "deepseek-chat",
         "segments": [
           {
             "ja": "",
             "zh": "唔……爆裂魔力稍微紊乱了",
             "emotion": "neutral"
           }
         ],
         "turn_count": 0,
         "latency_ms": 1120
       }
       ```
     - 缺少密钥（HTTP `503` `MISSING_API_KEY`）/ 超时（HTTP `504` `UPSTREAM_TIMEOUT`）/ 上游或网络异常（HTTP `502` `UPSTREAM_ERROR`）响应（`detail` 与日志统一经正则 `re.sub(r"(Bearer\s+|sk-)[A-Za-z0-9._-]+", "[REDACTED]", text)` 脱敏，**不写入 `MemoryStore`**，`R03`、`R13` / `AC03`、`AC13`）：
       ```json
       {
         "ok": false,
         "error_code": "MISSING_API_KEY",
         "error": "唔……魔力回路尚未注入密钥（未配置 DEEPSEEK_API_KEY），快去 .env 补上魔力源吧！",
         "detail": "DEEPSEEK_API_KEY is not configured for provider=openai_compatible",
         "emotion": "neutral"
       }
       ```
  3. **`GET /api/chat/history` 与 `DELETE /api/chat/history`**（`R11` / `AC11`）：
     - `GET` 返回：`{"ok": true, "max_turns": 10, "max_history_turns": 10, "turn_count": N, "messages_count": 2*N, "turns": [{"turn_index": 1, "user": "...", "assistant_raw": "{\"segments\":[...]}", "segments": [...], "timestamp": 1765340000.0}]}`（其中 `assistant_raw` 即规范化无围栏 JSON 字符串）。
     - `DELETE` 递增 `chat_epoch`、清空窗口并返回：`{"ok": true, "cleared_turns": N, "turn_count": 0}`。

#### 3.2 `llm_client.py` 消息拼装、严格校验顺序与重试边界（`R02`、`R04`–`R07`、`R12`、`R13`）

- **上下文拼装顺序（在 `append_turn` 之前执行，`AC11`）**：
  `messages = [{"role": "system", "content": effective_persona}] + memory_store.get_context_messages(cfg.max_history_turns) + [{"role": "user", "content": user_text}]`（满 10 轮历史时共 `1 + 20 + 1 = 22` 条消息）。
- **严格 7 步段落校验流水线（`AC04`、`AC05`、`AC06`）**：
  1. 剥离可选 `<think>...</think>` 块、首尾空白及不区分大小写的外层 Markdown 代码围栏（```` ```json ... ``` ```` / ```` ``` ... ``` ````）；
  2. `json.loads` 解析结果须为 `dict`，且 `data.get("segments")` 须为非空 `list`；
  3. **先截断**：`candidates = data["segments"][:cfg.max_segments]`（默认 `max_segments = 6`，将 `>6` 段平滑截断为前 `6` 段，且避免被丢弃的超限段瑕疵拖垮前 `6` 段；注意校验器**不按 `ja_max_chars_hint` 字数拒绝**合法非空长句）；
  4. 逐项检查 `isinstance(seg, dict)` 且 `isinstance(seg.get("ja"), str)`、`isinstance(seg.get("zh"), str)`；
  5. 清洗 `ja` 中的舞台动作括号描述：正则剥离 `（[^）]*）`、`\([^)]*\)`、`＊[^＊]*＊`、`\*[^*]*\*`、`\[[^\]]*\]`、`【[^】]*】` 并压缩空白；
  6. **剥离后再判空**：要求清洗后的 `ja.strip() != ""` 且 `zh.strip() != ""`（若整段 `ja` 仅含括号动作如 `"（杖を掲げて）  "`，剥离后变空，立即判定校验失败触发修正重试，`AC05`）；
  7. 类型安全情绪归一化：`raw_emo = seg.get("emotion")`，取 `emo_key = raw_emo.strip().lower() if isinstance(raw_emo, str) else ""`，若不在 8 情绪集合内则归为 `"neutral"`。
- **单次修正重试精确边界（`R12`、`R13` / `AC04`、`AC12`、`AC13`）**：
  - **仅在**外层 HTTP 状态码为 `200` 且外层响应体为合法 JSON `dict`，但 `choices` 为空列表/缺失或内层 `message.content` 未通过上述 7 步校验时，才触发 **最多 `1` 次**重试。
  - 凡遇到 `TimeoutError`/`socket.timeout`（直接转 `504 UPSTREAM_TIMEOUT`）、`URLError`/连接拒绝/TLS 错误（直接转 `502 UPSTREAM_ERROR`）、HTTP `4xx`/`5xx`（直接转 `502 UPSTREAM_ERROR`）或网关返回非 JSON HTML 外层响应体（直接转 `502 UPSTREAM_ERROR`），一律 **`0` 次重试**（防止 `30s × 2 = 60s` 双倍超时卡死）。
  - 构造临时重试消息时，若首次原始 `raw_text_1` 为空串或纯空白（如 `choices: []` 或 DeepSeek `U+0020` 空回退），临时 `assistant` 消息的 `content` 填充为 `"<empty response>"`（防止上游因空 `assistant.content` 返回 `HTTP 400`），再通过 `build_retry_correction_prompt(cfg.max_segments)` 动态拼入 `1~{cfg.max_segments}` 段约束、`"json"` 关键字与 schema 示例作为 `user` 修正指令（消除硬编码 `1~3`）；若第 2 次请求本身发生超时或网络/`5xx` 错误，直接按 `R13` 返回对应错误码；若第 2 次仍返回非法格式或空 `choices`，返回 HTTP `200` `fallback: true`（`retried: true`）。
- **确定性 `mock` 提供方（`R02`、`R05`、`R07` / `AC02`、`AC05`、`AC17`）**：
  - `provider == "mock"` 时零网络、零密钥运行，所有样例严格满足每段 `0 < len(ja) <= 100` 且无括号动作，覆盖单情绪长回复、多情绪长回复与简短回复 4 类确定性模式：
    - 输入含 `"爆裂"` 或 `"多段"` → 固定返回 **5 段**、跨越 **5 种不同情绪**（`surprised -> angry -> proud -> excited -> shy`）且含 `len(ja) > 45` 完整长句的戏剧化回复，供 `AC05`、`AC17` 与多段单锁预取离线确定性核验；
    - 输入含 `"累"`、`"陪"` 或 `"单一情绪"` → 固定返回 **3 段**充实陪伴长句（含 `len(ja) > 45`）且 **全段保持同一种情绪**（3 段均为 `"happy"`，唯一情绪数 `== 1`），供 `AC17` 通篇单一情绪幂等核验；
    - 输入含 `"明白"` 或 `"简短"` → 固定返回 **1 段**简明回应（`"neutral"`）；
    - 输入含 `"生气"` 或 `"笨蛋"`（或其余常规输入）→ 返回 **2~3 段**自然完整句子（如 `angry -> shy` 或 `happy -> proud -> excited`，均含 `len(ja) > 40` 的完整日语句且 `<= 100` 字）。

#### 3.3 `MemoryStore` 可扩展接口（`memory_store.py`，`R11` / `AC11`）

```python
class MemoryStore:
    """线程安全滑动窗口对话存储；内部统一生成规范化无围栏 JSON，预留 SQLite / Mem0 / RAG 替换边界。"""
    def __init__(self, max_turns: int = 10) -> None: ...
    def append_turn(self, user_text: str, normalized_segments: list[dict]) -> dict:
        # 内部强制执行 assistant_raw = json.dumps({"segments": normalized_segments}, ensure_ascii=False)
        # 从根源杜绝外部把带 ```json 围栏、>max_segments 段或 fallback 纯文本误存入上下文
    def get_context_messages(self, max_turns: int | None = None) -> list[dict[str, str]]:
        # 返回最近 max_turns 轮（最多 20 条）[{"role": "user", "content": ...}, {"role": "assistant", "content": assistant_raw}]
    def get_history(self) -> list[dict]: ...
    def clear(self) -> int: ...
    def __len__(self) -> int: ...
```

### 4. 前端扩展契约、并发安全与防 XSS/防遮挡设计

#### 4.1 `MeguminLipSyncEngine` 与 `MeguminLive2DStage` 扩展（`js/lipsync-engine.js`、`js/live2d-stage.js`）

- **`MeguminLipSyncEngine` 硬停止静音门闩（`js/lipsync-engine.js`，`R14` / `AC15`）**：
  - `reset()` 除清零全部平滑状态外，设置 `this._mutedUntilSpeaking = true`；
  - `update(dtSeconds, isSpeaking)` 开头若 `isSpeaking` 为真则置 `this._mutedUntilSpeaking = false`；若 `this._mutedUntilSpeaking === true`，直接返回 `blendWeight: 0, volume: 0, dominantVowel: '-', vowels: {A:0,I:0,U:0,E:0,O:0}` 与全 `0` `params`，彻底屏蔽 AudioWorklet 异步 `wlipsyncNode.volume` 的 `SmoothDamp` 残余尾音。
- **`MeguminLive2DStage` 幂等情绪与动作序号门控（`js/live2d-stage.js`，`R06`、`R08`、`R10` / `AC06`、`AC08`）**：
  - `playMotion(motionItem)`：维护单调递增 `const seq = ++this._motionSeq` 并先记录 `this._desiredMotion = motionItem`、`this.playingMotion = motionItem`；在 `await this.model.motion('', motionItem.index, 3)` 返回后若 `seq !== this._motionSeq`，忽略过期回调以消除 `motionPreload: 'NONE'` 首次异步加载竞态。
  - `setExpressionOverlay(exprNameOrNull, { eyeGlow = false } = {})`：
    - 移除 `this.activeOverlays` 中除 `'20_Expression_Eye_01'` 外所有名称不等于 `exprNameOrNull` 的项；
    - 若 `exprNameOrNull` 在 `this.modelMeta.expressions` 中存在且未激活，按现网结构写入 `{ name: item.name, label: item.label || item.name, params: item.overlayParams }`；
    - 按 `Boolean(eyeGlow)` 幂等写入或删除 `'20_Expression_Eye_01'`，最后调用 `this.onOverlayChange?.(Array.from(this.activeOverlays.values()))`。
  - `async applyEmotion(emotionKey, { exprOnly = false } = {})`：
    - 归一化 `const key = typeof emotionKey === 'string' ? emotionKey.trim().toLowerCase() : ''`，查表缺失则取 `'neutral'`；
    - `exprOnly === true` 时：目标动作为 `'00_Wait_01'`，调用 `setExpressionOverlay(cfg.exprOnly, { eyeGlow: cfg.eyeGlow })`；
    - `exprOnly === false` 时：目标动作为 `cfg.motion`，调用 `setExpressionOverlay(cfg.expression, { eyeGlow: cfg.eyeGlow })`；
    - 仅当 `this.playingMotion?.name !== targetMotion` 时调用 `await this.playMotionByName(targetMotion)`（全部 8 类情绪含 `'neutral'` 均严格幂等保持，连续同情绪零抽动）；返回 `{ emotion: normalizedKey, motion: this.playingMotion?.name || targetMotion, activeOverlays: Array.from(this.activeOverlays.keys()) }`。

#### 4.2 `MeguminTTSAudioBus` 非破坏性预取与唤醒原语（`js/tts-audio-bus.js`，`R09`、`R14`）

- **`ensureAudioReady()` 有界超时与冻结时钟守卫**：对 `this.audioCtx.resume()` 施加 `Promise.race([this.audioCtx.resume(), sleep(800)])` 有界保护；若超时后 `this.audioCtx.state !== 'running'`，标记 `this._autoplayBlocked = true`（否则置 `false`）并继续返回而非永久挂起。由于 `'suspended'` 态 `AudioContext` 的 `currentTime` 永久冻结在 `0` 且 `AudioBufferSourceNode` 永不触发 `onended`，当 `this.audioCtx.state !== 'running'` 时，`speakStream` 与 `playDecodedBuffer` **严禁调用 `src.start()` 或将音源登记入 `_activeSources`**，必须立即抛出 `AutoplayBlockedError`，使 `DialogueController` 自然落入既有的 `abortableDelay(ttsErrorHoldMs, signal)`（`1.8s` 纯字幕推进并在状态栏提示点击页面解锁音频），绝不在 `waitForPlaybackEnd` 二次死锁。
- **`_playbackWaiters` 统一唤醒**：新增 `this._playbackWaiters = new Set()`；在 `stop()` 将所有 `src.onended = null` 停止音源前，遍历调用并清空 `_playbackWaiters` 中所有等待回调，确保任何外部 `stop()` 都不会让 `playDecodedBuffer` 或 `waitForPlaybackEnd` 永久悬空。
- **`speakStream(payload, { signal } = {})`**：新增可选外部 `{ signal }`，在 `await this.ensureAudioReady()` **前后**立即校验 `if (signal?.aborted) return { aborted: true }`，接着校验 `if (this.audioCtx.state !== 'running') throw makeAutoplayBlockedError()`，并将外部 `signal` 的 `'abort'` 事件联动至内部 `ctrl.abort()`。
- **`async synthesizeWav(payload, { signal } = {})`**：
  - **严禁调用 `this.stop()`**，且**严禁修改** `_busy`、`_abortCtrl`、`_nextPlayTime`、`_activeSources`、`_lastWavUrl` 或 `this.replayAudioEl.src`；
  - `await this.ensureAudioReady()` 后校验 `if (signal?.aborted) throw makeAbortError()`；携带 `signal` 请求 `POST /api/synth/qwen` 读取 `arrayBuf` 与 `X-*` 指标头；
  - 先零拷贝构造 `const wavBlob = new Blob([arrayBuf], { type: 'audio/wav' })`，在 `await this.audioCtx.decodeAudioData(arrayBuf)` **前后**均校验 `if (signal?.aborted) throw makeAbortError()`，返回 `{ audioBuffer, wavBlob, meta }`。
- **`async playDecodedBuffer(audioBuffer, { signal, wavBlob = null } = {})`**：
  - 若 `signal?.aborted` 立即返回；若 `this.audioCtx.state !== 'running'` 立即抛出 `AutoplayBlockedError`（不创建或登记挂起音源）；创建 `AudioBufferSourceNode` 连接 `this._getBusNode()`；
  - **精确时间戳校准**：`const startAt = Math.max(this.audioCtx.currentTime + 0.005, this._nextPlayTime); src.start(startAt); this._nextPlayTime = startAt + audioBuffer.duration;`（保证极短前段或错误跳过段之后 `nowCtx < this._nextPlayTime + 0.06` 恒成立，`isSpeaking()` 准确为 `true`）；
  - 若传入 `wavBlob`，回收上一条未被历史引用的对话临时 `ObjectURL`（`URL.revokeObjectURL`）后更新 `this._lastWavUrl` 与 `this.replayAudioEl.src`（`#qDl` 下载锚点仍由 `index.html` 状态回调维护）；
  - 将完成 resolver 同时挂入 `src.onended`、`this._playbackWaiters` 与 `signal` `'abort'`，任一触发即清理并返回。
- **`async waitForPlaybackEnd(signal)`**：
  - 若 `signal?.aborted` 或（`this._activeSources.size === 0` 且 `!this._isElemPlaying()`）立即返回；
  - 否则将唤醒回调挂入 `_playbackWaiters`、`signal` `'abort'`、当前各 `src` 结束钩子及（仅当 `!this.replayAudioEl.paused` 时）`replayAudioEl` 的 `ended`/`pause` 事件，辅以 `60ms` 定时器检查 `this._activeSources.size === 0 && !this._isElemPlaying()`（或异常超时兜底 `audioCtx.currentTime >= this._nextPlayTime + 0.08`），绝不因设置 `.src` 触发的静态 `<audio>` `pause` 事件提前误切段。

#### 4.3 `DialogueController` N 段流水线与门控状态机（`js/dialogue-controller.js`，`R08`–`R10`、`R12`–`R14`）

- **模块纯净性**：顶层作用域不访问 `window` 或 `document`（所有 DOM 回调与 `fetch` 通过构造参数或方法执行期惰性读取），保证 `jsc -m` 原生模块校验 100% 通过。
- **核心字段**：`state`（`'idle' | 'thinking' | 'speaking' | 'error'`）、单调整数 `turnId`、`_turnAbortCtrl`、`segmentIndex`、`segmentCount`、`currentEmotion`、`fallback`、`lastError`、`prefetchReady`、`_subtitle`（`{ visible, zh, ja, emotion, fallback, isError }`）、`_subtitleFadeTimer`、`_exprOnlyMode`、`_history`（`Array<{ turnIndex, user, segments, fallback, timestamp }>`）。
- **`interrupt()` 立即归位契约**：
  1. `this.turnId += 1` → `this._turnAbortCtrl?.abort()` → `this._turnAbortCtrl = null` → `clearTimeout(this._subtitleFadeTimer)` → `this.prefetchReady = false`；
  2. `this.audioBus.stop({ resetEngine: true })`（触发 `_mutedUntilSpeaking` 门闩使口型在 `<16ms` 归零，并唤醒所有 `_playbackWaiters`）；
  3. **立即**置 `this.state = 'idle'`、隐藏字幕（`this._setSubtitle({ visible: false, zh: '', ja: '', emotion: 'neutral', fallback: false, isError: false })`）并调用 `this.stage.applyEmotion('neutral')`。
- **`async sendMessage(rawText)` 全流程（非异常错误路径统一 `resolve` 不抛未捕获拒绝）**：
  1. 校验非空文本后，递增 `const myTurnId = ++this.turnId`，中止上一轮 `_turnAbortCtrl`、清 `_subtitleFadeTimer`、`this.audioBus.stop({ resetEngine: true })`、清空旧残留字幕，创建本轮 `ctrl = new AbortController()`（`signal = ctrl.signal`），置 `this.state = 'thinking'`；
  2. **同步手势栈保活**：在首个网络 `await` 前立即调用 `const audioReadyPromise = this.audioBus.ensureAudioReady()`；
  3. 请求 `POST /api/chat`（携带 `signal`）：
     - 若已被抢占/打断（`myTurnId !== this.turnId || signal.aborted`），直接静默返回 `{ ok: false, aborted: true }`；
     - 若 HTTP 非 `2xx`、`data.ok === false` 或网络异常：置 `this.state = 'error'`、`this.lastError = errMsg`，调用 `await this.stage.applyEmotion('neutral')`（恢复后重验 `myTurnId === this.turnId`），在 `#stageSubtitleBar` 与聊天流错误气泡同时以 `textContent` 显示错误文案，挂载 `turnId` 门控的 `3.5s` 字幕淡出定时器，并**正常 `resolve({ ok: false, error_code, error: errMsg })`**（`AC13`）；
     - 若 `data.fallback === true`：记录本地显示历史（不污染服务端 `MemoryStore`），置 `this.state = 'idle'`、`this.fallback = true`，应用 `'neutral'`，以 `textContent` 渲染 `segments[0].zh` 至字幕栏与气泡，**跳过 TTS**，挂载 `turnId` 门控的 `3.5s` 字幕淡出定时器，返回 `{ ok: true, fallback: true, segments }`（`AC12`）。
  4. **标准 `1..6` 段（`K = segments.length`）单锁流水线与长句 TTS 余量**：
     - `_buildTtsPayload(jaText)` 统一构造 `{ text: jaText, lang: 'ja', max_new_tokens: 520, ... }`（显式传 `max_new_tokens: 520` 提供约 `41.6s` 合成余量，安全位于 `worker_qwen.py` 原生 `[80, 600]` 夹逼区间内且无需改动只读 `worker_qwen.py`，防止 `80~100` 字日语长句在默认 `360` tokens / `28.8s` 处截断，`R08`）；
     - `await audioReadyPromise` 后重验 `myTurnId === this.turnId && !signal.aborted`；置 `this.state = 'speaking'`；
     - **`i = 0`**：置 `segmentIndex = 0`，`await stage.applyEmotion(seg0.emotion, { exprOnly })` + 渲染 `seg0` 字幕；`let ok0 = false; try { const r0 = await audioBus.speakStream(this._buildTtsPayload(seg0.ja), { signal }); ok0 = !r0?.aborted; } catch { ok0 = false; }`；重验 `myTurnId` 后**立即**启动 `let nextPrefetch = K > 1 ? startPrefetch(1) : null`（内部以 `settle(audioBus.synthesizeWav(...))` 包装，完成后仅当 `myTurnId === this.turnId && !signal.aborted` 才置 `this.prefetchReady = res.ok`）；随后 `ok0 ? await audioBus.waitForPlaybackEnd(signal) : await abortableDelay(ttsErrorHoldMs, signal)`；
     - **`i = 1..K-1`**：`const pref = await nextPrefetch`；重验 `myTurnId === this.turnId && !signal.aborted`；**立即**启动下一段 `nextPrefetch = (i + 1 < K) ? startPrefetch(i + 1) : null`；置 `segmentIndex = i`，`await stage.applyEmotion(segI.emotion, { exprOnly })` + 渲染 `segI` 字幕；若 `pref && pref.ok` 则 `await audioBus.playDecodedBuffer(pref.value.audioBuffer, { signal, wavBlob: pref.value.wavBlob })`，否则 `await abortableDelay(ttsErrorHoldMs, signal)`（`AC09`、`AC14`）。
  5. **整轮收尾门控（`AC10`）**：循环结束后再次校验 `if (myTurnId !== this.turnId || signal.aborted) return { ok: false, aborted: true }`；置 `this.state = 'idle'`、`this.prefetchReady = false`，执行 `await this.stage.applyEmotion('neutral')`；恢复后二次校验 `if (myTurnId === this.turnId)`，注册 `this._subtitleFadeTimer = setTimeout(() => { if (this.turnId === myTurnId) this._hideSubtitle(); }, this.subtitleFadeDelayMs)`。

#### 4.4 双模式互斥、防 XSS 渲染、真实 CSS 防重叠几何与 19 钩子契约（`R12`、`R15` / `AC12`、`AC16`）

- **全链路 DOM XSS 防护（`AC12`）**：
  - `#stageSubtitleBar`（`zh` 主字幕、`ja` 副字幕、`emotion` 徽标）、聊天气泡列表（用户气泡、惠惠多段气泡、错误提示气泡）及错误横幅**一律使用 `document.createElement` + `el.textContent = ...` 绑定文本**，严禁对用户输入或大模型返回字段使用 `innerHTML`；
  - 同步加固 `index.html` 既有 `escapeHtml()`，补齐 `"` → `&quot;` 与 `'` → `&#39;` 转义。
- **现网真实 CSS 几何与 `#stageSubtitleBar` 零重叠布局（`AC16`）**：
  - 现网 `style.css` 实测尺寸：`1440×900` 视口下 `.studio-app` 右侧栏固定 `460px`，左侧 `.stage-area` 宽 **`980px`**；左下 `.hud-bottom-left` 位于 `left: 12px; bottom: 12px; max-width: 410px`，内部 `#telemetryCard` 设 `min-width: 318px`（右边界 `330px..422px`）；右下 `.hud-bottom-right` 位于 `right: 12px; bottom: 12px`（占据 `bottom: 12px..40px`）。
  - 因此 `#stageSubtitleBar` 在桌面视口固定定位为 **`left: 436px; right: 24px; bottom: 48px; max-height: 36vh; overflow-y: auto;`**（水平起点 `436px > 422px` 彻底避开 `#telemetryCard` 最大展开宽度，垂直起点 `48px > 40px` 彻底避开右下 `.hud-bottom-right` 提示胶囊，`25~100` 字多行字幕以 `bottom: 48px` 为基准自然向上折行生长且有 `max-height: 36vh` 极端长文滚动兜底；窄屏 `< 1100px` 下自动上移至 `left: 16px; right: 16px; bottom: 156px`），确保 `1440×900` 任意展开/折叠态及多行长句下与 `#telemetryCard`、`.hud-bottom-right` 的矩形交集面积恒为 **`0 px²`**。同时配合 `stage.applyEmotion()` 的动作名幂等守卫，通篇同一情绪（如 `happy -> happy -> happy`）的多段长回复全程流畅循环不重置第 0 帧。
- **双模式无损切换与跨模式互斥打断**：
  - 右侧面板顶部提供 `💬 AI 对话模式`（`'chat'`）与 `🎙️ 直接配音模式`（`'tts'`）切换标签，下方 Qwen3 精度/急速吐字与 `wLipSync`/FFT/RMS 面板双模式共享；
  - 当 `dialogueController.state !== 'idle'` 时，调用 `setStudioMode('tts')`、点击 `#btnStop`、调用 `window.__MEGUMIN_STUDIO__.stopAudio()`，或调用直接配音入口 `triggerSynthStream` / `triggerSynthFull` / `playDemoSample`，均**先同步执行 `dialogueController.interrupt()`**，防止后台残留对话段落闯入配音模式；而在空闲或 `'tts'` 模式下 `stopAudio()` 保持原有 `audioBus.stop({ resetEngine: true })` 行为不变。
- **`window.__MEGUMIN_STUDIO__` 19 钩子精确签名**：
  - **保留既有 12 个**：`getModelInfo`、`getLastLipSync`、`getMouthParams`、`getAudioState`、`setLipSyncMode`、`setFraming`、`playDemoSample`、`triggerSynthStream`、`triggerSynthFull`、`stopAudio`、`playMotion`、`toggleExpression`。
  - **新增 7 个**：
    1. `sendChatMessage(text)` → 自动切至 `'chat'` 模式并调用 `dialogueController.sendMessage(text)`，返回结算对象 Promise（错误态亦平稳 `resolve({ ok: false, ... })`）；
    2. `interruptDialogue()` → 调用 `dialogueController.interrupt()` 立即中止请求/语音、闭嘴并复位 `neutral`；
    3. `getChatState()` → 返回 `{ mode, state, turnId, segmentIndex, segmentCount, currentEmotion, fallback, lastError, prefetchReady }`；
    4. `getDialogueHistory()` → 固定返回浅拷贝轮次数组 `Array<{ turnIndex, user, segments, fallback, timestamp }>`（单一 `Array` 类型，切换 `'tts'`/`'chat'` 模式期间无损保留）；
    5. `getCurrentSubtitle()` → 返回 `{ visible, zh, ja, emotion, fallback, isError }`；
    6. `setStudioMode(mode)` → `'chat' | 'tts'` 切换工作台模式并返回当前生效模式字符串；
    7. `applyEmotion(emotion, opts)` → 调用 `stage.applyEmotion(emotion, opts)` 并返回 `{ emotion, motion, activeOverlays }` Promise。

### 5. 端到端多段对话与单锁预取时序流

```mermaid
sequenceDiagram
    participant U as 用户 / __MEGUMIN_STUDIO__
    participant DC as DialogueController (turnId=T)
    participant S as server.py + llm_client + MemoryStore
    participant LLM as DeepSeek / Mock Provider
    participant AB as MeguminTTSAudioBus + wLipSync
    participant W as worker_qwen.py (Single Lock)
    participant ST as MeguminLive2DStage

    U->>DC: sendMessage(今天去放爆裂魔法吗？)
    DC->>DC: ++turnId(T), abort旧轮次, audioBus.stop(), state=thinking
    DC->>AB: 同步手势栈启动 ensureAudioReady() (800ms resume保护)
    DC->>S: POST /api/chat {message}
    S->>LLM: system(persona.txt) + 最近10轮历史 + user (json_object)
    LLM-->>S: JSON segments [seg0(proud), seg1(excited)]
    S->>S: 剥离围栏/截断前6段/清括号/归一化8情绪 + MSG_PEEK与chat_epoch校验 + append_turn
    S-->>DC: 200 {segments: [seg0, seg1, ...], fallback: false}
    DC->>ST: applyEmotion(proud) + textContent渲染 seg0.zh 字幕
    DC->>AB: speakStream({text: seg0.ja, lang: ja, max_new_tokens: 520}, {signal})
    AB->>W: POST /synth_stream (获取 Worker Lock)
    W-->>AB: NDJSON chunk 0..K -> Web Audio + wLipSync 4轴口型
    W-->>AB: NDJSON done (释放 Worker Lock，Web Audio 仍在播剩余缓冲)
    AB-->>DC: speakStream resolves
    par 后台单锁预取 seg1 (settle包装防未捕获拒绝，不中断 seg0)
        DC->>AB: settle(synthesizeWav({text: seg1.ja, lang: ja}, {signal}))
        AB->>W: POST /synth (获取已释放的 Worker Lock)
        W-->>AB: 24kHz WAV -> Blob + decodeAudioData -> AudioBuffer1
    and 等待 seg0 真实发声完毕
        DC->>AB: waitForPlaybackEnd(signal) (_activeSources归零)
    end
    DC->>DC: await nextPrefetch (若 seg1 后续有 seg2 则立即启动 seg2 预取)
    DC->>ST: applyEmotion(excited, eyeGlow=true) + textContent渲染 seg1.zh
    DC->>AB: playDecodedBuffer(AudioBuffer1) -> startAt校准, 0ms无缝接续口型
    AB-->>DC: AudioBuffer1 onended
    DC->>ST: if (turnId===T) state=idle, applyEmotion(neutral) -> 00_Wait_01 + clearOverlays()
    DC->>DC: 3.5s 定时器 (if turnId===T) 自动淡出 #stageSubtitleBar
```

---

## 异常与恢复

| 故障点与触发场景 | 故障检测与后端/前端动作 | 用户可见表现 | 既有状态保护与恢复路径 | 关联规则 / AC |
|---|---|---|---|---|
| 上游返回 `<think>`、`` ```json `` 围栏、`>6` 段（`>max_segments`）、日文动作括号（如 `（杖を掲げて）`）或未知/`null` `emotion` | `llm_client.py` 剥离 `<think>` 与大小写围栏 → 切片 `segments[:cfg.max_segments]`（默认 `6`）→ 剥离 6 类括号后再校验 `ja`/`zh` 非空（纯括号段触发重试，合法长句不按字数误杀） → 类型安全 `.strip().lower()` 将越界情绪归为 `neutral` | 正常 1~6 段日语语音、中文字幕与合法单/多情绪动作，绝无括号动作词被朗读 | 仅将规范化无围栏 JSON `{"segments":[...]}` 写入 `MemoryStore`，保持上下文纯净 | `R04`, `R05`, `R06` / `AC04`, `AC05`, `AC06` |
| 上游 HTTP `200` 但 `choices: []`、空白响应、非 JSON 乱码或 `segments` 校验失败 | 后端以临时非空占位 `"<empty response>"`（防空内容 `400`）+ 含 `"json"` 修正提示自动重试 `1` 次；二次成功则正常返回（`retried: true`）；二次仍格式失败则返回 HTTP `200` `fallback: true`（`zh <= 240` 字或默认紊乱文案） | 重试成功则正常发声；触发 `fallback: true` 时切 `neutral`，以 `textContent` 安全显示中文字幕与气泡（防 XSS），跳过 TTS | 非法输出**不写入** `MemoryStore`（`turn_count` 保持原值），下一轮对话自动恢复 | `R04`, `R12` / `AC04`, `AC12` |
| 未配置有效 `DEEPSEEK_API_KEY`（或仅填模板占位串）、上游 `30s` 超时、网络错误或 HTTP `4xx`/`5xx` | **不触发重试（`0` 次重试）**，直接映射为 `503 MISSING_API_KEY` / `504 UPSTREAM_TIMEOUT` / `502 UPSTREAM_ERROR`，对 `detail` 与日志做密钥正则脱敏；前端 `sendMessage` 捕获后平稳 `resolve({ ok: false, ... })` | 退出 `thinking` 态，舞台切 `neutral`，`#stageSubtitleBar` 与错误气泡以 `textContent` 显示惠惠口吻提示并在 `3.5s` 后淡出字幕 | 失败请求不写 `MemoryStore`；向 `.env` 补齐真密钥后**无需重启 `start.sh`**，下一请求动态重读即刻恢复 | `R03`, `R13` / `AC03`, `AC13` |
| 多段播报中任意单段（含第 0 段流式或后台预取段）TTS 返回 HTTP `500` 或解码失败 | 后台 `prefetchPromise` 经 `settle()` 包装零 `unhandledrejection`；失败段应用对应 `emotion` 与 `zh` 字幕后执行可被 `signal` 立即取消的 `abortableDelay(1800, signal)`，第 0 段失败时仍同步预取第 1 段 | 失败段自动转为「无声字幕+情绪展示 1.8s」，随后后续段落正常播放发声 | 队列绝不死锁；整轮结束后照常执行 `neutral` 待机归位与字幕淡出 | `R13` / `AC14` |
| `thinking` 等待期或多段播报/预取中途点击停止、跨模式切换或连发新消息 | 递增 `turnId`、`abort()`、`audioBus.stop()`（唤醒 `_playbackWaiters` 并置 `_mutedUntilSpeaking = true`）；服务端 `select` + `MSG_PEEK` 感知断连立即关流释放 Worker 锁，且跳过过期 `chat_epoch` 的 `append_turn` | 语音在 `<150ms`（口型首帧 `<16ms`）内即刻静音闭嘴；主动打断时立即归位 `00_Wait_01` 并隐藏字幕，连发新消息时无串音直入新轮次 | `decodeAudioData` 前后与所有 `await`/定时器均校验 `myTurnId === this.turnId`，过期请求绝不乱序污染 `MemoryStore` 或新轮次 UI | `R10`, `R11`, `R14` / `AC10`, `AC11`, `AC15` |

---

## 验证安排

### 1. 分层验收环境与固定输入映射（`AC01`–`AC17`）

| 验证层级 | 运行环境与前置条件 | 覆盖 AC | 固定输入与判定口径 |
|---|---|---|---|
| **第一层：纯标准库单测 + 本地 HTTP 桩 + 代理探针与路由契约** | `Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v`（测试内 `sys.path.insert` + `tearDown` `server_close()` + `LLM_ENV_FILE` 临时空文件子进程隔离，绝不触碰真实 `.env`，无需公网或 GPU） | `AC01`, `AC02`, `AC03`, `AC04`, `AC05`, `AC06`, `AC07`, `AC11`, `AC12`, `AC13`, `AC17` | 1) `studio.rglob("*.py")` AST 扫描 + `find_spec` 确认零第三方包且只读锚点文件字节/哈希零改动（`AC01`）；<br>2) `mock` 模式与本地桩测试 `max_tokens == 2048`、`max_segments == 6`、`ja_max_chars_hint == 100`、裸端口/`/v1`/`/v1/`/`/v1beta/openai/` 四种 `base_url` 规范化及运行时出站 `timeout == 30`（`AC02`）；<br>3) 验证 `.env`（含 `export`/引号/`LLM_API_KEY` 别名）密钥读取、`/api/llm/config` 脱敏、回环 `127.0.0.1` 绕过 `HTTP_PROXY` 直连而外部域名走代理（`AC03`）；<br>4) 验证代码围栏剥离、空 `choices: []` 单次重试后返回 `200 fallback: true`、`7` 段回复截断为前 `6` 段、纯动作括号 `ja` 剥离后判空重试、8 情绪与 `GET /api/model` 100% 匹配及 `"confused"/null -> "neutral"`（`AC04`–`AC06`）；<br>5) 校验 `persona.txt` 含 3 组多样化合法 JSON 示例（单情绪 3 段 / 5 段 5 情绪 / 1 段简明）、免重启热改即时生效及缺 `"json"` 内存兜底（`AC07`）；<br>6) 校验 `MemoryStore` 四方法签名、12 轮对话 + 1 次失败请求下 `22` 条上游消息滑窗及 `DELETE /api/chat/history`（`AC11`）；<br>7) 单次动态 `1~{max_segments}` 重试转正、连续两次非 JSON 返回 `fallback: true` 且 `turn_count` 不变、缺 Key/超时（`stub_calls == 1` 零重试）/断连返回精确 `error_code`（`AC12`, `AC13`）；<br>8) `mock` 陪伴提示返回 `>=3` 段单一情绪（`unique_emotions == 1`、`max(len(ja)) > 40`）且争辩提示返回 `5` 段 `>=4` 种情绪长句（`0 < len(ja) <= 100`）（`AC05`, `AC17`）。 |
| **第二层：离线 `LLM_PROVIDER=mock` + 本机 Apple MLX Qwen3-TTS + Chrome `1440×900` 全链路 E2E** | 宿主机 macOS `zsh` 启动 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790` + `:18761` Qwen3 8-bit Worker）+ 独立 `1440×900` 视口 Chrome（自动化使用 `--autoplay-policy=no-user-gesture-required` 或预先点击页面解锁音频，DevTools 独立窗口 Undock） | `AC01`, `AC06`, `AC08`, `AC09`, `AC10`, `AC12`, `AC13`, `AC14`, `AC15`, `AC16`, `AC17` | 1) 前端 `jsc -m` 四模块语法通过且控制台零报错（`AC01`）；遍历 8 情绪及 `{ exprOnly: true }` 断言动作与 `20_Expression_Eye_01` 幂等切换/清除（`AC06`）；<br>2) 连续同情绪段落（`excited` 及 `AC17` 3 段持续 `happy`）验证动作不重置抽动、`lang="ja"` + `max_new_tokens === 520` 完整合成、`#stageSubtitleBar.textContent` 多行长字幕与 `wLipSync` 动态口型（`AC08`, `AC17`）；<br>3) 采集第 `0` 段流式 `done`、真实播毕时刻与第 `1` 段预取发起/起播时刻，验证锁释放即后台预取且第 `1` 段真实发声无缝衔接（`AC09`）；<br>4) 播毕 `0.2s` 验证归位 `00_Wait_01` + 清空覆盖，`4.0s` 验证淡出，并在 `[1700ms, 3900ms]` 以 `25ms` 轮询证明旧淡出定时器零闪断新轮次字幕（`AC10`）；<br>5) 注入含 `<img onerror>` 的 `fallback: true` 响应验证 `window.__xss === undefined`、`ttsCalled === 0`（`AC12`），注入 `503` 验证字幕与气泡同步展示角色化错误（`AC13`）；<br>6) 注入第 2 段 `/api/synth/qwen` `500` 验证 `unhandledRejections.length === 0`、字幕停留 `1.8s` 并自动续播第 3 段（`AC14`）；<br>7) 覆盖 `thinking` 期打断（`signal.aborted === true`）、播报中途打断（`130ms` 内口型 `< 0.05` 并归位 `00_Wait_01`）及连发新消息抢占起播（`AC15`）；<br>8) 校验 `1440×900` 视口、`19` 个钩子齐全、`getDialogueHistory()` 数组在模式切换前后长度保持、`playDemoSample()` 口型张开，且多行长句下 `#stageSubtitleBar` 与 `#telemetryCard`、`.hud-bottom-right` 零像素重叠（`AC16`, `AC17`）。 |
| **第三层：真实 `DEEPSEEK_API_KEY` 线上联调（条件执行）** | 宿主机配置未追踪 `Megumin_Live2D_Studio/.env` 后按 [runbook](runbook.md) §2 启动，并先执行 `DELETE /api/chat/history` 清空旧双段上下文记忆锚定 | `AC02`–`AC04`, `AC08`–`AC10`, `AC17` 线上实测 | 真实调用 `https://api.deepseek.com/v1/chat/completions`（`deepseek-chat`），分别发送「温柔安静陪伴类提示」与「爆裂魔法争辩/故事类提示」，核查 `1~6` 段长句（含 `len(ja) > 40`）、通篇单一情绪保持与 `>=4` 段 `>=3` 种情绪丰富转折的端到端语音口型体验（未提供密钥时在交接文档如实标注待用户填 Key 复核）。 |

### 2. 实测基线、工程默认参数与预算估算区分

| 数据类别 | 指标或参数项 | 数值 | 来源与说明 |
|---|---|---|---|
| **已实测基线数据**（`2026-12-10` 宿主机 M4 Pro 24GB 实测） | Qwen3-TTS 8-bit 模型常驻内存（`rss_mb`） | `~3144–3167 MB` | `worker_qwen.py` 加载 `qwen3_tts_megumin_ep4_8bit` 实测（6-bit 为 `~2757 MB`，BF16 为 `~4530 MB`） |
| **已实测基线数据** | Qwen3-TTS 流式首包延迟（`ttfa_s`，`0.32s` 块长）与实时率（`RTF`） | 服务端 `TTFA 0.138s`（浏览器端 `~0.28s`），流式 `RTF ~0.418x`，整句 WAV `RTF ~0.456x` | 基线 Chrome E2E 与 `/api/synth/qwen*` 实测；因 `RTF < 0.5x`，第 `0` 段流式 `done` 后剩余 `>50%` 播放窗口足以完成第 `1` 段后台 WAV 预取 |
| **已实测基线数据** | `Megumin_School_Outfit` 有效动作、表情快照与舞台布局尺寸 | `19` 个 `00_*` 动作（全 `Loop: true`）、`9` 个 `20_Expression_*` 快照（`8` 个含 `37~38` 参数、`Eye_01` 含 `1` 参数）、`0` 个 `.exp3.json`；`1440×900` 下 `.stage-area` 宽 `980px`，`#telemetryCard` 右边界 `330..422px` | `GET /api/model`、`.motion3.json` 与 `style.css` 实测 |
| **已实测基线数据** | `wLipSync` 四轴口型动态区间 | `PARAM_MOUTH_OPEN_Y: 0..0.9324`，`PARAM_MOUTH_FORM_01: -0.67..+0.90` | 基线 `1440×900` Chrome E2E 80 帧采样实测（`0` 控制台/网络错误） |
| **工程默认配置参数** | LLM 采样与连接参数 | `temperature = 0.8`，`max_tokens = 2048`，`timeout_s = 30` | 写入 `config/llm_config.json`，支撑 `1~6` 段充实双语 JSON 输出且防止长回复 `finish_reason="length"` 截断 |
| **工程默认配置参数** | 滑动记忆窗口、单轮段数上限与长句 TTS 解码余量 | `max_history_turns = 10`（最多 `20` 条历史消息），`max_segments = 6`，单段 `ja_max_chars_hint = 100`（建议 `25~95` 字，不硬拒合法长句），对话 TTS `max_new_tokens = 520`（约 `41.6s` 余量） | 消除固定短句与双情绪枷锁，同时完全处于只读 `worker_qwen.py` 原生 `[80, 600]` 夹逼区间内防止长句尾音截断 |
| **工程默认配置参数** | 舞台字幕淡出延时、单段 TTS 失败停留与音频解锁超时 | `subtitle_fade_delay_ms = 3500`，`tts_error_hold_ms = 1800`，`audio_resume_timeout_ms = 800` | 写入 `config/llm_config.json` 与音频总线常量，兼顾阅读体验、故障自愈与防挂起 |
| **预算与估算值**（待真实密钥联调观测） | `deepseek-chat` `1~6` 段 JSON 响应耗时与首音开口总延迟 | LLM 估算 `~1.0–3.5s`（随 `1~6` 段篇幅浮动）；端到端首音开口预算 `~1.3–3.8s`（LLM 返回 + 第 `0` 段流式 `TTFA ~0.25s`）；段间切换间隙目标 `< 80ms`（已预取命中时接近 `0ms`） | 公网 HTTPS 延迟受用户网络与代理状况影响，按实际运行采样记录为准 |
