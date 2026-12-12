# Task 1：惠惠桌宠大模型结构化对话接入 规格

## 目标

用户在本地启动 `Megumin_Live2D_Studio`（默认 `http://127.0.0.1:8790`）后，可在保留原有 `🎙️ 直接配音模式` 的同时切换至 `💬 AI 对话模式`，输入中文或日文与校服版惠惠（`Megumin_School_Outfit`）进行多轮互动对话，并获得以下可观察结果：

1. 后端通过配置驱动的 OpenAI 兼容大模型客户端（默认对接 DeepSeek `deepseek-chat` JSON 输出模式，同时内置零外部密钥可复现的确定性 `mock` 模式）返回 `1~6` 段篇幅自然丰满、支持通篇保持单一情绪或多段丰富情绪转折的结构化回复 `{"segments":[{"ja":"...","zh":"...","emotion":"..."}]}`，并通过可扩展的 `MemoryStore` 接口维护最近 `10` 轮已完成对话上下文。
2. 前端按段幂等切换 `8` 类惠惠情绪动作与表情快照（`neutral`、`happy`、`proud`、`angry`、`sad`、`shy`、`surprised`、`excited`），同步渲染舞台中文字幕（可选展示日文台词与情绪标签），将纯日文台词 `ja` 送入本地 Qwen3-TTS（`lang="ja"`）与 `wLipSync` 4 轴口型引擎驱动嘴部实时张合；首段流式播报释放后端单锁后立即后台预取下一段音频实现无缝衔接，整轮播毕自动复位至 `neutral` 待机并在延时后淡出字幕。
3. 支持在等待大模型响应或多段语音播报中途随时打断或发送新消息（单调 `turnId` 门控与 `AbortController` 彻底隔离旧轮次），并在未配置密钥、网络超时、非法 JSON 输出或单段 TTS 失败时按角色口吻优雅降级，不崩溃且不污染后续对话上下文。

## 范围

### 包含项与交付物

- 配置、人设与环境变量模板（均位于 `Megumin_Live2D_Studio/` 下）：
  - `Megumin_Live2D_Studio/config/llm_config.json`：OpenAI 兼容大模型连接与推理参数配置（支持 `openai_compatible` 与 `mock`）。
  - `Megumin_Live2D_Studio/config/emotion_map.json`：`8` 类标准情绪到 `Megumin_School_Outfit` 实测动作与表情参数快照的单源映射表。
  - `Megumin_Live2D_Studio/prompts/persona.txt`：独立外置的桌面宠物惠惠系统提示词文件（支持免改代码替换人设）。
  - `Megumin_Live2D_Studio/.env.example`：环境变量占位模板（实际密钥由进程环境变量或未追踪的 `Megumin_Live2D_Studio/.env` 提供）。
- 后端纯标准库模块与 HTTP 接口增量扩展（`Megumin_Live2D_Studio/server.py` 及独立模块 `llm_client.py`、`memory_store.py`）：
  - `POST /api/chat`：接收用户消息，拼装动态 `persona.txt` 与最近 `10` 轮上下文调用大模型，执行 JSON 校验、单次自动修正重试与安全降级。
  - `GET /api/chat/history` 与 `DELETE /api/chat/history`：读取与清空当前会话历史。
  - `GET /api/llm/config`：返回脱敏后的当前大模型配置与密钥就绪状态（`api_key_configured`）。
- 前端舞台、口型引擎、音频总线与双模式对话编排增量扩展（`Megumin_Live2D_Studio/js/live2d-stage.js`、`js/lipsync-engine.js`、`js/tts-audio-bus.js`、`js/dialogue-controller.js`、`index.html`、`style.css`）：
  - `MeguminLive2DStage` 幂等表情/情绪应用接口（`setExpressionOverlay`、`applyEmotion`）、异步动作加载序号防护与播毕 `neutral` 自动复位。
  - `MeguminLipSyncEngine.reset()` 打断静音门闩（`_mutedUntilSpeaking`），抑制停止后 AudioWorklet 残余音量尾迹重开嘴部。
  - `MeguminTTSAudioBus` 非破坏性后台 WAV 预取解码（`synthesizeWav`）、已解码缓冲播放（`playDecodedBuffer`）与真实播毕等待（`waitForPlaybackEnd`）。
  - 右侧工作台 `💬 AI 对话模式` 与 `🎙️ 直接配音模式` 双模式切换 UI、基于 `textContent` 防 XSS 的舞台防遮挡字幕栏与气泡流、`turnId` 打断门控状态机，以及 `window.__MEGUMIN_STUDIO__` 新增对话控制与观测钩子。

