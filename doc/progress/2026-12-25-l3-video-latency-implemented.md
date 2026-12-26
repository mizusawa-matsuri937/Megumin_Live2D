# L3 看视频零损低延迟与认人记忆优化实施与验收（Step 1）

> 历史交接的公开版。路径以示例目录表示，本机附件未上传。当前状态见[同步说明](README.md)。

2026-12-25 · 实施完成 · [原规划方案](2026-12-25-l3-video-latency-plan.md) · [前序自适应 L3 验收](2026-12-24-adaptive-l3.md) · [跨天活动记忆与角色图库](2026-12-24-activity-library.md)

---

## 一、实施总览与质量红线核验

本次按 [2026-12-25-l3-video-latency-plan.md](2026-12-25-l3-video-latency-plan.md) 完成了 WP-1 至 WP-4 全部四个工作包的落地与隔离真机前后对照验收，核心架构升级为**零损“播音与记忆并行重叠”流水线**：

- **画质与连续多帧零降级**：最新帧严格保持 `896px`（`l2L3AutoMaxLongEdge`，JPEG ≤ 256 KiB）与 `compactL3Sequence` 连续多帧时间序列；冷窗尚无前情帧时继续补采至多帧，绝不丢孤立单帧断章取义。
- **模型自主权与六档热切换零改动**：完全保留模型自主决定何时吐槽、何时返回 `segments: []` 安静观察、以及通过 `next_look_s` 控节奏的自由；六档主力模型直连看图不变；不引入小模型代说、不新增台词模板或番剧特判硬编码。
- **工程边界与隐私红线全守住**：
  - 100% Python 标准库（双运行时 `.venv_qwen` Python `3.12.14` 与宿主机 Python `3.14.6` 全绿），零新第三方包与前端构建链；
  - `Megumin_Live2D_Studio/realtime_hub.py` **零改动**，严格维持 **796 行**（`< 800`）；
  - `Megumin_Live2D_Studio/js/` 严格维持 **8 个**纯 ESM 模块、`8/8` 裸 `jsc -m` 通过、零危险 HTML API；`tests/test_*.py` 严格维持 **14 个**（新增独立测试套件 `tests/suite_l3_low_latency.py`）；
  - `tests/sbv2_anchors.py` 仅对 `js/dialogue-controller.js` 追加单步前置摘要转换（`063c1e0d...` → `b9a52a87...`）；
  - 原生包通过 `./Megumin_Desktop_Pet/scripts/build_app.sh` 沿用固定证书 `Megumin Local Dev` 签名，指定要求指纹不变、`--check-screen-access` 实测通过；
  - 全部测试与真机对照在隔离临时库与端口 `:8792`（临时 TTS `:18771`/`:18772`）完成，正式四库数据页及 WAL SHA-256 逐字节未变，工作区已有未提交改动完整保留，`git` 新增提交 `0`。

---

## 二、模块级改动清单

### WP-1：后端流式首句早发布、续段追加与锁外落库
- [`Megumin_Live2D_Studio/agent_brain.py`](../../Megumin_Live2D_Studio/agent_brain.py)：
  - L3 JSON 协议明确前置 `segments` 为首字段（`{"segments":[...],"visual_gist":"...","next_look_s":...,"continuity":{...}}`），使首段台词或静默 `[]` 在首批 token 即可闭合收敛；`tool_call` 路径继续替换 `segments`，绝不误触发早发布。
  - `_post_vision`、`generate_proactive_utterance`、`_generate_proactive_multimodal_single_pass` 透传多段增量回调 `on_segment(seg, idx)`（同时保留 `on_first_segment` 向后兼容）。
