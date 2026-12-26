"""Pure-stdlib offline test matrix for Task 4 (00_Skill_02 exhausted, 13 flavors & audio dynamics).

100% Python standard library (compatible with both Python 3.12 and 3.14).
All fake credentials are built dynamically, all SQLite/env tests run inside
isolated `tempfile.TemporaryDirectory()` sandboxes without reading `.env` or
touching production `Megumin_Live2D_Studio/data/memory.sqlite3`, and all
frontend DSP/director/controller/stage assertions execute in bare headless
macOS `jsc -m` without DOM globals.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import importlib.util
import json
import os
import pathlib
import py_compile
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import wave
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

EXPECTED_40_STUDIO_HOOKS = (
    "getModelInfo",
    "getLastLipSync",
    "getMouthParams",
    "getAudioState",
    "setAudioOutputDriver",
    "retryBlockedAudio",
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
    "getMotionLabState",
    "setMotionTemplate",
    "setPhysicsPreset",
    "setMotionLabTuning",
    "triggerIdleMicroAction",
    "triggerPhysicsDemo",
    "getPhysicsTelemetry",
    "runMotionRehearsal",
    "stopMotionRehearsal",
    "getDirectorState",
    "previewDirectorPlan",
    "setDirectorSeed",
    "getAudioDynamicsState",
    "setDynamicAudioEnabled",
    "setMasterVolume",
)

READONLY_39_ANCHORS = {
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
    "models/qwen3_tts_megumin_ep4_8bit/config.json": "f3c6fda88873ef256288f631ef28c71267b9f32ff3d74aa73a14c9ac4ac697be",
    "viewer/serve.py": "de36caed9f0b2ede2ef9b4857ca8718b1d8a22198710baa2153d782fdf544fd7",
}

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
    "見るがいいです",
    "味わうがいいです",
)


def _js_path_lit(rel_path: str) -> str:
    return json.dumps(str((pathlib.Path(STUDIO_DIR) / rel_path).resolve()))


def _run_jsc_module(mjs_template: str, replacements: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    src = mjs_template
    if replacements:
        for placeholder, val in replacements.items():
            src = src.replace(placeholder, val)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
        tf.write(src)
        tf.flush()
        proc = subprocess.run([JSC_BIN, "-m", tf.name], text=True, capture_output=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(
            f"jsc -m exited with {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def _load_emotion_map() -> dict:
    return json.loads(
        (pathlib.Path(STUDIO_DIR) / "config/emotion_map.json").read_text(encoding="utf-8")
    )


def _make_fake_sk(tag: str) -> str:
    return "sk" + "-" + tag + "X" * 16


class TestTask4BoundariesStdlibAndSecurity(unittest.TestCase):
    """AC01 / R01, R02: boundaries, 39 readonly anchors, stdlib AST, 8 bare jsc ESMs & 404 whitelist."""

    def test_01_stdlib_only_ast_workspace_boundaries_and_39_readonly_anchors(self):
        root = pathlib.Path(WORKSPACE_DIR)
        studio = pathlib.Path(STUDIO_DIR)

        self.assertFalse((studio / ".git").exists(), "Forbidden nested .git inside Studio")
        if (root / ".git").exists():
            self.assertTrue((root / ".gitignore").is_file(), "Root .git requires .gitignore")
            gitignore_lines = {ln.strip() for ln in (root / ".gitignore").read_text(encoding="utf-8").splitlines()}
            for protected_pat in (".env", "classified/", "Megumin_Live2D_Studio/data/backups/", "Megumin_Live2D_Studio/data/*.sqlite3"):
                self.assertIn(protected_pat, gitignore_lines, f".gitignore missing required guard: {protected_pat}")
        self.assertFalse((root / "data").exists(), "Forbidden root data/ outside STUDIO_DIR")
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
            "librosa",
            "soundtouch",
        )
        for pkg in banned_pkgs:
            self.assertIsNone(importlib.util.find_spec(pkg), f"Forbidden 3rd-party package: {pkg}")

        self.assertEqual(len(READONLY_39_ANCHORS), 39)
        for rel, exp_sha in READONLY_39_ANCHORS.items():
            p = root / rel
            self.assertTrue(p.is_file(), f"Missing readonly anchor: {rel}")
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), exp_sha, f"Modified anchor: {rel}")

        py_files = [p for p in sorted(studio.rglob("*.py")) if "__pycache__" not in p.parts]
        self.assertGreaterEqual(len(py_files), 12)
        local_allow = {
            "Megumin_Live2D_Studio",
            "server",
            "llm_client",
            "memory_store",
            "rag_retriever",
            "build_knowledge",
        } | {p.stem for p in (studio / "tests").glob("*.py")}
        stdlib = sys.stdlib_module_names

        for py_path in py_files:
            py_compile.compile(str(py_path), doraise=True)
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    mods = [node.module.split(".")[0]]
                else:
                    continue
                for m in mods:
                    self.assertTrue(
                        m in stdlib or m in local_allow,
                        f"Forbidden non-stdlib import {m!r} in {py_path}",
                    )

        env_ex = (studio / ".env.example").read_text(encoding="utf-8")
        self.assertIsNotNone(re.search(r"^DEEPSEEK_API_KEY=\s*$", env_ex, flags=re.M))
        sk_re = re.compile(r"\bsk" + r"-[A-Za-z0-9._-]{16,}\b")
        for p in studio.rglob("*"):
            if p.name == ".env" or "__pycache__" in p.parts:
                continue
            if p.is_file() and p.suffix in {".py", ".js", ".json", ".html", ".css", ".txt", ".example"}:
                cleaned = p.read_text(encoding="utf-8", errors="ignore").replace("sk-" + "your-api-key-here", "")
                self.assertIsNone(sk_re.search(cleaned), f"Hardcoded secret-like token in {p}")

    def test_02_all_8_frontend_esm_bare_jsc_load_and_headless_instantiation(self):
        self.assertTrue(os.path.isfile(JSC_BIN), f"Missing macOS jsc binary: {JSC_BIN}")
        js_dir = pathlib.Path(STUDIO_DIR) / "js"
        present = tuple(sorted(p.name for p in js_dir.glob("*.js")))
        self.assertEqual(present, EXPECTED_8_JS_MODULES)

        for fname in EXPECTED_8_JS_MODULES:
            proc = subprocess.run(
                [JSC_BIN, "-m", str((js_dir / fname).resolve())],
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Bare jsc -m failed on js/{fname}:\n{proc.stdout}\n{proc.stderr}",
            )

        mjs = r"""
import * as AD from __AD_PATH__;
import { ChoreographyDirector } from __DIR_PATH__;
import { DialogueController } from __CTRL_PATH__;
import { MeguminIdleChoreographer } from __MCH_PATH__;
import { MeguminLive2DStage } from __STAGE_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;
import { MeguminTTSAudioBus } from __BUS_PATH__;

if (typeof window !== 'undefined' || typeof document !== 'undefined') {
  throw new Error('Expected bare headless jsc without window/document');
}
const session = new AD.AudioDynamicsSession({ sampleRate: 24000, emotion: 'sad', intensity: 'low', flavor: 'exhausted' });
const wsola = new AD.WsolaStreamer({ sampleRate: 24000, rate: 0.93 });
const norm = new AD.StreamingVoicedRmsNormalizer({ sampleRate: 24000 });
const dir = new ChoreographyDirector();
const ctrl = new DialogueController({ fetchImpl: async () => ({ ok: true, json: async () => ({}) }) });
const idle = new MeguminIdleChoreographer();
const stage = new MeguminLive2DStage();
const lip = new MeguminLipSyncEngine();
const bus = new MeguminTTSAudioBus();