### 排除项与限制

- 只读目录保护：`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*` 及根目录 `*.zip` 原始资产与旧版工具严格只读，禁止任何修改或移动。
- 零新增第三方 Python 依赖：不在 `.venv_qwen`（`uv` 管理、无 `pip`）或系统 `python3` 中安装 `openai`、`httpx`、`requests`、`fastapi`、`uvicorn`、`python-dotenv` 等外部包，也不将 `server.py` 重写为 FastAPI 或 WebSocket 服务。
- 口型与许可证边界：保留现有浏览器端 `wLipSync` AudioWorklet WASM 4 轴口型同步引擎，不回退为后端音频 RMS 音量数组方案；不复制 `Open-LLM-VTuber-Web` 前端代码（v1.2+ 自定义许可证）。
- 本阶段不引入的功能：不包含麦克风 ASR 语音识别、Silero VAD 语音唤醒、MCP 工具调用、多角色群聊或外部向量数据库长期记忆实现（仅在 `MemoryStore` 层预留可替换接口）。

### 需求依据

- 用户原始需求规格（§1 大模型 API 配置与密钥安全、§2 结构化多段 JSON 输出与 8 类情绪枚举、§3 临时惠惠桌宠人设文件隔离、§4 日文 TTS 口型同步与分段预加载流水线、§5 10 轮滑动历史与长期记忆扩展点、§6 JSON 重试/超时/打断容错）。
- 工作区代码与模型资产实测事实（`Megumin_School_Outfit` 无 `.exp3.json`，含 `19` 个 `00_*` 循环动作与 `9` 个 `20_Expression_*` 参数快照；`worker_qwen.py` 通过单 `threading.Lock()` 串行处理合成，实测 `RTF ~0.42x`；`index.html` 已暴露 `12` 个 `window.__MEGUMIN_STUDIO__` 钩子）。
- `Open-LLM-VTuber`（MIT 后端架构）参考设计（无状态 `OpenAICompatibleLLM` 抽象、语音/字幕/动作三通道段队列与防悬空打断门控、单源情绪动作表、解耦 `MemoryStore` 接口）。

## 规则

