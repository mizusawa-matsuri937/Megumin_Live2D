# Task 10：惠惠 macOS 原生悬浮桌宠壳、混合分层看屏感知（L0–L3）、事件主动吐槽、抽象习惯沉淀与 EventKit 系统日程桥接 验收记录

验收输入与预期见 [spec.md](spec.md)，技术设计见 [design.md](design.md)，执行阶段见 [tasks.md](tasks.md)，Xcode 26 构建签名、TCC 权限诊断、在线生产进程保护与四级回滚见 [runbook.md](runbook.md)。本清单与 [spec.md](spec.md) 的 `AC00..AC15` 严格 1:1 同序且 `Rule` 映射逐字一致。证据分层：**L0** 方案完整性、冻结契约词表与 `100` 项硬编码只读边界门禁（`AC00`）、**L1** `DEVELOPER_DIR` 原生构建签名、只读基线备份、AST 白名单与三库表数契约（`AC01`、`AC02`、`AC13`）、**L2** Swift 原生单测 + 双 Python 假套接字/桩 + 裸 `jsc -m` 单测（`AC02`–`AC13`）、**L3** 宿主机独立端口 `:8791` 隔离三库真实 `MeguminDesktopPet.app`（`MEGUMIN_STUDIO_PORT=8791`）+ Chrome `1440×900` + Apple MLX `8bit` + `gemini-4-hydrogen` + EventKit + ScreenCaptureKit/Vision 全链路零停机真机 E2E（`AC14`）、**L4** 生产 `:8790` / `:18761` 零误伤存活、正式双库零污染与四级回滚收口（`AC15`）。当前为 **实施与归档收口态（`2026-12-15`）**：`AC00..AC13` 与 `AC15` 共 **`15/16`** 项已实测通过并勾选 `[x]`；**`AC14`** 保持 `- [ ]`（部分通过：`:8791` 自动化 E2E、`layer == 25` 探针、`SIGTERM`/`SIGINT` 优雅退出与 `4/4` 截图目视均已通过，保留 `3` 项上游网络/TCC 授权/交互式桌面人工子项待宿主机复核）。

- [x] AC00 · 五文件方案、Task 9 ↔ Task 10 冻结契约词表、Xcode 26 工具链与 `100` 项只读锚点门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) 的 `T10-00` 门禁（下方命令直接从 `doc/task10/tasks.md` 提取同一 `T10_00_GATE` 脚本执行，杜绝副本漂移）：核验 `doc/task10/{spec,design,tasks,checklist,runbook}.md` 五份文件非空且零模板双花括号、零占位符、零密钥字面量、零危险 DOM/动态执行词面、零断链；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`3.12.14` 与 `3.14.6`）`-W error::SyntaxWarning`、`jsc` 语法校验、`json.loads`、内存 SQLite、`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcrun swiftc -parse`（隔离 `-module-cache-path`）与 Mermaid 校验；`spec.md` 精确按序含 5 个 H2 且 `R01..R16 <-> AC01..AC15` 双向零孤儿；`design.md` 完整覆盖三态事实标注、冻结路由、`18` 类 SSE 事件与 `14` 项非枚举钩子；`100` 处硬编码历史/核心/单测 SHA-256 只读锚点、`19` 条交接行、`14` 模型目录摘要、`14` 份 `tests/test_*.py`、`8` 个 `js/*.js`、正式双库 `4/7` 表、工作区 `git status --porcelain` 纯净度与 `git` 基线 `1fcb5d8` 零漂移。
  - **执行环境与前置条件**：宿主机或沙盒 `zsh`，`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（`Xcode 26.6`）、双 Python（`3.12.14` / `3.14.6`）、macOS `jsc`、`git` 只读命令；全程只读，不触碰 `:8790` / `:18761`、`.env` 或正式 SQLite 库。
  - **预期输出**：末行打印 `T10_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=16 stages=10 readonly_anchors=100 handoff_rows=19 phase=implementation models=14 studio_changed=1 unchecked_acs=1 backups=8 git_new_commits=0 blocks={...}`（规划期为 `phase=planning studio_changed=0 unchecked_acs=16 backups=0`），退出码 `0`。
  - **实测日期与结果**：`2026-12-15` 通过（退出码 `0`）：`T10_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=16 stages=10 readonly_anchors=100 handoff_rows=19 phase=implementation models=14 studio_changed=1 unchecked_acs=1 backups=8 git_new_commits=0 blocks={'bash': 36, 'python': 12, 'js': 1, 'json': 0, 'sql': 0, 'swift': 1, 'mermaid': 3}`。
  - **证据路径**：`doc/task10/{spec,design,tasks,checklist,runbook}.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task10/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n", txt)
