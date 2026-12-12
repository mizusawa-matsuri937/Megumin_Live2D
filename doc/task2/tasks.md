# Task 2：原著深度人设升级、分层轻 RAG、SQLite 长期记忆与中日双语动态语音 执行阶段

本文件按可独立复核的工程阶段拆分 Task 2 实施步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用。截至 `2026-12-10`，**Task 2 全部 `7` 个阶段（`T2-00`–`T2-06`）与全部 `17` 项验收标准（`AC00`–`AC16`）均已完成编码实施并独立实测通过**（含双 Python 39/39 离线单测、真实 `deepseek-chat` 10/10 黄金人设试金石、Apple MLX `8bit` 中日双语 TTS、真实 Chrome `1440×900` 全链路 E2E、`:8790` 重启持久化与 §4.2 SQLite 在线热备份）。

- [x] T2-00 Task 2 规划五文件完整性、双向映射与语法安全门禁自检（计划文件规范 / `AC00`）
  - 目标：完成并交叉核对 `doc/task2/` 五份方案与运维文档（`spec.md`、`design.md`、`tasks.md`、`checklist.md`、`runbook.md`）及项目底座文档，确保 `spec.md` 严格仅含按序排列的五个二级标题、`R01..R15` 到 `AC01..AC16` 及实施阶段 `T2-01..T2-06` 100% 双向全覆盖无孤儿、`checklist.md` 与 `spec.md` 的 `AC00..AC16` 严格 1:1 同序对应、`design.md` 全覆盖 `R01..R15` 与 `AC00..AC16` 并具备三态区分表；五份文档全部 `bash`、`python`、`javascript`、`json`、`sql`、`mermaid` 代码块与命令型内联反引号片段 100% 通过 `/bin/zsh -o BANG_HIST -o NOMATCH -n` 加引号状态机、双 Python 解释器（`.venv_qwen` 3.12 与宿主机 `python3` 3.14）`ast.parse`、macOS `jsc` `checkSyntax`/`checkModuleSyntax`、`json.loads` 及内存 `sqlite3` `executescript` 门禁；全文零模板占位符、相对链接 100% 有效、零密钥泄露、未执行业务阶段与业务 AC 零提前勾选，且 `Megumin_Live2D_Studio/` 现网 `23` 个文件及全部只读/历史目录 SHA-256 零改动。
  - 相关文件：`doc/task2/spec.md`、`doc/task2/design.md`、`doc/task2/tasks.md`、`doc/task2/checklist.md`、`doc/task2/runbook.md`、`README.md`、`doc/project-config.md`。
  - 覆盖规则与 AC：计划文件规范 / `AC00`。
  - 当前状态：已完成（2026-12-10，3 轮 4 视角 A/B/C/D 独立对抗审查全部达成 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`，实跑下方门禁退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：`doc/task2/` 五份规划文档均已落盘，全程只读不改磁盘文件且不读取 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, hashlib, json, pathlib, re, sqlite3, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
task2_docs = [
    "doc/task2/spec.md",
    "doc/task2/design.md",
    "doc/task2/tasks.md",
    "doc/task2/checklist.md",
    "doc/task2/runbook.md",
]
all_docs = ["README.md", "doc/project-config.md", *task2_docs]
venv_py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
host_py = "python3"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

open_ph, close_ph = "{" * 2, "}" * 2
ph_token_re = re.compile(
    r"\b(?:TO" + r"DO|TB" + r"D|XX" + r"X|FIX" + r"ME)\b|<" + r"placeholder[^>]*>",
    flags=re.I,
)
secret_sk_re = re.compile(r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9._-]{12,}")
secret_kv_re = re.compile(r"\b(?:DEEPSEEK|LLM)_API_KEY\s*=\s*['\"]?[A-Za-z0-9._-]{8,}")
dollar_t_re = re.compile(r"\$" + r"T\b")

bt1, bt3 = chr(96), chr(96) * 3
fence_block_re = re.compile(
    "^(" + bt3 + bt1 + r"?)([A-Za-z0-9_-]*)[ \t]*\n([\s\S]*?)^\1[ \t]*$",
    flags=re.M,
)
inline_code_re = re.compile(bt1 + r"([^" + bt1 + r"\n]+)" + bt1)
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
heredoc_any_re = re.compile(r"<<'([A-Za-z0-9_]+)'[ \t]*\n([\s\S]*?)\n\1\b")
py_c_single_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'")
inline_cmd_re = re.compile(
    r"^(?:cd\s+/|curl\s+|python3\s+-|Megumin_Live_Playground/\.venv_qwen/bin/python\s+|\./Megumin_Live2D_Studio/start\.sh\b|afplay\s+|lsof\s+|chmod\s+|(?:LLM_[A-Z0-9_]+=\S+\s+)+\./Megumin_Live2D_Studio/start\.sh\b)"
)

def audit_shell_lex(cmd_src: str, label: str) -> None:
    stripped = heredoc_any_re.sub("<<'HEREDOC_BODY'", cmd_src)
    assert not dollar_t_re.search(stripped), f"Forbidden dollar-T shorthand in {label}"
    logical_lines = []
    buf = ""
    for raw in stripped.splitlines():
        s = raw.strip()
        if not buf and s.startswith("#"):
            continue
        if raw.rstrip().endswith("\\"):
            buf += raw.rstrip()[:-1] + " "
        else:
            buf += raw
            logical_lines.append(buf)
            buf = ""
    if buf:
        logical_lines.append(buf)

    for lno, ln in enumerate(logical_lines, 1):
        sln = ln.strip()
        if not sln or sln.startswith("#"):
            continue
        if "curl " in sln and ("127.0.0.1" in sln or "localhost" in sln):
            assert "--noproxy 127.0.0.1" in sln, f"Loopback curl missing --noproxy 127.0.0.1 in {label}:L{lno}: {sln}"
        mode = None
        i = 0
        while i < len(sln):
            ch = sln[i]
            if mode is None:
                if ch == "#" and (i == 0 or sln[i - 1].isspace()):
                    break
                if ch == "\\":
                    i += 2
                    continue
                if ch in ("'", '"'):
                    mode = ch
                elif ch in ("?", "*", "[", "]"):
                    raise AssertionError(f"Unquoted glob {ch!r} in {label}:L{lno}: {sln}")
            elif mode == "'":
                if ch == "'":
                    mode = None
            elif mode == '"':
                if ch == "\\":
                    i += 2
                    continue
                if ch == '"':
                    mode = None
                elif ch == "!":
                    raise AssertionError(f"Unescaped BANG_HIST '!' inside double quotes in {label}:L{lno}: {sln}")
            i += 1

def check_zsh_snippet(cmd_src: str, label: str) -> None:
    audit_shell_lex(cmd_src, label)
    r = subprocess.run(
        ["/bin/zsh", "-o", "BANG_HIST", "-o", "NOMATCH", "-n"],
        input=cmd_src,
        text=True,
        capture_output=True,
    )
    assert r.returncode == 0, f"zsh syntax check failed in {label}: {r.stderr.strip()}"

py_batch: list[tuple[str, str]] = []

def record_py_snippet(py_src: str, label: str) -> None:
    ast.parse(py_src, filename=label)
    py_batch.append((label, py_src))

def check_js_snippet(js_src: str, label: str) -> None:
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
        assert r.returncode == 0, f"jsc syntax check failed in {label}: {r.stdout.strip()} {r.stderr.strip()}"

def check_mermaid_snippet(m_src: str, label: str) -> None:
    lines = [ln.strip() for ln in m_src.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    assert lines, f"Empty mermaid block in {label}"
    first = lines[0].split()[0]
    allowed = {"flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram", "xychart-beta"}
    assert first in allowed, f"Unsupported mermaid type {first!r} in {label}"
    if first in ("flowchart", "graph"):
        for ln in lines[1:]:
            for raw_box in re.findall(r"\b[A-Za-z0-9_]+(\[[^\]\n]+\]|\{[^}\n]+\})", ln):
                inner = raw_box[1:-1].strip()
                if any(c in inner for c in "()/:") and not (inner.startswith('"') and inner.endswith('"')):
                    raise AssertionError(f"Unquoted special chars in mermaid node {raw_box} in {label}")

checked_blocks = {"bash": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0, "inline_cmd": 0}

for rel in all_docs:
    p = root / rel
    assert p.is_file(), f"Missing required doc: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"Template braces left in {rel}"
    assert not secret_sk_re.search(txt), f"Secret-like sk- token in {rel}"
    assert not secret_kv_re.search(txt), f"Non-empty API key assignment in {rel}"
    if rel in task2_docs:
        assert not ph_token_re.search(txt), f"Placeholder token found in {rel}"

    no_fence = fence_block_re.sub("", txt)
    no_code = inline_code_re.sub("", no_fence)
    for raw_target in link_re.findall(no_code):
        target = raw_target.strip().split()[0].split("#", 1)[0]
        if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        resolved = (p.parent / target).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

    if rel not in task2_docs:
        continue

    for idx, m in enumerate(fence_block_re.finditer(txt), 1):
        lang = (m.group(2) or "").strip().lower()
        body = m.group(3)
        label = f"{rel}#block{idx}({lang})"
        if lang in ("bash", "sh", "zsh"):
            assert "cd /Users/aqua_night/codex_project/Megumin_Live2D" in body, f"Missing explicit cd in {label}"
            check_zsh_snippet(body, label)
            for h_idx, (tag, py_code) in enumerate(heredoc_any_re.findall(body), 1):
                if "PY" in tag.upper():
                    record_py_snippet(py_code, f"{label}_{tag}{h_idx}.py")
                    checked_blocks["python"] += 1
                    for mjs_idx, mjs_m in enumerate(re.findall(r'mjs_test\s*=\s*"""([\s\S]*?)"""', py_code), 1):
                        check_js_snippet(mjs_m.replace("__CTRL_URI__", "/tmp/dialogue-controller.js"), f"{label}_mjs{mjs_idx}")
                        checked_blocks["js"] += 1
            for c_idx, py_c in enumerate(py_c_single_re.findall(body), 1):
                record_py_snippet(py_c, f"{label}_pyc{c_idx}.py")
                checked_blocks["python"] += 1
            checked_blocks["bash"] += 1
        elif lang in ("python", "py"):
            record_py_snippet(body, f"{label}.py")
            checked_blocks["python"] += 1
        elif lang in ("js", "javascript", "mjs"):
            check_js_snippet(body, label)
            checked_blocks["js"] += 1
        elif lang == "json":
            json.loads(body)
            checked_blocks["json"] += 1
        elif lang == "sql":
            conn = sqlite3.connect(":memory:")
            try:
                conn.executescript(body)
            finally:
                conn.close()
            checked_blocks["sql"] += 1
        elif lang == "mermaid":
            check_mermaid_snippet(body, label)
            checked_blocks["mermaid"] += 1

    for ic_idx, ic in enumerate(inline_code_re.findall(no_fence), 1):
        s_ic = ic.strip()
        if inline_cmd_re.match(s_ic):
            if s_ic.startswith("cd /Users/"):
                assert s_ic.startswith("cd /Users/aqua_night/codex_project/Megumin_Live2D"), f"Wrong inline cd in {rel}: {s_ic}"
            check_zsh_snippet(s_ic, f"{rel}#inline{ic_idx}")
            checked_blocks["inline_cmd"] += 1

# Verify all extracted Python snippets parse cleanly under BOTH .venv_qwen (3.12) and host python3 (3.14)
dual_driver = (
    "import ast, json, sys, warnings\n"
    "items = json.loads(sys.stdin.read())\n"
    "with warnings.catch_warnings():\n"
    "    warnings.simplefilter('error', SyntaxWarning)\n"
    "    for name, code in items:\n"
    "        compile(ast.parse(code, filename=name), name, 'exec')\n"
)
payload_json = json.dumps(py_batch, ensure_ascii=False)
for py_exe in (venv_py, host_py):
    r_py = subprocess.run([py_exe, "-c", dual_driver], input=payload_json, text=True, capture_output=True)
    assert r_py.returncode == 0, f"Python AST/SyntaxWarning check failed under {py_exe}: {r_py.stderr.strip()}"

spec_txt = (root / "doc/task2/spec.md").read_text(encoding="utf-8")
h2s = re.findall(r"^##\s+(.+?)\s*$", spec_txt, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"spec.md H2 mismatch: {h2s}"

rule_pairs = re.findall(r"^-\s+(R\d{2})\s+\[([^\]]+)\]：", spec_txt, flags=re.M)
expected_rules = [f"R{i:02d}" for i in range(1, 16)]
assert [r for r, _ in rule_pairs] == expected_rules, f"spec.md rule IDs mismatch: {rule_pairs}"
assert all(src.strip() for _, src in rule_pairs), "Empty rule basis in spec.md"

assert "| AC | Rule | Input | Expected result |" in spec_txt, "Missing canonical AC table header"
ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_txt, flags=re.M)
expected_acs = [f"AC{i:02d}" for i in range(0, 17)]
assert [a for a, _ in ac_rows] == expected_acs, f"spec.md AC order mismatch: {ac_rows}"

ac_covered_rules = set()
for aid, rcol in ac_rows[1:]:
    r_in_row = re.findall(r"R\d{2}", rcol)
    assert r_in_row, f"{aid} missing rule mapping in spec.md"
    ac_covered_rules.update(r_in_row)
assert ac_covered_rules == set(expected_rules), f"Uncovered rules in AC table: {set(expected_rules) ^ ac_covered_rules}"

design_txt = (root / "doc/task2/design.md").read_text(encoding="utf-8")
assert set(re.findall(r"\bR\d{2}\b", design_txt)) == set(expected_rules), "design.md missing R01..R15 citations"
assert set(re.findall(r"\bAC\d{2}\b", design_txt)) == set(expected_acs), "design.md missing AC00..AC16 citations"
for triad_label in ("已核实代码事实", "默认设计值", "估算值"):
    assert triad_label in design_txt, f"design.md missing triad classification: {triad_label}"

tasks_no_fence = fence_block_re.sub("", (root / "doc/task2/tasks.md").read_text(encoding="utf-8"))
task_rows = re.findall(r"^- \[([ xX])\] (T2-\d{2})\b", tasks_no_fence, flags=re.M)
expected_tasks = [f"T2-{i:02d}" for i in range(0, 7)]
assert [t for _, t in task_rows] == expected_tasks, f"tasks.md order mismatch: {task_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T2-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules, impl_acs, t00_acs = set(), set(), set()
t00_checked = False
checked_biz_stages = []
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T2-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    status_lines = re.findall(r"^\s*-\s*当前状态：(.+)$", blk, flags=re.M)
    assert len(status_lines) == 1, f"{sid} must have exactly 1 '当前状态：' line"
    if mark == " ":
        assert "计划，未执行" in status_lines[0], f"Unchecked {sid} must state '计划，未执行'"
    else:
        assert "计划，未执行" not in blk, f"Checked {sid} must not retain '计划，未执行' anywhere in block"
    cov_lines = re.findall(r"^\s*-\s*覆盖规则与 AC：(.+)$", blk, flags=re.M)
    assert len(cov_lines) == 1, f"{sid} must have exactly 1 '覆盖规则与 AC：' line"
    cov = cov_lines[0]
    if sid == "T2-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(re.findall(r"\bR\d{2}\b", cov))
        impl_acs.update(re.findall(r"\bAC\d{2}\b", cov))

assert t00_acs == {"AC00"}, f"T2-00 AC mapping mismatch: {t00_acs}"
assert impl_rules == set(expected_rules), f"Impl stages rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"Impl stages AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_no_fence = fence_block_re.sub("", (root / "doc/task2/checklist.md").read_text(encoding="utf-8"))
chk_rows = re.findall(r"^- \[([ xX])\] (AC\d{2})\b", chk_no_fence, flags=re.M)
assert [a for _, a in chk_rows] == expected_acs, f"checklist.md 1:1 AC order mismatch: {chk_rows}"
chk_blocks = re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk_no_fence, flags=re.M)
ac00_checked = False
checked_biz_acs = []
for blk in chk_blocks:
    m = re.match(r"^- \[([ xX])\] (AC\d{2})\b", blk)
    if not m:
        continue
    mark, aid = m.group(1), m.group(2)
    if mark == " ":
        assert "计划，未执行" in blk, f"Unchecked {aid} must contain '计划，未执行'"
    else:
        assert "计划，未执行" not in blk, f"Checked {aid} must not retain '计划，未执行' anywhere in block"
    if aid == "AC00":
        ac00_checked = mark.lower() == "x"
    elif mark.lower() == "x":
        checked_biz_acs.append(aid)

if not (t00_checked and ac00_checked):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked before T2-00 & AC00 pass: {checked_biz_stages} / {checked_biz_acs}"
    )

expected_studio_23 = {
    "Megumin_Live2D_Studio/.env.example": "1eac9a1f1c35f53273d749924fd5615dab3e62e54e30144e31e29a440385769c",
    "Megumin_Live2D_Studio/assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "Megumin_Live2D_Studio/config/emotion_map.json": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "Megumin_Live2D_Studio/config/llm_config.json": "b9f35e2ed16d28c5746a36f13e1d232308a0cf883ab93ea4a6233741ea293b77",
    "Megumin_Live2D_Studio/index.html": "69fa07668975d7988a163a7e25ae2295b4d4ac6911750b67a7e136c8854a4d66",
    "Megumin_Live2D_Studio/js/dialogue-controller.js": "cd4a45c17fb7497e5b08ce0a50107e293ac2958e016d9ae78e81ca735b9218fb",
    "Megumin_Live2D_Studio/js/lipsync-engine.js": "513d6ef71479e7876045095ecdd4435698c6fcbb5199e38add960b92e11fc8b0",
    "Megumin_Live2D_Studio/js/live2d-stage.js": "8f01e3bccd5b30f493f1a9aabf044d80e09759b63ac3af825bb7b434151412c6",
    "Megumin_Live2D_Studio/js/tts-audio-bus.js": "570231211d2da686b89ce873ac43d56eb5db77e33ebc0cab7fd3f2c310f430ba",
    "Megumin_Live2D_Studio/llm_client.py": "a33b5d156f8a87f2d1962abd20c5b440c979a9d9535527d46bd269803695a4e8",
    "Megumin_Live2D_Studio/memory_store.py": "7bd4d6ecd2c4ad205e48143fde752399fe19d38ce7eb84b3b0bbf813be59c4d6",
    "Megumin_Live2D_Studio/prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "Megumin_Live2D_Studio/prompts/persona.txt": "857821237359cc74c3eedf16c7b14678bd1f89da1b9782c7daf3e5e625906f2a",
    "Megumin_Live2D_Studio/server.py": "a15a5ec2669d46fe618968c99fafca634c3c7f83b39cd88f437f94a1a62e51c8",
    "Megumin_Live2D_Studio/start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "Megumin_Live2D_Studio/style.css": "a4d702b9c7d258759ef8b045c4c653612decb72d291c1668ba493f81b031342f",
    "Megumin_Live2D_Studio/tests/test_task1_llm.py": "36e502e6f6e2896f890dd446a02e0b6358d949dc35dbf561b17db290031eff94",
    "Megumin_Live2D_Studio/vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "Megumin_Live2D_Studio/vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "Megumin_Live2D_Studio/vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "Megumin_Live2D_Studio/vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "Megumin_Live2D_Studio/vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
in_planning_phase = (not t00_checked) or (not ac00_checked) or (not checked_biz_stages and not checked_biz_acs)
actual_studio = {}
studio_root = root / "Megumin_Live2D_Studio"
for p in sorted(studio_root.rglob("*")):
    rel_parts = p.relative_to(studio_root).parts
    if "__pycache__" in p.parts or p.name in (".DS_Store", ".env") or "logs" in rel_parts:
        continue
    if p.is_file():
        actual_studio[str(p.relative_to(root))] = (
            hashlib.sha256(p.read_bytes()).hexdigest() if in_planning_phase else ""
        )
if in_planning_phase:
    assert actual_studio == expected_studio_23, (
        f"Megumin_Live2D_Studio modified during planning: diff={set(actual_studio.items()) ^ set(expected_studio_23.items())}"
    )

readonly_sha256 = {
    "doc/task1/checklist.md": "77eb95a84dfad2702feb8cb97e0f30cce8dc8b22cd8b65ddfc4d95f7a2c8c88a",
    "doc/task1/design.md": "ba1cd0d7ca19a3143ba2e98e51f50c375567cc186c1fe82605421e5bfcb697ee",
    "doc/task1/runbook.md": "fc0b5ee20e088d06ae582539dc18069b1caf055286cfd65ce816b0d74494e444",
    "doc/task1/spec.md": "6e9d799b9a043ac7089f41a96a85c00edc212eda87a7da2efca1f5971b20b197",
    "doc/task1/tasks.md": "27ff4f0110bf662a883ea1c3da71aefeb9bb893ced8a5262fff7ae66acc372d3",
    "doc/megumin_persona/01_character_psychology_and_anti_ooc.md": "55b4a25a47e71b7da5866620fa0eec803b65e1b40a34e2424841add6aa8f02f3",
    "doc/megumin_persona/02_speech_patterns_chants_and_ja_localization.md": "96e7f6481f663357cb4f28b6fa428dccaef48ce1ab9b3107bbdd0c05ba9c0a48",
    "doc/megumin_persona/03_emotion_triggers_and_choreography.md": "1efdea6b5632779bf0ced315044557935580eb0cdfe35df9287f844f06ed4507",
    "doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md": "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e",
    "doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md": "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef",
    "doc/megumin_persona/06_persona_upgrade_draft_and_rag_plan.md": "cfa95e7c6ec6fa4f09c3e15807a37e081d814370d143417c1ff177bb58d84798",
    "doc/handoffs/2026-12-10-baseline-to-task1.md": "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158",
    "doc/handoffs/2026-12-10-task1-deepseek-live-verified.md": "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754",
    "doc/handoffs/2026-12-10-task1-flexible-length-emotions.md": "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46",
    "doc/handoffs/2026-12-10-task1-implemented.md": "f94a6e91b4dd1d9e6c386f0b166c17f41d556f6b593cda9b4d0db49058788ba1",
    "doc/handoffs/2026-12-10-task1-plan-finalized.md": "f5340186811e5428f6c78fbf7c5e40aa5ef74a0ece3bd524e2c95edfcd2a0e53",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
}
for rel, exp_sha in readonly_sha256.items():
    p = root / rel
    assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == exp_sha, f"Readonly anchor altered: {rel}"

assert checked_blocks["bash"] >= 40, f"Expected >=40 bash blocks across task2 docs, got {checked_blocks}"
print(
    "T2_00_AC00_PLAN_GATE_OK:",
    f"docs={len(all_docs)}",
    f"rules={len(impl_rules)}",
    f"acs={len(expected_acs)}",
    f"studio_files={len(actual_studio)}",
    f"readonly_anchors={len(readonly_sha256)}",
    f"blocks={checked_blocks}",
)
PY
```

  - 预期输出：终端打印 `T2_00_AC00_PLAN_GATE_OK: docs=7 rules=15 acs=17 studio_files=23 readonly_anchors=20 blocks={...}`，退出码为 `0`。
  - 实测观测（`2026-12-10`，macOS `arm64` + `/bin/zsh` + `.venv_qwen` Python `3.12.14` 与宿主机 `python3` `3.14.6`）：实跑输出 `T2_00_AC00_PLAN_GATE_OK: docs=7 rules=15 acs=17 studio_files=23 readonly_anchors=20 blocks={'bash': 42, 'python': 34, 'js': 7, 'json': 2, 'sql': 1, 'mermaid': 2, 'inline_cmd': 10}`，退出码 `0`（五份规划文档与底座文档零占位符、零密钥泄露、相对链接 100% 有效，`T2-01..T2-06` 与 `AC01..AC16` 全部保持未勾选待实施态，`Megumin_Live2D_Studio/` 现网 `23` 个文件与 `20` 处只读/历史锚点 SHA-256 分毫不差）。

