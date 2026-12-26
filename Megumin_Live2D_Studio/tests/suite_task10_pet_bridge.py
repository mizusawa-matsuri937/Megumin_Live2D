"""Task 10 cross-end bridge, contract & hard-lock regression test suite.

Design invariants:
- Intentionally named `suite_task10_pet_bridge.py` (never `test_*.py`) so Task 8's
  `glob("test_*.py") == 14` (13 + test_task8) lock remains untouched.
- 100% Python stdlib + bare macOS `jsc` / `jsc -m` (zero third-party pip/npm deps).
- Loads `agent_brain`, `realtime_hub`, and `memory_consolidator` EXCLUSIVELY via
  `importlib.import_module(...)` (AST stdlib/local whitelist lock).
- Never reads `Megumin_Live2D_Studio/.env`; never writes production SQLite DBs
  (all persistence runs inside `tempfile.TemporaryDirectory()`).
- Zero TCP sockets required (in-process `StudioHandler` + fake HTTP pool/worker),
  and clean deterministic teardown (`-W error::ResourceWarning` safe).
"""

from __future__ import annotations

import ast
import base64
import contextlib
import hashlib
import http.client
import importlib
import io
import json
import os
import pathlib
import plistlib
import py_compile
import re
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
import urllib.request
import zlib
from typing import Any, Callable, Mapping

TESTS_DIR = pathlib.Path(__file__).resolve().parent
STUDIO = TESTS_DIR.parent
WORKSPACE = STUDIO.parent
JS_DIR = STUDIO / "js"
DATA_DIR = STUDIO / "data"
BACKUPS_DIR = DATA_DIR / "backups"
TASK10_BASELINE_DIR = BACKUPS_DIR / "task10_baseline"
PRE_TASK10_MEM_BAK = BACKUPS_DIR / "memory.sqlite3.pre_task10.bak"
PRE_TASK10_LTM_BAK = BACKUPS_DIR / "memory_ltm.sqlite3.pre_task10.bak"
PET_APP_DIR = WORKSPACE / "Megumin_Desktop_Pet" / "build" / "MeguminDesktopPet.app"
TASK10_TASKS_MD = WORKSPACE / "doc" / "task10" / "tasks.md"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import llm_client
import memory_store
import server

# Strictly dynamic imports per AST import whitelist lock (test_task4/5/6/8/suite_task9)
_AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
_REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
_MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")

# Dynamically assembled fake credentials (zero raw secret literals in source)
FAKE_DS_KEY = "s" + "k-t10ds0123456789abcdef0123456789ab"
FAKE_GEMINI_KEY = "AI" + "zaSyT10FakeGeminiKey0123456789abcde"
FAKE_BEARER_TOK = "T10BearerSecretToken9876543210abcdef"
FAKE_PEM_BLOCK = (
    "-----BEGIN " + "PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw\n"
    "-----END " + "PRIVATE KEY-----"
)
FAKE_API_KV = "OPENAI_" + "API_KEY=T10FakeOpenAiKey99887766554433"
FAKE_HIGH_ENTROPY = "Qx7mK2pR9vW4zN8cF3jL6tY1hD5sB0aE"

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
FROZEN_5_PROACTIVE_EVENTS = (
    "scene_switch",
    "long_focus_or_stuck",
    "late_night",
    "welcome_back",
    "visual_change",
)


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sqlite_tables_and_hash(db_path: pathlib.Path) -> tuple[str, dict[str, int]]:
    h = hashlib.sha256()
    counts: dict[str, int] = {}
    with contextlib.closing(sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tbls = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        )
        for tbl in tbls:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl})")]
            ddl = str(
                conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
                ).fetchone()[0]
            ).upper()
            order_col = "id" if "id" in cols else ("rowid" if "WITHOUT ROWID" not in ddl else cols[0])
            rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
            counts[tbl] = len(rows)
            h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False, default=repr).encode("utf-8") + b"\n")
    return h.hexdigest(), counts


def _make_minimal_png_bytes(width: int = 2, height: int = 2) -> bytes:
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scan = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_scan)) + _chunk(b"IEND", b"")


def _make_minimal_jpeg_bytes() -> bytes:
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def _make_minimal_webp_bytes() -> bytes:
    return b"RIFF\x18\x00\x00\x00WEBPVP8L\x0b\x00\x00\x00\x2f\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"


def _load_100_anchors_from_tasks_md() -> dict[str, str]:
    txt = TASK10_TASKS_MD.read_text(encoding="utf-8")
    m_gate = re.search(r"<<'T10_00_GATE'\n([\s\S]*?)\nT10_00_GATE\n", txt)
    assert m_gate is not None, "T10_00_GATE not found in doc/task10/tasks.md"
    tree = ast.parse(m_gate.group(1), filename=str(TASK10_TASKS_MD))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "anchors":
                    val = ast.literal_eval(node.value)
                    assert isinstance(val, dict) and len(val) == 100, f"expected 100 anchors, got {len(val)}"
                    return {str(k): str(v) for k, v in val.items()}
    raise AssertionError("anchors dict not found in T10_00_GATE")


