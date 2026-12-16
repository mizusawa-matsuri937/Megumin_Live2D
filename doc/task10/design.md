# Task 10：惠惠 macOS 原生悬浮桌宠壳（NSPanel + WKWebView 像素穿透）、混合分层看屏感知（L0–L3）、事件主动吐槽、抽象习惯沉淀与 EventKit 系统日程桥接 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段实施计划见 [tasks.md](tasks.md)，逐项验收核对清单见 [checklist.md](checklist.md)，Xcode 26 构建签名、TCC 权限诊断、在线生产进程保护与四级应急回滚手册见 [runbook.md](runbook.md)。工程底座见 [project-config.md](../project-config.md)，Task 8 四层伴生长期记忆基线见 [doc/task8/design.md](../task8/design.md) 与 [2026-12-14-task8-implemented.md](../handoffs/2026-12-14-task8-implemented.md)，Task 7 十一套主服装与 `48` 钩子基线见 [doc/task7/design.md](../task7/design.md)。

本文所有信息严格按三态区分标注：

- **已核实代码事实**（简称「已核实」）：来自本轮对宿主机 `macOS 26.5.1`（`arm64`）、`/Applications/Xcode.app`（`Xcode 26.6 Build 17F113`、`Swift 6.3.3`、`MacOSX26.5.sdk`）、现役 Studio 源码（`server.py`、`index.html`、`style.css`、`memory_consolidator.py`、`js/*.js`）及 `14` 份 `tests/test_*.py`（`233` 项用例）的只读实测取证（board `#6`、`#7`、`#9`、`#10`）。
- **默认设计值**：经 board `#11` 跨阶段统一裁定冻结的 `Megumin_Desktop_Pet/` SwiftPM 模块结构、`?mode=pet` 透明全身契约、`96×144` 离屏 2D Canvas 低频 Alpha 穿透掩码、单一 `#petMiniTextarea` 输入载体与中日文 IME 焦点状态机、REST 路由与 `18` 类 SSE 事件、`14` 项非枚举钩子、`L0`–`L3` 看屏参数、EventKit 反向回调协议及 `upsert_habit_hint` 四重安全门。
- **估算值**：有待实施期在宿主机 Apple Silicon M4 Pro + `MeguminDesktopPet.app` + Chrome `1440×900` 联合真机环境实测确认的 `SCScreenshotManager` 单帧捕获延迟、Vision OCR 耗时与 CPU 稳态占用百分比。

当前阶段：本轮为 **Planning-Only（仅规划交付）** 会话（`R01, R16 / AC00`）——仅交付 `doc/task10/{spec,design,tasks,checklist,runbook}.md` 五份方案文档并实跑 `T10-00` 只读门禁（`tasks.md` 仅勾选 `T10-00` `[x]`，`T10-01..T10-09` 与 `checklist.md` 中 `AC00..AC15` 共 `16` 项全部保持 `- [ ]` `计划，未执行`）；规划期内仓库业务文件、正式 SQLite 数据库与当前在线生产 `:8790`（PID `89285`）/ `:18761`（PID `42204`）保持 `0` 扰动。

---

## 一、本机工具链实证、硬锁避雷边界与总体分层架构（R01, R02, R16 / AC00, AC01, AC13, AC15）

### 1.1 宿主机 Xcode 26.6 / Swift 6.3.3 工具链实证与打包签名策略（已核实代码事实 + 默认设计值）

1. **CLT SDK 与 `swiftc` 版本错配深坑及免 `sudo` 根治方案（已核实，board `#6`、`#7`、`#10`）**：
   - 宿主机运行 `macOS 26.5.1`（Build `25F80`，`arm64`）。默认 `xcode-select -p` 指向 `/Library/Developer/CommandLineTools`，该目录下 CommandLineTools SDK 由 `Apple Swift version 6.3.2` 构建，而命令行 `swiftc` 为 `Apple Swift version 6.3.3`，裸跑 `swiftc` 或 `swift build` 会直接触发 `.swiftinterface` 模块编译器版本不兼容错误，且裸跑 `xcodebuild` 退出码为 `1`。
   - 实测确认宿主机 `/Applications/Xcode.app` 已安装完整 **`Xcode 26.6 (Build version 17F113)`**，其内置 `swiftc`（`6.3.3`）与 `/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX26.5.sdk` 100% 匹配；显式设置环境变量 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（无需 `sudo xcode-select -s` 修改宿主全局设置）后，`AppKit`、`WebKit`、`ScreenCaptureKit`、`Vision`、`EventKit`、`ServiceManagement`、`CoreGraphics` 七大原生框架全部通过 `swiftc -typecheck` 零错误校验。
   - **Swift 6 严格并发隔离（已核实）**：在 `MacOSX26.5.sdk` + Swift 6 语言模式下，`NSWindow`、`NSPanel`、`NSView`、`WKWebView`、`NSStatusItem` 的初始化与属性读写全部声明为 `@MainActor` 隔离。因此 Task 10 所有窗口/视图/菜单栏控制器统一标注 `@MainActor`，而耗时 IO 与感知引擎（`ScreenPerceptionEngine`、`EventKitBridgeService`、`HabitDigestAggregator`、`BackendSupervisor`）设计为独立 Swift `actor`，从编译期根绝数据竞争（`R01 / AC01`）。
2. **独立目录与 `.app` Bundle TCC 签名架构（默认设计值）**：
   - `test_task3:215`、`test_task4:217`、`test_task6:1146` 严禁在 `Megumin_Live2D_Studio/` 内引入外部工程配置，且 `test_task4/5/6/7/8` 全目录扫描 `Megumin_Live2D_Studio/**/*.py`。因此原生桌宠完全独立置于仓库根 **`Megumin_Desktop_Pet/`**。
   - 构建脚本 `Megumin_Desktop_Pet/scripts/build_app.sh` 自动检测并导出 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，调用 `swift build -c release` 编译 `arm64` 原生可执行文件，组装标准 `Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/{MacOS/MeguminDesktopPet,Info.plist,Resources/}`，写入 `LSUIElement = true`（常驻菜单栏与悬浮窗，不挤占 Dock 图标）及日历、提醒事项、屏幕录制三项 macOS 14–26 TCC 描述键，并优先使用本机钥匙串可用的 `Apple Development` 证书签名（若无开发者证书则回退执行 `codesign --force --deep --sign - --identifier com.megumin.desktop-pet`，保持稳定 Bundle Identifier 绑定 `tccd`）。

### 1.2 Studio 既有 `233` 单测与核心文件硬锁 100% 兼容边界（已核实代码事实 + 契约裁定）

基于 `archaeologist` 只读审计（board `#7`、`#9`）与 `coordinator` 冻结裁定（board `#11` 裁定 1–3）：

1. **真实单测基线计数（已核实）**：`Megumin_Live2D_Studio/tests/test_*.py` 共 `14` 份测试文件，在 `.venv_qwen`（Python `3.12.14`）与宿主机 `/Users/aqua_night/.local/bin/python3`（Python `3.14.6`）下实测总计 **`233` 项用例**（前 `13` 份 `202` 例 + `test_task8_long_term_memory.py` `31` 例；注：历史文档记 `228` 系提交 `1fcb5d8` 增补 `5` 项审计回归前数值）。
2. **严禁触碰的字节级受锁文件清单（已核实）**：
   - 后端与配置：`memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json`、`.env.example`、`start.sh`；
   - 前端 `7` 个受锁 ESM 模块：`js/audio-dynamics.js`、`js/choreography-director.js`、`js/lipsync-engine.js`、`js/live2d-stage.js`（受 `test_task8:126` `LOCKED_CORE_STUDIO_SHA256` 硬锁！）、`js/motion-choreography.js`、`js/physics-engine.js`、`js/tts-audio-bus.js`；
   - 测试套件：全部 `14` 份既有 `tests/test_*.py` 保持 **100% 零字节改动**。
3. **四项关键避雷设计（默认设计值，board `#11` 锁定）**：
   - **零改 `js/live2d-stage.js` 实现像素穿透**：现役 `js/live2d-stage.js:2312-2320` 已在生产环境开启 `backgroundAlpha: 0` 与 `preserveDrawingBuffer: true`，且 `index.html:36` 暴露 `<canvas id="stage-canvas"></canvas>` 与全局 `stage` 实例。`?mode=pet` 的 `96×144` 离屏 2D Canvas 降采样掩码与 `resolvePetHitZone` 碰撞区换算全部实现在未加 SHA-256 锁的 `index.html` 模块脚本内，`js/live2d-stage.js` 保持 `0` 字节改动（`R02, R05 / AC01, AC04`）。
   - **`suite_task10_pet_bridge.py` 命名与 AST 动态导入规范**：`test_task8_long_term_memory.py:4260` 断言 `(STUDIO / "tests").glob("test_*.py")` 除自身外精确 `13` 个文件，且 `test_task4/5/6/8` 的 AST `local_allow` 白名单**不含** `memory_consolidator`、`agent_brain`、`realtime_hub`。因此新增单测统一命名为 `Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`（配合 `suite_task9_agent_brain.py`），且 `agent_brain.py`、`realtime_hub.py`、`suite_task9_agent_brain.py`、`suite_task10_pet_bridge.py` 加载 `memory_consolidator` / `agent_brain` / `realtime_hub` 时**必须统一走 `importlib.import_module(...)`（严禁裸写 `import memory_consolidator`）**（`R02, R14 / AC01, AC13`）。
   - **零改受锁 `js/tts-audio-bus.js` 的双通道租约穿透与 `DialogueController.interrupt()` 单测隔离**：受锁 `js/tts-audio-bus.js` 内部 `fetch('/api/synth/qwen*')` 硬编码请求头忽略 `opts.headers`，但会将 `payload` 全属性 `JSON.stringify` 发出；因此 `DialogueController` 在 TTS `payload` 中注入可选 `client_id` 与 `lease_epoch`（`index.html` 可选经 `window.fetch` 同步补齐 `X-Megumin-Client-Id` + `X-Megumin-Lease-Epoch` 请求头），`server.py` `/api/synth/qwen*` **同时支持从 HTTP 头或 JSON Body 提取租约校验**（过期立返 `409 AUDIO_LEASE_STALE`，转发 `:18761` 前剥离这两个扩展键，无租约字段的既有 `233` 单测原样放行）。同时 `DialogueController` 构造默认 `enableServerInterrupt = false`（确保 `test_task5:1973-1985` 零额外 `fetch` 副作用），仅在 `index.html` 显式开启 `enableServerInterrupt: true` 且存在活跃流/L2 轮次时才带短超时 `AbortSignal` fire-and-forget 调用 `POST /api/chat/interrupt`（`R02, R08 / AC01, AC07`）。
   - **保持 `POST /api/chat(/stream)` `64KB` 硬锁不变**：`test_task1_llm.py:806-815` 硬性断言超 `65536` 字节返 `400 INVALID_REQUEST`。一切粘贴图、上传图、原生框选区域截图与看屏升格帧统一先提交专用内存暂存端点 `POST /api/attachments/stage`（字段 `"data_b64"`，上限 `12MB`，内存 TTL `120s` 零落盘）换取 `attachment_id`，聊天接口仅传轻量 ID 数组（`R06, R10 / AC05, AC09`）。
   - **三库物理隔离（`resolve_agent_db_path` 返回 `pathlib.Path`）+ `upsert_habit_hint` & `resolve_open_loop`**：主库 `data/memory.sqlite3`（精确 `4` 表）、长期记忆库 `data/memory_ltm.sqlite3`（精确 `7` 表 WAL）、Task 9 智能体状态库 `data/agent_state.sqlite3`（精确 `4` 表 WAL，`resolve_agent_db_path(p) -> pathlib.Path` 将任意目录下 `memory.sqlite3` 同目录映射为 `agent_state.sqlite3`、其余 `<stem>.sqlite3` 映射为 `<stem>_agent.sqlite3`、内存模式返 `Path(":memory:")`）物理分库；在未加锁的 `memory_consolidator.py` 新增 `upsert_habit_hint(payload)`（ASCII 正则 + 单参 `_is_canon_persona_poison` + `pinned == 1` 豁免 + `memory_epoch += 1` CAS）与 `resolve_open_loop(loop_id, status="completed")`（`R02, R09, R13 / AC01, AC08, AC12`）。