assert m, "T10_00_GATE not found in doc/task10/tasks.md"
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root), env=env)
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · `MeguminDesktopPet.app` 原生编译打包签名、`task10_baseline/` 只读备份与 Studio 硬锁零破坏校验
  - **映射规则**：R01, R02
  - **验证方式**：执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh` 并检查 `MeguminDesktopPet.app` 的 `Info.plist`（`LSUIElement=true`、Calendar/Reminders/ScreenCapture 描述）、`codesign` 标识符 `com.megumin.desktop-pet` 与 `arm64` 二进制；校验 `task10_baseline/` `.bak`（`0o444`，零 `.py` 后缀）与热备库 `integrity_check == ok`；双 Python 执行 Studio AST 白名单、受锁文件（含 `js/live2d-stage.js`）与 `14` 份 `tests/test_*.py` SHA-256、三库 `4/7/4` 表数、`8/8` 裸 `jsc -m`、`0` 危险 DOM 禁用词、`48` 可枚举键字面量与 `/data/*`、`/.env*` `404` 校验。
  - **执行环境与前置条件**：`T10-01`、`T10-02` 完成；宿主机或沙盒离线执行，零写正式数据库。
  - **预期输出**：`.app` 构建签名退出码 `0`，打印 `T10_AC01_BUILD_AND_HARDLOCKS_OK`（`3.12.14` 与 `3.14.6` 双行）及 `8/8` `jsc -m` 退出码 `0`。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `build_app.sh`（`9.08s`，`0` warnings/`0` errors）输出 `BUILD_APP_OK`，二进制为 `Mach-O 64-bit executable arm64`（`2.4M`，SHA-256 `08ad19f37c6390d38cfb7ae4156f841a04bebfa4d5494365cebd080b832cedee`），`Info.plist`（`19` 项）`OK`，`codesign` `Identifier=com.megumin.desktop-pet`（`adhoc`，`flags=0x2(adhoc)`，宿主机无 `Apple Development` 证书）；`task10_baseline/` `8` `.bak` + `manifest.sha256.json`（`ee9fa37b...`）与 `pre_task10` 双库（`4`/`7` 表、`integrity_check=ok`）全 `0o444`；打印 `T10_AC01_BUILD_AND_HARDLOCKS_OK 3.12.14` 与 `T10_AC01_BUILD_AND_HARDLOCKS_OK 3.14.6`、`T10_01_SCAFFOLD_AND_BACKUP_OK 8 com.megumin.desktop-pet`、`BARE_JSC_M_OK=8`。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`、`Megumin_Live2D_Studio/data/backups/task10_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_build_app_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac01 -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
```

- [x] AC02 · `?mode=pet` 透明全身视图、`14` 项统一非枚举钩子、`6` 分区碰撞预留与工作台 `1440×900` 零重叠兼容
  - **映射规则**：R03
  - **验证方式**：运行 `suite_task10_pet_bridge.py` `test_ac02_*`：检验 `/?mode=pet&client_id=pet-main` 下 `html.pet-mode` 根容器/`#stage-area`/`.stage-loading` 透明样式、`display: block` 规避窄屏 `52px` 首行 Grid 压扁、顶栏/右栏/四角调试 HUD/`#actionDrawer`/`#toast` 隐藏、`#stage-canvas` `pointer-events: none` + 捕获拦截 + `followPointer === false`、默认 `cameraMode === "full"` 全身像统一脚底基线、`Object.keys(window.__MEGUMIN_STUDIO__).length === 48` 不变、`14` 项非枚举钩子超集完整可调、`resolvePetHitZone` 默认接 `[0,1]^2` 返回 `head|hat|face|body|cape|legs|ui_bubble|ui_input|none` 并触发单/双参兼容 `registerPetInteractionHook`，以及默认 `/` 工作台 `1440×900` `overlapPx2 === 0`。
  - **执行环境与前置条件**：`T10-02` 完成；离线双 Python + `jsc`。
  - **预期输出**：`test_ac02_*` 在双 Python（`3.12.14` 与 `3.14.6`）下全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 通过：双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac02_pet_mode_view_hooks_and_hit_zones` 均 `ok`（`23` 静态 ID、`48` 可枚举 + `23` 非枚举[含 `14` 冻结钩子]、`resolvePetHitZoneUI` 无模型返 `'none'` 及 `petPointerHook` 仅 `zone_click` 触发）；另 Chrome CDP `task-283` 实测 `window_a_studio_contract`（`1440×900`, `48/23`, `overlapPx2=0`, `preserveDrawingBuffer=false`）与 `window_b_pet_contract`（`420×630` 透明全身 `zoneCenter="body"`, `zoneCorner="none"`）通过。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_suite10_b3_{312,314}.log`、`/tmp/v_t10_e2e_report.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac02 -v
done
```

- [x] AC03 · `PetPanel` 无边框无阴影透明壳、置顶/全屏 Space 悬浮切换与三重脚底锚定平滑缩放
  - **映射规则**：R04
  - **验证方式**：运行 `MeguminDesktopPetTests` 的 `PanelGeometryAndResizeTests`：校验 `.borderless` + `.nonactivatingPanel`、`isOpaque == false`、`backgroundColor == .clear`、`hasShadow == false`、受 `responds(to: Selector(("setDrawsBackground:")))` 守卫的透明 `WKWebView`、置顶开关切换 `.canJoinAllSpaces` + `.fullScreenAuxiliary` ⇄ `.normal`，以及拖拽移动与 `⌥ + scrollWheel`、触控板 `magnify(with:)`、右键 8 手柄缩放框三种脚底锚定缩放（`[220×330, 840×1260]` pt）与多屏幕边界持久化钳位。
  - **执行环境与前置条件**：`T10-03` 完成；宿主机 `DEVELOPER_DIR` `swift test`。
  - **预期输出**：`PanelGeometryAndResizeTests` 全部用例 `passed`（退出码 `0`）。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `PanelGeometryAndResizeTests` **`6/6 passed`**（`0.025s`，`0` failures，`0` warnings）；另 `task-303` 宿主机探针（`-megumin.pet.alwaysOnTop YES`）实测 `window_id=10268, layer=25, w=420, h=630, onscreen=true`。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_probe_report.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelGeometryAndResizeTests"
```

- [x] AC04 · `96×144` 离屏降采样像素 Alpha 精准穿透（零 `gl.readPixels`）与单一 `#petMiniTextarea` 中日文 IME 防断词焦点机
  - **映射规则**：R05
  - **验证方式**：联合运行 `suite_task10_pet_bridge.py` `test_ac04_*` 与 Swift `AlphaHitAndImeFocusTests`：检验 `96×144` 离屏 2D Canvas `12Hz/4Hz` 降采样、`3×3` 八邻域形态学膨胀、FNV-1a 去重（含左上归一化 `uiRects`）、胶囊安全回退与全程 `0` 次 WebGL `readPixels`；校验 `WeakScriptMessageHandler`、`127.0.0.1` 导航锁与 Swift 按 `ny = 1.0 - (mouse.y - frame.minY) / frame.height` 执行 `O(1)` 透明区 `ignoresMouseEvents == true` 穿透及人物本体/气泡/输入框/缩放手柄 `100%` 命中与单击（`<= 4pt`）/拖拽（`> 4pt`）/右键分流；校验聚焦唯一 `#petMiniTextarea`（带 `isComposing || keyCode === 229` IME `Enter` 守卫）时 `.accessory` 动态 `canBecomeKey == true` 且触发 `windowDidResignKey` 时绝不自动收起或 blur 输入框。
  - **执行环境与前置条件**：`T10-02`、`T10-03` 完成；双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Python `test_ac04_*` 与 Swift `AlphaHitAndImeFocusTests` 100% 通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `AlphaHitAndImeFocusTests` **`6/6 passed`**（`0.159s`）、`PanelAndAlphaHitTests` **`1/1 passed`**；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac04_zero_readback_alpha_mask_and_ime_guard` 均 `ok`（注：保留 Task 9.5 零回读 `preserveDrawingBuffer: false` + `stage.rasterizeModelHitGrid` 路线，全程 `0` `readPixels`）；CDP `task-283` 实测 `96×144` `1728B` `nonZeroCount=3715` `fallbackUsed=false` 与 IME `keyCode=229` 守卫通过。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "AlphaHitAndImeFocusTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac04 -v
done
```

- [x] AC05 · 迷你对话纯净气泡、纯内存框选区域截图（`/api/attachments/stage`）与 L2 副作用工具跨端无锁幂等确认
  - **映射规则**：R06
  - **验证方式**：运行 `suite_task10_pet_bridge.py` `test_ac05_*` 与 Swift `RegionCaptureAndBridgeTests`：验证 `#petBubbleCard` 纯净口述不放链接（普通 Studio 聊天底部折叠展示安全 `http(s)` 引用）、贴图/上传图/原生内存框选截图均经 `POST /api/attachments/stage`（`<= 12MB`）换 `attachment_id` 随 `POST /api/chat/stream`（`<= 64KB`）交 `gemini-4-hydrogen` 看图且磁盘 `0` 截图残留、系统剪贴板零覆盖；验证双端并发点击 L2 `[允许] / [拒绝]`（`POST /api/tools/confirm` `approve|reject`，超时 `90s`）两段无锁 CAS 单次执行与 `l2_confirm_resolved` 同步收起，以及静音/纯气泡专注模式开关。
  - **执行环境与前置条件**：`T10-02`、`T10-04` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Python `test_ac05_*` 与 Swift `RegionCaptureAndBridgeTests` 全部 `ok` / `passed`。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `RegionCaptureAndBridgeTests` **`9/9 passed`**（`0.360s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac05_attachments_stage_chat_cap_l2_cas_and_bubble` 均 `ok`（PNG/JPEG/WebP 校验、`>6MiB`/`>12MiB` `413`、`/api/chat/stream` `>65536B` `400 INVALID_REQUEST`、4 线程 CAS `1` 胜 `3` 幂等回放、零磁盘残留、`global_muted`/`globalMuted` 兼容）；CDP `task-283` 实测双端 L2 收起 `close_ms_a=30.9ms` / `close_ms_b=31.2ms`、框选预览 `png_bytes=1339`、`zero_stray_image_files=[]/[]/[]`。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/RegionCaptureOverlayController.swift`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "RegionCaptureAndBridgeTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac05 -v
done
```

- [x] AC06 · 右键 `8` 项精简菜单、顶部 `NSStatusItem` 常驻栏、`380ms` 看屏微闪指示灯与开机自启控制
  - **映射规则**：R07
  - **验证方式**：运行 Swift `MenuAndStatusBarTests`：校验右键 `NSMenu` 完整覆盖换装（`11` 套 + 常服 `3` 槽互斥）、静音/专注、看屏档位（`L0..L3`）/暂停、切三模型、置顶开关、调整大小、打开完整工作台、退出共 `8` 项并与 `/api/sync/state` 双向同步；校验顶部 `NSStatusItem` 打开完整工作台（浏览器/独立窗口）、看屏触发瞬间的 `380ms` 微闪指示灯状态机、`SMAppService.mainApp` 开机自启切换与受限路径友好提示、以及 `:8790` / `:18761` 状态徽标。
  - **执行环境与前置条件**：`T10-04` 完成；宿主机 `DEVELOPER_DIR` `swift test`。
  - **预期输出**：`MenuAndStatusBarTests` 全部用例 `passed`。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `MenuAndStatusBarTests` **`4/4 passed`**（`0.994s`）、`MenuStatusBarAndRegionCaptureTests` **`2/2 passed`**（`0.322s`），代码审计确认精确 `8` 项非分隔右键项、`11` 服装 + 常服 `3` 槽互斥、`380ms` 微闪且 `toggleLaunchAtLogin` 无双切。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/MenuStatusBarAndRegionCaptureTests.swift`、`/tmp/v_t10_swift_test_b3.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "MenuAndStatusBarTests"
```

- [x] AC07 · `BackendSupervisor` 自动复用/自拉起安全清理（零误杀外部生产进程）、SSE `8s` 心跳同步与 `audio_owner` 单活仲裁
  - **映射规则**：R08
  - **验证方式**：运行 Swift `BackendSupervisorAndLeaseTests` 与 Python `suite_task10_pet_bridge.py` `test_ac07_*`：测试 `MEGUMIN_STUDIO_PORT` / `MEGUMIN_TTS_PORT` 覆盖与 `GET /api/status`（`studio == "ok"`）探针契约，使用高位临时桩端口分别验证 `.externalPreExisting`（退出桌宠时外部进程 `100%` 存活零信号）与自拉起子进程（剥离 `6` 项 API Key 环境变量、退出 `3s` 内干净回收）；测试 `pet-main` 与 `studio-*` 双端订阅 `GET /api/events/stream`（`8s` 心跳、重连踢旧连接、`MAX_SSE_SUBSCRIBERS=8`）、旧 owner 离线时 `proactive_utterance` `0s` 指派 `audio_target_client_id`，以及过期租约经 **HTTP 头或 JSON Body (`client_id`+`lease_epoch`) 双通道**请求 `/api/synth/qwen*` 返 `409 AUDIO_LEASE_STALE`。
  - **执行环境与前置条件**：`T10-05` 完成；离线临时端口桩，不触碰现网 `:8790` / `:18761`。
  - **预期输出**：Swift `BackendSupervisorAndLeaseTests` 与双 Python `test_ac07_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `BackendSupervisorAndLeaseTests` **`10/10 passed`**（`0.384s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac07_status_sse_plan_a_and_dual_channel_tts_lease` 均 `ok`（含方案 A `pet-main-native` + `client_kind=studio` 冷启动 `release`、重复 `client_id` 驱逐、`MAX_SSE_SUBSCRIBERS=8`、双通道 `409 AUDIO_LEASE_STALE` 及扩展键剥离）；`:8791` 实机验证 `pet_main: 1` / `pet_main_native: 1` 零互踢环，且 `SIGTERM`（`rc=0`, `8.65ms`）与 `SIGINT`（`rc=0`, `8.84ms`）退出后 `:8791 [51809]`、`:8790 [25114]`、`:18761 [42204]` 全部存活零误杀。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/BackendSupervisor.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_sigterm_report.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "BackendSupervisorAndLeaseTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac07 -v
done
```

- [x] AC08 · EventKit 系统 Calendar & Reminders 正统 TCC 授权读写、SSE 反向回调、Task 8 `Open Loops` 联动与离线降级
  - **映射规则**：R09
  - **验证方式**：运行 Swift `EventKitBridgeTests` 与 Python `suite_task10_pet_bridge.py` `test_ac08_*`：在 `EKEventStoreProtocol` 注入桩下验证 `full_access`、`not_determined`、`denied` 三态 `POST /api/bridge/eventkit/sync` 纯只读刷新内存缓存（`0` 写 `memory_ltm.sqlite3`、`0` 递增 `memory_epoch`）；验证 L2 `manage_todo_calendar` 经 `[允许]` 批准后按双档超时（`full_access` `4.0s` / `not_determined` `15.0s`）下发 SSE `eventkit_action_requested` 执行日历与提醒事项的 `create`/`update`/`complete`/`delete`、回传 `POST /api/bridge/eventkit/callback` 并以 `loop_ek_<hash8>` 调 `upsert_manual_item` / `resolve_open_loop` / `delete_item` 同步 `memory_open_loops`（未经 L2 确认 `0` 写操作）；验证桌宠离线或 TCC `denied` 时 `0ms` 即刻回退 `agent_todos` + `memory_open_loops`。
  - **执行环境与前置条件**：`T10-06` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Swift `EventKitBridgeTests` 与双 Python `test_ac08_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `EventKitBridgeTests` **`7/7 passed`**（`0.011s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac08_eventkit_sync_crud_timeouts_and_fallback` 均 `ok`（三态 `sync` 零写 LTM/零涨 `memory_epoch`、未批准 `0` 写、`create/update/complete/cancel(->delete)` 与 `loop_ek_<hash8>` 联动、`4.0s`/`15.0s` 双档超时、`denied`/离线即时降级）；另 `:8791` 实机已验证 `not_determined` 下收到 SSE 并回传 `POST /api/bridge/eventkit/callback 200` 回退 `agent_todos`（真实 TCC 授权写入待 `AC14` 复核）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/EventKitBridgeService.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "EventKitBridgeTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac08 -v
done
```

- [x] AC09 · 混合分层屏幕感知（自窗口排除 + Vision OCR + `gemini-4-hydrogen` 自动/按需升格）与零落盘双层凭据脱敏
  - **映射规则**：R10
  - **验证方式**：运行 Swift `ScreenPerceptionAndRedactionTests` 与 Python `suite_task10_pet_bridge.py` `test_ac09_*`：验证 `SCContentFilter` 排除 `com.megumin.desktop-pet` 自身窗口；用合成中英日文本帧与低文字高帧差图像测试 `64×36` `frame_diff_score`、Apple Vision `VNRecognizeTextRequest` OCR 提取、三类升格条件（创意/游戏/影音 App、`< 35` 字 + `frame_diff_score >= 0.18`、SSE `screen_capture_requested` -> `POST /api/perception/screen_frame`）专门路由 `gemini-4-hydrogen`（`thinkingLevel="LOW"`）；注入 `sk-*`、`AIza*`、`Bearer`、PEM、`*_API_KEY=` 与高熵串验证 Swift + Python 双层脱敏 `0` 明文泄露、磁盘 `0` 截图文件残留、可配置 `excludedBundleIds` 与无录屏权限优雅降级。
  - **执行环境与前置条件**：`T10-07` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Swift `ScreenPerceptionAndRedactionTests` 与双 Python `test_ac09_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `ScreenPerceptionAndRedactionTests` **`8/8 passed`**（`0.212s`）、`PerceptionProactiveAndHabitTests` **`1/1 passed`**；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac09_screen_perception_frame_vision_and_redaction` 均 `ok`（3 帧 300s 环、`screen_frame` 匹配与离线/`L0` 零等待跳过、`gemini-4-hydrogen:generateContent` `thinkingLevel="LOW"` 桩路由、6 类凭据零泄露、零截图落盘）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/SecretRedactor.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "ScreenPerceptionAndRedactionTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac09 -v
done
```

- [x] AC10 · `L0`–`L3` 四档看屏/陪玩频率模式、全屏音画默认策略与 `L3` 严苛 `Drop-on-Busy` 防插嘴门控
  - **映射规则**：R11
  - **验证方式**：运行 Swift `WatchTierStateMachineTests` 与 Python `suite_task10_pet_bridge.py` `test_ac10_*`：验证 `L0` 零捕屏零主动请求、`L1` `15~20 min` 纯文字冷却不自动传图（用户开口要求时正常抓帧）、`L2` 默认 `8~15 min` 混合升格且全屏视频/游戏默认 `silent_bubble` 可配、`L3` `25~45s` 高频视觉点评且全屏游戏默认 `allow_voice` 可切静默；在 TTS 正在说话、流式回复进行中、`pending_l2_confirm` 挂起、`user_typing == true`、刚交互 `< 12s` 五类繁忙态下触发 `L3` 事件，验证本地与服务端 `100%` 执行 `Drop-on-Busy` 丢弃零插嘴、零积压。
  - **执行环境与前置条件**：`T10-07` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Swift `WatchTierStateMachineTests` 与双 Python `test_ac10_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `WatchTierStateMachineTests` **`5/5 passed`**（`0.007s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac10_watch_tiers_fullscreen_policy_and_drop_on_busy` 均 `ok`（`L0` 拒收回收 `screen_auto`、`L2`/`L3` 全屏 `video`/`game` 策略与翻转、5 类繁忙态 `Drop-on-Busy` 且保留 `paste` 附件）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "WatchTierStateMachineTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac10 -v
done
```

- [x] AC11 · 五类事件驱动主动吐槽、红魔人设气泡演出与 `active_proactive_context`（TTL `120s`）零滑窗污染按需缝合
  - **映射规则**：R12
  - **验证方式**：运行 Swift `ProactiveEventDetectorsTests` 与 Python `suite_task10_pet_bridge.py` `test_ac11_*`：逐一触发 `scene_switch`、`long_focus_or_stuck`、`late_night`、`welcome_back`、`visual_change` 五类事件上报 `POST /api/proactive/trigger`；验证（A）用户未理会时气泡 `6s` 自动淡出且超过 `120s` TTL 后 `dialogue_turns` 与 `memory_turn_archive` 新增行数为 `0`（`25` 轮真实对话零冲刷）；（B）用户点击气泡或 `120s` 内带 `proactive_reply_to_id` 回复时，服务端将该吐槽与回复成对无缝缝合入正式多轮历史落盘。
  - **执行环境与前置条件**：`T10-07` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Swift `ProactiveEventDetectorsTests` 与双 Python `test_ac11_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `ProactiveEventDetectorsTests` **`5/5 passed`**（`0.008s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac11_five_events_ttl_stitching_and_frontend_fade` 均 `ok`（5 类事件、超 `120s` TTL 零写 `dialogue_turns`/`memory_turn_archive`、`120s` 内回复 `dialogue_turns +2` 缝合、`jsc` 验证 `6s` 淡出保留 `activeProactiveId` 与过期/显式关闭清理）；CDP `task-283` 实测 `pro_261d34eacff5e89d` `9.6s` 自动淡出（`n0=3 -> n1=3 -> n2=5`）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`、`/tmp/v_t10_e2e_report.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "ProactiveEventDetectorsTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac11 -v
done
```

- [x] AC12 · 跨会话抽象长期习惯提炼与 `memory_consolidator.upsert_habit_hint` 四重安全门（`pinned == 1` 豁免 + `memory_epoch` CAS）
  - **映射规则**：R13
  - **验证方式**：运行 Swift `HabitDigestAggregatorTests` 与 Python `suite_task10_pet_bridge.py` `test_ac12_*`：验证短暂偶然打开应用零误报，跨 `>= 3` 时段或累计 `>= 45 min` 稳定规律提炼为 `<= 80` 字单行抽象描述上报 `POST /api/memory/habit_hint`（标准 `"items"` 键与 `"habits"` 兼容别名）；验证服务端 `upsert_habit_hint` 以 ASCII 正则 `^[a-z0-9_]{2,40}\Z` 拒绝中文/非法 `topic_slug`、拦截凭据（`400 SECRET_REJECTED`）、以单位置参数 `_is_canon_persona_poison` 拦截人设投毒（`400 INVALID_MEMORY_KEY`）、拒绝多行 OCR 流水、对已 `pinned == 1` 条目 `100%` 豁免不覆盖，并以 `category="habit"`、`profile_key="habit:screen:<topic_slug>"`、`source_turn_range="habit_obs"`、`memory_epoch += 1` CAS 写入 `memory_core_profile`，维持 `memory_ltm.sqlite3` 精确 `7` 表。
  - **执行环境与前置条件**：`T10-02`、`T10-07` 完成；离线双 Python + `DEVELOPER_DIR` `swift test`。
  - **预期输出**：Swift `HabitDigestAggregatorTests` 与双 Python `test_ac12_*` 全部通过。
  - **实测日期与结果**：`2026-12-15` 通过：最终 `b3` `swift test` 中 `HabitDigestAggregatorTests` **`4/4 passed`**（`0.003s`）；双 Python `3.12.14` / `3.14.6` `suite_task10_pet_bridge.py::test_ac12_habit_hint_guards_pinned_exemption_and_epoch` 均 `ok`（`"items"`/`"habits"` 别名、非 ASCII `400`、凭据 `400 SECRET_REJECTED`、人设投毒 `400 INVALID_MEMORY_KEY`、多行/`>120` 字 `400`、`pinned==1` 豁免、`memory_epoch` 递增、`memory_ltm.sqlite3` 精确 `7` 表）。
  - **证据路径**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/HabitDigestAggregator.swift`、`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "HabitDigestAggregatorTests"
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task10_pet_bridge.py' -k ac12 -v
done
```

- [x] AC13 · 全量离线回归（Swift 原生测试 + 双 Python `233` 既有单测零改动 + `suite_task9` + `suite_task10` + `8/8` 裸 `jsc -m` + 正式库零污染）
  - **映射规则**：R02, R14
  - **验证方式**：记录测试前后正式 `data/memory.sqlite3` 与 `data/memory_ltm.sqlite3` 哈希；执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`、双 Python（`3.12.14` 与 `3.14.6`）下 `14` 份 `tests/test_*.py`（核验精确 `233` 用例全绿且文件 SHA-256 零改动）、双 Python 下 `suite_task9_agent_brain.py` 与 `suite_task10_pet_bridge.py`、以及 `8` 个 `js/*.js` 裸 `jsc -m`；复核测试后正式双库哈希与表数零变化。
  - **执行环境与前置条件**：`T10-01`–`T10-08` 全部完成；宿主机离线环境。
  - **预期输出**：全部测试套件退出码 `0`（`0` 失败、`0` 跳过），测试前后正式数据库 SHA-256 100% 一致。
  - **实测日期与结果**：`2026-12-15` 通过：合计 **`638/638 OK`**（`0` 失败、`0` 错误、`0` 跳过、`0` 编译告警）——最终 `b3` Swift **`74/74`**（`14/14` 类，`2.732s`）；Python `3.12.14` `test_*.py` **`233/233`**（`66.140s`）+ `suite_task9` **`39/39`**（`26.010s` 含 `suite_task10`）+ `b3` 复跑 `suite_task10` **`10/10`**（`1.306s`）；Python `3.14.6` `test_*.py` **`233/233`**（`65.094s`）+ `suite_task9` **`39/39`**（`25.939s` 含 `suite_task10`）+ `b3` 复跑 `suite_task10` **`10/10`**（`1.227s`）；`8/8` 裸 `jsc -m` 全绿（`BARE_JSC_M_OK=8`）；`14` 份 `test_*.py` 零字节改动；测试前后正式三库文件与逻辑哈希一致（`memory.sqlite3` `a841806d...`/`52dff67e2c289736`、`memory_ltm.sqlite3` `9213b631...`/`a76038ddca1cfe4b`、`agent_state.sqlite3` `c1992eb0...`/`f804fa96d955da55`）。
  - **证据路径**：`Megumin_Desktop_Pet/Tests/`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`、`/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_legacy_py{312,314}.log`、`/tmp/v_t10_suite_py{312,314}.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [ ] AC14 · 宿主机独立端口 `:8791` 隔离三库 `MeguminDesktopPet.app` + Chrome `1440×900` 零停机双端真机 E2E 与外部生产进程零误伤验收
  - **映射规则**：R15
  - **验证方式**：按 [runbook.md](runbook.md) §3–§5 规程，全程零中断在线生产 `:8790`（PID `89285`）并复用常驻 `:18761`（PID `42204`）MLX `8bit` Worker 热显存，在独立端口 **`:8791`** + `/tmp/megumin_task10_e2e.sqlite3` 隔离三库启动验证网关，以 `MEGUMIN_STUDIO_PORT=8791` 运行 `MeguminDesktopPet.app` 与 Chrome `1440×900` `http://127.0.0.1:8791/` 工作台：实测透明全身像、像素穿透与本体点击/拖拽/三重缩放、全屏 Space 上方置顶与中日文输入法选词、框选区域截图交 `gemini-4-hydrogen` 看图、右键 `8` 项菜单与菜单栏 `380ms` 微闪指示灯、双端 L2 `[允许]/[拒绝]` 同步与 `audio_owner` 单活发声、EventKit 系统日历/提醒真实授权读写（创建/更新/完成/删除）、`L0..L3` 四档看屏与主动吐槽淡出/点击续聊、退出桌宠不误杀外部 `:8791`/`:8790`/`:18761`；最后清理 `:8791` 隔离实例并核验在线生产 `:8790`/`:18761` 与正式双库零污染。
  - **执行环境与前置条件**：宿主机 macOS 26 图形桌面环境，`.env` 含有效 API 密钥且已按 [runbook.md](runbook.md) §2 完成 TCC 授权。
  - **预期输出**：真机全链路交互零错误、磁盘 `0` 截图落盘、日志 `0` 凭据泄露，恢复后生产 `:8790` 与 `:18761` 在线且正式双库 `logical_sha256` 与表数零污染。
  - **实测日期与结果**：`2026-12-15` **部分通过（保持 `- [ ]`）**。
    - **已实测通过的 `:8791` 自动化 E2E 与实机探针**：`task-283` 30 项中原始 `29/30`、剔除 `real_gemini_hydrogen_vision` 降级假阳性后 **实际有效 `28/30`**（含 `:8790` PID `25114` 免重启热提供 `T10-02`、敏感路径 `:8790` `6/6`/`:8791` `5/5` `404`、`pet-main: 1` / `pet-main-native: 1` 零互踢环、Chrome `1440×900` `overlapPx2=0` & `420×630` 透明全身 `96×144` `1728B` `nonZeroCount=3715` `fallbackUsed=false` & 双窗 `0/0/0` 错误、IME `keyCode=229` 守卫与换装同步、框选内存 PNG 预览 `POST /api/attachments/stage 200` `1339B`、`POST /api/chat/stream` `64KB` `400`、双端 L2 审批收起 `30.9ms`/`31.2ms`、`audio_owner` 双通道 `409`、四档全屏策略、`late_night` 主动吐槽 `9.6s` 淡出 `n0=3->n1=3->n2=5`、`habit_hint` 安全门与 `7` 表 LTM、单实例锁 `second_rc=0` `0.058s`、`:8791` 日志实录 `POST /api/perception/screen 200` 与 `POST /api/bridge/eventkit/{sync,callback} 200`、`0` 截图残留、`0` 日志密钥泄露）；`task-303` 探针确认 `-megumin.pet.alwaysOnTop YES` 下 `window_id=10268` `layer == 25`、`420×630` `onscreen=true`（默认运行为 `layer=0` 系宿主机 `UserDefaults` 持久化 `megumin.pet.alwaysOnTop = 0` 所致）；最终 `b3` `task-344` 实测 `SIGTERM`（`rc=0`, `8.65ms`）与 `SIGINT`（`rc=0`, `8.84ms`）优雅退出且单实例 `flock` 干净释放，外部 `:8791 [51809]`、`:8790 [25114]`、`:18761 [42204]` 零误杀；`4/4` 刷新截图（`02`–`05`）目视复核通过；清理后 `:8791` 无残留、正式三库 `4+7+4` 字节与逻辑哈希零 E2E 污染（注：`b3` 相对 `b2` 仅改 `PetAppDelegate.swift`，CDP 30 项与 `layer == 25` 沿用 `b2` 证据；`POST /api/perception/screen_frame` 已在离线 `suite_task10_pet_bridge.py::test_ac09` 验证）。
    - **以下 `3` 项子项仍待复核（`计划，未执行`）**：
      1. **上游 `gemini-4-hydrogen` 实时看图在线调用**：`task-303` 直连探针实测 `VISION_NET_ERROR` 超时（`http_status=null`，`key_present=true`，系统代理 `urllib_getproxies_keys=["http","https"]`，`18824ms` @ `18s` / `26750ms` @ `25s`；`agent_brain.py`/`llm_client.py`/`config/llm_config.json` 与 Task 9.5 基线字节一致；离线桩路由与降级兜底已在 `suite_task10::test_ac09/ac11` 通过）。待上游网络/代理恢复后在宿主机复测。
      2. **macOS 原生 EventKit 日历/提醒事项 TCC 真实授权读写**：ad-hoc 签名下 `calendar_auth`/`reminders_auth` 均为 `not_determined`，本次已实测 `.app` 接收 SSE 并回传 `POST /api/bridge/eventkit/callback 200` 平稳回退 `agent_todos`；全套 CRUD 已在 `EventKitBridgeTests`（`7/7`）与 `suite_task10::test_ac08` 覆盖，真实日历/提醒写入待授权后本机复核。
      3. **交互式 WindowServer 桌面人工体感与原生窗截屏**：空白穿透手感、`⌥+滚轮`/触控板双指捏合/8 手柄拖拽、全屏 Space 不跳变、中日文 IME 候选窗实打、`NSOpenPanel` 弹窗及 `screencapture -l` 截屏（`task-303` 实测 `capture_blocked_by_tcc`，`window_id=10268`，`rc=1`），待授予录屏权限后由用户本机人工复核（离线 `PanelAndAlphaHitTests` 家族 `13/13`、`MenuStatusBarAndRegionCaptureTests` 家族 `15/15` 与 CDP 掩码/IME `keyCode=229`/框选预览已全部通过）。
  - **证据路径**：[runbook.md](runbook.md)、`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`、`/tmp/v_t10_e2e_report.json`、`/tmp/v_t10_probe_report.json`、`/tmp/v_t10_sigterm_report.json`、`/Users/aqua_night/.gemini/antigravity/brain/4de8fd7c-c69c-4768-a4a7-de382719c097/task10_e2e_0{2,3,4,5}_*.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'env_http=%{http_code}\n' 'http://127.0.0.1:8790/.env'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'agent_db_http=%{http_code}\n' 'http://127.0.0.1:8790/data/agent_state.sqlite3'
```

- [x] AC15 · 方案终审门禁、四级应急回滚沙盒演练与交接归档收口
  - **映射规则**：R16
  - **验证方式**：运行 `T10-00` 门禁及历史只读锚点校验脚本，按 [runbook.md](runbook.md) §6 在临时沙盒目录演练四级应急回滚流程（`L0` 闭眼停看屏 -> 退出并卸载原生 `.app` 登录项 -> 恢复 `task10_baseline/` `.bak` -> 恢复数据库热备），核验历史 `doc/task1`–`doc/task8` 与既有 `19` 份交接文档零改动。
  - **执行环境与前置条件**：`T10-09` 收尾阶段；只读门禁与 `/tmp` 隔离沙盒演练。
  - **预期输出**：`T10_00_AC00_PLAN_GATE_OK` 退出码 `0`，历史锚点与交接行 100% 完好。
  - **实测日期与结果**：`2026-12-15` 通过：四级隔离回滚演练（`/tmp/megumin_t10_rollback_drill`，完毕已删）`4/4` 全部通过（`DRILL_L1_L0_HOT_STOP_OK`、`DRILL_L2_UNREGISTER_AND_QUIT_SAFETY_OK`、`DRILL_L3_BASELINE_RESTORE_OK` `8/8` `0o644`、`DRILL_L4_DB_RESTORE_OK` `4`/`7` 表 `integrity_check=ok`）；已归档交接 [2026-12-15-task10-implemented.md](../handoffs/2026-12-15-task10-implemented.md) 并仅追加 `doc/handoffs/README.md` 末尾 `1` 行（既有 `27` 行字节 SHA-256 100% 不变）；`T10_00_GATE` 退出码 `0`（`readonly_anchors=100`、`handoff_rows=19`、`git_new_commits=0`）。
  - **证据路径**：`doc/task10/{spec,design,tasks,checklist,runbook}.md`、`doc/handoffs/2026-12-15-task10-implemented.md`、`doc/handoffs/README.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task10/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n", txt)
assert m, "missing T10_00_GATE"
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root), env=env)
raise SystemExit(r.returncode)
PY
```
