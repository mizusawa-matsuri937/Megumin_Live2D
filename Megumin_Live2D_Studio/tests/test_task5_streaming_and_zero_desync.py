"""Task 5 offline regression suite: audio zero-desync (B1..B8), end-to-end streaming chat,
StatMtimeCache, KeepAliveHTTPSPool, HTTP/1.1 framing, 120fps zero-GC and HUD throttling.

100% Python standard library (compatible with .venv_qwen Python 3.12 and host python3 3.14).
Frontend assertions run in bare macOS `jsc -m` with zero DOM globals beyond explicit mocks.
Every server/LLM/SQLite test runs against `tempfile` sandboxes with an empty `LLM_ENV_FILE`
(never reads `Megumin_Live2D_Studio/.env`) and never opens the formal `data/memory.sqlite3`
for writing. Test methods are named `test_acNN_*` to match `doc/task5/checklist.md` (`-k acNN`).
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import http.client
import importlib.util
import json
import os
import pathlib
import py_compile
import random
import re
import socket
import socketserver
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
TESTS_DIR = os.path.join(STUDIO_DIR, "tests")
for _p in (STUDIO_DIR, TESTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import llm_client  # noqa: E402
import server  # noqa: E402
from test_task4_exhausted_and_audio_dynamics import (  # noqa: E402
    EXPECTED_8_JS_MODULES,
    EXPECTED_40_STUDIO_HOOKS,
    READONLY_39_ANCHORS,
)

JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
JS_DIR = pathlib.Path(STUDIO_DIR, "js")
XSS_FORBIDDEN_RE = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")

TASK5_NEW_READONLY_ANCHORS = {
    "doc/task4/spec.md": "c7c21d121e0db5c1869c666e9123b8bb994a8ce4b136d2dc9e28d0b07bb14049",
    "doc/task4/design.md": "17438eaa739c3c9a0af87b936b7f5ec77cf2bf0548a0f21b0b5af77a8f65f15a",
    "doc/task4/tasks.md": "58e5e195de8517bd837002957335e0ea3e1b44c4c11ff14c0d89f5dcfa353234",
    "doc/task4/checklist.md": "cfb6106d6a2ea9b287e5e8ff1b04761999cb0649aff0b83e2ffd7a3fcf905b1b",
    "doc/task4/runbook.md": "92e04469a4d07d7a4b64b769c4a2db5e1e6c69abb012ab00bff986391dee572f",
    "doc/handoffs/2026-12-12-task4-implemented.md": "5fb0a802f3b55ee3ae537524083b86173106ff66e0bc59d0c7f023e7723688d1",
    "doc/handoffs/2026-12-12-task4-plan-finalized.md": "08c609be623d7974658b6575e76dc87e228e07082728be1dc38c5adaa46bd47d",
}

# 6 legacy test files that Task 5 must leave byte-identical (R02 / AC12).
UNTOUCHED_6_TEST_SHA256 = {
    "test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
}

# 3 legacy files aligned by `verifier`: only these methods may differ from task5_baseline (R02 / AC12).
ALIGNED_LEGACY_METHODS = {
    "test_tts_low_latency.py": {"test_02_speak_stream_parallel_fetch_offset_012_and_chunk1_start",
                                "test_03_webaudio_65ms_frozen_clock_watchdog_hot_failover",
                                "test_07_audit_regressions_frozen_lipsync_preemption_merge_and_post_return_failover"},
    "test_task4_exhausted_and_audio_dynamics.py": {
        "test_01_stdlib_only_ast_workspace_boundaries_and_39_readonly_anchors",
        "test_05_persona_13_flavors_trailing_system_cache_mock_and_rag_cooldown",
        "test_08_voiced_rms_eq_bidirectional_emotion_db_limiter_and_lipsync_decoupling",
        "test_10_qwen_sampling_coupling_clamp_and_manual_direct_passthrough",
        "test_11_dual_driver_decoupled_lipsync_3seg_arc_and_interrupt",
        "test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks",
    },
    "test_task2_rag_eval_matrix.py": {"test_14_audio_motion_lipsync_sync_and_safari_resilience"},
}


def _js_lit(rel: str) -> str:
    return json.dumps(str((JS_DIR / rel).resolve()))


def _run_jsc(mjs: str, replacements: dict[str, str] | None = None, timeout: float = 60.0) -> subprocess.CompletedProcess[str]:
    if not os.path.isfile(JSC_BIN):
        raise AssertionError(f"Missing macOS JavaScriptCore binary: {JSC_BIN}")
    src = mjs
    for k, v in (replacements or {}).items():
        src = src.replace(k, v)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
        tf.write(src)
        tf.flush()
        proc = subprocess.run([JSC_BIN, "-m", tf.name], text=True, capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        raise AssertionError(f"jsc -m failed (rc={proc.returncode})\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return proc


def _fake_key(tag: str) -> str:
    return "sk" + "-" + tag + "Q" * 18


@contextlib.contextmanager
def _isolated_studio(extra_env: dict[str, str] | None = None):
    """Start a real StudioHTTPServer on an ephemeral loopback port with isolated env + temp SQLite."""
    with tempfile.TemporaryDirectory() as td:
        env_file = os.path.join(td, "iso.env")
        pathlib.Path(env_file).write_text("", encoding="utf-8")
        env = {
            "LLM_ENV_FILE": env_file,
            "LLM_MEMORY_BACKEND": "sqlite",
            "LLM_MEMORY_DB_PATH": os.path.join(td, "t5_memory.sqlite3"),
            "LLM_PROVIDER": "mock",
            "LLM_RAG_ENABLED": "0",
        }
        env.update(extra_env or {})
        with mock.patch.dict(os.environ, env, clear=False):
            for k in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY"):
                if k not in env:
                    os.environ.pop(k, None)

            class _Quiet(server.StudioHandler):
                def log_message(self, *args):
                    return

            srv = server.StudioHTTPServer(("127.0.0.1", 0), _Quiet)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                yield srv, srv.server_address[1]
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=3.0)


def _post_stream(port: int, message: str, timeout: float = 15.0):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    body = json.dumps({"message": message}, ensure_ascii=False).encode("utf-8")
    conn.request("POST", "/api/chat/stream", body=body, headers={"Content-Type": "application/json"})
    return conn, conn.getresponse()


def _read_ndjson(resp) -> list[dict]:
    events = []
    while True:
        line = resp.readline()
        if not line:
            break
        line = line.strip()
        if line:
            events.append(json.loads(line.decode("utf-8")))
    return events


def _post_json(port: int, path: str, payload: dict, timeout: float = 15.0) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        return r.status, json.loads(r.read().decode("utf-8"))
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Stub OpenAI-compatible upstream supporting `stream: true` SSE
# ---------------------------------------------------------------------------

class _SSEUpstream:
    """Loopback OpenAI-compatible stub. `script(req_no, body)` returns a list of steps:
    ("delta", text) | ("reasoning", text) | ("wait", threading.Event) | ("ping_until_broken", seconds)
    or ("http_error", status, body_text) or ("json", content_text) for non-stream answers."""

    def __init__(self, script):
        self.script = script
        self.requests: list[dict] = []
        self.upstream_broken = threading.Event()
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                return

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
                outer.requests.append(body)
                steps = outer.script(len(outer.requests), body)
                if steps and steps[0][0] == "http_error":
                    raw = steps[0][2].encode("utf-8")
                    self.send_response(steps[0][1])
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
                    self.close_connection = True
                    return
                if not body.get("stream"):
                    content = "".join(s[1] for s in steps if s[0] in ("delta", "json"))
                    raw = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try:
                    for st in steps:
                        if st[0] == "delta":
                            ev = {"choices": [{"index": 0, "delta": {"content": st[1]}}]}
                        elif st[0] == "reasoning":
                            ev = {"choices": [{"index": 0, "delta": {"reasoning_content": st[1]}}]}
                        elif st[0] == "wait":
                            st[1].wait(timeout=6.0)
                            continue
                        elif st[0] == "ping_until_broken":
                            deadline = time.monotonic() + st[1]
                            while time.monotonic() < deadline:
                                self.wfile.write(b": ping\n\n")
                                self.wfile.flush()
                                time.sleep(0.03)
                            continue
                        else:
                            continue
                        self.wfile.write(("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode("utf-8"))
                        self.wfile.flush()
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    outer.upstream_broken.set()

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)

    def __enter__(self):
        self.th.start()
        return self

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()
        self.th.join(timeout=3.0)


SEG_A = {"ja": "えっ？「爆裂」です！", "zh": "诶？{爆裂}是\"魔法\"！", "emotion": "surprised", "intensity": "mid", "flavor": "default", "lang": "ja"}
SEG_B = {"ja": "", "zh": "中文段落里有反斜杠\\和}括号{呢", "emotion": "happy", "lang": "zh"}
SEG_C = {"ja": "ふん！許しませんよ、カズマ！", "zh": "哼！不会原谅你的，和真！", "emotion": "angry", "intensity": "high", "flavor": "fierce", "lang": "ja"}


def _build_llm_text(segs=(SEG_A, SEG_B, SEG_C)) -> tuple[str, list[int]]:
    """Return full LLM content and the char offsets of each segment's closing brace."""
    head = '<think>先想想 {"segments": [{"ja": "假的"}]} 嗯</think>\n```json\n{"segments": ['
    parts = [head]
    closes = []
    for i, s in enumerate(segs):
        if i:
            parts.append(", ")
        sj = json.dumps(s, ensure_ascii=False)
        offset = sum(len(p) for p in parts)
        parts.append(sj)
        closes.append(offset + len(sj) - 1)
    parts.append("]}\n```")
    return "".join(parts), closes


# ---------------------------------------------------------------------------
# AC01 / AC12: boundaries, static gates and legacy-alignment scope
# ---------------------------------------------------------------------------