### 1.3 系统总体架构与跨进程调用流（默认设计值）

```mermaid
flowchart TD
    subgraph macOSHost["macOS 26.5.1 原生桌面层 Megumin_Desktop_Pet (Swift 6.3, 零第三方依赖)"]
        APP["PetAppDelegate (@MainActor, .accessory 单实例总控)"]
        SUP["BackendSupervisor (actor: 探测复用 :8790/:18761 或自拉起托管, 退出严禁误杀外部生产 PID)"]
        PAN["PetPanelController (@MainActor: NSPanel .borderless + .nonactivatingPanel, hasShadow=false)"]
        HIT["AlphaHitMaskTracker (@MainActor: 96x144 1-bit 掩码 O(1) ignoresMouseEvents + 单一 Web 输入框 IME 焦点机)"]
        BRG["PetWebBridge + RegionCaptureOverlayController (WKScriptMessageHandler meguminPet + 纯内存框选截图)"]
        BAR["StatusBarController (@MainActor: NSStatusItem 常驻栏 + 380ms 看屏微闪指示灯 + 右键 8 项精简菜单)"]
        PER["ScreenPerceptionEngine (actor: NSWorkspace + 排除自窗口 SCScreenshotManager + 64x36 帧差 + Vision OCR)"]
        EKB["EventKitBridgeService (actor: EKEventStore 日历/提醒事项 FullAccess 授权读写与 TCC 降级)"]
        HAB["HabitDigestAggregator (actor: 跨会话稳定宏观习惯聚合 -> 单行脱敏摘要)"]
    end

    subgraph WebPetView["WKWebView 透明全身视图 (http://127.0.0.1:8790/?mode=pet&client_id=pet-main)"]
        STG["index.html + style.css (html.pet-mode 透明舞台, 100% 复用 11 服装/3 槽/14 物理/wLipSync/演出导演)"]
        MSK["96x144 离屏 2D Canvas 降采样器 (12Hz/4Hz 节流 + 3x3 八邻域膨胀 + FNV-1a 哈希去重, 0 次 gl.readPixels)"]
        MUI["#petOverlayRoot (#petBubbleCard 纯净气泡 + #petL2ConfirmBar + 单一 #petMiniTextarea 输入框)"]
        HKS["Object.defineProperties 14 项非枚举钩子 (含 resolvePetHitZone 6 分区碰撞预留)"]
    end

    subgraph StudioGateway["Python 标准库统一网关 Megumin_Live2D_Studio (:8790) + MLX Worker (:18761)"]
        HUB["realtime_hub.py: GET /api/events/stream (8s 心跳 SSE) + /api/sync/state + /api/sync/lease (audio_owner 单活)"]
        BRN["agent_brain.py: /api/attachments/stage (12MB 内存) + gemini-4-hydrogen (LOW) 看图 + L2 无锁 CAS 确认"]
        PRO["POST /api/proactive/trigger (P0>P1>P2>P3 四级仲裁 + active_proactive_context TTL 120s 按需缝合)"]
        LTM["memory_consolidator.py: upsert_habit_hint (四重安全门 + pinned==1 豁免) + Open Loops 联动"]
        TTS["Megumin_Live_Playground/worker_qwen.py (:18761 单锁 24kHz 流式 Qwen3-TTS)"]
    end

    APP --> SUP
    APP --> PAN
    APP --> BAR
    APP --> PER
    APP --> EKB
    PAN --> BRG
    BRG <-->|"meguminPet / CustomEvent megumin:native"| STG
    STG --> MSK
    MSK -->|"alphaMaskUpdate (1,728B + uiRects)"| HIT
    HIT -->|"O(1) ignoresMouseEvents & makeKey"| PAN
    MUI -->|"POST /api/attachments/stage & /api/chat/stream"| BRN
    PER -->|"微闪通知"| BAR
    PER -->|"POST /api/perception/screen & /api/proactive/trigger"| PRO
    PER --> HAB
    HAB -->|"POST /api/memory/habit_hint"| LTM
    HUB <-->|"SSE eventkit_action_requested / screen_capture_requested"| EKB
    HUB <-->|"SSE 18 类实时事件同步 (桌宠 + 浏览器工作台)"| MUI
    BRN --> TTS
```

### 1.4 仓库文件边界与 `task10_baseline/` 备份清单（R01, R02 / AC01, AC13）

在实施期 `T10-01` 触碰任何 Studio 受控文件前，先将待增量协同的受控文件（基于 Task 9 落地后或当前工作区状态，严格限定在未受 SHA-256 硬锁的 `6` 份既有受控文件及 Task 9 伴生模块范围内）以 `0o444` `.bak` 快照加 `manifest.sha256.json` 封存至 `Megumin_Live2D_Studio/data/backups/task10_baseline/`，并用 `sqlite3.Connection.backup()` 生成正式 `memory.sqlite3.pre_task10.bak` 与 `memory_ltm.sqlite3.pre_task10.bak`（`0o444`，`PRAGMA integrity_check == ok`）：

| 目录域 | 相对路径 | 操作类型 | 职责边界 | 阶段 / 规则 / AC |
|---|---|---|---|---|
| `Megumin_Desktop_Pet/` | `Package.swift`, `Resources/Info.plist`, `scripts/build_app.sh` | 新建 | Swift 6.0 包声明、macOS 14+ 部署目标、TCC 权限键、`DEVELOPER_DIR` 自动探测与 `.app` 组装签名 | `T10-01` / R01 / AC01 |
| `Megumin_Desktop_Pet/` | `Sources/MeguminDesktopPet/{PetAppDelegate,BackendSupervisor,PetPanelController,AlphaHitMaskTracker,PetWebBridge,RegionCaptureOverlayController,StatusBarController,ScreenPerceptionEngine,EventKitBridgeService,HabitDigestAggregator,SecretRedactor}.swift` | 新建 | 原生无边框透明壳、像素穿透与 IME 焦点、框选截图、右键/状态栏微闪、后端安全托管、4 档混合看屏、EventKit 桥接、抽象习惯聚合与凭据清洗 | `T10-03`, `T10-04`, `T10-05`, `T10-06`, `T10-07` / R04–R13 / AC03–AC12 |
| `Megumin_Desktop_Pet/` | `Tests/MeguminDesktopPetTests/*.swift` | 新建 | 原生离线单测套件（掩码命中、脚底缩放、4 档看屏与防插嘴、双层脱敏、外部 PID 保护、EventKit 桩、习惯聚合） | `T10-08` / R14 / AC13 |
| `Megumin_Live2D_Studio/` | `index.html`, `style.css`, `js/dialogue-controller.js` | 备份 `.bak` 后幂等复核/联调（`T9-06` 先行落地底座，`T10-02` 零覆写协同） | `?mode=pet` 透明全身布局（`display: block` 防 `52px` Grid 压扁 + `.stage-loading` 透明 + `#stage-canvas` 捕获拦截/`followPointer=false`）、`96×144` 离屏 `3×3` 八邻域膨胀 Alpha 掩码、静态闭合 `#petOverlayRoot` 全超集 ID、`14` 项非枚举钩子超集、SSE 镜像静音与 TTS Body/Header 双通道租约 | `T10-01`, `T10-02` / R02, R03, R05, R06, R08 / AC01, AC02, AC04, AC05, AC07 |
| `Megumin_Live2D_Studio/` | `memory_consolidator.py`, `server.py`, `config/llm_config.json`（协同 `agent_brain.py`, `realtime_hub.py`） | 备份 `.bak` 后幂等复核/联调（`T9-03/05` 先行落地底座，`T10-02` 零覆写协同） | `upsert_habit_hint(payload)` 四重安全门 + `resolve_open_loop`、`POST /api/memory/habit_hint`（`"items"`）、看屏/主动吐槽/EventKit 冻结路由协同配置块 | `T10-01`, `T10-02` / R02, R09–R13 / AC01, AC08–AC12 |
| `Megumin_Live2D_Studio/` | `tests/suite_task10_pet_bridge.py` | 新建（`suite_*.py`） | 100% 标准库 + 裸 `jsc -m` 跨端桥接回归测试（不触发 `test_task8` `glob("test_*.py") == 13` 硬锁） | `T10-08` / R02, R14 / AC01, AC13 |

---

## 二、原生 macOS 轻量桌面壳设计（`NSPanel` + `WKWebView` + 像素穿透 + IME 焦点机）（R03, R04, R05, R06, R07 / AC02, AC03, AC04, AC05, AC06）

### 2.1 `?mode=pet` 透明全身视图、静态 DOM 契约与 `14` 项非枚举钩子（R03, R06 / AC02, AC05）

1. **入口 URL、透明全身激活与受锁 `js/live2d-stage.js` 零改码交互接管（已核实 `style.css:40-46,354` & `live2d-stage.js:2193,3228` + 契约裁定 `#19.7`）**：
   - 原生 `WKWebView` 默认加载 `http://127.0.0.1:<studio_port>/?mode=pet&client_id=pet-main`（`<studio_port>` 默认 `8790`，可通过环境变量 `MEGUMIN_STUDIO_PORT` 覆盖如 `:8791` 零停机验收）。
   - `index.html` 启动时解析 `URLSearchParams(window.location.search)`：当 `mode === 'pet'` 时，立即在 `document.documentElement` 设置 `classList.add('pet-mode')` 与 `dataset.viewMode = 'pet'`，并将 `initialCameraMode` 强制设为 `'full'`（全身像，统一对齐 `-1798.0` 脚底屏幕地板线，完整展示 `11` 套服装与补腿双足）；
   - **零改锁阻断画布内拖拽/滚轮/视线卡死**：因受锁 `js/live2d-stage.js:3228-3296` 在 `#stage-canvas` 绑定了 `wheel`/`pointerdown`/`dblclick` 且默认 `followPointer = true`（`L2193`），`index.html` 在 `pet-mode` 下于 `stage.init({ cameraMode: 'full' })` **之前**在 `#stage-canvas` 注册 `capture: true`（`passive: false`）的 `wheel`、`pointerdown`、`dblclick` 监听器执行 `e.preventDefault(); e.stopImmediatePropagation();`，并在 `stage.init` 完成后立即设 `stage.followPointer = false`（仅经 `registerPetInteractionHook` 预留 `gaze_override`），防止模型在透明窗口内部被拖偏或失焦歪头卡死。
   - **防 `<980px` 窄屏 `52px` 首行 Grid 压扁与 `.stage-loading` 去黑框**：现役 `style.css:40-46` 及 `<980px` 媒体查询固定首行 `52px`，隐藏 `.topbar` 后 `#stage-area` 若沿用 Grid 会被压成 `52px` 细条；`style.css` 新增 `html.pet-mode` 作用域规则（对普通浏览器工作台 `1440×900` 布局 `0` 影响，确保 `overlapPx2 === 0`）：
     - `html.pet-mode, html.pet-mode body, html.pet-mode .studio-app, html.pet-mode #stage-area { background: transparent !important; background-image: none !important; border: 0 !important; box-shadow: none !important; }`
     - `html.pet-mode .studio-app { display: block !important; width: 100vw !important; height: 100vh !important; min-height: 0 !important; }`，`html.pet-mode #stage-area { width: 100vw !important; height: 100vh !important; }`；
     - `html.pet-mode .stage-loading { background: transparent !important; backdrop-filter: none !important; }`，`html.pet-mode #stage-canvas { pointer-events: none !important; cursor: default !important; }`；
     - 完整隐藏 `.topbar`、`.studio-panel`、`.hud-top-left`、`.hud-top-right`、`.hud-bottom-left`、`.hud-bottom-right`、`#actionDrawer`、`#stageSubtitleBar`、`#toast`，仅显示透明 `#stage-canvas` 与悬浮交互层 `#petOverlayRoot`。
   - **跨端 SSE 舞台同步**：双端前端收到 `origin_client_id !== myClientId` 的 SSE `costume_changed` 或 `settings_changed` 事件时，自动驱动本地 `stage` 切换 `11` 套主服装 / 常服 `3` 槽配饰与 UI 静音/看屏状态。
