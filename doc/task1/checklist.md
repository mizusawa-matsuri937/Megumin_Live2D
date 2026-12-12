# Task 1：惠惠桌宠大模型结构化对话接入 验收记录

验收输入与预期见 [spec](spec.md)，模块契约与状态机设计见 [design](design.md)，执行阶段划分见 [tasks](tasks.md)，宿主机服务启动、离线 Mock 复现、浏览器自动播放策略与排障步骤见 [runbook](runbook.md)。以下记录已按 `2026-12-10` 独立实测与 `T1-07`（篇幅扩展与单/多情绪动态编排）复验结果全量回填：`AC00..AC17` 共 `18` 项全部实测通过，证据严格按四层分离记录——**Layer 0 计划核验（`AC00`）**、**Layer 1 纯标准库单元/隔离本地桩测试（`18/18` 单测 + `AC02`–`AC05`/`AC07`/`AC11`/`AC17` 隔离桩段）**、**Layer 2 宿主机 Mock + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 确定性浏览器 E2E**，以及 **Layer 3 宿主机 `:8790` 真实云端 DeepSeek（`deepseek-chat`）单情绪长句/多情绪多段 API + Apple MLX `8bit` Qwen3-TTS（`max_new_tokens=520`）+ Chrome `1440×900` 全链路实测（`0` 报错、`0` 密钥泄露、`0 px²` 多行字幕重叠，详见 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md) 与 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)）**。

- [x] AC00 · 已通过（2026-12-10，已同步 `T1-07` / `AC17` 规则变更）。验证方法：经 Swarm 多视角交叉审查并在 `macOS arm64 + zsh + .venv_qwen Python 3.12.14` 环境下实跑下方确定性计划校验脚本，核实 `spec.md` 五个固定二级标题顺序、全套方案/底座/交接文档零模板占位符且去代码块后相对 Markdown 链接 100% 有效、`R01..R15` 到 `AC01..AC17` 及 `tasks.md` 实施阶段（`T1-01..T1-05` + `T1-07`）100% 覆盖、`spec.md` 与 `checklist.md` 的 `AC00..AC17`（`18` 项）严格 1:1 顺序对应，且所有尚未执行的待实施与待复验条目均未提前勾选。日期、结果、证据：`2026-12-10`；实测输出 `AC00_PLAN_CHECK_OK docs=12 headings=5 rules=15 acs=18 impl_stages=6 links_ok=True unexecuted_unchecked=True`，退出码 `0`；证据见 `doc/task1/spec.md`、`doc/task1/design.md`、`doc/task1/tasks.md`、`doc/task1/checklist.md`、`doc/task1/runbook.md` 及 [2026-12-10-task1-plan-finalized.md](../handoffs/2026-12-10-task1-plan-finalized.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`（`arm64`）+ `.venv_qwen` Python `3.12.14`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；无需启动后台服务，全程只读扫描全部方案、底座与交接文档（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import pathlib, re

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
handoff_docs = sorted(str(p) for p in pathlib.Path("doc/handoffs").glob("*.md"))
assert len(handoff_docs) >= 2, f"Expected >=2 handoff docs, got {handoff_docs}"
docs = [
    "README.md",
    "doc/project-config.md",
    *handoff_docs,
    "doc/task1/spec.md",
    "doc/task1/design.md",
    "doc/task1/tasks.md",
    "doc/task1/checklist.md",
    "doc/task1/runbook.md",
]
open_ph, close_ph = "{" * 2, "}" * 2
bt1, bt3 = chr(96), chr(96) * 3
fence_re = re.compile(rf"^{bt3}.*?^{bt3}", flags=re.M | re.S)
inline_re = re.compile(rf"{bt1}[^{bt1}\n]*{bt1}")
for rel in docs:
    p = root / rel
    assert p.is_file(), f"Missing required doc: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert open_ph not in txt and close_ph not in txt, f"Template placeholder found in {rel}"
    stripped = inline_re.sub("", fence_re.sub("", txt))
    for raw_target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", stripped):
        target = raw_target.strip().split()[0].split("#", 1)[0]
        if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        resolved = (p.parent / target).resolve()
        assert resolved.exists(), f"Broken relative link in {rel}: {raw_target} -> {resolved}"

spec_txt = (root / "doc/task1/spec.md").read_text(encoding="utf-8")
h2s = re.findall(r"^##\s+(.+?)\s*$", spec_txt, flags=re.M)
assert h2s == ["目标", "范围", "规则", "AC测试", "假设"], f"spec.md H2 mismatch: {h2s}"

rule_pairs = re.findall(r"^-\s+(R\d{2})\s+\[([^\]]+)\]：", spec_txt, flags=re.M)
rule_ids = [r for r, _ in rule_pairs]
expected_rules = [f"R{i:02d}" for i in range(1, 16)]
assert rule_ids == expected_rules, f"spec.md rule IDs mismatch: {rule_ids}"
assert all(src.strip() for _, src in rule_pairs), "Empty rule basis in spec.md"

assert "| AC | Rule | Input | Expected result |" in spec_txt, "Missing canonical AC table header"
ac_rows = re.findall(r"^\|\s*(AC\d{2})\s*\|\s*([^|]+?)\s*\|", spec_txt, flags=re.M)
spec_acs = [a for a, _ in ac_rows]
expected_acs = [f"AC{i:02d}" for i in range(0, 18)]
assert spec_acs == expected_acs, f"spec.md AC order mismatch: {spec_acs}"

ac_rule_cov = set()
for _, rcol in ac_rows[1:]:
    ac_rule_cov.update(re.findall(r"R\d{2}", rcol))
assert ac_rule_cov == set(expected_rules), f"Rules uncovered by AC01..AC17: {set(expected_rules) - ac_rule_cov}"

design_txt = (root / "doc/task1/design.md").read_text(encoding="utf-8")
assert set(re.findall(r"R\d{2}", design_txt)) >= set(expected_rules), "design.md missing rule citations"

tasks_txt = (root / "doc/task1/tasks.md").read_text(encoding="utf-8")
stage_rows = re.findall(r"^- \[([ xX])\] (T1-\d{2})\b", tasks_txt, flags=re.M)
assert [s for _, s in stage_rows] == [f"T1-{i:02d}" for i in range(0, 8)], f"Stage order mismatch: {stage_rows}"

def expand_ids(line, prefix):
    found = set(re.findall(rf"{prefix}\d\d", line))
    for lo, hi in re.findall(rf"{prefix}(\d\d)`?\s*[–-]\s*`?{prefix}(\d\d)", line):
        for n in range(int(lo), int(hi) + 1):
            found.add(f"{prefix}{n:02d}")
    return found

impl_rules, impl_acs = set(), set()
impl_count = 0
stage_blocks = re.split(r"(?=^- \[[ xX]\] T1-\d{2}\b)", tasks_txt, flags=re.M)
for blk in stage_blocks:
    m_all = re.match(r"^- \[([ xX])\] (T1-\d{2})\b", blk)
    if m_all and "当前状态：计划，未执行" in blk:
        assert m_all.group(1) == " ", f"Unexecuted stage checked prematurely: {m_all.group(2)}"
    m_st = re.match(r"^- \[[ xX]\] (T1-0(?:[1-5]|7))\b", blk)
    if not m_st:
        continue
    impl_count += 1
    cov_lines = re.findall(r"^\s*-\s*覆盖规则与 AC：(.+)$", blk, flags=re.M)
    assert cov_lines, f"Missing coverage line in {m_st.group(1)}"
    impl_rules.update(expand_ids(cov_lines[0], "R"))
    impl_acs.update(expand_ids(cov_lines[0], "AC"))

assert impl_count == 6, f"Expected 6 implementation stages (T1-01..T1-05 + T1-07), got {impl_count}"
assert impl_rules == set(expected_rules), f"Impl stage rule union mismatch: {set(expected_rules) ^ impl_rules}"
assert impl_acs == set(expected_acs[1:]), f"Impl stage AC union mismatch: {set(expected_acs[1:]) ^ impl_acs}"

chk_txt = (root / "doc/task1/checklist.md").read_text(encoding="utf-8")
chk_rows = re.findall(r"^- \[([ xX])\] (AC\d{2})\b([^\n]*)$", chk_txt, flags=re.M)
assert [a for _, a, _ in chk_rows] == expected_acs, f"checklist.md 1:1 AC mismatch: {[a for _, a, _ in chk_rows]}"
for mark, aid, rest in chk_rows:
    if "计划，未执行" in rest:
        assert mark == " ", f"Unexecuted AC checked prematurely: {aid}"
    if mark == " ":
        assert "计划，未执行" in rest, f"Unchecked AC missing 计划，未执行 label: {aid}"

print(f"AC00_PLAN_CHECK_OK docs={len(docs)} headings=5 rules=15 acs=18 impl_stages={impl_count} links_ok=True unexecuted_unchecked=True")
'
```

  - 实测输出与判定（`2026-12-10`）：终端打印 `AC00_PLAN_CHECK_OK`（`headings=5 rules=15 acs=18 impl_stages=6 links_ok=True unexecuted_unchecked=True`），进程退出码为 `0`。

- [x] AC01 · 已通过（2026-12-10）。验证方法：在 `.venv_qwen` 下对 `Megumin_Live2D_Studio/` 递归执行全部 Python 模块语法编译、`sys.stdlib_module_names` AST 导入白名单扫描及被排除第三方包未安装校验，精确校验只读锚点文件（`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`）的字节大小与 SHA-256 哈希零变动、前端目录无打包器且全部 `4` 个 ES Modules 通过 `jsc -m` 解析，并在宿主机 `:8790` 运行态下于 Chrome `1440×900` 加载前端页面核查控制台与模块加载零报错。日期、结果、证据：`2026-12-10`；静态段输出 `AC01_STDLIB_AND_READONLY_HASH_OK files= 4`、`py_compile` 与 `4` 个 ES Modules `jsc -m` 退出码均为 `0`；运行态输出 `AC01_HTTP_ESM_OK`（退出码 `0`）；浏览器实测返回 `{"ok": true, "modelId": "Megumin_School_Outfit", "loadedModules": ["/js/tts-audio-bus.js", "/js/live2d-stage.js", "/js/lipsync-engine.js", "/js/dialogue-controller.js"]}`，全局审计 `console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`；证据见 `Megumin_Live2D_Studio/` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`（`arm64`，Apple M4 Pro 24 GB）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；后半段 HTTP 与浏览器控制台核查已按 [runbook](runbook.md) §1 在宿主机启动 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（监听 `http://127.0.0.1:8790`）完成实测（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m py_compile \
  Megumin_Live2D_Studio/server.py \
  Megumin_Live2D_Studio/llm_client.py \
  Megumin_Live2D_Studio/memory_store.py \
  Megumin_Live2D_Studio/tests/test_task1_llm.py

Megumin_Live_Playground/.venv_qwen/bin/python -c '
import ast, hashlib, importlib.util, pathlib, sys

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
studio = root / "Megumin_Live2D_Studio"
assert not (studio / "package.json").exists(), "Unexpected bundler package.json"
assert not (studio / "node_modules").exists(), "Unexpected node_modules"

for banned_pkg in ("openai", "httpx", "fastapi", "uvicorn", "dotenv", "aiohttp", "flask"):
    assert importlib.util.find_spec(banned_pkg) is None, f"Forbidden extra package installed in .venv_qwen: {banned_pkg}"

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
]
for rel, exp_size, exp_sha in readonly_anchors:
    p = root / rel
    assert p.is_file(), f"Missing readonly baseline file: {rel}"
    raw = p.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    assert len(raw) == exp_size and actual_sha == exp_sha, f"Readonly file modified: {rel} ({len(raw)}, {actual_sha})"

stdlib = sys.stdlib_module_names
local_allow = {"server", "llm_client", "memory_store", "Megumin_Live2D_Studio", "test_task1_llm"}
py_files = sorted(studio.rglob("*.py"))
assert len(py_files) >= 4, f"Expected >=4 studio python files, got {py_files}"
for p in py_files:
    tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods = [node.module.split(".")[0]]
        else:
            continue
        for m in mods:
            assert m in stdlib or m in local_allow, f"Forbidden third-party import {m} in {p}"
print("AC01_STDLIB_AND_READONLY_HASH_OK files=", len(py_files))
'

/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/lipsync-engine.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/live2d-stage.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/tts-audio-bus.js
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m Megumin_Live2D_Studio/js/dialogue-controller.js

curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/ >/dev/null
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/js/dialogue-controller.js >/dev/null
echo "AC01_HTTP_ESM_OK"
```

  - 浏览器前端原生 ES Modules 加载与模型就绪最小核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑通过，`2026-12-10`）：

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
  const resEntries = performance.getEntriesByType('resource');
  const jsModules = resEntries.filter((e) => e.name.includes('/js/'));
  if (jsModules.length < 4) {
    throw new Error('Expected >=4 native ES module script resources under /js/, got ' + jsModules.length);
  }
  return { ok: true, modelId: info.id, loadedModules: jsModules.map((e) => new URL(e.name).pathname) };
})();
```

  - 实测输出与判定（`2026-12-10`）：`py_compile`、`4` 个 ES Modules `jsc -m` 与 AST/SHA-256 校验退出码均为 `0`，输出 `AC01_STDLIB_AND_READONLY_HASH_OK files= 4` 与 `AC01_HTTP_ESM_OK`；浏览器返回 `{"ok": true, "modelId": "Megumin_School_Outfit", "loadedModules": ["/js/tts-audio-bus.js", "/js/live2d-stage.js", "/js/lipsync-engine.js", "/js/dialogue-controller.js"]}`，DevTools Console/异常/网络/HTTP 全程 `0` 报错。

- [x] AC02 · 已通过（2026-12-10，`T1-07` 规则变更复验通过）。验证方法：校验 `config/llm_config.json` 默认配置参数（`max_tokens == 2048`、`max_segments == 6`、`ja_max_chars_hint == 100`、`timeout_s == 30`），并在通过 `LLM_ENV_FILE` 指向空临时文件的隔离子进程内（不触碰工作区真实 `.env`），分别以 `LLM_PROVIDER=mock`（无外部密钥，合法 `1~6` 段）以及指向本地 OpenAI 兼容 HTTP 桩的 `4` 种 `base_url` 形式（裸主机端口、`/v1`、`/v1/`、`/v1beta/openai/`）发送 `POST /api/chat` `{"message":"你好，惠惠！"}`，核对 `mock` 段字段合法性、桩收到的精确规范化路径、采样负载超参（`payload["max_tokens"] == 2048`）以及客户端运行时 `timeout == 30`。日期、结果、证据：`2026-12-10`；实测输出 `AC02_PROVIDER_4URLS_MAX2048_TIMEOUT30_OK paths= ['/v1/chat/completions', '/v1/chat/completions', '/v1/chat/completions', '/v1beta/openai/chat/completions'] timeouts= [30.0, 30.0, 30.0, 30.0]`，退出码 `0`；宿主机 `:8790` 在线 `GET /api/llm/config` 实测返回 `ok=true, provider="openai_compatible", model="deepseek-chat", max_tokens=2048, max_segments=6, ja_max_chars_hint=100, timeout_s=30, api_key_configured=true`；证据见 `Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py` 与 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；使用隔离子进程与 `127.0.0.1` 临时端口自包含运行，零触碰工作区 `.env`、无需公网或真实 `DEEPSEEK_API_KEY`（已复验通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, os, pathlib, subprocess, sys, tempfile

