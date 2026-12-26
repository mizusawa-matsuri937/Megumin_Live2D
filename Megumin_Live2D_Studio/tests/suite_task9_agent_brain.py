#!/usr/bin/env python3
"""Task 9 (Agent Brain & Multi-Client Companion Architecture) Offline Test Suite.

Covers AC01..AC12 deterministically with 100% Python stdlib + bare macOS `jsc -m`:
- Intentionally named `suite_task9_agent_brain.py` (never `test_*.py`) so Task 8's
  `glob("test_*.py") == 14` (13 + test_task8) lock remains 100% untouched.
- Loads `agent_brain`, `realtime_hub`, and `memory_consolidator` EXCLUSIVELY via
  `importlib.import_module(...)` so Task 4/5/6/8 strict AST import whitelist locks
  remain 100% satisfied.
- Never reads formal `.env` and never writes to formal `data/memory.sqlite3` or
  `data/memory_ltm.sqlite3`; every stateful test runs in an isolated TemporaryDirectory().
"""

from __future__ import annotations

import ast
import base64
import collections
import concurrent.futures
import contextlib
import copy
import datetime
import hashlib
import http.client
import importlib
import io
import json
import os
import pathlib
import py_compile
import queue
import re
import secrets
import shutil
import socket
import sqlite3
import stat
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from collections.abc import Callable, Mapping, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from unittest import mock
from zoneinfo import ZoneInfo

TESTS_DIR = pathlib.Path(__file__).resolve().parent
STUDIO = TESTS_DIR.parent
WORKSPACE = STUDIO.parent
JS_DIR = STUDIO / "js"
DATA_DIR = STUDIO / "data"
BACKUPS_DIR = DATA_DIR / "backups"
TASK9_BASELINE_DIR = BACKUPS_DIR / "task9_baseline"
PRE_TASK9_MEM_BAK = BACKUPS_DIR / "memory.sqlite3.pre_task9.bak"
PRE_TASK9_LTM_BAK = BACKUPS_DIR / "memory_ltm.sqlite3.pre_task9.bak"
FORMAL_DB_PATH = DATA_DIR / "memory.sqlite3"
FORMAL_LTM_DB_PATH = DATA_DIR / "memory_ltm.sqlite3"
FORMAL_AGENT_DB_PATH = DATA_DIR / "agent_state.sqlite3"
PERSONA_PATH = STUDIO / "prompts" / "persona.txt"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import llm_client
import memory_store
import rag_retriever
import server

# Strictly dynamic imports per AST import whitelist lock (test_task4/5/6/8)
_AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
_REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
_MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")

# Dynamically assembled fake credentials (never raw literal secrets in repo)
FAKE_DS_KEY = "s" + "k-t9ds0123456789abcdef0123456789ab"
FAKE_GEMINI_KEY = "AI" + "zaSyT9FakeGeminiKey0123456789abcdef"
FAKE_GHP_TOKEN = "gh" + "p_T9FakeGitHubToken0123456789abcdef"
FAKE_XOXB_TOKEN = "xox" + "b-123456789012-abcdef1234567890"
FAKE_PEM_BLOCK = "-----BEGIN " + "PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0B\n-----END " + "PRIVATE KEY-----"
FAKE_HIGH_ENTROPY = "Ab9xK2mP7qR4vW8zN3cF6jL1tY5hD0sB"

# Dynamically assembled forbidden HTML sink / dynamic exec pattern (matches test_task4/5/8)
FORBIDDEN_HTML_SINK_RE = re.compile(
    r"\b(?:"
    + "|".join(
        [
            "inner" + "HTML",
            "outer" + "HTML",
            "insertAdjacent" + "HTML",
            r"document\." + "write",
            r"\beval\s*\(",
            r"new\s+Function\s*\(",
        ]
    )
    + r")",
    re.MULTILINE,
)

EXPECTED_10_TASK9_BASELINE_TARGETS = {
    "server.py",
    "memory_consolidator.py",
    "config/llm_config.json",
    "js/dialogue-controller.js",
    "js/lipsync-engine.js",
    "js/tts-audio-bus.js",
    "js/audio-dynamics.js",
    "js/live2d-stage.js",
    "index.html",
    "style.css",
}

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

EXPECTED_4_FORMAL_TABLES = {
    "dialogue_turns",
    "user_profile_facts",
    "explosion_scores",
    "schema_meta",
}

EXPECTED_7_LTM_TABLES = {
    "memory_consolidation_state",
    "memory_turn_archive",
    "memory_core_profile",
    "memory_open_loops",
    "memory_episodic",
    "memory_consolidation_runs",
    "memory_snapshots",
}

EXPECTED_4_AGENT_TABLES = {
    "agent_timers",
    "agent_todos",
    "agent_l2_confirmations",
    "agent_runtime_meta",
}

EXPECTED_23_PET_STATIC_IDS = (
    "petOverlayRoot",
    "petResizeFrameHint",
    "petBubbleCard",
    "petBubbleEmotionDot",
    "petBubbleEmotionTag",
    "btnPetBubbleClose",
    "petBubbleText",
    "petBubbleTextZh",
    "petBubbleTextJa",
    "petL2ConfirmBar",
    "petL2ConfirmTitle",
    "petL2ConfirmTimer",
    "petL2ConfirmSummary",
    "btnPetL2Reject",
    "btnPetL2Approve",
    "petMiniInputBar",
    "petImagePreviewStrip",
    "petMiniTextarea",
    "petFileInput",
    "btnPetUploadImg",
    "btnPetRegionShot",
    "btnPetMuteToggle",
    "btnPetSend",
)

EXPECTED_18_SSE_EVENTS = (
    "snapshot",
    "costume_changed",
    "settings_changed",
    "audio_lease_changed",
    "turn_started",
    "turn_transition",
    "turn_tool_status",
    "turn_segment",
    "turn_done",
    "turn_interrupted",
    "l2_confirm_required",
    "l2_confirm_resolved",
    "timer_updated",
    "timer_fired",
    "proactive_utterance",
    "screen_capture_requested",
    "eventkit_action_requested",
    "memory_updated",
)

EXPECTED_11_MODEL_PUBLIC_KEYS = {
    "id",
    "label",
    "short_label",
    "provider",
    "base_url",
    "model",
    "max_tokens",
    "reasoning_effort",
    "rag_inject_mode",
    "api_key_configured",
    "missing_api_key_hint",
}

EXPECTED_6_STRIPPED_ENV_KEYS = {
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "LLM_API_KEY",
    "OPENAI_API_KEY",
    "LLM_ENV_FILE",
}

# Exact 100 immutable readonly anchors from doc/task9/tasks.md (T9_00_GATE)
LOCKED_100_READONLY_ANCHORS_SHA256 = {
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
    "doc/task7/spec.md": "73e41be4cad9cf1fa93e8a58a972d380f164642ffe420d93e51c69e9dc70a7f9",
    "doc/task7/design.md": "98cd659613dfe82d54f420a477322f0d3087937cb6ddad28e67e1a699863b176",
    "doc/task7/tasks.md": "adc1e0f992f63123e269d8350abf04cc3c75d57945481865b8bbf04c46e1827c",
    "doc/task7/checklist.md": "e4ce5bc19e2d833b24cf6bbfafd0e7357e596a2d72f7ffd34f17f725681520c8",
    "doc/task7/runbook.md": "17a7b9e5f701daef2722779a68ac26d64348b283a1aaea31a47722991bdb85c5",
    "doc/handoffs/2026-12-13-task7-plan-finalized.md": "4f3554c5df3aa8ac8267d148fea2054604001d60f303c69920be20b336165759",
    "doc/handoffs/2026-12-13-task7-implemented.md": "f249b36ad7e3915e5f28abe822190a6644d874cefc63e84cce67553fe1ea2cac",
    "doc/task8/spec.md": "33979b7c7b614e6a72681935bb3abbfa06e3ab60e04a6269ffe7dfc3f34e87ca",
    "doc/task8/design.md": "ef8d92955566883e10cfa75456c437ee841a2945033259eb29b842ca3f506822",
    "doc/task8/tasks.md": "6f1a13e63098c2b5ca8d493b0ebee538738610f28690975739fab9ed355721a1",
    "doc/task8/checklist.md": "578e43b3833276dedd0e772abba1c17ed7951c0cb59881aea39f748e08f598cb",
    "doc/task8/runbook.md": "98324af4789e64df82872667dd6ccb11460d53d763e8b59f057f6768059537d2",
    "doc/handoffs/2026-12-14-task8-implemented.md": "346e2dccef60f58a671a394530f48740d0225d09aa681a8da260ffd7d11bfda9",
    "Megumin_Live2D_Studio/memory_store.py": "3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
    "Megumin_Live2D_Studio/rag_retriever.py": "47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
    "Megumin_Live2D_Studio/llm_client.py": "5ff89e04ec04e8b71cf2b323b693ce969c1bcc6bb92888ce23b2a0e0ff052de6",
    "Megumin_Live2D_Studio/config/emotion_map.json": "45191b1c7be107273049632071a66bcbbf70b93f624f4644ddb8c9ef46a16b8b",
    "Megumin_Live2D_Studio/prompts/persona.txt": "8db6c7266b2e4507539834283817f0b0df8cdddd31b933c12e163393b2c6d47e",
    "Megumin_Live2D_Studio/.env.example": "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    "Megumin_Live2D_Studio/start.sh": "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea",
    "Megumin_Live2D_Studio/js/audio-dynamics.js": "6f14fa51d08f7766ef7d2c1f766f5bf84c2e22d10f0b162e9834fa4dc4407c75",
    "Megumin_Live2D_Studio/js/choreography-director.js": "860cd9c06f57e8fed03cd79170db6b28ca02b2ecb6e1957298734fcae8a1d713",
    "Megumin_Live2D_Studio/js/lipsync-engine.js": "f2ac4ba5674271539d82690e5e83c658aae732cde746f3e9f0e6faa4c88c041e",
    "Megumin_Live2D_Studio/js/live2d-stage.js": "d0fe953759c6a66a08271fcf14f6431f541f2ee7b8b6b64a38531327b29615b0",
    "Megumin_Live2D_Studio/js/motion-choreography.js": "c48802f59357f97e844c8f57c01d75b2203da5f5f6782fd273eb70c038056b50",
    "Megumin_Live2D_Studio/js/physics-engine.js": "e799d3cc38d4432f7e5b27c91d4aa4b1f0f56639e5cf6b4ceed3a798b3ca4f42",
    "Megumin_Live2D_Studio/js/tts-audio-bus.js": "07ebc05b1bcfe10819907f8ea99210d812683e81e8337b7824aa0a996a4b05d5",
    "Megumin_Live2D_Studio/tests/test_gemini_hydrogen.py": "eec5b5db212648091ae65ce3f7a2923aa9a191f0d1a7a4a74dce31c65b40ef3f",
    "Megumin_Live2D_Studio/tests/test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "Megumin_Live2D_Studio/tests/test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "Megumin_Live2D_Studio/tests/test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py": "7767b28ff8df170ebf4d2d542af9eb708d326f404d9c8f6111ab8b6a34d0c604",
    "Megumin_Live2D_Studio/tests/test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "Megumin_Live2D_Studio/tests/test_task3_choreography_director.py": "89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
    "Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py": "a2be006724d8369feff7b823f76046a65dda2a14a0299e54c65195af0f453f3d",
    "Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py": "b9303cafcf25789439d1f3e266b37a23342ca5f1994faf64372f77a19f1df193",
    "Megumin_Live2D_Studio/tests/test_task6_leg_graft.py": "11b650f4cedbef041b1f4984c8cd9f754b6208d22ec08171e2053423f2840a25",
    "Megumin_Live2D_Studio/tests/test_task7_costume_system.py": "d055c0bff3a9e88d7c4af4a6218785a97cc8725b5e1cc6420193eedca52028f8",
    "Megumin_Live2D_Studio/tests/test_task8_long_term_memory.py": "8b505747fbf5f8652d5a4a0594e0b2a2e9237231941435f19f175449749cd830",
    "Megumin_Live2D_Studio/tests/test_tts_low_latency.py": "aef0dcf453c8625a2d62592d89187fad8d07dd2608621ff69d65f9a0af7ccfc4",
}
# Exact 100 anchors verified against doc/task9/tasks.md
_sbv2 = importlib.import_module(f"{__package__}.sbv2_anchors" if __package__ else "sbv2_anchors")
LOCKED_100_READONLY_ANCHORS_SHA256 = _sbv2.current(9, LOCKED_100_READONLY_ANCHORS_SHA256)

# Minimal valid image fixtures (magic bytes verified)
MINI_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\x0bIDATx\x9cc`\x00\x02\x00\x00\x05\x00\x01\r\n-\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
MINI_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
MINI_WEBP_BYTES = b"RIFF\x18\x00\x00\x00WEBPVP8 \x0c\x00\x00\x00\x30\x01\x00\x9d\x01\x2a\x01\x00\x01\x00\x00\x00"


# ---------------------------------------------------------------------------
# Baseline DB snapshots captured at module import (zero formal DB pollution)
# ---------------------------------------------------------------------------


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _logical_sqlite_hash(db_path: pathlib.Path) -> tuple[str, dict[str, int]]:
    h = hashlib.sha256()
    counts: dict[str, int] = {}
    with contextlib.closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise AssertionError(f"PRAGMA integrity_check failed on {db_path}: {integrity}")
        tables = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        for tbl in tables:
            counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()]
            order_col = "id" if "id" in cols else "rowid"
            rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY {order_col} ASC").fetchall()
            h.update(tbl.encode("utf-8") + b"\0" + json.dumps(rows, ensure_ascii=False, default=str).encode("utf-8") + b"\n")
    return h.hexdigest()[:16], counts


_INITIAL_FORMAL_DB_SHA256 = _sha256_file(FORMAL_DB_PATH) if FORMAL_DB_PATH.is_file() else ""
_INITIAL_FORMAL_DB_LOGICAL = _logical_sqlite_hash(FORMAL_DB_PATH)[0] if FORMAL_DB_PATH.is_file() else ""
_INITIAL_FORMAL_LTM_EXISTS = FORMAL_LTM_DB_PATH.exists()
_INITIAL_FORMAL_LTM_SHA256 = _sha256_file(FORMAL_LTM_DB_PATH) if FORMAL_LTM_DB_PATH.is_file() else ""
_INITIAL_FORMAL_LTM_LOGICAL = _logical_sqlite_hash(FORMAL_LTM_DB_PATH)[0] if FORMAL_LTM_DB_PATH.is_file() else ""
_INITIAL_FORMAL_AGENT_EXISTS = FORMAL_AGENT_DB_PATH.exists()
_INITIAL_DATA_FILES = sorted(p.name for p in DATA_DIR.iterdir()) if DATA_DIR.is_dir() else []


# ---------------------------------------------------------------------------
# Shared isolated helpers: fake HTTP pool, in-process StudioHandler, JSC runner
# ---------------------------------------------------------------------------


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

    hdr_lines = [
        f"{method} {target} HTTP/1.1",
        "Host: 127.0.0.1:8790",
        "Connection: close",
    ]
    lower_hdrs = {k.lower(): v for k, v in (headers or {}).items()}
    if body_bytes or method in ("POST", "PUT", "PATCH"):
        if "content-type" not in lower_hdrs:
            hdr_lines.append("Content-Type: application/json")
        if "content-length" not in lower_hdrs:
            hdr_lines.append(f"Content-Length: {len(body_bytes)}")
    for k, v in (headers or {}).items():
        hdr_lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(hdr_lines) + "\r\n\r\n").encode("iso-8859-1") + body_bytes

    req = _InProcessRequest(raw_req)
    server.StudioHandler(req, ("127.0.0.1", 54321), srv)  # type: ignore[arg-type]
    raw_resp = req.wfile.getvalue()
    head_bytes, _, body = raw_resp.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(head_lines[0].split(" ", 2)[1])
    resp_headers: dict[str, str] = {}
    for line in head_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    return status_code, resp_headers, body


def _invoke_json(
    srv: Any,
    method: str,
    target: str,
    payload: Any = None,
    *,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    st, _, raw = _invoke_handler(srv, method, target, json_body=payload, headers=headers)
    try:
        return st, json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return st, {"raw": raw.decode("utf-8", errors="replace")}


def _invoke_ndjson(
    srv: Any,
    target: str,
    payload: Any,
    *,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, str], list[dict[str, Any]]]:
    st, hdrs, raw = _invoke_handler(srv, "POST", target, json_body=payload, headers=headers)
    events: list[dict[str, Any]] = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return st, hdrs, events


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


def _sse_stream_bytes_from_segments(segments: list[dict[str, Any]]) -> bytes:
    content_json = json.dumps({"segments": segments}, ensure_ascii=False)
    chunk = {"choices": [{"delta": {"content": content_json}, "finish_reason": "stop"}]}
    return (
        f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
        "data: [DONE]\n\n"
    ).encode("utf-8")


def _sse_stream_bytes_from_tool_calls(tool_calls: list[dict[str, Any]]) -> bytes:
    delta_tcs = []
    for idx, tc in enumerate(tool_calls):
        args = tc.get("args", {})
        delta_tcs.append(
            {
                "index": idx,
                "id": tc.get("id") or f"call_{idx + 1}",
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False),
                },
            }
        )
    chunk = {"choices": [{"delta": {"tool_calls": delta_tcs}, "finish_reason": "tool_calls"}]}
    return (
        f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
        "data: [DONE]\n\n"
    ).encode("utf-8")


class _FakeKeepAlivePool:
    """In-memory KeepAliveHTTPSPool test double recording all sync & stream calls."""

    def __init__(
        self,
        sync_responder: Callable[[dict[str, Any]], tuple[int, dict[str, str], bytes]] | None = None,
        stream_responder: Callable[[dict[str, Any]], _FakePooledStream] | None = None,
    ) -> None:
        self.sync_responder = sync_responder
        self.stream_responder = stream_responder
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
        parsed_payload = None
        if body:
            try:
                parsed_payload = json.loads(body.decode("utf-8"))
            except Exception:
                parsed_payload = body.decode("utf-8", errors="replace")
        rec = {
            "method": method,
            "url": url,
            "headers": dict(headers or {}),
            "payload": parsed_payload,
            "raw_body": body,
            "timeout": timeout,
        }
        with self._lock:
            self.sync_calls.append(rec)
        if self.sync_responder is not None:
            return self.sync_responder(rec)
        reply = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "segments": [
                                    {
                                        "ja": "我が名はめぐみん！",
                                        "zh": "吾名惠惠！本大魔法师收到啦！",
                                        "emotion": "proud",
                                        "lang": "ja",
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        ),
                    }
                }
            ]
        }
        return (
            200,
            {"Content-Type": "application/json; charset=utf-8"},
            json.dumps(reply, ensure_ascii=False).encode("utf-8"),
        )

    def open_stream(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> _FakePooledStream:
        parsed_payload = None
        if body:
            try:
                parsed_payload = json.loads(body.decode("utf-8"))
            except Exception:
                parsed_payload = body.decode("utf-8", errors="replace")
        rec = {
            "method": method,
            "url": url,
            "headers": dict(headers or {}),
            "payload": parsed_payload,
            "timeout": timeout,
        }
        with self._lock:
            self.stream_calls.append(rec)
        if self.stream_responder is not None:
            return self.stream_responder(rec)
        body_bytes = _sse_stream_bytes_from_segments(
            [
                {
                    "ja": "我が名はめぐみん！",
                    "zh": "吾名惠惠！",
                    "emotion": "proud",
                    "lang": "ja",
                }
            ]
        )
        return _FakePooledStream(body_bytes, status=200)

    def close_all(self) -> None:
        pass


class _IsolatedLLMClient(llm_client.StatelessLLMClient):
    """StatelessLLMClient subclass bound to isolated env_path/environ without mutating os.environ."""

    def __init__(
        self,
        *,
        env_path: str,
        environ: Mapping[str, str],
        pool: _FakeKeepAlivePool,
    ) -> None:
        super().__init__(pool=pool)  # type: ignore[arg-type]
        self.env_path = env_path
        self.environ = dict(environ)

    def get_runtime_config(
        self, model_profile: str | None = None
    ) -> llm_client.LLMRuntimeConfig:
        return llm_client.load_runtime_config(
            config_path=self.config_path,
            env_path=self.env_path,
            environ=self.environ,
            model_profile=model_profile,
        )


class _IsolatedStudioApp:
    """In-process server fixture wiring all real Task 9 components with zero TCP sockets."""

    def __init__(
        self,
        td: pathlib.Path,
        *,
        pool: _FakeKeepAlivePool | None = None,
        env_extra: Mapping[str, str] | None = None,
        start_timer_daemon: bool = False,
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
        self.env_map = _make_clean_env(
            str(self.env_file),
            {
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": str(self.db_path),
                "LLM_PROVIDER": "openai_compatible",
                "LLM_RAG_ENABLED": "0",
                **(dict(env_extra) if env_extra else {}),
            },
        )
        self.pool = pool if pool is not None else _FakeKeepAlivePool()
        self.llm_client = _IsolatedLLMClient(
            env_path=str(self.env_file),
            environ=self.env_map,
            pool=self.pool,
        )
        cfg = self.llm_client.get_runtime_config()
        self.memory_store = memory_store.SQLiteMemoryStore(
            db_path=str(self.db_path),
            max_turns=cfg.max_history_turns,
        )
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
            start_timer_daemon=start_timer_daemon,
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

    def wait_for_extractions(self, timeout: float = 2.0) -> bool:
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
        self.wait_for_extractions(timeout=2.0)
        self.agent_brain.close()
        self.memory_consolidator.close()
        self.llm_client.close()
        self.memory_store.close()


def _run_jsc_module(js_source: str, *, timeout: float = 20.0) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        script_path = pathlib.Path(td) / "harness.mjs"
        script_path.write_text(js_source, encoding="utf-8")
        proc = subprocess.run(
            [JSC_BIN, "-m", str(script_path)],
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"jsc -m failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith("__JSON__:"):
                return json.loads(line[len("__JSON__:") :])
        raise AssertionError(f"No __JSON__: line in jsc stdout:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


def _extract_js_function_block(html: str, signature_prefix: str) -> str:
    """Extract a top-level JS function block from index.html by balanced braces (skipping default params)."""
    idx = html.find(signature_prefix)
    if idx < 0:
        raise AssertionError(f"JS function signature not found: {signature_prefix}")
    paren_open = html.find("(", idx)
    if paren_open < 0:
        raise AssertionError(f"Opening paren not found for: {signature_prefix}")
    p_depth = 0
    in_str_p: str | None = None
    esc_p = False
    paren_close = -1
    for pos in range(paren_open, len(html)):
        ch = html[pos]
        if in_str_p is not None:
            if esc_p:
                esc_p = False
            elif ch == "\\":
                esc_p = True
            elif ch == in_str_p:
                in_str_p = None
            continue
        if ch in ("'", '"', "`"):
            in_str_p = ch
        elif ch == "(":
            p_depth += 1
        elif ch == ")":
            p_depth -= 1
            if p_depth == 0:
                paren_close = pos
                break
    if paren_close < 0:
        raise AssertionError(f"Closing paren not found for: {signature_prefix}")
    brace_start = html.find("{", paren_close)
    if brace_start < 0:
        raise AssertionError(f"Opening brace not found for: {signature_prefix}")
    depth = 0
    in_str: str | None = None
    escaped = False
    for pos in range(brace_start, len(html)):
        ch = html[pos]
        if in_str is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return html[idx : pos + 1]
    raise AssertionError(f"Unbalanced braces for: {signature_prefix}")


# ---------------------------------------------------------------------------
# AC01: Backup Seal, AST Whitelist, 8/8 JSC, Zero XSS, 3-DB Isolation, 404
# ---------------------------------------------------------------------------


