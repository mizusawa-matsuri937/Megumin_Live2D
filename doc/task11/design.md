# Task 11：惠惠 macOS 原生悬浮桌宠真透明去白框、物理底边 0pt 贴底、单窗子舞台独立缩放与恒定尺寸避脸对话框专项加固 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段执行计划、基线备份、`:8791` 真机 E2E 与四级应急回滚规程见 [tasks.md](tasks.md)，逐项验收核对清单见 [checklist.md](checklist.md)。工程全局底座见 [project-config.md](../project-config.md) 与 [README.md](../../README.md)，前序基线见 [doc/task10/spec.md](../task10/spec.md)、[doc/task10/design.md](../task10/design.md)、[2026-12-15-task10-implemented.md](../handoffs/2026-12-15-task10-implemented.md) 及 [2026-12-15-task9_5-remediation.md](../handoffs/2026-12-15-task9_5-remediation.md)。

本文严格按三类证据状态区分标注：

- **已核实代码事实**：来自本轮对宿主机 `macOS 26.5.1`（`arm64`）、`Xcode 26.6`（`Swift 6.3.3`、`MacOSX26.5.sdk`）、`NSScreen` 实机几何、`WKWebView` Objective-C 运行时方法表、`Megumin_Desktop_Pet/` 全部 `13` 份 `.swift` 源码 + `6` 份单测以及 `Megumin_Live2D_Studio/` 前端/舞台/单测代码的只读实测取证。
- **默认设计值**：经用户确认锁定的 Task 11 架构参数——`_setDrawsBackground:` KVC 真透明链路、基于 `characterBounds` 的物理屏幕底边 `0pt` 贴底与 `>= 60%` 躯干防丢钳位、单窗子舞台方案 A（人物独立缩放 `[160×240, 840×1260]` pt、外层最小承载包络 `364×460` pt、`340px` 恒定输入框、`320~340px` 帽尖上方/自动侧挂避脸气泡与 L2 卡）及 `6` 项 P1 + `3` 项 P2 协同修复参数。
- **估算值**：有待实施期在宿主机 Apple Silicon M4 Pro 真机桌面实测复核的 `WKWebView.takeSnapshot` 单次探针耗时（预计 `15~45ms`）与子视口动态滑移重排帧耗时（预计 `< 1.5ms`）。

当前阶段：本轮严格为 **Planning-Only（仅规划交付）**（`R01, R12 / AC00`）——仅新增 `doc/task11/{spec,design,tasks,checklist}.md` 四份文档并实跑 `T11-00` 与历史 `T10`–`T4` 只读门禁（`tasks.md` 仅勾选 `T11-00` `[x]`，`T11-01..T11-07` 与 `checklist.md` 中 `AC00..AC11` 共 `12` 项全部保持 `- [ ]` `计划，未执行`）；规划期对业务代码、测试文件、`.env`、正式三库与在线 `:8790`（PID `25114`）/ `:18761`（PID `42204`）保持 `0` 修改与 `0` 扰动。

---

## 一、三大核心痛点的实证根因排查与零解锁可行性证明（R02, R03, R04, R05, R06 / AC01, AC02, AC03, AC04, AC05）

### 1.1 【核心问题 1】人物外围白色矩形方框的真实根因与三层原生透明自证（已核实代码事实 + 默认设计值）

1. **真实根因定位（已核实代码事实）**：
   - **主根因（P0 · `PetPanelController.swift:448-455` 选择子名称错误导致 KVC 100% 死代码跳过）**：
     现役 `PetPanelController.configureTransparentWebView(_:)` 代码为：
     `let sel = Selector(("setDrawsBackground:")); if webView.responds(to: sel) { webView.setValue(false, forKey: "drawsBackground") }`。
     本轮在宿主机 `macOS 26.5.1`（`MacOSX26.5.sdk`）使用 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcrun swiftc` 枚举 `WKWebView` 实例方法表并实测 KVC 状态，得出铁证：
     - `webView.responds(to: Selector(("setDrawsBackground:")))` 返回 **`false`**（`setDrawsBackground:` 仅存在于旧版 WebKitLegacy `WebView`，现代 `WKWebView` 从未暴露无下划线公有 setter）；
     - `WKWebView` 实际实现的是带前导下划线的私有方法 **`_setDrawsBackground:`**（`responds == true`）与 **`_drawsBackground`**（`responds == true`），Objective-C KVC `setValue(false, forKey: "drawsBackground")` 正是通过标准 `set<Key>: -> _set<Key>:` 查找链调用 `_setDrawsBackground:`；
     - 因前置 `if webView.responds(to: Selector(("setDrawsBackground:")))` 恒为 `false`，`setValue(false, forKey: "drawsBackground")` **从未被执行**！实测未执行时 `webView.value(forKey: "drawsBackground") == 1`（`true`）且 **`webView.isOpaque == true`**，导致 WebKit `WebPageProxy` / `LocalFrameView` 始终在页面最底层填充默认不透明纯白背景（`#FFFFFF`），且 AppKit 图层合成器将整个 `PetWebView` 矩形视作不透明白盒合成到桌面上；
     - 实测一旦改为检查 `_setDrawsBackground:` 并执行 `webView.setValue(false, forKey: "drawsBackground")`，`webView.value(forKey: "drawsBackground")` 立即变为 **`0`（`false`）**，且 **`webView.isOpaque` 立即由 `true` 变为 `false`**！
   - **为何 Task 10 单测与 E2E 未捕获该白框（已核实代码事实）**：
     - `PanelAndAlphaHitTests.swift:118-120` 同样写成了 `if webView.responds(to: Selector(("setDrawsBackground:"))) { XCTAssertEqual(...) }`，在 `macOS 26.5.1` 下条件恒假被空跳过（假绿）；
     - Task 10 E2E 透明截图（`task10_e2e_03_pet_transparent.png`）由无头 Chrome CDP（`Emulation.setDefaultBackgroundColorOverride`）拍摄，绕过了原生 `WKWebView`，而原生窗口 `screencapture -l 10268` 受录屏 TCC 拦截未产出图像。
   - **次生瞬态根因（P1 · `index.html:8-11, 1029-1031` 首屏样式时序晚于模块图加载）**：
     现役 `document.documentElement.classList.add('pet-mode')` 位于 `index.html` 第 `1030` 行 `<script type="module">` 内，需等 `1,000` 余行 DOM 解析及 `8` 个 `js/*.js` ES 模块全部抓取解析完毕才执行；在此前约 `50~200ms` 窗口期内，`<html>` 尚未带 `.pet-mode`，`style.css:32` 的 `html, body { background: var(--bg); }`（`#0b0a10`）与 `.topbar`/`.studio-panel` 会在透明窗内闪现一帧暗色工作台矩形。
   - **WebGL / PIXI 舞台层排除确认（已核实代码事实）**：
     核查 `js/live2d-stage.js:2326-2334` 与 `vendor/pixi.min.js` 源码确认：`PIXI.Application` 传入 `backgroundAlpha: 0` 与 `preserveDrawingBuffer: false` 时，`useContextAlpha` 默认 `true`，WebGL 上下文以 `{ alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: false }` 初始化且每帧 `clearBeforeRender: true` 清零为 `[0, 0, 0, 0]`。因此 **WebGL 画布本身已 100% 透明，完全无需解锁修改 `js/live2d-stage.js`**（`R02, R03 / AC01, AC02`）。