- R01 [用户确认 / 代码现状]：所有代码与配置改动仅在 `Megumin_Live2D_Studio/` 内增量实施，`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/` 等目录保持严格只读；后端仅使用 Python 标准库（`urllib.request`、`json`、`ssl`、`http.server`）实现且零新增第三方包，前端保持原生 ES Modules。
- R02 [原需求 §1 / Open-LLM-VTuber 参考]：通过 `Megumin_Live2D_Studio/config/llm_config.json` 配置驱动无状态 OpenAI 兼容客户端（按请求动态合并 `LLM_PROVIDER`、`LLM_BASE_URL`、`LLM_MODEL`、`LLM_MAX_SEGMENTS` 等环境变量覆盖且不污染 `os.environ`），`provider` 支持 `openai_compatible` 与离线确定性 `mock` 模式，默认 `base_url` 为 `https://api.deepseek.com/v1`（确定性兼容裸域名自动补齐 `/v1/chat/completions`、`/v1` 带或不带尾斜杠以及 `/v1beta/openai/` 等非 `/v1` 版本路径拼接 `/chat/completions`）、`model` 为 `deepseek-chat`、`temperature` 默认 `0.8`、`max_tokens` 默认 `2048`、`timeout_s` 默认 `30`。
- R03 [原需求 §1 / 代码现状]：`DEEPSEEK_API_KEY`（兼容 `LLM_API_KEY`）仅从进程环境变量或 `LLM_ENV_FILE` 指定路径（默认未追踪的 `Megumin_Live2D_Studio/.env`）按请求动态读取且不写回 `os.environ`，并配套提供空值占位模板 `Megumin_Live2D_Studio/.env.example`（`DEEPSEEK_API_KEY=`，示例占位串均视作未配置）；严禁硬编码密钥，且须对日志、错误 `detail` 与 `GET /api/llm/config` 执行密钥脱敏（仅返回 `api_key_configured` 布尔状态）；出站 URL 严格限定 `http`/`https` 协议并按主机名分流代理：回环主机（`127.0.0.1`、`localhost`、`::1`，覆盖 `:18761` Worker、本地测试桩与本地模型服务）经 `ProxyHandler({})` 直连，非回环外部主机使用默认 `urllib.request.urlopen` 继承系统代理。
- R04 [原需求 §1-§2 / DeepSeek 官方规范]：调用 `openai_compatible` 接口时固定携带 `response_format={"type": "json_object"}`，系统提示词与修正重试提示词均须显式包含 `"json"` 或 `"JSON"` 字样与目标结构示例（若自定义 `persona.txt` 漏写 `"json"` 则在内存中自动追加 JSON 约束尾注）；解析前须校验 `choices` 非空，自动剥离可选 `<think>...</think>` 前缀、首尾空白及不区分大小写的 Markdown 代码围栏（`` ```json ... ``` ``）。
- R05 [用户确认 / 原需求 §2]：模型单轮输出统一校验为 `{"segments":[{"ja":"...","zh":"...","emotion":"..."}]}`，每轮允许 `1~6` 段（默认 `max_segments=6` 并支持 `LLM_MAX_SEGMENTS` 覆盖，非空列表先截断保留前 `6` 段再逐段校验，空数组视为结构非法）；每段剥离舞台动作括号（`（...）`、`(...)`、`＊...＊`、`*...*`、`[...]`、`【...】`）并去除首尾空白后，`ja` 与 `zh` 均须为非空字符串（结构校验不按字数拒绝合法非空台词），提示词引导每段 `ja` 为 `1~2` 句完整自然的纯日文口语（约 `25~95` 字符，目标上限 `ja_max_chars_hint=100`），`zh` 为对应中文翻译字幕；跨段情绪由语境自由驱动，既允许整轮多段通篇保持同一种 `emotion`，也允许在最多 `6` 段内展开 `3~5+` 次情绪递进转折，严禁锁死在固定的双段双情绪模式。
- R06 [原需求 §2 / 模型资产实测]：合法 `emotion` 固定为 `neutral`、`happy`、`proud`、`angry`、`sad`、`shy`、`surprised`、`excited` 共 8 类，由单源配置 `Megumin_Live2D_Studio/config/emotion_map.json` 映射至 `Megumin_School_Outfit` 实测存在的 `00_*` 动作与 `20_Expression_*` 参数快照（默认 `neutral->00_Wait_01`、`happy->00_Happy_01`、`proud->00_Pride_01`、`angry->00_Anger_01`、`sad->00_Sad_01`、`shy->00_Shame_01`、`surprised->00_Surprise_01`、`excited->00_Excite_01` 叠加 `20_Expression_Eye_01` 红瞳高光，并支持可选 `exprOnly` 快照模式）；缺失、非字符串或越界 `emotion` 经大小写与空白归一化后一律回退为 `neutral`。
- R07 [用户确认 / 原需求 §3]：系统提示词独立存放于 `Megumin_Live2D_Studio/prompts/persona.txt`，初始写入桌面宠物惠惠人设、语言边界、8 类情绪说明、灵活篇幅与单/多情绪去锚定规则及 `3` 组结构差异化的合法 JSON 示例（多段通篇单一情绪、5 段多层次情绪递进转折、1 段简明回应）；后端在每次对话请求时按文件最新内容动态读取（无需重启服务），修改 `persona.txt` 无需改动任何代码即可在下一轮请求即时更换人设。
- R08 [用户确认 / 原需求 §4 / 代码现状]：分段播报时每段通过幂等接口 `stage.applyEmotion(emotion)` 切换 Live2D 动作与表情覆盖（连续相同情绪段落保持当前循环动作连贯播放不重置抽动，禁止在对话队列中使用翻转式 `toggleExpressionOverlay`），同步渲染当前段中文字幕 `zh`，并将纯日文 `ja` 以 `lang="ja"` 及 `max_new_tokens=520`（处于 `worker_qwen.py` 原有 `[80, 600]` 区间内，提供约 `41.6s` 音频余量防止 `80~100` 字长句尾音截断）送入本地 Qwen3-TTS 合成，音频流经 `lipSyncEngine.getInputNode()` 实时驱动 `wLipSync` 4 轴口型同步。
- R09 [原需求 §4 / worker_qwen 单锁实测]：适配 `worker_qwen.py` 单 `threading.Lock()` 串行合成机制实现单锁流水线预取：第 `0` 段通过 `/api/synth/qwen/stream` 流式起播以保持低首包延迟；当第 `N` 段 HTTP 合成结束释放后端锁（如第 `0` 段收到流式 `done` 事件且浏览器 Web Audio 仍在播放缓冲）时，后台立即通过不中断当前播放的 `/api/synth/qwen` 与 `decodeAudioData` 预取第 `N+1` 段 `AudioBuffer`，并在第 `N` 段真实播毕（`waitForPlaybackEnd` / `onended`）后无缝切入第 `N+1` 段。
- R10 [原需求 §2 & §4 / 代码现状]：整轮回复最后一段音频真实播毕后，舞台自动复位至 `neutral` 待机状态（切回 `00_Wait_01` 并执行 `clearOverlays()`），且舞台字幕在可配置延时（默认约 `3.5s`）后自动淡出；复位与字幕淡出定时器必须绑定 `turnId` 门控，严禁误清后续新轮次的状态或字幕。
- R11 [原需求 §5 / Open-LLM-VTuber 参考]：对话历史通过解耦的 `MemoryStore` 接口（`append_turn`、`get_context_messages`、`get_history`、`clear`）管理，滑动保留最近 `10` 轮已完成对话（最多 `20` 条 `user` 与 `assistant` 消息）随系统提示词发送，为后续接入长期记忆存储预留替换边界；`assistant` 历史消息保存去除围栏并归一化后的标准 JSON 字符串 `{"segments":[...]}`（`<=max_segments`，默认 `<=6` 段）以保持格式稳定性，请求失败、客户端已断连取消或被新请求抢占的轮次均不得写入上下文，并提供 `GET /api/chat/history` 与 `DELETE /api/chat/history` 接口。
- R12 [原需求 §6 / DeepSeek 官方规范]：仅当上游返回 HTTP `200` 合法外层 JSON 响应但 `choices` 为空或 `content` 未通过 JSON 与 `segments` 结构校验时，后端才自动附带 JSON 格式修正提示重试 `1` 次（超时、网络错误或 HTTP `4xx`/`5xx` 绝不重试）；若重试后仍不合法，则返回 `fallback: true` 降级结构，前端全程通过 DOM `textContent`（严禁对用户输入或大模型文本使用 `innerHTML` 以防 XSS）以 `neutral` 情绪将清洗后的原始文本展示为中文字幕与气泡、跳过 TTS 语音合成，且不将该降级轮次写入 `MemoryStore` 上下文。
- R13 [原需求 §6 / Open-LLM-VTuber 参考]：当大模型请求触发 `30s` 超时、网络异常或 `openai_compatible` 模式下缺失 `DEEPSEEK_API_KEY` 时，后端不执行重试、直接返回结构化错误码与符合惠惠口吻的提示语，前端通过 `textContent` 以 `neutral` 情绪在字幕栏与对话气泡展示错误提示且进程不崩溃；当多段播报中某单段 TTS 合成失败时，前端捕获取消未决拒绝并以该段 `zh` 字幕与 `emotion` 停留约 `1.8s` 后自动推进后续段落，确保播报队列不死锁。
- R14 [原需求 §6 / 代码现状]：用户在等待大模型返回或多段语音播报中途点击停止按钮、连发新消息或触发跨模式停止/播报时，前端立即递增单调 `turnId`，通过 `AbortController` 中止在途 `/api/chat` 与 `/api/synth/qwen*` 请求，调用 `audioBus.stop()` 立即停止当前 Web Audio 播放、唤醒挂起等待者、丢弃已预取的旧轮次 `AudioBuffer`，并通过 `lipSyncEngine.reset()` 静音门闩（`_mutedUntilSpeaking`）立即切断 AudioWorklet 残余尾迹使嘴部参数归零，确保旧轮次任何异步结果均不渗入新轮次。
- R15 [用户确认 / 代码现状]：右侧工作台支持 `💬 AI 对话模式` 与 `🎙️ 直接配音模式` 无损共存切换，完整保留现有 Qwen3 精度/急速吐字超参与 `wLipSync`/FFT/RMS 口型控制；舞台字幕栏在 `1440×900` 视口下避让左下角 `#telemetryCard` 无重叠遮挡；`window.__MEGUMIN_STUDIO__` 原有 `12` 个方法保持完全兼容，并增量暴露 `sendChatMessage`、`interruptDialogue`、`getChatState`、`getDialogueHistory`、`getCurrentSubtitle`、`setStudioMode`、`applyEmotion` 共 `7` 个对话钩子。

