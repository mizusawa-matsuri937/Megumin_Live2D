# 2026-12-16 · Task 11 惠惠 macOS 原生悬浮桌宠真透明去白框、物理底边 0pt 贴底、单窗子舞台独立缩放与恒定尺寸避脸对话框专项加固实施交接

- 当前范围、阶段与完成项：
  - **总体进度（`T11-00..T11-07` `8/8`、`AC00..AC11` `12/12` 全部通过；零越界、零假绿、零未授权提交）**：
    1. **实施前只读备份与端口级 `UserDefaults` 隔离（`T11-01`）**：
       - 建立 `Megumin_Live2D_Studio/data/backups/task11_baseline/`（`12` 份待改源码/单测原件 `0o444` `.bak` + `manifest.sha256.json`，零 `.py` 后缀，未触碰 `task9_baseline/`、`task10_baseline/` 与 `.env`）。
       - `PetRuntimeConfig.userDefaultsSuiteName` / `makeUserDefaults()` 支持 `MEGUMIN_USER_DEFAULTS_SUITE` 并在 `studioPort != 8790` 时自动切至 `com.megumin.desktop-pet.port.<port>`，从根源阻断 `:8791` 测试污染正式用户偏好。
    2. **根治人物外围白色矩形框与首屏暗框闪烁（`T11-02`，`R03 / AC02`）**：
       - `PetPanelController.configureTransparentWebView(_:)` 修正为同时检测私有 `_setDrawsBackground:` 与 `setDrawsBackground:` 后调用 `setValue(false, forKey: "drawsBackground")`，配合 `PetWebView` 显式重写 `isOpaque = false`、容器与 `ResizeHandlesOverlayView` 清透图层（`layer.isOpaque = false`）及 `PetWebBridge` `didCommit`/`didFinish` 幂等重申。
       - `index.html` `<head>` 样式表前同步内联挂载 `html.pet-mode` + `style.css` `:root.pet-mode { color-scheme: dark; background: transparent !important; }` 根除首屏暗色工作台残框闪烁。
       - 新增免录屏 TCC 的内存 RGBA 探针 `PetTransparencyProbe`（`WKWebView.takeSnapshot(with:)`，支持 `MEGUMIN_PET_TRANSPARENCY_PROBE_PATH` 仅输出 20 字段纯 JSON 指标，零图片落盘）。
    3. **单窗子舞台方案 A 独立缩放、高精度掩码与光标闭环（`T11-03`，`R05 / AC04`）**：
       - 在单一透明 `PetPanel` + 单一 `PetWebView` 内解耦人物尺寸 `characterSize`（`[160×240, 840×1260]` pt，默认 `420×630` pt）与外层承载包络（`>= 364×460` pt，顶栈净空 `>= 220pt`，近顶边侧挂时自动扩展侧列 `>= 324pt`），`⌥ + 滚轮`、触控板 `magnify`、`8` 手柄拖拽统一锚定人物脚底屏幕中心点零漂移，并持久化 `character.{w,h}` + `foot.{x,y}`（平滑迁移旧 `frame.*`）。
       - 前端 `html.pet-mode #stage-area` 由 `--pet-char-w`/`--pet-char-h`/`--pet-stage-left`/`--pet-stage-bottom` 驱动（`overflow: visible`），零改 `js/live2d-stage.js` 触发 `stage.app?.resize?.()` + `stage.setCameraMode('full', { immediate: true })`；`alphaMaskUpdate` 扩展可选 `stageRect` 与 `characterBounds`（无参默认调用 `100%` 兼容旧单测）。
       - `AlphaHitMaskTracker` 将 `96×144` 掩码 `100%` 聚焦映射至 `stageRect`（缩至 `160×240` 时达 `1.67pt/格`，`stageRect` 与 `uiRects` 外部 `O(1)` 穿透）；`ResizeHandlesOverlayView` 与 `8` 手柄环紧贴 `stageFrameInPanel`、隐藏 `pet-mode` 冗余 `#petResizeFrameHint` 描边（保留 DOM ID）、移出手柄/关闭模式立调 `NSCursor.arrow.set()`。
    4. **基于 `characterBounds` 的 `0pt` 物理底边贴底与 P1 多屏/Space/菜单修复（`T11-04`，`R04, R08 / AC03, AC07`）**：
       - 解除 `84pt` Dock 禁区与画布 `5%` 脚底透明留白叠加空气垫：允许真实靴底 `characterScreenRect.minY` 直达 `screen.frame.minY`（`0.0pt`）、帽尖 `<= visibleFrame.maxY`、四向保留 `>= 60%` 躯干防丢，且 `panel.width > charWidth` 贴靠左右屏边时自动滑移 `stageOffsetX ∈ [0, panelW - charW]` 保全 `340px` 卡片不出屏。
       - 修复 `PetPanelController` 与 `ScreenPerceptionEngine` 对本机 `32pt` 刘海屏原生全屏窗口（`950pt` 高）的识别；`applyAlwaysOnTop(false)` 改 `level = .normal` + `[.canJoinAllSpaces, .stationary, .ignoresCycle]` 消除跨 Space 滞留；顶部 `NSStatusItem` 新增「重置位置与默认大小」（右键菜单严格保持 `8` 项不变）。
    5. **恒定尺寸避脸对话框、错误转气泡、长语音忙态与 P2 加固（`T11-05`，`R06, R07, R09 / AC05, AC06, AC08`）**：
       - `#petMiniInputBar` 恒定 `340px`（`12.5px` 字号、单行不折行按钮、`--pet-safe-bottom` 贴底自动上抬、唯一 `#petMiniTextarea` + IME `keyCode === 229` 守卫）；`#petBubbleCard`/`#petL2ConfirmBar` 恒定 `336px`/`320px`（`#petBubbleText` `max-height: 148px; overflow-y: auto`），默认浮于帽尖上方、近顶边自动切换左/右肩外侧侧挂（经独立审计闭环双端 P1 缺陷：Swift 抬升 `aboveHatBubbleMinHeadroomPt = 220pt` 保证 `hatTopPx >= 230pt`，前端仅在真实侧边净空 `>= 324px` 时侧翻，彻底杜绝 `420×630` / `220×330` 双卡重叠面部）。
       - `pet-mode` 错误（选图/贴图校验、`/api/attachments/stage` 失败、L2 审批失败、换装异常及原生 `regionCaptureFailed`）统一通过 `notifyPetTransientNotice` 弹 `4~4.5s` 纯 `textContent` 非主动气泡（`isProactive: false`，零污染 `activeProactiveId` 与对话历史，不覆盖正在播报的正式字幕）。
       - `index.html` 跟踪 `audioBus.isSpeaking()` 边沿与 `4000ms` 心跳（`< 6s` `CLIENT_AUDIO_PLAYING_WINDOW_S`）同步 `audio_playing` 至 `/api/sync/activity` 与 `meguminPet`（`activityStateChanged` -> `BackendSupervisor.postActivity`），零改动 `js/dialogue-controller.js`；`ScreenPerceptionEngine` `cachedOCRResult` 写入前即 `SecretRedactor.redact` 并在 `L0`/锁屏/`stop()` 清零；`PetAppDelegate` 离线转在线且 `!isPetReady` 自动 `reload()`；`MainActor.assumeIsolated` 增补 `Thread.isMainThread` 守卫。

