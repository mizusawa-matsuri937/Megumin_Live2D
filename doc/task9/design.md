# Task 9：惠惠智能体大脑升级、双引擎联网/多模态看图、L1/L2 工具箱、动态有声过渡与多端实时同步底座 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段实施计划与 `T9_00_GATE` 只读门禁见 [tasks.md](tasks.md)，逐项验收核对清单见 [checklist.md](checklist.md)，实施前基线备份、隔离环境在线 E2E、生产进程保护与四级应急回滚手册见 [runbook.md](runbook.md)。工程底座见 [project-config.md](../project-config.md)，前序 Task 8 四层长期记忆与伴生库架构见 [doc/task8/design.md](../task8/design.md) 及实施交接 [2026-12-14-task8-implemented.md](../handoffs/2026-12-14-task8-implemented.md)。

本文所有技术陈述严格按三态标注区分：

- **已核实代码事实**（简称「已核实」）：来自对当前 Git 基线 `HEAD = 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc`、`Megumin_Live2D_Studio/` 现役源码、`Megumin_Live_Playground/worker_qwen.py`、`14` 份既有 `tests/test_*.py`（双 Python 实测 **`233` 项用例**）的逐行只读取证，以及对 DeepSeek V4.1 Flash / Tools API 与 Google Gemini `v1beta` `generateContent` 官方协议的核验。
- **默认设计值**：经跨阶段架构对齐（swarm board `#6`–`#11`）统一拍板冻结的模块边界、第三伴生库 `data/agent_state.sqlite3` `4` 表 DDL、`config/llm_config.json` `"agent_brain"` 配置块、全部新增 REST/SSE 路由与 `18` 类事件名、`audio_owner` 租约状态机、L1/L2 工具参数与两段无锁 CAS 确认机、动态有声过渡与独立预取槽位、`?mode=pet` `96×144` 离屏 Alpha 掩码与 `14` 个不可枚举桥接钩子。
- **估算值**：有待实施期在宿主机 Apple Silicon M4 Pro（24 GB，`macOS 26.5.1`）+ 真实 DeepSeek/Gemini 云端端点 + Qwen3 `8bit` MLX Worker + Chrome 双窗口实测确认的动态过渡规划延迟、多模态看图耗时与离屏 Alpha 采样主线程占比。

当前阶段：本轮为 **Planning-Only（仅规划交付）** 会话（`R01, R16 / AC00`）——仅新增并交付 `doc/task9/{spec,design,tasks,checklist,runbook}.md` 五份文档并通过 `T9-00` / `AC00` 只读门禁；实施阶段 `T9-01..T9-08` 与验收项 `AC01..AC14` 均处于 `计划，未执行` 状态（`checklist.md` 中 `AC00..AC14` 全部保持 `- [ ]` 未勾选）。

---

## 一、零冲突集成边界、四大隐藏单测硬锁拆解与 `task9_baseline/` 6 文件备份策略（R01, R02, R14, R16 / AC00, AC01, AC12）

### 1.1 现役 `233` 项单测与历史门禁四大硬锁解剖（已核实代码事实）

在当前干净工作区 `HEAD = 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc` 下，`Megumin_Live2D_Studio/tests/test_*.py` 共 `14` 份套件、**`233` 项测试用例**（前 `13` 份 `202` 例 + `test_task8_long_term_memory.py` 在 `1fcb5d8` 追加 `5` 项审计回归后的 `31` 例）在 `.venv_qwen`（Python `3.12.14`）与宿主机 `/Users/aqua_night/.local/bin/python3`（Python `3.14.6`）下均 `233/233 OK`。源码审计锁定以下 **6 道不可触碰的工程硬锁** 及其零冲突解法：

