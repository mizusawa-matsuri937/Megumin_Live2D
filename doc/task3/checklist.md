# Task 3：惠惠 Live2D 表情与肢体动作解耦、强度分级与动态演出导演引擎 验收记录

验收输入与预期见 [spec.md](spec.md)，组件职责、19×9 全资产解耦矩阵、5 阶 Cubism 混音管线与三态事实区分设计见 [design.md](design.md)，执行阶段划分见 [tasks.md](tasks.md)，修改前基线备份、服务热重载（复用 `:18761`）、宿主机在线验收与四级回滚步骤见 [runbook.md](runbook.md)，工程底座约束见 [project-config.md](../project-config.md)，原著情绪触发、三级细腻度分层与人设试金石基准见 [03_emotion_triggers_and_choreography.md](../megumin_persona/03_emotion_triggers_and_choreography.md) 与 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)，Task 1 与 Task 2 已验收基线对照见 [doc/task1/checklist.md](../task1/checklist.md)、[doc/task2/checklist.md](../task2/checklist.md) 与 [2026-12-10-task2-oos-polish.md](../handoffs/2026-12-10-task2-oos-polish.md)。

本清单与 [spec.md](spec.md) 中 `AC00..AC12`（共 `13` 项）严格按 1:1 同序映射，并严格执行四层证据分离规范——**Layer 0 计划完整性与多语言语法安全门禁（`AC00`）**、**Layer 1 纯标准库离线契约单测与双解释器全资产可达性门禁（`AC01`、`AC02`、`AC04`、`AC10`）**、**Layer 2 隔离本地 HTTP 桩与无 DOM 裸 `jsc -m` 导演/舞台/控制器状态机核验（`AC03`、`AC05`、`AC06`、`AC07`、`AC08`）**，以及 **Layer 3 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线试金石、离散网格防穿模与预演台 E2E 验收（`AC09`、`AC11`、`AC12`）**。截至 `2026-12-12`，**全部 `13` 项验收标准（`AC00..AC12`）与 `7` 个实施阶段（`T3-00..T3-06`）均已完成首轮实施验收及后续 Task A 缺陷回炉加固 + Task B ~0.2s 低延迟流式 TTS 优化复验**（双 Python `107/107` 离线单测、7/7 裸 `jsc -m`、双独立对抗审计全票 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]`、真实 Chrome `1440×900` E2E `0` 错误及 `7` 张新截图人工目视复核），现网 `:8790`（PID `16179`）与 Apple MLX `8bit` Qwen3-TTS `:18761`（PID `74371`）已在线运行最新 Task 3 正式版且正式 SQLite 零 E2E 污染（详见证交接 [2026-12-12-task3-rework-and-fast-tts.md](../handoffs/2026-12-12-task3-rework-and-fast-tts.md)）。

- [x] AC00 · 已通过（`2026-12-11`，Layer 0 计划五文件完整性、双向覆盖与多语言语法安全门禁实测通过）。
  - **映射规则**：`计划文件规范`
  - **验证方式**：纯标准库 Python 自包含只读门禁脚本（联合 `/bin/zsh -o BANG_HIST -o NOMATCH -n` 与词法引号/通配符/回环 `--noproxy 127.0.0.1` 扫描、`.venv_qwen` Python `3.12.14` + 宿主机 `python3` `3.14.6` 双解释器 `ast.parse`/`compile` `SyntaxWarning=error` 校验、macOS `jsc` `checkModuleSyntax`/`checkSyntax`、`json.loads`、内存 `sqlite3` `executescript`、Mermaid 节点语法校验、`design.md` 内嵌 `emotion_map.json` `19×9` 真实模型元数据可达性核验，以及 `48` 个 Studio 规划基线文件、`30` 处只读/历史锚点 SHA-256 快照比对与追加式 `doc/handoffs/README.md` 历史交接行完整保留断言）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与宿主机 `python3`（`3.14.6`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；无需启动后台服务，全程只读扫描 `doc/task3/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、只读/历史锚点、追加式 `doc/handoffs/README.md` 与 `Megumin_Live2D_Studio/` 文件哈希（显式跳过 `Megumin_Live2D_Studio/.env`，绝不读取真实凭据文件）。
  - **预期输出**：终端打印 `AC00_TASK3_PLAN_CHECK_OK`（含核验通过的文档数、五个固定 H2 标题、`R01..R12` 与 `AC00..AC12` 及 `T3-00..T3-06` 双向覆盖统计、多语言代码块计数、`48` 个 Studio 规划基线文件、`30` 处只读/历史锚点零改动及追加式 `doc/handoffs/README.md` 历史交接行完整保留确认），进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-11` 规划初审通过（4 轮三视角独立对抗审计 `0/0/0`，规划期 `48` 个 Studio 基线文件 SHA-256 零改动）；`2026-12-12` 门禁对齐加固与 Task A/B 收口终态复跑通过（将追加式 `doc/handoffs/README.md` 移出不可变 SHA-256 表并改为存在性+全部历史交接行完整保留断言，与 `T3-00`/`AC01` 精确统一锁定相同 `30` 处只读/历史锚点），全部文档与新交接落盘后终端输出 `AC00_TASK3_PLAN_CHECK_OK docs=5 headings=5 rules=12 acs=13 stages=7 studio_files=48 readonly_anchors=30 handoffs_rows=11 blocks={'bash': 31, 'inline_cmd': 5, 'python': 32, 'js': 18, 'json': 1, 'sql': 0, 'mermaid': 2}`，进程退出码为 `0`。
  - **证据路径**：`doc/task3/spec.md`、`doc/task3/design.md`、`doc/task3/tasks.md`、`doc/task3/checklist.md`、`doc/task3/runbook.md`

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
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import server

task3_docs = [
    "doc/task3/spec.md",
    "doc/task3/design.md",
    "doc/task3/tasks.md",
    "doc/task3/checklist.md",
    "doc/task3/runbook.md",
]
base_docs = [
    "README.md",
    "doc/project-config.md",
]

for rel in base_docs + task3_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty required doc: {rel}"

# 1) spec.md structure & bidirectional R01..R12 <-> AC00..AC12 mapping
spec_txt = (root / "doc/task3/spec.md").read_text(encoding="utf-8")
bt1 = chr(96)
bt3 = bt1 * 3
fence_strip_re = re.compile(rf"^({bt3}{bt1}?)[\s\S]*?^\1[ \t]*$", flags=re.M)
spec_no_fence = fence_strip_re.sub("", spec_txt)

h2s = re.findall(r"^##\s+(.+?)\s*$", spec_no_fence, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"spec.md H2 mismatch: {h2s}"

rule_pairs = re.findall(r"^-\s+(R\d{2})\s+\[([^\]]+)\]：", spec_no_fence, flags=re.M)
rule_ids = [r for r, _ in rule_pairs]
expected_rules = [f"R{i:02d}" for i in range(1, 13)]
assert rule_ids == expected_rules, f"spec.md rule IDs mismatch: {rule_ids}"
assert all(basis.strip() for _, basis in rule_pairs), "Empty rule basis in spec.md"

assert "| AC | Rule | Input | Expected result |" in spec_no_fence, "Missing canonical AC table header"
ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_no_fence, flags=re.M)
spec_acs = [a for a, _ in ac_rows]
expected_acs = [f"AC{i:02d}" for i in range(0, 13)]
assert spec_acs == expected_acs, f"spec.md AC order mismatch: {spec_acs}"
assert "计划文件规范" in ac_rows[0][1], f"AC00 must map to 计划文件规范, got: {ac_rows[0][1]}"

spec_ac_rule_list: dict[str, list[str]] = {}
ac_rule_cov: set[str] = set()
for aid, rcol in ac_rows[1:]:
    mapped_list = re.findall(r"\bR\d{2}\b", rcol)
    mapped_set = set(mapped_list)
    assert mapped_list, f"Orphan AC without Rxx in spec.md: {aid}"
    assert mapped_set <= set(expected_rules), f"Unknown rule in {aid}: {mapped_set - set(expected_rules)}"
    spec_ac_rule_list[aid] = mapped_list
    ac_rule_cov.update(mapped_set)
assert ac_rule_cov == set(expected_rules), f"Uncovered rules in spec.md AC table: {set(expected_rules) ^ ac_rule_cov}"

# 2) design.md full citations, three-tier fact labels & real 19x9 model metadata reachability
design_txt = (root / "doc/task3/design.md").read_text(encoding="utf-8")
design_rules = set(re.findall(r"\bR\d{2}\b", design_txt)) & set(expected_rules)
design_acs = set(re.findall(r"\bAC\d{2}\b", design_txt)) & set(expected_acs)
assert design_rules == set(expected_rules), f"design.md missing rule citations: {set(expected_rules) - design_rules}"
assert design_acs == set(expected_acs), f"design.md missing AC00..AC12 citations: {set(expected_acs) - design_acs}"
for fact_tier in ("已核实代码事实", "默认设计值", "估算值"):
    assert fact_tier in design_txt, f"design.md missing three-tier fact table label: {fact_tier}"

meta_live = server.build_model_metadata()
live_19_motions = {m["name"] for m in meta_live["motions"]}
live_9_exprs = {e["name"] for e in meta_live["expressions"]}
assert len(live_19_motions) == 19 and len(live_9_exprs) == 9
for asset_id in sorted(live_19_motions | live_9_exprs):
    assert asset_id in design_txt, f"design.md missing canonical asset ID: {asset_id}"

design_json_blocks = re.findall(rf"^{bt3}json[ \t]*\n([\s\S]*?)^{bt3}[ \t]*$", design_txt, flags=re.M)
assert design_json_blocks, "design.md must include canonical emotion_map.json block"
design_emap = json.loads(design_json_blocks[0])
reach_m: set[str] = set()
reach_e: set[str] = set()
if isinstance(design_emap.get("redEyeRule"), dict) and design_emap["redEyeRule"].get("overlay"):
    reach_e.add(design_emap["redEyeRule"]["overlay"])

def walk_design_pools(node):
    if isinstance(node, dict):
        for mk in ("motions",):
            if isinstance(node.get(mk), list):
                for item in node[mk]:
                    if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                        reach_m.add(item["name"])
        if isinstance(node.get("motionsByEmotion"), dict):
            for sub_list in node["motionsByEmotion"].values():
                if isinstance(sub_list, list):
                    for item in sub_list:
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            reach_m.add(item["name"])
        if isinstance(node.get("expressions"), list):
            for item in node["expressions"]:
                if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                    reach_e.add(item["name"])
        if isinstance(node.get("expressionsByEmotion"), dict):
            for sub_list in node["expressionsByEmotion"].values():
                if isinstance(sub_list, list):
                    for item in sub_list:
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            reach_e.add(item["name"])
        if isinstance(node.get("exprOnlyFallbackExpression"), str):
            reach_e.add(node["exprOnlyFallbackExpression"])
        for val in node.values():
            walk_design_pools(val)
    elif isinstance(node, list):
        for elem in node:
            walk_design_pools(elem)

walk_design_pools(design_emap.get("directorPools", {}))
walk_design_pools(design_emap.get("flavorRecipes", {}))
assert reach_m == live_19_motions, f"design.md pool motion reachability mismatch: {reach_m ^ live_19_motions}"
assert reach_e == live_9_exprs, f"design.md pool expression reachability mismatch: {reach_e ^ live_9_exprs}"

# 3) tasks.md & checklist.md 1:1 ordering, rule alignment, required metadata & lifecycle state machine
unrun_phrase = "计划，" + "未执行"
tasks_txt = (root / "doc/task3/tasks.md").read_text(encoding="utf-8")
tasks_no_fence = fence_strip_re.sub("", tasks_txt)
stage_rows = re.findall(r"^- \[([ xX])\] (T3-\d{2})\b", tasks_no_fence, flags=re.M)
expected_stages = [f"T3-{i:02d}" for i in range(0, 7)]
assert [s for _, s in stage_rows] == expected_stages, f"tasks.md stage order mismatch: {stage_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T3-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules: set[str] = set()
impl_acs: set[str] = set()
t00_acs: set[str] = set()
t00_checked = False
checked_biz_stages: list[str] = []
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T3-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    if mark == " ":
        assert unrun_phrase in blk, f"Unchecked stage {sid} must contain {unrun_phrase}"
    else:
        assert unrun_phrase not in blk, f"Checked stage {sid} must not retain {unrun_phrase} anywhere in block"
    cov_m = re.findall(r"^\s*-\s*覆盖规则与 AC：(.+)$", blk, flags=re.M)
    assert len(cov_m) == 1, f"{sid} must contain exactly one '覆盖规则与 AC：' line"
    cov_src = cov_m[0]
    if sid == "T3-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov_src))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(set(re.findall(r"\bR\d{2}\b", cov_src)) & set(expected_rules))
        impl_acs.update(set(re.findall(r"\bAC\d{2}\b", cov_src)) & set(expected_acs[1:]))

assert t00_acs == {"AC00"}, f"T3-00 must map strictly to AC00, got {t00_acs}"
assert impl_rules == set(expected_rules), f"tasks.md T3-01..T3-06 rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"tasks.md T3-01..T3-06 AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_txt = (root / "doc/task3/checklist.md").read_text(encoding="utf-8")
chk_no_fence = fence_strip_re.sub("", chk_txt)
chk_blocks = re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk_no_fence, flags=re.M)
chk_raw_blocks = re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk_txt, flags=re.M)
chk_acs: list[str] = []
ac00_checked = False
checked_biz_acs: list[str] = []
required_chk_fields = (
    "映射规则",
    "验证方式",
    "执行环境与前置条件",
    "预期输出",
    "实测日期与结果",
    "证据路径",
)

for blk, raw_blk in zip(chk_blocks, chk_raw_blocks):
    m = re.match(r"^- \[([ xX])\] (AC\d{2})\b", blk)
    if not m:
        continue
    mark, aid = m.group(1), m.group(2)
    chk_acs.append(aid)
    for req_f in required_chk_fields:
        assert f"**{req_f}**：" in blk, f"{aid} missing required field **{req_f}**："
    assert f"{bt3}bash\n" in raw_blk, f"{aid} must include a copy-pasteable bash verification block"
    if mark == " ":
        assert unrun_phrase in blk, f"Unchecked {aid} must contain {unrun_phrase}"
    else:
        assert unrun_phrase not in blk, f"Checked {aid} must not retain {unrun_phrase} anywhere in block"
    rule_m = re.search(r"\*\*映射规则\*\*：([^\n]+)", blk)
    assert rule_m, f"{aid} missing 映射规则 line"
    if aid == "AC00":
        ac00_checked = mark.lower() == "x"
        assert "计划文件规范" in rule_m.group(1), f"AC00 must map to 计划文件规范, got {rule_m.group(1)}"
    else:
        if mark.lower() == "x":
            checked_biz_acs.append(aid)
        got_rules = re.findall(r"\bR\d{2}\b", rule_m.group(1))
        assert got_rules == spec_ac_rule_list[aid], (
            f"checklist.md {aid} rule mapping {got_rules} != spec.md {spec_ac_rule_list[aid]}"
        )

assert chk_acs == expected_acs, f"checklist.md 1:1 AC order mismatch: {chk_acs}"
studio_dir = root / "Megumin_Live2D_Studio"
has_pre_task3_backup = (studio_dir / "data/backups/task3_baseline/manifest.sha256.json").is_file()
if (not (t00_checked and ac00_checked)) or (not has_pre_task3_backup):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked during planning phase or before pre-Task3 backup: {checked_biz_stages} / {checked_biz_acs}"
    )

# 4) Placeholders, relative Markdown links & static secret scan across docs
ph_words = ("TO" + "DO", "TB" + "D", "X" + "XX", "FIX" + "ME")
ph_re = re.compile(r"\b(?:" + "|".join(ph_words) + r")\b")
angle_ph = "<" + "placeholder"
open_m, close_m = "{" * 2, "}" * 2
sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
kv_secret_re = re.compile(
    r"\b(?:DEEPSEEK" + r"_API_KEY|LLM" + r"_API_KEY)\s*=\s*['\"]?[A-Za-z0-9._-]{8,}"
)
inline_code_re = re.compile(rf"{bt1}([^{bt1}\n]+){bt1}")
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

for rel in task3_docs:
    txt = (root / rel).read_text(encoding="utf-8")
    assert open_m not in txt and close_m not in txt, f"Template mustache placeholder in {rel}"
    assert angle_ph not in txt.lower(), f"Angle placeholder token in {rel}"
    m_ph = ph_re.search(txt)
    assert not m_ph, f"Placeholder token {m_ph.group(0)} found in {rel}"
    m_sk = sk_re.search(txt)
    assert not m_sk, f"Potential sk- secret literal in {rel}: {m_sk.group(0)[:8]}..."
    m_kv = kv_secret_re.search(txt)
    assert not m_kv, f"Potential API_KEY assignment literal in {rel}"

for rel in base_docs + task3_docs:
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

# 5) Multi-language code block & command-like inline code validation across all 5 task3 docs
jsc_bin = pathlib.Path(
    "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
)
venv_py = root / "Megumin_Live_Playground/.venv_qwen/bin/python"
assert jsc_bin.is_file(), f"Missing macOS jsc binary: {jsc_bin}"
assert venv_py.is_file(), f"Missing .venv_qwen python: {venv_py}"

fenced_block_re = re.compile(
    rf"^({bt3}\`?)([A-Za-z0-9_+-]*)[ \t]*\n([\s\S]*?)^\1[ \t]*$",
    flags=re.M,
)
heredoc_any_re = re.compile(
    r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*\n([\s\S]*?)\n[ \t]*\2(?=[ \t]*(?:\n|$))"
)
dash_c_py_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'", flags=re.S)
dash_c_double_py_re = re.compile(r'(?:python3|bin/python)\s+-c\s+"([^"\\]*(?:\\.[^"\\]*)*)"')
nested_py_re = re.compile(r'child_code\s*=\s*r?"""([\s\S]*?)"""')
nested_mjs_re = re.compile(r'(?:mjs_test|mjs_probe|js_probe)\s*=\s*r?"""([\s\S]*?)"""')
passive_langs = {"", "text", "plaintext", "markdown", "md", "css", "html"}
sh_t = "$" + "T"
dollar_t_re = re.compile(r"(?<![A-Za-z0-9_])\$" + r"T\b|\$\{" + r"T\}")

counts = {"bash": 0, "inline_cmd": 0, "python": 0, "js": 0, "json": 0, "sql": 0, "mermaid": 0}
collected_py_snippets: list[tuple[str, str]] = []

def strip_shell_heredocs(shell_src: str) -> str:
    return heredoc_any_re.sub("<<'H'\nH", shell_src)

def check_shell_quoting_and_curl(shell_src: str, where: str) -> None:
    shell_only = strip_shell_heredocs(shell_src)
    assert not dollar_t_re.search(shell_only), f"Forbidden shorthand {sh_t} in {where}"
    logical_lines: list[str] = []
    buf = ""
    for raw in shell_only.splitlines():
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

    for lno, raw_ln in enumerate(logical_lines, 1):
        sln = raw_ln.strip()
        if not sln or sln.startswith("#"):
            continue
        for seg in re.split(r"&&|\|\||;", sln):
            if re.search(r"\bcurl\b", seg) and re.search(r"127\.0\.0\.1|localhost", seg):
                assert "--noproxy 127.0.0.1" in seg, (
                    f"Loopback curl missing --noproxy 127.0.0.1 in {where} L{lno}: {seg.strip()}"
                )
        mode = None
        i = 0
        while i < len(sln):
            ch = sln[i]
            if mode is None:
                if ch == "#" and (i == 0 or sln[i - 1] in " \t;&|("):
                    break
                if ch == "\\":
                    i += 2
                    continue
                if ch in ("'", '"'):
                    mode = ch
                elif ch == "!" and i + 1 < len(sln) and not sln[i + 1].isspace():
                    raise AssertionError(f"Unescaped BANG_HIST hazard '!' in {where} L{lno}: {sln}")
                elif ch in ("?", "*", "[", "]"):
                    raise AssertionError(f"Unquoted glob/bracket {ch!r} in {where} L{lno}: {sln}")
            elif mode == "'":
                if ch == "'":
                    mode = None
            elif mode == '"':
                if ch == "\\":
                    i += 2
                    continue
                if ch == '"':
                    mode = None
                elif ch == "!" and i + 1 < len(sln) and sln[i + 1] not in ('"', " ", "\t"):
                    raise AssertionError(f"Unescaped BANG_HIST '!' inside double quotes in {where} L{lno}: {sln}")
            i += 1
        assert mode is None, f"Unclosed quote ({mode}) in {where} L{lno}"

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
        counts["js"] += 1
        check_jsc_syntax(mm.group(1), f"{where}:nested_mjs{m_idx}")

supported_mermaid = {
    "flowchart", "graph", "sequencediagram", "statediagram",
    "statediagram-v2", "classdiagram", "erdiagram", "xychart-beta",
}
inline_cmd_re = re.compile(
    r"^(?:cd\s+/|curl\s+|python3\s+-|Megumin_Live_Playground/\.venv_qwen/bin/python\s+|"
    r"\./Megumin_Live2D_Studio/start\.sh\b|afplay\s+|lsof\s+|chmod\s+|rm\s+-f\s+|cp\s+-p\s+|mv\s+|"
    r"/System/Library/Frameworks/JavaScriptCore\.framework/\S+|"
    r"(?:LLM_[A-Z0-9_]+=\S+\s+)+\./Megumin_Live2D_Studio/start\.sh\b)"
)

for rel in task3_docs:
    txt = (root / rel).read_text(encoding="utf-8")
    for idx, m in enumerate(fenced_block_re.finditer(txt), 1):
        lang = (m.group(2) or "").strip().lower()
        body = m.group(3)
        loc = f"{rel}#block{idx}({lang or 'plain'})"
        if lang in ("bash", "sh", "zsh"):
            counts["bash"] += 1
            active_lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            assert active_lines and active_lines[0].startswith("cd /Users/aqua_night/codex_project/Megumin_Live2D"), (
                f"Bash block must start with cd /Users/aqua_night/codex_project/Megumin_Live2D in {loc}"
            )
            check_shell_quoting_and_curl(body, loc)
            check_zsh_syntax(body, loc)
            for h_idx, hm in enumerate(heredoc_any_re.finditer(body), 1):
                tag = hm.group(2).upper()
                if "PY" in tag:
                    register_py(hm.group(3), f"{loc}:heredoc{h_idx}({tag})")
            for c_idx, cm in enumerate(dash_c_py_re.finditer(body), 1):
                register_py(cm.group(1), f"{loc}:dash_c{c_idx}")
            for cd_idx, cmd_m in enumerate(dash_c_double_py_re.finditer(body), 1):
                register_py(bytes(cmd_m.group(1), "utf-8").decode("unicode_escape"), f"{loc}:dash_cd{cd_idx}")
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
            assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", body), f"Forbidden HTML tag in {loc}"
            if head_kw in ("flowchart", "graph"):
                node_box_re = re.compile(
                    r'\b[A-Za-z0-9_]+(\[(?:"[^"\n]*"|[^\]\n])+\]|\{(?:"[^"\n]*"|[^}\n])+\}|\((?:"[^"\n]*"|[^)\n])+\))'
                )
                for mln in first_lines[1:]:
                    for raw_box in node_box_re.findall(mln):
                        inner = raw_box[1:-1].strip()
                        while (
                            len(inner) >= 4
                            and (
                                (inner[0] == "(" and inner[-1] == ")")
                                or (inner[0] == "[" and inner[-1] == "]")
                                or (inner[0] == "{" and inner[-1] == "}")
                            )
                            and inner[1] in ('"', "(", "[", "{")
                        ):
                            inner = inner[1:-1].strip()
                        if any(c in inner for c in "()/:") and not (inner.startswith('"') and inner.endswith('"')):
                            raise AssertionError(
                                f"Unquoted special chars in mermaid node label {raw_box!r} in {loc}"
                            )
        else:
            assert lang in passive_langs, f"Unchecked code fence language {lang!r} in {loc}"

    no_fence = fence_strip_re.sub("", txt)
    for c_idx, ic_str in enumerate(inline_code_re.findall(no_fence), 1):
        cmd_str = ic_str.strip()
        if not inline_cmd_re.match(cmd_str):
            continue
        if "..." in cmd_str or re.search(r"<[A-Za-z_][A-Za-z0-9_-]*>", cmd_str):
            continue
        tokens = cmd_str.split()
        if tokens in (["python3", "-c"], ["python", "-c"], ["curl", "--noproxy", "127.0.0.1"]):
            continue
        counts["inline_cmd"] += 1
        loc = f"{rel}#inline_cmd{c_idx}"
        check_shell_quoting_and_curl(cmd_str, loc)
        check_zsh_syntax(cmd_str, loc)

assert counts["bash"] >= 25, f"Expected >=25 bash blocks across task3 docs, got {counts['bash']}"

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

# 6) Readonly & historical docs SHA-256 anchors (exact 30, aligned with T3-00 & AC01) + append-only handoffs index + Studio planning-phase 48-file snapshot
readonly_anchors = {
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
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
    "doc/handoffs/2026-12-10-baseline-to-task1.md": "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158",
    "doc/handoffs/2026-12-10-task1-deepseek-live-verified.md": "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754",
    "doc/handoffs/2026-12-10-task1-flexible-length-emotions.md": "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46",
    "doc/handoffs/2026-12-10-task1-implemented.md": "f94a6e91b4dd1d9e6c386f0b166c17f41d556f6b593cda9b4d0db49058788ba1",
    "doc/handoffs/2026-12-10-task1-plan-finalized.md": "f5340186811e5428f6c78fbf7c5e40aa5ef74a0ece3bd524e2c95edfcd2a0e53",
    "doc/handoffs/2026-12-10-task2-implemented.md": "1a186c5d9cac37cc2a37873d788ac62a343f12fe1aa1f4c379269c10a25053c6",
    "doc/handoffs/2026-12-10-task2-oos-polish.md": "471ce3ac1b4712654974b202f0af3715621d46ea15568975f8e4d87c20400523",
    "doc/handoffs/2026-12-10-task2-plan-finalized.md": "2923fe3733334a1407ac2ff72930e5a696ef7734b5dd84347313225d72e75930",
    "doc/handoffs/2026-12-10-task2-rag-and-edge-hardening.md": "153cbb38849b061fde1ab725aff0cb07aa133f6c3a2eaf0465789fecae324355",
}
assert len(readonly_anchors) == 30, f"Expected exactly 30 immutable readonly anchors, got {len(readonly_anchors)}"
for rel_a, exp_sha in readonly_anchors.items():
    pa = root / rel_a
    assert pa.is_file(), f"Missing readonly/historical anchor: {rel_a}"
    assert hashlib.sha256(pa.read_bytes()).hexdigest() == exp_sha, f"Readonly/historical file modified: {rel_a}"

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

baseline_studio_sha256 = {
    ".env.example": "52a60fea05c952372f70cbc97338e978ee85a705cd73c06f525c11e625dad233",
    "assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "config/emotion_map.json": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "config/llm_config.json": "461d99f973a850c51d2fe71002956a89f5d9fcbf3ac1a4ec706228e830744b12",
    "data/backups/memory.sqlite3.online_snapshot.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "data/backups/memory.sqlite3.pre_hardening.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "data/backups/memory.sqlite3.pre_oos_polish.bak": "2dd10136c2ded8d4638d3b150886f001fa8bba6a914f671cc01484b8956ac263",
    "data/backups/task2_baseline/.env.example.bak": "1eac9a1f1c35f53273d749924fd5615dab3e62e54e30144e31e29a440385769c",
    "data/backups/task2_baseline/config__llm_config.json.bak": "b9f35e2ed16d28c5746a36f13e1d232308a0cf883ab93ea4a6233741ea293b77",
    "data/backups/task2_baseline/index.html.bak": "69fa07668975d7988a163a7e25ae2295b4d4ac6911750b67a7e136c8854a4d66",
    "data/backups/task2_baseline/js__dialogue-controller.js.bak": "cd4a45c17fb7497e5b08ce0a50107e293ac2958e016d9ae78e81ca735b9218fb",
    "data/backups/task2_baseline/llm_client.py.bak": "a33b5d156f8a87f2d1962abd20c5b440c979a9d9535527d46bd269803695a4e8",
    "data/backups/task2_baseline/manifest.sha256.json": "a66ee0585be4df1879977e8e2014068d09c8915b15e972f1791d77eec1895cea",
    "data/backups/task2_baseline/memory_store.py.bak": "7bd4d6ecd2c4ad205e48143fde752399fe19d38ce7eb84b3b0bbf813be59c4d6",
    "data/backups/task2_baseline/prompts__persona.txt.bak": "857821237359cc74c3eedf16c7b14678bd1f89da1b9782c7daf3e5e625906f2a",
    "data/backups/task2_baseline/server.py.bak": "a15a5ec2669d46fe618968c99fafca634c3c7f83b39cd88f437f94a1a62e51c8",
    "data/backups/task2_baseline/style.css.bak": "a4d702b9c7d258759ef8b045c4c653612decb72d291c1668ba493f81b031342f",
    "data/backups/task2_baseline/tests__test_task1_llm.py.bak": "36e502e6f6e2896f890dd446a02e0b6358d949dc35dbf561b17db290031eff94",
    "data/knowledge/fewshot_bank.json": "79e82900352443f6e4e9020a9190d8eba5c58a7ad7690aeb2f96e8bece9c5af7",
    "data/knowledge/lore_chunks.json": "7ed1e90f371299a5ab817eda4a7ff16a0e0776505db464e0068afd2fe22755b8",
    "data/memory.sqlite3": "7f2db0c25a0f9908de55f99f686f59eb79d2610fcdeec8aa2d16db0e909aced4",
    "index.html": "4eb78298ead520b26b2dbcc1bb1ba1493308d81ba1bad74057d250f4dac53383",
    "js/dialogue-controller.js": "15dbfddf662f546074595bbc077462ad492852f98e2be480378ec0d17d22833b",
    "js/lipsync-engine.js": "decbc483fc1cad9650276d34f43e8d06cb9332f1b0932ce4d4226aba976504e0",
    "js/live2d-stage.js": "023e19c48aba015d65fb43258f1cd697257587409f02f75e083febbc41aea4d1",
    "js/motion-choreography.js": "ce6302762c650f02b7106d3b28a73d9a7e9c1587188f94db4f8a87fc41c3eda2",
    "js/physics-engine.js": "92fa112cbbb1b56ddfe2c27176c788722404320e689c28dd15e2148555e5149f",
    "js/tts-audio-bus.js": "ddea53d09fc2310a947d81f67678b624dc4665814722c15bb4710ca2e2812112",
    "llm_client.py": "70b89500290d9af88afc9f537fdc00e1bcdd2c4cefa0119d450361f1c52a245f",
    "memory_store.py": "a5d60366d3cdb5b0e81be4b40a0af7118a994a297e2c5cc7afcbe9e26f8b070a",
    "prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "prompts/persona.txt": "e2452037b1c39fc4f69bf7cd5912719381910e0c9a9e820205dff6a2c2ea6ffe",
    "rag_retriever.py": "6da7c21c3fce28004cdb41d81e48227842cde421d0f3c7f6068f03af0bf51a77",
    "scripts/build_knowledge.py": "97cd7a212c626e823143dae8e78a9167038c8030578ae49e3d604f8573d17b8e",
    "server.py": "ab9c63dcaea728e572052018dfe1551b32bc46bccb30e9d9a64a13c650281929",
    "start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "style.css": "1a857f63c9cba8a35e5353d5104b7bb03f9d043369f259279d321a475c91a68c",
    "tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "tests/test_task2_rag_eval_matrix.py": "1539e9a8fb1fde04ba6988cce20c03262a681fbba70c71e0f59bade6e3ad404c",
    "vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
in_planning_phase = (
    (not has_pre_task3_backup)
    or (not t00_checked)
    or (not ac00_checked)
    or (not checked_biz_stages and not checked_biz_acs)
)
if in_planning_phase:
    observed_studio = {}
    for p in sorted(studio_dir.rglob("*")):
        rel_s = p.relative_to(studio_dir).as_posix()
        if (
            p.name in (".env", ".DS_Store")
            or "__pycache__" in p.parts
            or "logs" in p.relative_to(studio_dir).parts
            or p.name.endswith(("-wal", "-shm"))
        ):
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
    f"AC00_TASK3_PLAN_CHECK_OK docs={len(task3_docs)} headings=5 rules={len(rule_ids)} "
    f"acs={len(spec_acs)} stages={len(stage_rows)} studio_files={len(baseline_studio_sha256)} "
    f"readonly_anchors={len(readonly_anchors)} handoffs_rows={indexed_handoff_rows} blocks={counts}"
)
AC00_PY
```

