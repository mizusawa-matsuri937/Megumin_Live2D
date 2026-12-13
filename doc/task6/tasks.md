# Task 6：KonoFan 同源 8 套缺腿/缺脚 Live2D 模型补全、异源 c001 清理与多姿态视觉检视 执行阶段

本文件按可独立复核的阶段拆分 Task 6，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用（工程底座见 [project-config.md](../project-config.md)，Task 5 已验收基线见 [doc/task5/tasks.md](../task5/tasks.md)）。截至 `2026-12-13`：**`T6-00`–`T6-07` 与 `AC00`–`AC12`（`13/13`）已全部实施并验收闭环**——`14/14` 全动作 Cubism Core 压测全绿（含新年和服全宽袖振袖重制、`00_Wait_01` 待机姿态与其他 `13` 套服装 `1:1` 同步、`minY=-1787.20`、`extrap=[-1838.43, -1775.15]` 零违规）、确定性图集跨 Python 3.12/3.14 字节一致、用户视觉 Hold-Point 已原话签收且真实 Chrome 158 WebGL 1:1 终审通过、双 Python 全量回归 `151/151` + `8/8` 裸 `jsc -m` 全绿。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；绝不读取 `Megumin_Live2D_Studio/.env`；回环 `curl` 一律带 `--noproxy 127.0.0.1`；不执行 `git commit` / `git push` / 改写历史（基线提交 `eea6243`）；宿主机 Python `3.14` 一律写绝对路径 `/Users/aqua_night/.local/bin/python3`（→ `python3.14`），因为沙盒外交互 Shell 的 `PATH` 会把裸 `python3` 解析到 `/Users/aqua_night/.venvs/global/bin/python3`（`3.11.15`）。Task 6 实施期工具统一位于仓库根 `tools/task6/`（置于 Studio 之外：既有 `test_task3/4/5` 对 `Megumin_Live2D_Studio/**/*.py` 做标准库白名单 AST 扫描，且宿主机 `python3` `3.14` 无 numpy；工具以标准库 `zlib` + `struct` 为主、numpy 仅作可选加速；预览前端 `tools/task6/preview/` 不进入 Studio `js/`，保持恰好 `8` 个模块），新增测试为 `Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`（方法名 `test_acNN_*`，下文 `-k acNN` 精确选取），审阅交付包位于 `Megumin_Live2D_Studio/data/task6_review/`（受 `data/` `404` 白名单保护）。

规划期基线事实（`2026-12-12` 只读实测）：仓库已由用户初始化 Git（`eea6243`，`main` = `origin/main`，`.gitignore` 忽略 `classified/`、`Megumin_Live2D_Studio/data/backups/`、`Megumin_Live2D_Studio/data/*.sqlite3`）；因此 `doc/task5/tasks.md` `T5-00` 门禁在 `assert not (root / ".git").exists()` 处退出码 `1`，全量单测为 `134/137`（`2026-12-12` 宿主机实跑：`.venv_qwen` `3.12.14` 与 `/Users/aqua_night/.local/bin/python3` `3.14.6` 均为 `Ran 137 tests ... FAILED (failures=3)`，日志 `/tmp/megumin_task6_plan_unittest_312.log`、`/tmp/megumin_task6_plan_unittest_314.log`；沙盒内因无回环端口绑定另有 `32` 个端口类错误，不作为基线）（仅 `test_task3_choreography_director.py:215`、`test_task4_exhausted_and_audio_dynamics.py:217`、`test_task5_streaming_and_zero_desync.py:292` 三处 `.git` 不存在断言失败）。该失败由 Git 初始化引起而非 Task 6，按 board `#8` 裁定在 `T6-01` 备份、`T6-07` 最小非削弱对齐后恢复全绿。