- 实际修改与新增文件清单：
  - **Swift 原生源码（精确 `7` 份）**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/{PetContracts,PetPanelController,AlphaHitMaskTracker,PetWebBridge,PetAppDelegate,StatusBarController,ScreenPerceptionEngine}.swift`（其余 `6` 份 `.swift` 零改动）。
  - **Swift 单测（精确 `3` 份）**：`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/{PanelAndAlphaHitTests,MenuStatusBarAndRegionCaptureTests,PerceptionProactiveAndHabitTests}.swift`。
  - **Studio 前端与测试（精确 `2` 修改 + `1` 新增）**：`Megumin_Live2D_Studio/{index.html,style.css}`、新增 `Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`（全部 `8` 份 `js/*.js`、全部后端 `.py`、全部 `14` 份 `tests/test_*.py` 及 `113` 只读锚点零字节改动）。
  - **构建与只读基线**：重编签名 `Megumin_Desktop_Pet/build/MeguminDesktopPet.app`（`2,754,816B` `arm64` ad-hoc，`Identifier=com.megumin.desktop-pet`，SHA-256 `5abdf0ff98a8354f678acd8a22cc64bc398a304ebf19b5bc456f51780e6dcd57`）；新建 `Megumin_Live2D_Studio/data/backups/task11_baseline/`（`12` 份 `0o444` `.bak` + `manifest.sha256.json`）。
  - **文档归档**：`doc/task11/{tasks,checklist}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/2026-12-16-task11-implemented.md`、`doc/handoffs/README.md`（仅末尾追加 `1` 行）；`doc/task10/checklist.md` 保持只读锚点零改动；`git rev-list --count 1fcb5d8..HEAD == 0`。

- 验收与实证账单（L0–L4）：
  - **L0（七道规划与锚点门禁）**：`T11_00_AC00_PLAN_GATE_OK`（`phase=implementation`, `readonly_anchors=113`, `handoff_rows=22`, `backups=12`, `git_new_commits=0`）+ 历史 `T10`–`T4` 全绿输出 `ALL_7_PLAN_GATES_OK`（`rc=0`）。
  - **L1（打包签名与静态锁）**：`build_app.sh` `BUILD_APP_OK`（`8.83s`，`0` warnings）；`8/8` 裸 `jsc -m` 通过；`48` 可枚举 + `23` 不可枚举钩子、`23` `#pet*` 静态 ID、`83 : 250` 字面量、右键 `8` 项、`0` 危险 DOM/eval 词面、`realtime_hub.py` `775` 行全部完好。
  - **L2（离线全量回归 `661/661 OK`，`0` 失败、`0` 跳过）**：
    - `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`：**`85/85 OK`**（`3.33s`，零条件跳过）。
    - Python `3.12.14`：`test_*.py` **`233/233 OK`** + `suite_task*.py` **`55/55 OK`**（`suite_task9` `39` + `suite_task10` `10` + `suite_task11` `6`，`-W error::ResourceWarning` 干净）。
    - Python `3.14.6`：`test_*.py` **`233/233 OK`** + `suite_task*.py` **`55/55 OK`**（`39+10+6`）。
  - **L3（宿主机 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机 E2E 与 Task 10 `AC14` 联测）**：
    - 默认 `420×630` 与最小 `160×240` 两档实机 `takeSnapshot` 探针均输出：`drawsBackground=false`、`webViewIsOpaque=false`、`panelIsOpaque=false`、`panelHasShadow=false`、`contentLayerIsOpaque=false`、`underPageClear=true`、六处透明采样点全部 `r=0,g=0,b=0,a=0`、`whiteCornerPixels=0`、`centerAlpha=1.0`。
    - 最小 `160×240` 贴底实机实测：`screenFrame=(0,0,1512,982)` 下 `characterScreenRect.y == 0.0pt`、`panelFrame=(0, -10.008, 364, 460)`、`stageRect.x == 0`；WindowServer `screencapture -x -l 13585`（`layer=25`, `onscreen=true`, `728×920`, `97,201B`, `rc=0`）实测四角 `r=g=b=a=0`（验毕即删，零截图落盘）。
    - 真实 Chrome `1440×900`（`48/23` 钩子、`0` 异常）与 `364×460`（`160×240` 人物）实测：`rootBg == rgba(0, 0, 0, 0)`、`#petResizeFrameHint` `display: none`、`#petMiniInputBar` 宽 `340px`（`bottomGap=22px`）、`#petBubbleCard` 宽 `336px`（`placement="above"`）、面部重叠面积 `0 px²`。
    - SSE `pet-main` + `pet-main-native`（`client_kind=studio`）零驱逐环；`SIGTERM` **`8.17ms` `rc=0`** / `SIGINT` **`18.51ms` `rc=0`** 零误杀外部服务；敏感路由 `4/4` `404`。
    - **Task 10 `AC14` 遗留 3 项诚实复核结果**：
      1. 上游 `gemini-4-hydrogen` 在线看图 + `POST /api/perception/screen_frame`：**通过**（`POST /api/chat` `HTTP 200`，`7490.8ms`，`fallback=false`，`tool_name=hydrogen_vision`，准确识别正红色测试图；`POST /api/perception/screen_frame` `HTTP 200`）。
      2. WindowServer 原生窗截屏 `screencapture -x -l 13585`：**通过**（`rc=0`，`97,201B`，四角透明 `alpha == 0`）。
      3. macOS EventKit 日历/提醒事项 TCC 真实授权读写：**宿主机 ad-hoc 签名下仍为 `not_determined`**（`:8791` 实测 `eventkit_status={"connected":true,"calendar_auth":"not_determined","reminders_auth":"not_determined"}`，平稳回退 `agent_todos` 无报错；逻辑 CRUD 已由 `EventKitBridgeTests` `7/7` 与 `suite_task10::test_ac08` 覆盖；待用户在本机系统设置完成交互授权）。
  - **L4（生产零扰动与四级回滚演练）**：
    - `:8791` 与 `/tmp/megumin_*` 及隔离 suite `com.megumin.desktop-pet.port.8791` 已清理干净（`post_8791_pids: []`）。
    - 生产 `:8790`（PID `25114`，已免重启热提供新版 `index.html` 与 `style.css`）与常驻 `:18761`（PID `42204`）全程零中断。
    - 正式三库测试前后 SHA-256 `100%` 一致：`memory.sqlite3` `a841806d1510617f21217a26bb42090cd3de8ecd5669ceff7ddbed612efae01a`（`4` 表）、`memory_ltm.sqlite3` `9213b6313e71b7af34e9b6ecb372405980917d5ded63f81aa1a967a15f2c0d84`（`7` 表）、`agent_state.sqlite3` `c1992eb0e89c09678098e2583ee422e5f03628242a02395be6206a7c8b66e0bd`（`4` 表）。
    - 正式 `~/Library/Preferences/com.megumin.desktop-pet.plist` 测试前后 SHA-256 `100%` 一致（`430ffaa448574b87351994a0c6ed80cb330ed781298915246bfe4d8850a3345f`）。
    - 四级应急回滚隔离演练 `4/4` 通过（`L1` `screen_mode=L0` `200`、`L2` 安全退出零误杀、`L3` `DRILL_T11_L3_BASELINE_RESTORE_OK 12`、`L4` `DRILL_T11_L4_DB_RESTORE_OK`）。

- 一键启动与下一步：
  - 直接启动最新原生桌宠壳（直连现役 `:8790` / `:18761`）：
    `cd /Users/aqua_night/codex_project/Megumin_Live2D && open Megumin_Desktop_Pet/build/MeguminDesktopPet.app`
  - 若此前宿主机正式 `UserDefaults` 留有旧非置顶状态，可在右键菜单勾选「始终置顶」或点击顶部状态栏「重置位置与默认大小」一键归位。
  - 全部工作区改动继续保留未提交（`git rev-list --count 1fcb5d8..HEAD == 0`），待独立架构师 Review 与用户明确授权后再执行 `git commit` / `git push`。
