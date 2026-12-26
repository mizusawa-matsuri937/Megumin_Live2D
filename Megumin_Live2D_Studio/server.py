#!/usr/bin/env python3
"""Unified local server for Megumin Live2D + SBV2 JP / Qwen3-TTS Lip-Sync Studio.

Reuses the existing Apple MLX Qwen3-TTS worker (`Megumin_Live_Playground/worker_qwen.py`)
and serves ONLY the perfected school-uniform Megumin Live2D model (`Megumin_School_Outfit`)
plus Studio frontend assets on a single origin (default http://127.0.0.1:8790/).
"""

import argparse
import atexit
import contextlib
import copy
import http.client
import importlib
import io
import json
import os
import re
import sqlite3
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
import urllib.response
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import memory_store
from llm_client import (
    DEFAULT_MODEL_PROFILE,
    DEFAULT_STANDARD_SLOTS_PY,
    LLMClientError,
    ModelCall,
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

try:
    _AGENT_BRAIN_MOD = importlib.import_module("agent_brain")
    AgentBrain = getattr(_AGENT_BRAIN_MOD, "AgentBrain", None)
    MAX_MULTIMODAL_BODY_BYTES = int(
        getattr(_AGENT_BRAIN_MOD, "MAX_MULTIMODAL_BODY_BYTES", 12 * 1024 * 1024)
    )
except ImportError:
    _AGENT_BRAIN_MOD = None
    AgentBrain = None
    MAX_MULTIMODAL_BODY_BYTES = 12 * 1024 * 1024

try:
    _REALTIME_HUB_MOD = importlib.import_module("realtime_hub")
    RealtimeHub = getattr(_REALTIME_HUB_MOD, "RealtimeHub", None)
except ImportError:
    _REALTIME_HUB_MOD = None
    RealtimeHub = None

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
    "X-SBV2-Style",
    "X-SBV2-Style-Weight",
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

# Configured at startup. Embedded servers can opt in without probing a live service
# just by importing this module.
SBV2_STATE = {"port": None, "proc": None, "spawned_by_us": False, "log_fp": None}
VIDEO_ASR_STATE = {"port": None, "proc": None, "spawned_by_us": False, "log_fp": None}
_ASR_LOCK = threading.RLock()
_ASR_PROTOCOL = 2


class _LocalKeepAlivePool:
    """Thread-safe HTTP/1.1 Keep-Alive pool keyed by loopback worker address."""

    def __init__(self, max_per_host: int = 4):
        self._lock = threading.Lock()
        self._max_per_host = max_per_host
        self._idle: dict[tuple[str, int], list[http.client.HTTPConnection]] = {}

    def _checkout(self, host: str, port: int, timeout: float, *, check_idle=False) -> tuple[http.client.HTTPConnection, bool]:
        key = (host, port)
        with self._lock:
            bucket = self._idle.get(key)
            while bucket:
                conn = bucket.pop()
                if getattr(conn, "sock", None) is not None:
                    try:
                        # An idle connection after a fully drained response must
                        # not be readable. Multiple prefetch sockets can expire
                        # during the same long playback window.
                        if check_idle and select.select([conn.sock], [], [], 0)[0]:
                            conn.close()
                            continue
                        conn.timeout = timeout
                        conn.sock.settimeout(timeout)
                        return conn, True
                    except OSError:
                        with contextlib.suppress(Exception):
                            conn.close()
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        return conn, False

    def _checkin(self, host: str, port: int, conn: http.client.HTTPConnection) -> None:
        if getattr(conn, "sock", None) is None:
            with contextlib.suppress(Exception):
                conn.close()
            return
        key = (host, port)
        with self._lock:
            bucket = self._idle.setdefault(key, [])
            if len(bucket) < self._max_per_host:
                bucket.append(conn)
                return
        with contextlib.suppress(Exception):
            conn.close()

    def request(self, req: urllib.request.Request, timeout: float = 300.0):
        parsed = urllib.parse.urlsplit(req.full_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        target = parsed.path or "/"
        if parsed.query:
            target = f"{target}?{parsed.query}"
        headers = {k: v for k, v in req.header_items() if k.lower() != "connection"}
        headers["Connection"] = "keep-alive"
        body = req.data
        method = req.get_method()

        last_exc = None
        for attempt in range(2):
            conn, reused = self._checkout(
                host,
                port,
                timeout,
                check_idle=port in (SBV2_STATE["port"], VIDEO_ASR_STATE["port"]),
            )
            try:
                if getattr(conn, "sock", None) is None:
                    conn.connect()
                _try_set_tcp_nodelay(getattr(conn, "sock", None))
                conn.request(method, target, body=body, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
                status = resp.status
                reason = resp.reason
                msg = resp.msg
                will_close = resp.will_close
                resp.close()
                if will_close:
                    with contextlib.suppress(Exception):
                        conn.close()
                else:
                    self._checkin(host, port, conn)
                wrapped = urllib.response.addinfourl(io.BytesIO(raw), msg, req.full_url, code=status)
                wrapped.msg = reason
                return wrapped
            except (http.client.RemoteDisconnected, http.client.BadStatusLine, BrokenPipeError, ConnectionResetError) as exc:
                last_exc = exc
                with contextlib.suppress(Exception):
                    conn.close()
                if reused and attempt == 0:
                    continue
                raise urllib.error.URLError(exc) from exc
            except Exception as exc:
                with contextlib.suppress(Exception):
                    conn.close()
                if isinstance(exc, urllib.error.URLError):
                    raise
                raise urllib.error.URLError(exc) from exc
        raise urllib.error.URLError(last_exc)

    def close_all(self) -> None:
        with self._lock:
            buckets = list(self._idle.values())
            self._idle.clear()
        for bucket in buckets:
            for conn in bucket:
                with contextlib.suppress(Exception):
                    conn.close()


_LOCAL_QWEN_POOL = _LocalKeepAlivePool(max_per_host=4)
atexit.register(_LOCAL_QWEN_POOL.close_all)


class _KeepAliveLocalHTTPHandler(urllib.request.HTTPHandler):
    """Loopback HTTP/1.1 Keep-Alive handler for `LOCAL_OPENER` (preserves `LOCAL_OPENER.open` mocks)."""

    def http_open(self, req):
        timeout = getattr(req, "timeout", None)
        eff_timeout = float(timeout) if isinstance(timeout, (int, float)) else 300.0
        return _LOCAL_QWEN_POOL.request(req, timeout=eff_timeout)


# Bypass any system/env HTTP_PROXY for local 127.0.0.1 worker calls (with Keep-Alive reuse)
LOCAL_OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    _KeepAliveLocalHTTPHandler(),
)

_QWEN_HEALTH_LOCK = threading.Lock()
_active_qwen_requests = 0
_QWEN_HEALTH_CACHE: dict[int, tuple[float, dict]] = {}
QWEN_HEALTH_CACHE_TTL_S = 15.0


@contextlib.contextmanager
def _track_active_qwen_request():
    """Atomic active `:18761` request counter shielding GPU inference from `/health` probes."""
    global _active_qwen_requests
    with _QWEN_HEALTH_LOCK:
        _active_qwen_requests += 1
    try:
        yield
    finally:
        with _QWEN_HEALTH_LOCK:
            _active_qwen_requests = max(0, _active_qwen_requests - 1)


def _invalidate_qwen_health_cache(port=None):
    with _QWEN_HEALTH_LOCK:
        if port is None:
            _QWEN_HEALTH_CACHE.clear()
        else:
            _QWEN_HEALTH_CACHE.pop(port, None)


def fetch_health(port, timeout=2.5, *, force_refresh=False):
    now_m = time.monotonic()
    with _QWEN_HEALTH_LOCK:
        active = _active_qwen_requests
        cached = _QWEN_HEALTH_CACHE.get(port)
    if not force_refresh:
        if active > 0:
            if cached is not None:
                return dict(cached[1])
            return {
                "reachable": True,
                "loaded": True,
                "loading": False,
                "cached": True,
            }
        if cached is not None and (now_m - cached[0]) < QWEN_HEALTH_CACHE_TTL_S:
            return dict(cached[1])
    try:
        with LOCAL_OPENER.open(
            f"http://127.0.0.1:{port}/health", timeout=timeout
        ) as r:
            d = json.loads(r.read().decode("utf-8"))
            d["reachable"] = True
            with _QWEN_HEALTH_LOCK:
                _QWEN_HEALTH_CACHE[port] = (time.monotonic(), dict(d))
            return d
    except Exception as e:
        res = {
            "reachable": False,
            "loaded": False,
            "loading": False,
            "error": str(e),
        }
        with _QWEN_HEALTH_LOCK:
            _QWEN_HEALTH_CACHE[port] = (time.monotonic(), dict(res))
        return res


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
    existing = fetch_health(worker_port, timeout=1.0, force_refresh=True)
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
    env_q["PYTHONDONTWRITEBYTECODE"] = "1"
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
    _invalidate_qwen_health_cache(worker_port)
    print(
        f"[Studio] Spawned worker_qwen (pid={proc.pid}, :{worker_port}, "
        f"preload={'1' if preload else '0'}, log={log_path})",
        flush=True,
    )


def _is_sbv2_worker(data):
    return (isinstance(data, dict) and data.get("model") == "megumin_jp"
            and data.get("sr") == 44100 and data.get("variant") in ("e100", "e40"))


def fetch_sbv2_health(timeout=0.15):
    """Probe independently of Qwen's in-flight counter and 15s health cache."""
    port = SBV2_STATE["port"]
    offline = {"reachable": False, "loaded": False, "loading": False}
    if port is None:
        return offline
    try:
        with LOCAL_OPENER.open(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            data = json.loads(r.read())
        if not _is_sbv2_worker(data):
            return {**offline, "error": "Unexpected SBV2 health response"}
        return {**data, "reachable": True}
    except (ValueError, OSError, http.client.HTTPException) as exc:
        return {**offline, "error": type(exc).__name__}


def ensure_sbv2_worker(port, *, autostart=True):
    """Use an external worker as-is, or own a private child for the Studio lifetime."""
    if not 1 <= port <= 65535 or port == WORKER_STATE["port"]:
        print("[Studio] Invalid SBV2_PORT, using Qwen for Japanese.", flush=True)
        return
    SBV2_STATE["port"] = port
    existing = fetch_sbv2_health()
    if existing["reachable"]:
        print(f"[Studio] Reusing external SBV2 :{port} (variant={existing.get('variant')}, "
              f"loaded={existing.get('loaded')})", flush=True)
        requested = os.environ.get("SBV2_MODEL_VARIANT", "e100")
        if existing["variant"] != requested:
            print(f"[Studio] Requested {requested} but external worker serves {existing['variant']}. "
                  "Use a free SBV2_PORT to start the requested variant.", flush=True)
        return
    if not autostart:
        return

    venv_py = os.path.join(STUDIO_DIR, ".venv_sbv2", "bin", "python")
    worker_py = os.path.join(STUDIO_DIR, "worker_sbv2_jp.py")
    if not os.access(venv_py, os.X_OK) or not os.path.isfile(worker_py):
        print("[Studio] Missing SBV2 worker or .venv_sbv2, Japanese will fall back to Qwen.", flush=True)
        return
    env = {k: v for k, v in os.environ.items() if k not in _WORKER_STRIPPED_ENV_KEYS}
    env.update(SBV2_PORT=str(port), PRELOAD="1", PYTHONDONTWRITEBYTECODE="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    env.setdefault("SBV2_MODEL_VARIANT", "e100")
    log_path = os.path.join(STUDIO_DIR, "logs", "worker_sbv2_jp.log")
    log_fp = None
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        log_fp = open(log_path, "a", encoding="utf-8")
        proc = subprocess.Popen([venv_py, "-u", worker_py], cwd=STUDIO_DIR, env=env,
                                stdout=log_fp, stderr=subprocess.STDOUT)
    except OSError as exc:
        if log_fp is not None:
            log_fp.close()
        print(f"[Studio] SBV2 startup failed ({type(exc).__name__}), using Qwen.", flush=True)
        return
    SBV2_STATE.update(proc=proc, spawned_by_us=True, log_fp=log_fp)
    print(f"[Studio] Spawned worker_sbv2_jp (pid={proc.pid}, :{port}, "
          f"variant={env['SBV2_MODEL_VARIANT']}, log={log_path})", flush=True)


def _is_video_asr_worker(data):
    return (
        isinstance(data, dict) and data.get("service") == "video_asr"
        and data.get("protocol") == _ASR_PROTOCOL
        and type(data.get("pid")) is int and data["pid"] > 0
        and type(data.get("port")) is int and data["port"] == VIDEO_ASR_STATE["port"]
        and isinstance(data.get("instance_id"), str)
        and bool(re.fullmatch("[0-9a-f]{32}", data["instance_id"]))
        and all(type(data.get(k)) is bool for k in ("loaded", "loading", "ready"))
    )


def fetch_video_asr_health(timeout=0.15):
    """Probe the independent Video ASR worker without touching Qwen's cache."""
    port = VIDEO_ASR_STATE["port"]
    offline = {"reachable": False, "loaded": False, "loading": False}
    if port is None:
        return offline
    # Probe via a fresh loopback connection. Never follow a redirect, use
    # stale pooled metadata, or return a different listener's response.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        state = VIDEO_ASR_STATE
        proc = state.get("proc")
        if not state["spawned_by_us"] or proc is None or proc.poll() is not None:
            # Only test whether the port is occupied. Do not send requests
            # or parse untrusted content from an unrelated local listener.
            conn.connect()
            return {**offline, "occupied": True, "error": "port_occupied"}
        conn.request("GET", "/health", headers={"Connection": "close"})
        with conn.getresponse() as r:
            if r.status != 200:
                return {**offline, "occupied": True, "error": "unexpected_status"}
            data = json.loads(r.read(8192))
        if (not _is_video_asr_worker(data)
                or state.get("proc") is not proc or proc.poll() is not None
                or data["pid"] != proc.pid or data["instance_id"] != state.get("instance_id")):
            return {**offline, "occupied": True, "error": "unexpected_service"}
        return {**data, "reachable": True}
    except ConnectionRefusedError:
        return {**offline, "error": "not_listening"}
    except (ValueError, OSError, http.client.HTTPException) as exc:
        return {**offline, "occupied": True, "error": type(exc).__name__}
    finally:
        conn.close()


def ensure_video_asr_worker(port, *, autostart=True):
    """Only authorize Studio's own live child, never a port or banner alone."""
    with _ASR_LOCK:
        if VIDEO_ASR_STATE["spawned_by_us"]:
            return
        VIDEO_ASR_STATE.update(restarts=0, port=None)
        _spawn_video_asr_worker(port, autostart=autostart)


def _spawn_video_asr_worker(port, *, autostart):
    if (
        isinstance(port, bool)
        or not isinstance(port, int)
        or not 1 <= port <= 65535
        or port == WORKER_STATE["port"]
        or (SBV2_STATE["port"] is not None and port == SBV2_STATE["port"])
    ):
        print("[Studio] Invalid VIDEO_ASR_PORT, Video ASR worker disabled.", flush=True)
        return
    VIDEO_ASR_STATE["port"] = port
    existing = fetch_video_asr_health()
    if existing["reachable"] or existing.get("occupied"):
        print(f"[Studio] Video ASR :{port} occupied. Audio disabled.", flush=True)
        return
    if not autostart:
        return

    venv_py = os.path.join(PLAYGROUND_DIR, ".venv_qwen", "bin", "python")
    worker_py = os.path.join(STUDIO_DIR, "worker_video_asr.py")
    if not os.access(venv_py, os.X_OK) or not os.path.isfile(worker_py):
        print(
            "[Studio] Missing Video ASR worker or .venv_qwen, Video ASR disabled.",
            flush=True,
        )
        return
    env = {k: v for k, v in os.environ.items() if k not in _WORKER_STRIPPED_ENV_KEYS}
    env.update(
        VIDEO_ASR_PORT=str(port),
        VIDEO_ASR_INSTANCE_ID=os.urandom(16).hex(),
        PYTHONDONTWRITEBYTECODE="1",
        VIDEO_ASR_PRELOAD=os.environ.get("VIDEO_ASR_PRELOAD", "0"),
        VIDEO_ASR_IDLE_UNLOAD_S=os.environ.get("VIDEO_ASR_IDLE_UNLOAD_S", "300"),
    )
    log_path = os.path.join(STUDIO_DIR, "logs", "worker_video_asr.log")
    log_fp = None
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        log_fp = open(log_path, "a", encoding="utf-8")
        proc = subprocess.Popen(
            [venv_py, "-u", worker_py],
            cwd=STUDIO_DIR,
            env=env,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        if log_fp is not None:
            log_fp.close()
        print(
            f"[Studio] Video ASR startup failed ({type(exc).__name__}), continuing without Video ASR.",
            flush=True,
        )
        return
    VIDEO_ASR_STATE.update(proc=proc, spawned_by_us=True, log_fp=log_fp,
                           instance_id=env["VIDEO_ASR_INSTANCE_ID"], started=time.monotonic())
    print(
        f"[Studio] Spawned worker_video_asr (pid={proc.pid}, :{port}, "
        f"preload={env['VIDEO_ASR_PRELOAD']}, idle_unload_s={env['VIDEO_ASR_IDLE_UNLOAD_S']}, "
        f"log={log_path})",
        flush=True,
    )


def _video_asr_identity():
    """One supervised restart per backoff, only when an eligible client asks."""
    with _ASR_LOCK:
        state = VIDEO_ASR_STATE
        proc = state.get("proc")
        if not state["spawned_by_us"] or proc is None:
            return None
        if proc.poll() is not None:
            restarts = state.get("restarts", 0)
            if restarts < 3 and time.monotonic() >= state["started"] + 2 ** restarts:
                _stop_owned_worker(state)
                state["restarts"] = restarts + 1
                _spawn_video_asr_worker(state["port"], autostart=True)
            return None
        health = fetch_video_asr_health()
        if not health["reachable"]:
            return None
        return {key: health[key] for key in ("service", "protocol", "port", "pid", "instance_id")}


def _stop_owned_worker(state):
    if not state["spawned_by_us"]:
        return
    proc = state.get("proc")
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
    state["proc"] = None
    state["spawned_by_us"] = False
    log_fp = state.get("log_fp")
    if log_fp is not None:
        try:
            log_fp.close()
        except Exception:
            pass
        state["log_fp"] = None


def stop_spawned_worker():
    """Never infer ownership from a port, health response, or PID supplied by a peer."""
    with _ASR_LOCK:
        _stop_owned_worker(VIDEO_ASR_STATE)
    _stop_owned_worker(SBV2_STATE)
    _stop_owned_worker(WORKER_STATE)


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


_MODEL_METADATA_CACHE_LOCK = threading.Lock()
_MODEL_METADATA_CACHE: dict[tuple[str, bool], tuple[int, dict]] = {}


def _clone_model_metadata_fast(meta: dict) -> dict:
    return {
        **meta,
        "motions": [dict(m) for m in meta["motions"]],
        "expressions": [dict(e) for e in meta["expressions"]],
        "exclusive_motions": list(meta["exclusive_motions"]),
    }


def build_model_metadata(costume_id=None, carrier_id=None):
    """Read Live2D model3.json & motions with `(carrier_id, mtime_ns)` in-memory cache (`< 0.05ms` hit).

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
    m3_mtime_ns = os.stat(m3_path).st_mtime_ns
    cache_key = (resolved_carrier_id, is_legacy)
    with _MODEL_METADATA_CACHE_LOCK:
        cached = _MODEL_METADATA_CACHE.get(cache_key)
        if cached is not None and cached[0] == m3_mtime_ns:
            return _clone_model_metadata_fast(cached[1])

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

    built = {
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
    with _MODEL_METADATA_CACHE_LOCK:
        _MODEL_METADATA_CACHE[cache_key] = (m3_mtime_ns, built)
    return _clone_model_metadata_fast(built)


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
_TEMPORAL_CONTEXT_CUE_RE = (
    "几点",
    "时间",
    "日期",
    "星期",
    "周几",
    "几号",
    "哪天",
    "今天",
    "现在",
    "早安",
    "早上好",
    "午安",
    "下午好",
    "晚上好",
    "晚安",
    "熬夜",
    "通宵",
    "多久",
    "休息",
    "活跃",
    "回来",
    "刚回来",
    "刚才",
    "陪伴",
    "凌晨",
    "深夜",
    "傍晚",
    "中午",
    "time",
    "date",
    "today",
    "now",
)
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


def _compact_old_assistant_raw(raw_content: str) -> str:
    """Compact an older assistant JSON turn into minimal valid {"segments":[...]} without metadata bloat."""
    if not isinstance(raw_content, str):
        return str(raw_content or "")
    s = raw_content.strip()
    if not s or not s.startswith("{") or '"segments"' not in s:
        return raw_content
    try:
        obj = json.loads(s)
    except json.JSONDecodeError:
        return raw_content
    if not isinstance(obj, dict) or not isinstance(obj.get("segments"), list) or not obj["segments"]:
        return raw_content
    segs = [seg for seg in obj["segments"] if isinstance(seg, dict)]
    if not segs:
        return raw_content
    ja_parts = [str(seg.get("ja") or "").strip() for seg in segs if str(seg.get("ja") or "").strip()]
    zh_parts = [str(seg.get("zh") or "").strip() for seg in segs if str(seg.get("zh") or "").strip()]
    emo = str(segs[0].get("emotion") or "neutral").strip() or "neutral"
    all_zh = all(str(seg.get("lang") or "").strip().lower() == "zh" for seg in segs)
    compact_seg: dict = {
        "ja": "" if all_zh else " ".join(ja_parts)[:90],
        "zh": " ".join(zh_parts)[:130],
        "emotion": emo,
    }
    if all_zh:
        compact_seg["lang"] = "zh"
    return json.dumps({"segments": [compact_seg]}, ensure_ascii=False, separators=(",", ":"))


def _compact_old_history_messages(context_messages, *, keep_recent_turns: int = 4):
    """Preserve exact history turn count & user text while compacting older (>keep_recent_turns) assistant JSON."""
    if not isinstance(context_messages, list):
        return context_messages
    keep_msgs = max(0, int(keep_recent_turns)) * 2
    cutoff = len(context_messages) - keep_msgs
    if cutoff <= 0:
        return context_messages
    out = []
    for idx, msg in enumerate(context_messages):
        if idx < cutoff and isinstance(msg, dict) and msg.get("role") == "assistant":
            out.append({"role": "assistant", "content": _compact_old_assistant_raw(msg.get("content", ""))})
        else:
            out.append(msg)
    return out


def _strip_companion_echo_from_l1_context(l1_context: str) -> str:
    """Drop duplicated `[桌面陪伴记忆:` archive echo lines from l1_context when live proactive context is present."""
    if not isinstance(l1_context, str) or "[桌面陪伴记忆:" not in l1_context:
        return l1_context
    kept_blocks = []
    for block in l1_context.split("\n\n"):
        lines = block.splitlines()
        if not lines:
            continue
        if len(lines) == 1:
            if "[桌面陪伴记忆:" not in lines[0]:
                kept_blocks.append(lines[0])
            continue
        header, body = lines[0], lines[1:]
        if header.startswith("["):
            kept_body = [ln for ln in body if "[桌面陪伴记忆:" not in ln]
            if kept_body:
                kept_blocks.append("\n".join([header, *kept_body]))
        else:
            kept_all = [ln for ln in lines if "[桌面陪伴记忆:" not in ln]
            if kept_all:
                kept_blocks.append("\n".join(kept_all))
    return "\n\n".join(kept_blocks)


def _build_costume_dynamic_context(
    costume_state,
    ledger_snap,
    explicit_req,
    must_comply_now,
    effective_target,
    auto_ctx,
    auto_ready,
    *,
    compact=False,
):
    """Build [当前装扮状态与换装协议] block for dynamic_context (keeps messages[0] prefix cache intact)."""
    outfit_id = costume_state["outfit"]
    outfit_meta = COSTUME_OUTFITS_BY_ID.get(outfit_id, COSTUME_OUTFITS_BY_ID["school_outfit"])
    if compact:
        slot_txt = (
            f"常服三槽（魔导帽/兽耳、披风、眼罩）：{_format_standard_slots_zh(costume_state.get('slots'))}。"
            if outfit_id == "standard"
            else ""
        )
        auto_txt = "自主换装冷却已结束。" if auto_ready else "自主换装冷却中。"
        return (
            "[当前装扮状态与换装协议]\n"
            f"当前穿着：{outfit_meta['name']}（outfit={outfit_id}）。{slot_txt}{auto_txt}"
        )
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
            f"【重复换装请求】目标：{tgt_summary}，outfit=\"{effective_target.get('outfit')}\"。"
            '上次未执行。本轮请给出匹配目标的 costume_action（trigger="user_request"）。'
        )
    elif explicit_req is not None:
        tgt_summary = explicit_req.get("summary") or explicit_req.get("outfit")
        lines.append(
            f"【明确换装请求】目标：{tgt_summary}，outfit=\"{explicit_req.get('outfit')}\"。"
            '对应的 costume_action 使用 trigger="user_request"。'
        )
    elif auto_ready:
        if auto_ctx is not None:
            lines.append(
                f"【情境自主换装许可】当前话题契合「{auto_ctx['scene']}」，且冷却已就绪；"
                f"你可顺势主动换上「{auto_ctx['summary']}」（outfit=\"{auto_ctx['outfit']}\"，trigger=\"autonomous\"，compliance=\"autonomous_context\"）。"
            )
        else:
            lines.append(
                "【情境自主换装状态】自主换装冷却已就绪；仅当话题强烈契合某套特定服装时才可自主输出 trigger=\"autonomous\" 的 costume_action，普通闲聊切勿随意换装。"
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

        self.agent_brain = None
        if AgentBrain is not None:
            try:
                self.agent_brain = AgentBrain(
                    memory_db_path=cfg.memory_db_path,
                    memory_backend=cfg.memory_backend,
                    config_path=self.llm_client.config_path,
                    env_path=getattr(self.llm_client, "env_path", None),
                    environ=getattr(self.llm_client, "environ", None),
                    pool=getattr(self.llm_client, "_pool", None),
                    store=self.memory_store,
                    consolidator=self.memory_consolidator,
                    enable_background_ioreg=False,
                    get_clear_epoch_fn=lambda: int(getattr(self, "memory_clear_epoch", 0)),
                    get_ltm_epoch_fn=(
                        lambda: int(self.memory_consolidator.get_memory_epoch())
                        if self.memory_consolidator is not None
                        and callable(getattr(self.memory_consolidator, "get_memory_epoch", None))
                        else 0
                    ),
                )
            except Exception as exc:
                print(
                    f"[Studio] Warning: AgentBrain init failed "
                    f"({redact_secrets(str(exc), extra_secret=cfg.api_key)}).",
                    flush=True,
                )
                self.agent_brain = None

        self.realtime_hub = None
        if RealtimeHub is not None:
            try:
                def _on_proactive_emitted(rec):
                    brain_ref = getattr(self, "agent_brain", None)
                    if brain_ref is not None and callable(
                        getattr(brain_ref, "commit_proactive_utterance", None)
                    ):
                        brain_ref.commit_proactive_utterance(rec)

                def _on_screen_mode_changed(_prev_mode, new_mode):
                    if str(new_mode or "").strip().upper() == "L0":
                        brain_ref = getattr(self, "agent_brain", None)
                        if brain_ref is not None and callable(
                            getattr(brain_ref, "flush_pending_proactive_episodes", None)
                        ):
                            brain_ref.flush_pending_proactive_episodes(
                                force=True,
                                reason="screen_mode_l0",
                            )

                self.realtime_hub = RealtimeHub(
                    agent_brain=self.agent_brain,
                    llm_client_inst=self.llm_client,
                    memory_store_inst=self.memory_store,
                    memory_consolidator=self.memory_consolidator,
                    chat_lock=self.chat_lock,
                    get_chat_epoch_fn=lambda: self.chat_epoch,
                    config_path=self.llm_client.config_path,
                    memory_db_path=cfg.memory_db_path,
                    memory_backend=cfg.memory_backend,
                    start_timer_daemon=True,
                    on_proactive_emitted=_on_proactive_emitted,
                    on_screen_mode_changed=_on_screen_mode_changed,
                )
                if self.agent_brain is not None and callable(
                    getattr(self.agent_brain, "attach_hub", None)
                ):
                    self.agent_brain.attach_hub(self.realtime_hub)
            except Exception as exc:
                print(
                    f"[Studio] Warning: RealtimeHub init failed "
                    f"({redact_secrets(str(exc), extra_secret=cfg.api_key)}).",
                    flush=True,
                )
                self.realtime_hub = None

    def shutdown(self) -> None:
        try:
            hub = getattr(self, "realtime_hub", None)
            if hub is not None and callable(getattr(hub, "begin_shutdown", None)):
                hub.begin_shutdown()
        except Exception:
            pass
        super().shutdown()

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
            hub = getattr(self, "realtime_hub", None)
            if hub is not None and hasattr(hub, "close"):
                hub.close()
        except Exception:
            pass
        try:
            self.wait_for_extractions(timeout=2.0)
        except Exception:
            pass
        try:
            brain = getattr(self, "agent_brain", None)
            if brain is not None and hasattr(brain, "close"):
                brain.close()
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
        try:
            _LOCAL_QWEN_POOL.close_all()
        except Exception:
            pass
        super().server_close()


_TTS_NON_PRONOUNCEABLE_RE = re.compile(
    r"[\s\u3000.,!?;:'\"()\[\]{}<>~`@#$%^&*_+=|\\/\-—–…·、。，！？；：「」『』【】（）《》〈〉]"
)


def _compute_dynamic_tts_max_tokens(text: str) -> int:
    pronounceable = len(_TTS_NON_PRONOUNCEABLE_RE.sub("", text or ""))
    return max(80, min(400, pronounceable * 14 + 48))


def _normalize_qwen_synth_payload(parsed_obj: dict, *, is_stream: bool) -> dict:
    """Strip internal lease keys & clamp dynamic TTS parameters (`max_new_tokens`, `temperature`, `streaming_interval`)."""
    out = {k: v for k, v in parsed_obj.items() if k not in ("client_id", "lease_epoch")}
    raw_max = out.get("max_new_tokens")
    if raw_max is not None:
        try:
            out["max_new_tokens"] = max(80, min(400, int(raw_max)))
        except (TypeError, ValueError):
            out["max_new_tokens"] = _compute_dynamic_tts_max_tokens(str(out.get("text") or ""))
    elif isinstance(out.get("text"), str) and out["text"].strip():
        out["max_new_tokens"] = _compute_dynamic_tts_max_tokens(out["text"])

    raw_temp = out.get("temperature")
    if raw_temp is not None:
        try:
            temp_val = float(raw_temp)
            out["temperature"] = round(max(0.05, min(0.72, temp_val)), 3)
        except (TypeError, ValueError):
            out["temperature"] = 0.70

    if is_stream:
        raw_iv = out.get("streaming_interval")
        if raw_iv is not None:
            try:
                out["streaming_interval"] = round(max(0.25, min(2.0, float(raw_iv))), 3)
            except (TypeError, ValueError):
                out["streaming_interval"] = 0.32
        else:
            out["streaming_interval"] = 0.32
    return out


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
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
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

    def _get_agent_brain(self):
        srv = getattr(self, "server", None)
        if srv is None or type(srv).__module__.startswith("unittest.mock"):
            return None
        brain = getattr(srv, "agent_brain", None)
        if brain is None or type(brain).__module__.startswith("unittest.mock"):
            return None
        cur_store = self._get_memory_store()
        if getattr(brain, "_store", None) is not cur_store and callable(
            getattr(brain, "attach_store", None)
        ):
            brain.attach_store(cur_store)
        cur_cons = self._get_memory_consolidator()
        if getattr(brain, "_consolidator", None) is not cur_cons and callable(
            getattr(brain, "attach_consolidator", None)
        ):
            brain.attach_consolidator(cur_cons)
        if getattr(brain, "_get_clear_epoch_fn", None) is None and callable(
            getattr(brain, "attach_epoch_getters", None)
        ):
            brain.attach_epoch_getters(
                get_clear_epoch_fn=self._get_memory_clear_epoch,
                get_ltm_epoch_fn=(
                    lambda: int(cons_ref.get_memory_epoch())
                    if (cons_ref := self._get_memory_consolidator()) is not None
                    and callable(getattr(cons_ref, "get_memory_epoch", None))
                    else 0
                ),
            )
        return brain

    def _get_realtime_hub(self):
        srv = getattr(self, "server", None)
        if srv is None or type(srv).__module__.startswith("unittest.mock"):
            return None
        hub = getattr(srv, "realtime_hub", None)
        if hub is None or type(hub).__module__.startswith("unittest.mock"):
            return None
        if callable(getattr(hub, "bind_dependencies", None)):
            cur_brain = self._get_agent_brain()
            cur_client = self._get_llm_client()
            cur_store = self._get_memory_store()
            cur_cons = self._get_memory_consolidator()
            cur_lock = self._get_chat_lock()
            need_hooks = (
                getattr(hub, "_on_proactive_emitted", None) is None
                or getattr(hub, "_on_screen_mode_changed", None) is None
            )
            if (
                getattr(hub, "_agent_brain", None) is not cur_brain
                or getattr(hub, "_llm_client", None) is not cur_client
                or getattr(hub, "_memory_store", None) is not cur_store
                or getattr(hub, "_memory_consolidator", None) is not cur_cons
                or getattr(hub, "_chat_lock", None) is not cur_lock
                or need_hooks
            ):
                def _on_pro_emit(rec):
                    b = getattr(srv, "agent_brain", None)
                    if b is not None and callable(getattr(b, "commit_proactive_utterance", None)):
                        b.commit_proactive_utterance(rec)

                def _on_sm_chg(_prev_sm, new_sm):
                    if str(new_sm or "").strip().upper() == "L0":
                        b = getattr(srv, "agent_brain", None)
                        if b is not None and callable(getattr(b, "flush_pending_proactive_episodes", None)):
                            b.flush_pending_proactive_episodes(force=True, reason="screen_mode_l0")

                hub.bind_dependencies(
                    agent_brain=cur_brain,
                    llm_client_inst=cur_client,
                    memory_store_inst=cur_store,
                    memory_consolidator=cur_cons,
                    chat_lock=cur_lock,
                    on_proactive_emitted=_on_pro_emit if getattr(hub, "_on_proactive_emitted", None) is None else None,
                    on_screen_mode_changed=_on_sm_chg if getattr(hub, "_on_screen_mode_changed", None) is None else None,
                )
                if cur_brain is not None and callable(
                    getattr(cur_brain, "attach_hub", None)
                ):
                    cur_brain.attach_hub(hub)
        return hub

    def _publish_memory_updated(self, reason: str, **extra):
        hub = self._get_realtime_hub()
        if hub is None or not callable(getattr(hub, "publish", None)):
            return
        consolidator = self._get_memory_consolidator()
        mem_epoch = 0
        if consolidator is not None and callable(getattr(consolidator, "get_memory_epoch", None)):
            try:
                mem_epoch = int(consolidator.get_memory_epoch())
            except Exception:
                mem_epoch = 0
        payload = {"reason": reason, "memory_epoch": mem_epoch}
        payload.update(extra)
        try:
            hub.publish("memory_updated", payload, origin_client_id="server")
        except Exception:
            pass

    def _apply_costume_action_to_hub(self, final_costume_action, costume_turn_meta, origin_client_id=""):
        hub = self._get_realtime_hub()
        if (
            hub is None
            or not isinstance(final_costume_action, dict)
            or final_costume_action.get("type") not in ("change", "slot_update")
            or final_costume_action.get("compliance") == "refuse_tsundere"
        ):
            return
        cur_state = dict(costume_turn_meta.get("costume_state") or {})
        next_outfit = str(final_costume_action.get("outfit") or cur_state.get("outfit") or "school_outfit")
        next_slots = final_costume_action.get("slots")
        if not isinstance(next_slots, dict):
            next_slots = cur_state.get("slots") or dict(DEFAULT_STANDARD_SLOTS_PY)
        vfx = final_costume_action.get("vfx") or hub.state.costume_state.get("vfx_preset", "crimson_magic_circle")
        try:
            hub.update_sync_state(
                {
                    "costume_state": {
                        "outfit": next_outfit,
                        "slots": next_slots,
                        "vfx_preset": vfx,
                    }
                },
                origin_client_id=origin_client_id or "server",
            )
        except Exception:
            pass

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
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Accept, Last-Event-ID, X-Megumin-Client-Id, X-Megumin-Lease-Epoch",
        )
        self.send_header(
            "Access-Control-Expose-Headers",
            ", ".join(PROXY_WAV_HEADERS + ("X-Sample-Name", "X-Megumin-Lease-Epoch")),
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

    def _send_json(self, code, obj, head_only=False, force_close=False, extra_headers=None, *, cors=True):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            if cors:
                self._send_cors_headers()
            if extra_headers:
                for hk, hv in extra_headers.items():
                    self.send_header(hk, str(hv))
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

    def _execute_memory_clear(self, effective_scope: str) -> dict:
        store = self._get_memory_store()
        consolidator = self._get_memory_consolidator()
        lock = self._get_chat_lock()
        with lock:
            self._bump_chat_epoch()
            if effective_scope == "all":
                self._bump_memory_clear_epoch()
            _reset_costume_ledger(self._get_costume_ledger())
            brain = self._get_agent_brain()
            cleared_proactive = False
            if brain is not None:
                if callable(getattr(brain, "clear_runtime_state", None)):
                    try:
                        brain.clear_runtime_state(scope=effective_scope)
                        cleared_proactive = True
                    except Exception:
                        if effective_scope == "all":
                            raise
                elif callable(getattr(brain, "clear_proactive_memory", None)):
                    brain.clear_proactive_memory()
                    cleared_proactive = True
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
            clear_res["cleared_proactive"] = cleared_proactive
        hub = self._get_realtime_hub()
        if hub is not None and callable(getattr(hub, "clear_proactive_contexts", None)):
            hub.clear_proactive_contexts()
        self._publish_memory_updated(
            f"history_cleared:{effective_scope}", scope=effective_scope
        )
        return clear_res

    def _handle_memory_clear_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=True)
        if not ok:
            return
        raw_scope = ""
        if isinstance(req_obj, dict) and req_obj.get("scope") is not None:
            raw_scope = str(req_obj.get("scope") or "").strip()
        else:
            _path, query = _split_request_target(self.path)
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
        try:
            clear_res = self._execute_memory_clear(effective_scope)
        except Exception:
            self._send_json(500, {"ok": False, "error": "记忆未能完全清除，请检查本地存储后重试。"})
            return
        self._send_json(200, clear_res)

    def do_DELETE(self):
        path, query = _split_request_target(self.path)
        if not path.startswith("/") or path.startswith("//"):
            self._send_json(404, {"error": "not found"})
            return

        if path == "/api/timers":
            self._handle_timers_delete(query)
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
                if status_code == 200:
                    self._publish_memory_updated("item_deleted", tier=tier, item_id=item_id)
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
            try:
                clear_res = self._execute_memory_clear(effective_scope)
            except Exception:
                self._send_json(500, {"ok": False, "error": "记忆未能完全清除，请检查本地存储后重试。"})
                return
            self._send_json(200, clear_res)
            return

        self._send_json(404, {"error": "not found"})

    def _handle_activities(self, query="", head=False, *, portrait=False, post=False):
        def respond(status, data=None):
            self._send_json(status, data or {"ok": status == 200}, head_only=head, cors=False,
                            force_close=post and status != 200)

        host = self.headers.get("Host", "").lower()
        if (self.client_address[0] not in ("127.0.0.1", "::1") or
                not re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?", host) or
                self.headers.get("Origin", "http://" + host) != "http://" + host or
                self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none")):
            return respond(403)
        brain = self._get_agent_brain()
        if not brain:
            return respond(503)
        library = brain.activity_library
        try:
            if post:
                if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                    return respond(415)
                ok, body = self._read_json_post_body(max_bytes=4096)
                if not ok:
                    return
                if not isinstance(body, dict):
                    return respond(400)
                action, ident, enabled = body.get("action"), body.get("id"), body.get("enabled")
                if action in ("delete_topic", "delete_note"):
                    if type(ident) is not int or not 0 < ident < 2**63:
                        return respond(400)
                elif action == "set_portraits":
                    if type(enabled) is not bool:
                        return respond(400)
                elif action != "delete_portraits":
                    return respond(400)
                return respond(200 if brain.manage_activity(action, ident, enabled) else 404)
            if not portrait:
                return respond(200, library.listing())
            ident = urllib.parse.parse_qs(query).get("id", [""])[0]
            if not re.fullmatch("[1-9][0-9]{0,18}", ident) or int(ident) >= 2**63:
                return respond(400)
            jpeg = library.portrait(int(ident))
            if not jpeg:
                return respond(404)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if not head:
                self.wfile.write(jpeg)
        except (sqlite3.Error, OSError):
            return respond(503)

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

        if path == "/api/video-asr/identity":
            host = self.headers.get("Host", "").lower()
            if (self.client_address[0] not in ("127.0.0.1", "::1")
                    or not re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?", host)
                    or self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site")):
                self._send_json(403, {"ok": False}, head_only=head_only, cors=False)
                return
            identity = _video_asr_identity()
            self._send_json(200 if identity else 503, identity or {"ok": False},
                            head_only=head_only, cors=False)
            return

        if path == "/api/status":
            asr = fetch_video_asr_health()
            asr.pop("instance_id", None)
            self._send_json(
                200,
                {
                    "studio": "ok",
                    "hardware": HW_INFO,
                    "qwen": fetch_health(WORKER_STATE["port"]),
                    "sbv2": fetch_sbv2_health(),
                    "video_asr": asr,
                },
                head_only=head_only,
            )
            return

        if path == "/api/events/stream":
            self._handle_events_stream_get(query, head_only=head_only)
            return

        if path == "/api/sync/state":
            self._handle_sync_state_get(head_only=head_only)
            return

        if path == "/api/timers":
            self._handle_timers_get(query, head_only=head_only)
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

        if path == "/api/llm/usage":
            self._send_json(200, ModelCall.snapshot(), head_only=head_only, cors=False)
            return

        if path == "/api/llm/config":
            qs = urllib.parse.parse_qs(query, keep_blank_values=True)
            profile_vals = qs.get("model_profile")
            req_model_profile = getattr(getattr(self._get_realtime_hub(), "state", None), "model_profile", None)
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
                if isinstance(cfg_public, dict):
                    cfg_public = dict(cfg_public)
                    brain = self._get_agent_brain()
                    if brain is not None and callable(
                        getattr(brain, "get_public_capabilities", None)
                    ):
                        cfg_public["agent_capabilities"] = brain.get_public_capabilities()
                    elif _AGENT_BRAIN_MOD is not None:
                        try:
                            _ab_cfg = _AGENT_BRAIN_MOD.parse_agent_brain_config(
                                config_path=getattr(client, "config_path", None)
                            )
                            _ab_keys = _AGENT_BRAIN_MOD.resolve_provider_api_keys(
                                env_path=getattr(client, "env_path", None),
                                environ=getattr(client, "environ", None),
                            )
                            cfg_public["agent_capabilities"] = (
                                _AGENT_BRAIN_MOD.build_agent_capabilities_dict(
                                    _ab_cfg,
                                    deepseek_key_configured=bool(
                                        _ab_keys.get("deepseek_api_key")
                                    ),
                                    gemini_key_configured=bool(
                                        _ab_keys.get("gemini_api_key")
                                    ),
                                )
                            )
                        except Exception:
                            pass
                if (isinstance(cfg_public, dict) and isinstance(cfg_public.get("agent_capabilities"), dict)
                        and _AGENT_BRAIN_MOD is not None):
                    caps = cfg_public["agent_capabilities"]
                    direct = _AGENT_BRAIN_MOD.supports_inline_screen(
                        cfg_public.get("model_profile"), cfg_public.get("model"))
                    caps.update(vision_enabled=bool(direct and caps.get("vision_enabled", True)),
                                vision_model=cfg_public.get("model") if direct else None,
                                vision_api_key_configured=bool(direct and cfg_public.get("api_key_configured")),
                                vision_thinking_level=cfg_public.get("reasoning_effort") if direct else None)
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

        if path in ("/api/memory/activities", "/api/memory/activities/portrait"):
            return self._handle_activities(query, head_only, portrait=path.endswith("/portrait"))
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
            try:
                raw = e.read()
            finally:
                with contextlib.suppress(Exception):
                    e.close()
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

        raw_client_id = req_obj.get("client_id")
        if raw_client_id is None:
            client_id = ""
        elif isinstance(raw_client_id, str):
            client_id = raw_client_id.strip()[:64]
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "字段 client_id 必须为字符串。",
                    "emotion": "neutral",
                },
            )
            return None

        raw_att_ids = req_obj.get("attachment_ids")
        if raw_att_ids is None:
            attachment_ids = []
        elif isinstance(raw_att_ids, list):
            attachment_ids = []
            for aid in raw_att_ids[:6]:
                if not isinstance(aid, str):
                    self._send_json(
                        400,
                        {
                            "ok": False,
                            "error_code": "INVALID_REQUEST",
                            "error": "attachment_ids 元素必须为字符串。",
                            "emotion": "neutral",
                        },
                    )
                    return None
                cleaned_aid = aid.strip()
                if cleaned_aid:
                    attachment_ids.append(cleaned_aid[:64])
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "字段 attachment_ids 必须为数组。",
                    "emotion": "neutral",
                },
            )
            return None

        raw_pro_id = req_obj.get("proactive_reply_to_id")
        if raw_pro_id is None:
            proactive_reply_to_id = None
        elif isinstance(raw_pro_id, str):
            proactive_reply_to_id = raw_pro_id.strip()[:64] or None
        else:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "字段 proactive_reply_to_id 必须为字符串或 null。",
                    "emotion": "neutral",
                },
            )
            return None

        agent_opts = {
            "client_id": client_id,
            "attachment_ids": attachment_ids,
            "proactive_reply_to_id": proactive_reply_to_id,
        }
        return user_msg, costume_state, has_costume_state, model_profile, agent_opts

    def _prepare_chat_turn_context(
        self,
        user_msg,
        costume_state=None,
        has_costume_state=False,
        model_profile=None,
        proactive_reply_to_id=None,
        client_id="",
        has_attachments=False,
    ):
        store = self._get_memory_store()
        consolidator = self._get_memory_consolidator()
        lock = self._get_chat_lock()
        client = self._get_llm_client()
        retriever = self._get_rag_retriever()
        if not model_profile:
            model_profile = getattr(getattr(self._get_realtime_hub(), "state", None), "model_profile", None)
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
            all_turns = store.get_history()
            recent_turns = (
                all_turns[-cfg.max_history_turns :]
                if getattr(cfg, "max_history_turns", 0) > 0
                else all_turns
            )
            # Synthetic observation/utterance pairs are archives, not user testimony.
            # Keep their provenance even when the live observation ring has expired.
            archive_prefix = getattr(_AGENT_BRAIN_MOD, "COMPANION_MEMORY_PREFIX", "[桌面陪伴记忆:")
            synthetic = (archive_prefix, "[主动陪伴:")
            archives = [t for t in recent_turns if t["user"].startswith(synthetic)]
            if archives:
                recent_turns = [t for t in recent_turns if not t["user"].startswith(synthetic)]
            if archives or type(store).get_context_messages is MemoryStore.get_context_messages:
                context_messages = []
                for _t in recent_turns:
                    context_messages.append({"role": "user", "content": _t["user"]})
                    context_messages.append({"role": "assistant", "content": _t["assistant_raw"]})
            else:
                context_messages = store.get_context_messages(cfg.max_history_turns)
            context_messages = _compact_old_history_messages(context_messages, keep_recent_turns=4)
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
        is_non_costume_turn = (
            not inquiry_hit
            and explicit_req is None
            and not must_comply_now
            and auto_ctx is None
            and not prior_refusal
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
                compact=is_non_costume_turn,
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
                        facts_only=True,
                    )
                except TypeError as exc:
                    if "unexpected keyword argument" not in str(exc):
                        raise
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

        temporal_context = ""
        brain = self._get_agent_brain()
        hub = self._get_realtime_hub()
        msg_lower = user_msg.lower()
        has_temporal_cue = any(cue in msg_lower for cue in _TEMPORAL_CONTEXT_CUE_RE)
        has_idle_telemetry = bool(
            brain is not None
            and hasattr(brain, "temporal_tracker")
            and float(getattr(brain.temporal_tracker, "_last_idle_sampled_at", 0.0)) > 0.0
        )
        should_inject_temporal_ctx = bool(
            client_id
            or has_costume_state
            or has_attachments
            or proactive_reply_to_id
            or (hub is not None and hub.subscriber_count > 0)
            or has_idle_telemetry
            or has_temporal_cue
            or bool(recent_turns)
            or bool(l1_context.strip())
            or bool(l2_context.strip())
            or bool(costume_context.strip())
        )
        if brain is not None and should_inject_temporal_ctx:
            try:
                ab_cfg = brain.get_config()
                if getattr(ab_cfg, "temporal_context_enabled", True):
                    last_turn_ts = None
                    if recent_turns and isinstance(recent_turns[-1], dict) and recent_turns[-1].get("timestamp"):
                        with contextlib.suppress(TypeError, ValueError):
                            last_turn_ts = float(recent_turns[-1]["timestamp"])
                    try:
                        temporal_context = brain.temporal_tracker.build_context_block(
                            recent_turns=recent_turns,
                            last_turn_ts=last_turn_ts,
                            on_user_turn=True,
                        )
                    except TypeError:
                        temporal_context = brain.temporal_tracker.build_context_block(
                            last_turn_ts=last_turn_ts,
                            on_user_turn=True,
                        )
            except Exception:
                temporal_context = ""

        stitched_proactive = None
        proactive_stitch_context = ""
        if (
            proactive_reply_to_id
            and hub is not None
            and callable(getattr(hub, "consume_proactive_context", None))
        ):
            try:
                stitched_proactive = hub.consume_proactive_context(proactive_reply_to_id)
            except Exception:
                stitched_proactive = None
            if isinstance(stitched_proactive, dict) and stitched_proactive.get("segments"):
                if brain is not None and callable(getattr(brain, "mark_proactive_stitched", None)):
                    try:
                        brain.mark_proactive_stitched(proactive_reply_to_id)
                    except Exception:
                        pass
                p_src = str(stitched_proactive.get("source") or "screen_proactive")
                p_evt = str(stitched_proactive.get("event_type") or "")
                p_ctx = str(stitched_proactive.get("event_context") or "").strip()
                p_zh = str(stitched_proactive.get("zh_text") or "").strip()
                proactive_stitch_context = (
                    "[刚刚惠惠主动搭话上下文]\n"
                    f"来源：{p_src}{(' / ' + p_evt) if p_evt else ''}"
                    + (f"｜场景：{p_ctx}" if p_ctx else "")
                    + f"\n用户正在回复惠惠说的这句话：{p_zh}"
                )

        recent_proactive_context = ""
        if brain is not None and callable(
            getattr(brain, "build_recent_proactive_chat_context", None)
        ):
            try:
                recent_proactive_context = brain.build_recent_proactive_chat_context(
                    user_text=clean_msg,
                    exclude_id=(
                        proactive_reply_to_id
                        if isinstance(stitched_proactive, dict) and stitched_proactive.get("segments")
                        else None
                    ),
                    max_items=5,
                    max_age_s=1800.0,
                )
            except Exception:
                recent_proactive_context = ""

        if recent_proactive_context and l1_context:
            l1_context = _strip_companion_echo_from_l1_context(l1_context)

        archive_context = ""
        if archives and not (recent_proactive_context or proactive_stitch_context or archive_prefix in l1_context):
            archive_context = "[过去的桌面观察摘要，可能有误]\n" + archives[-1]["user"][:300]
        dyn_parts = [
            part.strip()
            for part in (
                temporal_context,
                l1_context,
                l2_context,
                costume_context,
                archive_context,
                proactive_stitch_context,
                recent_proactive_context,
            )
            if isinstance(part, str) and part.strip()
        ]
        dynamic_context = "\n\n".join(dyn_parts)
        prev_segments = (
            recent_turns[-1].get("segments", ())
            if recent_turns and isinstance(recent_turns[-1], dict)
            else ()
        )
        preferred_lang = default_voice_lang
        if hub is not None and getattr(hub.state, "voice_lang_mode", "auto") in ("ja", "zh"):
            preferred_lang = str(hub.state.voice_lang_mode)
        costume_turn_meta = {
            "costume_state": norm_costume_state,
            "ledger_snapshot": ledger_snap,
            "explicit_req": explicit_req,
            "must_comply_now": must_comply_now,
            "effective_target": effective_target,
            "auto_ctx": auto_ctx,
            "auto_ready": auto_ready,
            "preferred_lang": preferred_lang,
            "stitched_proactive": stitched_proactive,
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
        self._execute_chat_turn(stream=False)

    def _handle_chat_stream_post(self):
        self._execute_chat_turn(stream=True)

    def _execute_chat_turn(self, *, stream: bool):
        """Unified single-pass chat orchestration core shared by `/api/chat` and `/api/chat/stream`."""
        parsed = self._parse_chat_request_body()
        if parsed is None:
            return
        user_msg, costume_state, has_costume_state, model_profile, agent_opts = parsed
        client_id = agent_opts["client_id"]
        attachment_ids = agent_opts["attachment_ids"]
        proactive_reply_to_id = agent_opts["proactive_reply_to_id"]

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
                proactive_reply_to_id=proactive_reply_to_id,
                client_id=client_id,
                has_attachments=bool(attachment_ids),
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
        if stream:
            _try_set_tcp_nodelay(cli_conn)
            if cli_conn is not None and hasattr(cli_conn, "settimeout"):
                with contextlib.suppress(OSError):
                    cli_conn.settimeout(90.0)

        brain = self._get_agent_brain()
        hub = self._get_realtime_hub()
        lease_snap = None
        turn_handle = None
        turn_id = ""
        turn_completed = False
        origin_cid = client_id or "server"
        resp_extra_headers = {}

        if hub is not None:
            if client_id:
                lease_snap = hub.acquire_lease_for_turn(client_id)
                if isinstance(lease_snap, dict) and lease_snap.get("lease_epoch") is not None:
                    resp_extra_headers["X-Megumin-Lease-Epoch"] = str(lease_snap["lease_epoch"])
            turn_handle = hub.begin_p0_turn(client_id=client_id)
            turn_id = turn_handle.turn_id if turn_handle is not None else ""
            if turn_id:
                resp_extra_headers["X-Megumin-Turn-Id"] = turn_id
            with contextlib.suppress(Exception):
                hub.publish(
                    "turn_started",
                    {
                        "turn_id": turn_id,
                        "user_message": user_msg[:200],
                        "client_id": client_id,
                    },
                    origin_client_id=origin_cid,
                )

        headers_sent = False
        client_disconnected = False
        done_event = None
        l2_ndjson_emitted = False

        def _is_turn_aborted() -> bool:
            return bool(turn_handle is not None and turn_handle.abort_event.is_set())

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
                for hk, hv in resp_extra_headers.items():
                    self.send_header(hk, hv)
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

        def _send_err(status_code: int, err_payload: dict):
            if stream:
                if not headers_sent:
                    self._send_json(status_code, err_payload, force_close=True)
                elif not client_disconnected:
                    _write_ndjson({"type": "error", **err_payload})
            else:
                self._send_json(status_code, err_payload)

        def _publish_sse(ev_name: str, payload: dict):
            if hub is not None:
                with contextlib.suppress(Exception):
                    hub.publish(ev_name, payload, origin_client_id=origin_cid)

        try:
            gen = None
            try:
                if brain is not None and callable(getattr(brain, "run_chat_turn_stream", None)):
                    gen = brain.run_chat_turn_stream(
                        user_msg,
                        client=client,
                        context_messages=context_messages,
                        config=cfg,
                        dynamic_context=dynamic_context,
                        attachment_ids=attachment_ids,
                        preferred_lang=costume_turn_meta.get("preferred_lang", "ja"),
                        costume_state=costume_turn_meta["costume_state"],
                        costume_ledger=costume_turn_meta["ledger_snapshot"],
                        abort_event=turn_handle.abort_event if turn_handle else None,
                        abort_check=lambda: (
                            client_disconnected
                            or self._is_client_disconnected()
                            or _is_turn_aborted()
                        ),
                        on_upstream_ready=_send_stream_headers if stream else None,
                        client_conn=cli_conn if stream else None,
                        turn_epoch=req_epoch,
                        start_clear_epoch=req_clear_epoch,
                        origin_client_id=client_id,
                        stream=stream,
                    )
                elif stream:
                    gen = client.chat_stream(
                        user_message=user_msg,
                        context_messages=context_messages,
                        config=cfg,
                        dynamic_context=dynamic_context,
                        abort_check=lambda: (
                            client_disconnected
                            or self._is_client_disconnected()
                            or _is_turn_aborted()
                        ),
                        on_upstream_ready=_send_stream_headers,
                        client_conn=cli_conn,
                        costume_state=costume_turn_meta["costume_state"],
                        costume_ledger=costume_turn_meta["ledger_snapshot"],
                    )
                else:
                    res = client.chat(
                        user_message=user_msg,
                        context_messages=context_messages,
                        config=cfg,
                        dynamic_context=dynamic_context,
                        costume_state=costume_turn_meta["costume_state"],
                        costume_ledger=costume_turn_meta["ledger_snapshot"],
                    )
                    done_event = {
                        "type": "done",
                        "ok": bool(res.ok),
                        "aborted": False,
                        "awaiting_confirmation": False,
                        "fallback": bool(res.fallback),
                        "retried": bool(res.retried),
                        "provider": res.provider,
                        "model": res.model,
                        "model_profile": getattr(res, "model_profile", getattr(cfg, "model_profile", DEFAULT_MODEL_PROFILE)),
                        "reasoning_effort": getattr(res, "reasoning_effort", getattr(cfg, "reasoning_effort", None)),
                        "segments": [dict(s) for s in res.segments],
                        "costume_action": res.costume_action,
                        "citations": [],
                        "tool_traces": [],
                        "latency_ms": int(getattr(res, "latency_ms", 0)),
                    }

                if gen is not None:
                    for ev in gen:
                        if client_disconnected or self._is_client_disconnected() or _is_turn_aborted():
                            client_disconnected = True
                            break
                        if not isinstance(ev, dict):
                            continue
                        ev_type = ev.get("type")
                        if ev_type == "transition":
                            t_fields = {
                                "transition": ev.get("transition"),
                                "thinking_motion": ev.get("thinking_motion", "00_Puzzle_01"),
                                "tool_names": list(ev.get("tool_names") or ()),
                            }
                            if stream:
                                _write_ndjson({"type": "transition", **({"turn_id": turn_id} if turn_id else {}), **t_fields})
                            _publish_sse("turn_transition", {"turn_id": turn_id, **t_fields})
                        elif ev_type == "tool_status":
                            s_fields = {
                                "call_id": ev.get("call_id", ""),
                                "tool_name": ev.get("tool_name", ""),
                                "state": ev.get("state", "running"),
                                "engine": ev.get("engine", "local"),
                                "elapsed_ms": int(ev.get("elapsed_ms", 0)),
                            }
                            if stream:
                                _write_ndjson({"type": "tool_status", **({"turn_id": turn_id} if turn_id else {}), **s_fields})
                            _publish_sse("turn_tool_status", {"turn_id": turn_id, **s_fields})
                        elif ev_type == "l2_confirm_required":
                            if stream:
                                _write_ndjson({
                                    "type": "l2_confirm_required",
                                    **({"turn_id": turn_id} if turn_id else {}),
                                    "confirm_id": ev.get("confirm_id") or "",
                                    "confirm": ev.get("confirm") or {},
                                })
                                l2_ndjson_emitted = True
                        elif ev_type == "segment":
                            if stream and not _write_ndjson(ev):
                                client_disconnected = True
                                break
                            if isinstance(ev.get("segment"), dict):
                                _publish_sse(
                                    "turn_segment",
                                    {
                                        "turn_id": turn_id,
                                        "index": int(ev.get("index", 0)),
                                        "segment": dict(ev["segment"]),
                                    },
                                )
                        elif ev_type == "done":
                            done_event = ev
                            break
            except LLMClientError as e:
                route_lbl = "/api/chat/stream" if stream else "/api/chat"
                print(
                    f"[Studio] {route_lbl} error ({e.error_code}): {redact_secrets(e.detail, cfg.api_key)}",
                    flush=True,
                )
                _send_err(e.status_code, e.to_response_dict())
                return
            except Exception as e:
                route_lbl = "/api/chat/stream" if stream else "/api/chat"
                detail = redact_secrets(f"Unexpected chat error: {e}", extra_secret=cfg.api_key)
                print(f"[Studio] {route_lbl} unexpected error: {detail}", flush=True)
                _send_err(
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
            finally:
                if gen is not None:
                    with contextlib.suppress(Exception):
                        gen.close()

            # A screenshot can expire independently of the conversation epoch.
            # Close both HTTP modes cleanly without committing a partial turn.
            if _is_turn_aborted() or done_event is None or done_event.get("aborted"):
                if not client_disconnected:
                    abort_obj = {
                        **({"type": "done"} if stream else {}),
                        "ok": False,
                        "aborted": True,
                        **({"turn_id": turn_id} if turn_id else {}),
                        "segments": [],
                        "turn_count": len(store),
                    }
                    if stream:
                        _write_ndjson(abort_obj)
                    else:
                        self._send_json(200, abort_obj, extra_headers=resp_extra_headers or None)
                return

            if client_disconnected:
                return

            if done_event.get("awaiting_confirmation"):
                confirm_card = done_event.get("confirm") or {}
                confirm_id = str(done_event.get("confirm_id") or confirm_card.get("confirm_id") or "")
                trans_seg = done_event.get("transition")
                traces = list(done_event.get("tool_traces") or ())
                if stream and not l2_ndjson_emitted:
                    _write_ndjson({
                        "type": "l2_confirm_required",
                        **({"turn_id": turn_id} if turn_id else {}),
                        "confirm_id": confirm_id,
                        "confirm": confirm_card,
                    })
                suspend_obj = {
                    **({"type": "done"} if stream else {}),
                    "ok": True,
                    "awaiting_confirmation": True,
                    "confirm_id": confirm_id,
                    "confirm": confirm_card,
                    **({"transition": trans_seg} if not stream else {}),
                    "fallback": False,
                    "retried": False,
                    "provider": done_event.get("provider", cfg.provider),
                    "model": done_event.get("model", cfg.model),
                    "model_profile": done_event.get("model_profile", getattr(cfg, "model_profile", DEFAULT_MODEL_PROFILE)),
                    "reasoning_effort": done_event.get("reasoning_effort", getattr(cfg, "reasoning_effort", None)),
                    "segments": ([] if stream else ([trans_seg] if isinstance(trans_seg, dict) else [])),
                    "citations": [],
                    "tool_traces": traces,
                    "costume_action": None,
                    "turn_count": len(store),
                    **({"latency_ms": int(done_event.get("latency_ms", 0))} if stream else {}),
                }
                if turn_id:
                    suspend_obj["turn_id"] = turn_id
                if lease_snap is not None:
                    suspend_obj["audio_lease"] = lease_snap
                    suspend_obj["lease_epoch"] = lease_snap.get("lease_epoch")
                if stream:
                    _write_ndjson(suspend_obj)
                else:
                    self._send_json(200, suspend_obj, extra_headers=resp_extra_headers or None)
                _publish_sse(
                    "l2_confirm_required",
                    {
                        "confirm": confirm_card,
                        "confirm_id": confirm_id,
                        "tool_name": confirm_card.get("tool_name", ""),
                        "title_zh": confirm_card.get("title_zh", ""),
                        "summary_zh": confirm_card.get("summary_zh", ""),
                        "preview_fields": confirm_card.get("preview_fields", []),
                        "expires_at": confirm_card.get("expires_at", 0.0),
                    },
                )
                _publish_sse(
                    "turn_done",
                    {
                        "turn_id": turn_id,
                        "ok": True,
                        "awaiting_confirmation": True,
                        "confirm_id": confirm_id,
                        "confirm": confirm_card,
                        "segments": [],
                        "citations": [],
                        "tool_traces": traces,
                        "user_message": user_msg,
                    },
                )
                return

            done_segments = [dict(seg) for seg in (done_event.get("segments") or ())]
            is_fallback = bool(done_event.get("fallback", False))
            citations = list(done_event.get("citations") or ())
            tool_traces = list(done_event.get("tool_traces") or ())
            final_costume_action = None

            with lock:
                disconnected = (
                    client_disconnected
                    or self._is_client_disconnected()
                    or _is_turn_aborted()
                )
                is_latest = (
                    req_epoch == self._get_chat_epoch()
                    and req_clear_epoch == self._get_memory_clear_epoch()
                )
                should_persist = (not is_fallback) and (not disconnected) and is_latest
                stitched = costume_turn_meta.get("stitched_proactive")
                has_stitched = bool(isinstance(stitched, dict) and stitched.get("segments"))
                reported_turn_count = (
                    min(cfg.max_history_turns, len(store) + (2 if has_stitched else 1))
                    if should_persist
                    else len(store)
                )
                if disconnected:
                    return

                final_costume_action = self._finalize_costume_action_locked(
                    done_event.get("costume_action"),
                    costume_turn_meta,
                    is_fallback=is_fallback,
                    is_latest=is_latest,
                )
                resp_payload = {
                    **({"type": "done"} if stream else {}),
                    "ok": bool(done_event.get("ok", True)),
                    "fallback": is_fallback,
                    "retried": bool(done_event.get("retried", False)),
                    "provider": done_event.get("provider", cfg.provider),
                    "model": done_event.get("model", cfg.model),
                    "model_profile": done_event.get("model_profile", getattr(cfg, "model_profile", DEFAULT_MODEL_PROFILE)),
                    "reasoning_effort": done_event.get("reasoning_effort", getattr(cfg, "reasoning_effort", None)),
                    "segments": done_segments,
                    "citations": citations,
                    "tool_traces": tool_traces,
                    "turn_count": reported_turn_count,
                    "latency_ms": int(done_event.get("latency_ms", 0)),
                    "costume_action": final_costume_action,
                }
                if turn_id:
                    resp_payload["turn_id"] = turn_id
                if lease_snap is not None:
                    resp_payload["audio_lease"] = lease_snap
                    resp_payload["lease_epoch"] = lease_snap.get("lease_epoch")

                if cli_conn is not None and hasattr(cli_conn, "settimeout"):
                    with contextlib.suppress(OSError):
                        cli_conn.settimeout(5.0)
                try:
                    if not should_persist:
                        if stream:
                            _write_ndjson(resp_payload)
                        else:
                            self._send_json(200, resp_payload, extra_headers=resp_extra_headers or None)
                    else:
                        self._reserve_extraction_slot()
                        slot_handed_off = False
                        try:
                            sent_ok = (
                                _write_ndjson(resp_payload)
                                if stream
                                else self._send_json(200, resp_payload, extra_headers=resp_extra_headers or None)
                            )
                            if sent_ok:
                                if has_stitched:
                                    p_src = str(stitched.get("event_type") or stitched.get("source") or "proactive")
                                    p_ctx = str(stitched.get("event_context") or "桌面主动陪伴").strip()[:120]
                                    store.append_turn(
                                        f"[主动陪伴:{p_src}] {p_ctx}",
                                        stitched["segments"],
                                        max_turns=cfg.max_history_turns,
                                    )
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
                finally:
                    if not stream and cli_conn is not None and hasattr(cli_conn, "settimeout"):
                        with contextlib.suppress(OSError):
                            cli_conn.settimeout(getattr(self, "timeout", 15.0))

            turn_completed = True
            if brain is not None and hasattr(brain, "temporal_tracker"):
                with contextlib.suppress(Exception):
                    brain.temporal_tracker.note_turn_completed()
            if hub is not None:
                if not stream:
                    for seg_idx, seg_obj in enumerate(done_segments):
                        _publish_sse(
                            "turn_segment",
                            {"turn_id": turn_id, "index": seg_idx, "segment": dict(seg_obj)},
                        )
                _publish_sse(
                    "turn_done",
                    {
                        "turn_id": turn_id,
                        "ok": resp_payload["ok"],
                        "awaiting_confirmation": False,
                        "fallback": is_fallback,
                        "provider": resp_payload["provider"],
                        "model": resp_payload["model"],
                        "segments": done_segments,
                        "citations": citations,
                        "tool_traces": tool_traces,
                        "costume_action": final_costume_action,
                        "user_message": user_msg,
                    },
                )
                self._apply_costume_action_to_hub(
                    final_costume_action, costume_turn_meta, origin_client_id=origin_cid
                )
        finally:
            if hub is not None and turn_handle is not None:
                hub.end_p0_turn(turn_handle, completed=turn_completed)

    def _read_json_post_body(self, *, allow_empty=False, max_bytes=None):
        limit_bytes = MAX_CHAT_BODY_BYTES if max_bytes is None else int(max_bytes)
        limit_label = "12MB" if limit_bytes >= 1024 * 1024 else "64KB"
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

        if length > limit_bytes:
            self._send_json(
                413,
                {
                    "ok": False,
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "error": f"请求体超过最大允许长度（{limit_label}）。",
                },
            )
            return False, None

        try:
            body = self.rfile.read(length) if length > 0 else b""
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout, OSError):
            return False, None

        if len(body) > limit_bytes:
            self._send_json(
                413,
                {
                    "ok": False,
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "error": f"请求体超过最大允许长度（{limit_label}）。",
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
            if status_code == 200:
                self._publish_memory_updated(
                    "item_upserted",
                    tier=req_obj.get("tier"),
                    item_id=(body.get("item", {}) or {}).get("item_id")
                    if isinstance(body, dict)
                    else None,
                )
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
            if isinstance(res, dict) and res.get("ok"):
                self._publish_memory_updated("consolidated", mode=mode)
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
            if status_code == 200:
                self._publish_memory_updated("undone")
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
            if status_code == 200:
                self._publish_memory_updated(
                    "item_pinned", tier=tier, item_id=item_id, pinned=bool(pinned_raw)
                )
            self._send_json(status_code, body)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to update memory pin: {self._redact_error(e)}",
                },
            )

    # -- Task 9 / Task 10 Frozen SSE, Sync, AgentBrain & Bridge Handlers ----

    def _handle_events_stream_get(self, query, head_only=False):
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
                head_only=head_only,
            )
            return

        if head_only:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("X-Accel-Buffering", "no")
            self._send_cors_headers()
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            return

        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        raw_cid = (qs.get("client_id") or [""])[0].strip()
        raw_kind = (qs.get("client_kind") or [""])[0].strip().lower()
        last_event_id = self.headers.get("Last-Event-ID")
        if last_event_id is None:
            last_event_id = (qs.get("last_event_id") or [None])[0]

        ok_sub, sub_or_err, initial_frames = hub.subscribe(
            raw_cid,
            raw_kind or None,
            last_event_id=last_event_id,
            is_alive_fn=lambda: not self._is_client_disconnected(),
        )
        if not ok_sub:
            err_code = (
                sub_or_err.get("error_code")
                if isinstance(sub_or_err, dict)
                else "SSE_SUBSCRIBE_FAILED"
            )
            http_code = 429 if err_code == "MAX_SSE_SUBSCRIBERS" else 503
            self._send_json(http_code, sub_or_err, force_close=True)
            return

        sub = sub_or_err
        if qs.get("l3_prefetch") == ["1"]:
            sub.l3_prefetch = True
        cli_conn = getattr(self, "connection", None)
        _try_set_tcp_nodelay(cli_conn)
        if cli_conn is not None and hasattr(cli_conn, "settimeout"):
            try:
                cli_conn.settimeout(5.0)
            except OSError:
                pass

        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("X-Accel-Buffering", "no")
            self._send_cors_headers()
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.flush()

            for frame in initial_frames:
                self.wfile.write(hub.format_sse_frame(frame))
            self.wfile.flush()

            last_write_mono = time.monotonic()
            while not hub.shutdown_event.is_set() and not sub.closed:
                if self._is_client_disconnected():
                    break
                hb_interval = max(0.2, float(getattr(hub, "_sse_heartbeat_interval_s", 8.0)))
                elapsed = time.monotonic() - last_write_mono
                wait_s = min(0.5, max(0.05, hb_interval - elapsed))
                try:
                    frame = sub.queue.get(timeout=wait_s)
                except Exception:
                    frame = "EMPTY"

                if hub.shutdown_event.is_set() or sub.closed:
                    break
                if frame is None:
                    break
                if frame != "EMPTY":
                    self.wfile.write(hub.format_sse_frame(frame))
                    self.wfile.flush()
                    last_write_mono = time.monotonic()
                    continue

                if (time.monotonic() - last_write_mono) >= hb_interval:
                    self.wfile.write(hub.format_sse_ping(time.time()))
                    self.wfile.flush()
                    last_write_mono = time.monotonic()
        except (
            BrokenPipeError,
            ConnectionResetError,
            ConnectionAbortedError,
            TimeoutError,
            socket.timeout,
            OSError,
        ):
            pass
        finally:
            hub.unsubscribe(sub)

    def _handle_sync_state_get(self, head_only=False):
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
                head_only=head_only,
            )
            return
        self._send_json(200, hub.get_sync_state(), head_only=head_only)

    def _handle_sync_state_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
            )
            return
        st, body = hub.update_sync_state(
            req_obj,
            origin_client_id=str(req_obj.get("client_id") or ""),
        )
        self._send_json(st, body)

    def _handle_sync_lease_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
            )
            return
        st, body = hub.update_lease(
            client_id=req_obj.get("client_id"),
            client_kind=req_obj.get("client_kind"),
            action=str(req_obj.get("action") or "acquire"),
            reason=str(req_obj.get("reason") or "manual"),
        )
        self._send_json(st, body)

    def _handle_sync_activity_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
            )
            return
        st, body = hub.update_activity(req_obj)
        self._send_json(st, body)

    def _handle_attachments_stage_post(self):
        ok, req_obj = self._read_json_post_body(
            allow_empty=False, max_bytes=MAX_MULTIMODAL_BODY_BYTES
        )
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None or not hasattr(brain, "staging_pool"):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        st, body = brain.staging_pool.stage(req_obj)
        self._send_json(st, body)

    def _handle_chat_interrupt_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=True)
        if not ok:
            return
        hub = self._get_realtime_hub()
        if hub is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
            )
            return
        st, body = hub.interrupt_active_turns(
            client_id=str(req_obj.get("client_id") or ""),
            reason=str(req_obj.get("reason") or "manual_stop"),
        )
        if st == 200:
            self._bump_chat_epoch()
        self._send_json(st, body)

    def _build_l2_fallback_segments(self, *, decision, executed, title_zh, prefer_zh=False):
        clean_title = str(title_zh or "这件事").strip()[:36]
        if decision == "reject":
            zh = f"好吧，既然你喊停了，那「{clean_title}」本大魔法师就先不动手咯！"
            ja = "" if prefer_zh else "わかりました、あなたが止めるなら今は見送っておきますよ！"
            emo, flv = "neutral", "gentle"
        elif executed:
            zh = f"好啦，「{clean_title}」已经顺利替你办妥咯！红魔族大魔法师出手果然可靠吧？"
            ja = "" if prefer_zh else "よし、頼まれた件はばっちり片付けましたよ！紅魔族の天才に任せて正解でしたね！"
            emo, flv = "proud", "smug"
        else:
            zh = f"唔……刚才处理「{clean_title}」时魔力回路有点不顺，暂时没能执行成功呢。"
            ja = "" if prefer_zh else "うぅ……魔力回路の調子が悪くて、うまく処理できませんでした。"
            emo, flv = "shy", "flustered"
        return [
            {
                "ja": ja,
                "zh": zh,
                "emotion": emo,
                "lang": "zh" if prefer_zh else "ja",
                "intensity": "mid",
                "flavor": flv,
            }
        ]

    def _handle_tools_confirm_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "decide_l2_confirmation", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return

        confirm_id = str(req_obj.get("confirm_id") or "").strip()
        decision = str(req_obj.get("decision") or "").strip().lower()
        client_id = str(req_obj.get("client_id") or "").strip()[:64]

        st, res = brain.decide_l2_confirmation(confirm_id, decision, client_id=client_id)
        if st != 200:
            self._send_json(st, res)
            return

        # Lost CAS race or already decided/expired -> immediate idempotent replay (0 side effects)
        if res.get("idempotent_replay"):
            self._send_json(200, res)
            return

        hub = self._get_realtime_hub()
        store = self._get_memory_store()
        lock = self._get_chat_lock()
        client = self._get_llm_client()
        origin_cid = client_id or "server"
        tool_name = str(res.get("tool_name") or "")
        user_msg = str(res.get("user_message") or "").strip()
        model_profile = str(res.get("model_profile") or DEFAULT_MODEL_PROFILE).strip()
        start_clear_epoch = int(res.get("start_clear_epoch", 0))
        executed = bool(res.get("executed", False))
        tool_result = res.get("tool_result") or {}

        lease_snap = None
        lease_headers = None
        if hub is not None:
            if client_id:
                lease_snap = hub.acquire_lease_for_turn(client_id)
                if isinstance(lease_snap, dict) and lease_snap.get("lease_epoch") is not None:
                    lease_headers = {"X-Megumin-Lease-Epoch": str(lease_snap["lease_epoch"])}
            try:
                hub.publish(
                    "l2_confirm_resolved",
                    {
                        "confirm_id": confirm_id,
                        "tool_name": tool_name,
                        "status": res.get("status", decision),
                        "decision": res.get("decision", decision),
                        "executed": executed,
                        "decided_by_client_id": res.get("decided_by_client_id", origin_cid),
                    },
                    origin_client_id=origin_cid,
                )
            except Exception:
                pass
            if executed and tool_name in ("manage_timer_pomodoro", "manage_todo_calendar"):
                try:
                    snap_t = brain.list_timers_and_todos()
                    hub.publish(
                        "timer_updated",
                        {
                            "op": "l2_executed",
                            "tool_name": tool_name,
                            "timers": snap_t.get("timers", []),
                            "todos": snap_t.get("todos", []),
                            "active_timers_count": int(snap_t.get("active_timers_count", 0)),
                        },
                        origin_client_id=origin_cid,
                    )
                    hub.wake_timer_loop()
                except Exception:
                    pass
                if tool_name == "manage_todo_calendar" or (
                    isinstance(tool_result, dict)
                    and isinstance(tool_result.get("timer"), dict)
                    and tool_result["timer"].get("linked_loop_id")
                ):
                    self._publish_memory_updated("l2_tool_executed", tool_name=tool_name)

        # Generate Phase B natural spoken feedback segments
        prefer_zh = False
        if hub is not None and getattr(hub.state, "voice_lang_mode", "auto") == "zh":
            prefer_zh = True
        elif hasattr(store, "get_default_voice_lang"):
            try:
                prefer_zh = store.get_default_voice_lang() == "zh"
            except Exception:
                prefer_zh = False

        fallback_segs = self._build_l2_fallback_segments(
            decision=decision,
            executed=executed,
            title_zh=res.get("title_zh") or tool_name,
            prefer_zh=prefer_zh,
        )
        phase_b_segments = fallback_segs
        provider_name = "local"
        model_name = model_profile
        try:
            try:
                cfg = client.get_runtime_config(model_profile=model_profile)
            except Exception:
                cfg = client.get_runtime_config()
            provider_name = cfg.provider
            model_name = cfg.model
            with lock:
                ctx_msgs = store.get_context_messages(cfg.max_history_turns)
            outcome_summary = json.dumps(tool_result, ensure_ascii=False)[:1200]
            if _AGENT_BRAIN_MOD is not None:
                outcome_summary = _AGENT_BRAIN_MOD.sanitize_agent_text(
                    outcome_summary, max_chars=1200
                )
            lang_hint = (
                '请输出 "lang": "zh", "ja": "" 的中文语音反馈（1~2段）。'
                if prefer_zh
                else '请输出 "lang": "ja" 的日文配音+中文字幕反馈（1~2段）。'
            )
            phase_b_dyn = (
                f"[L2 操作审批结果]\n"
                f"工具：{tool_name}｜事项：{res.get('summary_zh', '')}\n"
                f"用户决定：{decision}｜最终状态：{res.get('status', '')}｜是否执行：{executed}\n"
                f"执行摘要：{outcome_summary}\n"
                f"请完全以惠惠自然口语向用户简短汇报结果（严禁念出任何 URL 链接或 JSON 字段名）。{lang_hint}"
            )
            chat_res = client.chat(
                user_message=user_msg or f"确认操作：{res.get('title_zh', tool_name)}",
                context_messages=ctx_msgs,
                config=cfg,
                dynamic_context=phase_b_dyn,
            )
            if chat_res.ok and not chat_res.fallback and chat_res.segments:
                phase_b_segments = [dict(s) for s in chat_res.segments]
        except Exception:
            cfg = None

        tool_traces = [
            {
                "call_id": confirm_id,
                "tool_name": tool_name,
                "state": "completed" if executed else ("rejected" if decision == "reject" else "degraded"),
                "decision": decision,
                "executed": executed,
            }
        ]

        # Persist (user_message, phase_b_segments) ONLY if memory_clear_epoch has not changed!
        persisted = False
        if user_msg and phase_b_segments:
            with lock:
                cur_clear_epoch = self._get_memory_clear_epoch()
                if cur_clear_epoch == start_clear_epoch:
                    eff_cfg = cfg if cfg is not None else client.get_runtime_config()
                    req_clear_gen = store.get_clear_generation()
                    consolidator = self._get_memory_consolidator()
                    req_ltm_epoch = (
                        int(consolidator.get_memory_epoch())
                        if consolidator is not None
                        and callable(getattr(consolidator, "get_memory_epoch", None))
                        else 0
                    )
                    all_turns = store.get_history()
                    prev_segs = (
                        all_turns[-1].get("segments", ())
                        if all_turns and isinstance(all_turns[-1], dict)
                        else ()
                    )
                    self._reserve_extraction_slot()
                    try:
                        self._persist_chat_turn_async(
                            store,
                            eff_cfg,
                            user_msg,
                            phase_b_segments,
                            prev_segs,
                            cur_clear_epoch,
                            req_clear_gen,
                            req_ltm_epoch=req_ltm_epoch,
                        )
                        persisted = True
                    except Exception:
                        self._release_extraction_slot()

        if hub is not None:
            try:
                for idx, seg in enumerate(phase_b_segments):
                    hub.publish(
                        "turn_segment",
                        {
                            "turn_id": confirm_id,
                            "index": idx,
                            "segment": dict(seg),
                        },
                        origin_client_id=origin_cid,
                    )
                hub.publish(
                    "turn_done",
                    {
                        "turn_id": confirm_id,
                        "ok": True,
                        "awaiting_confirmation": False,
                        "confirm_id": confirm_id,
                        "segments": phase_b_segments,
                        "citations": [],
                        "tool_traces": tool_traces,
                        "user_message": user_msg,
                        "provider": provider_name,
                        "model": model_name,
                        "fallback": False,
                    },
                    origin_client_id=origin_cid,
                )
            except Exception:
                pass

        resp_body = {
            "ok": True,
            "confirm_id": confirm_id,
            "tool_name": tool_name,
            "status": res.get("status", decision),
            "decision": res.get("decision", decision),
            "executed": executed,
            "idempotent_replay": False,
            "user_message": user_msg,
            "segments": phase_b_segments,
            "tool_result": tool_result,
            "tool_traces": tool_traces,
            "citations": [],
            "persisted": persisted,
        }
        if lease_snap is not None:
            resp_body["audio_lease"] = lease_snap
            resp_body["lease_epoch"] = lease_snap.get("lease_epoch")
        self._send_json(200, resp_body, extra_headers=lease_headers)

    def _handle_timers_get(self, query, head_only=False):
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "list_timers_and_todos", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
                head_only=head_only,
            )
            return
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        inc_raw = (qs.get("include_completed") or [""])[0].strip().lower()
        include_completed = inc_raw in ("1", "true", "yes", "on")
        self._send_json(
            200,
            brain.list_timers_and_todos(include_completed=include_completed),
            head_only=head_only,
        )

    def _handle_timers_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        kind = str(req_obj.get("kind") or "").strip().lower()
        target = str(req_obj.get("target") or "").strip().lower()
        is_todo = (
            target == "todo"
            or "todo_id" in req_obj
            or kind in ("todo", "memo", "calendar_event", "reminder_item")
        )
        origin_cid = str(req_obj.get("client_id") or req_obj.get("origin_client_id") or "")
        if is_todo:
            st, res = brain.upsert_todo(req_obj)
        else:
            st, res = brain.upsert_timer(req_obj, origin_client_id=origin_cid)
        if st != 200:
            self._send_json(st, res)
            return

        snap = brain.list_timers_and_todos()
        out = dict(res)
        out["timers"] = snap.get("timers", [])
        out["todos"] = snap.get("todos", [])
        out["active_timers_count"] = int(snap.get("active_timers_count", 0))
        hub = self._get_realtime_hub()
        if hub is not None:
            try:
                hub.publish(
                    "timer_updated",
                    {
                        "op": res.get("op", "upsert"),
                        "timer": res.get("timer"),
                        "todo": res.get("todo"),
                        "timers": out["timers"],
                        "todos": out["todos"],
                        "active_timers_count": out["active_timers_count"],
                    },
                    origin_client_id=origin_cid or "server",
                )
                hub.wake_timer_loop()
            except Exception:
                pass
        if is_todo:
            self._publish_memory_updated("todo_updated")
        self._send_json(200, out)

    def _handle_timers_delete(self, query):
        brain = self._get_agent_brain()
        if brain is None:
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        timer_id = (qs.get("timer_id") or [""])[0].strip()
        todo_id = (qs.get("todo_id") or [""])[0].strip()
        if not timer_id and not todo_id:
            self._send_json(
                400,
                {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "必须提供 timer_id 或 todo_id 查询参数。",
                },
            )
            return

        if timer_id:
            st, res = brain.delete_or_cancel_timer(timer_id)
        else:
            st, res = brain.delete_todo(todo_id)
        if st != 200:
            self._send_json(st, res)
            return

        snap = brain.list_timers_and_todos()
        out = dict(res)
        out["timers"] = snap.get("timers", [])
        out["todos"] = snap.get("todos", [])
        out["active_timers_count"] = int(snap.get("active_timers_count", 0))
        hub = self._get_realtime_hub()
        if hub is not None:
            try:
                hub.publish(
                    "timer_updated",
                    {
                        "op": "deleted",
                        "timer_id": timer_id or None,
                        "todo_id": todo_id or None,
                        "timers": out["timers"],
                        "todos": out["todos"],
                        "active_timers_count": out["active_timers_count"],
                    },
                    origin_client_id="server",
                )
                hub.wake_timer_loop()
            except Exception:
                pass
        if todo_id:
            self._publish_memory_updated("todo_deleted", todo_id=todo_id)
        self._send_json(200, out)

    def _handle_perception_screen_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        if isinstance(req_obj, dict) and "invalidate_scope" in req_obj:
            hub = self._get_realtime_hub()
            if hub is None:
                self._send_json(503, {"ok": False, "error_code": "HUB_UNAVAILABLE"})
                return
            if (req_obj.get("window_changed") is True and req_obj.get("invalidated") is True
                    and req_obj.get("screen_mode") == "L3" and req_obj.get("client_id") == "pet-main"
                    and not req_obj.get("permission_denied") and not req_obj.get("capture_degraded")):
                revoked = hub.invalidate_l3_scope(req_obj["invalidate_scope"], window_changed=True)
            else:
                revoked = hub.invalidate_l3_scope(req_obj["invalidate_scope"])
            if not req_obj.get("invalidated") and not req_obj.get("frontmost_app"):
                self._send_json(200 if revoked else 400,
                                {"ok": bool(revoked), "invalidated": bool(revoked)})
                return
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "record_screen_perception", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        st, body = brain.record_screen_perception(req_obj)
        self._send_json(st, body)

    def _handle_perception_screen_frame_post(self):
        ok, req_obj = self._read_json_post_body(
            allow_empty=False, max_bytes=MAX_MULTIMODAL_BODY_BYTES
        )
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "receive_screen_frame", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        st, body = brain.receive_screen_frame(req_obj)
        self._send_json(st, body)

    def _handle_proactive_trigger_post(self):
        ok, req_obj = self._read_json_post_body(
            allow_empty=False, max_bytes=MAX_MULTIMODAL_BODY_BYTES
        )
        if not ok:
            return
        hub = self._get_realtime_hub()
        if hub is None or not callable(getattr(hub, "handle_proactive_trigger", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "HUB_UNAVAILABLE",
                    "error": "Realtime hub unavailable",
                },
            )
            return
        started = time.monotonic()
        st, body = hub.handle_proactive_trigger(req_obj)
        if isinstance(req_obj, dict) and req_obj.get("screen_mode") == "L3":
            outcome = "published" if body.get("accepted") else (
                "observed" if body.get("skip_reason") == "observed" else "skipped")
            # Allow only server-defined outcomes, bounded numbers and opaque
            # references. No request text, model replies, client IDs or errors.
            def number(key):
                value = body.get(key)
                return value if type(value) is int and 0 <= value < 2**63 else "-"

            def identifier(key, pattern):
                value = body.get(key)
                return value if isinstance(value, str) and re.fullmatch(pattern, value) else "-"

            phase = body.get("outcome")
            if phase not in ("published", "observed", "cancelled", "timeout", "tail_timeout",
                             "tail_error", "failed", "busy"):
                phase = outcome
            print(f"[Studio][L3Dispatch] status={outcome} seq={number('event_seq')} "
                  f"elapsed_ms={round(1000*(time.monotonic()-started))} outcome={phase} "
                  f"observation_id={identifier('observation_id', '[a-fA-F0-9-]{32,36}')} "
                  f"utterance_id={identifier('utterance_id', 'pro_[0-9a-f]{16}')} "
                  f"failure_stage={identifier('failure_stage', 'before_request|before_first|after_first')} "
                  f"caption_count={number('caption_count')} first_segment_ms={number('first_segment_ms')} "
                  f"should_speak={body.get('should_speak') is True} "
                  f"target={bool(body.get('audio_target_client_id'))}", flush=True)
        self._send_json(st, body)

    def _handle_eventkit_sync_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "sync_eventkit_snapshot", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        st, body = brain.sync_eventkit_snapshot(req_obj)
        self._send_json(st, body)

    def _handle_eventkit_callback_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        brain = self._get_agent_brain()
        if brain is None or not callable(getattr(brain, "receive_eventkit_callback", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                },
            )
            return
        st, body = brain.receive_eventkit_callback(req_obj)
        self._send_json(st, body)

    def _handle_memory_habit_hint_post(self):
        ok, req_obj = self._read_json_post_body(allow_empty=False)
        if not ok:
            return
        consolidator = self._get_memory_consolidator()
        if consolidator is None or not callable(getattr(consolidator, "upsert_habit_hint", None)):
            self._send_json(
                503,
                {
                    "ok": False,
                    "error_code": "LTM_UNAVAILABLE",
                    "error": "长期记忆模块未就绪。",
                },
            )
            return
        try:
            st, body = consolidator.upsert_habit_hint(
                req_obj,
                store=self._get_memory_store(),
            )
            if st >= 400 and isinstance(body, dict) and "error" not in body:
                body = dict(body)
                body["error"] = body.get("detail") or body.get("error_code") or "request failed"
            if st == 200:
                self._publish_memory_updated(
                    "habit_hint",
                    upserted=body.get("upserted", 0) if isinstance(body, dict) else 0,
                )
            self._send_json(st, body)
        except Exception as e:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": f"failed to upsert habit hint: {self._redact_error(e)}",
                },
            )

    @contextlib.contextmanager
    def _watch_sbv2_disconnect(self, sock):
        """Interrupt blocked HTTP reads, including prefetch and chunked framing reads."""
        finished = threading.Event()

        def watch():
            while not finished.wait(0.04):
                if self._is_client_disconnected():
                    with contextlib.suppress(OSError):
                        sock.shutdown(socket.SHUT_RDWR)
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            finished.set()
            watcher.join()  # never let an old request shut down a recycled socket

    def _try_sbv2(self, body, *, stream):
        """Return False only when Qwen can still take over without double playback."""
        port = SBV2_STATE["port"]
        if port is None:
            return False
        try:
            payload = json.loads(body)
        except (ValueError, TypeError):
            return False
        if not isinstance(payload, dict) or str(payload.get("lang")).strip().lower() not in (
            "ja", "jp", "japanese",
        ):
            return False

        host = "127.0.0.1"
        path = "/synth_stream" if stream else "/synth"
        _try_set_tcp_nodelay(getattr(self, "connection", None))
        committed = False
        # Use the same loopback pool as LOCAL_OPENER, without buffering NDJSON in
        # its urllib adapter. Only fully drained responses may go back to the pool.
        for attempt in range(2):
            if attempt:
                # A peer can still close between select() and request(). Reconnect
                # directly and verify its identity again, even with more idle sockets.
                conn, reused = http.client.HTTPConnection(host, port, timeout=0.25), False
            else:
                conn, reused = _LOCAL_QWEN_POOL._checkout(host, port, timeout=0.25, check_idle=True)
            reusable = False
            try:
                if conn.sock is None:
                    conn.connect()
                _try_set_tcp_nodelay(conn.sock)
                # Check identity once per live socket before sending dialogue, even
                # when a different service takes over the port after startup.
                if not getattr(conn, "_sbv2_verified", False):
                    conn.request("GET", "/health")
                    with conn.getresponse() as health:
                        if (health.status != 200 or health.will_close
                                or not _is_sbv2_worker(json.loads(health.read()))):
                            raise ValueError("unexpected SBV2 service")
                    conn._sbv2_verified = True
                conn.sock.settimeout(10.0)
                with self._watch_sbv2_disconnect(conn.sock):
                    conn.request("POST", path, body=body, headers={
                        "Content-Type": "application/json", "Connection": "keep-alive",
                    })
                    with conn.getresponse() as resp:
                        if resp.status != 200:
                            if resp.length is not None and resp.length <= 8192:
                                resp.read()
                            raise ValueError(f"HTTP {resp.status}")
                        # Defer downstream headers until there is real audio. A failed
                        # warmup, empty response or initial error can still fall back.
                        if stream:
                            first = resp.readline()
                            msg = json.loads(first)
                            if (not isinstance(msg, dict) or msg.get("type") != "chunk"
                                    or msg.get("sr") != 44100 or not msg.get("pcm16_b64")):
                                raise ValueError("invalid first SBV2 chunk")
                        else:
                            first = resp.read()
                            if (len(first) <= 44 or first[:4] != b"RIFF" or first[8:12] != b"WAVE"
                                    or int.from_bytes(first[24:28], "little") != 44100):
                                raise ValueError("invalid SBV2 WAV")
                        committed = True
                        self.send_response(200)
                        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8"
                                         if stream else "audio/wav")
                        for key in PROXY_WAV_HEADERS:
                            val = resp.getheader(key)
                            if val is not None:
                                self.send_header(key, val)
                        self.send_header("Cache-Control", "no-store")
                        self._send_cors_headers()
                        if stream:
                            self.send_header("X-Accel-Buffering", "no")
                            self.close_connection = True
                        else:
                            self.send_header("Content-Length", str(len(first)))
                        self._send_connection_header(force_close=stream)
                        self.end_headers()
                        self.wfile.write(first)
                        self.wfile.flush()
                        if stream:
                            for line in resp:
                                self.wfile.write(line)
                                self.wfile.flush()
                        reusable = not resp.will_close
                return True
            except (OSError, http.client.HTTPException, ValueError) as exc:
                if self._is_client_disconnected():
                    return True
                if committed:
                    self.close_connection = True
                    print(f"[Studio] SBV2 :{port}{path} interrupted, no replay.", flush=True)
                    return True
                if reused and not attempt and isinstance(exc, (ConnectionError, http.client.BadStatusLine)):
                    continue
                reason = type(exc).__name__
                if isinstance(exc, ValueError) and str(exc).startswith("HTTP "):
                    reason = str(exc)
                print(f"[Studio] SBV2 :{port}{path} unavailable ({reason}), "
                      f"falling back to Qwen :{WORKER_STATE['port']}.", flush=True)
                return False
            finally:
                if reusable:
                    _LOCAL_QWEN_POOL._checkin(host, port, conn)
                else:
                    conn.close()

    def _guard_and_strip_tts_lease(self, body: bytes, *, is_stream: bool = False):
        """Dual-channel TTS audio_owner lease guard (HTTP headers OR JSON body) + dynamic param tuning.

        Returns `(allowed: bool, forward_body: bytes)`. When `allowed` is False, a structured
        `409 AUDIO_LEASE_STALE` response has already been sent without touching either worker.
        Legacy calls carrying no lease headers and no `client_id`/`lease_epoch` pass through untouched.
        """
        hdr_cid = (self.headers.get("X-Megumin-Client-Id") or "").strip()
        hdr_epoch_raw = self.headers.get("X-Megumin-Lease-Epoch")
        hdr_epoch = hdr_epoch_raw.strip() if isinstance(hdr_epoch_raw, str) else ""

        parsed_obj = None
        body_cid = None
        body_epoch = None
        if body:
            try:
                cand = json.loads(body.decode("utf-8"))
                if isinstance(cand, dict):
                    parsed_obj = cand
                    if "client_id" in cand or "lease_epoch" in cand:
                        body_cid = cand.get("client_id")
                        body_epoch = cand.get("lease_epoch")
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed_obj = None

        eff_cid = hdr_cid if hdr_cid else (
            str(body_cid).strip() if body_cid is not None else ""
        )
        eff_epoch = hdr_epoch if hdr_epoch != "" else (
            body_epoch if body_epoch is not None else None
        )

        if eff_cid or eff_epoch is not None:
            hub = self._get_realtime_hub()
            if hub is not None and callable(getattr(hub, "validate_tts_lease", None)):
                ok_lease, err_payload = hub.validate_tts_lease(
                    client_id=eff_cid or None,
                    lease_epoch=eff_epoch,
                )
                if not ok_lease:
                    self._send_json(
                        409,
                        err_payload
                        or {
                            "ok": False,
                            "error_code": "AUDIO_LEASE_STALE",
                            "error": "audio lease preempted",
                            "preempted_by_other": True,
                            "owner_client_id": "",
                            "lease_epoch": 0,
                        },
                        force_close=True,
                    )
                    return False, body

        if isinstance(parsed_obj, dict):
            tuned = _normalize_qwen_synth_payload(parsed_obj, is_stream=is_stream)
            return True, json.dumps(tuned, ensure_ascii=False).encode("utf-8")
        return True, body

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

        if path == "/api/chat/interrupt":
            self._handle_chat_interrupt_post()
            return

        if path == "/api/sync/state":
            self._handle_sync_state_post()
            return

        if path == "/api/sync/lease":
            self._handle_sync_lease_post()
            return

        if path == "/api/sync/activity":
            self._handle_sync_activity_post()
            return

        if path == "/api/attachments/stage":
            self._handle_attachments_stage_post()
            return

        if path == "/api/tools/confirm":
            self._handle_tools_confirm_post()
            return

        if path == "/api/timers":
            self._handle_timers_post()
            return

        if path == "/api/perception/screen":
            self._handle_perception_screen_post()
            return

        if path == "/api/perception/screen_frame":
            self._handle_perception_screen_frame_post()
            return

        if path == "/api/proactive/trigger":
            self._handle_proactive_trigger_post()
            return

        if path == "/api/bridge/eventkit/sync":
            self._handle_eventkit_sync_post()
            return

        if path == "/api/bridge/eventkit/callback":
            self._handle_eventkit_callback_post()
            return

        if path == "/api/memory/activities":
            return self._handle_activities(post=True)
        if path == "/api/memory/clear":
            self._handle_memory_clear_post()
            return

        if path == "/api/memory/habit_hint":
            self._handle_memory_habit_hint_post()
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
            try:
                self._proxy_json_post("/precision", body, timeout=180)
            finally:
                _invalidate_qwen_health_cache(wport)
            return

        if path in ("/api/engine/qwen/load", "/api/engine/qwen/unload"):
            action = path.rsplit("/", 1)[-1]
            try:
                self._proxy_json_post(f"/{action}", body, timeout=240)
            finally:
                _invalidate_qwen_health_cache(wport)
            return

        if path == "/api/synth/qwen/stream":
            lease_ok, body = self._guard_and_strip_tts_lease(body, is_stream=True)
            if not lease_ok or self._try_sbv2(body, stream=True):
                return
            cli_conn = getattr(self, "connection", None)
            _try_set_tcp_nodelay(cli_conn)
            with _track_active_qwen_request():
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
                    use_read1 = callable(getattr(resp, "read1", None))
                    pending_buf = bytearray()
                    need_buf_probe = True
                    is_chunked = bool(getattr(resp, "chunked", False))
                    while True:
                        if self._is_client_disconnected():
                            client_aborted = True
                            break
                        fp = getattr(resp, "fp", None)
                        has_buffered = False
                        if need_buf_probe and fp is not None and hasattr(fp, "peek"):
                            sock = getattr(conn, "sock", None) or getattr(
                                getattr(fp, "raw", None), "_sock", None
                            )
                            if (
                                sock is not None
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
                        if use_read1:
                            chunk = resp.read1(65536)
                            # Non-chunked read1(65536) drains user-space BufferedReader in one shot,
                            # eliminating per-line setblocking/settimeout syscall churn.
                            need_buf_probe = is_chunked
                            if not chunk:
                                if pending_buf:
                                    self.wfile.write(bytes(pending_buf))
                                    self.wfile.flush()
                                    pending_buf.clear()
                                break
                            pending_buf.extend(chunk)
                            nl_idx = pending_buf.rfind(b"\n")
                            if nl_idx >= 0:
                                self.wfile.write(bytes(pending_buf[: nl_idx + 1]))
                                self.wfile.flush()
                                del pending_buf[: nl_idx + 1]
                        else:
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
            lease_ok, body = self._guard_and_strip_tts_lease(body, is_stream=False)
            if not lease_ok or self._try_sbv2(body, stream=False):
                return
            req = urllib.request.Request(
                f"http://127.0.0.1:{wport}/synth",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            headers_sent = False
            with _track_active_qwen_request():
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
                    try:
                        raw = e.read()
                    finally:
                        with contextlib.suppress(Exception):
                            e.close()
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
    try:
        sbv2_port = int(os.environ.get("SBV2_PORT", "18762"))
    except ValueError:
        sbv2_port = 0
    ensure_sbv2_worker(sbv2_port if sbv2_port != args.port else 0,
                       autostart=os.environ.get("SBV2_AUTOSTART", "1") != "0")
    try:
        asr_port = int(os.environ.get("MEGUMIN_VIDEO_ASR_PORT", os.environ.get("VIDEO_ASR_PORT", "18763")))
    except ValueError:
        asr_port = 0
    ensure_video_asr_worker(
        asr_port if asr_port != args.port else 0,
        autostart=os.environ.get("VIDEO_ASR_AUTOSTART", "1") != "0",
    )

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