if (!session || !wsola || !norm || !dir || !ctrl || !idle || !stage || !lip || !bus) {
  throw new Error('Headless ESM instantiation failed');
}
print('TASK4_HEADLESS_8_ESM_OK');
"""
        res = _run_jsc_module(
            mjs,
            {
                "__AD_PATH__": _js_path_lit("js/audio-dynamics.js"),
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__MCH_PATH__": _js_path_lit("js/motion-choreography.js"),
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
                "__LIP_PATH__": _js_path_lit("js/lipsync-engine.js"),
                "__BUS_PATH__": _js_path_lit("js/tts-audio-bus.js"),
            },
        )
        self.assertIn("TASK4_HEADLESS_8_ESM_OK", res.stdout)

    def test_03_secret_redaction_proxy_routing_and_404_whitelist(self):
        fake_sk = _make_fake_sk("t4sec_")
        redacted = llm_client.redact_secrets(f"Bearer {fake_sk} api_key={fake_sk}")
        self.assertEqual(redacted, "[REDACTED] [REDACTED]")
        self.assertNotIn(fake_sk, redacted)
        self.assertEqual(llm_client.LOOPBACK_HOSTS, frozenset({"127.0.0.1", "localhost", "::1"}))
        self.assertIsNotNone(llm_client.LOCAL_OPENER)
        self.assertIn("127.0.0.1", llm_client.LOOPBACK_HOSTS)
        self.assertNotIn("api.deepseek.com", llm_client.LOOPBACK_HOSTS)
        self.assertTrue(
            {"DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_ENV_FILE"}
            <= set(server._WORKER_STRIPPED_ENV_KEYS)
        )

        blocked_paths = (
            "/data/memory.sqlite3",
            "/data/backups/memory.sqlite3.pre_task4.bak",
            "/data/knowledge/lore_chunks.json",
            "/%64ata/memory.sqlite3",
            "//data/memory.sqlite3",
            "/DATA/memory.sqlite3",
            "/config/llm_config.json",
            "/config/emotion_map.json",
            "/%63onfig/llm_config.json",
            "/prompts/persona.txt",
            "/scripts/build_knowledge.py",
            "/.env",
            "/.env.example",
            "/%2eenv",
            "/assets/../.env",
            "/js/../config/llm_config.json",
        )
        with tempfile.TemporaryDirectory() as td:
            iso_env = os.path.join(td, "iso.env")
            iso_db = os.path.join(td, "iso.sqlite3")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env, "LLM_MEMORY_DB_PATH": iso_db}, clear=False):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with direct.open(f"http://127.0.0.1:{port}/js/audio-dynamics.js", timeout=5.0) as resp:
                        self.assertEqual(resp.status, 200)
                        body = resp.read().decode("utf-8")
                        self.assertIn("resolveEmotionAudioProfile", body)
                        self.assertIn("javascript", resp.headers.get("Content-Type", "").lower())

                    for bp in blocked_paths:
                        with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
                            req = f"GET {bp} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
                            sock.sendall(req.encode("ascii"))
                            head = sock.recv(512).decode("latin1", errors="replace").splitlines()[0]
                            self.assertIn(" 404 ", head, f"Expected HTTP 404 for {bp}, got {head}")
                finally:
                    srv.shutdown()
                    srv.server_close()
                    th.join(timeout=2.0)


class TestTask4Skill02Rename13FlavorsAndPersona(unittest.TestCase):
    """AC02, AC03 / R03, R04, R05: 00_Skill_02 rename, 13 flavors, emotion_map, persona & RAG cooldown."""

    def test_04_skill02_rename_13_flavors_4key_compat_sqlite_and_19x9_reachability(self):
        self.assertEqual(server.MOTION_LABELS["00_Skill_02"], "爆裂虚脱")
        meta = server.build_model_metadata()
        m_by_name = {m["name"]: m for m in meta["motions"]}
        e_names = {e["name"] for e in meta["expressions"]}
        self.assertEqual(len(m_by_name), 19)
        self.assertEqual(len(e_names), 9)
        self.assertEqual(m_by_name["00_Skill_02"]["label"], "爆裂虚脱")

        index_html = (pathlib.Path(STUDIO_DIR) / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("爆炎咏唱 02", index_html)
        self.assertIn("爆裂虚脱", index_html)

        self.assertEqual(set(llm_client.VALID_FLAVORS), set(EXPECTED_13_FLAVORS))
        self.assertEqual(set(memory_store._VALID_FLAVORS), set(EXPECTED_13_FLAVORS))

        segs_4, err_4 = llm_client.parse_and_validate_segments(
            json.dumps(
                {"segments": [{"ja": "魔力が空です……。", "zh": "魔力空了……", "emotion": "sad"}]},
                ensure_ascii=False,
            )
        )
        self.assertEqual(err_4, "")
        self.assertEqual(segs_4, [{"ja": "魔力が空です……。", "zh": "魔力空了……", "emotion": "sad", "lang": "ja"}])

        segs_6, err_6 = llm_client.parse_and_validate_segments(
            json.dumps(
                {
                    "segments": [
                        {
                            "ja": "もう一歩も動けません、背負ってください……。",
                            "zh": "一步也动不了了，快背我回去……",
                            "emotion": " SAD ",
                            "intensity": " LOW ",
                            "flavor": " EXHAUSTED ",
                        }
                    ]
                },
                ensure_ascii=False,
            )
        )
        self.assertEqual(err_6, "")
        assert segs_6 is not None
        self.assertEqual(segs_6[0]["emotion"], "sad")
        self.assertEqual(segs_6[0]["intensity"], "low")
        self.assertEqual(segs_6[0]["flavor"], "exhausted")

        resolved = llm_client.resolve_segment_choreography(segs_6[0])
        self.assertEqual(resolved["flavor"], "exhausted")
        self.assertEqual(resolved["intensity"], "low")

        with tempfile.TemporaryDirectory() as td:
            db_p = os.path.join(td, "t4_ac02.sqlite3")
            store = memory_store.SQLiteMemoryStore(db_path=db_p, max_turns=10)
            try:
                store.append_turn("放完爆裂", segs_6)
                hist = store.get_history()
                self.assertEqual(hist[0]["segments"][0]["flavor"], "exhausted")
            finally:
                store.close()

            iso_env = os.path.join(td, "iso.env")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"LLM_ENV_FILE": iso_env}, clear=False):
                pub = llm_client.StatelessLLMClient().get_public_config()
            self.assertEqual(len(pub["emotions"]), 8)
            self.assertIn("exhausted", pub["director_config"]["flavorRecipes"])

        emap = _load_emotion_map()
        self.assertEqual(emap["directorVersion"], 2)
        self.assertTrue(emap["motionConstraints"]["00_Skill_02"]["preserveClosedEyes"])
        self.assertTrue(emap["motionConstraints"]["00_Skill_02"]["forbidEyeGlow"])

        def collect_assets(node):
            ms: set[str] = set()
            es: set[str] = set()
            if isinstance(node, dict):
                for item in node.get("motions") or ():
                    if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                        ms.add(item["name"])
                for lst in (node.get("motionsByEmotion") or {}).values():
                    for item in lst or ():
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            ms.add(item["name"])
                for item in node.get("expressions") or ():
                    if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                        es.add(item["name"])
                for lst in (node.get("expressionsByEmotion") or {}).values():
                    for item in lst or ():
                        if isinstance(item, dict) and item.get("name") and float(item.get("weight", 0)) > 0:
                            es.add(item["name"])
                if isinstance(node.get("exprOnlyFallbackExpression"), str):
                    es.add(node["exprOnlyFallbackExpression"])
                for v in node.values():
                    sm, se = collect_assets(v)
                    ms.update(sm)
                    es.update(se)
            elif isinstance(node, list):
                for el in node:
                    sm, se = collect_assets(el)
                    ms.update(sm)
                    es.update(se)
            return ms, es

        chant_m, _ = collect_assets(emap["flavorRecipes"]["chant"])
        exc_mid_m, _ = collect_assets(emap["directorPools"]["excited"]["mid"])
        exc_high_m, _ = collect_assets(emap["directorPools"]["excited"]["high"])
        self.assertNotIn("00_Skill_02", chant_m)
        self.assertNotIn("00_Skill_02", exc_mid_m)
        self.assertNotIn("00_Skill_02", exc_high_m)

        exh = emap["flavorRecipes"]["exhausted"]
        exh_m, exh_e = collect_assets(exh)
        self.assertIn("00_Skill_02", exh_m)
        self.assertEqual(exh["eyeGlowRange"], [0.0, 0.0])
        self.assertTrue(exh["forceBodySwitch"])
        self.assertEqual(set(exh["allowedEmotions"]), {"neutral", "sad", "shy", "happy", "proud"})
        self.assertNotIn("20_Expression_Serious_01", exh_e)
        self.assertNotIn("20_Expression_Anger_01", exh_e)

        all_m, all_e = collect_assets({"p": emap["directorPools"], "r": emap["flavorRecipes"]})
        all_e.add(emap["redEyeRule"]["overlay"])
        self.assertEqual(all_m, set(m_by_name.keys()))
        self.assertEqual(all_e, e_names)

    def test_05_persona_13_flavors_trailing_system_cache_mock_and_rag_cooldown(self):
        persona_txt = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
        for anchor in ("ウォルバク", "めぐみん盗賊団", *EXPECTED_13_FLAVORS):
            self.assertIn(anchor, persona_txt, f"Missing persona anchor: {anchor}")

        from persona_protocol import check_protocol, protocol_replies
        check_protocol(self, persona_txt)
        json_lines = list(protocol_replies())
        self.assertGreaterEqual(len(json_lines), 3)

        seen_emotions: set[str] = set()
        seen_flavors: set[str] = set()
        seen_zh = False
        for jln in json_lines:
            segs, err = llm_client.parse_and_validate_segments(jln, max_segments=6)
            self.assertEqual(err, "", f"Invalid JSON example: {err}")
            assert segs is not None
            for s in segs:
                seen_emotions.add(s["emotion"])
                if "flavor" in s:
                    seen_flavors.add(s["flavor"])
                if s["lang"] == "zh":
                    seen_zh = True
                else:
                    self.assertGreaterEqual(len(s["ja"]), 30)
                    self.assertLessEqual(len(s["ja"]), 95)
                    s["ja"].encode("cp932")
                    for bad in BAD_JA_WORDS:
                        self.assertNotIn(bad, s["ja"])

        self.assertEqual(seen_emotions, set(llm_client.VALID_EMOTIONS))
        self.assertIn("exhausted", seen_flavors)
        self.assertTrue(seen_zh)
        self.assertIn("exhausted", llm_client.build_retry_correction_prompt(6))

        # Mock branches: explosion tail + direct exhausted trigger + mixed/zh priority
        mock_blast = llm_client.generate_mock_segments("来一发爆裂魔法然后趴下求背")
        self.assertEqual(mock_blast[-1].get("flavor"), "exhausted")
        mock_exh = llm_client.generate_mock_segments("魔力空蓝虚脱动不了，背我回去吧")
        self.assertTrue(mock_exh and all(s.get("flavor") == "exhausted" for s in mock_exh))
        for s in mock_exh:
            self.assertGreaterEqual(len(s["ja"]), 30)
            self.assertLessEqual(len(s["ja"]), 95)
            s["ja"].encode("cp932")
        mock_mixed = llm_client.generate_mock_segments("双语混测空蓝虚脱")
        self.assertEqual([s["lang"] for s in mock_mixed], ["ja", "zh"])
        mock_zh = llm_client.generate_mock_segments("用中文聊聊爆裂魔法")
        self.assertTrue(all(s["lang"] == "zh" and s["ja"] == "" for s in mock_zh))

        # trailing_system messages[0] byte invariance across different topics
        captured_msgs: list[list[dict]] = []

        class StubLLMHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                captured_msgs.append(body["messages"])
                resp = {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "segments": [
                                            {
                                                "ja": "魔力が完全に切れました……おんぶしてください……。",
                                                "zh": "魔力彻底用光了……快背我……",
                                                "emotion": "sad",
                                                "intensity": "low",
                                                "flavor": "exhausted",
                                            }
                                        ]
                                    },
                                    ensure_ascii=False,
                                )
                            }
                        }
                    ]
                }
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        with tempfile.TemporaryDirectory() as td:
            iso_env = os.path.join(td, "t4_ac03.env")
            pathlib.Path(iso_env).write_text("", encoding="utf-8")
            srv = ThreadingHTTPServer(("127.0.0.1", 0), StubLLMHandler)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                env_ov = {
                    "LLM_ENV_FILE": iso_env,
                    "LLM_PROVIDER": "openai_compatible",
                    "LLM_BASE_URL": f"http://127.0.0.1:{port}/v1",
                    "LLM_API_KEY": "local-test-stub",
                    "LLM_RAG_INJECT_MODE": "trailing_system",
                }
                with mock.patch.dict(os.environ, env_ov, clear=False):
                    cli = llm_client.StatelessLLMClient()
                    cli.chat("聊聊红魔之里和芸芸", dynamic_context="【动态记忆】话题A")
                    cli.chat("放完爆裂魔法肚子饿了", dynamic_context="【动态记忆】话题B完全不同")
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2.0)

        self.assertEqual(len(captured_msgs), 2)
        self.assertEqual(
            captured_msgs[0][0]["content"].encode("utf-8"),
            captured_msgs[1][0]["content"].encode("utf-8"),
        )

        # RAG red-eye cooldown preserves exhausted untouched
        ret = rag_retriever.MeguminRagRetriever()
        exh_seg = {
            "ja": "もう動けません……おんぶをお願いします……。",
            "zh": "已经动不了啦……拜托背我……",
            "emotion": "sad",
            "intensity": "low",
            "flavor": "exhausted",
        }
        res_cold = ret.retrieve("放完爆裂空蓝虚脱", recent_turns=[{"role": "assistant", "segments": [exh_seg]}])
        self.assertFalse(res_cold.cooldown_active)

        recent_hot = [
            {
                "role": "assistant",
                "segments": [
                    {
                        "ja": "エクスプロージョン！",
                        "zh": "Explosion！",
                        "emotion": "excited",
                        "intensity": "high",
                        "flavor": "chant",
                    },
                    exh_seg,
                ],
            }
        ]
        res_hot = ret.retrieve("魔力耗尽趴在地上求背回去", recent_turns=recent_hot)
        self.assertTrue(res_hot.cooldown_active)
        downgraded_exh = rag_retriever._downgrade_segment_for_cooldown(exh_seg)
        self.assertEqual(downgraded_exh["flavor"], "exhausted")
        self.assertEqual(downgraded_exh["emotion"], "sad")


class TestTask4ChoreographyDirectorAndStageGuards(unittest.TestCase):
    """AC02, AC07 / R03, R04: ChoreographyDirector 13 flavors, exhausted rules & Stage closed-eye protection."""

    def test_06_director_exhausted_rules_200_trial_sweep_fallbacks_and_release(self):
        emap = _load_emotion_map()
        mjs = r"""
import {
  ChoreographyDirector,
  VALID_FLAVORS,
  DEFAULT_DIRECTOR_CONFIG,
} from __DIR_PATH__;

const emap = __EMAP_JSON__;
if (VALID_FLAVORS.size !== 13 || !VALID_FLAVORS.has('exhausted')) {
  throw new Error('Expected 13 VALID_FLAVORS incl exhausted, got ' + VALID_FLAVORS.size);
}
// Verify DEFAULT_DIRECTOR_CONFIG parity with config/emotion_map.json
for (const key of ['directorVersion', 'redEyeRule', 'motionConstraints', 'flavorRecipes', 'directorPools']) {
  if (JSON.stringify(DEFAULT_DIRECTOR_CONFIG[key]) !== JSON.stringify(emap[key])) {
    throw new Error('DEFAULT_DIRECTOR_CONFIG mismatch on key ' + key);
  }
}

const director = new ChoreographyDirector({ emotionMap: emap });
director.setSeed(20261212);

// 1) 200-trial sweep: chant & excited.{mid,high} never draw 00_Skill_02
for (let i = 0; i < 200; i++) {
  director.resetTurnState();
  const pChant = director.planSegment({ emotion: 'excited', intensity: 'high', flavor: 'chant' }, { segmentIndex: 0 });
  const pMid = director.planSegment({ emotion: 'excited', intensity: 'mid', flavor: 'default' }, { segmentIndex: 0 });
  const pHigh = director.planSegment({ emotion: 'excited', intensity: 'high', flavor: 'default' }, { segmentIndex: 0 });
  if (pChant.motion === '00_Skill_02' || pMid.motion === '00_Skill_02' || pHigh.motion === '00_Skill_02') {
    throw new Error('00_Skill_02 leaked into chant/excited at iter ' + i);
  }
}

