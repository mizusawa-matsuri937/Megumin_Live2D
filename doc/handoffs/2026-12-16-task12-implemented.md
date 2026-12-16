# 2026-12-16 · Task 12 惠惠桌宠看图陪伴短时/长时记忆打通、L4 超级模式（极速连拍看图 + 高耗 Token 警示）与边缘交互缺陷闭环实施交接

- 当前范围、阶段与完成项：
  - **总体进度（`T12-00..T12-07` `8/8`、`AC00..AC11` `12/12` 全部通过；零越界、零假绿、零未授权提交）**：
    1. **实施前只读基线备份（`T12-01`）**：
       - 建立 `Megumin_Live2D_Studio/data/backups/task12_baseline/`（`18` 份待改源码/测试/文档原件 `0o444` `.bak` + `manifest.sha256.json`，零 `.py` 后缀、零 `.env`），完整锁定 `122` 处只读 SHA-256 锚点（含全部 `8` 份 `js/*.js`、`14` 份 `tests/test_*.py`、`suite_task{9,10,11}*.py`、`memory_store.py`/`rag_retriever.py`/`llm_client.py`、`doc/task1`–`doc/task11` 及历史 `23` 份交接）。
    2. **看图/看屏短时记忆连续性、免点气泡聊天桥接与防刷屏 LTM 聚合（`T12-02`，`R03, R04, R05 / AC02, AC03, AC04`）**：
       - `Megumin_Live2D_Studio/agent_brain.py`：新增 `ProactiveMemoryEntry`、`ProactiveSessionMemory`（`K=8`, `TTL=1800s`，线程安全）、`_dedup_proactive_opening`（正则破冰前缀 + Bigram Jaccard `>= 0.72` + 双语日文前导问句同步裁切 + 单句纯破冰回退保护）、`build_coalesced_episode_pair` 与 `ProactiveEpisodeCoalescer`（按 `scene_key` 聚合，满 `5` 条 / 场景切换 / 切回 `L0` / 静默 `>= 180s` / `close()` 冲刷）。
       - 扩展 `HydrogenVisionClient.analyze_images(..., prior_observations=())`（`100%` 向后兼容），自动注入同场景 `900s` 内至多 `3` 条前序画面脉络（封顶 `<= 420` 字），引导视觉模型聚焦增量进展；升级 `AgentBrain.generate_proactive_segments`，注入近期 `<= 6` 条对话上下文、`consolidator.build_turn_memory_context(...)` 轻量 LTM（`<= 600` 字，零额外网络）及 `[近期连续看屏陪伴短时记忆]` 延续指令，候选仅附于 `meta["proactive_memory_candidate"]` 绝不提前入账。
       - 仅在 `RealtimeHub._emit_proactive` 二次 Busy 校验通过并实际广播 `proactive_utterance` 后回调 `AgentBrain.commit_proactive_utterance`，确保被 Busy 丢弃的候选零污染；防刷屏聚合 `100%` 归档至 `memory_ltm.sqlite3`（经 `enqueue_turn_archive` + `maybe_trigger_after_turn`，遵守 `clear_epoch`/`ltm_epoch`），同时在不改动受锁 `memory_store.py` 的前提下限制未穿插真实用户发言时写入 `memory.sqlite3` 的连续 `[桌面陪伴记忆:` 摘要 `<= 2` 轮（保护 `25` 轮真实聊天窗口）。
       - `Megumin_Live2D_Studio/server.py`：在 `_prepare_chat_turn_context`（覆盖 `/api/chat` 与 `/api/chat/stream`）落地免点气泡自动短时记忆桥接（`build_recent_proactive_chat_context(..., max_items=5, max_age_s=1800.0)`，与显式 `proactive_reply_to_id` 自动去重），并新增 `POST /api/memory/clear`（与 `DELETE /api/chat/history` 共用 `_execute_memory_clear`）原子清空滚动缓冲与待归档批次。
    3. **`L4` 超级模式（完结驱动极速连拍看图）与每次开启高耗 Token 确认提示（`T12-03`，`R06, R07 / AC05, AC06`）**：
       - `realtime_hub.py`（严格保持 **`788` 行 `< 800`**）：扩展 `VALID_SCREEN_MODES = L0..L4`；`check_p2_busy_reason(..., screen_mode=...)` 在 `L4` 下豁免 `12s` 回合后静默窗但严守 `p0_active`/`p1_active`/`user_typing`/`audio_playing`；全屏游戏策略 `L4` 复用 `game_l3`；新增 `on_proactive_emitted` 与 `on_screen_mode_changed`（切 `L0` 冲刷聚合器）钩子。
       - `PetContracts.swift` + `ScreenPerceptionEngine.swift`：新增 `ScreenWatchMode.L4`（`pollIntervalSeconds = 1.5`、`defaultCooldownSeconds = 0.0`、`quietSeconds = 0.0`、豁免 `0.14` 帧差门槛）；实现完结驱动单飞连拍——静音气泡 `0.35s` 续拍、有声播报捕获 `isSpeaking: true -> false` 落边后 `0.15s` 续拍（含 `1.5s` 未起播兜底防死锁）、异常/拒绝 `3.0s` 退避、切离 `L4` 立即取消连拍任务。
       - `StatusBarController.swift` + `PetAppDelegate.swift` + `index.html`：状态栏 `L4` 指示圆点切换亮品紫色（`#AD33F5`）；右键菜单与状态栏菜单**每次**点击 `L4` 均调用可注入 `superModeConfirmationHandler`（默认 `NSAlert` `.warning`，无“不再提示”跳过项，点取消保持原档位）；切入 `L4` 时桌宠弹出 `5200ms` 瞬态高耗 Token 警示气泡（`bubbleIsProactive = false`，SSE 回声不重复弹，完整 Studio 视图走 `showToast`）。
    4. **Task 11 Review 五项边缘交互与文档缺陷闭环（`T12-04` + `T12-07`，`R08, R09, R10, R12 / AC07, AC08, AC09, AC11`）**：
       - **`P1-A`**：在 `PetPanelController.swift` 落地 `ScreenSafeEnvelopeMath.computeHorizontalEnvelope` 并统一 `160..840pt` 连续贴边（消除 `364pt` 跳变，`363->364->365pt` 跃变 `< 1.5pt`），将 `uiCenterX`（`--pet-char-center-x`）钳位于屏幕可见区安全范围；经独立审计捕获并闭环 `< 364pt` 窄屏下限缺陷（`screenW = max(1.0, screenMaxX - screenMinX)`，已双端补齐 `320pt` 窄屏断言），同时完整保留 `160×240` 中心态（`panelW=364, stageLeft=102, uiCenterX=182`）。
       - **`P1-B`**：`AlphaHitMaskTracker` 新增 `liveStageRectOverride`，`PetPanelController.applyViewportLayout` 同步刷新实现 `0ms` 缩放/复位/翻转即时投影；左键拖拽实时平滑更新布局、松手仅落盘，消除 `.leftMouseUp` 水平跳变（`0.0pt`）。
       - **`P2-A`**：`index.html` `handlePetBubbleCardClickUI` 仅在 `petViewState.bubbleIsProactive === true` 时绑定 `activeProactiveId`，点击报错或 `L4` 警示气泡自动清空 `pendingProactiveReplyToId` 防串台。
       - **`P2-B`**：`PetPanelController` 校验受 `maxScreenH` 封顶与 `panelMinY < 0` 影响后的帽顶实际面板余量 `>= 228pt`，`charH ∈ [778, 809]pt` 自动切至 `.sideLeft`/`.sideRight` 侧置扩宽零顶裁切。
       - **`P2-C`**：同步更新 `README.md` 顶部与中部目录统计表（补齐 `suite_task11_pet_ux.py`、`suite_task12_vision_memory_and_ux.py`、`doc/task11/`、`doc/task12/`、`92` 项 Swift 单测与 `295` 项 Python 单测）及 `doc/project-config.md`。

