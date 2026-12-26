# L3 看视频零损低延迟与认人记忆优化计划（Step 1）

> 历史交接的公开版。路径以示例目录表示，本机附件未上传。当前状态见[同步说明](README.md)。

2026-12-25 · 待新对话实施 · 可直接复制的执行提示词（本机留存）

> 前序基线：[自适应 L3 验收](2026-12-24-adaptive-l3.md) · [跨天活动记忆与角色图库](2026-12-24-activity-library.md) · [看屏用量与提速实测](2026-12-24-watch-performance.md) · [桌宠升级与签名说明](../../Megumin_Desktop_Pet/README.md) · [项目配置](../project-config.md)

---

## 一、核心目标与不可突破的质量红线

### 目标
在不降低画质、不削弱角色识别与跨集剧情记忆、不增加每分钟看图预算和模型调用次数的前提下，将 L3 看视频从“**画面变化 → 惠惠开口出声/弹字幕**”的端到端延迟，从当前约 **4.5～5.5 秒** 压降至约 **1.8～2.5 秒**（以首句实际起播/显字为准），并修复当前看视频链路中的认人召回与稳定性短板。

### 不可突破的质量红线（硬约束）
1. **保清晰度与连续多帧“起承转合”**：最新帧保持 `896px`（`l2L3AutoMaxLongEdge`）高清不降级；**始终优先向模型提供连续多帧时间序列（历史铺垫帧 + 当前变化帧）以看清故事起承转合，绝不在缺少前情时只丢孤立单帧导致断章取义**。
2. **保模型自主发言权与六档热切换**：完全保留模型“想说就立刻说、还在铺垫就返回 `segments: []` 安静观察攒上下文、通过 `next_look_s` 自主调节节奏”的自由；继续由当前选定的 6 档主力模型（DeepSeek / Gemini 3.8 Flash / Gemini Helium / OpenAI Luna / Terra / Chat Latest）直接看图，**不引入小模型替代主脑说话**，**不切去单厂商 WebSocket Live API**。
3. **保人设与零额外硬编码**：遵循 [2026-12-24-companion-plan.md](2026-12-24-companion-plan.md) 的克制原则——不新增句式模板、字数配额、情绪词表或特定番剧/软件特判；只优化协议字段顺序、流式发布时机、采帧调度与记忆召回机制。
4. **保项目技术边界与安全基线**：
   - 100% Python 标准库（兼容 `.venv_qwen` Python 3.12 与宿主机 Python 3.14），零新第三方依赖；
   - `Megumin_Live2D_Studio/js/` 严格保持 8 个纯 ESM 模块、零危险 HTML API、`8/8` 裸 `jsc -m` 通过；
   - `Megumin_Live2D_Studio/realtime_hub.py` 严格保持 **`< 800` 行**（当前已 796 行，新逻辑必须放入 `proactive_dispatch.py` / `l3_stream.py` / `agent_brain.py`，避免给 `realtime_hub.py` 增行）；
   - 自动截图严禁落盘、零图片日志、切窗/锁屏/L0/撤权/打断即时取消；
   - 保护工作区已有未提交改动（48 个已修改文件及未追踪新模块）与正式数据库；原生包必须沿用固定签名身份 `Megumin Local Dev`（走 `./Megumin_Desktop_Pet/scripts/build_app.sh`）。

---

## 二、现状延迟账与瓶颈定位

结合当前工作树代码与 [2026-12-24-adaptive-l3.md](2026-12-24-adaptive-l3.md) 实测（旧版 5 帧 25.0s → 现版 3 帧 5.18s，其中首帧到末帧 1.02s、末帧到首响 4.16s）：

