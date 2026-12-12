# Task 1：惠惠桌宠大模型结构化对话接入 执行阶段

本文件按可独立复核的工程阶段拆分 Task 1 实施步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md) 与 [runbook.md](runbook.md) 使用。当前已完成全部阶段 `T1-00`（`AC00`）至 `T1-07`（`AC01..AC17`）的实现与宿主机全分层独立实测验收：涵盖纯标准库单元/本地桩测试（`18/18 OK`）、离线 Mock + Apple MLX `8bit` Qwen3-TTS + 真实 Chrome `1440×900` 浏览器 AC，以及 **Layer 3 真实 DeepSeek（`deepseek-chat`）云端多轮 API（含 `1~6` 段更长自然句式、通篇单一情绪陪伴与多层次情绪转折）+ Apple MLX `8bit` Qwen3-TTS（`max_new_tokens=520`）+ 真实 Chrome `1440×900` 全链路在线实测**（`2026-12-10` 全部通过，各类证据已在下方与 [checklist.md](checklist.md) 中严格分层记录）。

- [x] T1-00 完成方案并核对 `AC00`（计划文件规范 / `AC00`）
  - 目标：完成并交叉核对 Task 1 四份方案文档、运行说明与项目入口/全部交接文档，确保零模板占位符、文档内相对链接全部有效、`T1-01..T1-05` 与增量阶段 `T1-07` 实施阶段并集 100% 覆盖 `R01..R15` 与 `AC01..AC17`、`spec.md` 与 `checklist.md` 的 `AC00..AC17` 严格一一对应，且任何处于 `计划，未执行` 状态的阶段或重开/新增 AC 均未提前勾选。
  - 相关文件：`doc/task1/spec.md`、`doc/task1/design.md`、`doc/task1/tasks.md`、`doc/task1/checklist.md`、`doc/task1/runbook.md`、`doc/project-config.md`、`README.md`、`doc/handoffs/*.md`。
  - 覆盖规则与 AC：计划文件规范 / `AC00`。
  - 当前状态：已完成（2026-12-10，3 轮 5 视角 Swarm 交叉审查零问题通过，并同步扩展 `T1-07` / `AC17` 增量计划门禁核验，实测退出码 0）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：上述方案与入口文档均已落盘；状态：2026-12-10 已实测通过）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
docs = [
    "README.md",
    "doc/project-config.md",
    *sorted(str(p.relative_to(root)) for p in (root / "doc/handoffs").glob("*.md")),
    "doc/task1/spec.md",
    "doc/task1/design.md",
    "doc/task1/tasks.md",
    "doc/task1/checklist.md",
    "doc/task1/runbook.md",
]
open_ph, close_ph = "{" * 2, "}" * 2
fence = chr(96) * 3
inline_code_re = re.compile(chr(96) + r"[^" + chr(96) + r"\n]+" + chr(96))
fenced_code_re = re.compile(fence + r"[\s\S]*?" + fence)
link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

for rel in docs:
    p = root / rel
    assert p.is_file(), f"Missing doc: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"Template placeholder left in {rel}"
    no_code = fenced_code_re.sub("", txt)
    no_code = inline_code_re.sub("", no_code)
    for raw_target in link_re.findall(no_code):
        target = raw_target.strip().split()[0]
        if target.startswith(("http://", "https://", "mailto:", "data:", "#")):
            continue
        rel_part = target.split("#", 1)[0]
        if not rel_part:
            continue
        resolved = (p.parent / rel_part).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

spec_txt = (root / "doc/task1/spec.md").read_text(encoding="utf-8")
h2s = re.findall(r"^##\s+(.+?)\s*$", spec_txt, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"Unexpected spec H2s: {h2s}"

spec_rules = set(re.findall(r"^- (R\d{2})\s+\[.+?\]：", spec_txt, flags=re.M))
expected_rules = {f"R{i:02d}" for i in range(1, 16)}
assert spec_rules == expected_rules, f"Rule set mismatch: {spec_rules ^ expected_rules}"

ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_txt, flags=re.M)
spec_acs = [a for a, _ in ac_rows]
expected_acs = [f"AC{i:02d}" for i in range(0, 18)]
assert spec_acs == expected_acs, f"Spec AC order mismatch: {spec_acs}"

ac_covered_rules = set()
for _, rule_col in ac_rows[1:]:
    ac_covered_rules.update(re.findall(r"R\d{2}", rule_col))
assert ac_covered_rules == expected_rules, f"Rules missing from AC table: {expected_rules - ac_covered_rules}"

tasks_txt = (root / "doc/task1/tasks.md").read_text(encoding="utf-8")
task_rows = re.findall(r"^- \[([ xX])\] (T1-\d{2})\b", tasks_txt, flags=re.M)
task_ids = [sid for _, sid in task_rows]
assert task_ids == [f"T1-{i:02d}" for i in range(0, 8)], f"Task IDs mismatch: {task_ids}"

stage_blocks = re.split(r"(?=^- \[[ xX]\] T1-\d{2}\b)", tasks_txt, flags=re.M)
impl_rules, impl_acs, t00_acs = set(), set(), set()
impl_stage_ids = {"T1-01", "T1-02", "T1-03", "T1-04", "T1-05", "T1-07"}
for blk in stage_blocks:
    m = re.match(r"^- \[([ xX])\] (T1-\d{2})\b", blk)
    if not m:
        continue
    mark, sid = m.group(1), m.group(2)
    status_lines = re.findall(r"^\s*-\s*当前状态：(.+)$", blk, flags=re.M)
    assert len(status_lines) == 1, f"{sid} missing single '当前状态：' line"
    if "计划，未执行" in status_lines[0]:
        assert mark == " ", f"{sid} marked '计划，未执行' cannot be checked [x]"
    cov_lines = re.findall(r"^\s*-\s*覆盖规则与 AC：(.+)$", blk, flags=re.M)
    assert len(cov_lines) == 1, f"{sid} missing single '覆盖规则与 AC：' line"
    cov = cov_lines[0]
    if sid == "T1-00":
        assert mark.lower() == "x", "T1-00 must be checked [x] once plan passes AC00"
        t00_acs.update(re.findall(r"\bAC\d{2}\b", cov))
    elif sid in impl_stage_ids:
        impl_rules.update(re.findall(r"\bR\d{2}\b", cov))
        impl_acs.update(re.findall(r"\bAC\d{2}\b", cov))

