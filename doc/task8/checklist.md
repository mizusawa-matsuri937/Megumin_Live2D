# Task 8：惠惠桌宠智能长期记忆系统升级（四层分层记忆、睡眠期深度整合、按需情景召回与可撤销记忆管理） 验收记录

验收输入与预期见 [spec.md](spec.md)，技术设计见 [design.md](design.md)，执行阶段见 [tasks.md](tasks.md)，备份/隔离热重载/三模型与 L2 在线冒烟/生产恢复/四级回滚见 [runbook.md](runbook.md)。本清单与 `spec.md` `AC00..AC14` 严格 1:1 同序且 `Rule` 映射逐字一致。证据分层：**L0** 方案与只读边界门禁（`AC00`）、**L1** 备份/标准库 AST 白名单/伴生库边界与静态安全契约校验（`AC01`、`AC11`、`AC12`）、**L2** 双 Python 进程内假套接字/本地 HTTPS 捕获桩与裸 `jsc -m` 单测（`AC02`–`AC11`）、**L3** 宿主机隔离库真实三模型（`deepseek` / `gemini_flash` / `gemini_hydrogen`）+ 真实 `gemini-4-hydrogen` L2 整理 + Apple MLX `8bit` + Chrome `1440×900` 全链路在线验收（`AC13`）、**L4** 生产恢复正式库零污染核验、四级回滚演练与门禁归档收口（`AC14`）。当前为**实施验收完成态（`2026-12-14`）**：`AC00..AC14`（`15/15`）已全部实测通过并勾选。