class TestTask5BoundariesAndLegacyScope(unittest.TestCase):
    def test_ac01_stdlib_8_bare_jsc_xss_46_anchors_metadata_and_40_hooks(self):
        root = pathlib.Path(WORKSPACE_DIR)
        studio = pathlib.Path(STUDIO_DIR)
        self.assertFalse((studio / ".git").exists(), "Forbidden nested .git inside Studio")
        if (root / ".git").exists():
            self.assertTrue((root / ".gitignore").is_file(), "Root .git requires .gitignore")
            gitignore_lines = {ln.strip() for ln in (root / ".gitignore").read_text(encoding="utf-8").splitlines()}
            for protected_pat in (".env", "classified/", "Megumin_Live2D_Studio/data/backups/", "Megumin_Live2D_Studio/data/*.sqlite3"):
                self.assertIn(protected_pat, gitignore_lines, f".gitignore missing required guard: {protected_pat}")
        self.assertFalse((studio / "package.json").exists())
        self.assertFalse((studio / "node_modules").exists())

        stdlib = sys.stdlib_module_names
        local_allow = {"Megumin_Live2D_Studio", "server", "llm_client", "memory_store", "rag_retriever",
                       "build_knowledge"} | {p.stem for p in (studio / "tests").glob("*.py")}
        for py in sorted(studio.rglob("*.py")):
            if "__pycache__" in py.parts:
                continue
            py_compile.compile(str(py), doraise=True)
            for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"), filename=str(py))):
                if isinstance(node, ast.Import):
                    mods = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    mods = [node.module.split(".")[0]]
                else:
                    continue
                for m in mods:
                    self.assertTrue(m in stdlib or m in local_allow, f"non-stdlib import {m!r} in {py}")

        present = tuple(sorted(p.name for p in JS_DIR.glob("*.js")))
        self.assertEqual(present, EXPECTED_8_JS_MODULES)
        for fname in EXPECTED_8_JS_MODULES:
            proc = subprocess.run([JSC_BIN, "-m", str(JS_DIR / fname)], text=True, capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, 0, f"bare jsc -m failed on {fname}: {proc.stdout}{proc.stderr}")
        for target in [studio / "index.html", *sorted(JS_DIR.glob("*.js"))]:
            self.assertIsNone(XSS_FORBIDDEN_RE.search(target.read_text(encoding="utf-8")), f"dangerous HTML sink in {target.name}")

        anchors = dict(READONLY_39_ANCHORS)
        anchors.update(TASK5_NEW_READONLY_ANCHORS)
        self.assertEqual(len(anchors), 46)
        for rel, sha in anchors.items():
            self.assertEqual(hashlib.sha256((root / rel).read_bytes()).hexdigest(), sha, f"readonly anchor modified: {rel}")

        meta = server.build_model_metadata()
        self.assertEqual(len(meta["motions"]), 19)
        self.assertEqual(len(meta["expressions"]), 9)
        self.assertEqual({m["name"]: m["label"] for m in meta["motions"]}["00_Skill_02"], "爆裂虚脱")
        with tempfile.TemporaryDirectory() as td:
            iso_env = os.path.join(td, "iso.env")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
                pub = llm_client.StatelessLLMClient().get_public_config()
        self.assertEqual(len(pub["emotions"]), 8)
        self.assertIn("director_config", pub)
        self.assertEqual(set(llm_client.VALID_FLAVORS), {"default", "gentle", "smug", "serious", "doubt", "puzzle",
                                                         "wry", "bluff", "sulk", "fierce", "flustered", "chant", "exhausted"})

        html = (studio / "index.html").read_text(encoding="utf-8")
        blk = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(blk)
        exposed = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", blk.group(1), flags=re.M)
        task7_hooks = {
            "getCostumeCatalog",
            "getCostumeState",
            "setCostume",
            "setStandardSlot",
            "getCameraMode",
            "setCameraMode",
            "setCostumeVfxPreset",
            "previewCostumeVfx",
        }
        self.assertEqual(len(exposed), 48)
        self.assertTrue(set(EXPECTED_40_STUDIO_HOOKS).issubset(exposed))
        self.assertEqual(set(exposed) - set(EXPECTED_40_STUDIO_HOOKS), task7_hooks)

        bus_src = (JS_DIR / "tts-audio-bus.js").read_text(encoding="utf-8")
        self.assertRegex(bus_src, r"export function resampleFloat32\b")
        self.assertRegex(bus_src, r"export function decodePcmWavFallback\b")

    def test_ac12_6_untouched_tests_sha_and_aligned_diff_scoped_to_5_methods(self):
        tests_dir = pathlib.Path(TESTS_DIR)
        reviewed = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").companion
        for name, sha in reviewed(UNTOUCHED_6_TEST_SHA256, tests=True).items():
            self.assertEqual(hashlib.sha256((tests_dir / name).read_bytes()).hexdigest(), sha, f"{name} must stay byte-identical")

        bk_dir = pathlib.Path(STUDIO_DIR, "data/backups/task5_baseline")
        assert_re = re.compile(r"self\.assert\w+\(|throw new Error\(")

        def collect(src: str) -> tuple[dict[str, str], list[str], int]:
            tree = ast.parse(src)
            methods: dict[str, str] = {}
            top: list[str] = []
            n_tests = 0
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    for sub in node.body:
                        key = f"{node.name}.{getattr(sub, 'name', type(sub).__name__)}"
                        seg = ast.get_source_segment(src, sub) or ast.dump(sub)
                        if isinstance(sub, ast.FunctionDef):
                            methods[key] = seg
                            n_tests += sub.name.startswith("test")
                        else:
                            top.append(key + "::" + seg)
                else:
                    top.append(ast.get_source_segment(src, node) or ast.dump(node))
            return methods, top, n_tests

        for fname, allowed in ALIGNED_LEGACY_METHODS.items():
            base_src = (bk_dir / f"tests__{fname}.bak").read_text(encoding="utf-8")
            cur_src = (tests_dir / fname).read_text(encoding="utf-8")
            b_m, b_top, b_n = collect(base_src)
            c_m, c_top, c_n = collect(cur_src)
            self.assertEqual(c_top, b_top, f"{fname}: module/class-level code outside the 5 scoped methods changed")
            self.assertEqual(set(c_m), set(b_m), f"{fname}: methods added/removed")
            self.assertEqual(c_n, b_n, f"{fname}: test count changed")
            for key, seg in b_m.items():
                mname = key.split(".", 1)[1]
                if mname in allowed:
                    self.assertGreaterEqual(len(assert_re.findall(c_m[key])), len(assert_re.findall(seg)),
                                            f"{fname}:{mname} lost assertions")
                else:
                    self.assertEqual(c_m[key], seg, f"{fname}:{mname} is outside the alignment scope but changed")

        formal = pathlib.Path(STUDIO_DIR, "data/memory.sqlite3")
        with contextlib.closing(sqlite3.connect(f"file:{formal}?mode=ro", uri=True)) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")


# ---------------------------------------------------------------------------
# AC08: IncrementalSegmentStreamParser + POST /api/chat/stream
# ---------------------------------------------------------------------------

class TestTask5StreamingChat(unittest.TestCase):
    def test_ac08_parser_emits_each_segment_on_its_closing_brace_across_arbitrary_splits(self):
        full, closes = _build_llm_text()
        expected, err = llm_client.parse_and_validate_segments(full)
        self.assertEqual(err, "")
        self.assertEqual(len(expected), 3)
        for s in expected:
            if s["lang"] == "ja":
                s["ja"].encode("cp932")

        rng = random.Random(20261212)
        splittings: list[list[int]] = [[k] for k in (1, 2, 3, 5, 7, 11, 64, len(full))]
        for _ in range(12):
            splittings.append([rng.randint(1, 9) for _ in range(len(full))])
        for pattern in splittings:
            parser = llm_client.IncrementalSegmentStreamParser(max_segments=6)
            emitted: list[tuple[int, dict]] = []
            pos = 0
            i = 0
            while pos < len(full):
                step = pattern[i % len(pattern)]
                i += 1
                chunk = full[pos:pos + step]
                pos += len(chunk)
                for seg in parser.feed(chunk):
                    emitted.append((pos, seg))
            tail = parser.finish()
            self.assertEqual(tail, [], f"finish() must not re-emit, pattern={pattern[:3]}")
            self.assertEqual([s for _, s in emitted], expected, f"pattern={pattern[:3]}")
            for (consumed, _), close_at in zip(emitted, closes):
                self.assertGreater(consumed, close_at, "segment emitted before its closing brace arrived")
                self.assertLessEqual(consumed - close_at - 1, max(pattern) + 0, "segment not emitted on the chunk carrying its '}'")
            self.assertEqual(parser.segments, expected)
            self.assertEqual(parser.raw_text, full)

        capped = llm_client.IncrementalSegmentStreamParser(max_segments=2)
        out = capped.feed(full) + capped.finish()
        self.assertEqual(out, expected[:2])

        truncated = full[: closes[1] + 1] + ', {"ja": "途中で'
        tp = llm_client.IncrementalSegmentStreamParser(max_segments=6)
        got = tp.feed(truncated) + tp.finish()
        self.assertEqual(got, expected[:2])

        bad_mid = _build_llm_text((SEG_A, {"ja": "なし", "emotion": "happy", "lang": "ja"}))[0]
        bp = llm_client.IncrementalSegmentStreamParser(max_segments=6)
        got_bad = bp.feed(bad_mid) + bp.finish()
        self.assertEqual(got_bad, expected[:1])
        self.assertTrue(bp.errors)

    def test_ac08_mock_stream_ndjson_headers_done_parity_and_persist_after_done(self):
        msg = "来一发爆裂魔法然后趴下求背"
        with _isolated_studio() as (srv_a, port_a):
            st, sync_res = _post_json(port_a, "/api/chat", {"message": msg})
            self.assertEqual(st, 200)
        with _isolated_studio() as (srv, port):
            conn, resp = _post_stream(port, msg)
            try:
                self.assertEqual(resp.status, 200)
                self.assertIn("application/x-ndjson", resp.getheader("Content-Type", ""))
                self.assertIn("no-cache", resp.getheader("Cache-Control", ""))
                self.assertEqual(resp.getheader("Connection", "").lower(), "close")
                self.assertIsNone(resp.getheader("Content-Length"))
                events = _read_ndjson(resp)
            finally:
                conn.close()
            self.assertTrue(srv.wait_for_extractions(3.0))
            seg_ev = [e for e in events if e.get("type") == "segment"]
            done = [e for e in events if e.get("type") == "done"]
            self.assertEqual(len(done), 1)
            self.assertEqual(events[-1]["type"], "done")
            self.assertEqual([e["index"] for e in seg_ev], list(range(len(seg_ev))))
            self.assertGreaterEqual(len(seg_ev), 1)
            d = done[0]
            self.assertTrue(set(sync_res) <= set(d), f"done missing /api/chat fields: {set(sync_res) - set(d)}")
            self.assertEqual([e["segment"] for e in seg_ev], d["segments"])
            self.assertEqual(d["segments"], sync_res["segments"])
            self.assertFalse(d["fallback"])
            self.assertEqual(d["turn_count"], 1)
            self.assertEqual(len(srv.memory_store), 1)

        # POST /api/chat stays 100% backward compatible (no NDJSON, exact Content-Length)
        with _isolated_studio() as (_srv, port):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("POST", "/api/chat", body=json.dumps({"message": msg}).encode(), headers={"Content-Type": "application/json"})
                r = conn.getresponse()
                raw = r.read()
                self.assertIn("application/json", r.getheader("Content-Type", ""))
                self.assertEqual(int(r.getheader("Content-Length")), len(raw))
                self.assertEqual(json.loads(raw)["segments"], sync_res["segments"])
            finally:
                conn.close()

    def test_ac08_sse_upstream_first_segment_streams_before_upstream_finishes(self):
        full, closes = _build_llm_text()
        gate = threading.Event()
        cut = closes[0] + 1

        def script(n, body):
            return [("reasoning", "内部推理不应进入解析"), ("delta", full[:cut // 2]), ("delta", full[cut // 2:cut]),
                    ("wait", gate), ("delta", full[cut:])]

        key = _fake_key("t5sse_")
        with _SSEUpstream(script) as up, _isolated_studio({
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{up.port}/v1",
            "DEEPSEEK_API_KEY": key,
        }) as (srv, port):
            conn, resp = _post_stream(port, "测试流式首段")
            try:
                self.assertEqual(resp.status, 200)
                first = json.loads(resp.readline().decode("utf-8"))
                self.assertFalse(gate.is_set())
                self.assertEqual(first["type"], "segment")
                self.assertEqual(first["index"], 0)
                self.assertEqual(first["segment"]["zh"], llm_client.parse_and_validate_segments(full)[0][0]["zh"])
                self.assertEqual(len(srv.memory_store), 0, "must not persist before done")
                gate.set()
                rest = _read_ndjson(resp)
            finally:
                gate.set()
                conn.close()
            self.assertTrue(srv.wait_for_extractions(3.0))
            self.assertEqual([e["type"] for e in rest], ["segment", "segment", "done"])
            self.assertTrue(up.requests[0].get("stream"))
            self.assertFalse(rest[-1]["retried"])
            self.assertEqual(len(srv.memory_store), 1)

    def test_ac08_client_disconnect_closes_upstream_and_skips_persist(self):
        full, closes = _build_llm_text()
        cut = closes[0] + 1

        def script(n, body):
            return [("delta", full[:cut]), ("ping_until_broken", 5.0), ("delta", full[cut:])]

        with _SSEUpstream(script) as up, _isolated_studio({
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{up.port}/v1",
            "DEEPSEEK_API_KEY": _fake_key("t5dc_"),
        }) as (srv, port):
            conn, resp = _post_stream(port, "中途断开测试")
            first = json.loads(resp.readline().decode("utf-8"))
            self.assertEqual(first["type"], "segment")
            t0 = time.monotonic()
            resp.close()
            conn.close()
            self.assertTrue(up.upstream_broken.wait(3.0), "upstream connection was not closed after client abort")
            self.assertLess(time.monotonic() - t0, 3.0)
            time.sleep(0.2)
            self.assertTrue(srv.wait_for_extractions(2.0))
            self.assertEqual(len(srv.memory_store), 0, "aborted turn must not be persisted")

    def test_ac08_double_failure_fallback_parity_and_redacted_errors(self):
        def bad(n, body):
            return [("delta", "完全不是 JSON 的纯文本回复，爆裂！")]

        key = _fake_key("t5fb_")
        with _SSEUpstream(bad) as up, _isolated_studio({
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{up.port}/v1",
            "DEEPSEEK_API_KEY": key,
        }) as (srv, port):
            st, sync_res = _post_json(port, "/api/chat", {"message": "兜底同步"})
            self.assertEqual(st, 200)
            self.assertTrue(sync_res["fallback"])
            sync_calls = len(up.requests)
            sync_persisted = len(srv.memory_store)
            conn, resp = _post_stream(port, "兜底流式")
            try:
                events = _read_ndjson(resp)
            finally:
                conn.close()
            self.assertTrue(srv.wait_for_extractions(2.0))
            self.assertEqual([e["type"] for e in events], ["done"], "fallback turn must emit no segment events")
            d = events[0]
            self.assertTrue(d["fallback"])
            self.assertTrue(d["retried"])
            self.assertEqual(d["segments"][0]["lang"], "zh")
            self.assertTrue(d["segments"][0]["zh"])
            self.assertEqual(len(up.requests) - sync_calls, sync_calls, "stream retry count must mirror /api/chat")
            self.assertEqual(len(srv.memory_store), sync_persisted, "fallback persistence must mirror /api/chat")
            self.assertNotIn(key, json.dumps(events, ensure_ascii=False))

        def unauthorized(n, body):
            return [("http_error", 401, json.dumps({"error": {"message": f"bad key {key}"}}))]

        with _SSEUpstream(unauthorized) as up, _isolated_studio({
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{up.port}/v1",
            "DEEPSEEK_API_KEY": key,
        }) as (srv, port):
            conn, resp = _post_stream(port, "上游拒绝")
            try:
                raw = resp.read().decode("utf-8", errors="replace")
                status = resp.status
            finally:
                conn.close()
            self.assertNotEqual(status, 200)
            self.assertNotIn(key, raw)
            self.assertFalse(json.loads(raw)["ok"])
            self.assertEqual(len(srv.memory_store), 0)


# ---------------------------------------------------------------------------
# AC10: StatMtimeCache + KeepAliveHTTPSPool + gateway HTTP/1.1 framing
# ---------------------------------------------------------------------------

class _KeepAliveTarget:
    def __init__(self):
        self.peers: list[tuple] = []
        self.drop_second_on_conn = False
        self.status_on_second: int | None = None
        self.status_on_first: int | None = None
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                return

            def do_GET(self):
                self._n = getattr(self, "_n", 0) + 1
                outer.peers.append(self.client_address)
                if outer.drop_second_on_conn and self._n >= 2:
                    self.close_connection = True
                    return
                forced = outer.status_on_second if self._n >= 2 else outer.status_on_first
                if forced is not None:
                    raw = f"err:{forced}".encode()
                    self.send_response(forced)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
                    self.close_connection = True
                    return
                raw = f"ok:{self.path}".encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                self.wfile.write(raw)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)

    def __enter__(self):
        self.th.start()
        return self

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()


class _RecordingProxy:
    def __init__(self):
        self.lines: list[str] = []
        outer = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                line = self.rfile.readline().decode("latin1").strip()
                outer.lines.append(line)
                while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                    pass
                if line.startswith("CONNECT "):
                    self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                else:
                    self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\nConnection: close\r\n\r\nvia-proxy")

        self.srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)

    def __enter__(self):
        self.th.start()
        return self

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()