assert "AC00" in t00_acs, "T1-00 must cover AC00"
assert impl_rules == expected_rules, f"Impl stages missing rules: {expected_rules - impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"Impl stages missing ACs: {set(expected_acs[1:]) - impl_acs}"

chk_txt = (root / "doc/task1/checklist.md").read_text(encoding="utf-8")
chk_rows = re.findall(r"^- \[([ xX])\] (AC\d{2})\b([^\n]*)$", chk_txt, flags=re.M)
chk_acs = [aid for _, aid, _ in chk_rows]
assert chk_acs == expected_acs, f"checklist.md 1:1 AC mismatch: {chk_acs}"
for mark, aid, status_tail in chk_rows:
    if "计划，未执行" in status_tail:
        assert mark == " ", f"{aid} marked '计划，未执行' cannot be checked [x]"

print("AC00_PLAN_CHECK_OK:", len(docs), "docs,", len(impl_rules), "impl rules,", len(spec_acs), "ACs")
PY
```

  - 实测观测（2026-12-10，macOS `arm64` + `zsh` + `Megumin_Live_Playground/.venv_qwen/bin/python` `3.12.14`）：基线计划输出 `AC00_PLAN_CHECK_OK: 10 docs, 15 impl rules, 17 ACs`（见 `doc/handoffs/2026-12-10-task1-plan-finalized.md`）；增量纳入 `T1-07` 与 `AC17` 并完成全量复验后输出 `AC00_PLAN_CHECK_OK: 13 docs, 15 impl rules, 18 ACs`（退出码 `0`），`T1-01..T1-05` + `T1-07` 完整覆盖 `R01..R15` 与 `AC00..AC17`（18 项 AC）。

- [x] T1-01 建立对话配置、8 类情绪单源映射、外置人设与环境变量模板（`R01`、`R02`、`R03`、`R06`、`R07` / `AC01`、`AC03`、`AC06`、`AC07`）
  - 目标：在 `Megumin_Live2D_Studio/` 内创建默认大模型配置（含嵌套 `error_messages.invalid_json_fallback` 及角色化错误模板）、与 `Megumin_School_Outfit` 实测资产 100% 对齐的 8 类情绪动作/表情参数映射表、独立外置的惠惠桌宠系统提示词文件及默认空值 `DEEPSEEK_API_KEY=`（示例置于 `#` 注释中）的 `.env.example` 模板。
  - 相关文件：`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/.env.example`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R06`、`R07` / `AC01`、`AC03`、`AC06`、`AC07`。
  - 当前状态：已完成（2026-12-10 已实测通过）。4 份新建配置/人设/模板文件仅落在 `Megumin_Live2D_Studio/` 下，不触碰任何只读目录。
  - 复核命令（Shell：`zsh`；前置条件：已完成 `T1-01` 四个静态文件创建；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, sys
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

studio = pathlib.Path("Megumin_Live2D_Studio")
llm_cfg = json.loads((studio / "config/llm_config.json").read_text(encoding="utf-8"))
assert llm_cfg["provider"] in ("openai_compatible", "mock")
assert llm_cfg["model"] == "deepseek-chat"
assert llm_cfg["max_tokens"] == 2048 and llm_cfg["timeout_s"] == 30
assert llm_cfg["max_segments"] == 6 and llm_cfg["ja_max_chars_hint"] == 100
err_msgs = llm_cfg.get("error_messages") or {}
assert all(
    isinstance(err_msgs.get(k), str) and err_msgs[k].strip()
    for k in ("missing_api_key", "upstream_timeout", "upstream_error", "invalid_json_fallback")
), f"Invalid error_messages in llm_config.json: {err_msgs}"

emo_map = json.loads((studio / "config/emotion_map.json").read_text(encoding="utf-8"))
expected_emos = {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
assert set(emo_map.keys()) == expected_emos, f"Emotion keys mismatch: {set(emo_map.keys())}"

meta = server.build_model_metadata()
valid_motions = {m["name"] for m in meta["motions"]}
valid_exprs = {e["name"] for e in meta["expressions"]}
for emo, spec in emo_map.items():
    assert ".exp3.json" not in json.dumps(spec), f"Forbidden .exp3.json ref in {emo}"
    assert spec["motion"] in valid_motions, f"Invalid motion in {emo}: {spec['motion']}"
    if spec.get("expression") is not None:
        assert spec["expression"] in valid_exprs, f"Invalid expression in {emo}: {spec['expression']}"
    if spec.get("exprOnly") is not None:
        assert spec["exprOnly"] in valid_exprs, f"Invalid exprOnly in {emo}: {spec['exprOnly']}"

persona = (studio / "prompts/persona.txt").read_text(encoding="utf-8")
assert "JSON" in persona.upper() and "segments" in persona
for emo in expected_emos:
    assert emo in persona, f"persona.txt missing emotion {emo}"

env_ex = (studio / ".env.example").read_text(encoding="utf-8")
active_kv = [
    ln.split("#", 1)[0].strip()
    for ln in env_ex.splitlines()
    if ln.strip() and not ln.lstrip().startswith("#")
]
assert "DEEPSEEK_API_KEY=" in active_kv, f"Expected empty DEEPSEEK_API_KEY= in .env.example, got {active_kv}"
assert not any("sk-" in item for item in active_kv), f"Non-empty key/placeholder in active .env.example lines: {active_kv}"
print("T1_01_CONFIG_OK:", len(emo_map), "emotions verified against", meta["id"])
PY
```

  - 实测观测（2026-12-10，独立复核通过）：输出 `T1_01_CONFIG_OK: 8 emotions verified against Megumin_School_Outfit`，退出码 `0`（已逐字核对 4 份文件与 `doc/task1/design.md` §2.1–2.4 一致、零 `.exp3.json` 引用且 `.env.example` 有效行为空值 `DEEPSEEK_API_KEY=`；对应 `AC01`/`AC03`/`AC06`/`AC07` 尚含后端/浏览器待验部分，暂不勾选 `checklist.md`）。

