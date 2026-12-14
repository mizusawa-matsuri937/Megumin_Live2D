#!/usr/bin/env python3
"""Unified local server for Megumin Live2D + Qwen3-TTS Lip-Sync Studio.

Reuses the existing Apple MLX Qwen3-TTS worker (`Megumin_Live_Playground/worker_qwen.py`)
and serves ONLY the perfected school-uniform Megumin Live2D model (`Megumin_School_Outfit`)
plus Studio frontend assets on a single origin (default http://127.0.0.1:8790/).
"""

import argparse
import atexit
import copy
import http.client
import importlib
import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import memory_store
from llm_client import (
    DEFAULT_MODEL_PROFILE,
    DEFAULT_STANDARD_SLOTS_PY,
    LLMClientError,
    StatelessLLMClient,
    VALID_11_OUTFITS,
    VALID_5_VFX_PRESETS,
    detect_autonomous_costume_context,
    detect_user_costume_request,
    is_autonomous_costume_ready,
    is_costume_inquiry,
    is_costume_persistence_followup,
    normalize_costume_state_py,
    plan_slot_transition_py,
    redact_secrets,
    validate_and_normalize_costume_action,
)
from memory_store import MemoryStore, SQLiteMemoryStore

try:
    from rag_retriever import MeguminRagRetriever
except ImportError:
    MeguminRagRetriever = None  # type: ignore[assignment]

try:
    _MEMORY_CONSOLIDATOR_MOD = importlib.import_module("memory_consolidator")
    LongTermMemoryConsolidator = getattr(
        _MEMORY_CONSOLIDATOR_MOD,
        "LongTermMemoryConsolidator",
        getattr(_MEMORY_CONSOLIDATOR_MOD, "MemoryConsolidator", None),
    )
except ImportError:
    _MEMORY_CONSOLIDATOR_MOD = None
    LongTermMemoryConsolidator = None

WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
PLAYGROUND_DIR = os.path.join(WORKSPACE_DIR, "Megumin_Live_Playground")
CLASSIFIED_MEGUMIN_DIR = os.path.join(WORKSPACE_DIR, "classified", "Megumin")
CLASSIFIED_MEGUMIN_DIR_REAL = os.path.realpath(CLASSIFIED_MEGUMIN_DIR)
MODEL_DIR = os.path.join(
    CLASSIFIED_MEGUMIN_DIR,
    "02_Casual_Seasonal",
    "Megumin_School_Outfit",
)
MODEL_DIR_REAL = os.path.realpath(MODEL_DIR)
MODEL3_FILENAME = "Megumin (Explosive Devotion).model3.json"
DEMO_SAMPLES_DIR = os.path.join(STUDIO_DIR, "assets")
DEFAULT_DEMO_SAMPLE = "demo_CN04_excited.wav"

MOTION_LABELS = {
    "00_Wait_01": "待机呼吸",
    "00_Happy_01": "开心 01",
    "00_Happy_02": "开心 02",
    "00_Excite_01": "兴奋激动",
    "00_Excite_02": "兽耳兴奋亮相",
    "00_Pride_01": "骄傲得意",
    "00_Appeal_01": "展示自我",
    "00_Skill_01": "爆炎咏唱 01",
    "00_Skill_02": "爆裂虚脱",
    "00_Anger_01": "生气 01",
    "00_Anger_02": "气鼓鼓 02",
    "00_Anger_03": "爆发怒气 03",
    "00_Cry_01": "委屈哭泣",
    "00_Sad_01": "难过失落",
    "00_Shame_01": "害羞脸红",
    "00_Surprise_01": "惊讶吓一跳",
    "00_Doubt_01": "怀疑审视",
    "00_Puzzle_01": "困惑歪头",
    "00_Serious_01": "认真严肃",
    "00_Upset_01": "慌张动摇",
    "102_めぐみん": "星夜眨眼定格",
    "20_Expression_Smile_01": "微笑",
    "20_Expression_Shame_01": "害羞",
    "20_Expression_Serious_01": "认真",
    "20_Expression_Anger_01": "生气",
    "20_Expression_Sad_01": "难过",
    "20_Expression_Puzzle_01": "困惑 A",
    "20_Expression_Puzzle_02": "困惑 B",
    "20_Expression_Upset_01": "慌张冷汗",
    "20_Expression_Eye_01": "红瞳发光",
}

ALLOWED_MODEL_ASSET_SUFFIXES = (
    ".moc3",
    ".model3.json",
    ".physics3.json",
    ".motion3.json",
    ".png",
)

NATIVE5_CARRIER_IDS = frozenset(
    {
        "Megumin_Pajamas",
        "Megumin_Cafe_Worker",
        "Megumin_Evening_Dress_Star_Show",
        "Megumin_Legendary_Adventurer",
        "Megumin_Maid_Matching_Pose",
    }
)

ARM_ORDER_05_FIXES = {
    "00_Doubt_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Happy_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Puzzle_01.motion3.json": ("PARAM_ARM_R_ORDER", "PARAM_ARM_L_ORDER"),
    "00_Upset_01.motion3.json": ("PARAM_ARM_R_ORDER",),
    "00_Wait_01.motion3.json": ("PARAM_ARM_L_ORDER",),
}

TARGET_RANK = {"Model": 0, "Parameter": 1, "PartOpacity": 2}
MAID_ARTMESH240_OFFSET = 0x14E1C

VFX_PRESETS = (
    {"id": "crimson_magic_circle", "label": "红魔爆炎魔法阵", "duration_ms": 900, "swap_peak_ms": 350},
    {"id": "starry_smoke", "label": "星光魔力烟雾", "duration_ms": 900, "swap_peak_ms": 350},
    {"id": "flame_burst", "label": "深红烈焰迸发", "duration_ms": 880, "swap_peak_ms": 340},
    {"id": "petal_swirl", "label": "绯樱花瓣旋风", "duration_ms": 920, "swap_peak_ms": 360},
    {"id": "none", "label": "无特效瞬切", "duration_ms": 0, "swap_peak_ms": 0},
)

COSTUME_OUTFITS = (
    {
        "id": "standard",
        "name": "红魔冒险者常服",
        "category": "01_Standard_Variants",
        "category_label": "常服与配饰衍生",
        "summary": "红魔族标志性绯红短裙冒险装（右腿白绷带、左腿深灰紫长袜与暖橙棕皮靴），支持魔导帽/兽耳、披风与封印眼罩自由穿脱。",
        "supports_slots": True,
        "default_carrier": "Megumin_No_Hat_or_Cape",
        "carriers": [
            "Megumin_No_Hat_or_Cape",
            "Megumin_Standard",
            "Megumin_Standard_Eyepatch",
            "Megumin_Standard_BeastEars_Variant",
        ],
        "debut_motion": "00_Appeal_01",
        "exclusive_motions": ["00_Excite_02"],
    },
    {
        "id": "school_outfit",
        "name": "红魔之里校服",
        "category": "02_Casual_Seasonal",
        "category_label": "日常与季节",
        "summary": "红魔之里魔法学园制服配深红披风、胸前蝴蝶结与爆炎长筒皮靴。",
        "supports_slots": False,
        "default_carrier": "Megumin_School_Outfit",
        "carriers": ["Megumin_School_Outfit"],
        "debut_motion": "00_Pride_01",
        "exclusive_motions": [],
    },
    {
        "id": "winter_outfit",
        "name": "冬日白斗篷雪地靴装",
        "category": "02_Casual_Seasonal",
        "category_label": "日常与季节",
        "summary": "纯白毛边保暖冬装斗篷配暗红内搭与雪地靴，适合严寒与雪天出门。",
        "supports_slots": False,
        "default_carrier": "Megumin_Winter_Outfit",
        "carriers": ["Megumin_Winter_Outfit"],
        "debut_motion": "00_Happy_02",
        "exclusive_motions": [],
    },
    {
        "id": "swimsuit",
        "name": "夏日荷叶边泳装",
        "category": "02_Casual_Seasonal",
        "category_label": "日常与季节",
        "summary": "红白撞色荷叶边蝴蝶结夏日泳装配赤脚造型，清凉活泼略带害羞。",
        "supports_slots": False,
        "default_carrier": "Megumin_Swimsuit",
        "carriers": ["Megumin_Swimsuit"],
        "debut_motion": "00_Shame_01",
        "exclusive_motions": [],
    },
    {
        "id": "bath",
        "name": "温泉浴巾装",
        "category": "02_Casual_Seasonal",
        "category_label": "日常与季节",
        "summary": "刚出浴的轻柔白色温泉浴巾配赤脚造型，带着淡淡热气与不好意思。",
        "supports_slots": False,
        "default_carrier": "Megumin_Bath",
        "carriers": ["Megumin_Bath"],
        "debut_motion": "00_Shame_01",
        "exclusive_motions": [],
    },
    {
        "id": "pajamas",
        "name": "居家宽松睡衣",
        "category": "02_Casual_Seasonal",
        "category_label": "日常与季节",
        "summary": "柔软舒适的宽松居家睡衣与浅色系领口，适合深夜闲聊与入睡前放松。",
        "supports_slots": False,
        "default_carrier": "Megumin_Pajamas",
        "carriers": ["Megumin_Pajamas"],
        "debut_motion": "00_Happy_01",
        "exclusive_motions": [],
    },
    {
        "id": "cafe_worker",
        "name": "咖啡厅侍者制服",
        "category": "03_Event_Limited",
        "category_label": "活动与限定",
        "summary": "头戴蝴蝶结发带、系着白色围裙与荷叶裙摆的咖啡厅打工侍者制服。",
        "supports_slots": False,
        "default_carrier": "Megumin_Cafe_Worker",
        "carriers": ["Megumin_Cafe_Worker"],
        "debut_motion": "00_Appeal_01",
        "exclusive_motions": [],
    },
    {
        "id": "evening_dress",
        "name": "星夜舞台晚礼服",
        "category": "03_Event_Limited",
        "category_label": "活动与限定",
        "summary": "配羽饰发饰与三层华丽长裙摆的星夜舞台晚礼服，解锁专属星夜眨眼红瞳定格动作。",
        "supports_slots": False,
        "default_carrier": "Megumin_Evening_Dress_Star_Show",
        "carriers": ["Megumin_Evening_Dress_Star_Show"],
        "debut_motion": "102_めぐみん",
        "exclusive_motions": ["102_めぐみん"],
    },
    {
        "id": "legendary_adventurer",
        "name": "传说大魔法师盛装",
        "category": "03_Event_Limited",
        "category_label": "活动与限定",
        "summary": "高耸尖顶大魔导帽、华丽大法袍与项链指环加持的传说级大魔法师盛装。",
        "supports_slots": False,
        "default_carrier": "Megumin_Legendary_Adventurer",
        "carriers": ["Megumin_Legendary_Adventurer"],
        "debut_motion": "00_Skill_01",
        "exclusive_motions": [],
    },
    {
        "id": "maid",
        "name": "红魔哥特女仆装",
        "category": "03_Event_Limited",
        "category_label": "活动与限定",
        "summary": "蕾丝发带头饰、黑白哥特荷叶围裙与多层裙边的红魔风女仆装。",
        "supports_slots": False,
        "default_carrier": "Megumin_Maid_Matching_Pose",
        "carriers": ["Megumin_Maid_Matching_Pose"],
        "debut_motion": "00_Shame_01",
        "exclusive_motions": [],
    },
    {
        "id": "new_year_kimono",
        "name": "新年振袖行灯袴和服",
        "category": "03_Event_Limited",
        "category_label": "活动与限定",
        "summary": "椿花流苏发饰、华美二尺宽袖振袖、行灯袴与白足袋草履的新年贺正和服。",
        "supports_slots": False,
        "default_carrier": "Megumin_New_Year_Kimono",
        "carriers": ["Megumin_New_Year_Kimono"],
        "debut_motion": "00_Happy_02",
        "exclusive_motions": [],
    },
)


def _carrier_entry(
    carrier_id,
    outfit_id,
    category,
    name,
    model3_filename,
    min_y_default,
    floor_align_dy,
    debut_motion,
    motions_count=19,
    exclusive_motions=(),
):
    return {
        "id": carrier_id,
        "outfit_id": outfit_id,
        "category": category,
        "name": name,
        "model3_filename": model3_filename,
        "model_url": f"/models/{carrier_id}/" + urllib.parse.quote(model3_filename, safe="()_-."),
        "min_y_default": float(min_y_default),
        "floor_align_dy": float(floor_align_dy),
        "head_center_y": 1492.63,
        "waist_y": 100.0,
        "debut_motion": debut_motion,
        "motions_count": int(motions_count),
        "expressions_count": 9,
        "exclusive_motions": list(exclusive_motions),
    }


