# 2026-12-10 · Task 2 原著深度人设、分层轻 RAG、SQLite 长期记忆与中日双语动态语音方案终审定稿（AC00 通过） 交接

- 当前范围、阶段与完成项：
  - **Task 2 工程方案编制与三轮四视角终审阶段（`T2-00` / `AC00` 已完成并签发通过）**：已完成 `doc/task2/{spec,design,tasks,checklist,runbook}.md` 五份规划与运维文档的编制，并经 `audit-a`（源码事实与 Task 1 向后兼容）、`audit-b`（并发、SQLite WAL 存储与安全隔离）、`audit-c`（29 卷原著考据红线、编译/轻 RAG 与双语 TTS 边界）、`audit-d`（确定性门禁脚本、多语言语法与突变仿真）四视角独立对抗审查三轮闭环（看板 `#17`–`#40`，第三轮四视角全员签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**）。
  - **实施阶段状态（严格未提前执行）**：业务实施阶段 `T2-01`–`T2-06` 与业务验收项 `AC01`–`AC16` 全部保持未勾选（`- [ ]`、`计划，未执行`），未提前修改或创建 `Megumin_Live2D_Studio/` 下任何业务代码、脚本或数据文件。
  - **定稿交付物与双向覆盖矩阵**：
    - [spec.md](../task2/spec.md)（`92` 行）：按序 5 个固定二级标题（`目标`、`范围`、`规则`、`AC测试`、`假设`），定义 `R01`–`R15` 共 `15` 条规则与 `AC00`–`AC16` 共 `17` 条验收项（100% 双向零孤儿映射）。
    - [design.md](../task2/design.md)（`1019` 行）：精确到现网行号与方法签名的增量改动边界、`L0+滑窗+L1+L2` 分层装配与双语单锁流式加预取 Mermaid 图、`SQLiteMemoryStore` WAL 四表 DDL、`build_knowledge.py` 与 `MeguminRagRetriever` 算法、办法 2 双语四键协议与前端三档状态机、并发/安全恢复链路及「已核实代码事实 / 默认设计值 / 估算值」三态区分表。
    - [tasks.md](../task2/tasks.md)（`T2-00`–`T2-06` 共 `7` 个阶段）：`T2-00` 对应 `AC00`；`T2-01`（`R01..R04,R11..R13` / `AC03,AC10`）→ `T2-02`（`R05..R07` / `AC04..AC06`）→ `T2-03`（`R02,R08..R10` / `AC02,AC07..AC09`）→ `T2-04`（`R10,R14,R15` / `AC12,AC13`）→ `T2-05`（`R01,R11..R13` / `AC01,AC11`）→ `T2-06`（`R03,R04,R06..R08,R10,R12,R14,R15` / `AC14..AC16`），实施阶段并集 100% 覆盖 `R01..R15` 与 `AC01..AC16`。
    - [checklist.md](../task2/checklist.md)（`AC00`–`AC16` 共 `17` 项）：与 [spec.md](../task2/spec.md) 严格 1:1 同序映射，逐条提供确定性 `bash` 复核命令与分层证据字段。
    - [runbook.md](../task2/runbook.md)：集中隔离 10 文件修改前备份清单、端口启停、`mock`/在线与灰度环境变量切换、SQLite WAL 在线热备份与停服清 `-wal`/`-shm` 原子恢复、三级零停机回滚，以及 `06` 10 组人设试金石加中文动态切换 `S1`–`S5` 宿主机 E2E 步骤。