2. **根治方案与免录屏 TCC 的原生 `WKWebView` 三层透明真机实证手段（默认设计值，`R03 / AC02, AC10`）**：
   - **五重透明锁死**：
     1. `PetPanelController.configureTransparentWebView(_:)` 检测 `responds(to: Selector(("_setDrawsBackground:"))) || responds(to: Selector(("setDrawsBackground:")))` 后执行 `setValue(false, forKey: "drawsBackground")`，并设 `underPageBackgroundColor = .clear`；
     2. `PetWebView` 显式重写 `override public var isOpaque: Bool { false }`；
     3. `panel.contentView` 容器 `NSView` 与 `ResizeHandlesOverlayView` 显式设置 `layer?.backgroundColor = CGColor.clear`、`layer?.isOpaque = false`；
     4. `PetWebBridge` 在 `webView(_:didCommit:)` 与 `webView(_:didFinish:)` 中幂等重调 `PetPanelController.configureTransparentWebView(webView)`，防止 WebContent 进程重建或重载时复位背景标志；
     5. `index.html` 在 `<head>`（`<link rel="stylesheet" href="/style.css" />` 之前）加入 `6` 行内联同步脚本：一旦 `URLSearchParams(location.search).get('mode') === 'pet'` 立即置 `document.documentElement.classList.add('pet-mode')` 与 `dataset.viewMode = 'pet'`，并在 `style.css` 设 `html.pet-mode { color-scheme: dark; background: transparent !important; }`，从首字节渲染起彻底零残框。
   - **三层真机实证手段（彻底突破录屏 TCC 限制）**：
     - **第 1 层（XCTest 属性硬断言，禁条件跳过）**：在 `PanelAndAlphaHitTests` 无条件断言 `webView.value(forKey: "drawsBackground") as? Bool == false` 且 `webView.isOpaque == false`；
     - **第 2 层（进程内 `WKWebView.takeSnapshot(with:)` 内存 RGBA 像素探针，免任何 TCC 权限）**：`takeSnapshot` 直接走应用自身 `WebPageProxy` 内部 IPC 合成位图，不经过 WindowServer 屏幕录制，**无需 `ScreenCapture` TCC 授权**、亦不捕获用户桌面任何像素；在真机 `:8791` E2E（支持可选诊断环境变量 `MEGUMIN_PET_TRANSPARENCY_PROBE_PATH=/tmp/megumin_t11_alpha_probe.json`，仅输出 JSON 数值指标，零图片落盘）中采样位图四角 `(4,4)`、`(w-5,4)`、`(4,h-5)`、`(w-5,h-5)` 与左右中点透明区，硬性验证 `alphaComponent == 0.0`（`<= 1/255`）且无 `RGB(255,255,255)` 白底，同时采样人物躯干中心点验证 `alphaComponent > 0.9`；
     - **第 3 层（WindowServer `screencapture -l <windowID>` 桌面合成复核，配合 Task 10 `AC14` 录屏授权后收口）**：授予录屏权限后实拍原生窗口合成帧做最终人工目视签收。

---

### 1.2 【核心问题 2】无法拖到屏幕最底部的实证根因与 `characterBounds` `0pt` 贴底数学模型（已核实代码事实 + 默认设计值）

1. **真实根因定位（已核实代码事实）**：
   本轮在宿主机实测主显示器 `NSScreen.screens[0]` 几何参数为：
   - `screen.frame = (x: 0.0, y: 0.0, width: 1512.0, height: 982.0)`；
   - `screen.visibleFrame = (x: 0.0, y: 84.0, width: 1512.0, height: 865.0)`（底部 Dock 占去整条 **`84.0pt`** 高度，顶部刘海/菜单栏占去 **`33.0pt`**，`safeAreaInsets.top = 32.0pt`）。
   现役代码存在**两层叠加的底部空气垫**：
   - **第一层（`84.0pt` Dock 整宽禁区 · `PetPanelController.swift:158-162, 786, 891`）**：拖拽松手瞬间（`case .endDrag:`）调用 `clampFrameToVisibleScreens(persist: true)`，将外层 `panel.frame.minY` 强行弹回 `visibleFrame.minY`（`84.0pt`），即便用户把惠惠拖到屏幕左下角或右下角完全没有 Dock 图标的空白桌面上，也会被硬生生弹高 `84pt`；
   - **第二层（画布内 `5%` 脚底透明留白 · `js/live2d-stage.js:831`）**：`computeNormalizedCameraTransform` 在 `mode === 'full'` 下设定 `const floorScreenY = h * 0.95;`，即惠惠靴底距离透明画布底边还有 `5%` 的内部透明留白（默认 `630pt` 高时为 `31.5pt`，旧最小 `330pt` 高时为 `16.5pt`）。
   - **叠加实测值**：两项相加，默认尺寸下惠惠双脚距屏幕物理底边恒有 **`84.0 + 31.5 = 115.5pt`**（Retina `231px`）无法消除的悬空带；即便缩到旧最小尺寸仍有 **`84.0 + 16.5 = 100.5pt`**（超屏幕总高 `10%`）的悬空带！左右两侧同理因人物在画布内占 `x ∈ [0.24, 0.76]`，外框碰边导致肩膀距屏幕侧边仍有 `24%` 面板宽度的透明空气墙。