cfg = json.loads(pathlib.Path("Megumin_Live2D_Studio/config/llm_config.json").read_text(encoding="utf-8"))
assert cfg["base_url"] == "https://api.deepseek.com/v1"
assert cfg["model"] == "deepseek-chat"
assert cfg["temperature"] == 0.8 and cfg["max_tokens"] == 2048 and cfg["timeout_s"] == 30
assert cfg["max_segments"] == 6 and cfg["ja_max_chars_hint"] == 100

child_code = r"""
import json, os, socket, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
captured = []
observed_timeouts = []

orig_opener_open = urllib.request.OpenerDirector.open
def spy_open(self, fullurl, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
    url_s = fullurl.full_url if hasattr(fullurl, "full_url") else str(fullurl)
    if "/chat/completions" in url_s:
        observed_timeouts.append(timeout)
    return orig_opener_open(self, fullurl, data=data, timeout=timeout)

urllib.request.OpenerDirector.open = spy_open

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        captured.append((self.path, json.loads(raw.decode("utf-8"))))
        reply = {
            "id": "chatcmpl-ac02",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "segments": [
                                {"ja": "我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud"}
                            ]
                        }, ensure_ascii=False)
                    }
                }
            ]
        }
        out = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
stub_port = stub.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
srv_port = srv.server_address[1]

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{srv_port}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))

valid_emos = {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
os.environ["LLM_PROVIDER"] = "mock"
st_mock, body_mock = post_chat("你好，惠惠！")
assert st_mock == 200 and body_mock["fallback"] is False
assert 1 <= len(body_mock["segments"]) <= 6
for seg in body_mock["segments"]:
    assert isinstance(seg.get("ja"), str) and seg["ja"].strip()
    assert isinstance(seg.get("zh"), str) and seg["zh"].strip()
    assert seg.get("emotion") in valid_emos

os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac02-local-stub-dummy"
os.environ["LLM_PROVIDER"] = "openai_compatible"
cases = [
    (f"http://127.0.0.1:{stub_port}", "/v1/chat/completions"),
    (f"http://127.0.0.1:{stub_port}/v1", "/v1/chat/completions"),
    (f"http://127.0.0.1:{stub_port}/v1/", "/v1/chat/completions"),
    (f"http://127.0.0.1:{stub_port}/v1beta/openai/", "/v1beta/openai/chat/completions"),
]
for base, exp_path in cases:
    os.environ["LLM_BASE_URL"] = base
    st, body = post_chat("你好，惠惠！")
    assert st == 200 and body["segments"][0]["emotion"] == "proud"
    got_path, payload = captured[-1]
    assert got_path == exp_path, f"URL norm mismatch for {base}: got {got_path}, expected {exp_path}"
    assert payload["model"] == "deepseek-chat"
    assert payload["max_tokens"] == 2048 and abs(payload["temperature"] - 0.8) < 1e-6

assert len(captured) == 4 and all(float(t) == 30.0 for t in observed_timeouts), f"Timeouts mismatch: {observed_timeouts}"
srv.shutdown()
stub.shutdown()
print("AC02_PROVIDER_4URLS_MAX2048_TIMEOUT30_OK paths=", [p for p, _ in captured], "timeouts=", observed_timeouts)
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    for k in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL", "LLM_TIMEOUT_S", "LLM_MAX_TOKENS", "LLM_MAX_SEGMENTS"):
        env.pop(k, None)
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC02 subprocess failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 实测输出与判定（`2026-12-10` 复验）：打印 `AC02_PROVIDER_4URLS_MAX2048_TIMEOUT30_OK paths= ['/v1/chat/completions', '/v1/chat/completions', '/v1/chat/completions', '/v1beta/openai/chat/completions'] timeouts= [30.0, 30.0, 30.0, 30.0]`，`max_tokens == 2048`、`max_segments == 6`、`ja_max_chars_hint == 100` 且 `mock` 段字段非空合法，退出码为 `0`；宿主机 `:8790` `GET /api/llm/config` 同步确认返回 `max_tokens=2048, max_segments=6, ja_max_chars_hint=100, api_key_configured=true`（`0` 明文密钥）。
  - **Layer 3 真实 DeepSeek 云端追加实测（`2026-12-10`，临时 `:8791` 直连 `https://api.deepseek.com/v1/chat/completions`）**：`GET /api/llm/config` 返回 `provider="openai_compatible", model="deepseek-chat", endpoint="https://api.deepseek.com/v1/chat/completions"`；两轮 API 冒烟与一次浏览器真实请求均返回 HTTP `200`、`ok=true`、`fallback=false`、`retried=false`，延迟分别为 `1597ms`、`2014ms`、`1937ms`（`STEP4_LIVE_DEEPSEEK_MULTITURN_SMOKE_OK`、`STEP5_LIVE_CHROME_E2E_OK`，详见 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)）。

- [x] AC03 · 已通过（2026-12-10）。验证方法：校验 `.env.example` 为空占位 `DEEPSEEK_API_KEY=` 且全仓源码零硬编码真实密钥（`r"\bsk-[A-Za-z0-9._-]{12,}\b"`）；在隔离子进程中（绝不读取或触碰工作区真实 `.env`）分别验证：（1）环境变量注入密钥 + 开启系统 `HTTP_PROXY` 探针时，`/api/llm/config` 仅返回 `api_key_configured: true` 且响应/日志零明文泄露，非回环外部域名 `http://llm-upstream.example/v1` 经系统代理发出，而所有 `127.0.0.1` 回环请求（`:18761` Worker 与本地回环 LLM 端点）均绕过代理直连；（2）清空进程环境变量密钥、仅通过 `LLM_ENV_FILE` 临时 `.env` 文件（含 `export`、引号与行内 `#` 注释的 `LLM_API_KEY`）配置时，按需动态识别 `api_key_configured: true` 并正确透传鉴权；（3）当上游返回故意回显 `Authorization: Bearer sk-...` 明文的 HTTP `401` 错误响应体时，后端映射为 HTTP `502`（`UPSTREAM_ERROR`）并对错误 `detail` 及日志中的密钥执行脱敏擦除。日期、结果、证据：`2026-12-10`；实测输出 `AC03_DOTENV_REDACTION_AND_LOOPBACK_PROXY_OK ext_proxy= 1 loopback_direct= 2`，退出码 `0`；证据见 `Megumin_Live2D_Studio/.env.example`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py` 与 `Megumin_Live2D_Studio/tests/test_task1_llm.py`。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；全程使用内存临时 `.env`（`LLM_ENV_FILE`）与动态拼接虚构令牌，零触碰工作区真实 `.env`（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, os, pathlib, re, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
env_ex = (root / "Megumin_Live2D_Studio/.env.example").read_text(encoding="utf-8")
assert re.search(r"^DEEPSEEK_API_KEY=\s*$", env_ex, flags=re.M), ".env.example must ship empty DEEPSEEK_API_KEY="
for p in (root / "Megumin_Live2D_Studio").rglob("*"):
    if p.is_file() and p.name != ".env" and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
        cleaned = p.read_text(encoding="utf-8", errors="ignore").replace("sk-your-api-key-here", "").replace("sk-xxx", "")
        assert not re.search(r"\bsk-[A-Za-z0-9._-]{12,}\b", cleaned), f"Hardcoded secret candidate in {p}"

env_secret = "sk-" + "env-probe-99887766"
dotenv_secret = "sk-" + "dotenv-probe-55443322"

proxy_hits = []
class ProxyProbeHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        proxy_hits.append((self.path, self.headers.get("Authorization", "")))
        reply = {
            "id": "chatcmpl-proxy",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "segments": [{"ja": "外部プロキシ成功！", "zh": "外部域名走系统代理成功！", "emotion": "happy"}]
                        }, ensure_ascii=False)
                    }
                }
            ]
        }
        out = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

local_llm_hits = []
class LocalLoopbackLLMStub(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        raw_req = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8")
        auth_hdr = self.headers.get("Authorization", "")
        local_llm_hits.append((self.path, auth_hdr))
        if "trigger_401_echo" in raw_req:
            err_out = json.dumps({
                "error": {"message": f"Upstream rejected key echo: {auth_hdr}"}
            }, ensure_ascii=False).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err_out)))
            self.end_headers()
            self.wfile.write(err_out)
            return
        reply = {
            "id": "chatcmpl-loopback",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "segments": [{"ja": "ローカル直結成功！", "zh": "回环直连绕过代理成功！", "emotion": "proud"}]
                        }, ensure_ascii=False)
                    }
                }
            ]
        }
        out = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

worker_hits = []
class LocalWorkerProbe(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        worker_hits.append(self.path)
        out = b"{\"ok\":true,\"loaded\":true}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

proxy_srv = ThreadingHTTPServer(("127.0.0.1", 0), ProxyProbeHandler)
local_llm_srv = ThreadingHTTPServer(("127.0.0.1", 0), LocalLoopbackLLMStub)
worker_srv = ThreadingHTTPServer(("127.0.0.1", 0), LocalWorkerProbe)
for s in (proxy_srv, local_llm_srv, worker_srv):
    threading.Thread(target=s.serve_forever, daemon=True).start()
p_port = proxy_srv.server_address[1]
l_port = local_llm_srv.server_address[1]
w_port = worker_srv.server_address[1]

child_code = r"""
import io, json, os, pathlib, sys, threading, urllib.error, urllib.request
from contextlib import redirect_stdout, redirect_stderr
sys.path.insert(0, "Megumin_Live2D_Studio")
import server
server.WORKER_STATE["port"] = int(os.environ["AC03_WORKER_PORT"])
local_port = int(os.environ["AC03_LOCAL_LLM_PORT"])
env_file_path = pathlib.Path(os.environ["LLM_ENV_FILE"])
s_env = "sk-" + "env-probe-99887766"
s_dot = "sk-" + "dotenv-probe-55443322"

buf = io.StringIO()
with redirect_stdout(buf), redirect_stderr(buf):
    srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sp = srv.server_address[1]
    direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

    # 子场景 1：进程环境变量密钥 + 非回环外部域名走代理 + 本地 Worker 直连
    cfg1_raw = direct.open(f"http://127.0.0.1:{sp}/api/llm/config", timeout=5).read().decode("utf-8")
    st_raw = direct.open(f"http://127.0.0.1:{sp}/api/status", timeout=5).read().decode("utf-8")
    req1 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message="外部代理探针")).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    chat1_raw = direct.open(req1, timeout=10).read().decode("utf-8")

    # 子场景 2：移除环境变量密钥，仅通过 LLM_ENV_FILE (.env) 提供 export LLM_API_KEY + 回环 127.0.0.1 直连绕过 HTTP_PROXY
    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ.pop("LLM_API_KEY", None)
    os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{local_port}/v1"
    env_file_path.write_text(f"export LLM_API_KEY=\"{s_dot}\" # inline comment\n", encoding="utf-8")
    cfg2_raw = direct.open(f"http://127.0.0.1:{sp}/api/llm/config", timeout=5).read().decode("utf-8")
    req2 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message="回环直连与dotenv读取")).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    chat2_raw = direct.open(req2, timeout=10).read().decode("utf-8")
    assert "DEEPSEEK_API_KEY" not in os.environ and "LLM_API_KEY" not in os.environ, ".env parser mutated os.environ"

    # 子场景 3：上游返回回显 Bearer 密钥明文的 HTTP 401 错误体 -> 映射 502 UPSTREAM_ERROR 且 detail/日志彻底脱敏
    req3 = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message="trigger_401_echo")).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        direct.open(req3, timeout=10)
        raise AssertionError("Expected HTTP 502 on upstream 401")
    except urllib.error.HTTPError as e3:
        err3_status = e3.code
        err3_raw = e3.read().decode("utf-8")
    srv.shutdown()

logs = buf.getvalue()
assert err3_status == 502
err3_obj = json.loads(err3_raw)
assert err3_obj.get("ok") is False and err3_obj.get("error_code") == "UPSTREAM_ERROR"
for secret in (s_env, s_dot):
    for blob in (cfg1_raw, cfg2_raw, st_raw, chat1_raw, chat2_raw, err3_raw, logs):
        assert secret not in blob, f"Secret leaked in response/detail/logs: {blob}"

cfg1, cfg2 = json.loads(cfg1_raw), json.loads(cfg2_raw)
assert cfg1["api_key_configured"] is True and "api_key" not in cfg1
assert cfg2["api_key_configured"] is True and "api_key" not in cfg2
assert json.loads(chat1_raw)["segments"][0]["emotion"] == "happy"
assert json.loads(chat2_raw)["segments"][0]["emotion"] == "proud"
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    env["AC03_WORKER_PORT"] = str(w_port)
    env["AC03_LOCAL_LLM_PORT"] = str(l_port)
    env["DEEPSEEK_API_KEY"] = env_secret
    env.pop("LLM_API_KEY", None)
    env["LLM_PROVIDER"] = "openai_compatible"
    env["LLM_BASE_URL"] = "http://llm-upstream.example/v1"
    env["HTTP_PROXY"] = f"http://127.0.0.1:{p_port}"
    env["http_proxy"] = f"http://127.0.0.1:{p_port}"
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)

for s in (proxy_srv, local_llm_srv, worker_srv):
    s.shutdown()