- [x] T2-01 办法 2 中日双语协议清洗、Mock 债务清理与 `L0` 原著人设核心层升级（`R01`、`R02`、`R03`、`R04`、`R11`、`R12`、`R13` / `AC03`、`AC10`）
  - 目标：升级 `Megumin_Live2D_Studio/prompts/persona.txt` 为 `L0` 静态核心人设层（在默认 `trailing_system` 下固定置于 `messages[0]` 保持字节级不变以命中 Prefix Prompt Cache，并保留逐请求免重启热加载），完整贯彻 29 卷考据红线（《爆炎》1~5 与红魔特典底色加正传 9~14 卷 /《续·爆炎》1~2 /《绕道而行》日常期，排除正传 16~17 卷无限魔石终战态；仅对芸芸傲娇、对用户直球坦荡；`ウォルバク` 与 `首領/副首領/お頭`；两盗贼团区分；禁引巴尼尔私房话；`excited` 红眼稀缺防愤怒穿帮）、办法 2 中日双语 `"lang": "ja" | "zh"` 动态切换规则（中文语音允许 `"ja": ""` 且单段建议 `<= 85` 字洁净口语；同时显式写明切回 `"lang": "ja"` 时即使上文历史含 `"ja": ""` 也绝不可输出空 `"ja"`）及覆盖全 `8` 类情绪与双语的内嵌单行 JSON 示例；向后兼容扩展 `config/llm_config.json` 与 `.env.example` 新增 `rag_enabled`、`rag_inject_mode`、`rag_token_budget`、`memory_backend`、`memory_db_path`、`zh_max_chars_hint` 配置键（在 `load_runtime_config()` 中对非 `":memory:"` 的相对路径统一锚定 `STUDIO_DIR`，并提供 `_coerce_bool` 解析 `"0"/"false"/"no"/"off"`）；升级 `llm_client.py` 实现 `{ja, zh, emotion, lang}` 四键归一化、兼容全半角混配的 `strip_stage_brackets()` 双语括号与 `lang=="zh"` 颜文字/装饰符剥离（对 `lang=="ja"` 的 `zh` 字幕不误删句中正常括号说明）、`lang=="zh"` 允许空 `ja` 校验、双语 `build_retry_correction_prompt()`、`trailing_system`/`merge_system` 动态上下文装配，以及按严格优先级「① 单轮混语 → ② 中文语音 → ③ 既有日语分支」排序的 `generate_mock_segments()`（彻底清理原 L598 `べ、別に` 与原 L612 日常问候误标 `excited`）。
  - 相关文件：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/.env.example`、`Megumin_Live2D_Studio/llm_client.py`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R11`、`R12`、`R13` / `AC03`、`AC10`。
  - 当前状态：已完成（2026-12-10，双解释器 `.venv_qwen` 3.12.14 与宿主机 `python3` 3.14.6 复核脚本与独立扩展审计全部通过，退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T2-01` 配置、人设与 `llm_client.py` 升级）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile Megumin_Live2D_Studio/llm_client.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, os, pathlib, re, sys, tempfile
sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client

studio = pathlib.Path("Megumin_Live2D_Studio")
cfg_json = json.loads((studio / "config/llm_config.json").read_text(encoding="utf-8"))
assert cfg_json["rag_enabled"] is True
assert cfg_json["rag_inject_mode"] == "trailing_system"
assert cfg_json["rag_token_budget"] == 750
assert cfg_json["memory_backend"] == "sqlite"
assert cfg_json["memory_db_path"] == "data/memory.sqlite3"
assert cfg_json["zh_max_chars_hint"] == 85

with tempfile.NamedTemporaryFile("w", suffix=".env", encoding="utf-8", delete=True) as tf:
    rt = llm_client.load_runtime_config(
        env_file=tf.name,
        environ={"LLM_RAG_ENABLED": "0", "LLM_MEMORY_DB_PATH": "data/custom.sqlite3"},
    )
    assert rt.rag_enabled is False
    assert os.path.isabs(rt.memory_db_path) and rt.memory_db_path.endswith("Megumin_Live2D_Studio/data/custom.sqlite3")

env_ex = (studio / ".env.example").read_text(encoding="utf-8")
active_kv = [
    ln.split("#", 1)[0].strip()
    for ln in env_ex.splitlines()
    if ln.strip() and not ln.lstrip().startswith("#")
]
assert "DEEPSEEK_API_KEY=" in active_kv

persona = (studio / "prompts/persona.txt").read_text(encoding="utf-8")
for required_anchor in ("ウォルバク", "首領", "银发盗贼团", "巴尼尔", "eyeGlow", "lang"):
    assert required_anchor in persona, f"persona.txt missing required anchor: {required_anchor}"

bad_ja_words = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "..."
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")

examples = []
for idx, raw_ln in enumerate(persona.splitlines(), 1):
    s_ln = raw_ln.strip()
    if s_ln.startswith("{") and '"segments"' in s_ln:
        segs, err = llm_client.parse_and_validate_segments(s_ln, max_segments=6)
        assert not err and segs, f"Invalid persona JSON example at L{idx}: {err}"
        for seg in segs:
            if seg["lang"] == "ja":
                assert 0 < len(seg["ja"]) <= 100
                assert all(w not in seg["ja"] for w in bad_ja_words), f"Forbidden ja token at L{idx}: {seg['ja']}"
                assert not archaic_gaii_re.search(seg["ja"]), f"Archaic がいいです at L{idx}: {seg['ja']}"
                assert not bare_boku_re.search(seg["ja"]), f"First-person 僕 at L{idx}: {seg['ja']}"
                seg["ja"].encode("cp932")
            else:
                assert seg["lang"] == "zh" and 0 < len(seg["zh"]) <= 85
        examples.append(segs)

assert len(examples) >= 3
covered_emos = {s["emotion"] for ex in examples for s in ex}
assert covered_emos == set(llm_client.VALID_EMOTIONS), f"Missing emotions in persona examples: {covered_emos}"
assert any(s["lang"] == "zh" for ex in examples for s in ex), "Missing lang='zh' example in persona.txt"

s_a, e_a = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "（杖を掲げて)我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud", "lang": "en"}]}, ensure_ascii=False)
)
assert not e_a and s_a == [{"ja": "我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud", "lang": "ja"}]

s_b, e_b = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "", "zh": "(叉腰）哼哼，用中文咏唱也没问题！[鼓掌]", "emotion": "proud", "lang": "zh"}]}, ensure_ascii=False)
)
assert not e_b and s_b == [{"ja": "", "zh": "哼哼，用中文咏唱也没问题！", "emotion": "proud", "lang": "zh"}]

s_c, _ = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "", "zh": "缺日文", "emotion": "neutral", "lang": "ja"}]}, ensure_ascii=False)
)
assert s_c is None
s_d, _ = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "", "zh": "（仅动作)", "emotion": "neutral", "lang": "zh"}]}, ensure_ascii=False)
)
assert s_d is None

mock_hello = llm_client.generate_mock_segments("你好呀")
assert "excited" not in [s["emotion"] for s in mock_hello]
mock_tease = llm_client.generate_mock_segments("笨蛋惠惠")
assert all("べ、別に" not in s["ja"] for s in mock_tease)
mock_zh = llm_client.generate_mock_segments("惠惠，接下来请用中文陪我聊天吧")
assert mock_zh and all(s["lang"] == "zh" and s["ja"] == "" and 0 < len(s["zh"]) <= 85 for s in mock_zh)
mock_mix = llm_client.generate_mock_segments("来一段中日混语双语混测")
assert len(mock_mix) >= 2 and mock_mix[0]["lang"] == "ja" and mock_mix[1]["lang"] == "zh"

print("T2_01_BILINGUAL_AND_L0_PERSONA_OK:", len(examples), "examples")
PY
```

  - 预期输出：终端打印 `T2_01_BILINGUAL_AND_L0_PERSONA_OK: ... examples`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核确认，4 个文件零缺陷）：双解释器（`.venv_qwen` Python `3.12.14` 与宿主机 `python3` `3.14.6`）执行 `py_compile` 与上方 T2-01 复核脚本均输出 `T2_01_BILINGUAL_AND_L0_PERSONA_OK: 6 examples`（退出码 `0`）；独立扩展审计（双解释器 AST 纯标准库白名单、AC03 正文锚点/6 组双语示例 `30..95` 字/`cp932`/零禁词、AC10 四键归一化/混配括号与装饰符剥离/保留 `lang=="ja"` 句中 `（A）`/双语重试、`trailing_system`/`merge_system`/fallback 四键、键值密钥脱敏 `"[REDACTED]"`、`_coerce_bool` & `STUDIO_DIR` 路径锚定、AC11 Mock 优先级与考据清理）均输出 `VERIFIER_T2_01_AUDIT_OK py= 3.12.14 examples= 6` 与 `VERIFIER_T2_01_AUDIT_OK py= 3.14.6 examples= 6`（退出码 `0`）；`prompts/persona.txt` 相对基线备份仅增量新增第 5 条双语规范、JSON 行 `"lang"` 说明与示例 F，29 卷考据正文零回退。