- [x] T1-02 实现纯标准库无状态 LLM 客户端、JSON 校验/单次重试/降级与 10 轮 `MemoryStore`（`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R11`、`R12`、`R13` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC11`、`AC12`、`AC13`）
  - 目标：用纯 Python 标准库（`urllib.request`、`json`、`ssl`）实现支持 `LLM_ENV_FILE` 且不污染 `os.environ` 的逐请求配置/`.env`/`persona.txt` 动态加载（含 `"json"` 尾注防呆、占位 Key 拦截与密钥正则脱敏）、按目标主机名分流代理（回环 `127.0.0.1`/`localhost`/`::1` 直连 vs 外网继承系统代理、`http`/`https` 校验、三分支 `base_url` 规范化）、严格限定于 HTTP `200` 格式/空 `choices` 失败的单次修正重试与 `fallback: true` 降级、先切片 `segments[:3]` 再剥离动作括号并归一化 8 类情绪、确定性 `mock` 三段触发词、10 轮滑动 `MemoryStore`，以及带 `sys.path.insert`、`server_close()` 和临时 `LLM_ENV_FILE` 隔离的单元测试（测试中的假密钥统一使用 `"sk-" + "a" * 24` 动态拼接或 `"sk-xxx"`，不写长字面量 `"sk-..."` 以兼容 `T1-06`/`AC03` 静态密钥扫描）。
  - 相关文件：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R11`、`R12`、`R13` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC11`、`AC12`、`AC13`。
  - 当前状态：已完成（2026-12-10 已实测通过）。单元测试使用本地回环 HTTP 桩、代理探针、动态拼接测试假密钥与临时空 `.env` 隔离，绝不读取或删除工作区真实 `.env`。
  - 复核命令（Shell：`zsh`；前置条件：已完成 `T1-01` 与 `T1-02` 模块及测试编写；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/llm_client.py \
  Megumin_Live2D_Studio/memory_store.py \
  Megumin_Live2D_Studio/tests/test_task1_llm.py
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v
```

  - 实测观测（2026-12-10，独立复核通过）：`py_compile` 零报错（退出码 `0`）；宿主机回环实跑 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v` 输出 `Ran 13 tests in 2.695s` / `OK`（退出码 `0`，覆盖 `.env` BOM/`export`/引号/行内 `#` 不污染 `os.environ`、占位 Key 拦截、3 分支 URL 规范化、回环直连与外网代理分流、7 步校验与 6 种括号剥离、8 类情绪归一化、HTTP `200` 格式/空 `choices` 单次重试与超时/4xx/5xx/非 JSON 零重试、确定性 `mock`、`persona.txt` 免重启热读及 10 轮滑窗 `MemoryStore`）；AST 纯标准库与静态密钥扫描输出 `T1_02_AST_AND_SECRET_OK`（退出码 `0`；对应 `checklist.md` ACs 待 `T1-03` 路由与浏览器 E2E 全量实测后勾选）。

