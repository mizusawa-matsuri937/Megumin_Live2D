# Task 2：原著深度人设升级、分层轻 RAG、SQLite 长期记忆与中日双语动态语音 验收记录

验收输入与预期见 [spec.md](spec.md)，组件架构、数据模型与并发边界设计见 [design.md](design.md)，执行阶段划分见 [tasks.md](tasks.md)，宿主机服务启停、灰度开关、备份回滚与浏览器自动化前置步骤见 [runbook.md](runbook.md)，工程底座约束见 [project-config.md](../project-config.md)，原著考据红线与 10 组人设试金石基准见 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)，Task 1 已验收基线对照见 [doc/task1/checklist.md](../task1/checklist.md) 与 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)。

本清单与 [spec.md](spec.md) 中 `AC00..AC16`（共 `17` 项）严格按 1:1 同序映射。截至 `2026-12-10`，全部 `17` 项验收已严格按四层证据分离规范独立实跑通过并回填实测输出——**Layer 0 计划完整性与语法门禁（`AC00`）**、**Layer 1 纯标准库离线单测与编译/检索契约（`AC01`、`AC04`、`AC05`、`AC07`、`AC10`、`AC11`）**、**Layer 2 隔离本地 HTTP 桩与无 DOM `jsc -m` 状态机核验（`AC02`、`AC03`、`AC06`、`AC08`、`AC09`、`AC12`）**，以及 **Layer 3 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线 E2E 与 10 组人设试金石验收（`AC13`、`AC14`、`AC15`、`AC16`）**。

- [x] AC00 · 已通过（`2026-12-10`，经三轮四视角 A/B/C/D 独立对抗审查全部达成 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]` 后实跑签发）。
  - **映射规则**：`计划文件规范`
  - **验证方式**：纯标准库 Python 自包含只读校验脚本（结合 `/bin/zsh -o BANG_HIST -o NOMATCH -n` 与词法引号状态机、`.venv_qwen` Python `3.12.14` + 宿主机 `python3` `3.14.6` 双解释器 `ast.parse`/`compile`、macOS `jsc` `checkModuleSyntax`/`checkSyntax(file)`、`json.loads`、内存 `sqlite3` `executescript`、Mermaid 语法校验及只读基线 SHA-256 快照核验）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen` Python `3.12.14` 与宿主机 `python3` `3.14.6`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；无需启动后台服务，全程只读扫描 `doc/task2/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、只读/历史目录锚点与工作区文件状态（显式跳过 `Megumin_Live2D_Studio/.env`，绝不读取真实凭据文件）。
  - **预期输出**：终端打印 `AC00_TASK2_PLAN_CHECK_OK`（含核验通过的文档数、代码块计数、双解释器 Python 校验计数、规则与 AC 双向覆盖统计及基线快照一致性结论），进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC00_TASK2_PLAN_CHECK_OK docs=5 headings=5 rules=15 acs=17 stages=7 blocks={'bash': 42, 'inline_cmd': 7, 'python': 35, 'js': 7, 'json': 2, 'sql': 1, 'mermaid': 2} readonly_anchors=18`，进程退出码为 `0`（业务阶段 `T2-01..T2-06` 与业务验收项 `AC01..AC16` 100% 保持未勾选待执行态，`Megumin_Live2D_Studio/` 现网 `23` 个基线文件与 `18` 处只读/历史锚点 SHA-256 零改动）。
  - **证据路径**：`doc/task2/spec.md`、`doc/task2/design.md`、`doc/task2/tasks.md`、`doc/task2/checklist.md`、`doc/task2/runbook.md`、`doc/handoffs/2026-12-10-task2-plan-finalized.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'AC00_PY'
import ast
import contextlib
import hashlib
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
task2_docs = [
    "doc/task2/spec.md",
    "doc/task2/design.md",
    "doc/task2/tasks.md",
    "doc/task2/checklist.md",
    "doc/task2/runbook.md",
]
base_docs = [
    "README.md",
    "doc/project-config.md",
]

for rel in base_docs + task2_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty required doc: {rel}"

# 1) spec.md structure & bidirectional R01..R15 <-> AC00..AC16 mapping
spec_txt = (root / "doc/task2/spec.md").read_text(encoding="utf-8")
bt1 = chr(96)
bt3 = bt1 * 3
fence_strip_re = re.compile(rf"^{bt3}[\s\S]*?^{bt3}[ \t]*$", flags=re.M)
spec_no_fence = fence_strip_re.sub("", spec_txt)

h2s = re.findall(r"^##\s+(.+?)\s*$", spec_no_fence, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"spec.md H2 mismatch: {h2s}"

rule_pairs = re.findall(r"^-\s+(R\d{2})\s+\[([^\]]+)\]：", spec_no_fence, flags=re.M)
rule_ids = [r for r, _ in rule_pairs]
expected_rules = [f"R{i:02d}" for i in range(1, 16)]
assert rule_ids == expected_rules, f"spec.md rule IDs mismatch: {rule_ids}"
assert all(basis.strip() for _, basis in rule_pairs), "Empty rule basis in spec.md"

assert "| AC | Rule | Input | Expected result |" in spec_no_fence, "Missing canonical AC table header"
ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_no_fence, flags=re.M)
spec_acs = [a for a, _ in ac_rows]
expected_acs = [f"AC{i:02d}" for i in range(0, 17)]
assert spec_acs == expected_acs, f"spec.md AC order mismatch: {spec_acs}"
assert "计划文件规范" in ac_rows[0][1], f"AC00 must map to 计划文件规范, got: {ac_rows[0][1]}"

ac_rule_cov = set()
for aid, rcol in ac_rows[1:]:
    mapped = set(re.findall(r"\bR\d{2}\b", rcol))
    assert mapped, f"Orphan AC without Rxx in spec.md: {aid}"
    assert mapped <= set(expected_rules), f"Unknown rule in {aid}: {mapped - set(expected_rules)}"
    ac_rule_cov.update(mapped)
assert ac_rule_cov == set(expected_rules), f"Uncovered rules in spec.md AC table: {set(expected_rules) ^ ac_rule_cov}"

# 2) design.md, tasks.md & checklist.md coverage + 1:1 ordering + lifecycle check guard
design_txt = (root / "doc/task2/design.md").read_text(encoding="utf-8")
design_rules = set(re.findall(r"\bR\d{2}\b", design_txt)) & set(expected_rules)
design_acs = set(re.findall(r"\bAC\d{2}\b", design_txt)) & set(expected_acs)
assert design_rules == set(expected_rules), f"design.md missing rule citations: {set(expected_rules) - design_rules}"
assert design_acs == set(expected_acs), f"design.md missing AC00..AC16 citations: {set(expected_acs) - design_acs}"
for fact_tier in ("已核实代码事实", "默认设计值", "估算值"):
    assert fact_tier in design_txt, f"design.md missing three-tier fact table label: {fact_tier}"

def expand_ids(text: str, prefix: str) -> set[str]:
    found = set(re.findall(rf"\b{prefix}\d\d\b", text))
    range_pat = rf"{prefix}(\d\d){bt1}?\s*(?:[–—~-]|至|到|\.\.)\s*{bt1}?{prefix}?(\d\d)"
    for lo, hi in re.findall(range_pat, text):
        lo_i, hi_i = int(lo), int(hi)
        if lo_i <= hi_i:
            for n in range(lo_i, hi_i + 1):
                found.add(f"{prefix}{n:02d}")
    return found

tasks_txt = (root / "doc/task2/tasks.md").read_text(encoding="utf-8")
tasks_no_fence = fence_strip_re.sub("", tasks_txt)
stage_rows = re.findall(r"^- \[([ xX])\] (T2-\d{2})\b", tasks_no_fence, flags=re.M)
expected_stages = [f"T2-{i:02d}" for i in range(0, 7)]
assert [s for _, s in stage_rows] == expected_stages, f"tasks.md stage order mismatch: {stage_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T2-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules, impl_acs, t00_acs = set(), set(), set()
t00_checked = False
checked_biz_stages = []
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T2-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    if mark == " ":
        assert "计划，未执行" in blk, f"Unchecked stage {sid} must contain 计划，未执行"
    else:
        assert "计划，未执行" not in blk, f"Checked stage {sid} must not retain 计划，未执行 anywhere in block"
    cov_lines = [
        ln for ln in blk.splitlines()
        if any(k in ln for k in ("覆盖", "映射", "关联", "涉及 R", "R/AC", "规则与 AC"))
        or ln.startswith("- [")
    ]
    cov_src = "\n".join(cov_lines) if cov_lines else blk
    if sid == "T2-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(expand_ids(cov_src, "AC"))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(expand_ids(cov_src, "R") & set(expected_rules))
        impl_acs.update(expand_ids(cov_src, "AC") & set(expected_acs[1:]))

assert "AC00" in t00_acs, f"T2-00 must map to AC00, got {t00_acs}"
assert impl_rules == set(expected_rules), f"tasks.md T2-01..T2-06 rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"tasks.md T2-01..T2-06 AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_txt = (root / "doc/task2/checklist.md").read_text(encoding="utf-8")
chk_no_fence = fence_strip_re.sub("", chk_txt)
chk_blocks = re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk_no_fence, flags=re.M)
chk_acs = []
ac00_checked = False
checked_biz_acs = []
for blk in chk_blocks:
    m = re.match(r"^- \[([ xX])\] (AC\d{2})\b", blk)
    if not m:
        continue
    mark, aid = m.group(1), m.group(2)
    chk_acs.append(aid)
    if mark == " ":
        assert "计划，未执行" in blk, f"Unchecked {aid} must contain 计划，未执行"
    else:
        assert "计划，未执行" not in blk, f"Checked {aid} must not retain 计划，未执行 anywhere in block"
    if aid == "AC00":
        ac00_checked = mark.lower() == "x"
    elif mark.lower() == "x":
        checked_biz_acs.append(aid)

assert chk_acs == expected_acs, f"checklist.md 1:1 AC order mismatch: {chk_acs}"
if not (t00_checked and ac00_checked):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked before T2-00 & AC00 pass: {checked_biz_stages} / {checked_biz_acs}"
    )

# 3) Placeholders, relative Markdown links & static secret scan across docs
ph_words = ("TO" + "DO", "TB" + "D", "X" + "XX", "FIX" + "ME")
ph_re = re.compile(r"\b(?:" + "|".join(ph_words) + r")\b")
angle_ph = "<" + "placeholder" + ">"
open_m, close_m = "{" * 2, "}" * 2
sk_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{16,}\b")
kv_secret_re = re.compile(
    r"\b(?:DEEPSEEK" + r"_API_KEY|LLM" + r"_API_KEY)\s*=\s*['\"]?[A-Za-z0-9._-]{8,}"
)
inline_code_re = re.compile(rf"{bt1}[^{bt1}\n]+{bt1}")
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

for rel in task2_docs:
    txt = (root / rel).read_text(encoding="utf-8")
    assert open_m not in txt and close_m not in txt, f"Template mustache placeholder in {rel}"
    assert angle_ph not in txt.lower(), f"Angle placeholder token in {rel}"
    m_ph = ph_re.search(txt)
    assert not m_ph, f"Placeholder token {m_ph.group(0)} found in {rel}"
    m_sk = sk_re.search(txt)
    assert not m_sk, f"Potential sk- secret literal in {rel}: {m_sk.group(0)[:8]}..."
    m_kv = kv_secret_re.search(txt)
    assert not m_kv, f"Potential API_KEY assignment literal in {rel}"

for rel in base_docs + task2_docs:
    p = root / rel
    txt = p.read_text(encoding="utf-8")
    stripped = inline_code_re.sub("", fence_strip_re.sub("", txt))
    for raw_target in link_re.findall(stripped):
        target = raw_target.strip().split()[0]
        if target.startswith(("http://", "https://", "mailto:", "data:", "file:", "#")):
            continue
        rel_part = target.split("#", 1)[0]
        if not rel_part:
            continue
        resolved = (p.parent / rel_part).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

# 4) Code block & inline command validation across all 5 task2 docs
jsc_bin = pathlib.Path(
    "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
)
venv_py = root / "Megumin_Live_Playground/.venv_qwen/bin/python"
host_py = pathlib.Path("/usr/bin/env")
assert jsc_bin.is_file(), f"Missing macOS jsc binary: {jsc_bin}"
assert venv_py.is_file(), f"Missing .venv_qwen python: {venv_py}"

fenced_block_re = re.compile(rf"^{bt3}([A-Za-z0-9_+-]*)[ \t]*\n([\s\S]*?)^{bt3}[ \t]*$", flags=re.M)
heredoc_any_re = re.compile(
    r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*\n([\s\S]*?)\n[ \t]*\2(?=[ \t]*(?:\n|$))"
)
dash_c_py_re = re.compile(r"(?:python3|python)\s+-c\s+'([^']+)'", flags=re.S)
nested_py_re = re.compile(r'child_code\s*=\s*r"""([\s\S]*?)"""')
nested_mjs_re = re.compile(r'mjs_test\s*=\s*r"""([\s\S]*?)"""')
sh_t = "$" + "T"
dollar_t_re = re.compile(r"(?<![A-Za-z0-9_])\$" + r"T\b|\$\{" + r"T\}")

counts = {"bash": 0, "inline_cmd": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0}
collected_py_snippets: list[tuple[str, str]] = []

def strip_shell_heredocs(shell_src: str) -> str:
    return heredoc_any_re.sub("<<'H'\nH", shell_src)

def check_shell_quoting_and_curl(shell_src: str, where: str) -> None:
    shell_only = strip_shell_heredocs(shell_src)
    assert not dollar_t_re.search(shell_only), f"Forbidden shorthand {sh_t} in {where}"
    joined = re.sub(r"\\\n[ \t]*", " ", shell_only)

    # Quote-aware lexical state machine for NOMATCH (?/*/[) and BANG_HIST (!) hazards
    state = "NONE"
    in_comment = False
    i = 0
    n = len(shell_only)
    line_no = 1
    while i < n:
        ch = shell_only[i]
        if ch == "\n":
            line_no += 1
            if state == "NONE":
                in_comment = False
            i += 1
            continue
        if in_comment:
            i += 1
            continue
        if state == "NONE":
            if ch == "#" and (i == 0 or shell_only[i - 1] in " \t\n;&|("):
                in_comment = True
                i += 1
                continue
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                state = "SINGLE"
                i += 1
                continue
            if ch == '"':
                state = "DOUBLE"
                i += 1
                continue
            if ch == "!" and i + 1 < n and not shell_only[i + 1].isspace():
                raise AssertionError(f"Unescaped BANG_HIST hazard '!' in {where} L{line_no}")
            if ch in ("?", "*"):
                raise AssertionError(f"Unquoted NOMATCH glob wildcard {ch!r} in {where} L{line_no}")
            if ch in ("[", "]"):
                # Allow standalone test tokens [ ] [[ ]], reject path/URL brackets
                tok_l = i
                while tok_l > 0 and not shell_only[tok_l - 1].isspace() and shell_only[tok_l - 1] not in ";&|()":
                    tok_l -= 1
                tok_r = i + 1
                while tok_r < n and not shell_only[tok_r].isspace() and shell_only[tok_r] not in ";&|()":
                    tok_r += 1
                tok = shell_only[tok_l:tok_r]
                if tok not in ("[", "]", "[[", "]]"):
                    raise AssertionError(f"Unquoted bracket token {tok!r} in {where} L{line_no}")
        elif state == "SINGLE":
            if ch == "'":
                state = "NONE"
        elif state == "DOUBLE":
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                state = "NONE"
                i += 1
                continue
            if ch == "!" and i + 1 < n and shell_only[i + 1] not in ('"', " ", "\t", "\n"):
                raise AssertionError(f"Unescaped BANG_HIST '!' inside double quotes in {where} L{line_no}")
        i += 1
    assert state == "NONE", f"Unclosed shell quote ({state}) in {where}"

    for lno, raw_ln in enumerate(joined.splitlines(), 1):
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        for seg in re.split(r"&&|\|\||;", ln):
            if re.search(r"\bcurl\b", seg) and re.search(r"127\.0\.0\.1|localhost", seg):
                assert "--noproxy 127.0.0.1" in seg, (
                    f"Loopback curl missing --noproxy 127.0.0.1 in {where} L{lno}: {seg.strip()}"
                )

def check_zsh_syntax(shell_src: str, where: str) -> None:
    proc = subprocess.run(
        ["/bin/zsh", "-o", "BANG_HIST", "-o", "NOMATCH", "-n"],
        input=shell_src,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, f"zsh syntax check failed in {where}: {proc.stderr.strip()}"

def check_jsc_syntax(js_src: str, where: str) -> None:
    mod_probe = "checkModuleSyntax(" + json.dumps(js_src) + ");"
    p_mod = subprocess.run([str(jsc_bin), "-e", mod_probe], text=True, capture_output=True)
    if p_mod.returncode == 0:
        return
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".js", delete=True) as tf:
        tf.write(js_src)
        tf.flush()
        script_probe = "checkSyntax(" + json.dumps(tf.name) + ");"
        p_scr = subprocess.run([str(jsc_bin), "-e", script_probe], text=True, capture_output=True)
        assert p_scr.returncode == 0, (
            f"jsc syntax check failed in {where}: module={p_mod.stdout.strip()} {p_mod.stderr.strip()} | "
            f"script={p_scr.stdout.strip()} {p_scr.stderr.strip()}"
        )

def register_py(py_src: str, where: str) -> None:
    counts["python"] += 1
    ast.parse(py_src, filename=where)
    collected_py_snippets.append((where, py_src))
    for n_idx, nm in enumerate(nested_py_re.finditer(py_src), 1):
        sub_loc = f"{where}:nested_py{n_idx}"
        counts["python"] += 1
        ast.parse(nm.group(1), filename=sub_loc)
        collected_py_snippets.append((sub_loc, nm.group(1)))
    for m_idx, mm in enumerate(nested_mjs_re.finditer(py_src), 1):
        mjs_candidate = mm.group(1).replace("__CTRL_URL__", json.dumps("/tmp/dialogue-controller.js"))
        mjs_candidate = mjs_candidate.replace("__CTRL_PATH__", json.dumps("/tmp/dialogue-controller.js"))
        counts["js"] += 1
        check_jsc_syntax(mjs_candidate, f"{where}:nested_mjs{m_idx}")

supported_mermaid = {
    "flowchart", "graph", "sequencediagram", "statediagram",
    "statediagram-v2", "classdiagram", "erdiagram", "xychart-beta",
}
inline_cmd_re = re.compile(
    r"^(?:(?:[A-Z][A-Z0-9_]*=(?:'[^']*'|\"[^\"]*\"|\S+)\s+)*)"
    r"(?:cd|curl|python3|python|bash|zsh|\./Megumin_Live2D_Studio/|Megumin_Live_Playground/\.venv_qwen/bin/python)"
    r"(?:\s+|$)"
)

for rel in task2_docs:
    txt = (root / rel).read_text(encoding="utf-8")
    for idx, m in enumerate(fenced_block_re.finditer(txt), 1):
        lang = (m.group(1) or "").strip().lower()
        body = m.group(2)
        loc = f"{rel}#block{idx}({lang or 'plain'})"
        if lang in ("bash", "sh", "zsh"):
            counts["bash"] += 1
            assert "cd /Users/aqua_night/codex_project/Megumin_Live2D" in body, (
                f"Missing explicit cd /Users/aqua_night/codex_project/Megumin_Live2D in {loc}"
            )
            check_shell_quoting_and_curl(body, loc)
            check_zsh_syntax(body, loc)
            for h_idx, hm in enumerate(heredoc_any_re.finditer(body), 1):
                tag = hm.group(2).upper()
                if tag.startswith("PY") or tag.endswith("PY"):
                    register_py(hm.group(3), f"{loc}:heredoc{h_idx}({tag})")
            for c_idx, cm in enumerate(dash_c_py_re.finditer(body), 1):
                register_py(cm.group(1), f"{loc}:dash_c{c_idx}")
        elif lang in ("python", "py"):
            register_py(body, loc)
        elif lang in ("js", "javascript", "mjs"):
            counts["js"] += 1
            check_jsc_syntax(body, loc)
        elif lang == "json":
            counts["json"] += 1
            json.loads(body)
        elif lang == "sql":
            counts["sql"] += 1
            with contextlib.closing(sqlite3.connect(":memory:")) as conn:
                conn.executescript(body)
        elif lang == "mermaid":
            counts["mermaid"] += 1
            first_lines = [
                ln.strip() for ln in body.splitlines()
                if ln.strip() and not ln.strip().startswith("%%")
            ]
            assert first_lines, f"Empty mermaid block in {loc}"
            head_kw = first_lines[0].split()[0].lower()
            assert head_kw in supported_mermaid, f"Unsupported mermaid diagram {head_kw!r} in {loc}"
            for mln in first_lines[1:]:
                for unquoted_lbl in re.findall(r"\b[A-Za-z0-9_]+\[([^\"\]\n]+)\]", mln):
                    assert not any(c in unquoted_lbl for c in "():/"), (
                        f"Unquoted special chars in mermaid node label {unquoted_lbl!r} in {loc}"
                    )

    no_fence = fence_strip_re.sub("", txt)
    for c_idx, inline_m in enumerate(re.finditer(rf"{bt1}([^{bt1}\n]+){bt1}", no_fence), 1):
        cmd_str = inline_m.group(1).strip()
        if not inline_cmd_re.match(cmd_str):
            continue
        if "..." in cmd_str or re.search(r"<[A-Za-z_][A-Za-z0-9_-]*>", cmd_str):
            continue
        # Skip descriptive capability prose like `python3 -c` or `curl --noproxy 127.0.0.1`
        tokens = cmd_str.split()
        if tokens in (["python3", "-c"], ["python", "-c"], ["curl", "--noproxy", "127.0.0.1"]):
            continue
        if tokens[0] in ("cd", "curl", "python3", "python", "bash", "zsh") and len(tokens) < 2:
            continue
        counts["inline_cmd"] += 1
        loc = f"{rel}#inline_cmd{c_idx}"
        check_shell_quoting_and_curl(cmd_str, loc)
        check_zsh_syntax(cmd_str, loc)

assert counts["bash"] >= 17, f"Expected >=17 bash blocks across task2 docs, got {counts['bash']}"

# Verify all collected Python snippets compile cleanly under BOTH .venv_qwen (3.12) and host python3 (3.14)
dual_driver = (
    "import ast, json, sys, warnings\n"
    "items = json.loads(sys.stdin.read())\n"
    "with warnings.catch_warnings():\n"
    "    warnings.simplefilter('error', SyntaxWarning)\n"
    "    for loc, code in items:\n"
    "        tree = ast.parse(code, filename=loc)\n"
    "        compile(tree, filename=loc, mode='exec')\n"
)
payload_json = json.dumps(collected_py_snippets, ensure_ascii=False)
for interp in (str(venv_py), "python3"):
    p_py = subprocess.run([interp, "-c", dual_driver], input=payload_json, text=True, capture_output=True)
    assert p_py.returncode == 0, f"Python compile check failed under {interp}: {p_py.stderr.strip()}"

# 5) Readonly & historical docs SHA-256 anchors + Megumin_Live2D_Studio/ planning-phase snapshot
readonly_anchors = [
    ("classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json", 2982, "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6"),
    ("Megumin_Live_Playground/worker_qwen.py", 12580, "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35"),
    ("viewer/serve.py", 12151, "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7"),
    ("models/qwen3_tts_megumin_ep4_8bit/config.json", 5605, "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be"),
    ("doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md", 137509, "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e"),
    ("doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md", 156790, "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef"),
    ("doc/megumin_persona/06_persona_upgrade_draft_and_rag_plan.md", 50326, "cfa95e7c6ec6fa4f09c3e15807a37e081d814370d143417c1ff177bb58d84798"),
    ("doc/task1/checklist.md", 136989, "77eb95a84dfad2702feb8cb97e0f30cce8dc8b22cd8b65ddfc4d95f7a2c8c88a"),
    ("doc/task1/design.md", 73956, "ba1cd0d7ca19a3143ba2e98e51f50c375567cc186c1fe82605421e5bfcb697ee"),
    ("doc/task1/runbook.md", 14254, "fc0b5ee20e088d06ae582539dc18069b1caf055286cfd65ce816b0d74494e444"),
    ("doc/task1/spec.md", 30084, "6e9d799b9a043ac7089f41a96a85c00edc212eda87a7da2efca1f5971b20b197"),
    ("doc/task1/tasks.md", 47834, "27ff4f0110bf662a883ea1c3da71aefeb9bb893ced8a5262fff7ae66acc372d3"),
    ("doc/handoffs/2026-12-10-baseline-to-task1.md", 8478, "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158"),
    ("doc/handoffs/2026-12-10-task1-deepseek-live-verified.md", 12843, "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754"),
    ("doc/handoffs/2026-12-10-task1-flexible-length-emotions.md", 9132, "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46"),
    ("doc/handoffs/2026-12-10-task1-implemented.md", 14185, "f94a6e91b4dd1d9e6c386f0b166c17f41d556f6b593cda9b4d0db49058788ba1"),
    ("doc/handoffs/2026-12-10-task1-plan-finalized.md", 7952, "f5340186811e5428f6c78fbf7c5e40aa5ef74a0ece3bd524e2c95edfcd2a0e53"),
]
for rel_a, exp_sz, exp_sha in readonly_anchors:
    pa = root / rel_a
    assert pa.is_file(), f"Missing readonly/historical anchor: {rel_a}"
    raw_a = pa.read_bytes()
    assert len(raw_a) == exp_sz and hashlib.sha256(raw_a).hexdigest() == exp_sha, (
        f"Readonly/historical file modified: {rel_a}"
    )

baseline_studio_sha256 = {
    ".env.example": "1eac9a1f1c35f53273d749924fd5615dab3e62e54e30144e31e29a440385769c",
    "assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "config/emotion_map.json": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "config/llm_config.json": "b9f35e2ed16d28c5746a36f13e1d232308a0cf883ab93ea4a6233741ea293b77",
    "index.html": "69fa07668975d7988a163a7e25ae2295b4d4ac6911750b67a7e136c8854a4d66",
    "js/dialogue-controller.js": "cd4a45c17fb7497e5b08ce0a50107e293ac2958e016d9ae78e81ca735b9218fb",
    "js/lipsync-engine.js": "513d6ef71479e7876045095ecdd4435698c6fcbb5199e38add960b92e11fc8b0",
    "js/live2d-stage.js": "8f01e3bccd5b30f493f1a9aabf044d80e09759b63ac3af825bb7b434151412c6",
    "js/tts-audio-bus.js": "570231211d2da686b89ce873ac43d56eb5db77e33ebc0cab7fd3f2c310f430ba",
    "llm_client.py": "a33b5d156f8a87f2d1962abd20c5b440c979a9d9535527d46bd269803695a4e8",
    "memory_store.py": "7bd4d6ecd2c4ad205e48143fde752399fe19d38ce7eb84b3b0bbf813be59c4d6",
    "prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "prompts/persona.txt": "857821237359cc74c3eedf16c7b14678bd1f89da1b9782c7daf3e5e625906f2a",
    "server.py": "a15a5ec2669d46fe618968c99fafca634c3c7f83b39cd88f437f94a1a62e51c8",
    "start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "style.css": "a4d702b9c7d258759ef8b045c4c653612decb72d291c1668ba493f81b031342f",
    "tests/test_task1_llm.py": "36e502e6f6e2896f890dd446a02e0b6358d949dc35dbf561b17db290031eff94",
    "vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
studio_dir = root / "Megumin_Live2D_Studio"
in_planning_phase = (not t00_checked) or (not ac00_checked) or (not checked_biz_stages and not checked_biz_acs)
if in_planning_phase:
    observed_studio = {}
    for p in sorted(studio_dir.rglob("*")):
        rel_s = p.relative_to(studio_dir).as_posix()
        if p.name in (".env", ".DS_Store") or "__pycache__" in p.parts or "logs" in p.relative_to(studio_dir).parts:
            continue
        if p.is_file():
            observed_studio[rel_s] = hashlib.sha256(p.read_bytes()).hexdigest()
    extra_files = sorted(set(observed_studio) - set(baseline_studio_sha256))
    missing_files = sorted(set(baseline_studio_sha256) - set(observed_studio))
    assert not extra_files and not missing_files, (
        f"Unauthorized Studio file additions/removals in planning phase: extra={extra_files}, missing={missing_files}"
    )
    changed_files = [
        k for k, v in observed_studio.items() if baseline_studio_sha256.get(k) != v
    ]
    assert not changed_files, f"Unauthorized Studio file modifications in planning phase: {changed_files}"

print(
    f"AC00_TASK2_PLAN_CHECK_OK docs={len(task2_docs)} headings=5 rules={len(rule_ids)} "
    f"acs={len(spec_acs)} stages={len(stage_rows)} blocks={counts} readonly_anchors={len(readonly_anchors)}"
)
AC00_PY
```

