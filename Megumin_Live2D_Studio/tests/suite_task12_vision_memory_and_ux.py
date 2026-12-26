"""Task 12 cross-end vision companion memory, L4 super mode & UX edge-case regression suite.

Design invariants:
- Intentionally named `suite_task12_vision_memory_and_ux.py` (never `test_*.py`) so the 14 existing
  `tests/test_*.py` lock stays untouched.
- 100% Python stdlib + bare macOS `jsc` / `jsc -m` (zero third-party pip/npm deps).
- Loads `agent_brain`, `realtime_hub`, and `memory_consolidator` EXCLUSIVELY via
  `importlib.import_module(...)` (AST stdlib/local whitelist lock).
- Never reads `Megumin_Live2D_Studio/.env`; never writes formal 3 SQLite DBs
  (all persistence runs inside `tempfile.TemporaryDirectory()`).
- Zero forbidden DOM or dynamic-exec sink tokens anywhere in this file.
"""

from __future__ import annotations

import ast
import base64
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
import types
import unittest
from typing import Any, Callable, Mapping

TESTS_DIR = pathlib.Path(__file__).resolve().parent
STUDIO = TESTS_DIR.parent
WORKSPACE = STUDIO.parent
JS_DIR = STUDIO / "js"
DATA_DIR = STUDIO / "data"
BACKUPS_DIR = DATA_DIR / "backups"
TASK12_BASELINE_DIR = BACKUPS_DIR / "task12_baseline"
PET_SRC_DIR = WORKSPACE / "Megumin_Desktop_Pet" / "Sources" / "MeguminDesktopPet"
TASK12_TASKS_MD = WORKSPACE / "doc" / "task12" / "tasks.md"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import llm_client
import memory_store
import server

_AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
_REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
_MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")

FAKE_DS_KEY = "s" + "k-t12ds0123456789abcdef0123456789ab"
FAKE_GEMINI_KEY = "AI" + "zaSyT12FakeGeminiKey0123456789abcde"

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


def _load_122_anchors() -> dict[str, str]:
    txt = TASK12_TASKS_MD.read_text(encoding="utf-8")
    m_gate = re.search(r"<<'T12_00_GATE'\n([\s\S]*?)\nT12_00_GATE\n", txt)
    assert m_gate is not None, "T12_00_GATE not found in doc/task12/tasks.md"
    tree = ast.parse(m_gate.group(1), filename=str(TASK12_TASKS_MD))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "anchors":
                    val = ast.literal_eval(node.value)
                    assert isinstance(val, dict) and len(val) == 122
                    return {str(k): str(v) for k, v in val.items()}
    raise AssertionError("anchors dict not found in T12_00_GATE")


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
    server.StudioHandler(req, ("127.0.0.1", 54330), srv)  # type: ignore[arg-type]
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


def _invoke_ndjson(srv: Any, target: str, payload: Any) -> tuple[int, list[dict[str, Any]]]:
    st, _, raw = _invoke_handler(srv, "POST", target, json_body=payload)
    events: list[dict[str, Any]] = []
    for ln in raw.decode("utf-8", errors="replace").splitlines():
        s = ln.strip()
        if s:
            events.append(json.loads(s))
    return st, events