- [x] AC00 · 五文件方案、双隐藏锁耦合、工作区三模型改动保留与 Studio 规划期只读门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) `T8-00` 门禁（下方命令直接从 `doc/task8/tasks.md` 提取同一 `T8_00_GATE` 脚本运行，杜绝副本漂移）：校验 `doc/task8/{spec,design,tasks,checklist,runbook}.md` 五份文档存在且无模板双花括号、占位符、类密钥字面量或断链；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`.venv_qwen` `3.12.14` 与 `/Users/aqua_night/.local/bin/python3` `3.14.6`）`-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`json.loads`、内存 SQLite DDL 执行与 Mermaid 语法校验；`spec.md` 精确按序含 `目标`、`范围`、`规则`、`AC测试`、`假设` 五个 H2 且 `R01..R16 <-> AC00..AC14` 双向零孤儿；`tasks.md` `T8-00..T8-08` 覆盖锁定与生命周期一致；`checklist.md` 与 `spec.md` `AC00..AC14` 1:1 同序且规划期全部 `15` 项均保持 `- [ ]` 未勾选；`70` 处只读历史/核心文件锚点、`18` 条历史交接索引行、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、工作区既有 `8` 项未提交三模型改动（`326` 个 Studio 受控文件摘要零漂移）、`js/*.js` 精确 `8` 个模块以及 `git rev-list --count 5e1adae43c270662e792d1510ddeccd814c0a2db..HEAD == 0`；并同步复跑历史 `doc/task7/tasks.md` `T7-00`、`doc/task6/tasks.md` `T6-00` 与 `doc/task4/tasks.md` `T4-00` 只读门禁确认退出码均为 `0`。
  - **执行环境与前置条件**：宿主机或沙盒 `zsh`，`Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）、`/Users/aqua_night/.local/bin/python3`（`3.14.6`）、macOS `jsc`、`git`（只读子命令）；全程只读，不启动服务，不读 `.env`，不写正式 `data/memory.sqlite3`。
  - **预期输出**：末行打印 `T8_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=15 stages=9 readonly_anchors=70 handoff_rows=18 phase=planning models=14 studio_changed=0 unchecked_acs=15 backups=0 git_new_commits=0 blocks={...}`，退出码 `0`（`T8-01` 创建 `task8_baseline/` 后自动切换 `phase=implementation` 并校验 `5` 项 `0o444` 备份与 `pre_task8.bak`）。
  - **实测日期与结果**：`2026-12-14` 通过（L0）：规划期干跑与实施收口期实跑下方 `T8_00_GATE` 及历史 `T7-00` / `T6-00` / `T4-00` 只读门禁均退出码 `0`（实施收口实测：`phase=implementation`、`readonly_anchors=70`、`handoff_rows=18`、`models=14`、`unchecked_acs=0`、`backups=5`、`git_new_commits=0`，完整终端输出见文末「门禁实测与收口复核记录」）。
  - **证据路径**：`doc/task8/{spec,design,tasks,checklist,runbook}.md`、`doc/handoffs/2026-12-14-task8-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task8/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T8_00_GATE'\n([\s\S]*?)\nT8_00_GATE\n", txt)
assert m, "T8-00 gate script not found in doc/task8/tasks.md"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root))
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · `task8_baseline/` `5` 项只读备份、`pre_task8` 数据库热备、双隐藏锁兼容与静态安全契约
  - **映射规则**：R01, R02
  - **验证方式**：按 [runbook.md](runbook.md) §1.3 校验 `task8_baseline/manifest.sha256.json`（精确 `5` 份 `.bak` `0o444` + SHA-256，零 `.py` 后缀备份文件）与 `memory.sqlite3.pre_task8.bak`（`0o444` + `PRAGMA integrity_check == 'ok'`）；双 Python 运行 `test_task4`/`test_task5` 同款硬编码 AST 本地导入白名单扫描（验证 `importlib.import_module("memory_consolidator")` 零违规且零第三方包导入）；`8/8` 裸 `jsc -m`、全文（含注释）零危险 HTML 写入或动态求值禁用词、`index.html` `$('...')` 静态 ID 100% 闭合；校验 `memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json` 与全部 `13` 份既有测试 SHA-256 零改动；校验正式 `data/memory.sqlite3` 严格维持精确 `4` 表，且 `/data/memory_ltm.sqlite3`、`/data/backups/task8_baseline/*`、`/.env*` 静态请求一律返回 HTTP `404`。
  - **执行环境与前置条件**：`T8-01` 完成；离线双 Python + `jsc`，不写正式库。
  - **预期输出**：`T8_AC01_BOUNDARIES_OK` 两行（`3.12.14` 与 `3.14.6`）、`8` 个 ESM 模块 `jsc -m` 退出码 `0`、`test_ac01_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L1）：`TASK8_BASELINE_BACKUP_OK 5 b7b49af2172970c0...`（精确 `5` 份 `.bak` + `manifest.sha256.json` 均 `0o444`，零 `.py` 备份）、`TASK8_SQLITE_SNAPSHOT_OK bytes=184320 mode=0o444 sha256=2e2922b0... logical_sha256=809074800517cb2f`（`PRAGMA integrity_check == ok`）；双 Python（`3.12.14` 与 `3.14.6`）`-W error::SyntaxWarning` `py_compile` 与严格 AST 白名单（`20` 个 `.py`，`importlib.import_module("memory_consolidator")` 零违规）、`8/8` 裸 `jsc -m`（`ALL_8_JSC_OK`）、`0` 危险 HTML/动态执行禁用词、`238` 静态 ID 闭合全部 `213` 处 `$()`、核心受锁文件与 `13/13` 旧测试 SHA-256 零改动、正式库精确 `4` 表及敏感路径 `404` 均通过，`test_ac01_*`（`3/3`）双运行时全绿。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task8_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task8.bak`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac01_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" - <<'PY'
import ast, contextlib, pathlib, py_compile, sqlite3, sys

studio = pathlib.Path("Megumin_Live2D_Studio")
strict_local = {
    "Megumin_Live2D_Studio", "server", "llm_client", "memory_store", "rag_retriever", "build_knowledge"
} | {p.stem for p in (studio / "tests").glob("*.py")}
bad = []
for p in sorted(studio.rglob("*.py")):
    if "__pycache__" in p.parts:
        continue
    py_compile.compile(str(p), doraise=True)
    for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
            [node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else []
        )
        for n in names:
            top = n.split(".")[0]
            if top not in sys.stdlib_module_names and top not in strict_local:
                bad.append((str(p), n))
assert not bad, f"AST whitelist violation: {bad}"
assert len(list((studio / "js").glob("*.js"))) == 8
with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c:
    tbls = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
assert tbls == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, tbls
print("T8_AC01_BOUNDARIES_OK", sys.version.split()[0])
PY
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac01 -v
```

- [x] AC02 · 主对话 `+0ms` TTFT 零阻塞、`25` 轮短期原话滑窗、静态前缀缓存保持（`trailing_system` / `user_prefix`）与三模型实时共享记忆
  - **映射规则**：R03
  - **验证方式**：`test_ac02_*` 在受控慢速/超时 L2 桩运行期间请求 `POST /api/chat` 与 `POST /api/chat/stream`：（1）断言生产配置 `cfg.max_history_turns == 25` 且连续发送 `28` 轮对话后精确保留最近 `25` 轮（`50` 条 `user`/`assistant` 原话消息），同步对话路径 L1/L2 网络请求数严格为 `0`、本地长期记忆上下文拼装耗时 `< 2ms`、L2 `503`/超时静默降级不阻塞首段 `segment` 下发；（2）分别以 `deepseek`、`gemini_flash`、`gemini_hydrogen` 抓包校验 `messages[0]` 字节级等于 `persona.txt`、`deepseek` 走 `trailing_system`、`gemini_flash`/`gemini_hydrogen` 走单 `system` + `user_prefix`（不把 `dynamic_context` 落盘进 `dialogue_turns`），且跨模型热切后历史沉淀记忆实时共享召回。
  - **执行环境与前置条件**：`T8-03`、`T8-05` 完成；离线双 Python + 临时目录隔离 SQLite。
  - **预期输出**：`25` 轮（`50` 条消息）短期滑窗生效、同步对话 L1/L2 阻塞调用 `0` 次、本地拼装 `< 2ms`、三模型前缀缓存与跨模型召回 100% 符合契约；`test_ac02_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac02_*`（`2/2`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证 `28 -> 25` 轮（`50` 条消息）滑窗、慢速/`503` L2 期间同步路径 `0` 次 L1/L2 调用与 `< 2ms` 本地快照拼装、`messages[0] == persona.txt` 静态前缀（`deepseek` `trailing_system`、`gemini_flash`/`gemini_hydrogen` `user_prefix`、`dynamic_context` 零落盘）及三模型实时共享记忆。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac02_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac02 -v
done
```

- [x] AC03 · 全链路多模式敏感凭据与密钥红线拦截脱敏（零入库/快照/API/日志、不写 `os.environ`）
  - **映射规则**：R04
  - **验证方式**：`test_ac03_*` 向 L0 提取、`memory_turn_archive` 归档、手动录入 `POST /api/memory/item`（命中密钥直接返回 HTTP `400 SECRET_REJECTED` 拒绝入库）、可选 L1 微提、L2 JSON Diff、`memory_snapshots` 快照及 `GET /api/memory/profile` 注入合成的 OpenAI/DeepSeek 前缀串、Google API 前缀串、`Bearer` 令牌、五大 `*_API_KEY` 键值赋值与高熵凭据样本，并审计 `.env` 动态读取前后的 `os.environ` 快照与普通非密钥对话防误杀表现。
  - **执行环境与前置条件**：`T8-02` 完成；离线双 Python + 临时目录隔离 SQLite（绝不读取真实 `.env`）。
  - **预期输出**：伴生库 `7` 表、主库 `user_profile_facts`、快照、API 响应与日志中明文凭据残留数为 `0`，正常对话零误杀，`os.environ` 零新增密钥变量；`test_ac03_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac03_*`（`1/1`）双 Python（`3.12.14` 与 `3.14.6`）全绿——动态合成 `sk-*`/`AIza*`/`Bearer`/GitHub/PEM/6 类 `*_API_KEY`/高熵凭据在 `POST /api/memory/item` 直接返回 `400 SECRET_REJECTED`，全链路 L0/归档/L1/L2/真实 `memory_snapshots`/API/日志明文残留 `0`，正常对话零误杀且 `os.environ` 零新增键。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac03_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac03 -v
done
```

- [x] AC04 · L0 即时确定性规则保留与 `L0 + L2` 默认极简架构及可选 `L1`（`gemini-3.6-flash` `minimal`）热配置开关
  - **映射规则**：R05
  - **验证方式**：`test_ac04_*` 检验：（1）用户改称呼、中日语音语种切换（含否定/疑问/第三人称防误触样本，以及当轮切回日语时复用 `detect_voice_lang_intent` 立即压制已持久化中文偏好并注入 `'"lang": "ja"'`）、偏好/日程/里程碑与爆裂打分全部未被 `suppressed_l0_facts_json` 抑制的 L0 槽位在 `0ms`/`$0` 下即时提取并同步至核心画像视图与当轮提示词块（100% 兼容 `test_task2_memory_server.py:414-426`）；（2）默认 `enable_l1_micro_extract: false` 下连续普通对话（未达 L2 `N=30` 阈值）后台外部 LLM 调用数为 `0`；（3）热修改 `llm_config.json` `enable_l1_micro_extract: true` 免重启激活后台异步 `gemini-3.6-flash`（`reasoning_effort="minimal"`）微提，且在缺失 Gemini 密钥或桩报错时静默跳过。
  - **执行环境与前置条件**：`T8-02`、`T8-04` 完成；离线双 Python + 本地桩。
  - **预期输出**：L0 即时槽位零误触生效、默认 `L0 + L2` 零日常微提请求、开启 `L1` 热切换与缺密钥静默降级符合契约；`test_ac04_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac04_*`（`2/2`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证 1–3 轮 L0 即时桥接、否定/疑问/第三人称防误触与日语切回压制、默认 `enable_l1_micro_extract: false` 下日常 `0` 次微提调用，以及热切 `true` 激活 `gemini-3.6-flash`（`minimal`）并在缺密钥/`503` 下静默跳过。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac04_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac04 -v
done
```

- [x] AC05 · 伴生 `memory_ltm.sqlite3` 四层 `7` 表 WAL 结构、`25` 轮短期滑窗、`Core Profile <= 450 tokens` 硬预算与 `memory_turn_archive` 无损增量游标
  - **映射规则**：R06
  - **验证方式**：`test_ac05_*` 验证：（1）`resolve_ltm_db_path` 幂等派生伴生 WAL 库并创建精确 `7` 张表与索引，原主库保持精确 `4` 表且生产配置短期活跃滑窗生效为 `25` 轮（`memory_store.py` 与 `llm_client.py` `0` 字节改动）；（2）向 `memory_core_profile` 注入超 `900 tokens` 候选画像后，产出的常驻块整行装箱 `estimate_tokens` 严格 `<= 450`（同时 `GET /api/memory/profile` 顶层旧键 `l1_token_estimate` 原样保持 `<= 350` 兼容 `test_task2:407`）且优先保留 `pinned=1` 与高置信度条目；（3）连续写入 `32` 轮对话滚出主库 `25` 轮活跃窗口并执行 `clear_by_scope("session")`，验证 `memory_turn_archive` 与 `last_consolidated_turn_id` 100% 保序零丢轮。
  - **执行环境与前置条件**：`T8-01`–`T8-03` 完成；离线双 Python + 临时目录隔离 SQLite。
  - **预期输出**：伴生 `7` 表/主库 `4` 表严格隔离、`25` 轮滑窗生效、常驻画像 `<= 450 tokens`、跨滑窗与 `scope=session` 待整理轮次 `0` 丢失；`test_ac05_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac05_*`（`3/3`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证伴生 `7` 表 WAL 与主库 `4` 表严格隔离、不可写降级内存库、超 `900 tok` 候选画像整行装箱 `<= 450 tok`（且旧顶层 `l1_token_estimate <= 350`）、`32` 轮滚出 `25` 轮滑窗及 `scope=session` 下 `memory_turn_archive` 零丢轮，以及飞行期并发 `scope=all` 阻断过期归档写回。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac05_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac05 -v
done
```

- [x] AC06 · `Open Loops`（`<= 200 tok`）三路浮现、纯标准库 CJK 2-Gram BM25 Top `5`（`<= 550 tok`）按需情景召回与 `<= 1,200 tok` 丰满陪伴档整行装箱
  - **映射规则**：R06, R07
  - **验证方式**：`test_ac06_*` 预置多状态/多到期日 `memory_open_loops` 与 `20` 条跨日期/重要度/置顶中日双语 `memory_episodic`（并专项测试仅 `n_docs=1..3` 条小样本冷启动时 `effective_n = max(n_docs, 12)` 虚拟底数 + `kw_exact_hits` 子串/2-gram 双路匹配对「上次说的那个考试」短查询的稳定召回，以及注入 `+08:00` 本地时区 `local_today()` 跨零点 `00:30` 日期换算与整行贪心装箱零字符截断）：断言仅 `status="open"` 且满足 `[today-1d, today+3d]` 到期窗口、`pinned=1` 或查询词元命中的约定浮现（`<= 200 tokens`），强相关话题精准召回 Top `5` 共同回忆（`<= 550 tokens`，单轮动态长期记忆总预算严格 `<= 1,200 tokens`），泛寒暄（「早安」）低于噪声阈值返回 `0` 条情景卡片，且所有注入条目附带准确相对时间标签。
  - **执行环境与前置条件**：`T8-03` 完成；离线双 Python。
  - **预期输出**：到期窗口/置顶/词元三路过滤准确、BM25 按需 Top `5`（`<= 550 tok`）召回且泛寒暄 `0` 误召回、总动态预算 `<= 1,200 tok`、相对时间标签准确；`test_ac06_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac06_*`（`2/2`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证 `Open Loops` 三路浮现（`+08:00` `00:30` `local_today()`、`<= 200 tok`）、`n_docs=1` 冷启动平滑（`effective_n=12` 精准命中「上次说的那个考试」）、1 轮代词续接（`0.45`）与换话题阻断、`25` 卡片库精准召回 Top `5`（`<= 550 tok`、总预算 `<= 1,200 tok` 整行装箱）、泛寒暄「早安」`0` 条情景误召回与相对时间标签准确。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac06_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac06 -v
done
```

- [x] AC07 · L2 `gemini-4-hydrogen`（`reasoning_effort="medium"`, `max_tokens=8192`）调用契约、`service_tier="flex" -> standard` 单次自动降级与静默兜底
  - **映射规则**：R08
  - **验证方式**：`test_ac07_*` 通过本地捕获桩模拟 Gemini OpenAI 兼容端点：（1）校验首请求固定 `model="gemini-4-hydrogen"`、`reasoning_effort="medium"`、省略 `temperature`、`max_tokens=8192`、`response_format={"type": "json_object"}`、`service_tier="flex"`，且响应解析前置调用 `strip_think_and_fences()` 兼容思考标签或 Markdown 代码围栏；（2）模拟 `flex` 返回 HTTP `400/403/408/422/429/503`、超时、或 HTTP `200` 但外层 JSON 信封畸形/空 `choices`/`finish_reason=="length"`，断言均自动执行**恰好 1 次**降级（省略 `service_tier` 回落 `"standard"`）重试并成功落库；（3）模拟双失败或仅配置 `DEEPSEEK_API_KEY` 而未配置 `GEMINI_API_KEY`，断言错误串经 `redact_secrets(..., extra_secret=api_key)` 脱敏后静默降级、`last_consolidated_turn_id` 不推进且主服务零异常。
  - **执行环境与前置条件**：`T8-04` 完成；离线双 Python + 本地回环桩。
  - **预期输出**：请求载荷精确符合 Gemini 4 Hydrogen 规范、`flex -> standard` 单次降级与无密钥/双失败静默保护全部通过；`test_ac07_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2 + L3 实机双证）：`test_ac07_*`（`1/1`）双 Python（`3.12.14` 与 `3.14.6`）全绿，全面覆盖载荷规范、`<think>`/围栏剥离、HTTP `400/403/404/408/422/429/503`/超时/`200` 畸形或 `finish_reason=="length"` 单次降级省略 `service_tier`、双失败与缺 `GEMINI_API_KEY` 脱敏静默降级；另于 L3 实机同步验证了 Run 1 `flex -> standard` 自动回退（`37.18s`）与 Run 2 直连 `flex`（`10.14s`）。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac07_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac07 -v
done
```

- [x] AC08 · 三类低频增量触发（`N=30` 轮 / `30 min` 空闲防抖 / 手动 API）、`_consolidation_lock` 非阻塞单飞与 `memory_epoch` CAS 防重入围栏
  - **映射规则**：R09, R12
  - **验证方式**：`test_ac08_*` 验证：（1）累计 `30` 轮未整理归档、空闲 `1800s`（`30 min`）防抖计时器到期（`timer.daemon == True` 且 `server_close()` 确定性调用 `consolidator.close()` 取消定时器零线程泄漏）与 `POST /api/memory/consolidate`（入口前置 `wait_for_extractions(1.0)` 消除刚发完聊天立即点整理的竞态）三类触发器均仅投喂 `(last_consolidated_turn_id, target_turn_id]` 增量轮次（单批上限 `30` 轮）且提交后游标精确推进至本批 `target_turn_id`（不误吞飞行期新入队的第 `31+` 轮），`_pending_extractions` 仅包裹 `< 2ms` 本地 L0 + `archive_turn()` 快路径；（2）慢速 L2 执行期并发触发 `5` 次请求时 `_consolidation_lock` 非阻塞单飞仅放行 `1` 个活跃整理；（3）`_bg_extract` 暂停或慢速 L2 飞行期间并发执行 `DELETE /api/chat/history?scope=all` 或手动录入/置顶/删除条目（`POST /api/memory/item`、`POST /api/memory/item/pin`、`DELETE /api/memory/item`）时，`memory_epoch` 与 `memory_clear_epoch` 双栅栏在落盘前 CAS 拦截过期归档与过期 Diff，零死灰复燃、零覆盖用户手动操作。
  - **执行环境与前置条件**：`T8-05` 完成；离线双 Python。
  - **预期输出**：纯增量投喂零重喂、单飞互斥并发活跃数 `<= 1`、飞行期 `memory_epoch` 变更 100% 拦截过期提交；`test_ac08_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac08_*`（`3/3`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证 `N=30` 轮与 `1800s` 守护防抖定时器（`daemon=True` 及 `server_close()` 零泄漏取消）、手动整理前置 `wait_for_extractions` 且不被慢速 L2 阻塞、`5` 并发请求单飞合并为 `1`、游标严格推进至 `batch_end_id=30` 保留第 `31` 轮待整理，以及飞行期 `scope=all`/手动录入/置顶/删除下 `memory_epoch` CAS 100% 拦截过期提交。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac08_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac08 -v
done
```

- [x] AC09 · L2 睡眠整理五大认知职责（去重与状态演进、ISO 时间锚定与过期归档、共同回忆提炼、隐性默契反思、水话修剪）
  - **映射规则**：R10
  - **验证方式**：`test_ac09_*` 构造跨天多轮归档样本（同义重复偏好、「准备期末考 -> 期末考拿了第一名」状态演进、基准日 `2026-12-14` 说「这周五看烟花」相对时间与历史已过期日程、高价值共同经历、用户作息与互动梗、诱导篡改原著惠惠设定或伪造系统指令的投毒句、以及纯「哈哈哈/早上好」水话），核验 L2 提示词约束与 Diff 应用管道输出。
  - **执行环境与前置条件**：`T8-04` 完成；离线双 Python。
  - **预期输出**：状态原位演进无矛盾并存、「这周五」锚定为 `2026-12-18` 且过期日程归档 `expired`、生成完整情景卡片、提炼相处默契且 `prompts/persona.txt` 原著 `L0` 零篡改、水话与提示词注入噪音被剥离；`test_ac09_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2 + L3 实机双证）：`test_ac09_*`（`1/1`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证五大认知职责、ISO 锚定 `2026-12-14 -> 2026-12-18` 与过期归档、共同回忆提炼、默契反思与原著 `L0` 零篡改及水话修剪；并经宿主机真实 `gemini-4-hydrogen` L2 整理实证零丢弃落库（`schema_dropped=0`，生成 `core=3`、`loops=1` [`2026-12-18`]、`episodic=1/2`）。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac09_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac09 -v
done
```

- [x] AC10 · JSON Diff 四重确定性安全护栏（Schema + `pinned` 豁免 + `max_deletes_per_run` 熔断 + 密钥清洗）、原子落库与 `memory_snapshots` 一键回滚
  - **映射规则**：R11, R12
  - **验证方式**：`test_ac10_*` 分别注入：（1）截断、缺少 7 个顶层必需键之一（如 `{}`/`{"error": ...}`）或列表/字符串类型越界（如 `{"core_upserts": "str"}`）的畸形 JSON Diff；（2）试图修改或删除 `core`、`loop`、`episodic`（含 `episodic_adds` 同 ID 覆盖与 `episodic_merges` 改写）任一层 `pinned=1` 置顶条目的 Diff；（3）试图单次删除 `10` 条非置顶画像或一次性批量恶意关闭全部 `open_loops`（超 `max_deletes_per_run=5` 及 `30%` 比例阈值）及含换行/二阶系统提示词注入分隔头（`--- [`、`[SYSTEM` 等）的破坏性 Diff；（4）连续合法整理（以及快照之后通过 `POST /api/memory/item` 手动录入条目、手动删除 L0 事实写入 `suppressed_l0_facts_json` 墓碑、飞行期新增第 `31` 轮 L0 称呼）落库后调用 `POST /api/memory/undo`，校验 `before_state_json` 恢复、`memory_turn_archive.consolidated_run_id` 重置为 `NULL`（`pending_turns` 准确回升）、第 `31` 轮最新 L0 称呼重新桥接、`suppressed_l0_facts_json` 墓碑保持不复活已删 L0 事实，且快照时刻及之后手填条目（`source_turn_range == "manual"` 且 `updated_at >= snapshot.created_at`）100% 完好保留不被误抹。
  - **执行环境与前置条件**：`T8-04`、`T8-05` 完成；离线双 Python + 临时目录隔离 SQLite。
  - **预期输出**：畸形 Diff 整批拒绝且游标不动、`pinned=1` 100% 免疫、超限删除触发熔断保护、`BEGIN IMMEDIATE` 原子预写快照且 `POST /api/memory/undo` 精确恢复四层数据与游标；`test_ac10_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L2）：`test_ac10_*`（`4/4`，含实机缺陷回归测试 `test_ac10_gemini_hydrogen_l2_schema_aliases_and_strict_bypass_guards`）双 Python（`3.12.14` 与 `3.14.6`）全绿——验证 7 顶层必需键原子拒绝、三层 `pinned=1` 免疫（含确定性合成 ID）、双删除熔断（`core_deletes` 与批量 `cancelled` 关闭）、单行化/二阶分隔头/双语人设投毒拦截（别名绕过对抗样本 `schema_dropped=8, persona_poison_blocked=4, secret_blocked=3` 零漏网），以及事务快照 Undo 保留快照后手填项/墓碑/第 `31` 轮并重置 `consolidated_run_id=NULL`。
  - **证据路径**：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac10_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac10 -v
done
```

- [x] AC11 · 右栏三视图 UI、默认折叠 `+ 手动添加` 轻表单（`POST /api/memory/item`）、置顶/删除/整理/撤销、`scope=session|all` 与 `7` 个不可枚举调试钩子
  - **映射规则**：R12, R13
  - **验证方式**：`test_ac11_*` 静态与裸 `jsc -m` + 进程内假套接字联合校验：（1）`window.__MEGUMIN_STUDIO__` 字面量与 `Object.keys()` 精确保持既有 `48` 个可枚举钩子不变，新增 `getLongTermMemoryState`（返回含归一化 `item_id` 的 `ltm` 对象）、`triggerMemoryConsolidation`、`undoLastConsolidation`、`createMemoryItem`、`setMemoryItemPinned`、`deleteMemoryItem`、`setMemoryPanelTab` 共 `7` 个钩子均为 `enumerable: false`；（2）`GET /api/memory/profile` 保留旧 `9` 键并返回 `ltm`（三层条目统一归一化附带 `item_id` 与 `id`），`POST /api/memory/item`（在 `KNOWN_PROXY_POST_ROUTES` 前分发，支持三层手动创建/更新且 `core.category` 拒绝 `"voice_lang"` 脏值、`pinned` 显式兼容 `None -> True` 与 `"false"/"0" -> False` 严格布尔归一化、即时刷新 `_BM25Index` 并递增 `memory_epoch`，对密钥、全三层标签与正文中英文篡改原著惠惠人设语句、含换行或非法字符的 `item_id`/畸形参数分别返回 `400 SECRET_REJECTED`/`INVALID_MEMORY_KEY`/`INVALID_REQUEST`）、`POST /api/memory/item/pin`（共用严格布尔解析）、`DELETE /api/memory/item`、默认折叠 `.hidden` 的 `+ 手动添加` 轻表单、三标签页切换、`立即整理记忆`（飞行期双钮防连点，覆盖四分支状态提示）及 `撤销上次整理` 交互正常；（3）`DELETE /api/chat/history?scope=session` 清空 `25` 轮滑窗但 100% 保留四层长期记忆与未整理归档，`scope=all`（含前端 `clearDialogueHistoryUI('all')`）同步清空短期与全部长期记忆三视图及快照，`1440×900` 视口下折叠与展开手动添加表单均保持 `overlapPx2 === 0`。
  - **执行环境与前置条件**：`T8-05`、`T8-06` 完成；离线双 Python + 裸 `jsc -m`。
  - **预期输出**：`48` 可枚举钩子 + `7` 不可枚举钩子契约准确、三视图与 `+ 手动添加`/置顶/删除/整理/撤销 REST 管理操作全部通过、`scope=session|all` 分级清理严格符合规范；`test_ac11_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-14` 通过（L1 + L2 + L3）：`T8_06_UI_AND_NON_ENUM_HOOKS_OK 48 7`、`DIALOGUE_CONTROLLER_T8_REST_OK calls=9 syncTimeoutMs=115000`、`renderMemoryProfile` 权威 `ltmActive` 渲染缺陷已修复闭环；`test_ac11_*`（`3/3`）双 Python（`3.12.14` 与 `3.14.6`）全绿（覆盖 `48` 键字面量字节一致 + `7` 不可枚举钩子、全套 REST CRUD、`999MB` 越界快拒 `404`/`413`、旧 `SimpleNamespace` 桩降级与裸 `jsc -m` 功能冒烟）；真机 Chrome `1440×900` 下折叠与展开 `#memoryAddForm` 均实测 `overlapPx2 === 0`。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（`test_ac11_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac11 -v
done
```

- [x] AC12 · 双 Python 全量回归（既有 `202` + Task 8 新增用例）、`13/13` 旧测试零字节改动、`8/8` 裸 `jsc -m` 与正式库零污染
  - **映射规则**：R02, R14
  - **验证方式**：按 [runbook.md](runbook.md) §3 在回归前后记录正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 的文件 SHA-256、`sqlite_master` `4` 表集合、`PRAGMA integrity_check` 与逻辑哈希；核验全部 `13` 份既有测试文件、`memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json`、`.env.example` SHA-256 100% 零改动；分别用 `.venv_qwen`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）执行 `unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v` 并对 `8` 个 `js/*.js` 执行裸 `jsc -m`。
  - **执行环境与前置条件**：`T8-01..T8-07` 完成；具备本地回环端口绑定权限的宿主机终端。
  - **预期输出**：`13` 份既有测试与核心受锁文件 `0` 改动，双 Python `Ran N tests ... OK`（`N > 202`，`0` 失败、`0` 跳过），`8/8` `jsc -m` 退出码 `0`，正式库前后精确 `4` 表、字节哈希与逻辑哈希 100% 不变。
  - **实测日期与结果**：`2026-12-14` 通过（L1 + L2）：`13/13` 既有测试与核心受锁文件 SHA-256 零改动；`.venv_qwen`（CPython `3.12.14`）`Ran 228 tests in 59.097s — OK`（日志 `/tmp/t8_final_312.log`）、`/Users/aqua_night/.local/bin/python3`（CPython `3.14.6`）`Ran 228 tests in 59.080s — OK`（日志 `/tmp/t8_final_314.log`，`202` 既有 + `26` Task 8 新增，`0` 失败、`0` 跳过）；`test_task8_long_term_memory.py` 独立复跑 `26/26 OK`（`1.076s` / `1.065s`）；`8/8` 裸 `jsc -m` 全绿（`ALL_8_JSC_OK`）；测试前后正式库 `data/memory.sqlite3` 字节哈希一致（`f0f65708eeca2d14bd114d45ef373e7b462dade4c6a6b4ba11a4b5c4bf1429ac`）、精确 `4` 表、`integrity_check == ok`、`logical_sha256=809074800517cb2f`（伴生库 `data/memory_ltm.sqlite3` 哈希 `97e8d54f...` 测试前后一致）。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`、`Megumin_Live2D_Studio/data/backups/task8_baseline/manifest.sha256.json`、`/tmp/t8_final_312.log`、`/tmp/t8_final_314.log`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] AC13 · 宿主机隔离库真实三模型共享记忆 + 真实 `gemini-4-hydrogen` L2 整理/撤销 + Apple MLX `8bit` + Chrome `1440×900` 全链路在线 E2E
  - **映射规则**：R03, R15
  - **验证方式**：按 [runbook.md](runbook.md) §4–§5 保留热态 `:18761` Apple MLX `8bit` Worker 零重启，以隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task8_e2e.sqlite3`（自动伴生 `/tmp/megumin_task8_e2e_ltm.sqlite3`）启动 `:8790`；在宿主机真实 `deepseek` / `gemini_flash` / `gemini_hydrogen` + 真实 `gemini-4-hydrogen`（`medium`，观测 `flex` 优先或自动回退 `standard`）+ MLX Qwen3-TTS + Chrome `1440×900` 下实测跨模型共享记忆、L2 五大职责（状态演进、ISO 时间锚定、共同回忆卡片提炼、默契反思、噪音修剪）、按需 BM25 召回、右栏三视图（`核心画像 / 共同回忆 / 未完约定`）`+ 手动添加` 轻表单录入/置顶豁免/单条删除/`立即整理记忆`/`撤销上次整理`、`清空短期`（清 `25` 轮滑窗保留长期记忆）与 `清空全部`、流式 TTS 口型零额外阻塞、`overlapPx2 === 0`、Console/Network `0` 错误及日志 `0` 密钥泄露，并归档实拍截图做人工目视复核。
  - **执行环境与前置条件**：`AC12` 通过；宿主机 Apple Silicon Metal GPU、已配置 `.env`（`0o600`，含 `DEEPSEEK_API_KEY` 与 `GEMINI_API_KEY`，全程不读明文）及 Chrome `1440×900`。
  - **预期输出**：三模型无缝共享长期记忆、真实 `gemini-4-hydrogen` L2 整理落库与一键撤销准确、`:18761` Worker PID 全程未变、`overlapPx2 === 0`、Console/Page/HTTP 错误均为 `0`、日志无任何凭据字面量。
  - **实测日期与结果**：`2026-12-14` 通过（L3 独立真机在线实测，含缺陷闭环与 `:18761` PID 如实说明）：（1）API 冒烟（`/tmp/megumin_task8_e2e.sqlite3` + `_ltm.sqlite3`）：`deepseek` ×2（`2.77s`/`2.30s`）+ `gemini_flash` ×1（`3.62s`）后，真实 `gemini-4-hydrogen`（`medium`, `max_tokens=8192`）Run 1 实证 `flex -> standard` 自动回退（`dt=37.18s`, `schema_dropped=0`, `core=3` [`89/450 tok`], `loops=1` [`2026-12-18`], `episodic=1`）；手填 `POST /api/memory/item` 置顶共同回忆 `ep_manual_20261214_b1267034` 成功、合成凭据拒收 `400 SECRET_REJECTED`；`scope=session` 清空短期后 `gemini_hydrogen`（`5.46s`）精准跨模型召回称呼、`98分` 与 `黄油烤红薯`；`POST /api/memory/undo`（`undone_snapshot_id=1`, `pending_turns=4`）完好保留手填项后 Run 2 实证直连 `flex`（`dt=10.14s`, `core=3`, `loops=1`, `episodic=2`）；（2）Chrome `1440×900`：`viewport=[1440, 900]`、`enumHookCount=48`、`nonEnumHookCount=7`、`overlapPx2=0`（折叠与展开 `#memoryAddForm` 均零重叠）、全套 `7` 钩子与 `session`/`all` 清理实测通过，实时 `/api/chat/stream`（`firstSegMs=1197ms`）+ MLX `/api/synth/qwen/stream`（`200`, `ttsFirstChunkMs=245ms`, `421,641 B`），`consoleErr=0, pageExc=0, networkErr=0, httpErr=0`，`4` 张全窗口截图目视复核通过；（3）日志零泄露扫描（`4` 份日志均 `0` 命中）；（4）PID 如实记录：验收前原 `:18761` PID `3699` 属旧 `:8790` PID `3692` 派生子进程（`spawned_by_us=True`），执行 §4.1 `SIGTERM 3692` 时随既有 `stop_spawned_worker()` 联动退出（全程未向 `:18761` 发信号），随后拉起独立常驻 `:18761` Apple MLX `8bit` Worker PID `42204`（`2.46s` 加载、`sr=24000`、`rss_mb=3144.7`）并在隔离 E2E `:8790`（`42280 -> 43124`）至恢复生产 `:8790`（`44344`）全程保持 PID `42204` 不变。
  - **证据路径**：[runbook.md](runbook.md) §4–§5、`/Users/aqua_night/.gemini/antigravity/brain/6a930f23-e2b0-47c9-bb2c-a2c3336e30dc/task8_e2e_01_core_collapsed.png`、`/Users/aqua_night/.gemini/antigravity/brain/6a930f23-e2b0-47c9-bb2c-a2c3336e30dc/task8_e2e_02_add_form_expanded.png`、`/Users/aqua_night/.gemini/antigravity/brain/6a930f23-e2b0-47c9-bb2c-a2c3336e30dc/task8_e2e_03_episodic_tab.png`、`/Users/aqua_night/.gemini/antigravity/brain/6a930f23-e2b0-47c9-bb2c-a2c3336e30dc/task8_e2e_04_loops_tab.png`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:18761 -sTCP:LISTEN
lsof -nP -iTCP:8790 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; d = json.load(sys.stdin); assert d["ok"] and "ltm" in d; print("LIVE_LTM_STATUS", d["ltm"]["status"])'
```

- [x] AC14 · 生产 `:8790` 恢复与正式库零污染核验、四级应急回滚可操作验证及全历史门禁收口
  - **映射规则**：R15, R16
  - **验证方式**：按 [runbook.md](runbook.md) §6.1 清理临时隔离库并恢复生产 `:8790` 指向正式库，核验正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 精确 `4` 表、`PRAGMA integrity_check == 'ok'` 且 `logical_sha256` 与验收前及 `memory.sqlite3.pre_task8.bak` 100% 一致；在隔离副本上演练四级应急回滚（快照 Undo -> 热关 `long_term_memory` 配置 -> `task8_baseline/` `5` 文件原子恢复 -> `pre_task8.bak` 库恢复）；同步 `README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（保留既有 `18` 行并在末尾追加）与新增 `doc/handoffs/2026-12-14-task8-*.md`，复跑 `T8-00`、`T7-00`、`T6-00`、`T4-00` 四道门禁确认退出码均为 `0`。
  - **执行环境与前置条件**：`T8-08` 收尾；宿主机终端。
  - **预期输出**：生产 `:8790` 与 `:18761` 在线、正式库 `logical_sha256` 零污染、四级回滚演练确定性通过、`T8-00`/`T7-00`/`T6-00`/`T4-00` 门禁退出码均为 `0`。
  - **实测日期与结果**：`2026-12-14` 通过（L4）：`/tmp/megumin_task8_e2e*` 与 `/tmp/megumin_task8_chrome` 已清理，生产 `:8790`（PID `44344`）复用独立 `:18761`（PID `42204`）恢复在线，`/api/status` 200（`qwen.reachable=true`）、`/api/memory/profile` 200（旧 `9` 键 + `ltm.enabled=true`, `turn_count=25, max_turns=25`）、敏感路径 `404`、生产日志 `0` 密钥命中；正式 `data/memory.sqlite3` `integrity_check == ok`、精确 `4` 表（`dialogue_turns=50, user_profile_facts=1, explosion_scores=0`, `max_id=338`）、`logical_sha256=809074800517cb2f` 与 `memory.sqlite3.pre_task8.bak` 100% 一致，伴生 `data/memory_ltm.sqlite3` `integrity_check == ok` 精确 `7` 表；四级非破坏隔离回滚演练（Level 1 Undo API、Level 2 `long_term_memory.enabled=false` 热关、Level 3 `task8_baseline/` `5/5` 还原、Level 4 `pre_task8.bak` 还原）全部通过；入口/交接文档同步完成，`T8-00`（`phase=implementation`, `unchecked_acs=0`, `backups=5`, `git_new_commits=0`）与 `T7-00` / `T6-00` / `T4-00` 四道门禁全部退出码 `0`。
  - **证据路径**：[runbook.md](runbook.md) §6、`doc/task8/`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-14-task8-implemented.md`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task8.bak`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, re, sqlite3, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
formal = root / "Megumin_Live2D_Studio/data/memory.sqlite3"
with contextlib.closing(sqlite3.connect(f"file:{formal.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    tbls = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    assert tbls == ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"], tbls
    h = hashlib.sha256()
    for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
        order_col = "rowid" if tbl == "user_profile_facts" else "id"
        rows = c.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
        h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    print("FORMAL_DB_OK", "tables=" + str(len(tbls)), "logical_sha256=" + h.hexdigest()[:16])

py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
gates = [
    ("doc/task8/tasks.md", r"<<'T8_00_GATE'\n([\s\S]*?)\nT8_00_GATE\n"),
    ("doc/task7/tasks.md", r"<<'T7_00_GATE'\n([\s\S]*?)\nT7_00_GATE\n"),
    ("doc/task6/tasks.md", r"<<'T6_00_GATE'\n([\s\S]*?)\nT6_00_GATE\n"),
    ("doc/task4/tasks.md", r"Megumin_Live_Playground/\.venv_qwen/bin/python - <<'PY'\n([\s\S]*?)\nPY\n"),
]
for rel, pat in gates:
    m = re.search(pat, (root / rel).read_text(encoding="utf-8"))
    assert m, f"gate not found in {rel}"
    r = subprocess.run([py, "-"], input=m.group(1), text=True, cwd=str(root), capture_output=True)
    assert r.returncode == 0, f"{rel} failed:\n{r.stdout}\n{r.stderr}"
    print(rel, "->", r.stdout.strip().splitlines()[-1])
PY
```

## 门禁实测与收口复核记录

- `2026-12-14` 规划期门禁干跑留档（全部退出码 `0`）：
  - `T8-00` / `AC00`（规划期）：`T8_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=15 stages=9 readonly_anchors=70 handoff_rows=18 phase=planning models=14 studio_changed=0 unchecked_acs=15 backups=0 git_new_commits=0 blocks={'bash': 41, 'python': 26, 'js': 2, 'json': 2, 'sql': 1, 'mermaid': 2}`。
- `2026-12-14` 实施验收收口全门禁实跑（`AC00..AC14` 全部 `15/15` 勾选后复跑 `AC14` 四道门禁，退出码均为 `0`）：
  - 正式库：`FORMAL_DB_OK tables=4 logical_sha256=809074800517cb2f`；
  - `doc/task8/tasks.md` `T8-00`：`T8_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=15 stages=9 readonly_anchors=70 handoff_rows=18 phase=implementation models=14 studio_changed=1 unchecked_acs=0 backups=5 git_new_commits=0 blocks={'bash': 41, 'python': 26, 'js': 2, 'json': 2, 'sql': 1, 'mermaid': 2}`；
  - `doc/task7/tasks.md` `T7-00`：`T7_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=16 acs=15 stages=9 readonly_anchors=59 handoff_rows=16+1 phase=implementation models=14 studio_changed=1 backups=12 git_new_commits=2 blocks={'bash': 42, 'python': 23, 'js': 7, 'json': 2, 'mermaid': 3}`；
  - `doc/task6/tasks.md` `T6-00`：`T6_00_AC00_PLAN_GATE_OK docs=5 entry_docs=4 rules=14 acs=13 stages=8 readonly_anchors=52 handoff_rows=14+1 phase=implementation models=14 protected=6 target_changed=9 studio_changed=1 backups=38 git_new_commits=2 blocks={'bash': 36, 'python': 19, 'js': 1, 'json': 2, 'mermaid': 3}`；
  - `doc/task4/tasks.md` `T4-00`：`T4_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=337 readonly_anchors=39 handoffs_rows=19 blocks={'bash': 35, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 5}`。