- [`Megumin_Live2D_Studio/l3_stream.py`](../../Megumin_Live2D_Studio/l3_stream.py)：
  - `IncrementalSegmentStreamParser` 升级为 `max_segments=2`，支持按段递增回调 `on_segment(seg, idx)` 与向后兼容 `on_first_segment`（且未启用 `on_segment` 时保持既定 `abort_check` 轮询次数）。
  - 修复 Gemini 安全拦截返回 `{"content": null}` 时的 `AttributeError`、OpenAI Responses 缺省 `delta` 时的 `KeyError`、非 JSON 心跳行安全跳过，以及 OpenAI-compatible 网关以 `finish_reason="stop"` 正常闭合完整 JSON 但省略尾行 `[DONE]` 时的兼容。
  - **真机捕获并修复的底层缺陷**：初版在 `SocketIO.readinto()` 上设置 0.5s 短超时会在 OpenAI `response.created` 后等待视觉推理期间永久置位 Python `SocketIO._timeout_occurred = True`，导致后续读取抛 `OSError`。终版保持 `select.select` 0.2s 取消轮询 + 剩余全周期 socket 超时，并补充真实 `socketpair` 慢间隔回归测试。
- [`Megumin_Live2D_Studio/proactive_dispatch.py`](../../Megumin_Live2D_Studio/proactive_dispatch.py)：
  - L3 首段（`idx == 0`）闭合后在短临界区复验权限、切窗、模型与忙碌态，分配音频租约与 `active_proactive_contexts`，**释放 `hub._lock` 后**立即发布 `proactive_utterance`（`phase: "stream_start"`，中日语同享）；第 2 段（`idx == 1`）闭合后同 `utterance_id` 追加 `phase: "stream_append"` 并同步刷新 120s 上下文；流结束发 `phase: "stream_done"`，绝不重复播报整包或二次兜底。
  - 早发布之后 `stale()` 自动豁免本轮 `target_id` 自身的 `audio_playing` 心跳，避免惠惠念第 0 句时把自己误判为 busy 中止流尾，同时仍对用户 P0 对话、停止打断、切窗、锁屏、L0、切模型、撤权与跨端冲突保持实时中止。
  - `commit_proactive_utterance`、`commit_silent_observation` 与 `PortraitCrop` 全部在 `hub._lock` 锁外执行；修复 `finally` 中无锁访问 `hub` 属性的问题。
  - 向后兼容支持 `inline_frame`（经同一 `staging_pool.stage` 魔数/体积/帧序/source=`screen_auto` 校验并在 `finally` 立即销毁）与内联脱敏 `ocr_text` 同步刷新 `record_screen_perception` 快照。

### WP-2：前端流式续播接管（保持 8 模块与旧契约 100% 兼容）
- [`Megumin_Live2D_Studio/js/dialogue-controller.js`](../../Megumin_Live2D_Studio/js/dialogue-controller.js)（SHA-256: `b9a52a877edf2e7459a738d2c1d9be51ac49d2e44e98b131cab56c3ed5fed1a7`）：
  - 100% 保留原有 `phase: "prefetch"` / `"cancel"`、无 `phase` 整包与 `&l3_prefetch=1` 契约。
  - 新增 `phase: "stream_start"` / `"stream_append"` / `"stream_done"` 流式播放状态机：第 0 段中日语均通过 `playStreamSegment` 即刻开播，第 1 段到达后趁第 0 段播音期间由 `createPrefetchEntry` 后台预合成 WAV 实现 0ms 衔接（失败或切语种自动回退流式播报），附 15s `stream_done` 安全超时兜底。
  - 在 `interrupt()`、`sendMessage()`、静音、`silent_bubble`、`L0`、租约抢占、`turn_started`、断连与 `cancel` 等全部路径即时调用 `_dropProactiveStream()` 停播并丢弃后续追加段。
- [`Megumin_Live2D_Studio/tests/sbv2_anchors.py`](../../Megumin_Live2D_Studio/tests/sbv2_anchors.py)：最小追加 `js/dialogue-controller.js` 单步前置摘要转换。