// 2) Exhausted across all 5 allowed emotions: hits 00_Skill_02, 0 red-eye, 0 Serious_01/Anger_01
let skill02Hits = 0;
for (const emo of ['neutral', 'sad', 'shy', 'happy', 'proud']) {
  for (let s = 1; s <= 15; s++) {
    director.setSeed(s * 17);
    director.resetTurnState();
    const p = director.planSegment({ emotion: emo, intensity: 'low', flavor: 'exhausted' }, { segmentIndex: 0 });
    if (p.motion === '00_Skill_02') skill02Hits += 1;
    if (p.eyeGlowWeight !== 0 || p.eyeGlow) {
      throw new Error('exhausted leaked red-eye on ' + emo + ': ' + JSON.stringify(p));
    }
    if (p.expression === '20_Expression_Serious_01' || p.expression === '20_Expression_Anger_01') {
      throw new Error('exhausted drew forbidden angry/serious brow: ' + JSON.stringify(p));
    }
  }
}
if (skill02Hits === 0) throw new Error('exhausted never sampled 00_Skill_02');

// 3) exprOnly fallback on sad+exhausted and neutral+exhausted
for (const emo of ['sad', 'neutral']) {
  director.resetTurnState();
  const pEo = director.planSegment({ emotion: emo, intensity: 'low', flavor: 'exhausted' }, { segmentIndex: 0, exprOnly: true });
  if (pEo.motion !== '00_Wait_01' || pEo.eyeGlowWeight !== 0 || pEo.expression !== '20_Expression_Sad_01') {
    throw new Error('exprOnly exhausted fallback broken for ' + emo + ': ' + JSON.stringify(pEo));
  }
}

// 4) Disallowed-emotion fallbacks: angry+exhausted and excited+exhausted
director.setSeed(42);
director.resetTurnState();
const pAngryExh = director.planSegment({ emotion: 'angry', intensity: 'mid', flavor: 'exhausted' }, { segmentIndex: 0 });
if (pAngryExh.recipeId !== 'pool:angry:mid' || pAngryExh.motion === '00_Skill_02') {
  throw new Error('angry+exhausted did not fall back to pool:angry:mid: ' + JSON.stringify(pAngryExh));
}
if (pAngryExh.expression !== '20_Expression_Anger_01' && pAngryExh.expression !== '20_Expression_Serious_01') {
  throw new Error('angry+exhausted stripped regular angry expression: ' + JSON.stringify(pAngryExh));
}
const eoAngryExh = director.resolveExprOnlyFallback('angry', 'mid', 'exhausted');
if (!eoAngryExh || eoAngryExh.expression !== '20_Expression_Anger_01') {
  throw new Error('angry+exhausted exprOnly fallback expected Anger_01, got ' + JSON.stringify(eoAngryExh));
}
director.resetTurnState();
const pExcExh = director.planSegment({ emotion: 'excited', intensity: 'high', flavor: 'exhausted' }, { segmentIndex: 0 });
if (pExcExh.recipeId !== 'pool:excited:high' || pExcExh.eyeGlowWeight !== 1.0 || pExcExh.motion === '00_Skill_02') {
  throw new Error('excited+high+exhausted did not fall back to regular excited.high: ' + JSON.stringify(pExcExh));
}

// 5) Consecutive exhausted+low hold vs same-emotion and cross-emotion release
let testedHoldAndRelease = false;
for (let s = 1; s <= 30; s++) {
  director.setSeed(s);
  const sameEmoArc = director.planTurn([
    { emotion: 'excited', intensity: 'high', flavor: 'chant' },
    { emotion: 'sad', intensity: 'low', flavor: 'exhausted' },
    { emotion: 'sad', intensity: 'low', flavor: 'exhausted' },
    { emotion: 'sad', intensity: 'low', flavor: 'gentle' },
  ]);
  if (sameEmoArc[1].motion === '00_Skill_02') {
    if (sameEmoArc[1].bodyHeld !== false) throw new Error('entering exhausted must not hold body');
    if (sameEmoArc[2].bodyHeld !== true || sameEmoArc[2].motion !== '00_Skill_02') {
      throw new Error('consecutive sad+low+exhausted should hold 00_Skill_02: ' + JSON.stringify(sameEmoArc[2]));
    }
    if (sameEmoArc[3].bodyHeld !== false || sameEmoArc[3].motion === '00_Skill_02') {
      throw new Error('same-emotion exit from exhausted must release 00_Skill_02: ' + JSON.stringify(sameEmoArc[3]));
    }
    director.setSeed(s);
    const crossEmoArc = director.planTurn([
      { emotion: 'excited', intensity: 'high', flavor: 'chant' },
      { emotion: 'sad', intensity: 'low', flavor: 'exhausted' },
      { emotion: 'happy', intensity: 'low', flavor: 'gentle' },
    ]);
    if (crossEmoArc[2].bodyHeld !== false || crossEmoArc[2].motion === '00_Skill_02') {
      throw new Error('cross-emotion exit from 00_Skill_02 must release posture: ' + JSON.stringify(crossEmoArc[2]));
    }
    testedHoldAndRelease = true;
    break;
  }
}
if (!testedHoldAndRelease) throw new Error('Failed to exercise consecutive hold & release on 00_Skill_02');
print('TASK4_DIRECTOR_EXHAUSTED_OK hits=' + skill02Hits);
"""
        res = _run_jsc_module(
            mjs,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("TASK4_DIRECTOR_EXHAUSTED_OK", res.stdout)

    def test_07_stage_closed_eye_blink_suppression_wakeup_restore_and_8param_snapshot(self):
        meta = server.build_model_metadata()
        emap = _load_emotion_map()
        mjs = r"""
import {
  CORE_SNAPSHOT_PARAM_IDS,
  MeguminLive2DStage,
  sanitizeRedEyeAndFacePair,
  shouldSuppressAutoEyeBlink,
} from __STAGE_PATH__;

const expected8 = [
  'PARAM_LIGHT', 'PARAM_EYE_01', 'PARAM_EYE_02',
  'PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN',
  'PARAM_MOUTH_01', 'PARAM_MOUTH_02', 'PARAM_TEAR_01',
];
if (JSON.stringify(CORE_SNAPSHOT_PARAM_IDS) !== JSON.stringify(expected8)) {
  throw new Error('CORE_SNAPSHOT_PARAM_IDS mismatch: ' + JSON.stringify(CORE_SNAPSHOT_PARAM_IDS));
}

const emap = __EMAP_JSON__;
if (!shouldSuppressAutoEyeBlink('00_Skill_02', emap) || shouldSuppressAutoEyeBlink('00_Happy_01', emap)) {
  throw new Error('shouldSuppressAutoEyeBlink logic mismatch');
}

const gStrip = sanitizeRedEyeAndFacePair({
  emotion: 'excited',
  currentEmotion: 'sad',
  flavor: 'exhausted',
  motion: '00_Skill_02',
  expression: '20_Expression_Serious_01',
  exprWeight: 0.92,
  eyeGlowWeight: 1.0,
});
if (gStrip.eyeGlow !== false || gStrip.eyeGlowWeight !== 0 || gStrip.expression !== null) {
  throw new Error('sanitizeRedEyeAndFacePair failed to strip red-eye/Serious_01: ' + JSON.stringify(gStrip));
}
const gSoft = sanitizeRedEyeAndFacePair({
  emotion: 'sad',
  currentEmotion: 'sad',
  flavor: 'exhausted',
  motion: '00_Skill_02',
  expression: '20_Expression_Sad_01',
  exprWeight: 0.72,
  eyeGlowWeight: 0.8,
});
if (gSoft.eyeGlow !== false || gSoft.eyeGlowWeight !== 0 || gSoft.expression !== '20_Expression_Sad_01') {
  throw new Error('sanitizeRedEyeAndFacePair should keep soft Sad_01 while zeroing red-eye: ' + JSON.stringify(gSoft));
}

// Simulate closed-eye protection during 00_Skill_02 playback + t>=3.33s tail hold & wake-up restore
const stage = new MeguminLive2DStage();
stage.modelMeta = __META_JSON__;
stage.setEmotionMap(emap);

const coreValues = new Map([
  ['PARAM_LIGHT', 18.0],
  ['PARAM_EYE_L_OPEN', 0.005],
  ['PARAM_EYE_R_OPEN', 0.005],
  ['PARAM_EYE_01', 1.0],
  ['PARAM_EYE_02', 0.0],
  ['PARAM_MOUTH_01', 1.0],
  ['PARAM_MOUTH_02', 0.0],
  ['PARAM_TEAR_01', 0.0],
]);
const fakeCore = {
  getParameterValueByIndex: (idx) => coreValues.get(idx) ?? 0.0,
  setParameterValueByIndex: (idx, val) => { coreValues.set(idx, val); },
};
for (const pid of coreValues.keys()) {
  stage.paramMap.set(pid, { id: pid, index: pid, min: -30.0, max: 30.0, def: 0.0, role: 'face' });
}
const origEyeBlink = { updateParameters: () => { coreValues.set('PARAM_EYE_L_OPEN', 1.0); coreValues.set('PARAM_EYE_R_OPEN', 1.0); } };
const fakeInternalModel = {
  eyeBlink: origEyeBlink,
  coreModel: fakeCore,
  motionManager: {
    playing: false,
    update: () => false,
    startMotion: async () => true,
    stopAllMotions: () => {},
    isFinished: () => true,
  },
};
stage.model = {
  internalModel: fakeInternalModel,
  motion: async () => true,
};
stage._origEyeBlink = origEyeBlink;
stage.eyeBlinkEnabled = true;
stage._lastCoreModel = fakeCore;

const skill02Item = stage.modelMeta.motions.find((m) => m.name === '00_Skill_02');
const happy01Item = stage.modelMeta.motions.find((m) => m.name === '00_Happy_01');
stage._loadMotionObject = async (item) => ({
  setFadeInTime: () => {},
  setFadeOutTime: () => {},
  setIsLoop: () => {},
  _name: item.name,
});
fakeInternalModel.motionManager.startMotion = async () => true;
fakeInternalModel.motionManager.queueManager = { startMotion: () => 1 };

await stage.playMotion(skill02Item, { blinkOnStart: true, priority: 3 });
if (fakeInternalModel.eyeBlink !== undefined) {
  throw new Error('00_Skill_02 did not suppress internalModel.eyeBlink');
}
stage.triggerSoftBlink(120);
if (stage._blinkMask !== null) {
  throw new Error('00_Skill_02 did not suppress _blinkMask in triggerSoftBlink');
}
// Tail-frame hold (t >= 3.33s, motionManager.update() === false): eyeBlink remains undefined so eyes stay 0.005
if (fakeInternalModel.eyeBlink) fakeInternalModel.eyeBlink.updateParameters();
stage.setExpressionOverlay('20_Expression_Sad_01', {
  emotion: 'sad',
  flavor: 'exhausted',
  motion: '00_Skill_02',
  exprWeight: 0.72,
  eyeGlow: true,
  eyeGlowWeight: 1.0,
  immediate: true,
});
stage._updateAndApplyOverlays(fakeCore, 0.016);
const snap02 = stage.getCoreParamSnapshot();
if (
  Math.abs(snap02.PARAM_LIGHT) > 1e-4 ||
  snap02.PARAM_EYE_L_OPEN > 0.05 ||
  snap02.PARAM_EYE_R_OPEN > 0.05 ||
  Object.keys(snap02).length !== 8
) {
  throw new Error('00_Skill_02 snapshot/closed-eye guard failed: ' + JSON.stringify(snap02));
}

// Switch away to 00_Happy_01 -> origEyeBlink immediately restored and wake-up blink allowed
await stage.playMotion(happy01Item, { blinkOnStart: true, priority: 3 });
if (fakeInternalModel.eyeBlink !== origEyeBlink) {
  throw new Error('Switching away from 00_Skill_02 did not restore origEyeBlink');
}
if (stage._blinkMask === null) {
  throw new Error('Wake-up blinkOnStart was wrongly suppressed when switching 00_Skill_02 -> 00_Happy_01');
}
print('TASK4_STAGE_CLOSED_EYE_AND_RESTORE_OK');
"""
        res = _run_jsc_module(
            mjs,
            {
                "__STAGE_PATH__": _js_path_lit("js/live2d-stage.js"),
                "__META_JSON__": json.dumps(meta, ensure_ascii=False),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
            },
        )
        self.assertIn("TASK4_STAGE_CLOSED_EYE_AND_RESTORE_OK", res.stdout)


class TestTask4AudioDynamicsLoudnessLimiterAndWsola(unittest.TestCase):
    """AC04, AC05 / R06, R07, R08: voiced RMS EQ, emotion dB, Soft-Knee limiter & 24kHz WSOLA."""

    def test_08_voiced_rms_eq_bidirectional_emotion_db_limiter_and_lipsync_decoupling(self):
        mjs = r"""
