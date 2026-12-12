# Task 5：音频零失步口型修复、端到端亚秒级流式对话与 120fps 零 GC 渲染 执行阶段

本文件按可独立复核的阶段拆分 Task 5，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用。截至 `2026-12-12`：Task 5 全部 `8` 个阶段（`T5-00`–`T5-07`）与 `14` 项验收标准（`AC00`–`AC13`）已实施完成并通过独立审计、双 Python（`3.12.14` / `3.14.6`）`137/137` 全量离线回归、`8/8` 裸 `jsc -m`、两项 E2E 检出加固闭环（board `#35`、`#37`）及宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` 全链路在线验收；生产 `:8790`（PID `68390`）与 `:18761`（PID `74371`）已恢复正式在线态且正式 `data/memory.sqlite3` 逻辑数据零 E2E 污染（`logical_sha256=b7557ff6186fdabe` 与 `memory.sqlite3.pre_task5.bak` 100% 一致）。

约定：所有命令 Shell 为 `zsh`，工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；绝不读取 `Megumin_Live2D_Studio/.env`；回环 `curl` 一律带 `--noproxy 127.0.0.1`。Task 5 新增测试方法统一命名 `test_acNN_<主题>`（`NN` 为两位 AC 编号），使下文 `-k acNN` 可精确选取。

- [x] T5-00 方案五文件、基线备份与只读门禁（计划文件规范 / `AC00`）
  - 目标：`doc/task5/` 五文件结构与双向映射合规；`data/backups/task5_baseline/` 存 `14` 份修改前文件 + `manifest.sha256.json`；`memory.sqlite3.pre_task5.bak` 只读且完整；`46` 处只读/历史锚点与 `doc/handoffs/README.md` `13` 条历史行零改动。
  - 相关文件：`doc/task5/{spec,design,tasks,checklist,runbook}.md`、`Megumin_Live2D_Studio/data/backups/task5_baseline/`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task5.bak`。
  - 覆盖规则与 AC：R01, R02 / AC00。
  - 当前状态：备份已于 `2026-12-12` 实跑（`14` 份、清单 SHA-256 `fc9bbe8b2eb73bd74544f1f401069297b7c720b0a63fa3dab99b6990e31e0786`；SQLite 快照 `184320 B`、`0o444`、`integrity=ok`），`planner` 自检门禁与 `verifier` 独立门禁均于 `2026-12-12` 实跑通过（退出码 `0`，第 1 轮 `3` 项文档缺陷已修复复验，board `#17`–`#19`），已完成。
  - 复核命令（只读；预期末行 `T5_00_AC00_PLAN_GATE_OK ...`、退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'T5_00_GATE'
import ast, hashlib, json, pathlib, re, sqlite3, stat, subprocess, tempfile

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
docs = [f"doc/task5/{n}.md" for n in ("spec", "design", "tasks", "checklist", "runbook")]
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

for rel in docs:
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
            head = [ln.strip() for ln in body.splitlines() if ln.strip()][0].split()[0]
            assert head in ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "classDiagram", "erDiagram"), f"mermaid type {head} in {where}"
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
for exe in (venv_py, "python3"):
    r = subprocess.run([exe, "-c", driver], input=json.dumps(py_batch), text=True, capture_output=True)
    assert r.returncode == 0, f"python compile failed under {exe}: {r.stderr}"

spec = strip_fences((root / "doc/task5/spec.md").read_text(encoding="utf-8"))
assert re.findall(r"^##\s+(.+?)\s*$", spec, re.M) == ["目标", "范围", "规则", "AC测试", "假设"], "spec H2 mismatch"
rules = re.findall(r"^- (R\d{2}) \[([^\]]+)\]：", spec, re.M)
exp_rules = [f"R{i:02d}" for i in range(1, 20)]
assert [r for r, _ in rules] == exp_rules and all(b.strip() for _, b in rules), f"rules mismatch {rules}"
assert "| AC | Rule | Input | Expected result |" in spec, "AC header mismatch"
ac_rows = re.findall(r"^\| (AC\d{2}) \| ([^|]+?) \|", spec, re.M)
exp_acs = [f"AC{i:02d}" for i in range(0, 14)]
assert [a for a, _ in ac_rows] == exp_acs, f"AC order mismatch {ac_rows}"
assert ac_rows[0][1].strip() == "计划文件规范", "AC00 rule column"
spec_map = {a: re.findall(r"R\d{2}", c) for a, c in ac_rows[1:]}
assert set().union(*map(set, spec_map.values())) == set(exp_rules), "rules not covered by AC01..AC13"

