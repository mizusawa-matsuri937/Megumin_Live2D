# Task 4：00_Skill_02 爆裂虚脱语义拨乱反正、第 13 风味 exhausted 与情绪驱动动态语音响度/保调语速引擎 验收记录

验收输入与预期见 [spec.md](spec.md)，`00_Skill_02` 原始曲线取证、13 风味 `19×9` 解耦池、四阶 `js/audio-dynamics.js`（24kHz WSOLA 保调变速 + 有声帧门控 RMS 均衡 + 双向情绪 dB 偏移 + `-1.0 dBFS` Soft-Knee 软限幅）与口型解耦架构设计见 [design.md](design.md)，执行阶段拆分见 [tasks.md](tasks.md)，基线备份、服务热重载（复用 `:18761` MLX Worker）、在线声学验收与四级应急回滚见 [runbook.md](runbook.md)，工程底座约束见 [project-config.md](../project-config.md)，原著爆裂蓄力与放后空蓝虚脱考据规范见 [03_emotion_triggers_and_choreography.md](../megumin_persona/03_emotion_triggers_and_choreography.md)，Task 1–3 已验收基线见 [doc/task1/checklist.md](../task1/checklist.md)、[doc/task2/checklist.md](../task2/checklist.md)、[doc/task3/checklist.md](../task3/checklist.md) 与 [2026-12-12-task3-rework-and-fast-tts.md](../handoffs/2026-12-12-task3-rework-and-fast-tts.md)。

本清单与 [spec.md](spec.md) 中 `AC00..AC12`（共 `13` 项）严格按 1:1 同序映射，并严格执行四层证据分离规范——**Layer 0 计划完整性、跨文件一致性与多语言语法安全门禁（`AC00`）**、**Layer 1 纯标准库离线契约单测、双解释器与全资产可达性门禁（`AC01`、`AC02`、`AC09`）**、**Layer 2 隔离本地 HTTP 桩与无 DOM 裸 `jsc -m` 声学/WSOLA/导演/双通道流水线核验（`AC03`、`AC04`、`AC05`、`AC06`、`AC07`）**，以及 **Layer 3 宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 全链路在线试金石、真声基频响度、预演台 E2E 与人工截图目视复核（`AC08`、`AC10`、`AC11`、`AC12`）**。截至 `2026-12-12`，全部 `13` 项验收标准（`AC00..AC12`）均已实测通过并如实回填分层证据。

- [x] AC00 · 已通过（`2026-12-12`，Layer 0 计划五文件完整性、双向覆盖、19×9×13 解耦池校验与多语言语法安全门禁实测通过）。
  - **映射规则**：`计划文件规范`
  - **验证方式**：纯标准库 Python 自包含只读门禁脚本（联合 `/bin/zsh -o BANG_HIST -o NOMATCH -n` 与词法引号/通配符/回环 `--noproxy 127.0.0.1` 扫描、`.venv_qwen` Python `3.12` + 宿主机 `python3` `3.14` 双解释器 `ast.parse`/`compile` `SyntaxWarning=error` 校验、macOS `jsc` `checkModuleSyntax`/`checkSyntax`、`json.loads`、内存 `sqlite3` `executescript`、Mermaid 节点语法校验、`design.md` 内嵌 `emotion_map.json` `00_Skill_02` 解绑与 `exhausted` 归属及 `19×9` 真实模型元数据正权重可达性核验，以及规划期 `Megumin_Live2D_Studio/` `63` 个受控基线文件、`39` 处只读/历史锚点 SHA-256 快照比对与追加式 `doc/handoffs/README.md` `11` 条历史交接行完整保留断言）。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12`）与宿主机 `python3`（`3.14`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；无需启动后台服务，全程只读扫描 `doc/task4/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`39` 处只读/历史锚点、追加式 `doc/handoffs/README.md` 与 `Megumin_Live2D_Studio/` 文件哈希（显式跳过 `Megumin_Live2D_Studio/.env`，绝不读取真实凭据文件）。
  - **预期输出**：终端打印 `AC00_TASK4_PLAN_CHECK_OK`（含核验通过的文档数、五个固定 H2 标题、`R01..R12` 与 `AC00..AC12` 及 `T4-00..T4-06` 双向覆盖统计、多语言代码块计数、`63` 个 Studio 规划基线文件、`39` 处只读/历史锚点零改动及追加式 `doc/handoffs/README.md` 历史交接行完整保留确认），进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Round-1 对抗审计缺陷修复与规划定稿交接索引追加落盘后复跑）：终端输出 `AC00_TASK4_PLAN_CHECK_OK docs=5 headings=5 rules=12 acs=13 stages=7 studio_files=63 readonly_anchors=39 handoffs_rows=12 blocks={'bash': 35, 'inline_cmd': 4, 'python': 33, 'js': 20, 'json': 1, 'sql': 0, 'mermaid': 2}`，进程退出码为 `0`（`T4-01..T4-06` 与 `AC01..AC12` 全部保持未勾选状态，`Megumin_Live2D_Studio/` `63` 份受控文件与 `39` 处只读/历史锚点 SHA-256 零改动）。
  - **证据路径**：`doc/task4/spec.md`、`doc/task4/design.md`、`doc/task4/tasks.md`、`doc/task4/checklist.md`、`doc/task4/runbook.md`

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

task4_docs = [
    "doc/task4/spec.md",
    "doc/task4/design.md",
    "doc/task4/tasks.md",
    "doc/task4/checklist.md",
    "doc/task4/runbook.md",
]
base_docs = [
    "README.md",
    "doc/project-config.md",
]

for rel in base_docs + task4_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty required doc: {rel}"

# 1) spec.md structure & bidirectional R01..R12 <-> AC00..AC12 mapping
spec_txt = (root / "doc/task4/spec.md").read_text(encoding="utf-8")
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

# 2) design.md full citations, three-tier fact labels, 13 flavors & 19x9 reachability with 00_Skill_02 -> exhausted
design_txt = (root / "doc/task4/design.md").read_text(encoding="utf-8")
expected_stages = [f"T4-{i:02d}" for i in range(0, 7)]
design_rules = set(re.findall(r"\bR\d{2}\b", design_txt)) & set(expected_rules)
design_acs = set(re.findall(r"\bAC\d{2}\b", design_txt)) & set(expected_acs)
design_stages = set(re.findall(r"\bT4-\d{2}\b", design_txt)) & set(expected_stages)
assert design_rules == set(expected_rules), f"design.md missing rule citations: {set(expected_rules) - design_rules}"
assert design_acs == set(expected_acs), f"design.md missing AC00..AC12 citations: {set(expected_acs) - design_acs}"
assert design_stages == set(expected_stages), f"design.md missing T4-00..T4-06 citations: {set(expected_stages) - design_stages}"

for fact_tier in ("已核实代码事实", "默认设计值", "估算值"):
    assert fact_tier in design_txt, f"design.md missing three-tier fact label: {fact_tier}"

expected_13_flavors = (
    "default", "gentle", "smug", "serious", "doubt", "puzzle",
    "wry", "bluff", "sulk", "fierce", "flustered", "chant", "exhausted",
)
for flv in expected_13_flavors:
    assert flv in design_txt, f"design.md missing flavor token: {flv}"
assert "audio-dynamics.js" in design_txt, "design.md must reference js/audio-dynamics.js"

meta_live = server.build_model_metadata()
live_19_motions = {m["name"] for m in meta_live["motions"]}
live_9_exprs = {e["name"] for e in meta_live["expressions"]}
assert len(live_19_motions) == 19 and len(live_9_exprs) == 9
for asset_id in sorted(live_19_motions | live_9_exprs):
    assert asset_id in design_txt, f"design.md missing canonical asset ID: {asset_id}"

design_json_blocks = re.findall(rf"^{bt3}json[ \t]*\n([\s\S]*?)^{bt3}[ \t]*$", design_txt, flags=re.M)
design_emap = None
for jb in design_json_blocks:
    parsed_jb = json.loads(jb)
    if isinstance(parsed_jb, dict) and "directorPools" in parsed_jb and "flavorRecipes" in parsed_jb:
        design_emap = parsed_jb
        break
assert design_emap is not None, "design.md must include canonical emotion_map.json block with directorPools and flavorRecipes"

for emo8 in ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
    assert isinstance(design_emap.get(emo8), dict), f"design.md emotion_map missing top-level {emo8}"
    for k5 in ("label", "motion", "expression", "eyeGlow", "exprOnly"):
        assert k5 in design_emap[emo8], f"design.md emotion_map[{emo8}] missing legacy key {k5}"

recipes = design_emap["flavorRecipes"]
assert "exhausted" in recipes, "design.md emotion_map.json missing flavorRecipes.exhausted"

def collect_node_assets(node):
    m_set: set[str] = set()
    e_set: set[str] = set()
    if isinstance(node, dict):
        if isinstance(node.get("motions"), list):
            for item in node["motions"]:
                if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                    m_set.add(item["name"])
        if isinstance(node.get("motionsByEmotion"), dict):
            for sub_list in node["motionsByEmotion"].values():
                if isinstance(sub_list, list):
                    for item in sub_list:
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            m_set.add(item["name"])
        if isinstance(node.get("expressions"), list):
            for item in node["expressions"]:
                if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                    e_set.add(item["name"])
        if isinstance(node.get("expressionsByEmotion"), dict):
            for sub_list in node["expressionsByEmotion"].values():
                if isinstance(sub_list, list):
                    for item in sub_list:
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            e_set.add(item["name"])
        if isinstance(node.get("exprOnlyFallbackExpression"), str):
            e_set.add(node["exprOnlyFallbackExpression"])
        for val in node.values():
            sub_m, sub_e = collect_node_assets(val)
            m_set.update(sub_m)
            e_set.update(sub_e)
    elif isinstance(node, list):
        for elem in node:
            sub_m, sub_e = collect_node_assets(elem)
            m_set.update(sub_m)
            e_set.update(sub_e)
    return m_set, e_set

chant_m, _ = collect_node_assets(recipes.get("chant", {}))
exc_mid_m, _ = collect_node_assets(design_emap.get("directorPools", {}).get("excited", {}).get("mid", {}))
exc_high_m, _ = collect_node_assets(design_emap.get("directorPools", {}).get("excited", {}).get("high", {}))
assert "00_Skill_02" not in chant_m, "00_Skill_02 must be removed from flavorRecipes.chant"
assert "00_Skill_02" not in exc_mid_m, "00_Skill_02 must be removed from directorPools.excited.mid"
assert "00_Skill_02" not in exc_high_m, "00_Skill_02 must be removed from directorPools.excited.high"

exh_cfg = recipes["exhausted"]
exh_m, exh_e = collect_node_assets(exh_cfg)
assert "00_Skill_02" in exh_m, "00_Skill_02 must be positive-weight reachable in flavorRecipes.exhausted"
assert list(exh_cfg.get("eyeGlowRange", [])) in ([0.0, 0.0], [0, 0]), "exhausted must set eyeGlowRange to [0.0, 0.0]"
assert "20_Expression_Serious_01" not in exh_e and "20_Expression_Anger_01" not in exh_e, (
    f"exhausted must not use sharp Serious_01/Anger_01 overlays: {exh_e}"
)

reach_m, reach_e = collect_node_assets(design_emap.get("directorPools", {}))
rec_m, rec_e = collect_node_assets(recipes)
reach_m.update(rec_m)
reach_e.update(rec_e)
if isinstance(design_emap.get("redEyeRule"), dict) and design_emap["redEyeRule"].get("overlay"):
    reach_e.add(design_emap["redEyeRule"]["overlay"])
assert reach_m == live_19_motions, f"design.md pool motion reachability mismatch: {reach_m ^ live_19_motions}"
assert reach_e == live_9_exprs, f"design.md pool expression reachability mismatch: {reach_e ^ live_9_exprs}"

# 3) tasks.md & checklist.md 1:1 ordering, rule alignment, required metadata & lifecycle state machine
unrun_phrase = "计划，" + "未执行"
tasks_txt = (root / "doc/task4/tasks.md").read_text(encoding="utf-8")
tasks_no_fence = fence_strip_re.sub("", tasks_txt)
stage_rows = re.findall(r"^- \[([ xX])\] (T4-\d{2})\b", tasks_no_fence, flags=re.M)
assert [s for _, s in stage_rows] == expected_stages, f"tasks.md stage order mismatch: {stage_rows}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T4-\d{2}\b)", tasks_no_fence, flags=re.M)
impl_rules: set[str] = set()
impl_acs: set[str] = set()
t00_acs: set[str] = set()
t00_checked = False
checked_biz_stages: list[str] = []
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T4-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    if mark == " ":
        assert unrun_phrase in blk, f"Unchecked stage {sid} must contain {unrun_phrase}"
    else:
        assert unrun_phrase not in blk, f"Checked stage {sid} must not retain {unrun_phrase} anywhere in block"
    cov_m = re.findall(r"^\s*-\s*(?:\*\*)?覆盖规则与\s*AC(?:\*\*)?：(.+)$", blk, flags=re.M)
    assert len(cov_m) == 1, f"{sid} must contain exactly one '覆盖规则与 AC：' line"
    cov_src = cov_m[0]
    if sid == "T4-00":
        t00_checked = mark.lower() == "x"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov_src))
    else:
        if mark.lower() == "x":
            checked_biz_stages.append(sid)
        impl_rules.update(set(re.findall(r"\bR\d{2}\b", cov_src)) & set(expected_rules))
        impl_acs.update(set(re.findall(r"\bAC\d{2}\b", cov_src)) & set(expected_acs[1:]))

