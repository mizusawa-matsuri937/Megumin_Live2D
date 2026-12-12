# Task 4：00_Skill_02 爆裂虚脱语义拨乱反正、第 13 风味 exhausted 与情绪驱动动态语音响度/保调语速引擎 执行阶段

本文件按可独立复核的工程阶段拆分 Task 4 实施步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座约束见 [project-config.md](../project-config.md)，Task 3 已验收基线对照见 [doc/task3/tasks.md](../task3/tasks.md)）。截至 `2026-12-12`，Task 4 全部 `7` 个阶段（`T4-00`–`T4-06`）与 `13` 项验收标准（`AC00`–`AC12`）均已实施完成并通过独立复核与全链路真机在线验收（双 Python `3.12.14` / `3.14.6` `119/119` 离线单测、`8/8` 裸 `jsc -m`、真实 `deepseek-chat` 6/6、真实 Apple MLX `8bit` 声学实测与 Chrome `1440×900` CDP E2E），生产 `:8790`（PID `47672`）与 `:18761`（PID `74371`）已恢复正式在线态且正式 `data/memory.sqlite3` 零 E2E 污染。

- [x] T4-00 Task 4 规划五文件完整性、双向映射与多语言语法安全门禁自检（计划文件规范 / `AC00`）
  - 目标：完成并交叉核对 `doc/task4/` 五份方案与运维文档（`spec.md`、`design.md`、`tasks.md`、`checklist.md`、`runbook.md`）及项目底座文档（`README.md`、`doc/project-config.md`），确保 `spec.md` 严格仅含按序排列的五个二级标题（`目标`、`范围`、`规则`、`AC测试`、`假设`）、`R01..R12` 到 `AC01..AC12` 及实施阶段 `T4-01..T4-06` 100% 双向全覆盖无孤儿、`checklist.md` 与 `spec.md` 的 `AC00..AC12` 严格 1:1 同序且映射规则一致、`design.md` 全覆盖引用 `R01..R12`、`AC00..AC12`、`T4-00..T4-06`、全部 `19` 组 `00_*` 动作、`9` 组 `20_Expression_*` 表情、`13` 值 `VALID_FLAVORS`（含 `"exhausted"`）及三态区分标签（`已核实代码事实`、`默认设计值`、`估算值`），且 `design.md` 内嵌 `emotion_map.json` JSON 块在将 `00_Skill_02` 移出 `chant`/`excited` 并归入 `flavorRecipes.exhausted` 后仍保持 `19×9` 100% 正权重可达；五份文档全部 `bash`、`python`、`javascript`、`json`、`sql`、`mermaid` 代码块与命令式行内反引号片段 100% 通过首行显式 `cd /Users/aqua_night/codex_project/Megumin_Live2D`、回环 `curl --noproxy 127.0.0.1`、`/bin/zsh -o BANG_HIST -o NOMATCH -n` 加引号状态机、双 Python 解释器（`.venv_qwen` `3.12` 与宿主机 `python3` `3.14`）`ast.parse`/`compile`（`SyntaxWarning` 升格报错）、macOS `jsc` `checkSyntax`/`checkModuleSyntax`、`json.loads` 及 Mermaid 语法门禁；全文零模板占位符、相对链接 100% 有效、零密钥泄露、未执行业务阶段（`T4-01..T4-06`）与业务 AC（`AC01..AC12`）零提前勾选且生命周期文案严丝合缝；规划冻结期内强制锁定 `Megumin_Live2D_Studio/` `63` 个受控基线文件 SHA-256 零改动（显式跳过 `.env`、`__pycache__`、`*.pyc`、`.DS_Store`、`logs/` 与 `-wal`/`-shm`），全程锁定 `39` 处只读/历史锚点（含 `classified/`、`models/`、`Megumin_Live_Playground/worker_qwen.py`、`doc/megumin_persona/`、`doc/task1/`、`doc/task2/`、`doc/task3/` 及既有 `11` 份 `doc/handoffs/2026-12-*.md`）SHA-256 零改动，并校验追加式 `doc/handoffs/README.md` 全部历史交接行完整保留。
  - 相关文件：`doc/task4/spec.md`、`doc/task4/design.md`、`doc/task4/tasks.md`、`doc/task4/checklist.md`、`doc/task4/runbook.md`、`README.md`、`doc/project-config.md`。
  - 覆盖规则与 AC：计划文件规范 / `AC00`。
  - 当前状态：已完成（`2026-12-12` 实跑下方只读门禁退出码 `0`，终端输出 `T4_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=63 readonly_anchors=39 handoffs_rows=12 blocks={'bash': 35, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 5}`；`Megumin_Live2D_Studio/` `63` 个受控文件与 `39` 处只读/历史锚点 SHA-256 零改动，`T4-01..T4-06` 与 `AC01..AC12` 保持未勾选）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：`doc/task4/` 五份规划文档均已落盘，全程只读不改磁盘文件且绝不读取 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, hashlib, json, pathlib, re, sqlite3, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
task4_docs = [
    "doc/task4/spec.md",
    "doc/task4/design.md",
    "doc/task4/tasks.md",
    "doc/task4/checklist.md",
    "doc/task4/runbook.md",
]
all_docs = ["README.md", "doc/project-config.md", *task4_docs]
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
heredoc_any_re = re.compile(r"(<<-?['\"]?([A-Za-z0-9_]+)['\"]?[^\n]*)\n([\s\S]*?)\n[ \t]*\2(?=\s|$)")
py_c_single_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'")
py_c_double_re = re.compile(r'(?:python3|bin/python)\s+-c\s+"([^"\\]*(?:\\.[^"\\]*)*)"')
inline_cmd_re = re.compile(
    r"^(?:cd\s+/|curl\s+|python3\s+-|Megumin_Live_Playground/\.venv_qwen/bin/python\s+|\./Megumin_Live2D_Studio/start\.sh\b|afplay\s+|lsof\s+|chmod\s+|rm\s+-f\s+|cp\s+-p\s+|mv\s+|/System/Library/Frameworks/JavaScriptCore\.framework/\S+|(?:LLM_[A-Z0-9_]+=\S+\s+)+\./Megumin_Live2D_Studio/start\.sh\b)"
)

def audit_shell_lex(cmd_src: str, label: str) -> None:
    stripped = heredoc_any_re.sub(r"\1\nHEREDOC_BODY\n\2", cmd_src)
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
        if not sln or sln.startswith("#") or sln == "HEREDOC_BODY":
            continue
        if re.search(r"(?:^|[;&|]\s*)curl\s+", sln) and ("127.0.0.1" in sln or "localhost" in sln):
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
                elif ch == "!" and sln[i : i + 2] != "!=":
                    raise AssertionError(f"Unquoted BANG_HIST '!' in {label}:L{lno}: {sln}")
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
nested_py_re = re.compile(r'child_code\s*=\s*r?"""([\s\S]*?)"""')
nested_mjs_re = re.compile(r'(?:mjs_test|mjs_probe|js_probe)\s*=\s*r?"""([\s\S]*?)"""')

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

def record_py_snippet(py_src: str, label: str) -> None:
    checked_blocks["python"] += 1
    ast.parse(py_src, filename=label)
    py_batch.append((label, py_src))
    for n_idx, child_py in enumerate(nested_py_re.findall(py_src), 1):
        sub_label = f"{label}_child{n_idx}.py"
        checked_blocks["python"] += 1
        ast.parse(child_py, filename=sub_label)
        py_batch.append((sub_label, child_py))
    for mjs_idx, mjs_m in enumerate(nested_mjs_re.findall(py_src), 1):
        check_js_snippet(mjs_m, f"{label}_mjs{mjs_idx}")
        checked_blocks["js"] += 1