- [x] T6-00 五文件方案、Task 7 路线图锁定与 `AC00` 确定性门禁（计划文件规范 / `AC00`）
  - 目标：`doc/task6/` 五文件结构与双向映射合规；入口文档（`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-12-task6-plan-finalized.md`）同步；`52` 处只读/历史锚点（Task 5 `46` 处 + `doc/task5/` 五文件 + `2026-12-12-task5-implemented.md`）与 `doc/handoffs/README.md` `14` 条历史行零改动；规划期 `classified/Megumin/` `15` 个模型目录与 `Megumin_Live2D_Studio/` `97` 个受控文件聚合摘要零改动；`eea6243` 仍在 `HEAD` 历史中且规划期无新增提交（不断言 `.git` 不存在）。
  - 相关文件：`doc/task6/{spec,design,tasks,checklist,runbook}.md`、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-12-task6-plan-finalized.md`。
  - 覆盖规则与 AC：R01, R12, R14 / AC00。
  - 当前状态：`2026-12-12` `ops-author` 自检实跑下方门禁退出码 `0`（输出见 [checklist.md](checklist.md) `AC00` 自检记录），待 `verifier` 独立复核；已完成。
  - 复核命令（只读；预期末行 `T6_00_AC00_PLAN_GATE_OK ...`、退出码 `0`；规划期 `phase=planning`，`T6-01` 创建备份后自动切换 `phase=implementation` 并改为校验备份清单）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T6_00_GATE'
import hashlib, json, pathlib, re, sqlite3, stat, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
cls_root = root / "classified/Megumin"
docs = [f"doc/task6/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
entry_docs = ["README.md", "doc/project-config.md", "doc/handoffs/README.md", "doc/handoffs/2026-12-12-task6-plan-finalized.md"]
venv_py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
jsc_bin = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
bt1 = chr(96)
bt3 = bt1 * 3
unrun = "计划，" + "未执行"
fence_re = re.compile("^" + bt3 + r"([A-Za-z0-9_-]*)[ \t]*\n([\s\S]*?)^" + bt3 + r"[ \t]*$", re.M)
inline_re = re.compile(bt1 + "([^" + bt1 + r"\n]+)" + bt1)
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
heredoc_re = re.compile(r"<<-?'?([A-Za-z_][A-Za-z0-9_]*)'?[^\n]*\n([\s\S]*?)\n\1[ \t]*(?:\n|$)")
ph_re = re.compile(r"\b(?:" + "|".join(["TO" + "DO", "TB" + "D", "XX" + "X", "FIX" + "ME"]) + r")\b|\{\{|\}\}|<" + "placeholder", re.I)
sk_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
kv_re = re.compile(r"\b(?:DEEPSEEK|LLM)" + r"_API_KEY\s*=\s*['\"]?[A-Za-z0-9._-]{8,}")
counts = {"bash": 0, "python": 0, "js": 0, "json": 0, "mermaid": 0}
py_batch = []

def strip_fences(txt):
    return fence_re.sub("", txt)

for rel in docs + entry_docs:
    p = root / rel
    assert p.is_file() and p.stat().st_size > 0, f"missing {rel}"
    txt = p.read_text(encoding="utf-8")
    assert not ph_re.search(strip_fences(txt)), f"placeholder in {rel}"
    assert not sk_re.search(txt) and not kv_re.search(txt), f"secret-like literal in {rel}"
    for target in link_re.findall(inline_re.sub("", strip_fences(txt))):
        t = target.strip().split()[0].split("#", 1)[0]
        if t and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", t):
            assert (p.parent / t).resolve().exists(), f"broken link {rel}: {target}"
    for m in fence_re.finditer(txt):
        lang, body = (m.group(1) or "").lower(), m.group(2)
        where = f"{rel}:{lang}"
        if lang in ("bash", "sh", "zsh"):
            counts["bash"] += 1
            active = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            assert active and active[0] == "cd /Users/aqua_night/codex_project/Megumin_Live2D", f"bash must start with cd in {where}"
            r = subprocess.run(["/bin/zsh", "-o", "BANG_HIST", "-o", "NOMATCH", "-n"], input=body, text=True, capture_output=True)
            assert r.returncode == 0, f"zsh -n failed in {where}: {r.stderr}"
            shell_only = heredoc_re.sub("HEREDOC", body)
            for ln in shell_only.splitlines():
                if re.search(r"\bcurl\b", ln) and "127.0.0.1" in ln:
                    assert "--noproxy 127.0.0.1" in ln, f"loopback curl without --noproxy in {where}: {ln}"
            assert not re.search(r"\$" + r"T\b", shell_only), f"dollar-T shorthand in {where}"
            for tag, hbody in heredoc_re.findall(body):
                if "PY" in tag.upper() or "GATE" in tag.upper():
                    py_batch.append((f"{where}:{tag}", hbody))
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
        elif lang == "mermaid":
            counts["mermaid"] += 1
            head = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("%%")][0].split()[0]
            assert head in ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "stateDiagram", "classDiagram", "erDiagram"), f"mermaid type {head} in {where}"
            assert not re.search(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>", body), f"html tag in mermaid {where}"
        else:
            assert lang in ("", "text"), f"unchecked fence language {lang!r} in {where}"

driver = (
    "import ast, json, sys, warnings\n"
    "items = json.loads(sys.stdin.read())\n"
    "with warnings.catch_warnings():\n"
    "    warnings.simplefilter('error', SyntaxWarning)\n"
    "    for name, code in items:\n"
    "        compile(ast.parse(code, filename=name), name, 'exec')\n"
)
for exe in (venv_py, "/Users/aqua_night/.local/bin/python3"):
    r = subprocess.run([exe, "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr}"

spec = strip_fences((root / "doc/task6/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 15)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 13)]
assert [a for a, _ in ac_rows] == exp_acs, f"AC order mismatch {ac_rows}"
assert ac_rows[0][1].strip() == "计划文件规范", "AC00 rule column"
spec_map = {a: re.findall(r"R\d{2}", c) for a, c in ac_rows[1:]}
locked_map = {
    "AC01": ["R01", "R02"], "AC02": ["R03"], "AC03": ["R04", "R09"], "AC04": ["R05"],
    "AC05": ["R06"], "AC06": ["R07"], "AC07": ["R08"], "AC08": ["R10"], "AC09": ["R11"],
    "AC10": ["R11"], "AC11": ["R01", "R13"], "AC12": ["R12", "R14"],
}
assert spec_map == locked_map, f"spec AC->Rule map drifted from board #1 lock: {spec_map}"
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "rules not covered by AC01..AC12"

design = (root / "doc/task6/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T6-{i:02d}" for i in range(0, 8)]
roadmap = ["已核实", "默认设计值", "估算值", "stateDiagram-v2", "wizard_hat", "beast_ears", "00_Excite_02", "102_めぐみん", "costume_action", "tools/task6/", "8796"]
for tok in exp_rules + exp_acs + exp_tasks + roadmap:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design missing {tok}"

tasks = strip_fences((root / "doc/task6/tasks.md").read_text(encoding="utf-8"))
rows = re.findall(r"^- \[([ xX])\] (T6-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order {rows}"
locked_cov = {
    "T6-00": ({"R01", "R12", "R14"}, {"AC00"}),
    "T6-01": ({"R01", "R02", "R03"}, {"AC01", "AC02"}),
    "T6-02": ({"R04", "R09"}, {"AC03"}),
    "T6-03": ({"R05"}, {"AC04"}),
    "T6-04": ({"R06"}, {"AC05"}),
    "T6-05": ({"R07", "R08"}, {"AC06", "AC07"}),
    "T6-06": ({"R10", "R11"}, {"AC08", "AC09", "AC10"}),
    "T6-07": ({"R12", "R13", "R14"}, {"AC11", "AC12"}),
}
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T6-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T6-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs one status and one coverage line"
    assert (unrun in blk) == (mark == " "), f"{sid} status/lifecycle mismatch"
    got = (set(re.findall(r"R\d{2}", cov[0])), set(re.findall(r"AC\d{2}", cov[0])))
    assert got == locked_cov[sid], f"{sid} coverage drifted {got}"
    if sid == "T6-00":
        t00_checked = mark == "x"
    else:
        impl_r |= got[0]
        impl_a |= got[1]
        if mark == "x":
            checked_biz.append(sid)
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), "implementation stages must cover R01..R14 and AC01..AC12"

chk = strip_fences((root / "doc/task6/checklist.md").read_text(encoding="utf-8"))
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
assert t00_checked and ac00_checked, "T6-00 and AC00 must be checked"

readme = (root / "README.md").read_text(encoding="utf-8")
assert "doc/task6/spec.md" in readme and "2026-12-12-task6-plan-finalized.md" in readme, "README not pointing to Task 6 plan"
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
}
assert len(anchors) == 52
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
]
hlines = (root / "doc/handoffs/README.md").read_text(encoding="utf-8").splitlines()
last = -1
for fname, sha in hist_rows:
    idx = [i for i, ln in enumerate(hlines) if f"[{fname}]({fname})" in ln and hashlib.sha256(ln.encode("utf-8")).hexdigest() == sha]
    assert idx and idx[0] > last, f"historical handoff row altered: {fname}"
    last = idx[0]
new_rows = [i for i, ln in enumerate(hlines) if "[2026-12-12-task6-plan-finalized.md](2026-12-12-task6-plan-finalized.md)" in ln]
assert len(new_rows) == 1 and new_rows[0] > last, "task6 plan-finalized row must be appended after the 14 historical rows"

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

def cls_skip(rel, p):
    return p.name == ".DS_Store"

def studio_skip(rel, p):
    parts = rel.split("/")
    return (p.name in (".env", ".DS_Store") or "__pycache__" in parts or parts[0] == "logs"
            or rel.startswith(("data/memory.sqlite3", "data/mock_memory", "data/backups/task6_baseline/"))
            or rel.endswith(("-wal", "-shm")))

protected = {
    "02_Casual_Seasonal/Megumin_School_Outfit": (36, "e9ea8bc8ed45dcb4c542cbf5bfa48497aa94e4461cc04b9d218fe1f752233299"),
    "02_Casual_Seasonal/Megumin_Pajamas": (35, "525eeaa6c63fd98983a9840f7e8594f3c4546b80097c2abbff338359ad8a8a55"),
    "03_Event_Limited/Megumin_Cafe_Worker": (35, "45ed9b73c9e9127be93781445efe1b4cb519e87f075bbc12e2f60b5c8b0cd290"),
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show": (36, "fa1fe25374c071a8a0ea57d6d9c5ad22e472983bacbb65a3df16a1030e2d54f9"),
    "03_Event_Limited/Megumin_Legendary_Adventurer": (35, "1591a3e0245674e47137332289bbd94b477b8df7cb745f70529e2df321950729"),
    "03_Event_Limited/Megumin_Maid_Matching_Pose": (35, "326cac18e86de139a4cb75475c7b4e040f4a228317350dbef147b38f3c02f647"),
}
targets = {
    "01_Standard_Variants/Megumin_Standard": (35, "2943aab637b3965e700544955fa42c65f9a94ff1b099e8e32b019ff6281cc85e"),
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": (35, "19c6577a1f5f2340a5b7d1cf9c45d0a5518b1360d1cf87ade3abf6384fbbd5f4"),
    "01_Standard_Variants/Megumin_Standard_Eyepatch": (35, "6ae18aef1154a260a412b4ec6388ab3fd3a2fca3a8100c1a7152ec8c972558f1"),
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": (36, "9b527e1b0bd97c908de7b44e6d5b5f2fd1ce3b27372794fc7e7c294ed9832329"),
    "02_Casual_Seasonal/Megumin_Winter_Outfit": (35, "edec58a1878ffbad8c2480a8e482a5e85ed1d52f46198866e2c14d5e161b7f28"),
    "02_Casual_Seasonal/Megumin_Swimsuit": (35, "9e17e812659e4132ce2400c80ac48878bae95319072e08ff0aacf00b5adfe3ee"),
    "02_Casual_Seasonal/Megumin_Bath": (35, "794dc9ee01e44f4f9be7241b28421410155d466836224e8168e992734c1c2816"),
    "03_Event_Limited/Megumin_New_Year_Kimono": (35, "081a3dcdeff12afe1b77a26a91b20ff67b8fc7448fc58fe20e23024aedcd1a7a"),
    "04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001": (19, "7e488d23986d4ccba3aaa71d0afe928726234415e2aa1a29d632dfa5b018511b"),
}
for rel, exp in protected.items():
    assert tree_digest(cls_root / rel, cls_skip) == exp, f"R03 protected model altered: {rel}"
bdir = studio / "data/backups/task6_baseline"
phase = "implementation" if bdir.exists() else "planning"
models = sorted(p.parent for p in cls_root.glob("*/*/*.model3.json"))
target_changed = 0
for rel, exp in targets.items():
    d = cls_root / rel
    if not d.exists() or tree_digest(d, cls_skip) != exp:
        target_changed += 1
studio_snapshot = (97, "0c248ab6da2fe8b89577fe628256f3ed986207522469321b5332258ccc11079c")
studio_changed = int(tree_digest(studio, studio_skip) != studio_snapshot)
backups = 0
if phase == "planning":
    assert target_changed == 0, "classified target models changed before task6_baseline backup exists"
    assert studio_changed == 0, "Megumin_Live2D_Studio changed during planning"
    assert len(models) == 15, f"expected 15 model dirs before T6-01, got {len(models)}"
else:
    manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
    for rel, meta in manifest.items():
        assert ".env" not in rel and ".env" not in meta["backup_file"]
        raw = (bdir / meta["backup_file"]).read_bytes()
        assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
    backups = len(manifest)
    assert backups == 38, f"task6_baseline must hold 38 entries, got {backups}"
    assert len(models) in (14, 15), f"unexpected model dir count {len(models)}"

snap = studio / "data/backups/memory.sqlite3.pre_task5.bak"
assert stat.S_IMODE(snap.stat().st_mode) == 0o444, "pre_task5 snapshot must stay 0444"
with sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True) as conn:
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

base_commit = "eea62436e870ad9198cb7510a8378cf1aa01c2ee"
git_new = -1
if (root / ".git").exists():
    r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", base_commit, "HEAD"], text=True, capture_output=True)
    assert r.returncode == 0, "baseline commit eea6243 missing from HEAD history (history rewritten?)"
    git_new = int(subprocess.run(["git", "-C", str(root), "rev-list", "--count", base_commit + "..HEAD"], text=True, capture_output=True, check=True).stdout.strip())
    if phase == "planning":
        assert git_new == 0, f"{git_new} commit(s) after eea6243 during planning; only a user-authorized committer may advance base_commit"
assert not (studio / "package.json").exists()
assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"

print(f"T6_00_AC00_PLAN_GATE_OK docs={len(docs)} entry_docs={len(entry_docs)} rules={len(rules)} acs={len(ac_rows)} "
      f"stages={len(rows)} readonly_anchors={len(anchors)} handoff_rows={len(hist_rows)}+1 phase={phase} "
      f"models={len(models)} protected={len(protected)} target_changed={target_changed} studio_changed={studio_changed} "
      f"backups={backups} git_new_commits={git_new} blocks={counts}")
T6_00_GATE
```

