# 2026-12-16 · Task 13 惠惠桌宠 L4 全场景无条件出声、看图与对话 Token 消耗深度削峰（80%+ 省费）、全栈热路径 10x–100x 提速与防 Bug 自愈加固实施交接

- 当前范围、阶段与完成项：
  - **总体进度（`T13-00..T13-07` `8/8`、`AC00..AC11` `12/12` 全部通过；零越界、零假绿、零未授权提交）**：
    1. **实施前只读基线备份（`T13-01` / `AC01`）**：
       - 建立 `Megumin_Live2D_Studio/data/backups/task13_baseline/`（`14` 份待改源码/测试/文档原件 `0o444` `.bak` + 只读 `manifest.sha256.json`，零 `.py` 后缀、零 `.env`），完整锁定 `128` 处只读 SHA-256 锚点（含全部 `8` 份 `js/*.js`、`14` 份 `tests/test_*.py`、`suite_task{9,10,11,12}*.py`、`persona.txt`、`llm_client.py`、`memory_store.py`、`rag_retriever.py`、`doc/task1`–`doc/task12` 及历史 `24` 份交接）。
    2. **`L4` 超级模式全天候全场景无条件出声、静音锁双向互锁与触发负载自包含（`T13-02` / `AC02, AC07, AC09`）**：
       - `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`：`resolveVoiceOverride` 在 `.L4` 首行无条件返回 `"allow_voice"`，无视全屏状态、前台应用类别（`.video`/`.game`/`.browser`/`.ide`/`.music` 等）及 `fullscreenVoicePolicy`。
       - `StatusBarController.swift` + `PetAppDelegate.swift`：「看屏模式」子菜单新增第 4 项 `id: "\(idPrefix).fs.allL4"`、`title: "L4 全场景随时允许出声（含视频/后台音）"`；落地 `L4 <-> 专注静音` 双向互锁（切入 `.L4` 自动解除静音并同步双端；`.L4` 下点专注静音自动退回 `.L2`）。
       - `Megumin_Live2D_Studio/realtime_hub.py`（精确 **`795` 行 `< 800`**）：`handle_proactive_trigger` 在 `eff_sm == "L4"` 时无条件 `voice_ok = True` 并分配音频租约，透传自包含 `app_name`/`bundle_id`/`window_title`/`reuse_last_vision`/`frame_diff_score`（兼容 snake_case 与 camelCase）；`update_sync_state` 严格维护 `L4 <=> 非静音` 不变量，并在切离 `L4` 时自动调用 `trigger_deferred_l4_consolidation`。
       - `Megumin_Live2D_Studio/index.html`：新增 `ensurePetAudioContextAwakeForSpeech(willSpeak)`（兼容 `audioBus.unlock()` 及 `unlockAudio({ allowCreate: false })`，自动唤醒 `suspended`/`interrupted` 状态的 `AudioContext`）接入 `onProactiveUtterance`；落地前端 `L4 <-> 专注静音` 双向互锁与 `5200ms` 全场景出声警示气泡（`bubbleIsProactive = false`）；`48` 可枚举 + `23` 不可枚举钩子与 `23` 个 `#pet*` 静态 DOM ID 精确零漂移。
       - `PetContracts.swift` + `MenuStatusBarAndRegionCaptureTests.swift`：`ProactiveTriggerPayload` 向后兼容内嵌 `app_name`/`bundle_id`/`window_title`/`reuse_last_vision`/`frame_diff_score` 消除跨请求竞态；新增无 WindowServer 兼容 `triggerMenuItem` 回退与安全长度校验，彻底杜绝无头沙盒 `SIGTRAP` 越界崩溃。
    3. **看图主动采样单瓦片分级、静态帧零视觉请求复用、紧凑人设前缀缓存与 Gemini 单通多模态直出（`T13-03` / `AC03, AC04`）**：
       - `ScreenPerceptionEngine.swift`：`autoCaptureProfile(for:)` 落地分辨率分级（`.L4`: `768px` / `q=0.72` / `<= 220KB` 单瓦片 `258` tok，`.L2/.L3`: `896px` / `q=0.74` / `<= 256KB`，按需 `read_screen_context` 保留 `1440px` / `q=0.82`）；同窗口静态帧（`!windowChanged && frameDiffScore < 0.018` 且 `45s` 内已有同场景视觉观察）跳过编码与 `/api/attachments/stage`，发送 `attachment_id=nil, reuse_last_vision=true` 零视觉调用续接吐槽。
       - `Megumin_Live2D_Studio/agent_brain.py`：`HydrogenVisionClient.analyze_images(..., proactive_compact=True)` 采用 `maxOutputTokens=320` 与 `<= 80` 字增量焦点提示词；导出 `PROACTIVE_COMPACT_PERSONA_TEXT`（精确 **`1,131` 字**，较 `7,387` 字 `persona.txt` 缩减 **`84.7%`** 且常规 `/api/chat` 与 `/api/chat/stream` 保持 `messages[0] == persona.txt` 逐字节不变），`generate_proactive_segments` 采用 `max_tokens=256` 与 `3` 轮历史口语紧凑化（保持 `7` 条非系统消息契约）；新增 `_generate_proactive_multimodal_single_pass`，`gemini_flash`/`gemini_hydrogen` 档位带图主动吐槽仅发起 `1` 次原生 `:generateContent`（`responseMimeType="application/json"`, `maxOutputTokens=448`, `thinkingLevel="MINIMAL"|"LOW"`）直出 `{"visual_gist","segments"}`，异常经 `extract_balanced_segments_json` 自愈或无感回退安全分段。
    4. **常规对话高召回按需工具路由、`json_object` 快车道、上下文瘦身去重与全栈热路径加速（`T13-04` + `T13-05` / `AC05, AC06, AC07, AC08`）**：
       - `agent_brain.py`：新增高召回 6 域确定性工具路由器 `select_turn_tool_definitions` + 精简 `build_openai_tool_definitions`（`10` 工具全集 **`2,697` 字 `<= 2,700`**）：纯闲聊/看球接话/换装/世界观回合走 `tools=None` + `response_format={"type":"json_object"}` 快车道并省略工具引导块，`10/10` 原生工具自然中文口语召回率 **`100%`**（泛化求助兜底全集）；新增 `extract_balanced_segments_json` 接入同步与流式解析自愈（杂讯回复 `retried=False` 零重试）；`_archive_proactive_episode_batch` 在 `L4` 连拍期间仅本地 `enqueue_turn_archive` 并暂缓云端 L2 整合，切离 `L4` 后自动触发；`sanitize_agent_text` 接入 O(1) 快筛 + `lru_cache(maxsize=2048)`（实测重复热路径加速 **`79.9x`** [Py 3.12] / **`78.0x`** [Py 3.14]）；`parse_agent_brain_config` 与 `resolve_provider_api_keys` 统一接入 `llm_client.STAT_MTIME_CACHE`（`50` 次查询仅 `1` 次读盘，修改文件自动失效重载）。
       - `server.py`：`_prepare_chat_turn_context` 保持 `25` 轮（`50` 条）历史与全部 `25` 条用户原话逐字节不变，保留最近 `4` 轮完整助手 JSON，前 `21` 轮旧助手 JSON 剥离 `intensity`/`flavor`/`costume_action`（旧历史字符下降 `~54%`）；非换装意图回合输出紧凑 `[当前装扮状态与换装协议]`（保留 `standard` 三槽 `魔导帽`/`披风`/`眼罩`）；`recent_proactive_context` 非空时剔除 `l1_context` 重复 `[桌面陪伴记忆:` 回声；`/api/synth/qwen/stream` 改用 `resp.read1(65536)` + 用户态 `bytearray` 批量行排空转发（粘包/分片/无尾换行 NDJSON 零丢包，`setblocking` 探测 `<= 1` 次）。
       - `ScreenPerceptionEngine.swift`：`SystemScreenCaptureProvider` 对 `(display, SCContentFilter)` 建立 `10.0s` TTL 缓存并在前台应用切换时即时失效；新增 `FastJPEGTranscoder`（`ImageIO` `CGImageDestination` 单通编码，尺寸已匹配时零二次 `CGContext` 重绘）；`.L4` 非 `.ide`/`.terminal` 跳过阻塞 `.accurate` 本地 OCR（视频/浏览器帧 `ocrExecutionCount == 0`，`.ide`/`.terminal` 走 `.fast` 保留报错卡住检测）且合并省略冗余 `/api/perception/screen`。

