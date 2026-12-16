# Task 11：惠惠 macOS 原生悬浮桌宠真透明去白框、物理底边 0pt 贴底、单窗子舞台独立缩放与恒定尺寸避脸对话框专项加固 执行阶段

本文件按可独立验证的小粒度阶段拆分 Task 11，并内聚封装实施前只读备份（`task11_baseline/`）、独立端口 `:8791` 真机 E2E 与四级应急回滚命令，配合 [spec.md](spec.md)、[design.md](design.md) 与 [checklist.md](checklist.md) 使用（不额外扩增第 5 份 `runbook.md`；全局配置见 [project-config.md](../project-config.md)，前序基线见 [doc/task10/tasks.md](../task10/tasks.md) 与 [2026-12-15-task10-implemented.md](../handoffs/2026-12-15-task10-implemented.md)）。当前为 **实施与验收收口态（`2026-12-16`）**：全部 `8` 个阶段 `T11-00..T11-07` 与 [checklist.md](checklist.md) 全部 `AC00..AC11` 共 `12` 项已实测验收并通过勾选 `[x]`。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；所有 Swift/Xcode 命令必须显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（禁止 `sudo xcode-select`）；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1`；严禁读取或打印 `Megumin_Live2D_Studio/.env`；严禁停止或重启在线生产 `:8790`（PID `25114`）与常驻 `:18761`（PID `42204`）；严禁修改全部 `100` 处 SHA-256 只读锚点（含 `js/live2d-stage.js` 等 `7` 份受锁 JS、`14` 份 `tests/test_*.py` 共 `233` 用例、后端全部 `.py`）、`doc/task1`–`doc/task10` 及既有 `22` 份交接文档；未经用户明确授权严禁执行 `git commit` / `git push`（基线 `HEAD == 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc`）。

- [x] T11-00 四文件方案、`113` 只读锚点、Xcode 26 工具链与规划期工作区零扰动确定性门禁（R01, R12 / AC00）
  - 目标：`doc/task11/{spec,design,tasks,checklist}.md` 精确四份方案文档落盘并达成 `R01..R12 <-> AC00..AC11 <-> T11-00..T11-07` 双向零孤儿映射；[checklist.md](checklist.md) 与 [spec.md](spec.md) 的 `AC00..AC11` 1:1 同序且 `Rule` 列一致（规划期仅 `T11-00` 勾选 `[x]`，`T11-01..T11-07` 与 `checklist.md` 全部 `12` 项保持 `- [ ]` 并标注未跑标记）；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python `-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`DEVELOPER_DIR` `xcrun swiftc -parse` 语法解析与 Mermaid 语法校验；核验 `113` 处硬编码只读 SHA-256 锚点（`100` 核心/历史/单测锚点 + `doc/task9/*` `5` 份 + `doc/task10/*` `5` 份 + Task 9/9.5/10 `3` 份交接）、`22` 条交接索引行、`14` 套模型目录树摘要、三库 `4/7/4` 表结构、规划期 `Megumin_Desktop_Pet/` 与 `Megumin_Live2D_Studio/` 零字节改动及 `git` 基线 `1fcb5d8` 零未授权提交。
  - 相关文件：`doc/task11/{spec,design,tasks,checklist}.md`。
  - 覆盖规则与 AC：R01, R12 / AC00。
  - 当前状态：`2026-12-15` 已完成：实跑下方 `T11_00_GATE` 与历史 `T10-00`..`T4-00` 共七道只读门禁全部退出码 `0`（`T11_00_AC00_PLAN_GATE_OK docs=4 rules=12 acs=12 stages=8 readonly_anchors=113 handoff_rows=22 phase=planning models=14 studio_changed=0 pet_changed=0 unchecked_acs=12 backups=0 git_new_commits=0 blocks={'bash': 20, 'python': 6, 'js': 1, 'json': 0, 'sql': 0, 'swift': 1, 'mermaid': 2}`）。
  - 复核命令（全程只读；预期末行打印 `T11_00_AC00_PLAN_GATE_OK ...` 且退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'T11_00_GATE'
import contextlib, hashlib, json, os, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
pet_dir = root / "Megumin_Desktop_Pet"
cls_root = root / "classified/Megumin"
task11_dir = root / "doc/task11"
docs = [f"doc/task11/{n}.md" for n in ("spec", "design", "tasks", "checklist")]
assert sorted(p.name for p in task11_dir.iterdir() if p.name != ".DS_Store") == ["checklist.md", "design.md", "spec.md", "tasks.md"], "doc/task11 must contain strictly 4 plan files"

venv_py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
host_py = "/Users/aqua_night/.local/bin/python3"
xcode_dev = "/Applications/Xcode.app/Contents/Developer"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
assert pathlib.Path(venv_py).is_file(), f"missing venv python: {venv_py}"
assert pathlib.Path(host_py).is_file(), f"missing host python 3.14: {host_py}"
assert pathlib.Path(xcode_dev).is_dir(), f"missing Xcode developer dir: {xcode_dev}"
assert pathlib.Path(jsc_bin).is_file(), f"missing jsc binary: {jsc_bin}"