2. **统一冻结的静态闭合 DOM ID 超集与零危险 HTML 渲染（闭环 `#15.4`、`#16`、`#17.12`、`#18` 二.5、`#19.7`）**：
   - 为 100% 满足 `test_task4` 对 `$('domId')` 静态闭合性的扫描断言且保证 Task 9 `T9-06` 与 Task 10 `T10-02` 零分叉，在 `index.html` 的 `<main id="stage-area">` 内一次性静态闭合声明完整超集节点（默认 `.hidden`，非 `pet` 模式下 `display: none` 零占位）：
     - `#petOverlayRoot`：桌宠悬浮 UI 根层（`pointer-events: none`，仅可见子卡片开启 `pointer-events: auto`）；
     - `#petBubbleCard`（含 `#petBubbleEmotionDot`、`#petBubbleEmotionTag`、`#petBubbleText` 容器及其内 `#petBubbleTextZh`、`#petBubbleTextJa`，以及 `#btnPetBubbleClose`）：**严格仅渲染惠惠纯净口述文本，绝不渲染参考来源超链接**（联网 `citations` 仅在完整 Studio 聊天记录底部以默认折叠 `<details class="chat-citations">` + `document.createElement('a')` 安全展示）；主动吐槽未理会 `6s` 自动淡出，点击气泡即展开 `#petMiniInputBar` 并绑定 `proactive_reply_to_id` 无缝转入正式多轮对话；
     - `#petL2ConfirmBar`（含 `#petL2ConfirmTitle`、`#petL2ConfirmSummary`、`#petL2ConfirmTimer`、`#btnPetL2Approve` `[允许]`、`#btnPetL2Reject` `[拒绝]`）：收到 `l2_confirm_required` 时弹出，双端任意一侧点击后经 `l2_confirm_resolved` 毫秒级同步收起（L2 挂起帧 `done.awaiting_confirmation === true` 跳过 `handleFallbackTurn` 报错语音）；
     - `#petMiniInputBar`（含单一文本域 `#petMiniTextarea`、`#petImagePreviewStrip`、`#petFileInput`、`#btnPetUploadImg`、`#btnPetRegionShot`、`#btnPetMuteToggle`、`#btnPetSend`）：`keydown` 监听 `Enter` 发送时强制首行守卫 **`if (e.isComposing || e.keyCode === 229) return;`**（严防中/日文输入法回车上屏误提交半截文本），支持 `Shift+Enter` 换行、`Esc` 收起、`⌘V` 剪贴板贴图、本地选图及 `#btnPetRegionShot` 原生框选区域截图；
     - `#petResizeFrameHint`：右键开启“调整大小”模式时的绯红金边视觉引导框。
   - 全部节点内容更新一律使用 `document.createElement`、`textContent` 与 `replaceChildren`，全文（含注释）严守 `0` 处危险 DOM HTML 直写或动态求值禁用词。
3. **`14` 项统一非枚举自动化与扩展钩子（跨文档并集超集签名，闭环 `#15.2` & `#19.7`）**：
   - `index.html` 中 `window.__MEGUMIN_STUDIO__ = { ... };` 字面量保持精确 `48` 个可枚举键一字不改；在其下方 `Object.defineProperties(window.__MEGUMIN_STUDIO__, { ... })`（全部 `enumerable: false, configurable: true`）统一挂载以下 **`14` 项契约钩子**：
     - Task 9 智能体与同步底座 `7` 项：`getAgentBrainState`、`stageImageAttachment`、`submitToolConfirmation`、`getTimersState`、`createOrUpdateTimer`、`getSyncState`、`acquireAudioLease`；
     - Task 10 桌宠视图、穿透掩码与碰撞预留 `7` 项（统一并集超集签名）：
       1. `getPetModeState()` -> `{ isPetMode, clientId, miniInputVisible, bubbleVisible, focusMode, globalMuted, screenMode, activeProactiveId, lastMaskHash, lastAlphaHash, registeredHooksCount }`（其中 `lastMaskHash === lastAlphaHash` 同值镜像）；
       2. `setPetMiniInputVisible(visible, opts = {})` -> 展开/收起 `#petMiniInputBar` 并通知原生壳 `inputFocusChanged`；
       3. `computePetAlphaMask(opts = {})` -> 立即计算并返回 `{ cols: 96, rows: 144, byteLength: 1728, maskB64, hash, nonZeroCount, hitRatio, characterBounds, uiRects, fallbackUsed }`；
       4. `setPetFocusMuteMode(mode, opts = {})` -> 切换 `"normal" | "silent_bubble"`（及可选 `global_muted`）并同步 `POST /api/sync/state`；
       5. `resolvePetHitZone(x, y, opts = {})` -> 默认接收 **`[0, 1]^2` 视口左上原点归一化坐标 `(normX, normY)`**（若 `opts.space === 'client'` 或 `x > 1.001 || y > 1.001` 自动按 `window.innerWidth / innerHeight` 归一化），默认返回字符串枚举 **`"ui_input" | "ui_bubble" | "hat" | "head" | "face" | "cape" | "body" | "legs" | "none"`**（当 `opts.detail === true` 时返回完整对象 `{ hit, zone, normX, normY }`）；
       6. `registerPetInteractionHook(eventTypeOrFn, maybeHandler)` -> 同时兼容单参通配回调 `(fn)` 与双参按事件过滤 `(eventType, handler)`（`eventType ∈ {"zone_click", "zone_hover", "gaze_override"}`），返回取消注册闭包 `unsubscribe()`；
       7. `sendPetProactiveReply(text, proactiveId = null)` -> 携带 `proactive_reply_to_id` 将对主动吐槽的回复缝合发送至 `POST /api/chat/stream`。

### 2.2 零 `gl.readPixels` 的 `96×144` 离屏降采样 Alpha 掩码与 `O(1)` 像素穿透（R05 / AC04）

1. **为什么禁止每帧 WebGL `gl.readPixels`（已核实性能约束，board `#10` Dim 5）**：
   - 在 Retina `2x` 分辨率下对全窗口 WebGL 帧缓冲每帧（`120fps`）执行同步 `gl.readPixels` 会强制冲刷 Metal/WebGL 渲染管线并产生每秒数百 MB 的 GPU->CPU 拷贝阻塞，直接拖垮 Live2D 二阶物理与口型帧率。
2. **`index.html` 预分配 `96×144` 离屏 2D Canvas 降采样方案（默认设计值，board `#11` 裁定 7）**：
   - 初始化时一次性创建单个 `96 × 144` 离屏 `<canvas>`（`getContext('2d', { willReadFrequently: true })`）与定长 `Uint8Array(1728)`（`96 * 144 / 8 = 1,728` 字节）位图缓冲，运行期零对象重分配。
   - **自适应低频节流**：在动画活跃期（`audioBus.isSpeaking()`、换装/特效进行中、动作过渡期或窗口刚缩放后 `600ms` 内）按 **`12 Hz`（间隔 `83ms`）** 采样；静息呼吸待机期降至 **`4 Hz`（间隔 `250ms`）**；`document.hidden` 时降至 **`0 Hz`**。
   - **采样、`3×3` 八邻域膨胀与 FNV-1a 去重（双文档算法逐行统一，闭环 `#18` 二.5 & `#19.7`）**：调用 `offCtx.clearRect(0, 0, 96, 144); offCtx.drawImage(stageCanvas, 0, 0, 96, 144)` 由浏览器底层硬件纹理缩放至 `96×144`（仅 `13,824` 像素，`55 KB`），读取 `getImageData(0, 0, 96, 144)` 的 Alpha 通道（`rgba[i * 4 + 3] >= 18` 判为不透明 `1`），统一做 **`3×3` 八邻域（9 格）形态学膨胀**（消除发丝尖端、魔导帽檐与法杖边缘的亚像素鼠标闪烁），并与视口左上原点 **`[0, 1]` 归一化** `uiRects`（`{ id, x, y, w, h }`，含当前可见的 `#petBubbleCard`、`#petMiniInputBar`、`#petL2ConfirmBar`）共同计算签名——哈希与 `uiRects` 均未变化时 **`0` 次 IPC 通信**；变化时经 `window.webkit?.messageHandlers?.meguminPet?.postMessage({ type: 'alphaMaskUpdate', cols: 96, rows: 144, maskB64, hash, hitRatio, uiRects, fallbackUsed })` 推送（Base64 仅 `~2.3 KB`）。若 WebGL 偶发全零采样且 `stage.model` 已加载，则自动填入中心胶囊安全框（`x ∈ [0.24, 0.76], y ∈ [0.08, 0.95]`，`fallbackUsed = true`）：

```js
export function packDilatedAlphaBitmask(rgbaBytes, cols = 96, rows = 144, alphaThreshold = 18) {
  const total = cols * rows;
  const rawHit = new Uint8Array(total);
  for (let i = 0; i < total; i += 1) {
    if (rgbaBytes[i * 4 + 3] >= alphaThreshold) {
      rawHit[i] = 1;
    }
  }
  const byteLength = Math.ceil(total / 8);
  const packed = new Uint8Array(byteLength);
  let hash = 0x811c9dc5;
  let nonZeroCount = 0;
  for (let y = 0; y < rows; y += 1) {
    const y0 = y > 0 ? y - 1 : 0;
    const y1 = y + 1 < rows ? y + 1 : rows - 1;
    for (let x = 0; x < cols; x += 1) {
      const x0 = x > 0 ? x - 1 : 0;
      const x1 = x + 1 < cols ? x + 1 : cols - 1;
      let hit = 0;
      for (let ny = y0; ny <= y1 && !hit; ny += 1) {
        const rowOff = ny * cols;
        for (let nx = x0; nx <= x1; nx += 1) {
          if (rawHit[rowOff + nx]) {
            hit = 1;
            break;
          }
        }
      }
      const idx = y * cols + x;
      if (hit) {
        packed[idx >> 3] |= 1 << (idx & 7);
        nonZeroCount += 1;
      }
      if ((idx & 7) === 7) {
        hash ^= packed[idx >> 3];
        hash = Math.imul(hash, 0x01000193) >>> 0;
      }
    }
  }
  return { packed, byteLength, hash, nonZeroCount, hitRatio: nonZeroCount / total };
}
```

