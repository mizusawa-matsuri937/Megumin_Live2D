"""Task 6 independent verification & regression suite (AC01..AC10).

100% Python standard library ONLY (zero numpy/PIL imports; passes test_task3/4/5 AST
stdlib whitelist scan). Runs cleanly under both:
  - Megumin_Live_Playground/.venv_qwen/bin/python (Python 3.12)
  - /Users/aqua_night/.local/bin/python3 (Python 3.14, without numpy/PIL)

Tools under repo-root `tools/task6/` are loaded strictly via
`importlib.util.spec_from_file_location`. Network security checks run in-process via
fake sockets (no TCP port binding required). Never reads `.env`, never touches `:8790`
or `:18761`, never writes to formal `data/memory.sqlite3`.

Method names follow `test_acNN_*` so `doc/task6/{tasks,checklist}.md` `-k acNN` filters
select exact AC slices.
"""

from __future__ import annotations

import ast
import collections
import hashlib
import importlib.util
import io
import json
import math
import os
import pathlib
import py_compile
import stat
import statistics
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import zlib

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
TESTS_DIR = os.path.join(STUDIO_DIR, "tests")
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import server  # noqa: E402

ROOT = pathlib.Path(WORKSPACE_DIR)
STUDIO = pathlib.Path(STUDIO_DIR)
CLASSIFIED_MEGUMIN = ROOT / "classified" / "Megumin"
BASELINE_DIR = STUDIO / "data" / "backups" / "task6_baseline"
MOTION_BASELINE_DIR = STUDIO / "data" / "backups" / "task6_motion_baseline"
REVIEW_DIR = STUDIO / "data" / "task6_review"
TOOLS_DIR = ROOT / "tools" / "task6"
CORE_JS = STUDIO / "vendor" / "live2dcubismcore.min.js"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
PY314_BIN = "/Users/aqua_night/.local/bin/python3"
PNG_SIG = b"\x89PNG\r\n\x1a\n"

FLOOR_MIN_Y = -1813.0
FLOOR_MAX_Y = -1783.0
FLOOR_TARGET_Y = -1798.0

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

# 52 immutable readonly anchors locked by doc/task6/tasks.md T6-00 (46 Task 5 anchors + Task 5 docs/handoff).
READONLY_52_ANCHORS = {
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
}

# R03 protected 6 models (School_Outfit + 5 native full-body) exact directory tree digests from T6-00.
PROTECTED_6_MODELS = {
    "02_Casual_Seasonal/Megumin_School_Outfit": (36, "e9ea8bc8ed45dcb4c542cbf5bfa48497aa94e4461cc04b9d218fe1f752233299"),
    "02_Casual_Seasonal/Megumin_Pajamas": (35, "525eeaa6c63fd98983a9840f7e8594f3c4546b80097c2abbff338359ad8a8a55"),
    "03_Event_Limited/Megumin_Cafe_Worker": (35, "45ed9b73c9e9127be93781445efe1b4cb519e87f075bbc12e2f60b5c8b0cd290"),
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show": (36, "fa1fe25374c071a8a0ea57d6d9c5ad22e472983bacbb65a3df16a1030e2d54f9"),
    "03_Event_Limited/Megumin_Legendary_Adventurer": (35, "1591a3e0245674e47137332289bbd94b477b8df7cb745f70529e2df321950729"),
    "03_Event_Limited/Megumin_Maid_Matching_Pose": (35, "326cac18e86de139a4cb75475c7b4e040f4a228317350dbef147b38f3c02f647"),
}

NATIVE_5_IDS = (
    "Megumin_Pajamas",
    "Megumin_Cafe_Worker",
    "Megumin_Evening_Dress_Star_Show",
    "Megumin_Legendary_Adventurer",
    "Megumin_Maid_Matching_Pose",
)

STANDARD_4_RELS = (
    "01_Standard_Variants/Megumin_Standard",
    "01_Standard_Variants/Megumin_No_Hat_or_Cape",
    "01_Standard_Variants/Megumin_Standard_Eyepatch",
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
)

# Exact forensic offset fixture table from doc/task6/design.md §3.1.
MOC3_FIXTURES = {
    "01_Standard_Variants/Megumin_Standard": {
        "id": "Megumin_Standard",
        "moc_name": "Megumin (Standard).moc3",
        "size": 571392,
        "meshes": {
            "ArtMesh27": (33, 55, 243, 1, 0x00B5C4, 0x0129B4, (0x040180,), 0x0786E0, 0x08263E),
            "ArtMesh63": (34, 55, 243, 1, 0x00B5C8, 0x0129B8, (0x040340,), 0x078898, 0x082824),
        },
    },
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": {
        "id": "Megumin_No_Hat_or_Cape",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 495680,
        "meshes": {
            "ArtMesh27": (29, 55, 243, 1, 0x00A4B4, 0x011324, (0x037780,), 0x0684F0, 0x070F64),
            "ArtMesh63": (30, 55, 243, 1, 0x00A4B8, 0x011328, (0x037940,), 0x0686A8, 0x07114A),
        },
    },
    "01_Standard_Variants/Megumin_Standard_Eyepatch": {
        "id": "Megumin_Standard_Eyepatch",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 577408,
        "meshes": {
            "ArtMesh27": (33, 55, 243, 1, 0x00B804, 0x012CB4, (0x0414C0,), 0x079BE0, 0x083C7E),
            "ArtMesh63": (34, 55, 243, 1, 0x00B808, 0x012CB8, (0x041680,), 0x079D98, 0x083E64),
        },
    },
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": {
        "id": "Megumin_Standard_BeastEars_Variant",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 581696,
        "meshes": {
            "ArtMesh27": (32, 55, 243, 1, 0x00BEC0, 0x013590, (0x046B40,), 0x07B488, 0x084FB0),
            "ArtMesh63": (33, 55, 243, 1, 0x00BEC4, 0x013594, (0x046D00,), 0x07B640, 0x085196),
        },
    },
    "02_Casual_Seasonal/Megumin_Winter_Outfit": {
        "id": "Megumin_Winter_Outfit",
        "moc_name": "Megumin (Winter Layers).moc3",
        "size": 719680,
        "meshes": {
            "ArtMesh27": (0, 47, 198, 1, 0x00EC40, 0x018080, (0x058F80,), 0x098000, 0x0A2F80),
            "ArtMesh57": (1, 47, 198, 1, 0x00EC44, 0x018084, (0x059100,), 0x098178, 0x0A310C),
        },
    },
    "02_Casual_Seasonal/Megumin_Swimsuit": {
        "id": "Megumin_Swimsuit",
        "moc_name": "Megumin (Beachgoer).moc3",
        "size": 496320,
        "meshes": {
            "ArtMesh27": (150, 55, 237, 1, 0x00AE98, 0x012458, (0x061000,), 0x06DE60, 0x0761B2),
            "ArtMesh33": (151, 55, 237, 1, 0x00AE9C, 0x01245C, (0x0611C0,), 0x06E018, 0x07638C),
        },
    },
    "02_Casual_Seasonal/Megumin_Bath": {
        "id": "Megumin_Bath",
        "moc_name": "Megumin (Squeaky Clean).moc3",
        "size": 451584,
        "meshes": {
            "ArtMesh27": (17, 48, 204, 1, 0x00A004, 0x010AEC, (0x035380,), 0x05EBA0, 0x06685A),
            "ArtMesh63": (18, 48, 204, 1, 0x00A008, 0x010AF0, (0x035500,), 0x05ED20, 0x0669F2),
        },
    },
    "03_Event_Limited/Megumin_New_Year_Kimono": {
        "id": "Megumin_New_Year_Kimono",
        "moc_name": "New Year's card game] Megumi.moc3",
        "size": 801216,
        "meshes": {
            "ArtMesh208": (134, 20, 66, 1, 0x00D058, 0x015F28, (0x078400,), 0x0AEAE8, 0x0BB5F8),
            "ArtMesh209": (135, 20, 66, 1, 0x00D05C, 0x015F2C, (0x0784C0,), 0x0AEB88, 0x0BB67C),
            "ArtMesh210": (
                136,
                19,
                66,
                9,
                0x00D060,
                0x015F30,
                tuple(0x078580 + 0xC0 * k for k in range(9)),
                0x0AEC28,
                0x0BB700,
            ),
            "ArtMesh53": (28, 21, 69, 1, 0x00CEB0, 0x015798, (0x057B00,), 0x0AA288, 0x0B74B8),
            "ArtMesh54": (184, 21, 69, 1, 0x00D120, 0x016168, (0x083800,), 0x0B19C8, 0x0BE148),
            "ArtMesh34": (
                206,
                57,
                234,
                5,
                0x00D178,
                0x0163F8,
                tuple(0x098380 + 0x200 * k for k in range(5)),
                0x0B4280,
                0x0C080C,
            ),
            "ArtMesh21": (
                183,
                57,
                234,
                5,
                0x00D11C,
                0x016154,
                tuple(0x082E00 + 0x200 * k for k in range(5)),
                0x0B1800,
                0x0BDF74,
            ),
            "ArtMesh18": (
                162,
                55,
                237,
                4,
                0x00D0C8,
                0x016008,
                tuple(0x07C080 + 0x1C0 * k for k in range(4)),
                0x0B0060,
                0x0BC9D8,
            ),
            "ArtMesh86": (
                197,
                55,
                237,
                4,
                0x00D154,
                0x0162DC,
                tuple(0x0922C0 + 0x1C0 * k for k in range(4)),
                0x0B35A0,
                0x0BFCB4,
            ),
        },
        # 14 legacy tight-cone forearm outline/shadow strips neutralized to transparent tex_no=1 UV (2.5/2048).
        # Tuple: (ai, v, idx, kfc, off_tex, off_uv) — writable off_tex + off_uv ONLY.
        "neutralize_meshes": {
            "ArtMesh278": (198, 50, 144, 5, 0x00D158, 0x0B3758),
            "ArtMesh279": (199, 38, 108, 10, 0x00D15C, 0x0B38E8),
            "ArtMesh280": (200, 39, 111, 10, 0x00D160, 0x0B3A18),
            "ArtMesh281": (201, 32, 90, 9, 0x00D164, 0x0B3B50),
            "ArtMesh282": (202, 34, 96, 10, 0x00D168, 0x0B3C50),
            "ArtMesh27": (204, 22, 60, 9, 0x00D170, 0x0B40F0),
            "ArtMesh28": (205, 28, 78, 9, 0x00D174, 0x0B41A0),
            "ArtMesh261": (175, 50, 144, 5, 0x00D0FC, 0x0B0CD8),
            "ArtMesh262": (176, 38, 108, 10, 0x00D100, 0x0B0E68),
            "ArtMesh263": (177, 39, 111, 10, 0x00D104, 0x0B0F98),
            "ArtMesh264": (178, 32, 90, 9, 0x00D108, 0x0B10D0),
            "ArtMesh265": (179, 34, 96, 10, 0x00D10C, 0x0B11D0),
            "ArtMesh15": (181, 22, 60, 9, 0x00D114, 0x0B1670),
            "ArtMesh19": (182, 28, 78, 9, 0x00D118, 0x0B1720),
        },
        # 14 texture_00 meshes smoothly reshaped in local XY ONLY (tex_no=0, uv, idx, do untouched).
        # Tuple: (ai, v, idx, kfc, off_xys) — writable off_xys ONLY.
        "local_xy_meshes": {
            "ArtMesh17": (161, 39, 165, 1, (0x07BF40,)),
            "ArtMesh73": (196, 39, 165, 1, (0x092180,)),
            "ArtMesh283": (203, 114, 528, 5, tuple(0x096100 + 0x3C0 * k for k in range(5))),
            "ArtMesh266": (180, 114, 528, 5, tuple(0x080B80 + 0x3C0 * k for k in range(5))),
            "ArtMesh272": (212, 88, 261, 10, tuple(0x09F380 + 0x2C0 * k for k in range(10))),
            "ArtMesh273": (213, 51, 147, 10, tuple(0x0A0F00 + 0x1C0 * k for k in range(10))),
            "ArtMesh274": (214, 109, 507, 10, tuple(0x0A2080 + 0x380 * k for k in range(10))),
            "ArtMesh275": (215, 70, 303, 10, tuple(0x0A4380 + 0x240 * k for k in range(10))),
            "ArtMesh276": (216, 88, 384, 10, tuple(0x0A5A00 + 0x2C0 * k for k in range(10))),
            "ArtMesh256": (190, 88, 261, 10, tuple(0x08A000 + 0x2C0 * k for k in range(10))),
            "ArtMesh257": (189, 51, 147, 10, tuple(0x088E80 + 0x1C0 * k for k in range(10))),
            "ArtMesh258": (188, 109, 507, 10, tuple(0x086B80 + 0x380 * k for k in range(10))),
            "ArtMesh259": (187, 70, 303, 10, tuple(0x085500 + 0x240 * k for k in range(10))),
            "ArtMesh260": (186, 88, 384, 10, tuple(0x083980 + 0x2C0 * k for k in range(10))),
        },
    },
}

# Explicit allowlisted non-PartFoot zero-shift drawOrder fixes (RC#3, design.md §2.2/§2.5/§3.1).
# Tuple: (mesh_id, ai, kfc, kf_index, offset, expected_base_val, expected_live_val)
EXTRA_ALLOWLISTED_DRAW_ORDERS = {
    "02_Casual_Seasonal/Megumin_Bath": (
        ("ArtMesh18", 50, 2, 1, 0x010C00, 709.0, 809.0),
    ),
}

# Explicit allowlisted zero-shift Parameters.defaultValues (sot[53]) fixes for Kimono DEFAULT pose.
# Tuple: (param_id, pi, offset, expected_base_val, expected_live_val)
EXTRA_ALLOWLISTED_PARAM_DEFAULTS = {
    "03_Event_Limited/Megumin_New_Year_Kimono": (
        ("PARAM_HAND_R_ROTATE", 29, 0x010834, 0.0, 7.0),
        ("PARAM_HAND_L_ROTATE", 33, 0x010844, 0.0, 7.0),
        ("PARAM_HAND_R_01", 70, 0x0108D8, 1.0, 0.0),
        ("PARAM_HAND_R_06", 75, 0x0108EC, 0.0, 1.0),
        ("PARAM_HAND_L_01", 82, 0x010908, 1.0, 0.0),
        ("PARAM_HAND_L_06", 87, 0x01091C, 0.0, 1.0),
    ),
}