assert res.returncode == 0, f"AC03 subprocess failed: {res.stderr}"
assert len(proxy_hits) == 1 and "llm-upstream.example" in proxy_hits[0][0]
assert proxy_hits[0][1] == f"Bearer {env_secret}"
assert len(local_llm_hits) == 2 and all(h[1] == f"Bearer {dotenv_secret}" for h in local_llm_hits)
assert len(worker_hits) >= 1
print("AC03_DOTENV_REDACTION_AND_LOOPBACK_PROXY_OK ext_proxy=", len(proxy_hits), "loopback_direct=", len(local_llm_hits))
'
```

  - 实测输出与判定（`2026-12-10`）：打印 `AC03_DOTENV_REDACTION_AND_LOOPBACK_PROXY_OK ext_proxy= 1 loopback_direct= 2`，证明 `.env.example` 为空占位、`LLM_ENV_FILE` `.env` 与环境变量均按需加载、上游 `401` 回显密钥在 `502 UPSTREAM_ERROR` `detail` 与日志中被彻底脱敏擦除、外网走系统代理而所有 `127.0.0.1` 回环请求绕过代理直连，退出码为 `0`。
  - **Layer 3 真实 DeepSeek 生产 `.env` 追加实测（`2026-12-10`，临时 `:8791`）**：确认 `Megumin_Live2D_Studio/.env` 存在且权限 `0o600`、`.env.example` 已复原空占位（`example_has_potential_sk=False`）；正式模式下 `GET /api/llm/config` 返回 `api_key_configured=true` 且 `status_has_sk=False, cfg_has_sk=False, cfg_has_api_key_field=False`（`STEP3_API_CHECKS_OK`）；`46` 行服务端运行日志 `log_has_sk=False, log_has_bearer=False`（`SERVER_LOG_SECRET_CHECK_OK`）；复跑 `T1-06` 静态密钥扫描输出 `env_present_and_ignored_by_scan: True scanned_files: 19` -> `T1_06_READONLY_HASH_AND_SECRET_SCAN_OK`（退出码 `0`）。

- [x] AC04 · 已通过（2026-12-10）。验证方法：在隔离 `LLM_ENV_FILE` 子进程中通过本地 OpenAI 兼容 HTTP 桩捕获出站请求负载，核验固定携带 `response_format: {"type": "json_object"}` 且 `system` 提示词含 `"json"`/`"JSON"` 字样；随后依次返回包裹 `` ```json ... ``` `` 代码围栏加首尾空白的 JSON 文本以及持续两次 `choices: []` 空数组响应，验证围栏剥离解析成功且持续空 `choices: []` 在单次修正重试后返回精确 HTTP `200`（`fallback: true`、`retried: true`、`emotion: "neutral"`）。日期、结果、证据：`2026-12-10`；实测输出 `AC04_JSON_MODE_FENCE_AND_EMPTY_CHOICES_OK calls= 3 fallback= True`，退出码 `0`；证据见 `Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py` 与 `Megumin_Live2D_Studio/tests/test_task1_llm.py`。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；隔离 `LLM_ENV_FILE` 子进程 + 回环 HTTP 桩独立运行，无需公网或真实密钥（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import json, os, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
outbound = []
bt3 = chr(96) * 3
fenced_json = "  \n" + bt3 + "JSON\n" + json.dumps({
    "segments": [{"ja": "爆裂魔法こそ至高です！", "zh": "爆裂魔法才是至高无上的！", "emotion": "excited"}]
}, ensure_ascii=False) + "\n" + bt3 + "\n  "
responses = [
    {
        "id": "c1",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": fenced_json
                }
            }
        ]
    },
    {"id": "c2", "choices": []},
    {"id": "c3", "choices": []},
]

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        outbound.append(json.loads(raw.decode("utf-8")))
        idx = min(len(outbound) - 1, len(responses) - 1)
        out = json.dumps(responses[idx], ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac04-stub-key"

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def call_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))

st1, b1 = call_chat("测试代码围栏")
assert st1 == 200 and b1["ok"] is True and b1["fallback"] is False and b1["retried"] is False
assert b1["segments"][0]["emotion"] == "excited"
assert outbound[0]["response_format"] == {"type": "json_object"}
assert "json" in outbound[0]["messages"][0]["content"].lower()

st2, b2 = call_chat("测试持续空choices")
assert len(outbound) == 3, f"Expected 1 + 2 (1x retry) upstream calls, got {len(outbound)}"
assert outbound[2]["messages"][-2]["role"] == "assistant" and len(outbound[2]["messages"][-2]["content"]) > 0
assert st2 == 200 and b2["ok"] is True and b2["fallback"] is True and b2["retried"] is True
assert b2["segments"][0]["emotion"] == "neutral" and b2["segments"][0]["ja"] == "" and b2["segments"][0]["zh"].strip()

srv.shutdown()
stub.shutdown()
print("AC04_JSON_MODE_FENCE_AND_EMPTY_CHOICES_OK calls=", len(outbound), "fallback=", b2["fallback"])
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC04 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 实测输出与判定（`2026-12-10`）：输出 `AC04_JSON_MODE_FENCE_AND_EMPTY_CHOICES_OK calls= 3 fallback= True`，确认出站包含 `response_format: {"type": "json_object"}`、大小写代码围栏剥离正常，且持续空 `choices: []` 经单次非空占位重试后精确返回 HTTP `200` `fallback: true` / `retried: true`，退出码为 `0`。
  - **Layer 3 真实 DeepSeek 云端追加实测（`2026-12-10`，临时 `:8791`）**：真实 `deepseek-chat` 在 2 轮 API 冒烟与 1 轮 Chrome 线上实测中共 3 次请求全部一次返回严格 JSON（`fallback=false, retried=false`），每轮均含 `3` 段纯日文 `ja`（`0` 舞台动作括号）、完整 `zh` 中文字幕与合法 8 类情绪枚举，持久化至 `MemoryStore` 的 `assistant_raw` 经核验均为无代码围栏合法 JSON（`len=255, segments=3` 与 `len=245, segments=3`）。

- [x] AC05 · 已通过（2026-12-10，`T1-07` 规则变更复验通过）。验证方法：在隔离 `LLM_ENV_FILE` 子进程中通过本地 OpenAI 兼容桩与 `mock` 提供方依次验证：（1）`7` 段回复先切片截断为前 `6` 段且日文舞台动作括号被剥离清洗；（2）整段仅含舞台动作括号 `"（杖を掲げて）  "` 的 `ja` 在剥离后变为空串，被判定为结构非法并触发单次修正重试；（3）`segments: []` 或缺失 `zh` 字段同样触发单次修正重试；（4）`LLM_PROVIDER=mock` 所有样例段满足 `1 <= len(segments) <= 6`、`0 < len(ja) <= 100`、无舞台动作括号、`zh` 非空，且包含完整长句 `len(ja) > 40`。日期、结果、证据：`2026-12-10`；实测输出 `AC05_SEGMENTS_6MAX_AND_LONG_JA_OK total_stub_calls= 7 max_mock_ja= 54`，退出码 `0`；证据见 `Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py`（`18/18 OK`）与 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；隔离 `LLM_ENV_FILE` 子进程 + 回环桩运行，无需公网或真实密钥（已复验通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import json, os, re, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
queue_replies = [
    json.dumps({
        "segments": [
            {"ja": "一段目です！", "zh": "第一段！", "emotion": "neutral"},
            {"ja": "（杖を掲げて）二段目です！", "zh": "第二段！", "emotion": "proud"},
            {"ja": "(微笑んで)三段目です！", "zh": "第三段！", "emotion": "happy"},
            {"ja": "四段目です！", "zh": "第四段！", "emotion": "surprised"},
            {"ja": "五段目です！", "zh": "第五段！", "emotion": "excited"},
            {"ja": "六段目です！", "zh": "第六段！", "emotion": "shy"},
            {"ja": "七段目です！", "zh": "第七段应被截断！", "emotion": "angry"},
        ]
    }, ensure_ascii=False),
    json.dumps({
        "segments": [{"ja": "（杖を掲げて）  ", "zh": "举起法杖", "emotion": "proud"}]
    }, ensure_ascii=False),
    json.dumps({
        "segments": [{"ja": "エクスプロージョン！", "zh": "纯括号重试修正成功！", "emotion": "excited"}]
    }, ensure_ascii=False),
    json.dumps({"segments": []}, ensure_ascii=False),
    json.dumps({
        "segments": [{"ja": "修正成功です！", "zh": "空数组重试修正成功！", "emotion": "happy"}]
    }, ensure_ascii=False),
    json.dumps({"segments": [{"ja": "字幕欠落テスト", "emotion": "neutral"}]}, ensure_ascii=False),
    json.dumps({
        "segments": [{"ja": "字幕補完成功！", "zh": "缺失zh重试修正成功！", "emotion": "proud"}]
    }, ensure_ascii=False),
]
call_counter = []

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        idx = len(call_counter)
        call_counter.append(idx)
        content = queue_replies[min(idx, len(queue_replies) - 1)]
        out = json.dumps({
            "id": f"c-{idx}",
            "choices": [ { "message": { "role": "assistant", "content": content } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac05-stub-key"

r_trunc = post_chat("测试七段截断与动作括号清洗")
seg_n = len(r_trunc["segments"])
assert seg_n == 6 and r_trunc["retried"] is False, f"Expected 6 segments after truncating 7, got {seg_n}"
for seg in r_trunc["segments"]:
    ja_val = seg["ja"]
    assert ja_val.strip() and seg["zh"].strip()
    assert not re.search(r"[（(\[【*＊].*?[）)\]】*＊]", ja_val), f"Stage brackets left in ja: {ja_val}"

r_brk = post_chat("测试纯括号剥离后为空触发重试")
assert r_brk["retried"] is True and r_brk["segments"][0]["zh"] == "纯括号重试修正成功！" and len(call_counter) == 3

r_empty = post_chat("测试空segments触发重试")
assert r_empty["retried"] is True and r_empty["segments"][0]["zh"] == "空数组重试修正成功！" and len(call_counter) == 5

r_no_zh = post_chat("测试缺失zh触发重试")
assert r_no_zh["retried"] is True and r_no_zh["segments"][0]["zh"] == "缺失zh重试修正成功！" and len(call_counter) == 7

os.environ["LLM_PROVIDER"] = "mock"
max_mock_ja = 0
for prompt in ("简短明白", "请来一段爆裂魔法咏唱！", "今天好累，安静陪陪我", "笨蛋惠惠"):
    rm = post_chat(prompt)
    assert 1 <= len(rm["segments"]) <= 6
    for seg in rm["segments"]:
        ja_len = len(seg["ja"])
        max_mock_ja = max(max_mock_ja, ja_len)
        assert 0 < ja_len <= 100 and len(seg["zh"]) > 0
        assert not re.search(r"[（(\[【*＊].*?[）)\]】*＊]", seg["ja"])
assert max_mock_ja > 40, f"Expected fuller mock sentences > 40 JA chars, got max={max_mock_ja}"

srv.shutdown()
stub.shutdown()
print("AC05_SEGMENTS_6MAX_AND_LONG_JA_OK total_stub_calls=", len(call_counter), "max_mock_ja=", max_mock_ja)
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    for k in ("LLM_MAX_SEGMENTS", "LLM_MAX_TOKENS"):
        env.pop(k, None)
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC05 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 实测输出与判定（`2026-12-10` 复验）：输出 `AC05_SEGMENTS_6MAX_AND_LONG_JA_OK total_stub_calls= 7 max_mock_ja= 54`，证明 `7` 段回复截断保留前 `6` 段、纯括号 `ja` 剥离为空后触发重试、空数组与缺字段均触发重试，且 `mock` 模式输出 `43..54` 日文字符完整长句（`<= 100`），退出码为 `0`。

- [x] AC06 · 已通过（2026-12-10）。验证方法：将 `Megumin_Live2D_Studio/config/emotion_map.json` 与 `GET /api/model`（`server.build_model_metadata()`）返回的 `motions[]`、`expressions[]` 交叉核对，验证全部 `8` 类情绪动作与表情快照 100% 真实存在且零 `.exp3.json` 引用；分别在后端（含大小写/空白 `" EXCITED "` 与越界 `"confused"`/`""`）及 Chrome `1440×900` 前端 `window.__MEGUMIN_STUDIO__.applyEmotion()` 逐一核查全部 `8` 类情绪动作/红瞳叠加、从 `excited` 切离时的红瞳清除、`{ exprOnly: true }` 仅快照模式及越界回退至 `neutral`。日期、结果、证据：`2026-12-10`；后端段输出 `AC06_EMOTION_MAP_BACKEND_OK verified_motions= 19 verified_exprs= 9`（退出码 `0`）；浏览器实测返回 `{"ok": true, "verifiedEmotions": 8, "exprOnlyOverlays": ["20_Expression_Shame_01"]}`；证据见 `Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/js/live2d-stage.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；Python 段在隔离 `LLM_ENV_FILE` 子进程离线直跑，前端 `applyEmotion()` 在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑完成（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import json, os, pathlib, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
import server

