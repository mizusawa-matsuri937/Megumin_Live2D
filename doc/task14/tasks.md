# Task 14：惠惠桌宠 L4 实机哑火全链路根治、看屏菜单“双 L4 / L3+L4 同勾”重构与 L1–L3 按需看屏零编造防幻觉硬门禁 执行阶段

本文件按可独立验证的小粒度阶段拆分 Task 14，并内聚封装实施前只读备份（`task14_baseline/`）、独立端口 `:8791` 真机 E2E、在线 `:8790` 保 TTS 平滑热重载与原子回滚命令，配合 [spec.md](spec.md)、[design.md](design.md) 与 [checklist.md](checklist.md) 使用（全局配置见 [project-config.md](../project-config.md)，前序基线见 [doc/task13/tasks.md](../task13/tasks.md) 与 [2026-12-16-task13-implemented.md](../handoffs/2026-12-16-task13-implemented.md)）。当前为 **已完成实施与验收归档态（`2026-12-16`）**：`T14-00..T14-07`（`8/8`）与 [checklist.md](checklist.md) `AC00..AC10`（`11/11`）全部实测通过并勾选 `[x]`。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；所有 Swift/Xcode 命令必须显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（禁止 `sudo xcode-select`）；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1`；严禁读取或打印 `Megumin_Live2D_Studio/.env`；严禁停止或重启常驻 `:18761` Qwen3-TTS Worker；开发与测试期严禁扰动在线 `:8790` 与正式三库（仅在 `T14-07` 全量验收通过后平滑热重载 `:8790`）；严禁修改全部 `133` 处 SHA-256 只读锚点（含全部 `8` 份 `js/*.js`、`14` 份 `tests/test_*.py` 共 `233` 用例、`suite_task{9,10,11,12}*.py`、`persona.txt`、`llm_client.py`、`memory_store.py`、`rag_retriever.py`、`doc/task1`–`doc/task13` 及既有 `25` 份交接文档）；未经用户明确授权严禁执行 `git commit` / `git push`（基线 `HEAD == 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc`）。

- [x] T14-00 四文件方案、`133` 只读锚点、Xcode 26 工具链与规划期工作区零扰动确定性门禁（R01, R10 / AC00）
  - 目标：`doc/task14/{spec,design,tasks,checklist}.md` 精确四份方案文档落盘并达成 `R01..R10 <-> AC00..AC10 <-> T14-00..T14-07` 双向零孤儿映射；[checklist.md](checklist.md) 与 [spec.md](spec.md) 的 `AC00..AC10` 1:1 同序且 `Rule` 列一致（规划期仅 `T14-00` 勾选 `[x]`，`T14-01..T14-07` 与 `checklist.md` 全部 `11` 项保持 `- [ ]`）；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python `-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`DEVELOPER_DIR` `xcrun swiftc -parse` 语法解析与 Mermaid 语法校验；核验 `133` 处硬编码只读 SHA-256 锚点、`25` 条历史交接索引行、`14` 套模型目录树、正式三库 `4/7/4` 表结构、规划期 `Megumin_Desktop_Pet/` 与 `Megumin_Live2D_Studio/` 零字节改动及 `git` 基线 `1fcb5d8` 零未授权提交。
  - 相关文件：`doc/task14/{spec,design,tasks,checklist}.md`。
  - 覆盖规则与 AC：R01, R10 / AC00。
  - 当前状态：`2026-12-16` 已完成：实跑下方 `T14_00_GATE` 与历史 `T13-00`..`T4-00` 共十道只读计划门禁全部退出码 `0`（`T14_00_AC00_PLAN_GATE_OK docs=4 rules=10 acs=11 stages=8 readonly_anchors=133 handoff_rows=25 phase=planning models=14 studio_changed=0 pet_changed=0 unchecked_acs=11 backups=0 git_new_commits=0 blocks={'bash': 19, 'python': 4, 'js': 1, 'json': 0, 'sql': 0, 'swift': 1, 'mermaid': 1}`，`ALL_10_PLAN_GATES_OK`）。
  - 复核命令（全程只读；预期末行打印 `T14_00_AC00_PLAN_GATE_OK ...` 且退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'T14_00_GATE'
import contextlib, hashlib, json, os, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
pet_dir = root / "Megumin_Desktop_Pet"
cls_root = root / "classified/Megumin"
task14_dir = root / "doc/task14"
docs = [f"doc/task14/{n}.md" for n in ("spec", "design", "tasks", "checklist")]
assert sorted(p.name for p in task14_dir.iterdir() if p.name != ".DS_Store") == ["checklist.md", "design.md", "spec.md", "tasks.md"], "doc/task14 must contain strictly 4 plan files"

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
    with tempfile.TemporaryDirectory(prefix="megumin_t14_modcache_") as mod_cache_dir:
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

spec = strip_fences((root / "doc/task14/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 sections mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 11)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC table header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 11)]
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
    "AC08": ["R03", "R05", "R06", "R07"],
    "AC09": ["R02", "R09"],
    "AC10": ["R02", "R09", "R10"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "orphan rules not covered by AC01..AC10"

design = (root / "doc/task14/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T14-{i:02d}" for i in range(0, 8)]
required_design_tokens = [
    "已核实代码事实", "默认设计值", "估算值",
    "DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer",
    "probeLiveCapturePermission", "sendScreenPermissionAlert",
    "_EXPLICIT_SCREEN_WATCH_RE", "can_see_screen_content",
    "prefer_pet", "healIdleErrorStateBeforeProactive",
    "suite_task14_l4_watch_menu_and_antihallucination.py", "task14_baseline",
]
for tok in exp_rules + exp_acs + exp_tasks:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design.md missing ID {tok}"
for tok in required_design_tokens:
    assert tok in design, f"design.md missing required token: {tok}"

bdir14 = studio / "data/backups/task14_baseline"
phase = "implementation" if bdir14.exists() else "planning"

tasks_raw = (root / "doc/task14/tasks.md").read_text(encoding="utf-8")
tasks = strip_fences(tasks_raw)
rows = re.findall(r"^- \[([ xX])\] (T14-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order mismatch {rows}"
locked_cov = {
    "T14-00": ({"R01", "R10"}, {"AC00"}),
    "T14-01": ({"R01", "R02"}, {"AC01"}),
    "T14-02": ({"R03", "R04", "R06", "R07"}, {"AC02", "AC03", "AC05", "AC06"}),
    "T14-03": ({"R05", "R08"}, {"AC04", "AC07"}),
    "T14-04": ({"R06", "R07"}, {"AC05", "AC06", "AC08"}),
    "T14-05": ({"R01", "R03", "R04", "R05", "R06", "R07", "R08", "R09"}, {"AC01", "AC02", "AC03", "AC04", "AC05", "AC06", "AC07", "AC08"}),
    "T14-06": ({"R02", "R09"}, {"AC09"}),
    "T14-07": ({"R02", "R09", "R10"}, {"AC10"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T14-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T14-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs exactly one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got} != {locked_cov[sid]}"
    if sid == "T14-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert t00_checked, "T14-00 must be checked after planning gate self-check"
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "T14-01..T14-07 must cover R01..R10 and AC01..AC10"

chk_raw = (root / "doc/task14/checklist.md").read_text(encoding="utf-8")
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

# 133 immutable readonly anchors = 128 T13 anchors + 4 doc/task13/* + 1 T13 handoff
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
    "Megumin_Live2D_Studio/js/dialogue-controller.js": "6bd8b178b1a4f52034730def99dd5ea330120c2b216daef5239891e201331433",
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
    "Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py": "83ce8f16ce0be9a8156fe35993336004d934749640d8399bfca4ed84de8ba39c",
    "Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py": "362c2e31950f273e3dba646daf61a6075a09bdb5c31d97b305939a13679da6b7",
    "Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py": "8795d1bf567c8a64d586fb6f134651337fd52a5a4489029c82dd64fce69430d8",
    "Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py": "aefab124c141b524bec4c06a196f503de5d671786793529c8c69bffb3238cd9d",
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
    "doc/task11/spec.md": "73394afeb054517db795e91fd17ee54b6e0fad14a3e8f57daf32bbdbcdb4d5df",
    "doc/task11/design.md": "8385af76235e069979b436955c3565bd284671b81a9ccdd15895cba1d6fe56c4",
    "doc/task11/tasks.md": "7a05b9c4c20b2c819f566953da3b00df590d5896c3bf769d6e34bb587c97d861",
    "doc/task11/checklist.md": "35fa430d14c8f50072907e3757b07431041990ebe9b52d40a8f9989d68cd9816",
    "doc/task12/spec.md": "f6a4db3d746b4294034628f56a9100403688d4b4b3fcdcb130398c0ab0ba15d7",
    "doc/task12/design.md": "c851aa33da56a2c78630162046dc54fbd46b0d35ac155d195ec2c8fc8c57f261",
    "doc/task12/tasks.md": "5318b574c77622dcf5d61852e3f2e18f5671ebe6185916830c7a3432dbc41de2",
    "doc/task12/checklist.md": "b813364653c23fa26cce2e17ba094c9400f1175b5f40760b490dd0695bb05aca",
    "doc/handoffs/2026-12-15-task9-implemented.md": "b1eb5e9d7d59fd400cd67f36c1ca8c28dc57ab9b9c329b47961d940b23e9ccf3",
    "doc/handoffs/2026-12-15-task9_5-remediation.md": "2d194bfaff5273bfd2f072c726410a89f9124934cda83d86b1bde7b6661fb9f1",
    "doc/handoffs/2026-12-15-task10-implemented.md": "fc4eaae40d5732807ed5d009e5384d2648702b3b3d1fbc850404c80d246a48a6",
    "doc/handoffs/2026-12-16-task11-implemented.md": "64cc4a1a3a5b1ffc5b4103c572a9b24da86faf7b7eaa8872f9bf4baa6c4b1d01",
    "doc/handoffs/2026-12-16-task12-implemented.md": "5ab42908e0f99e43de962784b302ffb080240b2f32402dea41023b243d7db753",
    "doc/task13/spec.md": "df147be48f019a40bd81061aeae769c6bf1372da6e64858bc88d632b70014d4c",
    "doc/task13/design.md": "a776fa76f7897a658d3516bb4c59da2ce284fa9387f73ce10b30782c9bbde78d",
    "doc/task13/tasks.md": "21204bfbd22308be8449010d63a1e86ae57bb887a0b934d90a73cce9b031d4e6",
    "doc/task13/checklist.md": "e5d09fee1a84aaf7a0608fcda94f32d5f5099e2f5226dbf005142b37f8a75bef",
    "doc/handoffs/2026-12-16-task13-implemented.md": "e6d6444f7de2de1837fbd0d19251af4b1f42a7794279d9f022885caa3086d832",
}
assert len(anchors) == 133, len(anchors)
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
    ("2026-12-16-task11-implemented.md", "500e9b528ec96afa6c74474ea2839fba8552515dc20d23fb83be791ef8deadfd"),
    ("2026-12-16-task12-implemented.md", "f4a6269d6f1e0b948f813e7fb2b23b623b0a931afef33365d7a71f273014be5e"),
    ("2026-12-16-task13-implemented.md", "8e54a34de2403bae7af4a1434ac125cfebbfa3409a5af258d39f368626ce9068"),
]
assert len(hist_rows) == 25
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

studio_t13_snapshot = (63, "2bd43fae9c484d19d34f831fc129ab7786768757e68890c2079c957db3a12d8f")
pet_src_t13_snapshot = (13, "8f88c0993aff230cfccc75e727ec15f30ed989d9a4c8f5ba5a6ed114f51c70ce")
pet_tst_t13_snapshot = (6, "eeb151a241741c170621b9c80fd8cf06f82cf37cfa137c4afabbbd18fdd6298e")
pet_scripts_t13_snapshot = (1, "ad95ff2d0250ce132065b02680000152ac6d0c124eba0decdeb2c30a2734d61f")
studio_changed = int(tree_digest(studio, studio_skip) != studio_t13_snapshot)
pet_changed = int(
    tree_digest(pet_dir / "Sources/MeguminDesktopPet", cls_skip) != pet_src_t13_snapshot
    or tree_digest(pet_dir / "Tests/MeguminDesktopPetTests", cls_skip) != pet_tst_t13_snapshot
    or tree_digest(pet_dir / "scripts", cls_skip) != pet_scripts_t13_snapshot
)

planning_entry_shas = {
    "README.md": "ffc9f84f75822291c1a39def239d23e4922c446131e1e27893dab03894014575",
    "doc/project-config.md": "e712ed15bcb5e1712b07bac80ca98fc30c9590cd1dcdffc7306aff447797d2e7",
    "doc/handoffs/README.md": "9a7d7cf4fbdb923c04bfd6db98c135bbce7f1bcd8b0d026bfbbc9db3e8d4e412",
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
    "?? Megumin_Live2D_Studio/tests/suite_task11_pet_ux.py",
    "?? Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py",
    "?? Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py",
    "?? Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py",
    "?? doc/handoffs/2026-12-15-task10-implemented.md",
    "?? doc/handoffs/2026-12-15-task9-implemented.md",
    "?? doc/handoffs/2026-12-15-task9_5-remediation.md",
    "?? doc/handoffs/2026-12-16-task11-implemented.md",
    "?? doc/handoffs/2026-12-16-task12-implemented.md",
    "?? doc/handoffs/2026-12-16-task13-implemented.md",
    "?? doc/task10/",
    "?? doc/task11/",
    "?? doc/task12/",
    "?? doc/task13/",
    "?? doc/task9/",
}

backups = 0
if phase == "planning":
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during Task 14 planning"
    assert pet_changed == 0, "Megumin_Desktop_Pet modified during Task 14 planning"
    for rel, sha in planning_entry_shas.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"entry doc altered during planning: {rel}"
    assert not checked_biz, f"business stages must stay unchecked during planning: {checked_biz}"
    assert not checked_acs, f"checklist.md items must ALL stay unchecked during planning: {checked_acs}"
    gporcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], text=True, capture_output=True, check=True).stdout.splitlines()
    for ln in gporcelain:
        norm = ln.strip()
        if norm.startswith("?? doc/task14"):
            continue
        assert norm in allowed_preexisting_porcelain, f"unexpected working-tree change during planning: {ln!r}"
else:
    mpath = bdir14 / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    backups = len(manifest)
    assert backups >= 15, f"expected >= 15 backed-up files in task14_baseline, got {backups}"
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        assert meta["backup_file"].endswith(".bak") and not meta["backup_file"].endswith(".py")
        bak = bdir14 / meta["backup_file"]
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
new_commits = int(subprocess.run(["git", "-C", str(root), "rev-list", f"{base_head}..HEAD", "--count"], text=True, capture_output=True, check=True).stdout.strip())
assert new_commits == 0, f"unauthorized git commits after baseline {base_head}: {new_commits}"

print(
    f"T14_00_AC00_PLAN_GATE_OK docs={len(docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)} "
    f"phase={phase} models={len(models)} studio_changed={studio_changed} pet_changed={pet_changed} "
    f"unchecked_acs={len(exp_acs) - len(checked_acs)} backups={backups} git_new_commits={new_commits} blocks={counts}"
)
T14_00_GATE
```

- [x] T14-01 建立 `task14_baseline/` `19` 份 `0o444` `.bak` 只读备份与实施前生产/三库快照锁（R01, R02 / AC01）
  - 目标：在修改任何业务源码或测试前，将全部 `19` 份待改文件备份至 `Megumin_Live2D_Studio/data/backups/task14_baseline/`（统一 `.bak` 后缀、权限 `0o444`、零 `.py` 后缀、零 `.env`），生成只读 `manifest.sha256.json`，并核验在线 `:8790` 与 `:18761` 存活及正式三库 SHA-256 基线。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task14_baseline/*`。
  - 覆盖规则与 AC：R01, R02 / AC01。
  - 当前状态：`2026-12-16` 已完成：`T14_01_BACKUP_OK count=19`（全部 `0o444` `.bak` + `manifest.sha256.json`，零 `.py`/零 `.env`，`total_bytes=1648361`）；锁定实施前 `:8790` PID `95627`、`:18761` PID `42204`、`MeguminDesktopPet` PID `96362` 及正式三库 SHA-256 基线（`4/7/4` 表）。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T14_01_BACKUP_PY'
import hashlib, json, os, pathlib, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task14_baseline"
bdir.mkdir(parents=True, exist_ok=True)

targets = [
    "Megumin_Live2D_Studio/agent_brain.py",
    "Megumin_Live2D_Studio/realtime_hub.py",
    "Megumin_Live2D_Studio/index.html",
    "Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py",
    "Megumin_Desktop_Pet/scripts/build_app.sh",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift",
    "Megumin_Desktop_Pet/Sources/MeguminDesktopPet/BackendSupervisor.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/BackendSupervisorAndLeaseTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/MenuStatusBarAndRegionCaptureTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PanelAndAlphaHitTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/PerceptionProactiveAndHabitTests.swift",
    "Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/ScaffoldSmokeTests.swift",
    "README.md",
    "doc/project-config.md",
    "doc/handoffs/README.md",
]

manifest = {}
for rel in targets:
    assert ".env" not in rel
    src = root / rel
    raw = src.read_bytes()
    bak_name = rel.replace("/", "__") + ".bak"
    bak_path = bdir / bak_name
    if bak_path.exists():
        os.chmod(bak_path, 0o644)
    bak_path.write_bytes(raw)
    os.chmod(bak_path, 0o444)
    manifest[rel] = {
        "backup_file": bak_name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

mpath = bdir / "manifest.sha256.json"
if mpath.exists():
    os.chmod(mpath, 0o644)
mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
os.chmod(mpath, 0o444)
assert stat.S_IMODE(mpath.stat().st_mode) == 0o444
print(f"T14_01_BACKUP_OK count={len(manifest)}")
T14_01_BACKUP_PY
```

- [x] T14-02 原生 Swift 菜单重构（消双 L4 与双勾）、签名稳固化、TCC 真实预检与气泡强告警、连拍超时/焦点/看门狗加固（R03, R04, R06, R07 / AC02, AC03, AC05, AC06）
  - 目标：在 `StatusBarController.swift` 与 `PetContracts.swift` 删除 `fs.allL4` 重复项并落地分区 Header + 上下文化 `fs.video`/`fs.game` + 录屏权限置顶跳转项；加固 `scripts/build_app.sh` 签名身份选择；在 `ScreenPerceptionEngine.swift` 落地 `probeLiveCapturePermission()`、抓帧成功后再闪紫点、按需抓帧无权限 `0ms` 回调 `/api/perception/screen_frame`、`/api/proactive/trigger` `30.0s` 超时、排除/回退 `com.megumin.desktop-pet` 自身、`nudgeSuperModeNow()` 与 `45.0s` 播音看门狗；在 `PetAppDelegate.swift` / `PetWebBridge.swift` / `BackendSupervisor.swift` 接线 `onCaptureDegradedChanged` 与 `sendScreenPermissionAlert` 头顶气泡、弹窗后归还外部焦点、全菜单动作本地乐观同步、开启 `.L4` 主动为 `"pet-main"` 夺回租约、`fetchSyncState` 补调 `handleObservedLease`、导航重载复位 `PetBusyState` 及独立窗口关闭清空 `contentView`。
  - 相关文件：`Megumin_Desktop_Pet/scripts/build_app.sh`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/{PetContracts,StatusBarController,ScreenPerceptionEngine,PetAppDelegate,PetWebBridge,BackendSupervisor}.swift`。
  - 覆盖规则与 AC：R03, R04, R06, R07 / AC02, AC03, AC05, AC06。
  - 当前状态：`2026-12-16` 已完成：修改 `build_app.sh`、`6` 份 Swift 源码与 `4` 份 Swift 单测（`PanelAndAlphaHitTests.swift` 保持不变），并闭环对抗审查 `2` 项 P2（`verifyAndRequestCapturePermission` 预检前失效 `10s` 过滤器缓存、`updateBusyState` 延迟 `audioPlaying: false` 释放 `isSuperModeAwaitingSpeechEnd`）；`bash -n` 与宿主机 `swift test` **`106/106 PASS`**（`0 failures`）。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
bash -n Megumin_Desktop_Pet/scripts/build_app.sh
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift build --package-path Megumin_Desktop_Pet
```

- [x] T14-03 Python `agent_brain.py` 按需看屏确定性直通、默认抓真图、无权限 `0ms` 唤醒、【防伪造硬门禁】与多模态思考预算防截断（R05, R08 / AC04, AC07）
  - 目标：在 `agent_brain.py` 扩充 `screen_app` 口语词表（保持 `10` 工具 JSON `<= 2700` 字）并实现 `_EXPLICIT_SCREEN_WATCH_RE` 显式看屏提问服务端直通执行；修复 `_execute_read_screen_context` 在 `L2..L4` 下缺省 `need_visual=True` 与 `receive_screen_frame` `0ms` 失败包唤醒；落地 `can_see_screen_content: False` + `_SCREEN_BLIND_ANTI_HALLUCINATION_GATE` 提示词硬禁令 + 输出防伪造二次校验守卫；调优 `gemini_hydrogen`/`gemini_flash` 与 `deepseek` 主动看图 `maxOutputTokens` 思考预算余量、补齐单通失败回退两步链路、透传 `VISION_NET_ERROR` 并严禁在无 `vis_obs` 时将 `ev_ctx` 写入 `visual_gist`。
  - 相关文件：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)。
  - 覆盖规则与 AC：R05, R08 / AC04, AC07。
  - 当前状态：`2026-12-16` 已完成：`10` 工具 JSON `2,686` 字（`<= 2,700`），落地 `_EXPLICIT_SCREEN_WATCH_RE` 直通、`L2..L4` 缺省 `need_visual=True`、`0ms` 失败唤醒、`_SCREEN_BLIND_ANTI_HALLUCINATION_GATE` + `_guard_screen_blind_segments`、思考余量（`1024`/`640`/`384`/`768`）与单通两步回退及零脏 `visual_gist`；并闭环对抗审查 `1` 项 P1（收紧防伪造守卫防模糊猜测/日语绕过）与 `1` 项 P2（`<15s` 时间戳合法性与有限性校验）；双 Python `py_compile -W error::SyntaxWarning` 与全量回归通过。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -W error::SyntaxWarning -m py_compile Megumin_Live2D_Studio/agent_brain.py
/Users/aqua_night/.local/bin/python3 -W error::SyntaxWarning -m py_compile Megumin_Live2D_Studio/agent_brain.py
```

- [x] T14-04 `realtime_hub.py` 桌宠优先音频租约路由（保持 `< 800` 行）与 `index.html` 创建式音频解锁及 `'error'` 态自愈（R06, R07 / AC05, AC06, AC08）
  - 目标：在 `realtime_hub.py`（严格保持 `< 800` 行）禁止 `subscribe` 将初始/过期租约赋给 `pet-main-native`，并在 `handle_proactive_trigger` 中启用 `prefer_pet=True` 使在线桌宠 `pet-main` 优先获得主动吐槽音频目标；在 `index.html` 将 `ensurePetAudioContextAwakeForSpeech` 改为 `unlockAudio({ allowCreate: true })`、切入 `L4` 同步请求租约、在 `onProactiveUtterance` 首行自愈复位空闲残留 `'error'` 态（零改动受锁 `js/*.js`），并对接 `screenPermissionAlert` 与自动播音受阻气泡提示。
  - 相关文件：[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、[index.html](../../Megumin_Live2D_Studio/index.html)。
  - 覆盖规则与 AC：R06, R07 / AC05, AC06, AC08。
  - 当前状态：`2026-12-16` 已完成：`realtime_hub.py` 精确 `799` 行（`< 800`），落地 4 点 Plan A 冷启动守卫（兼容只读 `suite_task10:1204-1209`）、`pet-main-native` 全路径排除、`prefer_pet=True` 与 `error_code` 透传；`index.html` 落地 `allowCreate: true`、`healIdleErrorStateBeforeProactive`、`screenPermissionAlert` `8000ms` 防覆盖气泡、受阻播音恢复气泡并闭环对抗审查 `1` 项 P2（`retryBlockedAudio()` 失败保持 `bubbleIsAudioBlocked = true` 与 `audioRecoverInFlight` 去重）；双 Python 编译、裸 `jsc` 语法与全量回归通过。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T14_04_CHECK_PY'
import pathlib, py_compile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
hub = root / "Megumin_Live2D_Studio/realtime_hub.py"
py_compile.compile(str(hub), doraise=True)
lines = len(hub.read_text(encoding="utf-8").splitlines())
assert lines < 800, f"realtime_hub.py exceeded 800 lines: {lines}"
print(f"T14_04_HUB_OK lines={lines}")
T14_04_CHECK_PY
```

- [x] T14-05 `suite_task13` 最小非削弱断言对齐、新建 `suite_task14` 跨端验证套件与扩充 Swift XCTest（R01, R03, R04, R05, R06, R07, R08, R09 / AC01, AC02, AC03, AC04, AC05, AC06, AC07, AC08）
  - 目标：对已备份的 `suite_task13_perf_token_and_l4_voice.py` 仅同步 `fs.allL4` 移除、`allowCreate: True` 与思考 Token 余量断言（完整保留 `11图+1对话` `>= 65% / >= 80%` 省 Token 与 `79x` 热路径门禁）；新建 `Megumin_Live2D_Studio/tests/suite_task14_l4_watch_menu_and_antihallucination.py` 并扩充 `Megumin_Desktop_Pet/Tests/`，100% 覆盖 `AC01..AC08` 全部故障复现场景与跨端边界。
  - 相关文件：[suite_task13_perf_token_and_l4_voice.py](../../Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py)、`Megumin_Live2D_Studio/tests/suite_task14_l4_watch_menu_and_antihallucination.py`、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/*.swift`。
  - 覆盖规则与 AC：R01, R03, R04, R05, R06, R07, R08, R09 / AC01, AC02, AC03, AC04, AC05, AC06, AC07, AC08。
  - 当前状态：`2026-12-16` 已完成：独立对抗审查捕获并闭环 `5/5` 缺陷（`1 P1 + 4 P2`，`0` 遗留）；`suite_task13` 最小非削弱同步（`+22/-15` 行），新建 `suite_task14_l4_watch_menu_and_antihallucination.py`（`8` 例精确匹配 `checklist.md`，纯标准库 + 裸 `jsc`），Swift 单测扩充至 `106` 例；双 Python `3.12.14` / `3.14.6` 运行 `suite_task13`（`9/9`）+ `suite_task14`（`8/8`）均全绿（`17/17`）。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination
/Users/aqua_night/.local/bin/python3 -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice Megumin_Live2D_Studio.tests.suite_task14_l4_watch_menu_and_antihallucination
```

- [x] T14-06 重新打包签名 `MeguminDesktopPet.app` 与独立端口 `:8791` + `/tmp` 隔离三库真机 E2E 验收（R02, R09 / AC09）
  - 目标：执行 `Megumin_Desktop_Pet/scripts/build_app.sh` 重编签名 `.app` 并通过 `codesign --verify --deep --strict`；在独立端口 `:8791` + `/tmp` 隔离三库 + 独立 `MEGUMIN_USER_DEFAULTS_SUITE` 下运行真机 E2E（验证单 L4 无双勾菜单、`studio-*` 并存时 `L4` 语音目标 `100%` 归属 `pet-main`、按需看屏与无权限 `0ms` 防编造门禁、`SIGTERM` `< 100ms` `rc=0` 优雅退出），确认在线 `:8790`/`:18761` 与正式三库在 E2E 前后零字节扰动。
  - 相关文件：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`、[build_app.sh](../../Megumin_Desktop_Pet/scripts/build_app.sh)。
  - 覆盖规则与 AC：R02, R09 / AC09。
  - 当前状态：`2026-12-16` 已完成：重编签名 `MeguminDesktopPet.app`（`3,035,808B` `arm64` ad-hoc，`CDHash=9655e29cccf67cc58bf56e71a2ccd5677d8c374e`，`codesign --verify --deep --strict` 通过）；独立 `:8791` + 临时隔离三库 + `com.megumin.desktop-pet.task14-e2e` 真机 E2E 全通（`pet-main` 抢占 `lease_epoch 3->4`、`4.9ms` 权限快失败、`SIGTERM rc=0` `10.4ms`），E2E 前后正式三库及 `-wal`/`-shm` 逐字节零变化。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
codesign --verify --deep --strict Megumin_Desktop_Pet/build/MeguminDesktopPet.app
lsof -nP -iTCP:8790 -iTCP:18761 -sTCP:LISTEN
```

- [x] T14-07 双 Python + Swift 全量回归、在线 `:8790` 平滑热重载（严保 `:18761` 不断）、文档同步与第 `26` 份交接归档（R02, R09, R10 / AC10）
  - 目标：双 Python 全量通过 `14` 份 `tests/test_*.py`（`233`）+ `suite_task{9,10,11,12,13,14}*.py`、宿主机 Swift XCTest 全套与 `8` 模块裸 `jsc -m`；在**绝不停止常驻 `:18761` Qwen3-TTS Worker** 的前提下平滑热重载在线 `:8790` Studio 服务并核验 `/api/status` `200` 与 `:18761` 原 PID 未变；同步更新 [README.md](../../README.md)、[project-config.md](../project-config.md)，新增 `doc/handoffs/2026-12-16-task14-implemented.md` 并在 [doc/handoffs/README.md](../handoffs/README.md) 末尾追加第 `26` 行索引；复跑 `T14-00`..`T4-00` 十道计划门禁打印 `ALL_10_PLAN_GATES_OK` 并确认 `git` 零未授权提交。
  - 相关文件：[README.md](../../README.md)、[project-config.md](../project-config.md)、[doc/handoffs/README.md](../handoffs/README.md)、`doc/handoffs/2026-12-16-task14-implemented.md`。
  - 覆盖规则与 AC：R02, R09, R10 / AC10。
  - 当前状态：`2026-12-16` 已完成：离线全量回归 **`730/730 OK`**（双 Python `312×2` + 宿主机 Swift `106/106`）、`8/8` 裸 `jsc -m` 全绿；经用户确认平滑热重载 `:8790`（`95627 -> 16938`，`/api/status` `200`，`:18761` PID `42204` 未变且 `load_time_s=2.46`）；同步 `README.md`、`doc/project-config.md`、`doc/handoffs/2026-12-16-task14-implemented.md` 与 `doc/handoffs/README.md` 第 `26` 行，复跑十道门禁 `ALL_10_PLAN_GATES_OK`（`git` 新增提交 `0`）。
  - 执行与校验命令：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | head -c 200 && echo
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:18761/health | head -c 200 && echo
git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count
```
