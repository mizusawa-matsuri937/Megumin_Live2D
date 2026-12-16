# Task 14：惠惠桌宠 L4 实机哑火全链路根治、看屏菜单“双 L4 / L3+L4 同勾”重构与 L1–L3 按需看屏零编造防幻觉硬门禁 技术设计

本文档基于对实时运行日志 [studio_8790.log](../../Megumin_Live2D_Studio/logs/studio_8790.log)、正式库只读对话回合（`TURN 470..473`）及三端源码的逐行实证审计，给出对应 [spec.md](spec.md) `R01..R10` 与 `AC00..AC10`、驱动 [tasks.md](tasks.md) `T14-00..T14-07` 与 [checklist.md](checklist.md) 的完整技术设计。全文严格区分 **已核实代码事实**、**默认设计值** 与 **估算值**，所有 Swift/Xcode 构建与校验命令均显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，实施前在 `Megumin_Live2D_Studio/data/backups/task14_baseline/` 建立 `0o444` `.bak` 只读基线备份（`R01`、`R02` / `AC00`、`AC01`）。

---

## 1. 实机根因矩阵与组件职责划分

### 1.1 已核实代码事实（Verified Live & Code Facts）

1. **开启 L4 后“一声不发”的实时日志与源码闭环**（`R04`、`R06`、`R07`、`R08`）：
   - **已核实代码事实**：[studio_8790.log](../../Megumin_Live2D_Studio/logs/studio_8790.log) 记录了 `253` 次 `POST /api/perception/screen -> 200`（在切入 `L4` 期间每 `15s` 精确触发 `10` 次，即 `1.5s` 轮询），但 **`POST /api/attachments/stage` 为 `0` 次、`POST /api/proactive/trigger` 为 `0` 次**。
   - **已核实代码事实**：[build_app.sh](../../Megumin_Desktop_Pet/scripts/build_app.sh) 第 `47` 行采用裸 `codesign --force --deep --sign -` ad-hoc 重签名（实机 `CDHash=f8aec286...` 改变），导致 macOS `kTCCServiceScreenCapture` 旧授权静默失效；[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift) 第 `1673-1688` 行拿不到 `capturedImage`（`hasCapturedFrame == false`），在第 `2177` 行 `guard hasCapturedFrame else { return nil }` 直接返回 `nil`，退回第 `1796` 行每 `1.5s` 空发无图无字 `/api/perception/screen`；而 [PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift) 第 `566-585` 行未接线 `onCaptureDegradedChanged`、第 `1005` 行丢弃权限返回值，前端反而弹出 `"⚡ L4 超级模式已开启"` 成功气泡（[index.html](../../Megumin_Live2D_Studio/index.html) 第 `7994-7998` 行），第 `1677` 行 `onWatchSampleTriggered?()` 还在抓帧前先闪状态栏紫点。
   - **已核实代码事实（串联死穴）**：
     - [realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py) 第 `299` 行允许非音频连接 `pet-main-native` 在租约过期重连时抢走租约；第 `480-489` 行 `_assign_utterance_audio_target_locked` 在浏览器 `studio-xxxx` 持有未过期租约时将桌宠 `screen_proactive` 音频一直分给后台 `studio-xxxx` 并续期 `+45s`，致桌宠 `pet-main` 在 [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 第 `5375` 行判定静音；
     - [ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift) 第 `1930` 行请求 `/api/proactive/trigger` 沿用 `10.0s` 默认超时，小于后端 `deepseek` 双跳 `12s + 12s = 24s` 预算；
     - [PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift) 第 `780` 行 `NSApp?.activate()` 抢焦点后未归还，且 `excludedBundleIds` 默认未过滤 `com.megumin.desktop-pet`，首拍易误采自身；`PetBusyState.isSpeaking` 与 `isSuperModeAwaitingSpeechEnd` 缺超时看门狗；
     - [index.html](../../Megumin_Live2D_Studio/index.html) 第 `7773` 行 `audioBus.unlockAudio({ allowCreate: false })` 在零 DOM 点击下无法创建 `AudioContext`；且一旦前序回合报错使 [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 第 `3003` 行置 `this.state = 'error'`，第 `5398` 行 `this.state === 'idle'` 永久拒绝播放后续一切 `proactive_utterance`；
     - [agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py) 第 `10172` 行（`448`）、第 `2711` 行（`320`）、第 `10559` 行（`256`）未给 `gemini-4-hydrogen` `LOW` 思考 Token 留足余量，且第 `10375` 行在视觉失败时将 `ev_ctx` 脏写入 `visual_gist` 污染 `reuse_last_vision`。
2. **菜单“双 L4”与“`✓ L3` + `✓ L4` 同时打勾”的源码事实**（`R03`）：
   - **已核实代码事实**：[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift) 第 `653-660` 行已渲染 `L0..L4` 五档，第 `702-707` 行又重复添加了 `fs.allL4`（`action: .setScreenMode(.L4), checked: activeMode == .L4`）；而第 `690-700` 行 `L3 全屏游戏允许出声` 直接绑定持久化布尔值 `policy.gameL3 == "allow_voice"`（[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift) 第 `301` 行默认 `allow_voice`），不检查当前档位，导致切入 `L4` 时 `✓ L3 全屏游戏允许出声` 与 `✓ L4 全场景随时允许出声` 永远同时打勾。
3. **L2 按需看屏失灵并编造“高数习题集”的源码与数据库事实**（`R05`）：
   - **已核实代码事实**：`TURN 471` 用户问 `"你看看我正在干什么"` 被 [agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py) 第 `4182-4191` 行 `select_turn_tool_definitions` 漏判为 `None`（`tools=None`），模型顺着 `TURN 470` 的“高数”凭空编造；`TURN 472` 用户问 `"看我的屏幕"` 虽调了 `read_screen_context({})`，但第 `6577` 行默认 `need_visual=False` 跳过抓帧，把无权限空快照（`ocr_text=""`, `window_title=""`）配着 `"ok": True` 返回且无防幻觉约束，模型二次编造；`TURN 473` 用户问 `"现在再来看看屏幕"` 受历史幻觉污染不再调工具，三次编造。

### 1.2 组件职责边界

| 模块文件 | 是否在 `133` 只读锚点内 | Task 14 职责定位 |
| --- | --- | --- |
| `Megumin_Desktop_Pet/scripts/build_app.sh` | 否（纳入 `task14_baseline/`） | 签名身份优先级探测（`MEGUMIN_CODESIGN_IDENTITY` / `Apple Development` / `Megumin Local Dev` -> ad-hoc 兜底并输出 `CDHash` 与 TCC 刷新指引）（`R04` / `AC03`） |
| `Sources/MeguminDesktopPet/PetContracts.swift` | 否（纳入 `task14_baseline/`） | `ScreenWatchMode.L4.displayName` 合一、`PetMenuAction.openScreenCaptureSettings`、`ScreenPerceptionPayload` 降级字段、`ScreenFrameUploadPayload` 失败上报支持、`PetBusyState` `speakingStartedAt` `45s` 超时看门狗（`R03`, `R04`, `R05`, `R07`） |
| `Sources/MeguminDesktopPet/StatusBarController.swift` | 否（纳入 `task14_baseline/`） | 单 L4 分区化看屏子菜单（删除 `fs.allL4`，上下文化 `fs.video`/`fs.game` + L4 只读勾选 + 权限失效置顶跳转项），独立工作台关窗彻底释放 `contentView`（`R03`, `R06` / `AC02`, `AC05`） |
| `Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift` | 否（纳入 `task14_baseline/`） | `probeLiveCapturePermission()` 捕获 `-3801`、抓帧成功后闪紫点、按需抓帧无权限 `0ms` 回传 `SCREEN_PERMISSION_DENIED`、`/api/proactive/trigger` `30.0s` 超时、排除/回退 `com.megumin.desktop-pet` 自身、`nudgeSuperModeNow()` 与 `45.0s` 播音看门狗（`R04`, `R05`, `R07`） |
| `Sources/MeguminDesktopPet/PetAppDelegate.swift` & `PetWebBridge.swift` & `BackendSupervisor.swift` | 否（纳入 `task14_baseline/`） | 接线 `onCaptureDegradedChanged` 与桌宠头顶 `sendScreenPermissionAlert` 气泡、弹窗归还外部焦点、菜单乐观同步与去粘滞队列、开启 `L4` 夺回 `pet-main` 租约、`fetchSyncState` 补调 `handleObservedLease`、导航重载复位 `PetBusyState`（`R04`, `R06`, `R07`） |
| `Megumin_Live2D_Studio/agent_brain.py` | 否（纳入 `task14_baseline/`） | 扩充看屏路由词表、`_EXPLICIT_SCREEN_WATCH_RE` 服务端确定性看屏直通、`L2..L4` 缺省 `need_visual=True`、无权限 `0ms` 唤醒、【防伪造硬门禁】、推理模型 `maxOutputTokens` 余量与单通回退、零脏 `visual_gist` 与 `VISION_NET_ERROR` 透传（`R05`, `R08`） |
| `Megumin_Live2D_Studio/realtime_hub.py` | 否（纳入 `task14_baseline/`，严格 `< 800` 行） | `subscribe` 禁 `pet-main-native` 抢初始/过期租约；`_assign_utterance_audio_target_locked(..., prefer_pet=True)` 保障桌宠主动吐槽优先归属 `pet-main`（`R06` / `AC01`, `AC05`） |
| `Megumin_Live2D_Studio/index.html` | 否（纳入 `task14_baseline/`） | `ensurePetAudioContextAwakeForSpeech` 启用 `unlockAudio({ allowCreate: true })`、切入 `L4` 同步 `acquireAudioLease`、`onProactiveUtterance` 自愈复位空闲 `'error'` 态、`screenPermissionAlert` 与受阻音频气泡（`R04`, `R06`, `R07`） |
| `tests/suite_task13_perf_token_and_l4_voice.py` & `tests/suite_task14_l4_watch_menu_and_antihallucination.py` | `suite_task13` 纳入备份最小对齐；`suite_task14` 新建 | 对齐 `suite_task13` 中 `fs.allL4` / `allowCreate` / Hydrogen `maxOutputTokens` 三处旧断言并保留全量省 Token 基准；`suite_task14` 覆盖 `AC01..AC08` 全链路实证测试（`R01`–`R09`） |
| `llm_client.py`、`persona.txt`、`js/*.js`（8 模块）、`tests/test_*.py`（14 份）、`suite_task{9..12}`、`doc/task1..13` | **是（`133` 处只读锁死）** | **100% 字节级只读，零改动**（`R01` / `AC00`, `AC01`） |

---

## 2. 核心架构与数据流设计

```mermaid
flowchart TD
    Menu["看屏模式子菜单 (单 L4 + 分区 Header + 上下文化 fs.video/fs.game)"] -->|"切入 L1..L4"| PermProbe["probeLiveCapturePermission (CGPreflight + SCShareableContent -3801 预检)"]
    PermProbe -->|"无权限 / CDHash 失效"| AlertBubble["桌宠头顶红黄告警气泡 + 菜单置顶一键打开系统录屏设置"]
    PermProbe -->|"权限有效 + L4"| Lease["pet-main 夺回 audio_lease + 归还外部焦点 + 30s 超时连拍"]
    UserAsk["用户提问: 你看看我正在干什么 / 看我的屏幕"] -->|"_EXPLICIT_SCREEN_WATCH_RE 直通"| ReadScreen["read_screen_context (L2..L4 缺省 need_visual=True)"]
    ReadScreen -->|"无权限 0ms SCREEN_PERMISSION_DENIED 或空画面/空 OCR"| HardGate["can_see_screen_content=False + 防伪造硬门禁 (严禁编造高数/画面)"]
    ReadScreen -->|"抓帧成功 (1440px)"| Grounded["Hydrogen 真实画面观察 -> 惠惠有据回答"]
```

### 2.1 「看屏模式」子菜单单 L4 归一化与状态映射表（`R03` / `AC02`）

**默认设计值**：右键菜单（`MenuItemID.contextScreenMode`）与顶部状态栏菜单（`MenuItemID.statusScreenMode`）统一调用 `buildScreenModeSubmenu(idPrefix:includeFullscreenPolicy: true)`，彻底消除两处子菜单不一致与 `fs.allL4` 双 L4 项：

| 菜单分区 / 菜单项 Identifier | 标题 | `L0` 态 | `L1` 态 | `L2` 态 | `L3` 态 | `L4` 态 |
| --- | --- | --- | --- | --- | --- | --- |
| `\(idPrefix).openScreenCaptureSettings`（仅 `isCaptureDegraded && activeMode != .L0` 出现） | `⚠️ 录屏权限未生效（点击打开系统设置重开开关）` | 不显示 | 可点告警 | 可点告警 | 可点告警 | 可点告警 |
| `\(idPrefix).modeHeader` | `看屏档位（五选一）`（Section Header） | Header | Header | Header | Header | Header |
| `\(idPrefix).L0` .. `\(idPrefix).L4` | `L0`..`L4 · 超级模式（极速连拍 · 全场景出声）` | 仅 `L0` `.on` | 仅 `L1` `.on` | 仅 `L2` `.on` | 仅 `L3` `.on` | 仅 `L4` `.on` |
| `\(idPrefix).fsHeader` | `全屏免打扰出声设置`（Section Header） | Header | Header | Header | Header | Header |
| `\(idPrefix).fs.video` | `全屏看视频时允许出声` | `.off` 置灰 | 读写 `video` | 读写 `video` | 读写 `video` | **`.on` 只读置灰** |
| `\(idPrefix).fs.game` | `全屏玩游戏时允许出声` | `.off` 置灰 | `.off` 置灰 | 读写 `gameL2` | 读写 `gameL3` | **`.on` 只读置灰** |
| `\(idPrefix).fs.l4Hint`（仅 `activeMode == .L4` 出现） | `L4 超级模式下所有场景（含视频/后台音）均强制出声` | 不显示 | 不显示 | 不显示 | 不显示 | `.off` 只读说明 |

**方案权衡**：相比将全屏策略拆入三级子菜单，上述上下文化双开关方案既保留了一级展开即可切换全屏视频/游戏偏好的便捷度，又彻底消除了带 `L2`/`L3`/`L4` 前缀项与上方档位单选项的视觉混淆，从结构上保证了 `L0..L4` 永远只有 1 个勾，且在 `L4` 下直观展示视频与游戏出声均已被强制开启（`R03` / `AC02`）。

### 2.2 录屏 TCC 权限真实探测、构建签名稳固化与桌宠告警气泡（`R04` / `AC03`）

1. **`scripts/build_app.sh` 签名身份锚定**：
   - **默认设计值**：按 `MEGUMIN_CODESIGN_IDENTITY` 环境变量 -> 钥匙串 `Apple Development` -> 钥匙串 `Megumin Local Dev` 顺序查找有效代码签名身份；若命中证书则使用固定证书签名（使 macOS TCC 按证书 + `com.megumin.desktop-pet` 锚定权限，跨重编译不掉授权）；若本机无任何代码签名证书回退 `--sign -` ad-hoc 签名，构建末尾打印新二进制 `CDHash` 与一行系统设置录屏开关重开提示（零阻塞自动化构建）。
2. **`probeLiveCapturePermission()` 捕获 `-3801` 假阳性**：
   - **已核实代码事实**：macOS 进程运行期或 ad-hoc 重编覆盖 `.app` 后，`CGPreflightScreenCaptureAccess()` 可能返回缓存值，唯有实际调用 `SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)` 才会立即暴露 `SCStreamErrorDomain -3801` 权限拒绝。
   - `ScreenCaptureProviderProtocol` 新增默认实现兼容的 `func probeLiveCapturePermission() async -> Bool`：`SystemScreenCaptureProvider` 先检查 `CGPreflightScreenCaptureAccess()`，为 `true` 时再执行一次轻量 `SCShareableContent` 校验（若缓存未过期且已证实有效则直接命中，遇 `isPermissionError` 立即失效缓存并返回 `false`）。
   - `ScreenPerceptionEngine.runSampleTick()` 将 `onWatchSampleTriggered?()` 严格移至 `let frame = try await captureProvider.captureSingleFrame(...)` **成功返回之后**执行，彻底消除 `-3801` 失败时的状态栏紫点假闪。
3. **桌宠头顶权限告警气泡反掩盖机制**：
   - `PetWebBridge` 新增 `sendScreenPermissionAlert(mode: ScreenWatchMode, message: String) -> Bool`（派发 `CustomEvent('megumin:native', { detail: { type: 'screenPermissionAlert', ... } })`）。
   - 当用户在菜单切入 `L1..L4` 时，`PetAppDelegate` 先调用 `await perception.verifyAndRequestCapturePermission()`：
     - 若返回 **`false`（无权限）**：**不调用** `applyScreenMode` 的 `forceWarn: true` 成功提示（改为静默同步 `screenMode` 后立即调用 `bridge.sendScreenPermissionAlert`），在桌宠头顶弹出 `8000ms` 醒目气泡：`⚠️ 录屏权限未生效：请在「系统设置 → 隐私与安全性 → 录屏与系统录音」中将惠惠桌宠开关先关再开（或右键菜单顶部点击直达）`！
     - 同时 `onCaptureDegradedChanged` 实时同步 `statusBar.updateCaptureDegraded(degraded)`，在运行中途权限被撤销时同样弹出一次告警气泡并刷新菜单置顶跳转项。

```swift
import Foundation

public struct ScreenCaptureDiagnosticSnapshot: Codable, Equatable, Sendable {
    public let captureDegraded: Bool
    public let permissionDenied: Bool

    public init(captureDegraded: Bool, permissionDenied: Bool) {
        self.captureDegraded = captureDegraded
        self.permissionDenied = permissionDenied
    }
}
```

### 2.3 L1–L3 按需看屏确定性直通、无权限 `0ms` 回包与【防伪造硬门禁】（`R05` / `AC04`）

1. **高召回看屏词表与显式看屏强意图直通（`_EXPLICIT_SCREEN_WATCH_RE`）**：
   - **默认设计值**：在 [agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py) `build_openai_tool_definitions` 中将 `read_screen_context` 描述精炼为 `"读窗口/OCR(默认抓画面)"`（`10` 工具 JSON 总长约 `2,686` 字 `<= 2,700` 字硬锁）；在 `_TOOL_DOMAIN_CLUSTERS["screen_app"]` 增补 `"画面"`, `"干什么"`, `"在干嘛"`, `"干嘛呢"`, `"做什么"`, `"在看什么"`, `"在玩什么"`, `"在写什么"`, `"看我"`, `"看看我"`, `"偷看"`, `"看一眼"`, `"瞄一眼"`, `"看桌面"`, `"看我桌面"`, `"我的桌面"`, `"桌面画面"`, `"桌面上有什么"`, `"页面上"`, `"屏幕上"`, `"窗口里"`（经校验与 `CASUAL_FASTLANE_PROMPTS` 全部 6 句纯闲聊如 `"换上泳装看看嘛！"` `100%` 零冲突，与 `"帮我找一下桌面上昨天写的那份季度报告"` 亦零串域）。
   - 定义显式看屏强意图正则 `_EXPLICIT_SCREEN_WATCH_RE`：
     - 匹配 `"你看看我正在干什么"`、`"看看我在干嘛"`、`"看我的屏幕"`、`"现在再来看看屏幕"`、`"看看我桌面上有什么"`、`"屏幕上显示什么"` 等明确要求观察当前屏幕的语句（排除含 `"打开"`/`"启动"` 的应用启动指令及已携带 `attachment_ids` 手动贴图的回合）。
     - 在 `run_chat_turn_stream` 入口：若命中 `_EXPLICIT_SCREEN_WATCH_RE` 且 `not clean_att_ids`，服务端**直接确定性执行 `execute_l1_tool("read_screen_context", {"need_visual": True, "question": user_message})`**（按规发出 `transition` + `tool_status(running -> completed/degraded)` 事件，随后直接进入 `response_format={"type":"json_object"}` 单通合成 Pass）。
     - **双重收益**：① **100% 免疫历史幻觉自污染**（即便历史中有未调工具瞎编的脏记录，也不会在 `tool_choice="auto"` 下跳过调工具）；② **估算值**：相比 `Pass 1 (tool_calls) + Pass 2 (synthesis)` 两步往返，显式看屏回合直接省去 Pass 1 约 `3,500~5,500` 输入 Token 与 `0.8~1.8s` 首跳 LLM 延迟！
2. **`need_visual` 智能默认值与无权限 `0ms` 快速回包**：
   - 在 `_execute_read_screen_context` 中：
     - 解析当前 `screen_mode`；若 `safe_args.get("need_visual") is None`，则令 `need_visual = (screen_mode in ("L2", "L3", "L4"))`（若调用方显式传 `need_visual=False` 或处于 `L1` 纯文字档，则保持 `need_visual=False`，`100%` 兼容既有单测）。
     - 若 `need_visual` 为 `True` 且 `latest_snap` 已报告 `permission_denied == True`（且距快照时间 `< 15s`），无需空发 SSE 苦等 `3.5s`，立即 `0ms` 返回权限拒绝降级结果；
     - 若发出了 `screen_capture_requested` 而原生 `ScreenPerceptionEngine.handleScreenCaptureRequest` 检测到 `!captureProvider.hasPermission()` 或 `captureSingleFrame` 抛出权限错误，Swift 立即 POST `/api/perception/screen_frame`：`{"client_id": webClientId, "request_id": reqId, "ok": false, "error_code": "SCREEN_PERMISSION_DENIED"}`；后端 `receive_screen_frame` 将 `error_code` 写入等待盒并立即 `ev.set()`，**`< 20ms` 内唤醒 `_execute_read_screen_context`**！
3. **【防伪造硬门禁（Anti-Hallucination Hard Gate）】**：
   - 在 `_execute_read_screen_context` 出口统一计算真实画面依据：
     `has_visual = bool(str(visual_obs or "").strip())`
     `has_ocr = bool(isinstance(latest_snap, Mapping) and str(latest_snap.get("ocr_text") or "").strip())`
     `has_title = bool(isinstance(latest_snap, Mapping) and isinstance(latest_snap.get("frontmost_app"), Mapping) and str(latest_snap["frontmost_app"].get("window_title") or "").strip())`
     `can_see_content = bool(has_visual or has_ocr or (not need_visual and has_title))`
   - 一旦 `not can_see_content`：
     - 工具返回值严格置 `"ok": False, "can_see_screen_content": False, "blind_reason": blind_reason`（如 `"screen_recording_permission_denied"` / `"screen_mode_l0"` / `"no_online_pet"` / `"capture_timed_out"`）；
     - 合成阶段在 `tool_context_blocks` 末尾追加最高优先级 `_SCREEN_BLIND_ANTI_HALLUCINATION_GATE`：
       明确勒令模型：**此刻完全看不见屏幕上的任何文字与画面细节，绝对禁止声称“我看了屏幕/画面”、绝对禁止引用历史对话或长时记忆（如高数、习题、代码、视频等）猜测或编造当前屏幕内容**，必须诚实以惠惠自然口吻说明当前看不到屏幕（如录屏权限未生效或处于 L0 闭眼模式）并引导用户重开录屏权限或框选截图发送；
     - **二次输出校验守卫（Post-Generation Guard）**：若 `can_see_screen_content == False`，但模型返回台词仍违规出现无否定前缀的伪造断言（如不含 `"看不到"`/`"看不见"`/`"没法看"`/`"权限"`/`"闭眼"`/`"截图"` 等诚实说明词，却声称 `"正开着"`/`"在做"`/`"写着"`/`"显示着"`），服务端自动替换为对应 `blind_reason` 的原著惠惠诚实提示分段，确保 **物理级 0% 编造漏网率**！

### 2.4 桌宠优先音频租约仲裁、L4 连拍防死锁与多模态思考预算（`R06`, `R07`, `R08`）

1. **`realtime_hub.py` 音频租约精准归属（保持 `< 800` 行）**：
   - `subscribe`（第 `299` 行）：`if (not self._owner_client_id or now >= self._lease_expires_at) and cid != "pet-main-native": self._set_lease_owner_locked(...)`，彻底杜绝无音频能力的原生守护连接抢走租约。
   - `_assign_utterance_audio_target_locked(self, now: float, *, prefer_pet: bool = False)`：当 `prefer_pet=True`（由 `handle_proactive_trigger` 传入）且存在存活的桌宠订阅者（`s.client_id == "pet-main" or s.client_kind == "pet"`）时，若当前 `_owner_client_id` 不是该桌宠（例如被后台 `studio-xxxx` 占着），立即将租约平滑切换给 `pet-main`（`bump_epoch=True` 并广播 `audio_lease_changed`），确保桌宠看屏吐槽 **100% 从桌宠发声**！
2. **L4 连拍韧性、焦点保护与 `45.0s` 看门狗**：
   - **默认设计值**：
     - `ScreenPerceptionEngine` `/api/proactive/trigger` 请求超时设为 **`30.0s`**（大于后端 `12s + 12s = 24s` 上限）；
     - `PetAppDelegate` 弹 `NSAlert` 前保存 `let previousApp = NSWorkspace.shared.frontmostApplication`（若 `previousApp?.bundleIdentifier != PetConstants.bundleIdentifier`），确认返回后调用 `previousApp?.activate()` 归还焦点；`ScreenPerceptionEngine` 在采到 `rawApp.bundleId == PetConstants.bundleIdentifier` 时，若存在最近一次外部 `lastFrontmostApp` 则回退沿用外部应用元数据，否则跳过本拍；
     - 已在 `.L4` 再次收到菜单 `.setScreenMode(.L4)` 时免弹模态框，直接调用 `await perception.nudgeSuperModeNow()` 清空 `lastRejectedTriggerAt` / `superModeBackoffUntil` 并立即调度 `0ms` 连拍；
     - `PetBusyState` 新增 `speakingStartedAt: Date?`（上限 **`45.0s`**），超时自动视作播音已结束；`ScreenPerceptionEngine` 在 `handleSuperModeTriggerSuccess(shouldSpeak: true)` 中同步挂载 `45.0s` 最大播音看门狗任务，且 `PetWebBridge.didStartProvisionalNavigation` 立即回调复位 `isSpeaking = false, isUserTyping = false`。
3. **前端 `index.html` 零锁改动自愈**：
   - `ensurePetAudioContextAwakeForSpeech` 调用 `audioBus.unlockAudio({ allowCreate: true })`；并在 `applyPetScreenModeUI('L4', { syncToHub: true })` 中补调 `dialogueController.acquireAudioLease('acquire', 'enter_l4')`；
   - 在 `onProactiveUtterance` 首行（同步早于 `dialogue-controller.js:5398` `if (this.state === 'idle')` 执行）插入自愈守卫：

```javascript
function healIdleErrorStateBeforeProactive(dc) {
  if (dc && dc.state === 'error' && !dc._activeTurnContext) {
    dc.state = 'idle';
    return true;
  }
  return false;
}
```

4. **Gemini 思考预算余量与零脏 `visual_gist`（`R08` / `AC07`）**：
   - **默认设计值**：
     - `_generate_proactive_multimodal_single_pass`：`max_out = 1024 if is_hydrogen else 640`；若返回非 `200` 或 JSON 提取失败，打印一行脱敏诊断日志 `[Studio][ProactiveSinglePass] fallback_to_two_pass (...)`，并将消费出的 `StagedAttachment` 内存对象直接传给下方两步 `vision_client.analyze_images` + `client.chat` 链路继续生成（绝不丢图直接吐死板罐头句！）；
     - `HydrogenVisionClient.analyze_images(..., proactive_compact=True)`：`is_h = "hydrogen" in clean_model.lower()`，`eff_max_out = min(640 if is_h else 384, max(256, int(max_output_tokens)))`；
     - `generate_proactive_segments` 文本对话 `bounded_cfg`：`max_tokens = 768 if rt_cfg.model_profile in ("gemini_flash", "gemini_hydrogen") else 384`；
     - 干净 `visual_gist` 与 `VISION_NET_ERROR` 透传：`candidate["visual_gist"] = sanitize_agent_text(vis_obs, single_line=True, max_chars=160)`（无真实 `vis_obs` 时严格为 `""`，绝不写入 `ev_ctx`）；若视觉调用返回 `error_code`（如 `"VISION_NET_ERROR"`），写入返回 `meta["error_code"]` 并由 `RealtimeHub.handle_proactive_trigger` 透传至 JSON 顶层 `error_code`，供 Swift 侧 `hasVisionNetError` 精准识别退避且不误写 `lastVisualTriggerAt`。

---

## 3. 实施阶段映射、异常恢复与回滚策略

| 阶段 ID | 负责模块与产出 | 关联规则与 AC |
| --- | --- | --- |
| `T14-00` | 四文件计划结构、代码块语法、`133` 只读锚点与 `25` 条历史交接门禁自检 | `R01`, `R10` / `AC00` |
| `T14-01` | 建立 `Megumin_Live2D_Studio/data/backups/task14_baseline/` `19` 份 `0o444` `.bak` 只读备份与 `manifest.sha256.json` | `R01`, `R02` / `AC01` |
| `T14-02` | 原生 Swift 菜单重构（删 `fs.allL4`）、`build_app.sh` 签名稳固化、`probeLiveCapturePermission`、桌宠权限告警气泡、`30s` 超时、焦点归还与 `45s` 播音看门狗 | `R03`, `R04`, `R06`, `R07` / `AC02`, `AC03`, `AC05`, `AC06` |
| `T14-03` | `agent_brain.py` 显式看屏直通（`_EXPLICIT_SCREEN_WATCH_RE`）、`L2..L4` 默认抓真图、无权限 `0ms` 回包、【防伪造硬门禁】、Gemini 思考预算余量与零脏 `visual_gist` | `R05`, `R08` / `AC04`, `AC07` |
| `T14-04` | `realtime_hub.py`（`< 800` 行）桌宠 `prefer_pet` 优先音频租约与禁 `pet-main-native` 占租约；`index.html` `unlockAudio({ allowCreate: true })` 与 `'error'` 态自愈 | `R06`, `R07` / `AC05`, `AC06`, `AC08` |
| `T14-05` | `suite_task13` 最小非削弱断言同步、新建 `suite_task14_l4_watch_menu_and_antihallucination.py` 与扩充 Swift XCTest | `R01`, `R03`, `R04`, `R05`, `R06`, `R07`, `R08`, `R09` / `AC01`, `AC02`, `AC03`, `AC04`, `AC05`, `AC06`, `AC07`, `AC08` |
| `T14-06` | 重新构建签名 `MeguminDesktopPet.app` 并在独立 `:8791` + `/tmp` 隔离三库下执行真机 E2E | `R02`, `R09` / `AC09` |
| `T14-07` | 双 Python + Swift 全量回归、在线 `:8790` 平滑热重载（严保 `:18761` PID 不变）、文档同步、第 `26` 份交接归档与十道计划门禁 `ALL_10_PLAN_GATES_OK` | `R02`, `R09`, `R10` / `AC10` |

- **`task14_baseline/` 四级原子回滚**：`T14-01` 在修改任何文件前，将全部 `19` 份待改源码/测试/文档以 `0o444` 只读 `.bak` 存入 `Megumin_Live2D_Studio/data/backups/task14_baseline/` 并写入 `manifest.sha256.json`；若任一阶段验证异常，可按文件级原子恢复并重跑 `scripts/build_app.sh` 与 `:8790` 平滑热重载（`R01`、`R02`、`R10` / `AC01`、`AC09`、`AC10`）。