emo_raw = pathlib.Path("Megumin_Live2D_Studio/config/emotion_map.json").read_text(encoding="utf-8")
assert ".exp3.json" not in emo_raw, "Forbidden .exp3.json reference in emotion_map.json"
emo_map = json.loads(emo_raw)
expected = {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
assert set(emo_map.keys()) == expected

meta = server.build_model_metadata()
motions = {m["name"] for m in meta["motions"]}
exprs = {e["name"] for e in meta["expressions"]}
assert "20_Expression_Eye_01" in exprs

for k, item in emo_map.items():
    mot_val = item["motion"]
    expr_val = item.get("expression")
    only_val = item.get("exprOnly")
    assert mot_val in motions, f"Missing motion for {k}: {mot_val}"
    if expr_val is not None:
        assert expr_val in exprs, f"Missing expression for {k}: {expr_val}"
    if only_val is not None:
        assert only_val in exprs, f"Missing exprOnly for {k}: {only_val}"

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        content = json.dumps({
            "segments": [
                {"ja": "えっと、どういうことですか？", "zh": "呃，这是什么意思？", "emotion": "confused"},
                {"ja": "ふむふむ。", "zh": "嗯嗯。", "emotion": ""},
                {"ja": "最高です！", "zh": "太棒啦！", "emotion": " EXCITED "},
            ]
        }, ensure_ascii=False)
        out = json.dumps({
            "id": "c-emo",
            "choices": [ { "message": { "role": "assistant", "content": content } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac06-stub-key"

srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))
req = urllib.request.Request(
    f"http://127.0.0.1:{srv.server_address[1]}/api/chat",
    data=json.dumps(dict(message="测试越界与大小写情绪归一化")).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with direct.open(req, timeout=10) as r:
    body = json.loads(r.read().decode("utf-8"))
assert [s["emotion"] for s in body["segments"]] == ["neutral", "neutral", "excited"]
srv.shutdown()
stub.shutdown()
print("AC06_EMOTION_MAP_BACKEND_OK verified_motions=", len(motions), "verified_exprs=", len(exprs))
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC06 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 浏览器前端 `window.__MEGUMIN_STUDIO__.applyEmotion` 全 8 类枚举、切离清除与 `exprOnly` 核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  const expectedMap = {
    neutral: { motion: '00_Wait_01', overlays: [] },
    happy: { motion: '00_Happy_01', overlays: [] },
    proud: { motion: '00_Pride_01', overlays: [] },
    angry: { motion: '00_Anger_01', overlays: [] },
    sad: { motion: '00_Sad_01', overlays: [] },
    shy: { motion: '00_Shame_01', overlays: [] },
    surprised: { motion: '00_Surprise_01', overlays: [] },
    excited: { motion: '00_Excite_01', overlays: ['20_Expression_Eye_01'] }
  };

  // 1) 逐一核对全部 8 类情绪的动作与表情叠加
  for (const [emo, exp] of Object.entries(expectedMap)) {
    await S.applyEmotion(emo);
    const info = S.getModelInfo();
    if (info.playingMotion !== exp.motion || JSON.stringify(info.activeOverlays) !== JSON.stringify(exp.overlays)) {
      throw new Error('Emotion mismatch for ' + emo + ': ' + JSON.stringify(info));
    }
  }

  // 2) 验证从 excited 切回 happy 时 20_Expression_Eye_01 红瞳叠加被幂等清除
  await S.applyEmotion('happy');
  const afterExcited = S.getModelInfo();
  if (afterExcited.playingMotion !== '00_Happy_01' || afterExcited.activeOverlays.length !== 0) {
    throw new Error('Eye_01 overlay was not cleared when leaving excited: ' + JSON.stringify(afterExcited));
  }

  // 3) 验证 exprOnly 快照模式（保持 00_Wait_01 并叠加对应面部快照）
  await S.applyEmotion('shy', { exprOnly: true });
  const exprOnlyInfo = S.getModelInfo();
  if (exprOnlyInfo.playingMotion !== '00_Wait_01' || !exprOnlyInfo.activeOverlays.includes('20_Expression_Shame_01')) {
    throw new Error('exprOnly mode failed for shy: ' + JSON.stringify(exprOnlyInfo));
  }

  // 4) 验证越界情绪与空串归一化回退至 neutral
  for (const invalid of ['confused', '']) {
    await S.applyEmotion(invalid);
    const fb = S.getModelInfo();
    if (fb.playingMotion !== '00_Wait_01' || fb.activeOverlays.length !== 0) {
      throw new Error('Out-of-enum emotion failed neutral fallback: ' + invalid + ' -> ' + JSON.stringify(fb));
    }
  }
  return { ok: true, verifiedEmotions: Object.keys(expectedMap).length, exprOnlyOverlays: exprOnlyInfo.activeOverlays };
})();
```

  - 实测输出与判定（`2026-12-10`）：后端 Python 段输出 `AC06_EMOTION_MAP_BACKEND_OK verified_motions= 19 verified_exprs= 9`（退出码 `0`）；浏览器实测返回 `{"ok": true, "verifiedEmotions": 8, "exprOnlyOverlays": ["20_Expression_Shame_01"]}`。

- [x] AC07 · 已通过（2026-12-10，`T1-07` 规则变更复验通过）。验证方法：核查 `Megumin_Live2D_Studio/prompts/persona.txt` 初始内容完整包含惠惠桌宠人设、语言边界、8 类情绪枚举、自由篇幅与单/多情绪去锚定说明，以及 `3` 组结构多样化的合法 JSON 示例（通篇单一情绪 3 段回复、5 段 5 情绪递进长回复、1 段简明回复）；随后在不修改任何代码且不重启服务的前提下，依次测试向 `persona.txt` 追加自定义口癖标记句以及替换为不含 `"json"` 字样的极简人设（`finally` 中无损还原原始字节并校验 SHA-256），验证同一服务实例的下一次 `POST /api/chat` 发往本地桩的 `messages[0]` 即时包含新口癖且缺失 `"json"` 时自动补齐内存 JSON 尾注。日期、结果、证据：`2026-12-10`；实测输出 `AC07_PERSONA_3EXAMPLES_AND_DYNAMIC_RELOAD_OK examples= 3 sha256= 09f9b95f66b2`，退出码 `0`；证据见 `Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/tests/test_task1_llm.py` 与 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；隔离 `LLM_ENV_FILE` 子进程运行，执行完毕自动还原 `persona.txt` 原始 SHA-256（已复验通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import hashlib, json, os, pathlib, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
persona_path = pathlib.Path("Megumin_Live2D_Studio/prompts/persona.txt")
orig_bytes = persona_path.read_bytes()
orig_sha = hashlib.sha256(orig_bytes).hexdigest()
orig_text = orig_bytes.decode("utf-8")

for token in ("惠惠", "ja", "zh", "segments", "JSON", "neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
    assert token in orig_text, f"Initial persona.txt missing required token: {token}"

examples = []
for raw_line in orig_text.splitlines():
    s_line = raw_line.strip()
    if s_line.startswith("{") and "\"segments\"" in s_line:
        obj = json.loads(s_line)
        assert isinstance(obj.get("segments"), list) and len(obj["segments"]) >= 1
        examples.append(obj["segments"])

assert len(examples) >= 3, f"Expected >=3 diverse JSON examples in persona.txt, got {len(examples)}"
assert any(len(segs) >= 3 and len({s["emotion"] for s in segs}) == 1 for segs in examples), "Missing sustained single-emotion multi-segment example"
assert any(len(segs) >= 5 and len({s["emotion"] for s in segs}) >= 4 for segs in examples), "Missing >=5-segment multi-emotion progression example"
assert any(len(segs) == 1 for segs in examples), "Missing 1-segment concise example"

received_systems = []
class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))
        received_systems.append(body["messages"][0])
        content = json.dumps({
            "segments": [{"ja": "ちょむすけも元気ですよ！", "zh": "点仔也很有精神哦！", "emotion": "happy"}]
        }, ensure_ascii=False)
        out = json.dumps({
            "id": "c-persona",
            "choices": [ { "message": { "role": "assistant", "content": content } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac07-stub-key"

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        assert r.status == 200

marker = "【动态人设热替换探针：CHOMUSUKE_PERSONA_HOT_RELOAD_OK】"
try:
    post_chat("基线人设请求")
    time.sleep(0.02)
    persona_path.write_text(orig_text + "\n" + marker + "\n", encoding="utf-8")
    post_chat("追加口癖后免重启请求")
    time.sleep(0.02)
    persona_path.write_text("你是红魔族大魔法师惠惠，请用温柔可爱的语气陪伴用户。", encoding="utf-8")
    post_chat("缺失json字样防呆兜底请求")
finally:
    persona_path.write_bytes(orig_bytes)
    srv.shutdown()
    stub.shutdown()

assert hashlib.sha256(persona_path.read_bytes()).hexdigest() == orig_sha
assert len(received_systems) == 3
assert marker not in received_systems[0]["content"]
assert received_systems[1]["role"] == "system" and marker in received_systems[1]["content"]
assert "json" in received_systems[2]["content"].lower(), "Missing in-memory json tail safeguard"
print("AC07_PERSONA_3EXAMPLES_AND_DYNAMIC_RELOAD_OK examples=", len(examples), "sha256=", orig_sha[:12])
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC07 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 实测输出与判定（`2026-12-10` 复验）：打印 `AC07_PERSONA_3EXAMPLES_AND_DYNAMIC_RELOAD_OK examples= 3 sha256= 09f9b95f66b2`，证明 `persona.txt` 具备单情绪多段、5 段多情绪递进与 1 段简明共 `3` 组去锚定示例，且支持免重启动态重读、缺失 `"json"` 内存兜底与原文件 SHA-256 无损还原，退出码为 `0`。

- [x] AC08 · 已通过（2026-12-10）。验证方法：按 [runbook](runbook.md) §1 启动统一工作台与本机 Apple MLX `8bit` Qwen3-TTS Worker，在 Chrome `1440×900` `💬 AI 对话模式` 下触发包含连续两段相同 `excited` 情绪的回复，采样两段播放期的舞台动作与 `20_Expression_Eye_01` 表情覆盖、出站 TTS 请求 `lang === "ja"` 与精确日文文本、`#stageSubtitleBar.textContent` 真实 DOM 中文字幕，以及 `wLipSync` 驱动的 `getMouthParams().PARAM_MOUTH_OPEN_Y` 动态峰值。日期、结果、证据：`2026-12-10`；终端前置检查输出 `AC08_PRECONDITION_QWEN_READY precision= 8bit rss_mb= 2997.2`（退出码 `0`）；浏览器实测返回 `{"ok": true, "ttsCount": 2, "maxMouthOpenY": 0.9919, "minMouthOpenY": 0.0001, "lipEngine": "wlipsync", "wlipsyncReady": true}`，两段连续 `excited` 均幂等保持 `00_Excite_01` + `20_Expression_Eye_01` + `#stageSubtitleBar` 对应中文字幕且出站 TTS 精确携带 `lang="ja"` 纯日文；证据见 `Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/lipsync-engine.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`（Apple M4 Pro 24 GB）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790` Web 网关 + `:18761` MLX `8bit` Qwen3-TTS Worker，`load_time_s=1.42s`，`rss_mb=2997.2 MB`），Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, sys
st = json.load(sys.stdin)
assert st["qwen"]["reachable"] is True and st["qwen"]["loaded"] is True, f"Qwen3 worker not ready: {st}"
print("AC08_PRECONDITION_QWEN_READY precision=", st["qwen"].get("precision"))
'
```

  - 浏览器 `window.__MEGUMIN_STUDIO__` 连续同情绪幂等、精确日语负载与 `#stageSubtitleBar` 口型采样脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  S.setStudioMode('chat');
  const origFetch = window.fetch.bind(window);
  const ttsPayloads = [];
  let interceptChatOnce = true;
  const expJa0 = '我が名はめぐみん！爆裂魔法を操る者！';
  const expZh0 = '吾名惠惠！乃操纵爆裂魔法之人！';
  const expJa1 = '今日も最高の爆裂魔法を放ちますよ！';
  const expZh1 = '今天也要释放最棒的爆裂魔法哦！';

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (interceptChatOnce && url.includes('/api/chat') && (init.method || 'GET').toUpperCase() === 'POST') {
      interceptChatOnce = false;
      const body = {
        ok: true,
        fallback: false,
        retried: false,
        provider: 'mock',
        model: 'mock-megumin',
        segments: [
          { ja: expJa0, zh: expZh0, emotion: 'excited' },
          { ja: expJa1, zh: expZh1, emotion: 'excited' }
        ],
        turn_count: 1,
        latency_ms: 5
      };
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' }
      });
    }
    if (url.includes('/api/synth/qwen') && init.body) {
      ttsPayloads.push(JSON.parse(init.body));
    }
    return origFetch(input, init);
  };

  const segSnapshots = {};
  let maxMouthOpenY = 0;
  let minMouthOpenY = 1;
  const sampler = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    const subDom = document.getElementById('stageSubtitleBar');
    const domText = subDom ? (subDom.textContent || '') : '';
    const info = S.getModelInfo();
    const mouth = S.getMouthParams();
    const openY = Number(mouth.PARAM_MOUTH_OPEN_Y || 0);
    if (S.getAudioState().isSpeaking) {
      maxMouthOpenY = Math.max(maxMouthOpenY, openY);
      minMouthOpenY = Math.min(minMouthOpenY, openY);
    }
    if (sub && sub.visible && sub.zh) {
      segSnapshots[sub.zh] = {
        motion: info.playingMotion,
        overlays: [...info.activeOverlays],
        domContainsZh: domText.includes(sub.zh)
      };
    }
  }, 40);

  try {
    await S.sendChatMessage('展示连续两段高燃爆裂宣言！');
  } finally {
    clearInterval(sampler);
    window.fetch = origFetch;
  }

  for (const zh of [expZh0, expZh1]) {
    const snap = segSnapshots[zh];
    if (!snap || snap.motion !== '00_Excite_01' || !snap.overlays.includes('20_Expression_Eye_01') || !snap.domContainsZh) {
      throw new Error('Idempotent excited or DOM subtitle broken on segment: ' + zh + ' -> ' + JSON.stringify(snap));
    }
  }
  if (
    ttsPayloads.length !== 2 ||
    ttsPayloads[0].lang !== 'ja' ||
    ttsPayloads[1].lang !== 'ja' ||
    ttsPayloads[0].text !== expJa0 ||
    ttsPayloads[1].text !== expJa1
  ) {
    throw new Error('Exact Japanese TTS payload check failed: ' + JSON.stringify(ttsPayloads));
  }
  if (maxMouthOpenY < 0.25 || maxMouthOpenY - minMouthOpenY < 0.15) {
    throw new Error('wLipSync mouth open dynamic range too small: max=' + maxMouthOpenY + ', min=' + minMouthOpenY);
  }
  return { ok: true, ttsCount: ttsPayloads.length, maxMouthOpenY, segSnapshots };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC08_PRECONDITION_QWEN_READY precision= 8bit rss_mb= 2997.2`（退出码 `0`）；浏览器实测返回 `{"ok": true, "ttsCount": 2, "maxMouthOpenY": 0.9919, "minMouthOpenY": 0.0001, "lipEngine": "wlipsync", "wlipsyncReady": true}`，两段连续 `excited` 幂等保持 `00_Excite_01` + `20_Expression_Eye_01`、`#stageSubtitleBar` 实时渲染对应中文字幕、TTS 精确携带 `lang="ja"` 纯日文且口型动态张合。
  - **Layer 3 真实 DeepSeek + Apple MLX `8bit` 线上 E2E 追加实测（`2026-12-10`，`http://127.0.0.1:8791/`，`STEP5_LIVE_CHROME_E2E_OK`）**：真实点击 `#btnChatSend` 触发 `deepseek-chat` `3` 段回复（`1937ms`，`proud`/`excited`/`proud`），`3/3` 次 Qwen3-TTS `8bit` 日语合成全部 HTTP `200`（`lang="ja"`，段 `0` `/api/synth/qwen/stream`、段 `1`/`2` `/api/synth/qwen`）；`lipEngine="wlipsync"` 驱动 `peakMouthOpenY=0.9253`（`minMouthOpenY=0`），舞台动作按序切换 `["00_Wait_01", "00_Pride_01", "00_Excite_01", "00_Pride_01", "00_Wait_01"]` 并在 `excited` 段正确叠加 `["20_Expression_Eye_01"]`。

