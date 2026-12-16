# Task 12：惠惠桌宠看图陪伴短时/长时记忆打通、L4 超级模式（极速连拍看图 + 高耗 Token 警示）与边缘交互缺陷闭环 规格说明

已完成看图主动吐槽记忆链路、看屏状态机及 Task 11 既有测试契约的只读核查，现交付 `doc/task12/` 四文件升级方案。

## 目标

在不破坏 Task 1–Task 11 已验收能力、在线生产服务（`:8790` PID `25114` 与 `:18761` PID `42204`）与 `122` 处只读 SHA-256 基线锚点的前提下，一次性完成三组核心升级与缺陷闭环：

1. **看图/看屏主动吐槽短时记忆连续性与长时记忆整合**：解决看屏模式每隔数十秒吐槽时前后失忆、反复以“啊，在看足球吗？”等破冰句开场，以及未点击气泡时吐槽与常规对话、长时记忆（LTM）完全割裂的问题；实现**连续看图增量观察**、**同伴续接禁复读**、**常规对话免点气泡自动共享近期看屏短时记忆**，以及**防刷屏聚合沉淀至 `memory_ltm.sqlite3` L1/L2 长时记忆**。
2. **新增 `L4` 超级模式（极速连拍看图）与每次开启高耗 Token 提示**：在 `L0`–`L3` 之上新增 `L4 · 超级模式（极速连拍看图）`，上一张画面处理完且吐槽播报（或静音气泡发送）刚结束即刻无缝连拍解析下一张画面，零冷却、零静默窗、零帧差门槛，同时严守用户 `P0` 对话与自身语音不抢断单飞保护；**每次**用户点选 `L4` 超级模式时均明确弹窗提醒该模式 Token 消耗极快，并在开启后弹出醒目高耗提示气泡与专属状态栏指示色。
3. **Task 11 Review 发现的 `5` 项边缘缺陷（`2 P1 + 3 P2`）全量闭环**：
   - 修复屏幕左右极限位置下 `340px` 输入框/`336px` 气泡与 `L2` 确认卡出屏裁切及 `charW = 364pt` 贴边跳变（`P1-A`）；
   - 修复 `AlphaHitMaskTracker` 读取异步滞后 `snap.stageRect` 导致的缩放/复位窗口期命中偏移及拖拽松手水平回弹（`P1-B`）；
   - 修复点击非主动报错/系统提示气泡（`bubbleIsProactive == false`）误绑定旧 `activeProactiveId` 串台（`P2-A`）；
   - 修复 `charH ∈ [778, 809]pt` 面板高度触及 `maxScreenH` 封顶且 `panelMinY < 0` 时双卡叠放顶部约 `20px` 裁切（`P2-B`）；
   - 修复 [README.md](../../README.md) 中部目录统计表与最新阶段/测试规模未同步问题（`P2-C`）。

## 范围

### 纳入范围（In Scope）

- **后端看屏短时记忆与长时记忆聚合闭环**（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)）：
  - 在 `AgentBrain` 内置线程安全 `ProactiveSessionMemory`（滚动窗口 `K = 8` 条，`TTL = 1800s`），仅在 `RealtimeHub` 实际播发 `proactive_utterance` 时入账，被 `Drop-on-Busy` 丢弃的候选绝不污染记忆；
  - 扩展 `HydrogenVisionClient.analyze_images(..., prior_observations=...)`，向 `gemini-4-hydrogen` 注入同会话近期 `<= 3` 条画面脉络，引导视觉模型聚焦增量进展（比分、动作、报错变化、镜头切换）而非重复定性宏观背景；
  - 升级 `AgentBrain.generate_proactive_segments`，注入 `SQLiteMemoryStore` 近期真实对话上下文、`LongTermMemoryConsolidator.build_turn_memory_context` 轻量长时记忆召回（`budget_chars = 600`，纯本地只读检索零额外网络开销）、`[近期连续看屏陪伴短时记忆]` 及**延续陪伴禁重复破冰铁律**，附带确定性开场复读检测与清洗守卫；
  - 升级 `server.py` `_prepare_chat_turn_context`，在用户常规 `/api/chat` 与 `/api/chat/stream` 回合自动注入 `1800s` 内近期未缝合看屏陪伴观察/吐槽摘录（与显式 `proactive_reply_to_id` 自动去重），并在 `/api/memory/clear` 时同步清空滚动看屏缓冲与待归档聚合器；
  - 新增 `ProactiveEpisodeCoalescer`，按 `(app_key, category)` 聚类连续未缝合看屏吐槽，满 `5` 条、应用/场景切换、切回 `L0`、静默 `>= 180s` 或显式冲刷时合并为 `[桌面陪伴记忆:...]` 摘要，写入 `consolidator.enqueue_turn_archive` 并异步触发 L1/L2 长时记忆睡眠整合；在不修改受锁 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py) 的前提下，将未穿插真实用户发言的连续陪伴摘要在 `memory.sqlite3` 中严格限制为最多 `2` 轮，保护 `25` 轮真实对话窗口零刷屏。
