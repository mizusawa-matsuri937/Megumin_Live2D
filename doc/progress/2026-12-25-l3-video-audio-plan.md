# L3 看视频系统音频字幕助攻与本集桥段记忆计划（Step 2）

> 历史交接的公开版。路径以示例目录表示，本机附件未上传。当前状态见[同步说明](README.md)。

2026-12-25 · 接续 [Step 1 低延迟优化实施与收口](2026-12-25-l3-video-latency-implemented.md) · 可直接复制的执行提示词（本机留存）

> 参考开源思路：`LiveCC`（`showlab/livecc`，Video + Streaming ASR 时间轴交错）、`Scripta`（`thehwang/Scripta`，macOS `ScreenCaptureKit` 原生系统音频抓取）、`VideoChat-Online`（`MCG-NJU/VideoChat-Online`，金字塔中层剧情时间线），并复用本机 `Megumin_Live_Playground/.venv_qwen` 已装 `mlx-audio==0.6.10`（内置 `stt`/`vad`）。

---

## 一、目标、定位与核心红线

### 核心目标
在保持 Step 1 的**高清视觉主通道（896px 最新帧 + 滚动历史画廊连续多帧 + 角色头像参考图 + 流式首句早发布）100% 不降级**的前提下，为 L3 看视频模式增加**“听觉助攻”**（仅抓视频窗口系统音频、离线极速转写对白）与**“本集剧情桥段中层记忆”**，解决两类纯看画面无法根治的体验瓶颈：
1. **静态对白/高能台词不再慢半拍或漏梗**：画面变化不大但角色说出反转台词、搞笑梗、吐槽或喊出招式/人名时，VAD 句尾立刻触发看图 + 对白双输入，避免退避到 4 秒甚至错过；
2. **看图认人与理解剧情更准**：生肉或无字幕视频里喊出角色名时，台词立刻作为本地内存检索线索触发 `activity_library` 的历史角色参考图召回，实现“听到名字 + 看到人脸 + 对照参考图”三位一体。

### 不可突破的硬约束与隐私红线
1. **视觉永远为主，音频只是助攻**：绝不用纯音频替代图片，每次看视频主动触发仍携带 896px 最新高清帧与连续多帧前情序列；模型仍完全自主决定吐槽或返回 `segments: []` 安静观察。
2. **零麦克风、仅限 `.video` 窗口**：
   - **严禁启用或申请麦克风权限**（不加 `NSMicrophoneUsageDescription`，绝不录用户人声），仅复用已有的 `ScreenCaptureKit` 屏幕与系统音频录制权限；
   - **严格限死范围**：仅在 `screenMode == .L3 && category == .video && videoAudioAssistEnabled == true` 时抓取音频；绝不对微信/飞书/Zoom/会议/通话/社交/IDE/普通网页抓系统音频；
   - 切窗到非视频、锁屏/息屏、切回 L0/L1/L2/L4、关闭菜单开关、撤权时，**立即停止音频流并清空内存 PCM 缓冲与短期对白环**。
3. **绝对防回声自循环（Anti-Echo / Half-Duplex Gate）**：
   - `SCStreamConfiguration.excludesCurrentProcessAudio = true`；
   - 尽量按当前前台视频应用/窗口构建 `SCContentFilter` 隔离音频源，同时显式排除 `MeguminDesktopPet`（及 WebKit 渲染进程）与本地 Studio 播放；
   - **半双工播音门控**：桌宠/Studio 播音期间（`isSpeaking` / `audio_playing`）以及播音结束后约 `400ms` 尾音保护窗内，**直接丢弃采集到的系统音频帧、不送 ASR、不写入对白环**，彻底杜绝惠惠听到自己声音循环吐槽自己。
4. **零音频落盘、零逐字稿持久化**：
   - 音频 PCM 只在内存中流转，严禁写磁盘、写日志或入库；
   - 识别出的对白文本严格经 `SecretRedactor` + `sanitize_agent_text` 脱敏，仅驻留最近 **12～15 秒**的短时内存对白环，随本轮请求作为上下文发送，**绝不落盘进任何 SQLite 数据库**，也不作为用户证词污染 `dialogue_turns`。
5. **零新第三方 Python 包 & 工程红线**：
   - 宿主机 `.venv_qwen`（Python 3.12.14）已预装 `mlx==0.32.5`、`mlx-audio==0.6.10`（内置 `mlx_audio.stt.models.{sensevoice,whisper,qwen3_asr}` 与 `mlx_audio.vad.models.{silero_vad,fsmn}`）、`numpy`、`scipy`、`soundfile`，且 `~/.cache/huggingface/hub` 已有 `models--mlx-community--whisper-large-v3-turbo`；
   - `server.py` 及 Studio 网关继续保持 100% Python 标准库；新增的独立 ASR Worker 参照 `worker_sbv2_jp.py` 使用 `importlib.import_module` 延迟加载 `mlx_audio`/`numpy`，**确保旧测试的 AST 白名单扫描全绿**；
   - `realtime_hub.py` 严格保持 **`< 800` 行**（零改动维持 796 行）；`js/` 严格保持 8 个纯 ESM 模块；保护工作区既有未提交改动与正式四库；原生包沿用固定证书 `Megumin Local Dev` 签名构建。