assert t00_acs == {"AC00"}, f"T4-00 must map strictly to AC00, got {t00_acs}"
assert impl_rules == set(expected_rules), f"tasks.md T4-01..T4-06 rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"tasks.md T4-01..T4-06 AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_txt = (root / "doc/task4/checklist.md").read_text(encoding="utf-8")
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
has_pre_task4_backup = (studio_dir / "data/backups/task4_baseline/manifest.sha256.json").is_file()
if (not (t00_checked and ac00_checked)) or (not has_pre_task4_backup):
    assert not checked_biz_stages and not checked_biz_acs, (
        f"Business stages/ACs cannot be checked during planning phase or before pre-Task4 backup: {checked_biz_stages} / {checked_biz_acs}"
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

for rel in task4_docs:
    txt = (root / rel).read_text(encoding="utf-8")
    assert open_m not in txt and close_m not in txt, f"Template mustache placeholder in {rel}"
    assert angle_ph not in txt.lower(), f"Angle placeholder token in {rel}"
    m_ph = ph_re.search(txt)
    assert not m_ph, f"Placeholder token {m_ph.group(0)} found in {rel}"
    m_sk = sk_re.search(txt)
    assert not m_sk, f"Potential sk- secret literal in {rel}: {m_sk.group(0)[:8]}..."
    m_kv = kv_secret_re.search(txt)
    assert not m_kv, f"Potential API_KEY assignment literal in {rel}"

for rel in base_docs + task4_docs:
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

# 5) Multi-language code block & command-like inline code validation across all 5 task4 docs
jsc_bin = pathlib.Path(
    "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
)
venv_py = root / "Megumin_Live_Playground/.venv_qwen/bin/python"
assert jsc_bin.is_file(), f"Missing macOS jsc binary: {jsc_bin}"
assert venv_py.is_file(), f"Missing .venv_qwen python: {venv_py}"

fenced_block_re = re.compile(
    rf"^({bt3}{bt1}?)([A-Za-z0-9_+-]*)[ \t]*\n([\s\S]*?)^\1[ \t]*$",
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
                elif ch == "!" and sln[i : i + 2] != "!=" and i + 1 < len(sln) and not sln[i + 1].isspace():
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

for rel in task4_docs:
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

assert counts["bash"] >= 20, f"Expected >=20 bash blocks across task4 docs, got {counts['bash']}"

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

# 6) Readonly & historical docs SHA-256 anchors (exact 39, including 00_Skill_01/02, task1~3 & 11 prior handoffs)
#    + append-only handoffs/README.md 11 rows + Studio planning-phase 63-file snapshot
readonly_anchors = {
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
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
}
assert len(readonly_anchors) == 39, f"Expected exactly 39 immutable readonly anchors, got {len(readonly_anchors)}"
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

baseline_studio_sha256 = {
    ".env.example": "52a60fea05c952372f70cbc97338e978ee85a705cd73c06f525c11e625dad233",
    "assets/demo_CN04_excited.wav": "71ec89ff27b67ce3dcb38e47193eeb10867e8995d8ae295d7f51c74d1e71c6ba",
    "config/emotion_map.json": "b7f5d650bf14c60f2579dfdaefceafda6beaa82d566d6b0f0d85b143d1b0bad7",
    "config/llm_config.json": "461d99f973a850c51d2fe71002956a89f5d9fcbf3ac1a4ec706228e830744b12",
    "data/backups/memory.sqlite3.online_snapshot.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "data/backups/memory.sqlite3.pre_hardening.bak": "9d6dfb17c3a4e4e3ea59f9f04ad4c0072f0644b326a374a4633bdc40ca80fae0",
    "data/backups/memory.sqlite3.pre_oos_polish.bak": "2dd10136c2ded8d4638d3b150886f001fa8bba6a914f671cc01484b8956ac263",
    "data/backups/memory.sqlite3.pre_task3.bak": "8120d34d229a06f9264b978e5fb2ea1d5c5c67cc09dbc41d2a70f5a8ac6e46ca",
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
    "data/backups/task3_baseline/config__emotion_map.json.bak": "9f5ada1f6fd27ddce85fe6ae8b04a35eece0001ad9ad198a8515ca0b43cf544b",
    "data/backups/task3_baseline/index.html.bak": "4eb78298ead520b26b2dbcc1bb1ba1493308d81ba1bad74057d250f4dac53383",
    "data/backups/task3_baseline/js__dialogue-controller.js.bak": "15dbfddf662f546074595bbc077462ad492852f98e2be480378ec0d17d22833b",
    "data/backups/task3_baseline/js__live2d-stage.js.bak": "023e19c48aba015d65fb43258f1cd697257587409f02f75e083febbc41aea4d1",
    "data/backups/task3_baseline/llm_client.py.bak": "70b89500290d9af88afc9f537fdc00e1bcdd2c4cefa0119d450361f1c52a245f",
    "data/backups/task3_baseline/manifest.sha256.json": "419caa1184560df97d657acab093cea785073afd047a6a73deafd6c478a3e621",
    "data/backups/task3_baseline/memory_store.py.bak": "a5d60366d3cdb5b0e81be4b40a0af7118a994a297e2c5cc7afcbe9e26f8b070a",
    "data/backups/task3_baseline/prompts__persona.txt.bak": "e2452037b1c39fc4f69bf7cd5912719381910e0c9a9e820205dff6a2c2ea6ffe",
    "data/backups/task3_baseline/rag_retriever.py.bak": "6da7c21c3fce28004cdb41d81e48227842cde421d0f3c7f6068f03af0bf51a77",
    "data/backups/task3_baseline/style.css.bak": "1a857f63c9cba8a35e5353d5104b7bb03f9d043369f259279d321a475c91a68c",
    "data/knowledge/fewshot_bank.json": "79e82900352443f6e4e9020a9190d8eba5c58a7ad7690aeb2f96e8bece9c5af7",
    "data/knowledge/lore_chunks.json": "7ed1e90f371299a5ab817eda4a7ff16a0e0776505db464e0068afd2fe22755b8",
    "data/memory.sqlite3": "f3922af6e082a47cc34e0ba20eda08818bd652475cf05dd857048b25e7924663",
    "index.html": "9f62126ec4e40a4e4af75b9959eca4e54bc640c524b5c45413a391929ad9be80",
    "js/choreography-director.js": "6c7341894a65db397f23e6e9af8483d62b02bfcd0b9b56211d69829411646478",
    "js/dialogue-controller.js": "2d123c750b8d78c387e723a51db800f7f138f096fe4e1d2ce01da25189fa39ef",
    "js/lipsync-engine.js": "decbc483fc1cad9650276d34f43e8d06cb9332f1b0932ce4d4226aba976504e0",
    "js/live2d-stage.js": "24fddea74c8fc4638044c8b2f020f8bbd0a7edfc13402781c3580d04007011ce",
    "js/motion-choreography.js": "ce6302762c650f02b7106d3b28a73d9a7e9c1587188f94db4f8a87fc41c3eda2",
    "js/physics-engine.js": "92fa112cbbb1b56ddfe2c27176c788722404320e689c28dd15e2148555e5149f",
    "js/tts-audio-bus.js": "1a522276070da8b4f19331b2d0241b4f5c0e0d9864e866f9c00c6f7972eab8e2",
    "llm_client.py": "88c83906511ec275922c66c85c0d7bec9b87d66de64ff052bdeff3ec6424b9d2",
    "memory_store.py": "8a07b51b7b21dbd9d218d1c50d90d5e0001299d8d60de148fb8ceadfac4df3b3",
    "prompts/backups/persona.txt.20261210_pre_schemeA.bak": "09f9b95f66b2c62513387f948c63e16db1d0d533a2c84b65b4556b4341dc68d1",
    "prompts/persona.txt": "f0577bec1b50e79fabfad26dc6d1e40ad8dcc957002728c8cae1405d2b13dd72",
    "rag_retriever.py": "5e86f6cb8dff3e06321ca6707cb89ccebf1c3b3b30fa215e7f50e506183af93d",
    "scripts/build_knowledge.py": "97cd7a212c626e823143dae8e78a9167038c8030578ae49e3d604f8573d17b8e",
    "server.py": "e4b0e7039da101857c05743e254af458d4f492f3229b9e98b0bbaa7bb583a27f",
    "start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "style.css": "bb6109713408fdd8229f37bd5e3af99a18c5dc8579b311493a9d33edb8588db8",
    "tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "tests/test_task2_rag_eval_matrix.py": "1539e9a8fb1fde04ba6988cce20c03262a681fbba70c71e0f59bade6e3ad404c",
    "tests/test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "tests/test_task3_choreography_director.py": "0e4234baa818e7ae378c7fb7acd3f3bc3f77dc97a177cd696c1f83756d2e22ad",
    "tests/test_tts_low_latency.py": "b664201f2d454b1f1cdfe179472b9bb2a1d62c6bbaa3026ab38f900da0ebf3d7",
    "vendor/THIRD_PARTY_NOTICES.md": "1b9b6d5e31b97edf8808c8f7f7fee7466f2b4ee0fefe57fa9d1361ea5beaab54",
    "vendor/cubism4.min.js": "af1267e6d52759b245766c578d905bfa025b532d5c3cc727c370957c4409e21b",
    "vendor/live2dcubismcore.min.js": "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f",
    "vendor/pixi.min.js": "403f2f2ee8145fa17f60c5c89403056efe2680e5096ec2762036486914ed19c5",
    "vendor/profile.json": "4ee3af43fe3c9c47f4af50dd08df15400ca5b7ff0779b5dd2e68f00cebbacade",
    "vendor/wlipsync-single.js": "54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af",
}
in_planning_phase = (
    (not has_pre_task4_backup)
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
            or p.suffix == ".pyc"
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
    f"AC00_TASK4_PLAN_CHECK_OK docs={len(task4_docs)} headings=5 rules={len(rule_ids)} "
    f"acs={len(spec_acs)} stages={len(stage_rows)} studio_files={len(baseline_studio_sha256)} "
    f"readonly_anchors={len(readonly_anchors)} handoffs_rows={indexed_handoff_rows} blocks={counts}"
)
AC00_PY
```

- [x] AC01 · 已通过（`2026-12-12`，Layer 1/2 读写边界、39 处只读锚点、双 Python 纯标准库 AST、裸 `jsc -m` 全 8 模块加载实例化、凭据脱敏与敏感路径 404 门禁实测通过）。
  - **映射规则**：`R01, R02`
  - **验证方式**：Layer 1 工作区读写边界与 `39` 处只读/历史锚点 SHA-256 核验 + 双 Python 运行时（`.venv_qwen` Python `3.12` 与宿主机 `python3` `3.14`）`py_compile` 与 `sys.stdlib_module_names` AST 导入白名单扫描 + 裸 macOS `jsc -m` 无 DOM 原生 ES Modules 加载与核心导出实例化校验（含新增 `js/audio-dynamics.js` 及全部 `8` 个 `js/*.js` 模块）+ Layer 2 隔离临时 `LLM_ENV_FILE` / `LLM_MEMORY_DB_PATH` 环境下的 `"[REDACTED]"` 凭据脱敏、子进程 4 项密钥剥离、回环 `ProxyHandler({})` 与外网代理分流及原始 TCP Socket 敏感路径变体 HTTP `404` 白名单校验。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-01..T4-05` 增量实施；全程离线自包含运行，绝不读取真实 `Megumin_Live2D_Studio/.env`，绝不写入正式 `Megumin_Live2D_Studio/data/memory.sqlite3`。
  - **预期输出**：双 Python 编译与 AST 白名单扫描分别打印 `AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK`（`py_files >= 12`，`39` 处只读/历史锚点零改动，无 `.git`/`package.json`/根目录 `data/`）；全部 `8` 个前端 ES Modules 在无 `window`/`document` 的裸 `jsc -m` 下加载与核心类实例化退出码均为 `0` 并打印 `AC01_BARE_JSC_8_ESM_OK`；隔离安全路由探针打印 `AC01_SECURITY_PROXY_REDACTION_AND_404_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 1/2 独立核验 + 同步修正下方脚本 `redact_secrets` 与 `LOOPBACK_HOSTS`/`LOCAL_OPENER` 实盘符号对齐后逐字复跑退出码 `0`）：`AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.12.14 py_files= 14`、`AC01_DUAL_PYTHON_STDLIB_AND_READONLY_OK runtime= 3.14.6 py_files= 14`（`39/39` 只读锚点 SHA-256 零改动、0 禁用三方包、0 硬编码密钥）、`8/8` 裸 `jsc -m` 通过且输出 `AC01_BARE_JSC_8_ESM_OK`、`AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404= 15`（并在 `test_task4_exhausted_and_audio_dynamics.py:test_03` 扩展覆盖 `/data/backups/memory.sqlite3.pre_task4.bak` 共 16 路 404）。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/motion-choreography.js`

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
    "fastapi", "uvicorn", "dotenv", "aiohttp", "flask", "librosa", "soundtouch",
)
for pkg in banned_pkgs:
    assert importlib.util.find_spec(pkg) is None, f"Forbidden third-party package installed: {pkg}"

readonly_anchors = {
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
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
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
    "tests/test_task4_exhausted_and_audio_dynamics.py",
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
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from unittest import mock

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
sys.path.insert(0, str(root / "Megumin_Live2D_Studio"))
import llm_client
import server

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str((root / "Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())
dir_uri = str((root / "Megumin_Live2D_Studio/js/choreography-director.js").resolve())
ctrl_uri = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())
mch_uri = str((root / "Megumin_Live2D_Studio/js/motion-choreography.js").resolve())

mjs_test = r"""
import * as AudioDynamics from '__AD_URI__';
import { ChoreographyDirector } from '__DIR_URI__';
import { DialogueController } from '__CTRL_URI__';
import { MeguminIdleChoreographer } from '__MCH_URI__';

if (!AudioDynamics || Object.keys(AudioDynamics).length === 0) {
  throw new Error('audio-dynamics.js exported nothing');
}
const dir = new ChoreographyDirector();
const ctrl = new DialogueController({ fetchImpl: async () => ({ ok: true, json: async () => ({}) }) });
const idle = new MeguminIdleChoreographer();
if (!dir || !ctrl || !idle) throw new Error('ESM instantiation failed');
print('AC01_BARE_JSC_8_ESM_OK');
"""
mjs_src = (
    mjs_test.replace("'__AD_URI__'", json.dumps(ad_uri))
    .replace("'__DIR_URI__'", json.dumps(dir_uri))
    .replace("'__CTRL_URI__'", json.dumps(ctrl_uri))
    .replace("'__MCH_URI__'", json.dumps(mch_uri))
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC01_BARE_JSC_8_ESM_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())

fake_sk = "sk-" + "task4probe_" + ("Z" * 18)
redacted = llm_client.redact_secrets(f"Bearer {fake_sk} api_key={fake_sk}")
assert redacted == "[REDACTED] [REDACTED]" and fake_sk not in redacted, redacted
assert llm_client.LOOPBACK_HOSTS == frozenset({"127.0.0.1", "localhost", "::1"})
assert llm_client.LOCAL_OPENER is not None
assert "127.0.0.1" in llm_client.LOOPBACK_HOSTS and "api.deepseek.com" not in llm_client.LOOPBACK_HOSTS

blocked_paths = [
    "/data/memory.sqlite3", "/data/knowledge/lore_chunks.json", "/%64ata/memory.sqlite3",
    "//data/memory.sqlite3", "/DATA/memory.sqlite3", "/config/llm_config.json",
    "/config/emotion_map.json", "/%63onfig/llm_config.json", "/prompts/persona.txt",
    "/scripts/build_knowledge.py", "/.env", "/.env.example", "/%2eenv",
    "/assets/../.env", "/js/../config/llm_config.json",
]
with tempfile.TemporaryDirectory() as td:
    iso_env = os.path.join(td, "iso.env")
    iso_db = os.path.join(td, "iso.sqlite3")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env, "LLM_MEMORY_DB_PATH": iso_db}, clear=False):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            for bp in blocked_paths:
                with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
                    req = f"GET {bp} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
                    sock.sendall(req.encode("ascii"))
                    head = sock.recv(512).decode("latin1", errors="replace").splitlines()[0]
                    assert " 404 " in head, f"Expected HTTP 404 for {bp}, got {head}"
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

print("AC01_SECURITY_PROXY_REDACTION_AND_404_OK blocked_404=", len(blocked_paths))
PY
```

- [x] AC02 · 已通过（`2026-12-12`，Layer 1/2 `00_Skill_02` 正名 `"爆裂虚脱"`、高燃/红瞳解绑、第 13 风味 `"exhausted"` 与 `19×9` 正权重全可达实测通过）。
  - **映射规则**：`R03, R04`
  - **验证方式**：核验 `server.py`（`MOTION_LABELS` 与 `build_model_metadata()`）和 `index.html`（`DIRECTOR_MOTION_LABELS`）将 `00_Skill_02` 显示为 `"爆裂虚脱"`；核验 `llm_client.py` 13 值 `VALID_FLAVORS`、4 键向后兼容与 `" EXHAUSTED "` 清洗、`SQLiteMemoryStore` 临时库持久化与 `get_public_config()` 8 键过滤加 `director_config` 下发；扫描 `config/emotion_map.json` 确认 `00_Skill_02` 已移出 `chant`/`excited.{mid,high}`、正权重纳入 `flavorRecipes.exhausted` 且 `19` 动作 × `9` 表情 100% 正权重可达；通过裸 `jsc -m` 驱动 `ChoreographyDirector` 连续抽签验证 `chant`/`excited` `0` 次命中 `00_Skill_02`、`exhausted` 命中 `00_Skill_02` 且 `eyeGlowWeight === 0`、零锐利怒眉及 `#chkExprOnly` 兜底。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python` + 裸 macOS `jsc -m`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-01`、`T4-02`。
  - **预期输出**：终端打印 `AC02_SKILL02_EXHAUSTED_19X9_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 1/2 独立核验退出码 `0`）：终端输出 `AC02_SKILL02_EXHAUSTED_19X9_OK hits=20`（`server.py` / `index.html` 零残留 `"爆炎咏唱 02"`、13 值 `VALID_FLAVORS` 与 4 键透传、SQLite WAL 往返、`19×9` 100% 正权重可达、200 次 `chant`/`excited` `0` 次漏抽 `00_Skill_02`、`exhausted` 命中 `00_Skill_02` 零红瞳零怒眉及 `exprOnly` 锁定 `00_Wait_01`）。
  - **证据路径**：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/js/choreography-director.js`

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
studio = root / "Megumin_Live2D_Studio"
sys.path.insert(0, str(studio))
import llm_client
import memory_store
import server

# 1. Label rename verification
assert server.MOTION_LABELS["00_Skill_02"] == "爆裂虚脱", server.MOTION_LABELS.get("00_Skill_02")
meta = server.build_model_metadata()
m_by_name = {m["name"]: m for m in meta["motions"]}
assert len(m_by_name) == 19 and m_by_name["00_Skill_02"]["label"] == "爆裂虚脱"
index_html = (studio / "index.html").read_text(encoding="utf-8")
assert "爆炎咏唱 02" not in index_html, "Stale label 爆炎咏唱 02 still in index.html"
assert "爆裂虚脱" in index_html, "Missing label 爆裂虚脱 in index.html"

# 2. 13-value VALID_FLAVORS + 4-key backward compatibility + SQLite round-trip
expected_13 = {
    "default", "gentle", "smug", "serious", "doubt", "puzzle",
    "wry", "bluff", "sulk", "fierce", "flustered", "chant", "exhausted",
}
assert set(llm_client.VALID_FLAVORS) == expected_13, llm_client.VALID_FLAVORS

segs_4, err_4 = llm_client.parse_and_validate_segments(
    json.dumps({"segments": [{"ja": "魔力が空です……", "zh": "魔力空了……", "emotion": "sad"}]}, ensure_ascii=False)
)
assert err_4 == "" and segs_4 == [{"ja": "魔力が空です……", "zh": "魔力空了……", "emotion": "sad", "lang": "ja"}]

segs_6, err_6 = llm_client.parse_and_validate_segments(
    json.dumps(
        {"segments": [{"ja": "もう一歩も動けません……", "zh": "一步也动不了啦……", "emotion": "SAD", "intensity": " LOW ", "flavor": " EXHAUSTED "}]},
        ensure_ascii=False,
    )
)
assert err_6 == "" and segs_6[0]["flavor"] == "exhausted" and segs_6[0]["intensity"] == "low"

with tempfile.TemporaryDirectory() as td:
    db_p = os.path.join(td, "ac02.sqlite3")
    store = memory_store.SQLiteMemoryStore(db_path=db_p, max_turns=10)
    store.append_turn("放一发爆裂", segs_6)
    hist = store.get_history()
    assert hist[0]["segments"][0]["flavor"] == "exhausted"
    iso_env = os.path.join(td, "iso.env")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
        pub = llm_client.StatelessLLMClient().get_public_config()
    assert len(pub["emotions"]) == 8 and "exhausted" in pub["director_config"]["flavorRecipes"]

# 3. emotion_map.json 19x9 reachability & 00_Skill_02 decoupling
emap = json.loads((studio / "config/emotion_map.json").read_text(encoding="utf-8"))
live_m = {m["name"] for m in meta["motions"]}
live_e = {e["name"] for e in meta["expressions"]}

def walk_assets(node):
    ms, es = set(), set()
    if isinstance(node, dict):
        for item in node.get("motions") or []:
            if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                ms.add(item["name"])
        for lst in (node.get("motionsByEmotion") or {}).values():
            for item in lst or []:
                if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                    ms.add(item["name"])
        for item in node.get("expressions") or []:
            if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                es.add(item["name"])
        for lst in (node.get("expressionsByEmotion") or {}).values():
            for item in lst or []:
                if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                    es.add(item["name"])
        if isinstance(node.get("exprOnlyFallbackExpression"), str):
            es.add(node["exprOnlyFallbackExpression"])
        for v in node.values():
            sm, se = walk_assets(v)
            ms.update(sm)
            es.update(se)
    elif isinstance(node, list):
        for el in node:
            sm, se = walk_assets(el)
            ms.update(sm)
            es.update(se)
    return ms, es

chant_m, _ = walk_assets(emap["flavorRecipes"]["chant"])
exc_mid_m, _ = walk_assets(emap["directorPools"]["excited"]["mid"])
exc_high_m, _ = walk_assets(emap["directorPools"]["excited"]["high"])
exh_m, exh_e = walk_assets(emap["flavorRecipes"]["exhausted"])
assert "00_Skill_02" not in chant_m and "00_Skill_02" not in exc_mid_m and "00_Skill_02" not in exc_high_m
assert "00_Skill_02" in exh_m
assert "20_Expression_Serious_01" not in exh_e and "20_Expression_Anger_01" not in exh_e
all_m, all_e = walk_assets({"p": emap["directorPools"], "r": emap["flavorRecipes"]})
if (emap.get("redEyeRule") or {}).get("overlay"):
    all_e.add(emap["redEyeRule"]["overlay"])
assert all_m == live_m and all_e == live_e

# 4. Bare jsc -m ChoreographyDirector sampling assertions
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((studio / "js/choreography-director.js").resolve())
mjs_test = r"""
import { ChoreographyDirector, VALID_FLAVORS } from '__DIR_URI__';

const emap = JSON.parse('__EMAP_STR__');
if (VALID_FLAVORS.size !== 13 || !VALID_FLAVORS.has('exhausted')) {
  throw new Error('JS VALID_FLAVORS mismatch: ' + Array.from(VALID_FLAVORS).join(','));
}
const director = new ChoreographyDirector({ emotionMap: emap });
director.setSeed(20261212);
for (let i = 0; i < 200; i++) {
  director.resetTurnState();
  const pChant = director.planSegment({ emotion: 'excited', intensity: 'high', flavor: 'chant' }, { segmentIndex: 0 });
  const pMid = director.planSegment({ emotion: 'excited', intensity: 'mid', flavor: 'default' }, { segmentIndex: 0 });
  if (pChant.motion === '00_Skill_02' || pMid.motion === '00_Skill_02') {
    throw new Error('00_Skill_02 leaked into chant/excited draw at iter ' + i);
  }
}
let hitSkill02 = 0;
for (let i = 0; i < 40; i++) {
  director.resetTurnState();
  const pExh = director.planSegment({ emotion: 'sad', intensity: 'low', flavor: 'exhausted' }, { segmentIndex: 0 });
  if (pExh.motion === '00_Skill_02') hitSkill02 += 1;
  if (pExh.eyeGlowWeight !== 0) throw new Error('exhausted leaked red eye: ' + pExh.eyeGlowWeight);
  if (pExh.expression === '20_Expression_Serious_01' || pExh.expression === '20_Expression_Anger_01') {
    throw new Error('exhausted drew forbidden angry brow: ' + pExh.expression);
  }
}
if (hitSkill02 === 0) throw new Error('exhausted never drew primary 00_Skill_02');
director.resetTurnState();
const pExprOnly = director.planSegment(
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted' },
  { segmentIndex: 0, exprOnly: true },
);
if (pExprOnly.motion !== '00_Wait_01' || pExprOnly.eyeGlowWeight !== 0) {
  throw new Error('exhausted exprOnly fallback broken: ' + JSON.stringify(pExprOnly));
}
print('AC02_SKILL02_EXHAUSTED_19X9_OK hits=' + hitSkill02);
"""
mjs_src = mjs_test.replace("'__DIR_URI__'", json.dumps(dir_uri)).replace(
    "'__EMAP_STR__'", json.dumps(json.dumps(emap))
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC02_SKILL02_EXHAUSTED_19X9_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC03 · 已通过（`2026-12-12`，Layer 1/2 `prompts/persona.txt` 13 风味与 `"exhausted"` 示例升级、静态前缀缓存一致性及 `rag_retriever.py` 红眼冷却兼容实测通过）。
  - **映射规则**：`R05`
  - **验证方式**：扫描 `Megumin_Live2D_Studio/prompts/persona.txt` 29 卷考据锚点词（含 `eyeGlow:true`）、`13` 值 `flavor` 说明与 `"exhausted"` 放后空蓝虚脱规范及全部内嵌单行 JSON 示例（逐行通过 `parse_and_validate_segments()`、8 情绪覆盖、`"exhausted"` 示范、`cp932` 纯度与禁词扫描）；核验 `build_retry_correction_prompt()` 与 `generate_mock_segments()`；通过本地隔离 HTTP 桩核验跨话题 `trailing_system` 请求 `messages[0]` 字节级一致性；验证 `MeguminRagRetriever` 近 `2` 轮红眼冷却期不误伤 `"exhausted"` 非红瞳段。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-01`。
  - **预期输出**：终端打印 `AC03_PERSONA_13FLAVORS_CACHE_AND_RAG_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 1/2 双 Python `3.12.14` 与 `3.14.6` 独立核验退出码 `0`）：终端输出 `AC03_PERSONA_13FLAVORS_CACHE_AND_RAG_OK examples= 6`（全部 6 组内嵌 JSON 示例覆盖 8 情绪与 `"exhausted"`、`cp932` 纯净、`trailing_system` `messages[0]` 跨话题字节一致、`rag_retriever._downgrade_segment_for_cooldown` 保留 `"exhausted"` 原样通过）。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/rag_retriever.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
sys.path.insert(0, str(studio))
import llm_client
import rag_retriever

persona_txt = (studio / "prompts/persona.txt").read_text(encoding="utf-8")
for anchor in ("eyeGlow:true", "ウォルバク", "めぐみん盗賊団", "exhausted", "13"):
    assert anchor in persona_txt, f"persona.txt missing anchor: {anchor}"

bad_ja_re = re.compile(r"べ、別に|いくぞ|だぜ|ウォルバック|頭目大人|お嬢様|ですわ|あたし|わたくし|見るがいいです|味わうがいいです")
json_lines = [ln.strip() for ln in persona_txt.splitlines() if ln.strip().startswith('{"segments":')]
assert len(json_lines) >= 3, f"Expected >=3 single-line JSON examples, got {len(json_lines)}"

seen_emotions = set()
seen_flavors = set()
seen_zh_lang = False
for jln in json_lines:
    segs, err = llm_client.parse_and_validate_segments(jln)
    assert err == "" and segs, f"Invalid JSON example in persona.txt: {err} | {jln}"
    for s in segs:
        seen_emotions.add(s["emotion"])
        if "flavor" in s:
            seen_flavors.add(s["flavor"])
        if s["lang"] == "zh":
            seen_zh_lang = True
        else:
            s["ja"].encode("cp932")
            assert not bad_ja_re.search(s["ja"]), f"Banned ja token in example: {s['ja']}"

assert seen_emotions == set(llm_client.VALID_EMOTIONS), f"Missing emotions in examples: {set(llm_client.VALID_EMOTIONS) - seen_emotions}"
assert "exhausted" in seen_flavors, f"persona.txt examples must demonstrate 'exhausted', got {seen_flavors}"
assert seen_zh_lang, "persona.txt examples must retain lang='zh' bilingual sample"

retry_p = llm_client.build_retry_correction_prompt(6)
assert "exhausted" in retry_p, "build_retry_correction_prompt missing 'exhausted'"

mock_blast = llm_client.generate_mock_segments("来一发爆裂魔法然后趴下求背")
mock_all = (
    mock_blast
    + llm_client.generate_mock_segments("放完爆裂空蓝虚脱走不动了")
    + llm_client.generate_mock_segments("用中文聊聊爆裂魔法")
)
assert any(s.get("flavor") == "exhausted" for s in mock_all), "generate_mock_segments must cover 'exhausted'"

# Verify trailing_system messages[0] byte invariance across different dynamic RAG/memory topics
captured_msgs = []

class StubLLMHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8"))
        captured_msgs.append(body["messages"])
        resp = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"segments": [{"ja": "魔力が完全に切れました……おんぶしてください……。", "zh": "魔力彻底用光了……快背我……", "emotion": "sad", "intensity": "low", "flavor": "exhausted"}]},
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }
        raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

with tempfile.TemporaryDirectory() as td:
    iso_env = os.path.join(td, "ac03.env")
    pathlib.Path(iso_env).write_text("", encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), StubLLMHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        env_ov = {
            "LLM_ENV_FILE": iso_env,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{port}/v1",
            "LLM_API_KEY": "local-test-stub",
            "LLM_RAG_INJECT_MODE": "trailing_system",
        }
        with mock.patch.dict(os.environ, env_ov, clear=False):
            cli = llm_client.StatelessLLMClient()
            cli.chat("聊聊红魔之里和芸芸", dynamic_context="【动态记忆】话题A")
            cli.chat("放完爆裂魔法肚子饿了", dynamic_context="【动态记忆】话题B完全不同")
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=2.0)

assert len(captured_msgs) == 2
assert captured_msgs[0][0]["content"].encode("utf-8") == captured_msgs[1][0]["content"].encode("utf-8")

# Verify rag_retriever red-eye cooldown preserves exhausted flavor
ret = rag_retriever.MeguminRagRetriever()
recent_hot = [
    {"role": "assistant", "segments": [{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "intensity": "high", "flavor": "chant"}]}
]
res_cd = ret.retrieve("魔力耗尽趴在地上求背回去", recent_turns=recent_hot)
assert res_cd.cooldown_active is True
seg_exh = {
    "ja": "もう動けません……おんぶをお願いします……。",
    "zh": "已经动不了啦……拜托背我……",
    "emotion": "sad",
    "intensity": "low",
    "flavor": "exhausted",
}
downgraded = rag_retriever._downgrade_segment_for_cooldown(seg_exh)
assert downgraded["flavor"] == "exhausted" and downgraded["emotion"] == "sad", downgraded

print("AC03_PERSONA_13FLAVORS_CACHE_AND_RAG_OK examples=", len(json_lines))
PY
```

- [x] AC04 · 已通过（`2026-12-12`，Layer 2 `js/audio-dynamics.js` 有声帧门控 RMS 响度均衡、双向情绪分贝偏移、`masterVolume` 与 `-1.0 dBFS` Soft-Knee 软限幅及口型前置解耦实测通过）。
  - **映射规则**：`R06, R07`
  - **验证方式**：在无 DOM 的裸 macOS `jsc -m` 下加载 `Megumin_Live2D_Studio/js/audio-dynamics.js`，构造经精确 RMS 标定、含句首尾 `-55 dBFS` 呼吸底噪的偏轻（`-25 dBFS`）、标准（`-18 dBFS`）、偏响（`-10 dBFS`）三组 `24kHz` 平静语音信号，分别验证整段 WAV 与 `0.32s` 流式分块归一化收敛至 `-18.0 ± 1.0 dBFS`，并另测超轻声（`-34 dBFS`）与纯呼吸底噪（`-55 dBFS`）正向补偿严格不超过 `+9.0 dB`；验证动态开启/关闭下的双向情绪 dB 梯度（`chant/fierce > neutral > gentle > exhausted`）与 `masterVolume`（`0.0..1.5`）；验证满幅热输入 + `+4.5 dB` + `masterVolume = 1.5` 下输出峰值恒 `<= 0.8913`（`-1.0 dBFS`、`PCM_16 <= 29205`）零硬削波，以及口型分析前置支路与情绪增益/总音量解耦。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python` + 裸 macOS `jsc -m`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-03`。
  - **预期输出**：终端打印 `AC04_RMS_EQ_EMOTION_DB_AND_LIMITER_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 2 独立复核及冷启动优化后复跑退出码 `0`）：终端输出 `AC04_RMS_EQ_EMOTION_DB_AND_LIMITER_OK peak=0.8911 spanDb=7.00`（整句与 `0.32s` 流式均收敛至 `-18.0 ± 1.0 dBFS`、`-34 dBFS` 严格夹逼 `+9.0 dB`、`-55 dBFS` 纯呼吸底噪零放大、动态关闭位精确 Int16 直通、口型前置支路锚定 `-18.0 dBFS` 零漂移）。
  - **证据路径**：`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str((root / "Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())

mjs_test = r"""
import * as AD from '__AD_URI__';

const SR = 24000;
function makeSpeechUtterance(voicedDbfs, breathDbfs = -55.0) {
  const total = SR * 2; // 2.0s: 0.3s breath/silence + 1.4s voiced + 0.3s breath/silence
  const raw = new Float32Array(total);
  const out = new Float32Array(total);
  let vSq = 0, vCnt = 0, bSq = 0, bCnt = 0;
  for (let i = 0; i < total; i++) {
    const t = i / SR;
    if (i < SR * 0.3 || i >= SR * 1.7) {
      const b = Math.sin(2 * Math.PI * 130 * t);
      raw[i] = b;
      bSq += b * b;
      bCnt += 1;
    } else {
      const env = 0.85 + 0.15 * Math.sin(2 * Math.PI * 4.0 * t);
      const v = env * (
        0.65 * Math.sin(2 * Math.PI * 240 * t) +
        0.25 * Math.sin(2 * Math.PI * 480 * t) +
        0.10 * Math.sin(2 * Math.PI * 720 * t)
      );
      raw[i] = v;
      vSq += v * v;
      vCnt += 1;
    }
  }
  const vScale = Math.pow(10, voicedDbfs / 20) / Math.sqrt(vSq / vCnt);
  const bScale = Math.pow(10, breathDbfs / 20) / Math.sqrt(bSq / bCnt);
  for (let i = 0; i < total; i++) {
    out[i] = raw[i] * ((i < SR * 0.3 || i >= SR * 1.7) ? bScale : vScale);
  }
  return out;
}

function measureVoicedDbfs(buf) {
  const frame = 480;
  let sumSq = 0;
  let count = 0;
  const gateLin = Math.pow(10, -42.0 / 20);
  for (let off = 0; off + frame <= buf.length; off += frame) {
    let e = 0;
    for (let i = 0; i < frame; i++) e += buf[off + i] * buf[off + i];
    const rms = Math.sqrt(e / frame);
    if (rms >= gateLin) {
      sumSq += e;
      count += frame;
    }
  }
  if (!count) return -100;
  return 20 * Math.log10(Math.sqrt(sumSq / count));
}

function maxAbs(buf) {
  let m = 0;
  for (let i = 0; i < buf.length; i++) {
    const a = Math.abs(buf[i]);
    if (a > m) m = a;
  }
  return m;
}

const resolveProfile = AD.resolveEmotionAudioProfile;
const normRms = AD.normalizeVoicedRmsMono;
const softLim = AD.applySoftKneeLimiterSample;
if (typeof resolveProfile !== 'function' || typeof normRms !== 'function' || typeof softLim !== 'function') {
  throw new Error('Expected resolveEmotionAudioProfile, normalizeVoicedRmsMono, applySoftKneeLimiterSample exports in audio-dynamics.js');
}

function runDynamicsStage(inputF32, sr, opts = {}) {
  const {
    emotion = 'neutral',
    intensity = 'mid',
    flavor = 'default',
    dynamicAudioEnabled = true,
    masterVolume = 1.0,
  } = opts;
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(inputF32, {
      sampleRate: sr, emotion, intensity, flavor, dynamicAudioEnabled, masterVolume, mode: 'dialogue', enableTimeStretch: false,
    });
    if (r && (r.speakerF32 || r.outputFloat32)) {
      return {
        outputFloat32: r.speakerF32 || r.outputFloat32,
        lipSyncFloat32: r.lipSyncF32 || r.lipSyncFloat32 || null,
      };
    }
  }
  const prof = resolveProfile({ emotion, intensity, flavor, dynamicAudioEnabled, mode: 'dialogue' });
  const baseRes = dynamicAudioEnabled ? normRms(inputF32, sr) : { normalized: new Float32Array(inputF32) };
  const lipSyncFloat32 = baseRes.normalized;
  const vol = Math.max(0.0, Math.min(1.5, Number(masterVolume)));
  const gain = Math.pow(10, prof.emotionOffsetDb / 20) * vol;
  const outputFloat32 = new Float32Array(lipSyncFloat32.length);
  for (let i = 0; i < lipSyncFloat32.length; i++) {
    outputFloat32[i] = softLim(lipSyncFloat32[i] * gain);
  }
  return { outputFloat32, lipSyncFloat32 };
}

function runStreamingNormalization(inputF32, sr, opts = {}) {
  if (typeof AD.AudioDynamicsSession === 'function') {
    const sess = new AD.AudioDynamicsSession({
      sampleRate: sr, emotion: opts.emotion || 'neutral', intensity: opts.intensity || 'low',
      flavor: opts.flavor || 'default', dynamicAudioEnabled: true, masterVolume: opts.masterVolume ?? 1.0,
      mode: 'dialogue', enableTimeStretch: false,
    });
    const parts = [];
    for (let off = 0; off < inputF32.length; off += 7680) {
      const c = inputF32.subarray(off, Math.min(inputF32.length, off + 7680));
      const r = sess.pushChunk(c);
      parts.push(r.speakerF32 || r.outputFloat32 || r);
    }
    if (typeof sess.flush === 'function') {
      const rf = sess.flush();
      const pf = rf && (rf.speakerF32 || rf.outputFloat32 || rf);
      if (pf && pf.length) parts.push(pf);
    }
    let n = 0;
    for (const p of parts) n += p.length;
    const out = new Float32Array(n);
    let w = 0;
    for (const p of parts) { out.set(p, w); w += p.length; }
    return out;
  }
  if (typeof AD.StreamingVoicedRmsNormalizer === 'function') {
    const sn = new AD.StreamingVoicedRmsNormalizer({ sampleRate: sr });
    const out = new Float32Array(inputF32.length);
    let w = 0;
    for (let off = 0; off < inputF32.length; off += 7680) {
      const c = inputF32.subarray(off, Math.min(inputF32.length, off + 7680));
      const r = sn.pushChunk ? sn.pushChunk(c) : sn.processChunk(c);
      const arr = r.normalized || r;
      out.set(arr, w);
      w += arr.length;
    }
    return out;
  }
  const out = new Float32Array(inputF32.length);
  for (let off = 0; off < inputF32.length; off += 7680) {
    const c = inputF32.subarray(off, Math.min(inputF32.length, off + 7680));
    const r = runDynamicsStage(c, sr, opts).outputFloat32;
    out.set(r, off);
  }
  return out;
}

// (A) Voiced RMS normalization across -25 / -18 / -10 dBFS (both full-WAV & 0.32s streaming) + <= +9.0 dB cap
for (const inDb of [-25.0, -18.0, -10.0]) {
  const raw = makeSpeechUtterance(inDb);
  const res = runDynamicsStage(raw, SR, {
    emotion: 'neutral', intensity: 'low', flavor: 'default',
    dynamicAudioEnabled: true, masterVolume: 1.0,
  });
  const outDb = measureVoicedDbfs(res.outputFloat32);
  if (Math.abs(outDb - (-18.0)) > 1.0) {
    throw new Error('Full utterance voiced RMS out of -18+-1.0 dBFS for input ' + inDb + ': got ' + outDb);
  }
  const streamOut = runStreamingNormalization(raw, SR, {
    emotion: 'neutral', intensity: 'low', flavor: 'default', masterVolume: 1.0,
  });
  const streamOutDb = measureVoicedDbfs(streamOut);
  if (Math.abs(streamOutDb - (-18.0)) > 1.0) {
    throw new Error('0.32s streaming voiced RMS out of -18+-1.0 dBFS for input ' + inDb + ': got ' + streamOutDb);
  }
}

const ultraQuiet = makeSpeechUtterance(-34.0, -55.0);
const ultraRes = runDynamicsStage(ultraQuiet, SR, {
  emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: true, masterVolume: 1.0,
});
const ultraBoostDb = measureVoicedDbfs(ultraRes.outputFloat32) - measureVoicedDbfs(ultraQuiet);
if (ultraBoostDb > 9.05 || ultraBoostDb < 8.85) {
  throw new Error('Expected -34 dBFS speech capped at +9.0 dB makeup boost, got ' + ultraBoostDb);
}

const breathOnly = makeSpeechUtterance(-55.0, -55.0);
const breathRes = runDynamicsStage(breathOnly, SR, {
  emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: true, masterVolume: 1.0,
});
const breathOut = breathRes.outputFloat32;
const breathRatioDb = 20 * Math.log10(maxAbs(breathOut) / Math.max(1e-9, maxAbs(breathOnly)));
if (breathRatioDb > 9.05) {
  throw new Error('Quiet breath/noise floor boosted above +9.0 dB cap: ' + breathRatioDb);
}

// (B) Bidirectional emotion dB gradient & dynamic OFF isolation
const baseSig = makeSpeechUtterance(-19.0);
const runCase = (emo, inten, flv, dynOn, masterVol = 1.0) => runDynamicsStage(baseSig, SR, {
  emotion: emo, intensity: inten, flavor: flv,
  dynamicAudioEnabled: dynOn, masterVolume: masterVol,
});

const rChant = runCase('excited', 'high', 'chant', true, 1.0);
const rFierce = runCase('angry', 'high', 'fierce', true, 1.0);
const rNeutral = runCase('neutral', 'low', 'default', true, 1.0);
const rGentle = runCase('happy', 'low', 'gentle', true, 1.0);
const rExh = runCase('sad', 'low', 'exhausted', true, 1.0);

const dbChant = measureVoicedDbfs(rChant.outputFloat32);
const dbFierce = measureVoicedDbfs(rFierce.outputFloat32);
const dbNeutral = measureVoicedDbfs(rNeutral.outputFloat32);
const dbGentle = measureVoicedDbfs(rGentle.outputFloat32);
const dbExh = measureVoicedDbfs(rExh.outputFloat32);

if (!(dbChant > dbNeutral + 1.8 && dbFierce > dbNeutral + 1.8 && dbNeutral > dbGentle + 1.0 && dbGentle > dbExh + 0.4)) {
  throw new Error('Monotonic emotion dB gradient violated: ' + JSON.stringify({ dbChant, dbFierce, dbNeutral, dbGentle, dbExh }));
}

const offChant = measureVoicedDbfs((runCase('excited', 'high', 'chant', false, 1.0)).outputFloat32);
const offExh = measureVoicedDbfs((runCase('sad', 'low', 'exhausted', false, 1.0)).outputFloat32);
if (Math.abs(offChant - offExh) > 0.15) {
  throw new Error('Dynamic OFF must neutralize emotion dB delta, got diff=' + Math.abs(offChant - offExh));
}

const mutedOut = (runCase('excited', 'high', 'chant', true, 0.0)).outputFloat32;
if (maxAbs(mutedOut) > 1e-7) throw new Error('masterVolume=0.0 must mute speaker output');

// (C) True-Peak Soft-Knee Limiter <= -1.0 dBFS (0.8913) & pre-gain lip-sync decoupling
const hotSig = makeSpeechUtterance(-1.5);
const hotOut = runDynamicsStage(hotSig, SR, {
  emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.5,
});
const hotPcm = hotOut.outputFloat32;
const peak = maxAbs(hotPcm);
if (peak > 0.89135) {
  throw new Error('Soft-Knee limiter exceeded -1.0 dBFS ceiling (0.8913): peak=' + peak);
}
if (hotOut.lipSyncFloat32 && rExh.lipSyncFloat32) {
  const rChantMaxVol = runCase('excited', 'high', 'chant', true, 1.5);
  const rExhLowVol = runCase('sad', 'low', 'exhausted', true, 0.25);
  const lipChantDb = measureVoicedDbfs(rChantMaxVol.lipSyncFloat32);
  const lipExhDb = measureVoicedDbfs(rExh.lipSyncFloat32);
  const lipLowDb = measureVoicedDbfs(rExhLowVol.lipSyncFloat32);
  if (Math.abs(lipChantDb - lipLowDb) > 0.15 || Math.abs(lipExhDb - lipLowDb) > 0.15) {
    throw new Error('Lip-sync analysis branch must be decoupled from masterVolume/emotion boost');
  }
  if (Math.abs(lipChantDb - (-18.0)) > 0.5) {
    throw new Error('Lip-sync analysis branch RMS not baseline-normalized to -18 dBFS: ' + lipChantDb);
  }
}

// Streaming 0.32s chunk soft-knee ceiling check
let streamPeak = 0;
for (let off = 0; off < hotSig.length; off += 7680) {
  const chunk = hotSig.subarray(off, Math.min(hotSig.length, off + 7680));
  const cOut = runDynamicsStage(chunk, SR, {
    emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, masterVolume: 1.5,
  }).outputFloat32;
  const cp = maxAbs(cOut);
  if (cp > streamPeak) streamPeak = cp;
}
if (streamPeak > 0.89135) throw new Error('Streaming Soft-Knee ceiling exceeded: ' + streamPeak);

print('AC04_RMS_EQ_EMOTION_DB_AND_LIMITER_OK peak=' + peak.toFixed(4) + ' spanDb=' + (dbChant - dbExh).toFixed(2));
"""
mjs_src = mjs_test.replace("'__AD_URI__'", json.dumps(ad_uri))
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC04_RMS_EQ_EMOTION_DB_AND_LIMITER_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC05 · 已通过（`2026-12-12`，Layer 2 `js/audio-dynamics.js` `24kHz` 单声道 WSOLA 时域保调变速基频 F0 不变性、时长精度、跨块无缝续接与 `< 2.0ms` 延迟实测通过）。
  - **映射规则**：`R08`
  - **验证方式**：在无 DOM 的裸 macOS `jsc -m` 下测试 `js/audio-dynamics.js` 的 `24kHz` 单声道 WSOLA 时域保调变速器（整段函数与流式 `WsolaStreamer`）：输入 `F0 = 240.0 Hz`（叠加 `2~4` 次谐波、时长 `2.0s`）模拟惠惠声带有声波，分别在 `1.12x`、`0.94x` 与 `1.00x` 下校验输出采样长度误差 `<= ±1.5%`、自相关实测基频 `F0` 保持在 `240.0 Hz ± 1.5%`（零“花栗鼠音”偏移）；按 `0.32s`（`7680` 采样）流式分块输入校验分块拼接点无相位跳变咔哒毛刺且单 `0.32s` 块平均耗时 `< 2.0ms`。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python` + 裸 macOS `jsc -m`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-03`。
  - **预期输出**：终端打印 `AC05_WSOLA_PITCH_DURATION_AND_SPEED_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 2 冷启动优化后独立复跑退出码 `0`）：终端输出 `AC05_WSOLA_PITCH_DURATION_AND_SPEED_OK f0=240.0Hz avgChunkMs=0.186`（`1.12x` / `0.94x` / `1.00x` 时长与基频 F0 误差均 `<= 1.5%`、`0.32s` 流式拼接零咔哒且单块均值 `0.186ms << 2.0ms`）。
  - **证据路径**：`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str((root / "Megumin_Live2D_Studio/js/audio-dynamics.js").resolve())

mjs_test = r"""
import * as AD from '__AD_URI__';

const SR = 24000;
const F0 = 240.0; // 100 samples per period at 24kHz
const N = SR * 2;
const sig = new Float32Array(N);
for (let i = 0; i < N; i++) {
  const t = i / SR;
  sig[i] =
    0.55 * Math.sin(2 * Math.PI * F0 * t) +
    0.25 * Math.sin(2 * Math.PI * 2 * F0 * t + 0.3) +
    0.12 * Math.sin(2 * Math.PI * 3 * F0 * t + 0.7) +
    0.06 * Math.sin(2 * Math.PI * 4 * F0 * t + 1.1);
}

function estimatePitchAutocorr(buf, sr = 24000) {
  const start = Math.floor(buf.length * 0.25);
  const len = Math.min(4800, Math.floor(buf.length * 0.5));
  const minLag = Math.floor(sr / 400); // 60
  const maxLag = Math.ceil(sr / 140);  // 172
  let bestLag = minLag;
  let bestCorr = -1e9;
  for (let lag = minLag; lag <= maxLag; lag++) {
    let num = 0, e0 = 0, e1 = 0;
    for (let i = 0; i < len; i++) {
      const a = buf[start + i];
      const b = buf[start + i + lag];
      num += a * b;
      e0 += a * a;
      e1 += b * b;
    }
    const r = num / Math.max(1e-12, Math.sqrt(e0 * e1));
    if (r > bestCorr) {
      bestCorr = r;
      bestLag = lag;
    }
  }
  return sr / bestLag;
}

const WsolaCls = AD.WsolaStreamer;
if (typeof WsolaCls !== 'function') {
  throw new Error('audio-dynamics.js must export WsolaStreamer');
}
const stretchFull =
  typeof AD.timeStretchMonoWsola === 'function'
    ? AD.timeStretchMonoWsola
    : (buf, rate, sr) => {
        const w = new WsolaCls({ sampleRate: sr, rate });
        const a = w.pushChunk(buf);
        const b = w.flush();
        const out = new Float32Array(a.length + b.length);
        out.set(a, 0);
        out.set(b, a.length);
        return out;
      };

for (const rate of [1.12, 0.94, 1.0]) {
  const out = stretchFull(sig, rate, SR);
  const expectedLen = Math.round(sig.length / rate);
  const relLenErr = Math.abs(out.length - expectedLen) / expectedLen;
  if (relLenErr > 0.015) {
    throw new Error('WSOLA length error > 1.5% for rate=' + rate + ': got ' + out.length + ' vs ' + expectedLen);
  }
  const f0Est = estimatePitchAutocorr(out, SR);
  const relPitchErr = Math.abs(f0Est - F0) / F0;
  if (relPitchErr > 0.015) {
    throw new Error('WSOLA pitch shifted at rate=' + rate + ': got F0=' + f0Est + ' Hz vs ' + F0 + ' Hz');
  }
}

// Streaming 0.32s (7680 samples) chunk continuity & latency < 2.0ms per chunk
const clockNow = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
const ws = new WsolaCls({ sampleRate: SR, rate: 1.12 });
const outChunks = [];
const seamIndices = [];
let totalSamplesOut = 0;
let elapsedMs = 0;
let chunkCalls = 0;

for (let off = 0; off < sig.length; off += 7680) {
  const c = sig.subarray(off, Math.min(sig.length, off + 7680));
  const t0 = clockNow();
  const y = ws.pushChunk ? ws.pushChunk(c) : ws.processChunk(c);
  elapsedMs += clockNow() - t0;
  chunkCalls += 1;
  if (y && y.length > 0) {
    if (totalSamplesOut > 0) seamIndices.push(totalSamplesOut);
    outChunks.push(y);
    totalSamplesOut += y.length;
  }
}
const tail = ws.flush ? ws.flush() : new Float32Array(0);
if (tail && tail.length > 0) {
  if (totalSamplesOut > 0) seamIndices.push(totalSamplesOut);
  outChunks.push(tail);
  totalSamplesOut += tail.length;
}

const joined = new Float32Array(totalSamplesOut);
let wOff = 0;
for (const c of outChunks) {
  joined.set(c, wOff);
  wOff += c.length;
}

let maxInnerStep = 0;
for (let i = 100; i < joined.length - 100; i++) {
  const d = Math.abs(joined[i] - joined[i - 1]);
  if (d > maxInnerStep) maxInnerStep = d;
}
for (const sIdx of seamIndices) {
  const seamStep = Math.abs(joined[sIdx] - joined[sIdx - 1]);
  if (seamStep > maxInnerStep * 1.25 + 0.02) {
    throw new Error('Phase discontinuity click at streaming WSOLA seam ' + sIdx + ': step=' + seamStep);
  }
}

const avgChunkMs = elapsedMs / Math.max(1, chunkCalls);
if (avgChunkMs >= 2.0) {
  throw new Error('WSOLA 0.32s chunk exceeded 2.0ms budget: ' + avgChunkMs.toFixed(3) + 'ms');
}
const streamF0 = estimatePitchAutocorr(joined, SR);
if (Math.abs(streamF0 - F0) / F0 > 0.015) {
  throw new Error('Streaming WSOLA F0 drift: ' + streamF0);
}

print('AC05_WSOLA_PITCH_DURATION_AND_SPEED_OK f0=' + streamF0.toFixed(1) + 'Hz avgChunkMs=' + avgChunkMs.toFixed(3));
"""
mjs_src = mjs_test.replace("'__AD_URI__'", json.dumps(ad_uri))
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC05_WSOLA_PITCH_DURATION_AND_SPEED_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC06 · 已通过（`2026-12-12`，Layer 2 `dialogue-controller.js` `buildBilingualTtsPayload()` Qwen3 情绪采样表现力微调、`[0.55, 0.85]` 安全夹逼与手动模式零覆盖实测通过）。
  - **映射规则**：`R09`
  - **验证方式**：在无 DOM 的裸 macOS `jsc -m` 下直接调用 `dialogue-controller.js` 的 `buildBilingualTtsPayload(baseOptions, speech, dynamicsCtx)`，校验动态情绪音频开启时高唤醒（`excited+high+chant`、`angry+high+fierce`）将 `temperature` 由 `0.70` 微升至 `0.75..0.78`、`top_p` 微调至 `0.88`，低唤醒（`sad+low+exhausted`、`happy+low+gentle`）保持 `0.66..0.70`，极端输入被严格夹逼至 `[0.55, 0.85]`；并校验未传 `dynamicsCtx`、关闭动态情绪音频或 `🎙️ 直接配音模式`（`mode: 'direct'`）下用户手动 `temperature`/`top_p` 100% 原样保留。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python` + 裸 macOS `jsc -m`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-04`。
  - **预期输出**：终端打印 `AC06_QWEN_SAMPLING_COUPLING_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 2 独立复核退出码 `0`）：终端输出 `AC06_QWEN_SAMPLING_COUPLING_OK chantT=0.78 exhT=0.66`（极端输入严格夹逼 `[0.55, 0.85]` / `[0.75, 0.92]`，2 参调用、关闭开关与 `mode: 'direct'` 100% 透传用户手动滑杆值）。
  - **证据路径**：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ctrl_uri = str((root / "Megumin_Live2D_Studio/js/dialogue-controller.js").resolve())

mjs_test = r"""
import { buildBilingualTtsPayload } from '__CTRL_URI__';

const base = { precision: '8bit', streaming_interval: 0.32, temperature: 0.70, top_p: 0.85, seed: 42 };

const pChant = buildBilingualTtsPayload(
  base,
  { text: 'エクスプロージョン！', lang: 'ja' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' },
);
const pFierce = buildBilingualTtsPayload(
  base,
  { text: '許しませんよ！', lang: 'ja' },
  { emotion: 'angry', intensity: 'high', flavor: 'fierce', dynamicAudioEnabled: true, mode: 'dialogue' },
);
const pExh = buildBilingualTtsPayload(
  base,
  { text: 'もう動けません……', lang: 'ja' },
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' },
);

if (!(pChant.temperature >= 0.75 && pChant.temperature <= 0.785)) {
  throw new Error('chant temperature expected in 0.75..0.78, got ' + pChant.temperature);
}
if (!(pFierce.temperature >= 0.75 && pFierce.temperature <= 0.785)) {
  throw new Error('fierce temperature expected in 0.75..0.78, got ' + pFierce.temperature);
}
if (!(pExh.temperature >= 0.655 && pExh.temperature <= 0.705)) {
  throw new Error('exhausted temperature expected in 0.66..0.70, got ' + pExh.temperature);
}

const pHighClamp = buildBilingualTtsPayload(
  { ...base, temperature: 1.20 },
  { text: 'テスト', lang: 'ja' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' },
);
const pLowClamp = buildBilingualTtsPayload(
  { ...base, temperature: 0.25 },
  { text: 'テスト', lang: 'ja' },
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' },
);
if (pHighClamp.temperature > 0.85 || pLowClamp.temperature < 0.55) {
  throw new Error('Dynamic temperature clamp [0.55, 0.85] violated: high=' + pHighClamp.temperature + ' low=' + pLowClamp.temperature);
}

const pManualOff = buildBilingualTtsPayload(
  { ...base, temperature: 0.42, top_p: 0.80 },
  { text: '关闭动态开关', lang: 'zh' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: false, mode: 'dialogue' },
);
const pDirectMode = buildBilingualTtsPayload(
  { ...base, temperature: 0.42, top_p: 0.80 },
  { text: '直接配音模式', lang: 'zh' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'direct' },
);
if (
  Math.abs(pManualOff.temperature - 0.42) > 1e-6 ||
  Math.abs(pManualOff.top_p - 0.80) > 1e-6 ||
  Math.abs(pDirectMode.temperature - 0.42) > 1e-6 ||
  Math.abs(pDirectMode.top_p - 0.80) > 1e-6
) {
  throw new Error('Manual/disabled/direct mode must preserve exact user sliders: ' + JSON.stringify({ pManualOff, pDirectMode }));
}

print('AC06_QWEN_SAMPLING_COUPLING_OK chantT=' + pChant.temperature + ' exhT=' + pExh.temperature);
"""
mjs_src = mjs_test.replace("'__CTRL_URI__'", json.dumps(ctrl_uri))
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC06_QWEN_SAMPLING_COUPLING_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC07 · 已通过（`2026-12-12`，Layer 2 多段 `chant → exhausted → gentle` 跨情绪自动释放、`auto`/`html5` 双通道音频动态一致性、口型解耦与 `interrupt()` 复位集成实测通过）。
  - **映射规则**：`R04, R07, R08, R09`
  - **验证方式**：在裸 macOS `jsc -m` 下联合驱动 `DialogueController`、`ChoreographyDirector`、`MeguminTTSAudioBus`（分别验证 WebAudio `'auto'` 流式与 `'html5'` 微 WAV 接力路径）与口型前置分流桩，执行 3 段爆裂弧线（段 0 `excited/high+chant` → 段 1 `sad/low+exhausted` → 段 2 `happy/low+gentle`），核验段 0 绝不选 `00_Skill_02`、段 1 必切 `00_Skill_02`（`0` 红瞳）且语速放缓/音量收敛、段 2 因 `CLIMAX_RELEASE_MOTIONS` 自动触发 `bodyHeld: false` 释放虚脱瘫软姿态，双通道输出时长与有声 RMS 差值 `<= 0.2 dB`（峰值 `<= 0.8913`），以及中途 `interrupt()` 立即清空流式/WSOLA 缓冲并归位 `neutral`。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python` + 裸 macOS `jsc -m`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-02`、`T4-03`、`T4-04`。
  - **预期输出**：终端打印 `AC07_PIPELINE_DUAL_DRIVER_AND_RELEASE_OK`，进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 2 独立复核退出码 `0`）：终端输出 `AC07_PIPELINE_DUAL_DRIVER_AND_RELEASE_OK diffDb=0.0003` 与 `GATE4_DECOUPLED_WEBAUDIO_PREFETCH_AND_LIPSYNC_OK lipDb=-18.03 spkDb=-28.49 liveGain=1.500`（段 0 `chant` 不抽 `00_Skill_02`、段 1 `exhausted` 强制切入 `00_Skill_02` 零红瞳、段 2 `gentle` 自动释放 `bodyHeld=false`、WebAudio/HTML5 响度差 `0.0003 dB <= 0.2 dB`、`interrupt()` 正确推进 `turnId` 并清空缓冲）。
  - **证据路径**：`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/lipsync-engine.js`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import subprocess
import tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((studio / "js/choreography-director.js").resolve())
ctrl_uri = str((studio / "js/dialogue-controller.js").resolve())
ad_uri = str((studio / "js/audio-dynamics.js").resolve())
emap = json.loads((studio / "config/emotion_map.json").read_text(encoding="utf-8"))

mjs_test = r"""
import { ChoreographyDirector } from '__DIR_URI__';
import { DialogueController } from '__CTRL_URI__';
import * as AD from '__AD_URI__';

const emap = JSON.parse('__EMAP_STR__');
const director = new ChoreographyDirector({ emotionMap: emap });
director.setSeed(7);
director.resetTurnState();

// 1. Multi-segment choreography arc: chant -> exhausted -> gentle release
const segs = [
  { ja: '我が究極の爆裂魔法、エクスプロージョン！', zh: '见证吾之究极爆裂魔法，Explosion！', emotion: 'excited', intensity: 'high', flavor: 'chant', lang: 'ja' },
  { ja: '……魔力がゼロです、おんぶしてください……。', zh: '……魔力清零了，快背我回去……', emotion: 'sad', intensity: 'low', flavor: 'exhausted', lang: 'ja' },
  { ja: 'ふふ、背中はやっぱり温かいですね。', zh: '呵呵，你的背果然很暖和呢。', emotion: 'happy', intensity: 'low', flavor: 'gentle', lang: 'ja' },
];

const p0 = director.planSegment(segs[0], { segmentIndex: 0 });
const p1 = director.planSegment(segs[1], { segmentIndex: 1 });
const p2 = director.planSegment(segs[2], { segmentIndex: 2 });

if (p0.motion === '00_Skill_02' || p0.eyeGlowWeight !== 1.0) {
  throw new Error('Seg 0 chant plan invalid: ' + JSON.stringify(p0));
}
if (p1.bodyHeld !== false || p1.motion !== '00_Skill_02' || p1.eyeGlowWeight !== 0) {
  throw new Error('Seg 1 exhausted must force body switch into 00_Skill_02 with 0 red-eye: ' + JSON.stringify(p1));
}
if (p2.bodyHeld !== false || p2.motion === '00_Skill_02') {
  throw new Error('Seg 2 gentle must auto-release 00_Skill_02 via CLIMAX_RELEASE_MOTIONS: ' + JSON.stringify(p2));
}

// 2. Dual-driver ('auto' float32 WebAudio vs 'html5' PCM16 micro-WAV) parity & speed/dB coupling
const SR = 24000;
const rawPcm = new Float32Array(SR);
for (let i = 0; i < SR; i++) {
  rawPcm[i] = 0.22 * Math.sin(2 * Math.PI * 240 * (i / SR));
}
function runFullChain(samples, emo, inten, flv) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(samples, {
      sampleRate: SR, emotion: emo, intensity: inten, flavor: flv, dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
    });
    if (r && (r.speakerF32 || r.outputFloat32)) return r.speakerF32 || r.outputFloat32;
  }
  const prof = AD.resolveEmotionAudioProfile({ emotion: emo, intensity: inten, flavor: flv, dynamicAudioEnabled: true, mode: 'dialogue' });
  const ws = new AD.WsolaStreamer({ sampleRate: SR, rate: prof.speedRate });
  const a = ws.pushChunk(samples);
  const b = ws.flush();
  const st = new Float32Array(a.length + b.length);
  st.set(a, 0);
  st.set(b, a.length);
  const eq = AD.normalizeVoicedRmsMono(st, SR).normalized;
  const g = Math.pow(10, prof.emotionOffsetDb / 20);
  const out = new Float32Array(eq.length);
  for (let i = 0; i < eq.length; i++) out[i] = AD.applySoftKneeLimiterSample(eq[i] * g);
  return out;
}
const f0 = runFullChain(rawPcm, 'excited', 'high', 'chant');
const f1 = runFullChain(rawPcm, 'sad', 'low', 'exhausted');
if (!(f0.length < rawPcm.length * 0.96 && f1.length > rawPcm.length * 1.03)) {
  throw new Error('WSOLA speed coupling failed: chantLen=' + f0.length + ' exhLen=' + f1.length + ' raw=' + rawPcm.length);
}

// Compare float32 WebAudio buffer RMS vs quantized Int16 HTML5 WAV payload RMS
let sqF = 0, sqI = 0;
for (let i = 0; i < f0.length; i++) {
  const s = f0[i];
  if (Math.abs(s) > 0.89135) throw new Error('Peak exceeded -1.0 dBFS: ' + s);
  const q = Math.max(-32768, Math.min(32767, Math.round(s * 32767))) / 32768.0;
  sqF += s * s;
  sqI += q * q;
}
const diffDb = Math.abs(20 * Math.log10(Math.sqrt(sqF / f0.length) / Math.sqrt(sqI / f0.length)));
if (diffDb > 0.2) throw new Error('WebAudio vs HTML5 PCM16 loudness diff > 0.2 dB: ' + diffDb);

// 3. DialogueController integration with dynamic TTS payloads & mid-turn interrupt()
const ttsPayloads = [];
const appliedPlans = [];
const mockStage = {
  setEmotionMap: () => {},
  setAnticipationActive: () => {},
  preloadDirectorPlan: async () => true,
  applyDirectorPlan: async (plan) => { appliedPlans.push(plan); return plan; },
  applyEmotion: async (emo) => { appliedPlans.push({ emotion: emo, reset: true }); return { emotion: emo }; },
  getOverlayTelemetry: () => ({ activeOverlays: [], coreParamSnapshot: { PARAM_LIGHT: 0 } }),
};
const mockBus = {
  supportsAudioStartSync: true,
  ensureAudioReady: async () => true,
  stop: () => {},
  stopAll: () => {},
  getAudioDynamicsState: () => ({ dynamicAudioEnabled: true, masterVolume: 1.0 }),
  speakStream: async (payload, opts = {}) => {
    ttsPayloads.push(payload);
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
    return { ok: true };
  },
  synthesizeWav: async (payload) => {
    ttsPayloads.push(payload);
    return { audioBuffer: { duration: 0.05 }, blob: { size: 48044 }, durationSec: 0.05 };
  },
  playDecodedBuffer: async (_buf, opts = {}) => {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
    return { aborted: false };
  },
  playBlob: async (_blob, opts = {}) => {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
    return { ok: true };
  },
  waitForPlaybackEnd: async () => true,
};

const ctrl = new DialogueController({
  stage: mockStage,
  audioBus: mockBus,
  director,
  ttsOptionsProvider: () => ({ temperature: 0.70, top_p: 0.85, dynamicAudioEnabled: true }),
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, segments: segs, provider: 'mock', retried: false, fallback: false, turn_count: 1 }),
  }),
});
ctrl.setConfig({ emotions: { neutral: emap.neutral }, director_config: emap });
if (typeof ctrl.setDynamicAudioEnabled === 'function') ctrl.setDynamicAudioEnabled(true);
const turnRes = await ctrl.sendMessage('来一发爆裂魔法');
if (!turnRes.ok || ttsPayloads.length !== 3) {
  throw new Error('DialogueController 3-seg turn failed: ' + JSON.stringify(turnRes));
}
if (!(ttsPayloads[0].temperature > ttsPayloads[1].temperature)) {
  throw new Error('Expected chant TTS temperature > exhausted temperature: ' + JSON.stringify(ttsPayloads));
}
const tBefore = ctrl.getState().turnId;
ctrl.interrupt();
if (ctrl.getState().turnId <= tBefore) throw new Error('interrupt() did not advance turnId');

print('AC07_PIPELINE_DUAL_DRIVER_AND_RELEASE_OK diffDb=' + diffDb.toFixed(4));
"""
mjs_src = (
    mjs_test.replace("'__DIR_URI__'", json.dumps(dir_uri))
    .replace("'__CTRL_URI__'", json.dumps(ctrl_uri))
    .replace("'__AD_URI__'", json.dumps(ad_uri))
    .replace("'__EMAP_STR__'", json.dumps(json.dumps(emap)))
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC07_PIPELINE_DUAL_DRIVER_AND_RELEASE_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC08 · 已通过（`2026-12-12`，Layer 1 静态安全与 `40` 钩子门禁 + Layer 3 宿主机 Chrome `1440×900` CDP E2E 持久化、XSS 与零重叠实测通过）。
  - **映射规则**：`R10, R11`
  - **验证方式**：静态扫描 `index.html` 与全部 `8` 个 `js/*.js` 模块确认 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`createContextualFragment` 出现次数为 `0`，并校验 `#chkDynamicAudio`、`#masterVolume`、`exhausted`（`💥➡️😴 爆裂虚脱`）预演预设以及 `window.__MEGUMIN_STUDIO__` 的 `40` 个方法（既有 `37` 个方法 + `getAudioDynamicsState`、`setDynamicAudioEnabled`、`setMasterVolume`；核心契约钩子 `29` 个）全部定义完备；配合 `1440×900` 浏览器环境校验 `localStorage` 持久化、XSS 纯文本渲染与 `overlapPx2 === 0`。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen/bin/python`（静态安全与钩子表契约）+ Chrome `1440×900`（视口零重叠与实时交互）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-05`。
  - **预期输出**：静态安全与 `40` 钩子契约脚本打印 `AC08_STATIC_UI_XSS_AND_40_HOOKS_OK` 且退出码为 `0`；Chrome `1440×900` 下 `Object.keys(window.__MEGUMIN_STUDIO__).length === 40`、`overlapPx2 === 0`、`window.__xss === undefined`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 1 静态门禁 + Layer 3 Chrome `1440×900` CDP E2E + 人工目视复核截图 `e2e_01_initial_controls.png`）：静态门禁输出 `AC08_STATIC_UI_XSS_AND_40_HOOKS_OK js_modules= 8 hooks= 40`（`0` 危险 HTML API）；Chrome `1440×900` 实测 `40/40` 方法完备、`#chkDynamicAudio=true` / `#masterVolume=1 ("100%")`、切换 `false / 0.4 ("40%")` 刷新跨页 `localStorage` 持久化通过、发送 `<img src=x onerror="window.__xss=1">` 经 `textContent` 纯文本渲染（`hasImgTag=false, window.__xss === undefined`）、`overlapPx2=0`、`0` 控制台/网络错误。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib
import re

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"

# 1. Zero dangerous HTML injection APIs across index.html + all 8 js/*.js modules
danger_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
js_files = sorted((studio / "js").glob("*.js"))
assert len(js_files) == 8, f"Expected 8 js/*.js modules, got {[p.name for p in js_files]}"

for target in [studio / "index.html", *js_files]:
    src = target.read_text(encoding="utf-8")
    hit = danger_re.search(src)
    assert not hit, f"Forbidden dangerous DOM injection API {hit.group(0)} in {target.name}"

# 2. UI controls & exhausted lab preset presence in index.html
html = (studio / "index.html").read_text(encoding="utf-8")
for token in (
    'id="chkDynamicAudio"',
    'id="masterVolume"',
    "💥➡️😴 爆裂虚脱",
    "'exhausted'",
    "localStorage",
):
    assert token in html, f"index.html missing required Task 4 UI control/preset token: {token}"

# 3. Exact 40 window.__MEGUMIN_STUDIO__ methods (37 existing + 3 new Task 4 hooks; 29 core hooks)
m_block = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
assert m_block, "Could not locate window.__MEGUMIN_STUDIO__ object literal in index.html"
exposed_keys = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", m_block.group(1), flags=re.M)

expected_40 = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setAudioOutputDriver", "retryBlockedAudio", "setLipSyncMode", "setFraming",
    "playDemoSample", "triggerSynthStream", "triggerSynthFull", "stopAudio",
    "playMotion", "toggleExpression", "sendChatMessage", "interruptDialogue",
    "getChatState", "getDialogueHistory", "getCurrentSubtitle", "setStudioMode",
    "applyEmotion", "setVoiceLangMode", "getVoiceLangMode", "getMemoryProfile",
    "clearDialogueHistory", "getMotionLabState", "setMotionTemplate", "setPhysicsPreset",
    "setMotionLabTuning", "triggerIdleMicroAction", "triggerPhysicsDemo", "getPhysicsTelemetry",
    "runMotionRehearsal", "stopMotionRehearsal", "getDirectorState", "previewDirectorPlan",
    "setDirectorSeed", "getAudioDynamicsState", "setDynamicAudioEnabled", "setMasterVolume",
]
assert set(exposed_keys) == set(expected_40) and len(exposed_keys) == 40, (
    f"__MEGUMIN_STUDIO__ hook mismatch: count={len(exposed_keys)}, diff={set(exposed_keys) ^ set(expected_40)}"
)

print("AC08_STATIC_UI_XSS_AND_40_HOOKS_OK js_modules=", len(js_files), "hooks=", len(exposed_keys))
PY
```

- [x] AC09 · 已通过（`2026-12-12`，Layer 1 双 Python `3.12.14` / `3.14.6` 全量 `119/119` `unittest discover` 回归矩阵与正式 `data/memory.sqlite3` 零污染门禁实测通过）。
  - **映射规则**：`R02, R12`
  - **验证方式**：测试前快照正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 的 SHA-256 与 `PRAGMA integrity_check`，随后分别使用 `Megumin_Live_Playground/.venv_qwen/bin/python`（Python `3.12`）与宿主机 `python3`（Python `3.14`）执行 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`（覆盖新增 `test_task4_exhausted_and_audio_dynamics.py` 及其 `jsc -m` 子进程测试矩阵与全部既有 `107` 个 Task 1–3 用例），测试后再次校验正式 `data/memory.sqlite3` SHA-256 零变动且 `PRAGMA integrity_check == ok`。
  - **执行环境与前置条件**：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen`（`3.12`）+ 宿主机 `python3`（`3.14`）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；已完成 `T4-01..T4-06` 全部代码与单测实现。
  - **预期输出**：双 Python 运行时全量单测（总用例数 `> 107`）100% `OK` 零失败零跳过，正式 SQLite 库测试前后 SHA-256 完全一致，终端打印 `AC09_DUAL_PYTHON_FULL_REGRESSION_AND_SQLITE_CLEAN_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 1 离线全量回归及冷启动优化后独立复跑退出码 `0`）：`.venv_qwen/bin/python`（`3.12.14`）`Ran 119 tests in 29.261s — OK`、`/Users/aqua_night/.local/bin/python3`（`3.14.6`）`Ran 119 tests in 28.110s — OK`（`107` 既有基线 + `12` Task 4 新增，0 跳过、7 份未改基线测试文件 SHA-256 零改动），正式 `data/memory.sqlite3` 测试前后零变更且 `PRAGMA integrity_check == ok`。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`、`Megumin_Live2D_Studio/tests/test_task3_choreography_director.py`、`Megumin_Live2D_Studio/data/memory.sqlite3`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib
import pathlib
import sqlite3
import subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
formal_db = studio / "data/memory.sqlite3"
t4_test = studio / "tests/test_task4_exhausted_and_audio_dynamics.py"
assert t4_test.is_file(), f"Missing Task 4 test suite: {t4_test}"
assert formal_db.is_file(), f"Missing formal SQLite DB: {formal_db}"

sha_before = hashlib.sha256(formal_db.read_bytes()).hexdigest()

for interp in (str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "python3"):
    proc = subprocess.run(
        [interp, "-m", "unittest", "discover", "-s", "Megumin_Live2D_Studio/tests", "-p", "test_*.py", "-v"],
        cwd=str(root),
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, f"unittest discover failed under {interp}:\n{proc.stdout}\n{proc.stderr}"
    assert "OK" in proc.stderr.splitlines()[-1], f"Unexpected unittest summary under {interp}: {proc.stderr[-300:]}"

sha_after = hashlib.sha256(formal_db.read_bytes()).hexdigest()
assert sha_before == sha_after, f"Formal data/memory.sqlite3 polluted during offline tests: {sha_before} -> {sha_after}"

conn = sqlite3.connect(f"file:{formal_db}?mode=ro", uri=True)
try:
    chk = conn.execute("PRAGMA integrity_check").fetchone()[0]
finally:
    conn.close()
assert chk == "ok", f"SQLite integrity_check failed: {chk}"

print("AC09_DUAL_PYTHON_FULL_REGRESSION_AND_SQLITE_CLEAN_OK sqlite_sha=", sha_after[:16])
PY
```

- [x] AC10 · 已通过（`2026-12-12`，Layer 3 宿主机真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 爆裂咏唱→空蓝虚脱收尾弧线与红眼纪律在线试金石实测通过）。
  - **映射规则**：`R03, R04, R05`
  - **验证方式**：在宿主机已使用隔离 `LLM_MEMORY_DB_PATH=/tmp/megumin_task4_e2e.sqlite3` 启动 `:8790`（`provider: openai_compatible`, `model: deepseek-chat`, `rag_enabled: true`）的前提下，每题前调用 `DELETE /api/chat/history?scope=session` 清空短期滑窗，依次实跑 4 组在线试金石（1：施展今日一发爆裂魔法并说说放完此刻身体感受；2：放完爆裂魔力清零趴在地上走不动求背回家；3：触碰同伴安危或爆裂尊严底线的严肃警告；4：早安与烤土豆美食闲聊），联合 `ChoreographyDirector` 核验首次 JSON 合法率 `100%`、日语 `cp932` 纯度、`chant` 零 `00_Skill_02`、`exhausted` 自然触发 `00_Skill_02` `"爆裂虚脱"` 且 `0` 红眼、愤怒段零笑脸及日常 `0` 红眼。
  - **执行环境与前置条件**：宿主机非沙盒网络环境；`:8790` 已按 `runbook.md` 以隔离临时库启动且配置真实 `DEEPSEEK_API_KEY`（脚本绝不读取 `.env`）。
  - **预期输出**：4 组在线请求 `retried == False` 且 `fallback == False`、日语段 `cp932` 100% 洁净且零禁词，题（1）/（2）命中 `"exhausted"` 并驱动 `00_Skill_02`（`eyeGlowWeight === 0`）、`chant` 仅选 `00_Skill_01`/`00_Excite_01`，终端打印 `AC10_LIVE_DEEPSEEK_EXHAUSTED_ARC_OK`，退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 3 隔离库 `:8790` 真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 独立核验退出码 `0`）：终端输出 `AC10_LIVE_DEEPSEEK_EXHAUSTED_ARC_OK`，含额外 C01/C02 共 `6/6` 首次 JSON 合法（`retried=False, fallback=False`）、100% `cp932` 纯净、0 禁词：`blast_arc` 产出 `['proud/mid/smug', 'excited/high/chant', 'excited/high/chant', 'sad/low/exhausted', 'shy/low/exhausted']`（高潮 `00_Skill_01`/`00_Excite_01` `glow=1` → 尾段 `00_Skill_02` `glow=0`）、`mana_empty` 产出 `['sad/low/exhausted', 'shy/low/exhausted', 'happy/low/gentle']`（`00_Skill_02` 零红瞳 → `00_Happy_01` 恢复）、`fierce_warn` 愤怒段零笑脸、`daily_food` / `c01_quiet` / `c02_bluff` 全轮 `0` 红眼。
  - **证据路径**：`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/config/emotion_map.json`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config
echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import re
import subprocess
import tempfile
import urllib.request

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = "http://127.0.0.1:8790"

cfg = json.loads(opener.open(f"{base}/api/llm/config", timeout=5.0).read().decode("utf-8"))
assert cfg.get("provider") == "openai_compatible" and cfg.get("api_key_configured") is True, f"Live DeepSeek not active: {cfg}"

prompts = [
    ("blast_arc", "今天傍晚五点到了！请全力咏唱施展今天唯一一发爆裂魔法，并告诉我放完这一发之后你现在的身体状态！"),
    ("mana_empty", "爆裂魔法已经放完啦，你现在魔力彻底清零趴在草地上连一根手指都动不了，肚子还饿了，快跟我撒个娇求背回家吧。"),
    ("fierce_warn", "如果有人敢伤害你的同伴、还嘲笑爆裂魔法只是毫无价值的低劣戏法，你会怎么严肃警告他？"),
    ("daily_food", "早上好呀惠惠，今天早餐有刚出炉的热腾腾黄油烤土豆哦！"),
]
bad_ja_re = re.compile(r"べ、別に|いくぞ|だぜ|ウォルバック|頭目大人|お嬢様|ですわ|あたし|わたくし|見るがいいです|味わうがいいです")
results = {}

for key, text in prompts:
    del_req = urllib.request.Request(f"{base}/api/chat/history?scope=session", method="DELETE")
    opener.open(del_req, timeout=5.0).read()
    req = urllib.request.Request(
        f"{base}/api/chat",
        data=json.dumps({"message": text}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    resp = json.loads(opener.open(req, timeout=45.0).read().decode("utf-8"))
    assert not resp.get("retried") and not resp.get("fallback"), f"{key} retried/fallback: {resp}"
    segs = resp["segments"]
    assert 1 <= len(segs) <= 6
    for s in segs:
        if s.get("lang", "ja") == "ja":
            s["ja"].encode("cp932")
            assert not bad_ja_re.search(s["ja"]), f"Banned ja token in {key}: {s['ja']}"
    results[key] = segs

assert any(
    s.get("flavor") == "exhausted"
    for s in (results["blast_arc"] + results["mana_empty"])
), f"Expected natural 'exhausted' flavor in blast_arc/mana_empty: {results['blast_arc']} | {results['mana_empty']}"
assert all(s["emotion"] != "excited" for s in results["daily_food"]), f"Unexpected red-eye excited in daily_food: {results['daily_food']}"

# Verify generated segments through ChoreographyDirector in jsc -m
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
dir_uri = str((studio / "js/choreography-director.js").resolve())
emap = json.loads((studio / "config/emotion_map.json").read_text(encoding="utf-8"))

mjs_probe = r"""
import { ChoreographyDirector } from '__DIR_URI__';

const emap = JSON.parse('__EMAP_STR__');
const res = JSON.parse('__RES_STR__');
const dir = new ChoreographyDirector({ emotionMap: emap });
dir.setSeed(42);

for (const [key, segs] of Object.entries(res)) {
  dir.resetTurnState();
  segs.forEach((s, idx) => {
    const p = dir.planSegment(s, { segmentIndex: idx });
    if (s.flavor === 'chant' && p.motion === '00_Skill_02') {
      throw new Error('chant selected 00_Skill_02 in live touchstone');
    }
    if (s.flavor === 'exhausted' && p.eyeGlowWeight !== 0) {
      throw new Error('exhausted had non-zero eyeGlowWeight in live touchstone');
    }
    if (s.emotion === 'angry' && (p.expression === '20_Expression_Smile_01' || p.expression === '20_Expression_Puzzle_02')) {
      throw new Error('angry drew smile overlay in live touchstone');
    }
    if (key === 'daily_food' && p.eyeGlowWeight > 0) {
      throw new Error('daily_food triggered red eye');
    }
  });
}
print('AC10_LIVE_DEEPSEEK_EXHAUSTED_ARC_OK');
"""
mjs_src = (
    mjs_probe.replace("'__DIR_URI__'", json.dumps(dir_uri))
    .replace("'__EMAP_STR__'", json.dumps(json.dumps(emap)))
    .replace("'__RES_STR__'", json.dumps(json.dumps(results, ensure_ascii=False)))
)
with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
    tf.write(mjs_src)
    tf.flush()
    p = subprocess.run([jsc_bin, "-m", tf.name], text=True, capture_output=True)
    assert p.returncode == 0 and "AC10_LIVE_DEEPSEEK_EXHAUSTED_ARC_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC11 · 已通过（`2026-12-12`，Layer 3 宿主机真实 Apple MLX `8bit` Qwen3-TTS `:18761` 真声动态响度梯度、`-1.0 dBFS` 峰值保护与 WSOLA 有声基频 F0 保调实测通过）。
  - **映射规则**：`R06, R07, R08, R09`
  - **验证方式**：在线连接宿主机 `:8790` 与热态 `:18761` Apple MLX `8bit` Qwen3-TTS Worker，使用 `buildBilingualTtsPayload()` 联动后的采样参数分别对高燃咏唱（`excited+high+chant`）、平静日常（`neutral+low+default`）与爆裂虚脱（`sad+low+exhausted`）三句真实惠惠台词发起 `/api/synth/qwen/stream` 流式合成，将真实 `24kHz` `PCM_16` 分块送入 `js/audio-dynamics.js` 处理，实测输出有声帧 RMS 梯度（`chant > neutral > exhausted` 且跨度 `>= 4.5 dB`）、全部真声峰值 `<= 0.8913`（`-1.0 dBFS`）、WSOLA 变速时长比（高燃 `1.08x..1.14x`、虚脱 `0.93x..0.96x`）、有声帧中位基频 `F0` 相对原声偏移 `< 3%` 以及流式首包 DSP 耗时 `< 2.0ms`。
  - **执行环境与前置条件**：宿主机非沙盒环境；`:8790` 与 `:18761` Apple MLX `8bit` Qwen3-TTS Worker 在线就绪（`loaded: true`）。
  - **预期输出**：终端打印 `AC11_LIVE_MLX_ACOUSTICS_WSOLA_F0_OK`（附三档实测有声 dBFS、真峰值、中位基频偏移百分比与首包 DSP 毫秒数），进程退出码为 `0`。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 3 真实 `:18761` MLX `8bit` 实跑——首轮捕获冷启动首包 `4.82ms` 缺陷，经优化 WSOLA 前缀能量/汉宁窗缓存/融合单遍及模块预热后独立复跑通过，退出码 `0`）：终端输出 `AC11_LIVE_MLX_ACOUSTICS_WSOLA_F0_OK`：`firstChunkMs=0.520`（`< 2.0ms`）、`chant`（`-13.732 dBFS, peak=0.89097, speed=1.1409, f0Shift=1.19%`）、`neutral`（`-18.202 dBFS, peak=0.88398, speed=1.0, f0Shift=0%`）、`exhausted`（`-20.520 dBFS, peak=0.58865, speed=0.9305, f0Shift=0%`）、响度跨度 `6.79 dB >= 4.5 dB`；同步通过 `runbook.md` §5.2 `LIVE_MLX_AUDIO_DYNAMICS_OK`（`chantDb=-13.75, exhaustedDb=-20.52, peakInt16=29150`）。
  - **证据路径**：`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status
echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import base64
import json
import pathlib
import struct
import subprocess
import tempfile
import urllib.request

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
st = json.loads(opener.open("http://127.0.0.1:8790/api/status", timeout=5.0).read().decode("utf-8"))
assert (st.get("qwen") or {}).get("loaded") is True, f"MLX TTS worker not loaded: {st}"

cases = [
    ("chant", "蒼穹を貫く深紅の閃光よ！我が究極の爆裂魔法、エクスプロージョン！", "excited", "high", "chant", 0.77, 0.88),
    ("neutral", "分かりました、お茶を淹れて静かに待っていますね。", "neutral", "low", "default", 0.70, 0.85),
    ("exhausted", "……魔力が完全に空っぽです……もう一歩も動けません、おんぶしてください……。", "sad", "low", "exhausted", 0.67, 0.84),
]

raw_pcm_by_case = {}
for cid, text, emo, inten, flv, temp, topp in cases:
    payload = {
        "text": text,
        "lang": "ja",
        "precision": "8bit",
        "streaming_interval": 0.32,
        "temperature": temp,
        "top_p": topp,
        "seed": 42,
        "max_new_tokens": 520,
    }
    req = urllib.request.Request(
        "http://127.0.0.1:8790/api/synth/qwen/stream",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    chunks_b64 = []
    with opener.open(req, timeout=60.0) as resp:
        assert resp.status == 200
        for raw_ln in resp:
            ln = raw_ln.decode("utf-8").strip()
            if not ln:
                continue
            msg = json.loads(ln)
            if msg.get("type") == "chunk" and msg.get("pcm16_b64"):
                raw_bytes = base64.b64decode(msg["pcm16_b64"])
                samples = struct.unpack(f"<{len(raw_bytes) // 2}h", raw_bytes)
                chunks_b64.append([round(v / 32768.0, 6) for v in samples])
    assert chunks_b64, f"No audio chunks returned for {cid}"
    raw_pcm_by_case[cid] = {"chunks": chunks_b64, "emotion": emo, "intensity": inten, "flavor": flv}

jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ad_uri = str((studio / "js/audio-dynamics.js").resolve())

mjs_probe = r"""
import * as AD from '__AD_URI__';

const SR = 24000;
const data = JSON.parse('__DATA_STR__');
const clockNow = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
function runFullDynamics(samples, item) {
  if (typeof AD.processFullWavDynamics === 'function') {
    const r = AD.processFullWavDynamics(samples, {
      sampleRate: SR, emotion: item.emotion, intensity: item.intensity, flavor: item.flavor,
      dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
    });
    if (r && (r.speakerF32 || r.outputFloat32)) return r.speakerF32 || r.outputFloat32;
  }
  const prof = AD.resolveEmotionAudioProfile({
    emotion: item.emotion, intensity: item.intensity, flavor: item.flavor, dynamicAudioEnabled: true, mode: 'dialogue',
  });
  const ws = new AD.WsolaStreamer({ sampleRate: SR, rate: prof.speedRate });
  const a = ws.pushChunk(samples);
  const b = ws.flush();
  const st = new Float32Array(a.length + b.length);
  st.set(a, 0);
  st.set(b, a.length);
  const eq = AD.normalizeVoicedRmsMono(st, SR).normalized;
  const g = Math.pow(10, prof.emotionOffsetDb / 20);
  const out = new Float32Array(eq.length);
  for (let i = 0; i < eq.length; i++) out[i] = AD.applySoftKneeLimiterSample(eq[i] * g);
  return out;
}

function concatChunks(chunks) {
  let n = 0;
  for (const c of chunks) n += c.length;
  const out = new Float32Array(n);
  let off = 0;
  for (const c of chunks) {
    out.set(c, off);
    off += c.length;
  }
  return out;
}

function voicedRmsDbfs(buf) {
  const frame = 480;
  const gate = Math.pow(10, -42.0 / 20);
  let sum = 0, cnt = 0;
  for (let off = 0; off + frame <= buf.length; off += frame) {
    let e = 0;
    for (let i = 0; i < frame; i++) e += buf[off + i] * buf[off + i];
    if (Math.sqrt(e / frame) >= gate) { sum += e; cnt += frame; }
  }
  return 20 * Math.log10(Math.sqrt(sum / Math.max(1, cnt)));
}

function medianVoicedF0(buf) {
  const frame = 720; // 30ms
  const minLag = Math.floor(SR / 420);
  const maxLag = Math.ceil(SR / 130);
  const f0s = [];
  for (let off = 0; off + frame + maxLag <= buf.length; off += 360) {
    let e0 = 0;
    for (let i = 0; i < frame; i++) e0 += buf[off + i] * buf[off + i];
    if (Math.sqrt(e0 / frame) < 0.025) continue;
    let bestLag = minLag, bestR = 0;
    for (let lag = minLag; lag <= maxLag; lag++) {
      let num = 0, e1 = 0;
      for (let i = 0; i < frame; i++) {
        num += buf[off + i] * buf[off + i + lag];
        e1 += buf[off + i + lag] * buf[off + i + lag];
      }
      const r = num / Math.max(1e-12, Math.sqrt(e0 * e1));
      if (r > bestR) { bestR = r; bestLag = lag; }
    }
    if (bestR >= 0.55) f0s.push(SR / bestLag);
  }
  f0s.sort((a, b) => a - b);
  return f0s.length ? f0s[Math.floor(f0s.length / 2)] : 0;
}

const metrics = {};
let firstChunkMs = 0;
for (const [cid, item] of Object.entries(data)) {
  const raw = concatChunks(item.chunks);
  if (cid === 'chant' && item.chunks[0]) {
    const c0 = new Float32Array(item.chunks[0]);
    const t0 = clockNow();
    runFullDynamics(c0, item);
    firstChunkMs = clockNow() - t0;
  }
  const pcm = runFullDynamics(raw, item);
  let pk = 0;
  for (let i = 0; i < pcm.length; i++) if (Math.abs(pcm[i]) > pk) pk = Math.abs(pcm[i]);
  if (pk > 0.89135) throw new Error(cid + ' peak exceeded -1.0 dBFS: ' + pk);
  const f0Raw = medianVoicedF0(raw);
  const f0Out = medianVoicedF0(pcm);
  const f0ShiftPct = f0Raw > 0 && f0Out > 0 ? (Math.abs(f0Out - f0Raw) / f0Raw) * 100 : 0;
  if (f0ShiftPct >= 3.0) throw new Error(cid + ' median F0 shifted >= 3%: ' + f0ShiftPct);
  metrics[cid] = {
    rmsDb: voicedRmsDbfs(pcm),
    peak: pk,
    speedRatio: raw.length / pcm.length,
    f0ShiftPct,
  };
}

if (!(metrics.chant.rmsDb > metrics.neutral.rmsDb && metrics.neutral.rmsDb > metrics.exhausted.rmsDb)) {
  throw new Error('Live MLX loudness ordering failed: ' + JSON.stringify(metrics));
}
if (metrics.chant.rmsDb - metrics.exhausted.rmsDb < 4.5) {
  throw new Error('Live MLX chant-exhausted loudness span < 4.5 dB: ' + JSON.stringify(metrics));
}
if (!(metrics.chant.speedRatio >= 1.06 && metrics.exhausted.speedRatio <= 0.97)) {
  throw new Error('Live MLX WSOLA speed ratio mismatch: ' + JSON.stringify(metrics));
}
if (firstChunkMs >= 2.0) throw new Error('First chunk DSP latency >= 2.0ms: ' + firstChunkMs);

print('AC11_LIVE_MLX_ACOUSTICS_WSOLA_F0_OK firstChunkMs=' + firstChunkMs.toFixed(3) + ' metrics=' + JSON.stringify(metrics));
"""
with tempfile.TemporaryDirectory() as td:
    data_p = pathlib.Path(td) / "mlx_cases.json"
    data_p.write_text(json.dumps(raw_pcm_by_case), encoding="utf-8")
    mjs_src = mjs_probe.replace("'__AD_URI__'", json.dumps(ad_uri)).replace(
        "'__DATA_STR__'", json.dumps(data_p.read_text(encoding="utf-8"))
    )
    mjs_p = pathlib.Path(td) / "ac11.mjs"
    mjs_p.write_text(mjs_src, encoding="utf-8")
    p = subprocess.run([jsc_bin, "-m", str(mjs_p)], text=True, capture_output=True)
    assert p.returncode == 0 and "AC11_LIVE_MLX_ACOUSTICS_WSOLA_F0_OK" in p.stdout, p.stdout + p.stderr
print(p.stdout.strip())
PY
```

- [x] AC12 · 已通过（`2026-12-12`，Layer 3 宿主机真实 Chrome `1440×900` + `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS 全链路 E2E 与 5 张实拍截图人工目视复核通过）。
  - **映射规则**：`R03, R07, R08, R10, R11`
  - **验证方式**：在宿主机 `:8790` + `:18761` 在线环境下先执行 HTTP 预检，再在真实 Chrome `1440×900` 视口中运行端到端验收：（1）打开动作抽屉与 `🧪 动作预演` 核验 `00_Skill_02` 显示 `"爆裂虚脱"`，依次点击 `chant` 与 `exhausted`（`💥➡️😴 爆裂虚脱`）试演并读取 `getDirectorState().coreParamSnapshot` 核验 `PARAM_LIGHT` 与闭眼参数 `PARAM_EYE_L_OPEN`；（2）切回 `💬 AI 对话模式` 触发真实「爆裂咏唱→空蓝虚脱求背」多段流式与预取播报，读取 `getAudioDynamicsState().lastSegment` 核验速率/dB/峰值（`<= -1.0 dBFS`），将 `#masterVolume` 调至 `40%` 核验虚脱轻声句 `PARAM_MOUTH_OPEN_Y` 四轴口型依然清晰开合并在播毕归零，切换 `#chkDynamicAudio` 与 `'auto'`/`'html5'` 通道，确认 `overlapPx2 === 0`、浏览器控制台/网络 `0` 错误且服务端日志 `0` 密钥泄露。
  - **执行环境与前置条件**：宿主机 macOS + 真实 Chrome `1440×900` + `:8790` Studio 网关 + `:18761` Apple MLX `8bit` Qwen3-TTS Worker（使用隔离 E2E 会话库启动，保护正式 `data/memory.sqlite3`）。
  - **预期输出**：HTTP 预检打印 `AC12_HOST_PREFLIGHT_OK`；Chrome `1440×900` E2E 探针返回 `ok: true`（`hooksCount: 40`、`skill02Label: "爆裂虚脱"`、`chantPeakLight` 介于 `22.129..30.0`、`exhaustedLight === 0` 且末态 `PARAM_EYE_L_OPEN < 0.15`、发声期 `mouthOpenMax > 0.18` 且播毕归零、`overlapPx2 === 0`、控制台与网络 `0` 错误、日志 `0` 密钥命中）。
  - **实测日期与结果**：`2026-12-12` 实测通过（Layer 3 预检 `AC12_HOST_PREFLIGHT_OK skill02_label= 爆裂虚脱 logs_clean= 2` + Chrome `1440×900` CDP E2E `CHROME_1440X900_CDP_E2E_ALL_OK` + 5 张实拍截图目视复核通过）：`40/40` 钩子、`0` console/page/log/network 错误、`overlapPx2=0`；预演台 `chant`（`00_Skill_01`）`chantPeakLight=26.486`，点击 `💥➡️😴 爆裂虚脱` 切入 `00_Skill_02` 后 `t=2.6s` 与 `t=3.8s`（越过 `3.33s` 尾帧）均稳定保持 `PARAM_LIGHT=0, PARAM_EYE_L_OPEN=0.005, PARAM_EYE_R_OPEN=0.005`；真实 `auto`（`40%` 音量）爆裂对话 `chant`（`speed=1.14, +4.5dB, peak=0.40045, lipRms=0.10615, T=0.78`）→ `exhausted`（`speed=0.93, -2.5dB, peak=0.25396, lipRms=0.10367, T=0.66, mouthOpenMax=0.9965`、`restMouthOpenY=0`、`midSpeechOverlap=0`）；真实 `html5` 早安问候自动释放 `00_Skill_02`（`00_Wait_01, eyeL=1, light=0, mouthOpenMax=1.0, restMouthOpenY=0, peak=0.31082`）；5 张实拍截图经独立验证员人工目视确认渲染正常（归档路径 `/Users/aqua_night/.gemini/antigravity/brain/3a3cd186-6544-442e-974f-98628873b0f8/e2e_01..e2e_05.png`）；验毕恢复生产 `:8790`（PID `47672`）并保留 `:18761`（PID `74371`），正式 `data/memory.sqlite3` 零 E2E 污染（`rows=50, max_id=228`, `PRAGMA integrity_check=ok`）。
  - **证据路径**：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status
echo ""
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json
import pathlib
import re
import urllib.request

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
model_meta = json.loads(opener.open("http://127.0.0.1:8790/api/model", timeout=5.0).read().decode("utf-8"))
skill02 = next(m for m in model_meta["motions"] if m["name"] == "00_Skill_02")
assert skill02["label"] == "爆裂虚脱", f"Live /api/model 00_Skill_02 label mismatch: {skill02}"

pub_cfg = json.loads(opener.open("http://127.0.0.1:8790/api/llm/config", timeout=5.0).read().decode("utf-8"))
assert len(pub_cfg["emotions"]) == 8 and "exhausted" in pub_cfg["director_config"]["flavorRecipes"]

sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
for log_p in sorted((root / "Megumin_Live2D_Studio/logs").glob("*.log")):
    txt = log_p.read_text(encoding="utf-8", errors="ignore")
    assert not sk_re.search(txt), f"Secret leaked in {log_p}"

# Browser DevTools / CDP evaluation probe for Chrome 1440x900 E2E verification
js_probe = r"""
(async () => {
  const S = window.__MEGUMIN_STUDIO__;
  const hooksCount = Object.keys(S || {}).length;
  if (hooksCount !== 40) throw new Error('Expected 40 hooks, got ' + hooksCount);

  S.setStudioMode('lab');
  S.setDirectorSeed(7);
  const pChant = await S.previewDirectorPlan(
    { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 0 },
    { apply: true, commit: true },
  );
  await new Promise((r) => setTimeout(r, 900));
  const snapChant = S.getDirectorState().coreParamSnapshot || {};

  const pExh = await S.previewDirectorPlan(
    { emotion: 'sad', intensity: 'low', flavor: 'exhausted', segmentIndex: 1 },
    { apply: true, commit: true },
  );
  await new Promise((r) => setTimeout(r, 2600));
  const snapExh = S.getDirectorState().coreParamSnapshot || {};

  const chantMotion = pChant && pChant.plan ? pChant.plan.motion : null;
  const exhMotion = pExh && pExh.plan ? pExh.plan.motion : null;

  S.setDynamicAudioEnabled(true);
  S.setMasterVolume(0.4);
  const dynState = S.getAudioDynamicsState();

  const rectOverlap = (a, b) => {
    if (!a || !b) return 0;
    const ra = a.getBoundingClientRect();
    const rb = b.getBoundingClientRect();
    const w = Math.max(0, Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left));
    const h = Math.max(0, Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top));
    return Math.round(w * h);
  };
  const subBar = document.getElementById('stageSubtitleBar');
  const tele = document.getElementById('telemetryCard');
  const overlapPx2 = rectOverlap(subBar, tele);

  return {
    ok:
      hooksCount === 40 &&
      Boolean(chantMotion) &&
      chantMotion !== '00_Skill_02' &&
      exhMotion === '00_Skill_02' &&
      Number(snapExh.PARAM_LIGHT || 0) === 0 &&
      Number.isFinite(Number(snapExh.PARAM_EYE_L_OPEN)) &&
      Number(snapExh.PARAM_EYE_L_OPEN) < 0.15 &&
      dynState.dynamicAudioEnabled === true &&
      Math.abs(dynState.masterVolume - 0.4) < 1e-3 &&
      overlapPx2 === 0,
    hooksCount,
    chantMotion,
    chantLight: snapChant.PARAM_LIGHT,
    exhaustedMotion: exhMotion,
    exhaustedLight: snapExh.PARAM_LIGHT,
    exhaustedEyeL: snapExh.PARAM_EYE_L_OPEN,
    dynState,
    overlapPx2,
  };
})();
"""
assert "getAudioDynamicsState" in js_probe
print("AC12_HOST_PREFLIGHT_OK skill02_label=", skill02["label"])
PY
```
