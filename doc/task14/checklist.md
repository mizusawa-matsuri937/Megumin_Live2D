# Task 14：惠惠桌宠 L4 实机哑火全链路根治、看屏菜单“双 L4 / L3+L4 同勾”重构与 L1–L3 按需看屏零编造防幻觉硬门禁 验收清单

本清单与 [spec.md](spec.md) 的 `AC00..AC10` 严格 `1:1` 同序且映射规则一致，配合 [design.md](design.md) 与 [tasks.md](tasks.md) 执行。当前处于 **已完成验收归档态（`2026-12-16`）**，全部 `11` 项 `AC00..AC10` 均已实测通过并勾选 `- [x]`。

- [x] AC00 四文件计划完整性、`133` 只读锚点、Xcode 26 工具链与十道计划门禁自检
  - **映射规则**：计划文件规范
  - **验证方式**：实跑 [tasks.md](tasks.md) 中 `T14_00_GATE` 及历史 `T13-00`..`T4-00` 共十道只读计划门禁脚本。
  - **执行环境与前置条件**：工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`，显式注入 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，全程只读不写业务文件。
  - **预期输出**：十道门禁全部退出码 `0`，末行打印 `ALL_10_PLAN_GATES_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：`T14_00_GATE`（`phase=implementation`, `readonly_anchors=133`, `handoff_rows=25`, `backups=19`, `unchecked_acs=0`, `git_new_commits=0`）及历史 `T13-00`..`T4-00` 十道门禁全部 `rc=0`，末行打印 `ALL_10_PLAN_GATES_OK`。
  - **证据路径**：[tasks.md](tasks.md)、[spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'AC00_ALL_10_GATES_PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"
gates = [
    ("doc/task14/tasks.md", "T14_00_GATE"),
    ("doc/task13/tasks.md", "T13_00_GATE"),
    ("doc/task12/tasks.md", "T12_00_GATE"),
    ("doc/task11/tasks.md", "T11_00_GATE"),
    ("doc/task10/tasks.md", "T10_00_GATE"),
    ("doc/task9/tasks.md", "T9_00_GATE"),
    ("doc/task8/tasks.md", "T8_00_GATE"),
    ("doc/task7/tasks.md", "T7_00_GATE"),
    ("doc/task6/tasks.md", "T6_00_GATE"),
    ("doc/task4/tasks.md", "PY"),
]
for rel, tag in gates:
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(rf"<<'{tag}'\n([\s\S]*?)\n{tag}\n", txt)
    assert m is not None, f"missing heredoc {tag} in {rel}"
    r = subprocess.run([py, "-"], input=m.group(1), env=env, text=True, capture_output=True)
    assert r.returncode == 0, f"{rel} ({tag}) failed:\n{r.stdout}\n{r.stderr}"
    print(f"PASS {rel}: {r.stdout.strip().splitlines()[-1]}")
print("ALL_10_PLAN_GATES_OK")
AC00_ALL_10_GATES_PY
```

- [x] AC01 `task14_baseline/` 只读备份、`133` 只读锚点、`realtime_hub.py < 800` 行与安全契约门禁
  - **映射规则**：R01, R02
  - **验证方式**：运行 `suite_task14_l4_watch_menu_and_antihallucination.py` 基线与硬锁契约用例，校验 `task14_baseline/manifest.sha256.json`（`>= 15` 份 `0o444` `.bak`，零 `.py`/零 `.env`）、`133` 处只读锚点、`realtime_hub.py < 800` 行、`48+23` 钩子、`23` 个 `#pet*` 静态 ID、`/data/*` 与 `/.env*` `404` 及正式三库只读 `4/7/4` 表。
  - **执行环境与前置条件**：已完成 `T14-01` 备份与 `T14-05` 测试套件落地。
  - **预期输出**：测试退出码 `0`，打印 `T14_AC01_HARDLOCKS_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `3.12.14` 与 `3.14.6` 实跑 `test_ac01_baseline_backups_133_anchors_and_security` 均 `rc=0`，打印 `T14_AC01_HARDLOCKS_OK <ver> hub_lines=799 anchors=133 backups=19`（`19` 份 `0o444` `.bak` 零 `.py`/零 `.env`、`133` 锚点 `0` 漂移、`realtime_hub.py` `799` 行、`8/8` `js/*.js` `jsc -m`、`48+23` 钩子、`23` 个 `#pet*` 静态 ID、`0` 禁用词、`/data/*` 与 `/.env*` 全 `404`、正式三库只读 `4/7/4` 表 `integrity=ok`）。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task14_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/suite_task14_l4_watch_menu_and_antihallucination.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac01_baseline_backups_133_anchors_and_security
```

- [x] AC02 「看屏模式」子菜单单 L4 归一化、分区 Header 与上下文化全屏策略（零双 L4、零 `✓ L3` + `✓ L4` 同勾）
  - **映射规则**：R03
  - **验证方式**：在 Swift `MenuStatusBarAndRegionCaptureTests`（宿主机与无头沙盒）及 Python `suite_task14` 中遍历 `L0..L4` 五档与 `captureDegraded=true/false`，核验右键与状态栏看屏子菜单已删除 `fs.allL4`、严格仅有 5 个 `L0..L4` 档位项且仅当前档位 `.on`，验证 `fs.video` 与 `fs.game` 在 `L4` 下为只读 `.on`、在 `L0` 下置灰 `.off`、在 `L2`/`L3` 下准确映射 `gameL2`/`gameL3`，以及权限降级时置顶出现打开系统录屏隐私页项。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python。
  - **预期输出**：测试全部 `rc=0`，任意档位下零双 L4、零跨档双勾。
  - **实测日期与结果**：`2026-12-16` 通过：宿主机 `swift test` 全量 `106/106 PASS`（含 `MenuStatusBarAndRegionCaptureTests`）与双 Python `suite_task14` `test_ac02_single_l4_menu_and_contextual_fullscreen_toggles` 均 `rc=0`；`fs.allL4`/`fs.gameL2`/`fs.gameL3` 已彻底移除，右键与状态栏统一 `includeFullscreenPolicy: true`，`L0..L4` 严格互斥单选，`fs.video`/`fs.game` 按档位准确映射且 `L4` 下只读 `.on`，`isCaptureDegraded` 置顶展示录屏权限跳转项。
  - **证据路径**：[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)、[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter MenuStatusBarAndRegionCaptureTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac02_single_l4_menu_and_contextual_fullscreen_toggles
```

- [x] AC03 构建签名稳固化、录屏 TCC `-3801` 真实预检、紫点防假闪与桌宠头顶权限强告警气泡
  - **映射规则**：R04
  - **验证方式**：校验 `build_app.sh` 签名身份选择逻辑；在 Swift XCTest 与 `jsc` 中测试无权限及 `CGPreflight=true` 但 `SCShareableContent` 抛 `-3801` 假阳性场景，验证 `probeLiveCapturePermission()` 准确识别失效、抓帧失败时 `flashCount == 0`、`ScreenPerceptionPayload` 携带 `capture_degraded=true, permission_denied=true`，且切入 `L4` 无权限时立即弹出桌宠头顶权限告警气泡而不被 `"⚡ L4 已开启"` 成功气泡覆盖。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python + `jsc`。
  - **预期输出**：测试全部 `rc=0`，`-3801` 被即时识别并弹出醒目权限告警气泡。
  - **实测日期与结果**：`2026-12-16` 通过：`bash -n build_app.sh` 与身份优先级（`MEGUMIN_CODESIGN_IDENTITY` -> `Apple Development` -> `Megumin Local Dev` -> ad-hoc）及 `TCC_HINT` 实测通过；宿主机 `swift test` `106/106 PASS`（含 `verifyAndRequestCapturePermission` 预检前失效 `10s` 缓存捕获 `<10s` `-3801` 撤销、`flashCount == 0`、`capture_degraded`/`permission_denied` 上报）；双 Python `suite_task14` `test_ac03` + 裸 `jsc` 验证 `screenPermissionAlert` `8000ms` 防覆盖气泡与拒权切档零 `"⚡ L4"` 假提示。
  - **证据路径**：[build_app.sh](../../Megumin_Desktop_Pet/scripts/build_app.sh)、[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PerceptionProactiveAndHabitTests|MenuStatusBarAndRegionCaptureTests"
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac03_tcc_live_probe_no_fake_flash_and_permission_alert_bubble
```

- [x] AC04 L1–L3 按需看屏确定性直通、`L2..L4` 默认抓真图、无权限 `0ms` 回包与【防伪造硬门禁】（零“高数习题集”幻觉）
  - **映射规则**：R05
  - **验证方式**：复现实机 `TURN 470..473`（预置“高数”历史后依次发送 `"你看看我正在干什么"`、`"看我的屏幕"`、`"现在再来看看屏幕"`、`"看看我桌面上有什么"`）及纯闲聊快车道对照集，验证① 显式看屏 `100%` 服务端直通抓屏（纯闲聊仍 `tools=None`，`10` 工具 JSON `<= 2700` 字），② `L2..L4` 缺省 `need_visual=True` 抓真图，③ 无权限时 Swift 立即回传 `SCREEN_PERMISSION_DENIED` 使后端 `< 100ms` 结束等待（免等 `3.5s`），返回 `can_see_screen_content=False` 并通过提示词硬禁令 + 输出防伪造二次校验守卫确保 `0%` 编造屏幕内容。
  - **执行环境与前置条件**：隔离测试实例 + Mock 连接池 + Swift `PerceptionProactiveAndHabitTests`。
  - **预期输出**：测试全部 `rc=0`，有图时准确回答画面内容，无权限/空画面时诚实告知看不到屏幕且绝不捏造“高数习题集”。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `suite_task14` `test_ac04` `rc=0`——`10` 工具 JSON `2,686` 字（`<= 2,700`），纯闲聊快车道 `0` 误触，`"帮我找一下桌面上昨天写的那份季度报告"` `<= 4` 工具；`TURN 470..473` 语料 `100%` 直通 `read_screen_context`（跳过 Pass 1），`L2..L4` 缺省 `need_visual=True`，原生 `ok:false` `SCREEN_PERMISSION_DENIED` `< 0.5s` 唤醒且 `< 15s` 缓存 `0ms` 短路（含异常/非有限时间戳校验）；伪造输出（含 `"高数习题集"`、模糊猜测/让步/裸 `截图`/`权限` 与纯日语绕过共 `6` 组）均在输出与 SQLite 持久化前替换为诚实提示，诚实回复原样透传。透明兼容口径：为不改动 `133` 处只读锚点中 `suite_task9_agent_brain.py:1892,1903`，仅对主动 `0ms` `visual_skipped`（`no_online_pet` / `screen_mode_l0`）保留 `ok: True`，全部真实致盲失败严格 `ok: False`，且全部致盲路径（含该两条）统一强制 `can_see_screen_content: False`、`tool_status="degraded"`、`_SCREEN_BLIND_ANTI_HALLUCINATION_GATE` 与 `_guard_screen_blind_segments`。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac04_on_demand_screen_watch_default_visual_fast_fail_and_anti_hallucination_gate
```

- [x] AC05 多端音频租约仲裁：桌宠 `pet-main` 主动吐槽优先路由、禁 `pet-main-native` 占租约与关窗彻底释放
  - **映射规则**：R06
  - **验证方式**：在 Python `suite_task14` 与 Swift `BackendSupervisorAndLeaseTests` 中模拟 `pet-main`、`pet-main-native` 与浏览器 `studio-xxxx` 同时在线且 `studio-xxxx` 持有活跃租约时触发 `screen_proactive`，验证 `audio_target_client_id == "pet-main"`；测试租约过期后 `pet-main-native` 重连不获租约、开启 `L4` 主动为 `"pet-main"` 获取租约、`fetchSyncState` 释放误占租约及独立工作台关窗后 `window.contentView == nil`。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python。
  - **预期输出**：测试全部 `rc=0`，桌宠看屏吐槽音频 `100%` 路由至 `"pet-main"`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `suite_task14` `test_ac05` 与宿主机 `swift test`（含 `BackendSupervisorAndLeaseTests`）均 `rc=0`；`studio-*` 持租约且 `pet-main` 在线时 `screen_proactive` `100%` 切给 `pet-main` 并推进 `lease_epoch`（先播 `audio_lease_changed`），无桌宠时 `studio-*` 保持租约；过期重连/`epoch > 0`/释放移交/主动目标均排除 `pet-main-native`；`fetchSyncState` 调用 `handleObservedLease`，`windowWillClose` 清空 `contentView = nil`。透明兼容口径：为不改动只读锚点 `suite_task10_pet_bridge.py:1204-1209`，采用 4 点 Plan A 冷启动守卫——仅当 `not _owner_client_id and _lease_epoch == 0 and len(_subscribers) == 1` 时允许 `pet-main-native` 初始占租约（随即由 `handleObservedLease` 释放），任一非原生客户端连入立即让位，且绝不成为 `audio_target_client_id`。
  - **证据路径**：[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、[BackendSupervisor.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/BackendSupervisor.swift)、[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter BackendSupervisorAndLeaseTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac05_pet_priority_audio_lease_and_no_native_lease_hijack
```

- [x] AC06 L4 连拍防死锁加固：`30s` 触发超时、焦点归还与自身排除、重点自愈、`45s` 播音看门狗及前端 `allowCreate: true` / `'error'` 态自愈
  - **映射规则**：R07
  - **验证方式**：在 Swift XCTest 与裸 `jsc` 中测试 `/api/proactive/trigger` `14s` 慢响应在 `30.0s` 超时下正常成功、弹窗焦点归还与 `com.megumin.desktop-pet` 自身排除、已在 `.L4` 重点菜单免弹框清退避重拍、WebView 导航复位与 `45.0s` 播音看门狗自动解锁，以及 `ensurePetAudioContextAwakeForSpeech`（`allowCreate: true`）与 `dialogueController.state === 'error'` 自动复位为 `'idle'`。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python + `jsc`。
  - **预期输出**：测试全部 `rc=0`，零超时腰斩、零误采自身、零永久 busy 或 `'error'` 锁死。
  - **实测日期与结果**：`2026-12-16` 通过：宿主机 `swift test` `106/106 PASS` 与双 Python `suite_task14` `test_ac06`（含真实 `js/dialogue-controller.js` `jsc -m` `ingestSseEvent` 集成测试）均 `rc=0`；验证 `30.0s` 超时、`45.0s` 看门狗与延迟 `audioPlaying: false` 解锁、焦点归还与自身 `com.megumin.desktop-pet` 回退、`nudgeSuperModeNow()`、导航复位、`unlockAudio({ allowCreate: true })`、空闲 `'error'` 自愈复位（有活跃回合保持 `'error'`）及受阻播音气泡失败后可重试恢复。
  - **证据路径**：[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)、[PetWebBridge.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PerceptionProactiveAndHabitTests|PanelAndAlphaHitTests"
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac06_l4_resilience_watchdog_focus_restore_and_frontend_self_heal
```

- [x] AC07 多模态思考预算防 `MAX_TOKENS` 截断、单通失败回退两步链路、透传 `VISION_NET_ERROR` 与零脏 `visual_gist`（保持 `80%+` 省 Token 基准）
  - **映射规则**：R08
  - **验证方式**：测试 `gemini_hydrogen`/`gemini_flash` 单通与 `proactive_compact` 的 `maxOutputTokens` 思考预算余量、单通失败自动回退两步视觉+对话链路产出有据台词、首帧视觉失败透传 `VISION_NET_ERROR` 且 `visual_gist == ""` 不污染 `45s` `reuse_last_vision`，并运行 `suite_task13` `test_ac08_eleven_images_plus_one_chat_token_reduction_benchmark` 确认省 Token 指标不退化。
  - **执行环境与前置条件**：双 Python + 隔离测试实例。
  - **预期输出**：测试全部 `rc=0`，零思考截断、零脏 `visual_gist`，且 `11图+1对话` 原始 `>= 65%` / 等效计费 `>= 80%` 省 Token 基准继续通过。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `suite_task14` `test_ac07` 与 `suite_task13` `test_ac08` 均 `rc=0`——验证 Hydrogen 单通 `1024`/Flash `640`、`proactive_compact` Hydrogen `640`/Flash `384`、主动对话 Gemini `768`/DeepSeek `384`；HTTP `500`/`MAX_TOKENS` 截断/异常均保留内存暂存图回退两步链路且脱敏日志零密钥/base64 泄露；首帧 `VISION_NET_ERROR` 透传顶层 JSON 且 `visual_gist == ""`（不污染后续 `reuse_last_vision`）；`11图+1对话` 基准继续达成 DeepSeek 原始 `-74.0%`/计费 `-84.8%`、Gemini 原始 `-73.5%`/计费 `-84.3%`。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[suite_task13_perf_token_and_l4_voice.py](../../Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac07_thinking_token_headroom_single_pass_fallback_and_clean_visual_gist Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac08_eleven_images_plus_one_chat_token_reduction_benchmark
```

- [x] AC08 三端状态机综合联调回归（菜单乐观同步、`L4 <-> 专注静音`、多端租约抢占恢复、有权限/无权限切换）
  - **映射规则**：R03, R05, R06, R07
  - **验证方式**：通过裸 `jsc` + Python + Swift 联合验证菜单乐观同步、多端租约动态恢复、错误态自愈与有权限/无权限看屏切换闭环。
  - **执行环境与前置条件**：macOS `jsc` + 双 Python + Swift XCTest。
  - **预期输出**：全部跨端一致性断言 `rc=0`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `3.12.14` / `3.14.6` `suite_task14` `test_ac08_cross_end_state_machine_and_recovery_integration` 均 `rc=0`——验证 `L4 <-> silent_bubble` 互锁、租约抢占与断连恢复、权限拒绝到 `>= 15s` 过期恢复抓帧，以及裸 `jsc` 拒权切档 -> 告警气泡抗远端回声覆盖 -> `'error'` 态自愈 -> 恢复切档唤醒音频全闭环。
  - **证据路径**：[index.html](../../Megumin_Live2D_Studio/index.html)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination.TestTask14L4WatchMenuAndAntiHallucination.test_ac08_cross_end_state_machine_and_recovery_integration
```

- [x] AC09 独立端口 `:8791` + `/tmp` 隔离三库真机 `MeguminDesktopPet.app` E2E 与正式三库零污染
  - **映射规则**：R02, R09
  - **验证方式**：重打包签名 `MeguminDesktopPet.app`，在 `:8791` + `/tmp` 隔离三库 + 独立 `MEGUMIN_USER_DEFAULTS_SUITE` 下执行真机 E2E（验证单 L4 菜单、`studio-*` 并存下 `L4` 语音目标 `100%` 归属 `pet-main`、按需看屏与防伪造硬门禁、`SIGTERM` 优雅退出），对比 E2E 前后 `:18761` PID 与正式三库 SHA-256。
  - **执行环境与前置条件**：宿主机 `macOS 26.5.1` GUI 会话，常驻 `:18761` 保持运行不中断。
  - **预期输出**：`:8791` 真机 E2E 全通并干净清理；`:18761` PID 未变；正式三库 SHA-256 零字节变化。
  - **实测日期与结果**：`2026-12-16` 通过：`build_app.sh` 重编签名 `MeguminDesktopPet.app`（`3,035,808B` `arm64` ad-hoc，`CDHash=9655e29cccf67cc58bf56e71a2ccd5677d8c374e`，`codesign --verify --deep --strict` `rc=0`）；在 `:8791`（PID `8207`）+ 临时隔离三库（macOS `TMPDIR` `megumin_t14_e2e_fivi62u_`）+ 空 `LLM_ENV_FILE` + `LLM_PROVIDER=mock` + `com.megumin.desktop-pet.task14-e2e` 下拉起真机 `MeguminDesktopPet`（PID `8211 != 96362`），`825.1ms` 连入 `pet-main` 与 `pet-main-native`；`studio-e2e-tab` 持租约下全屏视频 `L4` 触发 `accepted=True, should_speak=True, audio_target_client_id=pet-main, lease_epoch 3->4`；静态帧复用与释放移交均归属 `pet-main`；`L2` `permission_denied` 下 `POST /api/chat/stream` `"你看看我正在干什么"` **`4.9ms`** 快失败并输出 `tool_status=['running', 'degraded']`（透明说明：该步运行于 `LLM_PROVIDER=mock`，模型返回静态无画面断言问候语，伪造内容拦截替换由 `suite_task14` AC04 实证）；`SIGTERM` PID `8211` **`rc=0`（`10.4ms`）** 且 `:8791` 存活；E2E 前后 `:8790` PID `95627`、`:18761` PID `42204`、`96362` 与正式三库（含 `-wal`/`-shm`）逐字节零变化，临时目录与 `UserDefaults` 套件已清理。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
codesign --verify --deep --strict Megumin_Desktop_Pet/build/MeguminDesktopPet.app
lsof -nP -iTCP:8790 -iTCP:18761 -sTCP:LISTEN
```

- [x] AC10 双 Python + Swift 全量回归、在线 `:8790` 平滑热重载（保 `:18761` PID 不变）、十道门禁与第 `26` 份交接归档
  - **映射规则**：R02, R09, R10
  - **验证方式**：双 Python 全量运行 `14` 份 `test_*.py` 与 `suite_task{9,10,11,12,13,14}*.py`、宿主机 Swift XCTest 全套与 `8` 模块 `jsc -m`；平滑热重载在线 `:8790`（严保 `:18761` PID 不变）并验证 `/api/status` `200`；同步更新 [README.md](../../README.md)、[project-config.md](../project-config.md) 与 `doc/handoffs/` 第 `26` 行归档，复跑 `AC00` 十道计划门禁与 `git rev-list` 零新提交检查。
  - **执行环境与前置条件**：全部业务阶段 `T14-01..T14-07` 已完成。
  - **预期输出**：全部测试与十道门禁 `ALL_10_PLAN_GATES_OK` 退出码 `0`；在线 `:8790` 新代码已生效且 `:18761` PID 不变；`git` 基线 `1fcb5d8` 零新提交。
  - **实测日期与结果**：`2026-12-16` 通过：离线全量回归 **`730/730 OK`**（Python `3.12.14` `233+79=312` + Python `3.14.6` `233+79=312` + 宿主机 Swift `106/106`）、`8/8` 裸 `jsc -m` 全绿；经用户确认平滑热重载在线 `:8790`（`95627 -> 16938`，`GET /api/status` `200`，`:18761` PID `42204` 全程未变且 `load_time_s=2.46`，`/data/memory.sqlite3` 与 `/.env` 均 `404`，`/` 已服务新版 `healIdleErrorStateBeforeProactive` 与 `screenPermissionAlert`）；同步 `README.md`、`doc/project-config.md`、第 `26` 份交接 `doc/handoffs/2026-12-16-task14-implemented.md` 与 `doc/handoffs/README.md`；复跑十道门禁 `ALL_10_PLAN_GATES_OK`（`rc=0`），`133/133` 只读锚点与 `25` 条历史交接行零改动，`git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count == 0`。
  - **证据路径**：[README.md](../../README.md)、[project-config.md](../project-config.md)、[doc/handoffs/README.md](../handoffs/README.md)、`doc/handoffs/2026-12-16-task14-implemented.md`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | head -c 200 && echo
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:18761/health | head -c 200 && echo
```
