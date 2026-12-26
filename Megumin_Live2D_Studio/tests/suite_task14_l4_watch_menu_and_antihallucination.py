"""Task 14 cross-end QA test suite: L4 watch recovery, single-L4 menu & anti-hallucination gate.

Design invariants:
- Intentionally named `suite_task14_l4_watch_menu_and_antihallucination.py` (never `test_*.py`)
  so the 14 existing `tests/test_*.py` lock stays untouched.
- 100% Python stdlib + bare macOS `jsc` / `jsc -m` (zero third-party pip/npm deps).
- Loads `agent_brain`, `realtime_hub`, and `memory_consolidator` exclusively via
  `importlib.import_module(...)` (AST stdlib/local whitelist lock).
- Never reads `Megumin_Live2D_Studio/.env`; never touches `:8790` / `:18761` / running desktop pet;
  never writes formal 3 SQLite DBs (all persistence runs inside `tempfile.TemporaryDirectory()`).
- Uses in-process `StudioHandler` invocation (no loopback socket bind required).
- Zero forbidden DOM or dynamic-exec sink literals anywhere in this file.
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
TASK14_BASELINE_DIR = BACKUPS_DIR / "task14_baseline"
PET_DIR = WORKSPACE / "Megumin_Desktop_Pet"
PET_SRC_DIR = PET_DIR / "Sources" / "MeguminDesktopPet"
BUILD_APP_SH = PET_DIR / "scripts" / "build_app.sh"
TASK14_TASKS_MD = WORKSPACE / "doc" / "task14" / "tasks.md"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import llm_client
import memory_store
import server

_AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
_REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
_MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")

FAKE_DS_KEY = "s" + "k-t14ds0123456789abcdef0123456789ab"
FAKE_GEMINI_KEY = "AI" + "zaSyT14FakeGeminiKey0123456789abcde"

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
            r"new\s+" + r"Function\s*\(",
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

CASUAL_FASTLANE_PROMPTS: tuple[str, ...] = (
    "早安呀惠惠，今天精神不错吧？",
    "哇刚刚红队那脚远射太帅了，这场比赛真刺激！",
    "换上泳装看看嘛！",
    "讲讲红魔族的爆裂魔法有多厉害吧",
    "今天有点累，陪我聊聊天",
    "刚才那个点球门将扑得太漂亮了",
)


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


def _load_133_anchors() -> dict[str, str]:
    txt = TASK14_TASKS_MD.read_text(encoding="utf-8")
    m_gate = re.search(r"<<'T14_00_GATE'\n([\s\S]*?)\nT14_00_GATE\n", txt)
    assert m_gate is not None, "T14_00_GATE not found in doc/task14/tasks.md"
    tree = ast.parse(m_gate.group(1), filename=str(TASK14_TASKS_MD))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "anchors":
                    val = ast.literal_eval(node.value)
                    assert isinstance(val, dict) and len(val) == 133, f"expected 133 anchors, got {len(val)}"
                    return {str(k): str(v) for k, v in val.items()}
    raise AssertionError("anchors dict not found in T14_00_GATE")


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


def _extract_swift_block(src: str, header_pattern: str) -> str:
    m = re.search(header_pattern, src)
    assert m is not None, f"Swift block not found: {header_pattern}"
    brace_start = src.find("{", m.end() - 1)
    assert brace_start != -1, f"No opening brace for Swift block: {header_pattern}"
    depth = 0
    in_str = False
    in_line_comment = False
    i = brace_start
    n = len(src)
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_str:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_str = False
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[m.start() : i + 1]
        i += 1
    raise AssertionError(f"Unbalanced braces in Swift block: {header_pattern}")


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
    server.StudioHandler(req, ("127.0.0.1", 54341), srv)  # type: ignore[arg-type]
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


def _make_minimal_png_b64(seed: bytes = b"\x00" * 32) -> str:
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + seed).decode("ascii")


def _drain_subscriber(sub: Any) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    while True:
        item = sub.pop(timeout=0.0) if callable(getattr(sub, "pop", None)) else None
        if item is None:
            q = getattr(sub, "queue", None) or getattr(sub, "_queue", None)
            if q is None:
                break
            try:
                item = q.get_nowait()
            except Exception:
                break
        if isinstance(item, Mapping):
            events.append(dict(item))
        elif isinstance(item, (bytes, bytearray)):
            text = item.decode("utf-8", errors="replace")
            for ln in text.splitlines():
                if ln.startswith("data:"):
                    with contextlib.suppress(json.JSONDecodeError):
                        events.append(json.loads(ln[5:].strip()))
        else:
            break
    return events


class _FakePooledStream:
    def __init__(self, body: bytes, status: int = 200, *, content_type: str = "text/event-stream; charset=utf-8") -> None:
        self.status = status
        self.reason = "OK"
        self.headers = {"Content-Type": content_type}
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
    """Deterministic in-memory HTTP mock for Gemini `:generateContent` and OpenAI-compat chat."""

    def __init__(
        self,
        *,
        vision_responder: Callable[[dict[str, Any], int], Any] | None = None,
        chat_responder: Callable[[dict[str, Any], int], Any] | None = None,
        raw_chat_responder: Callable[[dict[str, Any], int, bool], Any] | None = None,
    ) -> None:
        self.vision_calls: list[dict[str, Any]] = []
        self.chat_calls: list[dict[str, Any]] = []
        self._vision_responder = vision_responder
        self._chat_responder = chat_responder
        self._raw_chat_responder = raw_chat_responder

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
            if callable(self._vision_responder):
                res = self._vision_responder(payload, idx)
                if isinstance(res, BaseException):
                    raise res
                if isinstance(res, tuple) and len(res) == 3:
                    return res
                obs = str(res)
            else:
                obs = f"第{idx}帧画面：VS Code 中正在编辑 suite_task14.py"
            out = {"candidates": [{"content": {"parts": [{"text": obs}]}}]}
            return 200, {"Content-Type": "application/json"}, json.dumps(out, ensure_ascii=False).encode("utf-8")

        self.chat_calls.append({"url": url, "payload": payload, "stream": False})
        idx = len(self.chat_calls)
        if callable(self._raw_chat_responder):
            raw_obj = self._raw_chat_responder(payload, idx, False)
            if isinstance(raw_obj, dict):
                return 200, {"Content-Type": "application/json"}, json.dumps(raw_obj, ensure_ascii=False).encode("utf-8")
            content_str = str(raw_obj)
        else:
            segs = (
                self._chat_responder(payload, idx)
                if callable(self._chat_responder)
                else [{"ja": "ふふん！", "zh": f"哼哼！第{idx}轮回应来啦！", "emotion": "proud", "lang": "ja"}]
            )
            content_str = json.dumps({"segments": segs}, ensure_ascii=False)
        out = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content_str},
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
        if callable(self._raw_chat_responder):
            raw_obj = self._raw_chat_responder(payload, idx, True)
            if isinstance(raw_obj, bytes):
                return _FakePooledStream(raw_obj, status=200)
            if isinstance(raw_obj, dict):
                return _FakePooledStream(
                    json.dumps(raw_obj, ensure_ascii=False).encode("utf-8"),
                    status=200,
                    content_type="application/json",
                )
            content = str(raw_obj)
        else:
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
        default_model_profile: str = "deepseek",
        max_history_turns: int = 25,
        vision_max_output_tokens: int = 1536,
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
                    "default_model_profile": default_model_profile,
                    "max_history_turns": max_history_turns,
                    "rag_enabled": False,
                    "memory_backend": "sqlite",
                    "memory_db_path": str(self.db_path),
                    "model_profiles": {
                        "deepseek": {
                            "label": "DeepSeek Flash",
                            "provider": "openai_compatible",
                            "base_url": "https://api.deepseek.com/v1",
                            "model": "deepseek-flash",
                            "api_key_env": "DEEPSEEK_API_KEY",
                        },
                        "gemini_flash": {
                            "label": "Gemini 3.8 Flash",
                            "provider": "openai_compatible",
                            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                            "model": "gemini-3.8-flash",
                            "api_key_env": "GEMINI_API_KEY",
                            "reasoning_effort": "low",
                        },
                        "gemini_helium": {
                            "label": "Gemini Helium",
                            "provider": "openai_compatible",
                            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                            "model": "gemini-helium",
                            "api_key_env": "GEMINI_API_KEY",
                            "reasoning_effort": "minimal",
                        },
                    },
                    "long_term_memory": {
                        "enabled": True,
                        "l2_enabled": False,
                        "enable_l1_micro_extract": False,
                        "consolidate_every_n_turns": 999,
                    },
                    "agent_brain": {
                        "enabled": True,
                        "vision_enabled": True,
                        "vision_max_output_tokens": vision_max_output_tokens,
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
        deadline = time.monotonic() + max(0.05, float(timeout))
        with self._extraction_cond:
            while self._pending_extractions > 0:
                rem = deadline - time.monotonic()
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


def _js_mock_dom_preamble() -> str:
    return """
    let __nowMs = 1700000000000;
    const __origDateNow = Date.now;
    Date.now = () => __nowMs;
    function __advanceMs(ms) { __nowMs += ms; }

    let __nextTimerId = 1;
    const __timers = new Map();
    const __scheduledTimers = [];
    function setTimeout(fn, ms) {
      const id = __nextTimerId++;
      __timers.set(id, { fn, ms });
      __scheduledTimers.push({ id, ms });
      return id;
    }
    function clearTimeout(id) {
      __timers.delete(id);
    }
    function __fireTimer(id) {
      const t = __timers.get(id);
      if (t) {
        __timers.delete(id);
        t.fn();
      }
    }

    function __makeClassList(initial = []) {
      const s = new Set(initial);
      return {
        add: (...cls) => cls.forEach((c) => s.add(c)),
        remove: (...cls) => cls.forEach((c) => s.delete(c)),
        toggle: (c, force) => {
          if (force === undefined) {
            if (s.has(c)) { s.delete(c); return false; }
            s.add(c); return true;
          }
          if (force) s.add(c); else s.delete(c);
          return Boolean(force);
        },
        contains: (c) => s.has(c),
        toArray: () => Array.from(s).sort(),
      };
    }
    function __makeEl(hidden = false) {
      return {
        classList: __makeClassList(hidden ? ['hidden'] : []),
        textContent: '',
        dataset: {},
        style: {},
      };
    }
    const __els = {
      petBubbleCard: __makeEl(true),
      petBubbleEmotionTag: __makeEl(false),
      petBubbleTextZh: __makeEl(false),
      petBubbleTextJa: __makeEl(true),
      petResizeFrameHint: __makeEl(true),
      btnAudioRecover: __makeEl(true),
      chatAudioUnlockBtn: __makeEl(true),
    };
    function $(id) { return __els[id] || null; }
    """


class TestTask14L4WatchMenuAndAntiHallucination(unittest.TestCase):
    """AC01..AC08 cross-end verification for Task 14."""

    # ------------------------------------------------------------------
    # AC01: task14_baseline backups, 133 anchors, hardlocks & security
    # ------------------------------------------------------------------
    def test_ac01_baseline_backups_133_anchors_and_security(self) -> None:
        mpath = TASK14_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing task14_baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 15)
        self.assertEqual(len(manifest), 19)

        expected_names = {"manifest.sha256.json"}
        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            bname = str(meta["backup_file"])
            self.assertNotIn(".env", bname)
            self.assertTrue(bname.endswith(".bak"), bname)
            self.assertFalse(bname.endswith(".py"), bname)
            expected_names.add(bname)
            bak = TASK14_BASELINE_DIR / bname
            self.assertTrue(bak.is_file(), f"Missing backup: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, str(bak))
            raw = bak.read_bytes()
            self.assertEqual(len(raw), int(meta["bytes"]), rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], rel)

        actual_names = {p.name for p in TASK14_BASELINE_DIR.iterdir() if p.name != ".DS_Store"}
        self.assertEqual(actual_names, expected_names, "Unexpected stray files in task14_baseline/")
        self.assertEqual(list(BACKUPS_DIR.rglob("*.py")), [], "Unexpected .py under data/backups/")

        # All 133 readonly SHA-256 anchors intact
        anchors = _load_133_anchors()
        self.assertEqual(len(anchors), 133)
        current = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").current
        for rel, exp_sha in current(14, anchors).items():
            fp = WORKSPACE / rel
            self.assertTrue(fp.is_file(), f"Missing anchor: {rel}")
            self.assertEqual(_sha256_file(fp), exp_sha, f"Readonly anchor altered: {rel}")

        # preserveDrawingBuffer: false, 0.048s lip-sync constant, realtime_hub.py < 800
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("preserveDrawingBuffer: false", stage_src)
        self.assertNotIn("preserveDrawingBuffer: true", stage_src)
        self.assertNotIn("readPixels", stage_src)
        self.assertIn("0.048", (JS_DIR / "lipsync-engine.js").read_text(encoding="utf-8"))
        hub_lines = len((STUDIO / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(hub_lines, 800, f"realtime_hub.py must stay < 800 lines, got {hub_lines}")

        # Exact 8 js/*.js + bare jsc -m
        js_files = tuple(sorted(p.name for p in JS_DIR.glob("*.js")))
        self.assertEqual(js_files, EXPECTED_8_JS_MODULES)
        for mod_name in EXPECTED_8_JS_MODULES:
            r = subprocess.run([JSC_BIN, "-m", str(JS_DIR / mod_name)], text=True, capture_output=True, timeout=20)
            self.assertEqual(r.returncode, 0, f"jsc -m failed on {mod_name}: {r.stdout}\n{r.stderr}")

        # Zero forbidden DOM/eval tokens across core files + suites
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")
        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced curly braces in style.css")
        for target in [
            STUDIO / "index.html",
            STUDIO / "style.css",
            STUDIO / "agent_brain.py",
            STUDIO / "realtime_hub.py",
            STUDIO / "server.py",
            TESTS_DIR / "suite_task13_perf_token_and_l4_voice.py",
            pathlib.Path(__file__).resolve(),
            *(JS_DIR / m for m in EXPECTED_8_JS_MODULES),
        ]:
            m_bad = FORBIDDEN_HTML_SINK_RE.search(target.read_text(encoding="utf-8"))
            self.assertIsNone(m_bad, f"Forbidden DOM/dynamic-exec token in {target.name}: {m_bad}")

        # Inline <script> blocks syntax check (module & classic)
        inline_scripts = list(re.finditer(r"<script(?P<attrs>[^>]*)>(?P<body>[\s\S]*?)</script>", html))
        checked_inline = 0
        for m_sc in inline_scripts:
            attrs = m_sc.group("attrs") or ""
            body = m_sc.group("body") or ""
            if "src=" in attrs or not body.strip():
                continue
            checked_inline += 1
            if 'type="module"' in attrs or "type='module'" in attrs:
                r_syn = subprocess.run(
                    [JSC_BIN, "-e", f"checkModuleSyntax({json.dumps(body)});"],
                    text=True,
                    capture_output=True,
                    timeout=20,
                )
            else:
                with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=True) as tf:
                    tf.write(body)
                    tf.flush()
                    r_syn = subprocess.run(
                        [JSC_BIN, "-e", f"checkSyntax({json.dumps(tf.name)});"],
                        text=True,
                        capture_output=True,
                        timeout=20,
                    )
            self.assertEqual(r_syn.returncode, 0, f"index.html script#{checked_inline} syntax error: {r_syn.stderr}")
        self.assertGreaterEqual(checked_inline, 1)

        # $() closure, exact 23 #pet/#btnPet static IDs, 48 enum + 23 non-enum hooks
        static_ids = set(re.findall(r'\bid="([^"]+)"', html))
        ref_ids = set(re.findall(r"\$\(\s*['\"]([^'\"]+)['\"]\s*\)", html))
        self.assertEqual(sorted(ref_ids - static_ids), [], "Unclosed $('...') IDs in index.html")

        all_pet_ids = re.findall(r'\bid="((?:pet|btnPet)[A-Za-z0-9_]*)"', html)
        self.assertEqual(len(all_pet_ids), 23, f"Expected exact 23 #pet/#btnPet IDs, got {sorted(all_pet_ids)}")
        self.assertEqual(set(all_pet_ids), set(EXPECTED_23_PET_STATIC_IDS))
        self.assertNotIn("readPixels", html)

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

        # Exact 14 test_*.py + AST stdlib/local whitelist check
        self.assertEqual(len(list(TESTS_DIR.glob("test_*.py"))), 14)
        strict_local = {"llm_client", "memory_store", "rag_retriever", "server"}
        for py_path in (
            STUDIO / "agent_brain.py",
            STUDIO / "realtime_hub.py",
            STUDIO / "server.py",
            TESTS_DIR / "suite_task13_perf_token_and_l4_voice.py",
            pathlib.Path(__file__).resolve(),
        ):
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

        # Formal 3 SQLite DBs read-only 4/7/4 verification
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory.sqlite3"), EXPECTED_4_MAIN_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "memory_ltm.sqlite3"), EXPECTED_7_LTM_TABLES)
        self.assertEqual(_sqlite_tables_readonly(DATA_DIR / "agent_state.sqlite3"), EXPECTED_4_AGENT_TABLES)

        # /data/* and /.env* return HTTP 404 on isolated StudioHandler
        srv_stub = types.SimpleNamespace()
        for target in (
            "/.env",
            "/.env.example",
            "/data/memory.sqlite3",
            "/data/memory_ltm.sqlite3",
            "/data/agent_state.sqlite3",
            "/data/backups/task14_baseline/manifest.sha256.json",
            "/data/backups/task14_baseline/Megumin_Live2D_Studio__agent_brain.py.bak",
            "/%64ata/agent_state.sqlite3",
            "/js/../.env",
        ):
            st, _, _ = _invoke_handler(srv_stub, "GET", target)
            self.assertEqual(st, 404, f"Expected 404 for {target}, got {st}")

        print(f"T14_AC01_HARDLOCKS_OK {sys.version.split()[0]} hub_lines={hub_lines} anchors=133 backups=19", flush=True)

    # ------------------------------------------------------------------
    # AC02: Single-L4 menu & contextual fullscreen toggles (Swift contract)
    # ------------------------------------------------------------------
    def test_ac02_single_l4_menu_and_contextual_fullscreen_toggles(self) -> None:
        contracts = (PET_SRC_DIR / "PetContracts.swift").read_text(encoding="utf-8")
        status_src = (PET_SRC_DIR / "StatusBarController.swift").read_text(encoding="utf-8")

        self.assertIn('case .L4: return "L4 · 超级模式（极速连拍）"', contracts)
        self.assertNotIn("L4 · 超级模式（极速连拍看图）", contracts)
        self.assertNotIn("全场景出声", contracts)
        self.assertIn("case openScreenCaptureSettings", contracts)
        self.assertIn(
            'screenCaptureSettingsURLString = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"',
            contracts,
        )
        self.assertIn("screenPermissionAlertMessage", contracts)
        self.assertIn("struct ScreenCaptureDiagnosticSnapshot", contracts)

        # Legacy duplicate L4 / tier-prefixed game toggles must be completely gone
        for forbidden in (
            "fs.allL4",
            "fs.l4Hint",
            "fs.gameL2",
            "fs.gameL3",
            "L4 全场景随时允许出声（含视频/后台音）",
            "L4 超级模式下所有场景（含视频/后台音）均强制出声",
            "L2 全屏游戏允许出声",
            "L3 全屏游戏允许出声",
        ):
            self.assertNotIn(forbidden, status_src, f"Legacy menu token must be removed: {forbidden}")

        # Both contextScreenMode and statusScreenMode mount buildScreenModeSubmenu(..., includeFullscreenPolicy: true)
        self.assertRegex(
            status_src,
            r"idPrefix:\s*MenuItemID\.contextScreenMode,\s*includeFullscreenPolicy:\s*true",
        )
        self.assertRegex(
            status_src,
            r"idPrefix:\s*MenuItemID\.statusScreenMode,\s*includeFullscreenPolicy:\s*true",
        )
        self.assertNotIn("includeFullscreenPolicy: false", status_src)

        # Inspect buildScreenModeSubmenu body & status menu header
        submenu_fn = _extract_swift_block(status_src, r"private\s+func\s+buildScreenModeSubmenu\(")
        for req_tok in (
            "isCaptureDegraded && activeMode != .L0",
            "openScreenCaptureSettings",
            'sectionHeader(title: "看屏档位（五选一）")',
            ".modeHeader",
            "ScreenWatchMode.allCases",
            'sectionHeader(title: "全屏免打扰出声设置")',
            ".fsHeader",
            "全屏看视频时允许出声",
            ".fs.video",
            "全屏玩游戏时允许出声",
            ".fs.game",
            "case .L0:",
            "case .L1, .L2, .L3, .L4:",
            "case .L0, .L1:",
            "case .L2:",
            "case .L3, .L4:",
            "policy.gameL2",
            "policy.gameL3",
        ):
            self.assertIn(req_tok, submenu_fn, f"Missing token in buildScreenModeSubmenu: {req_tok}")

        self.assertIn("status.openScreenCaptureSettings", status_src)
        self.assertIn("⚠️ 录屏权限未生效（点击检查系统授权）", status_src)
        self.assertIn("func updateCaptureDegraded(_ degraded: Bool)", status_src)

    # ------------------------------------------------------------------
    # AC03: build_app.sh signing, TCC live probe, no fake flash & alert bubble
    # ------------------------------------------------------------------
    def test_ac03_tcc_live_probe_no_fake_flash_and_permission_alert_bubble(self) -> None:
        # 1) build_app.sh syntax & identity precedence checks (read-only; never rebuilds .app)
        r_sh = subprocess.run(["bash", "-n", str(BUILD_APP_SH)], text=True, capture_output=True, timeout=10)
        self.assertEqual(r_sh.returncode, 0, f"bash -n failed: {r_sh.stderr}")
        sh_src = BUILD_APP_SH.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", sh_src)
        self.assertIn('rm -rf "$APP_DIR"', sh_src)
        self.assertIn("com.megumin.desktop-pet", sh_src)
        self.assertIn('codesign -dv --verbose=4 "$APP_DIR" 2>&1', sh_src)
        self.assertIn("/^CDHash=/", sh_src)
        self.assertIn("BUILD_APP_CODESIGN source=$IDENTITY_SOURCE", sh_src)
        self.assertIn("TCC_HINT:", sh_src)
        self.assertIn("BUILD_APP_OK", sh_src)
        self.assertGreaterEqual(sh_src.count("|| true"), 3)

        idx_env = sh_src.index("MEGUMIN_CODESIGN_IDENTITY")
        idx_apple = sh_src.index("Apple Development")
        idx_local = sh_src.index("Megumin Local Dev")
        self.assertLess(idx_env, idx_apple)
        self.assertLess(idx_apple, idx_local)

        # Verify actual shell snippet safety under `set -euo pipefail` when `security` returns 0 identities (exit 0 or 1)
        m_id_blk = re.search(r'(IDENTITY=""[\s\S]*?fi\n)\n', sh_src)
        self.assertIsNotNone(m_id_blk)
        assert m_id_blk is not None
        id_snippet = m_id_blk.group(1)
        for label, sec_body, env_extra, exp_src, exp_id in (
            ("zero_id_rc0", 'echo "     0 valid identities found"', {}, "ad-hoc", ""),
            ("zero_id_rc1", "exit 1", {}, "ad-hoc", ""),
            (
                "apple_over_local",
                'printf \'  1) AAA "Megumin Local Dev"\\n  2) BBB "Apple Development: Test (X)"\\n\'',
                {},
                "keychain:Apple Development",
                "Apple Development: Test (X)",
            ),
            (
                "local_only",
                'printf \'  1) AAA "Megumin Local Dev"\\n\'',
                {},
                "keychain:Megumin Local Dev",
                "Megumin Local Dev",
            ),
            (
                "env_override",
                'printf \'  1) BBB "Apple Development: Test (X)"\\n\'',
                {"MEGUMIN_CODESIGN_IDENTITY": "Custom Cert"},
                "env:MEGUMIN_CODESIGN_IDENTITY",
                "Custom Cert",
            ),
            (
                "env_dash_falls_back",
                'printf \'  1) AAA "Megumin Local Dev"\\n\'',
                {"MEGUMIN_CODESIGN_IDENTITY": "-"},
                "keychain:Megumin Local Dev",
                "Megumin Local Dev",
            ),
        ):
            script = (
                "set -euo pipefail\n"
                f"security() {{ {sec_body}; }}\n"
                f"{id_snippet}"
                'printf "%s|%s\\n" "$IDENTITY_SOURCE" "$IDENTITY"\n'
            )
            env = {k: v for k, v in os.environ.items() if k != "MEGUMIN_CODESIGN_IDENTITY"}
            env.update(env_extra)
            rr = subprocess.run(["bash", "-c", script], env=env, text=True, capture_output=True, timeout=10)
            self.assertEqual(rr.returncode, 0, f"{label} failed: {rr.stderr}")
            self.assertEqual(rr.stdout.strip(), f"{exp_src}|{exp_id}", label)

        # Discovery may find no trusted cert, but installation must never sign ad hoc.
        self.assertNotIn("--sign - ", sh_src)
        self.assertIn('codesign --verify --strict -R="$previous" "$APP_DIR"', sh_src)
        self.assertIn("RENAME_SWAP", sh_src)
        self.assertIn('permissionProvider: captureProvider',
                      (PET_SRC_DIR / "PetAppDelegate.swift").read_text(encoding="utf-8"))
        policy = sh_src[sh_src.index('IDENTITY=""'):sh_src.index('mkdir -p "$PKG_DIR/build"')]
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home)
            env.pop("MEGUMIN_CODESIGN_IDENTITY", None)
            def resolve(body: str) -> subprocess.CompletedProcess:
                return subprocess.run(["bash", "-c",
                    'set -euo pipefail\nPKG_DIR="$HOME"\nsecurity() { ' + body + '; }\n'
                    + policy + '\nprintf "%s" "$IDENTITY"'],
                    capture_output=True, text=True, env=env, timeout=10)

            missing = resolve('echo "0 valid identities found"')
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("ad-hoc build", missing.stderr)
            leaf = "A" * 40
            local = resolve(f"""if [[ "$2" != -v ]]; then echo '  1) {leaf} "Megumin Local Dev" (CSSMERR_TP_NOT_TRUSTED)'; fi""")
            self.assertEqual((local.returncode, local.stdout), (0, leaf))
            pin = pathlib.Path(home) / "Library/Application Support/com.megumin.desktop-pet/signing.sha1"
            pin.parent.mkdir(parents=True)
            pin.write_text(leaf + "\n")
            selected = resolve("""echo '  1) BBB "Apple Development: Other (X)"'""")
            self.assertEqual((selected.returncode, selected.stdout), (0, leaf))
            pin.write_text("malformed")
            self.assertNotEqual(resolve("exit 1").returncode, 0)

        # 2) Swift contracts for TCC live probe, flash ordering & alert bubble dispatch
        perc = (PET_SRC_DIR / "ScreenPerceptionEngine.swift").read_text(encoding="utf-8")
        delegate = (PET_SRC_DIR / "PetAppDelegate.swift").read_text(encoding="utf-8")
        bridge = (PET_SRC_DIR / "PetWebBridge.swift").read_text(encoding="utf-8")

        probe_fn = _extract_swift_block(perc, r"public\s+func\s+probeLiveCapturePermission\(\)")
        self.assertIn("resolveTarget()", probe_fn)
        self.assertIn("invalidateFilterCache()", probe_fn)
        self.assertIn("isPermissionError(error)", probe_fn)

        verify_fn = _extract_swift_block(perc, r"public\s+func\s+verifyAndRequestCapturePermission\(\)")
        self.assertIn("invalidateFilterCache()", verify_fn)
        self.assertLess(verify_fn.index("invalidateFilterCache()"), verify_fn.index("probeLiveCapturePermission()"))

        # onWatchSampleTriggered?() must occur strictly AFTER captureSingleFrame(...) succeeds
        regular = _extract_swift_block(perc, r"public\s+func\s+runSampleTick\(")
        self.assertIn("await runSampleTick(primeL3: false)", regular)
        polling = _extract_swift_block(perc, r"private\s+func\s+restartPollingTask\(")
        self.assertIn("runSampleTick(primeL3: true)", polling)
        for fn_pat in (r"private\s+func\s+runSampleTick\(primeL3:", r"public\s+func\s+handleScreenCaptureRequest\("):
            fn_body = _extract_swift_block(perc, fn_pat)
            self.assertIn("captureSingleFrame(", fn_body)
            self.assertIn("onWatchSampleTriggered?()", fn_body)
            self.assertLess(fn_body.index("captureSingleFrame("), fn_body.index("onWatchSampleTriggered?()"), fn_pat)

        self.assertIn("captureDegraded:", perc)
        self.assertIn("permissionDenied:", perc)
        self.assertIn('"SCREEN_PERMISSION_DENIED"', perc)
        self.assertIn("postScreenFrameFailure", perc)
        self.assertIn("func sendScreenPermissionAlert(", bridge)
        self.assertIn('"screenPermissionAlert"', bridge)
        self.assertIn("onCaptureDegradedChanged:", delegate)
        self.assertIn("handleCaptureDegradedChanged", delegate)
        self.assertIn("emitScreenPermissionAlert", delegate)
        self.assertIn("verifyAndRequestCapturePermission()", delegate)
        finalize_blk = _extract_swift_block(delegate, r"let\s+finalizeModeDispatch\s*:")
        self.assertLess(
            finalize_blk.index("applyScreenMode("),
            finalize_blk.index("emitScreenPermissionAlert(mode: mode, force: true)"),
        )
        self.assertLess(
            finalize_blk.index("emitScreenPermissionAlert(mode: mode, force: true)"),
            finalize_blk.index("supervisor.postSyncState"),
        )

        # 3) Bare jsc probe of index.html screenPermissionAlert & toast suppression
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        extracted = "\n\n".join(
            _extract_js_function(html, fn)
            for fn in (
                "scheduleProactiveBubbleFade",
                "hidePetBubbleUI",
                "showPetBubbleSpokenText",
                "notifyPetTransientNotice",
                "syncPetBubbleFromSubtitle",
                "showPetScreenPermissionAlertUI",
                "applyPetScreenModeUI",
                "handleMeguminNativeEvent",
            )
        )
        probe = f"""
        {_js_mock_dom_preamble()}
        let isPetMode = true;
        const uiState = {{ showJa: false }};
        const petViewState = {{
          screenMode: 'L2',
          focusMode: 'normal',
          globalMuted: false,
          bubbleVisible: false,
          bubbleIsProactive: false,
          bubbleIsAudioBlocked: false,
          permissionAlertUntilMs: 0,
          bubbleTagLabel: '',
          proactiveBubbleTimer: null,
          activeProactiveId: null,
          activeProactiveExpiresAtSec: 0,
          activeProactiveFromController: false,
          miniInputVisible: false,
          resizeModeActive: false,
        }};
        const hubPatches = [];
        const leaseCalls = [];
        let awakeCalls = 0;
        const toasts = [];
        const dialogueController = {{
          state: 'idle',
          _petFocusMode: 'normal',
          _globalMuted: false,
          updateSyncState: (p) => {{ hubPatches.push(p); return Promise.resolve({{ ok: true }}); }},
          acquireAudioLease: (a, r) => {{ leaseCalls.push([a, r]); return Promise.resolve({{ ok: true }}); }},
          clearActiveProactiveUtterance: () => {{}},
          getCurrentSubtitle: () => null,
        }};
        function formatEmotionBadge(e) {{ return {{ text: String(e || 'neutral') }}; }}
        function refreshPetTopStackPlacement() {{}}
        function computePetAlphaMaskUI() {{}}
        function syncPetMuteButtonUI() {{}}
        function getActiveProactiveId() {{ return petViewState.activeProactiveId; }}
        function showToast(m) {{ toasts.push(m); }}
        function ensurePetAudioContextAwakeForSpeech(w) {{ if (w) awakeCalls += 1; return true; }}
        function setPetMiniInputVisibleUI() {{}}
        function scheduleNextPetAlphaMaskTick() {{}}
        function applyPetViewportLayoutUI() {{}}
        function setPetFocusMuteModeUI() {{ return Promise.resolve(); }}

        {extracted}

        // Denied native L4 switch must NOT show L4 toast or warm audio
        handleMeguminNativeEvent({{
          detail: {{
            type: 'applyMenuAction',
            action: 'setScreenMode',
            payload: {{ screenMode: 'L4', forceWarn: false, silent: true, permissionDenied: true }},
          }},
        }});
        const afterDeniedSwitch = {{
          screenMode: petViewState.screenMode,
          bubbleVisible: petViewState.bubbleVisible,
          bubbleZh: $('petBubbleTextZh').textContent,
          awakeCalls,
          toastsCount: toasts.length,
        }};

        // Native screenPermissionAlert shows 8000ms non-proactive alert bubble
        handleMeguminNativeEvent({{
          detail: {{ type: 'screenPermissionAlert', mode: 'L4', message: '⚠️ 录屏权限未生效：请重开开关' }},
        }});
        const alertTimer = __scheduledTimers[__scheduledTimers.length - 1];
        const afterAlert = {{
          visible: petViewState.bubbleVisible,
          isProactive: petViewState.bubbleIsProactive,
          alertAttr: $('petBubbleCard').dataset.alert || '',
          hasAlertClass: $('petBubbleCard').classList.contains('pet-bubble-alert'),
          zh: $('petBubbleTextZh').textContent,
          tag: $('petBubbleEmotionTag').textContent,
          timerMs: alertTimer ? alertTimer.ms : 0,
        }};

        // Transient notice & empty subtitle clear MUST NOT overwrite or hide active permission alert
        const transientBlocked = notifyPetTransientNotice('⚡ L4 假成功提示', '⚡ L4 已开启', 5200);
        syncPetBubbleFromSubtitle({{ visible: false }});
        syncPetBubbleFromSubtitle(null);
        const stillAlert = {{
          transientBlocked,
          visible: petViewState.bubbleVisible,
          zh: $('petBubbleTextZh').textContent,
        }};

        // After 8000ms elapses and timer fires, alert clears and transient notices work again
        __advanceMs(8001);
        __fireTimer(alertTimer.id);
        const hiddenAfterFade = !petViewState.bubbleVisible;
        const transientAllowedAfter = notifyPetTransientNotice('恢复后普通提示', 'ℹ️ 提示', 2000);

        // Direct applyPetScreenModeUI: silent/permissionDenied suppress toast; forceWarn:false preserves task12 compat
        petViewState.screenMode = 'L2';
        const dSilent = applyPetScreenModeUI('L4', {{ silent: true }});
        petViewState.screenMode = 'L2';
        const dDenied = applyPetScreenModeUI('L4', {{ permissionDenied: true }});
        petViewState.screenMode = 'L2';
        const dCompat = applyPetScreenModeUI('L4', {{ forceWarn: false, syncToHub: false }});

        print(JSON.stringify({{
          afterDeniedSwitch,
          afterAlert,
          stillAlert,
          hiddenAfterFade,
          transientAllowedAfter,
          dSilentWarned: dSilent.warned,
          dDeniedWarned: dDenied.warned,
          dCompatWarned: dCompat.warned,
          leaseCalls,
        }}));
        """
        res = _run_jsc(probe)
        self.assertEqual(res["afterDeniedSwitch"]["screenMode"], "L4")
        self.assertFalse(res["afterDeniedSwitch"]["bubbleVisible"])
        self.assertEqual(res["afterDeniedSwitch"]["bubbleZh"], "")
        self.assertEqual(res["afterDeniedSwitch"]["awakeCalls"], 0)
        self.assertEqual(res["afterDeniedSwitch"]["toastsCount"], 0)

        self.assertTrue(res["afterAlert"]["visible"])
        self.assertFalse(res["afterAlert"]["isProactive"])
        self.assertEqual(res["afterAlert"]["alertAttr"], "true")
        self.assertTrue(res["afterAlert"]["hasAlertClass"])
        self.assertIn("录屏权限未生效", res["afterAlert"]["zh"])
        self.assertEqual(res["afterAlert"]["timerMs"], 8000)

        self.assertFalse(res["stillAlert"]["transientBlocked"])
        self.assertTrue(res["stillAlert"]["visible"])
        self.assertIn("录屏权限未生效", res["stillAlert"]["zh"])
        self.assertTrue(res["hiddenAfterFade"])
        self.assertTrue(res["transientAllowedAfter"])
        self.assertFalse(res["dSilentWarned"])
        self.assertFalse(res["dDeniedWarned"])
        self.assertTrue(res["dCompatWarned"])
        self.assertIn(["acquire", "enter_l4"], res["leaseCalls"])

    # ------------------------------------------------------------------
    # AC04: On-demand screen watch, default visual, fast-fail & anti-hallucination
    # ------------------------------------------------------------------
    def test_ac04_on_demand_screen_watch_default_visual_fast_fail_and_anti_hallucination_gate(self) -> None:
        ab = _AGENT_BRAIN_MOD

        # 1) 10 tools JSON <= 2700 chars + routing & explicit-watch checks
        all_defs = ab.build_openai_tool_definitions()
        self.assertEqual(len(all_defs), 10)
        self.assertLessEqual(len(json.dumps(all_defs, ensure_ascii=False)), 2700)

        for q in CASUAL_FASTLANE_PROMPTS:
            # Read-only access does not authorize private files or a side effect.
            available = {d["function"]["name"] for d in ab.select_turn_tool_definitions(q) or ()}
            self.assertLessEqual(available, {"read_screen_context", "web_search", "web_fetch_url"})
            self.assertFalse(available & ab.L2_TOOL_NAMES)
            self.assertFalse(ab._is_explicit_screen_watch_query(q), f"False explicit watch: {q!r}")

        rep_tools = ab.select_turn_tool_definitions("帮我找一下桌面上昨天写的那份季度报告")
        self.assertIsNotNone(rep_tools)
        assert rep_tools is not None
        self.assertLessEqual(len(rep_tools), 4)
        self.assertIn("search_local_files", {t["function"]["name"] for t in rep_tools})
        self.assertFalse(ab._is_explicit_screen_watch_query("帮我找一下桌面上昨天写的那份季度报告"))
        self.assertFalse(ab._is_explicit_screen_watch_query("帮我看看桌面上昨天写的报告"))
        self.assertFalse(ab._is_explicit_screen_watch_query("打开计算器"))
        self.assertFalse(ab._is_explicit_screen_watch_query("别看我屏幕"))
        self.assertFalse(ab._is_explicit_screen_watch_query("你看看他正在干什么"))

        cd_tools = ab.select_turn_tool_definitions("看看我的倒计时还剩多久")
        self.assertIsNotNone(cd_tools)
        assert cd_tools is not None
        cd_names = {d["function"]["name"] for d in cd_tools}
        self.assertIn("query_timers_and_schedule", cd_names)
        self.assertLessEqual(cd_names - {"read_screen_context", "web_search", "web_fetch_url"},
                             {"query_timers_and_schedule", "manage_timer_pomodoro", "manage_todo_calendar"})

        for q in ("你看看我正在干什么", "看我的屏幕", "现在再来看看屏幕", "看看我桌面上有什么"):
            self.assertTrue(ab._is_explicit_screen_watch_query(q), f"Missed explicit watch: {q!r}")
            td = ab.select_turn_tool_definitions(q)
            self.assertIsNotNone(td)
            assert td is not None
            self.assertIn("read_screen_context", {t["function"]["name"] for t in td}, q)

        # 2) Post-generation guard unit checks (direct + sneaky hedged + JA-only + honest passthrough)
        for bad_zh in (
            "你正在做高数习题集",
            "正开着VS Code写代码",
            "我看不清，但我猜你正在做高数习题集",
            "虽然我看不到，但你应该正开着VS Code写代码吧",
            "我看不到屏幕，不过大概你正在刷B站视频呢",
            "你正在做高数习题集，记得截图给我看看哦",
            "你屏幕上有个权限弹窗，正开着Xcode写代码",
        ):
            guarded, replaced = ab._guard_screen_blind_segments(
                [{"zh": bad_zh, "ja": "", "emotion": "neutral", "lang": "zh"}],
                blind_reason="screen_recording_permission_denied",
                preferred_lang="zh",
            )
            self.assertTrue(replaced, f"Guard leaked hallucination: {bad_zh!r}")
            self.assertNotIn("高数", guarded[0]["zh"])
            self.assertNotIn("VS Code", guarded[0]["zh"])
            self.assertNotIn("B站", guarded[0]["zh"])

        guarded_ja, replaced_ja = ab._guard_screen_blind_segments(
            [{"zh": "", "ja": "高数の問題集を解いているのが見えますよ！", "emotion": "happy", "lang": "ja"}],
            blind_reason="screen_recording_permission_denied",
            preferred_lang="ja",
        )
        self.assertTrue(replaced_ja, "Guard leaked JA-only fabrication")
        self.assertNotIn("問題集", guarded_ja[0]["ja"])

        for good_zh in (
            "这次看不到屏幕。刚刚查到官网有视频可以参考。",
            "抱歉，我现在录屏权限没生效，完全看不到你的屏幕，请重开权限或截图发给我。",
            "现在处于 L0 闭眼模式，我看不到屏幕上的内容，你可以截图发给我！",
            "唔，桌宠端没连上线，我看不见你那边呢，发张截图吧。",
            "呜，这次抓屏超时没拿到画面，看不到你的屏幕，再试一次吧。",
            "我现在看不到你的屏幕，没法确认你是不是在做高数哦，截图发给我吧。",
        ):
            out_g, replaced_g = ab._guard_screen_blind_segments(
                [{"zh": good_zh, "ja": "", "emotion": "neutral", "lang": "zh"}],
                blind_reason="screen_recording_permission_denied",
                preferred_lang="zh",
            )
            self.assertFalse(replaced_g, f"Guard falsely replaced honest reply: {good_zh!r}")
            self.assertEqual(out_g[0]["zh"], good_zh)

        # 3) Runtime tests: default need_visual, live capture, fast-fail, <15s shortcut, invalid ts, L0/no_pet, TURN 470..473
        png_b64 = _make_minimal_png_b64(b"frame_live_12345")
        clock = {"now": 1_840_000_000.0}
        reply_mode = {"mode": "grounded"}

        def _chat_resp(payload: dict[str, Any], _idx: int) -> list[dict[str, str]]:
            sys_txt = "\n".join(str(m.get("content") or "") for m in payload.get("messages", []) if m.get("role") == "system")
            if reply_mode["mode"] == "grounded":
                parts = payload["messages"][-1]["content"]
                self.assertEqual(payload["model"], "deepseek-flash")
                self.assertEqual(
                    [part["image_url"]["url"] for part in parts if part["type"] == "image_url"],
                    [f"data:image/png;base64,{png_b64}"],
                )
                return [
                    {"ja": "ターミナルが見えますよ！", "zh": "看到你的 Terminal 正在跑测试呢！", "emotion": "happy", "lang": "ja"},
                ]
            if reply_mode["mode"] == "fabricate":
                self.assertIn('"can_see_screen_content": false', sys_txt)
                self.assertIn("blind_reason", sys_txt)
                return [{"ja": "ふふん！", "zh": "你正在做高数习题集，第3题很经典呢！", "emotion": "proud", "lang": "ja"}]
            return [{"ja": "見えません。", "zh": "抱歉，现在录屏权限未生效，我看不到你的屏幕，请截图发给我。", "emotion": "shy", "lang": "ja"}]

        pool = _RecordingPool(chat_responder=_chat_resp)
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac04_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool)
            try:
                # Seed TURN 470 "高数" history
                app.memory_store.append_turn(
                    "刚才我在复习高数微积分第三章",
                    [{"ja": "頑張ってくださいね！", "zh": "高数加油呀！", "emotion": "happy", "lang": "ja"}],
                )

                # (d1) no_online_pet -> ok=True (immutable suite_task9 compat), can_see_screen_content=False
                r_nopet = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": True}, now_ts=clock["now"])
                self.assertTrue(r_nopet["ok"])
                self.assertFalse(r_nopet["can_see_screen_content"])
                self.assertEqual(r_nopet["blind_reason"], "no_online_pet")

                # Subscribe pet-main
                ok_sub, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_sub)

                # (d2) L0 -> ok=True (suite_task9 compat when need_visual=True), can_see_screen_content=False
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L0"})
                r_l0 = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": True}, now_ts=clock["now"])
                self.assertTrue(r_l0["ok"])
                self.assertFalse(r_l0["can_see_screen_content"])
                self.assertEqual(r_l0["blind_reason"], "screen_mode_l0")
                # Even on L0 (where ok=True), run_chat_turn_stream must guard fabricated output!
                reply_mode["mode"] = "fabricate"
                st_l0s, evs_l0s = _invoke_ndjson(app, "/api/chat/stream", {"message": "看我的屏幕", "client_id": "pet-main"})
                self.assertEqual(st_l0s, 200)
                app.wait_for_extractions(timeout=2.0)
                l0_segs = [e["segment"] for e in evs_l0s if e.get("type") == "segment"]
                l0_done = [e for e in evs_l0s if e.get("type") == "done"][0]
                self.assertTrue(l0_segs and "高数" not in l0_segs[0]["zh"])
                self.assertNotIn("高数", l0_done["segments"][0]["zh"])
                self.assertIn("L0", l0_done["segments"][0]["zh"])

                # (b) Default need_visual: L1 -> False; explicit False in L2 -> False
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L1"})
                r_l1 = app.agent_brain.execute_l1_tool("read_screen_context", {}, now_ts=clock["now"])
                self.assertFalse(r_l1["visual_requested"])

                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L2"})
                r_l2_exp_false = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": False}, now_ts=clock["now"])
                self.assertFalse(r_l2_exp_false["visual_requested"])

                # Helper to auto-reply to next screen_capture_requested SSE event
                def _spawn_capture_responder(action: str) -> threading.Thread:
                    def _worker() -> None:
                        deadline = time.monotonic() + 2.0
                        while time.monotonic() < deadline:
                            for ev in _drain_subscriber(sub_pet):
                                if ev.get("type") == "screen_capture_requested":
                                    rid = ev["payload"]["request_id"]
                                    if action == "ok":
                                        _invoke_json(
                                            app,
                                            "POST",
                                            "/api/perception/screen_frame",
                                            {
                                                "client_id": "pet-main",
                                                "request_id": rid,
                                                "ok": True,
                                                "mime_type": "image/png",
                                                "data_b64": png_b64,
                                                "width": 64,
                                                "height": 64,
                                            },
                                        )
                                    else:
                                        _invoke_json(
                                            app,
                                            "POST",
                                            "/api/perception/screen_frame",
                                            {
                                                "client_id": "pet-main",
                                                "request_id": rid,
                                                "ok": False,
                                                "error_code": "SCREEN_PERMISSION_DENIED",
                                            },
                                        )
                                    return
                            time.sleep(0.01)

                    th = threading.Thread(target=_worker, daemon=True)
                    th.start()
                    return th

                # (c1) Native ok:false wakes in < 0.5s (not 3.5s!) for L2/L3/L4 default need_visual=True
                for mode in ("L2", "L3", "L4"):
                    _drain_subscriber(sub_pet)
                    _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": mode})
                    th = _spawn_capture_responder("deny")
                    t0 = time.monotonic()
                    r_ff = app.agent_brain.execute_l1_tool("read_screen_context", {}, now_ts=clock["now"])
                    elapsed = time.monotonic() - t0
                    th.join(timeout=1.0)
                    self.assertTrue(r_ff["visual_requested"], mode)
                    self.assertLess(elapsed, 0.5, f"{mode} fast-fail stalled {elapsed:.3f}s")
                    self.assertFalse(r_ff["ok"], mode)
                    self.assertFalse(r_ff["can_see_screen_content"], mode)
                    self.assertNotIn("timed_out", r_ff, mode)
                    self.assertEqual(r_ff["error_code"], "SCREEN_PERMISSION_DENIED", mode)
                    self.assertEqual(r_ff["blind_reason"], "screen_recording_permission_denied", mode)

                # (c2) Recent < 15s permission_denied snapshot shortcuts in 0ms without SSE broadcast
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L2"})
                _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen",
                    {
                        "client_id": "pet-main",
                        "captured_at": clock["now"],
                        "screen_mode": "L2",
                        "frontmost_app": {"bundle_id": "com.apple.Terminal", "app_name": "Terminal", "window_title": ""},
                        "captureDegraded": True,
                        "permissionDenied": True,
                    },
                )
                _drain_subscriber(sub_pet)
                t0 = time.monotonic()
                r_cached = app.agent_brain.execute_l1_tool("read_screen_context", {}, now_ts=clock["now"] + 5.0)
                self.assertLess(time.monotonic() - t0, 0.2)
                self.assertFalse(r_cached["ok"])
                self.assertFalse(r_cached["can_see_screen_content"])
                self.assertTrue(r_cached["visual_skipped"])
                self.assertEqual(r_cached["error_code"], "SCREEN_PERMISSION_DENIED")
                self.assertFalse(
                    any(e.get("type") == "screen_capture_requested" for e in _drain_subscriber(sub_pet)),
                    "Cached permission_denied must not broadcast screen_capture_requested",
                )

                # (c3) Malformed/non-finite timestamp in latest_snap must not crash or falsely short-circuit
                for bad_ts in ("not-a-number", float("inf"), clock["now"] + 3600.0):
                    with app.agent_brain._screen_lock:
                        app.agent_brain._screen_ring.clear()
                        app.agent_brain._screen_ring.append(
                            {
                                "client_id": "pet-main",
                                "received_at": bad_ts,
                                "captured_at": bad_ts,
                                "expires_at": clock["now"] + 300.0,
                                "screen_mode": "L2",
                                "frontmost_app": {"bundle_id": "com.apple.Terminal", "app_name": "Terminal", "window_title": ""},
                                "ocr_text": "",
                                "capture_degraded": True,
                                "permission_denied": True,
                            }
                        )
                    _drain_subscriber(sub_pet)
                    th = _spawn_capture_responder("deny")
                    r_badts = app.agent_brain.execute_l1_tool("read_screen_context", {}, now_ts=clock["now"])
                    th.join(timeout=1.0)
                    self.assertFalse(r_badts["visual_skipped"], f"Invalid ts {bad_ts!r} must not short-circuit")
                    self.assertEqual(r_badts["error_code"], "SCREEN_PERMISSION_DENIED")

                # (e) Streamed TURN 471 with fabricated LLM output -> guarded BEFORE yielding segment AND in SQLite DB
                clock["now"] += 1.0
                _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen",
                    {
                        "client_id": "pet-main",
                        "captured_at": clock["now"],
                        "screen_mode": "L2",
                        "frontmost_app": {"bundle_id": "com.apple.Terminal", "app_name": "Terminal", "window_title": ""},
                        "capture_degraded": True,
                        "permission_denied": True,
                    },
                )
                reply_mode["mode"] = "fabricate"
                calls_before = len(pool.chat_calls)
                st_b, evs_b = _invoke_ndjson(app, "/api/chat/stream", {"message": "你看看我正在干什么", "client_id": "pet-main"})
                self.assertEqual(st_b, 200)
                app.wait_for_extractions(timeout=2.0)
                # The explicit capture is executed once. Further reads may be available.
                self.assertEqual(len(pool.chat_calls) - calls_before, 1)
                synthesis = pool.chat_calls[-1]["payload"]
                self.assertNotIn("read_screen_context", {d["function"]["name"] for d in synthesis.get("tools", [])})
                self.assertIn("screen_recording_permission_denied", json.dumps(synthesis["messages"]))
                self.assertTrue(all(d["function"]["name"] in ab.L1_TOOL_NAMES for d in synthesis.get("tools", [])))
                ts_states = [e["state"] for e in evs_b if e.get("type") == "tool_status" and e.get("tool_name") == "read_screen_context"]
                self.assertEqual(ts_states, ["running", "degraded"])
                segs_b = [e["segment"] for e in evs_b if e.get("type") == "segment"]
                done_b = [e for e in evs_b if e.get("type") == "done"][0]
                self.assertGreaterEqual(len(segs_b), 1)
                for s in segs_b + done_b["segments"]:
                    self.assertNotIn("高数", s["zh"])
                    self.assertNotIn("习题集", s["zh"])
                    self.assertIn("看不到", s["zh"])
                # Verify SQLite persistence stored the GUARDED reply, NOT the fabricated one!
                with contextlib.closing(sqlite3.connect(str(app.db_path))) as conn:
                    rows = conn.execute(
                        "SELECT assistant_raw, segments_json FROM dialogue_turns ORDER BY id DESC LIMIT 1"
                    ).fetchall()
                self.assertTrue(rows)
                persisted_raw, persisted_segs = rows[0]
                self.assertNotIn("高数", persisted_raw)
                self.assertNotIn("高数", persisted_segs)
                self.assertIn("看不到", persisted_raw)
                self.assertIn("看不到", persisted_segs)

                # (e2) Honest LLM reply passes through unchanged
                reply_mode["mode"] = "honest"
                st_h, evs_h = _invoke_ndjson(app, "/api/chat/stream", {"message": "现在再来看看屏幕", "client_id": "pet-main"})
                self.assertEqual(st_h, 200)
                app.wait_for_extractions(timeout=2.0)
                done_h = [e for e in evs_h if e.get("type") == "done"][0]
                self.assertEqual(done_h["segments"][0]["zh"], "抱歉，现在录屏权限未生效，我看不到你的屏幕，请截图发给我。")

                # (a) Online L2 with real frame & vision success -> live streaming grounded reply
                clock["now"] += 20.0
                _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen",
                    {
                        "client_id": "pet-main",
                        "captured_at": clock["now"],
                        "screen_mode": "L2",
                        "frontmost_app": {"bundle_id": "com.apple.Terminal", "app_name": "Terminal", "window_title": "pytest"},
                        "capture_degraded": False,
                        "permission_denied": False,
                    },
                )
                _drain_subscriber(sub_pet)
                reply_mode["mode"] = "grounded"
                calls_before = len(pool.chat_calls)
                th_ok = _spawn_capture_responder("ok")
                st_g, evs_g = _invoke_ndjson(app, "/api/chat/stream", {"message": "看看我桌面上有什么", "client_id": "pet-main"})
                th_ok.join(timeout=1.5)
                self.assertEqual(st_g, 200)
                app.wait_for_extractions(timeout=2.0)
                ts_g = [e["state"] for e in evs_g if e.get("type") == "tool_status" and e.get("tool_name") == "read_screen_context"]
                self.assertEqual(ts_g, ["running", "completed"])
                segs_g = [e["segment"] for e in evs_g if e.get("type") == "segment"]
                self.assertTrue(segs_g and "Terminal" in segs_g[0]["zh"])
                self.assertEqual(pool.vision_calls, [])
                self.assertEqual(len(pool.chat_calls) - calls_before, 1)
                self.assertTrue(pool.chat_calls[-1]["stream"])
            finally:
                app.close()

    # ------------------------------------------------------------------
    # AC05: Pet-priority audio lease & no pet-main-native lease hijack
    # ------------------------------------------------------------------
    def test_ac05_pet_priority_audio_lease_and_no_native_lease_hijack(self) -> None:
        clock = {"now": 1_850_000_000.0}
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac05_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"])
            hub = app.realtime_hub
            try:
                # 1) Sole cold-start pet-main-native gets Plan A lease (epoch=1, immutable suite_task10 compat)
                ok_n, sub_n, frames_n = hub.subscribe("pet-main-native", "studio")
                self.assertTrue(ok_n)
                self.assertEqual(frames_n[0]["payload"]["audio_lease"]["owner_client_id"], "pet-main-native")
                self.assertEqual(hub.current_lease_epoch, 1)

                # Even while holding cold-start lease alone, proactive target must NEVER be pet-main-native
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L4"})
                st_only_n, b_only_n = hub.handle_proactive_trigger({"event_type": "visual_change", "screen_mode": "L4"})
                self.assertEqual(st_only_n, 200)
                self.assertIsNone(b_only_n["audio_target_client_id"])

                # 2) Immediately yields when studio-1 subscribes
                ok_s1, sub_s1, frames_s1 = hub.subscribe("studio-1", "studio")
                self.assertTrue(ok_s1)
                self.assertEqual(frames_s1[0]["payload"]["audio_lease"]["owner_client_id"], "studio-1")
                self.assertEqual(hub.current_lease_epoch, 2)

                # 3) Without any pet online, studio-1 keeps lease (even with studio-2 & pet-main-native present)
                ok_s2, sub_s2, _ = hub.subscribe("studio-2", "studio")
                self.assertTrue(ok_s2)
                st_np, b_np = hub.handle_proactive_trigger({"event_type": "visual_change", "screen_mode": "L4"})
                self.assertEqual((st_np, b_np["audio_target_client_id"]), (200, "studio-1"))

                # 4) Subscribe pet-main; studio-1 still holds active lease -> screen_proactive switches to pet-main!
                ok_p, sub_p, _ = hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_p)
                self.assertEqual(hub.owner_client_id, "studio-1")
                epoch_before = hub.current_lease_epoch
                _drain_subscriber(sub_p)
                _drain_subscriber(sub_s1)

                st_l4, b_l4 = hub.handle_proactive_trigger(
                    {"client_id": "pet-main", "event_type": "visual_change", "screen_mode": "L4"}
                )
                self.assertEqual(st_l4, 200)
                self.assertEqual(b_l4["audio_target_client_id"], "pet-main")
                self.assertEqual(b_l4["lease_epoch"], epoch_before + 1)
                self.assertEqual(hub.owner_client_id, "pet-main")
                evs_p = _drain_subscriber(sub_p)
                ev_types = [e["type"] for e in evs_p]
                self.assertIn("audio_lease_changed", ev_types)
                self.assertIn("proactive_utterance", ev_types)
                self.assertLess(ev_types.index("audio_lease_changed"), ev_types.index("proactive_utterance"))

                # Second trigger while pet-main already owns lease -> NO spurious epoch bump
                ep_owned = hub.current_lease_epoch
                _drain_subscriber(sub_p)
                st_l4_2, b_l4_2 = hub.handle_proactive_trigger(
                    {"client_id": "pet-main", "event_type": "visual_change", "screen_mode": "L3"}
                )
                self.assertEqual((st_l4_2, b_l4_2["audio_target_client_id"]), (200, "pet-main"))
                self.assertEqual(b_l4_2["lease_epoch"], ep_owned)
                self.assertNotIn("audio_lease_changed", [e["type"] for e in _drain_subscriber(sub_p)])

                # 5) Release handoff skips pet-main-native; hands off to pet-main when studio-1 releases
                hub.update_lease(client_id="studio-1", client_kind="studio", action="acquire", reason="test")
                self.assertEqual(hub.owner_client_id, "studio-1")
                hub.unsubscribe(sub_s2)
                hub.update_lease(client_id="studio-1", client_kind="studio", action="release", reason="test")
                self.assertEqual(hub.owner_client_id, "pet-main")

                # When only pet-main-native remains, release leaves owner empty
                hub.unsubscribe(sub_s1)
                hub.update_lease(client_id="pet-main", client_kind="pet", action="release", reason="test")
                self.assertEqual(hub.owner_client_id, "")

                # 6) Expired-lease / post-epoch pet-main-native reconnect does NOT get lease
                hub.unsubscribe(sub_p)
                hub.unsubscribe(sub_n)
                clock["now"] += 300.0
                ok_n2, sub_n2, frames_n2 = hub.subscribe("pet-main-native", "studio")
                self.assertTrue(ok_n2)
                self.assertEqual(frames_n2[0]["payload"]["audio_lease"]["owner_client_id"], "")
                self.assertEqual(hub.owner_client_id, "")
                hub.unsubscribe(sub_n2)
            finally:
                app.close()

        # Swift cold-start yield to pet-main too (separate fresh hub)
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac05b_") as td:
            app2 = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"])
            try:
                app2.realtime_hub.subscribe("pet-main-native", "studio")
                self.assertEqual(app2.realtime_hub.owner_client_id, "pet-main-native")
                _, _, f_pet = app2.realtime_hub.subscribe("pet-main", "pet")
                self.assertEqual(f_pet[0]["payload"]["audio_lease"]["owner_client_id"], "pet-main")
            finally:
                app2.close()

        # Swift contract checks
        sup = (PET_SRC_DIR / "BackendSupervisor.swift").read_text(encoding="utf-8")
        delegate = (PET_SRC_DIR / "PetAppDelegate.swift").read_text(encoding="utf-8")
        status_src = (PET_SRC_DIR / "StatusBarController.swift").read_text(encoding="utf-8")
        fetch_fn = _extract_swift_block(sup, r"public\s+func\s+fetchSyncState\(")
        self.assertIn("handleObservedLease(lease)", fetch_fn)
        self.assertIn('reason: "enter_l4"', delegate)
        self.assertIn("acquireOrRenewLease(", delegate)
        close_fn = _extract_swift_block(status_src, r"public\s+func\s+windowWillClose\(")
        self.assertIn('loadHTMLString("", baseURL: nil)', close_fn)
        self.assertIn("closing.contentView = nil", close_fn)

    # ------------------------------------------------------------------
    # AC06: L4 resilience, watchdog, focus restore & frontend self-heal
    # ------------------------------------------------------------------
    def test_ac06_l4_resilience_watchdog_focus_restore_and_frontend_self_heal(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")

        # Confirm healIdleErrorStateBeforeProactive is on line 1 of onProactiveUtterance in index.html
        self.assertRegex(
            html,
            r"onProactiveUtterance:\s*\([^)]*\)\s*=>\s*\{\s*healIdleErrorStateBeforeProactive\(dialogueController\);",
        )

        # 1) Bare jsc unit probe: ensurePetAudioContextAwakeForSpeech + healIdleErrorStateBeforeProactive + blocked audio bubble
        extracted = "\n\n".join(
            _extract_js_function(html, fn)
            for fn in (
                "scheduleProactiveBubbleFade",
                "hidePetBubbleUI",
                "showPetBubbleSpokenText",
                "notifyPetTransientNotice",
                "setAudioRecoverBannerVisible",
                "syncPetBlockedAudioBubbleUI",
                "handleRecoverBlockedAudio",
                "handlePetBubbleCardClickUI",
                "healIdleErrorStateBeforeProactive",
                "ensurePetAudioContextAwakeForSpeech",
            )
        )
        probe = f"""
        {_js_mock_dom_preamble()}
        let isPetMode = true;
        let audioActivitySyncReady = true;
        const uiState = {{ showJa: false }};
        const petViewState = {{
          screenMode: 'L4',
          focusMode: 'normal',
          globalMuted: false,
          bubbleVisible: false,
          bubbleIsProactive: false,
          bubbleIsAudioBlocked: false,
          audioRecoverInFlight: false,
          permissionAlertUntilMs: 0,
          bubbleTagLabel: '',
          proactiveBubbleTimer: null,
          activeProactiveId: null,
          activeProactiveExpiresAtSec: 0,
          activeProactiveFromController: false,
        }};
        let miniInputOpened = 0;
        const unlockArgs = [];
        let retryCalls = 0;
        let failFirstRetry = true;
        const toasts = [];
        const dialogueController = {{
          state: 'error',
          _activeTurnContext: null,
          setPendingProactiveReplyToId: () => {{}},
          clearActiveProactiveUtterance: () => {{}},
          getCurrentSubtitle: () => null,
        }};
        let audioBus = {{
          audioCtx: null,
          unlockAudio: (opts) => {{
            unlockArgs.push(opts);
            if (opts && opts.allowCreate) {{
              audioBus.audioCtx = {{ state: 'running', resume: () => Promise.resolve() }};
            }}
          }},
          retryBlockedAudio: () => {{
            retryCalls += 1;
            if (failFirstRetry) {{
              failFirstRetry = false;
              return Promise.reject(new Error('gesture_needed'));
            }}
            return Promise.resolve();
          }},
        }};
        function formatEmotionBadge(e) {{ return {{ text: String(e || 'neutral') }}; }}
        function refreshPetTopStackPlacement() {{}}
        function computePetAlphaMaskUI() {{}}
        function getActiveProactiveId() {{ return petViewState.activeProactiveId; }}
        function renderProactiveReplyBanner() {{}}
        function setPetMiniInputVisibleUI() {{ miniInputOpened += 1; }}
        function showToast(m) {{ toasts.push(m); }}

        {extracted}

        // AudioContext awake creation
        const awakeCreated = ensurePetAudioContextAwakeForSpeech(true);
        const awakeAlreadyRunning = ensurePetAudioContextAwakeForSpeech(true);
        const awakeFalse = ensurePetAudioContextAwakeForSpeech(false);

        // Heal idle error state
        const healIdle = healIdleErrorStateBeforeProactive(dialogueController);
        const stateAfterHeal = dialogueController.state;
        dialogueController.state = 'error';
        dialogueController._activeTurnContext = {{ id: 'active' }};
        const healBusy = healIdleErrorStateBeforeProactive(dialogueController);
        const stateWhenBusy = dialogueController.state;
        dialogueController._activeTurnContext = null;
        dialogueController.state = 'speaking';
        const healSpeaking = healIdleErrorStateBeforeProactive(dialogueController);

        // Blocked audio bubble yields to active permission alert
        petViewState.permissionAlertUntilMs = Date.now() + 8000;
        setAudioRecoverBannerVisible(true);
        const yieldedToAlert = !petViewState.bubbleIsAudioBlocked;
        petViewState.permissionAlertUntilMs = 0;

        // Blocked audio bubble displays, retry failure keeps it clickable, second click recovers!
        setAudioRecoverBannerVisible(true);
        const blockedShown = petViewState.bubbleVisible && petViewState.bubbleIsAudioBlocked;
        handlePetBubbleCardClickUI();
        Promise.resolve().then(() => Promise.resolve()).then(() => {{
          const afterFailRetry = {{
            retryCalls,
            miniInputOpened,
            stillBlocked: petViewState.bubbleIsAudioBlocked,
          }};
          handlePetBubbleCardClickUI();
          return Promise.resolve().then(() => Promise.resolve()).then(() => {{
            print(JSON.stringify({{
              unlockArgs,
              awakeCreated,
              awakeAlreadyRunning,
              awakeFalse,
              healIdle,
              stateAfterHeal,
              healBusy,
              stateWhenBusy,
              healSpeaking,
              yieldedToAlert,
              blockedShown,
              afterFailRetry,
              finalRetryCalls: retryCalls,
              finalMiniInputOpened: miniInputOpened,
              finalBlocked: petViewState.bubbleIsAudioBlocked,
              recoverBtnHidden: $('btnAudioRecover').classList.contains('hidden'),
            }}));
          }});
        }});
        """
        res = _run_jsc(probe)
        self.assertEqual(res["unlockArgs"], [{"allowCreate": True}, {"allowCreate": True}])
        self.assertTrue(res["awakeCreated"])
        self.assertFalse(res["awakeAlreadyRunning"])
        self.assertFalse(res["awakeFalse"])
        self.assertTrue(res["healIdle"])
        self.assertEqual(res["stateAfterHeal"], "idle")
        self.assertFalse(res["healBusy"])
        self.assertEqual(res["stateWhenBusy"], "error")
        self.assertFalse(res["healSpeaking"])
        self.assertTrue(res["yieldedToAlert"])
        self.assertTrue(res["blockedShown"])
        self.assertEqual(res["afterFailRetry"]["retryCalls"], 1)
        self.assertEqual(res["afterFailRetry"]["miniInputOpened"], 0)
        self.assertTrue(res["afterFailRetry"]["stillBlocked"])
        self.assertEqual(res["finalRetryCalls"], 2)
        self.assertEqual(res["finalMiniInputOpened"], 0)
        self.assertFalse(res["finalBlocked"])
        self.assertTrue(res["recoverBtnHidden"])

        # 2) Real js/dialogue-controller.js integration via jsc -m
        fn_heal = _extract_js_function(html, "healIdleErrorStateBeforeProactive")
        dc_path = json.dumps(str(JS_DIR / "dialogue-controller.js"))
        mod_probe = f"""
        import {{ DialogueController }} from {dc_path};
        {fn_heal}
        let playCalls = [];
        let dc = null;
        dc = new DialogueController({{
          clientId: 'pet-main',
          clientKind: 'pet',
          onProactiveUtterance: () => {{
            healIdleErrorStateBeforeProactive(dc);
          }},
        }});
        dc._playAuxiliarySegments = (segs, opts) => {{
          playCalls.push({{ count: segs.length, shouldSpeak: opts.shouldSpeak, commitHistory: opts.commitHistory }});
          return Promise.resolve();
        }};
        dc.state = 'error';
        dc._activeTurnContext = null;
        dc.ingestSseEvent('proactive_utterance', {{
          utterance_id: 'u_heal_1',
          audio_target_client_id: 'pet-main',
          should_speak: true,
          lease_epoch: 3,
          segments: [{{ zh: '测试自愈', ja: 'テスト', emotion: 'neutral', lang: 'ja' }}],
        }});
        const stateAfterIdleErr = dc.state;

        dc.state = 'error';
        dc._activeTurnContext = {{ id: 'turn_active' }};
        dc.ingestSseEvent('proactive_utterance', {{
          utterance_id: 'u_heal_2',
          audio_target_client_id: 'pet-main',
          should_speak: true,
          lease_epoch: 3,
          segments: [{{ zh: '不应打断', ja: 'テスト', emotion: 'neutral', lang: 'ja' }}],
        }});
        print(JSON.stringify({{
          playCalls,
          stateAfterIdleErr,
          stateAfterBusyErr: dc.state,
        }}));
        """
        mres = _run_jsc(mod_probe, module=True)
        self.assertEqual(mres["stateAfterIdleErr"], "idle")
        self.assertEqual(mres["playCalls"], [{"count": 1, "shouldSpeak": True, "commitHistory": False}])
        self.assertEqual(mres["stateAfterBusyErr"], "error")

        # 3) Swift contract checks
        contracts = (PET_SRC_DIR / "PetContracts.swift").read_text(encoding="utf-8")
        perc = (PET_SRC_DIR / "ScreenPerceptionEngine.swift").read_text(encoding="utf-8")
        delegate = (PET_SRC_DIR / "PetAppDelegate.swift").read_text(encoding="utf-8")
        bridge = (PET_SRC_DIR / "PetWebBridge.swift").read_text(encoding="utf-8")
        sup = (PET_SRC_DIR / "BackendSupervisor.swift").read_text(encoding="utf-8")

        self.assertIn("maxSpeakingDurationSeconds: TimeInterval = 45.0", contracts)
        self.assertIn("speakingStartedAt: Date?", contracts)
        self.assertIn("isSpeakingEffectively(", contracts)
        self.assertIn("com.megumin.desktop-pet", contracts)
        self.assertIn("proactiveTriggerTimeoutSeconds: TimeInterval = 30.0", perc)
        self.assertIn("superModeMaxSpeechDurationSeconds", perc)
        self.assertIn("armSuperModeSpeechWatchdog()", perc)
        self.assertIn("handleSuperModeSpeechWatchdogExpired(", perc)
        self.assertIn("func nudgeSuperModeNow()", perc)
        self.assertIn("sampledRawApp.bundleId == PetConstants.bundleIdentifier", perc)
        self.assertIn("lastFrontmostApp", perc)
        self.assertIn("(wasSpeaking || superModeObservedSpeechStart) && !normalized.isSpeaking", perc)
        self.assertIn("runWithExternalFocusRestore", delegate)
        self.assertIn("NSWorkspace.shared.frontmostApplication", delegate)
        self.assertIn("previousApp?.activate()", delegate)
        self.assertIn("nudgeSuperModeNow()", delegate)
        self.assertIn("didStartProvisionalNavigation", bridge)
        self.assertIn("onDidStartProvisionalNavigation?()", bridge)
        self.assertIn("func resetLocalActivityBusyState()", sup)
        self.assertIn("func resetLocalActivityBusyState()", perc)

    # ------------------------------------------------------------------
    # AC07: Thinking token headroom, single-pass fallback & clean visual_gist
    # ------------------------------------------------------------------
    def test_ac07_thinking_token_headroom_single_pass_fallback_and_clean_visual_gist(self) -> None:
        ab = _AGENT_BRAIN_MOD
        png_b64 = _make_minimal_png_b64(b"AbCd1234EfGh5678IjKl9012MnOp3456QrSt7890")
        clock = {"now": 1_860_000_000.0}

        # 1) HeliumVisionClient proactive_compact=True: Helium -> 640, Flash -> 384
        vpool = _RecordingPool(vision_responder=lambda _p, _i: "测试画面变化")
        vclient = ab.HeliumVisionClient(pool=vpool)
        vclient.analyze_images(
            [{"mime_type": "image/png", "data_b64": png_b64}],
            user_question="变化",
            api_key=FAKE_GEMINI_KEY,
            vision_model="gemini-helium",
            proactive_compact=True,
        )
        vclient.analyze_images(
            [{"mime_type": "image/png", "data_b64": png_b64}],
            user_question="变化",
            api_key=FAKE_GEMINI_KEY,
            vision_model="gemini-3.6-flash",
            proactive_compact=True,
        )
        self.assertEqual(vpool.vision_calls[0]["payload"]["generationConfig"]["maxOutputTokens"], 640)
        self.assertEqual(vpool.vision_calls[1]["payload"]["generationConfig"]["maxOutputTokens"], 384)

        # 2) Single-pass budget. No second upload, other model or fabricated speech on failure.
        sp_seq: list[Any] = [
            # 1: Helium single-pass success
            json.dumps({"visual_gist": "H画面", "segments": [{"ja": "よし！", "zh": "H成功", "emotion": "proud", "lang": "ja"}]}),
            # 2: Flash single-pass success
            json.dumps({"visual_gist": "F画面", "segments": [{"ja": "よし！", "zh": "F成功", "emotion": "proud", "lang": "ja"}]}),
            # 3: HTTP error, 4: empty response, 5: truncated JSON.
            (500, {"Content-Type": "application/json"}, b'{"error":"boom"}'),
            "",
            (
                200,
                {"Content-Type": "application/json"},
                json.dumps(
                    {
                        "candidates": [
                            {
                                "finishReason": "MAX_TOKENS",
                                "content": {"parts": [{"text": '{"visual_gist":"半截","segments":[{"zh":"截断'}]},
                            }
                        ]
                    },
                    ensure_ascii=False,
                ).encode("utf-8"),
            ),
            # 6: transport exception containing fake credentials and raw image bytes
            OSError(f"boom key={FAKE_GEMINI_KEY} img=data:image/png;base64,{png_b64} raw={png_b64}"),
        ]
        pool = _RecordingPool(vision_responder=lambda _p, i: sp_seq[i - 1])
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac07_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool, default_model_profile="gemini_flash")
            try:
                def _stage() -> str:
                    st, res = _invoke_json(
                        app, "POST", "/api/attachments/stage", {"mime_type": "image/png", "data_b64": png_b64, "source": "screen_auto"}
                    )
                    self.assertEqual(st, 200)
                    return str(res["attachment_id"])

                # Helium 1024
                seg_h, mh = app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L4", "attachment_id": _stage()},
                    llm_client_inst=app.llm_client,
                    model_profile="gemini_helium",
                    now_ts=clock["now"],
                )
                self.assertTrue(mh["single_pass_multimodal"])
                self.assertEqual(pool.vision_calls[0]["payload"]["generationConfig"]["maxOutputTokens"], 1024)

                # Flash (3.8 Flash) 1024 + LOW
                seg_f, mf = app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L4", "attachment_id": _stage()},
                    llm_client_inst=app.llm_client,
                    model_profile="gemini_flash",
                    now_ts=clock["now"],
                )
                self.assertTrue(mf["single_pass_multimodal"])
                self.assertEqual(pool.vision_calls[1]["payload"]["generationConfig"]["maxOutputTokens"], 1024)
                self.assertEqual(pool.vision_calls[1]["payload"]["generationConfig"]["thinkingConfig"]["thinkingLevel"], "LOW")

                self.assertEqual((seg_h[0]["zh"], seg_f[0]["zh"]), ("H成功", "F成功"))
                self.assertEqual(mh["proactive_memory_candidate"]["visual_gist"], "H画面")
                self.assertEqual(mf["proactive_memory_candidate"]["visual_gist"], "F画面")
                self.assertIn("/models/gemini-helium:generateContent", pool.vision_calls[0]["url"])
                self.assertIn("/models/gemini-3.8-flash:generateContent", pool.vision_calls[1]["url"])
                self.assertEqual(len(pool.vision_calls), 2)
                buf_log = io.StringIO()
                with contextlib.redirect_stdout(buf_log), contextlib.redirect_stderr(buf_log):
                    for profile, model, code in (
                        ("gemini_flash", "gemini-3.8-flash", "VISION_UNAVAILABLE"),
                        ("gemini_helium", "gemini-helium", "VISION_UNAVAILABLE"),
                        ("gemini_helium", "gemini-helium", "VISION_UNAVAILABLE"),
                        ("gemini_flash", "gemini-3.8-flash", "VISION_NET_ERROR"),
                    ):
                        before = len(pool.vision_calls)
                        segs, failed = app.agent_brain.generate_proactive_segments(
                            {"event_type": "visual_change", "screen_mode": "L4", "attachment_id": _stage()},
                            llm_client_inst=app.llm_client, model_profile=profile, now_ts=clock["now"],
                        )
                        self.assertEqual(segs, [])
                        self.assertEqual(failed["error_code"], code)
                        self.assertFalse(failed.get("used_vision"))
                        self.assertNotIn("proactive_memory_candidate", failed)
                        self.assertEqual(len(pool.vision_calls), before + 1)
                        self.assertIn(f"/models/{model}:generateContent", pool.vision_calls[-1]["url"])
                        self.assertEqual(pool.chat_calls, [])
                        self.assertNotIn(FAKE_GEMINI_KEY, str(failed))
                        self.assertNotIn(png_b64, str(failed))
                logs = buf_log.getvalue()
                self.assertIn("http_500", logs)
                self.assertIn("MAX_TOKENS", logs)
                self.assertNotIn(FAKE_GEMINI_KEY, logs)
                self.assertNotIn(png_b64, logs)
                for call in pool.vision_calls:
                    parts = call["payload"]["contents"][0]["parts"]
                    self.assertEqual([p["inlineData"]["data"] for p in parts if "inlineData" in p], [png_b64])

                # Gemini text-only events retain their own token budget.
                app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L4", "event_context": "测试Gemini"},
                    llm_client_inst=app.llm_client,
                    model_profile="gemini_flash",
                    now_ts=clock["now"],
                )
                self.assertEqual(pool.chat_calls[-1]["payload"]["max_tokens"], 768)
                self.assertEqual(pool.chat_calls[-1]["payload"]["model"], "gemini-3.8-flash")

                # DeepSeek proactive chat max_tokens=384
                app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L4", "event_context": "测试DeepSeek"},
                    llm_client_inst=app.llm_client,
                    model_profile="deepseek",
                    now_ts=clock["now"],
                )
                self.assertEqual(pool.chat_calls[-1]["payload"]["max_tokens"], 384)
            finally:
                app.close()

        # 3) A failed first frame never becomes speech or a reusable observation.
        pool_err = _RecordingPool(vision_responder=lambda _p, _i: OSError("network unreachable"))
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac07_err_") as td:
            app_e = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool_err, default_model_profile="gemini_flash")
            try:
                _invoke_json(app_e, "POST", "/api/sync/state", {"screen_mode": "L4", "model_profile": "gemini_flash"})
                app_e.realtime_hub.subscribe("pet-main", "pet")
                _, att = _invoke_json(
                    app_e, "POST", "/api/attachments/stage", {"mime_type": "image/png", "data_b64": png_b64, "source": "screen_auto"}
                )
                st_tr, body_tr = _invoke_json(
                    app_e,
                    "POST",
                    "/api/proactive/trigger",
                    {
                        "client_id": "pet-main",
                        "event_type": "visual_change",
                        "screen_mode": "L4",
                        "attachment_id": att["attachment_id"],
                        "app_name": "IINA",
                        "bundle_id": "com.colliderli.iina",
                        "window_title": "match.mkv",
                        "event_context": "IINA 机械事件上下文_绝不能冒充visual_gist",
                    },
                )
                self.assertEqual(st_tr, 200)
                self.assertFalse(body_tr["accepted"])
                self.assertEqual(body_tr["skip_reason"], "VISION_NET_ERROR")
                self.assertFalse(body_tr.get("segments"))
                self.assertEqual(len(pool_err.vision_calls), 1)
                self.assertIn("/models/gemini-3.8-flash:generateContent", pool_err.vision_calls[0]["url"])
                self.assertEqual(pool_err.chat_calls, [])
                self.assertEqual(len(app_e.agent_brain.proactive_memory), 0)
                self.assertEqual(app_e.agent_brain.proactive_coalescer.pending_count(), 0)

                # Subsequent static frame (< 45s) with reuse_last_vision=True must NOT reuse failed frame
                clock["now"] += 10.0
                _, meta_next = app_e.agent_brain.generate_proactive_segments(
                    {
                        "event_type": "visual_change",
                        "screen_mode": "L4",
                        "app_name": "IINA",
                        "bundle_id": "com.colliderli.iina",
                        "window_title": "match.mkv",
                        "reuse_last_vision": True,
                        "frame_diff_score": 0.002,
                        "event_context": "静态帧",
                    },
                    llm_client_inst=app_e.llm_client,
                    model_profile="gemini_flash",
                    now_ts=clock["now"],
                )
                self.assertFalse(meta_next["reused_last_vision"])
                self.assertEqual(meta_next["proactive_memory_candidate"]["visual_gist"], "")
            finally:
                app_e.close()

    # ------------------------------------------------------------------
    # AC08: Cross-end state machine & recovery integration
    # ------------------------------------------------------------------
    def test_ac08_cross_end_state_machine_and_recovery_integration(self) -> None:
        clock = {"now": 1_870_000_000.0}
        png_b64 = _make_minimal_png_b64(b"recover_frame_xyz")
        pool = _RecordingPool(
            vision_responder=lambda _p, _i: "Safari 打开了官方文档页面",
            chat_responder=lambda _p, _i: [
                {"ja": "公式ドキュメントですね！", "zh": "看到你的 Safari 正开着官方文档呢！", "emotion": "happy", "lang": "ja"}
            ],
        )
        with tempfile.TemporaryDirectory(prefix="megumin_t14_ac08_") as td:
            app = _IsolatedApp(pathlib.Path(td), now_fn=lambda: clock["now"], pool=pool)
            hub = app.realtime_hub
            try:
                # 1) L4 & silent_bubble are independent (L4 can stay silent; muting under L4 stays in L4)
                _, s_mute = _invoke_json(
                    app, "POST", "/api/sync/state", {"screen_mode": "L2", "pet_focus_mode": "silent_bubble", "global_muted": True}
                )
                self.assertEqual((s_mute["screen_mode"], s_mute["pet_focus_mode"], s_mute["global_muted"]), ("L2", "silent_bubble", True))
                _, s_l4 = _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L4"})
                self.assertEqual((s_l4["screen_mode"], s_l4["pet_focus_mode"], s_l4["global_muted"]), ("L4", "silent_bubble", True))
                _, s_l4_unmute = _invoke_json(app, "POST", "/api/sync/state", {"pet_focus_mode": "normal", "global_muted": False})
                self.assertEqual((s_l4_unmute["screen_mode"], s_l4_unmute["pet_focus_mode"], s_l4_unmute["global_muted"]), ("L4", "normal", False))
                _, s_l4_remute = _invoke_json(app, "POST", "/api/sync/state", {"pet_focus_mode": "silent_bubble"})
                self.assertEqual((s_l4_remute["screen_mode"], s_l4_remute["pet_focus_mode"]), ("L4", "silent_bubble"))
                _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L2", "pet_focus_mode": "normal", "global_muted": False})

                # 2) Lease preemption & recovery after pet disconnect
                _, sub_s, _ = hub.subscribe("studio-1", "studio")
                _, sub_p, _ = hub.subscribe("pet-main", "pet")
                self.assertEqual(hub.owner_client_id, "studio-1")
                _, b_pro = hub.handle_proactive_trigger({"event_type": "visual_change", "screen_mode": "L4"})
                self.assertEqual(b_pro["audio_target_client_id"], "pet-main")
                hub.unsubscribe(sub_p)
                hub.update_lease(client_id="studio-1", client_kind="studio", action="acquire", reason="studio_resume")
                self.assertEqual(hub.owner_client_id, "studio-1")
                _, sub_p2, _ = hub.subscribe("pet-main", "pet")

                # 3) Permission denied -> >=15s expiry / recovery -> live capture succeeds
                _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen",
                    {
                        "client_id": "pet-main",
                        "captured_at": clock["now"],
                        "screen_mode": "L2",
                        "frontmost_app": {"bundle_id": "com.apple.Safari", "app_name": "Safari", "window_title": ""},
                        "capture_degraded": True,
                        "permission_denied": True,
                    },
                )
                r_den = app.agent_brain.execute_l1_tool("read_screen_context", {}, now_ts=clock["now"] + 2.0)
                self.assertFalse(r_den["can_see_screen_content"])
                self.assertTrue(r_den["visual_skipped"])

                clock["now"] += 20.0  # >= 15s shortcut window expired
                _drain_subscriber(sub_p2)

                def _reply_ok() -> None:
                    dl = time.monotonic() + 2.0
                    while time.monotonic() < dl:
                        for ev in _drain_subscriber(sub_p2):
                            if ev.get("type") == "screen_capture_requested":
                                _invoke_json(
                                    app,
                                    "POST",
                                    "/api/perception/screen_frame",
                                    {
                                        "client_id": "pet-main",
                                        "request_id": ev["payload"]["request_id"],
                                        "ok": True,
                                        "mime_type": "image/png",
                                        "data_b64": png_b64,
                                        "width": 32,
                                        "height": 32,
                                    },
                                )
                                return
                        time.sleep(0.01)

                th = threading.Thread(target=_reply_ok, daemon=True)
                th.start()
                st_rec, evs_rec = _invoke_ndjson(app, "/api/chat/stream", {"message": "看我的屏幕", "client_id": "pet-main"})
                th.join(timeout=1.5)
                self.assertEqual(st_rec, 200)
                app.wait_for_extractions(timeout=2.0)
                done_rec = [e for e in evs_rec if e.get("type") == "done"][0]
                self.assertIn("Safari", done_rec["segments"][0]["zh"])
                hub.unsubscribe(sub_p2)
                hub.unsubscribe(sub_s)
            finally:
                app.close()

        # 4) Bare jsc integrated flow: denied switch -> alert -> remote sync echo -> error heal -> recovery switch
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        extracted = "\n\n".join(
            _extract_js_function(html, fn)
            for fn in (
                "scheduleProactiveBubbleFade",
                "hidePetBubbleUI",
                "showPetBubbleSpokenText",
                "notifyPetTransientNotice",
                "showPetScreenPermissionAlertUI",
                "applyPetScreenModeUI",
                "handleRemoteSyncStateUI",
                "handleMeguminNativeEvent",
                "healIdleErrorStateBeforeProactive",
            )
        )
        probe = f"""
        {_js_mock_dom_preamble()}
        let isPetMode = true;
        const uiState = {{ showJa: false, selectedModelProfile: 'deepseek' }};
        const petViewState = {{
          screenMode: 'L2',
          focusMode: 'silent_bubble',
          globalMuted: true,
          bubbleVisible: false,
          bubbleIsProactive: false,
          bubbleIsAudioBlocked: false,
          permissionAlertUntilMs: 0,
          bubbleTagLabel: '',
          proactiveBubbleTimer: null,
          activeProactiveId: null,
          activeProactiveExpiresAtSec: 0,
          activeProactiveFromController: false,
        }};
        let awakeCalls = 0;
        const dialogueController = {{
          state: 'error',
          _activeTurnContext: null,
          _petFocusMode: 'silent_bubble',
          _globalMuted: true,
          updateSyncState: () => Promise.resolve({{ ok: true }}),
          acquireAudioLease: () => Promise.resolve({{ ok: true }}),
          clearActiveProactiveUtterance: () => {{}},
          getCurrentSubtitle: () => null,
        }};
        function formatEmotionBadge(e) {{ return {{ text: String(e || 'neutral') }}; }}
        function refreshPetTopStackPlacement() {{}}
        function computePetAlphaMaskUI() {{}}
        function syncPetMuteButtonUI() {{}}
        function getActiveProactiveId() {{ return null; }}
        function ensurePetAudioContextAwakeForSpeech(w) {{ if (w) awakeCalls += 1; return true; }}
        function setModelProfileUI() {{}}
        function setVoiceLangModeUI() {{}}
        function applyCostumeStateUI() {{}}
        function setPetMiniInputVisibleUI() {{}}
        function scheduleNextPetAlphaMaskTick() {{}}
        function applyPetViewportLayoutUI() {{}}
        function setPetFocusMuteModeUI() {{ return Promise.resolve(); }}
        function showToast() {{}}

        {extracted}

        // Denied L4 switch + alert + remote settings_changed echo (respects mute; does not force unmute)
        handleMeguminNativeEvent({{
          detail: {{ type: 'applyMenuAction', action: 'setScreenMode', payload: {{ screenMode: 'L4', forceWarn: false, silent: true, permissionDenied: true }} }},
        }});
        const mutePreservedOnDenied = petViewState.focusMode === 'silent_bubble' && petViewState.globalMuted === true;
        handleMeguminNativeEvent({{
          detail: {{ type: 'screenPermissionAlert', mode: 'L4', message: '⚠️ 录屏权限未生效' }},
        }});
        handleRemoteSyncStateUI({{ screen_mode: 'L4', pet_focus_mode: 'normal', global_muted: false }}, {{ event: 'settings_changed' }});
        const alertSurvivedEcho = petViewState.bubbleVisible && $('petBubbleTextZh').textContent.includes('录屏权限未生效');
        const muteCleared = petViewState.focusMode === 'normal' && petViewState.globalMuted === false;

        // Error state healed
        const healed = healIdleErrorStateBeforeProactive(dialogueController);

        // After alert expires, granted re-switch shows L4 notice & wakes audio when unmuted
        __advanceMs(8500);
        petViewState.permissionAlertUntilMs = 0;
        petViewState.screenMode = 'L2';
        handleMeguminNativeEvent({{
          detail: {{ type: 'applyMenuAction', action: 'setScreenMode', payload: {{ screenMode: 'L4' }} }},
        }});
        print(JSON.stringify({{
          alertSurvivedEcho,
          mutePreservedOnDenied,
          muteCleared,
          healed,
          dcState: dialogueController.state,
          awakeCalls,
          recoveredTag: $('petBubbleEmotionTag').textContent,
        }}));
        """
        res = _run_jsc(probe)
        self.assertTrue(res["alertSurvivedEcho"])
        self.assertTrue(res["mutePreservedOnDenied"])
        self.assertTrue(res["muteCleared"])
        self.assertTrue(res["healed"])
        self.assertEqual(res["dcState"], "idle")
        self.assertEqual(res["awakeCalls"], 1)
        self.assertIn("L4", res["recoveredTag"])

        # 5) Bare jsc verification of clipboard image paste enhancement (items/files + native fallback + paste events)
        paste_extracted = "\n\n".join(
            _extract_js_function(html, fn)
            for fn in (
                "isLikelyImageFilenameText",
                "collectClipboardImageFiles",
                "handlePasteImageOnInput",
                "handleMeguminNativeEvent",
            )
        )
        paste_probe = f"""
        {_js_mock_dom_preamble()}
        __els.petMiniTextarea = {{
          value: '',
          selectionStart: 0,
          selectionEnd: 0,
          focus() {{}},
          setSelectionRange(a, b) {{ this.selectionStart = a; this.selectionEnd = b; }},
        }};
        let isPetMode = true;
        const stagedFiles = [];
        const stagedNative = [];
        const bridgePosted = [];
        const notices = [];
        const toasts = [];
        let miniOpened = 0;
        let typingReported = 0;
        const petViewState = {{
          miniInputVisible: false,
          screenMode: 'L2',
          focusMode: 'normal',
          globalMuted: false,
        }};
        const window = {{
          webkit: {{ messageHandlers: {{ meguminPet: {{ postMessage: () => {{}} }} }} }},
        }};
        function postPetBridgeMessage(msg) {{ bridgePosted.push(msg); return true; }}
        function stageBrowserImageFile(file, src) {{ stagedFiles.push({{ name: file.name || '', type: file.type || '', src }}); }}
        function stageImageAttachmentUI(payload) {{ stagedNative.push(payload); return Promise.resolve({{ ok: true, attachment_id: 'att_paste_1' }}); }}
        function setPetMiniInputVisibleUI(v) {{ petViewState.miniInputVisible = Boolean(v); if (v) miniOpened += 1; }}
        function notifyPetTransientNotice(msg, tag) {{ notices.push({{ msg, tag }}); return true; }}
        function showToast(msg) {{ toasts.push(msg); }}
        function reportTypingActivityThrottled() {{ typingReported += 1; }}
        function applyPetViewportLayoutUI() {{}}
        function showPetScreenPermissionAlertUI() {{}}
        function scheduleNextPetAlphaMaskTick() {{}}
        function emitPetInteractionHooks() {{}}
        function applyPetScreenModeUI() {{}}
        function setPetFocusMuteModeUI() {{ return Promise.resolve(); }}
        function ensurePetAudioContextAwakeForSpeech() {{}}

        {paste_extracted}

        (async () => {{
          // A) clipboardData.files fallback (items empty, files has image)
          let prevA = false;
          handlePasteImageOnInput({{
            preventDefault: () => {{ prevA = true; }},
            clipboardData: {{
              items: [],
              files: [{{ name: 'shot.png', type: 'image/png', size: 512, lastModified: 1 }}],
              getData: () => '',
            }},
          }});

          // B) Native WKWebView swallows pure image -> empty plainText triggers requestClipboardImagePaste
          let prevB = false;
          handlePasteImageOnInput({{
            preventDefault: () => {{ prevB = true; }},
            clipboardData: {{ items: [], files: [], getData: () => '' }},
          }});

          // C) Finder photo right-click paste sends filename string -> asks Swift with fallbackText
          let prevC = false;
          handlePasteImageOnInput({{
            preventDefault: () => {{ prevC = true; }},
            clipboardData: {{ items: [], files: [], getData: () => 'IMG_1024.HEIC' }},
          }});

          // D) Regular plain text paste is NOT intercepted
          let prevD = false;
          handlePasteImageOnInput({{
            preventDefault: () => {{ prevD = true; }},
            clipboardData: {{ items: [], files: [], getData: () => '今天天气真好' }},
          }});

          // E) Native clipboardImagePasted stages image and opens/focuses mini input
          handleMeguminNativeEvent({{
            detail: {{
              type: 'clipboardImagePasted',
              images: [{{ mimeType: 'image/jpeg', dataB64: '/9j/4AAQ', width: 320, height: 240 }}],
            }},
          }});
          await Promise.resolve();
          await Promise.resolve();

          // F) Native clipboardPasteFallbackText inserts text into #petMiniTextarea
          $('petMiniTextarea').value = 'hello ';
          $('petMiniTextarea').selectionStart = 6;
          $('petMiniTextarea').selectionEnd = 6;
          handleMeguminNativeEvent({{
            detail: {{ type: 'clipboardPasteFallbackText', text: 'avatar.png' }},
          }});

          print(JSON.stringify({{
            prevA, prevB, prevC, prevD,
            stagedFiles,
            bridgePosted,
            stagedNativeCount: stagedNative.length,
            stagedNativeSource: stagedNative[0]?.source || '',
            miniOpened,
            taValue: $('petMiniTextarea').value,
            typingReported,
          }}));
        }})();
        """
        pres = _run_jsc(paste_probe)
        self.assertTrue(pres["prevA"])
        self.assertTrue(pres["prevB"])
        self.assertTrue(pres["prevC"])
        self.assertFalse(pres["prevD"])
        self.assertEqual(pres["stagedFiles"], [{"name": "shot.png", "type": "image/png", "src": "paste"}])
        self.assertEqual(
            pres["bridgePosted"],
            [
                {"type": "requestClipboardImagePaste", "fallbackText": ""},
                {"type": "requestClipboardImagePaste", "fallbackText": "IMG_1024.HEIC"},
            ],
        )
        self.assertEqual(pres["stagedNativeCount"], 1)
        self.assertEqual(pres["stagedNativeSource"], "paste")
        self.assertEqual(pres["miniOpened"], 1)
        self.assertEqual(pres["taValue"], "hello avatar.png")
        self.assertEqual(pres["typingReported"], 1)


if __name__ == "__main__":
    unittest.main()
