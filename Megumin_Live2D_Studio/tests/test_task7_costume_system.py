"""Task 7 independent verification & regression suite (AC01..AC12).

100% Python standard library ONLY + bare macOS JavaScriptCore (`jsc -m`).
Passes AST stdlib whitelist scans and runs cleanly under both:
  - Megumin_Live_Playground/.venv_qwen/bin/python (Python 3.12)
  - $HOME/.local/bin/python3 (Python 3.14)

All HTTP endpoint checks run in-process via fake sockets (zero TCP port binding).
All chat/memory checks run against isolated TemporaryDirectory SQLite DBs.
NEVER reads `.env`, NEVER writes to formal `data/memory.sqlite3`, NEVER touches
`:8790` or `:18761`, NEVER writes to `classified/Megumin/`.

Method names follow `test_acNN_*` so `doc/task7/{tasks,checklist}.md` `-k acNN`
filters select exact AC slices cleanly.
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
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
TESTS_DIR = os.path.join(STUDIO_DIR, "tests")
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client  # noqa: E402
import memory_store  # noqa: E402
import server  # noqa: E402

ROOT = pathlib.Path(WORKSPACE_DIR)
STUDIO = pathlib.Path(STUDIO_DIR)
CLASSIFIED_MEGUMIN = ROOT / "classified" / "Megumin"
BASELINE_DIR = STUDIO / "data" / "backups" / "task7_baseline"
PRE_TASK7_DB_BAK = STUDIO / "data" / "backups" / "memory.sqlite3.pre_task7.bak"
FORMAL_DB_PATH = STUDIO / "data" / "memory.sqlite3"
CORE_JS = STUDIO / "vendor" / "live2dcubismcore.min.js"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

PNG_SIG = b"\x89PNG\r\n\x1a\n"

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

EXPECTED_12_BASELINE_TARGETS = frozenset(
    {
        "server.py",
        "llm_client.py",
        "prompts/persona.txt",
        "index.html",
        "style.css",
        "js/live2d-stage.js",
        "js/physics-engine.js",
        "js/motion-choreography.js",
        "js/choreography-director.js",
        "js/dialogue-controller.js",
        "tests/test_task4_exhausted_and_audio_dynamics.py",
        "tests/test_task5_streaming_and_zero_desync.py",
    }
)

EXPECTED_11_OUTFIT_IDS = (
    "standard",
    "school_outfit",
    "winter_outfit",
    "swimsuit",
    "bath",
    "pajamas",
    "cafe_worker",
    "evening_dress",
    "legendary_adventurer",
    "maid",
    "new_year_kimono",
)

EXPECTED_5_VFX_PRESETS = (
    "crimson_magic_circle",
    "starry_smoke",
    "flame_burst",
    "petal_swirl",
    "none",
)

EXPECTED_8_NEW_STUDIO_HOOKS = frozenset(
    {
        "getCostumeCatalog",
        "getCostumeState",
        "setCostume",
        "setStandardSlot",
        "getCameraMode",
        "setCameraMode",
        "setCostumeVfxPreset",
        "previewCostumeVfx",
    }
)

EXPECTED_40_LEGACY_HOOKS = (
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

UNTOUCHED_CORE_STUDIO_SHA256 = {
    "config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    "js/audio-dynamics.js": "6f14fa51d08f7766ef7d2c1f766f5bf84c2e22d10f0b162e9834fa4dc4407c75",
    "js/lipsync-engine.js": "f2ac4ba5674271539d82690e5e83c658aae732cde746f3e9f0e6faa4c88c041e",
    "js/tts-audio-bus.js": "07ebc05b1bcfe10819907f8ea99210d812683e81e8337b7824aa0a996a4b05d5",
    "memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
}

UNTOUCHED_9_TEST_SHA256 = {
    "test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "test_task2_rag_eval_matrix.py": "7767b28ff8df170ebf4d2d542af9eb708d326f404d9c8f6111ab8b6a34d0c604",
    "test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "test_tts_low_latency.py": "aef0dcf453c8625a2d62592d89187fad8d07dd2608621ff69d65f9a0af7ccfc4",
}

READONLY_59_ANCHORS = {
    "Megumin_Live_Playground/worker_qwen.py": "28f39d4713e07fa1b311ed7f0a444bc951899eaeb913aac50af918d5cceacf35",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).moc3": "48c65324b4f3bbb2b178db1efc4d2ac0fd74b6d09724ad2675326f182628f965",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json": "0cd4031690992e35d91f8d6078b95eaa21620a5c714f9fd28e04ed15d6f0e4d6",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_01.motion3.json": "30b6dffda6bc8230ea77e99be0cb528b67439961e1777e5d04ee4a0d0f6d0e01",
    "classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_02.motion3.json": "69e31225952a2d9be25103503cbb56702ba59debcedbe1feb93099066e19ede6",
    "doc/handoffs/2026-12-10-baseline-to-task1.md": "71abbfbb88dd72ec39132e9879452c5fdbe2aefd67223913423a67d827ce1158",
    "doc/handoffs/2026-12-10-task1-deepseek-live-verified.md": "9d1bd4e5abf7695ccb4f1526ff4f7997db6ee9d2de161a163d8586c9421ed754",
    "doc/handoffs/2026-12-10-task1-flexible-length-emotions.md": "532a8dd90d48099d648ca775a182c5fdbe2aefd67223913423a67d827ce1158",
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
    "doc/handoffs/2026-12-12-task5-implemented.md": "a3a8c2fbd881e0e2df39a83b571c6bec55739bec9fc5adf64e0c2ee118d7b16f",
    "doc/task5/spec.md": "451ab9844cc14402816312272e5f78878408f7d6f89e7be1220a767b33e38fe4",
    "doc/task5/design.md": "328f9fa3330b44f382ce538a8a337281dde899d7e044d419a294840eed5caf49",
    "doc/task5/tasks.md": "9ca54759bc7650734fd8df968928e54703fd873091165009c8833cf601c5126f",
    "doc/task5/checklist.md": "f2a3b8eb9809debeb27666c130ca7b03a372cf6eb307f9e7bec4f83e76d835b8",
    "doc/task5/runbook.md": "e57c06e10aa0f2766b71ffa06483982c804340e8d756e69b128f1b6cd7eae8d9",
    "doc/task6/spec.md": "8f68ba063af3812bdf266a239e4190ed6c1674671ca39768f4569d79d2937597",
    "doc/task6/design.md": "0aac2d8dd888ceea7f2a635b72d95ca2aff0980330f6795fef6c0a0674d96913",
    "doc/task6/tasks.md": "66cf146584e2d4d940dd3ff062961d7d4201298a5fe8b3a4143990dfbb4e6e74",
    "doc/task6/checklist.md": "9469217d96bf31e928fdd5551d70ba3e2d3baee7f1b1b03721cd0253890a2705",
    "doc/task6/runbook.md": "7e15bbad9b0a1a655740294674989490cd791edade681313885ba5d06dd4a64c",
    "doc/handoffs/2026-12-12-task6-plan-finalized.md": "4a412b18da2ee99185638e448a4edf10bbf56a7a897022e313d8a9cfbfcd2b0d",
    "doc/handoffs/2026-12-13-task6-implemented.md": "fb1c299be4dbec00902f7e16db8b5f877636a0b92cc5dad77fe62fa754688fcf",
}
# Exact hash of 2026-12-10-task1-flexible-length-emotions.md from T7-00 lock:
READONLY_59_ANCHORS["doc/handoffs/2026-12-10-task1-flexible-length-emotions.md"] = (
    "532a8dd90d48099d648ca775a182c75cb39b02730cf46b55e38d973c897d4c46"
)

LOCKED_14_MODELS = {
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": (
        36,
        "2f5d2d16e8e11d75c71ed4b162562203b6bcec835ae7d81c846e9b75102ad816",
    ),
    "01_Standard_Variants/Megumin_Standard": (
        36,
        "b149e1ecebbf79254a97c175595c055209eaf048ed520fe4b8d9f17289e92b19",
    ),
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": (
        37,
        "9b8704da454dcf41f68372dc581aa197fb1c7dfddeb1845aca01b4f8951b7a86",
    ),
    "01_Standard_Variants/Megumin_Standard_Eyepatch": (
        36,
        "a6376e086ca5b4d01e534a555b7afb1c33bace0ce8f9ee284139cb650375ac3d",
    ),
    "02_Casual_Seasonal/Megumin_Bath": (
        36,
        "f38bb14d8866125b0f1c76ffd389cb562c641b4cf884fc8e10b0b6ae76273536",
    ),
    "02_Casual_Seasonal/Megumin_Pajamas": (
        35,
        "525eeaa6c63fd98983a9840f7e8594f3c4546b80097c2abbff338359ad8a8a55",
    ),
    "02_Casual_Seasonal/Megumin_School_Outfit": (
        36,
        "e9ea8bc8ed45dcb4c542cbf5bfa48497aa94e4461cc04b9d218fe1f752233299",
    ),
    "02_Casual_Seasonal/Megumin_Swimsuit": (
        36,
        "7b566e87bb36401a267ba8f7835af9b84c94bfd13d5c0eff069b1ca4c1272f4b",
    ),
    "02_Casual_Seasonal/Megumin_Winter_Outfit": (
        36,
        "3bd1ab4ae648f239743723863187256c6222618cc6f329c668ef802c7635a77d",
    ),
    "03_Event_Limited/Megumin_Cafe_Worker": (
        35,
        "45ed9b73c9e9127be93781445efe1b4cb519e87f075bbc12e2f60b5c8b0cd290",
    ),
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show": (
        36,
        "fa1fe25374c071a8a0ea57d6d9c5ad22e472983bacbb65a3df16a1030e2d54f9",
    ),
    "03_Event_Limited/Megumin_Legendary_Adventurer": (
        35,
        "1591a3e0245674e47137332289bbd94b477b8df7cb745f70529e2df321950729",
    ),
    "03_Event_Limited/Megumin_Maid_Matching_Pose": (
        35,
        "326cac18e86de139a4cb75475c7b4e040f4a228317350dbef147b38f3c02f647",
    ),
    "03_Event_Limited/Megumin_New_Year_Kimono": (
        36,
        "b69a1aa1fd5d5b6b19939a90ebb3a4622035dca210e26374905b766faefc9be8",
    ),
}

TOOLS_TASK6_DIGEST = (
    11,
    "d9c2796a851302e4b924356141cea64a03fc784549ed67a2fda061e6520b7122",
)

BAD_JA_WORDS = (
    "べ、別に",
    "いくぞ",
    "だぜ",
    "俺",
    "僕",
    "お前",
    "てめえ",
    "あたし",
    "わたくし",
    "ですわ",
    "このお嬢様",
    "見るがいいです",
    "味わうがいいです",
    "頭目大人",
)

# Snapshot formal DB hash at module import time (strictly read-only) so AC12 proves zero mutation during tests.
_INITIAL_FORMAL_DB_SHA256 = (
    hashlib.sha256(FORMAL_DB_PATH.read_bytes()).hexdigest() if FORMAL_DB_PATH.is_file() else None
)


# ---------------------------------------------------------------------------
# Pure-stdlib independent helpers
# ---------------------------------------------------------------------------

def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_digest(base: pathlib.Path, *, skip_pycache: bool = False) -> tuple[int, str]:
    h = hashlib.sha256()
    n = 0
    for p in sorted(base.rglob("*")):
        if not p.is_file() or p.name == ".DS_Store":
            continue
        rel = p.relative_to(base).as_posix()
        if skip_pycache and ("__pycache__" in rel.split("/") or p.name.endswith(".pyc")):
            continue
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(p.read_bytes()).digest())
        n += 1
    return n, h.hexdigest()


def _logical_sqlite_hash(db_path: pathlib.Path) -> tuple[str, dict[str, int]]:
    """Read-only logical hash across the 3 data tables (matches runbook §1.2) + 4-table check."""
    h = hashlib.sha256()
    counts: dict[str, int] = {}
    with contextlib.closing(sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise AssertionError(f"SQLite integrity_check failed for {db_path}: {integrity}")
        tables = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        for tbl in tables:
            counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        for tbl in ("dialogue_turns", "user_profile_facts", "explosion_scores"):
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()]
            order_col = "id" if "id" in cols else "rowid"
            rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
            h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False).encode("utf-8") + b"\n")
    return h.hexdigest()[:16], counts


def _run_jsc_module(js_source: str, *, timeout: int = 30) -> dict:
    """Execute an ES module script under bare macOS `jsc -m` and parse the `__JSON__:` line."""
    with tempfile.TemporaryDirectory() as td:
        script_path = pathlib.Path(td) / "harness.mjs"
        script_path.write_text(js_source, encoding="utf-8")
        proc = subprocess.run(
            [JSC_BIN, "-m", str(script_path)],
            text=True,
            capture_output=True,
            timeout=timeout,
            cwd=str(ROOT),
        )
    if proc.returncode != 0:
        raise AssertionError(
            f"jsc -m failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("__JSON__:"):
            return json.loads(line[len("__JSON__:") :])
    raise AssertionError(f"No __JSON__: output from jsc -m:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


def _check_cubism4_curves_order(motion_data: dict) -> tuple[bool, int | None]:
    curves = motion_data.get("Curves") or []
    n = len(curves)
    p = 0
    while p < n and curves[p].get("Target") == "Model":
        p += 1
    while p < n and curves[p].get("Target") == "Parameter":
        p += 1
    while p < n and curves[p].get("Target") == "PartOpacity":
        p += 1
    return (p == n), (None if p == n else p)


def _motion_curve_values(segments: list) -> list[float]:
    if len(segments) < 2:
        return []
    vals = [float(segments[1])]
    i = 2
    n = len(segments)
    while i < n:
        st = segments[i]
        if st in (0, 2, 3) and i + 2 < n:
            vals.append(float(segments[i + 2]))
            i += 3
        elif st == 1 and i + 6 < n:
            vals.extend((float(segments[i + 2]), float(segments[i + 4]), float(segments[i + 6])))
            i += 7
        else:
            break
    return vals


def _all_14_carrier_moc_paths() -> dict[str, str]:
    """Return {carrierId: absolute .moc3 path} for all 14 carriers from server registry."""
    out: dict[str, str] = {}
    for cid, meta in server.COSTUME_CARRIERS_BY_ID.items():
        cdir = pathlib.Path(server.CARRIER_DIRS_REAL[cid])
        m3 = json.loads((cdir / meta["model3_filename"]).read_text(encoding="utf-8"))
        moc_rel = m3["FileReferences"]["Moc"]
        moc_p = cdir / moc_rel
        if not moc_p.is_file():
            raise AssertionError(f"Missing moc3 for {cid}: {moc_p}")
        out[cid] = str(moc_p)
    return out


class _FakeSocket:
    """In-process fake TCP socket for StudioHandler without binding any network port."""

    def __init__(self, raw_request: bytes):
        self._in = io.BytesIO(raw_request)
        self._out = io.BytesIO()
        self.closed = False

    def makefile(self, mode: str, *args, **kwargs):
        return self._in if "r" in mode else self._out

    def sendall(self, data: bytes):
        self._out.write(data)

    def send(self, data: bytes) -> int:
        self._out.write(data)
        return len(data)

    def settimeout(self, timeout):
        pass

    def close(self):
        self.closed = True

    def raw_response(self) -> bytes:
        return self._out.getvalue()


def _http_dispatch(
    method: str,
    path: str,
    *,
    body: bytes | dict | None = None,
    headers: dict[str, str] | None = None,
    fake_server=None,
) -> tuple[int, dict[str, str], bytes]:
    hdrs = {"Host": "127.0.0.1:8790", "Connection": "close"}
    raw_body = b""
    if isinstance(body, dict):
        raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    elif isinstance(body, (bytes, bytearray)):
        raw_body = bytes(body)
    if raw_body:
        hdrs["Content-Length"] = str(len(raw_body))
    if headers:
        hdrs.update(headers)
    req_lines = [f"{method.upper()} {path} HTTP/1.1"]
    req_lines.extend(f"{k}: {v}" for k, v in hdrs.items())
    raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("utf-8") + raw_body

    sock = _FakeSocket(raw_req)
    srv = fake_server if fake_server is not None else types.SimpleNamespace()
    server.StudioHandler(sock, ("127.0.0.1", 55555), srv)
    resp = sock.raw_response()
    head, _, payload = resp.partition(b"\r\n\r\n")
    head_lines = head.decode("iso-8859-1", errors="replace").split("\r\n")
    status = int(head_lines[0].split(" ", 2)[1])
    resp_headers: dict[str, str] = {}
    for ln in head_lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    if resp_headers.get("transfer-encoding", "").lower() == "chunked":
        decoded = bytearray()
        pos = 0
        while pos < len(payload):
            nl = payload.find(b"\r\n", pos)
            if nl < 0:
                break
            sz = int(payload[pos:nl].split(b";", 1)[0].strip(), 16)
            pos = nl + 2
            if sz == 0:
                break
            decoded.extend(payload[pos : pos + sz])
            pos += sz + 2
        payload = bytes(decoded)
    return status, resp_headers, payload


class _StubLLMClient(llm_client.StatelessLLMClient):
    """In-process deterministic LLM client stub (no network, no .env reads)."""

    def __init__(
        self,
        *,
        mode: str = "mock",
        db_path: str = ":memory:",
        custom_stream_fn=None,
        custom_sync_fn=None,
    ):
        self.mode = mode
        self.db_path = db_path
        self.custom_stream_fn = custom_stream_fn
        self.custom_sync_fn = custom_sync_fn
        self.recorded_calls: list[dict] = []
        self.persona_path = str(STUDIO / "prompts" / "persona.txt")
        self.config_path = llm_client.DEFAULT_LLM_CONFIG_PATH
        self.emotion_map_path = llm_client.DEFAULT_EMOTION_MAP_PATH
        self._persona = (STUDIO / "prompts" / "persona.txt").read_text(encoding="utf-8")

    def get_runtime_config(self) -> llm_client.LLMRuntimeConfig:
        return llm_client.LLMRuntimeConfig(
            provider="mock" if self.mode == "mock" else "openai_compat",
            base_url="https://stub.invalid/v1",
            endpoint="https://stub.invalid/v1/chat/completions",
            model="stub-model",
            temperature=0.65,
            max_tokens=900,
            timeout_s=10.0,
            max_history_turns=12,
            max_segments=6,
            ja_max_chars_hint=90,
            subtitle_fade_delay_ms=420,
            tts_error_hold_ms=2600,
            api_key="stub-key-not-real",
            api_key_configured=(self.mode != "mock"),
            persona_file=str(STUDIO / "prompts" / "persona.txt"),
            error_messages={"upstream_error": "stub error"},
            zh_max_chars_hint=85,
            rag_enabled=False,
            rag_inject_mode="auto",
            rag_token_budget=900,
            memory_backend="sqlite",
            memory_db_path=self.db_path,
        )

    def chat(
        self,
        user_message: str,
        context_messages=(),
        config=None,
        persona_text=None,
        dynamic_context: str = "",
        costume_state=None,
        costume_ledger=None,
    ) -> llm_client.ChatTurnResult:
        cfg = config if config is not None else self.get_runtime_config()
        messages = self._build_chat_messages(
            user_message,
            context_messages,
            cfg,
            persona_text=persona_text,
            dynamic_context=dynamic_context,
        )
        self.recorded_calls.append(
            {
                "kind": "sync",
                "user_message": user_message,
                "dynamic_context": dynamic_context,
                "messages": messages,
                "costume_state": costume_state,
            }
        )
        if self.custom_sync_fn is not None:
            segs, ca = self.custom_sync_fn(user_message, dynamic_context, costume_state, costume_ledger)
        else:
            segs, ca = llm_client.generate_mock_costume_turn(
                user_message,
                costume_state=costume_state,
                ledger=costume_ledger,
                dynamic_context=dynamic_context,
            )
        return llm_client.ChatTurnResult(
            ok=True,
            fallback=False,
            retried=False,
            provider=cfg.provider,
            model=cfg.model,
            segments=segs,
            latency_ms=5,
            costume_action=ca,
        )

    def chat_stream(
        self,
        user_message: str,
        context_messages=(),
        config=None,
        persona_text=None,
        dynamic_context: str = "",
        abort_check=None,
        on_upstream_ready=None,
        client_conn=None,
        costume_state=None,
        costume_ledger=None,
    ):
        cfg = config if config is not None else self.get_runtime_config()
        messages = self._build_chat_messages(
            user_message,
            context_messages,
            cfg,
            persona_text=persona_text,
            dynamic_context=dynamic_context,
        )
        self.recorded_calls.append(
            {
                "kind": "stream",
                "user_message": user_message,
                "dynamic_context": dynamic_context,
                "messages": messages,
                "costume_state": costume_state,
            }
        )
        if callable(on_upstream_ready):
            on_upstream_ready()
        if self.custom_stream_fn is not None:
            segs, ca = self.custom_stream_fn(user_message, dynamic_context, costume_state, costume_ledger)
        else:
            segs, ca = llm_client.generate_mock_costume_turn(
                user_message,
                costume_state=costume_state,
                ledger=costume_ledger,
                dynamic_context=dynamic_context,
            )
        for idx, seg in enumerate(segs):
            yield {"type": "segment", "index": idx, "segment": dict(seg)}
        yield {
            "type": "done",
            "ok": True,
            "fallback": False,
            "retried": False,
            "provider": cfg.provider,
            "model": cfg.model,
            "segments": [dict(seg) for seg in segs],
            "costume_action": ca,
            "latency_ms": 6,
        }


def _make_fake_server(tmp_dir: pathlib.Path, llm_obj: _StubLLMClient):
    db_file = tmp_dir / "isolated_task7_test.sqlite3"
    llm_obj.db_path = str(db_file)
    store = memory_store.SQLiteMemoryStore(db_path=str(db_file), max_turns=12)
    srv = types.SimpleNamespace(
        llm_client=llm_obj,
        memory_store=store,
        rag_retriever=None,
        chat_lock=threading.Lock(),
        chat_epoch=0,
        memory_clear_epoch=0,
        _costume_ledger=server._new_costume_ledger(),
        reserve_extraction_slot=lambda: None,
        release_extraction_slot=lambda: None,
        wait_for_extractions=lambda timeout=2.0: True,
    )
    return srv, db_file


# ---------------------------------------------------------------------------
# AC01: Engineering boundaries, 12 backups, pre_task7 snapshot & legacy compat
# ---------------------------------------------------------------------------

class TestAC01BaselineBoundariesAndLegacyCompat(unittest.TestCase):
    def test_ac01_baseline_backups_and_pre_task7_db_snapshot(self):
        mpath = BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest.keys()), EXPECTED_12_BASELINE_TARGETS)

        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            self.assertNotIn(".env", meta["backup_file"])
            bak = BASELINE_DIR / meta["backup_file"]
            self.assertTrue(bak.is_file(), f"Missing backup file: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, f"Backup not 0444: {bak}")
            raw = bak.read_bytes()
            self.assertEqual(len(raw), meta["bytes"], f"Byte count mismatch: {rel}")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], f"SHA-256 mismatch: {rel}")

        self.assertTrue(PRE_TASK7_DB_BAK.is_file(), f"Missing DB snapshot: {PRE_TASK7_DB_BAK}")
        self.assertEqual(stat.S_IMODE(PRE_TASK7_DB_BAK.stat().st_mode), 0o444)
        logical_sha, counts = _logical_sqlite_hash(PRE_TASK7_DB_BAK)
        self.assertEqual(
            set(counts.keys()),
            {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"},
        )
        self.assertEqual(logical_sha, "1d8389339b0e0007")

    def test_ac01_stdlib_ast_whitelist_8_esm_modules_and_zero_unsafe_html(self):
        local_mods = (
            {p.stem for p in STUDIO.glob("*.py")}
            | {"server", "llm_client", "memory_store", "rag_retriever", "build_knowledge"}
            | {p.stem for p in (STUDIO / "tests").glob("*.py")}
        )
        bad_imports = []
        for py_file in sorted(STUDIO.rglob("*.py")):
            if "__pycache__" in py_file.parts or "backups" in py_file.parts:
                continue
            py_compile.compile(str(py_file), doraise=True)
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                else:
                    names = []
                for name in names:
                    top = name.split(".")[0]
                    if top not in sys.stdlib_module_names and top not in local_mods:
                        bad_imports.append((str(py_file), name))
        self.assertEqual(bad_imports, [], f"Disallowed non-stdlib imports: {bad_imports}")

        self.assertFalse((STUDIO / "package.json").exists())
        js_files = sorted(p.name for p in (STUDIO / "js").glob("*.js"))
        self.assertEqual(tuple(js_files), EXPECTED_8_JS_MODULES)
        for mod_name in EXPECTED_8_JS_MODULES:
            proc = subprocess.run(
                [JSC_BIN, "-m", str(STUDIO / "js" / mod_name)],
                text=True,
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"jsc -m failed on {mod_name}: {proc.stdout}\n{proc.stderr}")

        unsafe_re = re.compile(
            r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment|document\.write|eval)\s*(?:=|\()|\bnew\s+Function\s*\("
        )
        for target in [STUDIO / "index.html", *(STUDIO / "js" / f for f in EXPECTED_8_JS_MODULES)]:
            txt = target.read_text(encoding="utf-8")
            self.assertIsNone(unsafe_re.search(txt), f"Unsafe HTML/eval sink found in {target}")

        current = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").current
        for rel, expected_sha in current(7, UNTOUCHED_CORE_STUDIO_SHA256).items():
            self.assertEqual(_sha256_file(STUDIO / rel), expected_sha, f"Core studio file altered: {rel}")

    def test_ac01_legacy_default_model_sensitive_404_and_readonly_anchors(self):
        status, _, body = _http_dispatch("GET", "/api/model")
        self.assertEqual(status, 200)
        model_meta = json.loads(body.decode("utf-8"))
        self.assertEqual(model_meta["id"], "Megumin_School_Outfit")
        self.assertEqual(model_meta["idleMotion"], "00_Wait_01")
        self.assertEqual(len(model_meta["motions"]), 19)
        self.assertEqual(len(model_meta["expressions"]), 9)
        skill02 = [m for m in model_meta["motions"] if m["name"] == "00_Skill_02"]
        self.assertEqual(len(skill02), 1)
        self.assertEqual(skill02[0]["label"], "爆裂虚脱")

        for forbidden_path in (
            "/.env",
            "/.env.example",
            "/data/memory.sqlite3",
            "/data/backups/task7_baseline/manifest.sha256.json",
            "/data/backups/task7_baseline/server.py.bak",
            "/data/backups/memory.sqlite3.pre_task7.bak",
            "/data/backups/task6_baseline/manifest.sha256.json",
        ):
            st, _, _ = _http_dispatch("GET", forbidden_path)
            self.assertEqual(st, 404, f"Sensitive path must return 404: {forbidden_path} -> {st}")

        self.assertEqual(len(READONLY_59_ANCHORS), 59)
        for rel, sha in READONLY_59_ANCHORS.items():
            self.assertEqual(_sha256_file(ROOT / rel), sha, f"Readonly anchor altered: {rel}")

        self.assertEqual(
            _tree_digest(ROOT / "tools" / "task6", skip_pycache=True),
            TOOLS_TASK6_DIGEST,
            "tools/task6 altered",
        )
        for rel, exp in LOCKED_14_MODELS.items():
            self.assertEqual(_tree_digest(CLASSIFIED_MEGUMIN / rel), exp, f"classified model altered: {rel}")


# ---------------------------------------------------------------------------
# AC02: 11-outfit catalog, /api/costumes, /api/model queries, safe /models/
# ---------------------------------------------------------------------------

class TestAC02CostumeCatalogAndSafeAssetRoutes(unittest.TestCase):
    def test_ac02_costumes_catalog_and_model_metadata_queries(self):
        status, _, body = _http_dispatch("GET", "/api/costumes")
        self.assertEqual(status, 200)
        cat = json.loads(body.decode("utf-8"))
        self.assertEqual(cat["default_outfit"], "school_outfit")
        self.assertEqual(
            cat["standard_default_slots"],
            {"headgear": "none", "cape": "off", "eyepatch": "off"},
        )
        self.assertEqual(len(cat["outfits"]), 11)
        self.assertEqual(tuple(o["id"] for o in cat["outfits"]), EXPECTED_11_OUTFIT_IDS)
        self.assertEqual(len(cat["carriers"]), 14)
        self.assertEqual(len(cat["vfx_presets"]), 5)
        self.assertEqual(tuple(v["id"] for v in cat["vfx_presets"]), EXPECTED_5_VFX_PRESETS)

        # Query every outfit via ?costume=<id>
        for outfit in cat["outfits"]:
            st, _, raw = _http_dispatch("GET", f"/api/model?costume={urllib.parse.quote(outfit['id'])}")
            self.assertEqual(st, 200, f"/api/model?costume={outfit['id']} -> {st}")
            m = json.loads(raw.decode("utf-8"))
            self.assertEqual(m["outfitId"], outfit["id"])
            self.assertEqual(m["id"], outfit["default_carrier"])
            self.assertTrue(m["modelUrl"].startswith(f"/models/{outfit['default_carrier']}/"))
            self.assertEqual(len(m["expressions"]), 9)
            expected_m_cnt = 20 if outfit["default_carrier"] in (
                "Megumin_Standard_BeastEars_Variant",
                "Megumin_Evening_Dress_Star_Show",
            ) else 19
            self.assertEqual(len(m["motions"]), expected_m_cnt)

        # Query every carrier via ?carrier=<id> AND ?costume=<outfit>&carrier=<id>
        for cid, cmeta in cat["carriers"].items():
            for q in (
                f"/api/model?carrier={urllib.parse.quote(cid)}",
                f"/api/model?costume={urllib.parse.quote(cmeta['outfit_id'])}&carrier={urllib.parse.quote(cid)}",
            ):
                st, _, raw = _http_dispatch("GET", q)
                self.assertEqual(st, 200, f"{q} -> {st}")
                m = json.loads(raw.decode("utf-8"))
                self.assertEqual(m["id"], cid)
                self.assertEqual(m["outfitId"], cmeta["outfit_id"])
                mnames = {x["name"] for x in m["motions"]}
                if cid == "Megumin_Standard_BeastEars_Variant":
                    self.assertIn("00_Excite_02", mnames)
                    self.assertEqual(len(m["motions"]), 20)
                elif cid == "Megumin_Evening_Dress_Star_Show":
                    self.assertIn("102_めぐみん", mnames)
                    self.assertEqual(len(m["motions"]), 20)
                else:
                    self.assertEqual(len(m["motions"]), 19)

        # Unknown & cross-outfit/carrier mismatches must 404
        for bad_q in (
            "/api/model?costume=nonexistent_outfit",
            "/api/model?carrier=Megumin_Nonexistent",
            "/api/model?costume=maid&carrier=Megumin_School_Outfit",
            "/api/model?costume=standard&carrier=Megumin_Maid_Matching_Pose",
            "/api/model?costume=swimsuit&carrier=Megumin_Standard",
        ):
            st, _, _ = _http_dispatch("GET", bad_q)
            self.assertEqual(st, 404, f"Expected 404 for {bad_q}, got {st}")

    def test_ac02_all_14_models_static_assets_and_double_dot_filenames(self):
        cat = server.build_costumes_catalog_payload()
        self.assertEqual(len(cat["carriers"]), 14)

        for cid, cmeta in cat["carriers"].items():
            # Request .model3.json via BOTH /models/ and /model/ aliases
            model_url = cmeta["model_url"]
            self.assertTrue(model_url.startswith(f"/models/{cid}/"))
            alias_url = "/model/" + model_url[len("/models/") :]

            st1, _, b1 = _http_dispatch("GET", model_url)
            st2, _, b2 = _http_dispatch("GET", alias_url)
            self.assertEqual(st1, 200, f"GET {model_url} -> {st1}")
            self.assertEqual(st2, 200, f"GET {alias_url} -> {st2}")
            self.assertEqual(b1, b2)
            m3 = json.loads(b1.decode("utf-8"))
            refs = m3["FileReferences"]

            # .moc3 (including double-dot `..moc3`, `'`, `]`)
            moc_url = f"/models/{cid}/{urllib.parse.quote(refs['Moc'], safe='/')}"
            st_moc, _, b_moc = _http_dispatch("GET", moc_url)
            self.assertEqual(st_moc, 200, f"GET {moc_url} -> {st_moc}")
            self.assertEqual(b_moc[:4], b"MOC3")

            # .physics3.json (including double-dot `..physics3.json`)
            phys_url = f"/models/{cid}/{urllib.parse.quote(refs['Physics'], safe='/')}"
            st_p, _, b_p = _http_dispatch("GET", phys_url)
            self.assertEqual(st_p, 200, f"GET {phys_url} -> {st_p}")
            json.loads(b_p.decode("utf-8"))

            # Textures
            for tex_rel in refs["Textures"]:
                tex_url = f"/models/{cid}/{urllib.parse.quote(tex_rel, safe='/')}"
                st_t, _, b_t = _http_dispatch("GET", tex_url)
                self.assertEqual(st_t, 200, f"GET {tex_url} -> {st_t}")
                self.assertEqual(b_t[:8], PNG_SIG, f"Invalid PNG for {tex_url}")

            # Sample motion + exclusive motions (including Japanese filename `102_めぐみん.motion3.json`)
            for mfile in ["motions/00_Wait_01.motion3.json", "motions/00_Skill_02.motion3.json"]:
                m_url = f"/models/{cid}/{urllib.parse.quote(mfile, safe='/')}"
                st_m, _, b_m = _http_dispatch("GET", m_url)
                self.assertEqual(st_m, 200, f"GET {m_url} -> {st_m}")
                json.loads(b_m.decode("utf-8"))

            for excl in cmeta.get("exclusive_motions", ()):
                ex_rel = f"motions/{excl}.motion3.json"
                ex_url = f"/models/{cid}/{urllib.parse.quote(ex_rel, safe='/')}"
                st_e, _, b_e = _http_dispatch("GET", ex_url)
                self.assertEqual(st_e, 200, f"GET {ex_url} -> {st_e}")
                json.loads(b_e.decode("utf-8"))

    def test_ac02_native5_in_memory_normalization_and_maid_moc3_patch(self):
        # All 5 native full-body models must receive Cubism-4-sorted Curves & >=0.5 resting arm order in memory
        for cid in sorted(server.NATIVE5_CARRIER_IDS):
            cdir = pathlib.Path(server.CARRIER_DIRS_REAL[cid])
            for mpath in sorted((cdir / "motions").glob("*.motion3.json")):
                rel = f"motions/{mpath.name}"
                url = f"/models/{cid}/{urllib.parse.quote(rel, safe='/')}"
                st, hdrs, raw = _http_dispatch("GET", url)
                self.assertEqual(st, 200, f"{url} -> {st}")
                self.assertEqual(int(hdrs["content-length"]), len(raw))
                doc = json.loads(raw.decode("utf-8"))
                ordered, bad_idx = _check_cubism4_curves_order(doc)
                self.assertTrue(ordered, f"{cid}/{mpath.name} Curves unsorted at index {bad_idx}")

                req_arms = server.ARM_ORDER_05_FIXES.get(mpath.name)
                if req_arms:
                    curves = doc.get("Curves") or []
                    for pid in req_arms:
                        matches = [c for c in curves if c.get("Target") == "Parameter" and c.get("Id") == pid]
                        self.assertTrue(matches, f"{cid}/{mpath.name} missing {pid}")
                        vals = _motion_curve_values(matches[0].get("Segments") or [])
                        self.assertTrue(
                            vals and all(v >= 0.5 - 1e-6 for v in vals),
                            f"{cid}/{mpath.name} {pid} values not >= 0.5: {vals}",
                        )

        # Maid .moc3 ArtMesh240 DrawOrder must be 810.0 in HTTP memory response while disk stays 710.0
        maid_disk = (
            CLASSIFIED_MEGUMIN
            / "03_Event_Limited"
            / "Megumin_Maid_Matching_Pose"
            / "Matching pose] Megumi.moc3"
        )
        disk_raw = maid_disk.read_bytes()
        disk_val = struct.unpack_from("<f", disk_raw, server.MAID_ARTMESH240_OFFSET)[0]
        self.assertAlmostEqual(disk_val, 710.0, places=3)

        st, hdrs, http_raw = _http_dispatch(
            "GET",
            "/models/Megumin_Maid_Matching_Pose/Matching%20pose%5D%20Megumi.moc3",
        )
        self.assertEqual(st, 200)
        self.assertEqual(int(hdrs["content-length"]), len(http_raw))
        self.assertEqual(len(http_raw), len(disk_raw))
        http_val = struct.unpack_from("<f", http_raw, server.MAID_ARTMESH240_OFFSET)[0]
        self.assertAlmostEqual(http_val, 810.0, places=3)
        # Only the 4 bytes at MAID_ARTMESH240_OFFSET may differ!
        self.assertEqual(http_raw[: server.MAID_ARTMESH240_OFFSET], disk_raw[: server.MAID_ARTMESH240_OFFSET])
        self.assertEqual(
            http_raw[server.MAID_ARTMESH240_OFFSET + 4 :],
            disk_raw[server.MAID_ARTMESH240_OFFSET + 4 :],
        )
        # Disk remains untouched
        self.assertAlmostEqual(
            struct.unpack_from("<f", maid_disk.read_bytes(), server.MAID_ARTMESH240_OFFSET)[0],
            710.0,
            places=3,
        )

    def test_ac02_path_traversal_and_non_whitelist_rejected_404(self):
        attacks = (
            "/models/Megumin_Standard/../Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json",
            "/models/Megumin_Standard/%2e%2e/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json",
            "/models/Megumin_Standard/%252e%252e/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json",
            "/models/Megumin_Standard/motions/../../../../../etc/passwd",
            "/models/Megumin_Standard/motions/..%2f..%2fMegumin_Live2D_Studio/.env",
            "/models/Megumin_Standard/motions%5c00_Wait_01.motion3.json",
            "/models/Megumin_Standard/motions/00_Wait_01.motion3.json%00.png",
            "/models/Megumin_Standard/Megumin%20(Standard).moc3.bak",
            "/models/Megumin_Standard/secret.py",
            "/models/Megumin_Standard/data.sqlite3",
            "/models/Megumin_Standard/readme.txt",
            "/models/Megumin_Standard/",
            "/models/Megumin_Unknown_Carrier/Megumin.model3.json",
            "/model/Megumin_Standard/%2e%2e/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json",
        )
        for atk in attacks:
            st, _, _ = _http_dispatch("GET", atk)
            self.assertEqual(st, 404, f"Expected 404 for adversarial path {atk}, got {st}")


# ---------------------------------------------------------------------------
# AC03: Standard 3-slot accessory state machine & 12-combo real Core masks
# ---------------------------------------------------------------------------

class TestAC03StandardSlotStateMachineAndCoreMasks(unittest.TestCase):
    def test_ac03_slot_transition_matrix_and_12_carrier_combos(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{
  DEFAULT_STANDARD_SLOTS,
  STANDARD_SLOT_EDGES,
  planSlotTransition,
  resolveStandardCarrierAndMask,
}} from {json.dumps(stage_mod)};

const headgears = ['none', 'wizard_hat', 'beast_ears'];
const binaries = ['off', 'on'];
const transitions = [];
const combos = [];

for (const h of headgears) {{
  for (const c of binaries) {{
    for (const e of binaries) {{
      const st = {{ headgear: h, cape: c, eyepatch: e }};
      const res = resolveStandardCarrierAndMask(st);
      combos.push({{ state: st, resolved: res }});

      for (const th of headgears) {{
        transitions.push({{ from: st, slot: 'headgear', to: th, plan: planSlotTransition(st, 'headgear', th) }});
      }}
      for (const tc of binaries) {{
        transitions.push({{ from: st, slot: 'cape', to: tc, plan: planSlotTransition(st, 'cape', tc) }});
      }}
      for (const te of binaries) {{
        transitions.push({{ from: st, slot: 'eyepatch', to: te, plan: planSlotTransition(st, 'eyepatch', te) }});
      }}
    }}
  }}
}}

const invalids = [
  planSlotTransition(DEFAULT_STANDARD_SLOTS, 'hat', 'on'),
  planSlotTransition(DEFAULT_STANDARD_SLOTS, 'headgear', 'crown'),
  planSlotTransition(DEFAULT_STANDARD_SLOTS, 'cape', 'maybe'),
  planSlotTransition(DEFAULT_STANDARD_SLOTS, 'eyepatch', 'half'),
  planSlotTransition(DEFAULT_STANDARD_SLOTS, '', 'on'),
];

print("__JSON__:" + JSON.stringify({{
  defaultSlots: DEFAULT_STANDARD_SLOTS,
  edges: STANDARD_SLOT_EDGES,
  combos,
  transitions,
  invalids,
}}));
"""
        data = _run_jsc_module(js)
        self.assertEqual(data["defaultSlots"], {"headgear": "none", "cape": "off", "eyepatch": "off"})
        self.assertEqual(len(data["combos"]), 12)
        self.assertEqual(len(data["transitions"]), 12 * (3 + 2 + 2))

        for inv in data["invalids"]:
            self.assertFalse(inv["ok"], f"Invalid slot transition should fail: {inv}")

        # Verify all 84 valid transitions
        via_none_count = 0
        for item in data["transitions"]:
            fr = item["from"]
            slot = item["slot"]
            to = item["to"]
            plan = item["plan"]
            self.assertTrue(plan["ok"], f"Valid transition failed: {item}")
            cur_val = fr[slot]
            if cur_val == to:
                self.assertEqual(plan["reason"], "noop")
                self.assertEqual(plan["steps"], [])
            elif slot == "headgear" and {cur_val, to} == {"wizard_hat", "beast_ears"}:
                via_none_count += 1
                self.assertEqual(plan["reason"], "via_none")
                self.assertEqual(len(plan["steps"]), 2)
                self.assertEqual(plan["steps"][0], {"slot": "headgear", "from": cur_val, "to": "none"})
                self.assertEqual(plan["steps"][1], {"slot": "headgear", "from": "none", "to": to})
            else:
                self.assertEqual(plan["reason"], "direct")
                self.assertEqual(len(plan["steps"]), 1)
                self.assertEqual(plan["steps"][0], {"slot": slot, "from": cur_val, "to": to})
            self.assertEqual(plan["nextState"][slot], to)
        self.assertEqual(via_none_count, 8)  # 4 (cape×eyepatch) × 2 directions

        # Verify exact 12-combo carrier & mask matrix
        expected_12 = {
            ("none", "off", "off"): ("Megumin_No_Hat_or_Cape", False, False, False, False),
            ("none", "on", "off"): ("Megumin_Standard", True, False, False, False),
            ("wizard_hat", "off", "off"): ("Megumin_Standard", False, True, False, False),
            ("wizard_hat", "on", "off"): ("Megumin_Standard", False, False, False, False),
            ("beast_ears", "off", "off"): ("Megumin_Standard_BeastEars_Variant", False, True, False, False),
            ("beast_ears", "on", "off"): ("Megumin_Standard_BeastEars_Variant", False, False, False, False),
            ("none", "off", "on"): ("Megumin_Standard_Eyepatch", True, True, False, False),
            ("none", "on", "on"): ("Megumin_Standard_Eyepatch", True, False, False, False),
            ("wizard_hat", "off", "on"): ("Megumin_Standard_Eyepatch", False, True, False, False),
            ("wizard_hat", "on", "on"): ("Megumin_Standard_Eyepatch", False, False, False, False),
            ("beast_ears", "off", "on"): ("Megumin_Standard_BeastEars_Variant", False, True, True, True),
            ("beast_ears", "on", "on"): ("Megumin_Standard_BeastEars_Variant", False, False, True, True),
        }
        for entry in data["combos"]:
            st = entry["state"]
            res = entry["resolved"]
            key = (st["headgear"], st["cape"], st["eyepatch"])
            exp_cid, exp_hat, exp_cape, exp_eye, exp_attach = expected_12[key]
            self.assertEqual(res["carrierId"], exp_cid, f"Carrier mismatch for {key}")
            if st["eyepatch"] == "off":
                self.assertNotEqual(res["carrierId"], "Megumin_Standard_Eyepatch")
            self.assertEqual(bool(res["hideHatPart"]), exp_hat, f"hideHatPart mismatch for {key}")
            self.assertEqual(bool(res["hideCapeMeshes"]), exp_cape, f"hideCapeMeshes mismatch for {key}")
            self.assertEqual(bool(res["hideLeftEyeMeshes"]), exp_eye, f"hideLeftEyeMeshes mismatch for {key}")
            self.assertEqual(bool(res["attachEyepatchMesh"]), exp_attach, f"attachEyepatchMesh mismatch for {key}")

    def test_ac03_real_cubism_core_masks_and_eyepatch_companion_sync(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        moc_map = _all_14_carrier_moc_paths()
        std_4 = {
            k: moc_map[k]
            for k in (
                "Megumin_No_Hat_or_Cape",
                "Megumin_Standard",
                "Megumin_Standard_Eyepatch",
                "Megumin_Standard_BeastEars_Variant",
            )
        }
        js = f"""
import {{
  CAPE_10_ARTMESH_IDS,
  EYE_L_13_ARTMESH_IDS,
  CANVAS_ORIGIN_X,
  CANVAS_ORIGIN_Y,
  resolveStandardCarrierAndMask,
  MeguminLive2DStage,
}} from {json.dumps(stage_mod)};

load({json.dumps(str(CORE_JS))});
if (typeof drainMicrotasks === "function") drainMicrotasks();

function loadCore(p) {{
  const raw = readFile(p, "binary");
  const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
  const moc = Live2DCubismCore.Moc.fromArrayBuffer(ab);
  const m = Live2DCubismCore.Model.fromMoc(moc);
  m.update();
  return m;
}}

const paths = {json.dumps(std_4)};
const mStd = loadCore(paths.Megumin_Standard);
const mEye = loadCore(paths.Megumin_Standard_Eyepatch);
const mBeast = loadCore(paths.Megumin_Standard_BeastEars_Variant);
const mBare = loadCore(paths.Megumin_No_Hat_or_Cape);

// 1. Standard carrier: hideHatPart + hideCapeMeshes
const stage = new MeguminLive2DStage();
const cmStd = {{ _model: mStd }};
stage._lastCoreModel = cmStd;
stage._bindModelMaskingIndices(cmStd);
stage._slotMaskState = {{
  hideHatPart: true,
  hideCapeMeshes: true,
  hideLeftEyeMeshes: false,
  attachEyepatchMesh: false,
}};
stage._applyPreCoreUpdateMasksAndCapture(cmStd);
mStd.update();
stage.applyPostCoreUpdateMasks(cmStd);

const hatPartIdx = mStd.parts.ids.indexOf('PartsHat');
const hatOpacityAfter = mStd.parts.opacities[hatPartIdx];
let capeAllZero = true;
let capeFound = 0;
for (const cid of CAPE_10_ARTMESH_IDS) {{
  const di = mStd.drawables.ids.indexOf(cid);
  if (di >= 0) {{
    capeFound += 1;
    if (mStd.drawables.opacities[di] !== 0 || (mStd.drawables.dynamicFlags[di] & 1) !== 0) {{
      capeAllZero = false;
    }}
  }}
}}
const nonCapeVisibleCount = Array.from(mStd.drawables.opacities).filter((v) => v > 0.01).length;

// 2. Eyepatch carrier: ArtMesh144 present (20 verts, 72 indices) and visible; PartEyeL meshes absent
const epArtIdx = mEye.drawables.ids.indexOf('ArtMesh144');
const epVerts = epArtIdx >= 0 ? mEye.drawables.vertexPositions[epArtIdx].length : 0;
const epIndices = epArtIdx >= 0 ? mEye.drawables.indices[epArtIdx].length : 0;
const epOpacity = epArtIdx >= 0 ? mEye.drawables.opacities[epArtIdx] : 0;
const eyeLInEyepatch = EYE_L_13_ARTMESH_IDS.filter((id) => mEye.drawables.ids.includes(id)).length;

// 3. BeastEars + eyepatch:'on' -> 13 PartEyeL meshes hidden + companion ArtMesh144 11-bone sync (0.00 drift)
const stageB = new MeguminLive2DStage();
const cmBeast = {{ _model: mBeast }};
stageB._lastCoreModel = cmBeast;
for (let i = 0; i < mBeast.parameters.ids.length; i++) {{
  stageB._paramIndexById.set(mBeast.parameters.ids[i], i);
}}
stageB._bindModelMaskingIndices(cmBeast);
const resBeastEp = resolveStandardCarrierAndMask({{ headgear: 'beast_ears', cape: 'on', eyepatch: 'on' }});
stageB._slotMaskState = {{
  hideHatPart: resBeastEp.hideHatPart,
  hideCapeMeshes: resBeastEp.hideCapeMeshes,
  hideLeftEyeMeshes: resBeastEp.hideLeftEyeMeshes,
  attachEyepatchMesh: resBeastEp.attachEyepatchMesh,
}};

// Inject real Eyepatch coreModel into companion cache identically to _ensureEyepatchOverlayReady
const mEyeComp = loadCore(paths.Megumin_Standard_Eyepatch);
const bone11 = [
  'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_ANGLE_Z',
  'PARAM_BODY_ANGLE_X', 'PARAM_BODY_ANGLE_Y', 'PARAM_BODY_ANGLE_Z',
  'PARAM_BREATH', 'PARAM_BASE_X', 'PARAM_BASE_Y',
  'PARAM_BODY_X', 'PARAM_BODY_Y',
];
stageB._eyepatchCache.coreModel = mEyeComp;
stageB._eyepatchCache.drawableIdx = mEyeComp.drawables.ids.indexOf('ArtMesh144');
stageB._eyepatchCache.ready = true;
for (let i = 0; i < bone11.length; i++) {{
  stageB._eyepatchCache.bone11DstIdx[i] = mEyeComp.parameters.ids.indexOf(bone11[i]);
}}

// Drive head turn + body tilt + blink on BeastEars
const poseVals = {{
  PARAM_ANGLE_X: 25.0,
  PARAM_ANGLE_Y: -15.0,
  PARAM_ANGLE_Z: 12.0,
  PARAM_BODY_ANGLE_X: 6.0,
  PARAM_BODY_ANGLE_Y: -4.0,
  PARAM_BODY_ANGLE_Z: 3.0,
  PARAM_BREATH: 0.7,
  PARAM_EYE_L_OPEN: 1.0,
}};
for (const [pid, val] of Object.entries(poseVals)) {{
  const bi = mBeast.parameters.ids.indexOf(pid);
  if (bi >= 0) mBeast.parameters.values[bi] = val;
}}
stageB._applyPreCoreUpdateMasksAndCapture(cmBeast);
mBeast.update();
stageB.applyPostCoreUpdateMasks(cmBeast);

let eyeLAllHidden = true;
let eyeLFound = 0;
for (const eid of EYE_L_13_ARTMESH_IDS) {{
  const di = mBeast.drawables.ids.indexOf(eid);
  if (di >= 0) {{
    eyeLFound += 1;
    if (mBeast.drawables.opacities[di] !== 0 || (mBeast.drawables.dynamicFlags[di] & 1) !== 0) {{
      eyeLAllHidden = false;
    }}
  }}
}}
const vertsOpen = Array.from(stageB._eyepatchCache.vertices);

// Compare against independent ground-truth Eyepatch model driven with identical 11 bone params
const mEyeTruth = loadCore(paths.Megumin_Standard_Eyepatch);
for (const [pid, val] of Object.entries(poseVals)) {{
  if (pid === 'PARAM_EYE_L_OPEN') continue;
  const ti = mEyeTruth.parameters.ids.indexOf(pid);
  if (ti >= 0) mEyeTruth.parameters.values[ti] = val;
}}
mEyeTruth.update();
const truthRaw = mEyeTruth.drawables.vertexPositions[mEyeTruth.drawables.ids.indexOf('ArtMesh144')];
let maxSyncErr = 0;
for (let i = 0; i < truthRaw.length; i += 2) {{
  const tx = truthRaw[i] + CANVAS_ORIGIN_X;
  const ty = CANVAS_ORIGIN_Y - truthRaw[i + 1];
  maxSyncErr = Math.max(maxSyncErr, Math.abs(vertsOpen[i] - tx), Math.abs(vertsOpen[i + 1] - ty));
}}

// Blink PARAM_EYE_L_OPEN: 1.0 -> 0.0 must cause 0.00 drift on companion eyepatch
mBeast.parameters.values[mBeast.parameters.ids.indexOf('PARAM_EYE_L_OPEN')] = 0.0;
stageB._applyPreCoreUpdateMasksAndCapture(cmBeast);
mBeast.update();
stageB.applyPostCoreUpdateMasks(cmBeast);
const vertsClosed = Array.from(stageB._eyepatchCache.vertices);
let maxBlinkDrift = 0;
for (let i = 0; i < vertsOpen.length; i++) {{
  maxBlinkDrift = Math.max(maxBlinkDrift, Math.abs(vertsOpen[i] - vertsClosed[i]));
}}

print("__JSON__:" + JSON.stringify({{
  bareDrawables: mBare.drawables.count,
  hatPartIdx,
  hatOpacityAfter,
  capeFound,
  capeAllZero,
  nonCapeVisibleCount,
  epArtIdx,
  epVerts,
  epIndices,
  epOpacity,
  eyeLInEyepatch,
  eyeLFound,
  eyeLAllHidden,
  maxSyncErr,
  maxBlinkDrift,
}}));
"""
        r = _run_jsc_module(js)
        self.assertGreater(r["bareDrawables"], 100)
        self.assertGreaterEqual(r["hatPartIdx"], 0)
        self.assertEqual(r["hatOpacityAfter"], 0.0)
        self.assertEqual(r["capeFound"], 10)
        self.assertTrue(r["capeAllZero"], "Not all 10 cape meshes were masked")
        self.assertGreaterEqual(r["nonCapeVisibleCount"], 75)
        self.assertGreaterEqual(r["epArtIdx"], 0)
        self.assertEqual(r["epVerts"], 40)  # 20 vertices × 2 coords
        self.assertEqual(r["epIndices"], 72)
        self.assertGreater(r["epOpacity"], 0.9)
        self.assertEqual(r["eyeLFound"], 13)
        self.assertTrue(r["eyeLAllHidden"], "Not all 13 PartEyeL meshes were hidden on BeastEars")
        self.assertLess(r["maxSyncErr"], 1e-4, f"Companion eyepatch vertex sync error too high: {r['maxSyncErr']}")
        self.assertLess(r["maxBlinkDrift"], 1e-6, f"Blink caused eyepatch drift: {r['maxBlinkDrift']}")


# ---------------------------------------------------------------------------
# AC04: 14-model PHYSICS_PROFILES, dynamic slot mask & <0.15ms/frame zero-GC
# ---------------------------------------------------------------------------

class TestAC04PhysicsProfilesAndZeroGcBudget(unittest.TestCase):
    def test_ac04_14_models_real_moc3_physics_profiles_and_displacement(self):
        phys_mod = str(STUDIO / "js" / "physics-engine.js")
        mc_mod = str(STUDIO / "js" / "motion-choreography.js")
        moc_map = _all_14_carrier_moc_paths()

        js = f"""
import {{
  MAX_BODY_DOFS,
  PHYSICS_PROFILES,
  PHYSICS_PRESETS,
  MeguminPhysicsEngine,
}} from {json.dumps(phys_mod)};
import {{
  PHYSICS_OUTPUT_PARAM_IDS,
  classifyParameterRole,
}} from {json.dumps(mc_mod)};

load({json.dumps(str(CORE_JS))});
if (typeof drainMicrotasks === "function") drainMicrotasks();

const mocPaths = {json.dumps(moc_map)};
const profileReport = {{}};
const allDeclaredParams = new Set();

function makeCoreAdapter(coreModel) {{
  const map = new Map();
  const ids = coreModel.parameters.ids;
  const mins = coreModel.parameters.minimumValues;
  const maxs = coreModel.parameters.maximumValues;
  const defs = coreModel.parameters.defaultValues;
  for (let i = 0; i < ids.length; i++) {{
    map.set(ids[i], {{ index: i, id: ids[i], min: mins[i], max: maxs[i], defaultValue: defs[i] }});
  }}
  return {{
    map,
    cm: {{
      _model: coreModel,
      getParameterValueByIndex: (idx) => coreModel.parameters.values[idx],
      setParameterValueByIndex: (idx, v) => {{ coreModel.parameters.values[idx] = v; }},
    }},
  }};
}}

function measureParamDisplacement(coreModel, pIdx) {{
  const vals = coreModel.parameters.values;
  const orig = vals[pIdx];
  const mn = coreModel.parameters.minimumValues[pIdx];
  const mx = coreModel.parameters.maximumValues[pIdx];
  vals[pIdx] = mn;
  coreModel.update();
  const snapMin = [];
  for (let d = 0; d < coreModel.drawables.count; d++) {{
    snapMin.push(new Float32Array(coreModel.drawables.vertexPositions[d]));
  }}
  vals[pIdx] = mx;
  coreModel.update();
  let maxDisp = 0;
  for (let d = 0; d < coreModel.drawables.count; d++) {{
    const a = snapMin[d];
    const b = coreModel.drawables.vertexPositions[d];
    for (let k = 0; k < a.length; k += 2) {{
      const dx = b[k] - a[k];
      const dy = b[k + 1] - a[k + 1];
      const dist = Math.hypot(dx, dy);
      if (dist > maxDisp) maxDisp = dist;
    }}
  }}
  vals[pIdx] = orig;
  coreModel.update();
  return maxDisp;
}}

let legHalfSpan10Count = 0;
let legMaxAbsOut = 0;
let kimonoSleeveRms = 0;
let presetRms = {{}};
let stdMaskCounts = {{}};

for (const [cid, mpath] of Object.entries(mocPaths)) {{
  const profile = PHYSICS_PROFILES[cid];
  if (!profile) throw new Error("Missing PHYSICS_PROFILES entry for " + cid);
  const raw = readFile(mpath, "binary");
  const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
  const moc = Live2DCubismCore.Moc.fromArrayBuffer(ab);
  const model = Live2DCubismCore.Model.fromMoc(moc);
  model.update();

  const {{ map, cm }} = makeCoreAdapter(model);
  const missing = [];
  const directNotInUnion = [];
  const additiveInUnion = [];
  const zeroDisp = [];
  for (const b of profile.bodies) {{
    allDeclaredParams.add(b.paramId);
    const info = map.get(b.paramId);
    if (!info) {{
      missing.push(b.paramId);
    }} else {{
      const disp = measureParamDisplacement(model, info.index);
      if (!(disp > 0.01)) zeroDisp.push([b.paramId, disp]);
    }}
    if (b.mode === 'direct') {{
      if (!PHYSICS_OUTPUT_PARAM_IDS.has(b.paramId) || classifyParameterRole(b.paramId) !== 'physics') {{
        directNotInUnion.push(b.paramId);
      }}
    }} else if (b.mode === 'additive') {{
      if (PHYSICS_OUTPUT_PARAM_IDS.has(b.paramId)) {{
        additiveInUnion.push(b.paramId);
      }}
    }}
  }}

  const eng = new MeguminPhysicsEngine(map);
  eng.setProfile(cid, cm);
  eng.setConfig({{ physicsPreset: 'dramatic', physicsGain: 1.0, breezeAmp: 1.0 }});

  if (cid === 'Megumin_Legendary_Adventurer') {{
    for (let i = 0; i < eng._activeBodyCount; i++) {{
      if (Math.abs(eng._bodyHalfSpan[i] - 10.0) < 1e-6) legHalfSpan10Count += 1;
    }}
  }}

  let nanCount = 0;
  let oobCount = 0;
  const idxAngleX = model.parameters.ids.indexOf('PARAM_ANGLE_X');
  const idxBodyX = model.parameters.ids.indexOf('PARAM_BODY_ANGLE_X');
  const idxBreath = model.parameters.ids.indexOf('PARAM_BREATH');
  const idxArmL = model.parameters.ids.indexOf('PARAM_ARM_L_01');
  const idxArmR = model.parameters.ids.indexOf('PARAM_ARM_R_01');
  let sleeveSqSum = 0;
  const idxSleeve = model.parameters.ids.indexOf('PARAM_SLEEVE_SHAKE');

  for (let f = 0; f < 180; f++) {{
    const t = f / 60;
    if (idxAngleX >= 0) model.parameters.values[idxAngleX] = 22 * Math.sin(t * 5.2);
    if (idxBodyX >= 0) model.parameters.values[idxBodyX] = 8 * Math.sin(t * 3.1);
    if (idxBreath >= 0) model.parameters.values[idxBreath] = 0.5 + 0.5 * Math.sin(t * 2.0);
    if (idxArmL >= 0) model.parameters.values[idxArmL] = 10 * Math.sin(t * 4.5);
    if (idxArmR >= 0) model.parameters.values[idxArmR] = -10 * Math.sin(t * 4.5);
    eng.stepPostPhysics(cm, 1 / 60, {{ physicsEnabled: true, ambientGate: 1.0, dragging: false }});
    for (let i = 0; i < eng._activeBodyCount; i++) {{
      const pi = eng._bodyIdx[i];
      if (pi >= 0) {{
        const v = model.parameters.values[pi];
        if (!Number.isFinite(v)) nanCount += 1;
        if (v < model.parameters.minimumValues[pi] - 1e-4 || v > model.parameters.maximumValues[pi] + 1e-4) {{
          oobCount += 1;
        }}
        if (cid === 'Megumin_Legendary_Adventurer' && eng._bodyHalfSpan[i] > 5) {{
          legMaxAbsOut = Math.max(legMaxAbsOut, Math.abs(v));
        }}
      }}
    }}
    if (cid === 'Megumin_New_Year_Kimono' && idxSleeve >= 0) {{
      const sv = model.parameters.values[idxSleeve];
      sleeveSqSum += sv * sv;
    }}
  }}
  if (cid === 'Megumin_New_Year_Kimono') {{
    kimonoSleeveRms = Math.sqrt(sleeveSqSum / 180);
  }}

  if (cid === 'Megumin_School_Outfit') {{
    for (const presetId of ['native', 'silky', 'airy', 'dramatic']) {{
      const e2 = new MeguminPhysicsEngine(map);
      e2.setProfile(cid, cm);
      e2.setConfig({{ physicsPreset: presetId, physicsGain: PHYSICS_PRESETS[presetId].defaultPhysicsGain, breezeAmp: 1.0 }});
      let sq = 0;
      for (let f = 0; f < 180; f++) {{
        const t = f / 60;
        if (idxAngleX >= 0) model.parameters.values[idxAngleX] = 20 * Math.sin(t * 5.0);
        if (idxBodyX >= 0) model.parameters.values[idxBodyX] = 7 * Math.sin(t * 3.0);
        e2.stepPostPhysics(cm, 1 / 60, {{ physicsEnabled: true, ambientGate: 1.0 }});
        for (let i = 0; i < e2._activeBodyCount; i++) {{
          sq += e2._lastOut[i] * e2._lastOut[i];
        }}
      }}
      presetRms[presetId] = Math.sqrt(sq / (180 * e2._activeBodyCount));
    }}
  }}

  if (cid === 'Megumin_Standard') {{
    eng.setSlotMask({{ hideHatPart: false, hideCapeMeshes: false }}, cm);
    stdMaskCounts.allOn = eng.getActiveProfileInfo().activeDofs;
    eng.setSlotMask({{ hideHatPart: true, hideCapeMeshes: false }}, cm);
    stdMaskCounts.noHat = eng.getActiveProfileInfo().activeDofs;
    eng.setSlotMask({{ hideHatPart: true, hideCapeMeshes: true }}, cm);
    stdMaskCounts.noHatNoCape = eng.getActiveProfileInfo().activeDofs;
  }}

  profileReport[cid] = {{
    dofs: profile.bodies.length,
    missing,
    directNotInUnion,
    additiveInUnion,
    zeroDisp,
    nanCount,
    oobCount,
    paramIds: profile.bodies.map((b) => b.paramId),
  }};
}}

print("__JSON__:" + JSON.stringify({{
  maxBodyDofs: MAX_BODY_DOFS,
  profileCount: Object.keys(PHYSICS_PROFILES).length,
  profileReport,
  winterCloakRRole: classifyParameterRole('PARAM_CLOAK_CHANGE_R'),
  winterCloakLRole: classifyParameterRole('PARAM_CLOAK_CHANGE_L'),
  legHalfSpan10Count,
  legMaxAbsOut,
  kimonoSleeveRms,
  presetRms,
  stdMaskCounts,
}}));
"""
        r = _run_jsc_module(js, timeout=60)
        self.assertEqual(r["profileCount"], 14)
        self.assertGreaterEqual(r["maxBodyDofs"], 17)

        for cid, rep in r["profileReport"].items():
            self.assertEqual(rep["missing"], [], f"{cid} missing params in real .moc3: {rep['missing']}")
            self.assertEqual(
                rep["directNotInUnion"],
                [],
                f"{cid} direct-mode params missing from PHYSICS_OUTPUT_PARAM_IDS: {rep['directNotInUnion']}",
            )
            self.assertEqual(
                rep["additiveInUnion"],
                [],
                f"{cid} additive-mode hair params erroneously in PHYSICS_OUTPUT_PARAM_IDS: {rep['additiveInUnion']}",
            )
            self.assertEqual(rep["zeroDisp"], [], f"{cid} dead/zero-displacement params: {rep['zeroDisp']}")
            self.assertEqual(rep["nanCount"], 0, f"{cid} produced NaN")
            self.assertEqual(rep["oobCount"], 0, f"{cid} produced out-of-range values")

        # Model-specific forensic assertions
        self.assertEqual(r["legHalfSpan10Count"], 7)
        self.assertGreater(r["legMaxAbsOut"], 1.5, "Legendary_Adventurer [-10,10] scaling did not exceed 1.5")
        self.assertLessEqual(r["legMaxAbsOut"], 10.0)

        winter_params = set(r["profileReport"]["Megumin_Winter_Outfit"]["paramIds"])
        self.assertNotIn("PARAM_CLOAK_CHANGE_R", winter_params)
        self.assertNotIn("PARAM_CLOAK_CHANGE_L", winter_params)
        self.assertEqual(r["winterCloakRRole"], "discrete")
        self.assertEqual(r["winterCloakLRole"], "discrete")

        evening_params = set(r["profileReport"]["Megumin_Evening_Dress_Star_Show"]["paramIds"])
        self.assertIn("PARAM_HAIR_BACK_02", evening_params)
        self.assertNotIn("PARAM_HAIR_BACK", evening_params)

        self.assertGreater(r["kimonoSleeveRms"], 0.02, "Kimono PARAM_SLEEVE_SHAKE arm coupling inactive")

        pr = r["presetRms"]
        self.assertAlmostEqual(pr["native"], 0.0, places=6)
        self.assertLess(pr["native"], pr["silky"])
        self.assertLess(pr["silky"], pr["airy"])
        self.assertLess(pr["airy"], pr["dramatic"])

        self.assertEqual(r["stdMaskCounts"], {"allOn": 12, "noHat": 10, "noHatNoCape": 7})

    def test_ac04_10000_frame_benchmark_and_zero_alloc_audit(self):
        phys_mod = str(STUDIO / "js" / "physics-engine.js")
        js = f"""
import {{ PHYSICS_PROFILES, MeguminPhysicsEngine }} from {json.dumps(phys_mod)};

function benchProfile(cid, frames) {{
  const prof = PHYSICS_PROFILES[cid];
  const ids = [
    'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_ANGLE_Z',
    'PARAM_BODY_ANGLE_X', 'PARAM_BODY_ANGLE_Y', 'PARAM_BODY_ANGLE_Z',
    'PARAM_BREATH', 'PARAM_ARM_L_01', 'PARAM_ARM_R_01',
    ...prof.bodies.map((b) => b.paramId),
  ];
  const uniq = Array.from(new Set(ids));
  const values = new Float32Array(uniq.length);
  const mins = new Float32Array(uniq.length).fill(-1);
  const maxs = new Float32Array(uniq.length).fill(1);
  const map = new Map();
  for (let i = 0; i < uniq.length; i++) {{
    if (uniq[i].includes('ANGLE')) {{ mins[i] = -30; maxs[i] = 30; }}
    if (cid === 'Megumin_Legendary_Adventurer' && prof.bodies.some((b) => b.paramId === uniq[i] && b.paramId !== 'PARAM_HAIR_FRONT' && b.paramId !== 'PARAM_HAIR_SIDE' && b.paramId !== 'PARAM_HAIR_BACK')) {{
      mins[i] = -10; maxs[i] = 10;
    }}
    map.set(uniq[i], {{ index: i, id: uniq[i], min: mins[i], max: maxs[i], defaultValue: 0 }});
  }}
  const cm = {{
    _model: {{ parameters: {{ ids: uniq, values, minimumValues: mins, maximumValues: maxs }} }},
    getParameterValueByIndex: (idx) => values[idx],
    setParameterValueByIndex: (idx, v) => {{ values[idx] = v; }},
  }};
  const eng = new MeguminPhysicsEngine(map);
  eng.setProfile(cid, cm);
  eng.setConfig({{ physicsPreset: 'dramatic', physicsGain: 1.0, breezeAmp: 1.0 }});
  const opts = {{ physicsEnabled: true, ambientGate: 1.0, dragging: false }};

  // Warmup
  for (let i = 0; i < 500; i++) eng.stepPostPhysics(cm, 1 / 60, opts);

  const t0 = Date.now();
  for (let i = 0; i < frames; i++) {{
    values[0] = 20 * Math.sin(i * 0.08);
    values[3] = 8 * Math.cos(i * 0.05);
    eng.stepPostPhysics(cm, 1 / 60, opts);
  }}
  const elapsedMs = Date.now() - t0;
  let nanFound = false;
  for (let i = 0; i < values.length; i++) {{
    if (!Number.isFinite(values[i])) nanFound = true;
  }}
  return {{ frames, elapsedMs, msPerFrame: elapsedMs / frames, nanFound }};
}}

const results = {{
  Megumin_Legendary_Adventurer: benchProfile('Megumin_Legendary_Adventurer', 10000),
  Megumin_Maid_Matching_Pose: benchProfile('Megumin_Maid_Matching_Pose', 10000),
  Megumin_School_Outfit: benchProfile('Megumin_School_Outfit', 10000),
}};
print("__JSON__:" + JSON.stringify(results));
"""
        r = _run_jsc_module(js, timeout=30)
        for cid, stats in r.items():
            self.assertFalse(stats["nanFound"], f"{cid} NaN in 10k-frame benchmark")
            self.assertLess(
                stats["msPerFrame"],
                0.15,
                f"{cid} exceeded 0.15ms/frame budget: {stats['msPerFrame']:.4f}ms",
            )

        # Static zero-alloc audit inside MeguminPhysicsEngine.stepPostPhysics(...)
        src = (STUDIO / "js" / "physics-engine.js").read_text(encoding="utf-8")
        m = re.search(r"  stepPostPhysics\([^)]*\)\s*\{([\s\S]*?)\n  \}\n", src)
        self.assertIsNotNone(m, "Could not locate MeguminPhysicsEngine.stepPostPhysics()")
        step_body = m.group(1)
        for forbidden in (
            r"\bnew\s+(?:Array|Object|Map|Set|Float32Array|Uint8Array|Int16Array)\b",
            r"\bObject\.(?:keys|values|entries|fromEntries)\s*\(",
            r"\.(?:map|filter|slice|concat)\s*\(",
        ):
            self.assertIsNone(
                re.search(forbidden, step_body),
                f"Heap allocation pattern `{forbidden}` inside MeguminPhysicsEngine.stepPostPhysics()",
            )

    def test_ac04_destroyed_coremodel_uaf_guard_in_setProfile_and_setSlotMask(self):
        """Regression for #22 WebGL UAF: destroyed oldCm._model = undefined must never crash setProfile/setSlotMask."""
        phys_mod = str(STUDIO / "js" / "physics-engine.js")
        js = f"""
import {{ PHYSICS_PROFILES, MeguminPhysicsEngine }} from {json.dumps(phys_mod)};

function buildCore(cid) {{
  const prof = PHYSICS_PROFILES[cid];
  const ids = Array.from(new Set([
    'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_BODY_ANGLE_X', 'PARAM_BREATH',
    ...prof.bodies.map((b) => b.paramId),
  ]));
  const vals = new Float32Array(ids.length);
  const mins = new Float32Array(ids.length).fill(-1);
  const maxs = new Float32Array(ids.length).fill(1);
  const map = new Map();
  for (let i = 0; i < ids.length; i++) {{
    map.set(ids[i], {{ index: i, id: ids[i], min: mins[i], max: maxs[i], defaultValue: 0 }});
  }}
  let writes = 0;
  const cm = {{
    _model: {{ parameters: {{ ids, values: vals, minimumValues: mins, maximumValues: maxs }} }},
    getParameterCount() {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.ids.length;
    }},
    getParameterValueByIndex(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.values[i];
    }},
    setParameterValueByIndex(i, v) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      writes += 1;
      this._model.parameters.values[i] = v;
    }},
    getWrites: () => writes,
  }};
  return {{ map, cm, ids, vals }};
}}

const oldC = buildCore('Megumin_No_Hat_or_Cape');
const newC = buildCore('Megumin_Standard');
const capePids = PHYSICS_PROFILES.Megumin_Standard.bodies
  .filter((b) => b.slotGate === 'cape')
  .map((b) => b.paramId);
// Seed non-zero cape values on newC to verify setProfile({{ coreModel: newC.cm }}) zeroes them immediately
for (const capePid of capePids) {{
  const idx = newC.ids.indexOf(capePid);
  if (idx >= 0) newC.vals[idx] = 0.77;
}}

const eng = new MeguminPhysicsEngine(oldC.map);
eng.setProfile('Megumin_No_Hat_or_Cape', oldC.cm);
eng.stepPostPhysics(oldC.cm, 1 / 60, {{ physicsEnabled: true, ambientGate: 1.0 }});

// Simulate Cubism4CoreModel.destroy() clearing _model = undefined
const writesBeforeDestroy = oldC.cm.getWrites();
oldC.cm._model = undefined;

// 1. Passing Map WITHOUT coreModel must NOT fall back to destroyed oldC.cm!
const infoNoCore = eng.setProfile('Megumin_Standard', newC.map, {{ hideHatPart: false, hideCapeMeshes: true }});
const lastCoreAfterMapOnly = eng._lastCoreModel;

// 2. Direct setSlotMask & stepPostPhysics with destroyed oldC.cm must be safe no-ops
eng.setSlotMask({{ hideHatPart: true, hideCapeMeshes: true }}, oldC.cm);
eng.stepPostPhysics(oldC.cm, 1 / 60, {{ physicsEnabled: true, ambientGate: 1.0 }});

// 3. Passing live newC.cm in slotMaskOpts.coreModel must zero masked cape params on newC.cm immediately
const infoWithCore = eng.setProfile('Megumin_Standard', newC.map, {{
  hideHatPart: false,
  hideCapeMeshes: true,
  coreModel: newC.cm,
}});
const capeValsAfter = {{}};
for (const capePid of capePids) {{
  const idx = newC.ids.indexOf(capePid);
  capeValsAfter[capePid] = newC.vals[idx];
}}

print("__JSON__:" + JSON.stringify({{
  oldWritesDelta: oldC.cm.getWrites() - writesBeforeDestroy,
  infoNoCore,
  lastCoreAfterMapOnlyNull: lastCoreAfterMapOnly === null,
  infoWithCore,
  capeValsAfter,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(r["oldWritesDelta"], 0)
        self.assertTrue(r["lastCoreAfterMapOnlyNull"])
        self.assertEqual(r["infoNoCore"]["profileId"], "Megumin_Standard")
        self.assertEqual(r["infoNoCore"]["activeDofs"], 9)
        self.assertEqual(r["infoWithCore"]["activeDofs"], 9)
        for pid, val in r["capeValsAfter"].items():
            self.assertAlmostEqual(val, 0.0, places=6, msg=f"Masked cape param {pid} not zeroed on fresh coreModel")


# ---------------------------------------------------------------------------
# AC05: Exclusive motions (00_Excite_02 / 102_めぐみん) & 14-model 00_Skill_02
# ---------------------------------------------------------------------------

class TestAC05ExclusiveMotionsAndSkill02Protection(unittest.TestCase):
    def test_ac05_dynamic_motion_pool_and_emotion_map_immutable(self):
        cfg_path = STUDIO / "config" / "emotion_map.json"
        self.assertEqual(_sha256_file(cfg_path), UNTOUCHED_CORE_STUDIO_SHA256["config/emotion_map.json"])
        disk_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

        dir_mod = str(STUDIO / "js" / "choreography-director.js")
        js = f"""
import {{
  DEFAULT_DIRECTOR_CONFIG,
  STANDARD_19_MOTION_NAMES,
  ChoreographyDirector,
}} from {json.dumps(dir_mod)};

function sampleMotions(availableList, emotions, turns) {{
  const d = new ChoreographyDirector();
  d.setAvailableMotions(availableList);
  const counts = {{}};
  for (let i = 0; i < turns; i++) {{
    const emo = emotions[i % emotions.length];
    d.setSeed('seed-' + i + '-' + emo);
    d.resetTurnState({{ keepCooldown: false }});
    const plan = d.planSegment({{ emotion: emo, intensity: 'high', flavor: 'default', text: 'エクスプロージョン！' }}, {{ segmentIndex: 0, segmentCount: 1 }});
    counts[plan.motion] = (counts[plan.motion] || 0) + 1;
  }}
  return {{ available: d.getAvailableMotions(), counts }};
}}

const beast = sampleMotions([...STANDARD_19_MOTION_NAMES, '00_Excite_02'], ['excited', 'happy', 'proud'], 120);
const evening = sampleMotions([...STANDARD_19_MOTION_NAMES, '102_めぐみん'], ['proud', 'happy', 'excited'], 120);
const std19 = sampleMotions([...STANDARD_19_MOTION_NAMES], ['excited', 'proud', 'happy', 'angry', 'shy'], 150);

// Also test switching back on the SAME director instance (no dangling exclusive motions!)
const dSwitch = new ChoreographyDirector();
dSwitch.setAvailableMotions([...STANDARD_19_MOTION_NAMES, '00_Excite_02']);
const availBeast = dSwitch.getAvailableMotions();
dSwitch.setAvailableMotions([...STANDARD_19_MOTION_NAMES, '102_めぐみん']);
const availEvening = dSwitch.getAvailableMotions();
dSwitch.setAvailableMotions([...STANDARD_19_MOTION_NAMES]);
const availBack = dSwitch.getAvailableMotions();
const backCounts = {{}};
for (let i = 0; i < 120; i++) {{
  dSwitch.setSeed('back-' + i);
  dSwitch.resetTurnState({{ keepCooldown: false }});
  const p = dSwitch.planSegment({{ emotion: i % 2 === 0 ? 'excited' : 'proud', intensity: 'high', flavor: 'default', text: 'test' }}, {{ segmentIndex: 0, segmentCount: 1 }});
  backCounts[p.motion] = (backCounts[p.motion] || 0) + 1;
}}

print("__JSON__:" + JSON.stringify({{
  defaultCfg: DEFAULT_DIRECTOR_CONFIG,
  std19Len: STANDARD_19_MOTION_NAMES.length,
  beast,
  evening,
  std19,
  availBeastLen: availBeast.length,
  availEveningLen: availEvening.length,
  availBackLen: availBack.length,
  backCounts,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(r["defaultCfg"], disk_cfg)
        self.assertEqual(r["std19Len"], 19)
        self.assertGreater(r["beast"]["counts"].get("00_Excite_02", 0), 0, "00_Excite_02 unreachable on BeastEars")
        self.assertEqual(r["beast"]["counts"].get("102_めぐみん", 0), 0)
        self.assertGreater(r["evening"]["counts"].get("102_めぐみん", 0), 0, "102_めぐみん unreachable on Evening_Dress")
        self.assertEqual(r["evening"]["counts"].get("00_Excite_02", 0), 0)
        self.assertEqual(r["std19"]["counts"].get("00_Excite_02", 0), 0)
        self.assertEqual(r["std19"]["counts"].get("102_めぐみん", 0), 0)
        self.assertEqual(r["availBeastLen"], 20)
        self.assertEqual(r["availEveningLen"], 20)
        self.assertEqual(r["availBackLen"], 19)
        self.assertEqual(r["backCounts"].get("00_Excite_02", 0), 0)
        self.assertEqual(r["backCounts"].get("102_めぐみん", 0), 0)

    def test_ac05_evening_dress_wink_pose_and_14_model_skill02_lipsync(self):
        # 1. Inspect disk 102_めぐみん.motion3.json
        wink_path = (
            CLASSIFIED_MEGUMIN
            / "03_Event_Limited"
            / "Megumin_Evening_Dress_Star_Show"
            / "motions"
            / "102_めぐみん.motion3.json"
        )
        wink_doc = json.loads(wink_path.read_text(encoding="utf-8"))
        self.assertAlmostEqual(wink_doc["Meta"]["Duration"], 0.1, places=3)
        wink_curves = {c["Id"]: _motion_curve_values(c["Segments"]) for c in wink_doc["Curves"] if c["Target"] == "Parameter"}
        self.assertIn("PARAM_EYE_L_OPEN", wink_curves)
        self.assertAlmostEqual(min(wink_curves["PARAM_EYE_L_OPEN"]), 0.0, places=3)
        self.assertIn("PARAM_LIGHT", wink_curves)

        # 2. Verify all 14 models' 00_Skill_02.motion3.json close eyes AND real .moc3 have eye/light/lipsync params
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        mc_mod = str(STUDIO / "js" / "motion-choreography.js")
        moc_map = _all_14_carrier_moc_paths()

        for cid, cdir_str in server.CARRIER_DIRS_REAL.items():
            s2_path = pathlib.Path(cdir_str) / "motions" / "00_Skill_02.motion3.json"
            self.assertTrue(s2_path.is_file(), f"Missing 00_Skill_02 in {cid}")
            s2_doc = json.loads(s2_path.read_text(encoding="utf-8"))
            s2_curves = {c["Id"]: _motion_curve_values(c["Segments"]) for c in s2_doc["Curves"] if c["Target"] == "Parameter"}
            for eye_p in ("PARAM_EYE_L_OPEN", "PARAM_EYE_R_OPEN"):
                self.assertIn(eye_p, s2_curves, f"{cid} 00_Skill_02 missing {eye_p}")
                self.assertLessEqual(min(s2_curves[eye_p]), 0.05, f"{cid} 00_Skill_02 does not close {eye_p}")

        js = f"""
import {{
  shouldSuppressAutoEyeBlink,
  stepOverlaysAndLightGate,
}} from {json.dumps(stage_mod)};
import {{
  AUTO_BLINK_SUPPRESSED_MOTIONS,
  NATIVE_LIGHT_PRESERVED_MOTIONS,
}} from {json.dumps(mc_mod)};

load({json.dumps(str(CORE_JS))});
if (typeof drainMicrotasks === "function") drainMicrotasks();

// Gate tests for 102_めぐみん vs 00_Skill_02
function runLightGate(motionName, initialLight, initialEyeL, initialEyeR) {{
  const state = {{
    PARAM_LIGHT: initialLight,
    PARAM_EYE_L_OPEN: initialEyeL,
    PARAM_EYE_R_OPEN: initialEyeR,
  }};
  const pmap = new Map([
    ['PARAM_LIGHT', {{ id: 'PARAM_LIGHT', min: 0, max: 30, defaultValue: 0 }}],
    ['PARAM_EYE_L_OPEN', {{ id: 'PARAM_EYE_L_OPEN', min: 0, max: 1, defaultValue: 1 }}],
    ['PARAM_EYE_R_OPEN', {{ id: 'PARAM_EYE_R_OPEN', min: 0, max: 1, defaultValue: 1 }}],
  ]);
  stepOverlaysAndLightGate({{
    cm: state,
    dt: 0.016,
    paramMap: pmap,
    overlaySlots: new Map(),
    readParam: (cm, pDesc) => cm[pDesc.id],
    writeParam: (cm, pDesc, val) => {{ cm[pDesc.id] = val; }},
    activeMotion: motionName,
  }});
  return state;
}}

const winkPreserved = runLightGate('102_めぐみん', 22.5, 0.0, 1.0);
const winkClamped = runLightGate('102_めぐみん', 99.0, 0.0, 1.0);
const skill02Gate = runLightGate('00_Skill_02', 25.0, 0.9, 0.9);
const waitGate = runLightGate('00_Wait_01', 15.0, 1.0, 1.0);

// Verify all 14 real .moc3 models have eye/light/lip-sync parameters
const mocPaths = {json.dumps(moc_map)};
const missingCoreParams = {{}};
const reqParams = ['PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN', 'PARAM_LIGHT', 'PARAM_MOUTH_OPEN_Y', 'PARAM_MOUTH_FORM_01'];
for (const [cid, mp] of Object.entries(mocPaths)) {{
  const raw = readFile(mp, "binary");
  const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
  const moc = Live2DCubismCore.Moc.fromArrayBuffer(ab);
  const m = Live2DCubismCore.Model.fromMoc(moc);
  const idSet = new Set(m.parameters.ids);
  const miss = reqParams.filter((p) => !idSet.has(p));
  if (miss.length > 0) missingCoreParams[cid] = miss;
}}

print("__JSON__:" + JSON.stringify({{
  blinkSuppressedSet: Array.from(AUTO_BLINK_SUPPRESSED_MOTIONS).sort(),
  lightPreservedSet: Array.from(NATIVE_LIGHT_PRESERVED_MOTIONS).sort(),
  suppressWink: shouldSuppressAutoEyeBlink('102_めぐみん'),
  suppressSkill02: shouldSuppressAutoEyeBlink('00_Skill_02'),
  suppressWait: shouldSuppressAutoEyeBlink('00_Wait_01'),
  winkPreserved,
  winkClamped,
  skill02Gate,
  waitGate,
  missingCoreParams,
}}));
"""
        r = _run_jsc_module(js, timeout=45)
        self.assertIn("102_めぐみん", r["blinkSuppressedSet"])
        self.assertIn("00_Skill_02", r["blinkSuppressedSet"])
        self.assertIn("102_めぐみん", r["lightPreservedSet"])
        self.assertTrue(r["suppressWink"])
        self.assertTrue(r["suppressSkill02"])
        self.assertFalse(r["suppressWait"])
        self.assertAlmostEqual(r["winkPreserved"]["PARAM_LIGHT"], 22.5, places=3)
        self.assertAlmostEqual(r["winkPreserved"]["PARAM_EYE_L_OPEN"], 0.0, places=3)
        self.assertAlmostEqual(r["winkClamped"]["PARAM_LIGHT"], 30.0, places=3)
        self.assertAlmostEqual(r["skill02Gate"]["PARAM_LIGHT"], 0.0, places=3)
        self.assertAlmostEqual(r["waitGate"]["PARAM_LIGHT"], 0.0, places=3)
        self.assertEqual(r["missingCoreParams"], {})

        # Verify 102_めぐみん pose crossfade >= 420ms is wired in live2d-stage.js
        stage_src = (STUDIO / "js" / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("102_めぐみん", stage_src)
        self.assertRegex(stage_src, r"102_めぐみん[\s\S]{0,400}(?:420|crossfadeMs)")


# ---------------------------------------------------------------------------
# AC06: 14-model normalized floor-baseline camera & full <-> half smooth tween
# ---------------------------------------------------------------------------

class TestAC06NormalizedFloorCameraAndTween(unittest.TestCase):
    def test_ac06_14_models_floor_alignment_headgear_stability_and_no_clipping(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        moc_map = _all_14_carrier_moc_paths()
        cat = server.build_costumes_catalog_payload()

        js = f"""
import {{
  FLOOR_TARGET_WORLD_Y,
  CANVAS_ORIGIN_X,
  CANVAS_ORIGIN_Y,
  computeNormalizedCameraTransform,
}} from {json.dumps(stage_mod)};

load({json.dumps(str(CORE_JS))});
if (typeof drainMicrotasks === "function") drainMicrotasks();

const mocPaths = {json.dumps(moc_map)};
const carriers = {json.dumps(cat['carriers'])};
const viewports = [
  {{ name: 'full_1440x900', w: 1440, h: 900 }},
  {{ name: 'stage_1020x840', w: 1020, h: 840 }},
];

// Cross-verify min_y_default on live .moc3 models
const liveMinY = {{}};
let legHatMaxY = -Infinity;
let legMaxAbsX = 0;
for (const [cid, mp] of Object.entries(mocPaths)) {{
  const raw = readFile(mp, "binary");
  const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
  const moc = Live2DCubismCore.Moc.fromArrayBuffer(ab);
  const m = Live2DCubismCore.Model.fromMoc(moc);
  m.update();
  let minY = Infinity;
  let maxY = -Infinity;
  let maxAbsX = 0;
  for (let d = 0; d < m.drawables.count; d++) {{
    if (m.drawables.opacities[d] <= 0.01) continue;
    const vp = m.drawables.vertexPositions[d];
    for (let k = 0; k < vp.length; k += 2) {{
      if (vp[k + 1] < minY) minY = vp[k + 1];
      if (vp[k + 1] > maxY) maxY = vp[k + 1];
      if (Math.abs(vp[k]) > maxAbsX) maxAbsX = Math.abs(vp[k]);
    }}
  }}
  liveMinY[cid] = minY;
  if (cid === 'Megumin_Legendary_Adventurer') {{
    legHatMaxY = maxY;
    legMaxAbsX = maxAbsX;
  }}
}}

const vpReport = {{}};
for (const vp of viewports) {{
  const fullFloors = [];
  const halfHeadYs = [];
  const halfScales = [];
  const stdFullTransforms = {{}};
  let legBounds = null;
  for (const [cid, meta] of Object.entries(carriers)) {{
    const minY = meta.min_y_default;
    const f = computeNormalizedCameraTransform({{
      mode: 'full',
      viewportW: vp.w,
      viewportH: vp.h,
      minYDefault: minY,
    }});
    const footScreenY = f.y + f.scale * (CANVAS_ORIGIN_Y - minY);
    fullFloors.push({{ cid, footScreenY, floorScreenY: f.floorScreenY, scale: f.scale, y: f.y }});
    if (meta.outfit_id === 'standard') {{
      stdFullTransforms[cid] = {{ scale: f.scale, x: f.x, y: f.y }};
    }}
    if (cid === 'Megumin_Legendary_Adventurer') {{
      const topY = f.y + f.scale * (CANVAS_ORIGIN_Y - legHatMaxY);
      const botY = f.y + f.scale * (CANVAS_ORIGIN_Y - minY);
      const leftX = f.x + f.scale * (CANVAS_ORIGIN_X - legMaxAbsX);
      const rightX = f.x + f.scale * (CANVAS_ORIGIN_X + legMaxAbsX);
      legBounds = {{ topY, botY, leftX, rightX }};
    }}

    const h = computeNormalizedCameraTransform({{
      mode: 'half',
      viewportW: vp.w,
      viewportH: vp.h,
      minYDefault: minY,
    }});
    const headScreenY = h.y + h.scale * (CANVAS_ORIGIN_Y - 1492.63);
    halfHeadYs.push(headScreenY);
    halfScales.push(h.scale);
  }}
  vpReport[vp.name] = {{
    w: vp.w,
    h: vp.h,
    fullFloors,
    stdFullTransforms,
    legBounds,
    halfHeadYs,
    halfScales,
  }};
}}

print("__JSON__:" + JSON.stringify({{
  floorTarget: FLOOR_TARGET_WORLD_Y,
  liveMinY,
  legHatMaxY,
  legMaxAbsX,
  vpReport,
}}));
"""
        r = _run_jsc_module(js, timeout=45)
        for vp_name, rep in r["vpReport"].items():
            floors = [x["footScreenY"] for x in rep["fullFloors"]]
            self.assertLess(max(floors) - min(floors), 1.0, f"{vp_name}: feet misaligned > 1px: {floors}")

            # Standard headgear variants must have zero scale / y jump
            std_t = list(rep["stdFullTransforms"].values())
            self.assertEqual(len(std_t), 4)
            for item in std_t[1:]:
                self.assertAlmostEqual(item["scale"], std_t[0]["scale"], places=9)
                self.assertAlmostEqual(item["y"], std_t[0]["y"], places=9)
                self.assertAlmostEqual(item["x"], std_t[0]["x"], places=9)

            # Legendary_Adventurer high hat & wide robe inside all 4 viewport borders
            lb = rep["legBounds"]
            self.assertGreaterEqual(lb["topY"], 0.0, f"{vp_name} Legendary hat clipped top: {lb}")
            self.assertLessEqual(lb["botY"], rep["h"], f"{vp_name} Legendary feet clipped bottom: {lb}")
            self.assertGreaterEqual(lb["leftX"], 0.0, f"{vp_name} Legendary robe clipped left: {lb}")
            self.assertLessEqual(lb["rightX"], rep["w"], f"{vp_name} Legendary robe clipped right: {lb}")

            # Half mode: identical scale & identical head pixel height across all 14 models
            self.assertLess(max(rep["halfScales"]) - min(rep["halfScales"]), 1e-9)
            self.assertLess(max(rep["halfHeadYs"]) - min(rep["halfHeadYs"]), 0.5)

    def test_ac06_full_half_smooth_monotonic_tween_and_persistence(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};

const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  initialCameraMode: 'full',
}});
stage.model = {{
  x: 0,
  y: 0,
  scale: {{ x: 1, y: 1, set(v) {{ this.x = v; this.y = v; }} }},
}};

const tFull = stage.setCameraMode('full', {{ immediate: true }});
const startScale = stage.model.scale.x;
const startY = stage.model.y;

// Trigger animated full -> half transition
stage.setCameraMode('half');
const dur1 = stage._camTween.durationMs;
const active1 = stage._camTween.active;
const t0 = stage._camTween.startMs;

const samples1 = [];
for (let k = 0; k <= 20; k++) {{
  stage._stepCameraTween(t0 + (dur1 * k) / 20);
  samples1.push({{ scale: stage.model.scale.x, y: stage.model.y, active: stage._camTween.active }});
}}

// Reverse half -> full transition
const midScale = stage.model.scale.x;
stage.setCameraMode('full');
const dur2 = stage._camTween.durationMs;
const t1 = stage._camTween.startMs;
const samples2 = [];
for (let k = 0; k <= 20; k++) {{
  stage._stepCameraTween(t1 + (dur2 * k) / 20);
  samples2.push({{ scale: stage.model.scale.x, y: stage.model.y, active: stage._camTween.active }});
}}

print("__JSON__:" + JSON.stringify({{
  tFull,
  startScale,
  startY,
  midScale,
  dur1,
  active1,
  samples1,
  dur2,
  samples2,
  finalMode: stage.getCameraMode(),
}}));
"""
        r = _run_jsc_module(js)
        self.assertTrue(r["active1"])
        self.assertGreaterEqual(r["dur1"], 250)
        self.assertGreaterEqual(r["dur2"], 250)
        self.assertGreater(r["midScale"], r["startScale"])

        # Monotonically non-decreasing scale during full -> half
        s1 = [p["scale"] for p in r["samples1"]]
        for i in range(1, len(s1)):
            self.assertGreaterEqual(s1[i], s1[i - 1] - 1e-9)
        self.assertFalse(r["samples1"][-1]["active"])

        # Monotonically non-increasing scale during half -> full and returns to startScale
        s2 = [p["scale"] for p in r["samples2"]]
        for i in range(1, len(s2)):
            self.assertLessEqual(s2[i], s2[i - 1] + 1e-9)
        self.assertAlmostEqual(s2[-1], r["startScale"], places=6)
        self.assertFalse(r["samples2"][-1]["active"])
        self.assertEqual(r["finalMode"]["mode"], "full")

        # Verify localStorage key in index.html
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        self.assertIn("megumin_camera_mode_v1", html)


# ---------------------------------------------------------------------------
# AC07: Manual interrupt() first, switchSeq race & 20 consecutive hot-swaps
# ---------------------------------------------------------------------------

class TestAC07ManualInterruptSwitchSeqAnd20HotSwaps(unittest.TestCase):
    def test_ac07_manual_switch_interrupts_active_tts_first(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        dc_mod = str(STUDIO / "js" / "dialogue-controller.js")

        # Also assert index.html manual path calls interruptForManualCostumeChange() BEFORE stage.setCostume()
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        m_ui = re.search(r"async function setCostumeUI[\s\S]{0,1000}", html)
        self.assertIsNotNone(m_ui)
        body_ui = m_ui.group(0)
        self.assertLess(
            body_ui.index("interruptForManualCostumeChange()"),
            body_ui.index("stage.setCostume("),
            "index.html setCostumeUI must call interruptForManualCostumeChange() before stage.setCostume()",
        )

        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};
import {{ DialogueController }} from {json.dumps(dc_mod)};

const events = [];
let speaking = false;
let stopCalls = 0;
let lipResetCalls = 0;
let streamAborted = false;
let releaseAudioPlay = null;

function makeStubModel(tag) {{
  const listeners = new Map();
  const vals = new Float32Array(8);
  const mins = new Float32Array(8).fill(-1);
  const maxs = new Float32Array(8).fill(1);
  const defs = new Float32Array(8);
  const ids = ['PARAM_ANGLE_X','PARAM_ANGLE_Y','PARAM_BODY_ANGLE_X','PARAM_BREATH','PARAM_EYE_L_OPEN','PARAM_EYE_R_OPEN','PARAM_MOUTH_OPEN_Y','PARAM_LIGHT'];
  return {{
    tag,
    x: 0,
    y: 0,
    scale: {{ x: 1, y: 1, set(v) {{ this.x = v; this.y = v; }} }},
    destroyed: false,
    destroyOpts: null,
    listeners,
    addChild() {{}},
    removeChild() {{}},
    destroy(opts) {{ this.destroyed = true; this.destroyOpts = opts; }},
    internalModel: {{
      coreModel: {{
        _model: {{
          parameters: {{ ids, values: vals, minimumValues: mins, maximumValues: maxs, defaultValues: defs }},
          parts: {{ ids: [], opacities: new Float32Array(0) }},
          drawables: {{ ids: [], opacities: new Float32Array(0), dynamicFlags: new Uint8Array(0) }},
        }},
        getParameterCount: () => ids.length,
        getParameterId: (i) => ids[i],
        getParameterMinimumValue: (i) => mins[i],
        getParameterMaximumValue: (i) => maxs[i],
        getParameterDefaultValue: (i) => defs[i],
        getParameterValueByIndex: (i) => vals[i],
        setParameterValueByIndex: (i, v) => {{ vals[i] = v; }},
      }},
      motionManager: {{
        definitions: {{ '': [] }},
        playing: false,
        startMotion: async () => true,
        stopAllMotions: () => {{}},
      }},
      on(ev, fn) {{
        if (!listeners.has(ev)) listeners.set(ev, new Set());
        listeners.get(ev).add(fn);
      }},
      off(ev, fn) {{
        listeners.get(ev)?.delete(fn);
      }},
      updateFocus() {{}},
      updateNaturalMovements() {{}},
      update() {{}},
    }},
  }};
}}

const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  initialVfxPreset: 'none',
  fetchImpl: async (url) => {{
    events.push('stage_fetch:' + url);
    const m = url.match(/carrier=([^&]+)/);
    const cid = m ? decodeURIComponent(m[1]) : 'Megumin_Swimsuit';
    return {{
      ok: true,
      status: 200,
      json: async () => ({{
        id: cid,
        outfit_id: 'swimsuit',
        modelUrl: '/models/' + cid + '/m.model3.json',
        idleMotion: '00_Wait_01',
        motions: [{{ name: '00_Wait_01', index: 0, label: '待机' }}],
        expressions: [],
      }}),
    }};
  }},
  live2dLoader: async (url) => {{
    events.push('stage_load:' + url);
    return makeStubModel(url);
  }},
}});
stage.app = {{ stage: {{ children: [], addChild(c) {{ this.children.push(c); }}, removeChild(c) {{ const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); }} }} }};
stage.model = makeStubModel('initial');
stage.app.stage.addChild(stage.model);

const fakeAudioBus = {{
  supportsAudioStartSync: false,
  isSpeaking: () => speaking,
  unlockAudio() {{}},
  startThinkingKeepalive() {{}},
  stopThinkingKeepalive() {{}},
  ensureAudioReady: async () => true,
  stop(opts) {{
    stopCalls += 1;
    speaking = false;
    if (opts && opts.resetEngine) lipResetCalls += 1;
    events.push('audio_stop');
    if (releaseAudioPlay) {{
      const fn = releaseAudioPlay;
      releaseAudioPlay = null;
      fn({{ ok: false, aborted: true }});
    }}
  }},
  async speakStream(payload, opts) {{
    speaking = true;
    events.push('audio_play_start');
    if (opts && opts.signal) {{
      opts.signal.addEventListener('abort', () => {{
        streamAborted = true;
        speaking = false;
        if (releaseAudioPlay) {{
          const fn = releaseAudioPlay;
          releaseAudioPlay = null;
          fn({{ ok: false, aborted: true }});
        }}
      }});
    }}
    return await new Promise((resolve) => {{ releaseAudioPlay = resolve; }});
  }},
  async synthesizeWav(payload) {{
    return {{ audioBuffer: {{ duration: 0.4 }}, wavBlob: null, pcmInfo: null }};
  }},
  async playDecodedBuffer(buf, opts) {{
    return await this.speakStream({{ text: 'decoded' }}, opts);
  }},
  async waitForPlaybackEnd() {{}},
}};

const dc = new DialogueController({{
  stage,
  audioBus: fakeAudioBus,
  fetchImpl: async (url, init) => {{
    if (init && init.signal) {{
      init.signal.addEventListener('abort', () => {{ streamAborted = true; }});
    }}
    return {{
      ok: true,
      status: 200,
      headers: {{ get: () => 'application/json' }},
      json: async () => ({{
        ok: true,
        segments: [
          {{ ja: 'テスト発話ですよ。', zh: '测试发言哦。', emotion: 'happy', lang: 'ja' }},
          {{ ja: '二段目の発話です。', zh: '第二段发言。', emotion: 'proud', lang: 'ja' }},
        ],
      }}),
    }};
  }},
}});

const turnBefore = dc.turnId;
const sendPromise = dc.sendMessage('聊聊爆裂魔法');

// Wait microtasks until TTS playSegment has started
for (let i = 0; i < 30 && !speaking; i++) {{
  await Promise.resolve();
}}
const wasSpeakingBeforeSwitch = speaking;

// Simulate manual wardrobe switch (mirrors index.html setCostumeUI: interrupt FIRST, then stage.setCostume)
events.push('manual_interrupt_begin');
dc.interrupt();
events.push('manual_interrupt_end');
const switchRes = await stage.setCostume('swimsuit', {{ immediate: true, interrupted: true }});
await sendPromise;

print("__JSON__:" + JSON.stringify({{
  wasSpeakingBeforeSwitch,
  turnBefore,
  turnAfter: dc.turnId,
  stopCalls,
  lipResetCalls,
  streamAborted,
  speakingAfter: speaking,
  dcStateAfter: dc.getState().state,
  switchRes,
  events,
}}));
"""
        r = _run_jsc_module(js)
        self.assertTrue(r["wasSpeakingBeforeSwitch"], "Test setup failed to reach active TTS state")
        self.assertGreater(r["turnAfter"], r["turnBefore"])
        self.assertGreaterEqual(r["stopCalls"], 1)
        self.assertTrue(r["streamAborted"])
        self.assertFalse(r["speakingAfter"])
        self.assertEqual(r["dcStateAfter"], "idle")
        self.assertTrue(r["switchRes"]["ok"])
        self.assertEqual(r["switchRes"]["outfit"], "swimsuit")

        ev = r["events"]
        idx_int = ev.index("audio_stop")
        idx_fetch = next(i for i, x in enumerate(ev) if x.startswith("stage_fetch:"))
        self.assertLess(idx_int, idx_fetch, f"audio_stop must precede stage_fetch: {ev}")

    def test_ac07_concurrent_switchSeq_race_destroys_stale_models(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};

const created = [];
const pending = [];

function makeModel(tag) {{
  const listeners = new Map();
  const vals = new Float32Array(4);
  const mins = new Float32Array(4).fill(-1);
  const maxs = new Float32Array(4).fill(1);
  const defs = new Float32Array(4);
  const ids = ['PARAM_ANGLE_X','PARAM_EYE_L_OPEN','PARAM_EYE_R_OPEN','PARAM_LIGHT'];
  const m = {{
    tag,
    x: 0, y: 0,
    scale: {{ x: 1, y: 1, set(v) {{ this.x = v; this.y = v; }} }},
    destroyed: false,
    destroyOpts: null,
    listeners,
    addChild() {{}},
    removeChild() {{}},
    destroy(opts) {{ this.destroyed = true; this.destroyOpts = opts; }},
    internalModel: {{
      coreModel: {{
        _model: {{
          parameters: {{ ids, values: vals, minimumValues: mins, maximumValues: maxs, defaultValues: defs }},
          parts: {{ ids: [], opacities: new Float32Array(0) }},
          drawables: {{ ids: [], opacities: new Float32Array(0), dynamicFlags: new Uint8Array(0) }},
        }},
        getParameterCount: () => ids.length,
        getParameterId: (i) => ids[i],
        getParameterMinimumValue: (i) => mins[i],
        getParameterMaximumValue: (i) => maxs[i],
        getParameterDefaultValue: (i) => defs[i],
        getParameterValueByIndex: (i) => vals[i],
        setParameterValueByIndex: (i, v) => {{ vals[i] = v; }},
      }},
      motionManager: {{ definitions: {{ '': [] }}, playing: false, startMotion: async () => true, stopAllMotions: () => {{}} }},
      on(ev, fn) {{ if (!listeners.has(ev)) listeners.set(ev, new Set()); listeners.get(ev).add(fn); }},
      off(ev, fn) {{ listeners.get(ev)?.delete(fn); }},
      updateFocus() {{}}, updateNaturalMovements() {{}}, update() {{}},
    }},
  }};
  created.push(m);
  return m;
}}

let failNext = false;
const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  initialVfxPreset: 'none',
  fetchImpl: async (url) => {{
    const cid = decodeURIComponent((url.match(/carrier=([^&]+)/) || ['', 'X'])[1]);
    const oid = decodeURIComponent((url.match(/costume=([^&]+)/) || ['', 'X'])[1]);
    return {{
      ok: true,
      status: 200,
      json: async () => ({{
        id: cid,
        outfit_id: oid,
        modelUrl: '/models/' + cid + '/m.model3.json',
        idleMotion: '00_Wait_01',
        motions: [{{ name: '00_Wait_01', index: 0 }}],
        expressions: [],
      }}),
    }};
  }},
  live2dLoader: (url) => {{
    if (failNext) {{
      failNext = false;
      return Promise.reject(new Error('Simulated WebGL load failure'));
    }}
    return new Promise((resolve) => {{
      pending.push({{ url, resolve }});
    }});
  }},
}});
stage.app = {{ stage: {{ children: [], addChild(c) {{ this.children.push(c); }}, removeChild(c) {{ const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); }} }} }};
const initModel = makeModel('initial');
stage.model = initModel;
stage.app.stage.addChild(initModel);