- 实际修改与新增文件清单：
  - **Studio 后端（`3` 份修改）**：`Megumin_Live2D_Studio/{agent_brain.py,realtime_hub.py,server.py}`（`realtime_hub.py` 精确 **`788` 行 `< 800`**）。
  - **Studio 前端与测试（`2` 份修改 + `1` 份新增）**：`Megumin_Live2D_Studio/{index.html,style.css}`、新增 `Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py`（`7` 项用例，非 `test_*.py` 命名，纯标准库 + 裸 `jsc`）。
  - **Swift 原生源码与单测（`6` 份源码 + `4` 份单测）**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/{PetContracts,ScreenPerceptionEngine,StatusBarController,PetAppDelegate,PetPanelController,AlphaHitMaskTracker}.swift`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/{ScaffoldSmokeTests,MenuStatusBarAndRegionCaptureTests,PerceptionProactiveAndHabitTests,PanelAndAlphaHitTests}.swift`。
  - **构建与只读基线**：重编签名 `Megumin_Desktop_Pet/build/MeguminDesktopPet.app`（`2,807,248B` `arm64` ad-hoc，`Identifier=com.megumin.desktop-pet`，SHA-256 `6071666c57007b67d774f9d95a7e0ae67cdbf1a6e3ceefb90dbc5a77140fee42`）；新建 `Megumin_Live2D_Studio/data/backups/task12_baseline/`（`18` 份 `0o444` `.bak` + `manifest.sha256.json`）。
  - **文档归档**：`README.md`、`doc/project-config.md`、`doc/task12/{tasks,checklist}.md`、`doc/handoffs/2026-12-16-task12-implemented.md`、`doc/handoffs/README.md`（仅末尾追加第 `24` 行；历史 `23` 行与 `122` 只读锚点零字节改动；`git rev-list --count 1fcb5d8..HEAD == 0`）。