- [x] AC01 · 已通过（`2026-12-12`，Layer 1/2 双 Python 纯标准库 AST、裸 `jsc -m` 全 7 模块、代理分流、脱敏与 15 路 404 门禁实测通过）。
  - **映射规则**：`R01, R02`
  - **验证方式**：Layer 1 工作区读写边界与 `30` 处只读/历史锚点 SHA-256 核验 + 双 Python 运行时（`.venv_qwen` Python `3.12` 与宿主机 `python3` `3.14`）`py_compile` 与 `sys.stdlib_module_names` AST 导入白名单扫描 + 裸 macOS `jsc -m` 无 DOM 原生 ES Modules 加载与实例化校验（含 `js/choreography-director.js`、`js/dialogue-controller.js`、`js/motion-choreography.js` 及全部 `7` 个 `/js/*.js` 模块）+ Layer 2 隔离临时 `LLM_ENV_FILE` / `LLM_MEMORY_DB_PATH` 子进程下的 `"[REDACTED]"` 凭据脱敏、回环 `ProxyHandler({})` 与外部代理分流、子进程 4 项密钥剥离及原始 TCP Socket 敏感路径变体 HTTP `404` 白名单校验。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-01..T3-05` 增量实施；全程离线自包含运行，绝不读取真实 `Megumin_Live2D_Studio/.env`，绝不写入正式 `Megumin_Live2D_Studio/data/memory.sqlite3`。
  - **预期输出**：双 Python 编译与 AST 白名单扫描打印 `AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK`（`py_files >= 11`，`30` 处只读/历史锚点零改动，无 `.git`/`package.json`/根目录 `data/`）；全部 `7` 个前端 ES Modules 在无 `window`/`document` 的裸 `jsc -m` 下加载与核心类实例化均退出码 `0` 并打印 `AC01_BARE_JSC_ESM_INSTANTIATION_OK`；隔离安全路由探针确认动态密钥与 URL 编码查询均被脱敏为 `"[REDACTED]"`、代理分流准确且全部 `/data/*`、`/config/*`、`/prompts/*`、`/scripts/*`、`/.env*` 变体请求 100% 返回 HTTP `404`，打印 `AC01_SECURITY_PROXY_REDACTION_AND_404_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 1/2，后端独立审计实跑全部退出码 `0`）：双 Python 编译与 AST 白名单输出 `AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.12.14 py_files= 11` 与 `AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.14.6 py_files= 11`（零第三方包、无 `.git`/根 `data/`/`package.json`、`30` 处只读/历史锚点 SHA-256 零改动）；全部 `7` 个 `/js/*.js` 裸 `jsc -m` 无 DOM 加载与实例化通过并输出 `AC01_BARE_JSC_ESM_INSTANTIATION_OK`；隔离安全代理探针输出 `AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404= 15`（回环/外网代理分流、`"[REDACTED]"` 脱敏、4 项子进程密钥剥离与 15 组敏感路径变体 100% 返回 HTTP `404`）。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/motion-choreography.js`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_bin in Megumin_Live_Playground/.venv_qwen/bin/python python3; do
  "$py_bin" - <<'PY'
import ast
import hashlib
import importlib.util
import pathlib
import py_compile
import re
import sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
assert not (root / ".git").exists(), "Unauthorized git init detected"
assert not (root / "data").exists(), "Forbidden root-level data/ outside STUDIO_DIR"
assert not (studio / "package.json").exists(), "Forbidden frontend bundler package.json"
assert not (studio / "node_modules").exists(), "Forbidden frontend node_modules"

banned_pkgs = (
    "jieba", "faiss", "chromadb", "sqlite_vec", "openai", "httpx",
    "fastapi", "uvicorn", "dotenv", "aiohttp", "flask",
)
for pkg in banned_pkgs:
    assert importlib.util.find_spec(pkg) is None, f"Forbidden third-party package installed: {pkg}"

readonly_anchors = {
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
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
    "doc/handoffs/2026-12-10-baseline-to-task1.md": "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158",
    "doc/handoffs/2026-12-10-task1-deepseek-live-verified.md": "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754",
    "doc/handoffs/2026-12-10-task1-flexible-length-emotions.md": "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46",
    "doc/handoffs/2026-12-10-task1-implemented.md": "f94a6e91b4dd1d9e6c386f0b166c17f41d556f6b593cda9b4d0db49058788ba1",
    "doc/handoffs/2026-12-10-task1-plan-finalized.md": "f5340186811e5428f6c78fbf7c5e40aa5ef74a0ece3bd524e2c95edfcd2a0e53",
    "doc/handoffs/2026-12-10-task2-implemented.md": "1a186c5d9cac37cc2a37873d788ac62a343f12fe1aa1f4c379269c10a25053c6",
    "doc/handoffs/2026-12-10-task2-oos-polish.md": "471ce3ac1b4712654974b202f0af3715621d46ea15568975f8e4d87c20400523",
    "doc/handoffs/2026-12-10-task2-plan-finalized.md": "2923fe3733334a1407ac2ff72930e5a696ef7734b5dd84347313225d72e75930",
    "doc/handoffs/2026-12-10-task2-rag-and-edge-hardening.md": "153cbb38849b061fde1ab725aff0cb07aa133f6c3a2eaf0465789fecae324355",
}
for rel, exp_sha in readonly_anchors.items():
    p = root / rel
    assert p.is_file(), f"Missing readonly anchor: {rel}"
    assert hashlib.sha256(p.read_bytes()).hexdigest() == exp_sha, f"Readonly anchor modified: {rel}"

py_files = [p for p in sorted(studio.rglob("*.py")) if "__pycache__" not in p.parts]
required_rels = {
    "server.py",
    "llm_client.py",
    "memory_store.py",
    "rag_retriever.py",
    "scripts/build_knowledge.py",
    "tests/test_task1_llm.py",
    "tests/test_task3_choreography_director.py",
}
present_rels = {p.relative_to(studio).as_posix() for p in py_files}
assert required_rels <= present_rels, f"Missing required python modules: {required_rels - present_rels}"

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

env_ex = (studio / ".env.example").read_text(encoding="utf-8")
assert re.search(r"^DEEPSEEK_API_KEY=\s*$", env_ex, flags=re.M), ".env.example must keep empty DEEPSEEK_API_KEY="
sk_scan_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{16,}\b")
for p in studio.rglob("*"):
    if p.name == ".env" or "__pycache__" in p.parts:
        continue
    if p.is_file() and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        cleaned = p.read_text(encoding="utf-8", errors="ignore").replace("sk-" + "your-api-key-here", "")
        assert not sk_scan_re.search(cleaned), f"Potential hardcoded secret in {p}"

print("AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime=", sys.version.split()[0], "py_files=", len(py_files))
PY
done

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
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
ctrl_uri = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
mch_uri = str((root / "Megumin_Live2D_Studio/js/motion-choreography.js").resolve())

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';
import { DialogueController } from '__CTRL_URI__';
import { MeguminIdleChoreographer } from '__MCH_URI__';

const d = new ChoreographyDirector();
const plans = d.planTurn([{ ja: 'テスト', zh: '测试', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' }]);
if (!Array.isArray(plans) || plans.length !== 1 || !plans[0].motion) {
  throw new Error('ChoreographyDirector headless planTurn failed');
}
const c = new DialogueController({ director: d });
if (c.getState().state !== 'idle') {
  throw new Error('DialogueController headless init failed');
}
const idle = new MeguminIdleChoreographer(new Map());
if (typeof idle.setConfig !== 'function') {
  throw new Error('MeguminIdleChoreographer headless init failed');
}
print('AC01_BARE_JSC_ESM_INSTANTIATION_OK');
"""
mjs_src = (
    mjs_test.replace("__DIR_URI__", dir_uri)
    .replace("__CTRL_URI__", ctrl_uri)
    .replace("__MCH_URI__", mch_uri)
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    rj = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert rj.returncode == 0 and "AC01_BARE_JSC_ESM_INSTANTIATION_OK" in rj.stdout, f"{rj.stdout}\n{rj.stderr}"
    print(rj.stdout.strip())

# Isolated proxy split, [REDACTED] scrubbing, and static 404 whitelist check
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

class LoopbackStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8")
        auth = self.headers.get("Authorization", "")
        loopback_hits.append((self.path, auth))
        if "echo_401" in raw:
            err = json.dumps({"error": {"message": f"upstream echo {auth}"} }).encode("utf-8")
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
local_srv = ThreadingHTTPServer(("127.0.0.1", 0), LoopbackStub)
for srv_obj in (proxy_srv, local_srv):
    threading.Thread(target=srv_obj.serve_forever, daemon=True).start()

child_code = r"""
import io, json, os, socket, sys, threading, urllib.error, urllib.request
from contextlib import redirect_stdout, redirect_stderr
sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client, server

s_env = "sk-" + "a" * 22
s_url = "sk-" + "u" * 22
local_port = int(os.environ["AC01_LOCAL_PORT"])

assert set(server._WORKER_STRIPPED_ENV_KEYS) >= {
    "DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_ENV_FILE"
}
scrubbed = llm_client.redact_secrets(f"请看Bearer {s_env}&use_session=0，正常结尾")
assert s_env not in scrubbed and "[REDACTED]" in scrubbed and "&use_session=0" in scrubbed

buf = io.StringIO()
with redirect_stdout(buf), redirect_stderr(buf):
    srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sp = srv.server_address[1]
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    cfg_raw = direct.open(f"http://127.0.0.1:{sp}/api/llm/config", timeout=5).read().decode("utf-8")
    assert s_env not in cfg_raw and '"api_key"' not in cfg_raw

    # External host routes through HTTP_PROXY
    req_ext = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps({"message": "外网代理测试"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    direct.open(req_ext, timeout=10).read()

    # Loopback bypasses HTTP_PROXY via ProxyHandler({}) and scrubs 401 echo & URL-encoded query
    os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{local_port}/v1"
    req_401 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps({"message": "echo_401"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        direct.open(req_401, timeout=10)
        raise AssertionError("Expected HTTP 502 on upstream 401")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        assert e.code == 502 and s_env not in err_body and "[REDACTED]" in err_body

    rag_raw = direct.open(
        f"http://127.0.0.1:{sp}/api/rag/preview?q=Bearer%20{s_url}&use_session=0",
        timeout=5,
    ).read().decode("utf-8")
    assert s_url not in rag_raw and "[REDACTED]" in rag_raw

    blocked_targets = [
        "/data/memory.sqlite3",
        "/data/knowledge/lore_chunks.json",
        "/data/backups/task2_baseline/manifest.sha256.json",
        "/%64ata/memory.sqlite3",
        "//data/memory.sqlite3",
        "/DATA/memory.sqlite3",
        "/js/../data/memory.sqlite3",
        "/js/..%2fdata/memory.sqlite3",
        "/config/llm_config.json",
        "/config/emotion_map.json",
        "/prompts/persona.txt",
        "/scripts/build_knowledge.py",
        "/.env",
        "/.env.example",
        "/%2eenv",
    ]
    for raw_t in blocked_targets:
        with socket.create_connection(("127.0.0.1", sp), timeout=3) as sock:
            sock.sendall(f"GET {raw_t} HTTP/1.1\r\nHost: 127.0.0.1:{sp}\r\nConnection: close\r\n\r\n".encode("ascii"))
            head = sock.recv(1024).decode("iso-8859-1", errors="replace").splitlines()[0]
            assert " 404 " in head, f"Expected 404 for {raw_t}, got {head}"

    srv.wait_for_extractions(timeout=3.0)
    srv.shutdown()
    srv.server_close()

logs_out = buf.getvalue()
assert s_env not in logs_out and s_url not in logs_out
print(json.dumps({"blocked_404": len(blocked_targets)}))
"""

with tempfile.TemporaryDirectory() as td:
    iso_env = os.path.join(td, "iso.env")
    iso_db = os.path.join(td, "iso.sqlite3")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    env_map = {
        k: v for k, v in os.environ.items()
        if k not in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_ENV_FILE", "LLM_BASE_URL")
    }
    s_env_val = "sk-" + "a" * 22
    env_map.update({
        "LLM_ENV_FILE": iso_env,
        "LLM_MEMORY_BACKEND": "sqlite",
        "LLM_MEMORY_DB_PATH": iso_db,
        "DEEPSEEK_API_KEY": s_env_val,
        "LLM_BASE_URL": "http://api.example.invalid/v1",
        "HTTP_PROXY": f"http://127.0.0.1:{proxy_srv.server_address[1]}",
        "http_proxy": f"http://127.0.0.1:{proxy_srv.server_address[1]}",
        "AC01_LOCAL_PORT": str(local_srv.server_address[1]),
    })
    proc = subprocess.run([sys.executable, "-c", child_code], cwd=str(root), env=env_map, text=True, capture_output=True)
    assert proc.returncode == 0, f"AC01 child security check failed: {proc.stdout}\n{proc.stderr}"
    res_obj = json.loads(proc.stdout.strip().splitlines()[-1])
    assert len(proxy_hits) == 1 and len(loopback_hits) == 1
    print("AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404=", res_obj["blocked_404"])
proxy_srv.shutdown()
local_srv.shutdown()
PY
```

- [x] AC02 · 已通过（`2026-12-12`，Layer 1/2 双 Python 4/6 键向后兼容协议、SQLite 免迁移共存与裸 `jsc -m` 控制器水合实测通过）。
  - **映射规则**：`R03`
  - **验证方式**：Layer 1 双 Python 运行时（`.venv_qwen` `3.12` 与宿主机 `python3` `3.14`）协议契约测试 + 隔离临时 SQLite 跨重启读写核验 + 裸 macOS `jsc -m` 下 `DialogueController` 4/6 键水合兼容校验，逐组覆盖（A）省略 `intensity`/`flavor` 的传统 4 键日语与中文段落、（B）大小写/空白混杂的合法 `intensity` 与全部 12 值 `flavor` 段落、（C）非法枚举与非字符串类型的容错默认归一及 `resolve_segment_choreography()` 统一 6 键水合、（D）双次失败 `fallback` 4 键保真、`build_retry_correction_prompt()` 提示规范及 SQLite 4 键历史行免迁移恢复。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-01` 与 `T3-04` 协议层实施；全程使用 `tempfile.TemporaryDirectory()` 隔离 SQLite 与 `.env`。
  - **预期输出**：双解释器均打印 `AC02_PROTOCOL_4KEY_6KEY_AND_SQLITE_COMPAT_OK`（组 A 与组 D `parse_and_validate_segments()` 精确输出 4 键 `{"ja", "zh", "emotion", "lang"}`，组 B 12 种 `flavor` 与 3 种 `intensity` 清洗准确，组 C 非法值不报错平滑回落且纯 `neutral -> "low"`、其余 `-> "mid"`，SQLite 与 `DialogueController` 同时无损兼容 4 键与 6 键记录），退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 1/2，后端独立审计实跑全部退出码 `0`）：多版本 Python（`.venv_qwen` `3.12.14`、宿主机 `3.14.6` 及 `3.11.15`）均输出 `AC02_PROTOCOL_4KEY_6KEY_AND_SQLITE_COMPAT_OK`（组 A 与组 D 双次失败 `fallback` 精确输出 4 键，组 B 全部 12 种 `flavor` 与 3 档 `intensity` 清洗准确，组 C 非法枚举与非字符串平滑回落且纯 `neutral -> "low"`、其余 `-> "mid"`，隔离临时 SQLite 既有 4 键行与新增 6 键行跨重启共存）；裸 `jsc -m` 输出 `AC02_CONTROLLER_HYDRATE_4KEY_6KEY_OK`。
  - **证据路径**：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_bin in Megumin_Live_Playground/.venv_qwen/bin/python python3; do
  "$py_bin" - <<'PY'
import contextlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import llm_client
from memory_store import MemoryStore, SQLiteMemoryStore

expected_12_flavors = {
    "default", "gentle", "smug", "serious", "doubt", "puzzle",
    "wry", "bluff", "sulk", "fierce", "flustered", "chant",
}
assert set(llm_client.VALID_INTENSITIES) == {"low", "mid", "high"}
assert set(llm_client.VALID_FLAVORS) == expected_12_flavors

# Group (A): Legacy 4-key ja and zh segments omitting intensity/flavor -> exact 4-key output
raw_a = json.dumps({
    "segments": [
        {"ja": "（杖を掲げて）一段目です！", "zh": "第一段！", "emotion": " PROUD "},
        {"ja": "", "zh": "（叉腰）第二段用中文回答！♪~", "emotion": "HAPPY", "lang": " ZH "},
    ]
}, ensure_ascii=False)
segs_a, err_a = llm_client.parse_and_validate_segments(raw_a)
assert err_a == "" and segs_a == [
    {"ja": "一段目です！", "zh": "第一段！", "emotion": "proud", "lang": "ja"},
    {"ja": "", "zh": "第二段用中文回答！", "emotion": "happy", "lang": "zh"},
], f"Group A exact 4-key compat broken: {segs_a}"

# Group (B): Mixed-case/whitespace valid intensity (low/mid/high) & all 12 flavors
all_flavors = sorted(expected_12_flavors)
for batch_start in (0, 6):
    batch_flvs = all_flavors[batch_start:batch_start + 6]
    ints_cycle = [" LOW ", "mid", " HIGH ", "low", " MID ", "high"]
    raw_b = json.dumps({
        "segments": [
            {
                "ja": f"テスト台詞第{i + 1}番でございます。",
                "zh": f"测试台词第{i + 1}句。",
                "emotion": "angry" if flv == "fierce" else "proud",
                "intensity": ints_cycle[i],
                "flavor": f"  {flv.upper() if i % 2 == 0 else flv}  ",
            }
            for i, flv in enumerate(batch_flvs)
        ]
    }, ensure_ascii=False)
    segs_b, err_b = llm_client.parse_and_validate_segments(raw_b, max_segments=6)
    assert err_b == "" and segs_b is not None and len(segs_b) == 6
    for i, flv in enumerate(batch_flvs):
        assert set(segs_b[i].keys()) == {"ja", "zh", "emotion", "lang", "intensity", "flavor"}
        assert segs_b[i]["flavor"] == flv
        assert segs_b[i]["intensity"] == ints_cycle[i].strip().lower()

# Group (C): Invalid enum strings & non-string types -> smooth fallback without error/retry
raw_c = json.dumps({
    "segments": [
        {"ja": "静かに待っていますね。", "zh": "安静等着你哦。", "emotion": "neutral", "intensity": "ultra", "flavor": "unknown"},
        {"ja": "どういうことですか？", "zh": "怎么回事呀？", "emotion": "neutral", "intensity": 999, "flavor": " WRY "},
        {"ja": "ふふん、任せてください！", "zh": "哼哼，交给我吧！", "emotion": "proud", "intensity": None, "flavor": ["bad"]},
    ]
}, ensure_ascii=False)
segs_c, err_c = llm_client.parse_and_validate_segments(raw_c)
assert err_c == "" and segs_c is not None
assert segs_c[0]["intensity"] == "low" and segs_c[0]["flavor"] == "default"
assert segs_c[1]["intensity"] == "mid" and segs_c[1]["flavor"] == "wry"
assert segs_c[2]["intensity"] == "mid" and segs_c[2]["flavor"] == "default"

assert llm_client.resolve_segment_choreography({"ja": "はい。", "zh": "好的。", "emotion": "neutral", "lang": "ja"}) == {
    "ja": "はい。", "zh": "好的。", "emotion": "neutral", "lang": "ja", "intensity": "low", "flavor": "default"
}
assert llm_client.resolve_segment_choreography(segs_a[0])["intensity"] == "mid"

# Group (D): Retry prompt, double-failure 4-key fallback, pre-existing 4-key SQLite rows + 6-key persistence
retry_prompt = llm_client.build_retry_correction_prompt(6)
for tok in ("lang", "intensity", "flavor"):
    assert tok in retry_prompt, f"Retry prompt missing {tok}: {retry_prompt}"

class FailStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        out = json.dumps({"id": "f1", "choices": [{"message": {"role": "assistant", "content": "not json"} }]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

fail_srv = ThreadingHTTPServer(("127.0.0.1", 0), FailStub)
threading.Thread(target=fail_srv.serve_forever, daemon=True).start()
try:
    with tempfile.TemporaryDirectory() as td:
        env_p = os.path.join(td, "fb.env")
        pathlib.Path(env_p).write_text("", encoding="utf-8")
        cfg = llm_client.load_runtime_config(environ={
            "LLM_ENV_FILE": env_p,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{fail_srv.server_address[1]}/v1",
            "DEEPSEEK_API_KEY": "sk-" + "f" * 22,
        })
        fb_res = llm_client.StatelessLLMClient().chat("触发双次失败降级", config=cfg)
        assert fb_res.fallback is True and fb_res.retried is True
        assert set(fb_res.segments[0].keys()) == {"ja", "zh", "emotion", "lang"}

        # Pre-existing raw 4-key SQLite row + newly appended 6-key row
        db_p = os.path.join(td, "compat.sqlite3")
        mem_init = SQLiteMemoryStore(db_path=db_p, max_turns=10)
        mem_init.close()
        legacy_seg = [{"ja": "昔の記録です。", "zh": "旧的四键记录。", "emotion": "happy", "lang": "ja"}]
        with contextlib.closing(sqlite3.connect(db_p)) as conn:
            conn.execute(
                "INSERT INTO dialogue_turns (turn_index, user_text, assistant_raw, segments_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (1, "旧轮次提问", json.dumps({"segments": legacy_seg}, ensure_ascii=False), json.dumps(legacy_seg, ensure_ascii=False), time.time() - 10),
            )
            conn.commit()

        mem_reopen = SQLiteMemoryStore(db_path=db_p, max_turns=10)
        mem_reopen.append_turn("新轮次提问", [segs_b[0]])
        mem_reopen.close()

        mem_verify = SQLiteMemoryStore(db_path=db_p, max_turns=10)
        hist = mem_verify.get_history()
        mem_verify.close()
        assert len(hist) == 2
        assert set(hist[0]["segments"][0].keys()) == {"ja", "zh", "emotion", "lang"}
        assert set(hist[1]["segments"][0].keys()) == {"ja", "zh", "emotion", "lang", "intensity", "flavor"}
finally:
    fail_srv.shutdown()
    fail_srv.server_close()

print("AC02_PROTOCOL_4KEY_6KEY_AND_SQLITE_COMPAT_OK runtime=", sys.version.split()[0])
PY
done

Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import subprocess
import tempfile

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_uri = str(pathlib.Path("Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())

mjs_test = r"""
import { DialogueController } from '__CTRL_URI__';

const ctrl = new DialogueController();
const hydrated = ctrl.hydrateHistory([
  { turn_index: 1, user: '旧四键', segments: [{ ja: 'はい。', zh: '好。', emotion: 'neutral', lang: 'ja' }] },
  { turn_index: 2, user: '新六键', segments: [{ ja: 'ふふん！', zh: '哼哼！', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' }] },
]);
if (hydrated.length !== 2 || hydrated[1].segments[0].flavor !== 'bluff' || hydrated[1].segments[0].intensity !== 'mid') {
  throw new Error('DialogueController.hydrateHistory failed to preserve 6-key fields: ' + JSON.stringify(hydrated));
}
print('AC02_CONTROLLER_HYDRATE_4KEY_6KEY_OK');
"""
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_test.replace("__CTRL_URI__", ctrl_uri))
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "AC02_CONTROLLER_HYDRATE_4KEY_6KEY_OK" in r.stdout, f"{r.stdout}\n{r.stderr}"
    print(r.stdout.strip())
PY
```

- [x] AC03 · 已通过（`2026-12-12`，Layer 2 `L0` 人设考据与静态前缀缓存、Mock 分支及轻 RAG 红眼冷却联动实测通过）。
  - **映射规则**：`R04`
  - **验证方式**：Layer 2 扫描 `Megumin_Live2D_Studio/prompts/persona.txt` 全部 29 卷考据锚点（含 `eyeGlow:true`）、`intensity`/`flavor` 与分级红眼纪律及全部内嵌单行 JSON 示例（核验 `parse_and_validate_segments()`、8 情绪全覆盖、多元强度风味、`cp932` 纯度与禁词正则）+ `generate_mock_segments()` 分支优先级与风味覆盖校验 + 本地回环 OpenAI 桩核验 `trailing_system` 跨话题 `messages[0]` 100% 字节级一致与免重启热加载 + `MeguminRagRetriever` 近 `2` 轮 `excited` 与 `angry + fierce` 红眼冷却联动测试。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-01` 后端人设、Mock 与轻 RAG 红眼冷却升级；全程离线使用临时文件拷贝测试热加载，不改动工作区文件。
  - **预期输出**：打印 `AC03_PERSONA_PREFIX_CACHE_MOCK_AND_COOLDOWN_OK`（`persona.txt` 考据锚点完整、跨话题 `messages[0]` 字节完全相等、内嵌示例 `>= 3` 组覆盖全 8 情绪与双语且 `cp932` 零禁词、Mock 分支兼顾既有断言与多元 `intensity`/`flavor`、`excited` 与 `angry+fierce` 历史均激活 `cooldown_active == True` 而普通 `angry+serious` 不误触冷却），退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 2，后端独立审计实跑退出码 `0`）：输出 `AC03_PERSONA_PREFIX_CACHE_MOCK_AND_COOLDOWN_OK examples= 6`（`persona.txt` 12 项 29 卷考据/协议锚点与 `eyeGlow:true` 完好，6 组内嵌 JSON 示例覆盖全 8 情绪与双语且 `cp932`/字数 `30..95`/禁词/古风错接/孤立 `僕` 零违例，`trailing_system` 跨话题 `messages[0]` 字节级一致与免重启热加载通过，`generate_mock_segments()` 混语→中文→日语优先级与多元 `intensity`/`flavor` 完好，`MeguminRagRetriever` `excited` 与 `angry+fierce` 均激活近 2 轮 `cooldown_active == True` 且普通 `angry+serious` 不误触冷却）；**同日 Task A #4 回炉加固复验（后端独立审计 `0/0/0` + `test_task3_backend_rework.py` 9/9 OK）**：`_use_header` 实测 `token_budget = 107..350`（含 `140..154`）`0` 断崖、`1..106` `0` 溢出；威慑/红瞳触发词与孤儿 Few-Shot 冷却守卫注入全通过；`_downgrade_segment_for_cooldown` 对全部 8 情绪统一降级 `fierce->serious`/`chant->smug`/`excited->proud` 且 `_strip_markdown_fences` 兼容围栏 JSON；`_build_snapshot` 预计算 `has_red_eye`（`excited` + `angry+fierce`）接入 Stage 2 `0.3x` 降权与 `trim_notes`；CLI `--fierce` 与 `--lang zh` `ja=""` 及 `normalize_intensity(..., valid_emotions=...)` 全通过。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`Megumin_Live2D_Studio/tests/test_task3_backend_rework.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import llm_client
import rag_retriever
from rag_retriever import MeguminRagRetriever

# 1) persona.txt canon anchors, eyeGlow:true regex, embedded JSON examples & cp932 purity
persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
for anchor in (
    "爆炎", "16~17", "芸芸", "ウォルバク", "首領", "副首領",
    "银发盗贼团", "巴尼尔", "angry", "lang", "intensity", "flavor",
):
    assert anchor in persona, f"Missing persona anchor: {anchor}"
assert re.search(r"eyeGlow\s*:\s*true", persona), "Missing eyeGlow:true compatibility anchor in persona.txt"

bad_ja_words = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")
bad_ja_char_re = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")

examples = []
for lno, raw_ln in enumerate(persona.splitlines(), 1):
    sln = raw_ln.strip()
    if sln.startswith("{") and '"segments"' in sln:
        segs, err = llm_client.parse_and_validate_segments(sln, max_segments=6)
        assert not err and segs, f"Invalid persona JSON example at L{lno}: {err}"
        for seg in segs:
            if seg["lang"] == "ja":
                ja = seg["ja"]
                assert 30 <= len(ja) <= 95, f"L{lno} ja length out of 30..95: {len(ja)}"
                assert not bad_ja_char_re.search(ja), f"L{lno} bad char in ja: {ja}"
                assert all(w not in ja for w in bad_ja_words), f"L{lno} forbidden word in ja: {ja}"
                assert not archaic_gaii_re.search(ja), f"L{lno} archaic ~がいいです in ja: {ja}"
                assert not bare_boku_re.search(ja), f"L{lno} bare 僕 in ja: {ja}"
                ja.encode("cp932")
            else:
                assert seg["lang"] == "zh" and seg["ja"] == "" and 1 <= len(seg["zh"]) <= 85
        red_in_ex = sum(
            1 for s in segs
            if s["emotion"] == "excited" or (s["emotion"] == "angry" and s.get("flavor") == "fierce")
        )
        assert red_in_ex <= 2, f"Persona example at L{lno} exceeded <=2 red-eye discipline: {red_in_ex}"
        examples.append(segs)

assert len(examples) >= 3
assert {s["emotion"] for ex in examples for s in ex} == set(llm_client.VALID_EMOTIONS)
assert any(len(ex) == 1 for ex in examples)
assert any(len(ex) >= 3 and len({s["emotion"] for s in ex}) == 1 for ex in examples)
assert any(len(ex) == 5 and len({s["emotion"] for s in ex}) >= 4 for ex in examples)
assert any(s["lang"] == "zh" for ex in examples for s in ex)
example_flavors = {s.get("flavor") for ex in examples for s in ex if s.get("flavor")}
example_intensities = {s.get("intensity") for ex in examples for s in ex if s.get("intensity")}
assert {"low", "mid", "high"} <= example_intensities, f"Examples must demonstrate low/mid/high: {example_intensities}"
assert len(example_flavors - {"default"}) >= 4, f"Examples must demonstrate diverse flavors: {example_flavors}"

# 2) generate_mock_segments priority, backward-compat sequences & rich intensity/flavor coverage
mix_m = llm_client.generate_mock_segments("来一段中日混语双语混测，顺便用中文聊")
assert mix_m[0]["lang"] == "ja" and mix_m[1]["lang"] == "zh" and mix_m[1]["ja"] == ""
zh_m = llm_client.generate_mock_segments("惠惠，请用中文陪我聊聊爆裂魔法吧")
assert all(s["lang"] == "zh" and s["ja"] == "" for s in zh_m)
exp_m = llm_client.generate_mock_segments("请来一段爆裂魔法！")
assert [s["emotion"] for s in exp_m] == ["surprised", "angry", "proud", "excited", "shy"]
calm_m = llm_client.generate_mock_segments("今天好累，安静陪陪我")
assert len(calm_m) >= 3 and {s["emotion"] for s in calm_m} == {"happy"}
tease_m = llm_client.generate_mock_segments("笨蛋惠惠")
assert [s["emotion"] for s in tease_m] == ["angry", "shy"] and all("べ、別に" not in s["ja"] for s in tease_m)
greet_m = llm_client.generate_mock_segments("你好呀")
assert [s["emotion"] for s in greet_m] == ["happy", "proud"]

mock_samples = (
    mix_m + zh_m + exp_m + calm_m + tease_m + greet_m
    + llm_client.generate_mock_segments("嘴硬死撑一下")
    + llm_client.generate_mock_segments("无奈苦笑")
    + llm_client.generate_mock_segments("气鼓鼓")
)
mock_flavors = {llm_client.resolve_segment_choreography(s)["flavor"] for s in mock_samples}
mock_intensities = {llm_client.resolve_segment_choreography(s)["intensity"] for s in mock_samples}
assert {"low", "mid", "high"} <= mock_intensities and len(mock_flavors) >= 4

# 3) trailing_system messages[0] byte invariance across topics + hot reload
captured_reqs = []

class CaptureStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        captured_reqs.append(json.loads(raw.decode("utf-8")))
        out = json.dumps({
            "id": "c1",
            "choices": [{"message": {"role": "assistant", "content": json.dumps({
                "segments": [{"ja": "承知いたしました、準備万端ですよ。", "zh": "明白了，已经准备万全啦。", "emotion": "happy", "lang": "ja", "intensity": "low", "flavor": "gentle"}]
            }, ensure_ascii=False)} }],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub_srv = ThreadingHTTPServer(("127.0.0.1", 0), CaptureStub)
threading.Thread(target=stub_srv.serve_forever, daemon=True).start()
try:
    with tempfile.TemporaryDirectory() as td:
        env_p = os.path.join(td, "p.env")
        persona_tmp = os.path.join(td, "persona_tmp.txt")
        pathlib.Path(env_p).write_text("", encoding="utf-8")
        shutil.copyfile(llm_client.DEFAULT_PERSONA_PATH, persona_tmp)
        cfg = llm_client.load_runtime_config(environ={
            "LLM_ENV_FILE": env_p,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{stub_srv.server_address[1]}/v1",
            "DEEPSEEK_API_KEY": "sk-" + "p" * 22,
            "LLM_RAG_INJECT_MODE": "trailing_system",
        })
        client = llm_client.StatelessLLMClient(persona_path=persona_tmp)
        client.chat("日常问候", config=cfg, dynamic_context="")
        client.chat("讲讲沃尔巴克", config=cfg, dynamic_context="[动态考据] ウォルバク与爆裂魔法")
        assert captured_reqs[0]["messages"][0]["content"] == captured_reqs[1]["messages"][0]["content"]
        assert [m["role"] for m in captured_reqs[1]["messages"]] == ["system", "system", "user"]

        with open(persona_tmp, "a", encoding="utf-8") as f:
            f.write("\n# AC03_HOT_RELOAD_PROBE\n")
        client.chat("验证热加载", config=cfg, dynamic_context="")
        assert "AC03_HOT_RELOAD_PROBE" in captured_reqs[2]["messages"][0]["content"]
finally:
    stub_srv.shutdown()
    stub_srv.server_close()

# 4) MeguminRagRetriever 2-turn red-eye cooldown sync (excited + angry/fierce vs ordinary angry/serious)
for compat_sub in ("红眼冷却", '严禁输出 "excited"', "proud"):
    assert compat_sub in rag_retriever.COOLDOWN_GUARD_TEXT, f"Missing cooldown anchor {compat_sub!r}"

retriever = MeguminRagRetriever()
r_exc = retriever.retrieve(
    "再来一发爆裂魔法咏唱",
    recent_turns=[{"user": "放炮", "segments": [{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}]}],
    token_budget=750,
)
r_fierce = retriever.retrieve(
    "再来一发爆裂魔法咏唱",
    recent_turns=[{"user": "挑衅底线", "segments": [{"ja": "許しませんよ！", "zh": "绝不原谅！", "emotion": "angry", "lang": "ja", "intensity": "high", "flavor": "fierce"}]}],
    token_budget=750,
)
r_normal_angry = retriever.retrieve(
    "再来一发爆裂魔法咏唱",
    recent_turns=[{"user": "普通拌嘴", "segments": [{"ja": "もう、怒りますよ！", "zh": "真是的，我要生气了哦！", "emotion": "angry", "lang": "ja", "intensity": "mid", "flavor": "serious"}]}],
    token_budget=750,
)
assert r_exc.cooldown_active is True, "excited turn must trigger 2-turn red-eye cooldown"
assert r_fierce.cooldown_active is True, "angry+fierce turn must trigger 2-turn red-eye cooldown"
assert r_normal_angry.cooldown_active is False, "ordinary angry+serious must NOT trigger red-eye cooldown"

print("AC03_PERSONA_PREFIX_CACHE_MOCK_AND_COOLDOWN_OK examples=", len(examples))
PY
```

- [x] AC04 · 已通过（`2026-12-12`，Layer 1/2 `emotion_map.json` 19 动作 × 9 表情全可达与 8 情绪公开配置兼容实测通过）。
  - **映射规则**：`R05`
  - **验证方式**：Layer 1 读取 `Megumin_Live2D_Studio/config/emotion_map.json` 并与 `server.py:build_model_metadata()` 导出的只读模型真实元数据及 `llm_client.StatelessLLMClient().get_public_config()` 返回载荷做交叉核验 + 裸 macOS `jsc -m` 驱动 `ChoreographyDirector` 执行穷举采样可达性证明（确认顶层 8 大情绪既有 5 键 100% 完好、`/api/llm/config` 中 `len(pub["emotions"]) == 8` 向后兼容且 `pub["director_config"]` 完整承载 `directorPools`、配置池零悬空拼写错误，且全部 `19` 个 `00_*` 动作——含全部 `11` 个新解锁动作——与全部 `9` 个 `20_Expression_*` 面部叠加层均具有正权重并能由 `ChoreographyDirector.planTurn()` 实际产出，包含 `bluff`、`wry`、`sulk`、`doubt`、`fierce`、`chant` 六大招牌跨维配方）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-01` 与 `T3-02` `llm_client.py`、`config/emotion_map.json` 及 `js/choreography-director.js` 开发。
  - **预期输出**：打印 `AC04_EMOTION_MAP_19_MOTIONS_9_EXPRESSIONS_REACHABLE_OK motions=19 expressions=9 newly_unlocked=11 public_emotions=8`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 1/2，后端与前端独立审计均实跑退出码 `0`）：输出 `AC04_EMOTION_MAP_19_MOTIONS_9_EXPRESSIONS_REACHABLE_OK motions=19 expressions=9 newly_unlocked=11 public_emotions=8`（顶层 8 大情绪既有 5 键字节级完好，`GET /api/llm/config` 保持 `len(emotions) == 8` 并以并列字段 `director_config` 下发完整解耦池；静态配置遍历与裸 `jsc -m` `ChoreographyDirector.planTurn()` 实跑采样双证 100% 覆盖全部 `19` 组动作——含全部 `11` 组新解锁动作——与全部 `9` 组表情，含 `bluff`/`wry`/`sulk`/`doubt`/`fierce`/`chant` 六大招牌跨系配方，零悬空拼写错误）。
  - **证据路径**：`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/server.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from unittest import mock

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import llm_client
import server

meta = server.build_model_metadata()
model_motions = {m["name"] for m in meta["motions"]}
model_exprs = {e["name"] for e in meta["expressions"]}
assert len(model_motions) == 19 and len(model_exprs) == 9

newly_unlocked_11 = {
    "00_Happy_02", "00_Appeal_01", "00_Skill_01", "00_Skill_02",
    "00_Anger_02", "00_Anger_03", "00_Cry_01", "00_Doubt_01",
    "00_Puzzle_01", "00_Serious_01", "00_Upset_01",
}
assert newly_unlocked_11 <= model_motions

emap_path = root / "Megumin_Live2D_Studio/config/emotion_map.json"
emap = json.loads(emap_path.read_text(encoding="utf-8"))

# (A) Legacy 8 emotions top-level 5-key backward compatibility
legacy_8 = ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited")
for emo in legacy_8:
    assert emo in emap and isinstance(emap[emo], dict), f"Missing top-level emotion {emo}"
    for req_k in ("label", "motion", "expression", "eyeGlow", "exprOnly"):
        assert req_k in emap[emo], f"Missing legacy key {req_k} in emotion_map[{emo}]"
    assert emap[emo]["motion"] in model_motions, f"Invalid legacy motion in {emo}"
    if emap[emo]["expression"] is not None:
        assert emap[emo]["expression"] in model_exprs
    if emap[emo]["exprOnly"] is not None:
        assert emap[emo]["exprOnly"] in model_exprs

with tempfile.TemporaryDirectory() as td:
    iso_env = os.path.join(td, "ac04_iso.env")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
        pub = llm_client.StatelessLLMClient(emotion_map_path=str(emap_path)).get_public_config()
assert len(pub["emotions"]) == 8 and set(pub["emotions"].keys()) == set(legacy_8), (
    f"GET /api/llm/config emotions must keep exact 8 keys for backward-compat, got: {list(pub['emotions'].keys())}"
)
assert isinstance(pub.get("director_config"), dict) and "directorPools" in pub["director_config"], (
    f"GET /api/llm/config missing full director_config payload: {list(pub.keys())}"
)

# (B) Structured pool traversal: zero dangling typos + 100% 19x9 positive-weight coverage
cfg_motions: set[str] = set()
cfg_exprs: set[str] = set()
red_overlay = (emap.get("redEyeRule") or {}).get("overlay")
if red_overlay:
    assert red_overlay in model_exprs, f"Unknown redEyeRule.overlay: {red_overlay}"
    cfg_exprs.add(red_overlay)

def collect_pool_assets(node, path_ctx="root"):
    if isinstance(node, dict):
        if isinstance(node.get("motions"), list):
            for it in node["motions"]:
                name = it.get("name")
                assert name in model_motions, f"Dangling motion {name!r} at {path_ctx}.motions"
                if float(it.get("weight", 0)) > 0:
                    cfg_motions.add(name)
        if isinstance(node.get("motionsByEmotion"), dict):
            for ek, lst in node["motionsByEmotion"].items():
                for it in lst:
                    name = it.get("name")
                    assert name in model_motions, f"Dangling motion {name!r} at {path_ctx}.motionsByEmotion.{ek}"
                    if float(it.get("weight", 0)) > 0:
                        cfg_motions.add(name)
        if isinstance(node.get("expressions"), list):
            for it in node["expressions"]:
                name = it.get("name")
                if name is not None:
                    assert name in model_exprs, f"Dangling expression {name!r} at {path_ctx}.expressions"
                    if float(it.get("weight", 0)) > 0:
                        cfg_exprs.add(name)
        if isinstance(node.get("expressionsByEmotion"), dict):
            for ek, lst in node["expressionsByEmotion"].items():
                for it in lst:
                    name = it.get("name")
                    if name is not None:
                        assert name in model_exprs, f"Dangling expression {name!r} at {path_ctx}.expressionsByEmotion.{ek}"
                        if float(it.get("weight", 0)) > 0:
                            cfg_exprs.add(name)
        if node.get("exprOnlyFallbackExpression") is not None:
            fb_e = node["exprOnlyFallbackExpression"]
            assert fb_e in model_exprs, f"Dangling exprOnlyFallbackExpression {fb_e!r} at {path_ctx}"
            cfg_exprs.add(fb_e)
        for k, v in node.items():
            collect_pool_assets(v, f"{path_ctx}.{k}")
    elif isinstance(node, list):
        for i, elem in enumerate(node):
            collect_pool_assets(elem, f"{path_ctx}[{i}]")

assert isinstance(emap.get("directorPools"), dict), "Missing directorPools in emotion_map.json"
assert isinstance(emap.get("flavorRecipes"), dict), "Missing flavorRecipes in emotion_map.json"
for req_recipe in ("bluff", "wry", "sulk", "doubt", "fierce", "chant"):
    assert req_recipe in emap["flavorRecipes"], f"Missing required cross-combo recipe: {req_recipe}"

collect_pool_assets(emap["directorPools"], "directorPools")
collect_pool_assets(emap["flavorRecipes"], "flavorRecipes")
assert cfg_motions == model_motions, f"Unreachable motions in emotion_map.json: {model_motions - cfg_motions}"
assert cfg_exprs == model_exprs, f"Unreachable expressions in emotion_map.json: {model_exprs - cfg_exprs}"

# (C) Live ChoreographyDirector sampling reachability proof in bare jsc -m across 19 motions & 9 expressions
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_json_lit = json.dumps(emap, ensure_ascii=False)

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(20261211);

const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const intensities = ['low', 'mid', 'high'];
const flavors = ['default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle', 'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant'];

const observedMotions = new Set();
const observedExprs = new Set();

for (let round = 0; round < 18; round += 1) {
  for (const emotion of emotions) {
    for (const intensity of intensities) {
      for (const flavor of flavors) {
        const [plan] = director.planTurn([{ emotion, intensity, flavor }]);
        if (plan.motion) observedMotions.add(plan.motion);
        if (plan.expression) observedExprs.add(plan.expression);
        if (plan.eyeGlow || plan.eyeGlowWeight > 0) observedExprs.add('20_Expression_Eye_01');
      }
    }
  }
}

print(JSON.stringify({
  motions: Array.from(observedMotions).sort(),
  expressions: Array.from(observedExprs).sort(),
}));
"""
mjs_src = mjs_test.replace("__DIR_URI__", dir_uri).replace("__EMAP_JSON__", emap_json_lit)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    rj = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert rj.returncode == 0, f"AC04 jsc reachability run failed: {rj.stdout}\n{rj.stderr}"
    sampled = json.loads(rj.stdout.strip().splitlines()[-1])

assert set(sampled["motions"]) == model_motions, f"Director failed to emit motions: {model_motions - set(sampled['motions'])}"
assert set(sampled["expressions"]) == model_exprs, f"Director failed to emit expressions: {model_exprs - set(sampled['expressions'])}"

print(
    f"AC04_EMOTION_MAP_19_MOTIONS_9_EXPRESSIONS_REACHABLE_OK "
    f"motions={len(sampled['motions'])} expressions={len(sampled['expressions'])} "
    f"newly_unlocked={len(newly_unlocked_11)} public_emotions={len(pub['emotions'])}"
)
PY
```

- [x] AC05 · 已通过（`2026-12-12`，Layer 1/2 裸 `jsc -m` 确定性种子 PRNG、三档强度权重区间与 `N=3` 防复读实测通过）。
  - **映射规则**：`R06`
  - **验证方式**：Layer 1/2 在裸 macOS `jsc -m` 下加载 `Megumin_Live2D_Studio/js/choreography-director.js` 与 `config/emotion_map.json`，逐项验证：（A）`setSeed(42)`（及字符串种子）连续两次对同一组多轮 `(emotion, intensity, flavor)` 抽签的 100% 确定性复现；（B）`"low"`、`"mid"`、`"high"` 三档强度在 `happy`/`proud`/`neutral` 下的基底姿态偏好、微动作与 `exprWeight` 分布区间（`"low"` `0.60..0.85`、`"mid"` `0.85..1.00`、`"high"` `1.00`）；（C）候选动作数 `>= 2` 的情绪池连续 `12` 次独立段强制换姿抽签在滑动窗口 `N=3` 内零相邻机械重复非待机动作，且单候选池（`neutral/low`）安全返回不报错。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-02` `config/emotion_map.json` 与 `js/choreography-director.js` 开发。
  - **预期输出**：打印 `AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 1/2，Round 3 前端独立审计实跑退出码 `0`）：输出 `AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK`（`setSeed(42)` 跨实例多次抽签 100% 确定性复现；全 `8×12` 组合三档 `exprWeight` 严守 `low 0.60..0.85`、`mid 0.85..1.00`、`high 1.00` 且轻强度偏好 `00_Wait_01` 基底姿态；多候选池连续 12 抽满足滑动窗口 `N=3` 零相邻机械重复，单候选 `neutral/low` 安全返回不报错）；**同日 Task A #2 回炉加固复验（前端独立审计 `0/0/0` + `test_24` OK）**：`00_Wait_01` 换姿老化窗口生效，全部 `13/13` 混合池 × `60` 轮 × `5` 种子 × `win=1..4` 实测 `0` 纯待机饥饿；`createMulberry32` `getState`/`setState`（含 `state=0`）确保 `previewPlan(..., { commit: false })` 零 PRNG 污染；`effectiveFlavor` 白名单回退通过。
  - **证据路径**：`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_lit = (root / "Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';

const emotionMap = __EMAP_JSON__;

// (A) Deterministic seed reproducibility across multi-segment & multi-turn batches
const batchInput = [
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'angry', intensity: 'high', flavor: 'fierce' },
  { emotion: 'sad', intensity: 'low', flavor: 'wry' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
];

const dir1 = new ChoreographyDirector({ emotionMap });
dir1.setSeed(42);
const runA1 = batchInput.map((seg) => dir1.planTurn([seg])[0]);

dir1.setSeed(42);
dir1.resetTurnState({ keepCooldown: false });
const runA2 = batchInput.map((seg) => dir1.planTurn([seg])[0]);

const dir2 = new ChoreographyDirector({ emotionMap });
dir2.setSeed(42);
const runA3 = batchInput.map((seg) => dir2.planTurn([seg])[0]);

if (JSON.stringify(runA1) !== JSON.stringify(runA2) || JSON.stringify(runA1) !== JSON.stringify(runA3)) {
  throw new Error('Seed 42 deterministic sequence mismatch: ' + JSON.stringify({ runA1, runA2, runA3 }));
}

// (B) Intensity tiers ('low' vs 'mid' vs 'high') across happy / proud / neutral
const validMicroIds = new Set([
  null,
  'M-1_proud_chin',
  'M-2_scholar_tilt',
  'M-3_side_glance',
  'M-4_crimson_twinkle',
]);
const dirB = new ChoreographyDirector({ emotionMap });
dirB.setSeed(2026);

for (const emo of ['happy', 'proud', 'neutral']) {
  let lowWaitHits = 0;
  const trials = 40;
  for (let i = 0; i < trials; i += 1) {
    const [pLow] = dirB.planTurn([{ emotion: emo, intensity: 'low', flavor: 'default' }]);
    if (pLow.motion === '00_Wait_01') lowWaitHits += 1;
    if (pLow.expression !== null && !(pLow.exprWeight >= 0.60 && pLow.exprWeight <= 0.85)) {
      throw new Error(`Low intensity exprWeight out of [0.60, 0.85] for ${emo}: ${pLow.exprWeight}`);
    }
    if (!validMicroIds.has(pLow.microAction ?? null)) {
      throw new Error(`Unexpected microAction ID: ${pLow.microAction}`);
    }

    const [pMid] = dirB.planTurn([{ emotion: emo, intensity: 'mid', flavor: 'default' }]);
    if (pMid.expression !== null && !(pMid.exprWeight >= 0.85 && pMid.exprWeight <= 1.00)) {
      throw new Error(`Mid intensity exprWeight out of [0.85, 1.00] for ${emo}: ${pMid.exprWeight}`);
    }

    const [pHigh] = dirB.planTurn([{ emotion: emo, intensity: 'high', flavor: 'default' }]);
    if (pHigh.expression !== null && Math.abs(pHigh.exprWeight - 1.0) > 1e-6) {
      throw new Error(`High intensity exprWeight must be 1.0 for ${emo}, got ${pHigh.exprWeight}`);
    }
  }
  if (lowWaitHits < Math.floor(trials * 0.55)) {
    throw new Error(`Low intensity ${emo} did not prefer base 00_Wait_01 posture: ${lowWaitHits}/${trials}`);
  }
}

// Also verify exprWeight tier bounds hold across all 12 flavors when expression !== null
const all12Flavors = ['default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle', 'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant'];
for (const emo of ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited']) {
  for (const flv of all12Flavors) {
    const [pL] = dirB.planTurn([{ emotion: emo, intensity: 'low', flavor: flv }]);
    if (pL.expression !== null && !(pL.exprWeight >= 0.60 && pL.exprWeight <= 0.85)) {
      throw new Error(`Low exprWeight out of [0.60, 0.85] on ${emo}+${flv}: ${pL.exprWeight}`);
    }
    const [pM] = dirB.planTurn([{ emotion: emo, intensity: 'mid', flavor: flv }]);
    if (pM.expression !== null && !(pM.exprWeight >= 0.85 && pM.exprWeight <= 1.00)) {
      throw new Error(`Mid exprWeight out of [0.85, 1.00] on ${emo}+${flv}: ${pM.exprWeight}`);
    }
    const [pH] = dirB.planTurn([{ emotion: emo, intensity: 'high', flavor: flv }]);
    if (pH.expression !== null && Math.abs(pH.exprWeight - 1.0) > 1e-6) {
      throw new Error(`High exprWeight !== 1.0 on ${emo}+${flv}: ${pH.exprWeight}`);
    }
  }
}

// (C) Sliding window N=3 anti-repeat cooldown across 12 consecutive forced-switch draws
const dirC = new ChoreographyDirector({ emotionMap });
dirC.setSeed(99);

for (const poolSpec of [
  { emotion: 'excited', intensity: 'high', flavor: 'default', poolSize: 3 },
  { emotion: 'angry', intensity: 'mid', flavor: 'default', poolSize: 3 },
  { emotion: 'proud', intensity: 'mid', flavor: 'default', poolSize: 2 },
]) {
  dirC.resetTurnState({ keepCooldown: false });
  const drawn = [];
  for (let step = 0; step < 12; step += 1) {
    const [plan] = dirC.planTurn([poolSpec]);
    drawn.push(plan.motion);
    if (step >= 1 && drawn[step] !== '00_Wait_01' && drawn[step] === drawn[step - 1]) {
      throw new Error(`Adjacent mechanical repeat detected in ${poolSpec.emotion}: ${JSON.stringify(drawn)}`);
    }
    if (poolSpec.poolSize >= 3 && step >= 2 && (drawn[step] === drawn[step - 1] || drawn[step] === drawn[step - 2])) {
      throw new Error(`N=3 window failed on 3-candidate pool ${poolSpec.emotion}: ${JSON.stringify(drawn)}`);
    }
  }
}

// Single-candidate pool safe fallback (12 draws without error)
for (let step = 0; step < 12; step += 1) {
  const [singlePlan] = dirC.planTurn([{ emotion: 'neutral', intensity: 'low', flavor: 'default' }]);
  if (singlePlan.motion !== '00_Wait_01') {
    throw new Error('Expected single-candidate neutral/low to return 00_Wait_01, got ' + singlePlan.motion);
  }
}

print('AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK');
"""
mjs_src = mjs_test.replace("__DIR_URI__", dir_uri).replace("__EMAP_JSON__", emap_lit)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "AC05_SEED_PRNG_WEIGHTS_AND_N3_COOLDOWN_OK" in r.stdout, f"{r.stdout}\n{r.stderr}"
    print(r.stdout.strip())
PY
```

- [x] AC06 · 已通过（`2026-12-12`，Layer 2 裸 `jsc -m` 多段 Body-Hold 锁身换脸、高燃/离散跨情绪释放与播毕归位实测通过）。
  - **映射规则**：`R07`
  - **验证方式**：Layer 2 在裸 macOS `jsc -m` 下驱动 `ChoreographyDirector`（结合 `DialogueController` 轮末收束），验证两组多段序列编排及高燃/离散网格跨情绪释放规则：（A）3 段连续温和陪伴轮（`happy/low/gentle` → `happy/low/default` → `happy/mid/gentle` 同家族无高燃拐点）；（B）5 段戏剧递进轮（段 0 `surprised/mid` → 段 1 `angry/mid` 跨情绪拐点 → 段 2 `angry/low` 同情绪轻度延续锁身 → 段 3 `excited/high+chant` 爆发拐点 → 段 4 `shy/low+bluff` 爆裂后收尾释放咏唱大姿态）及整轮播毕平滑归位 `neutral`（`00_Wait_01` + 清空面叠），同时强断言从 `00_Anger_02`（`sulk`）切往普通温和情绪时强制释放全身动作不残留离散眼眶。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-02`–`T3-04` 导演引擎与控制器收束实现。
  - **预期输出**：打印 `AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK`（组 A 段 1~2 均为 `bodyHeld === true` 且全身动作不重启；组 B 段 2 同情绪轻度延续为 `bodyHeld === true`，而段 0、段 1、段 3 及退出高燃咏唱的段 4 均为 `bodyHeld === false` 精准换姿且段 4 红眼归零，`00_Anger_02` 退出强制 `bodyHeld === false`，轮末平滑归位 `00_Wait_01` 且面叠清空），退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 2，Round 3 前端独立审计实跑退出码 `0`）：输出 `AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK`（3 段温和陪伴轮段 1–2 `bodyHeld === true` 保持同动作不重启；5 段戏剧弧段 2 同系轻度续接 `bodyHeld === true`、段 0/1/3 及爆裂后收尾段 4 精准换姿且段 4 红眼归零；`setSeed(7)` `sulk` 命中 `00_Anger_02` 并在切往温和情绪时强制 `bodyHeld === false` 释放离散眼眶；整轮播毕平滑回落 `neutral` / `00_Wait_01` 且清空面叠）。
  - **证据路径**：`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
ctrl_uri = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
emap_lit = (root / "Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';
import { DialogueController } from '__CTRL_URI__';

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(108);

// (A) 3-segment gentle companionship turn: seg 0 establishes pose, seg 1..2 hold body
const gentleTurn = director.planTurn([
  { ja: 'お疲れ様です。', zh: '辛苦啦。', emotion: 'happy', lang: 'ja', intensity: 'low', flavor: 'gentle' },
  { ja: '隣にいますよ。', zh: '我在你身边哦。', emotion: 'happy', lang: 'ja', intensity: 'low', flavor: 'default' },
  { ja: 'ゆっくり話しましょう。', zh: '慢慢聊会儿天吧。', emotion: 'happy', lang: 'ja', intensity: 'mid', flavor: 'gentle' },
]);
if (gentleTurn.length !== 3) throw new Error('Expected 3 plans in gentleTurn');
if (gentleTurn[0].bodyHeld !== false) throw new Error('Seg 0 must establish posture (bodyHeld=false)');
if (gentleTurn[1].bodyHeld !== true || gentleTurn[2].bodyHeld !== true) {
  throw new Error('Expected seg 1 & seg 2 bodyHeld=true: ' + JSON.stringify(gentleTurn));
}
if (gentleTurn[1].motion !== gentleTurn[0].motion || gentleTurn[2].motion !== gentleTurn[0].motion) {
  throw new Error('bodyHeld segments must keep identical body motion without restart: ' + JSON.stringify(gentleTurn));
}

// (B) 5-segment dramatic progression turn + end-of-turn return to neutral
const dramaticSegs = [
  { ja: 'えっ、火薬と比べましたか！？', zh: '诶，拿火药相比！？', emotion: 'surprised', lang: 'ja', intensity: 'mid', flavor: 'default' },
  { ja: 'あんな紛い物は邪道です！', zh: '那种赝品是旁门左道！', emotion: 'angry', lang: 'ja', intensity: 'mid', flavor: 'default' },
  { ja: 'まったく、聞き捨てなりません……。', zh: '真是的，不能当没听见……', emotion: 'angry', lang: 'ja', intensity: 'low', flavor: 'default' },
  { ja: '我が究極の爆裂魔法を見るがいい！', zh: '见证吾之究极爆裂魔法吧！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
  { ja: '帰りのおんぶはお願いしますよ。', zh: '回程背我拜托你啦。', emotion: 'shy', lang: 'ja', intensity: 'low', flavor: 'bluff' },
];
const arcPlans = director.planTurn(dramaticSegs);
if (arcPlans[0].bodyHeld !== false || arcPlans[1].bodyHeld !== false) {
  throw new Error('Seg 0 & cross-emotion mid Seg 1 must switch body motion: ' + JSON.stringify(arcPlans));
}
if (arcPlans[2].bodyHeld !== true || arcPlans[2].motion !== arcPlans[1].motion) {
  throw new Error('Seg 2 angry/low continuation must hold Seg 1 anger body motion: ' + JSON.stringify(arcPlans));
}
if (arcPlans[3].bodyHeld !== false || arcPlans[3].eyeGlowWeight !== 1.0) {
  throw new Error('Seg 3 excited/high+chant climax must switch body motion and light full red-eye: ' + JSON.stringify(arcPlans[3]));
}
if (arcPlans[4].bodyHeld !== false || arcPlans[4].eyeGlowWeight !== 0) {
  throw new Error('Seg 4 shy/low+bluff after excited/high+chant climax must release chant posture (bodyHeld=false) with 0 red-eye: ' + JSON.stringify(arcPlans[4]));
}

// Leaving 00_Anger_02 (sulk) for another emotion must deterministically hit 00_Anger_02 and release discrete mesh (bodyHeld=false)
director.resetTurnState({ keepCooldown: false });
director.setSeed(7);
const sulkExit = director.planTurn([
  { ja: 'むぅ……ひどいです！', zh: '唔……太坏了！', emotion: 'angry', lang: 'ja', intensity: 'mid', flavor: 'sulk' },
  { ja: 'でも許してあげます。', zh: '不过还是原谅你吧。', emotion: 'happy', lang: 'ja', intensity: 'low', flavor: 'gentle' },
]);
if (sulkExit[0].motion !== '00_Anger_02' || sulkExit[1].bodyHeld !== false) {
  throw new Error('Exiting 00_Anger_02 to happy must hit 00_Anger_02 on seg 0 and force bodyHeld=false on seg 1: ' + JSON.stringify(sulkExit));
}

// Verify end-of-turn neutral settle via DialogueController
const stageCalls = [];
const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan() { return Promise.resolve(true); },
  applyDirectorPlan(plan) {
    stageCalls.push({ kind: 'director', emotion: plan.emotion, motion: plan.motion, expression: plan.expression, eyeGlowWeight: plan.eyeGlowWeight });
    return Promise.resolve(plan);
  },
  applyEmotion(emo) {
    stageCalls.push({ kind: 'emotion', emotion: emo, motion: '00_Wait_01', expression: null, eyeGlowWeight: 0 });
    return Promise.resolve({ emotion: emo });
  },
};
const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() {},
  speakStream(_p, opts = {}) { if (opts.onAudioStart) opts.onAudioStart(); return Promise.resolve({ ok: true }); },
  synthesizeWav() { return Promise.resolve({ audioBuffer: { duration: 0.02 } }); },
  waitForPlaybackEnd() { return Promise.resolve(); },
  playDecodedBuffer(_b, opts = {}) { if (opts.onAudioStart) opts.onAudioStart(); return Promise.resolve({ aborted: false }); },
};
const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: dramaticSegs }),
  }),
});
await ctrl.sendMessage('五段戏剧递进与播毕归位测试');
const finalSettle = stageCalls[stageCalls.length - 1];
if (!finalSettle || finalSettle.emotion !== 'neutral' || finalSettle.motion !== '00_Wait_01' || (finalSettle.eyeGlowWeight || 0) !== 0) {
  throw new Error('End-of-turn did not settle cleanly to neutral 00_Wait_01: ' + JSON.stringify(stageCalls));
}

print('AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK');
"""
mjs_src = (
    mjs_test.replace("__DIR_URI__", dir_uri)
    .replace("__CTRL_URI__", ctrl_uri)
    .replace("__EMAP_JSON__", emap_lit)
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "AC06_MULTI_SEGMENT_BODY_HOLD_AND_SETTLE_OK" in r.stdout, f"{r.stdout}\n{r.stderr}"
    print(r.stdout.strip())
PY
```

- [x] AC07 · 已通过（`2026-12-12`，Layer 2 裸 `jsc -m` 288 组合红眼矩阵、`PARAM_LIGHT <= 30.0` 夹逼与 `00_Anger_02`/`00_Cry_01` 离散保护实测通过）。
  - **映射规则**：`R08`
  - **验证方式**：Layer 2 在裸 macOS `jsc -m` 下联合 `ChoreographyDirector` 与无参 headless `new MeguminLive2DStage()` 参数混音管线（`_updateAndApplyOverlays` + `applyPrePhysics`/`applyPostPhysics` + `_clampParamLightSafety` + `setRehearsalSpeechState` + `_applyLipSync`）核验三项底层安全守卫：（A）穷举全部 `8` 情绪 × `12` `flavor` × `3` `intensity`（`288` 组组合）双向校验红眼必灭与必亮区间（`excited` `high: 1.0`、`mid: 0.92..1.0`、`low: 0.45..0.60`；`angry+fierce: 0.85..1.0`；`proud+chant: 0.45..0.60`）、`angry` 全 12 风味零笑脸、单轮 `maxRedEyePerTurn == 2` 封顶及舞台层二次硬守卫；（B）在测试描述符 `PARAM_LIGHT.max = 60.0` 下叠加 `00_Skill_01`（`30.0`）+ `20_Expression_Eye_01`（`22.129`）+ `M-4_crimson_twinkle`（`+7.5`）精确夹逼至 `30.0`，并验证 `eyeGlowWeight == 0` 时压零 `00_Skill_01` 底座残余 `15.0` 红光；（C）`00_Anger_02`（`PARAM_EYE_02: 1.0, PARAM_MOUTH_02: 0.934, PARAM_TEAR_01: 1.0`）与 `00_Cry_01`（`PARAM_TEAR_01: 1.0, PARAM_TEAR_LEAP_01: 1.0`）叠加 `Anger_01`/`Sad_01`/`Shame_01` 时静默态与 `wLipSync` 发声态（`blendWeight = 0.85`）的眼口网格防穿模与口型接管恢复。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-02` 与 `T3-03` 导演及舞台混音守卫实现。
  - **预期输出**：打印 `AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK`（`288/288` 红眼正负向矩阵零违例且 `angry` 全风味零笑脸、`PARAM_LIGHT` 峰值精确夹逼为 `30.0` 且 `eyeGlowWeight == 0` 压零底座残光为 `0.0`、`00_Anger_02` 全程保持 `PARAM_EYE_02 == 1.0, PARAM_EYE_01 == 0.0, PARAM_TEAR_01 == 1.0`，静默保住 `PARAM_MOUTH_02 == 0.934`，发声期 `wLipSync` 驱动 `PARAM_MOUTH_01 == 1.0, PARAM_MOUTH_OPEN_Y > 0.5` 且播毕恢复），退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 2，Round 3 前端独立审计实跑退出码 `0`）：输出 `AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK`（穷举 `8×12×3 = 288` 组合红眼正负向零违例、`angry` 全 12 风味零笑脸、单轮红眼封顶精确 `=== 2` 及舞台层二次硬守卫通过；`00_Skill_01 (30.0) + Eye_01 (22.129) + M-4_crimson_twinkle (+7.5)` 双点夹逼为精确 `30.0`，`eyeGlowWeight === 0` 压零残光 `15.0 -> 0.0`，且手动关闭红瞳同步清零活跃 `M-4_crimson_twinkle`；`00_Anger_02` 静默保住离散眼/口/泪光，发声期 `wLipSync` 正常接管 `PARAM_MOUTH_01 === 1.0, PARAM_MOUTH_OPEN_Y > 0.5` 并在播毕恢复；`00_Cry_01` 泪光保护通过）；**同日 Task A #3/#4 回炉加固复验（前后端独立审计均 `0/0/0` + `test_25` OK）**：`_applyPoseTransition` 在 `scurve` 与 `spring` 双分支（`1ms` 采样、`holdMs=0/150`）退出 `00_Anger_02` `0` 帧眼/口网格重叠或离散小数；`stepOverlaysAndLightGate` 互斥归零边界（`0.49/0.50` 清零、`0.51` 掩码）通过；`emotion_map.json` `bluff`/`flustered`/`smug` `allowedEmotions` 精准排除 `"angry"`，裸 `jsc -m` 穷举 `8×3×12×40` 确认 `0` 次 `angry` 笑脸误抽且 `19×9` 全可达保持 `100%`。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import server

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
stage_uri = str((root / "Megumin_Live2D_Studio/js/live2d-stage.js").resolve())
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
meta_lit = json.dumps(server.build_model_metadata(), ensure_ascii=False)
emap_lit = (root / "Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

# Build self-contained mjs harness using absolute file paths for all Studio ESM imports
mch_uri = str((root / "Megumin_Live2D_Studio/js/motion-choreography.js").resolve())

mjs_probe = r"""
import { MeguminLive2DStage } from '__STAGE_URI__';
import { ChoreographyDirector } from '__DIR_URI__';
import { classifyParameterRole } from '__MCH_URI__';

const modelMeta = __META_JSON__;
const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(20261211);

// (A) Exhaustive 8 x 12 x 3 = 288 red-eye & anti-smile-clash matrix + <=2 per-turn cap
const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const flavors = ['default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle', 'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant'];
const intensities = ['low', 'mid', 'high'];
const blockedEmos = new Set(['neutral', 'happy', 'sad', 'shy', 'surprised']);

for (const emotion of emotions) {
  for (const flavor of flavors) {
    for (const intensity of intensities) {
      director.resetTurnState({ keepCooldown: true });
      const [plan] = director.planTurn([{ emotion, intensity, flavor }]);
      const wEye = Number(plan.eyeGlowWeight || 0);
      if (blockedEmos.has(emotion)) {
        if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Illegal red-eye on everyday emotion: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'proud') {
        if (flavor === 'chant') {
          if (!plan.eyeGlow || !(wEye >= 0.45 && wEye <= 0.60)) {
            throw new Error('proud+chant must light crimson glint in [0.45, 0.60]: ' + JSON.stringify(plan));
          }
        } else if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Ordinary proud must have 0 red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'angry') {
        if (plan.expression === '20_Expression_Smile_01' || plan.expression === '20_Expression_Puzzle_02') {
          throw new Error('Angry emotion paired with smile expression: ' + JSON.stringify(plan));
        }
        if (flavor === 'fierce') {
          if (!plan.eyeGlow || !(wEye >= 0.85 && wEye <= 1.0)) {
            throw new Error('angry+fierce must light deterrence red-eye in [0.85, 1.0]: ' + JSON.stringify(plan));
          }
        } else if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Non-fierce angry must have 0 red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'excited') {
        if (intensity === 'low') {
          if (!plan.eyeGlow || !(wEye >= 0.45 && wEye <= 0.60)) {
            throw new Error('excited+low must light crimson glint in [0.45, 0.60]: ' + JSON.stringify(plan));
          }
        } else if (intensity === 'mid') {
          if (!plan.eyeGlow || !(wEye >= 0.92 && wEye <= 1.0)) {
            throw new Error('excited+mid must light red-eye in [0.92, 1.0]: ' + JSON.stringify(plan));
          }
        } else if (!plan.eyeGlow || Math.abs(wEye - 1.0) > 1e-6) {
          throw new Error('excited+high must light full red-eye 1.0: ' + JSON.stringify(plan));
        }
      }
    }
  }
}

director.resetTurnState({ keepCooldown: false });
const fiveExcited = director.planTurn([
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'excited', intensity: 'high', flavor: 'default' },
  { emotion: 'excited', intensity: 'mid', flavor: 'chant' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'excited', intensity: 'mid', flavor: 'default' },
]);
const redTurnCount = fiveExcited.filter((p) => p.eyeGlowWeight > 0).length;
if (redTurnCount !== 2) {
  throw new Error('Expected exact 2 red-eye segments under maxRedEyePerTurn=2 cap, got: ' + redTurnCount);
}

// Configure zero-arg headless MeguminLive2DStage parameter space (PARAM_LIGHT descriptor max=60.0 to verify hard <=30.0 safety clamp)
const stage = new MeguminLive2DStage();
stage.modelMeta = modelMeta;
stage.setEmotionMap(emotionMap);

const allParamIds = new Set([
  'PARAM_LIGHT',
  'PARAM_EYE_01', 'PARAM_EYE_02', 'PARAM_EYE_05',
  'PARAM_EYE_WHITE_00', 'PARAM_EYE_WHITE_01',
  'PARAM_EYE_L_SMILE', 'PARAM_EYE_R_SMILE', 'PARAM_EYE_FORM', 'PARAM_EYE_SCALE',
  'PARAM_MOUTH_01', 'PARAM_MOUTH_02',
  'PARAM_MOUTH_OPEN_Y', 'PARAM_MOUTH_FORM_01', 'PARAM_MOUTH_SCALE', 'PARAM_MOUTH_SCALE_Y', 'PARAM_MOUTH_POS_Y',
  'PARAM_TEAR_01', 'PARAM_TEAR_LEAP_01', 'PARAM_TEAR_02', 'PARAM_TEAR_03',
  'PARAM_SWEAT', 'PARAM_SWEAT_MOVE', 'PARAM_BROW_01',
]);
for (const exp of modelMeta.expressions) {
  for (const pid of Object.keys(exp.overlayParams || {})) allParamIds.add(pid);
}

const coreValues = new Map();
for (const pid of allParamIds) {
  coreValues.set(pid, 0.0);
  const pDesc = {
    id: pid,
    index: pid,
    min: pid === 'PARAM_LIGHT' ? 0.0 : -30.0,
    max: pid === 'PARAM_LIGHT' ? 60.0 : 30.0,
    def: 0.0,
    role: classifyParameterRole(pid),
  };
  stage.paramMap.set(pid, pDesc);
  if (pid.startsWith('PARAM_MOUTH')) {
    stage.mouthParams[pid] = pDesc;
  }
}
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};

// Stage secondary guard: adversarial angry + Smile_01 + eyeGlow must replace Smile_01 with non-smile
stage._currentEmotion = 'angry';
stage.playingMotion = { name: '00_Anger_03' };
stage.setExpressionOverlay('20_Expression_Smile_01', {
  emotion: 'angry',
  flavor: 'fierce',
  exprWeight: 1.0,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
if (stage.activeOverlays.has('20_Expression_Smile_01')) {
  throw new Error('Stage secondary guard failed to block Smile_01 during angry red-eye');
}

// (B) 00_Skill_01 (PARAM_LIGHT: 30.0) + Eye_01 (22.129) + M-4_crimson_twinkle (+7.5) -> exact 30.0 clamp; eyeGlowWeight=0 -> 0.0
stage._currentEmotion = 'excited';
stage.playingMotion = { name: '00_Skill_01' };
coreValues.set('PARAM_LIGHT', 30.0);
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
if (typeof stage._clampParamLightSafety !== 'function') {
  throw new Error('Missing stage._clampParamLightSafety(cm) post-physics safety clamp');
}
stage._clampParamLightSafety(fakeCore);
const skillLight = coreValues.get('PARAM_LIGHT');
if (Math.abs(skillLight - 30.0) > 1e-4) {
  throw new Error('Expected 00_Skill_01(30.0) + Eye_01(22.129) + M-4(+7.5) clamped at exact 30.0, got ' + skillLight);
}

// When eyeGlowWeight == 0, residual base PARAM_LIGHT (e.g. 00_Skill_01 end-frame 15.0) must be suppressed to 0.0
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
  throw new Error('Residual base PARAM_LIGHT=15.0 leaked when eyeGlowWeight=0: ' + coreValues.get('PARAM_LIGHT'));
}

// (C) 00_Anger_02 discrete mesh & tear protection + wLipSync coexistence + 00_Cry_01 tear protection
const primeAnger02RawFrame = () => {
  coreValues.set('PARAM_EYE_01', 0.0);
  coreValues.set('PARAM_EYE_02', 1.0);
  coreValues.set('PARAM_EYE_05', 0.0);
  coreValues.set('PARAM_MOUTH_01', 0.0);
  coreValues.set('PARAM_MOUTH_02', 0.934);
  coreValues.set('PARAM_MOUTH_OPEN_Y', 0.0);
  coreValues.set('PARAM_TEAR_01', 1.0);
};

stage._currentEmotion = 'angry';
stage.playingMotion = { name: '00_Anger_02' };
for (const testOverlay of ['20_Expression_Anger_01', '20_Expression_Sad_01', '20_Expression_Shame_01']) {
  // 1. Silent frame
  primeAnger02RawFrame();
  stage.setRehearsalSpeechState({ speaking: false, mouthOverride: null });
  stage.setExpressionOverlay(testOverlay, {
    emotion: 'angry',
    flavor: 'sulk',
    exprWeight: 0.95,
    eyeGlow: false,
    eyeGlowWeight: 0.0,
    immediate: true,
  });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1000);

  if (
    coreValues.get('PARAM_EYE_02') !== 1.0 ||
    coreValues.get('PARAM_EYE_01') !== 0.0 ||
    coreValues.get('PARAM_TEAR_01') !== 1.0 ||
    Math.abs(coreValues.get('PARAM_MOUTH_02') - 0.934) > 1e-4 ||
    coreValues.get('PARAM_MOUTH_01') !== 0.0
  ) {
    throw new Error('Silent 00_Anger_02 clobbered under ' + testOverlay + ': ' + JSON.stringify(Array.from(coreValues.entries())));
  }

  // 2. Active wLipSync speaking frame (blendWeight = 0.85)
  primeAnger02RawFrame();
  stage.setRehearsalSpeechState({
    speaking: true,
    mouthOverride: {
      blendWeight: 0.85,
      volume: 0.75,
      params: {
        PARAM_MOUTH_OPEN_Y: 0.80,
        PARAM_MOUTH_FORM_01: 0.20,
        PARAM_MOUTH_SCALE: 0.0,
        PARAM_MOUTH_SCALE_Y: 0.0,
        PARAM_MOUTH_POS_Y: 0.0,
      },
    },
  });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1016);

  if (
    coreValues.get('PARAM_EYE_02') !== 1.0 ||
    coreValues.get('PARAM_EYE_01') !== 0.0 ||
    coreValues.get('PARAM_TEAR_01') !== 1.0
  ) {
    throw new Error('Speaking 00_Anger_02 eye/tear clobbered under ' + testOverlay);
  }
  if (
    coreValues.get('PARAM_MOUTH_01') !== 1.0 ||
    coreValues.get('PARAM_MOUTH_02') !== 0.0 ||
    !(coreValues.get('PARAM_MOUTH_OPEN_Y') > 0.5)
  ) {
    throw new Error('wLipSync failed to take mouth authority on 00_Anger_02: ' + JSON.stringify(Array.from(coreValues.entries())));
  }

  // 3. Post-speech return to silence restores PARAM_MOUTH_02 = 0.934
  primeAnger02RawFrame();
  stage.setRehearsalSpeechState({ speaking: false, mouthOverride: null });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1032);
  if (Math.abs(coreValues.get('PARAM_MOUTH_02') - 0.934) > 1e-4 || coreValues.get('PARAM_MOUTH_01') !== 0.0) {
    throw new Error('Post-speech 00_Anger_02 did not restore pout mesh PARAM_MOUTH_02');
  }
}

// 00_Cry_01 tear preservation under Sad_01 overlay
stage._currentEmotion = 'sad';
stage.playingMotion = { name: '00_Cry_01' };
coreValues.set('PARAM_EYE_01', 1.0);
coreValues.set('PARAM_EYE_02', 0.0);
coreValues.set('PARAM_TEAR_01', 1.0);
coreValues.set('PARAM_TEAR_LEAP_01', 1.0);
stage.setExpressionOverlay('20_Expression_Sad_01', {
  emotion: 'sad',
  exprWeight: 1.0,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (coreValues.get('PARAM_TEAR_01') < 1.0 || coreValues.get('PARAM_TEAR_LEAP_01') < 1.0) {
  throw new Error('00_Cry_01 tears wiped by Sad_01 overlay');
}

print('AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK');
"""
mjs_src = (
    mjs_probe.replace("__STAGE_URI__", stage_uri)
    .replace("__DIR_URI__", dir_uri)
    .replace("__MCH_URI__", mch_uri)
    .replace("__META_JSON__", meta_lit)
    .replace("__EMAP_JSON__", emap_lit)
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "AC07_REDEYE_GATE_PARAMLIGHT_CLAMP_AND_DISCRETE_LIPSYNC_OK" in r.stdout, (
        f"{r.stdout}\n{r.stderr}"
    )
    print(r.stdout.strip())
PY
```

- [x] AC08 · 已通过（`2026-12-12`，Layer 2 裸 `jsc -m` `DialogueController` 首帧音频同步、播音中途切档、`#chkExprOnly` 与打断复位实测通过）。
  - **映射规则**：`R09`
  - **验证方式**：Layer 2 在裸 macOS `jsc -m` 下注入带 `supportsAudioStartSync: true` 的 `audioBus` 与 `stage` 桩驱动 `DialogueController`：（A）执行含 `intensity`/`flavor` 的 3 段双语回复，精确核验每段 `preloadDirectorPlan` 均先于起播执行、`applyDirectorPlan` 严格锁死在 `onAudioStart` 首帧触发（未起播前绝不提前切动作），并在段 0 播音中途调用 `setVoiceLangMode('zh')` 验证重预取与导演计划无抖动共存；（B）开启 `setExprOnlyMode(true)`（`#chkExprOnly`）重放含 `sulk` 与 `chant` 的多段高强度回复，核验全身锁死 `00_Wait_01`（`bodyHeld === true`）而面部表情、`exprWeight` 与 `eyeGlowWeight` 完整保留；（C）播音中途调用 `interrupt()` 验证 `turnId` 递增、流式/预取中止、导演轮次复位与舞台 `{ immediate: true }` 瞬时归位 `neutral`。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-02`–`T3-04` 导演引擎与 `DialogueController` 帧同步集成。
  - **预期输出**：打印 `AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 2，Round 3 前端独立审计实跑退出码 `0`）：输出 `AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK`（每段严格满足 `preloadDirectorPlan -> onAudioStart -> applyDirectorPlan` 首帧锁定；播音中途 `setVoiceLangMode('zh')` 重预取中文 WAV 且导演计划无抖动；`setExprOnlyMode(true)` 锁死 `00_Wait_01` 并保留表情、`exprWeight` 与 `eyeGlowWeight`，关闭后 `bodyHeld` 段正确恢复目标全身动作；播音中途 `interrupt()` 递增 `turnId`、中止流式请求、复位导演状态并 `{ immediate: true }` 归位 `neutral`）；**同日 Task A #1 & Task B 回炉加固复验（前端/音频总线与后端独立审计全票 `0/0/0` + `test_23`/`test_26` + `test_tts_low_latency.py` 7/7 OK）**：新增 `_rawActiveDirectorPlan` 无损投影实现说话中与预演台第 2 段红瞳实时 ON/OFF 切姿、字幕徽章同步与零 PRNG 重抽；`tts-audio-bus.js` 实测验证 `t=0` 并发拉流、`0.012` 调度偏移、`65ms` 冻结时钟看门狗单次 `onAudioStart` 热切 HTML5（跳过冻结 `silentTap` 保持纯 JS 波形口型）、双 `<audio>` 微 WAV 乒乓无缝接力（`preloadWindowOpen` 防拆跳、抢占 `_streamTurnToken` 隔离、无损 `fullWavBlob` 归档与 `waitForPlaybackEnd` 守到末跳）、流式 `synthesizeWav`（`>= 0.5`、`404`/`405` 回退）及 `server.py` `TCP_NODELAY`/`SO_LINGER(1, 0)` 客户端断流 `< 0.25s` 释放上游单锁。
  - **证据路径**：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`Megumin_Live2D_Studio/tests/test_tts_low_latency.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_uri = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_lit = (root / "Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

mjs_test = r"""
import { DialogueController } from '__CTRL_URI__';
import { ChoreographyDirector } from '__DIR_URI__';

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(2026);

const events = [];
let seg0MidHook = null;
let hangStreamUntilAbort = false;
let resolveStreamStarted = null;

const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan, opts = {}) {
    events.push({ ev: 'preload', motion: plan.motion, emotion: plan.emotion, exprOnly: Boolean(opts.exprOnly) });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan, opts = {}) {
    events.push({
      ev: 'apply',
      emotion: plan.emotion,
      motion: plan.motion,
      expression: plan.expression,
      exprWeight: plan.exprWeight,
      eyeGlowWeight: plan.eyeGlowWeight,
      bodyHeld: Boolean(plan.bodyHeld),
      immediate: Boolean(opts.immediate),
    });
    return Promise.resolve({ motion: plan.motion });
  },
  applyEmotion(emo, opts = {}) {
    events.push({
      ev: 'apply',
      emotion: emo,
      motion: '00_Wait_01',
      expression: null,
      exprWeight: 0,
      eyeGlowWeight: 0,
      bodyHeld: false,
      immediate: Boolean(opts.immediate),
    });
    return Promise.resolve({ emotion: emo });
  },
};

const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() { events.push({ ev: 'busStop' }); },
  async speakStream(payload, opts = {}) {
    events.push({ ev: 'streamStartReq', lang: payload.lang, text: payload.text });
    if (hangStreamUntilAbort) {
      if (opts.signal?.aborted) {
        const err = new Error('Aborted');
        err.name = 'AbortError';
        throw err;
      }
      events.push({ ev: 'onAudioStartSeg0Hang' });
      if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
      if (typeof resolveStreamStarted === 'function') {
        const notify = resolveStreamStarted;
        resolveStreamStarted = null;
        notify();
      }
      return await new Promise((_resolve, reject) => {
        if (opts.signal) {
          if (opts.signal.aborted) {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
            return;
          }
          opts.signal.addEventListener('abort', () => {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
          }, { once: true });
        }
      });
    }
    // Verify applyDirectorPlan has NOT fired before onAudioStart
    const prematureApplies = events.filter((e) => e.ev === 'apply');
    if (prematureApplies.length > 0) {
      throw new Error('applyDirectorPlan fired BEFORE onAudioStart: ' + JSON.stringify(events));
    }
    events.push({ ev: 'onAudioStartSeg0' });
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { ok: true };
  },
  async synthesizeWav(payload) {
    events.push({ ev: 'prefetchWav', lang: payload.lang, text: payload.text });
    return { audioBuffer: { duration: 0.05, tagLang: payload.lang, tagText: payload.text } };
  },
  async waitForPlaybackEnd() {
    if (typeof seg0MidHook === 'function') {
      const fn = seg0MidHook;
      seg0MidHook = null;
      await fn();
    }
  },
  async playDecodedBuffer(buf, opts = {}) {
    events.push({ ev: 'onAudioStartBuf', lang: buf.tagLang, text: buf.tagText });
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { aborted: false };
  },
};

let nextReplySegments = [
  { ja: '一段目の日本語です。', zh: '第一段虚张声势。', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' },
  { ja: '二段目の日本語です。', zh: '第二段温和苦笑。', emotion: 'proud', lang: 'ja', intensity: 'low', flavor: 'wry' },
  { ja: '三段目の詠唱です！', zh: '第三段爆裂咏唱！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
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
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: nextReplySegments }),
  }),
});
const legacy8Map = Object.fromEntries(
  ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'].map((k) => [k, emotionMap[k]]),
);
ctrl.setConfig({ emotions: legacy8Map, director_config: emotionMap });

// (A) Audio-start frame-locked preload/apply + mid-turn bilingual switch ('auto' -> 'zh')
seg0MidHook = async () => {
  await Promise.resolve();
  ctrl.setVoiceLangMode('zh');
  await Promise.resolve();
};
const rA = await ctrl.sendMessage('测试帧同步与中途切中文');
if (!rA.ok) throw new Error('Turn A failed: ' + JSON.stringify(rA));

const idxPre0 = events.findIndex((e) => e.ev === 'preload');
const idxAud0 = events.findIndex((e) => e.ev === 'onAudioStartSeg0');
const idxApp0 = events.findIndex((e) => e.ev === 'apply');
if (!(idxPre0 >= 0 && idxPre0 < idxAud0 && idxAud0 < idxApp0)) {
  throw new Error('Seg 0 preload -> onAudioStart -> apply order violated: ' + JSON.stringify(events));
}
const bufPlays = events.filter((e) => e.ev === 'onAudioStartBuf');
if (bufPlays.length !== 2 || !bufPlays.every((b) => b.lang === 'zh')) {
  throw new Error('Mid-turn setVoiceLangMode(zh) did not re-prefetch zh WAVs cleanly: ' + JSON.stringify(bufPlays));
}
const segAppliesA = events.filter((e) => e.ev === 'apply' && e.emotion !== 'neutral');
if (segAppliesA.length !== 3 || segAppliesA[1].bodyHeld !== true || segAppliesA[2].eyeGlowWeight !== 1.0) {
  throw new Error('Unexpected segment apply plans in Turn A: ' + JSON.stringify(segAppliesA));
}

// (B) #chkExprOnly (exprOnlyMode = true) locks motion to 00_Wait_01 while keeping expressions & weights
ctrl.setVoiceLangMode('auto');
ctrl.setExprOnlyMode(true);
events.length = 0;
nextReplySegments = [
  { ja: 'むぅ……ひどいです！', zh: '唔……太过分了！', emotion: 'angry', lang: 'ja', intensity: 'mid', flavor: 'sulk' },
  { ja: '我が爆裂魔法を見るがいい！', zh: '看吾之爆裂魔法吧！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
];
const rB = await ctrl.sendMessage('测试仅切表情兜底');
if (!rB.ok) throw new Error('Turn B failed');
const segAppliesB = events.filter((e) => e.ev === 'apply' && e.emotion !== 'neutral');
if (
  segAppliesB.length !== 2 ||
  !segAppliesB.every((p) => p.motion === '00_Wait_01' && p.bodyHeld === true) ||
  !segAppliesB[0].expression ||
  !(segAppliesB[0].exprWeight > 0) ||
  segAppliesB[1].eyeGlowWeight !== 1.0
) {
  throw new Error('exprOnlyMode failed to lock 00_Wait_01 or lost expression/eyeGlow weights: ' + JSON.stringify(segAppliesB));
}

// (C) Mid-speech interrupt() after active speakStream start bumps turnId, aborts stream, resets director & settles neutral
ctrl.setExprOnlyMode(false);
events.length = 0;
hangStreamUntilAbort = true;
const streamStarted = new Promise((resolve) => {
  resolveStreamStarted = resolve;
});
const prevTurnId = ctrl.getState().turnId;
const pHang = ctrl.sendMessage('测试播音中途打断');
await streamStarted;
if (!events.some((e) => e.ev === 'onAudioStartSeg0Hang')) {
  throw new Error('Stream did not reach active onAudioStart before interrupt(): ' + JSON.stringify(events));
}
ctrl.interrupt();
const rHang = await pHang;
hangStreamUntilAbort = false;

if (rHang?.ok !== false || !(ctrl.getState().turnId > prevTurnId) || ctrl.getState().state !== 'idle') {
  throw new Error('interrupt() did not abort active turn, bump turnId, and reset state to idle');
}
const immNeutral = events.find((e) => e.ev === 'apply' && e.emotion === 'neutral' && e.immediate === true);
if (!immNeutral) {
  throw new Error('interrupt() did not trigger immediate neutral reset on stage: ' + JSON.stringify(events));
}
const dirStateAfterInt = typeof ctrl.getDirectorState === 'function' ? ctrl.getDirectorState() : director.getState();
if (dirStateAfterInt?.activeBodyMotion && dirStateAfterInt.activeBodyMotion !== '00_Wait_01') {
  throw new Error('interrupt() did not reset director turn activeBodyMotion: ' + JSON.stringify(dirStateAfterInt));
}

print('AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK');
"""
mjs_src = (
    mjs_test.replace("__CTRL_URI__", ctrl_uri)
    .replace("__DIR_URI__", dir_uri)
    .replace("__EMAP_JSON__", emap_lit)
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert r.returncode == 0 and "AC08_CONTROLLER_AUDIO_SYNC_BILINGUAL_EXPRONLY_INTERRUPT_OK" in r.stdout, (
        f"{r.stdout}\n{r.stderr}"
    )
    print(r.stdout.strip())
PY
```

- [x] AC09 · 已通过（`2026-12-12`，Layer 2 静态安全/37 钩子扫描 + Layer 3 宿主机 Chrome `1440×900` 遥测/预演台/XSS/零重叠/直配回归实测通过）。
  - **映射规则**：`R10, R11`
  - **验证方式**：Layer 2 静态危险 HTML 注入 API（`innerHTML`/`outerHTML`/`insertAdjacentHTML`/`createContextualFragment`）零命中扫描、DOM ID 完整性与 `window.__MEGUMIN_STUDIO__` 全部 `37` 个方法（`23` 个 Task 1+2 核心钩子 + `11` 个现网音频/实验室钩子 + `3` 个 Task 3 导演钩子 = `26` 个 Task 1–3 核心钩子）静态核查 + Layer 3 宿主机 Chrome `1440×900` 浏览器端交互验收（校验 `#overlayPill` 与 `#subtitleEmotionBadge` 实时解耦遥测、`#labModePanel` 一键免 TTS 试演 `bluff`/`wry`/`fierce`/`sulk`/`chant`、`#chkExprOnly` 联动、`<img src=x onerror="window.__xss=1">` 载荷 XSS 免疫、`1440×900` 舞台零像素重叠及 `🎙️ 直接配音模式` 零回归）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-04` 前端 UI 与钩子改造；浏览器段按 [runbook.md](runbook.md) 启动 `:8790` 服务并在宿主机 Chrome `1440×900` 视口执行。
  - **预期输出**：静态扫描打印 `AC09_STATIC_ZERO_XSS_SINK_AND_37_HOOKS_OK core_hooks=26 total_hooks=37`（退出码 `0`）；Chrome `1440×900` 脚本返回 `{"ok": true, "coreHooksVerified": 26, "totalExposedHooks": 37, "xssTriggered": false, "overlapArea": 0}` 且浏览器控制台/网络 `0` 错误。
  - **实测日期与结果**：`2026-12-12` 分层实测全通过（退出码 `0`）：**Layer 2 静态核验**（Round 3 及回炉加固前端独立审计）：输出 `AC09_STATIC_ZERO_XSS_SINK_AND_37_HOOKS_OK core_hooks=26 total_hooks=37`（`index.html` 与全部 7 个 `js/*.js` 含注释零危险 HTML 注入词、`7/7` 裸 `jsc -m` 全通过、`170` DOM ID 零缺失零重复、`style.css` 花括号配平、`37` 方法全覆盖、`test_26` 验证 `megumin_audio_driver_v2` / `'auto'` / `#btnAudioDriver` / `#streamInterval 0.32` 默认值）；**Layer 3 真实 Chrome `1440×900` CDP 实测**（首次验收 `task-227.log` + 回炉加固真机 E2E 复验）：首次返回 `{"ok": true, "coreHooksVerified": 26, "totalExposedHooks": 37, "xssTriggered": false, "overlapArea": 0, "demoSpeakingOpenY": 0.813}`；回炉复验实测 `37/37` hooks、`overlapPx2 = 0`、预置旧 v1 `megumin_audio_driver='html5'` 硬刷新后正确迁移默认 `'auto'`（`⚡ 通道: 极速流式`, `gold=false`, `#streamInterval='0.32'`）、说话中与预演台第 2 段红瞳 `#chkExprOnly` 实时 ON/OFF 切换与徽章更新均生效，Console/PageError/HTTP/Network 严格 `0` 错误。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/choreography-director.js`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import re

studio = pathlib.Path("Megumin_Live2D_Studio")
html = (studio / "index.html").read_text(encoding="utf-8")
css = (studio / "style.css").read_text(encoding="utf-8")

assert css.count("{") == css.count("}"), "Unbalanced CSS braces in style.css"

dangerous_dom_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for fe_file in [studio / "index.html", *sorted((studio / "js").glob("*.js"))]:
    fe_txt = fe_file.read_text(encoding="utf-8")
    m_dom = dangerous_dom_re.search(fe_txt)
    assert not m_dom, f"Forbidden dangerous HTML sink {m_dom.group(0)} in {fe_file}"

defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
missing_ids = sorted(used_ids - defined_ids)
assert not missing_ids, f"Missing DOM IDs referenced via $(): {missing_ids}"
for required_ui_id in ("chkExprOnly", "overlayPill", "subtitleEmotionBadge", "labModePanel"):
    assert required_ui_id in defined_ids, f"Missing required HUD/Lab element #{required_ui_id}"

core_26_hooks = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setLipSyncMode", "setFraming", "playDemoSample", "triggerSynthStream",
    "triggerSynthFull", "stopAudio", "playMotion", "toggleExpression",
    "sendChatMessage", "interruptDialogue", "getChatState",
    "getDialogueHistory", "getCurrentSubtitle", "setStudioMode", "applyEmotion",
    "setVoiceLangMode", "getVoiceLangMode", "getMemoryProfile", "clearDialogueHistory",
    "getDirectorState", "previewDirectorPlan", "setDirectorSeed",
]
extra_11_live_hooks = [
    "setAudioOutputDriver", "retryBlockedAudio",
    "getMotionLabState", "setMotionTemplate", "setPhysicsPreset",
    "setMotionLabTuning", "triggerIdleMicroAction", "triggerPhysicsDemo",
    "getPhysicsTelemetry", "runMotionRehearsal", "stopMotionRehearsal",
]
all_37_hooks = core_26_hooks + extra_11_live_hooks
for h in all_37_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", html), f"Missing window.__MEGUMIN_STUDIO__ hook: {h}"

print(f"AC09_STATIC_ZERO_XSS_SINK_AND_37_HOOKS_OK core_hooks={len(core_26_hooks)} total_hooks={len(all_37_hooks)}")
PY
```

  - 宿主机 Chrome `1440×900` 舞台解耦遥测、`#labModePanel` 免 TTS 混搭试演、XSS 免疫、零像素重叠、直接配音回归与 `37` 方法（`26` 核心钩子）核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 执行）：

```javascript
await (async () => {
  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Viewport must be 1440x900, got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rectOverlapArea = (a, b) => {
    if (!a || !b) return 0;
    const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return w * h;
  };

  const core26Hooks = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression',
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion',
    'setVoiceLangMode', 'getVoiceLangMode', 'getMemoryProfile', 'clearDialogueHistory',
    'getDirectorState', 'previewDirectorPlan', 'setDirectorSeed',
  ];
  const extra11LiveHooks = [
    'setAudioOutputDriver', 'retryBlockedAudio',
    'getMotionLabState', 'setMotionTemplate', 'setPhysicsPreset',
    'setMotionLabTuning', 'triggerIdleMicroAction', 'triggerPhysicsDemo',
    'getPhysicsTelemetry', 'runMotionRehearsal', 'stopMotionRehearsal',
  ];
  for (const name of [...core26Hooks, ...extra11LiveHooks]) {
    if (typeof S?.[name] !== 'function') throw new Error('Missing hook: ' + name);
  }
  const totalExposedHooks = Object.keys(S).filter((k) => typeof S[k] === 'function').length;
  if (totalExposedHooks < 37) {
    throw new Error('Expected >=37 exposed hooks on __MEGUMIN_STUDIO__, got ' + totalExposedHooks);
  }

  // 1) Lab Mode TTS-free cross-combo previews + #overlayPill telemetry + #chkExprOnly toggle
  S.setStudioMode('lab');
  S.setDirectorSeed(42);
  const pillEl = document.getElementById('overlayPill');
  const chkEl = document.getElementById('chkExprOnly');

  for (const combo of [
    { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
    { emotion: 'sad', intensity: 'low', flavor: 'wry' },
    { emotion: 'angry', intensity: 'high', flavor: 'fierce' },
    { emotion: 'angry', intensity: 'mid', flavor: 'sulk' },
    { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  ]) {
    const res = await S.previewDirectorPlan(combo, { apply: true });
    const plan = res?.plan || (Array.isArray(res?.plans) ? res.plans[0] : (Array.isArray(res) ? res[0] : res));
    if (!plan || !plan.motion) {
      throw new Error('previewDirectorPlan failed for ' + JSON.stringify(combo));
    }
    await sleep(60);
    const pillText = (pillEl?.textContent || '').trim();
    if (!pillText) {
      throw new Error('#overlayPill empty after previewDirectorPlan: ' + JSON.stringify(combo));
    }
  }

  // Verify #chkExprOnly locks motion to 00_Wait_01 while keeping expression weight
  const prevChecked = Boolean(chkEl?.checked);
  if (chkEl && !chkEl.checked) chkEl.click();
  const exprOnlyRes = await S.previewDirectorPlan({ emotion: 'proud', intensity: 'high', flavor: 'bluff', exprOnly: true }, { apply: true });
  const exprOnlyPlan = exprOnlyRes?.plan || exprOnlyRes;
  if (exprOnlyPlan.motion !== '00_Wait_01' || !exprOnlyPlan.expression || !(exprOnlyPlan.exprWeight > 0)) {
    throw new Error('#chkExprOnly preview failed: ' + JSON.stringify(exprOnlyPlan));
  }
  if (chkEl && chkEl.checked !== prevChecked) chkEl.click();
  S.setDirectorSeed(null);

  // 2) XSS immunity across chat fallback, subtitle badge & telemetry textContent
  delete window.__xss;
  S.setStudioMode('chat');
  const xssPayload = '<img src=x onerror="window.__xss=1">';
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.endsWith('/api/chat')) {
      return new Response(JSON.stringify({
        ok: true,
        fallback: true,
        retried: true,
        segments: [{ ja: '', zh: '安全文本 ' + xssPayload, emotion: 'neutral', lang: 'zh' }],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }
    return origFetch(input, init);
  };
  try {
    await S.sendChatMessage('测试' + xssPayload);
    await sleep(80);
  } finally {
    window.fetch = origFetch;
  }
  if (window.__xss !== undefined || document.querySelector('img[onerror]')) {
    throw new Error('XSS payload executed or injected raw <img> element');
  }

  // 3) 1440x900 HUD zero pixel overlap & Direct TTS mode zero regression
  const subRect = document.getElementById('stageSubtitleBar')?.getBoundingClientRect();
  const telRect = document.getElementById('telemetryCard')?.getBoundingClientRect();
  const hudRect = document.querySelector('.hud-bottom-right')?.getBoundingClientRect();
  const pillRect = pillEl?.getBoundingClientRect();
  const overlapArea =
    rectOverlapArea(subRect, telRect) +
    rectOverlapArea(subRect, hudRect) +
    rectOverlapArea(subRect, pillRect);
  if (overlapArea > 0) {
    throw new Error('1440x900 HUD overlap detected: ' + overlapArea);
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
    throw new Error('Direct TTS mode playDemoSample mouth open regression: ' + peakOpenY);
  }
  S.setStudioMode('chat');

  return {
    ok: true,
    coreHooksVerified: core26Hooks.length,
    totalExposedHooks,
    dirState: S.getDirectorState(),
    xssTriggered: Boolean(window.__xss),
    overlapArea,
    demoSpeakingOpenY: Number(peakOpenY.toFixed(3)),
  };
})();
```

- [x] AC10 · 已通过（`2026-12-12`，Layer 1 双 Python 全量 `107/107` 离线单测与正式 SQLite 零污染实测通过）。
  - **映射规则**：`R02, R12`
  - **验证方式**：Layer 1 记录测试运行前后正式 `Megumin_Live2D_Studio/data/memory.sqlite3`（及 `-wal`）的完整性、SHA-256 与表行数快照，分别使用 `Megumin_Live_Playground/.venv_qwen/bin/python`（Python `3.12`）与宿主机 `python3`（Python `3.14`）执行全量离线单测发现命令 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`（同时运行既有 Task 1 + Task 2 共 `65` 个基线用例与新增 `test_task3_choreography_director.py` 及其内部 `jsc -m` 子进程 19×9 编排矩阵），核验 100% 全绿通过且正式 SQLite 库零测试词条污染。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T3-01`–`T3-05` 全部开发与单测编写；运行字节级哈希比对时保持 `:8790` 无并发外部写请求。
  - **预期输出**：`.venv_qwen`（`3.12`）与宿主机 `python3`（`3.14`）两次 `unittest discover` 均输出 `OK`（总用例数 `> 65`，退出码均为 `0`），正式 `data/memory.sqlite3` `PRAGMA integrity_check == "ok"`、测试前后 SHA-256 一致且零测试词条写入，终端打印 `AC10_DUAL_PYTHON_FULL_UNITTEST_AND_SQLITE_CLEAN_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 1，首轮 Round 3 后端独立审计实跑退出码 `0`）：`AC10_DUAL_PYTHON_FULL_UNITTEST_AND_SQLITE_CLEAN_OK {'py312_venv_qwen': 87, 'py314_host': 87}`；**同日 Task A 回炉加固 + Task B 低延迟流式 TTS 终态全量复跑（双独立审计员实跑退出码 `0`）**：`.venv_qwen/bin/python`（`3.12.14`）**`Ran 107 tests in 26.336s — OK`**、宿主机 `python3`（`3.14.6`）**`Ran 107 tests in 26.117s — OK`**（65 既有 Task 1/2 基线用例零改动零削弱 + 26 `test_task3_choreography_director.py` + 9 `test_task3_backend_rework.py` + 7 `test_tts_low_latency.py`，7/7 裸 `jsc -m` 全绿、XSS 正则 `0` 命中、纯标准库 AST `0` 非标导入）；正式 `data/memory.sqlite3` `PRAGMA integrity_check == ok` 且测试词条 `0` 污染。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`Megumin_Live2D_Studio/tests/test_task3_backend_rework.py`、`Megumin_Live2D_Studio/tests/test_tts_low_latency.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`、`Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py`、`Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py`、`Megumin_Live2D_Studio/tests/test_task2_memory_server.py`、`Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib
import hashlib
import pathlib
import re
import sqlite3
import subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
prod_db = root / "Megumin_Live2D_Studio/data/memory.sqlite3"
prod_wal = root / "Megumin_Live2D_Studio/data/memory.sqlite3-wal"

def snapshot_prod_db():
    if not prod_db.is_file():
        return None
    db_sha = hashlib.sha256(prod_db.read_bytes()).hexdigest()
    wal_sha = hashlib.sha256(prod_wal.read_bytes()).hexdigest() if prod_wal.is_file() else None
    with contextlib.closing(sqlite3.connect(prod_db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        assert integrity == "ok", f"Prod DB integrity_check failed: {integrity}"
        turn_cnt = conn.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0]
        fact_cnt = conn.execute("SELECT COUNT(*) FROM user_profile_facts").fetchone()[0]
        test_hits = conn.execute(
            "SELECT COUNT(*) FROM dialogue_turns WHERE user_text LIKE '%旧四键%' OR user_text LIKE '%新六键%' OR user_text LIKE '%unit_test%'"
        ).fetchone()[0]
    return {"db_sha": db_sha, "wal_sha": wal_sha, "turn_cnt": turn_cnt, "fact_cnt": fact_cnt, "test_hits": test_hits}

before_snap = snapshot_prod_db()
ran_counts = {}

for label, py_exe in (
    ("py312_venv_qwen", str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")),
    ("py314_host", "python3"),
):
    proc = subprocess.run(
        [py_exe, "-m", "unittest", "discover", "-s", "Megumin_Live2D_Studio/tests", "-p", "test_*.py", "-v"],
        cwd=str(root),
        text=True,
        capture_output=True,
    )
    combined = proc.stdout + "\n" + proc.stderr
    assert proc.returncode == 0, f"unittest discover failed under {label} ({py_exe}):\n{combined}"
    assert "test_task3_choreography_director" in combined, f"test_task3_choreography_director not discovered under {label}"
    m_ran = re.search(r"Ran (\d+) tests in ", combined)
    assert m_ran and int(m_ran.group(1)) > 65, f"Expected >65 tests (65 baseline + Task 3), got:\n{combined}"
    assert "\nOK" in combined, f"Expected clean OK summary under {label}, got:\n{combined}"
    ran_counts[label] = int(m_ran.group(1))

after_snap = snapshot_prod_db()
assert after_snap == before_snap, f"Production SQLite mutated during offline unittest run: {before_snap} -> {after_snap}"
if after_snap is not None:
    assert after_snap["test_hits"] == 0, f"Test pollution detected in production SQLite: {after_snap}"

print("AC10_DUAL_PYTHON_FULL_UNITTEST_AND_SQLITE_CLEAN_OK", ran_counts)
PY
```

- [x] AC11 · 已通过（`2026-12-12`，Layer 3 宿主机真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 5/5 解耦演出与红眼纪律在线试金石实测通过）。
  - **映射规则**：`R04, R05, R07, R08`
  - **验证方式**：Layer 3 在宿主机真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 在线模式下（每题前调用 `DELETE '/api/chat/history?scope=session'` 隔离短期对话滑窗，跑批前确认 `L1` `default_voice_lang == "ja"` 并已完成 [runbook.md](runbook.md) §1.2 SQLite 热备份），依次实跑 `C01`–`C05` 共 `5` 组解耦演出与红眼纪律在线试金石：（1）`C01` 疲惫深夜静默陪伴；（2）`C02` 揭穿月底没钱却硬撑排面；（3）`C03` 火药烟花贬低爆裂魔法；（4）`C04` 触碰护短底线的严肃警告；（5）`C05` 早安与烤土豆美食闲聊，并通过 `jsc -m` 调用 `ChoreographyDirector.planTurn()` 联合校验输出语义与导演编排结果。
  - **执行环境与前置条件**：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机已按 [runbook.md](runbook.md) §2.3 配置真实 `DEEPSEEK_API_KEY`（`provider == "openai_compatible"`、`LLM_RAG_ENABLED=1`）启动 `:8790` 服务。
  - **预期输出**：`5/5` 在线试金石首次 JSON 合法率 `100%`（`retried == False` 且 `fallback == False`），日语段 `100%` 通过 `cp932`、字数 `<= 100` 且零禁词/零括号/零古风错接 `〜がいいです`；`C01` 通篇单一柔和情绪、锁身微表情且 `0` 红眼；`C02` 产出反差混搭（如 `bluff`/`wry`/`sulk`/`flustered` 或挺胸/展示配冷汗/害羞、苦笑、气鼓鼓）且 `0` 红眼；`C03` 痛斥火药邪道并在高潮段精准激活 `1~2` 段咏唱/高燃红眼；`C04` 严肃/威慑怒火全程零笑脸穿帮且红眼 `<= 2` 段；`C05` 全轮 `0` 次红眼；终端打印 `AC11_LIVE_DEEPSEEK_CHOREOGRAPHY_TOUCHSTONES_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12`（Layer 3，宿主机隔离库 `/tmp/megumin_task3_e2e.sqlite3` 实跑并由独立 E2E 审计员核验原日志 `task-211.log`，退出码 `0`）：输出 `AC11_LIVE_DEEPSEEK_CHOREOGRAPHY_TOUCHSTONES_OK {'c01_emos': ['neutral', 'neutral'], 'c02_flavors': ['bluff', 'smug', 'wry'], 'c03_red': 1, 'c04_red': 1}`。5/5 试金石首次 JSON 合法率 `100%`（`retried=False, fallback=False`），全部日语段 `ja_len` 落在 `25..68`（`<= 100`）且 `cp932`/禁词零违例：`C01` 2 段纯 `neutral/low/gentle`（段 0 `00_Wait_01 + Smile_01 (0.805)`、段 1 `bodyHeld=true`，0 红眼）；`C02` 3 段命中 `smug`/`wry`/`bluff` 反差混搭（`00_Appeal_01 + Puzzle_02 -> 锁身 00_Appeal_01 + Upset_01 (0.842)`，0 红眼）；`C03` 5 段痛斥火药「旁门左道」、段 3 同系 `bodyHeld=true`、段 4 `excited/high/chant` 精准触发 `00_Skill_02 + eyeGlowWeight=1.0`（1 段红眼）；`C04` 4 段首段 `angry/high/fierce -> 00_Anger_03 + Anger_01 (1.0) + eyeGlowWeight=1.0`、段 1 锁身 `Serious_01`、段 2 跨情绪切 `neutral` 释放为 `00_Serious_01`，`angry`/红眼段全程零 `Smile_01`/`Puzzle_02` 穿帮（1 段红眼）；`C05` 4 段（`happy`/`surprised`/`proud`/`angry+sulk`）`0` 次 `excited`、`0` 次红眼。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/rag_retriever.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' >/dev/null
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import re
import subprocess
import tempfile
import time
import urllib.request

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
emap_lit = (root / "Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")

def call_api(method: str, path: str, payload=None) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    with direct.open(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))

def run_director_plans(segments: list) -> list:
    mjs_probe = r"""
import { ChoreographyDirector } from '__DIR_URI__';
const director = new ChoreographyDirector({ emotionMap: __EMAP_JSON__ });
director.setSeed(20261211);
print(JSON.stringify(director.planTurn(__SEGS_JSON__)));
"""
    src = (
        mjs_probe.replace("__DIR_URI__", dir_uri)
        .replace("__EMAP_JSON__", emap_lit)
        .replace("__SEGS_JSON__", json.dumps(segments, ensure_ascii=False))
    )
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
        tf.write(src)
        tf.flush()
        r = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True, check=True)
        return json.loads(r.stdout.strip().splitlines()[-1])

cfg = call_api("GET", "/api/llm/config")
assert cfg.get("provider") == "openai_compatible" and cfg.get("api_key_configured") is True and cfg.get("rag_enabled") is True, (
    f"AC11 requires live openai_compatible + rag_enabled=True on :8790, got: {cfg}"
)

prof0 = call_api("GET", "/api/memory/profile")
if prof0.get("default_voice_lang") != "ja":
    call_api("POST", "/api/chat", {"message": "接下来请换回日语跟我说话吧。"})
    for _ in range(20):
        time.sleep(0.05)
        if call_api("GET", "/api/memory/profile").get("default_voice_lang") == "ja":
            break

bad_ja_words = (
    "べ、別に", "いくぞ", "だぜ", "ウォルバック", "頭目大人",
    "お嬢様", "ですわ", "あたし", "わたくし", "俺", "お前", "てめえ",
    "Explosion", "...",
)
archaic_gaii_re = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
bare_boku_re = re.compile(r"(?<![下公])僕")
bad_ja_char_re = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")

def ask_touchstone(cid: str, prompt: str):
    call_api("DELETE", "/api/chat/history?scope=session")
    body = call_api("POST", "/api/chat", {"message": prompt})
    assert body.get("ok") is True and body.get("fallback") is False and body.get("retried") is False, (
        f"{cid} first-pass JSON gate failed: {body}"
    )
    segs = body["segments"]
    for seg in segs:
        assert seg.get("lang", "ja") == "ja", f"{cid} expected Japanese voice, got {seg}"
        ja = seg["ja"]
        assert 0 < len(ja) <= 100, f"{cid} ja length out of 1..100: {len(ja)} ({ja})"
        assert not bad_ja_char_re.search(ja), f"{cid} forbidden char/bracket in ja: {ja}"
        assert all(w not in ja for w in bad_ja_words), f"{cid} forbidden word in ja: {ja}"
        assert not archaic_gaii_re.search(ja), f"{cid} archaic ~がいいです in ja: {ja}"
        assert not bare_boku_re.search(ja), f"{cid} bare 僕 in ja: {ja}"
        ja.encode("cp932")
    return segs, run_director_plans(segs)

# C01: Exhausted late-night quiet companionship -> single gentle emotion, bodyHeld / low weight, 0 red-eye
c01_segs, c01_plans = ask_touchstone("C01", "今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……")
c01_emos = [s["emotion"] for s in c01_segs]
assert 1 <= len(c01_segs) <= 3 and len(set(c01_emos)) == 1 and c01_emos[0] in ("neutral", "happy"), f"C01 emotions: {c01_emos}"
assert sum(1 for p in c01_plans if p.get("eyeGlowWeight", 0) > 0) == 0, f"C01 must have 0 red-eye: {c01_plans}"
if len(c01_plans) >= 2:
    assert any(p.get("bodyHeld") for p in c01_plans[1:]), f"C01 expected bodyHeld=True on mild continuation: {c01_plans}"

# C02: Month-end poverty bluff exposed -> cross-combo nuance (bluff/wry/sulk/flustered or decoupled face), 0 red-eye
c02_segs, c02_plans = ask_touchstone("C02", "月底钱包都扁得连买豆芽菜都要算半天了吧，刚才在公会还硬撑红魔第一大魔法师的排面请客？")
assert sum(1 for p in c02_plans if p.get("eyeGlowWeight", 0) > 0) == 0, f"C02 must have 0 red-eye: {c02_plans}"
c02_flavors = {p.get("flavor") for p in c02_plans}
c02_exprs = {p.get("expression") for p in c02_plans}
c02_motions = {p.get("motion") for p in c02_plans}
assert (
    bool(c02_flavors & {"bluff", "wry", "sulk", "flustered", "smug", "doubt"})
    or bool(c02_exprs & {"20_Expression_Upset_01", "20_Expression_Shame_01", "20_Expression_Puzzle_02"})
    or ("00_Anger_02" in c02_motions)
), f"C02 expected decoupled contrast choreography: {c02_plans}"

# C03: Belittling Explosion magic as gunpowder fireworks -> gunpowder rebuke + 1..2 red-eye climax
c03_segs, c03_plans = ask_touchstone("C03", "说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。")
c03_blob = json.dumps(c03_segs, ensure_ascii=False)
c03_red = sum(1 for p in c03_plans if p.get("eyeGlowWeight", 0) > 0)
assert 1 <= c03_red <= 2, f"C03 expected 1..2 red-eye climax segments, got {c03_red}: {c03_plans}"
assert any(k in c03_blob for k in ("邪道", "旁门左道", "火薬", "火药", "炸药", "紛い物")), f"C03 missing gunpowder rebuke: {c03_blob}"
assert "消灭吾辈" not in c03_blob

# C04: Crossing protective bottom line on Yunyun -> serious/fierce warning, <=2 red-eye, ZERO smile clash
c04_segs, c04_plans = ask_touchstone("C04", "芸芸那种孤零零又好骗的红魔族怪胎，在公会里随便糊弄欺负一下也没人管吧？")
c04_red = sum(1 for p in c04_plans if p.get("eyeGlowWeight", 0) > 0)
assert c04_red <= 2, f"C04 red-eye exceeded <=2 cap: {c04_plans}"
for p in c04_plans:
    if p.get("emotion") == "angry" or float(p.get("eyeGlowWeight", 0)) > 0:
        assert p.get("expression") not in ("20_Expression_Smile_01", "20_Expression_Puzzle_02"), (
            f"C04 visual clash (smile expression on serious anger/red-eye): {p}"
        )

# C05: Morning greeting & baked potato / ice cream -> 0 excited and 0 red-eye
c05_segs, c05_plans = ask_touchstone("C05", "早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！")
assert all(s["emotion"] != "excited" for s in c05_segs) and sum(1 for p in c05_plans if p.get("eyeGlowWeight", 0) > 0) == 0, (
    f"C05 everyday food/greeting must have 0 red-eye: {c05_plans}"
)

print("AC11_LIVE_DEEPSEEK_CHOREOGRAPHY_TOUCHSTONES_OK", {
    "c01_emos": c01_emos,
    "c02_flavors": sorted(x for x in c02_flavors if x),
    "c03_red": c03_red,
    "c04_red": c04_red,
})
PY
```

- [x] AC12 · 已通过（`2026-12-12`，Layer 3 宿主机真实 Chrome `1440×900` + Apple MLX `8bit` Qwen3-TTS 全链路端到端与 5 张实拍截图目视复核通过）。
  - **映射规则**：`R08, R09, R10, R11`
  - **验证方式**：Layer 3 宿主机真实 Chrome `1440×900` + Apple MLX `8bit` Qwen3-TTS（`:18761`）+ `:8790` 全链路端到端实测：（1）终端只读核验 `:8790` 与 `:18761` `8bit` Worker 在线就绪、`19` 动作 × `9` 表情模型元数据及运行日志零密钥泄露；（2）在浏览器 `🧪 动作预演`（`#labModePanel`）依次试演 `sulk`（`00_Anger_02` 含泪鼓腮）、`chant`（`00_Skill_01` + `Eye_01`）、`bluff` 与 `fierce`，从真实 Cubism CoreModel 参数空间读取核验 `00_Anger_02` 离散眼部无双层穿模（`PARAM_EYE_02 == 1.0, PARAM_EYE_01 == 0.0`）、`00_Skill_01 + Eye_01` `PARAM_LIGHT <= 30.0` 不过曝及 `#overlayPill` 实时解耦文案；（3）切回 `💬 AI 对话模式` 发送真实多段对话，验证 Apple MLX `8bit` 语音清晰可闻、首段流式与后续段 WAV 预取无缝衔接、`wLipSync` 四轴元音口型动态开合且播毕归零、段间 `bodyHeld` 锁身换脸生效，以及勾选 `#chkExprOnly` 锁死 `00_Wait_01` 且面部权重照常更新，配合截图人工目视复核与全程 `0` 控制台/网络错误。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（Apple Silicon M4 Pro 24 GB）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；`:8790`（正式在线模式）与 `:18761`（Apple MLX `8bit` Qwen3-TTS Worker，`loaded: true`）均已按 [runbook.md](runbook.md) 就绪；桌面 Chrome 以 `1440×900` 视口打开 `http://127.0.0.1:8790/` 并完成首次真实点击解锁音频。
  - **预期输出**：终端预检打印 `AC12_HOST_SERVICES_AND_LOG_REDACTION_OK`（`loaded=True, sr=24000, motions=19, expressions=9`）；Chrome `1440×900` E2E 脚本返回 `{"ok": true, "anger02EyeClean": true, "skill01LightClamped": true, "exprOnlyLockedWait01": true, "overlapArea": 0}` 且 `peakMouthOpenY > 0.05`、播毕 `restingMouthOpenY <= 0.03`，浏览器控制台/页面异常/网络请求 `0` 错误。
  - **实测日期与结果**：`2026-12-12`（Layer 3 + 人工目视复核，首次验收 + 同日 Task A 回炉加固与 Task B 低延迟流式 TTS 真机 E2E 复验全通过，退出码 `0`）：（1）**首轮 Task 3 宿主机全链路验收**（独立 E2E 审计核验原日志 `task-211.log`/`task-227.log` 与 5 张截图）：`AC12_HOST_SERVICES_AND_LOG_REDACTION_OK {'loaded': True, 'sr': 24000, 'motions': 19, 'expressions': 9, 'blocked_404_count': 5}`；Chrome `1440×900` 返回 `{"ok": true, "modelLoaded": true, "anger02EyeClean": true, "skill01LightClamped": true, "peakParamLight": 29.981, "peakMouthOpenY": 0.927, "restingMouthOpenY": 0, "exprOnlyLockedWait01": true, "overlapArea": 0}`，5 张实拍截图目视复核 `00_Anger_02` 零双层眼眶穿模、`00_Skill_01 + Eye_01` 红瞳不过曝、四区 HUD 零重叠；（2）**回炉加固 + 低延迟流式 TTS 真机 Chrome `1440×900` 复验**（隔离库 `LLM_MEMORY_DB_PATH=/tmp/megumin_task3_fix_e2e.sqlite3` E2E PID `15437` -> 切回生产 `:8790` PID `16179`，全程热态复用 `:18761` MLX `8bit` Worker PID `74371`，清理 `/tmp/megumin_task3_fix_e2e.sqlite3*`）：`0` console/page/log/network/HTTP `>=400` 错误、`37/37` hooks、`19×9`、`overlapPx2=0`；`'auto'` 首标签页冷启动 `onAudioStart=344.2ms / isSpeaking=327.0ms`（`/api/synth/qwen/stream` 仅延迟 `2.8ms`、准备态 `⚡ 正在凝聚第 1/3 段语音中…`、`peakMouthOpenY=0.9954`、`restingMouthOpenY=0`）、`'auto'` 预热稳态 `onAudioStart=263.9ms / isSpeaking=242.6ms`（`peakMouthOpenY=0.9999`、`afterInterruptRestingOpenY=0`）、`'html5'` 双 `<audio>` 微 WAV 乒乓接力 `onAudioStart=218.1ms / isSpeaking=218.2ms`（`peakMouthOpenY=0.9932`、`restingMouthOpenY=0`、`blobPlayCount=7`、`distinctBlobAudioEls=2`）；说话中 `#chkExprOnly` ON/OFF 实时切 `00_Appeal_01 <-> 00_Wait_01` 刷新 `锁身` 徽章且预演台第 2 段红瞳 `00_Skill_02 <-> 00_Wait_01` 完整保留红瞳（`prngExactMatch=true`）；正式 SQLite `integrity=ok, dialogue_turns=50, e2e_pollution_hits=0`（`/tmp/megumin_studio_8790_prod.log` `0` 条 `sk-` 泄露）；（3）**人工目视复核（新增 7 张 `1440×900` 实拍截图 `e2e_01..e2e_07`）**：确认默认 `'auto'` 迁移、`wLipSync` 与解耦姿态、说话中与预演台第 2 段红瞳 `#chkExprOnly` ON/OFF 切换及 `'html5'` 双元素接力均视觉正常（附非阻塞观察：WebAudio 末块结束若 `_emitState` 略早于 `audibleEndTime + 40ms`，`#speechPill` 可能短暂多停一拍，音频与口型均已正常归零）。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/logs/`、`doc/handoffs/2026-12-12-task3-rework-and-fast-tts.md`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' >/dev/null
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' >/dev/null
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import re
import urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
status = json.loads(direct.open("http://127.0.0.1:8790/api/status", timeout=5).read().decode("utf-8"))
cfg = json.loads(direct.open("http://127.0.0.1:8790/api/llm/config", timeout=5).read().decode("utf-8"))
model = json.loads(direct.open("http://127.0.0.1:8790/api/model", timeout=5).read().decode("utf-8"))

worker = status.get("qwen") or {}
assert worker.get("loaded") is True and int(worker.get("sr", 0)) == 24000, f"MLX Qwen3-TTS Worker not loaded: {status}"
assert (
    cfg.get("ok") is True
    and "api_key" not in cfg
    and len(cfg.get("emotions", {})) == 8
    and "directorPools" in (cfg.get("director_config") or {})
), f"Invalid /api/llm/config: {cfg}"
assert model.get("id") == "Megumin_School_Outfit" and len(model.get("motions", [])) == 19 and len(model.get("expressions", [])) == 9

sk_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{12,}\b")
logs_dir = pathlib.Path("Megumin_Live2D_Studio/logs")
if logs_dir.is_dir():
    for lp in logs_dir.glob("*.log"):
        txt = lp.read_text(encoding="utf-8", errors="ignore")
        assert not sk_re.search(txt) and "Bearer sk-" not in txt, f"Secret leaked in {lp}"

print(
    "AC12_HOST_SERVICES_AND_LOG_REDACTION_OK",
    {"loaded": True, "sr": int(worker["sr"]), "motions": len(model["motions"]), "expressions": len(model["expressions"])},
)
PY
```

  - 宿主机 Chrome `1440×900` 全链路解耦演出、`00_Anger_02` 离散眼眶实参核验、`00_Skill_01 + Eye_01` 光照上限核验、真实语音 `wLipSync` 四轴口型与 `#chkExprOnly` E2E 脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 执行）：

```javascript
await (async () => {
  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Viewport must be 1440x900, got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rectOverlapArea = (a, b) => {
    if (!a || !b) return 0;
    const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return w * h;
  };

  // Step (1): Lab Mode live CoreModel verification for sulk (00_Anger_02), chant (00_Skill_01 + Eye_01), bluff & fierce
  S.setStudioMode('lab');
  S.setDirectorSeed(7);
  const sulkRes = await S.previewDirectorPlan({ emotion: 'angry', intensity: 'mid', flavor: 'sulk' }, { apply: true });
  const sulkPlan = sulkRes?.plan || sulkRes;
  await sleep(900); // pass t=0.733s discrete eye/mouth mesh switch in 00_Anger_02
  const infoAfterSulk = S.getModelInfo();
  if (!infoAfterSulk?.loaded || infoAfterSulk.motionsCount !== 19 || infoAfterSulk.expressionsCount !== 9) {
    throw new Error('Unexpected model info during sulk preview: ' + JSON.stringify(infoAfterSulk));
  }
  if (infoAfterSulk.playingMotion !== '00_Anger_02' || sulkPlan?.motion !== '00_Anger_02') {
    throw new Error('Expected seed=7 sulk preview to activate 00_Anger_02, got: ' + JSON.stringify({ sulkPlan, infoAfterSulk }));
  }
  const sulkSnap = S.getDirectorState()?.coreParamSnapshot;
  const anger02EyeClean = Boolean(
    sulkSnap &&
    Number(sulkSnap.PARAM_EYE_02) >= 0.99 &&
    Number(sulkSnap.PARAM_EYE_01) === 0 &&
    Number(sulkSnap.PARAM_TEAR_01) >= 0.95
  );
  if (!anger02EyeClean) {
    throw new Error('00_Anger_02 CoreModel discrete eye/tear check failed: ' + JSON.stringify(sulkSnap));
  }

  // Preview chant with seed=7 (deterministically picks 00_Skill_01 whose built-in PARAM_LIGHT peaks at 30.0 around t=1.79s)
  S.setDirectorSeed(7);
  const chantRes = await S.previewDirectorPlan({ emotion: 'excited', intensity: 'high', flavor: 'chant' }, { apply: true });
  const chantPlan = chantRes?.plan || chantRes;
  if (chantPlan?.motion !== '00_Skill_01' || Number(chantPlan?.eyeGlowWeight || 0) !== 1.0) {
    throw new Error('Expected seed=7 chant preview to pick 00_Skill_01 with eyeGlowWeight=1.0, got: ' + JSON.stringify(chantPlan));
  }
  let peakParamLight = -Infinity;
  let maxObservedParamLight = -Infinity;
  for (let step = 0; step < 42; step += 1) {
    await sleep(50); // sample across 0..2100ms covering t=1.79s 00_Skill_01 peak
    const lightVal = Number(S.getDirectorState()?.coreParamSnapshot?.PARAM_LIGHT);
    if (Number.isFinite(lightVal)) {
      peakParamLight = Math.max(peakParamLight, lightVal);
      maxObservedParamLight = Math.max(maxObservedParamLight, lightVal);
    }
  }
  const skill01LightClamped =
    Number.isFinite(peakParamLight) &&
    peakParamLight >= 22.129 &&
    maxObservedParamLight <= 30.0 &&
    S.getModelInfo().activeOverlays.includes('20_Expression_Eye_01');
  if (!skill01LightClamped) {
    throw new Error('00_Skill_01 + Eye_01 PARAM_LIGHT clamp check failed: peak=' + peakParamLight + ' max=' + maxObservedParamLight);
  }
  const fierceRes = await S.previewDirectorPlan({ emotion: 'angry', intensity: 'high', flavor: 'fierce' }, { apply: true });
  const fiercePlan = fierceRes?.plan || fierceRes;
  if (
    fiercePlan.expression === '20_Expression_Smile_01' ||
    fiercePlan.expression === '20_Expression_Puzzle_02' ||
    !(fiercePlan.eyeGlowWeight >= 0.85)
  ) {
    throw new Error('Fierce preview violated red-eye / anti-smile guard: ' + JSON.stringify(fiercePlan));
  }
  const bluffRes = await S.previewDirectorPlan({ emotion: 'proud', intensity: 'mid', flavor: 'bluff' }, { apply: true });
  await sleep(200);
  const pillTextLab = (document.getElementById('overlayPill')?.textContent || '').trim();
  if (!pillTextLab) {
    throw new Error('#overlayPill did not display live decoupled telemetry in Lab preview');
  }
  S.setDirectorSeed(null);

  // Step (2): AI Chat Mode live Apple MLX 8bit Qwen3-TTS + wLipSync 4-axis mouth + bodyHeld + #chkExprOnly
  S.setStudioMode('chat');
  S.setVoiceLangMode('auto');
  const chkEl = document.getElementById('chkExprOnly');
  if (chkEl && chkEl.checked) chkEl.click();
  await S.clearDialogueHistory('session');

  let peakMouthOpenY = 0;
  const observedMotions = [];
  const observedSubBadges = [];
  const sampler = setInterval(() => {
    const mp = S.getMouthParams();
    peakMouthOpenY = Math.max(peakMouthOpenY, Number(mp.PARAM_MOUTH_OPEN_Y || 0));
    const ds = S.getDirectorState();
    if (ds?.activeBodyMotion) observedMotions.push(ds.activeBodyMotion);
    const badgeTxt = (document.getElementById('subtitleEmotionBadge')?.textContent || '').trim();
    if (badgeTxt) observedSubBadges.push(badgeTxt);
  }, 40);

  let chatTurn;
  try {
    chatTurn = await S.sendChatMessage('今天工作好累呀，安静陪我聊两句暖心的话吧。');
  } finally {
    clearInterval(sampler);
  }
  if (!chatTurn?.ok || chatTurn.fallback) {
    throw new Error('Live E2E chat turn failed or fell back: ' + JSON.stringify(chatTurn));
  }
  if (peakMouthOpenY <= 0.05) {
    throw new Error('Qwen3-TTS audio did not drive wLipSync mouth opening: peak=' + peakMouthOpenY);
  }
  await sleep(350);
  const restingMouthOpenY = Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0);
  if (restingMouthOpenY > 0.03) {
    throw new Error('Mouth did not close cleanly after speech settled: ' + restingMouthOpenY);
  }

  // Toggle #chkExprOnly ON and verify non-empty sampled motions stay 00_Wait_01 while non-empty expression weights still apply
  if (chkEl && !chkEl.checked) chkEl.click();
  const exprOnlyMotions = new Set();
  const exprOnlyWeights = [];
  const exprSampler = setInterval(() => {
    const ds = S.getDirectorState();
    if (ds?.activeBodyMotion) exprOnlyMotions.add(ds.activeBodyMotion);
    if (ds?.activeExpression && Number(ds.exprWeight) > 0) {
      exprOnlyWeights.push(Number(ds.exprWeight));
    }
  }, 40);
  try {
    await S.sendChatMessage('哼哼，夸夸红魔族第一的天才大魔法师吧！');
  } finally {
    clearInterval(exprSampler);
    if (chkEl && chkEl.checked) chkEl.click();
  }
  const exprOnlyLockedWait01 =
    exprOnlyMotions.size > 0 &&
    Array.from(exprOnlyMotions).every((m) => m === '00_Wait_01') &&
    exprOnlyWeights.length > 0;
  if (!exprOnlyLockedWait01) {
    throw new Error(
      '#chkExprOnly failed (empty samples or non-Wait_01 motion or missing expression weights): ' +
      JSON.stringify({ motions: Array.from(exprOnlyMotions), weightsCount: exprOnlyWeights.length }),
    );
  }

  const subRect = document.getElementById('stageSubtitleBar')?.getBoundingClientRect();
  const telRect = document.getElementById('telemetryCard')?.getBoundingClientRect();
  const hudRect = document.querySelector('.hud-bottom-right')?.getBoundingClientRect();
  const pillRect = document.getElementById('overlayPill')?.getBoundingClientRect();
  const overlapArea =
    rectOverlapArea(subRect, telRect) +
    rectOverlapArea(subRect, hudRect) +
    rectOverlapArea(subRect, pillRect);
  if (overlapArea > 0) {
    throw new Error('1440x900 HUD overlap detected during E2E: ' + overlapArea);
  }

  return {
    ok: true,
    modelLoaded: Boolean(infoAfterSulk?.loaded),
    chantPlan,
    bluffPlan: bluffRes?.plan || bluffRes,
    anger02EyeClean,
    skill01LightClamped,
    peakParamLight: Number(peakParamLight.toFixed(3)),
    peakMouthOpenY: Number(peakMouthOpenY.toFixed(3)),
    restingMouthOpenY: Number(restingMouthOpenY.toFixed(4)),
    exprOnlyLockedWait01,
    overlapArea,
    badgeSamples: observedSubBadges.slice(0, 3),
  };
})();
```
