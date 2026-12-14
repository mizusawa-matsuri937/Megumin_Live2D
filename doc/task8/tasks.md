# Task 8：惠惠桌宠智能长期记忆系统升级（四层分层记忆、睡眠期深度整合、按需情景召回与可撤销记忆管理） 执行阶段

本文件按可独立复核的小粒度工程阶段拆分 Task 8，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座见 [project-config.md](../project-config.md)，前序已验收基线见 [doc/task7/tasks.md](../task7/tasks.md) 与实施交接 [2026-12-13-task7-implemented.md](../handoffs/2026-12-13-task7-implemented.md)，Task 8 实施交接见 [2026-12-14-task8-implemented.md](../handoffs/2026-12-14-task8-implemented.md)）。当前为**实施验收完成态（`2026-12-14`）**：全部 `9` 阶段 `T8-00`–`T8-08` 与 [checklist.md](checklist.md) 中 `15` 项验收标准 `AC00`–`AC14`（`15/15`）已全部实施完成并通过双 Python `228/228` 离线全量回归、`8/8` 裸 `jsc -m`、两项实测缺陷闭环及宿主机三模型 + 真实 `gemini-4-hydrogen` L2 整理 + Apple MLX `8bit` + Chrome `1440×900` 全链路在线验收，生产 `:8790`（PID `44344`）与 `:18761`（PID `42204`）在线且正式 `data/memory.sqlite3`（`logical_sha256=809074800517cb2f`）零污染。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律带 `--noproxy 127.0.0.1`；严禁读取或回显 `Megumin_Live2D_Studio/.env` 及任何明文密钥字面量；严禁改动 `memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json`、`.env.example`、`7/8` 个未涉及 `js/*.js`、全部 `13` 份既有测试（`202` 用例）、`classified/Megumin/` `14` 套已验收模型、`tools/task6/`、`doc/task1`–`doc/task7` 及既有 `18` 份历史交接；`Megumin_Live2D_Studio/js/` 严格维持 `8` 个纯 ESM 模块（`8 -> 8`），`index.html` 与 `js/*.js` 全文（含注释）零危险 HTML 写入或动态执行禁用词，`window.__MEGUMIN_STUDIO__` 字面量严格保持既有 `48` 键不变（新增 `7` 个调试钩子通过下方 `Object.defineProperties(..., { enumerable: false })` 挂载）；伴生智能记忆库统一经 `resolve_ltm_db_path(cfg.memory_db_path)` 派生为 `data/memory_ltm.sqlite3`（使正式 `data/memory.sqlite3` 永久保持精确 `4` 表），`server.py` 与新增测试 `Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py` 统一通过 `importlib.import_module("memory_consolidator")` 加载独立模块 `Megumin_Live2D_Studio/memory_consolidator.py`（零触碰既有 AST 导入白名单锁）；未经授权严禁执行 `git commit` / `git push`（当前基线 `HEAD` 为 `5e1adae43c270662e792d1510ddeccd814c0a2db`，原样保留工作区既有未提交三模型切换改动）。