| 瓶颈 | 现状耗时 | 根因定位 |
|---|---:|---|
| 1. 流式“憋着整包才播” | **1.5～2.5s** | `l3_stream.py`（L1-3, L120-132）与 `proactive_dispatch.py`（L51-106）仅用首段做日语预取，**必须等完整 JSON（含 `segments[1]`、`visual_gist`、`next_look_s`、`continuity`、`portraits`）全部生成完**、同步跑完 `PortraitCrop.swift`、再持 `hub._lock` 写完 3 个 SQLite 库，才发正式 `proactive_utterance` 开播；中文模式连预取都没有。 |
| 2. 桌宠清空缓冲后事后硬攒 3 帧 | **0.8～1.0s** | `ScreenPerceptionEngine.swift` 在空闲退避满（L1653）、忙碌/播音期间（L2164）以及发出请求瞬间（L2377）都会直接 `l3Samples.removeAll()`，随后触发时（L2734-2737）又强制从零往后硬等采满 3 帧（0.5s×2）才发，把“需要连续多帧前情”的合理需求变成了“事后白等 1 秒的延迟”。 |
| 3. 视频场景阻塞式全屏 `.accurate` OCR | **0.1～0.35s** | `ScreenPerceptionEngine.swift`（L1411-1424, L2066-2096）对 L3 `.video` 仍每 5 秒同步执行最高精度全屏 Vision OCR，阻塞采帧和上传主路径。 |
| 4. 三次串行本地 HTTP | **0.05～0.15s** | `ScreenPerceptionEngine.swift`（L2147, L2310, L2422）依次串行调用 `/api/perception/screen` → `/api/attachments/stage`（多图 Base64）→ `/api/proactive/trigger`。 |
| 5. 持大锁写盘与质量短板 | 抖动 + 认人漏召回 | `proactive_dispatch.py`（L89-107）持 `hub._lock` 写 3 个 SQLite 库；`agent_brain.py`（L10668-10676）窗口已绑定后不再按需加载新出场角色参考图；`activity_library.py` 未开 WAL 且 2 字符键易误匹配；`l3_stream.py` 遇 Gemini `content: null` 抛 `AttributeError` 且存在预取与终稿错配隐患。 |

---

## 三、核心架构设计：零损“播音与记忆并行重叠”流水线

```text
画面变化 ──[滑窗已有前序帧 + 异步字幕OCR缓存 + 1次合并HTTP]──> 后端直连当前选定模型（保896px最新帧+参考图）
        ──[流式闭合首键 segments[0] + 权限/切窗复验]──> ★ 立即发 SSE 正式开播 + 弹字幕（中日语同享）
                                                        │
                                                        ├─ 若流式续吐 segments[1] ──> 同 utterance_id 无缝追加播报
                                                        └─ 与播音并行：同一流收完 visual_gist / next_look_s / continuity / portraits
                                                                     ──> 锁外异步裁剪头像 (PortraitCrop) + 锁外写记忆库
                                                                     ──> HTTP 返回 next_look_s 给桌宠后台任务
```

> **为什么完全不增加费用、也不牺牲画质和记忆？**
> 模型依然只发 **1 次请求**，看的还是**同一组高清帧 + 参考图**，输出的还是同一套结构化观察与剧情笔记；唯一变化是把“念第 1 句话”的 2～4 秒播音时间，和“收完后半截 JSON + 切角色头像 + 写 SQLite”完全并行重叠起来。

---

## 四、模块级实施清单（4 个解耦工作包）

### WP-1：流式首句早发布、续段追加与锁外异步落库（后端核心，最大降延迟项）

**涉及文件**：
- `Megumin_Live2D_Studio/agent_brain.py`（L10323-10566, L10680-11010）
- `Megumin_Live2D_Studio/l3_stream.py`（全文件 151 行）
- `Megumin_Live2D_Studio/proactive_dispatch.py`（全文件 113 行）
- `Megumin_Live2D_Studio/realtime_hub.py`（**尽量 0 改动或确保严格 `< 800` 行**）

**具体改动**：
1. **协议字段顺序明确前置 `segments`**（`agent_brain.py` L10388-10406）：
   - 在 L3 JSON 协议说明中，明确将 `segments` 排在最前面（例如示意键序 `{"segments":[...],"visual_gist":"...","next_look_s":...,"continuity":{...}}`），让模型第一批 token 就进入台词或空数组 `[]`（安静观察可在首 20 token 内快速收敛，不误触发早发布）。
   - 若本轮决定走 `tool_call`（L10402-10406），按既有协议不含非空 `segments`，天然不会误触发早发布。