// Fire 5 overlapping switches where EACH request reaches live2dLoader before the next starts,
// then resolve all 5 live2dLoader promises out-of-order: #3, #5, #2, #4, #1!
const outfits = ['winter_outfit', 'swimsuit', 'bath', 'pajamas', 'maid'];
const promises = [];
for (const o of outfits) {{
  promises.push(stage.setCostume(o, {{ immediate: true }}));
  // Yield microtasks so fetchImpl resolves and live2dLoader registers its pending promise
  for (let k = 0; k < 6; k++) await Promise.resolve();
}}

// Resolve out-of-order: #3 (idx 2), #5 (idx 4), #2 (idx 1), #4 (idx 3), #1 (idx 0)
const order = [2, 4, 1, 3, 0];
for (const idx of order) {{
  pending[idx].resolve(makeModel('req_' + (idx + 1) + '_' + outfits[idx]));
  for (let k = 0; k < 5; k++) await Promise.resolve();
}}
const results = await Promise.all(promises);

// Now test error recovery on 6th switch: previous model ('maid') must stay alive!
failNext = true;
const errRes = await stage.setCostume('cafe_worker', {{ immediate: true }});

const aliveModels = created.filter((m) => !m.destroyed).map((m) => m.tag);
const destroyedModels = created.filter((m) => m.destroyed).map((m) => ({{ tag: m.tag, opts: m.destroyOpts }}));

