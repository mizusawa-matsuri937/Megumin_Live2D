# Task 7：11 套主服装衣橱、常服 3 槽配饰状态机、专属二阶物理、多预设换装特效与 AI 实时着装感知变装系统 执行阶段

本文件按可独立复核的工程阶段拆分 Task 7，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座见 [project-config.md](../project-config.md)，前序已验收基线见 [doc/task6/tasks.md](../task6/tasks.md) 与 [doc/task5/tasks.md](../task5/tasks.md)）。当前为**实施验收完成态（`2026-12-13`）**：`T7-00`–`T7-08`（`9/9`）与 `AC00`–`AC14`（`15/15`）已全部实施完成并通过双 Python `183/183` 离线全量回归、`8/8` 裸 `jsc -m`、实机 WebGL UAF 缺陷闭环复验与宿主机 Chrome `1440×900` + Apple MLX `8bit` + 真实 `deepseek-chat` 全链路在线验收，生产 `:8790`（PID `82875`）与 `:18761`（PID `74371` 全程未重启）已恢复在线且正式 `data/memory.sqlite3`（`logical_sha256=1d8389339b0e0007`）零污染。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；双 Python 运行时固定为 `Megumin_Live_Playground/.venv_qwen/bin/python`（`3.12.14`）与 `/Users/aqua_night/.local/bin/python3`（`3.14.6`，避免沙盒外裸 `python3` 解析至 `3.11.15`）；回环 `curl` 一律带 `--noproxy 127.0.0.1`；严禁读取 `Megumin_Live2D_Studio/.env`；严禁改动 `classified/Megumin/` `14` 套已验收模型、`tools/task6/`、`doc/task1`–`doc/task6` 或既有 `16` 份历史交接；`Megumin_Live2D_Studio/js/` 严格维持 `8` 个纯 ESM 模块（`8 -> 8`，与只读 `doc/task6/tasks.md` `T6-00` L351 兼容）；未经授权严禁执行 `git commit` / `git push`（基线提交 `eea6243`）。新增离线回归套件统一命名为 `Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（方法名 `test_acNN_*`，支持 `-k acNN` 精确筛选）。

- [x] T7-00 五文件方案、`14` 模型与 `151` 单测耦合锁定及 `AC00` 确定性门禁（计划文件规范 / `AC00`）
  - 目标：`doc/task7/{spec,design,tasks,checklist,runbook}.md` 五文件结构与 `R01..R16 <-> AC01..AC14 <-> T7-00..T7-08` 双向零孤儿映射合规；入口与交接文档（`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-13-task7-plan-finalized.md`）同步；全部代码块通过 `zsh -o BANG_HIST -o NOMATCH -n`、双 Python `3.12`/`3.14` `SyntaxWarning=error` 编译、`jsc checkModuleSyntax`、`json.loads` 与 Mermaid 语法校验；锁定 `59` 处只读文件锚点（`52` 项 Task 5/6 锚点 + `doc/task6/*` `5` 文件 + `2` 份 Task 6 交接，覆盖全部 `16` 份历史交接）、`16` 条历史交接索引行（`+1` 末尾追加行）、`tools/task6/`、`classified/Megumin/` `14` 套模型目录摘要、规划期 `Megumin_Live2D_Studio/` `310` 个受控文件摘要零改动以及 `git rev-list --count eea6243..HEAD == 0`。
  - 相关文件：`doc/task7/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-13-task7-plan-finalized.md`。
  - 覆盖规则与 AC：R01, R16 / AC00。
  - 当前状态：`2026-12-13` `t7-ops` 自检实跑下方 `T7_00_GATE` 与历史 `T6-00` / `T4-00` 门禁均退出码 `0`（输出见 [checklist.md](checklist.md) `AC00` 自检记录），待 `t7-verifier` 独立复核；已完成。
  - 复核命令（只读；预期末行 `T7_00_AC00_PLAN_GATE_OK ...`、退出码 `0`；规划期 `phase=planning`，`T7-01` 创建 `task7_baseline/` 后自动切换 `phase=implementation` 并校验 `12` 项备份与 `pre_task7` 数据库快照）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T7_00_GATE'
import hashlib, json, pathlib, re, sqlite3, stat, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
cls_root = root / "classified/Megumin"
docs = [f"doc/task7/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
entry_docs = [
    "README.md",
    "doc/project-config.md",
    "doc/handoffs/README.md",
    "doc/handoffs/2026-12-13-task7-plan-finalized.md",
]
venv_py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
host_py = "/Users/aqua_night/.local/bin/python3" if pathlib.Path("/Users/aqua_night/.local/bin/python3").is_file() else "python3"
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

bt1 = chr(96)
bt3 = bt1 * 3
unrun = "计划，" + "未执行"
fence_re = re.compile("^" + bt3 + r"([A-Za-z0-9_-]*)[ \t]*\n([\s\S]*?)^" + bt3 + r"[ \t]*$", re.M)
inline_re = re.compile(bt1 + "([^" + bt1 + r"\n]+)" + bt1)
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
heredoc_re = re.compile(r"<<-?'?([A-Za-z_][A-Za-z0-9_]*)'?[^\n]*\n([\s\S]*?)\n\1[ \t]*(?:\n|$)")
pyc_re = re.compile(r"(?:python3|bin/python)\s+-c\s+'([^']+)'")
ph_re = re.compile(r"\b(?:" + "|".join(["TO" + "DO", "TB" + "D", "XX" + "X", "FIX" + "ME"]) + r")\b|\{\{|\}\}|<" + "placeholder", re.I)
sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
kv_re = re.compile(r"\b(?:DEEPSEEK|LLM)" + r"_API_KEY\s*=\s*['\"]?[A-Za-z0-9._-]{8,}")
counts = {"bash": 0, "python": 0, "js": 0, "json": 0, "mermaid": 0}
py_batch = []

def strip_fences(txt):
    return fence_re.sub("", txt)

open_ph, close_ph = "{" * 2, "}" * 2
for rel in docs + entry_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"missing or empty {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"template braces in {rel}"
    assert not ph_re.search(strip_fences(txt)), f"placeholder in {rel}"
    assert not sk_re.search(txt) and not kv_re.search(txt), f"secret-like literal in {rel}"
    for target in link_re.findall(inline_re.sub("", strip_fences(txt))):
        t = target.strip().split()[0].split("#", 1)[0]
        if t and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", t):
            assert (p.parent / t).resolve().exists(), f"broken link {rel}: {target}"
    for idx, m in enumerate(fence_re.finditer(txt), 1):
        lang, body = (m.group(1) or "").strip().lower(), m.group(2)
        where = f"{rel}#block{idx}({lang})"
        if lang in ("bash", "sh", "zsh"):
            counts["bash"] += 1
            active = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            assert active and active[0] == "cd /Users/aqua_night/codex_project/Megumin_Live2D", f"bash must start with cd in {where}"
            r = subprocess.run(["/bin/zsh", "-o", "BANG_HIST", "-o", "NOMATCH", "-n"], input=body, text=True, capture_output=True)
            assert r.returncode == 0, f"zsh -n failed in {where}: {r.stderr}"
            shell_only = heredoc_re.sub("HEREDOC", body)
            for ln in shell_only.splitlines():
                if re.search(r"\bcurl\b", ln) and ("127.0.0.1" in ln or "localhost" in ln):
                    assert "--noproxy 127.0.0.1" in ln, f"loopback curl without --noproxy 127.0.0.1 in {where}: {ln}"
            assert not re.search(r"\$" + r"T\b", shell_only), f"dollar-T shorthand in {where}"
            for tag, hbody in heredoc_re.findall(body):
                if "PY" in tag.upper() or "GATE" in tag.upper():
                    py_batch.append((f"{where}:{tag}", hbody))
                    counts["python"] += 1
                elif "JS" in tag.upper() or "MJS" in tag.upper():
                    counts["js"] += 1
                    rj = subprocess.run([jsc_bin, "-e", "checkModuleSyntax(" + json.dumps(hbody) + ");"], text=True, capture_output=True)
                    assert rj.returncode == 0, f"jsc heredoc syntax failed in {where}:{tag}: {rj.stdout} {rj.stderr}"
            for c_idx, py_c in enumerate(pyc_re.findall(shell_only), 1):
                py_batch.append((f"{where}:pyc{c_idx}", py_c))
                counts["python"] += 1
        elif lang in ("python", "py"):
            py_batch.append((where, body))
            counts["python"] += 1
        elif lang in ("js", "javascript", "mjs"):
            counts["js"] += 1
            r = subprocess.run([jsc_bin, "-e", "checkModuleSyntax(" + json.dumps(body) + ");"], text=True, capture_output=True)
            assert r.returncode == 0, f"jsc module syntax failed in {where}: {r.stdout} {r.stderr}"
        elif lang == "json":
            counts["json"] += 1
            json.loads(body)
        elif lang == "sql":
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
            assert head in ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram", "xychart-beta"), f"mermaid type {head} in {where}"
            assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", body), f"html tag in mermaid {where}"
        else:
            assert lang in ("", "text", "plaintext", "html", "css"), f"unchecked fence language {lang!r} in {where}"

driver = (
    "import ast, json, sys, warnings\n"
    "items = json.loads(sys.stdin.read())\n"
    "with warnings.catch_warnings():\n"
    "    warnings.simplefilter('error', SyntaxWarning)\n"
    "    for name, code in items:\n"
    "        compile(ast.parse(code, filename=name), name, 'exec')\n"
)
for exe in (venv_py, host_py):
    r = subprocess.run([exe, "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr}"

spec = strip_fences((root / "doc/task7/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 17)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 15)]
assert [a for a, _ in ac_rows] == exp_acs, f"AC order mismatch {ac_rows}"
assert ac_rows[0][1].strip() == "计划文件规范", "AC00 rule column"
spec_map = {a: re.findall(r"R\d{2}", c) for a, c in ac_rows[1:]}
locked_map = {
    "AC01": ["R01", "R02"],
    "AC02": ["R03"],
    "AC03": ["R04"],
    "AC04": ["R05"],
    "AC05": ["R06"],
    "AC06": ["R07"],
    "AC07": ["R08", "R15"],
    "AC08": ["R09"],
    "AC09": ["R10", "R11"],
    "AC10": ["R11"],
    "AC11": ["R12"],
    "AC12": ["R02", "R13"],
    "AC13": ["R14"],
    "AC14": ["R16"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted from board #43 lock: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "rules not covered by AC01..AC14"

design = (root / "doc/task7/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T7-{i:02d}" for i in range(0, 9)]
req_design_tokens = [
    "已核实", "默认设计值", "估算值", "stateDiagram-v2", "planSlotTransition",
    "wizard_hat", "beast_ears", "PHYSICS_PROFILES", "00_Excite_02", "102_めぐみん",
    "crimson_magic_circle", "starry_smoke", "flame_burst", "petal_swirl",
    "costume_action", "task7_baseline", "school_outfit", "getCostumeState", "setCostume",
]
for tok in exp_rules + exp_acs + exp_tasks + req_design_tokens:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design missing {tok}"

tasks = strip_fences((root / "doc/task7/tasks.md").read_text(encoding="utf-8"))
rows = re.findall(r"^- \[([ xX])\] (T7-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order {rows}"
locked_cov = {
    "T7-00": ({"R01", "R16"}, {"AC00"}),
    "T7-01": ({"R01", "R02", "R03"}, {"AC01", "AC02"}),
    "T7-02": ({"R04"}, {"AC03"}),
    "T7-03": ({"R05", "R06"}, {"AC04", "AC05"}),
    "T7-04": ({"R07", "R08", "R15"}, {"AC06", "AC07"}),
    "T7-05": ({"R09"}, {"AC08"}),
    "T7-06": ({"R10", "R11"}, {"AC09", "AC10"}),
    "T7-07": ({"R08", "R09", "R12"}, {"AC11"}),
    "T7-08": ({"R02", "R13", "R14", "R15", "R16"}, {"AC12", "AC13", "AC14"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T7-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T7-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs one status and one coverage line"
    assert (unrun in st[0]) == (mark == " ") and (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got}"
    if sid == "T7-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "implementation stages must cover R01..R16 and AC01..AC14"

chk = strip_fences((root / "doc/task7/checklist.md").read_text(encoding="utf-8"))
crow = re.findall(r"^- \[([ xX])\] (AC\d{2})\b", chk, re.M)
assert [a for _, a in crow] == exp_acs, f"checklist order {crow}"
ac00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] AC\d{2}\b)", chk, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (AC\d{2})\b", blk)
    if not m:
        continue
    mark, aid = m.group(1).lower(), m.group(2)
    for field in ("映射规则", "验证方式", "执行环境与前置条件", "预期输出", "实测日期与结果", "证据路径"):
        assert f"**{field}**：" in blk, f"{aid} missing {field}"
    assert (unrun in blk) == (mark == " "), f"{aid} lifecycle mismatch"
    mapped = re.search(r"\*\*映射规则\*\*：([^\n]+)", blk).group(1)
    if aid == "AC00":
        ac00_checked = mark == "x"
        assert "计划文件规范" in mapped
    else:
        assert re.findall(r"R\d{2}", mapped) == spec_map[aid], f"{aid} rules differ from spec"
        if mark == "x":
            checked_biz.append(aid)
assert t00_checked and ac00_checked, "T7-00 and AC00 must be checked"

readme = (root / "README.md").read_text(encoding="utf-8")
for req_link in ("doc/task7/spec.md", "2026-12-13-task7-plan-finalized.md", "doc/task6/spec.md", "2026-12-12-task6-plan-finalized.md"):
    assert req_link in readme, f"README missing required link {req_link}"
pconfig = (root / "doc/project-config.md").read_text(encoding="utf-8")
assert "doc/task7/" in pconfig or "task7/spec.md" in pconfig, "project-config.md not updated for Task 7"

# 59 immutable readonly file anchors = 52 Task 5/6 anchors + 5 doc/task6/* + 2 Task 6 handoffs (all 16 historical handoffs covered)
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
}
assert len(anchors) == 59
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
]
assert len(hist_rows) == 16
hlines = (root / "doc/handoffs/README.md").read_text(encoding="utf-8").splitlines()
last = -1
for fname, sha in hist_rows:
    idx = [i for i, ln in enumerate(hlines) if f"[{fname}]({fname})" in ln and hashlib.sha256(ln.encode("utf-8")).hexdigest() == sha]
    assert idx and idx[0] > last, f"historical handoff row altered: {fname}"
    last = idx[0]
new_rows = [i for i, ln in enumerate(hlines) if "[2026-12-13-task7-plan-finalized.md](2026-12-13-task7-plan-finalized.md)" in ln]
assert len(new_rows) == 1 and new_rows[0] > last, "task7 plan-finalized row must be appended after the 16 historical rows"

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
        or rel.startswith(("data/memory.sqlite3", "data/mock_memory", "data/backups/task7_baseline/"))
        or rel == "data/backups/memory.sqlite3.pre_task7.bak"
    )

bdir = studio / "data/backups/task7_baseline"
snap7 = studio / "data/backups/memory.sqlite3.pre_task7.bak"
phase = "implementation" if bdir.exists() else "planning"
studio_snapshot = (310, "1d61e32515933f3c7584025e4ecc32f49fffcb7d14108e3400ba2a73c7a0c38a")
studio_changed = int(tree_digest(studio, studio_skip) != studio_snapshot)
backups = 0
table_rows = [ln for ln in hlines if ln.startswith("| " + bt1 + "2026-")]
if phase == "planning":
    assert not snap7.exists(), "memory.sqlite3.pre_task7.bak created prematurely during planning"
    assert studio_changed == 0, "Megumin_Live2D_Studio modified during planning"
    assert not checked_biz, f"business stages/ACs checked during planning: {checked_biz}"
    assert len(table_rows) == 17, f"expected 16+1 handoff rows during planning, got {len(table_rows)}"
else:
    mpath = bdir / "manifest.sha256.json"
    assert mpath.is_file() and stat.S_IMODE(mpath.stat().st_mode) == 0o444
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    exp_12 = {
        "server.py", "llm_client.py", "prompts/persona.txt", "index.html", "style.css",
        "js/live2d-stage.js", "js/physics-engine.js", "js/motion-choreography.js",
        "js/choreography-director.js", "js/dialogue-controller.js",
        "tests/test_task4_exhausted_and_audio_dynamics.py",
        "tests/test_task5_streaming_and_zero_desync.py",
    }
    assert set(manifest) == exp_12, f"task7_baseline targets drifted: {set(manifest) ^ exp_12}"
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        bak = bdir / meta["backup_file"]
        raw = bak.read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
        assert stat.S_IMODE(bak.stat().st_mode) == 0o444, f"backup not 0444: {rel}"
    backups = len(manifest)
    assert snap7.is_file() and stat.S_IMODE(snap7.stat().st_mode) == 0o444, "pre_task7 snapshot missing or not 0444"
    with sqlite3.connect(f"file:{snap7.resolve()}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert len(table_rows) >= 17

snap5 = studio / "data/backups/memory.sqlite3.pre_task5.bak"
assert stat.S_IMODE(snap5.stat().st_mode) == 0o444
with sqlite3.connect(f"file:{snap5.resolve()}?mode=ro", uri=True) as conn:
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

base_commit = "eea62436e870ad9198cb7510a8378cf1aa01c2ee"
assert (root / ".git").exists() and not (studio / ".git").exists()
r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", base_commit, "HEAD"], text=True, capture_output=True)
assert r.returncode == 0, "baseline commit eea6243 missing from HEAD history"
git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", base_commit + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
if phase == "planning":
    assert git_new == 0, f"{git_new} unauthorized commit(s) after eea6243 during planning"
assert not (studio / "package.json").exists()
assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"

print(
    f"T7_00_AC00_PLAN_GATE_OK docs={len(docs)} entry_docs={len(entry_docs)} rules={len(rules)} acs={len(ac_rows)} "
    f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)}+1 phase={phase} "
    f"models={len(models)} studio_changed={studio_changed} backups={backups} git_new_commits={git_new} blocks={counts}"
)
T7_00_GATE
```

- [x] T7-01 `task7_baseline/` 与 `memory.sqlite3.pre_task7.bak` 只读备份、`11` 套主服装后端目录、`GET /api/costumes` 与安全白名单路由
  - 目标：按 [runbook.md](runbook.md) §1 建立只读 `0o444` `Megumin_Live2D_Studio/data/backups/task7_baseline/`（`12` 项源码与待对齐测试 + `manifest.sha256.json`）及 `memory.sqlite3.pre_task7.bak`（`0o444`，`integrity_check == ok`）；在 `server.py` 建立 `14` 模型 → `11` 主服装只读注册表（`standard`、`school_outfit`、`winter_outfit`、`swimsuit`、`bath`、`pajamas`、`cafe_worker`、`evening_dress`、`legendary_adventurer`、`maid`、`new_year_kimono`），提供 `GET /api/costumes`、向后兼容无参默认 `Megumin_School_Outfit` 的 `GET /api/model`（支持 `?costume=<outfitId>&carrier=<carrierId>` 扩展）及按路径段 `".." in decoded.split("/")` + `os.path.realpath` 闭合校验的 `/models/<carrierId>/<relPath>`（兼容含连续双点 `..model3.json` 的真实文件名与 `5` 套原生全身款内存动作规范化/女仆 `ArtMesh240` `4B` 内存修补，`classified/` 零写盘）。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task7_baseline/`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task7.bak`、`Megumin_Live2D_Studio/server.py`。
  - 覆盖规则与 AC：R01, R02, R03 / AC01, AC02。
  - 当前状态：`2026-12-13` 已完成并经双 Python 复核：`TASK7_BASELINE_BACKUP_OK 12 9caf30ffbc155da0...`（全部 `0o444`）、`TASK7_SQLITE_SNAPSHOT_OK bytes=184320 mode=0o444 logical_sha256=1d8389339b0e0007`、`T7_01_BACKUP_AND_CATALOG_OK 12 11 14`，双 Python `py_compile`/AST 标准库白名单与 `test_ac01_*`/`test_ac02_*`（`7/7`）全绿。
  - 复核命令（预期双 Python `py_compile` 通过、`T7_01_BACKUP_AND_CATALOG_OK 12 11 14`、`test_ac01_*` 与 `test_ac02_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile Megumin_Live2D_Studio/server.py
done
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, hashlib, io, json, pathlib, sqlite3, stat, sys
from unittest import mock

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
bdir = studio / "data/backups/task7_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert len(manifest) == 12, len(manifest)
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], rel
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, rel
snap = studio / "data/backups/memory.sqlite3.pre_task7.bak"
assert stat.S_IMODE(snap.stat().st_mode) == 0o444
with contextlib.closing(sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True)) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

sys.path.insert(0, str(studio))
import server
assert server.build_model_metadata()["id"] == "Megumin_School_Outfit"
s = type("S", (), {
    "_in": io.BytesIO(b"GET /api/costumes HTTP/1.1\r\nHost: 127.0.0.1:8790\r\n\r\n"),
    "_out": io.BytesIO(),
    "makefile": lambda self, m, *a, **k: self._in if "r" in m else self._out,
    "sendall": lambda self, d: self._out.write(d),
    "close": lambda self: None,
})()
server.StudioHandler(s, ("127.0.0.1", 55555), mock.MagicMock())
payload = json.loads(s._out.getvalue().split(b"\r\n\r\n", 1)[1])
assert len(payload["outfits"]) == 11 and len(payload["carriers"]) == 14
print("T7_01_BACKUP_AND_CATALOG_OK", len(manifest), len(payload["outfits"]), len(payload["carriers"]))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac01 -k ac02 -v
```

- [x] T7-02 常服 `3` 槽配饰衍生状态机（`planSlotTransition`、`wizard_hat ⊥ beast_ears` 两步拆解）与 `12` 组合承载/`Part`/Drawable 遮罩
  - 目标：在 `js/live2d-stage.js` 实现零依赖纯函数 `DEFAULT_STANDARD_SLOTS = { headgear: 'none', cape: 'off', eyepatch: 'off' }`、`planSlotTransition(state, slot, target)`（禁止 `wizard_hat <-> beast_ears` 直接跳变，程序/AI 跨头饰请求自动拆解为 `via_none` 两步过渡）及 `resolveStandardCarrierAndMask(slots)`，覆盖全部 `12`（`3 × 2 × 2`）种组合：`PartsHat` Part 级遮罩、`PartUpperBody` `10` 个斗篷网格 Drawable 级遮罩、眼罩变体原生承载（绝不在 `Eyepatch.moc3` 隐藏眼罩露空白眼窝）以及 `beast_ears + eyepatch: 'on'` 在 `BeastEars` 载体上的 `13` 个左眼球网格遮罩 + 预分配零 GC 眼罩贴片同步锚定。
  - 相关文件：`Megumin_Live2D_Studio/js/live2d-stage.js`。
  - 覆盖规则与 AC：R04 / AC03。
  - 当前状态：`2026-12-13` 已完成并经裸 `jsc -m` + Cubism Core 实模与 Chrome WebGL 实拍复核：`12` 组合 / `84` 状态转移矩阵全绿、`beast_ears + eyepatch: on` 伴生 `ArtMesh144` 眼罩贴合无穿帮，`test_ac03_*` 双 Python 全绿。
  - 复核命令（预期裸 `jsc -m` 通过、`test_ac03_*` 双 Python 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/live2d-stage.js
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac03 -v
```

- [x] T7-03 `14` 模型专属二阶物理链 `PHYSICS_PROFILES`（TypedArray 零 GC）与按模型动态动作池（`00_Excite_02`、`102_めぐみん`、`00_Skill_02` 闭眼保护）
  - 目标：按 [design.md](design.md) 第四、五章实测参数与极性扩展 `js/physics-engine.js`（全部 `14` 套 `.moc3` 的 `PHYSICS_PROFILES`、支持 `Legendary_Adventurer` `[-10, 10]` 半量程缩放与常服隐藏帽/披风时的 `Uint8Array` 动态自由度掩码，保持 `P-0..P-3` 四档手感、稳态 `< 0.15ms/帧` 与 `0` 逐帧堆分配）及 `js/motion-choreography.js`（`PHYSICS_OUTPUT_PARAM_IDS` 并集覆盖 14 模型）；在 `js/choreography-director.js` 与 `js/live2d-stage.js` 按当前激活承载模型动态构建动作池——`BeastEars` 解锁 `00_Excite_02`（`2.33s`），`Evening_Dress` 解锁 `102_めぐみん`（`0.1s` Wink 姿态平滑插值定格、抑制 `im.eyeBlink` 冲掉左眼 Wink 并放行原生星光 `PARAM_LIGHT`），切回其余 `12` 套模型自动收敛为 `19×9`，且 `14/14` 模型保持 `00_Skill_02` 爆裂虚脱闭眼保护与 `wLipSync` 口型同步。
  - 相关文件：`Megumin_Live2D_Studio/js/physics-engine.js`、`Megumin_Live2D_Studio/js/motion-choreography.js`、`Megumin_Live2D_Studio/js/choreography-director.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`。
  - 覆盖规则与 AC：R05, R06 / AC04, AC05。
  - 当前状态：`2026-12-13` 已完成并闭环实机 WebGL UAF 守卫（`setProfile` 清空旧 `_lastCoreModel` + `isCoreModelAlive` 守卫 + `_mountLoadedModel` 传入新 `coreModel: cm`）：`14/14` `.moc3` 实模绑定 `0` 缺失/`0` 零位移，`10k` 帧 `17-DOF` `0.00183ms/帧`，`00_Excite_02` / `102_めぐみん`（Wink `eyeL=0` + `PARAM_LIGHT=26.457`）动态解锁收敛正常，4 模块裸 `jsc -m` 与 `test_ac04_*`/`test_ac05_*` 全绿。
  - 复核命令（预期 `4` 个模块裸 `jsc -m` 通过、`test_ac04_*` 与 `test_ac05_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in physics-engine motion-choreography choreography-director live2d-stage; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac04 -k ac05 -v
```

- [x] T7-04 统一脚底基线归一化取景、`全身 / 半身` 缓动镜头、播音立即 `interrupt()` 打断换装与 `switchSeq` 零泄漏热切
  - 目标：在 `js/live2d-stage.js` 基于 `14` 模型实测 `min_y_default` 与恒定 `PartHead.cy = 1492.63` 实现固定世界跨度 `full`（统一屏幕地板线对齐 + 常服摘戴帽/兽耳零缩放跳动 + `Legendary_Adventurer` 高帽大法袍完整入画）与 `half`（腰线至帽尖半身特写）取景公式、`>= 250ms` 三次缓动过渡与 `localStorage` 持久化；实现单调 `switchSeq` 互斥串行化模型热切与旧模型 `removeChild` + `destroy({ children: true, texture: true, baseTexture: true })` WebGL 纹理彻底销毁；用户手动触发换装且处于播音/流式对话中时，先调用 `DialogueController.interrupt()` 立即停音、取消流与预取、口型归零后再执行换装，连续 `>= 15` 次热切保持 `AudioContext` / `voiceSourceBus` / `wlipsyncNode` 单实例零重建。
  - 相关文件：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`。
  - 覆盖规则与 AC：R07, R08, R15 / AC06, AC07。
  - 当前状态：`2026-12-13` 已完成并经离线 + 实机 Chrome `1440×900` 复核：`11/11` 服装 `full` 地板线误差 `0.0px`（`805.6px`）、`full <-> half` `320ms` 缓动单调收敛、播音中途手动切女仆装 `interrupted=true` 瞬时停音归零、连续 `21` 次热切 `20/20` 完整销毁且 `AudioContext` 增量 `0`，裸 `jsc -m` 与 `test_ac06_*`/`test_ac07_*`（含跨载体 UAF 回归）全绿。
  - 复核命令（预期裸 `jsc -m` 通过、`test_ac06_*` 与 `test_ac07_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in live2d-stage dialogue-controller; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac06 -k ac07 -v
```

- [x] T7-05 多预设零 GC 换装视觉特效引擎（`4+1` 预设）与可选 WebAudio 程序化合成魔力音效
  - 目标：在 `js/live2d-stage.js` 实现预分配环形对象池（稳态逐帧 `0` 堆分配）的换装特效引擎，内置 `crimson_magic_circle`（红魔爆炎魔法阵）、`starry_smoke`（星光烟雾）、`flame_burst`（红魔烈焰迸发）、`petal_swirl`（绯樱花瓣旋风）与 `none`（无特效）共 `5` 档预设；整套换装在特效遮罩峰值窗口（约 `350ms`）替换底层模型遮蔽加载闪烁并衔接亮相动作，常服同载体单槽配饰切换播放紧凑局部闪光（约 `400ms`）；配套默认关闭、可开关的纯 WebAudio 振荡器/滤波器程序化魔力合成音效（零外部音频文件）。
  - 相关文件：`Megumin_Live2D_Studio/js/live2d-stage.js`。
  - 覆盖规则与 AC：R09 / AC08。
  - 当前状态：`2026-12-13` 已完成并经裸 `jsc -m` 与 Chrome WebGL 复核：`96` 粒子 SoA 预分配对象池 `5k` 帧零重分配（`0.0012ms/帧`），`4+1` 预设峰值替换回调与局部单槽特效、默认关闭纯 WebAudio 合成音效全部通过，`test_ac08_*` 双 Python 全绿。
  - 复核命令（预期裸 `jsc -m` 通过、`test_ac08_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/live2d-stage.js
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac08 -v
```

- [x] T7-06 `L0/L1` 实时着装感知注入、`IncrementalSegmentStreamParser` 顶层 `costume_action` 流式解析、`90%–100%` 傲娇照换与情境自主换装
  - 目标：在 `server.py` 支持 `POST /api/chat/stream` 与 `POST /api/chat` 可选 `costume_state` 字段（缺失回退 `school_outfit`），校验后将 `[当前装扮状态]`（主服装、外观、常服 3 槽明细与合法衣橱 ID）拼入 `dynamic_context`（保持 `messages[0]` `persona.txt` 静态前缀缓存），并在 `StudioHTTPServer` 会话账本维护最近换装、连续请求与自主换装冷却（不改动 `SQLiteMemoryStore` 4 表结构与既有数据）；扩展 `llm_client.py` `IncrementalSegmentStreamParser` 支持顶层 `"costume_action"`（位于 `"segments"` 之前或之后均可，语音段保持逐段闭合 `0ms` 额外延迟流式吐出，`costume_action` 经白名单与 `planSlotTransition` 归一化后随 `done` 事件下发，非法值静默降级不丢语音段，`mock` 模式提供确定性触发）；升级 `prompts/persona.txt`（严格遵守 `cp932`、`30..95` 字长与 `BAD_JA_WORDS` 禁词表，零 `'べ、別に'`）落实 `90%–100%` 傲娇/害羞照换、上一轮 `refuse_tsundere` 后连续要求 `100%` 强制照换及冷却门控（`>= 10 min` 且 `>= 3` 轮）的情境自主换装；`js/dialogue-controller.js` 在收到当轮 `costume_action` 时协同特效执行换装，**严禁调用 `interrupt()` 自我打断当轮自身 TTS 播音**。
  - 相关文件：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/js/dialogue-controller.js`。
  - 覆盖规则与 AC：R10, R11 / AC09, AC10。
  - 当前状态：`2026-12-13` 已完成并经离线 + 真实 `deepseek-chat` 复核：`messages[0]` 前缀缓存与 `SQLiteMemoryStore` 4 表零改动，流式前置/后置/非法 `costume_action` 与 `test_task2_bilingual_persona.py` / `test_ac09_*` / `test_ac10_*` 全绿；真实 `deepseek-chat` `22` 样本首轮照换 `21/22 = 95.45%`、次轮保底 `100%`（`1/1`）、自主换装与冷却抑制生效且当轮 TTS 零自我打断（`turnDelta=1`）。
  - 复核命令（预期双 Python `py_compile` 与裸 `jsc -m` 通过、`persona.txt` 既有契约与 `test_ac09_*` / `test_ac10_*` 全绿）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile Megumin_Live2D_Studio/server.py Megumin_Live2D_Studio/llm_client.py
done
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/dialogue-controller.js
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac09 -k ac10 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task2_bilingual_persona.py' -v
```

- [x] T7-07 工作台「👗 换装衣橱」抽屉、常服 `3` 槽栏、`全身/半身` 按钮、特效选择器（`1440×900` 零重叠）与 `48` 个 `window.__MEGUMIN_STUDIO__` 契约钩子
  - 目标：在 `index.html` 与 `style.css`（`0` 处危险 HTML API）落地「👗 换装衣橱」`#wardrobeCard`（`#costumeGrid` `11` 套主服装卡片与 `localStorage` `megumin_costume_state_v1` 持久化，未设置时默认 `school_outfit`）、仅在 `standard` 激活的 `#standardSlotBar` `3` 槽配饰控制栏（佩戴 `wizard_hat` 或 `beast_ears` 其一时 UI 锁止另一项 `.slot-locked` 并提示先摘除）、舞台右上 `#btnFrameFull` / `#btnFrameHalf`（`全身 / 半身`，持久化至 `megumin_camera_mode_v1`）、`#costumeVfxBar` 特效预设选择器 `#costumeVfxSelect` 与一键试演按钮 `#btnPreviewCostumeVfx` 及合成音效开关 `#chkCostumeSfx`（持久化至 `megumin_costume_vfx_v1`）、以及 `🧪 动作预演` 动态专属动作项（`00_Excite_02` / `102_めぐみん`），确保 `1440×900` 视口下全部面板展开时零重叠；在保留既有 `40` 个 `window.__MEGUMIN_STUDIO__` 钩子不变的前提下新增 `8` 个钩子（`getCostumeCatalog`、`getCostumeState`、`setCostume`、`setStandardSlot`、`getCameraMode`、`setCameraMode`、`setCostumeVfxPreset`、`previewCostumeVfx`）达精确 `48` 个钩子。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：R08, R09, R12 / AC11。
  - 当前状态：`2026-12-13` 已完成并经静态/行为与 Chrome `1440×900` 复核：`STUDIO_UI_AND_48_HOOKS_OK 48`，`0` 处危险 HTML API，展开 `#wardrobeCard` + `#standardSlotBar` 实测 `overlapPx2 === 0`，`test_ac11_*` 双 Python 全绿。
  - 复核命令（预期危险 HTML API 命中 `0`、钩子数精确 `48`、`test_ac11_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

studio = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
xss_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
for p in [studio / "index.html", *sorted((studio / "js").glob("*.js"))]:
    assert not xss_re.search(p.read_text(encoding="utf-8")), f"dangerous HTML sink in {p}"
html = (studio / "index.html").read_text(encoding="utf-8")
blk = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
assert blk, "missing __MEGUMIN_STUDIO__ block"
hooks = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", blk.group(1), flags=re.M)
for new_h in ("getCostumeCatalog", "getCostumeState", "setCostume", "setStandardSlot", "getCameraMode", "setCameraMode", "setCostumeVfxPreset", "previewCostumeVfx"):
    assert new_h in hooks, f"missing hook {new_h}"
assert len(hooks) == 48, f"expected 48 hooks, got {len(hooks)}"
print("STUDIO_UI_AND_48_HOOKS_OK", len(hooks))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task7_costume_system.py' -k ac11 -v
```

- [x] T7-08 `test_task7_costume_system.py`、旧钩子计数最小对齐、双 Python + `8/8` `jsc -m` 全量回归、宿主机在线 E2E（隔离库 + 生产恢复零污染）与实施交接
  - 目标：编写 `Megumin_Live2D_Studio/tests/test_task7_costume_system.py`（100% 标准库 + 裸 `jsc -m`），并仅在 `test_task4_exhausted_and_audio_dynamics.py` 的 `test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks` 方法体内（保持顶层 `EXPECTED_40_STUDIO_HOOKS` 不变）与 `test_task5_streaming_and_zero_desync.py` 的 `ALIGNED_LEGACY_METHODS` + `test_ac01` 将精确 `40` 钩子断言最小非削弱对齐为「`EXPECTED_40_STUDIO_HOOKS` 完整子集 + 总钩子数 `48`」（其余 `9/11` 份既有测试文件保持 SHA-256 零改动）；双 Python（`3.12.14` 与 `3.14.6`）运行全量 `unittest discover`（`> 151` 用例 `0` 失败 `0` 跳过）与 `8/8` 裸 `jsc -m` 全绿；按 [runbook.md](runbook.md) §2.2、§4–§6.1 清理残留 `:8796`、保留 `:18761` 热显存、以 `/tmp/megumin_task7_e2e.sqlite3` 热重载 `:8790` 执行真实 `deepseek-chat` + MLX `8bit` + Chrome `1440×900` 全链路 E2E 并恢复生产 `:8790`（验证正式 `data/memory.sqlite3` `logical_sha256` 零变化）；回填 [checklist.md](checklist.md) `AC01..AC14`，更新 `README.md`、`doc/project-config.md`、`doc/handoffs/README.md`（末尾追加）与 `doc/handoffs/2026-12-13-task7-implemented.md`，复跑 `T7-00`、`T6-00`、`T4-00` 全退出码 `0`。
  - 相关文件：`Megumin_Live2D_Studio/tests/test_task7_costume_system.py`、`Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`、`doc/task7/{tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-13-task7-implemented.md`。
  - 覆盖规则与 AC：R02, R13, R14, R15, R16 / AC12, AC13, AC14。
  - 当前状态：`2026-12-13` 全部完成并验收闭环：`UNTOUCHED_9_TESTS_OK 9`，双 Python（`3.12.14` `59.541s` 与 `3.14.6` `59.759s`）`183/183 OK`（`151` 既有 + `32` 新增，含 `2` 项实机 WebGL UAF 回归）、`8/8` 裸 `jsc -m` 全绿；宿主机 Chrome `1440×900` + Apple MLX `8bit` + 真实 `deepseek-chat` 全链路 E2E（`6` 张实拍截图目视复核、`21/22 = 95.45%` 傲娇照换率）全部通过，`:8796` 已清理，生产 `:8790`（PID `82875`）与 `:18761`（PID `74371` 全程不变）在线，正式库 `logical_sha256=1d8389339b0e0007` 零污染；交接与全历史门禁（`T7-00`/`T6-00`/`T4-00`/`T3-00`/`T2-00`/`T1-00`）全部退出码 `0`。
  - 复核命令（预期 `9` 份未对齐旧测试 SHA-256 零改动、双 Python 全量单测 `OK`、`8/8` `jsc -m` 全绿、生产 `:8790`/`:18761` 在线且正式库 `integrity=ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, pathlib

tdir = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio/tests")
untouched_9 = {
    "test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "test_task2_rag_eval_matrix.py": "2549a248f2b2d675c91283b4f01e449f0dfb146a00d3e8191efe34513672587d",
    "test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "test_tts_low_latency.py": "cc5d35252b0618e866fed2f77437291b2c8756861ece20a0d031ed60f1311e7a",
}
for name, sha in untouched_9.items():
    assert hashlib.sha256((tdir / name).read_bytes()).hexdigest() == sha, f"untouched test altered: {name}"
print("UNTOUCHED_9_TESTS_OK", len(untouched_9))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0])'
```
