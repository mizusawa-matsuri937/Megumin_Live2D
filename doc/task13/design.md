# Task 13：惠惠桌宠 L4 全场景无条件出声、全链路 Token 消耗深度削峰（80%+ 省费）与热路径 10x–100x 性能优化 技术设计

本设计对应 [spec.md](spec.md) 的 `R01..R12` 与 `AC00..AC11`，并与 [tasks.md](tasks.md)（`T13-00..T13-07`）和 [checklist.md](checklist.md) 严格对齐。文中明确区分 **`[已核实代码事实]`**、**`[默认设计值]`** 与 **`[估算值]`** 三态标记，并给出完整的**系统工程思维链（Engineering Reasoning Chain）**与量化账单。

---

## 1. Task 12 独立 Review 实证结论与系统工程性能/Token 思维链剖析

### 1.1 Task 12 落地质量独立审计与发现的 4 项问题

- **`[已核实代码事实]` 已通过基线**：Task 12 已通过 `ALL_8_PLAN_GATES_OK`（`122` 处只读锚点零改动、`realtime_hub.py` `788` 行 `< 800`、双 Python `suite_task12` `7/7` 通过、正式三库零污染）。
- **审计发现的 4 项功能缺口与可靠性隐患（全部纳入 Task 13 闭环）**：
  1. **`[已核实代码事实]` `P0` · `L4` 模式在播放全屏视频、全屏非游戏应用或残留静音锁时被静默**（覆盖 `R03` / `AC02`）：
     - [ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift) 第 `1132-1149` 行 `resolveVoiceOverride` 在 `isFullscreen == true` 时：遇到 `.video` 返回 `policy.video`（默认 `"silent_bubble"`），遇到 `.browser`/`.ide`/`.document` 等 `default` 分支硬编码返回 `"silent_bubble"`；
     - [realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py) 第 `662-664` 行对 `front_cat == "video"` 同样查 `fullscreen_voice_policy["video"]`（默认静音），且若此前开过 `专注静音`（`pet_focus_mode == "silent_bubble"` 或 `global_muted == True`），受锁前端 [js/dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 第 `5377-5378` 行也会拦截出声；
     - [StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift) 第 `662-701` 行「看屏模式」子菜单底部仅有全屏视频、`L2` 全屏游戏、`L3` 全屏游戏三项，缺少 `L4` 全场景随时允许出声的明确策略项。
  2. **`[已核实代码事实]` `P1` · Swift 菜单单测在无 WindowServer 无头/沙盒环境下越界 `SIGTRAP` 崩溃**（覆盖 `R09` / `AC07`）：
     - `MenuStatusBarAndRegionCaptureTests.swift:1137, 1157` 直接调用 `NSMenu.performActionForItem(at:)` 并紧接无保护下标 `scripts[0]`；在无 WindowServer 连接的沙盒/SSH 环境中 `performActionForItem` 不触发 `target/action`，导致 `confirmCalls == 0` 并在 `scripts[0]` 触发 `ContiguousArrayBuffer.swift:692: Fatal error: Index out of range`（`signal code 5`）。
  3. **`[已核实代码事实]` `P1` · `ProactiveTriggerPayload` 漏传应用名称与 Bundle ID 造成跨请求时序竞态**（覆盖 `R09` / `AC07`）：
     - `ScreenPerceptionEngine.swift:1569-1578` 仅发送 `frontmostCategory`，未携带已采集的 `appName`、`bundleId`、`windowTitle`，完全依赖前一拍 `POST /api/perception/screen` 先落库，既多一次回环 HTTP 往返，又在乱序或超时时退化为 `"desktop:video"`。
  4. **`[已核实代码事实]` `P2` · 非 `json_object` 工具回合缺少本地平衡 JSON 包络提取，轻微前后缀杂讯即触发整轮翻倍 Token 重试**（覆盖 `R09` / `AC07`）。

### 1.2 「看 11 张图 + 发 1 段对话」为什么消耗巨大？——全链路定量解剖思维链

基于实时代码实测，Task 12 下用户**连续看 `11` 张图 + 发送 `1` 段对话**的真实开销账单如下：

| 环节 | Task 12 现状（`[已核实代码事实]`） | 浪费根因解剖 | Task 13 工程优化方案（零能力损失） | 优化后开销（`[估算值]`） |
| --- | --- | --- | --- | --- |
| **1. 自动看图图像编码与多模态瓦片（×11 帧）** | `defaultMaxLongEdge = 1440`，JPEG `0.84`（`~420KB`/帧），Gemini Vision 按 `>768px` 拆分为 `4~6` 个瓦片（`~1,548` 图像 Token/帧），且静态帧照常重传 | 主动看图只需感知场景主体与增量变化，无需 `1440px` 印刷级像素；`frameDiff < 1.8%` 的同窗口静态画面重复烧多模态调用 | ① 自动看屏分级：`L4=768px`、`L2/L3=896px`、JPEG `0.72`（单瓦片 `258` Token，按需截屏保留 `1440px`）；② `frameDiff < 0.018` 且 `45s` 内同场景已观察帧免传图直接复用视觉脉络 | 动态帧图像 Token **`-83%`**（`1548 -> 258`），静态帧 **`-100%`**（`0` 调用） |
| **2. 视觉模型输出预算（×11 帧）** | `maxOutputTokens = 1536`，提示词要求“350字以内细致描述构图配色”，每帧耗时 `~2.5s` | 构图配色套话对 `<=65` 字的一句话吐槽完全冗余，拖慢 TTFS 并挤占下游上下文 | `proactive_compact=True`：`maxOutputTokens = 320`，`<=80` 字极简直击主体与新增变化 | 视觉输出 Token 与解码耗时 **`-75%`** |
| **3. 主动吐槽人设与双跳串行（×11 帧）** | **每一帧**吐槽都重发完整 `7,387` 字 [persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)（含 `11` 服装协议与 `7` 个长故事示例）+ `6` 条完整原始 JSON 历史 + `max_tokens=2048`（约 `8,990` 字/帧） | 主动气泡从不输出 `costume_action` 也从不讲 5 段长故事；Gemini 档位本就原生多模态却拆成 `2` 次串行 API 调用 | ① `deepseek` 主动吐槽专用 `PROACTIVE_COMPACT_PERSONA_TEXT`（`~1,180` 字，`-84%` 且 `100%` 命中 KV 前缀缓存，`max_tokens=256`）+ 口语紧凑历史；② Gemini 档位**单通多模态直出**（`1` 次调用替代 `2` 次） | 主动对话输入体积 **`-82%`**，Gemini 档位调用次数 **`-50%`** |
| **4. 常规聊天工具定义与格式重试（×1 轮）** | 每句闲聊必发全部 `10` 个工具 Schema（`4,376` 字）+ 引导块（`650` 字）且被迫关闭 `response_format: json_object` | `85%+` 日常闲聊/看球接话无任何外部工具意图，白烧 `~1,700` Token 且一旦夹杂散文即触发第 2 遍全量重试（`2×` Token） | 高召回确定性工具能力路由器：纯闲聊走 `tools=None` + `json_object` 快车道；工具回合仅挂匹配域 `1~4` 个精简 Schema + 平衡 JSON 包络提取自愈 | 闲聊省去 **`100%` 工具 Token**，重试率趋近 **`0%`** |
| **5. 25 轮历史与三重记忆回声（×1 轮）** | `25` 轮助手历史全发原始多字段 JSON；非换装闲聊每轮发 `780` 字换装目录讲义；同一看球记录在 `dialogue_turns`、`l1_context`、`recent_proactive_context` 重复出现 `3` 次；`L4` 中途抢跑 `8192`-Token L2 整合 | 旧历史无需 `intensity/flavor/costume_action` 包装；同一看屏脉络跨层未去重 | 保留最近 `4` 轮完整双语 JSON、前 `21` 轮助手消息紧凑化；非换装闲聊发 `~110` 字紧凑装扮行；跨层去除重复 `[桌面陪伴记忆:` 回声；`L4` 期间延后云端 L2 整合 | 常规对话动态与历史膨胀削减 **`~50%`** |

- **`[估算值]` 综合收益汇总（「11 张看图 + 1 段 25 轮背景对话」）**：
  - Task 12 基线：约 **`108,000` 原始 Token**（`23` 次上游 API 调用）；
  - Task 13 优化后：约 **`20,500` 原始 Token**（原始 Token 削减 **`~81%`**；计入 `258` 单瓦片图像与 `90%` KV 前缀缓存折扣后，**等效 API 计费成本降至原来的 `~10%`（节省约 `88%~90%` 费用）**！）。

### 1.3 全栈架构与快车道数据流图

```mermaid
flowchart LR
    subgraph NativeSwift["macOS 原生桌宠 (10x-100x 本地热路径)"]
        CapCache["SCShareableContent 10s 缓存 + ImageIO 单通 JPEG"]
        Tier["分辨率分级: L4 768px / L2-L3 896px / 按需 1440px"]
        StaticGate{"frameDiff < 0.018 且 45s 同场景已看?"}
        L4Voice["L4 无条件 allow_voice + 自动解静音锁"]
    end

    subgraph BackendBrain["Studio 后端智能体 (省 Token + 单通快车道)"]
        SanCache["sanitize_agent_text O(1) 快筛 + 2048 LRU + .env mtime 缓存"]
        ModeCheck{"Gemini 多模态档位?"}
        OnePass["单通多模态直出 (1 RTT 同时看图+惠惠吐槽 JSON)"]
        CompactVis["HydrogenVision 紧凑增量 (<=80字, max=320) + 紧凑人设前缀缓存"]
        ToolRouter{"高召回工具域路由"}
        FastChat["纯闲聊快车道: tools=None + json_object + 三重记忆去重"]
        ScopedTool["按需挂载 1~4 精简工具 + 平衡 JSON 自愈提取"]
        TTSProxy["/api/synth/qwen/stream 用户态缓冲批量排空零抖动转发"]
    end

    CapCache --> Tier --> StaticGate
    StaticGate -->|"是: 0 图像上传 / 0 视觉调用"| CompactVis
    StaticGate -->|"否: 单瓦片 <=220KB 上传"| ModeCheck
    L4Voice --> BackendBrain
    SanCache --> ModeCheck
    ModeCheck -->|"gemini_flash / hydrogen"| OnePass
    ModeCheck -->|"deepseek"| CompactVis
    ToolRouter -->|"无外部工具线索"| FastChat
    ToolRouter -->|"命中工具/查询线索"| ScopedTool
    FastChat --> TTSProxy
    ScopedTool --> TTSProxy
```

---

## 2. 核心模块详细接口与算法设计

### 2.1 `L4` 全天候随时随地允许出声（`R03` / `AC02, AC09`）

1. **原生语音策略恒等式（[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)）**：
   - `resolveVoiceOverride(isFullscreen:category:mode:policy:)` 首行直接判定：当 `mode == .L4` 时，无视 `isFullscreen`、`category`（`.video`、`.game`、`.browser`、`.music`、`.ide` 等）与 `policy`，直接返回 `VoicePolicy.allowVoice.rawValue`（`"allow_voice"`）。
2. **服务端与前端静音锁双向联动（[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)）**：
   - **`[已核实代码事实]`** `realtime_hub.py` 当前 `788` 行（上限 `< 800` 行）：
     - 在 `update_sync_state` 中：若新状态 `screen_mode == "L4"`，自动同步置 `self.state.pet_focus_mode = "normal"` 且 `self.state.global_muted = False`；反之若处于 `L4` 时收到显式静音请求（`pet_focus_mode == "silent_bubble"` 或 `global_muted is True` 且同次请求未显式指定 `screen_mode == "L4"`），自动将 `self.state.screen_mode` 退回 `"L2"`（确保持久不变量：`screen_mode == "L4"` 期间永远不处于静音态，受锁文件 `js/dialogue-controller.js:5377` 永远放行本地发声）；
     - 在 `handle_proactive_trigger` 中：`voice_ok = True if eff_sm == "L4" else (...)`（净增 `<= 4` 行，总行数 `<= 793 < 800`）。
   - 在 `PetAppDelegate.handleMenuAction(.setScreenMode(.L4))` 与 `index.html` `applyPetScreenModeUI('L4')` 中：确认开启 `L4` 后同步解除本地 `focusMode` / `globalMuted` 静音按钮高亮，并在警示气泡文案中注明 `全场景随时允许出声（含播放视频与后台音频）`；同时在 `index.html` `onProactiveUtterance` 中当 `payload.willSpeakLocally === true` 时主动执行 `audioBus.unlock()` / `audioBus.audioCtx.resume()` 防止后台播放视频时 WebAudio 被系统挂起。
3. **「看屏模式」子菜单新增 `L4` 出声策略展示项（[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)）**：
   - 在 `buildScreenModeSubmenu` 分隔线下方（`fs.video`、`fs.gameL2`、`fs.gameL3` 之后）新增第四项：
     - `title`: `"L4 全场景随时允许出声（含视频/后台音）"`
     - `id`: `"\(idPrefix).fs.allL4"`
     - `state`: `activeMode == .L4 ? .on : .off`
     - `action`: `.setScreenMode(.L4)`（未处于 `L4` 时点击即可经高耗 Token 确认弹窗一键进入 `L4` 全场景出声；已处于 `L4` 时保持勾选 `.on`）。

### 2.2 看图主动吐槽省 Token 与单通多模态架构（`R04, R05, R07` / `AC03, AC04, AC06`）

1. **原生分辨率分级、静态帧零传图与 `ImageIO` 单通编码（[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)）**：
   - **`[默认设计值]`** 分辨率与压缩参数：
     - `L4` 自动采样：`maxLongEdge = 768`，JPEG `quality = 0.72`，`maxBytes = 225_280`（`220KB`）；
     - `L2` / `L3` 自动采样：`maxLongEdge = 896`，JPEG `quality = 0.74`，`maxBytes = 262_144`（`256KB`）；
     - 按需 `handleScreenCaptureRequest`（`read_screen_context` 工具）：保留 `defaultMaxLongEdge = 1440`，JPEG `quality = 0.82`。
   - **静态帧视觉复用判定**：在 `ScreenPerceptionEngine` 记录 `lastVisualTriggerWindowKey: WindowKey?` 与 `lastVisualTriggerAt: Date?`。当 `mode == .L4`（或 `.L3`）、`!windowChanged`、`frameDiffScore < 0.018` 且距 `lastVisualTriggerAt` `<= 45.0s` 时，**跳过** `encodeFrameJPEG` 与 `/api/attachments/stage` 上传，直接在 `ProactiveTriggerPayload` 中置 `attachmentId = nil`、`reuseLastVision = true`、`frameDiffScore = frameDiffScore` 及自包含 `appName`/`bundleId`/`windowTitle`！
   - **`SCShareableContent` `10s` 缓存 + `ImageIO` 单通编码 + `L4` 按需 OCR**：

```swift
import CoreGraphics
import Foundation
import ImageIO

enum FastJPEGTranscoder {
    static func encodeSinglePass(cgImage: CGImage, quality: Double) -> Data? {
        let mutableData = CFDataCreateMutable(nil, 0)!
        guard let dest = CGImageDestinationCreateWithData(
            mutableData,
            "public.jpeg" as CFString,
            1,
            nil
        ) else {
            return nil
        }
        let props: [CFString: Any] = [
            kCGImageDestinationLossyCompressionQuality: min(1.0, max(0.2, quality)),
        ]
        CGImageDestinationAddImage(dest, cgImage, props as CFDictionary)
        guard CGImageDestinationFinalize(dest) else {
            return nil
        }
        return mutableData as Data
    }
}
```

2. **紧凑看屏人设 `PROACTIVE_COMPACT_PERSONA_TEXT` 与 Gemini 单通多模态直出（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)）**：
   - **`[默认设计值]`** `PROACTIVE_COMPACT_PERSONA_TEXT` 控制在 `1,050~1,250` 字，浓缩 [persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt) 核心灵魂（红魔族大魔法师惠惠、并肩搭档关系、五态 `です・ます` 敬体与古风 `〜がいい/〜せよ` 禁接 `です`、cp932 纯日文禁混简中字/括号动作/模板傲娇、8 情绪与红眼禁令、`{"segments":[{"ja":"...","zh":"...","emotion":"...","lang":"ja"}]}` 唯一 JSON 输出），剔除主动一句话吐槽永不使用的 `11` 套服装目录、`costume_action` Schema 与 `7` 组长篇多段示例。
   - **历史口语紧凑化（保持消息条数 `100%` 兼容 `suite_task12::test_ac02`）**：将 `generate_proactive_segments` 读取的 `3` 轮近期对话（`6` 条消息）中 `assistant` 侧冗长 JSON 字符串提取为纯口语台词文本（`<= 110` 字/条），消息角色与条数（`6 + 1 = 7` 条非系统消息）保持完全一致。
   - **Gemini 档位单通多模态直出（`_generate_proactive_multimodal_single_pass`）**：当 `rt_cfg.model_profile in ("gemini_flash", "gemini_hydrogen")` 且存在已暂存图像帧、非自定义测试桩客户端时，直接向原生 Gemini `:generateContent` 发送 `[inlineData(image), text(紧凑惠惠看屏指令 + 前序脉络 + 近期短时记忆)]`（`responseMimeType: "application/json"`，`maxOutputTokens: 448`，`gemini-4-hydrogen` 用 `thinkingLevel: "LOW"`、`gemini-3.6-flash` 用 `"MINIMAL"`），一次请求直接返回 `{"visual_gist": "...", "segments": [...]}`，将串行 `2` 次网络 RTT 降为 `1` 次！