- [x] T6-01 `task6_baseline/` 基线备份与异源 `c001` 清理
  - 目标：按 [runbook.md](runbook.md) §1 将 `8` 套目标模型的 `.moc3` + `.model3.json`（`16` 份）、`04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001/` 全部 `19` 个文件、`3` 份含 `.git` 断言的测试文件共 `38` 项备份至 `Megumin_Live2D_Studio/data/backups/task6_baseline/`（`.bak` `0o444` + `manifest.sha256.json`）；校验通过后按 §2 删除 `c001` 及空父目录，使活跃模型收敛为 `14` 个。
  - 相关文件：`Megumin_Live2D_Studio/data/backups/task6_baseline/`、`classified/Megumin/04_Other_Source_FullBody/`。
  - 覆盖规则与 AC：R01, R02, R03 / AC01, AC02。
  - 当前状态：`2026-12-13` 已完成并经双 Python 复核：`TASK6_BASELINE_BACKUP_OK 38 99e1082e3d7b9114dfe017d8ae0b6d975d4173cf11e54dea041b18593b4461d5`（全部 `0o444`），`C001_REMOVED_OK 19 active_models= 14`，`T6_01_BACKUP_AND_C001_CLEANUP_OK 38 14`，`C001_CLEANUP_OK 14 {'01_Standard_Variants': 4, '02_Casual_Seasonal': 5, '03_Event_Limited': 5} c001_backups=19`；另增独立不可变 `task6_motion_baseline/` 备份（`TASK6_MOTION_BASELINE_BACKUP_OK 161`，manifest `736ac2ac39799479b2634086f332533106e58c8066c8ff70a9f840790e3d9772`，全部 `0o444`，原 `38` 项 `task6_baseline/` 零改动），`test_ac01_*` / `test_ac02_*` 双 Python 全绿。
  - 复核命令（只读；预期 `T6_01_BACKUP_AND_C001_CLEANUP_OK 38 14`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, stat
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
bdir = root / "Megumin_Live2D_Studio/data/backups/task6_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
assert len(manifest) == 38, len(manifest)
for rel, meta in manifest.items():
    bak = bdir / meta["backup_file"]
    raw = bak.read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], rel
    assert stat.S_IMODE(bak.stat().st_mode) == 0o444, rel