1. **受锁核心文件与 `7` 个前端 ESM 模块 SHA-256 硬锁（已核实）**：
   - `test_task7_costume_system.py:167-173`、`doc/task8/tasks.md` `T8_00_GATE:325-329` 与 `test_task8_long_term_memory.py:116-130` 联合锁死了 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[prompts/persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[config/emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[.env.example](../../Megumin_Live2D_Studio/.env.example)、[start.sh](../../Megumin_Live2D_Studio/start.sh) 以及 **`7` 个前端模块 `js/{audio-dynamics,choreography-director,lipsync-engine,live2d-stage,motion-choreography,physics-engine,tts-audio-bus}.js`** 的精确 SHA-256！
   - **零改动避雷设计（默认设计值）**：
     - 后端不改 `llm_client.py` 一字，直接从伴生模块导入并复用其公共基础设施（`KeepAliveHTTPSPool`、`STAT_MTIME_CACHE`、`redact_secrets`、`strip_think_and_fences`、`parse_and_validate_segments`、`IncrementalSegmentStreamParser` 与 `StatelessLLMClient`）；不改 `prompts/persona.txt` 一字（守护 `messages[0]` 4,136 tok 静态前缀缓存与 `cp932` 锁），一切时间状态、工具结果与过渡约束均走独立模块提示词或 `dynamic_context` 注入。
     - 前端不改 `js/tts-audio-bus.js` 与 `js/live2d-stage.js` 一字：有声过渡串行调度、独立预取槽位与 `audio_owner` 非活跃端静音门控全部置于唯一未加 SHA-256 锁的 [js/dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 编排层；`?mode=pet` 的 `96×144` 离屏 2D `<canvas>` Alpha 命中掩码采样与碰撞分区计算全部置于未加 SHA-256 锁的 [index.html](../../Megumin_Live2D_Studio/index.html) 内联模块脚本中（只读读取 `#stage-canvas` 与 `stage.getModelInfo()`）。
2. **隐藏硬锁 #1：`test_task8` 对 `tests/test_*.py` 精确 `13` 文件数量锁（已核实，`test_task8:132-146, 4260-4270`）**：
   - `test_task8_long_term_memory.py` 扫描 `(STUDIO / "tests").glob("test_*.py")`（仅排除自身）并硬断言 `len(existing) == 13`。若新建测试以 `test_*.py` 命名，要么破坏 `test_task8`，要么被迫修改 `test_task8`。
   - **零改动避雷设计（默认设计值）**：Task 9 新增专项测试套件统一命名为 **`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`**（Task 10 Studio 桥接测试命名为 `tests/suite_task10_pet_bridge.py`）。其文件名不匹配 `test_*.py`（使全部 `14` 份既有 `test_*.py` `233` 用例 **100% 零字节改动**原样全绿），同时又匹配 `test_task4`/`test_task5`/`test_task6`/`test_task8` AST 扫描器的 `(studio / "tests").glob("*.py")` 本地模块名集合！执行时以 `python -m unittest discover -s Megumin_Live2D_Studio/tests -p "suite_task9_*.py" -v` 独立运行。
3. **隐藏硬锁 #2：AST 静态导入白名单与 `.bak` 备份后缀锁（已核实，`test_task4:251`、`test_task5:305`、`test_task6:1166`、`test_task8:528`）**：
   - 全目录 AST 扫描器将本地允许直接 `import` 的模块名写死为 `{"Megumin_Live2D_Studio", "server", "llm_client", "memory_store", "rag_retriever", "build_knowledge"} | {tests/*.py stems}`，且 `studio.rglob("*.py")` 不跳过 `data/backups/`。
   - **零改动避雷设计（默认设计值）**：新建 `Megumin_Live2D_Studio/agent_brain.py` 与 `Megumin_Live2D_Studio/realtime_hub.py` 内部仅直接 `import` Python 标准库（`sys.stdlib_module_names`）及硬编码白名单内的 `llm_client`、`memory_store`、`rag_retriever`；注意 `memory_consolidator` 亦不在旧测试硬编码 `strict_local` 中，因此 `server.py`、伴生模块间互调以及 `tests/suite_task9_agent_brain.py` 加载 `agent_brain`、`realtime_hub` 与 `memory_consolidator` 时**全部统一采用 `importlib.import_module(...)` 动态加载**；`data/backups/task9_baseline/` 内一切备份文件严格以 **`.bak`** 结尾。
4. **隐藏硬锁 #3：`POST /api/chat` `65536` 字节上限锁、未知 POST 零读包体快速 `404` 锁与 `available_models` `11` 键锁（已核实）**：
   - `test_task1_llm.py:806-815` 断言 `POST /api/chat` 超过 `65536` 字节返回 `400 INVALID_REQUEST`；`test_task2_rag_eval_matrix.py:904` 断言未知 POST 路由在 `rfile.read()` 前秒回 `404`；`test_gemini_hydrogen.py:331-350` 断言 `GET /api/llm/config` 中每个 `available_models[i]` 字典精确为 `11` 个键；`test_task2_memory_server.py:407` 断言 `GET /api/memory/profile` 顶层 `l1_token_estimate <= 350`。
   - **零改动避雷设计（默认设计值）**：`POST /api/chat` 与 `/api/chat/stream` **严保 `MAX_CHAT_BODY_BYTES = 65536` 不变**，图片统一走独立内存暂存端点 `POST /api/attachments/stage`（上限 `12MB`）换取 `attachment_id`；全部新增 `POST /api/*` 路由均置于 `server.py` `KNOWN_PROXY_POST_ROUTES` 检查之前；`GET /api/llm/config` 保持 `available_models[i]` 精确 `11` 键不动，将工具/多模态/同步能力挂于顶层新键 `"agent_capabilities"`。
5. **隐藏硬锁 #4：双既有 SQLite 库精确表集合锁（已核实，`test_task7:3179`、`test_task8:85, 97, 4284`）**：
   - `data/memory.sqlite3` 被锁死精确 `4` 表，`data/memory_ltm.sqlite3` 被锁死精确 `7` 表。
   - **三库物理分库设计（默认设计值）**：新增倒计时/番茄钟/定时提醒、本地待办、L2 审批单与活跃时间元数据全部落入由 `resolve_agent_db_path(cfg.memory_db_path)` 幂等派生的第三伴生 WAL 库 **`data/agent_state.sqlite3`**（精确 `4` 表），天然受 `.gitignore` `data/*.sqlite3*` 与静态路由 `/data/* -> 404` 保护。
6. **前端 `8` 模块、`48` 可枚举键、零危险 HTML 词面与静态 `$('id')` 闭合硬锁（已核实）**：
   - `Megumin_Live2D_Studio/js/*.js` 严保精确 `8` 个模块且 `8/8` 裸 `jsc -m` 通过；`index.html` 与 `js/*.js`（**含代码注释**）零危险 HTML 注入属性词面与动态代码求值调用；`index.html` 新增控件静态闭合声明 `id`；`window.__MEGUMIN_STUDIO__` 字面量严保 `48` 个可枚举键不变，新增 `14` 个钩子全部通过下方 `Object.defineProperties(..., { enumerable: false, configurable: true })` 挂载。

### 1.2 `task9_baseline/` 精确 `6` 文件备份清单与新增文件职责表（R01, R02 / AC01, AC12）

实施期 `T9-01` 修改任何受控源码前，先对下列 `6` 份文件生成 `0o444` `.bak` 快照 + `manifest.sha256.json`，并用 `sqlite3.Connection.backup()` 生成 `memory.sqlite3.pre_task9.bak` 与 `memory_ltm.sqlite3.pre_task9.bak`（`0o444`）：

| 序号 | Studio 相对路径（`task9_baseline/` `6` 项） | 备份文件名（`0o444`） | Task 9 增量职责边界 | 阶段 / 规则 / AC |
|---|---|---|---|---|
| 1 | `config/llm_config.json` | `config__llm_config.json.bak` | 保持既有顶层键、`long_term_memory` 与三模型 `model_profiles` 不变，顶层新增 `"agent_brain"` 热配置块（时间活跃感知、双引擎搜索、专门路由 `gemini-4-hydrogen` 看图、L1/L2 超时与限额、有声过渡去重、SSE 与 `audio_owner` 租约参数） | `T9-01`, `T9-02` / R02, R04, R05, R09, R10 / AC01, AC03, AC04, AC07, AC08 |
| 2 | `memory_consolidator.py` | `memory_consolidator.py.bak` | 保持 `memory_ltm.sqlite3` 精确 `7` 表与既有全部方法签名不变，新增 `upsert_habit_hint(payload)`（兼容 `"items"`/`"habits"`，`_db_lock` 内四重安全门 + **校验既有行 `pinned == 1` 时绝不覆盖**，`category="habit"`、`profile_key="habit:screen:<topic_slug>"`、`source_turn_range="habit_obs"`、`memory_epoch += 1` CAS）及 `resolve_open_loop(loop_id, status="completed")`（供 L2 待办/日程完成时闭环 `memory_open_loops`） | `T9-03` / R02, R07, R11, R13 / AC01, AC06, AC09, AC11 |
| 3 | `server.py` | `server.py.bak` | 经 `importlib.import_module` 挂载 `AgentBrain` 与 `RealtimeHub`；保持 `GET /api/status` 现役 `{"studio": "ok", ...}` 不变；`_prepare_chat_turn_context` 注入时间与连续活跃感知块及 `120s` 主动吐槽缝合语境；`_handle_chat_stream_post` / `_handle_chat_post` 支持 `attachment_ids`、两阶段动态有声过渡（永不写 `dialogue_turns`）、L1 并发执行与 L2 两段无锁挂起（保存 `start_clear_epoch`）；在 `KNOWN_PROXY_POST_ROUTES` 之前挂载全部冻结 REST/SSE 路由；`/api/synth/qwen*` 同时支持从 HTTP 头或 JSON Body（转发前剥离）校验租约防幽灵预取；`server_close()` 确定性回收 SSE 与后台定时器 | `T9-04`, `T9-05` / R02, R03, R07, R09, R10, R11 / AC01, AC02, AC06, AC07, AC08, AC09 |
| 4 | `index.html` | `index.html.bak` | 工作台新增图片粘贴/上传预览条、默认折叠「参考来源」、L2 `[允许] [拒绝]` 确认卡、倒计时/番茄钟轻面板；由 `T9-06` 一次性完整落地 `/?mode=pet&client_id=pet-main` 透明全身桌宠底座（冻结 23 项静态 DOM ID 超集、单一 `#petMiniTextarea` 含 IME `Enter` 守卫、`#stage-canvas` 捕获态事件阻断与 `stage.followPointer=false`）、`96×144` 离屏 2D Canvas 1-bit Alpha 穿透掩码（`3×3` 八邻域膨胀 + 归一化 `uiRects` FNV-1a 去重 + 胶囊兜底）、`meguminPet` ⇄ `megumin:native` 双向桥接及 `14` 个新增不可枚举钩子（供 Task 10 `T10-02` 幂等复用） | `T9-06` / R04, R05, R07, R10, R12 / AC03, AC04, AC06, AC08, AC10 |
| 5 | `style.css` | `style.css.bak` | 图片预览芯片、折叠参考来源卡片、L2 审批按钮条、计时器徽标样式及 `html.pet-mode` 全透明背景（`.studio-app { display: block !important; width: 100vw !important; height: 100vh !important; min-height: 0 !important; }` 防窄屏 `52px` Grid 压扁、`.stage-loading` 去黑底模糊、`#stage-canvas` `pointer-events: none`）、悬浮气泡、迷你输入栏样式，保障 Studio `1440×900` 各状态 `overlapPx2 === 0` | `T9-06` / R04, R12, R15 / AC03, AC10, AC13 |
| 6 | `js/dialogue-controller.js` | `js__dialogue-controller.js.bak` | 纯 ESM（裸 `jsc -m` 零 DOM 依赖）支持 `attachment_ids`、NDJSON `transition`/`tool_status`/`l2_confirm_required`/`citations`、**独立于 `_activePrefetch` 的过渡与 `seg0` 预合成专用槽位 `_transitionSeg0Prefetch`**（`keepSessionOpen: false` 隔离 `clause0a/0b`）、`doneMeta.awaiting_confirmation` 跳过 `handleFallbackTurn`、默认 `enableServerInterrupt=false` 单测隔离、SSE 镜像消费、`audio_owner` 非活跃端静音演出及 TTS `payload` 注入可选 `client_id`/`lease_epoch` 穿透 `tts-audio-bus.js` | `T9-06` / R01, R07, R09, R10, R12 / AC01, AC06, AC07, AC08, AC10, AC12 |

**新增文件（共 `3` 个 Studio Python 标准库文件）**：
- `Megumin_Live2D_Studio/agent_brain.py`：智能体大脑核心（时间活跃感知、内存图片暂存池、双引擎搜索/网页读取、`gemini-4-hydrogen` 看图、L1/L2 工具沙盒、`agent_state.sqlite3` `4` 表引擎、动态过渡规划与 EventKit 桥接）。
- `Megumin_Live2D_Studio/realtime_hub.py`：实时同步与并发仲裁中心（有界 SSE 总线、`audio_owner` 租约状态机、`P0..P3` 四级仲裁器、`active_proactive_context` `120s` 槽与后台 `1s` 定时提醒守护线程）。
- `Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`：独立离线回归测试套件（覆盖 `AC01`–`AC12`）。

---

## 二、智能体大脑总体架构、`llm_config.json` 配置 Schema 与时间/活跃感知（R03, R13 / AC02, AC11）

### 2.1 系统端到端架构与并发数据流（默认设计值）

```mermaid
flowchart TD
    subgraph Clients["多端交互层 (共享同一 :8790 网关与唯一 audio_owner 租约)"]
        ST["浏览器 Studio 工作台 (client_id: studio-uuid8)"]
        PET["macOS 桌宠 WKWebView (?mode=pet&client_id=pet-main)"]
        SWIFT["Task 10 Swift 原生宿主 (ScreenCaptureKit / Vision OCR / EventKit)"]
    end

    subgraph Gateway["StudioHTTPServer (:8790, 100% Python 标准库)"]
        HUB["RealtimeHub: 有界 SSE (max=8, q=64, 8s 心跳) + audio_owner 租约 + P0..P3 仲裁"]
        STAGE["AttachmentStagingPool: 12MB 内存暂存 (<=6张, TTL 120s, 零落盘)"]
        TEMP["TemporalActivityTracker: 本地日期/8档时段/会话间隔/连续活跃时长 (<2ms)"]
        PLAN["Phase A: 动态有声过渡规划 (5句去重环) + L1/L2 工具路由"]
        L1BOX["L1 只读沙盒 (7类: 时间/双引擎联网/剪贴板/电量+AppleMusic/防逃逸搜文件/日程/看屏)"]
        L2BOX["L2 两段无锁确认机 (3类: 番茄钟提醒/待办日历/安全打开URL或App, 90s CAS)"]
        PHASEB["Phase B: 主对话模型 (DeepSeek / 3.6 Flash / 4 Hydrogen) 流式分段演出"]
        SCHED["1s 守护定时调度器: 到点提醒/番茄钟 -> 非静音后台直接开口播报"]
    end

    subgraph StorageAndCloud["物理隔离三库 + 本机 MLX TTS + 双云端 API"]
        DB1["data/memory.sqlite3 (严保 4 表: 25 轮滑窗 + L0 画像)"]
        DB2["data/memory_ltm.sqlite3 (严保 7 表 WAL: 四层记忆 + upsert_habit_hint)"]
        DB3["data/agent_state.sqlite3 (新增 4 表 WAL: timers / todos / l2_confirmations / meta)"]
        DS["DeepSeek API: /v1/chat/completions + /v1/tools/search + /v1/tools/fetch"]
        GM["Gemini v1beta REST: generateContent (google_search / gemini-4-hydrogen 看图)"]
        TTS["本机 Qwen3-TTS MLX Worker (:18761, 全局单把 LOCK, 流式 /synth_stream)"]
    end

    ST <-->|"POST /api/chat/stream + GET /api/events/stream"| HUB
    PET <-->|"POST /api/chat/stream + GET /api/events/stream"| HUB
    SWIFT -->|"POST /api/perception/screen & /api/proactive/trigger & EventKit"| HUB
    ST -->|"POST /api/attachments/stage"| STAGE
    PET -->|"POST /api/attachments/stage"| STAGE
    HUB --> TEMP --> PLAN
    STAGE --> PLAN
    PLAN -->|"NDJSON transition (keepSessionOpen=false)"| TTS
    PLAN --> L1BOX
    PLAN --> L2BOX
    L1BOX --> DS
    L1BOX --> GM
    STAGE -->|"专门路由 inlineData (thinkingLevel=LOW)"| GM
    L2BOX <--> DB3
    SCHED <--> DB3
    SCHED -->|"空闲非静音直接开口"| HUB
    L1BOX --> PHASEB
    L2BOX -->|"POST /api/tools/confirm CAS 通过"| PHASEB
    PHASEB --> DB1
    PHASEB --> DB2
    PHASEB -->|"仅当前 audio_owner 端驱动发声"| TTS
```

### 2.2 `config/llm_config.json` 顶层 `"agent_brain"` 配置 Schema（默认设计值，R03–R10, R13 / AC02–AC08, AC11）

保持 `config/llm_config.json` 既有顶层字段、`long_term_memory` 与 `model_profiles` 一字不改（且 `GET /api/llm/config` 中 `available_models[i]` 保持精确 `11` 键不变，仅在响应顶层新增脱敏摘要 `"agent_capabilities"`），在 `llm_config.json` 顶层新增经 `STAT_MTIME_CACHE` 按请求热加载的 `"agent_brain"` 对象：

```json
{
  "agent_brain": {
    "enabled": true,
    "temporal_context_enabled": true,
    "idle_reset_threshold_s": 900,
    "voiced_transition_enabled": true,
    "transition_ja_max_chars": 45,
    "transition_zh_max_chars": 32,
    "transition_dedup_window": 5,
    "vision_enabled": true,
    "vision_model": "gemini-4-hydrogen",
    "vision_thinking_level": "LOW",
    "vision_max_output_tokens": 1536,
    "vision_timeout_s": 18,
    "attachment_max_bytes": 6291456,
    "attachment_ttl_s": 120,
    "attachment_max_items": 6,
    "web_search_enabled": true,
    "deepseek_search_count": 5,
    "deepseek_tool_timeout_s": 8,
    "gemini_search_model": "gemini-3.6-flash",
    "gemini_search_timeout_s": 10,
    "local_search_allowed_roots": [
      "~/Desktop",
      "~/Documents",
      "~/Downloads"
    ],
    "local_search_max_file_bytes": 65536,
    "local_search_max_total_bytes": 12288,
    "local_search_max_files_scanned": 1500,
    "local_search_timeout_s": 2.5,
    "l2_confirm_timeout_s": 90,
    "timer_tick_interval_s": 1.0,
    "sse_max_subscribers": 8,
    "sse_queue_maxsize": 64,
    "sse_heartbeat_interval_s": 8.0,
    "audio_lease_ttl_s": 45.0,
    "audio_lease_disconnect_grace_s": 5.0,
    "proactive_quiet_after_turn_s": 12.0,
    "proactive_context_ttl_s": 120.0
  }
}
```

### 2.3 本机时间、8 档自然时段、会话间隔与连续活跃时长算法（R03 / AC02）

1. **8 档自然时段确定性映射（默认设计值）**：
   基于宿主机本地时区 `datetime.datetime.now().astimezone()`（测试支持注入 `now_ts` 与 `tz`）：
   - `00:00–04:59`：`凌晨`（熬夜关怀敏感期）；`05:00–07:59`：`清晨`；`08:00–10:59`：`上午`；`11:00–12:59`：`正午`；
   - `13:00–16:59`：`午后`；`17:00–18:59`：`傍晚`；`19:00–22:59`：`夜晚`；`23:00–23:59`：`深夜`。
2. **零阻塞连续活跃时长追踪（`TemporalActivityTracker`）**：
   - 后台每 `20s` 异步采样一次 macOS `["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4"]` 解析 `"HIDIdleTime" = <nanoseconds>`（或优先消费客户端 `POST /api/sync/activity` 上报的 `host_idle_seconds`），缓存于内存原子快照，使同步对话热路径读取耗时 **`< 0.1ms`**（零子进程阻塞）。
   - 当检测到 `idle_seconds >= idle_reset_threshold_s`（默认 `900s` = `15 分钟`），标记用户曾离开电脑，待下次 `idle_seconds < 30s` 或发起新对话时重置 `active_segment_started_at = now`；连续活跃时长 `continuous_active_minutes = floor((now - active_segment_started_at) / 60)`。
   - 距上次对话间隔 `since_last_turn`：读取 `SQLiteMemoryStore` 最后一轮 `timestamp`（或 `agent_runtime_meta.last_turn_ts`），格式化为 `首次对话` / `刚刚（<1分钟）` / `N分钟前` / `N小时M分钟前` / `N天前`。
3. **注入格式与绝对排除红线**：
   - 拼入 `dynamic_context` 块：`[当前本机时间与陪伴状态]\n当前本机时间：2026-12-15（周二）23:35（深夜）｜距上次对话：2小时15分钟前｜本机当前连续活跃：1小时48分钟。`
   - **硬排除断言**：代码与工具注册表中**严禁包含任何城市、经纬度、IP 地理位置定位（注：调用 DeepSeek `/v1/tools/search` 时显式不传或传空 `localization: ""`）及天气 API/提示词字段**。

---

## 三、第三伴生库 `data/agent_state.sqlite3` 精确 4 表 DDL 与 `upsert_habit_hint`（R02, R07, R08, R11 / AC01, AC06, AC09）

### 3.1 `resolve_agent_db_path` 派生规则与 `4` 表 SQL DDL（默认设计值）

`agent_brain.resolve_agent_db_path(memory_db_path: str | os.PathLike[str], memory_backend: str = "sqlite") -> pathlib.Path` 幂等返回 `pathlib.Path` 对象：
- `:memory:` 或 `memory_backend != "sqlite"` -> `pathlib.Path(":memory:")`；
- 凡 `pathlib.Path(memory_db_path).name == "memory.sqlite3"`（含正式 `data/memory.sqlite3` 与临时目录 `td / "memory.sqlite3"`） -> 同目录 `pathlib.Path(memory_db_path).with_name("agent_state.sqlite3")`；
- 其余任意隔离测试库 `<stem>.sqlite3`（如 `/tmp/megumin_task9_e2e.sqlite3`） -> 同目录 `with_name("<stem>_agent.sqlite3")`（如 `/tmp/megumin_task9_e2e_agent.sqlite3`）。

初始化时开启 `PRAGMA journal_mode = WAL`、`PRAGMA synchronous = NORMAL`、`PRAGMA foreign_keys = ON`、`PRAGMA busy_timeout = 5000`，建立精确 **`4` 张表**：

```sql
-- 1. 倒计时 / 番茄钟 / 定时提醒持久化表
CREATE TABLE IF NOT EXISTS agent_timers (
    timer_id          TEXT    PRIMARY KEY,
    kind              TEXT    NOT NULL CHECK (kind IN ('countdown', 'pomodoro', 'reminder')),
    title             TEXT    NOT NULL,
    detail            TEXT    NOT NULL DEFAULT '',
    duration_sec      INTEGER NOT NULL DEFAULT 0 CHECK (duration_sec >= 0),
    fire_at_ts        REAL    NOT NULL,
    pomodoro_phase    TEXT    NOT NULL DEFAULT 'focus' CHECK (pomodoro_phase IN ('focus', 'short_break', 'long_break', 'none')),
    pomodoro_cycle    INTEGER NOT NULL DEFAULT 1 CHECK (pomodoro_cycle >= 1),
    status            TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'firing', 'fired', 'cancelled')),
    voice_announce    INTEGER NOT NULL DEFAULT 1 CHECK (voice_announce IN (0, 1)),
    linked_loop_id    TEXT    NOT NULL DEFAULT '',
    origin_client_id  TEXT    NOT NULL DEFAULT '',
    created_at        REAL    NOT NULL,
    updated_at        REAL    NOT NULL,
    fired_at          REAL
);

CREATE INDEX IF NOT EXISTS idx_agent_timers_due
    ON agent_timers (status, fire_at_ts ASC);

-- 2. 本地备忘与待办日程表（与 EventKit 及 Task 8 memory_open_loops 联动）
CREATE TABLE IF NOT EXISTS agent_todos (
    todo_id           TEXT    PRIMARY KEY,
    kind              TEXT    NOT NULL DEFAULT 'todo' CHECK (kind IN ('todo', 'memo', 'calendar_event', 'reminder_item')),
    title             TEXT    NOT NULL,
    notes             TEXT    NOT NULL DEFAULT '',
    start_iso         TEXT,
    due_iso           TEXT,
    priority          INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN 0 AND 9),
    status            TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'completed', 'cancelled')),
    linked_loop_id    TEXT    NOT NULL DEFAULT '',
    eventkit_uid      TEXT    NOT NULL DEFAULT '',
    sync_source       TEXT    NOT NULL DEFAULT 'studio' CHECK (sync_source IN ('studio', 'eventkit')),
    created_at        REAL    NOT NULL,
    updated_at        REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_todos_status_due
    ON agent_todos (status, due_iso ASC);

-- 3. L2 副作用工具跨端幂等确认与审计表
CREATE TABLE IF NOT EXISTS agent_l2_confirmations (
    confirm_id            TEXT    PRIMARY KEY,
    turn_epoch            INTEGER NOT NULL DEFAULT 0,
    start_clear_epoch     INTEGER NOT NULL DEFAULT 0,
    tool_name             TEXT    NOT NULL,
    title_zh              TEXT    NOT NULL,
    summary_zh            TEXT    NOT NULL,
    args_redacted_json    TEXT    NOT NULL DEFAULT '{}',
    preview_fields_json   TEXT    NOT NULL DEFAULT '[]',
    user_message          TEXT    NOT NULL DEFAULT '',
    model_profile         TEXT    NOT NULL DEFAULT 'deepseek',
    status                TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN (
                              'pending', 'approved', 'rejected', 'expired', 'executed', 'failed'
                          )),
    origin_client_id      TEXT    NOT NULL DEFAULT '',
    decided_by_client_id  TEXT    NOT NULL DEFAULT '',
    expires_at            REAL    NOT NULL,
    result_json           TEXT    NOT NULL DEFAULT '{}',
    created_at            REAL    NOT NULL,
    updated_at            REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_l2_pending_exp
    ON agent_l2_confirmations (status, expires_at ASC);

-- 4. 智能体运行态键值元数据表
CREATE TABLE IF NOT EXISTS agent_runtime_meta (
    meta_key    TEXT PRIMARY KEY,
    meta_value  TEXT NOT NULL,
    updated_at  REAL NOT NULL
);
```

### 3.2 `memory_consolidator.py` 新增 `upsert_habit_hint` 与 `resolve_open_loop` 安全协议（R02, R07, R11, R13 / AC06, AC09, AC11）

针对已核实代码事实——现役 `memory_consolidator.upsert_manual_item(self, payload, ...)` 在 `ON CONFLICT(profile_key) DO UPDATE` 时会无条件用 `excluded.pinned` 覆写旧行并硬写 `source_turn_range = 'manual'` 且硬写 `loop.status = 'open'`（board `#9` §4、`#18` 二.4）——在 `memory_consolidator.py` 新增两个专用方法：
1. **`upsert_habit_hint(self, payload, *, store=None, now_ts=None, tz=None)`**：
   - 标准批量包裹键统一为 **`"items"`**（同时兼容 `payload.get("items") or payload.get("habits")` 及单条扁平 dict）；校验 `topic_slug` 严格匹配 **ASCII 正则 `^[a-z0-9_]{2,40}\Z`**（严禁使用在 Python 中会放行中文字符的 `str.isalnum()`），合成确定性主键 `profile_key = f"habit:screen:{topic_slug}"`，固定 `category = "habit"`，`confidence` 钳位 `[0.50, 0.95]`。
   - 复用四重安全门：`contains_secret_pattern` 命中返回 `(400, {"ok": False, "error_code": "SECRET_REJECTED", ...})`；按现役真实**单位置参数签名**调用 `_is_canon_persona_poison(profile_key, is_key_or_label=True) or _is_canon_persona_poison(clean_label, is_key_or_label=True) or _is_canon_persona_poison(clean_val)` 命中返回 `(400, {"ok": False, "error_code": "INVALID_MEMORY_KEY", ...})`；入参 `value_text` 拒绝换行且限 `<= 120` 字，经 `sanitize_memory_text` 单行化剥离二阶伪指令头并裁剪 `display_label <= 32` 字、`value_text <= 80` 字。
   - 在 `with self._db_lock:` -> `BEGIN IMMEDIATE` 事务内：先查询 `SELECT pinned FROM memory_core_profile WHERE profile_key = ?`；**若既有行存在且 `int(row["pinned"]) == 1`，立即跳过写入并返回 `(200, {"ok": True, "skipped_pinned": True, "item_id": profile_key, ...})`**，100% 保护用户手动置顶条目！否则写入 `pinned = 0, source_turn_range = 'habit_obs'`，并原子执行 `UPDATE memory_consolidation_state SET memory_epoch = memory_epoch + 1` 后调用 `self._rebuild_snapshot_locked()`，彻底阻断飞行中 Task 8 L2 睡眠整理的陈旧覆写。
2. **`resolve_open_loop(self, loop_id: str, status: str = "completed", *, now_ts=None)`**：
   - 校验 `status in VALID_LOOP_CLOSURE_STATUS`（`"completed" | "expired" | "cancelled"`），在 `self._db_lock` 与 `BEGIN IMMEDIATE` 内将 `memory_open_loops` 对应 `loop_id` 的 `status` 更新为目标状态，递增 `memory_epoch += 1` 并调用 `self._rebuild_snapshot_locked()`（供 L2 `manage_todo_calendar` `complete` 操作闭环 `loop_ek_<hash8>`，而 `delete` 操作直接复用现役 `delete_item("loop", loop_id)`）。

---

## 四、双引擎联网搜索/正文读取与 `gemini-4-hydrogen` 多模态看图协议（R04, R05, R13 / AC03, AC04, AC11）

### 4.1 双引擎智能分流矩阵与真实外部 REST 协议边界（已核实协议 + 默认设计值）

| 场景 / 维度 | 主选引擎 | 互为故障兜底引擎 | 真实协议请求与红队避雷硬约束 |
|---|---|---|---|
| 中文/国内时效资讯、本土梗、国内站点查询 | **DeepSeek Search REST**<br>`POST https://api.deepseek.com/v1/tools/search` | **Gemini Google Search REST**<br>`POST .../v1beta/models/{model}:generateContent` | **已核实约束**：DeepSeek `query` 与 `ori_question` **硬限 `1..128` Unicode 字符且非全空白**（超 `128` 字必报 `400`/`422`，发送前必须清洗换行并裁剪 `query[:128].strip()`），`count: 5`，`localization: ""`（禁传 IP），`Authorization: Bearer <DEEPSEEK_API_KEY>`。HTTP `401/402/403/408/422/429/5xx`、超时、缺 Key 或 `results == []` 自动切 Gemini。 |
| 显式安全外网 URL 正文提取 | **DeepSeek Fetch REST**<br>`POST https://api.deepseek.com/v1/tools/fetch` | 标准库 `KeepAliveHTTPSPool.open_stream` 限流直取（`stream.read(262145)` 限 `256KB`，手动最多 `3` 跳且每跳重过 SSRF 校验）或 Gemini `google_search` | **已核实约束**：`url` 限 `1..8192` 字符合法 `http(s)`，**严禁含 `user:pass@` 内嵌凭据**，且前置及每跳重定向必过 **SSRF 防火墙**（展开 `ip.ipv4_mapped` 拦截 `::ffff:127.0.0.1`、回环/链路本地/RFC1918 私网及 `:8790`/`:18761`）。返回 `{title, content}` Markdown 正文裁剪至 `<= 6000` 字并脱敏。 |
| 英文/海外技术文档、国际实时新闻、全球综合查询 | **Gemini Google Search REST**<br>`POST .../v1beta/models/gemini-3.6-flash:generateContent` | **DeepSeek Search REST**<br>`POST https://api.deepseek.com/v1/tools/search` | **已核实四大铁律**：① 认证必走请求头 **`x-goog-api-key: <GEMINI_API_KEY>`**（严禁 URL `?key=`）；② `tools: [{"google_search": {}}]` **严禁**同请求混传 `functionDeclarations` 或无 Schema 的 `responseMimeType: "application/json"`（防 `400` 或 `groundingChunks` 静默丢失）；③ 遍历 `candidates[0].content.parts` **必滤 `part.get("thought") is True`**；④ 从 `groundingMetadata.groundingChunks[*].web.{uri, title}` 提取引用（兼容 `vertexaisearch.cloud.google.com/grounding-api-redirect/...`）。 |
| 多模态看图（贴图 / 上传 / 框选截图 / 自动升格看屏） | **固定专门路由 `gemini-4-hydrogen`**<br>`POST .../v1beta/models/gemini-4-hydrogen:generateContent` | 无 `GEMINI_API_KEY` 时返回清晰配置提示并由惠惠口吻告知补配魔力源 | **已核实参数红线**：`inlineData.mimeType` 限 `image/jpeg`、`image/png`、`image/webp`，`inlineData.data` 剥离 `data:...;base64,` 前缀传纯 Base64；`generationConfig` 仅设 `{"maxOutputTokens": 1536, "thinkingConfig": {"thinkingLevel": "LOW"}}`（**`gemini-4-hydrogen` 严禁传 `"MINIMAL"`、`temperature` 或 `include_thoughts`，否则必报 `400`**）。 |

**`KeepAliveHTTPSPool` 代理异常加固（闭环 board `#10` Dim 3.4）**：`llm_client.KeepAliveHTTPSPool._resolve_route()` 在遇到宿主机配置 `ALL_PROXY=socks5://...` 时会抛出原生 `ValueError("Unsupported proxy URL scheme: 'socks5'")`。`agent_brain.py` 所有出站包装器统一捕获 `(llm_client.LLMClientError, urllib.error.URLError, TimeoutError, socket.timeout, http.client.HTTPException, OSError, ValueError)`，将其转化为工具级 `degraded` 结果触发另一引擎兜底或惠惠口吻软圆场，绝不冒泡为网关 HTTP `500`。

**为什么生产架构锁定独立 `/v1/tools/{search,fetch}` 而非在多轮对话流开启内置 `deepseek_web_search`（已核实协议权衡）**：
`deepseek-flash` 在 `/v1/chat/completions` 开启内置 `deepseek_web_search` 时，服务端返回的 `message` 含扩展字段 `server_tool_calls` 并要求后续多轮原样回传，不仅与受锁 `SQLiteMemoryStore` 的双语分段历史结构冲突、无法在用户切换至 `gemini_flash` / `gemini_hydrogen` 时跨模型复用，还会阻塞首包数秒无法先行播报惠惠动态过渡台词。采用独立 `/v1/tools/{search,fetch}` 既 100% 跨三模型通用、保持多轮历史纯净，又能精确拿到结构化 `results[{title, url, summary}]`。

### 4.2 内存零落盘图片暂存池 `AttachmentStagingPool` 与折叠「参考来源」防 XSS 协议（R04, R05 / AC03, AC04）

1. **`POST /api/attachments/stage` 纯内存生命周期**：
   - 请求上限 `MAX_MULTIMODAL_BODY_BYTES = 12 * 1024 * 1024`（`12MB`）；校验 `mime_type in {"image/jpeg", "image/png", "image/webp"}`，解码校验 PNG/JPEG/WebP 魔数头且二进制长度 `16 <= len(raw_bytes) <= 6 * 1024 * 1024`（`6MB`）。
   - 生成 `attachment_id = "att_" + secrets.token_hex(12)`，存入 `OrderedDict`（上限 `6` 项，超出淘汰最老项；TTL `120s`，每次访问惰性清理过期项；消费完毕或 `server_close()` 清空引用）。**全生命周期 `0` 次 `open(..., "wb")` 写盘、`0` 次写入任何 SQLite 表、`0` 次进入 SSE 载荷（SSE 仅传轻量元数据 `{attachment_id, source, width, height, mime_type}`）**。
2. **折叠「参考来源」净化与双端差异化呈现**：
   - 后端 `sanitize_citations(raw_list)`：逐条用 `urllib.parse.urlsplit(url)` 校验 `scheme in ("https", "http")`、非空合法 `hostname`、无控制字符、且非回环/私网地址；按规范化 URL 去重，最多保留 Top `6` 条 `{"index": 1..6, "title": clean_single_line_title, "url": safe_url, "domain": hostname, "engine": "deepseek"|"gemini"}`。
   - 提示词强约束主对话模型：**严禁在 `segments[*].ja` 或 `segments[*].zh` 口播台词中念出任何 `https://` 网址或 `[1]` 角标**，完全化为惠惠消化后的自然口语转述。
   - **桌宠迷你气泡（`?mode=pet`）**：仅渲染纯净 `segments[*].zh`（及可选日文副字幕），不渲染任何外链。
   - **完整 Studio 聊天记录**：当 `done.citations.length > 0` 时，在该轮惠惠消息卡片底部以纯 `document.createElement('details')`（`className = "chat-citations"`, 默认不设 `open` 属性即折叠）构建 `📚 参考来源 (N)`，内部列表项使用 `const a = document.createElement('a')`，二次校验 `new URL(item.url).protocol` 属于 `http:` 或 `https:` 后赋 `a.href = item.url`、`a.target = "_blank"`、`a.rel = "noopener noreferrer"`、`a.textContent = item.title || item.domain`，从根源杜绝 XSS。

---

## 五、L1/L2 分级工具箱安全沙盒、两段无锁 CAS 确认与后台定时开口提醒（R06, R07, R08 / AC05, AC06）

### 5.1 L1（7 类静默只读）与 L2（3 类暂停确认）注册表总览（默认设计值）

| 级别 | 工具标识 `tool_name` | 核心能力与入参 Schema | 安全边界与超时控制 |
|---|---|---|---|
| **L1** | `get_temporal_activity_context` | `{}` -> 返回本机时间、8 档时段、上次对话间隔、连续活跃分钟数 | 纯内存 `< 0.5ms`，零定位/零天气 |
| **L1** | `web_search` / `web_fetch_url` | `{"query": "...", "region_hint": "cn"\|"global"}` / `{"url": "https://..."}` | `128` 字裁剪；SSRF（含 `ip.ipv4_mapped` 与手动 `<= 3` 跳每跳重验）私网/回环/`:8790`/`:18761` 阻断；`open_stream` `262145B` 限流；双引擎总超时 `14s`；正文脱敏 |
| **L1** | `read_clipboard_info` | `{}` -> 读取剪贴板纯文本摘要（`<= 4KB`）或剪贴板内图像尺寸存在性提示 | `["/usr/bin/pbpaste"]` `shell=False` 超时 `1.0s`；输出必过 `_MULTI_SECRET_RE` + 高熵脱敏 |
| **L1** | `get_system_and_music_status` | `{}` -> 读取电池电量/充放电态、CPU/内存概况及 **Apple Music 当前播放曲目** | `["/usr/bin/pmset", "-g", "batt"]` + **零拼接静态常量 `["/usr/bin/osascript", "-e", _STATIC_MUSIC_SCRIPT]`**，`shell=False`，超时 `1.5s` |
| **L1** | `search_local_files` | `{"keywords": ["..."], "scope_dir": "Desktop"\|"Documents"\|"Downloads", "file_ext": ""}` | `session_granted_dirs` 仅限本地用户 UI 显式授权（禁 LLM 参数自授权）；原始路径 `os.open(..., O_NOFOLLOW)` + 祖先目录非软链 + `realpath` 闭合；全量敏感凭据/钥匙串/二进制黑名单；单文件 `<= 64KB`、总计 `<= 12KB`、`<= 1500` 文件、超时 `2.5s` |
| **L1** | `query_timers_and_schedule` | `{"range_days": 3}` -> 汇总 `agent_timers`、`agent_todos`、Task 8 `memory_open_loops` 及 EventKit 内存快照 | 纯本地只读 `< 2ms` |
| **L1** | `read_screen_context` | `{"need_visual": false\|true, "question": "..."}` -> 读最新脱敏看屏快照或发 SSE `screen_capture_requested` 抓帧交 `gemini-4-hydrogen` | `need_visual=true` 时若无在线 `pet` 或 `screen_mode=="L0"` 则 **`0ms` 即时跳过**；在线时超时 `3.5s`；纯内存 TTL `300s` 零落盘 |
| **L2** | `manage_timer_pomodoro` | `{"op": "create"\|"modify"\|"cancel", "kind": "countdown"\|"pomodoro"\|"reminder", "title": "...", "duration_sec": 1500, "fire_at_iso": null, "voice_announce": true}` | 需 `[允许]` 后写 `agent_timers`（重要定时提醒可选同步 `memory_open_loops`） |
| **L2** | `manage_todo_calendar` | `{"op": "create"\|"update"\|"complete"\|"delete", "kind": "todo"\|"memo"\|"calendar_event"\|"reminder_item", "title": "...", "due_iso": "...", "start_iso": null, "notes": "", "todo_id": "", "eventkit_uid": ""}` | 需 `[允许]`（兼容 `"cancel" -> "delete"`）；`pet-main` 在线按 `full_access` `4.0s` / `not_determined` `15.0s` 双档超时走反向 RPC，离线/`denied` `0ms` 回退 `agent_todos` 并联动 `loop_ek_<hash8>` |
| **L2** | `open_url_or_app` | `{"target_type": "url"\|"app", "url": "https://...", "app_name": "Music"}` | 需 `[允许]`（确认卡展示真实 `.app` 路径与 `bundleIdentifier`）；URL 限 `http(s)` 外网；App 校验三大 Applications 目录真实 `.app` 路径，禁 `Terminal`/`iTerm`/`Warp`/`Alacritty`/`kitty`/`WezTerm`/`Ghostty`/`Hyper`/`Script Editor`/`Automator`/`Shortcuts` 与 `--args` |

**Apple Music 零注入静态 AppleScript 常量（已核实 macOS 语法，零外部字符串拼接）**：
```python
_STATIC_APPLE_MUSIC_APPLESCRIPT = (
    'if application "Music" is running then\n'
    '  tell application "Music"\n'
    '    set pState to (player state as string)\n'
    '    if pState is "playing" or pState is "paused" then\n'
    '      set tName to name of current track\n'
    '      set tArtist to artist of current track\n'
    '      set tAlbum to album of current track\n'
    '      return pState & "\\t" & tName & "\\t" & tArtist & "\\t" & tAlbum\n'
    '    else\n'
    '      return pState\n'
    '    end if\n'
    '  end tell\n'
    'else\n'
    '  return "not_running"\n'
    'end if'
)
```

**`search_local_files` 防软链逃逸与全量敏感黑名单校验函数**：
```python
FORBIDDEN_DIR_AND_FILE_NAMES = frozenset({
    ".env", ".git", ".ssh", ".gnupg", ".aws", ".kube", ".npmrc", ".pypirc", ".netrc",
    "keychains", "cookies", "login data", "web data", "local state", "id_rsa", "id_ed25519",
})
FORBIDDEN_FILE_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".kdbx", ".keychain-db", ".sqlite", ".sqlite3",
    ".sqlite3-wal", ".sqlite3-shm", ".db", ".db-wal", ".bak",
)

def _has_symlink_or_forbidden_component(candidate_path: str, allowed_root: str) -> bool:
    rel = os.path.relpath(candidate_path, allowed_root)
    if rel.startswith(".."):
        return True
    cur = allowed_root
    for part in rel.split(os.sep):
        if not part or part == ".":
            continue
        low = part.lower()
        if low in FORBIDDEN_DIR_AND_FILE_NAMES or low.startswith((".env.", "id_rsa", "id_ed25519")):
            return True
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            return True
    return False

def open_safe_text_file_nofollow(candidate_path: str, allowed_real_roots: tuple[str, ...], max_bytes: int = 65536) -> str | None:
    low_name = os.path.basename(candidate_path).lower()
    if low_name.endswith(FORBIDDEN_FILE_SUFFIXES):
        return None
    matched_roots = [r for r in allowed_real_roots if os.path.abspath(candidate_path).startswith(r.rstrip(os.sep) + os.sep)]
    if not matched_roots or _has_symlink_or_forbidden_component(os.path.abspath(candidate_path), matched_roots[0]):
        return None
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        # 先对未 realpath 的原始路径施加 O_NOFOLLOW 原子打开，根绝软链与 TOCTOU 替换
        fd = os.open(candidate_path, flags)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        real_target = os.path.realpath(candidate_path)
        if not (st.st_mode & 0o100000) or st.st_size <= 0:
            return None
        if not any(real_target.startswith(root.rstrip(os.sep) + os.sep) for root in allowed_real_roots):
            return None
        raw = os.read(fd, min(max_bytes, st.st_size))
    finally:
        os.close(fd)
    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", errors="replace")
```

### 5.2 L2 两段无锁挂起与跨端 SQLite CAS 幂等确认状态机（闭环 board `#10` Dim 1.1，R07 / AC06）

```mermaid
stateDiagram-v2
    [*] --> Pending: "Phase A 写 agent_l2_confirmations (TTL 90s)\n立即释放 self.chat_lock 并结束首段 HTTP 流\n广播 SSE l2_confirm_required 至 Studio + 桌宠"
    Pending --> Approved: "任一端 POST /api/tools/confirm (decision=approve)\nSQLite BEGIN IMMEDIATE CAS (rowcount == 1)\n广播 SSE l2_confirm_resolved 收起双端按钮"
    Pending --> Rejected: "任一端 POST /api/tools/confirm (decision=reject)\nSQLite BEGIN IMMEDIATE CAS (rowcount == 1)\n广播 SSE l2_confirm_resolved"
    Pending --> Expired: "1s 守护调度器检出 now >= expires_at\nSQLite CAS status='expired'\n广播 SSE l2_confirm_resolved + 自然取消收尾台词"
    Approved --> Executed: "执行唯一一次 L2 副作用工具\n流式生成并广播惠惠完成反馈 segments"
    Approved --> Failed: "工具执行异常 (脱敏记录)\n流式生成惠惠傲娇致歉 segments"
    Rejected --> [*]: "不执行任何副作用\n流式生成惠惠顺势接话 segments"
    Expired --> [*]
    Executed --> [*]
    Failed --> [*]
```

- **绝对无锁挂起、防误播报错与防跨清空脏写铁律**：
  1. Phase A 绝不在 `StudioHandler` 请求线程内 `Event.wait(90)`，也绝不跨请求持有 `self.chat_lock`；在待确认的 `90s` 期间，`GET /api/chat/history`、`DELETE /api/chat/history`、`GET /api/sync/state` 与 `POST /api/chat/interrupt` 均 `0ms` 畅通无阻；
  2. 流式响应在 `l2_confirm_required` 后以 `{"type": "done", "ok": true, "awaiting_confirmation": true, "confirm_id": cid, "segments": []}` 收尾——前端 `DialogueController` 检测到 `doneMeta.awaiting_confirmation === true` 时**必须跳过 `handleFallbackTurn`**（严防因 `segments.length === 0` 误触发 `invalid_json_fallback` 报错语音覆盖确认卡！），等待 `transition` 语音自然播完后置 `setAnticipationActive(false)` 并保持 L2 确认卡；非流式 `POST /api/chat` 遇 L2 挂起时直接返回 `200 {"ok": True, "awaiting_confirmation": True, "confirm_id": cid, "confirm": {...}, "segments": [transition_seg]}`；
  3. **`transition` 过渡台词永不写入 `SQLiteMemoryStore.dialogue_turns` 或 `memory_turn_archive`**（严保 25 轮短期滑窗零水话污染）；Phase A 在 `agent_l2_confirmations.start_clear_epoch` 记录当刻 `memory_clear_epoch`，Phase B 执行完毕后仅当 `cur_clear_epoch == start_clear_epoch` 时才将 `(user_message, phase_b_segments)` 合并为一轮对话落库，若用户已在等待期间点击了「清空短期/清空全部」则跳过旧会话历史回写。
- **并发重放幂等响应**：当用户在桌宠气泡与浏览器工作台几乎同一毫秒点击按钮时，第二个到达的 `POST /api/tools/confirm` 在 `UPDATE ... WHERE confirm_id = ? AND status = 'pending' AND expires_at > ?` 中得到 `rowcount == 0`，服务端直接读取当前状态返回 `200 {"ok": True, "confirm_id": cid, "idempotent_replay": True, "status": cur_status, "segments": []}`，零重复执行、零报错弹窗。

### 5.3 后台 `1s` 定时提醒/番茄钟非阻塞执行器调度与到点直接开口机制（闭环 `#17` High-1，R08 / AC06）

- `RealtimeHub` 内置单守护线程 `_timer_loop`（每 `1.0s` 仅做毫秒级 SQLite 扫描与状态抢占，**绝对禁止在 `_timer_loop` 线程内同步发起云端 LLM 请求阻塞其他计时器或 `90s` L2 超时回收**）：
  1. 在 `BEGIN IMMEDIATE` 内将 `status='active' AND fire_at_ts <= now` 的到期行原子抢占为 `status='firing'`（完成后置 `status='fired', fired_at=now`；若为 `pomodoro` `focus` 结束，自动推进休息阶段建议或按配置派生 `short_break` `300s`），立即广播 SSE `timer_fired` 并将提醒词生成任务投递至有界单线程执行器 `_timer_announce_executor`（单次云端生成超时 **`4.0s`**，超时或断网立即无缝降级为内置原著惠惠口吻本地提醒台词，确保离线亦准点开口）。
  2. 生成返回准备广播 `proactive_utterance` 前**二次原子校验 `chat_lock`、`chat_epoch` 与发声门控** `voice_allowed = (row["voice_announce"] == 1) and (not sync_state.global_muted) and (sync_state.pet_focus_mode == "normal")`：
  3. **若此刻仍无 P0 用户对话在途且无 `pending` L2 确认**：立即从当前**在线活跃 SSE 订阅池 `_subscribers`** `0s` 即时选举/刷新权威播音端 `audio_target_client_id`（若原 `audio_owner` 仍在池中则沿用并续期，若在 25 分钟番茄钟静默期已过 `45s` TTL 或刚关标签页离线则**立即优先指派在线 `pet-main`，其次最新心跳在线 `studio-*`**，同步递增 `lease_epoch`），广播 SSE `proactive_utterance`（`{"utterance_id": "pro_...", "source": "timer", "timer_id": ..., "segments": [...], "should_speak": voice_allowed, "audio_target_client_id": target_id, "lease_epoch": epoch}`），前端仅当 `myClientId === payload.audio_target_client_id && payload.should_speak` 时调用 `/api/synth/qwen/stream` 开口播报！
  4. **若异步生成途中用户恰已发起 P0 主对话**：自动降级为静默提醒气泡（`should_speak: False` 绝不冲进 P0 抢 `:18761` 锁），若原本 `voice_allowed` 为真则放入有界延迟队列 `_deferred_timer_announcements`（最多 `3` 条，TTL `90s`），待 P0 结束且静默满 `2.5s` 后自动补播语音。

---

## 六、动态有声过渡台词、思考动画与单锁 `:18761` 防自杀预取/无截断流水线（R09 / AC07, AC13）

### 6.1 两阶段流式 NDJSON 协议扩展（100% 向后兼容）

`POST /api/chat/stream` 在保留既有 `{"type": "segment", "index": i, "segment": {...}}`、`{"type": "done", ...}`、`{"type": "error", ...}` 基础上，增量定义三类前置/挂起 NDJSON 行事件：
1. `{"type": "transition", "transition": {"ja": "...", "zh": "...", "emotion": "neutral", "lang": "ja", "intensity": "mid", "flavor": "puzzle"}, "thinking_motion": "00_Puzzle_01", "tool_names": ["web_search"]}`
2. `{"type": "tool_status", "call_id": "tc_1", "tool_name": "web_search", "state": "running"|"completed"|"degraded", "engine": "deepseek"|"gemini", "elapsed_ms": 412}`
3. `{"type": "l2_confirm_required", "confirm": {...}}`（紧接 `{"type": "done", "ok": true, "awaiting_confirmation": true, "confirm_id": "cfm_...", "segments": []}` 干净结束首段 HTTP 流）。

同时 `done` 事件向后兼容新增可选数组字段 `"citations": [...]` 与 `"tool_traces": [...]`。

### 6.2 防 `_activePrefetch` 单槽自杀与 `0.3s` 快工具无截断串行时序（闭环 board `#10` Dim 2.1–2.2）

**已核实代码事实**：
- `Megumin_Live_Playground/worker_qwen.py:29` 全局仅有一把 `LOCK = threading.Lock()`；`/synth` 整句合成期间无法通过断连提前释放 `LOCK`，唯有 `/synth_stream` 每 chunk 刷写支持经 `server.py:3621` `SO_LINGER(1,0)` 瞬时触发 `BrokenPipeError` 释放 `LOCK`。
- `js/dialogue-controller.js:2030` 现役 `startPrefetch(idx)` 第一行会无条件调用 `this._abortActivePrefetch()`！若把过渡尾音期的 `seg0` 预合成放进 `this._activePrefetch`，一旦上游 NDJSON 推来 `seg1` 并触发预取，就会把正在合成的 `seg0` 当场误杀！

**精确隔离状态机设计（默认设计值）**：

```mermaid
sequenceDiagram
    participant U as "用户 / DialogueController"
    participant S as "Studio 网关 (:8790)"
    participant W as "Qwen3 MLX Worker (:18761 单把 LOCK)"
    participant A as "WebAudio / 扬声器"

    U->>S: "POST /api/chat/stream (需联网/看图/搜文件)"
    S-->>U: "NDJSON: type=transition (动态惠惠过渡台词, 5句去重)"
    Note over S: "后端立即并发启动 L1 工具或 gemini-4-hydrogen 看图"
    Note over U: "舞台切思考姿态 + setAnticipationActive(true)"
    U->>W: "POST /api/synth/qwen/stream (过渡句, keepSessionOpen=false)"
    W-->>U: "chunk 1..M (~0.8s 吐完并释放 Worker LOCK!)"
    U->>A: "排入 WebAudio 播放 (总音频时长 ~2.2s, 仍在发声中)"
    S-->>U: "0.3s 快工具完成! NDJSON 连续推来 seg0, seg1"
    Note over U: "seg1 仅缓存在 segments[] 数组, 此时严禁激活 startPrefetch(1)!"
    Note over U: "等待 transitionStreamPromise resolve 确认 :18761 LOCK 已释放"
    U->>W: "专用槽位 _transitionSeg0Prefetch: synthesizeWav(seg0) (流式拉取内存解码)"
    W-->>U: "seg0 AudioBuffer 就绪 (扬声器仍在播过渡语音尾音, 零截断!)"
    A-->>U: "waitForPlaybackEnd(signal): 过渡语音最后一个采样自然播毕"
    U->>A: "playDecodedBuffer(seg0) 零间隙起播正式第 0 段!"
    U->>W: "此刻正式激活标准队列 armOrStartPrefetch(1) 预取 seg1"
```

关键不变量：
1. **全程流式可中断**：过渡语音（`speakStream`）与 `seg0..K-1` 预合成（`synthesizeWav` 内部默认走 `/api/synth/qwen/stream`）**100% 走流式端点**，`0` 次裸调 `/api/synth/qwen`。
2. **微切完全隔离**：过渡语音固定传 `{ keepSessionOpen: false }`，绝不写入 `this._activeContinuationToken`，与正式回复的 `clause0a/0b` 微切会话零交叉。
3. **专用 `_transitionSeg0Prefetch` 槽位与 `enableServerInterrupt` 单测隔离（闭环 `#18` 二.3）**：在 `DialogueController` 新增独立属性 `this._transitionAbortCtrl` 与 `this._transitionSeg0Prefetch`；在 `seg0` 真正开始发声前，`pendingPrefetchIdx` 不指向 `1`，`pushStreamEvent` 收到 `seg1..segK` 只入队 `segments[]` 与 `plans[]`，直到 `seg0` 进入播放态后才调用 `armOrStartPrefetch(1)`。`DialogueController` 构造函数默认 **`this.enableServerInterrupt = Boolean(opts.enableServerInterrupt)`（默认 `false`）**——确保既有受锁单测 `test_task5_streaming_and_zero_desync.py:1973-1985` 调用零参 `ctrl.interrupt()` 及 `clearHistory()` 内部调用 `this.interrupt()` 时保持纯内存中止、**零额外 `fetch` 请求**；仅当 `index.html` 显式注入 `enableServerInterrupt: true`（或显式传 `interrupt({ notifyServer: true, reason })`）且当前确有活跃流或待决 L2 轮次时，才同步 `abort()` 全部本地控制器并以带 `1.5s` 短超时 `AbortSignal` 的 fire-and-forget 方式发送 `POST /api/chat/interrupt`（`.catch(() => {})`）。

---

## 七、有界 SSE 事件总线、`audio_owner` 单活租约与 Task 9 ↔ Task 10 冻结契约全集（R10, R11 / AC08, AC09）

### 7.1 全部冻结 REST / SSE 端点规格总表（置于 `server.py` `KNOWN_PROXY_POST_ROUTES` 之前）

| 端点 | 方法 | 包体上限 | 请求关键字段 | 响应 / 行为契约 |
|---|---|---|---|---|
| `/api/status` | `GET` | - | 现役健康探针（严禁破坏顶层键） | **锁死现役返回结构 `{"studio": "ok", "qwen": {...}}`**（供 Task 10 `BackendSupervisor` 零误判识别 `.externalPreExisting`） |
| `/api/events/stream` | `GET` | - | Query: `client_id` (`pet-main`\|`studio-<uuid8>`), `client_kind` (`pet`\|`studio`); Header: `Last-Event-ID` | `text/event-stream`；`self.close_connection = True`；写超时 `5s`；心跳 `8s`（`: ping <ts>\n\n`）；`MAX_SSE_SUBSCRIBERS = 8`；同 `client_id` 重连踢旧；首帧推 `snapshot` |
| `/api/sync/state` | `GET` / `POST` | `64KB` | 可选增量更新：`costume_state`, `model_profile`, `voice_lang_mode`, `screen_mode` (`L0`..`L3`), `global_muted`, `pet_focus_mode` (`normal`\|`silent_bubble`), `fullscreen_voice_policy` | 返回全量权威共享状态快照，变更时自动广播 `costume_changed` 或 `settings_changed` |
| `/api/sync/lease` | `POST` | `64KB` | `{"client_id": "pet-main", "client_kind": "pet"\|"studio", "action": "acquire"\|"renew"\|"release", "reason": "..."}` | 原子维护 `audio_lease`（TTL `45s`，掉线 `5s` 故障转移，主动播音时按在线池 `0s` 即时选主），变更时广播 `audio_lease_changed` |
| `/api/sync/activity` | `POST` | `64KB` | `{"client_id": "...", "user_typing": false, "host_idle_seconds": 4.2}` | 更新客户端打字防插嘴窗口（`typing_until = now + 6s`）与本机连续活跃计时器 |
| `/api/attachments/stage` | `POST` | **`12MB`** | `{"client_id": "...", "source": "paste"\|"upload"\|"region_capture"\|"screen_auto", "mime_type": "image/jpeg"\|"image/png"\|"image/webp", "data_b64": "...", "width": 1280, "height": 720}` | 冻结主键 `"data_b64"`（兼容 `"data_base64"`）；纯内存校验暂存（解码后 `<= 6MB`，上限 `6` 张，TTL `120s` 零落盘），返回 `{"ok": true, "attachment_id": "att_...", "expires_in_s": 120}` |
| `/api/chat/stream` & `/api/chat` | `POST` | **`64KB`** | 既有字段 + 可选 `client_id`, `attachment_ids: ["att_..."]`, `proactive_reply_to_id: "pro_..."\|null` | 发起端自动抢占 `audio_owner`；若有 `proactive_reply_to_id` 且在 `120s` 内命中则将吐槽缝合入历史上下文 |
| `/api/chat/interrupt` | `POST` | `64KB` | `{"client_id": "...", "reason": "manual_stop"\|"user_stop"\|"manual_costume"\|"focus_mode"}` | 置位当前活跃轮次 `abort_event`，终止在途工具/上游流并广播 `turn_interrupted`（AI `costume_action` 禁调） |
| `/api/tools/confirm` | `POST` | `64KB` | `{"confirm_id": "cfm_...", "decision": "approve"\|"reject", "client_id": "..."}` | SQLite `BEGIN IMMEDIATE` CAS 单次幂等审批（超时 `90s`，校验 `start_clear_epoch` 防跨清空脏写），广播 `l2_confirm_resolved` 并返回/广播续播 `segments` |
| `/api/timers` | `GET`/`POST`/`DELETE` | `64KB` | 查询列表 / 手动创建暂停取消计时器或本地待办 / `?timer_id=...` 或 `?todo_id=...` | 操作 `agent_timers` / `agent_todos`，广播 `timer_updated` |
| `/api/perception/screen` | `POST` | `64KB` | `{"client_id": "pet-main", "captured_at": ..., "screen_mode": "L0".."L3", "frontmost_app": {"bundle_id": ..., "app_name": ..., "window_title": ..., "category": "ide"\|"terminal"\|"office"\|"browser"\|"drawing"\|"game"\|"image_viewer"\|"video"\|"shopping"\|"social"\|"chat"\|"other", "is_fullscreen": false}, "frame_diff_score": 0.22, "ocr_text": "...", "ocr_char_count": 42, "ocr_char_density": 0.15}` | 入站强制执行多模式凭据+高熵二次脱敏，存入内存 `3` 帧环形缓冲（TTL `300s`，零落盘） |
| `/api/perception/screen_frame` | `POST` | **`12MB`** | `{"client_id": "pet-main", "request_id": "scr_...", "mime_type": "image/jpeg", "data_b64": "...", "width": 1440, "height": 900}` | 唤醒等待 `screen_capture_requested`（`3500ms` 超时）的 `read_screen_context` 线程，内存直传 `gemini-4-hydrogen` |
| `/api/proactive/trigger` | `POST` | `64KB` | `{"client_id": "pet-main", "event_type": "scene_switch"\|"long_focus_or_stuck"\|"late_night"\|"welcome_back"\|"visual_change", "screen_mode": "L1"\|"L2"\|"L3", "event_context": "...", "attachment_id": "att_..."\|null, "is_fullscreen": false, "voice_override": "auto"\|"silent_bubble"\|"allow_voice"}` | 冻结主键 `"is_fullscreen"`（兼容 `"is_fullscreen_app"`）；入口及生成返回后双重四级忙闲仲裁（忙时秒回 `accepted: false` 并立即销毁 `source=="screen_auto"` 暂存帧）；放行产出 `pro_*` 短吐槽存内存 `active_proactive_context`（TTL `120s`，未理会不写 `dialogue_turns`），按在线池 `0s` 指派 `audio_target_client_id` 广播 `proactive_utterance` |
| `/api/bridge/eventkit/sync` | `POST` | `64KB` | `{"client_id": "pet-main", "calendar_auth": "full_access"\|"denied"\|"not_determined", "reminders_auth": "...", "events": [...], "reminders": [...]}` | **纯只读**更新 `AgentBrain` 内存 EventKit 授权态与日程缓存（**`0` 次写 `memory_ltm.sqlite3`、`0` 次递增 `memory_epoch`**，绝不打断睡眠整理） |
| `/api/bridge/eventkit/callback` | `POST` | `64KB` | `{"bridge_req_id": "ek_...", "ok": true, "eventkit_uid": "...", "item": {...}, "error": ""}` | 唤醒等待 `eventkit_action_requested`（`op: "create"\|"update"\|"complete"\|"delete"`；`full_access` 超时 `4.0s`、`not_determined` 超时 `15.0s`、离线或 `denied` `0ms` 即退）的 L2 执行器；成功或回退 `agent_todos` 后按 `loop_ek_<hash8>` 联动 `memory_open_loops` |
| `/api/memory/habit_hint` | `POST` | `64KB` | `{"client_id": "pet-main", "items": [{"topic_slug": "tech_stack", "display_label": "...", "value_text": "...", "confidence": 0.82}]}` | 冻结主键 `"items"`（兼容 `"habits"`）；调 `memory_consolidator.upsert_habit_hint`（ASCII `^[a-z0-9_]{2,40}\Z` + 四重安全门 + 保护 `pinned==1` + `memory_epoch+=1` CAS）并广播 `memory_updated` |

### 7.2 冻结 `GET /api/sync/state` 完整共享状态 JSON 结构与 `18` 类 SSE 事件定义（默认设计值）

```json
{
  "ok": true,
  "server_ts": 1765728000.12,
  "costume_state": {
    "outfit": "school_outfit",
    "slots": {
      "headgear": "none",
      "cape": "off",
      "eyepatch": "off"
    },
    "vfx_preset": "crimson_magic_circle"
  },
  "model_profile": "deepseek",
  "voice_lang_mode": "auto",
  "screen_mode": "L2",
  "global_muted": false,
  "pet_focus_mode": "normal",
  "fullscreen_voice_policy": {
    "video": "silent_bubble",
    "game_l2": "silent_bubble",
    "game_l3": "allow_voice"
  },
  "audio_lease": {
    "owner_client_id": "pet-main",
    "owner_kind": "pet",
    "lease_epoch": 3,
    "lease_expires_at": 1765728045.12
  },
  "pending_l2_confirm": null,
  "active_timers_count": 0,
  "eventkit_status": {
    "connected": false,
    "calendar_auth": "not_determined",
    "reminders_auth": "not_determined"
  },
  "ltm_epoch": 0
}
```

- **18 类冻结 SSE 事件枚举与关键跨端 RPC `payload` 子字段契约**：
  `snapshot`、`costume_changed`、`settings_changed`、`audio_lease_changed`、`turn_started`、`turn_transition`、`turn_tool_status`、`turn_segment`、`turn_done`、`turn_interrupted`、`l2_confirm_required`、`l2_confirm_resolved`、`timer_updated`、`timer_fired`、`proactive_utterance`、`screen_capture_requested`、`eventkit_action_requested`、`memory_updated`。
  - `proactive_utterance.payload`：`{"utterance_id": "pro_...", "source": "timer"|"screen_proactive", "event_type": str|None, "timer_id": str|None, "segments": [...], "should_speak": bool, "audio_target_client_id": str|None, "lease_epoch": int, "expires_at": float}`；
  - `screen_capture_requested.payload`：`{"request_id": "scr_...", "reason": str, "question": str, "timeout_ms": 3500, "max_long_edge": 1440}`；
  - `eventkit_action_requested.payload`：`{"bridge_req_id": "ek_...", "target": "calendar"|"reminders", "op": "create"|"update"|"complete"|"delete", "title": str, "start_iso": str|None, "end_iso": str|None, "due_iso": str|None, "notes": str, "eventkit_uid": str|None}`；
  - `timer_fired.payload`：`{"timer_id": str, "kind": "countdown"|"pomodoro"|"reminder", "title": str, "pomodoro_phase": str, "fired_at": float, "deferred_voice": bool}`。
- **`/api/synth/qwen*` 双通道穿透受锁 `js/tts-audio-bus.js` 幽灵预取守卫（闭环 board `#10` Dim 2.3 & `#18` 二.1）**：
  由于受 SHA-256 硬锁的 `js/tts-audio-bus.js` 内部 `speakStream` / `synthesizeWav` 硬编码 `headers: {'Content-Type': 'application/json'}` 忽略 `opts.headers`、但会将 `payload` 对象全部属性原样 `JSON.stringify` 进请求体：`DialogueController._buildTtsPayload(...)` 在多端同步态下向 TTS JSON `payload` 注入可选字段 `client_id` 与 `lease_epoch`（`index.html` 可选同步在 `window.fetch` 补齐 HTTP 头 `X-Megumin-Client-Id` + `X-Megumin-Lease-Epoch`）；`server.py` 在转发给 `:18761` 前**同时支持从上述 HTTP 头或 JSON Body（`client_id` + `lease_epoch`）提取租约校验**：若携带了租约信息且 `int(req_epoch) != hub.current_lease_epoch` 或 `req_client_id != hub.owner_client_id`，直接快速返回 HTTP `409 {"ok": false, "error_code": "AUDIO_LEASE_STALE", "error": "audio lease preempted"}`（`tts-audio-bus.js:3433` 仅对 `404/405` 回退 `/synth`，遇 `409` 直接终止预取绝不撞 `:18761` 单锁）；校验通过后在转发 `:18761` 前从 JSON Body 剥离 `client_id` 与 `lease_epoch`；未携带任何租约头/字段的调用（如既有 `233` 项单测或直接配音面板）100% 原样放行。

---

## 八、`?mode=pet` 透明全身视图、`96×144` 离屏 Alpha 掩码与 `14` 个新增不可枚举钩子（R12 / AC10, AC13）

### 8.1 `html.pet-mode` 防窄屏压扁透明布局、捕获态舞台阻断与冻结 DOM 超集（闭环 `#15.4/6`、`#16.2/3`、`#18` 二.5/6）

1. **激活、防 `<980px` Grid `52px` 压扁 CSS 与受锁 `live2d-stage.js` 零改动事件阻断**：
   当 `new URLSearchParams(window.location.search).get("mode") === "pet"` 时，脚本同步为 `document.documentElement` 添加 `class="pet-mode"` 与 `data-view-mode="pet"`（默认读取 `client_id` 参数，缺省为 `"pet-main"`）：
   - `html.pet-mode, html.pet-mode body, html.pet-mode .studio-app, html.pet-mode #stage-area` 强制 `background: transparent !important; background-image: none !important; border: 0 !important; box-shadow: none !important;`；
   - **破除窄屏 `grid-template-rows: 52px 58vh auto` 压扁陷阱**：显式设置 `html.pet-mode .studio-app { display: block !important; width: 100vw !important; height: 100vh !important; min-height: 0 !important; }` 与 `html.pet-mode #stage-area { width: 100vw !important; height: 100vh !important; }`；
   - **消除模型加载/换装瞬间深黑磨砂遮罩**：`html.pet-mode .stage-loading { background: transparent !important; backdrop-filter: none !important; }`，并隐藏 `.topbar`、`.studio-panel`、`.hud-top-left`、`.hud-top-right`、`.hud-bottom-left`、`.hud-bottom-right`、`#stageSubtitleBar`、**`#actionDrawer`**、**`#toast`**；
   - **零改 `js/live2d-stage.js` 阻断画布内拖拽/滚轮与后台边缘卡眼**：CSS 设 `html.pet-mode #stage-canvas { pointer-events: none !important; cursor: default !important; }`；`index.html` 在 `stage.init({ cameraMode: "full" })` **之前**于 `#stage-canvas` 绑定 `capture: true` 的 `wheel`、`pointerdown`、`dblclick` 拦截器（`stopImmediatePropagation()`），并在 `stage.init` 完成后显式置 **`stage.followPointer = false`**（交由原生 `NSPanel` 统一承载窗口移动与脚底锚定缩放，眼动追视仅经 `registerPetInteractionHook` 预留 `gaze_override`）。
2. **跨阶段冻结的 `23` 项静态闭合预声明 DOM 树（由 Task 9 `T9-06` 一次性落地，供 Task 10 `T10-02` 幂等联调复用）**：
   - 在 `index.html` `#stage-area` 内静态闭合声明以下完整超集节点（默认 `.hidden`，`0` 危险 HTML 直写词面）：
     - `#petOverlayRoot`（根悬浮层，`pointer-events: none`）与 `#petResizeFrameHint`（右键“调整大小”8 手柄引导边框）；
     - `#petBubbleCard`（含 `#petBubbleEmotionDot`、`#petBubbleEmotionTag`、`#petBubbleText`、`#petBubbleTextZh`、`#petBubbleTextJa`、`#btnPetBubbleClose`）：展示惠惠纯净口述台词（**绝不渲染参考来源外链**）；主动吐槽未理会 `6s` 自动淡出，点击气泡即展开 `#petMiniInputBar` 并自动携带 `proactive_reply_to_id` 无缝续聊；
     - `#petL2ConfirmBar`（含 `#petL2ConfirmTitle`、`#petL2ConfirmSummary`、`#petL2ConfirmTimer`、**`#btnPetL2Approve`**、**`#btnPetL2Reject`**）：与完整工作台 `#chatL2ConfirmCard` 实时双向同步；
     - `#petMiniInputBar`（含唯一迷你输入控件 `#petMiniTextarea`、`#petImagePreviewStrip`、`#petFileInput`、`#btnPetUploadImg`、`#btnPetRegionShot`、`#btnPetMuteToggle`、`#btnPetSend`）：`#petMiniTextarea` 的 `keydown` `Enter` 发送**强制前置中日文输入法组合态守卫 `if (e.isComposing || e.keyCode === 229) return;`**；聚焦时发送 `meguminPet.postMessage({ type: "inputFocusChanged", focused: true })`，仅在非组合态按 `Esc`、发送完成或点击面板外部收起时才发 `focused: false`。
3. **冻结 `meguminPet` ⇄ `CustomEvent('megumin:native')` 双向桥接消息与跨端换装联动**：
   - **JS -> Swift (`window.webkit?.messageHandlers?.meguminPet?.postMessage`)**：`petReady`、`alphaMaskUpdate`（含视口左上角原点 `[0, 1]` 归一化 `uiRects: [{ id, x, y, w, h }]`）、`inputFocusChanged`（`{ focused: bool }`）、`requestRegionCapture`（点击 `#btnPetRegionShot` 触发原生内存框选截图）、`openFullStudio`、`petPointerHook`；
   - **Swift -> JS (`window.dispatchEvent(new CustomEvent("megumin:native", { detail }))`)**：`toggleMiniInput`、`setResizeMode`（`{ active: bool }` 切换 `#petResizeFrameHint`）、`regionCaptureCompleted`（`{ mimeType, dataB64, width, height }` -> 前端自动调 `stageImageAttachment` 挂入 `#petImagePreviewStrip`）、`applyMenuAction`（`{ action: "setCostume"|"setModel"|"setFocusMute"|"setScreenMode", payload }`）；同时双端前端收到 `origin_client_id !== myClientId` 的 SSE `costume_changed` / `settings_changed` 时自动驱动本地 `stage` 换装与 UI 控件同步。

### 8.2 零 `gl.readPixels` 的 `96×144` 离屏 2D Canvas `3×3` 八邻域 1-bit Alpha 掩码算法（R12 / AC10）

在不修改受锁 `js/live2d-stage.js` 任何一字节的前提下，`index.html` 预分配一个 `96 × 144` 的内存离屏 2D `<canvas>`（`getContext('2d', { willReadFrequently: true })`）与固定 `Uint8Array(1728)` 位图缓冲（`96 * 144 / 8 = 1728` 字节，零 GC 分配），双阶段统一锁定 **`3×3` 八邻域（9 格）1 格形态学膨胀** 算法：

```javascript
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

- **自适应低频采样、中心胶囊安全兜底与去重**：说话/动作过渡期采样率 `12 Hz`（`83ms`），静息待机期降至 `4 Hz`（`250ms`），页面隐藏时 `0 Hz`；通过 `drawImage(stageCanvas, 0, 0, 96, 144)` + `getImageData(0, 0, 96, 144)` 执行硬件缩放采样；若 `stage.model` 已加载但偶发 WebGL 上下文波动导致 `nonZeroCount === 0`，自动回退写入人物中心胶囊安全框（`fallbackUsed: true`）确保桌宠绝不失联穿透锁死；将掩码 `hash` 与左上角原点 `[0, 1]` 归一化 `uiRects` 共同参与 FNV-1a 32 位哈希去重，仅当哈希变化时才通过 `meguminPet.postMessage({ type: "alphaMaskUpdate", cols: 96, rows: 144, byteLength: 1728, maskB64, hash, uiRects, fallbackUsed })` 推送给 Swift 端执行 `O(1)` 命中穿透判定。

### 8.3 冻结的 `14` 个新增不可枚举 `window.__MEGUMIN_STUDIO__` 契约钩子（签名与返回值超集对齐，R12 / AC10）

保持 `index.html` 中 `window.__MEGUMIN_STUDIO__ = { ... };` 字面量精确 `48` 个可枚举键（`Object.keys(window.__MEGUMIN_STUDIO__).length === 48`）及既有 `9` 个非枚举钩子完全不变，在 `Object.defineProperties(window.__MEGUMIN_STUDIO__, ...)` 中追加以下 **`14` 个** `enumerable: false` 钩子：

1. `getAgentBrainState()`：返回前端缓存的最新智能体能力配置、最近一次 `tool_traces`、`citations` 与待决 L2 确认状态。
2. `stageImageAttachment(payload)`：调用 `POST /api/attachments/stage`（`data_b64`）上传 Base64 图片并挂入当前输入框待发送附件条。
3. `submitToolConfirmation(confirmId, decision)`：调用 `POST /api/tools/confirm`（`decision: "approve"|"reject"`）并触发续播流消费。
4. `getTimersState()`：调用 `GET /api/timers` 返回当前活跃倒计时、番茄钟、定时提醒与本地待办快照。
5. `createOrUpdateTimer(payload)`：调用 `POST /api/timers` 创建或更新计时器/待办并刷新面板。
6. `getSyncState()`：调用 `GET /api/sync/state`（或返回实时 SSE 缓存快照）读取多端共享状态与 `audio_lease`。
7. `acquireAudioLease(action = "acquire", reason = "manual")`：调用 `POST /api/sync/lease` 申请、续期或释放当前端 `audio_owner` 租约。
8. `getPetModeState()`：统一超集返回 `{ isPetMode, clientId, miniInputVisible, bubbleVisible, focusMode, globalMuted, screenMode, activeProactiveId, lastMaskHash, lastAlphaHash: lastMaskHash, registeredHooksCount }`。
9. `setPetMiniInputVisible(visible, opts = {})`：展开或收起 `#petMiniInputBar` 并同步通知原生壳 `inputFocusChanged`。
10. `computePetAlphaMask(opts = {})`：立即执行一次 `96×144` `3×3` 膨胀采样并返回统一超集 `{ cols: 96, rows: 144, byteLength: 1728, maskB64, hash, nonZeroCount, hitRatio, characterBounds, uiRects, fallbackUsed }`。
11. `setPetFocusMuteMode(mode, opts = {})`：切换 `pet_focus_mode`（`"normal"|"silent_bubble"`）及可选 `global_muted` 并通过 `POST /api/sync/state` 同步全端。
12. `resolvePetHitZone(x, y, opts = {})`：**默认接收面板左上原点 `[0, 1]^2` 归一化坐标 `(normX, normY)`**（当 `opts.space === "client"` 或 `x > 1.001 || y > 1.001` 时自动按 `innerWidth`/`innerHeight` 归一化），**默认直接返回字符串枚举** `"ui_input" | "ui_bubble" | "hat" | "head" | "face" | "cape" | "body" | "legs" | "none"`（传 `opts.detail === true` 时返回 `{ hit, zone, normX, normY }`）。
13. `registerPetInteractionHook(eventTypeOrFn, maybeHandler)`：兼容双签名——传 `(eventType, handler)` 按 `"zone_click" | "zone_hover" | "gaze_override"` 过滤触发，传单函数 `(fn)` 作通配监听，统一返回取消注册闭包 `unsubscribe()`。
14. `sendPetProactiveReply(text, proactiveId = null)`：关联指定 `proactive_reply_to_id` 发送桌宠接话消息，将 `120s` 内的主动吐槽无缝缝合入正式多轮历史。

---

## 九、关键架构取舍、故障恢复与实施阶段映射（R01–R16 / AC00–AC14 / T9-00–T9-08）

| 关键设计决策 | 选定方案 | 被否决替代方案 | 取舍依据（映射 `R` / `AC` / `T`） |
|---|---|---|---|
| 多模态大图上传通道 | 独立 `POST /api/attachments/stage`（`12MB` 内存 TTL `120s`）+ 对话请求传 `attachment_ids`（严保 `/api/chat*` `64KB`） | 直接将 `/api/chat` 的 `MAX_CHAT_BODY_BYTES` 改为 `8MB` | 直接放宽会当场撞碎永久锁死单测 `test_task1_llm.py:806`；分离暂存既零落盘又 100% 兼容旧单测与跨端框选截图（`R02, R05 / AC01, AC04 / T9-02, T9-05`） |
| 联网搜索执行方式 | 独立 REST `/v1/tools/{search,fetch}` ⇄ Gemini `generateContent` `google_search` 双引擎互备 | 仅开 `deepseek-flash` 内置 `deepseek_web_search` | 内置模式产生 `server_tool_calls` 污染受锁历史表、阻塞过渡语音首包且不支持 Gemini 主对话模型（`R04 / AC03 / T9-02`） |
| L2 审批等待并发模型 | 两段无锁挂起（落表 `pending` 立即释放 `chat_lock` 结束 HTTP 流 + `POST /api/tools/confirm` SQLite CAS） | 在 `/api/chat/stream` 持 `chat_lock` 阻塞 `threading.Event.wait(90)` | 持锁等待 `90s` 会导致历史查询、清空、打断与状态同步全线死锁（`R07 / AC06 / T9-03, T9-05`） |
| 过渡台词与快工具衔接 | 全流式 `/api/synth/qwen/stream`（`keepSessionOpen: false`）+ 独立 `_transitionSeg0Prefetch` 槽位 + `waitForPlaybackEnd` | 复用 `_activePrefetch` 或快工具返回时调 `audioBus.stop()` 硬切 | 复用 `_activePrefetch` 会被 `seg1` 到来误 Abort，硬切会掐断惠惠半句话（`R09 / AC07 / T9-05, T9-06`） |
| `L3` 高频吐槽历史处理 | 内存 `active_proactive_context`（TTL `120s`）：未理会零落库，仅点击/回复时缝合落盘 | 每次 `L3` 吐槽直接追加 `dialogue_turns` | `L3` 每 `25–45s` 一次，直接落库会在 15 分钟内把用户 `25` 轮真实对话 100% 挤出滑窗并触发垃圾睡眠整理（`R11 / AC09 / T9-04`） |
| `?mode=pet` 鼠标穿透采样 | `index.html` 内 `96×144` 离屏 2D Canvas 低频（`12Hz`/`4Hz`）降采样 + 1 格膨胀 + FNV-1a 去重 | 修改 `js/live2d-stage.js` 或每帧全屏 WebGL `gl.readPixels` | `live2d-stage.js` 受 `test_task8:126` SHA-256 硬锁不可改，且每帧全屏 `readPixels` 会拖垮 120fps（`R02, R12 / AC01, AC10 / T9-06`） |
| 新增单测套件组织 | `tests/suite_task9_agent_brain.py`（`-p "suite_task9_*.py"` 独立发现运行） | `tests/test_task9_agent_brain.py` | 避开 `test_task8:4260` `glob("test_*.py") == 13` 断言，达成全部 `14` 份既有测试 `233` 用例 `0` 字节修改（`R02, R14 / AC01, AC12 / T9-07`） |

实施阶段总映射：`T9-00`（五文件方案与 `AC00` 只读门禁）-> `T9-01`（`task9_baseline/` `6` 文件备份、双库热备与 `agent_state.sqlite3` `4` 表底座）-> `T9-02`（时间活跃感知、双引擎搜索与 `gemini-4-hydrogen` 看图/暂存池）-> `T9-03`（L1/L2 工具沙盒、无锁 CAS 确认、EventKit 桥接与 `upsert_habit_hint`）-> `T9-04`（`realtime_hub.py` 有界 SSE、`audio_owner` 租约、`1s` 定时开口调度与四级仲裁主动吐槽）-> `T9-05`（`server.py` 全路由整合、有声过渡编排与租约头/打断闭环）-> `T9-06`（前端无截断过渡流水线、折叠参考来源、L2 卡片、`?mode=pet` 透明视图/Alpha 掩码与 `14` 个非枚举钩子）-> `T9-07`（双 Python `233` 旧单测 + `suite_task9_agent_brain.py` + `8/8` `jsc -m` 全绿）-> `T9-08`（宿主机隔离环境在线双窗口 E2E、四级回滚演练与交接归档）。
