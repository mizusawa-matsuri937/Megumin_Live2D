# L3 看视频系统音频字幕助攻与本集桥段记忆实施与验收（Step 2）

> 历史交接的公开版。路径以示例目录表示，本机附件未上传。当前状态见[同步说明](README.md)。

2026-12-25 · 实施完成 · [原规划方案](2026-12-25-l3-video-audio-plan.md) · [前序 Step 1 实施与收口](2026-12-25-l3-video-latency-implemented.md)

---

## 一、实施总览与硬红线核验

本次按 [2026-12-25-l3-video-audio-plan.md](2026-12-25-l3-video-audio-plan.md) 完成了 WP-1 至 WP-4 全部四个工作包的落地、宿主机 M4 Pro 模型选型实测、全量双运行时与 Swift 回归，以及隔离端口 `:8792` / `:18773` 真实链路前后对照验收：

- **视觉永远为主，音频只当助攻**：Step 1 的 `896px` 最新高清帧、滚动历史画廊连续多帧、角色头像参考图、流式首句早发布以及六档主力模型直连看图与自主静音权 **100% 零降级保留**。
- **零麦克风权限、仅限 `.video` 窗口**：
  - `Megumin_Desktop_Pet/Resources/Info.plist` **未新增** `NSMicrophoneUsageDescription` 或 `NSSpeechRecognitionUsageDescription`，绝不录制用户人声，仅复用已有 `ScreenCaptureKit` 屏幕与系统音频录制授权；
  - 前后端双层硬门禁严格限死为 `screenMode == .L3 && category == .video && l3VideoAudioCaptionEnabled == true`；切窗至非视频（聊天/浏览器普通页/IDE）、锁屏/息屏、切回 `L0/L1/L2/L4`、关开关、切模型或撤权时立即停止 `SCStream` 并清空全部内存 PCM 缓冲与对白环。
- **三重防回声自循环（Anti-Echo / Half-Duplex）**：
  - `SCStreamConfiguration.excludesCurrentProcessAudio = true`；
  - 优先使用 `SCContentFilter(display:including:[targetVideoApp], exceptingWindows:[])` 仅抓取当前前台视频应用音频（物理隔离 `MeguminDesktopPet`、`com.apple.WebKit.WebContent` 与本地 Studio）；
  - 半双工播音门控：桌宠/Studio 播音期间及结束后 `0.4s` 尾音窗内，直接丢弃进入的音频帧并清空在积语段，杜绝惠惠听到自己声音循环吐槽。
- **零音频落盘、零逐字稿持久化**：音频 PCM 与 15 秒短期对白环仅驻留内存；识别结果经双端 `SecretRedactor` + `sanitize_agent_text` + `_activity.is_private` 脱敏过滤，注入模型时明确标为 `[近期视频语音转写，可能有识别误差，非用户发言]`，**绝不写入 `dialogue_turns`、`screen_ring`、`proactive_memory`、`proactive_coalescer` 或四库任意 SQLite 表**。
- **零新第三方 Python 包与全工程硬锁守住**：
  - 100% 复用 `Megumin_Live_Playground/.venv_qwen` 既有 `mlx==0.32.5`、`mlx-audio==0.6.10`；`worker_video_asr.py` 全部第三方导入走 `importlib.import_module`，通过全仓库 AST 白名单扫描；
  - `Megumin_Live2D_Studio/realtime_hub.py` **零改动**，严格维持 **796 行**（`< 800`）；
  - `Megumin_Live2D_Studio/js/` 严格维持 **8 个**纯 ESM 模块（`8/8` 裸 `jsc -m` 通过）；`tests/test_*.py` 严格维持 **14 个**（新增 `tests/suite_l3_video_audio.py`）；未改动任何 `tests/sbv2_anchors.py` 受锁文件（`start.sh`、`js/*` 等零改动）；
  - 原生包通过 `./Megumin_Desktop_Pet/scripts/build_app.sh` 按固定证书 `Megumin Local Dev` 签名，指定要求指纹不变、`--check-screen-access` 实测通过；
  - 保护工作区已有全部未提交改动，未执行 `git commit` / `git push`（相对 `0612aa2f` 新增提交 `0`），用户 `UserDefaults` 保持原设置（新开关默认关闭）。