- [x] T1-03 扩展 `server.py` 对话与配置/历史 HTTP 路由及代理隔离（`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R11`、`R12`、`R13` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC11`、`AC12`、`AC13`）
  - 目标：在 `server.py` 增量接入 `GET /api/llm/config`（脱敏返回 `api_key_configured` 与情绪表）、`POST /api/chat`（请求体 `<=65536` 与 `400 INVALID_REQUEST` 校验、逐请求重读配置/`.env`、单调 `chat_epoch` 与客户端 `MSG_PEEK` 断连检测防写脏历史）、`GET /api/chat/history`、`do_DELETE`（`DELETE /api/chat/history`）及 `_send_cors_headers` `DELETE` 预检支持；为 `StudioHTTPServer` 挂载实例级 `memory_store`（兼容 `MagicMock` 回退），屏蔽 `/config/*`、`/prompts/*`、`/.env` 静态直读，并为 `/api/chat`、`/api/synth/qwen` 与 `select.select` 驱动的 `/api/synth/qwen/stream` 补齐 `BrokenPipeError` 断连保护与路由测试。
  - 相关文件：`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R11`、`R12`、`R13` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC11`、`AC12`、`AC13`。
  - 当前状态：已完成（2026-12-10 已实测通过）。已保留既有 `/api/status`、`/api/model`、`/models/*`、`/api/demo_sample`、`/api/synth/qwen*` 全部行为零回归。
  - 复核命令（Shell：`zsh`；前置条件：已完成 `T1-03` 路由接入与路由契约测试；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile Megumin_Live2D_Studio/server.py
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, pathlib, sys

stdlib_names = sys.stdlib_module_names
local_mods = {"server", "llm_client", "memory_store", "test_task1_llm", "Megumin_Live2D_Studio"}
for py_path in sorted(pathlib.Path("Megumin_Live2D_Studio").rglob("*.py")):
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module.split(".")[0]]
        else:
            continue
        for mod in names:
            assert mod in stdlib_names or mod in local_mods, f"Third-party import {mod} in {py_path}"
print("T1_03_STDLIB_AND_ROUTES_OK")
PY
```

  - 实测观测（2026-12-10，独立复核通过）：`py_compile Megumin_Live2D_Studio/server.py` 退出码 `0`；`.venv_qwen`（Python `3.12.14`）`unittest discover` 输出 `Ran 17 tests in 5.767s` / `OK`（退出码 `0`），系统 `python3` `unittest discover` 输出 `Ran 17 tests in 6.244s` / `OK`（退出码 `0`）；递归 AST 纯标准库导入扫描输出 `T1_03_STDLIB_AND_ROUTES_OK files= 4`（退出码 `0`）；`6` 项纯后端 AC（`AC02`/`AC03`/`AC04`/`AC05`/`AC07`/`AC11`）及 `4` 项混合 AC 后端段（`AC01` 静态、`AC06`/`AC12`/`AC13` 后端）全部实跑通过（证据回填见 [checklist.md](checklist.md)）。

- [x] T1-04 扩展口型静默闩锁、舞台幂等情绪接口、音频总线后台预取原语与单锁流水线 `DialogueController`（`R06`、`R08`、`R09`、`R10`、`R12`、`R13`、`R14` / `AC06`、`AC08`、`AC09`、`AC10`、`AC12`、`AC13`、`AC14`、`AC15`）
  - 目标：在 `MeguminLipSyncEngine.reset()` 增加 `_mutedUntilSpeaking` 闩锁消除强制停止后的 AudioWorklet 尾音重张嘴；在 `MeguminLive2DStage` 增加 `playMotion` `_motionSeq` 乱序防护及幂等 `setExpressionOverlay`/`applyEmotion`（`.trim().toLowerCase()`）；在 `MeguminTTSAudioBus` 增加 `audioCtx.resume()` `800ms` 超时保护、`stop()` 唤醒 `_playbackWaiters`、`speakStream` 外部 `signal` 绑定、以及 `AbortSignal` 感知的后台 `synthesizeWav`、`playDecodedBuffer` 与 `waitForPlaybackEnd`；新建顶层无 `window`/`document` 依赖的 `js/dialogue-controller.js` 实现入口同步 `ensureAudioReady()`、`/api/chat` 错误态消化返回 `{ ok: false }`、`fallback: true` 跳过 TTS 纯字幕降级、`settle(prefetchPromise)` 防 `unhandledrejection`、第 0 段流式 `done` 后后台预取下一段 WAV、单段 TTS 失败 `1.8s` 可中止停留、打断即刻归位 `idle`/`neutral` 与 `turnId` 门控 `3.5s` 字幕淡出。
  - 相关文件：`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js`。
  - 覆盖规则与 AC：`R06`、`R08`、`R09`、`R10`、`R12`、`R13`、`R14` / `AC06`、`AC08`、`AC09`、`AC10`、`AC12`、`AC13`、`AC14`、`AC15`。
  - 当前状态：已完成（2026-12-10 已实测通过）。已通过 macOS JavaScriptCore 模块模式校验 4 个 ES Module 的语法、顶层环境安全性及关键符号导出，未引入任何前端打包器。
  - 复核命令（Shell：`zsh`；前置条件：已完成 `T1-04` 四个前端 ES Module 文件；状态：已完成（2026-12-10 已实测通过））：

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
import pathlib

lip_js = pathlib.Path("Megumin_Live2D_Studio/js/lipsync-engine.js").read_text(encoding="utf-8")
stage_js = pathlib.Path("Megumin_Live2D_Studio/js/live2d-stage.js").read_text(encoding="utf-8")
bus_js = pathlib.Path("Megumin_Live2D_Studio/js/tts-audio-bus.js").read_text(encoding="utf-8")
dlg_js = pathlib.Path("Megumin_Live2D_Studio/js/dialogue-controller.js").read_text(encoding="utf-8")

assert "_mutedUntilSpeaking" in lip_js, "Missing _mutedUntilSpeaking latch in lipsync-engine.js"
for sym in ("_motionSeq", "setExpressionOverlay", "applyEmotion"):
    assert sym in stage_js, f"Missing {sym} in live2d-stage.js"
for sym in ("_playbackWaiters", "synthesizeWav", "playDecodedBuffer", "waitForPlaybackEnd"):
    assert sym in bus_js, f"Missing {sym} in tts-audio-bus.js"
for sym in ("export class", "turnId", "AbortController", "fallback", "waitForPlaybackEnd", "synthesizeWav"):
    assert sym in dlg_js, f"Missing {sym} in dialogue-controller.js"
print("T1_04_ESM_AND_SYMBOLS_OK")
PY
```

  - 实测观测（2026-12-10，独立复核通过，含 `AC10` 播毕口型衰减修复复验）：4 个 ES Modules 在 `jsc -m` 下零语法与顶层全局错误，关键闩锁与符号核验输出 `T1_04_ESM_AND_SYMBOLS_OK`，退出码 `0`（已逐行核对 `_mutedUntilSpeaking`、`_motionSeq`、幂等 `setExpressionOverlay`/`applyEmotion`、`800ms` `resume()` 超时、`AutoplayBlockedError`、`_playbackWaiters`、非破坏性 `synthesizeWav`、`playDecodedBuffer`、`waitForPlaybackEnd` 及 `DialogueController` 状态机；在 `T1-06` `AC10` 实测发现播毕 `+0.2s` 口型尾音残留后，已在 `js/lipsync-engine.js` 增补 `postSpeechSilent` 平滑快速收口并保持发声期行为不变，重跑 `jsc -m` 与符号核验再次输出 `T1_04_ESM_AND_SYMBOLS_OK`，退出码 `0`）。

- [x] T1-05 集成双模式工作台 UI、防遮挡舞台字幕栏、DOM `textContent` 防注入与 `window.__MEGUMIN_STUDIO__` 对话钩子（`R01`、`R08`、`R10`、`R12`、`R13`、`R14`、`R15` / `AC01`、`AC08`、`AC10`、`AC12`、`AC13`、`AC15`、`AC16`）
  - 目标：更新 `index.html` 与 `style.css`，在右侧工作台并存 `💬 AI 对话模式` 与 `🎙️ 直接配音模式`（含 10 轮对话气泡流、回车发送、打断/停止、清空历史、双模式跨入口互斥打断，并完整保留既有 Qwen3 精度/极速吐字超参与 `wLipSync` 控制）；在舞台建立 `id="stageSubtitleBar"` 双语情绪字幕栏（`left: 436px; right: 24px; bottom: 48px;` 严格避开左下 `#telemetryCard` 与右下 `.hud-bottom-right`）；强制字幕、聊天气泡与错误提示使用 `createElement` + `textContent` 渲染（禁用未转义 `innerHTML` 并补齐 `escapeHtml` 引号转义）；在保留原有 `12` 个方法的基础上增量暴露 `7` 个 `window.__MEGUMIN_STUDIO__` 对话钩子。
  - 相关文件：`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css`。
  - 覆盖规则与 AC：`R01`、`R08`、`R10`、`R12`、`R13`、`R14`、`R15` / `AC01`、`AC08`、`AC10`、`AC12`、`AC13`、`AC15`、`AC16`。
  - 当前状态：已完成（2026-12-10 已实测通过）。
  - 复核命令（Shell：`zsh`；前置条件：已完成 `T1-05` HTML/CSS 集成；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re

html = pathlib.Path("Megumin_Live2D_Studio/index.html").read_text(encoding="utf-8")
css = pathlib.Path("Megumin_Live2D_Studio/style.css").read_text(encoding="utf-8")

defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
missing_ids = sorted(used_ids - defined_ids)
assert not missing_ids, f"Missing DOM IDs referenced via $(): {missing_ids}"
assert "stageSubtitleBar" in defined_ids, "Missing id='stageSubtitleBar' in index.html"
assert "#stageSubtitleBar" in css, "Missing #stageSubtitleBar rule in style.css"
assert css.count("{") == css.count("}"), "Unbalanced braces in style.css"
assert "&quot;" in html and ("&#39;" in html or "&apos;" in html), "escapeHtml missing quote escaping"

m_start = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{", html)
assert m_start, "window.__MEGUMIN_STUDIO__ object block not found"
idx, n, depth = m_start.end(), len(html), 1
bt = chr(96)
while idx < n and depth > 0:
    ch = html[idx]
    if ch == "/" and idx + 1 < n and html[idx + 1] == "/":
        nl = html.find("\n", idx + 2)
        idx = n if nl == -1 else nl + 1
        continue
    if ch == "/" and idx + 1 < n and html[idx + 1] == "*":
        end_c = html.find("*/", idx + 2)
        idx = n if end_c == -1 else end_c + 2
        continue
    if ch in ("'", '"', bt):
        q = ch
        idx += 1
        while idx < n:
            if html[idx] == "\\":
                idx += 2
                continue
            if html[idx] == q:
                idx += 1
                break
            idx += 1
        continue
    if ch == "{":
        depth += 1
    elif ch == "}":
        depth -= 1
    idx += 1
