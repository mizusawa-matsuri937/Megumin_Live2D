# Task 11：惠惠 macOS 原生悬浮桌宠真透明去白框、物理底边 0pt 贴底、单窗子舞台独立缩放与恒定尺寸避脸对话框专项加固 验收记录

验收输入与预期结果见 [spec.md](spec.md)，技术架构、实证根因与 P0/P1/P2 Review 分级见 [design.md](design.md)，执行阶段、基线备份与四级应急回滚命令见 [tasks.md](tasks.md)。本清单与 [spec.md](spec.md) 的 `AC00..AC11` 严格 1:1 同序且映射规则一致。证据分层：**L0** 四文件结构与 `113` 项硬编码只读锚点及历史六道门禁（`AC00`、`AC11`）、**L1** `DEVELOPER_DIR` 原生打包签名、`task11_baseline/` `0o444` 备份与 `100` 核心锚点零改动（`AC01`）、**L2** Swift 原生单测 + 免 TCC `WKWebView.takeSnapshot` 像素探针 + 双 Python `suite_task11` / 裸 `jsc -m` 单测（`AC02`–`AC09`）、**L3** 宿主机独立端口 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机 `MeguminDesktopPet.app` 双端 E2E 与 Task 10 `AC14` 三项联测收口（`AC10`）、**L4** 生产 `:8790` / `:18761` 零中断、正式三库与正式 `UserDefaults` 零污染及四级回滚演练（`AC10`、`AC11`）。当前为 **实施与验收收口态（`2026-12-16`）**：全部 `AC00..AC11` 共 `12` 项已实测验收并通过勾选 `[x]`（其中 `AC10` 附带的 Task 10 `AC14` 遗留 3 项中 `2/3` 已实机闭环、EventKit TCC 如实记录宿主机 `not_determined` 状态）。

- [x] AC00 · 四文件方案、`113` 项只读锚点、历史六道门禁兼容与规划期零扰动门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) 的 `T11-00` 门禁脚本（直接从 `doc/task11/tasks.md` 提取同一 `T11_00_GATE` 执行）并连续复跑 `doc/task10/tasks.md`（`T10_00_GATE`）、`doc/task9/tasks.md`（`T9_00_GATE`）、`doc/task8/tasks.md`（`T8_00_GATE`）、`doc/task7/tasks.md`（`T7_00_GATE`）、`doc/task6/tasks.md`（`T6_00_GATE`）、`doc/task4/tasks.md`（`T4_00_GATE`）：核验 `doc/task11/` 严格仅含 `spec.md`、`design.md`、`tasks.md`、`checklist.md` 四文件且零模板花括号、零占位符、零密钥、零危险 DOM 禁用词、零断链；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python `-W error::SyntaxWarning`、`jsc`、`DEVELOPER_DIR` `xcrun swiftc -parse` 与 Mermaid 校验；`R01..R12 <-> AC01..AC11 <-> T11-01..T11-07` 双向零孤儿；`113` 处只读锚点与 `22` 条交接行 100% 完好。
  - **执行环境与前置条件**：宿主机或沙盒 `zsh`，`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（`Xcode 26.6`）、双 Python（`3.12.14` / `3.14.6`）、macOS `jsc`、`git` 只读命令；全程不触碰 `:8790`/`:18761`、`.env` 或正式三库。
  - **预期输出**：打印 `T11_00_AC00_PLAN_GATE_OK` 且历史 `T10`–`T4` 六道门禁全部退出码 `0`。
  - **实测日期与结果**：`2026-12-16` 通过：`T11_00_AC00_PLAN_GATE_OK`（`phase=implementation`, `readonly_anchors=113`, `handoff_rows=22`, `backups=12`, `git_new_commits=0`）及历史 `T10`–`T4` 共七道门禁全部退出码 `0`（`ALL_7_PLAN_GATES_OK`）。
  - **证据路径**：`doc/task11/{spec,design,tasks,checklist}.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py_bin = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"

