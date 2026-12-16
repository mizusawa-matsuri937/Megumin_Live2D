# Task 9：惠惠智能体大脑升级、双引擎联网/多模态看图、L1/L2 工具箱、动态有声过渡与多端实时同步底座 执行阶段

本文件按可独立复核的小粒度工程阶段拆分 Task 9，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座见 [project-config.md](../project-config.md)，前序已验收基线见 [doc/task8/tasks.md](../task8/tasks.md) 与实施交接 [2026-12-14-task8-implemented.md](../handoffs/2026-12-14-task8-implemented.md)）。当前为**实施与全链路在线验收闭环态（`2026-12-15`）**：全部 `9` 阶段 `T9-00`–`T9-08` 与 [checklist.md](checklist.md) 中 `15` 项验收标准 `AC00`–`AC14` 均已实测通过并勾选；生产 `:8790` 已平滑热重载为 Task 9.5 正式版（PID `25114`，由 Task 9 初始版 `96941` 升级；详述见 [2026-12-15-task9_5-remediation.md](../handoffs/2026-12-15-task9_5-remediation.md)），独立常驻 `:18761` Apple MLX `8bit` Worker（PID `42204`）全程未重启且正式三库零 E2E 污染。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律带 `--noproxy 127.0.0.1`；严禁读取或回显 `Megumin_Live2D_Studio/.env` 及任何明文密钥字面量；严禁改动 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)、[rag_retriever.py](../../Megumin_Live2D_Studio/rag_retriever.py)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[emotion_map.json](../../Megumin_Live2D_Studio/config/emotion_map.json)、[.env.example](../../Megumin_Live2D_Studio/.env.example)、[start.sh](../../Megumin_Live2D_Studio/start.sh)、`7` 个受锁 `js/*.js`（含 SHA-256 受锁的 `live2d-stage.js` 与 `tts-audio-bus.js`）、全部 `14` 份既有 `tests/test_*.py`（`233` 用例）、`classified/Megumin/` `14` 套已验收模型、`tools/task6/`、`doc/task1`–`doc/task8` 及既有 `19` 份历史交接；`Megumin_Live2D_Studio/js/` 严格维持 `8` 个纯 ESM 模块（`8 -> 8`），`index.html` 与 `js/*.js` 全文（含注释）零危险 HTML 写入或动态执行禁用词，`window.__MEGUMIN_STUDIO__` 字面量严格保持既有 `48` 个可枚举键不变（新增 `14` 个桥接钩子通过 `Object.defineProperties(..., { enumerable: false })` 挂载）；第三伴生库统一经 `resolve_agent_db_path(cfg.memory_db_path)` 派生为 `data/agent_state.sqlite3`（精确 `4` 表 WAL，使正式 `data/memory.sqlite3` 永久保持精确 `4` 表、`data/memory_ltm.sqlite3` 永久保持精确 `7` 表）；新建模块 `agent_brain.py`、`realtime_hub.py` 与独立测试套件 `tests/suite_task9_agent_brain.py` 统一经 `importlib.import_module` 接入；未经用户明确授权严禁执行 `git commit` / `git push`（当前基线 `HEAD` 锚定 `1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc`）。