design = (root / "doc/task5/design.md").read_text(encoding="utf-8")
exp_tasks = [f"T5-{i:02d}" for i in range(0, 8)]
for tok in exp_rules + exp_acs + exp_tasks + ["已核实代码事实", "默认设计值", "估算值"]:
    assert re.search(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![0-9])", design), f"design missing {tok}"

tasks = strip_fences((root / "doc/task5/tasks.md").read_text(encoding="utf-8"))
rows = re.findall(r"^- \[([ xX])\] (T5-\d{2})\b", tasks, re.M)
assert [t for _, t in rows] == exp_tasks, f"tasks order {rows}"
impl_r, impl_a, checked_biz = set(), set(), []
t00_checked = False
for blk in re.split(r"(?=^- \[[ xX]\] T5-\d{2}\b)", tasks, flags=re.M):
    m = re.match(r"^- \[([ xX])\] (T5-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1).lower(), m.group(2)
    st = re.findall(r"^\s+- 当前状态：(.+)$", blk, re.M)
    cov = re.findall(r"^\s+- 覆盖规则与 AC：(.+)$", blk, re.M)
    assert len(st) == 1 and len(cov) == 1, f"{sid} needs one status and one coverage line"
    assert (unrun in st[0]) == (mark == " "), f"{sid} status/lifecycle mismatch"
    if sid == "T5-00":
        t00_checked = mark == "x"
        assert set(re.findall(r"AC\d{2}", cov[0])) == {"AC00"}, "T5-00 must map AC00 only"
    else:
        impl_r |= set(re.findall(r"R\d{2}", cov[0]))
        impl_a |= set(re.findall(r"AC\d{2}", cov[0]))
        if mark == "x":
            checked_biz.append(sid)
assert impl_r == set(exp_rules) and impl_a == set(exp_acs[1:]), f"task coverage {impl_r ^ set(exp_rules)} {impl_a ^ set(exp_acs[1:])}"

chk = strip_fences((root / "doc/task5/checklist.md").read_text(encoding="utf-8"))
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
if not (t00_checked and ac00_checked):
    assert not checked_biz, f"business items checked before AC00: {checked_biz}"

bdir = studio / "data/backups/task5_baseline"
manifest = json.loads((bdir / "manifest.sha256.json").read_text(encoding="utf-8"))
exp_targets = {
    "server.py", "llm_client.py", "rag_retriever.py", "index.html", "style.css",
    "js/tts-audio-bus.js", "js/lipsync-engine.js", "js/audio-dynamics.js",
    "js/dialogue-controller.js", "js/live2d-stage.js", "js/physics-engine.js",
    "tests/test_tts_low_latency.py", "tests/test_task4_exhausted_and_audio_dynamics.py",
    "tests/test_task2_rag_eval_matrix.py",
}
assert set(manifest) == exp_targets, f"manifest targets {set(manifest) ^ exp_targets}"
studio_changed = 0
for rel, meta in manifest.items():
    assert ".env" not in rel and ".env" not in meta["backup_file"]
    raw = (bdir / meta["backup_file"]).read_bytes()
    assert len(raw) == meta["bytes"] and hashlib.sha256(raw).hexdigest() == meta["sha256"], f"backup corrupted {rel}"
    if hashlib.sha256((studio / rel).read_bytes()).hexdigest() != meta["sha256"]:
        studio_changed += 1
assert not any(".env" in p.name for p in bdir.iterdir()), ".env copied into backup dir"

snap = studio / "data/backups/memory.sqlite3.pre_task5.bak"
assert stat.S_IMODE(snap.stat().st_mode) == 0o444, "snapshot must be 0444"
with sqlite3.connect(f"file:{snap.resolve()}?mode=ro", uri=True) as conn:
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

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
}
assert len(anchors) == 46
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
]
hlines = (root / "doc/handoffs/README.md").read_text(encoding="utf-8").splitlines()
last = -1
for fname, sha in hist_rows:
    idx = [i for i, ln in enumerate(hlines) if f"[{fname}]({fname})" in ln and hashlib.sha256(ln.encode("utf-8")).hexdigest() == sha]
    assert idx and idx[0] > last, f"historical handoff row altered: {fname}"
    last = idx[0]