### 2.3 常规对话按需工具路由、`json_object` 快车道、上下文去重与平衡 JSON 自愈（`R06, R08, R09` / `AC05, AC06, AC07`）

1. **零 LLM 高召回确定性工具能力路由器 `select_turn_tool_definitions`（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)）**：
   - **硬锁合规**：不使用被 `suite_task9:4923` 禁止的旧符号名，不增加任何规划 LLM 调用。
   - 将 `10` 个工具划分为 `6` 个正交能力簇，采用**宁宽勿漏（High-Recall Inclusive Matching）**词表匹配当前 `user_message`：
     - `files`（`search_local_files`）：匹配文件/文档/目录/桌面/下载/报告/简历/合同/发票/讲义/笔记/总结/代码/资料/放哪/在哪及常见扩展名（`pdf/docx/md/txt/csv/py/swift/json` 等，100% 覆盖 `suite_task9` 全部 10 句中文口语表达）；
     - `web`（`web_search`, `web_fetch_url`）：匹配 `http://`/`https://`/网址/链接/网页/搜索/搜一下/查一下/最新/新闻/比分/汇率/股价/百科/官网/热搜/发生什么等外部检索词；
     - `schedule`（`query_timers_and_schedule`, `manage_timer_pomodoro`, `manage_todo_calendar`）：匹配闹钟/倒计时/番茄钟/提醒/日程/日历/待办/备忘/几点开会/安排/分钟后/小时后；
     - `clipboard`（`read_clipboard_info`）：匹配剪贴板/复制/粘贴的内容；
     - `sys_media`（`get_system_and_music_status`）：匹配音乐/放什么歌/正在听/曲目/电量/电池/内存/系统状态；
     - `screen_app`（`read_screen_context`, `open_url_or_app`）：匹配屏幕/画面上/当前窗口/你看我这/打开应用/启动软件/打开网站。
   - **路由决策**：
     - 命中 `0` 个外部工具簇（典型日常闲聊、情绪安慰、中二咏唱、换装互动、或直接针对已注入 `[近期看屏主动陪伴记录]` 的球赛吐槽接话）：**快车道** `tools = None`、`include_response_format = True`（激活 `response_format: {"type": "json_object"}` 硬件约束），立省 `5,026` 字工具定义与引导块！
     - 命中 `1~N` 个工具簇：仅组装命中簇的工具 Schema（并对 `build_openai_tool_definitions` 描述文字做无损精简，全集从 `4,376` 字压至 `<= 2,700` 字，单簇仅 `220~750` 字）；若含泛化任务祈使词（如 `"帮我查"`、`"帮我找"`）且未命中具体子簇，安全回退精简全集以确保 `0` 漏召回。
