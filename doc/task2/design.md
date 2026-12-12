# Task 2：原著深度人设升级、分层轻 RAG、SQLite 长期记忆与中日双语动态语音 设计

规格与验收矩阵见 [spec.md](spec.md)，项目环境与读写边界见 [project-config.md](../project-config.md)，Task 1 基线架构见 [doc/task1/design.md](../task1/design.md)，原著考据与分层蓝图见 [04_relationships_worldview_and_topic_matrix.md](../megumin_persona/04_relationships_worldview_and_topic_matrix.md)、[05_canon_scenes_and_bilingual_fewshots.md](../megumin_persona/05_canon_scenes_and_bilingual_fewshots.md) 与 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)。破坏性操作、环境灰度切换与宿主机在线验收步骤集中隔离于 `doc/task2/runbook.md`，分阶段实施计划与逐条验收清单分别见 `doc/task2/tasks.md` 与 `doc/task2/checklist.md`（计划门禁对应 `AC00`）。

---

## 一、组件职责总览与增量改动边界

### 1.1 组件职责总表

| 组件或文件路径 | 状态 | 核心职责 | 输入 → 输出 | 关联规则 / AC |
|---|---|---|---|---|
| `Megumin_Live2D_Studio/prompts/persona.txt` | 增量升级 | `L0` 静态核心人设层：锚定 29 卷黄金时间窗、反模板傲娇（仅对芸芸傲娇/对用户直球）、官方术语（`ウォルバク` / `首領`）、反上帝视角红线、8 情绪与 `excited` 红眼稀缺防穿帮、办法 2 中日双语 `"lang"` 切换规则及覆盖全 8 情绪与中日语的内嵌单行 JSON 示例 | UTF-8 文本文件（逐请求动态热读）→ `messages[0]`（`role: "system"` 字节级稳定前缀） | `R01`, `R03`, `R04`, `R12` / `AC03`, `AC14`, `AC15`, `AC16` |
| `Megumin_Live2D_Studio/config/llm_config.json` & `.env.example` | 增量扩展 | 在 100% 保留 Task 1 配置键基础上，增量声明 `rag_enabled`、`rag_inject_mode`、`rag_token_budget`、`memory_backend`、`memory_db_path`、`zh_max_chars_hint` 默认值与环境变量注释模板（保持 `DEEPSEEK_API_KEY=` 空值） | JSON 配置 + `LLM_ENV_FILE` / `os.environ` → `LLMRuntimeConfig` | `R01`, `R02`, `R07`, `R08`, `R12` / `AC01`, `AC02`, `AC06`, `AC07` |
| `Megumin_Live2D_Studio/scripts/build_knowledge.py` | 新增脚本 | 纯标准库离线幂等编译器：解析只读 `04`（跨译本别名表 + `16` 角色/组织 + `34` 癖好 + `3` 世界观 + `30` 场景 = `83` 切片）与 `05`（`FS-01..FS-30` 共 `30` 组样本），执行 Schema、`parse_and_validate_segments`、`cp932` 纯度与禁词校验后原子落盘 | 只读 `doc/megumin_persona/04*.md`、`05*.md` → `data/knowledge/{lore_chunks,fewshot_bank}.json` | `R01`, `R05` / `AC01`, `AC04` |
| `Megumin_Live2D_Studio/data/knowledge/lore_chunks.json` & `fewshot_bank.json` | 编译产物 | 离线编译生成的静态原著切片与双语黄金样本库，受 `server.py` 静态白名单保护禁止 HTTP 直出 | 静态 JSON 资产 → `MeguminRagRetriever` 内存倒排索引 | `R02`, `R05`, `R06` / `AC02`, `AC04`, `AC05` |
| `Megumin_Live2D_Studio/rag_retriever.py` | 新增模块 | 纯标准库 `MeguminRagRetriever` 与不可变快照 `_RagIndexSnapshot`：导出统一 `estimate_tokens()` 与 `RagResult`；Stage 1 跨译本别名精确归一与近 `1` 轮代词衰减延续 + Stage 2 中文字符 2-gram 与关键词 BM25 打分 + 低分返回空 `RagResult()`（`0` token 注入）+ Stage 3 近 `2` 轮 `excited` 红眼冷却门控、`forbidden_quotes` 后置守卫、`<= 750` tokens 紧凑降级封顶与缺失/损坏静默降级 | `(user_msg, recent_turns, token_budget)` → `RagResult`（`.format_context_block()` 输出 `L2` 动态块或 `""`） | `R01`, `R06`, `R07` / `AC01`, `AC05`, `AC06`, `AC14`, `AC15` |
| `Megumin_Live2D_Studio/memory_store.py` & `data/memory.sqlite3` | 增量扩展 | 基类 `MemoryStore` 序列化保留每段 `"lang"` 字段并下沉完整内存态 `L1` 多态接口与单调 `_turn_seq`；新增 `SQLiteMemoryStore(MemoryStore)`（`sqlite3` WAL + `busy_timeout` + `RLock`），跨重启正序恢复近 `10` 轮短期滑窗并水合 `L1` 用户长期画像与爆裂打分史（`<= 350` tokens 衰减裁剪），内置纯标准库规则提取与 DB 异常安全回滚回退内存模式 | 对话轮次 / 异步提取结果 → SQLite WAL 持久化记录、`L1` 画像块与 `MemoryProfileSnapshot` | `R01`, `R08`, `R09`, `R10`, `R11`, `R12` / `AC01`, `AC07`, `AC08`, `AC09`, `AC10`, `AC16` |
| `Megumin_Live2D_Studio/llm_client.py` | 增量扩展 | 办法 2 双语 `segments` 四键（`{ja, zh, emotion, lang}`）归一化、全半角兼容 `strip_stage_brackets` 与分语种 `zh` 清洗、`lang=="zh"` 允许 `ja==""`、双语 `build_retry_correction_prompt`、`STUDIO_DIR` 相对路径归一化与 `_coerce_bool`、`trailing_system` / `merge_system` 装配、`generate_mock_segments` 优先级路由及清理 `べ、別に` 与问候 `excited` 考据债 | `(user_message, context_messages, config, persona_text, dynamic_context)` → `ChatTurnResult` | `R01`, `R02`, `R07`, `R11`, `R12`, `R13` / `AC01`, `AC02`, `AC06`, `AC10`, `AC11` |
| `Megumin_Live2D_Studio/server.py` | 增量扩展 | 实例挂载 `SQLiteMemoryStore`、`MeguminRagRetriever`、`memory_clear_epoch` 与 `wait_for_extractions()`；在 `_handle_chat_post` 编排 `L1+L2` 检索与非阻塞后台守护线程提取（事务级世代校验防脏写回）；新增 `GET /api/memory/profile`；扩展 `DELETE /api/chat/history`（支持 `scope=session` 或 `scope=all`）；静态白名单阻断 `GET /data/*`、`/scripts/*` 返 `404`；保留 `/api/synth/qwen/stream` 与 `/api/synth/qwen` 双语透传 | HTTP 请求 → 结构化 JSON 响应 / TTS 代理流 / `404` 隔离拦截 | `R01`, `R02`, `R07`–`R10` / `AC01`, `AC02`, `AC06`–`AC09`, `AC16` |
| `Megumin_Live2D_Studio/js/dialogue-controller.js` | 增量扩展 | 保持零顶层 DOM 依赖并对 `AbortController`/`setTimeout`/`clearTimeout` 做无宿主降级保护（100% 通过 `jsc -m`）；新增 `voiceLangMode`（`auto`/`ja`/`zh`）、播音中途切档预取失效重取、逐段语言解析与 `lang=="zh" && ja==""` 切强制日语时的非空回退保护、双语 `_buildTtsPayload`、分级 `clearHistory(scope)` 与 `fetchMemoryProfile()` | 用户发送 / 语言切换 / 自动化调用 → 双语单锁 TTS 请求流与舞台/字幕状态转换 | `R01`, `R10`, `R14`, `R15` / `AC01`, `AC09`, `AC12`, `AC13`, `AC16` |
| `Megumin_Live2D_Studio/index.html` & `style.css` | 增量扩展 | `💬 AI 对话模式` 新增 `自动(跟随惠惠)` / `强制日语` / `强制中文` 切换控件与长期记忆画像查看/分级清空入口；中文朗读或空 `ja` 时统一按 `effectiveSpeech.showJaSubtitle` 隐藏 `#subtitleJa` 与气泡 `.chat-seg-ja`；全量 `createElement` + `textContent` 防 XSS；保持 `1440×900` 零遮挡与 `🎙️ 直接配音模式` 兼容；新增 `4` 个 `window.__MEGUMIN_STUDIO__` 钩子（共 `23` 个） | 用户交互 / 浏览器渲染 → 双语 HUD、对话气泡、记忆抽屉与 23 钩子自动化接口 | `R01`, `R10`, `R14`, `R15` / `AC09`, `AC12`, `AC13`, `AC16` |
| `Megumin_Live2D_Studio/tests/test_task1_llm.py` & `tests/test_task2_*.py` | 升级 + 新增 | 升级 `test_task1_llm.py` 四处历史适配（四键 `lang`、清理 Mock 禁词/红眼、`persona.txt` 示例数 `>= 3`、`TestStudioServerRoutes` 内存后端与 `.env` 隔离）；新增纯标准库 `test_task2_*.py` 全量覆盖知识编译、RAG 检索/冷却/守卫/降级、SQLite WAL/并发/双世代清理、双语解析与静态 `404` 门禁 | `unittest discover` → 确定性离线回归断言与退出码 `0` | `R01`–`R13` / `AC01`–`AC11` |

### 1.2 现网文件精确行号基准与增量修改边界

基于现网源码逐行核查，各既有文件的修改锚点严格锁定如下（只读目录 `Megumin_Live_Playground/worker_qwen.py`、`models/`、`classified/`、`doc/megumin_persona/` 与 `doc/task1/` 保持 **0 行改动**）：

1. **`Megumin_Live2D_Studio/prompts/persona.txt`（现网 37 行 / 3,548 字符，去尾换行 3,547 字符，`estimate_tokens()` 实测 `2,225` tokens）**：
   - **现网基线**：已落盘 `06` 方案 A 的 29 卷考据正文（L1-25）与 5 组纯日语单行 JSON 示例（L29/L31/L33/L35/L37），但尚未声明 `"lang": "ja" | "zh"` 字段、中文口语切换延续规则与中文单段 `<= 85` 字声学约束。
   - **增量修改点**：
     - 在 `【五态日语与TTS规范】`（L16-20）与 `【JSON与8情绪/红眼】`（L22-25）增量补充办法 2 双语字段契约：默认 `"lang": "ja"`（省略时亦代表日语；**当 `"lang": "ja"` 或省略时，即使上文历史消息中包含 `"ja": ""` 的中文轮次，本轮每段 `"ja"` 也绝不可为空，必须填满 `30~95` 字非空纯日文口语台词**，且 `zh` 逐句对应）；仅当用户明确要求“说中文/用中文聊/讲普通话”或动态记忆标明默认中文语音偏好（且本轮未要求切回日语）时，切换为 `"lang": "zh"`、置 `"ja": ""` 以省 Token 降延迟，并在后续轮次持续保持 `"lang": "zh"` 直至用户要求切回日语；中文语音段 `"zh"` 须为单段建议 `<= 85` 字的自然口语（零括号动作、零星号、零颜文字/Emoji、避开拗口纯英文缩写）。
     - 在 `参考示例` 区（L27-37）保留覆盖全 8 情绪、1 段 `neutral`、3 段通篇 `happy`、爆炎小市民、盗贼团不亮红眼及 5 段唯一 `excited` 的日语示例，并新增示例 F（中文语音切换示例：`{"segments":[{"ja":"","zh":"哼哼，想听我直接用中文陪你聊天吗？没问题哦，身为红魔族第一的天才大魔法师，这种小事根本难不倒我！","emotion":"proud","lang":"zh"},{"ja":"","zh":"在你要求换回日语之前，我就一直这样跟你说话啦。今天有什么想跟我分享的事吗？","emotion":"happy","lang":"zh"}]}`）。
2. **`Megumin_Live2D_Studio/llm_client.py`（现网 916 行）**：
   - **L60-77 `build_retry_correction_prompt()` 与 `_SECRET_REDACT_RE`**：扩展修正提示词说明可选 `"lang"`（`"ja"` 时要求非空纯日文 `ja` 与非空中文 `zh`；`"zh"` 时允许 `ja` 为 `""` 且要求非空纯口语中文 `zh`）；`_SECRET_REDACT_RE` 在 `Bearer ...` 与 `sk-...` 基础上增补键值型凭据正则 `(?i:\b(?:DEEPSEEK_API_KEY|LLM_API_KEY|api_key)\s*[:=]\s*['"]?)[^\s'",;]+`，确保单参数调用 `redact_secrets(str(e))` 亦能擦除自定义格式密钥。
   - **L119-161 `LLMRuntimeConfig` & L326-445 `load_runtime_config()`**：新增 `_coerce_bool(val, default)`（将 `"0"/"false"/"no"/"off"` 解析为 `False`、`"1"/"true"/"yes"/"on"` 解析为 `True`，防止 `bool("0") == True` 误判）；新增 `zh_max_chars_hint: int`（默认 `85` / `LLM_ZH_MAX_CHARS_HINT`）、`rag_enabled: bool`（默认 `True` / `LLM_RAG_ENABLED`）、`rag_inject_mode: str`（默认 `"trailing_system"` / `LLM_RAG_INJECT_MODE`，仅允许 `"trailing_system"` 或 `"merge_system"`，非法值回退 `"trailing_system"`）、`rag_token_budget: int`（默认 `750` / `LLM_RAG_TOKEN_BUDGET`）、`memory_backend: str`（默认 `"sqlite"` / `LLM_MEMORY_BACKEND`）、`memory_db_path: str`（默认 `"data/memory.sqlite3"` / `LLM_MEMORY_DB_PATH`）。**相对路径锚定规则**：凡 `raw_db_path != ":memory:"` 且 `not os.path.isabs(raw_db_path)`，若以 `"Megumin_Live2D_Studio/"` 开头则相对 `WORKSPACE_DIR` 解析，否则一律相对 `STUDIO_DIR` 解析为绝对路径（`os.path.abspath(os.path.join(STUDIO_DIR, raw_db_path))`），彻底杜绝从仓库根目录运行 `./Megumin_Live2D_Studio/start.sh` 时越界在根目录创建 `data/`；`to_public_dict()` 增量暴露 `zh_max_chars_hint`、`rag_enabled`、`rag_inject_mode`、`rag_token_budget`、`memory_backend`（不暴露宿主机绝对路径与 `api_key`）。
   - **L463-474 `strip_stage_brackets(text: str)` & L484-530 `parse_and_validate_segments(raw_text, ...)`**：保持公开函数名与首步 `strip_think_and_fences(raw_text)` 不变；将 `_STAGE_BRACKET_RE` 升级为兼容全半角混配的 `[（(][^）)]*[）)]|\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]`；解析 `lang`（`raw_lang.strip().lower() == "zh"` 为 `"zh"`，其余全归 `"ja"`）；当 `lang == "zh"` 时对 `raw_zh` 执行全量 `strip_stage_brackets` 并剥离颜文字/音符/波浪装饰符与 Emoji（要求清洗后 `zh` 非空，允许 `ja == ""`）；当 `lang == "ja"` 时对 `raw_ja` 执行全量 `strip_stage_brackets`，对 `raw_zh` 字幕剥离星号/`[]`/`【】` 及首尾舞台动作圆括号（保留句中正常括号补充说明，要求清洗后 `ja` 与 `zh` 双非空）；固定产出四键字典 `{"ja": ja, "zh": zh, "emotion": emotion, "lang": lang}`。
   - **L533-614 `generate_mock_segments(user_message: str)`**：严格按 **「① 单轮混语分支（`"双语混测"`/`"中日混语"`）→ ② 中文语音分支（`"说中文"`/`"用中文"`/`"讲中文"`/`"普通话"`）→ ③ 既有日语分支」** 的优先级顺序匹配（防止 `"请用中文陪我聊天"` 被 L564 `"陪"` 分支截胡）；清理 **L598** 遗留禁词 `べ、別に…` 与 **L612** 默认问候第 2 段误标 `"excited"`（改为 `"proud"`）；所有分支显式附带 `"lang"` 四键。
   - **L780-916 `StatelessLLMClient.chat()`**：增量支持可选参数 `dynamic_context: str = ""`，按 `cfg.rag_inject_mode` 构造 `base_messages`；L914 `fallback: true` 降级段同步补齐 `"lang": "ja"`。