assert sum(1 for rel in manifest if "/Megumin_Kouma_FullBody_c001/" in rel) == 19
assert not (root / "classified/Megumin/04_Other_Source_FullBody").exists()
models = sorted((root / "classified/Megumin").glob("*/*/*.model3.json"))
assert len(models) == 14, len(models)
print("T6_01_BACKUP_AND_C001_CLEANUP_OK", len(manifest), len(models))
PY
```

- [x] T6-02 可复用 `.moc3` v2 零偏移修补器、接缝色差标定器与无头 Cubism Core 校验器
  - 目标：落实 [design.md](design.md) 的原位零偏移修补协议：`tools/task6/moc3_graft.py`（`textureNo`、局部顶点、`uv`、同容量 `indices`、`drawOrder` 改写且文件长度与 Section 偏移表不变）、`tools/task6/seam_calibrate.py`（`ΔRGB_mean <= 6.0`）、`tools/task6/texture_synth.py`、`tools/task6/cubism_validate.py` + `tools/task6/cubism_headless.mjs`（`Moc.fromArrayBuffer` / `Model.fromMoc` 与逐帧解算）；`test_task6_leg_graft.py` 只用标准库并经 `importlib.util.spec_from_file_location` 加载工具。
  - 相关文件：`tools/task6/`、`Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`。
  - 覆盖规则与 AC：R04, R09 / AC03。
  - 当前状态：`2026-12-13` 已完成并经双 Python（`3.12` 与 `3.14` 无 numpy）复核：`tools/task6/*.py`（含 `motion_adapt.py` 共 `7` 个）全部 `py_compile` + `--help` 通过，`MJS_SYNTAX_OK`，`STUDIO_STDLIB_SCAN_OK`，`MOC3_ZERO_SHIFT_OK 8`（含白名单 `Megumin_Bath` `ArtMesh18 kf1 @ 0x10c00` `709.0 -> 809.0`），`TASK6_SEAM_CALIBRATE_OK models=8 max_delta=3.52`，`TASK6_MOTION_ADAPT_OK targets=8 updated_files=161 sorted=161 arm_order_05=40`，`test_ac03_*` 双 Python 全绿。
  - 复核命令（预期双 Python 编译通过、`jsc` 语法通过、`test_ac03_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python /Users/aqua_night/.local/bin/python3; do
  "$py_exe" -m py_compile tools/task6/moc3_graft.py tools/task6/seam_calibrate.py tools/task6/texture_synth.py tools/task6/cubism_validate.py tools/task6/render_sheets.py tools/task6/preview_server.py
done
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -e 'checkModuleSyntax(readFile("tools/task6/cubism_headless.mjs")); checkModuleSyntax(readFile("tools/task6/preview/workbench.mjs")); print("MJS_SYNTAX_OK")'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import ast, pathlib, sys; bad = [(str(p), a.name) for p in pathlib.Path("Megumin_Live2D_Studio").rglob("*.py") if "backups" not in p.parts and "__pycache__" not in p.parts for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, ast.Import) for a in n.names if a.name.split(".")[0] in ("numpy", "PIL")]; assert not bad, bad; print("STUDIO_STDLIB_SCAN_OK")'
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac03 -v
```

- [x] T6-03 常服 4 形态选项 A 补腿（`texture_01.png` 合成与批量 `.moc3` 嫁接）
  - 目标：`Megumin_Standard`、`Megumin_No_Hat_or_Cape`、`Megumin_Standard_Eyepatch`、`Megumin_Standard_BeastEars_Variant` 共用同款 `2048×2048` `texture_01.png`（角色右腿白绷带 + 左腿深灰紫过膝袜 + 暖橙棕靴筒明黄翻口长靴），`.moc3` 字节长度与 `task6_baseline` 一致，默认姿态脚底 `minY ∈ [-1813, -1783]`。嫁接用 [design.md](design.md) §1.3 的 `tools/task6/moc3_graft.py --model <模型目录> --plan school_transplant`（先 `--dry-run` 后 `--apply`）。
  - 相关文件：`classified/Megumin/01_Standard_Variants/*/`（`.moc3`、`.model3.json`、`textures/texture_01.png`）。
  - 覆盖规则与 AC：R05 / AC04。
  - 当前状态：`2026-12-13` 已完成并经双 Python 与 v2 1:1 视觉复核：四套共用 `texture_01.png`（`cf9eac4e908557b8...`），各改 `2162 B`，`min_y_default=-1797.62`，`GRAFT_FILES_OK 4`，`test_ac04_*` 双 Python 全绿。
  - 复核命令（只读；预期 `GRAFT_FILES_OK 4`，随后 `test_ac04_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, struct
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
manifest = json.loads((root / "Megumin_Live2D_Studio/data/backups/task6_baseline/manifest.sha256.json").read_text(encoding="utf-8"))
dirs = ["01_Standard_Variants/Megumin_Standard", "01_Standard_Variants/Megumin_No_Hat_or_Cape", "01_Standard_Variants/Megumin_Standard_Eyepatch", "01_Standard_Variants/Megumin_Standard_BeastEars_Variant"]
for rel in dirs:
    d = root / "classified/Megumin" / rel
    moc = next(d.glob("*.moc3"))
    assert moc.stat().st_size == manifest[moc.relative_to(root).as_posix()]["bytes"], f"moc3 length changed {rel}"
    mj = json.loads(next(d.glob("*.model3.json")).read_text(encoding="utf-8"))
    assert mj["FileReferences"]["Textures"] == ["textures/texture_00.png", "textures/texture_01.png"], rel
    head = (d / "textures/texture_01.png").read_bytes()[:33]
    w, h, depth, ctype = struct.unpack(">IIBB", head[16:26])
    assert head[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]) and (w, h, depth, ctype) == (2048, 2048, 8, 6), rel