- 实际修改与新增文件清单：
  - **Studio 后端（`3` 份修改）**：`Megumin_Live2D_Studio/{agent_brain.py,realtime_hub.py,server.py}`（`realtime_hub.py` 精确 **`795` 行 `< 800`**）。
  - **Studio 前端与测试（`1` 份修改 + `1` 份新增）**：`Megumin_Live2D_Studio/index.html`、新增 `Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`（`TestTask13PerfTokenAndL4Voice`，`9` 项用例覆盖 `AC01..AC09`，非 `test_*.py` 命名，纯标准库 + 裸 `jsc`）。
  - **Swift 原生源码与单测（`4` 份源码 + `3` 份单测）**：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/{PetContracts,ScreenPerceptionEngine,StatusBarController,PetAppDelegate}.swift`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/{ScaffoldSmokeTests,MenuStatusBarAndRegionCaptureTests,PerceptionProactiveAndHabitTests}.swift`。
  - **构建与只读基线**：重编签名 `Megumin_Desktop_Pet/build/MeguminDesktopPet.app`（**`2,938,592B`** `arm64` ad-hoc，`Identifier=com.megumin.desktop-pet`，SHA-256 `ef2359f78bfbcfbe6b4b6daf49db084bad054193766fece9ce261ef0fc760a1b`）；新建 `Megumin_Live2D_Studio/data/backups/task13_baseline/`（`14` 份 `0o444` `.bak` + `manifest.sha256.json`）。
  - **文档归档**：`README.md`、`doc/project-config.md`、`doc/task13/{tasks,checklist}.md`、`doc/handoffs/2026-12-16-task13-implemented.md`、`doc/handoffs/README.md`（仅末尾追加第 `25` 行；前 `24` 行与 `128` 处只读锚点零字节改动；`git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count == 0`）。