def check_mermaid_snippet(m_src: str, label: str) -> None:
    lines = [ln.strip() for ln in m_src.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    assert lines, f"Empty mermaid block in {label}"
    first = lines[0].split()[0]
    allowed = {"flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram", "xychart-beta"}
    assert first in allowed, f"Unsupported mermaid type {first!r} in {label}"
    assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", m_src), f"Forbidden HTML tag in mermaid block {label}"
    if first in ("flowchart", "graph"):
        node_pat = re.compile(
            r'\b[A-Za-z0-9_]+('
            r'\[(?:"[^"\n]*"|[^\]\n])+\]'
            r'|\{(?:"[^"\n]*"|[^}\n])+\}'
            r'|\((?:"[^"\n]*"|\((?:"[^"\n]*"|[^)\n])*\)|[^)\n])+\)'
            r')'
        )
        for ln in lines[1:]:
            for raw_box in node_pat.findall(ln):
                inner = raw_box[1:-1].strip()
                for l_d, r_d in (("(", ")"), ("[", "]")):
                    if inner.startswith(l_d) and inner.endswith(r_d) and len(inner) >= 4 and inner[1] == '"' and inner[-2] == '"':
                        inner = inner[1:-1].strip()
                        break
                is_quoted = len(inner) >= 2 and inner.startswith('"') and inner.endswith('"')
                if not is_quoted and any(c in inner for c in "()/:"):
                    raise AssertionError(f"Unquoted special chars in mermaid node {raw_box} in {label}")

checked_blocks = {"bash": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0, "inline_cmd": 0}
passive_langs = {"", "text", "plaintext", "markdown", "md", "css", "html"}

for rel in all_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty required doc: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"Template braces left in {rel}"
    assert not secret_sk_re.search(txt), f"Secret-like sk- token in {rel}"
    assert not secret_kv_re.search(txt), f"Non-empty API key assignment in {rel}"
    if rel in task4_docs:
        assert not ph_token_re.search(txt), f"Placeholder token found in {rel}"

    no_fence = fence_block_re.sub("", txt)
    no_code = inline_code_re.sub("", no_fence)
    for raw_target in link_re.findall(no_code):
        target = raw_target.strip().split()[0].split("#", 1)[0]
        if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        resolved = (p.parent / target).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

    if rel not in task4_docs:
        continue

    for idx, m in enumerate(fence_block_re.finditer(txt), 1):
        lang = (m.group(2) or "").strip().lower()
        body = m.group(3)
        label = f"{rel}#block{idx}({lang})"
        if lang in ("bash", "sh", "zsh"):
            active_lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            assert active_lines and active_lines[0].startswith("cd /Users/aqua_night/codex_project/Megumin_Live2D"), (
                f"Bash block must start with explicit workspace cd in {label}"
            )
            check_zsh_snippet(body, label)
            for h_idx, (_hdr, tag, hd_body) in enumerate(heredoc_any_re.findall(body), 1):
                up_tag = tag.upper()
                if "PY" in up_tag:
                    record_py_snippet(hd_body, f"{label}_{tag}{h_idx}.py")
                elif "JS" in up_tag or "MJS" in up_tag:
                    check_js_snippet(hd_body, f"{label}_{tag}{h_idx}.mjs")
                    checked_blocks["js"] += 1
            for c_idx, py_c in enumerate(py_c_single_re.findall(body), 1):
                record_py_snippet(py_c, f"{label}_pyc{c_idx}.py")
            for cd_idx, py_cd in enumerate(py_c_double_re.findall(body), 1):
                record_py_snippet(bytes(py_cd, "utf-8").decode("unicode_escape"), f"{label}_pycd{cd_idx}.py")
            checked_blocks["bash"] += 1
        elif lang in ("python", "py"):
            record_py_snippet(body, f"{label}.py")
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
        else:
            assert lang in passive_langs, f"Unchecked code fence language {lang!r} in {label}"

    for ic_idx, ic in enumerate(inline_code_re.findall(no_fence), 1):
        s_ic = ic.strip()
        if inline_cmd_re.match(s_ic):
            if s_ic.startswith("cd /Users/"):
                assert s_ic.startswith("cd /Users/aqua_night/codex_project/Megumin_Live2D"), f"Wrong inline cd in {rel}: {s_ic}"
            check_zsh_snippet(s_ic, f"{rel}#inline{ic_idx}")
            checked_blocks["inline_cmd"] += 1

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

spec_txt = (root / "doc/task4/spec.md").read_text(encoding="utf-8")
spec_no_fence = fence_block_re.sub("", spec_txt)
h2s = re.findall(r"^##\s+(.+?)\s*$", spec_no_fence, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"spec.md H2 mismatch: {h2s}"

rule_pairs = re.findall(r"^-\s+(R\d{2})\s+\[([^\]]+)\]：", spec_no_fence, flags=re.M)
expected_rules = [f"R{i:02d}" for i in range(1, 13)]
assert [r for r, _ in rule_pairs] == expected_rules, f"spec.md rule IDs mismatch: {rule_pairs}"
assert all(src.strip() for _, src in rule_pairs), "Empty rule basis in spec.md"

assert "| AC | Rule | Input | Expected result |" in spec_no_fence, "Missing canonical AC table header"
ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_no_fence, flags=re.M)
expected_acs = [f"AC{i:02d}" for i in range(0, 13)]
assert [a for a, _ in ac_rows] == expected_acs, f"spec.md AC order mismatch: {ac_rows}"
assert "计划文件规范" in ac_rows[0][1], f"AC00 Rule column mismatch: {ac_rows[0]}"

spec_ac_rule_list = {}
ac_covered_rules = set()
for aid, rcol in ac_rows[1:]:
    r_in_row = re.findall(r"R\d{2}", rcol)
    assert r_in_row and set(r_in_row) <= set(expected_rules), f"{aid} invalid rule mapping in spec.md: {rcol}"
    spec_ac_rule_list[aid] = r_in_row
    ac_covered_rules.update(r_in_row)
assert ac_covered_rules == set(expected_rules), f"Uncovered rules in AC table: {set(expected_rules) ^ ac_covered_rules}"

expected_tasks = [f"T4-{i:02d}" for i in range(0, 7)]
expected_13_flavors = [
    "default", "gentle", "smug", "serious", "doubt", "puzzle",
    "wry", "bluff", "sulk", "fierce", "flustered", "chant", "exhausted",
]
expected_19_motions = [
    "00_Wait_01", "00_Anger_01", "00_Anger_02", "00_Anger_03", "00_Appeal_01",
    "00_Cry_01", "00_Doubt_01", "00_Excite_01", "00_Happy_01", "00_Happy_02",
    "00_Pride_01", "00_Puzzle_01", "00_Sad_01", "00_Serious_01", "00_Shame_01",
    "00_Skill_01", "00_Skill_02", "00_Surprise_01", "00_Upset_01",
]
expected_9_exprs = [
    "20_Expression_Smile_01", "20_Expression_Shame_01", "20_Expression_Serious_01",
    "20_Expression_Anger_01", "20_Expression_Sad_01", "20_Expression_Puzzle_01",
    "20_Expression_Puzzle_02", "20_Expression_Upset_01", "20_Expression_Eye_01",
]

design_txt = (root / "doc/task4/design.md").read_text(encoding="utf-8")
assert set(re.findall(r"\bR\d{2}\b", design_txt)) >= set(expected_rules), "design.md missing R01..R12 citations"
assert set(re.findall(r"\bAC\d{2}\b", design_txt)) >= set(expected_acs), "design.md missing AC00..AC12 citations"
assert set(re.findall(r"\bT4-\d{2}\b", design_txt)) >= set(expected_tasks), "design.md missing T4-00..T4-06 citations"
for triad_label in ("已核实代码事实", "默认设计值", "估算值"):
    assert triad_label in design_txt, f"design.md missing triad classification: {triad_label}"
for asset_id in [*expected_19_motions, *expected_9_exprs, *expected_13_flavors]:
    assert asset_id in design_txt, f"design.md missing required asset/flavor identifier: {asset_id}"

design_json_blocks = [
    json.loads(m.group(3))
    for m in fence_block_re.finditer(design_txt)
    if (m.group(2) or "").strip().lower() == "json"
]
emap_candidates = [obj for obj in design_json_blocks if isinstance(obj, dict) and "directorPools" in obj and "flavorRecipes" in obj]
assert emap_candidates, "design.md missing emotion_map.json directorPools/flavorRecipes JSON block"
design_emap = emap_candidates[0]

for emo_key in ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
    assert emo_key in design_emap and isinstance(design_emap[emo_key], dict), f"design.md emotion_map missing {emo_key}"
    for req_k in ("label", "motion", "expression", "eyeGlow", "exprOnly"):
        assert req_k in design_emap[emo_key], f"design.md emotion_map[{emo_key}] missing {req_k}"

def _node_positive_motions(node: dict) -> set[str]:
    out = set()
    for m_item in node.get("motions") or ():
        if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
            out.add(m_item["name"])
    for sub_list in (node.get("motionsByEmotion") or {}).values():
        for m_item in sub_list or ():
            if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
                out.add(m_item["name"])
    return out

chant_recipe = (design_emap.get("flavorRecipes") or {}).get("chant") or {}
assert "00_Skill_02" not in _node_positive_motions(chant_recipe), "00_Skill_02 must be removed from flavorRecipes.chant"
for exc_tier in ("mid", "high"):
    exc_node = ((design_emap.get("directorPools") or {}).get("excited") or {}).get(exc_tier) or {}
    assert "00_Skill_02" not in _node_positive_motions(exc_node), f"00_Skill_02 must be removed from directorPools.excited.{exc_tier}"

exhausted_recipe = (design_emap.get("flavorRecipes") or {}).get("exhausted") or {}
assert "00_Skill_02" in _node_positive_motions(exhausted_recipe), "00_Skill_02 must be positive-weight in flavorRecipes.exhausted"
assert exhausted_recipe.get("eyeGlowRange") == [0.0, 0.0], f"exhausted eyeGlowRange must be [0.0, 0.0], got {exhausted_recipe.get('eyeGlowRange')}"

pos_motions, pos_exprs = set(), set()
if isinstance(design_emap.get("redEyeRule"), dict) and design_emap["redEyeRule"].get("overlay"):
    pos_exprs.add(design_emap["redEyeRule"]["overlay"])

def _collect_pool_node(node: dict) -> None:
    pos_motions.update(_node_positive_motions(node))
    for e_item in node.get("expressions") or ():
        if isinstance(e_item, dict) and isinstance(e_item.get("name"), str) and float(e_item.get("weight", 0)) > 0:
            pos_exprs.add(e_item["name"])
    for sub_list in (node.get("expressionsByEmotion") or {}).values():
        for e_item in sub_list or ():
            if isinstance(e_item, dict) and isinstance(e_item.get("name"), str) and float(e_item.get("weight", 0)) > 0:
                pos_exprs.add(e_item["name"])
    fb_expr = node.get("exprOnlyFallbackExpression")
    if isinstance(fb_expr, str) and fb_expr:
        pos_exprs.add(fb_expr)
    egr = node.get("eyeGlowRange")
    if isinstance(egr, list) and len(egr) == 2 and float(egr[1]) > 0:
        pos_exprs.add("20_Expression_Eye_01")
    for sub_egr in (node.get("eyeGlowByEmotion") or {}).values():
        if isinstance(sub_egr, list) and len(sub_egr) == 2 and float(sub_egr[1]) > 0:
            pos_exprs.add("20_Expression_Eye_01")

for emo_tiers in (design_emap.get("directorPools") or {}).values():
    if isinstance(emo_tiers, dict):
        for tier_node in emo_tiers.values():
            if isinstance(tier_node, dict):
                _collect_pool_node(tier_node)
for recipe_node in (design_emap.get("flavorRecipes") or {}).values():
    if isinstance(recipe_node, dict):
        _collect_pool_node(recipe_node)

assert pos_motions == set(expected_19_motions), f"design.md positive-weight motion reachability mismatch: {pos_motions ^ set(expected_19_motions)}"
assert pos_exprs == set(expected_9_exprs), f"design.md positive-weight expression reachability mismatch: {pos_exprs ^ set(expected_9_exprs)}"

tasks_no_fence = fence_block_re.sub("", (root / "doc/task4/tasks.md").read_text(encoding="utf-8"))
task_rows = re.findall(r"^- \[([ xX])\] (T4-\d{2})\b", tasks_no_fence, flags=re.M)
assert [t for _, t in task_rows] == expected_tasks, f"tasks.md order mismatch: {task_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T4-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules, impl_acs, t00_acs = set(), set(), set()
t00_checked = False
checked_biz_stages = []
unrun_phrase = "计划，" + "未执行"
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T4-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    status_lines = re.findall(r"^\s*-\s*当前状态：(.+)$", blk, flags=re.M)
    assert len(status_lines) == 1, f"{sid} must have exactly 1 '当前状态：' line"
    if mark == " ":
        assert unrun_phrase in status_lines[0], f"Unchecked {sid} must state {unrun_phrase!r}"
    else:
        assert unrun_phrase not in blk, f"Checked {sid} must not retain {unrun_phrase!r} anywhere in block"
    cov_lines = re.findall(r"^\s*-\s*覆盖规则与 AC：(.+)$", blk, flags=re.M)
    assert len(cov_lines) == 1, f"{sid} must have exactly 1 '覆盖规则与 AC：' line"
    cov = cov_lines[0]
    if sid == "T4-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(re.findall(r"\bR\d{2}\b", cov))
        impl_acs.update(re.findall(r"\bAC\d{2}\b", cov))

assert t00_acs == {"AC00"}, f"T4-00 AC mapping mismatch: {t00_acs}"
assert impl_rules == set(expected_rules), f"Impl stages rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"Impl stages AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_no_fence = fence_block_re.sub("", (root / "doc/task4/checklist.md").read_text(encoding="utf-8"))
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
        assert unrun_phrase in blk, f"Unchecked {aid} must contain {unrun_phrase!r}"
    else:
        assert unrun_phrase not in blk, f"Checked {aid} must not retain {unrun_phrase!r} anywhere in block"
    rule_line_m = re.search(r"(?:\*\*映射规则\*\*|映射规则)[：:]\s*([^\n]+)", blk)
    assert rule_line_m, f"checklist.md {aid} missing '映射规则' line"
    if aid == "AC00":
        ac00_checked = mark.lower() == "x"
        assert "计划文件规范" in rule_line_m.group(1), f"AC00 must map to 计划文件规范, got {rule_line_m.group(1)}"
    else:
        if mark.lower() == "x":
            checked_biz_acs.append(aid)
        chk_rlist = re.findall(r"\bR\d{2}\b", rule_line_m.group(1))
        assert chk_rlist == spec_ac_rule_list[aid], (
            f"checklist.md {aid} rule list {chk_rlist} != spec.md {spec_ac_rule_list[aid]}"
        )

studio_root = root / "Megumin_Live2D_Studio"
has_pre_task4_backup = (studio_root / "data/backups/task4_baseline/manifest.sha256.json").is_file()
if (not (t00_checked and ac00_checked)) or (not has_pre_task4_backup):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked before T4-00/AC00 pass and task4_baseline backup exists: {checked_biz_stages} / {checked_biz_acs}"
    )