2. **基于人物可见外接框 `characterScreenRect` 的 `0pt` 贴底与防丢钳位规则（用户确认，`R04 / AC03`）**：
   - 设 `PetPanel` 屏幕矩形为 `F = (fx, fy, fw, fh)`（AppKit 左下原点），人物子视口在面板内的归一化左上原点矩形为 `S = (sx, sy, sw, sh)`（`stageRect`），人物在子视口内的归一化碰撞包络为 `B = (bMinX, bMinY, bMaxX, bMaxY)`（由 `computePetAlphaMaskUI` 实时测得，未就绪前取安全默认 `{ minX: 0.22, minY: 0.06, maxX: 0.78, maxY: 0.95 }`）：
     - 面板内人物可见外接框（AppKit 左下原点，`pt`）：
       - `charLocalMinX = fw * (sx + sw * bMinX)`，`charLocalMaxX = fw * (sx + sw * bMaxX)`，`charVisW = max(32, charLocalMaxX - charLocalMinX)`；
       - `charLocalMinY = fh * (1.0 - (sy + sh * bMaxY))`（**人物靴底距 `panel.frame.minY` 的精确透明留白高度 `footBottomPadPt`**！），`charLocalMaxY = fh * (1.0 - (sy + sh * bMinY))`，`charVisH = max(48, charLocalMaxY - charLocalMinY)`。
     - 人物真实屏幕外接框 `C`：
       - `C.minX = fx + charLocalMinX`，`C.maxX = fx + charLocalMaxX`；
       - `C.minY = fy + charLocalMinY`（真实靴底屏幕 Y 坐标），`C.maxY = fy + charLocalMaxY`（真实帽尖屏幕 Y 坐标）。
   - **目标显示器选择**：取与当前人物可见框 `C`（若 `C` 完全越界则取中心点最近）相交面积最大的 `NSScreen`（记物理全屏框 `SF = screen.frame`、工作区框 `VF = screen.visibleFrame`）。
   - **垂直钳位（直贴物理底边 `0pt` + 顶边避让菜单栏/刘海 + `>= 60%` 躯干防丢）**：
     - 允许靴底 `C.minY` 下探至 `SF.minY`（即当用户拖到底部时，`C.minY == SF.minY`，此时 `panel.frame.minY = SF.minY - charLocalMinY`，将画布内 `5%` 脚底透明留白刚好沉入屏幕下沿之外，**惠惠双靴 `0.0pt` 严丝合缝踩在屏幕物理底边上**！）；
     - 若用户继续往下猛拖，防丢下限要求至少保留 `60%` 人物可见高度在屏幕内，即 `C.maxY >= SF.minY + 0.60 * charVisH`（等价于 `C.minY >= SF.minY - 0.40 * charVisH`，但日常贴底停靠默认吸附/允许至 `C.minY >= SF.minY - 0.40 * charVisH`？注意区分：**为让“拖到底就稳稳踩在屏幕底边”手感最干脆，底部最低允许 `C.minY = SF.minY`（双脚 `0pt` 踩底，此时 `100% >= 60%` 人物身体完整在屏内，既能彻底贴底又绝不会把半截腿拖出屏幕外！）**；顶边约束帽尖 `C.maxY <= VF.maxY`（若人物放大后 `charVisH > VF.maxY - SF.minY`，则优先保证头部与 `>= 60%` 躯干在 `[SF.minY, VF.maxY]` 内））。
   - **水平钳位与边缘子视口滑移（侧边 `0pt` 贴靠 + `>= 60%` 宽度防丢 + UI 卡片零越界）**：
     - 水平方向允许人物可见框 `C` 贴靠左右物理屏边并最多探出 `40%`（即保留 `>= 60%` 人物可见宽度在 `[SF.minX, SF.maxX]` 内：`C.maxX >= SF.minX + 0.60 * charVisW` 且 `C.minX <= SF.maxX - 0.60 * charVisW`）；
     - 当人物缩小时 `fw > charW`（例如 `fw = 364pt, charW = 160pt`），优先将 `panel.frame.minX` 保持在 `[SF.minX, SF.maxX - fw]` 内，并通过调节面板内部子视口水平偏移 `stageOffsetX ∈ [0, fw - charW]` 来跟随用户左右拖拽——这样惠惠本体可以一路走到屏幕最左/最右边角，而 `364pt` 面板内的 `340px` 输入框和气泡始终 `100%` 留在屏幕内，绝不被显示器边框切掉半截！
   - **贴底时的输入框安全上抬（`--pet-safe-bottom`）**：
     - 当 `panel.frame.minY < SF.minY`（因补偿 `5%` 脚底透明留白使 `panel.frame.minY` 约为 `-12pt ~ -31pt`）时，Swift 计算 `safeBottomInsetPt = max(0, SF.minY - panel.frame.minY) + 10` 并同步给前端 CSS 变量 `--pet-safe-bottom`，`#petMiniInputBar` 以 `bottom: var(--pet-safe-bottom, 10px)` 定位，始终完整悬浮在物理屏幕底边上方 `10pt` 处，绝不被底边裁切。

---

### 1.3 【核心问题 3】固定尺寸对话框/气泡/L2 确认卡的架构方案对比与裁定（默认设计值，`R05, R06 / AC04, AC05`）

针对“缩小人物时对话框跟着缩成迷你版且遮挡脸部”的核心诉求，详细对比两种候选架构：