# Exact 5 resting-hand motions adapted 0 -> 0.5 matching Megumin_School_Outfit (RC#2).
ARM_ORDER_05_MOTIONS = {
    "00_Doubt_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Happy_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Puzzle_01.motion3.json": ("PARAM_ARM_R_ORDER", "PARAM_ARM_L_ORDER"),
    "00_Upset_01.motion3.json": ("PARAM_ARM_R_ORDER",),
    "00_Wait_01.motion3.json": ("PARAM_ARM_L_ORDER",),
}

ENFORCED_MOTION_9_RELS = tuple(sorted(list(MOC3_FIXTURES.keys()) + ["02_Casual_Seasonal/Megumin_School_Outfit"]))

REQUIRED_TOOL_PY = (
    "moc3_graft.py",
    "motion_adapt.py",
    "seam_calibrate.py",
    "texture_synth.py",
    "cubism_validate.py",
    "render_sheets.py",
    "preview_server.py",
)

REQUIRED_TOOL_MJS = (
    "cubism_headless.mjs",
    "preview/workbench.mjs",
)

_PNG_CACHE: dict[tuple[str, int, int], tuple[int, int, int, int, list[bytes]]] = {}
_CORE_INSPECT_CACHE: dict[tuple[str, int, int, tuple[str, ...]], dict] = {}


# ---------------------------------------------------------------------------
# Pure-stdlib independent helpers
# ---------------------------------------------------------------------------

def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_digest(base: pathlib.Path) -> tuple[int, str]:
    h = hashlib.sha256()
    n = 0
    for p in sorted(base.rglob("*")):
        if not p.is_file() or p.name == ".DS_Store":
            continue
        rel = p.relative_to(base).as_posix()
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(p.read_bytes()).digest())
        n += 1
    return n, h.hexdigest()