---

## 二、系统架构与数据流

```text
[仅 L3 + .video + 音频助攻开关开启]
前台视频应用音频 ──(macOS ScreenCaptureKit SCStream, excludesCurrentProcessAudio=true)──>
  Swift Audio Ring (16kHz mono PCM, 内存) ──[半双工防回声门控 + 轻量能量/静音切段 1.5~4s]──>
  本地回环 POST 127.0.0.1:18763/transcribe (仅本机, 懒加载/闲置自动卸载)
  ──> worker_video_asr.py (.venv_qwen + mlx-audio VAD + STT + 抗 BGM 幻觉过滤)
  ──> 返回脱敏短对白 + 相对时间戳
  ──> Swift 维护最近 12~15s 内存对白环 (cut/lock/L0/非video 秒清)
        ├─ (A) 黄金节拍触发：VAD 产出有效新对白 + 预算充足 → 附带滚动历史多帧 + 896px 最新帧 + 短期对白环 1 次合并 HTTP 发给 Studio
        └─ (B) 视觉突变触发：同样附带最近 12~15s 对白环一起发给 Studio
  ──> Studio 后端 (proactive_dispatch + agent_brain)：
        ├─ 对白文本并入本轮内存 local_hint → 命中有头像的角色名时按需补带历史角色参考图
        ├─ 按时间戳将 `[近期视频对白]` 与多帧高清画面并列喂给当前主力模型（继续走 Step 1 首句流式早发布）
        └─ activity_memory.py 维护有界「本集桥段中层时间线」（内存派生，不加额外整理调用）
```

---

## 三、模块级实施工作包（WP-1 至 WP-4）

### WP-1：本机独立轻量视频 ASR Worker（`worker_video_asr.py`）与模型基准选型

**新建/修改文件**：
- 新建 `Megumin_Live2D_Studio/worker_video_asr.py`（参照 `worker_sbv2_jp.py` 428 行精炼范式，纯标准库 HTTP + `importlib.import_module` 动态加载 `mlx_audio`/`numpy`）
- 修改 `Megumin_Live2D_Studio/server.py`（按需懒启动/托管生命周期、`/api/status` 暴露状态、剥离 6 个 LLM API Key 环境变量、仅回收自有句柄）

**关键设计**：
1. **模型选型实测优先（零猜测）**：
   - 先在宿主机 M4 Pro 用 `Megumin_Live_Playground/.venv_qwen/bin/python` 对 2 个内置候选做同口径对比（测中日双语动漫对白 + 强 BGM 背景音 + 纯音乐静音段的**单段 2–3s 推理耗时、常驻内存占用、准确率与 BGM 幻觉率**）：
     - 候选 A：本机已缓存的 `mlx-community/whisper-large-v3-turbo`（零下载，中日英质量高，但需测显存占用与 2s 音频延迟）；
     - 候选 B：`mlx_audio.stt.models.sensevoice`（SenseVoiceSmall，极小极快 ~50–80ms，原生中日英粤韩 + BGM/笑声感知，如本机可联网下载则对比，离线则平滑以本地已缓存模型为默认）；
   - 通过环境变量（如 `VIDEO_ASR_MODEL`、`VIDEO_ASR_PORT=18763`、`VIDEO_ASR_IDLE_UNLOAD_S=300`）可配置，不写死唯一路径。
2. **三道抗 BGM 幻觉与静音防线**：
   - 入口先过能量/VAD（`silero_vad` 或 `fsmn` 或轻量能量+过零门控）——无有效人声段直接 `{"ok": true, "text": "", "speech": false}`，0ms 跳过推理；
   - 推理参数压制幻觉（禁用无条件上一句 prompt 传染、设置 `no_speech_threshold` / 重复 n-gram 压缩检测）；
   - 清洗常见 BGM 幻觉短语（如纯音乐段误出的订阅/字幕组片尾词、单字无限复读），严格不输出原始音频或敏感文本到日志。