3. **Swift `@MainActor` `AlphaHitMaskTracker` Y 轴翻转公式、`O(1)` 同步命中与手势分流（闭环 `#17.7` & `#19.7`）**：
   - Swift 侧缓存最新 `[UInt8]`（`1,728` 字节）与 `uiRects: [CGRect]`（面板视口左上原点 `[0, 1]` 归一化坐标）。
   - 通过 `NSEvent.addGlobalMonitorForEvents(matching: [.mouseMoved, .leftMouseDragged, .rightMouseDragged, .leftMouseDown, .rightMouseDown])` + `NSEvent.addLocalMonitorForEvents`（**严禁订阅 `.keyDown` 以免触发 macOS「辅助功能」Accessibility TCC 权限弹窗**）实时跟踪屏幕光标 `mouse = NSEvent.mouseLocation`（AppKit 屏幕左下原点）：
     - 若正在执行窗口拖拽（`isDraggingPanel`）或缩放手柄拖拽（`isResizingPanel`），强制锁定 `panel.ignoresMouseEvents = false` 直至 `mouseUp`；
     - 若光标不在 `panel.frame` 内，设 `panel.ignoresMouseEvents = true`；
     - **锁死 AppKit 左下原点 -> Web 左上原点 Y 轴翻转公式**：
       `nx = (mouse.x - panel.frame.minX) / panel.frame.width`、**`ny = 1.0 - (mouse.y - panel.frame.minY) / panel.frame.height`**（`∈ [0, 1]^2`）：①若处于临时“调整大小”模式且命中边缘 `10pt` 手柄环 -> `false`；②若命中任一归一化 `uiRects`（外扩 `4pt` 容差） -> `false`（直接放行给 `WKWebView` 处理按钮点击、文本选择与输入）；③否则查位图 `gx = min(95, max(0, Int(nx * 96)))`、`gy = min(143, max(0, Int(ny * 144)))`、`idx = gy * 96 + gx`、`bit = (mask[idx >> 3] >> (idx & 7)) & 1`：`bit == 1` 时 `panel.ignoresMouseEvents = false`，`bit == 0` 时 **`panel.ignoresMouseEvents = true`（100% 穿透给底层桌面/应用）**。
   - **人物本体单击 vs 拖拽 vs 右键无冲突状态机**：当光标命中人物本体（非 `uiRects`）按下左键时，记录起点 `downScreenPt`：移动距离 `> 4pt` 立即进入原生窗口平滑移动 `panel.setFrameOrigin(...)`（不触发单击）；松开左键时若总位移 `<= 4pt`，向 `WKWebView` 派发 `CustomEvent('megumin:native', { detail: { type: 'toggleMiniInput' } })` 展开/收起迷你输入框；右键按下直接弹出原生 `NSMenu` 精简菜单。

### 2.3 `PetPanel` 置顶/全屏 Space 悬浮、三重脚底锚定缩放与中日文 IME 防断词焦点机（R04, R05 / AC03, AC04）

1. **`NSPanel` 透明无阴影、KVC 安全守卫、WebKit 免手势播音与导航/选文件安全委托（闭环 `#17.4/5/6/10` & `#19.6/7`）**：
   - `PetPanel` 继承 `NSPanel`，初始化 `styleMask: [.borderless, .nonactivatingPanel]`，`isOpaque = false`，`backgroundColor = .clear`，**`hasShadow = false`**（彻底杜绝 macOS WindowServer 灰色矩形外框与 GPU 合成抖动），`alphaValue = 1.0`；在启动及 `NSApplication.didChangeScreenParametersNotification` 多显示器热拔插时强制调用 `clampFrameToVisibleScreens()` 防窗口越界丢失。
   - **`WKWebViewConfiguration` 免点击手势播音**：强制设置 **`webConfig.mediaTypesRequiringUserActionForPlayback = []`**，确保在无前置鼠标点击手势时，后台到点定时提醒（`P1`）与 `L3` 主动看屏吐槽语音绝不被 WebKit 自动播放策略静默拦截！
   - **`WeakScriptMessageHandler` 防循环泄漏与 `127.0.0.1` 来源硬锁**：通过弱引用代理类 `WeakScriptMessageHandler(delegate: bridge)` 注册 `meguminPet`（打破 `WKUserContentController -> Handler -> WKWebView` 强引用环）；`WKNavigationDelegate` 仅放行 `http://127.0.0.1:<studio_port>` 顶层导航，其余外部 `http(s)` 链接一律 `decisionHandler(.cancel)` 并转交 `NSWorkspace.shared.open(url)`；`userContentController(_:didReceive:)` 首行强制校验 `message.frameInfo.securityOrigin.host == "127.0.0.1"`。
   - **`WKUIDelegate` 本地图片选择面板委托**：AppKit `WKWebView` 默认不会为文件选择控件弹窗，因此必须实现 `webView(_:runOpenPanelWith:initiatedByFrame:completionHandler:)` 唤起 `NSOpenPanel`（`allowedContentTypes = [.png, .jpeg, .webP]`，`allowsMultipleSelection = false`，**用户取消时必须调用 `completionHandler(nil)` 防止 WebKit 永久挂死**），使 `#btnPetUploadImg` -> `#petFileInput` 上传图片 100% 可用。
   - 对 `WKWebView` 透明背景设置必须先检查 Objective-C 选择子存在性：
     `if webView.responds(to: Selector(("setDrawsBackground:"))) { webView.setValue(false, forKey: "drawsBackground") }`，并同步设 `webView.underPageBackgroundColor = .clear`。
2. **置顶开关与跨全屏 Space 悬浮策略（默认设计值）**：
   - 进程启动执行 `NSApp.setActivationPolicy(.accessory)`。
   - **开启置顶（默认 `isAlwaysOnTop = true`）**：`panel.level = .statusBar`（高于普通浮动窗与全屏应用内容层），`panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]`，在切入全屏 IDE、全屏浏览器或全屏游戏 Space 时惠惠稳定悬浮于上方。
   - **关闭置顶（`isAlwaysOnTop = false`）**：`panel.level = .normal`，`panel.collectionBehavior = [.moveToActiveSpace]`，允许普通应用窗口正常遮挡惠惠。
3. **三重脚底锚定平滑缩放（R04 / AC03）**：
   - 统一缩放几何函数 `applyFootAnchoredScale(factor:)`：固定当前窗口底部水平中点 `footAnchor = CGPoint(x: frame.midX, y: frame.minY)` 不变，按 `2:3` 舞台纵横比计算新尺寸并钳位于 `[minSize: 220×330, maxSize: 840×1260]`（同时确保落入当前 `NSScreen.visibleFrame` 可见边界内），使缩放全程惠惠双脚稳稳站在桌面同一落点、零漂移：
     - **方式一（悬停 `⌥ + 滚轮`）**：子类化 `PetWebView: WKWebView` 重写 `scrollWheel(with event: NSEvent)`，当 `event.modifierFlags.contains(.option)` 时拦截滚轮增量 `delta = event.scrollingDeltaY`，按 `exp(delta * 0.0045)` 连续平滑缩放；
     - **方式二（触控板双指捏合）**：重写 `magnify(with event: NSEvent)`，按 `1.0 + event.magnification` 实时响应原生多点触控捏合缩放；
     - **方式三（右键“调整大小”临时手柄边框）**：从右键菜单或状态栏开启“调整大小”后，显示 `#petResizeFrameHint` 8 手柄边框（持续激活直至用户点击空白区、按 `Esc` 或再次切换关闭，闲置 `10s` 自动收起），拖拽四角/四边直接脚底或对角锚定缩放，结束时持久化 `frame` 至 `UserDefaults`。
4. **单一 `#petMiniTextarea` 载体与中/日文输入法（IME）防断词焦点状态机（闭环 `#10` Dim 5.2 & `#11` 裁定 7）**：

```mermaid
stateDiagram-v2
    [*] --> PassiveOverlay: 启动桌宠 (.accessory, canBecomeKey=false)
    PassiveOverlay --> PassiveOverlay: 空白穿透 / 拖拽移动 / 悬停缩放 (绝不抢底层 App 焦点)
    PassiveOverlay --> MiniInputKeyActive: 单击惠惠或气泡展开 #petMiniInputBar (inputFocusChanged focused=true)
    MiniInputKeyActive --> MiniInputKeyActive: 弹出中/日文输入法候选词窗触发 windowDidResignKey (严禁收起或 blur!)
    MiniInputKeyActive --> PassiveOverlay: 按 Esc / 发送完成收起 / 点击面板外桌面 (resignKey + 归还前序活跃 App)
```

   - **核心铁律**：
     1. 全系统仅保留 Web `#petMiniTextarea` 唯一迷你输入载体（严禁再建原生 `NSTextField` 造成草稿、贴图与快捷键双轨分裂）；
     2. 在 `PassiveOverlay` 态下，`PetPanel.allowsKeyStatus = false`（`override var canBecomeKey: Bool { allowsKeyStatus }` 返回 `false`），用户点击、拖拽、右键或缩放惠惠时，底层正在编码的 IDE 或正在游玩的全屏游戏保持活跃焦点不变；
     3. 当用户单击展开迷你输入框并请求输入焦点（JS 发 `inputFocusChanged: { focused: true }`）时：Swift 记录 `savedFrontApp = NSWorkspace.shared.frontmostApplication`（若非自身），保持 `.accessory` 策略不变（**绝不切 `.regular`、绝不强拉全屏 Space 跳回桌面 1**），置 `panel.allowsKeyStatus = true`，调用 `panel.makeKeyAndOrderFront(nil)` 与 `panel.makeFirstResponder(webView)`（必要时对非全屏桌面空间辅以轻量 `NSApp.activate()`），使 macOS `TextInputMenuAgent` / `IMKInputSession` 将简体拼音、繁体注音或日语假名候选词窗口精准挂载在 `#petMiniTextarea` 光标下方；
     4. **防 IME 候选窗断词守卫**：macOS 弹出独立输入法选词浮窗或词典联想框时，AppKit 可能对宿主 `NSPanel` 触发 `windowDidResignKey` 通知——`PetPanelController` **严禁在 `windowDidResignKey` 中自动隐藏输入框或调用 JS `blur()`**！仅当检测到全局鼠标在 `panel.frame` 之外发生真实 `leftMouseDown`/`rightMouseDown`、或用户在输入框按下非组合态 `Esc`（`!isComposing`）、或用户手动收起面板时，才退出 `MiniInputKeyActive`（置 `allowsKeyStatus = false`、`panel.resignKey()`，并在 `savedFrontApp` 仍存活时温和归还焦点）。

```swift
import AppKit
import WebKit

@MainActor
final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?
    init(delegate: WKScriptMessageHandler) { self.delegate = delegate }
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.securityOrigin.host == "127.0.0.1" else { return }
        delegate?.userContentController(controller, didReceive: message)
    }
}

@MainActor
final class PetPanel: NSPanel {
    var allowsKeyStatus: Bool = false

    override var canBecomeKey: Bool { allowsKeyStatus }
    override var canBecomeMain: Bool { false }

    init(initialRect: NSRect) {
        super.init(
            contentRect: initialRect,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.alphaValue = 1.0
        self.hidesOnDeactivate = false
        self.isMovableByWindowBackground = false
        self.applyAlwaysOnTop(true)
    }

    func applyAlwaysOnTop(_ enabled: Bool) {
        if enabled {
            self.level = .statusBar
            self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        } else {
            self.level = .normal
            self.collectionBehavior = [.moveToActiveSpace]
        }
    }
}

@MainActor
func makePetWebViewConfiguration(bridge: WKScriptMessageHandler) -> WKWebViewConfiguration {
    let cfg = WKWebViewConfiguration()
    cfg.mediaTypesRequiringUserActionForPlayback = []
    cfg.userContentController.add(WeakScriptMessageHandler(delegate: bridge), name: "meguminPet")
    return cfg
}

@MainActor
func configureTransparentWebView(_ webView: WKWebView) {
    let sel = Selector(("setDrawsBackground:"))
    if webView.responds(to: sel) {
        webView.setValue(false, forKey: "drawsBackground")
    }
    webView.underPageBackgroundColor = .clear
}
```