def _load_tool_module(rel_name: str, mod_name: str):
    path = TOOLS_DIR / rel_name
    if not path.is_file():
        raise AssertionError(f"Missing Task 6 tool file: {path}")
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    if spec is None or spec.loader is None:
        raise AssertionError(f"Failed to create ModuleSpec for {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_baseline_manifest() -> dict:
    mpath = BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        raise AssertionError(f"Missing task6_baseline manifest: {mpath}")
    return json.loads(mpath.read_text(encoding="utf-8"))


def _load_motion_baseline_manifest() -> dict:
    mpath = MOTION_BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        raise AssertionError(f"Missing task6_motion_baseline manifest: {mpath}")
    return json.loads(mpath.read_text(encoding="utf-8"))


def _check_cubism4_curves_order(motion_data: dict) -> tuple[bool, int | None, int]:
    """Independent simulation of cubism4.min.js 3-loop single-cursor Curves scan."""
    curves = motion_data.get("Curves") or []
    n = len(curves)
    p = 0
    while p < n and curves[p].get("Target") == "Model":
        p += 1
    while p < n and curves[p].get("Target") == "Parameter":
        p += 1
    while p < n and curves[p].get("Target") == "PartOpacity":
        p += 1
    if p == n:
        return True, None, 0
    return False, p, n - p


def _motion_curve_values(segments: list) -> list[float]:
    """Independent Cubism 4 Segments Y-value extractor (Linear/Bezier/Stepped/InverseStepped)."""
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


def _check_resting_arm_order(motion_data: dict, motion_filename: str) -> tuple[bool, list[str]]:
    """Verify the 5 resting-hand motions have PARAM_ARM_*_ORDER >= 0.5."""
    req_params = ARM_ORDER_05_MOTIONS.get(motion_filename)
    if not req_params:
        return True, []
    curves = motion_data.get("Curves") or []
    bad: list[str] = []
    for pid in req_params:
        matches = [c for c in curves if c.get("Target") == "Parameter" and c.get("Id") == pid]
        if not matches:
            bad.append(pid)
            continue
        vals = _motion_curve_values(matches[0].get("Segments") or [])
        if not vals or any(v < 0.5 - 1e-6 for v in vals):
            bad.append(pid)
    return len(bad) == 0, bad


def _read_png_ihdr(path: pathlib.Path) -> tuple[int, int, int, int]:
    raw = path.read_bytes()
    if len(raw) < 33 or raw[:8] != PNG_SIG:
        raise AssertionError(f"Invalid PNG signature in {path}")
    if raw[12:16] != b"IHDR":
        raise AssertionError(f"Missing IHDR chunk in {path}")
    w, h, depth, ctype = struct.unpack(">IIBB", raw[16:26])
    return w, h, depth, ctype


def _decode_png_rgba(path: pathlib.Path) -> tuple[int, int, int, int, list[bytes]]:
    st = path.stat()
    key = (str(path.resolve()), st.st_size, st.st_mtime_ns)
    if key in _PNG_CACHE:
        return _PNG_CACHE[key]

    raw = path.read_bytes()
    if len(raw) < 33 or raw[:8] != PNG_SIG:
        raise AssertionError(f"Not a valid PNG file: {path}")
    pos = 8
    w = h = depth = ctype = 0
    idat_chunks: list[bytes] = []
    while pos + 8 <= len(raw):
        ln, tag = struct.unpack_from(">I4s", raw, pos)
        chunk = raw[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", chunk)
            if depth != 8 or ctype != 6 or comp != 0 or filt != 0 or interlace != 0:
                raise AssertionError(
                    f"Expected 8-bit RGBA non-interlaced PNG in {path}, got "
                    f"depth={depth} ctype={ctype} comp={comp} filt={filt} interlace={interlace}"
                )
        elif tag == b"IDAT":
            idat_chunks.append(chunk)
        elif tag == b"IEND":
            break

    dec = zlib.decompress(b"".join(idat_chunks))
    row_len = w * 4
    stride = 1 + row_len
    if len(dec) < h * stride:
        raise AssertionError(f"Truncated PNG IDAT stream in {path}")

    rows: list[bytes] = []
    all_zero = True
    for y in range(h):
        if dec[y * stride] != 0:
            all_zero = False
            break
    if all_zero:
        for y in range(h):
            off = y * stride + 1
            rows.append(dec[off : off + row_len])
    else:
        prev = bytearray(row_len)
        for y in range(h):
            off = y * stride
            f = dec[off]
            cur = bytearray(dec[off + 1 : off + stride])
            if f == 0:
                pass
            elif f == 1:
                for i in range(4, row_len):
                    cur[i] = (cur[i] + cur[i - 4]) & 0xFF
            elif f == 2:
                for i in range(row_len):
                    cur[i] = (cur[i] + prev[i]) & 0xFF
            elif f == 3:
                for i in range(row_len):
                    a = cur[i - 4] if i >= 4 else 0
                    cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 0xFF
            elif f == 4:
                for i in range(row_len):
                    a = cur[i - 4] if i >= 4 else 0
                    b = prev[i]
                    c = prev[i - 4] if i >= 4 else 0
                    p = a + b - c
                    pa = abs(p - a)
                    pb = abs(p - b)
                    pc = abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    cur[i] = (cur[i] + pr) & 0xFF
            else:
                raise AssertionError(f"Unsupported PNG filter {f} at row {y} in {path}")
            rows.append(bytes(cur))
            prev = cur

    result = (w, h, depth, ctype, rows)
    _PNG_CACHE[key] = result
    return result


def _parse_moc3_v2(buf: bytes) -> dict:
    """Independent pure-stdlib .moc3 v2 parser (verifies Header, SOT(102), CountInfo(23), ArtMeshes)."""
    if len(buf) < 472 or buf[:4] != b"MOC3":
        raise AssertionError("Not a valid MOC3 binary")
    ver = buf[4]
    endian = buf[5]
    if ver != 2 or endian != 0:
        raise AssertionError(f"Expected MOC3 v2 little-endian, got ver={ver} endian={endian}")
    sot = struct.unpack_from("<102I", buf, 0x40)
    count_info = struct.unpack_from("<23I", buf, sot[0])
    n_am = count_info[4]
    meshes: dict[str, dict] = {}
    for ai in range(n_am):
        raw_id = buf[sot[33] + ai * 64 : sot[33] + (ai + 1) * 64]
        mid = raw_id.split(b"\x00", 1)[0].decode("ascii")
        kf_begin = struct.unpack_from("<i", buf, sot[35] + ai * 4)[0]
        kf_cnt = struct.unpack_from("<i", buf, sot[36] + ai * 4)[0]
        tex_off = sot[41] + ai * 4
        tex_no = struct.unpack_from("<i", buf, tex_off)[0]
        v_cnt = struct.unpack_from("<i", buf, sot[43] + ai * 4)[0]
        uv_begin = struct.unpack_from("<i", buf, sot[44] + ai * 4)[0]
        pi_begin = struct.unpack_from("<i", buf, sot[45] + ai * 4)[0]
        pi_cnt = struct.unpack_from("<i", buf, sot[46] + ai * 4)[0]
        do_off = sot[69] + kf_begin * 4
        xys_offs = tuple(
            sot[71] + struct.unpack_from("<i", buf, sot[70] + (kf_begin + k) * 4)[0] * 4
            for k in range(kf_cnt)
        )
        uv_off = sot[78] + uv_begin * 4
        pi_off = sot[79] + pi_begin * 2
        meshes[mid] = {
            "ai": ai,
            "v": v_cnt,
            "idx": pi_cnt,
            "kfc": kf_cnt,
            "tex_no": tex_no,
            "off_tex": tex_off,
            "off_do": do_off,
            "off_xys": xys_offs,
            "off_uv": uv_off,
            "off_idx": pi_off,
        }
    n_params = count_info[5]
    params: dict[str, dict] = {}
    for pi in range(n_params):
        raw_pid = buf[sot[50] + pi * 64 : sot[50] + (pi + 1) * 64]
        pid = raw_pid.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        off_def = sot[53] + pi * 4
        val_def = struct.unpack_from("<f", buf, off_def)[0]
        params[pid] = {"pi": pi, "off_default": off_def, "default": val_def}
    return {
        "sot": sot,
        "count_info": count_info,
        "meshes": meshes,
        "params": params,
    }


def _moc3_writable_ranges(
    parsed: dict,
    target_mesh_ids: tuple[str, ...] | list[str],
    extra_draw_orders: tuple[tuple, ...] = (),
    neutralize_mesh_ids: tuple[str, ...] | list[str] = (),
    local_xy_mesh_ids: tuple[str, ...] | list[str] = (),
    extra_param_defaults: tuple[tuple, ...] = (),
) -> list[tuple[int, int]]:
    """Return exact allowed writable byte ranges [start, end) excluding alignment padding and other meshes."""
    ranges: list[tuple[int, int]] = []
    for mid in target_mesh_ids:
        m = parsed["meshes"][mid]
        ranges.append((m["off_tex"], m["off_tex"] + 4))
        ranges.append((m["off_do"], m["off_do"] + 4 * m["kfc"]))
        for xy_off in m["off_xys"]:
            ranges.append((xy_off, xy_off + 8 * m["v"]))
        ranges.append((m["off_uv"], m["off_uv"] + 8 * m["v"]))
        ranges.append((m["off_idx"], m["off_idx"] + 2 * m["idx"]))
    for mid in neutralize_mesh_ids:
        m = parsed["meshes"][mid]
        ranges.append((m["off_tex"], m["off_tex"] + 4))
        ranges.append((m["off_uv"], m["off_uv"] + 8 * m["v"]))
    for mid in local_xy_mesh_ids:
        m = parsed["meshes"][mid]
        for xy_off in m["off_xys"]:
            ranges.append((xy_off, xy_off + 8 * m["v"]))
    for mid, _ai, _kfc, kf_idx, _off, _old_v, _new_v in extra_draw_orders:
        m = parsed["meshes"][mid]
        do_slot = m["off_do"] + 4 * kf_idx
        ranges.append((do_slot, do_slot + 4))
    for _pid, _pi, p_off, _old_v, _new_v in extra_param_defaults:
        ranges.append((p_off, p_off + 4))
    ranges.sort()
    return ranges


def _out_of_bounds_diff_bytes(before: bytes, after: bytes, writable: list[tuple[int, int]]) -> list[int]:
    """Return byte offsets that differ outside the sorted non-overlapping writable intervals."""
    bad: list[int] = []
    cursor = 0
    for start, end in sorted(writable):
        if before[cursor:start] != after[cursor:start]:
            for i in range(cursor, start):
                if before[i] != after[i]:
                    bad.append(i)
                    if len(bad) >= 20:
                        return bad
        cursor = max(cursor, end)
    if before[cursor:] != after[cursor:]:
        for i in range(cursor, min(len(before), len(after))):
            if before[i] != after[i]:
                bad.append(i)
                if len(bad) >= 20:
                    return bad
    return bad


def _jsc_inspect_moc(
    moc_path: pathlib.Path,
    include_ids: tuple[str, ...] = (),
    param_overrides: dict[str, float] | None = None,
) -> dict:
    """Independent bare jsc + Live2DCubismCore default/param-override inspector."""
    st = moc_path.stat()
    ov_key = tuple(sorted((param_overrides or {}).items()))
    key = (str(moc_path.resolve()), st.st_size, st.st_mtime_ns, tuple(sorted(include_ids)), ov_key)
    if key in _CORE_INSPECT_CACHE:
        return _CORE_INSPECT_CACHE[key]

    js = f"""
load({json.dumps(str(CORE_JS))});
if (typeof drainMicrotasks === "function") drainMicrotasks();
const raw = readFile({json.dumps(str(moc_path))}, "binary");
const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
const moc = Live2DCubismCore.Moc.fromArrayBuffer(ab);
if (!moc) throw new Error("Moc.fromArrayBuffer failed");
const m = Live2DCubismCore.Model.fromMoc(moc);
if (!m) throw new Error("Model.fromMoc failed");
const ov = {json.dumps(param_overrides or {})};
for (const [pid, val] of Object.entries(ov)) {{
  const idx = m.parameters.ids.indexOf(pid);
  if (idx >= 0) m.parameters.values[idx] = val;
}}
m.update();
const d = m.drawables;
const inc = new Set({json.dumps(list(include_ids))});
let minYAll = Infinity;
const drawables = [];
for (let i = 0; i < d.count; i++) {{
  const id = d.ids[i];
  const vp = d.vertexPositions[i];
  const uv = d.vertexUvs[i];
  const idx = d.indices[i];
  const vis = Live2DCubismCore.Utils.hasIsVisibleBit(d.dynamicFlags[i]);
  const op = d.opacities[i];
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  let hasActive = false;
  for (let t = 0; t + 2 < idx.length; t += 3) {{
    const a = idx[t], b = idx[t+1], c = idx[t+2];
    if (a === b || b === c || a === c) continue;
    hasActive = true;
    for (const v of [a, b, c]) {{
      const x = vp[2*v], y = vp[2*v+1];
      if (x < x0) x0 = x; if (x > x1) x1 = x;
      if (y < y0) y0 = y; if (y > y1) y1 = y;
    }}
  }}
  if (vis && op > 0.001 && hasActive && y0 < minYAll) minYAll = y0;
  const item = {{
    id,
    tex: d.textureIndices[i],
    do: d.drawOrders[i],
    ro: d.renderOrders[i],
    op,
    vis,
    vCount: d.vertexCounts[i],
    iCount: d.indexCounts[i],
    bbox: hasActive ? [x0, y0, x1, y1] : null,
  }};
  if (inc.has(id)) {{
    item.vp = Array.from(vp);
    const uvTop = new Array(uv.length);
    for (let k = 0; k < uv.length; k += 2) {{
      uvTop[k] = uv[k];
      uvTop[k + 1] = 1.0 - uv[k + 1];
    }}
    item.uvTop = uvTop;
    item.idx = Array.from(idx);
  }}
  drawables.push(item);
}}
print("<<<CORE_INSPECT>>>" + JSON.stringify({{
  mocVersion: moc.mocVersion,
  count: d.count,
  minYDefault: minYAll,
  drawables
}}));
"""
    proc = subprocess.run([JSC_BIN, "-e", js], text=True, capture_output=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(f"Cubism Core load failed for {moc_path}:\n{proc.stdout}\n{proc.stderr}")
    marker = "<<<CORE_INSPECT>>>"
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(marker):
            res = json.loads(line[len(marker) :])
            _CORE_INSPECT_CACHE[key] = res
            return res
    raise AssertionError(f"Missing inspect output for {moc_path}: {proc.stdout}")


def _check_blank_area_alpha_zero(
    rows: list[bytes],
    w: int,
    h: int,
    uv_tris_px: list[tuple[float, float, float, float, float, float]],
    bleed_px: int = 8,
) -> tuple[int, tuple[int, int, int] | None]:
    """Verify 100% of pixels outside UV triangles + bleed_px have alpha == 0.

    Returns (nonzero_count, first_violation_(x, y, alpha) or None).
    """
    row_spans: list[list[tuple[int, int]]] = [[] for _ in range(h)]
    for x0, y0, x1, y1, x2, y2 in uv_tris_px:
        ymin = max(0, int(math.floor(min(y0, y1, y2))) - 1)
        ymax = min(h - 1, int(math.ceil(max(y0, y1, y2))) + 1)
        edges = ((x0, y0, x1, y1), (x1, y1, x2, y2), (x2, y2, x0, y0))
        for y in range(ymin, ymax + 1):
            yf = y + 0.5
            xs: list[float] = []
            for ax, ay, bx, by in edges:
                if (ay <= yf <= by) or (by <= yf <= ay):
                    if abs(by - ay) < 1e-9:
                        xs.append(ax)
                        xs.append(bx)
                    else:
                        t = (yf - ay) / (by - ay)
                        if 0.0 <= t <= 1.0:
                            xs.append(ax + t * (bx - ax))
            if not xs:
                # Include vertex rows near degenerate slivers
                for vx, vy in ((x0, y0), (x1, y1), (x2, y2)):
                    if abs(vy - yf) <= 1.0:
                        xs.append(vx)
            if xs:
                lx = max(0, int(math.floor(min(xs))) - bleed_px)
                rx = min(w - 1, int(math.ceil(max(xs))) + bleed_px)
                lo_y = max(0, y - bleed_px)
                hi_y = min(h - 1, y + bleed_px)
                span = (lx, rx)
                for yy in range(lo_y, hi_y + 1):
                    row_spans[yy].append(span)

    nonzero = 0
    first_bad = None
    zero_row = b"\x00" * w
    for y in range(h):
        alpha = rows[y][3::4]
        spans = row_spans[y]
        if not spans:
            if alpha != zero_row:
                for x, av in enumerate(alpha):
                    if av != 0:
                        nonzero += 1
                        if first_bad is None:
                            first_bad = (x, y, av)
            continue
        spans.sort()
        merged: list[tuple[int, int]] = []
        cs, ce = spans[0]
        for s, e in spans[1:]:
            if s <= ce + 1:
                if e > ce:
                    ce = e
            else:
                merged.append((cs, ce))
                cs, ce = s, e
        merged.append((cs, ce))

        cursor = 0
        for s, e in merged:
            if cursor < s:
                seg = alpha[cursor:s]
                if seg != b"\x00" * (s - cursor):
                    for dx, av in enumerate(seg):
                        if av != 0:
                            nonzero += 1
                            if first_bad is None:
                                first_bad = (cursor + dx, y, av)
            cursor = e + 1
        if cursor < w:
            seg = alpha[cursor:w]
            if seg != b"\x00" * (w - cursor):
                for dx, av in enumerate(seg):
                    if av != 0:
                        nonzero += 1
                        if first_bad is None:
                            first_bad = (cursor + dx, y, av)
    return nonzero, first_bad


def _rasterize_drawable_world_grid(
    drawable: dict,
    tex_rows: list[bytes],
    tex_w: int,
    tex_h: int,
    step: float = 2.0,
    y_min_clip: float | None = None,
    y_max_clip: float | None = None,
) -> dict[tuple[int, int], tuple[int, int, int, int]]:
    """Independent pure-stdlib rasterizer sampling a single drawable into world-coordinate grid bins.

    Key is (gx, gy) where world_x = gx * step, world_y = gy * step.
    """
    vp = drawable["vp"]
    uv = drawable["uvTop"]
    idx = drawable["idx"]
    out: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    inv_step = 1.0 / step

    for t in range(0, len(idx) - 2, 3):
        i0, i1, i2 = idx[t], idx[t + 1], idx[t + 2]
        if i0 == i1 or i1 == i2 or i0 == i2:
            continue
        ax, ay = vp[2 * i0], vp[2 * i0 + 1]
        bx, by = vp[2 * i1], vp[2 * i1 + 1]
        cx, cy = vp[2 * i2], vp[2 * i2 + 1]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-4:
            continue
        au, av = uv[2 * i0], uv[2 * i0 + 1]
        bu, bv = uv[2 * i1], uv[2 * i1 + 1]
        cu, cv = uv[2 * i2], uv[2 * i2 + 1]
        if area < 0:
            area = -area
            bx, by, cx, cy = cx, cy, bx, by
            bu, bv, cu, cv = cu, cv, bu, bv
        inv_area = 1.0 / area

        tri_ymin = min(ay, by, cy)
        tri_ymax = max(ay, by, cy)
        if y_min_clip is not None and tri_ymax < y_min_clip:
            continue
        if y_max_clip is not None and tri_ymin > y_max_clip:
            continue
        if y_min_clip is not None and tri_ymin < y_min_clip:
            tri_ymin = y_min_clip
        if y_max_clip is not None and tri_ymax > y_max_clip:
            tri_ymax = y_max_clip

        gx0 = int(math.floor(min(ax, bx, cx) * inv_step))
        gx1 = int(math.ceil(max(ax, bx, cx) * inv_step))
        gy0 = int(math.floor(tri_ymin * inv_step))
        gy1 = int(math.ceil(tri_ymax * inv_step))

        dx12, dy12 = by - cy, cx - bx
        dx20, dy20 = cy - ay, ax - cx
        dx01, dy01 = ay - by, bx - ax

        for gy in range(gy0, gy1 + 1):
            wy = gy * step
            for gx in range(gx0, gx1 + 1):
                wx = gx * step
                w0 = (wx - cx) * dx12 + (wy - cy) * dy12
                if w0 < -1e-4:
                    continue
                w1 = (wx - ax) * dx20 + (wy - ay) * dy20
                if w1 < -1e-4:
                    continue
                w2 = (wx - bx) * dx01 + (wy - by) * dy01
                if w2 < -1e-4:
                    continue
                l0 = w0 * inv_area
                l1 = w1 * inv_area
                l2 = w2 * inv_area
                u = l0 * au + l1 * bu + l2 * cu
                v = l0 * av + l1 * bv + l2 * cv
                px = min(tex_w - 1, max(0, int(u * tex_w)))
                py = min(tex_h - 1, max(0, int(v * tex_h)))
                row = tex_rows[py]
                off = px * 4
                a = row[off + 3]
                prev = out.get((gx, gy))
                if prev is None or a > prev[3]:
                    out[(gx, gy)] = (row[off], row[off + 1], row[off + 2], a)
    return out


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _delta_rgb_mean(c1: tuple[float, float, float], c2: tuple[float, float, float]) -> float:
    return (abs(c1[0] - c2[0]) + abs(c1[1] - c2[1]) + abs(c1[2] - c2[2])) / 3.0


def _median_rgb(pixels: list[tuple[int, int, int]]) -> tuple[float, float, float]:
    return (
        float(statistics.median(p[0] for p in pixels)),
        float(statistics.median(p[1] for p in pixels)),
        float(statistics.median(p[2] for p in pixels)),
    )


def _best_band_median_delta(
    grid: dict[tuple[int, int], tuple[int, int, int, int]],
    step: float,
    y_lo: float,
    y_hi: float,
    band_h: float,
    target_hex: str,
    window_step: float = 20.0,
    min_pixels: int = 25,
) -> tuple[float, tuple[float, float, float] | None, float]:
    """Slide a horizontal band of height band_h across [y_lo, y_hi] and find best median ΔRGB_mean."""
    target = _hex_to_rgb(target_hex)
    best_d = 999.0
    best_med = None
    best_y = y_lo
    y = y_lo
    while y + band_h <= y_hi + 1e-6:
        pts = [
            (r, g, b)
            for (_, gy), (r, g, b, a) in grid.items()
            if a > 200 and y <= gy * step <= y + band_h
        ]
        if len(pts) >= min_pixels:
            med = _median_rgb(pts)
            d = _delta_rgb_mean(med, target)
            if d < best_d:
                best_d = d
                best_med = med
                best_y = y
        y += window_step
    return best_d, best_med, best_y


class _FakeSocket:
    """In-process fake socket for BaseHTTPRequestHandler testing without TCP port binding."""

    def __init__(self, raw_request: bytes):
        self._rbuf = io.BytesIO(raw_request)
        self._wbuf = io.BytesIO()

    def makefile(self, mode, *args, **kwargs):
        return self._rbuf if "r" in mode else self._wbuf

    def sendall(self, data: bytes) -> None:
        self._wbuf.write(data)

    def setsockopt(self, *args) -> None:
        return None

    def getsockopt(self, *args) -> int:
        return 0

    def settimeout(self, *args) -> None:
        return None

    def close(self) -> None:
        return None

    def raw_response(self) -> bytes:
        return self._wbuf.getvalue()


class _FakeServerObj:
    quiet = True


def _fake_http_request(
    handler_cls,
    method: str,
    target: str,
    server_obj=None,
    body: bytes = b"",
) -> tuple[int, dict[str, str], bytes]:
    req_lines = [
        f"{method} {target} HTTP/1.1",
        "Host: 127.0.0.1",
        "Connection: close",
    ]
    if body:
        req_lines.append(f"Content-Length: {len(body)}")
    raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("latin1") + body
    sock = _FakeSocket(raw_req)

    class _QuietHandler(handler_cls):
        def log_message(self, *args):
            return

    _QuietHandler(sock, ("127.0.0.1", 54321), server_obj or _FakeServerObj())
    raw_resp = sock.raw_response()
    head, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    lines = head.decode("latin1").split("\r\n")
    status = int(lines[0].split(" ", 2)[1])
    headers: dict[str, str] = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return status, headers, resp_body


# ---------------------------------------------------------------------------
# AC01: 38-item baseline backup, 404 protection, R01 boundaries, AST stdlib, Py3.14 tools
# ---------------------------------------------------------------------------

class TestTask6BackupAndBoundaries(unittest.TestCase):
    def test_ac01_baseline_manifest_38_items_0444_and_server_404_protection(self):
        mpath = BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mpath.is_file(), "task6_baseline/manifest.sha256.json missing")
        self.assertEqual(stat.S_IMODE(mpath.stat().st_mode), 0o444, "manifest.sha256.json must be 0o444")

        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 38, f"Expected 38 baseline items, got {len(manifest)}")
        self.assertEqual(
            sum(rel.endswith((".moc3", ".model3.json")) and "_c001/" not in rel for rel in manifest),
            16,
        )
        self.assertEqual(sum("/Megumin_Kouma_FullBody_c001/" in rel for rel in manifest), 19)
        self.assertEqual(sum(rel.startswith("Megumin_Live2D_Studio/tests/") for rel in manifest), 3)

        for rel, meta in manifest.items():
            self.assertNotIn(".env", rel)
            self.assertNotIn(".env", meta["backup_file"])
            bak = BASELINE_DIR / meta["backup_file"]
            self.assertTrue(bak.is_file(), f"Missing backup file {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, f"Backup not 0o444: {bak}")
            raw = bak.read_bytes()
            self.assertEqual(len(raw), meta["bytes"], f"Size mismatch for {rel}")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], f"SHA-256 mismatch for {rel}")

        # Verify immutable 0o444 task6_motion_baseline/ (161 original target-8 .motion3.json backups)
        mm_path = MOTION_BASELINE_DIR / "manifest.sha256.json"
        self.assertTrue(mm_path.is_file(), "task6_motion_baseline/manifest.sha256.json missing")
        self.assertEqual(stat.S_IMODE(mm_path.stat().st_mode), 0o444, "motion baseline manifest must be 0o444")
        mm = json.loads(mm_path.read_text(encoding="utf-8"))
        self.assertEqual(len(mm), 161, f"Expected 161 motion baseline entries, got {len(mm)}")
        target8_prefixes = tuple(f"classified/Megumin/{mrel}/motions/" for mrel in MOC3_FIXTURES)
        covered_arm5 = 0
        for rel, meta in mm.items():
            self.assertNotIn(".env", rel)
            self.assertTrue(
                rel.startswith(target8_prefixes) and rel.endswith(".motion3.json"),
                f"Unexpected path in task6_motion_baseline: {rel}",
            )
            bak = MOTION_BASELINE_DIR / meta["backup_file"]
            self.assertTrue(bak.is_file(), f"Missing motion backup file {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444, f"Motion backup not 0o444: {bak}")
            raw = bak.read_bytes()
            self.assertEqual(len(raw), meta["bytes"], f"Motion backup size mismatch for {rel}")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"], f"Motion backup SHA-256 mismatch for {rel}")
            ok_ord, _, _ = _check_cubism4_curves_order(json.loads(raw.decode("utf-8")))
            self.assertFalse(ok_ord, f"Backup {rel} was already sorted (unexpected)")
            if pathlib.Path(rel).name in ARM_ORDER_05_MOTIONS:
                covered_arm5 += 1
        self.assertEqual(covered_arm5, 40, f"Expected all 40 (8x5) resting-hand motions in motion baseline, got {covered_arm5}")

        # In-process fake socket test of Studio server.py returning 404 for task6_baseline, motion_baseline & encoded variants
        blocked_paths = (
            "/data/backups/task6_baseline/manifest.sha256.json",
            "/data/backups/task6_baseline/manifest.sha256.json?v=1",
            "/data/backups/task6_baseline/Megumin_Live2D_Studio__tests__test_task3_choreography_director.py.bak",
            "/data/backups/task6_motion_baseline/manifest.sha256.json",
            "/data%2fbackups%2ftask6_motion_baseline%2fmanifest.sha256.json",
            "/data%2fbackups%2ftask6_baseline%2fmanifest.sha256.json",
            "/%64ata/backups/task6_baseline/manifest.sha256.json",
            "/data/../data/backups/task6_baseline/manifest.sha256.json",
            "/js/../data/backups/task6_baseline/manifest.sha256.json",
            "/vendor/../data/backups/task6_baseline/manifest.sha256.json",
            "/data/task6_review/report.json",
            "/.env",
        )
        for target in blocked_paths:
            status, _hdrs, _body = _fake_http_request(server.StudioHandler, "GET", target)
            self.assertEqual(status, 404, f"Studio server.py did not return 404 for {target!r} (got {status})")

    def test_ac01_r01_boundaries_52_anchors_stdlib_ast_js8_and_tools_py314(self):
        self.assertFalse((ROOT / "data").exists(), "Repo root must not contain data/")
        self.assertFalse((STUDIO / "package.json").exists(), "Studio must not contain package.json")
        self.assertFalse((STUDIO / "node_modules").exists(), "Studio must not contain node_modules")

        # Exactly 8 JS modules in Studio js/
        js_files = tuple(sorted(p.name for p in (STUDIO / "js").glob("*.js")))
        self.assertEqual(js_files, EXPECTED_8_JS_MODULES)

        # All 52 readonly anchors intact
        self.assertEqual(len(READONLY_52_ANCHORS), 52)
        for rel, exp_sha in READONLY_52_ANCHORS.items():
            p = ROOT / rel
            self.assertTrue(p.is_file(), f"Missing readonly anchor {rel}")
            self.assertEqual(_sha256_file(p), exp_sha, f"Readonly anchor modified: {rel}")

        # Root read-only archives still present
        self.assertTrue((ROOT / "Megumin_Live2d.zip").is_file())
        self.assertTrue((ROOT / "c001_f_costume_kouma_minimal.zip").is_file())

        # AST stdlib whitelist scan on Megumin_Live2D_Studio/**/*.py
        stdlib = sys.stdlib_module_names
        local_allow = {
            "Megumin_Live2D_Studio",
            "server",
            "llm_client",
            "memory_store",
            "rag_retriever",
            "build_knowledge",
        } | {p.stem for p in (STUDIO / "tests").glob("*.py")}
        for py in sorted(STUDIO.rglob("*.py")):
            if "__pycache__" in py.parts or "backups" in py.parts:
                continue
            py_compile.compile(str(py), doraise=True)
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    mods = [node.module.split(".")[0]]
                else:
                    continue
                for m in mods:
                    self.assertNotIn(m, ("numpy", "PIL", "cv2", "scipy"), f"Forbidden import {m!r} in {py}")
                    self.assertTrue(m in stdlib or m in local_allow, f"Non-stdlib import {m!r} in {py}")

        # All tools/task6/*.py compile & run --help under current Python AND Python 3.14 (without numpy)
        py_exes = [sys.executable]
        if os.path.isfile(PY314_BIN) and os.path.realpath(PY314_BIN) != os.path.realpath(sys.executable):
            py_exes.append(PY314_BIN)
        for py_name in REQUIRED_TOOL_PY:
            tpath = TOOLS_DIR / py_name
            self.assertTrue(tpath.is_file(), f"Missing tool script: {tpath}")
            for exe in py_exes:
                rc = subprocess.run([exe, "-m", "py_compile", str(tpath)], text=True, capture_output=True, timeout=20)
                self.assertEqual(rc.returncode, 0, f"py_compile failed under {exe} on {py_name}: {rc.stderr}")
                rh = subprocess.run([exe, str(tpath), "--help"], cwd=str(ROOT), text=True, capture_output=True, timeout=20)
                self.assertEqual(rh.returncode, 0, f"--help failed under {exe} on {py_name}: {rh.stderr}")

        # Both tools/task6/*.mjs pass bare jsc checkModuleSyntax
        for mjs_name in REQUIRED_TOOL_MJS:
            mpath = TOOLS_DIR / mjs_name
            self.assertTrue(mpath.is_file(), f"Missing mjs file: {mpath}")
            r = subprocess.run(
                [JSC_BIN, "-e", f"checkModuleSyntax(readFile({json.dumps(str(mpath))}));"],
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(r.returncode, 0, f"checkModuleSyntax failed on {mjs_name}: {r.stdout}{r.stderr}")

        # Zero temporary Version B (tight_sleeve) / A-B switching residue
        for obsolete in (
            TOOLS_DIR / "kimono_tight_sleeve.py",
            TOOLS_DIR / "render_kimono_ab.py",
            REVIEW_DIR / "kimono_variants",
            REVIEW_DIR / "kimono_ab_comparison.png",
        ):
            self.assertFalse(obsolete.exists(), f"Obsolete Version B / A-B residue must be absent: {obsolete}")
        for ui_file in (
            TOOLS_DIR / "preview_server.py",
            TOOLS_DIR / "preview" / "index.html",
            TOOLS_DIR / "preview" / "workbench.mjs",
        ):
            txt = ui_file.read_text(encoding="utf-8")
            for forbidden in ("tight_sleeve", "kimono_variants", "kimono_ab_comparison", "kimonoVariantBar"):
                self.assertNotIn(forbidden, txt, f"Obsolete A-B token {forbidden!r} found in {ui_file}")


# ---------------------------------------------------------------------------
# AC02: c001 cleanup, 14 KonoFan models, 6 protected models unchanged, 19 backups
# ---------------------------------------------------------------------------

class TestTask6C001Cleanup(unittest.TestCase):
    def test_ac02_c001_absent_14_konofan_models_6_protected_unchanged_and_19_backups(self):
        self.assertFalse(
            (CLASSIFIED_MEGUMIN / "04_Other_Source_FullBody").exists(),
            "04_Other_Source_FullBody must be completely removed",
        )
        models = sorted(CLASSIFIED_MEGUMIN.glob("*/*/*.model3.json"))
        by_cat = dict(sorted(collections.Counter(p.parent.parent.name for p in models).items()))
        self.assertEqual(len(models), 14, f"Expected 14 active KonoFan models, got {len(models)}")
        self.assertEqual(
            by_cat,
            {"01_Standard_Variants": 4, "02_Casual_Seasonal": 5, "03_Event_Limited": 5},
        )

        # School_Outfit + 5 native full-body models must be 100% SHA-256 unchanged
        for rel, expected_digest in PROTECTED_6_MODELS.items():
            mdir = CLASSIFIED_MEGUMIN / rel
            self.assertTrue(mdir.is_dir(), f"Protected model missing: {rel}")
            self.assertEqual(_tree_digest(mdir), expected_digest, f"R03 protected model modified: {rel}")

        # 19 c001 backup entries intact in task6_baseline
        manifest = _load_baseline_manifest()
        c001_items = {rel: meta for rel, meta in manifest.items() if "/Megumin_Kouma_FullBody_c001/" in rel}
        self.assertEqual(len(c001_items), 19, f"Expected 19 c001 backup files, got {len(c001_items)}")
        for rel, meta in c001_items.items():
            bak = BASELINE_DIR / meta["backup_file"]
            self.assertTrue(bak.is_file(), f"Missing c001 backup {bak}")
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o444)
            self.assertEqual(_sha256_file(bak), meta["sha256"], f"c001 backup hash mismatch {rel}")


# ---------------------------------------------------------------------------
# AC03: .moc3 zero-shift, §3.1 offsets, Core load, .model3.json, texture_01 spec & seam
# ---------------------------------------------------------------------------

class TestTask6Moc3ZeroShift(unittest.TestCase):
    def test_ac03_moc3_zero_shift_sot_writable_ranges_core_load_and_model3_json(self):
        manifest = _load_baseline_manifest()
        graft_mod = _load_tool_module("moc3_graft.py", "_task6_moc3_graft")
        self.assertTrue(hasattr(graft_mod, "FIXTURE_TABLE"), "moc3_graft.py must expose FIXTURE_TABLE")

        for mrel, fix in MOC3_FIXTURES.items():
            mdir = CLASSIFIED_MEGUMIN / mrel
            moc_path = mdir / fix["moc_name"]
            rel_moc = moc_path.relative_to(ROOT).as_posix()
            base_moc_path = BASELINE_DIR / manifest[rel_moc]["backup_file"]

            live_bytes = moc_path.read_bytes()
            base_bytes = base_moc_path.read_bytes()

            # 1. Length, Header+SOT (472B), CountInfo(23) byte-identical
            self.assertEqual(len(live_bytes), fix["size"], f"{mrel}: unexpected file size")
            self.assertEqual(len(live_bytes), len(base_bytes), f"{mrel}: file size changed vs baseline")
            self.assertEqual(live_bytes[:472], base_bytes[:472], f"{mrel}: Header or SOT(102) modified")

            parsed_live = _parse_moc3_v2(live_bytes)
            parsed_base = _parse_moc3_v2(base_bytes)
            self.assertEqual(parsed_live["count_info"], parsed_base["count_info"], f"{mrel}: CountInfo(23) modified")

            # 2. Parser offsets match design.md §3.1 fixture table & textureNo == 1
            for mid, (exp_ai, exp_v, exp_idx, exp_kfc, exp_tex, exp_do, exp_xys, exp_uv, exp_pi) in fix["meshes"].items():
                ml = parsed_live["meshes"][mid]
                self.assertEqual(
                    (ml["ai"], ml["v"], ml["idx"], ml["kfc"], ml["off_tex"], ml["off_do"], ml["off_xys"], ml["off_uv"], ml["off_idx"]),
                    (exp_ai, exp_v, exp_idx, exp_kfc, exp_tex, exp_do, exp_xys, exp_uv, exp_pi),
                    f"{mrel} {mid}: parser offsets diverged from §3.1 fixture table",
                )
                self.assertEqual(ml["tex_no"], 1, f"{mrel} {mid}: textureNo must be 1 after graft")

            # 2b. Verify allowlisted neutralized meshes (off_tex + off_uv ONLY) & local-XY meshes (off_xys ONLY)
            neut_fix = fix.get("neutralize_meshes", {})
            for mid, (exp_ai, exp_v, exp_idx, exp_kfc, exp_tex, exp_uv) in neut_fix.items():
                ml = parsed_live["meshes"][mid]
                self.assertEqual(
                    (ml["ai"], ml["v"], ml["idx"], ml["kfc"], ml["off_tex"], ml["off_uv"]),
                    (exp_ai, exp_v, exp_idx, exp_kfc, exp_tex, exp_uv),
                    f"{mrel} {mid}: neutralized mesh offsets diverged",
                )
                self.assertEqual(ml["tex_no"], 1, f"{mrel} {mid}: neutralized mesh must use textureNo=1")
                nuvs = struct.unpack_from(f"<{ml['v'] * 2}f", live_bytes, ml["off_uv"])
                self.assertTrue(
                    all(abs(v - (2.5 / 2048.0)) < 1e-5 for v in nuvs),
                    f"{mrel} {mid}: neutralized mesh UV must point to transparent corner (2.5/2048)",
                )

            lxy_fix = fix.get("local_xy_meshes", {})
            for mid, (exp_ai, exp_v, exp_idx, exp_kfc, exp_xys) in lxy_fix.items():
                ml = parsed_live["meshes"][mid]
                self.assertEqual(
                    (ml["ai"], ml["v"], ml["idx"], ml["kfc"], ml["off_xys"]),
                    (exp_ai, exp_v, exp_idx, exp_kfc, exp_xys),
                    f"{mrel} {mid}: local-XY mesh offsets diverged",
                )
                self.assertEqual(ml["tex_no"], 0, f"{mrel} {mid}: local-XY mesh must keep textureNo=0")

            # 3. Zero out-of-bounds byte diffs (allowlisted meshes + RC#3 drawOrder + Kimono DEFAULT params ONLY)
            extra_dos = EXTRA_ALLOWLISTED_DRAW_ORDERS.get(mrel, ())
            for emid, e_ai, e_kfc, e_kfi, e_off, e_from, e_to in extra_dos:
                em = parsed_live["meshes"][emid]
                self.assertEqual((em["ai"], em["kfc"]), (e_ai, e_kfc), f"{mrel} {emid}: meta mismatch")
                self.assertEqual(em["off_do"] + 4 * e_kfi, e_off, f"{mrel} {emid}: offset mismatch")
                base_val = struct.unpack_from("<f", base_bytes, e_off)[0]
                live_val = struct.unpack_from("<f", live_bytes, e_off)[0]
                self.assertAlmostEqual(base_val, e_from, places=4, msg=f"{mrel} {emid}: baseline DO != {e_from}")
                self.assertAlmostEqual(live_val, e_to, places=4, msg=f"{mrel} {emid}: live DO != {e_to}")
                # Ensure sibling kf0 drawOrder was NOT touched
                kf0_off = em["off_do"]
                self.assertEqual(
                    live_bytes[kf0_off : kf0_off + 4],
                    base_bytes[kf0_off : kf0_off + 4],
                    f"{mrel} {emid}: kf0 drawOrder unexpectedly modified",
                )

            extra_params = EXTRA_ALLOWLISTED_PARAM_DEFAULTS.get(mrel, ())
            for pid, p_pi, p_off, p_from, p_to in extra_params:
                pm = parsed_live["params"][pid]
                self.assertEqual((pm["pi"], pm["off_default"]), (p_pi, p_off), f"{mrel} {pid}: param offset mismatch")
                base_val = struct.unpack_from("<f", base_bytes, p_off)[0]
                live_val = struct.unpack_from("<f", live_bytes, p_off)[0]
                self.assertAlmostEqual(base_val, p_from, places=4, msg=f"{mrel} {pid}: baseline default != {p_from}")
                self.assertAlmostEqual(live_val, p_to, places=4, msg=f"{mrel} {pid}: live default != {p_to}")

            writable = _moc3_writable_ranges(
                parsed_live,
                list(fix["meshes"].keys()),
                extra_draw_orders=extra_dos,
                neutralize_mesh_ids=list(neut_fix.keys()),
                local_xy_mesh_ids=list(lxy_fix.keys()),
                extra_param_defaults=extra_params,
            )
            oob = _out_of_bounds_diff_bytes(base_bytes, live_bytes, writable)
            self.assertEqual(oob, [], f"{mrel}: out-of-bounds byte diff at offsets {[hex(x) for x in oob]}")

            # Cross-check moc3_graft.get_model_writable_intervals matches our independent allowlist
            if hasattr(graft_mod, "get_model_writable_intervals"):
                tool_parsed = graft_mod.parse_moc3(live_bytes)
                tool_intervals = graft_mod.get_model_writable_intervals(mrel, tool_parsed)
                oob_tool = _out_of_bounds_diff_bytes(base_bytes, live_bytes, tool_intervals)
                self.assertEqual(oob_tool, [], f"{mrel}: tool writable intervals missed diffs {oob_tool}")

            # 4. Cubism Core loads live & baseline with identical drawable/vertex/index counts
            core_live = _jsc_inspect_moc(moc_path)
            core_base = _jsc_inspect_moc(base_moc_path)
            self.assertEqual(core_live["count"], core_base["count"], f"{mrel}: drawable count changed")
            for dl, db in zip(core_live["drawables"], core_base["drawables"]):
                self.assertEqual(
                    (dl["id"], dl["vCount"], dl["iCount"]),
                    (db["id"], db["vCount"], db["iCount"]),
                    f"{mrel}: drawable metadata changed for {db['id']}",
                )

            # Verify Bath RC#3 ArtMesh18 drawOrder/renderOrder in Cubism Core under raised arms
            if mrel == "02_Casual_Seasonal/Megumin_Bath":
                core_arm = _jsc_inspect_moc(
                    moc_path,
                    param_overrides={"PARAM_ARM_L_ORDER": 1.0, "PARAM_ARM_R_ORDER": 1.0},
                )
                amap = {d["id"]: d for d in core_arm["drawables"]}
                self.assertAlmostEqual(amap["ArtMesh18"]["do"], 809.0, places=3)
                self.assertGreater(amap["ArtMesh18"]["ro"], amap["ArtMesh17"]["ro"])
                self.assertGreater(amap["ArtMesh18"]["ro"], amap["ArtMesh43"]["ro"])
                self.assertGreater(amap["ArtMesh51"]["ro"], amap["ArtMesh18"]["ro"])

            # 5. .model3.json only appends textures/texture_01.png, all other fields identical
            m3_path = next(mdir.glob("*.model3.json"))
            rel_m3 = m3_path.relative_to(ROOT).as_posix()
            base_m3_path = BASELINE_DIR / manifest[rel_m3]["backup_file"]
            live_m3 = json.loads(m3_path.read_text(encoding="utf-8"))
            base_m3 = json.loads(base_m3_path.read_text(encoding="utf-8"))
            self.assertEqual(
                live_m3["FileReferences"]["Textures"],
                ["textures/texture_00.png", "textures/texture_01.png"],
                f"{mrel}: .model3.json Textures mismatch",
            )
            base_m3["FileReferences"]["Textures"] = ["textures/texture_00.png", "textures/texture_01.png"]
            self.assertEqual(live_m3, base_m3, f"{mrel}: unexpected keys modified in .model3.json")

    def test_ac03_texture01_png_2048_rgba_blank_alpha_zero_and_seam_calibrate(self):
        for mrel, fix in MOC3_FIXTURES.items():
            mdir = CLASSIFIED_MEGUMIN / mrel
            tex1_path = mdir / "textures" / "texture_01.png"
            self.assertTrue(tex1_path.is_file(), f"Missing {tex1_path}")
            w, h, depth, ctype, rows = _decode_png_rgba(tex1_path)
            self.assertEqual((w, h, depth, ctype), (2048, 2048, 8, 6), f"{mrel}: texture_01 IHDR mismatch")

            # Build UV triangles (top-origin) from live .moc3 target PartFoot meshes
            moc_path = mdir / fix["moc_name"]
            buf = moc_path.read_bytes()
            parsed = _parse_moc3_v2(buf)
            uv_tris_px: list[tuple[float, float, float, float, float, float]] = []
            for mid in fix["meshes"]:
                m = parsed["meshes"][mid]
                uvs = struct.unpack_from(f"<{m['v'] * 2}f", buf, m["off_uv"])
                idxs = struct.unpack_from(f"<{m['idx']}h", buf, m["off_idx"])
                for t in range(0, len(idxs) - 2, 3):
                    a, b, c = idxs[t], idxs[t + 1], idxs[t + 2]
                    if a == b or b == c or a == c:
                        continue
                    uv_tris_px.append(
                        (
                            uvs[2 * a] * w,
                            uvs[2 * a + 1] * h,
                            uvs[2 * b] * w,
                            uvs[2 * b + 1] * h,
                            uvs[2 * c] * w,
                            uvs[2 * c + 1] * h,
                        )
                    )
            self.assertGreater(len(uv_tris_px), 0, f"{mrel}: no active UV triangles")
            nonzero, first_bad = _check_blank_area_alpha_zero(rows, w, h, uv_tris_px, bleed_px=8)
            self.assertEqual(
                nonzero,
                0,
                f"{mrel}: {nonzero} pixels outside UV triangles + 8px bleed have alpha != 0 (first={first_bad})",
            )

        # Verify seam_calibrate.py loads via spec_from_file_location and passes --models all (ΔRGB_mean <= 6.0)
        _load_tool_module("seam_calibrate.py", "_task6_seam_calibrate")
        proc = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "seam_calibrate.py"), "--models", "all"],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            timeout=180,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"seam_calibrate.py --models all failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}",
        )


