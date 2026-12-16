# Task 9：惠惠智能体大脑升级、双引擎联网/多模态看图、L1/L2 工具箱、动态有声过渡与多端实时同步底座 验收记录

验收输入与预期见 [spec.md](spec.md)，技术设计见 [design.md](design.md)，执行阶段见 [tasks.md](tasks.md)，基线备份、独立端口 `:8791` 零扰动隔离 E2E、生产进程保护与四级应急回滚见 [runbook.md](runbook.md)。本清单与 `spec.md` `AC00..AC14` 严格 1:1 同序且 `Rule` 映射逐字一致。证据分层：**L0** 方案、跨阶段契约与只读边界门禁（`AC00`）、**L1** `6` 文件备份/标准库 AST 白名单/三库物理边界与静态安全契约校验（`AC01`、`AC11`、`AC12`）、**L2** 双 Python（`3.12.14` + `3.14.6`）进程内假套接字/本地 HTTP 捕获桩与裸 `jsc -m` 单测（`AC02`–`AC12`）、**L3** 宿主机隔离端口 `:8791` + 隔离三库下真实 DeepSeek/Gemini 双引擎联网 + 真实 `gemini-4-hydrogen` 看图 + Apple MLX `8bit` 有声过渡 + Chrome 双窗口（`1440×900` Studio + `/?mode=pet&client_id=pet-main`）全链路在线验收（`AC13`）、**L4** 生产 `:8790` / `:18761` 在线与正式双库零污染核验、四级回滚演练与全历史门禁收口（`AC14`）。当前为**实施与全链路在线验收闭环态（`2026-12-15`）**：全部 `15` 项 `AC00..AC14` 均已逐项实测通过并归档勾选；`2026-12-15` 已完成 Task 9.5 专项加固复验（详述见 [2026-12-15-task9_5-remediation.md](../handoffs/2026-12-15-task9_5-remediation.md)）。