### 2.4 原生全屏内存框选截图、右键 `8` 项精简菜单与顶部 `NSStatusItem` 微闪指示灯（R06, R07 / AC05, AC06）

1. **纯内存零落盘框选区域截图（`RegionCaptureOverlayController`）与 `meguminPet` ⇄ `megumin:native` 双向协议**：
   - 用户点击迷你输入框 `#btnPetRegionShot`（JS 发 `meguminPet.postMessage({ type: "requestRegionCapture" })`）或触发菜单「框选区域截图提问」时，Swift 在当前光标所在 `NSScreen` 上弹出无边框十字准星半透明遮罩层（`Esc` 或右键随时取消），拖拽框选后**按目标 `NSScreen.frame` 局部左上角原点与 `screen.backingScaleFactor` 精确换算副屏/Retina `sourceRect`**。
   - 松开鼠标后遮罩立即隐藏，调用 `SCScreenshotManager.captureImage(contentFilter:configuration:)`（排除桌宠与遮罩自身）在内存中获得 `CGImage`，经 `NSBitmapImageRep` 编码为 JPEG（`compressionFactor = 0.84`，长边 `<= 1440px`）后以 Base64 通过 `CustomEvent('megumin:native', { detail: { type: 'regionCaptureCompleted', mimeType: 'image/jpeg', dataB64, width, height } })` 回传前端——前端立即调用 `stageImageAttachment`（`POST /api/attachments/stage`，字段 `"data_b64"`）暂存并挂载缩略图至 `#petImagePreviewStrip`，**全程 `0` 字节写磁盘、零覆盖用户系统剪贴板 `NSPasteboard.general`**。
   - **冻结的 `WKWebView` 双向消息全表**：
     - JS -> Swift（`window.webkit.messageHandlers.meguminPet.postMessage`）：`petReady`、`alphaMaskUpdate`（`cols: 96, rows: 144, byteLength: 1728, maskB64, hash, hitRatio, uiRects, fallbackUsed`）、`inputFocusChanged`（`focused: bool`）、`requestRegionCapture`、`openFullStudio`、`petPointerHook`；
     - Swift -> JS（`window.dispatchEvent(new CustomEvent('megumin:native', { detail }))`）：`toggleMiniInput`、`setResizeMode`（`active: bool`，兼容 `visible` 别名）、`regionCaptureCompleted`（`mimeType, dataB64, width, height`）、`applyMenuAction`（`action: "setCostume"|"setModel"|"setFocusMute"|"setScreenMode"`, `payload`——同时联动 `POST /api/sync/state` 与本地舞台）。
2. **右键 `8` 项精简原生菜单（`NSMenu`）**：
   1. `👗 换装`（二级菜单列出 `11` 套主服装，当前激活项打勾 `state = .on`；当处于 `standard` 常服时展开三槽配饰子项，并遵守 `wizard_hat` 与 `beast_ears` 互斥规则）；
   2. `🔇 静音 / 纯气泡专注模式`（切换 `normal` ⇄ `silent_bubble`）；
   3. `👁️ 看屏模式`（二级单选：`L0 · 闭眼（暂停看屏）`、`L1 · 轻伴（仅文字感知）`、`L2 · 日常混合（默认）`、`L3 · 陪玩 / 评画高频档`，附全屏视频/游戏出声策略子开关）；
   4. `🧠 对话模型`（二级单选：`DeepSeek V4.1 Flash`、`Gemini 3.6 Flash`、`Gemini 4 Hydrogen`）；
   5. `📌 始终置顶`（勾选开关，联动全屏 Space 悬浮策略）；
   6. `📐 调整大小`（开启/关闭 8 手柄临时缩放边框，附 `重置默认大小`）；
   7. `🖥️ 打开完整工作台`（在默认浏览器打开 `http://127.0.0.1:8790/`，或按住 `⌥` 在独立原生 `NSWindow` 中打开）；
   8. `🚪 退出惠惠桌宠`（触发 `BackendSupervisor` 安全清理策略后退出）。
3. **顶部系统菜单栏常驻图标（`StatusBarController`）与 `380ms` 看屏微闪指示灯**：
   - 常驻 `NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)`，图标采用红魔魔导帽/星芒矢量模板图像 + 状态角标圆点（`L0` 灰暗闭眼、`L1` 翠绿文字、`L2` 琥珀混合、`L3` 绯红高频）。
   - **看屏微闪透明提示（`flashWatchIndicator()`）**：每当 `ScreenPerceptionEngine` 执行一次屏幕采样或响应 `screen_capture_requested` 抓帧的瞬间，`@MainActor` 驱动状态栏角标在 `380ms` 内完成一次高亮脉冲微闪（`alpha 0.35 -> 1.0 -> 常态`），让用户对每一次看屏感知清晰可见且毫不刺眼。
   - 菜单内集成：`打开完整工作台（浏览器 / 独立窗口）`、`看屏档位 L0..L3 切换`、`框选区域截图`、`开机自动启动`（调用 `SMAppService.mainApp.register()` / `unregister()`，若当前运行路径不在 `/Applications` 或处于 `.requiresApproval` 状态则显示非阻塞引导副标题）、`后端状态（Studio :8790 在线/托管中 · Qwen3-TTS :18761 在线/托管中）` 及 `退出`。

---

## 三、Task 9 ↔ Task 10 冻结接口契约全集、后端托管与多端音频单活（R06, R08, R09, R12, R13 / AC05, AC07, AC08, AC11, AC12）

### 3.1 `BackendSupervisor` 自动探测复用与零误杀清理状态机（R08 / AC07）

1. **回环直连免代理与端口环境变量覆盖（支持 `:8791` 零停机真机 E2E，闭环 `#15.9`、`#16.5`、`#19.5/7`）**：
   - Swift `BackendSupervisor` 与 `PetPanelController` 读取可选环境变量 **`MEGUMIN_STUDIO_PORT`**（默认 `8790`）与 **`MEGUMIN_TTS_PORT`**（默认 `18761`），创建专用 `URLSession`（`cfg = URLSessionConfiguration.ephemeral; cfg.connectionProxyDictionary = [:]`）绕过系统 HTTP/SOCKS 代理直连 `127.0.0.1`。
2. **现役健康探针契约锁死与所有权严格区分（严禁误杀在线生产 `:8790` PID `89285` 与 `:18761` PID `42204`）**：
   - 启动时先并发探测 `GET http://127.0.0.1:<tts_port>/health`（`HTTP 200` 即判在线，超时 `1.5s`）与 `GET http://127.0.0.1:<studio_port>/api/status`（**锁死现役 `server.py` 契约：`HTTP 200` 且 `json["studio"] == "ok"`**，不依赖不存在的顶层 `ok` 布尔键，超时 `1.5s`）：
     - 若 `<tts_port>` 已可达 -> 记录 `ttsOwnership = .externalPreExisting`；若不可达 -> 使用 `Megumin_Live_Playground/.venv_qwen/bin/python -u worker_qwen.py` 拉起子进程，**拉起前从子进程 `environment` 中强制剥离 `DEEPSEEK_API_KEY`、`GEMINI_API_KEY`、`GOOGLE_API_KEY`、`LLM_API_KEY`、`OPENAI_API_KEY`、`LLM_ENV_FILE` 共 `6` 项敏感键**（与 `server.py:587` 完全一致），记录 `ttsOwnership = .spawnedByPet(proc)`；
     - 若 `<studio_port>` 已可达 -> 记录 `studioOwnership = .externalPreExisting`；若不可达 -> 拉起 `./Megumin_Live2D_Studio/start.sh --host 127.0.0.1 --port <studio_port>`，轮询 `/api/status`（`studio == "ok"`）就绪后记录 `studioOwnership = .spawnedByPet(proc)`。
   - **退出安全清理铁律**：`applicationWillTerminate` 时检查所有权枚举——凡为 `.externalPreExisting` 的端口，**发送 `0` 个信号、执行 `0` 次终止操作**；仅对 `.spawnedByPet(proc)` 且 `proc.isRunning == true` 的子进程发送 `SIGTERM`，等待至多 `3.0s` 后若仍未退出再兜底 `SIGKILL`。

### 3.2 跨阶段冻结 REST 路由与 `18` 类 SSE 事件精确对照表（board `#11` 唯一冻结基准）

所有新增后端路由统一置于 `server.py` `KNOWN_PROXY_POST_ROUTES` 快速 `404` 检查之前分发；标准客户端标识固定为桌宠 `client_id = "pet-main"`（`client_kind = "pet"`）、浏览器工作台 `client_id = "studio-<uuid8>"`（`client_kind = "studio"`）：