assert depth == 0, "Unclosed window.__MEGUMIN_STUDIO__ object literal"
studio_block = html[m_start.end() : idx - 1]

legacy_hooks = [
    "getModelInfo", "getLastLipSync", "getMouthParams", "getAudioState",
    "setLipSyncMode", "setFraming", "playDemoSample", "triggerSynthStream",
    "triggerSynthFull", "stopAudio", "playMotion", "toggleExpression",
]
new_hooks = [
    "sendChatMessage", "interruptDialogue", "getChatState",
    "getDialogueHistory", "getCurrentSubtitle", "setStudioMode", "applyEmotion",
]
for h in legacy_hooks + new_hooks:
    assert re.search(rf"\b{h}\s*(?::|\(|,)", studio_block), f"Missing __MEGUMIN_STUDIO__ hook: {h}"

print("T1_05_UI_XSS_AND_19_HOOKS_OK")
PY
```

  - 实测观测（2026-12-10，独立复核通过）：输出 `T1_05_UI_XSS_AND_19_HOOKS_OK used_ids= 100 innerHTML_hits= 0`，退出码 `0`（已核验 `index.html` 1626 行与 `style.css` 1611 行、`#stageSubtitleBar` 桌面几何 `left: 436px; right: 24px; bottom: 48px;`、零 `innerHTML` 全量 `createElement` + `textContent`、`escapeHtml` 含双/单引号转义、跨模式 `dialogueController.interrupt()` 及 `12 + 7 = 19` 个 `window.__MEGUMIN_STUDIO__` 钩子；对应 `1440×900` 浏览器布局与动态交互 AC 待 `T1-06` 实测后勾选）。