- **`L4` 超级模式（极速连拍看图）与每次开启高耗 Token 提示**（[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)、[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)、[PetAppDelegate.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)）：
  - `ScreenWatchMode` 新增 `.L4`（`"L4 · 超级模式（极速连拍看图）"`），后端 `VALID_SCREEN_MODES` 扩展为 `{"L0", "L1", "L2", "L3", "L4"}` 且保持 `realtime_hub.py < 800` 行；
  - `ScreenPerceptionEngine` 在 `.L4` 下绕过 `32s` 冷却、`12s` 回合后静默窗（`quietSeconds = 0.0`）与 `0.14` 帧差阈值，静音气泡模式下在上一帧吐槽请求返回后 `0.35s` 立即连拍下一帧，有声播报模式下在 `isSpeaking: true -> false` 播毕落边后 `0.15s`（或 `1.5s` 未起播兜底后）立即连拍下一帧，配 `1.5s` 看门狗轮询与 `3.0s` 错误退避，且严格让路用户 `P0` 对话、打字、待批 `L2` 与当前自身语音；
  - 原生右键菜单与顶部状态栏菜单**每次**点击 `L4 · 超级模式` 均弹出可注入确认告警（无“不再提示”跳过项，点“取消”保持原档位），确认开启或同步切入 `L4` 时桌宠弹出瞬态高耗 Token 警示气泡，状态栏圆点切换专属品紫色。