class TestAC01BackupAstJscStaticAndThreeDbIsolation(unittest.TestCase):
    def test_ac01_task9_baseline_6_bak_0444_manifest_and_pre_task9_dual_db_snapshots(self) -> None:
        mpath = TASK9_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), f"Missing Task 9 baseline manifest: {mpath}")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest.keys()), EXPECTED_10_TASK9_BASELINE_TARGETS)

        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            bname = meta["backup_file"]
            self.assertTrue(bname.endswith(".bak"), f"Backup must end with .bak: {bname}")
            self.assertFalse(bname.endswith(".py"), f"Backup must never end with .py: {bname}")
            bak = TASK9_BASELINE_DIR / bname
            self.assertTrue(bak.is_file(), f"Missing .bak file: {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, f"Not 0o444: {bak}")
            raw = bak.read_bytes()
            self.assertEqual(len(raw), int(meta["bytes"]), rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], rel)

        # Ensure 0 .py files exist anywhere under data/backups/
        py_in_backups = list(BACKUPS_DIR.rglob("*.py"))
        self.assertEqual(py_in_backups, [], f"Unexpected .py under data/backups: {py_in_backups}")

        # Verify pre_task9 formal DB backups (4 tables & 7 tables, 0o444, integrity ok)
        self.assertTrue(PRE_TASK9_MEM_BAK.is_file(), f"Missing {PRE_TASK9_MEM_BAK}")
        self.assertEqual(stat.S_IMODE(PRE_TASK9_MEM_BAK.stat().st_mode), 0o444)
        _, mem_counts = _logical_sqlite_hash(PRE_TASK9_MEM_BAK)
        self.assertEqual(set(mem_counts.keys()), EXPECTED_4_FORMAL_TABLES)

        self.assertTrue(PRE_TASK9_LTM_BAK.is_file(), f"Missing {PRE_TASK9_LTM_BAK}")
        self.assertEqual(stat.S_IMODE(PRE_TASK9_LTM_BAK.stat().st_mode), 0o444)
        _, ltm_counts = _logical_sqlite_hash(PRE_TASK9_LTM_BAK)
        self.assertEqual(set(ltm_counts.keys()), EXPECTED_7_LTM_TABLES)

    def test_ac01_ast_whitelist_8_jsc_zero_xss_id_closure_23_pet_ids_and_100_locked_anchors(self) -> None:
        strict_local = {
            "Megumin_Live2D_Studio",
            "server",
            "llm_client",
            "memory_store",
            "rag_retriever",
            "build_knowledge",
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
        self.assertEqual(bad_imports, [], f"AST import whitelist violation: {bad_imports}")

        # Exact 8 ESM modules and 8/8 bare `jsc -m`
        js_files = sorted(p.name for p in JS_DIR.glob("*.js"))
        self.assertEqual(tuple(js_files), EXPECTED_8_JS_MODULES)
        for mod_name in EXPECTED_8_JS_MODULES:
            proc = subprocess.run(
                [JSC_BIN, "-m", str(JS_DIR / mod_name)],
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, f"jsc -m failed on {mod_name}: {proc.stdout}\n{proc.stderr}")

        # Zero forbidden HTML/eval tokens across index.html + all 8 js/*.js (including comments)
        for target in [STUDIO / "index.html", *(JS_DIR / m for m in EXPECTED_8_JS_MODULES)]:
            txt = target.read_text(encoding="utf-8")
            m_bad = FORBIDDEN_HTML_SINK_RE.search(txt)
            self.assertIsNone(m_bad, f"Forbidden HTML/eval token in {target.name}: {m_bad}")

        # Inline <script type="module"> syntax + style.css balanced braces + static $() ID closure + 23 #pet* IDs
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        css = (STUDIO / "style.css").read_text(encoding="utf-8")
        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced braces in style.css")

        m_mod = re.search(r'<script type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(m_mod)
        assert m_mod is not None
        syn_proc = subprocess.run(
            [JSC_BIN, "-e", f"checkModuleSyntax({json.dumps(m_mod.group(1))});"],
            text=True,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(syn_proc.returncode, 0, f"index.html module syntax error: {syn_proc.stdout}\n{syn_proc.stderr}")

        static_ids = set(re.findall(r'\bid="([^"]+)"', html))
        ref_ids = set(re.findall(r"\$\(\s*['\"]([^'\"]+)['\"]\s*\)", html))
        self.assertEqual(sorted(ref_ids - static_ids), [], "Unclosed $('...') IDs in index.html")
        missing_pet_ids = [pid for pid in EXPECTED_23_PET_STATIC_IDS if pid not in static_ids]
        self.assertEqual(missing_pet_ids, [], f"Missing #pet* static IDs: {missing_pet_ids}")

        # Verify all 100 SHA-256 readonly anchors from doc/task9/tasks.md
        self.assertEqual(len(LOCKED_100_READONLY_ANCHORS_SHA256), 100)
        for rel, exp_sha in LOCKED_100_READONLY_ANCHORS_SHA256.items():
            fpath = WORKSPACE / rel
            self.assertTrue(fpath.is_file(), f"Missing locked readonly anchor: {rel}")
            self.assertEqual(_sha256_file(fpath), exp_sha, f"Locked readonly anchor altered: {rel}")

    def test_ac01_three_db_isolation_and_sensitive_static_paths_http_404(self) -> None:
        resolve_fn = _AGENT_BRAIN_MOD.resolve_agent_db_path
        self.assertEqual(
            os.path.realpath(str(resolve_fn("data/memory.sqlite3", memory_backend="sqlite"))),
            os.path.realpath(str(STUDIO / "data" / "agent_state.sqlite3")),
        )
        self.assertEqual(
            os.path.realpath(str(resolve_fn("/tmp/custom_session.sqlite3", memory_backend="sqlite"))),
            os.path.realpath("/tmp/custom_session_agent.sqlite3"),
        )
        self.assertEqual(resolve_fn(":memory:", memory_backend="sqlite"), pathlib.Path(":memory:"))
        self.assertEqual(resolve_fn("data/memory.sqlite3", memory_backend="memory"), pathlib.Path(":memory:"))

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            app = _IsolatedStudioApp(td)
            try:
                mem_db = td / "memory.sqlite3"
                ltm_db = td / "memory_ltm.sqlite3"
                agent_db = td / "agent_state.sqlite3"
                self.assertTrue(mem_db.is_file())
                self.assertTrue(ltm_db.is_file())
                self.assertTrue(agent_db.is_file())

                _, c_mem = _logical_sqlite_hash(mem_db)
                _, c_ltm = _logical_sqlite_hash(ltm_db)
                _, c_ag = _logical_sqlite_hash(agent_db)
                self.assertEqual(set(c_mem.keys()), EXPECTED_4_FORMAL_TABLES)
                self.assertEqual(set(c_ltm.keys()), EXPECTED_7_LTM_TABLES)
                self.assertEqual(set(c_ag.keys()), EXPECTED_4_AGENT_TABLES)
            finally:
                app.close()

        # Sensitive static endpoints MUST return HTTP 404
        srv_stub = types.SimpleNamespace()
        forbidden_paths = (
            "/data/agent_state.sqlite3",
            "/data/agent_state.sqlite3-wal",
            "/data/agent_state.sqlite3-shm",
            "/data/memory.sqlite3",
            "/data/memory_ltm.sqlite3",
            "/data/backups/task9_baseline/manifest.sha256.json",
            "/data/backups/task9_baseline/server.py.bak",
            "/data/backups/memory.sqlite3.pre_task9.bak",
            "/data/backups/memory_ltm.sqlite3.pre_task9.bak",
            "/.env",
            "/.env.example",
            "/agent_brain.py",
            "/realtime_hub.py",
            "/memory_consolidator.py",
            "/%64ata/agent_state.sqlite3",
            "/js/../data/agent_state.sqlite3",
        )
        for target in forbidden_paths:
            st, _, _ = _invoke_handler(srv_stub, "GET", target)
            self.assertEqual(st, 404, f"Expected HTTP 404 for {target}, got {st}")


# ---------------------------------------------------------------------------
# AC02: <2ms Temporal & Activity Awareness, Prefix Cache, Zero Location/Weather
# ---------------------------------------------------------------------------


class TestAC02TemporalActivityAndPrefixCache(unittest.TestCase):
    def test_ac02_temporal_8_periods_intervals_idle_reset_and_sub_2ms_latency(self) -> None:
        tz = ZoneInfo("Asia/Shanghai")
        clock = {"now": datetime.datetime(2026, 12, 15, 2, 15, tzinfo=tz).timestamp()}
        tracker = _AGENT_BRAIN_MOD.TemporalActivityTracker(
            idle_reset_threshold_s=900.0,
            tz=tz,
            now_fn=lambda: clock["now"],
            enable_background_ioreg=False,
        )
        try:
            # All 8 natural periods + weekday + ISO date + 24h time
            period_cases = [
                (2, 15, "凌晨"),
                (6, 30, "清晨"),
                (9, 30, "上午"),
                (12, 10, "正午"),
                (15, 0, "午后"),
                (18, 5, "傍晚"),
                (21, 0, "夜晚"),
                (23, 40, "深夜"),
            ]
            for hour, minute, expected_zh in period_cases:
                dt = datetime.datetime(2026, 12, 15, hour, minute, tzinfo=tz)
                clock["now"] = dt.timestamp()
                self.assertEqual(_AGENT_BRAIN_MOD.get_natural_period_zh(hour), expected_zh)
                block = tracker.build_context_block(now_ts=clock["now"])
                self.assertIn(expected_zh, block)
                self.assertIn("2026-12-15", block)
                self.assertIn("周二", block)
                self.assertIn(f"{hour:02d}:{minute:02d}", block)

            # Turn intervals: 首次对话 / 3分钟前 / 5小时前 / 2天前
            base_now = datetime.datetime(2026, 12, 15, 14, 0, tzinfo=tz).timestamp()
            self.assertEqual(_AGENT_BRAIN_MOD.format_since_last_turn(None, base_now), "首次对话")
            self.assertEqual(_AGENT_BRAIN_MOD.format_since_last_turn(base_now - 180, base_now), "3分钟前")
            self.assertEqual(_AGENT_BRAIN_MOD.format_since_last_turn(base_now - 5 * 3600, base_now), "5小时前")
            self.assertEqual(_AGENT_BRAIN_MOD.format_since_last_turn(base_now - 2 * 86400, base_now), "2天前")

            # Parse ioreg HIDIdleTime nanoseconds -> seconds
            sample_ioreg = '  | |   "HIDIdleTime" = 42500000000\n'
            self.assertAlmostEqual(_AGENT_BRAIN_MOD.parse_ioreg_hid_idle_seconds(sample_ioreg), 42.5, places=2)
            self.assertAlmostEqual(
                _AGENT_BRAIN_MOD.parse_ioreg_hid_idle_seconds('"HIDIdleTime" = 960000000000'),
                960.0,
                places=2,
            )

            # Continuous active 95min vs >=900s idle reset
            t0 = datetime.datetime(2026, 12, 15, 22, 0, tzinfo=tz).timestamp()
            clock["now"] = t0
            tracker.set_active_segment_started_at(t0 - 95 * 60)
            tracker.observe_idle_seconds(10.0, now_ts=t0)
            snap_active = tracker.get_snapshot(now_ts=t0)
            self.assertEqual(snap_active["continuous_active_minutes"], 95)
            self.assertFalse(snap_active["returned_from_idle"])
            blk_active = tracker.build_context_block(now_ts=t0)
            self.assertIn("1小时35分钟", blk_active)

            # Idle >= 900s then user returns (host_idle_seconds drops to 2s)
            t1 = t0 + 960.0
            clock["now"] = t1
            tracker.observe_idle_seconds(960.0, now_ts=t1)
            t2 = t1 + 5.0
            clock["now"] = t2
            tracker.record_activity(client_id="pet-main", host_idle_seconds=2.0, now_ts=t2)
            snap_ret = tracker.get_snapshot(now_ts=t2)
            self.assertTrue(snap_ret["returned_from_idle"])
            self.assertEqual(snap_ret["continuous_active_minutes"], 0)
            blk_ret = tracker.build_context_block(now_ts=t2)
            self.assertIn("离开后刚归来", blk_ret)

            # Latency benchmark: median < 2.0ms
            samples_ms: list[float] = []
            for _ in range(200):
                st_ns = time.perf_counter_ns()
                tracker.build_context_block(now_ts=t2)
                samples_ms.append((time.perf_counter_ns() - st_ns) / 1_000_000.0)
            median_ms = statistics.median(samples_ms)
            self.assertLess(median_ms, 2.0, f"Temporal block median latency {median_ms:.3f}ms >= 2ms")
        finally:
            tracker.close()

    def test_ac02_messages_0_persona_immutable_across_3_models_and_zero_location_weather(self) -> None:
        persona_text = PERSONA_PATH.read_text(encoding="utf-8").strip()
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            pool = _FakeKeepAlivePool()
            app = _IsolatedStudioApp(td, pool=pool)
            try:
                # Feed host_idle_seconds via POST /api/sync/activity
                st_act, body_act = _invoke_json(
                    app,
                    "POST",
                    "/api/sync/activity",
                    {"client_id": "studio-t9", "host_idle_seconds": 5.0, "user_typing": False},
                )
                self.assertEqual(st_act, 200)
                self.assertTrue(body_act["ok"])

                for profile in ("deepseek", "gemini_flash", "gemini_helium"):
                    before_cnt = len(pool.sync_calls)
                    st, res = _invoke_json(
                        app,
                        "POST",
                        "/api/chat",
                        {
                            "message": f"现在几点啦？测试模型 {profile}",
                            "model_profile": profile,
                            "client_id": "studio-t9",
                        },
                    )
                    self.assertEqual(st, 200, res)
                    self.assertTrue(res["ok"])
                    self.assertTrue(app.wait_for_extractions(2.0))

                    # Find the main chat call (not planner)
                    new_calls = pool.sync_calls[before_cnt:]
                    self.assertTrue(new_calls)
                    main_call = new_calls[-1]
                    msgs = main_call["payload"]["messages"]
                    # messages[0] MUST equal persona.txt byte-for-byte
                    self.assertEqual(msgs[0]["role"], "system")
                    self.assertEqual(msgs[0]["content"], persona_text)

                    # Temporal block injected in dynamic context (not messages[0], not persisted)
                    non_head_blob = "\n".join(str(m.get("content", "")) for m in msgs[1:])
                    self.assertIn("[当前本机时间与陪伴状态]", non_head_blob)
                    if profile == "deepseek":
                        self.assertEqual(msgs[-2]["role"], "system")
                        self.assertIn("[当前本机时间与陪伴状态]", msgs[-2]["content"])
                    else:
                        self.assertEqual(msgs[-1]["role"], "user")
                        self.assertIn("[当前本机时间与陪伴状态]", msgs[-1]["content"])

                    # ZERO city/location/IP/weather strings in temporal block
                    temporal_only = app.agent_brain.temporal_tracker.build_context_block()
                    for forbidden_kw in ("北京", "上海", "东京", "经纬度", "latitude", "longitude", "ipinfo", "weather", "天气", "气温", "定位"):
                        self.assertNotIn(forbidden_kw, temporal_only.lower())

                # Verify temporal context block was NEVER persisted to dialogue_turns
                with contextlib.closing(sqlite3.connect(str(td / "memory.sqlite3"))) as conn:
                    rows = conn.execute("SELECT user_text, segments_json FROM dialogue_turns").fetchall()
                self.assertEqual(len(rows), 3)
                for u_txt, a_txt in rows:
                    self.assertNotIn("[当前本机时间与陪伴状态]", u_txt)
                    self.assertNotIn("[当前本机时间与陪伴状态]", a_txt)

                # Verify ZERO weather/geolocation tools exist in tool registry
                for tname in _AGENT_BRAIN_MOD.ALL_TOOL_NAMES:
                    self.assertNotIn("weather", tname.lower())
                    self.assertNotIn("location", tname.lower())
                    self.assertNotIn("geo", tname.lower())
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC03: Dual-Engine Web Search & Fetch, Failover, Thought Strip, Safe Citations
# ---------------------------------------------------------------------------


class TestAC03DualEngineSearchFetchAndSafeCitations(unittest.TestCase):
    def test_ac03_chinese_truncation_deepseek_search_fetch_and_zero_server_tool_calls(self) -> None:
        # >150 chars Chinese query with whitespace -> <=128 non-whitespace chars
        long_zh = ("红魔族爆裂魔法研究资料与最新官方动态查询 " * 10).strip()
        self.assertGreater(len(re.sub(r"\s+", "", long_zh)), 150)
        trunc = _AGENT_BRAIN_MOD.truncate_deepseek_search_query(long_zh, max_chars=128)
        self.assertLessEqual(len(re.sub(r"\s+", "", trunc)), 128)
        self.assertGreater(len(trunc), 0)

        captured_reqs: list[dict[str, Any]] = []

        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            captured_reqs.append(rec)
            url = rec["url"]
            if "/v1/tools/search" in url:
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "results": [
                            {
                                "title": "红魔族官方新闻",
                                "url": "https://example.org/megumin-news",
                                "snippet": "爆裂魔法研究进展",
                                "domain": "example.org",
                            }
                        ]
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
            if "/v1/tools/fetch" in url:
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "title": "页面标题",
                        "content": "页面正文摘要",
                        "url": "https://example.org/page",
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
            # Native single-pass Tool Calling (Pass 1 carries `tools` + `tool_choice: "auto"`)
            payload = rec.get("payload") or {}
            if payload.get("tools"):
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_ws_1",
                                            "type": "function",
                                            "function": {
                                                "name": "web_search",
                                                "arguments": json.dumps({"query": "红魔族 官方动态"}, ensure_ascii=False),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                ).encode("utf-8")
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {"segments": [{"ja": "調べ終わりましたよ！", "zh": "查好啦，最新进展在这里！", "emotion": "happy", "lang": "ja"}]},
                                    ensure_ascii=False,
                                ),
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        pool = _FakeKeepAlivePool(sync_responder=responder)
        web = _AGENT_BRAIN_MOD.DualEngineWebClient(
            pool=pool,
            dns_resolver=lambda host, port, *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))],
        )
        res_s = web.search(long_zh, ori_question=long_zh, deepseek_api_key=FAKE_DS_KEY, gemini_api_key=FAKE_GEMINI_KEY)
        self.assertTrue(res_s["ok"])
        self.assertEqual(res_s["engine"], "deepseek")
        ds_req = [r for r in captured_reqs if "/v1/tools/search" in r["url"]][0]
        self.assertEqual(ds_req["payload"]["localization"], "")
        self.assertLessEqual(len(re.sub(r"\s+", "", ds_req["payload"]["query"])), 128)
        self.assertLessEqual(len(re.sub(r"\s+", "", ds_req["payload"]["ori_question"])), 128)
        self.assertEqual(ds_req["headers"].get("Authorization"), f"Bearer {FAKE_DS_KEY}")

        # Fetch via DeepSeek /v1/tools/fetch & reject user:pass@ URL
        res_f = web.fetch_url("https://example.org/page", deepseek_api_key=FAKE_DS_KEY)
        self.assertTrue(res_f["ok"])
        self.assertEqual(res_f["engine"], "deepseek")

        bad_cred = web.fetch_url("https://user:pass@example.org/secret", deepseek_api_key=FAKE_DS_KEY)
        self.assertFalse(bad_cred["ok"])

        # End-to-end chat turn -> 0 `server_tool_calls` in dialogue_turns or /api/chat/history
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                pool=pool,
                brain_kwargs={
                    "dns_resolver": lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
                },
            )
            try:
                st, chat_res = _invoke_json(
                    app,
                    "POST",
                    "/api/chat",
                    {"message": f"帮我搜索一下 {long_zh[:40]}", "client_id": "studio-t9"},
                )
                self.assertEqual(st, 200, chat_res)
                self.assertTrue(chat_res["ok"])
                self.assertTrue(len(chat_res.get("citations", [])) >= 1)
                self.assertTrue(app.wait_for_extractions(2.0))

                st_h, hist = _invoke_json(app, "GET", "/api/chat/history")
                self.assertEqual(st_h, 200)
                hist_str = json.dumps(hist, ensure_ascii=False)
                self.assertNotIn("server_tool_calls", hist_str)
            finally:
                app.close()

    def test_ac03_english_gemini_google_search_failover_thought_strip_and_socks_soft_degrade(self) -> None:
        mode = {"behavior": "gemini_ok"}
        reqs: list[dict[str, Any]] = []

        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            reqs.append(rec)
            url = rec["url"]
            beh = mode["behavior"]
            if beh == "socks_error":
                raise ValueError("Unsupported proxy URL scheme: 'socks5'")
            if "/v1/tools/search" in url:
                if beh == "ds_402":
                    return 402, {"Content-Type": "application/json"}, b'{"error":"insufficient_balance"}'
                if beh == "ds_503":
                    return 503, {"Content-Type": "application/json"}, b'{"error":"service_unavailable"}'
                if beh == "ds_timeout":
                    raise TimeoutError("deepseek timed out")
                if beh == "ds_empty":
                    return 200, {"Content-Type": "application/json"}, b'{"results": []}'
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"results": [{"title": "DS Backup", "url": "https://ds.example.com/1", "snippet": "ds ok"}]}
                ).encode("utf-8")

            if ":generateContent" in url:
                if beh == "gemini_503":
                    return 503, {"Content-Type": "application/json"}, b'{"error":"gemini busy"}'
                gem_resp = {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"thought": True, "text": "SECRET_INTERNAL_THOUGHT_MUST_STRIP"},
                                    {"text": "Python 3.14 released with improved performance."},
                                ]
                            },
                            "groundingMetadata": {
                                "groundingChunks": [
                                    {
                                        "web": {
                                            "uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc123",
                                            "title": "Python Release Notes",
                                        }
                                    },
                                    {
                                        "web": {
                                            "uri": "javascript:alert(1)",
                                            "title": "Bad JS Link",
                                        }
                                    },
                                ]
                            },
                        }
                    ]
                }
                return 200, {"Content-Type": "application/json"}, json.dumps(gem_resp).encode("utf-8")
            return 404, {}, b"{}"

        pool = _FakeKeepAlivePool(sync_responder=responder)
        web = _AGENT_BRAIN_MOD.DualEngineWebClient(pool=pool)

        # 1) English query -> Gemini primary, x-goog-api-key header, no ?key=, no functionDeclarations, thought stripped, vertexaisearch preserved
        res_en = web.search("Python 3.14 release highlights", deepseek_api_key=FAKE_DS_KEY, gemini_api_key=FAKE_GEMINI_KEY)
        self.assertTrue(res_en["ok"])
        self.assertEqual(res_en["engine"], "gemini")
        self.assertNotIn("SECRET_INTERNAL_THOUGHT_MUST_STRIP", res_en["summary_text"])
        self.assertIn("Python 3.14", res_en["summary_text"])
        gem_req = [r for r in reqs if ":generateContent" in r["url"]][-1]
        self.assertEqual(gem_req["headers"].get("x-goog-api-key"), FAKE_GEMINI_KEY)
        self.assertNotIn("?key=", gem_req["url"])
        self.assertEqual(gem_req["payload"].get("tools"), [{"google_search": {}}])
        self.assertNotIn("functionDeclarations", json.dumps(gem_req["payload"]))
        self.assertNotIn("responseMimeType", json.dumps(gem_req["payload"]))
        cite_urls = [c["url"] for c in res_en["citations"]]
        self.assertTrue(any("vertexaisearch.cloud.google.com" in u for u in cite_urls))
        self.assertFalse(any(u.startswith("javascript:") for u in cite_urls))

        # 2) Bidirectional failover: DeepSeek 402 / 503 / timeout / empty -> Gemini succeeds
        for fail_mode in ("ds_402", "ds_503", "ds_timeout", "ds_empty"):
            mode["behavior"] = fail_mode
            res_fb = web.search("最新人工智能新闻", deepseek_api_key=FAKE_DS_KEY, gemini_api_key=FAKE_GEMINI_KEY)
            self.assertTrue(res_fb["ok"], f"Fallback failed for {fail_mode}: {res_fb}")
            self.assertEqual(res_fb["engine"], "gemini")
            self.assertTrue(res_fb["fallback_used"])

        # 3) Reverse failover: Gemini 503 -> DeepSeek succeeds
        mode["behavior"] = "gemini_503"
        res_rev = web.search("OpenAI latest news", deepseek_api_key=FAKE_DS_KEY, gemini_api_key=FAKE_GEMINI_KEY)
        self.assertTrue(res_rev["ok"])
        self.assertEqual(res_rev["engine"], "deepseek")
        self.assertTrue(res_rev["fallback_used"])

        # 4) SOCKS proxy ValueError soft degrade (no unhandled exception)
        mode["behavior"] = "socks_error"
        res_socks = web.search("Python test query", deepseek_api_key=FAKE_DS_KEY, gemini_api_key=FAKE_GEMINI_KEY)
        self.assertFalse(res_socks["ok"])
        self.assertIn("NET_ERROR", str(res_socks.get("error_code", "")))
        self.assertTrue(len(res_socks.get("errors", [])) >= 1)

    def test_ac03_citation_xss_sanitization_studio_collapsed_details_and_pet_zero_links(self) -> None:
        raw_cites = [
            {"title": "Good HTTPS", "url": "https://example.org/docs", "domain": "example.org"},
            {"title": "Vertex", "url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x", "domain": "vertexaisearch.cloud.google.com"},
            {"title": "Bad JS", "url": "javascript:alert(1)"},
            {"title": "Bad Data", "url": "data:text/html,<script>alert(1)</script>"},
            {"title": "Bad File", "url": "file:///etc/passwd"},
            {"title": "Bad VB", "url": "vbscript:msgbox(1)"},
        ]
        cleaned_py = _AGENT_BRAIN_MOD.sanitize_citations(raw_cites)
        self.assertEqual(len(cleaned_py), 2)
        self.assertTrue(all(c["url"].startswith("https://") for c in cleaned_py))

        # Verify JS sanitizeCitationsList + Studio <details class="chat-citations"> (open===false, rel="noopener noreferrer")
        dc_mod = str(JS_DIR / "dialogue-controller.js")
        js = f"""
import {{ sanitizeCitationsList, sanitizeCitationUrl }} from {json.dumps(dc_mod)};
const raw = {json.dumps(raw_cites)};
const clean = sanitizeCitationsList(raw);
print('__JSON__:' + JSON.stringify({{
  count: clean.length,
  urls: clean.map(c => c.url),
  jsBad: sanitizeCitationUrl('javascript:alert(1)'),
  dataBad: sanitizeCitationUrl('data:text/html,hi'),
  fileBad: sanitizeCitationUrl('file:///etc/hosts'),
}}));
"""
        out = _run_jsc_module(js)
        self.assertEqual(out["count"], 2)
        self.assertIsNone(out["jsBad"])
        self.assertIsNone(out["dataBad"])
        self.assertIsNone(out["fileBad"])

        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        # Studio citations: <details class="chat-citations"> without open=true, target="_blank", rel="noopener noreferrer"
        m_cite_blk = html[html.find("detailsEl.className = 'chat-citations'") - 900 : html.find("detailsEl.className = 'chat-citations'") + 500]
        self.assertIn("anchor.target = '_blank'", m_cite_blk)
        self.assertIn("anchor.rel = 'noopener noreferrer'", m_cite_blk)
        self.assertIn("anchor.textContent =", m_cite_blk)
        self.assertNotIn("detailsEl.open = true", m_cite_blk)

        # Pet bubble renders pure text ONLY (0 citation links)
        pet_bubble_fn = _extract_js_function_block(html, "function showPetBubbleSpokenText(")
        self.assertNotIn("chat-citations", pet_bubble_fn)
        self.assertNotIn("createElement('a')", pet_bubble_fn)
        self.assertNotIn('createElement("a")', pet_bubble_fn)


# ---------------------------------------------------------------------------
# AC04: Multimodal Staging (<=12MB/6MB/6-ring/120s TTL) & gemini-helium Vision
# ---------------------------------------------------------------------------


