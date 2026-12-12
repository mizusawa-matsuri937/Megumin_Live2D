# 2026-12-10 · 基线工作台验收与 Task 1 对话接入规划 交接

- 当前范围、阶段与完成项：
  - **基线阶段（已完成并实测通过）**：建成单源统一工作台 `Megumin_Live2D_Studio/`，打通精修红魔校服版惠惠 Live2D 模型（`Megumin_School_Outfit`）、本机 Apple MLX Qwen3-TTS（`8bit/6bit/bf16` 热切、`0.32s/0.50s/0.80s` 极速吐字 NDJSON 流式与整句 WAV）与 `wlipsync@1.3.1` WASM/AudioWorklet 四轴元音口型同步（含 `FFT` 频谱质心兜底与 `RMS` 基线对照）。
  - **工作区清理（已完成并复验）**：先将试音样本解耦拷贝至 `Megumin_Live2D_Studio/assets/demo_CN04_excited.wav`（`426,284` 字节），再清理已确认无用的对比/评估样本目录 `Megumin_Samples_Compare/`、`Megumin_Samples_Qwen3/` 及散落 `.DS_Store`/`__pycache__`（释放约 `205 MB`），全部原始语料、训练数据集、压缩包与其他模型保持分毫不改。
  - **Task 1 规划阶段（本轮交付，待实施代码）**：完成 `doc/task1/` 下的结构化大模型对话方案（`spec.md`、`design.md`、`tasks.md`、`checklist.md`、`runbook.md`）与项目工作流底座（`README.md`、`doc/project-config.md`），尚未改动 Task 1 业务代码。

- 已有改动、分支与提交：
  - 当前根目录 `/Users/aqua_night/codex_project/Megumin_Live2D` **未初始化 Git 仓库**（无 `.git`），按 `doc/project-config.md` 策略保持工作区文件落盘与 `doc/handoffs/` 归档。
  - 新增/维护目录：`Megumin_Live2D_Studio/`（`server.py`、`start.sh`、`index.html`、`style.css`、`js/{live2d-stage,tts-audio-bus,lipsync-engine}.js`、`vendor/*`、`assets/demo_CN04_excited.wav`）、`README.md`、`doc/`。
  - 只读目录核验零污染：`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`（仅复用运行中的 `:18761` Worker 日志）、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`*.zip` 均未修改。

- 验收与证据：
  - **宿主机全链路集成与 Chrome 视觉/口型实测（`2026-12-10`，`1440×900`）**：
    - 后端 API：`server.py`（`:8790`）成功复用 `:18761` MLX Worker；`POST /api/qwen/precision` 在 `6bit`（`1.22s`，`2756.7 MB`）与 `8bit`（`1.23s`，`3144.0 MB`）间热切正常；`POST /api/synth/qwen/stream`（`0.32s` 块长）实测 `ttfa_s: 0.138s`、`rtf: 0.418`（`24000 Hz` PCM16 NDJSON）；`POST /api/synth/qwen` 实测 `X-RTF: 0.456`。
    - 浏览器与口型遥测：控制台错误 `0`、网络失败 `0`；`engine === "wlipsync"` 且 `wlipsyncReady === true`（48 kHz `AudioContext` 实时 WASM `AudioWorklet`）；8.16s 长句流式播报（`TTFA 0.28s`、`RTF 0.43x`）期间 `PARAM_MOUTH_OPEN_Y` 动态范围 `0.0000..0.9324`（`std 0.2610`），`PARAM_MOUTH_FORM_01` `-0.6670..+0.9014`，`PARAM_MOUTH_SCALE` `-0.4683..+0.6862`，`PARAM_MOUTH_SCALE_Y` `-0.4558..+0.5688`，实时触发 `A/E/I/O/U` 五类主元音；发声期间 `PARAM_MOUTH_01=1 / PARAM_MOUTH_02=0` 成功规避 `00_Anger_02` 静态嘴型陷阱，播报结束后平滑归零（`OPEN_Y=0, blendWeight=0`）。
  - **清理后标准库进程内契约复验（`2026-12-10`）**：`python3 -m py_compile Megumin_Live2D_Studio/server.py` 与 `bash -n Megumin_Live2D_Studio/start.sh` 通过；`GET /api/demo_sample` 返回 `200`（`audio/wav`、`X-Sample-Name: demo_CN04_excited.wav`、`426,284` 字节）；`GET /api/model` 返回 `200`（`Megumin_School_Outfit`，19 动作、9 表情）；全目录 `grep` 确认零残留 `Megumin_Samples_Compare` 引用。

