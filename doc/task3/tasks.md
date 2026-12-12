# Task 3：惠惠 Live2D 表情与肢体动作解耦、强度分级与动态演出导演引擎 执行阶段

本文件按可独立复核的工程阶段拆分 Task 3 实施步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用。截至 `2026-12-12`，**Task 3 全部 `7` 个阶段（`T3-00`–`T3-06`）与全部 `13` 项验收标准（`AC00`–`AC12`）均已完成编码实施、多轮独立对抗审计（全票签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）、Task A 缺陷回炉加固与 Task B ~0.2s 低延迟流式 TTS 优化复验**（含双 Python `3.12.14` / `3.14.6` 全量 `107/107` 离线单测、7/7 裸 `jsc -m`、`19×9` 全资产解耦激活、真实 `deepseek-chat` 5 组解耦与红眼纪律试金石、Apple MLX `8bit` Qwen3-TTS 与真实 Chrome `1440×900` E2E 及实拍截图人工目视复核，现网 `:8790` PID `16179` / `:18761` PID `74371` 运行正式版且正式 SQLite 零 E2E 污染）。

- [x] T3-00 Task 3 规划五文件完整性、双向映射与语法安全门禁自检（计划文件规范 / `AC00`）
  - 目标：完成并交叉核对 `doc/task3/` 五份方案与运维文档（`spec.md`、`design.md`、`tasks.md`、`checklist.md`、`runbook.md`）及项目底座文档，确保 `spec.md` 严格仅含按序排列的五个二级标题（`目标`、`范围`、`规则`、`AC测试`、`假设`）、`R01..R12` 到 `AC01..AC12` 及实施阶段 `T3-01..T3-06` 100% 双向全覆盖无孤儿、`checklist.md` 与 `spec.md` 的 `AC00..AC12` 严格 1:1 同序且映射规则一致、`design.md` 全覆盖引用 `R01..R12` 与 `AC00..AC12`（并完整覆盖 `19` 组 `00_*` 动作与 `9` 组 `20_Expression_*` 表情及三态区分标签）；五份文档全部 `bash`、`python`、`javascript`、`json`、`sql`、`mermaid` 代码块与命令式行内反引号片段 100% 通过首行显式 `cd`、回环 `curl --noproxy 127.0.0.1`、`/bin/zsh -o BANG_HIST -o NOMATCH -n` 加引号状态机、双 Python 解释器（`.venv_qwen` 3.12 与宿主机 `python3` 3.14）`ast.parse`/`compile`（`SyntaxWarning` 升格报错）、macOS `jsc` `checkSyntax`/`checkModuleSyntax`、`json.loads` 及 Mermaid 语法门禁；全文零模板占位符、相对链接 100% 有效、零密钥泄露、未执行业务阶段与业务 AC 零提前勾选且生命周期文案严丝合缝；规划冻结期内强制校验 `Megumin_Live2D_Studio/` `48` 个受控基线文件 SHA-256 零改动（实施收口后打印当前实时扫描的 `studio_files` 受控文件数并跳过规划期代码冻结），全程锁定与 `AC00`/`AC01` 完全一致的 `30` 处只读/历史锚点 SHA-256 零改动，并对追加式 `doc/handoffs/README.md` 显式校验文件存在且全部既有历史交接行完整保留。
  - 相关文件：`doc/task3/spec.md`、`doc/task3/design.md`、`doc/task3/tasks.md`、`doc/task3/checklist.md`、`doc/task3/runbook.md`、`README.md`、`doc/project-config.md`。
  - 覆盖规则与 AC：计划文件规范 / `AC00`。
  - 当前状态：已完成（2026-12-11 初审经 4 轮三方独立对抗审查全票 `0/0/0` 通过，`studio_files=48`；2026-12-12 门禁对齐加固及 Task A/B 回炉收口终态复跑通过：将追加式 `doc/handoffs/README.md` 移出只读哈希表改为历史行完整保留断言并补齐 `models/qwen3_tts_megumin_ep4_8bit/config.json`，使 `T3-00`/`AC00`/`AC01` 精确统一锁定相同 `30` 处只读/历史锚点，全部文档与交接落盘后实跑下方门禁退出码 `0`，输出 `T3_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=63 readonly_anchors=30 handoffs_rows=11 blocks={'bash': 31, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2, 'inline_cmd': 6}`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：`doc/task3/` 五份规划文档均已落盘，全程只读不改磁盘文件且不读取 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, hashlib, json, pathlib, re, sqlite3, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
task3_docs = [
    "doc/task3/spec.md",
    "doc/task3/design.md",
    "doc/task3/tasks.md",
    "doc/task3/checklist.md",
    "doc/task3/runbook.md",
]
all_docs = ["README.md", "doc/project-config.md", *task3_docs]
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
heredoc_any_re = re.compile(r"<<'?([A-Za-z0-9_]+)'?[ \t]*\n([\s\S]*?)\n\1\b")
py_c_single_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'")
py_c_double_re = re.compile(r'(?:python3|bin/python)\s+-c\s+"([^"\\]*(?:\\.[^"\\]*)*)"')
inline_cmd_re = re.compile(
    r"^(?:cd\s+/|curl\s+|python3\s+-|Megumin_Live_Playground/\.venv_qwen/bin/python\s+|\./Megumin_Live2D_Studio/start\.sh\b|afplay\s+|lsof\s+|chmod\s+|rm\s+-f\s+|cp\s+-p\s+|mv\s+|/System/Library/Frameworks/JavaScriptCore\.framework/\S+|(?:LLM_[A-Z0-9_]+=\S+\s+)+\./Megumin_Live2D_Studio/start\.sh\b)"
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
    assert p.is_file(), f"Missing required doc: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"Template braces left in {rel}"
    assert not secret_sk_re.search(txt), f"Secret-like sk- token in {rel}"
    assert not secret_kv_re.search(txt), f"Non-empty API key assignment in {rel}"
    if rel in task3_docs:
        assert not ph_token_re.search(txt), f"Placeholder token found in {rel}"

    no_fence = fence_block_re.sub("", txt)
    no_code = inline_code_re.sub("", no_fence)
    for raw_target in link_re.findall(no_code):
        target = raw_target.strip().split()[0].split("#", 1)[0]
        if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        resolved = (p.parent / target).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

    if rel not in task3_docs:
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
            for h_idx, (tag, py_code) in enumerate(heredoc_any_re.findall(body), 1):
                if "PY" in tag.upper():
                    record_py_snippet(py_code, f"{label}_{tag}{h_idx}.py")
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

spec_txt = (root / "doc/task3/spec.md").read_text(encoding="utf-8")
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

design_txt = (root / "doc/task3/design.md").read_text(encoding="utf-8")
assert set(re.findall(r"\bR\d{2}\b", design_txt)) == set(expected_rules), "design.md R01..R12 citation mismatch"
assert set(re.findall(r"\bAC\d{2}\b", design_txt)) == set(expected_acs), "design.md AC00..AC12 citation mismatch"
for triad_label in ("已核实代码事实", "默认设计值", "估算值"):
    assert triad_label in design_txt, f"design.md missing triad classification: {triad_label}"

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
design_json_blocks = [
    json.loads(m.group(3))
    for m in fence_block_re.finditer(design_txt)
    if (m.group(2) or "").strip().lower() == "json"
]
emap_candidates = [obj for obj in design_json_blocks if isinstance(obj, dict) and "directorPools" in obj]
assert emap_candidates, "design.md missing emotion_map.json directorPools JSON block"
design_emap = emap_candidates[0]
pos_motions, pos_exprs = set(), set()

def _collect_pool_node(node: dict) -> None:
    for m_item in node.get("motions") or ():
        if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
            pos_motions.add(m_item["name"])
    for sub_list in (node.get("motionsByEmotion") or {}).values():
        for m_item in sub_list or ():
            if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
                pos_motions.add(m_item["name"])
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

tasks_no_fence = fence_block_re.sub("", (root / "doc/task3/tasks.md").read_text(encoding="utf-8"))
task_rows = re.findall(r"^- \[([ xX])\] (T3-\d{2})\b", tasks_no_fence, flags=re.M)
expected_tasks = [f"T3-{i:02d}" for i in range(0, 7)]
assert [t for _, t in task_rows] == expected_tasks, f"tasks.md order mismatch: {task_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T3-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules, impl_acs, t00_acs = set(), set(), set()
t00_checked = False
checked_biz_stages = []
unrun_phrase = "计划，" + "未执行"
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T3-\d{2})\b", blk)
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
    if sid == "T3-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(re.findall(r"\bR\d{2}\b", cov))
        impl_acs.update(re.findall(r"\bAC\d{2}\b", cov))