2. **上下文瘦身与三重记忆去重（[server.py](../../Megumin_Live2D_Studio/server.py)）**：
   - **旧历史紧凑化**：保持 `25` 轮（`50` 条消息）长度不变；最近 `4` 轮（`8` 条消息）保持原始完整 JSON，前 `21` 轮 `assistant` 消息在不改变合法 `{"segments":[...]}` 结构的前提下剥离 `intensity`/`flavor`/`costume_action` 并合并多段台词摘要，削减历史字符约 `45%`；
   - **装扮块按需紧凑化**：当 `not inquiry_hit and explicit_req is None and not must_comply_now and auto_ctx is None and not prior_refusal` 时，`_build_costume_dynamic_context` 保留 `[当前装扮状态与换装协议]` 标题、当前 `outfit` 与 `standard` 三槽（魔导帽/披风/眼罩）状态，省略 `670` 字的 `11` 套完整目录与规则复述；
   - **看屏记忆去重**：当 `recent_proactive_context` 非空时，过滤 `l1_context` 中与当前活跃会话重复的 `[桌面陪伴记忆:` 归档回声，避免同一场球赛画面在单次请求中重复发送 `3` 遍；
   - **`L4` 期间延后云端 L2 整合**：`AgentBrain._archive_proactive_episode_batch` 在当前 `screen_mode == "L4"` 时仅执行 `< 1ms` 本地 `enqueue_turn_archive`（立即可被本地 FTS5 检索），暂不触发 `8192`-Token 云端 L2 整合；待切离 `L4`（如切回 `L2`/`L0`）或空闲计时器到点时统一整合。