print("__JSON__:" + JSON.stringify({{
  results,
  errRes,
  activeOutfit: stage.getCostumeState().outfit,
  switchingAfterError: stage.getCostumeState().switching,
  stageChildTags: stage.app.stage.children.map((c) => c.tag),
  aliveModels,
  destroyedModels,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(r["activeOutfit"], "maid")
        self.assertFalse(r["switchingAfterError"])
        self.assertEqual(r["stageChildTags"], ["req_5_maid"])
        self.assertEqual(r["aliveModels"], ["req_5_maid"])
        # All 4 stale models + initial model = 5 destroyed with full texture/baseTexture flags
        self.assertEqual(len(r["destroyedModels"]), 5)
        for dm in r["destroyedModels"]:
            self.assertEqual(dm["opts"], {"children": True, "texture": True, "baseTexture": True})
        self.assertTrue(r["results"][4]["ok"])
        for i in range(4):
            self.assertFalse(r["results"][i]["ok"])
            self.assertTrue(r["results"][i]["superseded"])
        self.assertFalse(r["errRes"]["ok"])

    def test_ac07_20_consecutive_hot_swaps_zero_leak_and_singleton_audio(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};

const singletonCounts = {{ pixiApp: 1, audioCtx: 1, voiceSourceBus: 1, wlipsyncNode: 1 }};
const sharedAudioCtx = {{ state: 'running', destination: {{}} }};
const sharedLipSync = {{ id: 'singleton-lipsync', getFrame() {{ return null; }} }};

const allModels = [];
let destroyCount = 0;

function makeModel(cid, n) {{
  const listeners = new Map();
  const vals = new Float32Array(6);
  const mins = new Float32Array(6).fill(-1);
  const maxs = new Float32Array(6).fill(1);
  const defs = new Float32Array(6);
  const ids = ['PARAM_ANGLE_X','PARAM_BODY_ANGLE_X','PARAM_BREATH','PARAM_EYE_L_OPEN','PARAM_EYE_R_OPEN','PARAM_LIGHT'];
  const m = {{
    tag: cid + '#' + n,
    x: 0, y: 0,
    scale: {{ x: 1, y: 1, set(v) {{ this.x = v; this.y = v; }} }},
    destroyed: false,
    destroyOpts: null,
    listeners,
    addChild() {{}},
    removeChild() {{}},
    destroy(opts) {{
      this.destroyed = true;
      this.destroyOpts = opts;
      destroyCount += 1;
    }},
    internalModel: {{
      coreModel: {{
        _model: {{
          parameters: {{ ids, values: vals, minimumValues: mins, maximumValues: maxs, defaultValues: defs }},
          parts: {{ ids: ['PartsHat'], opacities: new Float32Array([1]) }},
          drawables: {{ ids: [], opacities: new Float32Array(0), dynamicFlags: new Uint8Array(0) }},
        }},
        getParameterCount: () => ids.length,
        getParameterId: (i) => ids[i],
        getParameterMinimumValue: (i) => mins[i],
        getParameterMaximumValue: (i) => maxs[i],
        getParameterDefaultValue: (i) => defs[i],
        getParameterValueByIndex: (i) => vals[i],
        setParameterValueByIndex: (i, v) => {{ vals[i] = v; }},
      }},
      motionManager: {{ definitions: {{ '': [] }}, playing: false, startMotion: async () => true, stopAllMotions: () => {{}} }},
      on(ev, fn) {{ if (!listeners.has(ev)) listeners.set(ev, new Set()); listeners.get(ev).add(fn); }},
      off(ev, fn) {{ listeners.get(ev)?.delete(fn); }},
      updateFocus() {{}}, updateNaturalMovements() {{}}, update() {{}},
    }},
  }};
  allModels.push(m);
  return m;
}}

let seq = 0;
const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  lipSyncEngine: sharedLipSync,
  audioContextProvider: () => sharedAudioCtx,
  initialVfxPreset: 'none',
  fetchImpl: async (url) => {{
    const cid = decodeURIComponent((url.match(/carrier=([^&]+)/) || ['', 'Megumin_School_Outfit'])[1]);
    const oid = decodeURIComponent((url.match(/costume=([^&]+)/) || ['', 'school_outfit'])[1]);
    return {{
      ok: true,
      status: 200,
      json: async () => ({{
        id: cid,
        outfit_id: oid,
        modelUrl: '/models/' + cid + '/m.model3.json',
        idleMotion: '00_Wait_01',
        motions: [{{ name: '00_Wait_01', index: 0 }}],
        expressions: [],
      }}),
    }};
  }},
  live2dLoader: async (url) => {{
    seq += 1;
    const cid = url.split('/')[2] || 'M';
    return makeModel(cid, seq);
  }},
}});
const sharedApp = {{
  stage: {{
    children: [],
    addChild(c) {{ this.children.push(c); }},
    removeChild(c) {{ const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); }},
  }},
}};
stage.app = sharedApp;
const first = makeModel('Megumin_School_Outfit', 0);
stage.model = first;
sharedApp.stage.addChild(first);