- [x] T9-00 五文件方案、跨阶段冻结契约对齐、`233` 单测六重硬锁锁定与 `AC00` 确定性只读门禁（计划文件规范 / `AC00`）
  - 目标：`doc/task9/{spec,design,tasks,checklist,runbook}.md` 五份方案文档落盘并达成 `R01..R16 <-> AC00..AC14 <-> T9-00..T9-08` 双向零孤儿覆盖；与 Task 10 完成 `18` 类 SSE 事件、`audio_owner` 单活租约、`12MB` 内存图片暂存、L2 两段无锁 `90s` CAS 确认、单锁 `:18761` 独立预取槽位、EventKit 双向桥接、`P0..P3` 四级仲裁主动吐槽（`120s` 按需缝合）、`upsert_habit_hint` 与 `?mode=pet` `96×144` 离屏 Canvas Alpha 掩码 / `14` 个不可枚举钩子的零分叉冻结；[checklist.md](checklist.md) 与 [spec.md](spec.md) 的 `AC00..AC14` 1:1 同序、`Rule` 列逐字一致且规划期全部 `15` 项均保持 `- [ ]` 未勾选；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`3.12.14` 与 `3.14.6`）`-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`json.loads`、内存 SQLite DDL 执行与 Mermaid 语法门禁；锁定 `100` 处只读文件 SHA-256 锚点（`70` 项 Task 8 历史锚点 + `doc/task8/*` `5` 文件 + Task 8 交接 + `10` 份受锁 Studio 核心与前端模块 + `14` 份既有 `tests/test_*.py`）、`19` 条历史交接索引行、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、`56` 个 Studio 受控文件树摘要、规划期入口文档以及 `git rev-list --count 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD == 0`。
  - 相关文件：`doc/task9/{spec,design,tasks,checklist,runbook}.md`。
  - 覆盖规则与 AC：R01, R16 / AC00。
  - 当前状态：`2026-12-15` 已完成：五文件方案对齐跨阶段冻结契约落盘，规划期与实施收口复跑下方 `T9_00_GATE` 及历史 `T10-00` / `T8-00` / `T7-00` / `T6-00` / `T4-00` 六道只读门禁全部退出码 `0`（`phase=implementation`、`readonly_anchors=100`、`handoff_rows=19`、`models=14`、`backups=10`、`unchecked_acs=0`、`git_new_commits=0`）。
  - 复核命令（全程只读；预期末行 `T9_00_AC00_PLAN_GATE_OK ...`、退出码 `0`；规划期 `phase=planning`，`T9-01` 创建 `task9_baseline/` 后自动切换 `phase=implementation` 并校验 `6` 项 `0o444` `.bak` 及 `pre_task9` 双库热备）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T9_00_GATE'
import hashlib, json, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
cls_root = root / "classified/Megumin"
docs = [f"doc/task9/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
venv_py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
host_py = "/Users/aqua_night/.local/bin/python3"
assert pathlib.Path(venv_py).is_file(), f"missing venv python: {venv_py}"
assert pathlib.Path(host_py).is_file(), f"missing host python 3.14: {host_py}"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

bt1 = chr(96)
bt3 = bt1 * 3
unrun = "计划，" + "未执行"
fence_re = re.compile("^(" + bt3 + bt1 + r"?)([A-Za-z0-9_-]*)[ \t]*\n([\s\S]*?)^\1[ \t]*$", re.M)
inline_re = re.compile(bt1 + "([^" + bt1 + r"\n]+)" + bt1)
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
heredoc_re = re.compile(r"<<-?'?([A-Za-z_][A-Za-z0-9_]*)'?[^\n]*\n([\s\S]*?)\n\1[ \t]*(?:\n|$)")
pyc_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'")
ph_re = re.compile(r"\b(?:" + "|".join(["TO" + "DO", "TB" + "D", "XX" + "X", "FIX" + "ME"]) + r")\b|<" + "placeholder", re.I)
tmpl_re = re.compile(r"\{\{\s*[A-Za-z_][A-Za-z0-9_.-]*\s*\}\}")
sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
ai_re = re.compile(r"(?<![A-Za-z0-9_])AI" + r"za[0-9A-Za-z\-_]{20,}")
kv_re = re.compile(r"\b(?:DEEPSEEK|GEMINI|GOOGLE|OPENAI|LLM)" + r"_API_KEY\s*=\s*['\"]?[A-Za-z0-9._-]{8,}")
br_re = re.compile(r"Authorization:\s*Bearer\s+(?!<)[A-Za-z0-9._-]{16,}", re.I)
unsafe_dom_tokens = (
    "inner" + "HTML",
    "outer" + "HTML",
    "insertAdjacent" + "HTML",
    "createContextual" + "Fragment",
    "document." + "write(",
    "ev" + "al(",
    "new " + "Function(",
)
counts = {"bash": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0}
py_batch = []

def strip_fences(txt):
    return fence_re.sub("", txt)

def check_js_code(js_src, where):
    for bad_tok in unsafe_dom_tokens:
        assert bad_tok not in js_src, f"unsafe DOM/eval token in {where}: {bad_tok}"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=True) as tf:
        tf.write(js_src)
        tf.flush()
        probe = (
            "try { checkSyntax("
            + json.dumps(tf.name)
            + "); } catch (e1) { checkModuleSyntax("
            + json.dumps(js_src)
            + "); }"
        )
        r = subprocess.run([jsc_bin, "-e", probe], text=True, capture_output=True)
        assert r.returncode == 0, f"jsc syntax failed in {where}: {r.stdout.strip()} {r.stderr.strip()}"

for rel in docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"missing or empty {rel}"
    txt = p.read_text(encoding="utf-8")
    prose = inline_re.sub("", strip_fences(txt))
    assert not tmpl_re.search(txt), f"template braces in {rel}"
    assert not ph_re.search(prose), f"placeholder in {rel}"
    assert not sk_re.search(txt) and not ai_re.search(txt) and not kv_re.search(txt) and not br_re.search(txt), f"secret-like literal in {rel}"
    for target in link_re.findall(prose):
        t = target.strip().split()[0].split("#", 1)[0]
        if t and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", t):
            assert (p.parent / t).resolve().exists(), f"broken link {rel}: {target}"
    for idx, m in enumerate(fence_re.finditer(txt), 1):
        lang, body = (m.group(2) or "").strip().lower(), m.group(3)
        where = f"{rel}#block{idx}({lang})"
        if lang in ("bash", "sh", "zsh"):
            counts["bash"] += 1
            active = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            assert active and (
                active[0] == "cd /Users/aqua_night/codex_project/Megumin_Live2D"
                or active[0].startswith("cd /Users/aqua_night/codex_project/Megumin_Live2D ")
            ), f"bash must start with workspace cd in {where}"
            r = subprocess.run(["/bin/zsh", "-o", "BANG_HIST", "-o", "NOMATCH", "-n"], input=body, text=True, capture_output=True)
            assert r.returncode == 0, f"zsh -n failed in {where}: {r.stderr.strip()}"
            shell_only = heredoc_re.sub("HEREDOC", body)
            for ln in shell_only.splitlines():
                sln = ln.strip()
                if not sln or sln.startswith("#"):
                    continue
                if re.search(r"\bcurl\b", sln) and ("127.0.0.1" in sln or "localhost" in sln):
                    assert "--noproxy 127.0.0.1" in sln, f"loopback curl without --noproxy 127.0.0.1 in {where}: {sln}"
            assert not re.search(r"\$" + r"T\b", shell_only), f"dollar-T shorthand in {where}"
            for tag, hbody in heredoc_re.findall(body):
                up_tag = tag.upper()
                if "PY" in up_tag or "GATE" in up_tag:
                    py_batch.append((f"{where}:{tag}", hbody))
                    counts["python"] += 1
                elif "JS" in up_tag or "MJS" in up_tag:
                    counts["js"] += 1
                    check_js_code(hbody, f"{where}:{tag}")
            for c_idx, py_c in enumerate(pyc_re.findall(shell_only), 1):
                py_batch.append((f"{where}:pyc{c_idx}", py_c))
                counts["python"] += 1
        elif lang in ("python", "py"):
            py_batch.append((where, body))
            counts["python"] += 1
        elif lang in ("js", "javascript", "mjs"):
            counts["js"] += 1
            check_js_code(body, where)
        elif lang == "json":
            counts["json"] += 1
            json.loads(body)
        elif lang == "sql":
            counts["sql"] += 1
            conn = sqlite3.connect(":memory:")
            try:
                conn.executescript(body)
            finally:
                conn.close()
        elif lang == "mermaid":
            counts["mermaid"] += 1
            mlines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
            assert mlines, f"empty mermaid in {where}"
            head = mlines[0].split()[0]
            assert head in ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram", "xychart-beta"), f"unsupported mermaid type {head} in {where}"
            assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", body), f"html tag in mermaid {where}"
        else:
            assert lang in ("", "text", "plaintext", "html", "css", "markdown", "md"), f"unchecked fence language {lang!r} in {where}"
            if lang == "html":
                for bad_tok in unsafe_dom_tokens:
                    assert bad_tok not in body, f"unsafe DOM/eval token in {where}: {bad_tok}"

driver = (
    "import ast, json, sys\n"
    "items = json.loads(sys.stdin.read())\n"
    "for name, code in items:\n"
    "    compile(ast.parse(code, filename=name), name, 'exec')\n"
)
for exe in (venv_py, host_py):
    r = subprocess.run([exe, "-W", "error::SyntaxWarning", "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr.strip()}"

spec = strip_fences((root / "doc/task9/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 sections mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 17)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC table header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 15)]
assert [a for a, _ in ac_rows] == exp_acs, f"AC order mismatch {ac_rows}"
assert ac_rows[0][1].strip() == "计划文件规范", f"AC00 rule column mismatch: {ac_rows[0]}"
spec_map = {a: re.findall(r"R\d{2}", c) for a, c in ac_rows[1:]}
locked_map = {
    "AC01": ["R01", "R02"],
    "AC02": ["R03"],
    "AC03": ["R04"],
    "AC04": ["R05"],
    "AC05": ["R06"],
    "AC06": ["R07", "R08"],
    "AC07": ["R09"],
    "AC08": ["R10"],
    "AC09": ["R11"],
    "AC10": ["R12"],
    "AC11": ["R13"],
    "AC12": ["R02", "R14"],
    "AC13": ["R04", "R05", "R09", "R10", "R15"],
    "AC14": ["R15", "R16"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted from board #11 lock: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "orphan rules not covered by AC01..AC14"

design = (root / "doc/task9/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T9-{i:02d}" for i in range(0, 9)]
req_design_tokens = [
    "已核实", "默认设计值", "估算值",
    "agent_brain.py", "realtime_hub.py", "suite_task9_agent_brain.py",
    "agent_state.sqlite3", "resolve_agent_db_path", "task9_baseline",
    "agent_timers", "agent_todos", "agent_l2_confirmations", "agent_runtime_meta",
    "upsert_habit_hint", "/api/events/stream", "/api/attachments/stage",
    "/api/tools/confirm", "/api/sync/state", "/api/sync/lease", "/api/sync/activity",
    "/api/perception/screen", "/api/perception/screen_frame", "/api/proactive/trigger",
    "/api/bridge/eventkit/sync", "/api/bridge/eventkit/callback", "/api/memory/habit_hint",
    "gemini-4-hydrogen", "google_search", "/v1/tools/search", "/v1/tools/fetch",
    "Object.defineProperties", "_transitionSeg0Prefetch",
    "getAgentBrainState", "stageImageAttachment", "submitToolConfirmation",
    "getTimersState", "createOrUpdateTimer", "getSyncState", "acquireAudioLease",
    "getPetModeState", "setPetMiniInputVisible", "computePetAlphaMask",
    "setPetFocusMuteMode", "resolvePetHitZone", "registerPetInteractionHook", "sendPetProactiveReply",
]
for tok in exp_rules + exp_acs + exp_tasks:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design.md missing ID {tok}"
for tok in req_design_tokens:
    assert tok in design, f"design.md missing required contract token {tok}"

bdir = studio / "data/backups/task9_baseline"
snap9_main = studio / "data/backups/memory.sqlite3.pre_task9.bak"
snap9_ltm = studio / "data/backups/memory_ltm.sqlite3.pre_task9.bak"
phase = "implementation" if bdir.exists() else "planning"

tasks_raw = (root / "doc/task9/tasks.md").read_text(encoding="utf-8")
tasks = strip_fences(tasks_raw)
rows = re.findall(r"^- \[([ xX])\] (T9-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order mismatch {rows}"
locked_cov = {
    "T9-00": ({"R01", "R16"}, {"AC00"}),
    "T9-01": ({"R01", "R02", "R13"}, {"AC01", "AC11"}),
    "T9-02": ({"R03", "R04", "R05", "R13"}, {"AC02", "AC03", "AC04", "AC11"}),
    "T9-03": ({"R06", "R07", "R11", "R13"}, {"AC05", "AC06", "AC09", "AC11"}),
    "T9-04": ({"R08", "R10", "R11"}, {"AC06", "AC08", "AC09"}),
    "T9-05": ({"R07", "R09", "R10", "R11"}, {"AC06", "AC07", "AC08", "AC09"}),
    "T9-06": ({"R04", "R05", "R07", "R09", "R10", "R12"}, {"AC03", "AC04", "AC06", "AC07", "AC08", "AC10"}),
    "T9-07": ({"R02", "R14"}, {"AC12"}),
    "T9-08": ({"R04", "R05", "R09", "R10", "R15", "R16"}, {"AC13", "AC14"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T9-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T9-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs exactly one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got} != {locked_cov[sid]}"
    if sid == "T9-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert t00_checked, "T9-00 must be checked after planning gate self-check"
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "T9-01..T9-08 must cover R01..R16 and AC01..AC14"

chk_raw = (root / "doc/task9/checklist.md").read_text(encoding="utf-8")
chk_blocks_raw = [b for b in re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk_raw, flags=re.M) if re.match(r"^- \[[ xX]\] AC\d{2}\b", b)]
assert len(chk_blocks_raw) == len(exp_acs), f"checklist raw block count {len(chk_blocks_raw)}"
for b_raw in chk_blocks_raw:
    aid_raw = re.match(r"^- \[[ xX]\] (AC\d{2})\b", b_raw).group(1)
    assert re.search("^" + bt3 + r"bash[ \t]*$", b_raw, re.M), f"{aid_raw} missing runnable bash fence"

chk = strip_fences(chk_raw)
crow = re.findall(r"^- \[([ xX])\] (AC\d{2})\b", chk, re.M)
assert [a for _, a in crow] == exp_acs, f"checklist order mismatch {crow}"
checked_acs = []
for blk in re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (AC\d{2})\b", blk)
    if not m:
        continue
    mark, aid = m.group(1).lower(), m.group(2)
    for field in ("映射规则", "验证方式", "执行环境与前置条件", "预期输出", "实测日期与结果", "证据路径"):
        assert f"**{field}**：" in blk, f"{aid} missing field {field}"
    assert (unrun in blk) == (mark == " "), f"{aid} lifecycle mismatch"
    mapped = re.search(r"\*\*映射规则\*\*：([^\n]+)", blk).group(1)
    if aid == "AC00":
        assert "计划文件规范" in mapped, "AC00 must map to 计划文件规范"
    else:
        assert re.findall(r"R\d{2}", mapped) == spec_map[aid], f"{aid} rules differ from spec: {mapped}"
    if mark == "x":
        checked_acs.append(aid)

# 100 immutable readonly anchors = 70 Task 8 anchors + 5 doc/task8/* + 1 Task 8 handoff + 10 locked Studio/JS files + 14 existing test_*.py
anchors = {
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_01.motion3.json": "30b6dffda6bc8230ea77e99be0cb528b67439961e1777e5d04ee4a0d0f6d0e01",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_02.motion3.json": "69e31225952a2d9be25103503cbb56702ba59debcedbe1feb93099066e19ede6",
    "doc/handoffs/2026-12-10-baseline-to-task1.md": "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158",
    "doc/handoffs/2026-12-10-task1-deepseek-live-verified.md": "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754",
    "doc/handoffs/2026-12-10-task1-flexible-length-emotions.md": "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46",
    "doc/handoffs/2026-12-10-task1-implemented.md": "f94a6e91b4dd1d9e6c386f0b166c17f41d556f6b593cda9b4d0db49058788ba1",
    "doc/handoffs/2026-12-10-task1-plan-finalized.md": "f5340186811e5428f6c78fbf7c5e40aa5ef74a0ece3bd524e2c95edfcd2a0e53",
    "doc/handoffs/2026-12-10-task2-implemented.md": "1a186c5d9cac37cc2a37873d788ac62a343f12fe1aa1f4c379269c10a25053c6",
    "doc/handoffs/2026-12-10-task2-oos-polish.md": "471ce3ac1b4712654974b202f0af3715621d46ea15568975f8e4d87c20400523",
    "doc/handoffs/2026-12-10-task2-plan-finalized.md": "2923fe3733334a1407ac2ff72930e5a696ef7734b5dd84347313225d72e75930",
    "doc/handoffs/2026-12-10-task2-rag-and-edge-hardening.md": "153cbb38849b061fde1ab725aff0cb07aa133f6c3a2eaf0465789fecae324355",
    "doc/handoffs/2026-12-12-task3-implemented.md": "0826ebcede326fe6b261942d1c4ce3cc2bb37ddbb17016705d2af5c517fb4b03",
    "doc/handoffs/2026-12-12-task3-rework-and-fast-tts.md": "7baf1f0d5d1d255ad1a04c157e2045e5192d028ab2584040874b889d576911b9",
    "doc/handoffs/2026-12-12-task4-implemented.md": "5fb0a802f3b55ee3ae537524083b86173106ff66e0bc59d0c7f023e7723688d1",
    "doc/handoffs/2026-12-12-task4-plan-finalized.md": "08c609be623d7974658b6575e76dc87e228e07082728be1dc38c5adaa46bd47d",
    "doc/megumin_persona/01_character_psychology_and_anti_ooc.md": "55b4a25a47e71b7da5866620fa0eec803b65e1b40a34e2424841add6aa8f02f3",
    "doc/megumin_persona/02_speech_patterns_chants_and_ja_localization.md": "96e7f6481f663357cb4f28b6fa428dccaef48ce1ab9b3107bbdd0c05ba9c0a48",
    "doc/megumin_persona/03_emotion_triggers_and_choreography.md": "1efdea6b5632779bf0ced315044557935580eb0cdfe35df9287f844f06ed4507",
    "doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md": "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e",
    "doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md": "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef",
    "doc/megumin_persona/06_persona_upgrade_draft_and_rag_plan.md": "cfa95e7c6ec6fa4f09c3e15807a37e081d814370d143417c1ff177bb58d84798",
    "doc/task1/checklist.md": "77eb95a84dfad2702feb8cb97e0f30cce8dc8b22cd8b65ddfc4d95f7a2c8c88a",
    "doc/task1/design.md": "ba1cd0d7ca19a3143ba2e98e51f50c375567cc186c1fe82605421e5bfcb697ee",
    "doc/task1/runbook.md": "fc0b5ee20e088d06ae582539dc18069b1caf055286cfd65ce816b0d74494e444",
    "doc/task1/spec.md": "6e9d799b9a043ac7089f41a96a85c00edc212eda87a7da2efca1f5971b20b197",
    "doc/task1/tasks.md": "27ff4f0110bf662a883ea1c3da71aefeb9bb893ced8a5262fff7ae66acc372d3",
    "doc/task2/checklist.md": "062d5b67b3c623dad29835e3c83af3991dcf72d106c7aea3d2d69a2f71ffbe8e",
    "doc/task2/design.md": "455f2c731494b45cb787335b0fd637fa1f87b225f64e8afdfdabf526148fb24e",
    "doc/task2/runbook.md": "352d88becefb20c2e5619d11f2a667afb6796812d01b37092b2bcc88c94027a6",
    "doc/task2/spec.md": "33ea92e969a52a5bed525935a59403f99b18d30097da6411ebc88b496f8a00ef",
    "doc/task2/tasks.md": "7d4acc52673c1bc2a388732d81a7ea35e1604c088a5343f3b648877d1ab60a7b",
    "doc/task3/checklist.md": "90014727d595f22add420fde2c4bd610e90870b8f641db00c882593a5d9a85c4",
    "doc/task3/design.md": "febf9e7ff0496a4d1a9452da83bfe13b15371e13663cd298caeac223e6e8cf57",
    "doc/task3/runbook.md": "54da2e6603ac3a6e4b602fdcbf1921a3c58e4bb3a0ff92aa91c62d0a67120f10",
    "doc/task3/spec.md": "897b9dd96a9b25c20ad8a8cbab4a221f10ef50a7ba650bb17c4b1471c089c012",
    "doc/task3/tasks.md": "3439172f7512cdafc07dff7415aea561b009013f47b8fd3715197bf9c26e226c",
    "doc/task4/checklist.md": "cfb6106d6a2ea9b287e5e8ff1b04761999cb0649aff0b83e2ffd7a3fcf905b1b",
    "doc/task4/design.md": "17438eaa739c3c9a0af87b936b7f5ec77cf2bf0548a0f21b0b5af77a8f65f15a",
    "doc/task4/runbook.md": "92e04469a4d07d7a4b64b769c4a2db5e1e6c69abb012ab00bff986391dee572f",
    "doc/task4/spec.md": "c7c21d121e0db5c1869c666e9123b8bb994a8ce4b136d2dc9e28d0b07bb14049",
    "doc/task4/tasks.md": "58e5e195de8517bd837002957335e0ea3e1b44c4c11ff14c0d89f5dcfa353234",
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
    "doc/handoffs/2026-12-12-task5-implemented.md": "a3a8c2fbd881e0e2df39a83b571c6bec55739bec9fc5adf64e0c2ee118d7b16f",
    "doc/task5/spec.md": "451ab9844cc14402816312272e5f78878408f7d6f89e7be1220a767b33e38fe4",
    "doc/task5/design.md": "328f9fa3330b44f382ce538a8a337281dde899d7e044d419a294840eed5caf49",
    "doc/task5/tasks.md": "9ca54759bc7650734fd8df968928e54703fd873091165009c8833cf601c5126f",
    "doc/task5/checklist.md": "f2a3b8eb9809debeb27666c130ca7b03a372cf6eb307f9e7bec4f83e76d835b8",
    "doc/task5/runbook.md": "e57c06e10aa0f2766b71ffa06483982c804340e8d756e69b128f1b6cd7eae8d9",
    "doc/task6/spec.md": "8f68ba063af3812bdf266a239e4190ed6c1674671ca39768f4569d79d2937597",
    "doc/task6/design.md": "0aac2d8dd888ceea7f2a635b72d95ca2aff0980330f6795fef6c0a0674d96913",
    "doc/task6/tasks.md": "66cf146584e2d4d940dd3ff062961d7d4201298a5fe8b3a4143990dfbb4e6e74",
    "doc/task6/checklist.md": "9469217d96bf31e928fdd5551d70ba3e2d3baee7f1b1b03721cd0253890a2705",
    "doc/task6/runbook.md": "7e15bbad9b0a1a655740294674989490cd791edade681313885ba5d06dd4a64c",
    "doc/handoffs/2026-12-12-task6-plan-finalized.md": "4a412b18da2ee99185638e448a4edf10bbf56a7a897022e313d8a9cfbfcd2b0d",
    "doc/handoffs/2026-12-13-task6-implemented.md": "fb1c299be4dbec00902f7e16db8b5f877636a0b92cc5dad77fe62fa754688fcf",
    "doc/task7/spec.md": "73e41be4cad9cf1fa93e8a58a972d380f164642ffe420d93e51c69e9dc70a7f9",
    "doc/task7/design.md": "98cd659613dfe82d54f420a477322f0d3087937cb6ddad28e67e1a699863b176",
    "doc/task7/tasks.md": "adc1e0f992f63123e269d8350abf04cc3c75d57945481865b8bbf04c46e1827c",
    "doc/task7/checklist.md": "e4ce5bc19e2d833b24cf6bbfafd0e7357e596a2d72f7ffd34f17f725681520c8",
    "doc/task7/runbook.md": "17a7b9e5f701daef2722779a68ac26d64348b283a1aaea31a47722991bdb85c5",
    "doc/handoffs/2026-12-13-task7-plan-finalized.md": "4f3554c5df3aa8ac8267d148fea2054604001d60f303c69920be20b336165759",
    "doc/handoffs/2026-12-13-task7-implemented.md": "f249b36ad7e3915e5f28abe822190a6644d874cefc63e84cce67553fe1ea2cac",
    "doc/task8/spec.md": "33979b7c7b614e6a72681935bb3abbfa06e3ab60e04a6269ffe7dfc3f34e87ca",
    "doc/task8/design.md": "ef8d92955566883e10cfa75456c437ee841a2945033259eb29b842ca3f506822",
    "doc/task8/tasks.md": "6f1a13e63098c2b5ca8d493b0ebee538738610f28690975739fab9ed355721a1",
    "doc/task8/checklist.md": "578e43b3833276dedd0e772abba1c17ed7951c0cb59881aea39f748e08f598cb",
    "doc/task8/runbook.md": "98324af4789e64df82872667dd6ccb11460d53d763e8b59f057f6768059537d2",
    "doc/handoffs/2026-12-14-task8-implemented.md": "346e2dccef60f58a671a394530f48740d0225d09aa681a8da260ffd7d11bfda9",
    "Megumin_Live2D_Studio/memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "Megumin_Live2D_Studio/rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "Megumin_Live2D_Studio/llm_client.py": "5ff89e04ec04e8b71cf2b323b693ce969c1bcc6bb92888ce23b2a0e0ff052de6",
    "Megumin_Live2D_Studio/config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    "Megumin_Live2D_Studio/prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
    "Megumin_Live2D_Studio/.env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    "Megumin_Live2D_Studio/start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "Megumin_Live2D_Studio/js/audio-dynamics.js": "950de5476aa5b9a9db7c28a04473c7fa2498d6fcedc35d726d9a0a9ed3f2dc29",
    "Megumin_Live2D_Studio/js/choreography-director.js": "860cd9c06f57e8fed03cd79170db6b28ca02b2ecb6e1957298734fcae8a1d713",
    "Megumin_Live2D_Studio/js/lipsync-engine.js": "e66ddf0a1e1a42106dc09660e3561eb2d451b2fbf20a045b348ff8b1acce0be3",
    "Megumin_Live2D_Studio/js/live2d-stage.js": "d0fe953759c6a66a08271fcf14f6431f541f2ee7b8b6b64a38531327b29615b0",
    "Megumin_Live2D_Studio/js/motion-choreography.js": "c48802f59357f97e844c8f57c01d75b2203da5f5f6782fd273eb70c038056b50",
    "Megumin_Live2D_Studio/js/physics-engine.js": "e799d3cc38d4432f7e5b27c91d4aa4b1f0f56639e5cf6b4ceed3a798b3ca4f42",
    "Megumin_Live2D_Studio/js/tts-audio-bus.js": "f90aa91e46dd8ea9f840b2f6dda73f8fef95b89d999d677ffe80b7b2334318f2",
    "Megumin_Live2D_Studio/tests/test_gemini_hydrogen.py": "eec5b5db212648091ae65ce3f7a2923aa9a191f0d1a7a4a74dce31c65b40ef3f",
    "Megumin_Live2D_Studio/tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "Megumin_Live2D_Studio/tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py": "7767b28ff8df170ebf4d2d542af9eb708d326f404d9c8f6111ab8b6a34d0c604",
    "Megumin_Live2D_Studio/tests/test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "Megumin_Live2D_Studio/tests/test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py": "0c53dd4765123f5b0ea241b2b8863f8a50099472bbee51041a1ce58fcea84e64",
    "Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py": "b9303cafcf25789439d1f3e266b37a23342ca5f1994faf64372f77a19f1df193",
    "Megumin_Live2D_Studio/tests/test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "Megumin_Live2D_Studio/tests/test_task7_costume_system.py": "dcbc0b2ee37c169269dbb9ff54db63f90e8f02d80e8ee60f4abb9a21c1745128",
    "Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py": "750b1744db067a35350d4dd41277381faea937d477b4ac117a6662f39ed73592",
    "Megumin_Live2D_Studio/tests/test_tts_low_latency.py": "aef0dcf453c8625a2d62592d89187fad8d07dd2608621ff69d65f9a0af7ccfc4",
}
assert len(anchors) == 100, len(anchors)
for rel, sha in anchors.items():
    assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"readonly anchor altered: {rel}"

hist_rows = [
    ("2026-12-10-baseline-to-task1.md", "c43638c35b25390f4f6f4ad562bccf55a0800175f695c0794bd56eb60aa3c39a"),
    ("2026-12-10-task1-plan-finalized.md", "6717bf98f1bb44b8a2e4ba94ff6ebe5e362d8a522b9c5a25bfa4389d154c401d"),
    ("2026-12-10-task1-implemented.md", "f9fc9122bd14bfda8f5b6ab9d0cb83c2a6609f6ee147fd99b7af41a6b30d8520"),
    ("2026-12-10-task1-deepseek-live-verified.md", "9688af70e59ca246e94e75bffe7cdf2f8bc7fb42b5f38a5bd1693a28045922cc"),
    ("2026-12-10-task1-flexible-length-emotions.md", "2158c2d102bc91ca82bb9a6f655ce8c9069bd2633c0edb4ba4559e7d84c8d998"),
    ("2026-12-10-task2-plan-finalized.md", "2d8f74670c5321346cf96c3fcb069cfb98628c31759518069a05e7d1e25234c9"),
    ("2026-12-10-task2-implemented.md", "4ec92498318ce39c489dd2b1392ec0035201e06aea1fdba704f9a65f1bfccaf8"),
    ("2026-12-10-task2-rag-and-edge-hardening.md", "07e8eaae70c9a4d25071d60334cdbb8df610e19891ea59b40c3bd2a2fa466125"),
    ("2026-12-10-task2-oos-polish.md", "e3627dd1b6ee65f141610663e02bfb510f57f4767a4361926d4d71449f251e21"),
    ("2026-12-12-task3-implemented.md", "af923f232f7d62fa7c6abf6d01efc96015d7bc701d4cd505ecce416b29768bfc"),
    ("2026-12-12-task3-rework-and-fast-tts.md", "eb23c388bb28519a46cd886d699cac0056f6d6cc35ce338551d2d5a661843959"),
    ("2026-12-12-task4-plan-finalized.md", "c678fb622ecc74ce1b95715e8437f8b0ed431519d8033a79c53dffc7c19cfc73"),
    ("2026-12-12-task4-implemented.md", "54b782fefa4d287f217ba72eab864b148dced4a510ecdc8dd193c34055109fa4"),
    ("2026-12-12-task5-implemented.md", "5335fcb50093dd7716aa9bc8d15b3194242c07fd1796153379e2ce884296ff56"),
    ("2026-12-12-task6-plan-finalized.md", "bc3a8c796a7715123580407a253d5ff569dbc2dcaea046674078e05550d7a1cb"),
    ("2026-12-13-task6-implemented.md", "87da86232dd29a38d79cbd71d1d5f968f13453cdc818f52d7a01ca35ebe2d41d"),
    ("2026-12-13-task7-plan-finalized.md", "ffb90e85b06e4a59f01e3a6ba0164a025cf5bf98f0137c0fc80a3f35ca41ae9f"),
    ("2026-12-13-task7-implemented.md", "780bc693fc99dc425aafe0e927848736af76536e54b6dfbb2f1bf109e412aa4d"),
    ("2026-12-14-task8-implemented.md", "80d7c659d1e3c2fc655c7718e3714f29bb582bdf896bacc941de0aef2464ca36"),
]
assert len(hist_rows) == 19
hlines = (root / "doc/handoffs/README.md").read_text(encoding="utf-8").splitlines()
last = -1
for fname, sha in hist_rows:
    idx = [i for i, ln in enumerate(hlines) if f"[{fname}]({fname})" in ln and hashlib.sha256(ln.encode("utf-8")).hexdigest() == sha]
    assert idx and idx[0] > last, f"historical handoff row altered: {fname}"
    last = idx[0]

def tree_digest(base, skip):
    h = hashlib.sha256()
    n = 0
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        if skip(rel, p):
            continue
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(p.read_bytes()).digest())
        n += 1
    return n, h.hexdigest()

cls_skip = lambda rel, p: p.name == ".DS_Store"
tools_skip = lambda rel, p: p.name == ".DS_Store" or "__pycache__" in rel.split("/") or p.name.endswith(".pyc")
assert tree_digest(root / "tools/task6", tools_skip) == (11, "d9c2796a851302e4b924356141cea64a03fc784549ed67a2fda061e6520b7122"), "tools/task6 altered"

locked_14_models = {
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": (36, "2f5d2d16e8e11d75c71ed4b162562203b6bcec835ae7d81c846e9b75102ad816"),
    "01_Standard_Variants/Megumin_Standard": (36, "b149e1ecebbf79254a97c175595c055209eaf048ed520fe4b8d9f17289e92b19"),
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": (37, "9b8704da454dcf41f68372dc581aa197fb1c7dfddeb1845aca01b4f8951b7a86"),
    "01_Standard_Variants/Megumin_Standard_Eyepatch": (36, "a6376e086ca5b4d01e534a555b7afb1c33bace0ce8f9ee284139cb650375ac3d"),
    "02_Casual_Seasonal/Megumin_Bath": (36, "f38bb14d8866125b0f1c76ffd389cb562c641b4cf884fc8e10b0b6ae76273536"),
    "02_Casual_Seasonal/Megumin_Pajamas": (35, "525eeaa6c63fd98983a9840f7e8594f3c4546b80097c2abbff338359ad8a8a55"),
    "02_Casual_Seasonal/Megumin_School_Outfit": (36, "e9ea8bc8ed45dcb4c542cbf5bfa48497aa94e4461cc04b9d218fe1f752233299"),
    "02_Casual_Seasonal/Megumin_Swimsuit": (36, "7b566e87bb36401a267ba8f7835af9b84c94bfd13d5c0eff069b1ca4c1272f4b"),
    "02_Casual_Seasonal/Megumin_Winter_Outfit": (36, "3bd1ab4ae648f239743723863187256c6222618cc6f329c668ef802c7635a77d"),
    "03_Event_Limited/Megumin_Cafe_Worker": (35, "45ed9b73c9e9127be93781445efe1b4cb519e87f075bbc12e2f60b5c8b0cd290"),
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show": (36, "fa1fe25374c071a8a0ea57d6d9c5ad22e472983bacbb65a3df16a1030e2d54f9"),
    "03_Event_Limited/Megumin_Legendary_Adventurer": (35, "1591a3e0245674e47137332289bbd94b477b8df7cb745f70529e2df321950729"),
    "03_Event_Limited/Megumin_Maid_Matching_Pose": (35, "326cac18e86de139a4cb75475c7b4e040f4a228317350dbef147b38f3c02f647"),
    "03_Event_Limited/Megumin_New_Year_Kimono": (36, "b69a1aa1fd5d5b6b19939a90ebb3a4622035dca210e26374905b766faefc9be8"),
}
models = sorted(p.parent for p in cls_root.glob("*/*/*.model3.json"))
assert len(models) == 14 and not (cls_root / "04_Other_Source_FullBody").exists(), f"expected 14 models, got {len(models)}"
for rel, exp in locked_14_models.items():
    assert tree_digest(cls_root / rel, cls_skip) == exp, f"classified model altered: {rel}"

def studio_skip(rel, p):
    parts = rel.split("/")
    return (
        p.name in (".env", ".DS_Store")
        or "__pycache__" in parts
        or p.name.endswith((".pyc", "-wal", "-shm"))
        or parts[0] == "logs"
        or rel.startswith((
            "data/memory.sqlite3",
            "data/memory_ltm.sqlite3",
            "data/agent_state.sqlite3",
            "data/mock_memory",
            "data/backups/",
        ))
    )

studio_snapshot = (56, "494c426bdcec8c00a7f622482eb5d66819e08662d154953794897a6718c54928")
studio_changed = int(tree_digest(studio, studio_skip) != studio_snapshot)
backups = 0
table_rows = [ln for ln in hlines if ln.startswith("| " + bt1 + "2026-")]

planning_entry_shas = {
    "README.md": "9890d7763d45ed1b48fe5dc819d1d6bd3856efa82426a3213bb0cadb30c5c2d3",
    "doc/project-config.md": "966a84cf25ab1dad4f149e95057c11791d66e0d15cb40df9587a13cc5e4804f6",
    "doc/handoffs/README.md": "acf5ec9a79a14486e90ab29be8fe1ca0b091b4c338b92c731e421416660e3728",
}

if phase == "planning":
    assert not snap9_main.exists() and not snap9_ltm.exists(), "pre_task9 DB backup created prematurely during planning"
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during planning"
    for rel, sha in planning_entry_shas.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"entry doc altered during planning: {rel}"
    assert not checked_biz, f"business stages checked during planning: {checked_biz}"
    assert not checked_acs, f"checklist.md items must ALL remain unchecked [- ] during planning: {checked_acs}"
    assert len(table_rows) == 19, f"expected 19 untouched handoff rows during planning, got {len(table_rows)}"
    gporcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], text=True, capture_output=True, check=True).stdout.splitlines()
    for ln in gporcelain:
        path_part = ln[3:].strip()
        assert path_part.startswith(("doc/task9", "doc/task10")), f"unexpected working-tree modification outside doc/task9/ (and parallel doc/task10/): {ln}"
else:
    mpath = bdir / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    exp_10 = {
        "config/llm_config.json",
        "memory_consolidator.py",
        "server.py",
        "index.html",
        "style.css",
        "js/dialogue-controller.js",
        "js/lipsync-engine.js",
        "js/tts-audio-bus.js",
        "js/audio-dynamics.js",
        "js/live2d-stage.js",
    }
    assert set(manifest) == exp_10, f"task9_baseline targets drifted: {set(manifest) ^ exp_10}"
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        assert meta["backup_file"].endswith(".bak") and not meta["backup_file"].endswith(".py"), f"backup must end with .bak: {meta['backup_file']}"
        bak = bdir / meta["backup_file"]
        raw = bak.read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
        assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not 0444: {rel}"
    backups = len(manifest)
    for sp, exp_tbls in (
        (snap9_main, {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}),
        (snap9_ltm, {"memory_consolidation_runs", "memory_consolidation_state", "memory_core_profile", "memory_episodic", "memory_open_loops", "memory_snapshots", "memory_turn_archive"}),
    ):
        assert sp.is_file() and stat.S_IMODE(sp.stat().st_mode) == 0o444, f"missing or non-0444 {sp.name}"
        with sqlite3.connect(f"file:{sp.resolve()}?mode=ro", uri=True) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            got_tbls = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            assert got_tbls == exp_tbls, f"{sp.name} tables mismatch: {got_tbls}"
    assert len(table_rows) >= 19

for snap_name in ("memory.sqlite3.pre_task5.bak", "memory.sqlite3.pre_task7.bak", "memory.sqlite3.pre_task8.bak"):
    sp = studio / "data/backups" / snap_name
    assert sp.is_file() and stat.S_IMODE(sp.stat().st_mode) == 0o444, f"missing or non-0444 {snap_name}"
    with sqlite3.connect(f"file:{sp.resolve()}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

origin_base = "eea62436e870ad9198cb7510a8378cf1aa01c2ee"
task8_base = "5e1adae43c270662e792d1510ddeccd814c0a2db"
task9_base = "1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc"
assert (root / ".git").exists() and not (studio / ".git").exists()
for anc in (origin_base, task8_base, task9_base):
    r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", anc, "HEAD"], text=True, capture_output=True)
    assert r.returncode == 0, f"required ancestor {anc} missing from HEAD history"
git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", task9_base + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
if phase == "planning":
    assert git_new == 0, f"{git_new} unauthorized commit(s) after 1fcb5d8 during planning"
assert not (studio / "package.json").exists()
assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"

print(
    f"T9_00_AC00_PLAN_GATE_OK docs={len(docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)} phase={phase} "
    f"models={len(models)} studio_changed={studio_changed} unchecked_acs={len(exp_acs) - len(checked_acs)} "
    f"backups={backups} git_new_commits={git_new} blocks={counts}"
)
T9_00_GATE
```

- [x] T9-01 `task9_baseline/`（`6` 文件 `0o444` `.bak`）与正式双库热备、第三伴生库 `agent_state.sqlite3` `4` 表 Schema、全链路脱敏器与 `agent_brain.py` / `realtime_hub.py` 骨架
  - 目标：按 [runbook.md](runbook.md) §1.1–§1.3 创建不可变 `0o444` `Megumin_Live2D_Studio/data/backups/task9_baseline/`（精确备份 [llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[memory_consolidator.py](../../Megumin_Live2D_Studio/memory_consolidator.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js) 共 `6` 份 `.bak` 及 `manifest.sha256.json`）与正式双库只读一致性热备 `memory.sqlite3.pre_task9.bak`（精确 `4` 表）及 `memory_ltm.sqlite3.pre_task9.bak`（精确 `7` 表）；在 `config/llm_config.json` 顶层新增 `"agent_brain"` 默认热加载配置块（确保 `available_models[i]` 保持精确 `11` 键不变）；新建 100% Python 标准库伴生模块 `Megumin_Live2D_Studio/agent_brain.py` 与 `Megumin_Live2D_Studio/realtime_hub.py`（仅直接导入标准库与白名单本地模块 `llm_client`/`memory_store`/`rag_retriever`；加载 `agent_brain`、`realtime_hub` 与 `memory_consolidator` 统一经 `importlib.import_module` 动态接入，零触碰 AST 导入白名单锁），实现 `resolve_agent_db_path(memory_db_path) -> pathlib.Path`（凡 `Path(p).name == "memory.sqlite3"` 映射同目录 `agent_state.sqlite3`，其余 `<stem>.sqlite3` 映射 `<stem>_agent.sqlite3`，`:memory:` 返 `Path(":memory:")`）、第三伴生 WAL 库精确 `4` 张表（`agent_timers` [含 `firing` 状态]、`agent_todos`、`agent_l2_confirmations` [含 `start_clear_epoch`]、`agent_runtime_meta`）幂等初始化及统一多模式凭据/高熵屏幕 OCR 双层脱敏函数 `sanitize_agent_text()`。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task9_baseline/`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task9.bak`、`Megumin_Live2D_Studio/data/backups/memory_ltm.sqlite3.pre_task9.bak`、`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/realtime_hub.py`。
  - 覆盖规则与 AC：R01, R02, R13 / AC01, AC11。
  - 当前状态：`2026-12-15` 已完成：`task9_baseline/` 经 Task 9.5 扩充至 `10` 项 `0o444` `.bak` + `manifest.sha256.json`（`3b0e62c2a59bc760...`，原 Task 9 6 项 `fa011dd3e76ad0ef...`）与 `memory.sqlite3.pre_task9.bak`（`4` 表）/ `memory_ltm.sqlite3.pre_task9.bak`（`7` 表）只读热备封存验毕；双 Python `py_compile` 与严格 AST 白名单通过（`23` 个 `.py`），`agent_state.sqlite3` 精确 `4` 表 WAL 隔离及 `test_ac01_*` / `test_ac11_*` 全绿。
  - 复核命令（实施 `T9-01` 后执行；预期双 Python `py_compile` 与 AST 白名单通过、备份 `6` 项 `0o444` 完整、三库精确 `4 + 7 + 4` 表物理隔离）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile Megumin_Live2D_Studio/agent_brain.py Megumin_Live2D_Studio/realtime_hub.py Megumin_Live2D_Studio/memory_consolidator.py Megumin_Live2D_Studio/server.py
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import importlib, pathlib, sqlite3, sys, tempfile

studio = pathlib.Path("Megumin_Live2D_Studio").resolve()
sys.path.insert(0, str(studio))
ab = importlib.import_module("agent_brain")
rh = importlib.import_module("realtime_hub")
with tempfile.TemporaryDirectory() as td:
    main_db = pathlib.Path(td) / "memory.sqlite3"
    agent_db = ab.resolve_agent_db_path(main_db)
    assert isinstance(agent_db, pathlib.Path) and agent_db.name == "agent_state.sqlite3", agent_db
    e2e_db = ab.resolve_agent_db_path(pathlib.Path(td) / "megumin_task9_e2e.sqlite3")
    assert isinstance(e2e_db, pathlib.Path) and e2e_db.name == "megumin_task9_e2e_agent.sqlite3", e2e_db
    brain = ab.AgentBrain(memory_db_path=main_db)
    try:
        with sqlite3.connect(str(agent_db)) as conn:
            tbls = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        assert tbls == ["agent_l2_confirmations", "agent_runtime_meta", "agent_timers", "agent_todos"], tbls
    finally:
        brain.close()
print("T9_01_BACKUP_AND_AGENT_DB_SCHEMA_OK", hasattr(rh, "RealtimeHub"))
PY
```

- [x] T9-02 本机时间/8档时段/连续活跃感知、DeepSeek/Gemini 双引擎联网分流兜底、`12MB` 纯内存图片暂存池与专门路由 `gemini-4-hydrogen` 看图引擎
  - 目标：在 `agent_brain.py` 完整落地三大感知与检索底座——（1）`TemporalActivityTracker`：以 `< 2ms` 纯本地开销计算宿主机本地时区 ISO 日期、24h 时间、中文星期、8 档自然时段、上次对话间隔与本机连续活跃时长（融合低频缓存的 `ioreg -c IOHIDSystem` `HIDIdleTime` 与 `POST /api/sync/activity` 心跳，空闲 `>= 900s` 自动重置当前活跃段；**明确排除城市定位与天气**，并严保 `messages[0] == persona.txt` 前缀缓存）；（2）`DualEngineWebClient`：中文/国内时效热点与显式 URL 正文读取优先走独立 REST `POST https://api.deepseek.com/v1/tools/search`（前置裁剪 `query`/`ori_question` 至 `1..128` 个非空白字符）与 `POST https://api.deepseek.com/v1/tools/fetch`（禁 `user:pass@` 并过 SSRF 守卫；生产多轮历史 `0` `server_tool_calls` 污染），英文/海外查询或 DeepSeek 缺密钥/超时/`402`/`4xx`/`5xx`/空结果时无缝切至 `x-goog-api-key` 头鉴权的 Gemini 原生 REST `v1beta/models/{model}:generateContent` + `tools: [{"google_search": {}}]`（禁混 `functionDeclarations` 与无 Schema `application/json`，必滤 `thought == true` 块，解析 `groundingChunks` 并双向互为兜底，显式捕获 `KeepAliveHTTPSPool` 的 `SOCKS` `ValueError` 软降级，输出严格限制为 `https://`/`http://` 安全引用列表）；（3）`AttachmentStagingPool` 与 `HydrogenVisionClient`：纯内存环形暂存 `<= 6` 张图片（上限 `12MB` 请求体、单图解码 `<= 6MB`、TTL `120s`、`0` 字节磁盘/SQLite/日志落盘），无论当前主对话选何种模型均专门路由 `gemini-4-hydrogen:generateContent`（纯 Base64 `inlineData`，固定 `thinkingLevel: "LOW"`，禁传 `"MINIMAL"`/`temperature`/`include_thoughts`）产出脱敏结构化视觉观察。
  - 相关文件：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/config/llm_config.json`。
  - 覆盖规则与 AC：R03, R04, R05, R13 / AC02, AC03, AC04, AC11。
  - 当前状态：`2026-12-15` 已完成：`TemporalActivityTracker`、DeepSeek/Gemini `DualEngineWebClient`、`AttachmentStagingPool`（`12MB` 纯内存零落盘）与 `HydrogenVisionClient`（专门路由 `gemini-4-hydrogen` `LOW`）均已落地；双 Python `suite_task9_agent_brain.py` `-k 'ac02 or ac03 or ac04'` 全部 `OK`，宿主机真实双引擎联网与 `gemini-4-hydrogen` 看图全链路实测通过。
  - 复核命令（实施 `T9-02` 与对应离线测试后执行；预期 `ac02`/`ac03`/`ac04` 双 Python 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k 'ac02 or ac03 or ac04' -v
done
```

- [x] T9-03 7类 L1 只读安全沙盒、3类 L2 两段无锁 `90s` CAS 确认状态机、EventKit 读写分离桥接与 `upsert_habit_hint` / `resolve_open_loop`
  - 目标：在 `agent_brain.py` 与 [memory_consolidator.py](../../Megumin_Live2D_Studio/memory_consolidator.py) 实现完整工具箱与跨阶段持久化桥接——（1）7 类 L1 只读静默工具：`get_temporal_activity_context`、`web_search` / `web_fetch_url`（展开 `ip.ipv4_mapped` 硬拦截 `127.0.0.0/8`、`localhost`、`::1`、`::ffff:127.0.0.1`、`0.0.0.0`、`169.254.0.0/16`、RFC1918 私网及 `:8790`/`:18761` SSRF；兜底用 `KeepAliveHTTPSPool.open_stream` 限读 `262145` 字节，手动最多 `3` 跳且每跳重过 SSRF）、`read_clipboard_info`、`get_system_and_music_status`（`pmset -g batt` + 零插值静态常量 `osascript -e` 查询 Apple Music，`shell=False`，`1.5s` 超时）、`search_local_files`（限定 `~/Desktop`、`~/Documents`、`~/Downloads` 与仅限本地用户 UI 显式授权的 `session_granted_dirs` [禁 LLM 参数自授权]，先对未 `realpath` 原始路径校验祖先非软链并执行 `os.open(..., os.O_RDONLY | os.O_NOFOLLOW)` 再 `fstat` + `realpath` 闭合，全量 `.env*`/`.git`/`.keychain-db`/`Web Data`/凭据/SQLite/二进制黑名单，单文件 `<= 64KB`、总计 `<= 12KB`）、`query_timers_and_schedule`、`read_screen_context`（内存 `3` 帧脱敏 OCR 环；`need_visual=true` 时若无在线 `pet` 或 `screen_mode=="L0"` 则 `0ms` 即时跳过，在线时 SSE `screen_capture_requested` `3500ms` 帧回传）；（2）3 类 L2 副作用工具与两段无锁 CAS 状态机：`manage_timer_pomodoro`、`manage_todo_calendar`（`op: create|update|complete|delete`，兼容 `cancel -> delete`）、`open_url_or_app`（禁危险 scheme/内网/`Terminal`/`iTerm`/`Warp`/`Alacritty`/`kitty`/`WezTerm`/`Ghostty`/`Hyper`/`Script Editor`/`Automator`/`Shortcuts`/禁 `--args`，确认卡展示真实 `.app` 路径与 `bundleIdentifier`），Phase A 记录 `start_clear_epoch` 落表 `agent_l2_confirmations`（`pending`，TTL `90s`）立即释放 `chat_lock`，Phase B 经 SQLite `BEGIN IMMEDIATE` CAS 单次幂等抢单并在 `memory_clear_epoch` 未变时落库历史；（3）EventKit 读写分离桥接器（`POST /api/bridge/eventkit/sync` 纯只读更新内存缓存 `0` 写 `memory_ltm.sqlite3`；L2 获批时在线按 `full_access` `4.0s` / `not_determined` `15.0s` 双档超时走反向 SSE RPC，离线/`denied` `0ms` 回退 `agent_todos` 并按 `loop_ek_<hash8>` 联动 `upsert_manual_item` / `resolve_open_loop` / `delete_item`）；（4）在 `memory_consolidator.py` 新增 `upsert_habit_hint(payload)`（标准 `"items"` 兼容 `"habits"`、ASCII 正则 `^[a-z0-9_]{2,40}\Z`、单位置参数 `_is_canon_persona_poison`、`_db_lock` 内**校验既有行 `pinned == 1` 绝不覆盖**、`category="habit"`、`profile_key="habit:screen:<topic_slug>"`、`source_turn_range="habit_obs"`、`confidence ∈ [0.50, 0.95]`、裁剪 `<= 80` 字、`memory_epoch += 1` CAS）与 `resolve_open_loop(loop_id, status="completed")`。
  - 相关文件：`Megumin_Live2D_Studio/agent_brain.py`、`Megumin_Live2D_Studio/memory_consolidator.py`。
  - 覆盖规则与 AC：R06, R07, R11, R13 / AC05, AC06, AC09, AC11。
  - 当前状态：`2026-12-15` 已完成：`7` 类 L1 安全沙盒、`3` 类 L2 两段无锁 `90s` `BEGIN IMMEDIATE` CAS 确认机（含实机 E2E 发现的 `_L2_TIMER_INTENT_RE` / `_L2_TODO_INTENT_RE` 中文自然口语匹配补强闭环）、EventKit 读写分离桥接及 `memory_consolidator.py` `upsert_habit_hint` / `resolve_open_loop` 全部落地；双 Python `ac05`/`ac06`/`ac09`/`ac11` 及 Task 10 `T10-02` 联调门禁全绿。
  - 复核命令（实施 `T9-03` 与对应离线测试后执行；预期 `ac05`/`ac06`/`ac09`/`ac11` 双 Python 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k 'ac05 or ac06 or ac09 or ac11' -v
done
```

- [x] T9-04 `realtime_hub.py` 有界 SSE 总线（`18` 类事件）、`audio_owner` 双通道租约、`P0..P3` 四级仲裁器（`120s` 吐槽按需缝合）与 `1s` 非阻塞后台开口提醒守护器
  - 目标：在 `realtime_hub.py` 实现线程安全的多端同步与调度中枢——（1）有界 SSE 广播总线：`MAX_SSE_SUBSCRIBERS = 8`、每客户端 `queue.Queue(maxsize=64)` 满队列非阻塞丢旧置 `resync_required: true`、`8s` 心跳帧、同 `client_id` 重连踢旧、`128` 条环形缓冲支持 `Last-Event-ID` 补发、首帧推 `snapshot`、`_shutdown_event` 秒级唤醒回收，精确覆盖冻结的 `18` 类下划线事件名与关键 RPC `payload` 子字段；（2）`audio_owner` 单活租约状态机：支持 `pet-main` 与 `studio-<uuid8>` 交互夺权递增 `lease_epoch`（TTL `45s`），断连满 `5s` 自动故障转移，提供 `validate_tts_lease(client_id, epoch)` 供 `/api/synth/qwen*` 双通道（HTTP 头或 JSON Body）拦截过期端幽灵预取（返 `409 AUDIO_LEASE_STALE`）；（3）多端共享状态（服装、模型、配音语种、`screen_mode` `L0..L3`、`global_muted`、`pet_focus_mode` `normal|silent_bubble`、`fullscreen_voice_policy`）；（4）`P0 > P1 > P2(Drop-on-Busy, <12s 静默期或 user_typing) > P3` 四级并发仲裁器（入口及异步生成返回后二次校验 `chat_lock`/`chat_epoch`；忙态丢弃时立即从 `AttachmentStagingPool` 销毁 `source=="screen_auto"` 暂存帧）与 `active_proactive_context`（TTL `120s` 内存暂存，未理会吐槽 `0` 行写入 `dialogue_turns` 防冲刷 `25` 轮滑窗）；（5）单一 `daemon=True` 的 `1s` 定时提醒/番茄钟守护线程（仅原子抢占 `status='firing'` 并投递有界单线程执行器，云端 `4.0s` 超时自动降级本地惠惠提醒台词，广播前从在线活跃 SSE 池 `0s` 即时指派权威 `audio_target_client_id` 后台直接开口，遇 P0 已进场自动降级静默提醒气泡并入 `<= 3` 条有界延迟队列待空闲 `2.5s` 后平滑补报）。
  - 相关文件：`Megumin_Live2D_Studio/realtime_hub.py`。
  - 覆盖规则与 AC：R08, R10, R11 / AC06, AC08, AC09。
  - 当前状态：`2026-12-15` 已完成：`realtime_hub.py` 有界 SSE 总线（`MAX_SSE_SUBSCRIBERS=8`、`maxsize=64`、`8s` 心跳、`18` 类冻结事件）、`audio_owner` 单活租约、`P0..P3` 四级仲裁与 `1s` 非阻塞定时开口调度器落地（含连字符 `xoxb-*` Slack 脱敏与 `:memory:` 确认单过期清理修补闭环）；双 Python `ac06`/`ac08`/`ac09`/`ac11` 全绿。
  - 复核命令（实施 `T9-04` 与对应离线测试后执行；预期 `ac06`/`ac08`/`ac09` 双 Python 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k 'ac06 or ac08 or ac09' -v
done
```

- [x] T9-05 `server.py` 全套冻结 REST/SSE 路由挂载、两阶段动态有声过渡并发流水线、`/api/synth/qwen*` 双通道租约守卫与无泄漏 `server_close()`
  - 目标：在 [server.py](../../Megumin_Live2D_Studio/server.py) 保持 `GET /api/status` 现役 `{"studio": "ok", ...}` 结构、`POST /api/chat` 与 `/api/chat/stream` 的 `MAX_CHAT_BODY_BYTES = 65536`、`GET /api/llm/config` 的 `available_models[i]` `11` 键、`GET /api/memory/profile` 的旧 `9` 键（`l1_token_estimate <= 350`）及未知 POST 零读包体快速 `404` 100% 兼容的前提下：（1）在 `KNOWN_PROXY_POST_ROUTES` 之前挂载 `GET /api/events/stream`（`self.close_connection = True`，socket 写超时 `<= 5s`）、`GET/POST /api/sync/state`、`POST /api/sync/lease`、`POST /api/sync/activity`、`POST /api/attachments/stage`（`12MB`，`"data_b64"` 兼容 `"data_base64"`）、`POST /api/chat/interrupt`（`reason` 兼容 `manual_stop|user_stop|manual_costume|focus_mode`）、`POST /api/tools/confirm`、`GET/POST/DELETE /api/timers`、`POST /api/perception/screen`（含 `ocr_char_count` 与 `12` 类 `category`）、`POST /api/perception/screen_frame`（`12MB`，含 `client_id`）、`POST /api/proactive/trigger`（`"is_fullscreen"` 兼容 `"is_fullscreen_app"`）、`POST /api/bridge/eventkit/sync`（纯只读内存）、`POST /api/bridge/eventkit/callback`、`POST /api/memory/habit_hint`（`"items"` 兼容 `"habits"`）；（2）打通 `_handle_chat_stream_post` / `_handle_chat_post` 两阶段流水线——纯闲聊 `+0ms` 单次直通；含工具意图或 `attachment_ids` 时结合 `5` 句去重环由 LLM 动态生成原著口吻短过渡台词（严禁固定模板、**永不写入 `dialogue_turns`**；看图与过渡规划并发启动），立即下发 NDJSON `transition` 并发跑工具，完成后流式吐出正式 `segment` + `citations` + `done`（工具超时/报错降级圆场；遇 L2 则走 Phase A 无锁挂起，非流式 `/api/chat` 返 `awaiting_confirmation=true` + `[transition_seg]`）；（3）接入 `turn_abort_event` 全链路秒级打断与 `/api/synth/qwen*` 双通道（HTTP 头 `X-Megumin-Client-Id`/`X-Megumin-Lease-Epoch` 或 JSON Body `client_id`/`lease_epoch`，转发 `:18761` 前剥离扩展键）`409` 守卫；（4）在 `StudioHTTPServer.server_close()` 顺序关闭 `realtime_hub`、`agent_brain` 与 `memory_consolidator` 零线程/FD 泄漏。
  - 相关文件：`Megumin_Live2D_Studio/server.py`。
  - 覆盖规则与 AC：R07, R09, R10, R11 / AC06, AC07, AC08, AC09。
  - 当前状态：`2026-12-15` 已完成：`server.py` 经 `importlib.import_module` 接入全部冻结路由（置于 `KNOWN_PROXY_POST_ROUTES` 之前）、两阶段动态有声过渡流水线、双通道 `/api/synth/qwen*` `409 AUDIO_LEASE_STALE` 守卫与无泄漏 `server_close()`；`GET /api/status` 兼容 `{"studio": "ok"}`、`/api/chat*` 严保 `65536B` 硬锁、`/api/llm/config` 严保 `11` 键锁；双 Python 旧单测 + `ac06..ac09` 全绿。
  - 复核命令（实施 `T9-05` 后执行；预期既有 `test_task1_llm`/`test_task2_*`/`test_task5_*`/`test_task8_*` 与新增 `ac06..ac09` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task1_llm.py' -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k 'ac06 or ac07 or ac08 or ac09' -v
```

- [x] T9-06 前端 `DialogueController` 独立过渡预取槽位、Studio 贴图/折叠参考来源/L2 确认卡、`?mode=pet` 透明全身底座、`96×144` `3×3` 膨胀 Alpha 掩码与 `14` 个非枚举钩子
  - 目标：（1）在纯 ESM [dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)（保持裸 `jsc -m` 通过，零改动 `js/tts-audio-bus.js` 与 `js/live2d-stage.js`）实现 `attachment_ids` 透传、NDJSON `transition`（驱动思考表情 + `setAnticipationActive(true)` + 流式 `/api/synth/qwen/stream` `keepSessionOpen: false`）、**独立于 `_activePrefetch` 的 `_transitionSeg0Prefetch` 专用槽位**（彻底杜绝 `seg1` 到来误杀 `seg0`，严格 `await audioBus.waitForPlaybackEnd(signal)` 等过渡尾音播毕再起播 `seg0`）、`doneMeta.awaiting_confirmation === true` 跳过 `handleFallbackTurn`、`l2_confirm_required` / `citations` 回调、SSE `18` 事件消费、`audio_owner` 非活跃端静音演出、TTS `payload` 注入可选 `client_id`/`lease_epoch` 穿透 `tts-audio-bus.js`，以及默认 `enableServerInterrupt = false` 单测隔离（仅生产页开启时对手动打断/手动换装调 `POST /api/chat/interrupt`）；（2）在 [index.html](../../Megumin_Live2D_Studio/index.html) 与 [style.css](../../Megumin_Live2D_Studio/style.css)（全文含注释零危险 HTML/eval 禁用词）落地工作台图片粘贴/上传预览条、默认折叠 `<details class="chat-citations">`（`https://`/`http://` 校验 + `createElement('a')` + `textContent` + `rel="noopener noreferrer"`）、L2 `[允许] [拒绝]` 确认卡片与倒计时/番茄钟轻面板（`1440×900` 各状态 `overlapPx2 === 0`）；（3）一次性完整落地供 Task 10 `T10-02` 幂等复用的 `/?mode=pet&client_id=pet-main` Studio 底座：`html.pet-mode` 全透明背景（`.studio-app { display: block !important; width: 100vw !important; height: 100vh !important; min-height: 0 !important; }` 防 `<980px` Grid `52px` 压扁、`.stage-loading` 去黑底模糊、隐藏 `#actionDrawer` 与 `#toast`、`#stage-canvas` `pointer-events: none` + `capture: true` 阻断 `wheel/pointerdown/dblclick` + `stage.followPointer = false`、`cameraMode: "full"` 脚底对齐）、冻结 23 项静态 DOM ID 超集（单一 `#petMiniTextarea` 带中日文 IME `isComposing || keyCode === 229` `Enter` 守卫）、预分配 `96×144` 离屏 2D Canvas 1-bit Alpha 穿透掩码（`12Hz`/`4Hz` + **`3×3` 八邻域膨胀** + 归一化 `uiRects` FNV-1a 去重 + 胶囊安全兜底 + `meguminPet` ⇄ `megumin:native` 完整双向桥接，零 `gl.readPixels`）以及 `Object.defineProperties` 新增的 `14` 个不可枚举钩子（4 个桌宠钩子采用统一签名与返回字段超集，字面量保持精确 `48` 个可枚举键）。
  - 相关文件：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：R04, R05, R07, R09, R10, R12 / AC03, AC04, AC06, AC07, AC08, AC10。
  - 当前状态：`2026-12-15` 已完成：`js/dialogue-controller.js`、`index.html`、`style.css` 完整交付独立 `_transitionSeg0Prefetch` 槽位、默认 `enableServerInterrupt=false` 单测隔离、Studio 贴图/默认折叠 `<details class="chat-citations">`/L2 确认卡/提醒面板（含实机截图发现的 `#chatFileInput`/`#petFileInput` `.hidden` 样式补全闭环）、`?mode=pet` 全透明全身底座、`23` 项 `#pet*` 静态 ID、`96×144` `3×3` 膨胀 Alpha 掩码及 `48` 可枚举 + `23`（`9+14`）不可枚举钩子；`8/8` 裸 `jsc -m` 与 `ac07`/`ac10` 全绿。
  - 复核命令（实施 `T9-06` 后执行；预期 `8/8` 裸 `jsc -m`、零危险 HTML/eval 禁用词、`48` 可枚举 + `23` 不可枚举钩子与 `ac10` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task9_agent_brain.py' -k 'ac07 or ac10' -v
```

- [x] T9-07 独立离线测试套件 `tests/suite_task9_agent_brain.py` 闭环、双 Python 全量回归（既有 `233` 用例零改动 + Task 9 全套件）与 `8/8` 裸 `jsc -m`
  - 目标：编写并收口 `Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（100% Python 标准库 + 临时目录三库隔离 + 进程内假套接字/本地 HTTP 捕获桩 + 裸 `jsc -m` 联合测试，完整覆盖 `test_ac01_*` 至 `test_ac12_*`）；按 [runbook.md](runbook.md) §3 在回归前后校验正式 `data/memory.sqlite3`（`4` 表）与 `data/memory_ltm.sqlite3`（`7` 表）字节哈希及 `logical_sha256` 零变动、校验全部 `14` 份既有 `tests/test_*.py` 与核心受锁文件 SHA-256 100% 零改动，并在 `.venv_qwen`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）双运行时下分别跑通 `233` 项既有单测 + `suite_task9_agent_brain.py` 全部新增单测（`0` 失败、`0` 跳过）以及 `8/8` 裸 `jsc -m`。
  - 相关文件：`Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`。
  - 覆盖规则与 AC：R02, R14 / AC12。
  - 当前状态：`2026-12-15` 已完成：交付 `Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py`（`34` 用例覆盖 `AC01..AC12`，`0` 跳过）；Task 9.5 增补 `5` 项真模块硬锁至 **`39`** 用例，双 Python 全量复跑——Python `3.12.14` 既有 `233/233 OK`（`63.037s`）+ Task 9 `39/39 OK`（`24.522s`，`-W error::ResourceWarning`），Python `3.14.6` 既有 `233/233 OK`（`61.831s`）+ Task 9 `39/39 OK`（`24.544s`，`-W error::ResourceWarning`），`8/8` 裸 `jsc -m` 全绿，4 份旧测试经授权最小非削弱对齐且 `100` 锚点已同步。
  - 复核命令（实施 `T9-07` 后执行；预期双 Python `233/233` 既有单测 + `suite_task9_agent_brain.py` 全绿、`8/8` `jsc -m` 通过、正式双库哈希前后一致）：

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

- [x] T9-08 宿主机隔离三库在线全链路 E2E（真实双引擎联网 + `gemini-4-hydrogen` 看图 + MLX 有声过渡 + Chrome 双窗口同步）、四级回滚演练与门禁归档收口
  - 目标：按 [runbook.md](runbook.md) §4–§6 严格保护宿主机常驻 `:18761` MLX `8bit` Worker 与正式数据库（优先以独立验收端口 `:8791` + `/tmp/megumin_task9_e2e.sqlite3` 隔离三库复用 `:18761`，零中断在线 `:8790`），在宿主机真实 `DEEPSEEK_API_KEY` + `GEMINI_API_KEY` + Apple MLX Qwen3-TTS + Chrome 双窗口（`1440×900` Studio + `/?mode=pet&client_id=pet-main`）下完成时间与活跃感知、中英双引擎搜索与折叠参考来源、`gemini-4-hydrogen` 贴图看图、L1 系统/Apple Music/本地文件检索、L2 跨端幂等确认与到点后台直接开口语音提醒、动态有声过渡无截断续播与中途打断、SSE 多端实时同步及 `audio_owner` 单活互斥全链路验收（`consoleErr == 0`、`pageExc == 0`、`httpErr == 0`、`overlapPx2 === 0`、磁盘与日志 `0` 原始图/密钥残留）；清理 `:8791` 隔离实例并核验生产 `:8790` / `:18761` 在线及正式双库 `logical_sha256` 零污染，在隔离副本完成四级应急回滚演练；最后按需切换生产 `:8790` 加载新版本，同步更新 `README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（仅末尾追加）与新增 `doc/handoffs/2026-12-*-task9-*.md`，勾选 [checklist.md](checklist.md) 并复跑 `T9-00`、`T8-00`、`T7-00`、`T6-00`、`T4-00` 五道门禁全部退出码 `0`。
  - 相关文件：`doc/task9/{tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/`。
  - 覆盖规则与 AC：R04, R05, R09, R10, R15, R16 / AC13, AC14。
  - 当前状态：`2026-12-15` 已完成：独立端口 `:8791` + `/tmp/megumin_task9_e2e*.sqlite3` 宿主机真实 DeepSeek/Gemini 双引擎联网 + `gemini-4-hydrogen` 看图 + L1/L2 `10s` 倒计时跨端确认（`64.4ms` 同步收起 + 到点后台直接开口 MLX 播报）+ Chrome 双窗口（`1440×900` Studio + `420×630` `?mode=pet`）`audio_owner` 单活切换与 `1.1ms` 打断全链路 E2E 全通（`0` 控制台/异常/HTTP 错误、`overlapPx2=0`、`8` 截图目视复核、`0` 密钥/原始图落盘）；清理 `:8791` 并通过四级隔离回滚演练，生产 `:8790` 平滑热重载（`89285 -> 96941 -> 25114` [Task 9.5]）且 `:18761` PID `42204` 全程未变，归档交接并通过全六道门禁（`T9-00`/`T10-00`/`T8-00`/`T7-00`/`T6-00`/`T4-00` 退出码均为 `0`）。
  - 复核命令（`T9-08` 收口时执行；预期 `T9-00` 及 `T8-00`/`T7-00`/`T6-00`/`T4-00` 五道门禁全部退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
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
print("ALL_5_HISTORICAL_AND_TASK9_GATES_OK")
PY
```
