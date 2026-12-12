# 2026-12-10 · Task 2 OOS 样本外边界加固收口（4 MAJOR + 4 MINOR）交接

- 当前范围、阶段与完成项：
  - **Task 2 OOS 样本外边界加固全量闭环完成（`2026-12-10`，TDD 红→绿驱动、双 Python `64/64` 离线单测与 `239` 条对抗样本全绿、宿主机 `:8790` 复用 `8bit` `:18761` 平滑重载验证通过且正式库零测试污染）**：在保持 `100%` Python 标准库（3.12 + 3.14）、原生 ES Modules 无构建链、`"[REDACTED]"` 脱敏与零修改只读/历史资产边界下，先完成正式库在线热备（`memory.sqlite3.pre_oos_polish.bak`，`0o444`），在 [test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py) 扩展 `7` 组 OOS 对抗测试方法（`test_07`–`test_13`，新增 `76` 条样本至 `25` 方法 / `239` 样本）并记录 `22` 项红基线，随后分模块并行修复全部 `4 [MAJOR] + 4 [MINOR]` 缺陷并通过独立回归与线上只读终验：
    - **`[MAJOR-1]` 封闭空 Lore 孤儿 Few-Shot 后门与泛化裸词**：[build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py) 将 `parse_05_fewshots` 设为 `allow_generic_extra=False` 并大小写无关清洗泛化裸词（`普通`/`外套`/`衣柜`/`学校`/`名字`/`bug`/`傍晚`/`烤肉`/`野餐`/`红茶`/`建议`/`分析`/`拒绝` 等），统一替换为原著复合词（`普通人`、`偷外套`/`运动服`、`红魔学园`、`怪名字`/`红魔名字`、`爆裂宣言`、`傍晚五点`）；[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py) 在无 Lore 达标时仅放行含实体锚点（`s1 > 0`）或 `>= 2` 独立非泛化关键词且 `total_fs >= 5.5` 的独立 Few-Shot。
    - **`[MAJOR-2]` 语境化同音词解封、命令短路顺序修正与双向代词续接**：[build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py) 补齐 `银发盗贼`、`无头骑士`/`贝尔迪亚`、`水果皮`/`果皮`/`果核`/`芒果皮`、`红魔村`；[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py) 新增 `_scan_contextual_homonyms()`（同句共现第二人称/原著线索直达对应实体，排除 `我/我的/我家` 非原著自属），将 `pure_command_short_circuit` 后置至继承/反全知/冷却计算之后，收紧 `它(?!们)`、`那个人(?![体物才格生情类数])` 与真实世界主语拦截，移除句级 `not direct_entity_ids` 限制支持跨实体共指（如 `巴尼尔` + 继承 `维兹`），并放行句首紧凑省略续聊（`那后来你们和好了吗？` / `接着再多讲一点当时的细节吧！`）。
    - **`[MAJOR-3]` `L1` 提取规则平衡校准**：[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py) 放宽 `_ADDRESS_NAME_RE` 前缀为 `{0,3}`（支持裸祈使 `叫我小杰`/`称呼我为团长`/`不过叫我阿杰就好`）同时拦截句尾疑问与动词补语（`你叫我干嘛？`/`有什么事吗？`/`叫我一下`/`叫我起床`）；恢复爆裂打分触发词 `这发/那发/这一发/那一发` 与 `prev_excited` 裸分规则并扩充非爆裂场景排除（`信誉分`/`篮球`/`外卖`/`驾照`）；`detect_voice_lang_intent()` 补齐 `中文聊天吧` 并升级同分句一/三人称叙述与 `讲课/开会/唱歌` 过滤。
    - **`[MAJOR-4]` URL 编码脱敏、`query` 脱敏、KV 保留 `&` 与 `/api/rag/preview` 严格 `400`**：[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py) 与 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py) 均在 KV 脱敏字符类排除 `&`（保留 `&use_session=0`）；[server.py](../../Megumin_Live2D_Studio/server.py) `StudioHandler.log_message()` 先 `urllib.parse.unquote_plus` 再经 `_redact_error()` 脱敏，`GET /api/rag/preview` 脱敏 `payload["query"]` 并对非法 `use_session` / `lang` 严格返回 HTTP `400`；[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py) `explain()` 与 CLI `--explain` 均对 `query` 脱敏。
    - **`[MINOR-1]` `[Studio][RAG]` 切语当轮日志准确度**：[server.py](../../Megumin_Live2D_Studio/server.py) 改为从 `trace.get("zh_voice_mode")` 推导当轮生效 `lang=zh|ja`，在当轮切中文时准确打印 `lang=zh`。
    - **`[MINOR-2]` `llm_client` Mock 语种去重与双导入顺序**：[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py) 移除重复的 `_detect_mock_lang_switch` 及 `_MOCK_*_RE`，在 `generate_mock_segments()` 内通过函数级局部导入复用 `memory_store.detect_voice_lang_intent`，双导入顺序零循环导入。
    - **`[MINOR-3]` 前端字幕驻留不可变、标点回退、预取去重与异常态复位**：[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 移除 `setVoiceLangMode()` 对驻留字幕 `spokenLang`/`showJaSubtitle` 的就地覆写、`resolveSegmentSpeech()` 在 `zh` 档遇无发声字符（如 `……`）安全回退 `ja`、末段 `else` 统一调用 `this._abortActivePrefetch()`，以及 `sendMessage()` `finally` 异常退出时将遗留 `thinking`/`speaking` 复位为 `idle`。
    - **`[MINOR-4]` 消除空过 `if` 断言与补充 `AC11` 并发态校验**：[test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py) L508–515 改为无条件真实 Tier-4 `entity:vanir` 反全知守卫断言；[checklist.md](../task2/checklist.md) `AC11` 增补 `:8790` 空闲前提说明与并发态 `PRAGMA integrity_check == ok` + `schema_meta.updated_at` + 零测试词条污染联合核验。

- BEFORE（TDD 红基线）vs AFTER（独立复验绿基线）量化对比：

| 缺陷编号与维度 | BEFORE 红基线（未改生产代码实测） | AFTER 绿基线（独立复验实测） |
|---|---|---|
| `[MAJOR-1]` 12 条 OOS 空 Lore / 泛化裸词负例 | `12/12` 误触（7 条孤儿 FS + 5 条泛词，206–745 tok） | **`0/12` 误触（全部 `tok=0`, `lore=[]`, `fs=[]`）** |
| `[MAJOR-1]` 6 组（8 词）原著复合词正例 & 30/30 FS 自召回 | `偷外套/运动服` 漏 Lore（1/6 漏命中） | **`6/6` 复合词命中 & `30/30` FS 自召回保持 `100%`** |
| `[MAJOR-2]` 7 条语境化同音词正例 & 3 条自属负例 | 正例 `6/7` 漏召；负例 `0/3` | **正例 `7/7 (100%)` 命中；非原著负例 `0/3 (0%)`** |
| `[MAJOR-2]` `pure_command_short_circuit` 顺序（2 条） | 沃尔巴克切中文与冷却切中文均被短路为 `tok=0` | **`2/2` 全过（保留沃尔巴克+反全知+`zh` 及红眼冷却）** |
| `[MAJOR-2]` 代词续接负例（3 条）与正例（3 条） | 负例 `3/3` 劫持（727 tok）；跨实体共指漏 `entity:wiz` | **负例 `0/3` 劫持；正例 `3/3` 全过（含巴尼尔+维兹共指）** |
| `[MAJOR-3]` L1 称呼正例（5）与负例（5） | 正例 `5/5` 漏提；负例 `3/5` 误提（`干`/`有什么事吗`/`一下`） | **正例 `5/5` 全中；负例 `0/5` 误提** |
| `[MAJOR-3]` L1 爆裂打分正例（3）与 `prev_excited` 负例（4） | 正例 `95`/`98`/`120` 漏提；负例 `2/4` 误提（`18`/`2`） | **正例 `3/3` 全中；负例 `0/4` 误提** |
| `[MAJOR-3]` L1 语种正例（3）与第三人称叙述负例（3） | 正例 `中文聊天吧` 漏提；负例 `3/3` 全误提 | **正例 `3/3` 全中；负例 `0/3` 误提** |
| `[MAJOR-4]` KV `&`、URL 编码日志/`query` 脱敏、`/api/rag/preview` 400 | 4/4 红（吞 `&`、日志与 JSON 泄露密钥、非法参数返 `200`） | **4/4 全绿（保留 `&use_session=0`、零原串泄露、非法返 `400`）** |
| `[MINOR-1]` `[Studio][RAG]` 切语当轮日志 | 当轮打印过期 `lang=ja` | **当轮精准打印 `lang=zh`** |
| `[MINOR-2]` `llm_client` Mock 语种去重与双导入顺序 | 残留 `_detect_mock_lang_switch`、叙述误切 `zh`、`中文聊天吧` 漏切 | **单一真源去重、正负全准、双运行时双导入顺序全绿** |
| `[MINOR-3]` 前端 `jsc -m`（驻留字幕/标点回退/预取去重/`finally`） | 4/4 红（`M3A`/`M3B`/`M3D` + 裸置空 `_activePrefetch`） | **4/4 全绿（裸 `jsc -m` + `AC12` 无回归）** |
| `[MINOR-4]` 空过 `if` 断言与 `AC11` 并发态核验 | `test_04b` Tier-4 Vanir 被 `if` 包裹静默跳过；`AC11` 未区分在线并发态 | **无条件真实 Tier-4 Vanir 断言通过；`AC11` 增补联合零污染校验** |
| 双 Python 全量离线单测规模 | `57/57`（`18` 方法 / `163` 对抗样本；OOS 阶段 `22` 项红） | **`64/64`（`25` 方法 / `239` 样本，`3.12.14` & `3.14.6` 100% 绿灯）** |

- 本轮修改文件、幂等知识库哈希与热备证据：
  - **生产源码（仅改动 6 份 + 2 份重编 JSON）**：[build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py)、[lore_chunks.json](../../Megumin_Live2D_Studio/data/knowledge/lore_chunks.json)（SHA-256 `7ed1e90f371299a5ab817eda4a7ff16a0e0776505db464e0068afd2fe22755b8`，`83` 切片 / `126` 别名）、[fewshot_bank.json](../../Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json)（SHA-256 `79e82900352443f6e4e9020a9190d8eba5c58a7ad7690aeb2f96e8bece9c5af7`，`30` 样本）、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)。
  - **测试与收口文档**：[test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py)、[checklist.md](../task2/checklist.md)、[README.md](../../README.md)、[doc/handoffs/README.md](README.md) 及本交接文件。
  - **修改前 SQLite 在线热备**：`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_oos_polish.bak`（`0o444` 只读，`139,264` bytes，`sha256=2dd10136c2ded8d4638d3b150886f001fa8bba6a914f671cc01484b8956ac263`，`PRAGMA integrity_check == ok`，`dialogue_turns=45`, `user_profile_facts=2`, `explosion_scores=0`, `schema_meta=1`）。
  - **只读与历史文件 100% 零改动**：`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`doc/megumin_persona/`、`doc/task1/` 以及包括 [2026-12-10-task2-rag-and-edge-hardening.md](2026-12-10-task2-rag-and-edge-hardening.md) 与 [2026-12-10-task2-implemented.md](2026-12-10-task2-implemented.md) 在内的全部 `8` 份历史交接零改动；无 `.git`、无根目录 `data/`；`.env` 保持 `0o600` 且全程零读取。

- 证据分层独立实测验收（`2026-12-10`，macOS `arm64` / Apple M4 Pro 24 GB / `zsh`）：
  1. **Unit / 离线独立验收（全部 exit `0`）**：
     - 双 Python 全量 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`：`.venv_qwen` (`3.12.14`) `Ran 64 tests in 17.257s — OK`；宿主机 `python3` (`3.14.6`) `Ran 64 tests in 17.073s — OK`。
     - 静态/双导入/CLI/原样门禁：裸 `jsc -m Megumin_Live2D_Studio/js/dialogue-controller.js` exit `0`；`AC01` 双运行时（`py_files=10`）+ `AC01_ESM_JSC_OK`；双解释器双导入顺序 `PY312_ORDER1_OK` / `PY312_ORDER2_OK` / `PY314_ORDER1_OK` / `PY314_ORDER2_OK`；CLI `--explain` 验证 OOS 负例 `tok=0`、语境黑猫命中 `entity:chomusuke` (`FS-09`, `518 tok`)、动态密钥脱敏保留 `&lang=ja`；原文 `T2-00`（`readonly_anchors=20`）、`AC00`（`readonly_anchors=17`）、`AC04`（双编译 SHA-256 幂等）、`AC08`（切中文当轮实测 `[Studio][RAG] ... lang=zh`）与 `AC12`（`calls=3`）全部通过。
  2. **Live Read-Only 宿主机在线实测（`:8790` 平滑重载，`:18761` `8bit` 零重启，零写/零 `DELETE`）**：
     - 平滑重载 `:8790`（`PID 59623`）确认复用原 `:18761` `8bit` Worker（`PID 74371`，`qwen3_sft_ep4_8bit`, `loaded=true`, `sr=24000`, `rss_mb=2997.2`）。
     - `GET /api/status` 与 `GET /api/llm/config` 均 `200`（`deepseek-chat`, `rag_enabled=true`, `memory_backend=sqlite`, `api_key_configured=true`，零明文）；`GET /api/rag/preview` 实测 OOS 负例 `tok=0`、语境黑猫命中 `entity:chomusuke` (`518 tok`)、`use_session=invalid` 返 `400 INVALID_USE_SESSION`、`lang=fr` 返 `400 INVALID_LANG`；URL 编码动态凭据探针返 `200` 且 `payload["query"]` 与实时服务日志均落盘为 `[REDACTED]`（零原串泄露且完整保留 `&use_session=0`）；`GET /data/memory.sqlite3` 返 `404`；`GET /api/memory/profile` 完整保留 `热可可` 画像。
     - 正式库只读健康核验：`PRAGMA integrity_check == ok`、`dialogue_turns=50`（含现网用户自然对话增量）、`user_profile_facts=2`、`explosion_scores=0`、`schema_meta.updated_at=1796915163.077909`、`test_turn_hits=0`、`test_fact_hits=0`。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - 历史交接快照：[2026-12-10-task2-rag-and-edge-hardening.md](2026-12-10-task2-rag-and-edge-hardening.md)、[2026-12-10-task2-implemented.md](2026-12-10-task2-implemented.md)、[2026-12-10-task2-plan-finalized.md](2026-12-10-task2-plan-finalized.md)、[2026-12-10-task1-flexible-length-emotions.md](2026-12-10-task1-flexible-length-emotions.md)、[2026-12-10-task1-deepseek-live-verified.md](2026-12-10-task1-deepseek-live-verified.md)、[2026-12-10-task1-implemented.md](2026-12-10-task1-implemented.md)、[2026-12-10-task1-plan-finalized.md](2026-12-10-task1-plan-finalized.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
  - Task 2 完整五文件归档：[spec.md](../task2/spec.md)、[design.md](../task2/design.md)、[tasks.md](../task2/tasks.md)、[checklist.md](../task2/checklist.md)、[runbook.md](../task2/runbook.md)
  - OOS 加固核心源码与测试：[build_knowledge.py](../../Megumin_Live2D_Studio/scripts/build_knowledge.py)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[test_task2_rag_eval_matrix.py](../../Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py)