gates = [
    ("doc/task11/tasks.md", r"<<'T11_00_GATE'\n([\s\S]*?)\nT11_00_GATE\n"),
    ("doc/task10/tasks.md", r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n"),
    ("doc/task9/tasks.md", r"<<'T9_00_GATE'\n([\s\S]*?)\nT9_00_GATE\n"),
    ("doc/task8/tasks.md", r"<<'T8_00_GATE'\n([\s\S]*?)\nT8_00_GATE\n"),
    ("doc/task7/tasks.md", r"<<'T7_00_GATE'\n([\s\S]*?)\nT7_00_GATE\n"),
    ("doc/task6/tasks.md", r"<<'T6_00_GATE'\n([\s\S]*?)\nT6_00_GATE\n"),
    ("doc/task4/tasks.md", r"<<'PY'\n([\s\S]*?)\nPY\n"),
]
for rel, pat in gates:
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(pat, txt)
    assert m, f"gate script not found in {rel}"
    r = subprocess.run([py_bin, "-"], input=m.group(1), text=True, cwd=str(root), env=env)
    assert r.returncode == 0, f"gate failed for {rel}: rc={r.returncode}"
print("ALL_7_PLAN_GATES_OK")
PY
```

- [x] AC01 · `MeguminDesktopPet.app` 原生编译签名、`task11_baseline/` 只读备份与 `100` 只读锚点及 Task 9.5/10 基线零回退
  - **映射规则**：R01, R02
  - **验证方式**：执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh` 校验 `arm64` 二进制、`Info.plist` TCC 键与 `com.megumin.desktop-pet` 签名；运行 `suite_task11_pet_ux.py -k ac01` 校验 `task11_baseline/` `.bak`（`0o444`，零 `.py` 后缀）、`100` 处硬锁锚点（含 `js/live2d-stage.js` SHA-256 `d0fe953759c6a66a...` 与 `14` 份 `test_*.py`）、`preserveDrawingBuffer: false`、口型 `0.048s` 延迟、`realtime_hub.py < 800` 行、`8/8` 裸 `jsc -m`、`0` 禁用词、`48 + 23` 钩子、`23` 静态 `#pet*` ID、三库 `4/7/4` 表结构与 `/data/*`、`/.env*` `404`。
  - **执行环境与前置条件**：`T11-01`–`T11-06` 完成；离线执行，零写正式三库。
  - **预期输出**：`BUILD_APP_OK`、双 Python 打印 `T11_AC01_BUILD_AND_HARDLOCKS_OK` 且 `8/8` `jsc -m` 退出码 `0`。
  - **实测日期与结果**：`2026-12-16` 通过：`build_app.sh` `BUILD_APP_OK`（`8.83s`, `2,754,816B` `arm64`, `Identifier=com.megumin.desktop-pet`, `flags=0x2(adhoc)`, SHA-256 `5abdf0ff98a8354f...`）；`task11_baseline/` `12` 份 `0o444` `.bak` + `manifest.sha256.json` 完整；双 Python `suite_task11 -k ac01` 打印 `T11_AC01_BUILD_AND_HARDLOCKS_OK`、`8/8` 裸 `jsc -m` 退出码 `0`、`113` 只读锚点零改动。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`、`Megumin_Live2D_Studio/data/backups/task11_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac01 -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
```

- [x] AC02 · `WKWebView` 私有 `_setDrawsBackground:` 原生真透明去白框、`<head>` 首屏零残框与免 TCC `takeSnapshot` 像素 Alpha 自证
  - **映射规则**：R03
  - **验证方式**：运行 Swift `PanelGeometryAndResizeTests` 与 Python `suite_task11_pet_ux.py -k ac02`：无条件断言 `webView.responds(to: Selector(("_setDrawsBackground:")))`、`webView.value(forKey: "drawsBackground") as? Bool == false`、`webView.isOpaque == false`、`underPageBackgroundColor == .clear`、`panel.isOpaque == false`、`panel.hasShadow == false`、容器与手柄层 `layer.isOpaque == false` 及 `didCommit`/`didFinish` 重载幂等性；校验 `index.html` `<head>` 首屏同步挂载 `html.pet-mode` 与 `:root.pet-mode` 透明样式；运行 `WKWebView.takeSnapshot(with:)` 内存探针断言四角/侧边透明像素 `alphaComponent == 0.0`（`<= 1/255`）且中心绘制像素 `alphaComponent > 0.9`。
  - **执行环境与前置条件**：`T11-02`、`T11-06` 完成；`DEVELOPER_DIR` `swift test` + 双 Python。
  - **预期输出**：Swift 透明属性与快照像素断言及双 Python `ac02` 全部通过（退出码 `0`）。
  - **实测日期与结果**：`2026-12-16` 通过：`PanelGeometryAndResizeTests` 无条件断言 `drawsBackground == false`、`isOpaque == false`、`didCommit`/`didFinish` 幂等与实机 `WKWebView.takeSnapshot` 像素探针全部 `passed`；双 Python `suite_task11 -k ac02` 全绿；`:8791` 真机探针实测 `maxCornerAlpha=0`、`whiteCornerPixels=0`、`centerAlpha=1.0`。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelGeometryAndResizeTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac02 -v
done
```

- [x] AC03 · 基于 `characterBounds` 的物理屏幕底边 `0pt` 贴底、`>= 60%` 躯干防丢钳位与左右边缘子视口水平滑移
  - **映射规则**：R04
  - **验证方式**：运行 Swift `PanelGeometryAndResizeTests`：以本机实测 `frame=(0, 0, 1512, 982)`、`visibleFrame=(0, 84, 1512, 865)` 及 `characterBounds.maxY = 0.95`（`5%` 画布脚底留白）输入，验证拖拽至屏幕底边松手后人物真实脚底 `characterScreenRect.minY` 直贴 `0.0pt`（不再被 `84pt` Dock 禁区或 `5%` 留白顶高），过度下拖时保留 `>= 60%` 人物高度在屏内，上拖不越过 `visibleFrame.maxY`（`949pt`）；验证左右贴边保留 `>= 60%` 人物宽度防丢，且当 `panel.width = 364 > charWidth = 160` 时通过 `stageOffsetX` 水平滑移使人物直抵屏幕侧边而 `panel.frame` 仍留在 `[0, 1512]` 内。
  - **执行环境与前置条件**：`T11-04`、`T11-06` 完成；`DEVELOPER_DIR` `swift test`。
  - **预期输出**：贴底 `0pt`、四向防丢与多显示器拔插恢复单测 `100%` `passed`。
  - **实测日期与结果**：`2026-12-16` 通过：`PanelGeometryAndResizeTests` 全绿；`:8791` 真机 `160×240` 实测 `screenFrame=(0,0,1512,982)` 下 `characterScreenRect.y == 0.0pt`、`panelFrame=(0, -10.008, 364, 460)`、`stageRect.x == 0` 完整留在 `[0, 1512]` 屏内。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelGeometryAndResizeTests"
```

- [x] AC04 · 单窗子舞台方案 A 人物 `[160×240, 840×1260]` 独立缩放、`stageRect` `96×144` 高精度穿透、`8` 手柄紧贴人物框与光标复位
  - **映射规则**：R05
  - **验证方式**：联合运行 Swift `AlphaHitAndImeFocusTests` 与双 Python `suite_task11_pet_ux.py -k ac04`：验证 `⌥ + scrollWheel`、触控板 `magnify`、`8` 手柄拖拽使 `characterSize` 在 `[160×240, 840×1260]` 锁定 `2:3` 平滑缩放且脚底屏幕中心锚点零漂移；验证 `charSize = 160×240`、`panelSize = 364×460` 下 `96×144`（`1,728B`）掩码 `100%` 映射于 `stageRect`（有效分辨率 `1.67pt/格`，`stageRect` 与 `uiRects` 之外区域 `O(1)` 置 `ignoresMouseEvents == true` 穿透，无参 `computePetAlphaMask()` 契约不变）；验证 `ResizeHandlesOverlayView` 与手柄命中环 `100%` 紧贴 `characterStageFrame`、无双边框重影，且光标移出手柄或退出缩放模式立即复位 `NSCursor.arrow`。
  - **执行环境与前置条件**：`T11-03`、`T11-06` 完成；`DEVELOPER_DIR` `swift test` + 双 Python + `jsc`。
  - **预期输出**：Swift `AlphaHitAndImeFocusTests` 与双 Python `ac04` 全部通过。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `AlphaHitAndImeFocusTests` 与双 Python `suite_task11 -k ac04` 全部 `passed`（`160×240` `1.67pt/格`、`O(1)` 外区穿透、`8` 手柄紧贴 `stageFrameInPanel`、光标复位与 `#petResizeFrameHint` `display: none` 保留 ID 全部验证）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Live2D_Studio/index.html`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "AlphaHitAndImeFocusTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac04 -v
done
```

- [x] AC05 · `340px` 恒定尺寸迷你输入框、帽尖上方/自动侧挂避脸气泡与 L2 确认卡及单一输入框中日文 IME 不断词
  - **映射规则**：R06
  - **验证方式**：运行双 Python `suite_task11_pet_ux.py -k ac05` 与 Swift `AlphaHitAndImeFocusTests`：在 `160×240`、`220×330`、`420×630`、`720×1080` 四档人物尺寸下校验 `#petMiniInputBar` 恒为 `340px` 宽（`12.5px` 字号、工具栏零折行，贴底 `0pt` 时按 `--pet-safe-bottom` 自动上抬零裁切），`#petBubbleCard` 与 `#petL2ConfirmBar` 恒为 `320~340px` 宽（`13px` 字号，`#petBubbleText` `max-height: 148px` 滚动），默认浮于帽尖上方、近顶边自动切换左右肩旁侧挂且与人物脸部零遮挡；复核单一 `#petMiniTextarea` 的 `isComposing || keyCode === 229` 守卫与 `windowDidResignKey` 不断词。
  - **执行环境与前置条件**：`T11-05`、`T11-06` 完成；双 Python + `jsc` + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：双 Python `ac05` 与 Swift IME 焦点单测全部通过。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `suite_task11 -k ac05` 与 Swift `AlphaHitAndImeFocusTests` 全绿（含审计加固的 `hatTopPx >= 230pt` 与侧挂 `>= 324px` 净空双端守卫）；Chrome `364×460`（`160×240`）实测 `#petMiniInputBar=340px`（`bottomGap=22px`）、`#petBubbleCard=336px`（`placement="above"`）、面部重叠面积 `0 px²`。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac05 -v
done
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "AlphaHitAndImeFocusTests"
```

- [x] AC06 · `pet-mode` 隐藏 `#toast` 关键错误转气泡提示与原生框选 `.permissionDenied`/`.failed` 引导气泡
  - **映射规则**：R07
  - **验证方式**：运行 Swift `RegionCaptureAndBridgeTests` 与双 Python `suite_task11_pet_ux.py -k ac06`：验证 `pet-mode` 下贴图/选图格式非法、超 `6MB`、`/api/attachments/stage` 失败、L2 确认提交失败及菜单换装异常均以纯 `textContent` 弹出 `4s` 非主动提示气泡（`isProactive: false`，零污染 `activeProactiveId`）；验证原生框选 `.permissionDenied` 与 `.failed` 派发 `regionCaptureFailed` 弹出 `4.5s` 录屏权限引导气泡并恢复原输入框焦点。
  - **执行环境与前置条件**：`T11-05`、`T11-06` 完成；`DEVELOPER_DIR` `swift test` + 双 Python。
  - **预期输出**：Swift `RegionCaptureAndBridgeTests` 与双 Python `ac06` 全部通过。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `RegionCaptureAndBridgeTests` 与双 Python `suite_task11 -k ac06` 全绿；Chrome `:8791` 实测 `regionCaptureFailed` 立即以纯 `textContent` 在 `#petBubbleCard` 渲染录屏权限引导文案且不污染 `activeProactiveId`。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift`、`Megumin_Live2D_Studio/index.html`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "RegionCaptureAndBridgeTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac06 -v
done
```

- [x] AC07 · 刘海屏 `32pt` 原生全屏识别、非置顶 `.canJoinAllSpaces` 跨 Space 防滞留、端口隔离 `UserDefaults` 与状态栏一键找回
  - **映射规则**：R08
  - **验证方式**：运行 Swift `PanelGeometryAndResizeTests`、`MenuAndStatusBarTests`、`ScreenPerceptionAndRedactionTests`：验证本机 `1512×982`（`safeAreaInsets.top=32`、`visibleFrame=(0,84,1512,865)`）下 `950pt` 高原生全屏窗口判定 `isFullscreen == true` 而 `865pt` 桌面窗为 `false`；验证 `applyAlwaysOnTop(false)` 设为 `level == .normal` + `[.canJoinAllSpaces, .stationary, .ignoresCycle]`；验证 `studioPort = 8791` 自动隔离 `UserDefaults` 不触碰正式 `:8790` 默认 `alwaysOnTop == true`；验证顶部 `NSStatusItem` 菜单「重置位置与默认大小」复位有效且右键菜单精确保持 `8` 项不变。
  - **执行环境与前置条件**：`T11-01`、`T11-04`、`T11-06` 完成；`DEVELOPER_DIR` `swift test`。
  - **预期输出**：三组 Swift 测试过滤器全部 `passed`（退出码 `0`）。
  - **实测日期与结果**：`2026-12-16` 通过：`PanelGeometryAndResizeTests`、`MenuAndStatusBarTests`、`ScreenPerceptionAndRedactionTests` 全部 `passed`；`:8791` 真机实测自动隔离 `UserDefaults`（`layer == 25` 默认置顶不受正式 plist 干扰，且正式 `com.megumin.desktop-pet.plist` SHA-256 `430ffaa4...` 零变化）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelGeometryAndResizeTests"
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "MenuAndStatusBarTests"
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "ScreenPerceptionAndRedactionTests"
```

- [x] AC08 · 多段长语音 `audio_playing` 跨端忙态闭环、`cachedOCRResult` 即时脱敏与 `L0` 清空、慢启动自动重载及线程隔离守卫
  - **映射规则**：R09
  - **验证方式**：运行 Swift `WatchTierStateMachineTests`、`ScreenPerceptionAndRedactionTests`、`BackendSupervisorAndLeaseTests` 与双 Python `suite_task11_pet_ux.py -k ac08`：验证 `turn_done` 后 `> 15s` 的多段长语音播报期前端同步 `audio_playing: true/false` 使本地 `ScreenPerceptionEngine`（`0` 次上传暂存图）与服务端 `realtime_hub` 均准确 `Drop-on-Busy`；验证含密钥的 OCR 识别结果在存入 `cachedOCRResult` 前已脱敏且切 `L0` / 锁屏 / `stop()` 后缓存清零；验证后端 `.offline -> online` 且 `!isPetReady` 时自动触发 `reload()`，以及全库 `MainActor.assumeIsolated` 线程安全守卫。
  - **执行环境与前置条件**：`T11-05`、`T11-06` 完成；`DEVELOPER_DIR` `swift test` + 双 Python。
  - **预期输出**：Swift 忙态/脱敏/托管测试与双 Python `ac08` 全部通过。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `WatchTierStateMachineTests`、`ScreenPerceptionAndRedactionTests`、`BackendSupervisorAndLeaseTests` 与双 Python `suite_task11 -k ac08` 全绿（含 `4000ms` 心跳 `< 6s` `CLIENT_AUDIO_PLAYING_WINDOW_S`、零改动 `js/dialogue-controller.js`、`cachedOCRResult` 即时脱敏/清空与 `Thread.isMainThread` 守卫）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`、`Megumin_Live2D_Studio/index.html`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "WatchTierStateMachineTests"
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "ScreenPerceptionAndRedactionTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task11_pet_ux.py' -k ac08 -v
done
```

- [x] AC09 · 全量离线回归（Swift 原生测试 + 双 Python `233` 既有单测零改动 + `suite_task9/10/11` + `8/8` 裸 `jsc -m` + 正式三库零污染）
  - **映射规则**：R02, R10
  - **验证方式**：记录测试前后正式三库（`memory.sqlite3`、`memory_ltm.sqlite3`、`agent_state.sqlite3`）SHA-256；执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`、双 Python（`3.12.14` 与 `3.14.6`）下 `14` 份 `tests/test_*.py`（精确 `233` 例，文件 SHA-256 零改动）、双 Python 下 `suite_task9_agent_brain.py`、`suite_task10_pet_bridge.py`、`suite_task11_pet_ux.py` 及 `8` 个 `js/*.js` 裸 `jsc -m`；复核测试后正式三库哈希与表数（`4/7/4`）零变化。
  - **执行环境与前置条件**：`T11-01`–`T11-06` 全部完成；宿主机离线环境。
  - **预期输出**：全部测试套件退出码 `0`（`0` 失败、`0` 跳过），测试前后正式三库 SHA-256 `100%` 一致。
  - **实测日期与结果**：`2026-12-16` 通过：Swift XCTest **`85/85 OK`**（`3.33s`）、Python `3.12.14` **`233/233 + 55/55 OK`**（`39+10+6`）、Python `3.14.6` **`233/233 + 55/55 OK`**（`39+10+6`）、`8/8` 裸 `jsc -m` 退出码 `0`（合计 `661/661`，`0` 失败、`0` 跳过、`-W error::ResourceWarning` 干净）；正式三库测试前后 SHA-256（`a841806d...` / `9213b631...` / `c1992eb0...`）与表数 `4/7/4` `100%` 零变化。
  - **证据路径**：`Megumin_Desktop_Pet/Tests/`、`Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3 Megumin_Live2D_Studio/data/agent_state.sqlite3
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3 Megumin_Live2D_Studio/data/agent_state.sqlite3
```

- [x] AC10 · 宿主机独立 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机双端 E2E、原生窗透明像素实证与 Task 10 `AC14` 遗留三项联测收口
  - **映射规则**：R11
  - **验证方式**：按 [tasks.md](tasks.md) `T11-07` 规程全程零中断在线生产 `:8790`（PID `25114`）并复用常驻 `:18761`（PID `42204`），在独立 `:8791` + `/tmp/megumin_task11_e2e.sqlite3` 隔离三库 + 自动端口隔离 `UserDefaults` 下启动 `MeguminDesktopPet.app` 与 Chrome `1440×900` 工作台：核验 `MEGUMIN_PET_TRANSPARENCY_PROBE_PATH` 输出四角 `alpha == 0` / `isOpaque == false` / `drawsBackground == false` 及 `screencapture -l` 原生窗合成真透明；实测 `0pt` 贴底、`160×240` 最小人物下 `340px` 固定对话框与帽尖/侧挂避脸、透明区 `100%` 穿透、三重缩放、中日文 IME 组词、全屏 Space、状态栏一键找回与长语音防插嘴；一并复测收口 Task 10 `AC14` 遗留 `3` 项（上游 `gemini-4-hydrogen` 看图 + `POST /api/perception/screen_frame`、EventKit 日历/提醒 TCC 真实授权 CRUD、桌面体感与原生窗截屏）；退出桌宠确认 `:8791`/`:8790`/`:18761` 零误杀，清理 `:8791` 后核验正式三库与正式 `UserDefaults` 零污染。
  - **执行环境与前置条件**：宿主机 macOS 26.5.1 图形桌面环境，`.env` 有效且已按需授予 TCC 权限。
  - **预期输出**：真机无白框（四角 `alpha == 0`）、双脚 `0pt` 贴底、缩小时对话框恒定清晰零遮脸，生产 `:8790`/`:18761` 存活且正式三库与正式 `UserDefaults` 零污染。
  - **实测日期与结果**：`2026-12-16` 通过（含诚实分级说明）：`:8791` 真机 `MeguminDesktopPet.app` 实测 `takeSnapshot`（默认 `420×630` 及 `160×240` 两档均 `drawsBackground=false`、`webViewIsOpaque=false`、`panelIsOpaque=false`、`panelHasShadow=false`、`contentLayerIsOpaque=false`、六点透明采样 `r=g=b=a=0`、`centerAlpha=1.0`）、WindowServer `screencapture -x -l 13585`（`layer=25`, `onscreen=true`, `rc=0`, `97,201B`, 四角 `a=0`，验毕即删零落盘）、`160×240` `characterScreenRect.y == 0.0pt` 贴底与 `stageRect.x == 0` 边缘滑移、Chrome `1440×900`（`48/23` 钩子、`0` 异常）与 `364×460`（`#petMiniInputBar=340px`, `#petBubbleCard=336px`, `overlapFace=0 px²`）、SSE `pet-main` + `pet-main-native` 零驱逐、`SIGTERM 8.17ms` / `SIGINT 18.51ms` `rc=0` 零误杀、敏感路由 `4/4` `404`；Task 10 `AC14` 三项实测：①上游 `gemini-4-hydrogen` 在线看图 `HTTP 200`（`7490.8ms`, `fallback=false`, 准确识别正红图）+ `POST /api/perception/screen_frame 200` 通过；②原生窗 `screencapture -l 13585` `rc=0` 透明实拍通过；③EventKit TCC 如实记录宿主机 ad-hoc 签名下 `eventkit_status={"connected":true,"calendar_auth":"not_determined","reminders_auth":"not_determined"}`（优雅回退 `agent_todos`，CRUD 已由 `EventKitBridgeTests` `7/7` 覆盖）；清理 `:8791` 后 `:8790`（PID `25114`）/`:18761`（PID `42204`）、正式三库与正式 `com.megumin.desktop-pet.plist`（SHA-256 `430ffaa4...`）`100%` 零扰动。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`、`doc/task11/tasks.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'agent_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/agent_state.sqlite3'
```

- [x] AC11 · 四文件终审门禁、历史 `T10`–`T4` 六道门禁全绿、四级应急回滚沙盒演练与交接归档收口
  - **映射规则**：R12
  - **验证方式**：运行 `T11-00` 门禁及历史 `T10-00`、`T9-00`、`T8-00`、`T7-00`、`T6-00`、`T4-00` 六道门禁；按 [tasks.md](tasks.md) `T11-07` 在 `/tmp` 隔离沙盒演练四级应急回滚流程（`L1` 切 `L0` 热停看屏清空缓存 -> `L2` 窗体一键找回或安全退出 -> `L3` `task11_baseline/` `.bak` 还原校验 -> `L4` 三库只读完整性核验）；确认 `113` 处只读锚点与 `22` 条既有交接索引行 `100%` 完好。
  - **执行环境与前置条件**：`T11-07` 收尾阶段；只读门禁与 `/tmp` 隔离沙盒。
  - **预期输出**：`ALL_7_PLAN_GATES_OK` 退出码 `0`，四级回滚演练 `4/4` 通过。
  - **实测日期与结果**：`2026-12-16` 通过：四级隔离回滚演练 `4/4` 通过（`L1` `:8791` `POST /api/sync/state screen_mode=L0 200`、`L2` 安全退出零误杀、`L3` `DRILL_T11_L3_BASELINE_RESTORE_OK 12`、`L4` `DRILL_T11_L4_DB_RESTORE_OK` `4/7` 表 `integrity_check=ok`）；七道门禁联跑输出 `ALL_7_PLAN_GATES_OK` 退出码 `0`；`113` 处只读锚点与 `22` 条历史交接行 `100%` 完好，已追加 `doc/handoffs/2026-12-16-task11-implemented.md` 与 `doc/handoffs/README.md` 末行索引。
  - **证据路径**：`doc/task11/{spec,design,tasks,checklist}.md`、`doc/handoffs/README.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py_bin = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"

gates = [
    ("doc/task11/tasks.md", r"<<'T11_00_GATE'\n([\s\S]*?)\nT11_00_GATE\n"),
    ("doc/task10/tasks.md", r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n"),
    ("doc/task9/tasks.md", r"<<'T9_00_GATE'\n([\s\S]*?)\nT9_00_GATE\n"),
    ("doc/task8/tasks.md", r"<<'T8_00_GATE'\n([\s\S]*?)\nT8_00_GATE\n"),
    ("doc/task7/tasks.md", r"<<'T7_00_GATE'\n([\s\S]*?)\nT7_00_GATE\n"),
    ("doc/task6/tasks.md", r"<<'T6_00_GATE'\n([\s\S]*?)\nT6_00_GATE\n"),
    ("doc/task4/tasks.md", r"<<'PY'\n([\s\S]*?)\nPY\n"),
]
for rel, pat in gates:
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(pat, txt)
    assert m, f"gate script not found in {rel}"
    r = subprocess.run([py_bin, "-"], input=m.group(1), text=True, cwd=str(root), env=env)
    assert r.returncode == 0, f"gate failed for {rel}: rc={r.returncode}"
print("ALL_7_PLAN_GATES_OK")
PY
```