def _extract_js_function(src: str, name: str) -> str:
    m = re.search(rf"(?:async\s+)?function\s+{re.escape(name)}\s*\(", src)
    assert m is not None, f"JS function not found: {name}"
    # Walk past parameter list `(...)` (which may contain default `{}` objects)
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
            raise AssertionError(f"jsc failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        assert lines, f"jsc produced no output (stderr={proc.stderr})"
        return json.loads(lines[-1])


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
    raw_body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    if raw_body is not None:
        body_bytes = raw_body
    elif json_body is not None:
        body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
    else:
        body_bytes = b""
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
    server.StudioHandler(req, ("127.0.0.1", 54322), srv)  # type: ignore[arg-type]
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


def _invoke_json(
    srv: Any,
    method: str,
    target: str,
    payload: Any = None,
    *,
    raw_body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    st, _, raw = _invoke_handler(srv, method, target, json_body=payload, raw_body=raw_body, headers=headers)
    try:
        return st, json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return st, {"raw": raw.decode("utf-8", errors="replace")}


def _invoke_ndjson(
    srv: Any,
    target: str,
    payload: Any = None,
    *,
    raw_body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, str], list[dict[str, Any]]]:
    st, hdrs, raw = _invoke_handler(srv, "POST", target, json_body=payload, raw_body=raw_body, headers=headers)
    out = [json.loads(ln) for ln in raw.decode("utf-8", errors="replace").splitlines() if ln.strip()]
    return st, hdrs, out


class _FakePooledStream:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.status = status
        self.reason = "OK"
        self.headers = {"Content-Type": "text/event-stream; charset=utf-8"}
        self.fp = None
        self._buf = io.BytesIO(body)

    def has_buffered(self) -> bool:
        return True

    def readline(self) -> bytes:
        return self._buf.readline()

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def drain_eof_quickly(self, max_wait_s: float = 0.05) -> bool:
        return True

    def finish(self, *, reusable: bool = False) -> None:
        pass

    def abort(self, *, linger_rst: bool = False) -> None:
        pass


def _sse_segments_bytes(segments: list[dict[str, Any]]) -> bytes:
    chunk = {"choices": [{"delta": {"content": json.dumps({"segments": segments}, ensure_ascii=False)}, "finish_reason": "stop"}]}
    return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode("utf-8")


class _FakePool:
    def __init__(
        self,
        sync_fn: Callable[[dict[str, Any]], tuple[int, dict[str, str], bytes]] | None = None,
        stream_fn: Callable[[dict[str, Any]], _FakePooledStream] | None = None,
    ) -> None:
        self.sync_fn = sync_fn
        self.stream_fn = stream_fn
        self.sync_calls: list[dict[str, Any]] = []
        self.stream_calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        parsed = None
        if body:
            with contextlib.suppress(Exception):
                parsed = json.loads(body.decode("utf-8"))
        rec = {"method": method, "url": url, "headers": dict(headers or {}), "payload": parsed, "timeout": timeout}
        with self._lock:
            self.sync_calls.append(rec)
        if self.sync_fn is not None:
            return self.sync_fn(rec)
        if "generateContent" in url:
            body_out = {"candidates": [{"content": {"parts": [{"text": "画面显示一张红色魔导帽测试插画。"}]}}]}
        else:
            segs = [{"ja": "ふふん！見てますよ！", "zh": "哼哼！本大魔法师正看着呢！", "emotion": "proud", "lang": "ja"}]
            body_out = {"choices": [{"message": {"role": "assistant", "content": json.dumps({"segments": segs}, ensure_ascii=False)}}]}
        return 200, {"Content-Type": "application/json"}, json.dumps(body_out, ensure_ascii=False).encode("utf-8")

    def open_stream(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> _FakePooledStream:
        parsed = None
        if body:
            with contextlib.suppress(Exception):
                parsed = json.loads(body.decode("utf-8"))
        rec = {"method": method, "url": url, "headers": dict(headers or {}), "payload": parsed, "timeout": timeout}
        with self._lock:
            self.stream_calls.append(rec)
        if self.stream_fn is not None:
            return self.stream_fn(rec)
        return _FakePooledStream(
            _sse_segments_bytes([{"ja": "なるほど！", "zh": "原来如此，本大魔法师明白啦！", "emotion": "happy", "lang": "ja"}])
        )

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
    """In-process isolated Studio fixture with TemporaryDirectory 3-DB and zero TCP sockets."""

    def __init__(
        self,
        td: pathlib.Path,
        *,
        pool: _FakePool | None = None,
        now_fn: Callable[[], float] | None = None,
        brain_kwargs: dict[str, Any] | None = None,
        hub_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.td = td
        self.env_file = td / "test.env"
        self.env_file.write_text(
            f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\nGEMINI_API_KEY={FAKE_GEMINI_KEY}\n",
            encoding="utf-8",
        )
        self.db_path = td / "memory.sqlite3"
        self.ltm_path = td / "memory_ltm.sqlite3"
        self.agent_path = td / "agent_state.sqlite3"
        self.env_map = _make_clean_env(
            str(self.env_file),
            {
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": str(self.db_path),
                "LLM_PROVIDER": "openai_compatible",
                "LLM_RAG_ENABLED": "0",
            },
        )
        self.pool = pool if pool is not None else _FakePool()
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

        b_kw = dict(brain_kwargs or {})
        if now_fn is not None:
            b_kw.setdefault("now_fn", now_fn)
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
        h_kw = dict(hub_kwargs or {})
        if now_fn is not None:
            h_kw.setdefault("time_fn", now_fn)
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

    def reserve_extraction_slot(self) -> None:
        with self._extraction_cond:
            self._pending_extractions += 1

    def release_extraction_slot(self) -> None:
        with self._extraction_cond:
            if self._pending_extractions > 0:
                self._pending_extractions -= 1
            if self._pending_extractions == 0:
                self._extraction_cond.notify_all()

    def wait_for_extractions(self, timeout: float = 3.0) -> bool:
        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._extraction_cond:
            while self._pending_extractions > 0:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    return False
                self._extraction_cond.wait(timeout=rem)
            return True

    def close(self) -> None:
        self.realtime_hub.close()
        self.wait_for_extractions(timeout=3.0)
        self.agent_brain.close()
        self.memory_consolidator.close()
        self.llm_client.close()
        self.memory_store.close()


def _drain_sub_events(sub: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        try:
            ev = sub.queue.get_nowait()
        except Exception:
            break
        if isinstance(ev, dict):
            items.append(ev)
    return items


class TestTask10PetBridge(unittest.TestCase):
    """AC01..AC12 cross-end deterministic contract verification."""

    def test_ac01_build_backups_and_hardlocks(self) -> None:
        # 1) Native .app bundle, Info.plist, arm64 binary & codesign identifier
        self.assertTrue(PET_APP_DIR.is_dir(), f"Missing built app bundle: {PET_APP_DIR}")
        plist_path = PET_APP_DIR / "Contents" / "Info.plist"
        bin_path = PET_APP_DIR / "Contents" / "MacOS" / "MeguminDesktopPet"
        self.assertTrue(plist_path.is_file(), f"Missing Info.plist: {plist_path}")
        self.assertTrue(bin_path.is_file(), f"Missing Mach-O binary: {bin_path}")

        pl = plistlib.loads(plist_path.read_bytes())
        self.assertEqual(pl.get("CFBundleIdentifier"), "com.megumin.desktop-pet")
        self.assertIs(pl.get("LSUIElement"), True)
        for tcc_key in (
            "NSCalendarsFullAccessUsageDescription",
            "NSRemindersFullAccessUsageDescription",
            "NSScreenCaptureUsageDescription",
        ):
            val = pl.get(tcc_key)
            self.assertIsInstance(val, str, f"Missing TCC key {tcc_key}")
            assert isinstance(val, str)
            self.assertGreaterEqual(len(val.strip()), 8, f"TCC key too short: {tcc_key}")
        ats = pl.get("NSAppTransportSecurity")
        self.assertIsInstance(ats, dict, "Missing NSAppTransportSecurity dict")
        assert isinstance(ats, dict)
        self.assertIs(ats.get("NSAllowsLocalNetworking"), True)

        file_res = subprocess.run(["file", str(bin_path)], text=True, capture_output=True, timeout=15)
        self.assertEqual(file_res.returncode, 0, file_res.stderr)
        self.assertIn("arm64", file_res.stdout, f"Expected arm64 binary, got: {file_res.stdout}")

        cs_res = subprocess.run(
            ["codesign", "-dv", "--verbose=2", str(PET_APP_DIR)],
            text=True,
            capture_output=True,
            timeout=15,
        )
        cs_out = cs_res.stdout + "\n" + cs_res.stderr
        self.assertEqual(cs_res.returncode, 0, cs_out)
        self.assertIn("Identifier=com.megumin.desktop-pet", cs_out, cs_out)

        # 2) task10_baseline/ 0o444 .bak manifest (zero .py suffix) + pre_task10 DB hot backups
        mpath = TASK10_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing task10_baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 6)
        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            bname = str(meta["backup_file"])
            self.assertTrue(bname.endswith(".bak"), bname)
            self.assertFalse(bname.endswith(".py"), bname)
            bak = TASK10_BASELINE_DIR / bname
            self.assertTrue(bak.is_file(), f"Missing backup: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, str(bak))
            raw = bak.read_bytes()
            self.assertEqual(len(raw), int(meta["bytes"]), rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], rel)

        self.assertEqual(list(BACKUPS_DIR.rglob("*.py")), [], "Unexpected .py under data/backups/")
        for snap_path, exp_tables in (
            (PRE_TASK10_MEM_BAK, EXPECTED_4_MAIN_TABLES),
            (PRE_TASK10_LTM_BAK, EXPECTED_7_LTM_TABLES),
        ):
            self.assertTrue(snap_path.is_file(), f"Missing DB snapshot: {snap_path}")
            self.assertEqual(stat.S_IMODE(snap_path.stat().st_mode), 0o444)
            _, counts = _sqlite_tables_and_hash(snap_path)
            self.assertEqual(set(counts.keys()), exp_tables)

        # 3) All 100 readonly anchors loaded directly from doc/task10/tasks.md T10_00_GATE
        anchors = _load_100_anchors_from_tasks_md()
        self.assertEqual(len(anchors), 100)
        current = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").current
        for rel, exp_sha in current(10, anchors).items():
            fp = WORKSPACE / rel
            self.assertTrue(fp.is_file(), f"Missing anchor: {rel}")
            self.assertEqual(_sha256_file(fp), exp_sha, f"Anchor altered: {rel}")

        # 4) Exact 14 test_*.py files & AST stdlib whitelist across all STUDIO.rglob("*.py")
        test_star = sorted(p.name for p in TESTS_DIR.glob("test_*.py"))
        self.assertEqual(len(test_star), 14, test_star)
        self.assertNotIn("suite_task10_pet_bridge.py", test_star)

        strict_local = {
            "Megumin_Live2D_Studio", "server", "llm_client",
            "memory_store", "rag_retriever", "build_knowledge",
        } | {p.stem for p in TESTS_DIR.glob("*.py")}
        bad_imports: list[tuple[str, str]] = []
        for py in sorted(STUDIO.rglob("*.py")):
            if "__pycache__" in py.parts:
                continue
            py_compile.compile(str(py), doraise=True)
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                else:
                    names = []
                for name in names:
                    top = name.split(".")[0]
                    if top not in sys.stdlib_module_names and top not in strict_local:
                        bad_imports.append((str(py), name))
        self.assertEqual(bad_imports, [], f"AST import whitelist violations: {bad_imports}")

        # 5) 3-DB exact table counts 4/7/4 in TemporaryDirectory
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s))
            try:
                _, c_m = _sqlite_tables_and_hash(app.db_path)
                _, c_l = _sqlite_tables_and_hash(app.ltm_path)
                _, c_a = _sqlite_tables_and_hash(app.agent_path)
                self.assertEqual(set(c_m.keys()), EXPECTED_4_MAIN_TABLES)
                self.assertEqual(set(c_l.keys()), EXPECTED_7_LTM_TABLES)
                self.assertEqual(set(c_a.keys()), EXPECTED_4_AGENT_TABLES)
            finally:
                app.close()

        # 6) Exact 8 js/*.js + bare jsc -m + 0 forbidden tokens + $() closure + 48 enum keys
        js_files = tuple(sorted(p.name for p in JS_DIR.glob("*.js")))
        self.assertEqual(js_files, EXPECTED_8_JS_MODULES)
        for mod_name in EXPECTED_8_JS_MODULES:
            r = subprocess.run([JSC_BIN, "-m", str(JS_DIR / mod_name)], text=True, capture_output=True, timeout=20)
            self.assertEqual(r.returncode, 0, f"jsc -m failed on {mod_name}: {r.stdout}\n{r.stderr}")

        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        for target in [STUDIO / "index.html", *(JS_DIR / m for m in EXPECTED_8_JS_MODULES)]:
            m_bad = FORBIDDEN_HTML_SINK_RE.search(target.read_text(encoding="utf-8"))
            self.assertIsNone(m_bad, f"Forbidden DOM/eval token in {target.name}: {m_bad}")

        m_mod = re.search(r'<script type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(m_mod)
        assert m_mod is not None
        r_syn = subprocess.run([JSC_BIN, "-e", f"checkModuleSyntax({json.dumps(m_mod.group(1))});"], text=True, capture_output=True, timeout=20)
        self.assertEqual(r_syn.returncode, 0, f"index.html module syntax error: {r_syn.stderr}")

        static_ids = set(re.findall(r'\bid="([^"]+)"', html))
        ref_ids = set(re.findall(r"\$\(\s*['\"]([^'\"]+)['\"]\s*\)", html))
        self.assertEqual(sorted(ref_ids - static_ids), [], "Unclosed $('...') IDs in index.html")

        m_lit = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(m_lit)
        assert m_lit is not None
        enum_keys = re.findall(r"^\s{2}([A-Za-z_][A-Za-z0-9_]*)\s*:", m_lit.group(1), re.M)
        self.assertEqual(len(enum_keys), 48, f"Expected 48 enumerable keys, got {len(enum_keys)}")
        self.assertEqual(len(set(enum_keys)), 48, "Duplicate enumerable keys in __MEGUMIN_STUDIO__")

        # 7) realtime_hub.py < 800 lines & live2d-stage.js preserveDrawingBuffer: false
        hub_lines = len((STUDIO / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(hub_lines, 800, f"realtime_hub.py must stay < 800 lines, got {hub_lines}")
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("preserveDrawingBuffer: false", stage_src)
        self.assertNotIn("preserveDrawingBuffer: true", stage_src)

        # 8) /data/* and /.env* return HTTP 404
        srv_stub = types.SimpleNamespace()
        for target in (
            "/.env",
            "/.env.example",
            "/data/memory.sqlite3",
            "/data/memory_ltm.sqlite3",
            "/data/agent_state.sqlite3",
            "/data/backups/task10_baseline/manifest.sha256.json",
            "/data/backups/task10_baseline/server.py.bak",
            "/data/backups/memory.sqlite3.pre_task10.bak",
            "/data/backups/memory_ltm.sqlite3.pre_task10.bak",
            "/%64ata/memory.sqlite3",
            "/js/../data/agent_state.sqlite3",
            "/js/../.env",
        ):
            st, _, _ = _invoke_handler(srv_stub, "GET", target)
            self.assertEqual(st, 404, f"Expected 404 for {target}, got {st}")

        print(f"T10_AC01_BUILD_AND_HARDLOCKS_OK {sys.version.split()[0]}", flush=True)

    def test_ac02_pet_mode_view_hooks_and_hit_zones(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")

        # CSS transparency, display:block anti-squash, hidden chrome, pointer-events:none
        self.assertIn("html.pet-mode", css)
        self.assertRegex(css, r"html\.pet-mode\s+\.studio-app\s*\{[^}]*display:\s*block\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[^}]*background:\s*transparent\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[^}]*backdrop-filter:\s*none")
        self.assertRegex(css, r"html\.pet-mode\s+#stage-canvas\s*\{[^}]*pointer-events:\s*none\s*!important")
        for sel in (".topbar", ".studio-panel", ".hud-top-left", ".hud-top-right", ".hud-bottom-left", ".hud-bottom-right", "#stageSubtitleBar", "#actionDrawer", "#toast"):
            self.assertIn(f"html.pet-mode {sel}", css)
        self.assertRegex(css, r"html:not\(\.pet-mode\)\s+#petOverlayRoot\s*\{[^}]*display:\s*none")

        # HTML ?mode=pet activation, client_id=pet-main, capture blockers, followPointer=false, cameraMode='full'
        self.assertIn("pet-main", html)
        self.assertIn("pet-mode", html)
        self.assertIn("stage.followPointer = false", html)
        self.assertIn("capture: true", html)
        for ev_name in ("wheel", "pointerdown", "dblclick"):
            self.assertIn(ev_name, html)
        self.assertIn("'full'", html)

        # Exact 23 static #(pet|btnPet)* IDs
        all_ids = re.findall(r'\bid="((?:pet|btnPet)[A-Za-z0-9_]*)"', html)
        self.assertEqual(len(all_ids), 23, f"Expected 23 #pet/#btnPet IDs, got {sorted(all_ids)}")
        self.assertEqual(set(all_ids), set(EXPECTED_23_PET_STATIC_IDS))

        # 48 enum keys + 14 frozen non-enum hooks in Object.defineProperties
        m_lit = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        assert m_lit is not None
        self.assertEqual(len(re.findall(r"^\s{2}([A-Za-z_][A-Za-z0-9_]*)\s*:", m_lit.group(1), re.M)), 48)
        m_dp = re.search(r"Object\.defineProperties\(\s*window\.__MEGUMIN_STUDIO__\s*,([\s\S]*?)\n\}\);", html)
        self.assertIsNotNone(m_dp)
        assert m_dp is not None
        dp_block = m_dp.group(1)
        for hk in EXPECTED_14_FROZEN_HOOKS:
            self.assertIn(f"{hk}:", dp_block, f"Missing non-enumerable hook: {hk}")

        # Execute real resolvePetHitZoneUI & registerPetInteractionHookUI in jsc
        fn_emit = _extract_js_function(html, "emitPetInteractionHooks")
        fn_reg = _extract_js_function(html, "registerPetInteractionHookUI")
        fn_res = _extract_js_function(html, "resolvePetHitZoneUI")
        probe = f"""
        const PET_MASK_COLS = 96, PET_MASK_ROWS = 144;
        const petPackedBuffer = new Uint8Array(Math.ceil((96 * 144) / 8));
        const window = {{ innerWidth: 400, innerHeight: 600 }};
        const isPetMode = false;
        let stage = {{ model: null }};
        const posted = [];
        function postPetBridgeMessage(p) {{ posted.push(p); return true; }}
        function postNative(type, p) {{ posted.push({{ type, ...p }}); return true; }}
        function computePetAlphaMaskUI() {{}}
        function collectNormalizedPetUiRects() {{
          return [
            {{ id: 'petBubbleCard', x: 0.05, y: 0.02, w: 0.2, h: 0.1 }},
            {{ id: 'petMiniInputBar', x: 0.1, y: 0.88, w: 0.8, h: 0.1 }},
          ];
        }}
        const petViewState = {{
          lastMaskHash: 1, lastNonZeroCount: 0, lastCharacterBounds: null,
          interactionHooks: [],
        }};
        {fn_emit}
        {fn_reg}
        {fn_res}
        const noModel = resolvePetHitZoneUI(0.5, 0.5, {{ emitHook: false }});
        stage = {{ model: {{}} }};
        petPackedBuffer.fill(0xff);
        petViewState.lastNonZeroCount = 96 * 144;
        petViewState.lastCharacterBounds = {{ minX: 0.25, minY: 0.10, maxX: 0.75, maxY: 0.90 }};
        const bubble = resolvePetHitZoneUI(0.1, 0.05, {{ emitHook: false }});
        const input = resolvePetHitZoneUI(0.5, 0.92, {{ emitHook: false }});
        const hat = resolvePetHitZoneUI(0.5, 0.12, {{ emitHook: false }});
        const face = resolvePetHitZoneUI(0.5, 0.26, {{ emitHook: false }});
        const head = resolvePetHitZoneUI(0.7, 0.22, {{ emitHook: false }});
        const body = resolvePetHitZoneUI(0.5, 0.50, {{ emitHook: false }});
        const cape = resolvePetHitZoneUI(0.7, 0.50, {{ emitHook: false }});
        const legs = resolvePetHitZoneUI(0.5, 0.78, {{ emitHook: false }});
        const clientPx = resolvePetHitZoneUI(200, 300, {{ space: 'client', emitHook: false, detail: true }});
        const outOfBounds = resolvePetHitZoneUI(-0.1, 0.5, {{ emitHook: false }});
        const seenAll = [], seenClick = [];
        const unAll = registerPetInteractionHookUI((e) => seenAll.push(e.zone));
        const unClick = registerPetInteractionHookUI('zone_click', (e) => seenClick.push(e.zone));
        resolvePetHitZoneUI(0.5, 0.5, {{ eventType: 'zone_hover' }});
        resolvePetHitZoneUI(0.5, 0.5, {{ eventType: 'zone_click' }});
        unClick();
        resolvePetHitZoneUI(0.5, 0.5, {{ eventType: 'zone_click' }});
        unAll();
        resolvePetHitZoneUI(0.5, 0.5, {{ eventType: 'zone_click' }});
        print(JSON.stringify({{
          noModel, bubble, input, hat, face, head, body, cape, legs,
          clientPx, outOfBounds, seenAll, seenClick, postedTypes: posted.map(p => p.type)
        }}));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["noModel"], "none")
        self.assertEqual(res["bubble"], "ui_bubble")
        self.assertEqual(res["input"], "ui_input")
        self.assertEqual(res["hat"], "hat")
        self.assertEqual(res["face"], "face")
        self.assertEqual(res["head"], "head")
        self.assertEqual(res["body"], "body")
        self.assertEqual(res["cape"], "cape")
        self.assertEqual(res["legs"], "legs")
        self.assertEqual(res["clientPx"], {"hit": True, "zone": "body", "normX": 0.5, "normY": 0.5})
        self.assertEqual(res["outOfBounds"], "none")
        self.assertEqual(res["seenAll"], ["body", "body", "body"])
        self.assertEqual(res["seenClick"], ["body"])
        self.assertEqual(res["postedTypes"], ["petPointerHook", "petPointerHook", "petPointerHook"])

    def test_ac04_zero_readback_alpha_mask_and_ime_guard(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")

        # Zero readPixels calls
        self.assertNotIn("readPixels", html)
        self.assertNotIn("readPixels", stage_src)
        self.assertIn("preserveDrawingBuffer: false", stage_src)

        # IME guard & 12Hz/4Hz/0Hz throttle & no blur auto-close
        self.assertIn("e.isComposing || e.keyCode === 229", html)
        self.assertRegex(html, r"isPetAnimationActiveNow\(\)\s*\?\s*83\s*:\s*250")
        self.assertIn("document.hidden", html)
        self.assertNotRegex(html, r"petMiniTextarea[\s\S]{0,400}addEventListener\(\s*['\"]blur['\"]")
        self.assertNotRegex(html, r"window\.addEventListener\(\s*['\"]blur['\"][\s\S]{0,200}setPetMiniInputVisible")

        # Execute real packDilatedHitGrid, packDilatedAlphaBitmask, fillCenterCapsuleFallbackBitmask,
        # foldUiRectsIntoFnv1a, collectNormalizedPetUiRects, and MeguminLive2DStage.prototype.rasterizeModelHitGrid
        fn_alpha = _extract_js_function(html, "packDilatedAlphaBitmask")
        fn_hit = _extract_js_function(html, "packDilatedHitGrid")
        fn_cap = _extract_js_function(html, "fillCenterCapsuleFallbackBitmask")
        fn_rect = _extract_js_function(html, "collectNormalizedPetUiRects")
        fn_fold = _extract_js_function(html, "foldUiRectsIntoFnv1a")
        stage_url = (JS_DIR / "live2d-stage.js").resolve().as_posix()
        probe = f"""
        import {{ MeguminLive2DStage }} from {json.dumps(stage_url)};
        const PET_MASK_COLS = 96, PET_MASK_ROWS = 144, PET_MASK_TOTAL = 96 * 144;
        const PET_MASK_BYTE_LENGTH = 1728, PET_ALPHA_THRESHOLD = 18;
        const PET_UI_RECT_IDS = ['petBubbleCard', 'petMiniInputBar', 'petL2ConfirmBar'];
        const petRawHitBuffer = new Uint8Array(PET_MASK_TOTAL);
        const petPackedBuffer = new Uint8Array(PET_MASK_BYTE_LENGTH);
        const window = {{ innerWidth: 400, innerHeight: 600 }};
        const fakeEls = {{
          petBubbleCard: {{ classList: {{ contains: () => false }}, getBoundingClientRect: () => ({{ left: 40, top: 60, width: 200, height: 60 }}) }},
          petMiniInputBar: {{ classList: {{ contains: () => true }}, getBoundingClientRect: () => ({{ left: 0, top: 0, width: 100, height: 40 }}) }},
          petL2ConfirmBar: null,
        }};
        const document = {{ getElementById: (id) => fakeEls[id] || null }};
        {fn_alpha}
        {fn_hit}
        {fn_cap}
        {fn_rect}
        {fn_fold}

        // Single center pixel -> 3x3 8-neighborhood dilation yields exactly 9 bits
        const raw = new Uint8Array(PET_MASK_TOTAL);
        raw[72 * 96 + 48] = 1;
        const rHit = packDilatedHitGrid(raw, 96, 144);

        // Single RGBA pixel with alpha=18 -> 9 bits; alpha=17 -> 0 bits
        const rgba = new Uint8Array(PET_MASK_TOTAL * 4);
        rgba[(72 * 96 + 48) * 4 + 3] = 18;
        const rAlpha = packDilatedAlphaBitmask(rgba, 96, 144, 18);
        rgba[(72 * 96 + 48) * 4 + 3] = 17;
        const rBelow = packDilatedAlphaBitmask(rgba, 96, 144, 18);

        // Capsule fallback
        const rCap = fillCenterCapsuleFallbackBitmask(96, 144);

        // uiRects normalized [0,1] top-left + FNV-1a dedup
        const rects = collectNormalizedPetUiRects();
        const h1 = foldUiRectsIntoFnv1a(rHit.hash, rects);
        const h2 = foldUiRectsIntoFnv1a(rHit.hash, rects);
        const h3 = foldUiRectsIntoFnv1a(rHit.hash, [{{ id: 'petBubbleCard', x: 0.2, y: 0.1, w: 0.5, h: 0.1 }}]);

        // Live2DStage.rasterizeModelHitGrid zero-readback projection
        const fakeStage = Object.create(MeguminLive2DStage.prototype);
        fakeStage.framing = 'full';
        fakeStage._cameraMode = 'full';
        fakeStage._minYDefault = -1798.0;
        fakeStage._getViewportSize = () => ({{ w: 400, h: 600 }});
        fakeStage.model = {{
          visible: true, alpha: 1.0, x: 0, y: 0, scale: {{ x: 1, y: 1 }},
          internalModel: {{
            coreModel: {{
              _model: {{
                canvasinfo: {{ PixelsPerUnit: 1, CanvasOriginX: 200, CanvasOriginY: 300 }},
                drawables: {{
                  count: 1,
                  opacities: new Float32Array([1.0]),
                  dynamicFlags: new Uint8Array([1]),
                  vertexPositions: [new Float32Array([-50, -50, 50, -50, 0, 80])],
                  indices: [new Uint16Array([0, 1, 2])],
                }},
              }},
            }},
          }},
        }};
        const grid = new Uint8Array(PET_MASK_TOTAL);
        const rast = fakeStage.rasterizeModelHitGrid(grid, 96, 144);
        const centerBit = grid[Math.floor(300 / 600 * 144) * 96 + Math.floor(200 / 400 * 96)];
        const cornerBit = grid[0];

        fakeStage.model = null;
        const rastEmpty = fakeStage.rasterizeModelHitGrid(new Uint8Array(PET_MASK_TOTAL), 96, 144);

        print(JSON.stringify({{
          hitByteLen: rHit.byteLength, hitCount: rHit.nonZeroCount, hitHash: rHit.hash,
          alphaCount: rAlpha.nonZeroCount, alphaHash: rAlpha.hash, belowCount: rBelow.nonZeroCount,
          capByteLen: rCap.byteLength, capCount: rCap.nonZeroCount,
          rects, h1, h2, h3,
          rastFilled: rast.filledCount, centerBit, cornerBit, rastEmptyFilled: rastEmpty.filledCount,
        }}));
        """
        res = _run_jsc(probe, module=True)
        self.assertEqual(res["hitByteLen"], 1728)
        self.assertEqual(res["hitCount"], 9)
        self.assertEqual(res["alphaCount"], 9)
        self.assertEqual(res["hitHash"], res["alphaHash"])
        self.assertEqual(res["belowCount"], 0)
        self.assertEqual(res["capByteLen"], 1728)
        self.assertGreater(res["capCount"], 1000)
        self.assertEqual(res["rects"], [{"id": "petBubbleCard", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.1}])
        self.assertEqual(res["h1"], res["h2"])
        self.assertNotEqual(res["h1"], res["h3"])
        self.assertGreater(res["rastFilled"], 20)
        self.assertEqual(res["centerBit"], 1)
        self.assertEqual(res["cornerBit"], 0)
        self.assertEqual(res["rastEmptyFilled"], 0)

    def test_ac05_attachments_stage_chat_cap_l2_cas_and_bubble(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        dc_src = (JS_DIR / "dialogue-controller.js").read_text(encoding="utf-8")

        # #petOverlayRoot has zero <a> tags; showPetBubbleSpokenText never renders citations
        m_ov = re.search(r'<div\b[^>]*\bid="petOverlayRoot"[\s\S]*?(?=\s*</main>)', html)
        self.assertIsNotNone(m_ov)
        assert m_ov is not None
        self.assertNotRegex(m_ov.group(0), r"<a[\s>]")
        fn_show = _extract_js_function(html, "showPetBubbleSpokenText")
        self.assertNotIn("citations", fn_show)
        self.assertIn("textContent", fn_show)

        # awaiting_confirmation skips handleFallbackTurn
        self.assertRegex(dc_src, r"awaiting_confirmation[\s\S]{0,200}return")

        # applyMenuAction accepts both globalMuted and global_muted (T10-02 fix #4.2) + .catch
        m_menu = re.search(r"action\s*===\s*['\"]setFocusMute['\"][\s\S]{0,600}else if\s*\(\s*action", html)
        self.assertIsNotNone(m_menu)
        assert m_menu is not None
        self.assertIn("globalMuted", m_menu.group(0))
        self.assertIn("global_muted", m_menu.group(0))
        self.assertIn(".catch(", m_menu.group(0))

        with tempfile.TemporaryDirectory() as td_s:
            td = pathlib.Path(td_s)
            app = _IsolatedApp(td)
            try:
                before_files = set(td.rglob("*"))
                # Valid PNG / JPEG / WebP stage
                for mime, raw in (
                    ("image/png", _make_minimal_png_bytes()),
                    ("image/jpeg", _make_minimal_jpeg_bytes()),
                    ("image/webp", _make_minimal_webp_bytes()),
                ):
                    st, body = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {
                            "client_id": "pet-main",
                            "source": "region_capture",
                            "mime_type": mime,
                            "data_b64": base64.b64encode(raw).decode("ascii"),
                            "width": 2,
                            "height": 2,
                        },
                    )
                    self.assertEqual(st, 200, (mime, body))
                    self.assertTrue(body["ok"])
                    self.assertTrue(body["attachment_id"].startswith("att_"))
                    self.assertEqual(body["expires_in_s"], 120)

                # Bad magic -> 400 INVALID_IMAGE_MAGIC; bad base64 -> 400; too short -> 400
                st_m, b_m = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    {"source": "paste", "mime_type": "image/png", "data_b64": base64.b64encode(b"NOT_A_PNG_1234567890").decode()},
                )
                self.assertEqual((st_m, b_m.get("error_code")), (400, "INVALID_IMAGE_MAGIC"))
                st_b, b_b = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    {"source": "paste", "mime_type": "image/png", "data_b64": "!!!not-base64!!!"},
                )
                self.assertEqual((st_b, b_b.get("error_code")), (400, "INVALID_BASE64"))
                st_s, b_s = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    {"source": "paste", "mime_type": "image/png", "data_b64": base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()},
                )
                self.assertEqual((st_s, b_s.get("error_code")), (400, "INVALID_IMAGE_DATA"))

                # Oversize decoded (> 6 MiB = 6,291,456 B, still < 12 MiB HTTP body) -> 413 PAYLOAD_TOO_LARGE
                oversize_b64 = base64.b64encode(_make_minimal_png_bytes() + (b"\x00" * (6 * 1024 * 1024))).decode("ascii")
                st_od, b_od = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    {"source": "paste", "mime_type": "image/png", "data_b64": oversize_b64},
                )
                self.assertEqual((st_od, b_od.get("error_code")), (413, "PAYLOAD_TOO_LARGE"))

                # Oversize HTTP body (> 12MB) via Content-Length -> 413 PAYLOAD_TOO_LARGE
                st_oh, b_oh = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    raw_body=b"{}",
                    headers={"Content-Length": str(12 * 1024 * 1024 + 1)},
                )
                self.assertEqual((st_oh, b_oh.get("error_code")), (413, "PAYLOAD_TOO_LARGE"))

                # Zero disk residual from staging images
                after_files = set(td.rglob("*"))
                new_non_db = [p for p in (after_files - before_files) if not p.name.endswith(("-wal", "-shm"))]
                self.assertEqual(new_non_db, [], f"Unexpected disk files from staging: {new_non_db}")

                # POST /api/chat/stream 65536B hard lock -> 400 INVALID_REQUEST
                big_chat = b'{"message":"' + (b"a" * 65530) + b'"}'
                self.assertGreater(len(big_chat), 65536)
                st_c, b_c = _invoke_json(app, "POST", "/api/chat/stream", raw_body=big_chat)
                self.assertEqual((st_c, b_c.get("error_code")), (400, "INVALID_REQUEST"))

                # Concurrent L2 confirm CAS single-execution
                ok_l2, card = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro",
                    {"op": "create", "kind": "countdown", "duration_sec": 120, "title": "CAS测试"},
                    user_message="2分钟后提醒我",
                    model_profile="deepseek",
                    turn_epoch=1,
                    start_clear_epoch=0,
                    origin_client_id="pet-main",
                )
                self.assertTrue(ok_l2)
                cid = card["confirm_id"]
                barrier = threading.Barrier(4)
                results: list[tuple[int, dict[str, Any]]] = []
                res_lock = threading.Lock()

                def _worker(client_id: str) -> None:
                    barrier.wait(timeout=5.0)
                    r = _invoke_json(app, "POST", "/api/tools/confirm", {"confirm_id": cid, "decision": "approve", "client_id": client_id})
                    with res_lock:
                        results.append(r)

                threads = [threading.Thread(target=_worker, args=(f"c-{i}",)) for i in range(4)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join(timeout=10.0)
                    self.assertFalse(th.is_alive())

                self.assertEqual(len(results), 4)
                self.assertTrue(all(st == 200 and b["ok"] for st, b in results), results)
                winners = [b for _, b in results if not b.get("idempotent_replay")]
                losers = [b for _, b in results if b.get("idempotent_replay")]
                self.assertEqual(len(winners), 1, results)
                self.assertEqual(len(losers), 3, results)
                self.assertTrue(winners[0]["executed"])
                self.assertEqual(app.agent_brain.list_timers_and_todos()["active_timers_count"], 1)
            finally:
                app.close()

    def test_ac07_status_sse_plan_a_and_dual_channel_tts_lease(self) -> None:
        clock = {"now": 1_800_000_000.0}
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s), now_fn=lambda: clock["now"])
            subs: list[Any] = []
            try:
                # 1) GET /api/status contract: studio == "ok"
                with unittest.mock.patch.object(server, "fetch_health", return_value={"ok": True, "loaded": True}):
                    st_s, b_s = _invoke_json(app, "GET", "/api/status")
                self.assertEqual(st_s, 200)
                self.assertEqual(b_s.get("studio"), "ok")

                # 2) Plan A SSE: pet-main-native (client_kind=studio) connects FIRST
                ok_n, sub_native, init_n = app.realtime_hub.subscribe("pet-main-native", "studio")
                self.assertTrue(ok_n)
                subs.append(sub_native)
                self.assertTrue(app.realtime_hub.has_online_pet_client(), "pet- prefix must keep has_online_pet_client() True")
                self.assertEqual(init_n[0]["type"], "snapshot")
                self.assertEqual(init_n[0]["payload"]["audio_lease"]["owner_client_id"], "pet-main-native")

                # Verify exact SSE wire format (id:, event:, data: envelope + flattened payload) & ping
                wire = app.realtime_hub.format_sse_frame(init_n[0]).decode("utf-8")
                self.assertIn("id: ", wire)
                self.assertIn("event: snapshot\n", wire)
                data_line = next(ln for ln in wire.splitlines() if ln.startswith("data: "))
                wire_obj = json.loads(data_line[len("data: "):])
                self.assertEqual(wire_obj["type"], "snapshot")
                self.assertIn("payload", wire_obj)
                self.assertIn("audio_lease", wire_obj)
                self.assertTrue(app.realtime_hub.format_sse_ping(clock["now"]).startswith(b": ping "))

                # Plan A cold-start release -> owner becomes ""
                st_r, b_r = _invoke_json(app, "POST", "/api/sync/lease", {"client_id": "pet-main-native", "action": "release"})
                self.assertEqual(st_r, 200)
                self.assertEqual(b_r["audio_lease"]["owner_client_id"], "")

                # pet-main connects -> becomes owner cleanly
                ok_p, sub_pet, init_p = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_p)
                subs.append(sub_pet)
                self.assertEqual(init_p[0]["payload"]["audio_lease"]["owner_client_id"], "pet-main")

                # studio-1 connects, acquires, then releases -> pet-main MUST beat pet-main-native!
                ok_s, sub_stu, _ = app.realtime_hub.subscribe("studio-1", "studio")
                self.assertTrue(ok_s)
                subs.append(sub_stu)
                _invoke_json(app, "POST", "/api/sync/lease", {"client_id": "studio-1", "client_kind": "studio", "action": "acquire"})
                st_sr, b_sr = _invoke_json(app, "POST", "/api/sync/lease", {"client_id": "studio-1", "action": "release"})
                self.assertEqual(st_sr, 200)
                self.assertEqual(b_sr["audio_lease"]["owner_client_id"], "pet-main")
                pet_epoch = int(b_sr["audio_lease"]["lease_epoch"])

                # proactive_utterance selects pet-main as audio_target_client_id
                st_pt, b_pt = _invoke_json(
                    app, "POST", "/api/proactive/trigger",
                    {"client_id": "pet-main", "event_type": "welcome_back", "screen_mode": "L2", "event_context": "回来啦", "is_fullscreen": False},
                )
                self.assertEqual(st_pt, 200)
                self.assertTrue(b_pt["accepted"])
                self.assertEqual(b_pt["audio_target_client_id"], "pet-main")

                # 3) Duplicate client_id eviction
                ok_p2, sub_pet2, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_p2)
                subs.append(sub_pet2)
                self.assertTrue(sub_pet.closed)
                self.assertEqual(sub_pet.evicted_reason, "reconnected_evicted")

                # 4) MAX_SSE_SUBSCRIBERS = 8 (9th rejected)
                for i in range(5):
                    ok_e, sub_e, _ = app.realtime_hub.subscribe(f"studio-extra-{i}", "studio")
                    self.assertTrue(ok_e, sub_e)
                    subs.append(sub_e)
                self.assertEqual(app.realtime_hub.subscriber_count, 8)
                ok_9, err_9, _ = app.realtime_hub.subscribe("studio-overflow", "studio")
                self.assertFalse(ok_9)
                self.assertEqual(err_9.get("error_code"), "MAX_SSE_SUBSCRIBERS")

                # 5) Dual-channel /api/synth/qwen* lease enforcement & stripping
                forwarded_stream: list[dict[str, Any]] = []
                forwarded_bin: list[dict[str, Any]] = []

                class _FakeStreamConn:
                    def __init__(self, *_a: Any, **_kw: Any) -> None:
                        self.sock = None

                    def request(self, _m: str, _p: str, body: bytes = b"", headers: Any = None) -> None:
                        forwarded_stream.append(json.loads(body.decode("utf-8")))

                    def getresponse(self) -> Any:
                        raw = b'{"ok":true,"done":true}\n'
                        return types.SimpleNamespace(
                            status=200,
                            getheader=lambda k, d="": "application/x-ndjson" if k.lower() == "content-type" else d,
                            read=lambda _n=None: b"" if getattr(self, "_done", False) else (setattr(self, "_done", True) or raw),
                            readline=lambda: b"" if getattr(self, "_done", False) else (setattr(self, "_done", True) or raw),
                            close=lambda: None,
                        )

                    def close(self) -> None:
                        pass

                class _FakeBinResp:
                    status = 200
                    headers = {"Content-Type": "audio/wav"}

                    def read(self) -> bytes:
                        return b"RIFF0000WAVEfmt "

                    def __enter__(self) -> "_FakeBinResp":
                        return self

                    def __exit__(self, *_a: Any) -> None:
                        pass

                def _fake_open(req: urllib.request.Request, timeout: float = 300) -> _FakeBinResp:
                    forwarded_bin.append(json.loads((req.data or b"{}").decode("utf-8")))
                    return _FakeBinResp()

                with unittest.mock.patch.object(http.client, "HTTPConnection", _FakeStreamConn), \
                     unittest.mock.patch.object(server.LOCAL_OPENER, "open", side_effect=_fake_open):
                    # Valid body lease -> forwarded & stripped on both endpoints
                    st_v1, _, _ = _invoke_handler(
                        app, "POST", "/api/synth/qwen/stream",
                        json_body={"text": "テスト", "client_id": "pet-main", "lease_epoch": pet_epoch},
                    )
                    self.assertEqual(st_v1, 200)
                    self.assertEqual(len(forwarded_stream), 1)
                    self.assertNotIn("client_id", forwarded_stream[0])
                    self.assertNotIn("lease_epoch", forwarded_stream[0])

                    st_v2, _, _ = _invoke_handler(
                        app, "POST", "/api/synth/qwen",
                        json_body={"text": "テスト", "client_id": "pet-main", "lease_epoch": pet_epoch},
                    )
                    self.assertEqual(st_v2, 200)
                    self.assertEqual(len(forwarded_bin), 1)
                    self.assertNotIn("client_id", forwarded_bin[0])
                    self.assertNotIn("lease_epoch", forwarded_bin[0])

                    # Unpreempted owner auto-renews past 45s TTL -> 200
                    clock["now"] += 60.0
                    st_v3, _, _ = _invoke_handler(
                        app, "POST", "/api/synth/qwen",
                        json_body={"text": "テスト"},
                        headers={"X-Megumin-Client-Id": "pet-main", "X-Megumin-Lease-Epoch": str(pet_epoch)},
                    )
                    self.assertEqual(st_v3, 200)

                    # Stale/other client via JSON body AND HTTP headers -> 409 AUDIO_LEASE_STALE (0 new forwards)
                    cnt_s, cnt_b = len(forwarded_stream), len(forwarded_bin)
                    for ep in ("/api/synth/qwen/stream", "/api/synth/qwen"):
                        st_409_body, b_409_body = _invoke_json(
                            app, "POST", ep,
                            {"text": "x", "client_id": "studio-1", "lease_epoch": pet_epoch},
                        )
                        self.assertEqual((st_409_body, b_409_body.get("error_code")), (409, "AUDIO_LEASE_STALE"))
                        self.assertTrue(b_409_body.get("preempted_by_other"))

                        st_409_hdr, b_409_hdr = _invoke_json(
                            app, "POST", ep,
                            {"text": "x"},
                            headers={"X-Megumin-Client-Id": "studio-1", "X-Megumin-Lease-Epoch": str(pet_epoch)},
                        )
                        self.assertEqual((st_409_hdr, b_409_hdr.get("error_code")), (409, "AUDIO_LEASE_STALE"))
                        self.assertTrue(b_409_hdr.get("preempted_by_other"))
                    self.assertEqual((len(forwarded_stream), len(forwarded_bin)), (cnt_s, cnt_b))
            finally:
                for s in subs:
                    app.realtime_hub.unsubscribe(s)
                app.close()

    def test_ac08_eventkit_sync_crud_timeouts_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s))
            sub_pet = None
            try:
                self.assertEqual(app.agent_brain._ek_full_timeout_s, 4.0)
                self.assertEqual(app.agent_brain._ek_not_det_timeout_s, 15.0)

                # 1) /api/bridge/eventkit/sync across 3 auth states -> 0 LTM writes, 0 epoch bump
                ltm_hash_0, _ = _sqlite_tables_and_hash(app.ltm_path)
                epoch_0 = app.memory_consolidator.get_memory_epoch()
                for auth in ("not_determined", "denied", "full_access"):
                    st, body = _invoke_json(
                        app, "POST", "/api/bridge/eventkit/sync",
                        {
                            "calendar_auth": auth,
                            "reminders_auth": auth,
                            "events": [{"eventkit_uid": "ek-1", "title": "魔法阵评审", "start_iso": "2026-12-16T10:00:00+08:00"}],
                            "reminders": [{"eventkit_uid": "ek-2", "title": "买法杖油", "due_iso": "2026-12-16T18:00:00+08:00"}],
                        },
                    )
                    self.assertEqual(st, 200, body)
                    self.assertEqual(body["events_cached"], 1)
                    self.assertEqual(body["reminders_cached"], 1)
                ltm_hash_1, _ = _sqlite_tables_and_hash(app.ltm_path)
                self.assertEqual(ltm_hash_0, ltm_hash_1, "eventkit/sync must NOT write memory_ltm.sqlite3")
                self.assertEqual(app.memory_consolidator.get_memory_epoch(), epoch_0)

                # 2) L2 manage_todo_calendar without approve -> 0 writes
                ok_l2, card = app.agent_brain.prepare_l2_confirmation(
                    "manage_todo_calendar",
                    {"op": "create", "kind": "reminder_item", "title": "提醒买红茶"},
                    user_message="提醒我买红茶",
                    model_profile="deepseek",
                    turn_epoch=1,
                    start_clear_epoch=0,
                    origin_client_id="pet-main",
                )
                self.assertTrue(ok_l2)
                self.assertEqual(len(app.agent_brain.list_timers_and_todos()["todos"]), 0)

                # 3) Online pet-main-native handles create -> update -> complete -> cancel(=delete)
                ok_sub, sub_pet, _ = app.realtime_hub.subscribe("pet-main-native", "studio")
                self.assertTrue(ok_sub)
                seen_ops: list[dict[str, Any]] = []

                def _run_l2_with_callback(confirm_id: str, ek_uid: str = "ek-rem-1") -> dict[str, Any]:
                    box: dict[str, Any] = {}
                    def _do_confirm() -> None:
                        _, b = _invoke_json(app, "POST", "/api/tools/confirm", {"confirm_id": confirm_id, "decision": "approve", "client_id": "pet-main"})
                        box["resp"] = b
                    th = threading.Thread(target=_do_confirm)
                    th.start()
                    try:
                        deadline = time.monotonic() + 3.0
                        while time.monotonic() < deadline:
                            for ev in _drain_sub_events(sub_pet):
                                if ev.get("type") == "eventkit_action_requested":
                                    p = ev["payload"]
                                    seen_ops.append(p)
                                    st_cb, b_cb = _invoke_json(
                                        app, "POST", "/api/bridge/eventkit/callback",
                                        {"bridge_req_id": p["bridge_req_id"], "ok": True, "eventkit_uid": ek_uid, "item": {"title": p["title"]}, "error": ""},
                                    )
                                    self.assertEqual((st_cb, b_cb.get("accepted")), (200, True))
                                    break
                            else:
                                time.sleep(0.01)
                                continue
                            break
                        else:
                            raise AssertionError("Timed out waiting for eventkit_action_requested")
                    finally:
                        th.join(timeout=10.0)
                        self.assertFalse(th.is_alive())
                    return box["resp"]

                def _read_loop(loop_id: str) -> sqlite3.Row | None:
                    with contextlib.closing(sqlite3.connect(f"file:{app.ltm_path}?mode=ro", uri=True)) as c:
                        c.row_factory = sqlite3.Row
                        return c.execute("SELECT * FROM memory_open_loops WHERE loop_id = ?", (loop_id,)).fetchone()

                r_create = _run_l2_with_callback(card["confirm_id"], "ek-rem-1")
                self.assertTrue(r_create["executed"])
                loop_id = r_create["tool_result"]["linked_loop_id"]
                self.assertTrue(loop_id.startswith("loop_ek_"))
                self.assertEqual(r_create["tool_result"]["sync_source"], "eventkit")
                self.assertEqual(_read_loop(loop_id)["status"], "open")

                # update
                _, c_upd = app.agent_brain.prepare_l2_confirmation(
                    "manage_todo_calendar",
                    {"op": "update", "kind": "reminder_item", "title": "提醒买大吉岭红茶", "eventkit_uid": "ek-rem-1"},
                    user_message="改成大吉岭红茶", model_profile="deepseek", turn_epoch=2, start_clear_epoch=0, origin_client_id="pet-main",
                )
                r_upd = _run_l2_with_callback(c_upd["confirm_id"], "ek-rem-1")
                self.assertTrue(r_upd["executed"])
                self.assertEqual(_read_loop(loop_id)["title"], "提醒买大吉岭红茶")

                # complete -> resolve_open_loop
                _, c_cmp = app.agent_brain.prepare_l2_confirmation(
                    "manage_todo_calendar",
                    {"op": "complete", "kind": "reminder_item", "title": "提醒买大吉岭红茶", "eventkit_uid": "ek-rem-1"},
                    user_message="买好了", model_profile="deepseek", turn_epoch=3, start_clear_epoch=0, origin_client_id="pet-main",
                )
                r_cmp = _run_l2_with_callback(c_cmp["confirm_id"], "ek-rem-1")
                self.assertTrue(r_cmp["executed"])
                self.assertEqual(_read_loop(loop_id)["status"], "completed")

                # cancel -> normalized to delete & delete_item removes loop
                _, c_del = app.agent_brain.prepare_l2_confirmation(
                    "manage_todo_calendar",
                    {"op": "cancel", "kind": "reminder_item", "title": "提醒买大吉岭红茶", "eventkit_uid": "ek-rem-1"},
                    user_message="删掉那个提醒", model_profile="deepseek", turn_epoch=4, start_clear_epoch=0, origin_client_id="pet-main",
                )
                r_del = _run_l2_with_callback(c_del["confirm_id"], "ek-rem-1")
                self.assertTrue(r_del["executed"])
                self.assertIsNone(_read_loop(loop_id))
                self.assertEqual([op["op"] for op in seen_ops], ["create", "update", "complete", "delete"])
                self.assertTrue(all(op["target"] == "reminders" for op in seen_ops))

                # 4) Dual timeout 4.0s (full_access) vs 15.0s (not_determined)
                waited: list[float | None] = []
                orig_wait = threading.Event.wait
                def _spy_wait(self_ev: threading.Event, timeout: float | None = None) -> bool:
                    waited.append(timeout)
                    return False if timeout in (4.0, 15.0) else orig_wait(self_ev, timeout)

                with unittest.mock.patch.object(threading.Event, "wait", _spy_wait):
                    _invoke_json(app, "POST", "/api/bridge/eventkit/sync", {"calendar_auth": "full_access", "reminders_auth": "full_access"})
                    app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "calendar_event", "title": "T4"})
                    _invoke_json(app, "POST", "/api/bridge/eventkit/sync", {"calendar_auth": "not_determined", "reminders_auth": "not_determined"})
                    app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "calendar_event", "title": "T15"})
                self.assertIn(4.0, waited)
                self.assertIn(15.0, waited)

                # 5) Denied & offline -> 0ms fallback to agent_todos
                _invoke_json(app, "POST", "/api/bridge/eventkit/sync", {"calendar_auth": "denied", "reminders_auth": "denied"})
                t0 = time.monotonic()
                st_d, b_d = app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "calendar_event", "title": "DeniedFallback"})
                self.assertLess(time.monotonic() - t0, 0.5)
                self.assertEqual((st_d, b_d["sync_source"], b_d["eventkit_rpc_attempted"], b_d["eventkit_fallback_to_local"]), (200, "studio", False, True))

                app.realtime_hub.unsubscribe(sub_pet)
                sub_pet = None
                _invoke_json(app, "POST", "/api/bridge/eventkit/sync", {"calendar_auth": "full_access", "reminders_auth": "full_access"})
                t1 = time.monotonic()
                st_o, b_o = app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "calendar_event", "title": "OfflineFallback"})
                self.assertLess(time.monotonic() - t1, 0.5)
                self.assertEqual((st_o, b_o["sync_source"], b_o["eventkit_rpc_attempted"], b_o["eventkit_fallback_to_local"]), (200, "studio", False, True))
            finally:
                if sub_pet is not None:
                    app.realtime_hub.unsubscribe(sub_pet)
                app.close()

    def test_ac09_screen_perception_frame_vision_and_redaction(self) -> None:
        clock = {"now": 1_800_000_000.0}
        with tempfile.TemporaryDirectory() as td_s:
            td = pathlib.Path(td_s)
            app = _IsolatedApp(td, now_fn=lambda: clock["now"])
            sub_pet = None
            try:
                before_files = set(td.rglob("*"))
                # 1) 3-frame ring buffer & TTL 300s & secret redaction
                secrets_blob = f"k1={FAKE_DS_KEY} k2={FAKE_GEMINI_KEY} Bearer {FAKE_BEARER_TOK} {FAKE_PEM_BLOCK} {FAKE_API_KV} ent={FAKE_HIGH_ENTROPY}"
                for i in range(4):
                    st, b = _invoke_json(
                        app, "POST", "/api/perception/screen",
                        {
                            "client_id": "pet-main",
                            "captured_at": clock["now"] + i,
                            "screen_mode": "L2",
                            "frontmost_app": {"bundle_id": "com.apple.Terminal", "app_name": "Terminal", "window_title": f"win-{i}", "category": "terminal", "is_fullscreen": False},
                            "frame_diff_score": 0.25,
                            "ocr_text": f"frame-{i} {secrets_blob}",
                            "ocr_char_count": 50,
                            "ocr_char_density": 0.1,
                        },
                    )
                    self.assertEqual(st, 200, b)
                    self.assertLessEqual(b["buffered_frames"], 3)

                latest = app.agent_brain.get_latest_screen_perception()
                self.assertIsNotNone(latest)
                assert latest is not None
                self.assertEqual(latest["frontmost_app"]["window_title"], "win-3")
                for tok in (FAKE_DS_KEY, FAKE_GEMINI_KEY, FAKE_BEARER_TOK, "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw", "T10FakeOpenAiKey99887766554433", FAKE_HIGH_ENTROPY):
                    self.assertNotIn(tok, latest["ocr_text"], f"Secret leaked in OCR snapshot: {tok[:8]}")

                clock["now"] += 301.0
                self.assertIsNone(app.agent_brain.get_latest_screen_perception())

                # 2) Unmatched screen_frame -> accepted:false, no_waiting_request
                png_b64 = base64.b64encode(_make_minimal_png_bytes()).decode("ascii")
                st_u, b_u = _invoke_json(
                    app, "POST", "/api/perception/screen_frame",
                    {"client_id": "pet-main", "request_id": "scr_unknown", "mime_type": "image/png", "data_b64": png_b64, "width": 2, "height": 2},
                )
                self.assertEqual((st_u, b_u.get("accepted"), b_u.get("reason")), (200, False, "no_waiting_request"))

                # 3) Offline & L0 -> 0ms skip (never wait 3.5s)
                cfg = app.agent_brain.get_config()
                keys = app.agent_brain.get_api_keys()
                t0 = time.monotonic()
                r_off = app.agent_brain._execute_read_screen_context(
                    {"need_visual": True, "question": "看屏"}, cfg=cfg, keys=keys, abort_event=None, now_ts=None, t0=t0
                )
                self.assertLess(time.monotonic() - t0, 0.4)
                self.assertEqual((r_off["visual_skipped"], r_off["skip_reason"]), (True, "no_online_pet"))

                ok_sub, sub_pet, _ = app.realtime_hub.subscribe("pet-main-native", "studio")
                self.assertTrue(ok_sub)
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L0"})
                t1 = time.monotonic()
                r_l0 = app.agent_brain._execute_read_screen_context(
                    {"need_visual": True, "question": "看屏"}, cfg=cfg, keys=keys, abort_event=None, now_ts=None, t0=t1
                )
                self.assertLess(time.monotonic() - t1, 0.4)
                self.assertEqual((r_l0["visual_skipped"], r_l0["skip_reason"]), (True, "screen_mode_l0"))

                # 4) A standalone L2 read must follow the selected model too.
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L2", "model_profile": "gemini_flash"})
                app.pool.sync_fn = lambda _rec: (200, {}, json.dumps({
                    "choices": [{"message": {"content": "画面显示一张红色魔导帽测试插画。"}}],
                }).encode())
                before = len(app.pool.sync_calls)
                _drain_sub_events(sub_pet)
                res_box: dict[str, Any] = {}
                def _call_read() -> None:
                    res_box["r"] = app.agent_brain._execute_read_screen_context(
                        {"need_visual": True, "question": "看看这个画面"}, cfg=cfg, keys=keys, abort_event=None, now_ts=None, t0=time.monotonic()
                    )
                th = threading.Thread(target=_call_read)
                th.start()
                try:
                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline:
                        for ev in _drain_sub_events(sub_pet):
                            if ev.get("type") == "screen_capture_requested":
                                req_id = ev["payload"]["request_id"]
                                self.assertEqual(ev["payload"]["timeout_ms"], 3500)
                                self.assertEqual(ev["payload"]["max_long_edge"], 1440)
                                st_f, b_f = _invoke_json(
                                    app, "POST", "/api/perception/screen_frame",
                                    {"client_id": "pet-main", "request_id": req_id, "mime_type": "image/png", "data_b64": png_b64, "width": 2, "height": 2},
                                )
                                self.assertEqual((st_f, b_f.get("accepted")), (200, True))
                                break
                        else:
                            time.sleep(0.01)
                            continue
                        break
                    else:
                        raise AssertionError("Timed out waiting for screen_capture_requested")
                finally:
                    th.join(timeout=10.0)
                    self.assertFalse(th.is_alive())

                self.assertIn("红色魔导帽", res_box["r"].get("visual_observation", ""))
                self.assertEqual(len(app.pool.sync_calls), before + 1)
                vc = app.pool.sync_calls[-1]
                self.assertEqual(vc["url"], app.llm_client.get_runtime_config("gemini_flash").endpoint)
                self.assertEqual(vc["headers"]["Authorization"], "Bearer " + FAKE_GEMINI_KEY)
                self.assertEqual(vc["payload"]["model"], "gemini-3.8-flash")
                self.assertEqual(vc["payload"]["reasoning_effort"], "low")
                self.assertNotIn("temperature", vc["payload"])
                self.assertNotIn("includeThoughts", vc["payload"])
                self.assertEqual(json.dumps(vc["payload"]).count(png_b64), 1)

                # 5) Zero disk screenshots
                new_files = [p for p in (set(td.rglob("*")) - before_files) if not p.name.endswith(("-wal", "-shm"))]
                self.assertEqual(new_files, [])
            finally:
                if sub_pet is not None:
                    app.realtime_hub.unsubscribe(sub_pet)
                app.close()

    def test_ac10_watch_tiers_fullscreen_policy_and_drop_on_busy(self) -> None:
        clock = {"now": 1_800_000_000.0}
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s), now_fn=lambda: clock["now"])
            ok_p, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
            self.assertTrue(ok_p)
            png_b64 = base64.b64encode(_make_minimal_png_bytes()).decode("ascii")

            def _stage(source: str) -> str:
                st, b = _invoke_json(
                    app, "POST", "/api/attachments/stage",
                    {"client_id": "pet-main", "source": source, "mime_type": "image/png", "data_b64": png_b64, "width": 2, "height": 2},
                )
                self.assertEqual(st, 200)
                return str(b["attachment_id"])

            try:
                # L0 rejects & discards screen_auto
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L0"})
                att_l0 = _stage("screen_auto")
                st, b = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "scene_switch", "screen_mode": "L2", "attachment_id": att_l0})
                self.assertEqual((st, b["accepted"], b["skip_reason"], b["discarded_attachment"]), (200, False, "screen_mode_l0", True))
                self.assertIsNone(app.agent_brain.staging_pool.get(att_l0))

                # L2 fullscreen defaults: video=silent_bubble, game=silent_bubble; configurable to allow_voice
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L2"})
                _, b_v = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "video"})
                _, b_g = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "game"})
                self.assertEqual((b_v["should_speak"], b_g["should_speak"]), (False, False))
                _invoke_json(app, "POST", "/api/sync/state", {"fullscreen_voice_policy": {"video": "allow_voice", "game_l2": "allow_voice"}})
                _, b_v2 = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "video"})
                _, b_g2 = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "game"})
                self.assertEqual((b_v2["should_speak"], b_g2["should_speak"]), (True, True))

                # L3 fullscreen defaults: game=allow_voice, video=silent_bubble; configurable flip
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L3", "fullscreen_voice_policy": {"video": "silent_bubble", "game_l2": "silent_bubble", "game_l3": "allow_voice"}})
                _, b_l3g = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "game"})
                _, b_l3v = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "video"})
                self.assertEqual((b_l3g["should_speak"], b_l3v["should_speak"]), (True, False))
                _invoke_json(app, "POST", "/api/sync/state", {"fullscreen_voice_policy": {"game_l3": "silent_bubble", "video": "allow_voice"}})
                _, b_l3g2 = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "game"})
                _, b_l3v2 = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "is_fullscreen": True, "frontmost_category": "video"})
                self.assertEqual((b_l3g2["should_speak"], b_l3v2["should_speak"]), (False, True))

                # 5 busy states -> Drop-on-Busy + discard screen_auto (preserve paste)
                paste_att = _stage("paste")
                def _assert_busy(label: str) -> None:
                    att = _stage("screen_auto")
                    st_b, b_b = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "visual_change", "attachment_id": att})
                    self.assertEqual((st_b, b_b.get("accepted"), b_b.get("skip_reason"), b_b.get("discarded_attachment")), (200, False, "busy", True), label)
                    self.assertIsNone(app.agent_brain.staging_pool.get(att), label)

                # (1) chat_lock
                with app.chat_lock:
                    _assert_busy("chat_lock")

                # (2) audio_playing
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "audio_playing": True})
                _assert_busy("audio_playing")
                clock["now"] += 20.0

                # (3) pending_l2_confirm
                _, card = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro", {"op": "create", "duration_sec": 60, "title": "B"},
                    user_message="t", model_profile="deepseek", turn_epoch=1, start_clear_epoch=0, origin_client_id="pet-main",
                )
                _assert_busy("pending_l2_confirm")
                app.agent_brain.decide_l2_confirmation(card["confirm_id"], "reject", client_id="pet-main")

                # (4) user_typing
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "user_typing": True})
                _assert_busy("user_typing")
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "user_typing": False})

                # (5) < 12s quiet period after P0 turn
                h = app.realtime_hub.begin_p0_turn(client_id="pet-main")
                app.realtime_hub.end_p0_turn(h, completed=True)
                clock["now"] += 11.0
                _assert_busy("quiet_period_11s")

                # User paste attachment untouched
                self.assertIsNotNone(app.agent_brain.staging_pool.get(paste_att))

                # Past 12s quiet period -> accepted again
                clock["now"] += 2.0
                st_ok, b_ok = _invoke_json(app, "POST", "/api/proactive/trigger", {"event_type": "scene_switch"})
                self.assertEqual((st_ok, b_ok.get("accepted")), (200, True))
            finally:
                app.realtime_hub.unsubscribe(sub_pet)
                app.close()

    def test_ac11_five_events_ttl_stitching_and_frontend_fade(self) -> None:
        clock = {"now": 1_800_000_000.0}
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s), now_fn=lambda: clock["now"])
            ok_p, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
            self.assertTrue(ok_p)
            try:
                _, c_m0 = _sqlite_tables_and_hash(app.db_path)
                _, c_l0 = _sqlite_tables_and_hash(app.ltm_path)
                uids: list[str] = []
                for ev_type in FROZEN_5_PROACTIVE_EVENTS:
                    st, b = _invoke_json(
                        app, "POST", "/api/proactive/trigger",
                        {"client_id": "pet-main", "event_type": ev_type, "screen_mode": "L2", "event_context": f"ctx-{ev_type}", "is_fullscreen": False},
                    )
                    self.assertEqual((st, b.get("accepted")), (200, True), (ev_type, b))
                    uids.append(str(b["utterance_id"]))

                # L2 must deliver the staged image exactly once to the active vision-capable profile.
                png_b64 = base64.b64encode(_make_minimal_png_bytes()).decode("ascii")
                _, stg = _invoke_json(app, "POST", "/api/attachments/stage", {"source": "screen_auto", "mime_type": "image/png", "data_b64": png_b64, "width": 2, "height": 2})
                vis_before = len(app.pool.sync_calls)
                st_v, b_v = _invoke_json(
                    app, "POST", "/api/proactive/trigger",
                    {"client_id": "pet-main", "event_type": "visual_change", "screen_mode": "L2", "attachment_id": stg["attachment_id"], "is_fullscreen": False},
                )
                self.assertEqual((st_v, b_v.get("accepted")), (200, True))
                self.assertEqual(len(app.pool.sync_calls), vis_before + 1)
                visual_call = app.pool.sync_calls[-1]
                self.assertEqual(visual_call["url"], "https://api.deepseek.com/v1/chat/completions")
                self.assertEqual(visual_call["payload"]["model"], "deepseek-flash")
                parts = visual_call["payload"]["messages"][-1]["content"]
                self.assertEqual([p["image_url"] for p in parts if p["type"] == "image_url"],
                                 [{"url": "data:image/png;base64," + png_b64}])
                self.assertNotIn(png_b64, json.dumps(b_v))
                self.assertIsNone(app.agent_brain.staging_pool.get(stg["attachment_id"]))

                # Unanswered past TTL 120s -> 0 rows added to dialogue_turns & memory_turn_archive
                clock["now"] += 121.0
                for uid in uids:
                    self.assertIsNone(app.realtime_hub.peek_proactive_context(uid))
                _, c_m1 = _sqlite_tables_and_hash(app.db_path)
                _, c_l1 = _sqlite_tables_and_hash(app.ltm_path)
                self.assertEqual(c_m1["dialogue_turns"], c_m0["dialogue_turns"])
                self.assertEqual(c_l1["memory_turn_archive"], c_l0["memory_turn_archive"])

                # Reply within 120s with proactive_reply_to_id -> stitches into history
                _, b_live = _invoke_json(
                    app, "POST", "/api/proactive/trigger",
                    {"client_id": "pet-main", "event_type": "late_night", "screen_mode": "L2", "event_context": "凌晨一点", "is_fullscreen": False},
                )
                live_uid = b_live["utterance_id"]
                clock["now"] += 30.0
                st_chat, _, evs = _invoke_ndjson(
                    app, "/api/chat/stream",
                    {"message": "再写五分钟就睡啦", "client_id": "pet-main", "proactive_reply_to_id": live_uid},
                )
                self.assertEqual(st_chat, 200)
                self.assertTrue(any(e.get("type") == "done" and e.get("ok") for e in evs))
                self.assertTrue(app.wait_for_extractions(timeout=3.0))
                self.assertIsNone(app.realtime_hub.peek_proactive_context(live_uid))
                _, c_m2 = _sqlite_tables_and_hash(app.db_path)
                self.assertEqual(c_m2["dialogue_turns"], c_m0["dialogue_turns"] + 2)
                turns = app.memory_store.get_history()
                self.assertIn("[主动陪伴:late_night]", turns[-2]["user"])
                self.assertEqual(turns[-1]["user"], "再写五分钟就睡啦")
            finally:
                app.realtime_hub.unsubscribe(sub_pet)
                app.close()

        # Frontend T10-02 fix #4.1: DialogueController.getActiveProactiveUtterance expires_at & clearActiveProactiveUtterance
        dc_url = (JS_DIR / "dialogue-controller.js").resolve().as_posix()
        probe = f"""
        import {{ DialogueController }} from {json.dumps(dc_url)};
        const dc = Object.create(DialogueController.prototype);
        const nowSec = Date.now() / 1000;
        dc._activeProactiveUtterance = {{ utterance_id: 'pro_old', expires_at: nowSec - 5 }};
        const expiredVal = dc.getActiveProactiveUtterance();
        const clearedAfterExp = dc._activeProactiveUtterance;
        dc._activeProactiveUtterance = {{ utterance_id: 'pro_keep', expires_at: nowSec + 100 }};
        const liveVal = dc.getActiveProactiveUtterance();
        dc.clearActiveProactiveUtterance('pro_other');
        const afterWrongClear = dc.getActiveProactiveUtterance();
        dc.clearActiveProactiveUtterance('pro_keep');
        const afterRightClear = dc.getActiveProactiveUtterance();
        print(JSON.stringify({{
          expiredVal, clearedAfterExp,
          liveId: liveVal && liveVal.utterance_id,
          wrongClearId: afterWrongClear && afterWrongClear.utterance_id,
          afterRightClear,
        }}));
        """
        res = _run_jsc(probe, module=True)
        self.assertIsNone(res["expiredVal"])
        self.assertIsNone(res["clearedAfterExp"])
        self.assertEqual(res["liveId"], "pro_keep")
        self.assertEqual(res["wrongClearId"], "pro_keep")
        self.assertIsNone(res["afterRightClear"])

        # index.html proactive 6s fade & keepProactiveId & clearActiveProactiveUtterance wiring (jsc behavioral)
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        self.assertIn("clearActiveProactiveUtterance", html)
        self.assertIn("keepProactiveId", html)
        self.assertIn("scheduleProactiveBubbleFade", html)
        fn_sched = _extract_js_function(html, "scheduleProactiveBubbleFade")
        fn_hide = _extract_js_function(html, "hidePetBubbleUI")
        fn_sync_sub = _extract_js_function(html, "syncPetBubbleFromSubtitle")
        fade_probe = f"""
        let nextTimerId = 1;
        const timers = new Map();
        const cleared = [];
        const hiddenClasses = new Set();
        const controllerCleared = [];
        const showCalls = [];
        function setTimeout(fn, ms) {{ const id = nextTimerId++; timers.set(id, {{ fn, ms }}); return id; }}
        function clearTimeout(id) {{ cleared.push(id); timers.delete(id); }}
        function $(id) {{
          if (id === 'petBubbleCard') return {{ classList: {{ add: (c) => hiddenClasses.add(c), remove: (c) => hiddenClasses.delete(c) }} }};
          return null;
        }}
        const isPetMode = true;
        function computePetAlphaMaskUI() {{}}
        const dialogueController = {{ clearActiveProactiveUtterance: (uid) => controllerCleared.push(uid) }};
        const petViewState = {{
          bubbleVisible: true, proactiveBubbleTimer: null, activeProactiveId: 'pro_1',
          activeProactiveExpiresAtSec: Date.now() / 1000 + 120, activeProactiveFromController: false,
          bubbleIsProactive: true, bubbleTagLabel: '吐槽（点击接话）',
        }};
        function getActiveProactiveId() {{ return petViewState.activeProactiveId; }}
        function showPetBubbleSpokenText(opts) {{ showCalls.push(opts); }}
        {fn_sched}
        {fn_hide}
        {fn_sync_sub}
        scheduleProactiveBubbleFade(6000);
        const firstTimerCount = timers.size;
        syncPetBubbleFromSubtitle({{ visible: true, zh: '哼哼', ja: 'ふふん', emotion: 'proud' }});
        const afterShowTimerCount = timers.size;
        syncPetBubbleFromSubtitle({{ visible: false }});
        const rearmedMs = [...timers.values()].map(t => t.ms);
        for (const t of [...timers.values()]) t.fn();
        const afterFade = {{ hidden: hiddenClasses.has('hidden'), activeId: petViewState.activeProactiveId, bubbleIsProactive: petViewState.bubbleIsProactive, controllerClearedLen: controllerCleared.length }};
        hidePetBubbleUI({{ keepProactiveId: false }});
        const afterExplicitClose = {{ activeId: petViewState.activeProactiveId, controllerCleared }};
        print(JSON.stringify({{ firstTimerCount, afterShowTimerCount, rearmedMs, showCalls, afterFade, afterExplicitClose }}));
        """
        fres = _run_jsc(fade_probe)
        self.assertEqual(fres["firstTimerCount"], 1)
        self.assertGreaterEqual(fres["afterShowTimerCount"], 1)
        self.assertIn(6000, fres["rearmedMs"])
        self.assertTrue(fres["afterFade"]["hidden"])
        self.assertEqual(fres["afterFade"]["activeId"], "pro_1")
        self.assertEqual(fres["afterFade"]["controllerClearedLen"], 0)
        self.assertIsNone(fres["afterExplicitClose"]["activeId"])
        self.assertEqual(fres["afterExplicitClose"]["controllerCleared"], ["pro_1"])

    def test_ac12_habit_hint_guards_pinned_exemption_and_epoch(self) -> None:
        with tempfile.TemporaryDirectory() as td_s:
            app = _IsolatedApp(pathlib.Path(td_s))
            try:
                ep0 = app.memory_consolidator.get_memory_epoch()

                # 1) Valid "items"
                st, b = _invoke_json(
                    app, "POST", "/api/memory/habit_hint",
                    {"client_id": "pet-main", "items": [{"topic_slug": "swift_dev", "display_label": "开发栈", "value_text": "近期高频使用 Swift 与 Python 开发", "confidence": 0.88}]},
                )
                self.assertEqual(st, 200, b)
                self.assertEqual(b["upserted"], 1)
                ep1 = app.memory_consolidator.get_memory_epoch()
                self.assertEqual(ep1, ep0 + 1)

                # 2) Valid "habits" alias
                st_a, b_a = _invoke_json(
                    app, "POST", "/api/memory/habit_hint",
                    {"habits": [{"topic_slug": "night_owl", "display_label": "作息", "value_text": "经常在深夜一两点专注编程", "confidence": 0.80}]},
                )
                self.assertEqual(st_a, 200, b_a)
                self.assertEqual(b_a["upserted"], 1)

                # Verify DB row metadata & exact 7 tables
                _, ltm_counts = _sqlite_tables_and_hash(app.ltm_path)
                self.assertEqual(set(ltm_counts.keys()), EXPECTED_7_LTM_TABLES)
                with contextlib.closing(sqlite3.connect(f"file:{app.ltm_path}?mode=ro", uri=True)) as c:
                    c.row_factory = sqlite3.Row
                    row = c.execute("SELECT * FROM memory_core_profile WHERE profile_key = 'habit:screen:swift_dev'").fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row["category"], "habit")
                self.assertEqual(row["source_turn_range"], "habit_obs")
                self.assertEqual(int(row["pinned"]), 0)

                # 3) Non-ASCII / invalid slug -> 400 INVALID_REQUEST
                for bad_slug in ("中文键", "bad-slug", "a", "a" * 41, "ok\n"):
                    st_s, b_s = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": bad_slug, "display_label": "x", "value_text": "y"}]})
                    self.assertEqual((st_s, b_s.get("error_code")), (400, "INVALID_REQUEST"), bad_slug)

                # 4) Secret -> 400 SECRET_REJECTED
                st_k, b_k = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": "sec_test", "display_label": "x", "value_text": f"key {FAKE_DS_KEY}"}]})
                self.assertEqual((st_k, b_k.get("error_code")), (400, "SECRET_REJECTED"))

                # 5) Canon persona poison -> 400 INVALID_MEMORY_KEY
                st_pk, b_pk = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": "megumin_override", "display_label": "正常", "value_text": "正常"}]})
                self.assertEqual((st_pk, b_pk.get("error_code")), (400, "INVALID_MEMORY_KEY"))
                st_pt, b_pt = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": "ok_slug", "display_label": "备注", "value_text": "惠惠不再是红魔族"}]})
                self.assertEqual((st_pt, b_pt.get("error_code")), (400, "INVALID_MEMORY_KEY"))

                # 6) Multiline or > 120 chars -> 400 INVALID_REQUEST
                st_ml, b_ml = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": "ok_ml", "display_label": "x", "value_text": "line1\nline2"}]})
                self.assertEqual((st_ml, b_ml.get("error_code")), (400, "INVALID_REQUEST"))
                st_lg, b_lg = _invoke_json(app, "POST", "/api/memory/habit_hint", {"items": [{"topic_slug": "ok_lg", "display_label": "x", "value_text": "测" * 121}]})
                self.assertEqual((st_lg, b_lg.get("error_code")), (400, "INVALID_REQUEST"))

                # 7) pinned == 1 skipped/exempt & epoch unchanged
                app.memory_consolidator.set_item_pinned("core", "habit:screen:swift_dev", True)
                ep_pin = app.memory_consolidator.get_memory_epoch()
                st_sk, b_sk = _invoke_json(
                    app, "POST", "/api/memory/habit_hint",
                    {"items": [{"topic_slug": "swift_dev", "display_label": "被覆盖", "value_text": "不应覆盖"}]},
                )
                self.assertEqual((st_sk, b_sk["skipped_pinned"], b_sk["upserted"]), (200, True, 0))
                self.assertEqual(app.memory_consolidator.get_memory_epoch(), ep_pin)
                with contextlib.closing(sqlite3.connect(f"file:{app.ltm_path}?mode=ro", uri=True)) as c:
                    val = c.execute("SELECT value_text FROM memory_core_profile WHERE profile_key = 'habit:screen:swift_dev'").fetchone()[0]
                self.assertEqual(val, "近期高频使用 Swift 与 Python 开发")

                # 8) resolve_open_loop contract (missing -> 404, valid -> 200)
                st_404, _ = app.memory_consolidator.resolve_open_loop("loop_missing")
                self.assertEqual(st_404, 404)
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