# ---------------------------------------------------------------------------
# AC04: Standard 4 variants Option A shared texture, geometry, floor, asymmetry, palette
# ---------------------------------------------------------------------------

class TestTask6StandardOptionA(unittest.TestCase):
    def test_ac04_standard_4_shared_texture_geometry_floor_asymmetry_and_palette(self):
        tex_hashes = set()
        patch_signatures = []
        for mrel in STANDARD_4_RELS:
            fix = MOC3_FIXTURES[mrel]
            mdir = CLASSIFIED_MEGUMIN / mrel
            tex1 = mdir / "textures" / "texture_01.png"
            tex_hashes.add(_sha256_file(tex1))

            moc_path = mdir / fix["moc_name"]
            buf = moc_path.read_bytes()
            parsed = _parse_moc3_v2(buf)
            sig = []
            for mid in ("ArtMesh27", "ArtMesh63"):
                m = parsed["meshes"][mid]
                xy_b = buf[m["off_xys"][0] : m["off_xys"][0] + 8 * m["v"]]
                uv_b = buf[m["off_uv"] : m["off_uv"] + 8 * m["v"]]
                idx_b = buf[m["off_idx"] : m["off_idx"] + 2 * m["idx"]]
                sig.append((mid, xy_b, uv_b, idx_b))
            patch_signatures.append(sig)

            ins = _jsc_inspect_moc(moc_path, include_ids=("ArtMesh27", "ArtMesh63"))
            dmap = {d["id"]: d for d in ins["drawables"]}
            for mid in ("ArtMesh27", "ArtMesh63"):
                miny = dmap[mid]["bbox"][1]
                self.assertGreaterEqual(miny, FLOOR_MIN_Y, f"{mrel} {mid}: minY={miny} < {FLOOR_MIN_Y}")
                self.assertLessEqual(miny, FLOOR_MAX_Y, f"{mrel} {mid}: minY={miny} > {FLOOR_MAX_Y}")

        self.assertEqual(len(tex_hashes), 1, f"Standard 4 variants must share byte-identical texture_01.png: {tex_hashes}")
        for i in range(1, len(patch_signatures)):
            self.assertEqual(patch_signatures[i], patch_signatures[0], f"Standard variant #{i} patch geometry differs")

        # Rasterize Standard ArtMesh27 (-X right leg bandage) & ArtMesh63 (+X left leg stocking)
        std_dir = CLASSIFIED_MEGUMIN / STANDARD_4_RELS[0]
        std_moc = std_dir / MOC3_FIXTURES[STANDARD_4_RELS[0]]["moc_name"]
        ins = _jsc_inspect_moc(std_moc, include_ids=("ArtMesh27", "ArtMesh63"))
        dmap = {d["id"]: d for d in ins["drawables"]}
        w, h, _, _, rows = _decode_png_rgba(std_dir / "textures" / "texture_01.png")

        step = 3.0
        g27 = _rasterize_drawable_world_grid(dmap["ArtMesh27"], rows, w, h, step=step)
        g63 = _rasterize_drawable_world_grid(dmap["ArtMesh63"], rows, w, h, step=step)

        # Brightness asymmetry between knee and boot cuff (y in [-850, -520]): -X > 200, +X < 110
        l_pts = [(r, g, b) for (_, gy), (r, g, b, a) in g27.items() if a > 200 and -850.0 <= gy * step <= -520.0]
        r_pts = [(r, g, b) for (_, gy), (r, g, b, a) in g63.items() if a > 200 and -850.0 <= gy * step <= -520.0]
        self.assertGreater(len(l_pts), 50, "Insufficient opaque bandage samples on ArtMesh27")
        self.assertGreater(len(r_pts), 50, "Insufficient opaque stocking samples on ArtMesh63")

        l_lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in l_pts) / len(l_pts)
        r_lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in r_pts) / len(r_pts)
        self.assertGreater(l_lum, 200.0, f"Viewer-left (-X) bandage avg brightness {l_lum:.1f} <= 200 (mirrored?)")
        self.assertLess(r_lum, 110.0, f"Viewer-right (+X) stocking avg brightness {r_lum:.1f} >= 110 (mirrored?)")

        # Palette median checks (design.md §3.3 threshold: ΔRGB_mean <= 10.0)
        band_med = _median_rgb(l_pts)
        stock_med = _median_rgb(r_pts)
        self.assertLessEqual(
            _delta_rgb_mean(band_med, _hex_to_rgb("#F7F4F6")),
            10.0,
            f"Standard bandage median {band_med} drifted from #F7F4F6",
        )
        self.assertLessEqual(
            _delta_rgb_mean(stock_med, _hex_to_rgb("#5D4D5C")),
            10.0,
            f"Standard stocking median {stock_med} drifted from #5D4D5C",
        )

        # Boot cuff (bright yellow #EBC34F) & boot shaft (warm orange-brown #B4703A) on both legs
        for mid, grid in (("ArtMesh27", g27), ("ArtMesh63", g63)):
            cuff_d, cuff_med, cuff_y = _best_band_median_delta(
                grid, step, y_lo=-1120.0, y_hi=-820.0, band_h=45.0, target_hex="#EBC34F"
            )
            self.assertLessEqual(
                cuff_d,
                10.0,
                f"Standard {mid} yellow cuff ΔRGB_mean={cuff_d:.2f} > 10.0 (med={cuff_med} at y={cuff_y})",
            )
            shaft_pts = [(r, g, b) for (_, gy), (r, g, b, a) in grid.items() if a > 200 and -1600.0 <= gy * step <= -1140.0]
            self.assertGreater(len(shaft_pts), 50, f"Standard {mid}: insufficient boot shaft samples")
            shaft_med = _median_rgb(shaft_pts)
            shaft_d = _delta_rgb_mean(shaft_med, _hex_to_rgb("#B4703A"))
            self.assertLessEqual(
                shaft_d,
                10.0,
                f"Standard {mid} boot shaft median {shaft_med} ΔRGB_mean={shaft_d:.2f} > 10.0 vs #B4703A",
            )