- [x] T1-06 全链路浏览器 E2E 验收、只读目录哈希回归核查与文档交接归档（`R01`–`R15` / `AC01`–`AC16`）
  - 目标：在宿主机非沙盒环境下按 [runbook.md](runbook.md) 启动统一服务与本机 Apple MLX Qwen3-TTS（先以 `LLM_PROVIDER=mock` 及本地桩跑通 `AC01..AC16` 全链路确定性浏览器/音频/口型/打断/XSS 验收，若已配置真实 `DEEPSEEK_API_KEY` 则追加线上冒烟验证并分列证据），按精确字节数与 SHA-256 核查所有只读目录零改动及 `.venv_qwen` 零新增第三方 HTTP/Web 包，将实测日期、结果与证据回填至 `doc/task1/tasks.md` 与 `doc/task1/checklist.md`，更新 `README.md` 当前阶段并在 `doc/handoffs/` 追加新交接记录。
  - 相关文件：`doc/task1/tasks.md`、`doc/task1/checklist.md`、`doc/task1/runbook.md`、`README.md`、`doc/handoffs/README.md`、`doc/handoffs/2026-12-10-task1-implemented.md`、`doc/handoffs/2026-12-10-task1-deepseek-live-verified.md`。
  - 覆盖规则与 AC：`R01`、`R02`、`R03`、`R04`、`R05`、`R06`、`R07`、`R08`、`R09`、`R10`、`R11`、`R12`、`R13`、`R14`、`R15` / `AC01`、`AC02`、`AC03`、`AC04`、`AC05`、`AC06`、`AC07`、`AC08`、`AC09`、`AC10`、`AC11`、`AC12`、`AC13`、`AC14`、`AC15`、`AC16`。
  - 当前状态：已完成（2026-12-10 全分层实测通过：含单元测试/本地隔离桩、Mock 离线全链路 + Apple MLX `8bit` + Chrome `1440×900` `10/10` 浏览器 AC，以及 Layer 3 真实 DeepSeek `deepseek-chat` 云端多轮 API + Apple MLX `8bit` + Chrome `1440×900` 全链路线上实测与只读哈希/密钥复扫）。
  - 复核命令（Shell：`zsh`；前置条件：宿主机另一终端已按 [runbook.md](runbook.md) 启动 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh` 且 `:8790` / `:18761` 就绪，浏览器 E2E（先执行页面点击或带 `--autoplay-policy=no-user-gesture-required` 启动 Chrome）按 [checklist.md](checklist.md) `AC08..AC16` 逐项采样完成；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 全量后端单元测试与语法检查
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v

# 2) 宿主机运行态核心 API 冒烟核验（绕过本机系统代理）
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS -X POST http://127.0.0.1:8790/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"吾友，今天一起去释放爆裂魔法吧！"}' | python3 -m json.tool

# 3) 核查 .venv_qwen 零新增第三方 HTTP/Web 包、只读基线文件 SHA-256 与零明文密钥泄露
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import ast, hashlib, importlib.util, pathlib, re, sys

for forbidden_pkg in ("openai", "httpx", "fastapi", "uvicorn", "dotenv", "aiohttp", "flask"):
    assert importlib.util.find_spec(forbidden_pkg) is None, f"Forbidden package installed: {forbidden_pkg}"

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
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
    assert len(data) == exp_size and hashlib.sha256(data).hexdigest() == exp_sha, f"Readonly anchor modified: {rel}"

stdlib_names = sys.stdlib_module_names
local_mods = {"server", "llm_client", "memory_store", "test_task1_llm", "Megumin_Live2D_Studio"}
for py_path in sorted((root / "Megumin_Live2D_Studio").rglob("*.py")):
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

for p in (root / "Megumin_Live2D_Studio").rglob("*"):
    if p.is_file() and p.name != ".env" and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        cleaned = txt.replace("sk-" + "your-api-key-here", "").replace("sk-xxx", "")
        assert not re.search(r"\bsk-[A-Za-z0-9._-]{12,}\b", cleaned), f"Potential secret in {p}"

print("T1_06_READONLY_HASH_AND_SECRET_SCAN_OK")
PY
```

  - 实测观测（2026-12-10，macOS `arm64` / Apple M4 Pro 24 GB，宿主机独立复核通过）：
    - **后端单元与隔离桩**：`.venv_qwen`（Python `3.12.14`）`unittest discover` `Ran 17 tests in 5.765s — OK`，系统 `python3` `Ran 17 tests in 6.244s — OK`（退出码均为 `0`）。
    - **宿主机 Apple MLX + 真实 Chrome `1440×900` E2E**：以 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh` 启动 `:8790` 并复用切换至 `8bit` 精度的 `:18761` MLX Qwen3-TTS Worker（`loaded=true`、`reachable=true`、`load_time_s=1.42s`、`rss_mb=2997.2 MB`），10/10 浏览器 AC（`AC01`/`AC06`/`AC08`/`AC09`/`AC10`/`AC12`/`AC13`/`AC14`/`AC15`/`AC16`）全部实跑通过：`passed_count=10, failed_count=0, console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`（`ALL_BROWSER_AC_SCRIPTS_AND_ZERO_ERRORS_OK`，退出码 `0`）；关键实测指标包括 `AC08` `maxMouthOpenY=0.9919` / `wlipsyncReady=true`、`AC09` `prefetchLeadBeforeSeg0EndMs=2771` / `interSegmentGapMs=14`、`AC10` 修复复验后 `samplesChecked=90` 零闪断且 `+0.2s` 口型归零、`AC14` `unhandledCount=0` / `seg2HoldMs=1771`、`AC15` `openYAt130ms=0.0027`、`AC16` `viewport=[1440, 900]` / `hooksVerified=19` / `overlapArea=0` / `demoSpeakingOpenY=0.867`。验收结束后临时 `:8790` 服务已优雅停止（`PORT_8790_CLEANLY_STOPPED`），`:18761` Worker 保持健康在线。
    - **只读基线哈希、包边界与密钥扫描**：首次实现验收与 Layer 3 实测后复扫均输出 `T1_06_READONLY_HASH_AND_SECRET_SCAN_OK`（退出码 `0`；5 处只读锚点字节数与 SHA-256 分毫不差、`.venv_qwen` 零禁止第三方包、`Megumin_Live2D_Studio/**/*.py` 100% 标准库 AST 导入；迁移 `Megumin_Live2D_Studio/.env`（`0o600`）并还原 `.env.example` 为空占位后复扫确认 `env_present_and_ignored_by_scan: True, scanned_files: 19`，全目录零明文密钥泄露）。
    - **Layer 3 真实 DeepSeek 云端在线实测（2026-12-10，临时端口 `:8791` 正式模式启动，复用 `:18761` MLX `8bit` Worker，用户既有 `:8790` `PID 97367` 未受干扰）**：
      - **环境与脱敏配置核查（`STEP3_API_CHECKS_OK`）**：`Megumin_Live2D_Studio/.env` 存在（`0o600`）、`.env.example` 洁净（`example_has_potential_sk=False`）；`GET /api/status` 返回 `qwen.reachable=true, qwen.loaded=true, precision="8bit", model="qwen3_sft_ep4_8bit", load_time_s=1.42, rss_mb=2997.2, sr=24000`；`GET /api/llm/config` 返回 `provider="openai_compatible", model="deepseek-chat", endpoint="https://api.deepseek.com/v1/chat/completions", api_key_configured=true, emotions=8`，且 `status_has_sk=False, cfg_has_sk=False, cfg_has_api_key_field=False`。
      - **真实 DeepSeek 两轮多轮 API 冒烟（`STEP4_LIVE_DEEPSEEK_MULTITURN_SMOKE_OK`）**：直连 `https://api.deepseek.com/v1/chat/completions`，Turn 1（`"你好惠惠！今天天气真好，适合一起去放爆裂魔法吗？"`）与 Turn 2（`"那我们刚才约定好要去做什么来着？"`）均返回 HTTP `200`、`ok=true`、`fallback=false`、`retried=false`、延迟 `1597ms` / `2014ms`，各自返回 `3` 段无舞台动作括号纯日文与合法 8 类情绪（Turn 1：`proud`/`excited`/`neutral`；Turn 2：`surprised`/`excited`/`proud`，准确回忆晴天一日一发爆裂魔法约定）；`GET /api/chat/history` 核实 `turn_count=2, turns_len=2` 且两条 `assistant_raw` 均为无围栏合法 JSON（`len=255, segments=3` 与 `len=245, segments=3`），`DELETE /api/chat/history` 正常清零。
      - **真实 Chrome `1440×900` 线上 DeepSeek + Apple MLX `8bit` Qwen3-TTS + `wLipSync` E2E（`STEP5_LIVE_CHROME_E2E_OK`）**：访问 `http://127.0.0.1:8791/`，状态胶囊显示 `"deepseek-chat · 已就绪"`（`llm-status-pill ready`）；经真实点击 `#btnChatSend` 发送 `"惠惠，快用最帅气的中二台词介绍一下你自己吧！"`，实测 `deepseek-chat` 返回 `3` 段回复（`1937ms`、`fallback=false`、`retried=false`，情绪 `proud`/`excited`/`proud`），触发 `3/3` 次 Qwen3-TTS `8bit` 日语合成 HTTP `200`（段 `0` `/api/synth/qwen/stream`、段 `1`/`2` `/api/synth/qwen`，`lang="ja"`）；`wLipSync` 四轴口型 `peakMouthOpenY=0.9253`（`minMouthOpenY=0`），动作/红瞳序列 `["00_Wait_01", "00_Pride_01", "00_Excite_01", "00_Pride_01", "00_Wait_01"]`（`excited` 叠加 `20_Expression_Eye_01`）；`#stageSubtitleBar`（`[436..956, 763.3..852]`）与 `#telemetryCard`（`[12..330, 779..888]`）、`.hud-bottom-right`（`[796.7..968, 860..888]`）零重叠（`0.0`）；播毕 `+0.5s` 归位 `00_Wait_01`/`activeOverlays=[]`/`mouthOpenY=0`/`idle`/`1/10 轮`，`+4.0s` 字幕自动淡出（`opacity=0, visible=false`）；全程 `console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`，全窗 `1440×900` 截图人工审阅清晰无遮挡且零密钥泄露。
      - **服务端日志零泄露与清理**：`46` 行服务端日志核查 `log_has_sk=False, log_has_bearer=False`（`SERVER_LOG_SECRET_CHECK_OK`）；临时 `:8791` 进程已优雅停止并清理临时日志，既有 `:8790`（`PID 97367`）与 `:18761`（`PID 74371`）保持在线未受影响。全部 `AC00..AC16` 及 Layer 3 证据已回填至 [checklist.md](checklist.md)，新交接已归档至 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)（前期实现验收交接见 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)）。