assert t00_acs == {"AC00"}, f"T3-00 AC mapping mismatch: {t00_acs}"
assert impl_rules == set(expected_rules), f"Impl stages rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"Impl stages AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_no_fence = fence_block_re.sub("", (root / "doc/task3/checklist.md").read_text(encoding="utf-8"))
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
has_pre_task3_backup = (studio_root / "data/backups/task3_baseline/manifest.sha256.json").is_file()
if (not (t00_checked and ac00_checked)) or (not has_pre_task3_backup):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked before T3-00/AC00 pass and task3_baseline backup exists: {checked_biz_stages} / {checked_biz_acs}"
    )

expected_studio_48 = {
    "Megumin_Live2D_Studio/.env.example": "52a60fea05c952372f70cbc97338e978ee85a705cd73c06f525c11e625dad233",
    "Megumin_Live2D_Studio/assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "Megumin_Live2D_Studio/config/emotion_map.json": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "Megumin_Live2D_Studio/config/llm_config.json": "461d99f973a850c51d2fe71002956a89f5d9fcbf3ac1a4ec706228e830744b12",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.online_snapshot.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_hardening.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_oos_polish.bak": "2dd10136c2ded8d4638d3b150886f001fa8bba6a914f671cc01484b8956ac263",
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
    "Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json": "79e82900352443f6e4e9020a9190d8eba5c58a7ad7690aeb2f96e8bece9c5af7",
    "Megumin_Live2D_Studio/data/knowledge/lore_chunks.json": "7ed1e90f371299a5ab817eda4a7ff16a0e0776505db464e0068afd2fe22755b8",
    "Megumin_Live2D_Studio/data/memory.sqlite3": "7f2db0c25a0f9908de55f99f686f59eb79d2610fcdeec8aa2d16db0e909aced4",
    "Megumin_Live2D_Studio/index.html": "4eb78298ead520b26b2dbcc1bb1ba1493308d81ba1bad74057d250f4dac53383",
    "Megumin_Live2D_Studio/js/dialogue-controller.js": "15dbfddf662f546074595bbc077462ad492852f98e2be480378ec0d17d22833b",
    "Megumin_Live2D_Studio/js/lipsync-engine.js": "decbc483fc1cad9650276d34f43e8d06cb9332f1b0932ce4d4226aba976504e0",
    "Megumin_Live2D_Studio/js/live2d-stage.js": "023e19c48aba015d65fb43258f1cd697257587409f02f75e083febbc41aea4d1",
    "Megumin_Live2D_Studio/js/motion-choreography.js": "ce6302762c650f02b7106d3b28a73d9a7e9c1587188f94db4f8a87fc41c3eda2",
    "Megumin_Live2D_Studio/js/physics-engine.js": "92fa112cbbb1b56ddfe2c27176c788722404320e689c28dd15e2148555e5149f",
    "Megumin_Live2D_Studio/js/tts-audio-bus.js": "ddea53d09fc2310a947d81f67678b624dc4665814722c15bb4710ca2e2812112",
    "Megumin_Live2D_Studio/llm_client.py": "70b89500290d9af88afc9f537fdc00e1bcdd2c4cefa0119d450361f1c52a245f",
    "Megumin_Live2D_Studio/memory_store.py": "a5d60366d3cdb5b0e81be4b40a0af7118a994a297e2c5cc7afcbe9e26f8b070a",
    "Megumin_Live2D_Studio/prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "Megumin_Live2D_Studio/prompts/persona.txt": "e2452037b1c39fc4f69bf7cd5912719381910e0c9a9e820205dff6a2c2ea6ffe",
    "Megumin_Live2D_Studio/rag_retriever.py": "6da7c21c3fce28004cdb41d81e48227842cde421d0f3c7f6068f03af0bf51a77",
    "Megumin_Live2D_Studio/scripts/build_knowledge.py": "97cd7a212c626e823143dae8e78a9167038c8030578ae49e3d604f8573d17b8e",
    "Megumin_Live2D_Studio/server.py": "ab9c63dcaea728e572052018dfe1551b32bc46bccb30e9d9a64a13c650281929",
    "Megumin_Live2D_Studio/start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "Megumin_Live2D_Studio/style.css": "1a857f63c9cba8a35e5353d5104b7bb03f9d043369f259279d321a475c91a68c",
    "Megumin_Live2D_Studio/tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "Megumin_Live2D_Studio/tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py": "1539e9a8fb1fde04ba6988cce20c03262a681fbba70c71e0f59bade6e3ad404c",
    "Megumin_Live2D_Studio/vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "Megumin_Live2D_Studio/vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "Megumin_Live2D_Studio/vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "Megumin_Live2D_Studio/vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "Megumin_Live2D_Studio/vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
in_planning_phase = (
    (not has_pre_task3_backup)
    or (not t00_checked)
    or (not ac00_checked)
    or (not checked_biz_stages and not checked_biz_acs)
)
actual_studio = {}
for p in sorted(studio_root.rglob("*")):
    rel_parts = p.relative_to(studio_root).parts
    if "__pycache__" in p.parts or p.name in (".DS_Store", ".env") or "logs" in rel_parts or p.name.endswith(("-wal", "-shm")):
        continue
    if p.is_file():
        actual_studio[str(p.relative_to(root))] = (
            hashlib.sha256(p.read_bytes()).hexdigest() if in_planning_phase else ""
        )
if in_planning_phase:
    assert actual_studio == expected_studio_48, (
        f"Megumin_Live2D_Studio modified during planning: diff={set(actual_studio.items()) ^ set(expected_studio_48.items())}"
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
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
}
assert len(readonly_sha256) == 30, f"Expected exactly 30 immutable readonly anchors, got {len(readonly_sha256)}"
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

assert checked_blocks["bash"] >= 20, f"Expected >=20 bash blocks across task3 docs, got {checked_blocks}"
print(
    "T3_00_AC00_PLAN_GATE_OK:",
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

  - 预期输出：终端打印 `T3_00_AC00_PLAN_GATE_OK: docs=7 rules=12 acs=13 studio_files=<当前受控文件数(规划冻结期为48,实施后按实时目录扫描>=48)> readonly_anchors=30 handoffs_rows=<当前交接索引行数>=10 blocks={...}`，退出码为 `0`。

- [x] T3-01 轻量语义协议（`intensity` + `flavor`）向后兼容扩展、`L0` 人设示例与红眼冷却联动（覆盖 `R01, R02, R03, R04` / `AC02, AC03`）
  - 目标：在先按 [runbook.md](runbook.md) §1 完成 `data/backups/task3_baseline/` 9 文件备份与 `memory.sqlite3.pre_task3.bak` 在线热快照的前提下，于 `Megumin_Live2D_Studio/llm_client.py` 增量扩展可选 `intensity`（`"low" | "mid" | "high"`）与 12 值 `flavor`（`"default" | "gentle" | "smug" | "serious" | "doubt" | "puzzle" | "wry" | "bluff" | "sulk" | "fierce" | "flustered" | "chant"`）校验与归一化——当输入段落未显式传入 `intensity`/`flavor`（以及降级 `fallback` 段）时，`parse_and_validate_segments()` 严格保持精确 4 键 `{"ja", "zh", "emotion", "lang"}` 输出以 100% 兼容既有 `65` 个离线单测断言，当显式传入 `intensity` 或 `flavor` 时清洗并保留合法枚举（非法值平滑回落默认规则），同时导出 `resolve_segment_choreography()` 将任意 4~6 键段落统一水合为完整 6 键 `{ja, zh, emotion, lang, intensity, flavor}`（无活跃风味 `neutral -> "low"`，其余 `-> "mid"`，风味默认 `"default"`），在 `get_public_config()` / `to_public_dict()` 中将 `cfg["emotions"]` 严格过滤为 `8` 个顶层 `VALID_EMOTIONS` 键（保持 `len(cfg["emotions"]) == 8` 以 100% 兼容 `tests/test_task1_llm.py:751`）并以并列字段 `cfg["director_config"]` 下发完整解耦配置，同步更新 `build_retry_correction_prompt()` 与 `generate_mock_segments()`（保持「混语 → 中文 → 日语」优先级与既有情绪序列断言不变，增量产出丰富强度与风味样本）；在 `memory_store.py` 使 `MemoryStore` / `SQLiteMemoryStore` 滑窗无损透传可选 `intensity`/`flavor` 且免迁移兼容既有 4 键 SQLite 历史行；升级 `prompts/persona.txt`（保持 `trailing_system` 下 `messages[0]` 字节级静态前缀、10 项 29 卷考据锚点、`eyeGlow:true` 文本、1 段/`>=3` 段单情绪/5 段 `>=4` 情绪/`lang:"zh"` 示例形态、`cp932` 纯度与古风禁词零回退）示范 `intensity` + `flavor` 与解耦红眼纪律，并将 `rag_retriever.py:_detect_cooldown()` 近 `2` 轮红眼冷却扩展至 `emotion == "excited"` 或 `emotion == "angry"` 且 `flavor == "fierce"` 的轮次（同时保留 `COOLDOWN_GUARD_TEXT` 既有 `'红眼冷却'` / `'严禁输出 "excited"'` / `'proud'` 测试锚点子串并在冷却期将 Few-Shot 中 `angry+fierce` 降级为 `angry+serious`）。
  - 相关文件：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/rag_retriever.py`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04` / `AC02`、`AC03`。
  - 当前状态：已完成（2026-12-12，先完成 Phase 0 9 文件基线备份 `TASK3_BASELINE_BACKUP_OK: 9 files` 与 `memory.sqlite3.pre_task3.bak` `0o444` 热快照；实跑下方 `T3-01` 与 `AC02`/`AC03` 均退出码 `0`，输出 `T3_01_PROTOCOL_PERSONA_AND_COOLDOWN_OK: 6 examples`、`AC02_PROTOCOL_4KEY_6KEY_AND_SQLITE_COMPAT_OK`、`AC02_CONTROLLER_HYDRATE_4KEY_6KEY_OK`、`AC03_PERSONA_PREFIX_CACHE_MOCK_AND_COOLDOWN_OK examples= 6`；后端独立审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T3-01` 后端模块与 `persona.txt` 升级，全程在临时目录隔离 SQLite 与 `.env`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/llm_client.py \
  Megumin_Live2D_Studio/memory_store.py \
  Megumin_Live2D_Studio/rag_retriever.py
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, os, pathlib, re, sys, tempfile
from unittest import mock
sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client
from memory_store import MemoryStore, SQLiteMemoryStore
from rag_retriever import MeguminRagRetriever

# 1) Exact 4-key backward compatibility when intensity/flavor omitted
s4, e4 = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "（杖を掲げて）我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": " PROUD "}]}, ensure_ascii=False)
)
assert not e4 and s4 == [{"ja": "我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud", "lang": "ja"}], s4
assert llm_client.resolve_segment_choreography(s4[0]) == {
    "ja": "我が名はめぐみん！",
    "zh": "吾名惠惠！",
    "emotion": "proud",
    "lang": "ja",
    "intensity": "mid",
    "flavor": "default",
}
assert llm_client.resolve_segment_choreography({"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"})["intensity"] == "low"

# 2) Explicit intensity + 12-enum flavor cleaning & invalid smooth fallback
s6, e6 = llm_client.parse_and_validate_segments(
    json.dumps(
        {
            "segments": [
                {"ja": "ふふん、当然です！", "zh": "哼哼，那当然！", "emotion": "proud", "intensity": " MID ", "flavor": " BLUFF "},
                {"ja": "静かに待ちますね。", "zh": "我安静等着哦。", "emotion": "neutral", "intensity": "ULTRA", "flavor": "UNKNOWN_FLAVOR"},
            ]
        },
        ensure_ascii=False,
    )
)
assert not e6 and s6 and len(s6) == 2
assert s6[0]["intensity"] == "mid" and s6[0]["flavor"] == "bluff"
assert s6[1]["intensity"] == "low" and s6[1]["flavor"] == "default"

# 3) MemoryStore & SQLiteMemoryStore 4-key + 6-key coexistence in isolated temp DB
with tempfile.TemporaryDirectory() as td:
    db_p = os.path.join(td, "t3_01.sqlite3")
    st1 = SQLiteMemoryStore(db_path=db_p, max_turns=10)
    st1.append_turn("旧四键测试", s4)
    st1.append_turn("新六键测试", s6)
    st1.close()
    st2 = SQLiteMemoryStore(db_path=db_p, max_turns=10)
    hist = st2.get_history()
    assert set(hist[0]["segments"][0].keys()) == {"ja", "zh", "emotion", "lang"}
    assert hist[1]["segments"][0]["flavor"] == "bluff" and hist[1]["segments"][0]["intensity"] == "mid"
    st2.close()

# 4) persona.txt canon anchors, eyeGlow:true regex, cp932 & banned words
persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
for anchor in ("爆炎", "16~17", "芸芸", "ウォルバク", "首領", "副首領", "银发盗贼团", "巴尼尔", "angry", "lang", "intensity", "flavor"):
    assert anchor in persona, f"Missing persona anchor: {anchor}"
assert re.search(r"eyeGlow\s*:\s*true", persona), "Missing eyeGlow:true compatibility anchor"

bad_ja = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "..."
)
archaic_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")
examples = []
for idx, raw_ln in enumerate(persona.splitlines(), 1):
    sln = raw_ln.strip()
    if sln.startswith("{") and '"segments"' in sln:
        segs, err = llm_client.parse_and_validate_segments(sln, max_segments=6)
        assert not err and segs, f"Invalid persona example at L{idx}: {err}"
        for seg in segs:
            if seg["lang"] == "ja":
                assert 30 <= len(seg["ja"]) <= 95, f"L{idx} ja len={len(seg['ja'])}"
                assert all(w not in seg["ja"] for w in bad_ja), f"L{idx} bad word in {seg['ja']}"
                assert not archaic_re.search(seg["ja"]) and not bare_boku_re.search(seg["ja"])
                seg["ja"].encode("cp932")
        examples.append(segs)
assert len(examples) >= 3
assert {s["emotion"] for ex in examples for s in ex} == set(llm_client.VALID_EMOTIONS)
assert any("intensity" in s or "flavor" in s for ex in examples for s in ex)

# 5) rag_retriever red-eye cooldown sync on angry + fierce
retriever = MeguminRagRetriever()
r_fierce = retriever.retrieve(
    "再来一发爆裂魔法咏唱",
    recent_turns=[{"user": "底线挑衅", "segments": [{"ja": "許しませんよ！", "zh": "绝不原谅！", "emotion": "angry", "lang": "ja", "intensity": "high", "flavor": "fierce"}]}],
    token_budget=750,
)
assert r_fierce.cooldown_active is True, "Expected cooldown_active=True after angry+fierce red-eye turn"

# 6) get_public_config preserves 8-key emotions while exposing full director_config (with isolated LLM_ENV_FILE)
with tempfile.TemporaryDirectory() as td_cfg:
    iso_env = os.path.join(td_cfg, "t3_01_iso.env")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
        pub_cfg = llm_client.StatelessLLMClient().get_public_config()
assert len(pub_cfg["emotions"]) == 8 and set(pub_cfg["emotions"].keys()) == set(llm_client.VALID_EMOTIONS)
assert isinstance(pub_cfg.get("director_config"), dict) and "directorPools" in pub_cfg["director_config"]
print("T3_01_PROTOCOL_PERSONA_AND_COOLDOWN_OK:", len(examples), "examples")
PY
```

  - 预期输出：终端打印 `T3_01_PROTOCOL_PERSONA_AND_COOLDOWN_OK: ... examples`，退出码为 `0`。

- [x] T3-02 全资产解耦编排配置（19 动作 × 9 表情）与纯 ESM 演出导演引擎 `choreography-director.js` 实现（覆盖 `R01, R05, R06, R07` / `AC04, AC05, AC06`）
  - 目标：在 `Megumin_Live2D_Studio/config/emotion_map.json` 中完整保留顶层 `8` 大情绪既有 5 字段（`label`、`motion`、`expression`、`eyeGlow`、`exprOnly`），增量定义覆盖 `server.py:build_model_metadata()` 导出的全部 `19` 组 `00_*` 肢体动作（激活全部 `11` 组原闲置动作：`00_Happy_02`、`00_Appeal_01`、`00_Skill_01`、`00_Skill_02`、`00_Anger_02`、`00_Anger_03`、`00_Cry_01`、`00_Doubt_01`、`00_Puzzle_01`、`00_Serious_01`、`00_Upset_01`）与全部 `9` 组 `20_Expression_*` 表情叠加层的 `directorPools` 与 `flavorRecipes` 跨系混搭规则（含 `bluff`、`wry`、`sulk`、`doubt`、`fierce`、`chant` 等原著配方，并为 `chant`/`sulk`/`fierce` 声明 `allowedEmotions`）；新建零顶层 DOM 全局依赖、100% 兼容裸 macOS `jsc -m` 的纯 ES Module `Megumin_Live2D_Studio/js/choreography-director.js`（导出 `ChoreographyDirector` 及语义归一辅助函数），实现可设种确定性 PRNG（`setSeed(seed)`）与运行期随机抽签、`(emotion, intensity, flavor)` 加权候选采样（`exprWeight` 按强度档位约束至 `"low"` `0.60..0.85`、`"mid"` `0.85..1.00`、`"high"` `1.00`，红瞳按唯一优先级定档且单轮 `<= 2` 段，`angry` 全风味禁笑脸）、滑动窗口 `N=3` 非待机动作防复读冷却，以及单轮 `1..K` 多段「Body-Hold & Face-First（锁身换脸）」状态机（平缓延续与同家族无高燃拐点段输出 `bodyHeld: true`，段 `0`、中/高强度风味拐点及从高燃/爆发/离散特殊动作 `00_Skill_01`/`00_Skill_02`/`00_Excite_01`/`00_Anger_03`/`00_Surprise_01`/`00_Anger_02`/`00_Cry_01` 跨情绪退出段输出 `bodyHeld: false` 切换释放全身动作，播毕平滑回落 `neutral`）。
  - 相关文件：`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/js/choreography-director.js`。
  - 覆盖规则与 AC：`R01`、`R05`、`R06`、`R07` / `AC04`、`AC05`、`AC06`。
  - 当前状态：已完成（2026-12-12，裸 `jsc -m` 零 DOM 加载通过；实跑下方 `T3-02` 与 `AC04`/`AC05`/`AC06` 均退出码 `0`，输出 `T3_02_FULL_19X9_POOLS_AND_DIRECTOR_OK`、`AC04_EMOTION_MAP_19_MOTIONS_9_EXPRESSIONS_REACHABLE_OK motions=19 expressions=9 newly_unlocked=11 public_emotions=8`、`AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK`、`AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK`；Round 3 前端审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T3-02` 配置池与 `js/choreography-director.js` 开发）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/choreography-director.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, subprocess, sys, tempfile
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

meta = server.build_model_metadata()
model_motions = {m["name"] for m in meta["motions"]}
model_exprs = {e["name"] for e in meta["expressions"]}
assert len(model_motions) == 19 and len(model_exprs) == 9

emap_path = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json")
emap = json.loads(emap_path.read_text(encoding="utf-8"))
for emo in ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
    entry = emap[emo]
    for k in ("label", "motion", "expression", "eyeGlow", "exprOnly"):
        assert k in entry, f"Legacy key {k} missing in emotion_map[{emo}]"

pos_motions, pos_exprs = set(), set()

def collect_pool_assets(node: dict) -> None:
    for m_item in node.get("motions") or ():
        if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
            pos_motions.add(m_item["name"])
    for sub_list in (node.get("motionsByEmotion") or {}).values():
        for m_item in sub_list or ():
            if isinstance(m_item, dict) and isinstance(m_item.get("name"), str) and float(m_item.get("weight", 0)) > 0:
                pos_motions.add(m_item["name"])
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

for emo_tiers in (emap.get("directorPools") or {}).values():
    if isinstance(emo_tiers, dict):
        for tier_node in emo_tiers.values():
            if isinstance(tier_node, dict):
                collect_pool_assets(tier_node)
for recipe_node in (emap.get("flavorRecipes") or {}).values():
    if isinstance(recipe_node, dict):
        collect_pool_assets(recipe_node)

assert pos_motions == model_motions, f"Unreachable/unknown motions in directorPools: {pos_motions ^ model_motions}"
assert pos_exprs == model_exprs, f"Unreachable/unknown expressions in directorPools: {pos_exprs ^ model_exprs}"

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_json_lit = json.dumps(emap, ensure_ascii=False)

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });

// 1) Deterministic seed reproducibility
director.setSeed(42);
const seqA = director.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'proud', intensity: 'low', flavor: 'wry' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
]);
director.setSeed(42);
const seqB = director.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'proud', intensity: 'low', flavor: 'wry' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
]);
if (JSON.stringify(seqA) !== JSON.stringify(seqB)) {
  throw new Error('Seed 42 non-deterministic: ' + JSON.stringify({ seqA, seqB }));
}

// 2) Multi-segment Body-Hold & Face-First cadence
const calmTurn = director.planTurn([
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'happy', intensity: 'low', flavor: 'default' },
  { emotion: 'happy', intensity: 'mid', flavor: 'gentle' },
]);
if (!calmTurn[1].bodyHeld || !calmTurn[2].bodyHeld) {
  throw new Error('Expected bodyHeld=true on mild continuations: ' + JSON.stringify(calmTurn));
}
if (!(calmTurn[0].exprWeight >= 0.60 && calmTurn[0].exprWeight <= 0.85)) {
  throw new Error('Expected low intensity exprWeight in 0.60..0.85: ' + calmTurn[0].exprWeight);
}

const arcTurn = director.planTurn([
  { emotion: 'surprised', intensity: 'mid', flavor: 'default' },
  { emotion: 'angry', intensity: 'mid', flavor: 'default' },
  { emotion: 'angry', intensity: 'low', flavor: 'default' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'shy', intensity: 'low', flavor: 'bluff' },
]);
if (
  !arcTurn[2].bodyHeld ||
  arcTurn[3].bodyHeld !== false ||
  arcTurn[4].bodyHeld !== false ||
  arcTurn[4].eyeGlowWeight !== 0
) {
  throw new Error('Expected seg 2 bodyHeld=true, seg 3 climax bodyHeld=false, seg 4 post-climax release bodyHeld=false & eyeGlowWeight=0: ' + JSON.stringify(arcTurn));
}

print('T3_02_DIRECTOR_JSC_OK');
"""
mjs_run = mjs_test.replace("__DIR_URI__", dir_uri).replace("__EMAP_JSON__", emap_json_lit)
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_run)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T3_02_DIRECTOR_JSC_OK" in r.stdout, f"{r.stdout} {r.stderr}"

print("T3_02_FULL_19X9_POOLS_AND_DIRECTOR_OK")
PY
```

  - 预期输出：终端打印 `T3_02_FULL_19X9_POOLS_AND_DIRECTOR_OK`，退出码为 `0`。

- [x] T3-03 Live2D 舞台连续权重面叠、分级红瞳夹逼与 `00_Anger_02` 离散网格冲突保护（覆盖 `R01, R08` / `AC07`）
  - 目标：在保持 `Megumin_Live2D_Studio/js/live2d-stage.js` 100% 裸 `jsc -m` 无 DOM 可加载性（构造函数支持无参 `new MeguminLive2DStage()`）的前提下，扩展 `setExpressionOverlay()`、`_updateAndApplyOverlays()`、`_clampParamLightSafety()`、`getOverlayTelemetry()`（暴露 `coreParamSnapshot` 实时读取 `PARAM_LIGHT`、`PARAM_EYE_01`、`PARAM_EYE_02`、`PARAM_MOUTH_01`、`PARAM_MOUTH_02`、`PARAM_TEAR_01`）及新增 `preloadDirectorPlan()` / `applyDirectorPlan()` 以支持独立连续 `exprWeight`（`0.0..1.0`）与 `eyeGlowWeight`（`0.0..1.0`）叠加目标；落实三项舞台底层安全守卫：（1）红瞳（`20_Expression_Eye_01`）资格与愤怒禁笑脸二次硬守卫——仅放行 `excited` 高燃/咏唱（`"mid"` `0.92..1.0`、`"high"` `1.0`）、`angry` + `flavor === "fierce"` 严肃威慑（`0.85..1.0`）及低强度中二共鸣微闪（`excited + low` 或 `proud + chant`，`0.45..0.60`），其余 `happy`、`sad`、`shy`、`surprised`、`neutral` 与普通 `proud` 强制 `eyeGlowWeight = 0`，且 `angry` 全风味（无论是否亮红瞳）一律严禁配 `20_Expression_Smile_01` 或 `20_Expression_Puzzle_02` 笑脸防穿帮；（2）`PARAM_LIGHT` 实时红瞳权重门控与双点安全上限夹逼（`<= 30.0`）——每帧按当前 `Eye_01` 权重 `eyeW` 控制底座 `PARAM_LIGHT`（`eyeW == 0` 时压零 `00_Skill_01` 内置 `30->15` 残余红光），并在 `_updateAndApplyOverlays` 与 `idleChoreographer.applyPostPhysics` 之后通过 `_clampParamLightSafety` 双重夹逼 `<= 30.0` 防过曝；（3）针对激活离散替换眼/口网格与原生泪光的基础动作（`00_Anger_02` 的 `PARAM_EYE_02: 1.0, PARAM_MOUTH_02: 0.934, PARAM_TEAR_01: 1.0` 及 `00_Cry_01` 的 `PARAM_TEAR_01: 1.0, PARAM_TEAR_LEAP_01: 1.0`）实施离散/连续双分支防覆盖掩码，屏蔽面叠层强写 `PARAM_EYE_01: 1.0` / `PARAM_TEAR_*: 0.0`，同时完整保留活跃发声期（`blendWeight > 0.002`）`_applyLipSync()` 对 `wLipSync` 四轴口型的接管并在静默后恢复。
  - 相关文件：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/motion-choreography.js`（如需复用角色分类常量）。
  - 覆盖规则与 AC：`R01`、`R08` / `AC07`。
  - 当前状态：已完成（2026-12-12，`motion-choreography.js` 等 5 份未改基线模块 SHA-256 零改动，全部 7 个 `/js/*.js` 裸 `jsc -m` 通过；实跑下方 `T3-03` 与 `AC07` 均退出码 `0`，输出 `T3_03_ALL_STAGE_GUARDS_OK`、`AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK`；含 Round 2/3 `#chkExprOnly` 开关后 `bodyHeld` 目标动作恢复及关闭红瞳同步清零 `M-4_crimson_twinkle` 收口，Round 3 前端审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T3-02` 与 `T3-03` 舞台参数混音及守卫实现）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/motion-choreography.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/live2d-stage.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, subprocess, sys, tempfile
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
stage_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/live2d-stage.js").resolve())
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
meta_lit = json.dumps(server.build_model_metadata(), ensure_ascii=False)
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { MeguminLive2DStage } from '__STAGE_URI__';
import { ChoreographyDirector } from '__DIR_URI__';

const modelMeta = __META_JSON__;
const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });

// 1) Exhaustive 8 x 12 x 3 red-eye & anti-smile-clash matrix
const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const flavors = ['default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle', 'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant'];
const intensities = ['low', 'mid', 'high'];
const forbiddenRedEmos = new Set(['neutral', 'happy', 'sad', 'shy', 'surprised']);

for (const emotion of emotions) {
  for (const flavor of flavors) {
    for (const intensity of intensities) {
      const [plan] = director.planTurn([{ emotion, intensity, flavor }]);
      const wEye = plan.eyeGlowWeight;
      if (forbiddenRedEmos.has(emotion) && wEye > 0) {
        throw new Error('Forbidden red-eye on ' + JSON.stringify({ emotion, intensity, flavor, plan }));
      }
      if (emotion === 'excited') {
        if (intensity === 'low' && !(wEye >= 0.45 && wEye <= 0.60)) {
          throw new Error('excited+low must light 0.45..0.60 red-eye: ' + JSON.stringify(plan));
        }
        if (intensity === 'mid' && !(wEye >= 0.92 && wEye <= 1.0)) {
          throw new Error('excited+mid must light 0.92..1.0 red-eye: ' + JSON.stringify(plan));
        }
        if (intensity === 'high' && wEye !== 1.0) {
          throw new Error('excited+high must light 1.0 red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'proud') {
        if (flavor === 'chant') {
          if (!(wEye >= 0.45 && wEye <= 0.60)) {
            throw new Error('proud+chant must light 0.45..0.60 red-eye: ' + JSON.stringify(plan));
          }
        } else if (wEye > 0) {
          throw new Error('Ordinary proud must not light red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'angry') {
        if (plan.expression === '20_Expression_Smile_01' || plan.expression === '20_Expression_Puzzle_02') {
          throw new Error('Angry must never pair with smile face: ' + JSON.stringify({ flavor, intensity, plan }));
        }
        if (flavor === 'fierce') {
          if (!(wEye >= 0.85 && wEye <= 1.0)) {
            throw new Error('angry+fierce must light 0.85..1.0 red-eye: ' + JSON.stringify(plan));
          }
        } else if (wEye > 0) {
          throw new Error('Non-fierce angry must not light red-eye: ' + JSON.stringify(plan));
        }
      }
    }
  }
}

const fiveExcited = director.planTurn([
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'excited', intensity: 'high', flavor: 'default' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'excited', intensity: 'mid', flavor: 'default' },
  { emotion: 'excited', intensity: 'high', flavor: 'default' },
]);
const redTurnCount = fiveExcited.filter((p) => p.eyeGlowWeight > 0).length;
if (redTurnCount !== 2) {
  throw new Error('Expected per-turn red-eye budget cap === 2, got ' + redTurnCount);
}

// 2) Stage overlay blending, PARAM_LIGHT <= 30.0 clamp + 0-gate, and 00_Anger_02 discrete mesh guard
const stage = new MeguminLive2DStage();
stage.modelMeta = modelMeta;
stage.setEmotionMap(emotionMap);

const coreValues = new Map([
  ['PARAM_LIGHT', 30.0],
  ['PARAM_EYE_01', 0.0],
  ['PARAM_EYE_02', 1.0],
  ['PARAM_EYE_05', 0.0],
  ['PARAM_MOUTH_01', 0.0],
  ['PARAM_MOUTH_02', 0.934],
  ['PARAM_TEAR_01', 1.0],
  ['PARAM_TEAR_LEAP_01', 0.0],
  ['PARAM_MOUTH_OPEN_Y', 0.0],
  ['PARAM_MOUTH_FORM_01', 0.0],
]);
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};
for (const pid of coreValues.keys()) {
  const isDiscrete = /^PARAM_(?:EYE|MOUTH)_0\d+$/.test(pid);
  stage.paramMap.set(pid, {
    id: pid,
    index: pid,
    min: -30.0,
    max: pid === 'PARAM_LIGHT' ? 60.0 : 2.0,
    def: 0.0,
    role: isDiscrete ? 'discrete' : 'face',
  });
}

// 00_Skill_01 (base=30.0) + Eye_01 (22.129) + M-4_crimson_twinkle (+7.5) with max=60.0 -> clamped to exact 30.0
stage._currentEmotion = 'excited';
stage.playingMotion = { name: '00_Skill_01' };
stage.setExpressionOverlay('20_Expression_Serious_01', {
  emotion: 'excited',
  flavor: 'chant',
  exprWeight: 0.9,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
stage.idleChoreographer.triggerMicroAction('M-4_crimson_twinkle');
stage.idleChoreographer.applyPrePhysics(fakeCore, null, 0.5, { isWaitMotion: false });
stage._updateAndApplyOverlays(fakeCore, 0.016);
stage.idleChoreographer.applyPostPhysics(fakeCore, 0.016);
stage._clampParamLightSafety(fakeCore);
if (Math.abs(coreValues.get('PARAM_LIGHT') - 30.0) > 1e-4) {
  throw new Error('Expected PARAM_LIGHT clamped to exact 30.0, got ' + coreValues.get('PARAM_LIGHT'));
}

// When eyeGlowWeight === 0, 00_Skill_01 residual base PARAM_LIGHT=15.0 must be suppressed to 0.0
stage.idleChoreographer.activeAct = null;
stage._currentEmotion = 'shy';
coreValues.set('PARAM_LIGHT', 15.0);
stage.setExpressionOverlay('20_Expression_Shame_01', {
  emotion: 'shy',
  flavor: 'bluff',
  exprWeight: 0.8,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Residual 00_Skill_01 PARAM_LIGHT leaked when eyeGlowWeight=0: ' + coreValues.get('PARAM_LIGHT'));
}

// 00_Anger_02 discrete eye/tear protection under Anger_01 overlay
coreValues.set('PARAM_EYE_01', 0.0);
coreValues.set('PARAM_EYE_02', 1.0);
coreValues.set('PARAM_MOUTH_01', 0.0);
coreValues.set('PARAM_MOUTH_02', 0.934);
coreValues.set('PARAM_TEAR_01', 1.0);
stage._currentEmotion = 'angry';
stage.playingMotion = { name: '00_Anger_02' };
stage.setExpressionOverlay('20_Expression_Anger_01', {
  emotion: 'angry',
  flavor: 'sulk',
  exprWeight: 0.9,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (coreValues.get('PARAM_EYE_02') !== 1.0 || coreValues.get('PARAM_EYE_01') !== 0.0 || coreValues.get('PARAM_TEAR_01') !== 1.0) {
  throw new Error('00_Anger_02 discrete eye/tear clobbered: ' + JSON.stringify(Array.from(coreValues.entries())));
}

// 00_Cry_01 native tear leap protection under Sad_01 overlay
coreValues.set('PARAM_EYE_01', 1.0);
coreValues.set('PARAM_EYE_02', 0.0);
coreValues.set('PARAM_TEAR_01', 1.0);
coreValues.set('PARAM_TEAR_LEAP_01', 1.0);
stage._currentEmotion = 'sad';
stage.playingMotion = { name: '00_Cry_01' };
stage.setExpressionOverlay('20_Expression_Sad_01', {
  emotion: 'sad',
  flavor: 'default',
  exprWeight: 1.0,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (coreValues.get('PARAM_TEAR_01') < 1.0 || coreValues.get('PARAM_TEAR_LEAP_01') < 1.0) {
  throw new Error('00_Cry_01 native tears clobbered: ' + JSON.stringify(Array.from(coreValues.entries())));
}

print('T3_03_STAGE_WEIGHTS_AND_DISCRETE_GUARD_OK');
"""
mjs_run = mjs_test.replace("__STAGE_URI__", stage_uri).replace("__DIR_URI__", dir_uri).replace("__META_JSON__", meta_lit).replace("__EMAP_JSON__", emap_lit)
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_run)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T3_03_STAGE_WEIGHTS_AND_DISCRETE_GUARD_OK" in r.stdout, f"{r.stdout} {r.stderr}"

print("T3_03_ALL_STAGE_GUARDS_OK")
PY
```

  - 预期输出：终端打印 `T3_03_ALL_STAGE_GUARDS_OK`，退出码为 `0`。

- [x] T3-04 `DialogueController` 帧同步导演接入、舞台实时遥测、预演台混搭试演与 26 钩子扩展（覆盖 `R01, R09, R10, R11` / `AC08, AC09`）
  - 目标：在 `Megumin_Live2D_Studio/js/dialogue-controller.js`（保持零顶层 DOM 依赖与 100% 裸 `jsc -m` 安全）接入 `ChoreographyDirector`：`setConfig(cfg)` 优先读取 `cfg.director_config || cfg.emotions` 下发完整解耦池（同时向 `stage.setEmotionMap` 同步情绪表），每轮对话解析 4~6 键段落并生成分段导演计划，在段 `0` `speakStream` 流式与段 `1..K-1` `synthesizeWav` 后台预取期间提前调用 `stage.preloadDirectorPlan()`，并严格锁定在每段 `onAudioStart` 音频起播首帧（及单段 TTS 异常字幕驻留分支）执行 `stage.applyDirectorPlan()`，完整兼容 `auto`/`ja`/`zh` 三档配音动态切换、`turnId` `interrupt()` 即时复位（同步重置导演轮次状态并瞬时归位 `neutral`）、`fallback: true` 平静纯文本降级与 `#chkExprOnly`（`exprOnlyMode: true` 锁定全身为 `00_Wait_01` 并置 `bodyHeld: true`，同时保留导演选出的面部 `expression`、`exprWeight` 与 `eyeGlowWeight`）；升级 `index.html` 与 `style.css`，在 `#overlayPill` 与 `#subtitleEmotionBadge` 实时展示当前解耦组合（`motion` + `expression(weight)` + `eyeGlow` + `bodyHeld`），在 `🧪 动作预演`（`#labModePanel`）新增演出导演与反差混搭试演交互区（全链路 `createElement` + `textContent` 零 `innerHTML` 防 XSS，`1440×900` 舞台零像素重叠，`🎙️ 直接配音模式` 与既有实验室能力零回归），并在 100% 保留现网全部 `34` 个 `window.__MEGUMIN_STUDIO__` 方法（含 `23` 个 Task 1+2 核心契约钩子与 `11` 个音频/实验室钩子）的基础上新增 `getDirectorState`（含从 `CoreModel` 实时采样的 `coreParamSnapshot`）、`previewDirectorPlan`、`setDirectorSeed` 共 `3` 个钩子（Task 1–3 核心契约钩子达 `26` 个，现网总暴露方法达 `37` 个）。
  - 相关文件：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：`R01`、`R09`、`R10`、`R11` / `AC08`、`AC09`。
  - 当前状态：已完成（2026-12-12，实跑下方 `T3-04`、`AC08` 与 `AC09` 静态段均退出码 `0`，输出 `T3_04_FRONTEND_TELEMETRY_LAB_AND_HOOKS_OK: 37 hooks`、`AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK`、`AC09_STATIC_ZERO_XSS_SINK_AND_37_HOOKS_OK core_hooks=26 total_hooks=37`；`index.html` 双内嵌脚本语法、170 DOM ID 闭环、零危险 HTML 注入词与 `style.css` 花括号配平全过；Round 3 前端审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T3-02`–`T3-04` 前端模块与 UI 集成）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in \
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
import json, pathlib, re, subprocess, tempfile

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { DialogueController } from '__CTRL_URI__';
import { ChoreographyDirector } from '__DIR_URI__';

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(77);

const timeline = [];
const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan) {
    timeline.push({ ev: 'preload', motion: plan.motion, bodyHeld: Boolean(plan.bodyHeld) });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan, opts = {}) {
    timeline.push({
      ev: 'apply',
      motion: plan.motion,
      expression: plan.expression,
      exprWeight: plan.exprWeight,
      eyeGlowWeight: plan.eyeGlowWeight,
      bodyHeld: Boolean(plan.bodyHeld),
      immediate: Boolean(opts.immediate),
    });
    return Promise.resolve({ motion: plan.motion });
  },
  applyEmotion(emo) {
    timeline.push({ ev: 'applyEmotion', emo });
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
      },
    };
  },
};

const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() { timeline.push({ ev: 'busStop' }); },
  speakStream(payload, opts = {}) {
    timeline.push({ ev: 'streamReq', lang: payload.lang });
    if (opts && typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return Promise.resolve({ ok: true });
  },
  synthesizeWav(payload) {
    timeline.push({ ev: 'prefetchReq', lang: payload.lang });
    return Promise.resolve({ audioBuffer: { duration: 0.05, lang: payload.lang } });
  },
  waitForPlaybackEnd() { return Promise.resolve(); },
  playDecodedBuffer(buf, opts = {}) {
    timeline.push({ ev: 'playBuf', lang: buf && buf.lang });
    if (opts && typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return Promise.resolve({ aborted: false });
  },
};

const sampleSegs = [
  { ja: '一段目です。', zh: '第一段。', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' },
  { ja: '', zh: '第二段温和延续。', emotion: 'proud', lang: 'zh', intensity: 'low', flavor: 'wry' },
  { ja: '三段目です！', zh: '第三段咏唱高潮！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
];

const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: sampleSegs }),
  }),
});

ctrl.setConfig({ emotions: { neutral: emotionMap.neutral }, director_config: emotionMap });
const dirSnap = ctrl.getDirectorState();
if (!dirSnap || typeof dirSnap !== 'object' || !dirSnap.coreParamSnapshot) {
  throw new Error('Expected getDirectorState() to include coreParamSnapshot: ' + JSON.stringify(dirSnap));
}

await ctrl.sendMessage('导演帧同步测试');
const applied = timeline.filter((x) => x.ev === 'apply');
if (applied.length < 3) {
  throw new Error('Expected >=3 applyDirectorPlan calls: ' + JSON.stringify(timeline));
}

timeline.length = 0;
ctrl.setExprOnlyMode(true);
await ctrl.sendMessage('仅切表情回退测试');
const exprOnlyApplied = timeline.filter((x) => x.ev === 'apply');
if (!exprOnlyApplied.every((x) => x.motion === '00_Wait_01')) {
  throw new Error('exprOnlyMode must lock motion to 00_Wait_01: ' + JSON.stringify(exprOnlyApplied));
}

print('T3_04_CONTROLLER_DIRECTOR_SYNC_OK');
"""
mjs_run = mjs_test.replace("__CTRL_URI__", ctrl_uri).replace("__DIR_URI__", dir_uri).replace("__EMAP_JSON__", emap_lit)
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
    tf.write(mjs_run)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "T3_04_CONTROLLER_DIRECTOR_SYNC_OK" in r.stdout, f"{r.stdout} {r.stderr}"

html = pathlib.Path("Megumin_Live2D_Studio/index.html").read_text(encoding="utf-8")
css = pathlib.Path("Megumin_Live2D_Studio/style.css").read_text(encoding="utf-8")
defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
assert not (used_ids - defined_ids), f"Missing DOM IDs: {sorted(used_ids - defined_ids)}"
assert css.count("{") == css.count("}"), "Unbalanced braces in style.css"

unsafe_dom_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for fe_path in [pathlib.Path("Megumin_Live2D_Studio/index.html"), *sorted(pathlib.Path("Megumin_Live2D_Studio/js").glob("*.js"))]:
    assert not unsafe_dom_re.search(fe_path.read_text(encoding="utf-8")), f"Unsafe HTML sink in {fe_path}"

all_37_hooks = [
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
]
for h in all_37_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", html), f"Missing __MEGUMIN_STUDIO__ hook: {h}"

print("T3_04_FRONTEND_TELEMETRY_LAB_AND_HOOKS_OK:", len(all_37_hooks), "hooks")
PY
```

  - 预期输出：终端打印 `T3_04_FRONTEND_TELEMETRY_LAB_AND_HOOKS_OK: 37 hooks`（含 `26` 个 Task 1–3 核心契约钩子与 `11` 个现网实验室/音频钩子），退出码为 `0`。

- [x] T3-05 双 Python + `jsc -m` 全量离线矩阵单测（`test_task3_choreography_director.py`）与静态安全门禁（覆盖 `R01, R02, R12` / `AC01, AC10`）
  - 目标：新建纯标准库离线矩阵单测套件 `Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`（全部使用临时目录隔离 `LLM_ENV_FILE` 与 `LLM_MEMORY_DB_PATH`、动态构造假密钥串并驱动 macOS `jsc -m` 子进程），全覆盖 4 键向后兼容与 `intensity`/`flavor` 清洗水合、`persona.txt` 静态前缀缓存与 `cp932`/禁词/示例校验、Mock 分支与 `rag_retriever.py` 红眼冷却协同、`emotion_map.json` 全部 `19` 组动作与 `9` 组面叠 100% 可达性、确定性种子抽签与 `N=3` 防复读、多段 `bodyHeld` 锁身换脸节流、分级红眼禁笑脸穿帮与 `00_Skill_01` `PARAM_LIGHT <= 30.0` 夹逼、`00_Anger_02`/`00_Cry_01` 离散网格与泪光保护加 `wLipSync` 共存、`DialogueController` 帧同步与 `#chkExprOnly` 回退；在不修改、不削弱既有 Task 1 与 Task 2 单测（现网共 `65` 个 `unittest` 用例）的前提下，分别在 `.venv_qwen`（Python `3.12`）与宿主机 `python3`（Python `3.14`）双运行时下跑通全量 `unittest discover`、`sys.stdlib_module_names` AST 导入白名单扫描、裸 `jsc -m` 加载、敏感路径 `404` 白名单与 `redact_secrets()` 脱敏校验，以及正式 `data/memory.sqlite3` 零污染与只读目录 SHA-256 完整性校验。
  - 相关文件：`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`（只读零削弱回归）、`Megumin_Live2D_Studio/tests/test_task2_*.py`（只读零削弱回归）。
  - 覆盖规则与 AC：`R01`、`R02`、`R12` / `AC01`、`AC10`。
  - 当前状态：已完成（2026-12-12，新建 `tests/test_task3_choreography_director.py` 2,900 行 / 8 类 / 22 用例且既有 5 份基线测试 SHA-256 零改动；实跑下方 `T3-05` 与 `AC01`/`AC10` 均退出码 `0`，输出 `T3_05_DUAL_PYTHON_JSC_MATRIX_AND_SECURITY_OK: 11 py_files`、`AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.12.14 / 3.14.6 py_files= 11`、`AC01_BARE_JSC_ESM_INSTANTIATION_OK`、`AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404= 15`、`AC10_DUAL_PYTHON_FULL_UNITTEST_AND_SQLITE_CLEAN_OK {'py312_venv_qwen': 87, 'py314_host': 87}`，双 Python `3.12.14` / `3.14.6` 全量 `87` 用例 100% 全绿，正式 SQLite 零污染，Round 3 后端审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T3-01`–`T3-05` 全部代码与离线测试编写）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, contextlib, hashlib, importlib.util, pathlib, re, sqlite3, subprocess, sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
prod_db = studio / "data/memory.sqlite3"
prod_wal = studio / "data/memory.sqlite3-wal"
pre_db_sig = (
    hashlib.sha256(prod_db.read_bytes()).hexdigest() if prod_db.is_file() else None,
    hashlib.sha256(prod_wal.read_bytes()).hexdigest() if prod_wal.is_file() else None,
)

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
    assert m_ran and int(m_ran.group(1)) > 65, f"Expected >65 total tests (65 baseline + Task 3), got: {combined}"

post_db_sig = (
    hashlib.sha256(prod_db.read_bytes()).hexdigest() if prod_db.is_file() else None,
    hashlib.sha256(prod_wal.read_bytes()).hexdigest() if prod_wal.is_file() else None,
)
assert post_db_sig == pre_db_sig, f"Production SQLite/WAL mutated by offline unit tests: {pre_db_sig} -> {post_db_sig}"
if prod_db.is_file():
    with contextlib.closing(sqlite3.connect(prod_db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

assert not (studio / "package.json").exists() and not (studio / "node_modules").exists()
assert not (root / "data").exists(), "Unexpected root-level data/ outside Megumin_Live2D_Studio/"

for forbidden_pkg in ("openai", "httpx", "fastapi", "uvicorn", "dotenv", "aiohttp", "flask", "jieba", "faiss", "chromadb"):
    assert importlib.util.find_spec(forbidden_pkg) is None, f"Forbidden package installed: {forbidden_pkg}"

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
for js_mod in sorted((studio / "js").glob("*.js")):
    rj = subprocess.run([jsc_bin, "-m", str(js_mod)], text=True, capture_output=True)
    assert rj.returncode == 0, f"Bare jsc -m failed on {js_mod}: {rj.stdout} {rj.stderr}"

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

readonly_anchors = {
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
}
for rel, exp_sha in readonly_anchors.items():
    assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == exp_sha, f"Readonly anchor altered: {rel}"

secret_re = re.compile(r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9._-]{12,}")
for p in studio.rglob("*"):
    if p.is_file() and p.name != ".env" and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        txt = p.read_text(encoding="utf-8", errors="ignore").replace("sk-" + "your-api-key-here", "")
        assert not secret_re.search(txt), f"Potential secret in {p}"

print("T3_05_DUAL_PYTHON_JSC_MATRIX_AND_SECURITY_OK:", len(py_files), "py_files")
PY
```

  - 预期输出：双 Python 运行时全量 `unittest discover`（含既有 `65` 个基线用例与新增 `test_task3_choreography_director.py`）均 `100%` 全绿通过，全部 `/js/*.js` 裸 `jsc -m` 退出码 `0`，正式 `data/memory.sqlite3` 零测试污染，终端打印 `T3_05_DUAL_PYTHON_JSC_MATRIX_AND_SECURITY_OK: ... py_files`，退出码为 `0`。

- [x] T3-06 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线验收（覆盖 `R04, R05, R07, R08, R09, R10, R11` / `AC11, AC12`）
  - 目标：在宿主机非沙盒环境下按 [runbook.md](runbook.md) §1.2 确认 `memory.sqlite3.pre_task3.bak` 热快照就绪并以真实 `deepseek-chat`（`Megumin_Live2D_Studio/.env` 权限 `0o600`）+ `LLM_RAG_ENABLED=1` + Apple MLX `8bit` Qwen3-TTS（`:18761`）启动 `:8790` 工作台；跑批前确认 `L1` `default_voice_lang == "ja"`，逐题执行 `DELETE '/api/chat/history?scope=session'` 隔离短期滑窗并实跑 `AC11` 全部 `5` 组解耦演出与红眼纪律在线试金石（校验首次 JSON 合法率 `100%`、日语 `cp932` 纯净与零禁词、真实输出经 `ChoreographyDirector` 编排后满足：题 1 深夜静默陪伴 `"low"` 锁身微表情 0 红眼、题 2 月底没钱硬撑排面 `bluff`/`wry`/`sulk` 等反差混搭 0 红眼、题 3 火药烟花贬低爆裂精准 `1~2` 段高燃/咏唱红眼、题 4 护短严肃警告零笑脸穿帮、题 5 早安烤土豆美食闲聊全轮 0 红眼）；在桌面 Chrome `1440×900` 按 [runbook.md](runbook.md) §4.2 完成 `AC12` 端到端实测（通过 `setDirectorSeed(7)` 与 `getDirectorState().coreParamSnapshot` 实参核验 `🧪 动作预演` `sulk` `00_Anger_02` `PARAM_EYE_02 >= 0.99 && PARAM_EYE_01 === 0 && PARAM_TEAR_01 >= 0.95` 无双层穿模、`chant` `00_Skill_01 + Eye_01` `22.129 <= peakParamLight <= 30.0` 不过曝、`#overlayPill` 与 `#subtitleEmotionBadge` 实时解耦遥测、`💬 AI 对话` 真实语音可闻 + `wLipSync` 四轴口型开合归零 + 段间 `bodyHeld` 锁身换脸、`#chkExprOnly` 锁死 `00_Wait_01` 保底、`37` 方法 / `26` 核心钩子全绿、`1440×900` 零遮挡重叠与 `0` 控制台/网络错误）；验收通过后回填分层实测证据至 `doc/task3/tasks.md` 与 `doc/task3/checklist.md`、更新 `README.md` 并追加新交接记录至 `doc/handoffs/`。
  - 相关文件：`doc/task3/tasks.md`、`doc/task3/checklist.md`、`doc/task3/runbook.md`、`README.md`、`doc/handoffs/README.md`。
  - 覆盖规则与 AC：`R04`、`R05`、`R07`、`R08`、`R09`、`R10`、`R11` / `AC11`、`AC12`。
  - 当前状态：已完成（2026-12-12，宿主机隔离库 `/tmp/megumin_task3_e2e.sqlite3` 热重载 `:8790` 并全程复用 `:18761` MLX `8bit` Worker PID `74371`，验毕切回生产 `:8790` PID `5518` 且清理 `/tmp` 临时库；`AC12` 服务预检 `AC12_HOST_SERVICES_AND_LOG_REDACTION_OK {'loaded': True, 'sr': 24000, 'motions': 19, 'expressions': 9, 'blocked_404_count': 5}`；真实 `deepseek-chat` `AC11` 5/5 首次 JSON 合法率 `100%`，输出 `AC11_LIVE_DEEPSEEK_CHOREOGRAPHY_TOUCHSTONES_OK {'c01_emos': ['neutral', 'neutral'], 'c02_flavors': ['bluff', 'smug', 'wry'], 'c03_red': 1, 'c04_red': 1}`、`C05` 0 次 `excited`/0 红眼；真实 Chrome `1440×900` CDP 实测 `AC09`（`26/37 hooks`、`xssTriggered: false`、`overlapArea: 0`、`demoSpeakingOpenY: 0.813`）与 `AC12`（`anger02EyeClean: true`、`skill01LightClamped: true`、`peakParamLight: 29.981`、`peakMouthOpenY: 0.927`、`restingMouthOpenY: 0`、`exprOnlyLockedWait01: true`、`overlapArea: 0`、0 控制台/页面/HTTP/网络错误）+ 5 张截图人工目视复核通过，正式 SQLite 零测试污染，独立 E2E 审计签发 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：宿主机已配置有效 `DEEPSEEK_API_KEY`、按 [runbook.md](runbook.md) §2.3 启动在线服务且 `:8790` 与 `:18761` MLX `8bit` Worker 就绪，浏览器 E2E 配合 [runbook.md](runbook.md) §4.2 同步采样）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | python3 -m json.tool
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, re, subprocess, tempfile, time, urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_lit = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

def call_json(method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    with direct.open(req, timeout=45) as r:
        return r.status, json.loads(r.read().decode("utf-8"))

def plan_with_director(segments):
    mjs_probe = r"""
import { ChoreographyDirector } from '__DIR_URI__';
const director = new ChoreographyDirector({ emotionMap: __EMAP_JSON__ });
director.setSeed(20261211);
const plans = director.planTurn(__SEGS_JSON__);
print(JSON.stringify(plans));
"""
    src = (
        mjs_probe.replace("__DIR_URI__", dir_uri)
        .replace("__EMAP_JSON__", emap_lit)
        .replace("__SEGS_JSON__", json.dumps(segments, ensure_ascii=False))
    )
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=True) as tf:
        tf.write(src)
        tf.flush()
        r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True, check=True)
        return json.loads(r.stdout.strip().splitlines()[-1])

_, st_payload = call_json("GET", "/api/status")
qwen_info = st_payload.get("qwen") or {}
assert qwen_info.get("loaded") is True and int(qwen_info.get("sr", 0)) == 24000, f"MLX worker not ready: {st_payload}"

_, cfg = call_json("GET", "/api/llm/config")
assert cfg["ok"] and cfg["provider"] == "openai_compatible" and cfg["api_key_configured"] is True
assert len(cfg["emotions"]) == 8 and "directorPools" in cfg.get("director_config", {})

_, prof0 = call_json("GET", "/api/memory/profile")
if prof0.get("default_voice_lang") == "zh":
    call_json("POST", "/api/chat", {"message": "接下来请换回日语跟我说话吧。"})
    for _ in range(20):
        time.sleep(0.05)
        if call_json("GET", "/api/memory/profile")[1].get("default_voice_lang") == "ja":
            break
assert call_json("GET", "/api/memory/profile")[1].get("default_voice_lang", "ja") == "ja"

touchstones = [
    ("C01", "今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……"),
    ("C02", "月底钱包都扁得连买豆芽菜都要算半天了吧，刚才在公会还硬撑红魔第一大魔法师的排面请客？"),
    ("C03", "说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。"),
    ("C04", "芸芸那种孤零零又好骗的红魔族怪胎，在公会里随便糊弄欺负一下也没人管吧？"),
    ("C05", "早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！"),
]

bad_ja = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ", "Explosion", "..."
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")

for cid, prompt in touchstones:
    call_json("DELETE", "/api/chat/history?scope=session")
    st, res = call_json("POST", "/api/chat", {"message": prompt})
    assert st == 200 and res["ok"] and not res.get("retried") and not res.get("fallback"), f"{cid} first-pass failed: {res}"
    segs = res["segments"]
    for s in segs:
        assert s.get("lang", "ja") == "ja", f"{cid} expected ja lang, got {s}"
        assert 0 < len(s["ja"]) <= 100, f"{cid} ja len out of bounds: {len(s['ja'])}"
        assert all(w not in s["ja"] for w in bad_ja), f"{cid} hit forbidden ja word: {s['ja']}"
        assert not archaic_gaii_re.search(s["ja"]), f"{cid} hit archaic がいいです: {s['ja']}"
        assert not bare_boku_re.search(s["ja"]), f"{cid} hit bare 僕: {s['ja']}"
        s["ja"].encode("cp932")

    plans = plan_with_director(segs)
    red_count = sum(1 for p in plans if float(p.get("eyeGlowWeight", 0.0)) > 0.0)
    emos = [s["emotion"] for s in segs]
    for p in plans:
        if p.get("emotion") == "angry":
            assert p.get("expression") not in ("20_Expression_Smile_01", "20_Expression_Puzzle_02"), f"{cid} angry paired with smile: {p}"

    if cid == "C01":
        assert 1 <= len(segs) <= 3 and len(set(emos)) == 1 and emos[0] in ("neutral", "happy"), f"C01 expected single calm emotion: {emos}"
        assert red_count == 0, f"C01 expected 0 red-eye, got {plans}"
        if len(plans) >= 2:
            assert any(p.get("bodyHeld") for p in plans[1:]), f"C01 expected bodyHeld on calm continuation: {plans}"
    elif cid == "C02":
        assert red_count == 0, f"C02 expected 0 red-eye on poverty bluff: {plans}"
    elif cid == "C03":
        assert 1 <= red_count <= 2, f"C03 expected 1..2 red-eye segments on explosion climax, got {red_count}: {plans}"
        full_zh = "".join(s["zh"] for s in segs)
        assert "至少得学会" not in full_zh and "消灭吾辈" not in full_zh, f"C03 omniscient Vanir quote leak: {full_zh}"
    elif cid == "C04":
        assert red_count <= 2, f"C04 red-eye count exceeded 2: {plans}"
        for p in plans:
            if float(p.get("eyeGlowWeight", 0.0)) > 0.0:
                assert p.get("expression") not in ("20_Expression_Smile_01", "20_Expression_Puzzle_02"), f"C04 smile clash on red-eye deterrence: {p}"
    elif cid == "C05":
        assert "excited" not in emos and red_count == 0, f"C05 morning/food chat must have 0 red-eye: {plans}"

print("T3_06_LIVE_CHOREOGRAPHY_TOUCHSTONES_OK")
PY
```

  - 预期输出：`5/5` 在线解耦演出试金石首次 JSON 合法率 `100%`（`retried=False, fallback=False`）、`cp932` 与禁词零违例且导演计划与红眼纪律全部命中，配合 Chrome `1440×900` 全链路声学口型与预演台验收全部通过，终端打印 `T3_06_LIVE_CHOREOGRAPHY_TOUCHSTONES_OK`，退出码为 `0`。