swift_env = os.environ.copy()
swift_env["DEVELOPER_DIR"] = xcode_dev
xc_ver = subprocess.run(["xcodebuild", "-version"], env=swift_env, text=True, capture_output=True)
assert xc_ver.returncode == 0 and "Xcode 26" in xc_ver.stdout, f"Xcode 26 check failed: {xc_ver.stderr}"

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
counts = {"bash": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "swift": 0, "mermaid": 0}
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

def check_swift_code(swift_src, where):
    with tempfile.TemporaryDirectory(prefix="megumin_t11_modcache_") as mod_cache_dir:
        with tempfile.NamedTemporaryFile("w", suffix=".swift", encoding="utf-8", delete=True) as tf:
            tf.write(swift_src)
            tf.flush()
            r = subprocess.run(
                ["xcrun", "swiftc", "-parse", "-module-cache-path", mod_cache_dir, tf.name],
                env=swift_env,
                text=True,
                capture_output=True,
            )
            assert r.returncode == 0, f"swiftc -parse failed in {where}: {r.stderr.strip()}"

for rel in docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"missing or empty {rel}"
    txt = p.read_text(encoding="utf-8")
    for bad_tok in unsafe_dom_tokens:
        assert bad_tok not in txt, f"unsafe DOM/eval token in {rel}: {bad_tok}"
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
            has_dev_export = "DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer" in shell_only
            for ln in shell_only.splitlines():
                sln = ln.strip()
                if not sln or sln.startswith("#"):
                    continue
                if re.search(r"\bcurl\b", sln) and ("127.0.0.1" in sln or "localhost" in sln):
                    assert "--noproxy 127.0.0.1" in sln, f"loopback curl without --noproxy 127.0.0.1 in {where}: {sln}"
                if re.search(r"(?:^|[;&|]\s*|\s)(?:swift|swiftc|xcodebuild)\b", sln):
                    assert has_dev_export, f"swift/xcodebuild command missing DEVELOPER_DIR in {where}: {sln}"
            assert not re.search(r"\$" + r"T\b", shell_only), f"dollar-T shorthand in {where}"
            for tag, hbody in heredoc_re.findall(body):
                up_tag = tag.upper()
                if "PY" in up_tag or "GATE" in up_tag:
                    py_batch.append((f"{where}:{tag}", hbody))
                    counts["python"] += 1
                elif "JS" in up_tag or "MJS" in up_tag:
                    counts["js"] += 1
                    check_js_code(hbody, f"{where}:{tag}")
                elif "SWIFT" in up_tag:
                    counts["swift"] += 1
                    check_swift_code(hbody, f"{where}:{tag}")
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
        elif lang == "swift":
            counts["swift"] += 1
            check_swift_code(body, where)
        elif lang == "mermaid":
            counts["mermaid"] += 1
            mlines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
            assert mlines, f"empty mermaid in {where}"
            head = mlines[0].split()[0]
            assert head in ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram", "xychart-beta"), f"unsupported mermaid type {head} in {where}"
            assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", body), f"html tag in mermaid {where}"
        else:
            assert lang in ("", "text", "plaintext", "html", "css", "xml", "plist", "markdown", "md"), f"unchecked fence language {lang!r} in {where}"