| 评估维度 | **方案 A（推荐并已由用户拍板）：单窗子舞台解耦（单一透明 `PetPanel` + 单一 `WKWebView` 内 `#stage-area` 子视口独立缩放 + `#petOverlayRoot` 恒定尺寸避脸布局）** | **方案 B：双窗物理拆分（人物 `PetPanel` 仅放 `2:3` 舞台 + 独立跟随的子窗口 `DialogPanel` 承载第二个 `WKWebView` 或原生控件）** |
|---|---|---|
| **缩放解耦与可读性** | 人物子视口 `charW × charH` 独立在 `[160×240, 840×1260]` 缩放；外层透明 `PetPanel` 保底 `max(charW, 364) × max(charH + topHeadroom, 460)`，`#petMiniInputBar` 恒定 **`340px`**、`#petBubbleCard`/`#petL2ConfirmBar` 恒定 **`320~340px`**，字号与按钮 `100%` 恒定清晰 | 子窗口固定 `360px` 宽，同样能保持固定字号与输入框宽度 |
| **单一输入载体与契约兼容性** | **100% 原生保留** `index.html` 唯一 `#petMiniTextarea`、`23` 个静态 `#pet*` DOM ID、`48 + 23` 钩子与 `DialogueController` 内存附件条/主动吐槽缝合状态，零状态同步裂缝 | 若用原生 `NSTextView` 则直接违反“单一输入载体”与 `23` 静态 DOM 契约；若开第二个 `WKWebView` 则草稿、剪贴板贴图预览、L2 倒计时与 `activeProactiveId` 分裂在两个 JS 上下文中 |
| **中日文 IME 候选词窗与全屏 Space** | **零风险延续已验证状态机**：仍在同一个 `.accessory` `PetPanel` 内动态切换 `allowsKeyStatus` 且严守 `windowDidResignKey` 不收起，全屏 Space 下 `.fullScreenAuxiliary` 单窗零跳变 | macOS 14–26 下 `NSPanel.addChildWindow` 与 `.canJoinAllSpaces` + `.fullScreenAuxiliary` 组合在切 Space 时极易脱钩闪烁，且父子面板焦点切换易触发 IME 候选窗断词 |
| **扩展透明区穿透与 `96×144` 掩码精度** | `96×144` 位图 **100% 聚焦映射在 `stageRect`（`charW × charH`）上**（缩至 `160×240` 时单格达 **`1.67pt`** 超高精度，绝不劣化！），`stageRect` 与 `uiRects` 之外区域 `O(1)` 直返 `ignoresMouseEvents = true` `100%` 穿透 | 人物窗本身保持 `96×144`，但需同时维护两个独立窗口的全局鼠标监听与 `ignoresMouseEvents` 仲裁，重叠边界易产生事件抢占 |
| **内存/GPU 开销与 `100` 锚点影响** | **零新增进程**、零额外 WebContent 内存开销，**`js/live2d-stage.js` 等 `100` 处只读锚点 `0` 字节改动** | 双 `WKWebView` 额外增加一套 `WebContent` + GPU 合成内存（约 `+80~120 MB`）与双窗坐标跟随开销 |

**结论**：选定 **方案 A（单窗子舞台解耦 + 智能帽尖上方/肩旁侧挂避脸布局）**。

---

## 二、全面代码与体验 Review 问题分级清单（P0 / P1 / P2）（R03–R09 / AC02–AC08）

通读 `Megumin_Desktop_Pet/` 全部 `13` 份 `.swift` 与 `Megumin_Live2D_Studio/` `?mode=pet` 代码后，按实证分级汇总全部真实问题与处置决策（严禁臆造）：

| 级别 | 编号与问题摘要 | 精确代码位置（`file:line`） | 实证根因与复现表现 | Task 11 处置 |
|---|---|---|---|---|
| **P0** | **P0-1**：人物外围出现不透明白色矩形方框 | `PetPanelController.swift:448-455`、`PanelAndAlphaHitTests.swift:118-120` | `WKWebView` 仅响应私有 `_setDrawsBackground:`，`responds(to: "setDrawsBackground:")` 恒为 `false` 致 KVC 跳过，`drawsBackground=1`、`isOpaque=true` | **纳入修复**（`R03 / AC02`） |
| **P0** | **P0-2**：人物无法拖到屏幕最底部（悬空 `100.5~115.5pt`）及侧边留空 | `PetPanelController.swift:158-162, 786, 890-894`、`js/live2d-stage.js:831` | 松手强钳外框至 `visibleFrame.minY`（本机 `84pt` Dock 高）叠加画布内 `5%` 脚底透明留白 | **纳入修复**（`R04 / AC03`，零改 `live2d-stage.js`） |
| **P0** | **P0-3**：缩小人物时迷你输入框、气泡与 L2 确认卡跟着缩成迷你版 | `PetPanelController.swift:11-37`、`PetConstants:14`、`style.css:3454, 3544, 3572` | 面板缩至 `220×330` 时 UI 卡片 `width: min(96%, 350px)` 被迫缩至 `~188px`，按钮挤压、字小难打字 | **纳入修复**（`R05, R06 / AC04, AC05`） |
| **P1** | **P1-1**：气泡 + L2 确认卡双卡堆叠遮挡惠惠脸部/口型，且长文本气泡无高度上限 | `style.css:3413-3422, 3442-3559`、`index.html:142-168` | `.pet-top-stack` 从人物框顶 `10px` 向下堆叠，直接覆盖 `16.5%~31%` 面部区；`#petBubbleText` 无 `max-height` | **纳入修复**（`R06 / AC05`：帽尖上方留白 + 近顶边自动侧挂 + `max-height: 148px` 滚动） |
| **P1** | **P1-2**：`8` 手柄边框在子舞台解耦后会包住外圈空透明区、Web/原生双框重影，且光标移出后卡在缩放箭头 | `PetPanelController.swift:266-294, 481-505, 801-804`、`AlphaHitMaskTracker.swift:299, 384-400`、`style.css:3428-3436` | 原生 `ResizeHandlesOverlayView` 与 Web `#petResizeFrameHint` 同时按外框绘制；`mouseMoved` 设 `handle.cursor.set()` 后离开手柄/退出模式从未调 `NSCursor.arrow.set()` | **纳入修复**（`R05 / AC04`） |
| **P1** | **P1-3**：`pet-mode` 隐藏 `#toast` 致贴图/L2/换装报错零反馈，且原生框选 `.permissionDenied`/`.failed` 被静默吞掉 | `style.css:3409`、`index.html:1149, 5004, 5995-6016, 7679-7706, 7844-7847`、`PetAppDelegate.swift:682-686` | `#toast` `display: none !important`；`PetAppDelegate` 将框选无录屏权限与截屏失败等同 `.cancelled` 静默忽略 | **纳入修复**（`R07 / AC06`） |
| **P1** | **P1-4**：本机 `32pt` 刘海屏 MacBook Pro 原生全屏窗口（高 `950pt`）被误判为非全屏 | `PetPanelController.swift:699-703`、`ScreenPerceptionEngine.swift:465-482` | 硬判 `rect.height >= sc.height - 2.0`（`980pt`），忽略了刘海屏全屏模式顶部 `32pt` 黑边栏（`982 - 32 = 950pt`），致全屏出声策略与免 `activate()` 失效 | **纳入修复**（`R08 / AC07`） |
| **P1** | **P1-5**：非置顶模式切 Space 滞留旧桌面（`x=4595`）、`:8791` E2E 污染正式 `UserDefaults`，且状态栏缺一键找回入口 | `PetPanelController.swift:195-197, 362, 920`、`PetAppDelegate.swift:278`、`StatusBarController.swift:497-573` | `.moveToActiveSpace` 对不激活的 `.accessory` 面板无效致切 Space 后滞留；`:8791` 共用正式 `UserDefaults` 把 `alwaysOnTop` 写为 `0`；状态栏无位置重置项 | **纳入修复**（`R08 / AC07`） |
| **P1** | **P1-6**：多段长语音（`turn_done` 后 `> 12s`）未同步 `audio_playing` 忙态，存在 `L3` 误传图/插嘴与 `P1` 抢话盲区 | `index.html:7733-7756`、`BackendSupervisor.swift:864-874, 1045-1082`、`realtime_hub.py:557, 582` | 前端从未上报 `audio_playing: true/false`，`turn_done` 结束 `12s` 后仍在播报第 `2~5` 段语音时本地与服务端均误判空闲 | **纳入修复**（`R09 / AC08`） |
| **P1** | **P1-7**：首屏 `<script type="module">` 加载前约 `50~200ms` 闪现暗色 Studio 顶栏/背景残框 | `index.html:8-11, 38-41, 1029-1031` | `html.pet-mode` 挂载过晚，外加 `.stage-loading` 裸文字悬浮桌面无轻量胶囊衬底或未精简 | **纳入修复**（`R03 / AC02`） |
| **P2** | **P2-1**：`ScreenPerceptionEngine.cachedOCRResult` 缓存未脱敏原文且切 `L0`/`stop()` 未清零内存 | `ScreenPerceptionEngine.swift:915, 1110-1119, 1165-1172, 1261-1264` | 先存原始 `recognized` 入 `cachedOCRResult`、后在出口脱敏，且切 `L0` 闭眼后旧 OCR 仍驻留堆内存 | **纳入修复**（`R09 / AC08`） |
| **P2** | **P2-2**：后端慢启动或短暂重启后 `WKWebView` 停留在初始失败空白页无自动重连 | `PetAppDelegate.swift:508-511, 560-564` | `onHealthChanged` 仅刷新菜单栏徽标，未在 Studio 由离线转在线且 `!bridge.isPetReady` 时触发 `reload()` | **纳入修复**（`R09 / AC08`） |
| **P2** | **P2-3**：`NSEvent` 全局监听与 `NSOpenPanel.begin` 的 `MainActor.assumeIsolated` 缺显式主线程守卫 | `AlphaHitMaskTracker.swift:351`、`PetWebBridge.swift:198` | AppKit 正常在主线程回调，但在极端系统回调上下文加 `Thread.isMainThread` 分支可彻底杜绝 Swift 6.3 隔离陷阱 | **纳入修复**（`R09 / AC08`） |
| **P2** | **P2-4**：`PetWebBridge` 的 `openFullStudio` JS->Swift 分支前端未主动调用 | `PetWebBridge.swift:247-250` | 用户已通过原生右键菜单与状态栏双入口打开工作台，属预留协议钩子，无体验缺陷 | **延后观察**（保持兼容） |
| **P2** | **P2-5**：静息态 `4Hz`（`250ms`）CPU 三角形栅格化节流常数 | `index.html:7029`、`suite_task10_pet_bridge.py:945` | 零 GPU 回读 CPU 开销 `< 0.15%` 且 FNV-1a 跳过无变化 IPC，同时受 `suite_task10:945` 正则锁保护 | **延后观察**（严守硬锁） |