class TestTask5CacheAndConnectionReuse(unittest.TestCase):
    def test_ac10_stat_mtime_cache_hits_invalidation_and_dotenv_isolation(self):
        cache = llm_client.StatMtimeCache(max_entries=8)
        calls = {"n": 0}

        def loader(p):
            calls["n"] += 1
            return pathlib.Path(p).read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory() as td:
            f = pathlib.Path(td, "persona.txt")
            f.write_text("v1-AAAA", encoding="utf-8")
            v, hit = cache.get_or_load(str(f), loader, namespace="t")
            self.assertEqual((v, hit, calls["n"]), ("v1-AAAA", False, 1))
            for _ in range(50):
                v, hit = cache.get_or_load(str(f), loader, namespace="t")
            self.assertEqual((v, hit, calls["n"]), ("v1-AAAA", True, 1))

            st = f.stat()
            f.write_text("v2-BBBB", encoding="utf-8")  # same size
            os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
            v, hit = cache.get_or_load(str(f), loader, namespace="t")
            self.assertEqual((v, hit, calls["n"]), ("v2-BBBB", False, 2))

            g = pathlib.Path(td, "repl.tmp")
            g.write_text("v3-replaced-longer", encoding="utf-8")
            os.replace(g, f)
            v, hit = cache.get_or_load(str(f), loader, namespace="t")
            self.assertEqual((v, calls["n"]), ("v3-replaced-longer", 3))

            best = float("inf")
            for _ in range(5):
                t0 = time.perf_counter()
                for _ in range(2000):
                    cache.get_or_load(str(f), loader, namespace="t")
                best = min(best, (time.perf_counter() - t0) / 2000)
            self.assertLess(best * 1000.0, 0.02, f"cache hit path {best * 1e6:.2f}us >= 20us")
            self.assertEqual(calls["n"], 3)

            env_f = pathlib.Path(td, "iso.env")
            secret = _fake_key("t5env_")
            env_f.write_text(f"DEEPSEEK_API_KEY={secret}\nLLM_MODEL=model-one\n", encoding="utf-8")
            real_parse = llm_client.parse_dotenv_file
            parse_calls = {"n": 0}

            def counting(p):
                parse_calls["n"] += 1
                return real_parse(p)

            with mock.patch.object(llm_client, "parse_dotenv_file", side_effect=counting), \
                    mock.patch.dict(os.environ, {"LLM_ENV_FILE": str(env_f)}, clear=False):
                for k in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "LLM_MODEL"):
                    os.environ.pop(k, None)
                for _ in range(3):
                    cfg = llm_client.load_runtime_config()
                self.assertEqual(cfg.model, "model-one")
                self.assertEqual(cfg.api_key, secret)
                self.assertEqual(parse_calls["n"], 1, ".env must be parsed once while unchanged")
                st = env_f.stat()
                env_f.write_text(f"DEEPSEEK_API_KEY={secret}\nLLM_MODEL=model-two\n", encoding="utf-8")
                os.utime(env_f, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
                self.assertEqual(llm_client.load_runtime_config().model, "model-two")
                self.assertEqual(parse_calls["n"], 2)
                self.assertNotIn("DEEPSEEK_API_KEY", os.environ)
                self.assertNotIn("LLM_MODEL", os.environ)

    def test_ac10_keepalive_pool_reuse_reconnect_and_proxy_routing(self):
        with _KeepAliveTarget() as tgt:
            pool = llm_client.KeepAliveHTTPSPool(idle_timeout_s=30.0)
            try:
                for i in range(3):
                    status, _h, body = pool.request("GET", f"http://127.0.0.1:{tgt.port}/r{i}", timeout=5.0)
                    self.assertEqual((status, body), (200, f"ok:/r{i}".encode()))
                self.assertEqual(len(set(tgt.peers)), 1, "same bucket must reuse one socket")
                self.assertGreaterEqual(pool.stats()["reused"], 2)

                tgt.drop_second_on_conn = True
                tgt.peers.clear()
                pool.close_all()
                status, _h, body = pool.request("GET", f"http://127.0.0.1:{tgt.port}/a", timeout=5.0)
                self.assertEqual(status, 200)
                before = pool.stats().get("stale_retries", 0)
                status, _h, body = pool.request("GET", f"http://127.0.0.1:{tgt.port}/b", timeout=5.0)
                self.assertEqual((status, body), (200, b"ok:/b"), "RemoteDisconnected on reused socket must retry once")
                self.assertEqual(pool.stats().get("stale_retries", 0), before + 1)
                self.assertEqual(len(set(tgt.peers)), 2)

                # Reused socket getting HTTP 408 / 502 transparently retries once on a fresh socket;
                # fresh socket getting HTTP 502 must NOT retry.
                tgt.drop_second_on_conn = False
                for code in (408, 502):
                    tgt.status_on_first = None
                    tgt.status_on_second = code
                    tgt.peers.clear()
                    pool.close_all()
                    st1, _, _ = pool.request("GET", f"http://127.0.0.1:{tgt.port}/warm-{code}", timeout=5.0)
                    self.assertEqual(st1, 200)
                    r_before = pool.stats().get("stale_retries", 0)
                    st2, _, b2 = pool.request("GET", f"http://127.0.0.1:{tgt.port}/reused-{code}", timeout=5.0)
                    self.assertEqual((st2, b2), (200, f"ok:/reused-{code}".encode()))
                    self.assertEqual(pool.stats().get("stale_retries", 0), r_before + 1)
                    self.assertEqual(len(set(tgt.peers)), 2)

                tgt.status_on_second = None
                tgt.status_on_first = 502
                tgt.peers.clear()
                pool.close_all()
                r_before = pool.stats().get("stale_retries", 0)
                st_fresh, _, _ = pool.request("GET", f"http://127.0.0.1:{tgt.port}/fresh-502", timeout=5.0)
                self.assertEqual(st_fresh, 502)
                self.assertEqual(pool.stats().get("stale_retries", 0), r_before)
                self.assertEqual(len(tgt.peers), 1)
            finally:
                pool.close_all()

        with _KeepAliveTarget() as tgt, _RecordingProxy() as px:
            purl = f"http://127.0.0.1:{px.port}"
            env = {"HTTP_PROXY": purl, "http_proxy": purl, "HTTPS_PROXY": purl, "https_proxy": purl,
                   "NO_PROXY": "", "no_proxy": "", "ALL_PROXY": "", "all_proxy": ""}
            with mock.patch.dict(os.environ, env, clear=False):
                pool = llm_client.KeepAliveHTTPSPool(idle_timeout_s=30.0)
                try:
                    for host in ("127.0.0.1", "localhost"):
                        status, _h, body = pool.request("GET", f"http://{host}:{tgt.port}/direct", timeout=5.0)
                        self.assertEqual((status, body), (200, b"ok:/direct"))
                    self.assertEqual(px.lines, [], "loopback must bypass system proxy")
                    status, _h, body = pool.request("GET", "http://megumin-t5.invalid/ping", timeout=5.0)
                    self.assertEqual((status, body), (200, b"via-proxy"))
                    self.assertTrue(px.lines[-1].startswith("GET http://megumin-t5.invalid/ping "), px.lines)
                    with self.assertRaises(OSError):
                        pool.request("GET", "https://megumin-t5.invalid/secure", timeout=5.0)
                    self.assertTrue(px.lines[-1].startswith("CONNECT megumin-t5.invalid:443 "), px.lines)
                finally:
                    pool.close_all()

    def test_ac10_gateway_http11_keepalive_content_length_and_streaming_close(self):
        with _isolated_studio() as (_srv, port):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", "/api/model")
                r1 = conn.getresponse()
                b1 = r1.read()
                self.assertEqual(r1.status, 200)
                self.assertEqual(r1.version, 11)
                self.assertEqual(int(r1.getheader("Content-Length")), len(b1))
                self.assertNotEqual(r1.getheader("Connection", "").lower(), "close")
                sock1 = conn.sock
                self.assertIsNotNone(sock1, "HTTP/1.1 non-streaming 2xx must keep the connection alive")
                conn.request("GET", "/js/audio-dynamics.js")
                r2 = conn.getresponse()
                b2 = r2.read()
                self.assertEqual(r2.status, 200)
                self.assertIs(conn.sock, sock1, "second request must reuse the same socket")
                self.assertEqual(int(r2.getheader("Content-Length")), len(b2))
                self.assertEqual(len(b2), (JS_DIR / "audio-dynamics.js").stat().st_size)
                conn.request("GET", "/data/memory.sqlite3")
                r3 = conn.getresponse()
                r3.read()
                self.assertEqual(r3.status, 404)
                self.assertEqual(r3.getheader("Connection", "").lower(), "close")
            finally:
                conn.close()

            with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
                s.sendall(f"GET /api/model HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
                data = b""
                while True:
                    chunk = s.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                head = data.split(b"\r\n\r\n", 1)[0].decode("latin1").lower()
                self.assertIn(" 200 ", head.splitlines()[0])
                self.assertNotIn("connection: keep-alive", head)

            conn, resp = _post_stream(port, "流式帧控")
            try:
                self.assertEqual(resp.getheader("Connection", "").lower(), "close")
                self.assertIsNone(resp.getheader("Content-Length"))
                _read_ndjson(resp)
            finally:
                conn.close()


# ---------------------------------------------------------------------------
# Shared bare-jsc mock runtime for AC02..AC07, AC09, AC11
# ---------------------------------------------------------------------------

JSC_AUDIO_PREAMBLE = r"""
const _nativeSetTimeout = globalThis.setTimeout;
let _nextTimerId = 1;
const _cancelledTimers = new Set();
const _activeIntervals = new Set();

globalThis.setTimeout = (fn, ms = 0, ...args) => {
  const id = _nextTimerId++;
  _nativeSetTimeout(() => {
    if (_cancelledTimers.has(id)) { _cancelledTimers.delete(id); return; }
    fn(...args);
  }, Math.max(0, Number(ms) || 0));
  return id;
};
globalThis.clearTimeout = (id) => { if (id !== null && id !== undefined) _cancelledTimers.add(id); };
globalThis.setInterval = (fn, ms = 16, ...args) => {
  const id = _nextTimerId++;
  _activeIntervals.add(id);
  const step = () => {
    if (!_activeIntervals.has(id)) return;
    fn(...args);
    if (_activeIntervals.has(id)) _nativeSetTimeout(step, Math.max(1, Number(ms) || 16));
  };
  _nativeSetTimeout(step, Math.max(1, Number(ms) || 16));
  return id;
};
globalThis.clearInterval = (id) => { _activeIntervals.delete(id); };
function delayMs(ms) { return new Promise((r) => setTimeout(r, ms)); }

if (typeof globalThis.TextDecoder !== 'function') {
  globalThis.TextDecoder = class {
    decode(bytes) {
      if (!bytes) return '';
      const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
      let out = '';
      for (let i = 0; i < u8.length; i++) out += String.fromCharCode(u8[i]);
      return out;
    }
  };
}

function encodeUtf8(str) {
  const out = [];
  for (let i = 0; i < str.length; i++) {
    let cp = str.codePointAt(i);
    if (cp > 0xffff) i += 1;
    if (cp < 0x80) out.push(cp);
    else if (cp < 0x800) out.push(0xc0 | (cp >> 6), 0x80 | (cp & 0x3f));
    else if (cp < 0x10000) out.push(0xe0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
    else out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
  }
  return new Uint8Array(out);
}

function int16ToB64(arr) {
  const u8 = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
  let bin = '';
  for (let i = 0; i < u8.length; i++) bin += String.fromCharCode(u8[i]);
  return btoa(bin);
}

function makeSineInt16(nSamples, sr = 24000, freq = 240, amp = 10000) {
  const arr = new Int16Array(nSamples);
  for (let i = 0; i < nSamples; i++) arr[i] = Math.round(Math.sin((2 * Math.PI * freq * i) / sr) * amp);
  return arr;
}

class MockBlob {
  constructor(parts = [], opts = {}) {
    this.type = opts.type || '';
    const chunks = [];
    let total = 0;
    for (const p of parts) {
      let u8;
      if (p instanceof Uint8Array) u8 = p;
      else if (p instanceof ArrayBuffer) u8 = new Uint8Array(p);
      else if (ArrayBuffer.isView(p)) u8 = new Uint8Array(p.buffer, p.byteOffset, p.byteLength);
      else if (p instanceof MockBlob) u8 = p._bytes;
      else u8 = encodeUtf8(String(p));
      chunks.push(u8);
      total += u8.byteLength;
    }
    this._bytes = new Uint8Array(total);
    let off = 0;
    for (const c of chunks) { this._bytes.set(c, off); off += c.byteLength; }
    this.size = total;
  }
  async arrayBuffer() {
    return this._bytes.buffer.slice(this._bytes.byteOffset, this._bytes.byteOffset + this._bytes.byteLength);
  }
}
globalThis.Blob = MockBlob;

const createdBlobUrls = new Map();
const revokedBlobUrls = [];
let _blobSeq = 0;
globalThis.URL = {
  createObjectURL(blob) { const u = `blob:t5/${++_blobSeq}`; createdBlobUrls.set(u, blob); return u; },
  revokeObjectURL(u) { revokedBlobUrls.push(u); },
};

const mockAudioList = [];
class MockAudio {
  constructor(src = '') {
    this.src = src;
    this.preload = '';
    this.playsInline = false;
    this.muted = false;
    this.volume = 1.0;
    this.currentTime = 0;
    this.paused = true;
    this.ended = false;
    this.readyState = 4;
    this._listeners = new Map();
    this.playCalls = [];
    this.pauseCalls = 0;
    this.loadCalls = 0;
    this.removedAttrs = [];
    mockAudioList.push(this);
  }
  addEventListener(type, fn) {
    if (!this._listeners.has(type)) this._listeners.set(type, new Set());
    this._listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) { this._listeners.get(type)?.delete(fn); }
  removeAttribute(attr) {
    this.removedAttrs.push(attr);
    if (attr === 'src') this.src = '';
  }
  dispatch(type) {
    if (type === 'ended') { this.ended = true; this.paused = true; }
    else if (type === 'playing') { this.ended = false; this.paused = false; }
    else if (type === 'pause') { this.paused = true; }
    for (const fn of Array.from(this._listeners.get(type) || [])) fn({ type, target: this });
  }
  load() { this.loadCalls += 1; }
  pause() { this.pauseCalls += 1; this.paused = true; }
  play() {
    this.playCalls.push({ src: this.src, t: performance.now() });
    this.paused = false;
    this.ended = false;
    return Promise.resolve().then(() => { if (!this.paused && !this.ended) this.dispatch('playing'); });
  }
}
globalThis.Audio = MockAudio;

class InstrumentedAudioContext {
  constructor(opts = {}) {
    this.sampleRate = opts.sampleRate || 48000;
    this.state = 'running';
    this.currentTime = 1.0;
    this.baseLatency = opts.baseLatency ?? 0.01;
    this.outputLatency = opts.outputLatency ?? 0.05;
    this.destination = { _kind: 'destination', _id: 'destination' };
    this.createdBuffers = [];
    this.startedSources = [];
    this.createdNodes = [];
    this.edges = [];
    this._nodeSeq = 0;
  }
  addEventListener() {}
  async resume() { this.state = 'running'; }
  async close() { this.state = 'closed'; }
  _mkParam(initVal) {
    const history = [];
    const p = {
      value: initVal,
      history,
      setValueAtTime(v, t) { this.value = v; history.push({ op: 'set', v, t }); },
      linearRampToValueAtTime(v, t) { this.value = v; history.push({ op: 'ramp', v, t }); },
      setTargetAtTime(v, t, tc) { this.value = v; history.push({ op: 'target', v, t, tc }); },
      cancelScheduledValues(t) { history.push({ op: 'cancel', t }); },
    };
    return p;
  }
  _mkNode(kind, extra = {}) {
    const ctx = this;
    const node = {
      _kind: kind,
      _id: `${kind}#${++this._nodeSeq}`,
      outputs: [],
      disconnected: false,
      connect(target) {
        this.outputs.push(target);
        ctx.edges.push([this, target]);
        return target;
      },
      disconnect() { this.disconnected = true; },
      ...extra,
    };
    this.createdNodes.push(node);
    return node;
  }
  createGain() { return this._mkNode('gain', { gain: this._mkParam(1.0) }); }
  createDelay(maxD = 1.0) { return this._mkNode('delay', { maxDelayTime: maxD, delayTime: this._mkParam(0.0) }); }
  createAnalyser() {
    return this._mkNode('analyser', {
      fftSize: 2048,
      frequencyBinCount: 1024,
      smoothingTimeConstant: 0.8,
      getFloatTimeDomainData() {},
      getFloatFrequencyData() {},
    });
  }
  createWaveShaper() { return this._mkNode('waveshaper', { curve: null, oversample: 'none' }); }
  createBuffer(channels, length, sampleRate) {
    const data = new Float32Array(length);
    const buf = {
      numberOfChannels: channels,
      length,
      sampleRate,
      duration: length / sampleRate,
      copyToChannel(src) { data.set(src.subarray(0, length)); },
      getChannelData() { return data; },
    };
    this.createdBuffers.push(buf);
    return buf;
  }
  createBufferSource() {
    const ctx = this;
    const node = this._mkNode('source', {
      buffer: null,
      loop: false,
      onended: null,
      startedAt: null,
      stopCount: 0,
      stopped: false,
      _listeners: new Map(),
      addEventListener(type, fn) {
        if (!this._listeners.has(type)) this._listeners.set(type, new Set());
        this._listeners.get(type).add(fn);
      },
      removeEventListener(type, fn) { this._listeners.get(type)?.delete(fn); },
      start(when = 0) { this.startedAt = when; ctx.startedSources.push(this); },
      stop() { this.stopped = true; this.stopCount += 1; },
      emitEnded() {
        if (typeof this.onended === 'function') this.onended();
        for (const fn of Array.from(this._listeners.get('ended') || [])) fn();
      },
    });
    return node;
  }
}

function makeNdjsonResponse(steps, { status = 200, signal = null, onCancel = null } = {}) {
  let idx = 0;
  let cancelled = false;
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (k) => (String(k).toLowerCase() === 'content-type' ? 'application/x-ndjson' : null) },
    body: {
      cancel() { cancelled = true; if (onCancel) onCancel(); return Promise.resolve(); },
      getReader() {
        return {
          async read() {
            if (cancelled || signal?.aborted || idx >= steps.length) return { value: undefined, done: true };
            const st = steps[idx++];
            if (st.delayMs > 0) {
              await new Promise((resolve) => {
                const tid = setTimeout(resolve, st.delayMs);
                signal?.addEventListener?.('abort', () => { clearTimeout(tid); resolve(); }, { once: true });
              });
            }
            if (cancelled || signal?.aborted) return { value: undefined, done: true };
            if (typeof st.onBeforeEmit === 'function') st.onBeforeEmit();
            const raw = st.raw !== undefined ? st.raw : (JSON.stringify(st.msg) + '\n');
            return { value: encodeUtf8(raw), done: false };
          },
          cancel() { cancelled = true; if (onCancel) onCancel(); return Promise.resolve(); },
        };
      },
    },
  };
}
"""


# ---------------------------------------------------------------------------
# AC02..AC06: Audio Bus, LipSync & DSP Zero-Desync (B1..B7)
# ---------------------------------------------------------------------------

class TestTask5AudioZeroDesync(unittest.TestCase):
    def test_ac02_b1_prefetch_no_audiocontext_rebuild_teardown_wakes_and_wait_guards(self):
        mjs = JSC_AUDIO_PREAMBLE + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;

const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);

const bus = new MeguminTTSAudioBus({
  replayAudioEl: new MockAudio(),
  lipSyncEngine: lip,
  initialOutputDriver: 'auto',
  dynamicAudioEnabled: true,
});
bus.audioCtx = ctx;
bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
bus._initPromise = Promise.resolve(bus.lipSyncInit);

let ensureCalls = 0;
let healCalls = 0;
const origEnsure = bus.ensureAudioReady.bind(bus);
const origHeal = bus._verifyAndHealAudioContext.bind(bus);
bus.ensureAudioReady = async (...a) => { ensureCalls += 1; return origEnsure(...a); };
bus._verifyAndHealAudioContext = async (...a) => { healCalls += 1; return origHeal(...a); };

// (1) Active playback -> concurrent synthesizeWav MUST NOT touch ensureAudioReady/_verifyAndHealAudioContext
const activeDummySrc = ctx.createBufferSource();
bus._activeSources.add(activeDummySrc);
bus._streamingActive = true;
const c1 = makeSineInt16(4800, 24000, 240, 9000);
globalThis.fetch = async (url, opts) => makeNdjsonResponse([
  { delayMs: 2, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) } },
  { delayMs: 2, msg: { type: 'done', sr: 24000, chunks: 1, gen_time_s: 0.05, duration_s: 0.2 } },
], { signal: opts.signal });

