#!/usr/bin/env python3
"""Task 6 zero-shift .moc3 v2 in-place binary patcher (R04, R09 / AC03..AC07).

Dual-Python (3.12 + 3.14 without numpy/PIL), 100% Python stdlib.
CLI (design.md §1.3):
  python tools/task6/moc3_graft.py --model <rel_under_classified_Megumin> --plan <school_transplant|grid> --dry-run
  python tools/task6/moc3_graft.py --model <rel_under_classified_Megumin> --plan <school_transplant|grid> --apply
"""

import argparse
import hashlib
import json
import math
import os
import pathlib
import stat
import struct
import subprocess
import sys
import tempfile
import zlib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CLASSIFIED_ROOT = REPO_ROOT / "classified/Megumin"
BASELINE_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/backups/task6_baseline"
SCHOOL_MODEL_REL = "02_Casual_Seasonal/Megumin_School_Outfit"
HEADLESS_MJS = REPO_ROOT / "tools/task6/cubism_headless.mjs"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
DRAFTS_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/task6_review/drafts"

FLOOR_MIN_Y = -1813.0
FLOOR_MAX_Y = -1783.0
FLOOR_TARGET_Y = -1798.0

# Exact design.md §3.1 forensic fixture table for all 8 target models.
FIXTURE_TABLE = {
    "01_Standard_Variants/Megumin_Standard": {
        "id": "Megumin_Standard",
        "moc_name": "Megumin (Standard).moc3",
        "size": 571392,
        "default_plan": "school_transplant",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 33, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00b5c4, "off_do": [0x0129b4], "off_xy": [0x040180],
                "off_uv": 0x0786e0, "off_idx": 0x08263e,
            },
            "ArtMesh63": {
                "ai": 34, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00b5c8, "off_do": [0x0129b8], "off_xy": [0x040340],
                "off_uv": 0x078898, "off_idx": 0x082824,
            },
        },
    },
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": {
        "id": "Megumin_No_Hat_or_Cape",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 495680,
        "default_plan": "school_transplant",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 29, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00a4b4, "off_do": [0x011324], "off_xy": [0x037780],
                "off_uv": 0x0684f0, "off_idx": 0x070f64,
            },
            "ArtMesh63": {
                "ai": 30, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00a4b8, "off_do": [0x011328], "off_xy": [0x037940],
                "off_uv": 0x0686a8, "off_idx": 0x07114a,
            },
        },
    },
    "01_Standard_Variants/Megumin_Standard_Eyepatch": {
        "id": "Megumin_Standard_Eyepatch",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 577408,
        "default_plan": "school_transplant",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 33, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00b804, "off_do": [0x012cb4], "off_xy": [0x0414c0],
                "off_uv": 0x079be0, "off_idx": 0x083c7e,
            },
            "ArtMesh63": {
                "ai": 34, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00b808, "off_do": [0x012cb8], "off_xy": [0x041680],
                "off_uv": 0x079d98, "off_idx": 0x083e64,
            },
        },
    },
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": {
        "id": "Megumin_Standard_BeastEars_Variant",
        "moc_name": "Megumin (Unknown).moc3",
        "size": 581696,
        "default_plan": "school_transplant",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 32, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00bec0, "off_do": [0x013590], "off_xy": [0x046b40],
                "off_uv": 0x07b488, "off_idx": 0x084fb0,
            },
            "ArtMesh63": {
                "ai": 33, "v": 55, "idx": 243, "kfc": 1, "do": 430.0,
                "off_tex": 0x00bec4, "off_do": [0x013594], "off_xy": [0x046d00],
                "off_uv": 0x07b640, "off_idx": 0x085196,
            },
        },
    },
    "02_Casual_Seasonal/Megumin_Winter_Outfit": {
        "id": "Megumin_Winter_Outfit",
        "moc_name": "Megumin (Winter Layers).moc3",
        "size": 719680,
        "default_plan": "grid",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 0, "v": 47, "idx": 198, "kfc": 1, "do": 430.0,
                "off_tex": 0x00ec40, "off_do": [0x018080], "off_xy": [0x058f80],
                "off_uv": 0x098000, "off_idx": 0x0a2f80,
            },
            "ArtMesh57": {
                "ai": 1, "v": 47, "idx": 198, "kfc": 1, "do": 430.0,
                "off_tex": 0x00ec44, "off_do": [0x018084], "off_xy": [0x059100],
                "off_uv": 0x098178, "off_idx": 0x0a310c,
            },
        },
    },
    "02_Casual_Seasonal/Megumin_Swimsuit": {
        "id": "Megumin_Swimsuit",
        "moc_name": "Megumin (Beachgoer).moc3",
        "size": 496320,
        "default_plan": "grid",
        "is_warp": False,
        "probe_tol": 1.0,
        "meshes": {
            "ArtMesh27": {
                "ai": 150, "v": 55, "idx": 237, "kfc": 1, "do": 430.0,
                "off_tex": 0x00ae98, "off_do": [0x012458], "off_xy": [0x061000],
                "off_uv": 0x06de60, "off_idx": 0x0761b2,
            },
            "ArtMesh33": {
                "ai": 151, "v": 55, "idx": 237, "kfc": 1, "do": 430.0,
                "off_tex": 0x00ae9c, "off_do": [0x01245c], "off_xy": [0x0611c0],
                "off_uv": 0x06e018, "off_idx": 0x07638c,
            },
        },
    },
    "02_Casual_Seasonal/Megumin_Bath": {
        "id": "Megumin_Bath",
        "moc_name": "Megumin (Squeaky Clean).moc3",
        "size": 451584,
        "default_plan": "grid",
        "is_warp": False,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh27": {
                "ai": 17, "v": 48, "idx": 204, "kfc": 1, "do": 430.0,
                "off_tex": 0x00a004, "off_do": [0x010aec], "off_xy": [0x035380],
                "off_uv": 0x05eba0, "off_idx": 0x06685a,
            },
            "ArtMesh63": {
                "ai": 18, "v": 48, "idx": 204, "kfc": 1, "do": 430.0,
                "off_tex": 0x00a008, "off_do": [0x010af0], "off_xy": [0x035500],
                "off_uv": 0x05ed20, "off_idx": 0x0669f2,
            },
        },
        # Explicit allowlisted 4-byte zero-shift fix (RC#3, design.md §2.2/§2.5/§3.1):
        # PartArmL ArtMesh18 kf1 drawOrder 709.0 -> 809.0 fixes crossed-arm Escher inversion
        # in 00_Sad_01 / 00_Appeal_01 (matching School_Outfit ArtMesh18 DO=809.0).
        "extra_draw_orders": {
            "ArtMesh18": {
                "ai": 50, "kfc": 2, "kf_index": 1,
                "offset": 0x010c00, "from": 709.0, "to": 809.0,
                "verify_param_overrides": {"PARAM_ARM_L_ORDER": 1.0},
            },
        },
    },
    "03_Event_Limited/Megumin_New_Year_Kimono": {
        "id": "Megumin_New_Year_Kimono",
        "moc_name": "New Year's card game] Megumi.moc3",
        "size": 801216,
        "default_plan": "grid",
        "is_warp": True,
        "probe_tol": 0.5,
        "meshes": {
            "ArtMesh208": {
                "ai": 134, "v": 20, "idx": 66, "kfc": 1, "do": 460.0,
                "off_tex": 0x00d058, "off_do": [0x015f28], "off_xy": [0x078400],
                "off_uv": 0x0aeae8, "off_idx": 0x0bb5f8,
            },
            "ArtMesh209": {
                "ai": 135, "v": 20, "idx": 66, "kfc": 1, "do": 460.0,
                "off_tex": 0x00d05c, "off_do": [0x015f2c], "off_xy": [0x0784c0],
                "off_uv": 0x0aeb88, "off_idx": 0x0bb67c,
            },
            "ArtMesh210": {
                "ai": 136, "v": 19, "idx": 66, "kfc": 9, "do": 460.0,
                "off_tex": 0x00d060,
                "off_do": [0x015f30 + 4 * k for k in range(9)],
                "off_xy": [0x078580 + 0xc0 * k for k in range(9)],
                "off_uv": 0x0aec28, "off_idx": 0x0bb700,
                "default_kf": 4,
            },
            "ArtMesh53": {
                "ai": 28, "v": 21, "idx": 69, "kfc": 1, "do": 350.0,
                "off_tex": 0x00ceb0, "off_do": [0x015798], "off_xy": [0x057b00],
                "off_uv": 0x0aa288, "off_idx": 0x0b74b8,
            },
            "ArtMesh54": {
                "ai": 184, "v": 21, "idx": 69, "kfc": 1, "do": 350.0,
                "off_tex": 0x00d120, "off_do": [0x016168], "off_xy": [0x083800],
                "off_uv": 0x0b19c8, "off_idx": 0x0be148,
            },
            "ArtMesh34": {
                "ai": 206, "v": 57, "idx": 234, "kfc": 5, "do": 370.0,
                "off_tex": 0x00d178,
                "off_do": [0x0163f8 + 4 * k for k in range(5)],
                "off_xy": [0x098380 + 0x200 * k for k in range(5)],
                "off_uv": 0x0b4280, "off_idx": 0x0c080c,
                "local_mode": "kimono_forearm", "sign_x": 1.0,
            },
            "ArtMesh21": {
                "ai": 183, "v": 57, "idx": 234, "kfc": 5, "do": 370.0,
                "off_tex": 0x00d11c,
                "off_do": [0x016154 + 4 * k for k in range(5)],
                "off_xy": [0x082e00 + 0x200 * k for k in range(5)],
                "off_uv": 0x0b1800, "off_idx": 0x0bdf74,
                "local_mode": "kimono_forearm", "sign_x": -1.0,
            },
            "ArtMesh18": {
                "ai": 162, "v": 55, "idx": 237, "kfc": 4, "do": 370.0,
                "off_tex": 0x00d0c8,
                "off_do": [0x016008 + 4 * k for k in range(4)],
                "off_xy": [0x07c080 + 0x1c0 * k for k in range(4)],
                "off_uv": 0x0b0060, "off_idx": 0x0bc9d8,
                "local_mode": "kimono_cuff", "sign_x": 1.0,
            },
            "ArtMesh86": {
                "ai": 197, "v": 55, "idx": 237, "kfc": 4, "do": 370.0,
                "off_tex": 0x00d154,
                "off_do": [0x0162dc + 4 * k for k in range(4)],
                "off_xy": [0x0922c0 + 0x1c0 * k for k in range(4)],
                "off_uv": 0x0b35a0, "off_idx": 0x0bfcb4,
                "local_mode": "kimono_cuff", "sign_x": -1.0,
            },
        },
        # 14 legacy tight-cone forearm outline/shadow strips neutralized onto transparent tex_no=1 UV (2.5/2048).
        # Minimal writable footprint: off_tex (4B) + off_uv (v*8B) ONLY.
        "neutralize_meshes": {
            "ArtMesh278": {"ai": 198, "v": 50, "idx": 144, "kfc": 5, "off_tex": 0x00d158, "off_uv": 0x0b3758},
            "ArtMesh279": {"ai": 199, "v": 38, "idx": 108, "kfc": 10, "off_tex": 0x00d15c, "off_uv": 0x0b38e8},
            "ArtMesh280": {"ai": 200, "v": 39, "idx": 111, "kfc": 10, "off_tex": 0x00d160, "off_uv": 0x0b3a18},
            "ArtMesh281": {"ai": 201, "v": 32, "idx": 90, "kfc": 9, "off_tex": 0x00d164, "off_uv": 0x0b3b50},
            "ArtMesh282": {"ai": 202, "v": 34, "idx": 96, "kfc": 10, "off_tex": 0x00d168, "off_uv": 0x0b3c50},
            "ArtMesh27":  {"ai": 204, "v": 22, "idx": 60, "kfc": 9, "off_tex": 0x00d170, "off_uv": 0x0b40f0},
            "ArtMesh28":  {"ai": 205, "v": 28, "idx": 78, "kfc": 9, "off_tex": 0x00d174, "off_uv": 0x0b41a0},
            "ArtMesh261": {"ai": 175, "v": 50, "idx": 144, "kfc": 5, "off_tex": 0x00d0fc, "off_uv": 0x0b0cd8},
            "ArtMesh262": {"ai": 176, "v": 38, "idx": 108, "kfc": 10, "off_tex": 0x00d100, "off_uv": 0x0b0e68},
            "ArtMesh263": {"ai": 177, "v": 39, "idx": 111, "kfc": 10, "off_tex": 0x00d104, "off_uv": 0x0b0f98},
            "ArtMesh264": {"ai": 178, "v": 32, "idx": 90, "kfc": 9, "off_tex": 0x00d108, "off_uv": 0x0b10d0},
            "ArtMesh265": {"ai": 179, "v": 34, "idx": 96, "kfc": 10, "off_tex": 0x00d10c, "off_uv": 0x0b11d0},
            "ArtMesh15":  {"ai": 181, "v": 22, "idx": 60, "kfc": 9, "off_tex": 0x00d114, "off_uv": 0x0b1670},
            "ArtMesh19":  {"ai": 182, "v": 28, "idx": 78, "kfc": 9, "off_tex": 0x00d118, "off_uv": 0x0b1720},
        },
        # 14 texture_00 meshes smoothly reshaped in local XY ONLY (tex_no=0, uv, idx, do untouched):
        # - ArtMesh17/73: elbow-end bare skin (ly > -210) retracted inside sleeve so ZERO bare skin peeks at sharp elbow bends (wrist/gloves 100% untouched!)
        # - ArtMesh283/266: forearm plum blossoms lifted/tucked inside wide furisode cuff
        # - ArtMesh272..276 (R) & ArtMesh256..260 (L): co-registered outer furisode tamoto panels aligned tangent to elbow
        "local_xy_meshes": {
            "ArtMesh17": {
                "ai": 161, "v": 39, "idx": 165, "kfc": 1,
                "off_xy": [0x07bf40],
                "local_mode": "kimono_forearm_skin",
            },
            "ArtMesh73": {
                "ai": 196, "v": 39, "idx": 165, "kfc": 1,
                "off_xy": [0x092180],
                "local_mode": "kimono_forearm_skin",
            },
            "ArtMesh283": {
                "ai": 203, "v": 114, "idx": 528, "kfc": 5,
                "off_xy": [0x096100 + 0x3c0 * k for k in range(5)],
                "local_mode": "kimono_plum", "sign_x": 1.0,
            },
            "ArtMesh266": {
                "ai": 180, "v": 114, "idx": 528, "kfc": 5,
                "off_xy": [0x080b80 + 0x3c0 * k for k in range(5)],
                "local_mode": "kimono_plum", "sign_x": -1.0,
            },
            "ArtMesh272": {
                "ai": 212, "v": 88, "idx": 261, "kfc": 10,
                "off_xy": [0x09f380 + 0x2c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh273": {
                "ai": 213, "v": 51, "idx": 147, "kfc": 10,
                "off_xy": [0x0a0f00 + 0x1c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh274": {
                "ai": 214, "v": 109, "idx": 507, "kfc": 10,
                "off_xy": [0x0a2080 + 0x380 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh275": {
                "ai": 215, "v": 70, "idx": 303, "kfc": 10,
                "off_xy": [0x0a4380 + 0x240 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh276": {
                "ai": 216, "v": 88, "idx": 384, "kfc": 10,
                "off_xy": [0x0a5a00 + 0x2c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh256": {
                "ai": 190, "v": 88, "idx": 261, "kfc": 10,
                "off_xy": [0x08a000 + 0x2c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh257": {
                "ai": 189, "v": 51, "idx": 147, "kfc": 10,
                "off_xy": [0x088e80 + 0x1c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh258": {
                "ai": 188, "v": 109, "idx": 507, "kfc": 10,
                "off_xy": [0x086b80 + 0x380 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh259": {
                "ai": 187, "v": 70, "idx": 303, "kfc": 10,
                "off_xy": [0x085500 + 0x240 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
            "ArtMesh260": {
                "ai": 186, "v": 88, "idx": 384, "kfc": 10,
                "off_xy": [0x083980 + 0x2c0 * k for k in range(10)],
                "local_mode": "kimono_furisode_outer",
            },
        },
        # 6 allowlisted Parameters.defaultValues (sot[53], 24B) so DEFAULT pose shows graceful
        # vertical kimono hands (HAND_R/L_06 +7deg) instead of stiff outward HAND_R/L_01.
        "extra_param_defaults": {
            "PARAM_HAND_R_ROTATE": {"pi": 29, "offset": 0x010834, "from": 0.0, "to": 7.0},
            "PARAM_HAND_L_ROTATE": {"pi": 33, "offset": 0x010844, "from": 0.0, "to": 7.0},
            "PARAM_HAND_R_01":     {"pi": 70, "offset": 0x0108d8, "from": 1.0, "to": 0.0},
            "PARAM_HAND_R_06":     {"pi": 75, "offset": 0x0108ec, "from": 0.0, "to": 1.0},
            "PARAM_HAND_L_01":     {"pi": 82, "offset": 0x010908, "from": 1.0, "to": 0.0},
            "PARAM_HAND_L_06":     {"pi": 87, "offset": 0x01091c, "from": 0.0, "to": 1.0},
        },
    },
}

# Default slot/world_bbox mapping for --plan grid models (can be overridden by --slots-json
# or auto-discovered from data/task6_review/drafts/<model_id>_slots.json).
DEFAULT_GRID_SLOTS = {
    "02_Casual_Seasonal/Megumin_Winter_Outfit": {
        "ArtMesh27": {
            "slot": [96, 80, 300, 1280],
            "world_bbox": [-430.0, -1810.0, 20.0, 130.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh57": {
            "slot": [496, 80, 300, 1280],
            "world_bbox": [-20.0, -1810.0, 430.0, 130.0],
            "target_min_y": -1798.0,
        },
    },
    "02_Casual_Seasonal/Megumin_Swimsuit": {
        "ArtMesh27": {
            "slot": [96, 80, 290, 1240],
            "world_bbox": [-430.0, -1810.0, 10.0, 65.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh33": {
            "slot": [496, 80, 290, 1240],
            "world_bbox": [-10.0, -1810.0, 430.0, 65.0],
            "target_min_y": -1798.0,
        },
    },
    "02_Casual_Seasonal/Megumin_Bath": {
        "ArtMesh27": {
            "slot": [96, 80, 290, 1240],
            "world_bbox": [-430.0, -1810.0, 10.0, 70.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh63": {
            "slot": [496, 80, 290, 1240],
            "world_bbox": [-10.0, -1810.0, 430.0, 70.0],
            "target_min_y": -1798.0,
        },
    },
    "03_Event_Limited/Megumin_New_Year_Kimono": {
        "ArtMesh208": {
            "slot": [64, 64, 252, 1120],
            "world_bbox": [-470.0, -1810.0, 76.0, 720.0],
            "target_min_y": -1787.2,
        },
        "ArtMesh209": {
            "slot": [384, 64, 264, 1140],
            "world_bbox": [-85.0, -1805.0, 470.0, 750.0],
            "target_min_y": -1787.2,
        },
        "ArtMesh210": {
            "slot": [712, 64, 224, 990],
            "world_bbox": [-230.0, -1480.0, 260.0, 740.0],
            "target_min_y": -1422.0,
            "is_back_hem": True,
        },
        "ArtMesh53": {
            "slot": [1024, 64, 360, 860],
            "world_bbox": [-500.0, 130.0, -140.0, 990.0],
            "is_kimono_arm": True,
        },
        "ArtMesh54": {
            "slot": [1448, 64, 360, 860],
            "world_bbox": [140.0, 130.0, 500.0, 990.0],
            "is_kimono_arm": True,
        },
        "ArtMesh34": {
            "slot": [128, 1344, 384, 512],
            "is_kimono_forearm": True,
            "sign_x": 1.0,
        },
        "ArtMesh21": {
            "slot": [576, 1344, 384, 512],
            "is_kimono_forearm": True,
            "sign_x": -1.0,
        },
        "ArtMesh18": {
            "slot": [1024, 1344, 320, 288],
            "is_kimono_cuff": True,
            "sign_x": 1.0,
        },
        "ArtMesh86": {
            "slot": [1408, 1344, 320, 288],
            "is_kimono_cuff": True,
            "sign_x": -1.0,
        },
    },
}

SCHOOL_SLOT_BOXES = {
    "ArtMesh27": [96, 77, 356, 1289],
    "ArtMesh63": [475, 77, 735, 1289],
}


# ------------------------- design.md §2.4 core math primitives -------------------------
def plan_grid(v_cap, idx_cap, cols=3):
    """Plan cols x rows structured grid inside fixed (v_cap, idx_cap)."""
    if v_cap < 2 * cols:
        cols = 2
    tris_per_gap = 2 * (cols - 1)
    rows = min(v_cap // cols, idx_cap // (3 * tris_per_gap) + 1)
    if rows < 2:
        raise ValueError("capacity too small for a strip")
    return cols, rows, cols * rows, 3 * tris_per_gap * (rows - 1)


def build_indices(cols, rows, idx_cap, pad_vertex):
    """Generate real triangle indices and pad remaining capacity with degenerate triangles."""
    out = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = r * cols + c
            b = a + 1
            d = a + cols
            e = d + 1
            out.extend((a, d, b, b, d, e))
    if idx_cap % 3 or len(out) > idx_cap:
        raise ValueError("index capacity mismatch")
    out.extend([pad_vertex] * (idx_cap - len(out)))
    return out


def _det3(m):
    return (
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    )


def _solve3(m, v):
    d = _det3(m)
    if abs(d) < 1e-12:
        raise ValueError("degenerate probe set")
    res = []
    for k in range(3):
        mk = [row[:] for row in m]
        for i in range(3):
            mk[i][k] = v[i]
        res.append(_det3(mk) / d)
    return res


def fit_affine(local_pts, world_pts):
    """Least-squares fit X = a*x + b*y + c, Y = d*x + e*y + f -> [[a, b, c], [d, e, f]]."""
    rows = [(x, y, 1.0) for x, y in local_pts]
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    coef = []
    for axis in range(2):
        atb = [sum(r[i] * w[axis] for r, w in zip(rows, world_pts)) for i in range(3)]
        coef.append(_solve3(ata, atb))
    return coef


def eval_affine(coef, lx, ly):
    (a, b, c), (d, e, f) = coef
    return a * lx + b * ly + c, d * lx + e * ly + f


def invert_affine(coef, wx, wy):
    (a, b, c), (d, e, f) = coef
    det = a * e - b * d
    if abs(det) < 1e-12:
        raise ValueError("singular affine matrix")
    return (e * (wx - c) - b * (wy - f)) / det, (-d * (wx - c) + a * (wy - f)) / det


def world_to_uv(wx, wy, bbox, slot, tex=2048):
    """Default-pose world coordinate -> top-origin UV (matches .moc3 storage)."""
    x0, y0, x1, y1 = bbox
    sx, sy, sw, sh = slot
    u = (sx + (wx - x0) / (x1 - x0) * sw) / tex
    v = (sy + (y1 - wy) / (y1 - y0) * sh) / tex
    return u, v


def assert_zero_shift(before, after, writable):
    """Verify bytes outside writable intervals [(start, end), ...) are byte-identical."""
    if len(before) != len(after):
        raise AssertionError("file length changed: %d vs %d" % (len(before), len(after)))
    cursor = 0
    for start, end in sorted(writable):
        if start < cursor:
            raise AssertionError("overlapping writable intervals at 0x%x" % start)
        if before[cursor:start] != after[cursor:start]:
            raise AssertionError("byte drift before 0x%x (cursor 0x%x)" % (start, cursor))
        cursor = end
    if before[cursor:] != after[cursor:]:
        raise AssertionError("byte drift in tail after 0x%x" % cursor)


def pack_f32(buf, offset, values):
    struct.pack_into("<%df" % len(values), buf, offset, *values)


def pack_i16(buf, offset, values):
    struct.pack_into("<%dh" % len(values), buf, offset, *values)


def pack_i32(buf, offset, values):
    struct.pack_into("<%di" % len(values), buf, offset, *values)


# ------------------------- Pure-stdlib .moc3 v2 parser -------------------------
def parse_moc3(data):
    """Parse .moc3 v2 Header, 102-entry SOT, 23-entry CountInfo, ArtMeshes, and Glue."""
    if len(data) < 0x40 + 102 * 4:
        raise ValueError("file too small for .moc3 v2")
    if data[:4] != b"MOC3":
        raise ValueError("invalid MOC3 magic: %r" % (data[:4],))
    version = data[4]
    endian = data[5]
    if version != 2 or endian != 0:
        raise ValueError("unsupported moc3 version=%d endian=%d" % (version, endian))

    sot = struct.unpack_from("<102I", data, 0x40)
    ci = struct.unpack_from("<23I", data, sot[0])
    n_am = ci[4]
    n_kf = ci[9]

    ids = [
        bytes(data[sot[33] + i * 64 : sot[33] + (i + 1) * 64]).split(b"\x00", 1)[0].decode("ascii", errors="replace")
        for i in range(n_am)
    ]
    kf_beg = struct.unpack_from("<%di" % n_am, data, sot[35])
    kf_cnt = struct.unpack_from("<%di" % n_am, data, sot[36])
    parent_part = struct.unpack_from("<%di" % n_am, data, sot[39])
    parent_def = struct.unpack_from("<%di" % n_am, data, sot[40])
    tex_nos = struct.unpack_from("<%di" % n_am, data, sot[41])
    v_cnt = struct.unpack_from("<%di" % n_am, data, sot[43])
    uv_beg = struct.unpack_from("<%di" % n_am, data, sot[44])
    idx_beg = struct.unpack_from("<%di" % n_am, data, sot[45])
    idx_cnt = struct.unpack_from("<%di" % n_am, data, sot[46])

    kf_do = struct.unpack_from("<%df" % n_kf, data, sot[69])
    kf_xy_beg = struct.unpack_from("<%di" % n_kf, data, sot[70])

    # Parse Glue bindings (SOT[94..99]) so glued vertices are never corrupted
    n_glue = ci[20]
    n_ginfo = ci[21]
    glued_verts = {mid: set() for mid in ids}
    if n_glue > 0 and n_ginfo > 0:
        am_a = struct.unpack_from("<%di" % n_glue, data, sot[94])
        am_b = struct.unpack_from("<%di" % n_glue, data, sot[95])
        gi_beg = struct.unpack_from("<%di" % n_glue, data, sot[96])
        gi_cnt = struct.unpack_from("<%di" % n_glue, data, sot[97])
        gi_pi = struct.unpack_from("<%dh" % n_ginfo, data, sot[99])
        for g in range(n_glue):
            b0, bc = gi_beg[g], gi_cnt[g]
            a_id = ids[am_a[g]] if 0 <= am_a[g] < n_am else None
            b_id = ids[am_b[g]] if 0 <= am_b[g] < n_am else None
            # GlueInfo alternates pairs: even index -> A vertex, odd index -> B vertex
            for k in range(0, bc - 1, 2):
                if a_id is not None:
                    glued_verts[a_id].add(int(gi_pi[b0 + k]))
                if b_id is not None:
                    glued_verts[b_id].add(int(gi_pi[b0 + k + 1]))

    art_meshes = {}
    for ai, mid in enumerate(ids):
        k0, kc = kf_beg[ai], kf_cnt[ai]
        art_meshes[mid] = {
            "id": mid,
            "ai": ai,
            "v": v_cnt[ai],
            "idx": idx_cnt[ai],
            "kf0": k0,
            "kfc": kc,
            "tex": tex_nos[ai],
            "do": [kf_do[k0 + k] for k in range(kc)],
            "off_tex": sot[41] + ai * 4,
            "off_do": [sot[69] + (k0 + k) * 4 for k in range(kc)],
            "off_xy": [sot[71] + kf_xy_beg[k0 + k] * 4 for k in range(kc)],
            "off_uv": sot[78] + uv_beg[ai] * 4,
            "off_idx": sot[79] + idx_beg[ai] * 2,
            "parent_def": parent_def[ai],
            "parent_part": parent_part[ai],
            "glued_verts": sorted(glued_verts[mid]),
        }

    # Parse Parameters (SOT[50]=IDs, SOT[53]=defaultValues)
    n_params = ci[5]
    param_defaults = struct.unpack_from("<%df" % n_params, data, sot[53]) if n_params > 0 else ()
    params = {}
    for pi in range(n_params):
        pid = bytes(data[sot[50] + pi * 64 : sot[50] + (pi + 1) * 64]).split(b"\x00", 1)[0].decode("ascii", errors="replace")
        params[pid] = {
            "id": pid,
            "pi": pi,
            "off_default": sot[53] + pi * 4,
            "default": param_defaults[pi],
        }

    return {
        "size": len(data),
        "version": version,
        "endian": endian,
        "sot": sot,
        "count_info": ci,
        "art_mesh_ids": ids,
        "art_meshes": art_meshes,
        "params": params,
    }


def verify_against_fixture(model_rel, parsed):
    """Abort with ValueError if ANY calculated offset differs from design.md §3.1 fixture."""
    if model_rel not in FIXTURE_TABLE:
        raise ValueError("Unknown target model %r (not in design.md §3.1 table)" % (model_rel,))
    fix = FIXTURE_TABLE[model_rel]
    if parsed["size"] != fix["size"]:
        raise ValueError("Size mismatch for %s: got %d, expected %d" % (model_rel, parsed["size"], fix["size"]))
    for mid, mfix in fix["meshes"].items():
        if mid not in parsed["art_meshes"]:
            raise ValueError("Missing ArtMesh %s in %s" % (mid, model_rel))
        m = parsed["art_meshes"][mid]
        for field in ("ai", "v", "idx", "kfc", "off_tex", "off_do", "off_xy", "off_uv", "off_idx"):
            if m[field] != mfix[field]:
                raise ValueError(
                    "Offset/meta mismatch %s.%s.%s: got %r, expected %r"
                    % (model_rel, mid, field, m[field], mfix[field])
                )
    for mid, nfix in fix.get("neutralize_meshes", {}).items():
        if mid not in parsed["art_meshes"]:
            raise ValueError("Missing neutralize ArtMesh %s in %s" % (mid, model_rel))
        m = parsed["art_meshes"][mid]
        for field in ("ai", "v", "idx", "kfc", "off_tex", "off_uv"):
            if m[field] != nfix[field]:
                raise ValueError(
                    "Neutralize offset/meta mismatch %s.%s.%s: got %r, expected %r"
                    % (model_rel, mid, field, m[field], nfix[field])
                )
    for mid, lfix in fix.get("local_xy_meshes", {}).items():
        if mid not in parsed["art_meshes"]:
            raise ValueError("Missing local_xy ArtMesh %s in %s" % (mid, model_rel))
        m = parsed["art_meshes"][mid]
        for field in ("ai", "v", "idx", "kfc", "off_xy"):
            if m[field] != lfix[field]:
                raise ValueError(
                    "Local-XY offset/meta mismatch %s.%s.%s: got %r, expected %r"
                    % (model_rel, mid, field, m[field], lfix[field])
                )
    for mid, efix in fix.get("extra_draw_orders", {}).items():
        if mid not in parsed["art_meshes"]:
            raise ValueError("Missing allowlisted drawOrder ArtMesh %s in %s" % (mid, model_rel))
        m = parsed["art_meshes"][mid]
        if m["ai"] != efix["ai"] or m["kfc"] != efix["kfc"]:
            raise ValueError("Extra drawOrder meta mismatch %s.%s" % (model_rel, mid))
        kf_i = efix["kf_index"]
        if m["off_do"][kf_i] != efix["offset"]:
            raise ValueError(
                "Extra drawOrder offset mismatch %s.%s kf%d: got 0x%x, expected 0x%x"
                % (model_rel, mid, kf_i, m["off_do"][kf_i], efix["offset"])
            )
    for pid, pfix in fix.get("extra_param_defaults", {}).items():
        if pid not in parsed["params"]:
            raise ValueError("Missing allowlisted parameter %s in %s" % (pid, model_rel))
        pm = parsed["params"][pid]
        if pm["pi"] != pfix["pi"] or pm["off_default"] != pfix["offset"]:
            raise ValueError(
                "Extra param default mismatch %s.%s: got (pi=%d, off=0x%x), expected (pi=%d, off=0x%x)"
                % (model_rel, pid, pm["pi"], pm["off_default"], pfix["pi"], pfix["offset"])
            )
    return fix


def get_writable_intervals(
    parsed,
    mesh_ids,
    extra_draw_orders=None,
    neutralize_meshes=None,
    local_xy_meshes=None,
    extra_param_defaults=None,
):
    """Exact writable byte intervals [(start, end), ...] excluding alignment padding."""
    intervals = []
    for mid in mesh_ids:
        m = parsed["art_meshes"][mid]
        v = m["v"]
        ic = m["idx"]
        intervals.append((m["off_tex"], m["off_tex"] + 4))
        for off_d in m["off_do"]:
            intervals.append((off_d, off_d + 4))
        for off_x in m["off_xy"]:
            # Strict v * 8 bytes; alignment padding after v * 8 is NOT writable
            intervals.append((off_x, off_x + v * 8))
        intervals.append((m["off_uv"], m["off_uv"] + v * 8))
        intervals.append((m["off_idx"], m["off_idx"] + ic * 2))
    if neutralize_meshes:
        for mid in neutralize_meshes:
            m = parsed["art_meshes"][mid]
            intervals.append((m["off_tex"], m["off_tex"] + 4))
            intervals.append((m["off_uv"], m["off_uv"] + m["v"] * 8))
    if local_xy_meshes:
        for mid in local_xy_meshes:
            m = parsed["art_meshes"][mid]
            v = m["v"]
            for off_x in m["off_xy"]:
                intervals.append((off_x, off_x + v * 8))
    if extra_draw_orders:
        for mid, efix in extra_draw_orders.items():
            m = parsed["art_meshes"][mid]
            off_d = m["off_do"][efix["kf_index"]]
            intervals.append((off_d, off_d + 4))
    if extra_param_defaults:
        for pid, pfix in extra_param_defaults.items():
            off_p = pfix["offset"]
            intervals.append((off_p, off_p + 4))
    intervals.sort()
    # Merge adjacent (touching) intervals while keeping strictly non-overlapping
    merged = []
    for s, e in intervals:
        if merged and s < merged[-1][1]:
            raise ValueError("Overlapping writable interval 0x%x..0x%x" % (s, e))
        if merged and s == merged[-1][1]:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def get_model_writable_intervals(model_rel, parsed):
    """Return full allowlisted writable intervals for model_rel."""
    fix = FIXTURE_TABLE[model_rel]
    return get_writable_intervals(
        parsed,
        list(fix["meshes"].keys()),
        extra_draw_orders=fix.get("extra_draw_orders"),
        neutralize_meshes=fix.get("neutralize_meshes"),
        local_xy_meshes=fix.get("local_xy_meshes"),
        extra_param_defaults=fix.get("extra_param_defaults"),
    )


# ------------------------- Pure-stdlib PNG reader (IHDR + alpha) -------------------------
def decode_png_alpha(png_path):
    """Pure stdlib PNG decoder verifying 2048x2048 8-bit RGBA and returning alpha bytes."""
    raw = pathlib.Path(png_path).read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a PNG file: %s" % png_path)
    pos = 8
    idat = bytearray()
    w = h = depth = ctype = inter = 0
    while pos < len(raw):
        ln, tag = struct.unpack_from(">I4s", raw, pos)
        chunk = raw[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", chunk)
            if (w, h, depth, ctype, inter) != (2048, 2048, 8, 6, 0):
                raise ValueError(
                    "Invalid PNG IHDR for %s: expected (2048,2048,8,6,0), got %r"
                    % (png_path, (w, h, depth, ctype, inter))
                )
        elif tag == b"IDAT":
            idat.extend(chunk)
        elif tag == b"IEND":
            break
    decomp = zlib.decompress(bytes(idat))
    bpp = 4
    stride = w * bpp
    alpha = bytearray(w * h)
    prev = bytearray(stride)
    for y in range(h):
        row_start = y * (stride + 1)
        ftype = decomp[row_start]
        row = bytearray(decomp[row_start + 1 : row_start + 1 + stride])
        if ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        elif ftype != 0:
            raise ValueError("Unsupported PNG filter %d" % ftype)
        alpha[y * w : (y + 1) * w] = row[3::4]
        prev = row
    return w, h, alpha


# ------------------------- Cubism Core headless bridge -------------------------
def run_headless_job(job):
    """Run cubism_headless.mjs with a temp job JSON and return parsed result JSON."""
    with tempfile.TemporaryDirectory(prefix="t6_graft_") as td:
        tdp = pathlib.Path(td)
        job_path = tdp / "job.json"
        res_path = tdp / "result.json"
        job_copy = dict(job)
        job_copy["resultPath"] = str(res_path)
        job_path.write_text(json.dumps(job_copy), encoding="utf-8")
        proc = subprocess.run(
            [JSC_BIN, "-m", str(HEADLESS_MJS), "--", str(job_path)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "cubism_headless.mjs failed (rc=%d): stdout=%s stderr=%s"
                % (proc.returncode, proc.stdout[-500:], proc.stderr[-500:])
            )
        return json.loads(res_path.read_text(encoding="utf-8"))


def calibrate_with_core(base_bytes, parsed, model_rel, fix):
    """Run Core probe calibration using non-glued vertices; return {mesh_id: {coef, max_err}}."""
    # Only world-space meshes need world->local affine calibration (local_mode meshes deform in local space)
    meshes = [mid for mid, mfix in fix["meshes"].items() if not mfix.get("local_mode")]
    if not meshes:
        return {}
    is_warp = fix["is_warp"]
    tol = fix["probe_tol"]

    warp_probes = [
        (0.15, 0.90), (0.85, 0.90), (0.50, 0.50),
        (0.15, 0.05), (0.85, 0.05), (0.50, -0.10),
    ]
    rot_probes = [
        (-200.0, 50.0), (200.0, 50.0), (0.0, -500.0),
        (-200.0, -1000.0), (200.0, -1000.0), (0.0, -1967.0),
    ]

    probe_buf = bytearray(base_bytes)
    chosen_indices = {}
    mesh_probes = {}
    for mid in meshes:
        m = parsed["art_meshes"][mid]
        glued = set(m["glued_verts"])
        probes = warp_probes if (is_warp and not glued) else rot_probes
        mesh_probes[mid] = probes
        free_vs = [v for v in range(m["v"]) if v not in glued]
        if len(free_vs) < len(probes):
            raise RuntimeError("Not enough non-glued vertices in %s for probe calibration" % mid)
        sel = free_vs[: len(probes)]
        chosen_indices[mid] = sel
        for off_x in m["off_xy"]:
            for vi, (lx, ly) in zip(sel, probes):
                struct.pack_into("<2f", probe_buf, off_x + vi * 8, lx, ly)

    with tempfile.TemporaryDirectory(prefix="t6_probe_") as td:
        tmp_moc = pathlib.Path(td) / "probe.moc3"
        tmp_moc.write_bytes(probe_buf)
        res = run_headless_job({
            "mode": "inspect",
            "mocPath": str(tmp_moc),
            "includeDrawables": meshes,
            "includeParams": False,
            "includeParts": False,
        })

    dmap = {d["id"]: d for d in res["drawables"]}
    cal = {}
    for mid in meshes:
        probes = mesh_probes[mid]
        vp = dmap[mid]["vertexPositions"]
        sel = chosen_indices[mid]
        wpts = [(vp[2 * vi], vp[2 * vi + 1]) for vi in sel]
        coef = fit_affine(probes, wpts)
        max_err = max(
            math.hypot(eval_affine(coef, lx, ly)[0] - wx, eval_affine(coef, lx, ly)[1] - wy)
            for (lx, ly), (wx, wy) in zip(probes, wpts)
        )
        if max_err >= tol:
            raise RuntimeError(
                "Core probe calibration residual too high for %s.%s: %.4f px >= %.2f px"
                % (model_rel, mid, max_err, tol)
            )
        cal[mid] = {"coef": coef, "max_err": max_err}
    return cal


# ------------------------- Slot resolution & alpha scanning -------------------------
def load_slot_config(model_rel, slots_json_path=None):
    """Resolve grid slot/world_bbox config from explicit path, drafts sidecar, or defaults."""
    base_defaults = dict(DEFAULT_GRID_SLOTS.get(model_rel, {}))

    def _merge(override):
        merged = dict(base_defaults)
        merged.update(override)
        return merged

    if slots_json_path:
        raw = json.loads(pathlib.Path(slots_json_path).read_text(encoding="utf-8"))
        if model_rel in raw:
            return _merge(raw[model_rel])
        mid_short = FIXTURE_TABLE[model_rel]["id"]
        if mid_short in raw:
            return _merge(raw[mid_short])
        return _merge(raw)
    mid_short = FIXTURE_TABLE[model_rel]["id"]
    for cand in (
        DRAFTS_DIR / ("%s_slots.json" % mid_short),
        DRAFTS_DIR / "slots_manifest.json",
    ):
        if cand.is_file():
            raw = json.loads(cand.read_text(encoding="utf-8"))
            if model_rel in raw:
                return _merge(raw[model_rel])
            if mid_short in raw:
                return _merge(raw[mid_short])
            if all(k in raw for k in FIXTURE_TABLE[model_rel]["meshes"]):
                return _merge(raw)
    if base_defaults:
        return base_defaults
    raise ValueError("No grid slot config found for %s" % model_rel)


def scan_slot_silhouette(alpha, tex_w, tex_h, slot, world_bbox, pad_texels=3):
    """Scan alpha > 0 inside slot, returning per-row (left_tx, right_tx) and opaque y-extent."""
    sx, sy, sw, sh = [int(round(v)) for v in slot]
    x_end = min(tex_w, sx + sw)
    y_end = min(tex_h, sy + sh)
    sx = max(0, sx)
    sy = max(0, sy)

    row_spans = {}
    top_ty = None
    bot_ty = None
    transparent_px = None

    for ty in range(sy, y_end):
        row_off = ty * tex_w
        left = None
        right = None
        for tx in range(sx, x_end):
            a = alpha[row_off + tx]
            if a > 0:
                if left is None:
                    left = tx
                right = tx
            elif transparent_px is None:
                transparent_px = (tx, ty)
        if left is not None:
            if top_ty is None:
                top_ty = ty
            bot_ty = ty
            row_spans[ty] = (max(sx, left - pad_texels), min(x_end - 1, right + pad_texels))

    if top_ty is None:
        raise ValueError("Slot %r has ZERO opaque pixels in texture_01.png!" % (slot,))

    # Ensure we find an alpha == 0 texel inside slot for parked vertices
    if transparent_px is None:
        transparent_px = (sx, sy)

    wx0, wy0, wx1, wy1 = world_bbox
    # Inverse of world_to_uv:
    # u_px = sx + (wx - wx0)/(wx1 - wx0) * sw
    # v_px = sy + (wy1 - wy)/(wy1 - wy0) * sh
    def ty_to_wy(ty):
        return wy1 - ((ty + 0.5 - sy) / float(sh)) * (wy1 - wy0)

    def tx_to_wx(tx):
        return wx0 + ((tx + 0.5 - sx) / float(sw)) * (wx1 - wx0)

    def wy_to_ty(wy):
        return sy + ((wy1 - wy) / float(wy1 - wy0)) * sh

    def band_x_extent(wy_center, wy_half_band):
        ty_a = max(sy, int(math.floor(wy_to_ty(wy_center + wy_half_band))))
        ty_b = min(y_end - 1, int(math.ceil(wy_to_ty(wy_center - wy_half_band))))
        if ty_a > ty_b:
            ty_a, ty_b = ty_b, ty_a
        lmin = None
        rmax = None
        for ty in range(ty_a, ty_b + 1):
            sp = row_spans.get(ty)
            if sp is not None:
                lmin = sp[0] if lmin is None else min(lmin, sp[0])
                rmax = sp[1] if rmax is None else max(rmax, sp[1])
        if lmin is None:
            # Fallback to nearest opaque row
            nearest = min(row_spans.keys(), key=lambda r: abs(r - 0.5 * (ty_a + ty_b)))
            lmin, rmax = row_spans[nearest]
        lx_w = tx_to_wx(lmin)
        rx_w = tx_to_wx(rmax)
        if rx_w - lx_w < 12.0:
            mid = 0.5 * (lx_w + rx_w)
            lx_w, rx_w = mid - 6.0, mid + 6.0
        return lx_w, rx_w

    return {
        "top_ty": top_ty,
        "bot_ty": bot_ty,
        "wy_top": ty_to_wy(max(sy, top_ty - pad_texels)),
        "wy_bot": ty_to_wy(min(y_end - 1, bot_ty + pad_texels)),
        "wy_bot_exact": ty_to_wy(bot_ty),
        "transparent_uv": ((transparent_px[0] + 0.5) / tex_w, (transparent_px[1] + 0.5) / tex_h),
        "band_x_extent": band_x_extent,
    }


def distribute_grid_ys(y_top, y_bot, n_rows, landmarks):
    """Build strictly decreasing world y coordinates from y_top to y_bot with denser rows near landmarks."""
    if n_rows < 2:
        raise ValueError("n_rows must be >= 2")
    # Build dense non-uniform density weight along [y_bot, y_top] and invert CDF
    samples = 400
    ys_s = [y_top - (y_top - y_bot) * (i / float(samples)) for i in range(samples + 1)]
    cum = [0.0]
    span = max(1.0, y_top - y_bot)
    for i in range(samples):
        ym = 0.5 * (ys_s[i] + ys_s[i + 1])
        w = 1.0
        for lm_y, lm_w, lm_sigma in landmarks:
            d = (ym - lm_y) / lm_sigma
            w += lm_w * math.exp(-0.5 * d * d)
        cum.append(cum[-1] + w * abs(ys_s[i] - ys_s[i + 1]) / span)
    total = cum[-1]
    out = [y_top]
    for k in range(1, n_rows - 1):
        target = total * (k / float(n_rows - 1))
        lo, hi = 0, samples
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if cum[mid] <= target:
                lo = mid
            else:
                hi = mid
        frac = (target - cum[lo]) / max(1e-9, cum[hi] - cum[lo])
        out.append(ys_s[lo] + frac * (ys_s[hi] - ys_s[lo]))
    out.append(y_bot)
    return out


# ------------------------- Barycentric migration for Kimono ArtMesh210 -------------------------
def _barycentric_2d(px, py, ax, ay, bx, by, cx, cy):
    det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(det) < 1e-12:
        return None
    l0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / det
    l1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / det
    l2 = 1.0 - l0 - l1
    return l0, l1, l2


def _point_tri_dist_sq(px, py, ax, ay, bx, by, cx, cy):
    # Distance to triangle centroid + vertices approximation for nearest-triangle selection
    mx = (ax + bx + cx) / 3.0
    my = (ay + by + cy) / 3.0
    d_c = (px - mx) ** 2 + (py - my) ** 2
    d_v = min((px - ax) ** 2 + (py - ay) ** 2, (px - bx) ** 2 + (py - by) ** 2, (px - cx) ** 2 + (py - cy) ** 2)
    return 0.5 * d_c + 0.5 * d_v


def migrate_multi_keyforms(new_default_lxy, orig_keyforms_lxy, orig_indices, default_kf=4):
    """Migrate all keyforms of ArtMesh210 via barycentric coordinates (design.md §2.4)."""
    p_def = orig_keyforms_lxy[default_kf]
    tris = []
    for t in range(0, len(orig_indices), 3):
        a, b, c = orig_indices[t], orig_indices[t + 1], orig_indices[t + 2]
        if a == b or b == c or a == c:
            continue
        ax, ay = p_def[a]
        bx, by = p_def[b]
        cx, cy = p_def[c]
        area2 = abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay))
        if area2 > 1e-6:
            tris.append((a, b, c, area2))
    if not tris:
        raise ValueError("No valid triangles in original ArtMesh210 for barycentric migration")

    n_kf = len(orig_keyforms_lxy)
    n_v = len(new_default_lxy)
    migrated = [[(0.0, 0.0)] * n_v for _ in range(n_kf)]

    for vi, (px, py) in enumerate(new_default_lxy):
        best_inside = None
        best_outside = None
        for a, b, c, area2 in tris:
            ax, ay = p_def[a]
            bx, by = p_def[b]
            cx, cy = p_def[c]
            bc = _barycentric_2d(px, py, ax, ay, bx, by, cx, cy)
            if bc is None:
                continue
            l0, l1, l2 = bc
            min_l = min(l0, l1, l2)
            if min_l >= -1e-4:
                if best_inside is None or min_l > best_inside[0]:
                    best_inside = (min_l, a, b, c, l0, l1, l2)
            else:
                # Prefer nearby well-conditioned triangles for bottom-hem extrapolation
                dsq = _point_tri_dist_sq(px, py, ax, ay, bx, by, cx, cy)
                score = dsq + 0.002 / max(area2, 1e-5)
                if best_outside is None or score < best_outside[0]:
                    best_outside = (score, a, b, c, l0, l1, l2)

        chosen = best_inside if best_inside is not None else best_outside
        if chosen is None:
            raise RuntimeError("Failed to find barycentric host triangle for vertex %d" % vi)
        _, a, b, c, l0, l1, l2 = chosen
        for kf in range(n_kf):
            pk = orig_keyforms_lxy[kf]
            nx = l0 * pk[a][0] + l1 * pk[b][0] + l2 * pk[c][0]
            ny = l0 * pk[a][1] + l1 * pk[b][1] + l2 * pk[c][1]
            migrated[kf][vi] = (nx, ny)
    return migrated


# ------------------------- Mesh builders -------------------------
def build_school_transplant_patches(parsed, fix, alpha, tex_w, tex_h):
    """Transplant verified School_Outfit ArtMesh27/63 geometry into Standard 4 variants."""
    school_dir = CLASSIFIED_ROOT / SCHOOL_MODEL_REL
    school_moc = next(school_dir.glob("*.moc3"))
    s_bytes = school_moc.read_bytes()
    s_parsed = parse_moc3(s_bytes)

    patches = {}
    for mid in ("ArtMesh27", "ArtMesh63"):
        sm = s_parsed["art_meshes"][mid]
        tm = parsed["art_meshes"][mid]
        if (sm["v"], sm["idx"], sm["kfc"]) != (tm["v"], tm["idx"], tm["kfc"]):
            raise ValueError("Capacity mismatch with School_Outfit for %s" % mid)

        # Verify texture_01.png has opaque pixels inside the School UV slot
        sx0, sy0, sx1, sy1 = SCHOOL_SLOT_BOXES[mid]
        opaque = 0
        for ty in range(sy0, min(tex_h, sy1 + 1)):
            row_off = ty * tex_w
            for tx in range(sx0, min(tex_w, sx1 + 1)):
                if alpha[row_off + tx] > 0:
                    opaque += 1
        if opaque < 1000:
            raise ValueError(
                "texture_01.png slot %s (%r) has only %d opaque pixels; misaligned with School UV!"
                % (mid, SCHOOL_SLOT_BOXES[mid], opaque)
            )

        xy_vals = list(struct.unpack_from("<%df" % (sm["v"] * 2), s_bytes, sm["off_xy"][0]))
        uv_vals = list(struct.unpack_from("<%df" % (sm["v"] * 2), s_bytes, sm["off_uv"]))
        idx_vals = list(struct.unpack_from("<%dh" % sm["idx"], s_bytes, sm["off_idx"]))
        patches[mid] = {
            "tex": 1,
            "keyforms_xy": [xy_vals],
            "uvs": uv_vals,
            "indices": idx_vals,
        }
    return patches


# Free-vertex world targets (|wx|, wy) for Kimono upper-arm sleek wide furisode sodeyama
# (ArtMesh53 uses -|wx|, ArtMesh54 uses +|wx|; all 12 glued shoulder vertices [0,7..17] stay bit-identical).
KIMONO_ARM_FREE_ABS_WORLD = {
    1: (178.0, 748.0),
    2: (208.0, 622.0),
    3: (256.0, 505.0),
    20: (302.0, 462.0),
    19: (368.0, 444.0),
    18: (432.0, 466.0),
    4: (458.0, 526.0),
    5: (447.63, 605.35),
    6: (401.81, 768.34),
}

KIMONO_HIDDEN_UV = (2.5 / 2048.0, 2.5 / 2048.0)


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _smoothstep(edge0, edge1, x):
    """Smoothstep supporting both ascending (edge0 < edge1) and descending (edge0 > edge1) ranges."""
    if edge0 == edge1:
        return 0.0 if x < edge0 else 1.0
    t = _clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _read_mesh_orig_kfs_and_idx(m_info, base_bytes):
    v = m_info["v"]
    kfs = []
    for off_x in m_info["off_xy"]:
        flat = struct.unpack_from("<%df" % (v * 2), base_bytes, off_x)
        kfs.append([(flat[2 * i], flat[2 * i + 1]) for i in range(v)])
    idx = list(struct.unpack_from("<%dh" % m_info["idx"], base_bytes, m_info["off_idx"]))
    return kfs, idx


def _kimono_forearm_canonical_st(orig_k1_pts, sign_x=1.0):
    pts = [(sign_x * x, y) for x, y in orig_k1_pts]
    y_top = 77.0
    st_list = []
    for x, y in pts:
        if y > -40.0:
            cap_t = _clamp((y - (-40.0)) / (y_top - (-40.0)), 0.0, 1.0)
            rad = math.sqrt(max(0.02, 1.0 - 0.78 * cap_t * cap_t))
            x_l = -126.0 * rad
            x_r = 104.0 * rad
        else:
            f2 = _clamp((-40.0 - y) / (-40.0 - (-485.0)), 0.0, 1.0)
            x_l = -126.0 + (-182.7 - (-126.0)) * f2
            x_r = 104.0 + (157.1 - 104.0) * f2
        s = _clamp((x - x_l) / max(10.0, x_r - x_l), 0.0, 1.0)
        y_bot = -485.0 + 53.3 * (s ** 1.15)
        t = _clamp((y_top - y) / max(10.0, y_top - y_bot), 0.0, 1.0)
        st_list.append((s, t))
    return st_list


def _kimono_forearm_delta_r(s, t, k):
    w_cuff = _smoothstep(0.14, 0.94, t)
    w_lip = _smoothstep(0.50, 1.00, t)
    w_dome = (1.0 - _smoothstep(0.00, 0.28, t)) ** 1.35
    w_neg = _smoothstep(0.55, 0.00, s)
    w_pos = _smoothstep(0.45, 1.00, s)
    # Full-length elbow-to-cuff +lx tuck (starts at v50 t=0.04) -> ZERO outer elbow angular kink!
    w_el_pos = _smoothstep(0.01, 0.14, t)
    w_lo_pos = _smoothstep(0.20, 0.94, t)
    # Smooth corner rounding on acute (s->0, t->1) shark-fin tip at raised angles k3/k4!
    w_fin = (1.0 - _smoothstep(0.00, 0.42, s)) ** 1.35 * _smoothstep(0.55, 1.00, t)

    dx, dy = 0.0, 0.0
    if k in (0, 1):
        # Hanging: tuck ENTIRE +lx edge (v50..cuff) inside ArtMesh53/276; lower front lip cleanly over black glove rim (-414)!
        dx += (-36.0 * w_el_pos - 56.0 * w_lo_pos) * w_pos
        dx += +64.0 * w_cuff * w_neg
        dy += (36.0 * (1.0 - s) + 8.0 * math.sin(math.pi * s)) * w_lip
    elif k == 2:
        # Bent (arm=20): wrist cleanly in upper 1/3, lowered lip over glove rim, retracted elbow dome
        dx += +58.0 * w_cuff * w_neg
        dx += (-18.0 * (1.0 - _smoothstep(0.05, 0.45, t)) + 10.0 * w_cuff) * w_pos
        dy += (32.0 * (1.0 - s) + 8.0 * math.sin(math.pi * s)) * w_lip
        dy += -30.0 * w_dome
        dx += -10.0 * w_dome * w_pos
    elif k == 3:
        # Raised chanting / chest (arm=30 — 00_Skill_01 R, 00_Happy_02 L, 00_Appeal_01 R): rounded organic cuff curve!
        dx += +28.0 * w_cuff * w_neg
        dx += +24.0 * w_cuff * w_pos
        dy += (14.0 * (1.0 - s) + 14.0 * math.sin(math.pi * s)) * w_lip
        dx += +36.0 * w_fin
        dy += +62.0 * w_fin
        dy += -42.0 * w_dome
        dx += -14.0 * w_dome * w_pos
    else:
        # High salute (arm=60 — 00_Serious_01 L at 46.0)
        dx += +22.0 * w_cuff * w_neg
        dx += -4.0 * w_cuff * w_pos
        dy += 6.0 * math.sin(math.pi * s) * w_lip
        dx += +18.0 * w_fin
        dy += +28.0 * w_fin
        dy += -24.0 * w_dome
    return dx, dy


def build_kimono_forearm_mesh(m_info, base_bytes, slot_cfg, tex_w):
    """Reshape wide furisode forearm front shell (ArtMesh34/21) & bind to texture_01 slot."""
    sign_x = float(slot_cfg["sign_x"])
    sx, sy, sw, sh = [float(v) for v in slot_cfg["slot"]]
    pad_x, pad_y = 24.0, 24.0
    uw = sw - 2.0 * pad_x
    uh = sh - 2.0 * pad_y

    orig_kfs, orig_idx = _read_mesh_orig_kfs_and_idx(m_info, base_bytes)
    st_list = _kimono_forearm_canonical_st(orig_kfs[1], sign_x=sign_x)

    keyforms_xy = []
    for k in range(len(orig_kfs)):
        flat = []
        for (ox, oy), (s, t) in zip(orig_kfs[k], st_list):
            x = sign_x * ox
            dx, dy = _kimono_forearm_delta_r(s, t, k)
            flat.extend((sign_x * (x + dx), oy + dy))
        keyforms_xy.append(flat)

    uvs_flat = []
    for s, t in st_list:
        u_local = s if sign_x > 0 else (1.0 - s)
        tx = sx + pad_x + u_local * uw
        ty = sy + pad_y + t * uh
        uvs_flat.extend((tx / float(tex_w), ty / float(tex_w)))

    return {
        "tex": 1,
        "keyforms_xy": keyforms_xy,
        "uvs": uvs_flat,
        "indices": orig_idx,
    }


def _kimono_cuff_canonical_pq(orig_k2_pts, sign_x=1.0):
    pts = [(sign_x * x, y) for x, y in orig_k2_pts]
    cx = 0.5 * (min(p[0] for p in pts) + max(p[0] for p in pts))
    cy = 0.5 * (min(p[1] for p in pts) + max(p[1] for p in pts))
    rx = 0.5 * (max(p[0] for p in pts) - min(p[0] for p in pts))
    ry = 0.5 * (max(p[1] for p in pts) - min(p[1] for p in pts))
    return [((x - cx) / rx, (y - cy) / ry) for x, y in pts]


def build_kimono_cuff_mesh(m_info, base_bytes, slot_cfg, tex_w):
    """Reshape deep crimson sodeguchi-ura inner cuff cavity (ArtMesh18/86) & bind to texture_01 slot."""
    sign_x = float(slot_cfg["sign_x"])
    sx, sy, sw, sh = [float(v) for v in slot_cfg["slot"]]
    pad_x, pad_y = 22.0, 22.0
    uw = sw - 2.0 * pad_x
    uh = sh - 2.0 * pad_y

    orig_kfs, orig_idx = _read_mesh_orig_kfs_and_idx(m_info, base_bytes)
    pq_list = _kimono_cuff_canonical_pq(orig_kfs[2], sign_x=sign_x)
    specs = [
        (-94.0, 14.0, -508.0, -360.0),
        (-108.0, 142.0, -525.0, -325.0),
        (-132.0, 180.0, -552.0, -288.0),
        (-152.0, 152.0, -555.0, -285.0),
    ]
    keyforms_xy = []
    for k_i, (x_neg, x_pos, y_bot, y_top) in enumerate(specs):
        cx = 0.5 * (x_neg + x_pos)
        rx = 0.5 * (x_pos - x_neg)
        cy = 0.5 * (y_bot + y_top)
        ry = 0.5 * (y_top - y_bot)
        flat = []
        for p, q in pq_list:
            x = cx + p * rx
            droop = -6.0 * max(0.0, p) * max(0.0, -q) if k_i in (1, 2) else 0.0
            y = cy + q * ry + droop
            flat.extend((sign_x * x, y))
        keyforms_xy.append(flat)

    uvs_flat = []
    for p, q in pq_list:
        u_loc = 0.5 * (p + 1.0) if sign_x > 0 else 0.5 * (1.0 - p)
        v_loc = 0.5 * (1.0 - q)
        tx = sx + pad_x + u_loc * uw
        ty = sy + pad_y + v_loc * uh
        uvs_flat.extend((tx / float(tex_w), ty / float(tex_w)))

    return {
        "tex": 1,
        "keyforms_xy": keyforms_xy,
        "uvs": uvs_flat,
        "indices": orig_idx,
    }


def build_kimono_forearm_skin_kfs(m_info, base_bytes):
    """Retract ONLY the hidden elbow-end skin dome (ly > -210) of ArtMesh17/73 inside the wide sleeve.

    - Vertices with ly <= -210 (entire wrist skin + fingerless glove) remain 100% bit-identical.
    - Strictly monotonic Jacobian (det J >= 0.18 > 0 everywhere) -> zero flipped triangles across all poses.
    """
    orig_kfs, _ = _read_mesh_orig_kfs_and_idx(m_info, base_bytes)
    out = []
    for pts in orig_kfs:
        flat = []
        for ox, oy in pts:
            w = _smoothstep(-210.0, 72.2, oy)
            nx = ox * (1.0 - 0.35 * w)
            ny = oy - 135.0 * w
            flat.extend((nx, ny))
        out.append(flat)
    return out


def build_kimono_plum_kfs(m_info, base_bytes, sign_x=1.0):
    """Lift & tuck forearm plum blossoms (ArtMesh283/266) cleanly inside reshaped wide furisode cuff & elbow."""
    orig_kfs, _ = _read_mesh_orig_kfs_and_idx(m_info, base_bytes)
    out = []
    for k in range(len(orig_kfs)):
        flat = []
        for ox, oy in orig_kfs[k]:
            x = sign_x * ox
            y = oy
            w_cuff = _smoothstep(-20.0, -445.0, y)
            w_lip = _smoothstep(-180.0, -475.0, y)
            w_pos = _smoothstep(-10.0, 155.0, x)
            w_neg = _smoothstep(10.0, -180.0, x)
            w_elbo = (1.0 - _smoothstep(-10.0, -220.0, y)) * _smoothstep(10.0, 155.0, x)
            w_dome = _smoothstep(-60.0, 80.0, y)
            w_fin = _smoothstep(-280.0, -475.0, y) * _smoothstep(-60.0, -180.0, x)
            if k in (0, 1):
                x += -86.0 * w_cuff * w_pos + 56.0 * w_cuff * w_neg - 34.0 * w_elbo
                y += +48.0 * w_lip
            elif k == 2:
                x += +4.0 * w_cuff * w_pos + 50.0 * w_cuff * w_neg - 44.0 * w_elbo
                y += +44.0 * w_lip - 30.0 * w_dome
            elif k == 3:
                x += +14.0 * w_cuff * w_pos + 24.0 * w_cuff * w_neg - 26.0 * w_elbo + 24.0 * w_fin
                y += +16.0 * w_lip + 32.0 * w_fin - 42.0 * w_dome
            else:
                x += -4.0 * w_cuff * w_pos + 18.0 * w_cuff * w_neg - 14.0 * w_elbo + 12.0 * w_fin
                y += +14.0 * w_fin - 20.0 * w_dome
            flat.extend((sign_x * x, y))
        out.append(flat)
    return out


def build_kimono_furisode_outer_kfs(m_info, base_bytes):
    """Align co-registered outer furisode tamoto panels (ArtMesh272..276 R, 256..260 L) tangent to elbow."""
    orig_kfs, _ = _read_mesh_orig_kfs_and_idx(m_info, base_bytes)
    out = []
    for kf, pts in enumerate(orig_kfs):
        flat = []
        for lx, ly in pts:
            w_left = (1.0 - _smoothstep(0.05, 0.55, lx)) ** 1.35
            w_right = _smoothstep(0.45, 0.95, lx) ** 1.35
            w_top = (1.0 - _smoothstep(0.05, 0.48, ly)) ** 1.25
            w_top_s = (1.0 - _smoothstep(0.05, 0.28, ly)) ** 1.20
            dlx, dly = 0.0, 0.0
            if kf == 1:
                w_el_l = w_left * (1.0 - _smoothstep(0.05, 0.24, ly))
                w_wr_l = w_left * _smoothstep(0.10, 0.34, ly) * _smoothstep(0.84, 0.48, ly)
                dlx += +0.048 * w_el_l
                dlx += -0.145 * w_wr_l
            elif kf in (2, 3):
                dlx += +0.068 * w_left * w_top
                dly += -0.026 * w_left * w_top_s
                dlx += +0.045 * w_right * w_top
            elif kf in (4, 5, 6):
                dlx += +0.054 * w_left * w_top
                dly += -0.032 * w_left * w_top_s
                dlx += +0.085 * w_right * w_top
            elif kf in (7, 8):
                dlx += +0.035 * w_left * w_top
                dlx += +0.065 * w_right * w_top
            elif kf == 9:
                dlx += +0.030 * w_right * w_top
            flat.extend((lx + dlx, ly + dly))
        out.append(flat)
    return out


def build_kimono_upper_arm_mesh(mid, m_info, base_bytes, orig_world_vp, coef, slot_cfg, tex_w):
    """Expand free lower/under-arm vertices of ArtMesh53/54 while keeping all 12 glued shoulder vertices & 23 triangles intact."""
    v_cap = m_info["v"]
    idx_cap = m_info["idx"]
    glued_set = set(m_info["glued_verts"])
    slot = slot_cfg["slot"]
    world_bbox = slot_cfg["world_bbox"]
    sign = -1.0 if mid == "ArtMesh53" else 1.0

    orig_lxy_flat = struct.unpack_from("<%df" % (v_cap * 2), base_bytes, m_info["off_xy"][0])
    orig_lxy = [(orig_lxy_flat[2 * i], orig_lxy_flat[2 * i + 1]) for i in range(v_cap)]
    orig_indices = list(struct.unpack_from("<%dh" % idx_cap, base_bytes, m_info["off_idx"]))

    out_lxy = [(0.0, 0.0)] * v_cap
    out_uv = [(0.0, 0.0)] * v_cap
    for vi in range(v_cap):
        if vi in glued_set:
            out_lxy[vi] = orig_lxy[vi]
            wx = orig_world_vp[2 * vi]
            wy = orig_world_vp[2 * vi + 1]
        else:
            ax, wy = KIMONO_ARM_FREE_ABS_WORLD[vi]
            wx = sign * ax
            out_lxy[vi] = invert_affine(coef, wx, wy)
        out_uv[vi] = world_to_uv(wx, wy, world_bbox, slot, tex=tex_w)

    return {
        "tex": 1,
        "keyforms_xy": [[c for pt in out_lxy for c in pt]],
        "uvs": [c for pt in out_uv for c in pt],
        "indices": orig_indices,
    }


def build_glue_aware_grid_mesh(
    mid, m_info, base_bytes, orig_world_vp, coef, slot_cfg, alpha, tex_w, tex_h, model_rel
):
    """Build structured grid preserving glued seam vertices (Winter/Swimsuit), Kimono upper arm, or 3-col / 2-col grid."""
    if slot_cfg.get("is_kimono_arm"):
        return build_kimono_upper_arm_mesh(mid, m_info, base_bytes, orig_world_vp, coef, slot_cfg, tex_w)
    if slot_cfg.get("is_kimono_forearm"):
        return build_kimono_forearm_mesh(m_info, base_bytes, slot_cfg, tex_w)
    if slot_cfg.get("is_kimono_cuff"):
        return build_kimono_cuff_mesh(m_info, base_bytes, slot_cfg, tex_w)

    v_cap = m_info["v"]
    idx_cap = m_info["idx"]
    glued_list = m_info["glued_verts"]
    glued_set = set(glued_list)
    slot = slot_cfg["slot"]
    world_bbox = slot_cfg["world_bbox"]
    is_warp = FIXTURE_TABLE[model_rel]["is_warp"]
    is_back_hem = bool(slot_cfg.get("is_back_hem", False))

    sil = scan_slot_silhouette(alpha, tex_w, tex_h, slot, world_bbox, pad_texels=3)
    target_min_y = float(slot_cfg.get("target_min_y", FLOOR_TARGET_Y))
    # Clamp grid bottom cleanly around painted silhouette bottom (ensuring landing at target_min_y)
    if is_warp and not is_back_hem:
        y_bot = target_min_y
    else:
        y_bot = min(sil["wy_bot"], target_min_y) if not is_back_hem else sil["wy_bot"]
    if not is_back_hem and not (FLOOR_MIN_Y <= y_bot <= FLOOR_MAX_Y):
        y_bot = max(FLOOR_MIN_Y + 2.0, min(FLOOR_MAX_Y - 2.0, sil["wy_bot_exact"]))

    # Landmark densities for each outfit family
    if is_warp:
        landmarks = [(-1440.0, 2.5, 90.0), (-1620.0, 2.5, 110.0), (-1780.0, 3.0, 80.0)]
    elif "Winter" in model_rel:
        landmarks = [(-740.0, 1.8, 120.0), (-1050.0, 3.0, 130.0), (-1580.0, 2.5, 110.0), (-1780.0, 3.0, 70.0)]
    else:
        landmarks = [(-740.0, 1.8, 120.0), (-1580.0, 2.5, 110.0), (-1740.0, 3.5, 70.0)]

    # Read original baseline local vertices (default keyform)
    def_kf = FIXTURE_TABLE[model_rel]["meshes"][mid].get("default_kf", 0)
    orig_lxy_flat = struct.unpack_from("<%df" % (v_cap * 2), base_bytes, m_info["off_xy"][def_kf])
    orig_lxy = [(orig_lxy_flat[2 * i], orig_lxy_flat[2 * i + 1]) for i in range(v_cap)]

    out_lxy = [(0.0, 0.0)] * v_cap
    out_uv = [(0.0, 0.0)] * v_cap
    out_idx = []

    if glued_list:
        # Preserve ALL glued vertices at their EXACT original local (lx, ly)!
        # Update their UVs via world_to_uv using their default-pose world coords.
        g_world = []
        for gv in glued_list:
            out_lxy[gv] = orig_lxy[gv]
            wx = orig_world_vp[2 * gv]
            wy = orig_world_vp[2 * gv + 1]
            u, v = world_to_uv(wx, wy, world_bbox, slot, tex=tex_w)
            out_uv[gv] = (u, v)
            g_world.append((gv, wx, wy))

        # Partition glued vertices into upper row (g0) and lower row (g1) by y median
        ys_sorted = sorted(item[2] for item in g_world)
        y_split = 0.5 * (ys_sorted[len(ys_sorted) // 2 - 1] + ys_sorted[len(ys_sorted) // 2])
        g0 = sorted([it for it in g_world if it[2] >= y_split], key=lambda it: it[1])
        g1 = sorted([it for it in g_world if it[2] < y_split], key=lambda it: it[1])
        if len(g0) != len(g1) or len(g0) < 2:
            raise RuntimeError("Unexpected glued row layout in %s.%s: %d vs %d" % (model_rel, mid, len(g0), len(g1)))

        m_cols = len(g0)
        # Quads between g0 and g1
        for j in range(m_cols - 1):
            a, b = g0[j][0], g0[j + 1][0]
            d, e = g1[j][0], g1[j + 1][0]
            out_idx.extend((a, d, b, b, d, e))

        # Free vertices form a 3-column grid starting ~110px below g1 (guarantees stretch ratio in [0.88, 1.12]!)
        free_vs = [v for v in range(v_cap) if v not in glued_set]
        cols = 3
        max_free_rows_v = len(free_vs) // cols
        # Reserve indices for g0-g1 (6*(m_cols-1)) and g1-f0 (3*(m_cols+1))
        used_top_idx = 6 * (m_cols - 1) + 3 * (m_cols + 1)
        max_free_rows_i = (idx_cap - used_top_idx) // (3 * 2 * (cols - 1)) + 1
        free_rows = min(max_free_rows_v, max_free_rows_i)
        if free_rows < 4:
            raise RuntimeError("Insufficient free vertex/index budget for %s.%s" % (model_rel, mid))

        y_g1_min = min(it[2] for it in g1)
        y_free0 = y_g1_min - 110.0
        row_ys = distribute_grid_ys(y_free0, y_bot, free_rows, landmarks)

        # Assign free vertex indices row by row
        grid_v = []
        cursor = 0
        for r in range(free_rows):
            row_ids = [free_vs[cursor], free_vs[cursor + 1], free_vs[cursor + 2]]
            cursor += 3
            grid_v.append(row_ids)
            wy = row_ys[r]
            half_band = 0.5 * (
                abs(row_ys[r] - row_ys[max(0, r - 1)]) if r > 0 else abs(row_ys[1] - row_ys[0])
            )
            half_band = max(half_band, 0.5 * abs(row_ys[min(free_rows - 1, r + 1)] - row_ys[r]), 12.0)
            lx_w, rx_w = sil["band_x_extent"](wy, half_band)
            # For top free row, ensure it spans at least the g1 x-range slightly padded so no fold occurs
            if r == 0:
                g1_lx = min(it[1] for it in g1)
                g1_rx = max(it[1] for it in g1)
                lx_w = min(lx_w, g1_lx - 2.0)
                rx_w = max(rx_w, g1_rx + 2.0)
            mx_w = 0.5 * (lx_w + rx_w)
            for vi, wx in zip(row_ids, (lx_w, mx_w, rx_w)):
                out_lxy[vi] = invert_affine(coef, wx, wy)
                out_uv[vi] = world_to_uv(wx, wy, world_bbox, slot, tex=tex_w)

        # Bridge g1 (m_cols verts) -> grid_v[0] (3 verts) monotonically without crossing
        f0 = grid_v[0]
        k1 = 1
        k2 = m_cols - 2
        for j in range(k1):
            out_idx.extend((g1[j][0], f0[0], g1[j + 1][0]))
        out_idx.extend((g1[k1][0], f0[0], f0[1]))
        for j in range(k1, k2):
            out_idx.extend((g1[j][0], f0[1], g1[j + 1][0]))
        out_idx.extend((g1[k2][0], f0[1], f0[2]))
        for j in range(k2, m_cols - 1):
            out_idx.extend((g1[j][0], f0[2], g1[j + 1][0]))

        # Standard 3-col quad strips down to sole/toes
        for r in range(free_rows - 1):
            for c in range(cols - 1):
                a = grid_v[r][c]
                b = grid_v[r][c + 1]
                d = grid_v[r + 1][c]
                e = grid_v[r + 1][c + 1]
                out_idx.extend((a, d, b, b, d, e))

        # Park any leftover free vertices under upper thigh with transparent UV
        park_wx = 0.5 * (g0[0][1] + g0[-1][1])
        park_wy = 0.5 * (g0[0][2] + g0[-1][2])
        park_lxy = invert_affine(coef, park_wx, park_wy)
        park_uv = sil["transparent_uv"]
        pad_v = grid_v[0][0]
        if cursor < len(free_vs):
            pad_v = free_vs[cursor]
            for extra_v in free_vs[cursor:]:
                out_lxy[extra_v] = park_lxy
                out_uv[extra_v] = park_uv
        if len(out_idx) > idx_cap or (idx_cap - len(out_idx)) % 3 != 0:
            raise RuntimeError("Index count overflow in glue-aware builder: %d > %d" % (len(out_idx), idx_cap))
        out_idx.extend([pad_v] * (idx_cap - len(out_idx)))
    else:
        # Un-glued structured grid: Bath (3x16), Kimono 208/209 (2x10), Kimono 210 (2x9)
        req_cols = 2 if is_warp else 3
        cols, rows, v_used, idx_used = plan_grid(v_cap, idx_cap, cols=req_cols)
        y_top = sil["wy_top"]
        row_ys = distribute_grid_ys(y_top, y_bot, rows, landmarks)

        for r in range(rows):
            wy = row_ys[r]
            half_band = 0.5 * (
                abs(row_ys[r] - row_ys[max(0, r - 1)]) if r > 0 else abs(row_ys[1] - row_ys[0])
            )
            half_band = max(half_band, 0.5 * abs(row_ys[min(rows - 1, r + 1)] - row_ys[r]), 12.0)
            lx_w, rx_w = sil["band_x_extent"](wy, half_band)
            if cols == 2:
                xs_w = (lx_w, rx_w)
            else:
                xs_w = (lx_w, 0.5 * (lx_w + rx_w), rx_w)
            for c, wx in enumerate(xs_w):
                vi = r * cols + c
                out_lxy[vi] = invert_affine(coef, wx, wy)
                out_uv[vi] = world_to_uv(wx, wy, world_bbox, slot, tex=tex_w)

        pad_v = 0
        if v_used < v_cap:
            pad_v = v_used
            park_wx = 0.5 * (world_bbox[0] + world_bbox[2])
            park_wy = y_top
            park_lxy = invert_affine(coef, park_wx, park_wy)
            park_uv = sil["transparent_uv"]
            for vi in range(v_used, v_cap):
                out_lxy[vi] = park_lxy
                out_uv[vi] = park_uv

        out_idx = build_indices(cols, rows, idx_cap, pad_v)

    # Multi-keyform migration for Kimono ArtMesh210 (kfc == 9)
    if m_info["kfc"] > 1:
        orig_kfs = []
        for off_x in m_info["off_xy"]:
            flat = struct.unpack_from("<%df" % (v_cap * 2), base_bytes, off_x)
            orig_kfs.append([(flat[2 * i], flat[2 * i + 1]) for i in range(v_cap)])
        orig_indices = list(struct.unpack_from("<%dh" % idx_cap, base_bytes, m_info["off_idx"]))
        migrated_kfs = migrate_multi_keyforms(out_lxy, orig_kfs, orig_indices, default_kf=def_kf)
        keyforms_xy = [[c for pt in kf_pts for c in pt] for kf_pts in migrated_kfs]
    else:
        keyforms_xy = [[c for pt in out_lxy for c in pt]]

    uvs_flat = [c for pt in out_uv for c in pt]
    return {
        "tex": 1,
        "keyforms_xy": keyforms_xy,
        "uvs": uvs_flat,
        "indices": out_idx,
    }


# ------------------------- Baseline & .model3.json helpers -------------------------
def load_baseline_entry(model_rel, fix):
    """Verify task6_baseline manifest and return baseline .moc3 bytes and paths."""
    mpath = BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        raise RuntimeError("Missing task6_baseline manifest at %s; run T6-01 first!" % mpath)
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    model_dir = CLASSIFIED_ROOT / model_rel
    moc_live = model_dir / fix["moc_name"]
    mj_candidates = sorted(model_dir.glob("*.model3.json"))
    if not moc_live.is_file() or len(mj_candidates) != 1:
        raise RuntimeError("Expected 1 .moc3 and 1 .model3.json in %s" % model_dir)
    mj_live = mj_candidates[0]

    moc_rel = moc_live.relative_to(REPO_ROOT).as_posix()
    mj_rel = mj_live.relative_to(REPO_ROOT).as_posix()
    for rel in (moc_rel, mj_rel):
        if rel not in manifest:
            raise RuntimeError("Baseline manifest missing entry: %s" % rel)
        meta = manifest[rel]
        bak = BASELINE_DIR / meta["backup_file"]
        if not bak.is_file():
            raise RuntimeError("Missing baseline backup file: %s" % bak)
        if stat.S_IMODE(bak.stat().st_mode) != 0o444:
            raise RuntimeError("Baseline backup not 0o444: %s" % bak)
        raw = bak.read_bytes()
        if len(raw) != meta["bytes"] or hashlib.sha256(raw).hexdigest() != meta["sha256"]:
            raise RuntimeError("Baseline backup SHA-256 mismatch: %s" % bak)

    base_moc_bytes = (BASELINE_DIR / manifest[moc_rel]["backup_file"]).read_bytes()
    return moc_live, mj_live, base_moc_bytes


def update_model3_json(mj_path):
    """Atomically register textures/texture_01.png preserving key order and EOL style."""
    raw_bytes = mj_path.read_bytes()
    use_crlf = b"\r\n" in raw_bytes
    had_trailing_nl = raw_bytes.endswith(b"\n")
    obj = json.loads(raw_bytes.decode("utf-8"))
    obj["FileReferences"]["Textures"] = ["textures/texture_00.png", "textures/texture_01.png"]
    out_text = json.dumps(obj, ensure_ascii=False, indent=2)
    if had_trailing_nl:
        out_text += "\n"
    if use_crlf:
        out_text = out_text.replace("\n", "\r\n")
    tmp_path = mj_path.parent / (".graft_tmp_%d_%s" % (os.getpid(), mj_path.name))
    try:
        tmp_path.write_bytes(out_text.encode("utf-8"))
        os.replace(tmp_path, mj_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


# ------------------------- Main CLI -------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Task 6 zero-shift .moc3 v2 binary patcher")
    ap.add_argument("--model", required=True, help="Relative path under classified/Megumin/ (e.g. 01_Standard_Variants/Megumin_Standard)")
    ap.add_argument("--plan", required=True, choices=["school_transplant", "grid"], help="Patch geometry plan")
    mode_grp = ap.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--dry-run", action="store_true", help="Parse, verify offsets & calibration, print writable ranges without writing")
    mode_grp.add_argument("--apply", action="store_true", help="Apply zero-shift patch atomically after baseline & Core verification")
    ap.add_argument("--slots-json", default=None, help="Optional JSON mapping meshId -> {slot, world_bbox, target_min_y}")
    ap.add_argument("--draw-order", type=float, default=None, help="Optional PartFoot drawOrder override (default: keep unchanged)")
    args = ap.parse_args(argv)

    model_rel = args.model.strip("/")
    if model_rel not in FIXTURE_TABLE:
        raise SystemExit("ERROR: --model %r is not one of the 8 Task 6 target models" % (model_rel,))
    fix = FIXTURE_TABLE[model_rel]
    model_id = fix["id"]

    if args.plan == "school_transplant" and not model_rel.startswith("01_Standard_Variants/"):
        raise SystemExit("ERROR: --plan school_transplant is only valid for 01_Standard_Variants/* (design.md §1.3)")

    model_dir = CLASSIFIED_ROOT / model_rel
    moc_live = model_dir / fix["moc_name"]
    if not moc_live.is_file():
        raise SystemExit("ERROR: missing moc3 file: %s" % moc_live)

    # Use pristine baseline .moc3 when available (required for --apply; preferred for --dry-run)
    if args.apply:
        moc_live, mj_live, base_bytes = load_baseline_entry(model_rel, fix)
    else:
        if (BASELINE_DIR / "manifest.sha256.json").is_file():
            _, _, base_bytes = load_baseline_entry(model_rel, fix)
        else:
            base_bytes = moc_live.read_bytes()

    parsed = parse_moc3(base_bytes)
    verify_against_fixture(model_rel, parsed)
    target_meshes = list(fix["meshes"].keys())
    extra_dos = fix.get("extra_draw_orders") or {}
    neutralize_meshes = fix.get("neutralize_meshes") or {}
    local_xy_meshes = fix.get("local_xy_meshes") or {}
    extra_param_defaults = fix.get("extra_param_defaults") or {}
    writable = get_writable_intervals(
        parsed,
        target_meshes,
        extra_draw_orders=extra_dos,
        neutralize_meshes=neutralize_meshes,
        local_xy_meshes=local_xy_meshes,
        extra_param_defaults=extra_param_defaults,
    )
    cal = calibrate_with_core(base_bytes, parsed, model_rel, fix)

    print("Model: %s (%s, %d bytes)" % (model_rel, fix["moc_name"], len(base_bytes)))
    print(
        "Fixture §3.1 offsets verified: OK (%d tex1 meshes, %d neutralized, %d local-XY, %d param defaults)"
        % (len(target_meshes), len(neutralize_meshes), len(local_xy_meshes), len(extra_param_defaults))
    )
    for mid in target_meshes:
        m = parsed["art_meshes"][mid]
        c = cal.get(mid)
        err_str = ("probe_err=%.4fpx" % c["max_err"]) if c is not None else "local_space"
        print(
            "  %s (ai=%d v=%d idx=%d kfc=%d glued=%d): tex@0x%x do@%s xy@%s uv@0x%x idx@0x%x | %s"
            % (
                mid, m["ai"], m["v"], m["idx"], m["kfc"], len(m["glued_verts"]),
                m["off_tex"], [hex(x) for x in m["off_do"]], [hex(x) for x in m["off_xy"]],
                m["off_uv"], m["off_idx"], err_str,
            )
        )
    for mid, efix in extra_dos.items():
        cur_do = struct.unpack_from("<f", base_bytes, efix["offset"])[0]
        if abs(cur_do - efix["from"]) > 1e-4:
            raise RuntimeError(
                "Extra drawOrder baseline value mismatch %s.%s @0x%x: got %.2f, expected %.2f"
                % (model_rel, mid, efix["offset"], cur_do, efix["from"])
            )
        print(
            "  [allowlisted drawOrder] %s kf%d @0x%x: %.1f -> %.1f"
            % (mid, efix["kf_index"], efix["offset"], efix["from"], efix["to"])
        )
    for pid, pfix in extra_param_defaults.items():
        cur_p = struct.unpack_from("<f", base_bytes, pfix["offset"])[0]
        if abs(cur_p - pfix["from"]) > 1e-4:
            raise RuntimeError(
                "Extra param default baseline mismatch %s.%s @0x%x: got %.2f, expected %.2f"
                % (model_rel, pid, pfix["offset"], cur_p, pfix["from"])
            )
        print(
            "  [allowlisted param default] %s pi=%d @0x%x: %.1f -> %.1f"
            % (pid, pfix["pi"], pfix["offset"], pfix["from"], pfix["to"])
        )
    print("Writable intervals (%d ranges, %d max bytes):" % (len(writable), sum(e - s for s, e in writable)))
    for s, e in writable:
        print("  [0x%06x, 0x%06x) (%d bytes)" % (s, e, e - s))

    if args.dry_run:
        tex1 = model_dir / "textures/texture_01.png"
        if tex1.is_file():
            w, h, _ = decode_png_alpha(tex1)
            print("texture_01.png present and valid IHDR: %dx%d 8-bit RGBA" % (w, h))
        else:
            print("texture_01.png: not yet generated (dry-run OK without texture)")
        print("TASK6_GRAFT_DRYRUN_OK model=%s" % model_id)
        return 0

    # --- APPLY PATH ---
    tex1 = model_dir / "textures/texture_01.png"
    if not tex1.is_file():
        raise SystemExit("ERROR: missing %s (texture_01.png must exist before --apply)" % tex1)
    tex_w, tex_h, alpha = decode_png_alpha(tex1)

    if args.plan == "school_transplant":
        patches = build_school_transplant_patches(parsed, fix, alpha, tex_w, tex_h)
    else:
        slot_cfgs = load_slot_config(model_rel, args.slots_json)
        # Inspect baseline default world positions once (for glued vertices)
        with tempfile.TemporaryDirectory(prefix="t6_base_ins_") as td:
            bmoc = pathlib.Path(td) / "base.moc3"
            bmoc.write_bytes(base_bytes)
            base_ins = run_headless_job({
                "mode": "inspect",
                "mocPath": str(bmoc),
                "includeDrawables": target_meshes,
                "includeParams": False,
                "includeParts": False,
            })
        base_dmap = {d["id"]: d for d in base_ins["drawables"]}
        patches = {}
        for mid in target_meshes:
            patches[mid] = build_glue_aware_grid_mesh(
                mid=mid,
                m_info=parsed["art_meshes"][mid],
                base_bytes=base_bytes,
                orig_world_vp=base_dmap[mid]["vertexPositions"],
                coef=cal[mid]["coef"] if mid in cal else None,
                slot_cfg=slot_cfgs[mid],
                alpha=alpha,
                tex_w=tex_w,
                tex_h=tex_h,
                model_rel=model_rel,
            )

    patched = bytearray(base_bytes)
    for mid in target_meshes:
        m = parsed["art_meshes"][mid]
        p = patches[mid]
        pack_i32(patched, m["off_tex"], [p["tex"]])
        if args.draw_order is not None:
            for off_d in m["off_do"]:
                pack_f32(patched, off_d, [args.draw_order])
        for off_x, kf_xy in zip(m["off_xy"], p["keyforms_xy"]):
            if len(kf_xy) != m["v"] * 2:
                raise RuntimeError("xy length mismatch for %s" % mid)
            pack_f32(patched, off_x, kf_xy)
        if len(p["uvs"]) != m["v"] * 2:
            raise RuntimeError("uv length mismatch for %s" % mid)
        pack_f32(patched, m["off_uv"], p["uvs"])
        if len(p["indices"]) != m["idx"]:
            raise RuntimeError("idx length mismatch for %s" % mid)
        pack_i16(patched, m["off_idx"], p["indices"])
    for mid in neutralize_meshes:
        m = parsed["art_meshes"][mid]
        pack_i32(patched, m["off_tex"], [1])
        pack_f32(patched, m["off_uv"], [c for _ in range(m["v"]) for c in KIMONO_HIDDEN_UV])
    for mid, lfix in local_xy_meshes.items():
        m = parsed["art_meshes"][mid]
        mode = lfix["local_mode"]
        if mode == "kimono_forearm_skin":
            kfs_xy = build_kimono_forearm_skin_kfs(m, base_bytes)
        elif mode == "kimono_plum":
            kfs_xy = build_kimono_plum_kfs(m, base_bytes, sign_x=float(lfix["sign_x"]))
        elif mode == "kimono_furisode_outer":
            kfs_xy = build_kimono_furisode_outer_kfs(m, base_bytes)
        else:
            raise RuntimeError("Unsupported local_mode %r for %s" % (mode, mid))
        for off_x, kf_xy in zip(m["off_xy"], kfs_xy):
            if len(kf_xy) != m["v"] * 2:
                raise RuntimeError("local_xy length mismatch for %s" % mid)
            pack_f32(patched, off_x, kf_xy)
    for mid, efix in extra_dos.items():
        cur_do = struct.unpack_from("<f", patched, efix["offset"])[0]
        if abs(cur_do - efix["from"]) > 1e-4:
            raise RuntimeError(
                "Extra drawOrder pre-write mismatch %s.%s @0x%x: %.2f != %.2f"
                % (model_rel, mid, efix["offset"], cur_do, efix["from"])
            )
        pack_f32(patched, efix["offset"], [efix["to"]])
    for pid, pfix in extra_param_defaults.items():
        cur_p = struct.unpack_from("<f", patched, pfix["offset"])[0]
        if abs(cur_p - pfix["from"]) > 1e-4:
            raise RuntimeError(
                "Extra param default pre-write mismatch %s.%s @0x%x: %.2f != %.2f"
                % (model_rel, pid, pfix["offset"], cur_p, pfix["from"])
            )
        pack_f32(patched, pfix["offset"], [pfix["to"]])

    # Verify zero-shift invariant against baseline
    assert_zero_shift(base_bytes, patched, writable)
    changed_bytes = sum(1 for a, b in zip(base_bytes, patched) if a != b)

    # Write temp file in model directory, validate with Cubism Core, then atomic os.replace
    tmp_moc = moc_live.parent / (".graft_tmp_%d_%s" % (os.getpid(), moc_live.name))
    try:
        tmp_moc.write_bytes(patched)
        # Inspect baseline & patched counts via Cubism Core
        with tempfile.TemporaryDirectory(prefix="t6_verify_") as td:
            bmoc = pathlib.Path(td) / "base.moc3"
            bmoc.write_bytes(base_bytes)
            base_check = run_headless_job({
                "mode": "inspect",
                "mocPath": str(bmoc),
                "includeDrawables": None,
                "includeParams": False,
                "includeParts": False,
            })
        verify_drawables = list(target_meshes) + list(neutralize_meshes.keys()) + list(local_xy_meshes.keys())
        new_check = run_headless_job({
            "mode": "inspect",
            "mocPath": str(tmp_moc),
            "includeDrawables": verify_drawables,
            "includeParams": bool(extra_param_defaults),
            "includeParts": False,
        })
        if new_check["counts"] != base_check["counts"]:
            raise RuntimeError("Cubism Core count drift: %r vs %r" % (new_check["counts"], base_check["counts"]))
        ndmap = {d["id"]: d for d in new_check["drawables"]}
        for mid in list(target_meshes) + list(neutralize_meshes.keys()):
            nd = ndmap[mid]
            m = parsed["art_meshes"][mid]
            if nd["textureIndex"] != 1:
                raise RuntimeError("Core reports textureIndex=%d for %s" % (nd["textureIndex"], mid))
            if nd["vertexCount"] != m["v"] or nd["indexCount"] != m["idx"]:
                raise RuntimeError("Core vertex/index count changed for %s" % mid)
        for mid in local_xy_meshes:
            nd = ndmap[mid]
            m = parsed["art_meshes"][mid]
            if nd["textureIndex"] != 0:
                raise RuntimeError("Core reports textureIndex=%d for tex0 mesh %s" % (nd["textureIndex"], mid))
            if nd["vertexCount"] != m["v"] or nd["indexCount"] != m["idx"]:
                raise RuntimeError("Core vertex/index count changed for %s" % mid)
        if extra_param_defaults:
            pmap = {p["id"]: p for p in new_check.get("parameters", [])}
            for pid, pfix in extra_param_defaults.items():
                if pid not in pmap:
                    raise RuntimeError("Core inspect missing parameter %s" % pid)
                got_def = pmap[pid]["default"]
                if abs(got_def - pfix["to"]) > 1e-4:
                    raise RuntimeError(
                        "Core extra param default self-check failed for %s: got %.3f, expected %.3f"
                        % (pid, got_def, pfix["to"])
                    )
        min_y = new_check["min_y_default"]
        if min_y is None or not (FLOOR_MIN_Y <= min_y <= FLOOR_MAX_Y):
            raise RuntimeError(
                "Patched default min_y=%.2f outside required band [%.1f, %.1f]!"
                % (min_y if min_y is not None else 0.0, FLOOR_MIN_Y, FLOOR_MAX_Y)
            )
        for mid, efix in extra_dos.items():
            v_po = efix.get("verify_param_overrides")
            if v_po:
                eo_check = run_headless_job({
                    "mode": "inspect",
                    "mocPath": str(tmp_moc),
                    "paramOverrides": v_po,
                    "includeDrawables": None,
                    "includeParams": False,
                    "includeParts": False,
                })
                eo_dmap = {d["id"]: d for d in eo_check["drawables"]}
                got_do = eo_dmap[mid]["drawOrder"]
                if abs(got_do - efix["to"]) > 1e-3:
                    raise RuntimeError(
                        "Core extra drawOrder self-check failed for %s: got %.2f, expected %.2f"
                        % (mid, got_do, efix["to"])
                    )
        os.replace(tmp_moc, moc_live)
    finally:
        if tmp_moc.exists():
            tmp_moc.unlink()

    update_model3_json(mj_live)
    print("Core self-check OK: min_y_default=%.2f counts=%s" % (min_y, new_check["counts"]))
    print("TASK6_GRAFT_OK model=%s changed_bytes=%d" % (model_id, changed_bytes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