3. **资源与安全边界**：
   - 独立进程、独立端口 `127.0.0.1:18763`，**绝不与 `:18761` Qwen3-TTS 共用进程或线程锁**；
   - **默认懒加载 + 闲置自动卸载**：只有启用「视频音频字幕助攻」并收到首次 `/transcribe` 时才加载权重；连续闲置（默认 5 分钟）自动卸载释放 Metal 统一内存；
   - 单推理线程 + 队列上限（例如只保留最新 2 个待识别段，积压时丢弃最旧音频，绝不堆积过时台词）；
   - 回环绑定 + `Host` 正则校验 + `Content-Type` 与 body 大小硬上限（如 512 KB，对应 ≤16s 16kHz mono int16 PCM）+ 拒绝 `Transfer-Encoding: chunked` + `daemon_threads = True` 与优雅 `SIGTERM` 退出。

---

### WP-2：macOS 原生视频音频流抓取、防回声门控与黄金节拍触发（Swift）

**新建/修改文件**：
- 新建 `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/VideoAudioCaptionEngine.swift`（单一职责，解耦音频流、VAD 分段、半双工防回声与 12–15s 内存对白环，避免继续堆肥 `ScreenPerceptionEngine.swift`）
- 修改 `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`PetContracts.swift`、`StatusBarController.swift`、`PetAppDelegate.swift`

**关键设计**：
1. **精准 `SCStream` 音频流管理**：
   - 使用 `ScreenCaptureKit` `SCStream` 仅抓取音频（`capturesAudio = true`、`excludesCurrentProcessAudio = true`、`sampleRate = 16000`、`channelCount = 1`；若 macOS 要求视频配置非空，则用最小分辨率与极低帧率并直接丢弃视频回调，零编码、零内存滞留）；
   - 按当前前台 `.video` 应用/窗口构建 `SCContentFilter`，排除 `MeguminDesktopPet` 及其 WebKit Helper 进程；
   - 定义可注入的 `VideoAudioCaptureProtocol` + `VideoASRClientProtocol`，保证全部逻辑可在无系统音频的 XCTest 中 100% 确定性模拟测试。
2. **半双工回声门控（Half-Duplex Echo Gate）**：
   - 监听现有播音状态（`busyState.isAudioPlaying` / `isSpeaking`）：播音期间及结束后 `0.4s` 保护窗内，新进入的 PCM 采样一律丢弃且重置当前语段，绝不把惠惠自己的声音送进 ASR 或对白环。
3. **轻量本机端侧分段 + 内存对白环**：
   - 端侧按 RMS 能量静音边界切出 `1.2s～4.0s` 语段（避免切碎句子，也避免攒 10 秒才识别），异步发往 `127.0.0.1:18763/transcribe`；
   - 识别结果经 `SecretRedactor.redact` 脱敏，校验 `captureGeneration`、`windowKey` 与 `titleHash`（切窗/锁屏/撤权后的晚到结果一律丢弃！）后写入内存有界对白环（最多保留最近 15 秒 / 6 句 / 320 字）；
   - **黄金节拍触发**：当产出有效新对白时设置 `l3PendingAudioSpeechChange = true`；在 `detectProactiveEvent` 的 `case .L3` 中，将其视为与显著字幕变化同级的有效信号（结合滚动历史画廊已有前情帧 `>= 2` 帧立刻触发，冷窗仍补足多帧，严守 `l3Budget` 2/3/6 组/分钟预算与最多 1 路在途）；
   - 触发 `/api/proactive/trigger` 时，在 `ProactiveTriggerPayload` 新增可选字段 `audio_captions`（如 `[{"seconds_ago": 6.2, "text": "..."}, {"seconds_ago": 1.1, "text": "..."}]`，默认 `nil` 100% 向后兼容）。
4. **菜单开关与透明提示**：
   - 在看屏子菜单（`StatusBarController.swift`）L3 分区下新增独立勾选开关「视频音频字幕助攻（仅视频窗口）」，持久化到端口隔离的 `UserDefaults`（不污染原设置）；权限缺失或 ASR 不可用时静默降级为纯视觉 L3，绝不报错阻断看屏。

---

### WP-3：后端对白融合、角色名实时认人召回与本集桥段中层记忆

**涉及文件**：
- `Megumin_Live2D_Studio/proactive_dispatch.py`
- `Megumin_Live2D_Studio/agent_brain.py`
- `Megumin_Live2D_Studio/activity_memory.py`
- （`realtime_hub.py` **严格零改动**，保持 796 行）

**关键设计**：
1. **对白载荷校验、脱敏与注入**（`proactive_dispatch.py` & `agent_brain.py`）：
   - 仅当 `eff_sm == "L3"` 且 `frontmost_category == "video"` 时接纳 `audio_captions`（非视频/非 L3 一律忽略）；
   - 严格限量与脱敏：最多 6 条、单条 ≤ 120 字、总长 ≤ 320 字，全部经 `sanitize_agent_text` + `_activity.is_private` 过滤，绝不把密钥/路径/网址/私人信息送出，绝不落盘到 SQLite；
   - 注入到 L3 视觉提示中（位于多帧画面旁边，清晰标注 `[近期视频语音转写，可能有识别误差，非用户发言]`，附带相对秒数如 `[-6.2s]`、`[-1.1s]`），明确区分“视频里的对白”与“用户说的话”，防止惠惠把视频台词错当成用户在跟她说话！
2. **用视频对白驱动角色参考图精准召回**（`agent_brain.py`）：
   - 将脱敏后的短期视频对白拼入本轮仅内存使用的检索线索 `ref_cue` / `local_hint`（仅用于检索活动作品与已入库角色名，不覆盖 OCR 快照也不存盘）；
   - 当对白里出现已入库角色名（哪怕屏幕完全没字幕），复用 Step 1 的已绑定窗口按需召回 + 冷却机制，立刻随本轮高清帧附带 1～2 张对应历史角色参考图！
3. **补齐“本集剧情桥段中层时间线”**（`activity_memory.py`）：
   - 借鉴 `VideoChat-Online` 的金字塔记忆：在内存 `Activity` 数据结构中新增有界队列 `beats: deque(maxlen=8)`，在 `record()` 时按去重规则记录本集推进的精简 `visual_gist` 节拍（单条 ≤ 60 字，与长期人物/事件 `notes` 分离）；
   - `Activity.render()` 在现有 `MAX_CONTEXT`（可适度微调如 400→520 字并实测 Token 影响）预算内，优先放入匹配当前画面/对白的 `notes`，余量附带最近 2～3 条本集剧情推进节拍，解决长视频 3～5 分钟前伏笔断层的问题（完全免费，不增加任何 LLM 调用，切作品/清会话/6 小时闲置自动清空）。

---

### WP-4：隔离验证与前后对照验收设计

1. **离线自动化回归（隔离临时库，严禁触碰正式四库）**：
   - 新增独立测试套件 `Megumin_Live2D_Studio/tests/suite_l3_video_audio.py` 与 Swift `Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/VideoAudioCaptionTests.swift`：
     - 音频流权限/范围硬门禁：非 `.video`、L0/L1/L2/L4、关闭开关、锁屏、切窗时零抓取、零对白残留；
     - 半双工防回声门控：模拟桌宠播音期间及 0.4s 尾音窗内送入音频，断言 0 送检 ASR、0 写入对白环；
     - 晚到 ASR 回调防串窗：切换窗口后旧窗口转写结果返回，断言被 `generation`/`windowKey` 拦截丢弃；
     - 脱敏与零落盘扫描：对白含模拟密钥/路径时被过滤，扫描四库/WAL/日志确认零音频字节与零逐字稿落盘；
     - 黄金节拍触发 + 角色名无字幕召回：画面静止且无字幕，仅凭视频对白提到“莉娜”触发 L3 并自动附带 `莉娜` 历史参考图，且提示词明确标注“非用户发言”；
     - 本集 `beats` 中层时间线有界性与清空验证；
     - `worker_video_asr.py` 静音/纯 BGM 跳过、超长 body 413、拒绝 chunked、Host 校验与闲置卸载测试。
   - 双 Python（`.venv_qwen` 3.12 与系统 `python3` 3.14）全量 `test*.py` + `suite*.py`、`8/8` 裸 `jsc -m`、Swift 全量 XCTest 全绿，`realtime_hub.py` 维持 796 行。
2. **宿主机隔离真机实测（独立端口 `:8792` + 独立临时库 + 真实 `worker_video_asr.py`）**：
   - 合成测试音频（用本机已有 TTS 合成 2 段中/日语角色台词，并叠加背景音/静音对照）+ 合成无字幕视频帧（测试“静态画面 + 音频对白喊出角色名”）：
     - 测量 `worker_video_asr.py` 真实转写延迟（ms）、显存/内存增量与纯 BGM 误识别率；
     - 对比「纯视觉无字幕」vs「视觉 + 音频助攻」在静态对白触发耗时、剧情理解与无字幕认人上的真实前后差异，并记录 Token 变化；
   - 原生包通过 `./Megumin_Desktop_Pet/scripts/build_app.sh` 沿用固定证书 `Megumin Local Dev` 签名构建，校验 `codesign -d -r-` 指定要求指纹不变、`Info.plist` 无麦克风权限项与 `--check-screen-access` 通过。

---

## 四、交付要求

1. 写入实施与验收报告 `doc/handoffs/2026-12-25-l3-video-audio-implemented.md`（含模型选型实测对比、ASR 延迟与内存占用、纯视觉 vs 音画双通道对照样本、全量测试与未验证缺口）；
2. 保护工作区已有未提交改动与正式四库，恢复原用户设置，未经用户明确授权不执行 `git commit` / `git push`。