# ---------------------------------------------------------------------------
# AC05: Winter W2 floor, independent slots, W2 palette, cloak/arm occlusion
# ---------------------------------------------------------------------------

class TestTask6WinterW2(unittest.TestCase):
    def test_ac05_winter_w2_floor_independent_slots_palette_and_occlusion(self):
        mrel = "02_Casual_Seasonal/Megumin_Winter_Outfit"
        fix = MOC3_FIXTURES[mrel]
        mdir = CLASSIFIED_MEGUMIN / mrel
        moc_path = mdir / fix["moc_name"]

        ins = _jsc_inspect_moc(moc_path, include_ids=("ArtMesh27", "ArtMesh57"))
        dmap = {d["id"]: d for d in ins["drawables"]}

        # 1. Floor minY in [-1813, -1783]
        for mid in ("ArtMesh27", "ArtMesh57"):
            miny = dmap[mid]["bbox"][1]
            self.assertGreaterEqual(miny, FLOOR_MIN_Y, f"Winter {mid}: minY={miny}")
            self.assertLessEqual(miny, FLOOR_MAX_Y, f"Winter {mid}: minY={miny}")

        # 2. Occlusion: ArtMesh143, ArtMesh88 (cloak), ArtMesh18, ArtMesh25 (arms) above legs
        leg_max_ro = max(dmap["ArtMesh27"]["ro"], dmap["ArtMesh57"]["ro"])
        for upper_id in ("ArtMesh143", "ArtMesh88", "ArtMesh18", "ArtMesh25"):
            self.assertGreater(
                dmap[upper_id]["ro"],
                leg_max_ro,
                f"Winter {upper_id} RO={dmap[upper_id]['ro']} must be above legs RO={leg_max_ro}",
            )

        # 3. Independent non-overlapping UV slots for left/right legs (so outer gold buckles don't mirror)
        def uv_x_range(d):
            us = [d["uvTop"][2 * v] for v in set(d["idx"])]
            return min(us), max(us)

        u27_min, u27_max = uv_x_range(dmap["ArtMesh27"])
        u57_min, u57_max = uv_x_range(dmap["ArtMesh57"])
        self.assertTrue(
            u27_max <= u57_min or u57_max <= u27_min,
            f"Winter ArtMesh27 ({u27_min:.3f}..{u27_max:.3f}) and ArtMesh57 ({u57_min:.3f}..{u57_max:.3f}) must have independent UV slots",
        )

        # 4. W2 Palette checks: black shorts -> bare legs -> cream sherpa cuff -> chocolate brown boots -> outer gold buckle
        w, h, _, _, rows = _decode_png_rgba(mdir / "textures" / "texture_01.png")
        step = 3.0
        for mid, is_left_viewer in (("ArtMesh27", True), ("ArtMesh57", False)):
            grid = _rasterize_drawable_world_grid(dmap[mid], rows, w, h, step=step)

            # Black tight shorts (#25232F) in upper thigh band
            shorts_d, shorts_med, _ = _best_band_median_delta(
                grid, step, y_lo=-160.0, y_hi=125.0, band_h=55.0, target_hex="#25232F"
            )
            self.assertLessEqual(shorts_d, 10.0, f"Winter {mid} shorts ΔRGB={shorts_d:.2f} > 10.0 (med={shorts_med})")

            # Bare leg (#FCEEE2) between shorts and boot cuff
            skin_d, skin_med, _ = _best_band_median_delta(
                grid, step, y_lo=-880.0, y_hi=-200.0, band_h=120.0, target_hex="#FCEEE2"
            )
            self.assertLessEqual(skin_d, 10.0, f"Winter {mid} bare leg ΔRGB={skin_d:.2f} > 10.0 (med={skin_med})")

            # Fluffy cream sherpa fur cuff (#F3ECDF)
            cuff_d, cuff_med, cuff_y = _best_band_median_delta(
                grid, step, y_lo=-1320.0, y_hi=-860.0, band_h=45.0, target_hex="#F3ECDF"
            )
            self.assertLessEqual(
                cuff_d, 10.0, f"Winter {mid} cream sherpa cuff ΔRGB={cuff_d:.2f} > 10.0 (med={cuff_med} at y={cuff_y})"
            )

            # Deep chocolate brown winter boot (#5A332B)
            boot_d, boot_med, boot_y = _best_band_median_delta(
                grid, step, y_lo=-1740.0, y_hi=-1180.0, band_h=120.0, target_hex="#5A332B"
            )
            self.assertLessEqual(
                boot_d, 10.0, f"Winter {mid} chocolate boot ΔRGB={boot_d:.2f} > 10.0 (med={boot_med} at y={boot_y})"
            )

            # Outer metallic gold buckle (#D9A93F) just below fur cuff on outer edge of boot
            band_xs = [gx * step for (gx, gy), (_, _, _, a) in grid.items() if a > 200 and -1420.0 <= gy * step <= -1020.0]
            self.assertTrue(band_xs, f"Winter {mid}: no pixels in buckle y-band")
            bx_min, bx_max = min(band_xs), max(band_xs)
            bx_mid = 0.5 * (bx_min + bx_max)
            gold_outer = []
            for (gx, gy), (r, g, b, a) in grid.items():
                if a <= 200:
                    continue
                wx, wy = gx * step, gy * step
                if not (-1440.0 <= wy <= -1000.0):
                    continue
                on_outer = (wx <= bx_mid) if is_left_viewer else (wx >= bx_mid)
                if on_outer and r >= 150 and g >= 105 and b <= 115 and (r - b) >= 55:
                    gold_outer.append((r, g, b))
            self.assertGreaterEqual(
                len(gold_outer),
                4,
                f"Winter {mid}: outer gold buckle not detected on outer edge (found {len(gold_outer)} gold samples)",
            )