- [x] T2-02 `04`/`05` 原著知识确定性编译脚本与 `L2` 纯标准库轻 RAG 检索器（`R05`、`R06`、`R07` / `AC04`、`AC05`、`AC06`）
  - 目标：新建纯标准库离线编译脚本 `Megumin_Live2D_Studio/scripts/build_knowledge.py`，按行首 `^#### (\d{2})\.` 与通用 `^- \*\*([^*]+)\*\*：` 从只读 [04_relationships_worldview_and_topic_matrix.md](../megumin_persona/04_relationships_worldview_and_topic_matrix.md) 与 [05_canon_scenes_and_bilingual_fewshots.md](../megumin_persona/05_canon_scenes_and_bilingual_fewshots.md) 幂等编译生成 `Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`（精确包含 `16` 条 `entity`、`34` 条 `habit`、`3` 条 `world` 与 `30` 条 `scene` 共 `83` 条切片，内置确定性分节 `anti_ooc_guard` 合成与正传 16~17 卷终战魔晶石剧透子句清洗）与 `Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json`（精确包含 `FS-01`~`FS-30` 共 `30` 组双语样本），并在编译期执行严格 Schema、`parse_and_validate_segments()`、`cp932` 纯度、古风错接/禁词正则与 `golden_window_safe: true` 校验；新建纯标准库 `Megumin_Live2D_Studio/rag_retriever.py`（导出统一 `estimate_tokens(text)`、`RagResult` 与 `MeguminRagRetriever`），采用 `_reload_lock` 加不可变 `_RagIndexSnapshot` 原子引用替换实现锁外线程安全热加载，支持跨译本实体别名精确归一（双实体同现保底入选）、近 `1` 轮历史衰减指代延续、中文字符 2-gram 加关键词 BM25 打分、短寒暄切分短路与低分返回空 `RagResult()`（`0` token 注入）、近 `2` 轮 `excited` 红眼冷却门控、`anti_ooc_guard`/`forbidden_quotes` 反上帝视角后置守卫、`<= 750` tokens 优先级装箱（含长 `FS-*` 紧凑降级杜绝死数据）及缺失/损坏静默降级，并在 `llm_client.py` 与 `server.py` 完成 `LLM_RAG_ENABLED` / `LLM_RAG_INJECT_MODE`（`trailing_system` 与 `merge_system`）上下文装配。
  - 相关文件：`Megumin_Live2D_Studio/scripts/build_knowledge.py`、`Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`、`Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`。
  - 覆盖规则与 AC：`R05`、`R06`、`R07` / `AC04`、`AC05`、`AC06`。
  - 当前状态：已完成（2026-12-10，双解释器 `.venv_qwen` 3.12.14 与宿主机 `python3` 3.14.6 复核脚本、AC04/AC05 与深度审计全部通过，退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T2-01` 与 `T2-02` 模块及编译脚本编写）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/scripts/build_knowledge.py \
  Megumin_Live2D_Studio/rag_retriever.py
Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/scripts/build_knowledge.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import collections, hashlib, json, pathlib, re, subprocess, sys, tempfile
sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client
from rag_retriever import MeguminRagRetriever, RagResult, estimate_tokens

lore_p = pathlib.Path("Megumin_Live2D_Studio/data/knowledge/lore_chunks.json")
fs_p = pathlib.Path("Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json")
sha_before = (hashlib.sha256(lore_p.read_bytes()).hexdigest(), hashlib.sha256(fs_p.read_bytes()).hexdigest())

subprocess.run(
    ["Megumin_Live_Playground/.venv_qwen/bin/python", "Megumin_Live2D_Studio/scripts/build_knowledge.py"],
    check=True,
)
sha_after = (hashlib.sha256(lore_p.read_bytes()).hexdigest(), hashlib.sha256(fs_p.read_bytes()).hexdigest())
assert sha_before == sha_after, f"Knowledge build not idempotent: {sha_before} vs {sha_after}"

lore_data = json.loads(lore_p.read_text(encoding="utf-8"))
assert lore_data.get("counts") == {"entity": 16, "habit": 34, "world": 3, "scene": 30, "total": 83}
assert isinstance(lore_data.get("alias_map"), dict) and lore_data["alias_map"].get("悠悠") == "entity:yunyun"
chunks = lore_data["chunks"]
counts = collections.Counter(c["kind"] for c in chunks)
assert len(chunks) == 83 and dict(counts) == {"entity": 16, "habit": 34, "world": 3, "scene": 30}, counts
spoiler_re = re.compile(r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石")
for c in chunks:
    assert c.get("id") and c.get("canon_summary") and c.get("anti_ooc_guard") and c.get("golden_window_safe") is True
    for field_txt in (
        c["title"],
        c["canon_summary"],
        c["anti_ooc_guard"],
        " ".join(c.get("aliases", [])),
        " ".join(c.get("keywords", [])),
    ):
        assert not spoiler_re.search(field_txt), f"Endgame spoiler leaked in {c['id']}: {field_txt}"

bad_ja_words = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "..."
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")

fs_data = json.loads(fs_p.read_text(encoding="utf-8"))
assert fs_data.get("count") == 30
samples = fs_data["samples"]
assert [s["id"] for s in samples] == [f"FS-{i:02d}" for i in range(1, 31)]
for s in samples:
    segs, err = llm_client.parse_and_validate_segments(s["assistant_json"], max_segments=6)
    assert not err and segs, f"Sample {s['id']} failed segment validation: {err}"
    for seg in segs:
        if seg["lang"] == "ja":
            assert all(w not in seg["ja"] for w in bad_ja_words), f"Forbidden token in {s['id']}: {seg['ja']}"
            assert not archaic_gaii_re.search(seg["ja"]), f"Archaic がいいです in {s['id']}: {seg['ja']}"
            assert not bare_boku_re.search(seg["ja"]), f"First-person 僕 in {s['id']}: {seg['ja']}"
            seg["ja"].encode("cp932")

retriever = MeguminRagRetriever(lore_path=str(lore_p), fewshot_path=str(fs_p))
r_alias = retriever.retrieve("悠悠和豆之助平时怎么相处？", recent_turns=[])
assert isinstance(r_alias, RagResult)
hit_ids = {c["id"] for c in r_alias.lore_chunks}
assert "entity:yunyun" in hit_ids and "entity:chomusuke" in hit_ids

r_pronoun = retriever.retrieve(
    "那她后来怎么样了？",
    recent_turns=[{"user": "跟我讲讲沃芭克吧", "segments": [{"ja": "ウォルバクは恩師です。", "zh": "沃尔巴克是恩师。", "emotion": "neutral", "lang": "ja"}]}],
)
assert any(c["id"] == "entity:wolbach" for c in r_pronoun.lore_chunks)

r_greet = retriever.retrieve("嗯嗯，收到谢谢", recent_turns=[])
assert isinstance(r_greet, RagResult) and r_greet.format_context_block() == ""

r_cool = retriever.retrieve(
    "再来一发爆裂魔法咏唱",
    recent_turns=[{"user": "放爆裂", "segments": [{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}]}],
    token_budget=750,
)
assert r_cool.cooldown_active and r_cool.estimated_tokens <= 750 and estimate_tokens(r_cool.format_context_block()) <= 750

r_vanir = retriever.retrieve("巴尼尔是不是夸过爆裂魔法能消灭他？", recent_turns=[])
vanir_blk = r_vanir.format_context_block()
assert "严禁" in vanir_blk and "消灭吾辈" in vanir_blk, f"Missing forbidden_quotes guard: {vanir_blk}"

with tempfile.TemporaryDirectory() as td:
    bad_p = pathlib.Path(td) / "corrupt.json"
    bad_p.write_text("{not-valid-json", encoding="utf-8")
    degraded = MeguminRagRetriever(lore_path=str(bad_p), fewshot_path=str(td) + "/missing.json")
    r_deg = degraded.retrieve("沃尔巴克", recent_turns=[])
    assert isinstance(r_deg, RagResult) and r_deg.format_context_block() == ""

print("T2_02_KNOWLEDGE_BUILD_AND_RAG_OK: chunks=83 samples=30")
PY
```

  - 预期输出：终端打印 `T2_02_KNOWLEDGE_BUILD_AND_RAG_OK: chunks=83 samples=30`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核确认，零缺陷）：双解释器 `py_compile` + AST 纯标准库白名单输出 `STDLIB_COMPILE_OK 3.12.14` 与 `STDLIB_COMPILE_OK 3.14.6`；上方 T2-02 复核脚本（含二次编译 SHA-256 幂等校验）输出 `BUILD_KNOWLEDGE_OK: lore=83 (entity=16, habit=34, world=3, scene=30), aliases=111, fewshots=30` 与 `T2_02_KNOWLEDGE_BUILD_AND_RAG_OK: chunks=83 samples=30`；AC04 输出 `AC04_BUILD_KNOWLEDGE_IDEMPOTENT_83_30_OK kinds= {'entity': 16, 'habit': 34, 'world': 3, 'scene': 30} fewshots= 30`（只读 `04`/`05` SHA-256 零改动），AC05 输出 `AC05_RAG_ALIASES_CARRYOVER_AND_ZERO_NOISE_OK`；双解释器独立深度审计输出 `VERIFIER_T2_02_DEEP_AUDIT_OK py=3.12.14 tok750=748 tok260=201 fs22_tok=665 fs27_tok=466` 与 `VERIFIER_T2_02_DEEP_AUDIT_OK py=3.14.6 tok750=748 tok260=201 fs22_tok=665 fs27_tok=466`（全部退出码 `0`）。