### WP-3：桌宠端滚动历史画廊、异步字幕 OCR 与单次合并 HTTP
- [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)：
  - **滚动历史画廊**：新增 `L3Sample.isPrior`、`l3HasPendingChange` 与 `retainL3PriorHistory(...)`。同窗口内静态退避满、忙碌态或刚发完请求时不再清空全部前情帧，而是清除待触发标记（防旧动作补发）并保留最近 1–2 张 30s 内关键帧；新变化到来且已含前情帧（序列 `>= 2` 帧）时 0 额外等待立即发出，冷窗尚无前情时仍短采补足多帧；切窗/锁屏/撤权/切模型/切模式/排除列表/停止仍 100% 立即清空。
  - **视频模式异步底部字幕 `.fast` OCR**：`OCRProviderProtocol` / `VisionOCRProvider` 新增带默认实现的 `regionOfInterest: CGRect?`。`screenMode == .L3 && category == .video` 时主路径零阻塞复用同窗脱敏缓存，后台按 2.5s 冷却对底部字幕区（`CGRect(x: 0.04, y: 0.0, width: 0.92, height: 0.28)`）异步跑 `.fast` OCR，写回前严格复验代次、窗口键与原始标题哈希防串窗；非 `.video` 场景保持原策略不变。
  - **单次合并本地 HTTP**：L3 像 L4 延迟上报 `/api/perception/screen`，触发时将 `inline_frame`（最新 896px 帧 + `preceding_frames`）与脱敏 OCR 合并进单次 `POST /api/proactive/trigger`，跳过 `/api/perception/screen` 与 `/api/attachments/stage`；未触发 tick 自动补发感知快照；L2/L4 与旧 `attachment_id` 路径保持原样。
- [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)：新增 `InlinePriorScreenFrame`、`InlineScreenFramePayload` 与 `ProactiveTriggerPayload` 4 个默认 `nil` 可选字段。
- [`Megumin_Live2D_Studio/server.py`](../../Megumin_Live2D_Studio/server.py)：`_handle_proactive_trigger_post` 放宽至 `MAX_MULTIMODAL_BODY_BYTES` 支持可选 `inline_frame`，旧 `attachment_id` 路径 100% 兼容。

### WP-4：看视频认人与活动记忆库稳定性加固
- [`Megumin_Live2D_Studio/agent_brain.py`](../../Megumin_Live2D_Studio/agent_brain.py)：在已绑定作品窗口中，若当前字幕或近期观察点名了图库中已有头像、且最近 3 轮 / 90s 内未随图发送过的角色，按需补带最多 1–2 张低清参考图；每角色/窗口冷却表有界存储并在清空记忆或删除条目时重置。
- [`Megumin_Live2D_Studio/activity_library.py`](../../Megumin_Live2D_Studio/activity_library.py) 与 [`Megumin_Live2D_Studio/activity_memory.py`](../../Megumin_Live2D_Studio/activity_memory.py)：
  - 磁盘库启用 `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;` 与 `timeout=5.0`（保留 `0o600`、防符号链接、`secure_delete=ON`、`foreign_keys=ON`、`trusted_schema=OFF`）；新增 `_closed` 保护防停机后重开泄漏。
  - 新增 `matches_key()`，对长度 `<= 2` 的纯 ASCII 键（如 `AI`、`Go`、`OP`）强制 ASCII 词界匹配，避免误命中 `"again"`/`"good"`/`"open"`，同时保留 CJK 无空格子串与全角 NFKC 兼容。
  - 增加容量软上限与 LRU 淘汰（`MAX_STORED_TOPICS=200`、`MAX_STORED_NOTES_PER_TOPIC=256`、`MAX_STORED_PORTRAITS=256`）。
  - `crop_portraits` 补捕 `TypeError` 并输出不含隐私的精简错误码日志 `[Studio][PortraitCrop] skipped (<ExcType>)`。

---

## 三、隔离环境真实链路前后对照实测

### 3.1 实验口径
- **严格隔离**：独立端口 `:8792` + 独立临时四库 + 独立临时本地语音 Worker（Qwen3 8-bit MLX `:18771` 24kHz + SBV2 JP-Extra e100 `:18772` 44.1kHz）+ 无头 Chrome 真实 Web Audio 音频图（首响定义为音频图采样首次 `peak > 0.002`）。
- **同一组合成高清视频帧**（`896×504` JPEG q=74 ≤ 256 KiB，改造前后逐字节完全一致）：
  - **第 1 集（`星穹剑语 第1集`）**：3 帧连续起承转合（-1.0s 莉娜面对魔兽 `MP 85%` → -0.5s 护盾裂纹 `MP 15%` → 0.0s 翠绿光柱 `COUNTER BREAK! MP 90%`，底部字幕含角色名 `莉娜`），检验连续动作理解、剧情笔记与 `PortraitCrop` 头像裁剪落库；
  - **第 2 集（`星穹剑语 第2集`）**：新窗口 3 帧连续画面，**字幕刻意隐藏角色名“莉娜”**（仅写「上次在石桥留下的伤还没好呢……」「前面又有魔力反应了！」「这次绝不会再退缩！」），检验跨集剧情笔记 + 裁剪头像参考图能否认出角色。