- **Task 11 Review 五项缺陷闭环与验证归档**（[PetPanelController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift)、[AlphaHitMaskTracker.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、`Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`、`Megumin_Desktop_Pet/Tests/`、[README.md](../../README.md)、[project-config.md](../project-config.md)、`doc/handoffs/`）。

### 排除范围（Out of Scope）

- 不引入任何第三方 Swift Package、Node/Electron/Rust 依赖或新增 Python `pip` 包；
- 不修改全部 `122` 处只读 SHA-256 锚点（含全部 `8` 份 `js/*.js` 模块、`14` 份 `tests/test_*.py`、`3` 份 `tests/suite_task{9,10,11}*.py`、`memory_store.py`、`rag_retriever.py`、`llm_client.py`、`persona.txt`、`emotion_map.json`、`doc/task1`–`doc/task11` 及既有 `23` 份交接文档）；
- 不录制或落盘保存用户屏幕原始视频流，看屏帧仍保持内存瞬态消费即焚与密钥脱敏；
- 不停止或重启在线生产 `:8790`（PID `25114`）与常驻 TTS `:18761`（PID `42204`），不污染正式三库。

## 规则

- R01 [工程红线/默认]：工具链、零新依赖与 `122` 处只读锚点门禁——所有 Swift/Xcode 命令必须显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（禁止 `sudo xcode-select`），双 Python 固定为 `3.12.14` 与 `3.14.6`，保持零第三方依赖；严禁修改 `122` 处 SHA-256 只读锚点（含全部 `8` 个 `js/*.js`、`14` 份 `tests/test_*.py`、`suite_task{9,10,11}*.py` 与 `memory_store.py`），实施前必须在 `Megumin_Live2D_Studio/data/backups/task12_baseline/` 建立全部待改文件 `0o444` `.bak` 只读备份与 `manifest.sha256.json`（零 `.py` 后缀、零 `.env`）；严格保留 `preserveDrawingBuffer: false`、`0.048s` 口型常数、`realtime_hub.py < 800` 行、`0` 禁用 DOM/动态执行词、`window.__MEGUMIN_STUDIO__` `48` 可枚举 + `23` 非枚举钩子及 `23` 个 `#pet*` 静态 DOM ID。
- R02 [工程红线/原需求]：凭据保密、在线生产进程与正式三库零写入隔离——严禁读取、打印或复制 `Megumin_Live2D_Studio/.env`，`/data/*` 与 `/.env*` 持续返回 HTTP `404`；严禁停止或重启在线 `:8790`（PID `25114`）与常驻 `:18761`（PID `42204`）；严禁向正式 `memory.sqlite3`（`4` 表）、`memory_ltm.sqlite3`（`7` 表）、`agent_state.sqlite3`（`4` 表）写入任何测试数据，真机 E2E 统一使用独立 `:8791`、`/tmp` 隔离三库与独立 `MEGUMIN_USER_DEFAULTS_SUITE`，并保留 `BackendSupervisor` 对 `.externalPreExisting` 零误杀与两阶段 `< 10ms` 优雅退出。
- R03 [用户核心诉求]：看图/看屏主动吐槽短时记忆连续性与禁重复破冰寒暄——`AgentBrain` 必须维护线程安全滚动看屏记忆缓冲（容量 `K = 8`，有效窗口 `1800s`，仅在 `RealtimeHub` 确认播发 `proactive_utterance` 时写入，被 Busy 丢弃的生成结果不入账）；视觉解析须向 `HydrogenVisionClient.analyze_images` 注入同会话近期 `<= 3` 条已观察画面脉络以聚焦增量进展，台词生成须向 `generate_proactive_segments` 注入近期真实对话（`<= 6` 条消息）、轻量长时记忆召回（`budget_chars = 600`）与 `[近期连续看屏陪伴短时记忆]` 延续指令及确定性开场去重守卫，确保同一连续活动（如看同一场球赛）后续吐槽顺着新进展自然接话，不再重复“啊，在看足球吗？”等已说过的破冰确认句。
- R04 [用户核心诉求]：看屏陪伴与常规对话短时记忆免点气泡无缝互通——当用户在看屏吐槽后 `1800s` 内未点击气泡而直接通过迷你输入框或 Studio 发起 `/api/chat`、`/api/chat/stream` 对话时，服务端须自动将近期 `<= 5` 条未缝合看屏观察与惠惠吐槽摘录注入 `dynamic_context`（对已通过 `proactive_reply_to_id` 显式缝合的条目自动去重）；执行 `/api/memory/clear` 时须原子清空滚动看屏缓冲与未冲刷的陪伴聚合批次。
- R05 [用户核心诉求]：看屏陪伴聚合沉淀长时记忆且防刷屏保护 `25` 轮对话窗口——连续未缝合的看屏主动吐槽须按 `(app_key, category)` 聚类聚合，在累计满 `5` 条、前台应用/类别切换、看屏模式切回 `L0`、静默超时 `>= 180s` 或显式冲刷时合并为去重 `[桌面陪伴记忆:...]` 情节摘要，经 `LongTermMemoryConsolidator.enqueue_turn_archive` 写入 `memory_turn_archive` 并遵循 `memory_clear_epoch` / `ltm_epoch` 触发 L1 FTS5 归档检索与 L2 `gemini-4-hydrogen` 长时记忆睡眠整合；在不修改受锁 `memory_store.py` 的前提下，未穿插真实用户发言期间连续写入 `memory.sqlite3` `dialogue_turns` 的陪伴摘要严格不超过 `2` 轮，确保高频看图（含 `L4` 超级模式）绝不冲刷用户的 `25` 轮真实对话历史。
- R06 [用户新功能诉求]：`L4` 超级模式（极速连拍看图）契约与完结驱动无缝连拍——`ScreenWatchMode` 与后端 `VALID_SCREEN_MODES` 新增 `L4`（全屏出声策略复用 `L3` 高活跃配置，`realtime_hub.py` 在 `L4` 下豁免 `12s` 回合后静默窗但保留 `p0_active`、`p1_active`、`user_typing`、`audio_playing` 互斥）；原生 `ScreenPerceptionEngine` 在 `.L4` 下豁免 `32s` 冷却、`12s` 静默窗与 `0.14` 帧差门槛（任意帧差均附带脱敏画面帧触发看图吐槽），在静音气泡模式下于上一轮触发完成后 `0.35s` 内立即启动下一帧连拍，在有声播报模式下于 `isSpeaking: true -> false` 播毕落边后 `0.15s` 内（或 `1.5s` 语音未起播兜底后）立即启动下一帧连拍，配 `1.5s` 看门狗轮询与 `3.0s` 异常/拒绝退避，全程单飞不自断语音、不抢占用户 `P0` 回合。
- R07 [用户新功能诉求]：每次点选 `L4` 超级模式必弹高耗 Token 风险确认与醒目状态提示——无论用户从桌宠右键菜单或顶部状态栏菜单**每次**点击 `L4 · 超级模式（极速连拍看图）`，均须通过可注入原生确认弹窗明确提示该模式“上一句结束立即连拍下一张、无冷却等待、Token 消耗极快”（不设“不再提示”跳过项；点“取消”则立即中止切换并保留原看屏档位，点确认才下发 `L4`）；每次成功进入 `L4`（含同步切入）时桌宠弹出瞬态高耗 Token 警示气泡，且顶部状态栏看屏指示圆点切换为专属品紫色以作持续提醒。
- R08 [Review 修复 P1-A]：全尺寸连续贴边横向钳位与恒定尺寸 UI 卡片屏幕内零裁切——`PetPanelGeometry.clampStageRect` 对 `160..720pt` 全部角色宽度统一按 `characterBounds` 连续钳位，彻底消除 `charW = 364pt` 处的横向贴边跳变与小尺寸肩部留白；`PetPanelController.computeViewportLayout` 取人物舞台与屏幕内 UI 安全包络并集计算面板横向范围，并将 UI 水平对齐中心钳位在面板屏幕可见子区间 `[visibleLeft + 178, visibleRight - 178]` 内，确保人物拖到屏幕最左/最右极限位置时 `340px` 输入框、`336px` 气泡与 `L2` 确认卡 `100%` 位于屏幕可见范围内、右侧操作按钮零裁切。
- R09 [Review 修复 P1-B]：`AlphaHitMaskTracker` 实时舞台矩形投影与拖拽全程平滑布局无松手跳变——`PetPanelController` 在每次缩放、复位、拖边或侧边气泡翻转更新 `characterStageFrame` 时同步刷新 `AlphaHitMaskTracker.liveStageRectOverride`，命中判定优先使用该实时几何覆盖异步滞后的 `snap.stageRect`，消除 `16~250ms` 掩码失步；左键拖拽人物移动期间实时平滑更新舞台/面板几何（仅在松手时落盘持久化），消除 `.leftMouseUp` 瞬间的水平回弹跳变。
- R10 [Review 修复 P2-A/P2-B]：非主动气泡点击防串台与 `maxScreenH` 封顶双卡防顶裁切——点击 `#petBubbleCard` 时仅当 `petViewState.bubbleIsProactive === true` 才允许绑定 `activeProactiveId`，点击报错或 `L4` 警示等非主动瞬态气泡时必须清空待回复 `proactive_reply_to_id` 横幅防串台；`PetPanelController.computeViewportLayout` 在校验 `.aboveHat` 头顶空间时必须同时核验受 `maxScreenH` 封顶与 `panelMinY` 影响后的面板内帽顶上方实际余量 `>= 228pt`，不足时（含 `charH ∈ [778, 809]pt` 区间）自动切换为 `.sideLeft` / `.sideRight` 侧置扩宽，确保双卡叠放顶部零裁切。
- R11 [验证红线]：跨端自动化测试矩阵、独立 `:8791` 真机 E2E 与零降级门禁——新增 `Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`（非 `test_*.py` 命名，纯标准库 + 裸 `jsc`）并扩展 `Megumin_Desktop_Pet/Tests/` XCTest 覆盖 `R03..R10`；全量通过 Swift XCTest、双 Python `14` 份既有 `test_*.py`（`233` 用例）+ `suite_task9`（`39`）+ `suite_task10`（`10`）+ `suite_task11`（`6`）+ `suite_task12`、`8` 模块裸 `jsc -m` 及独立 `:8791` 真机 E2E，严禁弱化或跳过既有断言。
- R12 [交付规范/Review 修复 P2-C]：文档同步与交接归档一致性——全部验收通过后同步更新 [README.md](../../README.md) 顶部当前阶段与中部目录统计表（补齐 `suite_task11_pet_ux.py`、`suite_task12_vision_memory_and_ux.py`、`doc/task11/`、`doc/task12/` 与最新 Swift XCTest 数量）、更新 [project-config.md](../project-config.md)，新增 `doc/handoffs/YYYY-MM-DD-task12-implemented.md` 并在 [doc/handoffs/README.md](../handoffs/README.md) 追加第 `24` 行索引；保持历史 `23` 份交接文档与索引行 SHA-256 零改动，未经明确授权严禁 `git commit` / `git push`。

## AC测试

| AC | Rule | Input | Expected result |
| --- | --- | --- | --- |
| AC00 | 计划文件规范 | 运行 `T12-00` 确定性门禁脚本校验 `doc/task12/{spec,design,tasks,checklist}.md` 四文件结构、`R01..R12 <-> AC00..AC11 <-> T12-00..T12-07` 映射、代码块语法（`zsh -n` / 双 Python `-W error::SyntaxWarning` / `jsc` / `DEVELOPER_DIR` `swiftc -parse` / Mermaid）、`122` 处只读 SHA-256 锚点、`23` 条历史交接索引与规划期业务文件零改动 | 退出码 `0`；`spec.md` 精确 5 个 H2；`checklist.md` 与 `spec.md` 的 `AC00..AC11` 1:1 同序同规则且规划期全部 `- [ ]`；仅 `T12-00` 勾选 `[x]`；打印 `T12_00_AC00_PLAN_GATE_OK` |
| AC01 | R01, R02 | 校验 `task12_baseline/` `0o444` `.bak` 只读备份与 `manifest.sha256.json`、`122` 处只读锚点 SHA-256、`realtime_hub.py < 800` 行、`8` 份 `js/*.js` 裸 `jsc -m`、`48+23` 钩子、`23` 个 `#pet*` 静态 ID、`0` 禁用 DOM/动态执行词、`/data/*` 与 `/.env*` `404`、正式三库只读 `4/7/4` 表及在线 `:8790`/`:18761` 存活 | 备份权限 `0o444` 且零 `.py`/零 `.env`；`122` 锚点 `0` 漂移；`realtime_hub.py < 800` 行；`48` 可枚举 + `23` 非枚举钩子与 `23` 静态 ID 精确匹配；敏感路径全 `404`；生产服务与三库零扰动 |
| AC02 | R03 | 在隔离环境下模拟同一球赛应用（如 `IINA`）连续 `3` 次看图主动吐槽触发（以及 `1` 次被 `p0_active` Busy 丢弃的候选），检查 `HydrogenVisionClient.analyze_images` 入参、`generate_proactive_segments` 的 `context_messages`/`dynamic_context` 与开场复读清洗守卫 | 第 2、3 次触发时 `analyze_images` 收到前序已观察画面脉络；人设 LLM 收到近期对话、轻量 LTM 与 `[近期连续看屏陪伴短时记忆]` 禁复读指令；若上游仍吐出与前序高度重复的“啊，在看足球吗？”破冰前缀则被确定性去重守卫剥离续接；被 Busy 丢弃的候选未写入滚动缓冲 |
| AC03 | R04 | 在连续 `2` 次看屏主动吐槽（用户未点击气泡、未传 `proactive_reply_to_id`）后直接调用 `/api/chat` 与 `/api/chat/stream` 询问“刚才那个球怎么看？”，再测试带 `proactive_reply_to_id` 时的去重及 `POST /api/memory/clear` 后的清空行为 | 未点气泡时普通聊天请求自动在 `dynamic_context` 携带 `[近期看屏主动陪伴记录]` 摘要且无重复注入；显式携带 `proactive_reply_to_id` 时不与自动摘录重复出现同一 `utterance_id`；执行 `/api/memory/clear` 后滚动看屏缓冲与待归档批次立即归零 |
| AC04 | R05 | 在隔离 SQLite 三库中先写入 `10` 轮真实用户对话，随后模拟 `L4` 连续产生 `18` 条看屏吐槽及 `1` 次场景切换（`IINA -> Xcode`）并触发 LTM 整合，检查 `memory.sqlite3` `dialogue_turns` 与 `memory_ltm.sqlite3` `memory_turn_archive` / `memory_episodic` | 连续看屏吐槽按满 `5` 条与场景切换自动聚合写入 `memory_turn_archive`（`>= 4` 条 `[桌面陪伴记忆:...]` 归档记录，FTS5 可检索且 L2 整合产出长期情节记忆）；`memory.sqlite3` 中原有 `10` 轮真实用户对话 `100%` 保留、未被刷屏挤出（未穿插用户发言期间连续写入 `dialogue_turns` 的陪伴摘要 `<= 2` 轮） |
| AC05 | R06 | 运行 Swift XCTest 与 Python 联调测试：验证 `.L4` 在 `frameDiff == 0.0`、`cooldown == 0`、`quietSeconds == 0` 下的极速连拍闭环——分别测试静音气泡模式（`0.35s` 即时续拍）、有声播报模式（`isSpeaking: true -> false` 落边后 `< 0.3s` 即时续拍与 `1.5s` 未起播兜底）、`P0`/`user_typing`/`isSpeaking` 期间单飞让路以及 `VISION_NET_ERROR` 后的 `3.0s` 退避 | `.L4` 零帧差照常附带脱敏画面帧触发吐槽；上一句静音气泡返回或语音播毕落边后无需等待 `32s` 冷却或 `12s` 静默窗即刻触发下一帧；`isSpeaking == true` 或 `P0` 活跃期间绝不抢发自断；网络报错后精确退避 `>= 3.0s` 不死循环空转 |
| AC06 | R07 | 在 `MenuStatusBarAndRegionCaptureTests` 与 `PetAppDelegate` 测试中分别从右键菜单与状态栏菜单多次点选 `context.screenMode.L4` / `status.screenMode.L4`（先点“取消”再点“开启”，切回 `L2` 后再次点 `L4`），并在 `jsc` 中验证切入 `L4` 时的桌宠警示气泡与状态栏圆点颜色 | **每次**点击 `L4` 均调用高耗 Token 确认处理器（无永久静默跳过）；点“取消”时档位保持原 `L2` 且不下发 `L4`；点确认后切换至 `L4`、状态栏圆点呈现专属品紫色，且桌宠弹出 `bubbleIsProactive == false` 的高耗 Token 瞬态警示气泡 |
| AC07 | R08 | 在 `1512×982` 屏幕几何下遍历 `charW ∈ {160, 220, 363, 364, 365, 420, 720}pt` 将人物拖至屏幕最左极限与最右极限，测量人物可见肩线贴边距离、`363 -> 364 -> 365pt` 位置连续性，以及 `#petMiniInputBar`（`340px`）、`#petBubbleCard`（`336px`）、`#petL2ConfirmBar`（`336px`）的屏幕全局坐标 | 全尺寸人物可见左右肩线均可平滑贴到屏幕边缘且 `363 -> 364 -> 365pt` 坐标跃变 `< 1.5pt`；任意极限位置下三张恒定尺寸卡片的屏幕 X 区间完全落在 `[screen.minX + 8, screen.maxX - 8]` 内，`发送`/`允许`/`🖼 图` 按钮 `0pt` 出屏裁切 |
| AC08 | R09 | 在缩放（`420 -> 160pt`）、重置默认大小及跨侧翻边界左键拖拽人物过程中，尚未收到 WebView 新一帧异步 `alphaMaskUpdate` 前立刻调用 `AlphaHitMaskTracker.evaluate` 测试新旧舞台区域，并测量拖拽移动至 `.leftMouseUp` 前后的窗口/人物屏幕坐标差 | `AlphaHitMaskTracker` 立即按同步 `liveStageRectOverride` 命中新舞台并穿透旧舞台残留区（`0ms` 等待异步 JS 回包）；拖拽释放 `.leftMouseUp` 瞬间人物与面板屏幕坐标 `0pt` 回弹跳变 |
| AC09 | R10 | ① 先收到一条主动吐槽 `pro_1`，随后弹出报错气泡（`"⚠️ 需要录屏权限"`）或 `L4` 警示气泡并点击 `#petBubbleCard`；② 在 `1512×982`（`visibleFrame.height = 949`）屏幕上将人物缩放到 `charH ∈ {780, 795, 808}pt` 且双脚贴底（`panelMinY < 0`），同时展开气泡与 `L2` 双卡（`topStackHeight = 210`） | ① 点击非主动气泡仅展开输入框，`dialogueController.pendingProactiveReplyToId` 为 `null`，绝不误绑 `pro_1`；② `charH ∈ [778, 809]pt` 时原生布局自动判定帽顶实际面板余量不足 `228pt` 并切至 `.sideLeft` / `.sideRight` 扩宽，双卡顶部 `y >= 10px` 零裁切 |
| AC10 | R02, R11 | 重新构建 `MeguminDesktopPet.app`，在独立端口 `:8791` + `/tmp` 隔离三库 + 独立 `MEGUMIN_USER_DEFAULTS_SUITE` 下启动真机桌宠 E2E：验证连续看图吐槽记忆不复读破冰句、免点气泡普通聊天接续看图记忆、`L4` 极速连拍与警示气泡、左右边缘 UI 零出屏及 `SIGTERM` `< 10ms` 优雅退出，随后核验在线 `:8790`/`:18761` 与正式三库 | `:8791` 真机端到端闭环全通过；`MeguminDesktopPet` `SIGTERM` `rc=0` 干净退出且回收隔离 `:8791`；在线生产 `:8790`（PID `25114`）与 `:18761`（PID `42204`）全程零中断，正式三库 SHA-256 零字节变化 |
| AC11 | R11, R12 | 双 Python 运行 `14` 份 `tests/test_*.py`（`233` 用例）+ `suite_task9`（`39`）+ `suite_task10`（`10`）+ `suite_task11`（`6`）+ `suite_task12`，运行 Swift XCTest 与 `8` 模块裸 `jsc -m`，更新 `README.md`（含中部目录统计表 `P2-C`）、`doc/project-config.md` 与 `doc/handoffs/` 第 `24` 行归档后复跑 `T12-00`..`T4-00` 八道门禁 | 双 Python 与 Swift XCTest、`8` 模块 `jsc -m`、八道计划门禁全部 `rc=0`；`README.md` 顶部与中部目录表统计一致；历史 `23` 份交接 SHA-256 零改动；`git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count == 0` |

## 假设

- **宿主机与工具链**：运行环境为 Apple Silicon `macOS 26.5.1`（`arm64`），已安装 `/Applications/Xcode.app`（`Xcode 26.6` / `Swift 6.3.3` / `MacOSX26.5.sdk`），双 Python 解释器 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）就绪可用。
- **在线服务与独立验收并存**：当前生产 Studio `:8790`（PID `25114`）运行的是启动时加载的内存旧代码，Task 12 实施与验收全程在独立 `:8791` + `/tmp` 隔离三库完成验证，绝不擅自重启 `:8790` 或 `:18761`（PID `42204`）；待用户审阅验收后，可在交付说明中提供保留 `:18761` 仅热重载 `:8790` 的一行可选命令由用户自主决定何时生效。
- **`L4` 超级模式配额与网络假设**：`L4` 极速连拍依赖上游 `GEMINI_API_KEY`（`gemini-4-hydrogen` 视觉解析）与当前对话模型（DeepSeek / Gemini）可用配额；当上游出现瞬时超时或限流（`429` / `VISION_NET_ERROR`）时，客户端按 `3.0s` 退避重试且不阻塞桌宠日常点击对话。
