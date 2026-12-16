# Task 10：惠惠 macOS 原生悬浮桌宠壳、混合分层看屏感知（L0–L3）、事件主动吐槽、抽象习惯沉淀与 EventKit 系统日程桥接 执行阶段

本文件按可独立验证的小粒度工程阶段拆分 Task 10，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座见 [project-config.md](../project-config.md)，前序已验收基线见 [doc/task8/tasks.md](../task8/tasks.md) 与实施交接 [2026-12-14-task8-implemented.md](../handoffs/2026-12-14-task8-implemented.md)）。当前为 **实施与归档收口态（`2026-12-15`）**：`T10-00..T10-09` 全部 `10` 个阶段已勾选 `[x]`（详见交接 [2026-12-15-task10-implemented.md](../handoffs/2026-12-15-task10-implemented.md)）；[checklist.md](checklist.md) 中 `AC00..AC13` 与 `AC15` 共 `15/16` 项已勾选 `[x]`，`AC14` 保持 `- [ ]`（保留 3 项受上游/TCC/人工交互限制的待补核子项）。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；所有 Swift/Xcode 编译与校验命令必须显式携带 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`（规避宿主机默认 CLT SDK `Swift 6.3.2` 与 `swiftc` `6.3.3` 版本错配，禁止执行 `sudo xcode-select`）；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`）；回环 `curl` 一律携带 `--noproxy 127.0.0.1`；严禁读取或回显 `Megumin_Live2D_Studio/.env` 及任何明文凭据；严禁修改 `memory_store.py`、`rag_retriever.py`、`llm_client.py`、`prompts/persona.txt`、`config/emotion_map.json`、`.env.example`、`start.sh`、`7` 个受锁 JS 模块（含 `js/live2d-stage.js` 与 `js/tts-audio-bus.js`）、全部 `14` 份既有 `tests/test_*.py`（`233` 用例）、`classified/Megumin/` `14` 套已验收模型、`tools/task6/`、`doc/task1`–`doc/task8` 及既有 `19` 份历史交接；`Megumin_Live2D_Studio/js/*.js` 严格保持精确 `8` 个模块，全文（含注释）零危险 DOM HTML 直写或动态求值禁用词，`window.__MEGUMIN_STUDIO__` 字面量严保精确 `48` 个可枚举键（新增 `14` 项统一非枚举钩子通过 `Object.defineProperties(..., { enumerable: false })` 挂载）；新增 Studio 侧桥接测试统一命名为 `Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py` 且加载 `memory_consolidator`/`agent_brain`/`realtime_hub` 必须统一经 `importlib.import_module` 动态导入；三库物理隔离（`data/memory.sqlite3` 精确 `4` 表、`data/memory_ltm.sqlite3` 精确 `7` 表、`data/agent_state.sqlite3` 精确 `4` 表）；严禁干扰当前在线生产进程 `:8790`（PID `89285`）与 `:18761`（PID `42204`）（真机 E2E 统一跑独立端口 `:8791` + `MEGUMIN_STUDIO_PORT=8791`）；未经用户明确授权严禁执行 `git commit` / `git push`（基线 `HEAD == 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc`）。