- **采帧调度口径**：改造前模拟旧客户端清空后事后攒 3 帧（`1000ms` 等待 + 3 次串行本地 HTTP）；改造后模拟新客户端滚动历史画廊已有前情帧（`0ms` 额外等待 + 1 次合并 HTTP `inline_frame`）。表格同时单列**纯发图后延迟**（消除采帧等待假设）与**首响领先整包差值**（直接证明播音与记忆并行重叠）。注：计时不含原生 macOS 抓屏耗时与人工听音。

### 3.2 分段延迟与 Token 前后对照表

| 场景 / 模型 / 语音 | 阶段 | 采帧到发出 | 发图→首段 SSE | 发图→音频首响 | **画面变化→音频首响** | 整包总耗时 | **首响领先整包** | 音频峰值 / 最大口型 | 总 Token（含图） | 跨集认人 & 头像落库 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **第1集反转 · GPT-6.1 Terra · ja (SBV2)** | 改造前 | 1006 ms | 4726 ms *(prefetch 2962)* | 4787 ms | **5793 ms** | 4728 ms | -59 ms | 0.576 / 1.000 | 1976 | `莉娜` 头像落库 ✓ |
| **第1集反转 · GPT-6.1 Terra · ja (SBV2)** | **改造后** | **0 ms** | **3047 ms** *(stream_start)* | **3213 ms** | **3213 ms (-44.5%)** | 4590 ms | **+1377 ms** | 0.507 / 0.914 | 2002 | `莉娜` 头像落库 ✓ |
| **第2集跨集 · GPT-6.1 Terra · ja (SBV2)** | 改造前 | 1004 ms | 4163 ms *(prefetch 2395)* | 4220 ms | **5224 ms** | 4166 ms | -54 ms | 0.516 / 1.000 | 2243 | 剧情续写 ✓（未直呼名） |
| **第2集跨集 · GPT-6.1 Terra · ja (SBV2)** | **改造后** | **0 ms** | **2888 ms** *(stream_start)* | **3051 ms** | **3051 ms (-41.6%)** | 4600 ms | **+1549 ms** | 0.528 / 0.914 | 2262 | **直接喊出「リナさん / 莉娜」✓** |
| **第1集反转 · GPT-6.1 Terra · zh (Qwen3)** | 改造前 | 1004 ms | 3117 ms *(无 prefetch)* | 3703 ms | **4707 ms** | 3118 ms | -585 ms | 0.781 / 0.999 | 1943 | `莉娜` 头像落库 ✓ |
| **第1集反转 · GPT-6.1 Terra · zh (Qwen3)** | **改造后** | **0 ms** | **2105 ms** *(stream_start)* | **2708 ms** | **2708 ms (-42.5%)** | 3605 ms | **+897 ms** | 0.753 / 0.890 | 1983 | `莉娜` 头像落库 ✓ |
| **第1集反转 · Gemini 3.8 Flash · ja (SBV2)** | 改造前 | 1004 ms | 5022 ms *(prefetch 4983)* | 5528 ms | **6532 ms** | 5024 ms | -504 ms | 0.568 / 1.000 | 2711 *(img 1628)* | `莉娜` 头像落库 ✓ |
| **第1集反转 · Gemini 3.8 Flash · ja (SBV2)** | **改造后** | **0 ms** | **4167 ms** *(stream_start)* | **4395 ms** | **4395 ms (-32.7%)** | 5105 ms | **+710 ms** | 0.547 / 0.859 | 2712 *(img 1628)* | `莉娜` 头像落库 ✓ |
| **第2集跨集 · Gemini 3.8 Flash · ja (SBV2)** | 改造前 | 1003 ms | 3921 ms *(prefetch 3250)* | 3957 ms | **4960 ms** | 3924 ms | -33 ms | 0.565 / 0.978 | 3139 *(img 1894)* | 剧情续写 ✓（未直呼名） |
| **第2集跨集 · Gemini 3.8 Flash · ja (SBV2)** | **改造后** | **0 ms** | 5424 ms\* *(另一轮 3178)* | 5594 ms\* *(另一轮 3397)* | 5594 ms\* *(另一轮 3397)* | 6399 ms\* *(3830)* | **+805 ms** *(+433)* | 0.495 / 0.920 | 3082 *(img 1880)* | **直接喊出「莉娜」✓** |
| **第1集反转 · Gemini 3.8 Flash · zh (Qwen3)** | 改造前 | 1004 ms | 5264 ms *(无 prefetch)* | 5559 ms | **6563 ms** | 5266 ms | -293 ms | 0.897 / 0.999 | 2832 *(img 1628)* | `莉娜` 头像落库 ✓ |
| **第1集反转 · Gemini 3.8 Flash · zh (Qwen3)** | **改造后** | **0 ms** | **2940 ms** *(stream_start)* | **3292 ms** | **3292 ms (-49.8%)** | 3806 ms | **+514 ms** | 0.687 / 0.901 | 2616 *(img 1628)* | `莉娜` 头像落库 ✓ |
| **补充 · DeepSeek V4.1 Flash · ja (SBV2)** | **改造后** | **0 ms** | — | **1732 ms** | **1732 ms** | 2372 ms | **+640 ms** | 0.511 / — | — | 流式直出 ✓ |