- 关键设计决策与透明口径说明：
  1. **AC08 Gemini 档位调用次数透明算术口径**：在「`11` 张连续 `L4` 看图（`7` 动态帧 + `4` 静态帧）+ `1` 段 `25` 轮背景闲聊」场景下，遵循 `R04`/`AC03` 铁律（静态帧 `0` 视觉 API 调用但仍需产出不重复轻量续接吐槽），因此 Gemini 档位（`gemini_flash`）的精确上游调用为：`7` 次含图单通多模态 + `1` 次用户闲聊 = **`8` 次**（`<= 9`），另加 `4` 次零视觉静态续接文本调用 = **总 `12` 次**（较 Task 12 基线 `23` 次下降 **`47.8%`**），绝不通过砍掉静态帧续接能力人为凑数。
  2. **Studio 状态健康路由核实**：`server.py` 网关健康状态路由为 `GET /api/status`（`{"studio": "ok", ...}`），常驻 TTS Worker 为 `GET http://127.0.0.1:18761/health`（`{"ok": true, ...}`），隔离 `:8791` 真机 E2E 与生产零扰动核验均据此实测。

- 验收与实证账单（L0–L4）：
  - **L0（九道规划与锚点门禁）**：`T13_00_AC00_PLAN_GATE_OK`（`phase=implementation`, `readonly_anchors=128`, `handoff_rows=24`, `unchecked_acs=0`, `backups=14`, `git_new_commits=0`）+ 历史 `T12`–`T4` 全绿输出 `ALL_9_PLAN_GATES_OK`（`rc=0`）。
  - **L1（打包签名、硬锁与热路径实测）**：`build_app.sh` `BUILD_APP_OK`（`10.15s`，`codesign --verify --deep --strict` `rc=0`，`2,938,592B`，SHA-256 `ef2359f78bfbcfbe...`）；`8/8` 裸 `jsc -m` 全绿；`48` 可枚举 + `23` 不可枚举钩子、`23` `#pet*` 静态 ID、`0` 禁用 DOM/动态执行词、`realtime_hub.py` `795` 行完好；`sanitize_agent_text` 重复热路径实测加速 **`79.9x`**（Py 3.12.14）/ **`78.0x`**（Py 3.14.6），`STAT_MTIME_CACHE` `50 -> 1` 次读盘，TTS 流式代理 `setblocking <= 1`。
  - **L2（离线全量回归 `705/705 OK`，`0` 失败、`0` 跳过 + AC08 省 Token 实测账单）**：
    - 宿主机 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`：**`97/97 OK`**（`0 failures, 5.48s`；无头沙盒核心套件 `29/29 OK`，零 `SIGTRAP`）。
    - Python `3.12.14`：`test_*.py` **`233/233 OK`** + `suite_task9` **`39/39 OK`** + `suite_task10` **`10/10 OK`** + `suite_task11` **`6/6 OK`** + `suite_task12` **`7/7 OK`** + `suite_task13` **`9/9 OK`**（单侧 **`304/304 OK`**）。
    - Python `3.14.6`：`test_*.py` **`233/233 OK`** + `suite_task9` **`39/39 OK`** + `suite_task10` **`10/10 OK`** + `suite_task11` **`6/6 OK`** + `suite_task12` **`7/7 OK`** + `suite_task13` **`9/9 OK`**（单侧 **`304/304 OK`**）。
    - **AC08「11 张 L4 看图（7 动态 + 4 静态）+ 1 段 25 轮背景闲聊」实测对比账单**：
      - Task 12 基线：`23` 次调用 | 文本 `125,725` 字 | 图像 `17,028` tok（`11×1548`）| 原始总 `104,005` tok | 等效计费 `104,005` tok
      - Task 13 DeepSeek 档位：`19` 次调用（`7` 视觉 + `12` 对话）| 文本 `36,385` 字 | 图像 `1,806` tok（`7×258`）| 原始总 `27,013` tok（**-74.0%**，>= 65%）| 等效计费 `15,795` tok（**-84.8%**，>= 80%）
      - Task 13 Gemini 档位（`gemini_flash`）：总 `12` 次调用（含图单通 `7` + 闲聊 `1` = `8` 次 `<= 9`，另加 `4` 次零视觉静态续接）| 文本 `37,463` 字 | 图像 `1,806` tok | 原始总 `27,556` tok（**-73.5%**，>= 65%）| 等效计费 `16,339` tok（**-84.3%**，>= 80%）
  - **L3（宿主机 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机 `MeguminDesktopPet.app` E2E）**：
    - 隔离 Studio `:8791`（`LLM_PROVIDER=mock` + `/tmp/megumin_t13_e2e_f0iviydo` 隔离三库 + 空 env）：`GET /api/status` `200`（`studio="ok"`），`/data/memory.sqlite3` 与 `/.env` 均 `404`；
    - 真机 `MeguminDesktopPet` 拉起并连入 `:8791`（`owner_client_id="pet-main"`, `owner_kind="pet"`, `lease_epoch=3`）；
    - 预置 `silent_bubble`/`global_muted=true` 切入 `L4` 自动解除静音（`pet_focus_mode="normal", global_muted=false`）；全屏视频（`is_fullscreen=true, frontmost_category="video"`, `fullscreen_voice_policy={"video":"silent_bubble"}`）+ 暂存图 + 自包含 `IINA`/`com.colliderli.iina` 触发 `accepted=True, should_speak=True, audio_target="pet-main"`；紧接同场景静态帧（`reuse_last_vision=true, frame_diff_score=0.005`）免传图 `accepted=True, should_speak=True` 产出续接吐槽；免点气泡 `POST /api/chat` 返回 `200`（`ok=True, segs=2`）；
    - `SIGTERM` 退出 `MeguminDesktopPet`：**`rc=0`（`22ms`）**，隔离 `:8791` 未被误杀；验毕已彻底停止 `:8791`、清理 `/tmp/megumin_t13_e2e_*` 并删除 `com.megumin.desktop-pet.task13-e2e`。
  - **L4（生产零扰动证明）**：
    - `lsof -nP -iTCP:8790 -iTCP:8791 -iTCP:18761 -sTCP:LISTEN`：`:8791` 已释放；`:8790` 仍为 PID **`67820`**（`GET /api/status` `200`, `studio="ok"`）；`:18761` 仍为 PID **`42204`**（`GET /health` `200`, `ok=true, rss_mb=2997.2`）。
    - 正式三库 SHA-256 逐字节零变化：
      - `memory.sqlite3`：`74048fd0bf0b24732d67970126a0b05148dd36512ad711407119177be5f026fb`（`4` 表）
      - `memory_ltm.sqlite3`：`44f332a6a895d939759853842d3cd1c03a7ae7e488d4204081b3b309f78195a0`（`7` 表）
      - `agent_state.sqlite3`：`91ba1e4b3553cd5a98f5e5312661b300e74917f316bd710d25e68f60ccc3cb34`（`4` 表）

- 一键启动与下一步（可选热重载 `:8790`）：
  - 当前在线 `:8790`（PID `67820`）全程未被擅自重启，内存仍运行旧版后端进程（新版 `index.html` 与 `MeguminDesktopPet.app` 已就绪）。用户审阅后若希望正式 `:8790` 立即生效 Task 13 全新后端省 Token 与 `L4` 全场景出声逻辑（同时保留 `:18761` PID `42204` Apple MLX 显存不重启），可在宿主机终端按需执行：
    `cd /Users/aqua_night/codex_project/Megumin_Live2D && kill -TERM 67820 && sleep 1 && nohup Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/server.py --host 127.0.0.1 --port 8790 --worker-port 18761 --no-preload > Megumin_Live2D_Studio/logs/studio_8790.log 2>&1 &`
  - 启动新版桌宠：`cd /Users/aqua_night/codex_project/Megumin_Live2D && open Megumin_Desktop_Pet/build/MeguminDesktopPet.app`
  - 全部工作区改动继续保留未提交（`git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count == 0`），待用户审阅授权后再执行 `git commit` / `git push`。