- 已有改动、分支与提交：
  - 当前根目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），按 [project-config.md](../project-config.md) 策略仅在工作区新增 `doc/task2/{spec,design,tasks,checklist,runbook}.md`、本交接文件并更新根 [README.md](../../README.md)。
  - 既有历史交接（[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md)、[2026-12-10-task1-deepseek-live-verified.md](2026-12-10-task1-deepseek-live-verified.md)、[2026-12-10-task1-flexible-length-emotions.md](2026-12-10-task1-flexible-length-emotions.md) 与 [doc/handoffs/README.md](README.md)）、`doc/task1/`、`doc/megumin_persona/`、`Megumin_Live2D_Studio/` 现网 `23` 个文件及全部只读目录（`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`*.zip`）SHA-256 校验 100% 零改动。

- 验收与证据（三轮四视角对抗审查闭环与 `T2-00` / `AC00` 实跑）：
  - **三轮四视角收敛轨迹**：
    - Round 1（`#17`–`#21`）：揪出并修复只读 `05` `FS-11` `考えた方がいいですね` 裸禁词冲突、`RagResult` 返回类型与双实体同现保底、`TestStudioServerRoutes` 默认 SQLite 污染正式库、`start.sh` 相对路径未锚定 `STUDIO_DIR`、裸 macOS `jsc -m` 无 `AbortController`/`clearTimeout` 与 `file://` 模块标识符崩溃、段 `0` 播音中途切档预取音画脱节、`04` 异体小节解析与 16~17 卷剧透剥离、切回日语当轮滞后 `L1` 中文偏好串扰及 `T2-00`/`AC00` 勾选状态机漏洞。
    - Round 2（`#27`–`#31`）：进一步收敛清零 7 处深层边界——恢复 `server.py` 单次 `with chat_lock:` 预占位原子提交窗口（消除 `wait_for_extractions` 早退与连续请求自抢占丢数据）、统一现网方括号 `"[REDACTED]"` 掩码与 `load_runtime_config()`、`_ZH_TTS_DECOR_RE` 补齐波浪符 `~〜`、升级平假名ウ段古风动词错接 `〜がいいです` 精确正则、`entity:kazuma` 守卫措辞去自撞、对称匹配四类中文成对引号防 `"为"` 回溯，以及冻结 `DialogueController` 9 键字幕快照与 `AC12` 非空真断言。
    - Round 3（`#37`–`#40`）：`audit-a`、`audit-b`、`audit-c`、`audit-d` 四视角独立终审全员签发 **`0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`**。
  - **确定性计划门禁实测（`2026-12-10`，macOS `arm64` + `zsh` + `.venv_qwen` Python `3.12.14` & 宿主机 `python3` `3.14.6`）**：
    - `doc/task2/tasks.md` `T2-00` 与 `doc/task2/checklist.md` `AC00` 只读门禁实跑双双退出码 `0`：全套 `42` 个 `bash` 代码块及内联命令通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n` 与词法引号状态机，全部 Python 片段通过双解释器 `ast.parse`/`compile(SyntaxWarning=error)`，全部 JS/MJS 通过 macOS `jsc` `checkModuleSyntax`/`checkSyntax`，全部 JSON、`:memory:` SQLite DDL、Mermaid 图表、相对链接、零占位符、零密钥正则命中及 `23` 个 Studio 基线文件与只读锚点 SHA-256 核验 100% 通过。

- 已作决定（编码实施必须严守的六大冻结架构防线）：
  1. **`L0 + 滑窗 + L1 + L2` Prefix Cache 字节稳定装配（`R03`、`R07`、`R08`）**：默认 `LLM_RAG_INJECT_MODE=trailing_system` 保持 `messages[0]`（`Megumin_Live2D_Studio/prompts/persona.txt`）跨话题 100% 字节级静态不变以吃满 DeepSeek Prefix Prompt Cache，非空 `L1 (<= 350 tok) + L2 (<= 750 tok)` 置于紧邻当前 `user` 前的独立 `system` 消息（兼容 `merge_system` 降级模式）；低分寒暄或 `LLM_RAG_ENABLED=0` 或知识库缺失/损坏时 `MeguminRagRetriever.retrieve()` 统一返回空 `RagResult`（`0` token 注入）。
  2. **`04`/`05` 确定性编译、剧透清洗与古风动词禁词正则（`R03`、`R05`）**：`Megumin_Live2D_Studio/scripts/build_knowledge.py` 幂等产出 `83` 条 Lore（`16 entity + 34 habit + 3 world + 30 scene`，不拼入出处列、确定性剥离正传 16~17 卷终战/魔晶石剧透并补齐无禁词自撞的 `anti_ooc_guard`）与 `30` 组 `FS-01..FS-30`；古风动词命令体错接统一采用 `r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです"`（精准拦截 `見るがいいです`/`味わうがいいです`，零误杀 `考えた方がいいですね`/`天気がいいです`/`仲がいいです`）。
  3. **`MemoryStore` 多态下沉、单次 `chat_lock` 预占位提交与路径锚定（`R01`、`R08`–`R10`、`R13`）**：所有非 `":memory:"` 相对路径统一锚定 `STUDIO_DIR`；基类 `MemoryStore` 完整持有内存态 `L1` 多态接口与跨 `session` 单调 `_turn_seq`（仅 `scope=all` 归零），`SQLiteMemoryStore`（WAL + `busy_timeout=5000`）按子查询时间正序恢复最新 `10` 轮并在异常时先 `rollback()`+`close()` 再平滑回退内存态；`server.py` 在单次 `with chat_lock:` 内先调 `_reserve_extraction_slot()`、HTTP `200` 写出成功后同锁 `append_turn` 并移交 `memory_store.extract_memory_updates` 守护线程（配合 `StudioHTTPServer.wait_for_extractions` 与事务内 `_clear_generation` + `source_turn_id` 原子门控）；`tests/test_task1_llm.py` 的 `TestStudioServerRoutes` 在 `setUp`/`tearDown` 统一注入临时 `LLM_ENV_FILE` 与 `LLM_MEMORY_BACKEND="memory"` 彻底隔离正式库。
  4. **办法 2 双语四键协议与切回日语滞后偏好即时屏蔽（`R11`–`R13`）**：`parse_and_validate_segments(raw_text, ...)` 固定归一化输出 `{ja, zh, emotion, lang}` 四键（`lang == "zh"` 允许 `ja == ""` 并清洗全半角混配括号与 `~〜♪☆♡★♥`/Emoji 装饰符；`lang == "ja"` 强制双非空且不误删 `zh` 字幕句中正常括号）；当轮用户输入要求切回日语时，`get_long_term_context(token_budget=350, current_user_msg=user_msg)` 立即屏蔽滞后 `voice_lang=="zh"` 并注入非空 `ja` 强提示；`generate_mock_segments()` 严格按「混语 → 中文 → 日语」优先级匹配并清理 `べ、別に` 与日常问候 `excited`。
  5. **前端三档语音切换、播音中途预取失效重取与无宿主 `jsc -m` 兼容（`R14`、`R15`）**：`DialogueController` 内置无宿主 `makeAbortController`（含 `addEventListener`/`removeEventListener`）与 `safeSetTimeout`/`safeClearTimeout`；首段流式与后续段后台 `synthesizeWav` 预取按 `resolveSegmentSpeech` 动态路由双语（`lang=="zh" && ja==""` 切强制日语时自动安全回退 `seg.zh`，绝不发空串），播音中途调用 `setVoiceLangMode` 失配时立即 `abort` 旧预取重取并动态读取 `this._activePrefetch`；舞台 `#subtitleJa` 与气泡 `.chat-seg-ja` 统一由 9 键字幕快照中的 `showJaSubtitle` 驱动，增量暴露 `setVoiceLangMode`、`getVoiceLangMode`、`getMemoryProfile`、`clearDialogueHistory` 共 `4` 个钩子（合计 `23` 个）。
  6. **`GET /data/*` `404` 白名单隔离与 `"[REDACTED]"` 凭据脱敏（`R02`、`R15`）**：维持 `server.py` 显式静态白名单阻断 `/data/*`、`/scripts/*`、`/config/*`、`/prompts/*`、`/.env*` 及编码/双斜杠/APFS 大小写/路径穿越变体返回 `404`；全链路维持方括号 `"[REDACTED]"` 脱敏（兼容 `tests/test_task1_llm.py:200`）并剥离自拉起 TTS 子进程的 4 项密钥环境变量；全前端严禁 `innerHTML` 等危险 HTML sink。