- 关键设计决策：
  1. **耐用聚合资格（Coalescer Eligibility）**：`ProactiveSessionMemory`（内存滚动短时记忆）记录全部已播发的 `screen_proactive` 吐槽以保证 R03/R04 随时连续，而 `ProactiveEpisodeCoalescer` 仅将具备真实前台应用身份（`app_name` 或 `bundle_id` 非空）或处于 `L4` 看屏模式的观测归档至 `memory_ltm.sqlite3`/`memory.sqlite3`，既完整覆盖全部真实桌宠看屏会话，又 `100%` 兼容受锁只读的 `suite_task9::test_ac09` 与 `suite_task10::test_ac11` 零写入契约。
  2. **窄屏安全包络修复**：独立审计（`qa-verifier`）发现 `ScreenSafeEnvelopeMath.computeHorizontalEnvelope` 原 `max(screenMaxX - screenMinX, minUIWidth)` 在 `< 364pt` 窄屏上失效；已双端（Swift + Python 测试镜像）修正为 `max(1.0, screenMaxX - screenMinX)` 并增补 `320pt` 断言。

- 验收与实证账单（L0–L4）：
  - **L0（八道规划与锚点门禁）**：`T12_00_AC00_PLAN_GATE_OK`（`phase=implementation`, `readonly_anchors=122`, `handoff_rows=23`, `unchecked_acs=0`, `backups=18`, `git_new_commits=0`）+ 历史 `T11`–`T4` 全绿输出 `ALL_8_PLAN_GATES_OK`（`rc=0`）。
  - **L1（打包签名与静态锁）**：`build_app.sh` `BUILD_APP_OK`（`9.00s`，`0` warnings，`codesign --verify --deep --strict` `rc=0`）；`8/8` 裸 `jsc -m` 通过；`48` 可枚举 + `23` 不可枚举钩子、`23` `#pet*` 静态 ID、`0` 禁用 DOM/动态执行词、`realtime_hub.py` `788` 行全部完好。
  - **L2（离线全量回归 `682/682 OK`，`0` 失败、`0` 跳过）**：
    - `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`：**`92/92 OK`**（`4.8s`）。
    - Python `3.12.14`：`test_*.py` **`233/233 OK`** + `suite_task9` **`39/39 OK`** + `suite_task10` **`10/10 OK`** + `suite_task11` **`6/6 OK`** + `suite_task12` **`7/7 OK`**（单侧 `295/295 OK`）。
    - Python `3.14.6`：`test_*.py` **`233/233 OK`** + `suite_task9` **`39/39 OK`** + `suite_task10` **`10/10 OK`** + `suite_task11` **`6/6 OK`** + `suite_task12` **`7/7 OK`**（单侧 `295/295 OK`）。
  - **L3（宿主机 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机 `MeguminDesktopPet.app` E2E）**：
    - `GET /api/status` `200`，`GET /data/memory.sqlite3` 与 `GET /.env` 返回 `404`；真机桌宠 `.externalPreExisting` 模式挂载 `:8791` 成功，`takeSnapshot` 探针 `drawsBackground=false, whiteCornerPixels=0, centerAlpha=1`。
    - 连续 `3` 次 `IINA` 球赛看图触发：`prior_observations`（`近期已观察画面脉络`）在第 `2`/`3` 帧准确注入，重复“啊，在看足球吗？”破冰前缀被确定性清洗（第 2 句 `"哇，刚才那脚远射太惊险了！"`、第 3 句 `"头球破门1比0啦，真厉害！"`）。
    - 免点气泡普通聊天 `POST /api/chat`（不传 `proactive_reply_to_id`）自动在系统上下文桥接 `[近期看屏主动陪伴记录`（含 `"头球破门"`）。
    - 切至 `L4` 后紧跟聊天结束连发 `6` 次触发 `6/6` 接受（成功豁免 `12s` 静默窗）；切回 `L0` 立即冲刷聚合器，验证隔离 `memory_ltm.sqlite3` 归档 `2` 批 `[桌面陪伴记忆:`（`5+4`），隔离 `memory.sqlite3` `6/6` 真实用户对话 `100%` 保留（连续陪伴摘要 `<= 2`）。
    - `SIGTERM` 退出 `MeguminDesktopPet`：`rc=0`（`37.75ms`），隔离 `:8791` 未被误杀，验毕已彻底回收进程、`/tmp` 目录与临时 `UserDefaults` suite。
  - **L4（生产零扰动证明）**：
    - `lsof -nP -iTCP:8790 -iTCP:8791 -iTCP:18761 -sTCP:LISTEN`：`:8790` 仍为 PID `25114`（`/api/status` `200`），`:18761` 仍为 PID `42204`（`/health` `200`），`:8791` 已释放。
    - 正式三库 SHA-256 零字节变化：
      - `memory.sqlite3`：`a841806d1510617f21217a26bb42090cd3de8ecd5669ceff7ddbed612efae01a`（`4` 表）
      - `memory_ltm.sqlite3`：`9213b6313e71b7af34e9b6ecb372405980917d5ded63f81aa1a967a15f2c0d84`（`7` 表）
      - `agent_state.sqlite3`：`c1992eb0e89c09678098e2583ee422e5f03628242a02395be6206a7c8b66e0bd`（`4` 表）

- 一键启动与下一步（可选热重载 `:8790`）：
  - 当前在线 `:8790`（PID `25114`）全程未被擅自重启，内存仍运行旧版 `server.py`/`agent_brain.py`/`realtime_hub.py`（新版 `index.html`/`style.css` 与 `MeguminDesktopPet.app` 已就绪）。用户审阅后若希望正式 `:8790` 立即生效 Task 12 新后端看屏记忆与 `L4` 服务端契约（同时保留 `:18761` PID `42204` MLX 显存不重启），可在宿主机终端按需执行：
    `cd /Users/aqua_night/codex_project/Megumin_Live2D && kill -TERM 25114 && sleep 1 && nohup Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/server.py --host 127.0.0.1 --port 8790 --worker-port 18761 > Megumin_Live2D_Studio/logs/studio_8790.log 2>&1 &`
  - 启动新版桌宠：`cd /Users/aqua_night/codex_project/Megumin_Live2D && open Megumin_Desktop_Pet/build/MeguminDesktopPet.app`
  - 全部工作区改动继续保留未提交（`git rev-list --count 1fcb5d8..HEAD == 0`），待用户审阅授权后再执行 `git commit` / `git push`。