const prefetched = await bus.synthesizeWav({ text: '预取测试', lang: 'zh', streaming_interval: 0.5 }, { isDialogue: true });
if (ensureCalls !== 0 || healCalls !== 0) {
  throw new Error(`synthesizeWav touched AudioContext during playback: ensure=${ensureCalls}, heal=${healCalls}`);
}
if (bus.audioCtx !== ctx) {
  throw new Error('AudioContext instance changed during synthesizeWav');
}
if (!prefetched || !prefetched.wavBlob || !prefetched.pcmInfo) {
  throw new Error('synthesizeWav missing wavBlob/pcmInfo');
}

// (2) waitForPlaybackEnd must NOT resolve early while _streamingActive, unflushed WSOLA, or currentTime < _audibleEndTime
let resolved = false;
bus._audibleEndTime = ctx.currentTime + 0.5;
const waitP = bus.waitForPlaybackEnd().then(() => { resolved = true; });
await delayMs(20);
if (resolved) throw new Error('waitForPlaybackEnd resolved while _streamingActive=true');

bus._activeSources.delete(activeDummySrc);
bus._streamingActive = false;
// Still currentTime (1.0) < _audibleEndTime (1.5)
await delayMs(25);
if (resolved) throw new Error('waitForPlaybackEnd resolved while currentTime < _audibleEndTime');

// Advance past _audibleEndTime -> resolves
ctx.currentTime = 2.0;
await Promise.race([waitP, delayMs(300).then(() => { throw new Error('waitForPlaybackEnd did not resolve once idle'); })]);
if (!resolved) throw new Error('waitForPlaybackEnd flag false');