expected_studio_63 = {
    "Megumin_Live2D_Studio/.env.example": "52a60fea05c952372f70cbc97338e978ee85a705cd73c06f525c11e625dad233",
    "Megumin_Live2D_Studio/assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "Megumin_Live2D_Studio/config/emotion_map.json": "b7f5d650bf14c60f2579dfdaefceafda6beaa82d566d6b0f0d85b143d1b0bad7",
    "Megumin_Live2D_Studio/config/llm_config.json": "461d99f973a850c51d2fe71002956a89f5d9fcbf3ac1a4ec706228e830744b12",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.online_snapshot.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_hardening.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_oos_polish.bak": "2dd10136c2ded8d4638d3b150886f001fa8bba6a914f671cc01484b8956ac263",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task3.bak": "8120d34d229a06f9264b978e5fb2ea1d5c5c67cc09dbc41d2a70f5a8ac6e46ca",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/.env.example.bak": "1eac9a1f1c35f53273d749924fd5615dab3e62e54e30144e31e29a440385769c",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/config__llm_config.json.bak": "b9f35e2ed16d28c5746a36f13e1d232308a0cf883ab93ea4a6233741ea293b77",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/index.html.bak": "69fa07668975d7988a163a7e25ae2295b4d4ac6911750b67a7e136c8854a4d66",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/js__dialogue-controller.js.bak": "cd4a45c17fb7497e5b08ce0a50107e293ac2958e016d9ae78e81ca735b9218fb",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/llm_client.py.bak": "a33b5d156f8a87f2d1962abd20c5b440c979a9d9535527d46bd269803695a4e8",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/manifest.sha256.json": "a66ee0585be4df1879977e8e2014068d09c8915b15e972f1791d77eec1895cea",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/memory_store.py.bak": "7bd4d6ecd2c4ad205e48143fde752399fe19d38ce7eb84b3b0bbf813be59c4d6",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/prompts__persona.txt.bak": "857821237359cc74c3eedf16c7b14678bd1f89da1b9782c7daf3e5e625906f2a",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/server.py.bak": "a15a5ec2669d46fe618968c99fafca634c3c7f83b39cd88f437f94a1a62e51c8",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/style.css.bak": "a4d702b9c7d258759ef8b045c4c653612decb72d291c1668ba493f81b031342f",
    "Megumin_Live2D_Studio/data/backups/task2_baseline/tests__test_task1_llm.py.bak": "36e502e6f6e2896f890dd446a02e0b6358d949dc35dbf561b17db290031eff94",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/config__emotion_map.json.bak": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/index.html.bak": "4eb78298ead520b26b2dbcc1bb1ba1493308d81ba1bad74057d250f4dac53383",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/js__dialogue-controller.js.bak": "15dbfddf662f546074595bbc077462ad492852f98e2be480378ec0d17d22833b",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/js__live2d-stage.js.bak": "023e19c48aba015d65fb43258f1cd697257587409f02f75e083febbc41aea4d1",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/llm_client.py.bak": "70b89500290d9af88afc9f537fdc00e1bcdd2c4cefa0119d450361f1c52a245f",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/manifest.sha256.json": "419caa1184560df97d657acab093cea785073afd047a6a73deafd6c478a3e621",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/memory_store.py.bak": "a5d60366d3cdb5b0e81be4b40a0af7118a994a297e2c5cc7afcbe9e26f8b070a",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/prompts__persona.txt.bak": "e2452037b1c39fc4f69bf7cd5912719381910e0c9a9e820205dff6a2c2ea6ffe",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/rag_retriever.py.bak": "6da7c21c3fce28004cdb41d81e48227842cde421d0f3c7f6068f03af0bf51a77",
    "Megumin_Live2D_Studio/data/backups/task3_baseline/style.css.bak": "1a857f63c9cba8a35e5353d5104b7bb03f9d043369f259279d321a475c91a68c",
    "Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json": "79e82900352443f6e4e9020a9190d8eba5c58a7ad7690aeb2f96e8bece9c5af7",
    "Megumin_Live2D_Studio/data/knowledge/lore_chunks.json": "7ed1e90f371299a5ab817eda4a7ff16a0e0776505db464e0068afd2fe22755b8",
    "Megumin_Live2D_Studio/data/memory.sqlite3": "f3922af6e082a47cc34e0ba20eda08818bd652475cf05dd857048b25e7924663",
    "Megumin_Live2D_Studio/index.html": "9f62126ec4e40a4e4af75b9959eca4e54bc640c524b5c45413a391929ad9be80",
    "Megumin_Live2D_Studio/js/choreography-director.js": "6c7341894a65db397f23e6e9af8483d62b02bfcd0b9b56211d69829411646478",
    "Megumin_Live2D_Studio/js/dialogue-controller.js": "2d123c750b8d78c387e723a51db800f7f138f096fe4e1d2ce01da25189fa39ef",
    "Megumin_Live2D_Studio/js/lipsync-engine.js": "decbc483fc1cad9650276d34f43e8d06cb9332f1b0932ce4d4226aba976504e0",
    "Megumin_Live2D_Studio/js/live2d-stage.js": "24fddea74c8fc4638044c8b2f020f8bbd0a7edfc13402781c3580d04007011ce",
    "Megumin_Live2D_Studio/js/motion-choreography.js": "ce6302762c650f02b7106d3b28a73d9a7e9c1587188f94db4f8a87fc41c3eda2",
    "Megumin_Live2D_Studio/js/physics-engine.js": "92fa112cbbb1b56ddfe2c27176c788722404320e689c28dd15e2148555e5149f",
    "Megumin_Live2D_Studio/js/tts-audio-bus.js": "1a522276070da8b4f19331b2d0241b4f5c0e0d9864e866f9c00c6f7972eab8e2",
    "Megumin_Live2D_Studio/llm_client.py": "88c83906511ec275922c66c85c0d7bec9b87d66de64ff052bdeff3ec6424b9d2",
    "Megumin_Live2D_Studio/memory_store.py": "8a07b51b7b21dbd9d218d1c50d90d5e0001299d8d60de148fb8ceadfac4df3b3",
    "Megumin_Live2D_Studio/prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "Megumin_Live2D_Studio/prompts/persona.txt": "f0577bec1b50e79fabfad26dc6d1e40ad8dcc957002728c8cae1405d2b13dd72",
    "Megumin_Live2D_Studio/rag_retriever.py": "5e86f6cb8dff3e06321ca6707cb89ccebf1c3b3b30fa215e7f50e506183af93d",
    "Megumin_Live2D_Studio/scripts/build_knowledge.py": "97cd7a212c626e823143dae8e78a9167038c8030578ae49e3d604f8573d17b8e",
    "Megumin_Live2D_Studio/server.py": "e4b0e7039da101857c05743e254af458d4f492f3229b9e98b0bbaa7bb583a27f",
    "Megumin_Live2D_Studio/start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "Megumin_Live2D_Studio/style.css": "bb6109713408fdd8229f37bd5e3af99a18c5dc8579b311493a9d33edb8588db8",
    "Megumin_Live2D_Studio/tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "Megumin_Live2D_Studio/tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py": "1539e9a8fb1fde04ba6988cce20c03262a681fbba70c71e0f59bade6e3ad404c",
    "Megumin_Live2D_Studio/tests/test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "Megumin_Live2D_Studio/tests/test_task3_choreography_director.py": "0e4234baa818e7ae378c7fb7acd3f3bc3f77dc97a177cd696c1f83756d2e22ad",
    "Megumin_Live2D_Studio/tests/test_tts_low_latency.py": "b664201f2d454b1f1cdfe179472b9bb2a1d62c6bbaa3026ab38f900da0ebf3d7",
    "Megumin_Live2D_Studio/vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "Megumin_Live2D_Studio/vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "Megumin_Live2D_Studio/vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "Megumin_Live2D_Studio/vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "Megumin_Live2D_Studio/vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
in_planning_phase = not (t00_checked and ac00_checked and has_pre_task4_backup)
actual_studio = {}
for p in sorted(studio_root.rglob("*")):
    rel_parts = p.relative_to(studio_root).parts
    if (
        "__pycache__" in p.parts
        or p.name in (".DS_Store", ".env")
        or p.name.endswith((".pyc", "-wal", "-shm"))
        or "logs" in rel_parts
    ):
        continue
    if p.is_file():
        actual_studio[str(p.relative_to(root))] = (
            hashlib.sha256(p.read_bytes()).hexdigest() if in_planning_phase else ""
        )
if in_planning_phase:
    assert actual_studio == expected_studio_63, (
        f"Megumin_Live2D_Studio modified during planning: diff={set(actual_studio.items()) ^ set(expected_studio_63.items())}"
    )

readonly_sha256 = {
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
    "doc/task3/spec.md": "897b9dd96a9b25c20ad8a8cbab4a221f10ef50a7ba650bb17c4b1471c089c012",
    "doc/task3/design.md": "febf9e7ff0496a4d1a9452da83bfe13b15371e13663cd298caeac223e6e8cf57",
    "doc/task3/tasks.md": "3439172f7512cdafc07dff7415aea561b009013f47b8fd3715197bf9c26e226c",
    "doc/task3/checklist.md": "90014727d595f22add420fde2c4bd610e90870b8f641db00c882593a5d9a85c4",
    "doc/task3/runbook.md": "54da2e6603ac3a6e4b602fdcbf1921a3c58e4bb3a0ff92aa91c62d0a67120f10",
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
    "doc/handoffs/2026-12-10-task2-implemented.md": "1a186c5d9cac37cc2a37873d788ac62a343f12fe1aa1f4c379269c10a25053c6",
    "doc/handoffs/2026-12-10-task2-oos-polish.md": "471ce3ac1b4712654974b202f0af3715621d46ea15568975f8e4d87c20400523",
    "doc/handoffs/2026-12-10-task2-plan-finalized.md": "2923fe3733334a1407ac2ff72930e5a696ef7734b5dd84347313225d72e75930",
    "doc/handoffs/2026-12-10-task2-rag-and-edge-hardening.md": "153cbb38849b061fde1ab725aff0cb07aa133f6c3a2eaf0465789fecae324355",
    "doc/handoffs/2026-12-12-task3-implemented.md": "0826ebcede326fe6b261942d1c4ce3cc2bb37ddbb17016705d2af5c517fb4b03",
    "doc/handoffs/2026-12-12-task3-rework-and-fast-tts.md": "7baf1f0d5d1d255ad1a04c157e2045e5192d028ab2584040874b889d576911b9",
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_01.motion3.json": "30b6dffda6bc8230ea77e99be0cb528b67439961e1777e5d04ee4a0d0f6d0e01",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_02.motion3.json": "69e31225952a2d9be25103503cbb56702ba59debcedbe1feb93099066e19ede6",
}
assert len(readonly_sha256) == 39, f"Expected exactly 39 immutable readonly anchors, got {len(readonly_sha256)}"
for rel, exp_sha in readonly_sha256.items():
    p = root / rel
    assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == exp_sha, f"Readonly anchor altered: {rel}"

handoffs_readme = root / "doc/handoffs/README.md"
assert handoffs_readme.is_file(), "Missing append-only handoff index: doc/handoffs/README.md"
handoffs_lines = handoffs_readme.read_text(encoding="utf-8").splitlines()
assert "| 日期 | 记录文件 | 阶段摘要 |" in handoffs_lines, "doc/handoffs/README.md missing canonical table header"
historical_handoff_rows = [
    ("2026-12-10", "2026-12-10-baseline-to-task1.md", "c43638c35b25390f4f6f4ad562bccf55a0800175f695c0794bd56eb60aa3c39a"),
    ("2026-12-10", "2026-12-10-task1-plan-finalized.md", "6717bf98f1bb44b8a2e4ba94ff6ebe5e362d8a522b9c5a25bfa4389d154c401d"),
    ("2026-12-10", "2026-12-10-task1-implemented.md", "f9fc9122bd14bfda8f5b6ab9d0cb83c2a6609f6ee147fd99b7af41a6b30d8520"),
    ("2026-12-10", "2026-12-10-task1-deepseek-live-verified.md", "9688af70e59ca246e94e75bffe7cdf2f8bc7fb42b5f38a5bd1693a28045922cc"),
    ("2026-12-10", "2026-12-10-task1-flexible-length-emotions.md", "2158c2d102bc91ca82bb9a6f655ce8c9069bd2633c0edb4ba4559e7d84c8d998"),
    ("2026-12-10", "2026-12-10-task2-plan-finalized.md", "2d8f74670c5321346cf96c3fcb069cfb98628c31759518069a05e7d1e25234c9"),
    ("2026-12-10", "2026-12-10-task2-implemented.md", "4ec92498318ce39c489dd2b1392ec0035201e06aea1fdba704f9a65f1bfccaf8"),
    ("2026-12-10", "2026-12-10-task2-rag-and-edge-hardening.md", "07e8eaae70c9a4d25071d60334cdbb8df610e19891ea59b40c3bd2a2fa466125"),
    ("2026-12-10", "2026-12-10-task2-oos-polish.md", "e3627dd1b6ee65f141610663e02bfb510f57f4767a4361926d4d71449f251e21"),
    ("2026-12-12", "2026-12-12-task3-implemented.md", "af923f232f7d62fa7c6abf6d01efc96015d7bc701d4cd505ecce416b29768bfc"),
    ("2026-12-12", "2026-12-12-task3-rework-and-fast-tts.md", "eb23c388bb28519a46cd886d699cac0056f6d6cc35ce338551d2d5a661843959"),
]
last_row_idx = -1
for h_date, h_file, h_line_sha in historical_handoff_rows:
    row_prefix = f"| {bt1}{h_date}{bt1} | [{h_file}]({h_file}) |"
    matched_idx = [
        idx for idx, ln in enumerate(handoffs_lines)
        if ln.startswith(row_prefix) and hashlib.sha256(ln.encode("utf-8")).hexdigest() == h_line_sha
    ]
    assert matched_idx and matched_idx[0] > last_row_idx, (
        f"Append-only doc/handoffs/README.md missing or altered historical row: {h_file}"
    )
    last_row_idx = matched_idx[0]
    assert (root / "doc/handoffs" / h_file).is_file(), f"Missing historical handoff file: {h_file}"

handoff_row_re = re.compile(r"^\|\s*" + bt1 + r"(\d{4}-\d{2}-\d{2})" + bt1 + r"\s*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|")
indexed_handoff_rows = 0
for ln in handoffs_lines:
    hm = handoff_row_re.match(ln)
    if hm:
        indexed_handoff_rows += 1
        assert (root / "doc/handoffs" / hm.group(3)).is_file(), f"Broken handoff index target: {hm.group(3)}"
assert indexed_handoff_rows >= len(historical_handoff_rows)

assert checked_blocks["bash"] >= 20, f"Expected >=20 bash blocks across task4 docs, got {checked_blocks}"
print(
    "T4_00_AC00_PLAN_GATE_OK:",
    f"docs={len(all_docs)}",
    f"rules={len(impl_rules)}",
    f"acs={len(expected_acs)}",
    f"studio_files={len(actual_studio)}",
    f"readonly_anchors={len(readonly_sha256)}",
    f"handoffs_rows={indexed_handoff_rows}",
    f"blocks={checked_blocks}",
)
PY
```

  - 预期输出：终端打印 `T4_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=<当前受控文件数(规划冻结期严格为63,实施后按实时扫描>=63)> readonly_anchors=39 handoffs_rows=<当前交接索引行数>=11 blocks={...}`，退出码为 `0`。

- [x] T4-01 `00_Skill_02` 重命名、13 值 `VALID_FLAVORS`（`"exhausted"`）后端协议扩展、人设提示词与 `emotion_map.json` 解耦池更新（覆盖 `R01, R02, R03, R04, R05` / `AC01, AC02, AC03`）
  - 目标：在先按 [runbook.md](runbook.md) §1 完成 `data/backups/task4_baseline/` `14` 文件基线备份与 `memory.sqlite3.pre_task4.bak` `0o444` 在线热快照（全程不读取 `.env`）的前提下，依据只读 `00_Skill_02.motion3.json` 实测曲线（`3.33s`、`PARAM_LIGHT=0`、`PARAM_EYE_R/L_OPEN: 1.50->0.005` 闭眼、`PARAM_ANGLE_Y -> -25.373` 低头、`PARAM_STRETCH -> -0.374` 瘫软垂肩），在 `Megumin_Live2D_Studio/server.py` 将 `MOTION_LABELS["00_Skill_02"]` 由 `"爆炎咏唱 02"` 更正为 `"爆裂虚脱"`；在 `llm_client.py` 将 `VALID_FLAVORS` 由 `12` 值扩展为 `13` 值（新增 `"exhausted"`，未传可选键时严格保持 4 键 `{"ja", "zh", "emotion", "lang"}` 向后兼容，传入 `"exhausted"` 时在 `parse_and_validate_segments()` 与 `resolve_segment_choreography()` 清洗保留），同步更新 `build_retry_correction_prompt()` 与 `generate_mock_segments()`（爆裂咏唱分支尾段示范 `"exhausted"` 空蓝托付语义），保持 `memory_store.py` 4/6 键无损透传与 `rag_retriever.py` 红眼冷却降级兼容；升级 `prompts/persona.txt`（保持 `messages[0]` 静态前缀缓存、`cp932` 纯度、古风禁词与 `eyeGlow:true` 锚点词零回退）补充第 `13` 风味 `"exhausted"`（爆裂后空蓝瘫软求背/饿肚子/犯困）说明并在 5 段爆裂弧光 JSON 示例尾段示范 `"exhausted"`；更新 `config/emotion_map.json`，将 `00_Skill_02` 从 `flavorRecipes.chant`（改由 `00_Skill_01` 主导、辅以 `00_Excite_01`）与 `directorPools.excited.{mid,high}` 彻底移除，新增 `flavorRecipes.exhausted`（主力动作 `00_Skill_02` 正权重可达，`allowedEmotions: ["neutral", "sad", "shy", "happy", "proud"]`，`eyeGlowRange: [0.0, 0.0]`，面叠仅取原生闭眼 `null` 或轻柔 `20_Expression_Sad_01`/`Shame_01`/`Puzzle_02`，零 `Serious_01`/`Anger_01`，`forceBodySwitch: true`），保持顶层 `8` 情绪 5 字段兼容与 `19` 动作 × `9` 表情 100% 正权重可达。
  - 相关文件：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/config/emotion_map.json`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R05` / `AC01`、`AC02`、`AC03`。
  - 当前状态：已完成（`2026-12-12` 实测并经独立复核通过：`TASK4_BASELINE_BACKUP_OK: 14 files` + `TASK4_SQLITE_SNAPSHOT_OK: 184320 bytes integrity=ok mode=0444`；`T4_01_BACKEND_13FLAVORS_PERSONA_AND_POOLS_OK: 6 examples` 与 `AC03_PERSONA_13FLAVORS_CACHE_AND_RAG_OK examples= 6` 在 `3.12.14`/`3.14.6` 双通；既有 74 项后端回归在 `3.12.14` `18.525s OK` 与 `3.14.6` `19.389s OK`，`39/39` 只读锚点与正式 SQLite 零改动）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 [runbook.md](runbook.md) §1 备份与 `T4-01` 后端/提示词/解耦池修改，全程临时目录隔离 SQLite 与 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/server.py \
  Megumin_Live2D_Studio/llm_client.py \
  Megumin_Live2D_Studio/memory_store.py \
  Megumin_Live2D_Studio/rag_retriever.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, os, pathlib, re, sys, tempfile
from unittest import mock
sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client, server
from memory_store import SQLiteMemoryStore
from rag_retriever import MeguminRagRetriever

# 1) 00_Skill_02 label renamed to 爆裂虚脱 in server.py & build_model_metadata()
assert server.MOTION_LABELS["00_Skill_02"] == "爆裂虚脱", server.MOTION_LABELS["00_Skill_02"]
meta = server.build_model_metadata()
m_map = {m["name"]: m["label"] for m in meta["motions"]}
assert len(meta["motions"]) == 19 and len(meta["expressions"]) == 9
assert m_map["00_Skill_02"] == "爆裂虚脱"

# 2) 13-value VALID_FLAVORS ("exhausted") + exact 4-key passthrough backward compatibility
expected_13 = {
    "default", "gentle", "smug", "serious", "doubt", "puzzle",
    "wry", "bluff", "sulk", "fierce", "flustered", "chant", "exhausted",
}
assert set(llm_client.VALID_FLAVORS) == expected_13, llm_client.VALID_FLAVORS
assert "exhausted" in llm_client.build_retry_correction_prompt(6)

s4, err4 = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "魔力が尽きました……。", "zh": "魔力耗尽了……", "emotion": "sad"}]}, ensure_ascii=False)
)
assert not err4 and s4 == [{"ja": "魔力が尽きました……。", "zh": "魔力耗尽了……", "emotion": "sad", "lang": "ja"}]

s6, err6 = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "もう一歩も動けません、背負ってください……。", "zh": "一步也动不了了，快背我回去……", "emotion": "sad", "intensity": " LOW ", "flavor": " EXHAUSTED "}]}, ensure_ascii=False)
)
assert not err6 and s6[0]["intensity"] == "low" and s6[0]["flavor"] == "exhausted"

mock_chant = llm_client.generate_mock_segments("请来一段爆裂魔法！")
assert any(seg.get("flavor") == "exhausted" for seg in mock_chant), f"Expected exhausted tail in explosion mock: {mock_chant}"

with tempfile.TemporaryDirectory() as td:
    db_p = os.path.join(td, "t4_01.sqlite3")
    st = SQLiteMemoryStore(db_path=db_p, max_turns=10)
    st.append_turn("爆裂收尾", s6)
    hist = st.get_history()
    assert hist[0]["segments"][0]["flavor"] == "exhausted"
    st.close()

# 3) persona.txt 13-flavor guideline, exhausted example, cp932 purity & cooldown compatibility
persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
assert "exhausted" in persona and re.search(r"eyeGlow\s*:\s*true", persona)
bad_ja = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "...",
)
examples = []
for idx, raw_ln in enumerate(persona.splitlines(), 1):
    sln = raw_ln.strip()
    if sln.startswith("{") and '"segments"' in sln:
        segs, perr = llm_client.parse_and_validate_segments(sln, max_segments=6)
        assert not perr and segs, f"Invalid persona JSON at L{idx}: {perr}"
        for seg in segs:
            if seg["lang"] == "ja":
                assert 30 <= len(seg["ja"]) <= 95 and all(w not in seg["ja"] for w in bad_ja)
                seg["ja"].encode("cp932")
        examples.append(segs)
assert any(seg.get("flavor") == "exhausted" for ex in examples for seg in ex), "persona.txt examples must demonstrate flavor='exhausted'"

retriever = MeguminRagRetriever()
r_cd = retriever.retrieve(
    "再来一发爆裂魔法",
    recent_turns=[{"user": "爆裂", "segments": [
        {"ja": "エクスプロージョン！", "zh": "爆裂魔法！", "emotion": "excited", "lang": "ja", "intensity": "high", "flavor": "chant"},
        {"ja": "魔力が空っぽです……。", "zh": "魔力空空如也了……", "emotion": "sad", "lang": "ja", "intensity": "low", "flavor": "exhausted"},
    ]}],
    token_budget=750,
)
assert r_cd.cooldown_active is True

# 4) emotion_map.json: 00_Skill_02 removed from chant/excited, placed in exhausted, 19x9 positive-weight reachable
emap = json.loads(pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8"))
def node_pos_motions(node):
    res = set()
    for it in (node.get("motions") or ()):
        if isinstance(it, dict) and it.get("name") and float(it.get("weight", 0)) > 0:
            res.add(it["name"])
    for sl in (node.get("motionsByEmotion") or {}).values():
        for it in (sl or ()):
            if isinstance(it, dict) and it.get("name") and float(it.get("weight", 0)) > 0:
                res.add(it["name"])
    return res

assert "00_Skill_02" not in node_pos_motions(emap["flavorRecipes"]["chant"])
assert "00_Skill_02" not in node_pos_motions(emap["directorPools"]["excited"]["mid"])
assert "00_Skill_02" not in node_pos_motions(emap["directorPools"]["excited"]["high"])
exh = emap["flavorRecipes"]["exhausted"]
assert "00_Skill_02" in node_pos_motions(exh)
assert exh["eyeGlowRange"] == [0.0, 0.0]
assert set(exh["allowedEmotions"]) == {"neutral", "sad", "shy", "happy", "proud"}

pos_m, pos_e = set(), {"20_Expression_Eye_01"}
for tiers in emap["directorPools"].values():
    for node in tiers.values():
        pos_m.update(node_pos_motions(node))
        for e in (node.get("expressions") or ()):
            if e.get("name") and float(e.get("weight", 0)) > 0:
                pos_e.add(e["name"])
for rec in emap["flavorRecipes"].values():
    pos_m.update(node_pos_motions(rec))
    for e in (rec.get("expressions") or ()):
        if e.get("name") and float(e.get("weight", 0)) > 0:
            pos_e.add(e["name"])
    for sl in (rec.get("expressionsByEmotion") or {}).values():
        for e in (sl or ()):
            if e.get("name") and float(e.get("weight", 0)) > 0:
                pos_e.add(e["name"])
    if rec.get("exprOnlyFallbackExpression"):
        pos_e.add(rec["exprOnlyFallbackExpression"])

assert pos_m == {m["name"] for m in meta["motions"]}, pos_m ^ {m["name"] for m in meta["motions"]}
assert pos_e == {e["name"] for e in meta["expressions"]}, pos_e ^ {e["name"] for e in meta["expressions"]}

with tempfile.TemporaryDirectory() as td_env:
    iso_env = os.path.join(td_env, "empty.env")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
        pub = llm_client.StatelessLLMClient().get_public_config()
assert len(pub["emotions"]) == 8 and "exhausted" in pub["director_config"]["flavorRecipes"]
print("T4_01_BACKEND_13FLAVORS_PERSONA_AND_POOLS_OK:", len(examples), "examples")
PY
```

  - 预期输出：终端打印 `T4_01_BACKEND_13FLAVORS_PERSONA_AND_POOLS_OK: ... examples`，退出码为 `0`。

- [x] T4-02 `ChoreographyDirector` 与 `MeguminLive2DStage` 导演规则对齐（`00_Skill_02` 移出高燃咏唱/红瞳池、`exhausted` 原生闭眼保护与跨情绪自动释放）（覆盖 `R01, R03, R04` / `AC02, AC07`）
  - 目标：在保持零顶层 DOM 全局依赖与 100% 裸 macOS `jsc -m` 可加载性的前提下，升级 `Megumin_Live2D_Studio/js/choreography-director.js`：将 `VALID_FLAVORS` 扩至 `13` 值（新增 `'exhausted'`），将 `'exhausted'` 加入 `FORCE_SWITCH_FLAVORS` 以确保进入虚脱段强制切姿，同步对齐内置 `DEFAULT_DIRECTOR_CONFIG`（`00_Skill_02` 移出 `flavorRecipes.chant` 与 `directorPools.excited.{mid,high}`，新增 `flavorRecipes.exhausted`），对 `flavor === 'exhausted'` 或 `motion === '00_Skill_02'` 强制约束 `eyeGlowWeight === 0` 并剔除 `20_Expression_Serious_01` / `20_Expression_Anger_01` 锐利怒眉，同时保留 `'00_Skill_02'` 在 `CLIMAX_RELEASE_MOTIONS` 中，使下一句恢复非虚脱情绪时自动置 `bodyHeld: false` 释放瘫软姿态；升级 `Megumin_Live2D_Studio/js/live2d-stage.js`：将 `'PARAM_EYE_L_OPEN'` 与 `'PARAM_EYE_R_OPEN'` 纳入 `CORE_SNAPSHOT_PARAM_IDS`（由 `6` 项扩至 `8` 项，供 `getCoreParamSnapshot()` / `getDirectorState().coreParamSnapshot` 实时暴露闭眼遥测），在 `sanitizeRedEyeAndFacePair()` 对 `flavor === 'exhausted'` 或 `motion === '00_Skill_02'` 二次硬拦截红瞳（`eyeGlowWeight = 0`、`PARAM_LIGHT` 压零）与 `Serious_01`/`Anger_01` 面叠，并在 `playingMotion?.name === '00_Skill_02'` 期间（含 `3.33s` 非循环动作播毕驻留尾帧 `motionManager.update() === false` 阶段）全程抑制 `internalModel.eyeBlink`、`_blinkMask` 与 `blinkOnStart`，防止 `im.eyeBlink.updateParameters()` 将原生闭眼低头曲线（`PARAM_EYE_L_OPEN / PARAM_EYE_R_OPEN: 1.50 -> 0.005`）强拉回睁眼 `1.0`，同时 100% 保持活跃发声期 `wLipSync` 四轴口型驱动及既有 `00_Skill_01` `PARAM_LIGHT <= 30.0`、`00_Anger_02`/`00_Cry_01` 离散网格与泪光守卫零回归。
  - 相关文件：`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`。
  - 覆盖规则与 AC：`R01`、`R03`、`R04` / `AC02`、`AC07`。
  - 当前状态：已完成（`2026-12-12` 经独立对抗复核修复 2 项边界缺陷——未许可情绪按 `effectiveFlavor` 回退常规池及 `00_Skill_02 -> 00_Happy_01` 提前更新 `playingMotion` 恢复唤醒眨眼——后终验通过：`T4_02_DIRECTOR_AND_STAGE_EXHAUSTED_GUARDS_OK`、`VERIFIER_T4_02_FULL_AUDIT_OK hits=33 matrix=312 snapshotParams=8`，双模块裸 `jsc -m` 退出码 `0` 且 0 危险 HTML 注入）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T4-01` 与 `T4-02` 导演与舞台模块升级）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/choreography-director.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/live2d-stage.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, subprocess, sys, tempfile
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
stage_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/live2d-stage.js").resolve())
meta_lit = json.dumps(server.build_model_metadata(), ensure_ascii=False)
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { ChoreographyDirector, VALID_FLAVORS } from '__DIR_URI__';
import { MeguminLive2DStage, sanitizeRedEyeAndFacePair } from '__STAGE_URI__';

if (!VALID_FLAVORS.has('exhausted') || VALID_FLAVORS.size !== 13) {
  throw new Error('Expected 13 VALID_FLAVORS including exhausted, got ' + VALID_FLAVORS.size);
}

const modelMeta = __META_JSON__;
const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(20261212);

// 1) 200-trial sweep: chant & excited never draw 00_Skill_02
for (let i = 0; i < 200; i++) {
  const [pChant] = director.planTurn([{ emotion: 'excited', intensity: 'high', flavor: 'chant' }]);
  const [pExcMid] = director.planTurn([{ emotion: 'excited', intensity: 'mid', flavor: 'default' }]);
  if (pChant.motion === '00_Skill_02' || pExcMid.motion === '00_Skill_02') {
    throw new Error('00_Skill_02 leaked into high-energy chant/excited pool: ' + JSON.stringify({ pChant, pExcMid }));
  }
}

// 2) Exhausted arc: chant (00_Skill_01 + red-eye) -> exhausted (00_Skill_02, 0 red-eye, no sharp brows) -> happy recovery (bodyHeld=false)
let sawSkill02 = false;
for (let s = 1; s <= 40; s++) {
  director.setSeed(s);
  const arc = director.planTurn([
    { emotion: 'excited', intensity: 'high', flavor: 'chant' },
    { emotion: 'sad', intensity: 'low', flavor: 'exhausted' },
    { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  ]);
  if (arc[1].eyeGlowWeight !== 0) {
    throw new Error('exhausted must have eyeGlowWeight === 0: ' + JSON.stringify(arc[1]));
  }
  if (arc[1].expression === '20_Expression_Serious_01' || arc[1].expression === '20_Expression_Anger_01') {
    throw new Error('exhausted forbade sharp/angry brows: ' + JSON.stringify(arc[1]));
  }
  if (arc[1].bodyHeld !== false) {
    throw new Error('entering exhausted must switch posture (bodyHeld=false): ' + JSON.stringify(arc[1]));
  }
  if (arc[1].motion === '00_Skill_02') {
    sawSkill02 = true;
    if (arc[2].bodyHeld !== false) {
      throw new Error('exiting 00_Skill_02 to gentle happy must release posture (bodyHeld=false): ' + JSON.stringify(arc));
    }
  }
}
if (!sawSkill02) {
  throw new Error('Expected 00_Skill_02 to be sampled as primary motion in flavor=exhausted');
}

// 3) Stage secondary guard on 00_Skill_02 / exhausted & closed-eye protection
const safeGuard = sanitizeRedEyeAndFacePair({
  emotion: 'excited',
  currentEmotion: 'sad',
  flavor: 'exhausted',
  motion: '00_Skill_02',
  expression: '20_Expression_Serious_01',
  exprWeight: 0.95,
  eyeGlowWeight: 1.0,
});
if (safeGuard.eyeGlowWeight !== 0 || safeGuard.eyeGlow !== false) {
  throw new Error('Stage guard failed to zero red-eye on 00_Skill_02/exhausted: ' + JSON.stringify(safeGuard));
}
if (safeGuard.expression === '20_Expression_Serious_01' || safeGuard.expression === '20_Expression_Anger_01') {
  throw new Error('Stage guard failed to strip sharp/angry brow overlay on 00_Skill_02/exhausted: ' + JSON.stringify(safeGuard));
}

const stage = new MeguminLive2DStage();
stage.modelMeta = modelMeta;
stage.setEmotionMap(emotionMap);
const coreValues = new Map([
  ['PARAM_LIGHT', 15.0],
  ['PARAM_EYE_L_OPEN', 0.005],
  ['PARAM_EYE_R_OPEN', 0.005],
  ['PARAM_EYE_01', 1.0],
  ['PARAM_EYE_02', 0.0],
  ['PARAM_MOUTH_01', 1.0],
  ['PARAM_MOUTH_02', 0.0],
  ['PARAM_TEAR_01', 0.0],
]);
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};
for (const pid of coreValues.keys()) {
  stage.paramMap.set(pid, { id: pid, index: pid, min: -30.0, max: 30.0, def: 0.0, role: 'face' });
}
stage._currentEmotion = 'sad';
stage.playingMotion = { name: '00_Skill_02' };
stage.setExpressionOverlay('20_Expression_Sad_01', {
  emotion: 'sad',
  flavor: 'exhausted',
  motion: '00_Skill_02',
  exprWeight: 0.72,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
stage._lastCoreModel = fakeCore;
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Expected PARAM_LIGHT=0 during 00_Skill_02 exhausted, got ' + coreValues.get('PARAM_LIGHT'));
}
const snap02 = stage.getCoreParamSnapshot();
if (
  !('PARAM_EYE_L_OPEN' in snap02) ||
  !('PARAM_EYE_R_OPEN' in snap02) ||
  snap02.PARAM_EYE_L_OPEN > 0.05 ||
  snap02.PARAM_EYE_R_OPEN > 0.05
) {
  throw new Error('00_Skill_02 closed-eye snapshot missing or overwritten: ' + JSON.stringify(snap02));
}

print('T4_02_JSC_OK');
"""
mjs_run = (
    mjs_test.replace("__DIR_URI__", dir_uri)
    .replace("__STAGE_URI__", stage_uri)
    .replace("__META_JSON__", meta_lit)
    .replace("__EMAP_JSON__", emap_lit)
)
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_run)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T4_02_JSC_OK" in r.stdout, f"{r.stdout} {r.stderr}"

print("T4_02_DIRECTOR_AND_STAGE_EXHAUSTED_GUARDS_OK")
PY
```

  - 预期输出：终端打印 `T4_02_DIRECTOR_AND_STAGE_EXHAUSTED_GUARDS_OK`，退出码为 `0`。

- [x] T4-03 纯 ESM 音频动态引擎 `js/audio-dynamics.js`（有声帧 RMS 响度均衡、双向情绪 dB 偏移、`-1.0 dBFS` Soft-Knee 软限幅与 24kHz WSOLA 保调变速）研发与离线声学核验（覆盖 `R01, R06, R07, R08` / `AC01, AC04, AC05`）
  - 目标：新建零第三方依赖、零顶层 DOM 全局引用、100% 兼容裸 macOS `jsc -m` 的纯 ES Module `Megumin_Live2D_Studio/js/audio-dynamics.js`，完整实现四级 24kHz 单声道时域声学管线：（1）**24kHz 单声道 WSOLA 时域保调变速器**（`WsolaStreamer` + `timeStretchMonoWsola`：`20ms`=`480` 采样点汉宁窗、`50%`=`240` 采样点合成步进、`±6ms`=`±144` 采样点归一化互相关最佳波形对齐、跨流式块残余输入与重叠尾缓存无缝续接、`|rate - 1.0| < 0.01` 零拷贝直通，动态开关开启时 `chant`/`fierce`/`excited`（`mid`/`high`）/`angry`（`mid`/`high`）/`surprised`（`mid`/`high`）按强度提速至 `1.06x..1.14x`、`exhausted`/`sad+low`/`gentle`/`shy+low` 微缓至 `0.93x..0.96x`、其余 `1.00x`，单 `0.32s` 块耗时 `< 2.0ms` 且保持惠惠基频 `F0` 不变无“花栗鼠音”）；（2）**有声帧门控 RMS 响度均衡器**（`20ms` 能量帧门控阈值 `-42.0 dBFS`，剔除首尾静音与句中停顿后向目标基准有声 RMS `-18.0 dBFS` 均衡，最大补偿增益夹逼 `[-9.0, +9.0] dB` 杜绝呼吸底噪抽吸，同时导出情绪增益前的均衡信号供口型分析解耦复用）；（3）**双向情绪 dB 偏移与总音量倍率缩放**（`chant`/`fierce` `+4.5 dB`，`excited`/`angry` `high` `+4.0 dB`、`mid` `+2.5 dB`、`low` `+2.0 dB`，`surprised+high` `+2.5 dB`，`proud+high` `+2.0 dB`，`neutral` `0.0 dB`，`sad+mid` `-1.5 dB`，`gentle`/`sad+low`/`shy+low` `-1.8 dB`，`exhausted` `-2.5 dB`；叠加用户 `masterVolume` `0.0..1.5`，动态开关关闭时跳过均衡/情绪 dB/WSOLA 仅应用 `masterVolume` 与防削波限幅，`masterVolume === 1.0` 时位精确无损直通）；（4）**`-1.0 dBFS` Soft-Knee 真实峰值软限幅器**（`-3.0 dBFS` 平滑起控渐近饱和至 `-1.0 dBFS` ≈ `0.89125` / `PCM_16 <= 29205`），确保极端高燃增益下零硬削波破音。
  - 相关文件：`Megumin_Live2D_Studio/js/audio-dynamics.js`。
  - 覆盖规则与 AC：`R01`、`R06`、`R07`、`R08` / `AC01`、`AC04`、`AC05`。
  - 当前状态：已完成（`2026-12-12` 实测并经 AC11 冷启动 WSOLA 二次性能优化后终验通过：`T4_03_JSC_DSP_OK`、`AC04_RMS_EQ_EMOTION_DB_AND_LIMITER_OK peak=0.8911 spanDb=7.00`、`AC05_WSOLA_PITCH_DURATION_AND_SPEED_OK f0=240.0Hz avgChunkMs=0.186`、`OFFLINE_ACOUSTIC_CHECK_OK` `peakInt16=29199`，新鲜进程冷首块由 `4.82ms` 压降至 `0.520ms`；零 DOM 全局、零危险 HTML 注入，裸 `jsc -m` 退出码 `0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `Megumin_Live2D_Studio/js/audio-dynamics.js` 开发）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/audio-dynamics.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, subprocess, tempfile

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())

mjs_test = r"""
import * as AD from '__AD_URI__';

const SR = 24000;
function synthVoicedWave(durationSec, f0Hz, ampLinear) {
  const n = Math.round(durationSec * SR);
  const out = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const t = i / SR;
    // Pause in middle (0.35s..0.50s) to verify voiced-frame gating ignores silence gaps
    if (t >= 0.35 && t <= 0.50) {
      out[i] = 0;
      continue;
    }
    const harm =
      0.65 * Math.sin(2 * Math.PI * f0Hz * t) +
      0.25 * Math.sin(2 * Math.PI * 2 * f0Hz * t + 0.3) +
      0.10 * Math.sin(2 * Math.PI * 3 * f0Hz * t + 0.7);
    out[i] = Math.max(-32768, Math.min(32767, Math.round(ampLinear * 32767 * harm)));
  }
  return out;
}

function voicedRmsDb(int16Arr) {
  const frameLen = 480;
  let sumSq = 0;
  let count = 0;
  for (let off = 0; off + frameLen <= int16Arr.length; off += frameLen) {
    let fSq = 0;
    for (let i = 0; i < frameLen; i++) {
      const s = int16Arr[off + i] / 32768;
      fSq += s * s;
    }
    const fRms = Math.sqrt(fSq / frameLen);
    if (20 * Math.log10(Math.max(fRms, 1e-9)) > -42.0) {
      sumSq += fSq;
      count += frameLen;
    }
  }
  const rms = count > 0 ? Math.sqrt(sumSq / count) : 1e-9;
  return 20 * Math.log10(Math.max(rms, 1e-9));
}

function estimatePitchHz(int16Arr, minHz = 120, maxHz = 360) {
  const start = Math.floor(int16Arr.length * 0.1);
  const len = Math.min(2400, int16Arr.length - start);
  const minLag = Math.floor(SR / maxHz);
  const maxLag = Math.ceil(SR / minHz);
  let bestLag = minLag;
  let bestCorr = -Infinity;
  for (let lag = minLag; lag <= maxLag; lag++) {
    let num = 0, e1 = 0, e2 = 0;
    for (let i = 0; i < len - lag; i++) {
      const a = int16Arr[start + i];
      const b = int16Arr[start + i + lag];
      num += a * b;
      e1 += a * a;
      e2 += b * b;
    }
    const corr = num / Math.sqrt(Math.max(e1 * e2, 1));
    if (corr > bestCorr) {
      bestCorr = corr;
      bestLag = lag;
    }
  }
  return SR / bestLag;
}

const resolveProfile = AD.resolveEmotionAudioProfile;
const WsolaCls = AD.WsolaStreamer;
const normRms = AD.normalizeVoicedRmsMono;
const softLim = AD.applySoftKneeLimiterSample;
if (
  typeof resolveProfile !== 'function' ||
  typeof WsolaCls !== 'function' ||
  typeof normRms !== 'function' ||
  typeof softLim !== 'function'
) {
  throw new Error('Missing expected exports resolveEmotionAudioProfile / WsolaStreamer / normalizeVoicedRmsMono / applySoftKneeLimiterSample in audio-dynamics.js');
}

function runFourStagePipeline(pcm16, { sampleRate = SR, emotion = 'neutral', intensity = 'mid', flavor = 'default', dynamicAudioEnabled = true, masterVolume = 1.0 } = {}) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const res = AD.processFullWavDynamics(pcm16, { sampleRate, emotion, intensity, flavor, dynamicAudioEnabled, masterVolume, mode: 'dialogue' });
    if (res && res.speakerPcm16) return res.speakerPcm16;
  }
  const prof = resolveProfile({ emotion, intensity, flavor, dynamicAudioEnabled, mode: 'dialogue' });
  const inF32 = new Float32Array(pcm16.length);
  for (let i = 0; i < pcm16.length; i++) inF32[i] = pcm16[i] / 32768;
  const wsola = new WsolaCls({ sampleRate, rate: prof.speedRate });
  const p1 = wsola.pushChunk(inF32);
  const p2 = wsola.flush();
  const stretched = new Float32Array(p1.length + p2.length);
  stretched.set(p1, 0);
  stretched.set(p2, p1.length);
  const baseF32 = dynamicAudioEnabled ? normRms(stretched, sampleRate).normalized : stretched;
  const postGain = Math.pow(10, prof.emotionOffsetDb / 20) * Math.max(0, Math.min(1.5, masterVolume));
  const out16 = new Int16Array(baseF32.length);
  for (let i = 0; i < baseF32.length; i++) {
    const y = softLim(baseF32[i] * postGain);
    out16[i] = Math.max(-32768, Math.min(32767, Math.round(y * 32767)));
  }
  return out16;
}

// 1) Voiced RMS normalization brings in-window quiet (~ -26.06 dBFS) & loud (~ -14.94 dBFS) neutral utterances to -18.0 dBFS within 1.0 dB, while capping ultra-quiet (+9.0 dB) & gating noise floor (0 dB)
const quietIn = synthVoicedWave(0.9, 220, 0.10);
const loudIn = synthVoicedWave(0.9, 220, 0.36);
const qOut = runFourStagePipeline(quietIn, { sampleRate: SR, emotion: 'neutral', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, masterVolume: 1.0 });
const lOut = runFourStagePipeline(loudIn, { sampleRate: SR, emotion: 'neutral', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, masterVolume: 1.0 });
if (Math.abs(voicedRmsDb(qOut) - voicedRmsDb(lOut)) > 1.0) {
  throw new Error('Voiced RMS equalizer failed to converge quiet vs loud: ' + voicedRmsDb(qOut) + ' vs ' + voicedRmsDb(lOut));
}
const whisperF32 = Float32Array.from(synthVoicedWave(0.6, 220, 0.04), (v) => v / 32768);
const noiseF32 = Float32Array.from(synthVoicedWave(0.6, 220, 0.001), (v) => v / 32768);
const whisperRes = normRms(whisperF32, SR);
const noiseRes = normRms(noiseF32, SR);
if (whisperRes.appliedGainDb > 9.001 || noiseRes.appliedGainDb !== 0) {
  throw new Error('Makeup cap (+9 dB) or -42 dBFS noise gate failed: ' + JSON.stringify({ whisperGain: whisperRes.appliedGainDb, noiseGain: noiseRes.appliedGainDb }));
}

// 2) Bidirectional emotion dB ordering & -1.0 dBFS (Int16 <= 29205) Soft-Knee peak ceiling
const cPcm = runFourStagePipeline(loudIn, { sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.5 });
const ePcm = runFourStagePipeline(loudIn, { sampleRate: SR, emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, masterVolume: 1.0 });
let maxAbsPeak = 0;
for (let i = 0; i < cPcm.length; i++) maxAbsPeak = Math.max(maxAbsPeak, Math.abs(cPcm[i]));
if (maxAbsPeak > 29205) {
  throw new Error('Soft-Knee limiter exceeded -1.0 dBFS ceiling (29205): peak=' + maxAbsPeak);
}
if (!(voicedRmsDb(cPcm) > voicedRmsDb(lOut) + 1.8 && voicedRmsDb(lOut) > voicedRmsDb(ePcm) + 1.5)) {
  throw new Error('Expected chant > neutral > exhausted dB hierarchy');
}

// 3) WSOLA pitch preservation (220 Hz F0 invariant under 1.14x fast & 0.93x slow) & <2.0ms per 0.32s chunk
const fastProf = resolveProfile({ emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' });
const slowProf = resolveProfile({ emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' });
if (!(fastProf.speedRate >= 1.06 && fastProf.speedRate <= 1.14)) {
  throw new Error('Unexpected fast WSOLA speedRate: ' + JSON.stringify(fastProf));
}
if (!(slowProf.speedRate >= 0.93 && slowProf.speedRate <= 0.96)) {
  throw new Error('Unexpected slow WSOLA speedRate: ' + JSON.stringify(slowProf));
}
const f0Fast = estimatePitchHz(cPcm);
const f0Slow = estimatePitchHz(ePcm);
if (Math.abs(f0Fast - 220) > 6 || Math.abs(f0Slow - 220) > 6) {
  throw new Error('WSOLA altered pitch F0 (chipmunk/drag artifact): fast=' + f0Fast + 'Hz slow=' + f0Slow + 'Hz');
}
if (!(cPcm.length < lOut.length && ePcm.length > lOut.length)) {
  throw new Error('WSOLA failed to shorten fast utterance and lengthen slow utterance');
}

const chunk032 = synthVoicedWave(0.32, 220, 0.22);
const t0 = Date.now();
for (let k = 0; k < 25; k++) {
  runFourStagePipeline(chunk032, { sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.0 });
}
const avgChunkMs = (Date.now() - t0) / 25;
if (avgChunkMs >= 2.0) {
  throw new Error('Expected <2.0ms per 0.32s chunk, got ' + avgChunkMs.toFixed(3) + 'ms');
}

print('T4_03_JSC_DSP_OK avgChunkMs=' + avgChunkMs.toFixed(3));
"""
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_test.replace("__AD_URI__", ad_uri))
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T4_03_JSC_DSP_OK" in r.stdout, f"{r.stdout} {r.stderr}"

print("T4_03_AUDIO_DYNAMICS_WSOLA_AND_LIMITER_OK:", r.stdout.strip())
PY
```

  - 预期输出：终端打印 `T4_03_AUDIO_DYNAMICS_WSOLA_AND_LIMITER_OK: T4_03_JSC_DSP_OK avgChunkMs=...`（单 `0.32s` 块平均耗时 `< 2.0ms`），退出码为 `0`。

- [x] T4-04 `MeguminTTSAudioBus`、`MeguminLipSyncEngine` 与 `DialogueController` 双通道动态管线、口型解耦及 Qwen3 `temperature` 采样表现力联动接入（覆盖 `R06, R07, R08, R09` / `AC04, AC05, AC06, AC07`）
  - 目标：在保持全部前端模块零顶层 DOM 全局依赖与 100% 裸 `jsc -m` 可加载性的前提下，将 `js/audio-dynamics.js` 接入 `Megumin_Live2D_Studio/js/tts-audio-bus.js`、`js/lipsync-engine.js` 与 `js/dialogue-controller.js`：（1）**双通道与回放统一动态管线**：在 `MeguminTTSAudioBus` 的 `speakStream` 流式块管线、`synthesizeWav` / `playDecodedBuffer` 后台预取管线及回放 WAV 编码出口统一运行 WSOLA 保调变速 + 有声 RMS 均衡 + 情绪双向 dB + `masterVolume` + `-1.0 dBFS` Soft-Knee 限幅，确保 WebAudio `AudioBufferSourceNode`、HTML5 双 `<audio>` 微 WAV 乒乓接力与回放 WAV 的语速、响度、`onAudioStart` 首帧触发及 `waitForPlaybackEnd` 结束时机 100% 一致；（2）**口型信号前置解耦**：将 `wLipSync` / FFT / HTML5 波形包络口型分析输入锚定在**情绪额外增益与总音量缩放之前的基准均衡信号**，使 `-2.5 dB` `exhausted` 轻声细语或低总音量下口型依然清晰开合，而 `+4.5 dB` 高燃咏唱叠加 `150%` 总音量时 `PARAM_MOUTH_OPEN_Y` 绝不饱和死撑在 `1.0`；（3）**Qwen3 采样表现力联动**：扩展 `buildBilingualTtsPayload()` 与 `DialogueController`，仅在动态情绪音频开启且处于对话/导演驱动时按 `(emotion, intensity, flavor)` 联动微调采样参数（`excited`/`angry` 中高强度或 `chant`/`fierce` 将 `temperature` 由 `0.70` 微升至 `0.75..0.78`、`top_p` 微调至 `0.88`，`exhausted`/平缓段保持 `0.66..0.70`，严格夹逼在 `[0.55, 0.85]` 安全区间；`🎙️ 直接配音模式` 或关闭动态开关时严格原样透传手动滑杆值不覆盖）。
  - 相关文件：`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`。
  - 覆盖规则与 AC：`R06`、`R07`、`R08`、`R09` / `AC04`、`AC05`、`AC06`、`AC07`。
  - 当前状态：已完成（`2026-12-12` 实测并经独立复核通过：`T4_04_DUAL_DRIVER_LIPSYNC_AND_SAMPLING_SYNC_OK`、`AC06_QWEN_SAMPLING_COUPLING_OK chantT=0.78 exhT=0.66`、`AC07_PIPELINE_DUAL_DRIVER_AND_RELEASE_OK diffDb=0.0003`、`GATE4_DECOUPLED_WEBAUDIO_PREFETCH_AND_LIPSYNC_OK lipDb=-18.03 spkDb=-28.49`；零修改 `tests/test_tts_low_latency.py` 在 `3.12.14`/`3.14.6` 双运行时 `7/7 OK`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T4-03` 与 `T4-04` 音频总线、口型解耦与控制器联动集成）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in \
  Megumin_Live2D_Studio/js/audio-dynamics.js \
  Megumin_Live2D_Studio/js/lipsync-engine.js \
  Megumin_Live2D_Studio/js/tts-audio-bus.js \
  Megumin_Live2D_Studio/js/dialogue-controller.js; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "$esm_mod"
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, subprocess, tempfile

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
bus_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/tts-audio-bus.js").resolve())
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { DialogueController, buildBilingualTtsPayload } from '__CTRL_URI__';
import { ChoreographyDirector } from '__DIR_URI__';
import { MeguminTTSAudioBus } from '__BUS_URI__';

// 1) Qwen3 temperature coupling ON vs OFF / direct dubbing passthrough & [0.55, 0.85] clamp
const pDirect = buildBilingualTtsPayload(
  { temperature: 0.70, top_p: 0.85 },
  { text: 'テストです。', lang: 'ja' },
);
if (Math.abs(pDirect.temperature - 0.70) > 1e-6 || Math.abs(pDirect.top_p - 0.85) > 1e-6) {
  throw new Error('Direct dubbing / no-emotion call must preserve exact manual temperature/top_p: ' + JSON.stringify(pDirect));
}

const pChantOn = buildBilingualTtsPayload(
  { temperature: 0.70, top_p: 0.85 },
  { text: 'エクスプロージョン！', lang: 'ja' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' },
);
const pExhOn = buildBilingualTtsPayload(
  { temperature: 0.70, top_p: 0.85 },
  { text: 'もう動けません……。', lang: 'ja' },
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' },
);
const pChantOff = buildBilingualTtsPayload(
  { temperature: 0.70, top_p: 0.85 },
  { text: 'エクスプロージョン！', lang: 'ja' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: false, mode: 'dialogue' },
);
if (!(pChantOn.temperature >= 0.75 && pChantOn.temperature <= 0.78)) {
  throw new Error('Expected chant temperature modulated to 0.75..0.78, got ' + pChantOn.temperature);
}
if (!(pExhOn.temperature >= 0.66 && pExhOn.temperature <= 0.70)) {
  throw new Error('Expected exhausted temperature in 0.66..0.70, got ' + pExhOn.temperature);
}
if (pChantOn.temperature < 0.55 || pChantOn.temperature > 0.85 || pExhOn.temperature < 0.55 || pExhOn.temperature > 0.85) {
  throw new Error('Temperature escaped [0.55, 0.85] safety clamp');
}
if (Math.abs(pChantOff.temperature - 0.70) > 1e-6) {
  throw new Error('dynamicAudioEnabled=false must not override manual temperature: ' + pChantOff.temperature);
}

// 2) MeguminTTSAudioBus dynamics state API (dynamicAudioEnabled + masterVolume 0.0..1.5)
const bus = new MeguminTTSAudioBus({ lipSync: null });
if (typeof bus.getAudioDynamicsState !== 'function' || typeof bus.setDynamicAudioEnabled !== 'function' || typeof bus.setMasterVolume !== 'function') {
  throw new Error('MeguminTTSAudioBus missing getAudioDynamicsState / setDynamicAudioEnabled / setMasterVolume');
}
bus.setMasterVolume(1.5);
bus.setDynamicAudioEnabled(true);
const st1 = bus.getAudioDynamicsState();
if (st1.dynamicAudioEnabled !== true || Math.abs(st1.masterVolume - 1.5) > 1e-6) {
  throw new Error('Unexpected bus dynamics state: ' + JSON.stringify(st1));
}

// 3) DialogueController multi-segment chant -> exhausted -> recovery audio-dynamics & stage lockstep
const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(19);
const events = [];
const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan) {
    events.push({ ev: 'preload', motion: plan.motion, flavor: plan.flavor });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan) {
    events.push({ ev: 'apply', motion: plan.motion, flavor: plan.flavor, eyeGlowWeight: plan.eyeGlowWeight, bodyHeld: plan.bodyHeld });
    return Promise.resolve({ motion: plan.motion });
  },
  applyEmotion(emo) {
    events.push({ ev: 'settle', emo });
    return Promise.resolve({ emotion: emo });
  },
  getOverlayTelemetry() {
    return {
      activeOverlays: [],
      coreParamSnapshot: {
        PARAM_LIGHT: 0,
        PARAM_EYE_01: 1,
        PARAM_EYE_02: 0,
        PARAM_MOUTH_01: 1,
        PARAM_MOUTH_02: 0,
        PARAM_TEAR_01: 0,
        PARAM_EYE_L_OPEN: 1,
        PARAM_EYE_R_OPEN: 1,
      },
    };
  },
};
const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() {},
  getAudioDynamicsState() { return { dynamicAudioEnabled: true, masterVolume: 1.0 }; },
  speakStream(payload, opts = {}) {
    events.push({ ev: 'stream', temp: payload.temperature, emotion: opts.emotion || payload.emotion, flavor: opts.flavor || payload.flavor });
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return Promise.resolve({ ok: true });
  },
  synthesizeWav(payload, opts = {}) {
    events.push({ ev: 'prefetch', temp: payload.temperature, emotion: opts.emotion || payload.emotion, flavor: opts.flavor || payload.flavor });
    return Promise.resolve({ audioBuffer: { duration: 0.05 }, dynamicsProfile: { flavor: opts.flavor || payload.flavor } });
  },
  waitForPlaybackEnd() { return Promise.resolve(); },
  playDecodedBuffer(_buf, opts = {}) {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return Promise.resolve({ aborted: false });
  },
};

const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  ttsOptionsProvider: () => ({ temperature: 0.70, top_p: 0.85, dynamicAudioEnabled: true }),
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({
      ok: true,
      fallback: false,
      turn_count: 1,
      segments: [
        { ja: 'エクスプロージョン！', zh: '爆裂魔法！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
        { ja: '魔力が尽きました……背負ってください。', zh: '魔力耗尽了……快背我。', emotion: 'sad', lang: 'ja', intensity: 'low', flavor: 'exhausted' },
      ],
    }),
  }),
});
ctrl.setConfig({ emotions: { neutral: emotionMap.neutral }, director_config: emotionMap });
await ctrl.sendMessage('来一发爆裂魔法');

const streamEv = events.find((e) => e.ev === 'stream');
const prefetchEv = events.find((e) => e.ev === 'prefetch');
const applies = events.filter((e) => e.ev === 'apply');
if (!streamEv || !(streamEv.temp >= 0.75) || !prefetchEv || !(prefetchEv.temp <= 0.70)) {
  throw new Error('Expected coupled TTS temperatures across stream & prefetch: ' + JSON.stringify(events));
}
if (applies.length < 2 || applies[0].motion === '00_Skill_02' || applies[1].eyeGlowWeight !== 0) {
  throw new Error('Expected chant (non-Skill_02) -> exhausted (0 red-eye) apply sequence: ' + JSON.stringify(applies));
}

print('T4_04_JSC_INTEGRATION_OK');
"""
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(
        mjs_test.replace("__CTRL_URI__", ctrl_uri)
        .replace("__DIR_URI__", dir_uri)
        .replace("__BUS_URI__", bus_uri)
        .replace("__EMAP_JSON__", emap_lit)
    )
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T4_04_JSC_INTEGRATION_OK" in r.stdout, f"{r.stdout} {r.stderr}"

print("T4_04_DUAL_DRIVER_LIPSYNC_AND_SAMPLING_SYNC_OK")
PY
```

  - 预期输出：终端打印 `T4_04_DUAL_DRIVER_LIPSYNC_AND_SAMPLING_SYNC_OK`，退出码为 `0`。

- [x] T4-05 工作台「动态情绪音量/语速」开关、总音量倍率滑杆、`🧪 动作预演` `exhausted` 试演预设与 `window.__MEGUMIN_STUDIO__` 钩子扩展（覆盖 `R10, R11` / `AC08`）
  - 目标：升级 `Megumin_Live2D_Studio/index.html` 与 `Megumin_Live2D_Studio/style.css`：（1）新增「动态情绪音量/语速」复选框（`#chkDynamicAudio`，默认开启并 `localStorage` 持久化，取消勾选即时回退原始 `1.00x` 语速、`0.0 dB` 偏移与手动采样滑杆）及「总音量倍率」滑杆（`#masterVolume` + `#masterVolumeVal`，`0%..150%` 对应 `0.0..1.5`，默认 `100%` / `1.0`，`localStorage` 持久化并实时联动音频总线）；（2）在 `index.html` 将 `00_Skill_02` 动作显示标签由 `'爆炎咏唱 02'` 更正为 `'爆裂虚脱'`，并在 `🧪 动作预演`（`#labModePanel`）新增第 `13` 风味 `exhausted` 下拉选项与 `💥➡️😴 爆裂虚脱` 一键试演预设按钮；（3）全前端（`index.html` 与全部 `8` 个 `js/*.js` 模块）严守 `0` 危险 HTML 注入 API（统一使用 `createElement` + `textContent` 防 XSS），`1440×900` 视口保持舞台字幕与 HUD 卡片 `0 px²` 重叠；（4）在 100% 保留既有 `37` 个 `window.__MEGUMIN_STUDIO__` 方法（含 `26` 个 Task 1–3 核心契约钩子与 `11` 个现网实验室/音频钩子）的基础上，新增 `getAudioDynamicsState`、`setDynamicAudioEnabled`、`setMasterVolume` 共 `3` 个自动化契约钩子（总暴露方法数达 `40` 个，核心契约钩子达 `29` 个）。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：`R10`、`R11` / `AC08`。
  - 当前状态：已完成（`2026-12-12` 实测并经独立复核通过：`T4_05_UI_CONTROLS_LAB_PRESET_AND_40_HOOKS_OK: 40 hooks 8 js_modules`、`AC08_STATIC_UI_XSS_AND_40_HOOKS_OK js_modules= 8 hooks= 40`、`AC02_SKILL02_EXHAUSTED_19X9_OK hits=20`；0 危险 HTML 注入、DOM ID 闭合、CSS 花括号配平且 Chrome `1440×900` 实测 `overlapPx2=0`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T4-01`–`T4-05` 全部前后端代码与工作台 UI 升级）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in \
  Megumin_Live2D_Studio/js/audio-dynamics.js \
  Megumin_Live2D_Studio/js/choreography-director.js \
  Megumin_Live2D_Studio/js/motion-choreography.js \
  Megumin_Live2D_Studio/js/physics-engine.js \
  Megumin_Live2D_Studio/js/lipsync-engine.js \
  Megumin_Live2D_Studio/js/live2d-stage.js \
  Megumin_Live2D_Studio/js/tts-audio-bus.js \
  Megumin_Live2D_Studio/js/dialogue-controller.js; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "$esm_mod"
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, re, subprocess

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
studio = pathlib.Path("Megumin_Live2D_Studio")
html = (studio / "index.html").read_text(encoding="utf-8")
css = (studio / "style.css").read_text(encoding="utf-8")
srv_py = (studio / "server.py").read_text(encoding="utf-8")

# 1) 8 pure ESM modules under js/ & embedded module script syntax check
js_files = sorted((studio / "js").glob("*.js"))
assert len(js_files) == 8, f"Expected 8 js/*.js modules (7 baseline + audio-dynamics.js), got {[p.name for p in js_files]}"
module_scripts = re.findall(r'<script\s+type="module"[^>]*>([\s\S]*?)</script>', html)
assert module_scripts, "Missing <script type='module'> in index.html"
for idx, mod_src in enumerate(module_scripts, 1):
    r = subprocess.run([jsc_bin, "-e", f"checkModuleSyntax({json.dumps(mod_src)});"], text=True, capture_output=True)
    assert r.returncode == 0, f"index.html module script #{idx} syntax error: {r.stdout} {r.stderr}"

# 2) DOM ID closure, new controls, renamed 00_Skill_02 label & CSS brace balance
defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
assert not (used_ids - defined_ids), f"Missing DOM IDs referenced via $(): {sorted(used_ids - defined_ids)}"
for req_id in ("chkDynamicAudio", "masterVolume", "labModePanel"):
    assert req_id in defined_ids, f"Missing required Task 4 UI control ID: #{req_id}"

assert "爆炎咏唱 02" not in html and "爆炎咏唱 02" not in srv_py, "Stale label '爆炎咏唱 02' remained in index.html or server.py"
assert "爆裂虚脱" in html and "exhausted" in html, "Missing '爆裂虚脱' / 'exhausted' UI preset in index.html"
assert css.count("{") == css.count("}"), "Unbalanced braces in style.css"

# 3) Zero unsafe HTML injection sinks across index.html + all 8 js/*.js modules
unsafe_dom_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for fe_path in [studio / "index.html", *js_files]:
    assert not unsafe_dom_re.search(fe_path.read_text(encoding="utf-8")), f"Unsafe HTML sink in {fe_path}"

# 4) All 40 window.__MEGUMIN_STUDIO__ hooks (29 core hooks + 11 lab/audio hooks)
all_40_hooks = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setAudioOutputDriver", "retryBlockedAudio",
    "setLipSyncMode", "setFraming", "playDemoSample", "triggerSynthStream",
    "triggerSynthFull", "stopAudio", "playMotion", "toggleExpression",
    "sendChatMessage", "interruptDialogue", "getChatState",
    "getDialogueHistory", "getCurrentSubtitle", "setStudioMode", "applyEmotion",
    "setVoiceLangMode", "getVoiceLangMode", "getMemoryProfile", "clearDialogueHistory",
    "getMotionLabState", "setMotionTemplate", "setPhysicsPreset",
    "setMotionLabTuning", "triggerIdleMicroAction", "triggerPhysicsDemo",
    "getPhysicsTelemetry", "runMotionRehearsal", "stopMotionRehearsal",
    "getDirectorState", "previewDirectorPlan", "setDirectorSeed",
    "getAudioDynamicsState", "setDynamicAudioEnabled", "setMasterVolume",
]
for h in all_40_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", html), f"Missing __MEGUMIN_STUDIO__ hook: {h}"

print("T4_05_UI_CONTROLS_LAB_PRESET_AND_40_HOOKS_OK:", len(all_40_hooks), "hooks", len(js_files), "js_modules")
PY
```

  - 预期输出：终端打印 `T4_05_UI_CONTROLS_LAB_PRESET_AND_40_HOOKS_OK: 40 hooks 8 js_modules`，退出码为 `0`。

- [x] T4-06 Task 4 全量双 Python + 裸 `jsc -m` 离线回归测试矩阵与宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` 全链路在线验收及交接归档（覆盖 `R01, R02, R03, R04, R05, R06, R07, R08, R09, R10, R11, R12` / `AC01, AC02, AC03, AC04, AC05, AC06, AC07, AC08, AC09, AC10, AC11, AC12`）
  - 目标：新建纯标准库离线测试套件 `Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`（临时目录隔离 `LLM_ENV_FILE` 与 `LLM_MEMORY_DB_PATH`，驱动裸 `jsc -m` 子进程联合实测 `00_Skill_02` 语义解绑与 `"爆裂虚脱"` 重命名、`13` 值 `VALID_FLAVORS` 与 4 键兼容、`19×9` 正权重全可达、`exhausted` 闭眼保护与跨情绪自动释放、有声帧门控 RMS 均衡、双向情绪 dB 偏移与 `-1.0 dBFS` 软限幅、24kHz WSOLA 保调变速基频/时长/跨块连续性与 `< 2.0ms` 性能、WebAudio/HTML5 双通道与口型前置解耦、Qwen3 `temperature` 采样联动及 `#chkDynamicAudio`/`#masterVolume`/`40` 钩子契约），并对 `tests/test_task3_choreography_director.py` 仅就 `12 -> 13` 值 `VALID_FLAVORS` 与 `00_Skill_02` 归属 `chant -> exhausted` 做精确枚举对齐（零削弱既有安全/功能断言）；在 `.venv_qwen`（`3.12`）与宿主机 `python3`（`3.14`）双运行时下跑通全量 `unittest discover`（`> 107` 用例 100% 全绿）、`8/8` 裸 `jsc -m` 模块、标准库 AST 导入白名单、正式 `data/memory.sqlite3` 零污染与 `39` 处只读锚点 SHA-256 校验；随后在宿主机非沙盒环境按 [runbook.md](runbook.md) §4–§5 以隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 热重载 `:8790`（复用热态 `:18761` MLX `8bit` Worker），完成真实 `deepseek-chat` 爆裂咏唱 -> `"exhausted"` 空蓝瘫软收尾与日常 0 红眼试金石（`AC10`）、真实 MLX `8bit` TTS 句间响度均衡 + 双向情绪 dB + WSOLA 保调变速 + `-1.0 dBFS` 零削波实测（`AC11`）及桌面 Chrome `1440×900` E2E 验收（`AC12`：`40` 方法/`29` 核心钩子、`00_Skill_02` 闭眼低头与恢复换姿、`#chkDynamicAudio` ON/OFF 与 `#masterVolume` 实时切换、`wLipSync` 四轴口型开合归零、`overlapPx2 === 0`、`0` 控制台/网络错误），验毕切回生产 `:8790` 并清理 `/tmp` 临时库，回填实测证据至 `doc/task4/tasks.md` 与 `doc/task4/checklist.md`，更新 `README.md` 并追加新交接记录至 `doc/handoffs/`。
  - 相关文件：`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`doc/task4/tasks.md`、`doc/task4/checklist.md`、`doc/task4/runbook.md`、`README.md`、`doc/handoffs/README.md`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R08`、`R09`、`R10`、`R11`、`R12` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC08`、`AC09`、`AC10`、`AC11`、`AC12`。
  - 当前状态：已完成（`2026-12-12` 实测并经独立复核全绿通过：双 Python `3.12.14` `119/119 OK` 与 `3.14.6` `119/119 OK`、`8/8` 裸 `jsc -m`、`39/39` 只读锚点零改动；真实 `deepseek-chat` `AC10` 6/6 首次 JSON 合法；真实 Apple MLX `8bit` `AC11` `firstChunkMs=0.520` / `span=6.79dB` / `F0Shift<=1.19%` 与 `T4_06_OFFLINE_MATRIX_AND_HOST_E2E_OK`；真实 Chrome `1440×900` CDP E2E `40/40 hooks` / `0` 错误 / `overlapPx2=0` 与 5 张实拍截图目视复核通过；生产 `:8790` PID `47672` 与 `:18761` PID `74371` 恢复运行且正式 SQLite `rows=50, max_id=228` 与 `memory.sqlite3.pre_task4.bak` 逐行一致零污染，交接记录 [2026-12-12-task4-implemented.md](../handoffs/2026-12-12-task4-implemented.md) 已追加归档）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T4-01`–`T4-06` 离线单测编写，且宿主机 `:8790` 以隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` + 真实 `deepseek-chat` + `:18761` MLX `8bit` Worker 在线就绪，配合 [runbook.md](runbook.md) §5.3 完成 Chrome `1440×900` 核验）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# Part 1: 双 Python (3.12 + 3.14) 全量 unittest discover + 8/8 裸 jsc -m + 正式 SQLite 零污染与只读锚点门禁
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, contextlib, hashlib, importlib.util, pathlib, re, sqlite3, subprocess, sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
assert (studio / "tests/test_task4_exhausted_and_audio_dynamics.py").is_file(), "Missing Task 4 test suite"

prod_db = studio / "data/memory.sqlite3"
prod_wal = studio / "data/memory.sqlite3-wal"
pre_db_sig = (
    hashlib.sha256(prod_db.read_bytes()).hexdigest() if prod_db.is_file() else None,
    hashlib.sha256(prod_wal.read_bytes()).hexdigest() if prod_wal.is_file() else None,
)

ran_counts = {}
for py_exe in (str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "python3"):
    r = subprocess.run(
        [py_exe, "-m", "unittest", "discover", "-s", "Megumin_Live2D_Studio/tests", "-p", "test_*.py", "-v"],
        cwd=str(root),
        text=True,
        capture_output=True,
    )
    combined = r.stdout + "\n" + r.stderr
    assert r.returncode == 0, f"unittest discover failed under {py_exe}:\n{combined}"
    m_ran = re.search(r"Ran (\d+) tests", combined)
    assert m_ran and int(m_ran.group(1)) > 107, f"Expected >107 tests (107 Task 1-3 baseline + Task 4), got: {combined}"
    ran_counts[py_exe] = int(m_ran.group(1))

post_db_sig = (
    hashlib.sha256(prod_db.read_bytes()).hexdigest() if prod_db.is_file() else None,
    hashlib.sha256(prod_wal.read_bytes()).hexdigest() if prod_wal.is_file() else None,
)
assert post_db_sig == pre_db_sig, f"Production SQLite/WAL mutated during offline tests: {pre_db_sig} -> {post_db_sig}"
if prod_db.is_file():
    with contextlib.closing(sqlite3.connect(prod_db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
js_mods = sorted((studio / "js").glob("*.js"))
assert len(js_mods) == 8, f"Expected 8 js/*.js modules, got {len(js_mods)}"
for js_mod in js_mods:
    rj = subprocess.run([jsc_bin, "-m", str(js_mod)], text=True, capture_output=True)
    assert rj.returncode == 0, f"Bare jsc -m failed on {js_mod}: {rj.stdout} {rj.stderr}"

for forbidden_pkg in ("openai", "httpx", "fastapi", "uvicorn", "dotenv", "aiohttp", "flask", "jieba", "faiss", "chromadb"):
    assert importlib.util.find_spec(forbidden_pkg) is None, f"Forbidden package installed: {forbidden_pkg}"

stdlib_names = sys.stdlib_module_names
local_mods = {p.stem for p in studio.rglob("*.py")} | {"Megumin_Live2D_Studio"}
for py_path in sorted(studio.rglob("*.py")):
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

print("T4_06_PART1_OFFLINE_MATRIX_OK:", ran_counts)
PY

# Part 2: 宿主机在线 :8790 (deepseek-chat) + :18761 (Apple MLX 8bit Qwen3-TTS) 全链路契约与声学实测
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | python3 -m json.tool
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, subprocess, tempfile, urllib.request, wave, io

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
ad_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

def call_json(method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    with direct.open(req, timeout=45) as r:
        return r.status, json.loads(r.read().decode("utf-8"))

_, st = call_json("GET", "/api/status")
assert (st.get("qwen") or {}).get("loaded") is True and int(st["qwen"]["sr"]) == 24000
_, model_meta = call_json("GET", "/api/model")
m_labels = {m["name"]: m["label"] for m in model_meta["motions"]}
assert m_labels["00_Skill_02"] == "爆裂虚脱"

_, cfg = call_json("GET", "/api/llm/config")
assert cfg["ok"] and cfg["provider"] == "openai_compatible" and cfg["api_key_configured"] is True
assert "exhausted" in cfg["director_config"]["flavorRecipes"]

# Live deepseek-chat explosion -> post-explosion exhausted collapse touchstone
call_json("DELETE", "/api/chat/history?scope=session")
_, chat_res = call_json(
    "POST",
    "/api/chat",
    {"message": "惠惠，对着远处的荒野废墟来一发最华丽的爆裂魔法吧！放完我背你回去！"},
)
assert chat_res["ok"] and not chat_res.get("retried") and not chat_res.get("fallback"), chat_res
segs = chat_res["segments"]
for s in segs:
    if s.get("lang", "ja") == "ja":
        s["ja"].encode("cp932")

# Live MLX 8bit TTS WAV -> js/audio-dynamics.js chant vs exhausted loudness/speed/limiter verification
tts_req = urllib.request.Request(
    f"{base}/api/synth/qwen",
    data=json.dumps({
        "text": "エクスプロージョン！魔力が全部空っぽです……。",
        "lang": "ja",
        "precision": "8bit",
        "temperature": 0.72,
        "top_p": 0.85,
        "seed": 42,
        "max_new_tokens": 320,
    }, ensure_ascii=False).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with direct.open(tts_req, timeout=45) as resp:
    wav_bytes = resp.read()
with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
    assert wf.getframerate() == 24000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2
    raw_frames = wf.readframes(wf.getnframes())

import struct
pcm_list = list(struct.unpack(f"<{len(raw_frames)//2}h", raw_frames))
mjs_probe = r"""
import * as AD from '__AD_URI__';
import { ChoreographyDirector } from '__DIR_URI__';

const director = new ChoreographyDirector({ emotionMap: __EMAP_JSON__ });
director.setSeed(42);
const plans = director.planTurn(__SEGS_JSON__);
for (const p of plans) {
  if (p.flavor === 'chant' && p.motion === '00_Skill_02') {
    throw new Error('00_Skill_02 leaked into chant plan');
  }
  if (p.flavor === 'exhausted' && p.eyeGlowWeight !== 0) {
    throw new Error('exhausted leaked red-eye');
  }
}

const rawPcm = Int16Array.from(__PCM_JSON__);
function runFourStage(pcm16, opts) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(pcm16, opts);
    if (r && r.speakerPcm16) return r.speakerPcm16;
  }
  const prof = AD.resolveEmotionAudioProfile(opts);
  const f32 = new Float32Array(pcm16.length);
  for (let i = 0; i < pcm16.length; i++) f32[i] = pcm16[i] / 32768;
  const ws = new AD.WsolaStreamer({ sampleRate: 24000, rate: prof.speedRate });
  const a = ws.pushChunk(f32);
  const b = ws.flush();
  const st = new Float32Array(a.length + b.length);
  st.set(a, 0);
  st.set(b, a.length);
  const norm = AD.normalizeVoicedRmsMono(st, 24000).normalized;
  const g = Math.pow(10, prof.emotionOffsetDb / 20) * (opts.masterVolume ?? 1.0);
  const out = new Int16Array(norm.length);
  for (let i = 0; i < norm.length; i++) out[i] = Math.round(AD.applySoftKneeLimiterSample(norm[i] * g) * 32767);
  return out;
}
const cArr = runFourStage(rawPcm, { sampleRate: 24000, emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });
const eArr = runFourStage(rawPcm, { sampleRate: 24000, emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue' });
let peak = 0;
for (let i = 0; i < cArr.length; i++) peak = Math.max(peak, Math.abs(cArr[i]));
if (peak > 29205 || !(cArr.length < eArr.length)) {
  throw new Error('Live MLX PCM WSOLA/limiter check failed: peak=' + peak + ' cLen=' + cArr.length + ' eLen=' + eArr.length);
}
print(JSON.stringify({ ok: true, segments: plans.length, peak, chantSamples: cArr.length, exhaustedSamples: eArr.length }));
"""
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(
        mjs_probe.replace("__AD_URI__", ad_uri)
        .replace("__DIR_URI__", dir_uri)
        .replace("__EMAP_JSON__", emap_lit)
        .replace("__SEGS_JSON__", json.dumps(segs, ensure_ascii=False))
        .replace("__PCM_JSON__", json.dumps(pcm_list))
    )
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True, check=True)
    print("T4_06_OFFLINE_MATRIX_AND_HOST_E2E_OK:", r.stdout.strip().splitlines()[-1])
PY
```

  - 预期输出：Part 1 双 Python 全量 `unittest discover`（`> 107` 用例）与 `8/8` 裸 `jsc -m` 全绿、正式 SQLite 零污染；Part 2 在线 `deepseek-chat` + Apple MLX `8bit` 实测与 Chrome `1440×900` 全链路通过，终端打印 `T4_06_OFFLINE_MATRIX_AND_HOST_E2E_OK: {"ok":true,...}`，退出码为 `0`。