def _make_clean_env(env_file: str, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    drop = {
        "DEEPSEEK_API_KEY",
        "LLM_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "LLM_PROVIDER",
        "LLM_BASE_URL",
        "LLM_MODEL",
        "LLM_MODEL_PROFILE",
        "LLM_GEMINI_BASE_URL",
        "LLM_GEMINI_MODEL",
        "LLM_GEMINI_REASONING_EFFORT",
        "LLM_RAG_ENABLED",
        "LLM_RAG_INJECT_MODE",
        "LLM_MAX_TOKENS",
        "LLM_MEMORY_BACKEND",
        "LLM_MEMORY_DB_PATH",
        "LLM_CONFIG_PATH",
        "LLM_ENV_FILE",
    }
    base = {k: v for k, v in os.environ.items() if k not in drop}
    base["LLM_ENV_FILE"] = env_file
    if extra:
        base.update(extra)
    return base


def _make_minimal_png_b64() -> str:
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode("ascii")


class _FakePooledStream:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.status = status
        self.reason = "OK"
        self.headers = {"Content-Type": "text/event-stream; charset=utf-8"}
        self.fp = None
        self._buf = io.BytesIO(body)
        self.finished = False
        self.aborted = False

    def has_buffered(self) -> bool:
        return True

    def readline(self) -> bytes:
        return self._buf.readline()

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def drain_eof_quickly(self, max_wait_s: float = 0.05) -> bool:
        return True

    def finish(self, *, reusable: bool = False) -> None:
        self.finished = True

    def abort(self, *, linger_rst: bool = False) -> None:
        self.aborted = True


class _RecordingPool:
    """Deterministic in-memory HTTP mock for vision (`generateContent`), sync chat, streaming chat & L2 LTM."""

    def __init__(
        self,
        *,
        vision_responder: Callable[[dict[str, Any], int], str] | None = None,
        chat_responder: Callable[[dict[str, Any], int], list[dict[str, str]]] | None = None,
        ltm_responder: Callable[[dict[str, Any], int], dict[str, Any]] | None = None,
    ) -> None:
        self.vision_calls: list[dict[str, Any]] = []
        self.chat_calls: list[dict[str, Any]] = []
        self.ltm_calls: list[dict[str, Any]] = []
        self._vision_responder = vision_responder
        self._chat_responder = chat_responder
        self._ltm_responder = ltm_responder

    def request(
        self,
        _method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        payload = json.loads(body.decode("utf-8")) if body else {}
        if ":generateContent" in url:
            self.vision_calls.append({"url": url, "payload": payload})
            idx = len(self.vision_calls)
            obs = (
                self._vision_responder(payload, idx)
                if callable(self._vision_responder)
                else f"第{idx}帧画面：绿茵场红队发起快攻，比分1比0"
            )
            out = {"candidates": [{"content": {"parts": [{"text": obs}]}}]}
            return 200, {"Content-Type": "application/json"}, json.dumps(out, ensure_ascii=False).encode("utf-8")

        # Detect L2 consolidation call by prompt marker
        msgs = payload.get("messages") if isinstance(payload, dict) else []
        full_text = " ".join(str(m.get("content") or "") for m in (msgs or ()) if isinstance(m, dict))
        if self._ltm_responder is not None and ("memory_turn_archive" in full_text or "episodic_adds" in full_text):
            self.ltm_calls.append({"url": url, "payload": payload})
            diff_obj = self._ltm_responder(payload, len(self.ltm_calls))
            out = {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(diff_obj, ensure_ascii=False),
                        },
                    }
                ]
            }
            return 200, {"Content-Type": "application/json"}, json.dumps(out, ensure_ascii=False).encode("utf-8")

        self.chat_calls.append({"url": url, "payload": payload})
        idx = len(self.chat_calls)
        segs = (
            self._chat_responder(payload, idx)
            if callable(self._chat_responder)
            else [{"ja": "ふふん！", "zh": f"哼哼！第{idx}轮回应来啦！", "emotion": "proud", "lang": "ja"}]
        )
        answer = {"segments": segs}
        if self._vision_responder and isinstance(msgs[-1]["content"], list):
            answer["visual_gist"] = self._vision_responder(payload, idx)
        out = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(answer, ensure_ascii=False),
                    },
                }
            ]
        }
        return 200, {"Content-Type": "application/json"}, json.dumps(out, ensure_ascii=False).encode("utf-8")

    def open_stream(
        self,
        _method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> _FakePooledStream:
        payload = json.loads(body.decode("utf-8")) if body else {}
        self.chat_calls.append({"url": url, "payload": payload, "stream": True})
        idx = len(self.chat_calls)
        segs = (
            self._chat_responder(payload, idx)
            if callable(self._chat_responder)
            else [{"ja": "ふふん！", "zh": f"流式回应第{idx}句！", "emotion": "happy", "lang": "ja"}]
        )
        content = json.dumps({"segments": segs}, ensure_ascii=False)
        chunk = {"choices": [{"delta": {"content": content}, "finish_reason": "stop"}]}
        raw_sse = f"data: {json.dumps(chunk, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode("utf-8")
        return _FakePooledStream(raw_sse, status=200)

    def close_all(self) -> None:
        pass


class _IsolatedLLMClient(llm_client.StatelessLLMClient):
    def __init__(self, *, config_path: str, env_path: str, environ: Mapping[str, str], pool: _RecordingPool) -> None:
        super().__init__(config_path=config_path, pool=pool)  # type: ignore[arg-type]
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
    """In-process isolated Studio instance backed by temporary 3-DBs and zero network."""

    def __init__(
        self,
        td: pathlib.Path,
        *,
        now_fn: Callable[[], float] | None = None,
        pool: _RecordingPool | None = None,
        l2_enabled: bool = False,
        max_history_turns: int = 25,
    ) -> None:
        self.td = td
        self.env_file = td / "test.env"
        self.env_file.write_text(
            f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\nGEMINI_API_KEY={FAKE_GEMINI_KEY}\n",
            encoding="utf-8",
        )
        self.db_path = td / "memory.sqlite3"
        self.cfg_path = td / "llm_config.json"
        self.cfg_path.write_text(
            json.dumps(
                {
                    "provider": "openai_compatible",
                    "base_url": "https://api.deepseek.com/v1",
                    "model": "deepseek-flash",
                    "max_history_turns": max_history_turns,
                    "rag_enabled": False,
                    "memory_backend": "sqlite",
                    "memory_db_path": str(self.db_path),
                    "long_term_memory": {
                        "enabled": True,
                        "l2_enabled": l2_enabled,
                        "enable_l1_micro_extract": False,
                        "consolidate_every_n_turns": 999,
                    },
                    "agent_brain": {
                        "enabled": True,
                        "vision_enabled": True,
                        "proactive_quiet_after_turn_s": 12.0,
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.env_map = _make_clean_env(
            str(self.env_file),
            {
                "LLM_CONFIG_PATH": str(self.cfg_path),
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": str(self.db_path),
                "LLM_PROVIDER": "openai_compatible",
                "LLM_RAG_ENABLED": "0",
            },
        )
        self.pool = pool if pool is not None else _RecordingPool()
        self.llm_client = _IsolatedLLMClient(
            config_path=str(self.cfg_path),
            env_path=str(self.env_file),
            environ=self.env_map,
            pool=self.pool,
        )
        self.memory_store = memory_store.SQLiteMemoryStore(
            db_path=str(self.db_path),
            max_turns=max_history_turns,
        )
        cons_kw: dict[str, Any] = {}
        b_kw: dict[str, Any] = {}
        h_kw: dict[str, Any] = {}
        if now_fn is not None:
            cons_kw["now_fn"] = now_fn
            b_kw["now_fn"] = now_fn
            h_kw["time_fn"] = now_fn
        self.memory_consolidator = _MEMORY_CONSOLIDATOR_MOD.LongTermMemoryConsolidator(
            str(self.db_path),
            memory_backend="sqlite",
            config_path=str(self.cfg_path),
            env_path=str(self.env_file),
            environ=self.env_map,
            store=self.memory_store,
            pool=self.pool,
            **cons_kw,
        )
        self.rag_retriever = None
        self.chat_lock = threading.Lock()
        self.chat_epoch = 0
        self.memory_clear_epoch = 0
        self._costume_ledger = server._new_costume_ledger()
        self._extraction_cond = threading.Condition()
        self._pending_extractions = 0

        self.agent_brain = _AGENT_BRAIN_MOD.AgentBrain(
            memory_db_path=str(self.db_path),
            memory_backend="sqlite",
            config_path=str(self.cfg_path),
            env_path=str(self.env_file),
            environ=self.env_map,
            pool=self.pool,
            store=self.memory_store,
            consolidator=self.memory_consolidator,
            enable_background_ioreg=False,
            get_clear_epoch_fn=lambda: self.memory_clear_epoch,
            get_ltm_epoch_fn=lambda: int(self.memory_consolidator.get_memory_epoch()),
            **b_kw,
        )
        self.realtime_hub = _REALTIME_HUB_MOD.RealtimeHub(
            agent_brain=self.agent_brain,
            llm_client_inst=self.llm_client,
            memory_store_inst=self.memory_store,
            memory_consolidator=self.memory_consolidator,
            chat_lock=self.chat_lock,
            get_chat_epoch_fn=lambda: self.chat_epoch,
            config_path=str(self.cfg_path),
            memory_db_path=str(self.db_path),
            memory_backend="sqlite",
            start_timer_daemon=False,
            on_proactive_emitted=lambda rec: self.agent_brain.commit_proactive_utterance(rec),
            on_screen_mode_changed=lambda _prev, new_m: (
                self.agent_brain.flush_pending_proactive_episodes(force=True, reason="screen_mode_l0")
                if str(new_m).upper() == "L0"
                else None
            ),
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
        import time as _t

        deadline = _t.monotonic() + max(0.05, float(timeout))
        with self._extraction_cond:
            while self._pending_extractions > 0:
                rem = deadline - _t.monotonic()
                if rem <= 0:
                    return False
                self._extraction_cond.wait(timeout=rem)
            return True

    def close(self) -> None:
        self.realtime_hub.close()
        self.wait_for_extractions(timeout=2.0)
        self.agent_brain.close()
        self.memory_consolidator.close()
        self.llm_client.close()
        self.memory_store.close()


def _compute_horizontal_envelope(
    stage_min_x: float,
    char_w: float,
    char_bounds_min_x: float,
    char_bounds_max_x: float,
    screen_min_x: float,
    screen_max_x: float,
    min_ui_width: float = 364.0,
) -> tuple[float, float, float, float]:
    """Python parity mirror of Swift `ScreenSafeEnvelopeMath.computeHorizontalEnvelope` (design.md §2.4.1)."""
    screen_w = max(1.0, screen_max_x - screen_min_x)
    ui_span = min(min_ui_width, screen_w)
    visible_char_center_screen_x = stage_min_x + char_w * ((char_bounds_min_x + char_bounds_max_x) * 0.5)
    ui_min_screen_x = min(max(visible_char_center_screen_x - ui_span * 0.5, screen_min_x), screen_max_x - ui_span)
    ui_max_screen_x = ui_min_screen_x + ui_span
    panel_min_x = min(stage_min_x, ui_min_screen_x)
    panel_max_x = max(stage_min_x + char_w, ui_max_screen_x)
    panel_w = panel_max_x - panel_min_x
    stage_left = stage_min_x - panel_min_x
    visible_left_in_panel = max(0.0, screen_min_x - panel_min_x)
    visible_right_in_panel = min(panel_w, screen_max_x - panel_min_x)
    half_card_with_margin = min(178.0, (visible_right_in_panel - visible_left_in_panel) * 0.5)
    raw_char_center_in_panel = stage_left + char_w * 0.5
    ui_center_x = min(
        max(raw_char_center_in_panel, visible_left_in_panel + half_card_with_margin),
        visible_right_in_panel - half_card_with_margin,
    )
    return panel_min_x, panel_w, stage_left, ui_center_x


def _clamp_stage_x_continuous(
    raw_stage_x: float,
    char_w: float,
    char_bounds_min_x: float,
    char_bounds_max_x: float,
    screen_min_x: float,
    screen_max_x: float,
) -> float:
    """Continuous character-bounds horizontal clamping keeping >= 55% visible width inside screen."""
    vis_w = max(char_w * max(char_bounds_max_x - char_bounds_min_x, 0.2), 1.0)
    max_overhang = vis_w * 0.45
    min_x = screen_min_x - char_w * char_bounds_min_x - max_overhang
    max_x = screen_max_x - char_w * char_bounds_max_x + max_overhang
    return min(max(raw_stage_x, min_x), max_x)


class TestTask12VisionMemoryAndUx(unittest.TestCase):
    """AC01..AC07 cross-end verification for Task 12 vision memory, L4 super mode & UX edge fixes."""

    def test_ac01_baseline_backups_hardlocks_and_security(self) -> None:
        # 1) task12_baseline 0o444 .bak & manifest.sha256.json (zero .py suffix, zero .env)
        mpath = TASK12_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing task12_baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 12)
        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            bname = str(meta["backup_file"])
            self.assertTrue(bname.endswith(".bak"), bname)
            self.assertFalse(bname.endswith(".py"), bname)
            bak = TASK12_BASELINE_DIR / bname
            self.assertTrue(bak.is_file(), f"Missing backup: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, str(bak))
            raw = bak.read_bytes()
            self.assertEqual(len(raw), int(meta["bytes"]), rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], rel)
        self.assertEqual(list(BACKUPS_DIR.rglob("*.py")), [], "Unexpected .py under data/backups/")

        # 2) All 122 readonly SHA-256 anchors intact
        anchors = _load_122_anchors()
        self.assertEqual(len(anchors), 122)
        current = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").current
        for rel, exp_sha in current(12, anchors).items():
            fp = WORKSPACE / rel
            self.assertTrue(fp.is_file(), f"Missing anchor: {rel}")
            self.assertEqual(_sha256_file(fp), exp_sha, f"Readonly anchor altered: {rel}")

        # 3) preserveDrawingBuffer: false, 0.048s lip-sync constant, realtime_hub.py < 800
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("preserveDrawingBuffer: false", stage_src)
        self.assertNotIn("preserveDrawingBuffer: true", stage_src)
        self.assertNotIn("readPixels", stage_src)
        lipsync_src = (JS_DIR / "lipsync-engine.js").read_text(encoding="utf-8")
        self.assertIn("0.048", lipsync_src)
        hub_lines = len((STUDIO / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(hub_lines, 800, f"realtime_hub.py must stay < 800 lines, got {hub_lines}")

        # 4) Exact 8 js/*.js + bare jsc -m + 0 forbidden DOM/dynamic-exec tokens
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
            STUDIO / "agent_brain.py",
            STUDIO / "realtime_hub.py",
            STUDIO / "server.py",
            pathlib.Path(__file__).resolve(),
            *(JS_DIR / m for m in EXPECTED_8_JS_MODULES),
        ]:
            m_bad = FORBIDDEN_HTML_SINK_RE.search(target.read_text(encoding="utf-8"))
            self.assertIsNone(m_bad, f"Forbidden DOM/dynamic-exec token in {target.name}: {m_bad}")

        # 5) 48 enum + 23 non-enum hooks, exact 23 #pet* IDs, $() closure, module syntax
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
        self.assertNotIn("readPixels", html)

        # 6) Exact 14 test_*.py + AST stdlib/local import whitelist check on modified files & suite_task12
        self.assertEqual(len(list(TESTS_DIR.glob("test_*.py"))), 14)
        strict_local = {"llm_client", "memory_store", "rag_retriever", "server"}
        for py_path in (STUDIO / "agent_brain.py", STUDIO / "realtime_hub.py", STUDIO / "server.py", pathlib.Path(__file__).resolve()):
            py_compile.compile(str(py_path), doraise=True)
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, sys.stdlib_module_names | strict_local, f"Disallowed import {top} in {py_path.name}")
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    top = node.module.split(".")[0]
                    self.assertIn(top, sys.stdlib_module_names | strict_local, f"Disallowed from-import {top} in {py_path.name}")

        # 7) Formal 3 SQLite DBs read-only 4/7/4 table verification
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory.sqlite3"), EXPECTED_4_MAIN_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory_ltm.sqlite3"), EXPECTED_7_LTM_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "agent_state.sqlite3"), EXPECTED_4_AGENT_TABLES)

        # 8) /data/* and /.env* return HTTP 404 on isolated StudioHandler
        srv_stub = types.SimpleNamespace()
        for target in (
            "/.env",
            "/.env.example",
            "/data/memory.sqlite3",
            "/data/memory_ltm.sqlite3",
            "/data/agent_state.sqlite3",
            "/data/backups/task12_baseline/manifest.sha256.json",
            "/data/backups/task12_baseline/Megumin_Live2D_Studio__server.py.bak",
            "/%64ata/agent_state.sqlite3",
            "/js/../.env",
        ):
            st, _, _ = _invoke_handler(srv_stub, "GET", target)
            self.assertEqual(st, 404, f"Expected 404 for {target}, got {st}")

        print(f"T12_AC01_HARDLOCKS_OK {sys.version.split()[0]} hub_lines={hub_lines}", flush=True)

    def test_ac02_proactive_rolling_short_term_memory_and_anti_repeat(self) -> None:
        clock = {"now": 1_820_000_000.0}

        def _vis(_payload: dict[str, Any], idx: int) -> str:
            obs = (
                "绿茵场足球比赛直播，红队控球组织进攻，比分0比0",
                "红队10号禁区外大力远射擦柱而出，全场惊呼",
                "红队角球头球破门，比分改写为1比0领先",
            )
            return obs[min(idx - 1, len(obs) - 1)]

        def _chat(_payload: dict[str, Any], idx: int) -> list[dict[str, str]]:
            if idx == 1:
                return [{"ja": "あ、サッカーを見てるんですか？いいパスですね！", "zh": "啊，在看足球吗？红队这脚传球真不错！", "emotion": "excited", "lang": "ja"}]
            if idx == 2:
                # A legitimate repeated question should survive alongside its Japanese audio.
                return [{"ja": "あ、サッカーを見てるんですか？惜しいロングシュートでした！", "zh": "啊，在看足球吗？哇，刚刚那脚远射差一点就进了！", "emotion": "excited", "lang": "ja"}]
            return [{"ja": "サッカーを見てるんですか？ついに先制点ですね！", "zh": "在看足球吗？头球破门1比0啦，太精彩了！", "emotion": "happy", "lang": "ja"}]

        pool = _RecordingPool(vision_responder=_vis, chat_responder=_chat)
        with tempfile.TemporaryDirectory(prefix="megumin_t12_ac02_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool)
            try:
                # Seed recent real user turns & LTM core profile so proactive generation receives both
                for i in range(4):
                    app.memory_store.append_turn(
                        f"用户历史对话{i + 1}",
                        [{"ja": "", "zh": f"惠惠历史回复{i + 1}", "emotion": "happy", "lang": "zh"}],
                    )
                app.memory_consolidator.upsert_manual_item(
                    {
                        "tier": "core",
                        "profile_key": "pref:football_fan",
                        "category": "preference",
                        "display_label": "观赛偏好",
                        "value_text": "喜欢周末用 IINA 看红队足球比赛直播",
                    }
                )
                app.agent_brain.record_screen_perception(
                    {
                        "screen_mode": "L4",
                        "frontmost_app": {
                            "app_name": "IINA",
                            "bundle_id": "com.colliderli.iina",
                            "category": "video",
                            "is_fullscreen": False,
                        },
                    },
                    now_ts=clock["now"],
                )

                png_b64 = _make_minimal_png_b64()
                emitted: list[dict] = []
                for step in range(3):
                    clock["now"] += 20.0
                    st_a, att = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {"mime_type": "image/png", "data_b64": png_b64, "source": "screen_auto"},
                    )
                    self.assertEqual(st_a, 200, att)
                    st_p, body_p = _invoke_json(
                        app,
                        "POST",
                        "/api/proactive/trigger",
                        {
                            "client_id": "pet-main",
                            "event_type": "visual_change",
                            "screen_mode": "L4",
                            "event_context": f"IINA 球赛第{step + 1}段画面变化",
                            "attachment_id": att["attachment_id"],
                            "frontmost_category": "video",
                        },
                    )
                    self.assertEqual((st_p, body_p.get("accepted")), (200, True), body_p)
                    emitted.append(body_p["segments"][0])

                # 1) One selected-model request per trigger. The same response supplies
                #    the spoken segments and the observation persisted for later turns.
                self.assertEqual(pool.vision_calls, [])
                self.assertEqual(len(pool.chat_calls), 3)
                prompts = []
                for call in pool.chat_calls:
                    payload = call["payload"]
                    self.assertEqual(payload["model"], "deepseek-flash")
                    self.assertTrue(call["url"].startswith("https://api.deepseek.com/"))
                    parts = payload["messages"][-1]["content"]
                    urls = [part["image_url"]["url"] for part in parts if part["type"] == "image_url"]
                    self.assertEqual(urls, [f"data:image/png;base64,{png_b64}"])
                    prompts.append("\n".join(part["text"] for part in parts if part["type"] == "text"))

                # 2) Only earlier observations are available. Keep their order, the
                #    paired speech and the three most recent user/assistant turns.
                v1_text, v2_text, v3_text = prompts
                self.assertNotIn("红队控球组织进攻", v1_text)
                self.assertEqual(v2_text.count("红队控球组织进攻"), 1)
                self.assertNotIn("远射擦柱而出", v2_text)
                self.assertLess(v3_text.index("红队控球组织进攻"), v3_text.index("远射擦柱而出"))
                self.assertEqual(v3_text.count(emitted[0]["zh"]), 1)
                self.assertEqual(v3_text.count(emitted[1]["zh"]), 1)
                prior_line_v3 = next(ln for ln in v3_text.splitlines() if "远射擦柱而出" in ln)
                self.assertLessEqual(len(prior_line_v3), 420)
                self.assertEqual(v2_text.count(emitted[0]["zh"]), 1)
                for prefix in ("用户历史对话", "惠惠历史回复"):
                    self.assertNotIn(prefix + "1", v2_text)
                    for i in (2, 3, 4):
                        self.assertEqual(v2_text.count(prefix + str(i)), 1)
                self.assertIn("喜欢周末用 IINA", v2_text)
                self.assertEqual(
                    [r["visual_gist"] for r in app.agent_brain.proactive_memory.snapshot(now=clock["now"])],
                    [_vis({}, i) for i in (1, 2, 3)],
                )

                # 3) Judge repetition over real runs. At transport level preserve both translations,
                #    including repeated openings, and ensure the exact delivered speech is committed.
                for idx, segment in enumerate(emitted, 1):
                    expected = _chat({}, idx)[0]
                    self.assertEqual((segment["zh"], segment["ja"]), (expected["zh"], expected["ja"]))
                self.assertEqual(
                    [r["spoken_zh"] for r in app.agent_brain.proactive_memory.snapshot(now=clock["now"])],
                    [s["zh"] for s in emitted],
                )

                # 4) Busy-dropped candidate MUST NOT be committed into ProactiveSessionMemory!
                self.assertEqual(len(app.agent_brain.proactive_memory), 3)
                h_p0 = app.realtime_hub.begin_p0_turn(client_id="pet-main")
                clock["now"] += 2.0
                st_b, b_busy = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "visual_change", "screen_mode": "L4", "event_context": "busy_should_not_commit"},
                )
                self.assertEqual((st_b, b_busy.get("accepted"), b_busy.get("skip_reason")), (200, False, "busy"))
                self.assertEqual(len(app.agent_brain.proactive_memory), 3)
                app.realtime_hub.end_p0_turn(h_p0, completed=True)

                # Mid-generation busy drop also MUST NOT commit!
                def _mid_p0_gen(_info: dict[str, Any]) -> list[dict[str, str]]:
                    app.chat_epoch += 1
                    return [{"ja": "", "zh": "不该入账的中断吐槽", "emotion": "neutral", "lang": "zh"}]

                st_mid, b_mid = app.realtime_hub.handle_proactive_trigger(
                    {"event_type": "visual_change", "screen_mode": "L4", "event_context": "mid_p0_drop"},
                    generate_fn=_mid_p0_gen,
                )
                self.assertEqual((st_mid, b_mid.get("accepted")), (200, False))
                self.assertEqual(len(app.agent_brain.proactive_memory), 3)
                snap_texts = [e["spoken_zh"] for e in app.agent_brain.proactive_memory.snapshot(now=clock["now"])]
                self.assertNotIn("不该入账的中断吐槽", " ".join(snap_texts))
            finally:
                app.close()

    def test_ac03_normal_chat_unstitched_proactive_bridge_and_clear(self) -> None:
        clock = {"now": 1_820_010_000.0}

        def _chat(_payload: dict[str, Any], idx: int) -> list[dict[str, str]]:
            if idx == 1:
                return [{"ja": "", "zh": "第一球点球大战开始了！", "emotion": "excited", "lang": "zh"}]
            if idx == 2:
                return [{"ja": "", "zh": "第二球门将神扑救太帅了！", "emotion": "excited", "lang": "zh"}]
            return [{"ja": "", "zh": "当然记得刚才那两脚点球啦！", "emotion": "happy", "lang": "zh"}]

        pool = _RecordingPool(chat_responder=_chat)
        with tempfile.TemporaryDirectory(prefix="megumin_t12_ac03_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool)
            try:
                app.agent_brain.record_screen_perception(
                    {
                        "screen_mode": "L2",
                        "frontmost_app": {"app_name": "IINA", "bundle_id": "com.colliderli.iina", "category": "video"},
                    },
                    now_ts=clock["now"],
                )
                uids: list[str] = []
                for step in range(2):
                    clock["now"] += 20.0
                    st_p, b_p = _invoke_json(
                        app,
                        "POST",
                        "/api/proactive/trigger",
                        {
                            "client_id": "pet-main",
                            "event_type": "visual_change",
                            "screen_mode": "L2",
                            "event_context": f"IINA 点球第{step + 1}回合",
                            "frontmost_category": "video",
                        },
                    )
                    self.assertEqual((st_p, b_p.get("accepted")), (200, True), b_p)
                    uids.append(str(b_p["utterance_id"]))

                # 1) Normal /api/chat WITHOUT proactive_reply_to_id auto-injects recent proactive remarks
                clock["now"] += 15.0
                calls_before = len(pool.chat_calls)
                st_c1, b_c1 = _invoke_json(
                    app,
                    "POST",
                    "/api/chat",
                    {"message": "刚才那个球怎么看？", "client_id": "pet-main"},
                )
                self.assertEqual((st_c1, b_c1.get("ok")), (200, True), b_c1)
                app.wait_for_extractions(timeout=2.0)
                sys_c1 = "\n".join(
                    str(m.get("content") or "")
                    for m in pool.chat_calls[calls_before]["payload"]["messages"]
                    if m.get("role") == "system"
                )
                self.assertIn("[近期看屏主动陪伴记录", sys_c1)
                self.assertIn("第一球点球大战开始了", sys_c1)
                self.assertIn("第二球门将神扑救太帅了", sys_c1)

                # 2) Streaming /api/chat/stream WITHOUT proactive_reply_to_id also injects recent remarks
                clock["now"] += 15.0
                calls_before_s = len(pool.chat_calls)
                st_s, evs_s = _invoke_ndjson(
                    app,
                    "/api/chat/stream",
                    {"message": "门将反应快吧？", "client_id": "pet-main"},
                )
                self.assertEqual(st_s, 200)
                self.assertTrue(any(ev.get("type") == "done" for ev in evs_s))
                app.wait_for_extractions(timeout=2.0)
                sys_s = "\n".join(
                    str(m.get("content") or "")
                    for m in pool.chat_calls[calls_before_s]["payload"]["messages"]
                    if m.get("role") == "system"
                )
                self.assertIn("[近期看屏主动陪伴记录", sys_s)
                self.assertIn("第二球门将神扑救太帅了", sys_s)

                # 3) Explicit proactive_reply_to_id deduplicates uids[0] (appears once in stitch block, not duplicated)
                clock["now"] += 10.0
                calls_before_st = len(pool.chat_calls)
                st_st, b_st = _invoke_json(
                    app,
                    "POST",
                    "/api/chat",
                    {
                        "message": "点球太紧张了！",
                        "client_id": "pet-main",
                        "proactive_reply_to_id": uids[0],
                    },
                )
                self.assertEqual((st_st, b_st.get("ok")), (200, True), b_st)
                app.wait_for_extractions(timeout=2.0)
                sys_st = "\n".join(
                    str(m.get("content") or "")
                    for m in pool.chat_calls[calls_before_st]["payload"]["messages"]
                    if m.get("role") == "system"
                )
                self.assertIn("[刚刚惠惠主动搭话上下文]", sys_st)
                self.assertEqual(sys_st.count("第一球点球大战开始了"), 1, f"Duplicate stitched remark in:\n{sys_st}")
                self.assertIn("第二球门将神扑救太帅了", sys_st)

                # 4) POST /api/memory/clear atomically empties rolling memory & pending coalescer
                self.assertGreater(len(app.agent_brain.proactive_memory), 0)
                st_clr, b_clr = _invoke_json(app, "POST", "/api/memory/clear", {"scope": "session"})
                self.assertEqual((st_clr, b_clr.get("ok"), b_clr.get("cleared_proactive")), (200, True, True), b_clr)
                self.assertEqual(len(app.agent_brain.proactive_memory), 0)
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 0)
                self.assertEqual(app.agent_brain.build_recent_proactive_chat_context(now=clock["now"]), "")

                # Next chat after clear MUST have zero proactive companionship injection
                calls_after_clr = len(pool.chat_calls)
                st_c2, _ = _invoke_json(app, "POST", "/api/chat", {"message": "你好呀", "client_id": "pet-main"})
                self.assertEqual(st_c2, 200)
                app.wait_for_extractions(timeout=2.0)
                sys_after = "\n".join(
                    str(m.get("content") or "")
                    for m in pool.chat_calls[calls_after_clr]["payload"]["messages"]
                    if m.get("role") == "system"
                )
                self.assertNotIn("[近期看屏主动陪伴记录", sys_after)
            finally:
                app.close()

    def test_ac04_proactive_episode_coalescing_ltm_and_25_turn_anti_flood(self) -> None:
        clock = {"now": 1_820_020_000.0}

        def _ltm_diff(_payload: dict[str, Any], _idx: int) -> dict[str, Any]:
            return {
                "core_upserts": [],
                "core_deletes": [],
                "open_loop_upserts": [],
                "open_loop_closures": [],
                "episodic_adds": [
                    {
                        "episode_id": "ep_watch_football_t12",
                        "event_date": "2026-12-16",
                        "topic": "陪用户看IINA足球比赛",
                        "summary": "惠惠陪用户连续在 IINA 观看了整场激烈足球赛，随后切到 Xcode 调试代码。",
                        "emotion_tone": "excited",
                        "keywords": ["足球", "IINA", "Xcode", "陪伴"],
                    }
                ],
                "episodic_merges": [],
                "reflection_notes": "已将连续看屏陪伴观察整合为长期情节记忆。",
            }

        pool = _RecordingPool(ltm_responder=_ltm_diff)
        with tempfile.TemporaryDirectory(prefix="megumin_t12_ac04_") as td:
            app = _IsolatedApp(
                pathlib.Path(td),
                now_fn=lambda: clock["now"],
                pool=pool,
                l2_enabled=True,
                max_history_turns=25,
            )
            try:
                # 1) Seed 10 real user dialogue turns
                for i in range(10):
                    app.memory_store.append_turn(
                        f"真实用户对话第{i + 1}轮",
                        [{"ja": "", "zh": f"惠惠正式回复第{i + 1}轮", "emotion": "happy", "lang": "zh"}],
                    )

                # 2) Trigger 18 L4 proactive remarks in IINA (flushes 3 full batches of 5; 3 pending)
                for i in range(18):
                    clock["now"] += 8.0
                    app.agent_brain.commit_proactive_utterance(
                        {
                            "utterance_id": f"pro_l4_ball_{i}",
                            "created_at": clock["now"],
                            "screen_mode": "L4",
                            "event_type": "visual_change",
                            "app_name": "IINA",
                            "bundle_id": "com.colliderli.iina",
                            "category": "video",
                            "visual_gist": f"足球赛第{i + 1}幕：红队猛攻禁区",
                            "spoken_zh": f"第{i + 1}次看球吐槽，红队节奏真快！",
                            "dominant_emotion": "excited",
                        }
                    )
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 3)

                # 3) Scene switch IINA -> Xcode flushes remaining 3 IINA items (batch #4)
                clock["now"] += 8.0
                app.agent_brain.commit_proactive_utterance(
                    {
                        "utterance_id": "pro_l4_xcode_1",
                        "created_at": clock["now"],
                        "screen_mode": "L4",
                        "event_type": "scene_switch",
                        "app_name": "Xcode",
                        "bundle_id": "com.apple.dt.Xcode",
                        "category": "ide",
                        "visual_gist": "切到 Xcode 调试 Swift 测试用例",
                        "spoken_zh": "看完球就回来修代码，干劲十足嘛！",
                        "dominant_emotion": "proud",
                    }
                )
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 1)

                # 4) Advance idle >= 180s -> lazy idle flush flushes Xcode batch (#5)
                clock["now"] += 185.0
                flush_res = app.agent_brain.flush_pending_proactive_episodes(force=False, now_ts=clock["now"])
                self.assertEqual(flush_res["flushed_batches"], 1)
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 0)

                # 5) Verify memory.sqlite3: ALL 10 real turns survived 100%, consecutive companion turns <= 2!
                hist = app.memory_store.get_history()
                real_turns = [t for t in hist if str(t["user"]).startswith("真实用户对话第")]
                comp_turns = [t for t in hist if str(t["user"]).startswith("[桌面陪伴记忆:")]
                self.assertEqual(len(real_turns), 10, f"Expected all 10 real user turns preserved, got {len(real_turns)}")
                self.assertEqual(len(comp_turns), 2, f"Anti-flood must cap consecutive companion turns at 2, got {len(comp_turns)}")

                # 6) Verify memory_ltm.sqlite3: >= 5 archived companion episodes & searchable
                ltm_path = app.memory_consolidator._db_path
                with contextlib.closing(sqlite3.connect(str(ltm_path))) as conn:
                    rows = conn.execute(
                        "SELECT user_text, assistant_zh FROM memory_turn_archive WHERE user_text LIKE '[桌面陪伴记忆:%'"
                    ).fetchall()
                    self.assertGreaterEqual(len(rows), 5, f"Expected >= 5 companion archives, got {len(rows)}")
                    # Verify FTS5 / keyword match on archived texts
                    joined_arch = "\n".join(str(r[0]) for r in rows)
                    self.assertIn("IINA", joined_arch)
                    self.assertIn("Xcode", joined_arch)

                # 7) Run L2 consolidation -> produces real memory_episodic row recalled in turn context!
                l2_res = app.memory_consolidator.consolidate_now(mode="sync", trigger_reason="manual")
                self.assertTrue(l2_res.get("triggered"), l2_res)
                with contextlib.closing(sqlite3.connect(str(ltm_path))) as conn:
                    ep_rows = conn.execute(
                        "SELECT episode_id, topic, summary FROM memory_episodic WHERE episode_id = 'ep_watch_football_t12'"
                    ).fetchall()
                self.assertEqual(len(ep_rows), 1, f"Expected L2 episodic companion record, got {ep_rows}")
                recalled_ctx = app.memory_consolidator.build_turn_memory_context(
                    "上次在 IINA 看足球赛的事还记得吗？",
                    store=app.memory_store,
                    now_ts=clock["now"],
                )
                self.assertIn("足球", recalled_ctx)
            finally:
                app.close()

    def test_ac05_l4_super_mode_quiet_bypass_and_single_flight(self) -> None:
        clock = {"now": 1_820_030_000.0}
        self.assertIn("L4", _REALTIME_HUB_MOD.VALID_SCREEN_MODES)
        self.assertIn("L4", _AGENT_BRAIN_MOD.VALID_SCREEN_MODES)

        with tempfile.TemporaryDirectory(prefix="megumin_t12_ac05_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"])
            ok_sub, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
            self.assertTrue(ok_sub)
            try:
                # 1) Switch screen_mode to L4 via POST /api/sync/state
                st_sm, b_sm = _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L4"})
                self.assertEqual((st_sm, b_sm.get("screen_mode")), (200, "L4"), b_sm)

                # 2) Simulate P0 turn ending -> 1s later inside 12s quiet window:
                #    L2/L3 MUST report busy, L4 MUST bypass quiet window!
                h_p0 = app.realtime_hub.begin_p0_turn(client_id="pet-main")
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"), "busy")
                app.realtime_hub.end_p0_turn(h_p0, completed=True)

                clock["now"] += 1.0
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L2"), "busy")
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L3"), "busy")
                self.assertIsNone(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"))

                # 3) Strict retention of p1_active, user_typing, audio_playing under L4
                with app.realtime_hub._lock:
                    app.realtime_hub._active_p1_count = 1
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"), "busy")
                with app.realtime_hub._lock:
                    app.realtime_hub._active_p1_count = 0

                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "user_typing": True})
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"), "busy")
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "user_typing": False, "audio_playing": True})
                self.assertEqual(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"), "busy")
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "pet-main", "audio_playing": False})
                self.assertIsNone(app.realtime_hub.check_p2_busy_reason(clock["now"], screen_mode="L4"))

                # 4) Fullscreen game policy maps L4 -> game_l3 (allow_voice by default)
                st_fs, b_fs = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {
                        "client_id": "pet-main",
                        "event_type": "visual_change",
                        "screen_mode": "L4",
                        "is_fullscreen": True,
                        "frontmost_category": "game",
                        "event_context": "全屏游戏 BOSS 战",
                        "app_name": "EldenRing",
                    },
                )
                self.assertEqual((st_fs, b_fs.get("accepted"), b_fs.get("should_speak")), (200, True, True), b_fs)
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 1)

                # 5) Switching screen_mode to L0 flushes pending proactive episodes immediately!
                st_l0, b_l0 = _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L0"})
                self.assertEqual((st_l0, b_l0.get("screen_mode")), (200, "L0"), b_l0)
                self.assertEqual(app.agent_brain.proactive_coalescer.pending_count(), 0)
            finally:
                app.realtime_hub.unsubscribe(sub_pet)
                app.close()

    def test_ac06_l4_token_warning_bubble_and_non_proactive_click_guard(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        fn_apply_sm = _extract_js_function(html, "applyPetScreenModeUI")
        fn_remote_sync = _extract_js_function(html, "handleRemoteSyncStateUI")
        fn_transient = _extract_js_function(html, "notifyPetTransientNotice")
        fn_bubble_click = _extract_js_function(html, "handlePetBubbleCardClickUI")

        probe = f"""
        let isPetMode = true;
        let activeProactiveId = 'pro_1';
        let pendingReplyId = null;
        let renderBannerCalls = 0;
        let miniInputOpenedCount = 0;
        const noticesShown = [];
        const toastsShown = [];
        const hubUpdates = [];
        const uiState = {{ selectedModelProfile: 'deepseek', voiceLangMode: 'auto' }};
        const petViewState = {{
          screenMode: 'L2',
          focusMode: 'normal',
          globalMuted: false,
          bubbleIsProactive: false,
        }};
        const audioBus = {{ isSpeaking: () => false }};
        const dialogueController = {{
          state: 'idle',
          getCurrentSubtitle: () => null,
          setPendingProactiveReplyToId: (id) => {{ pendingReplyId = id; }},
          updateSyncState: (patch) => {{ hubUpdates.push(patch); return Promise.resolve({{ ok: true }}); }},
        }};
        function getActiveProactiveId() {{ return activeProactiveId; }}
        function renderProactiveReplyBanner() {{ renderBannerCalls += 1; }}
        function setPetMiniInputVisibleUI(v) {{ if (v) miniInputOpenedCount += 1; }}
        function syncPetMuteButtonUI() {{}}
        function setModelProfileUI() {{}}
        function setVoiceLangModeUI() {{}}
        function showToast(msg) {{ toastsShown.push(msg); }}
        function showPetBubbleSpokenText(opts) {{
          petViewState.bubbleIsProactive = Boolean(opts && opts.isProactive);
          noticesShown.push(opts);
        }}

        {fn_transient}
        {fn_apply_sm}
        {fn_remote_sync}
        {fn_bubble_click}

        // 1) Menu click -> L4 fires high-token warning bubble (bubbleIsProactive === false)
        const rMenu = applyPetScreenModeUI('L4', {{ forceWarn: true, syncToHub: true }});
        // 2) Immediate SSE sync echo of L4 MUST NOT duplicate warning
        handleRemoteSyncStateUI({{ screen_mode: 'L4' }}, {{ event: 'settings_changed' }});
        const noticesAfterEcho = noticesShown.length;
        // 3) Remote switch L4 -> L2 -> L4 fires warning once again
        handleRemoteSyncStateUI({{ screen_mode: 'L2' }}, {{ event: 'settings_changed' }});
        handleRemoteSyncStateUI({{ screen_mode: 'L4' }}, {{ event: 'settings_changed' }});
        const noticesAfterRemoteL4 = noticesShown.length;

        // 4) Proactive bubble click binds pro_1; then non-proactive error/L4 bubble click clears pendingReplyId!
        petViewState.bubbleIsProactive = true;
        const boundOnProactive = handlePetBubbleCardClickUI();
        const pendingAfterProactiveClick = pendingReplyId;

        notifyPetTransientNotice('需要录屏权限', '⚠️ 需要录屏权限', 4500);
        const isProactiveAfterNotice = petViewState.bubbleIsProactive;
        const boundOnErrorNotice = handlePetBubbleCardClickUI();
        const pendingAfterErrorClick = pendingReplyId;

        // 5) Non-pet-mode Studio falls back to showToast on L4 entry
        isPetMode = false;
        petViewState.screenMode = 'L2';
        const rStudio = applyPetScreenModeUI('L4', {{ forceWarn: true, syncToHub: false }});

        print(JSON.stringify({{
          rMenu,
          noticesAfterEcho,
          noticesAfterRemoteL4,
          firstNoticeTag: noticesShown[0]?.tagLabel || '',
          firstNoticeDuration: noticesShown[0]?.autoFadeMs || 0,
          firstNoticeIsProactive: noticesShown[0]?.isProactive,
          hubUpdatesCount: hubUpdates.length,
          boundOnProactive,
          pendingAfterProactiveClick,
          isProactiveAfterNotice,
          boundOnErrorNotice,
          pendingAfterErrorClick,
          miniInputOpenedCount,
          rStudio,
          toastsCount: toastsShown.length,
        }}));
        """
        res = _run_jsc(probe)
        self.assertTrue(res["rMenu"]["warned"], res)
        self.assertEqual(res["noticesAfterEcho"], 1, f"SSE echo duplicated L4 warning: {res}")
        self.assertEqual(res["noticesAfterRemoteL4"], 2, res)
        self.assertIn("L4", res["firstNoticeTag"])
        self.assertEqual(res["firstNoticeDuration"], 5200)
        self.assertFalse(res["firstNoticeIsProactive"])
        self.assertEqual(res["hubUpdatesCount"], 1)
        self.assertEqual(res["boundOnProactive"], "pro_1")
        self.assertEqual(res["pendingAfterProactiveClick"], "pro_1")
        self.assertFalse(res["isProactiveAfterNotice"])
        self.assertIsNone(res["boundOnErrorNotice"])
        self.assertIsNone(res["pendingAfterErrorClick"])
        self.assertEqual(res["miniInputOpenedCount"], 2)
        self.assertTrue(res["rStudio"]["warned"])
        self.assertEqual(res["toastsCount"], 1)

    def test_ac07_edge_clamping_continuity_and_card_screen_containment(self) -> None:
        css = (STUDIO / "style.css").read_text(encoding="utf-8")
        panel_swift = (PET_SRC_DIR / "PetPanelController.swift").read_text(encoding="utf-8")

        # 1) Verify CSS containment & Swift ScreenSafeEnvelopeMath symbols exist
        self.assertIn("ScreenSafeEnvelopeMath", panel_swift)
        self.assertIn("computeHorizontalEnvelope", panel_swift)
        self.assertIn("width: min(340px, calc(100vw - 16px))", css)
        self.assertIn("width: min(336px, calc(100vw - 16px))", css)
        self.assertIn("clamp(min(178px, 50vw), var(--pet-char-center-x, 50vw), max(50vw, calc(100vw - 178px)))", css)
        self.assertIn("clamp(min(176px, 50vw), var(--pet-char-center-x, 50vw), max(50vw, calc(100vw - 176px)))", css)

        # 2) Verify center-screen 160x240 layout preserves exact Task 11 coordinates (panelW=364, stageLeft=102, uiCenterX=182)
        screen_min_x, screen_max_x = 0.0, 1512.0
        b_min, b_max = 0.28, 0.72
        center_stage_x = 756.0 - 160.0 * 0.5
        p_min, p_w, s_left, ui_cx = _compute_horizontal_envelope(
            center_stage_x, 160.0, b_min, b_max, screen_min_x, screen_max_x
        )
        self.assertAlmostEqual(p_w, 364.0, places=3)
        self.assertAlmostEqual(s_left, 102.0, places=3)
        self.assertAlmostEqual(ui_cx, 182.0, places=3)

        # 3) Sweep charW across {160, 220, 363, 364, 365, 420, 720} at both extreme screen edges
        left_clamped_x: dict[int, float] = {}
        right_clamped_x: dict[int, float] = {}
        for char_w in (160, 220, 363, 364, 365, 420, 720):
            for edge_name, raw_x in (("left", -2000.0), ("right", 5000.0)):
                stage_x = _clamp_stage_x_continuous(raw_x, float(char_w), b_min, b_max, screen_min_x, screen_max_x)
                if edge_name == "left":
                    left_clamped_x[char_w] = stage_x
                else:
                    right_clamped_x[char_w] = stage_x
                panel_min_x, panel_w, _stage_left, ui_center_x = _compute_horizontal_envelope(
                    stage_x, float(char_w), b_min, b_max, screen_min_x, screen_max_x
                )
                # Mirror CSS clamp for 340px input bar (half=170, margin=8 -> 178) & 336px bubble/L2 (half=168 -> 176)
                for half_card, margin_anchor in ((170.0, 178.0), (168.0, 176.0)):
                    css_center_in_panel = min(
                        max(ui_center_x, min(margin_anchor, panel_w * 0.5)),
                        max(panel_w * 0.5, panel_w - margin_anchor),
                    )
                    card_left_screen = panel_min_x + css_center_in_panel - half_card
                    card_right_screen = panel_min_x + css_center_in_panel + half_card
                    self.assertGreaterEqual(
                        card_left_screen,
                        screen_min_x + 8.0 - 1e-6,
                        f"Card clipped left at charW={char_w} edge={edge_name}: left={card_left_screen}",
                    )
                    self.assertLessEqual(
                        card_right_screen,
                        screen_max_x - 8.0 + 1e-6,
                        f"Card clipped right at charW={char_w} edge={edge_name}: right={card_right_screen}",
                    )

        # 4) Verify C0 continuity across 363 -> 364 -> 365 (jump < 1.5pt)
        self.assertLess(abs(left_clamped_x[364] - left_clamped_x[363]), 1.5)
        self.assertLess(abs(left_clamped_x[365] - left_clamped_x[364]), 1.5)
        self.assertLess(abs(right_clamped_x[364] - right_clamped_x[363]), 1.5)
        self.assertLess(abs(right_clamped_x[365] - right_clamped_x[364]), 1.5)

        # 5) Verify narrow-screen (< 364pt, e.g. 320pt) containment parity
        np_min, np_w, _ns_left, n_ui_cx = _compute_horizontal_envelope(80.0, 160.0, b_min, b_max, 0.0, 320.0)
        self.assertAlmostEqual(np_min, 0.0, places=3)
        self.assertAlmostEqual(np_w, 320.0, places=3)
        self.assertAlmostEqual(n_ui_cx, 160.0, places=3)
        narrow_card_w = min(340.0, np_w - 16.0)
        self.assertGreaterEqual(np_min + n_ui_cx - narrow_card_w * 0.5, 8.0 - 1e-6)
        self.assertLessEqual(np_min + n_ui_cx + narrow_card_w * 0.5, 320.0 - 8.0 + 1e-6)


if __name__ == "__main__":
    unittest.main()