2. **`l3_stream.py` 升级为多段增量回调 + 健壮性加固**：
   - 将内部 `IncrementalSegmentStreamParser(max_segments=1)` 升级为 `max_segments=2`，提供 `on_segment(seg, index)` 回调（保留 `on_first_segment` 兼容签名，避免破坏现有测试）。
   - 修复三处已知健壮性隐患：
     1. Gemini 安全拦截返回 `{"content": null}` 时避免 `AttributeError`（改为 `(candidate.get("content") or {}).get("parts") or ()`）；
     2. OpenAI Responses 事件安全读取 `event.get("delta") or ""` 避免 `KeyError`，非 JSON 心跳行安全跳过，流读设置分段短超时（如 `min(0.5, remaining)`）确保 0.2s 取消轮询在 TLS 半包时同样有效；
     3. 当 OpenAI-compatible 网关正常 EOF 闭合且已有合法完整 JSON 时不再过度依赖尾行 `[DONE]`。
3. **`proactive_dispatch.py` 实现“首段早发布 + 续段追加 + 锁外落库”**：
   - **首段到达（`index == 0`）**：在短临界区获取 `hub._lock` 复验 `not stale()`、屏幕档位、权限与静音策略：
     - 满足条件后立即分配 `audio_target_client_id` / `lease_epoch`（`prefer_pet=True`）、存入 `active_proactive_contexts`，并在**释放 `hub._lock` 后**立即通过 `hub.publish("proactive_utterance", ...)` 发布首段（携带 `phase: "stream_start"` 或兼容完整字段 + `streaming: true`，使不支持新字段的旧客户端也能直接播报首段！）；
     - 同步支持**日语（SBV2）与中文（Qwen3 流式）**，彻底打破原先仅日语预取的限制。
   - **第二段到达（`index == 1`）**：若首段已发布且本轮仍有效、未被打断，向同 `utterance_id` 发布 `phase: "stream_append"` 携带第 2 段，供前端无缝入队预取并续播，同时追加更新 `active_proactive_contexts` 里的 `segments`/`zh_text`。
   - **完整信封收尾（流结束后）**：
     - 若首段已早发布：不再重复播报整包，也不在尾部畸形/超时时二次发布兜底台词（彻底根治预取与终稿错配/双播）；发一个轻量 `phase: "stream_done"` 通知前端本轮段数已闭合；
     - 若首段未早发布（例如模型输出 `segments: []` 静默观察、或工具续答路径、或自定义 `generate_fn` 测试桩）：完全沿用原有路径正常处理（确保现有单测 100% 兼容）。
   - **锁外落盘与异步裁剪**：
     - 彻底把 `commit_proactive_utterance`、`commit_silent_observation` 以及 `PortraitCrop.swift` 调用移出 `hub._lock`；
     - 当首段已发布时，可将 `PortraitCrop.swift` 与记忆落盘（携带 `generation` / `clear_epoch` / `ltm_epoch` 护栏）放在响应收尾的锁外执行（或后台单槽工作线程，注意优雅 `close()` 排水且不可静默吞错）。
   - 修复 `proactive_dispatch.py` `finally` 中无锁访问 `hub` 属性与队列的问题。

---

### WP-2：前端无间隙流式接管主动台词（极小改动，保持 8 模块与契约兼容）

**涉及文件**：
- `Megumin_Live2D_Studio/js/dialogue-controller.js`（L4765-4835, L5696-5745）

**具体改动**：
1. 在 `case 'proactive_utterance':` 中支持早发布流式分阶段事件，同时**100% 保留原有 `prefetch`、`cancel` 和无 `phase` 整包事件的既有行为**：
   - `phase === 'stream_start'`：校验 `shouldSpeakOnThisClient`、租约与 `state === 'idle'` 后，立即启动 `_playAuxiliarySegments` 播放 `segments[0]`（若日语走 SBV2 直接合成开播，若中文走 Qwen3 流式 150ms 首包开播），并记录当前流式主动队列引用（按 `utterance_id` 绑定，受 `turnId` 与打断控制保护）。
   - `phase === 'stream_append'`：若当前正在播放同一个 `utterance_id` 且未被用户发言/打断/租约抢占，直接把新到达的 `segments[1]` 追加到播放队列，并复用现有 `createPrefetchEntry` 后台预合成 WAV，实现第 0 段到第 1 段 **0ms 间隙无缝衔接**。
   - `phase === 'stream_done'`：标记该 `utterance_id` 流结束；若用户中途打断、切静音或租约失效，立即中止并丢弃后续追加段。