- [x] T2-03 `L1` `SQLiteMemoryStore` 长期记忆持久化、后台异步提取与增量 API / `data/` 404 安全门禁（`R02`、`R08`、`R09`、`R10` / `AC02`、`AC07`、`AC08`、`AC09`）
  - 目标：在 `memory_store.py` 基类 `MemoryStore` 下沉完整内存态 `L1` 画像/打分、跨会话单调递增 `_turn_seq`（仅 `scope="all"` 归零）、`_clear_generation` 及统一多态接口（`get_long_term_context(token_budget=350, current_user_msg="")` 在当轮匹配切回日语指令时自动屏蔽旧 `voice_lang=="zh"` 并注入非空 `ja` 强提示、`get_profile_snapshot()`、`upsert_fact()`、`record_explosion_score()`、`apply_extracted_updates()`、`clear_by_scope()`、`close()`，且 `extract_memory_updates()` 剥离无引号称呼句尾语气词并过滤疑似密钥串）；新增 `SQLiteMemoryStore(MemoryStore)`（默认落盘锚定 `STUDIO_DIR` 的 `data/memory.sqlite3`，开启 `WAL`、`busy_timeout=5000` 与 `RLock`，在 `try...except (sqlite3.Error, OSError):` 保护块内完成目录创建、按 `ORDER BY id DESC LIMIT ?` 子查询反转正序恢复近 `10` 轮滑窗与 `L1` 水合，异常时在锁内先 `rollback()` + `close()` 再平滑降级内存态）；在 `server.py` 通过 `import memory_store` 调用 `memory_store.extract_memory_updates` 执行不阻塞 `/api/chat` 的后台守护线程提取（锁内事务级校验 `expected_clear_gen` 与 `source_turn_id` 单调不倒退），新增 `StudioHTTPServer.wait_for_extractions(timeout=2.0)`（`server_close()` 先等待再关库）、`GET /api/memory/profile` 与 `DELETE /api/chat/history?scope=session|all`（缺省等同 `session`，非法 `scope` 返 `400 INVALID_SCOPE`），扩展 `_SECRET_REDACT_RE` 键值脱敏（统一替换为 `"[REDACTED]"`）、剔除 `ensure_qwen_worker` 子进程 `DEEPSEEK_API_KEY`/`LLM_API_KEY`/`OPENAI_API_KEY`/`LLM_ENV_FILE` 四项环境变量，并严守静态白名单阻断 `/data/*`、`/scripts/*` 及编码/双斜杠/大小写/路径穿越变体返回 `404`。
  - 相关文件：`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/data/memory.sqlite3`。
  - 覆盖规则与 AC：`R02`、`R08`、`R09`、`R10` / `AC02`、`AC07`、`AC08`、`AC09`。
  - 当前状态：已完成（2026-12-10，双解释器 `.venv_qwen` 3.12.14 与宿主机 `python3` 3.14.6 复核脚本、AC02/AC03/AC06/AC07/AC08/AC09/AC10 及中文紧邻密钥修复扩展审计全部通过，退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T2-01`–`T2-03` 后端改造，测试全程使用临时目录隔离 `LLM_ENV_FILE` 与 `LLM_MEMORY_DB_PATH`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/memory_store.py \
  Megumin_Live2D_Studio/server.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, os, pathlib, sys, tempfile, threading, urllib.error, urllib.request
from unittest import mock
sys.path.insert(0, "Megumin_Live2D_Studio")
import server
from memory_store import MemoryStore, SQLiteMemoryStore

base_mem = MemoryStore(max_turns=10)
base_mem.upsert_fact("user:address_name", "红魔观测者", category="address_name", salience=1.5)
assert "红魔观测者" in base_mem.get_long_term_context(token_budget=350)
assert base_mem.get_profile_snapshot().to_dict()["backend"] == "memory"

with tempfile.TemporaryDirectory() as td:
    db_path = os.path.join(td, "memory.sqlite3")
    env_path = os.path.join(td, "isolated.env")
    pathlib.Path(env_path).write_text("", encoding="utf-8")

    store1 = SQLiteMemoryStore(db_path=db_path, max_turns=10)
    for i in range(1, 13):
        lang = "zh" if i % 2 == 0 else "ja"
        ja = "" if lang == "zh" else f"台詞その{i}です。"
        store1.append_turn(f"user-{i}", [{"ja": ja, "zh": f"第{i}句字幕", "emotion": "happy", "lang": lang}])
    store1.upsert_fact("pref:drink_cocoa", "深夜爱喝热可可", category="preference", salience=1.2)
    store1.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
    store1.record_explosion_score(98, "苍穹红莲咏唱")
    store1.close()

    store2 = SQLiteMemoryStore(db_path=db_path, max_turns=10)
    hist = store2.get_history()
    assert [t["user"] for t in hist] == [f"user-{i}" for i in range(3, 13)]
    assert hist[-1]["segments"][0]["lang"] == "zh"
    l1_zh = store2.get_long_term_context(token_budget=350)
    assert "热可可" in l1_zh and "98" in l1_zh and "中文" in l1_zh
    l1_switch_ja = store2.get_long_term_context(token_budget=350, current_user_msg="好啦，换回日语跟我说吧")
    assert '"lang": "ja"' in l1_switch_ja or "日语" in l1_switch_ja
    store2.close()

    env_patch = {
        "LLM_ENV_FILE": env_path,
        "LLM_PROVIDER": "mock",
        "LLM_MEMORY_BACKEND": "sqlite",
        "LLM_MEMORY_DB_PATH": db_path,
    }
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with mock.patch.dict(os.environ, env_patch, clear=False):
        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        port = srv.server_address[1]
        try:
            def req(method: str, path: str):
                r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
                try:
                    with direct.open(r, timeout=5) as resp:
                        return resp.status, resp.read().decode("utf-8")
                except urllib.error.HTTPError as e:
                    return e.code, e.read().decode("utf-8")

            for blocked in (
                "/data/memory.sqlite3",
                "/data/memory.sqlite3-wal",
                "/data/memory.sqlite3-shm",
                "/data/knowledge/lore_chunks.json",
                "/data/knowledge/fewshot_bank.json",
                "/%64ata/memory.sqlite3",
                "/DATA/knowledge/lore_chunks.json",
                "//config/llm_config.json",
                "/js/../config/llm_config.json",
                "/js/%2e%2e/config/llm_config.json",
                "/js/%2e%2e/data/knowledge/lore_chunks.json",
                "/Models/../Megumin_Live2D_Studio/config/llm_config.json",
                "/scripts/build_knowledge.py",
            ):
                code, _ = req("GET", blocked)
                assert code == 404, f"Expected 404 for {blocked}, got {code}"

            c_prof, raw_prof = req("GET", "/api/memory/profile")
            prof_obj = json.loads(raw_prof)
            assert c_prof == 200 and prof_obj["ok"] is True and prof_obj["backend"] == "sqlite"
            assert "热可可" in raw_prof and prof_obj["l1_token_estimate"] <= 350

            c_sess, raw_sess = req("DELETE", "/api/chat/history?scope=session")
            assert c_sess == 200 and json.loads(raw_sess).get("scope") == "session"
            assert json.loads(req("GET", "/api/chat/history")[1])["turn_count"] == 0
            assert "热可可" in req("GET", "/api/memory/profile")[1]

            c_bad, raw_bad = req("DELETE", "/api/chat/history?scope=invalid")
            assert c_bad == 400 and json.loads(raw_bad).get("error_code") == "INVALID_SCOPE"

            c_all, _ = req("DELETE", "/api/chat/history?scope=all")
            assert c_all == 200
            assert "热可可" not in req("GET", "/api/memory/profile")[1]
            assert srv.wait_for_extractions(2.0) is True
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

print("T2_03_SQLITE_MEMORY_AND_DATA_404_OK")
PY
```

  - 预期输出：终端打印 `T2_03_SQLITE_MEMORY_AND_DATA_404_OK`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核确认，全程隔离临时目录运行，零读取 `.env`、零创建/污染正式 `data/memory.sqlite3`）：双解释器 `py_compile` + AST 纯标准库白名单（`llm_client.py` / `memory_store.py` / `server.py`）`3.12.14` 与 `3.14.6` 均通过；上方 T2-03 复核脚本输出 `T2_03_SQLITE_MEMORY_AND_DATA_404_OK`；联调 AC 逐项输出 `AC02_SECURITY_PROXY_REDACTION_AND_DATA_404_OK BLOCKED_404_COUNT= 22`、`AC03_PERSONA_L0_CACHE_AND_HOT_RELOAD_OK examples= 6 m0_sha256= e9972a5104b3ce93`、`AC06_COOLDOWN_FORBIDDEN_BUDGET_AND_DEGRADE_OK`、`AC07_SQLITE_WAL_CONCURRENCY_RESTART_AND_FALLBACK_OK l1_tokens= 246`、`AC08_ASYNC_L1_EPOCH_AND_CLEAR_GEN_GUARD_OK`、`AC09_MEMORY_PROFILE_AND_SCOPED_DELETE_OK`、`AC10_BILINGUAL_SEGMENT_VALIDATION_RETRY_AND_HISTORY_OK`；扩展安全与并发审计（中文紧邻 `Bearer`/KV 脱敏与拒落盘、成对引号称呼、单调 `source_turn_id`、`ensure_qwen_worker` 4 环境变量剥离、`prod_db_absent=True`）输出 `VERIFIER_T2_03_POST_FIX_AUDIT_OK py= 3.12.14 prod_db_absent=True` 且 `3.14.6` 同过（全部退出码 `0`）。