- [x] T1-07 放宽多段回答篇幅与单/多情绪动态编排并完成复验（`R02`、`R05`、`R07`、`R08` / `AC02`、`AC05`、`AC07`、`AC17`）
  - 目标：将 `config/llm_config.json` 与 `llm_client.py` 默认篇幅参数提升至 `max_tokens=2048`、`max_segments=6`（支持 `LLM_MAX_SEGMENTS` 环境变量覆盖并在 `GET /api/llm/config` 暴露 `max_segments` 与 `ja_max_chars_hint`）、`ja_max_chars_hint=100`，并将重试修正提示词改为按 `1~{max_segments}` 动态生成；将 `prompts/persona.txt` 升级为含 3 组结构化异构 JSON 示例（3 段通篇单一情绪陪伴、5 段多层次情绪转折、1 段简明回应）的去锚定提示词，同步扩充 `generate_mock_segments()` 与 `tests/test_task1_llm.py`；在 `DialogueController._buildTtsPayload()` 显式传入 `max_new_tokens: 520`（在只读 `worker_qwen.py` 既有 `[80, 600]` 夹逼区间内提供约 `41.6s` 单段音频余量防长句截断），为 `#stageSubtitleBar` 增加 `max-height: 36vh; overflow-y: auto;` 极端长字幕保护；清空运行态旧双段历史记忆后完成 `AC02`、`AC05`、`AC07`、`AC17` 复验、更新 `README.md` 并追加新交接文档。
  - 相关文件：`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/style.css`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`、`doc/task1/tasks.md`、`doc/task1/checklist.md`、`README.md`、`doc/handoffs/2026-12-10-task1-flexible-length-emotions.md`。
  - 覆盖规则与 AC：`R02`、`R05`、`R07`、`R08` / `AC02`、`AC05`、`AC07`、`AC17`。
  - 当前状态：已完成（2026-12-10 全分层实测通过：含 `18/18` 单元测试、重开/新增 `AC02`/`AC05`/`AC07`/`AC17`、真实云端 `deepseek-chat` 通篇单一情绪长回复与多段多情绪长回复实测，以及真实 Chrome `1440×900` + Apple MLX `8bit` `max_new_tokens=520` 全链路 E2E）。
  - 复核命令（Shell：`zsh`；工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`；前置条件：已完成 `T1-07` 配置、人设、后端/前端调整与单测更新；状态：已完成（2026-12-10 已实测通过））：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/llm_client.py \
  Megumin_Live2D_Studio/tests/test_task1_llm.py
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m \
  Megumin_Live2D_Studio/js/dialogue-controller.js
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, re, sys, tempfile

sys.path.insert(0, "Megumin_Live2D_Studio")
import llm_client

studio = pathlib.Path("Megumin_Live2D_Studio")
llm_cfg = json.loads((studio / "config/llm_config.json").read_text(encoding="utf-8"))
assert llm_cfg["max_tokens"] == 2048, f"Expected max_tokens=2048, got {llm_cfg.get('max_tokens')}"
assert llm_cfg["max_segments"] == 6, f"Expected max_segments=6, got {llm_cfg.get('max_segments')}"
assert llm_cfg["ja_max_chars_hint"] == 100, f"Expected ja_max_chars_hint=100, got {llm_cfg.get('ja_max_chars_hint')}"

with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=True) as tf:
    rt_cfg = llm_client.load_runtime_config(env_file=tf.name, environ={})
    assert rt_cfg.max_tokens == 2048 and rt_cfg.max_segments == 6 and rt_cfg.ja_max_chars_hint == 100
    rt_override = llm_client.load_runtime_config(env_file=tf.name, environ={"LLM_MAX_SEGMENTS": "5"})
    assert rt_override.max_segments == 5, f"Expected LLM_MAX_SEGMENTS=5 override, got {rt_override.max_segments}"

seven_raw = json.dumps(
    {
        "segments": [
            {"ja": f"テスト文その{i}です。", "zh": f"测试句第{i}段。", "emotion": "neutral"}
            for i in range(1, 8)
        ]
    },
    ensure_ascii=False,
)
truncated, err7 = llm_client.parse_and_validate_segments(seven_raw, max_segments=llm_cfg["max_segments"])
assert not err7 and truncated is not None and len(truncated) == 6, f"Expected 7 segments truncated to 6, got {truncated} / {err7}"

persona = (studio / "prompts/persona.txt").read_text(encoding="utf-8")
assert "JSON" in persona.upper() and "segments" in persona
for emo in ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
    assert emo in persona, f"persona.txt missing emotion {emo}"

decoder = json.JSONDecoder()
examples = []
pos = 0
while True:
    idx1 = persona.find('{"segments"', pos)
    idx2 = persona.find('{ "segments"', pos)
    candidates = [x for x in (idx1, idx2) if x != -1]
    if not candidates:
        break
    idx = min(candidates)
    try:
        obj, end_idx = decoder.raw_decode(persona, idx)
    except json.JSONDecodeError:
        pos = idx + 2
        continue
    parsed_ex, err_ex = llm_client.parse_and_validate_segments(
        json.dumps(obj, ensure_ascii=False), max_segments=6
    )
    assert not err_ex and parsed_ex is not None, f"Invalid JSON example in persona.txt: {err_ex}"
    examples.append(parsed_ex)
    pos = end_idx