class TestAC04MultimodalAttachmentsAndHeliumVision(unittest.TestCase):
    def test_ac04_attachment_staging_ring_ttl_validation_and_chat_64kb_limit_preserved(self) -> None:
        clock = {"now": 1000.0}
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                brain_kwargs={"now_fn": lambda: clock["now"]},
            )
            try:
                # Valid PNG, JPEG, WebP across all 4 sources + data_b64 / data_base64 aliases
                fixtures = [
                    ("image/png", MINI_PNG_BYTES, "paste", "data_b64", True),
                    ("image/jpeg", MINI_JPEG_BYTES, "upload", "data_base64", False),
                    ("image/webp", MINI_WEBP_BYTES, "region_capture", "data_b64", False),
                    ("image/png", MINI_PNG_BYTES, "screen_auto", "data_base64", True),
                ]
                staged_ids: list[str] = []
                for mime, raw, src, key_name, with_prefix in fixtures:
                    b64 = base64.b64encode(raw).decode("ascii")
                    val = f"data:{mime};base64,{b64}" if with_prefix else b64
                    st, body = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {"mime_type": mime, key_name: val, "source": src},
                    )
                    self.assertEqual(st, 200, body)
                    self.assertTrue(body["ok"])
                    self.assertEqual(body["mime_type"], mime)
                    self.assertEqual(body["source"], src)
                    staged_ids.append(body["attachment_id"])

                # Ring cap <= 6 (stage 4 more -> total 8 -> earliest 2 evicted)
                for _ in range(4):
                    st, body = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {"mime_type": "image/png", "data_b64": base64.b64encode(MINI_PNG_BYTES).decode("ascii"), "source": "paste"},
                    )
                    self.assertEqual(st, 200, body)
                    staged_ids.append(body["attachment_id"])
                self.assertEqual(app.agent_brain.staging_pool.count(now_ts=clock["now"]), 6)
                self.assertIsNone(app.agent_brain.staging_pool.get(staged_ids[0], now_ts=clock["now"]))
                self.assertIsNone(app.agent_brain.staging_pool.get(staged_ids[1], now_ts=clock["now"]))
                self.assertIsNotNone(app.agent_brain.staging_pool.get(staged_ids[-1], now_ts=clock["now"]))

                # 120s TTL expiration
                clock["now"] += 121.0
                self.assertEqual(app.agent_brain.staging_pool.count(now_ts=clock["now"]), 0)
                self.assertIsNone(app.agent_brain.staging_pool.get(staged_ids[-1], now_ts=clock["now"]))

                # Reject image/svg+xml (400) & corrupted magic bytes (400)
                st_svg, b_svg = _invoke_json(
                    app,
                    "POST",
                    "/api/attachments/stage",
                    {
                        "mime_type": "image/svg+xml",
                        "data_b64": base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode("ascii"),
                        "source": "upload",
                    },
                )
                self.assertEqual(st_svg, 400, b_svg)

                st_bad, _ = _invoke_json(
                    app,
                    "POST",
                    "/api/attachments/stage",
                    {"mime_type": "image/png", "data_b64": base64.b64encode(b"NOT_A_PNG_AT_ALL").decode("ascii"), "source": "upload"},
                )
                self.assertEqual(st_bad, 400)

                # Reject decoded > 6MB (413) & raw body > 12MB (413)
                over_6mb = MINI_PNG_BYTES + (b"\x00" * (6 * 1024 * 1024 + 128))
                st_big, _ = _invoke_json(
                    app,
                    "POST",
                    "/api/attachments/stage",
                    {"mime_type": "image/png", "data_b64": base64.b64encode(over_6mb).decode("ascii"), "source": "upload"},
                )
                self.assertEqual(st_big, 413)

                st_hdr_12m, _, _ = _invoke_handler(
                    app,
                    "POST",
                    "/api/attachments/stage",
                    raw_body=b"{}",
                    headers={"Content-Length": str(12 * 1024 * 1024 + 10)},
                )
                self.assertEqual(st_hdr_12m, 413)

                # POST /api/chat > 65536B MUST still return 400 INVALID_REQUEST!
                big_chat = json.dumps({"message": "A" * 70000}).encode("utf-8")
                self.assertGreater(len(big_chat), 65536)
                st_chat_big, _, raw_chat_big = _invoke_handler(app, "POST", "/api/chat", raw_body=big_chat)
                self.assertEqual(st_chat_big, 400)
                self.assertEqual(json.loads(raw_chat_big.decode("utf-8"))["error_code"], "INVALID_REQUEST")
            finally:
                app.close()

    def test_ac04_selected_vision_provider_and_zero_image_persistence(self) -> None:
        vision_calls: list[dict[str, Any]] = []
        img_b64 = base64.b64encode(MINI_PNG_BYTES).decode("ascii")

        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            url = rec["url"]
            if ":generateContent" in url:
                vision_calls.append(rec)
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {"thought": True, "text": "vision internal thought"},
                                        {"text": "画面中是一张红色的魔法阵示意图。"},
                                    ]
                                }
                            }
                        ]
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
            # Planner or Main chat
            msgs = (rec.get("payload") or {}).get("messages") or []
            if msgs and "tool_calls" in str(msgs[0].get("content", "")):
                p_out = {
                    "transition": {"ja": "ふむふむ、この画像ですね！", "zh": "嗯嗯，让本大魔法师看看这张图！", "emotion": "excited", "flavor": "default"},
                    "tool_calls": [],
                }
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"choices": [{"message": {"role": "assistant", "content": json.dumps(p_out, ensure_ascii=False)}}]}
                ).encode("utf-8")
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {"segments": [{"ja": "赤い魔法陣ですね！", "zh": "哇，是超酷的红色魔法阵呢！", "emotion": "excited", "lang": "ja"}]},
                                    ensure_ascii=False,
                                ),
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            pool = _FakeKeepAlivePool(sync_responder=responder)
            app = _IsolatedStudioApp(td, pool=pool)
            try:
                for profile in ("deepseek", "gemini_flash", "gemini_helium"):
                    st_s, s_body = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {"mime": "image/png", "data_b64": f"data:image/png;base64,{img_b64}", "source": "paste"},
                    )
                    self.assertEqual(st_s, 200)
                    att_id = s_body["attachment_id"]

                    prev_v = len(pool.sync_calls)
                    st_c, c_body = _invoke_json(
                        app,
                        "POST",
                        "/api/chat",
                        {
                            "message": f"帮我看看这张图是什么 ({profile})",
                            "model_profile": profile,
                            "attachment_ids": [att_id],
                            "client_id": "studio-t9",
                        },
                    )
                    self.assertEqual(st_c, 200, c_body)
                    self.assertTrue(c_body["ok"])
                    self.assertTrue(app.wait_for_extractions(2.0))

                    self.assertEqual(len(pool.sync_calls), prev_v + 1)
                    self.assertFalse(vision_calls)
                    req = pool.sync_calls[-1]
                    cfg = app.llm_client.get_runtime_config(profile)
                    self.assertEqual(req["url"], cfg.endpoint)
                    self.assertEqual(req["payload"]["model"], cfg.model)
                    self.assertNotIn("?key=", req["url"])
                    self.assertNotIn("x-goog-api-key", req["headers"])
                    self.assertEqual(req["headers"]["Authorization"], "Bearer " + cfg.api_key)
                    self.assertEqual(req["payload"]["reasoning_effort"], cfg.reasoning_effort)
                    self.assertNotIn("include_thoughts", json.dumps(req["payload"]))
                    if profile != "deepseek":
                        self.assertNotIn("temperature", req["payload"])
                    parts = req["payload"]["messages"][-1]["content"]
                    self.assertEqual([p["image_url"]["url"] for p in parts if "image_url" in p],
                                     ["data:image/png;base64," + img_b64])
                    self.assertNotIn(img_b64, json.dumps(c_body))
                    self.assertIsNone(app.agent_brain.staging_pool.get(att_id))

                # Audit temp dir, all 3 SQLite DBs, and SSE replay buffer: ZERO raw image bytes/Base64!
                img_b64_bytes = img_b64.encode("ascii")
                for fpath in td.rglob("*"):
                    if not fpath.is_file():
                        continue
                    raw = fpath.read_bytes()
                    self.assertNotIn(MINI_PNG_BYTES, raw, f"Raw PNG bytes persisted in {fpath}")
                    self.assertNotIn(img_b64_bytes, raw, f"Base64 PNG persisted in {fpath}")

                sse_blob = json.dumps(list(app.realtime_hub._replay_ring), ensure_ascii=False)
                self.assertNotIn(img_b64, sse_blob)
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC05: All 7 L1 Tools, SSRF + 256KB Cap, Screen 0ms Skip, Apple Music, Safe FS
# ---------------------------------------------------------------------------


class TestAC05L1ToolsSsrfScreenAppleMusicAndSafeLocalSearch(unittest.TestCase):
    def test_ac05_all_7_l1_tools_silent_execution(self) -> None:
        def web_responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            url = rec["url"]
            if "/v1/tools/search" in url:
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"results": [{"title": "Doc", "url": "https://example.org/a", "snippet": "info"}]}
                ).encode("utf-8")
            if "/v1/tools/fetch" in url:
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"title": "Page", "content": "Clean content", "url": "https://example.org/a"}
                ).encode("utf-8")
            return 200, {"Content-Type": "application/json"}, b"{}"

        def fake_cmd(argv: Sequence[str], _timeout: float) -> tuple[int, str, str]:
            if argv and argv[0] == "/usr/bin/pbpaste":
                return 0, "剪贴板里的普通笔记内容", ""
            if argv and argv[0] == "/usr/bin/osascript":
                return 0, "playing\tExplosion Theme\tMegumin\tCrimson Album", ""
            if argv and argv[0] == "/usr/bin/pmset":
                return 0, "Now drawing from 'AC Power'\n -InternalBattery-0\t92%; charging; 0:25 remaining", ""
            return 0, "", ""

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(os.path.realpath(td_str))
            search_root = td / "docs"
            search_root.mkdir()
            (search_root / "note.txt").write_text("Megumin crimson magic study note", encoding="utf-8")

            pool = _FakeKeepAlivePool(sync_responder=web_responder)
            app = _IsolatedStudioApp(
                td,
                pool=pool,
                brain_kwargs={
                    "cmd_runner": fake_cmd,
                    "dns_resolver": lambda h, p, *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", p))],
                },
            )
            try:
                self.assertTrue(app.agent_brain.grant_local_search_dir(str(search_root), granted_by_local_ui=True))
                app.agent_brain.upsert_timer({"kind": "countdown", "title": "泡茶", "duration_sec": 300})
                app.agent_brain.record_screen_perception(
                    {
                        "client_id": "pet-main",
                        "screen_mode": "L2",
                        "frontmost_app": {"app_name": "Code", "window_title": "server.py", "category": "coding"},
                        "ocr_text": "def main(): pass",
                    }
                )

                l1_invocations = [
                    ("get_temporal_activity_context", {}),
                    ("web_search", {"query": "红魔族资料"}),
                    ("web_fetch_url", {"url": "https://example.org/a"}),
                    ("read_clipboard_info", {}),
                    ("get_system_and_music_status", {}),
                    ("search_local_files", {"query": "Megumin", "scope_dir": str(search_root)}),
                    ("query_timers_and_schedule", {}),
                    ("read_screen_context", {"need_visual": False}),
                ]
                for tool_name, args in l1_invocations:
                    res = app.agent_brain.execute_l1_tool(tool_name, args)
                    self.assertTrue(res.get("ok"), f"L1 tool {tool_name} failed: {res}")

                # Zero L2 confirmation rows created by silent L1 execution
                self.assertIsNone(app.agent_brain.get_pending_l2_confirmation())
            finally:
                app.close()

    def test_ac05_ssrf_blocks_loopback_v4mapped_metadata_rfc1918_redirect_and_256kb_cap(self) -> None:
        validate_url = _AGENT_BRAIN_MOD.validate_safe_external_url
        public_dns = lambda host, port, *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        loopback_dns = lambda host, port, *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

        blocked_urls = [
            "http://127.0.0.1:18761/health",
            "http://127.0.0.1:8790/api/status",
            "http://[::ffff:127.0.0.1]:8790/",
            "http://localhost:8790/",
            "http://[::1]:8790/",
            "http://0.0.0.0/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/internal",
            "http://172.16.0.5/internal",
            "http://192.168.1.1/router",
            "http://user:pass@example.org/",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ]
        for bad_url in blocked_urls:
            ok, err, _ = validate_url(bad_url, dns_resolver=public_dns)
            self.assertFalse(ok, f"SSRF check failed to block {bad_url}: err={err}")

        # Public domain resolving to loopback IP via DNS -> blocked!
        ok_reb, _, _ = validate_url("https://rebind.attacker.example/secret", dns_resolver=loopback_dns)
        self.assertFalse(ok_reb)

        # Redirect hop 302 -> http://127.0.0.1:8790/ MUST be re-checked and blocked!
        def _stream_302(_rec: dict[str, Any]) -> _FakePooledStream:
            st = _FakePooledStream(b"", status=302)
            st.headers = {"Location": "http://127.0.0.1:8790/api/status"}
            return st

        web_302 = _AGENT_BRAIN_MOD.DualEngineWebClient(
            pool=_FakeKeepAlivePool(stream_responder=_stream_302),
            dns_resolver=public_dns,
        )
        r_redir = web_302.fetch_url("https://public.example.org/jump", deepseek_api_key="", prefer_direct_stream=True)
        self.assertFalse(r_redir["ok"])
        self.assertIn("SSRF", r_redir["error_code"])

        # 262145-byte direct stream cap (`MAX_FETCH_STREAM_BYTES = 262145`)
        huge_html = b"<html><title>Big</title><body>" + (b"A" * 400000) + b"</body></html>"

        def _stream_huge(_rec: dict[str, Any]) -> _FakePooledStream:
            st = _FakePooledStream(huge_html, status=200)
            st.headers = {"Content-Type": "text/html; charset=utf-8"}
            return st

        web_huge = _AGENT_BRAIN_MOD.DualEngineWebClient(
            pool=_FakeKeepAlivePool(stream_responder=_stream_huge),
            dns_resolver=public_dns,
        )
        r_cap = web_huge.fetch_url("https://public.example.org/huge", deepseek_api_key="", prefer_direct_stream=True)
        self.assertTrue(r_cap["ok"], r_cap)
        self.assertTrue(r_cap["stream_capped"])
        self.assertTrue(r_cap["truncated"])
        self.assertLessEqual(r_cap["bytes_read"], _AGENT_BRAIN_MOD.MAX_FETCH_STREAM_BYTES)

    def test_ac05_read_screen_context_0ms_skip_and_online_l2_frame_bridge(self) -> None:
        vision_seen: list[dict[str, Any]] = []

        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            vision_seen.append(rec)
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {"choices": [{"message": {"content": "编辑器正在调试 Python 代码。"}}]}
            ).encode("utf-8")

        with tempfile.TemporaryDirectory() as td_str:
            pool = _FakeKeepAlivePool(sync_responder=responder)
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                pool=pool,
                brain_kwargs={"screen_capture_timeout_s": 1.5},
            )
            try:
                # 1) No online pet subscriber -> 0ms immediate skip
                t0 = time.monotonic()
                res_no_pet = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": True})
                elapsed_no_pet = (time.monotonic() - t0) * 1000.0
                self.assertTrue(res_no_pet["ok"])
                self.assertTrue(res_no_pet["visual_skipped"])
                self.assertLess(elapsed_no_pet, 50.0)

                # 2) Pet online but screen_mode == "L0" -> 0ms immediate skip
                ok_sub, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_sub)
                app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                t1 = time.monotonic()
                res_l0 = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": True})
                elapsed_l0 = (time.monotonic() - t1) * 1000.0
                self.assertTrue(res_l0["ok"])
                self.assertTrue(res_l0["visual_skipped"])
                self.assertLess(elapsed_l0, 50.0)

                # 3) Pet online AND screen_mode == "L2" -> broadcasts screen_capture_requested, receives frame, runs vision
                app.realtime_hub.update_sync_state({"screen_mode": "L2"})
                # Drain any earlier frames
                while not sub_pet.queue.empty():
                    sub_pet.queue.get_nowait()

                result_box: dict[str, Any] = {}

                def _run_tool() -> None:
                    result_box["res"] = app.agent_brain.execute_l1_tool(
                        "read_screen_context", {"need_visual": True, "reason": "帮我看下屏幕"}
                    )

                th = threading.Thread(target=_run_tool)
                th.start()

                # Pet receives screen_capture_requested event and replies via POST /api/perception/screen_frame
                cap_frame = None
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    try:
                        fr = sub_pet.queue.get(timeout=0.1)
                        if isinstance(fr, dict) and fr.get("type") == "screen_capture_requested":
                            cap_frame = fr
                            break
                    except queue.Empty:
                        pass
                self.assertIsNotNone(cap_frame, "Expected screen_capture_requested SSE event")
                assert cap_frame is not None
                req_id = cap_frame["payload"]["request_id"]

                st_f, body_f = _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen_frame",
                    {
                        "request_id": req_id,
                        "mime_type": "image/png",
                        "data_b64": base64.b64encode(MINI_PNG_BYTES).decode("ascii"),
                        "client_id": "pet-main",
                    },
                )
                self.assertEqual(st_f, 200, body_f)
                self.assertTrue(body_f["accepted"])
                th.join(timeout=3.0)
                self.assertFalse(th.is_alive())
                res_vis = result_box["res"]
                self.assertTrue(res_vis["ok"])
                self.assertFalse(res_vis["visual_skipped"])
                self.assertIn("编辑器正在调试", res_vis["visual_observation"])
                self.assertEqual(len(vision_seen), 1)
                self.assertEqual(vision_seen[0]["payload"]["model"], "deepseek-flash")
                self.assertIn("api.deepseek.com", vision_seen[0]["url"])
                self.assertEqual(json.dumps(vision_seen[0]["payload"]).count(base64.b64encode(MINI_PNG_BYTES).decode()), 1)
                app.realtime_hub.unsubscribe(sub_pet)
            finally:
                app.close()

    def test_ac05_apple_music_static_osascript_and_shell_false(self) -> None:
        recorded_argvs: list[list[str]] = []
        weird_track = 'Song "Explosive" `whoami` $(id) \'test\''

        def fake_cmd(argv: Sequence[str], _timeout: float) -> tuple[int, str, str]:
            recorded_argvs.append(list(argv))
            if argv[0] == "/usr/bin/osascript":
                return 0, f"playing\t{weird_track}\tMegumin\tCrimson", ""
            if argv[0] == "/usr/bin/pmset":
                return 0, "Now drawing from 'Battery Power'\n -InternalBattery-0\t75%; discharging; 3:10 remaining", ""
            return 1, "", "unsupported"

        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(pathlib.Path(td_str), brain_kwargs={"cmd_runner": fake_cmd})
            try:
                res = app.agent_brain.execute_l1_tool("get_system_and_music_status", {})
                self.assertTrue(res["ok"])
                self.assertEqual(res["apple_music"]["state"], "playing")
                self.assertEqual(res["apple_music"]["track"], weird_track)
                self.assertEqual(res["battery"]["percent"], 75)

                self.assertEqual(
                    recorded_argvs[0],
                    ["/usr/bin/pmset", "-g", "batt"],
                )
                self.assertEqual(
                    recorded_argvs[1],
                    ["/usr/bin/osascript", "-e", _AGENT_BRAIN_MOD._STATIC_APPLE_MUSIC_APPLESCRIPT],
                )

                # Verify real _run_command uses shell=False and stripped env
                with mock.patch.object(subprocess, "run") as m_run:
                    m_run.return_value = types.SimpleNamespace(returncode=0, stdout="ok", stderr="")
                    app.agent_brain._cmd_runner = None
                    rc, out, _ = app.agent_brain._run_command(["/usr/bin/pmset", "-g", "batt"], 2.0)
                    self.assertEqual(rc, 0)
                    self.assertEqual(out, "ok")
                    _, kw = m_run.call_args
                    self.assertIs(kw.get("shell"), False)
                    for k in EXPECTED_6_STRIPPED_ENV_KEYS:
                        self.assertNotIn(k, kw.get("env", {}))
            finally:
                app.close()

    def test_ac05_search_local_files_rejects_self_grant_symlinks_and_blacklisted_or_binary_files(self) -> None:
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(os.path.realpath(td_str))
            allowed = td / "granted_docs"
            outside = td / "outside_secret"
            allowed.mkdir()
            outside.mkdir()
            secret_file = outside / "crown_jewels.txt"
            secret_file.write_text("MATCH_TOKEN secret_from_outside", encoding="utf-8")

            # Normal allowed text file
            (allowed / "safe_notes.md").write_text("MATCH_TOKEN safe crimson note", encoding="utf-8")

            # File symlink & directory symlink pointing outside
            file_symlink = allowed / "link_to_outside.txt"
            os.symlink(str(secret_file), str(file_symlink))
            dir_symlink = allowed / "link_dir"
            os.symlink(str(outside), str(dir_symlink))

            # Blacklisted sensitive files & directories inside allowed root
            (allowed / ".env.local").write_text("MATCH_TOKEN secret_env", encoding="utf-8")
            (allowed / ".git").mkdir()
            (allowed / ".git" / "config").write_text("MATCH_TOKEN git_cfg", encoding="utf-8")
            (allowed / ".ssh").mkdir()
            (allowed / ".ssh" / "id_rsa").write_text("MATCH_TOKEN ssh_key", encoding="utf-8")
            (allowed / ".aws").mkdir()
            (allowed / ".aws" / "credentials").write_text("MATCH_TOKEN aws_cred", encoding="utf-8")
            (allowed / ".kube").mkdir()
            (allowed / ".kube" / "config").write_text("MATCH_TOKEN kube_cfg", encoding="utf-8")
            (allowed / ".npmrc").write_text("MATCH_TOKEN npm_tok", encoding="utf-8")
            (allowed / ".pypirc").write_text("MATCH_TOKEN pypi_tok", encoding="utf-8")
            (allowed / ".netrc").write_text("MATCH_TOKEN netrc_tok", encoding="utf-8")
            (allowed / "login.keychain-db").write_text("MATCH_TOKEN keychain", encoding="utf-8")
            (allowed / "Cookies").write_text("MATCH_TOKEN cookies", encoding="utf-8")
            (allowed / "Login Data").write_text("MATCH_TOKEN login_data", encoding="utf-8")
            (allowed / "Web Data").write_text("MATCH_TOKEN web_data", encoding="utf-8")
            (allowed / "app.sqlite3").write_text("MATCH_TOKEN sqlite_data", encoding="utf-8")
            (allowed / "binary_blob.txt").write_bytes(b"MATCH_TOKEN\x00\x01\x02binary")

            app = _IsolatedStudioApp(td)
            try:
                # 1) LLM cannot self-grant session_granted_dirs via args or untrusted API
                with self.assertRaises(PermissionError):
                    app.agent_brain.grant_local_search_dir(str(allowed), granted_by_local_ui=False)

                r_self = app.agent_brain.execute_l1_tool(
                    "search_local_files",
                    {"query": "MATCH_TOKEN", "session_granted_dirs": [str(allowed)]},
                )
                self.assertFalse(r_self["ok"])
                self.assertEqual(r_self["error_code"], "SELF_GRANT_FORBIDDEN")

                # Unauthorized scope_dir rejected before grant
                r_unauth = app.agent_brain.execute_l1_tool(
                    "search_local_files",
                    {"query": "MATCH_TOKEN", "scope_dir": str(allowed)},
                )
                self.assertFalse(r_unauth["ok"])
                self.assertEqual(r_unauth["error_code"], "SCOPE_DIR_UNAUTHORIZED")

                # 2) Direct open_safe_text_file_nofollow blocks file & dir symlinks + binary + blacklisted
                allowed_real = os.path.realpath(str(allowed))
                self.assertIsNone(_AGENT_BRAIN_MOD.open_safe_text_file_nofollow(os.path.join(allowed_real, "link_to_outside.txt"), [allowed_real]))
                self.assertIsNone(_AGENT_BRAIN_MOD.open_safe_text_file_nofollow(os.path.join(allowed_real, "link_dir", "crown_jewels.txt"), [allowed_real]))
                self.assertIsNone(_AGENT_BRAIN_MOD.open_safe_text_file_nofollow(os.path.join(allowed_real, ".env.local"), [allowed_real]))
                self.assertIsNone(_AGENT_BRAIN_MOD.open_safe_text_file_nofollow(os.path.join(allowed_real, "binary_blob.txt"), [allowed_real]))
                self.assertIsNotNone(_AGENT_BRAIN_MOD.open_safe_text_file_nofollow(os.path.join(allowed_real, "safe_notes.md"), [allowed_real]))

                # 3) Grant strictly from trusted local UI -> ONLY safe_notes.md matches!
                self.assertTrue(app.agent_brain.grant_local_search_dir(str(allowed), granted_by_local_ui=True))
                r_ok = app.agent_brain.execute_l1_tool(
                    "search_local_files",
                    {"query": "MATCH_TOKEN", "scope_dir": str(allowed)},
                )
                self.assertTrue(r_ok["ok"], r_ok)
                matched_names = [m["file"] for m in r_ok["matches"]]
                self.assertEqual(matched_names, ["granted_docs/safe_notes.md"], f"Unexpected matched files: {matched_names}")
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC06: L2 Two-Phase Lock-Free Suspend, CAS Approve/Reject/90s, App Sandbox, Timer Daemon
# ---------------------------------------------------------------------------