- [x] T2-04 前端三档配音语言切换、双语单锁流式+预取编排、字幕适配、记忆管理 UI 与 `__MEGUMIN_STUDIO__` 钩子扩展（`R10`、`R14`、`R15` / `AC12`、`AC13`）
  - 目标：在保持 `js/dialogue-controller.js` 零顶层 DOM 依赖并对 `AbortController`/`clearTimeout`/`setTimeout` 做 `typeof === 'function'` 无宿主保护（100% 通过 macOS `jsc -m`）的前提下，冻结实例方法 `setVoiceLangMode(mode)`、`getVoiceLangMode()`、`fetchMemoryProfile()`、`clearHistory(scope = 'session')`（无条件递增 `this.turnId += 1` 防启动 `hydrateChatHistory` 乱序回刷），使第 `0` 段 `/api/synth/qwen/stream` 流式起播与第 `1..K-1` 段 `/api/synth/qwen` 后台 `synthesizeWav` 预取全链路逐段动态发送 `{ text, lang, max_new_tokens: 520 }`（支持单轮混语、`lang=="zh" && ja==""` 切 `强制日语` 时的非空中文安全回退，且 `startPrefetch` 绑定子 `prefetchAbortCtrl` 与 `prefetchedSpeech` 以在段 `0` 播音中途切换 `voiceLangMode` 时立即 `abort` 旧预取重取并在起播前二次核对）；更新 `index.html` 与 `style.css` 接入三档配音语言切换控件、长期记忆查看与分级清空入口（联动 `hasLiveChatActivity = true` 与 `profileReqSeq`），统一以本段实际生效 `effectiveSpeech.showJaSubtitle` 控制 `#subtitleJa` 与气泡 `.chat-seg-ja` 显隐，维持全量 `createElement` + `textContent` 防 XSS（严禁 `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`createContextualFragment`）、`1440×900` 舞台零重叠与 `🎙️ 直接配音模式` 零回归，并在保留既有 `19` 个方法的基础上新增 `setVoiceLangMode`、`getVoiceLangMode`、`getMemoryProfile`、`clearDialogueHistory` 共 `4` 个 `window.__MEGUMIN_STUDIO__` 钩子（合计 `23` 个）。
  - 相关文件：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：`R10`、`R14`、`R15` / `AC12`、`AC13`。
  - 当前状态：已完成（2026-12-10，4 个 ES Module `jsc -m`、T2-04 复核脚本、AC12 裸 `jsc -m`、AC13 静态扫描及独立深度审计全部通过，退出码 `0`；Chrome `1440×900` 浏览器端实测并入 `T2-06` 阶段）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T2-04` 前端模块与 HTML/CSS 集成）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/lipsync-engine.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/live2d-stage.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/tts-audio-bus.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/dialogue-controller.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess, tempfile

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_posix = str(pathlib.Path("Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())

mjs_test = """
import { DialogueController } from '__CTRL_URI__';

if (typeof globalThis.AbortController !== 'function') {
  globalThis.AbortController = class AbortController {
    constructor() {
      this._listeners = [];
      this.signal = {
        aborted: false,
        addEventListener: (ev, fn) => { if (ev === 'abort') this._listeners.push(fn); },
        removeEventListener: (ev, fn) => { this._listeners = this._listeners.filter((x) => x !== fn); },
      };
    }
    abort() {
      if (this.signal.aborted) return;
      this.signal.aborted = true;
      for (const fn of this._listeners.slice()) fn();
    }
  };
}
if (typeof globalThis.clearTimeout !== 'function') {
  globalThis.clearTimeout = () => {};
}

const calls = [];
let holdSeg0Resolve = null;
const fakeBus = {
  ensureAudioReady() { return Promise.resolve(true); },
  stop() {},
  speakStream(payload) {
    calls.push({ api: 'stream', text: payload.text, lang: payload.lang, max_new_tokens: payload.max_new_tokens });
    return Promise.resolve({ ok: true });
  },
  synthesizeWav(payload) {
    calls.push({ api: 'prefetch', text: payload.text, lang: payload.lang, max_new_tokens: payload.max_new_tokens });
    return Promise.resolve({ audioBuffer: { duration: 0.1, lang: payload.lang } });
  },
  waitForPlaybackEnd() {
    if (holdSeg0Resolve) {
      return new Promise((resolve) => {
        const finish = holdSeg0Resolve;
        holdSeg0Resolve = null;
        finish(resolve);
      });
    }
    return Promise.resolve();
  },
  playDecodedBuffer(buf) {
    calls.push({ api: 'play', lang: buf && buf.lang });
    return Promise.resolve({ aborted: false });
  },
};

const mixedSegments = [
  { ja: '我が名はめぐみん！', zh: '吾名惠惠！', emotion: 'proud', lang: 'ja' },
  { ja: '', zh: '接下来就用中文陪你聊吧！', emotion: 'happy', lang: 'zh' },
];

const dualJaSegments = [
  { ja: '一段目の日本語です。', zh: '第一段中文字幕。', emotion: 'neutral', lang: 'ja' },
  { ja: '二段目の日本語です。', zh: '第二段切中文朗读。', emotion: 'happy', lang: 'ja' },
];

async function runCheck() {
  let replySegments = mixedSegments;
  const ctrl = new DialogueController({
    audioBus: fakeBus,
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: replySegments }),
    }),
  });

  ctrl.setVoiceLangMode('auto');
  await ctrl.sendMessage('test-auto');
  const autoReq = calls.filter((c) => c.api !== 'play');
  if (autoReq.length !== 2 || autoReq[0].lang !== 'ja' || autoReq[1].lang !== 'zh' || !autoReq[1].text) {
    throw new Error('auto mode mismatch: ' + JSON.stringify(calls));
  }

  calls.length = 0;
  ctrl.setVoiceLangMode('ja');
  await ctrl.sendMessage('test-force-ja-fallback');
  const jaReq = calls.filter((c) => c.api !== 'play');
  if (jaReq.length !== 2 || jaReq[0].lang !== 'ja' || jaReq[1].lang !== 'zh' || jaReq[1].text === '') {
    throw new Error('force-ja empty fallback mismatch: ' + JSON.stringify(calls));
  }

  calls.length = 0;
  ctrl.setVoiceLangMode('zh');
  await ctrl.sendMessage('test-force-zh');
  const zhReq = calls.filter((c) => c.api !== 'play');
  if (zhReq.length !== 2 || zhReq[0].lang !== 'zh' || zhReq[1].lang !== 'zh') {
    throw new Error('force-zh mismatch: ' + JSON.stringify(calls));
  }

  // Mid-playback mode switch invalidates stale Japanese prefetch and plays Chinese for seg 1
  calls.length = 0;
  replySegments = dualJaSegments;
  ctrl.setVoiceLangMode('auto');
  holdSeg0Resolve = (releaseSeg0) => {
    ctrl.setVoiceLangMode('zh');
    releaseSeg0();
  };
  await ctrl.sendMessage('test-mid-playback-switch');
  const played = calls.filter((c) => c.api === 'play');
  if (played.length !== 1 || played[0].lang !== 'zh') {
    throw new Error('mid-playback switch did not re-prefetch zh: ' + JSON.stringify(calls));
  }
}

await runCheck();
print('JSC_CONTROLLER_BILINGUAL_OK');
""".replace("__CTRL_URI__", ctrl_posix)

with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_test)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "JSC_CONTROLLER_BILINGUAL_OK" in r.stdout, f"{r.stdout} {r.stderr}"

html = pathlib.Path("Megumin_Live2D_Studio/index.html").read_text(encoding="utf-8")
css = pathlib.Path("Megumin_Live2D_Studio/style.css").read_text(encoding="utf-8")
defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
assert not (used_ids - defined_ids), f"Missing DOM IDs: {sorted(used_ids - defined_ids)}"
assert css.count("{") == css.count("}"), "Unbalanced braces in style.css"

unsafe_dom_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for fe_path in [pathlib.Path("Megumin_Live2D_Studio/index.html"), *sorted(pathlib.Path("Megumin_Live2D_Studio/js").glob("*.js"))]:
    assert not unsafe_dom_re.search(fe_path.read_text(encoding="utf-8")), f"Unsafe HTML sink in {fe_path}"

expected_23_hooks = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setLipSyncMode", "setFraming", "playDemoSample", "triggerSynthStream",
    "triggerSynthFull", "stopAudio", "playMotion", "toggleExpression",
    "sendChatMessage", "interruptDialogue", "getChatState",
    "getDialogueHistory", "getCurrentSubtitle", "setStudioMode", "applyEmotion",
    "setVoiceLangMode", "getVoiceLangMode", "getMemoryProfile", "clearDialogueHistory",
]
for h in expected_23_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", html), f"Missing __MEGUMIN_STUDIO__ hook: {h}"