const plan = [
  'winter_outfit', 'swimsuit', 'bath', 'pajamas', 'cafe_worker',
  'evening_dress', 'legendary_adventurer', 'maid', 'new_year_kimono', 'standard',
  'school_outfit', 'winter_outfit', 'swimsuit', 'bath', 'pajamas',
  'cafe_worker', 'evening_dress', 'legendary_adventurer', 'maid', 'new_year_kimono',
];
for (const outfit of plan) {{
  const res = await stage.setCostume(outfit, {{ immediate: true }});
  if (!res.ok) throw new Error('Swap failed for ' + outfit);
}}

let leakedListeners = 0;
let badDestroyOpts = 0;
for (let i = 0; i < allModels.length - 1; i++) {{
  const m = allModels[i];
  if (!m.destroyed) throw new Error('Old model not destroyed: ' + m.tag);
  if (!m.destroyOpts || !m.destroyOpts.children || !m.destroyOpts.texture || !m.destroyOpts.baseTexture) {{
    badDestroyOpts += 1;
  }}
  for (const s of m.listeners.values()) {{
    leakedListeners += s.size;
  }}
}}

print("__JSON__:" + JSON.stringify({{
  totalSwaps: plan.length,
  destroyCount,
  badDestroyOpts,
  leakedListeners,
  activeStageModels: sharedApp.stage.children.length,
  sameAppInstance: stage.app === sharedApp,
  sameLipSyncInstance: stage.lipSyncEngine === sharedLipSync,
  sameAudioCtxInstance: stage._getAudioContext() === sharedAudioCtx,
  singletonCounts,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(r["totalSwaps"], 20)
        self.assertEqual(r["destroyCount"], 20)
        self.assertEqual(r["badDestroyOpts"], 0)
        self.assertEqual(r["leakedListeners"], 0)
        self.assertEqual(r["activeStageModels"], 1)
        self.assertTrue(r["sameAppInstance"])
        self.assertTrue(r["sameLipSyncInstance"])
        self.assertTrue(r["sameAudioCtxInstance"])

    def test_ac07_standard_slot_uaf_bare_to_wizard_hat_to_beast_ears(self):
        """Regression for #22 live Chrome bug: setStandardSlot bare -> wizard_hat -> beast_ears (cape='off')."""
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        phys_mod = str(STUDIO / "js" / "physics-engine.js")
        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};
import {{ PHYSICS_PROFILES }} from {json.dumps(phys_mod)};

const playedMotions = [];

function makeCubismLikeModel(cid) {{
  const prof = PHYSICS_PROFILES[cid] || PHYSICS_PROFILES.Megumin_Standard;
  const ids = Array.from(new Set([
    'PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_BODY_ANGLE_X', 'PARAM_BREATH',
    'PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN', 'PARAM_MOUTH_OPEN_Y', 'PARAM_LIGHT',
    ...prof.bodies.map((b) => b.paramId),
  ]));
  const vals = new Float32Array(ids.length);
  const mins = new Float32Array(ids.length).fill(-1);
  const maxs = new Float32Array(ids.length).fill(1);
  const defs = new Float32Array(ids.length);
  const listeners = new Map();
  const coreModel = {{
    _model: {{
      parameters: {{ ids, values: vals, minimumValues: mins, maximumValues: maxs, defaultValues: defs }},
      parts: {{ ids: ['PartsHat'], opacities: new Float32Array([1]) }},
      drawables: {{ ids: [], opacities: new Float32Array(0), dynamicFlags: new Uint8Array(0) }},
    }},
    getParameterCount() {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.ids.length;
    }},
    getParameterId(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.ids[i];
    }},
    getParameterMinimumValue(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.minimumValues[i];
    }},
    getParameterMaximumValue(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.maximumValues[i];
    }},
    getParameterDefaultValue(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.defaultValues[i];
    }},
    getParameterValueByIndex(i) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      return this._model.parameters.values[i];
    }},
    setParameterValueByIndex(i, v) {{
      if (!this._model) throw new TypeError("Cannot read properties of undefined (reading 'parameters')");
      this._model.parameters.values[i] = v;
    }},
  }};
  return {{
    tag: cid,
    x: 0,
    y: 0,
    scale: {{ x: 1, y: 1, set(v) {{ this.x = v; this.y = v; }} }},
    destroyed: false,
    addChild() {{}},
    removeChild() {{}},
    motion(_g, idx) {{
      playedMotions.push([cid, idx]);
      return Promise.resolve(true);
    }},
    destroy() {{
      this.destroyed = true;
      // Mirrors real pixi-live2d-display Cubism4CoreModel.destroy()
      coreModel._model = undefined;
    }},
    internalModel: {{
      coreModel,
      motionManager: {{
        definitions: {{ '': [{{}}, {{}}, {{}}] }},
        playing: false,
        startMotion: async (_g, idx) => {{
          playedMotions.push([cid, idx]);
          return true;
        }},
        stopAllMotions: () => {{}},
      }},
      on(ev, fn) {{ if (!listeners.has(ev)) listeners.set(ev, new Set()); listeners.get(ev).add(fn); }},
      off(ev, fn) {{ listeners.get(ev)?.delete(fn); }},
      updateFocus() {{}},
      updateNaturalMovements() {{}},
      update() {{}},
    }},
  }};
}}

