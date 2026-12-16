# Task 12：惠惠桌宠看图陪伴短时/长时记忆打通、L4 超级模式与边缘交互缺陷闭环 验收清单

本清单与 [spec.md](spec.md) 的 `AC00..AC11` 严格 `1:1` 同序且映射规则一致，配合 [design.md](design.md) 与 [tasks.md](tasks.md) 执行。当前处于 **实施验收收口态（Implemented & Verified，`2026-12-16`）**，全部 `12` 项 `AC00..AC11` 均已实测通过并勾选 `[x]`。

- [x] AC00 四文件计划完整性、`122` 只读锚点、Xcode 26 工具链与八道计划门禁自检
  - **映射规则**：计划文件规范
  - **验证方式**：实跑 [tasks.md](tasks.md) 中 `T12_00_GATE` 及历史 `T11-00`..`T4-00` 共八道只读计划门禁脚本。
  - **执行环境与前置条件**：工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`，显式注入 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，全程只读不写业务文件。
  - **预期输出**：八道门禁全部退出码 `0`，末行打印 `ALL_8_PLAN_GATES_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：`T12_00_AC00_PLAN_GATE_OK`（`phase=implementation`, `readonly_anchors=122`, `handoff_rows=23`, `unchecked_acs=0`, `backups=18`, `git_new_commits=0`）与历史 `T11-00`..`T4-00` 八道门禁全部 `rc=0`（`ALL_8_PLAN_GATES_OK`）。
  - **证据路径**：[tasks.md](tasks.md)、[spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'AC00_ALL_GATES_PY'
import pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
gates = [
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
    r = subprocess.run([py, "-"], input=m.group(1), text=True, capture_output=True)
    assert r.returncode == 0, f"{rel} ({tag}) failed:\n{r.stdout}\n{r.stderr}"
    print(f"PASS {rel}: {r.stdout.strip().splitlines()[-1]}")
print("ALL_8_PLAN_GATES_OK")
AC00_ALL_GATES_PY
```

- [x] AC01 `task12_baseline/` 只读备份、`122` 只读锚点、`realtime_hub.py < 800` 行与安全契约门禁
  - **映射规则**：R01, R02
  - **验证方式**：运行 `suite_task12_vision_memory_and_ux.py` 基线与安全契约用例，校验 `task12_baseline/manifest.sha256.json`（`>= 12` 份 `0o444` `.bak`，零 `.py`/零 `.env`）、`122` 锚点、`realtime_hub.py < 800` 行、`48+23` 钩子、`23` 个 `#pet*` 静态 ID、`/data/*` 与 `/.env*` `404` 及正式三库只读 `4/7/4` 表。
  - **执行环境与前置条件**：已完成 `T12-01` 备份与 `T12-05` 测试套件落地。
  - **预期输出**：测试退出码 `0`，打印 `T12_AC01_HARDLOCKS_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `3.12.14`/`3.14.6` 打印 `T12_AC01_HARDLOCKS_OK`（`hub_lines=788 < 800`、`18` 份 `0o444` `.bak`、`122` 锚点 `0` 漂移、`48+23` 钩子、`23` `#pet*` ID、`8/8` `jsc -m`、敏感路由全 `404`、正式三库 `4/7/4` 完好）。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task12_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac01_baseline_backups_hardlocks_and_security
```

- [x] AC02 看图/看屏主动吐槽短时记忆延续、`HydrogenVisionClient` 增量观察脉络与禁重复破冰寒暄
  - **映射规则**：R03
  - **验证方式**：在隔离测试环境中模拟同一球赛应用连续 `3` 次看图吐槽触发及 `1` 次 Busy 丢弃，核验 `prior_observations` 注入、`context_messages` + 轻量 LTM + `[近期连续看屏陪伴短时记忆]` 注入、重复“啊，在看足球吗？”开场前缀剥离守卫及未播发候选不入账。
  - **执行环境与前置条件**：临时隔离 SQLite 目录 + Mock 视觉/对话 HTTP 连接池，不读取 `.env`、不访问外网。
  - **预期输出**：测试退出码 `0`，连续看图第 2、3 句不再重复同场景破冰寒暄，被 Busy 丢弃条目不在滚动缓冲中。
  - **实测日期与结果**：`2026-12-16` 通过：`test_ac02_proactive_rolling_short_term_memory_and_anti_repeat` 在双 Python `3.12.14`/`3.14.6` 均 `ok`（第 2/3 帧注入 `<= 420` 字前序脉络、人设收到 `<= 6` 条历史 + LTM + 禁复读指令、`_dedup_proactive_opening` 剥离重复破冰前缀、Busy 丢弃候选 `0` 入账）。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、`Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac02_proactive_rolling_short_term_memory_and_anti_repeat
```

- [x] AC03 免点击气泡常规聊天自动共享近期看屏短时记忆、显式缝合去重与 `/api/memory/clear` 联动清空
  - **映射规则**：R04
  - **验证方式**：模拟连续 `2` 次看屏吐槽后不传 `proactive_reply_to_id` 直接调用 `/api/chat` 与 `/api/chat/stream`，断言 `dynamic_context` 自动携带 `[近期看屏主动陪伴记录]`；再验证传 `proactive_reply_to_id` 时无重复条目，以及 `POST /api/memory/clear` 清空滚动看屏缓冲与待归档批次。
  - **执行环境与前置条件**：进程内隔离 Studio 应用实例 + 临时 SQLite 三库。
  - **预期输出**：测试退出码 `0`，常规聊天与流式聊天均能无缝接续刚才的看图吐槽话题，清空后零残留。
  - **实测日期与结果**：`2026-12-16` 通过：`test_ac03_normal_chat_unstitched_proactive_bridge_and_clear` 双 Python 均 `ok`（`/api/chat` 与 `/api/chat/stream` 免点气泡自动桥接、显式 `proactive_reply_to_id` 零重复、`POST /api/memory/clear` 原子归零）。
  - **证据路径**：[server.py](../../Megumin_Live2D_Studio/server.py)、[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、`Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac03_normal_chat_unstitched_proactive_bridge_and_clear
```

- [x] AC04 看屏陪伴聚合沉淀 `memory_ltm.sqlite3` L1/L2 长时记忆且 `memory.sqlite3` `25` 轮对话零刷屏
  - **映射规则**：R05
  - **验证方式**：在预置 `10` 轮真实用户对话的临时三库中，连续触发 `18` 条 `L4` 看屏吐槽与 `1` 次跨应用切换并执行 LTM 睡眠整合，断言 `memory_turn_archive` 与 `memory_episodic` 成功沉淀陪伴记忆，同时 `memory.sqlite3` 原有 `10` 轮真实用户对话 `100%` 存活（连续未穿插用户发言的陪伴摘要 `<= 2` 轮）。
  - **执行环境与前置条件**：临时隔离三库（`memory.sqlite3`、`memory_ltm.sqlite3`、`agent_state.sqlite3`）。
  - **预期输出**：测试退出码 `0`，L1 FTS5 归档与 L2 情节记忆均可检索到看球陪伴经历，且 `10` 轮用户对话零丢失。
  - **实测日期与结果**：`2026-12-16` 通过：`test_ac04_proactive_episode_coalescing_ltm_and_25_turn_anti_flood` 双 Python 均 `ok`（归档 `>= 5` 批 `[桌面陪伴记忆:` 至 `memory_turn_archive`、L2 整合产出并召回 `ep_watch_football_t12`、`10/10` 真实对话存活、连续陪伴摘要精确封顶 `2` 轮）。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[memory_consolidator.py](../../Megumin_Live2D_Studio/memory_consolidator.py)、`Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac04_proactive_episode_coalescing_ltm_and_25_turn_anti_flood
```

- [x] AC05 `L4` 超级模式完结驱动极速连拍（零冷却/零静默窗/零帧差门槛）、单飞防抢断与 `3.0s` 错误退避
  - **映射规则**：R06
  - **验证方式**：运行 Swift `PerceptionProactiveAndHabitTests` 与 Python `suite_task12` `L4` 联调用例，验证 `frameDiff == 0.0` 连拍、静音 `0.35s` 即时续拍、`isSpeaking: true -> false` 落边即时续拍、`1.5s` 未起播兜底、`P0`/`user_typing`/`isSpeaking` 单飞让路以及 `VISION_NET_ERROR` `3.0s` 退避。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift 6.3 XCTest + 双 Python。
  - **预期输出**：Swift XCTest 与 Python 测试全部 `rc=0`。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `PerceptionProactiveAndHabitTests` 与双 Python `test_ac05_l4_super_mode_quiet_bypass_and_single_flight` 均 `rc=0`（`L4` 豁免 `12s` 静默窗/零帧差门槛、严格保留 `p0`/`p1`/`typing`/`audio` 互斥、`game_l3` 全屏策略复用、`L0` 立即冲刷）。
  - **证据路径**：[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)、[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PerceptionProactiveAndHabitTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac05_l4_super_mode_quiet_bypass_and_single_flight
```

- [x] AC06 每次点选 `L4` 超级模式必弹高耗 Token 确认提示、取消保持原档位、开启警示气泡与品紫状态点
  - **映射规则**：R07
  - **验证方式**：在 Swift `MenuStatusBarAndRegionCaptureTests` 中测试右键菜单与状态栏菜单重复点选 `L4` 的确认弹窗调用次数、点取消不切档、点确认切 `L4` 与品紫状态圆点；在 `suite_task12` 裸 `jsc` 中测试切入 `L4` 时弹出 `bubbleIsProactive == false` 的高耗 Token 警示气泡。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + macOS `jsc`。
  - **预期输出**：每次点选 `L4` 确认处理器均触发（无静默跳过），取消保持原档位，确认后圆点与警示气泡一致生效。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `MenuStatusBarAndRegionCaptureTests` 与双 Python 裸 `jsc` `test_ac06_l4_token_warning_bubble_and_non_proactive_click_guard` 均 `rc=0`（右键/状态栏每次必弹确认、`showsSuppressionButton == false`、品紫圆点、`5200ms` 非主动警示气泡且 SSE 回声零重复）。
  - **证据路径**：[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter MenuStatusBarAndRegionCaptureTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac06_l4_token_warning_bubble_and_non_proactive_click_guard
```

- [x] AC07 全尺寸（`160..720pt`）连续贴边零跳变与屏幕左右极限位置 `340px` 输入框/双卡零出屏裁切（`P1-A`）
  - **映射规则**：R08
  - **验证方式**：在 `PanelAndAlphaHitTests` 与 `suite_task12` 中遍历 `charW ∈ {160, 220, 363, 364, 365, 420, 720}pt` 左极与右极屏幕位置，断言人物可见双肩平滑贴边、`363 -> 364 -> 365pt` 跃变 `< 1.5pt`，且三张恒定尺寸卡片 `100%` 落在 `[screen.minX + 8, screen.maxX - 8]` 内。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + `jsc`。
  - **预期输出**：全尺寸贴边连续无空气垫，左右极限位置下 `发送`/`允许`/`🖼 图` 按钮 `0pt` 出屏。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `PanelAndAlphaHitTests` 与双 Python `test_ac07_edge_clamping_continuity_and_card_screen_containment` 均 `rc=0`（含独立审计增补的 `320pt` 窄屏断言；`363->364->365pt` `< 1.5pt` 连续，三卡 `0pt` 出屏，中心 `160×240` 保持 `364/102/182`）。
  - **证据路径**：[PetPanelController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift)、[style.css](../../Megumin_Live2D_Studio/style.css)、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PanelAndAlphaHitTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac07_edge_clamping_continuity_and_card_screen_containment
```

- [x] AC08 `AlphaHitMaskTracker` 实时 `liveStageRectOverride` 零延迟命中投影与拖拽松手零回弹（`P1-B`）
  - **映射规则**：R09
  - **验证方式**：在 `PanelAndAlphaHitTests` 中模拟 `420 -> 160pt` 缩放与重置默认大小后尚未收到新一帧 WebView `alphaMaskUpdate` 时调用 `evaluate`，以及模拟跨边界左键拖拽至 `.leftMouseUp` 测量释放前后坐标差。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest。
  - **预期输出**：同步阶段新舞台立即命中、旧舞台外部立即穿透；`.leftMouseUp` 释放前后坐标跳变 `0.0pt`。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `PanelAndAlphaHitTests` `rc=0`（`420->160pt` 同步 `0ms` 投影命中新舞台且穿透旧残区、左键拖拽至 `.leftMouseUp` 坐标跳变 `0.0pt`）。
  - **证据路径**：[AlphaHitMaskTracker.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift)、[PetPanelController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift)、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PanelAndAlphaHitTests
```

- [x] AC09 非主动瞬态气泡点击防串台（`P2-A`）与 `charH ∈ [778, 809]pt` 高度封顶双卡自动侧置零顶裁切（`P2-B`）
  - **映射规则**：R10
  - **验证方式**：① 在 `suite_task12` 裸 `jsc` 中验证收到主动吐槽 `pro_1` 后再弹出报错或 `L4` 警示气泡并点击 `#petBubbleCard`，`pendingProactiveReplyToId` 必须清空为 `null`；② 在 `PanelAndAlphaHitTests` 中验证 `visibleFrame.height = 949` 下 `charH ∈ {780, 795, 808}pt` 双脚贴底展开双卡时自动切至 `.sideLeft` / `.sideRight` 扩宽，顶部 `0px` 裁切。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + `jsc`。
  - **预期输出**：两项测试均退出码 `0`，零串台、零顶裁切。
  - **实测日期与结果**：`2026-12-16` 通过：`suite_task12::test_ac06`（裸 `jsc` 确认非主动气泡点击清零 `pendingProactiveReplyToId` 为 `null`）与 Swift `PanelAndAlphaHitTests`（`charH ∈ {780, 795, 808}pt` 自动侧置零顶裁切）均 `rc=0`。
  - **证据路径**：[index.html](../../Megumin_Live2D_Studio/index.html)、[PetPanelController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task12_vision_memory_and_ux.TestTask12VisionMemoryAndUx.test_ac06_l4_token_warning_bubble_and_non_proactive_click_guard
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PanelAndAlphaHitTests
```

- [x] AC10 独立端口 `:8791` + `/tmp` 隔离三库真机 `MeguminDesktopPet.app` E2E 与正式环境零扰动
  - **映射规则**：R02, R11
  - **验证方式**：重打包 `MeguminDesktopPet.app`，在 `:8791` + `/tmp` 隔离三库 + 独立 `MEGUMIN_USER_DEFAULTS_SUITE` 下运行端到端真机验收（连续看图吐槽记忆续接、免点气泡普通聊天接续看图记忆、`L4` 极速连拍与警示气泡、优雅 `SIGTERM` 退出），并在测试前后对比正式三库 SHA-256 及在线 `:8790`/`:18761` PID。
  - **执行环境与前置条件**：宿主机 `macOS 26.5.1` GUI 会话，在线 `:8790`（PID `25114`）与 `:18761`（PID `42204`）保持不动。
  - **预期输出**：`:8791` 真机 E2E 全绿通过并干净回收；`:8790` 与 `:18761` PID 未变且健康响应 `200`；正式三库 SHA-256 前后完全一致。
  - **实测日期与结果**：`2026-12-16` 通过：`BUILD_APP_OK`（`codesign --verify --deep --strict` `rc=0`, `2,807,248B`, SHA-256 `6071666c57007b67...`）；`:8791` 真机 E2E 全通（`takeSnapshot` 真透明、连续 3 帧 `IINA` 看图去复读、免点气泡聊天自动桥接、`L4` 6/6 连拍与 `L0` 归档、`SIGTERM 37.75ms` `rc=0` 零误杀）；`:8790` PID `25114` / `:18761` PID `42204` 全程存活，正式三库 SHA-256 零字节变化。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/health | head -c 200 && echo
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:18761/health | head -c 200 && echo
```

- [x] AC11 双 Python 全量回归（`233 + 39 + 10 + 6 + Task12`）、Swift XCTest、`8` 裸 `jsc -m`、八道门禁与文档归档收口（`P2-C`）
  - **映射规则**：R11, R12
  - **验证方式**：双 Python 全量运行 `14` 份 `test_*.py` 与 `suite_task{9,10,11,12}*.py`，运行全部 Swift XCTest 与 `8` 模块 `jsc -m`；核验 [README.md](../../README.md) 顶部与中部目录表同步更新、[project-config.md](../project-config.md) 与 `doc/handoffs/` 第 `24` 行归档落盘，最后复跑 `AC00` 八道门禁与 `git rev-list` 零新提交检查。
  - **执行环境与前置条件**：全部业务阶段 `T12-01..T12-07` 已完成。
  - **预期输出**：全部测试与八道门禁退出码 `0`，`git` 基线 `1fcb5d8` 零新提交。
  - **实测日期与结果**：`2026-12-16` 通过：离线全量回归 `682/682 OK`（Swift `92/92` + 双 Python `295×2` = `[233+39+10+6+7]×2`）、`8/8` 裸 `jsc -m` 与八道门禁 `ALL_8_PLAN_GATES_OK` 全绿；[README.md](../../README.md) 顶部与中部目录统计表（`P2-C`）、[project-config.md](../project-config.md) 与第 `24` 行交接索引同步完成；历史 `23` 份交接与 `122` 锚点零改动；`git rev-list 1fcb5d8..HEAD --count == 0`。
  - **证据路径**：[README.md](../../README.md)、[project-config.md](../project-config.md)、[doc/handoffs/README.md](../handoffs/README.md)、`doc/handoffs/2026-12-16-task12-implemented.md`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
```