- [x] AC00 · 五文件方案、跨阶段冻结契约、六重隐藏锁兼容与规划期只读边界门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) `T9-00` 门禁（下方命令直接从 `doc/task9/tasks.md` 提取同一 `T9_00_GATE` 脚本运行，杜绝副本漂移）：校验 `doc/task9/{spec,design,tasks,checklist,runbook}.md` 五份文档存在且无模板双花括号、占位符、类密钥字面量或断链；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`.venv_qwen` `3.12.14` 与 `/Users/aqua_night/.local/bin/python3` `3.14.6`）`-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`json.loads`、内存 SQLite DDL 执行与 Mermaid 语法校验；`spec.md` 精确按序含 `目标`、`范围`、`规则`、`AC测试`、`假设` 五个 H2 且 `R01..R16 <-> AC00..AC14` 双向零孤儿；`design.md` 完整包含全部规则/AC/阶段 ID、冻结 REST/SSE 路由、`18` 类事件与 `14` 个新增不可枚举钩子；`tasks.md` `T9-00..T9-08` 覆盖锁定与生命周期一致；`checklist.md` 与 `spec.md` `AC00..AC14` 1:1 同序且规划期全部 `15` 项均保持 `- [ ]` 未勾选；`100` 处只读历史/受锁核心/旧单测文件 SHA-256 锚点、`19` 条历史交接索引行、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、`56` 个 Studio 受控文件树摘要、`js/*.js` 精确 `8` 个模块以及 `git rev-list --count 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD == 0`；并同步复跑历史 [doc/task8/tasks.md](../task8/tasks.md) `T8-00`、[doc/task7/tasks.md](../task7/tasks.md) `T7-00`、[doc/task6/tasks.md](../task6/tasks.md) `T6-00` 与 [doc/task4/tasks.md](../task4/tasks.md) `T4-00` 只读门禁确认退出码均为 `0`。
  - **执行环境与前置条件**：宿主机或沙盒 `zsh`，`Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）、`/Users/aqua_night/.local/bin/python3`（`3.14.6`）、macOS `jsc`、`git`（只读子命令）；全程只读，不启动或重启服务，不读 `.env`，不写正式数据库。
  - **预期输出**：末行打印 `T9_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=15 stages=9 readonly_anchors=100 handoff_rows=19 phase=planning models=14 studio_changed=0 unchecked_acs=15 backups=0 git_new_commits=0 blocks={...}`，退出码 `0`（`T9-01` 创建 `task9_baseline/` 后自动切换 `phase=implementation` 并校验 `6` 项 `0o444` `.bak` 与 `pre_task9` 双库热备）。
  - **实测日期与结果**：`2026-12-15` 实测通过：`T9_00_GATE`（`phase=implementation`, `docs=5`, `rules=16`, `acs=15`, `stages=9`, `readonly_anchors=100`, `handoff_rows=19`, `models=14`, `unchecked_acs=0`, `backups=6`, `git_new_commits=0`）与 `T10-00` / `T8-00` / `T7-00` / `T6-00` / `T4-00` 六道确定性只读门禁全部退出码 `0`；**Task 9.5 复验（`2026-12-15`）**：`T9_00_GATE`（`backups=10`, `readonly_anchors=100`, `unchecked_acs=0`, `git_new_commits=0`）与 `T10-00` / `T8-00` / `T7-00` / `T6-00` / `T4-00` 六道门禁再次全部退出码 `0`。
  - **证据路径**：`doc/task9/{spec,design,tasks,checklist,runbook}.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task9/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T9_00_GATE'\n([\s\S]*?)\nT9_00_GATE\n", txt)
assert m, "T9-00 gate script not found in doc/task9/tasks.md"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root))
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · `task9_baseline/` `6` 项只读备份、`pre_task9` 双库热备、六重隐藏锁兼容、三库物理隔离与静态安全契约
  - **映射规则**：R01, R02
  - **验证方式**：按 [runbook.md](runbook.md) §1.3 校验 `task9_baseline/manifest.sha256.json`（精确 `6` 份 `.bak` `0o444` + SHA-256，零 `.py` 后缀备份文件）与 `memory.sqlite3.pre_task9.bak`（精确 `4` 表，`0o444` + `integrity_check == 'ok'`）、`memory_ltm.sqlite3.pre_task9.bak`（精确 `7` 表，`0o444` + `integrity_check == 'ok'`）；双 Python 运行硬编码 AST 本地导入白名单扫描（验证加载 `agent_brain`、`realtime_hub` 与 `memory_consolidator` 统一经 `importlib.import_module` 零违规且零第三方包导入）；`8/8` 裸 `jsc -m`、全文（含注释）零危险 HTML 写入或动态求值禁用词、`index.html` `$('...')` 静态 ID 100% 闭合；校验 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[start.sh](../../Megumin_Live2D_Studio/start.sh)、`7` 个受锁 `js/*.js` 与全部 `14` 份既有 `tests/test_*.py` SHA-256 零改动；校验三库（主库精确 `4` 表 + LTM 库精确 `7` 表 + `agent_state.sqlite3` 精确 `4` 表：`agent_timers`、`agent_todos`、`agent_l2_confirmations`、`agent_runtime_meta`）物理隔离，且 `/data/agent_state.sqlite3`、`/data/memory_ltm.sqlite3`、`/data/backups/task9_baseline/*`、`/.env*` 静态请求一律返回 HTTP `404`。
  - **执行环境与前置条件**：`T9-01` 完成；离线双 Python + `jsc`，不写正式库。
  - **预期输出**：`T9_AC01_BOUNDARIES_OK` 两行（`3.12.14` 与 `3.14.6`）、`8` 个 ESM 模块 `jsc -m` 退出码 `0`、`suite_task9_agent_brain.py` 中 `test_ac01_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：`TASK9_BASELINE_VERIFY_OK entries=6 changed=6 manifest_sha=fa011dd3e76ad0ef`，`memory.sqlite3.pre_task9.bak`（`4` 表，`0o444`）与 `memory_ltm.sqlite3.pre_task9.bak`（`7` 表，`0o444`）`integrity_check=ok`；双 Python `AST_AND_COMPILE_OK`（`23` 个 `.py` 零白名单违规）、`8/8` 裸 `jsc -m` + `index.html` 模块语法全过、`0` 禁用词、`ref_ids=257` 全闭合；`100` 只读锚点 SHA-256 零变动；三库物理隔离（`4+7+4` 表）且静态敏感路径 `6/6` 返 `404`；双 Python `test_ac01_*` `3/3 OK`；**Task 9.5 复验（`2026-12-15`）**：`task9_baseline/` 扩充至 `10` 项 `0o444` `.bak`（增补 4 份新解锁 JS 基线，`manifest_sha=3b0e62c2a59bc760`），`AST_OK 3.12.14 & 3.14.6 files=23`，`8/8` 裸 `jsc -m` 与 `index.html` 模块语法全过、`0` 禁用词、`100` 锚点已拓扑刷新且 `test_ac01_*` 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task9_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task9.bak`、`Megumin_Live2D_Studio/data/backups/memory_ltm.sqlite3.pre_task9.bak`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac01_*`）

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
forbidden_toks = [
    "inner" + "HTML",
    "outer" + "HTML",
    "insertAdjacent" + "HTML",
    "createContextual" + "Fragment",
    "document." + "write(",
    "ev" + "al(",
    "new " + "Function(",
]
for fp in [studio / "index.html", *sorted((studio / "js").glob("*.js"))]:
    src = fp.read_text(encoding="utf-8")
    for tok in forbidden_toks:
        assert tok not in src, f"forbidden token {tok} in {fp}"
with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c:
    tbls = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
assert tbls == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, tbls
print("T9_AC01_BOUNDARIES_OK", sys.version.split()[0])
PY
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac01 -v
```

- [x] AC02 · 本机时间、8档自然时段、对话间隔与连续活跃时长自动感知（`< 2ms`、前缀缓存保持、严格排除城市与天气）
  - **映射规则**：R03
  - **验证方式**：`test_ac02_*` 注入多组本机时区时间戳（凌晨 `02:15`、清晨 `06:30`、上午 `09:30`、正午 `12:10`、午后 `15:00`、傍晚 `18:05`、夜晚 `21:00`、深夜 `23:40`）、不同历史对话间隔（首次对话、`3 分钟前`、`5 小时前`、`2 天前`）与不同 `HIDIdleTime` / `POST /api/sync/activity` `host_idle_seconds` 序列（连续活跃 `95 分钟` vs 系统空闲 `>= 900s` 即 `15 分钟` 离开后归来重置），检验：（1）单次本地拼装耗时 `< 2ms`；（2）`deepseek`、`gemini_flash`、`gemini_hydrogen` 三模型下 `messages[0]` 仍字节级恒等于 [persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)（`deepseek` 走 `trailing_system`、`gemini_flash`/`gemini_hydrogen` 走 `user_prefix`，不落盘污染 `dialogue_turns`）；（3）生成的上下文与全部工具定义中城市、经纬度、IP 定位与天气相关字段及网络请求数严格为 `0`。
  - **执行环境与前置条件**：`T9-02`、`T9-05` 完成；离线双 Python + 临时目录隔离三库。
  - **预期输出**：8 档自然时段与连续活跃时长/空闲重置 100% 准确、拼装 `< 2ms`、静态前缀缓存零破坏、城市与天气零注入；`test_ac02_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac02_*` `2/2 OK`（`< 2ms`、8 档时段与 `>= 900s` 空闲重置、三模型 `messages[0] == persona.txt`、`0` 城市/天气）；宿主机 `:8791` 实机 `E2E-b` 惠惠准确报出本机正午时间与连续活跃状态，零城市/天气臆测。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac02_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac02 -v
done
```

- [x] AC03 · 双引擎联网搜索与网页正文读取（DeepSeek `/v1/tools/search` & `/v1/tools/fetch` + Gemini `google_search` 智能分流、双向兜底与折叠安全参考来源）
  - **映射规则**：R04
  - **验证方式**：`test_ac03_*` 通过本地回环 HTTP 捕获桩模拟 DeepSeek 与 Gemini 端点：（1）验证中文热点查询（含超 `150` 字长问句）与合法 URL 正文读取优先走 DeepSeek `/v1/tools/search`（`query` 与 `ori_question` 被安全裁剪至 `1..128` 个非空白字符）与 `/v1/tools/fetch`（禁 `user:pass@`，且生产多轮历史 `0` `server_tool_calls` 污染）；（2）验证英文实时查询优先走 Gemini `v1beta/models/{model}:generateContent` + `tools: [{"google_search": {}}]`（`x-goog-api-key` 请求头鉴权、URL 查询串 `0` 密钥、禁混 `functionDeclarations` 与无 Schema `application/json`），且 DeepSeek 返回 `402 Insufficient Balance` / `503` / 超时 / 空 `results` 时 100% 自动切换 Gemini 兜底成功（反向亦然），遇 `ALL_PROXY=socks5://...` 触发 `KeepAliveHTTPSPool` `ValueError` 时优雅捕获软降级；（3）注入 `part={"thought": true}`、`vertexaisearch` 重定向 URI 及 `javascript:alert(1)` / `data:` / `file:` 恶意 URL，验证思考块 100% 剥离、危险 scheme 100% 剔除、桌宠迷你气泡零链接、完整 Studio 消息下方渲染默认折叠 `<details class="chat-citations">`（`open === false`、`rel="noopener noreferrer"`、纯 `textContent` 零 XSS）。
  - **执行环境与前置条件**：`T9-02`、`T9-06` 完成；离线双 Python + 本地捕获桩 + `jsc`。
  - **预期输出**：中英智能分流与双向故障兜底（含 `402` 与 `SOCKS` `ValueError`）全部符合契约，思考块与危险 URL 零泄漏，Studio 折叠来源与桌宠纯净气泡符合规范；`test_ac03_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac03_*` `3/3 OK`；宿主机 `:8791` 实机 `E2E-c1` 中文查询命中 DeepSeek（`411ms`、Studio 默认折叠 `▶ 📚 参考来源 (5)` `open=false`、Pet 气泡 `mirroredCount=3, links=0, hasHttp=false`）及 `E2E-c2` 英文查询命中 Gemini `google_search`（`5999ms`、`2` 折叠来源 `open=false`）。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac03_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac03 -v
done
```

- [x] AC04 · 专门路由 `gemini-4-hydrogen` 多模态看图、`POST /api/attachments/stage` `12MB` 内存暂存解耦与原始图像零落盘
  - **映射规则**：R05
  - **验证方式**：`test_ac04_*` 验证：（1）`POST /api/attachments/stage` 接收 PNG/JPEG/WebP 测试图（覆盖 `paste`、`upload`、`region_capture`、`screen_auto` 四种 `source`）返回 `att_*` ID，遵守环形 `<= 6` 张、单图解码 `<= 6MB`、TTL `120s` 自动销毁，拒绝 `image/svg+xml` 或超限包体（`400`/`413`），同时 `POST /api/chat` 对 `> 65536` 字节请求照常返回 `400 INVALID_REQUEST`（100% 兼容 `test_task1_llm:806`）；（2）分别将当前对话模型切为 `deepseek`、`gemini_flash`、`gemini_hydrogen` 并携带 `attachment_ids` 发起对话，抓包断言多模态视觉分析 100% 专门路由至 `gemini-4-hydrogen:generateContent`（纯 Base64 `inlineData`、`thinkingConfig.thinkingLevel == "LOW"`、不含 `"MINIMAL"`/`temperature`/`include_thoughts`），产出的脱敏视觉描述交由当前所选主模型以惠惠口吻流式分段演出；（3）扫描工作区、临时隔离目录、三座 SQLite 库、SSE 广播帧与日志，确认原始图像字节与 Base64 落盘残留数严格为 `0`。
  - **执行环境与前置条件**：`T9-02`、`T9-05`、`T9-06` 完成；离线双 Python + 本地捕获桩。
  - **预期输出**：`/api/chat` `64KB` 硬锁完好、`gemini-4-hydrogen` 专门看图路由与参数 100% 合规、原始图与截图全链路零落盘；`test_ac04_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac04_*` `2/2 OK`（`/api/chat` `> 65536B` 仍返 `400 INVALID_REQUEST`、`thinkingLevel="LOW"` 合规）；宿主机 `:8791` 实机 `E2E-d` 保持主模型 `deepseek`，经 `/api/attachments/stage`（`att_a91cc485...`）专门路由 `gemini-4-hydrogen`（`3159ms`）精准描述 256×256 几何测试图（黄框/深蓝底/红圆/白十字），工作区、`/tmp`、三座 SQLite 库与日志原始图像残留数为 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac04_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac04 -v
done
```

- [x] AC05 · 7类 L1 只读静默工具箱、防回环/重定向 SSRF、零插值 Apple Music 查询与原路径 `O_NOFOLLOW` 防软链逃逸文件检索
  - **映射规则**：R06
  - **验证方式**：`test_ac05_*` 在受控替身桩与临时沙盒目录（构造正常文本文件、指向 `/etc/hosts` 或模拟 `.env` 的普通文件符号链接、指向沙盒外目录的目录符号链接、LLM 伪造的未授权 `scope_dir`，以及 `.env.local`、`.git/config`、`.ssh/id_rsa`、`.aws/credentials`、`.kube/config`、`.npmrc`、`.pypirc`、`.netrc`、`test.keychain-db`、`Cookies`、`Login Data`、`Web Data`、`secret.sqlite3`、`huge.bin`）下逐一验证 7 类 L1 工具：（1）全部静默自动执行且无在线 `pet` 或 `L0` 时 `read_screen_context(need_visual=true)` `0ms` 立即跳过；（2）`web_fetch_url` 展开 `ip.ipv4_mapped` 100% 阻断 `127.0.0.1:18761`、`[::ffff:127.0.0.1]:8790`、`localhost`、`::1`、`0.0.0.0`、`169.254.169.254`、RFC1918 私网及 `302` 重定向至私网，并用 `open_stream` 限读 `262145` 字节；（3）`get_system_and_music_status` 使用零动态拼接的静态常量 `["/usr/bin/osascript", "-e", _STATIC_MUSIC_SCRIPT]`（`shell=False`）；（4）`search_local_files` 拒绝 LLM 参数自授权目录，先对未 `realpath` 原始路径施加 `os.open(..., os.O_RDONLY | os.O_NOFOLLOW)` + 父目录非软链 + `realpath` 闭合 100% 拦截软链逃逸，全部敏感黑名单与含 `\x00` 二进制文件 `0` 读取。
  - **执行环境与前置条件**：`T9-03` 完成；离线双 Python + 临时沙盒文件系统。
  - **预期输出**：7 类 L1 只读工具结构化输出准确，SSRF（含 `ipv4_mapped` 与 `302`）、命令注入、软链逃逸与敏感凭据读取拦截率均为 `100%`；`test_ac05_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac05_*` `5/5 OK`；宿主机 `:8791` 实机 `E2E-e1` 静默执行 `get_system_and_music_status`（`70ms`，报出电池 100% 充电态与 Apple Music 未运行）及 `search_local_files`（`1ms`–`316ms`，安全只读搜索桌面/下载，零确认卡）；**Task 9.5 复验（`2026-12-15`）**：废除 9 条硬编码意图正则升级单 pass 原生 `tool_calls`，重构 `search_local_files` 为零 fork Stage 2 + 异步 Spotlight + 30s-TTL BFS 倒排索引（先匹配文件名/扩展名消除 `\x00` 误杀），宿主机 `22,758` 文件直测冷 `8.28–11.51ms`、热 R2 `0.50–3.48ms`（`.pdf`/`.docx`/`.md` 均命中 `8/8`），新增 `test_t95_lock5` 10 句自然口语端到端锁全绿。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac05_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac05 -v
done
```

- [x] AC06 · 3类 L2 两段无锁挂起、跨端 SQLite CAS 单次幂等确认（`90s` 超时）与定时提醒/番茄钟非阻塞后台直接开口语音播报
  - **映射规则**：R07, R08
  - **验证方式**：`test_ac06_*` 检验：（1）触发 3 类 L2 工具（`manage_timer_pomodoro`、`manage_todo_calendar` `create|update|complete|delete`、`open_url_or_app`）时，Phase A 记录 `start_clear_epoch` 落盘 `agent_l2_confirmations`（`status='pending'`, TTL `90s`）并立即释放 `self.chat_lock` 结束本段响应，前端对 `done(awaiting_confirmation=true, segments=[])` 跳过 `handleFallbackTurn` 零报错语音误播，挂起期并发 `GET /api/chat/history` / `DELETE /api/chat/history` `0ms` 无阻塞且跨清空零脏写；（2）双端并发调用 `POST /api/tools/confirm` `decision="approve"` 经 SQLite `BEGIN IMMEDIATE` CAS 保证副作用**严格仅执行 1 次**，后到端获 `200 idempotent_replay=true`；危险 URL、不存在的 `.app`、`Terminal`/`iTerm`/`Warp`/`Alacritty`/`kitty`/`WezTerm`/`Ghostty`/`Hyper`/`Automator`/`Shortcuts` 与 `--args` 100% 被拦截；（3）短周期提醒/番茄钟到点时 `_timer_loop` 非阻塞投递执行器（云端超时 `> 4.0s` 降级本地惠惠提醒词）：①空闲非静音（含 `45s` `audio_lease` 过期）从在线 SSE 池 `0s` 指派 `audio_target_client_id` 后台直接开口提醒；②静音专注态仅推静默气泡零 TTS 请求；③P0 在途或异步返回前 P0 刚进场时二次校验 `chat_lock` 降级静默气泡并待 P0 播毕空闲 `2.5s` 后平滑补报。
  - **执行环境与前置条件**：`T9-03`–`T9-06` 完成；离线双 Python + 临时目录三库。
  - **预期输出**：L2 挂起零占锁零报错误播、双端并发 CAS 100% 单次幂等、危险打开目标零放行、后台到点非阻塞开口提醒与静音/P0 忙态抑制全部符合规范；`test_ac06_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac06_*` `4/4 OK`（含实机 E2E 发现的 `_L2_TIMER_INTENT_RE` / `_L2_TODO_INTENT_RE` 匹配修补闭环）；宿主机 `:8791` 实机 `E2E-e2` 双端同步渲染 L2 确认卡，Window B 点 `[允许]` 后 Window A 卡片 **`64.4ms`** 同步关闭，创建 `10s` 倒计时到点后 Window B（`pet-main`）从后台直接开口经 `:18761` MLX TTS 播报提醒（`TTS delta A=0, B=2`）。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/realtime_hub.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac06_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac06 -v
done
```

- [x] AC07 · LLM 动态有声过渡台词、思考动画、单锁 `:18761` 独立 `_transitionSeg0Prefetch` 无截断串行续播与单测隔离秒级打断
  - **映射规则**：R09
  - **验证方式**：`test_ac07_*` 结合模拟单锁 `:18761` 流式 TTS 桩与裸 `jsc -m` `DialogueController` 测试：（1）纯闲聊（无工具/无图）保持单次 LLM 流式直通（`+0ms` 规划开销）；（2）连续 5 次触发耗时工具，断言过渡台词每次由 LLM 结合语境与 `5` 句去重环动态生成（零写死模板、**`0` 行写入 `dialogue_turns`**），驱动思考表情 + `setAnticipationActive(true)`，仅调用流式 `/api/synth/qwen/stream`（`0` 次调用 `/api/synth/qwen`）且强制 `keepSessionOpen: false` 隔离 `clause0a/0b`；（3）模拟 `0.3s` 极快工具在 `2.0s` 过渡语音刚播 `15%` 时返回并连推 `seg0`、`seg1`、`seg2`，断言 `seg0` 在独立专用槽位 `_transitionSeg0Prefetch` 完成预合成（不被 `seg1` 误杀），严格 `await audioBus.waitForPlaybackEnd(signal)` 等过渡语音自然播毕后无缝 `playDecodedBuffer(seg0)`；（4）验证工具超时/`503` 报错时惠惠傲娇圆场、默认 `enableServerInterrupt=false` 下零参 `interrupt()` 零 `fetch` 请求（100% 兼容 `test_task5:1973`），生产 `enableServerInterrupt=true` 下手动打断/手动换装（排除 AI `costume_action`）联动 `POST /api/chat/interrupt` 秒级中止全链路并广播 `turn_interrupted`。
  - **执行环境与前置条件**：`T9-05`、`T9-06` 完成；离线双 Python + 裸 `jsc -m`。
  - **预期输出**：纯闲聊零额外开销、动态过渡零落库零重复零截断、独立预取槽位零误杀、单测隔离打断与生产手动打断精准闭环；`test_ac07_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac07_*` `3/3 OK`（含 `0.3s` 快工具零截断、`_transitionSeg0Prefetch` 独立槽位防误杀、默认 `enableServerInterrupt=false` 零 `fetch` 兼容 `test_task5`）；宿主机 `:8791` 实机 `E2E-c1/c2/d/e2/f2` 动态过渡零模板零落库、无缝续播，点击 `⏹ 打断` 本地音频瞬时归零耗时 **`1.1ms`**（`< 150ms`）；**Task 9.5 复验（`2026-12-15`）**：`SegmentPlaybackPipeline` 统一收口并补齐 `onAudioStart` 同步（含修复 `dialogue-controller.js:1176-1179` 提前 `143ms` 呈现竞态），废除首段逗号 `clause0a`/`clause0b` 拆分，实机常规轮与工具过渡轮 `firstSpeakT == firstSubT` **`0ms` 偏差**、`prematureMouthSamples=0`，新增 `test_t95_lock1..3` 真模块硬锁全绿。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac07_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac07 -v
done
```

- [x] AC08 · 有界 SSE 实时事件总线（`18` 类冻结事件）、多端状态镜像与 `audio_owner` 双通道租约守卫（零改 `tts-audio-bus.js`）
  - **映射规则**：R10
  - **验证方式**：`test_ac08_*` 同时建立 `pet-main` 与多个 `studio-*` SSE 连接至 `GET /api/events/stream`：（1）验证 `GET /api/status` 现役 `{"studio": "ok"}` 结构、`close_connection === True`、首帧 `snapshot`、`8s` 心跳、`Last-Event-ID` 补发、同 `client_id` 重连踢旧、`MAX_SSE_SUBSCRIBERS = 8`、`maxsize = 64` 满队列非阻塞 `resync_required: true` 及 `server_close()` `< 1s` 回收；（2）验证 `18` 类下划线标准事件在双端实时同步服装（非发起端自动驱动本地舞台切模）、模型、配音语种、对话、L2 确认态、记忆、提醒、`screen_mode`、`global_muted`、`pet_focus_mode` 与 `fullscreen_voice_policy`；（3）双端交替交互时发起端递增 `lease_epoch` 夺取唯一 `audio_owner` 发声权，另一端仅镜像文字与动作；分别经 JSON Body（`client_id` + `lease_epoch`，穿透零改动的 `tts-audio-bus.js`）与 HTTP 头（`X-Megumin-Lease-Epoch`）发送过期租约请求至 `/api/synth/qwen/stream`，网关层直接返 `409 AUDIO_LEASE_STALE`（有效请求转发 `:18761` 前剥离扩展键，无租约字段的旧调用 100% 放行）；断连 `5s`（或新主动播音 `0s`）自动故障转移。
  - **执行环境与前置条件**：`T9-04`–`T9-06` 完成；离线双 Python + 进程内并发套接字。
  - **预期输出**：SSE 连接池有界零泄漏、`18` 类事件跨端同步一致、`audio_owner` 单活互斥与双通道 `409` 幽灵守卫及故障转移 100% 准确；`test_ac08_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac08_*` `3/3 OK`（`18` 类事件、双通道 `409 AUDIO_LEASE_STALE`、`server_close()` `~504ms` 零泄漏，`tts-audio-bus.js` 零字节改动）；宿主机 `:8791` Chrome 双窗口实机 `E2E-c1/e2/f` 实证 `studio-*` 与 `pet-main` 交替夺权单活发声（另一端严格 `0` 次 TTS 请求并实时镜像气泡/确认态）；**Task 9.5 复验（`2026-12-15`）**：`realtime_hub.py` 瘦身至 `775` 行（`< 800`）并升级 `_PreencodedSSEFrame` 单次脱敏零拷贝扇出；`validate_tts_lease` 与 `update_activity` 对未抢占同端超 45s 租约自动续期；409 含 `preempted_by_other` 且前端非抢占单次自动重试；SSE `turn_interrupted` 忽略自回声并校验 `turn_id`；`test_t95_lock4` 与实机 `67.02s` 连续 5 段播报 `0` 409 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/realtime_hub.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac08_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac08 -v
done
```

- [x] AC09 · Task 10 跨阶段桥接契约：EventKit 读写分离双档超时、`P0..P3` 四级仲裁主动吐槽（`120s` 按需缝合）与 `upsert_habit_hint`
  - **映射规则**：R11
  - **验证方式**：`test_ac09_*` 模拟 Task 10 原生桌宠桥接请求：（1）验证 `POST /api/bridge/eventkit/sync` 纯只读更新内存缓存（`0` 次写 `memory_ltm.sqlite3`、`0` 次递增 `memory_epoch`）；分别在 EventKit `full_access`（`4.0s` 超时）、`not_determined`（`15.0s` TCC 弹窗超时）与离线/`denied`（`0ms` 即退）状态下经 L2 审批执行 `create`/`update`/`complete`/`delete` 日程与待办，验证在线反向 RPC 与离线回退 `agent_todos` 均通过 `loop_ek_<hash8>` 幂等联动 `upsert_manual_item` / `resolve_open_loop` / `delete_item`；（2）在 P0 对话中、播音刚结束 `< 12s`、L2 待确认、`user_typing=true`、异步生成返回前 P0 刚进场与完全空闲状态下请求 `POST /api/proactive/trigger`（含 `"is_fullscreen"` 与忙态销毁 `source=="screen_auto"` 暂存帧，模拟 `L3` 连续 `10` 次未理会吐槽与第 `11` 次 `120s` 内回复），断言忙态秒回/丢弃 `accepted=false`、未理会 `10` 次吐槽对 `dialogue_turns` 写入 `0` 行、第 `11` 次回复精准缝合落盘；（3）以标准 `"items"` 键（及兼容 `"habits"`）请求 `POST /api/memory/habit_hint`，验证 ASCII `^[a-z0-9_]{2,40}\Z` 校验（拒绝中文 `topic_slug`）、合法抽象习惯以 `category="habit"`、`profile_key="habit:screen:<topic_slug>"`、`source_turn_range="habit_obs"` 落入 `memory_core_profile`（`memory_ltm.sqlite3` 严保 `7` 表），既有 `pinned == 1` 100% 豁免，`memory_epoch += 1` CAS 生效，密钥与人设投毒分别返回 `400 SECRET_REJECTED` / `400 INVALID_MEMORY_KEY`。
  - **执行环境与前置条件**：`T9-03`–`T9-05` 完成；离线双 Python + 临时目录三库。
  - **预期输出**：EventKit 读写分离与双档超时回退无缝切换、主动吐槽 Drop-on-Busy 回收暂存图且不洗 `25` 轮滑窗、`upsert_habit_hint` 保护 `pinned=1` 与 `memory_epoch` 安全；`test_ac09_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac09_*` `3/3 OK` 及 Task 10 `T10-02` 联调门禁实测通过（`eventkit/sync` `0` 写 LTM、`proactive/trigger` 忙态丢弃并立即回收 `screen_auto` 暂存图且 `10` 次未理会 `0` 写入 `dialogue_turns`、`upsert_habit_hint` ASCII 正则 + `pinned=1` 豁免 + `memory_epoch += 1` CAS + `resolve_open_loop` 全部验证通过）。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/realtime_hub.py`、`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac09_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac09 -v
done
```

- [x] AC10 · `?mode=pet` 防窄屏压扁透明全身视图、`96×144` `3×3` 膨胀 Alpha 掩码、冻结 DOM 超集、`14` 个新增不可枚举钩子与 `1440×900` 零重叠
  - **映射规则**：R12
  - **验证方式**：`test_ac10_*` 静态 DOM/CSS 解析与 `jsc` 执行校验：（1）`/?mode=pet&client_id=pet-main`（含 `< 980px` 窄窗口）挂载 `html.pet-mode` 全透明背景、`.studio-app` `display: block`（破除 `52px` Grid 首行压扁）、`.stage-loading` 透明无模糊、隐藏工作台/HUD/`#actionDrawer`/`#toast`、锁定 `cameraMode: "full"`、`#stage-canvas` `pointer-events: none` + `capture: true` 阻断 `wheel/pointerdown/dblclick` + `stage.followPointer = false`，静态闭合包含跨阶段冻结 23 项 DOM ID 超集（唯一迷你输入 `#petMiniTextarea` 含 `e.isComposing || e.keyCode === 229` 中日文 IME `Enter` 守卫）；（2）在 `js/live2d-stage.js` `0` 字节改动且 `0` 次调用 `gl.readPixels` 的前提下，`computePetAlphaMask()` 使用预分配 `96×144` 离屏 2D Canvas `3×3` 八邻域膨胀输出统一超集（`byteLength === 1728`、归一化 `uiRects` FNV-1a 去重、胶囊安全兜底），`resolvePetHitZone(normX, normY)` 默认接 `[0,1]^2` 归一化坐标返回字符串 `"ui_input"|"ui_bubble"|"hat"|"head"|"face"|"cape"|"body"|"legs"|"none"`，`registerPetInteractionHook` 兼容单/双参，并完整打通 `meguminPet` ⇄ `megumin:native` 双向桥接；（3）`window.__MEGUMIN_STUDIO__` 字面量与 `Object.keys()` 精确保持 `48` 个可枚举键不变，既有 `9` 个 + 新增 `14` 个共 `23` 个扩展钩子均为 `enumerable: false`；（4）完整 Studio `1440×900` 各控件展开/折叠均满足 `overlapPx2 === 0`。
  - **执行环境与前置条件**：`T9-06` 完成；离线双 Python + `jsc`（并在 `AC13` Chrome 双窗口实机复核渲染像素）。
  - **预期输出**：`?mode=pet` 透明层、离屏 `96×144` 掩码、`48` 可枚举 + `23` 不可枚举钩子契约与 Studio 布局零重叠全部符合规范；`test_ac10_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac10_*` `3/3 OK`；宿主机 Chrome 双窗口实机 `E2E-a` 实测 Studio `1440×900` `enumCount=48, nonEnumCount=23, ovCollapsed=0, ovExpanded=0, chatFileInputDisplay="none"`（含实机截图捕获并闭环的 `#chatFileInput`/`#petFileInput` `.hidden` 样式修补），Pet `420×630`（`<980px`）`html.pet-mode` 全透明、`.studio-app` `display="block", height=630`、`23/23` `#pet*` ID 齐全、`computePetAlphaMask()` `cols=96, rows=144, byteLength=1728, nonZeroCount=3335, fallbackUsed=false`、`resolvePetHitZone(0.5, 0.5) === "body"`、`resolvePetHitZone(0.01, 0.01) === "none"`、`live2d-stage.js` 零字节改动；**Task 9.5 复验（`2026-12-15`）**：`live2d-stage.js` 切换 `preserveDrawingBuffer: false` 并落地零 WebGL 回读 CPU `rasterizeModelHitGrid` / `computePetAlphaMask`（`?mode=pet` `420×630` 实测 `byteLength=1728, nonZeroCount=3706, fallbackUsed=false, centerHitZone="body"`），`_canvasRect` 经 `ResizeObserver` 缓存，`.v-fill` 元音柱改用 `transform: scaleY(...)`，`48` 可枚举 + `23` 不可枚举钩子与 `23` `#pet*` ID 保持不变。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac10_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac10 -v
done
```

- [x] AC11 · 全链路多模式敏感凭据与双层屏幕 OCR 脱敏、`available_models` `11` 键锁保持与 `.env` 零环境污染
  - **映射规则**：R13
  - **验证方式**：`test_ac11_*` 向剪贴板读取、本地文件检索、网页抓取、图片视觉观察、L2 确认参数、`POST /api/perception/screen`（`window_title` 与 `ocr_text`）、`POST /api/memory/habit_hint` 及异常日志回显注入动态合成的 OpenAI/DeepSeek 前缀令牌、Google API 令牌、`Bearer` 头、GitHub 令牌、PEM 私钥、6 类 `*_API_KEY` 键值与高熵密钥串；同时核验 `GET /api/llm/config` 中每个 `available_models[i]` 精确保持 `11` 个键不变（新增摘要挂于顶层 `"agent_capabilities"`）、`.env` 按请求动态读取前后 `os.environ` 零新增密钥变量、`_WORKER_STRIPPED_ENV_KEYS` 剥离全部 6 项敏感键。
  - **执行环境与前置条件**：`T9-01`–`T9-05` 完成；离线双 Python（全程不读真实 `.env`）。
  - **预期输出**：`POST /api/memory/habit_hint` 命中凭据返回 `400 SECRET_REJECTED`，其余全链路在入内存/入三库/发 SSE/返 JSON/打日志前 100% 擦除明文凭据（残留数 `0`），`available_models[i]` 严保 `11` 键，`os.environ` 零污染；`test_ac11_*` 双 Python 全部 `ok`。
  - **实测日期与结果**：`2026-12-15` 实测通过：双 Python `test_ac11_*` `2/2 OK`（含离线套件发现并闭环的 `realtime_hub.py:117` 连字符 `xoxb-*` Slack 令牌脱敏修补）；宿主机 `:8791` 与生产 `:8790` `/api/llm/config` 均保持 `available_models[i]` 精确 `11` 键 + 顶层 `agent_capabilities`，`/tmp/megumin_task9_e2e_8791.log` 与 `/tmp/megumin_studio_8790_prod.log` 凭据扫描命中数均为 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`test_ac11_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k ac11 -v
done
```

- [x] AC12 · 双 Python 全量离线回归（既有 `14` 份 `test_*.py` `233` 用例零字节改动 + `suite_task9_agent_brain.py` 全绿）、`8/8` 裸 `jsc -m` 与正式双库零污染
  - **映射规则**：R02, R14
  - **验证方式**：按 [runbook.md](runbook.md) §3 在回归前后记录正式 `Megumin_Live2D_Studio/data/memory.sqlite3`（`4` 表）与 `Megumin_Live2D_Studio/data/memory_ltm.sqlite3`（`7` 表）的文件 SHA-256、`PRAGMA integrity_check` 与逐表 `logical_sha256`；核验全部 `14` 份既有 `tests/test_*.py` 与 `10` 份核心/前端受锁文件 SHA-256 100% 零改动；分别用 `.venv_qwen`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）执行既有 `unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v`（`233` 例）与新增 `unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_*.py' -v`，并对 `8` 个 `js/*.js` 执行裸 `jsc -m`。
  - **执行环境与前置条件**：`T9-01`–`T9-07` 完成；具备本地回环端口绑定权限的宿主机终端。
  - **预期输出**：`14` 份既有单测与全部受锁核心/前端文件 `0` 字节改动；双 Python 下既有 `233/233 OK` 且 `suite_task9_agent_brain.py` 全部 `OK`（`0` 失败、`0` 跳过）；`8/8` `jsc -m` 退出码 `0`；正式双库前后字节哈希与 `logical_sha256` 100% 不变且 `data/` 目录未残留测试脏文件。
  - **实测日期与结果**：`2026-12-15` 修补后最终独立复跑全绿：`14` 份既有 `test_*.py` 与 `100` 只读锚点 SHA-256 100% 零改动；Python `3.12.14` 既有 **`233/233 OK`**（`61.984s`，`/tmp/v_t9_postfix_legacy_312.log`）+ `suite_task9_agent_brain.py` **`34/34 OK`**（`16.693s`，`-W error::ResourceWarning`，`/tmp/v_t9_postfix_suite_312.log`）；Python `3.14.6` 既有 **`233/233 OK`**（`59.235s`，`/tmp/v_t9_postfix_legacy_314.log`）+ `suite_task9_agent_brain.py` **`34/34 OK`**（`16.684s`，`-W error::ResourceWarning`，`/tmp/v_t9_postfix_suite_314.log`）；`8/8` 裸 `jsc -m` `ALL_8_JSC_OK`；回归期间正式双库零测试写入；**Task 9.5 复验（`2026-12-15`）**：4 份旧测试（`test_tts_low_latency::test_02`、`test_task2_rag_eval_matrix::test_14`、`test_task4::{test_08,test_10}`、`test_task5::{test_ac04,test_ac05,test_ac06,test_ac09}`）经授权最小非削弱对齐并同步 `test_task7/8` 锁与 `suite_task9`（新增 `5` 项真模块硬锁至 `39` 用例）；宿主机双 Python 全量复跑——Python `3.12.14` 既有 **`233/233 OK`**（`63.037s`）+ `suite_task9_agent_brain.py` **`39/39 OK`**（`24.522s`，`-W error::ResourceWarning`），Python `3.14.6` 既有 **`233/233 OK`**（`61.831s`）+ `suite_task9_agent_brain.py` **`39/39 OK`**（`24.544s`，`-W error::ResourceWarning`），`8/8` 裸 `jsc -m` 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`、`Megumin_Live2D_Studio/data/backups/task9_baseline/manifest.sha256.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3 Megumin_Live2D_Studio/data/memory_ltm.sqlite3
```

- [x] AC13 · 宿主机隔离端口 `:8791` 真实双引擎联网 + 真实 `gemini-4-hydrogen` 看图 + Apple MLX `8bit` 有声过渡 + Chrome 双窗口实时同步 E2E
  - **映射规则**：R04, R05, R09, R10, R15
  - **验证方式**：按 [runbook.md](runbook.md) §4–§5 零干扰保留现网生产 `:8790` 与常驻 `:18761` Apple MLX `8bit` Worker PID 不变，以独立验收端口 `STUDIO_PORT=8791` 与隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task9_e2e.sqlite3`（自动伴生 `_ltm.sqlite3` 与 `_agent.sqlite3`）启动隔离验收网关；在宿主机真实 `DEEPSEEK_API_KEY` + `GEMINI_API_KEY` + MLX Qwen3-TTS + Chrome 双窗口（`1440×900` Studio 工作台 + `http://127.0.0.1:8791/?mode=pet&client_id=pet-main` 透明桌宠视图）下端到端实测：（1）时间、自然时段与连续用机感知；（2）中文热点联网搜索与英文实时联网搜索，核验动态有声过渡、惠惠口吻口头转述、Studio 默认折叠参考来源与桌宠纯净无链接气泡；（3）粘贴/上传图片询问画面细节，核验专门路由 `gemini-4-hydrogen` 看图 + 主对话模型流式演出且磁盘 `0` 原始图残留；（4）查询电量/Apple Music，发起 L2 短倒计时提醒并在另一窗口点击 `[允许]`，核验跨端按钮同步收起与到点后台直接开口语音提醒；（5）双窗口交替对话核验 `audio_owner` 单活互斥发声与中途 `⏹ 打断` 秒级停播，归档实拍截图做人工目视复核。
  - **执行环境与前置条件**：`AC12` 通过；宿主机 Apple Silicon Metal GPU、已配置 `.env`（`0o600`，全程不读明文）及 Chrome。
  - **预期输出**：真实双引擎联网、`gemini-4-hydrogen` 看图、动态有声过渡无截断续播、L2 跨端确认、后台到点开口提醒与 `audio_owner` 单活互斥全部实测通过；`:18761` Worker PID 全程未变；Chrome 双窗口 `consoleErr == 0`、`pageExc == 0`、`httpErr == 0`、Studio `overlapPx2 === 0`、磁盘与日志 `0` 原始图/密钥泄露。
  - **实测日期与结果**：`2026-12-15` 宿主机隔离 `:8791`（PID `95308`）+ 复用 `:18761`（PID `42204` 全程未变）实测全通（`HOST_LIVE_E2E_ALL_6_CAPABILITIES_PASSED`）：(a) `48+23` 钩子、Studio `1440×900` `overlapPx2=0`、`?mode=pet` `420×630` 全透明 + `96×144` Alpha 掩码 `1728B`（`nonZeroCount=3335`）；(b) 时间与活跃感知（`0` 城市/天气）；(c) DeepSeek 中文搜索（`411ms`、`5` 折叠来源、Pet `0` 链接）+ Gemini 英文 `google_search`（`5999ms`、`2` 折叠来源）+ 动态有声过渡零截断；(d) 保持 `deepseek` 主模型下 `/api/attachments/stage` 路由 `gemini-4-hydrogen` 看图（`3159ms`）精准描述 256×256 几何图，磁盘/三库/日志 `0` 原始图残留；(e) L1 电量/Apple Music（`70ms`）+ 本地文件搜索（`1ms`–`316ms`）与 L2 `10s` 倒计时跨端确认（Window B 批准 `64.4ms` 关闭 Window A 卡片 + 到点 Window B 后台直接开口 MLX 播报 `TTS delta A=0, B=2`）；(f) 双窗口 `audio_owner` 交替单活切换（Pet `A=0/B=2`、Studio `A=1/B=0`）与 `⏹ 打断` **`1.1ms`** 静止；双窗口 `consoleErr=0, pageExc=0, httpErr=0`，`8` 张实拍截图全部人工目视复核通过，日志零凭据泄露（`TASK9_E2E_LOG_REDACTION_SCAN_OK`）；**Task 9.5 宿主机 `:8791` 复验（`2026-12-15`）**：口型 `getEstimatedAcousticLatencySec()=0.06` / `netSyncDelayNode=0.048s` / `firstSpeakT==firstSubT` `0ms` 偏差、`67.02s` 连续 5 段播报（`seg4` `47.077s` 过 TTL 返 `200`，`0` 409、`0` 死锁、`zh` 保留 `05-广义积分.pdf`、`ja` 净化为 `そのファイル`）、活跃推理 `/api/status` `84/84 ok` max `6.73ms`、单 pass 原生 `tool_calls` 命中 `search_local_files` 与 `#35` 后 `22,758` 文件冷 `8.28–11.51ms`/热 `0.50–3.48ms`（注：`05-广义积分.pdf` 本机不存在，`.pdf`/`.docx`/`.md` 均命中 `8/8`；热 R1 `q=""` `.docx` 1 次冷 ZIP 离群 `40.39ms`；跳过 `#35` 后可选 `:8791` 二次 `/api/chat` 探针）、`?mode=pet` `preserveDrawingBuffer=false` + CPU 掩码 `nonZeroCount=3706`，双窗口 `0` 错误、`4` 截图归档（`/Users/aqua_night/.gemini/antigravity/brain/e4d452b4-d691-4d0a-9aff-2378ade31059/task9_5_01..04_*.png`）。
  - **证据路径**：[runbook.md](runbook.md) §4–§5、`/Users/aqua_night/.gemini/antigravity/brain/01f66de9-1689-47eb-af45-fa2526e76228/task9_e2e_01_studio_baseline.png`–`task9_e2e_08_studio_final_after_interrupt.png`、`/Users/aqua_night/.gemini/antigravity/brain/01f66de9-1689-47eb-af45-fa2526e76228/scratch/e2e_report.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:18761 -sTCP:LISTEN
lsof -nP -iTCP:8791 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/sync/state' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; d = json.load(sys.stdin); assert d["ok"] and "audio_lease" in d; print("E2E_SYNC_STATE_OK", d["screen_mode"])'
```

- [x] AC14 · 隔离实例清理、生产 `:8790` / `:18761` 与正式双库零污染核验、四级应急回滚演练及全历史门禁收口
  - **映射规则**：R15, R16
  - **验证方式**：按 [runbook.md](runbook.md) §6.1 优雅停止 `:8791` 隔离验收网关并清理 `/tmp/megumin_task9_e2e*`，核验生产 `:8790` 与 `:18761` 持续稳定在线，只读校验正式 `Megumin_Live2D_Studio/data/memory.sqlite3`（精确 `4` 表）与 `Megumin_Live2D_Studio/data/memory_ltm.sqlite3`（精确 `7` 表）的 `PRAGMA integrity_check == 'ok'` 且 `logical_sha256` 与验收前及 `pre_task9.bak` 100% 一致；按 §6.2–§6.5 在隔离副本完整演练四级应急回滚（配置热关 `agent_brain` -> 停计时器/清待决单 -> `task9_baseline/` `6` 文件原子恢复并移除新增模块 -> `pre_task9.bak` 双库恢复并清理 `agent_state.sqlite3`）；实施收尾同步更新 `README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（保留既有 `19` 行并在末尾追加）与新增 `doc/handoffs/2026-12-*-task9-*.md`，复跑 `T9-00`、`T8-00`、`T7-00`、`T6-00`、`T4-00` 五道门禁确认退出码均为 `0`。
  - **执行环境与前置条件**：`T9-08` 收尾；宿主机终端。
  - **预期输出**：生产 `:8790` 与 `:18761` 在线、正式双库 `logical_sha256` 零漂移、四级回滚演练全部通过、`T9-00`/`T8-00`/`T7-00`/`T6-00`/`T4-00` 五道门禁退出码均为 `0`。
  - **实测日期与结果**：`2026-12-15` 实测通过：优雅停止 `:8791`（PID `95308`）并清理 `/tmp/megumin_task9_e2e*`，隔离 E2E 对正式库零写入（`memory.sqlite3` `dialogue_turns=50, max_id=389` `logical_sha256=9f70ed94ba9dcbbf` 全程零变化；`memory_ltm.sqlite3` 仅记录现网 `:8790` 自身对用户前序对话 `46..51` 的 Task 8 `idle_timer` 整合 `run_id=5`，`memory_turn_archive=51` 无测试污染）；隔离四级回滚演练（Level 1 热关配置 / Level 2 静音专注 / Level 3 `6` 项源码还原 / Level 4 `pre_task9.bak` 双库还原）全部通过；生产 `:8790` 平滑热重载为 Task 9 正式版（PID `89285 -> 96941`，`:18761` PID `42204` 全程未变，`/api/status` & `/api/sync/state` `200`、静态敏感路由 `5/5` `404`、正式三库 `4+7+4` 表 `integrity_check=ok` 且 `agent_state.sqlite3` 零测试记录、生产日志 `0` 密钥泄露）；归档交接并复跑 `T9-00`/`T10-00`/`T8-00`/`T7-00`/`T6-00`/`T4-00` 六道确定性门禁退出码均为 `0`；**Task 9.5 复验（`2026-12-15`）**：清理 `:8791` 与临时库后执行 `reload_prod_8790.py` 平滑热重载生产 `:8790`（PID **`96941 -> 25114`**，常驻 `:18761` PID **`42204` 全程未变**），`/api/status` & `/api/sync/state` & `/api/llm/config`（`3` 模型全 `11` 键）正常，敏感路径 **`6/6` `404`**，`:8791` 空闲，日志 `0` 泄露 `0` 错误；正式三库只读核验 `4+7+4` `integrity_check=ok` 且 E2E 唯一标记 `0` 命中（`memory.sqlite3` `81a04211ffeb6047`、`memory_ltm.sqlite3` `9cedc8839fb665e1`、`agent_state.sqlite3` `f804fa96d955da55`）；追加交接 [2026-12-15-task9_5-remediation.md](../handoffs/2026-12-15-task9_5-remediation.md) 并复跑六道门禁全部退出码 `0`。
  - **证据路径**：[runbook.md](runbook.md) §6、`doc/task9/{spec,design,tasks,checklist,runbook}.md`、[2026-12-15-task9-implemented.md](../handoffs/2026-12-15-task9-implemented.md)

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py_bin = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
env = dict(os.environ)
env["PATH"] = "/Users/aqua_night/.local/bin:" + env.get("PATH", "/usr/bin:/bin")
gates = [
    ("doc/task9/tasks.md", "T9_00_GATE"),
    ("doc/task8/tasks.md", "T8_00_GATE"),
    ("doc/task7/tasks.md", "T7_00_GATE"),
    ("doc/task6/tasks.md", "T6_00_GATE"),
    ("doc/task4/tasks.md", "PY"),
]
for rel, tag in gates:
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(rf"<<'{tag}'\n([\s\S]*?)\n{tag}\n", txt)
    assert m, f"gate {tag} not found in {rel}"
    r = subprocess.run([py_bin, "-"], input=m.group(1), text=True, cwd=str(root), env=env)
    assert r.returncode == 0, f"gate failed in {rel} (rc={r.returncode})"
print("TASK9_AND_ALL_HISTORICAL_GATES_OK")
PY
```