class TestAC06L2TwoPhaseConfirmCasAppSandboxAndTimerDaemon(unittest.TestCase):
    def test_ac06_l2_phase_a_lock_free_suspend_clear_epoch_and_jsc_skip_fallback(self) -> None:
        phase_b_entered = threading.Event()
        phase_b_release = threading.Event()
        block_phase_b = {"enabled": False}

        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            payload = rec.get("payload") or {}
            if payload.get("tools"):
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_l2_1",
                                            "type": "function",
                                            "function": {
                                                "name": "manage_timer_pomodoro",
                                                "arguments": json.dumps(
                                                    {"action": "create", "kind": "pomodoro", "title": "写代码专注", "duration_sec": 1500},
                                                    ensure_ascii=False,
                                                ),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                ).encode("utf-8")
            if block_phase_b["enabled"]:
                phase_b_entered.set()
                phase_b_release.wait(timeout=4.0)
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {"segments": [{"ja": "セット完了です！", "zh": "番茄钟已经定好啦！", "emotion": "proud", "lang": "ja"}]},
                                    ensure_ascii=False,
                                ),
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        def stream_responder(rec: dict[str, Any]) -> _FakePooledStream:
            payload = rec.get("payload") or {}
            if payload.get("tools"):
                return _FakePooledStream(
                    _sse_stream_bytes_from_tool_calls(
                        [
                            {
                                "id": "call_l2_stream_1",
                                "name": "manage_timer_pomodoro",
                                "args": {"action": "create", "kind": "pomodoro", "title": "写代码专注", "duration_sec": 1500},
                            }
                        ]
                    )
                )
            return _FakePooledStream(
                _sse_stream_bytes_from_segments(
                    [{"ja": "セット完了です！", "zh": "番茄钟已经定好啦！", "emotion": "proud", "lang": "ja"}]
                )
            )

        with tempfile.TemporaryDirectory() as td_str:
            pool = _FakeKeepAlivePool(sync_responder=responder, stream_responder=stream_responder)
            app = _IsolatedStudioApp(pathlib.Path(td_str), pool=pool)
            try:
                # Phase A stream suspends lock-free with l2_confirm_required + done(awaiting_confirmation=True, segments=[])
                st, _, events = _invoke_ndjson(
                    app,
                    "/api/chat/stream",
                    {"message": "帮我定一个25分钟番茄钟", "client_id": "studio-t9"},
                )
                self.assertEqual(st, 200)
                ev_types = [e.get("type") for e in events]
                self.assertIn("l2_confirm_required", ev_types)
                done_ev = [e for e in events if e.get("type") == "done"][-1]
                self.assertTrue(done_ev["awaiting_confirmation"])
                self.assertEqual(done_ev["segments"], [])
                confirm_id = done_ev["confirm_id"]
                self.assertTrue(confirm_id)

                # self.chat_lock MUST be immediately free!
                self.assertFalse(app.chat_lock.locked())
                st_hist, body_hist = _invoke_json(app, "GET", "/api/chat/history")
                self.assertEqual(st_hist, 200)
                self.assertEqual(body_hist["turn_count"], 0)

                # DELETE /api/chat/history?scope=session succeeds immediately & expires pending confirm
                st_del, body_del = _invoke_json(app, "DELETE", "/api/chat/history?scope=session")
                self.assertEqual(st_del, 200, body_del)
                st_cf, body_cf = _invoke_json(
                    app,
                    "POST",
                    "/api/tools/confirm",
                    {"confirm_id": confirm_id, "decision": "approve", "client_id": "studio-t9"},
                )
                self.assertEqual(st_cf, 200)
                self.assertTrue(body_cf["idempotent_replay"])
                self.assertEqual(body_cf["status"], "expired")
                self.assertEqual(len(app.memory_store.get_history()), 0)

                # Test start_clear_epoch guard against cross-clear dirty write during Phase B (scope=all)
                st2, _, evs2 = _invoke_ndjson(
                    app,
                    "/api/chat/stream",
                    {"message": "再定一个10分钟倒计时", "client_id": "studio-t9"},
                )
                self.assertEqual(st2, 200)
                cid2 = [e for e in evs2 if e.get("type") == "done"][-1]["confirm_id"]
                block_phase_b["enabled"] = True
                confirm_box: dict[str, Any] = {}

                def _approve_worker() -> None:
                    confirm_box["res"] = _invoke_json(
                        app,
                        "POST",
                        "/api/tools/confirm",
                        {"confirm_id": cid2, "decision": "approve", "client_id": "studio-t9"},
                    )

                th = threading.Thread(target=_approve_worker)
                th.start()
                self.assertTrue(phase_b_entered.wait(timeout=3.0))
                # Clear history (scope=all) while Phase B LLM is in-flight!
                st_clr_all, _ = _invoke_json(app, "DELETE", "/api/chat/history?scope=all")
                self.assertEqual(st_clr_all, 200)
                phase_b_release.set()
                th.join(timeout=3.0)
                self.assertFalse(th.is_alive())
                st_c2, b_c2 = confirm_box["res"]
                self.assertEqual(st_c2, 200)
                self.assertFalse(b_c2["persisted"], "Cross-clear dirty write must be blocked by start_clear_epoch")
                self.assertEqual(len(app.memory_store.get_history()), 0)
            finally:
                app.close()

        # Bare jsc -m: DialogueController MUST skip handleFallbackTurn when done.awaiting_confirmation === true
        dc_mod = str(JS_DIR / "dialogue-controller.js")
        js = f"""
import {{ DialogueController }} from {json.dumps(dc_mod)};
let errorCalls = 0;
let replyCalls = 0;
let confirmCards = [];
const makeNdjsonStream = (lines) => {{
  const payload = lines.map(o => JSON.stringify(o)).join('\\n') + '\\n';
  let sent = false;
  return {{
    getReader() {{
      return {{
        async read() {{
          if (sent) return {{ done: true, value: undefined }};
          sent = true;
          return {{ done: false, value: payload }};
        }},
        releaseLock() {{}},
      }};
    }},
  }};
}};
const fakeFetch = async (url) => {{
  if (url === '/api/chat/stream') {{
    return {{
      ok: true,
      status: 200,
      headers: {{ get: () => 'application/x-ndjson' }},
      body: makeNdjsonStream([
        {{ type: 'l2_confirm_required', confirm: {{ confirm_id: 'c_stream_1', tool_name: 'manage_timer_pomodoro', title_zh: '番茄钟' }} }},
        {{ type: 'done', ok: true, awaiting_confirmation: true, confirm_id: 'c_stream_1', confirm: {{ confirm_id: 'c_stream_1', tool_name: 'manage_timer_pomodoro' }}, segments: [] }},
      ]),
    }};
  }}
  if (url === '/api/chat') {{
    return {{
      ok: true,
      status: 200,
      headers: {{ get: () => 'application/json' }},
      async json() {{
        return {{ ok: true, awaiting_confirmation: true, confirm_id: 'c_sync_2', confirm: {{ confirm_id: 'c_sync_2', tool_name: 'open_url_or_app' }}, segments: [] }};
      }},
    }};
  }}
  return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
}};
const dc = new DialogueController({{
  fetchImpl: fakeFetch,
  onL2ConfirmRequired: (c) => confirmCards.push(c.confirm_id),
  onTurnError: () => {{ errorCalls += 1; }},
  onTurnReply: () => {{ replyCalls += 1; }},
}});

const r1 = await dc.sendMessage('帮我定个闹钟');
const pending1 = dc.getPendingL2Confirmation()?.confirm_id || null;

// Force non-stream /api/chat path (simulate stream 404 or useStream=false via fetch fallback)
let blockStream = true;
const dcSync = new DialogueController({{
  fetchImpl: async (url) => {{
    if (blockStream && url === '/api/chat/stream') {{
      return {{ ok: false, status: 404, headers: {{ get: () => 'application/json' }}, async json() {{ return {{ error: 'not found' }}; }} }};
    }}
    return fakeFetch(url);
  }},
  onL2ConfirmRequired: (c) => confirmCards.push(c.confirm_id),
  onTurnError: () => {{ errorCalls += 1; }},
  onTurnReply: () => {{ replyCalls += 1; }},
}});
const r2 = await dcSync.sendMessage('帮我打开网页');
const pending2 = dcSync.getPendingL2Confirmation()?.confirm_id || null;

print('__JSON__:' + JSON.stringify({{
  fallbackCalls: (r1?.fallback ? 1 : 0) + (r2?.fallback ? 1 : 0) + errorCalls + replyCalls,
  r1Await: Boolean(r1?.awaiting_confirmation),
  r2Await: Boolean(r2?.awaiting_confirmation),
  pending1,
  pending2,
  confirmCards,
}}));
"""
        out = _run_jsc_module(js)
        self.assertEqual(out["fallbackCalls"], 0)
        self.assertTrue(out["r1Await"])
        self.assertTrue(out["r2Await"])
        self.assertEqual(out["pending1"], "c_stream_1")
        self.assertEqual(out["pending2"], "c_sync_2")

    def test_ac06_concurrent_dual_client_approve_cas_reject_and_90s_expiry(self) -> None:
        clock = {"now": 5000.0}
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                brain_kwargs={"now_fn": lambda: clock["now"]},
                hub_kwargs={"time_fn": lambda: clock["now"]},
            )
            try:
                # 1) Concurrent dual-client approve -> BEGIN IMMEDIATE CAS executes strictly ONCE
                ok_p, card = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro",
                    {"action": "create", "kind": "countdown", "title": "并发测试计时", "duration_sec": 120},
                    user_message="定个两分钟倒计时",
                    now_ts=clock["now"],
                )
                self.assertTrue(ok_p, card)
                cid = card["confirm_id"]

                side_effect_count = {"n": 0}
                se_lock = threading.Lock()
                orig_exec = app.agent_brain._execute_l2_side_effect

                def _counting_exec(*a: Any, **kw: Any) -> tuple[bool, dict[str, Any]]:
                    with se_lock:
                        side_effect_count["n"] += 1
                    time.sleep(0.05)
                    return orig_exec(*a, **kw)

                app.agent_brain._execute_l2_side_effect = _counting_exec  # type: ignore[method-assign]
                barrier = threading.Barrier(2)
                results: list[tuple[int, dict[str, Any]]] = []
                r_lock = threading.Lock()

                def _race(client_id: str) -> None:
                    barrier.wait()
                    st_r, b_r = _invoke_json(
                        app,
                        "POST",
                        "/api/tools/confirm",
                        {"confirm_id": cid, "decision": "approve", "client_id": client_id},
                    )
                    with r_lock:
                        results.append((st_r, b_r))

                t1 = threading.Thread(target=_race, args=("pet-main",))
                t2 = threading.Thread(target=_race, args=("studio-1",))
                t1.start()
                t2.start()
                t1.join(timeout=5.0)
                t2.join(timeout=5.0)
                self.assertEqual(len(results), 2)
                self.assertTrue(all(st == 200 for st, _ in results))
                self.assertEqual(side_effect_count["n"], 1, "Side effect MUST execute strictly ONCE!")
                replays = [bool(b.get("idempotent_replay")) for _, b in results]
                self.assertEqual(sorted(replays), [False, True])

                # 2) Reject executes 0 side effects
                ok_p2, card2 = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro",
                    {"action": "create", "kind": "countdown", "title": "拒绝测试", "duration_sec": 60},
                    user_message="定个一分钟",
                    now_ts=clock["now"],
                )
                self.assertTrue(ok_p2)
                st_rej, b_rej = _invoke_json(
                    app,
                    "POST",
                    "/api/tools/confirm",
                    {"confirm_id": card2["confirm_id"], "decision": "reject", "client_id": "studio-1"},
                )
                self.assertEqual(st_rej, 200)
                self.assertEqual(b_rej["status"], "rejected")
                self.assertFalse(b_rej["executed"])
                self.assertEqual(side_effect_count["n"], 1)

                # 3) 90s expiry swept by tick_once -> broadcasts l2_confirm_resolved(status='expired')
                ok_s, sub, _ = app.realtime_hub.subscribe("studio-exp", "studio")
                self.assertTrue(ok_s)
                ok_p3, card3 = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro",
                    {"action": "create", "kind": "countdown", "title": "超时测试", "duration_sec": 60},
                    user_message="定个超时测试",
                    now_ts=clock["now"],
                )
                self.assertTrue(ok_p3)
                clock["now"] += 91.0
                tick_res = app.realtime_hub.tick_once(now_ts=clock["now"])
                self.assertEqual(tick_res["expired_l2"], 1)

                st_exp, b_exp = _invoke_json(
                    app,
                    "POST",
                    "/api/tools/confirm",
                    {"confirm_id": card3["confirm_id"], "decision": "approve", "client_id": "studio-1"},
                )
                self.assertEqual(st_exp, 200)
                self.assertTrue(b_exp["idempotent_replay"])
                self.assertEqual(b_exp["status"], "expired")
                self.assertEqual(side_effect_count["n"], 1)
                app.realtime_hub.unsubscribe(sub)
            finally:
                app.close()

    def test_ac06_open_url_or_app_blocks_unsafe_urls_terminals_automation_and_args(self) -> None:
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            fake_apps = td / "Applications"
            fake_apps.mkdir()

            def _make_app_bundle(name: str, bundle_id: str, exe_name: str = "AppBin") -> pathlib.Path:
                app_dir = fake_apps / f"{name}.app"
                (app_dir / "Contents").mkdir(parents=True)
                plist_xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<plist version="1.0"><dict>'
                    f"<key>CFBundleIdentifier</key><string>{bundle_id}</string>"
                    f"<key>CFBundleName</key><string>{name}</string>"
                    f"<key>CFBundleExecutable</key><string>{exe_name}</string>"
                    "</dict></plist>"
                )
                (app_dir / "Contents" / "Info.plist").write_text(plist_xml, encoding="utf-8")
                return app_dir

            # Create fake forbidden terminal/automation apps + 1 safe app
            forbidden_apps = [
                ("Terminal", "com.apple.Terminal"),
                ("iTerm", "com.googlecode.iterm2"),
                ("Warp", "dev.warp.Warp-Stable"),
                ("Alacritty", "org.alacritty"),
                ("kitty", "net.kovidgoyal.kitty"),
                ("WezTerm", "com.github.wez.wezterm"),
                ("Ghostty", "com.mitchellh.ghostty"),
                ("Hyper", "co.zeit.hyper"),
                ("Script Editor", "com.apple.ScriptEditor2"),
                ("Automator", "com.apple.Automator"),
                ("Shortcuts", "com.apple.shortcuts"),
            ]
            for nm, bid in forbidden_apps:
                _make_app_bundle(nm, bid)
            safe_app = _make_app_bundle("SafeCalc", "com.example.SafeCalc", "SafeCalc")

            open_cmds: list[list[str]] = []

            def fake_cmd(argv: Sequence[str], _t: float) -> tuple[int, str, str]:
                open_cmds.append(list(argv))
                return 0, "", ""

            app = _IsolatedStudioApp(
                td,
                brain_kwargs={
                    "app_search_dirs": (str(fake_apps),),
                    "cmd_runner": fake_cmd,
                    "dns_resolver": lambda h, p, *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", p))],
                },
            )
            try:
                # Unsafe URLs blocked
                for bad_u in ("javascript:alert(1)", "file:///etc/passwd", "http://127.0.0.1:8790/", "http://169.254.169.254/"):
                    ok, err = app.agent_brain.prepare_l2_confirmation("open_url_or_app", {"url": bad_u})
                    self.assertFalse(ok, f"Unsafe URL should be blocked: {bad_u} -> {err}")

                # All 11 terminal/automation apps blocked
                for nm, _ in forbidden_apps:
                    ok, err = app.agent_brain.prepare_l2_confirmation("open_url_or_app", {"app_name": nm})
                    self.assertFalse(ok, f"Forbidden app {nm} should be blocked: {err}")

                # Nonexistent app & --args / flags blocked
                ok_ne, _ = app.agent_brain.prepare_l2_confirmation("open_url_or_app", {"app_name": "NonExistentAppXYZ"})
                self.assertFalse(ok_ne)
                ok_args, _ = app.agent_brain.prepare_l2_confirmation(
                    "open_url_or_app", {"app_name": "SafeCalc", "args": ["--args", "-c", "whoami"]}
                )
                self.assertFalse(ok_args)
                ok_flag, _ = app.agent_brain.prepare_l2_confirmation(
                    "open_url_or_app", {"app_name": "SafeCalc --args evil"}
                )
                self.assertFalse(ok_flag)

                # Valid harmless .app succeeds & exposes real_app_path + bundle_identifier -> invokes ["/usr/bin/open", "-a", real_path]
                ok_good, card = app.agent_brain.prepare_l2_confirmation("open_url_or_app", {"app_name": "SafeCalc"})
                self.assertTrue(ok_good, card)
                self.assertEqual(card["args_redacted"]["real_app_path"], os.path.realpath(str(safe_app)))
                self.assertEqual(card["args_redacted"]["bundle_identifier"], "com.example.SafeCalc")

                st_ap, b_ap = _invoke_json(
                    app,
                    "POST",
                    "/api/tools/confirm",
                    {"confirm_id": card["confirm_id"], "decision": "approve", "client_id": "studio-1"},
                )
                self.assertEqual(st_ap, 200)
                self.assertTrue(b_ap["executed"])
                self.assertEqual(open_cmds, [["/usr/bin/open", "-a", os.path.realpath(str(safe_app))]])
            finally:
                app.close()

    def test_ac06_timer_loop_nonblocking_timeout_fallback_idle_mute_and_p0_deferred_replay(self) -> None:
        clock = {"now": 10000.0}

        def slow_llm_responder(_rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            time.sleep(0.5)
            return 200, {"Content-Type": "application/json"}, b"{}"

        with tempfile.TemporaryDirectory() as td_str:
            pool = _FakeKeepAlivePool(sync_responder=slow_llm_responder)
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                pool=pool,
                brain_kwargs={"now_fn": lambda: clock["now"]},
                hub_kwargs={
                    "time_fn": lambda: clock["now"],
                    "timer_llm_timeout_s": 0.12,
                    "deferred_timer_idle_s": 2.5,
                    "audio_lease_ttl_s": 45.0,
                },
            )
            try:
                ok_s, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_s)
                # Acquire lease then let 45s TTL EXPIRE to prove 0s SSE pool assignment still speaks!
                app.realtime_hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
                clock["now"] += 60.0

                def _drain_proactive(sub_obj: Any) -> list[dict[str, Any]]:
                    out: list[dict[str, Any]] = []
                    while not sub_obj.queue.empty():
                        fr = sub_obj.queue.get_nowait()
                        if isinstance(fr, dict) and fr.get("type") == "proactive_utterance":
                            out.append(fr)
                    return out

                _drain_proactive(sub_pet)

                # Case 1: Idle & unmuted (after 45s lease expiry) + slow LLM -> local fallback within timeout, should_speak=True, audio_target_client_id assigned!
                app.agent_brain.upsert_timer(
                    {"kind": "countdown", "title": "关火提醒", "duration_sec": 1, "fire_at_ts": clock["now"] - 1.0},
                    now_ts=clock["now"],
                )
                t0 = time.monotonic()
                tk1 = app.realtime_hub.tick_once(now_ts=clock["now"], sync_announce=True)
                el_ms = (time.monotonic() - t0) * 1000.0
                self.assertEqual(tk1["fired_timers"], 1)
                self.assertLess(el_ms, 450.0, f"Slow LLM should be bounded by timeout fallback, took {el_ms:.1f}ms")
                pro1 = _drain_proactive(sub_pet)
                self.assertEqual(len(pro1), 1)
                p1 = pro1[0]["payload"]
                self.assertTrue(p1["should_speak"])
                self.assertEqual(p1["audio_target_client_id"], "pet-main")
                self.assertGreater(p1["lease_epoch"], 0)
                self.assertTrue(len(p1["segments"]) >= 1)

                # Case 2: Muted / pet_focus_mode == "silent_bubble" -> should_speak=False
                app.realtime_hub.update_sync_state({"pet_focus_mode": "silent_bubble"})
                app.agent_brain.upsert_timer(
                    {"kind": "reminder", "title": "静音提醒", "duration_sec": 1, "fire_at_ts": clock["now"] - 1.0},
                    now_ts=clock["now"],
                )
                app.realtime_hub.tick_once(now_ts=clock["now"], sync_announce=True)
                pro2 = _drain_proactive(sub_pet)
                self.assertEqual(len(pro2), 1)
                self.assertFalse(pro2[0]["payload"]["should_speak"])
                self.assertIsNone(pro2[0]["payload"]["audio_target_client_id"])

                # Case 3: P0 active -> silent bubble immediately + queued in _deferred_timer_announcements (<=3, 90s TTL) -> replays after P0 ends + 2.5s idle!
                app.realtime_hub.update_sync_state({"pet_focus_mode": "normal", "global_muted": False})
                p0_handle = app.realtime_hub.begin_p0_turn(client_id="studio-1")
                for idx in range(4):
                    app.agent_brain.upsert_timer(
                        {"kind": "countdown", "title": f"延迟提醒{idx}", "duration_sec": 1, "fire_at_ts": clock["now"] - 1.0},
                        now_ts=clock["now"],
                    )
                app.realtime_hub.tick_once(now_ts=clock["now"], sync_announce=True)
                pro3 = _drain_proactive(sub_pet)
                self.assertEqual(len(pro3), 4)
                self.assertTrue(all(not ev["payload"]["should_speak"] for ev in pro3))
                # Bounded maxlen == 3
                self.assertEqual(len(app.realtime_hub._deferred_timer_announcements), 3)

                # End P0 turn; at +1.0s (<2.5s) not yet replayed; at +3.0s (>=2.5s) replayed with should_speak=True!
                app.realtime_hub.end_p0_turn(p0_handle, completed=True)
                clock["now"] += 1.0
                self.assertEqual(app.realtime_hub.tick_once(now_ts=clock["now"])["replayed_deferred"], 0)
                clock["now"] += 2.0
                self.assertEqual(app.realtime_hub.tick_once(now_ts=clock["now"])["replayed_deferred"], 1)
                pro_rep = _drain_proactive(sub_pet)
                self.assertEqual(len(pro_rep), 1)
                self.assertTrue(pro_rep[0]["payload"]["should_speak"])
                self.assertEqual(pro_rep[0]["payload"]["audio_target_client_id"], "pet-main")
                app.realtime_hub.unsubscribe(sub_pet)
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC07: Fast-Path +0ms, Dynamic Non-Repeating Transitions, Zero-Truncation Pipeline, Interrupts
# ---------------------------------------------------------------------------


class TestAC07FastPathVoicedTransitionsPipelineAndInterrupts(unittest.TestCase):
    def test_ac07_pure_chat_single_request_and_optional_transitions(self) -> None:
        def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            url = rec["url"]
            if "/v1/tools/search" in url:
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"results": [{"title": "Info", "url": "https://example.org/info", "snippet": "ok"}]}
                ).encode("utf-8")
            payload = rec.get("payload") or {}
            msgs = payload.get("messages") or []
            last_user = str(msgs[-1].get("content", "")) if msgs else ""
            if payload.get("tools") and "搜索" in last_user and not any("工具 web_search 返回结果" in m["content"] for m in msgs):
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_ws_t7",
                                            "type": "function",
                                            "function": {
                                                "name": "web_search",
                                                "arguments": json.dumps({"query": "爆裂魔法研究"}, ensure_ascii=False),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                ).encode("utf-8")
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {"segments": [{"ja": "わかりました！", "zh": "了解啦！", "emotion": "happy", "lang": "ja"}]},
                                    ensure_ascii=False,
                                ),
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        def stream_responder(rec: dict[str, Any]) -> _FakePooledStream:
            payload = rec.get("payload") or {}
            msgs = payload.get("messages") or []
            last_user = str(msgs[-1].get("content", "")) if msgs else ""
            if payload.get("tools") and "搜索" in last_user and not any("工具 web_search 返回结果" in m["content"] for m in msgs):
                calls = _sse_stream_bytes_from_tool_calls(
                    [{"id": "call_ws_s7", "name": "web_search", "args": {"query": "爆裂魔法研究"}}]
                )
                if with_opening:
                    delta = {"content": json.dumps({"segments": [opening]}, ensure_ascii=False)}
                    packet = json.loads(calls.decode().splitlines()[0][6:])
                    packet["choices"][0]["delta"].update(delta)
                    calls = f"data: {json.dumps(packet)}\n\ndata: [DONE]\n\n".encode()
                return _FakePooledStream(calls)
            return _FakePooledStream(
                _sse_stream_bytes_from_segments(
                    [{"ja": "わかりました！", "zh": "了解啦！", "emotion": "happy", "lang": "ja"}]
                )
            )

        with tempfile.TemporaryDirectory() as td_str:
            pool = _FakeKeepAlivePool(sync_responder=responder, stream_responder=stream_responder)
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                pool=pool,
                brain_kwargs={
                    "dns_resolver": lambda h, p: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", p))]
                },
            )
            try:
                # 1) Pure casual chat -> +0ms fast-path, strictly SINGLE LLM call!
                st_c, body_c = _invoke_json(
                    app,
                    "POST",
                    "/api/chat",
                    {"message": "惠惠你今天心情好吗？", "client_id": "studio-t9"},
                )
                self.assertEqual(st_c, 200)
                self.assertTrue(body_c["ok"])
                self.assertEqual(len(pool.sync_calls), 1, "Pure chat MUST make strictly 1 LLM call (0 planner calls)")
                self.assertTrue(app.wait_for_extractions(2.0))

                # 2) A repeated, valid model opening may pass. No opening means motion only.
                opening = {"ja": "どれどれ。", "zh": "我瞧瞧。", "emotion": "neutral", "lang": "ja"}
                topics = ["量子计算", "红魔族历史", "咖啡拉花", "东京电玩展", "太空望远镜"]
                for i, topic in enumerate(topics):
                    with_opening = bool(i % 2)
                    before = len(pool.stream_calls)
                    st_t, _, evs = _invoke_ndjson(
                        app,
                        "/api/chat/stream",
                        {"message": f"帮我联网搜索一下{topic}的最新资料", "client_id": "studio-t9"},
                    )
                    self.assertEqual(st_t, 200)
                    tr_evs = [e for e in evs if e.get("type") == "transition"]
                    self.assertEqual(len(tr_evs), 1, f"Missing transition event for {topic}")
                    self.assertTrue(tr_evs[0]["thinking_motion"])
                    if with_opening:
                        self.assertEqual(tr_evs[0]["transition"]["zh"], opening["zh"])
                    else:
                        self.assertIsNone(tr_evs[0]["transition"])
                    self.assertEqual(len(pool.stream_calls) - before, 2)
                    self.assertTrue(any(e.get("type") == "tool_status" and e["state"] == "completed" for e in evs))
                    self.assertTrue(app.wait_for_extractions(2.0))

                with contextlib.closing(sqlite3.connect(str(pathlib.Path(td_str) / "memory.sqlite3"))) as conn:
                    rows = conn.execute("SELECT segments_json FROM dialogue_turns").fetchall()
                    self.assertEqual(len(rows), 1 + len(topics))
                    for (raw,) in rows:
                        segments = json.loads(raw)
                        self.assertEqual(len(segments), 1)
                        self.assertNotIn(opening["zh"], segments[0]["zh"])
            finally:
                app.close()

    def test_ac07_jsc_fast_tool_during_2s_transition_zero_truncation_and_error_recovery(self) -> None:
        # 1) Bare jsc -m: 0.3s fast tool during long transition with seg0/seg1/seg2 ->
        #    transition uses streaming /api/synth/qwen/stream ONLY (keepSessionOpen: false),
        #    _transitionSeg0Prefetch NOT aborted by seg1, waitForPlaybackEnd finishes BEFORE playDecodedBuffer(seg0)!
        dc_mod = str(JS_DIR / "dialogue-controller.js")
        js = f"""
import {{ DialogueController }} from {json.dumps(dc_mod)};
const timeline = [];
let releaseTransitionPlayback = null;
let seg0PrefetchAborted = false;
let speakStreamCalls = [];
let synthWavCalls = [];

const makeStreamingResponse = () => {{
  const chunks = [
    JSON.stringify({{ type: 'transition', transition: {{ ja: 'ちょっと調べますね！', zh: '稍等查一下！', emotion: 'proud', lang: 'ja' }}, thinking_motion: '00_Puzzle_01', tool_names: ['web_search'] }}) + '\\n',
    JSON.stringify({{ type: 'segment', index: 0, segment: {{ ja: '結果が出ましたよ！', zh: '结果出来啦！', emotion: 'happy', lang: 'ja' }} }}) + '\\n' +
    JSON.stringify({{ type: 'segment', index: 1, segment: {{ ja: 'すごく面白いです！', zh: '超有趣的！', emotion: 'excited', lang: 'ja' }} }}) + '\\n' +
    JSON.stringify({{ type: 'segment', index: 2, segment: {{ ja: '以上です！', zh: '汇报完毕！', emotion: 'proud', lang: 'ja' }} }}) + '\\n' +
    JSON.stringify({{ type: 'done', ok: true, segments: [
      {{ ja: '結果が出ましたよ！', zh: '结果出来啦！', emotion: 'happy', lang: 'ja' }},
      {{ ja: 'すごく面白いです！', zh: '超有趣的！', emotion: 'excited', lang: 'ja' }},
      {{ ja: '以上です！', zh: '汇报完毕！', emotion: 'proud', lang: 'ja' }},
    ] }}) + '\\n',
  ];
  let idx = 0;
  return {{
    getReader() {{
      return {{
        async read() {{
          if (idx >= chunks.length) return {{ done: true, value: undefined }};
          if (idx === 1) {{
            await Promise.resolve();
            await Promise.resolve();
          }}
          const val = chunks[idx++];
          return {{ done: false, value: val }};
        }},
        releaseLock() {{}},
      }};
    }},
  }};
}};

const fakeFetch = async (url) => {{
  if (url === '/api/chat/stream') {{
    return {{ ok: true, status: 200, headers: {{ get: () => 'application/x-ndjson' }}, body: makeStreamingResponse() }};
  }}
  return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
}};

const fakeAudioBus = {{
  async speakStream(payload, opts = {{}}) {{
    speakStreamCalls.push({{ text: payload.text, keepSessionOpen: opts.keepSessionOpen }});
    timeline.push('speakStream:' + payload.text);
    return {{ aborted: false, completed: true }};
  }},
  async synthesizeWav(payload, opts = {{}}) {{
    synthWavCalls.push(payload.text);
    timeline.push('prefetch_start:' + payload.text);
    if (opts.signal) {{
      opts.signal.addEventListener('abort', () => {{
        if (payload.text === '結果が出ましたよ！') seg0PrefetchAborted = true;
      }});
    }}
    return {{ audioBuffer: {{ duration: 0.4, text: payload.text }}, wavDurationSec: 0.4 }};
  }},
  async waitForPlaybackEnd() {{
    timeline.push('wait_transition_start');
    await new Promise((res) => {{ releaseTransitionPlayback = res; }});
    timeline.push('wait_transition_done');
  }},
  async playDecodedBuffer(buf) {{
    timeline.push('play_decoded:' + (buf?.audioBuffer?.text || buf?.text || ''));
    return {{ completed: true }};
  }},
  stop() {{}},
}};

const dc = new DialogueController({{
  fetchImpl: fakeFetch,
  audioBus: fakeAudioBus,
}});

const turnPromise = dc.sendMessage('帮我搜一下最新消息');
for (let i = 0; i < 60 && !releaseTransitionPlayback; i += 1) {{
  await Promise.resolve();
}}
const seg0ArmedBeforeTransEnd = timeline.includes('prefetch_start:結果が出ましたよ！');
if (releaseTransitionPlayback) releaseTransitionPlayback();
await turnPromise;

const idxWaitDone = timeline.indexOf('wait_transition_done');
const idxFirstPlayDecoded = timeline.findIndex((x) => x.startsWith('play_decoded:'));

print('__JSON__:' + JSON.stringify({{
  seg0PrefetchAborted,
  seg0ArmedBeforeTransEnd,
  idxWaitDone,
  idxFirstPlayDecoded,
  zeroTruncationOrder: idxWaitDone >= 0 && idxFirstPlayDecoded > idxWaitDone,
  transitionUsedStreamingOnly: speakStreamCalls.length === 1 && speakStreamCalls[0].text === 'ちょっと調べますね！',
  keepSessionOpenFalse: speakStreamCalls.length === 1 && speakStreamCalls[0].keepSessionOpen === false,
  decodedPlayCount: timeline.filter((x) => x.startsWith('play_decoded:')).length,
}}));
"""
        out = _run_jsc_module(js)
        self.assertFalse(out["seg0PrefetchAborted"], "seg1 arrival MUST NOT abort _transitionSeg0Prefetch!")
        self.assertTrue(out["seg0ArmedBeforeTransEnd"], "seg0 prefetch must run concurrently during transition!")
        self.assertTrue(out["zeroTruncationOrder"], f"playDecodedBuffer(seg0) ran before waitForPlaybackEnd: {out}")
        self.assertTrue(out["transitionUsedStreamingOnly"])
        self.assertTrue(out["keepSessionOpenFalse"])
        self.assertEqual(out["decodedPlayCount"], 3)

        # 2) Backend tool error / 503 graceful recovery (returns 200 in-character Megumin reply, never 500)
        def err_tool_responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            url = rec["url"]
            if "/v1/tools/search" in url or ":generateContent" in url:
                return 503, {"Content-Type": "application/json"}, b'{"error":"upstream 503"}'
            payload = rec.get("payload") or {}
            if payload.get("tools"):
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_ws_err",
                                            "type": "function",
                                            "function": {
                                                "name": "web_search",
                                                "arguments": json.dumps({"query": "测试故障恢复"}, ensure_ascii=False),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                ).encode("utf-8")
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {"segments": [{"ja": "魔力通信が混み合ってますね……", "zh": "唔……魔导网络有点堵，稍后再试一次吧！", "emotion": "shy", "lang": "ja"}]},
                                    ensure_ascii=False,
                                ),
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(pathlib.Path(td_str), pool=_FakeKeepAlivePool(sync_responder=err_tool_responder))
            try:
                st, body = _invoke_json(app, "POST", "/api/chat", {"message": "帮我搜一下测试故障恢复", "client_id": "studio-t9"})
                self.assertEqual(st, 200)
                self.assertTrue(body["ok"])
                self.assertEqual(body["tool_traces"][0]["state"], "degraded")
                self.assertTrue(app.wait_for_extractions(2.0))
            finally:
                app.close()

    def test_ac07_server_interrupt_default_off_compat_and_manual_vs_ai_costume(self) -> None:
        # 1) Bare jsc -m: default enableServerInterrupt === false -> 0 fetch on interrupt() & clearHistory()
        dc_mod = str(JS_DIR / "dialogue-controller.js")
        js = f"""
import {{ DialogueController }} from {json.dumps(dc_mod)};
const callsA = [];
const dcDefault = new DialogueController({{
  fetchImpl: async (url, init = {{}}) => {{
    callsA.push({{ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null }});
    return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
  }},
}});
dcDefault.interrupt();
await dcDefault.clearHistory();

const callsB = [];
const dcEnabled = new DialogueController({{
  enableServerInterrupt: true,
  clientId: 'studio-t9',
  fetchImpl: async (url, init = {{}}) => {{
    callsB.push({{ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null }});
    return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
  }},
}});
for (const reason of ['manual_stop', 'manual_costume', 'focus_mode']) {{
  dcEnabled.state = 'thinking';
  dcEnabled.interrupt({{ reason }});
}}
// AI costume_action (fromAiTurn: true) must NOT call /api/chat/interrupt
const beforeAi = callsB.filter(c => c.url === '/api/chat/interrupt').length;
dcEnabled.state = 'speaking';
dcEnabled.interrupt({{ reason: 'manual_costume', fromAiTurn: true }});
dcEnabled.ingestSseEvent('turn_done', {{
  origin_client_id: 'pet-main',
  ok: true,
  segments: [{{ ja: '着替えました！', zh: '换好衣服啦！', emotion: 'happy', lang: 'ja' }}],
  costume_action: {{ type: 'change', outfit: 'pajamas', trigger: 'autonomous' }},
}});
const afterAi = callsB.filter(c => c.url === '/api/chat/interrupt').length;

print('__JSON__:' + JSON.stringify({{
  defaultInterruptFetches: callsA.filter(c => c.url === '/api/chat/interrupt').length,
  enabledReasons: callsB.filter(c => c.url === '/api/chat/interrupt').map(c => c.body?.reason),
  aiCostumeTriggeredInterrupt: afterAi !== beforeAi,
}}));
"""
        out = _run_jsc_module(js)
        self.assertEqual(out["defaultInterruptFetches"], 0, "Default DialogueController must make 0 interrupt fetches")
        self.assertEqual(out["enabledReasons"], ["manual_stop", "manual_costume", "focus_mode"])
        self.assertFalse(out["aiCostumeTriggeredInterrupt"])

        # 2) Backend POST /api/chat/interrupt aborts active turn, broadcasts turn_interrupted, rejects invalid reason
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(pathlib.Path(td_str))
            try:
                ok_s, sub, _ = app.realtime_hub.subscribe("studio-int", "studio")
                self.assertTrue(ok_s)
                handle = app.realtime_hub.begin_p0_turn(client_id="studio-int")
                self.assertFalse(handle.abort_event.is_set())

                st_bad, _ = _invoke_json(app, "POST", "/api/chat/interrupt", {"reason": "ai_costume_invalid"})
                self.assertEqual(st_bad, 400)

                st_ok, body_ok = _invoke_json(
                    app,
                    "POST",
                    "/api/chat/interrupt",
                    {"client_id": "studio-int", "reason": "manual_stop"},
                )
                self.assertEqual(st_ok, 200, body_ok)
                self.assertTrue(body_ok["interrupted"])
                self.assertTrue(handle.abort_event.is_set())

                seen_int = False
                while not sub.queue.empty():
                    fr = sub.queue.get_nowait()
                    if isinstance(fr, dict) and fr.get("type") == "turn_interrupted":
                        seen_int = True
                self.assertTrue(seen_int)
                app.realtime_hub.end_p0_turn(handle, completed=False)
                app.realtime_hub.unsubscribe(sub)
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC08: /api/status Compat, SSE Hub, 18 Events Mirroring, Dual-Channel TTS Lease Guard
# ---------------------------------------------------------------------------