// (3) _teardownCurrentAudioContext MUST wake pending playback waiters with 'stop' (0 hanging promises)
bus._streamingActive = true;
bus._audibleEndTime = ctx.currentTime + 5.0;
let wokeReason = null;
const manualWaiter = (reason) => { wokeReason = reason; };
bus._playbackWaiters.add(manualWaiter);
const hangingWaitP = bus.waitForPlaybackEnd();
bus._teardownCurrentAudioContext();
await Promise.race([hangingWaitP, delayMs(200).then(() => { throw new Error('waitForPlaybackEnd deadlocked after teardown'); })]);
if (wokeReason !== 'stop') {
  throw new Error('Expected teardown to wake waiters with stop, got: ' + wokeReason);
}
print('AC02_B1_OK');
"""
        res = _run_jsc(mjs, {"__BUS_PATH__": _js_lit("tts-audio-bus.js"), "__LIP_PATH__": _js_lit("lipsync-engine.js")})
        self.assertIn("AC02_B1_OK", res.stdout)

    def test_ac03_b2_watchdog_220ms_zero_advance_only_and_html5_pool_rewarm(self):
        mjs = JSC_AUDIO_PREAMBLE + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;

// (A) Mid-speech 120ms main-thread stall after clock advanced -> ZERO WebAudio teardown / failover
{
  const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
  const lip = new MeguminLipSyncEngine();
  await lip.init(ctx);
  const bus = new MeguminTTSAudioBus({ replayAudioEl: new MockAudio(), lipSyncEngine: lip, initialOutputDriver: 'auto' });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });
  bus._needsClockCheck = true;

  const c1 = makeSineInt16(7680, 24000);
  const c2 = makeSineInt16(7680, 24000);
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    {
      delayMs: 5,
      onBeforeEmit: () => { setTimeout(() => { ctx.currentTime += 0.04; }, 25); },
      msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) },
    },
    { delayMs: 140, msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToB64(c2) } },
    { delayMs: 10, msg: { type: 'done', sr: 24000, chunks: 2 } },
  ], { signal: opts.signal });

  const r = await bus.speakStream({ text: '正常时钟抗卡顿', lang: 'zh' }, { isDialogue: true });
  await delayMs(260);
  if (r.driver !== 'webaudio' || bus._speechAudioPlaying) {
    throw new Error('WebAudio wrongly failed over after clock advanced: ' + JSON.stringify(r));
  }
  bus.stop();
}

// (B) _needsClockCheck=true with strict zero advance >= 220ms -> fails over cleanly (NOT at 100ms!)
{
  const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
  ctx.currentTime = 4.0; // frozen at exact 4.0
  const lip = new MeguminLipSyncEngine();
  await lip.init(ctx);
  const bus = new MeguminTTSAudioBus({ replayAudioEl: new MockAudio(), lipSyncEngine: lip, initialOutputDriver: 'auto' });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });
  bus._needsClockCheck = true;

  const c1 = makeSineInt16(7680, 24000);
  const c2 = makeSineInt16(7680, 24000);
  let earlyFailover = false;
  let starts = 0;
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) } },
    {
      delayMs: 110, // < 220ms: must NOT have failed over yet
      onBeforeEmit: () => { if (bus._speechAudioPlaying) earlyFailover = true; },
      msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToB64(c2) },
    },
    { delayMs: 180, msg: { type: 'done', sr: 24000, chunks: 2 } },
  ], { signal: opts.signal });

  const r = await bus.speakStream({ text: '冻结时钟测试', lang: 'zh' }, {
    isDialogue: true,
    onAudioStart() { starts += 1; },
  });
  if (earlyFailover) throw new Error('Watchdog failed over prematurely before 220ms');
  if (r.driver !== 'html5' || starts !== 1) {
    throw new Error(`Expected >=220ms zero-advance failover to html5 with 1 onAudioStart, got driver=${r.driver}, starts=${starts}`);
  }
  const [elA, elB] = bus._speechAudioPool;
  elA.dispatch('ended');
  await delayMs(15);
  if (!elB.paused) elB.dispatch('ended');
  await bus.waitForPlaybackEnd();

  // (C) HTML5 pool cleanup removes src + calls load(), and repeated unlockAudio re-warms ALL idle pool elements
  if (!elA.removedAttrs.includes('src') || elA.loadCalls < 1) {
    throw new Error(`HTML5 pool cleanup did not removeAttribute('src') + load(): attrs=${elA.removedAttrs}, load=${elA.loadCalls}`);
  }
  const aPlays0 = elA.playCalls.length;
  const bPlays0 = elB.playCalls.length;
  bus.unlockAudio({ allowCreate: true });
  await delayMs(15);
  if (elA.playCalls.length <= aPlays0 || elB.playCalls.length <= bPlays0) {
    throw new Error(`First gesture re-warm missed idle pool: A ${aPlays0}->${elA.playCalls.length}, B ${bPlays0}->${elB.playCalls.length}`);
  }
  const aPlays1 = elA.playCalls.length;
  const bPlays1 = elB.playCalls.length;
  bus.unlockAudio({ allowCreate: true });
  await delayMs(15);
  if (elA.playCalls.length <= aPlays1 || elB.playCalls.length <= bPlays1) {
    throw new Error(`Second gesture re-warm missed idle pool: A ${aPlays1}->${elA.playCalls.length}, B ${bPlays1}->${elB.playCalls.length}`);
  }
}
print('AC03_B2_OK');
"""
        res = _run_jsc(mjs, {"__BUS_PATH__": _js_lit("tts-audio-bus.js"), "__LIP_PATH__": _js_lit("lipsync-engine.js")})
        self.assertIn("AC03_B2_OK", res.stdout)

    def test_ac04_b3_adaptive_wsola_lead_and_reanchor_2ms_cosine_ramp(self):
        mjs = JSC_AUDIO_PREAMBLE + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;

async function measureLead(opts) {
  const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
  ctx.currentTime = 2.0;
  const lip = new MeguminLipSyncEngine();
  await lip.init(ctx);
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: lip,
    initialOutputDriver: 'auto',
    dynamicAudioEnabled: true,
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  const c1 = makeSineInt16(7680, 24000, 240, 9000);
  globalThis.fetch = async (_u, fopts) => makeNdjsonResponse([
    { delayMs: 2, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) } },
    { delayMs: 2, msg: { type: 'done', sr: 24000, chunks: 1 } },
  ], { signal: fopts.signal });

  await bus.speakStream({ text: '起播提前量测试', lang: 'ja' }, opts);
  const lead = ctx.startedSources[0].startedAt - 2.0;
  bus.stop();
  return lead;
}

const fastLead = await measureLead({ isDialogue: true, emotion: 'excited', intensity: 'high', flavor: 'chant', mode: 'dialogue' });
const normLead = await measureLead({ isDialogue: true, emotion: 'neutral', intensity: 'low', flavor: 'default', mode: 'dialogue' });
if (Math.abs(fastLead - 0.095) > 0.006) throw new Error('Expected 0.095s jitter prebuffer lead for chant (tempo=1.0 passthrough), got ' + fastLead);
if (Math.abs(normLead - 0.095) > 0.006) throw new Error('Expected 0.095s jitter prebuffer lead for 1.00x, got ' + normLead);

// Re-anchor jitter -> 2ms (48 samples @ 24kHz) cosine micro-ramp at boundary without mutating cached lossless PCM
const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
ctx.currentTime = 5.0;
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const replayEl = new MockAudio();
const bus = new MeguminTTSAudioBus({
  replayAudioEl: replayEl,
  lipSyncEngine: lip,
  initialOutputDriver: 'auto',
  dynamicAudioEnabled: false,
});
bus.audioCtx = ctx;
bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

const c1 = new Int16Array(4800).fill(14000);
const c2 = new Int16Array(4800).fill(14000);
globalThis.fetch = async (_u, fopts) => makeNdjsonResponse([
  { delayMs: 2, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) } },
  {
    delayMs: 10,
    onBeforeEmit: () => { ctx.currentTime = 8.0; }, // force _nextPlayTime < nowCtx re-anchor!
    msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToB64(c2) },
  },
  { delayMs: 2, msg: { type: 'done', sr: 24000, chunks: 2 } },
], { signal: fopts.signal });

await bus.speakStream({ text: '抖动重锚斜坡测试', lang: 'zh' }, { isDialogue: true });
const s2 = ctx.startedSources[1].buffer.getChannelData(0);
if (Math.abs(s2[0]) > 0.02) throw new Error('Expected 2ms cosine ramp starting near 0 on re-anchored chunk, got s2[0]=' + s2[0]);
if (s2[48] < 0.35 || s2[24] <= s2[0] || s2[24] >= s2[48]) {
  throw new Error(`Expected monotonic 48-sample cosine ramp: s[0]=${s2[0]}, s[24]=${s2[24]}, s[48]=${s2[48]}`);
}
let maxStep = 0;
for (let i = 1; i < 60; i++) maxStep = Math.max(maxStep, Math.abs(s2[i] - s2[i - 1]));
if (maxStep > 0.03) throw new Error('Re-anchor ramp has click discontinuity, maxStep=' + maxStep);
// Cached fullWavBlob must remain lossless (un-ramped at chunk2 sample 0)
const fullWav = createdBlobUrls.get(replayEl.src)._bytes;
const dv = new DataView(fullWav.buffer, fullWav.byteOffset, fullWav.byteLength);
const cachedC2Sample0 = dv.getInt16(44 + c1.length * 2, true);
if (cachedC2Sample0 !== 14000) throw new Error('Re-anchor ramp mutated cached lossless PCM: ' + cachedC2Sample0);
bus.stop();
print('AC04_B3_OK');
"""
        res = _run_jsc(mjs, {"__BUS_PATH__": _js_lit("tts-audio-bus.js"), "__LIP_PATH__": _js_lit("lipsync-engine.js")})
        self.assertIn("AC04_B3_OK", res.stdout)

    def test_ac05_b4_single_24khz_source_dual_branch_waveshaper_and_replay_isolation(self):
        html_src = pathlib.Path(STUDIO_DIR, "index.html").read_text(encoding="utf-8")
        self.assertRegex(html_src, r'<audio\b[^>]*\bid="replayAudio"[^>]*\bpreload="none"')

        mjs = JSC_AUDIO_PREAMBLE + r"""
import * as AD from __AD_PATH__;
import { MeguminTTSAudioBus } from __BUS_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;

// (1) 4097-pt WaveShaper curve parity with applySoftKneeLimiterSample (< 0.02 dB across active range)
const curve = AD.buildSoftKneeWaveShaperCurve(4097, 4.0);
if (!(curve instanceof Float32Array) || curve.length !== 4097) {
  throw new Error('Expected Float32Array(4097), got ' + (curve && curve.length));
}
let maxDiffDb = 0;
for (let i = -400; i <= 400; i++) {
  const x = i * 0.01;
  if (Math.abs(x) < 0.02) continue;
  const scaled = Math.max(-1, Math.min(1, x * 0.25));
  const pos = (scaled + 1) * 0.5 * (curve.length - 1);
  const lo = Math.floor(pos);
  const hi = Math.min(curve.length - 1, lo + 1);
  const frac = pos - lo;
  const wsOut = curve[lo] + (curve[hi] - curve[lo]) * frac;
  const cpuOut = AD.applySoftKneeLimiterSample(x);
  const diffDb = Math.abs(20 * Math.log10(Math.max(1e-9, Math.abs(wsOut)) / Math.max(1e-9, Math.abs(cpuOut))));
  if (diffDb > maxDiffDb) maxDiffDb = diffDb;
}
if (maxDiffDb >= 0.02) throw new Error('WaveShaper vs CPU soft-knee deviation >= 0.02 dB: ' + maxDiffDb);

// (2) Single 24kHz AudioBuffer + single AudioBufferSourceNode -> persistent voiceSourceBus (Branch A + Branch B)
const ctx = new InstrumentedAudioContext({ sampleRate: 48000, baseLatency: 0.01, outputLatency: 0.09 });
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const replayEl = new MockAudio();
const bus = new MeguminTTSAudioBus({
  replayAudioEl: replayEl,
  lipSyncEngine: lip,
  initialOutputDriver: 'auto',
  dynamicAudioEnabled: true,
  masterVolume: 0.8,
});
bus.audioCtx = ctx;
bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

const c1 = makeSineInt16(7680, 24000, 240, 10000);
globalThis.fetch = async (_u, fopts) => makeNdjsonResponse([
  { delayMs: 2, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) } },
  { delayMs: 2, msg: { type: 'done', sr: 24000, chunks: 1 } },
], { signal: fopts.signal });

await bus.speakStream({ text: '单源双分支直通测试', lang: 'ja' }, {
  isDialogue: true, emotion: 'neutral', intensity: 'low', flavor: 'default', mode: 'dialogue',
});
if (ctx.startedSources.length !== 1) {
  throw new Error('non-WSOLA single-chunk speakStream must create strictly 1 AudioBufferSourceNode, got ' + ctx.startedSources.length);
}
if (ctx.startedSources[0].buffer.sampleRate !== 24000) {
  throw new Error('speakStream AudioBuffer must be native 24kHz (0 JS resample), got ' + ctx.startedSources[0].buffer.sampleRate);
}