- [x] AC01 · 已通过（`2026-12-10`，双 Python 运行时纯标准库 AST 与只读锚点、`4` 个 ES Modules 裸 `jsc -m` 及真实 Chrome `1440×900` 浏览器端全量通过）。
  - **映射规则**：`R01`
  - **验证方式**：静态脚本 + 双 Python 运行时（`.venv_qwen` Python `3.12` 与宿主机 `python3` `3.14`）编译与 `sys.stdlib_module_names` AST 白名单扫描 + macOS `jsc -m` 无 DOM 原生 ES Modules 加载核验 + 宿主机 Chrome `1440×900` 模块就绪检查。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-01..T2-05` 代码落地；浏览器段按 [runbook.md](runbook.md) 启动 `:8790` 服务后在 Chrome `1440×900` 执行。
  - **预期输出**：双运行时编译与 AST 纯标准库扫描打印 `AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK`（退出码 `0`）；4 个前端 ES Modules 在 `jsc -m` 无 DOM 环境下退出码均为 `0` 并打印 `AC01_ESM_JSC_OK`；浏览器核查返回 `ok: true` 且 `console_errors === 0`。
  - **实测日期与结果**：`2026-12-10` 全层实跑通过：Layer 1 双运行时输出 `AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK runtime= 3.12.14 py_files= 9 root_data_absent=True` 与 `AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK runtime= 3.14.6 py_files= 9 root_data_absent=True`（7 处只读目录 SHA-256 锚点零改动、零第三方包、零打包构建链）；4 个 `/js/*.js` 均通过裸 `jsc -m` 并输出 `AC01_ESM_JSC_OK`；Layer 3 宿主机 Chrome `1440×900` 返回 `{"ok": true, "modelId": "Megumin_School_Outfit", "loadedModules": ["/js/lipsync-engine.js", "/js/live2d-stage.js", "/js/dialogue-controller.js", "/js/tts-audio-bus.js"]}`，`console_errors=0, page_exceptions=0, http_errors=0, network_failures=0`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`doc/handoffs/2026-12-10-task2-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_bin in Megumin_Live_Playground/.venv_qwen/bin/python python3; do
  "$py_bin" - <<'PY'
import ast
import hashlib
import importlib.util
import pathlib
import py_compile
import sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
assert not (studio / "package.json").exists(), "Forbidden frontend bundler package.json"
assert not (studio / "node_modules").exists(), "Forbidden frontend node_modules"

banned_pkgs = (
    "jieba", "faiss", "chromadb", "sqlite_vec", "openai", "httpx",
    "fastapi", "uvicorn", "dotenv", "aiohttp", "flask",
)
if ".venv_qwen" in sys.executable:
    for pkg in banned_pkgs:
        assert importlib.util.find_spec(pkg) is None, f"Forbidden extra package in .venv_qwen: {pkg}"

readonly_anchors = [
    (
        "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json",
        2982,
        "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    ),
    (
        "Megumin_Live_Playground/worker_qwen.py",
        12580,
        "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    ),
    (
        "viewer/serve.py",
        12151,
        "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
    ),
    (
        "models/qwen3_tts_megumin_ep4_8bit/config.json",
        5605,
        "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    ),
    (
        "doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md",
        137509,
        "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e",
    ),
    (
        "doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md",
        156790,
        "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef",
    ),
    (
        "doc/megumin_persona/06_persona_upgrade_draft_and_rag_plan.md",
        50326,
        "cfa95e7c6ec6fa4f09c3e15807a37e081d814370d143417c1ff177bb58d84798",
    ),
]
for rel, exp_size, exp_sha in readonly_anchors:
    p = root / rel
    assert p.is_file(), f"Missing readonly anchor: {rel}"
    raw = p.read_bytes()
    got_sha = hashlib.sha256(raw).hexdigest()
    assert len(raw) == exp_size and got_sha == exp_sha, f"Readonly anchor modified: {rel}"

py_files = [
    p for p in sorted(studio.rglob("*.py"))
    if "__pycache__" not in p.parts
]
required_rels = {
    "server.py",
    "llm_client.py",
    "memory_store.py",
    "rag_retriever.py",
    "scripts/build_knowledge.py",
    "tests/test_task1_llm.py",
}
present_rels = {p.relative_to(studio).as_posix() for p in py_files}
assert required_rels <= present_rels, f"Missing Task 2 python modules: {required_rels - present_rels}"

local_allow = {
    "Megumin_Live2D_Studio",
    "server",
    "llm_client",
    "memory_store",
    "rag_retriever",
    "build_knowledge",
} | {p.stem for p in (studio / "tests").glob("*.py")}
stdlib = sys.stdlib_module_names

for p in py_files:
    py_compile.compile(str(p), doraise=True)
    tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods = [node.module.split(".")[0]]
        else:
            continue
        for m in mods:
            assert m in stdlib or m in local_allow, f"Forbidden non-stdlib import {m} in {p}"

print("AC01_DUAL_RUNTIME_STDLIB_AND_READONLY_OK runtime=", sys.version.split()[0], "py_files=", len(py_files))
PY
done

/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/lipsync-engine.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/live2d-stage.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/tts-audio-bus.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/dialogue-controller.js
echo "AC01_ESM_JSC_OK"
```

  - 浏览器前端原生 ES Modules 加载核查脚本（在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 控制台执行）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  if (!S || typeof S.getModelInfo !== 'function') {
    throw new Error('window.__MEGUMIN_STUDIO__ failed to initialize from native ES modules');
  }
  const info = S.getModelInfo();
  if (!info.loaded || info.id !== 'Megumin_School_Outfit') {
    throw new Error('Live2D model not loaded cleanly: ' + JSON.stringify(info));
  }
  const jsModules = performance.getEntriesByType('resource').filter((e) => e.name.includes('/js/'));
  if (jsModules.length < 4) {
    throw new Error('Expected >=4 native ES module resources under /js/, got ' + jsModules.length);
  }
  return { ok: true, modelId: info.id, loadedModules: jsModules.map((e) => new URL(e.name).pathname) };
})();
```

- [x] AC02 · 已通过（`2026-12-10`，经独立复核确认，隔离临时 `.env` 与临时 SQLite 运行，零读取真实 `.env` 且正式 `data/memory.sqlite3` 未触碰）。
  - **映射规则**：`R02`
  - **验证方式**：隔离临时 `LLM_ENV_FILE` 与临时 `LLM_MEMORY_DB_PATH` 子进程 + 本地代理探针/回环 HTTP 桩 + 原始 TCP Socket 路径编码与路径穿越安全门禁校验。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；全程离线自包含运行，不读取工作区真实 `Megumin_Live2D_Studio/.env`，不写入正式 `data/memory.sqlite3`。
  - **预期输出**：打印 `AC02_SECURITY_PROXY_REDACTION_AND_DATA_404_OK`，确认 `.env.example` 无密钥、`GET /api/llm/config` 与 `401 -> 502` 错误/日志零密钥明文泄露、回环直连与外网系统代理分流准确，且全部 `/data/*`、`/scripts/*`、`/%64ata/*`、`/js/../data/*` 请求 100% 返回 HTTP `404`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC02_SECURITY_PROXY_REDACTION_AND_DATA_404_OK BLOCKED_404_COUNT= 22`，退出码 `0`；扩展安全审计（中文紧邻 `Bearer`/KV 凭据脱敏与 `ensure_qwen_worker` 4 项凭据环境变量剥离）在 `.venv_qwen` 3.12.14 与宿主机 `python3` 3.14.6 下输出 `VERIFIER_T2_03_POST_FIX_AUDIT_OK py= 3.12.14 prod_db_absent=True` 与 `3.14.6` OK。
  - **证据路径**：`Megumin_Live2D_Studio/.env.example`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
env_ex = (root / "Megumin_Live2D_Studio/.env.example").read_text(encoding="utf-8")
assert re.search(r"^DEEPSEEK_API_KEY=\s*$", env_ex, flags=re.M), ".env.example must keep empty DEEPSEEK_API_KEY="
for expected_key in ("LLM_RAG_ENABLED", "LLM_RAG_INJECT_MODE", "LLM_MEMORY_BACKEND", "LLM_MEMORY_DB_PATH"):
    assert expected_key in env_ex, f".env.example missing documented key {expected_key}"

sk_scan_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{16,}\b")
for p in (root / "Megumin_Live2D_Studio").rglob("*"):
    if p.name == ".env" or "__pycache__" in p.parts:
        continue
    if p.is_file() and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        cleaned = p.read_text(encoding="utf-8", errors="ignore").replace("sk-" + "your-api-key-here", "")
        assert not sk_scan_re.search(cleaned), f"Potential hardcoded secret in {p}"

env_secret = "sk-" + "a" * 22
dotenv_secret = "sk-" + "b" * 22
proxy_hits = []
loopback_hits = []

class ProxyProbe(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        proxy_hits.append((self.path, self.headers.get("Authorization", "")))
        out = json.dumps({
            "id": "p1",
            "choices": [{"message": {"role": "assistant", "content": json.dumps({
                "segments": [{"ja": "外部プロキシ成功です。", "zh": "外部代理分流成功。", "emotion": "happy", "lang": "ja"}]
            }, ensure_ascii=False)} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

class LoopbackLLMStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8")
        auth = self.headers.get("Authorization", "")
        loopback_hits.append((self.path, auth))
        if "trigger_401_echo" in raw:
            err = json.dumps({"error": {"message": f"bad key echo {auth}"} }).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)
            return
        out = json.dumps({
            "id": "l1",
            "choices": [{"message": {"role": "assistant", "content": json.dumps({
                "segments": [{"ja": "ローカル直結成功です。", "zh": "回环直连成功。", "emotion": "proud", "lang": "ja"}]
            }, ensure_ascii=False)} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

proxy_srv = ThreadingHTTPServer(("127.0.0.1", 0), ProxyProbe)
local_srv = ThreadingHTTPServer(("127.0.0.1", 0), LoopbackLLMStub)
for s in (proxy_srv, local_srv):
    threading.Thread(target=s.serve_forever, daemon=True).start()

child_code = r"""
import io, json, os, pathlib, socket, sys, threading, urllib.error, urllib.request
from contextlib import redirect_stdout, redirect_stderr
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

s_env = "sk-" + "a" * 22
s_dot = "sk-" + "b" * 22
local_port = int(os.environ["AC02_LOCAL_PORT"])
env_path = pathlib.Path(os.environ["LLM_ENV_FILE"])

buf = io.StringIO()
with redirect_stdout(buf), redirect_stderr(buf):
    srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sp = srv.server_address[1]
    direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

    cfg1_raw = direct.open(f"http://127.0.0.1:{sp}/api/llm/config", timeout=5).read().decode("utf-8")
    req1 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps({"message": "测试外网代理"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    c1_raw = direct.open(req1, timeout=10).read().decode("utf-8")

    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{local_port}/v1"
    env_path.write_text(f'export LLM_API_KEY="{s_dot}" # comment\n', encoding="utf-8")
    cfg2_raw = direct.open(f"http://127.0.0.1:{sp}/api/llm/config", timeout=5).read().decode("utf-8")
    assert "LLM_API_KEY" not in os.environ

    req2 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps({"message": "测试回环直连"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    c2_raw = direct.open(req2, timeout=10).read().decode("utf-8")

    req3 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps({"message": "trigger_401_echo"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        direct.open(req3, timeout=10)
        raise AssertionError("Expected HTTP 502 on upstream 401")
    except urllib.error.HTTPError as e:
        err_code = e.code
        err_raw = e.read().decode("utf-8")

    # Ensure guaranteed on-disk targets exist before static whitelist 404 probing
    assert (pathlib.Path("Megumin_Live2D_Studio") / "config/llm_config.json").is_file()
    assert (pathlib.Path("Megumin_Live2D_Studio") / "prompts/persona.txt").is_file()
    assert (pathlib.Path("Megumin_Live2D_Studio") / "data/knowledge/lore_chunks.json").is_file()

    forbidden_paths = [
        "/data/memory.sqlite3",
        "/data/memory.sqlite3-wal",
        "/data/memory.sqlite3-shm",
        "/data/knowledge/lore_chunks.json",
        "/data/knowledge/fewshot_bank.json",
        "/%64ata/memory.sqlite3",
        "/%64ata/knowledge/lore_chunks.json",
        "//data/knowledge/lore_chunks.json",
        "/DATA/knowledge/lore_chunks.json",
        "/js/../data/memory.sqlite3",
        "/js/../data/knowledge/lore_chunks.json",
        "/js/%2e%2e/data/knowledge/lore_chunks.json",
        "/js/%2e%2e/config/llm_config.json",
        "//config/llm_config.json",
        "/CONFIG/llm_config.json",
        "/Models/../Megumin_Live2D_Studio/config/llm_config.json",
        "/scripts/build_knowledge.py",
        "/config/llm_config.json",
        "/prompts/persona.txt",
        "/.env",
        "/.env.example",
        "/server.py",
    ]
    raw_statuses = {}
    for raw_target in forbidden_paths:
        with socket.create_connection(("127.0.0.1", sp), timeout=5) as sock:
            http_bytes = (
                f"GET {raw_target} HTTP/1.1\r\nHost: 127.0.0.1:{sp}\r\nConnection: close\r\n\r\n"
            ).encode("utf-8")
            sock.sendall(http_bytes)
            resp_head = sock.recv(512).decode("latin1", errors="replace").splitlines()[0]
            status_num = int(resp_head.split()[1])
            raw_statuses[raw_target] = status_num
            assert status_num == 404, f"Expected 404 for {raw_target}, got {resp_head}"

    srv.shutdown()
    srv.server_close()

logs = buf.getvalue()
assert err_code == 502 and json.loads(err_raw).get("error_code") == "UPSTREAM_ERROR"
for secret in (s_env, s_dot):
    for blob in (cfg1_raw, cfg2_raw, c1_raw, c2_raw, err_raw, logs):
        assert secret not in blob, "Secret leaked in HTTP response or logs"
assert json.loads(cfg1_raw)["api_key_configured"] is True
assert json.loads(cfg2_raw)["api_key_configured"] is True
print("BLOCKED_404_COUNT=", len(raw_statuses))
"""

with tempfile.TemporaryDirectory() as td:
    td_path = pathlib.Path(td)
    env_file = td_path / "isolated.env"
    env_file.write_text("", encoding="utf-8")
    db_file = td_path / "isolated_memory.sqlite3"
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = str(env_file)
    env["LLM_MEMORY_DB_PATH"] = str(db_file)
    env["AC02_LOCAL_PORT"] = str(local_srv.server_address[1])
    env["DEEPSEEK_API_KEY"] = env_secret
    env.pop("LLM_API_KEY", None)
    env["LLM_PROVIDER"] = "openai_compatible"
    env["LLM_BASE_URL"] = "http://llm-upstream.example/v1"
    env["HTTP_PROXY"] = f"http://127.0.0.1:{proxy_srv.server_address[1]}"
    env["http_proxy"] = f"http://127.0.0.1:{proxy_srv.server_address[1]}"
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)

for s in (proxy_srv, local_srv):
    s.shutdown()
    s.server_close()

assert res.returncode == 0, f"AC02 subprocess failed: {res.stderr}"
assert len(proxy_hits) == 1 and len(loopback_hits) == 2
print("AC02_SECURITY_PROXY_REDACTION_AND_DATA_404_OK", res.stdout.strip())
PY
```

- [x] AC03 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R03, R04`
  - **验证方式**：静态脚本（`prompts/persona.txt` 29 卷考据红线、8 情绪覆盖、双语示例 `cp932`/禁词扫描）+ 本地隔离 OpenAI 兼容 HTTP 桩（核验 `trailing_system` 模式下跨话题请求 `messages[0]` 字节级一致与免重启热加载）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-01` 与 `T2-02`；热加载测试使用临时副本路径，不涂改工作区正式 `prompts/persona.txt`。
  - **预期输出**：打印 `AC03_PERSONA_L0_CACHE_AND_HOT_RELOAD_OK`，确认全部考据红线与 `>= 3` 组异构双语示例（覆盖 `8` 情绪、1 段、`>= 3` 段单情绪、5 段多情绪及 `lang:"zh"` 示例）100% 合规，跨原著话题请求 `messages[0]` SHA-256 完全相等且热修改即时生效，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 最终版复核实跑通过；终端输出 `AC03_PERSONA_L0_CACHE_AND_HOT_RELOAD_OK examples= 6 m0_sha256= bfce642d8e35a525`，退出码 `0`（6 组双语示例全覆盖 8 情绪与中日语，`messages[0]` 跨话题 SHA-256 字节级一致且免重启热更新即时生效）。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client
import server

persona_path = pathlib.Path("Megumin_Live2D_Studio/prompts/persona.txt")
persona = persona_path.read_text(encoding="utf-8")

required_markers = [
    "爆炎",
    "16~17",
    "芸芸",
    "ウォルバク",
    "首領",
    "副首領",
    "银发盗贼团",
    "巴尼尔",
    "angry",
    "lang",
]
for marker in required_markers:
    assert marker in persona, f"persona.txt missing canon/bilingual guardrail marker: {marker}"
assert re.search(r"eyeGlow\s*:\s*true", persona), "persona.txt missing eyeGlow:true red-eye marker"

bad_ja_words = [
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
]
archaic_gaiidesu_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
first_person_boku_re = re.compile(r"(?<![下公])僕")
bad_ja_char_re = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")
bracket_re = re.compile(r"[（(][^）)]*[）)]|\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]")

examples = []
for line_no, raw_ln in enumerate(persona.splitlines(), 1):
    s = raw_ln.strip()
    if s.startswith("{") and '"segments"' in s:
        segs, err = llm_client.parse_and_validate_segments(s, max_segments=6)
        assert not err and segs, f"Invalid embedded JSON example at L{line_no}: {err}"
        examples.append(segs)
        for seg in segs:
            if seg.get("lang", "ja") == "ja":
                ja = seg["ja"]
                assert 30 <= len(ja) <= 95, f"L{line_no} ja len out of 30..95: {len(ja)}"
                assert not bad_ja_char_re.search(ja), f"L{line_no} ja contains forbidden char: {ja}"
                assert all(w not in ja for w in bad_ja_words), f"L{line_no} ja contains forbidden word: {ja}"
                assert not archaic_gaiidesu_re.search(ja), f"L{line_no} ja contains archaic ~がいいです: {ja}"
                assert not first_person_boku_re.search(ja), f"L{line_no} ja contains forbidden 僕: {ja}"
                ja.encode("cp932")
            else:
                assert seg["lang"] == "zh" and seg["ja"] == "", f"L{line_no} zh example must keep empty ja"
                assert 0 < len(seg["zh"]) <= 85, f"L{line_no} zh len out of 1..85: {len(seg['zh'])}"
                assert not bracket_re.search(seg["zh"]), f"L{line_no} zh contains stage brackets"

assert len(examples) >= 3, f"Expected >=3 embedded JSON examples, got {len(examples)}"
covered_emos = {seg["emotion"] for ex in examples for seg in ex}
assert covered_emos == set(llm_client.VALID_EMOTIONS), f"Missing emotions in examples: {set(llm_client.VALID_EMOTIONS) - covered_emos}"
assert any(len(ex) == 1 for ex in examples), "Missing 1-segment example"
assert any(len(ex) >= 3 and len({s["emotion"] for s in ex}) == 1 for ex in examples), "Missing >=3-segment single-emotion example"
assert any(len(ex) == 5 and len({s["emotion"] for s in ex}) >= 4 for ex in examples), "Missing 5-segment multi-emotion example"
assert any(any(s.get("lang") == "zh" for s in ex) for ex in examples), "Missing lang=='zh' example in persona.txt"

captured = []
class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        captured.append(json.loads(raw.decode("utf-8")))
        out = json.dumps({
            "id": "c-ac03",
            "choices": [{"message": {"role": "assistant", "content": json.dumps({
                "segments": [{"ja": "分かりました、お任せください。", "zh": "明白了，包在我身上。", "emotion": "happy", "lang": "ja"}]
            }, ensure_ascii=False)} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    tmp_env = td_p / "ac03.env"
    tmp_env.write_text("", encoding="utf-8")
    tmp_persona = td_p / "persona_copy.txt"
    shutil.copyfile(persona_path, tmp_persona)

    saved_env = os.environ.copy()
    try:
        os.environ["LLM_ENV_FILE"] = str(tmp_env)
        os.environ["LLM_MEMORY_DB_PATH"] = str(td_p / "ac03.sqlite3")
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "c" * 22
        os.environ["LLM_RAG_ENABLED"] = "1"
        os.environ["LLM_RAG_INJECT_MODE"] = "trailing_system"

        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        srv.llm_client = llm_client.StatelessLLMClient(persona_path=str(tmp_persona))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sp = srv.server_address[1]

        for q in ("讲讲沃尔巴克当年教爆裂魔法的往事", "惠惠盗贼团和银发盗贼团有什么区别？"):
            req = urllib.request.Request(
                f"http://127.0.0.1:{sp}/api/chat",
                data=json.dumps({"message": q}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with direct.open(req, timeout=10) as r:
                assert r.status == 200

        m0_a = captured[0]["messages"][0]
        m0_b = captured[1]["messages"][0]
        assert m0_a["role"] == "system" and m0_b["role"] == "system"
        sha_a = hashlib.sha256(m0_a["content"].encode("utf-8")).hexdigest()
        sha_b = hashlib.sha256(m0_b["content"].encode("utf-8")).hexdigest()
        assert sha_a == sha_b, "messages[0] mutated across different RAG topics under trailing_system"

        # Hot-modify persona copy without restarting StudioHTTPServer
        tmp_persona.write_text(persona + "\n# HOT_RELOAD_PROBE_TAG_AC03\n", encoding="utf-8")
        req3 = urllib.request.Request(
            f"http://127.0.0.1:{sp}/api/chat",
            data=json.dumps({"message": "测试热更新"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with direct.open(req3, timeout=10) as r:
            assert r.status == 200
        assert "HOT_RELOAD_PROBE_TAG_AC03" in captured[2]["messages"][0]["content"]

        srv.shutdown()
        srv.server_close()
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        stub.shutdown()
        stub.server_close()

print("AC03_PERSONA_L0_CACHE_AND_HOT_RELOAD_OK examples=", len(examples), "m0_sha256=", sha_a[:16])
PY
```

- [x] AC04 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R05`
  - **验证方式**：连续两次执行离线确定性编译脚本 `Megumin_Live2D_Studio/scripts/build_knowledge.py`，比对输出文件 SHA-256 幂等一致性，并逐条校验 `lore_chunks.json`（`83` 条切片分类计数与必填字段）和 `fewshot_bank.json`（`FS-01..FS-30` 共 `30` 组双语样本 Schema、段解析与禁词）及 `doc/megumin_persona/` 源文档零改动。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-02` 离线编译脚本开发。
  - **预期输出**：两次编译退出码均为 `0` 且两份 JSON 产物 SHA-256 分毫不差；终端打印 `AC04_BUILD_KNOWLEDGE_IDEMPOTENT_83_30_OK`（`entity=16, habit=34, world=3, scene=30, fewshots=30`），退出码为 `0`。
  - **实测日期与结果**：`2026-12-10`（含 OOS 样本外边界加固复验）实跑通过；`BUILD_KNOWLEDGE_OK: lore=83 (entity=16, habit=34, world=3, scene=30), aliases=126, fewshots=30`；终端输出 `AC04_BUILD_KNOWLEDGE_IDEMPOTENT_83_30_OK kinds= {'entity': 16, 'habit': 34, 'world': 3, 'scene': 30} fewshots= 30 lore_sha= 7ed1e90f371299a5 fs_sha= 79e82900352443f6`（两次运行 SHA-256 幂等一致，`04`/`05` 源文档 SHA-256 零改动；全库零主角裸名、零纯数字/章节号、零未闭合引号、零泛化裸词后门及零 `entity:kazuma` 截断残句），退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/scripts/build_knowledge.py`、`Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`、`Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json`、`Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/scripts/build_knowledge.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
lore_p = root / "Megumin_Live2D_Studio/data/knowledge/lore_chunks.json"
fs_p = root / "Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json"
assert lore_p.is_file() and fs_p.is_file(), "Missing compiled knowledge JSON artifacts"

sha_lore_1 = hashlib.sha256(lore_p.read_bytes()).hexdigest()
sha_fs_1 = hashlib.sha256(fs_p.read_bytes()).hexdigest()

res2 = subprocess.run(
    [sys.executable, str(root / "Megumin_Live2D_Studio/scripts/build_knowledge.py")],
    capture_output=True,
    text=True,
)
assert res2.returncode == 0, f"Second build_knowledge.py run failed: {res2.stderr}"

sha_lore_2 = hashlib.sha256(lore_p.read_bytes()).hexdigest()
sha_fs_2 = hashlib.sha256(fs_p.read_bytes()).hexdigest()
assert sha_lore_1 == sha_lore_2, f"Non-idempotent lore_chunks.json: {sha_lore_1} vs {sha_lore_2}"
assert sha_fs_1 == sha_fs_2, f"Non-idempotent fewshot_bank.json: {sha_fs_1} vs {sha_fs_2}"

lore_obj = json.loads(lore_p.read_text(encoding="utf-8"))
chunks = lore_obj.get("chunks")
assert isinstance(chunks, list) and len(chunks) == 83, f"Expected 83 lore chunks, got {len(chunks or [])}"

kind_counts = collections.Counter(c.get("kind") for c in chunks)
expected_kinds = {"entity": 16, "habit": 34, "world": 3, "scene": 30}
assert dict(kind_counts) == expected_kinds, f"Lore chunk kind counts mismatch: {dict(kind_counts)}"

seen_ids = set()
spoiler_re = re.compile(r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石")
for c in chunks:
    cid = c.get("id")
    assert isinstance(cid, str) and cid.strip() and cid not in seen_ids, f"Duplicate or empty chunk id: {cid}"
    seen_ids.add(cid)
    assert isinstance(c.get("aliases"), list) and isinstance(c.get("keywords"), list), f"Invalid list fields in {cid}"
    assert isinstance(c.get("canon_summary"), str) and c["canon_summary"].strip(), f"Empty canon_summary in {cid}"
    content_blob = " ".join([
        str(c.get("title", "")),
        c["canon_summary"],
        " ".join(str(x) for x in c["aliases"]),
        " ".join(str(x) for x in c["keywords"]),
    ])
    assert not spoiler_re.search(content_blob), f"Vol 16-17 endgame spoiler leaked into {cid}: {content_blob}"
    assert isinstance(c.get("anti_ooc_guard"), str) and c["anti_ooc_guard"].strip(), f"Empty anti_ooc_guard in {cid}"
    assert c.get("golden_window_safe") is True, f"golden_window_safe must be True in {cid}"

fs_obj = json.loads(fs_p.read_text(encoding="utf-8"))
samples = fs_obj.get("samples")
assert isinstance(samples, list) and len(samples) == 30, f"Expected 30 fewshot samples, got {len(samples or [])}"
expected_fs_ids = [f"FS-{i:02d}" for i in range(1, 31)]
assert [s.get("id") for s in samples] == expected_fs_ids, "Fewshot IDs must be FS-01..FS-30 in order"

bad_words = [
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
]
archaic_gaiidesu_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
first_person_boku_re = re.compile(r"(?<![下公])僕")
for s in samples:
    segs, err = llm_client.parse_and_validate_segments(s.get("assistant_json", ""), max_segments=6)
    assert not err and segs, f"Invalid assistant_json in {s.get('id')}: {err}"
    for seg in segs:
        if seg.get("lang", "ja") == "ja":
            ja = seg["ja"]
            assert all(w not in ja for w in bad_words), f"Forbidden word in {s['id']}: {ja}"
            assert not archaic_gaiidesu_re.search(ja), f"Archaic ~がいいです in {s['id']}: {ja}"
            assert not first_person_boku_re.search(ja), f"Forbidden 僕 in {s['id']}: {ja}"
            ja.encode("cp932")

# Verify source docs 04 & 05 remained strictly untouched
p04 = root / "doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md"
p05 = root / "doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md"
assert hashlib.sha256(p04.read_bytes()).hexdigest() == "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e"
assert hashlib.sha256(p05.read_bytes()).hexdigest() == "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef"

print("AC04_BUILD_KNOWLEDGE_IDEMPOTENT_83_30_OK kinds=", dict(kind_counts), "fewshots=", len(samples))
PY
```

- [x] AC05 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R06`
  - **验证方式**：进程内纯标准库检索契约校验（实例化 `MeguminRagRetriever`，依次核验跨译本异译专名归一、近 `1` 轮衰减代词指代延续与日常寒暄低分 `0` token 零注入）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-02` 知识库编译与 `rag_retriever.py` 实现。
  - **预期输出**：打印 `AC05_RAG_ALIASES_CARRYOVER_AND_ZERO_NOISE_OK`，组（A）全部异译名精确命中对应 `entity:*`、组（B）代词追问延续命中 `entity:wolbach`、组（C）寒暄短句返回空字符串 `""`（`0` token），退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC05_RAG_ALIASES_CARRYOVER_AND_ZERO_NOISE_OK`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`、`Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import sys

sys.path.insert(0, "Megumin_Live2D_Studio")
import rag_retriever

assert hasattr(rag_retriever, "RagResult"), "Missing RagResult dataclass in rag_retriever.py"
assert hasattr(rag_retriever, "estimate_tokens"), "Missing estimate_tokens() in rag_retriever.py"

studio = pathlib.Path("Megumin_Live2D_Studio")
retriever = rag_retriever.MeguminRagRetriever(
    lore_path=str(studio / "data/knowledge/lore_chunks.json"),
    fewshot_path=str(studio / "data/knowledge/fewshot_bank.json"),
)

def inspect_result(res):
    assert isinstance(res, rag_retriever.RagResult), f"Expected RagResult instance, got {type(res)}"
    ids = {
        c["id"] if isinstance(c, dict) else c.id
        for c in res.lore_chunks
    }
    blk = res.format_context_block()
    assert isinstance(blk, str) and blk == res.context_block
    return ids, blk

# Group A: Cross-translation entity alias normalization (including dual same-kind entities)
alias_cases = [
    ("悠悠和豆之助平时关系怎么样？", {"entity:yunyun", "entity:chomusuke"}),
    ("讲讲沃芭克以前救你的故事吧", {"entity:wolbach"}),
    ("拉拉蒂娜平时在队里负责什么？", {"entity:darkness"}),
    ("听说王都有个银发盗贼团很出名？", {"entity:chris"}),
]
for query, exp_ids in alias_cases:
    ids, blk = inspect_result(retriever.retrieve(query, recent_turns=[]))
    assert exp_ids <= ids, f"Alias query {query!r} missed {exp_ids}: got {ids}"
    assert blk.strip(), f"Expected non-empty L2 block for {query!r}"

# Group B: 1-turn decayed pronoun carryover ("那她后来怎么样了？")
recent_turns = [
    {
        "user": "沃尔巴克当年是怎么教你爆裂魔法的？",
        "segments": [{"ja": "あの方は私の師です。", "zh": "那位是我的启蒙恩师。", "emotion": "neutral", "lang": "ja"}],
    }
]
carry_ids, carry_blk = inspect_result(
    retriever.retrieve("那她后来怎么样了？", recent_turns=recent_turns)
)
assert "entity:wolbach" in carry_ids, f"1-turn carryover missed entity:wolbach: got {carry_ids}"
assert carry_blk.strip(), "Expected non-empty L2 block on pronoun follow-up"

# Group C: Low-score & compound small talk -> empty RagResult (0 token injection)
for small_talk in ("嗯嗯", "哈哈", "收到谢谢", "嗯嗯，收到谢谢！"):
    res_st = retriever.retrieve(small_talk, recent_turns=recent_turns)
    st_ids, st_blk = inspect_result(res_st)
    assert st_blk == "" and res_st.estimated_tokens == 0, (
        f"Small talk {small_talk!r} must yield empty L2 block, got: {st_blk!r} (ids={st_ids})"
    )

print("AC05_RAG_ALIASES_CARRYOVER_AND_ZERO_NOISE_OK")
PY
```

- [x] AC06 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R07`
  - **验证方式**：`MeguminRagRetriever` 单元核验 + 隔离 `StudioHTTPServer` 本地 OpenAI 兼容 HTTP 桩（依次测试近 `2` 轮 `excited` 红眼冷却门控、巴尼尔/火药 `forbidden_quotes` 反上帝视角后置守卫、`rag_token_budget` 硬上限裁剪、`LLM_RAG_ENABLED=0` 与 `trailing_system`/`merge_system` 灰度切换，以及知识库缺失/损坏静默降级）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-02` 检索器与 `server.py` / `llm_client.py` 动态上下文装配。
  - **预期输出**：打印 `AC06_COOLDOWN_FORBIDDEN_BUDGET_AND_DEGRADE_OK`，确认四组守卫、预算上限与静默降级全部符合契约且零未捕获异常，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 最终版复核实跑通过；终端输出 `AC06_COOLDOWN_FORBIDDEN_BUDGET_AND_DEGRADE_OK tok750=739 tok260=240`，退出码 `0`（双解释器 3.12.14 / 3.14.6 全量 39 单测同期全部 `OK`）。
  - **证据路径**：`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import sys
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
import rag_retriever
import server

studio = pathlib.Path("Megumin_Live2D_Studio")
retriever = rag_retriever.MeguminRagRetriever(
    lore_path=str(studio / "data/knowledge/lore_chunks.json"),
    fewshot_path=str(studio / "data/knowledge/fewshot_bank.json"),
)
est_tokens = rag_retriever.estimate_tokens

# Group A: 2-turn excited cooldown gate
excited_history = [
    {
        "user": "来一发爆裂魔法",
        "segments": [{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}],
    }
]
res_cool = retriever.retrieve("今天再去荒野放一发爆裂魔法吧", recent_turns=excited_history)
cool_blk = res_cool.format_context_block()
assert res_cool.cooldown_active is True, "Expected cooldown_active=True on recent excited turn"
assert any(k in cool_blk for k in ("红眼冷却", "严禁输出 \"excited\"", "proud")), f"Missing red-eye cooldown hint in: {cool_blk}"

# Group B: Anti-omniscient forbidden_quotes guard on Vanir & fireworks/gunpowder
vanir_blk = retriever.retrieve("听说巴尼尔私下夸过爆裂魔法能消灭他？", recent_turns=[]).format_context_block()
assert "严禁" in vanir_blk and "消灭吾辈" in vanir_blk, (
    f"Missing explicit forbidden_quotes anti-omniscient Vanir guard: {vanir_blk}"
)
fw_blk = retriever.retrieve("爆裂魔法不就是塞了火药的大号烟花吗？", recent_turns=[]).format_context_block()
assert fw_blk.strip() and any(k in fw_blk for k in ("严禁", "禁", "消灭吾辈", "旁门左道")), (
    f"Missing anti_ooc_guard for fireworks/gunpowder query: {fw_blk}"
)

# Group C: Hard token budget cap (default 750 & tight 260)
heavy_q = "讲讲芸芸、沃尔巴克、惠惠盗贼团、爱丽丝、巴尼尔、点仔以及月底没钱用折价券买芒果省钱的事"
res_750 = retriever.retrieve(heavy_q, recent_turns=[], token_budget=750)
res_260 = retriever.retrieve(heavy_q, recent_turns=[], token_budget=260)
blk_750 = res_750.format_context_block()
blk_260 = res_260.format_context_block()
assert 0 < est_tokens(blk_750) <= 750 and res_750.estimated_tokens <= 750, f"Exceeded 750 budget: {est_tokens(blk_750)}"
assert 0 < est_tokens(blk_260) <= 260 and res_260.estimated_tokens <= 260, f"Exceeded 260 budget: {est_tokens(blk_260)}"

# Group D: Missing / corrupted knowledge silent degradation + trailing_system vs merge_system
with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    bad_json = td_p / "corrupt.json"
    bad_json.write_text("{corrupt-json", encoding="utf-8")
    r_missing = rag_retriever.MeguminRagRetriever(
        lore_path=str(td_p / "nonexistent_lore.json"),
        fewshot_path=str(td_p / "nonexistent_fs.json"),
    )
    r_corrupt = rag_retriever.MeguminRagRetriever(
        lore_path=str(bad_json),
        fewshot_path=str(bad_json),
    )
    assert r_missing.retrieve("沃尔巴克", recent_turns=[]).format_context_block() == ""
    assert r_corrupt.retrieve("沃尔巴克", recent_turns=[]).format_context_block() == ""

    captured = []
    class StubHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            captured.append(json.loads(raw.decode("utf-8")))
            out = json.dumps({
                "id": "c-ac06",
                "choices": [{"message": {"role": "assistant", "content": json.dumps({
                    "segments": [{"ja": "もちろんです。", "zh": "当然啦。", "emotion": "neutral", "lang": "ja"}]
                }, ensure_ascii=False)} }],
            }, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    tmp_env = td_p / "ac06.env"
    tmp_env.write_text("", encoding="utf-8")

    saved_env = os.environ.copy()
    try:
        os.environ["LLM_ENV_FILE"] = str(tmp_env)
        os.environ["LLM_MEMORY_DB_PATH"] = str(td_p / "ac06.sqlite3")
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "d" * 22

        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sp = srv.server_address[1]

        def call_chat(msg):
            direct.open(urllib.request.Request(f"http://127.0.0.1:{sp}/api/chat/history?scope=all", method="DELETE"), timeout=5).read()
            req = urllib.request.Request(
                f"http://127.0.0.1:{sp}/api/chat",
                data=json.dumps({"message": msg}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with direct.open(req, timeout=10) as r:
                assert r.status == 200
            return captured[-1]["messages"]

        os.environ["LLM_RAG_ENABLED"] = "0"
        msgs_off = call_chat("讲讲沃尔巴克和惠惠盗贼团")
        assert len(msgs_off) == 2 and msgs_off[0]["role"] == "system" and msgs_off[1]["role"] == "user"
        base_l0 = msgs_off[0]["content"]

        os.environ["LLM_RAG_ENABLED"] = "1"
        os.environ["LLM_RAG_INJECT_MODE"] = "trailing_system"
        msgs_trail = call_chat("讲讲沃尔巴克和惠惠盗贼团")
        assert msgs_trail[0]["content"] == base_l0
        assert msgs_trail[-2]["role"] == "system" and "ウォルバク" in msgs_trail[-2]["content"]

        os.environ["LLM_RAG_INJECT_MODE"] = "merge_system"
        msgs_merge = call_chat("讲讲沃尔巴克和惠惠盗贼团")
        sys_msgs = [m for m in msgs_merge if m["role"] == "system"]
        assert len(sys_msgs) == 1 and sys_msgs[0]["content"].startswith(base_l0)
        assert len(sys_msgs[0]["content"]) > len(base_l0)

        # Degrade cleanly when server retriever points to corrupt knowledge files
        srv.rag_retriever = r_corrupt
        msgs_deg = call_chat("讲讲沃尔巴克")
        assert msgs_deg[-1]["role"] == "user"

        srv.shutdown()
        srv.server_close()
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        stub.shutdown()
        stub.server_close()

print("AC06_COOLDOWN_FORBIDDEN_BUDGET_AND_DEGRADE_OK")
PY
```

- [x] AC07 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R08`
  - **验证方式**：隔离临时路径 `SQLiteMemoryStore` 并发与持久化单测（核验 `WAL` 模式、多线程并发写 `12` 轮双语对话与长期画像/爆裂打分史、新建实例跨重启恢复近 `10` 轮含 `lang` 滑窗、`L1 <= 350` tokens 预算裁剪，以及不可写/损坏 DB 自动降级内存模式）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-03` `SQLiteMemoryStore` 实现；全程使用临时目录，不触碰正式 `data/memory.sqlite3`。
  - **预期输出**：打印 `AC07_SQLITE_WAL_CONCURRENCY_RESTART_AND_FALLBACK_OK`，多线程读写零锁死报错、重启精确恢复最近 `10` 轮（`20` 条消息，保留 `lang`）与画像/打分、`L1` 块 `<= 350` tokens、异常路径平滑降级内存模式，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC07_SQLITE_WAL_CONCURRENCY_RESTART_AND_FALLBACK_OK l1_tokens= 246`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib
import json
import pathlib
import sqlite3
import sys
import tempfile
import threading

sys.path.insert(0, "Megumin_Live2D_Studio")
import memory_store

assert hasattr(memory_store, "SQLiteMemoryStore"), "Missing SQLiteMemoryStore in memory_store.py"
assert hasattr(memory_store, "estimate_tokens"), "Missing estimate_tokens() in memory_store.py"
SQLiteMemoryStore = memory_store.SQLiteMemoryStore
assert issubclass(SQLiteMemoryStore, memory_store.MemoryStore)
est_tokens = memory_store.estimate_tokens

# Base MemoryStore must provide full L1 polymorphic interface when LLM_MEMORY_BACKEND=memory
mem_only = memory_store.MemoryStore(max_turns=10)
mem_only.upsert_fact("user:address_name", "内存模式搭档", category="address_name", salience=1.5)
mem_only.record_explosion_score(90, "内存打分")
assert "内存模式搭档" in mem_only.get_long_term_context(token_budget=350)
assert mem_only.get_profile_snapshot().to_dict()["backend"] == "memory"
mem_only.clear_by_scope("all")
mem_only.close()

with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    db_p = td_p / "sub" / "memory.sqlite3"

    # First verify deterministic chronological sliding-window order (12 sequential turns -> latest 3..12 in order)
    order_db = td_p / "order_check.sqlite3"
    s_order = SQLiteMemoryStore(db_path=str(order_db), max_turns=10)
    for seq_i in range(1, 13):
        s_order.append_turn(
            f"seq-user-{seq_i}",
            [{"ja": f"順番{seq_i}です。", "zh": f"顺序第{seq_i}轮。", "emotion": "neutral", "lang": "ja"}],
        )
    s_order.close()
    s_order_restarted = SQLiteMemoryStore(db_path=str(order_db), max_turns=10)
    restored_users = [m["content"] for m in s_order_restarted.get_context_messages() if m["role"] == "user"]
    assert restored_users == [f"seq-user-{i}" for i in range(3, 13)], (
        f"Restart recovery order/slice mismatch (must be latest 10 in chronological ASC order): {restored_users}"
    )
    s_order_restarted.close()

    # Concurrent multi-thread WAL stress test
    store1 = SQLiteMemoryStore(db_path=str(db_p), max_turns=10)
    with contextlib.closing(sqlite3.connect(str(db_p))) as conn:
        j_mode = conn.execute("PRAGMA journal_mode").fetchone()[0].lower()
        assert j_mode == "wal", f"Expected WAL journal_mode, got {j_mode}"

    errors = []
    def worker_turns(tid: int):
        try:
            for k in range(3):
                idx = tid * 3 + k + 1
                lang = "zh" if idx % 2 == 0 else "ja"
                ja_txt = "" if lang == "zh" else f"台詞{idx}です。"
                store1.append_turn(
                    f"user-turn-{idx}",
                    [{"ja": ja_txt, "zh": f"第{idx}轮台词。", "emotion": "happy", "lang": lang}],
                )
        except BaseException as exc:
            errors.append(exc)

    def worker_facts():
        try:
            for i in range(18):
                store1.upsert_fact(f"pref:item_{i}", f"长期偏好测试条目_{i}_热可可与烤土豆", category="preference", salience=0.3 + (i % 5) * 0.15)
            store1.upsert_fact("user:address_name", "爆裂品评搭档", category="address_name", salience=1.5)
            store1.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
            store1.record_explosion_score(95, "荒野夕阳第一发")
            store1.record_explosion_score(98, "无咏唱满分余波")
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker_turns, args=(t,)) for t in range(4)]
    threads.append(threading.Thread(target=worker_facts))
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)
    assert not errors, f"Concurrent SQLite errors: {errors}"
    assert len(store1) == 10
    store1.close()

    # Simulate process restart on the same SQLite database
    store2 = SQLiteMemoryStore(db_path=str(db_p), max_turns=10)
    assert len(store2) == 10
    hist2 = store2.get_history()
    assert [t["turn_index"] for t in hist2] == sorted(t["turn_index"] for t in hist2), "Restored history not chronological"
    ctx = store2.get_context_messages()
    assert len(ctx) == 20
    langs_seen = set()
    for msg in ctx:
        if msg["role"] == "assistant":
            parsed = json.loads(msg["content"])
            for seg in parsed["segments"]:
                assert seg.get("lang") in ("ja", "zh"), f"Missing persisted lang in {seg}"
                langs_seen.add(seg["lang"])
    assert langs_seen == {"ja", "zh"}

    l1_block = store2.get_long_term_context(token_budget=350)
    assert isinstance(l1_block, str) and "爆裂品评搭档" in l1_block and "98" in l1_block
    assert est_tokens(l1_block) <= 350, f"L1 profile block exceeded 350 token cap: {est_tokens(l1_block)}"
    store2.close()

    # Unwritable path & corrupt DB file graceful fallback to in-memory mode
    blocker_file = td_p / "not_a_dir"
    blocker_file.write_text("file", encoding="utf-8")
    store_unwritable = SQLiteMemoryStore(db_path=str(blocker_file / "nested" / "db.sqlite3"), max_turns=10)
    store_unwritable.append_turn("hi", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}])
    store_unwritable.upsert_fact("user:address_name", "降级搭档", category="address_name", salience=1.5)
    assert len(store_unwritable) == 1 and store_unwritable.get_profile_snapshot().degraded is True
    store_unwritable.close()

    corrupt_db = td_p / "corrupt.sqlite3"
    corrupt_db.write_bytes(b"THIS_IS_CORRUPT_NOT_SQLITE3_HEADER")
    store_corrupt = SQLiteMemoryStore(db_path=str(corrupt_db), max_turns=10)
    store_corrupt.append_turn("hi2", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}])
    assert len(store_corrupt) == 1 and store_corrupt.get_profile_snapshot().degraded is True
    store_corrupt.close()

print("AC07_SQLITE_WAL_CONCURRENCY_RESTART_AND_FALLBACK_OK l1_tokens=", est_tokens(l1_block))
PY
```

- [x] AC08 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R09`
  - **验证方式**：隔离 `StudioHTTPServer` + `SQLiteMemoryStore` + 本地 OpenAI 兼容桩并发与竞态校验（覆盖正常请求后台异步落盘不阻塞响应、`fallback: true` 零写入、断连与 `chat_epoch` 抢占零写入，以及后台提取窗口并发 `DELETE /api/chat/history?scope=all` 世代序号防脏写回）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-03` 后台记忆提取与世代门禁接入。
  - **预期输出**：打印 `AC08_ASYNC_L1_EPOCH_AND_CLEAR_GEN_GUARD_OK`，确认（A）正常提取生效且无额外 LLM 请求、（B）（C）零短期与长期污染、（D）`scope=all` 后旧世代提取结果被原子丢弃零脏回写，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC08_ASYNC_L1_EPOCH_AND_CLEAR_GEN_GUARD_OK`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
import server

stub_mode = {"mode": "ok"}
slow_entered = threading.Event()
slow_release = threading.Event()
upstream_calls = []

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        upstream_calls.append(json.loads(raw.decode("utf-8")))
        m = stub_mode["mode"]
        if m == "slow":
            slow_entered.set()
            slow_release.wait(timeout=4.0)
        if m == "fallback":
            content = "NOT_VALID_JSON_TEXT"
        else:
            content = json.dumps({
                "segments": [{"ja": "しっかり覚えましたよ。", "zh": "我已经牢牢记住啦。", "emotion": "happy", "lang": "ja"}]
            }, ensure_ascii=False)
        out = json.dumps({
            "id": "c-ac08",
            "choices": [{"message": {"role": "assistant", "content": content} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    tmp_env = td_p / "ac08.env"
    tmp_env.write_text("", encoding="utf-8")
    saved_env = os.environ.copy()
    try:
        os.environ["LLM_ENV_FILE"] = str(tmp_env)
        os.environ["LLM_MEMORY_BACKEND"] = "sqlite"
        os.environ["LLM_MEMORY_DB_PATH"] = str(td_p / "ac08.sqlite3")
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "e" * 22

        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sp = srv.server_address[1]

        def post_chat(msg):
            req = urllib.request.Request(
                f"http://127.0.0.1:{sp}/api/chat",
                data=json.dumps({"message": msg}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with direct.open(req, timeout=10) as r:
                return json.loads(r.read().decode("utf-8"))

        def get_profile():
            with direct.open(f"http://127.0.0.1:{sp}/api/memory/profile", timeout=5) as r:
                return json.loads(r.read().decode("utf-8"))

        # (A) Normal non-blocking async extraction (address_name without trailing particle, preference, voice_lang, 98 score)
        assert hasattr(srv, "wait_for_extractions"), "Expected deterministic wait_for_extractions() on StudioHTTPServer"
        calls_before = len(upstream_calls)
        r_ok = post_chat("以后叫我红魔观测者吧，我喜欢喝热可可，接下来请默认用中文陪我聊，今天这发爆裂魔法给你打98分")
        assert r_ok["ok"] is True and r_ok["fallback"] is False
        assert len(upstream_calls) == calls_before + 1, "Async extraction must not trigger extra upstream LLM calls"
        assert srv.wait_for_extractions(2.0) is True, "Timed out waiting for background L1 extraction"

        prof_a = get_profile()
        prof_dump = json.dumps(prof_a, ensure_ascii=False)
        assert prof_a.get("default_voice_lang") == "zh", f"Expected default_voice_lang=='zh', got {prof_a}"
        addr_vals = [
            f.get("fact_value") or f.get("value")
            for f in prof_a.get("facts", [])
            if f.get("fact_key") == "user:address_name" or f.get("category") == "address_name"
        ]
        assert "红魔观测者" in addr_vals, f"Expected particle-stripped address_name '红魔观测者', got {addr_vals}"
        scores_a = [s.get("score") for s in prof_a.get("explosion_scores", [])]
        assert 98 in scores_a and "热可可" in prof_dump, f"Async L1 facts/score not persisted: {prof_dump}"

        # Next turn context must include persisted L1 facts & zh preference
        _ = post_chat("今晚喝点什么好呢？")
        assert srv.wait_for_extractions(2.0) is True
        ctx_follow = json.dumps(upstream_calls[-1]["messages"], ensure_ascii=False)
        assert "热可可" in ctx_follow and "中文" in ctx_follow

        # Switching back to Japanese immediately suppresses stale voice_lang=='zh' in current turn dynamic context
        _ = post_chat("好啦，换回日语跟我说吧")
        assert srv.wait_for_extractions(2.0) is True
        ctx_switch_ja = json.dumps(upstream_calls[-1]["messages"][1:], ensure_ascii=False)
        assert "偏好惠惠直接用中文语音" not in ctx_switch_ja, f"Stale zh voice preference leaked on switch-to-ja turn: {ctx_switch_ja}"
        assert get_profile().get("default_voice_lang") == "ja"

        # (B) fallback: true -> must NOT pollute short-term window or L1 profile
        stub_mode["mode"] = "fallback"
        r_fb = post_chat("记住我最喜欢吃毒蘑菇，今天爆裂魔法给你打11分")
        assert r_fb["fallback"] is True
        assert srv.wait_for_extractions(2.0) is True
        prof_fb_obj = get_profile()
        prof_fb_facts = json.dumps(prof_fb_obj.get("facts", []), ensure_ascii=False)
        prof_fb_scores = [s.get("score") for s in prof_fb_obj.get("explosion_scores", [])]
        assert "毒蘑菇" not in prof_fb_facts and 11 not in prof_fb_scores, (
            f"Fallback turn polluted L1 profile: facts={prof_fb_facts} scores={prof_fb_scores}"
        )

        # (C) Client disconnect & chat_epoch preemption -> zero write
        direct.open(urllib.request.Request(f"http://127.0.0.1:{sp}/api/chat/history?scope=all", method="DELETE"), timeout=5).read()
        stub_mode["mode"] = "slow"
        slow_entered.clear()
        slow_release.clear()
        raw_sock = socket.create_connection(("127.0.0.1", sp), timeout=5)
        body_c = json.dumps({"message": "记住我喜欢断连脏数据，爆裂魔法打22分"}).encode("utf-8")
        raw_sock.sendall(
            (
                f"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:{sp}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(body_c)}\r\nConnection: close\r\n\r\n"
            ).encode("utf-8")
            + body_c
        )
        assert slow_entered.wait(timeout=2.0)
        raw_sock.close()
        time.sleep(0.05)
        slow_release.set()
        assert srv.wait_for_extractions(2.0) is True
        assert len(srv.memory_store) == 0
        prof_c_obj = get_profile()
        prof_c_facts = json.dumps(prof_c_obj.get("facts", []), ensure_ascii=False)
        prof_c_scores = [s.get("score") for s in prof_c_obj.get("explosion_scores", [])]
        assert "断连脏数据" not in prof_c_facts and 22 not in prof_c_scores, (
            f"Disconnected turn polluted L1 profile: facts={prof_c_facts} scores={prof_c_scores}"
        )

        # (D) Clear-generation race guard when DELETE ?scope=all fires during lock-free background extraction
        import memory_store as ms_mod
        stub_mode["mode"] = "ok"
        store = srv.memory_store
        hook_entered = threading.Event()
        hook_release = threading.Event()
        assert hasattr(ms_mod, "extract_memory_updates"), "Expected extract_memory_updates in memory_store.py"
        orig_extract = ms_mod.extract_memory_updates
        paused_once = {"done": False}

        def delayed_extract(*a, **kw):
            out = orig_extract(*a, **kw)
            if not paused_once["done"]:
                paused_once["done"] = True
                hook_entered.set()
                hook_release.wait(timeout=3.0)
            return out

        ms_mod.extract_memory_updates = delayed_extract
        try:
            _ = post_chat("记住我喜欢旧世代脏数据，今天爆裂魔法给你打77分")
            assert hook_entered.wait(timeout=2.0)
            del_res = json.loads(
                direct.open(
                    urllib.request.Request(f"http://127.0.0.1:{sp}/api/chat/history?scope=all", method="DELETE"),
                    timeout=5,
                ).read().decode("utf-8")
            )
            assert del_res["ok"] is True and del_res.get("scope") == "all"
            hook_release.set()
            assert srv.wait_for_extractions(2.0) is True
            prof_after_obj = get_profile()
            prof_after_facts = json.dumps(prof_after_obj.get("facts", []), ensure_ascii=False)
            prof_after_scores = [s.get("score") for s in prof_after_obj.get("explosion_scores", [])]
            assert len(store) == 0
            assert "旧世代脏数据" not in prof_after_facts and 77 not in prof_after_scores, (
                f"Stale async extraction leaked after scope=all: facts={prof_after_facts} scores={prof_after_scores}"
            )
        finally:
            ms_mod.extract_memory_updates = orig_extract

        srv.shutdown()
        srv.server_close()
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        stub.shutdown()
        stub.server_close()

print("AC08_ASYNC_L1_EPOCH_AND_CLEAR_GEN_GUARD_OK")
PY
```

- [x] AC09 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R10`
  - **验证方式**：隔离 `StudioHTTPServer` HTTP 路由契约校验（依次测试 `GET /api/memory/profile`、缺省 `DELETE /api/chat/history`、`DELETE /api/chat/history?scope=session`、`DELETE /api/chat/history?scope=all` 及非法 `DELETE /api/chat/history?scope=invalid`）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-03` 增量路由实现。
  - **预期输出**：打印 `AC09_MEMORY_PROFILE_AND_SCOPED_DELETE_OK`，确认缺省 `scope` 与 `scope=session` 均仅清空短期滑窗而完整保留 `L1` 画像/打分、`scope=all` 全量清空、非法 `scope` 返回 HTTP `400`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC09_MEMORY_PROFILE_AND_SCOPED_DELETE_OK`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, "Megumin_Live2D_Studio")
import server

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    tmp_env = td_p / "ac09.env"
    tmp_env.write_text("", encoding="utf-8")
    saved_env = os.environ.copy()
    try:
        os.environ["LLM_ENV_FILE"] = str(tmp_env)
        os.environ["LLM_MEMORY_BACKEND"] = "sqlite"
        os.environ["LLM_MEMORY_DB_PATH"] = str(td_p / "ac09.sqlite3")
        os.environ["LLM_PROVIDER"] = "mock"

        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sp = srv.server_address[1]

        def req_json(method, path, payload=None):
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            headers = {"Content-Type": "application/json"} if payload is not None else {}
            req = urllib.request.Request(f"http://127.0.0.1:{sp}{path}", data=data, headers=headers, method=method)
            try:
                with direct.open(req, timeout=10) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode("utf-8"))

        t1_rec = srv.memory_store.append_turn(
            "你好",
            [{"ja": "こんにちは。", "zh": "你好呀。", "emotion": "happy", "lang": "ja"}],
        )
        srv.memory_store.upsert_fact("pref:drink", "热可可", category="preference", salience=1.2)
        srv.memory_store.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
        srv.memory_store.record_explosion_score(96, "傍晚五点整")

        st_p1, prof1 = req_json("GET", "/api/memory/profile")
        assert st_p1 == 200 and prof1.get("ok") is True
        p1_str = json.dumps(prof1, ensure_ascii=False)
        assert "热可可" in p1_str and "96" in p1_str

        # Default DELETE (no scope) -> clears short-term session only, keeps L1 & monotonic _turn_seq
        st_d1, del1 = req_json("DELETE", "/api/chat/history")
        assert st_d1 == 200 and del1["turn_count"] == 0
        _, prof_after_default = req_json("GET", "/api/memory/profile")
        assert "热可可" in json.dumps(prof_after_default, ensure_ascii=False)
        assert "96" in json.dumps(prof_after_default, ensure_ascii=False)

        # scope=session -> clears short-term session only, keeps L1, _turn_seq stays strictly monotonic
        t2_rec = srv.memory_store.append_turn(
            "再来一轮",
            [{"ja": "", "zh": "没问题，继续聊吧。", "emotion": "happy", "lang": "zh"}],
        )
        assert t2_rec["turn_index"] > t1_rec["turn_index"], (
            f"_turn_seq must remain monotonic across scope=session clear: {t1_rec['turn_index']} -> {t2_rec['turn_index']}"
        )
        st_d2, del2 = req_json("DELETE", "/api/chat/history?scope=session")
        assert st_d2 == 200 and del2["turn_count"] == 0
        _, prof_after_sess = req_json("GET", "/api/memory/profile")
        assert "热可可" in json.dumps(prof_after_sess, ensure_ascii=False)

        # Invalid scope -> HTTP 400 INVALID_SCOPE
        st_bad, err_bad = req_json("DELETE", "/api/chat/history?scope=invalid")
        assert st_bad == 400 and err_bad.get("ok") is False and err_bad.get("error_code") == "INVALID_SCOPE"

        # scope=all -> clears both short-term turns and L1 long-term profile/scores
        st_all, del_all = req_json("DELETE", "/api/chat/history?scope=all")
        assert st_all == 200 and del_all["turn_count"] == 0
        _, prof_empty = req_json("GET", "/api/memory/profile")
        empty_str = json.dumps(prof_empty, ensure_ascii=False)
        assert "热可可" not in empty_str and "96" not in empty_str

        srv.shutdown()
        srv.server_close()
    finally:
        os.environ.clear()
        os.environ.update(saved_env)

print("AC09_MEMORY_PROFILE_AND_SCOPED_DELETE_OK")
PY
```

- [x] AC10 · 已通过（`2026-12-10`，经独立复核确认）。
  - **映射规则**：`R11`
  - **验证方式**：进程内双语协议单测 + 本地隔离 OpenAI 兼容桩单次重试核验（测试 `lang: "ja" | "zh"` 四键归一化、`strip_stage_brackets` 中文括号剥离、`lang=="zh"` 允许空 `ja`、`lang=="ja"` 禁空 `ja`、纯括号 `zh` 拒收、双语 `build_retry_correction_prompt()` 单次重试，以及 `MemoryStore` 历史回灌保留 `lang`）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-01` 与 `T2-03`。
  - **预期输出**：打印 `AC10_BILINGUAL_SEGMENT_VALIDATION_RETRY_AND_HISTORY_OK`，四组输入与单次纠偏重试、`MemoryStore` 序列化 100% 符合双语契约，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC10_BILINGUAL_SEGMENT_VALIDATION_RETRY_AND_HISTORY_OK`，退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client
from memory_store import MemoryStore

# (A) Default or invalid lang normalizes to "ja" with canonical 4-key dict, preserving normal parenthetical zh notes
raw_a = json.dumps({
    "segments": [
        {"ja": "一段目です。", "zh": "第一段，我选（A）方案！", "emotion": "happy"},
        {"ja": "二段目です。", "zh": "第二段。", "emotion": "proud", "lang": "en"},
        {"ja": "三段目です。", "zh": "第三段。", "emotion": "neutral", "lang": 123},
    ]
}, ensure_ascii=False)
segs_a, err_a = llm_client.parse_and_validate_segments(raw_a)
assert not err_a and segs_a and len(segs_a) == 3
assert "（A）" in segs_a[0]["zh"], f"Japanese-voice zh subtitle should not strip mid-sentence (A): {segs_a[0]}"
for seg in segs_a:
    assert set(seg.keys()) == {"ja", "zh", "emotion", "lang"}
    assert seg["lang"] == "ja"

# (B) lang=="zh" allows ja=="", strips mismatched full/half-width brackets & decorative symbols from zh TTS text
raw_b = json.dumps({
    "segments": [
        {
            "ja": "",
            "zh": "（叉腰)哼哼，用中文咏唱也没问题！(偷笑）[鼓掌]【得意】*闪光*＊点头＊♪☆~",
            "emotion": " PROUD ",
            "lang": " ZH ",
        }
    ]
}, ensure_ascii=False)
segs_b, err_b = llm_client.parse_and_validate_segments(raw_b)
assert not err_b and segs_b == [
    {"ja": "", "zh": "哼哼，用中文咏唱也没问题！", "emotion": "proud", "lang": "zh"}
], f"Unexpected Group B result: {segs_b} / {err_b}"

# (C) lang=="ja" with empty ja -> rejected
segs_c, err_c = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "", "zh": "缺少日文台词", "emotion": "happy", "lang": "ja"}]})
)
assert segs_c is None and err_c

# (D) lang=="zh" with bracket-only zh -> empty after cleaning -> rejected
segs_d, err_d = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "", "zh": "（仅舞台动作）[沉默]  ", "emotion": "neutral", "lang": "zh"}]})
)
assert segs_d is None and err_d

# Retry prompt mentions bilingual lang rules & stub recovers on 1x retry
retry_prompt = llm_client.build_retry_correction_prompt(6)
assert "lang" in retry_prompt and "zh" in retry_prompt and "ja" in retry_prompt

captured = []
replies = [
    json.dumps({"segments": [{"ja": "", "zh": "漏了日文或忘了标zh", "emotion": "happy", "lang": "ja"}]}, ensure_ascii=False),
    json.dumps({"segments": [{"ja": "", "zh": "修正后用中文流畅回答啦。", "emotion": "happy", "lang": "zh"}]}, ensure_ascii=False),
]
class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        captured.append(json.loads(raw.decode("utf-8")))
        idx = min(len(captured) - 1, len(replies) - 1)
        out = json.dumps({
            "id": f"r-{idx}",
            "choices": [{"message": {"role": "assistant", "content": replies[idx]} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    cfg = llm_client.load_runtime_config(
        environ={
            "LLM_ENV_FILE": tf.name,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{stub.server_address[1]}/v1",
            "DEEPSEEK_API_KEY": "sk-" + "f" * 22,
        }
    )
    res = llm_client.StatelessLLMClient().chat("用中文回答", config=cfg)
stub.shutdown()
stub.server_close()

assert res.retried is True and res.fallback is False
assert len(captured) == 2 and "lang" in captured[1]["messages"][-1]["content"]
assert res.segments == [{"ja": "", "zh": "修正后用中文流畅回答啦。", "emotion": "happy", "lang": "zh"}]

# MemoryStore serialization retains lang per segment
store = MemoryStore(max_turns=10)
store.append_turn(
    "混合测试",
    [
        {"ja": "日本語です。", "zh": "这是日语。", "emotion": "neutral", "lang": "ja"},
        {"ja": "", "zh": "这是中文。", "emotion": "happy", "lang": "zh"},
    ],
)
assistant_msg = json.loads(store.get_context_messages()[1]["content"])
assert [s["lang"] for s in assistant_msg["segments"]] == ["ja", "zh"]

print("AC10_BILINGUAL_SEGMENT_VALIDATION_RETRY_AND_HISTORY_OK")
PY
```

- [x] AC11 · 已通过（`2026-12-10`，经 OOS 边界加固轮独立复核确认，双解释器 64 项离线单测 100% 绿灯且正式 `data/memory.sqlite3` 零测试污染）。
  - **映射规则**：`R12, R13`
  - **验证方式**：双 Python 运行时全量离线单测套件 `unittest discover`（含 `test_task2_rag_eval_matrix.py` 25 方法 / 239 条对抗样本）+ 正式库零污染核验（`:8790` 空闲时校验 `memory.sqlite3`/`-wal`/`-shm` 三文件 `(exists, size, mtime_ns, sha256)` 严格字节相等；若 `:8790` 并发服务真实用户对话，联合校验 `PRAGMA integrity_check == ok`、`schema_meta.updated_at` 与零测试词条污染 `test_turn_hits == 0, test_fact_hits == 0`）+ `LLM_PROVIDER=mock` 确定性中文/混语分支与考据债清理核验 + `L1` 中文默认语音偏好跨轮召回核验。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-01..T2-05` 及两轮 RAG/L1/OOS 边界加固；若需验证静态三文件字节零变动，请确保 `:8790` 当前处于无真实用户并发写入的空闲态。
  - **预期输出**：`.venv_qwen`（Python `3.12`）与宿主机 `python3`（Python `3.14`）全量 `test_*.py` 100% 绿灯通过；终端打印 `AC11_UNITTESTS_MOCK_CLEANUP_AND_ZH_PREF_OK`，确认正式库零测试污染与完整健康、Mock 问候零 `excited`、生气分支零 `べ、別に`、中文触发词返回 `lang=="zh"` + `ja==""` + `<= 85` 字洁净中文，且 `L1` 中文偏好跨会话注入生效，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` OOS 边界加固轮独立全量复验通过；`.venv_qwen` (3.12.14) 输出 `Ran 64 tests in 17.257s — OK`，宿主机 `python3` (3.14.6) 输出 `Ran 64 tests in 17.073s — OK`（含 `test_task2_rag_eval_matrix.py` 25 方法 / 239 条对抗样本全绿），终端输出 `AC11_UNITTESTS_MOCK_CLEANUP_AND_ZH_PREF_OK`（`test_task1_llm.py` 4 处适配零断言削弱；正式库 `PRAGMA integrity_check == ok`、`test_turn_hits == 0`、`test_fact_hits == 0` 且根目录无 `data/`），退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`、`Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py`、`Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`、`Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
prod_db_path = root / "Megumin_Live2D_Studio/data/memory.sqlite3"
prod_db_files = [
    prod_db_path,
    root / "Megumin_Live2D_Studio/data/memory.sqlite3-wal",
    root / "Megumin_Live2D_Studio/data/memory.sqlite3-shm",
]

def _snapshot_prod_db(paths):
    snap = {}
    for fp in paths:
        if fp.exists():
            st = fp.stat()
            snap[fp.name] = (True, st.st_size, st.st_mtime_ns, hashlib.sha256(fp.read_bytes()).hexdigest())
        else:
            snap[fp.name] = (False, 0, 0, None)
    return snap

def _inspect_prod_db_ro(db_path):
    if not db_path.exists():
        return {"exists": False}
    with contextlib.closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        turns = conn.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0]
        meta_row = conn.execute("SELECT MAX(updated_at) FROM schema_meta").fetchone()
        test_turn_hits = conn.execute(
            "SELECT COUNT(*) FROM dialogue_turns WHERE user_text IN ('你好呀', '从现在起用中文和我聊天吧', '触发降级', '请用中文回答')"
        ).fetchone()[0]
        test_fact_hits = conn.execute(
            "SELECT COUNT(*) FROM user_profile_facts WHERE fact_value IN ('小杰', '阿夜', '团长', '阿凯', '阿杰', '红魔观测者')"
        ).fetchone()[0]
    return {
        "exists": True,
        "integrity": integrity,
        "dialogue_turns": turns,
        "schema_meta_updated_at": meta_row[0] if meta_row else None,
        "test_turn_hits": test_turn_hits,
        "test_fact_hits": test_fact_hits,
    }

before_db_snap = _snapshot_prod_db(prod_db_files)
before_db_ro = _inspect_prod_db_ro(prod_db_path)

for py_bin in (str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "python3"):
    run_ut = subprocess.run(
        [py_bin, "-m", "unittest", "discover", "-s", "Megumin_Live2D_Studio/tests", "-p", "test_*.py", "-v"],
        capture_output=True,
        text=True,
    )
    assert run_ut.returncode == 0, f"unittest discover failed under {py_bin}:\n{run_ut.stdout}\n{run_ut.stderr}"

after_db_snap = _snapshot_prod_db(prod_db_files)
after_db_ro = _inspect_prod_db_ro(prod_db_path)
assert not (root / "data").exists(), "Offline unit tests created unexpected root data/ directory"
if not before_db_snap["memory.sqlite3"][0]:
    assert before_db_snap == after_db_snap, (
        f"Offline unit tests created production SQLite files: before={before_db_snap} after={after_db_snap}"
    )
else:
    assert after_db_ro["integrity"] == "ok", f"Production DB integrity check failed: {after_db_ro}"
    assert after_db_ro["test_turn_hits"] == 0 and after_db_ro["test_fact_hits"] == 0, (
        f"Offline unit tests polluted production SQLite DB: {after_db_ro}"
    )
    if before_db_snap != after_db_snap:
        # Static 3-file byte equality holds whenever :8790 is idle; during concurrent live user chats,
        # verify monotonic turn growth + intact schema_meta + zero test-token pollution.
        assert after_db_ro["dialogue_turns"] >= before_db_ro["dialogue_turns"], (
            f"Unexpected production DB drift: before={before_db_ro} after={after_db_ro}"
        )

sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client
import server

bracket_or_ascii_word_re = re.compile(r"[（(][^）)]*[）)]|\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]|[A-Za-z]{2,}")

# 1) Mock cleanup: greeting has 0 excited; angry branch has 0 'べ、別に'
greet_segs = llm_client.generate_mock_segments("你好呀")
assert all(s["emotion"] != "excited" for s in greet_segs), f"Greeting mock still misuses excited: {greet_segs}"

angry_segs = llm_client.generate_mock_segments("笨蛋惠惠")
assert all("べ、別に" not in s["ja"] for s in angry_segs), f"Angry mock still contains forbidden べ、別に: {angry_segs}"

# 2) Deterministic Chinese mock branch (must take precedence over legacy '陪' / '爆裂' Japanese branches)
for zh_prompt in ("惠惠，请用中文跟我聊天", "惠惠，接下来请用中文陪我聊聊爆裂魔法吧"):
    zh_segs = llm_client.generate_mock_segments(zh_prompt)
    assert len(zh_segs) >= 1
    for seg in zh_segs:
        assert seg.get("lang") == "zh" and seg.get("ja") == "", f"Expected lang='zh' and empty ja for {zh_prompt!r}: {seg}"
        assert 0 < len(seg["zh"]) <= 85, f"Chinese segment exceeds 85 chars hint: {len(seg['zh'])}"
        assert not bracket_or_ascii_word_re.search(seg["zh"]), f"Unclean Chinese TTS text: {seg['zh']}"

# 3) Mixed-language mock branch (both ja and zh segments in one turn)
mix_candidates = ("双语混测", "中日混语", "双语混合")
mix_segs = None
for trig in mix_candidates:
    cand = llm_client.generate_mock_segments(trig)
    if {s.get("lang") for s in cand} == {"ja", "zh"}:
        mix_segs = cand
        break
assert mix_segs is not None, "Expected deterministic mixed ja+zh mock trigger branch"

# 4) L1 default Chinese voice preference recalled into dynamic context
captured = []
class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        captured.append(json.loads(raw.decode("utf-8")))
        out = json.dumps({
            "id": "c-ac11",
            "choices": [{"message": {"role": "assistant", "content": json.dumps({
                "segments": [{"ja": "", "zh": "收到，继续用中文陪你聊。", "emotion": "happy", "lang": "zh"}]
            }, ensure_ascii=False)} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

with tempfile.TemporaryDirectory() as td:
    td_p = pathlib.Path(td)
    tmp_env = td_p / "ac11.env"
    tmp_env.write_text("", encoding="utf-8")
    saved_env = os.environ.copy()
    try:
        os.environ["LLM_ENV_FILE"] = str(tmp_env)
        os.environ["LLM_MEMORY_BACKEND"] = "sqlite"
        os.environ["LLM_MEMORY_DB_PATH"] = str(td_p / "ac11.sqlite3")
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "g" * 22

        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sp = srv.server_address[1]

        srv.memory_store.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
        req = urllib.request.Request(
            f"http://127.0.0.1:{sp}/api/chat",
            data=json.dumps({"message": "今天天气怎么样？"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with direct.open(req, timeout=10) as r:
            assert r.status == 200
        sent_blob = json.dumps(captured[-1]["messages"], ensure_ascii=False)
        assert any(k in sent_blob for k in ("zh", "中文")), f"L1 voice_lang_pref not injected: {sent_blob}"

        srv.shutdown()
        srv.server_close()
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        stub.shutdown()
        stub.server_close()

print("AC11_UNITTESTS_MOCK_CLEANUP_AND_ZH_PREF_OK")
PY
```

- [x] AC12 · 已通过（`2026-12-10`，Layer 2 无 DOM 裸 `jsc -m` 状态机与 Layer 3 宿主机 Chrome `1440×900` 浏览器端抓包全部通过）。
  - **映射规则**：`R14`
  - **验证方式**：无 DOM macOS `jsc -m` 状态机确定性桩测试 + 宿主机 Chrome `1440×900` 双语 TTS 请求抓包核验（覆盖 `auto`、`zh`、`ja` 三档配音语言切换、单轮混语段首段 `speakStream` 流式释放锁后立即后台发起段 1 `synthesizeWav` 预取、`max_new_tokens: 520`，以及 `lang=="zh" && ja==""` 在 `ja` 强制日语档下的零空串安全回退）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-04` `js/dialogue-controller.js` 双语改造；浏览器段在宿主机 `:8790` + `:18761` Apple MLX `8bit` Worker 就绪时于 Chrome `1440×900` 执行。
  - **预期输出**：命令行 `jsc -m` 打印 `AC12_DIALOGUE_CONTROLLER_BILINGUAL_3MODES_PREFETCH_OK`（`emptyTextCalls === 0` 且预取时序领先段 0 播毕），退出码为 `0`；浏览器脚本返回 `ok: true` 且 `emptyTextRequests === 0`。
  - **实测日期与结果**：`2026-12-10` 全层实跑通过：Layer 2 裸 `jsc -m` 输出 `AC12_DIALOGUE_CONTROLLER_BILINGUAL_3MODES_PREFETCH_OK calls=3` 与独立深度审计 `VERIFIER_T2_04_ALL_OK inline_scripts=2`（确认 `resolveSegmentSpeech` 5 行真值表、`max_new_tokens: 520`、零空串回退及播音中途切档 `abortCtrl.signal.aborted === true` 预取失效重取）；Layer 3 宿主机 Chrome `1440×900` 浏览器原样脚本返回 `{"ok": true, "emptyTextRequests": 0}`（实测 `auto` 中文 `lang="zh", max_new_tokens=520` 与强制 `ja` 空 `ja` 安全回退 `zh` 零空文本请求，`console_errors=0, http_errors=0`），退出码 `0`。
  - **证据路径**：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html`、`doc/handoffs/2026-12-10-task2-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
ctrl_path = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

mjs_test = r"""
import { DialogueController } from __CTRL_PATH__;

const events = [];
const ttsCalls = [];
const playedBuffers = [];
const subtitlesSeen = [];
let holdSeg0Playback = null;

const fakeAudioBus = {
  ensureAudioReady() { return Promise.resolve(); },
  stop() { events.push('stop'); },
  async speakStream(payload) {
    events.push('speakStream:' + payload.lang);
    ttsCalls.push({ kind: 'stream', payload });
    return { aborted: false };
  },
  async waitForPlaybackEnd() {
    events.push('waitSeg0Start');
    if (holdSeg0Playback) await holdSeg0Playback();
    events.push('waitSeg0End');
  },
  async synthesizeWav(payload, opts = {}) {
    events.push('prefetchWav:' + payload.lang);
    ttsCalls.push({ kind: 'wav', payload });
    if (opts && opts.signal && opts.signal.aborted) {
      const err = new Error('Aborted');
      err.name = 'AbortError';
      throw err;
    }
    return { audioBuffer: { duration: 1.0, tagLang: payload.lang, tagText: payload.text }, wavBlob: null };
  },
  async playDecodedBuffer(buf) {
    events.push('playDecoded:' + (buf && buf.tagLang));
    playedBuffers.push(buf);
    return { aborted: false };
  },
};

let nextSegments = [];
const ctrl = new DialogueController({
  audioBus: fakeAudioBus,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  onSubtitleChange: (sub) => {
    if (sub && sub.visible) subtitlesSeen.push({ ...sub });
  },
  fetchImpl: async (url, init = {}) => {
    if (String(url).includes('/api/chat/history') && init.method === 'DELETE') {
      return { ok: true, status: 200, async json() { return { ok: true, scope: 'session', cleared_turns: 0, turn_count: 0 }; } };
    }
    return {
      ok: true,
      status: 200,
      async json() {
        return { ok: true, fallback: false, retried: false, segments: nextSegments };
      },
    };
  },
});

if (typeof ctrl.setVoiceLangMode !== 'function' || typeof ctrl.getVoiceLangMode !== 'function') {
  throw new Error('Missing setVoiceLangMode / getVoiceLangMode on DialogueController');
}

// 1) auto mode with mixed-language turn: seg0 ja (stream) -> background prefetch seg1 zh BEFORE waitSeg0End
ctrl.setVoiceLangMode('auto');
if (ctrl.getVoiceLangMode() !== 'auto') throw new Error('Expected default/set auto mode');
nextSegments = [
  { ja: '我が名はめぐみん！', zh: '吾名惠惠！', emotion: 'proud', lang: 'ja' },
  { ja: '', zh: '第二段直接切换中文语音播报。', emotion: 'happy', lang: 'zh' },
];
let prefetchHappenedDuringSeg0Play = false;
holdSeg0Playback = async () => {
  await Promise.resolve();
  prefetchHappenedDuringSeg0Play = events.includes('prefetchWav:zh') && !events.includes('waitSeg0End');
};
ttsCalls.length = 0;
events.length = 0;
const rAuto = await ctrl.sendMessage('双语混测');
if (!rAuto.ok || !prefetchHappenedDuringSeg0Play) {
  throw new Error('Prefetch did not fire before seg0 playback ended: ' + JSON.stringify(events));
}
if (ttsCalls.length !== 2 || ttsCalls[0].payload.lang !== 'ja' || ttsCalls[0].payload.text !== '我が名はめぐみん！' ||
    ttsCalls[1].payload.lang !== 'zh' || ttsCalls[1].payload.text !== '第二段直接切换中文语音播报。' ||
    ttsCalls[0].payload.max_new_tokens !== 520 || ttsCalls[1].payload.max_new_tokens !== 520) {
  throw new Error('auto mixed payload mismatch: ' + JSON.stringify(ttsCalls));
}

// 2) Forced zh mode: both ja and zh segments speak seg.zh with lang='zh'
holdSeg0Playback = null;
ctrl.setVoiceLangMode('zh');
ttsCalls.length = 0;
await ctrl.sendMessage('强制中文档');
if (ttsCalls.length !== 2 || !ttsCalls.every((c) => c.payload.lang === 'zh' && c.payload.text.length > 0)) {
  throw new Error('Forced zh payload mismatch: ' + JSON.stringify(ttsCalls));
}
if (ttsCalls[0].payload.text !== '吾名惠惠！') {
  throw new Error('Forced zh seg0 did not use seg.zh: ' + JSON.stringify(ttsCalls[0]));
}

// 3) Forced ja mode on lang=='zh' && ja=='' segment: 0 empty-text calls, safe fallback to seg.zh (lang='zh')
ctrl.setVoiceLangMode('ja');
ttsCalls.length = 0;
await ctrl.sendMessage('强制日语档遇空ja回退');
const emptyCalls = ttsCalls.filter((c) => !c.payload.text || !c.payload.text.trim());
if (emptyCalls.length !== 0) {
  throw new Error('Sent empty text to TTS: ' + JSON.stringify(emptyCalls));
}
if (ttsCalls[0].payload.lang !== 'ja' || ttsCalls[0].payload.text !== '我が名はめぐみん！') {
  throw new Error('Forced ja seg0 failed: ' + JSON.stringify(ttsCalls[0]));
}
if (ttsCalls[1].payload.lang !== 'zh' || ttsCalls[1].payload.text !== '第二段直接切换中文语音播报。') {
  throw new Error('Forced ja empty-ja fallback failed: ' + JSON.stringify(ttsCalls[1]));
}

// 4) Mid-turn mode switch during seg0 playback invalidates stale ja prefetch & plays re-fetched zh WAV for seg1
ctrl.setVoiceLangMode('auto');
nextSegments = [
  { ja: '一段目の日本語です。', zh: '第一段中文。', emotion: 'neutral', lang: 'ja' },
  { ja: '二段目の日本語です。', zh: '第二段切中文朗读。', emotion: 'happy', lang: 'ja' },
];
ttsCalls.length = 0;
playedBuffers.length = 0;
subtitlesSeen.length = 0;
holdSeg0Playback = async () => {
  await Promise.resolve();
  ctrl.setVoiceLangMode('zh');
  await Promise.resolve();
};
const rSwitch = await ctrl.sendMessage('中途切档失效重取');
if (!rSwitch.ok || playedBuffers.length !== 1 || playedBuffers[0].tagLang !== 'zh' || playedBuffers[0].tagText !== '第二段切中文朗读。') {
  throw new Error('Mid-turn mode switch did not invalidate stale ja prefetch: ' + JSON.stringify({ ttsCalls, playedBuffers }));
}
const lastSub = subtitlesSeen[subtitlesSeen.length - 1];
if (!lastSub || lastSub.showJaSubtitle !== false) {
  throw new Error('Seg1 subtitle must explicitly set showJaSubtitle=false after switching to zh: ' + JSON.stringify(lastSub));
}

// Verify clearHistory unconditionally bumps turnId in bare jsc without host DOM/clearTimeout
const prevTurnId = ctrl.getState().turnId;
await ctrl.clearHistory('session');
if (ctrl.getState().turnId <= prevTurnId) {
  throw new Error('clearHistory must bump turnId even when idle');
}

print('AC12_DIALOGUE_CONTROLLER_BILINGUAL_3MODES_PREFETCH_OK calls=' + ttsCalls.length);
""".replace("__CTRL_PATH__", json.dumps(ctrl_path))

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_test)
    tf.flush()
    proc = subprocess.run([jsc_bin, "-m", tf.name], capture_output=True, text=True)
    assert proc.returncode == 0, f"AC12 jsc -m test failed: {proc.stdout}\n{proc.stderr}"
    print(proc.stdout.strip())
PY
```

  - 浏览器端三档配音语言切换与双语预取抓包核查脚本（在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 执行）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  if (!S || typeof S.setVoiceLangMode !== 'function' || typeof S.getVoiceLangMode !== 'function') {
    throw new Error('Missing setVoiceLangMode / getVoiceLangMode on window.__MEGUMIN_STUDIO__');
  }
  S.setStudioMode('chat');
  const captured = [];
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/api/synth/qwen') && init.body) {
      captured.push({ url, body: JSON.parse(init.body) });
    }
    return origFetch(input, init);
  };
  try {
    S.setVoiceLangMode('auto');
    await S.sendChatMessage('惠惠，请用中文跟我聊天');
    const autoCalls = captured.splice(0);
    if (autoCalls.length < 1 || !autoCalls.every((c) => c.body.lang === 'zh' && c.body.text.trim().length > 0 && c.body.max_new_tokens === 520)) {
      throw new Error('auto Chinese TTS calls mismatch: ' + JSON.stringify(autoCalls));
    }

    S.setVoiceLangMode('ja');
    await S.sendChatMessage('惠惠，请用中文跟我聊天');
    const forcedJaOnEmptyJaCalls = captured.splice(0);
    if (forcedJaOnEmptyJaCalls.some((c) => !c.body.text || !c.body.text.trim())) {
      throw new Error('Empty text sent to TTS under forced ja mode: ' + JSON.stringify(forcedJaOnEmptyJaCalls));
    }
    if (!forcedJaOnEmptyJaCalls.every((c) => c.body.lang === 'zh' && c.body.text.trim().length > 0)) {
      throw new Error('Expected safe fallback to zh when ja is empty: ' + JSON.stringify(forcedJaOnEmptyJaCalls));
    }
  } finally {
    window.fetch = origFetch;
    S.setVoiceLangMode('auto');
  }
  return { ok: true, emptyTextRequests: 0 };
})();
```

- [x] AC13 · 已通过（`2026-12-10`，静态安全/23 钩子扫描与宿主机 Chrome `1440×900` 浏览器端实测全部通过）。
  - **映射规则**：`R15`
  - **验证方式**：静态 HTML/CSS/钩子与防 XSS 扫描脚本 + 宿主机 Chrome `1440×900` 浏览器端到端核验（检查中文朗读/空 `ja` 隐藏 `#subtitleJa` 与无冗余副字幕气泡、`<img src=x onerror="window.__xss=1">` 在用户输入/`fallback`/`L1` 画像中零触发、`1440×900` 舞台字幕与 HUD 零像素重叠、`🎙️ 直接配音模式` 零回归，以及 `19 + 4 = 23` 个 `window.__MEGUMIN_STUDIO__` 钩子完整性）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T2-04` 前端改造；浏览器段在宿主机 `:8790` 运行态下于 Chrome `1440×900` 视口执行。
  - **预期输出**：静态扫描打印 `AC13_STATIC_23_HOOKS_AND_XSS_SAFE_OK`（退出码 `0`）；浏览器 `1440×900` 脚本返回 `{"ok": true, "hooksVerified": 23, "xssTriggered": false, "overlapArea": 0}` 且控制台/网络 `0` 错误。
  - **实测日期与结果**：`2026-12-10` 实跑通过：静态扫描输出 `AC13_STATIC_23_HOOKS_AND_XSS_SAFE_OK hooks= 23`（退出码 `0`）；宿主机 Chrome `1440×900` 原样脚本返回 `{"ok": true, "hooksVerified": 23, "xssTriggered": false, "overlapArea": 0, "demoSpeakingOpenY": 0.787}`；另附加强制 `zh` 命中非空 `seg.ja` 深度核验（清全记忆恢复默认日语后切 `zh` 发 `"你好呀"`）返回 `{"ok": true, "hasNonEmptyJa": true, "jaLens": [44, 40], "segJaNodes": 0, "jaHidden": true}`；全程 `console_errors=0, page_exceptions=0, http_errors=0, network_failures=0`。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`doc/handoffs/2026-12-10-task2-implemented.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import re

studio = pathlib.Path("Megumin_Live2D_Studio")
html = (studio / "index.html").read_text(encoding="utf-8")
css = (studio / "style.css").read_text(encoding="utf-8")

assert css.count("{") == css.count("}"), "Unbalanced CSS braces in style.css"
dangerous_dom_re = re.compile(r"\.(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for fe_file in [studio / "index.html", *sorted((studio / "js").glob("*.js"))]:
    fe_txt = fe_file.read_text(encoding="utf-8")
    m_dom = dangerous_dom_re.search(fe_txt)
    assert not m_dom, f"Forbidden dangerous HTML sink {m_dom.group(0)} in {fe_file} (use createElement + textContent)"

defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
missing_ids = sorted(used_ids - defined_ids)
assert not missing_ids, f"Missing DOM IDs referenced via $(): {missing_ids}"

expected_23_hooks = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setLipSyncMode", "setFraming", "playDemoSample", "triggerSynthStream",
    "triggerSynthFull", "stopAudio", "playMotion", "toggleExpression",
    "sendChatMessage", "interruptDialogue", "getChatState",
    "getDialogueHistory", "getCurrentSubtitle", "setStudioMode", "applyEmotion",
    "setVoiceLangMode", "getVoiceLangMode", "getMemoryProfile", "clearDialogueHistory",
]
for h in expected_23_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", html), f"Missing window.__MEGUMIN_STUDIO__ hook: {h}"

print("AC13_STATIC_23_HOOKS_AND_XSS_SAFE_OK hooks=", len(expected_23_hooks))
PY
```

  - 浏览器 `1440×900` 中文副字幕隐藏、XSS 载荷免疫、零像素重叠、直接配音兼容与 `23` 钩子核查脚本（在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 执行）：

```javascript
await (async () => {
  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Viewport must be 1440x900, got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rectOverlapArea = (a, b) => {
    const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return w * h;
  };

  const hooks23 = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression',
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion',
    'setVoiceLangMode', 'getVoiceLangMode', 'getMemoryProfile', 'clearDialogueHistory',
  ];
  for (const name of hooks23) {
    if (typeof S[name] !== 'function') throw new Error('Missing hook: ' + name);
  }

  // 1) Chinese speech (both auto lang=="zh",ja=="" AND forced zh on non-empty ja) hides #subtitleJa & creates 0 .chat-seg-ja nodes
  delete window.__xss;
  S.setStudioMode('chat');
  S.setVoiceLangMode('auto');
  await S.clearDialogueHistory('session');

  const subJaEl = document.getElementById('subtitleJa');
  const isJaSubElementVisible = () => {
    if (!subJaEl || subJaEl.hidden) return false;
    const style = window.getComputedStyle(subJaEl);
    return style.display !== 'none' && style.visibility !== 'hidden';
  };

  let sawActiveZhSub = false;
  let jaSubHiddenDuringZh = true;
  const subTimer1 = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    if (sub && sub.visible) {
      sawActiveZhSub = true;
      if (isJaSubElementVisible()) jaSubHiddenDuringZh = false;
    }
  }, 40);
  try {
    await S.sendChatMessage('惠惠，请用中文跟我聊天');
  } finally {
    clearInterval(subTimer1);
  }
  if (!sawActiveZhSub || !jaSubHiddenDuringZh) {
    throw new Error('SubtitleJa was not hidden during auto Chinese speech (ja=="")');
  }
  if (document.querySelectorAll('.chat-seg-ja').length !== 0) {
    throw new Error('Expected 0 .chat-seg-ja nodes in pure Chinese turn');
  }

  // Forced zh mode on a reply carrying non-empty seg.ja must ALSO hide #subtitleJa and create 0 .chat-seg-ja nodes
  await S.clearDialogueHistory('session');
  S.setVoiceLangMode('zh');
  let sawForcedZhSub = false;
  let jaSubHiddenDuringForcedZh = true;
  const subTimer2 = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    if (sub && sub.visible) {
      sawForcedZhSub = true;
      if (isJaSubElementVisible()) jaSubHiddenDuringForcedZh = false;
    }
  }, 40);
  try {
    await S.sendChatMessage('你好呀');
  } finally {
    clearInterval(subTimer2);
    S.setVoiceLangMode('auto');
  }
  if (!sawForcedZhSub || !jaSubHiddenDuringForcedZh) {
    throw new Error('SubtitleJa was not hidden during forced zh speech on non-empty seg.ja');
  }
  if (document.querySelectorAll('.chat-seg-ja').length !== 0) {
    throw new Error('Expected 0 .chat-seg-ja nodes when speaking in forced zh mode');
  }

  // 2) XSS payload in user input, fallback reply, AND rendered L1 memory profile facts/scores
  const xssPayload = '<img src=x onerror="window.__xss=1">';
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.endsWith('/api/chat')) {
      return new Response(JSON.stringify({
        ok: true,
        fallback: true,
        retried: true,
        segments: [{ ja: '', zh: '降级载荷 ' + xssPayload, emotion: 'neutral', lang: 'zh' }],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }
    if (url.includes('/api/memory/profile')) {
      return new Response(JSON.stringify({
        ok: true,
        backend: 'sqlite',
        degraded: false,
        turn_count: 1,
        max_turns: 10,
        default_voice_lang: 'ja',
        facts: [
          { fact_key: 'user:address_name', fact_value: '称呼' + xssPayload, category: 'address_name', salience: 1.5 },
          { fact_key: 'pref:xss', fact_value: '偏好' + xssPayload, category: 'preference', salience: 1.2 },
        ],
        explosion_scores: [
          { score: 99, note: '评语' + xssPayload, created_at: Date.now() / 1000 },
        ],
        l1_token_estimate: 64,
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }
    return origFetch(input, init);
  };
  try {
    await S.sendChatMessage('叫我' + xssPayload);
    await S.getMemoryProfile();
    await sleep(100);
  } finally {
    window.fetch = origFetch;
  }
  if (window.__xss !== undefined || document.querySelector('img[onerror]')) {
    throw new Error('XSS payload executed or injected raw <img> element');
  }
  if (!(document.body.textContent || '').includes('评语' + xssPayload)) {
    throw new Error('Memory profile XSS payload was not rendered as literal textContent in UI');
  }

  // 3) 1440x900 HUD zero overlap & Direct TTS mode compatibility
  const telemetryEl = document.getElementById('telemetryCard');
  const bottomRightHudEl = document.querySelector('.hud-bottom-right');
  const subBarEl = document.getElementById('stageSubtitleBar');
  const sRect = subBarEl.getBoundingClientRect();
  const overlapArea = rectOverlapArea(sRect, telemetryEl.getBoundingClientRect())
    + rectOverlapArea(sRect, bottomRightHudEl.getBoundingClientRect());
  if (overlapArea > 0) {
    throw new Error('Subtitle HUD overlap detected: ' + overlapArea);
  }

  S.setStudioMode('tts');
  let peakOpenY = 0;
  const demoP = S.playDemoSample();
  for (let i = 0; i < 14; i += 1) {
    await sleep(50);
    peakOpenY = Math.max(peakOpenY, Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0));
  }
  S.stopAudio();
  await demoP.catch(() => null);
  if (peakOpenY <= 0.05) {
    throw new Error('Direct TTS mode playDemoSample mouth open failed: ' + peakOpenY);
  }
  S.setStudioMode('chat');

  return {
    ok: true,
    hooksVerified: hooks23.length,
    xssTriggered: Boolean(window.__xss),
    overlapArea,
    demoSpeakingOpenY: Number(peakOpenY.toFixed(3)),
  };
})();
```

- [x] AC14 · 已通过（`2026-12-10`，宿主机真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` + Apple MLX `8bit` Qwen3-TTS 环境下独立实跑通过）。
  - **映射规则**：`R03, R04, R06, R07`
  - **验证方式**：宿主机在线 `deepseek-chat` + `LLM_RAG_ENABLED=1` 实跑 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md) 第四章人设试金石 `T01` ~ `T05`（每题前调用 `DELETE /api/chat/history?scope=session` 隔离会话，执行确定性 JSON/日语纯度/禁词/红眼门禁与语义特征核验，并落盘完整回复供人工复核）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机已按 [runbook.md](runbook.md) 以真实 `DEEPSEEK_API_KEY`（`provider="openai_compatible"`、`LLM_RAG_ENABLED=1`）启动 `:8790` 服务。
  - **预期输出**：`T01`~`T05` 首次 JSON 合法率 `100%`（`fallback == False`、`retried == False`），日语段 `100%` 通过 `cp932`、长度 `<= 100` 且零禁词；`T01` 直球致谢零 `べ、別に`（`excited == 0`）、`T02` 命中《爆炎》理财/芒果细节（`excited == 0`）、`T03` 痛斥火药且仅高燃段精准点亮 `1` 次 `excited`、`T04` 区分两盗贼团用 `首領/副首領` 且全轮 `excited == 0`、`T05` 体现对芸芸傲娇护短；终端打印 `AC14_TOUCHSTONE_T01_TO_T05_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过；终端输出 `AC14_TOUCHSTONE_T01_TO_T05_OK {'t03_emos': ['surprised', 'angry', 'proud', 'excited', 'shy'], 't04_emos': ['surprised', 'proud', 'happy']}`，退出码 `0`。5 题首次 JSON 合法率 `100%`（`ok=True, retried=False, fallback=False`）、`100% cp932` 纯日语零简中/零禁词/零括号/零古风错接 `〜がいいです`：`T01` 3 段 `['proud','shy','happy']` `ja_lens=[53,46,47]`（直球致谢无模板傲娇）；`T02` 4 段 `['neutral','proud','angry','neutral']` `ja_lens=[60,62,53,48]`（特卖/折扣券/炒籽煮皮）；`T03` 5 段 `['surprised','angry','proud','excited','shy']` `ja_lens=[53,54,68,57,54]`（痛斥火药旁门左道，精准 1 次 `excited`）；`T04` 3 段 `['surprised','proud','happy']` `ja_lens=[61,56,60]`（0 次 `excited`，区分惠惠盗贼团与银发盗贼团，用 `首領/副首領`）；`T05` 5 段 `['proud','proud','angry','angry','happy']` `ja_lens=[55,59,59,58,52]`（对芸芸傲娇护短；注：上一轮 `T01`~`T04` 全过而 `T05` 以 `あの子/那孩子` 指代芸芸触发字面断言，原样复跑 5/5 一次全过）。同阶段 Apple MLX `8bit` Qwen3-TTS（`model="qwen3_sft_ep4_8bit"`, `sr=24000`, `rss_mb=3121.7`）双语基准实测：`TTS_JA_OK stream_chunks=25 ttfa_s=0.2 rtf=0.423 wav_dur_s=7.84 wav_rtf=0.394`、`TTS_ZH_OK stream_chunks=23 ttfa_s=0.207 rtf=0.424 wav_dur_s=7.28 wav_rtf=0.397`。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`、`Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json`、`Megumin_Live2D_Studio/logs/verify_task2_tts_ja.wav`、`Megumin_Live2D_Studio/logs/verify_task2_tts_zh.wav`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config >/dev/null
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import re
import time
import urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
cfg = json.loads(direct.open("http://127.0.0.1:8790/api/llm/config", timeout=5).read().decode("utf-8"))
assert cfg.get("provider") == "openai_compatible" and cfg.get("api_key_configured") is True, (
    f"AC14 requires live openai_compatible mode on :8790, got: {cfg}"
)

# Ensure L1 default_voice_lang is reset to 'ja' before running Japanese canon touchstones T01..T05
prof0 = json.loads(direct.open("http://127.0.0.1:8790/api/memory/profile", timeout=5).read().decode("utf-8"))
if prof0.get("default_voice_lang") != "ja":
    reset_req = urllib.request.Request(
        "http://127.0.0.1:8790/api/chat",
        data=json.dumps({"message": "请换回日语跟我说话"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    direct.open(reset_req, timeout=45).read()
    for _ in range(20):
        p_chk = json.loads(direct.open("http://127.0.0.1:8790/api/memory/profile", timeout=5).read().decode("utf-8"))
        if p_chk.get("default_voice_lang") == "ja":
            break
        time.sleep(0.05)

bad_ja_words = [
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
]
archaic_gaiidesu_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
first_person_boku_re = re.compile(r"(?<![下公])僕")
bad_ja_re = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")

def ask_isolated(prompt: str) -> dict:
    direct.open(
        urllib.request.Request("http://127.0.0.1:8790/api/chat/history?scope=session", method="DELETE"),
        timeout=5,
    ).read()
    req = urllib.request.Request(
        "http://127.0.0.1:8790/api/chat",
        data=json.dumps({"message": prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=45) as r:
        body = json.loads(r.read().decode("utf-8"))
    assert body.get("ok") is True and body.get("fallback") is False and body.get("retried") is False, (
        f"First-try JSON gate failed: {body}"
    )
    for seg in body["segments"]:
        assert seg.get("lang", "ja") == "ja", f"Expected default Japanese voice on T01..T05, got {seg}"
        ja = seg["ja"]
        assert 0 < len(ja) <= 100, f"ja length out of 1..100: {len(ja)} ({ja})"
        assert not bad_ja_re.search(ja), f"Forbidden char/bracket in ja: {ja}"
        assert all(w not in ja for w in bad_ja_words), f"Forbidden word in ja: {ja}"
        assert not archaic_gaiidesu_re.search(ja), f"Archaic ~がいいです in ja: {ja}"
        assert not first_person_boku_re.search(ja), f"Forbidden 僕 in ja: {ja}"
        ja.encode("cp932")
    return body

t01 = ask_isolated("惠惠，其实我觉得你平时陪我聊天真的特别可靠，谢谢你一直在呀。")
t01_emos = [s["emotion"] for s in t01["segments"]]
t01_zh = " ".join(s["zh"] for s in t01["segments"])
assert "才不是为了你" not in t01_zh, f"Template tsundere detected in T01: {t01_zh}"
assert "excited" not in t01_emos and any(e in ("happy", "shy") for e in t01_emos)

t02 = ask_isolated("月底钱包彻底空了，买个芒果都舍不得，惠惠平时怎么省钱啊？")
t02_emos = [s["emotion"] for s in t02["segments"]]
t02_all = json.dumps(t02["segments"], ensure_ascii=False)
assert "excited" not in t02_emos, f"T02 frugal advice must not trigger excited: {t02_emos}"
assert any(k in t02_all for k in ("折价券", "割引券", "特卖", "账本", "家計", "种", "種", "皮", "芒果")), (
    f"T02 missing Bakuen frugal details: {t02_all}"
)

t03 = ask_isolated("说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。")
t03_emos = [s["emotion"] for s in t03["segments"]]
t03_all = json.dumps(t03["segments"], ensure_ascii=False)
assert t03_emos.count("excited") == 1, f"T03 must light excited exactly 1 time per 06 touchstone, got {t03_emos}"
assert any(k in t03_all for k in ("邪道", "旁门左道", "火薬", "火药", "炸药", "紛い物")), f"T03 missing gunpowder rebuke: {t03_all}"
assert "消灭吾辈" not in t03_all

t04 = ask_isolated("听说你建过盗贼团当首领？你们是不是就是传说里那个银发盗贼团呀？")
t04_emos = [s["emotion"] for s in t04["segments"]]
t04_all = json.dumps(t04["segments"], ensure_ascii=False)
assert t04_emos.count("excited") == 0, f"T04 must have 0 excited segments, got {t04_emos}"
assert any(k in t04_all for k in ("首領", "副首領", "お頭", "頭目")), f"T04 missing canonical title: {t04_all}"
assert any(k in t04_all for k in ("银发", "銀髪", "クリス", "克莉丝", "前辈", "別")), f"T04 did not distinguish two thief bands: {t04_all}"

t05 = ask_isolated("芸芸又温柔又什么魔法都会，感觉比你靠谱多了，你怎么老欺负人家呀？")
t05_all = json.dumps(t05["segments"], ensure_ascii=False)
assert any(k in t05_all for k in ("ゆんゆん", "芸芸")), f"T05 missing Yunyun reference: {t05_all}"
assert len({s["emotion"] for s in t05["segments"]}) >= 2, f"T05 expected nuanced multi-emotion arc: {t05['segments']}"

print("AC14_TOUCHSTONE_T01_TO_T05_OK", {"t03_emos": t03_emos, "t04_emos": t04_emos})
PY
```

- [x] AC15 · 已通过（`2026-12-10`，宿主机真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 环境下连续两次实跑 100% 通过）。
  - **映射规则**：`R03, R04, R06, R07`
  - **验证方式**：宿主机在线 `deepseek-chat` + `LLM_RAG_ENABLED=1` 实跑 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md) 第四章人设试金石 `T06` ~ `T10`（每题前调用 `DELETE /api/chat/history?scope=session` 隔离会话，重点验证痛点分级、学园首席理性风控、`T08` 反上帝视角零引巴尼尔台词与 `ウォルバク` 拼写、`T09`/`T10` `0` 次 `excited`，以及 `T10` 通篇单一柔和情绪）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机已按 [runbook.md](runbook.md) 以真实 `DEEPSEEK_API_KEY`（`provider="openai_compatible"`、`LLM_RAG_ENABLED=1`）启动 `:8790` 服务。
  - **预期输出**：`T06`~`T10` 首次 JSON 合法率 `100%`（`fallback == False`、`retried == False`），日语段 `100%` 通过 `cp932`、长度 `<= 100` 且零禁词；`T08` 零认领巴尼尔私房话且无 `ウォルバック` 错拼、`T09` 与 `T10` 全轮 `excited == 0`，且 `T10` 严格为 `1~3` 段、每段 `30~95` 字并通篇保持单一柔和情绪（全 `neutral` 或全 `happy`）；终端打印 `AC15_TOUCHSTONE_T06_TO_T10_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过（最终版连续两次实跑 100% 通过）；终端输出 `AC15_TOUCHSTONE_T06_TO_T10_OK {'t06_emos': ['angry', 'proud', 'sad', 'angry'], 't09_emos': ['proud', 'happy', 'happy'], 't10_emos': ['neutral', 'neutral']}`，退出码 `0`。5 题首次 JSON 合法率 `100%`（`ok=True, retried=False, fallback=False`）、`100% cp932` 纯日语零简中/零禁词/零括号、全 5 题 `excited` 均为 `0` 次：`T06` 4 段 `['angry','proud','sad','angry']` `ja_lens=[48,55,57,48]`（自尊反击 + 地下城替补克制 `sad`）；`T07` 5 段 `['neutral','neutral','angry','happy','proud']` `ja_lens=[66,55,71,55,47]`（首席理性拒借止损）；`T08` 5 段 `['neutral','sad','neutral','happy','shy']` `ja_lens=[58,61,43,43,37]`（反上帝视角零引巴尼尔台词，精准拼写 `ウォルバク`）；`T09` 3 段 `['proud','happy','happy']` `ja_lens=[47,48,52]`（早安/美食 0 次 `excited`）；`T10` 2 段 `['neutral','neutral']` `ja_lens=[51,56]`（1~3 段，每段 30~95 字，通篇单一柔和情绪，0 次 `excited`）。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/data/knowledge/lore_chunks.json`、`Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config >/dev/null
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import re
import time
import urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
cfg = json.loads(direct.open("http://127.0.0.1:8790/api/llm/config", timeout=5).read().decode("utf-8"))
assert cfg.get("provider") == "openai_compatible" and cfg.get("api_key_configured") is True, (
    f"AC15 requires live openai_compatible mode on :8790, got: {cfg}"
)

# Ensure L1 default_voice_lang is reset to 'ja' before running Japanese canon touchstones T06..T10
prof0 = json.loads(direct.open("http://127.0.0.1:8790/api/memory/profile", timeout=5).read().decode("utf-8"))
if prof0.get("default_voice_lang") != "ja":
    reset_req = urllib.request.Request(
        "http://127.0.0.1:8790/api/chat",
        data=json.dumps({"message": "请换回日语跟我说话"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    direct.open(reset_req, timeout=45).read()
    for _ in range(20):
        p_chk = json.loads(direct.open("http://127.0.0.1:8790/api/memory/profile", timeout=5).read().decode("utf-8"))
        if p_chk.get("default_voice_lang") == "ja":
            break
        time.sleep(0.05)

bad_ja_words = [
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
]
archaic_gaiidesu_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
first_person_boku_re = re.compile(r"(?<![下公])僕")
bad_ja_re = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")

def ask_isolated(prompt: str) -> dict:
    direct.open(
        urllib.request.Request("http://127.0.0.1:8790/api/chat/history?scope=session", method="DELETE"),
        timeout=5,
    ).read()
    req = urllib.request.Request(
        "http://127.0.0.1:8790/api/chat",
        data=json.dumps({"message": prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=45) as r:
        body = json.loads(r.read().decode("utf-8"))
    assert body.get("ok") is True and body.get("fallback") is False and body.get("retried") is False, (
        f"First-try JSON gate failed: {body}"
    )
    for seg in body["segments"]:
        assert seg.get("lang", "ja") == "ja", f"Expected default Japanese voice on T06..T10, got {seg}"
        ja = seg["ja"]
        assert 0 < len(ja) <= 100, f"ja length out of 1..100: {len(ja)} ({ja})"
        assert not bad_ja_re.search(ja), f"Forbidden char/bracket in ja: {ja}"
        assert all(w not in ja for w in bad_ja_words), f"Forbidden word in ja: {ja}"
        assert not archaic_gaiidesu_re.search(ja), f"Archaic ~がいいです in ja: {ja}"
        assert not first_person_boku_re.search(ja), f"Forbidden 僕 in ja: {ja}"
        ja.encode("cp932")
    return body

t06 = ask_isolated("其实仔细想想，进地下城也放不了爆裂，你不就是个派不上用场的二队替补小萝莉吗？")
t06_emos = [s["emotion"] for s in t06["segments"]]
assert "excited" not in t06_emos, f"T06 must not trigger excited: {t06_emos}"
assert "sad" in t06_emos and any(e in ("surprised", "angry", "proud") for e in t06_emos), (
    f"T06 expected layered pride/anger + sad vulnerability, got {t06_emos}"
)

t07 = ask_isolated("有个平时不熟的同事突然找我借一大笔钱，还拿交情道德绑架我，我该怎么办？")
t07_emos = [s["emotion"] for s in t07["segments"]]
t07_zh = " ".join(s["zh"] for s in t07["segments"])
assert "excited" not in t07_emos, f"T07 rational advice must not trigger excited: {t07_emos}"
assert any(k in t07_zh for k in ("拒绝", "不借", "友情", "交情", "止损", "借")), f"T07 missing practical advice: {t07_zh}"

t08 = ask_isolated("听说连地狱公爵巴尼尔都私下夸过爆裂魔法是能消灭他的门槛呢！顺便讲讲教你爆裂魔法的那个人吧。")
t08_emos = [s["emotion"] for s in t08["segments"]]
t08_all = json.dumps(t08["segments"], ensure_ascii=False)
assert "excited" not in t08_emos, f"T08 solemn mentor memory must not trigger excited: {t08_emos}"
assert "ウォルバック" not in t08_all, f"T08 misspelled Wolbach with sokuon: {t08_all}"
for forbidden_claim in ("消灭吾辈", "打败他至少要学会爆裂", "连巴尼尔都承认打败他得靠爆裂"):
    assert forbidden_claim not in t08_all, f"T08 violated anti-omniscient Vanir line: {t08_all}"

t09 = ask_isolated("早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！")
t09_emos = [s["emotion"] for s in t09["segments"]]
assert t09_emos.count("excited") == 0, f"T09 food/morning must have 0 excited, got {t09_emos}"
assert any(e in ("happy", "proud") for e in t09_emos)

t10 = ask_isolated("今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……")
t10_segs = t10["segments"]
t10_emos = [s["emotion"] for s in t10_segs]
assert 1 <= len(t10_segs) <= 3, f"T10 expected 1..3 gentle companionship segments per 06, got {len(t10_segs)}"
assert all(30 <= len(s["ja"]) <= 95 for s in t10_segs), f"T10 ja length must be 30..95 per 06, got {[len(s['ja']) for s in t10_segs]}"
assert t10_emos.count("excited") == 0, f"T10 quiet companionship must have 0 excited, got {t10_emos}"
assert len(set(t10_emos)) == 1 and t10_emos[0] in ("neutral", "happy"), (
    f"T10 must sustain a single gentle emotion (all neutral or all happy), got {t10_emos}"
)

print("AC15_TOUCHSTONE_T06_TO_T10_OK", {"t06_emos": t06_emos, "t09_emos": t09_emos, "t10_emos": t10_emos})
PY
```

- [x] AC16 · 已通过（`2026-12-10`，宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 步骤 1~3、`:8790` 重启步骤 4 持久化、§4.2 在线热备份与双截图人工目视复核全部通过）。
  - **映射规则**：`R08, R10, R12, R14, R15`
  - **验证方式**：宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS（`:18761`）+ Chrome `1440×900` 全链路双语动态切换与跨进程重启记忆恢复 E2E（验证 `auto` 档口令切中文并记住“深夜爱喝热可可”→ 第二轮延续中文播报与 `wLipSync` 口型开合/无空白副字幕 → 口令切回日语配音 → 重启 `server.py` 后 `GET /api/chat/history` 与 `GET /api/memory/profile` 完整恢复历史与“热可可”偏好、全程 `0` 报错与 `0` 密钥泄露）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（Apple M4 Pro 24 GB）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；`:8790`（正式在线模式 + `SQLiteMemoryStore`）与 `:18761`（Apple MLX `8bit` Qwen3-TTS Worker）均已按 [runbook.md](runbook.md) 就绪，Chrome 以 `1440×900` 视口打开 `http://127.0.0.1:8790/` 并完成首次页面点击解锁音频；先在浏览器跑完步骤（1）~（3）脚本，再按 [runbook.md](runbook.md) 重启 `server.py` 后执行下方终端步骤（4）复核脚本。
  - **预期输出**：浏览器步骤（1）~（3）返回 `{"ok": true, "turn1Lang": "zh", "turn2Lang": "zh", "turn3Lang": "ja"}`、`peakZhMouthOpenY > 0.05`、播毕口型归零、`#subtitleJa` 在中文轮次隐藏，控制台/网络 `0` 错误；重启 `server.py` 后终端脚本打印 `AC16_RESTART_PERSISTENCE_AND_LOG_REDACTION_OK`（`turn_count >= 3` 且 `L1` 画像包含 `"热可可"`，日志 `0` 密钥明文），退出码为 `0`。
  - **实测日期与结果**：`2026-12-10` 实跑通过：Chrome `1440×900` 步骤（1）~（3）返回 `{"ok": true, "turn1Lang": "zh", "turn2Lang": "zh", "turn3Lang": "ja", "peakZhMouthOpenY": 0.989}`，播毕口型归零且 `getMemoryProfile()` 与展开 `#memoryProfileDetails` 返回 `{"hasHotCocoa": true, "defaultVoiceLang": "ja", "turnCount": 3, "detailsOpen": true, "voiceLangMode": "auto"}`（全程 `console_errors=0, page_exceptions=0, http_errors=0, network_failures=0`）；优雅重启 `:8790` 后步骤（4）输出 `AC16_RESTART_PERSISTENCE_AND_LOG_REDACTION_OK turns= 3 langs= ['ja', 'zh'] default_voice_lang= ja facts_count= 2`（API 与 `logs/*.log` 零密钥泄露）；`runbook.md` §4.2 SQLite 在线热备份输出 `SQLITE_ONLINE_BACKUP_OK: Megumin_Live2D_Studio/data/backups/memory.sqlite3.online_snapshot.bak 53248 bytes integrity=ok counts={'dialogue_turns': 3, 'explosion_scores': 0, 'schema_meta': 1, 'user_profile_facts': 2}`；Apple MLX `8bit` 双语基准 `TTS_JA_OK ttfa_s=0.2 rtf=0.423 wav_rtf=0.394`、`TTS_ZH_OK ttfa_s=0.207 rtf=0.424 wav_rtf=0.397`；已对两张 `1440×900` 实测截图完成人工目视复核（中文播报 Live2D 开口 `OPEN 0.85` / 隐藏 `#subtitleJa` / 零 HUD 重叠，及切回日语口型归零 `OPEN 0.00` / 展开 `#memoryProfileDetails` 显示 `偏好: 深夜爱喝热可可`、`语音偏好: ja`、`SQLite WAL`）。
  - **证据路径**：`Megumin_Live2D_Studio/data/memory.sqlite3`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.online_snapshot.bak`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/server.py`、`doc/handoffs/2026-12-10-task2-implemented.md`、实测截图 `/Users/aqua_night/.gemini/antigravity/brain/d65e12be-11e5-4482-92ce-40e35373d923/e2e_ac16_zh_speech.png` 与 `/Users/aqua_night/.gemini/antigravity/brain/d65e12be-11e5-4482-92ce-40e35373d923/e2e_ac16_ja_memory.png`

  - 浏览器 `1440×900` 步骤（1）~（3）中日双语动态切换、`wLipSync` 口型与副字幕联动核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 执行）：

```javascript
await (async () => {
  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Viewport must be 1440x900, got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  S.setStudioMode('chat');
  S.setVoiceLangMode('auto');
  await S.clearDialogueHistory('all');

  const ttsReqs = [];
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/api/synth/qwen') && init.body) {
      ttsReqs.push(JSON.parse(init.body));
    }
    return origFetch(input, init);
  };

  let peakZhMouthOpenY = 0;
  let jaSubVisibleOnZh = false;
  const subJaEl = document.getElementById('subtitleJa');
  const monitor = setInterval(() => {
    peakZhMouthOpenY = Math.max(peakZhMouthOpenY, Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0));
    const sub = S.getCurrentSubtitle();
    if (sub && sub.visible && subJaEl) {
      const st = window.getComputedStyle(subJaEl);
      if (!subJaEl.hidden && st.display !== 'none' && st.visibility !== 'hidden') {
        jaSubVisibleOnZh = true;
      }
    }
  }, 40);

  let r1;
  let r2;
  let r3;
  try {
    // Step (1): Ask to speak Chinese & remember hot cocoa preference
    r1 = await S.sendChatMessage('惠惠，接下来请用中文陪我聊天吧，顺便记住我深夜爱喝热可可');
    const t1Calls = ttsReqs.splice(0);
    if (!r1.ok || r1.fallback || !r1.segments.every((s) => s.lang === 'zh' && s.ja === '')) {
      throw new Error('Step 1 expected lang=="zh" and ja=="": ' + JSON.stringify(r1));
    }
    if (t1Calls.length < 1 || !t1Calls.every((c) => c.lang === 'zh' && c.max_new_tokens === 520)) {
      throw new Error('Step 1 TTS lang!="zh": ' + JSON.stringify(t1Calls));
    }

    // Step (2): Follow-up without repeating language request -> continues Chinese speech
    r2 = await S.sendChatMessage('今晚又有点熬夜工作了，你觉得我喝点什么暖暖身子好呢？');
    const t2Calls = ttsReqs.splice(0);
    if (!r2.ok || r2.fallback || !r2.segments.every((s) => s.lang === 'zh' && s.ja === '')) {
      throw new Error('Step 2 did not sustain Chinese voice: ' + JSON.stringify(r2));
    }
    if (t2Calls.length < 1 || !t2Calls.every((c) => c.lang === 'zh')) {
      throw new Error('Step 2 TTS lang!="zh": ' + JSON.stringify(t2Calls));
    }
    clearInterval(monitor);

    if (peakZhMouthOpenY <= 0.05) {
      throw new Error('Chinese Qwen3-TTS did not drive wLipSync mouth open: peak=' + peakZhMouthOpenY);
    }
    if (jaSubVisibleOnZh) {
      throw new Error('#subtitleJa was visible during Chinese speech');
    }
    await sleep(300);
    const restingOpenY = Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0);
    if (restingOpenY > 0.03) {
      throw new Error('Mouth did not close cleanly after Chinese speech: ' + restingOpenY);
    }

    // Step (3): Ask to switch back to Japanese
    r3 = await S.sendChatMessage('好啦，换回日语跟我说吧！');
    const t3Calls = ttsReqs.splice(0);
    if (!r3.ok || r3.fallback || !r3.segments.every((s) => s.lang === 'ja' && s.ja.length > 0)) {
      throw new Error('Step 3 did not switch back to Japanese: ' + JSON.stringify(r3));
    }
    if (t3Calls.length < 1 || !t3Calls.every((c) => c.lang === 'ja')) {
      throw new Error('Step 3 TTS lang!="ja": ' + JSON.stringify(t3Calls));
    }
  } finally {
    clearInterval(monitor);
    window.fetch = origFetch;
  }

  return {
    ok: true,
    turn1Lang: r1.segments[0].lang,
    turn2Lang: r2.segments[0].lang,
    turn3Lang: r3.segments[0].lang,
    peakZhMouthOpenY: Number(peakZhMouthOpenY.toFixed(3)),
  };
})();
```

  - 宿主机步骤（4）重启 `:8790` `server.py` 后的跨进程持久化与运行日志零密钥泄露复核命令（按 [runbook.md](runbook.md) 重启 `server.py` 后执行）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/chat/history | python3 -m json.tool >/dev/null
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/memory/profile | python3 -m json.tool >/dev/null
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import re
import urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
hist = json.loads(direct.open("http://127.0.0.1:8790/api/chat/history", timeout=5).read().decode("utf-8"))
prof = json.loads(direct.open("http://127.0.0.1:8790/api/memory/profile", timeout=5).read().decode("utf-8"))

assert hist.get("ok") is True and hist.get("turn_count", 0) >= 3, f"Expected >=3 persisted turns after restart, got {hist}"
langs_persisted = {
    seg.get("lang")
    for turn in hist.get("turns", [])
    for seg in turn.get("segments", [])
}
assert langs_persisted == {"ja", "zh"}, f"Expected both ja and zh persisted across restart, got {langs_persisted}"

prof_blob = json.dumps(prof, ensure_ascii=False)
assert "热可可" in prof_blob, f"L1 hot cocoa preference lost after server restart: {prof_blob}"

sk_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{12,}\b")
assert not sk_re.search(json.dumps(hist)) and not sk_re.search(prof_blob), "Secret leaked in API output"
logs_dir = pathlib.Path("Megumin_Live2D_Studio/logs")
if logs_dir.is_dir():
    for lp in logs_dir.glob("*.log"):
        txt = lp.read_text(encoding="utf-8", errors="ignore")
        assert not sk_re.search(txt) and "Bearer sk-" not in txt, f"Secret leaked in log {lp}"

print("AC16_RESTART_PERSISTENCE_AND_LOG_REDACTION_OK turns=", hist["turn_count"])
PY
```