const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  initialVfxPreset: 'none',
  fetchImpl: async (url) => {{
    const cid = decodeURIComponent((url.match(/carrier=([^&]+)/) || ['', 'Megumin_No_Hat_or_Cape'])[1]);
    const motions = [
      {{ name: '00_Wait_01', index: 0 }},
      {{ name: '00_Appeal_01', index: 1 }},
    ];
    if (cid === 'Megumin_Standard_BeastEars_Variant') {{
      motions.push({{ name: '00_Excite_02', index: 2 }});
    }}
    return {{
      ok: true,
      status: 200,
      json: async () => ({{
        id: cid,
        outfitId: 'standard',
        modelUrl: '/models/' + cid + '/m.model3.json',
        idleMotion: '00_Wait_01',
        debut_motion: cid === 'Megumin_Standard_BeastEars_Variant' ? '00_Excite_02' : '00_Appeal_01',
        exclusive_motions: cid === 'Megumin_Standard_BeastEars_Variant' ? ['00_Excite_02'] : [],
        motions,
        expressions: [],
      }}),
    }};
  }},
  live2dLoader: async (url) => makeCubismLikeModel(url.split('/')[2]),
}});
stage.app = {{
  stage: {{
    children: [],
    addChild(c) {{ this.children.push(c); }},
    addChildAt(c, idx) {{ this.children.splice(idx, 0, c); }},
    removeChild(c) {{ const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); }},
  }},
}};