## AC测试

| AC | Rule | Input | Expected result |
|---|---|---|---|
| AC00 | 计划文件规范 | 对照原需求、`doc/project-config.md`、`README.md`、`doc/handoffs/` 与 `doc/task1/` 下 `spec.md`、`design.md`、`tasks.md`、`checklist.md`、`runbook.md` 共 9 份文件逐项核对 | `spec.md` 五个二级标题顺序完全匹配且全套文档模板占位符已全部替换为具体内容、相对链接全部有效；`R01..R15` 每条规则均具明确依据并在 `AC01..AC17` 及 `tasks.md` 实施阶段（`T1-01..T1-05`、`T1-07`）中完整覆盖；`checklist.md` 与本表 `AC00..AC17` 编号严格一一对应，标记为未执行或待复验的条目均未提前勾选。 |
| AC01 | R01 | 检查工作区文件变动范围与只读锚点文件哈希/大小，并在 `.venv_qwen` 下对 `Megumin_Live2D_Studio/` 递归执行 Python 语法编译与第三方导入扫描，同时加载前端页面检查控制台 | 新增与修改文件全部位于 `Megumin_Live2D_Studio/`（及 `doc/`、`README.md` 文档），`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/` 零改动；Python 新增代码仅依赖标准库且未安装被排除的第三方包，前端原生 ES Modules 加载零报错。 |
| AC02 | R02 | 通过隔离的 `LLM_ENV_FILE` 子进程分别测试 `LLM_PROVIDER=mock` 以及指向本地 OpenAI 兼容 HTTP 桩的 `4` 种 `base_url` 形式（裸主机端口、`/v1`、`/v1/`、`/v1beta/openai/`），发送 `POST /api/chat` `{"message":"你好，惠惠！"}` | `mock` 模式无需外部密钥即返回合法 `1~6` 段非空 `segments` JSON；`openai_compatible` 模式对 `4` 种 `base_url` 均正确规范化请求至目标 `/chat/completions`，`GET /api/llm/config` 与出站负载一致携带配置的 `model`（默认 `deepseek-chat`）、`temperature`、`max_tokens=2048`（及 `max_segments=6`、`ja_max_chars_hint=100`）且客户端运行时超时为 `30s`。 |
| AC03 | R03 | 在隔离环境变量与 `LLM_ENV_FILE` 临时 `.env`（不触碰工作区真实 `.env`）中配置测试密钥并启用本地代理探针，检查 `.env.example`、调用 `GET /api/llm/config`，同时分别触发非回环外部域名 LLM 请求与回环主机（`127.0.0.1`）请求 | 仓库文件与 `.env.example`（空值 `DEEPSEEK_API_KEY=`）无真实密钥，`GET /api/llm/config`、错误 `detail` 与服务端日志均零明文密钥泄露且正确反映 `.env`/环境变量的 `api_key_configured: true`；外部域名请求经系统代理发出，所有回环主机（`127.0.0.1`/`localhost`/`::1`）请求均绕过代理直连成功。 |
| AC04 | R04 | 通过本地 OpenAI 兼容桩检查出站请求体，并依次向客户端返回包裹 `` ```json ... ``` `` 代码围栏加首尾空白的 JSON 文本、以及持续 `choices: []` 空数组响应 | 出站请求包含 `response_format: {"type": "json_object"}` 且系统提示词含 `"json"` 或 `"JSON"` 字样；带代码围栏的响应被剥离后成功解析出 `segments`，持续空 `choices: []` 被安全拦截并在单次重试后返回 HTTP `200`（`fallback: true`、`retried: true`）而非抛出未处理异常。 |
| AC05 | R05 | 向响应校验器及 `POST /api/chat` 依次注入含 `7` 段的回复、整段仅含舞台动作括号 `"（杖を掲げて）  "` 的 `ja`、`segments: []` 或缺失 `zh` 字段的响应，以及 `mock` 多段触发词请求 | `7` 段回复被截断为前 `6` 段返回；动作括号被剥离后非空的段落正常通过（`mock` 样例满足 `0 < len(ja) <= 100` 且包含 `len(ja) > 40` 的完整长句），而仅含动作括号导致剥离后为空串、空数组或缺失必填字段的响应均被判定为非法并触发单次重试。 |
| AC06 | R06 | 将 `config/emotion_map.json` 与 `GET /api/model` 返回的 `motions[]`、`expressions[]` 交叉核对，并依次调用后端归一化函数及前端 `applyEmotion()`（含 `{ exprOnly: true }` 模式）传入全部 `8` 类情绪与越界值 `"confused"` | `8` 类情绪映射的 `00_*` 动作与 `20_Expression_*` 参数快照 100% 存在于 `Megumin_School_Outfit` 清单中，零 `.exp3.json` 无效引用，切离 `excited` 时红瞳高光正常清除且 `exprOnly` 模式正确叠加对应快照；传入 `"confused"` 或空值时前后端均归一化为 `neutral` 而不报错。 |
| AC07 | R07 | 检查 `prompts/persona.txt` 初始内容与 `3` 组 JSON 示例结构，随后在不修改任何代码且不重启服务的前提下向 `persona.txt` 追加自定义口癖标记句（并测试移除 `"json"` 字样分支）后立即发起 `POST /api/chat`，检查本地桩收到的 `messages[0]` | 初始 `persona.txt` 完整包含桌面宠物惠惠人设、语言边界、8 类情绪枚举及 `3` 组结构差异化合法 JSON 示例（多段通篇单一情绪、5 段多情绪递进转折、1 段简明回应）；保存修改后无需重启服务，下一次请求发往大模型的 `system` 消息即刻包含新增口癖标记句（且移除 `"json"` 时自动补齐内存 JSON 尾注）。 |
| AC08 | R08 | 在 `💬 AI 对话模式` 下触发包含连续两段相同非默认情绪（如连续两段 `excited`）的回复，采集每段播放期的舞台动作与表情覆盖、字幕文本、TTS 请求参数及 `getMouthParams()` | 连续两段相同情绪均幂等保持目标动作与 `20_Expression_Eye_01` 覆盖（未被翻转关闭）；TTS 请求携带 `lang="ja"` 且仅合成 `ja` 文本；舞台同步显示当前段 `zh` 字幕，发声期间 `PARAM_MOUTH_OPEN_Y` 随 `wLipSync` 动态变化（峰值显著高于静音值）。 |
| AC09 | R09 | 触发 `2~3` 段对话回复，记录第 `0` 段 `/api/synth/qwen/stream` 流式 `done` 时刻、第 `0` 段 Web Audio 实际播毕时刻、以及第 `1` 段 `/api/synth/qwen` 预取发起与起播时刻 | 第 `0` 段走流式接口低延迟起播；第 `1` 段的 `/api/synth/qwen` 预取在第 `0` 段流式 `done` 释放后端锁后立即在后台发起（早于第 `0` 段音频真实播毕），预取过程不打断第 `0` 段播放，第 `0` 段播毕后立即无缝播放已解码的第 `1` 段音频。 |
| AC10 | R10 | 触发多段回复并等待最后一段音频完全播毕，分别在播毕后 `0.2s` 与 `4.0s` 检查舞台当前动作、表情覆盖与 `getCurrentSubtitle()`，并测试淡出窗口内立即开启新对话 | 最后一段播毕后舞台立即切回 `00_Wait_01` 且表情覆盖清空、嘴部回归闭合静息态；播毕约 `3.5s` 后舞台字幕自动淡出隐藏；若在 `3.5s` 内发起新轮次对话，旧淡出定时器不会清除新轮次字幕。 |
| AC11 | R11 | 直接校验 `MemoryStore` 四个接口方法，并在连续完成 `12` 轮合法对话后触发 `1` 次上游错误请求，检查第 `13` 次正常请求发往上游的 `messages` 列表与 `GET /api/chat/history`，随后调用 `DELETE /api/chat/history` | `MemoryStore` 暴露完整接口，发往上游的上下文仅包含 `system` 消息加最近 `10` 轮已完成对话（`20` 条 `user`/`assistant` 消息，最旧 `2` 轮滑出），其中 `assistant` 内容为规范化无围栏 JSON 字符串且失败请求未写入上下文；调用 `DELETE` 后历史清空为 `0` 条。 |
| AC12 | R12 | 通过本地桩执行两组异常格式测试：（A）首次返回非 JSON 乱码、二次返回合法 `segments` JSON；（B）连续两次均返回含 HTML 标签载荷的纯文本 `'唔……爆裂魔力稍微紊乱了 <img src=x onerror="window.__xss=1">'` | 组（A）后端自动重试 `1` 次并成功返回合法 `segments`（`retried: true`、`fallback: false`）；组（B）重试 `1` 次后返回 `retried: true`、`fallback: true` 且不写入 `MemoryStore`，前端通过 `textContent` 以 `neutral` 情绪原样显示纯文本字幕与气泡（零脚本执行、零 TTS 请求）。 |
| AC13 | R13 | 在隔离 `LLM_ENV_FILE` 子进程（不触碰工作区真实 `.env`）与 `openai_compatible` 模式下分别模拟未配置密钥、上游响应超时及 HTTP `5xx`/连接拒绝，发送对话消息观察前后端状态 | 后端不执行重试（超时桩仅调用 `1` 次），精确返回结构化错误码（`MISSING_API_KEY`、`UPSTREAM_TIMEOUT`、`UPSTREAM_ERROR`）与惠惠口吻提示；前端退出等待态并以 `neutral` 情绪在字幕栏与对话气泡同时安全展示错误提示，补充配置后免重启即可恢复正常对话。 |
| AC14 | R13 | 在 `3` 段回复播报过程中注入第 `2` 段 `/api/synth/qwen` 返回 HTTP `500` 错误（第 `1`、`3` 段合成正常），并监听页面 `unhandledrejection` 事件 | 零未捕获 Promise 拒绝（`unhandledrejection` 为 `0`）；第 `1` 段播毕后前端仍切换至第 `2` 段 `emotion` 并展示第 `2` 段 `zh` 字幕约 `1.8s`，随后自动推进合成并播放第 `3` 段音频与字幕，整轮结束后正常复位至 `neutral`，队列无卡死。 |
| AC15 | R14 | 分别在等待大模型响应期间（`thinking` 态）以及第 `1` 段语音播放中途（第 `2` 段预取进行中或已就绪）调用 `interruptDialogue()` 或直接连发下一句新消息 | `turnId` 立即递增，旧轮次在途 `/api/chat` 或 TTS 请求 `signal.aborted === true`；播报中途打断时当前 Web Audio 在 `150ms` 内停止发声、嘴部 `PARAM_MOUTH_OPEN_Y` 在 `130ms` 内受静音门闩抑制至 `< 0.05`、舞台复位 `00_Wait_01` 且旧字幕隐藏，旧预取缓冲被彻底丢弃；连发新消息时新轮次独立正常发声并显示新字幕。 |
| AC16 | R15 | 在 `1440×900` 视口下切换 `💬 AI 对话模式` 与 `🎙️ 直接配音模式`，测量舞台激活字幕栏、`#telemetryCard` 与右下角 HUD 矩形区域，并检查 `window.__MEGUMIN_STUDIO__` 方法表 | 双模式切换无损且对话历史保持一致，直接配音模式的台词输入、中日语预设、流式/完整/示例播报口型及共享的 Qwen3 精度、急速吐字、`wLipSync` 控制全部正常；字幕栏与 `#telemetryCard` 及右下角 HUD 均零像素重叠；`window.__MEGUMIN_STUDIO__` 完整保留原有 `12` 个方法并新增 `7` 个对话方法。 |
| AC17 | R05, R07 | 在清空旧对话历史（`DELETE /api/chat/history` 消除旧双段记忆锚定）后，分别在 `mock` 模式与真实 `openai_compatible`（`deepseek-chat`）模式下发送「温柔安静陪伴类提示（期望通篇单一情绪的多句长回复）」与「爆裂魔法争辩或故事类提示（期望 `4~6` 段多层次情绪转折的长回复）」，并核查前端 TTS 请求参数与多行字幕布局 | 两类测试均返回合法 `segments`（`1~6` 段，包含单段 `len(ja) > 40` 的完整长句且无括号动作词）；陪伴类回复返回 `>= 2` 段且全段保持同一种 `emotion`（唯一情绪数 `== 1`，舞台动作幂等延续不重置抽动），争辩或故事类回复展开为 `>= 4` 段且包含 `>= 3` 种不同 `emotion`；前端 TTS 请求携带 `max_new_tokens=520`，多行长字幕在 `1440×900` 下与 `#telemetryCard` 零像素重叠。 |