2. 核查 `sbv2_anchors.py`：若更新 `js/dialogue-controller.js`，按既有链式校验规则仅追加这一步受审摘要转换（保持前置哈希严格校验），并运行 `8/8` 裸 `jsc -m` 与零危险 HTML API 检查。

---

### WP-3：桌宠端“滑窗即发 + 异步字幕 OCR + 单次合并上传”

**涉及文件**：
- `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`（L955-1020, L1410-1430, L1635-1700, L2060-2395, L2730-2750）
- `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift`（按需扩展 `ProactiveTriggerPayload` 可选内联帧字段）
- `Megumin_Live2D_Studio/server.py`（`_handle_proactive_trigger_post` L5399-5425，支持可选 `inline_frame` 并保持 `attachment_id` 100% 向后兼容）

**具体改动**：
1. **“向后回溯的滚动历史画廊”取代“清空后再往前硬等 3 帧”**（既保起承转合，又砍掉约 0.8～1.0s 等待）：
   - **设计意图对齐**：攒连续多帧是为了让模型看清故事的起承转合、绝不断章取义；同时让模型自主决定何时开口、何时保持沉默继续观察。
   - **核心改造（区分“历史前情缓冲”与“本轮新变化帧”）**：
     - 在同一窗口未切换、权限未失效的前提下，本机内存持续维护一个有界滚动历史缓冲（例如保留最近 `l3FrameLifetime=30s` 内的关键帧），**不再因为进入静态退避（L1653）、播音忙碌（L2164）或刚发完上一轮请求（L2377）就把前序铺垫帧全部清空**（切窗、锁屏、撤权、切模型时依然立即清空，严格守住隐私红线）。
     - 当画面出现明显转折/变化时，如果滚动历史里**已经攒有足够的近期前情帧**（使「前序铺垫帧 + 当前新帧」组成 **>= 2～3 张**有效连续序列，且带清晰时间差标注），即可**0 额外等待立刻发出**，让模型立刻看到完整的前后对比并自主决定是马上吐槽还是继续安静观察；
     - 若刚切进新窗口或历史缓冲里**尚未攒够连续对比帧**（例如刚打开新视频只有第 1 帧），则仍按原有短节奏补采至连续多帧（或待画面稳定 `settled`）再发，避免孤立单帧断章取义。
   - **严格保留现有 `l3Budget`（2/3/6 组/分钟）漏桶与最多 1 路在途请求限制**，以及模型通过 `segments: []` 与 `next_look_s` 自主控制发言节奏的自由，不推高账单。
2. **视频模式取消主路径全屏 `.accurate` OCR，改为异步底部字幕条 `.fast` OCR**：
   - 给 `OCRProviderProtocol` / `VisionOCRProvider` 增加带默认实现的 `regionOfInterest: CGRect?`（向后兼容所有测试桩）。
   - 当 `screenMode == .L3 && category == .video` 时：
     - 采样主路径**零阻塞等待 OCR**，直接使用上次异步产出的同窗口脱敏字幕文本作 `local_hint`（切窗/撤权时立即清空防串窗）；
     - 按既有冷却节流（例如每 2～3 秒且非静止）在后台异步对画面底部字幕区域（Vision 归一化坐标 `x: 0.04, y: 0.0, width: 0.92, height: 0.28`）跑 `.fast` OCR，专抓字幕人名与关键词供活动记忆和角色图库检索。
   - 非 `.video` 场景（如 IDE/文档/浏览器文章）保持既有 OCR 策略不变。
