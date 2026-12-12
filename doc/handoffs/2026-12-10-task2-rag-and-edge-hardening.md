# 2026-12-10 · Task 2 RAG 精准度、白盒可观测性与 L1/前后端边界深度加固 交接

- 当前范围、阶段与完成项：
  - **Task 2 专项深度加固闭环完成（`2026-12-10`，TDD 红→绿驱动、全量双解释器 `57/57` 绿灯、`:8790` 优雅重载在线且正式库零污染）**：在严格保全 Task 2 既有契约（[spec.md](../task2/spec.md)、[design.md](../task2/design.md)、[tasks.md](../task2/tasks.md)、[checklist.md](../task2/checklist.md) 与 [runbook.md](../task2/runbook.md)）及 `100%` Python 标准库 / 零前端构建链边界的前提下，先执行正式 SQLite WAL 在线热备并建立 `18` 方法 / `163` 条独立对抗评测红基线（[test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py)），再并行落地四大加固模块并经独立验收全量转绿：
    1. **模块 A（知识编译卫生、RAG 精准召回与白盒可观测）**：升级 [build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py) 重编译 [lore_chunks.json](../../Megumin_Live2D_Studio/data/knowledge/lore_chunks.json)（`83` 条切片、`126` 项别名，SHA-256 `ea8feb7787ef17db8f6c02e6c5836374f480d77a0a118a0b1fd8ebc0198fa9e8`）与 [fewshot_bank.json](../../Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json)（`30` 组样本，SHA-256 `f69a37a3027a45e6bc9172cf7e875e10c2376a7bb427e845d18afbcacb73fff6`），彻底清除主角裸名（`惠惠`/`めぐみん`）、纯数字/章节号、未闭合引号与 `entity:kazuma` 截断残句，降权 `8` 个现代同音词并补齐 `16` 项口语/繁体/日文盲区别名及 `FS-21` 标签；升级 [rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py) 引入 Domain Anchor Gate、纯寒暄/纯指令 0-token 短路、真代词负向环视防劫持（区分用户提及与 Bot 顺口提及）、近 `2` 轮 `excited` 冷却期动态 JSON 降级与守卫去冲突、Tier 4 / 日文反全知守卫回填、`budget < 140` 去头保底守卫、3 实体遇高分 Few-Shot 紧凑让位与首中尾弧线压缩、L1→L2 语种同步（`default_voice_lang` + 尾段 `segs[-1]["lang"]`），以及白盒 `RagResult.trace`、`retriever.explain()` 与 `--explain` CLI（`--table`/`--json`）。
    2. **模块 B（`L1` 记忆提取卫生与 SQLite 初始化鲁棒性）**：升级 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)，导出共享 `detect_voice_lang_intent()`（拦截否定/疑问/翻译/叙述并支持「先否定后指令」取末条）、加固称呼提取（拦截第三人称主语/动词短语/超长无引号称呼，多指令取末条）、爆裂打分负向先行断言（防分钟/考试/电影评分误提）、偏好惯用语过滤（防「不吃这套」），并扩宽 `SQLiteMemoryStore._init_sqlite()` 异常捕获至 `(sqlite3.Error, OSError, ValueError, TypeError)` 使非 STRICT 脏文本列原子回滚并平滑降级至内存态零句柄泄漏。
    3. **模块 C（双语清洗、服务端路由/预览/脱敏与前端字幕播控时序）**：
       - [llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)：要求朗读字段至少含 1 个可发音字符（拒绝纯标点段）、扩展 `_ZH_TTS_DECOR_RE`（`～♫♬✦✧＼／`）、最内层迭代剥离嵌套舞台括号、`generate_mock_segments(..., dynamic_context=...)` 同步 L1 中文偏好，并将双败 `fallback=True` 语种由 `"ja"` 对齐为 `"zh"`。
       - [server.py](../../Megumin_Live2D_Studio/server.py)：`/api/chat` 透传 `default_voice_lang` 并输出单行脱敏 `[Studio][RAG]` 日志；新增只读、零 LLM、零写库端点 `GET /api/rag/preview`；修复聊天后读可见性锁时序（`GET /api/chat/history` 加 `chat_lock`，`GET /api/memory/profile` 锁外 `wait_for_extractions(0.2)`）；`do_POST` 先判已知路由（未知 POST 带超大 `Content-Length` 秒返 `404` 零挂起）再校验体长；`/api/synth/qwen*` 502 错误统一经 `redact_secrets` 脱敏。
       - [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 与 [index.html](../../Megumin_Live2D_Studio/index.html)：段 0 移至 `await stage.applyEmotion(...)` 之后解析语种；新增 `_isSegmentPlaying` 锁保护播音中当前段字幕 `spokenLang`/`showJaSubtitle` 不被中途切档篡改（仅重取后续待播预取）；段 `i >= 1` 在 `applyEmotion` 后二次核验预取语种；`renderHydratedHistory` 显式传 `voiceLangMode: 'auto'` 忠实按各历史段原语种渲染。
    4. **测试与门禁脚本升级**：新增 [test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py)（`18` 方法 / `163` 对抗样本），同步 [test_task2_bilingual_persona.py](../../Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py) L444 降级语种断言，升级 [tasks.md](../task2/tasks.md)（`T2-00` 增补生命周期 `in_planning_phase` 守卫）、[checklist.md](../task2/checklist.md)（`AC00` 移除可追加索引 `doc/handoffs/README.md` 死锁哈希；`AC08` 裸字符串断言升级为结构化 `facts`/`explosion_scores` 断言消除时间戳子串碰撞；`AC11` 升级为 `memory.sqlite3`/`-wal`/`-shm` 三文件指纹零污染守卫）与 [runbook.md](../task2/runbook.md)（新增 §3.2 白盒 RAG 调试与对抗评测手册）。

- BEFORE vs AFTER 量化对比（`test_task2_rag_eval_matrix.py` 163 条对抗样本 + 全量单测）：

| 评测维度 | BEFORE 红基线（加固前实测） | AFTER 绿基线（独立验收实测） | 变化结论 |
|---|---:|---:|---|
| 负向日常/数字/同音/直呼惠惠误触 | `26/33`（`78.8%`） | **`0/33`（`0.0%`）** | 误触归零；西洋棋改命中棋局而非可乐 `habit:10` |
| 换话题伪代词幽灵续接劫持 | `14/16`（`87.5%`） | **`0/16`（`0.0%`）** | 换话题零劫持，Bot 顺口提及零污染 |
| 真代词 1 轮正向续接召回 | `4/4`（`100.0%`） | **`4/4`（`100.0%`）** | 正向续接零回归 |
| `FS-01..FS-30` 自召回 & `T08→FS-21` | `29/30`（漏 `FS-26`；`T08` 错选 `FS-20`） | **`30/30`（`100.0%`；`T08→FS-21`）** | 全量 30 样本可召回，`T08` 精准选师徒样本 |
| 口语/繁体/日文盲区别名召回 | `8/16`（`50.0%`） | **`16/16`（`100.0%`）** | 16 项高频盲区别名全覆盖（`aliases=126`） |
| 编译语料卫生缺陷（残句/自称/数字/引号） | 4/4 红（`1` 残句、`1` 裸名、`34` 数字、`33` 引号） | **`0` 缺陷（全清零）** | `83` 切片 / `30` 样本双运行时字节级幂等 |
| 近 2 轮 `excited` 冷却期注入冲突 | `3/3` 冲突 | **`0/3` 冲突** | 冷却期自动降级 JSON 并改写冲突守卫 |
| 日文/口语反全知漏防 & Tier-4 / 120 预算 / 弧线压缩 | `2/8` 漏防；Tier-4 丢守卫；3-seg 头截断 | **`0/8` 漏防；Tier-4/120/首中尾全绿** | 高危日文/口语及紧预算下反全知守卫必达 |
| L1 记忆误提取 & SQLite 非 STRICT 脏列 | 称呼 `5/5`、语种 `6/6`、打分 `2/5`、偏好 `1/1`、脏列崩溃 | **全部 `0` 误提；脏列平滑降级** | 称呼/语种/打分/偏好零脏写，异常零崩溃 |
| Module C / 白盒 / Server / 前端 `jsc -m` | `llm_client` 5/5 红、白盒 4/4 红、Server 3/4 红、前端 4/4 红 | **全部 `100%` 绿灯** | 双语清洗、白盒预览、502 脱敏、播音字幕冻结全通过 |
| 双 Python 全量离线单测规模与结果 | `39/39`（无对抗评测集） | **`57/57`（`3.12.14` & `3.14.6` 全绿）** | 新增 `18` 方法 / `163` 样本，零断言削弱 |
| 白盒 RAG 进程内解释耗时（`explain()`） | 未提供 | **`0.36 ms`（3 题合计 `1.07 ms`）** | 远低于 `50 ms` 目标，CLI `--table`/`--json` 可用 |

- 独立全链路实测验收证据（`2026-12-10`，macOS `arm64` / Apple M4 Pro 24 GB / `zsh`）：
  1. **Part 1 · 离线全量回归、原样门禁与白盒 CLI**：
     - 双解释器全量 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`：`.venv_qwen/bin/python`（`3.12.14`）`Ran 57 tests in 11.396s — OK`；宿主机 `python3`（`3.14.6`）`Ran 57 tests in 10.322s — OK`。
     - 原样门禁全检（exit `0`）：`T2-00`（`T2_00_AC00_PLAN_GATE_OK: docs=7 rules=15 acs=17 readonly_anchors=20`）、`AC00`（`AC00_TASK2_PLAN_CHECK_OK docs=5 headings=5 rules=15 acs=17 stages=7 readonly_anchors=17`）、`AC01`（`3.12.14` & `3.14.6` 各 `py_files=10` + `AC01_ESM_JSC_OK`）、`AC02`（`BLOCKED_404_COUNT=22`）、`AC03`（`examples=6`）、`AC04`（`83/30`, `aliases=126`, `lore_sha=ea8feb7787ef17db`, `fs_sha=f69a37a3027a45e6`）、`AC05`、`AC06`、`AC07`（`l1_tokens=246`）、`AC08`（升级结构化断言后复跑 `AC08_ASYNC_L1_EPOCH_AND_CLEAR_GEN_GUARD_OK`）、`AC09`、`AC10`、`AC11`（含三文件指纹零污染守卫）、`AC12`（`jsc -m` `calls=3`）、`AC13`（静态 `hooks=23`）。
     - 白盒 CLI `--explain`：`--explain "惠惠，请用中文跟我聊天"`（`gate=pure_command_short_circuit tok=0`）、`--explain "悠悠和豆之助平时怎么相处？"`（`lore=['entity:yunyun','entity:chomusuke'] fs=['FS-18'] tok=730`）、`--explain "那她后来怎么样了？" --prev "讲讲沃芭克" --excited --lang zh`（`lore=['entity:wolbach'] fs=['FS-21'] cool=True tok=637`）、`--table` 输出 `28` 行结构化分项表。
  2. **Part 2 · 宿主机 `:8790` 优雅重载与只读 `GET /api/rag/preview` 现网验证**：
     - 优雅 `SIGTERM` 旧 `:8790` 并重启 `./Megumin_Live2D_Studio/start.sh`（在线 PID `51393`），完整复用 `8bit` `:18761`（PID `74371`，`qwen3_sft_ep4_8bit`, `sr=24000`）；验证 `/api/status`、`/api/llm/config`（`deepseek-chat`, `api_key_configured=true`）、`/api/memory/profile`（`turn_count=10`, `has_hot_cocoa=true`）与 `/data/memory.sqlite3` `404`。
     - 现网 `GET /api/rag/preview` 5 组只读探针全过：日常/数字/小米 3 组 `tok=0`；双实体命中 `entity:chomusuke` + `entity:yunyun`（`FS-18`, `730 tok`）；面具恶魔命中 `entity:vanir` + `world:02`（`FS-21`, `705 tok`，含「严禁」「消灭吾辈」）；正式库零写入（`turns_rows=14`, `facts_rows=2`, `window_turns=10`）。
  3. **Part 3 · 独立临时 `:8791` 真实 `deepseek-chat` + 双语在线冒烟（零碰正式库）**：
     - 临时 `:8791` 使用隔离库 `LLM_MEMORY_DB_PATH=<tempdir>/smoke.sqlite3` 复用 `:18761`，实测完成后已干净关闭（`PORT_8791_CLEAN_CLOSED`）并删除临时目录：
       - (a) 非原著日常句「惠惠，今天下午 14:30 我要买一台小米手机」：`[Studio][RAG] gate=below_threshold lore=[] fs=[] cooldown=False lang=ja tok=0/750`，返回 3 段合法回复 `['neutral','proud','happy']`。
       - (b) `T08` 巴尼尔+沃芭克双考题：`[Studio][RAG] gate=hit lore=['entity:vanir', 'entity:wolbach', 'world:02'] fs=['FS-21'] cooldown=False lang=ja tok=708/750`（精准选 `FS-21` 非 `FS-20`），`ok=True, retried=False, fallback=False`，4 段 `['sad','neutral','happy','proud']`，`ja_lens=[63,46,47,50]`，零巴尼尔泄词、`ウォルバク` 准确、`cp932` 100% 通过。
       - (c) 双语切换→延续→切回：`c1=['zh','zh']`（`pure_command_short_circuit tok=0/750`）→ `c2=['zh','zh','zh']`（`hit fs=['FS-25'] lang=zh tok=299/750`，L1→L2 语种同步生效）→ `c3=['ja','ja','ja']`（`pure_command_short_circuit lang=zh tok=0/750`，`ja_lens=[60,49,48]`，`cp932` 通过）；`smoke.log` 零密钥明文泄露。

- 正式库零污染与在线热备证据：
  - **加固前在线热备（`PRAGMA integrity_check == ok`）**：`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_hardening.bak`（`0o444` 只读，`61,440` bytes，`sha256=9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0`，`counts={'dialogue_turns': 14, 'explosion_scores': 0, 'schema_meta': 1, 'user_profile_facts': 2}`）及同哈希 `memory.sqlite3.online_snapshot.bak`。
  - **正式库三文件零污染**：离线全量测试及在线只读预览/独立 `:8791` 冒烟前后，正式 `Megumin_Live2D_Studio/data/memory.sqlite3` / `-wal` / `-shm` 保持完好（`FINAL_PROD_DB_INTACT_OK integrity=ok turns=14 facts=2 root_data_exists=False`）。
  - **只读与历史文件 100% 零改动**：`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`doc/megumin_persona/`、`doc/task1/` 以及包括 [2026-12-10-task2-implemented.md](2026-12-10-task2-implemented.md) 在内的全部 7 份历史交接均未修改；当前目录未初始化 Git（无 `.git`），遵循不擅自 `git init`/提交原则；全过程零读取或输出 `Megumin_Live2D_Studio/.env`。

- 后续维护与演进入口：
  1. **白盒 RAG 调试与巡检**：日常排查检索命中优先使用 [runbook.md](../task2/runbook.md) §3.2 的离线 `rag_retriever.py --explain ... --table` 或在线只读 `GET /api/rag/preview`，新改动回归统一运行双 Python `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`。
  2. **版本管理（按需用户授权）**：如需初始化 Git，请先获得用户明确授权并配置 `.gitignore` 排除 `.env`、`logs/` 与 `data/memory.sqlite3*`。
  3. **后续 Task 3 方向**：可在现有边界上增量演进本地 ASR/VAD 麦克风输入、更多服装/情绪拓展或前端轻量白盒 RAG 调试抽屉。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - 历史交接快照：[2026-12-10-task2-implemented.md](2026-12-10-task2-implemented.md)、[2026-12-10-task2-plan-finalized.md](2026-12-10-task2-plan-finalized.md)、[2026-12-10-task1-flexible-length-emotions.md](2026-12-10-task1-flexible-length-emotions.md)、[2026-12-10-task1-deepseek-live-verified.md](2026-12-10-task1-deepseek-live-verified.md)、[2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
  - Task 2 完整五文件归档：[spec.md](../task2/spec.md)、[design.md](../task2/design.md)、[tasks.md](../task2/tasks.md)、[checklist.md](../task2/checklist.md)、[runbook.md](../task2/runbook.md)
  - 加固核心源码与测试：[build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py)、[test_task2_bilingual_persona.py](../../Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py)