---

## 三、核心组件职责、单窗子舞台坐标流与接口设计（R03–R09 / AC02–AC08）

### 3.1 单窗子舞台（方案 A）几何、坐标与事件路由架构图（默认设计值）

```mermaid
flowchart TD
    subgraph ScreenSpace["macOS 多显示器空间 (AppKit 左下原点: screen.frame vs screen.visibleFrame)"]
        PANEL["PetPanel (NSPanel: borderless, isOpaque=false, hasShadow=false, panelW=max(charW,364), panelH=max(charH+headroom,460))"]
        WEB["PetWebView (WKWebView: _setDrawsBackground=false, isOpaque=false, underPageBackgroundColor=.clear)"]
        STAGE["#stage-area 子视口 (stageRect: charW x charH, 2:3 独立缩放 160x240..840x1260, stageOffsetX 边缘滑移)"]
        BUBBLE["#petBubbleCard / #petL2ConfirmBar (恒定 320~340px 宽: 默认浮于帽尖上方, 近屏幕顶边自动肩旁侧挂避脸)"]
        INPUT["#petMiniInputBar (恒定 340px 宽, 单一 #petMiniTextarea: 居人物脚边, --pet-safe-bottom 贴底防裁切)"]
        HANDLES["ResizeHandlesOverlayView (原生 8 手柄边框: 100% 紧贴 characterStageFrame, 离开手柄自动复位 NSCursor.arrow)"]
    end

    subgraph HitAndClamp["Swift 6.3 @MainActor 命中穿透与物理底边 0pt 钳位引擎"]
        MASK["AlphaHitMaskTracker: uiRects 优先 -> stageRect 内 96x144 (1.67pt/格) O(1) 查表 -> 其余扩展区 100% ignoresMouseEvents=true"]
        CLAMP["PetPanelGeometry: 基于 characterScreenRect 钳位 (靴底直达 screen.frame.minY=0pt, 左右 >=60% 躯干防丢, 帽尖 <=visibleFrame.maxY)"]
        SNAP["TransparencyProbe: WKWebView.takeSnapshot 免 TCC 内存四角 alpha==0 & 中心 alpha>0.9 实证"]
    end

    PANEL --> WEB
    WEB --> STAGE
    WEB --> BUBBLE
    WEB --> INPUT
    PANEL --> HANDLES
    STAGE -->|"alphaMaskUpdate (96x144 + stageRect + characterBounds + uiRects)"| MASK
    MASK -->|"ignoresMouseEvents & 单击/拖拽/右键/手柄分流"| PANEL
    CLAMP -->|"panel.frame + stageOffsetX + --pet-safe-bottom + bubblePlacement"| WEB
    WEB --> SNAP
```

### 3.2 关键 Swift 数据结构与几何接口契约（`PetContracts.swift`、`PetPanelController.swift`、`AlphaHitMaskTracker.swift`）

以下为核心纯函数与类型契约原型（`已核实`可在 `MacOSX26.5.sdk` 下零第三方依赖通过 `swiftc -parse`）：

