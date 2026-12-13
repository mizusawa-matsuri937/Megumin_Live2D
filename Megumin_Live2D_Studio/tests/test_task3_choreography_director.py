"""Pure-stdlib offline test matrix for Task 3 decoupled choreography & director engine.

100% Python standard library (compatible with .venv_qwen Python 3.12 and host python3 3.14).
All frontend ES Module tests execute directly under macOS bare `jsc -m` without DOM globals.
All environment/SQLite tests run inside `tempfile.TemporaryDirectory()` with dynamically
constructed fake keys and NEVER read `Megumin_Live2D_Studio/.env` or mutate production
`Megumin_Live2D_Studio/data/memory.sqlite3`.
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import py_compile
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client
import memory_store
import rag_retriever
import server

JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

EXPECTED_13_FLAVORS = frozenset(
    {
        "default",
        "gentle",
        "smug",
        "serious",
        "doubt",
        "puzzle",
        "wry",
        "bluff",
        "sulk",
        "fierce",
        "flustered",
        "chant",
        "exhausted",
    }
)
EXPECTED_8_EMOTIONS = (
    "neutral",
    "happy",
    "proud",
    "angry",
    "sad",
    "shy",
    "surprised",
    "excited",
)
NEWLY_UNLOCKED_11_MOTIONS = frozenset(
    {
        "00_Happy_02",
        "00_Appeal_01",
        "00_Skill_01",
        "00_Skill_02",
        "00_Anger_02",
        "00_Anger_03",
        "00_Cry_01",
        "00_Doubt_01",
        "00_Puzzle_01",
        "00_Serious_01",
        "00_Upset_01",
    }
)
EIGHT_FRONTEND_JS_MODULES = (
    "audio-dynamics.js",
    "choreography-director.js",
    "dialogue-controller.js",
    "lipsync-engine.js",
    "live2d-stage.js",
    "motion-choreography.js",
    "physics-engine.js",
    "tts-audio-bus.js",
)
BAD_JA_WORDS = (
    "べ、別に",
    "いくぞ",
    "だぜ",
    "ウォルバック",
    "頭目大人",
    "お嬢様",
    "ですわ",
    "あたし",
    "わたくし",
    "俺",
    "お前",
    "てめえ",
    "Explosion",
    "...",
)
ARCHAIC_GAII_RE = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
BARE_BOKU_RE = re.compile(r"(?<![下公])僕")
BAD_JA_CHAR_RE = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")


def _make_fake_sk(tag: str) -> str:
    """Build a synthetic secret-shaped token dynamically without hardcoded literals."""
    return "sk" + "-" + tag + "9" * 16


def _run_jsc_module(
    mjs_template: str,
    replacements: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Write a temporary ESM script and execute it with macOS bare `jsc -m`."""
    if not os.path.isfile(JSC_BIN):
        raise AssertionError(f"Missing macOS JavaScriptCore binary: {JSC_BIN}")
    src = mjs_template
    if replacements:
        for placeholder, value in replacements.items():
            src = src.replace(placeholder, value)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".mjs", delete=True
    ) as tf:
        tf.write(src)
        tf.flush()
        proc = subprocess.run(
            [JSC_BIN, "-m", tf.name],
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    if proc.returncode != 0:
        raise AssertionError(
            f"jsc -m failed (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def _js_path_lit(rel_from_studio: str) -> str:
    """Return a JSON-quoted absolute path string for ESM imports inside `jsc -m`."""
    return json.dumps(str((pathlib.Path(STUDIO_DIR) / rel_from_studio).resolve()))


def _load_emotion_map() -> dict:
    emap_path = pathlib.Path(STUDIO_DIR) / "config" / "emotion_map.json"
    return json.loads(emap_path.read_text(encoding="utf-8"))


class _LoopbackOpenAIStub:
    """Reusable loopback OpenAI-compatible HTTP stub with deterministic cleanup."""

    def __init__(self, reply_fn):
        self.captured: list[dict] = []
        self._reply_fn = reply_fn
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                idx = len(parent.captured)
                parent.captured.append(payload)
                content = parent._reply_fn(idx, payload)
                body = json.dumps(
                    {
                        "id": f"t3-stub-{idx}",
                        "choices": [{"message": {"role": "assistant", "content": content}}],
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TestTask3BoundaryAndSecurity(unittest.TestCase):
    """AC01 / R01-R02: stdlib whitelist, bare jsc -m ESM loading, 404 whitelist & redaction."""

    def test_01_stdlib_only_ast_and_workspace_boundaries(self):
        root = pathlib.Path(WORKSPACE_DIR)
        studio = pathlib.Path(STUDIO_DIR)

        self.assertFalse((studio / ".git").exists(), "Forbidden nested .git inside Studio")
        if (root / ".git").exists():
            self.assertTrue((root / ".gitignore").is_file(), "Root .git requires .gitignore")
            gitignore_lines = {ln.strip() for ln in (root / ".gitignore").read_text(encoding="utf-8").splitlines()}
            for protected_pat in (".env", "classified/", "Megumin_Live2D_Studio/data/backups/", "Megumin_Live2D_Studio/data/*.sqlite3"):
                self.assertIn(protected_pat, gitignore_lines, f".gitignore missing required guard: {protected_pat}")
        self.assertFalse((root / "data").exists(), "Forbidden root-level data/ outside STUDIO_DIR")
        self.assertFalse((studio / "package.json").exists(), "Forbidden package.json in Studio")
        self.assertFalse((studio / "node_modules").exists(), "Forbidden node_modules in Studio")

        banned_pkgs = (
            "jieba",
            "faiss",
            "chromadb",
            "sqlite_vec",
            "openai",
            "httpx",
            "fastapi",
            "uvicorn",
            "dotenv",
            "aiohttp",
            "flask",
        )
        for pkg in banned_pkgs:
            self.assertIsNone(
                importlib.util.find_spec(pkg),
                f"Forbidden third-party package available in runtime: {pkg}",
            )

        py_files = [
            p for p in sorted(studio.rglob("*.py")) if "__pycache__" not in p.parts
        ]
        self.assertGreaterEqual(len(py_files), 10)
        stdlib_names = sys.stdlib_module_names
        local_allow = {p.stem for p in py_files} | {"Megumin_Live2D_Studio"}

        for py_path in py_files:
            py_compile.compile(str(py_path), doraise=True)
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    mods = [node.module.split(".")[0]]
                else:
                    continue
                for mod in mods:
                    self.assertTrue(
                        mod in stdlib_names or mod in local_allow,
                        f"Non-stdlib import {mod!r} in {py_path}",
                    )

        env_ex = (studio / ".env.example").read_text(encoding="utf-8")
        self.assertIsNotNone(
            re.search(r"^DEEPSEEK_API_KEY=\s*$", env_ex, flags=re.M),
            ".env.example must preserve empty DEEPSEEK_API_KEY=",
        )
        sk_scan_re = re.compile(r"(?<![A-Za-z0-9_])sk" + r"-[A-Za-z0-9._-]{12,}")
        placeholder_sk = "sk" + "-your-api-key-here"
        for p in studio.rglob("*"):
            if p.name == ".env" or "__pycache__" in p.parts or "backups" in p.parts:
                continue
            if p.is_file() and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
                cleaned = p.read_text(encoding="utf-8", errors="ignore").replace(placeholder_sk, "")
                self.assertIsNone(
                    sk_scan_re.search(cleaned),
                    f"Potential hardcoded sk- secret detected in {p}",
                )

        self.assertTrue(
            {"DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_ENV_FILE"}
            <= set(server._WORKER_STRIPPED_ENV_KEYS)
        )

    def test_02_all_seven_frontend_esm_bare_jsc_load_and_headless_instantiation(self):
        self.assertTrue(os.path.isfile(JSC_BIN), f"Missing macOS jsc binary: {JSC_BIN}")
        js_dir = pathlib.Path(STUDIO_DIR) / "js"
        present_js = sorted(p.name for p in js_dir.glob("*.js"))
        for fname in EIGHT_FRONTEND_JS_MODULES:
            self.assertIn(fname, present_js, f"Missing frontend ES module: js/{fname}")
            proc = subprocess.run(
                [JSC_BIN, "-m", str((js_dir / fname).resolve())],
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Bare jsc -m failed on js/{fname}:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
            )

        mjs_inst = r"""
import { ChoreographyDirector } from __DIR_PATH__;
import { DialogueController } from __CTRL_PATH__;
import { MeguminIdleChoreographer } from __MCH_PATH__;
import { MeguminLive2DStage } from __STAGE_PATH__;

if (typeof window !== 'undefined' || typeof document !== 'undefined') {
  throw new Error('Expected bare jsc headless environment without DOM globals');
}

const d = new ChoreographyDirector();
const plans = d.planTurn([
  { ja: 'テストです。', zh: '测试一下。', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' },
]);
if (!Array.isArray(plans) || plans.length !== 1 || !plans[0].motion) {
  throw new Error('ChoreographyDirector headless planTurn failed: ' + JSON.stringify(plans));
}

const ctrl = new DialogueController({ director: d });
if (ctrl.getState().state !== 'idle') {
  throw new Error('DialogueController headless init failed');
}

const idle = new MeguminIdleChoreographer(new Map());
if (typeof idle.setConfig !== 'function') {
  throw new Error('MeguminIdleChoreographer headless init failed');
}

const stage = new MeguminLive2DStage();
if (
  !(stage.paramMap instanceof Map) ||
  typeof stage._updateAndApplyOverlays !== 'function' ||
  typeof stage._clampParamLightSafety !== 'function' ||
  typeof stage.preloadDirectorPlan !== 'function' ||
  typeof stage.applyDirectorPlan !== 'function'
) {
  throw new Error('MeguminLive2DStage zero-arg headless instantiation incomplete');
}

print('HEADLESS_ESM_OK');
"""
        res = _run_jsc_module(
            mjs_inst,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__MCH_PATH__": _js_path_lit("js/motion-choreography.js"),
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
            },
        )
        self.assertIn("HEADLESS_ESM_OK", res.stdout)

    def test_03_static_404_whitelist_director_js_serving_and_redact_secrets(self):
        fake_env_sk = _make_fake_sk("envA")
        fake_url_sk = _make_fake_sk("urlB")
        fake_bearer = "tok_" + "bearer_" + "7" * 14
        ds_key_label = "DEEPSEEK_" + "API_KEY"
        llm_key_label = "LLM_" + "API_KEY"

        raw_msg = (
            f"请看Bearer {fake_env_sk}&use_session=0 "
            f"Authorization: Bearer {fake_bearer} "
            f'{ds_key_label}="{fake_url_sk}" '
            f"{llm_key_label}=inline_secret_5566，正常结尾"
        )
        scrubbed = llm_client.redact_secrets(raw_msg, extra_secret="explicit_extra_99")
        for secret in (fake_env_sk, fake_url_sk, fake_bearer, "inline_secret_5566"):
            self.assertNotIn(secret, scrubbed)
        self.assertIn("[REDACTED]", scrubbed)
        self.assertIn("&use_session=0", scrubbed)
        self.assertIn("正常结尾", scrubbed)
        extra_scrub = llm_client.redact_secrets("echo explicit_extra_99 ok", extra_secret="explicit_extra_99")
        self.assertNotIn("explicit_extra_99", extra_scrub)
        self.assertIn("[REDACTED]", extra_scrub)

        with tempfile.TemporaryDirectory() as td:
            iso_env = os.path.join(td, "iso_sec.env")
            iso_db = os.path.join(td, "iso_sec.sqlite3")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            env_patch = {
                "LLM_ENV_FILE": iso_env,
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": iso_db,
                "LLM_PROVIDER": "openai_compatible",
                "DEEPSEEK_API_KEY": fake_env_sk,
                "LLM_API_KEY": "",
                "OPENAI_API_KEY": "",
            }
            log_buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, env_patch, clear=False),
                contextlib.redirect_stdout(log_buf),
                contextlib.redirect_stderr(log_buf),
            ):
                srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                port = srv.server_address[1]
                direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                try:
                    # 1) Static serving of /js/choreography-director.js
                    with direct.open(
                        f"http://127.0.0.1:{port}/js/choreography-director.js", timeout=5
                    ) as resp:
                        self.assertEqual(resp.status, 200)
                        ctype = (resp.headers.get("Content-Type") or "").lower()
                        self.assertIn("javascript", ctype)
                        js_body = resp.read().decode("utf-8")
                        self.assertIn("ChoreographyDirector", js_body)

                    # 2) Public LLM config hides secret, preserves 8-key emotions, exposes director_config
                    with direct.open(
                        f"http://127.0.0.1:{port}/api/llm/config", timeout=5
                    ) as resp:
                        self.assertEqual(resp.status, 200)
                        cfg_raw = resp.read().decode("utf-8")
                        self.assertNotIn(fake_env_sk, cfg_raw)
                        cfg_obj = json.loads(cfg_raw)
                        self.assertNotIn("api_key", cfg_obj)
                        self.assertEqual(len(cfg_obj["emotions"]), 8)
                        self.assertEqual(set(cfg_obj["emotions"].keys()), set(EXPECTED_8_EMOTIONS))
                        self.assertIsInstance(cfg_obj.get("director_config"), dict)
                        self.assertIn("directorPools", cfg_obj["director_config"])

                    # 3) URL-encoded secret scrubbed on /api/rag/preview
                    with direct.open(
                        f"http://127.0.0.1:{port}/api/rag/preview?q=Bearer%20{fake_url_sk}&use_session=0",
                        timeout=5,
                    ) as resp:
                        self.assertEqual(resp.status, 200)
                        rag_raw = resp.read().decode("utf-8")
                        self.assertNotIn(fake_url_sk, rag_raw)
                        self.assertIn("[REDACTED]", rag_raw)

                    # 4) Raw TCP socket 404 probes for all sensitive directories & evasion variants
                    blocked_targets = (
                        "/data/memory.sqlite3",
                        "/data/memory.sqlite3-wal",
                        "/data/knowledge/lore_chunks.json",
                        "/data/backups/task2_baseline/manifest.sha256.json",
                        "/%64ata/memory.sqlite3",
                        "//data/memory.sqlite3",
                        "/DATA/memory.sqlite3",
                        "/js/../data/memory.sqlite3",
                        "/js/..%2fdata/memory.sqlite3",
                        "/js/%2e%2e/data/memory.sqlite3",
                        "/config/llm_config.json",
                        "/config/emotion_map.json",
                        "//config/emotion_map.json",
                        "/CONFIG/emotion_map.json",
                        "/js/%2e%2e/config/emotion_map.json",
                        "/prompts/persona.txt",
                        "/PROMPTS/persona.txt",
                        "/scripts/build_knowledge.py",
                        "/.env",
                        "/.env.example",
                        "/%2eenv",
                        "/server.py",
                    )
                    for target in blocked_targets:
                        with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:
                            raw_req = (
                                f"GET {target} HTTP/1.1\r\n"
                                f"Host: 127.0.0.1:{port}\r\n"
                                f"Connection: close\r\n\r\n"
                            ).encode("ascii")
                            sock.sendall(raw_req)
                            status_line = sock.recv(512).decode("iso-8859-1", errors="replace").splitlines()[0]
                            self.assertIn(
                                " 404 ",
                                status_line,
                                f"Expected HTTP 404 for {target}, got: {status_line}",
                            )
                finally:
                    srv.wait_for_extractions(timeout=2.0)
                    srv.shutdown()
                    srv.server_close()
                    th.join(timeout=2.0)

            logs_captured = log_buf.getvalue()
            self.assertNotIn(fake_env_sk, logs_captured)
            self.assertNotIn(fake_url_sk, logs_captured)


class TestTask3ProtocolAndMemoryCompat(unittest.TestCase):
    """AC02 / R03: 4-key backward compatibility, 6-key cleaning, normalization, retry & SQLite."""

    def test_04_protocol_4key_backward_compat_and_6key_normalization(self):
        self.assertEqual(set(llm_client.VALID_INTENSITIES), {"low", "mid", "high"})
        self.assertEqual(set(llm_client.VALID_FLAVORS), set(EXPECTED_13_FLAVORS))

        # (A) Omitted intensity/flavor -> exact 4-key output for ja & zh
        raw_legacy = json.dumps(
            {
                "segments": [
                    {"ja": "（杖を掲げて）一段目です！", "zh": "第一段！", "emotion": " PROUD "},
                    {"ja": "", "zh": "（叉腰）第二段用中文回答！♪~", "emotion": "HAPPY", "lang": " ZH "},
                ]
            },
            ensure_ascii=False,
        )
        segs_4, err_4 = llm_client.parse_and_validate_segments(raw_legacy)
        self.assertEqual(err_4, "")
        self.assertEqual(
            segs_4,
            [
                {"ja": "一段目です！", "zh": "第一段！", "emotion": "proud", "lang": "ja"},
                {"ja": "", "zh": "第二段用中文回答！", "emotion": "happy", "lang": "zh"},
            ],
        )

        # (B) Explicit 6-key segments across all 3 intensities & all 13 flavors with case/whitespace noise
        all_flavors = sorted(EXPECTED_13_FLAVORS)
        ints_cycle = [" LOW ", "mid", " HIGH ", "low", " MID ", "high"]
        for offset in range(0, len(all_flavors), 6):
            batch = all_flavors[offset : offset + 6]
            raw_6 = json.dumps(
                {
                    "segments": [
                        {
                            "ja": f"テスト台詞第{i + 1}番でございます。",
                            "zh": f"测试台词第{i + 1}句。",
                            "emotion": "angry" if flv == "fierce" else "proud",
                            "intensity": ints_cycle[i],
                            "flavor": f"  {flv.upper() if i % 2 == 0 else flv}  ",
                        }
                        for i, flv in enumerate(batch)
                    ]
                },
                ensure_ascii=False,
            )
            segs_6, err_6 = llm_client.parse_and_validate_segments(raw_6, max_segments=6)
            self.assertEqual(err_6, "")
            self.assertIsNotNone(segs_6)
            assert segs_6 is not None
            self.assertEqual(len(segs_6), len(batch))
            for i, flv in enumerate(batch):
                self.assertEqual(
                    set(segs_6[i].keys()),
                    {"ja", "zh", "emotion", "lang", "intensity", "flavor"},
                )
                self.assertEqual(segs_6[i]["flavor"], flv)
                self.assertEqual(segs_6[i]["intensity"], ints_cycle[i].strip().lower())

        # (C) Invalid intensity/flavor & non-string types + partial single-key presence -> smooth fallback
        raw_dirty = json.dumps(
            {
                "segments": [
                    {
                        "ja": "静かに待っていますね。",
                        "zh": "安静等着哦。",
                        "emotion": "neutral",
                        "intensity": "ULTRA",
                        "flavor": "UNKNOWN_FLAVOR",
                    },
                    {
                        "ja": "どういうことですか？",
                        "zh": "怎么回事呀？",
                        "emotion": "neutral",
                        "intensity": 999,
                        "flavor": " WRY ",
                    },
                    {
                        "ja": "ふふん、任せてください！",
                        "zh": "哼哼，交给我吧！",
                        "emotion": "proud",
                        "intensity": None,
                        "flavor": ["bad_list"],
                    },
                    {
                        "ja": "分かりました。",
                        "zh": "明白了。",
                        "emotion": "neutral",
                        "flavor": "gentle",
                    },
                    {
                        "ja": "もちろんです！",
                        "zh": "当然啦！",
                        "emotion": "happy",
                        "intensity": "LOW",
                    },
                ]
            },
            ensure_ascii=False,
        )
        segs_d, err_d = llm_client.parse_and_validate_segments(raw_dirty, max_segments=6)
        self.assertEqual(err_d, "")
        self.assertIsNotNone(segs_d)
        assert segs_d is not None
        self.assertEqual(segs_d[0]["intensity"], "low")
        self.assertEqual(segs_d[0]["flavor"], "default")
        self.assertEqual(segs_d[1]["intensity"], "mid")
        self.assertEqual(segs_d[1]["flavor"], "wry")
        self.assertEqual(segs_d[2]["intensity"], "mid")
        self.assertEqual(segs_d[2]["flavor"], "default")
        self.assertEqual(segs_d[3]["intensity"], "mid")
        self.assertEqual(segs_d[3]["flavor"], "gentle")
        self.assertEqual(segs_d[4]["intensity"], "low")
        self.assertEqual(segs_d[4]["flavor"], "default")

        # (D) Double-failure fallback segment keeps exact 4-key dict
        stub = _LoopbackOpenAIStub(lambda _idx, _payload: "NOT_JSON_AT_ALL")
        try:
            with tempfile.TemporaryDirectory() as td:
                iso_env = os.path.join(td, "fb.env")
                pathlib.Path(iso_env).write_text("", encoding="utf-8")
                cfg = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": iso_env,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                        "DEEPSEEK_API_KEY": _make_fake_sk("fb4k"),
                    }
                )
                fb_res = llm_client.StatelessLLMClient().chat("触发双次失败降级", config=cfg)
                self.assertTrue(fb_res.fallback)
                self.assertTrue(fb_res.retried)
                self.assertEqual(len(fb_res.segments), 1)
                self.assertEqual(
                    set(fb_res.segments[0].keys()),
                    {"ja", "zh", "emotion", "lang"},
                )
        finally:
            stub.close()

    def test_05_resolve_segment_choreography_and_retry_correction_prompt(self):
        # Plain neutral defaults to intensity="low", flavor="default"
        r_neu = llm_client.resolve_segment_choreography(
            {"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}
        )
        self.assertEqual(
            r_neu,
            {
                "ja": "はい。",
                "zh": "好。",
                "emotion": "neutral",
                "lang": "ja",
                "intensity": "low",
                "flavor": "default",
            },
        )

        # All other 7 emotions default to intensity="mid", flavor="default"
        for emo in EXPECTED_8_EMOTIONS:
            if emo == "neutral":
                continue
            r_emo = llm_client.resolve_segment_choreography(
                {"ja": "台詞です。", "zh": "台词。", "emotion": emo, "lang": "ja"}
            )
            self.assertEqual(r_emo["emotion"], emo)
            self.assertEqual(r_emo["intensity"], "mid", f"Expected mid default for {emo}")
            self.assertEqual(r_emo["flavor"], "default")

        # Neutral with active non-default flavor defaults to intensity="mid"
        for active_flv in ("gentle", "serious", "doubt", "puzzle", "wry"):
            r_act = llm_client.resolve_segment_choreography(
                {"ja": "うーん。", "zh": "嗯。", "emotion": "neutral", "flavor": active_flv}
            )
            self.assertEqual(r_act["flavor"], active_flv)
            self.assertEqual(r_act["intensity"], "mid")

        # Explicit intensity overrides default even on neutral+active flavor
        r_explicit = llm_client.resolve_segment_choreography(
            {"ja": "", "zh": "你好。", "emotion": "NEUTRAL", "lang": " ZH ", "intensity": " LOW ", "flavor": " GENTLE "}
        )
        self.assertEqual(
            r_explicit,
            {
                "ja": "",
                "zh": "你好。",
                "emotion": "neutral",
                "lang": "zh",
                "intensity": "low",
                "flavor": "gentle",
            },
        )

        # Invalid/unknown emotion & non-string values normalize safely
        r_bad = llm_client.resolve_segment_choreography(
            {"ja": "テスト", "zh": "测试", "emotion": "nonexistent", "lang": 123, "intensity": {}, "flavor": 456}
        )
        self.assertEqual(r_bad["emotion"], "neutral")
        self.assertEqual(r_bad["lang"], "ja")
        self.assertEqual(r_bad["intensity"], "low")
        self.assertEqual(r_bad["flavor"], "default")

        # Helper functions normalize_flavor / normalize_intensity
        self.assertEqual(llm_client.normalize_flavor(" BLUFF "), "bluff")
        self.assertEqual(llm_client.normalize_flavor("not_real"), "default")
        self.assertEqual(llm_client.normalize_intensity(" HIGH ", "neutral", "default"), "high")
        self.assertEqual(llm_client.normalize_intensity(None, "neutral", "default"), "low")
        self.assertEqual(llm_client.normalize_intensity(None, "neutral", "wry"), "mid")
        self.assertEqual(llm_client.normalize_intensity("bad", "happy", "default"), "mid")

        # Retry correction prompt mentions lang, intensity, flavor & segment limit
        p6 = llm_client.build_retry_correction_prompt(6)
        p4 = llm_client.build_retry_correction_prompt(4)
        for token in ("lang", "intensity", "flavor", "1~6"):
            self.assertIn(token, p6)
        self.assertIn("1~4", p4)

    def test_06_memory_store_and_sqlite_4key_6key_coexistence_across_restart(self):
        seg4 = [{"ja": "一段目です。", "zh": "第一段。", "emotion": "proud", "lang": "ja"}]
        seg6 = [
            {
                "ja": "ふふん、当然です！",
                "zh": "哼哼，那当然！",
                "emotion": "proud",
                "lang": "ja",
                "intensity": " MID ",
                "flavor": " BLUFF ",
            },
            {
                "ja": "",
                "zh": "第二段用中文轻声说。",
                "emotion": "happy",
                "lang": "zh",
                "intensity": "low",
                "flavor": "gentle",
            },
        ]

        # 1) In-memory MemoryStore preserves 4-key & 6-key cleanly
        mem = memory_store.MemoryStore(max_turns=10)
        mem.append_turn("内存四键", seg4)
        mem.append_turn("内存六键", seg6)
        hist_mem = mem.get_history()
        self.assertEqual(set(hist_mem[0]["segments"][0].keys()), {"ja", "zh", "emotion", "lang"})
        self.assertEqual(
            set(hist_mem[1]["segments"][0].keys()),
            {"ja", "zh", "emotion", "lang", "intensity", "flavor"},
        )
        self.assertEqual(hist_mem[1]["segments"][0]["intensity"], "mid")
        self.assertEqual(hist_mem[1]["segments"][0]["flavor"], "bluff")
        ctx_msgs = mem.get_context_messages()
        parsed_turn2 = json.loads(ctx_msgs[3]["content"])["segments"]
        self.assertEqual(parsed_turn2[0]["flavor"], "bluff")
        self.assertEqual(parsed_turn2[1]["lang"], "zh")
        mem.close()

        # 2) Isolated SQLiteMemoryStore: pre-existing raw 4-key DB row + new 6-key row survive restart
        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "coexist.sqlite3")
            init_store = memory_store.SQLiteMemoryStore(db_path=db_path, max_turns=10)
            init_store.close()

            legacy_row = [{"ja": "昔の記録です。", "zh": "旧的四键记录。", "emotion": "happy", "lang": "ja"}]
            with contextlib.closing(sqlite3.connect(db_path)) as conn:
                conn.execute(
                    "INSERT INTO dialogue_turns (turn_index, user_text, assistant_raw, segments_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        1,
                        "历史旧四键轮次",
                        json.dumps({"segments": legacy_row}, ensure_ascii=False),
                        json.dumps(legacy_row, ensure_ascii=False),
                        time.time() - 30.0,
                    ),
                )
                conn.commit()

            reopen1 = memory_store.SQLiteMemoryStore(db_path=db_path, max_turns=10)
            reopen1.append_turn("新六键轮次", seg6)
            reopen1.append_turn("混合四六键轮次", [seg4[0], seg6[0]])
            reopen1.close()

            reopen2 = memory_store.SQLiteMemoryStore(db_path=db_path, max_turns=10)
            hist_sql = reopen2.get_history()
            reopen2.close()

            self.assertEqual(len(hist_sql), 3)
            self.assertEqual(set(hist_sql[0]["segments"][0].keys()), {"ja", "zh", "emotion", "lang"})
            self.assertEqual(hist_sql[0]["segments"][0]["emotion"], "happy")
            self.assertEqual(
                set(hist_sql[1]["segments"][0].keys()),
                {"ja", "zh", "emotion", "lang", "intensity", "flavor"},
            )
            self.assertEqual(hist_sql[1]["segments"][0]["flavor"], "bluff")
            self.assertEqual(hist_sql[1]["segments"][0]["intensity"], "mid")
            self.assertEqual(hist_sql[1]["segments"][1]["flavor"], "gentle")
            self.assertEqual(set(hist_sql[2]["segments"][0].keys()), {"ja", "zh", "emotion", "lang"})
            self.assertEqual(hist_sql[2]["segments"][1]["flavor"], "bluff")

        # 3) DialogueController.hydrateHistory keeps 4-key & 6-key fields intact under bare jsc -m
        mjs_hydrate = r"""
import { DialogueController } from __CTRL_PATH__;

const ctrl = new DialogueController();
const hydrated = ctrl.hydrateHistory([
  { turn_index: 1, user: '旧四键', segments: [{ ja: 'はい。', zh: '好。', emotion: 'neutral', lang: 'ja' }] },
  {
    turn_index: 2,
    user: '新六键',
    segments: [{ ja: 'ふふん！', zh: '哼哼！', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' }],
  },
]);
if (
  hydrated.length !== 2 ||
  hydrated[0].segments[0].emotion !== 'neutral' ||
  hydrated[1].segments[0].intensity !== 'mid' ||
  hydrated[1].segments[0].flavor !== 'bluff'
) {
  throw new Error('hydrateHistory dropped 4/6-key fields: ' + JSON.stringify(hydrated));
}
print('HYDRATE_COMPAT_OK');
"""
        res = _run_jsc_module(mjs_hydrate, {"__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js")})
        self.assertIn("HYDRATE_COMPAT_OK", res.stdout)