- 遗留问题与下一步（启动 Task 2 编码实施接力指令）：
  1. 开启新实施会话后，先执行 [runbook.md](../task2/runbook.md) §1 的 10 份现网基线文件备份，并运行下方门禁复核确认 `T2-00` / `AC00` 绿灯：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status || true
```

  2. 严格按 [tasks.md](../task2/tasks.md) 阶段顺序小步推进并逐阶段实测勾选：`T2-01`（双语协议清洗、Mock 债务清理与 `L0` 人设升级）→ `T2-02`（`scripts/build_knowledge.py` 与 `rag_retriever.py` 装配）→ `T2-03`（`SQLiteMemoryStore`、异步记忆提取、增量 API 与 `/data/*` `404` 门禁）→ `T2-04`（前端三档配音、双语预取状态机、字幕/记忆 UI 与 23 钩子）→ `T2-05`（双 Python 离线单测与无 DOM `jsc -m` 全量回归）→ `T2-06`（宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS 中日双语实听 + Chrome `1440×900` E2E 与 `06` 10 组人设试金石验收）。
  3. 每跑通一条 AC 即在 [checklist.md](../task2/checklist.md) 按四层证据分离规范回填真实输出与日期，全部完成后更新 [README.md](../../README.md) 并追加新的实施完成交接文档（严禁覆盖本交接文件）。

- 接手文件：
  - 项目入口与工程约束：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/megumin_persona/06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)
  - Task 2 终审签发方案与运维手册：[doc/task2/spec.md](../task2/spec.md)、[doc/task2/design.md](../task2/design.md)、[doc/task2/tasks.md](../task2/tasks.md)、[doc/task2/checklist.md](../task2/checklist.md)、[doc/task2/runbook.md](../task2/runbook.md)
  - 待增量改造目标目录：[Megumin_Live2D_Studio/](../../Megumin_Live2D_Studio/)（现网 [server.py](../../Megumin_Live2D_Studio/server.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[test_task1_llm.py](../../Megumin_Live2D_Studio/tests/test_task1_llm.py)）