> \*注：Gemini 3.8 Flash 第 2 集受单次云端推理抖动影响（该次整包 6399ms，同配置前一次实测整包 3830ms、首响 `3397ms`），即便在慢响应样本中，新流水线仍将出声时间比整包完成提前了 **805ms**。实测结果表明：
> 1. **播音与记忆真正并行重叠**：全部改造后样本均实现“整包尚未结束即开口出声”，首响领先整包 **+514ms ～ +1549ms**（改造前全为负值 `-33ms ~ -585ms`）；
> 2. **三协议栈真机均生效**：GPT-6.1 Terra 从 `4.71~5.79s` 降至 `2.71~3.21s`（**-2.00s ～ -2.58s**），Gemini 3.8 Flash 中文从 `6.56s` 降至 `3.29s`（**-3.27s**），DeepSeek V4.1 Flash 优化后首响实测达 **`1.73s`**；
> 3. **画质与认人零降级**：全部第 1 集均由最新签名包 `MeguminDesktopPet --crop-portraits` 成功裁剪出 `莉娜` 头像并完整写入 `activity_memory.sqlite3`；第 2 集字幕完全隐藏“莉娜”二字时，GPT-6.1 Terra（`また魔力反応ですか！リナさん、今度も気をつけてくださいね。`）与 Gemini 3.8 Flash（`おおっ、またあの魔物が……！でも莉娜、怯まずに立ち向かってますね！`）均凭借跨集笔记 + 头像参考图直接喊出角色名；
> 4. **Token 用量零暴涨**：同组画面总 Token 变化在 `-7.6% ~ +2.1%` 正常采样波动区间内，图片 Token 完全一致（`1628` / `1880`），所有样本播放结束口型 `terminal_open == 0`。

### 3.3 中途打断与恢复实测
- 在 `openai_terra` 流式 `stream_start` 刚出声期间触发 `interruptDialogue()`：
  - 前端静音耗时：**`2 ms`**；
  - 后端 0.2s 取消轮询即时捕获 `POST /api/chat/interrupt` 触发 `ConnectionAbortedError` 中止上游 OpenAI 流，零双播、零异常残留；
  - 紧接下一轮恢复播报正常通过（`accepted: true`，`peak: 0.500`，首响 `2964 ms`）。

---

## 四、全量自动化测试与原生签名构建结果