3. **`Megumin_Live2D_Studio/memory_store.py`（现网 107 行）**：
   - **基类 `MemoryStore` 多态下沉与单调序号**：内部锁升级为 `self._lock = threading.RLock()`；`append_turn` 保留归一化 `"lang"` 四键；维护跨 `scope="session"` 单调递增的 `self._turn_seq`（仅 `scope="all"` 归零）与清理世代 `self._clear_generation`；在基类直接提供内存态 `L1` 画像/打分表与统一公开接口 `get_long_term_context(token_budget=350, current_user_msg="")`、`get_profile_snapshot()`、`upsert_fact()`、`record_explosion_score()`、`apply_extracted_updates()`、`clear_by_scope(scope="session")`、`clear(include_long_term=False)`、`close()`，确保 `LLM_MEMORY_BACKEND="memory"` 与 SQLite 异常降级模式 100% 接口多态零 `AttributeError`。
   - **文件尾部新增 `SQLiteMemoryStore(MemoryStore)`** 与模块级纯标准库函数 `extract_memory_updates()`、`estimate_tokens()`。
4. **`Megumin_Live2D_Studio/server.py`（现网 1067 行）**：
   - **L189-202 `ensure_qwen_worker()`**：自拉起 `worker_qwen.py` 子进程构造 `env_q` 时显式剔除 `DEEPSEEK_API_KEY`、`LLM_API_KEY`、`OPENAI_API_KEY`、`LLM_ENV_FILE` 四项凭据变量，落实最小权限隔离。
   - **L30-32 & L387-403 `import memory_store`、`DEFAULT_*` 与 `StudioHTTPServer`**：固定通过 `import memory_store` 调用 `memory_store.extract_memory_updates(...)`（保障模块级属性猴子补丁兼容）；模块级 `DEFAULT_MEMORY_STORE = MemoryStore(max_turns=10)` 保持纯内存不触盘；`StudioHTTPServer.__init__` 按配置实例化 `self.memory_store`、`self.rag_retriever`、`self.memory_clear_epoch = 0` 及在途提取条件变量计数器，新增 `wait_for_extractions(timeout: float = 2.0) -> bool` 并在 `server_close()` 中先等待在途提取结束再调用 `self.memory_store.close()`。
   - **L561-582 `do_DELETE()`**：支持 `/api/chat/history?scope=session|all` 分级清理与非法 `scope` `400`（`INVALID_SCOPE`）校验。
   - **L583-691 `_handle_get()`**：新增 `GET /api/memory/profile`；维持显式静态白名单，阻断 `/data/*`、`/scripts/*` 及其编码、双斜杠、大小写与穿越变体返回 `404`。
   - **L736-879 `_handle_chat_post()`**：锁内传入 `current_user_msg=user_msg` 读取 `L1` 动态块（切回日语当轮自动屏蔽旧中文偏好并注入非空 `ja` 强提示），锁外检索 `L2` 与请求上游 LLM；上游返回后在**单次 `with self.server.chat_lock:` 原子提交窗口**内先设 `self.connection.settimeout(5.0)` 并调 `self._reserve_extraction_slot()` 预占位（使 `_pending_extractions += 1` 先于首字节可见），若 `_send_json(200, ...)` 发送成功则同锁完成 `store.append_turn` 并移交受 `_clear_generation` 事务保护的后台守护线程更新 `L1`（若写失败则在 `finally:` 释放槽位且零写库）。
   - **L901-1018 `/api/synth/qwen/stream` 与 `/api/synth/qwen`**：原封保留；只读 `Megumin_Live_Playground/worker_qwen.py:198-209` 原生读取 `req.get("lang")` 映射 `"Japanese"` / `"Chinese"`。
5. **`Megumin_Live2D_Studio/js/dialogue-controller.js`（现网 787 行）、`index.html`（现网 1626 行）、`style.css`（现网 1614 行）**：
   - `dialogue-controller.js`：对 `AbortController`、`setTimeout`、`clearTimeout` 增加 `typeof === 'function'` 无宿主保护（裸 `jsc -m` 直接可跑 `sendMessage`）；`hydrateHistory` 与 `sendMessage` 保留每段 `lang` 四键；新增 `setVoiceLangMode(mode)`（播音中途切档时自动 `abort` 失配的后台预取并按新档位重取）、`getVoiceLangMode()`、`fetchMemoryProfile()`，升级 `clearHistory(scope = 'session')`（无条件递增 `this.turnId` 并完整透传后端响应字段）与 `getState()`（含 `voiceLangMode`）。
   - `index.html` & `style.css`：在 `#chatModePanel`（L153-168）增加三档语音切换与记忆管理折叠区；舞台 `#subtitleJa` 与气泡 `.chat-seg-ja` 统一以 `effectiveSpeech.showJaSubtitle` 为唯一真源；`clearDialogueHistory` 同步置 `uiState.hasLiveChatActivity = true` 与递增 `uiState.profileReqSeq` 防止初始 `hydrateChatHistory` 或在途画像请求乱序回刷；在 L1583-1606 扩展 4 个 `window.__MEGUMIN_STUDIO__` 钩子至 23 个。
6. **`Megumin_Live2D_Studio/tests/test_task1_llm.py`（现网 923 行）**：
   - 精准完成四处历史适配：① **L228-230** 归一化断言补齐 `"lang": "ja"` 四键；② **L304-310** 对齐清理 `べ、別に` 与默认问候第 2 段 `"excited" -> "proud"`；③ **L332** `assertEqual(len(examples), 5)` 放宽为 `assertGreaterEqual(len(examples), 3)` 并兼容 `lang=="zh"` 示例断言；④ **L647-670 `TestStudioServerRoutes.setUp()` / `tearDown()`** 统一注入 `mock.patch.dict(os.environ, {"LLM_ENV_FILE": self.env_file, "LLM_MEMORY_BACKEND": "memory"}, clear=False)`，确保 `_start_studio()` 零触碰真实 `.env` 与生产 `data/memory.sqlite3`，保持 `port_a`/`port_b` 双实例隔离测试零削弱通过。

---

## 二、分层上下文装配与中日双语单锁流式+预取时序设计

### 2.1 分层上下文装配（`L0 + 滑窗 + L1 + L2`）与 Prefix Cache 友好机制（`R03`, `R06`–`R08`, `R12`）

```mermaid
flowchart TD
    REQ["POST /api/chat (user_msg <= 2000 字)"] --> LOCK1["获取 server.chat_lock: 递增 chat_epoch, 快照 clear_epoch"]
    LOCK1 --> HIST["读取短期滑窗: store.get_context_messages(max_turns=10)"]
    LOCK1 --> L1READ["读取 L1 长期记忆: store.get_long_term_context(token_budget=350, current_user_msg=user_msg)"]
    LOCK1 --> TURNS["快照 recent_turns = store.get_history()"]

    TURNS --> RAG{"cfg.rag_enabled 为真?"}
    RAG -->|"是"| RET["MeguminRagRetriever.retrieve(user_msg, recent_turns, token_budget=750)"]
    RAG -->|"否"| EMPTY["返回空 RagResult() (format_context_block() == '')"]

    RET --> S1["Stage 1: 跨译本别名归一 + 近 1 轮代词衰减延续 (x0.45)"]
    S1 --> S2["Stage 2: 关键词 + 中文字符 2-gram BM25 打分"]
    S2 --> TH{"最高分 >= min_score (2.2)?"}
    TH -->|"否 (寒暄/无关话题)"| EMPTY
    TH -->|"是"| S3["Stage 3: 近 2 轮 excited 冷却门控 + forbidden_quotes 守卫 + <=750 tok 紧凑裁剪"]

    L0["L0 静态核心层 prompts/persona.txt (字节级不变前缀)"] --> MODE{"cfg.rag_inject_mode"}
    HIST --> MODE
    L1READ --> MODE
    S3 --> MODE
    EMPTY --> MODE

    MODE -->|"trailing_system (默认推荐)"| M_TRAIL["messages[0]=system(L0) -> messages[1..2N]=滑窗 -> messages[2N+1]=system(L1+L2, 非空才插) -> user"]
    MODE -->|"merge_system (严格单 system 兼容)"| M_MERGE["messages[0]=system(L0 + 分隔符 + L1+L2) -> messages[1..2N]=滑窗 -> user"]

    M_TRAIL --> UP["StatelessLLMClient.chat -> JSON 8步双语校验 + 至多 1 次纠错重试"]
    M_MERGE --> UP
    UP --> LOCK2["单次获取 server.chat_lock: 校验 not fallback & not disconnected & req_epoch & clear_epoch"]
    LOCK2 -->|"校验通过"| SEND["设 socket 5s 写超时 + _reserve_extraction_slot() + _send_json(200)"]
    SEND -->|"发送成功"| PERSIST["同锁同步写短期滑窗 append_turn -> 移交守护线程异步更新 L1 SQLite"]
    SEND -->|"发送失败"| REL["finally 释放预留槽位且跳过写库"]
    LOCK2 -->|"未通过 (fallback/断连/已被抢占)"| SKIP["若未断连发回 200 fallback -> 跳过写库与异步提取"]
```

- **Prefix Prompt Cache 字节级稳定保障（`R03`、`R07` / `AC03`、`AC06`）**：
  1. 在默认的 `LLM_RAG_INJECT_MODE=trailing_system` 下，`messages[0]` 恒定为 `{"role": "system", "content": effective_persona}`，跨不同原著话题、不同轮次及 `L1`/`L2` 命中变化时 **100% 字节级一致**，且紧随其后的 `messages[1..2N]` 滑窗历史亦随轮次单调追加，使 DeepSeek `deepseek-chat` 等基于 Token 前缀树的缓存引擎可稳定复用 `L0`（约 `2,350 ~ 2,600` tokens）及历史滑窗前缀；当 `L1` 与 `L2` 均为空串（如首轮无画像且输入日常寒暄“哈哈”）时，**不插入**尾部动态 `system` 消息（`0` 额外 token 开销）。
  2. 在 `LLM_RAG_INJECT_MODE=merge_system` 下，仅当动态块非空时将其通过固定分隔符 `\n\n--- [运行时动态记忆与原著参考] ---\n` 追加至 `messages[0]["content"]` 尾部，保证 `L0` 仍处于字节偏移 `0` 的绝对前缀位置，同时兼容仅允许首条消息为 `system` 角色的第三方本地网关。
- **纯标准库确定性 Token 估算器（跨模块统一导出）**：在 `rag_retriever.py` 与 `memory_store.py` 统一定义并导出 `estimate_tokens(text: str) -> int`——统计覆盖 `"\u2e80" <= ch <= "\u9fff"`（CJK 统一表意文字与部首扩展）、`"\u3040" <= ch <= "\u30ff"`（平片假名）、`"\u3000" <= ch <= "\u303f"`（CJK 标点符号）及 `"\uff00" <= ch <= "\uffef"`（全角 ASCII 与半角假名）的字符数 `cjk_count` 与其余字符数 `other_count = len(text) - cjk_count`，统一按 `math.ceil(cjk_count * 0.75 + other_count * 0.32)`（空串返回 `0`）计算预算，严格保障 `L1 <= 350` tokens（`AC07`）、`L2 <= rag_token_budget`（默认 `750` tokens，`AC06`）。

### 2.2 中日双语单锁流式起播 + 后台预取播放时序图（`R09`, `R11`, `R14`, `R15` / `AC08`, `AC12`, `AC13`, `AC16`）

```mermaid
sequenceDiagram
    participant U as "用户 / __MEGUMIN_STUDIO__"
    participant DC as "DialogueController (turnId=T)"
    participant SRV as "server.py (:8790)"
    participant DB as "SQLiteMemoryStore + RagRetriever"
    participant LLM as "DeepSeek / Mock"
    participant BUS as "MeguminTTSAudioBus + wLipSync"
    participant W as "worker_qwen.py (:18761 单锁)"
    participant STG as "MeguminLive2DStage + HUD"

    U->>DC: "sendMessage(先用日语报号，再用中文夸夸我)"
    DC->>DC: "++turnId(T), abort旧轮次, audioBus.stop(), state=thinking"
    DC->>BUS: "同步手势栈启动 ensureAudioReady() (800ms超时保护)"
    DC->>SRV: "POST /api/chat {message}"
    SRV->>DB: "锁内读滑窗 + L1画像(<=350 tok) + 锁外 L2检索(<=750 tok)"
    SRV->>LLM: "messages(L0 + 滑窗 + trailing_system(L1+L2) + user)"
    LLM-->>SRV: "segments: [seg0(lang=ja, proud), seg1(lang=zh, ja='', happy)]"
    SRV->>DB: "单次入锁校验 epoch/断连 -> _reserve_extraction_slot() -> 发 HTTP 200 -> 同锁 append_turn(保留lang)"
    SRV-->>DC: "HTTP 200 {segments: [seg0, seg1], fallback: false}"
    par "后台守护线程非阻塞提取 L1"
        SRV->>DB: "memory_store.extract_memory_updates -> 事务内校验 _clear_generation 写 WAL"
    and "前端第 0 段流式起播 (resolveSegmentSpeech -> lang=ja)"
        DC->>STG: "applyEmotion(proud) + 显示 zh 主字幕与 ja 副字幕"
        DC->>BUS: "speakStream({text: seg0.ja, lang: 'ja', max_new_tokens: 520})"
        BUS->>SRV: "POST /api/synth/qwen/stream"
        SRV->>W: "POST /synth_stream (lang='ja' -> language='Japanese', 拿锁)"
        W-->>BUS: "NDJSON PCM16 分块 -> Web Audio + wLipSync 四轴口型"
        W-->>BUS: "NDJSON done (释放 Worker 单锁，浏览器仍在播剩余约55%缓冲)"
    end
    par "趁 seg0 播音窗口后台预取 seg1 (resolveSegmentSpeech -> lang=zh)"
        DC->>BUS: "settle(synthesizeWav({text: seg1.zh, lang: 'zh', max_new_tokens: 520}))"
        BUS->>SRV: "POST /api/synth/qwen"
        SRV->>W: "POST /synth (lang='zh' -> language='Chinese', 串行拿锁)"
        W-->>BUS: "24kHz WAV -> decodeAudioData -> AudioBuffer1"
    and "等待 seg0 真实扬声器播毕"
        DC->>BUS: "waitForPlaybackEnd(signal)"
    end
    DC->>STG: "applyEmotion(happy) + 仅显 zh 主字幕 (自动隐藏 #subtitleJa)"
    DC->>BUS: "playDecodedBuffer(AudioBuffer1) (~0ms 无缝衔接中文口型)"
    BUS-->>DC: "AudioBuffer1 onended"
    DC->>STG: "校验 turnId===T -> state=idle, applyEmotion(neutral), 3.5s 淡出字幕"
```