## 假设

| 类别 | 内容 | 依据或验证方法 | 影响 |
|---|---|---|---|
| 用户已确认 | 在现有 `Megumin_Live2D_Studio` 工作台基础上增量集成大模型对话能力，保留 `🎙️ 直接配音模式` 与共享语音口型调参面板，严格保持原始资产与旧工具目录只读 | 用户任务指令与现有 `Megumin_Live2D_Studio` 代码核查 | 确立 `R01`、`R15` 的增量改造边界与双模式共存架构 |
| 用户已确认 | 采用 OpenAI 兼容接口默认对接 DeepSeek `deepseek-chat`，启用 JSON 结构化多段输出 `segments[{ja, zh, emotion}]`（`1~6` 段灵活篇幅，支持通篇单一情绪或多段多情绪递进），由日文 `ja` 驱动本地 Qwen3-TTS 与口型、中文 `zh` 渲染字幕、`emotion` 驱动 8 类情绪，并外置 `persona.txt` 与保留 10 轮上下文 | 用户原始需求说明 §1–§6 及回答篇幅与情绪灵活性补充确认 | 决定 `R02`–`R08`、`R11` 的接口协议与三通道播报模型 |
| 工程默认 | 基于 `Megumin_School_Outfit` 实测存在的 `19` 个 `00_*` 动作与 `9` 个 `20_Expression_*` 参数快照（面部快照含 `37~38` 条参数曲线，`Eye_01` 仅单参数 `PARAM_LIGHT`）构建 8 类情绪映射（其中 `angry` 默认用 `00_Anger_01` 避开静音静态嘴，`surprised` 保持 `expression: null` 保留瞳孔缩放动画，`excited` 叠加 `20_Expression_Eye_01` 红瞳高光） | `GET /api/model` 与 `.motion3.json` 参数曲线实测核查（模型无 `.exp3.json` 文件） | 支撑 `R06`、`R08`、`R10`，避免引用不存在的 `.exp3.json` 或静态快照覆盖动作眼神曲线 |
| 工程默认 | 使用纯 Python 标准库 `urllib.request` 实现 LLM 客户端与 `.env` 按需解析，并按目标主机名分离非回环外部系统代理与回环主机（`127.0.0.1`/`localhost`/`::1`）直连；针对 `worker_qwen.py` 单 `threading.Lock()` 采用「首段流式起播 + 首段 `done` 释放锁后后台 WAV 预取下一段」混合流水线 | `.venv_qwen`（`uv` 环境无 `pip`，未装 `openai`/`httpx`/`fastapi`/`python-dotenv`，且 `start.sh` 兜底的系统 `python3` 未装 `requests`）与 `worker_qwen.py:29` 单锁机制实测（`RTF ~0.42x`） | 支撑 `R01`、`R03`、`R09`，跨 `.venv_qwen` 与系统 `python3` 零新增依赖兼容 macOS 代理，避免并发抢锁与提前调用 `stop()` 截断音频 |
| 工程默认 | 大模型默认推理参数取 `temperature=0.8`、`max_tokens=2048`、`timeout_s=30`、`max_segments=6`、`ja_max_chars_hint=100`；前端对话日语 TTS 传 `max_new_tokens=520`（约 `41.6s` 音频余量）；播毕后字幕停留约 `3.5s` 淡出；单段 TTS 失败降级时字幕停留约 `1.8s` | 支撑 `1~6` 段丰满双语 JSON 不被截断、`80~100` 字日语长句合成不丢尾音及桌宠自然阅读时长（均可在配置中调整） | 影响 `R02`、`R04`、`R05`、`R08`、`R10`、`R13` 的默认时间与容量参数，不改变核心状态机逻辑 |
| 待验证 | 实施与验收阶段用户是否已在本地环境变量或 `Megumin_Live2D_Studio/.env` 中填入真实有效的 `DEEPSEEK_API_KEY` | 启动前检查环境变量与 `.env`；未提供密钥时使用 `provider="mock"` 与本地 OpenAI 兼容 HTTP 桩完成 `AC01..AC17` 确定性自动化验收，提供密钥后按 `doc/task1/runbook.md` 执行真实 DeepSeek 联调 | 不阻塞实施与离线全量验收；真实密钥用于补充线上 `deepseek-chat` 多段长句与单/多情绪动态实测证据 |
| 待验证 | 真实 `deepseek-chat` 在多轮连续对话下偶发输出超过 `100` 字超长单段日文、夹带括号动作词或返回空白字符（`U+0020`）的实际比例 | 线上真实密钥对话采样与后端重试日志统计 | 已由 `R04`、`R05`、`R08`、`R12`（围栏/空白剥离、括号清理、超 `6` 段截断、TTS `max_new_tokens=520` 余量、单次自动重试与安全纯文本降级）完整兜底，不阻塞主链路 |