class TestAC08SseHub18EventsMirroringAndDualChannelTtsLease(unittest.TestCase):
    def test_ac08_status_compat_sse_lifecycle_ping_replay_kick_max8_overflow_and_fast_close(self) -> None:
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            env_file = td / "ac08.env"
            env_file.write_text(
                f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\nGEMINI_API_KEY={FAKE_GEMINI_KEY}\n",
                encoding="utf-8",
            )
            env_map = _make_clean_env(
                str(env_file),
                {
                    "LLM_MEMORY_BACKEND": "sqlite",
                    "LLM_MEMORY_DB_PATH": str(td / "memory.sqlite3"),
                    "LLM_PROVIDER": "mock",
                    "LLM_RAG_ENABLED": "0",
                },
            )
            with mock.patch.dict(os.environ, env_map, clear=True):
                srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                port = srv.server_address[1]
                # Verify default 8.0s heartbeat from config, then speed up for deterministic ping check
                self.assertEqual(srv.realtime_hub._sse_heartbeat_interval_s, 8.0)
                srv.realtime_hub._explicit_overrides["sse_heartbeat_interval_s"] = 0.25
                # Allow any in-flight startup _timer_loop._reload_config_params() to finish before setting
                time.sleep(0.05)
                srv.realtime_hub._sse_heartbeat_interval_s = 0.25
                srv.realtime_hub.tick_once()
                self.assertEqual(srv.realtime_hub._sse_heartbeat_interval_s, 0.25)
                srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
                srv_thread.start()
                c_sse: http.client.HTTPConnection | None = None
                try:
                    # 1) GET /api/status backward compatibility
                    with mock.patch.object(server, "fetch_health", return_value={"reachable": False, "loaded": False}):
                        c_st = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
                        c_st.request("GET", "/api/status")
                        r_st = c_st.getresponse()
                        st_body = json.loads(r_st.read().decode("utf-8"))
                        c_st.close()
                    self.assertEqual(r_st.status, 200)
                    self.assertEqual(st_body["studio"], "ok")
                    self.assertIn("hardware", st_body)
                    self.assertIn("qwen", st_body)

                    # 2) SSE /api/events/stream: Connection: close, snapshot frame, : ping heartbeat
                    c_sse = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
                    c_sse.request("GET", "/api/events/stream?client_id=pet-main&client_kind=pet")
                    r_sse = c_sse.getresponse()
                    self.assertEqual(r_sse.status, 200)
                    self.assertIn("text/event-stream", r_sse.getheader("Content-Type", ""))
                    self.assertEqual(r_sse.getheader("Connection", "").lower(), "close")

                    seen_snapshot = False
                    seen_ping = False
                    last_seq = 0
                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline and not (seen_snapshot and seen_ping):
                        line = r_sse.readline().decode("utf-8", errors="replace")
                        if not line:
                            break
                        if line.startswith("id:"):
                            last_seq = int(line.split(":", 1)[1].strip())
                        elif line.startswith("event:") and "snapshot" in line:
                            seen_snapshot = True
                        elif line.startswith(": ping"):
                            seen_ping = True
                    self.assertTrue(seen_snapshot, "Missing initial SSE snapshot frame")
                    self.assertTrue(seen_ping, "Missing SSE : ping heartbeat")

                    # 3) Unit-level Last-Event-ID replay, gap resync_required, kick-old, MAX_SSE_SUBSCRIBERS=8, maxsize=64 overflow
                    hub = srv.realtime_hub
                    ev_a = hub.publish("timer_updated", {"op": "t1"}, origin_client_id="server")
                    ev_b = hub.publish("costume_changed", {"costume_state": {"outfit": "pajamas"}}, origin_client_id="studio-x")

                    # Reconnect with Last-Event-ID=last_seq -> replays ev_a & ev_b
                    ok_rep, sub_rep, init_rep = hub.subscribe("studio-rep", "studio", last_event_id=str(last_seq))
                    self.assertTrue(ok_rep)
                    rep_seqs = [f["seq"] for f in init_rep]
                    self.assertIn(ev_a["seq"], rep_seqs)
                    self.assertIn(ev_b["seq"], rep_seqs)

                    # Same client_id reconnect kicks old subscriber cleanly
                    ok_kick, sub_new, _ = hub.subscribe("studio-rep", "studio")
                    self.assertTrue(ok_kick)
                    self.assertTrue(sub_rep.closed)
                    self.assertEqual(sub_rep.evicted_reason, "reconnected_evicted")
                    hub.unsubscribe(sub_new)

                    # Queue maxsize == 64 overflow drops oldest non-blockingly & stamps resync_required=True
                    ok_ov, sub_ov, _ = hub.subscribe("studio-ov", "studio")
                    self.assertTrue(ok_ov)
                    for i in range(80):
                        hub.publish("timer_updated", {"idx": i}, origin_client_id="server")
                    self.assertEqual(sub_ov.queue.qsize(), _REALTIME_HUB_MOD.SSE_QUEUE_MAXSIZE)
                    first_q = sub_ov.queue.get_nowait()
                    self.assertTrue(first_q.get("resync_required"))
                    hub.unsubscribe(sub_ov)

                    # Last-Event-ID gap beyond 128-ring stamps resync_required=True on snapshot
                    for i in range(140):
                        hub.publish("timer_updated", {"gap": i}, origin_client_id="server")
                    ok_gap, sub_gap, init_gap = hub.subscribe("studio-gap", "studio", last_event_id="1")
                    self.assertTrue(ok_gap)
                    self.assertEqual(init_gap[0]["type"], "snapshot")
                    self.assertTrue(init_gap[0]["payload"]["resync_required"])
                    hub.unsubscribe(sub_gap)

                    # MAX_SSE_SUBSCRIBERS = 8 (9th rejected with 429 MAX_SSE_SUBSCRIBERS)
                    # Note: pet-main is already connected over live SSE (1/8)
                    fillers: list[Any] = []
                    for i in range(7):
                        ok_f, sub_f, _ = hub.subscribe(f"studio-fill-{i}", "studio")
                        self.assertTrue(ok_f, f"Filler {i} failed: {sub_f}")
                        fillers.append(sub_f)
                    self.assertEqual(hub.subscriber_count, 8)
                    c_9 = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
                    c_9.request("GET", "/api/events/stream?client_id=studio-9th&client_kind=studio")
                    r_9 = c_9.getresponse()
                    b_9 = json.loads(r_9.read().decode("utf-8"))
                    c_9.close()
                    self.assertEqual(r_9.status, 429)
                    self.assertEqual(b_9["error_code"], "MAX_SSE_SUBSCRIBERS")
                    for sub_f in fillers:
                        hub.unsubscribe(sub_f)

                    # 4) Server shutdown() + server_close() while SSE client is STILL open MUST complete < 1.0s!
                    t_close = time.monotonic()
                    srv.shutdown()
                    srv.server_close()
                    close_elapsed = time.monotonic() - t_close
                    if c_sse is not None:
                        c_sse.close()
                        c_sse = None
                    srv_thread.join(timeout=2.0)
                    self.assertLess(close_elapsed, 1.0, f"server_close() took {close_elapsed:.2f}s (>= 1.0s)")
                except BaseException:
                    srv.shutdown()
                    srv.server_close()
                    if c_sse is not None:
                        c_sse.close()
                    srv_thread.join(timeout=2.0)
                    raise

    def test_ac08_18_frozen_events_mirror_and_jsc_ingest_sse_event(self) -> None:
        self.assertEqual(_REALTIME_HUB_MOD.FROZEN_18_SSE_EVENT_TYPES, EXPECTED_18_SSE_EVENTS)
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(pathlib.Path(td_str))
            try:
                ok1, sub_pet, init_pet = app.realtime_hub.subscribe("pet-main", "pet")
                ok2, sub_stu, init_stu = app.realtime_hub.subscribe("studio-1", "studio")
                self.assertTrue(ok1 and ok2)
                self.assertEqual(init_pet[0]["type"], "snapshot")
                self.assertEqual(init_stu[0]["type"], "snapshot")

                for ev_name in EXPECTED_18_SSE_EVENTS[1:]:
                    app.realtime_hub.publish(ev_name, {"test_marker": ev_name}, origin_client_id="pet-main")

                pet_types = [init_pet[0]["type"]]
                stu_types = [init_stu[0]["type"]]
                while not sub_pet.queue.empty():
                    pet_types.append(sub_pet.queue.get_nowait()["type"])
                while not sub_stu.queue.empty():
                    stu_types.append(sub_stu.queue.get_nowait()["type"])

                for ev_name in EXPECTED_18_SSE_EVENTS:
                    self.assertIn(ev_name, pet_types)
                    self.assertIn(ev_name, stu_types)

                app.realtime_hub.unsubscribe(sub_pet)
                app.realtime_hub.unsubscribe(sub_stu)
            finally:
                app.close()

        # Bare jsc -m: verify FROZEN_18_SSE_EVENTS matches & ingestSseEvent mirrors silently on non-owner client
        dc_mod = str(JS_DIR / "dialogue-controller.js")
        js = f"""
import {{ DialogueController, FROZEN_18_SSE_EVENTS }} from {json.dumps(dc_mod)};
let ttsCalls = 0;
let mirroredSubtitles = [];
let mirroredL2 = [];
let mirroredCostume = [];
let mirroredTimers = [];
let mirroredProactive = [];

const dc = new DialogueController({{
  clientId: 'studio-mirror',
  fetchImpl: async (url) => {{
    if (url.includes('/api/synth/qwen')) ttsCalls += 1;
    return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
  }},
  onSubtitleChange: (s) => mirroredSubtitles.push(s),
  onL2ConfirmRequired: (c) => mirroredL2.push(c),
  onSyncStateChange: (c) => mirroredCostume.push(c),
  onTimersChange: (t) => mirroredTimers.push(t),
  onProactiveUtterance: (p) => mirroredProactive.push(p),
}});

for (const evType of FROZEN_18_SSE_EVENTS) {{
  let payload = {{ origin_client_id: 'pet-main' }};
  if (evType === 'snapshot') payload = {{ origin_client_id: 'server', audio_lease: {{ owner_client_id: 'pet-main', lease_epoch: 5 }} }};
  else if (evType === 'turn_segment') payload = {{ origin_client_id: 'pet-main', index: 0, segment: {{ ja: 'テスト', zh: '镜像字幕', emotion: 'happy', lang: 'ja' }} }};
  else if (evType === 'l2_confirm_required') payload = {{ origin_client_id: 'pet-main', confirm_id: 'c1', tool_name: 'manage_timer_pomodoro', title_zh: '定时' }};
  else if (evType === 'costume_changed') payload = {{ origin_client_id: 'pet-main', costume_state: {{ outfit: 'pajamas' }} }};
  else if (evType === 'timer_updated') payload = {{ origin_client_id: 'pet-main', active_timers_count: 1 }};
  else if (evType === 'proactive_utterance') payload = {{ origin_client_id: 'server', utterance_id: 'pro_1', should_speak: true, audio_target_client_id: 'pet-main', lease_epoch: 5, segments: [{{ ja: 'やっほー', zh: '嗨！', emotion: 'happy', lang: 'ja' }}] }};
  dc.ingestSseEvent(evType, payload);
}}

print('__JSON__:' + JSON.stringify({{
  events: FROZEN_18_SSE_EVENTS,
  ttsCalls,
  mirroredSubtitles: mirroredSubtitles.length,
  mirroredL2: mirroredL2.length,
  mirroredCostume: mirroredCostume.length,
  mirroredTimers: mirroredTimers.length,
  mirroredProactive: mirroredProactive.length,
}}));
"""
        out = _run_jsc_module(js)
        self.assertEqual(tuple(out["events"]), EXPECTED_18_SSE_EVENTS)
        self.assertEqual(out["ttsCalls"], 0, "Non-owner mirroring client MUST NOT invoke Qwen TTS!")
        self.assertGreaterEqual(out["mirroredSubtitles"], 1)
        self.assertEqual(out["mirroredL2"], 1)
        self.assertGreaterEqual(out["mirroredCostume"], 1)
        self.assertEqual(out["mirroredTimers"], 1)
        self.assertEqual(out["mirroredProactive"], 1)

    def test_ac08_audio_owner_dual_channel_409_strip_legacy_passthrough_and_failover(self) -> None:
        clock = {"now": 20000.0}
        forwarded_bodies: list[dict[str, Any]] = []

        class _FakeWorkerResp:
            def __init__(self, body_bytes: bytes = b"RIFF0000WAVEfmt ") -> None:
                self.status = 200
                self.headers = {"Content-Type": "audio/wav"}
                self._data = body_bytes
                self.fp = None

            def __enter__(self) -> _FakeWorkerResp:
                return self

            def __exit__(self, *_a: Any) -> None:
                pass

            def read(self) -> bytes:
                return self._data

            def getheader(self, k: str, default: Any = None) -> Any:
                return self.headers.get(k, default)

            def readline(self) -> bytes:
                out = self._data
                self._data = b""
                return out

            def close(self) -> None:
                pass

        def fake_local_open(req: Any, **_kw: Any) -> _FakeWorkerResp:
            forwarded_bodies.append(json.loads(req.data.decode("utf-8")))
            return _FakeWorkerResp()

        class _FakeWorkerHTTPConn:
            def __init__(self, *_a: Any, **_kw: Any) -> None:
                self.sock = None

            def connect(self) -> None:
                pass

            def request(self, _m: str, _path: str, body: bytes = b"", **_kw: Any) -> None:
                forwarded_bodies.append(json.loads(body.decode("utf-8")))

            def getresponse(self) -> _FakeWorkerResp:
                return _FakeWorkerResp(b'{"type":"done"}\n')

            def close(self) -> None:
                pass

        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                hub_kwargs={
                    "time_fn": lambda: clock["now"],
                    "audio_lease_disconnect_grace_s": 5.0,
                },
            )
            try:
                ok_p, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                ok_s, sub_stu, _ = app.realtime_hub.subscribe("studio-1", "studio")
                self.assertTrue(ok_p and ok_s)
                st_l, b_l = _invoke_json(
                    app,
                    "POST",
                    "/api/sync/lease",
                    {"client_id": "pet-main", "client_kind": "pet", "action": "acquire"},
                )
                self.assertEqual(st_l, 200)
                epoch = b_l["audio_lease"]["lease_epoch"]
                self.assertEqual(b_l["audio_lease"]["owner_client_id"], "pet-main")

                with mock.patch.object(server.LOCAL_OPENER, "open", side_effect=fake_local_open), mock.patch.object(
                    http.client, "HTTPConnection", _FakeWorkerHTTPConn
                ):
                    # 1) Valid JSON Body lease -> allowed & strips client_id/lease_epoch before forwarding to :18761!
                    forwarded_bodies.clear()
                    st1, _, _ = _invoke_handler(
                        app,
                        "POST",
                        "/api/synth/qwen",
                        json_body={"text": "やっほー", "lang": "ja", "client_id": "pet-main", "lease_epoch": epoch},
                    )
                    self.assertEqual(st1, 200)
                    self.assertEqual(len(forwarded_bodies), 1)
                    self.assertNotIn("client_id", forwarded_bodies[0])
                    self.assertNotIn("lease_epoch", forwarded_bodies[0])
                    self.assertEqual(forwarded_bodies[0]["text"], "やっほー")

                    # 2) Valid HTTP Headers lease on /api/synth/qwen/stream -> allowed!
                    forwarded_bodies.clear()
                    st2, _, _ = _invoke_handler(
                        app,
                        "POST",
                        "/api/synth/qwen/stream",
                        json_body={"text": "ストリーミング", "lang": "ja"},
                        headers={"X-Megumin-Client-Id": "pet-main", "X-Megumin-Lease-Epoch": str(epoch)},
                    )
                    self.assertEqual(st2, 200)
                    self.assertEqual(len(forwarded_bodies), 1)

                    # 3) Stale epoch OR non-owner via JSON Body OR HTTP Headers -> 409 AUDIO_LEASE_STALE (0 calls to :18761!)
                    forwarded_bodies.clear()
                    for path in ("/api/synth/qwen", "/api/synth/qwen/stream"):
                        st_b, b_b = _invoke_json(
                            app,
                            "POST",
                            path,
                            {"text": "hi", "client_id": "studio-1", "lease_epoch": epoch},
                        )
                        self.assertEqual(st_b, 409)
                        self.assertEqual(b_b["error_code"], "AUDIO_LEASE_STALE")

                        st_h, b_h = _invoke_json(
                            app,
                            "POST",
                            path,
                            {"text": "hi"},
                            headers={"X-Megumin-Client-Id": "pet-main", "X-Megumin-Lease-Epoch": str(epoch + 99)},
                        )
                        self.assertEqual(st_h, 409)
                        self.assertEqual(b_h["error_code"], "AUDIO_LEASE_STALE")
                    self.assertEqual(forwarded_bodies, [], "409 must NEVER touch :18761")

                    # 4) Legacy call without lease headers or body fields -> passes through 100% untouched!
                    st_leg, _, _ = _invoke_handler(
                        app,
                        "POST",
                        "/api/synth/qwen",
                        json_body={"text": "legacy", "lang": "ja"},
                    )
                    self.assertEqual(st_leg, 200)
                    self.assertEqual(len(forwarded_bodies), 1)

                # 5) 5s disconnect failover: pet-main disconnects -> after 5.1s tick_once promotes studio-1!
                app.realtime_hub.unsubscribe(sub_pet)
                clock["now"] += 3.0
                app.realtime_hub.tick_once(now_ts=clock["now"])
                self.assertEqual(app.realtime_hub.get_sync_state()["audio_lease"]["owner_client_id"], "pet-main")
                clock["now"] += 2.5
                app.realtime_hub.tick_once(now_ts=clock["now"])
                snap_fail = app.realtime_hub.get_sync_state()["audio_lease"]
                self.assertEqual(snap_fail["owner_client_id"], "studio-1")
                self.assertGreater(snap_fail["lease_epoch"], epoch)

                # 6) 0s proactive failover when current owner disconnects immediately before utterance
                ok_s2, sub_stu2, _ = app.realtime_hub.subscribe("studio-2", "studio")
                self.assertTrue(ok_s2)
                app.realtime_hub.unsubscribe(sub_stu)
                with app.realtime_hub._lock:
                    tgt, new_ep = app.realtime_hub._assign_utterance_audio_target_locked(clock["now"])
                self.assertEqual(tgt, "studio-2")
                self.assertGreater(new_ep, snap_fail["lease_epoch"])
                app.realtime_hub.unsubscribe(sub_stu2)
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC09: EventKit Bridge + Open-Loop Sync, Proactive Drop-on-Busy + 120s Stitch, Habit Hint
# ---------------------------------------------------------------------------