# ---------------------------------------------------------------------------
# AC06: Swimsuit & Bath barefoot floor, #FDEEE2 palette, zero seam gap rows, occlusion
# ---------------------------------------------------------------------------

class TestTask6SwimsuitBathBarefoot(unittest.TestCase):
    def test_ac06_swimsuit_and_bath_floor_skin_palette_zero_seam_gap_and_occlusion(self):
        cases = (
            ("02_Casual_Seasonal/Megumin_Swimsuit", ("ArtMesh27", "ArtMesh33"), ("ArtMesh57", "ArtMesh56")),
            ("02_Casual_Seasonal/Megumin_Bath", ("ArtMesh27", "ArtMesh63"), ("ArtMesh82",)),
        )
        step = 2.0
        for mrel, leg_ids, upper_ids in cases:
            fix = MOC3_FIXTURES[mrel]
            mdir = CLASSIFIED_MEGUMIN / mrel
            moc_path = mdir / fix["moc_name"]

            ins = _jsc_inspect_moc(moc_path, include_ids=leg_ids)
            dmap = {d["id"]: d for d in ins["drawables"]}

            # 1. Floor minY & occlusion renderOrder
            leg_max_ro = max(dmap[lid]["ro"] for lid in leg_ids)
            for lid in leg_ids:
                miny = dmap[lid]["bbox"][1]
                self.assertGreaterEqual(miny, FLOOR_MIN_Y, f"{mrel} {lid}: minY={miny}")
                self.assertLessEqual(miny, FLOOR_MAX_Y, f"{mrel} {lid}: minY={miny}")
            for uid in upper_ids:
                self.assertGreater(
                    dmap[uid]["ro"],
                    leg_max_ro,
                    f"{mrel} {uid} RO={dmap[uid]['ro']} must be above legs RO={leg_max_ro}",
                )

            # 2. #FDEEE2 skin palette & 0 transparent gap rows across thigh seam band y in [-780, -640]
            w, h, _, _, rows = _decode_png_rgba(mdir / "textures" / "texture_01.png")
            for lid in leg_ids:
                grid = _rasterize_drawable_world_grid(dmap[lid], rows, w, h, step=step)
                skin_pts = [
                    (r, g, b)
                    for (_, gy), (r, g, b, a) in grid.items()
                    if a > 200 and -1480.0 <= gy * step <= -640.0
                ]
                self.assertGreater(len(skin_pts), 100, f"{mrel} {lid}: insufficient bare leg skin samples")
                skin_med = _median_rgb(skin_pts)
                self.assertLessEqual(
                    _delta_rgb_mean(skin_med, _hex_to_rgb("#FDEEE2")),
                    10.0,
                    f"{mrel} {lid} skin median {skin_med} drifted from #FDEEE2",
                )

                # Zero transparent gap rows across thigh seam band [-780, -640]
                opaque_gys = {gy for (_, gy), (_, _, _, a) in grid.items() if a > 200}
                gy_lo = int(math.ceil(-780.0 / step))
                gy_hi = int(math.floor(-640.0 / step))
                gap_rows = [gy * step for gy in range(gy_lo, gy_hi + 1) if gy not in opaque_gys]
                self.assertEqual(
                    gap_rows,
                    [],
                    f"{mrel} {lid}: transparent gap rows across thigh seam band: {gap_rows[:10]}",
                )


# ---------------------------------------------------------------------------
# AC07: Kimono capacities, 9 keyforms of ArtMesh210, hakama fidelity, no exposed tabi, palette
# ---------------------------------------------------------------------------

class TestTask6KimonoTabiZori(unittest.TestCase):
    def test_ac07_kimono_capacities_9_keyforms_hakama_fidelity_no_exposed_tabi_and_palette(self):
        mrel = "03_Event_Limited/Megumin_New_Year_Kimono"
        fix = MOC3_FIXTURES[mrel]
        mdir = CLASSIFIED_MEGUMIN / mrel
        moc_path = mdir / fix["moc_name"]
        manifest = _load_baseline_manifest()
        base_moc_path = BASELINE_DIR / manifest[moc_path.relative_to(ROOT).as_posix()]["backup_file"]

        live_buf = moc_path.read_bytes()
        base_buf = base_moc_path.read_bytes()
        parsed_live = _parse_moc3_v2(live_buf)
        parsed_base = _parse_moc3_v2(base_buf)

        # 1. Capacities 20/20/19 & 66 unchanged
        for mid, exp_v in (("ArtMesh208", 20), ("ArtMesh209", 20), ("ArtMesh210", 19)):
            self.assertEqual(parsed_live["meshes"][mid]["v"], exp_v)
            self.assertEqual(parsed_live["meshes"][mid]["idx"], 66)
            self.assertEqual(parsed_base["meshes"][mid]["v"], exp_v)
            self.assertEqual(parsed_base["meshes"][mid]["idx"], 66)

        # 2. All 9 keyforms of ArtMesh210 rewritten with valid finite coords & Core-loadable
        m210 = parsed_live["meshes"]["ArtMesh210"]
        self.assertEqual(m210["kfc"], 9, "ArtMesh210 must retain 9 keyforms")
        for k, off in enumerate(m210["off_xys"]):
            live_xy = struct.unpack_from("<38f", live_buf, off)
            base_xy = struct.unpack_from("<38f", base_buf, off)
            self.assertTrue(all(math.isfinite(v) for v in live_xy), f"ArtMesh210 kf {k} has non-finite coords")
            self.assertNotEqual(live_xy, base_xy, f"ArtMesh210 kf {k} was not rewritten")

        # 3. Default pose Core load & floor minY in [-1813, -1783]
        ins_live = _jsc_inspect_moc(moc_path, include_ids=("ArtMesh208", "ArtMesh209", "ArtMesh210"))
        ins_base = _jsc_inspect_moc(base_moc_path, include_ids=("ArtMesh208", "ArtMesh209", "ArtMesh210"))
        d_live = {d["id"]: d for d in ins_live["drawables"]}
        d_base = {d["id"]: d for d in ins_base["drawables"]}

        for mid in ("ArtMesh208", "ArtMesh209"):
            miny = d_live[mid]["bbox"][1]
            self.assertGreaterEqual(miny, FLOOR_MIN_Y, f"Kimono {mid}: minY={miny}")
            self.assertLessEqual(miny, FLOOR_MAX_Y, f"Kimono {mid}: minY={miny}")
        self.assertGreaterEqual(ins_live["minYDefault"], FLOOR_MIN_Y)
        self.assertLessEqual(ins_live["minYDefault"], FLOOR_MAX_Y)

        # 4. Hakama fidelity vs texture_00 (ΔRGB_mean <= 6.0) & 0 tabi pixels exposed above y > -1451
        w0, h0, _, _, rows0 = _decode_png_rgba(mdir / "textures" / "texture_00.png")
        w1, h1, _, _, rows1 = _decode_png_rgba(mdir / "textures" / "texture_01.png")

        step = 3.0
        sum_b = [0.0, 0.0, 0.0]
        sum_l = [0.0, 0.0, 0.0]
        common_n = 0
        exposed_tabi = 0

        foot_grids = {}
        for mid in ("ArtMesh208", "ArtMesh209", "ArtMesh210"):
            g_base = _rasterize_drawable_world_grid(
                d_base[mid], rows0, w0, h0, step=step, y_min_clip=-1451.0, y_max_clip=-900.0
            )
            g_live = _rasterize_drawable_world_grid(
                d_live[mid], rows1, w1, h1, step=step, y_min_clip=-1820.0, y_max_clip=-900.0
            )
            foot_grids[mid] = g_live
            for coord, (rb, gb, bb, ab) in g_base.items():
                if ab <= 200:
                    continue
                wy = coord[1] * step
                lp = g_live.get(coord)
                if lp is None or lp[3] <= 200:
                    continue
                rl, gl, bl, _ = lp
                if -1451.0 <= wy <= -1331.0:
                    sum_b[0] += rb
                    sum_b[1] += gb
                    sum_b[2] += bb
                    sum_l[0] += rl
                    sum_l[1] += gl
                    sum_l[2] += bl
                    common_n += 1
                # Above hakama hem (y > -1445): dark navy baseline hakama must not turn into bright white tabi
                if wy > -1445.0 and max(rb, gb, bb) < 160 and rl > 210 and gl > 210 and bl > 210:
                    exposed_tabi += 1

        self.assertGreater(common_n, 200, "Insufficient common hakama samples in [-1451, -1331]")
        mean_b = (sum_b[0] / common_n, sum_b[1] / common_n, sum_b[2] / common_n)
        mean_l = (sum_l[0] / common_n, sum_l[1] / common_n, sum_l[2] / common_n)
        hakama_delta = _delta_rgb_mean(mean_b, mean_l)
        self.assertLessEqual(
            hakama_delta,
            6.0,
            f"Kimono hakama fidelity ΔRGB_mean={hakama_delta:.2f} > 6.0 (base={mean_b}, live={mean_l})",
        )
        self.assertEqual(exposed_tabi, 0, f"Kimono has {exposed_tabi} white tabi pixels exposed above y > -1445")

        # 5. White tabi (#F7F6F3) and straw zori (#D9B98C) + red hanao (#C0283F) below y < -1451 on 208 & 209
        for mid in ("ArtMesh208", "ArtMesh209"):
            grid = foot_grids[mid]
            tabi_pts = [
                (r, g, b)
                for (_, gy), (r, g, b, a) in grid.items()
                if a > 200 and -1750.0 <= gy * step <= -1460.0 and r > 205 and g > 205 and b > 200
            ]
            self.assertGreaterEqual(len(tabi_pts), 40, f"Kimono {mid}: white tabi region missing ({len(tabi_pts)} px)")
            tabi_med = _median_rgb(tabi_pts)
            self.assertLessEqual(
                _delta_rgb_mean(tabi_med, _hex_to_rgb("#F7F6F3")),
                10.0,
                f"Kimono {mid} tabi median {tabi_med} drifted from #F7F6F3",
            )

            zori_pts = [
                (r, g, b)
                for (_, gy), (r, g, b, a) in grid.items()
                if a > 200 and -1813.0 <= gy * step <= -1550.0 and r > 155 and g > 125 and b < 175 and (r - b) >= 35
            ]
            self.assertGreaterEqual(len(zori_pts), 15, f"Kimono {mid}: straw zori region missing ({len(zori_pts)} px)")

            hanao_pts = [
                (r, g, b)
                for (_, gy), (r, g, b, a) in grid.items()
                if a > 200 and -1813.0 <= gy * step <= -1550.0 and r > 125 and (r - g) >= 45 and (r - b) >= 35
            ]
            self.assertGreaterEqual(len(hanao_pts), 12, f"Kimono {mid}: red hanao strap missing ({len(hanao_pts)} px)")