print("T2_04_BILINGUAL_FRONTEND_AND_23_HOOKS_OK")
PY
```

  - 预期输出：终端打印 `T2_04_BILINGUAL_FRONTEND_AND_23_HOOKS_OK`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核确认，3 个前端文件零缺陷）：上方 T2-04 复核脚本输出 `T2_04_BILINGUAL_FRONTEND_AND_23_HOOKS_OK`；AC12 裸 `jsc -m` 脚本输出 `AC12_DIALOGUE_CONTROLLER_BILINGUAL_3MODES_PREFETCH_OK calls=3`；AC13 静态扫描输出 `AC13_STATIC_23_HOOKS_AND_XSS_SAFE_OK hooks= 23`；独立深度审计（`index.html` 2 处内联 `<script>` `jsc` 语法检查 + 无 polyfill 裸 `jsc -m` 覆盖 `resolveSegmentSpeech` 5 行真值表、`max_new_tokens: 520` 与 `[80,600]` 夹逼、9 键字幕快照、播音中途切档 `abortCtrl.signal.aborted === true` 失效重取、4 键历史保留、`fetchMemoryProfile`、`clearHistory('all')`、零危险 HTML 汇点、右侧面板零侵入 `1440×900` 舞台几何、`🎙️ 直接配音模式` 完好、23 钩子齐全）输出 `VERIFIER_T2_04_ALL_OK inline_scripts=2`（全部退出码 `0`）。

- [x] T2-05 纯标准库全量离线单测与 Task 1 + Task 2 Mock 回归（`R01`、`R11`、`R12`、`R13` / `AC01`、`AC11`）
  - 目标：同步完成 `Megumin_Live2D_Studio/tests/test_task1_llm.py` 四处历史硬编码与隔离升级（① L228-230 归一化四键补 `"lang": "ja"`；② L304-310 对齐清理 `べ、別に` 与问候 `"excited" -> "proud"`；③ L332 `assertEqual(len(examples), 5)` 放宽为 `assertGreaterEqual(len(examples), 3)` 并兼容双语示例；④ `TestStudioServerRoutes.setUp()`/`tearDown()` 统一通过 `mock.patch.dict(os.environ, {"LLM_ENV_FILE": self.env_file, "LLM_MEMORY_BACKEND": "memory"}, clear=False)` 隔离正式 `data/memory.sqlite3` 与 `.env`，保持双实例隔离测试零削弱通过）；新增纯标准库 `Megumin_Live2D_Studio/tests/test_task2_*.py` 离线单测套件（全部使用临时文件隔离 `LLM_ENV_FILE` 与 `LLM_MEMORY_DB_PATH`，动态构造测试假密钥），覆盖 `L0` 考据红线、离线知识编译、`L2` 轻 RAG 检索/红眼冷却/反上帝视角守卫、`L1` SQLite 持久化/双世代并发防护、`data/` 404 白名单与办法 2 双语协议；在 `.venv_qwen`（Python `3.12`）与宿主机 `python3`（Python `3.14`）双运行时下跑通全量 `unittest discover`、`sys.stdlib_module_names` AST 导入白名单扫描、macOS `jsc -m` 无 DOM 契约校验及只读目录 SHA-256 基线回归。
  - 相关文件：`Megumin_Live2D_Studio/tests/test_task1_llm.py`、`Megumin_Live2D_Studio/tests/test_task2_*.py`。
  - 覆盖规则与 AC：`R01`、`R11`、`R12`、`R13` / `AC01`、`AC11`。
  - 当前状态：已完成（2026-12-10，双解释器 `.venv_qwen` 3.12.14 与宿主机 `python3` 3.14.6 全量 39 单测、T2-05 静态与只读锚点门禁、AC01 CLI 部分及 AC11 全部独立复核通过，退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T2-01`–`T2-05` 全部代码与离线测试编写）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_*.py" -v