driver = (
    "import ast, json, sys\n"
    "items = json.loads(sys.stdin.read())\n"
    "for name, code in items:\n"
    "    compile(ast.parse(code, filename=name), name, 'exec')\n"
)
for exe in (venv_py, host_py):
    r = subprocess.run([exe, "-W", "error::SyntaxWarning", "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr.strip()}"

spec = strip_fences((root / "doc/task11/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 sections mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 13)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC table header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 12)]
assert [a for a, _ in ac_rows] == exp_acs, f"AC order mismatch {ac_rows}"
assert ac_rows[0][1].strip() == "计划文件规范", f"AC00 rule column mismatch: {ac_rows[0]}"
spec_map = {a: re.findall(r"R\d{2}", c) for a, c in ac_rows[1:]}
locked_map = {
    "AC01": ["R01", "R02"],
    "AC02": ["R03"],
    "AC03": ["R04"],
    "AC04": ["R05"],
    "AC05": ["R06"],
    "AC06": ["R07"],
    "AC07": ["R08"],
    "AC08": ["R09"],
    "AC09": ["R02", "R10"],
    "AC10": ["R11"],
    "AC11": ["R12"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "orphan rules not covered by AC01..AC11"

design = (root / "doc/task11/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T11-{i:02d}" for i in range(0, 8)]
required_design_tokens = [
    "已核实代码事实", "默认设计值", "估算值",
    "DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer",
    "_setDrawsBackground:", "setDrawsBackground:", "takeSnapshot",
    "characterBounds", "stageRect", "160×240", "340px",
    "ResizeHandlesOverlayView", "NSCursor.arrow",
    "MEGUMIN_USER_DEFAULTS_SUITE", "audio_playing", "cachedOCRResult",
    "suite_task11_pet_ux.py", "task11_baseline",
]
for tok in exp_rules + exp_acs + exp_tasks:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design.md missing ID {tok}"
for tok in required_design_tokens:
    assert tok in design, f"design.md missing required token: {tok}"

bdir11 = studio / "data/backups/task11_baseline"
phase = "implementation" if bdir11.exists() else "planning"

tasks_raw = (root / "doc/task11/tasks.md").read_text(encoding="utf-8")
tasks = strip_fences(tasks_raw)
rows = re.findall(r"^- \[([ xX])\] (T11-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order mismatch {rows}"
locked_cov = {
    "T11-00": ({"R01", "R12"}, {"AC00"}),
    "T11-01": ({"R01", "R02", "R08"}, {"AC01", "AC07"}),
    "T11-02": ({"R03"}, {"AC02"}),
    "T11-03": ({"R05"}, {"AC04"}),
    "T11-04": ({"R04", "R08"}, {"AC03", "AC07"}),
    "T11-05": ({"R06", "R07", "R09"}, {"AC05", "AC06", "AC08"}),
    "T11-06": ({"R02", "R10"}, {"AC01", "AC09"}),
    "T11-07": ({"R11", "R12"}, {"AC10", "AC11"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T11-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T11-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs exactly one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got} != {locked_cov[sid]}"
    if sid == "T11-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert t00_checked, "T11-00 must be checked after planning gate self-check"
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "T11-01..T11-07 must cover R01..R12 and AC01..AC11"

chk_raw = (root / "doc/task11/checklist.md").read_text(encoding="utf-8")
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

# 113 immutable readonly anchors = 100 Task 9/10 anchors + 5 doc/task9/* + 5 doc/task10/* + 3 Task 9/9.5/10 handoffs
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
    "doc/task9/spec.md": "311b9ddfcdb84aa2cbd130e19b81c7d37af661dfd2ab6d0cff410e6f06a2af6b",
    "doc/task9/design.md": "fda735e65ed0b19f7871d95f2ae4ddbe79d6aa9ef9e26c8b87c37f49c5919856",
    "doc/task9/tasks.md": "702c210bb5a2f64e3ddd65f6bcc7f50dda0f4b44fb5820ce8935fb91f6244a7e",
    "doc/task9/checklist.md": "fbf22289d6c8d32df85352c06cd608c186ffc1679c8378afa7549492e9236180",
    "doc/task9/runbook.md": "a3e3fe95366147cd56704260617cb48ae757585fade9a50c5678f989ae2a1d09",
    "doc/task10/spec.md": "ffef73426f2efc32aa244f4726e3e589a4fe79d67de89009886950fe09fb9f37",
    "doc/task10/design.md": "cf500de1d7c5ce328fda44a55c8f948c509b436eb327f760a87378ce4a60e51b",
    "doc/task10/tasks.md": "11bd495caa6dd7296570c35497148c949f800aac75f3f451eb7d2924858c550a",
    "doc/task10/checklist.md": "03a2c7ab8c3be59f138f03bccbfcc98f6d83810a87ffc7772fbd9b77df318b32",
    "doc/task10/runbook.md": "b9c1c61eae8ce9c0b43d7847107ee4ee2f7fe8349035dd413d0d62a2201b4aaf",
    "doc/handoffs/2026-12-15-task9-implemented.md": "b1eb5e9d7d59fd400cd67f36c1ca8c28dc57ab9b9c329b47961d940b23e9ccf3",
    "doc/handoffs/2026-12-15-task9_5-remediation.md": "2d194bfaff5273bfd2f072c726410a89f9124934cda83d86b1bde7b6661fb9f1",
    "doc/handoffs/2026-12-15-task10-implemented.md": "fc4eaae40d5732807ed5d009e5384d2648702b3b3d1fbc850404c80d246a48a6",
}
assert len(anchors) == 113, len(anchors)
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
    ("2026-12-15-task9-implemented.md", "69e8667e265512372761a7ecbc046077059b852d97f16fef07265e21bd23d78c"),
    ("2026-12-15-task9_5-remediation.md", "3fe23c332277a2b3d305d76b7d2532d10acb1d8cc3d32d622d8dc82e5ece4df5"),
    ("2026-12-15-task10-implemented.md", "b4fcc1f2e1aff7c0ae6c4caab0c8cf1497ea8176aed8a93de073405052f29d7d"),
]
assert len(hist_rows) == 22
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
models = sorted(p.parent for p in cls_root.glob("*/*/*.model3.json"))
assert len(models) == 14 and not (cls_root / "04_Other_Source_FullBody").exists(), f"expected 14 models, got {len(models)}"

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

studio_t10_snapshot = (60, "c39e2bc1e0c0f7076ceab95f8133513283b683dccd21f2d51d0c4cebeb0fdb8c")
pet_src_t10_snapshot = (13, "c34a07fbc8696cbb78b94f0ae39a22740b0b009429f9455a8ea50a5076a25dbd")
pet_tst_t10_snapshot = (6, "f1156d59b3f4ae79e0361af2f028af725d87be38b85ef7285215f719f8651dfa")
studio_changed = int(tree_digest(studio, studio_skip) != studio_t10_snapshot)
pet_changed = int(
    tree_digest(pet_dir / "Sources/MeguminDesktopPet", cls_skip) != pet_src_t10_snapshot
    or tree_digest(pet_dir / "Tests/MeguminDesktopPetTests", cls_skip) != pet_tst_t10_snapshot
)

planning_entry_shas = {
    "README.md": "9e1fc61694071ccc7cd6637f2a20ee885a6dd9d560e0ac9dbbb13819ead05a88",
    "doc/project-config.md": "4490a46df3615b321fb7fd440dc354e668cb12773617208fc044f31426434980",
    "doc/handoffs/README.md": "f630dbf352eb17b95f5bfeac1afed09c2ad67cee68262a4a1019cfcef719b6ab",
}
allowed_preexisting_porcelain = {
    "M Megumin_Live2D_Studio/config/llm_config.json",
    "M Megumin_Live2D_Studio/index.html",
    "M Megumin_Live2D_Studio/js/audio-dynamics.js",
    "M Megumin_Live2D_Studio/js/dialogue-controller.js",
    "M Megumin_Live2D_Studio/js/lipsync-engine.js",
    "M Megumin_Live2D_Studio/js/live2d-stage.js",
    "M Megumin_Live2D_Studio/js/tts-audio-bus.js",
    "M Megumin_Live2D_Studio/memory_consolidator.py",
    "M Megumin_Live2D_Studio/server.py",
    "M Megumin_Live2D_Studio/style.css",
    "M Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py",
    "M Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py",
    "M Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py",
    "M Megumin_Live2D_Studio/tests/test_task7_costume_system.py",
    "M Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py",
    "M Megumin_Live2D_Studio/tests/test_tts_low_latency.py",
    "M README.md",
    "M doc/handoffs/README.md",
    "M doc/project-config.md",
    "?? Megumin_Desktop_Pet/",
    "?? Megumin_Live2D_Studio/agent_brain.py",
    "?? Megumin_Live2D_Studio/realtime_hub.py",
    "?? Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py",
    "?? Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py",
    "?? doc/handoffs/2026-12-15-task10-implemented.md",
    "?? doc/handoffs/2026-12-15-task9-implemented.md",
    "?? doc/handoffs/2026-12-15-task9_5-remediation.md",
    "?? doc/task10/",
    "?? doc/task9/",
}

backups = 0
if phase == "planning":
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during Task 11 planning"
    assert pet_changed == 0, "Megumin_Desktop_Pet modified during Task 11 planning"
    for rel, sha in planning_entry_shas.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"entry doc altered during planning: {rel}"
    assert not checked_biz, f"business stages must stay unchecked during planning: {checked_biz}"
    assert not checked_acs, f"checklist.md items must ALL stay unchecked during planning: {checked_acs}"
    gporcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], text=True, capture_output=True, check=True).stdout.splitlines()
    for ln in gporcelain:
        norm = ln.strip()
        if norm.startswith("?? doc/task11"):
            continue
        assert norm in allowed_preexisting_porcelain, f"unexpected working-tree change during planning: {ln!r}"
else:
    mpath = bdir11 / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    backups = len(manifest)
    assert backups >= 9, f"expected >= 9 backed-up files in task11_baseline, got {backups}"
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        assert meta["backup_file"].endswith(".bak") and not meta["backup_file"].endswith(".py")
        bak = bdir11 / meta["backup_file"]
        raw = bak.read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
        assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not 0444: {rel}"

assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exact 8 js modules"
assert len(list((studio / "tests").glob("test_*.py"))) == 14, "must keep exact 14 existing test_*.py files"
assert len((studio / "realtime_hub.py").read_text(encoding="utf-8").splitlines()) < 800, "realtime_hub.py must stay < 800 lines"

with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c1:
    t1 = {r[0] for r in c1.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert t1 == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, t1
with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory_ltm.sqlite3').resolve()}?mode=ro", uri=True)) as c2:
    t2 = {r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert len(t2) == 7, t2
with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/agent_state.sqlite3').resolve()}?mode=ro", uri=True)) as c3:
    t3 = {r[0] for r in c3.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert len(t3) == 4, t3

base_head = "1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc"
assert (root / ".git").exists() and not (studio / ".git").exists()
git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", base_head + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
if phase == "planning":
    assert git_new == 0, f"{git_new} unauthorized commits during planning"

print(
    f"T11_00_AC00_PLAN_GATE_OK docs={len(docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)} phase={phase} "
    f"models={len(models)} studio_changed={studio_changed} pet_changed={pet_changed} "
    f"unchecked_acs={len(exp_acs) - len(checked_acs)} backups={backups} git_new_commits={git_new} blocks={counts}"
)
T11_00_GATE
```

- [x] T11-01 实施前 `task11_baseline/` 只读备份（`0o444` `.bak`）、正式三库只读巡检与 `UserDefaults` 端口级隔离底座（R01, R02, R08 / AC01, AC07）
  - 目标：在修改任何业务源码前，先只读巡检在线 `:8790`（PID `25114`）、`:18761`（PID `42204`）与正式三库（`4/7/4` 表）完整性，并将待修改的 `index.html`、`style.css` 及 `Megumin_Desktop_Pet/` 待改 `.swift` 原件以 `0o444` `.bak` + `manifest.sha256.json`（零 `.py` 后缀，不触碰 `task9_baseline/`、`task10_baseline/` 与 `.env`）封存至 `Megumin_Live2D_Studio/data/backups/task11_baseline/`；随后在 `PetContracts.swift` 与 `PetAppDelegate.swift` 落地 `MEGUMIN_USER_DEFAULTS_SUITE` 环境变量与非 `8790` 端口自动隔离 `UserDefaults(suiteName:)`，根除 `:8791` 测试污染正式用户偏好。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task11_baseline/`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`。
  - 覆盖规则与 AC：R01, R02, R08 / AC01, AC07。
  - 当前状态：`2026-12-16` 已完成：`TASK11_BASELINE_BACKUP_OK 12`（`0o444` `.bak` + `manifest.sha256.json`）、生产 `:8790`（PID `25114`）/`:18761`（PID `42204`）在线且三库 `4/7/4` `integrity_check == ok`；`PetRuntimeConfig.userDefaultsSuiteName` / `makeUserDefaults()` 端口隔离已落地并通过单测与 `:8791` 真机实证。
  - 验证命令（备份脚本在实施期仅首次执行一次）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, os, pathlib, shutil, sqlite3

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task11_baseline"
mpath = bdir / "manifest.sha256.json"
assert not mpath.exists(), "task11_baseline already exists; never overwrite baseline"

targets = [
    "Megumin_Live2D_Studio/index.html",
    "Megumin_Live2D_Studio/style.css",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/MenuStatusBarAndRegionCaptureTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PerceptionProactiveAndHabitTests.swift",
]
bdir.mkdir(parents=True, exist_ok=True)
manifest = {}
for rel in targets:
    assert ".env" not in rel, rel
    src = root / rel
    assert src.is_file(), f"missing backup source: {rel}"
    dst = bdir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    os.chmod(dst, 0o444)
    manifest[rel] = {
        "backup_file": dst.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.chmod(mpath, 0o444)

for db_rel, exp_cnt in (("data/memory.sqlite3", 4), ("data/memory_ltm.sqlite3", 7), ("data/agent_state.sqlite3", 4)):
    db_p = (studio / db_rel).resolve()
    with contextlib.closing(sqlite3.connect(f"file:{db_p}?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tbls = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        assert len(tbls) == exp_cnt, (db_rel, tbls)
print("TASK11_BASELINE_BACKUP_OK", len(manifest))
PY
```

- [x] T11-02 `WKWebView` 私有 `_setDrawsBackground:` 真透明根治、`<head>` 首屏零残框与免 TCC `takeSnapshot` 像素 Alpha 自证探针（R03 / AC02）
  - 目标：在 `PetPanelController.configureTransparentWebView(_:)` 修正 `_setDrawsBackground:` 选择子判定并调用 `setValue(false, forKey: "drawsBackground")`，在 `PetWebView` 重写 `override public var isOpaque: Bool { false }`，显式清空 `panel.contentView` 容器与 `ResizeHandlesOverlayView` 图层背景并置 `layer.isOpaque = false`，在 `PetWebBridge` 的 `didCommit`/`didFinish` 幂等重申透明设置；在 `index.html` `<head>` 注入同步 `?mode=pet` 类挂载脚本与 `style.css` `html.pet-mode { color-scheme: dark; background: transparent !important; }` 根除首屏暗框闪烁；新增基于 `WKWebView.takeSnapshot(with:)` 的免录屏 TCC 四角/中心 RGBA 内存像素透明自检辅助器（及可选 `MEGUMIN_PET_TRANSPARENCY_PROBE_PATH` JSON 诊断输出，零图片落盘）。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：R03 / AC02。
  - 当前状态：`2026-12-16` 已完成：`_setDrawsBackground:` KVC、`PetWebView.isOpaque = false`、容器/手柄清透图层、`didCommit`/`didFinish` 重申、`<head>` 同步 `html.pet-mode` 及 `PetTransparencyProbe` 免 TCC `takeSnapshot` 探针落地；无条件 XCTest 与 `:8791` 真机探针均实测 `drawsBackground=false`、`webViewIsOpaque=false`、`maxCornerAlpha=0`、`centerAlpha=1.0`。
  - 验证命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelGeometryAndResizeTests"
```

- [x] T11-03 单窗子舞台方案 A：人物 `[160×240, 840×1260]` 独立缩放、`stageRect` `96×144` 高精度穿透、`8` 手柄紧贴人物框与光标复位（R05 / AC04）
  - 目标：在单一透明 `PetPanel` + 单一 `PetWebView` 内解耦 `characterSize`（`[160×240, 840×1260]` pt，默认 `420×630` pt）与外层承载包络 `panel.frame.size`（最小 `364×460` pt），保持 `⌥ + 滚轮`、触控板 `magnify`、`8` 手柄拖拽三重缩放锚定人物真实脚底屏幕中心点零漂移；前端 `html.pet-mode #stage-area` 按 `--pet-char-w`/`--pet-char-h`/`--pet-stage-left`/`--pet-stage-bottom` 渲染紧凑子视口（零改 `js/live2d-stage.js`，触发 `stage.app?.resize?.()` 与 `setCameraMode('full', { immediate: true })`），`alphaMaskUpdate` 同步携带归一化 `stageRect` 与 `characterBounds`；`AlphaHitMaskTracker` 将 `96×144` 1-bit 掩码 `100%` 映射于 `stageRect`（缩至 `160×240` 时单格精度 `1.67pt`，外部扩展透明区 `O(1)` 穿透），`ResizeHandlesOverlayView` 紧贴 `characterStageFrame` 绘制并隐藏 `pet-mode` 冗余 `#petResizeFrameHint` 描边，离开手柄或退出缩放模式立即恢复 `NSCursor.arrow.set()`。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：R05 / AC04。
  - 当前状态：`2026-12-16` 已完成：单窗子舞台方案 A（`[160×240, 840×1260]` 脚底中心锚定三重缩放、`stageRect`/`characterBounds` `96×144` `1.67pt/格` 穿透、`ResizeHandlesOverlayView` 紧贴 `stageFrameInPanel`、隐藏 `#petResizeFrameHint` 保留 DOM ID 与 `NSCursor.arrow.set()` 复位）已落地并通过 `AlphaHitAndImeFocusTests` 与 `suite_task11 -k ac04`。
  - 验证命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "AlphaHitAndImeFocusTests"
```

- [x] T11-04 基于 `characterBounds` 的物理屏幕底边 `0pt` 贴底钳位、边缘滑移、刘海屏全屏判定、非置顶跨 Space 防丢与状态栏一键找回（R04, R08 / AC03, AC07）
  - 目标：升级 `PetPanelGeometry` 为基于人物可见屏幕外框 `characterScreenRect` 的多显示器钳位——允许双脚直贴目标显示器物理最底边 `screen.frame.minY`（`0pt` 零空气垫，消除 `84pt` Dock 禁区与画布内 `5%` 脚底透明留白）、顶边不越过 `screen.visibleFrame.maxY`、左右直贴屏幕侧边并保留 `>= 60%` 躯干防丢，且靠近左右屏边时自动在 `panel.frame` 内水平滑移 `stageOffsetX` 保全 `340px` UI 卡片不出屏；修复 `PetPanelController` 与 `ScreenPerceptionEngine` 对 `32pt` 刘海屏原生全屏窗口（`950pt` 高）的识别；将 `applyAlwaysOnTop(false)` 升级为 `level = .normal` + `[.canJoinAllSpaces, .stationary, .ignoresCycle]` 根治切 Space 滞留旧桌面（`x = 4595`）；在顶部 `NSStatusItem` 菜单新增「重置位置与默认大小」（保持右键菜单精确 `8` 项不变）。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`。
  - 覆盖规则与 AC：R04, R08 / AC03, AC07。
  - 当前状态：`2026-12-16` 已完成：`characterScreenRect.minY == 0.0pt` 贴底钳位、`stageOffsetX` 左右边缘滑移、`32pt` 刘海屏 `950pt` 全屏判定、`applyAlwaysOnTop(false)` `.canJoinAllSpaces` 及状态栏「重置位置与默认大小」（右键保持 `8` 项）已全部通过 `PanelGeometryAndResizeTests`、`MenuAndStatusBarTests`、`ScreenPerceptionAndRedactionTests` 与 `:8791` 真机实测。
  - 验证命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "MenuAndStatusBarTests"
```

- [x] T11-05 `340px` 恒定输入框、帽尖上方/自动侧挂避脸气泡与 L2 确认卡、`pet-mode` 气泡报错引导、长语音 `audio_playing` 忙态同步及 P2 卫生加固（R06, R07, R09 / AC05, AC06, AC08）
  - 目标：在 `#petOverlayRoot` 实现 `#petMiniInputBar` 恒定 `340px` 宽（贴底时按 `--pet-safe-bottom` 自动上抬防裁切）与 `#petBubbleCard`/`#petL2ConfirmBar` 恒定 `320~340px` 宽（`#petBubbleText` `max-height: 148px` 可滚动，默认浮于帽尖上方、近屏幕顶边自动切换左右肩旁侧挂避脸）；将 `pet-mode` 下贴图/传图校验、暂存失败、L2 确认失败、换装异常及原生框选 `.permissionDenied`/`.failed`（`regionCaptureFailed`）统一转为 `4~4.5s` 纯文本非主动提示气泡；在 `index.html` 真实运行期将多段语音播报 `audio_playing: true/false` 同步至 `/api/sync/activity` 与 `meguminPet` -> `BackendSupervisor`/`ScreenPerceptionEngine`；完成 `cachedOCRResult` 即时脱敏与 `L0`/`stop()` 清空、后端延迟上线自动 `reload()` 及 `MainActor.assumeIsolated` 线程守卫。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift`。
  - 覆盖规则与 AC：R06, R07, R09 / AC05, AC06, AC08。
  - 当前状态：`2026-12-16` 已完成：恒定 `340px` 输入框与 `336px`/`320px` 避脸气泡/L2 卡（含独立审计发现的 `420×630`/`220×330` 双卡净空抬升至 `220pt` + 侧挂 `>= 324px` 净空双端守卫闭环）、`notifyPetTransientNotice` 与 `regionCaptureFailed`、`audio_playing` 双路 `4s` 心跳同步、`cachedOCRResult` 即时脱敏/清空、慢启动 `reload()` 与 `Thread.isMainThread` 守卫全部落地并通过单测。
  - 验证命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "ScreenPerceptionAndRedactionTests"
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "RegionCaptureAndBridgeTests"
```

- [x] T11-06 Swift 原生扩展单测、`suite_task11_pet_ux.py` 跨端契约套件、打包重签与全量离线回归（R02, R10 / AC01, AC09）
  - 目标：在 `Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/` 补齐无跳过 `drawsBackground == false` & `isOpaque == false`、`0pt` 贴底与 `stageOffsetX` 边缘滑移、`[160×240, 840×1260]` 子舞台缩放与 `1.67pt/格` 掩码命中、光标复位、刘海屏 `950pt` 全屏判定、非置顶 `.canJoinAllSpaces`、端口隔离 `UserDefaults`、状态栏找回、`.permissionDenied` 框选通知、`audio_playing` 忙态、`cachedOCRResult` 即时脱敏/清空与慢启动自动 `reload()` 单测；新建 `Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`（`100%` 标准库 + 裸 `jsc -m` + `importlib.import_module`）；执行 `build_app.sh` 重编签名 `MeguminDesktopPet.app`，并跑通全量 Swift 单测、双 Python `233` 既有单测 + `suite_task9` + `suite_task10` + `suite_task11` 及 `8/8` 裸 `jsc -m` 全绿，确认正式三库零污染。
  - 相关文件：`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/*.swift`、`Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py`、`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`。
  - 覆盖规则与 AC：R02, R10 / AC01, AC09。
  - 当前状态：`2026-12-16` 已完成：`build_app.sh` `BUILD_APP_OK`（`8.83s`，`2.6M` `arm64` `com.megumin.desktop-pet` ad-hoc）、Swift XCTest **`85/85 OK`**（`0` 跳过）、双 Python `3.12.14` / `3.14.6` 既有 `test_*.py` **`233/233 × 2`** + `suite_task*.py` **`55/55 × 2`**（`39+10+6`，`-W error::ResourceWarning` 干净）与 `8/8` 裸 `jsc -m` 全绿（合计 `661/661`），正式三库 SHA-256 零变化。
  - 验证命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
  "$py_exe" -m unittest discover -s Megumin_Live2D_Studio/tests -p 'suite_task*.py' -v
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] T11-07 宿主机独立 `:8791` 隔离三库 + 隔离 `UserDefaults` 真机 E2E、原生窗透明实证、Task 10 `AC14` 联测收口、四级回滚演练与交接归档（R11, R12 / AC10, AC11）
  - 目标：全程不触碰在线生产 `:8790`（PID `25114`）并复用常驻 `:18761`（PID `42204`），以独立 `:8791` + `/tmp/megumin_task11_e2e.sqlite3` 隔离三库 + 端口自动隔离 `UserDefaults` 拉起 `MeguminDesktopPet.app` 与 Chrome `1440×900` 工作台：实测 `WKWebView.takeSnapshot` 内存四角 `alpha == 0` 探针与（录屏授权后）`screencapture -l` 原生窗截屏、`0pt` 物理底边贴底、`160×240` 最小尺寸下 `340px` 固定输入框与 `320~340px` 帽尖/侧挂避脸气泡、穿透手感、三重缩放、中日文 IME、全屏 Space、状态栏找回与长语音防插嘴；一并复测收口 Task 10 `AC14` 遗留 `3` 项（上游 `gemini-4-hydrogen` 看图 + `POST /api/perception/screen_frame`、EventKit TCC 真实授权读写、桌面交互与原生窗截屏）；清理 `:8791` 与临时文件后，在 `/tmp` 隔离沙盒演练四级应急回滚，复跑 `T11-00` 及 `T10`–`T4` 全七道门禁 `rc=0`，按授权更新 `README.md`、`doc/project-config.md` 并追加 `doc/handoffs/` 交接记录。
  - 相关文件：`doc/task11/checklist.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/2026-12-16-task11-implemented.md`、`doc/handoffs/README.md`（保持 `doc/task10/checklist.md` 113 锚点零改动）。
  - 覆盖规则与 AC：R11, R12 / AC10, AC11。
  - 当前状态：`2026-12-16` 已完成：`:8791` 真机 E2E 实测 `takeSnapshot`（四角/中点 `a=0`、中心 `a=1.0`）与 `screencapture -x -l 13585`（`rc=0`, `97,201B`, 四角 `a=0`）双真透明、`160×240` 贴底 `characterScreenRect.y == 0.0pt`、Chrome `364×460` 实测 `#petMiniInputBar=340px` / `#petBubbleCard=336px` / 面部重叠 `0 px²`、`SIGTERM 8.17ms` / `SIGINT 18.51ms` `rc=0` 零误杀；Task 10 `AC14` 实测 `gemini-4-hydrogen` 在线看图 `HTTP 200`（`7490.8ms`）与 `screencapture -l` 双通过，EventKit TCC 如实记录 `not_determined`；四级回滚演练 `4/4` 通过、七道门禁 `ALL_7_PLAN_GATES_OK`、生产 `:8790`（`25114`）/`:18761`（`42204`）与正式三库/正式 `UserDefaults` 零污染。
  - 验证与四级回滚演练命令（含 `:8791` 隔离启动、清理与 `/tmp` 沙盒回滚演练）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1. 启动隔离 :8791 网关与自动隔离 UserDefaults 的真机桌宠（不碰生产 :8790 与 :18761）
rm -f /tmp/megumin_task11_e2e*.sqlite3* /tmp/megumin_t11_alpha_probe.json
STUDIO_PORT=8791 LLM_MEMORY_DB_PATH=/tmp/megumin_task11_e2e.sqlite3 ./Megumin_Live2D_Studio/start.sh --host 127.0.0.1 --port 8791 > /tmp/megumin_task11_e2e_8791.log 2>&1 &
sleep 1.5
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8791/api/status' && echo ""
MEGUMIN_STUDIO_PORT=8791 MEGUMIN_TTS_PORT=18761 MEGUMIN_PET_TRANSPARENCY_PROBE_PATH=/tmp/megumin_t11_alpha_probe.json ./Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/MacOS/MeguminDesktopPet &
sleep 3.0
# 2. 退出隔离桌宠并仅关闭 :8791 隔离网关，核验生产 :8790 / :18761 100% 存活
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time
for raw in subprocess.run(["pgrep", "-f", "MeguminDesktopPet"], text=True, capture_output=True).stdout.split():
    pid = int(raw)
    os.kill(pid, signal.SIGTERM)
time.sleep(0.5)
out = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8791", "-sTCP:LISTEN"], text=True, capture_output=True).stdout
for raw in out.split():
    pid = int(raw)
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "Megumin_Live2D_Studio/server.py" in cmd and "8791" in cmd:
        os.kill(pid, signal.SIGTERM)
time.sleep(0.8)
PY
rm -f /tmp/megumin_task11_e2e*.sqlite3* /tmp/megumin_task11_e2e_8791.log
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
# 3. 隔离沙盒演练 task11_baseline 第三级源码回滚校验（零改真实工作区）
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, os, pathlib, shutil, tempfile
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task11_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
with tempfile.TemporaryDirectory(prefix="megumin_t11_rollback_drill_") as td:
    td_path = pathlib.Path(td)
    for rel, meta in manifest.items():
        bak = bdir / meta["backup_file"]
        assert hashlib.sha256(bak.read_bytes()).hexdigest() == meta["sha256"], rel
        dst = td_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bak, dst)
        os.chmod(dst, 0o644)
    print("DRILL_T11_L3_BASELINE_RESTORE_OK", len(manifest))
PY
```