import * as AD from __AD_PATH__;

if (
  AD.TARGET_VOICED_RMS_DBFS !== -18.0 ||
  AD.VOICED_GATE_DBFS !== -32.0 ||
  AD.MAX_MAKEUP_GAIN_DB !== 9.0 ||
  AD.MIN_MAKEUP_GAIN_DB !== -9.0 ||
  AD.STREAM_SEED_MAX_GAIN_DB !== 4.0 ||
  AD.STREAM_SHORT_CHUNK_SEC !== 0.6 ||
  AD.SOFT_KNEE_START_DBFS !== -3.0 ||
  AD.LIMITER_CEILING_DBFS !== -1.0 ||
  AD.EQ_LOW_SHELF_HZ !== 250 ||
  AD.EQ_MID_PEAK_HZ !== 2000 ||
  AD.EQ_MID_PEAK_Q !== 1.0 ||
  AD.EQ_HIGH_SHELF_HZ !== 4000 ||
  AD.EQ_MIN_GAIN_DB !== -3.0 ||
  AD.EQ_MAX_GAIN_DB !== 2.5
) {
  throw new Error('Audio dynamics constants mismatch');
}

// Verify full Phase 1 emotion profile matrix (5 legacy entries aligned for fierce/angry/excited.low/surprised.mid/sad.mid)
const profileCases = [
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.14, 4.5],
  [{ emotion: 'angry', intensity: 'high', flavor: 'fierce', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.10, 4.5],
  [{ emotion: 'angry', intensity: 'mid', flavor: 'fierce', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.06, 4.5],
  [{ emotion: 'excited', intensity: 'mid', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.10, 4.5],
  [{ emotion: 'excited', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.12, 4.0],
  [{ emotion: 'excited', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.07, 2.5],
  [{ emotion: 'excited', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.02, 1.5],
  [{ emotion: 'angry', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.09, 3.8],
  [{ emotion: 'angry', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.05, 2.4],
  [{ emotion: 'angry', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.98, 1.5],
  [{ emotion: 'surprised', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.08, 2.5],
  [{ emotion: 'surprised', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.06, 1.0],
  [{ emotion: 'surprised', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.02, 0.5],
  [{ emotion: 'happy', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.05, 1.8],
  [{ emotion: 'happy', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.03, 1.2],
  [{ emotion: 'happy', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, 0.5],
  [{ emotion: 'proud', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, 2.0],
  [{ emotion: 'proud', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.99, 1.0],
  [{ emotion: 'proud', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, 0.3],
  [{ emotion: 'proud', intensity: 'mid', flavor: 'smug', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.98, 0.8],
  [{ emotion: 'proud', intensity: 'high', flavor: 'smug', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, 2.0],
  [{ emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.93, -2.5],
  [{ emotion: 'excited', intensity: 'high', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.93, -2.5],
  [{ emotion: 'sad', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.95, -1.8],
  [{ emotion: 'sad', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.97, -1.5],
  [{ emotion: 'sad', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.94, -0.5],
  [{ emotion: 'sad', intensity: 'low', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.95, -1.8],
  [{ emotion: 'sad', intensity: 'mid', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'happy', intensity: 'low', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'happy', intensity: 'high', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'neutral', intensity: 'mid', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'proud', intensity: 'high', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'shy', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.96, -1.8],
  [{ emotion: 'shy', intensity: 'mid', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 0.98, -1.0],
  [{ emotion: 'shy', intensity: 'high', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, -0.5],
  [{ emotion: 'shy', intensity: 'mid', flavor: 'flustered', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.04, -0.4],
  [{ emotion: 'neutral', intensity: 'low', flavor: 'default', dynamicAudioEnabled: true, mode: 'dialogue' }, 1.00, 0.0],
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: false, mode: 'dialogue' }, 1.00, 0.0],
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'direct' }, 1.00, 0.0],
];
for (const [inp, expRate, expDb] of profileCases) {
  const got = AD.resolveEmotionAudioProfile(inp);
  if (Math.abs(got.speedRate - expRate) > 1e-6 || Math.abs(got.emotionOffsetDb - expDb) > 1e-6) {
    throw new Error('Profile mismatch for ' + JSON.stringify(inp) + ': got ' + JSON.stringify(got));
  }
}

const SR = 24000;
function makeSpeechUtterance(voicedDbfs, breathDbfs = -55.0) {
  const total = SR * 2;
  const raw = new Float32Array(total);
  const out = new Float32Array(total);
  let vSq = 0, vCnt = 0, bSq = 0, bCnt = 0;
  for (let i = 0; i < total; i++) {
    const t = i / SR;
    if (i < SR * 0.3 || i >= SR * 1.7) {
      const b = Math.sin(2 * Math.PI * 130 * t);
      raw[i] = b;
      bSq += b * b;
      bCnt += 1;
    } else {
      const env = 0.85 + 0.15 * Math.sin(2 * Math.PI * 4.0 * t);
      const v = env * (
        0.65 * Math.sin(2 * Math.PI * 240 * t) +
        0.25 * Math.sin(2 * Math.PI * 480 * t) +
        0.10 * Math.sin(2 * Math.PI * 720 * t)
      );
      raw[i] = v;
      vSq += v * v;
      vCnt += 1;
    }
  }
  const vScale = Math.pow(10, voicedDbfs / 20) / Math.sqrt(vSq / vCnt);
  const bScale = Math.pow(10, breathDbfs / 20) / Math.sqrt(bSq / bCnt);
  for (let i = 0; i < total; i++) {
    out[i] = raw[i] * ((i < SR * 0.3 || i >= SR * 1.7) ? bScale : vScale);
  }
  return out;
}

function measureVoicedDbfs(buf) {
  const frame = 480;
  let sumSq = 0, count = 0;
  const gateLin = Math.pow(10, -32.0 / 20);
  for (let off = 0; off + frame <= buf.length; off += frame) {
    let e = 0;
    for (let i = 0; i < frame; i++) e += buf[off + i] * buf[off + i];
    if (Math.sqrt(e / frame) >= gateLin) { sumSq += e; count += frame; }
  }
  return count ? 20 * Math.log10(Math.sqrt(sumSq / count)) : -100;
}

function maxAbs(buf) {
  let m = 0;
  for (let i = 0; i < buf.length; i++) { const a = Math.abs(buf[i]); if (a > m) m = a; }
  return m;
}

// 1) Voiced RMS EQ across -25 / -18 / -10 dBFS (full WAV + 0.32s streaming)
for (const inDb of [-25.0, -18.0, -10.0]) {
  const raw = makeSpeechUtterance(inDb);
  const fullRes = AD.processFullWavDynamics(raw, {
    sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
    dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
  });
  const fullDb = measureVoicedDbfs(fullRes.speakerF32);
  if (Math.abs(fullDb - (-18.0)) > 1.0) {
    throw new Error('Full RMS out of -18+-1 dBFS for ' + inDb + ': ' + fullDb);
  }
  const sess = new AD.AudioDynamicsSession({
    sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
    dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
  });
  const parts = [];
  for (let off = 0; off < raw.length; off += 7680) {
    parts.push(sess.pushChunk(raw.subarray(off, Math.min(raw.length, off + 7680))).speakerF32);
  }
  const tail = sess.flush().speakerF32;
  if (tail && tail.length) parts.push(tail);
  let tot = 0;
  for (const p of parts) tot += p.length;
  const joined = new Float32Array(tot);
  let w = 0;
  for (const p of parts) { joined.set(p, w); w += p.length; }
  const streamDb = measureVoicedDbfs(joined);
  if (Math.abs(streamDb - (-18.0)) > 1.0) {
    throw new Error('Stream RMS out of -18+-1 dBFS for ' + inDb + ': ' + streamDb);
  }
}

// 2) +9.0 dB cap on -29 dBFS speech & 0 dB protection on -35 / -55 dBFS pure breath noise (below -32 dBFS gate)
const ultra = makeSpeechUtterance(-29.0, -55.0);
const ultraRes = AD.processFullWavDynamics(ultra, {
  sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
});
const boostDb = measureVoicedDbfs(ultraRes.speakerF32) - measureVoicedDbfs(ultra);
if (boostDb < 8.85 || boostDb > 9.05) {
  throw new Error('Expected +9.0 dB makeup cap on -29 dBFS, got ' + boostDb);
}
for (const breathDb of [-55.0, -35.0]) {
  const breathOnly = makeSpeechUtterance(breathDb, breathDb);
  const breathRes = AD.processFullWavDynamics(breathOnly, {
    sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
    dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
  });
  const breathRatioDb = 20 * Math.log10(maxAbs(breathRes.speakerF32) / Math.max(1e-9, maxAbs(breathOnly)));
  if (breathRatioDb > 0.1) {
    throw new Error('Pure breath noise below -32 dBFS gate (' + breathDb + ') should not be boosted: ' + breathRatioDb);
  }
}

// 3) Monotonic emotion dB gradient + OFF bypass + bit-exact Int16 passthrough + limiter
const baseSig = makeSpeechUtterance(-19.0);
const runE = (emo, inten, flv, dyn, vol = 1.0) => AD.processFullWavDynamics(baseSig, {
  sampleRate: SR, emotion: emo, intensity: inten, flavor: flv,
  dynamicAudioEnabled: dyn, masterVolume: vol, mode: 'dialogue', enableTimeStretch: false,
});
const dbChant = measureVoicedDbfs(runE('excited', 'high', 'chant', true).speakerF32);
const dbFierce = measureVoicedDbfs(runE('angry', 'high', 'fierce', true).speakerF32);
const dbNeutral = measureVoicedDbfs(runE('neutral', 'low', 'default', true).speakerF32);
const dbGentle = measureVoicedDbfs(runE('happy', 'low', 'gentle', true).speakerF32);
const dbExh = measureVoicedDbfs(runE('sad', 'low', 'exhausted', true).speakerF32);
if (!(dbChant > dbNeutral + 1.8 && dbFierce > dbNeutral + 1.8 && dbNeutral > dbGentle + 1.0 && dbGentle > dbExh + 0.4)) {
  throw new Error('Emotion dB gradient broken: ' + JSON.stringify({ dbChant, dbFierce, dbNeutral, dbGentle, dbExh }));
}

const offChant = measureVoicedDbfs(runE('excited', 'high', 'chant', false).speakerF32);
const offExh = measureVoicedDbfs(runE('sad', 'low', 'exhausted', false).speakerF32);
if (Math.abs(offChant - offExh) > 0.15) {
  throw new Error('Dynamic OFF emotion diff > 0.15 dB: ' + Math.abs(offChant - offExh));
}
if (maxAbs(runE('excited', 'high', 'chant', true, 0.0).speakerF32) > 1e-7) {
  throw new Error('masterVolume=0 must mute output');
}

// Bit-exact Int16 passthrough when dynamicAudioEnabled=false && masterVolume=1.0
const rawInt16 = new Int16Array([0, 123, -456, 32767, -32768, 29500, -29500, 1024]);
const passFull = AD.processFullWavDynamics(rawInt16, {
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: false, masterVolume: 1.0, mode: 'dialogue',
});
for (let i = 0; i < rawInt16.length; i++) {
  if (passFull.speakerPcm16[i] !== rawInt16[i]) {
    throw new Error('Bit-exact Int16 passthrough broken at index ' + i);
  }
}
const passSess = new AD.AudioDynamicsSession({
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: false, masterVolume: 1.0, mode: 'dialogue',
});
const passChunk = passSess.pushChunk(rawInt16).speakerPcm16;
for (let i = 0; i < rawInt16.length; i++) {
  if (passChunk[i] !== rawInt16[i]) {
    throw new Error('Streaming bit-exact Int16 passthrough broken at index ' + i);
  }
}

// Soft-Knee limiter <= -1.0 dBFS (0.89135 / Int16 <= 29205) & pre-gain lipSync decoupling
const hotSig = makeSpeechUtterance(-1.5);
const hotRes = AD.processFullWavDynamics(hotSig, {
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.5, mode: 'dialogue', enableTimeStretch: false,
});
const peakF32 = maxAbs(hotRes.speakerF32);
let peakI16 = 0;
for (let i = 0; i < hotRes.speakerPcm16.length; i++) peakI16 = Math.max(peakI16, Math.abs(hotRes.speakerPcm16[i]));
if (peakF32 > 0.89135 || peakI16 > 29205) {
  throw new Error('Soft-Knee ceiling exceeded: f32=' + peakF32 + ' i16=' + peakI16);
}
const offHotRes = AD.processFullWavDynamics(hotSig, {
  sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: false, masterVolume: 1.5, mode: 'dialogue', enableTimeStretch: false,
});
let offPeakI16 = 0;
for (let i = 0; i < offHotRes.speakerPcm16.length; i++) offPeakI16 = Math.max(offPeakI16, Math.abs(offHotRes.speakerPcm16[i]));
if (offPeakI16 > 29205) throw new Error('Dynamic OFF + masterVolume=1.5 limiter exceeded 29205: ' + offPeakI16);

const lipChant = measureVoicedDbfs(runE('excited', 'high', 'chant', true, 1.5).lipSyncF32);
const lipExhLow = measureVoicedDbfs(runE('sad', 'low', 'exhausted', true, 0.25).lipSyncF32);
if (Math.abs(lipChant - lipExhLow) > 0.15 || Math.abs(lipChant - (-18.0)) > 0.5) {
  throw new Error('Lip-sync branch not decoupled at -18 dBFS: chant=' + lipChant + ' exh=' + lipExhLow);
}

// Snapshot schema check (8 top-level keys + 18 lastSegment keys incl. eqProfile)
const snap = AD.buildAudioDynamicsStateSnapshot({
  dynamicAudioEnabled: true, masterVolume: 1.2, lastTelemetry: hotRes.telemetry,
});
const topKeys = Object.keys(snap).sort();
const segKeys = Object.keys(snap.lastSegment).sort();
if (topKeys.length !== 8 || segKeys.length !== 18) {
  throw new Error('Snapshot schema count mismatch: top=' + topKeys.length + ' seg=' + segKeys.length);
}
if (
  !snap.lastSegment.eqProfile ||
  snap.lastSegment.eqProfile.lowShelfDb !== -0.5 ||
  snap.lastSegment.eqProfile.midPeakDb !== 1.2 ||
  snap.lastSegment.eqProfile.highShelfDb !== 2.2 ||
  snap.lastSegment.eqProfile.bypassed !== false
) {
  throw new Error('Snapshot eqProfile mismatch: ' + JSON.stringify(snap.lastSegment.eqProfile));
}

// 4) Phase 1 RBJ 3-band EQ profile table, intensity scaling, clamping & bypass
const eqCases = [
  [{ emotion: 'sad', intensity: 'low', flavor: 'exhausted' }, [1.5, -0.8, -2.8, false]],
  [{ emotion: 'happy', intensity: 'high', flavor: 'gentle' }, [1.2, -0.5, -2.0, false]],
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant' }, [-0.5, 1.2, 2.2, false]],
  [{ emotion: 'angry', intensity: 'high', flavor: 'fierce' }, [0.5, 2.0, -0.5, false]],
  [{ emotion: 'excited', intensity: 'high', flavor: 'default' }, [-0.5, 0.8, 2.0, false]],
  [{ emotion: 'excited', intensity: 'mid', flavor: 'default' }, [-0.43, 0.68, 1.7, false]],
  [{ emotion: 'excited', intensity: 'low', flavor: 'default' }, [-0.3, 0.48, 1.2, false]],
  [{ emotion: 'angry', intensity: 'mid', flavor: 'default' }, [0.5, 1.8, -0.6, false]],
  [{ emotion: 'happy', intensity: 'mid', flavor: 'default' }, [-0.3, 0.5, 1.8, false]],
  [{ emotion: 'proud', intensity: 'mid', flavor: 'default' }, [0.3, 1.0, 1.0, false]],
  [{ emotion: 'neutral', intensity: 'mid', flavor: 'smug' }, [0.3, 1.0, 1.0, false]],
  [{ emotion: 'surprised', intensity: 'mid', flavor: 'default' }, [-0.5, 0.6, 1.6, false]],
  [{ emotion: 'shy', intensity: 'mid', flavor: 'default' }, [1.0, -0.4, -1.8, false]],
  [{ emotion: 'sad', intensity: 'mid', flavor: 'default' }, [1.2, -0.6, -2.2, false]],
  [{ emotion: 'neutral', intensity: 'mid', flavor: 'default' }, [0, 0, 0, true]],
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: false }, [0, 0, 0, true]],
  [{ emotion: 'excited', intensity: 'high', flavor: 'chant', mode: 'direct' }, [0, 0, 0, true]],
];
for (const [inp, [el, em, eh, eb]] of eqCases) {
  const g = AD.resolveEmotionEqProfile(inp);
  if (
    Math.abs(g.lowShelfDb - el) > 1e-6 ||
    Math.abs(g.midPeakDb - em) > 1e-6 ||
    Math.abs(g.highShelfDb - eh) > 1e-6 ||
    g.bypassed !== eb
  ) {
    throw new Error('EQ profile mismatch for ' + JSON.stringify(inp) + ': got ' + JSON.stringify(g));
  }
}
const clampedEq = new AD.EmotionEqFilter({ sampleRate: SR, lowShelfDb: 9.0, midPeakDb: -9.0, highShelfDb: 0.02 });
const cp = clampedEq.getProfile();
if (cp.lowShelfDb !== 2.5 || cp.midPeakDb !== -3.0 || clampedEq._high.active !== false || cp.bypassed !== false) {
  throw new Error('EQ clamping / deadband skip failed: ' + JSON.stringify(cp));
}
const tinyEq = new AD.EmotionEqFilter({ sampleRate: SR, lowShelfDb: 0.03, midPeakDb: -0.04, highShelfDb: 0.01 });
if (!tinyEq.isBypassed()) {
  throw new Error('Expected sub-0.05 dB EQ bands to bypass');
}
const nanOut = clampedEq.processBlock(new Float32Array([0.1, NaN, Infinity, -Infinity, -0.1]));
for (let i = 0; i < nanOut.length; i++) {
  if (!Number.isFinite(nanOut[i])) throw new Error('EmotionEqFilter emitted non-finite sample at ' + i);
}

// 5) RBJ biquad frequency response, streaming parity, lipSyncF32 invariance & limiter ceiling
function makeSine(freqHz, durSec = 0.5, amp = 0.2) {
  const n = Math.round(SR * durSec);
  const out = new Float32Array(n);
  const w = (2 * Math.PI * freqHz) / SR;
  for (let i = 0; i < n; i++) out[i] = amp * Math.sin(w * i);
  return out;
}
function steadyRmsDb(buf) {
  const s0 = Math.floor(buf.length * 0.4);
  let sq = 0;
  for (let i = s0; i < buf.length; i++) sq += buf[i] * buf[i];
  return 20 * Math.log10(Math.max(1e-12, Math.sqrt(sq / (buf.length - s0))));
}
const gainAt = (freqHz, opts) => {
  const x = makeSine(freqHz, 0.5, 0.2);
  const y = AD.applyEmotionEqMono(x, { sampleRate: SR, ...opts });
  return steadyRmsDb(y) - steadyRmsDb(x);
};
if (Math.abs(gainAt(60, { lowShelfDb: 2.0 }) - 2.0) > 0.2) {
  throw new Error('Low-shelf passband gain drifted: ' + gainAt(60, { lowShelfDb: 2.0 }));
}
if (Math.abs(gainAt(2000, { midPeakDb: -2.0 }) - (-2.0)) > 0.15) {
  throw new Error('Mid-peak center gain drifted: ' + gainAt(2000, { midPeakDb: -2.0 }));
}
if (Math.abs(gainAt(9000, { highShelfDb: -2.5 }) - (-2.5)) > 0.35) {
  throw new Error('High-shelf passband gain drifted: ' + gainAt(9000, { highShelfDb: -2.5 }));
}
if (!(gainAt(7000, { emotion: 'excited', intensity: 'high' }) > 1.0 && gainAt(7000, { emotion: 'angry', intensity: 'high' }) < 0.0)) {
  throw new Error('Expected excited high-shelf brighter than angry');
}
if (!(gainAt(7000, { emotion: 'sad', intensity: 'low', flavor: 'exhausted' }) < -1.8 && gainAt(80, { emotion: 'sad', intensity: 'low', flavor: 'exhausted' }) > 1.0)) {
  throw new Error('Expected exhausted EQ warm low / dark high');
}

// Streaming stateful chunked EQ vs full-buffer EQ parity (< 1e-6)
const multiTone = new Float32Array(SR);
for (let i = 0; i < multiTone.length; i++) {
  const t = i / SR;
  multiTone[i] = 0.15 * Math.sin(2 * Math.PI * 180 * t) + 0.12 * Math.sin(2 * Math.PI * 2000 * t) + 0.10 * Math.sin(2 * Math.PI * 6000 * t);
}
const fullEqOut = AD.applyEmotionEqMono(multiTone, { sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant' });
const streamEq = new AD.EmotionEqFilter({ sampleRate: SR, eqProfile: AD.resolveEmotionEqProfile({ emotion: 'excited', intensity: 'high', flavor: 'chant' }) });
let maxEqDiff = 0;
const splitLens = [17, 513, 1999, 4096, 7680, 9695];
let cursor = 0;
for (const sl of splitLens) {
  const part = streamEq.processBlock(multiTone.subarray(cursor, cursor + sl));
  for (let i = 0; i < sl; i++) {
    const d = Math.abs(part[i] - fullEqOut[cursor + i]);
    if (d > maxEqDiff) maxEqDiff = d;
  }
  cursor += sl;
}
if (maxEqDiff > 1e-6) {
  throw new Error('Stateful EQ chunk parity error > 1e-6: ' + maxEqDiff);
}

// lipSyncF32 must stay strictly un-EQ'd & identical across neutral/chant/exhausted (enableTimeStretch=false)
const lipNeuBuf = runE('neutral', 'mid', 'default', true, 1.0).lipSyncF32;
const lipChaBuf = runE('excited', 'high', 'chant', true, 1.5).lipSyncF32;
const lipExhBuf = runE('sad', 'low', 'exhausted', true, 0.3).lipSyncF32;
for (let i = 0; i < lipNeuBuf.length; i++) {
  if (Math.abs(lipNeuBuf[i] - lipChaBuf[i]) > 1e-7 || Math.abs(lipNeuBuf[i] - lipExhBuf[i]) > 1e-7) {
    throw new Error('lipSyncF32 contaminated by EQ or emotion gain at index ' + i);
  }
}

// applySpeakerStagesToInt16 with eqProfile matches processFullWavDynamics speakerPcm16 (<= 1 LSB)
const refCha = AD.processFullWavDynamics(multiTone, {
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
});
const replayCha16 = AD.applySpeakerStagesToInt16(
  [refCha.lipSyncF32.subarray(0, 7680), refCha.lipSyncF32.subarray(7680)],
  { emotionOffsetDb: refCha.profile.emotionOffsetDb, masterVolume: 1.0, dynamicAudioEnabled: true, eqProfile: refCha.eqProfile, sampleRate: SR },
);
let maxLsb = 0;
for (let i = 0; i < refCha.speakerPcm16.length; i++) {
  const d = Math.abs(refCha.speakerPcm16[i] - replayCha16[i]);
  if (d > maxLsb) maxLsb = d;
}
if (maxLsb > 1) {
  throw new Error('applySpeakerStagesToInt16 EQ parity > 1 LSB: ' + maxLsb);
}
// EQ + soft-knee ceiling on hot 4kHz tone (chant +2.2 dB EQ + 4.5 dB offset + 1.5x vol)
const hotHi = makeSine(4500, 0.5, 0.95);
const hotHiRes = AD.processFullWavDynamics(hotHi, {
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.5, mode: 'dialogue', enableTimeStretch: false,
});
let hotHiI16 = 0;
for (let i = 0; i < hotHiRes.speakerPcm16.length; i++) hotHiI16 = Math.max(hotHiI16, Math.abs(hotHiRes.speakerPcm16[i]));
if (maxAbs(hotHiRes.speakerF32) > 0.89135 || hotHiI16 > 29205) {
  throw new Error('EQ + limiter ceiling exceeded on hot 4.5kHz tone: ' + maxAbs(hotHiRes.speakerF32) + ' / ' + hotHiI16);
}
// Streaming 0.32s chunk DSP + EQ latency < 2.0ms
const nowMs = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
const latSess = new AD.AudioDynamicsSession({
  sampleRate: SR, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
});
const chunk032 = multiTone.subarray(0, 7680);
for (let k = 0; k < 5; k++) latSess.pushChunk(chunk032);
const tEq0 = nowMs();
for (let k = 0; k < 40; k++) latSess.pushChunk(chunk032);
const avgEqChunkMs = (nowMs() - tEq0) / 40;
if (avgEqChunkMs >= 2.0) {
  throw new Error('Streaming 0.32s DSP+EQ chunk latency >= 2.0ms: ' + avgEqChunkMs.toFixed(3));
}
print('TASK4_LOUDNESS_LIMITER_AND_SNAPSHOT_OK peakI16=' + peakI16 + ' eqChunkMs=' + avgEqChunkMs.toFixed(3));
"""
        res = _run_jsc_module(mjs, {"__AD_PATH__": _js_path_lit("js/audio-dynamics.js")})
        self.assertIn("TASK4_LOUDNESS_LIMITER_AND_SNAPSHOT_OK", res.stdout)

    def test_09_wsola_pitch_invariance_duration_seam_continuity_latency_and_real_wav(self):
        wav_path = pathlib.Path(STUDIO_DIR) / "assets/demo_CN04_excited.wav"
        self.assertTrue(wav_path.is_file(), f"Missing demo WAV: {wav_path}")
        with wave.open(str(wav_path), "rb") as wf:
            demo_sr = wf.getframerate()
            demo_ch = wf.getnchannels()
            self.assertEqual(wf.getsampwidth(), 2)
            raw_frames = wf.readframes(min(wf.getnframes(), int(demo_sr * 1.5)))
        demo_mono = list(struct.unpack(f"<{len(raw_frames)//2}h", raw_frames)[::demo_ch])

        mjs = r"""
import * as AD from __AD_PATH__;

const SR = 24000;
const F0 = 240.0;
const N = SR * 2;
const sig = new Float32Array(N);
for (let i = 0; i < N; i++) {
  const t = i / SR;
  sig[i] =
    0.55 * Math.sin(2 * Math.PI * F0 * t) +
    0.25 * Math.sin(2 * Math.PI * 2 * F0 * t + 0.3) +
    0.12 * Math.sin(2 * Math.PI * 3 * F0 * t + 0.7) +
    0.06 * Math.sin(2 * Math.PI * 4 * F0 * t + 1.1);
}

function estimatePitchAutocorr(buf, sr = 24000) {
  const start = Math.floor(buf.length * 0.25);
  const len = Math.min(4800, Math.floor(buf.length * 0.5));
  const minLag = Math.floor(sr / 400);
  const maxLag = Math.ceil(sr / 140);
  let bestLag = minLag, bestCorr = -1e9;
  for (let lag = minLag; lag <= maxLag; lag++) {
    let num = 0, e0 = 0, e1 = 0;
    for (let i = 0; i < len; i++) {
      const a = buf[start + i], b = buf[start + i + lag];
      num += a * b; e0 += a * a; e1 += b * b;
    }
    const r = num / Math.max(1e-12, Math.sqrt(e0 * e1));
    if (r > bestCorr) { bestCorr = r; bestLag = lag; }
  }
  return sr / bestLag;
}

// 1) Pitch & duration accuracy at 1.12x, 0.94x, 1.00x
for (const rate of [1.12, 0.94, 1.0]) {
  const out = AD.timeStretchMonoWsola(sig, rate, SR);
  const expLen = Math.round(sig.length / rate);
  if (Math.abs(out.length - expLen) / expLen > 0.015) {
    throw new Error('WSOLA length error > 1.5% at rate=' + rate);
  }
  const f0Est = estimatePitchAutocorr(out, SR);
  if (Math.abs(f0Est - F0) / F0 > 0.015) {
    throw new Error('WSOLA pitch drifted at rate=' + rate + ': ' + f0Est);
  }
}

// 2) Streaming 0.32s chunk seam continuity & latency < 2.0ms
const now = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
for (const rate of [1.12, 0.93]) {
  const ws = new AD.WsolaStreamer({ sampleRate: SR, rate });
  const chunks = [];
  const seams = [];
  let total = 0, elapsed = 0, calls = 0;
  for (let off = 0; off < sig.length; off += 7680) {
    const c = sig.subarray(off, Math.min(sig.length, off + 7680));
    const t0 = now();
    const y = ws.pushChunk(c);
    elapsed += now() - t0;
    calls += 1;
    if (y.length) {
      if (total > 0) seams.push(total);
      chunks.push(y);
      total += y.length;
    }
  }
  const fl = ws.flush();
  if (fl.length) {
    if (total > 0) seams.push(total);
    chunks.push(fl);
    total += fl.length;
  }
  const joined = new Float32Array(total);
  let w = 0;
  for (const c of chunks) { joined.set(c, w); w += c.length; }
  let maxInner = 0;
  for (let i = 100; i < joined.length - 100; i++) {
    const d = Math.abs(joined[i] - joined[i - 1]);
    if (d > maxInner) maxInner = d;
  }
  for (const sIdx of seams) {
    const step = Math.abs(joined[sIdx] - joined[sIdx - 1]);
    if (step > maxInner * 1.25 + 0.02) {
      throw new Error('WSOLA seam click at rate=' + rate + ' idx=' + sIdx + ' step=' + step);
    }
  }
  const avgMs = elapsed / Math.max(1, calls);
  if (avgMs >= 2.0) throw new Error('WSOLA chunk latency >= 2.0ms: ' + avgMs);
  const f0Stream = estimatePitchAutocorr(joined, SR);
  if (Math.abs(f0Stream - F0) / F0 > 0.015) {
    throw new Error('Streaming WSOLA F0 drift at rate=' + rate + ': ' + f0Stream);
  }
}

// 3) Real built-in demo_CN04_excited.wav 4-stage acoustic check
const demoSr = __DEMO_SR__;
const demoSrc = Int16Array.from(__DEMO_PCM__);
const cDemo = AD.processFullWavDynamics(demoSrc, {
  sampleRate: demoSr, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.5, mode: 'dialogue',
}).speakerPcm16;
const eDemo = AD.processFullWavDynamics(demoSrc, {
  sampleRate: demoSr, emotion: 'sad', intensity: 'low', flavor: 'exhausted',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
}).speakerPcm16;
let peakDemo = 0;
for (let i = 0; i < cDemo.length; i++) peakDemo = Math.max(peakDemo, Math.abs(cDemo[i]));
if (peakDemo > 29205 || !(cDemo.length < demoSrc.length && eDemo.length > demoSrc.length)) {
  throw new Error('Real demo WAV dynamics check failed: peak=' + peakDemo);
}
const demoChunk = demoSrc.slice(0, Math.round(demoSr * 0.32));
const tDemo0 = now();
for (let k = 0; k < 20; k++) {
  AD.processFullWavDynamics(demoChunk, {
    sampleRate: demoSr, emotion: 'excited', intensity: 'high', flavor: 'chant',
    dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
  });
}
const avgDemoMs = (now() - tDemo0) / 20;
if (avgDemoMs >= 2.0) throw new Error('Real demo 0.32s chunk >= 2.0ms: ' + avgDemoMs);
print('TASK4_WSOLA_AND_REAL_WAV_OK peakDemo=' + peakDemo + ' avgDemoMs=' + avgDemoMs.toFixed(3));
"""
        res = _run_jsc_module(
            mjs,
            {
                "__AD_PATH__": _js_path_lit("js/audio-dynamics.js"),
                "__DEMO_SR__": str(demo_sr),
                "__DEMO_PCM__": json.dumps(demo_mono),
            },
        )
        self.assertIn("TASK4_WSOLA_AND_REAL_WAV_OK", res.stdout)


class TestTask4PipelineIntegrationAndUiContracts(unittest.TestCase):
    """AC06, AC07, AC08 / R04, R07, R08, R09, R10, R11: sampling, dual-driver sync & UI/40 hooks."""

    def test_10_qwen_sampling_coupling_clamp_and_manual_direct_passthrough(self):
        mjs = r"""
import { buildBilingualTtsPayload, resolveDynamicTtsSampling } from __CTRL_PATH__;

const base = { precision: '8bit', streaming_interval: 0.32, temperature: 0.70, top_p: 0.85, seed: 42 };
const pChant = buildBilingualTtsPayload(base, { text: 'エクスプロージョン！', lang: 'ja' }, {
  emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue',
});
const pFierce = buildBilingualTtsPayload(base, { text: '許しませんよ！', lang: 'ja' }, {
  emotion: 'angry', intensity: 'high', flavor: 'fierce', dynamicAudioEnabled: true, mode: 'dialogue',
});
const pExh = buildBilingualTtsPayload(base, { text: 'もう動けません……', lang: 'ja' }, {
  emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue',
});
const pGentle = buildBilingualTtsPayload(base, { text: 'お疲れ様です。', lang: 'ja' }, {
  emotion: 'happy', intensity: 'low', flavor: 'gentle', dynamicAudioEnabled: true, mode: 'dialogue',
});
if (Math.abs(pChant.temperature - 0.72) > 1e-6 || Math.abs(pChant.top_p - 0.88) > 1e-6) {
  throw new Error('chant sampling mismatch: ' + JSON.stringify(pChant));
}
if (Math.abs(pFierce.temperature - 0.72) > 1e-6 || Math.abs(pFierce.top_p - 0.88) > 1e-6) {
  throw new Error('fierce sampling mismatch: ' + JSON.stringify(pFierce));
}
if (Math.abs(pExh.temperature - 0.66) > 1e-6 || Math.abs(pExh.top_p - 0.82) > 1e-6) {
  throw new Error('exhausted sampling mismatch: ' + JSON.stringify(pExh));
}
if (Math.abs(pGentle.temperature - 0.68) > 1e-6 || Math.abs(pGentle.top_p - 0.83) > 1e-6) {
  throw new Error('gentle sampling mismatch: ' + JSON.stringify(pGentle));
}

// Extreme base values clamped to [0.55, 0.72] / [0.75, 0.92]
const hi = resolveDynamicTtsSampling(1.25, 0.99, {
  emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue',
});
const lo = resolveDynamicTtsSampling(0.20, 0.50, {
  emotion: 'sad', intensity: 'low', flavor: 'exhausted', dynamicAudioEnabled: true, mode: 'dialogue',
});
if (hi.temperature !== 0.72 || hi.top_p !== 0.92 || lo.temperature !== 0.55 || lo.top_p !== 0.75) {
  throw new Error('Dynamic sampling clamp breached: ' + JSON.stringify({ hi, lo }));
}

// 2-arg legacy, OFF, and direct mode strictly preserve manual sliders
const pLegacy2 = buildBilingualTtsPayload({ ...base, temperature: 0.42, top_p: 0.80 }, { text: 'hi', lang: 'zh' });
const pOff = buildBilingualTtsPayload({ ...base, temperature: 0.42, top_p: 0.80 }, { text: 'hi', lang: 'zh' }, {
  emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: false, mode: 'dialogue',
});
const pDirect = buildBilingualTtsPayload({ ...base, temperature: 0.42, top_p: 0.80 }, { text: 'hi', lang: 'zh' }, {
  emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'direct',
});
for (const [tag, p] of [['legacy2', pLegacy2], ['off', pOff], ['direct', pDirect]]) {
  if (Math.abs(p.temperature - 0.42) > 1e-6 || Math.abs(p.top_p - 0.80) > 1e-6) {
    throw new Error('Passthrough violated on ' + tag + ': ' + JSON.stringify(p));
  }
}
print('TASK4_SAMPLING_COUPLING_OK');
"""
        res = _run_jsc_module(mjs, {"__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js")})
        self.assertIn("TASK4_SAMPLING_COUPLING_OK", res.stdout)

    def test_11_dual_driver_decoupled_lipsync_3seg_arc_and_interrupt(self):
        emap = _load_emotion_map()
        # Generate a 0.4s 240Hz PCM16 chunk encoded as base64 for real MeguminTTSAudioBus NDJSON test
        sr = 24000
        n_samples = int(sr * 0.4)
        import math
        pcm_vals = [int(max(-32768, min(32767, round(0.22 * 32767 * math.sin(2 * math.pi * 240 * i / sr))))) for i in range(n_samples)]
        pcm_b64 = base64.b64encode(struct.pack(f"<{n_samples}h", *pcm_vals)).decode("ascii")

        mjs = r"""
import { ChoreographyDirector } from __DIR_PATH__;
import { DialogueController } from __CTRL_PATH__;
import { MeguminTTSAudioBus } from __BUS_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;
import * as AD from __AD_PATH__;

// 1) Default MeguminTTSAudioBus backward-compatibility defaults (OFF, 1.0)
const defaultBus = new MeguminTTSAudioBus();
const defState = defaultBus.getAudioDynamicsState();
if (defState.dynamicAudioEnabled !== false || Math.abs(defState.masterVolume - 1.0) > 1e-6) {
  throw new Error('Default MeguminTTSAudioBus must keep dynamicAudioEnabled=false, masterVolume=1.0');
}

// 2) Real MeguminTTSAudioBus WebAudio single-source dual-branch hardware graph (24kHz -> voiceSourceBus -> Branch A lip-sync / Branch B emotionGain+masterVolume+WaveShaper)
const connectedSources = [];
let stopCount = 0;
const fakeDestination = { _id: 'destination' };
const fakeAudioCtx = {
  state: 'running',
  currentTime: 0.0,
  sampleRate: 48000,
  destination: fakeDestination,
  resume: async () => {},
  createGain: () => {
    const g = {
      value: 1.0,
      setValueAtTime(v) { this.value = v; },
      linearRampToValueAtTime(v) { this.value = v; },
      setTargetAtTime(v) { this.value = v; },
      cancelScheduledValues() {},
    };
    return { gain: g, connect: () => {}, disconnect: () => {} };
  },
  createAnalyser: () => ({ fftSize: 512, smoothingTimeConstant: 0.08, connect: () => {}, disconnect: () => {} }),
  createDelay: () => ({ delayTime: { value: 0, setValueAtTime(v) { this.value = v; }, setTargetAtTime(v) { this.value = v; } }, connect: () => {}, disconnect: () => {} }),
  createWaveShaper: () => ({ curve: null, oversample: 'none', connect: () => {}, disconnect: () => {} }),
  createBuffer: (ch, len, sampleRate) => {
    const data = new Float32Array(len);
    return {
      numberOfChannels: ch,
      length: len,
      sampleRate,
      duration: len / sampleRate,
      getChannelData: () => data,
      copyToChannel: (src) => { data.set(src); },
    };
  },
  createBufferSource: () => {
    const rec = { buffer: null, targets: [], started: false, stopped: false, onended: null };
    const node = {
      get buffer() { return rec.buffer; },
      set buffer(b) { rec.buffer = b; },
      set onended(fn) { rec.onended = fn; },
      get onended() { return rec.onended; },
      connect: (target) => { rec.targets.push(target); },
      disconnect: () => {},
      start: () => { rec.started = true; },
      stop: () => { rec.stopped = true; stopCount += 1; },
    };
    connectedSources.push(rec);
    return node;
  },
};

const lipEngine = new MeguminLipSyncEngine();
await lipEngine.init(fakeAudioCtx);
lipEngine.setAudioActive = () => {};
lipEngine.reset = () => {};
const voiceBus = lipEngine.getVoiceSourceBus();

const ndjsonText = [
  JSON.stringify({ type: 'chunk', index: 0, pcm16_b64: __PCM_B64__, sr: 24000, elapsed_s: 0.05 }),
  JSON.stringify({ type: 'done', gen_time_s: 0.05, audio_dur_s: 0.40, rtf: 0.125 }),
].join('\n') + '\n';

const makeStreamFetch = () => async () => {
  let sent = false;
  const bytes = Uint8Array.from(ndjsonText, (c) => c.charCodeAt(0));
  return {
    ok: true,
    status: 200,
    headers: { get: () => 'application/x-ndjson' },
    body: {
      getReader: () => ({
        read: async () => {
          if (sent) return { done: true, value: undefined };
          sent = true;
          return { done: false, value: bytes };
        },
        cancel: async () => {},
      }),
    },
  };
};

if (typeof globalThis.TextDecoder !== 'function') {
  globalThis.TextDecoder = class {
    decode(bytes) {
      if (!bytes) return '';
      const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
      let s = '';
      for (let i = 0; i < u8.length; i++) s += String.fromCharCode(u8[i]);
      return s;
    }
  };
}
if (typeof globalThis.atob !== 'function') {
  const b64chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  globalThis.atob = (str) => {
    const clean = String(str).replace(/=+$/, '');
    let out = '', bits = 0, val = 0;
    for (let i = 0; i < clean.length; i++) {
      const idx = b64chars.indexOf(clean[i]);
      if (idx < 0) continue;
      val = (val << 6) | idx;
      bits += 6;
      if (bits >= 8) {
        bits -= 8;
        out += String.fromCharCode((val >> bits) & 0xff);
      }
    }
    return out;
  };
}
if (typeof globalThis.Blob !== 'function') {
  globalThis.Blob = class {
    constructor(parts = [], opts = {}) {
      this._parts = parts;
      this.type = opts.type || '';
      this.size = parts.reduce((acc, p) => acc + (p && (p.byteLength ?? p.length) ? (p.byteLength ?? p.length) : 0), 0);
    }
  };
}
if (typeof globalThis.URL !== 'object' && typeof globalThis.URL !== 'function') {
  globalThis.URL = { createObjectURL: () => 'blob:mock', revokeObjectURL: () => {} };
}
globalThis.fetch = makeStreamFetch();

const bus = new MeguminTTSAudioBus({
  lipSync: lipEngine,
  dynamicAudioEnabled: true,
  masterVolume: 0.4,
});
bus.audioCtx = fakeAudioCtx;
bus._outputDriver = 'auto';
bus.ensureAudioReady = async () => true;

await bus.speakStream(
  { text: 'もう動けません……', lang: 'ja', precision: '8bit' },
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted', mode: 'dialogue' },
);
if (connectedSources.length === 0 || !connectedSources.every((r) => r.targets.length === 1 && r.targets[0] === voiceBus && r.buffer.sampleRate === 24000)) {
  throw new Error('Expected single-source 24kHz routing into voiceSourceBus: ' + connectedSources.length);
}
function rmsDb(arr) {
  let s = 0;
  for (let i = 0; i < arr.length; i++) s += arr[i] * arr[i];
  return 20 * Math.log10(Math.max(Math.sqrt(s / Math.max(1, arr.length)), 1e-9));
}
const lipDb = rmsDb(connectedSources[0].buffer.getChannelData(0));
const hwGraph = lipEngine.getHardwareGraphState();
const spkGainLin = (lipEngine.emotionGainNode?.gain?.value ?? 1) * (lipEngine.masterVolumeGainNode?.gain?.value ?? 1);
const spkDb = lipDb + 20 * Math.log10(Math.max(spkGainLin, 1e-9));
if (!hwGraph.hasWaveShaper || !(lipDb > spkDb + 7.0 && Math.abs(lipDb - (-18.0)) < 1.2)) {
  throw new Error('Single-source decoupled hardware graph mismatch: lipDb=' + lipDb.toFixed(2) + ' spkDb=' + spkDb.toFixed(2) + ' hw=' + JSON.stringify(hwGraph));
}
bus.stop();
if (stopCount < connectedSources.length) {
  throw new Error('bus.stop() did not stop all active single-branch sources');
}

// 3) Dual-driver ('auto' Float32 vs 'html5' PCM16) parity <= 0.2 dB & peak <= 0.89135
const rawF32 = new Float32Array(24000);
for (let i = 0; i < 24000; i++) rawF32[i] = 0.22 * Math.sin(2 * Math.PI * 240 * i / 24000);
const dynChant = AD.processFullWavDynamics(rawF32, {
  sampleRate: 24000, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue',
});
let sqF = 0, sqI = 0;
for (let i = 0; i < dynChant.speakerF32.length; i++) {
  const sf = dynChant.speakerF32[i];
  const si = dynChant.speakerPcm16[i] / 32768.0;
  if (Math.abs(sf) > 0.89135) throw new Error('Peak exceeded -1.0 dBFS: ' + sf);
  sqF += sf * sf; sqI += si * si;
}
const diffDb = Math.abs(20 * Math.log10(Math.sqrt(sqF / dynChant.speakerF32.length) / Math.sqrt(sqI / dynChant.speakerF32.length)));
if (diffDb > 0.2) throw new Error('WebAudio/HTML5 parity diff > 0.2 dB: ' + diffDb);

// 4) 3-segment chant -> exhausted -> gentle lockstep arc & interrupt()
const emap = __EMAP_JSON__;
const director = new ChoreographyDirector({ emotionMap: emap });
director.setSeed(7);
const segs = [
  { ja: '我が究極の爆裂魔法、エクスプロージョン！', zh: '见证吾之究极爆裂魔法，Explosion！', emotion: 'excited', intensity: 'high', flavor: 'chant', lang: 'ja' },
  { ja: '……魔力がゼロです、おんぶしてください……。', zh: '……魔力清零了，快背我回去……', emotion: 'sad', intensity: 'low', flavor: 'exhausted', lang: 'ja' },
  { ja: 'ふふ、背中はやっぱり温かいですね。', zh: '呵呵，你的背果然很暖和呢。', emotion: 'happy', intensity: 'low', flavor: 'gentle', lang: 'ja' },
];
const ttsPayloads = [];
const appliedPlans = [];
const ctrl = new DialogueController({
  stage: {
    setEmotionMap: () => {},
    setAnticipationActive: () => {},
    preloadDirectorPlan: async () => true,
    applyDirectorPlan: async (plan) => { appliedPlans.push(plan); return plan; },
    applyEmotion: async (emo) => ({ emotion: emo }),
    getOverlayTelemetry: () => ({ activeOverlays: [], coreParamSnapshot: { PARAM_LIGHT: 0 } }),
  },
  audioBus: {
    supportsAudioStartSync: true,
    ensureAudioReady: async () => true,
    stop: () => {},
    stopAll: () => {},
    setDynamicAudioEnabled: () => {},
    setMasterVolume: () => {},
    getAudioDynamicsState: () => ({ dynamicAudioEnabled: true, masterVolume: 1.0 }),
    speakStream: async (payload, opts = {}) => {
      ttsPayloads.push(payload);
      if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
      return { ok: true };
    },
    synthesizeWav: async (payload) => {
      ttsPayloads.push(payload);
      return { audioBuffer: { duration: 0.05 }, blob: { size: 48044 }, durationSec: 0.05 };
    },
    playDecodedBuffer: async (_buf, opts = {}) => {
      if (typeof opts.onAudioStart === 'function') opts.onAudioStart({ driver: 'webaudio' });
      return { aborted: false };
    },
    waitForPlaybackEnd: async () => true,
  },
  director,
  ttsOptionsProvider: () => ({ temperature: 0.70, top_p: 0.85, dynamicAudioEnabled: true }),
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  fetchImpl: async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, segments: segs, provider: 'mock', retried: false, fallback: false, turn_count: 1 }),
  }),
});
ctrl.setConfig({ emotions: { neutral: emap.neutral }, director_config: emap });
const turnRes = await ctrl.sendMessage('来一发爆裂魔法');
if (!turnRes.ok || ttsPayloads.length !== 3 || appliedPlans.length < 3) {
  throw new Error('3-segment DialogueController arc failed');
}
if (appliedPlans[0].motion === '00_Skill_02' || appliedPlans[0].eyeGlowWeight !== 1.0) {
  throw new Error('Seg 0 chant plan invalid: ' + JSON.stringify(appliedPlans[0]));
}
if (appliedPlans[1].motion !== '00_Skill_02' || appliedPlans[1].bodyHeld !== false || appliedPlans[1].eyeGlowWeight !== 0) {
  throw new Error('Seg 1 exhausted plan invalid: ' + JSON.stringify(appliedPlans[1]));
}
if (appliedPlans[2].bodyHeld !== false || appliedPlans[2].motion === '00_Skill_02') {
  throw new Error('Seg 2 gentle auto-release failed: ' + JSON.stringify(appliedPlans[2]));
}
if (!(ttsPayloads[0].temperature > ttsPayloads[1].temperature)) {
  throw new Error('Expected chant temperature > exhausted temperature');
}
const turnBefore = ctrl.getState().turnId;
ctrl.interrupt();
if (ctrl.getState().turnId <= turnBefore) {
  throw new Error('interrupt() did not advance turnId');
}

// 5) Branch B 3-band BiquadFilterNode EQ wiring (before limiter, excluded from Branch A) + toggle & replay parity
const eqEdges = [];
const makeParam = (init) => ({
  value: init,
  setValueAtTime(v) { this.value = v; },
  linearRampToValueAtTime(v) { this.value = v; },
  setTargetAtTime(v) { this.value = v; },
  cancelScheduledValues() {},
});
const makeEqNode = (kind, extra = {}) => {
  const node = {
    _kind: kind,
    outputs: [],
    disconnected: false,
    connect(t) { this.outputs.push(t); eqEdges.push([node, t]); return t; },
    disconnect() { this.disconnected = true; },
    ...extra,
  };
  return node;
};
const eqDest = { _kind: 'destination' };
const eqAudioCtx = {
  state: 'running',
  currentTime: 0.0,
  sampleRate: 48000,
  destination: eqDest,
  resume: async () => {},
  createGain: () => makeEqNode('gain', { gain: makeParam(1.0) }),
  createAnalyser: () => makeEqNode('analyser', { fftSize: 512, smoothingTimeConstant: 0.08 }),
  createDelay: () => makeEqNode('delay', { delayTime: makeParam(0) }),
  createBiquadFilter: () => makeEqNode('biquad', { type: 'lowpass', frequency: makeParam(350), Q: makeParam(1), gain: makeParam(0) }),
  createWaveShaper: () => makeEqNode('waveshaper', { curve: null, oversample: 'none' }),
  createBuffer: (ch, len, sr) => {
    const data = new Float32Array(len);
    return { numberOfChannels: ch, length: len, sampleRate: sr, duration: len / sr, getChannelData: () => data, copyToChannel: (s) => data.set(s) };
  },
  createBufferSource: () => makeEqNode('source', { buffer: null, onended: null, start() {}, stop() {} }),
};
const eqLip = new MeguminLipSyncEngine();
await eqLip.init(eqAudioCtx);
eqLip.setAudioActive = () => {};
eqLip.reset = () => {};
const eqHw = eqLip.getHardwareGraphState();
if (
  !eqHw.hasEmotionEq ||
  eqHw.eqLowShelfNode.type !== 'lowshelf' || eqHw.eqLowShelfNode.frequency.value !== 250 ||
  eqHw.eqMidPeakNode.type !== 'peaking' || eqHw.eqMidPeakNode.frequency.value !== 2000 || eqHw.eqMidPeakNode.Q.value !== 1.0 ||
  eqHw.eqHighShelfNode.type !== 'highshelf' || eqHw.eqHighShelfNode.frequency.value !== 4000
) {
  throw new Error('Branch B BiquadFilterNode EQ init mismatch');
}
const hasEqEdge = (a, b) => eqEdges.some(([u, v]) => u === a && v === b);
if (
  !hasEqEdge(eqHw.masterVolumeGainNode, eqHw.eqLowShelfNode) ||
  !hasEqEdge(eqHw.eqLowShelfNode, eqHw.eqMidPeakNode) ||
  !hasEqEdge(eqHw.eqMidPeakNode, eqHw.eqHighShelfNode) ||
  !hasEqEdge(eqHw.eqHighShelfNode, eqHw.preShaperScaleNode) ||
  !hasEqEdge(eqHw.preShaperScaleNode, eqHw.softKneeWaveShaperNode)
) {
  throw new Error('Branch B EQ must be wired before softKneeWaveShaperNode');
}
const reachesBiquad = (n, seen = new Set()) => {
  if (!n || seen.has(n)) return false;
  seen.add(n);
  if (n._kind === 'biquad') return true;
  return (n.outputs || []).some((o) => reachesBiquad(o, seen));
};
if (reachesBiquad(eqHw.preAnalysisGainNode)) {
  throw new Error('Branch A lip-sync path must NOT traverse emotion EQ biquads');
}
const eqBus = new MeguminTTSAudioBus({ lipSync: eqLip, dynamicAudioEnabled: true, masterVolume: 1.0 });
eqBus.audioCtx = eqAudioCtx;
eqBus._outputDriver = 'auto';
eqBus.ensureAudioReady = async () => true;
globalThis.fetch = makeStreamFetch();
const eqStreamRes = await eqBus.speakStream(
  { text: 'もう動けません……', lang: 'ja', precision: '8bit' },
  { emotion: 'sad', intensity: 'low', flavor: 'exhausted', mode: 'dialogue' },
);
if (
  eqHw.eqLowShelfNode.gain.value !== 1.5 ||
  eqHw.eqMidPeakNode.gain.value !== -0.8 ||
  eqHw.eqHighShelfNode.gain.value !== -2.8 ||
  eqStreamRes.dynamicsTelemetry?.eqProfile?.highShelfDb !== -2.8
) {
  throw new Error('speakStream exhausted EQ sync failed: ' + JSON.stringify(eqLip.getHardwareGraphState().eqProfile));
}
eqBus.setDynamicAudioEnabled(false);
if (eqHw.eqLowShelfNode.gain.value !== 0 || eqHw.eqMidPeakNode.gain.value !== 0 || eqHw.eqHighShelfNode.gain.value !== 0) {
  throw new Error('setDynamicAudioEnabled(false) did not flatten Branch B EQ');
}
eqBus.setDynamicAudioEnabled(true);
const prefChant = await eqBus.synthesizeWav(
  { text: 'エクスプロージョン！', lang: 'ja', precision: '8bit' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', mode: 'dialogue', skipReplayWav: true },
);
if (prefChant.dynamicsTelemetry?.eqProfile?.highShelfDb !== 2.2) {
  throw new Error('synthesizeWav chant dynamicsTelemetry missing eqProfile');
}
const playDecP = eqBus.playDecodedBuffer(prefChant.audioBuffer, {
  pcmInfo: prefChant.pcmInfo,
  lipSyncPcmInfo: prefChant.lipSyncPcmInfo,
  dynamicsTelemetry: prefChant.dynamicsTelemetry,
  dynamicsProfile: prefChant.dynamicsProfile,
  emotionOffsetDb: prefChant.dynamicsProfile.emotionOffsetDb,
});
eqBus.stop();
await playDecP;
if (eqHw.eqLowShelfNode.gain.value !== -0.5 || eqHw.eqMidPeakNode.gain.value !== 1.2 || eqHw.eqHighShelfNode.gain.value !== 2.2) {
  throw new Error('playDecodedBuffer did not sync chant EQ from dynamicsTelemetry');
}
const savedLow = eqHw.eqLowShelfNode;
const savedMid = eqHw.eqMidPeakNode;
const savedHigh = eqHw.eqHighShelfNode;
eqLip.teardown();
if (!savedLow.disconnected || !savedMid.disconnected || !savedHigh.disconnected || eqLip.eqLowShelfNode !== null) {
  throw new Error('teardown() did not disconnect and null EQ nodes');
}
// Verify auto WebAudio replay WAV applies EQ strictly ONCE (matching html5 streaming speakerPcm16)
const rawChunk16 = new Int16Array(Math.round(24000 * 0.4));
for (let i = 0; i < rawChunk16.length; i++) rawChunk16[i] = Math.round(0.22 * 32767 * Math.sin(2 * Math.PI * 240 * i / 24000));
const hwSess = new AD.AudioDynamicsSession({
  sampleRate: 24000, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', hardwareSpeakerStages: true,
});
const cpuSess = new AD.AudioDynamicsSession({
  sampleRate: 24000, emotion: 'excited', intensity: 'high', flavor: 'chant',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', hardwareSpeakerStages: false,
});
const hwP = hwSess.pushChunk(rawChunk16), hwF = hwSess.flush();
const cpuP = cpuSess.pushChunk(rawChunk16), cpuF = cpuSess.flush();
const hwReplay16 = AD.applySpeakerStagesToInt16([hwP.lipSyncF32, hwF.lipSyncF32], {
  emotionOffsetDb: hwSess.getEffectiveEmotionOffsetDb(),
  masterVolume: 1.0,
  dynamicAudioEnabled: true,
  eqProfile: hwSess.getEffectiveEqProfile(),
  sampleRate: 24000,
});
const cpuJoined16 = new Int16Array(cpuP.speakerPcm16.length + cpuF.speakerPcm16.length);
cpuJoined16.set(cpuP.speakerPcm16, 0);
cpuJoined16.set(cpuF.speakerPcm16, cpuP.speakerPcm16.length);
if (hwReplay16.length !== cpuJoined16.length) {
  throw new Error('Replay WAV length mismatch vs HTML5 streaming: ' + hwReplay16.length + ' vs ' + cpuJoined16.length);
}
for (let i = 0; i < hwReplay16.length; i++) {
  if (Math.abs(hwReplay16[i] - cpuJoined16[i]) > 1) {
    throw new Error('Replay WAV vs HTML5 EQ parity > 1 LSB at ' + i + ': ' + hwReplay16[i] + ' vs ' + cpuJoined16[i]);
  }
}
print('TASK4_PIPELINE_DECOUPLED_AND_ARC_OK diffDb=' + diffDb.toFixed(4));
"""
        res = _run_jsc_module(
            mjs,
            {
                "__DIR_PATH__": _js_path_lit("js/choreography-director.js"),
                "__CTRL_PATH__": _js_path_lit("js/dialogue-controller.js"),
                "__BUS_PATH__": _js_path_lit("js/tts-audio-bus.js"),
                "__LIP_PATH__": _js_path_lit("js/lipsync-engine.js"),
                "__AD_PATH__": _js_path_lit("js/audio-dynamics.js"),
                "__EMAP_JSON__": json.dumps(emap, ensure_ascii=False),
                "__PCM_B64__": json.dumps(pcm_b64),
            },
        )
        self.assertIn("TASK4_PIPELINE_DECOUPLED_AND_ARC_OK", res.stdout)

    def test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks(self):
        studio = pathlib.Path(STUDIO_DIR)
        html = (studio / "index.html").read_text(encoding="utf-8")
        css = (studio / "style.css").read_text(encoding="utf-8")
        js_files = sorted((studio / "js").glob("*.js"))

        self.assertEqual(len(js_files), 8)
        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced curly braces in style.css")

        danger_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
        for target in [studio / "index.html", *js_files]:
            m_hit = danger_re.search(target.read_text(encoding="utf-8"))
            self.assertIsNone(m_hit, f"Forbidden dangerous HTML sink in {target.name}")

        # Verify <script type="module"> syntax under jsc
        m_mod = re.search(r'<script type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(m_mod, "Missing <script type='module'> block in index.html")
        assert m_mod is not None
        probe = "checkModuleSyntax(" + json.dumps(m_mod.group(1)) + ");"
        p_syn = subprocess.run([JSC_BIN, "-e", probe], text=True, capture_output=True, timeout=15)
        self.assertEqual(p_syn.returncode, 0, f"index.html module syntax error: {p_syn.stdout} {p_syn.stderr}")

        # DOM ID closure
        defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
        used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
        self.assertEqual(sorted(used_ids - defined_ids), [])

        # Required Task 4 controls, exhausted preset & 0 stale label
        self.assertNotIn("爆炎咏唱 02", html)
        for token in (
            'id="chkDynamicAudio"',
            'id="masterVolume"',
            'id="masterVolumeVal"',
            "💥➡️😴 爆裂虚脱",
            "'exhausted'",
            "风味 (13)",
            "exhausted · 爆裂虚脱",
            "megumin_dynamic_audio_v1",
            "megumin_master_volume_v1",
            "localStorage",
        ):
            self.assertIn(token, html, f"Missing Task 4 UI token in index.html: {token}")

        # Exact 40 legacy + 8 Task 7 window.__MEGUMIN_STUDIO__ hooks (48 total)
        m_block = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(m_block, "Could not locate window.__MEGUMIN_STUDIO__ block")
        assert m_block is not None
        exposed = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", m_block.group(1), flags=re.M)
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


if __name__ == "__main__":
    unittest.main()