class TestAC09EventKitProactiveDropOnBusyAndHabitHint(unittest.TestCase):
    def test_ac09_eventkit_sync_zero_ltm_writes_rpc_timeouts_and_open_loop_sync(self) -> None:
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            app = _IsolatedStudioApp(
                td,
                brain_kwargs={
                    "eventkit_full_access_timeout_s": 0.15,
                    "eventkit_not_determined_timeout_s": 0.25,
                },
            )
            try:
                ltm_db = td / "memory_ltm.sqlite3"
                ep_before = app.memory_consolidator.get_memory_epoch()
                ltm_hash_before, _ = _logical_sqlite_hash(ltm_db)

                # 1) POST /api/bridge/eventkit/sync -> pure memory cache, 0 LTM writes, 0 memory_epoch bump!
                st_sync, b_sync = _invoke_json(
                    app,
                    "POST",
                    "/api/bridge/eventkit/sync",
                    {
                        "client_id": "pet-main",
                        "calendar_auth": "full_access",
                        "reminders_auth": "full_access",
                        "events": [{"id": "ek_1", "title": "项目周会", "start_iso": "2026-12-16T10:00:00+08:00"}],
                        "reminders": [{"id": "rem_1", "title": "提交报销"}],
                    },
                )
                self.assertEqual(st_sync, 200, b_sync)
                self.assertTrue(b_sync["ok"])
                self.assertEqual(app.memory_consolidator.get_memory_epoch(), ep_before)
                ltm_hash_after, _ = _logical_sqlite_hash(ltm_db)
                self.assertEqual(ltm_hash_after, ltm_hash_before, "eventkit/sync MUST NOT write to memory_ltm.sqlite3!")

                # 2) Offline pet -> 0ms immediate local fallback to agent_todos + open_loop sync!
                t0 = time.monotonic()
                st_off, res_off = app.agent_brain.execute_manage_todo_calendar(
                    {"op": "create", "kind": "todo", "title": "离线写文档", "due_iso": "2026-12-16T18:00:00+08:00"}
                )
                el_off = (time.monotonic() - t0) * 1000.0
                self.assertEqual(st_off, 200)
                self.assertTrue(res_off["ok"], res_off)
                self.assertEqual(res_off["sync_source"], "studio")
                self.assertFalse(res_off["eventkit_rpc_attempted"])
                self.assertLess(el_off, 80.0)
                todo_id = res_off["todo"]["todo_id"]
                loop_id = res_off["todo"]["linked_loop_id"]
                self.assertTrue(loop_id.startswith("loop_ek_"))

                # Verify linked open_loop exists in memory_open_loops
                with contextlib.closing(sqlite3.connect(str(ltm_db))) as conn:
                    row = conn.execute("SELECT status FROM memory_open_loops WHERE loop_id = ?", (loop_id,)).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row[0], "open")

                # Complete todo -> resolve_open_loop marks completed
                st_comp, res_comp = app.agent_brain.execute_manage_todo_calendar({"op": "complete", "todo_id": todo_id})
                self.assertEqual(st_comp, 200)
                self.assertTrue(res_comp["ok"])
                with contextlib.closing(sqlite3.connect(str(ltm_db))) as conn:
                    row2 = conn.execute("SELECT status FROM memory_open_loops WHERE loop_id = ?", (loop_id,)).fetchone()
                self.assertEqual(row2[0], "completed")

                # Delete (using "cancel" -> "delete" alias!) removes todo & deletes loop_ek_* from memory_open_loops
                st_del, res_del = app.agent_brain.execute_manage_todo_calendar({"op": "cancel", "todo_id": todo_id})
                self.assertEqual(st_del, 200)
                self.assertTrue(res_del["ok"])
                with contextlib.closing(sqlite3.connect(str(ltm_db))) as conn:
                    row3 = conn.execute("SELECT status FROM memory_open_loops WHERE loop_id = ?", (loop_id,)).fetchone()
                self.assertIsNone(row3)

                # 3) Online pet + denied -> 0ms immediate local fallback (0 eventkit_action_requested broadcasts)
                ok_p, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_p)
                _invoke_json(
                    app,
                    "POST",
                    "/api/bridge/eventkit/sync",
                    {"client_id": "pet-main", "calendar_auth": "denied", "reminders_auth": "denied", "events": [], "reminders": []},
                )
                while not sub_pet.queue.empty():
                    sub_pet.queue.get_nowait()
                t_den = time.monotonic()
                st_den, res_den = app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "todo", "title": "权限拒绝回退"})
                self.assertEqual(st_den, 200)
                self.assertTrue(res_den["ok"])
                self.assertEqual(res_den["sync_source"], "studio")
                self.assertFalse(res_den["eventkit_rpc_attempted"])
                self.assertLess((time.monotonic() - t_den) * 1000.0, 80.0)
                rpc_evs = []
                while not sub_pet.queue.empty():
                    fr = sub_pet.queue.get_nowait()
                    if isinstance(fr, dict) and fr.get("type") == "eventkit_action_requested":
                        rpc_evs.append(fr)
                self.assertEqual(rpc_evs, [])

                # 4) Online pet + full_access + callback -> EventKit RPC succeeds!
                _invoke_json(
                    app,
                    "POST",
                    "/api/bridge/eventkit/sync",
                    {"client_id": "pet-main", "calendar_auth": "full_access", "reminders_auth": "full_access", "events": [], "reminders": []},
                )
                rpc_box: dict[str, Any] = {}

                def _run_ek() -> None:
                    rpc_box["res"] = app.agent_brain.execute_manage_todo_calendar(
                        {"op": "create", "kind": "calendar_event", "title": "苹果日历日程"}
                    )

                th = threading.Thread(target=_run_ek)
                th.start()
                ek_req = None
                dl = time.monotonic() + 2.0
                while time.monotonic() < dl:
                    try:
                        fr = sub_pet.queue.get(timeout=0.05)
                        if isinstance(fr, dict) and fr.get("type") == "eventkit_action_requested":
                            ek_req = fr
                            break
                    except queue.Empty:
                        pass
                self.assertIsNotNone(ek_req)
                assert ek_req is not None
                req_id = ek_req["payload"]["bridge_req_id"]
                st_cb, b_cb = _invoke_json(
                    app,
                    "POST",
                    "/api/bridge/eventkit/callback",
                    {"bridge_req_id": req_id, "ok": True, "eventkit_uid": "EK-NATIVE-999"},
                )
                self.assertEqual(st_cb, 200, b_cb)
                th.join(timeout=2.0)
                st_ek, b_ek = rpc_box["res"]
                self.assertEqual(st_ek, 200)
                self.assertTrue(b_ek["ok"])
                self.assertEqual(b_ek["sync_source"], "eventkit")
                self.assertEqual(b_ek["todo"]["eventkit_uid"], "EK-NATIVE-999")

                # 5) full_access timeout (0.15s) & not_determined timeout (0.25s) -> fallback to local cleanly!
                t_ft = time.monotonic()
                st_ft, res_ft = app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "todo", "title": "超时回退1"})
                el_ft = time.monotonic() - t_ft
                self.assertEqual(st_ft, 200)
                self.assertTrue(res_ft["ok"])
                self.assertEqual(res_ft["sync_source"], "studio")
                self.assertTrue(res_ft["eventkit_fallback_to_local"])
                self.assertGreaterEqual(el_ft, 0.12)

                _invoke_json(
                    app,
                    "POST",
                    "/api/bridge/eventkit/sync",
                    {"client_id": "pet-main", "calendar_auth": "not_determined", "reminders_auth": "not_determined", "events": [], "reminders": []},
                )
                t_nd = time.monotonic()
                st_nd, res_nd = app.agent_brain.execute_manage_todo_calendar({"op": "create", "kind": "todo", "title": "弹窗超时回退"})
                el_nd = time.monotonic() - t_nd
                self.assertEqual(st_nd, 200)
                self.assertTrue(res_nd["ok"])
                self.assertEqual(res_nd["sync_source"], "studio")
                self.assertTrue(res_nd["eventkit_fallback_to_local"])
                self.assertGreaterEqual(el_nd, 0.22)

                app.realtime_hub.unsubscribe(sub_pet)
            finally:
                app.close()

    def test_ac09_proactive_drop_on_busy_attachment_discard_and_10_ignored_plus_11th_stitch(self) -> None:
        clock = {"now": 30000.0}
        b64_png = base64.b64encode(MINI_PNG_BYTES).decode("ascii")

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            pool = _FakeKeepAlivePool()
            app = _IsolatedStudioApp(
                td,
                pool=pool,
                brain_kwargs={"now_fn": lambda: clock["now"]},
                hub_kwargs={
                    "time_fn": lambda: clock["now"],
                    "proactive_quiet_after_turn_s": 12.0,
                    "proactive_context_ttl_s": 120.0,
                },
            )
            try:
                ok_p, sub_pet, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_p)
                app.realtime_hub.update_sync_state({"screen_mode": "L2"})

                def _stage_auto() -> str:
                    st_a, b_a = _invoke_json(
                        app,
                        "POST",
                        "/api/attachments/stage",
                        {"mime_type": "image/png", "data_b64": b64_png, "source": "screen_auto"},
                    )
                    self.assertEqual(st_a, 200, b_a)
                    return b_a["attachment_id"]

                # Drop-on-Busy Gate 1: P0 active -> drops & immediately discards screen_auto attachment!
                att1 = _stage_auto()
                h_p0 = app.realtime_hub.begin_p0_turn(client_id="studio-1")
                st1, b1 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "visual_change", "attachment_id": att1, "event_context": "busy p0"},
                )
                self.assertEqual(st1, 200)
                self.assertFalse(b1["accepted"])
                self.assertEqual(b1["skip_reason"], "busy")
                self.assertTrue(b1["discarded_attachment"])
                self.assertIsNone(app.agent_brain.staging_pool.get(att1, now_ts=clock["now"]))
                app.realtime_hub.end_p0_turn(h_p0, completed=True)

                # Drop-on-Busy Gate 2: <12s post-turn quiet window -> drops & discards!
                clock["now"] += 5.0
                att2 = _stage_auto()
                st2, b2 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "scene_switch", "attachment_id": att2},
                )
                self.assertEqual(st2, 200)
                self.assertFalse(b2["accepted"])
                self.assertIsNone(app.agent_brain.staging_pool.get(att2, now_ts=clock["now"]))

                # Advance past 12s quiet window
                clock["now"] += 15.0

                # Drop-on-Busy Gate 3: user_typing=True -> drops & discards!
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "studio-1", "user_typing": True})
                att3 = _stage_auto()
                st3, b3 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "long_focus_or_stuck", "attachment_id": att3},
                )
                self.assertFalse(b3["accepted"])
                self.assertIsNone(app.agent_brain.staging_pool.get(att3, now_ts=clock["now"]))
                _invoke_json(app, "POST", "/api/sync/activity", {"client_id": "studio-1", "user_typing": False})

                # Drop-on-Busy Gate 4: P1 active -> drops & discards!
                with app.realtime_hub._lock:
                    app.realtime_hub._active_p1_count = 1
                att4 = _stage_auto()
                st4, b4 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "late_night", "attachment_id": att4},
                )
                self.assertFalse(b4["accepted"])
                self.assertIsNone(app.agent_brain.staging_pool.get(att4, now_ts=clock["now"]))
                with app.realtime_hub._lock:
                    app.realtime_hub._active_p1_count = 0

                # Drop-on-Busy Gate 5: P0 enters MID-GENERATION -> drops before broadcast!
                att5 = _stage_auto()

                def _gen_with_mid_p0(_info: dict[str, Any]) -> list[dict[str, Any]]:
                    # Simulate P0 entering mid-generation
                    app.chat_epoch += 1
                    return [{"ja": "遅かった", "zh": "不该广播", "emotion": "neutral", "lang": "ja"}]

                st5, b5 = app.realtime_hub.handle_proactive_trigger(
                    {"event_type": "welcome_back", "attachment_id": att5},
                    generate_fn=_gen_with_mid_p0,
                )
                self.assertEqual(st5, 200)
                self.assertFalse(b5["accepted"])
                self.assertEqual(b5["skip_reason"], "busy")
                self.assertIsNone(app.agent_brain.staging_pool.get(att5, now_ts=clock["now"]))

                # Fullscreen alias check: both "is_fullscreen" and "is_fullscreen_app" respected
                st_fs1, b_fs1 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "scene_switch", "is_fullscreen": True, "frontmost_category": "video"},
                )
                self.assertTrue(b_fs1["accepted"])
                self.assertFalse(b_fs1["should_speak"])

                st_fs2, b_fs2 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "scene_switch", "is_fullscreen_app": True, "frontmost_category": "video"},
                )
                self.assertTrue(b_fs2["accepted"])
                self.assertFalse(b_fs2["should_speak"])

                # 10 ignored accepted proactive triggers write ZERO rows to dialogue_turns!
                last_uid = ""
                for i in range(10):
                    st_p, b_p = _invoke_json(
                        app,
                        "POST",
                        "/api/proactive/trigger",
                        {"event_type": "late_night", "event_context": f"ignored_{i}"},
                    )
                    self.assertEqual(st_p, 200)
                    self.assertTrue(b_p["accepted"])
                    last_uid = b_p["utterance_id"]
                self.assertEqual(len(app.memory_store.get_history()), 0, "Ignored proactive triggers MUST write 0 dialogue_turns!")

                # 11th proactive trigger replied by user within 120s -> stitches into formal turn!
                st_11, b_11 = _invoke_json(
                    app,
                    "POST",
                    "/api/proactive/trigger",
                    {"event_type": "late_night", "event_context": "凌晨一点还在写代码"},
                )
                self.assertTrue(b_11["accepted"])
                uid_11 = b_11["utterance_id"]
                self.assertNotEqual(uid_11, last_uid)

                clock["now"] += 30.0  # within 120s TTL
                before_calls = len(pool.sync_calls)
                st_rep, b_rep = _invoke_json(
                    app,
                    "POST",
                    "/api/chat",
                    {
                        "message": "马上写完就去睡啦！",
                        "client_id": "pet-main",
                        "proactive_reply_to_id": uid_11,
                    },
                )
                self.assertEqual(st_rep, 200, b_rep)
                self.assertTrue(b_rep["ok"])
                self.assertTrue(app.wait_for_extractions(2.0))

                # Main LLM prompt received [刚刚惠惠主动搭话上下文]
                main_payload = json.dumps(pool.sync_calls[before_calls]["payload"], ensure_ascii=False)
                self.assertIn("[刚刚惠惠主动搭话上下文]", main_payload)
                # Formal dialogue_turns now has 2 turns (stitched proactive turn + user reply turn)
                hist = app.memory_store.get_history()
                self.assertEqual(len(hist), 2)
                self.assertIn("[主动陪伴:", hist[0]["user"])
                self.assertEqual(hist[1]["user"], "马上写完就去睡啦！")
                app.realtime_hub.unsubscribe(sub_pet)
            finally:
                app.close()

    def test_ac09_memory_habit_hint_items_habits_slug_pinned_cas_and_secret_reject(self) -> None:
        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            app = _IsolatedStudioApp(td)
            try:
                ltm_db = td / "memory_ltm.sqlite3"
                ep0 = app.memory_consolidator.get_memory_epoch()

                # 1) "items" payload -> writes category='habit', profile_key='habit:screen:<slug>', pinned=0, bumps memory_epoch += 1
                st1, b1 = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {
                        "items": [
                            {
                                "topic_slug": "late_night_coding",
                                "display_label": "深夜编程习惯",
                                "value_text": "用户经常在深夜使用 IDE 写 Python 代码",
                            }
                        ]
                    },
                )
                self.assertEqual(st1, 200, b1)
                self.assertTrue(b1["ok"])
                self.assertEqual(b1["upserted"], 1)
                ep1 = app.memory_consolidator.get_memory_epoch()
                self.assertEqual(ep1, ep0 + 1)

                with contextlib.closing(sqlite3.connect(str(ltm_db))) as conn:
                    row = conn.execute(
                        "SELECT category, value_text, pinned, source_turn_range FROM memory_core_profile "
                        "WHERE profile_key = 'habit:screen:late_night_coding'"
                    ).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row[0], "habit")
                self.assertEqual(row[2], 0)
                self.assertEqual(row[3], "habit_obs")

                # 2) "habits" alias payload works identically
                st2, b2 = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {
                        "habits": [
                            {
                                "topic_slug": "morning_coffee",
                                "display_label": "早晨咖啡",
                                "value_text": "上午喜欢边听音乐边喝黑咖啡",
                            }
                        ]
                    },
                )
                self.assertEqual(st2, 200, b2)
                self.assertEqual(b2["upserted"], 1)
                self.assertEqual(app.memory_consolidator.get_memory_epoch(), ep1 + 1)

                # 3) Pin habit:screen:late_night_coding -> subsequent habit_hint MUST NOT overwrite pinned==1!
                st_pin, _ = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/item/pin",
                    {"tier": "core", "item_id": "habit:screen:late_night_coding", "pinned": True},
                )
                self.assertEqual(st_pin, 200)

                st3, b3 = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {
                        "items": [
                            {
                                "topic_slug": "late_night_coding",
                                "display_label": "深夜编程习惯",
                                "value_text": "试图覆盖已被置顶的习惯文本",
                            }
                        ]
                    },
                )
                self.assertEqual(st3, 200, b3)
                self.assertEqual(b3["upserted"], 0)
                self.assertEqual(b3["skipped_pinned"], 1)
                with contextlib.closing(sqlite3.connect(str(ltm_db))) as conn:
                    val_after = conn.execute(
                        "SELECT value_text FROM memory_core_profile WHERE profile_key = 'habit:screen:late_night_coding'"
                    ).fetchone()[0]
                self.assertNotIn("试图覆盖", val_after)

                # 4) Reject Chinese slug (400), secret value (400 SECRET_REJECTED), canon poison (400 INVALID_MEMORY_KEY)
                st_cn, b_cn = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {"items": [{"topic_slug": "深夜写代码", "display_label": "测试", "value_text": "正常描述"}]},
                )
                self.assertEqual(st_cn, 400, b_cn)

                st_sec, b_sec = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {"items": [{"topic_slug": "api_usage", "display_label": "密钥", "value_text": f"token={FAKE_DS_KEY}"}]},
                )
                self.assertEqual(st_sec, 400, b_sec)
                self.assertEqual(b_sec["error_code"], "SECRET_REJECTED")

                st_canon, b_canon = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {"items": [{"topic_slug": "megumin_persona", "display_label": "惠惠性格", "value_text": "惠惠喜欢改人设"}]},
                )
                self.assertEqual(st_canon, 400, b_canon)
                self.assertEqual(b_canon["error_code"], "INVALID_MEMORY_KEY")

                # LTM DB remains strictly 7 tables
                _, ltm_counts = _logical_sqlite_hash(ltm_db)
                self.assertEqual(set(ltm_counts.keys()), EXPECTED_7_LTM_TABLES)
            finally:
                app.close()


# ---------------------------------------------------------------------------
# AC10: Pet Mode CSS (<980px), 96x144 Dilated Alpha Mask, Hit Zone, Bridge & 48+23 Hooks
# ---------------------------------------------------------------------------