// Step 1: Enter standard bare base (headgear:none, cape:off, eyepatch:off) and tick physics
const rBare = await stage.setCostume('standard', {{ immediate: true }});
stage.physicsEngine.stepPostPhysics(stage.model.internalModel.coreModel, 1 / 60, {{ physicsEnabled: true }});

// Step 2: Equip wizard_hat while cape === 'off' (hideCapeMeshes: true!) -> previously crashed with UAF
const rHat = await stage.setStandardSlot('headgear', 'wizard_hat', {{ immediate: true }});
stage.physicsEngine.stepPostPhysics(stage.model.internalModel.coreModel, 1 / 60, {{ physicsEnabled: true }});

// Step 3: Cross-headgear switch wizard_hat -> beast_ears (via_none 2-step, cape === 'off')
const rEars = await stage.setStandardSlot('headgear', 'beast_ears', {{ immediate: true }});
for (let k = 0; k < 5; k++) await Promise.resolve();
const finalState = stage.getCostumeState();

print("__JSON__:" + JSON.stringify({{
  rBare,
  rHat,
  rEars,
  finalState,
  playingMotion: stage.playingMotion?.name || null,
  stageChildrenCount: stage.app.stage.children.length,
  playedMotions,
}}));
"""
        r = _run_jsc_module(js)
        self.assertTrue(r["rBare"]["ok"])
        self.assertEqual(r["rBare"]["carrierId"], "Megumin_No_Hat_or_Cape")
        self.assertTrue(r["rHat"]["ok"], f"bare->wizard_hat failed: {r['rHat']}")
        self.assertEqual(r["rHat"]["carrierId"], "Megumin_Standard")
        self.assertEqual(r["rHat"]["reason"], "direct")
        self.assertTrue(r["rEars"]["ok"], f"wizard_hat->beast_ears failed: {r['rEars']}")
        self.assertEqual(r["rEars"]["reason"], "via_none")
        self.assertEqual(len(r["rEars"]["steps"]), 2)
        self.assertEqual(r["rEars"]["carrierId"], "Megumin_Standard_BeastEars_Variant")
        self.assertFalse(r["finalState"]["switching"])
        self.assertEqual(r["finalState"]["slots"], {"headgear": "beast_ears", "cape": "off", "eyepatch": "off"})
        self.assertEqual(r["stageChildrenCount"], 1)
        self.assertIn("00_Excite_02", r["finalState"]["availableMotions"])
        self.assertEqual(r["playingMotion"], "00_Excite_02")
        self.assertTrue(
            any(cid == "Megumin_Standard_BeastEars_Variant" and idx == 2 for cid, idx in r["playedMotions"]),
            f"Expected 00_Excite_02 debut motion on BeastEars, got {r['playedMotions']}",
        )


# ---------------------------------------------------------------------------
# AC08: 4+1 zero-GC VFX pool presets, peak callback & procedural WebAudio chime
# ---------------------------------------------------------------------------

class TestAC08VfxPoolPresetsAndProceduralChime(unittest.TestCase):
    def test_ac08_5_vfx_presets_lifecycle_peak_callback_and_zero_gc(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{
  MAX_VFX_PARTICLES,
  VFX_PRESETS,
  CostumeVfxPool,
}} from {json.dumps(stage_mod)};

const pool = new CostumeVfxPool({{ maxParticles: MAX_VFX_PARTICLES }});
const origBuffers = [pool._px, pool._py, pool._vx, pool._vy, pool._alive, pool._life, pool._maxLife];

const report = {{}};
for (const presetId of Object.keys(VFX_PRESETS)) {{
  report[presetId] = {{}};
  for (const mode of ['full', 'localized']) {{
    let peakCount = 0;
    let peakElapsed = -1;
    let doneCount = 0;
    let heldAtPeak = false;

    pool.start({{
      presetId,
      mode,
      centerX: 500,
      centerY: 420,
      radiusX: 160,
      radiusY: 260,
      holdAtPeak: presetId !== 'none',
      maxHoldMs: 500,
      onSwapPeak: () => {{
        peakCount += 1;
        peakElapsed = pool.elapsedMs;
      }},
      onComplete: () => {{
        doneCount += 1;
      }},
    }});

    let steps = 0;
    let maxVeil = 0;
    while (pool.active && steps < 400) {{
      pool.step(1 / 60);
      steps += 1;
      if (pool._veilAlpha > maxVeil) maxVeil = pool._veilAlpha;
      if (pool.holdingPeak) {{
        heldAtPeak = true;
        if (pool.holdElapsedMs >= 80) pool.releasePeakHold();
      }}
    }}
    report[presetId][mode] = {{
      peakCount,
      peakElapsed,
      doneCount,
      heldAtPeak,
      activeAfter: pool.active,
      activeParticlesPeak: pool.activeParticlesPeak,
      maxVeil,
      steps,
    }};
  }}
}}

// 5,000-frame zero-realloc stress loop
let nanCount = 0;
for (let cycle = 0; cycle < 50; cycle++) {{
  const pName = ['crimson_magic_circle', 'starry_smoke', 'flame_burst', 'petal_swirl'][cycle % 4];
  pool.start({{ presetId: pName, mode: 'full', centerX: 500, centerY: 420, holdAtPeak: false }});
  for (let f = 0; f < 100; f++) {{
    pool.step(1 / 60);
  }}
}}
for (let i = 0; i < pool.maxParticles; i++) {{
  if (!Number.isFinite(pool._px[i]) || !Number.isFinite(pool._py[i])) nanCount += 1;
}}

const sameBuffers =
  pool._px === origBuffers[0] &&
  pool._py === origBuffers[1] &&
  pool._vx === origBuffers[2] &&
  pool._vy === origBuffers[3] &&
  pool._alive === origBuffers[4] &&
  pool._life === origBuffers[5] &&
  pool._maxLife === origBuffers[6];

print("__JSON__:" + JSON.stringify({{
  maxParticles: pool.maxParticles,
  presetKeys: Object.keys(VFX_PRESETS),
  report,
  sameBuffers,
  nanCount,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(set(r["presetKeys"]), set(EXPECTED_5_VFX_PRESETS))
        self.assertTrue(r["sameBuffers"], "CostumeVfxPool reallocated TypedArrays during 5,000-frame stress test")
        self.assertEqual(r["nanCount"], 0)

        for pid in EXPECTED_5_VFX_PRESETS:
            for mode in ("full", "localized"):
                st = r["report"][pid][mode]
                self.assertEqual(st["peakCount"], 1, f"{pid}/{mode} peak callback count != 1")
                self.assertEqual(st["doneCount"], 1, f"{pid}/{mode} complete callback count != 1")
                self.assertFalse(st["activeAfter"])
                if pid == "none":
                    self.assertEqual(st["activeParticlesPeak"], 0)
                    self.assertEqual(st["steps"], 0)
                else:
                    self.assertTrue(st["heldAtPeak"], f"{pid}/{mode} did not enter peak hold")
                    self.assertGreater(st["activeParticlesPeak"], 0)
                    self.assertLessEqual(st["activeParticlesPeak"], r["maxParticles"])
                    self.assertGreater(st["maxVeil"], 0.1)
            if pid != "none":
                self.assertLess(
                    r["report"][pid]["localized"]["peakElapsed"],
                    r["report"][pid]["full"]["peakElapsed"],
                )

        # Static zero-alloc audit inside CostumeVfxPool.step()
        src = (STUDIO / "js" / "live2d-stage.js").read_text(encoding="utf-8")
        cls_idx = src.index("export class CostumeVfxPool")
        step_m = re.search(r"  step\(dtSec\)\s*\{([\s\S]*?)\n  \}\n", src[cls_idx:])
        self.assertIsNotNone(step_m)
        for forbidden in (
            r"\bnew\s+(?:Array|Object|Map|Set|Float32Array|Uint8Array)\b",
            r"\bObject\.(?:keys|values|entries)\s*\(",
            r"\.(?:map|filter|slice|push)\s*\(",
        ):
            self.assertIsNone(
                re.search(forbidden, step_m.group(1)),
                f"Heap allocation pattern `{forbidden}` inside CostumeVfxPool.step()",
            )

    def test_ac08_procedural_webaudio_chime_default_off_and_isolated(self):
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{ playCostumeChime, MeguminLive2DStage }} from {json.dumps(stage_mod)};

let fetchCalls = 0;
globalThis.fetch = async () => {{ fetchCalls += 1; throw new Error('Must not fetch audio!'); }};

const voiceSourceBus = {{ name: 'voiceSourceBus' }};
const destination = {{ name: 'destination' }};

function makeFakeAudioCtx() {{
  const log = {{ osc: 0, gain: 0, filter: 0, bufSrc: 0, connects: [], maxMasterGain: 0 }};
  const makeParam = (onSet) => ({{
    setValueAtTime(v) {{ if (onSet) onSet(v); }},
    linearRampToValueAtTime() {{}},
    exponentialRampToValueAtTime() {{}},
  }});
  const makeNode = (kind) => ({{
    kind,
    gain: makeParam((v) => {{ if (kind === 'gain' && v > log.maxMasterGain) log.maxMasterGain = v; }}),
    frequency: makeParam(),
    connect(dst) {{ log.connects.push([kind, dst?.name || dst?.kind || 'other']); }},
    disconnect() {{}},
    start() {{}},
    stop() {{}},
  }});
  return {{
    ctx: {{
      state: 'running',
      currentTime: 1.0,
      sampleRate: 24000,
      destination,
      voiceSourceBus,
      createGain() {{ log.gain += 1; return makeNode('gain'); }},
      createOscillator() {{ log.osc += 1; return makeNode('osc'); }},
      createBiquadFilter() {{ log.filter += 1; return makeNode('filter'); }},
      createBuffer(ch, len) {{ return {{ getChannelData: () => new Float32Array(len) }}; }},
      createBufferSource() {{ log.bufSrc += 1; return makeNode('bufSrc'); }},
    }},
    log,
  }};
}}

const stage = new MeguminLive2DStage();
const defaultSfx = stage.getCostumeState().sfxEnabled;

const fOff = makeFakeAudioCtx();
const resOff = playCostumeChime(fOff.ctx, 'crimson_magic_circle');

const fNone = makeFakeAudioCtx();
const resNone = playCostumeChime(fNone.ctx, 'none', {{ sfxEnabled: true }});

const played = {{}};
for (const pid of ['crimson_magic_circle', 'starry_smoke', 'flame_burst', 'petal_swirl']) {{
  const f = makeFakeAudioCtx();
  const ok = playCostumeChime(f.ctx, pid, {{ sfxEnabled: true, localized: false }});
  played[pid] = {{ ok, ...f.log }};
}}

print("__JSON__:" + JSON.stringify({{
  defaultSfx,
  resOff,
  offNodes: fOff.log.gain + fOff.log.osc + fOff.log.bufSrc,
  resNone,
  noneNodes: fNone.log.gain + fNone.log.osc + fNone.log.bufSrc,
  played,
  fetchCalls,
}}));
"""
        r = _run_jsc_module(js)
        self.assertFalse(r["defaultSfx"], "Stage costume SFX must default to OFF")
        self.assertFalse(r["resOff"])
        self.assertEqual(r["offNodes"], 0)
        self.assertFalse(r["resNone"])
        self.assertEqual(r["noneNodes"], 0)
        self.assertEqual(r["fetchCalls"], 0)

        for pid, info in r["played"].items():
            self.assertTrue(info["ok"], f"{pid} chime failed")
            self.assertGreater(info["osc"] + info["bufSrc"], 0)
            self.assertTrue(
                any(dst == "destination" for _, dst in info["connects"]),
                f"{pid} did not connect to audioCtx.destination",
            )
            self.assertFalse(
                any(dst == "voiceSourceBus" for _, dst in info["connects"]),
                f"{pid} leaked into voiceSourceBus!",
            )