COSTUME_CARRIERS_BY_ID = {
    "Megumin_No_Hat_or_Cape": _carrier_entry(
        "Megumin_No_Hat_or_Cape",
        "standard",
        "01_Standard_Variants",
        "惠惠 · 红魔常服（无帽无披风基底）",
        "Megumin (Unknown).model3.json",
        -1797.62,
        -0.38,
        "00_Appeal_01",
    ),
    "Megumin_Standard": _carrier_entry(
        "Megumin_Standard",
        "standard",
        "01_Standard_Variants",
        "惠惠 · 红魔冒险者常服",
        "Megumin (Standard).model3.json",
        -1797.62,
        -0.38,
        "00_Appeal_01",
    ),
    "Megumin_Standard_Eyepatch": _carrier_entry(
        "Megumin_Standard_Eyepatch",
        "standard",
        "01_Standard_Variants",
        "惠惠 · 红魔常服（封印眼罩）",
        "Megumin (Unknown).model3.json",
        -1797.62,
        -0.38,
        "00_Pride_01",
    ),
    "Megumin_Standard_BeastEars_Variant": _carrier_entry(
        "Megumin_Standard_BeastEars_Variant",
        "standard",
        "01_Standard_Variants",
        "惠惠 · 红魔常服（灵动兽耳）",
        "Megumin (Unknown).model3.json",
        -1797.62,
        -0.38,
        "00_Excite_02",
        motions_count=20,
        exclusive_motions=("00_Excite_02",),
    ),
    "Megumin_School_Outfit": _carrier_entry(
        "Megumin_School_Outfit",
        "school_outfit",
        "02_Casual_Seasonal",
        "惠惠 · 红魔校服（爆炎皮靴版）",
        "Megumin (Explosive Devotion).model3.json",
        -1797.62,
        -0.38,
        "00_Pride_01",
    ),
    "Megumin_Winter_Outfit": _carrier_entry(
        "Megumin_Winter_Outfit",
        "winter_outfit",
        "02_Casual_Seasonal",
        "惠惠 · 冬日白斗篷雪地靴装",
        "Megumin (Winter Layers).model3.json",
        -1800.15,
        2.15,
        "00_Happy_02",
    ),
    "Megumin_Swimsuit": _carrier_entry(
        "Megumin_Swimsuit",
        "swimsuit",
        "02_Casual_Seasonal",
        "惠惠 · 夏日荷叶边泳装",
        "Megumin (Beachgoer).model3.json",
        -1801.68,
        3.68,
        "00_Shame_01",
    ),
    "Megumin_Bath": _carrier_entry(
        "Megumin_Bath",
        "bath",
        "02_Casual_Seasonal",
        "惠惠 · 温泉浴巾装",
        "Megumin (Squeaky Clean).model3.json",
        -1801.66,
        3.66,
        "00_Shame_01",
    ),
    "Megumin_Pajamas": _carrier_entry(
        "Megumin_Pajamas",
        "pajamas",
        "02_Casual_Seasonal",
        "惠惠 · 居家宽松睡衣",
        "Megumin (Pajama Party).model3.json",
        -1793.49,
        -4.51,
        "00_Happy_01",
    ),
    "Megumin_Cafe_Worker": _carrier_entry(
        "Megumin_Cafe_Worker",
        "cafe_worker",
        "03_Event_Limited",
        "惠惠 · 咖啡厅侍者制服",
        "Megumi, a cafe worker..model3.json",
        -1773.09,
        -24.91,
        "00_Appeal_01",
    ),
    "Megumin_Evening_Dress_Star_Show": _carrier_entry(
        "Megumin_Evening_Dress_Star_Show",
        "evening_dress",
        "03_Event_Limited",
        "惠惠 · 星夜舞台晚礼服",
        "Megumi is the star of tonight's show..model3.json",
        -1779.29,
        -18.71,
        "102_めぐみん",
        motions_count=20,
        exclusive_motions=("102_めぐみん",),
    ),
    "Megumin_Legendary_Adventurer": _carrier_entry(
        "Megumin_Legendary_Adventurer",
        "legendary_adventurer",
        "03_Event_Limited",
        "惠惠 · 传说大魔法师盛装",
        "Megumi, the legendary adventurer..model3.json",
        -1764.92,
        -33.08,
        "00_Skill_01",
    ),
    "Megumin_Maid_Matching_Pose": _carrier_entry(
        "Megumin_Maid_Matching_Pose",
        "maid",
        "03_Event_Limited",
        "惠惠 · 红魔哥特女仆装",
        "Matching pose] Megumi.model3.json",
        -1786.18,
        -11.82,
        "00_Shame_01",
    ),
    "Megumin_New_Year_Kimono": _carrier_entry(
        "Megumin_New_Year_Kimono",
        "new_year_kimono",
        "03_Event_Limited",
        "惠惠 · 新年振袖行灯袴和服",
        "New Year's card game] Megumi.model3.json",
        -1787.20,
        -10.80,
        "00_Happy_02",
    ),
}

COSTUME_OUTFITS_BY_ID = {o["id"]: o for o in COSTUME_OUTFITS}

CARRIER_DIRS_REAL = {
    cid: os.path.realpath(os.path.join(CLASSIFIED_MEGUMIN_DIR, meta["category"], cid))
    for cid, meta in COSTUME_CARRIERS_BY_ID.items()
}

COSTUME_CATALOG = {
    "ok": True,
    "default_outfit": "school_outfit",
    "standard_default_slots": dict(DEFAULT_STANDARD_SLOTS_PY),
    "vfx_presets": [dict(v) for v in VFX_PRESETS],
    "outfits": [copy.deepcopy(o) for o in COSTUME_OUTFITS],
    "carriers": {cid: copy.deepcopy(meta) for cid, meta in COSTUME_CARRIERS_BY_ID.items()},
}


def build_costumes_catalog_payload():
    """Return a deep copy of the read-only 11-outfit -> 14-carrier catalog for GET /api/costumes."""
    return copy.deepcopy(COSTUME_CATALOG)

EXPRESSION_ORDER = [
    "20_Expression_Smile_01",
    "20_Expression_Shame_01",
    "20_Expression_Serious_01",
    "20_Expression_Anger_01",
    "20_Expression_Sad_01",
    "20_Expression_Puzzle_01",
    "20_Expression_Puzzle_02",
    "20_Expression_Upset_01",
    "20_Expression_Eye_01",
]

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".wasm": "application/wasm",
    ".json": "application/json; charset=utf-8",
    ".map": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".moc3": "application/octet-stream",
    ".bin": "application/octet-stream",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
}

PROXY_WAV_HEADERS = (
    "X-Gen-Time",
    "X-Audio-Duration",
    "X-RTF",
    "X-Sample-Rate",
    "X-RSS-MB",
    "X-Backend",
)


def _try_set_tcp_nodelay(sock) -> bool:
    """Best-effort TCP_NODELAY enablement; safely no-ops for non-socket stubs (e.g. BytesIO)."""
    if sock is None:
        return False
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return True
    except Exception:
        return False


def get_hw_info():
    try:
        cpu = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
        mem = int(
            subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
        )
        return {"cpu": cpu, "mem_gb": round(mem / (1024 ** 3))}
    except Exception:
        return {"cpu": "Apple Silicon", "mem_gb": 24}


HW_INFO = get_hw_info()

WORKER_STATE = {
    "port": 18761,
    "proc": None,
    "spawned_by_us": False,
    "log_fp": None,
}

# Bypass any system/env HTTP_PROXY for local 127.0.0.1 worker calls
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fetch_health(port, timeout=2.5):
    try:
        with LOCAL_OPENER.open(
            f"http://127.0.0.1:{port}/health", timeout=timeout
        ) as r:
            d = json.loads(r.read().decode("utf-8"))
            d["reachable"] = True
            return d
    except Exception as e:
        return {
            "reachable": False,
            "loaded": False,
            "loading": False,
            "error": str(e),
        }


_WORKER_STRIPPED_ENV_KEYS = (
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "LLM_API_KEY",
    "OPENAI_API_KEY",
    "LLM_ENV_FILE",
)


def ensure_qwen_worker(worker_port, preload=True):
    """Reuse an already-running worker on worker_port, otherwise spawn one."""
    WORKER_STATE["port"] = worker_port
    existing = fetch_health(worker_port, timeout=1.0)
    if existing.get("reachable"):
        print(
            f"[Studio] Reusing existing Qwen3-TTS worker on http://127.0.0.1:{worker_port} "
            f"(precision={existing.get('precision')}, loaded={existing.get('loaded')})",
            flush=True,
        )
        return

    venv_py = os.path.join(PLAYGROUND_DIR, ".venv_qwen", "bin", "python")
    worker_py = os.path.join(PLAYGROUND_DIR, "worker_qwen.py")
    if not os.path.isfile(venv_py) or not os.path.isfile(worker_py):
        print(
            f"[Studio] Warning: Qwen3 worker missing ({venv_py} / {worker_py}); "
            "Live2D & demo sample will still work.",
            flush=True,
        )
        return

    log_dir = os.path.join(STUDIO_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "worker_qwen.log")
    log_fp = open(log_path, "w", encoding="utf-8")

    env_q = os.environ.copy()
    for _secret_env in _WORKER_STRIPPED_ENV_KEYS:
        env_q.pop(_secret_env, None)
    env_q["QWEN_PORT"] = str(worker_port)
    env_q["QWEN_PRECISION"] = os.environ.get("QWEN_PRECISION", "8bit")
    env_q["PRELOAD"] = "1" if preload else "0"
    env_q["HF_HUB_OFFLINE"] = "1"
    env_q["TRANSFORMERS_OFFLINE"] = "1"

    proc = subprocess.Popen(
        [venv_py, "-u", worker_py],
        cwd=PLAYGROUND_DIR,
        env=env_q,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
    )
    WORKER_STATE["proc"] = proc
    WORKER_STATE["spawned_by_us"] = True
    WORKER_STATE["log_fp"] = log_fp
    print(
        f"[Studio] Spawned worker_qwen (pid={proc.pid}, :{worker_port}, "
        f"preload={'1' if preload else '0'}, log={log_path})",
        flush=True,
    )


def stop_spawned_worker():
    """Terminate child worker cleanly ONLY if this server spawned it."""
    if not WORKER_STATE["spawned_by_us"]:
        return
    proc = WORKER_STATE.get("proc")
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2.0)
            except Exception:
                pass
        except Exception:
            pass
    WORKER_STATE["proc"] = None
    WORKER_STATE["spawned_by_us"] = False
    log_fp = WORKER_STATE.get("log_fp")
    if log_fp is not None:
        try:
            log_fp.close()
        except Exception:
            pass
        WORKER_STATE["log_fp"] = None


def extract_expression_snapshot(motion_data):
    """Extract parameter target values from a motion3.json for live overlay mixing."""
    params = {}
    for c in motion_data.get("Curves", []):
        if c.get("Target") != "Parameter":
            continue
        segs = c.get("Segments", [])
        if len(segs) < 2:
            continue
        pts = [(segs[0], segs[1])]
        i = 2
        while i < len(segs):
            st = segs[i]
            if st in (0, 2, 3) and i + 2 < len(segs):
                pts.append((segs[i + 1], segs[i + 2]))
                i += 3
            elif st == 1 and i + 6 < len(segs):
                pts.append((segs[i + 5], segs[i + 6]))
                i += 7
            else:
                break
        cid = c.get("Id")
        if cid == "PARAM_LIGHT":
            val = max((v for _, v in pts), key=lambda x: abs(x))
        else:
            val = pts[-1][1]
        params[cid] = round(float(val), 4)
    return params


def resolve_carrier_asset_safe(carrier_dir_real, raw_rel_path):
    """Resolve carrier asset safely while allowing legitimate '..model3.json' filenames."""
    if not raw_rel_path or "\x00" in raw_rel_path or "%00" in raw_rel_path.lower():
        return None
    dec1 = urllib.parse.unquote(raw_rel_path)
    dec2 = urllib.parse.unquote(dec1)
    for candidate_rel in (raw_rel_path, dec1, dec2):
        if "\x00" in candidate_rel or "\\" in candidate_rel or candidate_rel.startswith("/"):
            return None
        parts = candidate_rel.split("/")
        for seg in parts:
            if seg in ("", ".", "..") or seg.startswith(".") or seg.lower().endswith(".bak"):
                return None
    lower_dec = dec1.lower()
    if not lower_dec.endswith(ALLOWED_MODEL_ASSET_SUFFIXES):
        return None
    full_real = os.path.realpath(os.path.join(carrier_dir_real, dec1))
    prefix = carrier_dir_real if carrier_dir_real.endswith(os.sep) else carrier_dir_real + os.sep
    if not full_real.startswith(prefix) or not os.path.isfile(full_real):
        return None
    return full_real


def normalize_native5_motion_in_memory(doc, filename):
    """Sort Curves (Model -> Parameter -> PartOpacity) and lift 5 resting-arm orders to >=0.5 in memory."""
    curves = list(doc.get("Curves") or [])
    curves.sort(key=lambda c: TARGET_RANK.get(c.get("Target", ""), 99))
    req_arms = ARM_ORDER_05_FIXES.get(filename, ())
    for c in curves:
        if c.get("Target") == "Parameter" and c.get("Id") in req_arms:
            segs = list(c.get("Segments") or [])
            if len(segs) >= 2:
                segs[1] = max(0.5, float(segs[1]))
                i = 2
                while i < len(segs):
                    st = segs[i]
                    if st in (0, 2, 3) and i + 2 < len(segs):
                        segs[i + 2] = max(0.5, float(segs[i + 2]))
                        i += 3
                    elif st == 1 and i + 6 < len(segs):
                        for off in (2, 4, 6):
                            segs[i + off] = max(0.5, float(segs[i + off]))
                        i += 7
                    else:
                        break
                c["Segments"] = segs
    doc["Curves"] = curves
    return doc


def patch_maid_moc3_in_memory(raw_bytes):
    """Lift Maid ArtMesh240 kf1 drawOrder 710.0 -> 810.0 in memory without touching classified/ on disk."""
    if len(raw_bytes) >= MAID_ARTMESH240_OFFSET + 4:
        cur = struct.unpack_from("<f", raw_bytes, MAID_ARTMESH240_OFFSET)[0]
        if abs(cur - 710.0) < 1e-4:
            buf = bytearray(raw_bytes)
            struct.pack_into("<f", buf, MAID_ARTMESH240_OFFSET, 810.0)
            return bytes(buf)
    return raw_bytes