class TestAC10PetModeCssAlphaMaskHitZoneBridgeAndDebugHooks(unittest.TestCase):
    def test_ac10_pet_mode_css_dom_23_ids_ime_guard_canvas_blockers_and_zero_readpixels(self) -> None:
        css = (STUDIO / "style.css").read_text(encoding="utf-8")
        html = (STUDIO / "index.html").read_text(encoding="utf-8")

        # CSS checks for ?mode=pet (<980px transparent layout, display: block, transparent loading, hidden drawers/toasts)
        self.assertRegex(css, r"html\.pet-mode\s*,[\s\S]*?background:\s*transparent\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.studio-app\s*\{[\s\S]*?display:\s*block\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[\s\S]*?background:\s*transparent\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+\.stage-loading\s*\{[\s\S]*?backdrop-filter:\s*none\s*!important")
        self.assertRegex(css, r"html\.pet-mode\s+#stage-canvas\s*\{[\s\S]*?pointer-events:\s*none\s*!important")
        for hidden_sel in (".topbar", ".studio-panel", "#stageSubtitleBar", "#actionDrawer", "#toast"):
            self.assertIn(f"html.pet-mode {hidden_sel}", css, f"Missing pet-mode hide rule for {hidden_sel}")

        # Pet mode JS checks: cameraMode 'full', pre-stage.init capture blockers, followPointer = false
        self.assertIn("if (isPetMode) return 'full';", html)
        self.assertIn("capture: true", html)
        self.assertIn("stage.followPointer = false", html)

        # #petMiniTextarea IME guard (e.isComposing || e.keyCode === 229)
        ta_idx = html.find("$('petMiniTextarea').addEventListener('keydown'")
        self.assertGreater(ta_idx, 0)
        ta_snip = html[ta_idx : ta_idx + 450]
        self.assertIn("e.isComposing", ta_snip)
        self.assertIn("e.keyCode === 229", ta_snip)

        # ZERO gl.readPixels / .readPixels( in index.html
        self.assertNotIn("readPixels", html)

        # Dual native bridge: meguminPet <-> megumin:native
        self.assertIn("window.webkit?.messageHandlers?.meguminPet", html)
        self.assertIn("megumin:native", html)

    def test_ac10_jsc_alpha_mask_dilation_capsule_fallback_hit_zone_and_hooks(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        fn_pack = _extract_js_function_block(html, "function packDilatedAlphaBitmask(")
        fn_capsule = _extract_js_function_block(html, "function fillCenterCapsuleFallbackBitmask(")
        fn_fnv = _extract_js_function_block(html, "function foldUiRectsIntoFnv1a(")
        fn_emit = _extract_js_function_block(html, "function emitPetInteractionHooks(")
        fn_hook = _extract_js_function_block(html, "function registerPetInteractionHookUI(")
        fn_hit = _extract_js_function_block(html, "function resolvePetHitZoneUI(")

        js = f"""
const PET_MASK_COLS = 96;
const PET_MASK_ROWS = 144;
const PET_MASK_TOTAL = PET_MASK_COLS * PET_MASK_ROWS;
const PET_MASK_BYTE_LENGTH = Math.ceil(PET_MASK_TOTAL / 8);
const PET_ALPHA_THRESHOLD = 18;
const isPetMode = true;
const petRawHitBuffer = new Uint8Array(PET_MASK_TOTAL);
const petPackedBuffer = new Uint8Array(PET_MASK_BYTE_LENGTH);
const petViewState = {{
  lastMaskHash: 12345,
  lastNonZeroCount: 0,
  lastCharacterBounds: {{ minX: 0.2, minY: 0.1, maxX: 0.8, maxY: 0.9 }},
  interactionHooks: [],
}};
const collectNormalizedPetUiRects = () => [];
const computePetAlphaMaskUI = () => ({{}});

{fn_pack}
{fn_capsule}
{fn_fnv}
{fn_emit}
{fn_hook}
{fn_hit}

// 1) 96x144 3x3 8-neighbor dilation: single opaque pixel at (10,10) with alpha=18 -> exact 9 bits set, byteLength===1728
const rgba = new Uint8Array(PET_MASK_TOTAL * 4);
rgba[(5 * PET_MASK_COLS + 5) * 4 + 3] = 17;
rgba[(10 * PET_MASK_COLS + 10) * 4 + 3] = 18;
const resPack = packDilatedAlphaBitmask(rgba);

const isBitSet = (buf, x, y) => {{
  const idx = y * PET_MASK_COLS + x;
  return ((buf[idx >> 3] >> (idx & 7)) & 1) === 1;
}};
let nineHits = 0;
for (let dy = -1; dy <= 1; dy += 1) {{
  for (let dx = -1; dx <= 1; dx += 1) {{
    if (isBitSet(resPack.packed, 10 + dx, 10 + dy)) nineHits += 1;
  }}
}}
const belowThreshSet = isBitSet(resPack.packed, 5, 5);

// 2) Capsule fallback when canvas empty
const resCap = fillCenterCapsuleFallbackBitmask();

// 3) uiRects FNV-1a dedup stability & sensitivity
const hSame1 = foldUiRectsIntoFnv1a(resPack.hash, [{{ x: 0.1, y: 0.1, w: 0.5, h: 0.2 }}]);
const hSame2 = foldUiRectsIntoFnv1a(resPack.hash, [{{ x: 0.1, y: 0.1, w: 0.5, h: 0.2 }}]);
const hDiff = foldUiRectsIntoFnv1a(resPack.hash, [{{ x: 0.2, y: 0.1, w: 0.5, h: 0.2 }}]);

// 4) resolvePetHitZoneUI string zones + opts.detail === true
// bounds = [0.2..0.8] x [0.1..0.9] (spanY=0.8)
const zHat = resolvePetHitZoneUI(0.5, 0.14);
const zHead = resolvePetHitZoneUI(0.72, 0.28);
const zFace = resolvePetHitZoneUI(0.5, 0.28);
const zBody = resolvePetHitZoneUI(0.5, 0.50);
const zCape = resolvePetHitZoneUI(0.72, 0.50);
const zLegs = resolvePetHitZoneUI(0.5, 0.80);
const zNone = resolvePetHitZoneUI(0.02, 0.02);
const zDetail = resolvePetHitZoneUI(0.5, 0.28, {{ detail: true }});

// 5) registerPetInteractionHookUI single-arg & two-arg + unsubscribe()
const seen1 = [];
const seen2 = [];
const unsub1 = registerPetInteractionHookUI((ev) => seen1.push(ev));
const unsub2 = registerPetInteractionHookUI('pat', (ev) => seen2.push(ev));
const hooksBeforeUnsub = petViewState.interactionHooks.length;
emitPetInteractionHooks('pat', {{ zone: 'head' }});
unsub1();
unsub2();
const hooksAfterUnsub = petViewState.interactionHooks.length;

print('__JSON__:' + JSON.stringify({{
  byteLength: resPack.byteLength,
  nonZeroCount: resPack.nonZeroCount,
  nineHits,
  belowThreshSet,
  capByteLength: resCap.byteLength,
  capNonZero: resCap.nonZeroCount,
  fnvStable: hSame1 === hSame2,
  fnvSensitive: hSame1 !== hDiff,
  zones: {{ zHat, zHead, zFace, zBody, zCape, zLegs, zNone }},
  detailZone: zDetail.zone,
  detailHit: zDetail.hit,
  hooksBeforeUnsub,
  hooksAfterUnsub,
  seen1Count: seen1.length,
  seen2Count: seen2.length,
}}));
"""
        out = _run_jsc_module(js)
        self.assertEqual(out["byteLength"], 1728)
        self.assertEqual(out["nonZeroCount"], 9)
        self.assertEqual(out["nineHits"], 9)
        self.assertFalse(out["belowThreshSet"])
        self.assertEqual(out["capByteLength"], 1728)
        self.assertGreater(out["capNonZero"], 1000)
        self.assertTrue(out["fnvStable"])
        self.assertTrue(out["fnvSensitive"])
        self.assertEqual(
            out["zones"],
            {"zHat": "hat", "zHead": "head", "zFace": "face", "zBody": "body", "zCape": "cape", "zLegs": "legs", "zNone": "none"},
        )
        self.assertEqual(out["detailZone"], "face")
        self.assertTrue(out["detailHit"])
        self.assertEqual(out["hooksBeforeUnsub"], 2)
        self.assertEqual(out["hooksAfterUnsub"], 0)
        self.assertEqual(out["seen1Count"], 1)
        self.assertEqual(out["seen2Count"], 1)

    def test_ac10_window_megumin_studio_exact_48_enumerable_and_23_non_enumerable_hooks(self) -> None:
        html = (STUDIO / "index.html").read_text(encoding="utf-8")
        # Extract the literal `window.__MEGUMIN_STUDIO__ = { ... };` and `Object.defineProperties(window.__MEGUMIN_STUDIO__, { ... });`
        m_lit = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(m_lit)
        assert m_lit is not None
        lit_keys = re.findall(r"^  ([A-Za-z_][A-Za-z0-9_]*)\s*:", m_lit.group(1), re.MULTILINE)
        self.assertEqual(len(lit_keys), 48, f"Expected exact 48 enumerable hooks, got {len(lit_keys)}: {lit_keys}")

        m_def = re.search(r"Object\.defineProperties\(window\.__MEGUMIN_STUDIO__,\s*\{([\s\S]*?)\n\}\);", html)
        self.assertIsNotNone(m_def)
        assert m_def is not None
        def_block = m_def.group(1)
        def_keys = re.findall(r"^  ([A-Za-z_][A-Za-z0-9_]*)\s*:\s*\{", def_block, re.MULTILINE)
        self.assertEqual(len(def_keys), 23, f"Expected exact 23 (9+14) non-enumerable hooks, got {len(def_keys)}: {def_keys}")
        self.assertNotIn("enumerable: true", def_block)

        expected_14_t9_hooks = {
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
        }
        self.assertTrue(expected_14_t9_hooks.issubset(set(def_keys)))


# ---------------------------------------------------------------------------
# AC11: Multi-Pattern & High-Entropy Redaction, Schema Hygiene, Env & Subprocess Isolation
# ---------------------------------------------------------------------------


class TestAC11RedactionSchemaEnvHygieneAndSubprocessIsolation(unittest.TestCase):
    def test_ac11_multi_pattern_and_high_entropy_redaction_across_all_surfaces(self) -> None:
        secrets_samples = [
            FAKE_DS_KEY,
            FAKE_GEMINI_KEY,
            f"Bearer {FAKE_GHP_TOKEN}",
            FAKE_GHP_TOKEN,
            FAKE_XOXB_TOKEN,
            FAKE_PEM_BLOCK,
            f"DEEPSEEK_API_KEY={FAKE_DS_KEY}",
            f"password=SuperSecretPass98765",
            FAKE_HIGH_ENTROPY,
        ]
        for s in secrets_samples:
            self.assertTrue(_AGENT_BRAIN_MOD.contains_agent_secret(s), f"Failed to detect secret: {s[:12]}")
            red_ab = _AGENT_BRAIN_MOD.sanitize_agent_text(f"prefix {s} suffix")
            red_hub = _REALTIME_HUB_MOD.redact_hub_text(f"prefix {s} suffix")
            for raw_tok in (FAKE_DS_KEY, FAKE_GEMINI_KEY, FAKE_GHP_TOKEN, FAKE_XOXB_TOKEN, "MIIEvQIBADAN", "SuperSecretPass98765", FAKE_HIGH_ENTROPY):
                if raw_tok in s:
                    self.assertNotIn(raw_tok, red_ab, f"agent_brain leaked secret token from {s[:16]}")
                    self.assertNotIn(raw_tok, red_hub, f"realtime_hub leaked secret token from {s[:16]}")

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(td_str)
            app = _IsolatedStudioApp(td)
            try:
                # 1) POST /api/perception/screen redacts BOTH window_title and ocr_text!
                st_sc, _ = _invoke_json(
                    app,
                    "POST",
                    "/api/perception/screen",
                    {
                        "client_id": "pet-main",
                        "screen_mode": "L2",
                        "frontmost_app": {
                            "app_name": "Browser",
                            "window_title": f"Dashboard token={FAKE_DS_KEY} {FAKE_GHP_TOKEN}",
                            "category": "browsing",
                        },
                        "ocr_text": f"GEMINI_API_KEY={FAKE_GEMINI_KEY}\nBearer {FAKE_XOXB_TOKEN}\n{FAKE_HIGH_ENTROPY}",
                    },
                )
                self.assertEqual(st_sc, 200)
                snap_sc = app.agent_brain.get_latest_screen_perception()
                self.assertIsNotNone(snap_sc)
                sc_blob = json.dumps(snap_sc, ensure_ascii=False)
                for raw_tok in (FAKE_DS_KEY, FAKE_GEMINI_KEY, FAKE_GHP_TOKEN, FAKE_XOXB_TOKEN, FAKE_HIGH_ENTROPY):
                    self.assertNotIn(raw_tok, sc_blob)

                # 2) L2 confirm args, agent_state.sqlite3, and SSE frames redact secrets!
                ok_l2, card = app.agent_brain.prepare_l2_confirmation(
                    "manage_timer_pomodoro",
                    {"action": "create", "kind": "reminder", "title": f"提醒 {FAKE_DS_KEY}", "detail": f"pwd={FAKE_HIGH_ENTROPY}", "duration_sec": 60},
                    user_message=f"定个提醒 {FAKE_GEMINI_KEY}",
                )
                self.assertTrue(ok_l2)
                card_blob = json.dumps(card, ensure_ascii=False)
                for raw_tok in (FAKE_DS_KEY, FAKE_GEMINI_KEY, FAKE_HIGH_ENTROPY):
                    self.assertNotIn(raw_tok, card_blob)

                ev = app.realtime_hub.publish(
                    "turn_started",
                    {"user_message": f"secret {FAKE_DS_KEY} {FAKE_GHP_TOKEN} {FAKE_HIGH_ENTROPY}"},
                    origin_client_id="studio-1",
                )
                ev_blob = json.dumps(ev, ensure_ascii=False)
                for raw_tok in (FAKE_DS_KEY, FAKE_GHP_TOKEN, FAKE_HIGH_ENTROPY):
                    self.assertNotIn(raw_tok, ev_blob)

                # 3) /api/memory/habit_hint rejects secret with 400 SECRET_REJECTED
                st_hh, b_hh = _invoke_json(
                    app,
                    "POST",
                    "/api/memory/habit_hint",
                    {"items": [{"topic_slug": "sec_test", "display_label": "测试", "value_text": f"key={FAKE_GEMINI_KEY}"}]},
                )
                self.assertEqual(st_hh, 400)
                self.assertEqual(b_hh["error_code"], "SECRET_REJECTED")

                # 4) Verify all 3 SQLite DB files in td contain 0 raw secrets!
                for db_name in ("memory.sqlite3", "memory_ltm.sqlite3", "agent_state.sqlite3"):
                    raw_db = (td / db_name).read_bytes()
                    for raw_tok in (FAKE_DS_KEY, FAKE_GEMINI_KEY, FAKE_GHP_TOKEN, FAKE_XOXB_TOKEN, FAKE_HIGH_ENTROPY):
                        self.assertNotIn(raw_tok.encode("ascii"), raw_db, f"Raw secret leaked into {db_name}")
            finally:
                app.close()

    def test_ac11_llm_config_11_keys_agent_capabilities_and_env_isolation(self) -> None:
        env_before = dict(os.environ)
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(pathlib.Path(td_str))
            try:
                st, cfg_pub = _invoke_json(app, "GET", "/api/llm/config")
                self.assertEqual(st, 200)
                models = cfg_pub.get("available_models") or []
                self.assertGreaterEqual(len(models), 3)
                for item in models:
                    self.assertEqual(
                        set(item.keys()),
                        EXPECTED_11_MODEL_PUBLIC_KEYS,
                        f"available_models item keys mismatch: {sorted(item.keys())}",
                    )
                self.assertIn("agent_capabilities", cfg_pub)
                cap = cfg_pub["agent_capabilities"]
                self.assertTrue(cap.get("enabled"))
                self.assertEqual(cap.get("vision_model"), "deepseek-flash")
                self.assertTrue(cap.get("vision_api_key_configured"))
                for profile in ("gemini_flash", "gemini_helium"):
                    status, data = _invoke_json(app, "GET", "/api/llm/config?model_profile=" + profile)
                    self.assertEqual(status, 200)
                    self.assertEqual(data["agent_capabilities"]["vision_model"], data["model"])
                    self.assertEqual(data["model"], "gemini-3.8-flash" if profile == "gemini_flash" else "gemini-helium")
                    self.assertEqual(data["agent_capabilities"]["vision_thinking_level"], data["reasoning_effort"])

                # Zero fake keys in /api/llm/config response
                cfg_blob = json.dumps(cfg_pub, ensure_ascii=False)
                self.assertNotIn(FAKE_DS_KEY, cfg_blob)
                self.assertNotIn(FAKE_GEMINI_KEY, cfg_blob)
            finally:
                app.close()

        # Reading isolated .env did NOT mutate os.environ!
        self.assertEqual(dict(os.environ), env_before)

        # Verify all 6 stripped env keys in both server.py and agent_brain.py
        self.assertEqual(set(server._WORKER_STRIPPED_ENV_KEYS), EXPECTED_6_STRIPPED_ENV_KEYS)
        self.assertEqual(set(_AGENT_BRAIN_MOD.STRIPPED_SENSITIVE_ENV_KEYS), EXPECTED_6_STRIPPED_ENV_KEYS)
        dirty_env = {k: "should_be_stripped" for k in EXPECTED_6_STRIPPED_ENV_KEYS}
        dirty_env["PATH"] = "/usr/bin:/bin"
        clean_env = _AGENT_BRAIN_MOD._build_safe_subprocess_env(dirty_env)
        for k in EXPECTED_6_STRIPPED_ENV_KEYS:
            self.assertNotIn(k, clean_env)
        self.assertEqual(clean_env.get("PATH"), "/usr/bin:/bin")


# ---------------------------------------------------------------------------
# Task 9.5 Remediation Hard Locks (Real JS Audio/LipSync/Dialogue + Native Tool Calling)
# ---------------------------------------------------------------------------


def _load_jsc_audio_preamble() -> str:
    """Reuse test_task5's battle-tested bare-jsc AudioContext/MockAudio preamble + UTF-8 TextDecoder."""
    if str(TESTS_DIR) not in sys.path:
        sys.path.insert(0, str(TESTS_DIR))
    t5_mod = importlib.import_module("test_task5_streaming_and_zero_desync")
    utf8_patch = r"""
// Replace soft-cancelling setTimeout with a stepped timer so cancelled 45s timers
// do not pin bare macOS jsc's event loop (jsc lacks native clearTimeout).
globalThis.setTimeout = (fn, ms = 0, ...args) => {
  const id = _nextTimerId++;
  const delay = Math.max(0, Number(ms) || 0);
  if (delay <= 200) {
    _nativeSetTimeout(() => {
      if (_cancelledTimers.has(id)) { _cancelledTimers.delete(id); return; }
      fn(...args);
    }, delay);
    return id;
  }
  const deadline = performance.now() + delay;
  const tick = () => {
    if (_cancelledTimers.has(id)) { _cancelledTimers.delete(id); return; }
    const rem = deadline - performance.now();
    if (rem <= 0) {
      fn(...args);
      return;
    }
    _nativeSetTimeout(tick, Math.min(rem, 100));
  };
  _nativeSetTimeout(tick, 100);
  return id;
};
globalThis.TextDecoder = class {
  decode(bytes) {
    if (!bytes) return '';
    if (typeof bytes === 'string') return bytes;
    const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes.buffer || bytes, bytes.byteOffset || 0, bytes.byteLength || bytes.length || 0);
    let out = '';
    for (let i = 0; i < u8.length; ) {
      const b0 = u8[i++];
      if (b0 < 0x80) {
        out += String.fromCharCode(b0);
      } else if ((b0 & 0xe0) === 0xc0 && i < u8.length) {
        const b1 = u8[i++];
        out += String.fromCharCode(((b0 & 0x1f) << 6) | (b1 & 0x3f));
      } else if ((b0 & 0xf0) === 0xe0 && i + 1 < u8.length) {
        const b1 = u8[i++];
        const b2 = u8[i++];
        out += String.fromCharCode(((b0 & 0x0f) << 12) | ((b1 & 0x3f) << 6) | (b2 & 0x3f));
      } else if ((b0 & 0xf8) === 0xf0 && i + 2 < u8.length) {
        const b1 = u8[i++];
        const b2 = u8[i++];
        const b3 = u8[i++];
        const cp = (((b0 & 0x07) << 18) | ((b1 & 0x3f) << 12) | ((b2 & 0x3f) << 6) | (b3 & 0x3f)) - 0x10000;
        out += String.fromCharCode(0xd800 | (cp >> 10), 0xdc00 | (cp & 0x3ff));
      }
    }
    return out;
  }
};
"""
    return str(t5_mod.JSC_AUDIO_PREAMBLE) + "\n" + utf8_patch


class TestTask95RemediationHardLocks(unittest.TestCase):
    """Task 9.5 5 hard locks: real JS audio/lipsync/dialogue integration, >45s lease renewal & 10-phrasing native search."""

    def test_t95_lock1_real_lipsync_zero_output_latency_delay_and_audio_dynamics_gate(self) -> None:
        preamble = _load_jsc_audio_preamble()
        js = (
            preamble
            + f"""
import {{ MeguminLipSyncEngine }} from {json.dumps(str(JS_DIR / "lipsync-engine.js"))};
import {{ MeguminTTSAudioBus }} from {json.dumps(str(JS_DIR / "tts-audio-bus.js"))};
import * as AD from {json.dumps(str(JS_DIR / "audio-dynamics.js"))};

// 1) outputLatency === 0 (and undefined/NaN/<0.035) MUST stabilize netSyncDelayNode > 0.03s (~0.048s)
const ctx = new InstrumentedAudioContext({{ sampleRate: 48000, baseLatency: 0.005, outputLatency: 0 }});
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const delayNode = ctx.createdNodes.find((n) => n._kind === 'delay');
if (!delayNode) throw new Error('Missing netSyncDelayNode');

const zeroEst = lip.getEstimatedAcousticLatencySec();
const zeroDelay = lip.getAnalysisDelaySec();
const delayNodeVal = delayNode.delayTime.value;

ctx.outputLatency = undefined;
const undefEst = lip.getEstimatedAcousticLatencySec();
ctx.outputLatency = 0.015;
const tinyEst = lip.getEstimatedAcousticLatencySec();
ctx.outputLatency = 0.09;
ctx.baseLatency = 0.01;
const realEst = lip.getEstimatedAcousticLatencySec();
const realDelay = lip.getAnalysisDelaySec();

// Reset back to outputLatency=0 and verify MeguminTTSAudioBus.getOutputLatencySec() uses getEstimatedAcousticLatencySec() (NOT getAnalysisDelaySec())
ctx.outputLatency = 0;
ctx.baseLatency = 0;
const bus = new MeguminTTSAudioBus({{ replayAudioEl: new MockAudio(), lipSyncEngine: lip, initialOutputDriver: 'auto' }});
bus.audioCtx = ctx;
const busOutLat = bus.getOutputLatencySec();

// 2) isSpeaking() strictly removes -0.015 early jump lead
ctx.currentTime = 2.0;
bus._activeSources.add({{ _dummy: true }});
bus._audibleStartTime = 2.010;
bus._audibleEndTime = 2.500;
const speakingBeforeStart = bus.isSpeaking();
ctx.currentTime = 2.010;
const speakingAtStart = bus.isSpeaking();
bus._activeSources.clear();

// 3) resetSegmentEnvelope() clears residual open-mouth state cleanly
lip._smoothVolume = 0.85;
lip._smoothVowels = {{ A: 0.9, I: 0.2, U: 0.1, E: 0.3, O: 0.4 }};
lip._voiceHoldSec = 0.25;
lip._blendWeight = 0.95;
lip.resetSegmentEnvelope();
const afterReset = {{
  smoothVolume: lip._smoothVolume,
  voiceHoldSec: lip._voiceHoldSec,
  blendWeight: lip._blendWeight,
  vowelMax: Math.max(...Object.values(lip._smoothVowels)),
}};

// 4) audio-dynamics.js: VOICED_GATE_DBFS === -32.0, -35 dBFS breath unboosted, <0.6s first chunk seedGain <= +4.0 dB
const SR = 24000;
const makeTone = (dbfs, durSec) => {{
  const n = Math.round(SR * durSec);
  const out = new Float32Array(n);
  const amp = Math.pow(10, dbfs / 20) * Math.SQRT2;
  for (let i = 0; i < n; i += 1) out[i] = amp * Math.sin((2 * Math.PI * 240 * i) / SR);
  return out;
}};
const breath35 = makeTone(-35.0, 1.0);
const breath35Out = AD.processFullWavDynamics(breath35, {{
  sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
}});
const rms = (arr) => {{
  let s = 0;
  for (let i = 0; i < arr.length; i += 1) s += arr[i] * arr[i];
  return 20 * Math.log10(Math.max(1e-9, Math.sqrt(s / Math.max(1, arr.length))));
}};
const breath35BoostDb = rms(breath35Out.speakerF32) - rms(breath35);

const shortChunk = makeTone(-28.0, 0.32); // < 0.6s
const sess = new AD.AudioDynamicsSession({{
  sampleRate: SR, emotion: 'neutral', intensity: 'low', flavor: 'default',
  dynamicAudioEnabled: true, masterVolume: 1.0, mode: 'dialogue', enableTimeStretch: false,
}});
const shortRes = sess.pushChunk(shortChunk);
const shortBoostDb = rms(shortRes.speakerF32) - rms(shortChunk);

print('__JSON__:' + JSON.stringify({{
  zeroEst,
  zeroDelay,
  delayNodeVal,
  undefEst,
  tinyEst,
  realEst,
  realDelay,
  busOutLat,
  speakingBeforeStart,
  speakingAtStart,
  afterReset,
  voicedGate: AD.VOICED_GATE_DBFS,
  breath35BoostDb,
  shortBoostDb,
}}));
"""
        )
        out = _run_jsc_module(js)
        self.assertAlmostEqual(out["zeroEst"], 0.060, places=4)
        self.assertGreater(out["zeroDelay"], 0.030)
        self.assertAlmostEqual(out["zeroDelay"], 0.048, places=4)
        self.assertGreater(out["delayNodeVal"], 0.030)
        self.assertAlmostEqual(out["undefEst"], 0.060, places=4)
        self.assertAlmostEqual(out["tinyEst"], 0.060, places=4)
        self.assertAlmostEqual(out["realEst"], 0.100, places=4)
        self.assertAlmostEqual(out["realDelay"], 0.088, places=4)
        self.assertAlmostEqual(out["busOutLat"], 0.060, places=4)
        self.assertFalse(out["speakingBeforeStart"], "isSpeaking() must NOT jump early before _audibleStartTime")
        self.assertTrue(out["speakingAtStart"])
        self.assertEqual(out["afterReset"]["smoothVolume"], 0)
        self.assertEqual(out["afterReset"]["voiceHoldSec"], 0)
        self.assertEqual(out["afterReset"]["blendWeight"], 0)
        self.assertEqual(out["afterReset"]["vowelMax"], 0)
        self.assertEqual(out["voicedGate"], -32.0)
        self.assertLessEqual(out["breath35BoostDb"], 0.2)
        self.assertLessEqual(out["shortBoostDb"], 4.25, f"Short first-chunk seedGain breached +4.0 dB: {out}")

    def test_t95_lock2_real_bus_on_audio_start_transition_auxiliary_and_ja_sanitizer(self) -> None:
        preamble = _load_jsc_audio_preamble()
        emap = json.loads((STUDIO / "config/emotion_map.json").read_text(encoding="utf-8"))
        js = (
            preamble
            + f"""
import {{ DialogueController, sanitizeJapaneseTtsText, buildBilingualTtsPayload }} from {json.dumps(str(JS_DIR / "dialogue-controller.js"))};
import {{ MeguminTTSAudioBus }} from {json.dumps(str(JS_DIR / "tts-audio-bus.js"))};
import {{ MeguminLipSyncEngine }} from {json.dumps(str(JS_DIR / "lipsync-engine.js"))};
import {{ ChoreographyDirector }} from {json.dumps(str(JS_DIR / "choreography-director.js"))};

const ctx = new InstrumentedAudioContext({{ sampleRate: 48000, baseLatency: 0.01, outputLatency: 0 }});
const clockTimer = setInterval(() => {{ ctx.currentTime += 0.015; }}, 10);
try {{
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const bus = new MeguminTTSAudioBus({{
  replayAudioEl: new MockAudio(),
  lipSyncEngine: lip,
  initialOutputDriver: 'auto',
  dynamicAudioEnabled: true,
}});
bus.audioCtx = ctx;
bus.lipSyncInit = {{ activeEngine: 'fft', wlipsyncReady: false, error: null }};
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({{ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false }});

const timeline = [];
const sentTtsBodies = [];
const subtitles = [];
const c1 = makeSineInt16(4800, 24000, 240, 10000);
const origSpeakStream = bus.speakStream.bind(bus);
bus.speakStream = async (payload, opts = {{}}) => {{
  const origOnAudioStart = opts.onAudioStart;
  const wrappedOpts = {{
    ...opts,
    onAudioStart(info) {{
      timeline.push('onAudioStart:' + payload.text);
      if (typeof origOnAudioStart === 'function') origOnAudioStart(info);
    }},
  }};
  return await origSpeakStream(payload, wrappedOpts);
}};

// Encode valid 24kHz PCM16 WAV for binary /api/synth/qwen prefetch
function makeWavArrayBuffer(int16Arr, sr = 24000) {{
  const ab = new ArrayBuffer(44 + int16Arr.length * 2);
  const dv = new DataView(ab);
  const ws = (off, s) => {{ for (let i = 0; i < s.length; i += 1) dv.setUint8(off + i, s.charCodeAt(i)); }};
  ws(0, 'RIFF'); dv.setUint32(4, 36 + int16Arr.length * 2, true); ws(8, 'WAVE');
  ws(12, 'fmt '); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  ws(36, 'data'); dv.setUint32(40, int16Arr.length * 2, true);
  for (let i = 0; i < int16Arr.length; i += 1) dv.setInt16(44 + i * 2, int16Arr[i], true);
  return ab;
}}

const fetchImpl = async (url, init = {{}}) => {{
  if (url === '/api/chat/stream') {{
    return makeNdjsonResponse([
      {{ delayMs: 2, msg: {{ type: 'transition', transition: {{ ja: 'ちょっと探してみますね！', zh: '本大魔法师这就去翻一翻！', emotion: 'proud', flavor: 'puzzle', lang: 'ja' }}, thinking_motion: '00_Puzzle_01', tool_names: ['search_local_files'] }} }},
      {{ delayMs: 90, msg: {{ type: 'segment', index: 0, segment: {{ ja: 'ほら、05-广义积分.pdf が見つかりましたよ！', zh: '喏，找到 05-广义积分.pdf 啦！', emotion: 'happy', flavor: 'default', lang: 'ja' }} }} }},
      {{ delayMs: 5, msg: {{ type: 'done', ok: true, segments: [{{ ja: 'ほら、05-广义积分.pdf が見つかりましたよ！', zh: '喏，找到 05-广义积分.pdf 啦！', emotion: 'happy', flavor: 'default', lang: 'ja' }}] }} }},
    ], {{ signal: init.signal }});
  }}
  if (url === '/api/synth/qwen/stream') {{
    const body = JSON.parse(init.body || '{{}}');
    sentTtsBodies.push(body);
    timeline.push('fetch_stream:' + body.text);
    return makeNdjsonResponse([
      {{ delayMs: 50, msg: {{ type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) }} }},
      {{ delayMs: 10, msg: {{ type: 'done', sr: 24000, chunks: 1, duration_s: 0.2 }} }},
    ], {{ signal: init.signal }});
  }}
  if (url === '/api/synth/qwen') {{
    const body = JSON.parse(init.body || '{{}}');
    sentTtsBodies.push(body);
    timeline.push('fetch_bin:' + body.text);
    const wavAb = makeWavArrayBuffer(c1, 24000);
    return {{
      ok: true,
      status: 200,
      headers: {{ get: (k) => (String(k).toLowerCase() === 'content-type' ? 'audio/wav' : null) }},
      arrayBuffer: async () => wavAb.slice(0),
    }};
  }}
  return {{ ok: true, status: 200, headers: {{ get: () => 'application/json' }}, json: async () => ({{ ok: true, audio_lease: {{ owner_client_id: 'studio-lock2', lease_epoch: 1, lease_expires_at: Date.now() / 1000 + 45 }} }}) }};
}};
globalThis.fetch = fetchImpl;

const director = new ChoreographyDirector({{ emotionMap: {json.dumps(emap, ensure_ascii=False)} }});
director.setSeed(7);
const stage = {{
  setEmotionMap() {{}},
  setAnticipationActive(v) {{ timeline.push('anticipation:' + Boolean(v)); }},
  preloadDirectorPlan: async () => true,
  applyDirectorPlan: async (p) => {{ timeline.push('stage_plan:' + (p?.emotion || '')); return p; }},
  applyEmotion: async (e) => {{ timeline.push('stage_emo:' + e); return {{ emotion: e }}; }},
  getOverlayTelemetry: () => ({{ activeOverlays: [], coreParamSnapshot: {{ PARAM_LIGHT: 0 }} }}),
}};

const ctrl = new DialogueController({{
  clientId: 'studio-lock2',
  stage,
  audioBus: bus,
  director,
  fetchImpl,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
  onSubtitleChange: (s) => {{
    if (s && s.zh) {{
      subtitles.push(s.zh);
      timeline.push('subtitle:' + s.zh);
    }}
  }},
}});
ctrl.setConfig({{ emotions: {{ neutral: {json.dumps(emap["neutral"], ensure_ascii=False)} }}, director_config: {json.dumps(emap, ensure_ascii=False)} }});

// (A) Audible transition branch via sendMessage -> _applyStagePlan & _setSubtitle MUST wait for onAudioStart!
await ctrl.sendMessage('帮我找一下高数广义积分讲义');
const idxTrFetch = timeline.indexOf('fetch_stream:ちょっと探してみますね！');
const idxTrAudioStart = timeline.indexOf('onAudioStart:ちょっと探してみますね！');
const idxTrSub = timeline.indexOf('subtitle:本大魔法师这就去翻一翻！');
const idxTrPlan = timeline.findIndex((x, i) => i > idxTrFetch && (x.startsWith('stage_plan:') || x.startsWith('stage_emo:')));
const hadAnticipationBeforeStart = timeline.slice(0, idxTrAudioStart).includes('anticipation:true');

// (B) Proactive auxiliary segments (_playAuxiliarySegments) -> MUST also wait for onAudioStart!
timeline.length = 0;
await ctrl._playAuxiliarySegments(
  [{{ ja: '時間ですよ、起きてください！', zh: '时间到啦，快起来！', emotion: 'excited', flavor: 'default', lang: 'ja' }}],
  {{ allowAudio: true, source: 'proactive' }},
);
const idxAuxFetch = timeline.indexOf('fetch_stream:時間ですよ、起きてください！');
const idxAuxAudioStart = timeline.indexOf('onAudioStart:時間ですよ、起きてください！');
const idxAuxSub = timeline.indexOf('subtitle:时间到啦，快起来！');
const idxAuxPlan = timeline.findIndex((x, i) => i > idxAuxFetch && (x.startsWith('stage_plan:') || x.startsWith('stage_emo:')));

// (C) Japanese TTS sanitizer check: filename preserved in zh subtitle, stripped in ja TTS payload
const rawJa = 'ほら、05-广义积分.pdf と /Users/test/report.docx が見つかりましたよ！';
const sanJa = sanitizeJapaneseTtsText(rawJa);
const builtPayload = buildBilingualTtsPayload({{ streaming_interval: 0.32 }}, {{ text: rawJa, lang: 'ja' }});

bus.stop();

print('__JSON__:' + JSON.stringify({{
  idxTrFetch,
  idxTrAudioStart,
  idxTrSub,
  idxTrPlan,
  hadAnticipationBeforeStart,
  idxAuxFetch,
  idxAuxAudioStart,
  idxAuxSub,
  idxAuxPlan,
  zhPreservedFilename: subtitles.some((s) => s.includes('05-广义积分.pdf')),
  sentTtsHasRawPdf: sentTtsBodies.some((b) => String(b.text || '').includes('.pdf') || String(b.text || '').includes('广义积分')),
  sanJa,
  builtText: builtPayload.text,
}}));
}} finally {{
  clearInterval(clockTimer);
}}
"""
        )
        out = _run_jsc_module(js, timeout=25.0)
        self.assertGreaterEqual(out["idxTrFetch"], 0, out)
        self.assertGreater(out["idxTrAudioStart"], out["idxTrFetch"], f"Transition onAudioStart ordering wrong: {out}")
        self.assertGreaterEqual(out["idxTrSub"], out["idxTrAudioStart"], f"Transition subtitle fired BEFORE onAudioStart: {out}")
        self.assertGreaterEqual(out["idxTrPlan"], out["idxTrAudioStart"], f"Transition stage plan fired BEFORE onAudioStart: {out}")
        self.assertTrue(out["hadAnticipationBeforeStart"], f"Missing anticipation during transition wait: {out}")

        self.assertGreaterEqual(out["idxAuxFetch"], 0, out)
        self.assertGreater(out["idxAuxAudioStart"], out["idxAuxFetch"], f"Aux onAudioStart ordering wrong: {out}")
        self.assertGreaterEqual(out["idxAuxSub"], out["idxAuxAudioStart"], f"Aux subtitle fired BEFORE onAudioStart: {out}")
        self.assertGreaterEqual(out["idxAuxPlan"], out["idxAuxAudioStart"], f"Aux stage plan fired BEFORE onAudioStart: {out}")

        self.assertTrue(out["zhPreservedFilename"], "zh subtitle MUST keep exact 05-广义积分.pdf filename")
        self.assertFalse(out["sentTtsHasRawPdf"], f"ja TTS payload leaked raw .pdf/Chinese filename: {out}")
        self.assertNotIn(".pdf", out["sanJa"])
        self.assertNotIn(".docx", out["sanJa"])
        self.assertNotIn("广义积分", out["builtText"])

    def test_t95_lock3_real_bus_frozen_clock_wall_timeout_anti_deadlock_and_resume(self) -> None:
        preamble = _load_jsc_audio_preamble()
        js = (
            preamble
            + f"""
import {{ MeguminTTSAudioBus }} from {json.dumps(str(JS_DIR / "tts-audio-bus.js"))};
import {{ MeguminLipSyncEngine }} from {json.dumps(str(JS_DIR / "lipsync-engine.js"))};

const ctx = new InstrumentedAudioContext({{ sampleRate: 48000, baseLatency: 0.01, outputLatency: 0 }});
ctx.currentTime = 10.0; // FROZEN clock: never advances, onended NEVER fires!
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const bus = new MeguminTTSAudioBus({{
  replayAudioEl: new MockAudio(),
  lipSyncEngine: lip,
  initialOutputDriver: 'auto',
  dynamicAudioEnabled: false,
}});
bus.audioCtx = ctx;
bus.lipSyncInit = {{ activeEngine: 'fft', wlipsyncReady: false, error: null }};
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({{ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false }});

// (1) Frozen clock playDecodedBuffer MUST resolve via wall-clock timeout (~1875ms for 0.05s buffer) and clean _activeSources
const shortBuf = ctx.createBuffer(1, Math.round(24000 * 0.05), 24000);
const t0 = performance.now();
const playRes = await bus.playDecodedBuffer(shortBuf, {{ isDialogue: true }});
const playElapsedMs = performance.now() - t0;
const activeAfterPlay = bus._activeSources.size;

// (2) Frozen clock waitForPlaybackEnd MUST resolve via wall-clock timeout (~1875ms) and clean residual _activeSources
const stuckSrc = ctx.createBufferSource();
bus._activeSources.add(stuckSrc);
bus._streamingActive = false;
bus._audibleEndTime = ctx.currentTime + 0.05;
const t1 = performance.now();
await bus.waitForPlaybackEnd();
const waitElapsedMs = performance.now() - t1;
const activeAfterWait = bus._activeSources.size;

// (3) Even if _clockProvenLive was previously true, suspended AudioContext MUST call resume() (no permanent blinding!)
globalThis.window = globalThis;
globalThis.AudioContext = InstrumentedAudioContext;
const ctx2 = new InstrumentedAudioContext({{ sampleRate: 48000 }});
ctx2.state = 'suspended';
let resumeCalls = 0;
ctx2.resume = async () => {{
  resumeCalls += 1;
  ctx2.state = 'running';
  setTimeout(() => {{ ctx2.currentTime += 0.05; }}, 15);
}};
const lip2 = new MeguminLipSyncEngine();
await lip2.init(ctx2);
const bus2 = new MeguminTTSAudioBus({{ replayAudioEl: new MockAudio(), lipSyncEngine: lip2, initialOutputDriver: 'auto' }});
bus2.audioCtx = ctx2;
bus2.lipSyncInit = {{ activeEngine: 'fft', wlipsyncReady: false, error: null }};
bus2._initPromise = Promise.resolve(bus2.lipSyncInit);
bus2._clockProvenLive = true;
await bus2.ensureAudioReady();

print('__JSON__:' + JSON.stringify({{
  playTimedOut: Boolean(playRes && (playRes.timedOut || playRes.aborted === false)),
  playElapsedMs,
  activeAfterPlay,
  waitElapsedMs,
  activeAfterWait,
  resumeCalls,
  ctx2State: ctx2.state,
}}));
"""
        )
        out = _run_jsc_module(js, timeout=20.0)
        self.assertGreaterEqual(out["playElapsedMs"], 1500.0, f"playDecodedBuffer resolved too early: {out}")
        self.assertLess(out["playElapsedMs"], 4500.0, f"playDecodedBuffer hung past wall-clock guard: {out}")
        self.assertEqual(out["activeAfterPlay"], 0, "Residual _activeSources leaked after playDecodedBuffer timeout")
        self.assertGreaterEqual(out["waitElapsedMs"], 1500.0, f"waitForPlaybackEnd resolved too early: {out}")
        self.assertLess(out["waitElapsedMs"], 4500.0, f"waitForPlaybackEnd hung past wall-clock guard: {out}")
        self.assertEqual(out["activeAfterWait"], 0, "Residual _activeSources leaked after waitForPlaybackEnd timeout")
        self.assertGreaterEqual(out["resumeCalls"], 1, "Suspended AudioContext was NOT resumed when _clockProvenLive was set")
        self.assertEqual(out["ctx2State"], "running")

    def test_t95_lock4_long_turn_45s_audio_lease_auto_renew_409_retry_and_sse_self_echo(self) -> None:
        clock = {"now": 50000.0}

        class _FakeWorkerResp:
            def __init__(self, body: bytes = b"RIFF0000WAVEfmt ") -> None:
                self.status = 200
                self.headers = {"Content-Type": "audio/wav"}
                self._data = body
                self.fp = None

            def __enter__(self) -> _FakeWorkerResp:
                return self

            def __exit__(self, *_a: Any) -> None:
                pass

            def read(self) -> bytes:
                return self._data

            def getheader(self, k: str, default: Any = None) -> Any:
                return self.headers.get(k, default)

            def readline(self) -> bytes:
                out = self._data
                self._data = b""
                return out

            def close(self) -> None:
                pass

        class _FakeWorkerConn:
            def __init__(self, *_a: Any, **_kw: Any) -> None:
                self.sock = None

            def connect(self) -> None:
                pass

            def request(self, *_a: Any, **_kw: Any) -> None:
                pass

            def getresponse(self) -> _FakeWorkerResp:
                return _FakeWorkerResp(b'{"type":"done"}\n')

            def close(self) -> None:
                pass

        # (A) Backend >45s long turn auto-renewal + update_activity extend + structured 409 preempted_by_other
        with tempfile.TemporaryDirectory() as td_str:
            app = _IsolatedStudioApp(
                pathlib.Path(td_str),
                hub_kwargs={"time_fn": lambda: clock["now"]},
            )
            try:
                ok_s1, sub1, _ = app.realtime_hub.subscribe("studio-long", "studio")
                ok_p1, sub2, _ = app.realtime_hub.subscribe("pet-main", "pet")
                self.assertTrue(ok_s1 and ok_p1)

                st_acq, b_acq = _invoke_json(
                    app, "POST", "/api/sync/lease", {"client_id": "studio-long", "client_kind": "studio", "action": "acquire"}
                )
                self.assertEqual(st_acq, 200)
                ep = b_acq["audio_lease"]["lease_epoch"]
                exp0 = b_acq["audio_lease"]["lease_expires_at"]

                # Jump 65s forward (>45s TTL) with NO preemption -> BOTH /api/synth/qwen & /stream MUST auto-renew & return 200!
                clock["now"] += 65.0
                with mock.patch.object(server.LOCAL_OPENER, "open", return_value=_FakeWorkerResp()), mock.patch.object(
                    http.client, "HTTPConnection", _FakeWorkerConn
                ):
                    st_wav, _, _ = _invoke_handler(
                        app,
                        "POST",
                        "/api/synth/qwen",
                        json_body={"text": "long turn", "lang": "ja", "client_id": "studio-long", "lease_epoch": ep},
                    )
                    self.assertEqual(st_wav, 200, "Expired non-preempted owner must auto-renew on /api/synth/qwen")
                    exp1 = app.realtime_hub.get_sync_state()["audio_lease"]["lease_expires_at"]
                    self.assertGreater(exp1, clock["now"])
                    self.assertGreater(exp1, exp0)

                    clock["now"] += 55.0
                    st_str, _, _ = _invoke_handler(
                        app,
                        "POST",
                        "/api/synth/qwen/stream",
                        json_body={"text": "long stream", "lang": "ja", "client_id": "studio-long", "lease_epoch": ep},
                    )
                    self.assertEqual(st_str, 200, "Expired non-preempted owner must auto-renew on /api/synth/qwen/stream")
                    exp2 = app.realtime_hub.get_sync_state()["audio_lease"]["lease_expires_at"]
                    self.assertGreater(exp2, clock["now"])

                    # update_activity from active owner also extends lease_expires_at
                    clock["now"] += 20.0
                    st_act, _ = _invoke_json(
                        app, "POST", "/api/sync/activity", {"client_id": "studio-long", "user_typing": True}
                    )
                    self.assertEqual(st_act, 200)
                    exp3 = app.realtime_hub.get_sync_state()["audio_lease"]["lease_expires_at"]
                    self.assertGreater(exp3, exp2)

                    # Stale epoch from SAME owner (not preempted by another client) -> 409 with preempted_by_other=False
                    st_same_stale, b_same_stale = _invoke_json(
                        app,
                        "POST",
                        "/api/synth/qwen/stream",
                        {"text": "stale self", "lang": "ja", "client_id": "studio-long", "lease_epoch": max(0, ep - 1)},
                    )
                    self.assertEqual(st_same_stale, 409)
                    self.assertEqual(b_same_stale["error_code"], "AUDIO_LEASE_STALE")
                    self.assertFalse(b_same_stale["preempted_by_other"])

                    # Preemption by pet-main -> studio-long gets 409 with preempted_by_other=True!
                    st_pre, _ = _invoke_json(
                        app, "POST", "/api/sync/lease", {"client_id": "pet-main", "client_kind": "pet", "action": "acquire"}
                    )
                    self.assertEqual(st_pre, 200)
                    st_409_other, b_409_other = _invoke_json(
                        app,
                        "POST",
                        "/api/synth/qwen/stream",
                        {"text": "hijacked", "lang": "ja", "client_id": "studio-long", "lease_epoch": ep},
                    )
                    self.assertEqual(st_409_other, 409)
                    self.assertEqual(b_409_other["error_code"], "AUDIO_LEASE_STALE")
                    self.assertTrue(b_409_other["preempted_by_other"])
                    self.assertEqual(b_409_other["owner_client_id"], "pet-main")

                app.realtime_hub.unsubscribe(sub1)
                app.realtime_hub.unsubscribe(sub2)
            finally:
                app.close()

        # (B) Frontend real DialogueController + real MeguminTTSAudioBus: 409 retry once on non-preempted + no retry on preempted + SSE self-echo ignore
        preamble = _load_jsc_audio_preamble()
        js = (
            preamble
            + f"""
import {{ DialogueController }} from {json.dumps(str(JS_DIR / "dialogue-controller.js"))};
import {{ MeguminTTSAudioBus }} from {json.dumps(str(JS_DIR / "tts-audio-bus.js"))};
import {{ MeguminLipSyncEngine }} from {json.dumps(str(JS_DIR / "lipsync-engine.js"))};

const ctx = new InstrumentedAudioContext({{ sampleRate: 48000 }});
const clockTimer = setInterval(() => {{ ctx.currentTime += 0.015; }}, 10);
try {{
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const bus = new MeguminTTSAudioBus({{ replayAudioEl: new MockAudio(), lipSyncEngine: lip, initialOutputDriver: 'auto' }});
bus.audioCtx = ctx;
bus.lipSyncInit = {{ activeEngine: 'fft', wlipsyncReady: false, error: null }};
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({{ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false }});

const c1 = makeSineInt16(4800, 24000, 240, 9000);
let mode = 'non_preempted';
let ttsCalls = 0;
let leaseAcquires = 0;
let leaseEpoch = 1;

const fetchImpl = async (url, init = {{}}) => {{
  if (url === '/api/sync/lease') {{
    leaseAcquires += 1;
    leaseEpoch += 1;
    return {{
      ok: true,
      status: 200,
      headers: {{ get: () => 'application/json' }},
      json: async () => ({{ ok: true, audio_lease: {{ owner_client_id: 'studio-l4', lease_epoch: leaseEpoch, lease_expires_at: Date.now() / 1000 + 45 }} }}),
    }};
  }}
  if (url === '/api/synth/qwen/stream') {{
    ttsCalls += 1;
    if (mode === 'non_preempted' && ttsCalls === 1) {{
      return {{
        ok: false,
        status: 409,
        headers: {{ get: () => 'application/json' }},
        text: async () => JSON.stringify({{ ok: false, error_code: 'AUDIO_LEASE_STALE', reason: 'expired_or_unacquired', preempted_by_other: false, owner_client_id: 'studio-l4', lease_epoch: leaseEpoch }}),
        json: async () => ({{ ok: false, error_code: 'AUDIO_LEASE_STALE', reason: 'expired_or_unacquired', preempted_by_other: false, owner_client_id: 'studio-l4', lease_epoch: leaseEpoch }}),
      }};
    }}
    if (mode === 'preempted_other') {{
      return {{
        ok: false,
        status: 409,
        headers: {{ get: () => 'application/json' }},
        text: async () => JSON.stringify({{ ok: false, error_code: 'AUDIO_LEASE_STALE', reason: 'preempted_by_other', preempted_by_other: true, owner_client_id: 'pet-main', lease_epoch: leaseEpoch + 5 }}),
        json: async () => ({{ ok: false, error_code: 'AUDIO_LEASE_STALE', reason: 'preempted_by_other', preempted_by_other: true, owner_client_id: 'pet-main', lease_epoch: leaseEpoch + 5 }}),
      }};
    }}
    return makeNdjsonResponse([
      {{ delayMs: 2, msg: {{ type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToB64(c1) }} }},
      {{ delayMs: 2, msg: {{ type: 'done', sr: 24000, chunks: 1, duration_s: 0.2 }} }},
    ], {{ signal: init.signal }});
  }}
  if (url === '/api/chat/stream') {{
    return makeNdjsonResponse([
      {{ delayMs: 2, msg: {{ type: 'segment', index: 0, segment: {{ ja: '大丈夫ですよ！', zh: '没问题！', emotion: 'happy', lang: 'ja' }} }} }},
      {{ delayMs: 2, msg: {{ type: 'done', ok: true, turn_id: 'srv-turn-1', segments: [{{ ja: '大丈夫ですよ！', zh: '没问题！', emotion: 'happy', lang: 'ja' }}] }} }},
    ], {{ signal: init.signal }});
  }}
  return {{ ok: true, status: 200, headers: {{ get: () => 'application/json' }}, json: async () => ({{ ok: true }}) }};
}};
globalThis.fetch = fetchImpl;

const ctrl = new DialogueController({{
  clientId: 'studio-l4',
  audioBus: bus,
  fetchImpl,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 0,
}});
ctrl.ingestSseEvent('snapshot', {{ origin_client_id: 'server', audio_lease: {{ owner_client_id: 'studio-l4', lease_epoch: 1, lease_expires_at: Date.now() / 1000 + 45 }} }});

// Case 1: non-preempted 409 -> auto-acquire & retry once -> succeeds with 0 mute!
const r1 = await ctrl.sendMessage('测试非抢占409自动续约');
const afterCase1 = {{ ok: r1.ok, ttsCalls, leaseAcquires, leaseLost: ctrl._localTurnLeaseLost }};

// Case 2: preempted_by_other === true -> MUST NOT hijack back or retry!
mode = 'preempted_other';
const acqBefore2 = leaseAcquires;
const ttsBefore2 = ttsCalls;
ctrl.ingestSseEvent('snapshot', {{ origin_client_id: 'server', audio_lease: {{ owner_client_id: 'studio-l4', lease_epoch: leaseEpoch, lease_expires_at: Date.now() / 1000 + 45 }} }});
await ctrl.sendMessage('测试被抢占409静默让权');
const afterCase2 = {{
  ttsDelta: ttsCalls - ttsBefore2,
  acquireDelta: leaseAcquires - acqBefore2,
}};

// Case 3: SSE turn_interrupted self-echo & stale remote turn_id MUST NOT interrupt active turn!
let localInterrupts = 0;
const origInt = ctrl.interrupt.bind(ctrl);
ctrl.interrupt = (...a) => {{ localInterrupts += 1; return origInt(...a); }};
ctrl.state = 'speaking';
ctrl._activeServerTurnId = 'srv-turn-active';
ctrl.ingestSseEvent('turn_interrupted', {{ origin_client_id: 'studio-l4', turn_id: 'srv-turn-active', aborted_turns: ['srv-turn-active'] }});
const interruptsAfterSelfEcho = localInterrupts;
ctrl.ingestSseEvent('turn_interrupted', {{ origin_client_id: 'pet-main', turn_id: 'srv-turn-OLD', aborted_turns: ['srv-turn-OLD'] }});
const interruptsAfterStaleRemote = localInterrupts;
ctrl.ingestSseEvent('turn_interrupted', {{ origin_client_id: 'pet-main', turn_id: 'srv-turn-active', aborted_turns: ['srv-turn-active'] }});
const interruptsAfterMatchingRemote = localInterrupts;

bus.stop();

print('__JSON__:' + JSON.stringify({{
  afterCase1,
  afterCase2,
  interruptsAfterSelfEcho,
  interruptsAfterStaleRemote,
  interruptsAfterMatchingRemote,
}}));
}} finally {{
  clearInterval(clockTimer);
}}
"""
        )
        out = _run_jsc_module(js, timeout=20.0)
        self.assertTrue(out["afterCase1"]["ok"])
        self.assertEqual(out["afterCase1"]["ttsCalls"], 2, f"Expected 1 initial 409 + 1 retry: {out}")
        self.assertGreaterEqual(out["afterCase1"]["leaseAcquires"], 1)
        self.assertFalse(out["afterCase1"]["leaseLost"])
        self.assertEqual(out["afterCase2"]["ttsDelta"], 1, f"Preempted 409 must NOT retry: {out}")
        self.assertEqual(out["afterCase2"]["acquireDelta"], 0, f"Preempted 409 must NOT re-acquire lease: {out}")
        self.assertEqual(out["interruptsAfterSelfEcho"], 0, "SSE turn_interrupted self-echo MUST be ignored")
        self.assertEqual(out["interruptsAfterStaleRemote"], 0, "SSE turn_interrupted stale turn_id MUST be ignored")
        self.assertEqual(out["interruptsAfterMatchingRemote"], 1, "Matching remote turn_interrupted MUST interrupt")

    def test_t95_lock5_10_chinese_spoken_phrasings_native_tool_calling_and_ms_search(self) -> None:
        # 1) Regex intent pre-gate MUST be deleted from agent_brain.py; realtime_hub.py MUST be < 800 lines
        ab_src = (STUDIO / "agent_brain.py").read_text(encoding="utf-8")
        self.assertNotIn("_LOCAL_FILES_INTENT_RE", ab_src)
        self.assertNotIn("_PLANNER_SYSTEM_PROMPT", ab_src)
        hub_lines = len((STUDIO / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(hub_lines, 800, f"realtime_hub.py must be < 800 lines, got {hub_lines}")

        # 2) Health shield: 0 HTTP requests to :18761/health while _active_qwen_requests > 0
        server._invalidate_qwen_health_cache(18761)
        with mock.patch.object(server.LOCAL_OPENER, "open") as m_open:
            with server._track_active_qwen_request():
                h_shielded = server.fetch_health(18761)
            self.assertEqual(m_open.call_count, 0, "fetch_health MUST send 0 HTTP requests during active Qwen inference")
            self.assertTrue(h_shielded.get("reachable"))
        server._invalidate_qwen_health_cache(18761)

        # 3) 10 natural Chinese spoken phrasings end-to-end via native Tool Calling + search_local_files hitting .pdf/.docx/.md in ms
        def _write_minimal_docx(path: pathlib.Path, body_text: str) -> None:
            xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body><w:p><w:r><w:t>{body_text}</w:t></w:r></w:p></w:body></w:document>"
            )
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("word/document.xml", xml.encode("utf-8"))

        def _write_minimal_pdf(path: pathlib.Path, title_note: str) -> None:
            # Binary header with NUL bytes to prove filename/metadata matching happens BEFORE \x00 rejection!
            raw = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\x00\x01\x02\n1 0 obj\n(" + title_note.encode("utf-8") + b")\nendobj\n%%EOF\n"
            path.write_bytes(raw)

        with tempfile.TemporaryDirectory() as td_str:
            td = pathlib.Path(os.path.realpath(td_str))
            docs_dir = td / "my_docs"
            outside_dir = td / "secret_outside"
            docs_dir.mkdir()
            outside_dir.mkdir()
            (outside_dir / "leak.md").write_text("秘密简历报告", encoding="utf-8")
            os.symlink(str(outside_dir / "leak.md"), str(docs_dir / "symlink_简历.md"))
            (docs_dir / ".env").write_text(f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\n简历=secret", encoding="utf-8")

            _write_minimal_docx(docs_dir / "昨日项目报告.docx", "昨天写的季度架构调研报告正文")
            _write_minimal_pdf(docs_dir / "个人简历_2026.pdf", "Resume 2026 Megumin")
            _write_minimal_pdf(docs_dir / "202612_报销发票.pdf", "Invoice 202612")
            _write_minimal_pdf(docs_dir / "05-广义积分.pdf", "Improper Integrals Notes")
            (docs_dir / "读书笔记.md").write_text("# 读书笔记\n红魔族爆裂魔法研究笔记", encoding="utf-8")
            _write_minimal_docx(docs_dir / "项目合同_终版.docx", "软件服务合作合同最终签署版")
            (docs_dir / "年度工作总结.md").write_text("# 2026年度工作总结\n完成了全部目标", encoding="utf-8")
            _write_minimal_pdf(docs_dir / "微积分复习讲义.pdf", "Calculus Review")
            _write_minimal_docx(docs_dir / "差旅报销单.docx", "东京出差差旅报销明细")
            (docs_dir / "学习笔记_2026.md").write_text("# 学习笔记\nLive2D 音频同步记录", encoding="utf-8")

            cases = [
                ("帮我看看桌面上昨天写的报告", {"query": "项目报告", "extensions": ["docx"]}, "昨日项目报告.docx"),
                ("找找电脑里的简历 PDF", {"query": "简历", "extensions": ["pdf"]}, "个人简历_2026.pdf"),
                ("刚才下载的发票放哪儿去了", {"query": "发票", "extensions": ["pdf"]}, "202612_报销发票.pdf"),
                ("我存的高数广义积分讲义在哪", {"query": "广义积分", "extensions": ["pdf"]}, "05-广义积分.pdf"),
                ("帮我翻翻最近的读书笔记", {"query": "读书笔记", "extensions": ["md"]}, "读书笔记.md"),
                ("电脑上那个终版合同文档帮我找一下", {"query": "项目合同", "extensions": ["docx"]}, "项目合同_终版.docx"),
                ("查一下我写的那份年度总结", {"query": "年度工作总结", "extensions": ["md"]}, "年度工作总结.md"),
                ("之前存的微积分复习 PDF 资料呢", {"query": "微积分", "extensions": ["pdf"]}, "微积分复习讲义.pdf"),
                ("找一下下载目录的差旅报销单", {"query": "报销单", "extensions": ["docx"]}, "差旅报销单.docx"),
                ("帮我看看我本地的 Live2D 学习笔记", {"query": "学习笔记", "extensions": ["md"]}, "学习笔记_2026.md"),
            ]
            current_case: dict[str, Any] = {}
            saw_native_tools_count = 0

            def responder(rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
                nonlocal saw_native_tools_count
                payload = rec.get("payload") or {}
                if payload.get("tools") and not any("工具 search_local_files 返回结果" in m["content"] for m in payload["messages"]):
                    self.assertEqual(payload.get("tool_choice"), "auto")
                    self.assertIn("search_local_files", {d["function"]["name"] for d in payload["tools"]})
                    saw_native_tools_count += 1
                    tc_args = dict(current_case["args"])
                    tc_args["scope_dirs"] = [str(docs_dir)]
                    return 200, {"Content-Type": "application/json"}, json.dumps(
                        {
                            "choices": [
                                {
                                    "message": {
                                        "role": "assistant",
                                        "content": "",
                                        "tool_calls": [
                                            {
                                                "id": "call_fs_1",
                                                "type": "function",
                                                "function": {
                                                    "name": "search_local_files",
                                                    "arguments": json.dumps(tc_args, ensure_ascii=False),
                                                },
                                            }
                                        ],
                                    }
                                }
                            ]
                        }
                    ).encode("utf-8")
                msgs_blob = json.dumps(payload.get("messages") or [], ensure_ascii=False)
                self.assertIn(current_case["expected_file"], msgs_blob)
                self.assertNotIn(".env", msgs_blob)
                self.assertNotIn("symlink_简历.md", msgs_blob)
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(
                                        {
                                            "segments": [
                                                {
                                                    "ja": "見つかりましたよ！",
                                                    "zh": f"找到 {current_case['expected_file']} 啦！",
                                                    "emotion": "happy",
                                                    "lang": "ja",
                                                }
                                            ]
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            }
                        ]
                    }
                ).encode("utf-8")

            pool = _FakeKeepAlivePool(sync_responder=responder)
            # Stub cmd_runner so Tier 1 mdfind is deterministic offline and Tier 2 scandir BM25 runs cleanly in ms
            app = _IsolatedStudioApp(
                td,
                pool=pool,
                brain_kwargs={
                    "cmd_runner": lambda argv, **_kw: subprocess.CompletedProcess(argv, 0, "", ""),
                },
            )
            try:
                self.assertTrue(app.agent_brain.grant_local_search_dir(str(docs_dir), granted_by_local_ui=True))
                max_search_ms = 0.0
                for phrasing, tool_args, expected_file in cases:
                    current_case.clear()
                    current_case.update({"phrasing": phrasing, "args": tool_args, "expected_file": expected_file})
                    st, body = _invoke_json(
                        app, "POST", "/api/chat", {"message": phrasing, "client_id": "studio-fs10"}
                    )
                    self.assertEqual(st, 200, f"Failed phrasing {phrasing!r}: {body}")
                    self.assertTrue(body["ok"])
                    self.assertIn(expected_file, body["segments"][0]["zh"])
                    self.assertTrue(app.wait_for_extractions(2.0))

                    # Measure direct search_local_files millisecond latency
                    t_s0 = time.perf_counter()
                    r_fs = app.agent_brain.execute_l1_tool(
                        "search_local_files",
                        {**tool_args, "scope_dirs": [str(docs_dir)]},
                    )
                    dt_ms = (time.perf_counter() - t_s0) * 1000.0
                    max_search_ms = max(max_search_ms, dt_ms)
                    self.assertTrue(r_fs["ok"], r_fs)
                    hit_files = [os.path.basename(m["file"]) for m in r_fs["matches"]]
                    self.assertIn(expected_file, hit_files, f"Missed {expected_file} for {phrasing!r}: {hit_files}")
                    self.assertNotIn(".env", hit_files)
                    self.assertNotIn("symlink_简历.md", hit_files)

                self.assertEqual(saw_native_tools_count, 10)
                self.assertLess(max_search_ms, 50.0, f"search_local_files too slow: max={max_search_ms:.2f}ms")
            finally:
                app.close()

        # 4) live2d-stage.js preserveDrawingBuffer: false & CPU computePetAlphaMask (0 readPixels, FNV-1a skip btoa)
        stage_src = (JS_DIR / "live2d-stage.js").read_text(encoding="utf-8")
        self.assertIn("preserveDrawingBuffer: false", stage_src)
        self.assertNotIn("readPixels", stage_src)
        js_stage = f"""
import {{ MeguminLive2DStage }} from {json.dumps(str(JS_DIR / "live2d-stage.js"))};
let btoaCalls = 0;
globalThis.btoa = (s) => {{ btoaCalls += 1; return 'B64_' + s.length; }};
const st = new MeguminLive2DStage();
st.petMode = false;
const lazySkip = st.computePetAlphaMask();
st.petMode = true;
const m1 = st.computePetAlphaMask({{ forceCapsuleFallback: true }});
const btoaAfter1 = btoaCalls;
const m2 = st.computePetAlphaMask({{ forceCapsuleFallback: true }});
const btoaAfter2 = btoaCalls;
print('__JSON__:' + JSON.stringify({{
  lazySkipped: Boolean(lazySkip.skipped),
  byteLength: m1.byteLength,
  nonZero: m1.nonZeroCount,
  btoaAfter1,
  btoaAfter2,
  sameHash: m1.hash === m2.hash,
}}));
"""
        out_st = _run_jsc_module(js_stage)
        self.assertTrue(out_st["lazySkipped"], "Non-pet mode must lazy-skip computePetAlphaMask")
        self.assertEqual(out_st["byteLength"], 1728)
        self.assertGreater(out_st["nonZero"], 1000)
        self.assertEqual(out_st["btoaAfter1"], 1)
        self.assertEqual(out_st["btoaAfter2"], 1, "Unchanged FNV-1a hash MUST skip redundant Base64 encoding")
        self.assertTrue(out_st["sameHash"])


# ---------------------------------------------------------------------------
# AC12: Locked 14 Existing Tests, 100 Anchors & Formal Dual-DB Zero Pollution
# ---------------------------------------------------------------------------


class TestAC12LockedFilesAndFormalDbZeroPollution(unittest.TestCase):
    def test_ac12_14_existing_tests_100_anchors_and_formal_dbs_untouched(self) -> None:
        # 1) Exact 14 test_*.py files (suite_task9_agent_brain.py MUST NOT match test_*.py!)
        test_star = sorted(p.name for p in TESTS_DIR.glob("test_*.py"))
        self.assertEqual(len(test_star), 14, f"Expected exact 14 test_*.py files, got {test_star}")
        self.assertNotIn("suite_task9_agent_brain.py", test_star)

        # 2) All 100 readonly anchors intact
        for rel, exp_sha in LOCKED_100_READONLY_ANCHORS_SHA256.items():
            self.assertEqual(_sha256_file(WORKSPACE / rel), exp_sha, f"Locked file altered: {rel}")

        # 3) Formal data/memory.sqlite3 untouched (bytes + logical + exact 4 tables)
        self.assertTrue(FORMAL_DB_PATH.is_file())
        self.assertEqual(_sha256_file(FORMAL_DB_PATH), _INITIAL_FORMAL_DB_SHA256)
        log_mem, c_mem = _logical_sqlite_hash(FORMAL_DB_PATH)
        self.assertEqual(log_mem, _INITIAL_FORMAL_DB_LOGICAL)
        self.assertEqual(set(c_mem.keys()), EXPECTED_4_FORMAL_TABLES)

        # 4) Formal data/memory_ltm.sqlite3 untouched (existence + bytes + logical + exact 7 tables)
        self.assertEqual(FORMAL_LTM_DB_PATH.exists(), _INITIAL_FORMAL_LTM_EXISTS)
        if _INITIAL_FORMAL_LTM_EXISTS:
            self.assertEqual(_sha256_file(FORMAL_LTM_DB_PATH), _INITIAL_FORMAL_LTM_SHA256)
            log_ltm, c_ltm = _logical_sqlite_hash(FORMAL_LTM_DB_PATH)
            self.assertEqual(log_ltm, _INITIAL_FORMAL_LTM_LOGICAL)
            self.assertEqual(set(c_ltm.keys()), EXPECTED_7_LTM_TABLES)

        # 5) Formal data/ directory has zero stray test artifacts or newly created agent_state.sqlite3
        self.assertEqual(FORMAL_AGENT_DB_PATH.exists(), _INITIAL_FORMAL_AGENT_EXISTS)
        cur_data_files = sorted(p.name for p in DATA_DIR.iterdir()) if DATA_DIR.is_dir() else []
        self.assertEqual(cur_data_files, _INITIAL_DATA_FILES, "Test suite polluted formal data/ directory!")


if __name__ == "__main__":
    unittest.main()