3. **平衡 JSON 包络提取器 + 高频脱敏 LRU 缓存（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)）**：

```python
import functools


def extract_balanced_segments_json(raw_text: str) -> str | None:
    if not raw_text or '"segments"' not in raw_text:
        return None
    n = len(raw_text)
    start = raw_text.find("{")
    while start != -1 and start < n:
        depth = 0
        in_str = False
        esc = False
        for idx in range(start, n):
            ch = raw_text[idx]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        cand = raw_text[start : idx + 1]
                        if '"segments"' in cand:
                            return cand
                        break
        start = raw_text.find("{", start + 1)
    return None


@functools.lru_cache(maxsize=2048)
def _cached_clean_short_text(s: str, single_line: bool, max_chars: int, strip_injection: bool) -> str:
    return s
```

4. **前端 `AudioContext` 主动唤醒守卫（[index.html](../../Megumin_Live2D_Studio/index.html)）**：

```js
function ensurePetAudioContextAwakeForSpeech(willSpeak) {
  if (!willSpeak || !audioBus) return false;
  if (typeof audioBus.unlock === 'function') {
    try {
      audioBus.unlock();
    } catch {}
  }
  const ctx = audioBus.audioCtx || audioBus._audioCtx;
  if (ctx && ctx.state === 'suspended' && typeof ctx.resume === 'function') {
    Promise.resolve(ctx.resume()).catch(() => {});
    return true;
  }
  return false;
}
```