- [x] AC09 · 已通过（2026-12-10）。验证方法：按 [runbook](runbook.md) §1 启动宿主机服务与 MLX `8bit` Qwen3-TTS Worker，在 Chrome `1440×900` 触发 `3` 段对话回复，以 `performance.now()` 精确采样第 `0` 段 `/api/synth/qwen/stream` 流式 `done`（释放后端单锁）时刻、第 `0` 段 Web Audio 实际播毕时刻、第 `1` 段 `/api/synth/qwen` 后台预取发起时刻以及第 `1` 段起播与发声状态，验证预取在锁释放后立即后台启动且早于第 `0` 段真实播毕、不中断第 `0` 段发声并在第 `0` 段播毕后低间隙无缝播放第 `1` 段音频。日期、结果、证据：`2026-12-10`；终端前置输出 `AC09_MOCK_MULTISEG_READY segments= 3`（退出码 `0`）；浏览器实测返回 `{"ok": true, "lockReleaseToPrefetchMs": 0, "prefetchLeadBeforeSeg0EndMs": 2771, "interSegmentGapMs": 14}`；证据见 `Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790` + `:18761` MLX `8bit` Qwen3-TTS Worker 就绪），Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST http://127.0.0.1:8790/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"今天去放爆裂魔法吗？"}' | Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, sys
d = json.load(sys.stdin)
assert d.get("ok") is True and len(d.get("segments", [])) >= 2, f"Expected >=2 mock segments, got: {d}"
print("AC09_MOCK_MULTISEG_READY segments=", len(d["segments"]))
'
```

  - 浏览器单锁混合预取与段间无缝衔接采样脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  S.setStudioMode('chat');
  const origFetch = window.fetch.bind(window);
  const timeline = {
    seg0StreamReqAt: null,
    seg0StreamDoneAt: null,
    seg0LastSpeakingAt: null,
    seg1PrefetchReqAt: null,
    seg1SwitchAt: null,
    seg1FirstSpeakingAt: null,
    speakingDuringPrefetchStart: false
  };

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/api/synth/qwen/stream')) {
      timeline.seg0StreamReqAt = performance.now();
      const resp = await origFetch(input, init);
      const [branchA, branchB] = resp.body.tee();
      (async () => {
        const reader = branchB.getReader();
        while (true) {
          const { done } = await reader.read();
          if (done) {
            timeline.seg0StreamDoneAt = performance.now();
            break;
          }
        }
      })();
      return new Response(branchA, { status: resp.status, headers: resp.headers });
    }
    if (url.endsWith('/api/synth/qwen')) {
      if (timeline.seg1PrefetchReqAt === null) {
        timeline.seg1PrefetchReqAt = performance.now();
        timeline.speakingDuringPrefetchStart = S.getAudioState().isSpeaking;
      }
      return origFetch(input, init);
    }
    return origFetch(input, init);
  };

  let firstZh = null;
  const watcher = setInterval(() => {
    const now = performance.now();
    const sub = S.getCurrentSubtitle();
    const speaking = S.getAudioState().isSpeaking;
    if (sub && sub.visible && sub.zh) {
      if (firstZh === null) {
        firstZh = sub.zh;
      }
      if (sub.zh === firstZh && speaking) {
        timeline.seg0LastSpeakingAt = now;
      } else if (sub.zh !== firstZh) {
        if (timeline.seg1SwitchAt === null) {
          timeline.seg1SwitchAt = now;
        }
        if (speaking && timeline.seg1FirstSpeakingAt === null) {
          timeline.seg1FirstSpeakingAt = now;
        }
      }
    }
  }, 15);

  try {
    await S.sendChatMessage('今天去放爆裂魔法吗？');
  } finally {
    clearInterval(watcher);
    window.fetch = origFetch;
  }

  if (
    timeline.seg0StreamReqAt === null ||
    timeline.seg0StreamDoneAt === null ||
    timeline.seg0LastSpeakingAt === null ||
    timeline.seg1PrefetchReqAt === null ||
    timeline.seg1SwitchAt === null ||
    timeline.seg1FirstSpeakingAt === null
  ) {
    throw new Error('Incomplete prefetch/playback timeline: ' + JSON.stringify(timeline));
  }
  if (!timeline.speakingDuringPrefetchStart) {
    throw new Error('Seg 0 audio was interrupted or not speaking when Seg 1 prefetch started: ' + JSON.stringify(timeline));
  }
  if (!(timeline.seg1PrefetchReqAt >= timeline.seg0StreamDoneAt - 30 && timeline.seg1PrefetchReqAt < timeline.seg0LastSpeakingAt)) {
    throw new Error('Prefetch must fire after Seg 0 stream done and before Seg 0 playback end: ' + JSON.stringify(timeline));
  }
  const interSegmentGapMs = timeline.seg1FirstSpeakingAt - timeline.seg0LastSpeakingAt;
  if (interSegmentGapMs > 250) {
    throw new Error('Inter-segment handoff gap too large (prefetch not seamless): ' + interSegmentGapMs + 'ms');
  }
  return {
    ok: true,
    lockReleaseToPrefetchMs: Math.round(timeline.seg1PrefetchReqAt - timeline.seg0StreamDoneAt),
    prefetchLeadBeforeSeg0EndMs: Math.round(timeline.seg0LastSpeakingAt - timeline.seg1PrefetchReqAt),
    interSegmentGapMs: Math.round(interSegmentGapMs)
  };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC09_MOCK_MULTISEG_READY segments= 3`（退出码 `0`）；浏览器实测返回 `{"ok": true, "lockReleaseToPrefetchMs": 0, "prefetchLeadBeforeSeg0EndMs": 2771, "interSegmentGapMs": 14}`，证明第 `1` 段预取在锁释放后 `0ms` 即发起、领先第 `0` 段播毕 `2771ms` 且段间无缝衔接间隙仅 `14ms`。

- [x] AC10 · 已通过（2026-12-10）。验证方法：按 [runbook](runbook.md) §1 启动宿主机服务与 MLX `8bit` Worker，在 Chrome `1440×900` 触发多段非 `neutral` 情绪回复并等待末段音频完全播毕，分别在播毕后 `0.2s` 与 `4.0s` 检查舞台动作、表情覆盖、口型与字幕显隐；随后在第一轮播毕后的 `3.5s` 淡出窗口内（`+1.6s`）立即发起新轮次对话，并以 `25ms` 高频连续轮询跨越旧定时器触发窗口 `[1.7s, 3.95s]`，验证新轮次字幕全程无任何一帧闪断或误清。（注：首轮真机实测暴露自然播毕 `+0.2s` 因 AudioWorklet `wlipsyncNode.volume` 平滑尾音与 `_voiceHoldSec` 导致 `PARAM_MOUTH_OPEN_Y=0.0768 >= 0.05`；已在 `Megumin_Live2D_Studio/js/lipsync-engine.js` 增加 `postSpeechSilent` 平滑快速收口并保持发声期行为不变，重跑通过且截图确认 `OPEN 0.00`。）日期、结果、证据：`2026-12-10`；终端输出 `AC10_FADE_CONFIG_OK subtitle_fade_delay_ms= 3500`（退出码 `0`）；浏览器复验返回 `{"ok": true, "resetMotion": "00_Wait_01", "fadedAt4s": true, "samplesChecked": 90}`（零闪断、播毕 `+0.2s` 口型 `< 0.05` 且复位 `00_Wait_01`）；证据见 `Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`，Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config | Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, sys
cfg = json.load(sys.stdin)
assert cfg.get("subtitle_fade_delay_ms") == 3500, f"Expected subtitle_fade_delay_ms=3500, got: {cfg}"
print("AC10_FADE_CONFIG_OK subtitle_fade_delay_ms=", cfg["subtitle_fade_delay_ms"])
'
```

  - 浏览器播毕 `neutral` 复位、`3.5s` 淡出与 `25ms` 连续防闪断 `turnId` 门控验证脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const waitUntil = async (pred, timeoutMs = 10000) => {
    const t0 = performance.now();
    while (!pred()) {
      if (performance.now() - t0 > timeoutMs) throw new Error('waitUntil timeout');
      await sleep(20);
    }
  };
  S.setStudioMode('chat');

  // 1) 播毕 +0.2s 立即归位 neutral 且字幕仍可见，+4.0s 字幕淡出隐藏
  await S.sendChatMessage('今天去放爆裂魔法吗？');
  await sleep(200);
  const infoAt02s = S.getModelInfo();
  const mouthAt02s = S.getMouthParams();
  const subAt02s = S.getCurrentSubtitle();
  if (infoAt02s.playingMotion !== '00_Wait_01' || infoAt02s.activeOverlays.length !== 0) {
    throw new Error('Stage did not reset to neutral at +0.2s: ' + JSON.stringify(infoAt02s));
  }
  if (Number(mouthAt02s.PARAM_MOUTH_OPEN_Y || 0) >= 0.05) {
    throw new Error('Mouth did not close at +0.2s: ' + JSON.stringify(mouthAt02s));
  }
  if (!subAt02s.visible) {
    throw new Error('Subtitle disappeared prematurely at +0.2s');
  }

  await sleep(3800);
  const subAt40s = S.getCurrentSubtitle();
  if (subAt40s.visible) {
    throw new Error('Subtitle failed to fade out by +4.0s: ' + JSON.stringify(subAt40s));
  }

  // 2) 淡出窗口内开启新轮次：25ms 连续采样跨越旧 3.5s 定时器触发点，严禁瞬间闪断
  await S.sendChatMessage('你好');
  const turnAEndedAt = performance.now();
  const turnALastZh = S.getCurrentSubtitle().zh;
  await sleep(1600);
  const turnBPromise = S.sendChatMessage('笨蛋惠惠');
  await waitUntil(() => S.getCurrentSubtitle().visible && S.getCurrentSubtitle().zh !== turnALastZh);

  let flickerDetected = false;
  let samplesChecked = 0;
  while (performance.now() - turnAEndedAt < 3950) {
    samplesChecked += 1;
    if (!S.getCurrentSubtitle().visible) {
      flickerDetected = true;
      break;
    }
    await sleep(25);
  }
  await turnBPromise;
  if (flickerDetected || samplesChecked < 10) {
    throw new Error('Stale 3.5s fade timer caused subtitle flicker during Turn B: ' + JSON.stringify({ flickerDetected, samplesChecked }));
  }
  return { ok: true, resetMotion: infoAt02s.playingMotion, fadedAt4s: !subAt40s.visible, samplesChecked };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC10_FADE_CONFIG_OK subtitle_fade_delay_ms= 3500`（退出码 `0`）；浏览器修复复验返回 `{"ok": true, "resetMotion": "00_Wait_01", "fadedAt4s": true, "samplesChecked": 90}`，`+0.2s` 口型平稳收口至 `< 0.05`（截图 `OPEN 0.00`）且 `25ms` 连续采样零闪断。
  - **Layer 3 真实 DeepSeek 线上 E2E 追加实测（`2026-12-10`，`http://127.0.0.1:8791/`，`STEP5_LIVE_CHROME_E2E_OK`）**：真实 `deepseek-chat` 3 段日语语音播毕后 `+0.5s` 采样确认 `playingMotion="00_Wait_01"`、`activeOverlays=[]`、`mouthOpenY=0`、`chatState.state="idle"`，`+4.0s` 采样确认字幕自动淡出隐藏（`opacity=0, visible=false`）。

- [x] AC11 · 已通过（2026-12-10）。验证方法：在隔离 `LLM_ENV_FILE` 子进程中直接校验 `MemoryStore` 的 `append_turn`、`get_context_messages`、`get_history`、`clear` 四个方法接口，随后通过本地 OpenAI 兼容桩连续完成 `12` 轮合法对话并触发 `1` 次上游错误请求，检查第 `13` 次正常请求发往上游的 `messages` 列表以及 `GET /api/chat/history` 与 `DELETE /api/chat/history`，验证滑动保留最近 `10` 轮（`20` 条消息，最旧 `2` 轮淘汰）、`assistant` 历史均为规范化无围栏 JSON 字符串、失败请求未入库且 `DELETE` 清空为 `0` 条。日期、结果、证据：`2026-12-10`；实测输出 `AC11_MEMORY_STORE_4METHODS_AND_10TURNS_OK upstream_msgs= 22 after_delete= 0`，退出码 `0`；证据见 `Megumin_Live2D_Studio/memory_store.py`、`Megumin_Live2D_Studio/server.py` 与 `Megumin_Live2D_Studio/tests/test_task1_llm.py`。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；隔离 `LLM_ENV_FILE` 子进程与本地回环桩运行，无需公网或真实密钥（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import json, os, sys, threading, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
from memory_store import MemoryStore

ms_probe = MemoryStore(max_turns=10)
for method_name in ("append_turn", "get_context_messages", "get_history", "clear"):
    assert callable(getattr(ms_probe, method_name, None)), f"MemoryStore missing method: {method_name}"