# ---------------------------------------------------------------------------
# AC09: L0/L1 costume_state dynamic_context & IncrementalSegmentStreamParser
# ---------------------------------------------------------------------------

class TestAC09CostumeContextAndStreamParser(unittest.TestCase):
    def test_ac09_chat_endpoints_costume_state_dynamic_context_and_schema(self):
        persona_disk = (STUDIO / "prompts" / "persona.txt").read_text(encoding="utf-8").strip()
        with tempfile.TemporaryDirectory() as td:
            stub = _StubLLMClient(mode="mock")
            srv, db_file = _make_fake_server(pathlib.Path(td), stub)

            # 1. Missing costume_state on /api/chat -> backward compatible, defaults to school_outfit
            st1, _, b1 = _http_dispatch(
                "POST",
                "/api/chat",
                body={"message": "你现在穿的什么衣服呀？"},
                fake_server=srv,
            )
            self.assertEqual(st1, 200)
            d1 = json.loads(b1.decode("utf-8"))
            self.assertTrue(d1["ok"])
            self.assertGreaterEqual(len(d1["segments"]), 1)
            call1 = stub.recorded_calls[-1]
            self.assertEqual(call1["messages"][0]["content"], persona_disk)
            self.assertIn("[当前装扮状态与换装协议]", call1["dynamic_context"])
            self.assertIn("school_outfit", call1["dynamic_context"])

            # 2. Valid standard + 3 slots on /api/chat/stream -> exact slot details in dynamic_context
            st2, hdrs2, b2 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "换上泳装吧！",
                    "costume_state": {
                        "outfit": "standard",
                        "slots": {"headgear": "wizard_hat", "cape": "on", "eyepatch": "on"},
                    },
                },
                fake_server=srv,
            )
            self.assertEqual(st2, 200)
            self.assertIn("ndjson", hdrs2.get("content-type", "").lower())
            events = [json.loads(ln) for ln in b2.decode("utf-8").splitlines() if ln.strip()]
            seg_evs = [e for e in events if e.get("type") == "segment"]
            done_evs = [e for e in events if e.get("type") == "done"]
            self.assertGreaterEqual(len(seg_evs), 1)
            self.assertEqual(len(done_evs), 1)
            ca2 = done_evs[0].get("costume_action")
            self.assertIsNotNone(ca2)
            self.assertEqual(ca2["type"], "change")
            self.assertEqual(ca2["outfit"], "swimsuit")

            call2 = stub.recorded_calls[-1]
            self.assertEqual(call2["messages"][0]["content"], persona_disk)
            self.assertIn("魔导帽", call2["dynamic_context"])
            self.assertIn("披风", call2["dynamic_context"])
            self.assertIn("眼罩", call2["dynamic_context"])

            # 3. Malformed costume_state -> gracefully degraded, HTTP 200
            st3, _, b3 = _http_dispatch(
                "POST",
                "/api/chat",
                body={"message": "早安惠惠", "costume_state": {"outfit": "bogus_999", "slots": "invalid"}},
                fake_server=srv,
            )
            self.assertEqual(st3, 200)
            self.assertTrue(json.loads(b3.decode("utf-8"))["ok"])

            # 4. Verify SQLiteMemoryStore 4-table schema unchanged
            with contextlib.closing(sqlite3.connect(str(db_file))) as conn:
                tables = sorted(
                    r[0]
                    for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchall()
                )
            self.assertEqual(
                tables,
                ["dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"],
            )
            srv.memory_store.close()

    def test_ac09_incremental_parser_arbitrary_splits_order_truncation_and_degradation(self):
        # Case A: <think> + costume_action BEFORE segments (1-char, 3-char, 7-char splits)
        payload_before = (
            "<think>先思考换装与台词</think>\n"
            '{"costume_action":{"type":"change","outfit":"maid","trigger":"user_request","compliance":"comply_shy","vfx":"petal_swirl"},'
            '"segments":['
            '{"ja":"ちょ、ちょっと待ってください！メイド服なんて恥ずかしいですよ！","zh":"等、等一下！女仆装什么的太害羞了！","emotion":"shy","intensity":"mid","flavor":"flustered"},'
            '{"ja":"でも……あなたが望むなら、特別に着替えてあげますね。","zh":"不过……既然你想看，就特别换给你看吧。","emotion":"happy","intensity":"low","flavor":"gentle"}'
            "]}"
        )
        for step in (1, 3, 7):
            p = llm_client.IncrementalSegmentStreamParser(max_segments=6)
            emitted_at = []
            for i in range(0, len(payload_before), step):
                chunk = payload_before[i : i + step]
                got = p.feed(chunk)
                for seg in got:
                    emitted_at.append((i + len(chunk), seg))
            self.assertEqual(len(emitted_at), 2)
            # First segment MUST emit BEFORE the second segment's closing brace arrives!
            self.assertLess(emitted_at[0][0], len(payload_before) - 30)
            self.assertIsNotNone(p.costume_action)
            self.assertEqual(p.costume_action["outfit"], "maid")
            self.assertEqual(p.costume_action["vfx"], "petal_swirl")

        # Case B: segments BEFORE costume_action + wizard_hat -> beast_ears via_none normalization
        payload_after = (
            '{"segments":['
            '{"ja":"ふふん、獣耳ですか？まずは帽子を外さないといけませんね！","zh":"哼哼，兽耳吗？得先把帽子摘下来呢！","emotion":"proud","intensity":"mid","flavor":"smug"}'
            '],'
            '"costume_action":{"type":"slot_update","outfit":"standard","slots":{"headgear":"beast_ears","cape":"on","eyepatch":"off"},"trigger":"user_request","compliance":"comply_proud"}}'
        )
        cur_hat = {"outfit": "standard", "slots": {"headgear": "wizard_hat", "cape": "on", "eyepatch": "off"}}
        p2 = llm_client.IncrementalSegmentStreamParser(max_segments=6, current_costume_state=cur_hat)
        segs2 = []
        emit_pos = -1
        for idx, ch in enumerate(payload_after):
            got = p2.feed(ch)
            if got:
                segs2.extend(got)
                if emit_pos < 0:
                    emit_pos = idx
        self.assertEqual(len(segs2), 1)
        self.assertLess(emit_pos, payload_after.index('"costume_action"'))
        self.assertIsNotNone(p2.costume_action)
        self.assertEqual(
            p2.costume_action["transition_steps"],
            [
                {"slot": "headgear", "from": "wizard_hat", "to": "none"},
                {"slot": "headgear", "from": "none", "to": "beast_ears"},
            ],
        )

        # Case C: max_segments=2 truncation with `]` inside segment string, followed by costume_action
        payload_trunc = (
            '{"segments":['
            '{"ja":"一段目の台詞です[テスト]！","zh":"第一段[测试]！","emotion":"happy"},'
            '{"ja":"二段目の台詞です！","zh":"第二段！","emotion":"proud"},'
            '{"ja":"三段目[余剰]は切り捨てられます。","zh":"第三段[多余]会被截断。","emotion":"neutral"}'
            '],'
            '"costume_action":{"type":"change","outfit":"evening_dress","trigger":"user_request","compliance":"comply_proud"}}'
        )
        p3 = llm_client.IncrementalSegmentStreamParser(max_segments=2)
        segs3 = []
        for i in range(0, len(payload_trunc), 2):
            segs3.extend(p3.feed(payload_trunc[i : i + 2]))
        self.assertEqual(len(segs3), 2)
        self.assertIsNotNone(p3.costume_action)
        self.assertEqual(p3.costume_action["outfit"], "evening_dress")

        # Case D: Invalid / malformed costume_action silently degrades to None with ZERO lost segments
        for bad_ca in (
            '{"type":"change","outfit":"nonexistent_armor","trigger":"user_request"}',
            '{"type":"slot_update","outfit":"standard","slots":{"headgear":"halo"}}',
            '{"type":"delete_all_files"}',
            'not_an_object',
        ):
            raw = (
                '{"segments":[{"ja":"安全な台詞は絶対に失われませんよ。","zh":"安全台词绝不会丢失哦。","emotion":"neutral"}],'
                f'"costume_action":{bad_ca}}}'
            )
            p_bad = llm_client.IncrementalSegmentStreamParser(max_segments=6)
            got = []
            for i in range(0, len(raw), 5):
                got.extend(p_bad.feed(raw[i : i + 5]))
            self.assertEqual(len(got), 1, f"Lost segment on invalid costume_action: {bad_ca}")
            self.assertIsNone(p_bad.costume_action, f"Invalid costume_action must degrade to None: {bad_ca}")

        # Case E: Mock mode deterministic inquiry vs change triggers
        segs_inq, ca_inq = llm_client.generate_mock_costume_turn(
            "你现在穿着什么衣服呀？",
            costume_state={"outfit": "maid", "slots": {"headgear": "none", "cape": "off", "eyepatch": "off"}},
        )
        self.assertGreaterEqual(len(segs_inq), 1)
        self.assertIsNone(ca_inq)
        self.assertIn("女仆", segs_inq[0]["zh"])


# ---------------------------------------------------------------------------
# AC10: Persona rules, 2nd-turn 100% compliance, cooldown & 0 self-interrupt
# ---------------------------------------------------------------------------