assert not (root / ".git").exists() and not (studio / "package.json").exists()
assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"

print(f"T5_00_AC00_PLAN_GATE_OK docs=5 rules={len(rules)} acs={len(ac_rows)} stages={len(rows)} "
      f"backups={len(manifest)} studio_changed={studio_changed} readonly_anchors={len(anchors)} "
      f"handoff_rows={len(hist_rows)} blocks={counts}")
T5_00_GATE
```

- [x] T5-01 音频总线 `B1`–`B3`：预取不触碰 `AudioContext`、看门狗与 HTML5 池、自适应起播
  - 目标：落实 [design.md](design.md) §2.3 第 1–3 条。
  - 相关文件：`Megumin_Live2D_Studio/js/tts-audio-bus.js`（`audio-eng`）。
  - 覆盖规则与 AC：R03, R04, R05 / AC02, AC03, AC04。
  - 当前状态：已完成（`2026-12-12`，`audio-eng` 交付 `#22` + E2E 后 HTML5 池加固 `#37`，`verifier` 独立审计与双 Python 实跑 `test_ac02`/`test_ac03`/`test_ac04` 及 `test_tts_low_latency` 全绿、`jsc -m` 退出码 `0`，board `#25`、`#38`）。
  - 复核命令（预期 `OK`，退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/tts-audio-bus.js
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac02 -k ac03 -k ac04 -v
```

- [x] T5-02 单源双分支硬件图、`B4`–`B7`、WSOLA 零 GC 与 `#replayAudio preload="none"`
  - 目标：落实 [design.md](design.md) §2.2、§2.3 第 4–6 条、§2.4 接口与 §4.2 WSOLA 池；`index.html` 仅改 `#replayAudio` 的 `preload`（`frontend-eng`）。
  - 相关文件：`js/tts-audio-bus.js`、`js/lipsync-engine.js`、`js/audio-dynamics.js`（`audio-eng`）、`index.html`（`frontend-eng`）。
  - 覆盖规则与 AC：R06, R07, R08, R09, R16 / AC05, AC06, AC11。
  - 当前状态：已完成（`2026-12-12`，`audio-eng` `#22`/`#37` + `frontend-eng` `#24`；`buildSoftKneeWaveShaperCurve(4097, 4.0)` 实测最大偏差 `0.000021 dB < 0.02 dB`，`blockSize=256` 运行期 `0` 次改写，`-48ms` 延迟与 WSOLA 200 块缓冲池零重分配通过 `test_ac05`/`test_ac06`/`test_ac11`，board `#25`、`#38`）。
  - 复核命令（预期 `OK`，退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in tts-audio-bus lipsync-engine audio-dynamics; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
grep -n 'id="replayAudio"' Megumin_Live2D_Studio/index.html
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac05 -k ac06 -k ac11 -v
```

- [x] T5-03 后端流式、`StatMtimeCache`、`KeepAliveHTTPSPool` 与 `HTTP/1.1` 帧控
  - 目标：落实 [design.md](design.md) §3.2–§3.3，`POST /api/chat` 与全部既有端点零回归。
  - 相关文件：`llm_client.py`、`server.py`、`rag_retriever.py`（`backend-eng`）。
  - 覆盖规则与 AC：R11, R12, R14, R15 / AC08, AC10。
  - 当前状态：已完成（`2026-12-12`，`backend-eng` `#23` + E2E 后连接池陈旧 `HTTPException` 与复用 `408/502/503/504` 单次重试加固 `#35`；`StatMtimeCache` 实测均值 `4.64 us < 20 us`，双 Python `py_compile` + `test_ac08`/`test_ac10` + `test_task1_llm` 全绿，board `#25`、`#38`）。
  - 复核命令（预期 `OK`，退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile Megumin_Live2D_Studio/server.py Megumin_Live2D_Studio/llm_client.py Megumin_Live2D_Studio/rag_retriever.py