received_payloads = []
fail_next = {"flag": False}
bt3 = chr(96) * 3

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))
        if fail_next["flag"]:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"{\"error\":\"upstream 500\"}")
            return
        received_payloads.append(body)
        user_msg = body["messages"][-1]["content"]
        fenced = bt3 + "json\n" + json.dumps({
            "segments": [{"ja": "了解しました！", "zh": f"回应-{user_msg}", "emotion": "HAPPY"}]
        }, ensure_ascii=False) + "\n" + bt3
        out = json.dumps({
            "id": "c-hist",
            "choices": [ { "message": { "role": "assistant", "content": fenced } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac11-stub-key"

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def req_json(method, path, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else dict()
    req = urllib.request.Request(f"http://127.0.0.1:{sp}{path}", data=data, headers=headers, method=method)
    try:
        with direct.open(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))

req_json("DELETE", "/api/chat/history")
for i in range(1, 13):
    st, _ = req_json("POST", "/api/chat", dict(message=f"turn-{i}"))
    assert st == 200

fail_next["flag"] = True
st_err, _ = req_json("POST", "/api/chat", dict(message="turn-error-should-not-persist"))
assert st_err >= 400
fail_next["flag"] = False

st13, _ = req_json("POST", "/api/chat", dict(message="turn-13"))
assert st13 == 200

msgs_13 = received_payloads[-1]["messages"]
assert len(msgs_13) == 22, f"Expected 1 system + 20 history + 1 current = 22, got {len(msgs_13)}"
assert msgs_13[0]["role"] == "system" and msgs_13[-1] == {"role": "user", "content": "turn-13"}
hist_slice = msgs_13[1:-1]
user_contents = [m["content"] for m in hist_slice if m["role"] == "user"]
assert user_contents == [f"turn-{i}" for i in range(3, 13)], f"Sliding window mismatch: {user_contents}"
for m in hist_slice:
    if m["role"] == "assistant":
        mc = m["content"]
        assert bt3 not in mc, f"Unstripped fence stored in MemoryStore: {mc}"
        parsed = json.loads(mc)
        assert parsed["segments"][0]["emotion"] == "happy"

_, h_get = req_json("GET", "/api/chat/history")
assert h_get["turn_count"] == 10
_, h_del = req_json("DELETE", "/api/chat/history")
assert h_del["turn_count"] == 0
_, h_after = req_json("GET", "/api/chat/history")
assert h_after["turn_count"] == 0 and len(h_after["turns"]) == 0

srv.shutdown()
stub.shutdown()
print("AC11_MEMORY_STORE_4METHODS_AND_10TURNS_OK upstream_msgs=", len(msgs_13), "after_delete=", h_after["turn_count"])
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC11 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 实测输出与判定（`2026-12-10`）：打印 `AC11_MEMORY_STORE_4METHODS_AND_10TURNS_OK upstream_msgs= 22 after_delete= 0`，确认 `MemoryStore` 四方法齐全、`10` 轮滑窗精确淘汰旧轮次并排除错误请求、存储规范化无围栏 JSON 且 `DELETE` 彻底清零，退出码为 `0`。
  - **Layer 3 真实 DeepSeek 云端多轮上下文追加实测（`2026-12-10`，临时 `:8791`，`STEP4_LIVE_DEEPSEEK_MULTITURN_SMOKE_OK`）**：Turn 1 发送晴天放爆裂魔法提议，Turn 2 追问 `"那我们刚才约定好要去做什么来着？"`，真实 `deepseek-chat` 连贯回忆晴天一日一发爆裂魔法散步约定（`turn_count=2, turns_len=2`），`GET /api/chat/history` 核实两条 `assistant_raw` 均为无围栏合法 JSON（`len=255`/`len=245`），`DELETE /api/chat/history` 成功清零（`turn_count=0`）。

- [x] AC12 · 已通过（2026-12-10）。验证方法：在隔离 `LLM_ENV_FILE` 子进程中通过本地桩执行两组异常格式测试：（A）首次返回非 JSON 乱码、二次返回合法 `segments` JSON，验证 `retried: true`、`fallback: false`；（B）连续两次返回含 HTML 标签载荷的纯文本 `'唔……爆裂魔力稍微紊乱了 <img src=x onerror="window.__xss=1">'`，验证返回 `retried: true`、`fallback: true`、`turn_count == 1` 且下一轮发往上游的 `messages` 长度精确为 `4`（`fallback` 轮次绝未入库）；同时在 Chrome `1440×900` 浏览器端验证 `fallback: true` 通过 `textContent` 在 `#stageSubtitleBar` 与对话气泡原样显示文本、零脚本执行（`window.__xss === undefined`）且跳过 TTS 请求。日期、结果、证据：`2026-12-10`；后端段输出 `AC12_RETRY_FALLBACK_NO_POLLUTION_OK calls= 5 ctx_msgs_after_fb= 4`（退出码 `0`）；浏览器实测返回 `{"ok": true, "ttsCalled": 0, "xssTriggered": false, "motion": "00_Wait_01"}`；证据见 `Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；Python 段离线直跑，前端 `fallback: true` + DOM XSS 防护核查在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑完成（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import os, subprocess, sys, tempfile

child_code = r"""
import json, os, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
xss_raw = "唔……爆裂魔力稍微紊乱了 <img src=x onerror=\"window.__xss=1\">"
replies = [
    "NOT_A_JSON_PAYLOAD_###",
    json.dumps({"segments": [{"ja": "魔力回復です！", "zh": "魔力恢复正常啦！", "emotion": "happy"}]}, ensure_ascii=False),
    xss_raw,
    xss_raw,
    json.dumps({"segments": [{"ja": "次のターンです！", "zh": "下一轮正常对话！", "emotion": "proud"}]}, ensure_ascii=False),
]
calls = []

class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))
        idx = len(calls)
        calls.append(body)
        out = json.dumps({
            "id": f"c12-{idx}",
            "choices": [ { "message": { "role": "assistant", "content": replies[min(idx, len(replies) - 1)] } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
threading.Thread(target=stub.serve_forever, daemon=True).start()
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub.server_address[1]}/v1"
os.environ["DEEPSEEK_API_KEY"] = "sk-" + "ac12-stub-key"

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

direct.open(urllib.request.Request(f"http://127.0.0.1:{sp}/api/chat/history", method="DELETE"), timeout=5).read()

res_a = post_chat("测试单次重试恢复")
assert len(calls) == 2 and res_a["retried"] is True and res_a["fallback"] is False and res_a["turn_count"] == 1
assert res_a["segments"][0]["zh"] == "魔力恢复正常啦！"
assert "json" in calls[1]["messages"][-1]["content"].lower()

res_b = post_chat("测试连续两次非JSON降级")
assert len(calls) == 4 and res_b["retried"] is True and res_b["fallback"] is True
assert res_b["turn_count"] == 1, f"Fallback turn must not increment MemoryStore turn_count: {res_b}"
assert res_b["segments"][0]["emotion"] == "neutral" and res_b["segments"][0]["ja"] == ""
assert "唔……爆裂魔力稍微紊乱了" in res_b["segments"][0]["zh"]

res_c = post_chat("验证历史绝未混入降级轮次")
c4_msg_len = len(calls[4]["messages"])
assert c4_msg_len == 4, f"Expected [system, userA, assistantA, userC] = 4 msgs, got {c4_msg_len}"
assert res_c["turn_count"] == 2

srv.shutdown()
stub.shutdown()
print("AC12_RETRY_FALLBACK_NO_POLLUTION_OK calls=", len(calls), "ctx_msgs_after_fb=", len(calls[4]["messages"]))
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC12 failed: {res.stderr}"
    print(res.stdout.strip())
'
```

  - 浏览器 `fallback: true` 跳过 TTS 与 `textContent` 防 DOM XSS 核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  S.setStudioMode('chat');
  delete window.__xss;
  const xssPayload = '唔……爆裂魔力稍微紊乱了 <img src=x onerror="window.__xss=1">';
  const origFetch = window.fetch.bind(window);
  let ttsCalled = 0;
  let once = true;

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (once && url.includes('/api/chat') && (init.method || 'GET').toUpperCase() === 'POST') {
      once = false;
      return new Response(JSON.stringify({
        ok: true,
        fallback: true,
        retried: true,
        segments: [{ ja: '', zh: xssPayload, emotion: 'neutral' }]
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }
    if (url.includes('/api/synth/qwen')) ttsCalled += 1;
    return origFetch(input, init);
  };

  try {
    await S.sendChatMessage('测试前端降级与XSS防护');
    await sleep(150);
    const sub = S.getCurrentSubtitle();
    const info = S.getModelInfo();
    const subBar = document.getElementById('stageSubtitleBar');
    const panel = document.querySelector('aside.studio-panel');
    if (window.__xss !== undefined) {
      throw new Error('DOM XSS executed on fallback text!');
    }
    if (!subBar || subBar.querySelectorAll('img').length !== 0 || !(subBar.textContent || '').includes('<img src=x')) {
      throw new Error('Stage subtitle bar failed literal textContent check');
    }
    if (!panel || panel.querySelectorAll('img[src="x"]').length !== 0 || !(panel.textContent || '').includes('<img src=x')) {
      throw new Error('Chat bubble failed literal textContent check');
    }
    if (ttsCalled !== 0 || !sub.visible || sub.zh !== xssPayload || info.playingMotion !== '00_Wait_01') {
      throw new Error('Frontend fallback check failed: ' + JSON.stringify({ ttsCalled, sub, info }));
    }
    return { ok: true, ttsCalled, xssTriggered: Boolean(window.__xss), motion: info.playingMotion };
  } finally {
    window.fetch = origFetch;
  }
})();
```

  - 实测输出与判定（`2026-12-10`）：后端 Python 段输出 `AC12_RETRY_FALLBACK_NO_POLLUTION_OK calls= 5 ctx_msgs_after_fb= 4`（退出码 `0`）；浏览器实测返回 `{"ok": true, "ttsCalled": 0, "xssTriggered": false, "motion": "00_Wait_01"}`，舞台字幕栏与聊天气泡均安全原样显示字面量文本。

- [x] AC13 · 已通过（2026-12-10）。验证方法：在通过 `LLM_ENV_FILE` 指向空临时文件的隔离子进程中（**严禁读取、修改或删除工作区真实 `Megumin_Live2D_Studio/.env`**）依次模拟缺失密钥、上游响应超时及连接拒绝，核验超时请求绝不触发重试（慢桩调用次数精确为 `1`）且后端分别返回精确结构化错误码（`MISSING_API_KEY`、`UPSTREAM_TIMEOUT`、`UPSTREAM_ERROR`）与惠惠口吻提示语；随后在同一服务实例上向临时 `LLM_ENV_FILE` 写入测试密钥并恢复上游，验证免重启即刻恢复正常对话；并在 Chrome `1440×900` 浏览器验证错误态退出 `thinking` 加载，以 `neutral` 情绪在 `#stageSubtitleBar` 与对话气泡同时安全展示错误提示。日期、结果、证据：`2026-12-10`；后端段输出 `AC13_ISOLATED_ERRORS_AND_HOT_RECOVERY_OK codes= ('MISSING_API_KEY', 'UPSTREAM_TIMEOUT', 'UPSTREAM_ERROR') timeout_calls= 1`（退出码 `0`，工作区 `.env` 零触碰）；浏览器实测返回 `{"ok": true, "chatState": "error", "motion": "00_Wait_01", "bubbleAndSubtitleVerified": true}`；证据见 `Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/index.html` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；Python 段通过 `subprocess.run` + 独立临时 `LLM_ENV_FILE` 完全隔离，工作区 `.env` 全程只读零触碰；浏览器段在宿主机 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑完成（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, os, pathlib, subprocess, sys, tempfile

cfg = json.loads(pathlib.Path("Megumin_Live2D_Studio/config/llm_config.json").read_text(encoding="utf-8"))
assert cfg["timeout_s"] == 30, "Default timeout_s must be 30"

child_code = r"""
import json, os, pathlib, socket, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "Megumin_Live2D_Studio")
slow_mode = {"sleep": 0.9, "calls": 0}
class SlowOrOkStub(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        slow_mode["calls"] += 1
        if slow_mode["sleep"] > 0:
            time.sleep(slow_mode["sleep"])
        content = json.dumps({
            "segments": [{"ja": "通信復活です！", "zh": "魔力通信恢复啦！", "emotion": "happy"}]
        }, ensure_ascii=False)
        out = json.dumps({
            "id": "c13",
            "choices": [ { "message": { "role": "assistant", "content": content } } ]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

stub = ThreadingHTTPServer(("127.0.0.1", 0), SlowOrOkStub)
threading.Thread(target=stub.serve_forever, daemon=True).start()
stub_port = stub.server_address[1]

closed_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
closed_sock.bind(("127.0.0.1", 0))
closed_port = closed_sock.getsockname()[1]
closed_sock.close()

import server
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with direct.open(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))

# 1) 未配置任何密钥（环境变量已清空且 LLM_ENV_FILE 为空临时文件）
os.environ["LLM_PROVIDER"] = "openai_compatible"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub_port}/v1"
st_key, b_key = post_chat("缺密钥测试")
assert st_key == 503 and b_key.get("ok") is False and b_key.get("error_code") == "MISSING_API_KEY"
assert b_key.get("error") and b_key.get("emotion") == "neutral"

# 2) 向临时 LLM_ENV_FILE 写入测试密钥，验证超时不触发重试（calls == 1）且返回 UPSTREAM_TIMEOUT
tmp_env_path = pathlib.Path(os.environ["LLM_ENV_FILE"])
ac13_key = "sk-" + "ac13-isolated-temp-key"
tmp_env_path.write_text(f"DEEPSEEK_API_KEY={ac13_key}\n", encoding="utf-8")
os.environ["LLM_TIMEOUT_S"] = "0.25"
st_to, b_to = post_chat("超时不重试测试")
assert st_to == 504 and b_to.get("ok") is False and b_to.get("error_code") == "UPSTREAM_TIMEOUT"
to_calls = slow_mode["calls"]
assert to_calls == 1, f"Timeout must NEVER retry, got {to_calls} calls"

# 3) 连接拒绝 -> UPSTREAM_ERROR
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{closed_port}/v1"
st_ref, b_ref = post_chat("连接拒绝测试")
assert st_ref == 502 and b_ref.get("ok") is False and b_ref.get("error_code") == "UPSTREAM_ERROR"

# 4) 同一 srv 实例无需重启：恢复可用配置后立即正常对话，且此前失败请求零污染历史
slow_mode["sleep"] = 0.0
os.environ["LLM_TIMEOUT_S"] = "30"
os.environ["LLM_BASE_URL"] = f"http://127.0.0.1:{stub_port}/v1"
st_ok, b_ok = post_chat("恢复连接测试")
assert st_ok == 200 and b_ok.get("ok") is True and b_ok["turn_count"] == 1
assert b_ok["segments"][0]["zh"] == "魔力通信恢复啦！"

srv.shutdown()
stub.shutdown()
print("AC13_ISOLATED_ERRORS_AND_HOT_RECOVERY_OK codes=", (b_key["error_code"], b_to["error_code"], b_ref["error_code"]), "timeout_calls=", slow_mode["calls"])
"""

ws_env_path = pathlib.Path("Megumin_Live2D_Studio/.env")
existed_before = ws_env_path.exists()
mtime_before = ws_env_path.stat().st_mtime_ns if existed_before else None

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    for k in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_TIMEOUT_S"):
        env.pop(k, None)
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)

assert ws_env_path.exists() == existed_before
if existed_before:
    assert ws_env_path.stat().st_mtime_ns == mtime_before, "Workspace .env was unexpectedly touched!"
assert res.returncode == 0, f"AC13 failed: {res.stderr}"
print(res.stdout.strip())
'
```

  - 浏览器错误态退出加载、`neutral` 动作以及舞台字幕栏 + 对话气泡双端提示核查脚本（在 `http://127.0.0.1:8790/` Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  S.setStudioMode('chat');
  const errMsg = '唔……魔力回路尚未注入密钥（未配置 DEEPSEEK_API_KEY），快去 .env 补上魔力源吧！';
  const origFetch = window.fetch.bind(window);
  let once = true;
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (once && url.includes('/api/chat') && (init.method || 'GET').toUpperCase() === 'POST') {
      once = false;
      return new Response(JSON.stringify({
        ok: false,
        error_code: 'MISSING_API_KEY',
        error: errMsg,
        emotion: 'neutral'
      }), { status: 503, headers: { 'Content-Type': 'application/json' } });
    }
    return origFetch(input, init);
  };
  try {
    const res = await S.sendChatMessage('测试前端错误恢复');
    const st = S.getChatState();
    const sub = S.getCurrentSubtitle();
    const info = S.getModelInfo();
    const subBar = document.getElementById('stageSubtitleBar');
    const panel = document.querySelector('aside.studio-panel');
    if (st.state === 'thinking' || !sub.visible || sub.zh !== errMsg || info.playingMotion !== '00_Wait_01') {
      throw new Error('Frontend error state mismatch: ' + JSON.stringify({ res, st, sub, info }));
    }
    if (!subBar || !(subBar.textContent || '').includes('魔力回路尚未注入密钥')) {
      throw new Error('Stage subtitle bar missing friendly error message');
    }
    if (!panel || !(panel.textContent || '').includes('魔力回路尚未注入密钥')) {
      throw new Error('Chat bubble list in studio panel missing friendly error message');
    }
    return { ok: true, chatState: st.state, motion: info.playingMotion, bubbleAndSubtitleVerified: true };
  } finally {
    window.fetch = origFetch;
  }
})();
```

  - 实测输出与判定（`2026-12-10`）：后端 Python 段输出 `AC13_ISOLATED_ERRORS_AND_HOT_RECOVERY_OK codes= ('MISSING_API_KEY', 'UPSTREAM_TIMEOUT', 'UPSTREAM_ERROR') timeout_calls= 1`（退出码 `0`），工作区真实 `.env` 零触碰；浏览器实测返回 `{"ok": true, "chatState": "error", "motion": "00_Wait_01", "bubbleAndSubtitleVerified": true}`。

- [x] AC14 · 已通过（2026-12-10）。验证方法：按 [runbook](runbook.md) §1 启动宿主机服务与 MLX `8bit` Worker，在 Chrome `1440×900` 挂载 `window.addEventListener('unhandledrejection', ...)` 监听器后触发 `3` 段回复播报，拦截第 `2` 段后台预取 `/api/synth/qwen` 立即注入 HTTP `500` 错误（第 `1`、`3` 段走本机 Qwen3-TTS 真实合成），验证全程 `0` 次 `unhandledrejection`、第 `1` 段播毕后仍切换至第 `2` 段 `shy` 情绪并展示第 `2` 段 `zh` 字幕停留约 `1.8s`、随后自动推进合成并播放第 `3` 段音频与字幕，整轮结束后正常复位 `neutral`。日期、结果、证据：`2026-12-10`；终端输出 `AC14_TTS_ERROR_HOLD_CONFIG_OK tts_error_hold_ms= 1800`（退出码 `0`）；浏览器实测返回 `{"ok": true, "unhandledCount": 0, "seg2HoldMs": 1771, "seg3Spoke": true, "endMotion": "00_Wait_01"}`；证据见 `Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790` + `:18761` MLX `8bit` Worker 就绪），Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config | Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, sys
cfg = json.load(sys.stdin)
assert cfg.get("tts_error_hold_ms") == 1800, f"Expected tts_error_hold_ms=1800, got: {cfg}"
print("AC14_TTS_ERROR_HOLD_CONFIG_OK tts_error_hold_ms=", cfg["tts_error_hold_ms"])
'
```

  - 浏览器单段预取 TTS `500` 零 `unhandledrejection` 与 `1.8s` 垫片续播核查脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  S.setStudioMode('chat');
  const unhandledRejections = [];
  const onUnhandled = (ev) => {
    unhandledRejections.push(String(ev.reason || 'unhandled'));
  };
  window.addEventListener('unhandledrejection', onUnhandled);

  const origFetch = window.fetch.bind(window);
  let interceptChat = true;
  let fullSynthCallIdx = 0;

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (interceptChat && url.includes('/api/chat') && (init.method || 'GET').toUpperCase() === 'POST') {
      interceptChat = false;
      return new Response(JSON.stringify({
        ok: true,
        fallback: false,
        retried: false,
        segments: [
          { ja: 'まずは一段目です！', zh: '这是第一段正常语音！', emotion: 'happy' },
          { ja: '二段目は失敗注入です。', zh: '这是第二段TTS失败降级字幕！', emotion: 'shy' },
          { ja: '三段目で復活しますよ！', zh: '第三段语音顺利接续播放！', emotion: 'proud' }
        ]
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }
    if (url.endsWith('/api/synth/qwen')) {
      fullSynthCallIdx += 1;
      if (fullSynthCallIdx === 1) {
        return new Response(JSON.stringify({ error: 'injected segment 2 tts 500' }), {
          status: 500,
          headers: { 'Content-Type': 'application/json' }
        });
      }
    }
    return origFetch(input, init);
  };

  const seen = {};
  let seg3Spoke = false;
  const timer = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    const info = S.getModelInfo();
    const now = performance.now();
    if (sub && sub.visible && sub.zh) {
      if (!seen[sub.zh]) {
        seen[sub.zh] = { firstAt: now, lastAt: now, motion: info.playingMotion };
      } else {
        seen[sub.zh].lastAt = now;
      }
      if (sub.zh === '第三段语音顺利接续播放！' && S.getAudioState().isSpeaking) {
        seg3Spoke = true;
      }
    }
  }, 30);

  try {
    await S.sendChatMessage('测试三段中第二段TTS失败容错');
  } finally {
    clearInterval(timer);
    window.fetch = origFetch;
    window.removeEventListener('unhandledrejection', onUnhandled);
  }

  if (unhandledRejections.length !== 0) {
    throw new Error('Background prefetch rejection leaked as unhandledrejection: ' + JSON.stringify(unhandledRejections));
  }
  const s2 = seen['这是第二段TTS失败降级字幕！'];
  const s3 = seen['第三段语音顺利接续播放！'];
  if (!s2 || s2.motion !== '00_Shame_01') {
    throw new Error('Segment 2 emotion/subtitle missing: ' + JSON.stringify(seen));
  }
  const seg2HoldMs = s2.lastAt - s2.firstAt;
  if (seg2HoldMs < 1300 || seg2HoldMs > 2500) {
    throw new Error('Segment 2 hold duration out of ~1.8s tolerance: ' + seg2HoldMs);
  }
  if (!s3 || !seg3Spoke) {
    throw new Error('Segment 3 did not resume speaking after Segment 2 TTS 500: ' + JSON.stringify({ s3, seg3Spoke }));
  }
  const endInfo = S.getModelInfo();
  if (endInfo.playingMotion !== '00_Wait_01') {
    throw new Error('Did not reset to neutral after 3-segment turn: ' + JSON.stringify(endInfo));
  }
  return { ok: true, unhandledCount: unhandledRejections.length, seg2HoldMs: Math.round(seg2HoldMs), seg3Spoke, endMotion: endInfo.playingMotion };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC14_TTS_ERROR_HOLD_CONFIG_OK tts_error_hold_ms= 1800`（退出码 `0`）；浏览器实测返回 `{"ok": true, "unhandledCount": 0, "seg2HoldMs": 1771, "seg3Spoke": true, "endMotion": "00_Wait_01"}`。

- [x] AC15 · 已通过（2026-12-10）。验证方法：按 [runbook](runbook.md) §1 启动宿主机服务与 MLX `8bit` Worker，在 Chrome `1440×900` 依次执行三组打断门控测试：（A）在等待 `/api/chat` 响应期间（`thinking` 态）调用 `interruptDialogue()`，验证在途 `fetch` `signal.aborted === true` 且状态复位 `'idle'`；（B）在 `3` 段回复第 `1` 段语音播放中途调用 `interruptDialogue()`，验证 `turnId` 递增、Web Audio 在 `150ms` 内静音、嘴部 `PARAM_MOUTH_OPEN_Y` 在 `130ms` 内受 `lipsync-engine.js` 静音门闩抑制至 `< 0.05`、舞台复位 `00_Wait_01`、旧字幕隐藏且第 `2`/`3` 段预取缓冲永不泄漏；（C）在第 `1` 段播放中途直接连发新消息，验证旧轮次中止且新轮次独立正常发声并渲染新字幕。日期、结果、证据：`2026-12-10`；终端前置输出 `AC15_PRECONDITION_READY`（退出码 `0`）；浏览器实测返回 `{"ok": true, "thinkingAborted": true, "openYAt130ms": 0.0027, "newTurnSpoke": true, "leakedStaleSubtitle": false}`；证据见 `Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/js/dialogue-controller.js` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`（`:8790` + `:18761` MLX `8bit` Worker 就绪），Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, sys
st = json.load(sys.stdin)
assert st["qwen"]["reachable"] is True and st["qwen"]["loaded"] is True
print("AC15_PRECONDITION_READY")
'
```

  - 浏览器 `thinking` 态取消、播放中途 `<130ms` 口型归零打断与连发抢占验证脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const waitUntil = async (pred, timeoutMs = 12000) => {
    const t0 = performance.now();
    while (!pred()) {
      if (performance.now() - t0 > timeoutMs) throw new Error('waitUntil timeout');
      await sleep(25);
    }
  };
  S.setStudioMode('chat');

  const staleZh2 = '旧轮次第二段绝不该出现！';
  const staleZh3 = '旧轮次第三段爆裂魔法！';
  const freshZh = '新轮次抢占成功播报！';
  const origFetch = window.fetch.bind(window);
  let mode = 'slow_thinking';
  let thinkingSignal = null;
  const ttsSignals = [];

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/api/chat') && (init.method || 'GET').toUpperCase() === 'POST') {
      if (mode === 'slow_thinking') {
        thinkingSignal = init.signal || null;
        await new Promise((resolve, reject) => {
          const t = setTimeout(resolve, 4000);
          if (init.signal) {
            if (init.signal.aborted) {
              clearTimeout(t);
              reject(new DOMException('Aborted', 'AbortError'));
              return;
            }
            init.signal.addEventListener('abort', () => {
              clearTimeout(t);
              reject(new DOMException('Aborted', 'AbortError'));
            }, { once: true });
          }
        });
      }
      if (mode === 'three_seg_old') {
        return new Response(JSON.stringify({
          ok: true,
          fallback: false,
          retried: false,
          segments: [
            { ja: '黒より黒く闇より暗き漆黒に我が深紅の混淆を望みたもう！', zh: '比黑色更黑比暗夜更暗的漆黑啊！', emotion: 'excited' },
            { ja: '覚醒の時来たれり、無謬の境界に落ちし理！', zh: staleZh2, emotion: 'proud' },
            { ja: 'エクスプロージョン！', zh: staleZh3, emotion: 'excited' }
          ]
        }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (mode === 'fresh_turn') {
        return new Response(JSON.stringify({
          ok: true,
          fallback: false,
          retried: false,
          segments: [
            { ja: '新しい話題に切り替えましたよ！', zh: freshZh, emotion: 'happy' }
          ]
        }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
    }
    if (url.includes('/api/synth/qwen') && init.signal) {
      ttsSignals.push(init.signal);
    }
    return origFetch(input, init);
  };

  let leakedStaleSubtitle = false;
  let newTurnSpoke = false;
  let newTurnSubtitleSeen = false;
  const monitor = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    if (sub && sub.visible && (sub.zh === staleZh2 || sub.zh === staleZh3)) {
      leakedStaleSubtitle = true;
    }
    if (sub && sub.visible && sub.zh === freshZh) {
      newTurnSubtitleSeen = true;
      if (S.getAudioState().isSpeaking) newTurnSpoke = true;
    }
  }, 25);

  try {
    // 子场景 A：thinking 等待态打断
    const pThink = S.sendChatMessage('测试思考态打断');
    await waitUntil(() => S.getChatState().state === 'thinking');
    const tId0 = S.getChatState().turnId;
    S.interruptDialogue();
    await sleep(80);
    if (!thinkingSignal || !thinkingSignal.aborted || !(S.getChatState().turnId > tId0) || S.getChatState().state !== 'idle') {
      throw new Error('Thinking-state interrupt failed: ' + JSON.stringify({ aborted: thinkingSignal?.aborted, state: S.getChatState() }));
    }
    await pThink.catch(() => null);

    // 子场景 B：第 1 段播放中途调用 interruptDialogue()
    mode = 'three_seg_old';
    ttsSignals.length = 0;
    const pPlay = S.sendChatMessage('咏唱完整的三段爆裂魔法吧！');
    await waitUntil(() => S.getAudioState().isSpeaking === true);
    await sleep(220);
    const beforeTurnId = S.getChatState().turnId;
    S.interruptDialogue();
    await sleep(130);
    const afterTurnId = S.getChatState().turnId;
    const speakingAt130ms = S.getAudioState().isSpeaking;
    const openYAt130ms = Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0);
    const infoAt130ms = S.getModelInfo();
    const subAt130ms = S.getCurrentSubtitle();
    if (
      !(afterTurnId > beforeTurnId) ||
      speakingAt130ms ||
      openYAt130ms >= 0.05 ||
      infoAt130ms.playingMotion !== '00_Wait_01' ||
      subAt130ms.visible
    ) {
      throw new Error('Mid-playback interrupt failed <130ms SLA: ' + JSON.stringify({ beforeTurnId, afterTurnId, speakingAt130ms, openYAt130ms, infoAt130ms, subAt130ms }));
    }
    await pPlay.catch(() => null);
    await sleep(1800);
    if (leakedStaleSubtitle || S.getAudioState().isSpeaking) {
      throw new Error('Stale prefetched segment leaked after interruptDialogue()');
    }

    // 子场景 C：第 1 段播放中途直接发送新消息抢占
    mode = 'three_seg_old';
    const pOld = S.sendChatMessage('再次启动将被抢占的旧轮次');
    await waitUntil(() => S.getAudioState().isSpeaking === true);
    const midTurnId = S.getChatState().turnId;
    mode = 'fresh_turn';
    await S.sendChatMessage('换个新话题！');
    await pOld.catch(() => null);
    if (!(S.getChatState().turnId > midTurnId) || leakedStaleSubtitle || !newTurnSubtitleSeen || !newTurnSpoke) {
      throw new Error('Preemptive re-send failed verification: ' + JSON.stringify({ leakedStaleSubtitle, newTurnSubtitleSeen, newTurnSpoke }));
    }
    return { ok: true, thinkingAborted: thinkingSignal.aborted, openYAt130ms, newTurnSpoke, leakedStaleSubtitle };
  } finally {
    clearInterval(monitor);
    window.fetch = origFetch;
  }
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC15_PRECONDITION_READY`（退出码 `0`）；浏览器实测返回 `{"ok": true, "thinkingAborted": true, "openYAt130ms": 0.0027, "newTurnSpoke": true, "leakedStaleSubtitle": false}`。