### 2.4 阶段、规则与 AC 拓扑映射矩阵

| 阶段 | 核心组件与职责 | 覆盖规则 | 对应验收项 |
| --- | --- | --- | --- |
| `T13-00` | `doc/task13/{spec,design,tasks,checklist}.md` 四文件完整性、`128` 只读锚点、`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` 工具链与工作区零扰动门禁 | `R01, R12` | `AC00` |
| `T13-01` | `task13_baseline/` `0o444` `.bak` 只读备份、`manifest.sha256.json`、在线生产 `:8790`/`:18761` 与正式三库基线锁 | `R01, R02` | `AC01` |
| `T13-02` | `L4` 全天候随时允许出声全栈打通、静音锁双向互锁、看屏子菜单 `fs.allL4` 状态项、`AudioContext` 自动唤醒、`ProactiveTriggerPayload` 应用身份内嵌与无头 XCTest 防崩修复 | `R03, R09` | `AC02, AC07, AC09` |
| `T13-03` | 自动看屏单瓦片分辨率分级（`768px`/`896px` vs 按需 `1440px`）、静态帧 `frameDiff < 0.018` 零视觉调用复用、`proactive_compact` 视觉解析、`PROACTIVE_COMPACT_PERSONA_TEXT` 前缀缓存与 Gemini 单通多模态直出 | `R04, R05` | `AC03, AC04` |
| `T13-04` | 常规对话高召回工具域路由与 `json_object` 快车道、旧历史/装扮块瘦身与三重看屏记忆去重、`L4` 延后云端 L2 整合、平衡 JSON 包络提取自愈、`sanitize_agent_text` LRU 缓存/`.env` `STAT_MTIME_CACHE`/TTS 流式代理加速 | `R06, R08, R09` | `AC05, AC06, AC07` |
| `T13-05` | 原生 `SCShareableContent` `10s` 缓存、`ImageIO` 单通 JPEG 编码、`L4` 按需跳过阻塞 OCR，新建 `suite_task13_perf_token_and_l4_voice.py`（含 `11图+1对话` 省 Token 基准测试）与 Swift XCTest 扩展 | `R01, R07, R10, R11` | `AC01, AC06, AC08, AC09` |
| `T13-06` | 重打包签名 `MeguminDesktopPet.app`，在独立 `:8791` + `/tmp` 隔离三库 + `MEGUMIN_USER_DEFAULTS_SUITE` 下完成全屏视频 `L4` 出声与省流真机 E2E 验证 | `R02, R11` | `AC10` |
| `T13-07` | 双 Python + Swift XCTest + `8` 裸 `jsc -m` 全量回归、九道计划门禁 `ALL_9_PLAN_GATES_OK`、[README.md](../../README.md) 与 `doc/handoffs/` 第 `25` 行归档收口 | `R11, R12` | `AC11` |