3. **3 次串行本地 HTTP 缩减为 1 次**：
   - `runSampleTick` 在 `screenMode == .L3` 时参考 L4 逻辑，延迟发送 `/api/perception/screen`：如果本 tick 决定发 `/api/proactive/trigger`，由后端在 `handle_proactive_trigger` 中顺便刷新 `record_screen_perception` 快照，跳过多余的第 1 次 HTTP（若本 tick 未触发，则照常上报感知快照）。
   - `server.py` `_handle_proactive_trigger_post` 将 `max_bytes` 放宽至 `MAX_MULTIMODAL_BODY_BYTES`，允许载荷携带可选 `inline_frame`（与 `/api/attachments/stage` 同构：最新 JPEG + `preceding_frames`），在 `handle_proactive_trigger` 入口经同一安全校验/魔数检查后直接转入内存 `StagedAttachment` 并在本轮消费后立即销毁；原有 `attachment_id` 路径和 `/api/attachments/stage` **100% 保持原样兼容**。
   - 切窗/锁屏/撤权取消时：若已走内联上传，发轻量的失效通知（复用现有 `discard_only` 或取消端点 + epoch 推进），确保在途请求及时中止且不落记忆。

---

### WP-4：看视频认人质量与活动记忆稳定性顺带加固

**涉及文件**：
- `Megumin_Live2D_Studio/agent_brain.py`（L10668-10676 附近）
- `Megumin_Live2D_Studio/activity_library.py`（全文件 276 行）
- `Megumin_Live2D_Studio/activity_memory.py`（全文件 223 行）

**具体改动**：
1. **已绑定窗口下的角色参考图按需补带（解决全屏追剧后半段脸盲）**：
   - 现状（`agent_brain.py` L10668-10676）仅在 `active_window not in active_windows`（即首次进入该窗口时）带入 `references`。
   - 改进：即使窗口已绑定到当前作品，只要本轮 `local_hint`（字幕）或近期观察提到了 `activity_library` 中已有头像、但**最近 N 轮（如最近 3 轮或 90 秒内）未曾随图发送过**的角色名，仍允许按需补带最多 1～2 张对应低清参考图（记住每角色最近发送时间防重复浪费 Token），兼顾认人准确率与成本。
2. **`activity_library.py` SQLite 韧性与防误匹配加固**：
   - 开启 `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;` 与 `timeout=5.0`（保留原有 `0o600`、`secure_delete=ON`、`trusted_schema=OFF`、`foreign_keys=ON` 与防符号链接检查）；
   - 增加 `_closed` 标志防止停机后晚到请求重开泄漏连接；
   - 收紧短 ASCII 键匹配（如纯 ASCII 且长度 `<= 2` 的键要求词界匹配而非任意子串 `instr`，避免 `"AI"`/`"OP"`/`"Go"` 误命中普通英文单词），并为 `topics`/`notes`/`portraits` 增加合理软上限与最近最少使用淘汰，防止长期追剧后全表扫描退化；
   - `crop_portraits` 补捕 `TypeError`，出错时打印不含敏感内容的精简错误码日志便于排障。

---

## 五、验证与前后实测验收设计

### 5.1 离线回归（隔离数据，严禁触碰正式数据库）
1. **Python 双运行时全量离线测试**（`.venv_qwen` 3.12 与宿主机 `python3` 3.14 均跑，隔离环境变量与临时目录）：
   - `python3 -m unittest discover -s tests -p 'test*.py'`
   - `python3 -m unittest discover -s tests -p 'suite*.py'`
2. **新增针对性单测**（建议新增独立套件如 `tests/suite_l3_low_latency.py` + Swift `AdaptiveL3Tests.swift` 追加用例）：
   - **首句早发布验证**：使用可控分段吐出的本地测试桩（第 0 段 0.3s 吐出、尾部 `visual_gist` + `continuity` + `portraits` 延迟 2.0s 才吐完），断言 SSE 首段发布耗时 `< 0.5s`（远小于整包 2.3s），且尾部完成后记忆与裁剪正确异步落盘、不二次播报；
   - **中文 + 日语双路径验证**：确认中文与日语模式都能享受首句早发布，第 2 段 `stream_append` 能无缝追加；
   - **静默观察 / 工具调用零误播**：首字段 `{"segments":[]}` 或 `{"tool_call":...}` 绝不触发 `stream_start`；
   - **取消与打断保护**：首段吐出前切窗/撤权/用户发言 → 0 发布、0 记忆写入；首段播报中途用户打断 → 丢弃后续 `stream_append` 且不抢占 P0；
   - **桌宠端滑窗即发 & 异步字幕 OCR & 1 次合并 HTTP**：验证模拟时钟下画面突变 0 攒帧即发（携带前序帧 + 896px 最新帧）、视频模式主路径 OCR 耗时不被阻塞、旧 `attachment_id` 兼容路径依然全绿；
   - **已绑定窗口新出场角色参考图召回** & `activity_library` WAL/关闭防护/短英文词防误匹配测试。