| 协议与路由 | 包体上限 | 请求 / 响应核心 JSON 字段契约 | Task 10 角色（生产 / 消费） |
|---|---|---|---|
| `GET /api/events/stream?client_id=<id>&client_kind=pet\|studio` | - | SSE 流：`self.close_connection = True`，写超时 `<= 5s`，**每 `8s` 发送 `: ping <ts>\n\n` 心跳**（`< 10s`，避开 `StudioHandler.timeout=15.0`），`MAX_SSE_SUBSCRIBERS = 8`，有界队列 `maxsize = 64`，同 `client_id` 重连即时踢旧连接，`server_close()` 置 `_shutdown_event`。帧信封：`{"seq": int, "type": str, "ts": float, "origin_client_id": str, "payload": dict}` | Swift 原生壳与 `?mode=pet` 订阅 `18` 类事件 |
| `GET /api/sync/state` & `POST /api/sync/state` | `64KB` | `{ "costume_state": {...}, "model_profile": "deepseek"\|"gemini_flash"\|"gemini_hydrogen", "voice_lang_mode": "auto"\|"ja"\|"zh", "screen_mode": "L0"\|"L1"\|"L2"\|"L3", "global_muted": bool, "pet_focus_mode": "normal"\|"silent_bubble", "fullscreen_voice_policy": {"video": "silent_bubble"\|"allow_voice", "game_l2": "silent_bubble"\|"allow_voice", "game_l3": "allow_voice"\|"silent_bubble"}, "audio_lease": {...}, "pending_l2_confirm": {...}\|null }` | 右键菜单、状态栏与工作台双向同步状态 |
| `POST /api/sync/lease` | `64KB` | 请求：`{"client_id": "pet-main", "client_kind": "pet", "action": "acquire"\|"renew"\|"release", "reason": str}`；响应 `audio_lease`：`{"owner_client_id": str, "owner_kind": "pet"\|"studio", "lease_epoch": int, "lease_expires_at": float}`（TTL `45s`，断连 `5s` 故障转移；请求 `/api/synth/qwen*` 支持 **HTTP 头 `X-Megumin-Client-Id`+`X-Megumin-Lease-Epoch` 或 JSON Body `client_id`+`lease_epoch` 双通道校验**，过期返 `409 AUDIO_LEASE_STALE`，转发 `:18761` 前剥离扩展键） | 桌宠对话/主动吐槽抢租发声；非 owner 端静音镜像 |
| `POST /api/sync/activity` | `64KB` | `{"client_id": "pet-main", "user_typing": bool, "host_idle_seconds": float}` | `#petMiniTextarea` 打字态与 Swift HID 空闲上报，驱动 `L3` 防插嘴 |
| `POST /api/attachments/stage` | **`12MB`** | 请求：`{"client_id": "pet-main", "source": "paste"\|"upload"\|"region_capture"\|"screen_auto", "mime_type": "image/jpeg"\|"image/png"\|"image/webp", "data_b64": "<纯Base64, 解码<=6MB>", "width": int, "height": int}`（网关兼容 `data_base64` 别名）；响应：`{"ok": true, "attachment_id": "att_...", "expires_in_s": 120}`（内存上限 `6` 张，阅后即焚零落盘） | 框选截图、贴图、上传图及 `L2`/`L3` 看屏帧暂存 |
| `POST /api/chat/stream`（及 `/api/chat`） | **`64KB` 硬锁** | 保持 `MAX_CHAT_BODY_BYTES = 65536` 不变；向后兼容可选字段：`client_id`、`attachment_ids: ["att_..."]`、`proactive_reply_to_id: "pro_..."\|null` | 迷你输入框发起多模态聊天或缝合回复主动吐槽 |
| `POST /api/chat/interrupt` | `64KB` | `{"client_id": "pet-main", "reason": "manual_stop"\|"user_stop"\|"manual_costume"\|"focus_mode"}`（仅 `enableServerInterrupt: true` 下用户手动打断/手动换装调用，AI `costume_action` 严禁调用） | 跨端同步中止流式回复、过渡台词与在途工具 |
| `POST /api/tools/confirm` | `64KB` | 请求：`{"confirm_id": "cfm_...", "decision": "approve"\|"reject", "client_id": "pet-main"}`（超时 **`90s`**；**两段无锁挂起**——Phase A 落盘 `agent_state.sqlite3` 保存 `start_clear_epoch` 后释放 `chat_lock`，`done.awaiting_confirmation === true` 前端跳过 `handleFallbackTurn`，`BEGIN IMMEDIATE` CAS 单次抢单续播） | `#petL2ConfirmBar` `[允许] / [拒绝]` 跨端同步审批 |
| `POST /api/perception/screen` | `64KB` | `{"client_id": "pet-main", "captured_at": float, "screen_mode": "L0".."L3", "frontmost_app": {"bundle_id": str, "app_name": str, "window_title": str, "category": "ide"\|"terminal"\|"browser"\|"office"\|"drawing"\|"image_viewer"\|"game"\|"video"\|"chat"\|"social"\|"shopping"\|"other", "is_fullscreen": bool}, "frame_diff_score": float, "ocr_text": str, "ocr_char_count": int, "ocr_char_density": float}`（双层脱敏，内存 `3` 帧环形缓冲 TTL `300s` 零落盘） | `ScreenPerceptionEngine` 上报本地低开销感知快照 |
| `POST /api/perception/screen_frame` | **`12MB`** | `{"client_id": "pet-main", "request_id": "scr_...", "mime_type": "image/jpeg", "data_b64": str, "width": int, "height": int}`（无在线 `pet` 或 `screen_mode == "L0"` 时服务端 `0ms` 跳过不空等 `3500ms`） | 响应 SSE `screen_capture_requested`（`timeout_ms: 3500`）按需抓屏交 `gemini-4-hydrogen` |
| `POST /api/proactive/trigger` | `64KB` | 请求：`{"client_id": "pet-main", "event_type": "scene_switch"\|"long_focus_or_stuck"\|"late_night"\|"welcome_back"\|"visual_change", "screen_mode": "L1"\|"L2"\|"L3", "event_context": str, "attachment_id": "att_..."\|null, "is_fullscreen": bool, "voice_override": "auto"\|"silent_bubble"\|"allow_voice"}`（网关兼容 `is_fullscreen_app`）；忙时立返 `accepted: false` 并即时回收 `screen_auto` 暂存图；放行并二次校验无 `P0` 进场后暂存 `active_proactive_context`（TTL `120s`），按在线 SSE 池 `0s` 指派 `audio_target_client_id` 广播 `proactive_utterance` | 5 类事件主动吐槽触发与气泡演出 |
| `POST /api/bridge/eventkit/sync` & `POST /api/bridge/eventkit/callback` | `64KB` | `sync` **纯只读更新 `AgentBrain` 内存日程缓存（`0` 写 `memory_ltm`、`0` 递增 `memory_epoch`）**；`callback` 回传 `{"bridge_req_id": "ek_...", "ok": bool, "eventkit_uid": str, "item": dict, "error": str}`（支持 `op: "create"\|"update"\|"complete"\|"delete"`；在线 `full_access` 超时 `4.0s`、`not_determined` 超时 `15.0s`、离线或 `denied` `0ms` 回退 `agent_todos`） | `EventKitBridgeService` 系统日历与提醒事项双向桥接 |
| `POST /api/memory/habit_hint` | `64KB` | `{"client_id": "pet-main", "items": [{"topic_slug": str, "display_label": str, "value_text": str, "confidence": float}]}`（网关与 `upsert_habit_hint` 兼容 `"items"` 或 `"habits"`，ASCII 正则 `^[a-z0-9_]{2,40}\Z`） | `HabitDigestAggregator` 抽象长期习惯脱敏入库 |

**冻结的 `18` 类 SSE `event_type` 完整枚举与跨端 RPC `payload` 子字段（闭环 `#15.7/8` & `#19.4/5`）**：
- `18` 类事件名：`snapshot`、`costume_changed`、`settings_changed`、`audio_lease_changed`、`turn_started`、`turn_transition`、`turn_tool_status`、`turn_segment`、`turn_done`、`turn_interrupted`、`l2_confirm_required`、`l2_confirm_resolved`、`timer_updated`、`timer_fired`、`proactive_utterance`、`screen_capture_requested`、`eventkit_action_requested`、`memory_updated`。
- 四类跨端关键 SSE `payload` 契约：
  1. `screen_capture_requested`：`{"request_id": "scr_...", "reason": str, "question": str, "timeout_ms": 3500, "max_long_edge": 1440}`；
  2. `eventkit_action_requested`：`{"bridge_req_id": "ek_...", "target": "calendar"|"reminders", "op": "create"|"update"|"complete"|"delete", "title": str, "start_iso": str|null, "end_iso": str|null, "due_iso": str|null, "notes": str, "eventkit_uid": str|null}`（服务端将 `calendar_event -> "calendar"`、`reminder_item/todo -> "reminders"`、`cancel -> "delete"` 归一化后下发）；
  3. `proactive_utterance`：`{"utterance_id": "pro_...", "source": "timer"|"screen_proactive", "event_type": str|null, "timer_id": str|null, "segments": [...], "should_speak": bool, "audio_target_client_id": str|null, "lease_epoch": int, "expires_at": float}`；`timer_fired`：`{"timer_id": str, "kind": "countdown"|"pomodoro"|"reminder", "title": str, "pomodoro_phase": str, "fired_at": float, "deferred_voice": bool}`（`_timer_loop` 投递有界异步执行器、`4.0s` 超时降级本地台词；广播前二次校验 `chat_lock`/`chat_epoch`：若 `P0` 主对话已进场则 `P2` 丢弃、`P1` 降级 `silent_bubble`；前端严格仅当 `myClientId === payload.audio_target_client_id` 时发起 TTS 合成）；
  4. **Swift `Codable` 可选子字段安全解码约定**：Swift 客户端对跨场景可选/可空字段——`screen_capture_requested.max_long_edge: Int?`（缺省回退 `1440`）、`proactive_utterance.event_type: String?`、`proactive_utterance.timer_id: String?`、`proactive_utterance.audio_target_client_id: String?`、`eventkit_action_requested.eventkit_uid: String?`（及 `start_iso`/`end_iso`/`due_iso: String?`）统一声明为 Swift `Optional` 安全解码，杜绝缺省或 `null` 触发 `DecodingError`。

---

## 四、混合分层屏幕感知、`L0`–`L3` 四档状态机与五类主动吐槽设计（R10, R11, R12 / AC09, AC10, AC11）

### 4.1 本地低开销感知层 + `gemini-4-hydrogen` 自动升格双层流水线（R10 / AC09）

1. **第一层：本地零 Token 成本感知（`ScreenPerceptionEngine` actor）**：
   - **元数据事件源（常驻极低开销）**：监听 `NSWorkspace.didActivateApplicationNotification`（实时捕获前台 `NSRunningApplication` 的 `bundleIdentifier`、`localizedName`）、`NSWorkspace.screensDidSleepNotification` / `screensDidWakeNotification`、`DistributedNotificationCenter` 屏幕锁定/解锁事件，并通过 `CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)` 读取当前活跃窗口标题与窗口尺寸是否覆盖整个 `NSScreen.frame`（判定 `is_fullscreen`），辅以 `CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .null)` 获取精准键鼠空闲秒数。
   - **按需单帧捕屏与自窗口硬排除（零 60fps 常驻视频流功耗）**：仅在 `L1`–`L3` 采样周期到期、前台场景大切换或收到 SSE `screen_capture_requested` 时，先检查 `CGPreflightScreenCaptureAccess()`：
     - 若未授权：在用户首次手动切至 `L1`–`L3` 或点框选截图时触发一次系统授权引导，被拒后自动置 `captureDegraded = true` 退回纯 `NSWorkspace` 元数据感知（绝不反复弹窗骚扰）；
     - 若已授权：查询 `SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)`，**构造 `SCContentFilter` 时必须过滤掉 `bundleIdentifier == "com.megumin.desktop-pet"`（以及当前进程 `NSRunningApplication.current.processIdentifier` 拥有的全部窗口）**，防止惠惠拍到自己的聊天气泡引发自言自语死循环！随后调用 `SCScreenshotManager.captureImage(contentFilter:configuration:)` 抓取单帧 `CGImage`（默认采样分辨率 `1280×720` / `1440×900`），同时通知 `@MainActor` `StatusBarController.flashWatchIndicator()` 闪烁 `380ms`（估算值：单帧捕获耗时 `~12–25 ms`）。
   - **`64×36` 感知帧差 + Apple Vision 多语种 OCR**：
     - 将 `CGImage` 在内存缩放到 `64×36` 灰度字节网格（`2,304` 字节），与上一采样帧计算平均绝对亮度差 `frame_diff_score = sum(|cur[i] - prev[i]|) / (2304 * 255.0) ∈ [0, 1]`（纯标量 `< 0.3 ms`）；
     - 若 `frame_diff_score >= 0.02` 或前台窗口已切换，在 `autoreleasepool` 内执行 `VNRecognizeTextRequest`（`recognitionLevel = .accurate`，`recognitionLanguages = ["zh-Hans", "zh-Hant", "ja-JP", "en-US"]`，`usesLanguageCorrection = true`），拼接置信度 `>= 0.45` 的文本行（截断至 `2,000` 字）并计算 `ocr_char_count` 与 `ocr_char_density`，经 `SecretRedactor.redact(...)` 脱敏后上报 `POST /api/perception/screen`，随即释放 `CGImage` 内存（**`0` 字节落盘**）。
2. **第二层：自动升格多模态截屏路由 `gemini-4-hydrogen`（默认设计值，board `#11` 裁定 6）**：
   - **三类精确升格触发条件**：
     1. **视觉主导类应用命中（`L2` / `L3`）**：前台 `category` 属于 `drawing`（如 Procreate/Clip Studio Paint/Photoshop/Illustrator/Blender/Figma/Sketch/Pixelmator）、`game`（Steam/原生游戏/模拟器/全屏 Metal 游戏）、`image_viewer`（Preview 看图/Photos）或 `video`（IINA/VLC/QuickTime/全屏番剧播放器）；
     2. **低文字高视觉变化命中（`L2` / `L3`）**：`ocr_char_count < 35` 且 `frame_diff_score >= 0.18`（典型如打开无字插画、壁纸、3D 渲染视图、照片或纯图形界面）；
     3. **对话显式要求看屏（`L1` / `L2` / `L3`）**：用户对惠惠说“帮我看看屏幕上这个图/报错/穿搭/代码”，Task 9 `read_screen_context(need_visual=true)` 广播 SSE `screen_capture_requested`，桌宠微闪指示灯并实时抓帧回传 `POST /api/perception/screen_frame`。
   - **模型路由与参数红线**：内存 JPEG 图像（剥离 `data:image/...;base64,` 前缀传纯 Base64）专门发送至 Gemini 原生 REST `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent`（请求头 `x-goog-api-key`，`thinkingConfig: {"thinkingLevel": "LOW"}`，严禁传 `"MINIMAL"` 或 `temperature`），提取结构化画面观察描述后注入用户当前所选主对话模型（默认 `deepseek-flash`，三模型任选），由主模型以原著惠惠口吻生成有血有肉的吐槽或指导分段。