---

## 三、`SQLiteMemoryStore(MemoryStore)` 存储架构与长期记忆设计

### 3.1 SQLite 连接 PRAGMA 与完整 DDL 表结构（`R08` / `AC07`）

`SQLiteMemoryStore` 默认落盘于经 `STUDIO_DIR` 锚定后的 `Megumin_Live2D_Studio/data/memory.sqlite3`（测试环境通过 `LLM_MEMORY_DB_PATH` 指向 `tempfile` 临时文件或 `":memory:"` 彻底隔离）。初始化时将父目录创建（`if db_path != ":memory:" and parent_dir: os.makedirs(parent_dir, exist_ok=True)`）、连接建立、PRAGMA、建表及全表水合统一包裹在 `try ... except (sqlite3.Error, OSError):` 降级保护块内部，建立连接后立即执行以下 PRAGMA 与幂等 DDL：

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS schema_meta (
    meta_key   TEXT PRIMARY KEY,
    meta_value TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dialogue_turns (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_index    INTEGER NOT NULL,
    user_text     TEXT    NOT NULL,
    assistant_raw TEXT    NOT NULL,
    segments_json TEXT    NOT NULL,
    created_at    REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dialogue_turns_id
    ON dialogue_turns (id DESC);

CREATE TABLE IF NOT EXISTS user_profile_facts (
    fact_key       TEXT    PRIMARY KEY,
    category       TEXT    NOT NULL CHECK (category IN (
                       'address_name',
                       'voice_lang',
                       'preference',
                       'schedule',
                       'milestone'
                   )),
    fact_value     TEXT    NOT NULL,
    salience       REAL    NOT NULL DEFAULT 1.0,
    source_turn_id INTEGER,
    updated_at     REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_profile_cat_updated
    ON user_profile_facts (category, updated_at DESC);

CREATE TABLE IF NOT EXISTS explosion_scores (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    score            INTEGER NOT NULL CHECK (score BETWEEN 0 AND 999),
    note             TEXT    NOT NULL DEFAULT '',
    source_user_text TEXT    NOT NULL DEFAULT '',
    created_at       REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_explosion_scores_created
    ON explosion_scores (created_at DESC);
```

- **四表职责、正序恢复 SQL 与无外键单调序号约束**：
  1. `schema_meta`：写入 `('schema_version', '1', now)`，为未来平滑迁移提供确定性版本锚点。
  2. `dialogue_turns`：持久化已完成的短期对话轮次；`segments_json` 与 `assistant_raw` 均存储包含四键 `{"ja", "zh", "emotion", "lang"}` 的规范化无围栏 JSON。每次 `append_turn` 入库后自动执行滑窗裁剪 `DELETE FROM dialogue_turns WHERE id NOT IN (SELECT id FROM dialogue_turns ORDER BY id DESC LIMIT ?)`（保留上限取 `max(self._max_turns, 50)` 条物理缓冲）；进程启动恢复短期滑窗时固定执行子查询正序 SQL：
     `SELECT id, turn_index, user_text, assistant_raw, segments_json, created_at FROM (SELECT id, turn_index, user_text, assistant_raw, segments_json, created_at FROM dialogue_turns ORDER BY id DESC LIMIT ?) ORDER BY id ASC`
     （参数传 `self._max_turns` 默认 `10`），确保重启新建实例后按严格时间正序精确恢复**最新** `10` 轮（而非误取最老 `10` 轮或倒序返回，`AC07`）。
  3. `user_profile_facts`：`source_turn_id` **刻意不设指向 `dialogue_turns(id)` 的外键约束**（保证 `PRAGMA foreign_keys = ON` 下执行 `scope=session` 清空 `dialogue_turns` 时绝不触发外键冲突或误级联删长期画像）。同时维护跨重启、跨 `scope=session` 单调递增的 `self._turn_seq`（启动时取 `max(MAX(dialogue_turns.turn_index), MAX(user_profile_facts.source_turn_id), 0)`，**仅在 `scope=all` 时归零**），且写入画像时强制附加单调防倒退条件：
     `INSERT INTO user_profile_facts (...) VALUES (...) ON CONFLICT(fact_key) DO UPDATE SET ... WHERE excluded.source_turn_id IS NULL OR user_profile_facts.source_turn_id IS NULL OR excluded.source_turn_id >= user_profile_facts.source_turn_id`
     从数据库层彻底阻断并发后台提取线程乱序调度时旧轮次覆写新轮次称呼或语言偏好。
  4. `explosion_scores`：按时间顺序追加用户给惠惠每日爆裂魔法的打分（`0..999` 分）与简短评语，保留最近 `20` 条记录并在 `L1` 上下文装配时注入最近 `3` 次打分与历史最高分。

### 3.2 基类多态下沉、线程锁、连接生命周期与安全回滚降级（`R08`, `R10` / `AC07`, `AC09`）

- **基类 `MemoryStore` 多态接口下沉（`memory` 与 `sqlite` 100% 行为多态）**：
  - 基类 `MemoryStore` 直接持有内存态 `self._turns`、`self._facts: dict[str, dict[str, Any]]`、`self._explosion_scores: list[dict[str, Any]]`、单调 `self._turn_seq: int = 0`、清理世代 `self._clear_generation: int = 0` 与可重入锁 `self._lock = threading.RLock()`，并完整实现全部 `L1` 画像读写、裁剪与分级清理方法；子类 `SQLiteMemoryStore(MemoryStore)` 在复用基类内存镜像的基础上叠加 SQLite WAL 持久化，从而使 `LLM_MEMORY_BACKEND="memory"`、`server.py` 模块级 `DEFAULT_MEMORY_STORE` 以及 SQLite 故障降级态共享 **100% 相同的公开方法表**，零 `AttributeError`。
- **单连接可重入锁、急切水合与安全回滚降级（`R08` / `AC07`）**：
  - `SQLiteMemoryStore` 使用同一把 `self._lock` 串行化本进程对 `self._conn`（`sqlite3.connect(db_path, timeout=5.0, check_same_thread=False)`）的全部读写事务，配合 `PRAGMA busy_timeout = 5000` 与 `WAL` 模式消除并发锁死；`__init__` 建表后在同一保护块内立即急切读取 `dialogue_turns`、`user_profile_facts`、`explosion_scores` 三表水合至基类内存（同时完成数据页完整性急切校验）。
  - **无泄漏回滚降级契约**：无论在 `__init__` 还是运行期任意方法内捕获 `(sqlite3.Error, OSError)`，必须在 `with self._lock:` 内**先执行** `try: conn.rollback() except Exception: pass` 与 `try: conn.close() except Exception: pass` 释放所有隐式写事务与 `-wal`/`-shm` 文件句柄，随后置 `self._conn = None`、`self.degraded_to_memory = True` 并打印单行 `redact_secrets()` 脱敏告警，无缝退回基类已水合的内存镜像继续服务（已落盘的 `L1` 画像在运行期降级后零丢失）。
  - 提供显式 `close() -> None` 方法并在 `StudioHTTPServer.server_close()`（等待在途后台提取完成后）联动调用，离线检查脚本统一使用 `contextlib.closing(sqlite3.connect(...))`，确保零句柄泄漏。
- **冻结的数据结构与公开方法签名**：

```python
from __future__ import annotations

import dataclasses
from typing import Any, Mapping, Sequence


@dataclasses.dataclass(frozen=True)
class MemoryProfileSnapshot:
    backend: str                # "sqlite" | "memory" | "sqlite_degraded_memory"
    degraded: bool
    turn_count: int
    max_turns: int
    default_voice_lang: str     # "ja" | "zh"
    facts: list[dict[str, Any]]
    explosion_scores: list[dict[str, Any]]
    l1_token_estimate: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "backend": self.backend,
            "degraded": self.degraded,
            "turn_count": self.turn_count,
            "max_turns": self.max_turns,
            "default_voice_lang": self.default_voice_lang,
            "facts": [dict(f) for f in self.facts],
            "explosion_scores": [dict(s) for s in self.explosion_scores],
            "l1_token_estimate": self.l1_token_estimate,
        }


class MemoryStoreProtocol:
    """Frozen polymorphic public interface implemented by MemoryStore & SQLiteMemoryStore."""

    def append_turn(
        self,
        user_text: str,
        normalized_segments: list[dict[str, str]],
        max_turns: int | None = None,
    ) -> dict[str, Any]: ...

    def get_context_messages(self, max_turns: int | None = None) -> list[dict[str, str]]: ...
    def get_history(self) -> list[dict[str, Any]]: ...

    def get_long_term_context(
        self,
        token_budget: int = 350,
        current_user_msg: str = "",
    ) -> str: ...

    def get_profile_snapshot(self) -> MemoryProfileSnapshot: ...

    def upsert_fact(
        self,
        fact_key: str,
        fact_value: str,
        category: str = "preference",
        salience: float = 1.0,
        source_turn_id: int | None = None,
    ) -> bool: ...

    def record_explosion_score(
        self,
        score: int,
        note: str = "",
        source_user_text: str = "",
    ) -> dict[str, Any]: ...

    def apply_extracted_updates(
        self,
        updates: Mapping[str, Any],
        expected_clear_gen: int | None = None,
        source_turn_id: int | None = None,
    ) -> bool: ...

    def clear_by_scope(self, scope: str = "session") -> dict[str, Any]: ...
    def clear(self, include_long_term: bool = False) -> int: ...
    def close(self) -> None: ...


def extract_memory_updates(
    user_text: str,
    segments: Sequence[Mapping[str, Any]] = (),
    prev_segments: Sequence[Mapping[str, Any]] = (),
    *,
    source_turn_id: int | None = None,
) -> dict[str, Any]:
    """Pure-stdlib deterministic rule extractor invoked via memory_store.extract_memory_updates."""
    return {"facts": [], "explosion_scores": [], "source_turn_id": source_turn_id}
```

- `facts` 列表每项固定为 `{"fact_key": ..., "category": ..., "fact_value": ..., "salience": ..., "source_turn_id": ..., "updated_at": ...}`，`explosion_scores` 每项固定为 `{"id": ..., "score": ..., "note": ..., "source_user_text": ..., "created_at": ...}`（与 §3.1 SQL 列名 1:1 一致）。
- `clear(self, include_long_term: bool = False) -> int` 与 `clear_by_scope(self, scope: str = "session") -> dict[str, Any]`：
  - `scope == "session"`（或 `include_long_term=False`，对应 `DELETE /api/chat/history` 缺省 `scope` 或 `?scope=session`）：仅执行 `DELETE FROM dialogue_turns` 并清空内存滑窗 `self._turns`，**保持 `self._turn_seq` 与 `self._clear_generation` 不回退**，**完整保留** `user_profile_facts` 与 `explosion_scores`，返回 `{"ok": True, "scope": "session", "cleared_turns": N, "cleared_facts": 0, "cleared_scores": 0, "turn_count": 0}`；
  - `scope == "all"`（或 `include_long_term=True`，对应 `DELETE /api/chat/history?scope=all`）：在 `with self._lock:` 与同一 SQLite 事务内原子递增 `self._clear_generation += 1`、重置 `self._turn_seq = 0`，清空 `dialogue_turns`、`user_profile_facts` 与 `explosion_scores` 及内存镜像，返回 `"scope": "all"` 及实际清除条数。

### 3.3 纯标准库确定性长期记忆提取、切回日语当轮覆盖与 `<= 350` Tokens 裁剪（`R08`, `R09`, `R12` / `AC07`, `AC08`, `AC11`, `AC16`）

后台守护线程通过 `memory_store.extract_memory_updates(...)` 执行亚毫秒级纯标准库正则提取（先对所有候选值执行 `_SECRET_REDACT_RE` 检测，若疑似包含 `sk-...`、`Bearer ...` 或键值密钥串则直接跳过入库，杜绝用户误粘贴密钥落盘泄露）：

1. **默认语音语言偏好（`category="voice_lang"`, `salience=1.6`）**：
   - 中文切换指令正则：匹配 `(?:请|以后|接下来|从现在起|默认)?(?:直接)?(?:用|说|讲|换成|切到|改成)\s*(?:中文|普通话|汉语|国语)` → `upsert_fact("user:voice_lang", "zh", "voice_lang", salience=1.6)`；
   - 日语切回指令正则（扩充覆盖全量口语变体）：匹配 `(?:请|以后|接下来|从现在起|默认)?(?:用回?|说回?|讲回?|换回?|切回?|换成|改成|恢复)\s*(?:日语|日文)` → `upsert_fact("user:voice_lang", "ja", "voice_lang", salience=1.6)`。
2. **用户称呼提取与句尾语气助词剥离（`category="address_name"`, `salience=1.5`）**：
   - 采用 `称呼我为` 优先于 `称呼我` 且严格对称匹配四类成对引号的交替正则：
     `(?:以后|平时|你可以|直接)?(?:叫我|称呼我为|称呼我)\s*(?:「([^「」\s]{1,14})」|“([^“”\s]{1,14})”|"([^"\s]{1,14})"|'([^'\s]{1,14})'|([^\s，。！？,!?「」“”"'（）()]{1,14}))`
     若命中第 `1..4` 组成对引号分支则直接取引号内原值（防 `"称呼我为「观测者」"` 回溯误截单字 `"为"`）；仅当命中第 `5` 组无引号分支时执行句末语气词剥离 `re.sub(r"(?:吧|呀|啊|哦|喔|啦|呢|嘛|就行|就好|即可|好啦|好了)+$", "", raw_name).strip()`（确保 `"以后叫我红魔观测者吧，..."` 精准提取为 `"红魔观测者"`，`AC08`），并过滤代词/禁词黑名单 `{"", "为", "什么", "谁", "笨蛋", "和真"}` 后写入 `"user:address_name"`。
3. **饮食/娱乐偏好与忌口（`category="preference"`, `salience=1.2`）**：
   - 匹配 `(?:顺便)?(?:记住)?我(?:平时|深夜|晚上|早上|最|超|特别|很)?(喜欢(?:吃|喝|玩|看)?|爱(?:吃|喝|玩|看)|偏好|讨厌|不爱(?:吃|喝)|忌口|不吃)\s*([^，。！？,!?\n]{1,22})` → 以动作极性加核心名词（如 `"pref:深夜爱喝热可可"`）生成稳定槽位键（同类别最多保留 `10` 条，超出时按 `salience * recency` 淘汰最旧低权项），精确覆盖 `AC16`“顺便记住我深夜爱喝热可可”等自然表达。
4. **作息习惯与近期重要事项（`category="schedule" | "milestone"`, `salience=1.1`）**：
   - 作息：匹配 `我(?:每天|一般|平时|通常)([^，。！？,!?\n]{2,22}(?:起床|睡觉|下班|熬夜|休息))`；
   - 事项：匹配 `我?(?:明天|后天|下周|这周|最近)(?:有|要|准备)([^，。！？,!?\n]{2,24})`。
5. **爆裂打分记录（写入 `explosion_scores` 表）**：
   - 当用户本轮提及爆裂/魔法/咏唱/分数，或上轮助手包含 `"excited"` 爆裂施法段时，匹配 `(?:打|给|评|算你|这发|爆裂(?:魔法)?)[^0-9\n]{0,10}(\d{1,3})\s*分`（`0 <= score <= 999`）→ `record_explosion_score(score=int(val), note=snippet[:48], source_user_text=user_text[:120])`（精确覆盖 `AC08`“今天爆裂给你打 98 分”）。
6. **`L1` 动态块组装、当轮语言切回即时覆盖与 `<= 350` Tokens 硬上限裁剪**：
   - **当轮语言切回零滞后覆盖（`AC16` 步骤 3 关键防线）**：`get_long_term_context(token_budget=350, current_user_msg=user_msg)` 在组装前先用上述日语/中文切换正则检查 `current_user_msg`——若当轮检测到用户要求切回日语，**立即屏蔽尚未被后台线程覆写的旧 `voice_lang == "zh"` 画像行**，改为置入最高优指令：`- 【本轮语言切换指令】用户要求立即切回日语配音：本轮每段必须输出 "lang": "ja"，且 "ja" 必须填满 30~95 字非空纯日文口语台词（严禁沿用历史消息中的空串 "ja": ""）！`；同理当轮首次要求说中文时立即注入 `"lang": "zh", "ja": ""` 切换提示。
   - 计算其余每条事实衰减分 `rank_score = salience * (0.95 ** max(0.0, (now - updated_at) / 86400.0))`；固定最高优先级保留当轮语言指令/偏好与 `user:address_name`，随后按 `rank_score` 降序逐条加入偏好/作息/事项与最近 `3` 次爆裂打分，每拟加入一行前预先校验 `estimate_tokens(candidate_block) <= token_budget`（默认 `350`），超限即停止追加。

---

## 四、离线知识编译与 `L2` 纯标准库轻 RAG 设计

### 4.1 `lore_chunks.json` 与 `fewshot_bank.json` 严格 JSON Schema（`R05` / `AC04`）

#### 1. `Megumin_Live2D_Studio/data/knowledge/lore_chunks.json` 结构规范

顶层固定包含 `schema_version`、`golden_window`、`counts`、`alias_map` 与 `chunks`（精确 `83` 条：`16` `entity` + `34` `habit` + `3` `world` + `30` `scene`）：

```json
{
  "schema_version": "1.0",
  "golden_window": "bakuen_1_5_plus_main_9_14_yorimichi",
  "counts": {
    "entity": 16,
    "habit": 34,
    "world": 3,
    "scene": 30,
    "total": 83
  },
  "alias_map": {
    "悠悠": "entity:yunyun",
    "蕓蕓": "entity:yunyun",
    "ゆんゆん": "entity:yunyun",
    "豆之助": "entity:chomusuke",
    "逗之助": "entity:chomusuke",
    "巧姆助": "entity:chomusuke",
    "沃芭克": "entity:wolbach",
    "沃巴克": "entity:wolbach",
    "长袍大姐姐": "entity:wolbach",
    "兜帽大姐姐": "entity:wolbach",
    "拉拉蒂娜": "entity:darkness",
    "达克尼斯": "entity:darkness",
    "银发盗贼团": "entity:chris",
    "克里斯": "entity:chris",
    "惠惠盗贼团": "entity:thief_band"
  },
  "chunks": [
    {
      "id": "entity:wolbach",
      "kind": "entity",
      "title": "05. 沃尔巴克 / 沃芭克（ウォルバク）——爆裂引路恩师兼宿敌的复杂敬爱与送别",
      "aliases": [
        "沃尔巴克",
        "沃芭克",
        "沃巴克",
        "ウォルバク",
        "长袍大姐姐",
        "兜帽大姐姐",
        "教我爆裂魔法的人",
        "教你爆裂魔法的那个人"
      ],
      "keywords": [
        "启蒙",
        "恩师",
        "邪神",
        "五岁",
        "拼图",
        "藏卡装笨",
        "无咏唱爆裂",
        "道谢送别"
      ],
      "priority": 10,
      "token_cost": 168,
      "golden_window_safe": true,
      "recommended_emotions": ["neutral", "sad", "neutral", "proud"],
      "allow_excited": false,
      "canon_summary": "5岁在邪神墓被兜帽大姐姐一发爆裂相救；幼年看一遍解锁全系魔法却藏起冒险者卡片装笨留她多放几次爆裂，私改咏唱提威力获赞天才；正传09识破她装忘背后的温柔，含泪道谢以无咏唱爆裂亲手送别并护下点仔。",
      "anti_ooc_guard": "严禁嘻嘻哈哈轻浮调侃或写成纯粹仇恨反派；语气须沉静庄重带敬意与释然；日语名号必须拼为ウォルバク（无促音ッ）。",
      "forbidden_quotes": [
        "想要消灭吾辈，至少得学会个爆裂魔法吧",
        "消灭吾辈至少得学会爆裂魔法"
      ]
    }
  ]
}
```

#### 2. `Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json` 结构规范

顶层包含 `schema_version`、`count`（精确 `30`）与 `samples`（`FS-01` ~ `FS-30` 严格有序）：

```json
{
  "schema_version": "1.0",
  "count": 30,
  "samples": [
    {
      "id": "FS-15",
      "title": "贫穷管家哲学·芒果煮皮炒籽与塞满折价券的钱包",
      "tags": ["贫穷省钱", "家计管家", "芒果常识", "折价券"],
      "linked_chunks": ["scene:06", "habit:04", "habit:16"],
      "keywords": ["月底", "钱包", "省钱", "理财", "芒果", "折价券", "折扣券", "特卖传单"],
      "segment_count": 3,
      "emotions": ["neutral", "proud", "angry"],
      "has_excited": false,
      "single_emotion": false,
      "token_cost": 238,
      "user_example": "月底钱包又要见底了，感觉钱根本不够花，惠惠平时是怎么省钱理财的呀？",
      "assistant_json": "{\"segments\":[{\"ja\":\"ふむ、家計管理の相談なら私に任せてください。まずは特売のチラシと割引券をこまめに集めて、一銭も無駄にしない心がけが基本です。\",\"zh\":\"嗯，说到家计管理咨询的话就交给我吧。首先勤快收集特卖传单和折扣券，养成一分钱也不浪费的意识是最基本的。\",\"emotion\":\"neutral\"},{\"ja\":\"食材も隅々まで使い切るんですよ！例えば果物なら、実を食べたあと種は炒って香ばしいおやつにして、皮も柔らかく煮込めば立派なおかずになります！\",\"zh\":\"食材也要从头到尾物尽其用哦！比方说水果吧，吃完果肉之后把籽炒脆当喷香小零食，剥下来的皮煮软了也能当一道像样的菜呢！\",\"emotion\":\"proud\"},{\"ja\":\"……ちょっと、今すごく気の毒そうな目をしませんでしたか！？種も皮も普通に食べられますって！ゆんゆんと同じ常識人ぶらないでください！\",\"zh\":\"……喂，你刚才是不是用超级同情的眼神看我了！？籽和皮本来就能正常吃啊！别学芸芸那样摆出一副常识人的样子啊！\",\"emotion\":\"angry\"}]}"
    }
  ]
}
```

### 4.2 `scripts/build_knowledge.py` 确定性解析与编译期校验算法（`R05` / `AC04`）

`build_knowledge.py` 完全对齐只读源文档 `04`（481 行）与 `05`（923 行）的真实 Markdown 行级特征，在编译期完成异体结构归一、超时间窗剧透剥离与防 OOC 守卫补齐：

1. **`04` 四段式确定性切片提取（精确产出 `16 + 34 + 3 + 30 = 83` 条）**：
   - **专名映射表（`04` L12-27 `### 0.1`）**：解析 12 行 Markdown 表格，连同 `04` L477 附录索引键，绑定 16 个规范化实体 ID：
     `01 -> entity:yunyun`、`02 -> entity:komekko`、`03 -> entity:parents`、`04 -> entity:chomusuke`、`05 -> entity:wolbach`、`06 -> entity:chris`、`07 -> entity:iris`、`08 -> entity:cecily`、`09 -> entity:thief_band`、`10 -> entity:kazuma`、`11 -> entity:aqua`、`12 -> entity:darkness`、`13 -> entity:crimson_classmates`、`14 -> entity:vanir`、`15 -> entity:wiz`、`16 -> entity:axel_city`（与 `AC05` 断言键名 100% 一致）。补充高频自然指代别名（如 `银发盗贼团 -> entity:chris`、`惠惠盗贼团 -> entity:thief_band`、`教你爆裂魔法的那个人 / 兜帽大姐姐 -> entity:wolbach`、`豆之助 / 小黑 -> entity:chomusuke`、`拉拉蒂娜 -> entity:darkness`）。
   - **第一章 16 角色/组织（`04` L37-341 `#### 01.` ~ `#### 16.`）**：严格按**行首**正则 `^#### (\d{2})\.\s+` 切分 16 个角色小节（显式忽略 `10` 内部引用块 `> #### 【桌宠核心设计规范】...` 的缩进标题，避免误切成 17 节）；对每节采用通用列表项提取 `^- \*\*([^*]+)\*\*：(.+)$`（兼容 `09` 的 `组织档案与编制`、`10` 的 `原著对和真的称呼演进`、`16` 的 `惠惠与阿克塞尔的情感羁绊` 等异体字段名，并将 `10` 引用块内的桌宠搭档感迁移规范吸收进 `entity:kazuma` 摘要与守卫）；对 **`#### 13.`（L282-290 内嵌 5 行同窗 Markdown 表格）** 专门解析表内 5 组同窗（有够会/阿露、冬冬菇/软呼呼、普钦老师、绿花椰宰/布克罗里、索凯特/切K烙/佩可喵）的全部异译名并入 `entity:crimson_classmates.aliases` 并聚合摘要，精确产出 **`16` 条 `kind="entity"`**。对 `entity:vanir` 与 `entity:wolbach` 自动挂载巴尼尔私房话 `forbidden_quotes`。
   - **第二章 34 癖好 + 3 世界观（`04` L344-417）**：
     - `### 2.1` ~ `### 2.4`：逐表解析跳过表头与分隔行后的 `| **词条** | 细节 | 出处 |` 数据行（`11 + 7 + 9 + 7 = 34` 行，覆盖近 60 个细分癖好点），生成 `habit:01` ~ `habit:34` 共 **`34` 条 `kind="habit"`**；
     - `### 2.5`（L412-417，源文档为 3 条 `- **标题**：正文` 无序列表而非表格）：专门按 `^- \*\*([^*]+)\*\*：(.+)$` 解析生成 `world:01` ~ `world:03` 共 **`3` 条 `kind="world"`**（其中 `world:02` 含巴尼尔旁白说明，编译期剥离旁白干扰并写入 `forbidden_quotes`）。
   - **第三章 30 大高频场景（`04` L420-470）**：解析两张四列表格中匹配 `^\|\s*\*\*(\d{2})\.\s*([^*]+)\*\*` 的 `30` 行，将 `触发语：` 中的引号短语拆入 `aliases`/`keywords`，将 `**禁止**：...` 提取为 `anti_ooc_guard`，将 `**原著灵魂**：...` 提取为 `canon_summary`，从第三列正则提取合法 8 情绪序列写入 `recommended_emotions` 并置 `allow_excited = ("excited" in recommended_emotions)`（仅场景 `05`、`08`、`17`、`22` 为 `true`），生成 `scene:01` ~ `scene:30` 共 **`30` 条 `kind="scene"`**（`scene:05` 同步挂载巴尼尔 `forbidden_quotes`）。
   - **确定性 `anti_ooc_guard` 全量非空合成规则（覆盖无显式 `**禁止**` 标记的 `53` 条切片）**：
     - `scene:01..30` 直接提取源表第四列 `**禁止**：` 子句；
     - `entity:01..16` 按 `ENTITY_GUARD_MAP[entity_id]` 注入专属防 OOC 铁律（例如 `entity:yunyun` 绑定“仅对芸芸展露别扭嘴硬与真挚护短，严禁将傲娇泛化至用户或真恶毒贬低挚友”；`entity:thief_band` 与 `entity:chris` 绑定“严禁混淆惠惠盗贼团与银发盗贼团，称谓用首領/副首領/お頭/頭目、禁頭目大人，吹嘘往事用proud禁excited”；`entity:kazuma` 绑定“严禁吃醋倒贴或剧透后期魔王决战与无限魔力超时间窗剧情，将搭档互损感自然迁移至桌宠日常陪伴”；`entity:wolbach` 与 `entity:vanir` 绑定无促音 `ウォルバク` 及反上帝视角禁引巴尼尔私房话）；
     - `habit:01..34` 按所属小节 `HABIT_SECTION_GUARD_MAP` 合成（`2.1` 饮食护食不浪费、谈美食用 `happy/proud` 禁 `excited`；`2.2` 红魔首席早起自律与贫穷管家精算；`2.3` 输棋耍赖小孩子胜负欲与直球爽片审美；`2.4` 红魔装备审美、近战打架王自豪及身高/平板/小萝莉逆鳞必标 `angry` 防笑脸穿帮）；
     - `world:01..03` 按 `WORLD_GUARD_MAP` 绑定红眼稀缺门控、爆裂浪漫信仰加反上帝视角死线、黄金时间窗防剧透边界，确保全部 `83` 条切片 `bool(chunk["anti_ooc_guard"].strip()) is True`。
   - **编译期超时间窗（正传 16~17 卷终战/魔晶石）剧透子句确定性剥离（`R03`, `R05` / `AC04`）**：
     - `04` 源文档作为全 29 卷考据总表，在正文行 `L49/62/226/228/238/254/286/458` 及表格出处列 `L364/377/402/435` 含有少量诸如 `《正传17》`、`正传 16–17 终战大结局态`、`《正传15–16》`、`魔晶石馈赠`、`一袋魔晶石` 的背景附注；`build_knowledge.py` 明确不将表格出处列拼入 `canon_summary`，且在对全部 `83` 条切片生成 `canon_summary` 时统一通过分句与括号清洗正则 `re.compile(r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石")` 剥离超时间窗子句，确保 `L2` 检索永远不会将终战期无限魔石剧透塞入上下文。
2. **`05` 第二部分 30 组双语 Few-Shot 提取与编译期硬门禁（精确产出 `30` 组）**：
   - 扫描 `## 第二部分：`（L593）之后的 `#### (FS-\d{2})｜(.+)$` 标题块，逐节提取 `- **适配话题标签（RAG）**`、`- **用户输入示例 (User)**` 及紧随的 `json` 代码块单行字符串。
   - **编译期自检断言（任一失败即非零退出拒写脏产物）**：
     - 断言分类计数严格等于 `entity=16, habit=34, world=3, scene=30, total=83` 且 `samples=30`（`FS-01..FS-30` 无跳号）；
     - 逐条校验必填非空字段（含 `anti_ooc_guard` 100% 非空）、`golden_window_safe is True`，且全部 `83` 条切片的内容字段（`canon_summary`、`title`、`aliases`、`keywords`）及 `anti_ooc_guard` 对 `re.compile(r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石")` 正则命中数为 **`0`**；
     - 对全部 `30` 组 `assistant_json` 调用 `llm_client.parse_and_validate_segments(raw, max_segments=6)`，断言零报错、每段 `ja` 通过 `.encode("cp932")` 纯度校验（零简体中文混入），命中 14 项字面量日语禁词（`べ、別に`、`いくぞ`、`だぜ`、`ウォルバック`、`頭目大人`、`お嬢様`、`ですわ`、`あたし`、`わたくし`、`俺`、`お前`、`てめえ`、`Explosion`、`...`）次数为 **`0`**，且通过 2 项上下文敏感正则禁词校验：
       1. 古风动词命令体错接敬体正则 `re.search(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです", ja) is None`（精确拦截平假名ウ段动词连体形错接如 `見るがいいです`、`味わうがいいです`、`覚悟するがいいです`，同时 100% 合法放行 `05:720` `FS-11` 的 `考えた方がいいですね` 及 `T05`/`T07`/`T09` 现代敬体 `名词+がいいです` 如 `天気がいいです`、`都合がいいです`、`仲がいいです`）；
       2. 第一人称 `僕` 禁词正则 `re.search(r"(?<![下公])僕", ja) is None`（精准拦截自称 `僕`，同时放行复合词 `下僕`/`公僕`）。
3. **字节级幂等落盘（`AC04`）**：路径统一基于 `STUDIO_DIR` 锚定；输出 JSON 不写入任何当前时间戳或无序 `set` 迭代结果；统一以 UTF-8、`indent=2`、`ensure_ascii=False` 写入同目录隐藏临时文件后 `os.replace()` 原子替换，保证连续两次运行 SHA-256 100% 一致。

### 4.3 `rag_retriever.py` 检索契约、打分公式、守卫与静默降级（`R06`, `R07` / `AC05`, `AC06`）

#### 1. `RagResult`、`estimate_tokens` 与无锁快照热加载核心接口契约

`Megumin_Live2D_Studio/rag_retriever.py` 对外暴露统一的 `estimate_tokens()`、不可变 `RagResult` 与线程安全 `MeguminRagRetriever`（**所有分支统一返回 `RagResult` 实例，绝不混返裸 `str`**）：

```python
from __future__ import annotations

import math
import os
import re
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
_CJK_RE = re.compile(r"[\u2e80-\u9fff\u3040-\u30ff\u3000-\u303f\uff00-\uffef]")


def _resolve_studio_path(raw_path: str) -> str:
    if os.path.isabs(raw_path):
        return raw_path
    cleaned = raw_path.strip()
    prefix = "Megumin_Live2D_Studio/"
    if cleaned.startswith(prefix):
        cleaned = cleaned[len(prefix):]
    return os.path.join(STUDIO_DIR, cleaned)


def estimate_tokens(text: str) -> int:
    """Unified conservative CJK/kana/fullwidth + ASCII token estimator shared by L0/L1/L2."""
    if not text:
        return 0
    cjk_count = len(_CJK_RE.findall(text))
    other_count = len(text) - cjk_count
    return int(math.ceil(cjk_count * 0.75 + other_count * 0.32))


@dataclass(frozen=True)
class RagResult:
    lore_chunks: list[dict[str, Any]] = field(default_factory=list)
    fewshot_samples: list[dict[str, Any]] = field(default_factory=list)
    guards: list[str] = field(default_factory=list)
    cooldown_active: bool = False
    estimated_tokens: int = 0
    context_block: str = ""

    def format_context_block(self) -> str:
        return self.context_block


@dataclass(frozen=True)
class _RagIndexSnapshot:
    lore_sig: tuple[int, int]
    fewshot_sig: tuple[int, int]
    chunks_by_id: dict[str, dict[str, Any]]
    alias_pairs: tuple[tuple[str, str], ...]
    samples: tuple[dict[str, Any], ...]


class MeguminRagRetriever:
    def __init__(
        self,
        lore_path: str = "data/knowledge/lore_chunks.json",
        fewshot_path: str = "data/knowledge/fewshot_bank.json",
        min_score: float = 2.2,
    ) -> None:
        self.lore_path = _resolve_studio_path(lore_path)
        self.fewshot_path = _resolve_studio_path(fewshot_path)
        self.min_score = float(min_score)
        self._reload_lock = threading.Lock()
        self._snapshot: _RagIndexSnapshot | None = None
        self.available: bool = False
        self._ensure_latest_snapshot()

    def _ensure_latest_snapshot(self) -> _RagIndexSnapshot | None:
        ...

    def retrieve(
        self,
        user_msg: str,
        recent_turns: Sequence[Mapping[str, Any]] = (),
        token_budget: int = 750,
    ) -> RagResult:
        ...
```

- **不可变快照无锁并发读取与 `mtime` 热加载**：`_ensure_latest_snapshot()` 先 `os.stat()` 读取 `(st_mtime_ns, st_size)` 签名，若与 `self._snapshot` 一致则直接无锁返回当前不可变 `_RagIndexSnapshot`；仅当编译产物首次生成或发生热更新时才获取 `self._reload_lock` 构建新快照并执行原子引用替换 `self._snapshot = new_snap`，彻底杜绝多线程并发检索边重算倒排索引边读取的竞态异常。

#### 2. 三阶段检索路由、双实体保底与紧凑预算裁剪

1. **低噪短寒暄与复合应答前置短路（`AC05` 组 C）**：
   - 将 `user_msg.strip()` 按空白与中英标点切分为非空子句列表：`parts = [p.lower() for p in re.split(r"[\s，,。！？!?、~～…]+", user_msg.strip()) if p]`；维护纯寒暄/应答停用词集 `_PURE_ACK_SET = {"嗯", "嗯嗯", "哦", "噢", "好", "好的", "好呀", "行", "哈哈", "哈哈哈", "呵呵", "嘿嘿", "收到", "收到谢谢", "谢谢", "多谢", "ok", "okay", "明白", "知道了"}`。
   - 若 `not parts` 或 `all(p in _PURE_ACK_SET for p in parts)`（同时覆盖单句 `"嗯嗯"`、`"哈哈"` 以及复合短应答 `"嗯嗯，收到谢谢"`），立即返回空 `RagResult()`（`format_context_block() == ""`，`0` token 注入），即使上一轮刚聊过重度原著话题也绝不误触发代词延续。
2. **Stage 1：跨译本实体别名精确归一（支持多实体同现保底）+ 近 `1` 轮代词指代延续（`AC05` 组 A & B）**：
   - 将 `alias_map` 与全部 `entity:*` 的 `aliases` 按字符长度降序匹配当前 `user_msg`：记录所有直接命中的去重实体列表 `direct_entity_ids`（按在句中出现顺序保留，单轮最多保底 `3` 个），赋予每个命中 `entity` 切片基础分 `score += 6.0`（并对 `linked_chunks` 关联该实体的 `FS-*` 样本赋 `score += 2.5`）。
   - **近 `1` 轮衰减延续**：当 `recent_turns` 非空且 `user_msg` 含指代/追问信号词（`她`、`他`、`它`、`那个人`、`那个`、`那孩子`、`那只`、`他们`、`她们`、`后来`、`那时候`、`当时`、`接着`、`继续`、`为什么`、`怎么了`）时，对最近 `1` 轮（`recent_turns[-1]["user"]` 拼合该轮助手各段 `zh`）执行别名扫描，命中的实体以衰减系数 **`decay = 0.45`** 传导至当前轮（`+6.0 * 0.45 = +2.70 > min_score 2.2`），使“上轮问沃尔巴克 → 本轮问‘那她后来怎么样了？’”精准命中 `entity:wolbach`（`AC05` 组 B）。
3. **Stage 2：纯标准库关键词 + 中文字符 2-gram BM25 内存倒排打分**：
   - 构建轻量内存倒排表（83 条 Lore + 30 条 Few-Shot 总驻留内存 `< 350 KB`，首次加载耗时 `< 5 ms`，单次检索 `< 2 ms`）：
     - 特征提取：提取切片 `aliases`（字段权重 `w_a = 3.0`）、`keywords`（字段权重 `w_k = 2.0`）以及对去除虚词后的连续中文字符/假名序列提取滑动 2-gram（如 `"芒果皮籽"` → `{"芒果", "果皮", "皮籽"}`，字段权重 `w_g = 0.8`）。
     - 标准 BM25 单项得分（`k1 = 1.5`, `b = 0.75`）：
       `idf(t) = ln(1.0 + (N - df(t) + 0.5) / (df(t) + 0.5))`
       `bm25(t, d) = idf(t) * (tf(t, d) * (k1 + 1.0)) / (tf(t, d) + k1 * (1.0 - b + b * (dl(d) / avgdl)))`
     - 切片总分 `S(d) = S_stage1(d) + 3.0 * BM25_alias(q, d) + 2.0 * BM25_kw(q, d) + 0.8 * BM25_2gram(q, d) + 0.05 * d.priority`。
   - **零注入硬阈值（宁缺毋滥，`R06` / `AC05`）**：设 Lore 准入阈值 `min_score = 2.2`、Few-Shot 准入阈值 `min_fewshot_score = 2.6`。若所有候选切片最高分 `< min_score`（且无高危关键词守卫触发），立即返回空 `RagResult()`（`0` token 注入）。
4. **Stage 3：红眼冷却门控、反上帝视角后置守卫、`<= 750` Tokens 紧凑裁剪与静默降级（`R07` / `AC06`）**：
   - **近 `2` 轮 `excited` 冷却门控**：检查 `recent_turns[-2:]` 中任意段是否含 `seg.get("emotion") == "excited"`。若为真，置 `cooldown_active = True`：① 对所有 `has_excited == True` 的 `FS-*` 候选执行 `score *= 0.3` 降权；② 若本轮检索命中或用户消息涉及爆裂/兴奋话题，将冷却守卫行置入 `guards`：`【红眼冷却门控】近两轮对话已触发过 excited 红瞳发光，本轮除非用户明确要求当场咏唱施放爆裂魔法，否则严禁输出 "excited"，请改用 "proud" / "happy" / "neutral"。`
   - **`forbidden_quotes` 反上帝视角后置守卫**：凡入选或 Top 命中切片含非空 `forbidden_quotes`（如 `entity:vanir`、`entity:wolbach`、`world:02`、`scene:05`），或 `user_msg` 包含 `"巴尼尔"` / `"面具恶魔"` / `"消灭吾辈"` / `"烟花"` / `"火药"`，强制将对应切片 `anti_ooc_guard` 与 `【反上帝视角死线】惠惠当时绝不在场，严禁亲口引用、复述或顺口认领巴尼尔私下对维兹所言：「消灭吾辈至少得学会爆裂魔法」！`（同时包含 `"严禁"` 与 `"消灭吾辈"` 断言锚点）置入最高优先级 `guards` 槽。
   - **优先级装箱与长篇 `FS-*` 紧凑降级裁剪（硬上限 `token_budget`，默认 `750` tokens）**：
     按以下四级优先级依次校验 `estimate_tokens(candidate_block) <= token_budget` 贪心装箱：
     1. **① 最高优守卫槽**：`guards`（红眼冷却门控 + 反上帝视角死线 + 核心 `anti_ooc_guard`）；
     2. **② 直接命中实体保底 + Top-1 核心 Lore**：先依次装入 `direct_entity_ids[:3]` 对应的 `entity:*` 卡片（从而使“悠悠和豆之助平时怎么相处？”100% 同时召回 `entity:yunyun` 与 `entity:chomusuke`），若最高分切片不在其中（如纯场景/癖好问句命中 `scene:06` 芒果理财），装入该 Top-1 核心 Lore 卡片；
     3. **③ 高分强相关 Top-1 `FS-*` 样本（`score >= 2.6`）**：优先在补充次要 Lore 前装入最匹配的 1 组原著双语示范（若当前轮处于中文语音模式，则仅注入其场景台词要点与附注“保持中文 `lang:"zh", ja:""` 回复”提示）；针对 `FS-22` ~ `FS-30` 等 5 段长样本（完整块约 `458 ~ 723` tokens），若完整注入超出剩余 `token_budget`，自动依次尝试两级紧凑降级——先省去 `User:` 示例行仅保留紧凑 `assistant_json`，若仍超预算则解析 `segments` 截取前 `3` 段（或前 `2` 段）合法子 JSON `{"segments": segs[:3]}` 注入，确保高分长样本不被机械整块丢弃；
     4. **④ 可选互补 Lore 卡片**：若仍有剩余 Token 预算，按得分降序补充 `1` 张不同 `kind` 的互补 Lore 卡片（如已装 `entity` 后补 `scene` 或 `habit`），确保最终 `estimated_tokens = estimate_tokens(context_block) <= token_budget`。
   - **灰度开关与缺失/损坏静默降级**：`cfg.rag_enabled is False` 时 `server.py` 跳过检索（等价于空 `RagResult()` 零注入）；加载 `lore_chunks.json` / `fewshot_bank.json` 时以 `try ... except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError)` 包裹，文件不存在或 JSON 损坏时记录一次脱敏告警、置 `self.available = False` 并统一返回空 `RagResult()`，`/api/chat` 保持 100% 正常可用。

---

## 五、办法 2 中日双语协议与前端三档状态机设计

### 5.1 后端双语 `segments` 归一化、全半角混配括号分级清洗与纠偏契约（`R11`–`R13` / `AC10`, `AC11`）

`Megumin_Live2D_Studio/llm_client.py` **保持既有公开函数名与入参签名 `parse_and_validate_segments(raw_text, max_segments=6, valid_emotions=VALID_EMOTIONS)` 100% 向后兼容**（内部先执行 `strip_think_and_fences(raw_text)` 剥离 `<think>` 与 Markdown 代码围栏，再执行双语感知段落校验），核心参考实现如下（100% Python 标准库）：

```python
from __future__ import annotations

import json
import re
from typing import Any

VALID_EMOTIONS = frozenset(
    {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
)
VALID_LANGS = frozenset({"ja", "zh"})

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.IGNORECASE | re.DOTALL)
_FENCE_MULTILINE_RE = re.compile(
    r"^```[a-zA-Z0-9_-]*[ \t]*\r?\n([\s\S]*?)\r?\n?```$"
)
_FENCE_INLINE_RE = re.compile(
    r"^```(?:[a-zA-Z0-9_-]+)?[ \t]+([\s\S]*?)```$"
)
# Match fullwidth, halfwidth, and mixed full/halfwidth stage-direction brackets
_STAGE_BRACKET_RE = re.compile(
    r"[（(][^）)]*[）)]|\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]"
)
_LEADING_OR_TRAILING_PAREN_RE = re.compile(
    r"^(?:\s*[（(][^）)]*[）)]\s*)+|(?:\s*[（(][^）)]*[）)]\s*)+$"
)
_NON_PAREN_STAGE_TAG_RE = re.compile(r"\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]")
_ZH_TTS_DECOR_RE = re.compile(r"[~〜♪☆♡★♥]|[\U00010000-\U0010ffff]")


def strip_think_and_fences(raw_text: str) -> str:
    """Strip optional <think>...</think> blocks, outer whitespace, and Markdown fences."""
    if not isinstance(raw_text, str):
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    m = _FENCE_MULTILINE_RE.match(cleaned)
    if m:
        cleaned = m.group(1).strip()
    else:
        m_inline = _FENCE_INLINE_RE.match(cleaned)
        if m_inline:
            cleaned = m_inline.group(1).strip()
    return cleaned


def strip_stage_brackets(text: str) -> str:
    """Remove stage-direction brackets (including mixed full/halfwidth pairs) iteratively."""
    if not isinstance(text, str):
        return ""
    prev = text
    for _ in range(3):
        nxt = _STAGE_BRACKET_RE.sub("", prev)
        if nxt == prev:
            break
        prev = nxt
    return re.sub(r"\s+", " ", prev).strip()


def clean_zh_tts_text(text: str) -> str:
    """Clean spoken Chinese line (lang=='zh'): strip all stage brackets, musical notes, and emojis."""
    cleaned = strip_stage_brackets(text)
    cleaned = _ZH_TTS_DECOR_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def clean_zh_subtitle_text(text: str) -> str:
    """Clean display-only Chinese subtitle (lang=='ja'): strip stage tags & outer動作括号, keep mid-sentence glosses."""
    if not isinstance(text, str):
        return ""
    cleaned = _NON_PAREN_STAGE_TAG_RE.sub("", text)
    cleaned = _LEADING_OR_TRAILING_PAREN_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_segment_lang(raw_lang: Any) -> str:
    """Normalize optional segment lang; only case-insensitive 'zh' maps to 'zh', else 'ja'."""
    if isinstance(raw_lang, str) and raw_lang.strip().lower() == "zh":
        return "zh"
    return "ja"


def normalize_emotion(
    raw_emotion: Any, valid_emotions: frozenset[str] = VALID_EMOTIONS
) -> str:
    key = raw_emotion.strip().lower() if isinstance(raw_emotion, str) else ""
    return key if key in valid_emotions else "neutral"


def build_retry_correction_prompt(max_segments: int = 6) -> str:
    """Build bilingual retry prompt enforcing non-empty ja+zh for ja and non-empty zh for zh."""
    limit = max(1, int(max_segments))
    return (
        "你上一次的回复未能通过严格的 JSON 结构校验（缺少有效 segments，或日语段 ja/zh 为空，或中文段 zh 为空）。"
        "请立即修正，并仅输出一个合法的 JSON 对象（不要输出任何 Markdown 代码围栏或额外说明文字），"
        f"顶层键为 segments（包含 1~{limit} 个对象，每项含 ja、zh、8 类情绪之一 emotion 及可选 lang）："
        '当 lang 为 "ja"（或省略）时 ja 与 zh 均须为非空纯台词（严禁只写括号动作，且严禁因上文出现过空 ja 而在日语段输出空 ja）；'
        '当 lang 为 "zh" 时允许 ja 为 ""，但 zh 须为非空纯口语中文台词：'
        '{"segments":[{"ja":"...","zh":"...","emotion":"neutral","lang":"ja"}]}'
    )


def parse_and_validate_segments(
    raw_text: str,
    max_segments: int = 6,
    valid_emotions: frozenset[str] = VALID_EMOTIONS,
) -> tuple[list[dict[str, str]] | None, str]:
    cleaned_json_text = strip_think_and_fences(raw_text)
    if not cleaned_json_text:
        return None, "empty llm content"
    try:
        data = json.loads(cleaned_json_text)
    except json.JSONDecodeError as e:
        return None, f"json decode error: {e.msg}"

    if not isinstance(data, dict):
        return None, "top-level json must be an object"

    raw_segments = data.get("segments")
    if not isinstance(raw_segments, list) or len(raw_segments) == 0:
        return None, "segments must be a non-empty list"

    limit = max(1, int(max_segments))
    candidates = raw_segments[:limit]

    normalized: list[dict[str, str]] = []
    for idx, seg in enumerate(candidates):
        if not isinstance(seg, dict):
            return None, f"segment[{idx}] is not an object"
        lang = normalize_segment_lang(seg.get("lang"))
        raw_ja = seg.get("ja", "" if lang == "zh" else None)
        raw_zh = seg.get("zh")
        if not isinstance(raw_ja, str) or not isinstance(raw_zh, str):
            return None, f"segment[{idx}] missing string ja/zh"

        ja = strip_stage_brackets(raw_ja)
        zh = (
            clean_zh_tts_text(raw_zh)
            if lang == "zh"
            else clean_zh_subtitle_text(raw_zh)
        )

        if lang == "ja":
            if not ja or not zh:
                return None, f"segment[{idx}] empty ja or zh for lang='ja'"
        else:
            if not zh:
                return None, f"segment[{idx}] empty zh for lang='zh'"

        emotion = normalize_emotion(seg.get("emotion"), valid_emotions)
        normalized.append({"ja": ja, "zh": zh, "emotion": emotion, "lang": lang})

    return normalized, ""
```

- **配置布尔解析、相对路径锚定与密钥脱敏加固（`R01`, `R02` / `AC01`, `AC02`）**：
  - `load_runtime_config()` 使用 `_coerce_bool(val, default=True)` 解析 `LLM_RAG_ENABLED`（`"1"/"true"/"yes"/"on"` 为 `True`，`"0"/"false"/"no"/"off"` 为 `False`），并将非 `":memory:"` 的相对 `memory_db_path` 统一锚定至 `STUDIO_DIR`；
  - `_SECRET_REDACT_RE` 在既有 `Bearer\s+...` 与 `sk-...` 基础上扩展键值型匹配 `(?i:\b(?:DEEPSEEK_API_KEY|LLM_API_KEY|api_key)\s*[:=]\s*['"]?)[^\s'",;]+`，统一替换为现网方括号掩码 `"[REDACTED]"`（100% 兼容 `llm_client.py:191` 与 `tests/test_task1_llm.py:200`）。
- **字数约束与不误拒长句平衡（`R11`、`R12`）**：延续 Task 1 已验证的设计哲学——`ja_max_chars_hint: 100` 与 `zh_max_chars_hint: 85` 在 `persona.txt` 系统提示词、内嵌示例与离线 `generate_mock_segments()` 中严格强制（离线单测对 Mock 与示例严格断言 `len(zh) <= 85`），而 `parse_and_validate_segments()` 在运行时**不因在线模型偶发超出数个字而硬拒合法非空台词**，避免无谓触发二次网络重试或误降级为无声 `fallback: true`；同时前端 `_buildTtsPayload` 维持 `max_new_tokens: 520`（约 `41.6s` 合成余量），确保略长中文或日文句子均绝不尾音截断。
- **Mock 分支优先级排序与 Task 1 历史考据/隔离债清理对照（`R13` / `AC11`）**：
  `generate_mock_segments(user_message)` 严格按 **「① 单轮中日混语分支 → ② 中文语音分支 → ③ 既有日语分支」** 顺序匹配：
  1. **最高优单轮混语测试分支**：输入匹配 `"双语混测"` / `"中日混语"` 时，返回段 0 `lang: "ja"`（非空纯日文 + 中文翻译，`proud`）加段 1 `lang: "zh", ja: ""`（纯中文，`happy`），专供离线与 E2E 单轮跨语种流式+预取验证（`AC11`、`AC12`）；
  2. **次高优中文语音分支（置于“陪”/“爆裂”等通用日语分支之前）**：输入匹配 `"说中文"` / `"用中文"` / `"讲中文"` / `"中文聊"` / `"普通话"` 时，优先命中并返回 2 段 `lang: "zh", ja: ""`、`<= 85` 字、无任何括号/颜文字/英文词的洁净中文回复（`proud -> happy`），防止用户说“惠惠，接下来请用中文陪我聊天吧”被旧日语陪伴分支（匹配 `"陪"`）截胡；
  3. **清理 `llm_client.py:598` 禁词 `べ、別に`**：将原句 `"べ、別に本気で怒っているわけじゃありませんけど……もう少し優しく声をかけてくれてもいいんですよ。"` 替换为零禁词原著敬体 `"ふん、本気で怒っているわけじゃありませんけど……普段からもう少し優しく声をかけてくれてもいいんですよ。"`（情绪维持 `["angry", "shy"]`）；
  4. **清理 `llm_client.py:612` 普通问候误标 `excited` 与 `tests/test_task1_llm.py` 四处适配**：将默认问候第 2 段 `"emotion": "excited"` 修正为 `"emotion": "proud"`（日常问候不亮红眼），并同步升级 `tests/test_task1_llm.py` 的 4 处契约：① `L228-230` 补齐 `"lang": "ja"` 四键；② `L310` 断言更新为 `["happy", "proud"]`；③ `L332` `assertEqual(len(examples), 5)` 升级为 `assertGreaterEqual(len(examples), 3)` 双语感知校验；④ `TestStudioServerRoutes` 的 `setUp`/`tearDown` 注入临时 `LLM_ENV_FILE` 与 `LLM_MEMORY_BACKEND="memory"`，确保跑单测零触碰正式 `data/memory.sqlite3`。

### 5.2 前端三档配音语言切换、播音中途切档预取失效重取与空 `ja` 安全回退状态机（`R14`, `R15` / `AC12`, `AC13`）

`DialogueController` 维护 `this._voiceLangMode = 'auto'`（合法枚举 `'auto' | 'ja' | 'zh'`，非法入参回退 `'auto'`），对每段 `seg` 在发起流式合成、后台 WAV 预取与渲染舞台字幕/气泡前统一调用纯函数 `resolveSegmentSpeech(seg, voiceLangMode)`：

| 前端档位 `voiceLangMode` | 段落标记 `seg.lang` | 清洗后 `seg.ja` 状态 | 实际送 TTS `text` | 实际送 TTS `lang` | 触发回退 `fallbackFromEmptyJa` | `#stageSubtitleBar` 与气泡是否显示日文副字幕 |
|---|---|---|---|---|---|---|
| `auto`（默认，跟随惠惠） | `"ja"` | 非空 | `seg.ja` | `"ja"` | `false` | 仅当 `uiState.showJa === true` 时显示 |
| `auto`（默认，跟随惠惠） | `"zh"` | `""` 或非空 | `seg.zh` | `"zh"` | `false` | **隐藏**（不显示空白或冗余日文副字幕） |
| `zh`（强制中文配音） | `"ja"` 或 `"zh"` | 任意（含非空 `ja`） | `seg.zh` | `"zh"` | `false` | **隐藏**（朗读中文时仅展示中文主字幕，气泡亦不渲染 `.chat-seg-ja`） |
| `ja`（强制日语配音） | `"ja"` 或 `"zh"` | **非空** | `seg.ja` | `"ja"` | `false` | 仅当 `uiState.showJa === true` 时显示 |
| `ja`（强制日语配音） | `"zh"`（或空 `ja`） | **`""`（空串）** | **`seg.zh`（非空保护）** | **`"zh"`（非空保护）** | **`true`** | **隐藏**（绝不向 Worker 发空 `text` 触发 HTTP `400`） |

无顶层 DOM 依赖且对无宿主 `AbortController` / `clearTimeout` 环境安全降级的核心路由实现（100% 兼容裸 macOS `jsc` 与 `jsc -m`）：

```javascript
const VALID_VOICE_LANG_MODES = new Set(['auto', 'ja', 'zh']);

function makeAbortController() {
  if (typeof AbortController === 'function') {
    return new AbortController();
  }
  let listeners = [];
  const fallbackSignal = {
    aborted: false,
    addEventListener(type, fn) {
      if (type === 'abort' && typeof fn === 'function') {
        listeners.push(fn);
      }
    },
    removeEventListener(type, fn) {
      if (type === 'abort') {
        listeners = listeners.filter((item) => item !== fn);
      }
    },
  };
  return {
    signal: fallbackSignal,
    abort() {
      if (fallbackSignal.aborted) return;
      fallbackSignal.aborted = true;
      for (const fn of listeners.slice()) {
        fn();
      }
    },
  };
}

function safeSetTimeout(fn, delayMs) {
  if (typeof setTimeout === 'function') {
    return setTimeout(fn, delayMs);
  }
  return null;
}

function safeClearTimeout(timerId) {
  if (timerId !== null && timerId !== undefined && typeof clearTimeout === 'function') {
    clearTimeout(timerId);
  }
}

function normalizeVoiceLangMode(mode) {
  if (typeof mode !== 'string') return 'auto';
  const key = mode.trim().toLowerCase();
  return VALID_VOICE_LANG_MODES.has(key) ? key : 'auto';
}

function normalizeSegmentLang(rawLang) {
  return typeof rawLang === 'string' && rawLang.trim().toLowerCase() === 'zh' ? 'zh' : 'ja';
}

function resolveSegmentSpeech(seg, voiceLangMode = 'auto') {
  const mode = normalizeVoiceLangMode(voiceLangMode);
  const segLang = normalizeSegmentLang(seg && seg.lang);
  const jaText = typeof (seg && seg.ja) === 'string' ? seg.ja.trim() : '';
  const zhText = typeof (seg && seg.zh) === 'string' ? seg.zh.trim() : '';

  if (mode === 'zh') {
    return {
      text: zhText || jaText,
      lang: zhText ? 'zh' : 'ja',
      spokenLang: zhText ? 'zh' : 'ja',
      fallbackFromEmptyJa: false,
      showJaSubtitle: false,
    };
  }

  if (mode === 'ja') {
    if (jaText) {
      return {
        text: jaText,
        lang: 'ja',
        spokenLang: 'ja',
        fallbackFromEmptyJa: false,
        showJaSubtitle: true,
      };
    }
    return {
      text: zhText,
      lang: 'zh',
      spokenLang: 'zh',
      fallbackFromEmptyJa: Boolean(zhText),
      showJaSubtitle: false,
    };
  }

  // mode === 'auto': follow segment lang, with safe non-empty fallback
  if (segLang === 'zh' || !jaText) {
    return {
      text: zhText,
      lang: 'zh',
      spokenLang: 'zh',
      fallbackFromEmptyJa: segLang === 'ja' && !jaText && Boolean(zhText),
      showJaSubtitle: false,
    };
  }

  return {
    text: jaText,
    lang: 'ja',
    spokenLang: 'ja',
    fallbackFromEmptyJa: false,
    showJaSubtitle: true,
  };
}

function buildBilingualTtsPayload(baseOptions, speech) {
  const base = baseOptions && typeof baseOptions === 'object' ? baseOptions : {};
  const streamingInterval = Number(base.streaming_interval);
  const temperature = Number(base.temperature);
  const topP = Number(base.top_p);
  const seed = Number.parseInt(base.seed, 10);
  const customMaxTokens = Number.parseInt(base.max_new_tokens, 10);

  const payload = {
    ...base,
    precision: typeof base.precision === 'string' && base.precision ? base.precision : '8bit',
    streaming_interval: Number.isFinite(streamingInterval) ? streamingInterval : 0.5,
    temperature: Number.isFinite(temperature) ? temperature : 0.7,
    top_p: Number.isFinite(topP) ? topP : 0.85,
    seed: Number.isFinite(seed) ? seed : 42,
    max_new_tokens: 520,
    text: String((speech && speech.text) || ''),
    lang: speech && speech.lang === 'zh' ? 'zh' : 'ja',
  };
  if (Number.isFinite(customMaxTokens) && customMaxTokens >= 80 && customMaxTokens <= 600) {
    payload.max_new_tokens = customMaxTokens;
  }
  return payload;
}
```

- **`DialogueController` 冻结实例接口、字幕快照结构与 `clearHistory(scope)` 竞态防护**：
  - `setVoiceLangMode(mode)` / `getVoiceLangMode()` / `getState()`（返回值增量附带 `voiceLangMode: this._voiceLangMode`）；
  - `_setSubtitle(nextSub)` / `emptySubtitle()` / `getCurrentSubtitle()` / `onSubtitleChange(sub)` 冻结输出 9 键快照 `{ visible, zh, ja, emotion, lang, spokenLang, showJaSubtitle, fallback, isError }`（实例内部以 `this._activeRawSegment` 保存当前播报原始段对象，供 `setVoiceLangMode` 即时重算 `lang`、`spokenLang` 与布尔字段 `showJaSubtitle`）；
  - `hydrateHistory()` 与 `sendMessage()` 在私有属性 `this._history` 中完整保留每段 `{ ja, zh, emotion, lang }` 四键；
  - `fetchMemoryProfile()` 请求 `GET /api/memory/profile`（`cache: 'no-store'`）并触发 `onMemoryProfileChange` 回调；
  - `clearHistory(scope = 'session')`：**无论当前 `this.state` 是否为 `'idle'`，一律无条件递增 `this.turnId += 1`** 并中止在途 `this._turnAbortCtrl` 与 `this._activePrefetch`（彻底阻断页面加载初期未完成的异步 `hydrateHistory()` 晚到回刷已清空的聊天气泡），随后请求 `DELETE /api/chat/history?scope=${encodeURIComponent(scope)}`、置 `this._history = []`，原样透传 `{ ok, scope, cleared_turns, cleared_facts, cleared_scores, turn_count }`。
- **单轮混语无缝预取与播音中途 `setVoiceLangMode` 预取即时失效重取（`AC12`）**：
  - `startPrefetch(idx)` 在第 `idx - 1` 段释放 Worker 单锁的瞬间，为 `segments[idx]` 创建专属子控制器 `prefetchAbortCtrl = makeAbortController()`，在实例属性 `this._activePrefetch` 中记录 `{ idx, seg: segments[idx], speech: resolveSegmentSpeech(segments[idx], this._voiceLangMode), abortCtrl: prefetchAbortCtrl, promise }` 并发起后台 `synthesizeWav`；`sendMessage()` 的段 `i`（`i >= 1`）循环**禁止跨 `await waitForPlaybackEnd(signal)` 持有陈旧局部变量 `nextPrefetch`**，一律动态从 `this._activePrefetch`（`idx === i`）读取当前最新预取句柄，使段 `0` 日语流式播报后段 `1` 中文 WAV 预取可共享同一 `wLipSync` `AudioWorklet` 总线实现 `~0ms` 跨语种口型接续；
  - 当用户在段 `0` 播音中途点击切换配音档位触发 `setVoiceLangMode(nextMode)` 时：① 立即基于 `this._activeRawSegment` 重算当前段 `lang`/`spokenLang`/`showJaSubtitle` 并通过 `_setSubtitle` 刷新舞台副字幕显隐；② 立即检查 `this._activePrefetch`——若 `resolveSegmentSpeech(pref.seg, this._voiceLangMode)` 的 `.lang` 或 `.text` 与已预取的 `pref.speech` 不一致，**当场调用 `pref.abortCtrl.abort()` 作废旧语种预取槽并立即按新档位重写 `this._activePrefetch = startPrefetch(pref.idx)`**；③ 段 `i`（`i >= 1`）正式起播前二次核对 `pref.speech.lang === expectedSpeech.lang && pref.speech.text === expectedSpeech.text`，若失配则即时丢弃旧 Buffer 按新语种合成，确保音画与字幕语种 100% 同步。

### 5.3 防 XSS 渲染、`1440×900` 舞台防遮挡与 23 钩子完整契约（`R10`, `R15` / `AC09`, `AC13`）

- **全链路 `createElement` + `textContent` 铁律与危险 HTML 注入零容忍（`AC13`）**：
  - 前端全量文件严禁新增任何 `innerHTML`、`outerHTML`、`insertAdjacentHTML` 或 `createContextualFragment` 调用；舞台字幕栏 `#stageSubtitleBar`（`#subtitleZh`、`#subtitleJa`、`#subtitleEmotionBadge`、`#subtitleModeTag`）、对话气泡（用户气泡、惠惠多段双语气泡、错误/`fallback` 气泡）以及新增的 `L1` 长期记忆画像面板（用户称呼、偏好条目、最近爆裂打分评语）**100% 使用 `document.createElement` + `node.textContent = ...` 渲染**，确保无论用户输入、上游 `fallback` 还是 `/api/memory/profile` 画像中夹带 `<img src=x onerror="window.__xss=1">` 均被纯文本安全渲染，`window.__xss` 恒为 `undefined`。
  - **统一以 `showJaSubtitle` 控制舞台与气泡副字幕抑制**：舞台 `#subtitleJa` 与气泡 `appendAssistantBubble` 统一以 `const speech = resolveSegmentSpeech(seg, currentVoiceMode); const showJa = speech.showJaSubtitle;` 为唯一真值源——凡 `seg.lang === 'zh'`、`seg.ja === ''` 或处于 `强制中文`（`currentVoiceMode === 'zh'`，即使该段含非空 `seg.ja`）时，`#subtitleJa` 置 `hidden = true` 且 `textContent = ''`（不占空白高度），气泡亦不创建 `.chat-seg-ja` 节点（仅 `showJa === true` 时才创建并受 `#chkShowJa` `.hide-ja` 控制）。
- **`1440×900` 几何零重叠保持**：新增的三档配音切换器（`#voiceLangSeg`）与轻量记忆画像折叠条（`#memoryProfileDetails`）均安放在右侧固定 `460px` 宽的 `.studio-panel`（`#chatModePanel` 内部），**完全不侵占**左侧 `980px` 宽的 `.stage-area` 画布空间；左侧 `#stageSubtitleBar` 维持 `left: 436px; right: 24px; bottom: 48px; max-height: 36vh; overflow-y: auto;`，与 `#telemetryCard`（`right <= 422px`）及 `.hud-bottom-right`（`top >= 860px`）保持 **`0 px²` 重叠**。
- **`window.__MEGUMIN_STUDIO__` 23 钩子精确清单（`19` 既有 + `4` 新增）**：
  - **100% 原样保留的 19 个既有钩子**：`getModelInfo`、`getLastLipSync`、`getMouthParams`、`getAudioState`、`setLipSyncMode`、`setFraming`、`playDemoSample`、`triggerSynthStream`、`triggerSynthFull`、`stopAudio`、`playMotion`、`toggleExpression`、`sendChatMessage`、`interruptDialogue`、`getChatState`（返回值增量附带 `voiceLangMode` 字段，保持既有全部字段兼容）、`getDialogueHistory`、`getCurrentSubtitle`、`setStudioMode`、`applyEmotion`。
  - **新增的 4 个 Task 2 钩子**：
    1. `setVoiceLangMode(mode)`：设置 `'auto' | 'ja' | 'zh'` 配音档位，同步更新右侧三档按钮激活态、当前舞台副字幕显隐与在途预取语种校验，返回归一化后的生效档位字符串；
    2. `getVoiceLangMode()`：返回当前生效的 `'auto' | 'ja' | 'zh'` 字符串；
    3. `getMemoryProfile()`：递增 `uiState.profileReqSeq` 请求 `GET /api/memory/profile`（`cache: 'no-store'`）并同步刷新面板记忆摘要（晚到旧序号响应自动丢弃），返回结构化 Profile 对象 Promise；
    4. `clearDialogueHistory(scope = 'session')`：支持 `'session'` 或 `'all'`，同步置 `uiState.hasLiveChatActivity = true` 并递增 `uiState.profileReqSeq`，调用 `dialogueController.clearHistory(scope)` 中止播报并请求 `DELETE /api/chat/history?scope=...` 清空对应层级状态及 DOM 面板，返回后端响应 JSON Promise。

---

## 六、锁序、并发竞态、静态安全隔离与故障恢复路径

### 6.1 双世代并发门控（`chat_epoch` + `_clear_generation`）、单调序号与无死锁锁序（`R09`, `R10` / `AC08`, `AC09`）

1. **严格单向锁序与上游重 I/O 锁外解耦（零死锁保证）**：
   - 系统仅存在一把外层请求协调锁 `server.chat_lock`（`threading.Lock`）与两把互不嵌套的叶级内部锁：`memory_store._lock`（`threading.RLock`）和 `rag_retriever._reload_lock`（`threading.Lock`，仅在知识库文件 `(st_mtime_ns, st_size)` 变化热重载快照时于 `chat_lock` 之外短暂获取）。
   - **锁序铁律**：任何路径只允许 `server.chat_lock -> memory_store._lock` 单向加锁（或单独获取 `memory_store._lock`），**绝对禁止**在 `memory_store` 内部反向获取 `server.chat_lock`；同时，慢速上游网络调用（`client.chat()`、TTS 代理）与 `rag_retriever.retrieve()` **一律在 `server.chat_lock` 之外执行**。
2. **单次原子提交窗口、提取预占位与三重防脏写门控（`AC08` 组 A–D）**：
   - `StudioHTTPServer` 维护 `self.chat_epoch = 0`（任何新 `/api/chat`、`DELETE ?scope=session`、`DELETE ?scope=all` 均递增）、`self.memory_clear_epoch = 0`（仅 `DELETE ?scope=all` 递增）与受 `threading.Condition` 保护的在途提取计数器 `self._pending_extractions`（暴露 `server.wait_for_extractions(timeout: float = 2.0) -> bool` 供离线测试与服务优雅关停确定性等待，无需 `sleep` 轮询）；`MemoryStore` 内部同步维护 `self._clear_generation = 0`（`clear(scope="all")` 在 `memory_store._lock` 写事务内递增）与跨 `session` 清空不回退的单调 `_turn_seq`。
   - **请求入口阶段**：在 `with chat_lock:` 内记录 `req_epoch = self._bump_chat_epoch()`、`req_clear_epoch = self._get_memory_clear_epoch()` 与 `req_clear_gen = store.get_clear_generation()`。
   - **单次 `with chat_lock:` 原子提交与提取预占位阶段**：上游返回后，进入**单次 `with chat_lock:`** 判定 `should_persist = (not result.fallback) and (not disconnected) and (req_epoch == self._get_chat_epoch()) and (req_clear_epoch == self._get_memory_clear_epoch())`（若 `disconnected` 则立即返回）。若 `should_persist` 为真，先在调用 `_send_json(200, ...)` **之前**对 `self.connection.settimeout(5.0)` 设短写超时并调用 `self._reserve_extraction_slot()`（使 `_pending_extractions += 1` 先于 HTTP `200` 首字节出网可见）：若 `sent_ok = self._send_json(200, ...)` 为真，则在同一 `chat_lock` 临界区内立即完成 `turn_rec = store.append_turn(user_msg, result.segments, max_turns=cfg.max_history_turns)`（取得全局单调 `turn_id = turn_rec["turn_index"]`）并将预留槽位移交守护线程 `_bg_extract`（线程 `finally:` 递减槽位并 `notify_all()`）；若 `not sent_ok`，则在 `finally:` 中立即释放预留槽位且零写库。该单次锁窗口既 100% 保证“仅在 HTTP `200` 写出成功后才落库”，又彻底消除客户端读完响应后立即调 `wait_for_extractions()` 早退或紧邻发下一轮请求自抢占 `chat_epoch` 丢轮次的竞态。
   - **后台提取与存储事务内原子落盘**：`_bg_extract` 通过模块属性 `memory_store.extract_memory_updates(user_msg, result.segments, source_turn_id=turn_id)` 在锁外完成纯正则提取（保留 `unittest.mock.patch.object(memory_store, "extract_memory_updates", ...)` 可测性）；若存在待写事实或爆裂评分，先核验 `req_clear_epoch == self._get_memory_clear_epoch()`，再调用 `store.apply_extracted_updates(updates, expected_clear_gen=req_clear_gen, source_turn_id=turn_id)`——在 `memory_store._lock` 与同一 SQLite 写事务内原子校验 `expected_clear_gen == self._clear_generation` 且仅当 `excluded.source_turn_id >= user_profile_facts.source_turn_id` 时才执行 `UPSERT`。因此无论 `DELETE ?scope=all` 发生在 LLM 请求途中、正则提取途中还是写库前一微秒，抑或两轮后台线程乱序完成，旧世代与旧轮次数据均被 **100% 原子拦截丢弃**。

### 6.2 `server.py` 静态白名单拦截 `/data/*` 与全链路凭据隔离防线（`R02` / `AC02`）

- **静态路由显式白名单隔离（5 类探测变体 100% 返回 HTTP `404`）**：
  - `StudioHandler._handle_get()` **不存在**对 `STUDIO_DIR` 根目录的通配静态文件回退，仅显式大小写敏感匹配：`/`、`/index.html`、`/style.css`、`/js/*`、`/vendor/*`、`/models/*` 及已注册的 `/api/*` 端点。
  - 针对各类攻击与探测路径的确定性拦截链路：
    1. 直接敏感路径：`GET /data/memory.sqlite3`、`-wal`、`-shm`、`/data/knowledge/lore_chunks.json`、`/data/knowledge/fewshot_bank.json`、`/scripts/build_knowledge.py`、`/config/llm_config.json`、`/prompts/persona.txt`、`/.env` → 不匹配任何白名单前缀，直达 `_handle_get` 末尾返回 HTTP `404 {"error": "not found"}`；
    2. URL 编码变体：`GET /%64ata/knowledge/lore_chunks.json` → `urlparse(self.path).path` 为 `/%64ata/knowledge/lore_chunks.json`，不匹配任何白名单前缀，直接返回 HTTP `404`；
    3. 双斜杠前缀变体：`GET //data/memory.sqlite3`、`GET //config/llm_config.json` → `path` 以 `"//"` 开头，不匹配单斜杠白名单前缀，直接返回 HTTP `404`；
    4. macOS APFS 大小写不敏感文件系统变体：`GET /DATA/knowledge/lore_chunks.json`、`GET /Models/../config/llm_config.json` → Python 字符串 `path.startswith(("/js/", "/vendor/", "/models/"))` 严格区分大小写，在触碰 APFS 文件系统前即被路由层直接拦截返回 HTTP `404`；
    5. 借白名单目录相对路径穿越变体：`GET /js/../data/memory.sqlite3` 或 `GET /js/%2e%2e/config/llm_config.json` → 进入 `/js/` 分支后，`resolve_safe_file(os.path.join(STUDIO_DIR, "js"), rel_path)` 先 `unquote` 再计算 `os.path.realpath`，所得真实路径无法通过 `candidate.startswith(js_root_real + os.sep)` 校验，返回 `None` → HTTP `404`。
- **全链路凭据脱敏与子进程环境隔离**：
  1. 所有 `StudioHandler.log_message()`、`/api/chat` 异常 `detail`、SQLite/RAG 降级告警均通过扩展版 `redact_secrets(msg, extra_secret=cfg.api_key)` 擦除 `Bearer ...`、`sk-...` 及键值型 `DEEPSEEK_API_KEY=...` / `LLM_API_KEY=...` / `api_key=...`，统一替换为方括号掩码 `"[REDACTED]"`；
  2. `memory_store.extract_memory_updates()` 对候选称呼与偏好执行密钥模式过滤，拒绝将疑似凭据写入 `L1` 数据库；
  3. `server.py:ensure_qwen_worker()` 拉起 TTS 子进程前从 `env` 副本显式剔除 `DEEPSEEK_API_KEY`、`LLM_API_KEY`、`OPENAI_API_KEY`、`LLM_ENV_FILE`，且 `GET /api/llm/config` 与 `GET /api/memory/profile` 绝不回传任何密钥字段。

### 6.3 异常与恢复路径总表及在线试金石隔离规范

| 故障或边界场景 | 检测机制与系统动作 | 用户可见表现 | 状态保护与自愈恢复路径 | 关联规则 / AC |
|---|---|---|---|---|
| `data/knowledge/*.json` 尚未编译、被误删或 JSON 损坏 | `MeguminRagRetriever` 捕获 `(OSError, json.JSONDecodeError, TypeError, ValueError, KeyError)`，打印一次脱敏警告并返回空 `RagResult()`（`format_context_block() == ""`） | 对话 100% 正常进行（退化为纯 `L0 + L1 + 滑窗` 模式），无报错弹窗 | 运行 `scripts/build_knowledge.py` 生成产物后，检索器通过 `(st_mtime_ns, st_size)` 无锁不可变快照替换自动热加载恢复 | `R05`, `R07` / `AC04`, `AC06` |
| `data/memory.sqlite3` 路径无写权限或数据库文件头损坏 | `SQLiteMemoryStore` 在锁内捕获 `(sqlite3.Error, OSError)`，对半初始化连接执行 `rollback()` + `close()` 后置 `self._conn = None`、`degraded_to_memory = True`，回退基类 `MemoryStore` 多态内存态 | 对话、短期 10 轮记忆与会话内 `L1` 画像全部正常可用；`GET /api/memory/profile` 显示 `degraded: true` | 修复目录权限或按 `doc/task2/runbook.md` 清理损坏文件重启后自动恢复 WAL 持久化 | `R08` / `AC07` |
| 后台记忆提取并发遭遇 `DELETE /api/chat/history?scope=all` 或乱序完成 | `do_DELETE` 在 `chat_lock` 内递增 `chat_epoch`、`memory_clear_epoch` 与存储层 `_clear_generation`；后台线程在写事务内原子校验 `expected_clear_gen` 与单调 `source_turn_id` | 点击“清空全部记忆”后会话与长期画像立即归零，绝无旧偏好幽灵复活或乱序旧称呼覆盖新称呼 | 下一轮新对话使用新世代号与更高单调 `turn_id` 正常恢复记忆积累 | `R09`, `R10` / `AC08`, `AC09` |
| 调用 `DELETE /api/chat/history?scope=invalid` 非法参数 | `do_DELETE` 校验 `scope not in {"", "session", "all"}`，拒绝执行并返回 HTTP `400` `{"ok": false, "error_code": "INVALID_SCOPE", ...}` | API 调用方收到明确 `400` 错误说明 | 现有短期滑窗与 `L1` 长期记忆零误删、零世代抖动 | `R10` / `AC09` |
| 模型输出 `lang: "zh"` 但 `zh` 夹带全半角混配 `（叉腰)`、`[鼓掌]♪`，或整段仅含括号无有效文字 | `clean_zh_tts_text` 剥离混配括号与颜文字音符（`lang=="ja"` 的 `zh` 字幕走 `clean_zh_subtitle_text` 保留句中正常括号说明）；剥离后 `zh == ""` 则触发单次双语纠偏重试 | 有效台词绝不朗读括号动作词或吞掉字幕说明；纯括号坏段自动重试修复，二次仍失败安全降级 `fallback: true` | `fallback: true` 绝不写入 `SQLiteMemoryStore` 亦不触发 `L1` 提取 | `R09`, `R11` / `AC08`, `AC10` |
| 某段为 `lang: "zh", ja: ""`，但用户在前端切至 `强制日语`（`ja`）档位（或播音中途切档） | `resolveSegmentSpeech(seg, 'ja')` 阻断空串请求回退 `{ text: seg.zh, lang: 'zh' }`；中途切档立即 `abort()` 作废失效预取并按新档位重取 | 零 HTTP `400` 报错、零哑巴卡顿、零旧语种预取错放，口型与副字幕显隐严格同步 | 后续含非空 `ja` 的段落立即自动恢复日语配音 | `R14`, `R15` / `AC12`, `AC13` |
| 用户消息、上游回复或 `/api/memory/profile` 画像中混入 `<img onerror=...>` / `<script>` | 前端字幕、聊天气泡与记忆面板全程禁用 `innerHTML` 等危险 API，仅使用 `createElement` + `textContent` | 恶意标签作为纯文本字符原样安全展示，零脚本执行 | DOM 树与全局上下文 100% 免疫 XSS | `R15` / `AC13` |

- **在线人设试金石（`AC14` / `AC15` `T01`~`T10`）执行态隔离门禁**：由于 `DELETE /api/chat/history?scope=session` 按设计保留 `L1` 长期画像，宿主机实跑 `T01`~`T10` 日语试金石前，必须先将测试环境的默认语音偏好重置为日语（或在独立临时 `LLM_MEMORY_DB_PATH` 下运行），防止此前调试残留的 `voice_lang="zh"` 串扰导致 `T01`~`T10` 输出中文空 `ja`；每题均须在 `retried == False and fallback == False`（首次 JSON 合法率 `100%`）下通过，且严格核验 `T03` 全轮 `excited` 精确为 `1` 次、`T10` 为 `1~3` 段通篇单情绪（全 `neutral` 或全 `happy`，每段 `ja` `30~95` 字）。

---

## 七、架构权衡与「已核实代码事实 / 默认设计值 / 估算值」三态区分

### 7.1 核心架构权衡表

| 决策主题 | 选定方案 | 备选方案及放弃理由 | 关联规则 / AC |
|---|---|---|---|
| **动态上下文注入槽位** | 默认 `trailing_system`（`messages[0]` 固定为字节级不变的 `L0` `persona.txt`，非空 `L1+L2` 作为紧邻当前 `user` 前的独立 `system` 消息注入），并保留 `merge_system` 配置开关 | *每轮直接把 `L1+L2` 改写进 `messages[0]` 头部或中部*：每轮话题变化都会破坏 `messages[0]` 前缀字节一致性，导致 `2,350 ~ 2,600` tokens 的 `L0` 与 `20` 条历史滑窗 Prefix Prompt Cache 全部失效，拉高首包延迟与 Token 成本 | `R03`, `R07` / `AC03`, `AC06` |
| **原著知识编译与检索技术栈** | 离线确定性 `scripts/build_knowledge.py` 编译静态 JSON（剥离 16~17 卷剧透并补齐 `anti_ooc_guard`）+ 运行时 100% Python 标准库（不可变快照无锁热加载 + 跨译本别名保底 + 近 1 轮代词衰减 + 中文 2-gram/关键词 BM25 + `< 2.2` 空 `RagResult` 零注入） | *引入 `jieba` + `faiss` / `chromadb` 或在线 Embedding API*：只读 `.venv_qwen` 无 `pip` 且宿主机 `python3` 无第三方包（违反 `R01`）；仅 `83` 条 Lore 与 `30` 组样本规模下，内存 BM25 检索 `< 2ms` 且无远程 Embedding 网络抖动与额外密钥负担 | `R01`, `R05`, `R06` / `AC01`, `AC04`, `AC05` |
| **长期记忆存储与提取机制** | 基类 `MemoryStore` 下沉多态 `L1` 接口 + 标准库 `sqlite3` `SQLiteMemoryStore`（WAL + `busy_timeout=5000` + `RLock` + 异常安全回退）+ 单次 `chat_lock` 原子提交窗口内预留提取槽位并发出 HTTP `200` 后的守护线程纯正则提取 + `_clear_generation` 与单调 `source_turn_id` 事务内防脏写 | *同步二次调用大模型总结记忆或引入 Mem0*：同步二次 LLM 调用会使每轮延迟与 API 费用翻倍，且后台慢速网络总结极易在用户执行 `DELETE ?scope=all` 后发生乱序脏写回 | `R01`, `R08`, `R09`, `R10` / `AC01`, `AC07`, `AC08`, `AC09` |
| **中日双语语音切换协议** | 办法 2：段级可选 `"lang": "ja"` 或 `"zh"`（`lang=="zh"` 允许 `"ja": ""`，切回日语当轮即时屏蔽滞后 `L1` 中文偏好）+ 前端 `auto` / `ja` / `zh` 三档覆盖、播音中途切档预取失效重取与空 `ja` 非空回退，直接复用只读 `worker_qwen.py` | *办法 1（无论何种语言均强制大模型同时生成完整日文与中文）*：纯中文语音聊天时仍强迫生成无用日文，白白增加约 `35% ~ 45%` 输出 Token 与首包等待耗时；*修改 `worker_qwen.py`*：违反只读目录红线且完全无必要 | `R01`, `R11`–`R15` / `AC01`, `AC10`–`AC13`, `AC16` |

### 7.2 「已核实代码事实」、「默认设计值」与「估算值」严格区分表

| 三态分类 | 项目或指标 | 精确值 / 事实描述 | 代码或文档核实依据 |
|---|---|---|---|
| **已核实代码事实** | `server.py` TTS 代理路由与 `worker_qwen.py` 双语参数映射 | Studio 网关路由为 `POST /api/synth/qwen/stream`（`server.py:901-971` → `:18761/synth_stream`）与 `POST /api/synth/qwen`（`server.py:973-1018` → `:18761/synth`），原样转发请求 JSON `body`；只读 `worker_qwen.py:198-209` `_parse_req()` 读取 `req.get("lang")`（缺省 `"zh"`），将 `("ja", "jp", "japanese")` 映射为 `language="Japanese"`、其余（含 `"zh"`）映射为 `language="Chinese"` 传入 `generate_custom_voice(..., speaker="megumin")`，`max_new_tokens` 夹逼区间为 `[80, 600]`（`worker_qwen.py:202`） | 实读 `Megumin_Live2D_Studio/server.py` L901-1018 与只读 `Megumin_Live_Playground/worker_qwen.py` L77-84、L188-209 |
| **已核实代码事实** | 现网 `prompts/persona.txt`、`start.sh` 与 `tests/test_task1_llm.py` 断言债精确位置 | 现网 `prompts/persona.txt`（37 行 / 3,548 字符，去尾换行 3,547 字符，按统一 `estimate_tokens()` 实测为 `2,225` tokens）已写入 `06` 方案 A 的 5 组纯日语示例（L29/31/33/35/37），尚未含 `"lang"` 双语规则；`start.sh:35` 不切换调用方 `cwd`；`tests/test_task1_llm.py:332` 硬编码为 `self.assertEqual(len(examples), 5)`；`llm_client.py:598` 含禁词 `べ、別に…`，`llm_client.py:612` 默认问候第 2 段标为 `"excited"`（对应 `test_task1_llm.py:304-310`） | 实读 `Megumin_Live2D_Studio/prompts/persona.txt` L1-37、`start.sh` L1-40、`llm_client.py` L533-614、`tests/test_task1_llm.py` L228-233 & L303-338 |
| **已核实代码事实** | `server.py` 静态白名单、`MemoryStore` 4 方法签名、前端 19 钩子与裸 `jsc` 环境特征 | `server.py:583-691` 仅大小写敏感白名单开放 `/`、`/index.html`、`/style.css`、`/js/*`、`/vendor/*`、`/models/*`，其余路径落入 L690 `404`；`memory_store.py:15-107` 暴露 `append_turn`、`get_context_messages`、`get_history`、`clear` 与 `__len__`（L39-46 现仅拷贝 `ja/zh/emotion` 三键）；`index.html:1583-1606` 已暴露 `12 + 7 = 19` 个 `window.__MEGUMIN_STUDIO__` 方法；`js/dialogue-controller.js`（787 行）零顶层 DOM 依赖，但裸 macOS `jsc` 全局无 `AbortController` 与 `clearTimeout` | 实读 `server.py`、`memory_store.py`、`js/dialogue-controller.js`、`index.html` 及实测 macOS `jsc -m` 全局符号 |
| **已核实代码事实** | 只读 `04` 与 `05` 源文档真实章节、16~17 卷附注与 `FS-11` 句式特征 | `04`（481 行）：`### 0.1` 12 行专名表；第一章 `#### 01.`~`#### 16.` 共 `16` 节（`10` 内含缩进引用 `> #### `，`13` 内嵌 5 行同窗表，正文行 `L49/62/226/228/238/254/286/458` 及出处列 `L364/377/402/435` 含少量正传 16~17 卷背景附注）；第二章 `2.1`~`2.4` 共 `11+7+9+7 = 34` 行癖好表、`2.5` 为 `3` 条世界观无序列表；第三章两张表共 `30` 行场景（合计 `83` 条）。`05`（923 行）：第二部分 L593-923 共 `FS-01..FS-30` `30` 个小节（其中 `05:720` `FS-11` 含合法现代日语建议句 `考えた方がいいですね`，`FS-22..FS-30` 单样本约 `458 ~ 723` tokens） | 只读脚本逐行扫描 `doc/megumin_persona/04*.md` 与 `05*.md` 核实 |
| **已核实代码事实** | Apple Silicon M4 Pro 本机 Qwen3-TTS `8bit` 实测性能基线 | 加载耗时 `1.42s`，常驻内存 `~3.0–3.17 GB`，`0.32s` 流式服务端 `TTFA 0.138s`、`RTF 0.418x`，整句 WAV `RTF 0.456x`，`wLipSync` 口型 `PARAM_MOUTH_OPEN_Y` 动态覆盖 `0..0.9842`，`1440×900` 多行字幕与 HUD 重叠面积 `0 px²` | `doc/project-config.md` 与最新交接 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md) |
| **默认设计值** | 新增配置键与环境变量默认值 | `rag_enabled = true`（`LLM_RAG_ENABLED`）、`rag_inject_mode = "trailing_system"`（`LLM_RAG_INJECT_MODE`）、`rag_token_budget = 750`（`LLM_RAG_TOKEN_BUDGET`）、`memory_backend = "sqlite"`（`LLM_MEMORY_BACKEND`）、`memory_db_path = "data/memory.sqlite3"`（`LLM_MEMORY_DB_PATH`，相对路径统一锚定 `STUDIO_DIR`）、`zh_max_chars_hint = 85`（`LLM_ZH_MAX_CHARS_HINT`） | 对齐 [spec.md](spec.md) `R01`、`R02`、`R07`、`R08`、`R12` 与 `06` §3.2–3.6 |
| **默认设计值** | 检索阈值、衰减系数、SQLite 超时与前端默认档位 | RAG `min_score = 2.2`、`min_fewshot_score = 2.6`、Stage 1 直接实体保底最多 `3` 个、近 1 轮代词延续衰减 `decay = 0.45`、近 2 轮 `excited` 样本降权系数 `0.3`；`L1` 预算硬上限 `350` tokens、时间衰减 `0.95 ** age_days`；SQLite `busy_timeout = 5000ms`；`DELETE /api/chat/history` 缺省 `scope = "session"`；前端 `voiceLangMode = "auto"`、TTS `max_new_tokens = 520` | 兼顾零误召回、双实体同现召回、无锁死并发持久化与 Task 1 100% 向后兼容 |
| **估算值** | 分层上下文 Token 占用与检索/提取本机耗时预算 | `L0` 在现网 `2,225` tokens 基线上增量补充双语规则与示例后约 `2,350 ~ 2,600` tokens（命中 Prefix Cache 后增量延迟几乎无感）；单次请求总输入约 `2,600 ~ 4,500` tokens（硬上限 `<= 5,000` tokens）；本机 `MeguminRagRetriever.retrieve()` 估算 `< 2ms`；后台守护线程正则提取 + SQLite WAL 单次提交估算 `< 3ms` | 按统一 `math.ceil(CJK*0.75 + other*0.32)` 估算；将在 `T2-05` 离线基准测试与 `T2-06` 宿主机在线联调中实测记录 |
| **估算值** | `deepseek-chat` 中文语音模式（`lang:"zh", ja:""`）端到端响应提速与 Qwen3-TTS 中文 `RTF` | 省去 `ja` 字段输出预计可减少单轮约 `35% ~ 45%` 生成 Token，在线 LLM 往返耗时估算 `~0.8–2.6s`；Apple MLX `8bit` Qwen3-TTS 中文语音流式 `TTFA` 估算 `~0.14–0.30s`、`RTF` 估算 `~0.40–0.50x` | 待实施后在 `T2-06`（`AC14`、`AC15`、`AC16`）宿主机真实密钥与 Metal GPU 环境下实测回填 |