```swift
import AppKit
import CoreGraphics
import Foundation
import WebKit

public struct NormalizedStageRect: Codable, Equatable, Sendable {
    public let x: Double
    public let y: Double
    public let w: Double
    public let h: Double

    public static let fullViewport = NormalizedStageRect(x: 0.0, y: 0.0, w: 1.0, h: 1.0)

    public init(x: Double, y: Double, w: Double, h: Double) {
        self.x = x
        self.y = y
        self.w = w
        self.h = h
    }
}

public struct NormalizedCharacterBounds: Codable, Equatable, Sendable {
    public let minX: Double
    public let minY: Double
    public let maxX: Double
    public let maxY: Double

    /// Default full-body standing bounds inside the 2:3 stage (`maxY = 0.95` reflects the 5% bottom margin).
    public static let defaultFullBody = NormalizedCharacterBounds(
        minX: 0.22,
        minY: 0.06,
        maxX: 0.78,
        maxY: 0.95
    )

    public init(minX: Double, minY: Double, maxX: Double, maxY: Double) {
        self.minX = minX
        self.minY = minY
        self.maxX = maxX
        self.maxY = maxY
    }
}

public enum BubblePlacementMode: String, Codable, Equatable, Sendable {
    case aboveHat = "above"
    case sideLeft = "side_left"
    case sideRight = "side_right"
}

public struct PetViewportLayout: Equatable, Sendable {
    public let panelFrame: CGRect
    public let characterSize: CGSize
    /// Stage frame in AppKit panel-local bottom-left coordinates (`pt`).
    public let stageFrameInPanel: CGRect
    /// Normalized top-left `[0, 1]^2` stage rect matching Web viewport coordinates.
    public let normalizedStageRect: NormalizedStageRect
    public let safeBottomInsetPt: CGFloat
    public let bubblePlacement: BubblePlacementMode
}

@MainActor
public enum PetWebViewTransparency {
    public static func configure(_ webView: WKWebView) {
        let privateSel = Selector(("_setDrawsBackground:"))
        let legacySel = Selector(("setDrawsBackground:"))
        if webView.responds(to: privateSel) || webView.responds(to: legacySel) {
            webView.setValue(false, forKey: "drawsBackground")
        }
        webView.underPageBackgroundColor = .clear
        webView.allowsMagnification = false
    }
}
```

1. **容器包络与子舞台布局解耦规则（默认设计值，`R05, R06 / AC04, AC05`）**：
   - **人物独立尺寸 `characterSize`**：维持 `2:3` 纵横比，最小 **`160×240` pt**（较旧版 `220×330` 进一步允许缩至轻巧角落挂件尺寸）、默认 **`420×630` pt**、最大 **`840×1260` pt**（当所在屏幕 `maxScreenH = screen.visibleFrame.maxY - screen.frame.minY` 小于 `1260pt` 时，如本机 `1512×982` 下 `maxScreenH = 949pt`，按人物可见高度自适应封顶，防止帽尖顶破菜单栏）。
   - **面板承载包络 `panelSize`**：
     - 顶部气泡预留净空 `topHeadroomPt`：当 `charH < 420pt` 时动态补足顶部透明头顶空间（如 `topHeadroomPt = max(136pt, 460pt - charH)`；当 `charH >= 420pt` 时留 `110pt` 头顶空间并受 `maxScreenH` 封顶），使 `panelH = min(maxScreenH, max(charH + topHeadroomPt, 460pt))`；
     - 水平包络宽度：平时 `minOverlayW = 364pt`（容纳 `340px` 输入框 + 左右各 `12px` 阴影呼吸余量）；当气泡自动切换至**肩旁侧挂模式**（人物贴近屏幕顶部菜单栏导致上方净空 `< 118pt`）时，横向包络按需扩展至 `max(charW + 336pt, 520pt)`（并在侧边为您保留 `320px` 侧挂气泡列），其余时间维持紧凑 `max(charW, 364pt)`，且所有透明空白区 `100%` 鼠标穿透！
   - **持久化向后兼容**：`UserDefaults` 新增持久化 `character.w`/`character.h` 与真实脚底屏幕锚点 `foot.x`/`foot.y`（若首次升级仅存在旧 `frame.{x,y,w,h}`，自动平滑迁移还原人物尺寸与脚底位置，零跳变）。

2. **`AlphaHitMaskTracker` 子舞台 `96×144` 高精度映射与手势/光标状态机（`R05 / AC04`）**：
   - 评估顺序（AppKit 左下转 Web 左上：`nx = (mouse.x - panelFrame.minX) / panelFrame.width`，`ny = 1.0 - (mouse.y - panelFrame.minY) / panelFrame.height`）：
     1. 若 `isDraggingPanel || isResizingPanel` -> 锁定 `shouldIgnoreMouse = false`；
     2. 若点在 `panelFrame` 之外 -> `.outside`（`shouldIgnoreMouse = true`）；
     3. 若 `isResizeModeActive` -> **仅在 `characterStageScreenFrame`（即面板内 `stageFrameInPanel` 转屏幕坐标）边缘 `10pt` 手柄环内** 判定 `.resizeHandle(handle)`（绝不在外圈空白容器边缘误触手柄！）；
     4. 遍历 `snap.uiRects`（`#petBubbleCard`、`#petL2ConfirmBar`、`#petMiniInputBar`，外扩 `4pt` 容差） -> 命中返回 `.uiOverlay(id)`（`shouldIgnoreMouse = false`）；
     5. 校验是否落在 `snap.stageRect`（缺省 `{0,0,1,1}`）内：若不在 `stageRect` 内，**无需查表直接 `O(1)` 返回 `.transparent`（`shouldIgnoreMouse = true`，100% 穿透）**；若在 `stageRect` 内，归一化为子舞台局部坐标 `sx = (nx - sr.x) / sr.w`、`sy = (ny - sr.y) / sr.h`，映射至 `gx = Int(sx * 96)`、`gy = Int(sy * 144)` 查 `1,728` 字节位图！
   - **光标状态机闭环**：在 `PetPanelController` 维护 `private var hasCustomResizeCursor: Bool = false`——当 `isResizeModeActive` 且命中 `.resizeHandle(h)` 时设 `h.cursor.set(); hasCustomResizeCursor = true`；一旦 `mouseMoved` 离开手柄区域或调用 `setResizeMode(false)` / `shutdown()`，若 `hasCustomResizeCursor == true` 立即执行 `NSCursor.arrow.set(); hasCustomResizeCursor = false`。