def build_model_metadata(costume_id=None, carrier_id=None):
    """Read Live2D model3.json & motions.

    When called with no arguments (legacy contract), returns Megumin_School_Outfit with legacy
    `/models/Megumin%20(Explosive%20Devotion).model3.json` modelUrl (19 motions x 9 expressions).
    When costume_id and/or carrier_id are specified, strictly validates whitelist & outfit-carrier
    relationship and returns carrier-scoped `/models/<carrierId>/<encoded_model3>` metadata.
    """
    is_legacy = costume_id is None and carrier_id is None
    if is_legacy:
        resolved_carrier_id = "Megumin_School_Outfit"
        resolved_outfit_id = "school_outfit"
        carrier_meta = COSTUME_CARRIERS_BY_ID[resolved_carrier_id]
        model_dir = MODEL_DIR
        model3_filename = MODEL3_FILENAME
        model_url = "/models/" + urllib.parse.quote(MODEL3_FILENAME, safe="()_-.")
    else:
        norm_costume = costume_id.strip() if isinstance(costume_id, str) else None
        norm_carrier = carrier_id.strip() if isinstance(carrier_id, str) else None
        if norm_costume is not None and norm_costume not in COSTUME_OUTFITS_BY_ID:
            raise KeyError(f"unknown costume: {norm_costume!r}")
        if norm_carrier is not None and norm_carrier not in COSTUME_CARRIERS_BY_ID:
            raise KeyError(f"unknown carrier: {norm_carrier!r}")
        if norm_costume is not None and norm_carrier is not None:
            if COSTUME_CARRIERS_BY_ID[norm_carrier]["outfit_id"] != norm_costume:
                raise ValueError(
                    f"carrier {norm_carrier!r} does not belong to costume {norm_costume!r}"
                )
            resolved_outfit_id = norm_costume
            resolved_carrier_id = norm_carrier
        elif norm_carrier is not None:
            resolved_carrier_id = norm_carrier
            resolved_outfit_id = COSTUME_CARRIERS_BY_ID[norm_carrier]["outfit_id"]
        else:
            assert norm_costume is not None
            resolved_outfit_id = norm_costume
            resolved_carrier_id = COSTUME_OUTFITS_BY_ID[norm_costume]["default_carrier"]

        carrier_meta = COSTUME_CARRIERS_BY_ID[resolved_carrier_id]
        model_dir = CARRIER_DIRS_REAL[resolved_carrier_id]
        model3_filename = carrier_meta["model3_filename"]
        model_url = carrier_meta["model_url"]

    m3_path = os.path.join(model_dir, model3_filename)
    with open(m3_path, "r", encoding="utf-8") as f:
        m3 = json.load(f)

    fr = m3.get("FileReferences", {})
    raw_motions = (fr.get("Motions", {}) or {}).get("", []) or []

    motions = []
    expressions = []

    for idx, entry in enumerate(raw_motions):
        mf = entry.get("File", "")
        if not mf:
            continue
        stem = os.path.basename(mf).replace(".motion3.json", "")
        if stem.startswith("bound"):
            continue
        full_mf = os.path.join(model_dir, mf)
        if not os.path.isfile(full_mf):
            continue

        try:
            with open(full_mf, "r", encoding="utf-8") as f:
                md = json.load(f)
        except Exception:
            continue

        meta = md.get("Meta", {})
        curve_count = int(meta.get("CurveCount", len(md.get("Curves", []))))
        if curve_count == 0:
            continue

        duration = round(float(meta.get("Duration", 0.0)), 2)
        label = MOTION_LABELS.get(stem, stem)

        if stem.startswith("20_Expression_"):
            expressions.append(
                {
                    "name": stem,
                    "label": label,
                    "index": idx,
                    "overlayParams": extract_expression_snapshot(md),
                }
            )
        else:
            category = "idle" if stem == "00_Wait_01" else "action"
            motions.append(
                {
                    "name": stem,
                    "label": label,
                    "index": idx,
                    "category": category,
                    "duration": duration,
                }
            )

    # Put idle motion (00_Wait_01) first while preserving each item's exact model3 index
    motions.sort(key=lambda m: (0 if m["category"] == "idle" else 1, m["index"]))
    exp_rank = {name: i for i, name in enumerate(EXPRESSION_ORDER)}
    expressions.sort(key=lambda e: (exp_rank.get(e["name"], 999), e["index"]))

    return {
        "id": resolved_carrier_id,
        "name": carrier_meta["name"],
        "modelUrl": model_url,
        "idleMotion": "00_Wait_01",
        "motions": motions,
        "expressions": expressions,
        "outfitId": resolved_outfit_id,
        "min_y_default": carrier_meta["min_y_default"],
        "floor_align_dy": carrier_meta["floor_align_dy"],
        "head_center_y": carrier_meta["head_center_y"],
        "waist_y": carrier_meta["waist_y"],
        "debut_motion": carrier_meta["debut_motion"],
        "exclusive_motions": list(carrier_meta["exclusive_motions"]),
    }


def _split_request_target(raw_target):
    """Split HTTP request target into (raw_path, query) without urlparse's //netloc quirk."""
    no_frag = raw_target.split("#", 1)[0]
    if "?" in no_frag:
        return no_frag.split("?", 1)
    return no_frag, ""


def resolve_safe_file(root_dir, rel_path):
    """Resolve rel_path strictly inside root_dir, blocking traversal & outside symlinks."""
    root_real = os.path.realpath(root_dir)
    decoded = urllib.parse.unquote(rel_path)
    if not decoded or "\x00" in decoded or decoded.startswith("/") or "\\" in decoded:
        return None
    candidate = os.path.realpath(os.path.join(root_real, decoded))
    if not candidate.startswith(root_real + os.sep):
        return None
    if not os.path.isfile(candidate):
        return None
    return candidate


def resolve_demo_sample(query_string):
    """Pick a local read-only Qwen3 ep4 Megumin WAV sample from Studio assets."""
    if not os.path.isdir(DEMO_SAMPLES_DIR):
        return None, None
    qs = urllib.parse.parse_qs(query_string)
    req_id = (qs.get("id") or [""])[0].strip()
    if req_id:
        fname = req_id if req_id.endswith(".wav") else f"{req_id}.wav"
        fname = os.path.basename(fname)
        fpath = resolve_safe_file(DEMO_SAMPLES_DIR, fname)
        if fpath:
            return fpath, fname
        return None, None

    default_path = os.path.join(DEMO_SAMPLES_DIR, DEFAULT_DEMO_SAMPLE)
    if os.path.isfile(default_path):
        return default_path, DEFAULT_DEMO_SAMPLE

    for fn in sorted(os.listdir(DEMO_SAMPLES_DIR)):
        if fn.endswith(".wav"):
            fp = os.path.join(DEMO_SAMPLES_DIR, fn)
            if os.path.isfile(fp):
                return fp, fn
    return None, None


MAX_CHAT_BODY_BYTES = 65536
MAX_CHAT_MESSAGE_CHARS = 2000
KNOWN_PROXY_POST_ROUTES = frozenset(
    {
        "/api/qwen/precision",
        "/api/engine/qwen/load",
        "/api/engine/qwen/unload",
        "/api/synth/qwen/stream",
        "/api/synth/qwen",
    }
)

DEFAULT_MEMORY_STORE = MemoryStore(max_turns=25)
DEFAULT_CHAT_LOCK = threading.Lock()
DEFAULT_LLM_CLIENT = StatelessLLMClient()
DEFAULT_CHAT_STATE = {"epoch": 0, "memory_clear_epoch": 0}


def _sync_store_max_turns(store, max_history_turns):
    """Sync MemoryStore._max_turns on hot config changes without touching memory_store.py."""
    try:
        target = int(max_history_turns)
    except (TypeError, ValueError):
        return
    if target <= 0:
        return
    if hasattr(store, "_max_turns") and getattr(store, "_max_turns", None) != target:
        store_lock = getattr(store, "_lock", None)
        if store_lock is not None and type(store_lock).__name__ in ("lock", "RLock"):
            with store_lock:
                store._max_turns = target
        else:
            store._max_turns = target


def _build_disabled_ltm_payload():
    """Return normalized fallback LTM payload when consolidator is unavailable or disabled."""
    return {
        "enabled": False,
        "architecture_mode": "l0_l2",
        "degraded": False,
        "core_profile": [],
        "core_token_estimate": 0,
        "core_token_budget": 450,
        "open_loops_token_budget": 200,
        "episodic_recall_top_k": 5,
        "episodic_token_budget": 550,
        "open_loops": [],
        "episodic_memories": [],
        "status": {
            "state": "disabled",
            "pending_turns": 0,
            "last_consolidated_turn_id": 0,
            "consolidate_every_n_turns": 30,
            "consolidate_idle_seconds": 1800,
            "last_consolidated_at": None,
            "last_run_id": None,
            "last_service_tier": "",
            "tier_fallback_used": False,
            "last_error": "",
            "memory_epoch": 0,
        },
        "can_undo": False,
        "last_snapshot_id": None,
    }


def _new_costume_ledger():
    return {
        "turn_seq": 0,
        "last_change_turn": -1,
        "last_change_outfit": "",
        "last_change_slots": None,
        "last_change_trigger": "",
        "last_change_compliance": "",
        "last_auto_ts": 0.0,
        "last_auto_turn": -999,
        "last_refusal_active": False,
        "last_requested_target": None,
        "last_refusal_turn": -1,
    }


def _reset_costume_ledger(ledger):
    if isinstance(ledger, dict):
        ledger.clear()
        ledger.update(_new_costume_ledger())


DEFAULT_COSTUME_LEDGER = _new_costume_ledger()


def _format_standard_slots_zh(slots):
    s = slots if isinstance(slots, dict) else DEFAULT_STANDARD_SLOTS_PY
    hg_map = {
        "none": "未戴头饰（裸基底头发）",
        "wizard_hat": "戴着标志性红魔导帽",
        "beast_ears": "戴着灵动兽耳",
    }
    hg = hg_map.get(str(s.get("headgear", "none")), "未戴头饰")
    cp = "披着红魔冒险者披风" if s.get("cape") == "on" else "未穿披风"
    ep = "戴着左眼封印眼罩" if s.get("eyepatch") == "on" else "未戴眼罩"
    return f"头饰={hg}；披风={cp}；眼罩={ep}"


def _build_costume_dynamic_context(
    costume_state,
    ledger_snap,
    explicit_req,
    must_comply_now,
    effective_target,
    auto_ctx,
    auto_ready,
):
    """Build [当前装扮状态与换装协议] block for dynamic_context (keeps messages[0] prefix cache intact)."""
    outfit_id = costume_state["outfit"]
    outfit_meta = COSTUME_OUTFITS_BY_ID.get(outfit_id, COSTUME_OUTFITS_BY_ID["school_outfit"])
    lines = [
        "[当前装扮状态与换装协议]",
        f"当前穿着：{outfit_meta['name']}（outfit={outfit_id}）。外观细节：{outfit_meta['summary']}",
    ]
    if outfit_id == "standard":
        lines.append(
            f"常服三槽当前穿戴：{_format_standard_slots_zh(costume_state.get('slots'))}。"
            "（注意：wizard_hat 与 beast_ears 互斥，不可直接单步跳变，须先经 none 过渡。）"
        )

    catalog_brief = "、".join(f"{o['id']}={o['name']}" for o in COSTUME_OUTFITS)
    lines.append(f"合法11套主服装目录：{catalog_brief}。")
    lines.append(
        "常服3槽合法枚举：headgear(none|wizard_hat|beast_ears)、cape(off|on)、eyepatch(off|on)。"
    )

    last_chg_turn = int(ledger_snap.get("last_change_turn", -1))
    cur_turn_seq = int(ledger_snap.get("turn_seq", 0)) + 1
    if last_chg_turn >= 0 and ledger_snap.get("last_change_outfit"):
        chg_id = str(ledger_snap["last_change_outfit"])
        chg_name = COSTUME_OUTFITS_BY_ID.get(chg_id, {}).get("name", chg_id)
        turns_ago = max(1, cur_turn_seq - last_chg_turn)
        trig_zh = "自主换装" if ledger_snap.get("last_change_trigger") == "autonomous" else "应用户要求"
        comp = ledger_snap.get("last_change_compliance") or "comply_shy"
        lines.append(f"最近换装记录：{turns_ago}轮前{trig_zh}换为「{chg_name}」({comp})。")

    if must_comply_now and effective_target is not None:
        tgt_summary = effective_target.get("summary") or effective_target.get("outfit")
        lines.append(
            f"【连续换装请求强制妥协】上一轮你已嘴硬推脱过一次，本轮用户再次坚持要求换装（目标：{tgt_summary}，outfit=\"{effective_target.get('outfit')}\"），"
            "必须 100% 害羞/嘴硬妥协照换，在顶层输出匹配的 costume_action（trigger=\"user_request\"，compliance=\"comply_tsundere\"），严禁连续拒绝！"
        )
    elif explicit_req is not None:
        tgt_summary = explicit_req.get("summary") or explicit_req.get("outfit")
        lines.append(
            f"【明确换装请求】用户明确请求换装/调整配饰（目标：{tgt_summary}，outfit=\"{explicit_req.get('outfit')}\"）。"
            "请以 90%–100% 概率害羞慌张（shy+flustered）或嘴硬死撑（shy/proud+bluff）照换，并在顶层输出对应 costume_action（trigger=\"user_request\"）。"
        )
    elif auto_ready:
        if auto_ctx is not None:
            lines.append(
                f"【情境自主换装许可】当前话题契合「{auto_ctx['scene']}」，且冷却已就绪；"
                f"你可顺势主动换上「{auto_ctx['summary']}」（outfit=\"{auto_ctx['outfit']}\"，trigger=\"autonomous\"，compliance=\"autonomous_context\"）。"
            )
        else:
            lines.append(
                "【情境自主换装状态】自主换装冷却已就绪；仅当话题强烈契合某套特定服装（海边/温泉/新年参拜/深夜入睡/雪天/晚宴）时才可自主输出 trigger=\"autonomous\" 的 costume_action，普通闲聊切勿随意换装。"
            )
    else:
        lines.append(
            "【自主换装冷却中】距上次自主换装未满 10 分钟或不足 3 轮，非用户明确要求不得输出 trigger=\"autonomous\" 的 costume_action。"
        )
    return "\n".join(lines)


def _is_legacy_model_profile_type_error(exc: TypeError) -> bool:
    """Return True only when TypeError indicates a legacy stub lacking model_profile arg."""
    msg = str(exc)
    return "model_profile" in msg or "positional argument" in msg


class StudioHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.llm_client = StatelessLLMClient()
        cfg = self.llm_client.get_runtime_config()
        if cfg.memory_backend == "memory":
            self.memory_store = MemoryStore(max_turns=cfg.max_history_turns)
        else:
            self.memory_store = SQLiteMemoryStore(
                db_path=cfg.memory_db_path,
                max_turns=cfg.max_history_turns,
            )
        self.memory_consolidator = None
        if LongTermMemoryConsolidator is not None:
            try:
                self.memory_consolidator = LongTermMemoryConsolidator(
                    cfg.memory_db_path,
                    memory_backend=cfg.memory_backend,
                    config_path=self.llm_client.config_path,
                    store=self.memory_store,
                )
            except Exception as exc:
                print(
                    f"[Studio] Warning: LongTermMemoryConsolidator init failed "
                    f"({redact_secrets(str(exc), extra_secret=cfg.api_key)}).",
                    flush=True,
                )
                self.memory_consolidator = None
        self.rag_retriever = None
        if MeguminRagRetriever is not None:
            try:
                self.rag_retriever = MeguminRagRetriever()
            except Exception as exc:
                print(
                    f"[Studio] Warning: MeguminRagRetriever init failed "
                    f"({redact_secrets(str(exc), extra_secret=cfg.api_key)}).",
                    flush=True,
                )
                self.rag_retriever = None
        self.chat_lock = threading.Lock()
        self.chat_epoch = 0
        self.memory_clear_epoch = 0
        self._costume_ledger = _new_costume_ledger()
        self._extraction_cond = threading.Condition()
        self._pending_extractions = 0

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
        cond = getattr(self, "_extraction_cond", None)
        if cond is None:
            return True
        deadline = time.monotonic() + max(0.0, float(timeout))
        with cond:
            while self._pending_extractions > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                cond.wait(timeout=remaining)
            return True

    def server_close(self) -> None:
        try:
            self.wait_for_extractions(timeout=2.0)
        except Exception:
            pass
        try:
            consolidator = getattr(self, "memory_consolidator", None)
            if consolidator is not None and hasattr(consolidator, "close"):
                consolidator.close()
        except Exception:
            pass
        try:
            client = getattr(self, "llm_client", None)
            if client is not None and hasattr(client, "close"):
                client.close()
        except Exception:
            pass
        try:
            store = getattr(self, "memory_store", None)
            if store is not None and hasattr(store, "close"):
                store.close()
        except Exception:
            pass
        super().server_close()


class StudioHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 15.0
    keep_alive_max = 100

    def setup(self):
        if self.timeout is not None and not hasattr(self.request, "settimeout"):
            self.timeout = None
        super().setup()
        self._requests_handled = 0
        _try_set_tcp_nodelay(getattr(self, "connection", None))

    def handle_one_request(self):
        try:
            self.raw_requestline = self.rfile.readline(65537)
            if len(self.raw_requestline) > 65536:
                self.requestline = ""
                self.request_version = ""
                self.command = ""
                self.send_error(414)
                self.close_connection = True
                return
            if not self.raw_requestline:
                self.close_connection = True
                return
            if not self.parse_request():
                self.close_connection = True
                return
            self._requests_handled = getattr(self, "_requests_handled", 0) + 1
            if self._requests_handled >= getattr(self, "keep_alive_max", 100):
                self.close_connection = True
            mname = "do_" + self.command
            if not hasattr(self, mname):
                self.send_error(501, "Unsupported method (%r)" % self.command)
                self.close_connection = True
                return
            method = getattr(self, mname)
            method()
            self.wfile.flush()
        except (TimeoutError, socket.timeout) as e:
            if getattr(self, "_requests_handled", 0) == 0:
                self.log_error("Request timed out: %r", e)
            self.close_connection = True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def log_message(self, fmt, *args):
        msg = fmt % args if args else fmt
        try:
            decoded = urllib.parse.unquote_plus(msg)
        except Exception:
            decoded = msg
        print(f"[Studio] {self._redact_error(decoded)}", flush=True)

    def _get_memory_store(self):
        srv = getattr(self, "server", None)
        store = getattr(srv, "memory_store", None) if srv is not None else None
        return store if isinstance(store, MemoryStore) else DEFAULT_MEMORY_STORE

    def _get_costume_ledger(self):
        srv = getattr(self, "server", None)
        ledger = getattr(srv, "_costume_ledger", None) if srv is not None else None
        return ledger if isinstance(ledger, dict) else DEFAULT_COSTUME_LEDGER

    def _get_chat_lock(self):
        srv = getattr(self, "server", None)
        lock = getattr(srv, "chat_lock", None) if srv is not None else None
        if lock is not None and type(lock).__name__ in ("lock", "RLock"):
            return lock
        return DEFAULT_CHAT_LOCK

    def _get_llm_client(self):
        srv = getattr(self, "server", None)
        client = getattr(srv, "llm_client", None) if srv is not None else None
        return client if isinstance(client, StatelessLLMClient) else DEFAULT_LLM_CLIENT

    def _get_rag_retriever(self):
        srv = getattr(self, "server", None)
        ret = getattr(srv, "rag_retriever", None) if srv is not None else None
        if ret is None:
            return None
        if type(ret).__module__.startswith("unittest.mock"):
            return None
        return ret if callable(getattr(ret, "retrieve", None)) else None

    def _get_memory_consolidator(self):
        srv = getattr(self, "server", None)
        if srv is None or type(srv).__module__.startswith("unittest.mock"):
            return None
        cons = getattr(srv, "memory_consolidator", None)
        if cons is None or type(cons).__module__.startswith("unittest.mock"):
            return None
        return cons if callable(getattr(cons, "build_turn_memory_context", None)) else None

    def _wait_for_extractions(self, timeout=1.0):
        srv = getattr(self, "server", None)
        if srv is None or type(srv).__module__.startswith("unittest.mock"):
            return True
        if isinstance(srv, StudioHTTPServer):
            return srv.wait_for_extractions(timeout=timeout)
        wait_fn = getattr(srv, "wait_for_extractions", None)
        if callable(wait_fn):
            return wait_fn(timeout=timeout)
        return True

    def _has_instance_chat_epoch(self):
        srv = getattr(self, "server", None)
        return srv is not None and isinstance(getattr(srv, "chat_epoch", None), int)

    def _get_chat_epoch(self):
        if self._has_instance_chat_epoch():
            return self.server.chat_epoch
        return DEFAULT_CHAT_STATE["epoch"]

    def _bump_chat_epoch(self):
        if self._has_instance_chat_epoch():
            self.server.chat_epoch += 1
            return self.server.chat_epoch
        DEFAULT_CHAT_STATE["epoch"] += 1
        return DEFAULT_CHAT_STATE["epoch"]

    def _has_instance_memory_clear_epoch(self):
        srv = getattr(self, "server", None)
        return srv is not None and isinstance(
            getattr(srv, "memory_clear_epoch", None), int
        )

    def _get_memory_clear_epoch(self):
        if self._has_instance_memory_clear_epoch():
            return self.server.memory_clear_epoch
        return DEFAULT_CHAT_STATE["memory_clear_epoch"]

    def _bump_memory_clear_epoch(self):
        if self._has_instance_memory_clear_epoch():
            self.server.memory_clear_epoch += 1
            return self.server.memory_clear_epoch
        DEFAULT_CHAT_STATE["memory_clear_epoch"] += 1
        return DEFAULT_CHAT_STATE["memory_clear_epoch"]

    def _reserve_extraction_slot(self):
        srv = getattr(self, "server", None)
        if isinstance(srv, StudioHTTPServer):
            srv.reserve_extraction_slot()

    def _release_extraction_slot(self):
        srv = getattr(self, "server", None)
        if isinstance(srv, StudioHTTPServer):
            srv.release_extraction_slot()

    def _redact_error(self, err):
        extra = ""
        try:
            extra = self._get_llm_client().get_runtime_config().api_key
        except Exception:
            extra = ""
        return redact_secrets(str(err), extra_secret=extra)

    def _is_client_disconnected(self):
        conn = getattr(self, "connection", None)
        if conn is None or not (hasattr(conn, "fileno") and hasattr(conn, "recv")):
            return False
        try:
            r, _, _ = select.select([conn], [], [], 0)
        except (OSError, TypeError, ValueError, AttributeError):
            return False
        if conn not in r:
            return False
        try:
            peeked = conn.recv(1, socket.MSG_PEEK)
            return peeked == b""
        except BlockingIOError:
            return False
        except (ConnectionResetError, BrokenPipeError):
            return True
        except (OSError, TypeError, ValueError, AttributeError):
            return False

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")
        self.send_header(
            "Access-Control-Expose-Headers",
            ", ".join(PROXY_WAV_HEADERS + ("X-Sample-Name",)),
        )

    def _should_keep_alive(self, force_close=False):
        if force_close:
            return False
        if getattr(self, "close_connection", True):
            return False
        req_ver = str(getattr(self, "request_version", "HTTP/1.0") or "HTTP/1.0")
        hdrs = getattr(self, "headers", None)
        conn_hdr = ""
        if hdrs is not None and hasattr(hdrs, "get"):
            conn_hdr = str(hdrs.get("Connection", "") or "").lower()
        if req_ver < "HTTP/1.1":
            return "keep-alive" in conn_hdr and "close" not in conn_hdr
        return "close" not in conn_hdr

    def _send_connection_header(self, force_close=False):
        if self._should_keep_alive(force_close=force_close):
            self.send_header("Connection", "keep-alive")
            self.send_header("Keep-Alive", "timeout=15, max=100")
        else:
            self.send_header("Connection", "close")
            self.close_connection = True

    def _send_json(self, code, obj, head_only=False, force_close=False):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self._send_cors_headers()
            self.send_header("Content-Length", str(len(body)))
            self._send_connection_header(force_close=(force_close or code >= 400))
            self.end_headers()
            if not head_only:
                self.wfile.write(body)
                self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout, OSError):
            return False

    def _send_file(self, fpath, extra_headers=None, head_only=False):
        ext = os.path.splitext(fpath)[1].lower()
        ctype = MIME_TYPES.get(ext, "application/octet-stream")
        file_size = os.path.getsize(fpath)

        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes=") and file_size > 0:
            try:
                spec = range_hdr[len("bytes=") :].split(",")[0].strip()
                start_s, end_s = spec.split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else file_size - 1
                start = max(0, min(start, file_size - 1))
                end = max(start, min(end, file_size - 1))
                length = end - start + 1
                with open(fpath, "rb") as f:
                    f.seek(start)
                    data = f.read(length) if not head_only else b""
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Cache-Control", "no-store")
                self._send_cors_headers()
                if extra_headers:
                    for hk, hv in extra_headers.items():
                        self.send_header(hk, hv)
                self.send_header("Content-Length", str(length))
                self._send_connection_header(force_close=False)
                self.end_headers()
                if not head_only:
                    self.wfile.write(data)
                    self.wfile.flush()
                return
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:
                pass

        with open(fpath, "rb") as f:
            data = f.read() if not head_only else b""
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self._send_cors_headers()
            if extra_headers:
                for hk, hv in extra_headers.items():
                    self.send_header(hk, hv)
            self.send_header("Content-Length", str(file_size))
            self._send_connection_header(force_close=False)
            self.end_headers()
            if not head_only:
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_bytes(self, data, ctype, extra_headers=None, head_only=False):
        total = len(data)
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes=") and total > 0:
            try:
                spec = range_hdr[len("bytes=") :].split(",")[0].strip()
                start_s, end_s = spec.split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else total - 1
                start = max(0, min(start, total - 1))
                end = max(start, min(end, total - 1))
                chunk = data[start : end + 1] if not head_only else b""
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.send_header("Cache-Control", "no-store")
                self._send_cors_headers()
                if extra_headers:
                    for hk, hv in extra_headers.items():
                        self.send_header(hk, hv)
                self.send_header("Content-Length", str(length))
                self._send_connection_header(force_close=False)
                self.end_headers()
                if not head_only:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                return
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:
                pass
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self._send_cors_headers()
            if extra_headers:
                for hk, hv in extra_headers.items():
                    self.send_header(hk, hv)
            self.send_header("Content-Length", str(total))
            self._send_connection_header(force_close=False)
            self.end_headers()
            if not head_only:
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_model_asset(self, path, head_only=False):
        """Serve /models/<carrierId>/<rel>, alias /model/<carrierId>/<rel>, or legacy /models/<rel>."""
        carrier_id = None
        if path.startswith("/model/"):
            rest = path[len("/model/") :]
            if "/" not in rest:
                self._send_json(404, {"error": "model asset not found"}, head_only=head_only)
                return
            first_seg, rel_path = rest.split("/", 1)
            if first_seg not in COSTUME_CARRIERS_BY_ID:
                self._send_json(404, {"error": "model asset not found"}, head_only=head_only)
                return
            carrier_id = first_seg
        else:
            rest = path[len("/models/") :]
            if "/" in rest:
                first_seg, tail = rest.split("/", 1)
                if first_seg in COSTUME_CARRIERS_BY_ID:
                    carrier_id = first_seg
                    rel_path = tail
                else:
                    rel_path = rest
            else:
                rel_path = rest

        base_dir_real = CARRIER_DIRS_REAL[carrier_id] if carrier_id is not None else MODEL_DIR_REAL
        fpath = resolve_carrier_asset_safe(base_dir_real, rel_path)
        if not fpath:
            self._send_json(404, {"error": "model asset not found"}, head_only=head_only)
            return

        # In-memory only normalization for disk-readonly Native-5 carriers (zero disk writes to classified/)
        if carrier_id in NATIVE5_CARRIER_IDS:
            lower_fp = fpath.lower()
            if lower_fp.endswith(".motion3.json"):
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        doc = json.load(f)
                    norm_doc = normalize_native5_motion_in_memory(doc, os.path.basename(fpath))
                    data = json.dumps(norm_doc, ensure_ascii=False).encode("utf-8")
                    self._send_bytes(data, "application/json; charset=utf-8", head_only=head_only)
                    return
                except Exception:
                    self._send_file(fpath, head_only=head_only)
                    return
            if carrier_id == "Megumin_Maid_Matching_Pose" and lower_fp.endswith(".moc3"):
                try:
                    with open(fpath, "rb") as f:
                        raw_bytes = f.read()
                    patched = patch_maid_moc3_in_memory(raw_bytes)
                    self._send_bytes(patched, "application/octet-stream", head_only=head_only)
                    return
                except Exception:
                    self._send_file(fpath, head_only=head_only)
                    return

        self._send_file(fpath, head_only=head_only)

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self._send_connection_header(force_close=False)
        self.end_headers()

    def do_HEAD(self):
        self._handle_get(head_only=True)

    def do_GET(self):
        self._handle_get(head_only=False)

    def do_DELETE(self):
        path, query = _split_request_target(self.path)
        if not path.startswith("/") or path.startswith("//"):
            self._send_json(404, {"error": "not found"})
            return

        if path == "/api/memory/item":
            qs = urllib.parse.parse_qs(query, keep_blank_values=True)
            tier_vals = qs.get("tier") or []
            id_vals = qs.get("id")
            item_id_vals = qs.get("item_id")
            raw_id_vals = id_vals if id_vals is not None else (item_id_vals or [])

            if len(tier_vals) != 1 or len(raw_id_vals) != 1:
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_REQUEST",
                        "error": "必须提供唯一的 tier 与 id 查询参数。",
                        "detail": "Query params tier and id (or item_id) are required",
                    },
                )
                return

            tier = tier_vals[0].strip().lower()
            item_id = raw_id_vals[0].strip()
            if tier not in ("core", "loop", "episodic") or not item_id:
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_REQUEST",
                        "error": "无效的 tier 或 id 参数。",
                        "detail": "Valid tier (core|loop|episodic) and non-empty id required",
                    },
                )
                return

            consolidator = self._get_memory_consolidator()
            if consolidator is None:
                self._send_json(
                    404,
                    {
                        "ok": False,
                        "error_code": "NOT_FOUND",
                        "error": "未找到对应的长期记忆条目。",
                        "detail": "Long-term memory consolidator unavailable",
                    },
                )
                return

            try:
                status_code, body = consolidator.delete_item(
                    tier,
                    item_id,
                    store=self._get_memory_store(),
                )
                if status_code >= 400 and isinstance(body, dict) and "error" not in body:
                    body = dict(body)
                    body["error"] = body.get("detail") or body.get("error_code") or "request failed"
                self._send_json(status_code, body)
            except Exception as e:
                self._send_json(
                    500,
                    {
                        "ok": False,
                        "error": f"failed to delete memory item: {self._redact_error(e)}",
                    },
                )
            return

        if path == "/api/chat/history":
            qs = urllib.parse.parse_qs(query, keep_blank_values=True)
            scope_vals = qs.get("scope")
            if scope_vals is None:
                raw_scope = ""
            elif len(scope_vals) == 1:
                raw_scope = scope_vals[0].strip()
            else:
                raw_scope = "__invalid__"

            if raw_scope not in ("", "session", "all"):
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_SCOPE",
                        "error": "无效的清理范围 scope，仅支持 session 或 all。",
                        "emotion": "neutral",
                    },
                )
                return

            effective_scope = "all" if raw_scope == "all" else "session"
            store = self._get_memory_store()
            consolidator = self._get_memory_consolidator()
            lock = self._get_chat_lock()
            with lock:
                self._bump_chat_epoch()
                if effective_scope == "all":
                    self._bump_memory_clear_epoch()
                _reset_costume_ledger(self._get_costume_ledger())
                clear_res = dict(store.clear_by_scope(effective_scope))
                cleared_ltm = False
                if consolidator is not None and callable(
                    getattr(consolidator, "clear_by_scope", None)
                ):
                    ltm_res = consolidator.clear_by_scope(effective_scope)
                    cleared_ltm = bool(
                        isinstance(ltm_res, dict) and ltm_res.get("cleared_ltm")
                    )
                clear_res["cleared_ltm"] = cleared_ltm
            self._send_json(200, clear_res)
            return

        self._send_json(404, {"error": "not found"})

    def _handle_get(self, head_only=False):
        path, query = _split_request_target(self.path)
        if not path.startswith("/") or path.startswith("//"):
            self._send_json(404, {"error": "not found"}, head_only=head_only)
            return

        if path in ("/", "/index.html"):
            fpath = os.path.join(STUDIO_DIR, "index.html")
            if os.path.isfile(fpath):
                self._send_file(fpath, head_only=head_only)
            else:
                self._send_json(404, {"error": "index.html not found"}, head_only=head_only)
            return

        if path == "/style.css":
            fpath = os.path.join(STUDIO_DIR, "style.css")
            if os.path.isfile(fpath):
                self._send_file(fpath, head_only=head_only)
            else:
                self._send_json(404, {"error": "style.css not found"}, head_only=head_only)
            return

        if path.startswith("/js/"):
            fpath = resolve_safe_file(os.path.join(STUDIO_DIR, "js"), path[len("/js/") :])
            if fpath:
                self._send_file(fpath, head_only=head_only)
            else:
                self._send_json(404, {"error": "js asset not found"}, head_only=head_only)
            return

        if path.startswith("/vendor/"):
            fpath = resolve_safe_file(
                os.path.join(STUDIO_DIR, "vendor"), path[len("/vendor/") :]
            )
            if fpath:
                self._send_file(fpath, head_only=head_only)
            else:
                self._send_json(404, {"error": "vendor asset not found"}, head_only=head_only)
            return

        if path == "/api/status":
            self._send_json(
                200,
                {
                    "hardware": HW_INFO,
                    "qwen": fetch_health(WORKER_STATE["port"]),
                },
                head_only=head_only,
            )
            return

        if path == "/api/costumes":
            self._send_json(200, build_costumes_catalog_payload(), head_only=head_only)
            return

        if path == "/api/model":
            qs = urllib.parse.parse_qs(query, keep_blank_values=True)
            has_costume = "costume" in qs
            has_carrier = "carrier" in qs
            if not has_costume and not has_carrier:
                try:
                    meta = build_model_metadata()
                    self._send_json(200, meta, head_only=head_only)
                except Exception as e:
                    self._send_json(
                        500,
                        {"error": f"failed to load model metadata: {redact_secrets(str(e))}"},
                        head_only=head_only,
                    )
                return

            req_costume = None
            req_carrier = None
            if has_costume:
                vals = qs.get("costume") or []
                if len(vals) != 1 or not vals[0].strip():
                    self._send_json(
                        404,
                        {"ok": False, "error": "invalid or unknown costume"},
                        head_only=head_only,
                    )
                    return
                req_costume = vals[0].strip()
            if has_carrier:
                vals = qs.get("carrier") or []
                if len(vals) != 1 or not vals[0].strip():
                    self._send_json(
                        404,
                        {"ok": False, "error": "invalid or unknown carrier"},
                        head_only=head_only,
                    )
                    return
                req_carrier = vals[0].strip()
            try:
                meta = build_model_metadata(costume_id=req_costume, carrier_id=req_carrier)
                self._send_json(200, meta, head_only=head_only)
            except (KeyError, ValueError) as e:
                self._send_json(
                    404,
                    {"ok": False, "error": str(e)},
                    head_only=head_only,
                )
            except Exception as e:
                self._send_json(
                    500,
                    {"error": f"failed to load model metadata: {redact_secrets(str(e))}"},
                    head_only=head_only,
                )
            return

        if path.startswith("/models/") or path.startswith("/model/"):
            self._serve_model_asset(path, head_only=head_only)
            return

        if path == "/api/demo_sample":
            fpath, fname = resolve_demo_sample(query)
            if fpath and fname:
                self._send_file(
                    fpath,
                    extra_headers={"X-Sample-Name": fname},
                    head_only=head_only,
                )
            else:
                self._send_json(404, {"error": "demo sample not found"}, head_only=head_only)
            return

        if path == "/api/llm/config":
            qs = urllib.parse.parse_qs(query, keep_blank_values=True)
            profile_vals = qs.get("model_profile")
            req_model_profile = None
            if profile_vals is not None:
                if len(profile_vals) != 1:
                    self._send_json(
                        400,
                        {
                            "ok": False,
                            "error_code": "INVALID_REQUEST",
                            "error": "无效的 model_profile 参数。",
                            "emotion": "neutral",
                        },
                        head_only=head_only,
                    )
                    return
                cleaned_profile = profile_vals[0].strip()
                if cleaned_profile:
                    req_model_profile = cleaned_profile
            try:
                client = self._get_llm_client()
                if req_model_profile is None:
                    cfg_public = client.get_public_config()
                else:
                    try:
                        cfg_public = client.get_public_config(
                            model_profile=req_model_profile
                        )
                    except TypeError as exc:
                        if not _is_legacy_model_profile_type_error(exc):
                            raise
                        cfg_public = client.get_public_config()
                self._send_json(200, cfg_public, head_only=head_only)
            except ValueError as e:
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_REQUEST",
                        "error": f"无效的 model_profile：{redact_secrets(str(e))}",
                        "emotion": "neutral",
                    },
                    head_only=head_only,
                )
            except Exception as e:
                self._send_json(
                    500,
                    {"ok": False, "error": f"failed to load llm config: {redact_secrets(str(e))}"},
                    head_only=head_only,
                )
            return

        if path == "/api/memory/profile":
            try:
                self._wait_for_extractions(timeout=0.2)
                store = self._get_memory_store()
                try:
                    cfg = self._get_llm_client().get_runtime_config()
                    if getattr(cfg, "max_history_turns", 0) > 0:
                        _sync_store_max_turns(store, cfg.max_history_turns)
                except Exception:
                    pass
                snapshot = store.get_profile_snapshot()
                payload = snapshot.to_dict()
                consolidator = self._get_memory_consolidator()
                if consolidator is not None and callable(
                    getattr(consolidator, "get_public_ltm_payload", None)
                ):
                    try:
                        payload["ltm"] = consolidator.get_public_ltm_payload(store=store)
                    except Exception as ltm_exc:
                        print(
                            f"[Studio] Warning: get_public_ltm_payload failed: "
                            f"{self._redact_error(ltm_exc)}",
                            flush=True,
                        )
                        payload["ltm"] = _build_disabled_ltm_payload()
                else:
                    payload["ltm"] = _build_disabled_ltm_payload()
                self._send_json(200, payload, head_only=head_only)
            except Exception as e:
                self._send_json(
                    500,
                    {
                        "ok": False,
                        "error": f"failed to load memory profile: {self._redact_error(e)}",
                    },
                    head_only=head_only,
                )
            return

        if path == "/api/rag/preview":
            self._handle_rag_preview(query, head_only=head_only)
            return

        if path == "/api/chat/history":
            store = self._get_memory_store()
            lock = self._get_chat_lock()
            cfg = self._get_llm_client().get_runtime_config()
            with lock:
                if getattr(cfg, "max_history_turns", 0) > 0:
                    _sync_store_max_turns(store, cfg.max_history_turns)
                all_turns = store.get_history()
                turns = (
                    all_turns[-cfg.max_history_turns :]
                    if getattr(cfg, "max_history_turns", 0) > 0
                    else all_turns
                )
            self._send_json(
                200,
                {
                    "ok": True,
                    "max_turns": store.max_turns,
                    "max_history_turns": cfg.max_history_turns,
                    "turn_count": len(turns),
                    "messages_count": 2 * len(turns),
                    "turns": turns,
                },
                head_only=head_only,
            )
            return

        self._send_json(404, {"error": "not found"}, head_only=head_only)

    def _handle_rag_preview(self, query, head_only=False):
        """Strictly read-only RAG white-box preview endpoint (zero LLM calls, zero DB writes)."""
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        q_text = (qs.get("q") or [""])[0].strip()
        if not q_text:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "EMPTY_QUERY",
                    "error": "缺少查询参数 q。",
                },
                head_only=head_only,
            )
            return
        if len(q_text) > MAX_CHAT_MESSAGE_CHARS:
            q_text = q_text[:MAX_CHAT_MESSAGE_CHARS]

        raw_use_sess = (qs.get("use_session") or [""])[0].strip().lower()
        if not raw_use_sess:
            use_session = True
        elif raw_use_sess in ("1", "true", "yes", "on"):
            use_session = True
        elif raw_use_sess in ("0", "false", "no", "off"):
            use_session = False
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_USE_SESSION",
                    "error": "无效的 use_session 参数，仅支持 0/1/true/false/yes/no/on/off。",
                },
                head_only=head_only,
            )
            return

        raw_lang = (qs.get("lang") or [""])[0].strip().lower()
        if raw_lang and raw_lang not in ("ja", "zh"):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_LANG",
                    "error": "无效的 lang 参数，仅支持 ja 或 zh。",
                },
                head_only=head_only,
            )
            return

        raw_budget = (qs.get("budget") or [""])[0].strip()

        cfg = self._get_llm_client().get_runtime_config()
        token_budget = cfg.rag_token_budget
        if raw_budget:
            try:
                parsed_budget = int(raw_budget)
                if parsed_budget <= 0:
                    raise ValueError("budget must be positive")
                token_budget = min(parsed_budget, 4000)
            except (TypeError, ValueError):
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_BUDGET",
                        "error": "无效的 budget 参数，必须为正整数。",
                    },
                    head_only=head_only,
                )
                return

        if use_session:
            store = self._get_memory_store()
            lock = self._get_chat_lock()
            with lock:
                recent_turns = store.get_history()
                if hasattr(store, "get_default_voice_lang"):
                    session_lang = store.get_default_voice_lang()
                else:
                    session_lang = store.get_profile_snapshot().default_voice_lang
        else:
            recent_turns = []
            session_lang = "ja"

        effective_lang = raw_lang if raw_lang in ("ja", "zh") else session_lang
        retriever = self._get_rag_retriever()

        try:
            exp_data = {}
            if retriever is not None:
                if callable(getattr(retriever, "explain", None)):
                    exp_data = retriever.explain(
                        q_text,
                        recent_turns=recent_turns,
                        token_budget=token_budget,
                        default_voice_lang=effective_lang,
                    )
                else:
                    try:
                        rag_res = retriever.retrieve(
                            q_text,
                            recent_turns=recent_turns,
                            token_budget=token_budget,
                            default_voice_lang=effective_lang,
                        )
                    except TypeError:
                        rag_res = retriever.retrieve(
                            q_text,
                            recent_turns=recent_turns,
                            token_budget=token_budget,
                        )
                    exp_data = {
                        "lore_chunks": list(getattr(rag_res, "lore_chunks", []) or []),
                        "fewshot_samples": list(
                            getattr(rag_res, "fewshot_samples", []) or []
                        ),
                        "guards": list(getattr(rag_res, "guards", []) or []),
                        "cooldown_active": bool(
                            getattr(rag_res, "cooldown_active", False)
                        ),
                        "estimated_tokens": int(
                            getattr(rag_res, "estimated_tokens", 0) or 0
                        ),
                        "context_block": rag_res.format_context_block()
                        if rag_res is not None
                        else "",
                        "trace": dict(getattr(rag_res, "trace", None) or {}),
                    }

            payload = dict(exp_data) if isinstance(exp_data, dict) else {}
            payload.setdefault("lore_chunks", [])
            payload.setdefault("fewshot_samples", [])
            payload.setdefault("guards", [])
            payload.setdefault("cooldown_active", False)
            payload.setdefault("estimated_tokens", 0)
            payload.setdefault("context_block", "")
            payload.setdefault("trace", {})
            payload["ok"] = True
            payload["query"] = self._redact_error(q_text)
            payload["use_session"] = use_session
            payload["default_voice_lang"] = effective_lang
            payload["token_budget"] = token_budget
            payload["rag_enabled"] = cfg.rag_enabled
            self._send_json(200, payload, head_only=head_only)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to preview rag: {self._redact_error(e)}",
                },
                head_only=head_only,
            )

    def _proxy_json_post(self, worker_path, body, timeout=180):
        wport = WORKER_STATE["port"]
        req = urllib.request.Request(
            f"http://127.0.0.1:{wport}{worker_path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        headers_sent = False
        try:
            with LOCAL_OPENER.open(req, timeout=timeout) as r:
                raw = r.read()
                self.send_response(r.status)
                self.send_header(
                    "Content-Type",
                    r.headers.get("Content-Type", "application/json; charset=utf-8"),
                )
                self.send_header("Cache-Control", "no-store")
                self._send_cors_headers()
                self.send_header("Content-Length", str(len(raw)))
                self._send_connection_header(force_close=(r.status >= 400))
                self.end_headers()
                headers_sent = True
                self.wfile.write(raw)
                self.wfile.flush()
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                self.send_response(e.code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self._send_cors_headers()
                self.send_header("Content-Length", str(len(raw)))
                self._send_connection_header(force_close=True)
                self.end_headers()
                headers_sent = True
                self.wfile.write(raw)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            if not headers_sent:
                self._send_json(502, {"error": f"qwen worker unavailable: {self._redact_error(e)}"})

    def _parse_chat_request_body(self):
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "无效的 Content-Length 请求头。",
                    "emotion": "neutral",
                },
            )
            return None

        if length < 0 or length > MAX_CHAT_BODY_BYTES:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体超过最大允许长度（64KB）。",
                    "emotion": "neutral",
                },
            )
            return None

        try:
            body = self.rfile.read(length) if length > 0 else b""
        except (BrokenPipeError, ConnectionResetError):
            return None

        if len(body) > MAX_CHAT_BODY_BYTES:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体超过最大允许长度（64KB）。",
                    "emotion": "neutral",
                },
            )
            return None

        try:
            req_obj = json.loads(body.decode("utf-8")) if body else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体不是合法的 JSON。",
                    "emotion": "neutral",
                },
            )
            return None

        if not isinstance(req_obj, dict) or not isinstance(req_obj.get("message"), str):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体必须包含字符串字段 message。",
                    "emotion": "neutral",
                },
            )
            return None

        user_msg = req_obj["message"].strip()
        if not user_msg:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "EMPTY_MESSAGE",
                    "error": "你还没有对惠惠说话呢，请输入内容再发送吧！",
                    "emotion": "neutral",
                },
            )
            return None

        if len(user_msg) > MAX_CHAT_MESSAGE_CHARS:
            user_msg = user_msg[:MAX_CHAT_MESSAGE_CHARS]
        raw_model_profile = req_obj.get("model_profile")
        if raw_model_profile is None:
            model_profile = None
        elif isinstance(raw_model_profile, str):
            cleaned_mp = raw_model_profile.strip()
            model_profile = cleaned_mp if cleaned_mp else None
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "字段 model_profile 必须为字符串。",
                    "emotion": "neutral",
                },
            )
            return None
        has_costume_state = "costume_state" in req_obj
        costume_state = normalize_costume_state_py(req_obj.get("costume_state"))
        return user_msg, costume_state, has_costume_state, model_profile

    def _prepare_chat_turn_context(
        self,
        user_msg,
        costume_state=None,
        has_costume_state=False,
        model_profile=None,
    ):
        store = self._get_memory_store()
        consolidator = self._get_memory_consolidator()
        lock = self._get_chat_lock()
        client = self._get_llm_client()
        retriever = self._get_rag_retriever()
        if model_profile:
            try:
                cfg = client.get_runtime_config(model_profile=model_profile)
            except TypeError as exc:
                if not _is_legacy_model_profile_type_error(exc):
                    raise
                cfg = client.get_runtime_config()
        else:
            cfg = client.get_runtime_config()
        norm_costume_state = normalize_costume_state_py(costume_state)

        with lock:
            if getattr(cfg, "max_history_turns", 0) > 0:
                _sync_store_max_turns(store, cfg.max_history_turns)
            req_epoch = self._bump_chat_epoch()
            req_clear_epoch = self._get_memory_clear_epoch()
            req_clear_gen = store.get_clear_generation()
            req_ltm_epoch = (
                int(consolidator.get_memory_epoch())
                if consolidator is not None
                and callable(getattr(consolidator, "get_memory_epoch", None))
                else 0
            )
            context_messages = store.get_context_messages(cfg.max_history_turns)
            all_turns = store.get_history()
            recent_turns = (
                all_turns[-cfg.max_history_turns :]
                if getattr(cfg, "max_history_turns", 0) > 0
                else all_turns
            )
            if hasattr(store, "get_default_voice_lang"):
                default_voice_lang = store.get_default_voice_lang()
            else:
                default_voice_lang = store.get_profile_snapshot().default_voice_lang
            l1_context = ""
            used_consolidator = False
            if consolidator is not None:
                try:
                    built_ctx = consolidator.build_turn_memory_context(
                        user_msg,
                        recent_turns=recent_turns,
                        store=store,
                    )
                    if isinstance(built_ctx, str):
                        l1_context = built_ctx
                        used_consolidator = True
                except Exception as exc:
                    print(
                        f"[Studio] LTM context build error (degraded to L0 store): "
                        f"{redact_secrets(str(exc), extra_secret=cfg.api_key)}",
                        flush=True,
                    )
            if not used_consolidator:
                l1_context = store.get_long_term_context(
                    token_budget=350,
                    current_user_msg=user_msg,
                )
            ledger_snap = copy.deepcopy(self._get_costume_ledger())

        clean_msg = user_msg.replace("[MOCK_REFUSE_ONCE]", "").strip()
        explicit_req = detect_user_costume_request(clean_msg, current_state=norm_costume_state)
        prior_refusal = bool(ledger_snap.get("last_refusal_active"))
        prior_target = ledger_snap.get("last_requested_target")
        persisted_after_refusal = bool(
            prior_refusal
            and (
                explicit_req is not None
                or (
                    isinstance(prior_target, dict)
                    and (
                        is_costume_persistence_followup(clean_msg)
                        or "[MOCK_REFUSE_ONCE]" in user_msg
                    )
                )
            )
        )
        must_comply_now = persisted_after_refusal
        effective_target = (
            copy.deepcopy(explicit_req)
            if explicit_req is not None
            else (copy.deepcopy(prior_target) if (must_comply_now and isinstance(prior_target, dict)) else None)
        )
        inquiry_hit = is_costume_inquiry(clean_msg)
        auto_ctx = (
            None
            if (explicit_req is not None or must_comply_now or inquiry_hit)
            else detect_autonomous_costume_context(clean_msg, current_outfit=norm_costume_state["outfit"])
        )
        effective_turn_seq = int(ledger_snap.get("turn_seq", 0)) + 1
        auto_ready = is_autonomous_costume_ready(
            ledger_snap, effective_turn_seq=effective_turn_seq
        )

        should_inject_costume_ctx = bool(
            has_costume_state
            or explicit_req is not None
            or must_comply_now
            or auto_ctx is not None
            or inquiry_hit
            or prior_refusal
            or int(ledger_snap.get("last_change_turn", -1)) >= 0
        )
        costume_context = (
            _build_costume_dynamic_context(
                norm_costume_state,
                ledger_snap,
                explicit_req,
                must_comply_now,
                effective_target,
                auto_ctx,
                auto_ready,
            )
            if should_inject_costume_ctx
            else ""
        )

        l2_context = ""
        if cfg.rag_enabled and retriever is not None:
            try:
                try:
                    rag_res = retriever.retrieve(
                        user_msg,
                        recent_turns=recent_turns,
                        token_budget=cfg.rag_token_budget,
                        default_voice_lang=default_voice_lang,
                    )
                except TypeError:
                    rag_res = retriever.retrieve(
                        user_msg,
                        recent_turns=recent_turns,
                        token_budget=cfg.rag_token_budget,
                    )
                if rag_res is not None:
                    l2_context = rag_res.format_context_block()
                    trace = getattr(rag_res, "trace", None)
                    gate = (
                        trace.get("gate_reason", "ok")
                        if isinstance(trace, dict)
                        else ("hit" if l2_context else "empty")
                    )
                    lore_ids = [
                        str(c.get("id", ""))
                        for c in (getattr(rag_res, "lore_chunks", None) or ())
                        if isinstance(c, dict)
                    ]
                    fs_ids = [
                        str(s.get("id", ""))
                        for s in (getattr(rag_res, "fewshot_samples", None) or ())
                        if isinstance(s, dict)
                    ]
                    cooldown = bool(getattr(rag_res, "cooldown_active", False))
                    if isinstance(trace, dict) and "zh_voice_mode" in trace:
                        eff_lang = "zh" if trace.get("zh_voice_mode") else "ja"
                    elif isinstance(trace, dict) and trace.get("voice_lang") in ("ja", "zh"):
                        eff_lang = str(trace["voice_lang"])
                    else:
                        eff_lang = default_voice_lang
                    est_tok = int(getattr(rag_res, "estimated_tokens", 0) or 0)
                    rag_summary = (
                        f"[Studio][RAG] gate={gate} lore={lore_ids} fs={fs_ids} "
                        f"cooldown={cooldown} lang={eff_lang} tok={est_tok}/{cfg.rag_token_budget}"
                    )
                    print(
                        redact_secrets(rag_summary, extra_secret=cfg.api_key),
                        flush=True,
                    )
            except Exception as exc:
                print(
                    f"[Studio] RAG retrieve error (degraded to empty L2): "
                    f"{redact_secrets(str(exc), extra_secret=cfg.api_key)}",
                    flush=True,
                )
                l2_context = ""

        dyn_parts = [
            part.strip()
            for part in (l1_context, l2_context, costume_context)
            if isinstance(part, str) and part.strip()
        ]
        dynamic_context = "\n\n".join(dyn_parts)
        prev_segments = (
            recent_turns[-1].get("segments", ())
            if recent_turns and isinstance(recent_turns[-1], dict)
            else ()
        )
        costume_turn_meta = {
            "costume_state": norm_costume_state,
            "ledger_snapshot": ledger_snap,
            "explicit_req": explicit_req,
            "must_comply_now": must_comply_now,
            "effective_target": effective_target,
            "auto_ctx": auto_ctx,
            "auto_ready": auto_ready,
        }
        return (
            store,
            lock,
            client,
            cfg,
            req_epoch,
            req_clear_epoch,
            req_clear_gen,
            req_ltm_epoch,
            context_messages,
            dynamic_context,
            prev_segments,
            costume_turn_meta,
        )

    def _finalize_costume_action_locked(
        self,
        raw_action,
        costume_turn_meta,
        *,
        is_fallback,
        is_latest,
    ):
        """Apply 2nd-turn mandatory fallback, autonomous cooldown stripping, and update _costume_ledger."""
        if is_fallback:
            return None

        norm_state = costume_turn_meta["costume_state"]
        action = (
            validate_and_normalize_costume_action(raw_action, current_state=norm_state)
            if raw_action is not None
            else None
        )
        ledger = self._get_costume_ledger()
        cur_turn_seq = int(ledger.get("turn_seq", 0)) + 1
        auto_ready_live = is_autonomous_costume_ready(
            ledger, effective_turn_seq=cur_turn_seq
        )

        # Deterministic 100% server-side guarantee when user persists after a prior refusal
        if costume_turn_meta["must_comply_now"] and isinstance(
            costume_turn_meta.get("effective_target"), dict
        ):
            if (
                action is None
                or action.get("type") == "keep"
                or action.get("compliance") == "refuse_tsundere"
            ):
                tgt = costume_turn_meta["effective_target"]
                action = validate_and_normalize_costume_action(
                    {
                        "type": tgt.get("type", "change"),
                        "outfit": tgt.get("outfit", norm_state["outfit"]),
                        "slots": tgt.get("slots"),
                        "trigger": "user_request",
                        "compliance": "comply_tsundere",
                        "vfx": "crimson_magic_circle",
                    },
                    current_state=norm_state,
                )

        # Server-side cooldown gate for autonomous costume changes
        if action is not None and action.get("trigger") == "autonomous":
            if not auto_ready_live:
                action = None
            elif (
                action.get("type") == "change"
                and action.get("outfit") == norm_state["outfit"]
                and norm_state["outfit"] != "standard"
            ):
                action = None

        if is_latest:
            ledger["turn_seq"] = cur_turn_seq
            if (
                action is not None
                and action.get("type") in ("change", "slot_update")
                and action.get("compliance") != "refuse_tsundere"
            ):
                ledger["last_change_turn"] = cur_turn_seq
                ledger["last_change_outfit"] = str(action.get("outfit") or "")
                ledger["last_change_slots"] = copy.deepcopy(action.get("slots"))
                ledger["last_change_trigger"] = str(action.get("trigger") or "user_request")
                ledger["last_change_compliance"] = str(
                    action.get("compliance") or "comply_shy"
                )
                ledger["last_refusal_active"] = False
                ledger["last_requested_target"] = None
                if action.get("trigger") == "autonomous":
                    ledger["last_auto_ts"] = time.monotonic()
                    ledger["last_auto_turn"] = cur_turn_seq
            elif costume_turn_meta.get("explicit_req") is not None:
                ledger["last_refusal_active"] = True
                ledger["last_requested_target"] = copy.deepcopy(
                    costume_turn_meta["explicit_req"]
                )
                ledger["last_refusal_turn"] = cur_turn_seq
            elif action is not None and action.get("compliance") == "refuse_tsundere":
                ledger["last_refusal_active"] = True
                ledger["last_requested_target"] = {
                    "type": "change",
                    "outfit": str(action.get("outfit") or norm_state["outfit"]),
                    "slots": None,
                }
                ledger["last_refusal_turn"] = cur_turn_seq
            else:
                ledger["last_refusal_active"] = False
                ledger["last_requested_target"] = None

        return action

    def _persist_chat_turn_async(
        self,
        store,
        cfg,
        user_msg,
        segments,
        prev_segments,
        req_clear_epoch,
        req_clear_gen,
        req_ltm_epoch=0,
    ):
        turn_rec = store.append_turn(
            user_msg,
            segments,
            max_turns=cfg.max_history_turns,
        )
        turn_id = int(turn_rec["turn_index"])
        turn_created_at = float(turn_rec.get("timestamp") or time.time())
        segments_copy = [dict(seg) for seg in segments]
        prev_segments_copy = [dict(seg) for seg in prev_segments]
        api_key_snapshot = cfg.api_key
        model_profile_snapshot = (
            str(getattr(cfg, "model_profile", DEFAULT_MODEL_PROFILE) or DEFAULT_MODEL_PROFILE)
        )
        consolidator = self._get_memory_consolidator()
        assistant_zh = " ".join(
            str(seg.get("zh") or "").strip()
            for seg in segments_copy
            if isinstance(seg, dict) and str(seg.get("zh") or "").strip()
        )
        dominant_emotion = next(
            (
                str(seg.get("emotion") or "neutral").strip() or "neutral"
                for seg in segments_copy
                if isinstance(seg, dict) and str(seg.get("emotion") or "").strip()
            ),
            "neutral",
        )

        def _bg_extract() -> None:
            should_schedule_ltm = False
            try:
                updates = memory_store.extract_memory_updates(
                    user_msg,
                    segments_copy,
                    prev_segments_copy,
                    source_turn_id=turn_id,
                )
                if req_clear_epoch != self._get_memory_clear_epoch():
                    return
                has_updates = bool(
                    isinstance(updates, dict)
                    and (
                        updates.get("facts")
                        or updates.get("explosion_scores")
                    )
                )
                if has_updates:
                    store.apply_extracted_updates(
                        updates,
                        expected_clear_gen=req_clear_gen,
                        source_turn_id=turn_id,
                    )
                if (
                    consolidator is not None
                    and req_clear_epoch == self._get_memory_clear_epoch()
                    and callable(getattr(consolidator, "enqueue_turn_archive", None))
                ):
                    arch_res = consolidator.enqueue_turn_archive(
                        source_turn_index=turn_id,
                        model_profile=model_profile_snapshot,
                        user_text=user_msg,
                        assistant_zh=assistant_zh,
                        dominant_emotion=dominant_emotion,
                        created_at=turn_created_at,
                        expected_ltm_epoch=req_ltm_epoch,
                        auto_schedule=False,
                    )
                    if isinstance(arch_res, dict) and arch_res.get("ok"):
                        should_schedule_ltm = True
            except Exception as exc:
                print(
                    f"[Studio] Background memory extraction error: "
                    f"{redact_secrets(str(exc), extra_secret=api_key_snapshot)}",
                    flush=True,
                )
            finally:
                self._release_extraction_slot()

            # Trigger slow async L1/L2 work strictly AFTER releasing the fast extraction slot
            if (
                should_schedule_ltm
                and consolidator is not None
                and req_clear_epoch == self._get_memory_clear_epoch()
            ):
                try:
                    trigger_fn = getattr(consolidator, "maybe_trigger_after_turn", None)
                    if not callable(trigger_fn):
                        trigger_fn = getattr(consolidator, "schedule_post_turn_work", None)
                    if callable(trigger_fn):
                        trigger_fn(
                            user_text=user_msg,
                            assistant_zh=assistant_zh,
                            store=store,
                        )
                except Exception as exc:
                    print(
                        f"[Studio] Background LTM schedule error: "
                        f"{redact_secrets(str(exc), extra_secret=api_key_snapshot)}",
                        flush=True,
                    )

        bg_thread = threading.Thread(
            target=_bg_extract,
            name=f"mem-extract-{turn_id}",
            daemon=True,
        )
        bg_thread.start()

    def _handle_chat_post(self):
        parsed = self._parse_chat_request_body()
        if parsed is None:
            return
        user_msg, costume_state, has_costume_state, model_profile = parsed

        try:
            (
                store,
                lock,
                client,
                cfg,
                req_epoch,
                req_clear_epoch,
                req_clear_gen,
                req_ltm_epoch,
                context_messages,
                dynamic_context,
                prev_segments,
                costume_turn_meta,
            ) = self._prepare_chat_turn_context(
                user_msg,
                costume_state=costume_state,
                has_costume_state=has_costume_state,
                model_profile=model_profile,
            )
        except ValueError as e:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": f"无效的 model_profile：{redact_secrets(str(e))}",
                    "emotion": "neutral",
                },
            )
            return

        try:
            result = client.chat(
                user_message=user_msg,
                context_messages=context_messages,
                config=cfg,
                dynamic_context=dynamic_context,
                costume_state=costume_turn_meta["costume_state"],
                costume_ledger=costume_turn_meta["ledger_snapshot"],
            )
        except LLMClientError as e:
            print(
                f"[Studio] /api/chat error ({e.error_code}): {redact_secrets(e.detail, cfg.api_key)}",
                flush=True,
            )
            self._send_json(e.status_code, e.to_response_dict())
            return
        except Exception as e:
            detail = redact_secrets(f"Unexpected chat error: {e}", extra_secret=cfg.api_key)
            print(f"[Studio] /api/chat unexpected error: {detail}", flush=True)
            self._send_json(
                502,
                {
                    "ok": False,
                    "error_code": "UPSTREAM_ERROR",
                    "error": cfg.error_messages["upstream_error"],
                    "detail": detail,
                    "emotion": "neutral",
                },
            )
            return

        with lock:
            disconnected = self._is_client_disconnected()
            is_latest = (
                req_epoch == self._get_chat_epoch()
                and req_clear_epoch == self._get_memory_clear_epoch()
            )
            should_persist = (not result.fallback) and (not disconnected) and is_latest
            if should_persist:
                reported_turn_count = min(cfg.max_history_turns, len(store) + 1)
            else:
                reported_turn_count = len(store)

            if disconnected:
                return

            final_costume_action = self._finalize_costume_action_locked(
                result.costume_action,
                costume_turn_meta,
                is_fallback=result.fallback,
                is_latest=is_latest,
            )
            response_payload = result.to_response_dict(reported_turn_count)
            response_payload["costume_action"] = final_costume_action

            conn = getattr(self, "connection", None)
            if conn is not None and hasattr(conn, "settimeout"):
                try:
                    conn.settimeout(5.0)
                except OSError:
                    pass

            try:
                if not should_persist:
                    self._send_json(200, response_payload)
                    return

                self._reserve_extraction_slot()
                slot_handed_off = False
                try:
                    sent_ok = self._send_json(200, response_payload)
                    if sent_ok:
                        self._persist_chat_turn_async(
                            store,
                            cfg,
                            user_msg,
                            result.segments,
                            prev_segments,
                            req_clear_epoch,
                            req_clear_gen,
                            req_ltm_epoch=req_ltm_epoch,
                        )
                        slot_handed_off = True
                finally:
                    if not slot_handed_off:
                        self._release_extraction_slot()
            finally:
                if conn is not None and hasattr(conn, "settimeout"):
                    try:
                        conn.settimeout(getattr(self, "timeout", 15.0))
                    except OSError:
                        pass

    def _handle_chat_stream_post(self):
        parsed = self._parse_chat_request_body()
        if parsed is None:
            return
        user_msg, costume_state, has_costume_state, model_profile = parsed

        try:
            (
                store,
                lock,
                client,
                cfg,
                req_epoch,
                req_clear_epoch,
                req_clear_gen,
                req_ltm_epoch,
                context_messages,
                dynamic_context,
                prev_segments,
                costume_turn_meta,
            ) = self._prepare_chat_turn_context(
                user_msg,
                costume_state=costume_state,
                has_costume_state=has_costume_state,
                model_profile=model_profile,
            )
        except ValueError as e:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": f"无效的 model_profile：{redact_secrets(str(e))}",
                    "emotion": "neutral",
                },
            )
            return

        cli_conn = getattr(self, "connection", None)
        _try_set_tcp_nodelay(cli_conn)

        headers_sent = False
        client_disconnected = False
        done_event = None

        def _send_stream_headers():
            nonlocal headers_sent, client_disconnected
            if headers_sent:
                return
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Accel-Buffering", "no")
                self._send_cors_headers()
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()
                self.wfile.flush()
                headers_sent = True
            except (
                BrokenPipeError,
                ConnectionResetError,
                ConnectionAbortedError,
                TimeoutError,
                socket.timeout,
                OSError,
            ):
                client_disconnected = True

        def _write_ndjson(obj) -> bool:
            nonlocal client_disconnected
            if client_disconnected:
                return False
            if not headers_sent:
                _send_stream_headers()
                if client_disconnected:
                    return False
            raw_line = (
                json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                + b"\n"
            )
            try:
                self.wfile.write(raw_line)
                self.wfile.flush()
                return True
            except (
                BrokenPipeError,
                ConnectionResetError,
                ConnectionAbortedError,
                TimeoutError,
                socket.timeout,
                OSError,
            ):
                client_disconnected = True
                return False

        gen = client.chat_stream(
            user_message=user_msg,
            context_messages=context_messages,
            config=cfg,
            dynamic_context=dynamic_context,
            abort_check=lambda: client_disconnected or self._is_client_disconnected(),
            on_upstream_ready=_send_stream_headers,
            client_conn=cli_conn,
            costume_state=costume_turn_meta["costume_state"],
            costume_ledger=costume_turn_meta["ledger_snapshot"],
        )
        try:
            for ev in gen:
                if client_disconnected or self._is_client_disconnected():
                    client_disconnected = True
                    break
                ev_type = ev.get("type")
                if ev_type == "segment":
                    if not _write_ndjson(ev):
                        client_disconnected = True
                        break
                elif ev_type == "done":
                    done_event = ev
                    break
        except LLMClientError as e:
            print(
                f"[Studio] /api/chat/stream error ({e.error_code}): "
                f"{redact_secrets(e.detail, cfg.api_key)}",
                flush=True,
            )
            err_payload = e.to_response_dict()
            if not headers_sent:
                self._send_json(e.status_code, err_payload, force_close=True)
            elif not client_disconnected:
                _write_ndjson({"type": "error", **err_payload})
            return
        except Exception as e:
            detail = redact_secrets(
                f"Unexpected chat stream error: {e}", extra_secret=cfg.api_key
            )
            print(f"[Studio] /api/chat/stream unexpected error: {detail}", flush=True)
            err_payload = {
                "ok": False,
                "error_code": "UPSTREAM_ERROR",
                "error": cfg.error_messages["upstream_error"],
                "detail": detail,
                "emotion": "neutral",
            }
            if not headers_sent:
                self._send_json(502, err_payload, force_close=True)
            elif not client_disconnected:
                _write_ndjson({"type": "error", **err_payload})
            return
        finally:
            try:
                gen.close()
            except Exception:
                pass

        if client_disconnected or done_event is None:
            return

        done_segments = [dict(seg) for seg in (done_event.get("segments") or ())]
        is_fallback = bool(done_event.get("fallback", False))

        with lock:
            disconnected = client_disconnected or self._is_client_disconnected()
            is_latest = (
                req_epoch == self._get_chat_epoch()
                and req_clear_epoch == self._get_memory_clear_epoch()
            )
            should_persist = (not is_fallback) and (not disconnected) and is_latest
            if should_persist:
                reported_turn_count = min(cfg.max_history_turns, len(store) + 1)
            else:
                reported_turn_count = len(store)

            if disconnected:
                return

            if cli_conn is not None and hasattr(cli_conn, "settimeout"):
                try:
                    cli_conn.settimeout(5.0)
                except OSError:
                    pass

            final_costume_action = self._finalize_costume_action_locked(
                done_event.get("costume_action"),
                costume_turn_meta,
                is_fallback=is_fallback,
                is_latest=is_latest,
            )

            done_payload = {
                "type": "done",
                "ok": bool(done_event.get("ok", True)),
                "fallback": is_fallback,
                "retried": bool(done_event.get("retried", False)),
                "provider": done_event.get("provider", cfg.provider),
                "model": done_event.get("model", cfg.model),
                "model_profile": done_event.get(
                    "model_profile",
                    getattr(cfg, "model_profile", DEFAULT_MODEL_PROFILE),
                ),
                "reasoning_effort": done_event.get(
                    "reasoning_effort",
                    getattr(cfg, "reasoning_effort", None),
                ),
                "segments": done_segments,
                "turn_count": reported_turn_count,
                "latency_ms": int(done_event.get("latency_ms", 0)),
                "costume_action": final_costume_action,
            }

            if not should_persist:
                _write_ndjson(done_payload)
                return

            self._reserve_extraction_slot()
            slot_handed_off = False
            try:
                sent_ok = _write_ndjson(done_payload)
                if sent_ok:
                    self._persist_chat_turn_async(
                        store,
                        cfg,
                        user_msg,
                        done_segments,
                        prev_segments,
                        req_clear_epoch,
                        req_clear_gen,
                        req_ltm_epoch=req_ltm_epoch,
                    )
                    slot_handed_off = True
            finally:
                if not slot_handed_off:
                    self._release_extraction_slot()

    def _read_json_post_body(self, *, allow_empty=False):
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "无效的 Content-Length 请求头。",
                },
            )
            return False, None

        if length < 0:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "无效的 Content-Length 请求头。",
                },
            )
            return False, None

        if length > MAX_CHAT_BODY_BYTES:
            self._send_json(
                413,
                {
                    "ok": False,
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "error": "请求体超过最大允许长度（64KB）。",
                },
            )
            return False, None

        try:
            body = self.rfile.read(length) if length > 0 else b""
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout, OSError):
            return False, None

        if len(body) > MAX_CHAT_BODY_BYTES:
            self._send_json(
                413,
                {
                    "ok": False,
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "error": "请求体超过最大允许长度（64KB）。",
                },
            )
            return False, None

        if not body or not body.strip():
            if allow_empty:
                return True, {}
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体不能为空，必须提供合法 JSON 对象。",
                },
            )
            return False, None

        try:
            req_obj = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体不是合法的 JSON。",
                },
            )
            return False, None

        if not isinstance(req_obj, dict):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "请求体必须为 JSON 对象。",
                },
            )
            return False, None
        return True, req_obj

    def _handle_memory_item_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        consolidator = self._get_memory_consolidator()
        if consolidator is None:
            val_fn = (
                getattr(_MEMORY_CONSOLIDATOR_MOD, "validate_and_prepare_manual_item", None)
                if _MEMORY_CONSOLIDATOR_MOD is not None
                else None
            )
            if callable(val_fn):
                st_code, body = val_fn(req_obj)
                if st_code != 200:
                    if isinstance(body, dict) and "error" not in body:
                        body = dict(body)
                        body["error"] = body.get("detail") or body.get("error_code") or "invalid request"
                    self._send_json(st_code, body)
                    return
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "LTM_UNAVAILABLE",
                    "error": "长期记忆模块未就绪。",
                    "detail": "Long-term memory consolidator unavailable",
                },
            )
            return
        try:
            status_code, body = consolidator.upsert_manual_item(
                req_obj,
                store=self._get_memory_store(),
            )
            if status_code >= 400 and isinstance(body, dict) and "error" not in body:
                body = dict(body)
                body["error"] = body.get("detail") or body.get("error_code") or "request failed"
            self._send_json(status_code, body)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to upsert memory item: {self._redact_error(e)}",
                },
            )

    def _handle_memory_consolidate_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=True)
        if not ok:
            return
        raw_mode = req_obj.get("mode", "sync")
        if raw_mode is None:
            mode = "sync"
        elif isinstance(raw_mode, str):
            norm_mode = raw_mode.strip().lower()
            if norm_mode == "":
                mode = "sync"
            elif norm_mode in ("sync", "async"):
                mode = norm_mode
            else:
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_REQUEST",
                        "error": "无效的 mode 参数，仅支持 sync 或 async。",
                    },
                )
                return
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "字段 mode 必须为字符串（sync 或 async）。",
                },
            )
            return

        # Wait outside chat_lock so just-completed chat turns finish fast local archive first
        self._wait_for_extractions(timeout=1.0)

        consolidator = self._get_memory_consolidator()
        if consolidator is None:
            self._send_json(
                200,
                {
                    "ok": True,
                    "triggered": False,
                    "reason": "disabled",
                    "status": "disabled",
                    "run_id": None,
                    "effective_tier": "",
                    "tier_fallback_used": False,
                    "ltm": _build_disabled_ltm_payload(),
                },
            )
            return

        conn = getattr(self, "connection", None)
        prev_timeout = getattr(self, "timeout", 15.0)
        if conn is not None and hasattr(conn, "settimeout"):
            try:
                if hasattr(conn, "gettimeout"):
                    prev_timeout = conn.gettimeout()
                conn.settimeout(120.0)
            except OSError:
                pass
        try:
            res = consolidator.consolidate_now(
                mode=mode,
                trigger_reason="manual",
                store=self._get_memory_store(),
            )
            self._send_json(200, res)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to consolidate memory: {self._redact_error(e)}",
                },
            )
        finally:
            if conn is not None and hasattr(conn, "settimeout"):
                try:
                    conn.settimeout(prev_timeout)
                except OSError:
                    pass

    def _handle_memory_undo_post(self):
        ok, _req_obj = self._read_json_post_body(allow_empty=True)
        if not ok:
            return
        consolidator = self._get_memory_consolidator()
        if consolidator is None:
            self._send_json(
                409,
                {
                    "ok": False,
                    "error_code": "NO_SNAPSHOT_TO_UNDO",
                    "error": "当前没有可撤销的整理快照。",
                    "detail": "No active consolidation snapshot to undo",
                },
            )
            return
        try:
            status_code, body = consolidator.undo_last_consolidation(
                store=self._get_memory_store(),
            )
            if status_code >= 400 and isinstance(body, dict) and "error" not in body:
                body = dict(body)
                body["error"] = body.get("detail") or body.get("error_code") or "request failed"
            self._send_json(status_code, body)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to undo consolidation: {self._redact_error(e)}",
                },
            )

    def _handle_memory_item_pin_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        tier = req_obj.get("tier")
        item_id = (
            req_obj.get("item_id")
            if req_obj.get("item_id") is not None
            else req_obj.get("id")
        )
        if "pinned" not in req_obj:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "缺少必需字段 pinned。",
                    "detail": "Missing required pinned boolean",
                },
            )
            return
        pinned_raw = req_obj.get("pinned")

        consolidator = self._get_memory_consolidator()
        if consolidator is None:
            norm_tier = str(tier or "").strip().lower()
            norm_id = str(item_id or "").strip()
            parse_fn = (
                getattr(_MEMORY_CONSOLIDATOR_MOD, "_parse_pinned_flag", None)
                if _MEMORY_CONSOLIDATOR_MOD is not None
                else None
            )
            valid_pin = True
            if callable(parse_fn):
                try:
                    parse_fn(pinned_raw, default=None)
                except ValueError:
                    valid_pin = False
            elif not isinstance(pinned_raw, bool):
                valid_pin = False
            if norm_tier not in ("core", "loop", "episodic") or not norm_id or not valid_pin:
                self._send_json(
                    400,
                    {
                        "ok": False,
                        "error_code": "INVALID_REQUEST",
                        "error": "无效的置顶请求参数。",
                        "detail": "Valid tier (core|loop|episodic), item_id, and pinned boolean required",
                    },
                )
                return
            self._send_json(
                404,
                {
                    "ok": False,
                    "error_code": "NOT_FOUND",
                    "error": "未找到对应的长期记忆条目。",
                    "detail": "Long-term memory consolidator unavailable",
                },
            )
            return
        try:
            status_code, body = consolidator.set_item_pinned(
                tier,
                item_id,
                pinned_raw,
                store=self._get_memory_store(),
            )
            if status_code >= 400 and isinstance(body, dict) and "error" not in body:
                body = dict(body)
                body["error"] = body.get("detail") or body.get("error_code") or "request failed"
            self._send_json(status_code, body)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to update memory pin: {self._redact_error(e)}",
                },
            )

    def do_POST(self):
        path, _ = _split_request_target(self.path)
        if not path.startswith("/") or path.startswith("//"):
            self._send_json(404, {"error": "not found"})
            return

        if path == "/api/chat":
            self._handle_chat_post()
            return

        if path == "/api/chat/stream":
            self._handle_chat_stream_post()
            return

        if path == "/api/memory/item":
            self._handle_memory_item_post()
            return

        if path == "/api/memory/consolidate":
            self._handle_memory_consolidate_post()
            return

        if path == "/api/memory/undo":
            self._handle_memory_undo_post()
            return

        if path == "/api/memory/item/pin":
            self._handle_memory_item_pin_post()
            return

        if path not in KNOWN_PROXY_POST_ROUTES:
            self._send_json(404, {"error": "not found"})
            return

        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "无效的 Content-Length 请求头。",
                },
            )
            return

        if length < 0:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "无效的 Content-Length 请求头。",
                },
            )
            return

        if length > MAX_CHAT_BODY_BYTES:
            self._send_json(
                413,
                {
                    "ok": False,
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "error": "请求体超过最大允许长度（64KB）。",
                },
            )
            return

        try:
            body = self.rfile.read(length) if length > 0 else b"{}"
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout, OSError):
            return
        wport = WORKER_STATE["port"]

        if path == "/api/qwen/precision":
            self._proxy_json_post("/precision", body, timeout=180)
            return

        if path in ("/api/engine/qwen/load", "/api/engine/qwen/unload"):
            action = path.rsplit("/", 1)[-1]
            self._proxy_json_post(f"/{action}", body, timeout=240)
            return

        if path == "/api/synth/qwen/stream":
            cli_conn = getattr(self, "connection", None)
            _try_set_tcp_nodelay(cli_conn)
            conn = http.client.HTTPConnection("127.0.0.1", wport, timeout=300)
            resp = None
            headers_sent = False
            client_aborted = False
            try:
                if getattr(conn, "sock", None) is None and callable(
                    getattr(conn, "connect", None)
                ):
                    conn.connect()
                _try_set_tcp_nodelay(getattr(conn, "sock", None))
                conn.request(
                    "POST",
                    "/synth_stream",
                    body=body,
                    headers={"Content-Type": "application/json"},
                )
                _try_set_tcp_nodelay(getattr(conn, "sock", None))
                resp = conn.getresponse()
                self.send_response(resp.status)
                self.send_header(
                    "Content-Type",
                    resp.getheader("Content-Type", "application/x-ndjson; charset=utf-8"),
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Accel-Buffering", "no")
                self._send_cors_headers()
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()
                headers_sent = True
                watch_client = True
                while True:
                    if self._is_client_disconnected():
                        client_aborted = True
                        break
                    fp = getattr(resp, "fp", None)
                    sock = getattr(conn, "sock", None) or getattr(
                        getattr(fp, "raw", None), "_sock", None
                    )
                    has_buffered = False
                    if (
                        fp is not None
                        and hasattr(fp, "peek")
                        and sock is not None
                        and hasattr(sock, "gettimeout")
                        and hasattr(sock, "setblocking")
                        and hasattr(sock, "settimeout")
                    ):
                        prev_timeout = sock.gettimeout()
                        try:
                            sock.setblocking(False)
                            has_buffered = bool(fp.peek(1))
                        except (BlockingIOError, OSError, ValueError):
                            has_buffered = False
                        finally:
                            try:
                                sock.settimeout(prev_timeout)
                            except OSError:
                                pass
                    if not has_buffered and fp is not None:
                        watch = [fp]
                        if watch_client and cli_conn is not None and hasattr(cli_conn, "fileno"):
                            watch.append(cli_conn)
                        try:
                            ready, _, _ = select.select(watch, [], [], 300)
                        except (OSError, TypeError, ValueError):
                            ready = [fp]
                        if not ready:
                            client_aborted = True
                            break
                        if cli_conn is not None and cli_conn in ready:
                            if self._is_client_disconnected():
                                client_aborted = True
                                break
                            watch_client = False
                        if fp not in ready:
                            continue
                    line = resp.readline()
                    if not line:
                        break
                    self.wfile.write(line)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                client_aborted = True
            except Exception as e:
                if headers_sent:
                    client_aborted = True
                else:
                    self._send_json(502, {"error": f"stream proxy error: {self._redact_error(e)}"})
            finally:
                if client_aborted:
                    abort_sock = getattr(conn, "sock", None) or getattr(
                        getattr(getattr(resp, "fp", None), "raw", None), "_sock", None
                    )
                    if abort_sock is not None:
                        try:
                            abort_sock.setsockopt(
                                socket.SOL_SOCKET,
                                socket.SO_LINGER,
                                struct.pack("ii", 1, 0),
                            )
                        except Exception:
                            pass
                if resp is not None:
                    try:
                        resp.close()
                    except Exception:
                        pass
                try:
                    conn.close()
                except Exception:
                    pass
            return

        if path == "/api/synth/qwen":
            req = urllib.request.Request(
                f"http://127.0.0.1:{wport}/synth",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            headers_sent = False
            try:
                with LOCAL_OPENER.open(req, timeout=300) as r:
                    raw = r.read()
                    self.send_response(r.status)
                    self.send_header(
                        "Content-Type", r.headers.get("Content-Type", "audio/wav")
                    )
                    for hk in PROXY_WAV_HEADERS:
                        hv = r.headers.get(hk)
                        if hv is not None:
                            self.send_header(hk, hv)
                    self.send_header("Cache-Control", "no-store")
                    self._send_cors_headers()
                    self.send_header("Content-Length", str(len(raw)))
                    self._send_connection_header(force_close=(r.status >= 400))
                    self.end_headers()
                    headers_sent = True
                    self.wfile.write(raw)
                    self.wfile.flush()
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    self.send_response(e.code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self._send_cors_headers()
                    self.send_header("Content-Length", str(len(raw)))
                    self._send_connection_header(force_close=True)
                    self.end_headers()
                    headers_sent = True
                    self.wfile.write(raw)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                if not headers_sent:
                    self._send_json(502, {"error": f"qwen worker unavailable: {self._redact_error(e)}"})
            return

        self._send_json(404, {"error": "not found"})


def main():
    parser = argparse.ArgumentParser(
        description="Megumin Live2D + Qwen3-TTS Lip-Sync Studio Server"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("STUDIO_PORT", "8790"))
    )
    parser.add_argument(
        "--worker-port",
        type=int,
        default=int(os.environ.get("QWEN_PORT", "18761")),
    )
    parser.add_argument(
        "--no-preload",
        action="store_true",
        help="Start worker_qwen.py with PRELOAD=0 (lazy load on first synth)",
    )
    args = parser.parse_args()

    atexit.register(stop_spawned_worker)

    def handle_signal(_signum, _frame):
        stop_spawned_worker()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ensure_qwen_worker(args.worker_port, preload=not args.no_preload)

    server = StudioHTTPServer((args.host, args.port), StudioHandler)
    print(
        f"[Studio] Megumin Live2D + Qwen3-TTS Studio running at http://{args.host}:{args.port}/",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
        stop_spawned_worker()


if __name__ == "__main__":
    main()