print("GRAFT_FILES_OK", len(dirs))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac04 -v
```

- [x] T6-04 冬装 `W2` 深巧克力棕毛绒翻口冬靴 + 素足裸腿补全与斗篷 `drawOrder` 核验
  - 目标：`Megumin_Winter_Outfit` 合成 `texture_01.png`（黑色紧身短裤 → 裸腿 → `#5A332B` 系冬靴 + 米白羊羔毛翻口 + 外侧金色小皮扣），`.moc3` 零偏移嫁接，白斗篷遮挡层级正确、脚底 `minY ∈ [-1813, -1783]`；嫁接用 `tools/task6/moc3_graft.py --plan grid`（先 `--dry-run` 后 `--apply`）。
  - 相关文件：`classified/Megumin/02_Casual_Seasonal/Megumin_Winter_Outfit/`。
  - 覆盖规则与 AC：R06 / AC05。
  - 当前状态：`2026-12-13` 已完成并经双 Python 与 v2 1:1 视觉复核：`texture_01.png`（`d6c6746ad26964af...`），改 `1619 B`，`min_y_default=-1800.15`，`ArtMesh143/88/18/25` 遮挡正确，`GRAFT_FILES_OK 1`，`test_ac05_*` 双 Python 全绿。
  - 复核命令（只读；预期 `GRAFT_FILES_OK 1`，随后 `test_ac05_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, struct
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
manifest = json.loads((root / "Megumin_Live2D_Studio/data/backups/task6_baseline/manifest.sha256.json").read_text(encoding="utf-8"))
dirs = ["02_Casual_Seasonal/Megumin_Winter_Outfit"]
for rel in dirs:
    d = root / "classified/Megumin" / rel
    moc = next(d.glob("*.moc3"))
    assert moc.stat().st_size == manifest[moc.relative_to(root).as_posix()]["bytes"], f"moc3 length changed {rel}"
    mj = json.loads(next(d.glob("*.model3.json")).read_text(encoding="utf-8"))
    assert mj["FileReferences"]["Textures"] == ["textures/texture_00.png", "textures/texture_01.png"], rel
    head = (d / "textures/texture_01.png").read_bytes()[:33]
    w, h, depth, ctype = struct.unpack(">IIBB", head[16:26])
    assert head[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]) and (w, h, depth, ctype) == (2048, 2048, 8, 6), rel
print("GRAFT_FILES_OK", len(dirs))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac05 -v
```