- 已作决定：
  1. **零新增 Python 依赖与按主机名回环/外网代理分流**：`.venv_qwen` 由 `uv` 构建（无 `pip`、未装 `openai`/`httpx`/`fastapi`/`python-dotenv`），而 `start.sh` 兜底的宿主机 `python3`（`3.14.6`）亦无 `requests`，因此 Task 1 的 OpenAI 兼容 LLM 客户端与 `.env` 解析（支持 `LLM_ENV_FILE` 覆盖，按请求动态求值且不污染 `os.environ`）全部采用 100% Python 标准库 `urllib.request` + `json` 实现；出站 HTTP/HTTPS 按目标主机名分流——回环目标（`127.0.0.1`、`localhost`、`::1`，覆盖 `:18761` TTS Worker、本地测试桩与本地 Ollama）走 `ProxyHandler({})` 直连绕过系统代理，非回环外部域名（如 `api.deepseek.com`）走默认 `urllib.request.urlopen` 继承宿主机代理配置。
  2. **适配单锁 MLX Worker 的混合流水线预取**：`worker_qwen.py` 内部由单把 `threading.Lock()` 串行保护。Task 1 多段（1~3 段）日语播报采用「第 0 段走 `/api/synth/qwen/stream` 抢 ~0.25s 首字开口 → 第 0 段 HTTP 流收到 `done`（此时 Worker 锁已释放，而浏览器 Web Audio 仍在继续播放剩余约 55% 时长）立刻后台发起第 1 段 `/api/synth/qwen` 整句合成并 `decodeAudioData`（禁止调用 `stop()`）→ 等第 0 段真实播放结束（`onended`）无缝切换第 1 段情绪/字幕并零间隙播放已解码 `AudioBuffer`，同时预取第 2 段」。
  3. **真实 Live2D 8 情绪幂等映射与播后复位**：`Megumin_School_Outfit` **无 `.exp3.json` 文件**，且 `00_Surprise_01`/`00_Excite_01`（含 `EYE_TWINKLE_01` 星光眼）自带动态眼部曲线，若强叠其余 8 组含 `37~38` 条面部参数的静态 `20_Expression_*` 快照会覆盖动态眼部效果（仅单参数 `20_Expression_Eye_01` 的 `PARAM_LIGHT` 可安全叠加在 `excited` 上）。因此在 `Megumin_Live2D_Studio/config/emotion_map.json` 中将 `neutral/happy/proud/angry/sad/shy/surprised/excited` 映射到实测存在的 `00_*` 动作与按需快照，并在 `MeguminLive2DStage` 新增**幂等** `applyEmotion`（严禁在多段队列中调用翻转式的 `toggleExpressionOverlay`），末段播完自动复位 `neutral`（`00_Wait_01` + `clearOverlays()`）。
  4. **借鉴 `Open-LLM-VTuber` 核心解耦模式并剔除重型反模式**：采纳其无状态 `OpenAICompatibleLLM` 配置化抽象、`{ja, zh, emotion}` 三通道分段容错（单段 TTS 失败时保留字幕与情绪停留约 1.8s 不卡死队列）、单调递增 `turnId` + `AbortController` 打断围栏、以及面向未来长期记忆扩展的 `MemoryStore` 10 轮滑动窗口接口；明确拒绝引入 FastAPI/WebSocket 重写、后端 `pydub` 1D 音量口型及非 MIT 前端代码。
  5. **双模式 UI 共存与离线确定性可测性**：右侧面板并存 `💬 AI 对话模式` 与 `🎙️ 直接配音模式`，完整保留既有 Qwen3 精度/极速吐字/超参、`wLipSync/FFT/RMS` 控制及全部 12 个既有 `window.__MEGUMIN_STUDIO__` 钩子；同时内置确定性 `mock` LLM 提供方，确保无外部 API Key 时也能端到端验证多段情绪切换、流水线预取、用户打断与口型同步。

- 环境与运行入口：
  - 工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`（macOS `arm64`，`zsh`）
  - 启动服务：`./Megumin_Live2D_Studio/start.sh`（Web 网关 `http://127.0.0.1:8790/`，Qwen3 MLX Worker `http://127.0.0.1:18761`）
  - Task 1 专项运行、Mock 离线复现、真实 `DEEPSEEK_API_KEY` 配置与故障恢复见 [doc/task1/runbook.md](../task1/runbook.md)

- 遗留问题与下一步：
  1. 新会话接手后先核对 `doc/task1/{spec,design,tasks,checklist}.md` 的 `AC00` 计划一致性与工作区实际文件。
  2. 检查用户是否已在环境变量或 `Megumin_Live2D_Studio/.env` 中填入真实 `DEEPSEEK_API_KEY`：先用 `mock` 模式跑通确定性多段/异常/打断自动化验收，若存在真实密钥则追加 DeepSeek 线上实测并如实分离记录证据。
  3. 按 `doc/task1/tasks.md` 顺序连续实施并验证 `T1-01` 至 `T1-06`，完成后更新 `README.md` 并新增下一份交接记录。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)
  - Task 1 方案与运行手册：[doc/task1/spec.md](../task1/spec.md)、[doc/task1/design.md](../task1/design.md)、[doc/task1/tasks.md](../task1/tasks.md)、[doc/task1/checklist.md](../task1/checklist.md)、[doc/task1/runbook.md](../task1/runbook.md)
  - 关键待增量改造源码：[server.py](../../Megumin_Live2D_Studio/server.py)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)、[lipsync-engine.js](../../Megumin_Live2D_Studio/js/lipsync-engine.js)