---

## 二、宿主机 M4 Pro 本地 ASR 模型选型实测基准

在宿主机 Apple Silicon M4 Pro（24 GB 统一内存，`Megumin_Live_Playground/.venv_qwen` Python `3.12.14`）上，使用同一组 10 段 16kHz mono 测试集（3 段真实中文动画对白 `3.5s`、3 段真实日语动画对白 `3.5s`、2 段叠加 +3dB 强合成多声部 BGM 对白、1 段 `3.0s` 纯强 BGM、1 段 `2.5s` 纯静音底噪）对内置 `silero-vad`、`SenseVoiceSmall` 与 `whisper-large-v3-turbo` 进行同口径实测：

| 候选模型 | 热加载耗时 | 3.5s 语音段均耗时 / p95 | Metal 活跃 / 峰值显存 | 卸载后 Metal | 中日 +3dB 强 BGM 样本表现 | 纯强 BGM / 纯静音（裸跑无前置 VAD） |
|---|---:|---:|---:|---:|---|---|
| **`mlx-community/silero-vad`** *(前置 VAD 门控)* | `1.30 s` | **`13.8 ms`** / `14.6 ms` | **`2.1 MB`** | `0.0 MB` | 8/8 含人声与 +3dB 强 BGM 段全部精准检出 | 纯强 BGM `speech=0.00s`、纯静音 `speech=0.00s`（**100% 拦截**） |
| **`mlx-community/SenseVoiceSmall`** *(择优默认)* | **`0.50 s`** | **`20.2 ms`** / `20.6 ms` | **`893.3 MB`** / **`987.4 MB`** | **`0.0 MB`** | 中日对白 +3dB 强 BGM 稳健识别（如 `太好啦，今天天气真不错。`、`ちょっと待ってくださいわが爆裂魔王。`），自带 `event=BGM/Speech` 与情绪标签 | 裸跑出单字 `'The.'` / `'그.'`，经前置 Silero VAD + 后置过滤 **100% 拦截** |
| **`mlx-community/whisper-large-v3-turbo`** *(环境变量可切)* | `16.97 s`\* | `1025.1 ms` / `1049.3 ms` | `1543.3 MB` / `2348.1 MB` | `0.1 MB` | 动漫专有名词略微更细（`爆裂魔法`），但比 SenseVoice 慢 **50.7×**、峰值显存多占 **1.36 GB** | 裸跑出 `'Bye.'` / `'you'`，经前置 Silero VAD + 后置过滤 **100% 拦截** |

> \*实机排查记录：本机原 `~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo` 仅含 `4 KB` 的 `refs/main`，首次测试时由 HF Hub 拉取权重，并实测发现该社区仓库不含 `preprocessor_config.json`，会导致 `mlx_audio.stt.load()` 报 `Processor not found`。已在 `worker_video_asr.py:_default_stt_loader` 中内置 `openai/whisper-large-v3-turbo` 的 `WhisperProcessor` 自动兜底加载（`VIDEO_ASR_WHISPER_PROCESSOR` 可配），确保用户通过 `VIDEO_ASR_MODEL=mlx-community/whisper-large-v3-turbo` 切换时开箱即用。

**选型结论**：默认采用 **`mlx-community/SenseVoiceSmall` + `mlx-community/silero-vad`**（端到端单段转写仅 **~34–59 ms**、Metal 峰值仅 **~987 MB**、冷启动懒加载仅 **0.50–1.8s**、卸载归 `0.0 MB`），并支持通过 `VIDEO_ASR_MODEL`、`VIDEO_ASR_VAD_MODEL`、`VIDEO_ASR_IDLE_UNLOAD_S` 等环境变量随时切换。

---

## 三、模块级改动清单