- [x] T6-05 泳装与浴巾赤脚补全、新年和服袴摆下白足袋 + 绯鼻绪草履补全
  - 目标：`Megumin_Swimsuit`、`Megumin_Bath` 补全素足裸腿 + 自然站立赤脚；`Megumin_New_Year_Kimono` 在袴摆（`y ≈ -1451`）下方补齐白色分趾足袋 + 红/绯鼻绪草履并延伸至 `y ≈ -1798`（`minY ∈ [-1813, -1783]`），袴摆纹样像素保真并自然覆盖足袋上沿；三套均用 `tools/task6/moc3_graft.py --plan grid`；和服 warp 外推若在 `T6-06` 压测未过，按 [design.md](design.md) §4.3 决策门交用户裁定。
  - 相关文件：`classified/Megumin/02_Casual_Seasonal/{Megumin_Swimsuit,Megumin_Bath}/`、`classified/Megumin/03_Event_Limited/Megumin_New_Year_Kimono/`。
  - 覆盖规则与 AC：R07, R08 / AC06, AC07。
  - 当前状态：`2026-12-13` 已完成并经双 Python 与真实 Chrome WebGL 1:1 视觉复核：泳装（`1948 B`、`minY=-1801.68`、`73401942...`）、浴巾（`1809 B` 含白名单 `ArtMesh18 kf1 @ 0x10c00 709->809` 交叉臂修复、`minY=-1801.66`、`eebfe087...`）、新年和服全宽袖振袖最终版（`801216 B` 零偏移、`changed_bytes=29963`、`.moc3` `e156d919...`、`texture_01.png` `86aa763a...` 含 `ArtMesh21/34` 内侧圆弧肘穹顶、`minY=-1787.20`、`ArtMesh210` `9` keyform 迁移 + `9` 贴图网格/`14` 窄袖条带中性化/`14` 局部 XY 重塑含 `ArtMesh17/73` 肘端内收/`6` 个 `sot[53]` 默认手型参数 + `motion_adapt.py` `00_Wait_01` 待机姿态同步及全量振袖手型适配，全部 `tight_sleeve`/A-B 临时残留已清零），`GRAFT_FILES_OK 3`，`test_ac06_*` 与 `test_ac07_*` 双 Python 全绿。
  - 复核命令（只读；预期 `GRAFT_FILES_OK 3`，随后 `test_ac06_*` 与 `test_ac07_*` 全部 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, struct
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
manifest = json.loads((root / "Megumin_Live2D_Studio/data/backups/task6_baseline/manifest.sha256.json").read_text(encoding="utf-8"))
dirs = ["02_Casual_Seasonal/Megumin_Swimsuit", "02_Casual_Seasonal/Megumin_Bath", "03_Event_Limited/Megumin_New_Year_Kimono"]
for rel in dirs:
    d = root / "classified/Megumin" / rel
    moc = next(d.glob("*.moc3"))
    assert moc.stat().st_size == manifest[moc.relative_to(root).as_posix()]["bytes"], f"moc3 length changed {rel}"
    mj = json.loads(next(d.glob("*.model3.json")).read_text(encoding="utf-8"))
    assert mj["FileReferences"]["Textures"] == ["textures/texture_00.png", "textures/texture_01.png"], rel
    head = (d / "textures/texture_01.png").read_bytes()[:33]
    w, h, depth, ctype = struct.unpack(">IIBB", head[16:26])
    assert head[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]) and (w, h, depth, ctype) == (2048, 2048, 8, 6), rel