---

## 3. 异常恢复、边界防回退与四级回滚预案

### 3.1 边界保护与零能力损失防线

- **Gemini 单通多模态异常无感回退**：若上游 Gemini 在单通多模态 JSON 输出时遇到瞬时格式异常或 `5xx`，首先经 `extract_balanced_segments_json` 本地提取恢复，仍失败则无感回退至 `build_default_proactive_fallback_segments`，绝不抛出未捕获异常或中断 `L4` 连拍链路。
- **`realtime_hub.py` 行数硬预算**：当前 `788` 行，通过内联精简保持修改后 **`<= 794` 行 `< 800` 行**。
- **`128` 处只读锚点零妥协**：全部 `8` 份 `js/*.js`、`14` 份 `tests/test_*.py`、`suite_task{9,10,11,12}*.py`、磁盘 `persona.txt`、`llm_client.py`、`memory_store.py`、`rag_retriever.py` 保持字节级零改动。

### 3.2 四级应急回滚预案（基于 `task13_baseline/` `0o444` `.bak`）

1. **L1 单文件原子回滚**：依据 `Megumin_Live2D_Studio/data/backups/task13_baseline/manifest.sha256.json` 校验 `.bak` SHA-256 后单文件还原；
2. **L2 运行态出声/连拍紧急切换**：右键菜单或状态栏一键切回 `L2` / `L0` 或点击“专注静音”（`L4` 下点击“专注静音”即自动退回 `L2` 静音态并停止极速连拍）；
3. **L3 原生桌宠包回滚**：还原 `Megumin_Desktop_Pet/` `.bak` 后执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer bash Megumin_Desktop_Pet/scripts/build_app.sh` 恢复 Task 12 `.app`；
4. **L4 全量回滚至 Task 12 收口基线**：按 `task13_baseline/manifest.sha256.json` 批量拷回全部原件，移除 `suite_task13_perf_token_and_l4_voice.py` 与 `doc/task13/`，复跑 `T12-00` 门禁确认 `100%` 回到 Task 12 状态（严禁 `git reset --hard` 或 `git checkout -- .`）。