3. **前端 `?mode=pet` 固定尺寸避脸 UI、错误气泡收口与长语音 `audio_playing` 同步（`R05, R06, R07, R09 / AC04, AC05, AC06, AC08`）**：
   - `index.html` 与 `style.css`（保持 `23` 项 `#pet*` 静态 ID、`48 + 23` 钩子与 `0` 危险 DOM 词面不变）：
     - `html.pet-mode #stage-area` 设为 `position: fixed !important; left: var(--pet-stage-left, 0px) !important; bottom: var(--pet-stage-bottom, 0px) !important; width: var(--pet-char-w, 100vw) !important; height: var(--pet-char-h, 100vh) !important; overflow: visible !important;`；
     - `#petOverlayRoot` 设为 `position: fixed; inset: 0; pointer-events: none; z-index: 30;`；
     - `.pet-top-stack` 根据 `data-bubble-placement="above|side_left|side_right"` 动态切换定位：
       - `above`（默认）：水平锚定于人物中心 `var(--pet-char-center-x, 50%)`，底部紧靠人物帽尖上方 `bottom: calc(var(--pet-hat-top-from-bottom, calc(100vh - 10px)) + 8px)`（若超出视口顶边 `8px` 则自动切 `side_left` / `side_right`）；
       - `side_left` / `side_right`（近顶边避脸）：置于人物左肩外侧或右肩外侧，`top: max(10px, var(--pet-hat-top-px, 12px))`，宽度恒定 `320px`，与人物面部水平错开零遮挡；
     - `#petBubbleCard`、`#petL2ConfirmBar` 固定 `width: min(336px, calc(100vw - 16px))`，`#petBubbleText` 增加 `max-height: 148px; overflow-y: auto; overscroll-behavior: contain;`；
     - `#petMiniInputBar` 固定 `width: min(340px, calc(100vw - 16px))`，水平居中对齐人物中心并钳位在 `[8px, 100vw - 8px]` 内，垂直定位 `bottom: var(--pet-safe-bottom, 10px)`；
     - `pet-mode` 错误气泡转发函数 `notifyPetTransientNotice(text, tagLabel)`：在 `isPetMode` 下拦截 `stageBrowserImageFile`、`submitToolConfirmationUI`、手动换装异常与原生 `regionCaptureFailed` 事件，在当前无正式语音播报时调用 `showPetBubbleSpokenText({ zh: text, tagLabel, autoFadeMs: 4200, isProactive: false })`；
     - 长语音 `audio_playing` 同步：在 `index.html` 以轻量 `250ms`/事件驱动监听 `Boolean(isPetMode || dialogueController)` 下的 `audioBus.isSpeaking()` 边沿跳变（说话开始发 `audio_playing: true` 并每 `12s` 续期一次心跳，停止或 `interrupt` 时立发 `audio_playing: false`），同时调用 `postPetBridgeMessage({ type: 'activityStateChanged', audioPlaying, userTyping })`，**绝不改动 `js/dialogue-controller.js` 构造函数默认行为**，确保 `233` 项旧单测 `100%` 零额外请求：

```js
function computePetBubblePlacement({
  viewportW = 364,
  viewportH = 560,
  stageLeft = 0,
  stageBottom = 0,
  charW = 220,
  charH = 330,
  hatMinYNorm = 0.06,
  topStackHeight = 96,
  preferLeftOnFlip = true,
} = {}) {
  const stageTopPx = viewportH - (stageBottom + charH);
  const hatScreenTopPx = stageTopPx + charH * hatMinYNorm;
  const availableAbovePx = hatScreenTopPx - 10;
  if (availableAbovePx >= topStackHeight) {
    return 'above';
  }
  const spaceLeft = stageLeft;
  const spaceRight = viewportW - (stageLeft + charW);
  if (spaceLeft >= 324 || (preferLeftOnFlip && spaceLeft >= spaceRight)) {
    return 'side_left';
  }
  return 'side_right';
}
```

### 3.3 刘海屏全屏判定、多 Space 防丢、`UserDefaults` 隔离与 P2 卫生加固（`R08, R09 / AC07, AC08`）

1. **刘海屏 MacBook 原生全屏识别修复（`PetPanelController.swift` & `ScreenPerceptionEngine.swift`）**：
   - 对每块 `NSScreen` 计算 `topMenuOrNotchInset = max(screen.safeAreaInsets.top, screen.frame.maxY - screen.visibleFrame.maxY)`（本机 `1512×982` 下 `topMenuOrNotchInset = 33.0pt`，普通无刘海屏菜单栏约 `24~25pt`）与底部 Dock 高度 `bottomDockInset = max(0, screen.visibleFrame.minY - screen.frame.minY)`（本机 `84.0pt`）。
   - 判定窗口 `rect`（Quartz 全局左上原点）处于全屏态的充要几何条件：
     - `abs(rect.minX - quartzScreen.minX) <= 2.0 && rect.width >= quartzScreen.width - 2.0`；
     - 窗口底边直抵屏幕物理底边：`abs(rect.maxY - quartzScreen.maxY) <= 2.0`（当 `bottomDockInset > 4.0` 时，这一条直接将所有高度 `865pt` 的桌面最大化窗口 `100%` 排除，因为桌面窗口底边停在 `982 - 84 = 898`！）；
     - 窗口顶边位于屏幕顶边或刘海栏正下方：`rect.minY >= quartzScreen.minY - 2.0 && rect.minY <= quartzScreen.minY + topMenuOrNotchInset + 4.0`（当 Dock 自动隐藏 `bottomDockInset == 0` 时，进一步要求 `rect.minY <= quartzScreen.minY + 2.0` 或存在全屏 Space 特征窗口，避免将自动隐藏 Dock 下的普通拉满窗误判为独占全屏 Space）。
2. **非置顶跨 Space 防滞留与端口级 `UserDefaults` 隔离**：
   - `PetPanel.applyAlwaysOnTop(false)` 统一设 `self.level = .normal`、`self.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]`：在任何桌面 Space 下惠惠均跟随在桌面底层，可被浏览器/IDE 普通窗口自然遮挡，但三指滑切桌面 Space 时绝不会被甩在旧 Space 虚拟坐标 `x = 4595`；
   - `PetRuntimeConfig` 解析 `env["MEGUMIN_USER_DEFAULTS_SUITE"]`：若非空则使用该 suite；否则当 `studioPort != PetConstants.defaultStudioPort`（`8790`）时，默认返回 `"com.megumin.desktop-pet.port.\(studioPort)"`，仅在正式端口 `8790` 使用 `UserDefaults.standard`，从根源上保证 `:8791` E2E 零污染用户正式偏好；
   - `StatusBarController.buildStatusMenu()` 在「框选区域截图提问」下方新增 `重置位置与默认大小`（`MenuItemID.statusResetPositionAndSize` -> `.resetPositionAndSize`），点击后将人物恢复为 `420×630` 并停靠主屏右下角舒适默认位（`x: visibleFrame.maxX - 460, footY: visibleFrame.minY + 24`），并持久化。