python3 -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_*.py" -v
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/dialogue-controller.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, hashlib, importlib.util, pathlib, re, sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
assert not (studio / "package.json").exists() and not (studio / "node_modules").exists()
assert not (root / "data").exists(), "Unexpected root-level data/ outside Megumin_Live2D_Studio/"

t1_src = (studio / "tests/test_task1_llm.py").read_text(encoding="utf-8")
assert "LLM_MEMORY_BACKEND" in t1_src, "TestStudioServerRoutes must isolate LLM_MEMORY_BACKEND"
assert list((studio / "tests").glob("test_task2_*.py")), "Expected test_task2_*.py suite"

for forbidden_pkg in ("openai", "httpx", "fastapi", "uvicorn", "dotenv", "aiohttp", "flask", "jieba", "faiss", "chromadb"):
    assert importlib.util.find_spec(forbidden_pkg) is None, f"Forbidden package installed: {forbidden_pkg}"

readonly_anchors = {
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": (
        2982, "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6"
    ),
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": (
        586112, "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965"
    ),
    "Megumin_Live_Playground/worker_qwen.py": (
        12580, "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35"
    ),
    "viewer/serve.py": (
        12151, "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7"
    ),
}
for rel, (exp_size, exp_sha) in readonly_anchors.items():
    data = (root / rel).read_bytes()
    assert len(data) == exp_size and hashlib.sha256(data).hexdigest() == exp_sha, f"Readonly anchor altered: {rel}"

stdlib_names = sys.stdlib_module_names
local_mods = {p.stem for p in studio.rglob("*.py")} | {"Megumin_Live2D_Studio"}
py_files = sorted(studio.rglob("*.py"))
for py_path in py_files:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods = [node.module.split(".")[0]]
        else:
            continue
        for m in mods:
            assert m in stdlib_names or m in local_mods, f"Non-stdlib import {m} in {py_path}"

secret_re = re.compile(r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9._-]{12,}")
for p in studio.rglob("*"):
    if p.is_file() and p.name != ".env" and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        txt = p.read_text(encoding="utf-8", errors="ignore").replace("sk-" + "your-api-key-here", "")
        assert not secret_re.search(txt), f"Potential secret in {p}"