class TestAC10PersonaTsundereComplianceCooldownAndZeroSelfInterrupt(unittest.TestCase):
    def test_ac10_persona_rules_cp932_length_and_zero_bad_ja_words(self):
        p_path = STUDIO / "prompts" / "persona.txt"
        lines = p_path.read_text(encoding="utf-8").splitlines()
        full_txt = "\n".join(lines)

        # Canon anchors & eyeGlow rules intact
        for anchor in (
            "惠惠",
            "爆裂魔法",
            "红魔族",
            "点仔",
            "芸芸",
            "达克妮丝",
            "阿克娅",
            "ウォルバク",
            "exhausted",
        ):
            self.assertIn(anchor, full_txt, f"Missing canon anchor in persona.txt: {anchor}")

        # Task 7 costume rules present
        for tok in (
            "costume_action",
            "user_request",
            "refuse_tsundere",
            "autonomous",
            "wizard_hat",
            "beast_ears",
        ):
            self.assertIn(tok, full_txt, f"Missing Task 7 rule token in persona.txt: {tok}")

        from persona_protocol import check_protocol, protocol_replies
        check_protocol(self, full_txt)
        json_examples = list(protocol_replies())
        self.assertGreaterEqual(len(json_examples), 7)
        found_costume_example = False
        for ex_line in json_examples:
            doc = json.loads(ex_line)
            if "costume_action" in doc:
                found_costume_example = True
                norm = llm_client.validate_and_normalize_costume_action(doc["costume_action"])
                self.assertIsNotNone(norm, f"Mock costume_action invalid: {doc['costume_action']}")
            for seg in doc["segments"]:
                ja = seg.get("ja", "")
                if seg.get("lang", "ja") == "zh":
                    self.assertEqual(ja, "")
                    continue
                ja.encode("cp932")  # raises UnicodeEncodeError if non-cp932
                self.assertTrue(30 <= len(ja) <= 95, f"Example ja length out of [30,95] ({len(ja)}): {ja}")
                for bad in BAD_JA_WORDS:
                    self.assertNotIn(bad, ja, f"Forbidden word {bad!r} in persona example: {ja}")
        self.assertTrue(found_costume_example, "Missing top-level costume_action sample")

    def test_ac10_l1_ledger_second_turn_100pct_compliance_and_autonomous_cooldown(self):
        with tempfile.TemporaryDirectory() as td:
            # 1. Stubbed upstream that stubbornly refuses on Turn 1 AND tries to refuse again on Turn 2:
            #    server L1 ledger MUST inject mandatory compliance AND synthesize fallback compliance on Turn 2!
            refuse_calls = []

            def stubborn_refuse_fn(user_msg, dyn_ctx, cstate, ledger):
                refuse_calls.append({"msg": user_msg, "dyn_ctx": dyn_ctx})
                segs = [
                    {
                        "ja": "ちょ、ちょっと待ってください！急に着替えろだなんて恥ずかしいですよ！",
                        "zh": "等、等一下！突然让人家换装太害羞了！",
                        "emotion": "shy",
                        "lang": "ja",
                    }
                ]
                ca = {
                    "type": "keep",
                    "outfit": "school_outfit",
                    "slots": None,
                    "transition_steps": [],
                    "trigger": "user_request",
                    "compliance": "refuse_tsundere",
                    "vfx": "none",
                }
                return segs, ca

            stub = _StubLLMClient(mode="openai_compat", custom_stream_fn=stubborn_refuse_fn)
            srv, _ = _make_fake_server(pathlib.Path(td), stub)

            # Turn 1: explicit request -> refusal recorded
            st1, _, b1 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "惠惠换上泳装给我看吧！",
                    "costume_state": {"outfit": "school_outfit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st1, 200)
            done1 = [json.loads(x) for x in b1.decode("utf-8").splitlines() if x.strip()][-1]
            self.assertEqual(done1["costume_action"]["type"], "keep")
            self.assertEqual(done1["costume_action"]["compliance"], "refuse_tsundere")
            self.assertTrue(srv._costume_ledger["last_refusal_active"])
            self.assertEqual(srv._costume_ledger["last_requested_target"]["outfit"], "swimsuit")

            # Turn 2: user insists -> MUST inject mandatory compliance AND server fallback MUST force change to swimsuit!
            st2, _, b2 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "拜托啦求求你了，就换一下嘛！",
                    "costume_state": {"outfit": "school_outfit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st2, 200)
            self.assertIn("swimsuit", refuse_calls[-1]["dyn_ctx"])
            self.assertIn("user_request", refuse_calls[-1]["dyn_ctx"])
            done2 = [json.loads(x) for x in b2.decode("utf-8").splitlines() if x.strip()][-1]
            ca2 = done2["costume_action"]
            self.assertIsNotNone(ca2)
            self.assertEqual(ca2["type"], "change")
            self.assertEqual(ca2["outfit"], "swimsuit")
            self.assertIn(ca2["compliance"], ("comply_tsundere", "comply_shy", "comply_proud"))

            # 2. Autonomous cooldown gate (>=600s AND >=3 turns):
            def auto_pajamas_fn(user_msg, dyn_ctx, cstate, ledger):
                segs = [
                    {
                        "ja": "もう遅いですし、そろそろパジャマに着替えて休みましょうか。",
                        "zh": "已经很晚了，差不多换上睡衣休息吧。",
                        "emotion": "neutral",
                        "lang": "ja",
                    }
                ]
                ca = {
                    "type": "change",
                    "outfit": "pajamas",
                    "slots": None,
                    "transition_steps": [],
                    "trigger": "autonomous",
                    "compliance": "autonomous_context",
                    "vfx": "starry_smoke",
                }
                return segs, ca

            stub.custom_stream_fn = auto_pajamas_fn

            # Turn 3: First autonomous change (cooldown initially ready) -> MUST succeed and arm cooldown
            st3, _, b3 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "好困啊准备睡觉了晚安",
                    "costume_state": {"outfit": "swimsuit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st3, 200)
            done3 = [json.loads(x) for x in b3.decode("utf-8").splitlines() if x.strip()][-1]
            self.assertIsNotNone(done3.get("costume_action"))
            self.assertEqual(done3["costume_action"]["trigger"], "autonomous")
            self.assertEqual(done3["costume_action"]["outfit"], "pajamas")

            # Turn 4: Immediately next turn (<600s and <3 turns) -> MUST suppress autonomous change to None
            st4, _, b4 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "好困啊准备睡觉了晚安",
                    "costume_state": {"outfit": "school_outfit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st4, 200)
            done4 = [json.loads(x) for x in b4.decode("utf-8").splitlines() if x.strip()][-1]
            self.assertIsNone(
                done4.get("costume_action"),
                "Autonomous costume change MUST be suppressed while cooldown (<600s or <3 turns) is active",
            )

            # Turn 5: Time elapsed >=650s ONLY (turns diff = 2 < 3) -> STILL suppressed!
            srv._costume_ledger["last_auto_ts"] = time.monotonic() - 650.0
            st5, _, b5 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "好困啊准备睡觉了晚安",
                    "costume_state": {"outfit": "school_outfit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st5, 200)
            done5 = [json.loads(x) for x in b5.decode("utf-8").splitlines() if x.strip()][-1]
            self.assertIsNone(done5.get("costume_action"), "Must still suppress when turns < 3 even if >=600s")

            # Turn 6: BOTH elapsed >=650s AND turns >= 3 -> MUST pass!
            srv._costume_ledger["last_auto_ts"] = time.monotonic() - 650.0
            srv._costume_ledger["turn_seq"] = srv._costume_ledger["last_auto_turn"] + 4
            st6, _, b6 = _http_dispatch(
                "POST",
                "/api/chat/stream",
                body={
                    "message": "好困啊准备睡觉了晚安",
                    "costume_state": {"outfit": "school_outfit"},
                },
                fake_server=srv,
            )
            self.assertEqual(st6, 200)
            done6 = [json.loads(x) for x in b6.decode("utf-8").splitlines() if x.strip()][-1]
            ca6 = done6.get("costume_action")
            self.assertIsNotNone(ca6, "Autonomous costume change should be allowed once >=600s AND >=3 turns elapsed")
            self.assertEqual(ca6["trigger"], "autonomous")
            self.assertEqual(ca6["outfit"], "pajamas")

            # 3. DELETE /api/chat/history resets _costume_ledger cleanly
            st_del, _, _ = _http_dispatch("DELETE", "/api/chat/history", fake_server=srv)
            self.assertEqual(st_del, 200)
            self.assertEqual(srv._costume_ledger["turn_seq"], 0)
            self.assertEqual(srv._costume_ledger["last_change_turn"], -1)
            self.assertFalse(srv._costume_ledger["last_refusal_active"])
            self.assertIsNone(srv._costume_ledger["last_requested_target"])
            srv.memory_store.close()

    def test_ac10_dialogue_controller_zero_self_interrupt_on_ai_costume_action(self):
        dc_mod = str(STUDIO / "js" / "dialogue-controller.js")
        js = f"""
import {{ DialogueController }} from {json.dumps(dc_mod)};

async function runCase(useStream) {{
  let interruptCalls = 0;
  const played = [];
  const costumeActions = [];
  const sentBodies = [];

  const stubStage = {{
    setAnticipationActive() {{}},
    preloadEmotion: async () => true,
    applyDirectorPlan: async () => ({{ motion: '00_Shame_01' }}),
    applyEmotion: async () => ({{ motion: '00_Shame_01' }}),
  }};
  const stubAudio = {{
    supportsAudioStartSync: false,
    isSpeaking: () => false,
    unlockAudio() {{}},
    startThinkingKeepalive() {{}},
    stopThinkingKeepalive() {{}},
    ensureAudioReady: async () => true,
    stop() {{}},
    async speakStream(payload) {{
      played.push(payload.text);
      await Promise.resolve();
      return {{ ok: true, aborted: false, chunks: 2 }};
    }},
    async synthesizeWav(payload) {{
      return {{ audioBuffer: {{ duration: 0.3, _text: payload.text }}, wavBlob: null, pcmInfo: null }};
    }},
    async playDecodedBuffer(buf) {{
      played.push(buf?._text || 'decoded');
      await Promise.resolve();
      return {{ ok: true, aborted: false }};
    }},
    async waitForPlaybackEnd() {{}},
  }};

  const aiAction = {{
    type: 'change',
    outfit: 'swimsuit',
    slots: null,
    transition_steps: [],
    trigger: 'user_request',
    compliance: 'comply_shy',
    vfx: 'starry_smoke',
  }};

  const dc = new DialogueController({{
    stage: stubStage,
    audioBus: stubAudio,
    getCostumeState: () => ({{ outfit: 'school_outfit', slots: {{ headgear: 'none', cape: 'off', eyepatch: 'off' }} }}),
    onCostumeAction: async (action, meta) => {{
      costumeActions.push({{ action, meta }});
    }},
    fetchImpl: async (url, init) => {{
      sentBodies.push(JSON.parse(init.body));
      if (useStream) {{
        const lines = [
          JSON.stringify({{ type: 'segment', index: 0, segment: {{ ja: '一段目の発話ですよ！', zh: '第一段发言哦！', emotion: 'shy', lang: 'ja' }} }}) + '\\n',
          JSON.stringify({{ type: 'segment', index: 1, segment: {{ ja: '二段目も中断されずに最後まで話します！', zh: '第二段也不会被打断完整说完！', emotion: 'happy', lang: 'ja' }} }}) + '\\n',
          JSON.stringify({{ type: 'done', ok: true, segments_count: 2, costume_action: aiAction }}) + '\\n',
        ];
        let idx = 0;
        return {{
          ok: true,
          status: 200,
          headers: {{ get: () => 'application/x-ndjson' }},
          body: {{
            getReader: () => ({{
              async read() {{
                if (idx >= lines.length) return {{ done: true, value: undefined }};
                return {{ done: false, value: lines[idx++] }};
              }},
              cancel() {{}},
            }}),
          }},
        }};
      }}
      if (url === '/api/chat/stream') {{
        return {{ ok: false, status: 404 }};
      }}
      return {{
        ok: true,
        status: 200,
        headers: {{ get: () => 'application/json' }},
        json: async () => ({{
          ok: true,
          segments: [
            {{ ja: '同期モードの一段目です！', zh: '同步第一段！', emotion: 'shy', lang: 'ja' }},
            {{ ja: '同期モードの二段目です！', zh: '同步第二段！', emotion: 'happy', lang: 'ja' }},
          ],
          costume_action: aiAction,
        }}),
      }};
    }},
  }});

  const origInterrupt = dc.interrupt.bind(dc);
  dc.interrupt = (...args) => {{
    interruptCalls += 1;
    return origInterrupt(...args);
  }};

  const res = await dc.sendMessage('惠惠换上泳装吧！');
  return {{
    ok: res.ok,
    interruptCalls,
    played,
    costumeActions,
    finalState: dc.getState().state,
    sentCostumeState: sentBodies[0]?.costume_state || null,
  }};
}}

const streamRes = await runCase(true);
const syncRes = await runCase(false);
print("__JSON__:" + JSON.stringify({{ streamRes, syncRes }}));
"""
        r = _run_jsc_module(js)
        for key in ("streamRes", "syncRes"):
            c = r[key]
            self.assertTrue(c["ok"], f"{key} turn did not finish ok")
            self.assertEqual(c["interruptCalls"], 0, f"{key} self-interrupted on AI costume_action!")
            self.assertEqual(len(c["played"]), 2, f"{key} did not play all segments to completion")
            self.assertEqual(len(c["costumeActions"]), 1)
            self.assertTrue(c["costumeActions"][0]["meta"]["fromAiTurn"])
            self.assertEqual(c["costumeActions"][0]["action"]["outfit"], "swimsuit")
            self.assertEqual(c["finalState"], "idle")
            self.assertEqual(c["sentCostumeState"]["outfit"], "school_outfit")


# ---------------------------------------------------------------------------
# AC11: Studio UI controls, CSS & exact 48 window.__MEGUMIN_STUDIO__ hooks
# ---------------------------------------------------------------------------

class TestAC11StudioUiControlsAnd48Hooks(unittest.TestCase):
    def test_ac11_dom_controls_css_and_zero_unsafe_html(self):
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")

        required_dom_ids = (
            "wardrobeCard",
            "costumeGrid",
            "standardSlotBar",
            "btnSlotHeadNone",
            "btnSlotHeadHat",
            "btnSlotHeadEars",
            "btnSlotCape",
            "btnSlotEyepatch",
            "btnFrameFull",
            "btnFrameHalf",
            "btnFrameCloseup",
            "costumeVfxBar",
            "costumeVfxSelect",
            "btnPreviewCostumeVfx",
            "chkCostumeSfx",
        )
        for dom_id in required_dom_ids:
            self.assertRegex(html, rf'\bid="{re.escape(dom_id)}"', f"Missing DOM id=#{dom_id} in index.html")

        # chkCostumeSfx must NOT have `checked` attribute by default
        chk_m = re.search(r'<input\b[^>]*id="chkCostumeSfx"[^>]*>', html)
        self.assertIsNotNone(chk_m)
        self.assertNotIn("checked", chk_m.group(0).lower(), "#chkCostumeSfx must be unchecked by default")

        # All 5 VFX presets present in #costumeVfxSelect
        sel_m = re.search(r'<select\b[^>]*id="costumeVfxSelect"[^>]*>([\s\S]*?)</select>', html)
        self.assertIsNotNone(sel_m)
        for vfx_id in EXPECTED_5_VFX_PRESETS:
            self.assertIn(f'value="{vfx_id}"', sel_m.group(1))

        # 0 unsafe HTML sinks
        unsafe_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
        self.assertIsNone(unsafe_re.search(html))

        # Inline <script type="module"> passes jsc checkModuleSyntax
        mod_m = re.search(r'<script\s+type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(mod_m)
        proc = subprocess.run(
            [JSC_BIN, "-e", f"checkModuleSyntax({json.dumps(mod_m.group(1))});"],
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, f"index.html module syntax error: {proc.stdout}\n{proc.stderr}")

        # CSS balanced braces and required selectors
        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced braces in style.css")
        for sel in (".wardrobe-card", ".costume-grid", ".standard-slot-bar", ".slot-locked", ".costume-vfx-bar"):
            self.assertIn(sel, css, f"Missing CSS selector {sel} in style.css")

    def test_ac11_exact_48_studio_hooks_and_localstorage_keys(self):
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        blk = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(blk, "Missing window.__MEGUMIN_STUDIO__ object in index.html")
        hooks = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", blk.group(1), flags=re.M)
        self.assertEqual(len(hooks), 48, f"Expected exact 48 hooks, got {len(hooks)}: {hooks}")
        self.assertEqual(len(set(hooks)), 48, "Duplicate hook keys found")
        self.assertTrue(set(EXPECTED_40_LEGACY_HOOKS).issubset(set(hooks)))
        self.assertEqual(set(hooks) - set(EXPECTED_40_LEGACY_HOOKS), EXPECTED_8_NEW_STUDIO_HOOKS)

        for storage_key in ("megumin_costume_state_v1", "megumin_camera_mode_v1", "megumin_costume_vfx_v1"):
            self.assertIn(storage_key, html, f"Missing localStorage key {storage_key}")

        # Exercise all 8 new stage-backed hooks in bare jsc -m
        stage_mod = str(STUDIO / "js" / "live2d-stage.js")
        js = f"""
import {{ MeguminLive2DStage }} from {json.dumps(stage_mod)};

const stage = new MeguminLive2DStage({{
  stageArea: {{ clientWidth: 1020, clientHeight: 840 }},
  initialCameraMode: 'half',
  initialVfxPreset: 'crimson_magic_circle',
  initialSfxEnabled: false,
}});
const cat = stage.getCostumeCatalog();
const st0 = stage.getCostumeState();
const cam0 = stage.getCameraMode();
const cam1 = stage.setCameraMode('full', {{ immediate: true }});
const vfxBad = stage.setCostumeVfxPreset('unknown_vfx');
const vfxOk = stage.setCostumeVfxPreset('petal_swirl', {{ sfxEnabled: true }});
const prevOk = await stage.previewCostumeVfx('petal_swirl', {{ simulateSync: true }});
const badOutfit = await stage.setCostume('not_real');
const badSlot = await stage.setStandardSlot('hat', 'on');

print("__JSON__:" + JSON.stringify({{
  outfitsCount: cat.outfits.length,
  carriersCount: Object.keys(cat.carriers).length,
  vfxCount: cat.vfxPresets.length,
  st0Keys: Object.keys(st0).sort(),
  defaultOutfit: st0.outfit,
  cam0Mode: cam0.mode,
  cam1Mode: cam1.mode,
  vfxBad,
  vfxOk,
  prevOk,
  badOutfit,
  badSlot,
}}));
"""
        r = _run_jsc_module(js)
        self.assertEqual(r["outfitsCount"], 11)
        self.assertEqual(r["carriersCount"], 14)
        self.assertEqual(r["vfxCount"], 5)
        self.assertEqual(r["defaultOutfit"], "school_outfit")
        self.assertEqual(r["cam0Mode"], "half")
        self.assertEqual(r["cam1Mode"], "full")
        self.assertFalse(r["vfxBad"]["ok"])
        self.assertTrue(r["vfxOk"]["ok"])
        self.assertEqual(r["vfxOk"]["vfxPreset"], "petal_swirl")
        self.assertTrue(r["vfxOk"]["sfxEnabled"])
        self.assertTrue(r["prevOk"]["ok"])
        self.assertGreater(r["prevOk"]["activeParticlesPeak"], 0)
        self.assertFalse(r["badOutfit"]["ok"])
        self.assertFalse(r["badSlot"]["ok"])


# ---------------------------------------------------------------------------
# AC12: Untouched 9 legacy tests, AST scope on 2 aligned tests & DB integrity
# ---------------------------------------------------------------------------

def _ast_method_map(py_path: pathlib.Path) -> tuple[dict[str, str], dict[str, tuple[str, int]]]:
    """Return (top_level_assign_dumps, method_or_func_dumps_and_assert_counts)."""
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    top_assigns: dict[str, str] = {}
    funcs: dict[str, tuple[str, int]] = {}

    def _count_asserts(node: ast.AST) -> int:
        cnt = 0
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assert):
                cnt += 1
            elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                if sub.func.attr.startswith("assert"):
                    cnt += 1
        return cnt

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            top_assigns[node.targets[0].id] = ast.dump(node, include_attributes=False)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs[node.name] = (ast.dump(node, include_attributes=False), _count_asserts(node))
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qname = f"{node.name}.{item.name}"
                    funcs[qname] = (ast.dump(item, include_attributes=False), _count_asserts(item))
    return top_assigns, funcs


class TestAC12RegressionScopeAndFormalDbIntegrity(unittest.TestCase):
    def test_ac12_untouched_9_legacy_tests_sha256_exact(self):
        self.assertEqual(len(UNTOUCHED_9_TEST_SHA256), 9)
        reviewed = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").companion
        for fname, expected_sha in reviewed(UNTOUCHED_9_TEST_SHA256, tests=True).items():
            fpath = STUDIO / "tests" / fname
            self.assertTrue(fpath.is_file(), f"Missing untouched test file: {fname}")
            self.assertEqual(_sha256_file(fpath), expected_sha, f"Untouched legacy test altered: {fname}")

    def test_ac12_aligned_2_tests_ast_scope_and_non_weakening(self):
        # 1. test_task4_exhausted_and_audio_dynamics.py
        t4_bak = BASELINE_DIR / "tests__test_task4_exhausted_and_audio_dynamics.py.bak"
        t4_live = STUDIO / "tests" / "test_task4_exhausted_and_audio_dynamics.py"
        # Phase 1 added stream and EQ assertions in test_11. Pin the entire revised suite.
        reviewed = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors").companion
        expected = reviewed({t4_live.name: "a2be006724d8369feff7b823f76046a65dda2a14a0299e54c65195af0f453f3d"}, tests=True)
        self.assertEqual(_sha256_file(t4_live), expected[t4_live.name])
        t4_top_b, t4_fn_b = _ast_method_map(t4_bak)
        t4_top_l, t4_fn_l = _ast_method_map(t4_live)

        # Top-level EXPECTED_40_STUDIO_HOOKS (and ALL other top-level constants) must be 100% untouched!
        self.assertEqual(t4_top_b, t4_top_l, "Top-level constants in test_task4 must NOT be edited")
        self.assertEqual(set(t4_fn_b.keys()), set(t4_fn_l.keys()))
        changed_t4 = [k for k in t4_fn_b if t4_fn_b[k][0] != t4_fn_l[k][0]]
        self.assertEqual(
            [k.split(".")[-1] for k in changed_t4],
            [
                "test_05_persona_13_flavors_trailing_system_cache_mock_and_rag_cooldown",
                "test_08_voiced_rms_eq_bidirectional_emotion_db_limiter_and_lipsync_decoupling",
                "test_10_qwen_sampling_coupling_clamp_and_manual_direct_passthrough",
                "test_11_dual_driver_decoupled_lipsync_3seg_arc_and_interrupt",
                "test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks",
            ],
            f"Unexpected methods modified in test_task4: {changed_t4}",
        )
        # Non-weakening: assertion count must stay >= baseline for every aligned method
        for k4 in changed_t4:
            self.assertGreaterEqual(t4_fn_l[k4][1], t4_fn_b[k4][1], f"Assertion count dropped in {k4}")

        # 2. test_task5_streaming_and_zero_desync.py
        t5_bak = BASELINE_DIR / "tests__test_task5_streaming_and_zero_desync.py.bak"
        t5_live = STUDIO / "tests" / "test_task5_streaming_and_zero_desync.py"
        t5_top_b, t5_fn_b = _ast_method_map(t5_bak)
        t5_top_l, t5_fn_l = _ast_method_map(t5_live)

        changed_t5_top = [k for k in set(t5_top_b) | set(t5_top_l) if t5_top_b.get(k) != t5_top_l.get(k)]
        self.assertEqual(changed_t5_top, ["ALIGNED_LEGACY_METHODS"], f"Unexpected top-level edits in test_task5: {changed_t5_top}")
        self.assertEqual(set(t5_fn_b.keys()), set(t5_fn_l.keys()))
        changed_t5_fn = [k for k in t5_fn_b if t5_fn_b[k][0] != t5_fn_l[k][0]]
        self.assertEqual(
            [k.split(".")[-1] for k in changed_t5_fn],
            [
                "test_ac01_stdlib_8_bare_jsc_xss_46_anchors_metadata_and_40_hooks",
                "test_ac12_6_untouched_tests_sha_and_aligned_diff_scoped_to_5_methods",
                "test_ac04_b3_adaptive_wsola_lead_and_reanchor_2ms_cosine_ramp",
                "test_ac05_b4_single_24khz_source_dual_branch_waveshaper_and_replay_isolation",
                "test_ac06_b5_blocksize_lock_b6_delay_formula_html5_zero_delay_and_b7_calibration",
                "test_ac09_frontend_streaming_clause0a_0b_continuation_fallback_and_interrupt",
            ],
            f"Unexpected methods modified in test_task5: {changed_t5_fn}",
        )
        for k5 in changed_t5_fn:
            self.assertGreaterEqual(t5_fn_l[k5][1], t5_fn_b[k5][1], f"Assertion count dropped in {k5}")

    def test_ac12_formal_db_readonly_integrity_and_zero_test_pollution(self):
        self.assertTrue(FORMAL_DB_PATH.is_file())
        cur_sha = _sha256_file(FORMAL_DB_PATH)
        self.assertEqual(
            cur_sha,
            _INITIAL_FORMAL_DB_SHA256,
            "Formal data/memory.sqlite3 was modified during test execution!",
        )
        _, counts = _logical_sqlite_hash(FORMAL_DB_PATH)
        self.assertEqual(
            set(counts.keys()),
            {"dialogue_turns", "explosion_scores", "schema_meta", "user_profile_facts"},
        )


if __name__ == "__main__":
    unittest.main()