- [x] T8-00 五文件方案、`202` 单测双隐藏锁耦合锁定与 `AC00` 确定性只读门禁（计划文件规范 / `AC00`）
  - 目标：`doc/task8/{spec,design,tasks,checklist,runbook}.md` 五份方案文档落盘并达成 `R01..R16 <-> AC00..AC14 <-> T8-00..T8-08` 双向零孤儿覆盖；[checklist.md](checklist.md) 与 [spec.md](spec.md) 的 `AC00..AC14` 1:1 同序、`Rule` 列逐字一致且规划期全部 `15` 项均保持 `- [ ]` 未勾选；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`3.12.14` 与 `3.14.6`）`-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`json.loads`、内存 SQLite DDL 执行与 Mermaid 语法门禁；锁定 `70` 处只读文件锚点（`59` 项 Task 7 历史锚点 + `doc/task7/*` `5` 文件 + `2` 份 Task 7 交接 + `4` 份 Studio 核心只读文件）、`18` 条历史交接索引行、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、规划期入口文档与工作区既有 `8` 项未提交三模型改动（`326` 个 Studio 受控文件摘要零漂移）以及 `git rev-list --count 5e1adae43c270662e792d1510ddeccd814c0a2db..HEAD == 0`。
  - 相关文件：`doc/task8/{spec,design,tasks,checklist,runbook}.md`。
  - 覆盖规则与 AC：R01, R16 / AC00。
  - 当前状态：`2026-12-14` 已完成：规划期与实施收口期均实跑下方 `T8_00_GATE` 及历史 `T7-00` / `T6-00` / `T4-00` 只读门禁退出码 `0`（实施期自动切换 `phase=implementation`、`backups=5`、`readonly_anchors=70`、`handoff_rows=18`、`models=14`、`unchecked_acs=0`、`git_new_commits=0`，完整输出见 [checklist.md](checklist.md) `AC00` 与文末记录）。
  - 复核命令（全程只读；预期末行 `T8_00_AC00_PLAN_GATE_OK ...`、退出码 `0`；规划期 `phase=planning`，`T8-01` 创建 `task8_baseline/` 后自动切换 `phase=implementation` 并校验 `5` 项 `0o444` `.bak` 与 `memory.sqlite3.pre_task8.bak`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T8_00_GATE'
import hashlib, json, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
cls_root = root / "classified/Megumin"
docs = [f"doc/task8/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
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
counts = {"bash": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0}
py_batch = []

def strip_fences(txt):
    return fence_re.sub("", txt)

def check_js_code(js_src, where):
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

driver = (
    "import ast, json, sys\n"
    "items = json.loads(sys.stdin.read())\n"
    "for name, code in items:\n"
    "    compile(ast.parse(code, filename=name), name, 'exec')\n"
)
for exe in (venv_py, host_py):
    r = subprocess.run([exe, "-W", "error::SyntaxWarning", "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr.strip()}"

spec = strip_fences((root / "doc/task8/spec.md").read_text(encoding="utf-8"))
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
    "AC06": ["R06", "R07"],
    "AC07": ["R08"],
    "AC08": ["R09", "R12"],
    "AC09": ["R10"],
    "AC10": ["R11", "R12"],
    "AC11": ["R12", "R13"],
    "AC12": ["R02", "R14"],
    "AC13": ["R03", "R15"],
    "AC14": ["R15", "R16"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted from board #11 lock: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "orphan rules not covered by AC01..AC14"

design = (root / "doc/task8/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T8-{i:02d}" for i in range(0, 9)]
req_design_tokens = [
    "已核实", "默认设计值", "估算值",
    "memory_consolidator.py", "memory_ltm.sqlite3", "resolve_ltm_db_path",
    "memory_core_profile", "memory_open_loops", "memory_episodic",
    "memory_turn_archive", "memory_consolidation_state", "memory_consolidation_runs", "memory_snapshots",
    "gemini-4-hydrogen", "gemini-3.6-flash", "service_tier", "8192", "Object.defineProperties", "task8_baseline",
    "getLongTermMemoryState", "triggerMemoryConsolidation", "undoLastConsolidation", "createMemoryItem",
    "setMemoryItemPinned", "deleteMemoryItem", "setMemoryPanelTab",
]
for tok in exp_rules + exp_acs + exp_tasks:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design.md missing ID {tok}"
for tok in req_design_tokens:
    assert tok in design, f"design.md missing required contract token {tok}"

bdir = studio / "data/backups/task8_baseline"
snap8 = studio / "data/backups/memory.sqlite3.pre_task8.bak"
phase = "implementation" if bdir.exists() else "planning"

tasks_raw = (root / "doc/task8/tasks.md").read_text(encoding="utf-8")
tasks = strip_fences(tasks_raw)
rows = re.findall(r"^- \[([ xX])\] (T8-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order mismatch {rows}"
locked_cov = {
    "T8-00": ({"R01", "R16"}, {"AC00"}),
    "T8-01": ({"R01", "R02", "R06"}, {"AC01", "AC05"}),
    "T8-02": ({"R04", "R05", "R06"}, {"AC03", "AC04", "AC05"}),
    "T8-03": ({"R03", "R06", "R07"}, {"AC02", "AC06"}),
    "T8-04": ({"R05", "R08", "R10", "R11"}, {"AC04", "AC07", "AC09", "AC10"}),
    "T8-05": ({"R03", "R09", "R11", "R12"}, {"AC02", "AC08", "AC10", "AC11"}),
    "T8-06": ({"R12", "R13"}, {"AC11"}),
    "T8-07": ({"R02", "R14"}, {"AC12"}),
    "T8-08": ({"R03", "R15", "R16"}, {"AC13", "AC14"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T8-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T8-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs exactly one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got} != {locked_cov[sid]}"
    if sid == "T8-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert t00_checked, "T8-00 must be checked after planning gate self-check"
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "T8-01..T8-08 must cover R01..R16 and AC01..AC14"

chk_raw = (root / "doc/task8/checklist.md").read_text(encoding="utf-8")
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

# 70 immutable readonly anchors = 59 Task 7 anchors + 5 doc/task7/* + 2 Task 7 handoffs + 4 locked Studio core files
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
    "Megumin_Live2D_Studio/memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "Megumin_Live2D_Studio/rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "Megumin_Live2D_Studio/config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    "Megumin_Live2D_Studio/prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
}
assert len(anchors) == 70, len(anchors)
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
]
assert len(hist_rows) == 18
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
            "data/mock_memory",
            "data/backups/task8_baseline/",
            "data/backups/task8_rollback/",
        ))
        or rel in (
            "data/backups/memory.sqlite3.pre_task8.bak",
            "data/backups/memory_ltm.sqlite3.pre_task8.bak",
        )
    )

studio_snapshot = (326, "b7f38139b60c540470f7ef7f27b120e91efbef36aa7ccfea9be5c4075be1f939")
studio_changed = int(tree_digest(studio, studio_skip) != studio_snapshot)
backups = 0
table_rows = [ln for ln in hlines if ln.startswith("| " + bt1 + "2026-")]

planning_entry_shas = {
    "README.md": "bf8fd8425d9a6c4007ee9dc31ac0e17dc6659af8272112e619ea1c3531339914",
    "doc/project-config.md": "71b6c8a82a2ae0d8c68be2c577fe53790938c625dd797e637f3082a1c6f9ad6d",
    "doc/handoffs/README.md": "6ab075bd20b942c495c95c5d2a1ba065f9d5f625589b28f56e2f683a3532f44d",
}
pre_task8_uncommitted = {
    "Megumin_Live2D_Studio/.env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    "Megumin_Live2D_Studio/config/llm_config.json": "d8e5080d8c99cac2da4f17325b5371784fffa3301a4fe148817d1163ea5e4e64",
    "Megumin_Live2D_Studio/index.html": "3198d640dfc8f6c672c7bf116d24e322ed9da5804e471be2c2c814f6010abab8",
    "Megumin_Live2D_Studio/js/dialogue-controller.js": "b73ac4cf78277dfdcd1b1882ec9eca813bddb7d6960f91b68a23c35cd0d2df2b",
    "Megumin_Live2D_Studio/llm_client.py": "2dd9eff6dd54de36b3e0d4440361a8e697fa95ce7028eacccab6ae0fe0d8e314",
    "Megumin_Live2D_Studio/server.py": "b571e61ed017f34fa6fadab6b0e18a6c1bd272378b7f63cbe3194e88c385081e",
    "Megumin_Live2D_Studio/style.css": "50647af645a604881930002cf822669d4410a349748143adf3049322da8a8fa8",
    "Megumin_Live2D_Studio/tests/test_gemini_hydrogen.py": "92c49a239ae4640e89909ee9843834c641b5d0c2b792ceb821f3c2b93d1d46f8",
}

if phase == "planning":
    assert not snap8.exists(), "memory.sqlite3.pre_task8.bak created prematurely during planning"
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during planning"
    for rel, sha in planning_entry_shas.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"entry doc altered during planning: {rel}"
    for rel, sha in pre_task8_uncommitted.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"pre-existing uncommitted file altered during planning: {rel}"
    assert not checked_biz, f"business stages checked during planning: {checked_biz}"
    assert not checked_acs, f"checklist.md items must ALL remain unchecked [- ] during planning: {checked_acs}"
    assert len(table_rows) == 18, f"expected 18 untouched handoff rows during planning, got {len(table_rows)}"
    gporcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], text=True, capture_output=True, check=True).stdout.splitlines()
    for ln in gporcelain:
        path_part = ln[3:].strip()
        if path_part.startswith("doc/task8"):
            continue
        assert path_part in pre_task8_uncommitted, f"unexpected working-tree modification outside doc/task8/: {ln}"
else:
    mpath = bdir / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    exp_5 = {
        "config/llm_config.json",
        "server.py",
        "index.html",
        "style.css",
        "js/dialogue-controller.js",
    }
    assert set(manifest) == exp_5, f"task8_baseline targets drifted: {set(manifest) ^ exp_5}"
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        assert meta["backup_file"].endswith(".bak") and not meta["backup_file"].endswith(".py"), f"backup must end with .bak: {meta['backup_file']}"
        bak = bdir / meta["backup_file"]
        raw = bak.read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
        assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not 0444: {rel}"
    backups = len(manifest)
    assert snap8.is_file() and stat.S_IMODE(snap8.stat().st_mode) == 0o444, "pre_task8 snapshot missing or not 0444"
    with sqlite3.connect(f"file:{snap8.resolve()}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert len(table_rows) >= 18

for snap_name in ("memory.sqlite3.pre_task5.bak", "memory.sqlite3.pre_task7.bak"):
    sp = studio / "data/backups" / snap_name
    assert sp.is_file() and stat.S_IMODE(sp.stat().st_mode) == 0o444, f"missing or non-0444 {snap_name}"
    with sqlite3.connect(f"file:{sp.resolve()}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

origin_base = "eea62436e870ad9198cb7510a8378cf1aa01c2ee"
task8_base = "5e1adae43c270662e792d1510ddeccd814c0a2db"
assert (root / ".git").exists() and not (studio / ".git").exists()
for anc in (origin_base, task8_base):
    r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", anc, "HEAD"], text=True, capture_output=True)
    assert r.returncode == 0, f"required ancestor {anc} missing from HEAD history"
git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", task8_base + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
if phase == "planning":
    assert git_new == 0, f"{git_new} unauthorized commit(s) after 5e1adae during planning"
assert not (studio / "package.json").exists()
assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"

print(
    f"T8_00_AC00_PLAN_GATE_OK docs={len(docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)} phase={phase} "
    f"models={len(models)} studio_changed={studio_changed} unchecked_acs={len(exp_acs) - len(checked_acs)} "
    f"backups={backups} git_new_commits={git_new} blocks={counts}"
)
T8_00_GATE
```

- [x] T8-01 `task8_baseline/`（`5` 文件 `0o444`）与 `memory.sqlite3.pre_task8.bak` 热备、伴生 `memory_ltm.sqlite3` 四层 `7` 表 Schema 及 `memory_consolidator.py` 骨架
  - 目标：按 [runbook.md](runbook.md) §1.1–§1.3 创建不可变 `0o444` `Megumin_Live2D_Studio/data/backups/task8_baseline/`（精确备份 `config/llm_config.json`、`server.py`、`index.html`、`style.css`、`js/dialogue-controller.js` 共 `5` 份 `.bak` 及 `manifest.sha256.json`）与正式库只读一致性热备 `memory.sqlite3.pre_task8.bak`（`0o444`，`PRAGMA journal_mode=DELETE`，`integrity_check == 'ok'`）；在 `config/llm_config.json` 将顶层 `"max_history_turns"` 由 `10` 升为 `25` 并新增顶层 `"long_term_memory"` 定稿默认块（`enable_l1_micro_extract: false`、`l2_max_tokens: 8192`、`consolidate_every_n_turns: 30`、`consolidate_idle_seconds: 1800`、`core_profile_token_budget: 450`、`open_loops_token_budget: 200`、`episodic_recall_top_k: 5`、`episodic_token_budget: 550`，同步放宽 `parse_ltm_config()` 钳位上限）；新建 100% Python 标准库模块 `Megumin_Live2D_Studio/memory_consolidator.py`（仅导入标准库与白名单本地模块 `llm_client`/`memory_store`/`rag_retriever`，供外部以 `importlib.import_module("memory_consolidator")` 零 AST 冲突加载），实现 `LongTermMemoryConsolidator`（并导出兼容别名 `MemoryConsolidator = LongTermMemoryConsolidator` 及 `close()` 定时器/连接回收接口）、`resolve_ltm_db_path(memory_db_path)`（`data/memory.sqlite3` -> `data/memory_ltm.sqlite3`、`<stem>.sqlite3` -> `<stem>_ltm.sqlite3`、`:memory:` -> `:memory:`）及伴生 WAL 库 `7` 张表（`memory_core_profile`、`memory_open_loops`、`memory_episodic`、`memory_turn_archive`、`memory_consolidation_state`、`memory_consolidation_runs`、`memory_snapshots`）与索引幂等初始化，确保正式 `data/memory.sqlite3` 永远维持精确 `4` 表不变。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task8_baseline/`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task8.bak`、`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/memory_consolidator.py`。
  - 覆盖规则与 AC：R01, R02, R06 / AC01, AC05。
  - 当前状态：`2026-12-14` 已完成并经双 Python 复核：`TASK8_BASELINE_BACKUP_OK 5 b7b49af2172970c0...`（`5` 份 `.bak` + `manifest.sha256.json` 全部 `0o444`）、`TASK8_SQLITE_SNAPSHOT_OK bytes=184320 mode=0o444 logical_sha256=809074800517cb2f`（`counts={"dialogue_turns": 50, "user_profile_facts": 1, "explosion_scores": 0}`, `max_id=338`）、`T8_01_BACKUP_AND_SCHEMA_OK 5 7 4`，`memory_consolidator.py` 双 Python（`3.12.14` / `3.14.6`）`-W error::SyntaxWarning` 编译与 AST 白名单全通过，`test_ac01_*`（`3/3`）与 `test_ac05_*`（`3/3`）全绿。
  - 复核命令（预期双 Python `py_compile` 通过、备份 `5` 项 `0o444` 完整、伴生临时库精确 `7` 表且正式库保持精确 `4` 表、`test_ac01_*` 与 `test_ac05_*` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile Megumin_Live2D_Studio/memory_consolidator.py Megumin_Live2D_Studio/server.py
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, importlib, json, pathlib, sqlite3, stat, sys, tempfile

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bdir = studio / "data/backups/task8_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert set(manifest) == {"config/llm_config.json", "server.py", "index.html", "style.css", "js/dialogue-controller.js"}
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert meta["backup_file"].endswith(".bak") and len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], rel
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, rel
snap8 = studio / "data/backups/memory.sqlite3.pre_task8.bak"
assert stat.S_IMODE(snap8.stat().st_mode) == 0o444
with contextlib.closing(sqlite3.connect(f"file:{snap8.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

sys.path.insert(0, str(studio))
mc = importlib.import_module("memory_consolidator")
with tempfile.TemporaryDirectory() as td:
    main_db = pathlib.Path(td) / "sample.sqlite3"
    ltm_db = pathlib.Path(mc.resolve_ltm_db_path(str(main_db)))
    assert ltm_db.name == "sample_ltm.sqlite3", ltm_db
    assert mc.MemoryConsolidator is mc.LongTermMemoryConsolidator
    eng = mc.LongTermMemoryConsolidator(str(main_db))
    with contextlib.closing(sqlite3.connect(f"file:{ltm_db}?mode=ro", uri=True)) as c:
        tbls = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert tbls == {
        "memory_core_profile", "memory_open_loops", "memory_episodic",
        "memory_turn_archive", "memory_consolidation_state",
        "memory_consolidation_runs", "memory_snapshots",
    }, tbls
    eng.close()

formal = studio / "data/memory.sqlite3"
with contextlib.closing(sqlite3.connect(f"file:{formal.resolve()}?mode=ro", uri=True)) as c:
    ftbls = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
assert ftbls == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, ftbls
print("T8_01_BACKUP_AND_SCHEMA_OK", len(manifest), len(tbls), len(ftbls))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac01 -k ac05 -v
```

- [x] T8-02 L0 即时确定性护栏桥接、全链路多模式密钥拦截/脱敏与 `memory_turn_archive` 无损增量归档队列
  - 目标：在 `memory_consolidator.py` 保留并桥接既有 `SQLiteMemoryStore` L0 `0ms`/`$0` 全部确定性槽位（`address_name`、`voice_lang` 含否定/疑问/第三人称防误触、`preference`、`schedule`、`milestone` 及 `explosion_scores` `0..999` 摘要），使所有未被 `suppressed_l0_facts_json` 墓碑抑制的 L0 事实无需等待 L2 即在核心画像层与当轮提示词块可见（100% 兼容 `test_task2_memory_server.py:414-418` 第 2 轮即时召回）；复用并强化多模式敏感凭据清洗器（拦截并擦除 OpenAI/DeepSeek 前缀令牌、Google API 前缀令牌、`Bearer` 头、五大 `*_API_KEY` 键值串与高熵密钥片段，全程不写回 `os.environ`）；实现 `archive_turn()`（及关键字形式兼容入口）将脱敏后的每轮有效原始对话幂等追加至 `memory_turn_archive` 并由 `last_consolidated_turn_id` 追踪增量游标，彻底解耦主库 `25` 轮滑窗裁剪与 `clear_by_scope("session")` 对 `dialogue_turns` 的清空，确保待整理历史轮次零丢失。
  - 相关文件：`Megumin_Live2D_Studio/memory_consolidator.py`。
  - 覆盖规则与 AC：R04, R05, R06 / AC03, AC04, AC05。
  - 当前状态：`2026-12-14` 已完成并经双 Python 复核：`T8_02_REDACT_AND_ARCHIVE_OK` 通过（`3.12.14` 与 `3.14.6`），多模式密钥清洗零明文入库/快照/API/日志、L0 即时桥接含日语切回压制与墓碑抑制、跨 `25` 轮滑窗及 `scope=session` 归档零丢轮，`test_ac03_*`（`1/1`）、`test_ac04_*`（`2/2`）、`test_ac05_*`（`3/3`）全绿。
  - 复核命令（预期合成凭据样本 `0` 明文入库、正常文本零误杀、`30` 轮跨 `25` 轮滑窗 + `scope=session` 归档零丢轮、`test_ac03_*`/`test_ac04_*`/`test_ac05_*` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import importlib, pathlib, sqlite3, sys, tempfile

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
sys.path.insert(0, str(studio))
mc = importlib.import_module("memory_consolidator")

fake_tok_a = "sk" + "-projTestRedactionToken9988776655"
fake_tok_b = "AI" + "zaSyTestRedactionToken1122334455667788"
with tempfile.TemporaryDirectory() as td:
    eng = mc.LongTermMemoryConsolidator(str(pathlib.Path(td) / "t8_l0.sqlite3"))
    eng.archive_turn(1, f"我的测试串是 {fake_tok_a} 和 {fake_tok_b}，以后叫我佐藤", "了解！", 1765680000.0)
    dump = repr(eng.export_debug_dump())
    with sqlite3.connect(f"file:{mc.resolve_ltm_db_path(str(pathlib.Path(td) / 't8_l0.sqlite3'))}?mode=ro", uri=True) as c:
        arch_rows = repr(c.execute("SELECT user_text, assistant_zh FROM memory_turn_archive").fetchall())
    assert fake_tok_a not in dump and fake_tok_b not in dump, "secret leaked into LTM debug dump"
    assert fake_tok_a not in arch_rows and fake_tok_b not in arch_rows, "secret leaked into memory_turn_archive"
    eng.close()
print("T8_02_REDACT_AND_ARCHIVE_OK")
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac03 -k ac04 -k ac05 -v
```

- [x] T8-03 纯标准库 CJK 2-Gram BM25 Top `5` 按需情景召回、`Open Loops` 到期窗口、丰满陪伴档（`450 + 200 + 550 <= 1,200 tok`）动态拼装与三模型前缀缓存保护
  - 目标：在 `memory_consolidator.py` 沿用 `rag_retriever.py` CJK 连续串虚词切分、停用二元组过滤与 ASCII 词元提取范式，实现纯标准库 `_BM25Index(k1=1.5, b=0.75)`（带冷启动平滑语料底数 `effective_n = max(n_docs, 12)` 防止 `n_docs=1..3` 小样本 IDF 塌缩误杀，且 `kw_exact_hits` 同时匹配子串包含与 `BM25_kw` 二元词通道以保障「上次说的那个考试」等双字短词召回）+ 指数时间衰减 + `importance (1..5)` + `pinned` 加权检索器：平时 `memory_episodic` 占 `0 token`，仅在超过噪声阈值时按完整条目行贪心装箱召回 **Top `5`** 条共同回忆卡片（`<= 550 tokens`）；通过单一可注入时区的 `local_today(now_ts=None, tz=None)`（严禁使用 SQLite UTC `'now'`/`CURRENT_DATE`，消除东八区 `00:00–08:00` 跨零点日界偏移）统一驱动 `memory_open_loops` 到期跟进（`[today-1d, today+3d]`）/ 置顶 / 当轮查询词元直接命中筛选（`<= 200 tokens`，整行贪心装箱零字符截断）、`Core Profile` 硬预算整行裁剪（`estimate_tokens <= 450`，单轮动态长期记忆总预算 `<= 1,200 tokens`；按 `pinned DESC, confidence DESC, updated_at DESC` 排序，直接复用 `memory_store.detect_voice_lang_intent` 与 `_L1_SWITCH_JA_DIRECTIVE`/`_L1_SWITCH_ZH_DIRECTIVE`/`_L1_PERSISTED_ZH_PREF_LINE` 确保当轮切回日语时立即压制已持久化中文偏好并注入 `'"lang": "ja"'`）及动态相对时间标签格式化；确保本地上下文拼装耗时 `< 2ms`（`+0ms` 额外网络 TTFT），兼容 `deepseek`（`trailing_system`）与 `gemini_flash`/`gemini_hydrogen`（单 `system` + `user_prefix`）的 `messages[0]` 静态前缀缓存及三模型实时共享记忆。
  - 相关文件：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/server.py`。
  - 覆盖规则与 AC：R03, R06, R07 / AC02, AC06。
  - 当前状态：`2026-12-14` 已完成并经双 Python 复核：`_BM25Index` 冷启动平滑、单轮代词续接（`0.45`）与换话题阻断、`+08:00` 跨零点 `local_today()`、`450 + 200 + 550 <= 1,200 tok` 整行贪心装箱（`< 2ms` 本地快照）与三模型静态前缀缓存保护全部落地，`test_ac02_*`（`2/2`）与 `test_ac06_*`（`2/2`）双运行时全绿。
  - 复核命令（预期常驻画像 `<= 450 tok`、未完约定 `<= 200 tok`、泛寒暄 `0` 误召回、强相关精准召回 Top `5` `<= 550 tok`、拼装单次耗时 `< 2ms`、`test_ac02_*` 与 `test_ac06_*` 双 Python 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac02 -k ac06 -v
done
```

- [x] T8-04 L2 `gemini-4-hydrogen`（`medium` / `max_tokens=8192` / `flex -> standard` 自动降级）睡眠整理引擎、五大职责、四重 JSON Diff 护栏、`memory_snapshots` 一键回滚与可选 L1 开关
  - 目标：在 `memory_consolidator.py` 复用 `llm_client.KeepAliveHTTPSPool`、`STAT_MTIME_CACHE`、`strip_think_and_fences` 与 `redact_secrets`（动态读取 `GEMINI_API_KEY` / `GOOGLE_API_KEY`，不写 `os.environ`，不改 `llm_client.py`），实现 L2 睡眠整理客户端：固定请求 `model="gemini-4-hydrogen"`、`reasoning_effort="medium"`、省略 `temperature`、`max_tokens=8192`（单批归档切片上限 `max_batch_turns=30`，充足容纳 `30` 轮批次内部思维链 + 结构化 JSON Diff）、`response_format={"type": "json_object"}`，优先携带 `service_tier="flex"`（后台自动整理超时 `60s`，手动整理首试超时收紧至 `25s`）并在 HTTP `400/403/404/408/422/429/5xx`、超时、或 HTTP `200` 但外层 JSON 信封畸形/空 `choices`/`finish_reason == "length"` 时均自动进入**单次**降级（省略 `service_tier` 回落 `"standard"`）重试，双失败或无密钥时对错误串调用 `redact_secrets(err, extra_secret=api_key)` 后静默降级且不推进 `last_consolidated_turn_id`；在系统提示词明确不可信对话隔离边界与原著 `L0` 人设不可侵犯红线，单次协同履行五大认知职责；落库前依次执行四重确定性安全护栏（严格校验 7 个顶层必需键与列表/字符串类型——缺键或错类型抛 `ValueError` 整批拒绝；覆盖 `core`/`loop`/`episodic` 全三层含 `episodic_adds` 与 `episodic_merges` 的 `pinned=1` 置顶免疫守卫；同时覆盖 `core_deletes` 与破坏性批量 `open_loop_closures` 的 `max_deletes_per_run=5` / `<= 30%` 熔断器；强制入库文本单行化、剥离二阶系统提示词注入分隔头及多模式密钥擦除），在单个 `BEGIN IMMEDIATE` 事务内预写 `memory_snapshots` 后原子提交 Diff 并仅将游标精确推进至本批 `archive_end_id`（不覆盖飞行期新入队的第 `31+` 轮）；`undo_last_consolidation()` 在同一事务内恢复 `before_state_json` 的同时完整保留该快照创建时刻及之后新增或更新且当前仍存活的手填条目（`source_turn_range == "manual"` 且 `updated_at >= snapshot.created_at`，幂等兼容同毫秒写入）并保持当前 `suppressed_l0_facts_json` 手动删除墓碑不回退、回退游标、执行 `UPDATE memory_turn_archive SET consolidated_run_id = NULL WHERE consolidated_run_id = :undone_run_id` 恢复待整理部分索引可见性，并立即重桥接当前活跃 L0 事实防误抹近期新称呼；同步实现默认关闭（`enable_l1_micro_extract: false`）的可选 L1（`gemini-3.6-flash` `minimal`）热配置异步微提分支。
  - 相关文件：`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/config/llm_config.json`。
  - 覆盖规则与 AC：R05, R08, R10, R11 / AC04, AC07, AC09, AC10。
  - 当前状态：`2026-12-14` 已完成并经实机缺陷闭环复核：`gemini-4-hydrogen`（`medium`/`8192`/`flex -> standard`）引擎、四重护栏、`memory_snapshots` 事务 Undo（保留快照后手填项与墓碑）与可选 L1 热开关全部落地；在线 E2E 暴露并闭环了真实 `gemini-4-hydrogen` 内层 Schema 对齐缺陷（显式声明 6 组子对象字段/枚举 + 零削弱良性别名归一，实机 `schema_dropped=5 -> 0`）并新增专项回归用例 `test_ac10_gemini_hydrogen_l2_schema_aliases_and_strict_bypass_guards`，`test_ac04_*`（`2/2`）、`test_ac07_*`（`1/1`）、`test_ac09_*`（`1/1`）、`test_ac10_*`（`4/4`）双 Python 全绿。
  - 复核命令（预期双 Python 下 `flex -> standard` 单次降级、五大职责演进、置顶豁免、删除熔断与事务快照 Undo 测试全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac04 -k ac07 -k ac09 -k ac10 -v
done
```

- [x] T8-05 `server.py` `25` 轮短期滑窗、低频异步触发器（`N=30` 轮 / `30 min` 空闲防抖 / 手动 API）、单飞锁与 `memory_epoch` 围栏、手动录入 `POST /api/memory/item` 及 `scope=session|all` 对齐
  - 目标：在 `Megumin_Live2D_Studio/server.py` 将 `DEFAULT_MEMORY_STORE = MemoryStore(max_turns=25)` 并将 `GET /api/chat/history` 与 `_prepare_chat_turn_context` 的无参调用加列表切片 `store.get_history()[-cfg.max_history_turns:]` 统一对齐动态 `max_history_turns=25`（保持 `memory_store.py` 与 `llm_client.py` `0` 字节改动），并以 `importlib.import_module("memory_consolidator")` 挂载长期记忆协调器（对无该属性的旧测试 `SimpleNamespace` 假服务桩自动空操作降级，空闲防抖 `threading.Timer` 显式设 `daemon = True` 且在 `StudioHTTPServer.server_close()` 调用 `consolidator.close()` 取消定时器及关闭伴生库句柄防单测挂死/泄漏）：在 `_persist_chat_turn_async` 对话锁内同时快照 `(req_clear_epoch, req_clear_gen, req_ltm_epoch)`，向客户端写出响应**之后**的 `_bg_extract` 守护线程仅在校验 `req_clear_epoch == _get_memory_clear_epoch()` 且伴生库 `_db_lock` 内 `memory_epoch == req_ltm_epoch` 通过后才执行 `< 2ms` 本地 L0 桥接与 `archive_turn()`（`_pending_extractions` / `wait_for_extractions` 严格仅包裹该本地快路径，释放槽位后再异步派发慢速 L1/L2 网络线程），驱动累计未整理轮次（`consolidate_every_n_turns=30`）与空闲防抖计时器（`consolidate_idle_seconds=1800`）触发器，每次仅向 L2 投喂精简当前画像/活跃约定 + `(last_consolidated_turn_id, target_turn_id]` 增量轮次；以非阻塞 `_consolidation_lock.acquire(blocking=False)` 保证全局单飞，并以单调 `memory_epoch` CAS 围栏拦截推理飞行期间发生的 `scope=all` 清空、手动新增/置顶/删除或 Undo，杜绝过期结果死灰复燃；扩展 `GET /api/memory/profile`（顶层原样保留旧 `9` 键且不覆盖 `l1_token_estimate <= 350` 以兼容 `test_task2:407`，`450` 预算放入 `ltm.core_token_estimate` / `ltm.core_token_budget`，三层条目统一归一化附带 `item_id` 与 `id` 别名）；在 `do_POST` 的 `KNOWN_PROXY_POST_ROUTES` 快速 `404` 检查之前（限 `Content-Length <= 65536`）分发 `POST /api/memory/item`（支持向 `core`/`loop`/`episodic` 手动新增或更新条目，手动 `core.category` 限定 `identity|preference|habit|constraint|rapport` 五类且拒绝 `"voice_lang"` 脏值返回 `400 INVALID_REQUEST`，默认 `pinned=True`：命中密钥直接返 `400 SECRET_REJECTED`、全三层标签与正文中英文篡改原著惠惠设定语句返 `400 INVALID_MEMORY_KEY`、非法 `item_id`/参数返 `400 INVALID_REQUEST`，单行化剥离二阶注入头后在 `BEGIN IMMEDIATE` 内写入、`memory_epoch += 1` 并立即刷新内存快照与 `_BM25Index`）、`POST /api/memory/consolidate`（入口前置 `wait_for_extractions(timeout=1.0)` 并保护套接字超时）、`POST /api/memory/undo`、`POST /api/memory/item/pin`（规范键 `item_id`，兼容 `id`，共用严格布尔解析防 `"false"` 误判为真），以及 `DELETE /api/memory/item?tier=<core|loop|episodic>&id=<item_id>` 和 `DELETE /api/chat/history?scope=session|all`（`session` 仅清 `25` 轮短期滑窗而 100% 保留四层长期记忆与未整理归档）。
  - 相关文件：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/memory_consolidator.py`。
  - 覆盖规则与 AC：R03, R09, R11, R12 / AC02, AC08, AC10, AC11。
  - 当前状态：`2026-12-14` 已完成并经双 Python 复核：`server.py`（`3079 -> 3735` 行）严格通过 `importlib.import_module("memory_consolidator")` 加载、实现 `25` 轮滑窗、快慢异步解耦、单飞锁与 `memory_epoch` CAS、全部新增 REST 路由（含 `65536 B` 上限与快速 `404`）及 `scope=session|all`；双 Python `py_compile`/AST 白名单通过，`test_task2_memory_server.py`（`5/5`）、`test_gemini_hydrogen.py`（`19/19`）及 `test_ac02`/`ac08`/`ac10`/`ac11`（`12/12`）全绿。
  - 复核命令（预期双 Python `py_compile` 通过、增量触发/单飞锁/`memory_epoch` 防重入与 REST 路由契约测试及旧 `test_task2_memory_server.py` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile Megumin_Live2D_Studio/server.py Megumin_Live2D_Studio/memory_consolidator.py
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac02 -k ac08 -k ac10 -k ac11 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task2_memory_server.py' -v
```

- [x] T8-06 右侧面板 `🧠 长期记忆画像` 三视图 UI、默认折叠 `+ 手动添加` 轻表单、置顶/删除/一键整理/撤销、`25` 轮滑窗徽标与 `7` 个不可枚举调试钩子
  - 目标：在 `Megumin_Live2D_Studio/index.html`（同步 `0/25 轮` 与 `maxHistoryTurns: 25`）、`style.css` 与 `js/dialogue-controller.js`（默认 `maxHistoryTurns = 25`，维持 `js/*.js` 精确 `8` 个模块、源码与注释 `0` 处危险 HTML 写入或 `eval` 禁用词、所有 `$('...')` 引用 ID 均在静态 HTML 中预置闭合）升级 `#memoryProfileDetails` 为 `核心画像` / `共同回忆` / `未完约定` 三标签页视图（非激活 Tab 严格 `.hidden` `display: none`，操作栏拆分为「整理控制双钮行 + 维护三钮行」且列表紧凑限高防右栏撑爆），并新增默认折叠（`.hidden`）的 **`+ 手动添加` 轻表单**（支持向 `核心画像` / `未完约定`[含可选 `due_date`] / `共同回忆` 手动录入条目，默认勾选 `置顶保护 pinned=1` 可切换）；纯 `document.createElement` + `textContent` 渲染每条记忆的相对时间/置信度/到期标签、置顶锁定按钮（📌）与单条删除按钮（✕），提供请求飞行期同步禁用 `#btnConsolidateMemory` 与 `#btnUndoMemory` 防连点冲突的 `立即整理记忆` 按钮（覆盖 `flex + standard` 降级超时窗口，对 `skipped_no_gemini_key`、`no_pending_turns`、`already_running` 及 `Mock` 模式分别给出清晰确定性 UI 状态反馈）、按 `can_undo` 动态启禁的 `撤销上次整理` 按钮、整理状态徽标以及 `清空短期` / `清空全部` 操作（`clearDialogueHistoryUI('all')` 同步将前端 `ltm` 三视图与 `can_undo` 重置为空，而 `'session'` 保留 `ltm` 三视图不变），确保 `1440×900` 视口下折叠与展开手动添加表单均保持 `overlapPx2 === 0`；保持 `window.__MEGUMIN_STUDIO__ = { ... };` 精确 `48` 键对象字面量逐字节兼容（`Object.keys().length === 48`），在其下方 `Object.defineProperties(window.__MEGUMIN_STUDIO__, ...)`（`enumerable: false`）追加 `getLongTermMemoryState()`（返回含归一化 `item_id` 的 `ltm` 状态对象）、`triggerMemoryConsolidation(opts)`、`undoLastConsolidation()`、`createMemoryItem(payload)`、`setMemoryItemPinned(tier, itemId, pinned)`、`deleteMemoryItem(tier, itemId)`、`setMemoryPanelTab(tabId)` 共 `7` 个钩子。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`。
  - 覆盖规则与 AC：R12, R13 / AC11。
  - 当前状态：`2026-12-14` 已完成并经独立审计闭环：`8/8` 裸 `jsc -m`（`ALL_8_JSC_OK`）、`T8_06_UI_AND_NON_ENUM_HOOKS_OK 48 7`（`0` 危险 HTML/动态执行禁用词、`238` 静态 ID 闭合全部 `213` 处 `$()` 引用、`48` 键字面量与基线字节一致 + `7` 不可枚举钩子）、`DIALOGUE_CONTROLLER_T8_REST_OK calls=9 syncTimeoutMs=115000`；审计发现并立即修复 `renderMemoryProfile` 在 `ltmActive` 下删空核心画像时误回退旧 `profile.facts` 的缺陷（改以权威 `ltm.core_profile` 渲染），`test_ac11_*`（`3/3`）全绿。
  - 复核命令（预期 `8/8` 裸 `jsc -m` 通过、危险禁用词 `0` 命中、静态 `$('...')` ID 100% 闭合、可枚举钩子字面量精确 `48` 个且 `7` 个新增不可枚举钩子全部挂载、`test_ac11_*` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
bad_words = ["inner" + "HTML", "outer" + "HTML", "insertAdjacent" + "HTML", "createContextual" + "Fragment"]
xss_re = re.compile(r"\b(?:" + "|".join(bad_words) + r")\b")
for p in [studio / "index.html", *sorted((studio / "js").glob("*.js"))]:
    assert not xss_re.search(p.read_text(encoding="utf-8")), f"forbidden HTML sink token in {p}"

html = (studio / "index.html").read_text(encoding="utf-8")
static_ids = set(re.findall(r'\bid="([^"]+)"', html))
ref_ids = set(re.findall(r"\$\(\s*['\"]([^'\"]+)['\"]\s*\)", html))
missing_ids = sorted(ref_ids - static_ids)
assert not missing_ids, f"unclosed $() DOM IDs in index.html: {missing_ids}"

blk = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
assert blk, "missing __MEGUMIN_STUDIO__ literal block"
enum_hooks = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", blk.group(1), flags=re.M)
assert len(enum_hooks) == 48, f"expected 48 enumerable hooks in literal, got {len(enum_hooks)}"

for h in ("getLongTermMemoryState", "triggerMemoryConsolidation", "undoLastConsolidation", "createMemoryItem", "setMemoryItemPinned", "deleteMemoryItem", "setMemoryPanelTab"):
    assert h in html and h not in enum_hooks, f"non-enumerable hook {h} missing or leaked into 48-key literal"
print("T8_06_UI_AND_NON_ENUM_HOOKS_OK", len(enum_hooks), 7)
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task8_long_term_memory.py' -k ac11 -v
```

- [x] T8-07 双 Python（`3.12.14` 与 `3.14.6`）离线专项测试套件 `tests/test_task8_long_term_memory.py` 与既有 `13` 份测试 `202` 用例零改动全绿验证
  - 目标：编写并完善 `Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`（100% Python 标准库 + 裸 `jsc -m`，通过 `importlib.import_module("memory_consolidator")` 加载模块，全部 SQLite 读写严格置于 `tempfile.TemporaryDirectory` 隔离路径，方法名 `test_ac01_*`..`test_ac12_*` 一一对应 `AC01`–`AC12`）；核验全部 `13` 份既有测试文件、`memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json` 与 `.env.example` SHA-256 100% 零字节改动；在 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）双运行时下运行全量 `14` 份测试套件（既有 `202` 用例 + Task 8 新增用例，`0` 失败、`0` 跳过）与 `8/8` 裸 `jsc -m`，并校验测试前后正式 `data/memory.sqlite3`（精确 `4` 表、`integrity_check == 'ok'`）文件字节与逻辑摘要零变化。
  - 相关文件：`Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py`。
  - 覆盖规则与 AC：R02, R14 / AC12。
  - 当前状态：`2026-12-14` 已完成并经双运行时全量复核：`tests/test_task8_long_term_memory.py` 交付 `26` 项用例（含实机 `gemini-4-hydrogen` Schema 回归测试），`13/13` 既有测试与核心受锁文件 SHA-256 零改动；`.venv_qwen`（`3.12.14`）`Ran 228 tests in 59.097s OK`、`/Users/aqua_night/.local/bin/python3`（`3.14.6`）`Ran 228 tests in 59.080s OK`（`202` 既有 + `26` 新增，`0` 失败、`0` 跳过），`8/8` 裸 `jsc -m` 全绿，测试前后正式库 `logical_sha256=809074800517cb2f` 与字节哈希 100% 一致。
  - 复核命令（预期 `13/13` 既有测试与核心只读文件 SHA-256 零改动、双 Python 全量 `unittest discover` `> 202` 用例 `OK`、`8/8` 裸 `jsc -m` 全绿、正式库哈希前后一致）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, pathlib

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
locked_core = {
    "memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "llm_client.py": "2dd9eff6dd54de36b3e0d4440361a8e697fa95ce7028eacccab6ae0fe0d8e314",
    "prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
    "config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    ".env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    "tests/test_gemini_hydrogen.py": "92c49a239ae4640e89909ee9843834c641b5d0c2b792ceb821f3c2b93d1d46f8",
    "tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "tests/test_task2_rag_eval_matrix.py": "2549a248f2b2d675c91283b4f01e449f0dfb146a00d3e8191efe34513672587d",
    "tests/test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "tests/test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "tests/test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "tests/test_tts_low_latency.py": "cc5d35252b0618e866fed2f77437291b2c8756861ece20a0d031ed60f1311e7a",
}
for rel, sha in locked_core.items():
    assert hashlib.sha256((studio / rel).read_bytes()).hexdigest() == sha, f"locked file altered: {rel}"
existing_13 = sorted(p.name for p in (studio / "tests").glob("test_*.py") if p.name != "test_task8_long_term_memory.py")
assert len(existing_13) == 13, existing_13
print("UNTOUCHED_CORE_AND_13_TESTS_OK", len(locked_core), len(existing_13))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] T8-08 宿主机隔离库在线全链路 E2E（三模型共享记忆 + 真实 `gemini-4-hydrogen` L2 整理/撤销 + Chrome `1440×900`）、生产恢复零污染与归档交接收口
  - 目标：按 [runbook.md](runbook.md) §2、§4–§6 保持热态 `:18761` Apple MLX `8bit` Worker 零重启，以隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task8_e2e.sqlite3`（自动派生 `/tmp/megumin_task8_e2e_ltm.sqlite3`）热重载 `:8790`；在宿主机真实 `deepseek` / `gemini_flash` / `gemini_hydrogen` + 真实 `gemini-4-hydrogen`（`medium`，验证 `flex` 优先或自动单次降级 `standard`）+ MLX Qwen3-TTS + Chrome `1440×900` 下完成跨模型共享记忆、L2 睡眠整理五大职责、CJK 2-gram BM25 共同回忆按需召回、右栏三视图（`核心画像 / 共同回忆 / 未完约定`）置顶/删除/`立即整理记忆`/`撤销上次整理`、`清空短期` vs `清空全部`、`overlapPx2 === 0`、Console/Network `0` 错误及日志 `0` 密钥泄露全链路验收；验毕清理 `/tmp/megumin_task8_e2e*`，恢复生产 `:8790` 指向正式库并核验正式 `data/memory.sqlite3` 精确 `4` 表与 `logical_sha256` 零污染；回填并勾选 [checklist.md](checklist.md) `AC00..AC14`，更新 `README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（保留既有 `18` 行不变并在末尾追加）及新增 `doc/handoffs/2026-12-14-task8-implemented.md`，复跑 `T8-00`、`T7-00`、`T6-00`、`T4-00` 门禁全部退出码 `0`。
  - 相关文件：`doc/task8/{tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-14-task8-implemented.md`。
  - 覆盖规则与 AC：R03, R15, R16 / AC13, AC14。
  - 当前状态：`2026-12-14` 已完成：隔离库真实三模型 + 真实 `gemini-4-hydrogen` L2（Run 1 实证 `flex -> standard` 自动降级 `37.18s`，Run 2 实证直连 `flex` `10.14s`）+ Apple MLX `8bit` + Chrome `1440×900` E2E（`48+7` 钩子、`overlapPx2=0`、`0` 错误、`4` 张截图目视复核）及四级回滚演练全部通过；生产 `:8790`（PID `44344`）与独立 `:18761`（PID `42204`，注：原 `:8790` 子进程 `3699` 随 §4.1 `SIGTERM 3692` 由既有关停钩子退出，随后拉起独立常驻 `42204` 并贯穿 E2E 与生产恢复不变）已在线，正式库 `logical_sha256=809074800517cb2f` 零污染；全部文档与 `T8-00`/`T7-00`/`T6-00`/`T4-00` 四道门禁收口通过。
  - 复核命令（预期生产 `:8790` 与热态 `:18761` 在线、`GET /api/memory/profile` 返回旧 `9` 键 + `ltm`、正式库精确 `4` 表 `integrity=ok`、`T8-00` 与历史 `T7-00`/`T6-00`/`T4-00` 门禁全部退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:18761 -sTCP:LISTEN
lsof -nP -iTCP:8790 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; d = json.load(sys.stdin); assert d["ok"] and "facts" in d and "ltm" in d; print("LIVE_MEMORY_PROFILE_OK", sorted(d["ltm"].keys()))'
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, pathlib, re, sqlite3, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
formal = root / "Megumin_Live2D_Studio/data/memory.sqlite3"
with contextlib.closing(sqlite3.connect(f"file:{formal.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    tbls = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert tbls == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, tbls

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