# ---------------------------------------------------------------------------
# AC08: Full-motion Cubism Core validation across all 14 models
# ---------------------------------------------------------------------------

class TestTask6FullMotionValidation(unittest.TestCase):
    @staticmethod
    def _load_validate_report() -> dict:
        _load_tool_module("cubism_validate.py", "_task6_cubism_validate")
        report_path = pathlib.Path("/tmp/megumin_task6_validate.json")
        if not report_path.is_file():
            subprocess.run(
                [
                    sys.executable,
                    str(TOOLS_DIR / "cubism_validate.py"),
                    "--models",
                    "all",
                    "--fps",
                    "10",
                    "--report",
                    str(report_path),
                ],
                cwd=str(ROOT),
                text=True,
                capture_output=True,
                timeout=300,
            )
        if not report_path.is_file():
            raise AssertionError(f"Missing validation report: {report_path}")
        return json.loads(report_path.read_text(encoding="utf-8"))

    def test_ac08_14_models_zero_nan_flip_stretch_order_jump_and_13_full_pass(self):
        data = self._load_validate_report()
        self.assertGreaterEqual(float(data.get("fps", 0)), 10.0)
        models = data.get("models", [])
        self.assertEqual(len(models), 14, f"Expected 14 validated models, got {len(models)}")

        by_id = {m["id"]: m for m in models}
        disk_models = sorted(CLASSIFIED_MEGUMIN.glob("*/*/*.model3.json"))
        self.assertEqual(len(disk_models), 14)

        for m3 in disk_models:
            mdir = m3.parent
            mid = mdir.name
            self.assertIn(mid, by_id, f"Missing {mid} in validate report")
            entry = by_id[mid]
            self.assertEqual(entry["nan"], 0, f"{mid}: NaN/Inf detected")
            self.assertEqual(entry["flipped"], 0, f"{mid}: flipped triangles detected")
            self.assertEqual(entry["stretch_violations"], 0, f"{mid}: stretch violations detected")
            self.assertEqual(entry["order_violations"], 0, f"{mid}: renderOrder violations detected")

            req_motions = [
                p.name
                for p in sorted((mdir / "motions").glob("*.motion3.json"))
                if p.name.startswith(("00_", "20_Expression_"))
            ]
            self.assertGreaterEqual(
                entry["motions_checked"],
                len(req_motions),
                f"{mid}: checked {entry['motions_checked']} motions < required {len(req_motions)}",
            )
            self.assertGreater(entry["frames"], 0)

            if entry["assert_floor_band"]:
                self.assertGreaterEqual(entry["min_y_default"], FLOOR_MIN_Y, f"{mid} default minY too low")
                self.assertLessEqual(entry["min_y_default"], FLOOR_MAX_Y, f"{mid} default minY too high")

            if mid != "Megumin_New_Year_Kimono":
                self.assertTrue(entry["passed"], f"{mid} failed AC08: {entry.get('failures')}")

        # Kimono frame-to-frame jump <= 40px must always pass
        kimono = by_id["Megumin_New_Year_Kimono"]
        ex = kimono.get("extrapolation")
        self.assertIsNotNone(ex, "Kimono extrapolation metrics missing")
        self.assertEqual(ex["jump_violations"], 0, f"Kimono jump violations: {ex}")
        self.assertLessEqual(ex["max_jump_seen"], 40.0)

        # Cross-arm & Cubism 4 motion-order totals in AC08 report
        totals = data.get("totals") or {}
        self.assertEqual(totals.get("cross_arm_violations"), 0, f"cross_arm_violations != 0: {totals}")
        self.assertEqual(totals.get("enforced_unsorted_motions"), 0, f"enforced_unsorted_motions != 0: {totals}")
        self.assertEqual(totals.get("enforced_arm_order_0_motions"), 0, f"enforced_arm_order_0_motions != 0: {totals}")
        self.assertEqual(totals.get("native_r03_raw_unsorted_motions"), 101)
        self.assertEqual(totals.get("native_r03_raw_arm_order_0_motions"), 25)

        bath = by_id["Megumin_Bath"]
        self.assertGreater(bath.get("cross_arm_checked_frames", 0), 0)
        self.assertEqual(bath.get("cross_arm_violations"), 0)
        probe = bath.get("cross_arm_probe") or {}
        self.assertTrue(probe.get("ok"), f"Bath cross_arm_probe failed: {probe}")
        self.assertAlmostEqual(float(probe["above"]["drawOrder"]), 809.0, places=3)

    def test_ac08_cubism4_motion_order_resting_arm_05_and_bath_cross_arm(self):
        """Independently verify RC#1 (Curves order) & RC#2 (5-motion 0.5 arm order) across School + target-8."""
        adapt_mod = _load_tool_module("motion_adapt.py", "_task6_motion_adapt")

        # 1. All 9 models (School_Outfit + 8 targets): 0 unsorted Curves, 0 resting-hand arm_order < 0.5
        checked_files = 0
        checked_arm5 = 0
        for mrel in ENFORCED_MOTION_9_RELS:
            mdir = CLASSIFIED_MEGUMIN / mrel
            for mp in sorted((mdir / "motions").glob("*.motion3.json")):
                checked_files += 1
                raw_data = json.loads(mp.read_text(encoding="utf-8"))
                ok_ord, bad_idx, dropped = _check_cubism4_curves_order(raw_data)
                self.assertTrue(
                    ok_ord,
                    f"{mrel}/motions/{mp.name}: unsorted Curves at idx={bad_idx} (dropped={dropped})",
                )
                tool_ok, tool_idx, tool_drop = adapt_mod.check_motion_cubism4_order(raw_data)
                self.assertEqual((tool_ok, tool_idx, tool_drop), (True, None, 0))

                ok_arm, bad_params = _check_resting_arm_order(raw_data, mp.name)
                self.assertTrue(
                    ok_arm,
                    f"{mrel}/motions/{mp.name}: resting-hand PARAM_ARM_*_ORDER < 0.5 for {bad_params}",
                )
                if mp.name in ARM_ORDER_05_MOTIONS:
                    checked_arm5 += 1

        self.assertGreaterEqual(checked_files, 279)
        self.assertEqual(checked_arm5, 45, f"Expected 9x5=45 resting-hand motions verified, got {checked_arm5}")

        # 2. Verify normalize_motion_dict is non-mutating & idempotent on a raw native-5 unsorted motion
        ev_skill = (
            CLASSIFIED_MEGUMIN
            / "03_Event_Limited/Megumin_Evening_Dress_Star_Show/motions/00_Skill_01.motion3.json"
        )
        orig_doc = json.loads(ev_skill.read_text(encoding="utf-8"))
        orig_snapshot = json.dumps(orig_doc, sort_keys=True)
        norm_doc, stats = adapt_mod.normalize_motion_dict(orig_doc, ev_skill.name)
        self.assertEqual(json.dumps(orig_doc, sort_keys=True), orig_snapshot, "normalize_motion_dict mutated input")
        self.assertTrue(stats["was_unsorted"])
        self.assertTrue(stats["changed"])
        self.assertEqual(_check_cubism4_curves_order(norm_doc), (True, None, 0))
        norm_doc2, stats2 = adapt_mod.normalize_motion_dict(norm_doc, ev_skill.name)
        self.assertFalse(stats2["changed"], "normalize_motion_dict is not idempotent")
        self.assertEqual(norm_doc, norm_doc2)

        # 3. Verify Kimono 00_Wait_01 idle pose is synchronized 1:1 with Megumin_School_Outfit (iconic right-hand-on-hip
        #    akimbo + hanging left arm with relaxed kimono L_06 hand) & all other claw-free poses stay live & idempotent
        kim_rel = "03_Event_Limited/Megumin_New_Year_Kimono"
        kim_wait = CLASSIFIED_MEGUMIN / kim_rel / "motions/00_Wait_01.motion3.json"
        sch_wait = CLASSIFIED_MEGUMIN / "02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Wait_01.motion3.json"
        kw_doc = json.loads(kim_wait.read_text(encoding="utf-8"))
        sw_doc = json.loads(sch_wait.read_text(encoding="utf-8"))
        kw_segs = {c["Id"]: c.get("Segments") for c in kw_doc.get("Curves", []) if c.get("Target") == "Parameter"}
        sw_segs = {c["Id"]: c.get("Segments") for c in sw_doc.get("Curves", []) if c.get("Target") == "Parameter"}
        for sync_pid in (
            "PARAM_SHOULDER_R_ROTATE",
            "PARAM_ARM_R_ROTATE",
            "PARAM_HAND_R_ROTATE",
            "PARAM_ARM_R_ORDER",
            "PARAM_HAND_R_09",
            "PARAM_SHOULDER_L_ROTATE",
            "PARAM_ARM_L_ROTATE",
            "PARAM_ARM_L_ORDER",
            "PARAM_BODY_ANGLE_X",
            "PARAM_BODY_ANGLE_Z",
            "PARAM_BREATH",
        ):
            self.assertEqual(
                kw_segs[sync_pid],
                sw_segs[sync_pid],
                f"Kimono 00_Wait_01 {sync_pid} must stay 1:1 synchronized with Megumin_School_Outfit",
            )
        kw_curves = {
            c["Id"]: _motion_curve_values(c.get("Segments") or [])
            for c in kw_doc.get("Curves", [])
            if c.get("Target") == "Parameter"
        }
        self.assertAlmostEqual(min(kw_curves["PARAM_SHOULDER_R_ROTATE"]), -24.0, places=3)
        self.assertAlmostEqual(max(kw_curves["PARAM_ARM_R_ROTATE"]), 15.0, places=3)
        self.assertGreaterEqual(min(kw_curves["PARAM_HAND_R_09"]), 0.99, "Kimono 00_Wait_01 must use akimbo HAND_R_09")
        self.assertGreaterEqual(min(kw_curves["PARAM_HAND_L_06"]), 0.99, "Kimono 00_Wait_01 must use relaxed hanging HAND_L_06")
        self.assertLessEqual(max(kw_curves["PARAM_HAND_L_01"]), 0.01, "Kimono 00_Wait_01 must not activate stiff outward HAND_L_01")
        self.assertGreaterEqual(min(kw_curves["PARAM_HAND_L_ROTATE"]), 3.0)
        for claw_free in ("00_Happy_01.motion3.json", "00_Happy_02.motion3.json", "00_Pride_01.motion3.json", "00_Serious_01.motion3.json", "00_Skill_02.motion3.json"):
            cdoc = json.loads((CLASSIFIED_MEGUMIN / kim_rel / "motions" / claw_free).read_text(encoding="utf-8"))
            ccurves = {
                c["Id"]: _motion_curve_values(c.get("Segments") or [])
                for c in cdoc.get("Curves", [])
                if c.get("Target") == "Parameter"
            }
            self.assertLessEqual(max(ccurves["PARAM_HAND_R_09"]), 0.01, f"Kimono {claw_free} still activates splayed HAND_R_09")
            self.assertLessEqual(max(ccurves["PARAM_HAND_L_09"]), 0.01, f"Kimono {claw_free} still activates splayed HAND_L_09")
        kw_norm2, kw_stats2 = adapt_mod.normalize_motion_dict(kw_doc, kim_wait.name, model_rel=kim_rel)
        self.assertFalse(kw_stats2["changed"], "Kimono furisode normalize_motion_dict is not idempotent")
        self.assertEqual(kw_doc, kw_norm2)

    def test_ac08_kimono_warp_extrapolation_band_decision_gate(self):
        """Strict design.md §4.2/§4.3 Kimono [-1840, -1755] band check (never weakened before Hold-Point ruling)."""
        data = self._load_validate_report()
        by_id = {m["id"]: m for m in data.get("models", [])}
        kimono = by_id["Megumin_New_Year_Kimono"]
        ex = kimono["extrapolation"]
        self.assertEqual(
            ex["band_violations"],
            0,
            f"design.md §4.3 Kimono Hold-Point Decision Gate triggered: band_violations={ex['band_violations']}, "
            f"min_y_seen={ex['min_y_seen']} vs [-1840, -1755], max_jump_seen={ex['max_jump_seen']}",
        )
        self.assertGreaterEqual(ex["min_y_seen"], -1840.0)
        self.assertLessEqual(ex["max_y_seen"], -1755.0)
        self.assertTrue(data.get("all_passed"), f"cubism_validate report not all_passed: {data.get('totals')}")
        self.assertFalse(data.get("kimono_decision_gate_triggered"))


# ---------------------------------------------------------------------------
# AC09: Deterministic offline review sheets & report.json schema
# ---------------------------------------------------------------------------