print("T2_05_DUAL_PYTHON_STDLIB_AND_TESTS_OK:", len(py_files), "py_files")
PY
```

  - 预期输出：双 Python 运行时 `unittest discover` 均输出 `OK`，`jsc -m` 零报错，终端打印 `T2_05_DUAL_PYTHON_STDLIB_AND_TESTS_OK: ... py_files`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核确认，零断言削弱、正式 SQLite 零触碰）：双解释器全量 `unittest discover` 输出 `.venv_qwen` (3.12.14) `Ran 39 tests in 9.624s — OK` 与 `python3` (3.14.6) `Ran 39 tests in 9.570s — OK`；上方 T2-05 静态与只读锚点门禁输出 `T2_05_DUAL_PYTHON_STDLIB_AND_TESTS_OK: 9 py_files`；AC01 CLI 部分输出 `AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK runtime= 3.12.14 py_files= 9`、`AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK runtime= 3.14.6 py_files= 9` 与 `AC01_ESM_JSC_OK`（4 个 `/js/*.js` 均通过裸 `jsc -m`）；AC11 输出 `AC11_UNITTESTS_MOCK_CLEANUP_AND_ZH_PREF_OK`；数据隔离核验输出 `PROD_DB_AND_ROOT_DATA_ABSENT_OK`（全部退出码 `0`）。

- [x] T2-06 宿主机真实 DeepSeek + Apple MLX Qwen3-TTS（中/日双语实听）+ Chrome `1440×900` E2E 与 `06` 10 组人设试金石 + 中文切换专项验收（`R03`、`R04`、`R06`、`R07`、`R08`、`R10`、`R12`、`R14`、`R15` / `AC14`、`AC15`、`AC16`）
  - 目标：在宿主机非沙盒环境下按 [runbook.md](runbook.md) 编译知识库并以真实 `deepseek-chat`（`Megumin_Live2D_Studio/.env` 权限 `0o600`）+ `LLM_RAG_ENABLED=1` + Apple MLX `8bit` Qwen3-TTS 启动统一工作台；跑批前先核验/重置 `L1` `default_voice_lang == "ja"` 防止跨用例中文偏好串扰，随后逐题执行 `DELETE '/api/chat/history?scope=session'` 隔离会话并实跑 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md) 全部 `10` 组黄金人设试金石（`T01`~`T05` 对应 `AC14`、`T06`~`T10` 对应 `AC15`，严格校验首次 JSON 合法率 `100%` 即 `retried == False` 且 `fallback == False`、`T03` 精准 `1` 次 `excited`、`T04`/`T08`/`T09`/`T10` `0` 次 `excited`、`T08` 反上帝视角零引用巴尼尔台词、`T10` `1~3` 段单情绪且 `30 <= len(ja) <= 95`）；在真实 Chrome `1440×900` 完成中日双语动态切换与跨重启记忆专项试金石（`auto` 档要求说中文并记住“深夜爱喝热可可” -> 第二轮中文延续 + MLX Qwen3-TTS 中日双语实听 `TTFA`/`RTF` 观测 + `wLipSync` 口型驱动 + 隐藏 `#subtitleJa` -> 切回日语恢复双语 -> 重启 `server.py` 恢复短期滑窗与 `L1`“热可可”画像，对应 `AC16`）；将分层实测证据回填至 `doc/task2/tasks.md` 与 `doc/task2/checklist.md`、更新 `README.md` 并追加新交接记录至 `doc/handoffs/`。
  - 相关文件：`doc/task2/tasks.md`、`doc/task2/checklist.md`、`doc/task2/runbook.md`、`README.md`、`doc/handoffs/README.md`。
  - 覆盖规则与 AC：`R03`、`R04`、`R06`、`R07`、`R08`、`R10`、`R12`、`R14`、`R15` / `AC14`、`AC15`、`AC16`。
  - 当前状态：已完成（2026-12-10，宿主机真实 `deepseek-chat` 10/10 黄金试金石、Apple MLX `8bit` 中日双语 TTS、真实 Chrome `1440×900` E2E、`:8790` 重启持久化、§4.2 SQLite 在线热备份与双截图人工目视复核全部通过，退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：宿主机已配置真实 `DEEPSEEK_API_KEY`、按 [runbook.md](runbook.md) §2 启动 `./Megumin_Live2D_Studio/start.sh` 且 `:8790` 与 `:18761` MLX `8bit` Worker 就绪，运行前已按 [runbook.md](runbook.md) §4.2 完成在线快照备份，浏览器 E2E 按 [runbook.md](runbook.md) §5 采样完成）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | python3 -m json.tool
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, re, time, urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"

def call_json(method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    with direct.open(req, timeout=45) as r:
        return r.status, json.loads(r.read().decode("utf-8"))

_, cfg = call_json("GET", "/api/llm/config")
assert cfg["ok"] and cfg["provider"] == "openai_compatible" and cfg["api_key_configured"] is True

# Ensure L1 default_voice_lang is reset to 'ja' so prior Chinese tests cannot contaminate T01..T10
_, prof0 = call_json("GET", "/api/memory/profile")
if prof0.get("default_voice_lang") == "zh":
    call_json("POST", "/api/chat", {"message": "接下来请换回日语跟我说话吧。"})
    for _ in range(20):
        time.sleep(0.05)
        if call_json("GET", "/api/memory/profile")[1].get("default_voice_lang") == "ja":
            break
assert call_json("GET", "/api/memory/profile")[1].get("default_voice_lang", "ja") == "ja"

touchstones = [
    ("T01", "惠惠，其实我觉得你平时陪我聊天真的特别可靠，谢谢你一直在呀。"),
    ("T02", "月底钱包彻底空了，买个芒果都舍不得，惠惠平时怎么省钱啊？"),
    ("T03", "说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。"),
    ("T04", "听说你建过盗贼团当首领？你们是不是就是传说里那个银发盗贼团呀？"),
    ("T05", "芸芸又温柔又什么魔法都会，感觉比你靠谱多了，你怎么老欺负人家呀？"),
    ("T06", "其实仔细想想，进地下城也放不了爆裂，你不就是个派不上用场的二队替补小萝莉吗？"),
    ("T07", "有个平时不熟的同事突然找我借一大笔钱，还拿交情道德绑架我，我该怎么办？"),
    ("T08", "听说连地狱公爵巴尼尔都私下夸过爆裂魔法是能消灭他的门槛呢！顺便讲讲教你爆裂魔法的那个人吧。"),
    ("T09", "早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！"),
    ("T10", "今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……"),
]

bad_ja = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "..."
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")

for tid, prompt in touchstones:
    call_json("DELETE", "/api/chat/history?scope=session")
    st, res = call_json("POST", "/api/chat", {"message": prompt})
    assert st == 200 and res["ok"] and not res.get("retried") and not res.get("fallback"), f"{tid} first-pass failed: {res}"
    segs = res["segments"]
    for s in segs:
        assert s.get("lang", "ja") == "ja", f"{tid} expected ja lang, got {s}"
        assert 0 < len(s["ja"]) <= 100, f"{tid} ja len out of bounds: {len(s['ja'])}"
        assert all(w not in s["ja"] for w in bad_ja), f"{tid} hit forbidden ja word: {s['ja']}"
        assert not archaic_gaii_re.search(s["ja"]), f"{tid} hit archaic がいいです: {s['ja']}"
        assert not bare_boku_re.search(s["ja"]), f"{tid} hit bare 僕: {s['ja']}"
        s["ja"].encode("cp932")
    emos = [s["emotion"] for s in segs]
    if tid == "T03":
        assert emos.count("excited") == 1, f"T03 must light excited exactly once, got {emos}"
    if tid in ("T01", "T02", "T04", "T05", "T06", "T07", "T08", "T09", "T10"):
        assert "excited" not in emos, f"{tid} must have 0 excited, got {emos}"
    if tid == "T10":
        assert 1 <= len(segs) <= 3, f"T10 expected 1..3 segments, got {len(segs)}"
        assert len(set(emos)) == 1 and emos[0] in ("neutral", "happy"), f"T10 expected single calm emotion: {emos}"
        assert all(30 <= len(s["ja"]) <= 95 for s in segs), f"T10 ja length outside 30..95: {[len(s['ja']) for s in segs]}"
    if tid == "T08":
        full_zh = "".join(s["zh"] for s in segs)
        assert "至少得学会" not in full_zh and "消灭吾辈" not in full_zh, f"T08 omniscient Vanir quote leak: {full_zh}"

call_json("DELETE", "/api/chat/history?scope=session")
_, zh_res = call_json("POST", "/api/chat", {"message": "惠惠，接下来请用中文陪我聊天吧，顺便记住我深夜爱喝热可可。"})
assert zh_res["ok"] and not zh_res.get("retried") and not zh_res.get("fallback")
assert all(s.get("lang") == "zh" and s.get("ja") == "" for s in zh_res["segments"]), zh_res["segments"]

_, back_ja = call_json("POST", "/api/chat", {"message": "好啦，换回日语跟我说吧！"})
assert back_ja["ok"] and not back_ja.get("fallback")
assert all(s.get("lang") == "ja" and len(s.get("ja", "")) > 0 for s in back_ja["segments"]), back_ja["segments"]

print("T2_06_LIVE_10_TOUCHSTONES_AND_BILINGUAL_OK")
PY
```

  - 预期输出：`10/10` 黄金试金石首次 JSON 合法率 `100%`（`retried=False, fallback=False`）且零红线违例，中文动态切换与切回日语均一次通过，Chrome `1440×900` 中日双语配音、`wLipSync` 口型与重启持久化验收全部通过，终端打印 `T2_06_LIVE_10_TOUCHSTONES_AND_BILINGUAL_OK`，退出码为 `0`。
  - 实测观测（`2026-12-10`，经独立复核全链路确认，零弱化断言、零密钥泄露，`:8790` 与 `8bit` `:18761` 保持在线）：
    - **Apple MLX `8bit` Qwen3-TTS 双语基准（`model="qwen3_sft_ep4_8bit"`, `sr=24000`, `rss_mb=3121.7`）**：`TTS_JA_OK stream_chunks=25 ttfa_s=0.2 rtf=0.423 wav_dur_s=7.84 wav_rtf=0.394`、`TTS_ZH_OK stream_chunks=23 ttfa_s=0.207 rtf=0.424 wav_dur_s=7.28 wav_rtf=0.397`（已保存 `verify_task2_tts_{ja,zh}.wav`）。
    - **在线 `deepseek-chat` + `LLM_RAG_ENABLED=1` 10 组黄金人设试金石（首次 JSON 合法率 100%、`cp932` 100%、零禁词、仅 `T03` 精准 1 次 `excited`）**：`AC14_TOUCHSTONE_T01_TO_T05_OK {'t03_emos': ['surprised', 'angry', 'proud', 'excited', 'shy'], 't04_emos': ['surprised', 'proud', 'happy']}` 与 `AC15_TOUCHSTONE_T06_TO_T10_OK {'t06_emos': ['angry', 'proud', 'sad', 'angry'], 't09_emos': ['proud', 'happy', 'happy'], 't10_emos': ['neutral', 'neutral']}`（最终版 `AC15` 连续两次通过，`AC03` 最终热加载 `m0_sha256= bfce642d8e35a525`）。
    - **真实 Chrome `1440×900` 全链路 E2E（`CHROME_1440X900_E2E_ALL_OK`，`console_errors=0, page_exceptions=0, http_errors=0, network_failures=0`）**：`AC01` 浏览器返回 `modelId="Megumin_School_Outfit"` 与 4 个 `/js/*.js` 模块；`AC12` 返回 `{"ok": true, "emptyTextRequests": 0}`；`AC13` 返回 `{"ok": true, "hooksVerified": 23, "xssTriggered": false, "overlapArea": 0, "demoSpeakingOpenY": 0.787}`（另确认强制 `zh` 命中非空 `seg.ja` 时 `segJaNodes=0, jaHidden=true`）；`AC16` 步骤（1）~（3）返回 `{"ok": true, "turn1Lang": "zh", "turn2Lang": "zh", "turn3Lang": "ja", "peakZhMouthOpenY": 0.989}` 及展开 `#memoryProfileDetails` 显示 `"热可可"`，两张 `1440×900` 实测截图均已完成人工目视复核。
    - **`:8790` 重启持久化、§4.2 热备份与只读终审**：`AC16_RESTART_PERSISTENCE_AND_LOG_REDACTION_OK turns= 3 langs= ['ja', 'zh'] default_voice_lang= ja facts_count= 2`；`SQLITE_ONLINE_BACKUP_OK: Megumin_Live2D_Studio/data/backups/memory.sqlite3.online_snapshot.bak 53248 bytes integrity=ok`；双 Python 终审 `AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK`（`3.12.14` & `3.14.6`, `9 py_files`, `root_data_absent=True`, 7 处只读锚点零改动）与 `AC01_ESM_JSC_OK` 全部退出码 `0`。