3. **前端与门禁检查**：`8/8` 裸 `jsc -m`、零危险 HTML API、`realtime_hub.py < 800` 行、正式三/四库测试前后零写入。

### 5.2 真实链路延迟前后对照实测（隔离端口如 `:8792` + 隔离三/四库）
1. **先保留改造前基线测量**，改造后再用**同一组合成高清视频帧序列（含人物出场 + 字幕变化 + 动作反转）**与**同一主力模型（至少测当前常用模型如 GPT-6.1 Terra / DeepSeek Flash / Gemini 3.8 Flash 之一，条件允许测 2 档）+ 真实本地 SBV2 / Qwen3 + Chrome 音频图**做同口径前后对照，记录：
   - `T_capture_to_send`（画面突变 → 发出请求，目标从 ~1.1s 降至 **< 0.3s**）
   - `T_send_to_first_sse`（发出请求 → SSE 首段发布，目标较整包缩短 **1.0～2.5s**）
   - `T_first_audio_ms`（从画面突变到浏览器音频图首次非静音，目标 **~1.8～2.5s**，对比改造前 **~4.5～5.5s**）
   - `T_total_envelope` & `continuity` / `portraits` 后台落库校验（确认首响提前的同时，剧情记忆与角色头像 100% 完整落库且未降画质）
   - Token 用量对照（确认单轮图片与总 Token **零暴涨**，每分钟请求数仍严守预算）
   - 中途打断至静音耗时与恢复播放验证。
2. **原生包签名构建与自检**（仅在先优雅退出已有桌宠后执行）：
   - `./Megumin_Desktop_Pet/scripts/build_app.sh`
   - `codesign -d -r- Megumin_Desktop_Pet/build/MeguminDesktopPet.app`（确认沿用固定 `Megumin Local Dev` 证书指定要求，绝非临时 ad-hoc）
   - 按 `Megumin_Desktop_Pet/README.md` 执行 `--check-screen-access` 校验录屏权限。

---

## 六、多 Agent 建议分工（供新对话执行）

| 角色 | 职责范围 |
|---|---|
| **Worker A（后端流式早发布与锁外落库）** | 负责 `l3_stream.py`、`proactive_dispatch.py`、`agent_brain.py`（L3 协议键序 + 流式回调 + 锁外异步裁剪/落库），保持 `realtime_hub.py` 严守 `< 800` 行。 |
| **Worker B（桌宠端滑窗/OCR/合并上传）** | 负责 `ScreenPerceptionEngine.swift`、`PetContracts.swift`、`server.py`（可选 `inline_frame` 合并入口），以及对应 Swift XCTest。 |
| **Worker C（前端流式续播 + 认人记忆加固）** | 负责 `js/dialogue-controller.js`（`stream_start` / `stream_append` / `stream_done` 无缝续播）、`activity_library.py` / `activity_memory.py`（WAL/防误匹配/已绑定窗口按需补带参考图）。 |
| **Worker D（独立验收与前后延迟基准）** | 改造前先测隔离基线，改造后独立跑全量双 Python + Swift 回归、前后延迟/质量/认人/Token 对比实测与边缘缺陷对抗审查。 |
| **主 Agent（集成、锚点与交付）** | 统筹共享文件（特别是 `agent_brain.py` 与 `sbv2_anchors.py`），解决合并冲突，完成固定证书签名构建、隔离真机验证与交接报告，不擅自 `git commit`/`push`。 |

---

## 七、交付要求

1. 产出交接记录 `doc/handoffs/2026-12-25-l3-video-latency-implemented.md`，附前后对照延迟表、实测样本（证明画质、认人与跨集记忆未降级）、Token 用量、全量测试结果及未验证缺口；
2. 遵循用户规则与项目配置：保护已有未提交工作、保留正式库与用户原设置、不擅自提交/推送/发布。