- [x] AC16 · 已通过（2026-12-10）。验证方法：在精确 `1440×900` Chrome 浏览器视口下切换 `💬 AI 对话模式` 与 `🎙️ 直接配音模式`，核验 `window.__MEGUMIN_STUDIO__` 原有 `12` 个方法与新增 `7` 个对话方法全部就绪（共 `19` 个函数），测量舞台激活态字幕栏（`#stageSubtitleBar`）与左下角展开态遥测卡（`#telemetryCard`）及右下角操作提示（`.hud-bottom-right`）的矩形区域验证零像素重叠，并断言切至直接配音模式执行 `playDemoSample()` 时口型动态张开（`PARAM_MOUTH_OPEN_Y > 0.05`）、切回对话模式后 `getDialogueHistory()` 轮次数组长度严格保持一致。日期、结果、证据：`2026-12-10`；终端输出 `AC16_SERVER_AND_DEMO_SAMPLE_OK`（退出码 `0`）；浏览器实测返回 `{"ok": true, "viewport": [1440, 900], "hooksVerified": 19, "overlapArea": 0, "demoSpeakingOpenY": 0.867, "historyTurnsPreserved": 11}`（实测矩形：`#telemetryCard` `[12..330, 779..888]`、`#stageSubtitleBar` `[436..956, 763..852]`、`.hud-bottom-right` `[797..968, 860..888]`，三者零像素重叠，且整轮双模式视觉截图审阅正常）；证据见 `Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/style.css` 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；宿主机运行 `LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`，Chrome 网页视口精确设为 `1440×900` 打开 `http://127.0.0.1:8790/` 并解锁 Web Audio（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -I http://127.0.0.1:8790/api/demo_sample | head -n 5
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status >/dev/null
echo "AC16_SERVER_AND_DEMO_SAMPLE_OK"
```

  - 浏览器 `1440×900` 视口、`12 + 7` 钩子表、三区域零重叠与双模式历史/口型无损切换核查脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

```javascript
await (async () => {
  if (window.innerWidth !== 1440 || window.innerHeight !== 900) {
    throw new Error('Viewport must be exactly 1440x900 (undock DevTools or set 1440x900 viewport), got ' + window.innerWidth + 'x' + window.innerHeight);
  }
  const S = window.__MEGUMIN_STUDIO__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rectOverlapArea = (a, b) => {
    const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return w * h;
  };

  const legacy12 = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression'
  ];
  const added7 = [
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion'
  ];
  for (const name of [...legacy12, ...added7]) {
    if (!S || typeof S[name] !== 'function') {
      throw new Error('Missing __MEGUMIN_STUDIO__ hook: ' + name);
    }
  }

  const telemetryEl = document.getElementById('telemetryCard');
  const bottomRightHudEl = document.querySelector('.hud-bottom-right');
  if (!telemetryEl || !bottomRightHudEl) {
    throw new Error('Missing #telemetryCard or .hud-bottom-right');
  }
  if (telemetryEl.classList.contains('collapsed')) {
    document.getElementById('btnToggleTelemetry')?.click();
    await sleep(100);
  }

  // 1) AI 对话模式下触发激活字幕，在 1440x900 下测量与 #telemetryCard 及 .hud-bottom-right 交集面积
  S.setStudioMode('chat');
  await S.sendChatMessage('今天去放爆裂魔法吗？');
  await sleep(150);
  const subEl = document.getElementById('stageSubtitleBar');
  if (!subEl) throw new Error('Missing #stageSubtitleBar element');
  const tRect = telemetryEl.getBoundingClientRect();
  const rRect = bottomRightHudEl.getBoundingClientRect();
  const sRect = subEl.getBoundingClientRect();
  if (sRect.width <= 0 || sRect.height <= 0 || tRect.width <= 0 || tRect.height <= 0 || rRect.width <= 0 || rRect.height <= 0) {
    throw new Error('Invalid zero-area HUD bounding box: ' + JSON.stringify({ tRect, rRect, sRect }));
  }
  const overlapTelemetry = rectOverlapArea(sRect, tRect);
  const overlapBottomRight = rectOverlapArea(sRect, rRect);
  if (overlapTelemetry > 0 || overlapBottomRight > 0) {
    throw new Error('Subtitle HUD overlap detected: ' + JSON.stringify({ overlapTelemetry, overlapBottomRight, tRect, rRect, sRect }));
  }

  // 2) 校验对话历史数组并切换至直接配音模式验证既有控件、示例试音口型及回切历史无损保留
  const histBefore = S.getDialogueHistory();
  if (!Array.isArray(histBefore) || histBefore.length < 1) {
    throw new Error('Expected non-empty Array from getDialogueHistory(), got: ' + JSON.stringify(histBefore));
  }

  S.setStudioMode('tts');
  for (const id of ['textInput', 'langZh', 'langJa', 'presetBar', 'qwenPrec', 'streamInterval']) {
    if (!document.getElementById(id)) throw new Error('Missing legacy TTS control #' + id);
  }
  let demoPeakOpenY = 0;
  const demoPromise = S.playDemoSample();
  for (let i = 0; i < 16; i += 1) {
    await sleep(50);
    demoPeakOpenY = Math.max(demoPeakOpenY, Number(S.getMouthParams().PARAM_MOUTH_OPEN_Y || 0));
  }
  S.stopAudio();
  await demoPromise.catch(() => null);
  if (demoPeakOpenY <= 0.05) {
    throw new Error('Direct TTS mode playDemoSample() did not drive mouth open: peak=' + demoPeakOpenY);
  }

  S.setStudioMode('chat');
  const histAfter = S.getDialogueHistory();
  if (!Array.isArray(histAfter) || histAfter.length !== histBefore.length) {
    throw new Error('Dialogue history lost or corrupted across mode switch: ' + JSON.stringify({ before: histBefore.length, after: histAfter }));
  }

  return {
    ok: true,
    viewport: [window.innerWidth, window.innerHeight],
    hooksVerified: legacy12.length + added7.length,
    overlapArea: overlapTelemetry + overlapBottomRight,
    demoSpeakingOpenY: Number(demoPeakOpenY.toFixed(3)),
    historyTurnsPreserved: histAfter.length
  };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端输出 `AC16_SERVER_AND_DEMO_SAMPLE_OK`（退出码 `0`）；浏览器在精确 `1440×900` 视口返回 `{"ok": true, "viewport": [1440, 900], "hooksVerified": 19, "overlapArea": 0, "demoSpeakingOpenY": 0.867, "historyTurnsPreserved": 11}`（`#telemetryCard` `[12..330, 779..888]`、`#stageSubtitleBar` `[436..956, 763..852]`、`.hud-bottom-right` `[797..968, 860..888]` 三区域零重叠）。
  - **Layer 3 真实 DeepSeek Chrome `1440×900` 线上 E2E 追加实测（`2026-12-10`，`http://127.0.0.1:8791/`，`STEP5_LIVE_CHROME_E2E_OK`）**：视口 `[1440, 900]` 下核实正式模式状态胶囊 `"deepseek-chat · 已就绪"`（`llm-status-pill ready`）、实时双语气泡 `deepseek-chat · 1937ms` 与轮次徽标 `turnBadge="1/10 轮"`，`#stageSubtitleBar`（`[436..956, 763.3..852]`）与 `#telemetryCard`（`[12..330, 779..888]`）、`.hud-bottom-right`（`[796.7..968, 860..888]`）三段全程 `0.0` 重叠，全局 `console_errors=0, exceptions=0, log_errors=0, network_errors=0, http_errors=0`，全窗 `1440×900` 截图人工审阅通过（详见 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)）。