3. **双层敏感凭据脱敏与可配置黑名单（R10 / AC09）**：
   - 默认 `excludedBundleIds: [String] = []`（按用户要求默认不设硬编码应用黑名单，但支持在配置文件或菜单热增删排除 Bundle ID，命中排除列表时跳过捕屏与 OCR）。
   - Swift `SecretRedactor` 与 Python `agent_brain` / `memory_consolidator` 双层同步拦截并替换 `sk-*`、`AIza*`、`Bearer <token>`、`ghp_*`/`github_pat_*`/`xox*`、PEM 私钥块、六大 `*_API_KEY=`、`password/passwd/secret/token=` 键值对及长度 `>= 24` 的高熵 Base64/Hex 凭据串为 `[REDACTED_SECRET]`，确保日志、SSE、内存环形缓冲与 SQLite `0` 凭据泄露。

### 4.2 `L0`–`L3` 四档看屏/陪玩频率与全屏音画策略矩阵（R11 / AC10）

| 档位 | 模式名称 | 后台采样周期 | 自动上传截屏给 `gemini-4-hydrogen` | 对话开口要求看屏 | 主动吐槽默认冷却（可调） | 全屏视频默认策略（可配） | 全屏游戏默认策略（可配） | 适用场景 |
|---|---|---|---|---|---|---|---|---|
| **`L0`** | **闭眼** | `停止（0 Hz）` | 禁止 | 仅手动贴图/传图/框选截图 | 关闭自动主动吐槽 | - | - | 需要绝对私密独处或极限省电 |
| **`L1`** | **轻伴（仅文字感知）** | 事件驱动 + `45s` 轻巡检 | **禁止自动传图**（纯本地 Vision OCR + 窗口标题） | **允许**（按需单帧抓屏） | **`15~20 分钟`**（默认 `1020s`） | `silent_bubble` | `silent_bubble` | 日常写文档/看网页，低频文字陪伴 |
| **`L2`** | **日常混合（默认）** | 事件驱动 + `20s` 巡检 | **条件自动升格**（画画/游戏/影音或低字高帧差） | **允许** | **`8~15 分钟`**（默认 `600s`） | **`silent_bubble`（静默气泡）** | **`silent_bubble`（静默气泡）** | 全天候默认桌面陪伴，看片打游戏不吵人 |
| **`L3`** | **陪玩 / 评画高频档** | 事件驱动 + `8s` 视觉巡检 | **高频视觉直通**（`frame_diff_score >= 0.14` 明显变化） | **允许** | **`25~45 秒`**（默认 `32s`） | `silent_bubble`（可改 `allow_voice`） | **`allow_voice`（允许出声指导）**（可改 `silent_bubble`） | 实时看用户画插画点评构图配色、打游戏实时出声吐槽指导 |

**`L3` 严苛防插嘴与四级并发仲裁规则（闭环 `#10` Dim 1 & `#11` 裁定 3）**：
- 全局优先级严格锁定为：**`P0 用户主动对话 / 在途流式回复 / 待决 L2 确认` > `P1 后台定时提醒到点开口` > `P2 Task 10 主动看屏吐槽（Drop-on-Busy）` > `P3 抽象习惯写库 / L2 睡眠记忆整理`**。
- 在 `ScreenPerceptionEngine` 编码上传 `/api/attachments/stage` 前、网关 `POST /api/proactive/trigger` 入口及云端推理返回广播前执行**三重防撞车校验**：只要满足以下任一条件——① `chat_lock` 被占用或流式回复未结束（或推理途中 `chat_epoch` 已递增代表 `P0` 主对话已进场）；② `:18761` 或当前在线活跃端正在播音；③ 存在 `status == 'pending'` 的 L2 确认单；④ 任一客户端在最近 `6s` 内上报 `user_typing == true`；⑤ 距上一轮用户对话或语音播报结束不足 **`12 秒`**——立即执行 **`Drop-on-Busy`**（返回 `200 {"ok": true, "accepted": false, "skip_reason": "busy"}`，且若请求携带了 `source == "screen_auto"` 的 `attachment_id`，网关立即从内存 `AttachmentStagingPool` 显式回收该帧以保护用户贴图槽位），当次吐槽直接丢弃，**绝不排队积压导致半分钟后冒出过时画面点评**。

### 4.3 五类事件检测器与 `active_proactive_context`（TTL `120s`）零滑窗污染缝合机制（R12 / AC11）

1. **五类主动触发事件判定逻辑（默认设计值）**：
   - **A. `scene_switch`（前台场景大切换）**：前台应用类别从工作学习态（`ide` / `office` / `terminal`，已持续 `>= 10 min`）切换至娱乐消费态（`game` / `video` / `shopping` / `social`）或反之（如刚写完代码打开 B 站看番或启动 Steam 游戏）；
   - **B. `long_focus_or_stuck`（长时专注或卡壳报错）**：连续活跃工作满 `60~120 min` 未休息，或连续 `>= 3 min` 停留在同一 IDE/终端窗口且 Vision OCR 持续检出错误特征词（`Traceback`、`error:`、`Exception`、`FAILED`、`panic:`、`Segmentation fault`）；
   - **C. `late_night`（深夜熬夜提醒）**：本地时间处于 `00:30–05:00` 区间且用户仍在活跃操作电脑（同一夜晚按温和提醒 -> 傲娇催睡分级冷却 `>= 45 min`，绝不高频唠叨）；
   - **D. `welcome_back`（离开/锁屏息屏后归来迎候）**：系统从屏幕休眠/锁屏恢复唤醒，或 HID 键鼠空闲 `>= 20 min` 后重新检出输入活动；
   - **E. `visual_change`（明显视觉内容变化）**：在 `L2`/`L3` 下打开新画板图层、推进大幅绘画进度、切换新图片或进入游戏 Boss 战/结算画面（`frame_diff_score >= 0.18` in `L2` / `>= 0.14` in `L3`）。
2. **`active_proactive_context`（TTL `120s`）按需缝合序列（闭环 `#10` Dim 1.2，防冲刷 `25` 轮对话滑窗）**：

```mermaid
sequenceDiagram
    participant SPE as "ScreenPerceptionEngine (Swift)"
    participant GW as "Studio Gateway (:8790)"
    participant HYD as "gemini-4-hydrogen (LOW)"
    participant LLM as "Active Dialogue LLM"
    participant PET as "WKWebView ?mode=pet"

    SPE->>GW: POST /api/proactive/trigger (event_type, screen_mode, is_fullscreen, attachment_id)
    alt P0/P1 繁忙 or user_typing or 刚聊完 <12s
        GW-->>SPE: 200 {"ok": true, "accepted": false, "skip_reason": "busy"} (零排队丢弃 + 立即回收 screen_auto 暂存帧)
    else 空闲放行
        opt attachment_id 非空 (L2/L3 视觉升格)
            GW->>HYD: generateContent (inlineData + 视觉观察提示词)
            HYD-->>GW: 结构化画面要点摘要
        end
        GW->>LLM: 生成 1~2 段原著惠惠人设吐槽 segments
        LLM-->>GW: segments (红魔中二嘴硬护短口吻)
        Note over GW: 二次校验无 P0 进场 -> 暂存 active_proactive_context (TTL=120s, 不写 dialogue_turns!) + 按在线 SSE 池 0s 指派 audio_target_client_id
        GW-->>PET: SSE proactive_utterance (segments, should_speak, audio_target_client_id, lease_epoch)
        PET->>PET: 弹出 #petBubbleCard (+ 若 should_speak 且 myClientId===audio_target_client_id 则流式 TTS 发声)
        alt 用户未理会 (>6s 气泡淡出, >120s TTL 过期)
            Note over GW,PET: 内存自然过期回收, dialogue_turns 与 memory_turn_archive 0 写入!
        else 用户点击气泡或 120s 内回复 (带 proactive_reply_to_id="pro_...")
            PET->>GW: POST /api/chat/stream (message, proactive_reply_to_id="pro_...")
            Note over GW: 将该条主动吐槽缝合为前置上下文并一并写入 25 轮滑窗与归档队列, 无缝多轮续聊!
        end
    end
```

---

## 五、EventKit 系统日历/提醒事项正统桥接与抽象长期习惯安全沉淀（R09, R13 / AC08, AC12）

### 5.1 EventKit（Calendar & Reminders）反向回调桥接与离线降级（R09 / AC08）

1. **为什么采用 SSE + 回环 HTTP 反向桥接（默认设计值）**：
   - `MeguminDesktopPet.app` 作为纯客户端连接 `127.0.0.1:8790`，**自身无需绑定监听任何本地端口**（零防火墙弹窗、零端口冲突），且作为拥有独立 `Info.plist` 与签名的原生 `.app` Bundle，是 macOS 26 TCC 授予日历与提醒事项 `FullAccess` 的唯一正统宿主（Python 命令行进程无法稳定弹出并持有独立日历/提醒事项 Bundle 权限）。
2. **授权、只读同步与 L2 审批写入闭环**：
   - **TCC 权限请求**：`EventKitBridgeService` 检查 `EKEventStore.authorizationStatus(for: .event)` 与 `.reminder`。首次触发日历/提醒功能且状态为 `.notDetermined` 时，调用 macOS 14+ 标准异步 API `try await store.requestFullAccessToEvents()` 与 `try await store.requestFullAccessToReminders()`。
   - **L1 只读快照同步（`POST /api/bridge/eventkit/sync`，严格零写 `memory_ltm.sqlite3`）**：当具备 `.fullAccess` 时，读取未来 `14` 天系统 Calendar 日程与未完成 Reminders 提醒（标题经 `SecretRedactor` 脱敏），在启动、每 `5` 分钟及监听到 `.EKEventStoreChanged` 系统通知时增量推送至网关内存缓存，供 `query_timers_and_schedule` 零延迟只读查询（**严禁在 `eventkit/sync` 中写 `memory_open_loops` 或递增 `memory_epoch`，彻底根绝周期性同步打断后台 L2 睡眠整理与系统节假日日历灌满 `200 tok` 预算**）。
   - **L2 审批后原生写入/更新/完成/删除、双档 TCC 超时与 Task 8 `Open Loops` 联动（闭环 `#16.1`、`#17.17`、`#18` 二.4、`#19.3/4`）**：
     1. 用户请求新增、修改、完成或取消日程/提醒事项时，Task 9 判定属于 L2 工具 `manage_todo_calendar`，先落盘 `pending` 确认单并向双端推送 `l2_confirm_required`，渲染摘要与 `[允许] [拒绝]`（**未经用户点击 `[允许]` 绝对不写系统日历/提醒**）；
     2. 用户点击 `[允许]`（`POST /api/tools/confirm` `decision="approve"`）后：若 `pet-main` 在线且权限非 `denied`，网关下发 SSE `eventkit_action_requested`（`bridge_req_id: "ek_..."`, `target: "calendar"|"reminders"`, `op: "create"|"update"|"complete"|"delete"`），**已授权 `full_access` 时等待回调超时为 `4.0s`，首次未决 `not_determined` 等待用户点系统 TCC 授权框时放宽至 `15.0s`**，Swift 调用 `EKEventStore.save(...)` / `remove(...)` 执行创建、标题或时间更新、标记完成或删除并回传 `POST /api/bridge/eventkit/callback`；网关仅在 L2 执行成功时按操作联动 Task 8 `memory_open_loops`（`create`/`update` 调单字典 `consolidator.upsert_manual_item({"tier": "loop", "item_id": f"loop_ek_{hash8}", ...})`，`complete` 调新增的 `consolidator.resolve_open_loop(f"loop_ek_{hash8}", status="completed")`，`delete` 调 `consolidator.delete_item("loop", f"loop_ek_{hash8}")`）；
     3. **无损即时降级**：若桌宠未启动或 TCC 权限为 `denied`（则 `0ms` 不等待），或反向回调超时，网关自动降级落入本地 `agent_state.sqlite3` `agent_todos` 表 + Task 8 `memory_open_loops`，惠惠在语音中自然告知已记入工作台内置备忘并提示可在系统设置开启日历同步。