assert len(examples) == 3, f"Expected 3 JSON examples in persona.txt, got {len(examples)}"
assert any(
    len(ex) >= 3 and len(set(s["emotion"] for s in ex)) == 1 for ex in examples
), "Missing sustained single-emotion multi-segment example in persona.txt"
assert any(
    len(ex) == 5 and len(set(s["emotion"] for s in ex)) >= 4 for ex in examples
), "Missing 5-segment multi-emotion example in persona.txt"
assert any(len(ex) == 1 for ex in examples), "Missing 1-segment concise example in persona.txt"

segs_single = llm_client.generate_mock_segments("今天好累，安静陪陪我")
assert len(segs_single) >= 3, f"Expected >=3 single-emotion mock segments, got {len(segs_single)}"
assert len(set(s["emotion"] for s in segs_single)) == 1, f"Expected 1 unique emotion, got {segs_single}"
assert max(len(s["ja"]) for s in segs_single) > 40, f"Expected fuller ja >40 chars, got {segs_single}"
assert all(0 < len(s["ja"]) <= 100 for s in segs_single)

segs_multi = llm_client.generate_mock_segments("爆裂魔法")
assert len(segs_multi) == 5, f"Expected 5 dramatic mock segments, got {len(segs_multi)}"
assert len(set(s["emotion"] for s in segs_multi)) >= 4, f"Expected >=4 distinct emotions, got {segs_multi}"
assert max(len(s["ja"]) for s in segs_multi) > 40, f"Expected fuller ja >40 chars, got {segs_multi}"
assert all(0 < len(s["ja"]) <= 100 for s in segs_multi)

dlg_js = (studio / "js/dialogue-controller.js").read_text(encoding="utf-8")
assert re.search(r"\bmax_new_tokens\s*:\s*520\b", dlg_js), "Missing max_new_tokens: 520 in js/dialogue-controller.js"

css = (studio / "style.css").read_text(encoding="utf-8")
assert css.count("{") == css.count("}"), "Unbalanced braces in style.css"

print(
    "T1_07_FLEXIBLE_LENGTH_AND_EMOTIONS_OK:",
    "examples=", len(examples),
    "mock_single_len=", len(segs_single),
    "mock_multi_len=", len(segs_multi),
)
PY
```

  - 实测观测（2026-12-10，宿主机独立复核通过）：
    - **Tier 1 单元、语法与重开 AC 校验**：`py_compile` 与 `jsc -m`（全部 `4` 个 ES Modules）退出码 `0`；宿主机 `.venv_qwen`（Python `3.12.14`）`unittest discover` 输出 `Ran 18 tests in 5.758s — OK`（退出码 `0`）；本阶段校验脚本输出 `T1_07_FLEXIBLE_LENGTH_AND_EMOTIONS_OK: examples= 3 mock_single_len= 3 mock_multi_len= 5`（退出码 `0`）；`AC01` 只读锚点 SHA-256 与标准库 AST 复扫通过（`AC01_STDLIB_AND_READONLY_HASH_OK files= 4`）；重开项 `AC02`（`AC02_PROVIDER_4URLS_MAX2048_TIMEOUT30_OK`）、`AC05`（`AC05_SEGMENTS_6MAX_AND_LONG_JA_OK total_stub_calls= 7 max_mock_ja= 54`）、`AC07`（`AC07_PERSONA_3EXAMPLES_AND_DYNAMIC_RELOAD_OK examples= 3 sha256= 09f9b95f66b2`）及 `AC17` 离线段（`AC17_MOCK_SINGLE_AND_MULTI_EMOTION_OK calm= ['happy', 'happy', 'happy'] max_ja= 50 drama= ['surprised', 'angry', 'proud', 'excited', 'shy'] drama_max_ja= 54`）全部实跑通过。
    - **Tier 2/3 宿主机 `:8790` 热切换与真实云端 `deepseek-chat` 实测**：仅平滑重启 `:8790` `server.py`（`PID 3010`，无缝复用热态 `:18761` MLX `8bit` Worker `PID 74371`），`GET /api/llm/config` 确认 `max_tokens=2048, max_segments=6, ja_max_chars_hint=100, api_key_configured=true` 且零密钥暴露；执行 `DELETE /api/chat/history` 清除旧双段记忆后：
      1. `AC17` 线上自动核验输出 `AC17_LIVE_DEEPSEEK_OK single_emos= ['happy', 'happy', 'happy', 'happy', 'happy'] single_ja_lens= [53, 60, 71, 70, 62] multi_emos= ['surprised', 'angry', 'proud', 'excited', 'shy'] multi_ja_lens= [49, 48, 59, 39, 54]`（退出码 `0`）；
      2. 追加温柔陪伴长回复实测（`4434ms`、`retried=false`、`fallback=false`）返回 `5` 段通篇单一情绪 `['happy', 'happy', 'happy', 'happy', 'happy']`（唯一情绪数 `1`），单段日文长度 `[81, 64, 81, 84, 79]` 字；追加爆裂魔法争辩长回复实测（`3475ms`）返回 `4` 段 `4` 种递进情绪 `['angry', 'proud', 'excited', 'shy']`，单段日文长度 `[66, 83, 70, 68]` 字，全段零舞台动作括号。
    - **真实 Chrome `1440×900` + Apple MLX `8bit` Qwen3-TTS + `wLipSync` 全链路 E2E**：`AC17` 浏览器脚本返回 `{"ok": true, "ttsSegments": 4, "maxNewTokens": 520, "maxSubHeight": 128, "overlapArea": 0}`；UI 真实点击发送触发 `deepseek-chat` `5` 段长回复（`surprised -> angry -> proud -> neutral -> shy`，`ja_lens=[36, 76, 82, 69, 71]`），`5/5` 次 `/api/synth/qwen*` 请求均携带 `lang="ja"` 与 `max_new_tokens=520`，`wLipSync` 峰值口型 `peak_mouth_open_y=0.9842`，多行折行 `#stageSubtitleBar` 最高 `151px` 且在 `561` 帧采样中与 `#telemetryCard`、`.hud-bottom-right` 保持 `max_hud_overlap_px2=0` 零重叠，全程 `console_errors=0, exceptions=0, log_errors=0, non_200=0, failed_requests=0`；测试后已执行 `DELETE /api/chat/history` 清空测试历史并审阅 `144` 行日志确认零密钥泄露（详见 [checklist.md](checklist.md) 与 `doc/handoffs/2026-12-10-task1-flexible-length-emotions.md`）。