python3 -m py_compile Megumin_Live2D_Studio/server.py Megumin_Live2D_Studio/llm_client.py Megumin_Live2D_Studio/rag_retriever.py
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac08 -k ac10 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task1_llm.py' -v
```

- [x] T5-04 前端流式消费与 `clause0a/0b` 快起播
  - 目标：落实 [design.md](design.md) §3.4，按 §2.4 锁定接口调用音频总线。
  - 相关文件：`js/dialogue-controller.js`（`frontend-eng`）。
  - 覆盖规则与 AC：R13 / AC09。
  - 当前状态：已完成（`2026-12-12`，`frontend-eng` `#24` + HTML5 复现审计 `#36`；`splitFirstSegmentClause`、`parseNdjsonStreamChunk`、`clause0a` `0.25s` → `clause0b` 同会话续播、`404` 回退、兜底 `done` 与 `interrupt()` 全通过 `test_ac09` 与真跨模块联调，board `#25`、`#38`）。
  - 复核命令（预期 `OK`，退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/dialogue-controller.js
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac09 -v
```

- [x] T5-05 `B8` 舞台口型、Cubism 参数表、物理零分配与 HUD `30Hz` 节流
  - 目标：落实 [design.md](design.md) §4.2。
  - 相关文件：`js/live2d-stage.js`、`js/physics-engine.js`、`index.html`、`style.css`（仅必要时；实测零改动）（`frontend-eng`）。
  - 覆盖规则与 AC：R10, R16, R17 / AC07, AC11。
  - 当前状态：已完成（`2026-12-12`，`frontend-eng` `#24`；`style.css` 零改动；`computeLipSyncMouthOpenY`、TypedArray 参数表、物理 `10000` 帧均耗 `0.0016ms/帧` 零逐帧分配、`30Hz` HUD 节流均通过 `test_ac07`/`test_ac11`，board `#25`、`#38`）。
  - 复核命令（预期 `OK`，退出码 `0`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for esm_mod in live2d-stage physics-engine; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac07 -k ac11 -v
```

- [x] T5-06 新测试套件、旧缺陷断言最小对齐与双 Python 全量回归
  - 目标：`verifier` 新增 `tests/test_task5_streaming_and_zero_desync.py`（方法名 `test_acNN_*`，覆盖 `AC01..AC12` 中可离线部分）；仅对齐 `test_tts_low_latency.py`（`test_02`、`test_03`、`test_07` Reg1/Reg4）、`test_task4_exhausted_and_audio_dynamics.py`（`test_11`）、`test_task2_rag_eval_matrix.py`（`test_14`）；其余 `6` 份测试 SHA-256 零改动。
  - 相关文件：`Megumin_Live2D_Studio/tests/`（`verifier`）。
  - 覆盖规则与 AC：R01, R02, R18 / AC01, AC12。
  - 当前状态：已完成（`2026-12-12`，新增 `18` 用例达 `10` 文件 `137` 用例，加固后双运行时终验 `.venv_qwen` `3.12.14` `Ran 137 tests in 45.119s — OK`、宿主机 `python3` `3.14.6` `Ran 137 tests in 45.759s — OK`、`8/8` 裸 `jsc -m` 全绿、`6` 份旧测试 SHA-256 零改动，board `#25`、`#38`）。
  - 复核命令（预期双运行时 `OK`、正式库哈希前后一致）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] T5-07 宿主机在线验收与生产恢复
  - 目标：按 [runbook.md](runbook.md) §4–§6 隔离库热重载、真实链路 E2E、恢复生产并证明零污染；截图归档 `verifier` 会话目录并在 [checklist.md](checklist.md) `AC13` 记录路径。
  - 相关文件：无代码改动；证据写入 `doc/task5/checklist.md`。
  - 覆盖规则与 AC：R02, R19 / AC13。
  - 当前状态：已完成（`2026-12-12`，Run 2 干净复跑退出码 `0` `TASK5_HOST_E2E_ALL_CHECKS_DONE`：`0` console/page/network 错误、`0` 重叠、`0` 日志密钥泄露、`HTML5_MULTITURN` `893.3ms` / `1018.0ms`、`5` 张 `1440×900` 截图人工目视复核通过；生产 `:8790` PID `68390` 与 `:18761` PID `74371` 恢复在线，正式库 `logical_sha256=b7557ff6186fdabe` 与 `pre_task5.bak` 100% 一致，board `#40`）。
  - 复核命令（收尾只读核验；预期 `:8790`、`:18761` 均在监听且 `:18761` PID 为 `74371`、`integrity_check` 为 `ok`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
lsof -nP -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status'
Megumin_Live_Playground/.venv_qwen/bin/python -c 'import pathlib, sqlite3; p = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3").resolve(); c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); print("integrity", c.execute("PRAGMA integrity_check").fetchone()[0], "turns", c.execute("SELECT COUNT(*) FROM dialogue_turns").fetchone()[0])'
```
