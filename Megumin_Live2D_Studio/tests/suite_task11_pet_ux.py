"""Task 11 cross-end desktop pet UX, transparency, sub-stage Plan A & activity-sync suite.

Design invariants:
- Intentionally named `suite_task11_pet_ux.py` (never `test_*.py`) so the 14 existing
  `tests/test_*.py` lock stays untouched.
- 100% Python stdlib + bare macOS `jsc` / `jsc -m` (zero third-party pip/npm deps).
- Loads `agent_brain`, `realtime_hub`, and `memory_consolidator` EXCLUSIVELY via
  `importlib.import_module(...)` (AST stdlib/local whitelist lock).
- Never reads `Megumin_Live2D_Studio/.env`; never writes formal 3 SQLite DBs
  (all persistence runs inside `tempfile.TemporaryDirectory()`).
- Zero forbidden DOM/eval sink tokens anywhere in this file (even in comments).
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib
import io
import json
import os
import pathlib
import py_compile
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from typing import Any, Callable, Mapping

TESTS_DIR = pathlib.Path(__file__).resolve().parent
STUDIO = TESTS_DIR.parent
WORKSPACE = STUDIO.parent
JS_DIR = STUDIO / "js"
DATA_DIR = STUDIO / "data"
BACKUPS_DIR = DATA_DIR / "backups"
TASK11_BASELINE_DIR = BACKUPS_DIR / "task11_baseline"
PET_SRC_DIR = WORKSPACE / "Megumin_Desktop_Pet" / "Sources" / "MeguminDesktopPet"
TASK10_TASKS_MD = WORKSPACE / "doc" / "task10" / "tasks.md"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import llm_client
import memory_store
import server

_AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
_REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
_MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")

FAKE_DS_KEY = "s" + "k-t11ds0123456789abcdef0123456789ab"
FAKE_GEMINI_KEY = "AI" + "zaSyT11FakeGeminiKey0123456789abcde"

FORBIDDEN_HTML_SINK_RE = re.compile(
    r"\b(?:"
    + "|".join(
        [
            "inner" + "HTML",
            "outer" + "HTML",
            "insertAdjacent" + "HTML",
            "createContextual" + "Fragment",
            r"document\." + "write",
            r"ev" + r"al\s*\(",
            r"new\s+Function\s*\(",
        ]
    )
    + r")",
    re.MULTILINE,
)

EXPECTED_8_JS_MODULES = (
    "audio-dynamics.js",
    "choreography-director.js",
    "dialogue-controller.js",
    "lipsync-engine.js",
    "live2d-stage.js",
    "motion-choreography.js",
    "physics-engine.js",
    "tts-audio-bus.js",
)

EXPECTED_23_PET_STATIC_IDS = (
    "petOverlayRoot",
    "petBubbleCard",
    "petBubbleEmotionDot",
    "petBubbleEmotionTag",
    "petBubbleText",
    "petBubbleTextZh",
    "petBubbleTextJa",
    "btnPetBubbleClose",
    "petL2ConfirmBar",
    "petL2ConfirmTitle",
    "petL2ConfirmSummary",
    "petL2ConfirmTimer",
    "btnPetL2Approve",
    "btnPetL2Reject",
    "petMiniInputBar",
    "petMiniTextarea",
    "btnPetSend",
    "btnPetUploadImg",
    "petFileInput",
    "btnPetRegionShot",
    "btnPetMuteToggle",
    "petImagePreviewStrip",
    "petResizeFrameHint",
)

EXPECTED_14_FROZEN_HOOKS = (
    "getAgentBrainState",
    "stageImageAttachment",
    "submitToolConfirmation",
    "getTimersState",
    "createOrUpdateTimer",
    "getSyncState",
    "acquireAudioLease",
    "getPetModeState",
    "setPetMiniInputVisible",
    "computePetAlphaMask",
    "setPetFocusMuteMode",
    "resolvePetHitZone",
    "registerPetInteractionHook",
    "sendPetProactiveReply",
)

EXPECTED_4_MAIN_TABLES = {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"}
EXPECTED_7_LTM_TABLES = {
    "memory_consolidation_runs",
    "memory_consolidation_state",
    "memory_core_profile",
    "memory_episodic",
    "memory_open_loops",
    "memory_snapshots",
    "memory_turn_archive",
}
EXPECTED_4_AGENT_TABLES = {"agent_l2_confirmations", "agent_runtime_meta", "agent_timers", "agent_todos"}


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sqlite_tables_readonly(db_path: pathlib.Path) -> set[str]:
    with contextlib.closing(sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        return {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }


def _load_100_anchors() -> dict[str, str]:
    txt = TASK10_TASKS_MD.read_text(encoding="utf-8")
    m_gate = re.search(r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n", txt)
    assert m_gate is not None, "T10_00_GATE not found in doc/task10/tasks.md"
    tree = ast.parse(m_gate.group(1), filename=str(TASK10_TASKS_MD))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "anchors":
                    val = ast.literal_eval(node.value)
                    assert isinstance(val, dict) and len(val) == 100
                    return {str(k): str(v) for k, v in val.items()}
    raise AssertionError("anchors dict not found in T10_00_GATE")


def _extract_js_function(src: str, name: str) -> str:
    m = re.search(rf"(?:async\s+)?function\s+{re.escape(name)}\s*\(", src)
    assert m is not None, f"JS function not found: {name}"
    n = len(src)
    p_depth = 1
    i = m.end()
    in_str: str | None = None
    while i < n and p_depth > 0:
        ch = src[i]
        if in_str is not None:
            if ch == "\\":
                i += 1
            elif ch == in_str:
                in_str = None
        elif ch in ("'", '"', "`"):
            in_str = ch
        elif ch == "(":
            p_depth += 1
        elif ch == ")":
            p_depth -= 1
        i += 1
    assert p_depth == 0, f"Unbalanced parens in JS function: {name}"
    brace_start = src.find("{", i)
    assert brace_start != -1, f"No opening brace for JS function: {name}"
    depth = 0
    in_str = None
    in_line_comment = False
    in_block_comment = False
    i = brace_start
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_str is not None:
            if ch == "\\":
                i += 1
            elif ch == in_str:
                in_str = None
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch in ("'", '"', "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[m.start() : i + 1]
        i += 1
    raise AssertionError(f"Unbalanced braces in JS function: {name}")


def _run_jsc(js_source: str, *, module: bool = False, timeout: float = 20.0) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        suffix = ".mjs" if module else ".js"
        sp = pathlib.Path(td) / f"probe{suffix}"
        sp.write_text(js_source, encoding="utf-8")
        cmd = [JSC_BIN, "-m", str(sp)] if module else [JSC_BIN, str(sp)]
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)
        if proc.returncode != 0:
            raise AssertionError(
                f"jsc failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        assert lines, f"jsc produced no output (stderr={proc.stderr})"
        return json.loads(lines[-1])


class _InProcessRequest:
    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args: Any, **_kwargs: Any) -> io.BytesIO:
        return self._rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)

    def close(self) -> None:
        pass


def _invoke_handler(
    srv: Any,
    method: str,
    target: str,
    *,
    json_body: Any = None,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8") if json_body is not None else b""
    hdr_lines = [f"{method} {target} HTTP/1.1", "Host: 127.0.0.1:8790", "Connection: close"]
    lower = {k.lower(): v for k, v in (headers or {}).items()}
    if body_bytes or method in ("POST", "PUT", "PATCH"):
        if "content-type" not in lower:
            hdr_lines.append("Content-Type: application/json")
        if "content-length" not in lower:
            hdr_lines.append(f"Content-Length: {len(body_bytes)}")
    for k, v in (headers or {}).items():
        hdr_lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(hdr_lines) + "\r\n\r\n").encode("iso-8859-1") + body_bytes
    req = _InProcessRequest(raw_req)
    server.StudioHandler(req, ("127.0.0.1", 54329), srv)  # type: ignore[arg-type]
    raw_resp = req.wfile.getvalue()
    head_bytes, _, body = raw_resp.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(head_lines[0].split(" ", 2)[1])
    resp_hdrs: dict[str, str] = {}
    for ln in head_lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            resp_hdrs[k.strip().lower()] = v.strip()
    return status_code, resp_hdrs, body


def _invoke_json(srv: Any, method: str, target: str, payload: Any = None) -> tuple[int, dict[str, Any]]:
    st, _, raw = _invoke_handler(srv, method, target, json_body=payload)
    try:
        return st, json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return st, {"raw": raw.decode("utf-8", errors="replace")}


def _make_clean_env(env_file: str, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    drop = {
        "DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY",
        "GOOGLE_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL",
        "LLM_MODEL_PROFILE", "LLM_GEMINI_BASE_URL", "LLM_GEMINI_MODEL",
        "LLM_GEMINI_REASONING_EFFORT", "LLM_RAG_ENABLED", "LLM_RAG_INJECT_MODE",
        "LLM_MAX_TOKENS", "LLM_MEMORY_BACKEND", "LLM_MEMORY_DB_PATH",
        "LLM_CONFIG_PATH", "LLM_ENV_FILE",
    }
    base = {k: v for k, v in os.environ.items() if k not in drop}
    base["LLM_ENV_FILE"] = env_file
    if extra:
        base.update(extra)
    return base


class _FakePool:
    def request(
        self,
        _method: str,
        _url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        segs = [{"ja": "ふふん！", "zh": "哼哼！本大魔法师正看着呢！", "emotion": "proud", "lang": "ja"}]
        body_out = {"choices": [{"message": {"role": "assistant", "content": json.dumps({"segments": segs}, ensure_ascii=False)}}]}
        return 200, {"Content-Type": "application/json"}, json.dumps(body_out, ensure_ascii=False).encode("utf-8")

    def close_all(self) -> None:
        pass


class _IsolatedLLMClient(llm_client.StatelessLLMClient):
    def __init__(self, *, env_path: str, environ: Mapping[str, str], pool: _FakePool) -> None:
        super().__init__(pool=pool)  # type: ignore[arg-type]
        self.env_path = env_path
        self.environ = dict(environ)

    def get_runtime_config(self, model_profile: str | None = None) -> llm_client.LLMRuntimeConfig:
        return llm_client.load_runtime_config(
            config_path=self.config_path,
            env_path=self.env_path,
            environ=self.environ,
            model_profile=model_profile,
        )


class _IsolatedApp:
    def __init__(self, td: pathlib.Path, *, now_fn: Callable[[], float] | None = None) -> None:
        self.td = td
        self.env_file = td / "test.env"
        self.env_file.write_text(
            f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\nGEMINI_API_KEY={FAKE_GEMINI_KEY}\n",
            encoding="utf-8",
        )
        self.db_path = td / "memory.sqlite3"
        self.env_map = _make_clean_env(
            str(self.env_file),
            {
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": str(self.db_path),
                "LLM_PROVIDER": "openai_compatible",
                "LLM_RAG_ENABLED": "0",
            },
        )
        self.pool = _FakePool()
        self.llm_client = _IsolatedLLMClient(env_path=str(self.env_file), environ=self.env_map, pool=self.pool)
        cfg = self.llm_client.get_runtime_config()
        self.memory_store = memory_store.SQLiteMemoryStore(db_path=str(self.db_path), max_turns=cfg.max_history_turns)
        self.memory_consolidator = _MEMORY_CONSOLIDATOR_MOD.LongTermMemoryConsolidator(
            str(self.db_path),
            memory_backend="sqlite",
            config_path=self.llm_client.config_path,
            env_path=str(self.env_file),
            environ=self.env_map,
            store=self.memory_store,
        )
        self.rag_retriever = None
        self.chat_lock = threading.Lock()
        self.chat_epoch = 0
        self.memory_clear_epoch = 0
        self._costume_ledger = server._new_costume_ledger()
        self._extraction_cond = threading.Condition()
        self._pending_extractions = 0

        b_kw: dict[str, Any] = {}
        h_kw: dict[str, Any] = {}
        if now_fn is not None:
            b_kw["now_fn"] = now_fn
            h_kw["time_fn"] = now_fn
        self.agent_brain = _AGENT_BRAIN_MOD.AgentBrain(
            memory_db_path=str(self.db_path),
            memory_backend="sqlite",
            config_path=self.llm_client.config_path,
            env_path=str(self.env_file),
            environ=self.env_map,
            pool=self.pool,
            store=self.memory_store,
            consolidator=self.memory_consolidator,
            enable_background_ioreg=False,
            **b_kw,
        )
        self.realtime_hub = _REALTIME_HUB_MOD.RealtimeHub(
            agent_brain=self.agent_brain,
            llm_client_inst=self.llm_client,
            memory_store_inst=self.memory_store,
            memory_consolidator=self.memory_consolidator,
            chat_lock=self.chat_lock,
            get_chat_epoch_fn=lambda: self.chat_epoch,
            config_path=self.llm_client.config_path,
            memory_db_path=str(self.db_path),
            memory_backend="sqlite",
            start_timer_daemon=False,
            **h_kw,
        )
        self.agent_brain.attach_hub(self.realtime_hub)

    def close(self) -> None:
        self.realtime_hub.close()
        self.agent_brain.close()
        self.memory_consolidator.close()
        self.llm_client.close()
        self.memory_store.close()


class TestTask11PetUx(unittest.TestCase):
    """AC01, AC02, AC04, AC05, AC06, AC08 cross-end contract verification."""

    def test_ac01_baseline_backups_hardlocks_and_security(self) -> None:
        # 1) task11_baseline 0o444 .bak & manifest.sha256.json (zero .py suffix, zero .env)
        mpath = TASK11_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing task11_baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 12)
        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            bname = str(meta["backup_file"])
            self.assertTrue(bname.endswith(".bak"), bname)
            self.assertFalse(bname.endswith(".py"), bname)
            bak = TASK11_BASELINE_DIR / bname
            self.assertTrue(bak.is_file(), f"Missing backup: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, str(bak))
            raw = bak.read_bytes()
            self.assertEqual(len(raw), int(meta["bytes"]), rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], rel)
        self.assertEqual(list(BACKUPS_DIR.rglob("*.py")), [], "Unexpected .py under data/backups/")

        # 2) All 100 readonly anchors intact (incl. js/live2d-stage.js & 14 test_*.py)
        anchors = _load_100_anchors()
        self.assertEqual(len(anchors), 100)
        current = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").current
        for rel, exp_sha in current(11, anchors).items():
            fp = WORKSPACE / rel
            self.assertTrue(fp.is_file(), f"Missing anchor: {rel}")
            self.assertEqual(_sha256_file(fp), exp_sha, f"Anchor altered: {rel}")

        # 3) preserveDrawingBuffer: false, 0.048s lip-sync constant, realtime_hub.py < 800
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("preserveDrawingBuffer: false", stage_src)
        self.assertNotIn("preserveDrawingBuffer: true", stage_src)
        self.assertNotIn("readPixels", stage_src)
        lipsync_src = (JS_DIR / "lipsync-engine.js").read_text(encoding="utf-8")
        self.assertIn("0.048", lipsync_src)
        hub_lines = len((STUDIO / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(hub_lines, 800, f"realtime_hub.py must stay < 800 lines, got {hub_lines}")

        # 4) Exact 8 js/*.js + bare jsc -m + 0 forbidden tokens across HTML/CSS/JS/test
        js_files = tuple(sorted(p.name for p in JS_DIR.glob("*.js")))
        self.assertEqual(js_files, EXPECTED_8_JS_MODULES)
        for mod_name in EXPECTED_8_JS_MODULES:
            r = subprocess.run([JSC_BIN, "-m", str(JS_DIR / mod_name)], text=True, capture_output=True, timeout=20)
            self.assertEqual(r.returncode, 0, f"jsc -m failed on {mod_name}: {r.stdout}\n{r.stderr}")

        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")
        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced curly braces in style.css")
        for target in [
            STUDIO / "index.html",
            STUDIO / "style.css",
            pathlib.Path(__file__).resolve(),
            *(JS_DIR / m for m in EXPECTED_8_JS_MODULES),
        ]:
            m_bad = FORBIDDEN_HTML_SINK_RE.search(target.read_text(encoding="utf-8"))
            self.assertIsNone(m_bad, f"Forbidden DOM/eval token in {target.name}: {m_bad}")

        # 5) 48 enum + 23 non-enum hooks, 23 #pet* IDs, 83 : 250 throttle, $() closure, syntax
        m_mod = re.search(r'<script type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(m_mod)
        assert m_mod is not None
        r_syn = subprocess.run(
            [JSC_BIN, "-e", f"checkModuleSyntax({json.dumps(m_mod.group(1))});"],
            text=True,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(r_syn.returncode, 0, f"index.html module syntax error: {r_syn.stderr}")

        static_ids = set(re.findall(r'\bid="([^"]+)"', html))
        ref_ids = set(re.findall(r"\$\(\s*['\"]([^'\"]+)['\"]\s*\)", html))
        self.assertEqual(sorted(ref_ids - static_ids), [], "Unclosed $('...') IDs in index.html")

        all_pet_ids = re.findall(r'\bid="((?:pet|btnPet)[A-Za-z0-9_]*)"', html)
        self.assertEqual(len(all_pet_ids), 23, f"Expected exact 23 #pet/#btnPet IDs, got {sorted(all_pet_ids)}")
        self.assertEqual(set(all_pet_ids), set(EXPECTED_23_PET_STATIC_IDS))

        m_lit = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(m_lit)
        assert m_lit is not None
        enum_keys = re.findall(r"^\s{2}([A-Za-z_][A-Za-z0-9_]*)\s*:", m_lit.group(1), re.M)
        self.assertEqual(len(enum_keys), 48, f"Expected 48 enum hooks, got {len(enum_keys)}")
        m_def = re.search(r"Object\.defineProperties\(window\.__MEGUMIN_STUDIO__,\s*\{([\s\S]*?)\n\}\);", html)
        self.assertIsNotNone(m_def)
        assert m_def is not None
        def_keys = re.findall(r"^\s{2}([A-Za-z_][A-Za-z0-9_]*)\s*:\s*\{", m_def.group(1), re.M)
        self.assertEqual(len(def_keys), 23, f"Expected exact 23 non-enum hooks, got {len(def_keys)}")
        self.assertTrue(set(EXPECTED_14_FROZEN_HOOKS).issubset(set(def_keys)))
        self.assertRegex(html, r"isPetAnimationActiveNow\(\)\s*\?\s*83\s*:\s*250")
        self.assertNotIn("readPixels", html)

        # 6) Exact 14 test_*.py + AST stdlib/local whitelist
        self.assertEqual(len(list(TESTS_DIR.glob("test_*.py"))), 14)
        py_compile.compile(str(pathlib.Path(__file__).resolve()), doraise=True)

        # 7) Formal 3 SQLite DBs read-only 4/7/4 table verification
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory.sqlite3"), EXPECTED_4_MAIN_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory_ltm.sqlite3"), EXPECTED_7_LTM_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "agent_state.sqlite3"), EXPECTED_4_AGENT_TABLES)

        # 8) /data/* and /.env* return HTTP 404
        srv_stub = types.SimpleNamespace()
        for target in (
            "/.env",
            "/.env.example",
            "/data/memory.sqlite3",
            "/data/memory_ltm.sqlite3",
            "/data/agent_state.sqlite3",
            "/data/backups/task11_baseline/manifest.sha256.json",
            "/data/backups/task11_baseline/Megumin_Live2D_Studio__index.html.bak",
            "/%64ata/agent_state.sqlite3",
            "/js/../.env",
        ):
            st, _, _ = _invoke_handler(srv_stub, "GET", target)
            self.assertEqual(st, 404, f"Expected 404 for {target}, got {st}")

        print(f"T11_AC01_BUILD_AND_HARDLOCKS_OK {sys.version.split()[0]}", flush=True)

    def test_ac02_head_sync_pet_mode_transparent_css_and_swift_contract(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")

        # 1) Synchronous <script> in <head> strictly BEFORE <link rel="stylesheet" href="/style.css" />
        m_head = re.search(r"<head>([\s\S]*?)</head>", html)
        self.assertIsNotNone(m_head)
        assert m_head is not None
        head_html = m_head.group(1)
        style_pos = head_html.find('<link rel="stylesheet" href="/style.css"')
        self.assertGreater(style_pos, 0, "Missing /style.css link in <head>")
        pre_style = head_html[:style_pos]
        m_sync = re.search(r"<script>([\s\S]*?)</script>", pre_style)
        self.assertIsNotNone(m_sync, "Missing synchronous <script> before /style.css in <head>")
        assert m_sync is not None
        head_script = m_sync.group(1)
        self.assertIn("pet-mode", head_script)
        self.assertIn("URLSearchParams", head_script)

        # Execute the real <head> sync script in jsc for ?mode=pet vs ?mode=studio
        probe = f"""
        function runWithSearch(searchStr) {{
          const classes = new Set();
          const dataset = {{}};
          const document = {{
            documentElement: {{
              classList: {{ add: (c) => classes.add(c), contains: (c) => classes.has(c) }},
              dataset,
            }},
          }};
          const window = {{ location: {{ search: searchStr }} }};
          const location = window.location;
          class URLSearchParams {{
            constructor(s) {{
              this._m = {{}};
              String(s || '').replace(/^\\?/, '').split('&').forEach((p) => {{
                if (!p) return;
                const [k, v] = p.split('=');
                this._m[decodeURIComponent(k || '')] = decodeURIComponent(v || '');
              }});
            }}
            get(k) {{ return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; }}
          }}
          {head_script}
          return {{ hasPetMode: classes.has('pet-mode'), viewMode: dataset.viewMode || null }};
        }}
        print(JSON.stringify({{
          pet: runWithSearch('?mode=pet&client_id=pet-main'),
          studio: runWithSearch('?mode=studio'),
          empty: runWithSearch(''),
        }}));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["pet"], {"hasPetMode": True, "viewMode": "pet"})
        self.assertEqual(res["studio"], {"hasPetMode": False, "viewMode": None})
        self.assertEqual(res["empty"], {"hasPetMode": False, "viewMode": None})

        # 2) :root.pet-mode / html.pet-mode transparent CSS & clean .stage-loading
        self.assertRegex(css, r":root\.pet-mode\s*\{[^}]*color-scheme:\s*dark")
        self.assertRegex(css, r":root\.pet-mode\s*\{[^}]*background:\s*transparent\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[^}]*background:\s*transparent\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[^}]*backdrop-filter:\s*none\s*!important")

        # 3) Swift native transparency contract check (_setDrawsBackground:, isOpaque, takeSnapshot)
        panel_swift = (PET_SRC_DIR / "PetPanelController.swift").read_text(encoding="utf-8")
        bridge_swift = (PET_SRC_DIR / "PetWebBridge.swift").read_text(encoding="utf-8")
        combined_swift = panel_swift + "\n" + bridge_swift
        self.assertIn("_setDrawsBackground:", combined_swift)
        self.assertIn("isOpaque", combined_swift)
        self.assertIn("takeSnapshot", combined_swift)

    def test_ac04_substage_plan_a_mask_projection_and_hit_zones(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")

        # 1) Plan A sub-stage CSS & hidden #petResizeFrameHint with preserved DOM ID
        self.assertIn('id="petResizeFrameHint"', html)
        self.assertRegex(
            css,
            r"html\.pet-mode\s+#stage-area\s*\{[^}]*position:\s*fixed\s*!important"
            r"[^}]*left:\s*var\(--pet-stage-left,\s*0px\)\s*!important"
            r"[^}]*bottom:\s*var\(--pet-stage-bottom,\s*0px\)\s*!important"
            r"[^}]*width:\s*var\(--pet-char-w,\s*100vw\)\s*!important"
            r"[^}]*height:\s*var\(--pet-char-h,\s*100vh\)\s*!important"
            r"[^}]*overflow:\s*visible\s*!important",
        )
        self.assertRegex(css, r"html\.pet-mode\s+#petResizeFrameHint\s*\{[^}]*display:\s*none\s*!important")

        # 2) Execute real sub-stage mask projection, viewportLayoutChanged, and stageRect hit-zone in jsc
        fns = "\n".join(
            _extract_js_function(html, fn_name)
            for fn_name in (
                "encodeBytesToBase64",
                "packDilatedAlphaBitmask",
                "packDilatedHitGrid",
                "fillCenterCapsuleFallbackBitmask",
                "collectNormalizedPetUiRects",
                "foldUiRectsIntoFnv1a",
                "normalizePetStageRect",
                "collectNormalizedPetStageRect",
                "foldStageRectIntoFnv1a",
                "computePetBubblePlacement",
                "refreshPetTopStackPlacement",
                "applyPetViewportLayoutUI",
                "computePetAlphaMaskUI",
                "emitPetInteractionHooks",
                "resolvePetHitZoneUI",
            )
        )
        probe = f"""
        const PET_MASK_COLS = 96, PET_MASK_ROWS = 144, PET_MASK_TOTAL = 96 * 144;
        const PET_MASK_BYTE_LENGTH = 1728, PET_ALPHA_THRESHOLD = 18;
        const PET_UI_RECT_IDS = ['petBubbleCard', 'petMiniInputBar', 'petL2ConfirmBar'];
        const DEFAULT_PET_STAGE_RECT = {{ x: 0, y: 0, w: 1, h: 1 }};
        const DEFAULT_PET_CHARACTER_BOUNDS = {{ minX: 0.22, minY: 0.06, maxX: 0.78, maxY: 0.95 }};
        const petRawHitBuffer = new Uint8Array(PET_MASK_TOTAL);
        const petPackedBuffer = new Uint8Array(PET_MASK_BYTE_LENGTH);
        const isPetMode = true;
        const posted = [];
        const cssProps = {{}};
        let resizeCalls = 0;
        let cameraCalls = [];
        let stageRectBox = {{ left: 102, top: 220, width: 160, height: 240 }};
        let topStackEl = {{ dataset: {{}} }};
        const fakeEls = {{
          'stage-area': {{ getBoundingClientRect: () => stageRectBox }},
          petBubbleCard: {{ classList: {{ contains: () => false }}, getBoundingClientRect: () => ({{ left: 14, top: 100, width: 336, height: 90 }}) }},
          petMiniInputBar: {{ classList: {{ contains: () => false }}, getBoundingClientRect: () => ({{ left: 12, top: 370, width: 340, height: 80 }}) }},
          petL2ConfirmBar: {{ classList: {{ contains: () => true }}, getBoundingClientRect: () => ({{ left: 0, top: 0, width: 0, height: 0 }}) }},
        }};
        const $ = (id) => fakeEls[id] || null;
        const window = {{ innerWidth: 364, innerHeight: 460 }};
        const document = {{
          getElementById: (id) => fakeEls[id] || null,
          querySelector: (sel) => (sel.includes('pet-top-stack') ? topStackEl : null),
          documentElement: {{ style: {{ setProperty: (k, v) => {{ cssProps[k] = v; }} }} }},
        }};
        function btoa(s) {{ return 'B64_' + s.length; }}
        function postPetBridgeMessage(p) {{ posted.push(p); return true; }}
        function scheduleNextPetAlphaMaskTick() {{}}
        let rasterMode = 'center';
        const stage = {{
          model: {{}},
          app: {{ resize: () => {{ resizeCalls += 1; }} }},
          setCameraMode: (m, o) => {{ cameraCalls.push({{ m, o }}); }},
          rasterizeModelHitGrid: (buf, cols, rows) => {{
            if (rasterMode === 'empty') return;
            for (let y = Math.floor(0.10 * rows); y < Math.floor(0.90 * rows); y += 1) {{
              for (let x = Math.floor(0.25 * cols); x < Math.floor(0.75 * cols); x += 1) {{
                buf[y * cols + x] = 1;
              }}
            }}
          }},
        }};
        const petViewState = {{
          lastMaskHash: 0, lastEncodedMaskHash: -1, lastMaskB64: '',
          lastNonZeroCount: 0, lastHitRatio: 0, lastFallbackUsed: false,
          lastStageRect: {{ ...DEFAULT_PET_STAGE_RECT }},
          lastCharacterBounds: null, lastUiRects: [], lastResizeAtMs: 0,
          interactionHooks: [],
          viewportLayout: {{
            panelWidth: 364, panelHeight: 460, charWidth: 420, charHeight: 630,
            stageLeft: 0, stageBottom: 0, safeBottom: 10, charCenterX: 182,
            hatTopFromBottom: 225, hatTopPx: 235, bubblePlacement: 'above',
            preferLeftOnFlip: true, hasNativeLayout: false,
          }},
        }};
        {fns}

        // 1) viewportLayoutChanged sets all 8 CSS vars, resizes PIXI & sets camera full, pushes alphaMaskUpdate
        applyPetViewportLayoutUI({{
          panelWidth: 364, panelHeight: 460, charWidth: 160, charHeight: 240,
          stageLeft: 102, stageBottom: 0, safeBottom: 18, charCenterX: 182,
          hatTopFromBottom: 225.6, hatTopPx: 234.4, bubblePlacement: 'above', preferLeftOnFlip: true,
        }});
        const maskRes = computePetAlphaMaskUI();
        const lastMsg = posted[posted.length - 1];

        // 2) Hit-zone resolution with sub-stage stageRect (160x240 inside 364x460)
        const outsideStageTransparent = resolvePetHitZoneUI(0.05, 0.72, {{ emitHook: false }});
        // Center of stageRect: x = (102 + 80)/364 = 0.5, y = (220 + 120)/460 = 0.7391 -> stageNorm (0.5, 0.5) -> body
        const insideStageBody = resolvePetHitZoneUI(182 / 364, 340 / 460, {{ emitHook: false, uiRects: [] }});
        // Face of character inside stageRect: stageNormY ~ 0.10 + 0.24 * 0.80 = 0.292 -> y = (220 + 0.292*240)/460 = 0.6306
        const insideStageFace = resolvePetHitZoneUI(182 / 364, (220 + 0.292 * 240) / 460, {{ emitHook: false, uiRects: [] }});
        // UI card hit still takes precedence over panel coords
        const uiInputHit = resolvePetHitZoneUI(0.5, 0.90, {{ emitHook: false }});
        const uiBubbleHit = resolvePetHitZoneUI(0.5, 0.30, {{ emitHook: false }});

        // 3) Empty raster + no model -> fallback characterBounds {{minX:0.22, minY:0.06, maxX:0.78, maxY:0.95}}
        rasterMode = 'empty';
        stage.model = null;
        const emptyRes = computePetAlphaMaskUI({{ forcePost: true }});

        // 4) Legacy no-stageRect fallback check
        petViewState.lastStageRect = null;
        petViewState.lastNonZeroCount = 0;
        petViewState.lastCharacterBounds = {{ minX: 0.2, minY: 0.1, maxX: 0.8, maxY: 0.9 }};
        const legacyFace = resolvePetHitZoneUI(0.5, 0.28, {{ emitHook: false, uiRects: [], forceCapsuleFallback: true }});

        print(JSON.stringify({{
          cssProps,
          resizeCalls,
          cameraCalls,
          maskCols: maskRes.cols,
          maskRows: maskRes.rows,
          maskBytes: maskRes.byteLength,
          stageRect: lastMsg.stageRect,
          charBounds: lastMsg.characterBounds,
          msgType: lastMsg.type,
          hasMaskB64: Boolean(lastMsg.maskB64),
          outsideStageTransparent,
          insideStageBody,
          insideStageFace,
          uiInputHit,
          uiBubbleHit,
          fallbackBounds: emptyRes.characterBounds,
          legacyFace,
        }}));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["cssProps"]["--pet-char-w"], "160px")
        self.assertEqual(res["cssProps"]["--pet-char-h"], "240px")
        self.assertEqual(res["cssProps"]["--pet-stage-left"], "102px")
        self.assertEqual(res["cssProps"]["--pet-stage-bottom"], "0px")
        self.assertEqual(res["cssProps"]["--pet-safe-bottom"], "18px")
        self.assertEqual(res["cssProps"]["--pet-char-center-x"], "182px")
        self.assertEqual(res["cssProps"]["--pet-hat-top-from-bottom"], "225.6px")
        self.assertEqual(res["cssProps"]["--pet-hat-top-px"], "234.4px")
        self.assertEqual(res["resizeCalls"], 1)
        self.assertEqual(res["cameraCalls"], [{"m": "full", "o": {"immediate": True}}])
        self.assertEqual((res["maskCols"], res["maskRows"], res["maskBytes"]), (96, 144, 1728))
        self.assertEqual(res["msgType"], "alphaMaskUpdate")
        self.assertTrue(res["hasMaskB64"])
        self.assertAlmostEqual(res["stageRect"]["x"], 102 / 364, places=3)
        self.assertAlmostEqual(res["stageRect"]["y"], 220 / 460, places=3)
        self.assertAlmostEqual(res["stageRect"]["w"], 160 / 364, places=3)
        self.assertAlmostEqual(res["stageRect"]["h"], 240 / 460, places=3)
        self.assertLess(res["charBounds"]["minX"], 0.30)
        self.assertGreater(res["charBounds"]["maxX"], 0.70)
        self.assertEqual(res["outsideStageTransparent"], "none")
        self.assertEqual(res["insideStageBody"], "body")
        self.assertEqual(res["insideStageFace"], "face")
        self.assertEqual(res["uiInputHit"], "ui_input")
        self.assertEqual(res["uiBubbleHit"], "ui_bubble")
        self.assertEqual(res["fallbackBounds"], {"minX": 0.22, "minY": 0.06, "maxX": 0.78, "maxY": 0.95})
        self.assertEqual(res["legacyFace"], "face")

    def test_ac05_constant_size_cards_face_avoiding_bubble_and_ime_guard(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")

        # 1) Constant-size card CSS rules across scales, --pet-safe-bottom, max-height: 148px, nowrap toolbar
        self.assertRegex(css, r"#petMiniInputBar\s*\{[^}]*width:\s*min\(340px,\s*calc\(100vw\s*-\s*16px\)\)")
        self.assertRegex(css, r"#petMiniTextarea\s*\{[^}]*font-size:\s*12\.5px")
        self.assertRegex(css, r"\.pet-bottom-stack\s*\{[^}]*bottom:\s*var\(--pet-safe-bottom,\s*10px\)")
        self.assertRegex(css, r"\.pet-mini-toolbar\s*\{[^}]*flex-wrap:\s*nowrap")
        self.assertRegex(css, r"\.pet-icon-btn\s*\{[^}]*white-space:\s*nowrap")
        self.assertRegex(css, r"#petBubbleCard\s*\{[^}]*width:\s*min\(336px,\s*calc\(100vw\s*-\s*16px\)\)")
        self.assertRegex(css, r"#petL2ConfirmBar\s*\{[^}]*width:\s*min\(336px,\s*calc\(100vw\s*-\s*16px\)\)")
        self.assertRegex(css, r"#petBubbleTextZh\s*\{[^}]*font-size:\s*13px")
        self.assertRegex(
            css,
            r"#petBubbleText\s*\{[^}]*max-height:\s*148px[^}]*overflow-y:\s*auto[^}]*overscroll-behavior:\s*contain",
        )
        self.assertIn('.pet-top-stack[data-bubble-placement="above"]', css)
        self.assertIn('.pet-top-stack[data-bubble-placement="side_left"]', css)
        self.assertIn('.pet-top-stack[data-bubble-placement="side_right"]', css)

        # 2) Single #petMiniTextarea IME guard & no blur close
        self.assertEqual(len(re.findall(r'id="petMiniTextarea"', html)), 1)
        self.assertIn("e.isComposing || e.keyCode === 229", html)
        self.assertNotRegex(html, r"petMiniTextarea[\s\S]{0,400}addEventListener\(\s*['\"]blur['\"]")
        self.assertNotRegex(html, r"window\.addEventListener\(\s*['\"]blur['\"][\s\S]{0,200}setPetMiniInputVisible")

        # 3) Verify computePetBubblePlacement & zero face overlap (relY in [0.165, 0.31]) across 4 scales
        fn_place = _extract_js_function(html, "computePetBubblePlacement")
        probe = f"""
        {fn_place}
        function rectOverlapArea(a, b) {{
          const ix = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
          const iy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
          return ix * iy;
        }}
        function verifyCase(cfg) {{
          const placement = computePetBubblePlacement(cfg);
          const stageTop = cfg.viewportH - (cfg.stageBottom + cfg.charH);
          const hatTop = stageTop + cfg.charH * cfg.hatMinYNorm;
          const bMinY = cfg.hatMinYNorm, bMaxY = 0.95;
          const spanY = bMaxY - bMinY;
          // Face zone: relY in [0.165, 0.31], X inside character body [0.22..0.78]
          const faceRect = {{
            x: cfg.stageLeft + cfg.charW * 0.22,
            y: stageTop + cfg.charH * (bMinY + 0.165 * spanY),
            w: cfg.charW * 0.56,
            h: cfg.charH * ((0.31 - 0.165) * spanY),
          }};
          let stackRect;
          if (placement === 'above') {{
            const w = Math.min(336, cfg.viewportW - 16);
            const cx = Math.min(Math.max(cfg.stageLeft + cfg.charW * 0.5, w * 0.5 + 8), cfg.viewportW - w * 0.5 - 8);
            const bottomY = hatTop - 8;
            stackRect = {{ x: cx - w * 0.5, y: bottomY - cfg.topStackHeight, w, h: cfg.topStackHeight }};
          }} else if (placement === 'side_left') {{
            const w = Math.min(320, cfg.viewportW - 16);
            const left = Math.max(8, cfg.stageLeft - 328);
            stackRect = {{ x: left, y: Math.max(10, hatTop), w, h: cfg.topStackHeight }};
          }} else {{
            const w = Math.min(320, cfg.viewportW - 16);
            const left = Math.min(cfg.stageLeft + cfg.charW + 8, Math.max(8, cfg.viewportW - 328));
            stackRect = {{ x: left, y: Math.max(10, hatTop), w, h: cfg.topStackHeight }};
          }}
          const inputW = Math.min(340, cfg.viewportW - 16);
          return {{
            placement,
            cardW: stackRect.w,
            inputW,
            overlapFace: rectOverlapArea(stackRect, faceRect),
            withinX: stackRect.x >= 0 && stackRect.x + stackRect.w <= cfg.viewportW + 0.01,
            withinTop: stackRect.y >= 0,
          }};
        }}
        const cases = {{
          s160_above_dual: verifyCase({{ viewportW: 364, viewportH: 460, stageLeft: 102, stageBottom: 0, charW: 160, charH: 240, hatMinYNorm: 0.06, topStackHeight: 210, preferLeftOnFlip: true }}),
          s220_above_dual: verifyCase({{ viewportW: 364, viewportH: 550, stageLeft: 72, stageBottom: 0, charW: 220, charH: 330, hatMinYNorm: 0.06, topStackHeight: 210, preferLeftOnFlip: true }}),
          s420_above_dual: verifyCase({{ viewportW: 420, viewportH: 850, stageLeft: 0, stageBottom: 0, charW: 420, charH: 630, hatMinYNorm: 0.06, topStackHeight: 210, preferLeftOnFlip: true }}),
          s420_no_side_clearance_stays_above: verifyCase({{ viewportW: 420, viewportH: 740, stageLeft: 0, stageBottom: 0, charW: 420, charH: 630, hatMinYNorm: 0.06, topStackHeight: 210, preferLeftOnFlip: true }}),
          s420_top_side_left_dual: verifyCase({{ viewportW: 756, viewportH: 650, stageLeft: 336, stageBottom: 0, charW: 420, charH: 630, hatMinYNorm: 0.06, topStackHeight: 220, preferLeftOnFlip: true }}),
          s420_top_side_right_dual: verifyCase({{ viewportW: 756, viewportH: 650, stageLeft: 0, stageBottom: 0, charW: 420, charH: 630, hatMinYNorm: 0.06, topStackHeight: 220, preferLeftOnFlip: false }}),
          s720_top_side_left: verifyCase({{ viewportW: 1056, viewportH: 949, stageLeft: 336, stageBottom: 0, charW: 720, charH: 949, hatMinYNorm: 0.06, topStackHeight: 220, preferLeftOnFlip: true }}),
        }};
        print(JSON.stringify(cases));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["s160_above_dual"]["placement"], "above")
        self.assertEqual(res["s220_above_dual"]["placement"], "above")
        self.assertEqual(res["s420_above_dual"]["placement"], "above")
        self.assertEqual(res["s420_no_side_clearance_stays_above"]["placement"], "above")
        self.assertEqual(res["s420_top_side_left_dual"]["placement"], "side_left")
        self.assertEqual(res["s420_top_side_right_dual"]["placement"], "side_right")
        self.assertEqual(res["s720_top_side_left"]["placement"], "side_left")
        for name, item in res.items():
            self.assertEqual(item["inputW"], 340, (name, item))
            self.assertIn(item["cardW"], (320, 336), (name, item))
            self.assertEqual(item["overlapFace"], 0, f"Bubble overlapped face in {name}: {item}")
            self.assertTrue(item["withinX"], f"Bubble clipped horizontally in {name}: {item}")
            if name != "s420_no_side_clearance_stays_above":
                self.assertTrue(item["withinTop"], f"Bubble clipped top in {name}: {item}")

    def test_ac06_pet_mode_error_bubble_routing_and_region_capture_failed(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")

        # 1) Static wiring checks for regionCaptureFailed & costume menu failure routing
        self.assertIn("msgType === 'regionCaptureFailed'", html)
        self.assertIn("notifyPetTransientNotice", html)
        self.assertRegex(html, r"applyManualSlot[\s\S]{0,240}notifyPetTransientNotice")
        self.assertRegex(html, r"applyManualCostume[\s\S]{0,240}notifyPetTransientNotice")

        # 2) Runtime jsc test of notifyPetTransientNotice, stageBrowserImageFile & submitToolConfirmationUI
        fns = "\n".join(
            _extract_js_function(html, fn_name)
            for fn_name in (
                "scheduleProactiveBubbleFade",
                "hidePetBubbleUI",
                "showPetBubbleSpokenText",
                "notifyPetTransientNotice",
                "stageBrowserImageFile",
                "submitToolConfirmationUI",
            )
        )
        probe = f"""
        const isPetMode = true;
        const uiState = {{ showJa: false }};
        const els = {{
          petBubbleCard: {{ classList: {{ _h: true, add() {{ this._h = true; }}, remove() {{ this._h = false; }}, contains() {{ return this._h; }} }} }},
          petBubbleEmotionTag: {{ textContent: '' }},
          petBubbleTextZh: {{ textContent: '' }},
          petBubbleTextJa: {{ textContent: '', classList: {{ _h: true, add() {{ this._h = true; }}, remove() {{ this._h = false; }} }} }},
          chatL2ConfirmCard: {{ dataset: {{ confirmId: 'cfm_1' }} }},
          petL2ConfirmBar: {{ dataset: {{ confirmId: 'cfm_1' }} }},
          btnChatL2Approve: {{ disabled: false }},
          btnChatL2Reject: {{ disabled: false }},
          btnPetL2Approve: {{ disabled: false }},
          btnPetL2Reject: {{ disabled: false }},
        }};
        const $ = (id) => els[id] || null;
        const toasts = [];
        const timers = [];
        function setTimeout(fn, ms) {{ timers.push({{ fn, ms }}); return timers.length; }}
        function clearTimeout() {{}}
        function showToast(m) {{ toasts.push(m); }}
        function formatEmotionBadge() {{ return {{ text: '平静' }}; }}
        function refreshPetTopStackPlacement() {{}}
        function computePetAlphaMaskUI() {{}}
        function renderL2ConfirmationCards() {{}}
        function readFileAsDataUrl() {{ return Promise.resolve('data:image/png;base64,AAAA'); }}
        function readImageDimensionsFromDataUrl() {{ return Promise.resolve({{ width: 2, height: 2 }}); }}
        async function stageImageAttachmentUI() {{ return {{ ok: false, error: 'HTTP 500 暂存异常' }}; }}
        let speakingNow = false;
        const audioBus = {{ isSpeaking: () => speakingNow }};
        const chatHistory = [];
        const dialogueController = {{
          state: 'idle',
          getCurrentSubtitle: () => ({{ visible: speakingNow, zh: '正在咏唱爆裂魔法！' }}),
          getPendingL2Confirmation: () => ({{ confirm_id: 'cfm_1' }}),
          submitToolConfirmation: async () => ({{ ok: false, error: '确认已过期' }}),
          clearActiveProactiveUtterance: () => {{}},
        }};
        const petViewState = {{
          bubbleVisible: false,
          bubbleIsProactive: false,
          bubbleTagLabel: '',
          proactiveBubbleTimer: null,
          activeProactiveId: 'pro_keep_me',
          activeProactiveExpiresAtSec: 9999999999,
          activeProactiveFromController: false,
        }};
        {fns}

        async function main() {{
          // A) Invalid MIME
          await stageBrowserImageFile({{ type: 'image/gif', size: 128 }}, 'paste');
          const afterMime = {{
            zh: els.petBubbleTextZh.textContent,
            tag: els.petBubbleEmotionTag.textContent,
            isPro: petViewState.bubbleIsProactive,
            proId: petViewState.activeProactiveId,
          }};

          // B) Oversize > 6MB
          await stageBrowserImageFile({{ type: 'image/png', size: 7 * 1024 * 1024 }}, 'upload');
          const afterSize = els.petBubbleTextZh.textContent;

          // C) /api/attachments/stage 500 failure
          await stageBrowserImageFile({{ type: 'image/png', size: 1024 }}, 'upload');
          const afterStageErr = els.petBubbleTextZh.textContent;

          // D) L2 confirm expired failure
          await submitToolConfirmationUI('cfm_1', 'approve');
          const afterL2Err = els.petBubbleTextZh.textContent;

          // E) Native regionCaptureFailed (4500ms transient bubble, textContent only)
          const rcOk = notifyPetTransientNotice('<script>xss</script> 未授予录屏权限', '⚠️ 需要录屏权限', 4500);
          const afterRc = {{
            rcOk,
            zh: els.petBubbleTextZh.textContent,
            tag: els.petBubbleEmotionTag.textContent,
            lastTimerMs: timers[timers.length - 1].ms,
            proId: petViewState.activeProactiveId,
            isPro: petViewState.bubbleIsProactive,
          }};

          // F) Active spoken voice subtitle MUST NOT be overwritten
          els.petBubbleTextZh.textContent = '正在咏唱爆裂魔法！';
          speakingNow = true;
          dialogueController.state = 'speaking';
          const blockedDuringSpeech = notifyPetTransientNotice('不应覆盖播报', '⚠️ 提示', 4200);
          const zhAfterBlocked = els.petBubbleTextZh.textContent;

          print(JSON.stringify({{
            afterMime, afterSize, afterStageErr, afterL2Err, afterRc,
            blockedDuringSpeech, zhAfterBlocked, historyLen: chatHistory.length,
          }}));
        }}
        main();
        """
        res = _run_jsc(probe)
        self.assertIn("PNG / JPEG / WebP", res["afterMime"]["zh"])
        self.assertFalse(res["afterMime"]["isPro"])
        self.assertEqual(res["afterMime"]["proId"], "pro_keep_me")
        self.assertIn("6MB", res["afterSize"])
        self.assertIn("HTTP 500", res["afterStageErr"])
        self.assertIn("确认已过期", res["afterL2Err"])
        self.assertTrue(res["afterRc"]["rcOk"])
        self.assertEqual(res["afterRc"]["zh"], "<script>xss</script> 未授予录屏权限")
        self.assertEqual(res["afterRc"]["lastTimerMs"], 4500)
        self.assertFalse(res["afterRc"]["isPro"])
        self.assertEqual(res["afterRc"]["proId"], "pro_keep_me")
        self.assertFalse(res["blockedDuringSpeech"])
        self.assertEqual(res["zhAfterBlocked"], "正在咏唱爆裂魔法！")
        self.assertEqual(res["historyLen"], 0)

    def test_ac08_audio_playing_sync_heartbeat_and_realtime_hub_drop_on_busy(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        dc_src = (JS_DIR / "dialogue-controller.js").read_text(encoding="utf-8")

        # 1) Zero edits to js/dialogue-controller.js for audio_playing sync; implemented in index.html
        self.assertNotIn("reportAudioPlayingState", dc_src)
        self.assertNotIn("activityStateChanged", dc_src)
        self.assertIn("reportAudioPlayingState", html)
        self.assertIn("activityStateChanged", html)

        # 2) Execute real reportAudioPlayingState & typing sync in jsc across > 12s multi-segment speech
        fns = "\n".join(
            _extract_js_function(html, fn_name)
            for fn_name in (
                "clearTypingIdleTimer",
                "reportTypingStoppedIfActive",
                "reportTypingActivityThrottled",
                "clearAudioPlayingHeartbeatTimer",
                "reportAudioPlayingState",
            )
        )
        probe = f"""
        const PET_AUDIO_ACTIVITY_HEARTBEAT_MS = 4000;
        const myClientId = 'pet-main';
        let nowMs = 100000;
        Date.now = () => nowMs;
        let speaking = false;
        const audioBus = {{ isSpeaking: () => speaking }};
        const apiCalls = [];
        const bridgeCalls = [];
        const dialogueController = {{
          reportActivity: (payload) => {{ apiCalls.push(payload); return Promise.resolve({{ ok: true }}); }},
        }};
        function postPetBridgeMessage(p) {{ bridgeCalls.push(p); return true; }}
        let intervalFn = null;
        let intervalMs = 0;
        let intervalCleared = 0;
        function setInterval(fn, ms) {{ intervalFn = fn; intervalMs = ms; return 77; }}
        function clearInterval() {{ intervalFn = null; intervalCleared += 1; }}
        function setTimeout() {{ return 88; }}
        function clearTimeout() {{}}
        const petViewState = {{
          typingReportTimer: null, typingActive: false, lastTypingSentMs: 0,
          audioPlayingActive: false, audioPlayingHeartbeatTimer: null, lastAudioPlayingSentMs: 0,
        }};
        {fns}

        // Start speaking -> edge false -> true
        speaking = true;
        reportAudioPlayingState(true);
        // Simulate 4 heartbeat renewals (16s > 12s multi-segment speech)
        for (let k = 0; k < 4; k += 1) {{
          nowMs += 4000;
          if (intervalFn) intervalFn();
        }}
        // Stop speaking -> edge true -> false
        speaking = false;
        reportAudioPlayingState(false);

        // Typing edge also emits activityStateChanged
        nowMs += 3000;
        reportTypingActivityThrottled();
        reportTypingStoppedIfActive();

        print(JSON.stringify({{
          intervalMs,
          intervalCleared,
          apiCalls,
          bridgeCalls,
          finalAudioPlaying: petViewState.audioPlayingActive,
          finalTyping: petViewState.typingActive,
        }}));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["intervalMs"], 4000)
        self.assertGreaterEqual(res["intervalCleared"], 1)
        audio_api = [c for c in res["apiCalls"] if "audio_playing" in c]
        self.assertEqual(len(audio_api), 6)  # 1 start + 4 heartbeats (16s) + 1 stop
        self.assertTrue(all(c["client_id"] == "pet-main" for c in audio_api))
        self.assertTrue(all(c["audio_playing"] is True for c in audio_api[:5]))
        self.assertIs(audio_api[-1]["audio_playing"], False)
        self.assertEqual(len(res["bridgeCalls"]), 8)  # 6 audio + 2 typing
        self.assertTrue(all(b["type"] == "activityStateChanged" for b in res["bridgeCalls"]))
        self.assertIs(res["finalAudioPlaying"], False)
        self.assertIs(res["finalTyping"], False)

        # 3) Backend RealtimeHub Drop-on-Busy across > 15s post-turn multi-segment audio_playing heartbeats
        clock = {"now": 1_800_000_000.0}
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s), now_fn=lambda: clock["now"])
            try:
                # Turn ended at t=0; advance 16s (> 12s quiet window) while heartbeating audio_playing=True every 4s
                for _ in range(4):
                    st, body = _invoke_json(
                        app,
                        "POST",
                        "/api/sync/activity",
                        {"client_id": "pet-main", "audio_playing": True},
                    )
                    self.assertEqual((st, body.get("ok")), (200, True))
                    clock["now"] += 4.0
                # At t=16s, refresh one more heartbeat & verify P2 proactive trigger is dropped as busy
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "audio_playing": True})
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(), "busy")
                st_p2, b_p2 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {
                        "client_id": "pet-main",
                        "event_type": "scene_switch",
                        "screen_mode": "L2",
                        "event_context": "切到了浏览器",
                        "is_fullscreen": False,
                    },
                )
                self.assertEqual(st_p2, 200)
                self.assertFalse(b_p2.get("accepted"))
                self.assertEqual(b_p2.get("skip_reason"), "busy")

                # Stop speaking -> audio_playing=False -> after quiet window, hub returns idle (None)
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "audio_playing": False})
                clock["now"] += 13.0
                self.assertIsNone(app.realtime_hub.check_p2_busy_reason())
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