class TestTask3PersonaMockAndRagCooldown(unittest.TestCase):
    """AC03 / R04: persona.txt anchors & examples, prefix cache, mock triggers & RAG cooldown."""

    def test_07_persona_anchors_embedded_examples_cp932_and_red_eye_discipline(self):
        persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
        for anchor in (
            "爆炎",
            "16~17",
            "芸芸",
            "ウォルバク",
            "首領",
            "副首領",
            "银发盗贼团",
            "巴尼尔",
            "angry",
            "lang",
            "intensity",
            "flavor",
        ):
            self.assertIn(anchor, persona, f"Missing canon/protocol anchor in persona.txt: {anchor!r}")
        self.assertIsNotNone(
            re.search(r"eyeGlow\s*:\s*true", persona),
            "persona.txt must retain eyeGlow:true compatibility anchor",
        )

        examples: list[list[dict[str, str]]] = []
        for lno, raw_ln in enumerate(persona.splitlines(), 1):
            sln = raw_ln.strip()
            if sln.startswith("{") and '"segments"' in sln:
                segs, err = llm_client.parse_and_validate_segments(sln, max_segments=6)
                self.assertEqual(err, "", f"Invalid JSON example at persona.txt L{lno}: {err}")
                self.assertTrue(segs, f"Empty segments at persona.txt L{lno}")
                assert segs is not None
                for seg in segs:
                    if seg["lang"] == "ja":
                        ja = seg["ja"]
                        self.assertTrue(
                            30 <= len(ja) <= 95,
                            f"persona.txt L{lno} ja length {len(ja)} outside 30..95: {ja}",
                        )
                        self.assertIsNone(
                            BAD_JA_CHAR_RE.search(ja),
                            f"persona.txt L{lno} disallowed char in ja: {ja}",
                        )
                        for bw in BAD_JA_WORDS:
                            self.assertNotIn(bw, ja, f"persona.txt L{lno} banned word {bw!r} in ja: {ja}")
                        self.assertIsNone(
                            ARCHAIC_GAII_RE.search(ja),
                            f"persona.txt L{lno} archaic ~がいいです in ja: {ja}",
                        )
                        self.assertIsNone(
                            BARE_BOKU_RE.search(ja),
                            f"persona.txt L{lno} bare 僕 in ja: {ja}",
                        )
                        ja.encode("cp932")
                    else:
                        self.assertEqual(seg["lang"], "zh")
                        self.assertEqual(seg["ja"], "")
                        self.assertTrue(1 <= len(seg["zh"]) <= 85)
                red_in_ex = sum(
                    1
                    for s in segs
                    if s["emotion"] == "excited"
                    or (s["emotion"] == "angry" and s.get("flavor") == "fierce")
                )
                self.assertLessEqual(red_in_ex, 2, f"persona.txt L{lno} exceeded <=2 red-eye discipline")
                examples.append(segs)

        self.assertGreaterEqual(len(examples), 3)
        self.assertEqual(
            {s["emotion"] for ex in examples for s in ex},
            set(llm_client.VALID_EMOTIONS),
        )
        self.assertTrue(any(len(ex) == 1 for ex in examples), "Need 1-segment concise example")
        self.assertTrue(
            any(len(ex) >= 3 and len({s["emotion"] for s in ex}) == 1 for ex in examples),
            "Need >=3-segment single-emotion example",
        )
        self.assertTrue(
            any(len(ex) == 5 and len({s["emotion"] for s in ex}) >= 4 for ex in examples),
            "Need 5-segment >=4-emotion dramatic arc example",
        )
        self.assertTrue(
            any(s["lang"] == "zh" for ex in examples for s in ex),
            "Need lang='zh' Chinese voice example",
        )
        intensities = {s.get("intensity") for ex in examples for s in ex if s.get("intensity")}
        flavors = {s.get("flavor") for ex in examples for s in ex if s.get("flavor")}
        self.assertTrue({"low", "mid", "high"} <= intensities, f"Missing intensity tier in examples: {intensities}")
        self.assertGreaterEqual(len(flavors - {"default"}), 4, f"Need >=4 non-default flavors in examples: {flavors}")

    def test_08_trailing_system_messages0_byte_invariance_and_hot_reload(self):
        reply_json = json.dumps(
            {
                "segments": [
                    {
                        "ja": "承知いたしました、準備万端ですよ。",
                        "zh": "明白了，已经准备万全啦。",
                        "emotion": "happy",
                        "lang": "ja",
                        "intensity": "low",
                        "flavor": "gentle",
                    }
                ]
            },
            ensure_ascii=False,
        )
        stub = _LoopbackOpenAIStub(lambda _idx, _payload: reply_json)
        try:
            with tempfile.TemporaryDirectory() as td:
                iso_env = os.path.join(td, "prefix.env")
                persona_tmp = os.path.join(td, "persona_tmp.txt")
                pathlib.Path(iso_env).write_text("", encoding="utf-8")
                shutil.copyfile(llm_client.DEFAULT_PERSONA_PATH, persona_tmp)

                cfg = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": iso_env,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                        "DEEPSEEK_API_KEY": _make_fake_sk("pfx"),
                        "LLM_RAG_INJECT_MODE": "trailing_system",
                    }
                )
                client = llm_client.StatelessLLMClient(persona_path=persona_tmp)
                client.chat("日常早安问候", config=cfg, dynamic_context="")
                client.chat("讲讲沃尔巴克与爆裂魔法", config=cfg, dynamic_context="[原著参考] ウォルバク")
                self.assertEqual(len(stub.captured), 2)
                self.assertEqual(
                    stub.captured[0]["messages"][0]["content"],
                    stub.captured[1]["messages"][0]["content"],
                )
                self.assertEqual(
                    [m["role"] for m in stub.captured[1]["messages"]],
                    ["system", "system", "user"],
                )

                # Hot-reload without restarting client
                with open(persona_tmp, "a", encoding="utf-8") as fp:
                    fp.write("\n# T3_HOT_RELOAD_MARKER\n")
                client.chat("验证人设热加载", config=cfg, dynamic_context="")
                self.assertIn("T3_HOT_RELOAD_MARKER", stub.captured[2]["messages"][0]["content"])
        finally:
            stub.close()

    def test_09_generate_mock_segments_priority_compat_and_flavor_triggers(self):
        # Priority 1: Mixed bilingual beats zh/ja
        mix_segs = llm_client.generate_mock_segments("来一段中日混语双语混测，顺便用中文聊")
        self.assertGreaterEqual(len(mix_segs), 2)
        self.assertEqual(mix_segs[0]["lang"], "ja")
        self.assertEqual(mix_segs[1]["lang"], "zh")
        self.assertEqual(mix_segs[1]["ja"], "")

        # Priority 2: Chinese voice beats Japanese branches
        zh_segs = llm_client.generate_mock_segments("惠惠，请用中文陪我聊聊爆裂魔法吧")
        self.assertTrue(zh_segs and all(s["lang"] == "zh" and s["ja"] == "" for s in zh_segs))

        # Priority 3: Legacy Japanese emotion sequences preserved
        exp_segs = llm_client.generate_mock_segments("请来一段爆裂魔法！")
        self.assertEqual(
            [s["emotion"] for s in exp_segs],
            ["surprised", "angry", "proud", "excited", "shy"],
        )
        calm_segs = llm_client.generate_mock_segments("今天好累，安静陪陪我")
        self.assertGreaterEqual(len(calm_segs), 3)
        self.assertEqual({s["emotion"] for s in calm_segs}, {"happy"})

        concise_segs = llm_client.generate_mock_segments("明白，收到")
        self.assertEqual([s["emotion"] for s in concise_segs], ["neutral"])

        tease_segs = llm_client.generate_mock_segments("笨蛋惠惠")
        self.assertEqual([s["emotion"] for s in tease_segs], ["angry", "shy"])
        self.assertTrue(all("べ、別に" not in s["ja"] for s in tease_segs))

        greet_segs = llm_client.generate_mock_segments("你好呀")
        self.assertEqual([s["emotion"] for s in greet_segs], ["happy", "proud"])

        # Task 3 flavor trigger prompts
        bluff_segs = llm_client.generate_mock_segments("嘴硬死撑一下")
        wry_segs = llm_client.generate_mock_segments("无奈苦笑")
        sulk_segs = llm_client.generate_mock_segments("气鼓鼓")
        fierce_segs = llm_client.generate_mock_segments("触碰底线威慑")
        doubt_segs = llm_client.generate_mock_segments("表示怀疑")

        self.assertTrue(
            any(llm_client.resolve_segment_choreography(s)["flavor"] == "bluff" for s in bluff_segs),
            f"Expected bluff flavor in mock: {bluff_segs}",
        )
        self.assertTrue(
            any(llm_client.resolve_segment_choreography(s)["flavor"] == "wry" for s in wry_segs),
            f"Expected wry flavor in mock: {wry_segs}",
        )
        self.assertTrue(
            any(llm_client.resolve_segment_choreography(s)["flavor"] == "sulk" for s in sulk_segs),
            f"Expected sulk flavor in mock: {sulk_segs}",
        )
        self.assertTrue(
            any(
                llm_client.resolve_segment_choreography(s)["emotion"] == "angry"
                and llm_client.resolve_segment_choreography(s)["flavor"] == "fierce"
                for s in fierce_segs
            ),
            f"Expected angry+fierce in mock: {fierce_segs}",
        )
        self.assertTrue(
            any(llm_client.resolve_segment_choreography(s)["flavor"] == "doubt" for s in doubt_segs),
            f"Expected doubt flavor in mock: {doubt_segs}",
        )

        all_samples = (
            mix_segs + zh_segs + exp_segs + calm_segs + concise_segs + tease_segs + greet_segs
            + bluff_segs + wry_segs + sulk_segs + fierce_segs + doubt_segs
        )
        resolved = [llm_client.resolve_segment_choreography(s) for s in all_samples]
        self.assertTrue({"low", "mid", "high"} <= {r["intensity"] for r in resolved})
        self.assertGreaterEqual(len({r["flavor"] for r in resolved} - {"default"}), 5)
        for seg in all_samples:
            if seg["lang"] == "ja":
                seg["ja"].encode("cp932")
                for bw in BAD_JA_WORDS:
                    self.assertNotIn(bw, seg["ja"])

    def test_10_rag_retriever_red_eye_cooldown_sync_budget_and_fewshot_downgrade(self):
        for anchor in ("红眼冷却", '严禁输出 "excited"', "proud", "fierce"):
            self.assertIn(anchor, rag_retriever.COOLDOWN_GUARD_TEXT)

        dual_guard_tokens = rag_retriever.estimate_tokens(
            rag_retriever.COOLDOWN_GUARD_TEXT + "\n" + rag_retriever.ANTI_OMNISCIENT_GUARD_TEXT
        )
        self.assertLessEqual(
            dual_guard_tokens,
            120,
            f"Dual Tier-1 guards overflow 120-token tight budget: {dual_guard_tokens}",
        )

        retriever = rag_retriever.MeguminRagRetriever()
        excited_turn = {
            "user": "放爆裂魔法",
            "segments": [
                {"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}
            ],
        }
        fierce_turn = {
            "user": "挑衅底线",
            "segments": [
                {
                    "ja": "許しませんよ！",
                    "zh": "绝不原谅！",
                    "emotion": "angry",
                    "lang": "ja",
                    "intensity": "high",
                    "flavor": "fierce",
                }
            ],
        }
        normal_angry_turn = {
            "user": "普通拌嘴",
            "segments": [
                {
                    "ja": "もう、怒りますよ！",
                    "zh": "真是的，我要生气了哦！",
                    "emotion": "angry",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "serious",
                }
            ],
        }
        calm_turn = {
            "user": "散步",
            "segments": [
                {"ja": "のんびり歩きましょう。", "zh": "慢慢散步吧。", "emotion": "neutral", "lang": "ja"}
            ],
        }

        # Excited or angry+fierce within recent 2 turns triggers cooldown_active=True
        r_exc = retriever.retrieve("再来一发爆裂魔法咏唱", recent_turns=[excited_turn], token_budget=750)
        r_fierce1 = retriever.retrieve("再来一发爆裂魔法咏唱", recent_turns=[fierce_turn], token_budget=750)
        r_fierce2 = retriever.retrieve(
            "再来一发爆裂魔法咏唱", recent_turns=[fierce_turn, calm_turn], token_budget=750
        )
        r_fierce_exp = retriever.retrieve(
            "再来一发爆裂魔法咏唱", recent_turns=[fierce_turn, calm_turn, calm_turn], token_budget=750
        )
        r_normal_angry = retriever.retrieve(
            "再来一发爆裂魔法咏唱", recent_turns=[normal_angry_turn], token_budget=750
        )

        self.assertTrue(r_exc.cooldown_active)
        self.assertTrue(r_fierce1.cooldown_active)
        self.assertTrue(r_fierce2.cooldown_active)
        self.assertFalse(r_fierce_exp.cooldown_active)
        self.assertFalse(r_normal_angry.cooldown_active)

        # Under tight token_budget=120 with BOTH cooldown + anti-omniscient triggers, neither Tier-1 guard is dropped
        r_tight = retriever.retrieve(
            "听说巴尼尔私下夸过爆裂魔法能消灭他？",
            recent_turns=[fierce_turn],
            token_budget=120,
        )
        blk_tight = r_tight.format_context_block()
        self.assertTrue(r_tight.cooldown_active)
        self.assertLessEqual(r_tight.estimated_tokens, 120)
        self.assertLessEqual(rag_retriever.estimate_tokens(blk_tight), 120)
        self.assertIn("红眼冷却", blk_tight)
        self.assertIn("消灭吾辈", blk_tight)

        # Cooldown Few-Shot serialization downgrades excited+chant -> proud+smug AND angry+fierce -> angry+serious
        synthetic_sample = {
            "id": "FS-T3-COOLDOWN",
            "title": "红眼冷却降级测试样本",
            "user_example": "来一发爆裂吧",
            "assistant_json": json.dumps(
                {
                    "segments": [
                        {
                            "ja": "我が究極の爆裂魔法を見るがいい！",
                            "zh": "见证吾之究极爆裂魔法吧！",
                            "emotion": "excited",
                            "lang": "ja",
                            "intensity": "high",
                            "flavor": "chant",
                        },
                        {
                            "ja": "これ以上は絶対に許しませんよ！",
                            "zh": "再进一步我绝不原谅你！",
                            "emotion": "angry",
                            "lang": "ja",
                            "intensity": "high",
                            "flavor": "fierce",
                        },
                    ]
                },
                ensure_ascii=False,
            ),
        }
        variants_cool = rag_retriever._compact_fewshot_variants(
            synthetic_sample, zh_voice_mode=False, cooldown_active=True
        )
        self.assertTrue(variants_cool)
        m_json = re.search(r"Assistant:\s*(\{.*\})", variants_cool[0])
        self.assertIsNotNone(m_json, f"Missing Assistant JSON in variant: {variants_cool[0]}")
        assert m_json is not None
        cool_segs = json.loads(m_json.group(1))["segments"]
        self.assertEqual(cool_segs[0]["emotion"], "proud")
        self.assertEqual(cool_segs[0]["flavor"], "smug")
        self.assertEqual(cool_segs[1]["emotion"], "angry")
        self.assertEqual(cool_segs[1]["flavor"], "serious")

        variants_hot = rag_retriever._compact_fewshot_variants(
            synthetic_sample, zh_voice_mode=False, cooldown_active=False
        )
        m_hot = re.search(r"Assistant:\s*(\{.*\})", variants_hot[0])
        assert m_hot is not None
        hot_segs = json.loads(m_hot.group(1))["segments"]
        self.assertEqual(hot_segs[0]["emotion"], "excited")
        self.assertEqual(hot_segs[0]["flavor"], "chant")
        self.assertEqual(hot_segs[1]["emotion"], "angry")
        self.assertEqual(hot_segs[1]["flavor"], "fierce")

        # Direct public sanitizer API check (cooldown_active=True vs False)
        san_cool = json.loads(
            rag_retriever.MeguminRagRetriever.sanitize_fewshot_json_for_cooldown(
                synthetic_sample["assistant_json"], cooldown_active=True
            )
        )["segments"]
        self.assertEqual(san_cool[0]["emotion"], "proud")
        self.assertEqual(san_cool[0]["flavor"], "smug")
        self.assertEqual(san_cool[1]["emotion"], "angry")
        self.assertEqual(san_cool[1]["flavor"], "serious")

        san_hot = json.loads(
            rag_retriever.MeguminRagRetriever.sanitize_fewshot_json_for_cooldown(
                synthetic_sample["assistant_json"], cooldown_active=False
            )
        )["segments"]
        self.assertEqual(san_hot[0]["emotion"], "excited")
        self.assertEqual(san_hot[0]["flavor"], "chant")
        self.assertEqual(san_hot[1]["flavor"], "fierce")


class TestTask3AssetPoolsAndPublicConfig(unittest.TestCase):
    """AC04 / R05: 19 motions x 9 expressions decoupling pool & 8-key public config."""

    def test_11_emotion_map_legacy_fields_public_config_and_19x9_reachability(self):
        meta = server.build_model_metadata()
        model_motions = {m["name"] for m in meta["motions"]}
        model_exprs = {e["name"] for e in meta["expressions"]}
        self.assertEqual(len(model_motions), 19)
        self.assertEqual(len(model_exprs), 9)
        self.assertTrue(NEWLY_UNLOCKED_11_MOTIONS <= model_motions)

        emap_path = pathlib.Path(STUDIO_DIR) / "config" / "emotion_map.json"
        emap = _load_emotion_map()

        # Legacy 8 emotions top-level 5 keys preserved verbatim
        for emo in EXPECTED_8_EMOTIONS:
            self.assertIn(emo, emap)
            entry = emap[emo]
            self.assertIsInstance(entry, dict)
            for key in ("label", "motion", "expression", "eyeGlow", "exprOnly"):
                self.assertIn(key, entry, f"Legacy field {key!r} missing in emotion_map[{emo!r}]")
            self.assertIn(entry["motion"], model_motions)
            if entry["expression"] is not None:
                self.assertIn(entry["expression"], model_exprs)
            if entry["exprOnly"] is not None:
                self.assertIn(entry["exprOnly"], model_exprs)

        # Public config keeps exact 8 emotions + exposes full director_config
        with tempfile.TemporaryDirectory() as td:
            iso_env = os.path.join(td, "pub_cfg.env")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
                pub = llm_client.StatelessLLMClient(emotion_map_path=str(emap_path)).get_public_config()
        self.assertEqual(len(pub["emotions"]), 8)
        self.assertEqual(set(pub["emotions"].keys()), set(EXPECTED_8_EMOTIONS))
        self.assertIsInstance(pub.get("director_config"), dict)
        self.assertIn("directorPools", pub["director_config"])
        self.assertIn("flavorRecipes", pub["director_config"])

        # Contrast recipes & allowedEmotions whitelists
        recipes = emap["flavorRecipes"]
        for req_recipe in ("bluff", "wry", "sulk", "doubt", "fierce", "chant"):
            self.assertIn(req_recipe, recipes, f"Missing contrast flavor recipe: {req_recipe!r}")
        self.assertEqual(set(recipes["fierce"].get("allowedEmotions", ())), {"angry"})
        self.assertEqual(set(recipes["chant"].get("allowedEmotions", ())), {"excited", "proud"})
        self.assertEqual(set(recipes["sulk"].get("allowedEmotions", ())), {"angry", "sad", "shy"})

        # Positive-weight reachable assets across directorPools + flavorRecipes exact 19 x 9
        pos_motions: set[str] = set()
        pos_exprs: set[str] = set()
        red_overlay = (emap.get("redEyeRule") or {}).get("overlay")
        if red_overlay:
            self.assertIn(red_overlay, model_exprs)
            pos_exprs.add(red_overlay)

        def _walk_pool(node, ctx="root"):
            if isinstance(node, dict):
                if isinstance(node.get("motions"), list):
                    for item in node["motions"]:
                        name = item.get("name")
                        self.assertIn(name, model_motions, f"Dangling motion {name!r} at {ctx}.motions")
                        if float(item.get("weight", 0)) > 0:
                            pos_motions.add(name)
                if isinstance(node.get("motionsByEmotion"), dict):
                    for ek, lst in node["motionsByEmotion"].items():
                        for item in lst:
                            name = item.get("name")
                            self.assertIn(
                                name, model_motions, f"Dangling motion {name!r} at {ctx}.motionsByEmotion.{ek}"
                            )
                            if float(item.get("weight", 0)) > 0:
                                pos_motions.add(name)
                if isinstance(node.get("expressions"), list):
                    for item in node["expressions"]:
                        name = item.get("name")
                        if name is not None:
                            self.assertIn(
                                name, model_exprs, f"Dangling expression {name!r} at {ctx}.expressions"
                            )
                            if float(item.get("weight", 0)) > 0:
                                pos_exprs.add(name)
                if isinstance(node.get("expressionsByEmotion"), dict):
                    for ek, lst in node["expressionsByEmotion"].items():
                        for item in lst:
                            name = item.get("name")
                            if name is not None:
                                self.assertIn(
                                    name,
                                    model_exprs,
                                    f"Dangling expression {name!r} at {ctx}.expressionsByEmotion.{ek}",
                                )
                                if float(item.get("weight", 0)) > 0:
                                    pos_exprs.add(name)
                if node.get("exprOnlyFallbackExpression") is not None:
                    fb_e = node["exprOnlyFallbackExpression"]
                    self.assertIn(fb_e, model_exprs)
                    pos_exprs.add(fb_e)
                for k, v in node.items():
                    _walk_pool(v, f"{ctx}.{k}")
            elif isinstance(node, list):
                for idx, elem in enumerate(node):
                    _walk_pool(elem, f"{ctx}[{idx}]")

        _walk_pool(emap["directorPools"], "directorPools")
        _walk_pool(emap["flavorRecipes"], "flavorRecipes")
        self.assertEqual(pos_motions, model_motions, f"Motion coverage diff: {pos_motions ^ model_motions}")
        self.assertEqual(pos_exprs, model_exprs, f"Expression coverage diff: {pos_exprs ^ model_exprs}")

    def test_12_director_sampling_reaches_all_19_motions_and_9_expressions(self):
        meta = server.build_model_metadata()
        model_motions = {m["name"] for m in meta["motions"]}
        model_exprs = {e["name"] for e in meta["expressions"]}
        emap = _load_emotion_map()

        mjs_reach = r"""
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(20261211);

const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const intensities = ['low', 'mid', 'high'];
const flavors = [
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted',
];

const observedMotions = new Set();
const observedExprs = new Set();
for (let round = 0; round < 18; round += 1) {
  for (const emotion of emotions) {
    for (const intensity of intensities) {
      for (const flavor of flavors) {
        const [plan] = director.planTurn([{ emotion, intensity, flavor }]);
        if (plan.motion) observedMotions.add(plan.motion);
        if (plan.expression) observedExprs.add(plan.expression);
        if (plan.eyeGlow || plan.eyeGlowWeight > 0) observedExprs.add('20_Expression_Eye_01');
      }
    }
  }
}

// Verify allowedEmotions whitelist enforcement at runtime
director.setSeed(123);
for (let i = 0; i < 20; i += 1) {
  const [happyChant] = director.planTurn([{ emotion: 'happy', intensity: 'high', flavor: 'chant' }]);
  if (happyChant.motion === '00_Skill_01' || happyChant.motion === '00_Skill_02' || happyChant.eyeGlowWeight > 0) {
    throw new Error('chant recipe leaked into disallowed emotion happy: ' + JSON.stringify(happyChant));
  }
  const [happyFierce] = director.planTurn([{ emotion: 'happy', intensity: 'high', flavor: 'fierce' }]);
  if (happyFierce.eyeGlowWeight > 0) {
    throw new Error('fierce recipe leaked red-eye into disallowed emotion happy: ' + JSON.stringify(happyFierce));
  }
  const [proudSulk] = director.planTurn([{ emotion: 'proud', intensity: 'mid', flavor: 'sulk' }]);
  if (proudSulk.motion === '00_Anger_02' || proudSulk.motion === '00_Cry_01') {
    throw new Error('sulk recipe leaked discrete motion into disallowed emotion proud: ' + JSON.stringify(proudSulk));
  }
}

// Verify signature contrast recipes emit expected combos
director.setSeed(7);
const [bluffPlan] = director.planTurn([{ emotion: 'proud', intensity: 'mid', flavor: 'bluff' }]);
if (
  !['00_Pride_01', '00_Appeal_01', '00_Upset_01'].includes(bluffPlan.motion) ||
  !['20_Expression_Upset_01', '20_Expression_Shame_01'].includes(bluffPlan.expression)
) {
  throw new Error('Unexpected bluff combo: ' + JSON.stringify(bluffPlan));
}
const [wryPlan] = director.planTurn([{ emotion: 'sad', intensity: 'low', flavor: 'wry' }]);
if (wryPlan.expression !== '20_Expression_Puzzle_02') {
  throw new Error('Expected wry combo to use 20_Expression_Puzzle_02: ' + JSON.stringify(wryPlan));
}
const [doubtPlan] = director.planTurn([{ emotion: 'neutral', intensity: 'mid', flavor: 'doubt' }]);
if (
  !['00_Doubt_01', '00_Serious_01'].includes(doubtPlan.motion) ||
  !['20_Expression_Puzzle_01', '20_Expression_Serious_01'].includes(doubtPlan.expression)
) {
  throw new Error('Unexpected doubt combo: ' + JSON.stringify(doubtPlan));
}

print(JSON.stringify({
  motions: Array.from(observedMotions).sort(),
  expressions: Array.from(observedExprs).sort(),
}));
"""
        res = _run_jsc_module(
            mjs_reach,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        sampled = json.loads(res.stdout.strip().splitlines()[-1])
        self.assertEqual(set(sampled["motions"]), model_motions)
        self.assertEqual(set(sampled["expressions"]), model_exprs)


class TestTask3DirectorSeedAntiRepeatAndBodyHold(unittest.TestCase):
    """AC05-AC06 / R06-R07: deterministic seed, exprWeight tiers, N=3 anti-repeat & Body-Hold."""

    def test_13_director_seed_reproducibility_expr_weight_tiers_and_default_config(self):
        emap = _load_emotion_map()
        mjs_seed = r"""
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const batch = [
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'angry', intensity: 'high', flavor: 'fierce' },
  { emotion: 'sad', intensity: 'low', flavor: 'wry' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
];

// 1) setSeed(42) 100% deterministic reproduction + string seed + setSeed(null) switch
const d1 = new ChoreographyDirector({ emotionMap });
const seedInfo = d1.setSeed(42);
if (seedInfo.seedMode !== 'seeded' || seedInfo.seed !== 42) {
  throw new Error('Unexpected setSeed(42) return: ' + JSON.stringify(seedInfo));
}
const runA = batch.map((s) => d1.planTurn([s])[0]);

d1.setSeed(42);
const runB = batch.map((s) => d1.planTurn([s])[0]);

const d2 = new ChoreographyDirector({ emotionMap });
d2.setSeed(42);
const runC = batch.map((s) => d2.planTurn([s])[0]);

if (JSON.stringify(runA) !== JSON.stringify(runB) || JSON.stringify(runA) !== JSON.stringify(runC)) {
  throw new Error('Seed 42 non-deterministic: ' + JSON.stringify({ runA, runB, runC }));
}

d1.setSeed('megumin-seed-alpha');
const strA = d1.planTurn(batch);
d2.setSeed('megumin-seed-alpha');
const strB = d2.planTurn(batch);
if (JSON.stringify(strA) !== JSON.stringify(strB)) {
  throw new Error('String seed non-deterministic');
}

const randInfo = d1.setSeed(null);
if (randInfo.seedMode !== 'random' || randInfo.seed !== null) {
  throw new Error('setSeed(null) failed to restore random mode: ' + JSON.stringify(randInfo));
}
const randPlan = d1.planTurn(batch);
if (randPlan.length !== batch.length || !randPlan.every((p) => typeof p.motion === 'string' && p.motion)) {
  throw new Error('Random mode planTurn failed');
}

// 2) low / mid / high exprWeight hard tier bounds & low Wait_01 preference
const validMicroIds = new Set([
  null, 'M-1_proud_chin', 'M-2_scholar_tilt', 'M-3_side_glance', 'M-4_crimson_twinkle',
]);
const dirB = new ChoreographyDirector({ emotionMap });
dirB.setSeed(2026);
for (const emo of ['happy', 'proud', 'neutral']) {
  let waitHits = 0;
  const trials = 40;
  for (let i = 0; i < trials; i += 1) {
    const [pL] = dirB.planTurn([{ emotion: emo, intensity: 'low', flavor: 'default' }]);
    if (pL.motion === '00_Wait_01') waitHits += 1;
    if (pL.expression !== null && !(pL.exprWeight >= 0.60 && pL.exprWeight <= 0.85)) {
      throw new Error(`Low exprWeight out of [0.60, 0.85] for ${emo}: ${pL.exprWeight}`);
    }
    if (pL.expression === null && pL.exprWeight !== 0) {
      throw new Error(`Expected exprWeight=0 when expression===null, got ${pL.exprWeight}`);
    }
    if (!validMicroIds.has(pL.microAction ?? null)) {
      throw new Error(`Unexpected microAction: ${pL.microAction}`);
    }

    const [pM] = dirB.planTurn([{ emotion: emo, intensity: 'mid', flavor: 'default' }]);
    if (pM.expression !== null && !(pM.exprWeight >= 0.85 && pM.exprWeight <= 1.00)) {
      throw new Error(`Mid exprWeight out of [0.85, 1.00] for ${emo}: ${pM.exprWeight}`);
    }

    const [pH] = dirB.planTurn([{ emotion: emo, intensity: 'high', flavor: 'default' }]);
    if (pH.expression !== null && Math.abs(pH.exprWeight - 1.0) > 1e-6) {
      throw new Error(`High exprWeight !== 1.0 for ${emo}: ${pH.exprWeight}`);
    }
  }
  if (waitHits < Math.floor(trials * 0.55)) {
    throw new Error(`Low intensity ${emo} did not prefer 00_Wait_01: ${waitHits}/${trials}`);
  }
}

const allEmos = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const allFlvs = [
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted',
];
for (const emo of allEmos) {
  for (const flv of allFlvs) {
    const [pL] = dirB.planTurn([{ emotion: emo, intensity: 'low', flavor: flv }]);
    if (pL.expression !== null && !(pL.exprWeight >= 0.60 && pL.exprWeight <= 0.85)) {
      throw new Error(`Low tier breach on ${emo}+${flv}: ${pL.exprWeight}`);
    }
    const [pM] = dirB.planTurn([{ emotion: emo, intensity: 'mid', flavor: flv }]);
    if (pM.expression !== null && !(pM.exprWeight >= 0.85 && pM.exprWeight <= 1.00)) {
      throw new Error(`Mid tier breach on ${emo}+${flv}: ${pM.exprWeight}`);
    }
    const [pH] = dirB.planTurn([{ emotion: emo, intensity: 'high', flavor: flv }]);
    if (pH.expression !== null && Math.abs(pH.exprWeight - 1.0) > 1e-6) {
      throw new Error(`High tier breach on ${emo}+${flv}: ${pH.exprWeight}`);
    }
  }
}

// 3) DEFAULT_DIRECTOR_CONFIG fallback when emotionMap omitted or stripped of directorPools
const fallbackDir = new ChoreographyDirector();
fallbackDir.setSeed(19);
const fbPlans = fallbackDir.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
]);
if (
  fbPlans.length !== 3 ||
  !fbPlans.every((p) => typeof p.motion === 'string' && p.motion.startsWith('00_')) ||
  fbPlans[0].bodyHeld !== false ||
  fbPlans[1].bodyHeld !== true ||
  fbPlans[1].motion !== fbPlans[0].motion ||
  fbPlans[2].bodyHeld !== false ||
  fbPlans[2].eyeGlowWeight !== 1.0
) {
  throw new Error('Default config fallback director malfunctioned: ' + JSON.stringify(fbPlans));
}

const strippedDir = new ChoreographyDirector({ emotionMap: { neutral: { motion: '00_Wait_01' } } });
const [strippedPlan] = strippedDir.planTurn([{ emotion: 'happy', intensity: 'mid', flavor: 'default' }]);
if (!strippedPlan.motion || !strippedPlan.motion.startsWith('00_')) {
  throw new Error('Stripped emotionMap fallback failed: ' + JSON.stringify(strippedPlan));
}

print('SEED_TIERS_AND_DEFAULT_FALLBACK_OK');
"""
        res = _run_jsc_module(
            mjs_seed,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("SEED_TIERS_AND_DEFAULT_FALLBACK_OK", res.stdout)

    def test_14_director_sliding_window_n3_anti_repeat(self):
        emap = _load_emotion_map()
        mjs_n3 = r"""
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const dir = new ChoreographyDirector({ emotionMap });
dir.setSeed(99);

// 3-candidate pools: no repeats within sliding window of 3
for (const spec of [
  { emotion: 'excited', intensity: 'high', flavor: 'default', poolSize: 2 },
  { emotion: 'angry', intensity: 'mid', flavor: 'default', poolSize: 3 },
  { emotion: 'proud', intensity: 'mid', flavor: 'default', poolSize: 2 },
  { emotion: 'happy', intensity: 'mid', flavor: 'default', poolSize: 2 },
]) {
  dir.resetTurnState({ keepCooldown: false });
  const drawn = [];
  for (let step = 0; step < 12; step += 1) {
    const [plan] = dir.planTurn([spec]);
    drawn.push(plan.motion);
    if (step >= 1 && drawn[step] !== '00_Wait_01' && drawn[step] === drawn[step - 1]) {
      throw new Error(`Adjacent repeat in ${spec.emotion}/${spec.intensity}: ${JSON.stringify(drawn)}`);
    }
    if (
      spec.poolSize >= 3 &&
      step >= 2 &&
      (drawn[step] === drawn[step - 1] || drawn[step] === drawn[step - 2])
    ) {
      throw new Error(`3-candidate pool repeated inside window: ${JSON.stringify(drawn)}`);
    }
  }
}

// 4-candidate synthetic pool: full N=3 recent exclusion (drawn[i] != drawn[i-1], drawn[i-2], drawn[i-3])
const synthetic4 = {
  ...emotionMap,
  directorPools: {
    ...emotionMap.directorPools,
    proud: {
      ...emotionMap.directorPools.proud,
      mid: {
        motions: [
          { name: '00_Pride_01', weight: 0.25 },
          { name: '00_Appeal_01', weight: 0.25 },
          { name: '00_Happy_02', weight: 0.25 },
          { name: '00_Serious_01', weight: 0.25 },
        ],
        expressions: [{ name: '20_Expression_Smile_01', weight: 1.0 }],
        exprWeightRange: [0.85, 0.98],
      },
    },
  },
};
const dir4 = new ChoreographyDirector({ emotionMap: synthetic4, antiRepeatWindow: 3 });
dir4.setSeed(314);
const drawn4 = [];
for (let step = 0; step < 16; step += 1) {
  const [p] = dir4.planTurn([{ emotion: 'proud', intensity: 'mid', flavor: 'default' }]);
  drawn4.push(p.motion);
  for (let back = 1; back <= Math.min(3, step); back += 1) {
    if (drawn4[step] === drawn4[step - back]) {
      throw new Error(`N=3 anti-repeat violated on 4-candidate pool at step ${step}: ${JSON.stringify(drawn4)}`);
    }
  }
}

// Single-candidate pool safe fallback (both 00_Wait_01 and single non-Wait motion)
for (let step = 0; step < 12; step += 1) {
  const [pSingleWait] = dir.planTurn([{ emotion: 'neutral', intensity: 'low', flavor: 'default' }]);
  if (pSingleWait.motion !== '00_Wait_01') {
    throw new Error('Single-candidate neutral/low did not return 00_Wait_01: ' + pSingleWait.motion);
  }
}

const synthetic1 = {
  ...emotionMap,
  directorPools: {
    ...emotionMap.directorPools,
    angry: {
      ...emotionMap.directorPools.angry,
      mid: {
        motions: [{ name: '00_Doubt_01', weight: 1.0 }],
        expressions: [{ name: '20_Expression_Serious_01', weight: 1.0 }],
        exprWeightRange: [0.85, 0.95],
      },
    },
  },
};
const dir1 = new ChoreographyDirector({ emotionMap: synthetic1 });
dir1.setSeed(7);
for (let step = 0; step < 6; step += 1) {
  const [pSingle] = dir1.planTurn([{ emotion: 'angry', intensity: 'mid', flavor: 'default' }]);
  if (pSingle.motion !== '00_Doubt_01') {
    throw new Error('Single non-Wait candidate fallback failed: ' + JSON.stringify(pSingle));
  }
}

print('ANTI_REPEAT_N3_OK');
"""
        res = _run_jsc_module(
            mjs_n3,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("ANTI_REPEAT_N3_OK", res.stdout)

    def test_15_director_multistage_body_hold_climax_discrete_release_and_settle(self):
        emap = _load_emotion_map()
        mjs_hold = r"""
import { ChoreographyDirector, shouldHoldBodyAcrossSegments } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(108);

// (A) 3-segment gentle companionship turn: seg 0 establishes pose, seg 1 & 2 hold body
const gentle = director.planTurn([
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'happy', intensity: 'low', flavor: 'default' },
  { emotion: 'happy', intensity: 'mid', flavor: 'gentle' },
]);
if (
  gentle.length !== 3 ||
  gentle[0].bodyHeld !== false ||
  gentle[1].bodyHeld !== true ||
  gentle[2].bodyHeld !== true ||
  gentle[1].motion !== gentle[0].motion ||
  gentle[2].motion !== gentle[0].motion
) {
  throw new Error('Gentle 3-seg Body-Hold failed: ' + JSON.stringify(gentle));
}

// (B) 5-segment dramatic arc: angry/mid -> angry/low holds body; excited/high+chant switches; shy/low+bluff releases climax
const arc = director.planTurn([
  { emotion: 'surprised', intensity: 'mid', flavor: 'default' },
  { emotion: 'angry', intensity: 'mid', flavor: 'default' },
  { emotion: 'angry', intensity: 'low', flavor: 'default' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'shy', intensity: 'low', flavor: 'bluff' },
]);
if (
  arc[0].bodyHeld !== false ||
  arc[1].bodyHeld !== false ||
  arc[2].bodyHeld !== true ||
  arc[2].motion !== arc[1].motion ||
  arc[3].bodyHeld !== false ||
  arc[3].eyeGlowWeight !== 1.0 ||
  arc[4].bodyHeld !== false ||
  arc[4].eyeGlowWeight !== 0
) {
  throw new Error('5-seg dramatic arc Body-Hold / climax release failed: ' + JSON.stringify(arc));
}

// (C) 00_Anger_02 (sulk) cross-emotion forced release
director.setSeed(7);
const sulkExit = director.planTurn([
  { emotion: 'angry', intensity: 'mid', flavor: 'sulk' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
]);
if (sulkExit[0].motion !== '00_Anger_02' || sulkExit[1].bodyHeld !== false) {
  throw new Error('00_Anger_02 cross-emotion release failed: ' + JSON.stringify(sulkExit));
}

// Same-emotion continuation from 00_Anger_02 into angry/low CAN hold body
director.setSeed(7);
const sulkSameHold = director.planTurn([
  { emotion: 'angry', intensity: 'mid', flavor: 'sulk' },
  { emotion: 'angry', intensity: 'low', flavor: 'default' },
]);
if (sulkSameHold[0].motion !== '00_Anger_02' || sulkSameHold[1].bodyHeld !== true) {
  throw new Error('00_Anger_02 same-emotion angry/low hold failed: ' + JSON.stringify(sulkSameHold));
}

// 00_Cry_01 cross-emotion forced release (find deterministic seed hitting 00_Cry_01 on seg 0)
let cryVerified = false;
for (let s = 1; s <= 40; s += 1) {
  director.setSeed(s);
  const cryExit = director.planTurn([
    { emotion: 'sad', intensity: 'high', flavor: 'default' },
    { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  ]);
  if (cryExit[0].motion === '00_Cry_01') {
    if (cryExit[1].bodyHeld !== false) {
      throw new Error('00_Cry_01 cross-emotion release failed: ' + JSON.stringify(cryExit));
    }
    cryVerified = true;
    break;
  }
}
if (!cryVerified) {
  throw new Error('Failed to hit 00_Cry_01 across seeds 1..40 on sad/high');
}

// Direct check of all climax + discrete release motions across emotions
for (const releaseMotion of [
  '00_Skill_01', '00_Skill_02', '00_Excite_01', '00_Anger_03', '00_Surprise_01',
  '00_Anger_02', '00_Cry_01',
]) {
  const held = shouldHoldBodyAcrossSegments({
    segmentIndex: 1,
    prevMotion: releaseMotion,
    prevEmotion: 'excited',
    emotion: 'shy',
    intensity: 'low',
    flavor: 'default',
  });
  if (held !== false) {
    throw new Error(`Expected cross-emotion release for ${releaseMotion}, got bodyHeld=${held}`);
  }
}

// (D) End-of-turn buildNeutralSettlePlan resets turn state while preserving recentMotions cooldown
const beforeRecent = director.getState().recentMotions.slice();
const settle = director.buildNeutralSettlePlan({ prevEmotion: 'excited', exprOnly: false, commit: true });
if (
  settle.emotion !== 'neutral' ||
  settle.motion !== '00_Wait_01' ||
  settle.expression !== null ||
  settle.exprWeight !== 0 ||
  settle.eyeGlow !== false ||
  settle.eyeGlowWeight !== 0 ||
  settle.bodyHeld !== false
) {
  throw new Error('Unexpected buildNeutralSettlePlan output: ' + JSON.stringify(settle));
}
const stAfter = director.getState();
if (
  stAfter.activeBodyMotion !== '00_Wait_01' ||
  stAfter.activeEmotion !== 'neutral' ||
  stAfter.turnRedEyeCount !== 0 ||
  JSON.stringify(stAfter.recentMotions) !== JSON.stringify(beforeRecent)
) {
  throw new Error('buildNeutralSettlePlan state mismatch: ' + JSON.stringify(stAfter));
}
const settleExprOnly = director.buildNeutralSettlePlan({ prevEmotion: 'angry', exprOnly: true, commit: false });
if (settleExprOnly.motion !== '00_Wait_01' || settleExprOnly.bodyHeld !== true || settleExprOnly.exprOnly !== true) {
  throw new Error('buildNeutralSettlePlan exprOnly mismatch: ' + JSON.stringify(settleExprOnly));
}

print('BODY_HOLD_AND_SETTLE_OK');
"""
        res = _run_jsc_module(
            mjs_hold,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("BODY_HOLD_AND_SETTLE_OK", res.stdout)

    def test_24_mixed_pools_no_idle_starvation_prng_rollback_and_effective_flavor(self):
        emap = _load_emotion_map()
        mjs_mixed = r"""
import { ChoreographyDirector, createMulberry32 } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;

// (A) All 13 mixed pools (00_Wait_01 + >=1 non-idle motion): 30 consecutive draws have ZERO idle-only starvation
const mixedSpecs = [
  { label: 'recipe:puzzle', emotion: 'neutral', intensity: 'mid', flavor: 'puzzle' },
  { label: 'recipe:wry', emotion: 'sad', intensity: 'low', flavor: 'wry' },
  { label: 'recipe:gentle:happy', emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { label: 'recipe:gentle:sad', emotion: 'sad', intensity: 'low', flavor: 'gentle' },
  { label: 'recipe:gentle:shy', emotion: 'shy', intensity: 'low', flavor: 'gentle' },
  { label: 'pool:neutral:mid', emotion: 'neutral', intensity: 'mid', flavor: 'default' },
  { label: 'pool:happy:low', emotion: 'happy', intensity: 'low', flavor: 'default' },
  { label: 'pool:proud:low', emotion: 'proud', intensity: 'low', flavor: 'default' },
  { label: 'pool:angry:low', emotion: 'angry', intensity: 'low', flavor: 'default' },
  { label: 'pool:sad:low', emotion: 'sad', intensity: 'low', flavor: 'default' },
  { label: 'pool:shy:low', emotion: 'shy', intensity: 'low', flavor: 'default' },
  { label: 'pool:surprised:low', emotion: 'surprised', intensity: 'low', flavor: 'default' },
  { label: 'pool:excited:low', emotion: 'excited', intensity: 'low', flavor: 'default' },
];

for (const seed of [7, 2026]) {
  for (const spec of mixedSpecs) {
    const dir = new ChoreographyDirector({ emotionMap });
    dir.setSeed(seed);
    const drawn = [];
    for (let round = 0; round < 30; round += 1) {
      const [plan] = dir.planTurn([spec]);
      drawn.push(plan.motion);
      if (round >= 1 && drawn[round] !== '00_Wait_01' && drawn[round] === drawn[round - 1]) {
        throw new Error(`Adjacent non-idle repeat in ${spec.label} (seed=${seed}): ${JSON.stringify(drawn)}`);
      }
    }
    const nonIdleIndices = drawn
      .map((m, idx) => (m !== '00_Wait_01' ? idx : -1))
      .filter((idx) => idx >= 0);
    if (nonIdleIndices.length < 2) {
      throw new Error(
        `Idle starvation detected in ${spec.label} (seed=${seed}): nonIdleCount=${nonIdleIndices.length}, drawn=${JSON.stringify(drawn)}`,
      );
    }
  }
}

// Verify 00_Wait_01 ages recentMotions when recentMotions is non-empty, and does not pollute empty window
const dirAge = new ChoreographyDirector({ emotionMap, antiRepeatWindow: 3 });
dirAge.setSeed(42);
dirAge.planTurn([{ emotion: 'neutral', intensity: 'low', flavor: 'default' }]);
if (dirAge.getState().recentMotions.length !== 0) {
  throw new Error('00_Wait_01 polluted empty recentMotions: ' + JSON.stringify(dirAge.getState().recentMotions));
}
dirAge.planTurn([{ emotion: 'angry', intensity: 'high', flavor: 'default' }]);
const firstNonIdle = dirAge.getState().recentMotions[0];
for (let i = 0; i < 3; i += 1) {
  dirAge.planTurn([{ emotion: 'neutral', intensity: 'low', flavor: 'default' }]);
}
const agedRecent = dirAge.getState().recentMotions;
if (agedRecent.length !== 3 || agedRecent.includes(firstNonIdle) || !agedRecent.every((m) => m === '00_Wait_01')) {
  throw new Error('00_Wait_01 failed to age out old motion across antiRepeatWindow=3: ' + JSON.stringify(agedRecent));
}

// (B) createMulberry32 getState/setState & previewPlan(..., { commit: false }) PRNG rollback in seeded mode
const rng = createMulberry32(98765);
const st0 = rng.getState();
const v1 = rng();
const v2 = rng();
rng.setState(st0);
if (rng() !== v1 || rng() !== v2) {
  throw new Error('createMulberry32 getState/setState failed exact replay');
}

const dA = new ChoreographyDirector({ emotionMap });
const dB = new ChoreographyDirector({ emotionMap });
dA.setSeed(1337);
dB.setSeed(1337);
const probeSpecs = [
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff', segmentIndex: 0 },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 0 },
  { emotion: 'angry', intensity: 'mid', flavor: 'sulk', segmentIndex: 0 },
  { emotion: 'sad', intensity: 'low', flavor: 'wry', segmentIndex: 1 },
  { emotion: 'happy', intensity: 'mid', flavor: 'flustered', segmentIndex: 0 },
];
for (const sp of probeSpecs) {
  dA.previewPlan(sp, { commit: false });
}
if (dA._rng.getState() !== dB._rng.getState()) {
  throw new Error(
    `previewPlan(commit=false) mutated Mulberry32 PRNG state: ${dA._rng.getState()} !== ${dB._rng.getState()}`,
  );
}
const turnA = dA.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
]);
const turnB = dB.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'bluff' },
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
]);
if (JSON.stringify(turnA) !== JSON.stringify(turnB)) {
  throw new Error('previewPlan(commit=false) polluted subsequent seeded planTurn draws');
}

// (C) effectiveFlavor whitelist fallback passed to shouldHoldBodyAcrossSegments
const dFlv = new ChoreographyDirector({ emotionMap });
dFlv.setSeed(55);
const disFierceTurn = dFlv.planTurn([
  { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
  { emotion: 'happy', intensity: 'low', flavor: 'fierce' }, // fierce disallowed on happy -> effectiveFlavor='default' -> holdBody=true
]);
if (
  disFierceTurn[1].recipeId !== 'pool:happy:low' ||
  disFierceTurn[1].bodyHeld !== true ||
  disFierceTurn[1].motion !== disFierceTurn[0].motion
) {
  throw new Error('Disallowed fierce on happy broke Body-Hold: ' + JSON.stringify(disFierceTurn));
}
const disChantTurn = dFlv.planTurn([
  { emotion: 'happy', intensity: 'mid', flavor: 'default' },
  { emotion: 'happy', intensity: 'mid', flavor: 'chant' }, // chant disallowed on happy -> effectiveFlavor='default' -> same-emotion holdBody=true
]);
if (
  disChantTurn[1].recipeId !== 'pool:happy:mid' ||
  disChantTurn[1].bodyHeld !== true ||
  disChantTurn[1].motion !== disChantTurn[0].motion
) {
  throw new Error('Disallowed chant on happy broke Body-Hold: ' + JSON.stringify(disChantTurn));
}
const disSulkTurn = dFlv.planTurn([
  { emotion: 'proud', intensity: 'mid', flavor: 'default' },
  { emotion: 'proud', intensity: 'low', flavor: 'sulk' }, // sulk disallowed on proud -> effectiveFlavor='default' -> holdBody=true
]);
if (
  disSulkTurn[1].recipeId !== 'pool:proud:low' ||
  disSulkTurn[1].bodyHeld !== true ||
  disSulkTurn[1].motion !== disSulkTurn[0].motion
) {
  throw new Error('Disallowed sulk on proud broke Body-Hold: ' + JSON.stringify(disSulkTurn));
}

print('MIXED_POOLS_PRNG_ROLLBACK_AND_FLAVOR_OK');
"""
        res = _run_jsc_module(
            mjs_mixed,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("MIXED_POOLS_PRNG_ROLLBACK_AND_FLAVOR_OK", res.stdout)


class TestTask3RedEyeStageGuardsAndLipSync(unittest.TestCase):
    """AC07 / R08: tiered red-eye, anti-smile clash, PARAM_LIGHT clamp & discrete mesh + wLipSync."""

    def test_16_exhaustive_8x12x3_red_eye_matrix_anti_smile_and_turn_cap(self):
        emap = _load_emotion_map()
        mjs_red = r"""
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(20261211);

const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const flavors = [
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted',
];
const intensities = ['low', 'mid', 'high'];
const blockedEmos = new Set(['neutral', 'happy', 'sad', 'shy', 'surprised']);

let checked = 0;
for (const emotion of emotions) {
  for (const flavor of flavors) {
    for (const intensity of intensities) {
      director.resetTurnState({ keepCooldown: true });
      const [plan] = director.planTurn([{ emotion, intensity, flavor }]);
      const wEye = Number(plan.eyeGlowWeight || 0);
      checked += 1;

      if (blockedEmos.has(emotion)) {
        if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Forbidden red-eye on everyday emotion: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'proud') {
        if (flavor === 'chant') {
          if (!plan.eyeGlow || !(wEye >= 0.45 && wEye <= 0.60)) {
            throw new Error('proud+chant red-eye out of [0.45, 0.60]: ' + JSON.stringify(plan));
          }
        } else if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Ordinary proud must not light red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'angry') {
        if (plan.expression === '20_Expression_Smile_01' || plan.expression === '20_Expression_Puzzle_02') {
          throw new Error('Angry paired with smile expression: ' + JSON.stringify(plan));
        }
        if (flavor === 'fierce') {
          if (!plan.eyeGlow || !(wEye >= 0.85 && wEye <= 1.0)) {
            throw new Error('angry+fierce red-eye out of [0.85, 1.0]: ' + JSON.stringify(plan));
          }
        } else if (plan.eyeGlow || wEye !== 0) {
          throw new Error('Non-fierce angry must not light red-eye: ' + JSON.stringify(plan));
        }
      } else if (emotion === 'excited') {
        if (intensity === 'low') {
          if (!plan.eyeGlow || !(wEye >= 0.45 && wEye <= 0.60)) {
            throw new Error('excited+low red-eye out of [0.45, 0.60]: ' + JSON.stringify(plan));
          }
        } else if (intensity === 'mid') {
          if (!plan.eyeGlow || !(wEye >= 0.92 && wEye <= 1.0)) {
            throw new Error('excited+mid red-eye out of [0.92, 1.0]: ' + JSON.stringify(plan));
          }
        } else if (!plan.eyeGlow || Math.abs(wEye - 1.0) > 1e-6) {
          throw new Error('excited+high red-eye !== 1.0: ' + JSON.stringify(plan));
        }
      }
    }
  }
}

if (checked !== 312) {
  throw new Error('Expected 312 matrix checks, got ' + checked);
}

// 5 consecutive excited segments capped at exact 2 red-eye segments per turn
director.resetTurnState({ keepCooldown: false });
const fiveExcited = director.planTurn([
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'excited', intensity: 'high', flavor: 'default' },
  { emotion: 'excited', intensity: 'mid', flavor: 'chant' },
  { emotion: 'excited', intensity: 'high', flavor: 'default' },
  { emotion: 'excited', intensity: 'low', flavor: 'default' },
]);
const redCount = fiveExcited.filter((p) => p.eyeGlowWeight > 0).length;
if (redCount !== 2 || fiveExcited[2].eyeGlowWeight !== 0 || fiveExcited[3].eyeGlowWeight !== 0) {
  throw new Error('Per-turn red-eye cap !== 2: ' + JSON.stringify(fiveExcited));
}

// Mixed excited + angry+fierce also respects combined cap === 2
const mixedRed = director.planTurn([
  { emotion: 'angry', intensity: 'high', flavor: 'fierce' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant' },
  { emotion: 'angry', intensity: 'mid', flavor: 'fierce' },
]);
if (mixedRed.filter((p) => p.eyeGlowWeight > 0).length !== 2 || mixedRed[2].eyeGlowWeight !== 0) {
  throw new Error('Mixed red-eye cap !== 2: ' + JSON.stringify(mixedRed));
}

// Standalone previewPlan(segmentIndex=0, commit=false) after cap=2 must NOT be killed by previous turn count
const preview0NoCommit = director.previewPlan(
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 0 },
  { commit: false },
);
if (!preview0NoCommit.eyeGlow || preview0NoCommit.eyeGlowWeight !== 1.0) {
  throw new Error('Standalone seg-0 previewPlan(commit=false) wrongly blocked by previous _turnRedEyeCount: ' + JSON.stringify(preview0NoCommit));
}
// Continuation previewPlan(segmentIndex=1, commit=false) MUST still honor <=2 turn cap
const preview1Capped = director.previewPlan(
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 1 },
  { commit: false },
);
if (preview1Capped.eyeGlow || preview1Capped.eyeGlowWeight !== 0) {
  throw new Error('Continuation seg-1 previewPlan bypassed per-turn red-eye cap: ' + JSON.stringify(preview1Capped));
}
// Committed seg-0 previewPlan resets _turnRedEyeCount from 0 -> 1
const preview0Commit = director.previewPlan(
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 0 },
  { commit: true },
);
if (!preview0Commit.eyeGlow || preview0Commit.eyeGlowWeight !== 1.0 || director.getState().turnRedEyeCount !== 1) {
  throw new Error('Committed seg-0 previewPlan did not reset _turnRedEyeCount cleanly: ' + JSON.stringify({ preview0Commit, state: director.getState() }));
}

print('RED_EYE_288_MATRIX_OK');
"""
        res = _run_jsc_module(
            mjs_red,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("RED_EYE_288_MATRIX_OK", res.stdout)

    def test_17_stage_param_light_clamp_zero_gate_and_secondary_guards(self):
        meta = server.build_model_metadata()
        emap = _load_emotion_map()
        mjs_stage = r"""
import { MeguminLive2DStage } from __STAGE_PATH__;
import { classifyParameterRole } from __MCH_PATH__;

const modelMeta = __META_JSON__;
const emotionMap = __EMAP_JSON__;

const stage = new MeguminLive2DStage();
stage.modelMeta = modelMeta;
stage.setEmotionMap(emotionMap);

const paramIds = new Set([
  'PARAM_LIGHT',
  'EYE_TWINKLE_01',
  'PARAM_EYE_01', 'PARAM_EYE_02', 'PARAM_EYE_05',
  'PARAM_EYE_FORM', 'PARAM_BROW_L_Y', 'PARAM_BROW_R_Y',
  'PARAM_MOUTH_01', 'PARAM_MOUTH_02', 'PARAM_TEAR_01', 'PARAM_TEAR_LEAP_01',
]);
for (const exp of modelMeta.expressions) {
  for (const pid of Object.keys(exp.overlayParams || {})) paramIds.add(pid);
}

const coreValues = new Map();
for (const pid of paramIds) {
  coreValues.set(pid, 0.0);
  stage.paramMap.set(pid, {
    id: pid,
    index: pid,
    min: pid === 'PARAM_LIGHT' ? 0.0 : -30.0,
    max: pid === 'PARAM_LIGHT' ? 60.0 : 30.0, // deliberately >30 to prove hard <=30 safety clamp
    def: 0.0,
    role: classifyParameterRole(pid),
  });
}
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};

// 1) 00_Skill_01 (30.0) + Eye_01 (22.129) + M-4_crimson_twinkle (+7.5) -> clamped <= 30.0
stage._currentEmotion = 'excited';
stage.playingMotion = { name: '00_Skill_01' };
coreValues.set('PARAM_LIGHT', 30.0);
stage.setExpressionOverlay('20_Expression_Serious_01', {
  emotion: 'excited',
  flavor: 'chant',
  exprWeight: 0.9,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
stage.idleChoreographer.triggerMicroAction('M-4_crimson_twinkle');
stage.idleChoreographer.applyPrePhysics(fakeCore, null, 0.5, { isWaitMotion: false });
stage._updateAndApplyOverlays(fakeCore, 0.016);
stage.idleChoreographer.applyPostPhysics(fakeCore, 0.016);
const preClampLight = coreValues.get('PARAM_LIGHT');
if (!(preClampLight > 30.0)) {
  throw new Error('Expected M-4_crimson_twinkle post-physics to push PARAM_LIGHT > 30 before clamp, got ' + preClampLight);
}
stage._clampParamLightSafety(fakeCore);
const postClampLight = coreValues.get('PARAM_LIGHT');
if (Math.abs(postClampLight - 30.0) > 1e-4) {
  throw new Error('Expected PARAM_LIGHT clamped to exact 30.0, got ' + postClampLight);
}

// 2) eyeGlowWeight === 0 suppresses residual 00_Skill_01 base PARAM_LIGHT=15.0 to 0.0 (with active overlay)
stage.idleChoreographer.activeAct = null;
stage._currentEmotion = 'shy';
coreValues.set('PARAM_LIGHT', 15.0);
stage.setExpressionOverlay('20_Expression_Shame_01', {
  emotion: 'shy',
  flavor: 'bluff',
  exprWeight: 0.8,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Residual PARAM_LIGHT=15.0 leaked with active non-eye overlay: ' + coreValues.get('PARAM_LIGHT'));
}

// 3) eyeGlowWeight === 0 ALSO suppresses residual base PARAM_LIGHT=15.0 when overlaySlots.size === 0
stage.setExpressionOverlay(null, { immediate: true });
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (stage.overlaySlots.size !== 0) {
  throw new Error('Expected overlaySlots empty after null immediate clear, got ' + stage.overlaySlots.size);
}
coreValues.set('PARAM_LIGHT', 15.0);
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Residual PARAM_LIGHT=15.0 leaked when overlaySlots.size === 0: ' + coreValues.get('PARAM_LIGHT'));
}

// 4) Secondary stage guards: angry + Smile_01 / Puzzle_02 blocked; happy + red-eye blocked
stage._currentEmotion = 'angry';
stage.playingMotion = { name: '00_Anger_03' };
for (const smileName of ['20_Expression_Smile_01', '20_Expression_Puzzle_02']) {
  stage.setExpressionOverlay(smileName, {
    emotion: 'angry',
    flavor: 'fierce',
    exprWeight: 1.0,
    eyeGlow: true,
    eyeGlowWeight: 1.0,
    immediate: true,
  });
  if (stage.activeOverlays.has(smileName)) {
    throw new Error('Stage secondary guard failed to block ' + smileName + ' on angry');
  }
  if (!stage.activeOverlays.has('20_Expression_Serious_01')) {
    throw new Error('Expected angry smile replacement to fall back to 20_Expression_Serious_01');
  }
}

stage._currentEmotion = 'happy';
stage.playingMotion = { name: '00_Happy_01' };
stage.setExpressionOverlay('20_Expression_Smile_01', {
  emotion: 'happy',
  flavor: 'default',
  exprWeight: 0.9,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
if (stage.activeOverlays.has('20_Expression_Eye_01')) {
  throw new Error('Stage secondary guard failed to block Eye_01 on explicit happy emotion');
}

// 5) getOverlayTelemetry exposes coreParamSnapshot with all 6 tracked parameters
const tel = stage.getOverlayTelemetry();
if (!tel || !tel.coreParamSnapshot) {
  throw new Error('Missing coreParamSnapshot in getOverlayTelemetry: ' + JSON.stringify(tel));
}
for (const key of ['PARAM_LIGHT', 'PARAM_EYE_01', 'PARAM_EYE_02', 'PARAM_MOUTH_01', 'PARAM_MOUTH_02', 'PARAM_TEAR_01']) {
  if (typeof tel.coreParamSnapshot[key] !== 'number') {
    throw new Error(`Expected numeric coreParamSnapshot.${key}, got ${tel.coreParamSnapshot[key]}`);
  }
}

// 6) Manual clearOverlays / toggleExpressionOverlay / external playMotion clear stale directorPlan (anti-ghost red-eye)
const overlayEvents = [];
stage.onOverlayChange = (overlays, telemetry) => {
  overlayEvents.push({ overlays, directorPlan: telemetry ? telemetry.directorPlan : 'MISSING' });
};
stage.model = {
  internalModel: {
    coreModel: fakeCore,
    motionManager: { loadMotion: async () => true, stopAllMotions() {}, state: {} },
  },
  motion: async () => true,
};
const fiercePlan = {
  emotion: 'angry',
  intensity: 'high',
  flavor: 'fierce',
  motion: '00_Anger_03',
  expression: '20_Expression_Anger_01',
  exprWeight: 1.0,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  bodyHeld: false,
  exprOnly: false,
};
await stage.applyDirectorPlan(fiercePlan, { immediate: true });
if (!stage.getOverlayTelemetry().directorPlan || !stage.activeOverlays.has('20_Expression_Eye_01')) {
  throw new Error('applyDirectorPlan did not retain active fierce directorPlan');
}

stage.clearOverlays({ immediate: true });
if (stage.getOverlayTelemetry().directorPlan !== null || stage.activeOverlays.has('20_Expression_Eye_01')) {
  throw new Error('clearOverlays left stale directorPlan or Eye_01: ' + JSON.stringify(stage.getOverlayTelemetry()));
}

await stage.applyDirectorPlan(fiercePlan, { immediate: true });
const eyeExprItem = modelMeta.expressions.find((e) => e.name === '20_Expression_Eye_01');
stage.toggleExpressionOverlay(eyeExprItem);
if (stage.getOverlayTelemetry().directorPlan !== null) {
  throw new Error('toggleExpressionOverlay left stale directorPlan: ' + JSON.stringify(stage.getOverlayTelemetry()));
}

await stage.applyDirectorPlan(fiercePlan, { immediate: true });
await stage.playMotionByName('00_Happy_01', { immediate: true });
if (stage.getOverlayTelemetry().directorPlan !== null || stage.playingMotion?.name !== '00_Happy_01') {
  throw new Error('External playMotionByName left stale directorPlan: ' + JSON.stringify(stage.getOverlayTelemetry()));
}
if (!overlayEvents.some((ev) => ev.directorPlan === null)) {
  throw new Error('onOverlayChange did not push cleared directorPlan telemetry');
}

// 7) bodyHeld: true with playingMotion !== plan.motion restores target motion instead of sticking on 00_Wait_01
let motionPlayCount = 0;
stage.model.motion = async () => { motionPlayCount += 1; return true; };
await stage.applyDirectorPlan(
  {
    emotion: 'angry', intensity: 'mid', flavor: 'sulk',
    motion: '00_Wait_01', expression: '20_Expression_Anger_01', exprWeight: 0.9,
    eyeGlow: false, eyeGlowWeight: 0, bodyHeld: true, exprOnly: true,
  },
  { exprOnly: true, immediate: true },
);
if (stage.playingMotion?.name !== '00_Wait_01') {
  throw new Error('Expected exprOnly to place stage on 00_Wait_01');
}
const countBeforeRestore = motionPlayCount;
await stage.applyDirectorPlan(
  {
    emotion: 'angry', intensity: 'mid', flavor: 'sulk',
    motion: '00_Anger_02', expression: null, exprWeight: 0,
    eyeGlow: false, eyeGlowWeight: 0, bodyHeld: true, exprOnly: false,
  },
  { exprOnly: false, immediate: true },
);
if (stage.playingMotion?.name !== '00_Anger_02' || motionPlayCount <= countBeforeRestore) {
  throw new Error(
    'bodyHeld:true with mismatched playingMotion stuck on 00_Wait_01: ' +
    JSON.stringify({ playing: stage.playingMotion?.name, motionPlayCount, countBeforeRestore }),
  );
}
const countWhenMatched = motionPlayCount;
await stage.applyDirectorPlan(
  {
    emotion: 'angry', intensity: 'low', flavor: 'sulk',
    motion: '00_Anger_02', expression: null, exprWeight: 0,
    eyeGlow: false, eyeGlowWeight: 0, bodyHeld: true, exprOnly: false,
  },
  { exprOnly: false, immediate: true },
);
if (stage.playingMotion?.name !== '00_Anger_02' || motionPlayCount !== countWhenMatched) {
  throw new Error('bodyHeld:true with matching playingMotion unnecessarily restarted motion');
}

// 8) Closing Eye_01 via toggleExpressionOverlay or setExpressionOverlay(eyeGlow:false) clears M-4_crimson_twinkle (0 residual PARAM_LIGHT)
const twinklePlan = {
  emotion: 'excited', intensity: 'low', flavor: 'default',
  motion: '00_Wait_01', expression: '20_Expression_Smile_01', exprWeight: 0.75,
  eyeGlow: true, eyeGlowWeight: 0.55, microAction: 'M-4_crimson_twinkle',
  bodyHeld: false, exprOnly: false,
};
await stage.applyDirectorPlan(twinklePlan, { immediate: true });
stage.idleChoreographer.applyPrePhysics(fakeCore, null, 0.5, { isWaitMotion: true });
if (stage.idleChoreographer.activeAct?.spec?.id !== 'M-4_crimson_twinkle') {
  throw new Error('Expected M-4_crimson_twinkle active before toggleExpressionOverlay off');
}
stage.toggleExpressionOverlay(eyeExprItem);
if (stage.idleChoreographer.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
  throw new Error('toggleExpressionOverlay(Eye_01) off failed to clear M-4_crimson_twinkle');
}
coreValues.set('PARAM_LIGHT', 0.0);
stage.idleChoreographer.applyPostPhysics(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Residual PARAM_LIGHT leaked after toggleExpressionOverlay(Eye_01) off: ' + coreValues.get('PARAM_LIGHT'));
}

await stage.applyDirectorPlan(twinklePlan, { immediate: true });
stage.idleChoreographer.applyPrePhysics(fakeCore, null, 0.5, { isWaitMotion: true });
if (stage.idleChoreographer.activeAct?.spec?.id !== 'M-4_crimson_twinkle') {
  throw new Error('Expected M-4_crimson_twinkle active before setExpressionOverlay(eyeGlow:false)');
}
stage.setExpressionOverlay('20_Expression_Smile_01', {
  emotion: 'happy', flavor: 'default', exprWeight: 0.8,
  eyeGlow: false, eyeGlowWeight: 0.0, immediate: true,
});
if (stage.idleChoreographer.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
  throw new Error('setExpressionOverlay(eyeGlow:false) failed to clear M-4_crimson_twinkle');
}
coreValues.set('PARAM_LIGHT', 0.0);
stage.idleChoreographer.applyPostPhysics(fakeCore, 0.016);
if (Math.abs(coreValues.get('PARAM_LIGHT')) > 1e-4) {
  throw new Error('Residual PARAM_LIGHT leaked after setExpressionOverlay(eyeGlow:false): ' + coreValues.get('PARAM_LIGHT'));
}

print('STAGE_LIGHT_CLAMP_AND_GUARDS_OK');
"""
        res = _run_jsc_module(
            mjs_stage,
            {
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
                "__MCH_PATH__": _js_path_lit("js/motion-choreography.js"),
                "__META_JSON__": json.dumps(meta, ensure_ascii=False),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("STAGE_LIGHT_CLAMP_AND_GUARDS_OK", res.stdout)

    def test_18_stage_anger02_cry01_discrete_mesh_mask_and_wlipsync_coexistence(self):
        meta = server.build_model_metadata()
        emap = _load_emotion_map()
        mjs_disc = r"""
import { MeguminLive2DStage } from __STAGE_PATH__;
import { classifyParameterRole } from __MCH_PATH__;

const modelMeta = __META_JSON__;
const emotionMap = __EMAP_JSON__;

const stage = new MeguminLive2DStage();
stage.modelMeta = modelMeta;
stage.setEmotionMap(emotionMap);

const allParamIds = new Set([
  'PARAM_LIGHT',
  'PARAM_EYE_01', 'PARAM_EYE_02', 'PARAM_EYE_05',
  'PARAM_EYE_WHITE_00', 'PARAM_EYE_WHITE_01',
  'PARAM_EYE_L_SMILE', 'PARAM_EYE_R_SMILE', 'PARAM_EYE_FORM', 'PARAM_EYE_SCALE',
  'PARAM_MOUTH_01', 'PARAM_MOUTH_02',
  'PARAM_MOUTH_OPEN_Y', 'PARAM_MOUTH_FORM_01', 'PARAM_MOUTH_SCALE', 'PARAM_MOUTH_SCALE_Y', 'PARAM_MOUTH_POS_Y',
  'PARAM_TEAR_01', 'PARAM_TEAR_LEAP_01', 'PARAM_TEAR_02', 'PARAM_TEAR_03',
]);
for (const exp of modelMeta.expressions) {
  for (const pid of Object.keys(exp.overlayParams || {})) allParamIds.add(pid);
}

const coreValues = new Map();
for (const pid of allParamIds) {
  coreValues.set(pid, 0.0);
  const pDesc = {
    id: pid,
    index: pid,
    min: pid === 'PARAM_LIGHT' ? 0.0 : -30.0,
    max: 30.0,
    def: 0.0,
    role: classifyParameterRole(pid),
  };
  stage.paramMap.set(pid, pDesc);
  if (pid.startsWith('PARAM_MOUTH')) {
    stage.mouthParams[pid] = pDesc;
  }
}
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};

const primeAnger02 = () => {
  coreValues.set('PARAM_EYE_01', 0.0);
  coreValues.set('PARAM_EYE_02', 1.0);
  coreValues.set('PARAM_EYE_05', 0.0);
  coreValues.set('PARAM_MOUTH_01', 0.0);
  coreValues.set('PARAM_MOUTH_02', 0.934);
  coreValues.set('PARAM_MOUTH_OPEN_Y', 0.0);
  coreValues.set('PARAM_TEAR_01', 1.0);
};

stage._currentEmotion = 'angry';
stage.playingMotion = { name: '00_Anger_02' };

for (const overlayName of ['20_Expression_Anger_01', '20_Expression_Sad_01', '20_Expression_Shame_01']) {
  // 1) Silent frame preserves PARAM_EYE_02=1.0, PARAM_EYE_01=0.0, PARAM_MOUTH_02=0.934, PARAM_TEAR_01=1.0
  primeAnger02();
  stage.setRehearsalSpeechState({ speaking: false, mouthOverride: null });
  stage.setExpressionOverlay(overlayName, {
    emotion: 'angry',
    flavor: 'sulk',
    exprWeight: 0.95,
    eyeGlow: false,
    eyeGlowWeight: 0.0,
    immediate: true,
  });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1000);

  if (
    coreValues.get('PARAM_EYE_02') !== 1.0 ||
    coreValues.get('PARAM_EYE_01') !== 0.0 ||
    coreValues.get('PARAM_TEAR_01') !== 1.0 ||
    Math.abs(coreValues.get('PARAM_MOUTH_02') - 0.934) > 1e-4 ||
    coreValues.get('PARAM_MOUTH_01') !== 0.0
  ) {
    throw new Error('Silent 00_Anger_02 clobbered under ' + overlayName + ': ' + JSON.stringify(Array.from(coreValues.entries())));
  }

  // 2) Active wLipSync speaking frame keeps eyes/tear masked while _applyLipSync takes mouth authority
  primeAnger02();
  stage.setRehearsalSpeechState({
    speaking: true,
    mouthOverride: {
      blendWeight: 0.85,
      volume: 0.75,
      params: {
        PARAM_MOUTH_OPEN_Y: 0.80,
        PARAM_MOUTH_FORM_01: 0.20,
        PARAM_MOUTH_SCALE: 0.0,
        PARAM_MOUTH_SCALE_Y: 0.0,
        PARAM_MOUTH_POS_Y: 0.0,
      },
    },
  });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1016);

  if (
    coreValues.get('PARAM_EYE_02') !== 1.0 ||
    coreValues.get('PARAM_EYE_01') !== 0.0 ||
    coreValues.get('PARAM_TEAR_01') !== 1.0
  ) {
    throw new Error('Speaking 00_Anger_02 eye/tear clobbered under ' + overlayName);
  }
  if (
    coreValues.get('PARAM_MOUTH_01') !== 1.0 ||
    coreValues.get('PARAM_MOUTH_02') !== 0.0 ||
    !(coreValues.get('PARAM_MOUTH_OPEN_Y') > 0.5)
  ) {
    throw new Error('wLipSync failed to take mouth authority on 00_Anger_02: ' + JSON.stringify(Array.from(coreValues.entries())));
  }

  // 3) Post-speech silence restores pout mesh PARAM_MOUTH_02=0.934 cleanly
  primeAnger02();
  stage.setRehearsalSpeechState({ speaking: false, mouthOverride: null });
  stage._updateAndApplyOverlays(fakeCore, 0.016);
  stage._applyLipSync(fakeCore, 0.016, 1032);
  if (Math.abs(coreValues.get('PARAM_MOUTH_02') - 0.934) > 1e-4 || coreValues.get('PARAM_MOUTH_01') !== 0.0) {
    throw new Error('Post-speech 00_Anger_02 failed to restore PARAM_MOUTH_02=0.934');
  }
}

// 4) 00_Cry_01 native tears preserved under Sad_01 full overlay
stage._currentEmotion = 'sad';
stage.playingMotion = { name: '00_Cry_01' };
coreValues.set('PARAM_EYE_01', 1.0);
coreValues.set('PARAM_EYE_02', 0.0);
coreValues.set('PARAM_TEAR_01', 1.0);
coreValues.set('PARAM_TEAR_LEAP_01', 1.0);
stage.setExpressionOverlay('20_Expression_Sad_01', {
  emotion: 'sad',
  exprWeight: 1.0,
  eyeGlow: false,
  eyeGlowWeight: 0.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
if (coreValues.get('PARAM_TEAR_01') < 1.0 || coreValues.get('PARAM_TEAR_LEAP_01') < 1.0) {
  throw new Error('00_Cry_01 native tears clobbered by Sad_01 overlay');
}

print('DISCRETE_MESH_AND_LIPSYNC_COEXIST_OK');
"""
        res = _run_jsc_module(
            mjs_disc,
            {
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
                "__MCH_PATH__": _js_path_lit("js/motion-choreography.js"),
                "__META_JSON__": json.dumps(meta, ensure_ascii=False),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("DISCRETE_MESH_AND_LIPSYNC_COEXIST_OK", res.stdout)

    def test_25_stage_discrete_pose_transition_zero_overlap_and_overlay_mutex_zeroing(self):
        mjs_trans = r"""
import { MeguminLive2DStage, stepOverlaysAndLightGate } from __STAGE_PATH__;
import { classifyParameterRole } from __MCH_PATH__;

const paramIds = [
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_05',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
  'PARAM_ANGLE_X',
  'PARAM_BODY_ANGLE_X',
];

function buildStageHarness() {
  const stage = new MeguminLive2DStage();
  const coreValues = new Map();
  stage.paramList = [];
  for (let i = 0; i < paramIds.length; i += 1) {
    const pid = paramIds[i];
    const p = {
      id: pid,
      index: i,
      min: -30.0,
      max: 30.0,
      def: 0.0,
      role: classifyParameterRole(pid),
    };
    stage.paramList.push(p);
    stage.paramMap.set(pid, p);
    coreValues.set(i, 0.0);
  }
  stage._rawMotionValues = new Float32Array(paramIds.length);
  stage._blendedPoseValues = new Float32Array(paramIds.length);
  stage._poseVelocities = new Float32Array(paramIds.length);
  stage._springOffsets = new Float32Array(paramIds.length);
  stage._springOffsetVels = new Float32Array(paramIds.length);
  const cm = {
    getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
    setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
  };
  const idxOf = (pid) => stage.paramMap.get(pid).index;
  return { stage, cm, coreValues, idxOf };
}

// 1) Sample BOTH scurve and spring exiting 00_Anger_02 -> 00_Wait_01 frame-by-frame (u=0.0..1.0)
for (const mode of ['scurve', 'spring']) {
  const { stage, cm, coreValues, idxOf } = buildStageHarness();
  const iEye01 = idxOf('PARAM_EYE_01');
  const iEye02 = idxOf('PARAM_EYE_02');
  const iMouth01 = idxOf('PARAM_MOUTH_01');
  const iMouth02 = idxOf('PARAM_MOUTH_02');
  const iAngleX = idxOf('PARAM_ANGLE_X');
  const iBodyX = idxOf('PARAM_BODY_ANGLE_X');

  // Snapshot = 00_Anger_02 (alt eye02=1.0, mouth02=0.934; normal eye01=0, mouth01=0)
  const snapshot = new Float32Array(paramIds.length);
  snapshot[iEye01] = 0.0;
  snapshot[iEye02] = 1.0;
  snapshot[iMouth01] = 0.0;
  snapshot[iMouth02] = 0.934;
  snapshot[iAngleX] = 15.0;
  snapshot[iBodyX] = -8.0;
  stage._blendedPoseValues.set(snapshot);

  // Target raw = 00_Wait_01 (normal eye01=1.0, mouth01=1.0; alt eye02=0, mouth02=0)
  const targetRaw = new Float32Array(paramIds.length);
  targetRaw[iEye01] = 1.0;
  targetRaw[iEye02] = 0.0;
  targetRaw[iMouth01] = 1.0;
  targetRaw[iMouth02] = 0.0;
  targetRaw[iAngleX] = 0.0;
  targetRaw[iBodyX] = 0.0;

  const startMs = 1000;
  if (mode === 'scurve') {
    stage._poseTransition = {
      mode: 'scurve',
      curve: 'quintic',
      startMs,
      holdMs: 200,
      bodyDurationMs: 600,
      headDurationMs: 500,
      faceDurationMs: 550,
      bodyPreRelax: 0.15,
      facePreRelax: 0.05,
      snapshot,
      stage2Triggered: false,
    };
  } else {
    stage._poseTransition = {
      mode: 'spring',
      startMs,
      holdMs: 200,
      bodySettleMs: 600,
      headSettleMs: 500,
      faceSettleMs: 550,
      discreteDurationMs: 600,
      bodyPreRelax: 0.15,
      facePreRelax: 0.05,
      snapshot,
      pendingInit: true,
      stage2Triggered: false,
    };
  }

  let sawOldMesh = false;
  let sawNewMesh = false;
  const dt = 0.005;
  for (let step = 0; step <= 260; step += 1) {
    const now = startMs + step * 5;
    // Simulate motionManager writing target raw values into coreModel each frame before _applyPoseTransition
    for (let i = 0; i < paramIds.length; i += 1) {
      stage._rawMotionValues[i] = targetRaw[i];
      coreValues.set(i, targetRaw[i]);
    }
    stage._applyPoseTransition(cm, dt, now);

    const e1 = coreValues.get(iEye01);
    const e2 = coreValues.get(iEye02);
    const m1 = coreValues.get(iMouth01);
    const m2 = coreValues.get(iMouth02);

    if (e1 > 0 && e2 > 0) {
      throw new Error(`[${mode}] Simultaneous non-zero eye meshes at t=${now}: eye01=${e1}, eye02=${e2}`);
    }
    if (m1 > 0 && m2 > 0) {
      throw new Error(`[${mode}] Simultaneous non-zero mouth meshes at t=${now}: mouth01=${m1}, mouth02=${m2}`);
    }
    if ((e1 !== 0 && e1 !== 1) || (e2 !== 0 && e2 !== 1)) {
      throw new Error(`[${mode}] Fractional eye mesh value at t=${now}: eye01=${e1}, eye02=${e2}`);
    }
    if (e2 === 1 && e1 === 0 && Math.abs(m2 - 0.934) < 1e-4 && m1 === 0) {
      sawOldMesh = true;
    }
    if (e1 === 1 && e2 === 0 && m1 === 1 && m2 === 0) {
      sawNewMesh = true;
    }
  }
  if (!sawOldMesh || !sawNewMesh) {
    throw new Error(`[${mode}] Did not observe clean binary step from old to new mesh: sawOld=${sawOldMesh}, sawNew=${sawNewMesh}`);
  }
}

// 2) stepOverlaysAndLightGate mutual-exclusion zeroing safeguard
const { stage: stOv, cm: cmOv, coreValues: cvOv, idxOf: idxOv } = buildStageHarness();
const slots = new Map([
  [
    '20_Expression_Anger_01',
    {
      currentWeight: 1.0,
      targetWeight: 1.0,
      startWeight: 1.0,
      elapsedMs: 0,
      durationMs: 0,
      holdRemainMs: 0,
      curve: 'quintic',
      params: { PARAM_EYE_01: 1.0, PARAM_MOUTH_01: 1.0 },
    },
  ],
]);

// Case A: residual pEye02=0.35 (<=0.5 -> !hasAltEyeMesh) & pMouth02=0.40 (<=0.5 -> !hasAltMouthMesh) get zeroed cleanly
cvOv.set(idxOv('PARAM_EYE_01'), 0.0);
cvOv.set(idxOv('PARAM_EYE_02'), 0.35);
cvOv.set(idxOv('PARAM_EYE_05'), 0.0);
cvOv.set(idxOv('PARAM_MOUTH_01'), 0.0);
cvOv.set(idxOv('PARAM_MOUTH_02'), 0.40);
stepOverlaysAndLightGate({ cm: cmOv, dt: 0.016, paramMap: stOv.paramMap, overlaySlots: slots });
if (
  cvOv.get(idxOv('PARAM_EYE_01')) !== 1.0 ||
  cvOv.get(idxOv('PARAM_EYE_02')) !== 0.0 ||
  cvOv.get(idxOv('PARAM_MOUTH_01')) !== 1.0 ||
  cvOv.get(idxOv('PARAM_MOUTH_02')) !== 0.0
) {
  throw new Error('stepOverlaysAndLightGate failed mutex zeroing: ' + JSON.stringify(Array.from(cvOv.entries())));
}

// Case B: active alt mesh (>0.5) still masks PARAM_EYE_01 / PARAM_MOUTH_01 and preserves alt mesh untouched
cvOv.set(idxOv('PARAM_EYE_01'), 0.0);
cvOv.set(idxOv('PARAM_EYE_02'), 1.0);
cvOv.set(idxOv('PARAM_MOUTH_01'), 0.0);
cvOv.set(idxOv('PARAM_MOUTH_02'), 0.934);
stepOverlaysAndLightGate({ cm: cmOv, dt: 0.016, paramMap: stOv.paramMap, overlaySlots: slots });
if (
  cvOv.get(idxOv('PARAM_EYE_01')) !== 0.0 ||
  cvOv.get(idxOv('PARAM_EYE_02')) !== 1.0 ||
  cvOv.get(idxOv('PARAM_MOUTH_01')) !== 0.0 ||
  Math.abs(cvOv.get(idxOv('PARAM_MOUTH_02')) - 0.934) > 1e-4
) {
  throw new Error('stepOverlaysAndLightGate clobbered active alt mesh: ' + JSON.stringify(Array.from(cvOv.entries())));
}

print('DISCRETE_TRANSITION_AND_MUTEX_ZERO_OK');
"""
        res = _run_jsc_module(
            mjs_trans,
            {
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
                "__MCH_PATH__": _js_path_lit("js/motion-choreography.js"),
            },
        )
        self.assertIn("DISCRETE_TRANSITION_AND_MUTEX_ZERO_OK", res.stdout)


class TestTask3DialogueControllerSync(unittest.TestCase):
    """AC08 / R09: DialogueController onAudioStart sync, voice switch, exprOnly, interrupt & legacy stub."""

    def test_19_controller_audio_start_sync_body_hold_applied_state_and_voice_switch(self):
        emap = _load_emotion_map()
        mjs_ctrl = r"""
import { DialogueController } from __CTRL_PATH__;
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(2026);

const events = [];
const stateSnaps = [];
let seg0MidHook = null;

const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan, opts = {}) {
    events.push({ ev: 'preload', segIdx: plan.segmentIndex, motion: plan.motion, emotion: plan.emotion, exprOnly: Boolean(opts.exprOnly) });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan, opts = {}) {
    events.push({
      ev: 'apply',
      segIdx: plan.segmentIndex,
      emotion: plan.emotion,
      flavor: plan.flavor,
      motion: plan.motion,
      expression: plan.expression,
      exprWeight: plan.exprWeight,
      eyeGlowWeight: plan.eyeGlowWeight,
      bodyHeld: Boolean(plan.bodyHeld),
      immediate: Boolean(opts.immediate),
    });
    return Promise.resolve({ motion: plan.motion });
  },
  getOverlayTelemetry() {
    return {
      activeOverlays: [],
      coreParamSnapshot: {
        PARAM_LIGHT: 0, PARAM_EYE_01: 1, PARAM_EYE_02: 0,
        PARAM_MOUTH_01: 1, PARAM_MOUTH_02: 0, PARAM_TEAR_01: 0,
      },
    };
  },
};

let ctrlRef = null;
const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() { events.push({ ev: 'busStop' }); },
  async speakStream(payload, opts = {}) {
    events.push({ ev: 'streamReq', lang: payload.lang });
    // Before onAudioStart: applyDirectorPlan MUST NOT have fired AND getDirectorState must NOT jump ahead to final segment 'excited'
    if (events.some((e) => e.ev === 'apply')) {
      throw new Error('applyDirectorPlan fired BEFORE onAudioStart: ' + JSON.stringify(events));
    }
    const beforeStartState = ctrlRef.getDirectorState();
    if (beforeStartState.activeEmotion === 'excited') {
      throw new Error('_appliedDirectorPlan jumped ahead to final segment before seg 0 onAudioStart: ' + JSON.stringify(beforeStartState));
    }
    events.push({ ev: 'onAudioStartSeg0' });
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    stateSnaps.push({ phase: 'afterSeg0Start', state: ctrlRef.getDirectorState() });
    return { ok: true };
  },
  async synthesizeWav(payload) {
    events.push({ ev: 'prefetchWav', lang: payload.lang, text: payload.text });
    return { audioBuffer: { duration: 0.04, tagLang: payload.lang, tagText: payload.text } };
  },
  async waitForPlaybackEnd() {
    if (typeof seg0MidHook === 'function') {
      const fn = seg0MidHook;
      seg0MidHook = null;
      await fn();
    }
  },
  async playDecodedBuffer(buf, opts = {}) {
    events.push({ ev: 'onAudioStartBuf', lang: buf.tagLang, text: buf.tagText });
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    stateSnaps.push({ phase: 'afterBufStart', state: ctrlRef.getDirectorState() });
    return { aborted: false };
  },
};

const segments = [
  { ja: '一段目の日本語です。', zh: '第一段虚张声势。', emotion: 'proud', lang: 'ja', intensity: 'mid', flavor: 'bluff' },
  { ja: '二段目の日本語です。', zh: '第二段温和苦笑。', emotion: 'proud', lang: 'ja', intensity: 'low', flavor: 'wry' },
  { ja: '三段目の詠唱です！', zh: '第三段爆裂咏唱！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
];

const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments }),
  }),
});
ctrlRef = ctrl;

const legacy8Map = Object.fromEntries(
  ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'].map((k) => [k, emotionMap[k]]),
);
ctrl.setConfig({ emotions: legacy8Map, director_config: emotionMap });

seg0MidHook = async () => {
  await Promise.resolve();
  ctrl.setVoiceLangMode('zh');
  await Promise.resolve();
};

const rA = await ctrl.sendMessage('导演帧同步与中途切语言测试');
if (!rA.ok) throw new Error('Turn A failed: ' + JSON.stringify(rA));

// 1) Preload precedes onAudioStart which precedes apply
const idxPre0 = events.findIndex((e) => e.ev === 'preload');
const idxAud0 = events.findIndex((e) => e.ev === 'onAudioStartSeg0');
const idxApp0 = events.findIndex((e) => e.ev === 'apply');
if (!(idxPre0 >= 0 && idxPre0 < idxAud0 && idxAud0 < idxApp0)) {
  throw new Error('Seg 0 preload -> onAudioStart -> apply ordering broken: ' + JSON.stringify(events));
}

// 2) Live _appliedDirectorPlan tracked seg 0 -> seg 1 -> seg 2 accurately (never jumping to end early)
if (
  stateSnaps.length !== 3 ||
  stateSnaps[0].state.activeEmotion !== 'proud' ||
  stateSnaps[0].state.activeFlavor !== 'bluff' ||
  stateSnaps[1].state.activeEmotion !== 'proud' ||
  stateSnaps[1].state.activeFlavor !== 'wry' ||
  stateSnaps[1].state.bodyHeld !== true ||
  stateSnaps[2].state.activeEmotion !== 'excited' ||
  stateSnaps[2].state.eyeGlowWeight !== 1.0
) {
  throw new Error('Live _appliedDirectorPlan progression mismatch: ' + JSON.stringify(stateSnaps));
}

// 3) Mid-turn setVoiceLangMode('zh') re-prefetched zh WAVs without jittering or re-rolling director plans
const bufPlays = events.filter((e) => e.ev === 'onAudioStartBuf');
if (bufPlays.length !== 2 || !bufPlays.every((b) => b.lang === 'zh')) {
  throw new Error('Mid-turn setVoiceLangMode(zh) did not switch remaining WAVs cleanly: ' + JSON.stringify(bufPlays));
}
const segApplies = events.filter((e) => e.ev === 'apply' && e.emotion !== 'neutral');
if (segApplies.length !== 3 || segApplies[1].bodyHeld !== true || segApplies[2].eyeGlowWeight !== 1.0) {
  throw new Error('Director plans jittered across setVoiceLangMode: ' + JSON.stringify(segApplies));
}

// 4) Final neutral settle occurred
const lastApply = events.filter((e) => e.ev === 'apply').slice(-1)[0];
if (!lastApply || lastApply.emotion !== 'neutral' || lastApply.motion !== '00_Wait_01' || lastApply.eyeGlowWeight !== 0) {
  throw new Error('End-of-turn neutral settle missing: ' + JSON.stringify(lastApply));
}

// 5) Legacy Stage stub compatibility (only applyEmotion/preloadEmotion, no applyDirectorPlan)
const legacyCalls = [];
const legacyStage = {
  preloadEmotion(emo) { legacyCalls.push({ ev: 'preloadEmotion', emo }); return Promise.resolve(); },
  applyEmotion(emo) { legacyCalls.push({ ev: 'applyEmotion', emo }); return Promise.resolve(); },
};
const legacyCtrl = new DialogueController({
  stage: legacyStage,
  audioBus: {
    supportsAudioStartSync: true,
    ensureAudioReady() { return Promise.resolve(true); },
    stop() {},
    async speakStream(_p, opts = {}) { if (opts.onAudioStart) opts.onAudioStart(); return { ok: true }; },
    async waitForPlaybackEnd() {},
  },
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({
      ok: true,
      fallback: false,
      segments: [{ ja: 'テストです。', zh: '测试。', emotion: 'happy', lang: 'ja' }],
    }),
  }),
});
const legRes = await legacyCtrl.sendMessage('旧Stage桩兼容测试');
if (
  !legRes.ok ||
  !legacyCalls.some((c) => c.ev === 'applyEmotion' && c.emo === 'happy') ||
  !legacyCalls.some((c) => c.ev === 'applyEmotion' && c.emo === 'neutral')
) {
  throw new Error('Legacy Stage stub fallback failed: ' + JSON.stringify({ legRes, legacyCalls }));
}

print('CONTROLLER_AUDIO_SYNC_AND_LEGACY_OK');
"""
        res = _run_jsc_module(
            mjs_ctrl,
            {
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("CONTROLLER_AUDIO_SYNC_AND_LEGACY_OK", res.stdout)

    def test_20_controller_expr_only_mode_and_mid_speech_interrupt(self):
        emap = _load_emotion_map()
        mjs_ctrl2 = r"""
import { DialogueController } from __CTRL_PATH__;
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(77);

const events = [];
let hangStreamUntilAbort = false;
let resolveStreamStarted = null;

const fakeStage = {
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan, opts = {}) {
    events.push({ ev: 'preload', motion: plan.motion, exprOnly: Boolean(opts.exprOnly) });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan, opts = {}) {
    events.push({
      ev: 'apply',
      emotion: plan.emotion,
      motion: plan.motion,
      expression: plan.expression,
      exprWeight: plan.exprWeight,
      eyeGlowWeight: plan.eyeGlowWeight,
      bodyHeld: Boolean(plan.bodyHeld),
      immediate: Boolean(opts.immediate),
    });
    return Promise.resolve({ motion: plan.motion });
  },
};

const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() { events.push({ ev: 'busStop' }); },
  async speakStream(_payload, opts = {}) {
    if (hangStreamUntilAbort) {
      events.push({ ev: 'onAudioStartHang' });
      if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
      if (typeof resolveStreamStarted === 'function') {
        const fn = resolveStreamStarted;
        resolveStreamStarted = null;
        fn();
      }
      return await new Promise((_res, reject) => {
        const abortErr = () => {
          const err = new Error('Aborted');
          err.name = 'AbortError';
          reject(err);
        };
        if (opts.signal?.aborted) {
          abortErr();
          return;
        }
        opts.signal?.addEventListener('abort', abortErr, { once: true });
      });
    }
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { ok: true };
  },
  async synthesizeWav(payload) {
    return { audioBuffer: { duration: 0.03, lang: payload.lang } };
  },
  async waitForPlaybackEnd() {},
  async playDecodedBuffer(_buf, opts = {}) {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { aborted: false };
  },
};

const highSegs = [
  { ja: 'むぅ……ひどいです！', zh: '唔……太过分了！', emotion: 'angry', lang: 'ja', intensity: 'mid', flavor: 'sulk' },
  { ja: '我が爆裂魔法を見るがいい！', zh: '见证吾之爆裂魔法吧！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
];

const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: highSegs }),
  }),
});
ctrl.setConfig({ emotions: {}, director_config: emotionMap });

// (A) setExprOnlyMode(true) clamps live state immediately & locks every segment to 00_Wait_01 while keeping expressions & weights
ctrl.setExprOnlyMode(true);
const immediateExprState = ctrl.getDirectorState();
if (immediateExprState.activeBodyMotion !== '00_Wait_01' || immediateExprState.exprOnlyMode !== true) {
  throw new Error('setExprOnlyMode(true) did not clamp director state immediately: ' + JSON.stringify(immediateExprState));
}

const rExpr = await ctrl.sendMessage('测试仅切表情兜底');
if (!rExpr.ok) throw new Error('exprOnly turn failed: ' + JSON.stringify(rExpr));
const exprApplies = events.filter((e) => e.ev === 'apply' && e.emotion !== 'neutral');
if (
  exprApplies.length !== 2 ||
  !exprApplies.every((p) => p.motion === '00_Wait_01' && p.bodyHeld === true) ||
  !exprApplies[0].expression ||
  !(exprApplies[0].exprWeight > 0) ||
  exprApplies[1].eyeGlowWeight !== 1.0
) {
  throw new Error('exprOnlyMode failed to lock 00_Wait_01 or preserve expressions/weights: ' + JSON.stringify(exprApplies));
}

// (B) Mid-speech interrupt() bumps turnId, aborts active stream, resets director & settles neutral immediately
ctrl.setExprOnlyMode(false);
events.length = 0;
hangStreamUntilAbort = true;
const streamReady = new Promise((resolve) => {
  resolveStreamStarted = resolve;
});
const prevTurnId = ctrl.getState().turnId;
const pHang = ctrl.sendMessage('测试播音中途打断');
await streamReady;
if (!events.some((e) => e.ev === 'onAudioStartHang')) {
  throw new Error('Active stream did not reach onAudioStart before interrupt()');
}

ctrl.interrupt();
const rInt = await pHang;
hangStreamUntilAbort = false;

if (rInt?.ok !== false || !(ctrl.getState().turnId > prevTurnId) || ctrl.getState().state !== 'idle') {
  throw new Error('interrupt() did not abort turn, bump turnId, and return to idle: ' + JSON.stringify({ rInt, st: ctrl.getState() }));
}
const immNeutral = events.find((e) => e.ev === 'apply' && e.emotion === 'neutral' && e.immediate === true);
if (!immNeutral || immNeutral.motion !== '00_Wait_01') {
  throw new Error('interrupt() did not trigger immediate neutral reset on stage: ' + JSON.stringify(events));
}
const afterIntDir = ctrl.getDirectorState();
if (afterIntDir.activeBodyMotion !== '00_Wait_01' || afterIntDir.activeEmotion !== 'neutral') {
  throw new Error('interrupt() did not reset director state to neutral/00_Wait_01: ' + JSON.stringify(afterIntDir));
}

// (C) resolveExprOnlyFallback zero-PRNG side-effect, tiered weights & setExprOnlyMode(true/false) + clearAppliedDirectorPlan()
const dPrngA = new ChoreographyDirector({ emotionMap });
const dPrngB = new ChoreographyDirector({ emotionMap });
dPrngA.setSeed(42);
dPrngB.setSeed(42);
const fbLow = dPrngA.resolveExprOnlyFallback('angry', 'low', 'sulk');
const fbMid = dPrngA.resolveExprOnlyFallback('angry', 'mid', 'sulk');
const fbHigh = dPrngA.resolveExprOnlyFallback('angry', 'high', 'sulk');
const fbAngryWry = dPrngA.resolveExprOnlyFallback('angry', 'mid', 'wry');
if (
  fbLow.expression !== '20_Expression_Anger_01' || !(fbLow.exprWeight >= 0.60 && fbLow.exprWeight <= 0.85) ||
  fbMid.expression !== '20_Expression_Anger_01' || !(fbMid.exprWeight >= 0.85 && fbMid.exprWeight <= 1.00) ||
  fbHigh.expression !== '20_Expression_Anger_01' || Math.abs(fbHigh.exprWeight - 1.0) > 1e-6 ||
  fbAngryWry.expression === '20_Expression_Smile_01' || fbAngryWry.expression === '20_Expression_Puzzle_02' ||
  !(fbAngryWry.exprWeight >= 0.85 && fbAngryWry.exprWeight <= 1.00)
) {
  throw new Error('resolveExprOnlyFallback violated tiered weights or anti-smile guard: ' + JSON.stringify({ fbLow, fbMid, fbHigh, fbAngryWry }));
}
const drawAfterFallbackA = dPrngA.planTurn([{ emotion: 'proud', intensity: 'mid', flavor: 'bluff' }]);
const drawRefB = dPrngB.planTurn([{ emotion: 'proud', intensity: 'mid', flavor: 'bluff' }]);
if (JSON.stringify(drawAfterFallbackA) !== JSON.stringify(drawRefB)) {
  throw new Error('resolveExprOnlyFallback mutated PRNG stream!');
}

// Preview sulk (native face expression: null), then toggle setExprOnlyMode(true) -> fills fallback expression & weight; toggle false -> clears stale flags
ctrl.setDirectorSeed(7);
await ctrl.previewDirectorPlan({ emotion: 'angry', intensity: 'mid', flavor: 'sulk' }, { apply: true, commit: true });
ctrl.setExprOnlyMode(true);
const stLocked = ctrl.getDirectorState();
if (
  stLocked.activeBodyMotion !== '00_Wait_01' ||
  stLocked.bodyHeld !== true ||
  stLocked.exprOnlyMode !== true ||
  stLocked.activeExpression !== '20_Expression_Anger_01' ||
  !(stLocked.exprWeight >= 0.85 && stLocked.exprWeight <= 1.00)
) {
  throw new Error('setExprOnlyMode(true) on sulk failed to populate fallback expression/weight: ' + JSON.stringify(stLocked));
}
ctrl.setExprOnlyMode(false);
const stUnlocked = ctrl.getDirectorState();
if (
  stUnlocked.exprOnlyMode !== false ||
  stUnlocked.bodyHeld !== false ||
  stUnlocked.appliedPlan?.exprOnly === true
) {
  throw new Error('setExprOnlyMode(false) left stale exprOnly/bodyHeld flags: ' + JSON.stringify(stUnlocked));
}

// clearAppliedDirectorPlan() clears ghost red-eye plan while preserving cross-turn recentMotions
await ctrl.previewDirectorPlan({ emotion: 'angry', intensity: 'high', flavor: 'fierce' }, { apply: true, commit: true });
const recentBeforeClear = ctrl.getDirectorState().recentMotions.slice();
ctrl.clearAppliedDirectorPlan();
const stCleared = ctrl.getDirectorState();
if (
  stCleared.appliedPlan !== null ||
  stCleared.eyeGlow !== false ||
  stCleared.eyeGlowWeight !== 0 ||
  JSON.stringify(stCleared.recentMotions) !== JSON.stringify(recentBeforeClear)
) {
  throw new Error('clearAppliedDirectorPlan() left ghost state or wiped recentMotions: ' + JSON.stringify(stCleared));
}

print('CONTROLLER_EXPRONLY_AND_INTERRUPT_OK');
"""
        res = _run_jsc_module(
            mjs_ctrl2,
            {
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("CONTROLLER_EXPRONLY_AND_INTERRUPT_OK", res.stdout)

    def test_23_dynamic_expr_only_toggle_chat_mid_speech_and_lab_second_red_eye(self):
        emap = _load_emotion_map()
        mjs_dyn = r"""
import { DialogueController } from __CTRL_PATH__;
import { ChoreographyDirector } from __DIR_PATH__;

const emotionMap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap });
director.setSeed(7);

const stageEvents = [];
const subtitleEvents = [];
let midSeg0Hook = null;

const fakeStage = {
  playingMotion: { name: '00_Wait_01' },
  setEmotionMap() {},
  setAnticipationActive() {},
  preloadDirectorPlan(plan, opts = {}) {
    stageEvents.push({
      ev: 'preload',
      segIdx: plan.segmentIndex,
      motion: plan.motion,
      exprOnly: Boolean(opts.exprOnly),
    });
    return Promise.resolve(true);
  },
  applyDirectorPlan(plan, opts = {}) {
    this.playingMotion = { name: plan.motion };
    stageEvents.push({
      ev: 'apply',
      segIdx: plan.segmentIndex,
      emotion: plan.emotion,
      flavor: plan.flavor,
      motion: plan.motion,
      expression: plan.expression,
      exprWeight: plan.exprWeight,
      eyeGlow: Boolean(plan.eyeGlow),
      eyeGlowWeight: plan.eyeGlowWeight,
      bodyHeld: Boolean(plan.bodyHeld),
      exprOnly: Boolean(opts.exprOnly),
    });
    return Promise.resolve({ motion: plan.motion });
  },
};

const fakeBus = {
  supportsAudioStartSync: true,
  ensureAudioReady() { return Promise.resolve(true); },
  stop() {},
  async speakStream(_payload, opts = {}) {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { ok: true };
  },
  async synthesizeWav(payload) {
    return { audioBuffer: { duration: 0.03, lang: payload.lang } };
  },
  async waitForPlaybackEnd() {
    if (typeof midSeg0Hook === 'function') {
      const fn = midSeg0Hook;
      midSeg0Hook = null;
      await fn();
    }
  },
  async playDecodedBuffer(_buf, opts = {}) {
    if (typeof opts.onAudioStart === 'function') opts.onAudioStart();
    return { aborted: false };
  },
};

const turnSegs = [
  { ja: 'むぅ……ひどいです！', zh: '唔……太过分了！', emotion: 'angry', lang: 'ja', intensity: 'mid', flavor: 'sulk' },
  { ja: '我が爆裂魔法を見るがいい！', zh: '见证吾之爆裂魔法吧！', emotion: 'excited', lang: 'ja', intensity: 'high', flavor: 'chant' },
];

const ctrl = new DialogueController({
  stage: fakeStage,
  audioBus: fakeBus,
  director,
  onSubtitleChange: (sub) => { subtitleEvents.push({ ...sub }); },
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, fallback: false, turn_count: 1, segments: turnSegs }),
  }),
});
ctrl.setConfig({ emotions: {}, director_config: emotionMap });

// (A) Chat mid-speech dynamic ON -> OFF toggle during seg 0 (sulk: 00_Anger_02)
midSeg0Hook = async () => {
  await Promise.resolve();
  const rngBefore = director._rng.getState();
  const subBefore = ctrl.getCurrentSubtitle();
  if (subBefore.motion !== '00_Anger_02' || subBefore.bodyHeld !== false) {
    throw new Error('Expected seg 0 initial full-body 00_Anger_02: ' + JSON.stringify(subBefore));
  }

  // Toggle ON mid-speech -> live stage update, subtitle badge update, next seg preload sync, ZERO PRNG change
  const evIdxBeforeOn = stageEvents.length;
  ctrl.setExprOnlyMode(true);
  await Promise.resolve();
  const onApplies = stageEvents.slice(evIdxBeforeOn).filter((e) => e.ev === 'apply');
  const onPreloads = stageEvents.slice(evIdxBeforeOn).filter((e) => e.ev === 'preload');
  const subOn = ctrl.getCurrentSubtitle();
  if (
    onApplies.length !== 1 ||
    onApplies[0].motion !== '00_Wait_01' ||
    onApplies[0].bodyHeld !== true ||
    onApplies[0].exprOnly !== true ||
    onApplies[0].expression !== '20_Expression_Anger_01' ||
    !(onApplies[0].exprWeight > 0)
  ) {
    throw new Error('Mid-speech setExprOnlyMode(true) failed to live-drive stage: ' + JSON.stringify(onApplies));
  }
  if (!subOn.visible || subOn.bodyHeld !== true || subOn.motion !== '00_Wait_01' || subOn.expression !== '20_Expression_Anger_01') {
    throw new Error('Mid-speech setExprOnlyMode(true) failed to refresh subtitle badge: ' + JSON.stringify(subOn));
  }
  if (!onPreloads.some((p) => p.segIdx === 1 && p.motion === '00_Wait_01' && p.exprOnly === true)) {
    throw new Error('Mid-speech setExprOnlyMode(true) failed to sync next segment preload: ' + JSON.stringify(onPreloads));
  }
  if (director._rng.getState() !== rngBefore) {
    throw new Error('Mid-speech setExprOnlyMode(true) mutated PRNG state!');
  }

  // Toggle OFF mid-speech -> restores full-body 00_Anger_02, native face null, subtitle bodyHeld=false, next seg full-body preload
  const evIdxBeforeOff = stageEvents.length;
  ctrl.setExprOnlyMode(false);
  await Promise.resolve();
  const offApplies = stageEvents.slice(evIdxBeforeOff).filter((e) => e.ev === 'apply');
  const offPreloads = stageEvents.slice(evIdxBeforeOff).filter((e) => e.ev === 'preload');
  const subOff = ctrl.getCurrentSubtitle();
  if (
    offApplies.length !== 1 ||
    offApplies[0].motion !== '00_Anger_02' ||
    offApplies[0].bodyHeld !== false ||
    offApplies[0].exprOnly !== false ||
    offApplies[0].expression !== null
  ) {
    throw new Error('Mid-speech setExprOnlyMode(false) failed to restore stage motion/face: ' + JSON.stringify(offApplies));
  }
  if (!subOff.visible || subOff.bodyHeld !== false || subOff.motion !== '00_Anger_02' || subOff.expression !== null) {
    throw new Error('Mid-speech setExprOnlyMode(false) failed to restore subtitle badge: ' + JSON.stringify(subOff));
  }
  if (!offPreloads.some((p) => p.segIdx === 1 && p.motion !== '00_Wait_01' && p.exprOnly === false)) {
    throw new Error('Mid-speech setExprOnlyMode(false) failed to restore next seg preload: ' + JSON.stringify(offPreloads));
  }
  if (director._rng.getState() !== rngBefore) {
    throw new Error('Mid-speech setExprOnlyMode(false) mutated PRNG state!');
  }
};

const resA = await ctrl.sendMessage('测试播报中途动态开关仅切表情');
if (!resA.ok) throw new Error('Turn A failed: ' + JSON.stringify(resA));

// (B) Turn started with exprOnlyMode=true, then toggled OFF mid-seg-0 -> BOTH seg 0 AND seg 1 restore full-body motions!
stageEvents.length = 0;
director.setSeed(7);
ctrl.setExprOnlyMode(true);
midSeg0Hook = async () => {
  await Promise.resolve();
  ctrl.setExprOnlyMode(false);
  await Promise.resolve();
};
const resB = await ctrl.sendMessage('测试开局仅切表情后中途恢复全身动作');
if (!resB.ok) throw new Error('Turn B failed: ' + JSON.stringify(resB));
const turnBApplies = stageEvents.filter((e) => e.ev === 'apply' && e.emotion !== 'neutral');
if (
  turnBApplies.length !== 3 ||
  turnBApplies[0].motion !== '00_Wait_01' ||
  turnBApplies[1].motion !== '00_Anger_02' ||
  (turnBApplies[2].motion !== '00_Skill_01' && turnBApplies[2].motion !== '00_Excite_01') ||
  turnBApplies[2].eyeGlowWeight !== 1.0
) {
  throw new Error('Start-ON -> mid-turn-OFF did not restore full-body on seg 0 & seg 1: ' + JSON.stringify(turnBApplies));
}

// (C) Lab preview 2nd red-eye segment (segmentIndex=1, turnRedEyeCount=2) dynamic ON/OFF toggle:
//     live stage update, ZERO PRNG mutation, exact drawn expression & 2nd red-eye preserved!
stageEvents.length = 0;
ctrl.setDirectorSeed(42);
ctrl.setExprOnlyMode(false);
const lab0 = await ctrl.previewDirectorPlan(
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 0 },
  { apply: true, commit: true },
);
const lab1 = await ctrl.previewDirectorPlan(
  { emotion: 'excited', intensity: 'high', flavor: 'chant', segmentIndex: 1 },
  { apply: true, commit: true },
);
if (
  !lab0.plan.eyeGlow || lab0.plan.eyeGlowWeight !== 1.0 ||
  !lab1.plan.eyeGlow || lab1.plan.eyeGlowWeight !== 1.0 ||
  ctrl.getDirectorState().turnRedEyeCount !== 2 ||
  lab1.plan.motion === '00_Wait_01'
) {
  throw new Error('Lab 2nd red-eye setup failed: ' + JSON.stringify({ lab0, lab1, st: ctrl.getDirectorState() }));
}

const origMotion = lab1.plan.motion;
const origExpr = lab1.plan.expression;
const origExprW = lab1.plan.exprWeight;
const labRngBefore = director._rng.getState();

stageEvents.length = 0;
ctrl.setExprOnlyMode(true);
await Promise.resolve();
const labOnState = ctrl.getDirectorState();
const labOnApplies = stageEvents.filter((e) => e.ev === 'apply');
if (
  labOnApplies.length !== 1 ||
  labOnApplies[0].motion !== '00_Wait_01' ||
  labOnApplies[0].bodyHeld !== true ||
  labOnApplies[0].eyeGlow !== true ||
  labOnApplies[0].eyeGlowWeight !== 1.0 ||
  labOnState.eyeGlowWeight !== 1.0 ||
  labOnState.turnRedEyeCount !== 2 ||
  director._rng.getState() !== labRngBefore ||
  (origExpr !== null && (labOnState.activeExpression !== origExpr || labOnState.exprWeight !== origExprW))
) {
  throw new Error('Lab 2nd red-eye toggle ON corrupted red-eye/PRNG/expression: ' + JSON.stringify({ labOnApplies, labOnState }));
}

stageEvents.length = 0;
ctrl.setExprOnlyMode(false);
await Promise.resolve();
const labOffState = ctrl.getDirectorState();
const labOffApplies = stageEvents.filter((e) => e.ev === 'apply');
if (
  labOffApplies.length !== 1 ||
  labOffApplies[0].motion !== origMotion ||
  labOffApplies[0].bodyHeld !== false ||
  labOffApplies[0].eyeGlow !== true ||
  labOffApplies[0].eyeGlowWeight !== 1.0 ||
  labOffApplies[0].expression !== origExpr ||
  labOffApplies[0].exprWeight !== origExprW ||
  labOffState.activeBodyMotion !== origMotion ||
  labOffState.eyeGlowWeight !== 1.0 ||
  director._rng.getState() !== labRngBefore
) {
  throw new Error('Lab 2nd red-eye toggle OFF failed lossless restore: ' + JSON.stringify({ labOffApplies, labOffState }));
}

// (D) Lab preview started while exprOnlyMode=true still stores raw full-body plan so toggling OFF restores full body
ctrl.setExprOnlyMode(true);
const labStartOn = await ctrl.previewDirectorPlan(
  { emotion: 'angry', intensity: 'mid', flavor: 'sulk', segmentIndex: 0 },
  { apply: true, commit: true },
);
if (labStartOn.plan.motion !== '00_Wait_01' || labStartOn.plan.expression !== '20_Expression_Anger_01') {
  throw new Error('Lab preview while exprOnly=true did not project Wait_01 + fallback: ' + JSON.stringify(labStartOn));
}
const rngBeforeUnlock = director._rng.getState();
ctrl.setExprOnlyMode(false);
await Promise.resolve();
const unlockedFromOn = ctrl.getDirectorState();
if (
  unlockedFromOn.activeBodyMotion !== '00_Anger_02' ||
  unlockedFromOn.activeExpression !== null ||
  director._rng.getState() !== rngBeforeUnlock
) {
  throw new Error('Toggling OFF after lab preview started ON did not restore 00_Anger_02: ' + JSON.stringify(unlockedFromOn));
}

// Explicit spec.exprOnly === true hard-lock stays exprOnly even when controller exprOnlyMode is false
const hardForced = await ctrl.previewDirectorPlan(
  { emotion: 'angry', intensity: 'mid', flavor: 'sulk', exprOnly: true, segmentIndex: 0 },
  { apply: true, commit: false },
);
if (hardForced.plan.motion !== '00_Wait_01' || hardForced.plan.exprOnly !== true) {
  throw new Error('Explicit spec.exprOnly===true was not honored: ' + JSON.stringify(hardForced));
}

print('DYNAMIC_EXPRONLY_CHAT_AND_LAB_OK');
"""
        res = _run_jsc_module(
            mjs_dyn,
            {
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("DYNAMIC_EXPRONLY_CHAT_AND_LAB_OK", res.stdout)


class TestTask3FrontendStaticSecurityAndHooks(unittest.TestCase):
    """AC09 / R10-R11: zero unsafe HTML sinks, DOM ID closure, CSS braces & 37 studio hooks."""

    def test_21_frontend_zero_unsafe_html_sinks_dom_ids_and_css_braces(self):
        studio = pathlib.Path(STUDIO_DIR)
        html = (studio / "index.html").read_text(encoding="utf-8")
        css = (studio / "style.css").read_text(encoding="utf-8")

        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced curly braces in style.css")

        dangerous_dom_re = re.compile(
            r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b"
        )
        fe_files = [studio / "index.html", *sorted((studio / "js").glob("*.js"))]
        self.assertGreaterEqual(len(fe_files), 8)
        for fe_path in fe_files:
            content = fe_path.read_text(encoding="utf-8")
            m = dangerous_dom_re.search(content)
            self.assertIsNone(m, f"Forbidden dangerous HTML sink {m.group(0) if m else ''} in {fe_path}")

        defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
        used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
        missing_ids = sorted(used_ids - defined_ids)
        self.assertEqual(missing_ids, [], f"DOM IDs referenced via $() but missing in index.html: {missing_ids}")

        for req_id in ("chkExprOnly", "overlayPill", "subtitleEmotionBadge", "labModePanel"):
            self.assertIn(req_id, defined_ids, f"Missing required HUD/Lab DOM element #{req_id}")

    def test_22_window_megumin_studio_all_37_hooks_contract(self):
        html = (pathlib.Path(STUDIO_DIR) / "index.html").read_text(encoding="utf-8")

        core_26_hooks = (
            "getModelInfo",
            "getLastLipSync",
            "getMouthParams",
            "getAudioState",
            "setLipSyncMode",
            "setFraming",
            "playDemoSample",
            "triggerSynthStream",
            "triggerSynthFull",
            "stopAudio",
            "playMotion",
            "toggleExpression",
            "sendChatMessage",
            "interruptDialogue",
            "getChatState",
            "getDialogueHistory",
            "getCurrentSubtitle",
            "setStudioMode",
            "applyEmotion",
            "setVoiceLangMode",
            "getVoiceLangMode",
            "getMemoryProfile",
            "clearDialogueHistory",
            "getDirectorState",
            "previewDirectorPlan",
            "setDirectorSeed",
        )
        extra_11_live_hooks = (
            "setAudioOutputDriver",
            "retryBlockedAudio",
            "getMotionLabState",
            "setMotionTemplate",
            "setPhysicsPreset",
            "setMotionLabTuning",
            "triggerIdleMicroAction",
            "triggerPhysicsDemo",
            "getPhysicsTelemetry",
            "runMotionRehearsal",
            "stopMotionRehearsal",
        )
        all_37_hooks = core_26_hooks + extra_11_live_hooks
        self.assertEqual(len(core_26_hooks), 26)
        self.assertEqual(len(all_37_hooks), 37)

        m_block = re.search(
            r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\};",
            html,
        )
        self.assertIsNotNone(m_block, "Missing window.__MEGUMIN_STUDIO__ definition in index.html")
        assert m_block is not None
        studio_obj_src = m_block.group(1)

        missing_hooks = [
            hook
            for hook in all_37_hooks
            if not re.search(rf"\b{re.escape(hook)}\s*(?::|\(|,|\n|\}})", studio_obj_src)
        ]
        self.assertEqual(
            missing_hooks,
            [],
            f"Missing window.__MEGUMIN_STUDIO__ hooks: {missing_hooks}",
        )

    def test_26_low_latency_defaults_v2_storage_migration_and_payload_interval(self):
        html = (pathlib.Path(STUDIO_DIR) / "index.html").read_text(encoding="utf-8")

        # 1) AUDIO_DRIVER_STORAGE_KEY v2 migration & default 'auto'
        self.assertIn("const AUDIO_DRIVER_STORAGE_KEY = 'megumin_audio_driver_v2';", html)
        self.assertNotIn("megumin_audio_driver_v1", html)
        m_load = re.search(
            r"function loadInitialAudioDriver\(\)\s*\{[\s\S]*?\n\}",
            html,
        )
        self.assertIsNotNone(m_load, "Missing loadInitialAudioDriver() in index.html")
        assert m_load is not None
        self.assertIn("return 'auto';", m_load.group(0))

        # 2) #btnAudioDriver initial HTML has NO gold class and displays fast streaming text
        m_btn = re.search(r"<button\b[^>]*\bid=\"btnAudioDriver\"[^>]*>([^<]*)</button>", html)
        self.assertIsNotNone(m_btn, "Missing #btnAudioDriver button in index.html")
        assert m_btn is not None
        btn_tag = m_btn.group(0)
        btn_text = m_btn.group(1).strip()
        m_cls = re.search(r'\bclass="([^"]*)"', btn_tag)
        self.assertIsNotNone(m_cls)
        assert m_cls is not None
        self.assertNotIn("gold", m_cls.group(1).split())
        self.assertEqual(btn_text, "⚡ 通道: 极速流式")

        # 3) #streamInterval selects 0.32 by default (and not 0.5)
        m_sel = re.search(r'<select\s+id="streamInterval"[^>]*>([\s\S]*?)</select>', html)
        self.assertIsNotNone(m_sel, "Missing #streamInterval select in index.html")
        assert m_sel is not None
        sel_body = m_sel.group(1)
        self.assertRegex(sel_body, r'<option\s+value="0\.32"\s+selected\s*>')
        self.assertNotRegex(sel_body, r'<option\s+value="0\.5"\s+selected\s*>')

        # 4) handleExprOnlyToggle unified through dialogueController.setExprOnlyMode without re-running previewDirectorPlanUI
        m_toggle = re.search(
            r"function handleExprOnlyToggle\(enabled\)\s*\{[\s\S]*?\n\}",
            html,
        )
        self.assertIsNotNone(m_toggle, "Missing handleExprOnlyToggle in index.html")
        assert m_toggle is not None
        toggle_src = m_toggle.group(0)
        self.assertIn("dialogueController.setExprOnlyMode(next)", toggle_src)
        self.assertIn("refreshOverlayPillFromStage()", toggle_src)
        self.assertIn("refreshDirectorReadout()", toggle_src)
        self.assertNotIn("previewDirectorPlanUI", toggle_src)

        # 5) updateChatStatusLine shows preparing-voice state before audio starts playing
        m_status = re.search(
            r"function updateChatStatusLine\(chatSt\)\s*\{[\s\S]*?\n\}",
            html,
        )
        self.assertIsNotNone(m_status, "Missing updateChatStatusLine in index.html")
        assert m_status is not None
        status_src = m_status.group(0)
        self.assertIn("isSpeaking", status_src)
        self.assertIn("凝聚", status_src)
        self.assertIn("正在播报", status_src)

        # 6) Behavioral verification in bare jsc -m: v2 storage ignores stale v1 'html5' + buildBilingualTtsPayload default 0.32
        mjs_b1 = r"""
import { buildBilingualTtsPayload } from __CTRL_PATH__;

// buildBilingualTtsPayload defaults to 0.32 when omitted/empty/null and respects explicit caller values
const pDefault = buildBilingualTtsPayload({}, { text: 'テスト', lang: 'ja' });
const pNull = buildBilingualTtsPayload({ streaming_interval: null }, { text: 'テスト', lang: 'ja' });
const pEmpty = buildBilingualTtsPayload({ streaming_interval: '' }, { text: '测试', lang: 'zh' });
const pExplicit05 = buildBilingualTtsPayload({ streaming_interval: 0.5 }, { text: 'テスト', lang: 'ja' });
const pExplicitStr = buildBilingualTtsPayload({ streaming_interval: '0.8' }, { text: '测试', lang: 'zh' });
if (
  Math.abs(pDefault.streaming_interval - 0.32) > 1e-9 ||
  Math.abs(pNull.streaming_interval - 0.32) > 1e-9 ||
  Math.abs(pEmpty.streaming_interval - 0.32) > 1e-9 ||
  Math.abs(pExplicit05.streaming_interval - 0.5) > 1e-9 ||
  Math.abs(pExplicitStr.streaming_interval - 0.8) > 1e-9
) {
  throw new Error('buildBilingualTtsPayload streaming_interval mismatch: ' + JSON.stringify({
    pDefault, pNull, pEmpty, pExplicit05, pExplicitStr,
  }));
}

// Simulate v2 storage migration: stale megumin_audio_driver_v1='html5' is retired, defaults to 'auto'
const store = new Map([['megumin_audio_driver_v1', 'html5']]);
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => { store.set(k, String(v)); },
};
const AUDIO_DRIVER_STORAGE_KEY = 'megumin_audio_driver_v2';
__LOAD_DRIVER_FN__
if (loadInitialAudioDriver() !== 'auto') {
  throw new Error('Expected v2 migration to retire stale v1 html5 and default to auto');
}
globalThis.localStorage.setItem(AUDIO_DRIVER_STORAGE_KEY, 'html5');
if (loadInitialAudioDriver() !== 'html5') {
  throw new Error('Expected v2 explicit html5 persistence to be honored');
}
globalThis.localStorage.setItem(AUDIO_DRIVER_STORAGE_KEY, 'auto');
if (loadInitialAudioDriver() !== 'auto') {
  throw new Error('Expected v2 explicit auto persistence to be honored');
}

print('LOW_LATENCY_DEFAULTS_AND_V2_MIGRATION_OK');
"""
        res = _run_jsc_module(
            mjs_b1,
            {
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__LOAD_DRIVER_FN__": m_load.group(0),
            },
        )
        self.assertIn("LOW_LATENCY_DEFAULTS_AND_V2_MIGRATION_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