print("GRAFT_FILES_OK", len(dirs))
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac06 -k ac07 -v
```

- [x] T6-06 14 模型全动作 Cubism Core 压测、确定性对比图集与独立 `:8796` 检视台实拍
  - 目标：`tools/task6/cubism_validate.py` 对 `14` 套 KonoFan 模型全量 `00_*` 与 `20_Expression_*` 多帧采样（`0` NaN/Infinity、`PartFoot` 无翻转撕裂、遮挡 `renderOrder` 正确）；`tools/task6/render_sheets.py` 产出 `Megumin_Live2D_Studio/data/task6_review/{before_after_8.png,overview_14.png,motion_8x5.png,report.json}`；按 [runbook.md](runbook.md) §4 启动 `tools/task6/preview_server.py`（`127.0.0.1:8796`，不触碰 `:8790` / `:18761`），Chrome `1440×900` 零报错加载并实拍 `chrome_1440x900.png`。
  - 相关文件：`tools/task6/`、`Megumin_Live2D_Studio/data/task6_review/`。
  - 覆盖规则与 AC：R10, R11 / AC08, AC09, AC10。
  - 当前状态：`2026-12-13` 全部完成并通过用户视觉 Hold-Point 终审与和服待机同步：`AC08` **`14/14` 全绿**（`34,773` 帧 `0` NaN/翻转/拉伸/遮挡/交叉臂/强制乱序/垂手违规，新年和服 `minY=-1787.20`、外推带 `[-1838.43, -1775.15] ⊆ [-1840, -1755]`、`band_v=0`、`max_jump=22.52`）；`AC09` 确定性图集重渲通过 `RENDER_DETERMINISTIC_OK 4`（`before_after_8.png` `2173b297...`、`overview_14.png` `303600d0...`、`motion_8x5.png` `55077361...`、`report.json` `4904f3c1...`）；`test_task6_leg_graft.py` 双 Python **`14/14 PASS`**；用户视觉 Hold-Point 原话签收（详见 [checklist.md](checklist.md) `AC10`）并按要求完成新年和服 `00_Wait_01` 与其余 `13` 套服装 `1:1` 同步；独立 `:8796`（PID `31569`，`:8790` PID `68390`、`:18761` PID `74371` 零扰动）经 `wait-verifier` 真实 Chrome 158 WebGL（`2200×1638`、`60 FPS`、`0` 错误）1:1 并排复审通过，最新 `1440×900` 实拍已归档至 `data/task6_review/chrome_1440x900.png`（`7df221e0...`）。
  - 复核命令（预期 `test_ac08_*`、`test_ac09_*`、`test_ac10_*` 全部 `ok`，审阅包 `5` 个文件齐全）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task6_leg_graft.py' -k ac08 -k ac09 -k ac10 -v
ls -la Megumin_Live2D_Studio/data/task6_review/before_after_8.png Megumin_Live2D_Studio/data/task6_review/overview_14.png Megumin_Live2D_Studio/data/task6_review/motion_8x5.png Megumin_Live2D_Studio/data/task6_review/chrome_1440x900.png Megumin_Live2D_Studio/data/task6_review/report.json
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
```