// Verify WSOLA 1.14x chant also creates ONLY single-source native 24kHz blocks (1 main + 1 flush tail <= 2, 0 dual sources)
const chantStartIdx = ctx.startedSources.length;
await bus.speakStream({ text: '单源双分支咏唱测试', lang: 'ja' }, {
  isDialogue: true, emotion: 'excited', intensity: 'high', flavor: 'chant', mode: 'dialogue',
});
const chantSrcs = ctx.startedSources.slice(chantStartIdx);
if (chantSrcs.length < 1 || chantSrcs.length > 2) {
  throw new Error('WSOLA 1-chunk speakStream expected 1..2 sequential single-branch sources, got ' + chantSrcs.length);
}

// Verify Branch A & Branch B hardware topology
const voiceBus = lip.getVoiceSourceBus();
const hasEdge = (a, b) => ctx.edges.some(([u, v]) => u === a && v === b);
for (const s of ctx.startedSources) {
  if (s.buffer.sampleRate !== 24000) throw new Error('Non-24kHz source buffer: ' + s.buffer.sampleRate);
  if (s.outputs.length !== 1 || !hasEdge(s, voiceBus)) {
    throw new Error('Source must connect ONLY to voiceSourceBus (0 dual sources)');
  }
}

// Verify real MeguminTTSAudioBus clause0a -> clause0b continuation API (keepSessionOpen + continuationToken)
bus.stop();
const contStartIdx = ctx.startedSources.length;
let contAudioStarts = 0;
const r0a = await bus.speakStream(
  { text: '吾名惠惠！', lang: 'zh', streaming_interval: 0.25 },
  { isDialogue: true, keepSessionOpen: true, onAudioStart() { contAudioStarts += 1; } },
);
if (r0a.aborted || !r0a.continuationToken || !bus.supportsStreamContinuation) {
  throw new Error('keepSessionOpen failed to return continuationToken: ' + JSON.stringify(r0a));
}
const r0b = await bus.speakStream(
  { text: '红魔族随一の魔法使い！', lang: 'zh' },
  { isDialogue: true, continuationToken: r0a.continuationToken, onAudioStart() { contAudioStarts += 1; } },
);
await delayMs(210);
if (r0b.aborted || contAudioStarts !== 1) {
  throw new Error(`clause0a->0b continuation failed: aborted=${r0b.aborted}, audioStarts=${contAudioStarts}`);
}
const contSrcs = ctx.startedSources.slice(contStartIdx);
if (contSrcs.length < 2 || contSrcs[1].startedAt < contSrcs[0].startedAt + contSrcs[0].buffer.duration - 1e-3) {
  throw new Error('clause0b did not seamlessly continue on _nextPlayTime cursor');
}
// Idempotent finalizeStreamContinuation on skipped 0b
const r0aSkip = await bus.speakStream({ text: '跳过测试', lang: 'zh', streaming_interval: 0.25 }, { isDialogue: true, keepSessionOpen: true });
const finRes = await bus.finalizeStreamContinuation(r0aSkip.continuationToken);
if (!finRes || !finRes.finalized) throw new Error('finalizeStreamContinuation failed: ' + JSON.stringify(finRes));

const preGain = voiceBus.outputs.find((n) => n._kind === 'gain' && Math.abs(n.gain.value - Math.pow(10, 2.5 / 20)) < 0.05);
if (!preGain) throw new Error('Missing Branch A preAnalysisGain (+2.5 dB)');
const delayNode = preGain.outputs.find((n) => n._kind === 'delay');
if (!delayNode) throw new Error('Missing Branch A netSyncDelayNode');
const analyser = delayNode.outputs.find((n) => n._kind === 'analyser');
if (!analyser || analyser.fftSize !== 512 || Math.abs(analyser.smoothingTimeConstant - 0.08) > 1e-4) {
  throw new Error('Branch A analyser config mismatch: ' + JSON.stringify(analyser && { fftSize: analyser.fftSize, sm: analyser.smoothingTimeConstant }));
}
const silentSink = analyser.outputs.find((n) => n._kind === 'gain' && n.gain.value === 0);
if (!silentSink || !hasEdge(silentSink, ctx.destination)) throw new Error('Missing Branch A silentSink(0) -> destination');

const emoGain = voiceBus.outputs.find((n) => n._kind === 'gain' && n !== preGain);
if (!emoGain) throw new Error('Missing Branch B emotionGainNode');
const masterGain = emoGain.outputs.find((n) => n._kind === 'gain');
if (!masterGain) throw new Error('Missing Branch B masterVolumeGainNode');
const preScale = masterGain.outputs.find((n) => n._kind === 'gain' && Math.abs(n.gain.value - 0.25) < 1e-4);
if (!preScale) throw new Error('Missing Branch B preShaperScaleNode (0.25)');
const shaper = preScale.outputs.find((n) => n._kind === 'waveshaper');
if (!shaper || shaper.oversample !== '2x' || !shaper.curve || shaper.curve.length !== 4097 || !hasEdge(shaper, ctx.destination)) {
  throw new Error('Missing/invalid Branch B softKneeWaveShaperNode -> destination');
}

// Verify #replayAudio pause/error/ended events NEVER stop active WebAudio source
const activeSrc = ctx.startedSources[ctx.startedSources.length - 1];
const stopBefore = activeSrc.stopCount;
replayEl.dispatch('pause');
replayEl.dispatch('error');
replayEl.dispatch('ended');
if (activeSrc.stopCount !== stopBefore || stopBefore !== 0) {
  throw new Error('replayAudio event stopped active WebAudio source! stopCount=' + activeSrc.stopCount);
}

// (3) Isomorphic playDecodedBuffer: 1 native 24kHz AudioBuffer + 1 source -> voiceSourceBus
const preCount = ctx.startedSources.length;
const pref = await bus.synthesizeWav({ text: '同构测试', lang: 'ja' }, {
  isDialogue: true, emotion: 'sad', intensity: 'low', flavor: 'exhausted', mode: 'dialogue',
});
bus.stop();
const playP = bus.playDecodedBuffer(pref.audioBuffer, {
  isDialogue: true,
  wavBlob: pref.wavBlob,
  pcmInfo: pref.pcmInfo,
  lipSyncPcmInfo: pref.lipSyncPcmInfo,
  speakerPcmInfo: pref.speakerPcmInfo,
  dynamicsProfile: pref.dynamicsProfile,
  emotion: 'sad',
  intensity: 'low',
  flavor: 'exhausted',
  mode: 'dialogue',
});
await delayMs(10);
if (ctx.startedSources.length !== preCount + 1) {
  throw new Error('playDecodedBuffer must create strictly 1 AudioBufferSourceNode, delta=' + (ctx.startedSources.length - preCount));
}
const decodedSrc = ctx.startedSources[ctx.startedSources.length - 1];
if (decodedSrc.buffer.sampleRate !== 24000 || !hasEdge(decodedSrc, voiceBus)) {
  throw new Error('playDecodedBuffer is not isomorphic 24kHz single-source -> voiceSourceBus');
}
decodedSrc.emitEnded();
await playP;
bus.stop();
print('AC05_B4_OK maxDiffDb=' + maxDiffDb.toFixed(5));
"""
        res = _run_jsc(
            mjs,
            {
                "__AD_PATH__": _js_lit("audio-dynamics.js"),
                "__BUS_PATH__": _js_lit("tts-audio-bus.js"),
                "__LIP_PATH__": _js_lit("lipsync-engine.js"),
            },
        )
        self.assertIn("AC05_B4_OK", res.stdout)

    def test_ac06_b5_blocksize_lock_b6_delay_formula_html5_zero_delay_and_b7_calibration(self):
        lip_src = (JS_DIR / "lipsync-engine.js").read_text(encoding="utf-8")
        # R09 calibration constants check
        self.assertRegex(lip_src, r"DEFAULT_MIN_LOG_RMS\s*=\s*-2\.25\b")
        self.assertRegex(lip_src, r"DEFAULT_MAX_LOG_RMS\s*=\s*-0\.8(?:0)?\b")

        mjs = JSC_AUDIO_PREAMBLE + r"""
import { MeguminLipSyncEngine } from __LIP_PATH__;

const ctx = new InstrumentedAudioContext({ sampleRate: 48000, baseLatency: 0.01, outputLatency: 0.05 });
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);

// (B5) Mock wlipsyncNode with write-counting blockSize setter locked at 256
let blockSizeVal = 256;
let blockSizeWrites = 0;
const fakeWlipNode = {
  _kind: 'wlipsync',
  smoothness: 0.015,
  volumes: { A: 0, E: 0, I: 0, O: 0, U: 0 },
  volume: 0,
  get blockSize() { return blockSizeVal; },
  set blockSize(v) { blockSizeWrites += 1; blockSizeVal = v; },
  connect() {},
  disconnect() {},
};
lip.wlipsyncNode = fakeWlipNode;
lip.activeEngine = 'wlipsync';
lip.wlipsyncReady = true;

for (const rapidMode of [true, false, true, false]) {
  lip.setTuning({ gain: 1.2, vowelIntensity: 1.1, rapidMode, syncOffsetMs: 15 });
  if (typeof lip._applyWLipSyncNodeCadence === 'function') lip._applyWLipSyncNodeCadence();
  const expectedSmooth = rapidMode ? 0.010 : 0.015;
  if (Math.abs(fakeWlipNode.smoothness - expectedSmooth) > 1e-6) {
    throw new Error(`wlipsyncNode.smoothness mismatch for rapidMode=${rapidMode}: got ${fakeWlipNode.smoothness}`);
  }
}
if (blockSizeVal !== 256 || blockSizeWrites !== 0) {
  throw new Error(`blockSize mutated at runtime! val=${blockSizeVal}, writes=${blockSizeWrites}`);
}

// (B6) netSyncDelayNode = clamp(getEstimatedAcousticLatencySec() - 0.012 + syncOffsetSec, 0, 0.75)
const delayCases = [
  [0.010, 0.0, 0.048],
  [0.060, 0.0, 0.048],
  [0.060, 0.030, 0.078],
  [0.900, 0.0, 0.75],
  [0.220, 0.060, 0.268],
];
for (const [hw, off, expected] of delayCases) {
  ctx.baseLatency = 0;
  ctx.outputLatency = hw;
  lip.setSyncOffsetMs(Math.round(off * 1000));
  const got = lip.getAnalysisDelaySec();
  if (Math.abs(got - expected) > 1e-4) {
    throw new Error(`delay formula mismatch for hw=${hw}, off=${off}: got ${got}, want ${expected}`);
  }
}

// (B6) HTML5 zero-delay analysis path MUST bypass netSyncDelayNode
const zeroDelayNode = lip.getZeroDelayAnalysisNode();
if (!zeroDelayNode) throw new Error('Missing getZeroDelayAnalysisNode()');
const delayNode = ctx.createdNodes.find((n) => n._kind === 'delay');
if (zeroDelayNode === delayNode) throw new Error('getZeroDelayAnalysisNode must not be netSyncDelayNode');
const h5Src = ctx.createBufferSource();
lip.connectZeroDelayAnalysisSource(h5Src);
if (h5Src.outputs.includes(delayNode)) throw new Error('HTML5 zero-delay source connected to netSyncDelayNode!');
const reachesDelay = (node, seen = new Set()) => {
  if (!node || seen.has(node)) return false;
  seen.add(node);
  if (node === delayNode) return true;
  return (node.outputs || []).some((o) => reachesDelay(o, seen));
};
if (reachesDelay(h5Src)) throw new Error('HTML5 zero-delay mirror path traverses netSyncDelayNode!');

// (B7) Check attack/release response & _runningPeak floor 0.13
const srcText = __LIP_SRC__;
for (const [label, pat] of [
  ['volAttackTc=0.010', /volAttackTc\s*[:=]\s*0\.01(?:0)?\b/],
  ['gateAttackTc=0.008', /gateAttackTc\s*[:=]\s*0\.008\b/],
  ['vowelAttackTc=0.016', /vowelAttackTc\s*[:=]\s*0\.016\b/],
  ['openAttackTc=0.012', /openAttackTc\s*[:=]\s*0\.012\b/],
  ['runningPeak floor 0.13', /0\.13\b/],
]) {
  if (!pat.test(srcText)) throw new Error('Missing R09 constant in lipsync-engine.js: ' + label);
}
print('AC06_B5_B6_B7_OK');
"""
        res = _run_jsc(mjs, {"__LIP_PATH__": _js_lit("lipsync-engine.js"), "__LIP_SRC__": json.dumps(lip_src)})
        self.assertIn("AC06_B5_B6_B7_OK", res.stdout)


# ---------------------------------------------------------------------------
# AC07, AC09, AC11: Stage B8, Frontend Streaming + Clause0a/0b, 120fps Zero-GC & HUD
# ---------------------------------------------------------------------------

class TestTask5StageStreamingAndZeroGC(unittest.TestCase):
    def test_ac07_b8_stage_first_frame_mouth_open_smooth_release_and_skill02_closed_eyes(self):
        emap = json.loads((pathlib.Path(STUDIO_DIR) / "config/emotion_map.json").read_text(encoding="utf-8"))
        meta = server.build_model_metadata()
        mjs = r"""