### 5.2 抽象长期习惯聚合与 `memory_consolidator.upsert_habit_hint` 四重安全门（R13 / AC12）

1. **Swift 本地宏观稳定性过滤（`HabitDigestAggregator` actor，默认设计值）**：
   - 本地仅维护脱敏后的**类别与特征桶计数器**（如 `ide:swift_python`、`game:<sanitized_app_name>`、`creative:clip_studio`、`schedule:late_night_01_03`），**绝不缓存任何屏幕截图或 OCR 句子**。
   - 仅当某一特征桶满足跨会话稳定性门槛——**在 `>= 3` 个不同活跃时段（间隔 `>= 4h`）出现，或单日累计专注时长 `>= 45 分钟`**，且距上次同类习惯上报 `>= 6 小时` 时，才生成一条高层单行抽象描述（如 `display_label="常用开发技术栈"`, `value_text="近期持续使用 Swift 与 Python 进行 macOS 原生及 AI 应用开发"`, `confidence=0.82`）发送至 `POST /api/memory/habit_hint`。
2. **`memory_consolidator.py` 新增 `upsert_habit_hint` 安全协议（闭环 `#9` 冲突 4 & `#11` 裁定 2）**：
   - 严禁盲调 `upsert_manual_item({"pinned": False})` 以免冲掉用户已手动置顶锁定的条目！在 `memory_consolidator.py` 新增专用方法 `upsert_habit_hint(self, payload: Mapping[str, Any], ...)`，在 `self._db_lock` 与单个 `BEGIN IMMEDIATE` 事务内执行四重确定性护栏：

```python
import re

_HABIT_SLUG_ASCII_RE = re.compile(r"^[a-z0-9_]{2,40}\Z")

def validate_habit_hint_entry(raw_item: dict, *, sanitize_fn, contains_secret_fn, is_persona_poison_fn) -> tuple[int, dict]:
    slug = str(raw_item.get("topic_slug") or "").strip().lower()
    if not _HABIT_SLUG_ASCII_RE.match(slug):
        return 400, {"ok": False, "error_code": "INVALID_REQUEST", "detail": "invalid ASCII topic_slug"}
    raw_label = str(raw_item.get("display_label") or "").strip()
    raw_val = str(raw_item.get("value_text") or "").strip()
    if "\n" in raw_val or "\r" in raw_val or len(raw_val) > 120 or not raw_val or not raw_label:
        return 400, {"ok": False, "error_code": "INVALID_REQUEST", "detail": "habit value must be concise single-line abstraction"}
    if contains_secret_fn(raw_label) or contains_secret_fn(raw_val):
        return 400, {"ok": False, "error_code": "SECRET_REJECTED", "detail": "secret pattern rejected"}
    clean_label = sanitize_fn(raw_label)[:32]
    clean_val = sanitize_fn(raw_val)[:80]
    profile_key = f"habit:screen:{slug}"
    if (
        is_persona_poison_fn(profile_key, is_key_or_label=True)
        or is_persona_poison_fn(clean_label, is_key_or_label=True)
        or is_persona_poison_fn(clean_val)
    ):
        return 400, {"ok": False, "error_code": "INVALID_MEMORY_KEY", "detail": "canon persona override rejected"}
    conf = max(0.50, min(0.95, float(raw_item.get("confidence", 0.82))))
    return 200, {
        "profile_key": profile_key,
        "category": "habit",
        "display_label": clean_label,
        "value_text": clean_val,
        "confidence": conf,
        "source_turn_range": "habit_obs",
    }
```

   - **数据库原子写入规则**：
     - 先查询 `SELECT pinned FROM memory_core_profile WHERE profile_key = ?`：**若已存在且 `pinned == 1`，立即跳过该条并返回 `skipped_pinned: True`（100% 保护用户置顶项）**；
     - 若不存在或 `pinned == 0`，以 `category = 'habit'`、`source_turn_range = 'habit_obs'`、`pinned = 0` 幂等 `INSERT ... ON CONFLICT(profile_key) DO UPDATE ... WHERE memory_core_profile.pinned = 0`；
     - 同事务执行 `UPDATE memory_consolidation_state SET memory_epoch = memory_epoch + 1, updated_at = ? WHERE singleton_id = 1` 并调用 `self._rebuild_snapshot_locked()`，使任何飞行中的后台 L2 睡眠整理在提交前因 `memory_epoch` CAS 失配而安全放弃旧快照覆盖，且伴生库 `data/memory_ltm.sqlite3` 永久维持精确 **`7` 张表**不变。

---

## 六、关键架构取舍、异常降级矩阵与资源预算（R01–R16 / AC00–AC15）

### 6.1 核心技术取舍对照表

| 决策点 | 选定方案（Task 10 锁定） | 备选排除方案 | 取舍依据（引用规则 / AC） |
|---|---|---|---|
| 原生壳技术栈 | **Swift 6.3 + AppKit `NSPanel` + `WKWebView`（`Megumin_Desktop_Pet/`）** | Electron / Tauri(Rust) / PyObjC | 宿主机无 Node/Electron/Rust 且严禁新增 Python `pip` 包；原生 Swift + WebKit 共享系统动态库，安装包仅数 MB，天然拥有正统 `ScreenCaptureKit`、`Vision`、`EventKit` 与 `.nonactivatingPanel` 能力（`R01 / AC01, AC03`） |
| 像素 Alpha 穿透机制 | **`index.html` `96×144` 离屏 2D Canvas `12Hz/4Hz` 降采样 + `3×3` 八邻域膨胀 + FNV-1a 去重 + Swift Y 轴翻转 `O(1)` 查表** | ① WebGL 每帧 `gl.readPixels`；② 修改 `js/live2d-stage.js` 导出网格 | 方案① 阻塞 120fps WebGL 管线；方案② 撞碎 `test_task8:126` 对 `js/live2d-stage.js` 的 SHA-256 硬锁。选定方案零改受锁 JS、单次采样 `< 0.08ms`、Swift 命中 `< 50ns` 零闪烁（`R02, R05 / AC01, AC04`） |
| 迷你对话输入载体 | **单一 Web `#petMiniTextarea` + 动态 `.accessory` `canBecomeKey` + 忽略 `windowDidResignKey` 自动收起** | 原生 `NSTextField` + Web 双输入框 | 双输入框会导致草稿、贴图缩略图与快捷键状态分裂；在 `windowDidResignKey` 不误关面板即可完美兼容中/日文输入法独立候选词浮窗且不跳出全屏 Space（`R05, R06 / AC04, AC05`） |
| 屏幕捕获方式 | **按需单帧 `SCScreenshotManager.captureImage`（排除自身 `com.megumin.desktop-pet`）** | 常驻 `SCStream` 30/60fps 连续视频流 | 桌宠看屏最高频档 `L3` 为 `25~45s`（巡检 `8s`），按需单帧捕获在静息期 GPU/CPU 占用为 `0%`，且排除自身窗口彻底消除读自己气泡死循环（`R10, R11 / AC09, AC10`） |
| 主动吐槽历史持久化 | **内存 `active_proactive_context`（TTL `120s`），仅用户点击或回复时缝合落盘** | 每次主动吐槽直接写入 `dialogue_turns` | 直接写库会在 `L3` 高频档 `15` 分钟内把用户真实 `25` 轮对话全部挤出滑窗并污染睡眠整理；按需缝合兼顾零滑窗污染与点击无缝多轮接话（`R12 / AC11`） |

### 6.2 故障恢复与边界降级矩阵

| 异常 / 边界场景 | 确定性检测与恢复行为 | 对应规则 / AC |
|---|---|---|
| 用户拒绝或中途撤回「屏幕录制」TCC 权限 | `CGPreflightScreenCaptureAccess() == false` 或 `SCScreenshotManager` 抛权限错误：立即停用截图与 Vision OCR，平滑退回 `NSWorkspace` 应用切换/时间作息感知，状态栏提示开启路径，零崩溃、零循环弹窗 | `R10 / AC09` |
| 用户拒绝「日历 / 提醒事项」TCC 权限或桌宠未启动 | `POST /api/bridge/eventkit/sync` 标记 `denied` 或离线：Task 9 `manage_todo_calendar` 自动降级写入本地 `agent_todos` + Task 8 `memory_open_loops`，功能 100% 可用 | `R09 / AC08` |
| 宿主机已有在线生产 `:8790`（PID `89285`）与 `:18761`（PID `42204`）时启动/退出桌宠 | `BackendSupervisor` 标记 `.externalPreExisting` 直接复用；桌宠退出时对外部 PID 发送 `0` 个信号，现网生产服务毫发无损 | `R08, R15 / AC07, AC14` (`T10-05`, `T10-09`) |
| 桌宠与浏览器工作台同时打开、或双端同时点击 L2 `[允许]` | `audio_owner` 租约保证仅当前活跃交互端调 `:18761` 发声（过期端请求返 `409 AUDIO_LEASE_STALE`）；`POST /api/tools/confirm` 经 `BEGIN IMMEDIATE` CAS 保证工具仅执行 `1` 次、另一端经 SSE 即刻收起 | `R06, R08 / AC05, AC07` |
| 屏幕上正打开 `.env`、终端 API Key 或密码管理器 | Swift 出站 `SecretRedactor` 与 Python 入站 `_MULTI_SECRET_RE` + 高熵检测双层脱敏为 `[REDACTED_SECRET]`，且原始图像 `100%` 纯内存阅后即焚零落盘 | `R10, R13 / AC09, AC12` |
| 外接显示器拔出导致持久化的桌宠窗口坐标落入屏幕外 | 启动及 `NSApplication.didChangeScreenParametersNotification` 时自动将 `panel.frame` 钳位回主屏幕 `visibleFrame` 安全内边距，确保随时可见可点 | `R04 / AC03` |

### 6.3 性能与资源开销预算（估算值 vs 硬上限）

- **舞台渲染与穿透采样**：Live2D WebGL 舞台保持 `60–120 fps` 零逐帧堆分配；`96×144` 离屏 2D Canvas 降采样在 `12Hz` 下单次耗时 `< 0.12 ms`（估算值 `~0.06 ms`），Swift `O(1)` 鼠标穿透查表 `< 1 μs`。
- **看屏感知内存与磁盘红线**：原始截图与框选截图落盘字节数硬上限 **`== 0 Bytes`**；网关 `/api/attachments/stage` 内存暂存最多 `6` 张、单张解码 `<= 6MB`、TTL `120s` 自动释放；`/api/perception/screen` 内存环形缓冲最多 `3` 帧文本快照、TTL `300s`。
- **原生壳包体与常驻内存**：`MeguminDesktopPet.app` 本身 Mach-O 二进制 `< 4 MB`（估算值 `~1.8 MB`），复用系统共享 `WebKit.framework` 与既有 `:8790`/`:18761` 后端，不引入第 2 份 TTS 模型显存副本。