| 验证项 | 运行环境 / 工具 | 结果 |
|---|---|---|
| Python 全量 `test*.py` | `.venv_qwen` Python `3.12.14` | **235 / 235 OK**（71.4s） |
| Python 全量 `suite*.py`（含新增 `suite_l3_low_latency.py`） | `.venv_qwen` Python `3.12.14` | **224 / 224 OK**（39.0s） |
| Python 全量 `test*.py` | 宿主机 Python `3.14.6` | **235 / 235 OK**（65.6s） |
| Python 全量 `suite*.py`（含新增 `suite_l3_low_latency.py`） | 宿主机 Python `3.14.6` | **224 / 224 OK**（37.5s） |
| 前端纯 ESM 模块语法检查 | 系统裸 `jsc -m`（8/8 `js/*.js`） | **8 / 8 OK**，0 危险 HTML API |
| Swift 全量单元测试（含新增 3 项 WP-3 专项用例） | `Xcode swift test`（macOS arm64） | **133 / 133 OK**（11.4s；120s 模拟次轮触发 `2.5s → 1.5s`，保 3–5 帧序列） |
| 原生包固定证书签名构建 | `./Megumin_Desktop_Pet/scripts/build_app.sh` | **OK**（`source=pinned`，`cdhash=ed430252fe231bfc0ca906f980403af60a7664ff`，指定要求指纹保持 `76512b101aaca50817dddfbf59991d8ca03d9ae8`） |
| 录屏权限自检 | `open -n -g -W ... --args --check-screen-access` | **OK**（`SCREEN_CHECK captured width=128 height=82 varied=true`） |
| 正式四库完整性审计 | `shasum -a 256 Megumin_Live2D_Studio/data/*.sqlite3*` | 四库主文件与 `-wal` 前后 **逐字节一致**，零污染 |

---

## 五、未验证缺口与后续说明

1. **真实视频播放器长时间追剧分布**：隔离对照基于合成高清 896×504 动画帧序列（含动作反转、血/魔变化与跨集隐藏字幕人名），未对用户私人桌面上的真实长视频播放器做数十分钟级延迟分位数、续航、真实桌面抓屏耗时和云端账单对账；
2. **人工听音与视觉观感**：本次音频与口型通过无头 Chrome Web Audio 波形峰值与 `wLipSync` 口型开度自动校验，未进行人工扬声器试听；
3. **云端首字时间下限**：流式早发布与 0 额外攒帧等待已消除本地等待和整包尾部等待（合计削减 2.0～3.3 秒），剩余延迟主要由云端大模型首字推理时间（TTFT）决定（DeepSeek V4.1 Flash 可达 ~1.73s，GPT-6.1 Terra 约 2.7～3.2s，Gemini 3.8 Flash 约 3.3～4.4s）；
4. **桌面应用启动状态**：测试期间无残留隔离端口进程；此前用户侧在线桌宠进程在测试前已退出，原用户设置（`UserDefaults`）与正式四库均未被修改，运行 `open Megumin_Desktop_Pet/build/MeguminDesktopPet.app` 即可直接以最新签名包与原有配置启动。

---

## 六、精准收口修补记录（2026-12-25 晚）

针对初版实现中的 3 处边界问题完成聚焦修补（`realtime_hub.py` 保持 **796 行**零改动，零新增依赖，工作区既有改动完整保留）：

1. **修复纯气泡静音模式下状态同步误杀第 2 句气泡**
   - [`Megumin_Live2D_Studio/js/dialogue-controller.js`](../../Megumin_Live2D_Studio/js/dialogue-controller.js)（`_applySyncSnapshotFields`，SHA-256 更新为 `30affb5f52caceeb67241c5796ca7da8403e2aedc72c451084817e230ff036ff`）：对齐 `_handleProactiveStreamAppend` 语义，仅在 `activePStream.shouldSpeak` 为真时将 `global_muted` / `pet_focus_mode === 'silent_bubble'` 视作中止条件；`screen_mode === 'L0'` 与 `leaseInvalid` 仍按原规则中止。
   - [`Megumin_Live2D_Studio/tests/sbv2_anchors.py`](../../Megumin_Live2D_Studio/tests/sbv2_anchors.py)：最小追加单步摘要转换（`b9a52a87...` → `30affb5f...`）。
   - [`Megumin_Live2D_Studio/tests/suite_l3_low_latency.py`](../../Megumin_Live2D_Studio/tests/suite_l3_low_latency.py)：新增前端单测覆盖纯气泡静音模式（`global_muted: true` 与 `pet_focus_mode: 'silent_bubble'`）下中途收到无关 `settings_changed` 后仍完整展示 `stream_append` 第 2 句且零语音合成，同时验证纯气泡切 `L0` 与有声流中途静音仍立即中止。