import { MeguminLive2DStage, computeLipSyncMouthOpenY } from __STAGE_PATH__;

// (1) Pure helper unit check: attack avoids quadratic attenuation, release smoothly closes
const atk = computeLipSyncMouthOpenY({ baseOpenY: 0.0, targetOpenY: 0.9, blendWeight: 0.25, speaking: true, prevBlendWeight: 0.0 });
if (atk < 0.89) throw new Error('computeLipSyncMouthOpenY quadratically attenuated attack: ' + atk);
const rel1 = computeLipSyncMouthOpenY({ baseOpenY: 0.0, targetOpenY: 0.5, blendWeight: 0.5, speaking: false, prevBlendWeight: 0.8 });
const rel2 = computeLipSyncMouthOpenY({ baseOpenY: 0.0, targetOpenY: 0.2, blendWeight: 0.2, speaking: false, prevBlendWeight: 0.5 });
const rel3 = computeLipSyncMouthOpenY({ baseOpenY: 0.0, targetOpenY: 0.0, blendWeight: 0.0, speaking: false, prevBlendWeight: 0.2 });
if (!(rel1 > rel2 && rel2 > rel3 && rel3 === 0)) {
  throw new Error('Release not monotonically converging to 0: ' + JSON.stringify([rel1, rel2, rel3]));
}

// (2) Full _applyLipSync frame-by-frame with 00_Skill_02 closed eyes protected
const stage = new MeguminLive2DStage();
stage.modelMeta = __META_JSON__;
stage.setEmotionMap(__EMAP_JSON__);

const pids = [
  'PARAM_MOUTH_OPEN_Y', 'PARAM_MOUTH_FORM', 'PARAM_MOUTH_01', 'PARAM_MOUTH_02',
  'PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN', 'PARAM_LIGHT',
];
const vals = new Float32Array([0.0, 0.0, 0.0, 0.0, 0.005, 0.005, 0.0]);
const fakeCore = {
  _model: { parameters: { values: vals } },
  getParameterValueByIndex: (i) => vals[i],
  setParameterValueByIndex: (i, v) => { vals[i] = v; },
};
pids.forEach((id, i) => {
  stage.paramMap.set(id, { id, index: i, min: -1.0, max: 2.0, def: 0.0, role: id.includes('MOUTH') ? 'mouth' : 'face' });
});
if (typeof stage._rebuildParamTables === 'function') stage._rebuildParamTables();
stage.playingMotion = '00_Skill_02';

let mockFrame = {
  speaking: true,
  volume: 0.8,
  activeEngine: 'wlipsync',
  vowels: { A: 0.9, I: 0, U: 0, E: 0, O: 0 },
  targetParams: { PARAM_MOUTH_OPEN_Y: 0.9, PARAM_MOUTH_FORM: 0.2, PARAM_MOUTH_01: 0, PARAM_MOUTH_02: 0 },
};
stage.lipSyncEngine = { update: () => mockFrame };

// Frame 1 (16ms): short syllable attack must reach >= 0.8 * 0.9 immediately!
stage._applyLipSync(fakeCore, 0.016);
const openFrame1 = vals[0];
if (openFrame1 < 0.8 * 0.9) {
  throw new Error(`First frame PARAM_MOUTH_OPEN_Y too low (quadratic bug): ${openFrame1} < 0.72`);
}
if (vals[4] > 0.05 || vals[5] > 0.05) {
  throw new Error(`_applyLipSync disturbed 00_Skill_02 closed eyes: L=${vals[4]}, R=${vals[5]}`);
}

// Release frames: target drops to 0, speaking=false -> monotonic convergence to 0
mockFrame = {
  speaking: false,
  volume: 0.0,
  activeEngine: 'wlipsync',
  vowels: { A: 0, I: 0, U: 0, E: 0, O: 0 },
  targetParams: { PARAM_MOUTH_OPEN_Y: 0.0, PARAM_MOUTH_FORM: 0.0, PARAM_MOUTH_01: 0, PARAM_MOUTH_02: 0 },
};
let prev = openFrame1;
for (let f = 0; f < 40; f++) {
  vals[0] = 0.0; // base motion closed mouth
  stage._applyLipSync(fakeCore, 0.016);
  if (vals[0] > prev + 1e-4) throw new Error(`Release not monotonic at frame ${f}: ${vals[0]} > ${prev}`);
  prev = vals[0];
}
if (prev > 0.01) throw new Error('Mouth did not converge to 0 after release: ' + prev);
if (vals[4] > 0.05 || vals[5] > 0.05) throw new Error('00_Skill_02 closed eyes violated during release');
print('AC07_B8_OK frame1=' + openFrame1.toFixed(4));
"""
        res = _run_jsc(
            mjs,
            {
                "__STAGE_PATH__": _js_lit("live2d-stage.js"),
                "__META_JSON__": json.dumps(meta, ensure_ascii=False),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("AC07_B8_OK", res.stdout)

    def test_ac09_frontend_streaming_clause0a_0b_continuation_fallback_and_interrupt(self):
        emap = json.loads((pathlib.Path(STUDIO_DIR) / "config/emotion_map.json").read_text(encoding="utf-8"))
        mjs = JSC_AUDIO_PREAMBLE + r"""
import { DialogueController, splitFirstSegmentClause, parseNdjsonStreamChunk } from __CTRL_PATH__;
import { ChoreographyDirector } from __DIR_PATH__;

// (1) Pure splitFirstSegmentClause boundary matrix
const shortText = '短いセリフですが二十四文字以下です。'; // <= 24
const rShort = splitFirstSegmentClause(shortText);
if (rShort.split !== false || rShort.clause0a !== shortText || rShort.clause0b !== '') {
  throw new Error('<=24 text should not split: ' + JSON.stringify(rShort));
}
const noPunct = 'ああああああああああああああああああああああああああああ';
if (splitFirstSegmentClause(noPunct).split !== false) {
  throw new Error('No-punct text should not split');
}
const earlyOnly = 'あっ！ああああああああああああああああああああああああああ'; // punct at idx 2 (< 8)
if (splitFirstSegmentClause(earlyOnly).split !== false) {
  throw new Error('Punct before [8,26] should not split');
}
const lateOnly = 'あああああああああああああああああああああああああああ。続くよ'; // punct at idx 27 (> 26)
if (splitFirstSegmentClause(lateOnly).split !== false) {
  throw new Error('Punct after [8,26] should not split');
}
const longQuote = '我が名はめぐみん！紅魔族随一の魔法の使い手にして、爆裂魔法を操る者！';
const rLong = splitFirstSegmentClause(longQuote);
if (!rLong.split || rLong.clause0a + rLong.clause0b !== longQuote || rLong.clause0a.length < 8 || rLong.clause0b.length < 2) {
  throw new Error('Valid long text split failed: ' + JSON.stringify(rLong));
}
const withQuote = '「我が究極の爆裂魔法！？」見せてあげましょう、この紅魔の真髄を！';
const rQ = splitFirstSegmentClause(withQuote);
if (!rQ.split || rQ.clause0a + rQ.clause0b !== withQuote || !rQ.clause0a.endsWith('」')) {
  throw new Error('Closing quote/repeated punct not consumed cleanly: ' + JSON.stringify(rQ));
}

// (2) parseNdjsonStreamChunk partial-line + CRLF safety
const p1 = parseNdjsonStreamChunk('', '{"type":"segment","index":0}\r\n{"type":"do');
const p2 = parseNdjsonStreamChunk(p1.carry, 'ne","ok":true}\r\n');
if (p1.events.length !== 1 || p2.events.length !== 1 || p2.carry !== '' || p2.events[0].type !== 'done') {
  throw new Error('parseNdjsonStreamChunk failed: ' + JSON.stringify({ p1, p2 }));
}

// (3) Streaming DialogueController: clause0a (0.25, keepSessionOpen) -> clause0b (continuationToken) + seg1 prefetch
const seg0 = { ja: longQuote, zh: '吾名惠惠！红魔族首屈一指的魔法使，操控爆裂魔法之人！', emotion: 'excited', intensity: 'high', flavor: 'chant', lang: 'ja' };
const seg1 = { ja: '魔力が空になりました、おんぶしてください。', zh: '魔力空了，请背我回去。', emotion: 'sad', intensity: 'low', flavor: 'exhausted', lang: 'ja' };
const speakCalls = [];
const prefetchCalls = [];
const preloadedPlans = [];
const appliedPlans = [];
let onAudioStartCount = 0;

const director = new ChoreographyDirector({ emotionMap: __EMAP_JSON__ });
director.setSeed(7);
const ctrl = new DialogueController({
  stage: {
    setEmotionMap() {},
    setAnticipationActive() {},
    preloadDirectorPlan: async (p) => { preloadedPlans.push(p); return true; },
    applyDirectorPlan: async (p) => { appliedPlans.push(p); return p; },
    applyEmotion: async (e) => ({ emotion: e }),
    getOverlayTelemetry: () => ({ activeOverlays: [], coreParamSnapshot: { PARAM_LIGHT: 0 } }),
  },
  audioBus: {
    supportsAudioStartSync: true,
    supportsStreamContinuation: true,
    ensureAudioReady: async () => true,
    stop() {},
    stopAll() {},
    finalizeStreamContinuation: async () => ({ finalized: true, url: null }),
    getAudioDynamicsState: () => ({ dynamicAudioEnabled: true, masterVolume: 1.0 }),
    speakStream: async (payload, opts = {}) => {
      speakCalls.push({ payload, opts });
      if (typeof opts.onAudioStart === 'function') { onAudioStartCount += 1; opts.onAudioStart({ driver: 'webaudio' }); }
      if (opts.keepSessionOpen) {
        return { aborted: false, driver: 'webaudio', continuationToken: 'tok-0a' };
      }
      return { aborted: false, driver: 'webaudio' };
    },
    synthesizeWav: async (payload) => {
      prefetchCalls.push(payload);
      return { audioBuffer: { duration: 0.1 }, wavBlob: new MockBlob([]), pcmInfo: { sampleRate: 24000, samples: new Int16Array(10) } };
    },
    playDecodedBuffer: async (_buf, opts = {}) => {
      if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
      return { aborted: false };
    },
    waitForPlaybackEnd: async () => true,
  },
  director,
  ttsOptionsProvider: () => ({ streaming_interval: 0.32, temperature: 0.7, top_p: 0.85, dynamicAudioEnabled: true }),
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async (url, opts) => {
    if (url !== '/api/chat/stream') throw new Error('Expected default POST /api/chat/stream, got ' + url);
    return makeNdjsonResponse([
      { delayMs: 2, msg: { type: 'segment', index: 0, segment: seg0 } },
      { delayMs: 5, msg: { type: 'segment', index: 1, segment: seg1 } },
      { delayMs: 5, msg: { type: 'done', ok: true, fallback: false, retried: false, provider: 'mock', model: 'mock', latency_ms: 12, turn_count: 1, segments: [seg0, seg1] } },
    ], { signal: opts.signal });
  },
});
ctrl.setConfig({ emotions: { neutral: __EMAP_JSON__.neutral }, director_config: __EMAP_JSON__ });

const turnRes = await ctrl.sendMessage('自我介绍一下吧');
if (!turnRes.ok || speakCalls.length !== 1) {
  throw new Error('Expected single-pass coherent seg0 speakStream call (no comma split), got ' + speakCalls.length);
}
if (speakCalls[0].payload.text !== longQuote || speakCalls[0].payload.streaming_interval !== 0.32 || speakCalls[0].opts.keepSessionOpen !== false) {
  throw new Error('Single-pass seg0 contract mismatch: ' + JSON.stringify(speakCalls[0].payload));
}
if (!(speakCalls[0].payload.max_new_tokens >= 80 && speakCalls[0].payload.max_new_tokens <= 400) || speakCalls[0].opts.skipReplayWav !== true) {
  throw new Error('Dynamic max_new_tokens / skipReplayWav mismatch: ' + JSON.stringify({ p: speakCalls[0].payload, opts: speakCalls[0].opts }));
}
if (onAudioStartCount !== 1) throw new Error('Expected strictly 1 onAudioStart for coherent seg0, got ' + onAudioStartCount);
if (preloadedPlans.length < 1) throw new Error('Segment 0 motion was not preloaded');
const segApplies = appliedPlans.filter((p) => p && p.recipeId !== 'settle:neutral');
if (segApplies.length !== 2) throw new Error('Expected 2 segment motion applies (seg0 + seg1), got ' + JSON.stringify(segApplies));
if (prefetchCalls.length !== 1 || prefetchCalls[0].text !== seg1.ja) {
  throw new Error('Segment 1 WAV prefetch missing: ' + JSON.stringify(prefetchCalls));
}