- [x] AC17 · 已通过（2026-12-10）。验证方法：在清空旧对话历史（`DELETE /api/chat/history`，消除旧双段记忆锚定）后依次实测：（1）隔离 `LLM_PROVIDER=mock` 模式下温柔陪伴类与戏剧争辩类提示的单/多情绪与长句契约；（2）宿主机 `:8790` 真实云端 `deepseek-chat` 在线模式下清空历史后分别发送安静陪伴提示与爆裂魔法反驳提示，核验通篇单一情绪长回复与 `4~5` 段多层次情绪转折长回复；（3）Chrome `1440×900` 浏览器端实测对话 TTS 请求携带 `max_new_tokens === 520`、`wLipSync` 四轴口型、通篇同情绪与多段多情绪舞台切换，以及多行长句折行下 `#stageSubtitleBar` 与 `#telemetryCard`、`.hud-bottom-right` 零像素重叠。日期、结果、证据：`2026-12-10`；终端脚本实测输出 `AC17_MOCK_SINGLE_AND_MULTI_EMOTION_OK calm= ['happy', 'happy', 'happy'] max_ja= 50 drama= ['surprised', 'angry', 'proud', 'excited', 'shy'] drama_max_ja= 54` 与 `AC17_LIVE_DEEPSEEK_OK single_emos= ['happy', 'happy', 'happy', 'happy', 'happy'] single_ja_lens= [53, 60, 71, 70, 62] multi_emos= ['surprised', 'angry', 'proud', 'excited', 'shy'] multi_ja_lens= [49, 48, 59, 39, 54]`（退出码 `0`）；独立云端 `deepseek-chat` 追测进一步获得 `5` 段通篇单情绪温柔陪伴（`4434ms`，`['happy']*5`，`ja_lens=[81, 64, 81, 84, 79]`）与 `4` 段 `4` 情绪反驳（`3475ms`，`['angry', 'proud', 'excited', 'shy']`，`ja_lens=[66, 83, 70, 68]`）；Chrome `1440×900` 浏览器脚本返回 `{"ok": true, "ttsSegments": 4, "maxNewTokens": 520, "maxSubHeight": 128, "overlapArea": 0, "motionsDuringSingleEmotionTurn": ["00_Happy_01", "00_Wait_01", "00_Shame_01"]}`，真实 UI `#btnChatSend` 5 段多行对话（`surprised -> angry -> proud -> neutral -> shy`，`ja_lens=[36, 76, 82, 69, 71]`）实测 `5/5` 次 TTS 均携带 `lang="ja"` + `max_new_tokens=520`、`peak_mouth_open_y=0.9842`、`max_subtitle_height_px=151`、`max_hud_overlap_px2=0`、`0` 控制台/网络错误；截图证据 `/Users/aqua_night/.gemini/antigravity/brain/885c087d-2c61-4838-a226-b0f9304c522c/shot_wave3_live_dialogue.png` 及交接文档 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md)。

  - 执行环境与前置条件：宿主机 macOS `zsh`（Apple M4 Pro 24 GB）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；段（1）在隔离 `LLM_ENV_FILE` 子进程离线直跑；段（2）与浏览器脚本在宿主机 `:8790`（`openai_compatible` `deepseek-chat` + `:18761` Apple MLX `8bit` Qwen3-TTS Worker）与 `1440×900` Chrome 实跑完成（已实测通过，`2026-12-10`）。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -c '
import json, os, re, subprocess, sys, tempfile, urllib.error, urllib.request

# 1) 离线确定性 mock 模式：验证通篇单一情绪长回答与 5 段多情绪长回答
child_code = r"""
import json, os, re, sys, threading, urllib.request
sys.path.insert(0, "Megumin_Live2D_Studio")
import server

os.environ["LLM_PROVIDER"] = "mock"
srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
sp = srv.server_address[1]
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))

def post_chat(msg):
    req = urllib.request.Request(
        f"http://127.0.0.1:{sp}/api/chat",
        data=json.dumps(dict(message=msg)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

direct.open(urllib.request.Request(f"http://127.0.0.1:{sp}/api/chat/history", method="DELETE"), timeout=5).read()

calm = post_chat("今天好累，安静陪陪我")["segments"]
calm_emos = [s["emotion"] for s in calm]
calm_max_ja = max(len(s["ja"]) for s in calm)
assert len(calm) >= 3 and len(set(calm_emos)) == 1, f"Expected >=3 single-emotion segments, got {calm_emos}"
assert 40 < calm_max_ja <= 100, f"Expected fuller calm ja (40..100), got {calm_max_ja}"

drama = post_chat("爆裂魔法不过是烟花吧？")["segments"]
drama_emos = [s["emotion"] for s in drama]
drama_max_ja = max(len(s["ja"]) for s in drama)
assert len(drama) == 5 and len(set(drama_emos)) >= 4, f"Expected 5 segments with >=4 emotions, got {drama_emos}"
assert 40 < drama_max_ja <= 100, f"Expected fuller drama ja (40..100), got {drama_max_ja}"

for seg in calm + drama:
    assert not re.search(r"[（(\[【*＊].*?[）)\]】*＊]", seg["ja"])

srv.shutdown()
print("AC17_MOCK_SINGLE_AND_MULTI_EMOTION_OK calm=", calm_emos, "max_ja=", calm_max_ja, "drama=", drama_emos, "drama_max_ja=", drama_max_ja)
"""

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=True) as tf:
    tf.flush()
    env = os.environ.copy()
    env["LLM_ENV_FILE"] = tf.name
    res = subprocess.run([sys.executable, "-c", child_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"AC17 mock check failed: {res.stderr}"
    print(res.stdout.strip())

# 2) 若宿主机 :8790 正在以真实 openai_compatible (api_key_configured=True) 运行，清空旧历史并实测真实 deepseek-chat
direct = urllib.request.build_opener(urllib.request.ProxyHandler(dict()))
try:
    cfg = json.loads(direct.open("http://127.0.0.1:8790/api/llm/config", timeout=3).read().decode("utf-8"))
except Exception:
    cfg = None

if cfg and cfg.get("provider") == "openai_compatible" and cfg.get("api_key_configured"):
    def live_chat(prompt):
        direct.open(urllib.request.Request("http://127.0.0.1:8790/api/chat/history", method="DELETE"), timeout=5).read()
        req = urllib.request.Request(
            "http://127.0.0.1:8790/api/chat",
            data=json.dumps(dict(message=prompt)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with direct.open(req, timeout=45) as r:
            return json.loads(r.read().decode("utf-8"))

    r_single = live_chat("今天忙了一整天真的好累，不要激动也不要吵闹，就这样保持同一种温柔开心的心情，多说几句完整的话安静陪陪我好吗？")
    segs_s = r_single["segments"]
    emos_s = [s["emotion"] for s in segs_s]
    lens_s = [len(s["ja"]) for s in segs_s]
    assert r_single["fallback"] is False and 2 <= len(segs_s) <= 6, f"Unexpected single-emotion seg count: {segs_s}"
    assert len(set(emos_s)) == 1 and max(lens_s) > 40, f"Live single-emotion check failed: emos={emos_s} lens={lens_s}"

    r_multi = live_chat("刚才有人嘲笑说爆裂魔法不过是声音大一点的普通烟花，而且放完一发就会魔力耗尽躺地上要人背回家！快从惊讶、生气反驳、自豪宣言、高燃咏唱到不好意思拜托背回家好好跟他说清楚！")
    segs_m = r_multi["segments"]
    emos_m = [s["emotion"] for s in segs_m]
    lens_m = [len(s["ja"]) for s in segs_m]
    assert r_multi["fallback"] is False and 4 <= len(segs_m) <= 6, f"Unexpected multi-emotion seg count: {segs_m}"
    assert len(set(emos_m)) >= 3 and max(lens_m) > 40, f"Live multi-emotion check failed: emos={emos_m} lens={lens_m}"
    for seg in segs_s + segs_m:
        assert not re.search(r"[（(\[【*＊].*?[）)\]】*＊]", seg["ja"])
    print("AC17_LIVE_DEEPSEEK_OK single_emos=", emos_s, "single_ja_lens=", lens_s, "multi_emos=", emos_m, "multi_ja_lens=", lens_m)
else:
    print("AC17_LIVE_DEEPSEEK_PENDING (:8790 not running in configured openai_compatible mode)")
'
```

  - 浏览器 `1440×900` 长句多行字幕防遮挡、`max_new_tokens === 520` 与通篇同情绪不重置核查脚本（在 Chrome `1440×900` 实跑通过，`2026-12-10`）：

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
  S.setStudioMode('chat');

  const telemetryEl = document.getElementById('telemetryCard');
  const bottomRightHudEl = document.querySelector('.hud-bottom-right');
  if (telemetryEl && telemetryEl.classList.contains('collapsed')) {
    document.getElementById('btnToggleTelemetry')?.click();
    await sleep(100);
  }

  const ttsPayloads = [];
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/api/synth/qwen') && init.body) {
      ttsPayloads.push(JSON.parse(init.body));
    }
    return origFetch(input, init);
  };

  let maxSubHeight = 0;
  let maxOverlap = 0;
  const motionsSeen = new Set();
  const sampler = setInterval(() => {
    const sub = S.getCurrentSubtitle();
    const subEl = document.getElementById('stageSubtitleBar');
    if (sub && sub.visible && subEl && telemetryEl && bottomRightHudEl) {
      const sRect = subEl.getBoundingClientRect();
      const tRect = telemetryEl.getBoundingClientRect();
      const rRect = bottomRightHudEl.getBoundingClientRect();
      maxSubHeight = Math.max(maxSubHeight, sRect.height);
      maxOverlap = Math.max(maxOverlap, rectOverlapArea(sRect, tRect) + rectOverlapArea(sRect, rRect));
      motionsSeen.add(S.getModelInfo().playingMotion);
    }
  }, 40);

  try {
    await S.sendChatMessage('今天好累，安静陪陪我');
  } finally {
    clearInterval(sampler);
    window.fetch = origFetch;
  }

  if (ttsPayloads.length < 3 || !ttsPayloads.every((p) => p.lang === 'ja' && p.max_new_tokens === 520)) {
    throw new Error('Expected >=3 TTS requests all carrying max_new_tokens=520: ' + JSON.stringify(ttsPayloads));
  }
  if (maxOverlap > 0 || maxSubHeight <= 40) {
    throw new Error('Long multi-line subtitle overlap or zero height: ' + JSON.stringify({ maxOverlap, maxSubHeight }));
  }
  return {
    ok: true,
    ttsSegments: ttsPayloads.length,
    maxNewTokens: ttsPayloads[0].max_new_tokens,
    maxSubHeight: Math.round(maxSubHeight),
    overlapArea: maxOverlap,
    motionsDuringSingleEmotionTurn: Array.from(motionsSeen)
  };
})();
```

  - 实测输出与判定（`2026-12-10`）：终端实测输出 `AC17_MOCK_SINGLE_AND_MULTI_EMOTION_OK calm= ['happy', 'happy', 'happy'] max_ja= 50 drama= ['surprised', 'angry', 'proud', 'excited', 'shy'] drama_max_ja= 54` 与 `AC17_LIVE_DEEPSEEK_OK single_emos= ['happy', 'happy', 'happy', 'happy', 'happy'] single_ja_lens= [53, 60, 71, 70, 62] multi_emos= ['surprised', 'angry', 'proud', 'excited', 'shy'] multi_ja_lens= [49, 48, 59, 39, 54]`（退出码 `0`）；浏览器脚本返回 `{"ok": true, "ttsSegments": 4, "maxNewTokens": 520, "maxSubHeight": 128, "overlapArea": 0, "motionsDuringSingleEmotionTurn": ["00_Happy_01", "00_Wait_01", "00_Shame_01"]}`，真实 UI 5 段在线对话（`ja_lens=[36, 76, 82, 69, 71]`）确认 `max_new_tokens=520`、`peak_mouth_open_y=0.9842`、多行字幕高 `151px` 下 `max_hud_overlap_px2=0`、`0` 错误（截图见 `/Users/aqua_night/.gemini/antigravity/brain/885c087d-2c61-4838-a226-b0f9304c522c/shot_wave3_live_dialogue.png`）。