2. **补齐 L3 内联帧分支编码后的切窗/权限复验**
   - [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)：将发前复验条件由 `attachmentId != nil` 扩展为 `attachmentId != nil || inlineFrame != nil`，编码期间切窗或失权即触发 `invalidateObservation()` 放弃发送，不扣减 `l3Credits` 也不残留脏帧。
   - [`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/AdaptiveL3Tests.swift`](../../Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/AdaptiveL3Tests.swift)：新增 `testL3InlineFramePreSendRecheckBlocksWindowChangeAfterEncodingWithoutSpendingBudget`，确定性验证编码后复验拦截返回 `.disabledL0`、零 trigger、`l3AvailableCredits == 2.0`、`l3HistoryCount == 0` 且发出 `invalidated: true`。

3. **细化滚动历史画廊触发门槛（显著突变 0 等待 vs 温和渐变补采过程帧）**
   - [`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)（`detectProactiveEvent` `case .L3`）：传入 `textChanged: Bool = false`，拆分为：
     - 显著画面突变（`frameDiffScore >= Self.visualChangeL3Threshold`）或本轮明显新字幕变化（`textChanged`）且已有前情历史（`hasPriorHistory && l3Samples.count >= 2`）→ **0 额外等待立即发出**；
     - 温和渐变画面（`< Self.visualChangeL3Threshold` 且非新字幕）→ 需至少累积 `newFrameCount >= 2 && l3Samples.count >= 3`（或 `settled` / `l3NextLook != nil`）再发，避免小幅度波动过早消耗预算；
     - 冷窗补采（`!hasPriorHistory && l3Samples.count >= 3`）、2/3/6 预算漏桶与切窗/锁屏/撤权即时清空不变。
   - [`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/AdaptiveL3Tests.swift`](../../Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/AdaptiveL3Tests.swift)：新增 `testRollingHistoryDistinguishesSignificantJumpZeroWaitFromGentleDriftMultiFrameArc`，同时覆盖热窗温和渐变（3.9% 帧差）补采第 2 帧后触发、显著突变（66.7% 帧差）0 等待直发及明显新字幕变化（0% 视觉差、单新帧）0 等待直发。

### 收口复验结果
| 验证项 | 结果 |
|---|---|
| `.venv_qwen` Python `3.12.14` 全量 `test*.py` + `suite*.py` | **235 / 235 OK** + **224 / 224 OK**（合计 **459 / 459**） |
| 宿主机 Python `3.14.6` 全量 `test*.py` + `suite*.py` | **235 / 235 OK** + **224 / 224 OK**（合计 **459 / 459**） |
| 裸 `jsc -m`（`8/8` `js/*.js`） | **8 / 8 OK** |
| Swift 全量 XCTest（含 `AdaptiveL3Tests` `11/11`） | **135 / 135 OK**（10.93s） |
| `realtime_hub.py` 行数与正式四库完整性 | `realtime_hub.py` **796 行**零改动；四库及 `-wal`/`-shm` SHA-256 逐字节一致 |
| 原生包固定证书重编签名与录屏自检 | `BUILD_APP_CODESIGN source=pinned cdhash=fc77a0ba8f52ae8f09f375cedcc6c4875d9e54c2`；指定要求指纹保持 `76512b101aaca50817dddfbf59991d8ca03d9ae8`；`--check-screen-access` 返回 `SCREEN_CHECK captured width=128 height=82 varied=true` |