### WP-1：独立轻量视频 ASR Worker 与 Studio 托管
- 新建 [`Megumin_Live2D_Studio/worker_video_asr.py`](../../Megumin_Live2D_Studio/worker_video_asr.py)：
  - 独立回环进程（默认 `127.0.0.1:18763`，绝不与 `:18761` Qwen3-TTS 或 `:18762` SBV2 抢锁），`daemon_threads = True` + `SIGTERM`/`SIGINT` 优雅退出卸载；
  - 严格安全门禁：全接口校验回环 `Host` 正则（`403`）、拒绝 `Transfer-Encoding: chunked`（`413`）、`512 KiB` 请求体硬上限（`413`）、`Content-Type` 白名单（`application/json` / `application/octet-stream` / `audio/pcm` / `audio/l16`，否则 `415`）；
  - 单推理线程 + 最新优先有界队列（默认上限 `2`，积压时自动淘汰最旧待识别段并返回 `dropped_reason: "queue_superseded"`）；
  - 默认懒加载（`VIDEO_ASR_PRELOAD=0`，空载 RSS 仅 `25.4 MB`）+ 连续闲置自动卸载（默认 `300s`，回收 STT/VAD 权重并调用 `gc.collect()` 与 `mlx.core.clear_cache()`）；
  - 三道抗 BGM 幻觉防线：① 静音预检（`<0.25s` 或 RMS `<0.004` 不唤醒模型直接跳过）+ Silero VAD（`<0.22s` 有效人声跳过、±150ms 裁剪有效语音区间，离线时平滑退回 RMS/ZCR/包络调制检测）；② 模型参数抑幻觉（SenseVoice `nospeech`/短 `BGM` 丢弃；Whisper 禁用 `condition_on_previous_text`、`temperature=0.0`、`no_speech_threshold=0.6`、`compression_ratio_threshold=2.2`、`logprob_threshold=-1.0`）；③ 中/日/英/韩片尾字幕组幻觉短语、复读循环与纯符号/单字噪音后置清洗，严禁打印音频字节或转写文本。
- 修改 [`Megumin_Live2D_Studio/server.py`](../../Megumin_Live2D_Studio/server.py)：
  - 新增 `VIDEO_ASR_STATE`（模块导入时 `port: None`）、`fetch_video_asr_health()`、`ensure_video_asr_worker()`（校验与 Studio/`:18761`/`:18762` 端口冲突、优先复用外部健康 Worker、按需拉起 `.venv_qwen` 进程并严格剥离全部 6 项 `_WORKER_STRIPPED_ENV_KEYS`、仅回收自有句柄），并在 `GET /api/status` 暴露 `"video_asr"` 状态。

### WP-2：macOS 原生视频音频流、防回声门控与黄金节拍触发
- 新建 [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/VideoAudioCaptionEngine.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/VideoAudioCaptionEngine.swift)：
  - `SystemVideoAudioCaptureProvider` 基于 `ScreenCaptureKit` `SCStream` 采集 `16kHz mono` 系统音频（`excludesCurrentProcessAudio = true`，优先按前台视频应用构建 `SCContentFilter(display:including:[targetApp], exceptingWindows:[])` 隔离桌宠及 WebKit 渲染进程音频）；
  - `VideoAudioCaptionEngine` Actor 实现范围硬门禁、窗口身份追踪（`generation`/`bundleId`/`appName`/`windowTitleHash`）、半双工播音防回声门控（播音期间及结束后 `0.4s` 尾音窗内丢帧并重置语段）、轻量端侧 RMS 静音切段（`1.2s–4.0s`，`0.25s` 前滚缓冲，`0.35s` 静音冲刷）、晚到防串窗校验、`SecretRedactor` 脱敏与 15 秒 / 6 句 / 320 字纯内存对白环；
  - `LocalVideoASRClient` 异步请求 `127.0.0.1:18763/transcribe`（失败静默降级为纯视觉 L3）。