3. **`ScreenPerceptionEngine` OCR 缓存即时脱敏与慢启动 WebView 自愈**：
   - `ScreenPerceptionEngine.swift:1261` 识别出 `recognized` 后立即构造 `let sanitized = OCRResult(text: SecretRedactor.redact(recognized.text), charCount: recognized.charCount, charDensity: recognized.charDensity)`，仅将 `sanitized` 写入 `cachedOCRResult`；在 `setScreenMode(.L0)`、`notifyScreenSleepOrLock()`、`stop()` 中统一调用 `clearTransientFrameCache()` 将 `cachedOCRResult = nil; lastLumaGrid = nil`；
   - `PetAppDelegate` 记录 `wasStudioOnline: Bool`：当 `onHealthChanged` 报告 `status.studio.isOnline == true` 且此前为离线、同时 `bridge?.isPetReady == false` 时，在 `@MainActor` 自动执行 `panelController?.reload()`。

---

## 四、实施文件变更边界、异常恢复与四级应急回滚设计（R01, R02, R10, R11, R12 / AC01, AC09, AC10, AC11）

### 4.1 实施期文件读写矩阵（严格零触碰 `100` 只读锚点）

| 目录域 | 相对路径 | 计划动作 | 关联阶段 / 规则 / AC |
|---|---|---|---|
| `doc/task11/` | `spec.md`, `design.md`, `tasks.md`, `checklist.md` | **本轮新增（共 4 文件）** | `T11-00` / `R01, R12` / `AC00` |
| `Megumin_Live2D_Studio/data/backups/task11_baseline/` | `index.html.bak`, `style.css.bak`, `pet__*.swift.bak`, `manifest.sha256.json` | 实施期 `T11-01` 新建（`0o444`，零 `.py` 后缀） | `T11-01` / `R02` / `AC01` |
| `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/` | `PetContracts.swift`, `PetPanelController.swift`, `AlphaHitMaskTracker.swift`, `PetWebBridge.swift`, `PetAppDelegate.swift`, `StatusBarController.swift`, `ScreenPerceptionEngine.swift` | 实施期 `T11-01, T11-02, T11-03, T11-04, T11-05` 修改（其余 `6` 份 `.swift` 保持不变） | `T11-01, T11-02, T11-03, T11-04, T11-05` / `R03–R09` / `AC02–AC08` |
| `Megumin_Live2D_Studio/` | `index.html`, `style.css` | 实施期 `T11-02, T11-03, T11-05` 备份后最小修改（`js/*.js` `8` 模块与后端全部 `.py` **零字节改动**） | `T11-02, T11-03, T11-05` / `R02, R03, R05–R07, R09` / `AC01, AC02, AC04–AC06, AC08` |
| `Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/` | `PanelAndAlphaHitTests.swift`, `MenuStatusBarAndRegionCaptureTests.swift`, `PerceptionProactiveAndHabitTests.swift` | 实施期 `T11-06` 增补 Task 11 专项断言与新用例 | `T11-06` / `R10` / `AC09` |
| `Megumin_Live2D_Studio/tests/` | `suite_task11_pet_ux.py` | 实施期 `T11-06` 新建（`suite_*.py` + `importlib.import_module`） | `T11-06` / `R02, R10` / `AC01, AC09` |
| `README.md`, `doc/project-config.md`, `doc/handoffs/` | 根目录与全局入口/交接 | 规划期**只读不动**；仅在实施收尾阶段 `T11-07` 真机验收与回滚演练闭环后按授权同步更新/追加 | `T11-07` / `R11, R12` / `AC10, AC11` |

### 4.2 异常恢复与四级应急回滚状态机（`R11, R12 / AC10, AC11`）

```mermaid
stateDiagram-v2
    [*] --> NormalRunning: MeguminDesktopPet.app 正常运行
    NormalRunning --> L1_HotEyeClose: 第一级 0s 热关停 (切 L0 闭眼, 停看屏并清空 OCR/帧差缓存)
    L1_HotEyeClose --> L2_ResetOrQuit: 第二级 窗体自愈/退回浏览器 (状态栏一键重置位置大小, 或安全退出桌宠零伤 :8790/:18761)
    L2_ResetOrQuit --> L3_SourceRestore: 第三级 源码回滚 (从 task11_baseline/ 0o444 .bak 还原 index.html, style.css 与 Swift 源码并重编 .app)
    L3_SourceRestore --> L4_DatabaseVerify: 第四级 数据库防线 (核验或从 pre_task10.bak 还原正式三库 4/7/4 表完整性)
```

- **第一级（`L1` · 0 秒看屏热关停与缓存清空）**：菜单栏切 `L0 · 闭眼` 或 `POST /api/sync/state {"screen_mode":"L0"}`，即刻停止捕屏/OCR 并清零 `cachedOCRResult`；
- **第二级（`L2` · 窗体位置一键自愈或安全卸载退回纯 Web 工作台）**：若多屏拔插或误拖导致位置不适，点击顶部状态栏「重置位置与默认大小」瞬时归位；或退出 `MeguminDesktopPet.app`（`BackendSupervisor` 绝不向 `.externalPreExisting` 的 `:8790` PID `25114` / `:18761` PID `42204` 发任何信号）；
- **第三级（`L3` · `task11_baseline/` 字节级源码还原）**：一键校验 `task11_baseline/manifest.sha256.json` 并将 `index.html`、`style.css` 及 `Megumin_Desktop_Pet/` 备份源码恢复至 Task 10 收口态，重跑 `build_app.sh` 即可 `100%` 复原；
- **第四级（`L4` · 正式三库只读核验与历史热备兜底）**：Task 11 全程零改后端与数据库 Schema，若出现任何意外可通过 `pre_task10.bak` 热备在离线态执行一致性还原并校验 `PRAGMA integrity_check == ok`。