class TestTask6ReviewSheets(unittest.TestCase):
    def test_ac09_review_sheets_png_headers_report_schema_and_determinism(self):
        _load_tool_module("render_sheets.py", "_task6_render_sheets")
        expected_pngs = ("before_after_8.png", "overview_14.png", "motion_8x5.png")
        for fname in expected_pngs:
            p = REVIEW_DIR / fname
            self.assertTrue(p.is_file(), f"Missing review sheet: {p}")
            w, h, depth, ctype = _read_png_ihdr(p)
            self.assertEqual((depth, ctype), (8, 6), f"{fname}: expected 8-bit RGBA PNG")
            self.assertGreaterEqual(w, 1200, f"{fname}: unexpectedly narrow ({w}px)")
            self.assertGreaterEqual(h, 900, f"{fname}: unexpectedly short ({h}px)")

        rpath = REVIEW_DIR / "report.json"
        self.assertTrue(rpath.is_file(), f"Missing {rpath}")
        report = json.loads(rpath.read_text(encoding="utf-8"))
        self.assertEqual(report.get("task"), "task6")
        self.assertEqual(report.get("generated_by"), "tools/task6/render_sheets.py")
        self.assertEqual(report.get("floor_band"), [-1813, -1783])
        self.assertAlmostEqual(float(report.get("floor_target_y")), -1798.0, places=3)

        models = report.get("models", [])
        self.assertEqual(len(models), 14, f"report.json must cover 14 models, got {len(models)}")
        by_id = {m["id"]: m for m in models}
        patched_ids = {fix["id"] for fix in MOC3_FIXTURES.values()}
        floor_assert_ids = patched_ids | {"Megumin_School_Outfit"}

        for mid in floor_assert_ids:
            m = by_id[mid]
            self.assertTrue(m["assert_floor_band"], f"{mid} must have assert_floor_band=True")
            self.assertGreaterEqual(m["min_y_default"], FLOOR_MIN_Y, f"{mid} min_y_default out of band")
            self.assertLessEqual(m["min_y_default"], FLOOR_MAX_Y, f"{mid} min_y_default out of band")
            self.assertAlmostEqual(m["floor_align_dy"], -1798.0 - m["min_y_default"], delta=0.15)
            if mid in patched_ids:
                self.assertTrue(m["patched"])
                self.assertIsNotNone(m.get("delta_rgb_mean"))
                self.assertLessEqual(float(m["delta_rgb_mean"]), 6.0, f"{mid} delta_rgb_mean > 6.0")

        for mid in NATIVE_5_IDS:
            m = by_id[mid]
            self.assertFalse(m["patched"])
            self.assertFalse(m["assert_floor_band"], f"{mid} native full-body must have assert_floor_band=False")
            self.assertTrue(math.isfinite(float(m["min_y_default"])), f"{mid} missing raw min_y_default")
            self.assertAlmostEqual(m["floor_align_dy"], -1798.0 - float(m["min_y_default"]), delta=0.15)

        # Determinism check: re-run render_sheets.py into a temp dir and assert exact SHA-256 match for all 4 files
        with tempfile.TemporaryDirectory(prefix="t6_det_") as td:
            proc = subprocess.run(
                [sys.executable, str(TOOLS_DIR / "render_sheets.py"), "--out", td],
                cwd=str(ROOT),
                text=True,
                capture_output=True,
                timeout=240,
            )
            self.assertEqual(proc.returncode, 0, f"render_sheets.py failed:\n{proc.stdout}\n{proc.stderr}")
            self.assertIn("TASK6_RENDER_SHEETS_OK", proc.stdout)
            for fname in (*expected_pngs, "report.json"):
                live_sha = _sha256_file(REVIEW_DIR / fname)
                rerun_sha = _sha256_file(pathlib.Path(td) / fname)
                self.assertEqual(live_sha, rerun_sha, f"Non-deterministic output detected for {fname}")


# ---------------------------------------------------------------------------
# AC10: Independent :8796 preview server route whitelist, port refusal, 404 & 405
# ---------------------------------------------------------------------------

class TestTask6PreviewServer(unittest.TestCase):
    def test_ac10_preview_server_whitelist_port_refusal_404_traversal_and_405(self):
        prev_mod = _load_tool_module("preview_server.py", "_task6_preview_server")

        # 1. Hard refusal of production ports 8790 & 18761 (and non-loopback host)
        for bad_port in (8790, 18761):
            with self.assertRaises(ValueError):
                prev_mod.validate_bind_args("127.0.0.1", bad_port)
            proc = subprocess.run(
                [sys.executable, str(TOOLS_DIR / "preview_server.py"), "--host", "127.0.0.1", "--port", str(bad_port)],
                cwd=str(ROOT),
                text=True,
                capture_output=True,
                timeout=15,
            )
            self.assertNotEqual(proc.returncode, 0, f"preview_server.py must refuse port {bad_port}")

        with self.assertRaises(ValueError):
            prev_mod.validate_bind_args("0.0.0.0", 8796)

        handler_cls = prev_mod.PreviewRequestHandler

        # 2. Whitelisted GET & HEAD routes return 200
        st, hdrs, body = _fake_http_request(handler_cls, "GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", hdrs.get("content-type", ""))
        self.assertIn(b"<!DOCTYPE html", body[:64])

        st, _h, body = _fake_http_request(handler_cls, "HEAD", "/")
        self.assertEqual(st, 200)
        self.assertEqual(body, b"")

        st, _h, body = _fake_http_request(handler_cls, "GET", "/preview/workbench.mjs")
        self.assertEqual(st, 200)
        self.assertGreater(len(body), 100)
        wb_txt = body.decode("utf-8")
        for token in ("stopAllMotions", "setIsLoopFadeIn", "setFadeOutTime(0)", "setFadeInTime(0)", "00_Skill_02"):
            self.assertIn(token, wb_txt, f"workbench.mjs missing playback parity safeguard: {token}")

        st, _h, body = _fake_http_request(handler_cls, "GET", "/api/models")
        self.assertEqual(st, 200)
        api_obj = json.loads(body.decode("utf-8"))
        self.assertEqual(api_obj["count"], 14)
        self.assertEqual(len(api_obj["models"]), 14)
        self.assertEqual(sum(1 for m in api_obj["models"] if m["patched"]), 8)
        self.assertNotIn("kimono_ab_sheet_url", api_obj)
        for m in api_obj["models"]:
            self.assertNotIn("kimono_variants", m)

        for vf in ("live2dcubismcore.min.js", "pixi.min.js", "cubism4.min.js"):
            st, _h, body = _fake_http_request(handler_cls, "GET", f"/vendor/{vf}")
            self.assertEqual(st, 200, f"/vendor/{vf} failed")
            self.assertGreater(len(body), 1000)

        st, _h, body = _fake_http_request(handler_cls, "GET", "/models/Megumin_Standard/textures/texture_00.png")
        self.assertEqual(st, 200)
        self.assertEqual(body[:8], PNG_SIG)

        st, _h, body = _fake_http_request(handler_cls, "GET", "/baseline/Megumin_Standard/model.model3.json")
        self.assertEqual(st, 200)
        bm3 = json.loads(body.decode("utf-8"))
        self.assertEqual(bm3["FileReferences"]["Moc"], "moc")
        self.assertEqual(bm3["FileReferences"]["Textures"], ["/models/Megumin_Standard/textures/texture_00.png"])

        st, _h, body = _fake_http_request(handler_cls, "GET", "/baseline/Megumin_Standard/moc")
        self.assertEqual(st, 200)
        self.assertEqual(body[:4], b"MOC3")

        for rev_png in ("before_after_8.png", "overview_14.png", "motion_8x5.png"):
            st, _h, body = _fake_http_request(handler_cls, "GET", f"/review/{rev_png}")
            self.assertEqual(st, 200, f"/review/{rev_png} failed")
            self.assertEqual(body[:8], PNG_SIG)
        st, _h, body = _fake_http_request(handler_cls, "GET", "/review/report.json")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body.decode("utf-8")).get("task"), "task6")

        # 2b. Verify in-memory normalization for all 5 R03-protected native models & Maid 0x14E1C fix (ZERO disk writes)
        # Target-8 on-disk normalized motion smoke check
        st, _h, body = _fake_http_request(handler_cls, "GET", "/models/Megumin_No_Hat_or_Cape/motions/00_Skill_01.motion3.json")
        self.assertEqual(st, 200)
        self.assertEqual(_check_cubism4_curves_order(json.loads(body.decode("utf-8"))), (True, None, 0))
        st, _h, body = _fake_http_request(handler_cls, "GET", "/models/Megumin_No_Hat_or_Cape/motions/00_Wait_01.motion3.json")
        self.assertEqual(st, 200)
        w_nohat = json.loads(body.decode("utf-8"))
        self.assertEqual(_check_cubism4_curves_order(w_nohat), (True, None, 0))
        self.assertEqual(_check_resting_arm_order(w_nohat, "00_Wait_01.motion3.json"), (True, []))

        # All 5 R03-protected native models: in-memory Curves sort + 5 resting-hand 0->0.5
        for n_id in NATIVE_5_IDS:
            for mfile in ("00_Skill_01.motion3.json", *ARM_ORDER_05_MOTIONS.keys()):
                url = f"/models/{n_id}/motions/{mfile}"
                st, hdrs, body = _fake_http_request(handler_cls, "GET", url)
                self.assertEqual(st, 200, f"GET {url} failed")
                doc = json.loads(body.decode("utf-8"))
                self.assertEqual(_check_cubism4_curves_order(doc), (True, None, 0), f"Served {url} not sorted")
                self.assertEqual(_check_resting_arm_order(doc, mfile), (True, []), f"Served {url} arm_order < 0.5")
                if mfile == "00_Wait_01.motion3.json":
                    hst, hhdrs, hbody = _fake_http_request(handler_cls, "HEAD", url)
                    self.assertEqual(hst, 200)
                    self.assertEqual(hbody, b"")
                    self.assertEqual(hhdrs.get("content-length"), str(len(body)))

        # Special UTF-8 motion on Evening Dress Star Show
        st, _h, body = _fake_http_request(
            handler_cls,
            "GET",
            "/models/Megumin_Evening_Dress_Star_Show/motions/102_%E3%82%81%E3%81%90%E3%81%BF%E3%82%93.motion3.json",
        )
        self.assertEqual(st, 200)
        self.assertEqual(_check_cubism4_curves_order(json.loads(body.decode("utf-8"))), (True, None, 0))

        # Maid Matching Pose in-memory 4-byte 0x14E1C patch (710.0 -> 810.0) with ZERO disk modification
        maid_disk_path = CLASSIFIED_MEGUMIN / "03_Event_Limited/Megumin_Maid_Matching_Pose/Matching pose] Megumi.moc3"
        maid_disk = maid_disk_path.read_bytes()
        self.assertAlmostEqual(struct.unpack_from("<f", maid_disk, 0x14E1C)[0], 710.0, places=4)
        maid_url = "/models/Megumin_Maid_Matching_Pose/Matching%20pose%5D%20Megumi.moc3"
        st, hdrs, maid_served = _fake_http_request(handler_cls, "GET", maid_url)
        self.assertEqual(st, 200)
        self.assertEqual(len(maid_served), len(maid_disk))
        self.assertAlmostEqual(struct.unpack_from("<f", maid_served, 0x14E18)[0], 370.0, places=4)
        self.assertAlmostEqual(struct.unpack_from("<f", maid_served, 0x14E1C)[0], 810.0, places=4)
        self.assertEqual(_out_of_bounds_diff_bytes(maid_disk, maid_served, [(0x14E1C, 0x14E20)]), [])
        hst, hhdrs, hbody = _fake_http_request(handler_cls, "HEAD", maid_url)
        self.assertEqual(hst, 200)
        self.assertEqual(hbody, b"")
        self.assertEqual(hhdrs.get("content-length"), str(len(maid_served)))

        # Re-assert all 6 R03-protected models on disk remained 100% SHA-256 unchanged after preview requests
        for rel, expected_digest in PROTECTED_6_MODELS.items():
            self.assertEqual(_tree_digest(CLASSIFIED_MEGUMIN / rel), expected_digest, f"R03 model altered on disk: {rel}")

        # 3. Sensitive paths, direct .bak, dotfiles, traversal & encoded variants must return 404
        blocked = (
            "/.env",
            "/Megumin_Live2D_Studio/.env",
            "/data/memory.sqlite3",
            "/data/backups/task6_baseline/manifest.sha256.json",
            "/data/backups/task6_baseline/Megumin_Live2D_Studio__tests__test_task3_choreography_director.py.bak",
            "/data/backups/task6_motion_baseline/manifest.sha256.json",
            "/data/backups/task6_motion_baseline/classified__Megumin__01_Standard_Variants__Megumin_Standard__motions__00_Wait_01.motion3.json.bak",
            "/baseline/Megumin_Standard/foo.bak",
            "/baseline/Megumin_School_Outfit/moc",
            "/../Megumin_Live2D_Studio/.env",
            "/%2e%2e/Megumin_Live2D_Studio/.env",
            "/%252e%252e/Megumin_Live2D_Studio/.env",
            "/models/Megumin_Standard/../../.env",
            "/models/Megumin_Standard/%2e%2e/%2e%2e/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).moc3",
            "/models/Megumin_Standard/textures%5c..%5c..%5c.env",
            "/preview/../../../Megumin_Live2D_Studio/.env",
            "/preview/server.py",
            "/vendor/../server.py",
            "/review/../memory.sqlite3",
            "/review/drafts/draft_standard_optionA.png",
            "/models/Megumin_Standard/Megumin%20(Standard).moc3%00.png",
            "/kimono_variants/tight_sleeve/New%20Year%27s%20card%20game%5D%20Megumi.model3.json",
            "/kimono_variants/wide_sleeve/New%20Year%27s%20card%20game%5D%20Megumi.model3.json",
            "/sheets/kimono_ab_comparison.png",
        )
        for bad_target in blocked:
            st, _h, _b = _fake_http_request(handler_cls, "GET", bad_target)
            self.assertEqual(st, 404, f"preview_server returned {st} instead of 404 for {bad_target!r}")

        # 4. Write methods must return 405
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            for target in ("/", "/api/models", "/review/report.json"):
                st, hdrs, _b = _fake_http_request(handler_cls, method, target, body=b"{}")
                self.assertEqual(st, 405, f"preview_server returned {st} instead of 405 for {method} {target}")
                self.assertIn("GET", hdrs.get("allow", ""))


if __name__ == "__main__":
    unittest.main()