- [x] T6-07 双 Python 回归与 `.git` 断言最小对齐、现网零扰动核验、用户视觉 Hold-Point 与 Task 6 交接
  - 目标：仅对齐 `test_task3_choreography_director.py:215`、`test_task4_exhausted_and_audio_dynamics.py:217`、`test_task5_streaming_and_zero_desync.py:292` 三处 `.git` 不存在断言；`test_task5` 另同步两处模块常量（`UNTOUCHED_6_TEST_SHA256` 中 `test_task3` 新哈希、`ALIGNED_LEGACY_METHODS["test_task4_exhausted_and_audio_dynamics.py"]` 追加 `test_01_stdlib_only_ast_workspace_boundaries_and_39_readonly_anchors`，否则 `test_ac12` 失败），其余既有测试 SHA-256 零改动；双 Python `>= 137` 全绿（含 `test_task6_leg_graft.py`）+ `8/8` 裸 `jsc -m`；`:8790` / `:18761` 全程在线且正式 `data/memory.sqlite3` 零污染；按 [runbook.md](runbook.md) §5 交付用户视觉审阅包并在用户确认后更新 `README.md`、追加 Task 6 实施交接；Task 7 规格保持 [design.md](design.md) 锁定内容。
  - 相关文件：`Megumin_Live2D_Studio/tests/`、`README.md`、`doc/handoffs/`。
  - 覆盖规则与 AC：R12, R13, R14 / AC11, AC12。
  - 当前状态：`2026-12-13` 全部闭环完成（`T6-00`–`T6-07` 与 `AC00`–`AC12` `13/13` 全通过）：三处 `.git` 断言已最小非削弱对齐（改验 Studio 无嵌套 `.git` 且根 `.gitignore` 精确保护 `.env` / `classified/` / `data/backups/` / `data/*.sqlite3`；`test_task3` 新 SHA-256 `89adbc94...` 同步至 `test_task5` 常量，其余 `7` 份既有测试 SHA-256 零改动）；新年和服 `00_Wait_01` 待机同步终版双 Python 全量回归 **`.venv_qwen` 3.12 `151/151 OK`（52.879s）** 与 **`/Users/aqua_night/.local/bin/python3` 3.14 `151/151 OK`（52.799s）**（`0` 失败、`0` 跳过），`8/8` 裸 `jsc -m` 全绿；`:8790` PID `68390`、`:18761` PID `74371`、正式库 `integrity ok turns 50 max_id 318` 零扰动，`git` 新增提交 `0`；已登记用户 Hold-Point 原话签收并更新 [README.md](../../README.md)、[2026-12-13-task6-implemented.md](../handoffs/2026-12-13-task6-implemented.md) 与 [doc/handoffs/README.md](../handoffs/README.md) 末行，通过 `T6-00` 门禁。
  - 复核命令（预期双运行时 `OK`、`8` 次 `jsc` 退出码 `0`、两端口在监听、正式库 `integrity ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0])'
```