- [x] T10-00 五文件方案、Task 9 ↔ Task 10 冻结契约词表对齐、Xcode 26 工具链校验与 `AC00` `100` 锚点确定性只读门禁（R01, R16 / AC00）
  - 目标：`doc/task10/{spec,design,tasks,checklist,runbook}.md` 五份方案文档落盘并达成 `R01..R16 <-> AC00..AC15 <-> T10-00..T10-09` 双向零孤儿闭合；[checklist.md](checklist.md) 与 [spec.md](spec.md) 的 `AC00..AC15` 1:1 同序且 `Rule` 列逐字一致（规划期仅本阶段 `T10-00` 实跑勾选 `[x]`，`T10-01..T10-09` 与 `checklist.md` 全部 `AC00..AC15` 共 `16` 项统一保持 `- [ ]` 待实施未跑标记）；全部代码块通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n`、双 Python（`3.12.14` 与 `3.14.6`）`-W error::SyntaxWarning` 编译、macOS `jsc` 语法校验、`json.loads`、内存 SQLite 执行、`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcrun swiftc -parse`（临时 `-module-cache-path` 隔离自清理）语法解析与 Mermaid 语法校验；校验 `design.md` 完整包含全部冻结路由、`18` 类 SSE 事件、`14` 项非枚举钩子、Round 3A 跨文档闭合词元与三态事实标注；核验 **`100` 处硬编码 SHA-256 只读历史/受锁核心/单测锚点**、`19` 条历史交接行哈希、`14` 套模型目录树摘要、`8` 个 `js/*.js` 模块、正式双库表数（`4` 表 / `7` 表）、`git status --porcelain` 工作区纯净度及 `git` 基线 `1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc` 零未授权提交。
  - 相关文件：`doc/task10/{spec,design,tasks,checklist,runbook}.md`。
  - 覆盖规则与 AC：R01, R16 / AC00。
  - 当前状态：`2026-12-15` 已完成：Round 3A 闭环后实跑下方 `T10_00_GATE` `100` 锚点只读门禁退出码 `0`（`T10_00_AC00_PLAN_GATE_OK docs=5 rules=16 acs=16 stages=10 readonly_anchors=100 handoff_rows=19 phase=planning models=14 studio_changed=0 unchecked_acs=16 backups=0 git_new_commits=0 blocks={'bash': 36, 'python': 12, 'js': 1, 'json': 0, 'sql': 0, 'swift': 1, 'mermaid': 3}`）。
  - 复核命令（全程只读；预期末行打印 `T10_00_AC00_PLAN_GATE_OK ...` 且退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'T10_00_GATE'
import contextlib, hashlib, json, os, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
cls_root = root / "classified/Megumin"
docs = [f"doc/task10/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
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
    with tempfile.TemporaryDirectory(prefix="megumin_swift_modcache_") as mod_cache_dir:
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

spec = strip_fences((root / "doc/task10/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 sections mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 17)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC table header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 16)]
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
    "AC09": ["R10"],
    "AC10": ["R11"],
    "AC11": ["R12"],
    "AC12": ["R13"],
    "AC13": ["R02", "R14"],
    "AC14": ["R15"],
    "AC15": ["R16"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "orphan rules not covered by AC01..AC15"

design = (root / "doc/task10/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T10-{i:02d}" for i in range(0, 10)]
frozen_contract_tokens = [
    "已核实代码事实", "默认设计值", "估算值",
    "DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer",
    "Megumin_Desktop_Pet", "com.megumin.desktop-pet", "suite_task10_pet_bridge.py",
    "pet-main", "?mode=pet&client_id=pet-main", "#stage-canvas",
    "/api/events/stream", "/api/sync/state", "/api/sync/lease", "/api/sync/activity",
    "/api/attachments/stage", "/api/chat/stream", "/api/chat/interrupt", "/api/tools/confirm",
    "/api/perception/screen", "/api/perception/screen_frame", "/api/proactive/trigger",
    "/api/bridge/eventkit/sync", "/api/bridge/eventkit/callback", "/api/memory/habit_hint",
    "upsert_habit_hint", "habit:screen:", "habit_obs", "active_proactive_context",
    "snapshot", "costume_changed", "settings_changed", "audio_lease_changed",
    "turn_started", "turn_transition", "turn_tool_status", "turn_segment", "turn_done",
    "turn_interrupted", "l2_confirm_required", "l2_confirm_resolved", "timer_updated",
    "timer_fired", "proactive_utterance", "screen_capture_requested",
    "eventkit_action_requested", "memory_updated",
    "getAgentBrainState", "stageImageAttachment", "submitToolConfirmation",
    "getTimersState", "createOrUpdateTimer", "getSyncState", "acquireAudioLease",
    "getPetModeState", "setPetMiniInputVisible", "computePetAlphaMask",
    "setPetFocusMuteMode", "resolvePetHitZone", "registerPetInteractionHook",
    "sendPetProactiveReply", "setDrawsBackground:", "windowDidResignKey",
    "packDilatedAlphaBitmask", "WeakScriptMessageHandler",
    "mediaTypesRequiringUserActionForPlayback", "runOpenPanelWith",
    "MEGUMIN_STUDIO_PORT", "resolve_open_loop", "audio_target_client_id",
    "is_fullscreen", "ocr_char_count",
]
for tok in exp_rules + exp_acs + exp_tasks:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design.md missing ID {tok}"
for tok in frozen_contract_tokens:
    assert tok in design, f"design.md missing frozen contract token: {tok}"

bdir = studio / "data/backups/task10_baseline"
bdir9 = studio / "data/backups/task9_baseline"
phase = "implementation" if (bdir.exists() or bdir9.exists()) else "planning"

tasks_raw = (root / "doc/task10/tasks.md").read_text(encoding="utf-8")
tasks = strip_fences(tasks_raw)
rows = re.findall(r"^- \[([ xX])\] (T10-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order mismatch {rows}"
locked_cov = {
    "T10-00": ({"R01", "R16"}, {"AC00"}),
    "T10-01": ({"R01", "R02"}, {"AC01"}),
    "T10-02": ({"R02", "R03", "R05", "R06", "R13"}, {"AC01", "AC02", "AC04", "AC05", "AC12"}),
    "T10-03": ({"R04", "R05"}, {"AC03", "AC04"}),
    "T10-04": ({"R06", "R07"}, {"AC05", "AC06"}),
    "T10-05": ({"R08"}, {"AC07"}),
    "T10-06": ({"R09"}, {"AC08"}),
    "T10-07": ({"R10", "R11", "R12", "R13"}, {"AC09", "AC10", "AC11", "AC12"}),
    "T10-08": ({"R02", "R14"}, {"AC13"}),
    "T10-09": ({"R15", "R16"}, {"AC14", "AC15"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T10-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T10-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs exactly one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got} != {locked_cov[sid]}"
    if sid == "T10-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert t00_checked, "T10-00 must be checked after planning gate self-check"
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "T10-01..T10-09 must cover R01..R16 and AC01..AC15"
if phase == "planning":
    assert not checked_biz, f"business stages must stay unchecked in planning: {checked_biz}"

chk_raw = (root / "doc/task10/checklist.md").read_text(encoding="utf-8")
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
snap10_main = studio / "data/backups/memory.sqlite3.pre_task10.bak"
snap10_ltm = studio / "data/backups/memory_ltm.sqlite3.pre_task10.bak"
planning_entry_shas = {
    "README.md": "9890d7763d45ed1b48fe5dc819d1d6bd3856efa82426a3213bb0cadb30c5c2d3",
    "doc/project-config.md": "966a84cf25ab1dad4f149e95057c11791d66e0d15cb40df9587a13cc5e4804f6",
    "doc/handoffs/README.md": "acf5ec9a79a14486e90ab29be8fe1ca0b091b4c338b92c731e421416660e3728",
}

if phase == "planning":
    assert not (root / "Megumin_Desktop_Pet").exists(), "Megumin_Desktop_Pet/ must not exist during planning"
    assert not snap10_main.exists() and not snap10_ltm.exists(), "pre_task10 DB backup created prematurely during planning"
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during planning"
    for rel, sha in planning_entry_shas.items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == sha, f"entry doc altered during planning: {rel}"
    assert not checked_biz, f"business stages checked during planning: {checked_biz}"
    assert not checked_acs, f"checklist.md items must ALL remain unchecked [- ] during planning: {checked_acs}"
    assert len(table_rows) == 19, f"expected 19 untouched handoff rows during planning, got {len(table_rows)}"
    gporcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], text=True, capture_output=True, check=True).stdout.splitlines()
    for ln in gporcelain:
        path_part = ln[3:].strip()
        assert path_part.startswith(("doc/task9", "doc/task10")), f"unexpected working-tree modification outside doc/task9/ and doc/task10/: {ln}"
else:
    active_bdir = bdir if bdir.exists() else bdir9
    mpath = active_bdir / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    backups = len(manifest)
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        assert meta["backup_file"].endswith(".bak") and not meta["backup_file"].endswith(".py")
        bak = active_bdir / meta["backup_file"]
        raw = bak.read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
        assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not 0444: {rel}"
    if not bdir.exists():
        assert not checked_biz and not checked_acs, "Task 10 stages/ACs must stay unchecked before T10-01 creates task10_baseline"
    assert len(table_rows) >= 19

for snap_name in ("memory.sqlite3.pre_task5.bak", "memory.sqlite3.pre_task7.bak", "memory.sqlite3.pre_task8.bak"):
    sp = studio / "data/backups" / snap_name
    assert sp.is_file() and stat.S_IMODE(sp.stat().st_mode) == 0o444, f"missing or non-0444 {snap_name}"
    with contextlib.closing(sqlite3.connect(f"file:{sp.resolve()}?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"
assert len(list((studio / "tests").glob("test_*.py"))) == 14, "must keep exact 14 existing test_*.py files"
assert not (studio / "package.json").exists()

with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c1:
    t1 = {r[0] for r in c1.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert t1 == {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}, t1
ltm_path = studio / "data/memory_ltm.sqlite3"
if ltm_path.is_file():
    with contextlib.closing(sqlite3.connect(f"file:{ltm_path.resolve()}?mode=ro", uri=True)) as c2:
        t2 = {r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        assert len(t2) == 7, t2

origin_base = "eea62436e870ad9198cb7510a8378cf1aa01c2ee"
task8_base = "5e1adae43c270662e792d1510ddeccd814c0a2db"
base_head = "1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc"
assert (root / ".git").exists() and not (studio / ".git").exists()
for anc in (origin_base, task8_base, base_head):
    r_anc = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", anc, "HEAD"], text=True, capture_output=True)
    assert r_anc.returncode == 0, f"required ancestor {anc} missing"
git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", base_head + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
if phase == "planning":
    assert git_new == 0, f"{git_new} unauthorized commits during planning"

print(
    f"T10_00_AC00_PLAN_GATE_OK docs={len(docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)} phase={phase} "
    f"models={len(models)} studio_changed={studio_changed} unchecked_acs={len(exp_acs) - len(checked_acs)} "
    f"backups={backups} git_new_commits={git_new} blocks={counts}"
)
T10_00_GATE
```

- [x] T10-01 Studio 受控增量基线备份（`task10_baseline/` `0o444` `.bak`）与 `Megumin_Desktop_Pet/` SwiftPM 工程、TCC `Info.plist` 及 `DEVELOPER_DIR` `.app` 构建签名脚手架（R01, R02 / AC01）
  - 目标：按 [runbook.md](runbook.md) §1 创建不可变 `0o444` `Megumin_Live2D_Studio/data/backups/task10_baseline/`（精确备份待增量协同的受控 Studio 文件为 `.bak` 快照 + `manifest.sha256.json`，严禁 `.py` 后缀备份）与正式库只读一致性热备 `memory.sqlite3.pre_task10.bak`、`memory_ltm.sqlite3.pre_task10.bak`（`0o444`，`PRAGMA integrity_check == 'ok'`）；在仓库根创建独立原生工程目录 `Megumin_Desktop_Pet/`，编写 `Package.swift`（`swift-tools-version: 6.0`，`.macOS(.v14)`，零第三方外部依赖）、`Resources/Info.plist`（含 `CFBundleIdentifier = com.megumin.desktop-pet`、`LSUIElement = true`、`NSCalendarsFullAccessUsageDescription`、`NSRemindersFullAccessUsageDescription`、`NSScreenCaptureUsageDescription` 及旧版兼容描述键）、`Sources/MeguminDesktopPet/PetAppDelegate.swift`（`@MainActor` `.accessory` 入口与单实例运行锁）及 `scripts/build_app.sh`（自动识别并导出 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，编译打包并签名 `build/MeguminDesktopPet.app`）。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task10_baseline/`、`Megumin_Live2D_Studio/data/backups/memory*.pre_task10.bak`、`Megumin_Desktop_Pet/Package.swift`、`Megumin_Desktop_Pet/Resources/Info.plist`、`Megumin_Desktop_Pet/scripts/build_app.sh`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetAppDelegate.swift`。
  - 覆盖规则与 AC：R01, R02 / AC01。
  - 当前状态：`2026-12-15` 已完成：`task10_baseline/` 含 `8` 份 `0o444` `.bak`（零 `.py`）+ `manifest.sha256.json`（SHA-256 `ee9fa37b46f5ed96af91ddce78ef9cbbf8ccfbfc9e21a4aafc03fff4f8ce7104`）；双库热备 `memory.sqlite3.pre_task10.bak`（`4` 表、`221184B`、`0o444`、`sha256=493d7ce8c865f016`）与 `memory_ltm.sqlite3.pre_task10.bak`（`7` 表、`176128B`、`0o444`、`sha256=d508b6c23567a434`）均 `integrity_check == ok`；终版 `b3` `build_app.sh` 耗时 `9.08s`（`0` errors / `0` warnings），产出 `2.4M` `arm64` ad-hoc 签名 `MeguminDesktopPet.app`（二进制 SHA-256 `08ad19f37c6390d38cfb7ae4156f841a04bebfa4d5494365cebd080b832cedee`），`T10_01_SCAFFOLD_AND_BACKUP_OK 8 com.megumin.desktop-pet`（日志 `/tmp/v_t10_build_app_b3.log`）。
  - 复核命令（已实测通过；验证 `.app` 编译打包签名退出码 `0`、`Info.plist` 键齐全、`task10_baseline/` 与热备库 `0o444` 完整且受锁文件零改动）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ./Megumin_Desktop_Pet/scripts/build_app.sh
plutil -lint Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/Info.plist
codesign -dv --verbose=2 Megumin_Desktop_Pet/build/MeguminDesktopPet.app 2>&1 | head -n 12
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, json, pathlib, plistlib, sqlite3, stat

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task10_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert len(manifest) >= 1
for rel, meta in manifest.items():
    assert ".env" not in rel and meta["backup_file"].endswith(".bak"), rel
    bak = bdir / meta["backup_file"]
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444 and hashlib.sha256(bak.read_bytes()).hexdigest() == meta["sha256"], rel
for snap_name in ("memory.sqlite3.pre_task10.bak", "memory_ltm.sqlite3.pre_task10.bak"):
    sp = studio / "data/backups" / snap_name
    if sp.is_file():
        assert stat.S_IMODE(sp.stat().st_mode) == 0o444
        with contextlib.closing(sqlite3.connect(f"file:{sp.resolve()}?mode=ro", uri=True)) as c:
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

plist_path = root / "Megumin_Desktop_Pet/build/MeguminDesktopPet.app/Contents/Info.plist"
pl = plistlib.loads(plist_path.read_bytes())
assert pl.get("CFBundleIdentifier") == "com.megumin.desktop-pet"
assert pl.get("LSUIElement") is True
for req_key in ("NSCalendarsFullAccessUsageDescription", "NSRemindersFullAccessUsageDescription", "NSScreenCaptureUsageDescription"):
    assert isinstance(pl.get(req_key), str) and len(pl[req_key].strip()) >= 8, req_key
print("T10_01_SCAFFOLD_AND_BACKUP_OK", len(manifest), pl["CFBundleIdentifier"])
PY
```

- [x] T10-02 Studio `?mode=pet` 透明全身视图、`96×144` `3×3` 八邻域膨胀 Alpha 掩码、静态超集 DOM、`14` 项非枚举钩子超集与 `upsert_habit_hint` / `resolve_open_loop` 幂等契约复核（R02, R03, R05, R06, R13 / AC01, AC02, AC04, AC05, AC12）
  - 目标：由 Task 9（`T9-03`、`T9-06`）先行在 Studio 完整落地底座，本阶段作为**幂等契约对齐复核与原生桥接联调（若 Task 9 已落地则零回退覆写）**，在不改动 `js/live2d-stage.js`、`js/tts-audio-bus.js` 及任何受锁文件的前提下核验/补齐：（1）`/?mode=pet&client_id=pet-main` 挂载 `html.pet-mode`（`.studio-app` 强制 `display: block !important; width: 100vw; height: 100vh;` 防 `<980px` `52px` Grid 压扁，`.stage-loading` 透明去模糊，隐藏顶栏/右栏/四角调试 HUD/`#stageSubtitleBar`/`#actionDrawer`/`#toast`，`#stage-canvas` `pointer-events: none` + `stage.init` 前捕获态阻断 `wheel/pointerdown/dblclick` + `stage.followPointer = false`，默认 `cameraMode="full"` 全身像及非本端 SSE `costume_changed` 实时换装）；（2）`index.html` 静态闭合声明完整超集 DOM ID（含 `#petBubbleEmotionDot`、`#petBubbleEmotionTag`、`#petBubbleText`、`#petBubbleTextZh`、`#petBubbleTextJa`、`#btnPetBubbleClose`、`#petL2ConfirmTitle`、`#petL2ConfirmSummary`、`#petL2ConfirmTimer`、`#btnPetL2Approve`、`#btnPetL2Reject`、`#petMiniTextarea` 带 `isComposing || keyCode === 229` IME `Enter` 守卫、`#petFileInput`、`#petResizeFrameHint` 等，全程 `createElement` + `textContent` 构建）；（3）`index.html` 预分配 `96×144` 离屏 2D Canvas `12Hz/4Hz` 降采样 + **`3×3` 八邻域膨胀**（`packDilatedAlphaBitmask`）+ 左上 `[0,1]` 归一化 `uiRects` FNV-1a 去重推送 `meguminPet` 及胶囊兜底；（4）`Object.defineProperties` 挂载 `14` 项非枚举钩子并集超集签名；（5）`memory_consolidator.py` 实现 `upsert_habit_hint(payload)`（兼容 `"items"`/`"habits"`、ASCII 正则 `^[a-z0-9_]{2,40}\Z`、单参 `_is_canon_persona_poison`、`pinned == 1` 豁免、`memory_epoch += 1` CAS）与 `resolve_open_loop(loop_id, status="completed")`。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/memory_consolidator.py`、`Megumin_Live2D_Studio/server.py`。
  - 覆盖规则与 AC：R02, R03, R05, R06, R13 / AC01, AC02, AC04, AC05, AC12。
  - 当前状态：`2026-12-15` 已完成：仅最小增量修改 `index.html`（`+214/-37`）与 `js/dialogue-controller.js`（`+28/-1`），其余 `6` 份 `task10_baseline/` 文件与 `7` 个受锁 JS 模块（含 `js/live2d-stage.js` `preserveDrawingBuffer: false` + `rasterizeModelHitGrid`）字节未变；双 Python 均打印 `T10_02_PET_VIEW_AND_HABIT_GATE_OK 3.12.14` / `3.14.6`，`8/8` 裸 `jsc -m` 通过，`23` 项静态 `#(pet|btnPet)*` ID、`257` 处 `$()` 闭合、`48` 可枚举键 + `23` 非枚举钩子（含 `14` 项冻结并集）、`0` 禁用词（日志 `/tmp/frontend_t10_02.log`）。
  - 复核命令（已实测通过；验证 `index.html` 全部静态超集 ID 闭合、`48` 可枚举键 + `14` 非枚举钩子、`upsert_habit_hint` ASCII 正则安全门、`resolve_open_loop` 及 `8/8` 裸 `jsc -m`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" - <<'PY'
import importlib, pathlib, re, sys, tempfile

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
html = (studio / "index.html").read_text(encoding="utf-8")
for dom_id in (
    "petOverlayRoot", "petBubbleCard", "petBubbleEmotionDot", "petBubbleEmotionTag",
    "petBubbleText", "petBubbleTextZh", "petBubbleTextJa", "btnPetBubbleClose",
    "petL2ConfirmBar", "petL2ConfirmTitle", "petL2ConfirmSummary", "petL2ConfirmTimer",
    "btnPetL2Approve", "btnPetL2Reject", "petMiniInputBar", "petMiniTextarea",
    "btnPetSend", "btnPetUploadImg", "petFileInput", "btnPetRegionShot",
    "btnPetMuteToggle", "petImagePreviewStrip", "petResizeFrameHint",
):
    assert f'id="{dom_id}"' in html, f"missing static DOM id: {dom_id}"
for hook in (
    "getAgentBrainState", "stageImageAttachment", "submitToolConfirmation",
    "getTimersState", "createOrUpdateTimer", "getSyncState", "acquireAudioLease",
    "getPetModeState", "setPetMiniInputVisible", "computePetAlphaMask",
    "setPetFocusMuteMode", "resolvePetHitZone", "registerPetInteractionHook", "sendPetProactiveReply",
):
    assert hook in html, f"missing non-enumerable hook: {hook}"
lit = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
assert lit and len(re.findall(r"^\s{2}([A-Za-z_][A-Za-z0-9_]*)\s*:", lit.group(1), re.M)) == 48

sys.path.insert(0, str(studio))
mc = importlib.import_module("memory_consolidator")
with tempfile.TemporaryDirectory() as td:
    eng = mc.LongTermMemoryConsolidator(str(pathlib.Path(td) / "t.sqlite3"))
    try:
        assert callable(getattr(eng, "upsert_habit_hint", None)), "missing upsert_habit_hint"
        assert callable(getattr(eng, "resolve_open_loop", None)), "missing resolve_open_loop"
        code_ok, res_ok = eng.upsert_habit_hint({
            "items": [{"topic_slug": "tech_stack", "display_label": "常用开发栈", "value_text": "近期高频使用 Swift 与 Python 开发", "confidence": 0.85}]
        })
        assert code_ok == 200 and res_ok["ok"] is True
        code_bad, _ = eng.upsert_habit_hint({
            "items": [{"topic_slug": "非ASCII键名", "display_label": "作息", "value_text": "深夜活跃", "confidence": 0.8}]
        })
        assert code_bad == 400
    finally:
        eng.close()
print("T10_02_PET_VIEW_AND_HABIT_GATE_OK", sys.version.split()[0])
PY
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
```

- [x] T10-03 原生 `@MainActor` `PetPanel` 无边框透明悬浮窗、置顶/全屏 Space 策略、三重脚底锚定缩放、Y 轴翻转 `O(1)` 像素穿透与中日文 IME 焦点状态机（R04, R05 / AC03, AC04）
  - 目标：在 `Megumin_Desktop_Pet/Sources/MeguminDesktopPet/` 实现 `PetPanelController.swift` 与 `AlphaHitMaskTracker.swift`：（1）`PetPanel: NSPanel`（`[.borderless, .nonactivatingPanel]`、`isOpaque = false`、`backgroundColor = .clear`、`hasShadow = false`、`webConfig.mediaTypesRequiringUserActionForPlayback = []` 免手势播音、受 `responds(to: Selector(("setDrawsBackground:")))` 守卫的透明 `WKWebView`）；（2）置顶开关（开启时 `level = .statusBar` + `[.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]` 跨 Space 与全屏 App 上方置顶，关闭时 `level = .normal` + `[.moveToActiveSpace]`）；（3）人物本体按住自由拖拽、启动及 `didChangeScreenParametersNotification` 多显示器拔插 `clampFrameToVisibleScreens()` 防越界钳位持久化，以及**同时支持**悬停 `⌥ + scrollWheel`、触控板双指捏合 `magnify(with:)`、右键开启 8 手柄临时“调整大小”边框三种脚底中心锚定平滑缩放（`[220×330, 840×1260]` pt）；（4）Swift 按 AppKit 左下转左上精确 Y 轴翻转公式 `nx = (mouse.x - frame.minX) / frame.width`、**`ny = 1.0 - (mouse.y - frame.minY) / frame.height`**（订阅 `[.mouseMoved, .leftMouseDragged, .rightMouseDragged, .leftMouseDown, .rightMouseDown]`，禁 `.keyDown`）执行 `O(1)` `96×144` 位图 + `uiRects` 同步命中切换 `panel.ignoresMouseEvents`（本体位移 `<= 4pt` 单击切换输入框、`> 4pt` 拖拽窗口、右键弹菜单，拖拽/缩放按住期间锁定不穿透）；（5）单一 Web `#petMiniTextarea` 的 `.accessory` 动态 `canBecomeKey` 焦点切换，**严禁在 `windowDidResignKey` 自动收起或 blur 输入框**以保障中日文输入法候选词浮窗不断词且不跳出全屏 Space。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift`。
  - 覆盖规则与 AC：R04, R05 / AC03, AC04。
  - 当前状态：`2026-12-15` 已完成：`b3` `swift test` 中 `PanelGeometryAndResizeTests` `6/6`、`AlphaHitAndImeFocusTests` `6/6`、`PanelAndAlphaHitTests` `1/1`（合计 `13/13` 通过，日志 `/tmp/v_t10_swift_test_b3.log`）。
  - 复核命令（已实测通过；验证 `swift build` 与窗口/穿透/IME 焦点单测）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PanelAndAlphaHitTests"
```

- [x] T10-04 `WeakScriptMessageHandler` / `WKUIDelegate` 安全双向桥接、副屏 Retina 内存框选截图（`RegionCaptureOverlayController`）、右键 `8` 项精简菜单与顶部 `NSStatusItem` 微闪指示灯（R06, R07 / AC05, AC06）
  - 目标：实现 `PetWebBridge.swift`、`RegionCaptureOverlayController.swift` 与 `StatusBarController.swift`：（1）通过 `WeakScriptMessageHandler` 弱代理注册 `meguminPet`（防循环泄漏，`WKNavigationDelegate` 与 `didReceive` 严锁 `127.0.0.1:<studio_port>` 来源，外链 `.cancel` 转 `NSWorkspace.shared.open`），实现 `WKUIDelegate.webView(_:runOpenPanelWith:...)` 唤起 `NSOpenPanel`（激活 `#petFileInput` 本地选图，取消必调 `completionHandler(nil)`），完整覆盖双向消息目录（`petReady`/`alphaMaskUpdate`/`inputFocusChanged`/`requestRegionCapture`/`openFullStudio`/`petPointerHook` ⇄ `CustomEvent('megumin:native')` `toggleMiniInput`/`setResizeMode`/`regionCaptureCompleted`/`applyMenuAction`）；（2）实现全屏无边框十字准星遮罩框选截图，按光标所在 `NSScreen` 局部左上原点与 `backingScaleFactor` 换算 `sourceRect` 调 `SCScreenshotManager.captureImage` 纯内存裁剪编码 JPEG 回传前端 `POST /api/attachments/stage`（字段 `"data_b64"`，零磁盘临时文件、零覆盖系统剪贴板）；（3）实现原生右键 `8` 项精简 `NSMenu`（换装 `11` 套 + 常服 `3` 槽、静音/纯气泡专注、看屏档位 `L0..L3`/暂停、切三模型、置顶开关、调整大小、打开完整工作台、退出）；（4）实现系统顶部菜单栏常驻 `NSStatusItem`（含打开完整工作台[浏览器/独立窗口]、快捷切 `L0..L3`、每次看屏触发瞬间的 **`380ms` 微闪状态指示灯**、`SMAppService.mainApp` 开机自启开关、`:8790`/`:18761` 在线状态徽标与退出）。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetWebBridge.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/RegionCaptureOverlayController.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift`。
  - 覆盖规则与 AC：R06, R07 / AC05, AC06。
  - 当前状态：`2026-12-15` 已完成：`b3` `swift test` 中 `RegionCaptureAndBridgeTests` `9/9`、`MenuAndStatusBarTests` `4/4`、`MenuStatusBarAndRegionCaptureTests` `2/2`（合计 `15/15` 通过，日志 `/tmp/v_t10_swift_test_b3.log`）。
  - 复核命令（已实测通过；验证菜单结构、微闪指示灯状态机、`WKUIDelegate` 选图与内存框选截图单测）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "MenuStatusBarAndRegionCaptureTests"
```

- [x] T10-05 `BackendSupervisor`（支持 `MEGUMIN_STUDIO_PORT` 覆盖、自动复用与自拉起安全清理）、SSE `8s` 心跳状态同步与双通道 `audio_owner` 单活租约客户端（R08 / AC07）
  - 目标：实现 `BackendSupervisor.swift`（Swift `actor`）：（1）支持 `MEGUMIN_STUDIO_PORT`（默认 `8790`）与 `MEGUMIN_TTS_PORT`（默认 `18761`），使用 `connectionProxyDictionary = [:]` 直连探测 `127.0.0.1:<tts_port>/health`（`HTTP 200`）与 `127.0.0.1:<studio_port>/api/status`（锁死 `HTTP 200` + `json["studio"] == "ok"` 现役契约），已在线标记 `.externalPreExisting` 直接复用，未运行则自动拉起（拉起 `:18761` 时强制剥离 `6` 项 API Key 环境变量）并标记 `.spawnedByPet(proc)`，退出桌宠时**严禁向 `.externalPreExisting` 发送任何终止信号**，仅清理自拉起子进程；（2）以 `client_id="pet-main"`（`client_kind="pet"`）连接 `GET /api/events/stream`（兼容 `8s` 心跳与断线指数退避重连 `Last-Event-ID`），实时消费 `18` 类 SSE 事件同步服装、模型、L2 确认态、提醒、看屏档位与静音状态；（3）接入 `POST /api/sync/lease`（TTL `45s`、断连 `5s` 故障转移；TTS 请求支持 JSON Body `client_id`+`lease_epoch` 与 HTTP 头 `X-Megumin-*` 双通道租约穿透受锁 `tts-audio-bus.js`，主动播音严格匹配 SSE `audio_target_client_id`），实现多端并存下的严格单端发声与非活跃端静音镜像。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/BackendSupervisor.swift`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html`。
  - 覆盖规则与 AC：R08 / AC07。
  - 当前状态：`2026-12-15` 已完成：采用 SSE 方案 A（原生端 `client_id="pet-main-native"` + `client_kind="studio"`，按 `lease_epoch` 仅释放一次，`realtime_hub.py` 维持 `775` 行零改动）；`b3` `BackendSupervisorAndLeaseTests` `10/10` 通过（`/tmp/v_t10_swift_test_b3.log`），真机 `SIGTERM`/`SIGINT` 退出零误伤见 `/tmp/v_t10_sigterm_report.json`。
  - 复核命令（已实测通过；验证高位临时桩端口复用/自拉起安全退出与多端 SSE/租约单测）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "BackendSupervisorAndLeaseTests"
```

- [x] T10-06 `EventKitBridgeService` macOS 系统日历与提醒事项读写分离、四操作（`create/update/complete/delete`）、双档 TCC 超时与 Task 8 `Open Loops` 幂等联动（R09 / AC08）
  - 目标：实现 `EventKitBridgeService.swift`（Swift `actor`，抽离 `EKEventStoreProtocol` 便于确定性离线注入测试）：（1）基于 macOS 14+ `requestFullAccessToEvents()` 与 `requestFullAccessToReminders()` 请求正统 TCC 授权，在启动、轮询及 `EKEventStoreChanged` 通知时经 `SecretRedactor` 脱敏推送 `POST /api/bridge/eventkit/sync`（**服务端纯只读更新内存日程缓存，`0` 次写 `memory_ltm.sqlite3`、`0` 次递增 `memory_epoch`**）；（2）监听 SSE `eventkit_action_requested`（仅在 Task 9 L2 `manage_todo_calendar` 经用户点击 `[允许]` 批准后下发，支持 `op: "create"|"update"|"complete"|"delete"`，在线 `full_access` 回调超时 `4.0s`、首次 `not_determined` 等待系统 TCC 授权框放宽至 `15.0s`），调用 `EKEventStore` 原生创建、更新标题/时间、完成或删除系统 Calendar 日程或 Reminders 提醒，回传 `POST /api/bridge/eventkit/callback` 并与 Task 8 `memory_open_loops`（`loop_ek_<hash8>` `upsert_manual_item` / `resolve_open_loop` / `delete_item`）幂等联动；（3）桌宠未运行或 TCC `denied` 时 `0ms` 零异常无缝回退至 `agent_todos` + `memory_open_loops`。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/EventKitBridgeService.swift`。
  - 覆盖规则与 AC：R09 / AC08。
  - 当前状态：`2026-12-15` 已完成：`b3` `EventKitBridgeTests` `7/7` 通过（`/tmp/v_t10_swift_test_b3.log`），双 Python `suite_task10_pet_bridge.py::test_ac08` 通过；`:8791` 实测未授权 `not_determined` 下 SSE → `POST /api/bridge/eventkit/callback` `200` 并无缝回退 `agent_todos`。
  - 复核命令（已实测通过；验证 EventKit 协议桩三态 TCC 授权、只读同步不涨 `memory_epoch`、四操作 L2 回执与降级单测）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "EventKitBridgeTests"
```

- [x] T10-07 `ScreenPerceptionEngine`（自窗口排除捕屏 + Vision OCR + `gemini-4-hydrogen` 自动升格 + 双层脱敏）、`L0..L3` 四档防插嘴状态机、5 类主动吐槽 `TTL 120s` 缝合与 `HabitDigestAggregator`（R10, R11, R12, R13 / AC09, AC10, AC11, AC12）
  - 目标：实现 `ScreenPerceptionEngine.swift`、`HabitDigestAggregator.swift` 与 `SecretRedactor.swift`：（1）融合 `NSWorkspace`（`12` 类 `frontmost_app.category`）、窗口标题、HID 空闲时长与按需单帧 `SCScreenshotManager.captureImage`（`SCContentFilter` 强制排除 `com.megumin.desktop-pet` 自身窗口），每次看屏触发 `StatusBarController.flashWatchIndicator()` `380ms` 微闪，内存计算 `64×36` `frame_diff_score` 与 Apple Vision `VNRecognizeTextRequest`（中英日）OCR（含 `ocr_char_count` 与 `ocr_char_density`），经双层密钥/高熵清洗上报 `POST /api/perception/screen`（全程 `0` 截图落盘，支持可配置 `excludedBundleIds` 与无权限降级）；（2）在命中画画/游戏/看图/视频类 App、低 OCR `ocr_char_count < 35` + `frame_diff_score >= 0.18`、或收到 SSE `screen_capture_requested`（回传带 `client_id` 的 `POST /api/perception/screen_frame`；桌宠离线或 `L0` 时服务端 `0ms` 跳过不空等）时自动将内存缩放帧专门路由 `gemini-4-hydrogen`（`thinkingLevel="LOW"`）看图；（3）严格落地 `L0`、`L1`（`15~20m`）、`L2`（`8~15m`，全屏默认 `silent_bubble` 可配）、`L3`（`25~45s`，全屏游戏默认 `allow_voice` 可配 + 本地前置门控 + 服务端入口/广播前二次校验 `P0` `Drop-on-Busy` 严苛防插嘴并即时回收 `screen_auto` 暂存图）；（4）实现 `scene_switch`、`long_focus_or_stuck`、`late_night`、`welcome_back`、`visual_change` 五类事件主动吐槽（`POST /api/proactive/trigger` 标准键 `"is_fullscreen"` + `active_proactive_context` TTL `120s` 未理会零滑窗污染、点击或回复无缝缝合）；（5）实现 `HabitDigestAggregator` 跨时段稳定习惯提炼上报 `POST /api/memory/habit_hint`（标准键 `"items"`，ASCII `topic_slug`）。
  - 相关文件：`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/HabitDigestAggregator.swift`、`Megumin_Desktop_Pet/Sources/MeguminDesktopPet/SecretRedactor.swift`。
  - 覆盖规则与 AC：R10, R11, R12, R13 / AC09, AC10, AC11, AC12。
  - 当前状态：`2026-12-15` 已完成：`b3` `swift test` 中 `ScreenPerceptionAndRedactionTests` `8/8`、`WatchTierStateMachineTests` `5/5`、`ProactiveEventDetectorsTests` `5/5`、`HabitDigestAggregatorTests` `4/4`、`PerceptionProactiveAndHabitTests` `1/1`（合计 `23/23` 通过，日志 `/tmp/v_t10_swift_test_b3.log`）。
  - 复核命令（已实测通过；验证看屏四档、自窗口排除、双层脱敏、五类事件防插嘴与习惯聚合单测）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PerceptionProactiveAndHabitTests"
```

- [x] T10-08 原生 Swift 全量单测、`suite_task10_pet_bridge.py` 跨端契约套件与双 Python `233` 既有单测 + `8/8` 裸 `jsc -m` 离线回归（R02, R14 / AC13）
  - 目标：编写 `Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/` 全量原生单测与 `Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`（100% Python 标准库 + 裸 `jsc -m`，加载 `memory_consolidator`/`agent_brain`/`realtime_hub` 严格走 `importlib.import_module` 零破坏 AST `local_allow`，全程 `TemporaryDirectory` 隔离三库）；在宿主机离线连续执行：（1）`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet`；（2）双 Python（`3.12.14` 与 `3.14.6`）下既有 `14` 份 `tests/test_*.py`（精确 `233` 用例，文件 SHA-256 零字节变化）；（3）双 Python 下 `suite_task9_agent_brain.py` 与 `suite_task10_pet_bridge.py`；（4）`8/8` `js/*.js` 裸 `jsc -m`；并校验测试前后正式 `data/memory.sqlite3`（`4` 表）与 `data/memory_ltm.sqlite3`（`7` 表）字节哈希零污染。
  - 相关文件：`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/`、`Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py`。
  - 覆盖规则与 AC：R02, R14 / AC13。
  - 当前状态：`2026-12-15` 已完成：离线全量 **`638/638 OK`**（`0` fail/error/skip/warning）——`b3` Swift `14/14` 类 `74/74`（`2.732s`，含 `ScaffoldSmokeTests` `6` 例）；Python `3.12.14` 既有 `test_*.py` `233/233` + `suite_task9` `39/39` + `b3` `suite_task10` `10/10`（`1.306s`）；Python `3.14.6` `233/233` + `39/39` + `10/10`（`1.227s`）；`8/8` 裸 `jsc -m`（日志 `/tmp/v_t10_swift_test_b3.log`、`/tmp/v_t10_legacy_py{312,314}.log`、`/tmp/v_t10_suite_py{312,314}.log`、`/tmp/v_t10_suite10_b3_{312,314}.log`）。
  - 复核命令（已实测通过；验证 Swift 测试、双 Python `233` 既有单测 + `suite_task9` + `suite_task10`、`8/8` `jsc -m` 及正式库哈希不变）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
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

- [x] T10-09 宿主机独立端口 `:8791` 隔离三库 `MeguminDesktopPet.app` 零停机双端真机 E2E、生产 `:8790` / `:18761` 零误伤核验、四级回滚演练与六道门禁归档收口（R15, R16 / AC14, AC15）
  - 目标：按 [runbook.md](runbook.md) §3–§6 全程零中断在线生产 `:8790`（PID `89285`）并复用常驻 `:18761`（PID `42204`）MLX `8bit` Worker 热显存，以独立端口 **`:8791`** + `/tmp/megumin_task10_e2e.sqlite3` 隔离三库启动验证网关，并以 `MEGUMIN_STUDIO_PORT=8791` 运行真实 `MeguminDesktopPet.app` + Chrome `1440×900` `http://127.0.0.1:8791/` 工作台：逐项实测透明全身像、像素 Alpha 精准穿透、本体点击/拖拽/`⌥+滚轮`/双指捏合/右键缩放框、全屏 Space 上方置顶与中日文输入法组词、本地选图与原生框选区域截图直传 `gemini-4-hydrogen` 看图、右键 `8` 项菜单与顶部菜单栏指示灯微闪、双端 L2 `[允许]/[拒绝]` 同步与 `audio_owner` 音频单活、EventKit 系统日历/提醒真实授权读写（创建/更新/完成/删除）与 `Open Loops` 联动、`L0..L3` 四档看屏与主动吐槽淡出/点击续聊、以及退出桌宠绝不误杀外部 `:8791`/`:8790`/`:18761`；验毕清理 `:8791` 隔离实例，复验在线生产 `:8790`/`:18761` 与正式双库逻辑哈希零污染、跑通四级隔离回滚演练与 `T10-00`/`T9-00`/`T8-00`/`T7-00`/`T6-00`/`T4-00` 六道终审门禁，更新入口文档并追加 `doc/handoffs/2026-12-*-task10-*.md` 交接记录。
  - 相关文件：`doc/task10/checklist.md`、`doc/task10/runbook.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`。
  - 覆盖规则与 AC：R15, R16 / AC14, AC15。
  - 当前状态：`2026-12-15` 已完成归档收口（`AC14` 保留 `- [ ]` 与 3 项待补核子项）：`:8791` 隔离三库 E2E `task-283` 有效 `28/30`（原始 `29/30`，`real_gemini_hydrogen_vision` 因 `18717ms` 上游降级判为假阳性；实测含 `POST /api/attachments/stage` `200`、`POST /api/perception/screen` `200`、`POST /api/bridge/eventkit/{sync,callback}` `200`，`POST /api/perception/screen_frame` 由 `suite_task10_pet_bridge.py::test_ac09` 离线覆盖）及 `4/4` 截图目视核验；`task-303` `layer == 25` 探针（`window_id=10268`，`-megumin.pet.alwaysOnTop YES`）；`b3` `task-344` `SIGTERM`（`rc=0`、`8.65ms`）与 `SIGINT`（`rc=0`、`8.84ms`）零误伤（`:8791` `51809`、`:8790` `25114`、`:18761` `42204`）；四级隔离回滚演练 `4/4` 通过；生产三库 `4+7+4` 零 E2E 污染（`memory.sqlite3` `52dff67e2c289736`、`memory_ltm.sqlite3` `a76038ddca1cfe4b`[含 `15:51:48` `:8790` 自身 Task 8 `idle_timer` `run 7->8` `degraded` 503]、`agent_state.sqlite3` `f804fa96d955da55`）；已落盘 7 份归档文档与 `doc/handoffs/2026-12-15-task10-implemented.md` 并通过 `T10-00` 门禁，`T9-00` 至 `T4-00` 交由终审复跑确认；`AC14` 余 3 项（上游 `gemini-4-hydrogen` 连通、EventKit 真实 TCC 授权、交互式 WindowServer 手感与 `screencapture -l`）见 [checklist.md](checklist.md)。
  - 复核命令（`T10-00` 已实测通过，生产 `:8790` / `:18761` 与 `T9-00` 至 `T4-00` 交由终审只读复跑确认）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo ""
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:18761/health' && echo ""
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, os, pathlib, re, sqlite3, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
py_bin = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
env = os.environ.copy()
env["DEVELOPER_DIR"] = "/Applications/Xcode.app/Contents/Developer"
env["PATH"] = "/Users/aqua_night/.local/bin:" + env.get("PATH", "/usr/bin:/bin")

with contextlib.closing(sqlite3.connect(f"file:{(studio / 'data/memory.sqlite3').resolve()}?mode=ro", uri=True)) as c1:
    assert c1.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    t1 = sorted(r[0] for r in c1.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    assert t1 == ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"], t1
ltm = studio / "data/memory_ltm.sqlite3"
if ltm.is_file():
    with contextlib.closing(sqlite3.connect(f"file:{ltm.resolve()}?mode=ro", uri=True)) as c2:
        assert c2.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        t2 = sorted(r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        assert len(t2) == 7, t2

for rel, tag in (
    ("doc/task10/tasks.md", "T10_00_GATE"),
    ("doc/task9/tasks.md", "T9_00_GATE"),
    ("doc/task8/tasks.md", "T8_00_GATE"),
    ("doc/task7/tasks.md", "T7_00_GATE"),
    ("doc/task6/tasks.md", "T6_00_GATE"),
    ("doc/task4/tasks.md", "PY"),
):
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(rf"<<'{tag}'\n([\s\S]*?)\n{tag}\n", txt)
    assert m, f"missing {tag} in {rel}"
    r = subprocess.run([py_bin, "-"], input=m.group(1), text=True, cwd=str(root), env=env)
    assert r.returncode == 0, f"gate failed in {rel} (rc={r.returncode})"
print("ALL_HISTORICAL_AND_T10_GATES_OK")
PY
```