// (4) HTTP 404 on /api/chat/stream auto-fallbacks to POST /api/chat
const visited = [];
ctrl.fetchImpl = async (url) => {
  visited.push(url);
  if (url === '/api/chat/stream') return { ok: false, status: 404, headers: { get: () => null }, json: async () => ({ ok: false }) };
  return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ ok: true, fallback: false, retried: false, provider: 'mock', segments: [seg1], turn_count: 2 }) };
};
const fb404 = await ctrl.sendMessage('404回退测试');
if (!fb404.ok || visited[0] !== '/api/chat/stream' || visited[1] !== '/api/chat') {
  throw new Error('404 fallback failed: ' + JSON.stringify(visited));
}

// (5) Fallback done (0 segment events, fallback: true) renders zh text WITHOUT invoking TTS
const subs = [];
ctrl.onSubtitleChange = (s) => { if (s && s.zh) subs.push(s.zh); };
const speakBefore = speakCalls.length;
ctrl.fetchImpl = async (_u, opts) => makeNdjsonResponse([
  { delayMs: 2, msg: { type: 'done', ok: true, fallback: true, retried: true, provider: 'openai_compatible', segments: [{ ja: '', zh: '兜底纯文本字幕渲染', emotion: 'neutral', lang: 'zh' }], turn_count: 2 } },
], { signal: opts.signal });
await ctrl.sendMessage('兜底渲染测试');
if (!subs.includes('兜底纯文本字幕渲染') || speakCalls.length !== speakBefore) {
  throw new Error(`Fallback done failed: subs=${JSON.stringify(subs)}, speakDelta=${speakCalls.length - speakBefore}`);
}

// (6) Mid-stream interrupt() cancels stream reader, aborts prefetch, calls finalize/stop, advances turnId
let readerCancelled = false;
let busStopped = 0;
ctrl.audioBus.stop = () => { busStopped += 1; };
ctrl.fetchImpl = async (_u, opts) => makeNdjsonResponse([
  { delayMs: 2, msg: { type: 'segment', index: 0, segment: seg0 } },
  { delayMs: 5000, msg: { type: 'done', ok: true, fallback: false, segments: [seg0], turn_count: 3 } },
], { signal: opts.signal, onCancel: () => { readerCancelled = true; } });
const turnBefore = ctrl.getState().turnId;
const pInt = ctrl.sendMessage('打断流式测试');
await delayMs(20);
ctrl.interrupt();
await pInt;
if (!readerCancelled || busStopped < 1 || ctrl.getState().turnId <= turnBefore) {
  throw new Error(`interrupt() incomplete: cancelled=${readerCancelled}, busStopped=${busStopped}, turn=${ctrl.getState().turnId}`);
}
print('AC09_STREAMING_CLAUSE_OK');
"""
        res = _run_jsc(
            mjs,
            {
                "__CTRL_PATH__": _js_lit("dialogue-controller.js"),
                "__DIR_PATH__": _js_lit("choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("AC09_STREAMING_CLAUSE_OK", res.stdout)

    def test_ac11_120fps_zero_gc_param_tables_physics_wsola_pool_and_30hz_hud(self):
        phys_src = (JS_DIR / "physics-engine.js").read_text(encoding="utf-8")
        html_src = pathlib.Path(STUDIO_DIR, "index.html").read_text(encoding="utf-8")

        # Static audit on physics hot methods: 0 toFixed() in stepPostPhysics / _evalWind / AnchorTracker.step
        for fn_name in ("stepPostPhysics(", "_evalWind("):
            idx = phys_src.find(fn_name)
            self.assertGreater(idx, 0, f"Could not locate {fn_name} in physics-engine.js")
            snippet = phys_src[idx:idx + 3500]
            self.assertNotIn("toFixed(", snippet, f"Hot path {fn_name} still calls toFixed()")

        mjs = r"""
import { MeguminLive2DStage } from __STAGE_PATH__;
import { MeguminPhysicsEngine } from __PHYS_PATH__;
import { WsolaStreamer } from __AD_PATH__;

// (1) live2d-stage.js: TypedArray index/bounds tables + direct _model.parameters.values fast path + fallback
const stage = new MeguminLive2DStage();
const paramIds = ['PARAM_MOUTH_OPEN_Y', 'PARAM_MOUTH_FORM', 'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_ANGLE_Z', 'PARAM_BODY_ANGLE_X', 'PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN'];
const values = new Float32Array(paramIds.length);
const mins = new Float32Array(paramIds.length).fill(-30);
const maxs = new Float32Array(paramIds.length).fill(30);
const defs = new Float32Array(paramIds.length).fill(0);
let byIdxCalls = 0;
const coreFast = {
  _model: { parameters: { ids: paramIds, values, minimumValues: mins, maximumValues: maxs, defaultValues: defs, count: paramIds.length } },
  getParameterCount: () => paramIds.length,
  getParameterId: (i) => paramIds[i],
  getParameterMinimumValue: (i) => mins[i],
  getParameterMaximumValue: (i) => maxs[i],
  getParameterDefaultValue: (i) => defs[i],
  getParameterValueByIndex: (i) => { byIdxCalls += 1; return values[i]; },
  setParameterValueByIndex: (i, v) => { byIdxCalls += 1; values[i] = v; },
};
paramIds.forEach((id, i) => stage.paramMap.set(id, { id, index: i, min: -30, max: 30, def: 0, role: 'face' }));
if (typeof stage._rebuildParamTables === 'function') stage._rebuildParamTables();
if (!(stage._paramMins instanceof Float32Array) || !(stage._paramMaxs instanceof Float32Array)) {
  throw new Error('Stage missing Float32Array parameter bounds tables');
}
const hasInt16 = Object.values(stage).some((v) => v instanceof Int16Array);
if (!hasInt16) throw new Error('Stage missing Int16Array parameter index table');

// Direct TypedArray write skips get/setParameterValueByIndex
stage._writeParam(coreFast, 'PARAM_ANGLE_X', 12.5);
const gotFast = stage._readParam(coreFast, 'PARAM_ANGLE_X');
if (Math.abs(gotFast - 12.5) > 1e-4 || Math.abs(values[2] - 12.5) > 1e-4 || byIdxCalls !== 0) {
  throw new Error(`Direct TypedArray hot path not used: got=${gotFast}, val=${values[2]}, byIdxCalls=${byIdxCalls}`);
}
// Stub fallback when _model.parameters.values is absent
let stubVal = 0;
const coreStub = { getParameterValueByIndex: () => stubVal, setParameterValueByIndex: (_i, v) => { stubVal = v; } };
stage._writeParam(coreStub, 'PARAM_ANGLE_X', 7.25);
if (Math.abs(stage._readParam(coreStub, 'PARAM_ANGLE_X') - 7.25) > 1e-4) {
  throw new Error('Fallback get/setParameterValueByIndex broken');
}

// (2) physics-engine.js: 10000 steady-state frames < 0.15ms/frame + lazy getTelemetry()
const phys = new MeguminPhysicsEngine();
const pNames = [
  'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_ANGLE_Z',
  'PARAM_BODY_ANGLE_X', 'PARAM_BODY_ANGLE_Y', 'PARAM_BODY_ANGLE_Z',
  'PARAM_BREATH', 'PARAM_STEP', 'PARAM_STRETCH', 'PARAM_SHOLDER_POSITION',
  'PARAM_ARM_L_01', 'PARAM_ARM_R_01',
  'PARAM_HAIR_FRONT', 'PARAM_HAIR_SIDE', 'PARAM_HAIR_BACK', 'PARAM_HAIR_SIDE_L', 'PARAM_HAIR_SIDE_R',
  'PARAM_CLOAK', 'PARAM_CLOAK_01', 'PARAM_CLOAK_02', 'PARAM_RIBBON', 'PARAM_SKIRT',
  'PARAM_HAT', 'PARAM_BUST_Y',
];
const pVals = new Float32Array(pNames.length);
const pMap = new Map();
pNames.forEach((id, i) => pMap.set(id, { id, index: i, min: -30, max: 30, def: 0 }));
const physCore = {
  _model: { parameters: { values: pVals } },
  getParameterValueByIndex: (i) => pVals[i],
  setParameterValueByIndex: (i, v) => { pVals[i] = v; },
};
phys.bindParamMap(pMap);
phys.setPreset('silky');
for (let i = 0; i < 200; i++) phys.stepPostPhysics(physCore, 1 / 120, i / 120); // warm-up JIT
const t0 = performance.now();
for (let i = 0; i < 10000; i++) {
  pVals[0] = Math.sin(i * 0.05) * 10;
  pVals[3] = Math.cos(i * 0.03) * 5;
  phys.stepPostPhysics(physCore, 1 / 120, (i + 200) / 120);
}
const msPerFrame = (performance.now() - t0) / 10000;
if (msPerFrame >= 0.15) {
  throw new Error(`physics-engine.js steady-state frame too slow: ${msPerFrame.toFixed(4)}ms >= 0.15ms`);
}
const telem = phys.getTelemetry();
if (!telem || typeof telem !== 'object') throw new Error('getTelemetry() failed');

// (3) WsolaStreamer: 200 chunks reuse the same underlying ArrayBuffers in steady state
const ws = new WsolaStreamer({ sampleRate: 24000, rate: 1.14 });
const chunk = new Float32Array(7680);
for (let i = 0; i < chunk.length; i++) chunk[i] = 0.25 * Math.sin(2 * Math.PI * 240 * i / 24000);
for (let i = 0; i < 5; i++) ws.pushChunk(chunk, { zeroCopy: true }); // warm-up capacity
const inBufRef = (ws._inPool || ws._inBuf)?.buffer;
const preSqRef = (ws._prefixSqPool || ws._prefixSq)?.buffer;
const outRef = ws._outPool?.buffer;
if (!inBufRef || !preSqRef) throw new Error('WsolaStreamer missing pooled TypedArrays');
for (let i = 0; i < 200; i++) {
  ws.pushChunk(chunk, { zeroCopy: true });
  if ((ws._inPool || ws._inBuf).buffer !== inBufRef) throw new Error('WsolaStreamer reallocated input buffer at chunk ' + i);
  if ((ws._prefixSqPool || ws._prefixSq).buffer !== preSqRef) throw new Error('WsolaStreamer reallocated prefixSq buffer at chunk ' + i);
  if (outRef && ws._outPool.buffer !== outRef) throw new Error('WsolaStreamer reallocated outPool buffer at chunk ' + i);
}

// (4) HUD 30Hz dirty-check throttle & collapsed skip check on index.html
const html = __HTML_SRC__;
if (!/33\b/.test(html) || !/0\.01\b/.test(html) || !/collapsed/.test(html)) {
  throw new Error('index.html missing 33ms / 0.01 / collapsed HUD throttle logic');
}
// Extract pure helper if exported/defined in index.html, or verify behavior against extracted onLipSyncFrame guard
const mFn = html.match(/function\s+createHudTelemetryUpdater\b[\s\S]*?\n\}/) || html.match(/function\s+shouldUpdateHudTelemetry\b[\s\S]*?\n\}/);
if (mFn) {
  const fn = new Function(mFn[0] + '; return typeof shouldUpdateHudTelemetry === "function" ? shouldUpdateHudTelemetry : createHudTelemetryUpdater;')();
  if (fn.name === 'shouldUpdateHudTelemetry') {
    if (fn({ collapsed: true, hidden: false, nowMs: 1000, lastMs: 0, delta: 0.5, speakingChanged: false })) {
      throw new Error('HUD updated while collapsed');
    }
    if (fn({ collapsed: false, hidden: false, nowMs: 1016, lastMs: 1000, delta: 0.5, speakingChanged: false })) {
      throw new Error('HUD updated within <33ms');
    }
    if (fn({ collapsed: false, hidden: false, nowMs: 1040, lastMs: 1000, delta: 0.004, speakingChanged: false })) {
      throw new Error('HUD updated for delta < 0.01');
    }
    if (!fn({ collapsed: false, hidden: false, nowMs: 1040, lastMs: 1000, delta: 0.02, speakingChanged: false })) {
      throw new Error('HUD skipped valid >=33ms & >=0.01 update');
    }
  }
}
print(`AC11_ZERO_GC_AND_HUD_OK physMs=${msPerFrame.toFixed(4)}`);
"""
        res = _run_jsc(
            mjs,
            {
                "__STAGE_PATH__": _js_lit("live2d-stage.js"),
                "__PHYS_PATH__": _js_lit("physics-engine.js"),
                "__AD_PATH__": _js_lit("audio-dynamics.js"),
                "__HTML_SRC__": json.dumps(html_src),
            },
        )
        self.assertIn("AC11_ZERO_GC_AND_HUD_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