- 修改 [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)、[`ScreenPerceptionEngine.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[`StatusBarController.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)、[`PetAppDelegate.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)：
  - `ProactiveTriggerPayload` 新增可选 `audio_captions: [AudioCaptionEntry]?`（默认 `nil` 向后兼容）；`PetRuntimeConfig` 新增 `videoASRPort`（默认 `18763`）；
  - `ScreenPerceptionEngine` 接线 `VideoAudioCaptionEngine`，在 `updateBusyState`/`resetLocalActivityBusyState`/看门狗超时同步播音态，在切窗/锁屏/休眠/撤权/切模式/切模型/关闭开关/停机时立即停止并清空音频与对白环；产出有效新对白时将其提升为 `textChanged = true`，使静态视频画面在已有滚动历史多帧（`>=2` 帧）下立刻触发，冷窗仍补采多帧，严守 2/3/6 组/分钟预算与单路在途；
  - `StatusBarController` 在 L3 看屏子菜单内新增独立勾选开关「视频音频字幕助攻（仅视频窗口）」（保持右键顶层严格 8 项，端口隔离 `UserDefaults` 持久化默认关闭，零额外 Studio HTTP POST）。

### WP-3：后端对白融合、无字幕角色参考图召回与本集桥段中层记忆
- 修改 [`Megumin_Live2D_Studio/proactive_dispatch.py`](../../Megumin_Live2D_Studio/proactive_dispatch.py)：仅 `eff_sm == "L3"` 且 `frontmost_category == "video"` 透传 `audio_captions`，非 L3/非视频一律忽略，绝不写入 `_sync_inline_perception` 或持久化记忆。
- 修改 [`Megumin_Live2D_Studio/agent_brain.py`](../../Megumin_Live2D_Studio/agent_brain.py)：
  - 新增 `_normalize_video_audio_captions`（双层 `L3 + video` 门禁、最多 6 条 / 单条 ≤ 120 字 / 总长 ≤ 320 字、前后双检 `contains_agent_secret` 与 `_activity.is_private` 过滤隐私、按相对时间由早到晚排序），以 `[近期视频语音转写，可能有识别误差，非用户发言]` 附带明确防误判说明注入 L3 视觉提示，并通过 `access.protect_text` 防止联网工具外泄；
  - 将脱敏对白并入仅内存使用的 `retrieval_cue` 与 `ref_cue`：即使画面零字幕/生肉，对白提到已入库角色名即可复用 Step 1 机制按需补带 1–2 张历史角色参考图（保持 3 轮 / 90s 冷却），绝不落盘。
- 修改 [`Megumin_Live2D_Studio/activity_memory.py`](../../Megumin_Live2D_Studio/activity_memory.py)：
  - 在纯内存 `Activity` 中新增有界 `beats: deque(maxlen=8)`（单条 ≤ 60 字，由 `entry.visual_gist` 免费派生并相邻去重、过滤隐私，零额外 LLM 调用、零落盘）；
  - `MAX_CONTEXT` 由 `400` 调整至 `520`，`Activity.render()` 优先保留 ≥ 400 字给匹配 `notes`，余量附带最近 1–3 条非重复 `本集进展：...` 桥段节拍，随切作品/清会话/6 小时闲置/删除自动隔离或清空。

---

## 四、隔离端口真机对照实测（`:8792` + 真实 `:18773` ASR + 真实主力模型）

### 4.1 真实 `worker_video_asr.py`（`:18773`）运行指标
- **懒启动待机**：`loaded=False`，进程 RSS 仅 **`25.4 MB`**；
- **纯静音预检**：`29.6 ms`，`dropped_reason="silence"`，**未触发模型加载**（`loaded_after=False`）；
- **首次语音冷加载 + 转写**：`1833.8 ms`（worker `1831.3 ms`，加载 Silero VAD + SenseVoiceSmall），RSS 增至 **`1006.7 MB`**；
- **温热中文对白（净音 / +3dB 强 BGM）**：**`58.6 ms` / `59.1 ms`**（含本地 HTTP 往返），识别为 `'快看安娜小新暗影领主其实就藏在石桥下面，快用翠绿光柱反击。'`；
- **温热日语对白（净音 / +3dB 强 BGM）**：**`46.0 ms` / `45.1 ms`**，识别为 `'リナさん気をつけて、影の王は石橋の下に潜 んで、います。'`；
- **温热纯强 BGM（无台词）**：**`13.8 ms`**，`speech=False`，`dropped_reason="vad_no_speech"`，`text=""`；
- **主动/闲置卸载（`POST /unload`）**：`loaded=False`，RSS 回落至 **`111.7 MB`**（Metal 显存归 `0.0 MB`）。

### 4.2 纯视觉无字幕 vs 视觉 + 真实 ASR 音频助攻（同组静态 `896×504` 三帧 + 已入库角色参考图 + 3 条 `beats` 桥段）

| 模型 / 语种场景 | 通道模式 | 实际发图数 & 角色参考图 | 总 Token（输入 / 图片） | 耗时 | 实测模型输出（均未误当用户发言） | 效果对比 |
|---|---|---|---:|---:|---|---|
| **GPT-6.1 Terra · 中文 +3dB BGM** | 纯视觉无字幕 | 3 帧（参考图 `False`） | `2249`（`1997` / —） | 5593 ms | `啊，安娜旁边有一道绿光。接下来她会怎么行动呢？` | 仅见静态画面，不知桥下伏兵反转 |
| **GPT-6.1 Terra · 中文 +3dB BGM** | **视觉 + 真实 ASR** | **4 帧（自动召回 `安娜` 参考图 `True`）** | `2418`（**+169** / `+7.5%`） | 10600 ms\* | **`敌人在桥下吗？安娜，小心啊！`** | **精准接住桥下反转 + 自动补带参考图喊名** |
| **GPT-6.1 Terra · 日语生肉 +3dB BGM** | 纯视觉无字幕 | 3 帧（参考图 `False`） | `2236`（`1997` / —） | 4034 ms | `莉娜身边的绿光还在呢。` | 未听懂生肉伏笔 |
| **GPT-6.1 Terra · 日语生肉 +3dB BGM** | **视觉 + 真实 ASR** | **4 帧（自动召回 `リナ` 参考图 `True`）** | `2413`（**+177** / `+7.9%`） | 4364 ms | **`影之王在桥下……？莉娜，请小心！`** | **秒懂生肉日语对白「影の王は石橋の下に潜んでいます」并精准提醒** |
| **Gemini 3.8 Flash · 中文 +3dB BGM** | 纯视觉无字幕 | 3 帧（参考图 `False`） | `2783`（`2645` / img `1628`） | 3870 ms | *(静默 `segments: []`)* | 静态画面直接错过高能台词 |
| **Gemini 3.8 Flash · 中文 +3dB BGM** | **视觉 + 真实 ASR** | **4 帧（自动召回 `安娜` 参考图 `True`）** | `3169`（**+386** / img `+256`） | **2742 ms** | **`要来了……！瞄准桥底下啊！`** | **原本静默错过的反转当场精准接梗** |
| **Gemini 3.8 Flash · 日语生肉 +3dB BGM** | 纯视觉无字幕 | 3 帧（参考图 `False`） | `2869`（`2645` / img `1628`） | 3110 ms | *(静默 `segments: []`)* | 静态生肉静默 |
| **Gemini 3.8 Flash · 日语生肉 +3dB BGM** | **视觉 + 真实 ASR** | **4 帧（自动召回 `リナ` 参考图 `True`）** | `3131`（**+262** / img `+256`） | 4416 ms | 首轮实测：`藏在桥底下……！？不留神的话会从脚下袭来哦！`；次轮自主静默 `[]` | 保留模型自主静默权，且开口即命中桥下反转 |

> \*注：OpenAI 单次 10.6s 为云端单请求尾延迟抖动（同模型另三次请求均在 4.0–5.6s）；Token 增量中约 `+256` img tokens 来自按需补带的 1 张角色参考图（且受 3 轮/90s 冷却约束，非每轮附加），音频对白文本自身仅增加约 **+130 tokens**。全部请求落库并 flush 后扫描隔离四库及 `-wal`/`-shm`，确认 **零音频字节、零逐字稿持久化**（`zero_persistence_ok: true, leaked: []`）。另观察到中文 TTS 合成同音字（如“莉娜”在 `Tingting` 合成音中被识别为“丽娜”）会导致精确字面名召回失效，而日语片假名（`リナ`）及非同音中文名（`安娜`）命中率稳定。

---

## 五、全量自动化测试、签名构建与完整性审计结果

| 验证项 | 运行环境 / 工具 | 结果 |
|---|---|---|
| Python 全量 `test*.py`（14 份） | `.venv_qwen` Python `3.12.14` | **235 / 235 OK**（67.0s） |
| Python 全量 `suite*.py`（含新增 `suite_l3_video_audio.py` 9 例） | `.venv_qwen` Python `3.12.14` | **233 / 233 OK**（39.1s） |
| Python 全量 `test*.py`（14 份） | 宿主机 Python `3.14.6` | **235 / 235 OK**（67.2s） |
| Python 全量 `suite*.py`（含新增 `suite_l3_video_audio.py` 9 例） | 宿主机 Python `3.14.6` | **233 / 233 OK**（38.1s） |
| 前端纯 ESM 模块语法检查 | 系统裸 `jsc -m`（8/8 `js/*.js`） | **8 / 8 OK**，0 危险 HTML API |
| Swift 全量 XCTest（含新增 `VideoAudioCaptionTests` 7 例） | `Xcode swift test`（macOS arm64） | **142 / 142 OK**（11.43s，0 警告） |
| 原生包固定证书重编签名 | `./Megumin_Desktop_Pet/scripts/build_app.sh` | **OK**（`source=pinned`，`cdhash=34e40d6154eb57e425c2f40d13570af3efc36649`，指定要求指纹保持 `76512b101aaca50817dddfbf59991d8ca03d9ae8`） |
| `Info.plist` 无麦克风权限核验 | `plutil -p ...Info.plist` | **OK**（无 `NSMicrophoneUsageDescription`，仅保留日历/提醒/录屏描述） |
| 录屏权限自检 | `open -n -g -W ... --args --check-screen-access` | **OK**（`SCREEN_CHECK captured width=128 height=82 varied=true`） |
| 工程红线核验 | `realtime_hub.py` / `test_*.py` / `js/*.js` / 端口 | `realtime_hub.py` **796 行**零改动；`14` 份 `test_*.py`；`8` 份 `js/*.js`；零隔离残留端口 |
| 正式四库完整性审计 | `PRAGMA integrity_check` + 字节扫描 | 四库全部 `integrity=ok`、表结构 `4+4+4+7` 完整、**0 条测试数据或逐字稿泄露**（注：会话期间原在线桌宠退出导致 `memory`/`agent_state`/`memory_ltm` 发生正常 WAL checkpoint，`activity_memory.sqlite3` 逐字节未变） |

---

## 六、未验证缺口与使用说明

1. **真实桌面视频播放器长时追剧与物理扬声器回声**：本次 `SCStream` 音频流捕获路径已在编译期与模拟 `CMSampleBuffer` 注入单测中验证，防回声门控已在 `VideoAudioCaptionTests` 中验证，但尚未在用户真实桌面上长时间播放真实 B站/IINA 番剧并联合真实外放扬声器进行人工听音与跨小时内存稳定性观察；
2. **同音字人名召回局限**：本地离线轻量 ASR 对中文二次元译名可能出现同音替代（如“莉娜”→“丽娜”），此类情况可仍依赖视觉主通道与 `notes` 特征描述互补；若希望提高生僻专有名词识别率，可通过环境变量 `VIDEO_ASR_MODEL=mlx-community/whisper-large-v3-turbo` 切换模型（需权衡约 1s 单段延迟与额外 ~1.36 GB 峰值显存）；
3. **启动与启用方式**：当前无残留隔离进程；原桌宠已退出且原 `UserDefaults` 设置保留。执行 `open Megumin_Desktop_Pet/build/MeguminDesktopPet.app` 启动新版桌宠后，在看屏菜单切换至 `L3`，按需勾选子菜单内的 **「视频音频字幕助攻（仅视频窗口）」** 即可启用（默认关闭，首次收到视频对白时自动懒加载本地 ASR，连续闲置 5 分钟自动卸载释放内存）。
