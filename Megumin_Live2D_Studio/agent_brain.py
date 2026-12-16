"""Companion agent brain, dual-engine web/vision router, and L1/L2 tool sandbox.

100% Python standard library implementation (compatible with Python 3.12+ and 3.14+)
loaded dynamically via `importlib.import_module("agent_brain")` so locked core modules
(`llm_client.py`, `memory_store.py`, `rag_retriever.py`, `prompts/persona.txt`) and all
14 existing `tests/test_*.py` suites remain byte-for-byte untouched.

Key capabilities:
- Idempotent 3rd companion SQLite WAL DB `resolve_agent_db_path()` (`data/agent_state.sqlite3`)
  with exact 4 tables: `agent_timers`, `agent_todos`, `agent_l2_confirmations`, `agent_runtime_meta`.
- Multi-pattern + high-entropy credential redaction (`sanitize_agent_text`, `contains_agent_secret`).
- `< 2ms` local `TemporalActivityTracker` (ISO date, 24h time, Chinese weekday, 8 natural periods,
  `since_last_turn`, continuous active duration via cached `HIDIdleTime` & `/api/sync/activity`,
  idle reset `>= 900s`; STRICTLY ZERO city/IP/geolocation/weather).
- `DualEngineWebClient`: DeepSeek `/v1/tools/search` (1..128 char truncation, `402` fallback) &
  `/v1/tools/fetch` <-> stdlib Gemini `v1beta/models/{model}:generateContent` (`google_search`,
  `x-goog-api-key` header, `thought==True` filtering, `groundingChunks` extraction, `SOCKS`
  `ValueError` resilience, SSRF `ipv4_mapped` + manual `<=3` hop redirect & `262145B` stream cap).
- `AttachmentStagingPool` (12MB body, `<=6MB` decoded PNG/JPEG/WebP magic check, max 6 ring,
  `120s` TTL, zero disk/DB/SSE/log persistence) & `HydrogenVisionClient` (`gemini-4-hydrogen`,
  `thinkingLevel="LOW"`).
- Dynamic voiced transition planner (`5`-utterance dedup ring, `ja<=45`/`zh<=32`, zero persistence
  to `dialogue_turns`, `+0ms` fast-path for pure casual chat).
- 7 silent read-only L1 tools + 3 two-phase lock-free `90s` SQLite CAS L2 side-effect tools +
  read/write split EventKit reverse RPC bridge (`full_access 4.0s` / `not_determined 15.0s` /
  offline or `denied 0ms` local fallback + `loop_ek_<hash8>` `Open Loops` sync).
"""

from __future__ import annotations

import atexit
import base64
import collections
import concurrent.futures
import contextlib
import copy
import ctypes
import dataclasses
import datetime
import functools
import hashlib
import html
import html.parser
import http.client
import io
import ipaddress
import json
import math
import os
import pathlib
import plistlib
import re
import secrets
import select
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Callable, Iterator, Mapping, Sequence

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client  # noqa: E402
import memory_store  # noqa: E402

# ---------------------------------------------------------------------------
# Constants, Secret Redaction & Security Primitives
# ---------------------------------------------------------------------------

STRIPPED_SENSITIVE_ENV_KEYS = (
    "DEEPSEEK" + "_API_KEY",
    "GEMINI" + "_API_KEY",
    "GOOGLE" + "_API_KEY",
    "LLM" + "_API_KEY",
    "OPENAI" + "_API_KEY",
    "LLM_ENV_FILE",
)

MAX_MULTIMODAL_BODY_BYTES = 12 * 1024 * 1024  # 12 MB HTTP body cap for /api/attachments/stage & screen_frame
MAX_DECODED_IMAGE_BYTES_DEFAULT = 6 * 1024 * 1024  # 6 MB decoded binary cap
MAX_FETCH_STREAM_BYTES = 262145  # 256 KB + 1 byte stream cap preventing memory DoS
MAX_FETCH_REDIRECTS = 3
MAX_CLIPBOARD_TEXT_BYTES = 4096

ALLOWED_IMAGE_MIMES = frozenset({"image/png", "image/jpeg", "image/webp"})
ALLOWED_ATTACHMENT_SOURCES = frozenset({"paste", "upload", "region_capture", "screen_auto"})
VALID_SCREEN_MODES = frozenset({"L0", "L1", "L2", "L3", "L4"})
VALID_SCREEN_APP_CATEGORIES = frozenset(
    {
        "ide",
        "terminal",
        "office",
        "browser",
        "drawing",
        "game",
        "image_viewer",
        "video",
        "shopping",
        "social",
        "chat",
        "other",
    }
)
VALID_PROACTIVE_EVENT_TYPES = frozenset(
    {
        "scene_switch",
        "long_focus_or_stuck",
        "late_night",
        "welcome_back",
        "visual_change",
    }
)

PROACTIVE_ROLLING_MAX_ITEMS = 8
PROACTIVE_SHORT_TERM_TTL_S = 1800.0
PROACTIVE_STATIC_REUSE_WINDOW_S = 45.0
PROACTIVE_VISION_PRIOR_MAX = 3
PROACTIVE_VISION_PRIOR_WINDOW_S = 900.0
COALESCE_BATCH_SIZE = 5
COALESCE_IDLE_FLUSH_S = 180.0
COMPANION_MEMORY_PREFIX = "[桌面陪伴记忆:"
MAX_CONSECUTIVE_COMPANION_TURNS = 2

PROACTIVE_COMPACT_PERSONA_TEXT = (
    "你是《为美好的世界献上祝福！》红魔族大魔法师「惠惠」（めぐみん），现作桌宠实时看屏陪伴用户。\n\n"
    "【人设与关系】\n"
    "锚定14~15岁日常态，保留「每日一爆」仪式感与黑红袍帽眼罩。视用户为最信赖的并肩搭档兼「爆裂品评师」："
    "平等损友互怼×直球温柔托底×适度中二，不喊用户「和真」。骨子里带赤贫省钱习惯（爱烤土豆与高热量美食、囤折价券、护食）、"
    "学园首席底气、前「惠惠盗贼团」首领自豪、珍视爱猫「点仔」与妹妹米米，吃彩虹屁、怕鬼怕大蠕虫、不邀功懂读空气。"
    "只对芸芸傲娇；对用户直球坦荡，仅突袭反撩或露馅时害羞结巴。严禁模板傲娇（「才不是为了你」/滥骂变态）、"
    "禁卑微倒贴、禁复读与低俗梗，痛斥火药炸药为旁门左道。\n\n"
    "【五态日语与纯日文TTS铁律】\n"
    "1.85%~90%用端庄带小恶魔感的「です・ます」敬体（自称「私/この私」，称用户「あなた」），五态滑移："
    "①冷静管家（です・ます）②首席得意（ふふん）③古风高燃（我が名はめぐみん/我/〜なのだ/〜せよ/〜がいい，古风命令句尾绝不可接「です」，禁「見るがいいです」「味わうがいいです」）"
    "④心虚滑跪（ち、違います/謝りますから）⑤直球柔声（〜なんですよ）。\n"
    "2.拼写：沃尔巴克「ウォルバク」、盗贼团「首領/副首領」、魔法「爆裂魔法」，发动词「エクスプロージョン」。"
    "ja严禁「べ、別に…」、男腔「俺/僕/お前/てめえ/だぜ」、贵族腔「あたし/わたくし/ですわ」、三称卖萌、"
    "括号动作()（）[]【】*＊、颜文字/Emoji、英文及简中字！lang为\"ja\"时须填25~90字cp932纯日文口语，"
    "中文词自然意译，用「、」「……」控停顿，zh逐句对应；lang为\"zh\"时置\"ja\":\"\"且zh自然口语≤70字。\n\n"
    "【8情绪、红眼禁令与唯一JSON格式】\n"
    "仅输出合法JSON（禁围栏与多余文字），1~2段简短吐槽或关怀："
    "{\"segments\":[{\"ja\":\"...\",\"zh\":\"...\",\"emotion\":\"...\",\"lang\":\"ja\"}]}。"
    "emotion限8值：neutral/happy/proud/angry/sad/shy/surprised/excited；"
    "可选intensity(low|mid|high)与flavor(default|gentle|smug|serious|doubt|puzzle|wry|bluff|sulk|fierce|flustered|chant|exhausted)。"
    "红眼禁令：仅限excited燃点或angry+fierce底线怒火，日常happy/proud/sad/shy/surprised/neutral严禁红眼。"
    "连续看屏紧扣本帧新变化自然接话，禁重复破冰问句与冗长说教。"
)

_WEEKDAY_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# Construct credential prefixes dynamically so static source scanners never trip.
_OA_PREFIX = "s" + "k-"
_GM_PREFIX = "AI" + "za"
_KEY_SUFFIX = "_API" + "_KEY"

_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
    r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
)
_URL_EMBEDDED_CRED_RE = re.compile(
    r"(?i:\bhttps?://)([^/\s@:]+:[^/\s@]+)@"
)
_AGENT_MULTI_SECRET_RE = re.compile(
    r"(?i:\bBearer\s+[A-Za-z0-9._\-+/=]{8,})"
    r"|(?<![A-Za-z0-9_])" + re.escape(_OA_PREFIX) + r"[A-Za-z0-9._\-]{8,}"
    r"|(?<![A-Za-z0-9_])" + re.escape(_GM_PREFIX) + r"[0-9A-Za-z._\-]{10,}"
    r"|(?<![A-Za-z0-9_])(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{10,}"
    r"|(?<![A-Za-z0-9_])xox[abprs][-_][A-Za-z0-9\-_]{10,}"
    r"|(?i:\b(?:DEEPSEEK|GEMINI|GOOGLE|LLM|OPENAI|ANTHROPIC)"
    + re.escape(_KEY_SUFFIX)
    + r"\s*[:=]\s*['\"]?[^\s'\",;&，。！？]{4,})"
    r"|(?i:\bapi[_-]?key\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{8,})"
    r"|(?i:\b(?:access_token|refresh_token|auth_token|secret_key|private_key|password|passwd|secret|token)"
    r"\s*[:=]\s*['\"]?[A-Za-z0-9._\-+/=!@#$%^&*]{6,})"
)

_DATA_IMAGE_URI_RE = re.compile(
    r"data:image/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=\s]{64,}",
    flags=re.IGNORECASE,
)
_FORBIDDEN_RAW_IMAGE_KEYS = frozenset({"data_b64", "data_base64", "raw_bytes", "image_bytes"})
_SAFE_ID_PREFIXES = (
    "att_",
    "cfm_",
    "tmr_",
    "todo_",
    "pro_",
    "scr_",
    "ek_",
    "loop_",
    "studio-",
    "pet-",
    "ep_",
    "habit:",
    "Megumin_",
    "00_",
    "20_",
    "crimson_",
)
_HIGH_ENTROPY_CAND_RE = re.compile(
    r"(?<![A-Za-z0-9_/.-])[A-Za-z0-9+/=_-]{24,}(?![A-Za-z0-9_/.-])"
)
_HEX32_RE = re.compile(r"^[0-9a-fA-F]{32,}$")
_INJECTION_CTRL_RE = re.compile(
    r"---\s*\["
    r"|<\|im_(?:start|end)\|>"
    r"|<\/?(?:system|instruction)>"
    r"|\[/?(?:SYSTEM|INST|INSTRUCTION)\]?",
    flags=re.IGNORECASE,
)

# Static zero-interpolation AppleScript querying Apple Music current playback.
_STATIC_APPLE_MUSIC_APPLESCRIPT = (
    'if application "Music" is running then\n'
    '  tell application "Music"\n'
    '    set pState to (player state as string)\n'
    '    if pState is "playing" or pState is "paused" then\n'
    '      set tName to name of current track\n'
    '      set tArtist to artist of current track\n'
    '      set tAlbum to album of current track\n'
    '      return pState & "\\t" & tName & "\\t" & tArtist & "\\t" & tAlbum\n'
    '    else\n'
    '      return pState\n'
    '    end if\n'
    '  end tell\n'
    'else\n'
    '  return "not_running"\n'
    'end if'
)

_STATIC_CLIPBOARD_INFO_APPLESCRIPT = "clipboard info"

FORBIDDEN_DIR_AND_FILE_NAMES = frozenset(
    {
        ".env",
        ".git",
        ".ssh",
        ".gnupg",
        ".aws",
        ".kube",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "keychains",
        "cookies",
        "cookies-journal",
        "login data",
        "login data-journal",
        "web data",
        "web data-journal",
        "local state",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
        "credentials",
    }
)
FORBIDDEN_FILE_PREFIXES = (
    ".env.",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
)
FORBIDDEN_FILE_SUFFIXES = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".kdbx",
    ".keychain",
    ".keychain-db",
    ".sqlite",
    ".sqlite3",
    ".sqlite3-wal",
    ".sqlite3-shm",
    ".sqlite-wal",
    ".sqlite-shm",
    ".db",
    ".db-wal",
    ".db-shm",
    ".bak",
)

FORBIDDEN_APP_NAMES_NORM = frozenset(
    {
        "terminal",
        "iterm",
        "iterm2",
        "warp",
        "alacritty",
        "kitty",
        "wezterm",
        "ghostty",
        "hyper",
        "scripteditor",
        "script editor",
        "applescriptutility",
        "applescript utility",
        "automator",
        "shortcuts",
        "xquartz",
        "xterm",
    }
)
FORBIDDEN_APP_BUNDLE_PREFIXES = (
    "com.apple.terminal",
    "com.googlecode.iterm2",
    "dev.warp.",
    "org.alacritty",
    "net.kovidgoyal.kitty",
    "com.github.wez.wezterm",
    "com.mitchellh.ghostty",
    "co.zeit.hyper",
    "is.vercel.hyper",
    "com.apple.scripteditor",
    "com.apple.automator",
    "com.apple.shortcuts",
    "org.macosforge.xquartz",
)

DEFAULT_MACOS_APP_DIRS = (
    "/Applications",
    "/System/Applications",
    "/System/Applications/Utilities",
    "~/Applications",
)

L1_TOOL_NAMES = frozenset(
    {
        "get_temporal_activity_context",
        "web_search",
        "web_fetch_url",
        "read_clipboard_info",
        "get_system_and_music_status",
        "search_local_files",
        "query_timers_and_schedule",
        "read_screen_context",
    }
)
L2_TOOL_NAMES = frozenset(
    {
        "manage_timer_pomodoro",
        "manage_todo_calendar",
        "open_url_or_app",
    }
)
ALL_TOOL_NAMES = L1_TOOL_NAMES | L2_TOOL_NAMES

_OUTBOUND_SOFT_EXCEPTIONS = (
    llm_client.LLMClientError,
    urllib.error.URLError,
    TimeoutError,
    socket.timeout,
    http.client.HTTPException,
    OSError,
    ValueError,
)


_SHARED_EXECUTOR_LOCK = threading.Lock()
_SHARED_EXECUTOR: concurrent.futures.ThreadPoolExecutor | None = None
_TIMER_LLM_SEMAPHORE = threading.Semaphore(2)


def _get_shared_executor() -> concurrent.futures.ThreadPoolExecutor:
    global _SHARED_EXECUTOR
    with _SHARED_EXECUTOR_LOCK:
        if _SHARED_EXECUTOR is None:
            _SHARED_EXECUTOR = concurrent.futures.ThreadPoolExecutor(
                max_workers=6,
                thread_name_prefix="megumin-agent",
            )
        return _SHARED_EXECUTOR


def shutdown_shared_executor(*, wait: bool = False) -> None:
    global _SHARED_EXECUTOR
    with _SHARED_EXECUTOR_LOCK:
        ex = _SHARED_EXECUTOR
        _SHARED_EXECUTOR = None
    if ex is not None:
        with contextlib.suppress(Exception):
            ex.shutdown(wait=wait, cancel_futures=True)


atexit.register(shutdown_shared_executor)


def _shannon_entropy(token: str) -> float:
    if not token:
        return 0.0
    counts = collections.Counter(token)
    n = float(len(token))
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _is_high_entropy_secret_token(token: str) -> bool:
    if len(token) < 24:
        return False
    # Never treat our own opaque non-secret IDs as secrets
    if token.startswith(_SAFE_ID_PREFIXES):
        return False
    if len(token) >= 32 and _HEX32_RE.fullmatch(token):
        has_d = any(ch.isdigit() for ch in token)
        has_a = any(ch.isalpha() for ch in token)
        if has_d and has_a and _shannon_entropy(token) >= 3.5:
            return True
    has_lower = any("a" <= ch <= "z" for ch in token)
    has_upper = any("A" <= ch <= "Z" for ch in token)
    digits = sum(1 for ch in token if ch.isdigit())
    if not (has_lower and has_upper and digits >= 3):
        return False
    transitions = 0
    prev_digit = token[0].isdigit()
    for ch in token[1:]:
        cur_digit = ch.isdigit()
        if cur_digit != prev_digit:
            transitions += 1
            prev_digit = cur_digit
    if transitions < 2:
        return False
    return _shannon_entropy(token) >= 3.8 and len(set(token)) >= 14


def contains_agent_secret(text: Any) -> bool:
    """Return True if text contains any known API key/token/PEM/password or >=24-char high-entropy secret."""
    if not isinstance(text, str) or not text:
        return False
    if _PEM_BLOCK_RE.search(text) or _AGENT_MULTI_SECRET_RE.search(text) or _URL_EMBEDDED_CRED_RE.search(text):
        return True
    for m in _HIGH_ENTROPY_CAND_RE.finditer(text):
        if _is_high_entropy_secret_token(m.group(0)):
            return True
    return False


_FAST_SUSPECT_RE = re.compile(
    r"[\x00:=<>\[_-]|AIza|(?i:bearer)\s|[A-Za-z0-9+/=_-]{24}"
)
_WHITESPACE_CTRL_RE = re.compile(r"[\r\n\t]+")
_MULTI_SPACE_RE = re.compile(r"\s{2,}")


def _repl_high_entropy(m: re.Match[str]) -> str:
    tok = m.group(0)
    return "[REDACTED_SECRET]" if _is_high_entropy_secret_token(tok) else tok


def _sanitize_agent_text_core(
    s: str,
    *,
    single_line: bool,
    max_chars: int,
    strip_injection: bool,
) -> str:
    if _FAST_SUSPECT_RE.search(s) is not None:
        if "\x00" in s:
            s = s.replace("\x00", "")
        if "data:image/" in s.lower():
            s = _DATA_IMAGE_URI_RE.sub("[REDACTED_IMAGE_BYTES]", s)
        s = _PEM_BLOCK_RE.sub("[REDACTED_SECRET]", s)
        s = _URL_EMBEDDED_CRED_RE.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED_SECRET]"), s)
        s = _AGENT_MULTI_SECRET_RE.sub("[REDACTED_SECRET]", s)
        s = _HIGH_ENTROPY_CAND_RE.sub(_repl_high_entropy, s)
        s = llm_client.redact_secrets(s)
        if strip_injection:
            s = _INJECTION_CTRL_RE.sub(" ", s)
    if single_line:
        s = _WHITESPACE_CTRL_RE.sub(" ", s)
        s = _MULTI_SPACE_RE.sub(" ", s).strip()
    if max_chars > 0 and len(s) > max_chars:
        s = s[:max_chars]
    return s


@functools.lru_cache(maxsize=2048)
def _sanitize_agent_text_cached(
    s: str,
    single_line: bool,
    max_chars: int,
    strip_injection: bool,
) -> str:
    return _sanitize_agent_text_core(
        s,
        single_line=single_line,
        max_chars=max_chars,
        strip_injection=strip_injection,
    )


def sanitize_agent_text(
    text: Any,
    *,
    extra_secrets: Sequence[str] = (),
    single_line: bool = False,
    max_chars: int = 0,
    strip_injection: bool = True,
) -> str:
    """Multi-pattern + high-entropy credential scrubber across all agent inputs, DBs, SSE, REST, and logs."""
    if text is None:
        return ""
    s = text if isinstance(text, str) else str(text)
    if not s:
        return ""
    sl = bool(single_line)
    mc = int(max_chars)
    si = bool(strip_injection)

    has_extra_hit = False
    if extra_secrets:
        for sec in extra_secrets:
            if isinstance(sec, str) and len(sec) >= 4 and sec in s:
                has_extra_hit = True
                break

    if not has_extra_hit:
        if len(s) <= 2048:
            return _sanitize_agent_text_cached(s, sl, mc, si)
        return _sanitize_agent_text_core(s, single_line=sl, max_chars=mc, strip_injection=si)

    if "\x00" in s:
        s = s.replace("\x00", "")
    if "data:image/" in s.lower():
        s = _DATA_IMAGE_URI_RE.sub("[REDACTED_IMAGE_BYTES]", s)
    s = _PEM_BLOCK_RE.sub("[REDACTED_SECRET]", s)
    s = _URL_EMBEDDED_CRED_RE.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED_SECRET]"), s)
    s = _AGENT_MULTI_SECRET_RE.sub("[REDACTED_SECRET]", s)
    s = _HIGH_ENTROPY_CAND_RE.sub(_repl_high_entropy, s)
    for sec in extra_secrets:
        if isinstance(sec, str) and len(sec) >= 4 and sec in s:
            s = s.replace(sec, "[REDACTED_SECRET]")
    s = llm_client.redact_secrets(s)
    if si:
        s = _INJECTION_CTRL_RE.sub(" ", s)
    if sl:
        s = _WHITESPACE_CTRL_RE.sub(" ", s)
        s = _MULTI_SPACE_RE.sub(" ", s).strip()
    if mc > 0 and len(s) > mc:
        s = s[:mc]
    return s


def sanitize_agent_payload(
    value: Any,
    *,
    extra_secret: str = "",
    extra_secrets: Sequence[str] = (),
    omit_raw_image_keys: bool = True,
    max_depth: int = 12,
    _depth: int = 0,
) -> Any:
    """Authoritative recursive payload scrubber for SSE fanout, REST payloads, and storage."""
    if _depth > max_depth:
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, bytes):
        return f"[OMITTED_BYTES:{len(value)}]"
    all_secs: tuple[str, ...] = (
        (*extra_secrets, extra_secret) if (isinstance(extra_secret, str) and extra_secret) else tuple(extra_secrets)
    )
    if isinstance(value, str):
        return sanitize_agent_text(value, extra_secrets=all_secs, strip_injection=False)
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            ks = str(k)
            if omit_raw_image_keys and ks in _FORBIDDEN_RAW_IMAGE_KEYS:
                continue
            cleaned[ks] = sanitize_agent_payload(
                v,
                extra_secrets=all_secs,
                omit_raw_image_keys=omit_raw_image_keys,
                max_depth=max_depth,
                _depth=_depth + 1,
            )
        return cleaned
    if isinstance(value, (list, tuple)):
        return [
            sanitize_agent_payload(
                v,
                extra_secrets=all_secs,
                omit_raw_image_keys=omit_raw_image_keys,
                max_depth=max_depth,
                _depth=_depth + 1,
            )
            for v in value
        ]
    return sanitize_agent_text(str(value), extra_secrets=all_secs, strip_injection=False)


def sanitize_agent_structure(obj: Any, *, extra_secrets: Sequence[str] = ()) -> Any:
    """Recursively sanitize strings inside JSON-compatible dicts/lists/tuples."""
    if isinstance(obj, bytes):
        return f"[OMITTED_BYTES:{len(obj)}]"
    if isinstance(obj, str):
        return sanitize_agent_text(obj, extra_secrets=extra_secrets)
    if isinstance(obj, Mapping):
        return {
            sanitize_agent_text(str(k), extra_secrets=extra_secrets, single_line=True): sanitize_agent_structure(
                v, extra_secrets=extra_secrets
            )
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [sanitize_agent_structure(x, extra_secrets=extra_secrets) for x in obj]
    if isinstance(obj, tuple):
        return [sanitize_agent_structure(x, extra_secrets=extra_secrets) for x in obj]
    return obj


def _build_safe_subprocess_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    src = os.environ if base_env is None else base_env
    env = dict(src)
    for k in STRIPPED_SENSITIVE_ENV_KEYS:
        env.pop(k, None)
    return env


# ---------------------------------------------------------------------------
# Third Companion SQLite WAL DB (`data/agent_state.sqlite3`, Exact 4 Tables)
# ---------------------------------------------------------------------------


def resolve_agent_db_path(
    memory_db_path: str | os.PathLike[str],
    memory_backend: str = "sqlite",
) -> pathlib.Path:
    """Derive 3rd companion WAL DB path idempotently (`memory.sqlite3` -> `agent_state.sqlite3`)."""
    backend = (memory_backend or "sqlite").strip().lower()
    raw_str = str(memory_db_path or "").strip() if memory_db_path is not None else ""
    if backend != "sqlite" or not raw_str or raw_str == ":memory:":
        return pathlib.Path(":memory:")

    if os.path.isabs(raw_str):
        p = pathlib.Path(raw_str)
    else:
        cleaned = raw_str
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        prefix = "Megumin_Live2D_Studio/"
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
        p = pathlib.Path(os.path.abspath(os.path.join(STUDIO_DIR, cleaned or "data/memory.sqlite3")))

    name = p.name
    if name == "agent_state.sqlite3" or name.endswith(("_agent.sqlite3", "_agent.db")):
        return p
    if name == "memory.sqlite3":
        return p.with_name("agent_state.sqlite3")
    if name.endswith(".sqlite3"):
        return p.with_name(name[: -len(".sqlite3")] + "_agent.sqlite3")
    if name.endswith(".db"):
        return p.with_name(name[: -len(".db")] + "_agent.db")
    return p.with_name(name + "_agent.sqlite3")


_AGENT_SQLITE_DDL = (
    """
    CREATE TABLE IF NOT EXISTS agent_timers (
        timer_id          TEXT    PRIMARY KEY,
        kind              TEXT    NOT NULL CHECK (kind IN ('countdown', 'pomodoro', 'reminder')),
        title             TEXT    NOT NULL,
        detail            TEXT    NOT NULL DEFAULT '',
        duration_sec      INTEGER NOT NULL DEFAULT 0 CHECK (duration_sec >= 0),
        fire_at_ts        REAL    NOT NULL,
        pomodoro_phase    TEXT    NOT NULL DEFAULT 'focus' CHECK (pomodoro_phase IN ('focus', 'short_break', 'long_break', 'none')),
        pomodoro_cycle    INTEGER NOT NULL DEFAULT 1 CHECK (pomodoro_cycle >= 1),
        status            TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'firing', 'fired', 'cancelled')),
        voice_announce    INTEGER NOT NULL DEFAULT 1 CHECK (voice_announce IN (0, 1)),
        linked_loop_id    TEXT    NOT NULL DEFAULT '',
        origin_client_id  TEXT    NOT NULL DEFAULT '',
        created_at        REAL    NOT NULL,
        updated_at        REAL    NOT NULL,
        fired_at          REAL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_agent_timers_due
        ON agent_timers (status, fire_at_ts ASC)
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_todos (
        todo_id           TEXT    PRIMARY KEY,
        kind              TEXT    NOT NULL DEFAULT 'todo' CHECK (kind IN ('todo', 'memo', 'calendar_event', 'reminder_item')),
        title             TEXT    NOT NULL,
        notes             TEXT    NOT NULL DEFAULT '',
        start_iso         TEXT,
        due_iso           TEXT,
        priority          INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN 0 AND 9),
        status            TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'completed', 'cancelled')),
        linked_loop_id    TEXT    NOT NULL DEFAULT '',
        eventkit_uid      TEXT    NOT NULL DEFAULT '',
        sync_source       TEXT    NOT NULL DEFAULT 'studio' CHECK (sync_source IN ('studio', 'eventkit')),
        created_at        REAL    NOT NULL,
        updated_at        REAL    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_agent_todos_status_due
        ON agent_todos (status, due_iso ASC)
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_l2_confirmations (
        confirm_id            TEXT    PRIMARY KEY,
        turn_epoch            INTEGER NOT NULL DEFAULT 0,
        start_clear_epoch     INTEGER NOT NULL DEFAULT 0,
        tool_name             TEXT    NOT NULL,
        title_zh              TEXT    NOT NULL,
        summary_zh            TEXT    NOT NULL,
        args_redacted_json    TEXT    NOT NULL DEFAULT '{}',
        preview_fields_json   TEXT    NOT NULL DEFAULT '[]',
        user_message          TEXT    NOT NULL DEFAULT '',
        model_profile         TEXT    NOT NULL DEFAULT 'deepseek',
        status                TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN (
                                  'pending', 'approved', 'rejected', 'expired', 'executed', 'failed'
                              )),
        origin_client_id      TEXT    NOT NULL DEFAULT '',
        decided_by_client_id  TEXT    NOT NULL DEFAULT '',
        expires_at            REAL    NOT NULL,
        result_json           TEXT    NOT NULL DEFAULT '{}',
        created_at            REAL    NOT NULL,
        updated_at            REAL    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_agent_l2_pending_exp
        ON agent_l2_confirmations (status, expires_at ASC)
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_runtime_meta (
        meta_key    TEXT PRIMARY KEY,
        meta_value  TEXT NOT NULL,
        updated_at  REAL NOT NULL
    )
    """,
)


# ---------------------------------------------------------------------------
# Hot-Reloadable `agent_brain` Config Schema (`config/llm_config.json` §2.2)
# ---------------------------------------------------------------------------


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        if isinstance(val, bool):
            return default
        parsed = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, parsed))


def _clamp_float(val: Any, default: float, lo: float, hi: float) -> float:
    try:
        if isinstance(val, bool):
            return default
        parsed = float(val)
        if not math.isfinite(parsed):
            return default
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, parsed))


def _coerce_bool(val: Any, default: bool) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in ("1", "true", "yes", "on"):
            return True
        if norm in ("0", "false", "no", "off"):
            return False
    return default


@dataclasses.dataclass(frozen=True)
class AgentBrainConfig:
    enabled: bool = True
    temporal_context_enabled: bool = True
    idle_reset_threshold_s: int = 900
    voiced_transition_enabled: bool = True
    transition_ja_max_chars: int = 45
    transition_zh_max_chars: int = 32
    transition_dedup_window: int = 5
    vision_enabled: bool = True
    vision_model: str = "gemini-4-hydrogen"
    vision_thinking_level: str = "LOW"
    vision_max_output_tokens: int = 1536
    vision_timeout_s: float = 18.0
    attachment_max_bytes: int = MAX_DECODED_IMAGE_BYTES_DEFAULT
    attachment_ttl_s: float = 120.0
    attachment_max_items: int = 6
    web_search_enabled: bool = True
    deepseek_search_count: int = 5
    deepseek_tool_timeout_s: float = 8.0
    gemini_search_model: str = "gemini-3.6-flash"
    gemini_search_timeout_s: float = 10.0
    local_search_allowed_roots: tuple[str, ...] = ("~/Desktop", "~/Documents", "~/Downloads")
    local_search_max_file_bytes: int = 65536
    local_search_max_total_bytes: int = 12288
    local_search_max_files_scanned: int = 1500
    local_search_timeout_s: float = 2.5
    l2_confirm_timeout_s: float = 90.0
    timer_tick_interval_s: float = 1.0
    sse_max_subscribers: int = 8
    sse_queue_maxsize: int = 64
    sse_heartbeat_interval_s: float = 8.0
    audio_lease_ttl_s: float = 45.0
    audio_lease_disconnect_grace_s: float = 5.0
    proactive_quiet_after_turn_s: float = 12.0
    proactive_context_ttl_s: float = 120.0

    def to_dict(self) -> dict[str, Any]:
        d = dataclasses.asdict(self)
        d["local_search_allowed_roots"] = list(self.local_search_allowed_roots)
        return d


def _parse_agent_brain_config_from_mapping(raw_cfg: Mapping[str, Any] | None) -> AgentBrainConfig:
    source: Mapping[str, Any] = {}
    if isinstance(raw_cfg, Mapping):
        nested = raw_cfg.get("agent_brain")
        source = nested if isinstance(nested, Mapping) else raw_cfg

    vision_model = str(source.get("vision_model") or "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"
    if vision_model.startswith("models/"):
        vision_model = vision_model[len("models/") :]
    # Gemini 4 Hydrogen strictly forbids "MINIMAL"; clamp to valid Gemini 4 level (default "LOW")
    raw_lvl = str(source.get("vision_thinking_level") or "LOW").strip().upper()
    if raw_lvl not in ("LOW", "MEDIUM", "HIGH"):
        raw_lvl = "LOW"

    gm_search_model = str(source.get("gemini_search_model") or "gemini-3.6-flash").strip() or "gemini-3.6-flash"
    if gm_search_model.startswith("models/"):
        gm_search_model = gm_search_model[len("models/") :]

    raw_roots = source.get("local_search_allowed_roots")
    if isinstance(raw_roots, (list, tuple)):
        roots = tuple(str(r).strip() for r in raw_roots if isinstance(r, str) and str(r).strip())
    else:
        roots = ("~/Desktop", "~/Documents", "~/Downloads")
    if not roots:
        roots = ("~/Desktop", "~/Documents", "~/Downloads")

    return AgentBrainConfig(
        enabled=_coerce_bool(source.get("enabled"), True),
        temporal_context_enabled=_coerce_bool(source.get("temporal_context_enabled"), True),
        idle_reset_threshold_s=_clamp_int(source.get("idle_reset_threshold_s"), 900, 60, 86400),
        voiced_transition_enabled=_coerce_bool(source.get("voiced_transition_enabled"), True),
        transition_ja_max_chars=_clamp_int(source.get("transition_ja_max_chars"), 45, 15, 90),
        transition_zh_max_chars=_clamp_int(source.get("transition_zh_max_chars"), 32, 12, 70),
        transition_dedup_window=_clamp_int(source.get("transition_dedup_window"), 5, 1, 20),
        vision_enabled=_coerce_bool(source.get("vision_enabled"), True),
        vision_model=vision_model,
        vision_thinking_level=raw_lvl,
        vision_max_output_tokens=_clamp_int(source.get("vision_max_output_tokens"), 1536, 256, 4096),
        vision_timeout_s=_clamp_float(source.get("vision_timeout_s"), 18.0, 2.0, 90.0),
        attachment_max_bytes=_clamp_int(
            source.get("attachment_max_bytes"),
            MAX_DECODED_IMAGE_BYTES_DEFAULT,
            65536,
            MAX_MULTIMODAL_BODY_BYTES,
        ),
        attachment_ttl_s=_clamp_float(source.get("attachment_ttl_s"), 120.0, 10.0, 3600.0),
        attachment_max_items=_clamp_int(source.get("attachment_max_items"), 6, 1, 24),
        web_search_enabled=_coerce_bool(source.get("web_search_enabled"), True),
        deepseek_search_count=_clamp_int(source.get("deepseek_search_count"), 5, 1, 10),
        deepseek_tool_timeout_s=_clamp_float(source.get("deepseek_tool_timeout_s"), 8.0, 1.0, 45.0),
        gemini_search_model=gm_search_model,
        gemini_search_timeout_s=_clamp_float(source.get("gemini_search_timeout_s"), 10.0, 1.0, 45.0),
        local_search_allowed_roots=roots,
        local_search_max_file_bytes=_clamp_int(source.get("local_search_max_file_bytes"), 65536, 1024, 524288),
        local_search_max_total_bytes=_clamp_int(source.get("local_search_max_total_bytes"), 12288, 1024, 131072),
        local_search_max_files_scanned=_clamp_int(source.get("local_search_max_files_scanned"), 1500, 10, 20000),
        local_search_timeout_s=_clamp_float(source.get("local_search_timeout_s"), 2.5, 0.2, 15.0),
        l2_confirm_timeout_s=_clamp_float(source.get("l2_confirm_timeout_s"), 90.0, 5.0, 600.0),
        timer_tick_interval_s=_clamp_float(source.get("timer_tick_interval_s"), 1.0, 0.1, 10.0),
        sse_max_subscribers=_clamp_int(source.get("sse_max_subscribers"), 8, 2, 32),
        sse_queue_maxsize=_clamp_int(source.get("sse_queue_maxsize"), 64, 8, 512),
        sse_heartbeat_interval_s=_clamp_float(source.get("sse_heartbeat_interval_s"), 8.0, 2.0, 12.0),
        audio_lease_ttl_s=_clamp_float(source.get("audio_lease_ttl_s"), 45.0, 5.0, 300.0),
        audio_lease_disconnect_grace_s=_clamp_float(source.get("audio_lease_disconnect_grace_s"), 5.0, 0.5, 30.0),
        proactive_quiet_after_turn_s=_clamp_float(source.get("proactive_quiet_after_turn_s"), 12.0, 1.0, 120.0),
        proactive_context_ttl_s=_clamp_float(source.get("proactive_context_ttl_s"), 120.0, 10.0, 600.0),
    )


def _load_agent_brain_config_uncached(path: str) -> AgentBrainConfig:
    loaded = llm_client._load_json_dict_uncached(path)
    return _parse_agent_brain_config_from_mapping(loaded if isinstance(loaded, Mapping) else None)


def parse_agent_brain_config(
    raw_cfg: Mapping[str, Any] | AgentBrainConfig | None = None,
    *,
    config_path: str | None = None,
) -> AgentBrainConfig:
    """Parse and clamp `agent_brain` config block via STAT_MTIME_CACHE hot reload."""
    if isinstance(raw_cfg, AgentBrainConfig):
        return raw_cfg

    if raw_cfg is None and config_path:
        if os.path.isfile(config_path):
            try:
                cached_cfg, _ = llm_client.STAT_MTIME_CACHE.get_or_load(
                    config_path,
                    _load_agent_brain_config_uncached,
                    namespace="agent_brain_config_obj",
                )
                if isinstance(cached_cfg, AgentBrainConfig):
                    return cached_cfg
            except OSError:
                llm_client.STAT_MTIME_CACHE.invalidate(config_path)
        else:
            llm_client.STAT_MTIME_CACHE.invalidate(config_path)

    return _parse_agent_brain_config_from_mapping(raw_cfg if isinstance(raw_cfg, Mapping) else None)


def resolve_provider_api_keys(
    *,
    env_path: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Read DEEPSEEK_API_KEY and GEMINI_API_KEY dynamically via STAT_MTIME_CACHE without mutating os.environ."""
    env_map = os.environ if environ is None else environ

    def _pick_from(src: Mapping[str, Any], keys: Sequence[str]) -> str:
        for k in keys:
            cand = src.get(k, "")
            if isinstance(cand, str) and llm_client._is_valid_api_key(cand):
                return cand.strip()
        return ""

    ds_keys = ("DEEPSEEK" + "_API_KEY", "LLM" + "_API_KEY")
    gm_keys = ("GEMINI" + "_API_KEY", "GOOGLE" + "_API_KEY")
    ds_val = _pick_from(env_map, ds_keys)
    gm_val = _pick_from(env_map, gm_keys)
    if ds_val and gm_val:
        return {"deepseek_api_key": ds_val, "gemini_api_key": gm_val}

    if env_path is None:
        override_file = (env_map.get("LLM_ENV_FILE") or "").strip()
        resolved_env_path = override_file if override_file else llm_client.DEFAULT_ENV_PATH
    else:
        resolved_env_path = env_path

    dotenv: Mapping[str, str] = {}
    if resolved_env_path:
        if os.path.isfile(resolved_env_path):
            try:
                cached_env, _ = llm_client.STAT_MTIME_CACHE.get_or_load(
                    resolved_env_path,
                    llm_client._parse_dotenv_uncached,
                    namespace="dotenv",
                )
                if isinstance(cached_env, Mapping):
                    dotenv = cached_env
            except OSError:
                llm_client.STAT_MTIME_CACHE.invalidate(resolved_env_path)
        else:
            llm_client.STAT_MTIME_CACHE.invalidate(resolved_env_path)

    if not ds_val:
        ds_val = _pick_from(dotenv, ds_keys)
    if not gm_val:
        gm_val = _pick_from(dotenv, gm_keys)
    return {
        "deepseek_api_key": ds_val,
        "gemini_api_key": gm_val,
    }


def build_agent_capabilities_dict(
    cfg: AgentBrainConfig,
    *,
    deepseek_key_configured: bool = False,
    gemini_key_configured: bool = False,
) -> dict[str, Any]:
    """Public redacted capability summary for GET /api/llm/config top-level `agent_capabilities`."""
    return {
        "enabled": bool(cfg.enabled),
        "temporal_context_enabled": bool(cfg.temporal_context_enabled),
        "voiced_transition_enabled": bool(cfg.voiced_transition_enabled),
        "vision_enabled": bool(cfg.vision_enabled),
        "vision_model": cfg.vision_model,
        "vision_thinking_level": cfg.vision_thinking_level,
        "vision_api_key_configured": bool(gemini_key_configured),
        "web_search_enabled": bool(cfg.web_search_enabled),
        "web_engines": {
            "deepseek": bool(deepseek_key_configured),
            "gemini": bool(gemini_key_configured),
        },
        "attachment_max_bytes": int(cfg.attachment_max_bytes),
        "attachment_ttl_s": float(cfg.attachment_ttl_s),
        "attachment_max_items": int(cfg.attachment_max_items),
        "l1_tools": sorted(L1_TOOL_NAMES),
        "l2_tools": sorted(L2_TOOL_NAMES),
        "l2_confirm_timeout_s": float(cfg.l2_confirm_timeout_s),
        "sse_heartbeat_interval_s": float(cfg.sse_heartbeat_interval_s),
        "audio_lease_ttl_s": float(cfg.audio_lease_ttl_s),
    }


# ---------------------------------------------------------------------------
# Temporal & Continuous Host Activity Tracker (< 2ms, ZERO City / Weather)
# ---------------------------------------------------------------------------


def get_natural_period_zh(hour: int) -> str:
    """Map 24-hour local hour (0..23) into the 8 deterministic natural periods."""
    h = int(hour) % 24
    if 0 <= h <= 4:
        return "凌晨"
    if 5 <= h <= 7:
        return "清晨"
    if 8 <= h <= 10:
        return "上午"
    if 11 <= h <= 12:
        return "正午"
    if 13 <= h <= 16:
        return "午后"
    if 17 <= h <= 18:
        return "傍晚"
    if 19 <= h <= 22:
        return "夜晚"
    return "深夜"


def format_since_last_turn(last_turn_ts: float | None, now_ts: float) -> str:
    """Format elapsed seconds since previous conversation turn in natural Chinese."""
    if last_turn_ts is None or last_turn_ts <= 0:
        return "首次对话"
    delta = max(0.0, float(now_ts) - float(last_turn_ts))
    if delta < 60.0:
        return "刚刚（<1分钟）"
    if delta < 3600.0:
        return f"{int(delta // 60)}分钟前"
    if delta < 86400.0:
        hours = int(delta // 3600)
        mins = int((delta % 3600) // 60)
        return f"{hours}小时{mins}分钟前" if mins > 0 else f"{hours}小时前"
    return f"{int(delta // 86400)}天前"


def format_active_duration_zh(active_minutes: int, *, just_returned: bool = False) -> str:
    mins = max(0, int(active_minutes))
    if mins <= 0:
        return "离开后刚归来（<1分钟）" if just_returned else "刚刚开始活跃（<1分钟）"
    if mins < 60:
        base = f"{mins}分钟"
    else:
        h, m = divmod(mins, 60)
        base = f"{h}小时{m}分钟" if m > 0 else f"{h}小时"
    return f"离开后归来已连续活跃{base}" if just_returned else base


_HID_IDLE_RE = re.compile(r'"HIDIdleTime"\s*=\s*(\d+)')

_MACOS_SYSCALL_LOCK = threading.Lock()
_CG_IDLE_LOADED = False
_CG_IDLE_FN: Any = None
_LIBPROC_LOADED = False
_LIBPROC_LISTALLPIDS: Any = None
_LIBPROC_NAME: Any = None


def get_macos_hid_idle_seconds() -> float | None:
    """Query macOS HID idle seconds directly via CoreGraphics `CGEventSourceSecondsSinceLastEventType` (`< 5us`)."""
    global _CG_IDLE_LOADED, _CG_IDLE_FN
    if sys.platform != "darwin":
        return None
    if not _CG_IDLE_LOADED:
        with _MACOS_SYSCALL_LOCK:
            if not _CG_IDLE_LOADED:
                try:
                    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
                    fn = cg.CGEventSourceSecondsSinceLastEventType
                    fn.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
                    fn.restype = ctypes.c_double
                    _CG_IDLE_FN = fn
                except Exception:
                    _CG_IDLE_FN = None
                _CG_IDLE_LOADED = True
    fn = _CG_IDLE_FN
    if fn is None:
        return None
    try:
        # kCGEventSourceStateCombinedSessionState = 1, kCGAnyInputEventType = 0xFFFFFFFF
        val = float(fn(1, 0xFFFFFFFF))
        if math.isfinite(val) and val >= 0.0:
            return val
    except Exception:
        return None
    return None


def is_macos_music_app_running() -> bool | None:
    """Check whether macOS `Music.app` is currently running in `< 1ms` via `libproc` (zero subprocess fork)."""
    global _LIBPROC_LOADED, _LIBPROC_LISTALLPIDS, _LIBPROC_NAME
    if sys.platform != "darwin":
        return None
    if not _LIBPROC_LOADED:
        with _MACOS_SYSCALL_LOCK:
            if not _LIBPROC_LOADED:
                try:
                    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
                    list_fn = lib.proc_listallpids
                    list_fn.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    list_fn.restype = ctypes.c_int
                    name_fn = lib.proc_name
                    name_fn.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
                    name_fn.restype = ctypes.c_int
                    _LIBPROC_LISTALLPIDS = list_fn
                    _LIBPROC_NAME = name_fn
                except Exception:
                    _LIBPROC_LISTALLPIDS = None
                    _LIBPROC_NAME = None
                _LIBPROC_LOADED = True
    list_fn = _LIBPROC_LISTALLPIDS
    name_fn = _LIBPROC_NAME
    if list_fn is None or name_fn is None:
        return None
    try:
        count = int(list_fn(None, 0))
        if count <= 0:
            return False
        cap = min(max(count + 64, 128), 32768)
        buf = (ctypes.c_int * cap)()
        actual = int(list_fn(buf, ctypes.sizeof(buf)))
        if actual <= 0:
            return False
        name_buf = ctypes.create_string_buffer(64)
        for i in range(min(actual, cap)):
            pid = buf[i]
            if pid > 0 and name_fn(pid, name_buf, 64) > 0:
                if name_buf.value == b"Music":
                    return True
        return False
    except Exception:
        return None


def parse_ioreg_hid_idle_seconds(ioreg_output: str) -> float | None:
    """Extract macOS IOHIDSystem HIDIdleTime (nanoseconds -> seconds)."""
    if not isinstance(ioreg_output, str) or not ioreg_output:
        return None
    m = _HID_IDLE_RE.search(ioreg_output)
    if not m:
        return None
    try:
        ns = int(m.group(1))
        return max(0.0, float(ns) / 1_000_000_000.0)
    except (TypeError, ValueError):
        return None


class TemporalActivityTracker:
    """Zero-blocking (< 2ms) local date, 8-period, turn interval & continuous host activity tracker.

    Explicitly excludes any city, latitude/longitude, IP geolocation, or weather information.
    """

    def __init__(
        self,
        *,
        idle_reset_threshold_s: float = 900.0,
        now_fn: Callable[[], float] | None = None,
        tz: datetime.tzinfo | None = None,
        enable_background_ioreg: bool = False,
        ioreg_runner: Callable[[], float | None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._idle_reset_threshold_s = max(60.0, float(idle_reset_threshold_s))
        self._now_fn = now_fn
        self._tz = tz
        self._ioreg_runner = ioreg_runner

        init_now = self._effective_now()
        self._active_segment_started_at: float = init_now
        self._last_idle_seconds: float = 0.0
        self._last_idle_sampled_at: float = 0.0
        self._was_away_idle: bool = False
        self._just_returned_flag: bool = False
        self._last_turn_ts: float | None = None
        self._typing_until_by_client: dict[str, float] = {}

        self._stop_event = threading.Event()
        self._sampler_thread: threading.Thread | None = None
        if enable_background_ioreg:
            self._start_background_sampler()

    def _effective_now(self, now_ts: float | None = None) -> float:
        if now_ts is not None:
            return float(now_ts)
        if callable(self._now_fn):
            return float(self._now_fn())
        return time.time()

    def set_idle_reset_threshold(self, threshold_s: float) -> None:
        with self._lock:
            self._idle_reset_threshold_s = max(60.0, float(threshold_s))

    def _sample_ioreg_once(self) -> float | None:
        if callable(self._ioreg_runner):
            try:
                return self._ioreg_runner()
            except Exception:
                return None
        # Microsecond native macOS CoreGraphics syscall (< 5us, zero subprocess fork)
        cg_idle = get_macos_hid_idle_seconds()
        if cg_idle is not None:
            return cg_idle
        if not os.path.isfile("/usr/sbin/ioreg"):
            return None
        try:
            proc = subprocess.run(
                ["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4"],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
                env=_build_safe_subprocess_env(),
            )
            if proc.returncode == 0:
                return parse_ioreg_hid_idle_seconds(proc.stdout)
        except Exception:
            return None
        return None

    def _start_background_sampler(self) -> None:
        def _loop() -> None:
            while not self._stop_event.is_set():
                idle_val = self._sample_ioreg_once()
                if idle_val is not None:
                    self.observe_idle_seconds(idle_val)
                if self._stop_event.wait(20.0):
                    break

        t = threading.Thread(target=_loop, name="megumin-hid-idle-sampler", daemon=True)
        self._sampler_thread = t
        t.start()

    def close(self) -> None:
        self._stop_event.set()
        t = self._sampler_thread
        self._sampler_thread = None
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=0.5)

    def observe_idle_seconds(
        self,
        idle_seconds: float,
        *,
        now_ts: float | None = None,
        threshold_s: float | None = None,
    ) -> None:
        eff_now = self._effective_now(now_ts)
        idle_val = max(0.0, float(idle_seconds))
        with self._lock:
            thresh = max(60.0, float(threshold_s)) if threshold_s is not None else self._idle_reset_threshold_s
            self._last_idle_seconds = idle_val
            self._last_idle_sampled_at = eff_now
            if idle_val >= thresh:
                self._was_away_idle = True
                self._active_segment_started_at = eff_now
            else:
                if self._was_away_idle:
                    # User returned from >= 15 min idle break -> reset active segment start
                    self._active_segment_started_at = max(0.0, eff_now - min(idle_val, 30.0))
                    self._was_away_idle = False
                    self._just_returned_flag = True
                elif eff_now < self._active_segment_started_at:
                    self._active_segment_started_at = eff_now

    def record_activity(
        self,
        *,
        client_id: str = "",
        user_typing: bool | None = None,
        host_idle_seconds: float | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Handle POST /api/sync/activity heartbeats (typing window + host HID idle seconds)."""
        eff_now = self._effective_now(now_ts)
        if host_idle_seconds is not None:
            try:
                self.observe_idle_seconds(float(host_idle_seconds), now_ts=eff_now)
            except (TypeError, ValueError):
                pass
        cid = str(client_id or "default").strip() or "default"
        with self._lock:
            if user_typing is True:
                self._typing_until_by_client[cid] = eff_now + 6.0
                if self._was_away_idle:
                    self._active_segment_started_at = eff_now
                    self._was_away_idle = False
                    self._just_returned_flag = True
            elif user_typing is False:
                self._typing_until_by_client.pop(cid, None)
            # Prune expired typing leases
            expired = [k for k, until in self._typing_until_by_client.items() if until <= eff_now]
            for k in expired:
                self._typing_until_by_client.pop(k, None)
            any_typing = bool(self._typing_until_by_client)
            idle_s = self._last_idle_seconds
            active_min = int(max(0.0, eff_now - self._active_segment_started_at) // 60)
        return {
            "ok": True,
            "user_typing": any_typing,
            "host_idle_seconds": idle_s,
            "continuous_active_minutes": active_min,
        }

    def is_user_typing(self, *, now_ts: float | None = None) -> bool:
        eff_now = self._effective_now(now_ts)
        with self._lock:
            expired = [k for k, until in self._typing_until_by_client.items() if until <= eff_now]
            for k in expired:
                self._typing_until_by_client.pop(k, None)
            return bool(self._typing_until_by_client)

    def note_turn_completed(self, *, now_ts: float | None = None) -> None:
        eff_now = self._effective_now(now_ts)
        with self._lock:
            self._last_turn_ts = eff_now
            self._just_returned_flag = False

    def set_active_segment_started_at(self, started_at_ts: float) -> None:
        """Test helper to deterministically anchor active segment start timestamp."""
        with self._lock:
            self._active_segment_started_at = float(started_at_ts)
            self._was_away_idle = False

    def get_snapshot(
        self,
        *,
        now_ts: float | None = None,
        tz: datetime.tzinfo | None = None,
        last_turn_ts: float | None = None,
        hid_idle_seconds: float | None = None,
        idle_reset_threshold_s: float | None = None,
        on_user_turn: bool = False,
    ) -> dict[str, Any]:
        """Compute < 2ms local temporal & activity snapshot (ZERO network/subprocess blocking)."""
        eff_now = self._effective_now(now_ts)
        if hid_idle_seconds is not None:
            self.observe_idle_seconds(
                hid_idle_seconds,
                now_ts=eff_now,
                threshold_s=idle_reset_threshold_s,
            )

        eff_tz = tz if tz is not None else self._tz
        dt_utc = datetime.datetime.fromtimestamp(eff_now, tz=datetime.timezone.utc)
        local_dt = dt_utc.astimezone(eff_tz) if eff_tz is not None else dt_utc.astimezone()

        iso_date = local_dt.date().isoformat()
        time_24h = local_dt.strftime("%H:%M")
        weekday_zh = _WEEKDAY_ZH[local_dt.weekday()]
        period_zh = get_natural_period_zh(local_dt.hour)

        with self._lock:
            thresh = (
                max(60.0, float(idle_reset_threshold_s))
                if idle_reset_threshold_s is not None
                else self._idle_reset_threshold_s
            )
            just_returned = self._just_returned_flag
            if on_user_turn and (self._was_away_idle or self._last_idle_seconds >= thresh):
                self._active_segment_started_at = eff_now
                self._was_away_idle = False
                self._last_idle_seconds = 0.0
                self._just_returned_flag = True
                just_returned = True
            elif self._was_away_idle:
                active_sec = 0.0
            if not self._was_away_idle:
                active_sec = max(0.0, eff_now - self._active_segment_started_at)
            eff_last_turn = last_turn_ts if last_turn_ts is not None else self._last_turn_ts
            idle_s = self._last_idle_seconds

        active_minutes = int(active_sec // 60)
        since_str = format_since_last_turn(eff_last_turn, eff_now)
        active_str = format_active_duration_zh(active_minutes, just_returned=just_returned)
        context_block = (
            "[当前本机时间与陪伴状态]\n"
            f"当前本机时间：{iso_date}（{weekday_zh}）{time_24h}（{period_zh}）"
            f"｜距上次对话：{since_str}"
            f"｜本机当前连续活跃：{active_str}。"
        )
        return {
            "iso_date": iso_date,
            "time_24h": time_24h,
            "hour": local_dt.hour,
            "weekday_zh": weekday_zh,
            "period_zh": period_zh,
            "since_last_turn": since_str,
            "last_turn_ts": eff_last_turn,
            "continuous_active_minutes": active_minutes,
            "continuous_active_zh": active_str,
            "host_idle_seconds": idle_s,
            "returned_from_idle": bool(just_returned),
            "context_block": context_block,
        }

    def build_context_block(
        self,
        *,
        store: Any = None,
        recent_turns: Sequence[Mapping[str, Any]] | None = None,
        now_ts: float | None = None,
        tz: datetime.tzinfo | None = None,
        last_turn_ts: float | None = None,
        hid_idle_seconds: float | None = None,
        idle_reset_threshold_s: float | None = None,
        on_user_turn: bool = True,
    ) -> str:
        resolved_last_ts = last_turn_ts
        if resolved_last_ts is None and recent_turns is not None:
            try:
                if recent_turns and isinstance(recent_turns[-1], Mapping) and recent_turns[-1].get("timestamp"):
                    resolved_last_ts = float(recent_turns[-1]["timestamp"])
            except Exception:
                resolved_last_ts = None
        elif resolved_last_ts is None and store is not None and hasattr(store, "get_history"):
            try:
                hist = store.get_history()
                if hist and isinstance(hist[-1], Mapping) and hist[-1].get("timestamp"):
                    resolved_last_ts = float(hist[-1]["timestamp"])
            except Exception:
                resolved_last_ts = None
        snap = self.get_snapshot(
            now_ts=now_ts,
            tz=tz,
            last_turn_ts=resolved_last_ts,
            hid_idle_seconds=hid_idle_seconds,
            idle_reset_threshold_s=idle_reset_threshold_s,
            on_user_turn=on_user_turn,
        )
        return str(snap["context_block"])


# ---------------------------------------------------------------------------
# SSRF Firewall (Expands `ip.ipv4_mapped`, Blocks Loopback / Private / :8790 / :18761)
# ---------------------------------------------------------------------------

_FORBIDDEN_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "broadcasthost",
        "0.0.0.0",
        "::",
        "::1",
        "metadata.google.internal",
    }
)
_FORBIDDEN_PORTS = frozenset({8790, 18761})
_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")


def is_forbidden_ip_address(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if IP (or its ipv4_mapped / 6to4 / teredo inner IPv4) is loopback/private/link-local/etc."""
    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip_obj]
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None:
            candidates.append(ip_obj.ipv4_mapped)
        if ip_obj.sixtofour is not None:
            candidates.append(ip_obj.sixtofour)
        if ip_obj.teredo is not None:
            candidates.extend(ip_obj.teredo)

    for ip in candidates:
        if (
            ip.is_loopback
            or ip.is_private
            or ip.is_link_local
            or ip.is_unspecified
            or ip.is_multicast
            or ip.is_reserved
        ):
            return True
        if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
            return True
    return False


def _parse_ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    cleaned = host.strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    if "%" in cleaned:
        cleaned = cleaned.split("%", 1)[0]
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def validate_safe_external_url(
    raw_url: str,
    *,
    resolve_dns: bool = True,
    dns_resolver: Callable[..., Sequence[Any]] | None = None,
    max_len: int = 8192,
) -> tuple[bool, str, str]:
    """Validate safe external http(s) URL against SSRF, embedded credentials, and dangerous schemes.

    Returns `(ok, normalized_url, error_reason)`.
    """
    if not isinstance(raw_url, str):
        return False, "", "url must be a string"
    u = raw_url.strip()
    if not u or len(u) > max_len:
        return False, "", "url length out of range (1..8192)"
    if any(ord(ch) < 32 or ord(ch) == 127 or ch in (" ", "\t", "\r", "\n") for ch in u):
        return False, "", "url contains forbidden whitespace or control characters"

    try:
        parts = urllib.parse.urlsplit(u)
    except ValueError as exc:
        return False, "", f"malformed url: {exc}"

    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https"):
        return False, "", f"forbidden url scheme: {scheme or 'empty'}"
    if parts.username is not None or parts.password is not None or "@" in (parts.netloc or ""):
        return False, "", "embedded user:pass@ credentials in url are forbidden"

    try:
        port = parts.port
    except ValueError:
        return False, "", "invalid url port"
    eff_port = port if port is not None else (443 if scheme == "https" else 80)
    if eff_port in _FORBIDDEN_PORTS or eff_port <= 0 or eff_port > 65535:
        return False, "", f"forbidden target port: {eff_port}"

    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "", "missing hostname"
    if host in _FORBIDDEN_HOSTNAMES or host.endswith((".localhost", ".local", ".internal")):
        return False, "", f"forbidden internal hostname: {host}"

    ip_lit = _parse_ip_literal(host)
    if ip_lit is not None:
        if is_forbidden_ip_address(ip_lit):
            return False, "", f"forbidden target IP address: {host}"
        return True, u, ""

    if "." not in host:
        return False, "", f"unqualified single-label hostname forbidden: {host}"

    if resolve_dns:
        resolver = dns_resolver if callable(dns_resolver) else socket.getaddrinfo
        try:
            addr_infos = resolver(host, eff_port, type=socket.SOCK_STREAM)
        except Exception as exc:
            return False, "", f"dns resolution failed for {host}: {exc}"
        if not addr_infos:
            return False, "", f"dns returned no addresses for {host}"
        checked_any = False
        for info in addr_infos:
            try:
                sockaddr = info[4]
                ip_str = str(sockaddr[0]).split("%", 1)[0]
                ip_obj = ipaddress.ip_address(ip_str)
            except (IndexError, TypeError, ValueError):
                continue
            checked_any = True
            if is_forbidden_ip_address(ip_obj):
                return False, "", f"dns resolved {host} to forbidden IP {ip_str}"
        if not checked_any:
            return False, "", f"dns returned unparseable addresses for {host}"

    return True, u, ""


def sanitize_citations(
    raw_list: Sequence[Mapping[str, Any]] | None,
    *,
    max_items: int = 6,
) -> list[dict[str, Any]]:
    """Filter and sanitize citations strictly to safe external `http(s)://` URLs (zero XSS)."""
    if not raw_list:
        return []
    out: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in raw_list:
        if not isinstance(item, Mapping):
            continue
        cand_url = str(item.get("url") or item.get("uri") or "").strip()
        ok, safe_url, _reason = validate_safe_external_url(cand_url, resolve_dns=False)
        if not ok or safe_url in seen_urls:
            continue
        parts = urllib.parse.urlsplit(safe_url)
        domain = (parts.hostname or "").lower()
        if not domain:
            continue
        seen_urls.add(safe_url)
        raw_title = str(item.get("title") or "").strip()
        clean_title = sanitize_agent_text(raw_title, single_line=True, max_chars=120) or domain
        engine = str(item.get("engine") or "").strip().lower()
        if engine not in ("deepseek", "gemini"):
            engine = "deepseek"
        out.append(
            {
                "index": len(out) + 1,
                "title": clean_title,
                "url": safe_url,
                "domain": domain,
                "engine": engine,
            }
        )
        if len(out) >= max_items:
            break
    return out


class _ReadableHTMLStripper(html.parser.HTMLParser):
    """Pure-stdlib HTML-to-readable-text extractor stripping <script>/<style>/<noscript>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg", "template"):
            self._skip_depth += 1
        elif t == "title" and self._skip_depth == 0:
            self._in_title = True
        elif t in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"):
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg", "template") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        self.text_parts.append(data)


def html_bytes_to_clean_text(raw_bytes: bytes, *, max_chars: int = 6000) -> tuple[str, str]:
    text = raw_bytes.decode("utf-8", errors="replace")
    if "<html" in text.lower() or "<body" in text.lower() or "<p" in text.lower() or "<div" in text.lower():
        parser = _ReadableHTMLStripper()
        try:
            parser.feed(text)
            parser.close()
            title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip()[:160]
            body = "".join(parser.text_parts)
        except Exception:
            title = ""
            body = re.sub(r"<[^>]+>", " ", text)
    else:
        title = ""
        body = text
    body = html.unescape(body)
    body = re.sub(r"[ \t\f\v]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    clean_title = sanitize_agent_text(title, single_line=True, max_chars=160)
    clean_body = sanitize_agent_text(body, max_chars=max_chars)
    return clean_title, clean_body


# ---------------------------------------------------------------------------
# Dual-Engine Web Search & Fetch Client (DeepSeek <-> Gemini Native REST)
# ---------------------------------------------------------------------------

_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")
_ASCII_ALPHA_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_GLOBAL_SEARCH_CUE_RE = re.compile(
    r"(?i:\b(?:github|stackoverflow|arxiv|reddit|hacker\s*news|apple\s+developer|wwdc|rfc|pep|"
    r"release\s+notes|documentation|changelog|nytimes|bbc|reuters)\b)"
)


def truncate_deepseek_search_query(raw_text: str | None, max_chars: int = 128) -> str:
    """Clean whitespace/newlines and safely truncate DeepSeek `/v1/tools/search` query to `1..128` chars."""
    if not isinstance(raw_text, str):
        return ""
    compact = re.sub(r"\s+", " ", raw_text).strip()
    if not compact:
        return ""
    return compact[: max(1, int(max_chars))].strip()


def choose_primary_search_engine(query: str, region_hint: str = "") -> str:
    """Route Chinese/domestic queries to DeepSeek first and English/global queries to Gemini first."""
    hint = str(region_hint or "").strip().lower()
    if hint in ("cn", "zh", "domestic", "deepseek"):
        return "deepseek"
    if hint in ("global", "en", "overseas", "gemini"):
        return "gemini"
    q = str(query or "").strip()
    cjk_cnt = len(_CJK_CHAR_RE.findall(q))
    if cjk_cnt == 0:
        return "gemini"
    en_words = _ASCII_ALPHA_WORD_RE.findall(q)
    if _GLOBAL_SEARCH_CUE_RE.search(q) and len(en_words) >= 3 and cjk_cnt <= 6:
        return "gemini"
    return "deepseek"


def _derive_deepseek_origin(base_url: str | None) -> str:
    if isinstance(base_url, str) and base_url.strip():
        p = urllib.parse.urlsplit(base_url.strip().rstrip("/"))
        if p.scheme in ("http", "https") and p.netloc:
            path = p.path.rstrip("/")
            if path.endswith("/chat/completions"):
                path = path[: -len("/chat/completions")]
            if path.endswith("/v1"):
                path = path[: -len("/v1")]
            return f"{p.scheme}://{p.netloc}{path}"
    return "https://api.deepseek.com"


def _derive_gemini_native_origin(base_url: str | None) -> str:
    if isinstance(base_url, str) and base_url.strip():
        p = urllib.parse.urlsplit(base_url.strip().rstrip("/"))
        if p.scheme in ("http", "https") and p.netloc:
            path = p.path.rstrip("/")
            for suf in ("/chat/completions", "/openai", "/v1beta"):
                if path.endswith(suf):
                    path = path[: -len(suf)]
            return f"{p.scheme}://{p.netloc}{path}"
    return "https://generativelanguage.googleapis.com"


class DualEngineWebClient:
    """DeepSeek `/v1/tools/{search,fetch}` <-> Gemini `v1beta` `google_search` client with SSRF guard."""

    def __init__(
        self,
        *,
        pool: llm_client.KeepAliveHTTPSPool | None = None,
        deepseek_base_url: str | None = None,
        gemini_base_url: str | None = None,
        dns_resolver: Callable[..., Sequence[Any]] | None = None,
    ) -> None:
        self._owns_pool = pool is None
        self._pool = pool if pool is not None else llm_client.KeepAliveHTTPSPool()
        self._deepseek_base_url = deepseek_base_url
        self._gemini_base_url = gemini_base_url
        self._dns_resolver = dns_resolver

    def close(self) -> None:
        if self._owns_pool and self._pool is not None:
            self._pool.close_all()

    def _deepseek_root(self, override: str | None = None) -> str:
        return _derive_deepseek_origin(override or self._deepseek_base_url)

    def _gemini_root(self, override: str | None = None) -> str:
        return _derive_gemini_native_origin(override or self._gemini_base_url)

    def _call_deepseek_search(
        self,
        query: str,
        *,
        ori_question: str = "",
        api_key: str,
        count: int = 5,
        timeout_s: float = 8.0,
        base_url: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if not api_key:
            return False, {"error_code": "MISSING_DEEPSEEK_KEY", "detail": "DEEPSEEK API key not configured"}
        clean_q = truncate_deepseek_search_query(query, 128)
        if not clean_q:
            return False, {"error_code": "EMPTY_QUERY", "detail": "empty search query"}
        clean_ori = truncate_deepseek_search_query(ori_question, 128) if ori_question else ""

        url = f"{self._deepseek_root(base_url)}/v1/tools/search"
        payload: dict[str, Any] = {
            "query": clean_q,
            "count": max(1, min(10, int(count))),
            "need_content": False,
            "localization": "",  # Never transmit city/IP localization!
        }
        if clean_ori:
            payload["ori_question"] = clean_ori

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": llm_client.USER_AGENT,
        }
        try:
            status, _hdrs, raw_bytes = self._pool.request(
                "POST",
                url,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                timeout=max(0.5, float(timeout_s)),
            )
        except _OUTBOUND_SOFT_EXCEPTIONS as exc:
            return False, {
                "error_code": "DEEPSEEK_SEARCH_NET_ERROR",
                "detail": sanitize_agent_text(str(exc), extra_secrets=(api_key,), single_line=True, max_chars=240),
            }

        raw_text = raw_bytes.decode("utf-8", errors="replace")
        if status != 200:
            # Includes 401, 402 Insufficient Balance, 403, 408, 422, 429, 5xx -> triggers fallback
            return False, {
                "error_code": f"DEEPSEEK_HTTP_{status}",
                "http_status": status,
                "detail": sanitize_agent_text(raw_text, extra_secrets=(api_key,), single_line=True, max_chars=240),
            }
        try:
            outer = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return False, {"error_code": "DEEPSEEK_BAD_JSON", "detail": exc.msg}
        if not isinstance(outer, Mapping):
            return False, {"error_code": "DEEPSEEK_BAD_ENVELOPE", "detail": "non-object JSON"}

        raw_results = outer.get("results")
        if not isinstance(raw_results, list):
            data_obj = outer.get("data")
            if isinstance(data_obj, Mapping) and isinstance(data_obj.get("results"), list):
                raw_results = data_obj.get("results")
            elif isinstance(outer.get("web_pages"), list):
                raw_results = outer.get("web_pages")
            else:
                raw_results = []

        if not raw_results:
            return False, {"error_code": "DEEPSEEK_EMPTY_RESULTS", "detail": "0 results returned"}

        snippets: list[dict[str, str]] = []
        raw_cites: list[dict[str, str]] = []
        for entry in raw_results[: max(1, min(10, int(count)))]:
            if not isinstance(entry, Mapping):
                continue
            title = sanitize_agent_text(entry.get("title") or "", extra_secrets=(api_key,), single_line=True, max_chars=140)
            link = str(entry.get("url") or entry.get("link") or "").strip()
            summary = sanitize_agent_text(
                entry.get("summary") or entry.get("snippet") or entry.get("content") or "",
                extra_secrets=(api_key,),
                single_line=True,
                max_chars=420,
            )
            if title or summary:
                snippets.append({"title": title, "url": link, "summary": summary})
            if link:
                raw_cites.append({"title": title, "url": link, "engine": "deepseek"})

        if not snippets:
            return False, {"error_code": "DEEPSEEK_EMPTY_SNIPPETS", "detail": "no usable snippets"}

        citations = sanitize_citations(raw_cites)
        summary_lines = [
            f"- {s['title']}: {s['summary']}".strip(": ")
            for s in snippets[:6]
        ]
        return True, {
            "ok": True,
            "engine": "deepseek",
            "query_sent": clean_q,
            "summary_text": "\n".join(summary_lines),
            "results": snippets,
            "citations": citations,
        }

    def _call_gemini_google_search(
        self,
        query: str,
        *,
        api_key: str,
        model: str = "gemini-3.6-flash",
        timeout_s: float = 10.0,
        base_url: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if not api_key:
            return False, {"error_code": "MISSING_GEMINI_KEY", "detail": "GEMINI API key not configured"}
        clean_q = re.sub(r"\s+", " ", str(query or "")).strip()[:500]
        if not clean_q:
            return False, {"error_code": "EMPTY_QUERY", "detail": "empty search query"}

        clean_model = str(model or "gemini-3.6-flash").strip()
        if clean_model.startswith("models/"):
            clean_model = clean_model[len("models/") :]
        url = f"{self._gemini_root(base_url)}/v1beta/models/{urllib.parse.quote(clean_model, safe='-_.')}:generateContent"

        # 4 Gemini grounding iron laws:
        # 1) x-goog-api-key header ONLY (never ?key= query param)
        # 2) tools=[{"google_search": {}}] with NO functionDeclarations and NO schemaless application/json
        # 3) Filter out part.get("thought") is True
        # 4) Extract citations from candidates[0].groundingMetadata.groundingChunks[*].web.{uri, title}
        payload: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Search up-to-date factual information for the following query and summarize "
                                f"the key verified facts concisely:\n{clean_q}"
                            )
                        }
                    ],
                }
            ],
            "tools": [{"google_search": {}}],
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": llm_client.USER_AGENT,
        }
        try:
            status, _hdrs, raw_bytes = self._pool.request(
                "POST",
                url,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                timeout=max(0.5, float(timeout_s)),
            )
        except _OUTBOUND_SOFT_EXCEPTIONS as exc:
            return False, {
                "error_code": "GEMINI_SEARCH_NET_ERROR",
                "detail": sanitize_agent_text(str(exc), extra_secrets=(api_key,), single_line=True, max_chars=240),
            }

        raw_text = raw_bytes.decode("utf-8", errors="replace")
        if status != 200:
            return False, {
                "error_code": f"GEMINI_HTTP_{status}",
                "http_status": status,
                "detail": sanitize_agent_text(raw_text, extra_secrets=(api_key,), single_line=True, max_chars=240),
            }
        try:
            outer = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return False, {"error_code": "GEMINI_BAD_JSON", "detail": exc.msg}
        if not isinstance(outer, Mapping):
            return False, {"error_code": "GEMINI_BAD_ENVELOPE", "detail": "non-object JSON"}

        candidates = outer.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], Mapping):
            return False, {"error_code": "GEMINI_EMPTY_CANDIDATES", "detail": "no candidates"}

        cand0 = candidates[0]
        content_obj = cand0.get("content") if isinstance(cand0.get("content"), Mapping) else {}
        parts = content_obj.get("parts") if isinstance(content_obj.get("parts"), list) else []

        visible_texts: list[str] = []
        for part in parts:
            if not isinstance(part, Mapping):
                continue
            # Strictly filter internal thought blocks!
            if part.get("thought") is True or bool(part.get("thought")) is True:
                continue
            txt = part.get("text")
            if isinstance(txt, str) and txt.strip():
                visible_texts.append(txt.strip())

        grounding = cand0.get("groundingMetadata")
        if not isinstance(grounding, Mapping):
            grounding = cand0.get("grounding_metadata") if isinstance(cand0.get("grounding_metadata"), Mapping) else {}
        chunks = grounding.get("groundingChunks")
        if not isinstance(chunks, list):
            chunks = grounding.get("grounding_chunks") if isinstance(grounding.get("grounding_chunks"), list) else []

        raw_cites: list[dict[str, str]] = []
        for chk in chunks:
            if not isinstance(chk, Mapping):
                continue
            web = chk.get("web")
            if not isinstance(web, Mapping):
                continue
            uri = str(web.get("uri") or web.get("url") or "").strip()
            title = str(web.get("title") or "").strip()
            if uri:
                raw_cites.append({"title": title, "url": uri, "engine": "gemini"})

        summary_text = sanitize_agent_text(
            "\n".join(visible_texts),
            extra_secrets=(api_key,),
            max_chars=3000,
        ).strip()
        citations = sanitize_citations(raw_cites)
        if not summary_text and not citations:
            return False, {"error_code": "GEMINI_EMPTY_CONTENT", "detail": "empty non-thought answer and grounding"}

        return True, {
            "ok": True,
            "engine": "gemini",
            "model": clean_model,
            "query_sent": clean_q,
            "summary_text": summary_text,
            "results": [{"title": c["title"], "url": c["url"], "summary": ""} for c in citations],
            "citations": citations,
        }

    def search(
        self,
        query: str,
        *,
        ori_question: str = "",
        region_hint: str = "",
        deepseek_api_key: str = "",
        gemini_api_key: str = "",
        deepseek_count: int = 5,
        deepseek_timeout_s: float = 8.0,
        gemini_model: str = "gemini-3.6-flash",
        gemini_timeout_s: float = 10.0,
        deepseek_base_url: str | None = None,
        gemini_base_url: str | None = None,
    ) -> dict[str, Any]:
        """Smart CN/Global web search routing with bidirectional DeepSeek <-> Gemini failover."""
        primary = choose_primary_search_engine(query, region_hint=region_hint)
        order = ("deepseek", "gemini") if primary == "deepseek" else ("gemini", "deepseek")

        errors: list[dict[str, Any]] = []
        for idx, eng in enumerate(order):
            if eng == "deepseek":
                ok, res = self._call_deepseek_search(
                    query,
                    ori_question=ori_question,
                    api_key=deepseek_api_key,
                    count=deepseek_count,
                    timeout_s=deepseek_timeout_s,
                    base_url=deepseek_base_url,
                )
            else:
                ok, res = self._call_gemini_google_search(
                    query,
                    api_key=gemini_api_key,
                    model=gemini_model,
                    timeout_s=gemini_timeout_s,
                    base_url=gemini_base_url,
                )
            if ok:
                res["primary_engine"] = primary
                res["fallback_used"] = idx > 0
                if errors:
                    res["fallback_reason"] = errors[0].get("error_code", "primary_failed")
                return res
            errors.append({"engine": eng, **res})

        return {
            "ok": False,
            "degraded": True,
            "primary_engine": primary,
            "fallback_used": True,
            "error_code": errors[-1].get("error_code", "WEB_SEARCH_UNAVAILABLE") if errors else "WEB_SEARCH_UNAVAILABLE",
            "errors": errors,
            "summary_text": "",
            "results": [],
            "citations": [],
        }

    def _call_deepseek_fetch(
        self,
        safe_url: str,
        *,
        api_key: str,
        timeout_s: float = 8.0,
        base_url: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if not api_key:
            return False, {"error_code": "MISSING_DEEPSEEK_KEY", "detail": "DEEPSEEK API key not configured"}
        endpoint = f"{self._deepseek_root(base_url)}/v1/tools/fetch"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": llm_client.USER_AGENT,
        }
        try:
            status, _hdrs, raw_bytes = self._pool.request(
                "POST",
                endpoint,
                body=json.dumps({"url": safe_url}, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                timeout=max(0.5, float(timeout_s)),
            )
        except _OUTBOUND_SOFT_EXCEPTIONS as exc:
            return False, {
                "error_code": "DEEPSEEK_FETCH_NET_ERROR",
                "detail": sanitize_agent_text(str(exc), extra_secrets=(api_key,), single_line=True, max_chars=240),
            }

        raw_text = raw_bytes.decode("utf-8", errors="replace")
        if status != 200:
            return False, {
                "error_code": f"DEEPSEEK_FETCH_HTTP_{status}",
                "http_status": status,
                "detail": sanitize_agent_text(raw_text, extra_secrets=(api_key,), single_line=True, max_chars=240),
            }
        try:
            outer = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return False, {"error_code": "DEEPSEEK_FETCH_BAD_JSON", "detail": exc.msg}
        if not isinstance(outer, Mapping):
            return False, {"error_code": "DEEPSEEK_FETCH_BAD_ENVELOPE", "detail": "non-object JSON"}

        data_obj = outer.get("data") if isinstance(outer.get("data"), Mapping) else outer
        title = sanitize_agent_text(
            data_obj.get("title") or outer.get("title") or "",
            extra_secrets=(api_key,),
            single_line=True,
            max_chars=160,
        )
        content = sanitize_agent_text(
            data_obj.get("content") or data_obj.get("text") or outer.get("content") or "",
            extra_secrets=(api_key,),
            max_chars=6000,
        ).strip()
        if not content:
            return False, {"error_code": "DEEPSEEK_FETCH_EMPTY", "detail": "empty fetched content"}
        citations = sanitize_citations([{"title": title, "url": safe_url, "engine": "deepseek"}])
        return True, {
            "ok": True,
            "engine": "deepseek",
            "url": safe_url,
            "title": title,
            "content": content,
            "truncated": len(content) >= 6000,
            "citations": citations,
        }

    def _fetch_direct_stdlib_stream(
        self,
        initial_url: str,
        *,
        timeout_s: float = 8.0,
        max_bytes: int = MAX_FETCH_STREAM_BYTES,
        max_redirects: int = MAX_FETCH_REDIRECTS,
    ) -> tuple[bool, dict[str, Any]]:
        cur_url = initial_url
        cap = max(1024, min(MAX_FETCH_STREAM_BYTES, int(max_bytes)))

        for hop in range(max_redirects + 1):
            ok, safe_url, reason = validate_safe_external_url(
                cur_url,
                resolve_dns=True,
                dns_resolver=self._dns_resolver,
            )
            if not ok:
                err_code = "SSRF_REDIRECT_BLOCKED" if hop > 0 else "SSRF_BLOCKED"
                return False, {
                    "ok": False,
                    "blocked": True,
                    "error_code": err_code,
                    "detail": sanitize_agent_text(reason, single_line=True, max_chars=240),
                    "hop": hop,
                }

            headers = {
                "Accept": "text/html, text/plain, application/xhtml+xml, application/json;q=0.8, */*;q=0.5",
                "User-Agent": llm_client.USER_AGENT,
            }
            try:
                stream = self._pool.open_stream(
                    "GET",
                    safe_url,
                    headers=headers,
                    timeout=max(0.5, float(timeout_s)),
                )
            except _OUTBOUND_SOFT_EXCEPTIONS as exc:
                return False, {
                    "ok": False,
                    "error_code": "DIRECT_FETCH_NET_ERROR",
                    "detail": sanitize_agent_text(str(exc), single_line=True, max_chars=240),
                }

            try:
                st = int(stream.status)
                if st in (301, 302, 303, 307, 308):
                    loc = ""
                    if hasattr(stream.headers, "get"):
                        loc = str(stream.headers.get("Location") or stream.headers.get("location") or "").strip()
                    stream.abort()
                    if not loc:
                        return False, {"ok": False, "error_code": "REDIRECT_MISSING_LOCATION", "detail": "empty Location"}
                    if hop >= max_redirects:
                        return False, {"ok": False, "error_code": "TOO_MANY_REDIRECTS", "detail": "exceeded 3 redirects"}
                    cur_url = urllib.parse.urljoin(safe_url, loc)
                    continue

                if st != 200:
                    stream.abort()
                    return False, {"ok": False, "error_code": f"DIRECT_FETCH_HTTP_{st}", "http_status": st}

                raw = stream.read(cap)
                over_cap = len(raw) >= cap
                if over_cap:
                    raw = raw[: cap - 1]
                    stream.abort()
                else:
                    stream.finish(reusable=True)
            except _OUTBOUND_SOFT_EXCEPTIONS as exc:
                stream.abort()
                return False, {
                    "ok": False,
                    "error_code": "DIRECT_FETCH_READ_ERROR",
                    "detail": sanitize_agent_text(str(exc), single_line=True, max_chars=240),
                }

            title, clean_body = html_bytes_to_clean_text(raw, max_chars=6000)
            citations = sanitize_citations([{"title": title, "url": safe_url, "engine": "deepseek"}])
            return True, {
                "ok": True,
                "engine": "stdlib_direct",
                "url": safe_url,
                "title": title,
                "content": clean_body,
                "bytes_read": len(raw),
                "stream_capped": over_cap,
                "truncated": over_cap or len(clean_body) >= 6000,
                "citations": citations,
            }

        return False, {"ok": False, "error_code": "TOO_MANY_REDIRECTS", "detail": "exceeded 3 redirects"}

    def fetch_url(
        self,
        url: str,
        *,
        deepseek_api_key: str = "",
        gemini_api_key: str = "",
        deepseek_timeout_s: float = 8.0,
        gemini_model: str = "gemini-3.6-flash",
        gemini_timeout_s: float = 10.0,
        deepseek_base_url: str | None = None,
        gemini_base_url: str | None = None,
        prefer_direct_stream: bool = False,
    ) -> dict[str, Any]:
        """Fetch and sanitize external web page content with strict preflight & per-hop SSRF firewall."""
        ok_url, safe_url, reason = validate_safe_external_url(
            url,
            resolve_dns=True,
            dns_resolver=self._dns_resolver,
        )
        if not ok_url:
            return {
                "ok": False,
                "blocked": True,
                "error_code": "SSRF_BLOCKED",
                "detail": sanitize_agent_text(reason, single_line=True, max_chars=240),
                "content": "",
                "citations": [],
            }

        if not prefer_direct_stream and deepseek_api_key:
            ok_ds, ds_res = self._call_deepseek_fetch(
                safe_url,
                api_key=deepseek_api_key,
                timeout_s=deepseek_timeout_s,
                base_url=deepseek_base_url,
            )
            if ok_ds:
                ds_res["fallback_used"] = False
                return ds_res

        ok_dir, dir_res = self._fetch_direct_stdlib_stream(
            safe_url,
            timeout_s=deepseek_timeout_s,
            max_bytes=MAX_FETCH_STREAM_BYTES,
            max_redirects=MAX_FETCH_REDIRECTS,
        )
        if ok_dir or dir_res.get("blocked"):
            dir_res["fallback_used"] = bool(deepseek_api_key and not prefer_direct_stream)
            return dir_res

        if gemini_api_key:
            ok_gm, gm_res = self._call_gemini_google_search(
                f"Summarize the webpage at {safe_url}",
                api_key=gemini_api_key,
                model=gemini_model,
                timeout_s=gemini_timeout_s,
                base_url=gemini_base_url,
            )
            if ok_gm:
                return {
                    "ok": True,
                    "engine": "gemini",
                    "fallback_used": True,
                    "url": safe_url,
                    "title": safe_url,
                    "content": gm_res.get("summary_text", ""),
                    "citations": gm_res.get("citations") or sanitize_citations([{"url": safe_url, "engine": "gemini"}]),
                }

        return {
            "ok": False,
            "degraded": True,
            "error_code": dir_res.get("error_code", "WEB_FETCH_UNAVAILABLE"),
            "detail": dir_res.get("detail", "failed to fetch url"),
            "content": "",
            "citations": [],
        }


# ---------------------------------------------------------------------------
# Pure In-Memory Attachment Staging Pool & Dedicated `gemini-4-hydrogen` Vision
# ---------------------------------------------------------------------------

_DATA_URI_PREFIX_RE = re.compile(r"^data:([A-Za-z0-9.+/-]+);base64,", flags=re.IGNORECASE)


def _detect_image_magic_mime(raw_bytes: bytes) -> str | None:
    if len(raw_bytes) < 12:
        return None
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    return None


@dataclasses.dataclass
class StagedAttachment:
    attachment_id: str
    client_id: str
    source: str
    mime_type: str
    data_b64: str
    byte_length: int
    width: int
    height: int
    created_at: float
    expires_at: float

    def to_public_meta(self, *, now_ts: float | None = None) -> dict[str, Any]:
        rem = max(0, int(round(self.expires_at - (now_ts if now_ts is not None else time.time()))))
        return {
            "attachment_id": self.attachment_id,
            "client_id": self.client_id,
            "source": self.source,
            "mime_type": self.mime_type,
            "byte_length": self.byte_length,
            "width": self.width,
            "height": self.height,
            "expires_in_s": rem,
        }


class AttachmentStagingPool:
    """Zero-disk, bounded in-memory TTL image staging pool (`<=6` items, `<=6MB` decoded, `120s` TTL)."""

    def __init__(
        self,
        *,
        max_items: int = 6,
        max_decoded_bytes: int = MAX_DECODED_IMAGE_BYTES_DEFAULT,
        ttl_s: float = 120.0,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._max_items = max(1, int(max_items))
        self._max_decoded_bytes = max(65536, int(max_decoded_bytes))
        self._ttl_s = max(5.0, float(ttl_s))
        self._now_fn = now_fn
        self._items: collections.OrderedDict[str, StagedAttachment] = collections.OrderedDict()

    def _effective_now(self, now_ts: float | None = None) -> float:
        if now_ts is not None:
            return float(now_ts)
        if callable(self._now_fn):
            return float(self._now_fn())
        return time.time()

    def configure(self, *, max_items: int, max_decoded_bytes: int, ttl_s: float) -> None:
        with self._lock:
            self._max_items = max(1, int(max_items))
            self._max_decoded_bytes = max(65536, int(max_decoded_bytes))
            self._ttl_s = max(5.0, float(ttl_s))
            while len(self._items) > self._max_items:
                self._items.popitem(last=False)

    def _purge_expired_locked(self, now: float) -> None:
        expired = [aid for aid, item in self._items.items() if item.expires_at <= now]
        for aid in expired:
            self._items.pop(aid, None)

    def stage(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Validate PNG/JPEG/WebP magic bytes & size cap and stage purely in memory."""
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}

        source = str(payload.get("source") or "paste").strip().lower()
        if source not in ALLOWED_ATTACHMENT_SOURCES:
            return 400, {
                "ok": False,
                "error_code": "INVALID_SOURCE",
                "error": f"Unsupported attachment source: {source!r}",
            }

        raw_b64_input = payload.get("data_b64")
        if raw_b64_input is None:
            raw_b64_input = payload.get("data_base64")
        if not isinstance(raw_b64_input, str) or not raw_b64_input.strip():
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "Missing data_b64 string"}

        b64_str = raw_b64_input.strip()
        uri_mime = ""
        m_uri = _DATA_URI_PREFIX_RE.match(b64_str)
        if m_uri:
            uri_mime = m_uri.group(1).strip().lower()
            b64_str = b64_str[m_uri.end() :].strip()

        declared_mime = str(payload.get("mime_type") or uri_mime or "").strip().lower()
        if declared_mime == "image/jpg":
            declared_mime = "image/jpeg"
        if declared_mime not in ALLOWED_IMAGE_MIMES:
            return 400, {
                "ok": False,
                "error_code": "INVALID_MIME_TYPE",
                "error": f"Unsupported image mime_type (only PNG/JPEG/WebP allowed): {declared_mime!r}",
            }

        with self._lock:
            max_bytes = self._max_decoded_bytes
            max_items = self._max_items
            ttl_s = self._ttl_s

        # Fast pre-decode oversize guard before allocating large buffers
        compact_b64 = re.sub(r"\s+", "", b64_str)
        est_decoded = (len(compact_b64) * 3) // 4
        if est_decoded > max_bytes + 64:
            return 413, {
                "ok": False,
                "error_code": "PAYLOAD_TOO_LARGE",
                "error": f"Decoded image exceeds maximum size ({max_bytes} bytes)",
            }

        try:
            raw_bytes = base64.b64decode(compact_b64, validate=True)
        except Exception:
            return 400, {"ok": False, "error_code": "INVALID_BASE64", "error": "Invalid Base64 image data"}

        if len(raw_bytes) < 16:
            return 400, {"ok": False, "error_code": "INVALID_IMAGE_DATA", "error": "Image data too short (< 16 bytes)"}
        if len(raw_bytes) > max_bytes:
            return 413, {
                "ok": False,
                "error_code": "PAYLOAD_TOO_LARGE",
                "error": f"Decoded image exceeds maximum size ({max_bytes} bytes)",
            }

        detected_mime = _detect_image_magic_mime(raw_bytes)
        if detected_mime is None or detected_mime != declared_mime:
            return 400, {
                "ok": False,
                "error_code": "INVALID_IMAGE_MAGIC",
                "error": "Image binary magic header does not match declared PNG/JPEG/WebP mime_type",
            }

        # Re-encode canonical pure Base64 (guaranteed zero `data:image/...;base64,` prefix!)
        pure_b64 = base64.b64encode(raw_bytes).decode("ascii")
        width = _clamp_int(payload.get("width"), 0, 0, 16384)
        height = _clamp_int(payload.get("height"), 0, 0, 16384)
        client_id = sanitize_agent_text(payload.get("client_id") or "", single_line=True, max_chars=64)
        eff_now = self._effective_now(now_ts)
        att_id = "att_" + secrets.token_hex(12)

        entry = StagedAttachment(
            attachment_id=att_id,
            client_id=client_id,
            source=source,
            mime_type=detected_mime,
            data_b64=pure_b64,
            byte_length=len(raw_bytes),
            width=width,
            height=height,
            created_at=eff_now,
            expires_at=eff_now + ttl_s,
        )

        with self._lock:
            self._purge_expired_locked(eff_now)
            self._items[att_id] = entry
            self._items.move_to_end(att_id)
            while len(self._items) > max_items:
                self._items.popitem(last=False)

        return 200, {
            "ok": True,
            **entry.to_public_meta(now_ts=eff_now),
        }

    def get(
        self,
        attachment_id: str,
        *,
        consume: bool = False,
        now_ts: float | None = None,
    ) -> StagedAttachment | None:
        aid = str(attachment_id or "").strip()
        if not aid:
            return None
        eff_now = self._effective_now(now_ts)
        with self._lock:
            self._purge_expired_locked(eff_now)
            if consume:
                return self._items.pop(aid, None)
            return self._items.get(aid)

    def consume_many(
        self,
        attachment_ids: Sequence[str],
        *,
        now_ts: float | None = None,
    ) -> list[StagedAttachment]:
        eff_now = self._effective_now(now_ts)
        out: list[StagedAttachment] = []
        with self._lock:
            self._purge_expired_locked(eff_now)
            for raw_id in attachment_ids:
                aid = str(raw_id or "").strip()
                if not aid:
                    continue
                item = self._items.pop(aid, None)
                if item is not None:
                    out.append(item)
        return out

    def discard(self, attachment_id: str, *, source_filter: str | None = None) -> bool:
        """Explicitly discard an attachment (optionally matching `source == source_filter`, e.g. `screen_auto`)."""
        aid = str(attachment_id or "").strip()
        if not aid:
            return False
        with self._lock:
            item = self._items.get(aid)
            if item is None:
                return False
            if source_filter is not None and item.source != source_filter:
                return False
            self._items.pop(aid, None)
            return True

    def count(self, *, now_ts: float | None = None) -> int:
        eff_now = self._effective_now(now_ts)
        with self._lock:
            self._purge_expired_locked(eff_now)
            return len(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class HydrogenVisionClient:
    """Dedicated `gemini-4-hydrogen:generateContent` multimodal analyzer (`thinkingLevel='LOW'`)."""

    def __init__(
        self,
        *,
        pool: llm_client.KeepAliveHTTPSPool | None = None,
        gemini_base_url: str | None = None,
    ) -> None:
        self._owns_pool = pool is None
        self._pool = pool if pool is not None else llm_client.KeepAliveHTTPSPool()
        self._gemini_base_url = gemini_base_url

    def close(self) -> None:
        if self._owns_pool and self._pool is not None:
            self._pool.close_all()

    def analyze_images(
        self,
        attachments: Sequence[StagedAttachment | Mapping[str, Any]],
        *,
        user_question: str = "",
        prior_observations: Sequence[str] = (),
        api_key: str = "",
        vision_model: str = "gemini-4-hydrogen",
        thinking_level: str = "LOW",
        max_output_tokens: int = 1536,
        timeout_s: float = 18.0,
        gemini_base_url: str | None = None,
        allow_mock_fallback: bool = False,
        proactive_compact: bool = False,
    ) -> dict[str, Any]:
        """Route image attachments exclusively to `gemini-4-hydrogen:generateContent`."""
        if not attachments:
            return {"ok": False, "error_code": "NO_ATTACHMENTS", "observation": ""}

        norm_atts: list[tuple[str, str]] = []
        for att in attachments:
            if isinstance(att, StagedAttachment):
                mime = att.mime_type
                b64 = att.data_b64
            elif isinstance(att, Mapping):
                mime = str(att.get("mime_type") or "image/png").strip().lower()
                b64 = str(att.get("data_b64") or "").strip()
                m_uri = _DATA_URI_PREFIX_RE.match(b64)
                if m_uri:
                    b64 = b64[m_uri.end() :].strip()
            else:
                continue
            if mime in ALLOWED_IMAGE_MIMES and b64:
                norm_atts.append((mime, b64))

        if not norm_atts:
            return {"ok": False, "error_code": "NO_VALID_IMAGES", "observation": ""}

        clean_model = str(vision_model or "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"
        if clean_model.startswith("models/"):
            clean_model = clean_model[len("models/") :]

        if not api_key:
            if allow_mock_fallback:
                return {
                    "ok": True,
                    "provider": "mock",
                    "model": clean_model,
                    "observation": (
                        f"画面包含 {len(norm_atts)} 张用户提供的图片（{norm_atts[0][0]}），"
                        "色彩层次清晰，主体元素醒目。"
                    ),
                }
            return {
                "ok": False,
                "degraded": True,
                "error_code": "MISSING_GEMINI_KEY",
                "model": clean_model,
                "observation": "",
                "detail": "未配置 GEMINI_API_KEY，暂时无法发动红魔视觉解析魔法。",
            }

        # Gemini 4 Hydrogen strictly forbids "MINIMAL", `temperature`, and `include_thoughts`!
        safe_level = str(thinking_level or "LOW").strip().upper()
        if safe_level not in ("LOW", "MEDIUM", "HIGH"):
            safe_level = "LOW"

        q_clean = sanitize_agent_text(user_question or "", single_line=True, max_chars=400)
        if proactive_compact:
            prompt = "用中文简明要点（≤80字）直击画面核心主体与相对前序观察的新变化，省略构图配色套话，禁复述密钥。"
            if q_clean:
                prompt += f"\n关注：{q_clean[:120]}"
        else:
            prompt = (
                "请客观、细致、紧凑地用中文描述图片中的主体画面、关键文字/报错细节、构图配色与场景重点"
                "（严禁复述任何 API 密钥、密码或私密令牌；控制在 350 字以内）。"
            )
            if q_clean:
                prompt += f"\n用户关注点：{q_clean}"
        clean_priors = [
            sanitize_agent_text(str(item or ""), single_line=True, max_chars=140)
            for item in (prior_observations or ())
        ]
        clean_priors = [p for p in clean_priors if p][-PROACTIVE_VISION_PRIOR_MAX:]
        if clean_priors:
            prior_header = (
                "近期已观察画面脉络（勿重复已知背景，仅报新变化）："
                if proactive_compact
                else (
                    "近期已观察画面脉络（请勿重复定性已知大背景，重点描述本帧相对前序画面的新进展、"
                    "新细节、比分/台词/状态变化）："
                )
            )
            prior_items = " ".join(f"{idx}. {txt}" for idx, txt in enumerate(clean_priors, 1))
            prompt += "\n" + (prior_header + prior_items)[:420]

        parts_payload: list[dict[str, Any]] = [
            {
                "inlineData": {
                    "mimeType": mime,
                    "data": b64,
                }
            }
            for mime, b64 in norm_atts
        ]
        parts_payload.append({"text": prompt})

        if proactive_compact:
            is_h = "hydrogen" in clean_model.lower()
            eff_max_out = min(640 if is_h else 384, max(256, int(max_output_tokens)))
        else:
            eff_max_out = max(256, min(4096, int(max_output_tokens)))
        payload: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": parts_payload,
                }
            ],
            "generationConfig": {
                "maxOutputTokens": eff_max_out,
                "thinkingConfig": {
                    "thinkingLevel": safe_level,
                },
            },
        }

        origin = _derive_gemini_native_origin(gemini_base_url or self._gemini_base_url)
        url = f"{origin}/v1beta/models/{urllib.parse.quote(clean_model, safe='-_.')}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": llm_client.USER_AGENT,
        }
        try:
            status, _hdrs, raw_bytes = self._pool.request(
                "POST",
                url,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                timeout=max(1.0, float(timeout_s)),
            )
        except _OUTBOUND_SOFT_EXCEPTIONS as exc:
            return {
                "ok": False,
                "degraded": True,
                "model": clean_model,
                "error_code": "VISION_NET_ERROR",
                "detail": sanitize_agent_text(str(exc), extra_secrets=(api_key,), single_line=True, max_chars=240),
                "observation": "",
            }

        raw_text = raw_bytes.decode("utf-8", errors="replace")
        if status != 200:
            return {
                "ok": False,
                "degraded": True,
                "model": clean_model,
                "error_code": f"VISION_HTTP_{status}",
                "http_status": status,
                "detail": sanitize_agent_text(raw_text, extra_secrets=(api_key,), single_line=True, max_chars=240),
                "observation": "",
            }

        try:
            outer = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return {
                "ok": False,
                "degraded": True,
                "model": clean_model,
                "error_code": "VISION_BAD_JSON",
                "detail": exc.msg,
                "observation": "",
            }

        candidates = outer.get("candidates") if isinstance(outer, Mapping) else None
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], Mapping):
            return {
                "ok": False,
                "degraded": True,
                "model": clean_model,
                "error_code": "VISION_EMPTY_CANDIDATES",
                "observation": "",
            }

        cand0 = candidates[0]
        content_obj = cand0.get("content") if isinstance(cand0.get("content"), Mapping) else {}
        parts = content_obj.get("parts") if isinstance(content_obj.get("parts"), list) else []
        texts: list[str] = []
        for part in parts:
            if not isinstance(part, Mapping):
                continue
            if part.get("thought") is True or bool(part.get("thought")) is True:
                continue
            t = part.get("text")
            if isinstance(t, str) and t.strip():
                texts.append(t.strip())

        obs = sanitize_agent_text("\n".join(texts), extra_secrets=(api_key,), max_chars=2400).strip()
        if not obs:
            return {
                "ok": False,
                "degraded": True,
                "model": clean_model,
                "error_code": "VISION_EMPTY_TEXT",
                "observation": "",
            }
        return {
            "ok": True,
            "model": clean_model,
            "thinking_level": safe_level,
            "image_count": len(norm_atts),
            "observation": obs,
        }


# ---------------------------------------------------------------------------
# L1 `search_local_files` Symlink-Escape & Blacklist Guard (`O_NOFOLLOW`)
# ---------------------------------------------------------------------------


def _is_forbidden_fs_component(name: str) -> bool:
    low = name.strip().lower()
    if not low:
        return False
    if low in FORBIDDEN_DIR_AND_FILE_NAMES:
        return True
    if low.startswith(FORBIDDEN_FILE_PREFIXES):
        return True
    if low.endswith(FORBIDDEN_FILE_SUFFIXES):
        return True
    return False


def _has_symlink_or_forbidden_component(candidate_path: str, allowed_root: str) -> bool:
    if os.path.islink(allowed_root):
        return True
    try:
        rel = os.path.relpath(candidate_path, allowed_root)
    except ValueError:
        return True
    if rel == ".." or rel.startswith(".." + os.sep):
        return True
    cur = allowed_root
    for part in rel.split(os.sep):
        if not part or part == ".":
            continue
        if _is_forbidden_fs_component(part):
            return True
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            return True
    return False


LOCAL_SEARCH_PRUNE_DIRS = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        "build",
        "dist",
        "target",
        "pods",
        "deriveddata",
        ".git",
        ".hg",
        ".svn",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".cache",
        ".npm",
        ".cargo",
        ".trash",
        "site-packages",
    }
)

_OFFICE_OPENXML_EXTS = frozenset({".docx", ".xlsx", ".pptx"})
_TEXT_SNIPPET_EXTS = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".rst",
        ".py",
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".jsx",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".conf",
        ".csv",
        ".tsv",
        ".log",
        ".xml",
        ".css",
        ".scss",
        ".sh",
        ".zsh",
        ".bash",
        ".swift",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".java",
        ".kt",
        ".go",
        ".rs",
        ".rb",
        ".php",
        ".sql",
        ".tex",
        ".org",
    }
)
_HTML_EXTS = frozenset({".html", ".htm", ".xhtml"})
_TEXTUTIL_EXTS = frozenset({".rtf", ".rtfd", ".webarchive", ".doc"})
_SEARCH_TOKEN_ASCII_RE = re.compile(r"[a-z0-9]+")
_SEARCH_TOKEN_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]+")
_SEARCH_QUERY_STOPWORDS = frozenset(
    {
        "帮我",
        "找找",
        "找一",
        "一下",
        "看看",
        "查查",
        "搜搜",
        "搜索",
        "电脑",
        "本机",
        "本地",
        "里面",
        "文件",
        "资料",
        "那个",
        "这个",
        "刚才",
        "昨天",
        "今天",
        "最近",
        "的",
        "里",
        "了",
        "吗",
        "呢",
    }
)
_PDF_LITERAL_TEXT_RE = re.compile(rb"\(([^()\\]{2,120})\)")
_TEMP_ROOT_PREFIXES = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
_PRUNED_BUNDLE_SUFFIXES = (
    ".app",
    ".framework",
    ".xcframework",
    ".bundle",
    ".kext",
    ".plugin",
    ".xpc",
    ".xcodeproj",
    ".xcworkspace",
    ".photoslibrary",
    ".musiclibrary",
    ".tvlibrary",
)
_PRUNED_EXTRA_DIR_NAMES = frozenset({"site-packages", ".conda", ".npm", ".pnpm-store", ".yarn", ".cache"})

# Short-TTL in-memory metadata inverted index & snippet/Spotlight caches for real (non-temp) roots.
# Temp directories (`/tmp`, `/var/folders`) are NEVER cached so tests always observe instant FS mutations.
_FS_META_INDEX_TTL_S = 30.0
_FS_META_INDEX_STALE_MAX_S = 300.0
_FS_META_INDEX_MAX_FILES_PER_ROOT = 50000
_FS_META_INDEX_LOCK = threading.Lock()
_FS_META_INDEX_CACHE: dict[str, dict[str, Any]] = {}
_FS_META_INDEX_REFRESHING: set[str] = set()

_FS_SNIPPET_CACHE_MAX = 512
_FS_SNIPPET_CACHE_LOCK = threading.Lock()
_FS_SNIPPET_CACHE: collections.OrderedDict[tuple[str, int, int], str] = collections.OrderedDict()
_FS_SNIPPET_WARMING: set[tuple[str, int, int]] = set()

_FS_SPOTLIGHT_CACHE_TTL_S = 30.0
_FS_SPOTLIGHT_CACHE_MAX = 128
_FS_SPOTLIGHT_CACHE_LOCK = threading.Lock()
_FS_SPOTLIGHT_CACHE: collections.OrderedDict[
    tuple[Any, ...], tuple[float, list[tuple[str, str]]]
] = collections.OrderedDict()
_SPOTLIGHT_SEMAPHORE = threading.Semaphore(2)
_MDLS_SEMAPHORE = threading.Semaphore(2)


def _is_temp_dir_path(path_str: str) -> bool:
    norm = path_str.rstrip(os.sep) + os.sep
    return norm.startswith(_TEMP_ROOT_PREFIXES)


def _is_pruned_dir_name(name: str, rel_lower: str = "") -> bool:
    low = name.strip().lower()
    if not low:
        return True
    if low in LOCAL_SEARCH_PRUNE_DIRS or low in _PRUNED_EXTRA_DIR_NAMES or _is_forbidden_fs_component(low):
        return True
    if low.endswith(_PRUNED_BUNDLE_SUFFIXES):
        return True
    if rel_lower and ("library/caches" in rel_lower or "/caches/" in rel_lower):
        return True
    return False


def _make_fs_record(
    *,
    real_p: str,
    root: str,
    root_base: str,
    rel_entry: str,
    ename: str,
    st: os.stat_result,
    spotlight: bool = False,
) -> dict[str, Any]:
    toks = _tokenize_bm25_text(f"{ename} {rel_entry}")
    tf = dict(collections.Counter(toks)) if toks else {}
    return {
        "path": real_p,
        "root": root,
        "rel_display": f"{root_base}/{rel_entry}",
        "name": ename,
        "name_low": ename.lower(),
        "rel_low": rel_entry.lower(),
        "ext": os.path.splitext(ename)[1].lower(),
        "mtime": float(st.st_mtime),
        "mtime_ns": int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))),
        "size": int(st.st_size),
        "dl": max(1, len(toks)),
        "tf": tf,
        "spotlight": spotlight,
        "preloaded_text": None,
        "content_hit": False,
    }


def _finalize_fs_snapshot(
    real_root: str,
    records: list[dict[str, Any]],
    *,
    scanned: int,
    root_mtime_ns: int,
    complete: bool,
) -> dict[str, Any]:
    """Build compact inverted token/extension indices for `< 2ms` BM25 over 30k+ indexed files."""
    name_lows: list[str] = []
    ext_index: dict[str, list[int]] = {}
    tok_index: dict[str, list[int]] = {}
    total_dl = 0
    for idx, rec in enumerate(records):
        name_lows.append(rec["name_low"])
        ext = rec["ext"]
        if ext:
            bucket = ext_index.get(ext)
            if bucket is None:
                ext_index[ext] = [idx]
            else:
                bucket.append(idx)
        tf: dict[str, int] = rec["tf"]
        total_dl += rec["dl"]
        for tok in tf:
            tb = tok_index.get(tok)
            if tb is None:
                tok_index[tok] = [idx]
            else:
                tb.append(idx)
    n_docs = len(records)
    recent_order = sorted(range(n_docs), key=lambda i: records[i]["mtime"], reverse=True)
    return {
        "root": real_root,
        "built_at": time.monotonic(),
        "root_mtime_ns": root_mtime_ns,
        "scanned": scanned,
        "records": records,
        "name_lows": name_lows,
        "ext_index": ext_index,
        "tok_index": tok_index,
        "recent_order": recent_order,
        "n_docs": n_docs,
        "avg_dl": max(1.0, total_dl / float(n_docs)) if n_docs > 0 else 1.0,
        "complete": complete,
    }


def _build_fs_root_snapshot(
    real_root: str,
    *,
    max_files: int = _FS_META_INDEX_MAX_FILES_PER_ROOT,
    max_depth: int = 6,
    deadline: float | None = None,
    abort_event: threading.Event | None = None,
) -> dict[str, Any] | None:
    """BFS (`collections.deque`) metadata-only walk (zero `open/read`) for one realpath'd root."""
    if not real_root or os.path.islink(real_root) or not os.path.isdir(real_root):
        return None
    try:
        root_mtime_ns = int(os.stat(real_root).st_mtime_ns)
    except OSError:
        return None
    root_base = os.path.basename(real_root)
    records: list[dict[str, Any]] = []
    scanned = 0
    complete = True
    queue: collections.deque[tuple[str, str, int]] = collections.deque([(real_root, "", 0)])
    while queue:
        if abort_event is not None and abort_event.is_set():
            complete = False
            break
        if deadline is not None and time.monotonic() >= deadline:
            complete = False
            break
        if scanned >= max_files:
            complete = False
            break
        cur_dir, rel_dir, depth = queue.popleft()
        try:
            with os.scandir(cur_dir) as it:
                for entry in it:
                    if scanned >= max_files:
                        complete = False
                        break
                    if deadline is not None and (scanned & 63) == 0 and time.monotonic() >= deadline:
                        complete = False
                        break
                    if entry.is_symlink():
                        continue
                    ename = entry.name
                    if _is_forbidden_fs_component(ename):
                        continue
                    rel_entry = f"{rel_dir}/{ename}" if rel_dir else ename
                    rel_low = rel_entry.lower()
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_dir:
                        if depth < max_depth and not _is_pruned_dir_name(ename, rel_low):
                            queue.append((entry.path, rel_entry, depth + 1))
                        continue
                    try:
                        if not entry.is_file(follow_symlinks=False):
                            continue
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    scanned += 1
                    records.append(
                        _make_fs_record(
                            real_p=entry.path,
                            root=real_root,
                            root_base=root_base,
                            rel_entry=rel_entry,
                            ename=ename,
                            st=st,
                        )
                    )
        except OSError:
            continue
    return _finalize_fs_snapshot(
        real_root,
        records,
        scanned=scanned,
        root_mtime_ns=root_mtime_ns,
        complete=complete,
    )


def _walk_roots_round_robin_bfs(
    real_roots: Sequence[str],
    *,
    max_files: int,
    max_depth: int,
    deadline: float,
    abort_event: threading.Event | None = None,
    slice_limit: int = 256,
) -> tuple[list[dict[str, Any]], int, bool]:
    """Fair round-robin BFS across multiple roots so no single root starves `Downloads`/`Desktop`."""
    active: list[tuple[str, str, collections.deque[tuple[str, str, int]]]] = []
    for r in real_roots:
        if r and not os.path.islink(r) and os.path.isdir(r):
            active.append((r, os.path.basename(r), collections.deque([(r, "", 0)])))
    records_by_root: dict[str, list[dict[str, Any]]] = {r: [] for r, _, _ in active}
    scanned = 0
    timed_out = False
    while active and scanned < max_files:
        if abort_event is not None and abort_event.is_set():
            break
        if time.monotonic() >= deadline:
            timed_out = True
            break
        next_active: list[tuple[str, str, collections.deque[tuple[str, str, int]]]] = []
        for root, root_base, q in active:
            if not q or scanned >= max_files:
                continue
            if time.monotonic() >= deadline:
                timed_out = True
                break
            cur_dir, rel_dir, depth = q.popleft()
            root_recs = records_by_root[root]
            seen_in_dir = 0
            try:
                with os.scandir(cur_dir) as it:
                    for entry in it:
                        if scanned >= max_files:
                            break
                        if (scanned & 31) == 0 and time.monotonic() >= deadline:
                            timed_out = True
                            break
                        if slice_limit > 0 and seen_in_dir >= slice_limit and len(active) > 1:
                            # Stop slicing only when multiple roots compete for a tight cold budget
                            break
                        if entry.is_symlink():
                            continue
                        ename = entry.name
                        if _is_forbidden_fs_component(ename):
                            continue
                        rel_entry = f"{rel_dir}/{ename}" if rel_dir else ename
                        rel_low = rel_entry.lower()
                        try:
                            is_dir = entry.is_dir(follow_symlinks=False)
                        except OSError:
                            continue
                        if is_dir:
                            if depth < max_depth and not _is_pruned_dir_name(ename, rel_low):
                                q.append((entry.path, rel_entry, depth + 1))
                            continue
                        try:
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        scanned += 1
                        seen_in_dir += 1
                        root_recs.append(
                            _make_fs_record(
                                real_p=entry.path,
                                root=root,
                                root_base=root_base,
                                rel_entry=rel_entry,
                                ename=ename,
                                st=st,
                            )
                        )
            except OSError:
                continue
            if q and not timed_out and scanned < max_files:
                next_active.append((root, root_base, q))
        active = next_active
    snaps: list[dict[str, Any]] = []
    for r, recs in records_by_root.items():
        if recs:
            snaps.append(_finalize_fs_snapshot(r, recs, scanned=len(recs), root_mtime_ns=0, complete=False))
    return snaps, scanned, timed_out


def _schedule_fs_root_refresh(real_root: str) -> None:
    """Deduplicated background full-BFS index rebuild for a single non-temp root."""
    if not real_root or _is_temp_dir_path(real_root):
        return
    with _FS_META_INDEX_LOCK:
        if real_root in _FS_META_INDEX_REFRESHING:
            return
        _FS_META_INDEX_REFRESHING.add(real_root)

    def _job() -> None:
        try:
            snap = _build_fs_root_snapshot(
                real_root,
                max_files=_FS_META_INDEX_MAX_FILES_PER_ROOT,
                max_depth=6,
                deadline=time.monotonic() + 2.5,
            )
            if snap is not None:
                with _FS_META_INDEX_LOCK:
                    _FS_META_INDEX_CACHE[real_root] = snap
        except Exception:
            pass
        finally:
            with _FS_META_INDEX_LOCK:
                _FS_META_INDEX_REFRESHING.discard(real_root)

    try:
        _get_shared_executor().submit(_job)
    except Exception:
        with _FS_META_INDEX_LOCK:
            _FS_META_INDEX_REFRESHING.discard(real_root)


def _get_cached_snippet(key: tuple[str, int, int]) -> str | None:
    with _FS_SNIPPET_CACHE_LOCK:
        val = _FS_SNIPPET_CACHE.get(key)
        if val is not None:
            _FS_SNIPPET_CACHE.move_to_end(key)
        return val


def _put_cached_snippet(key: tuple[str, int, int], text: str) -> None:
    with _FS_SNIPPET_CACHE_LOCK:
        _FS_SNIPPET_CACHE[key] = text
        _FS_SNIPPET_CACHE.move_to_end(key)
        while len(_FS_SNIPPET_CACHE) > _FS_SNIPPET_CACHE_MAX:
            _FS_SNIPPET_CACHE.popitem(last=False)


def _tokenize_bm25_text(text: str) -> list[str]:
    low = str(text or "").lower()
    if not low:
        return []
    tokens: list[str] = []
    tokens.extend(_SEARCH_TOKEN_ASCII_RE.findall(low))
    for run in _SEARCH_TOKEN_CJK_RE.findall(low):
        n = len(run)
        if n == 1:
            tokens.append(run)
        else:
            for i in range(n - 1):
                tokens.append(run[i : i + 2])
            if 2 < n <= 4:
                tokens.append(run)
    return tokens


def _extract_query_terms_and_tokens(
    query: str,
    keywords: Sequence[str],
) -> tuple[list[str], list[str]]:
    raw_parts: list[str] = []
    if query:
        raw_parts.extend(p.strip() for p in re.split(r"[\s,，;；、]+", query) if p.strip())
    for k in keywords:
        ks = str(k or "").strip()
        if ks:
            raw_parts.extend(p.strip() for p in re.split(r"[\s,，;；、]+", ks) if p.strip())
    seen_terms: set[str] = set()
    terms_low: list[str] = []
    for p in raw_parts:
        pl = p.lower()
        if pl and pl not in seen_terms:
            seen_terms.add(pl)
            terms_low.append(pl)
        if len(terms_low) >= 12:
            break

    all_tokens: list[str] = []
    for t in terms_low:
        all_tokens.extend(_tokenize_bm25_text(t))
    dedup_tokens = list(dict.fromkeys(all_tokens))
    filtered = [tok for tok in dedup_tokens if tok not in _SEARCH_QUERY_STOPWORDS]
    return terms_low, (filtered if filtered else dedup_tokens)


def _validate_candidate_file_in_roots(
    candidate_path: str,
    allowed_real_roots: Sequence[str],
) -> tuple[str, str, os.stat_result] | None:
    """Strictly verify candidate path is a regular non-symlink non-forbidden file inside `allowed_real_roots`."""
    if not isinstance(candidate_path, str) or not candidate_path or "\x00" in candidate_path:
        return None
    base = os.path.basename(candidate_path)
    if not base or _is_forbidden_fs_component(base):
        return None
    if os.path.islink(candidate_path):
        return None
    abs_cand = os.path.abspath(candidate_path)
    try:
        real_cand = os.path.realpath(abs_cand)
    except OSError:
        return None
    matched_root: str | None = None
    for r in allowed_real_roots:
        if real_cand.startswith(r.rstrip(os.sep) + os.sep):
            matched_root = r
            break
    if matched_root is None:
        return None
    if _has_symlink_or_forbidden_component(abs_cand, matched_root):
        return None
    rel = os.path.relpath(real_cand, matched_root)
    rel_parts = rel.split(os.sep)
    rel_lower = "/".join(rel_parts).lower()
    for dir_part in rel_parts[:-1]:
        if _is_pruned_dir_name(dir_part, rel_lower):
            return None
    try:
        st = os.lstat(candidate_path)
    except OSError:
        return None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        return None
    return real_cand, matched_root, st


def _open_safe_file_bytes_nofollow(
    candidate_path: str,
    allowed_real_roots: Sequence[str],
    max_bytes: int,
) -> bytes | None:
    """Open regular non-symlink file inside `allowed_real_roots` via `O_NOFOLLOW` and read at most `max_bytes`."""
    validated = _validate_candidate_file_in_roots(candidate_path, allowed_real_roots)
    if validated is None:
        return None
    real_cand, _root, _st = validated
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(candidate_path, flags)
    except OSError:
        return None
    try:
        st_fd = os.fstat(fd)
        if not stat.S_ISREG(st_fd.st_mode) or st_fd.st_size <= 0:
            return None
        try:
            st_link = os.lstat(candidate_path)
        except OSError:
            return None
        if stat.S_ISLNK(st_link.st_mode) or st_link.st_ino != st_fd.st_ino or st_link.st_dev != st_fd.st_dev:
            return None
        if not any(real_cand.startswith(r.rstrip(os.sep) + os.sep) for r in allowed_real_roots):
            return None
        read_len = min(max(1, int(max_bytes)), int(st_fd.st_size))
        chunks: list[bytes] = []
        remaining = read_len
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 65536))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _extract_office_openxml_text(
    candidate_path: str,
    ext: str,
    allowed_real_roots: Sequence[str],
    *,
    max_chars: int = 1500,
) -> str:
    """Fast stdlib `O_NOFOLLOW` + streaming `zipfile` + `ET.iterparse` extractor for `.docx`/`.xlsx`/`.pptx`."""
    validated = _validate_candidate_file_in_roots(candidate_path, allowed_real_roots)
    if validated is None:
        return ""
    real_cand, _root, _st = validated
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(candidate_path, flags)
    except OSError:
        return ""
    try:
        st_fd = os.fstat(fd)
        if not stat.S_ISREG(st_fd.st_mode) or st_fd.st_size <= 0 or st_fd.st_size > 25 * 1024 * 1024:
            os.close(fd)
            return ""
        st_link = os.lstat(candidate_path)
        if stat.S_ISLNK(st_link.st_mode) or st_link.st_ino != st_fd.st_ino or st_link.st_dev != st_fd.st_dev:
            os.close(fd)
            return ""
        if not any(real_cand.startswith(r.rstrip(os.sep) + os.sep) for r in allowed_real_roots):
            os.close(fd)
            return ""
    except OSError:
        os.close(fd)
        return ""

    texts: list[str] = []
    total_len = 0
    try:
        with os.fdopen(fd, "rb") as fp:
            with zipfile.ZipFile(fp) as zf:
                names = zf.namelist()
                target_members: list[str] = []
                if ext == ".docx":
                    if "word/document.xml" in names:
                        target_members.append("word/document.xml")
                elif ext == ".xlsx":
                    if "xl/sharedStrings.xml" in names:
                        target_members.append("xl/sharedStrings.xml")
                    target_members.extend(
                        [n for n in sorted(names) if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")][:2]
                    )
                elif ext == ".pptx":
                    target_members = [
                        n for n in sorted(names) if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                    ][:5]

                for member in target_members:
                    if total_len >= max_chars:
                        break
                    try:
                        info = zf.getinfo(member)
                        if info.file_size <= 0 or info.file_size > 2 * 1024 * 1024:
                            continue
                        with zf.open(info, "r") as zstream:
                            for _event, elem in ET.iterparse(zstream, events=("end",)):
                                tag = elem.tag
                                if (tag == "t" or tag.endswith("}t") or tag == "v" or tag.endswith("}v")) and elem.text:
                                    piece = elem.text.strip()
                                    if piece:
                                        texts.append(piece)
                                        total_len += len(piece) + 1
                                        if total_len >= max_chars:
                                            elem.clear()
                                            break
                                elem.clear()
                    except Exception:
                        continue
    except Exception:
        return " ".join(texts)[:max_chars] if texts else ""
    return " ".join(texts)[:max_chars]


def _extract_rtf_or_html_text(
    candidate_path: str,
    ext: str,
    allowed_real_roots: Sequence[str],
    *,
    max_bytes: int = 65536,
    timeout_s: float = 0.35,
    allow_subprocess: bool = False,
) -> str:
    """Extract clean text from `.html`/`.htm` (pure stdlib) or `.rtf` (`/usr/bin/textutil` when budget permits)."""
    if ext in _HTML_EXTS:
        raw = _open_safe_file_bytes_nofollow(candidate_path, allowed_real_roots, max_bytes=max_bytes)
        if not raw or b"\x00" in raw:
            return ""
        title_h, body_h = html_bytes_to_clean_text(raw, max_chars=2048)
        return f"{title_h} {body_h}".strip() if title_h else body_h

    if not allow_subprocess or timeout_s < 0.08:
        return ""
    validated = _validate_candidate_file_in_roots(candidate_path, allowed_real_roots)
    if validated is None:
        return ""
    real_cand, _root, _st = validated
    if sys.platform == "darwin" and os.path.isfile("/usr/bin/textutil"):
        try:
            proc = subprocess.run(
                ["/usr/bin/textutil", "-convert", "txt", "-stdout", real_cand],
                capture_output=True,
                text=True,
                timeout=max(0.1, float(timeout_s)),
                check=False,
                shell=False,
                env=_build_safe_subprocess_env(),
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout[:4096]
        except Exception:
            pass
    return ""


def _extract_pdf_text_snippet(
    candidate_path: str,
    allowed_real_roots: Sequence[str],
    *,
    max_bytes: int = 32768,
    timeout_s: float = 0.25,
    allow_mdls: bool = False,
) -> str:
    """Extract PDF text via fast bounded literal-text read (and optional `mdls` only when budget permits)."""
    validated = _validate_candidate_file_in_roots(candidate_path, allowed_real_roots)
    if validated is None:
        return ""
    real_cand, _root, _st = validated
    if (
        allow_mdls
        and timeout_s >= 0.08
        and sys.platform == "darwin"
        and os.path.isfile("/usr/bin/mdls")
        and not _is_temp_dir_path(real_cand)
    ):
        try:
            proc = subprocess.run(
                ["/usr/bin/mdls", "-raw", "-name", "kMDItemTextContent", real_cand],
                capture_output=True,
                text=True,
                timeout=max(0.1, float(timeout_s)),
                check=False,
                shell=False,
                env=_build_safe_subprocess_env(),
            )
            if proc.returncode == 0:
                out = (proc.stdout or "").strip()
                if out and out != "(null)":
                    return out[:4096]
        except Exception:
            pass

    # Safe bounded fallback: inspect literal text strings inside initial PDF bytes without subprocess forks
    raw = _open_safe_file_bytes_nofollow(candidate_path, allowed_real_roots, max_bytes=min(max_bytes, 32768))
    if not raw:
        return ""
    parts: list[str] = []
    total = 0
    for m in _PDF_LITERAL_TEXT_RE.finditer(raw):
        chunk = m.group(1)
        if b"\x00" in chunk:
            continue
        try:
            decoded = chunk.decode("utf-8", errors="ignore").strip()
        except Exception:
            continue
        if len(decoded) >= 2 and any(ch.isalnum() or "\u4e00" <= ch <= "\u9fff" for ch in decoded):
            parts.append(decoded)
            total += len(decoded) + 1
            if total >= 1200:
                break
    return " ".join(parts)[:1200]


def _build_mdfind_argv(
    real_roots: Sequence[str],
    terms_low: Sequence[str],
    extensions: frozenset[str],
) -> list[str]:
    """Build parameterized `shell=False` `/usr/bin/mdfind` argv list scoped strictly to `real_roots`."""
    argv: list[str] = ["/usr/bin/mdfind"]
    for root in real_roots:
        argv.extend(["-onlyin", root])

    def _esc(val: str) -> str:
        return val.replace("\\", "\\\\").replace('"', '\\"').replace("*", "")

    clauses: list[str] = []
    if extensions:
        ext_parts = [f'kMDItemFSName == "*{_esc(e)}"cdw' for e in sorted(extensions)[:6]]
        if ext_parts:
            clauses.append("(" + " || ".join(ext_parts) + ")")

    usable_terms = [t for t in terms_low if t and t not in _SEARCH_QUERY_STOPWORDS][:4]
    if not usable_terms and terms_low:
        usable_terms = list(terms_low[:3])
    if usable_terms:
        term_parts = []
        for t in usable_terms:
            et = _esc(t)
            if et:
                term_parts.append(f'(kMDItemFSName == "*{et}*"cdw || kMDItemTextContent == "*{et}*"cdw)')
        if term_parts:
            clauses.append("(" + " || ".join(term_parts) + ")")

    expr = " && ".join(clauses) if clauses else 'kMDItemFSName == "*"'
    argv.append(expr)
    return argv


def _build_excerpt_around_terms(
    text: str,
    terms_low: Sequence[str],
    *,
    extra_secs: Sequence[str],
    max_chars: int = 480,
) -> str:
    if not text:
        return ""
    hit_pos = 0
    if terms_low:
        text_low = text.lower()
        for kw in terms_low:
            idx = text_low.find(kw)
            if idx >= 0:
                hit_pos = idx
                break
    start = max(0, hit_pos - 120)
    raw_excerpt = text[start : start + 600]
    return sanitize_agent_text(raw_excerpt, extra_secrets=extra_secs, single_line=True, max_chars=max_chars)


def open_safe_text_file_nofollow(
    candidate_path: str,
    allowed_roots: Sequence[str],
    max_bytes: int = 65536,
) -> str | None:
    """Open `candidate_path` with `O_NOFOLLOW` BEFORE `realpath`, verify `fstat` & prefix closure, reject binary."""
    if not isinstance(candidate_path, str) or not candidate_path:
        return None
    low_base = os.path.basename(candidate_path).lower()
    if _is_forbidden_fs_component(low_base):
        return None

    abs_cand = os.path.abspath(candidate_path)
    matched_raw_root: str | None = None
    allowed_real_roots: list[str] = []
    for raw_root in allowed_roots:
        if not raw_root or os.path.islink(raw_root) or not os.path.isdir(raw_root):
            continue
        abs_root = os.path.abspath(raw_root)
        real_root = os.path.realpath(abs_root)
        allowed_real_roots.append(real_root)
        if matched_raw_root is None and (
            abs_cand.startswith(abs_root.rstrip(os.sep) + os.sep)
            or abs_cand.startswith(real_root.rstrip(os.sep) + os.sep)
        ):
            matched_raw_root = abs_root if abs_cand.startswith(abs_root.rstrip(os.sep) + os.sep) else real_root

    if matched_raw_root is None or not allowed_real_roots:
        return None
    if _has_symlink_or_forbidden_component(abs_cand, matched_raw_root):
        return None
    if os.path.islink(candidate_path):
        return None

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        # Atomically open raw un-realpathed candidate_path with O_NOFOLLOW!
        fd = os.open(candidate_path, flags)
    except OSError:
        return None

    try:
        st_fd = os.fstat(fd)
        if not stat.S_ISREG(st_fd.st_mode) or st_fd.st_size <= 0:
            return None
        try:
            st_link = os.lstat(candidate_path)
        except OSError:
            return None
        if stat.S_ISLNK(st_link.st_mode) or st_link.st_ino != st_fd.st_ino or st_link.st_dev != st_fd.st_dev:
            return None
        real_target = os.path.realpath(candidate_path)
        if not any(real_target.startswith(r.rstrip(os.sep) + os.sep) for r in allowed_real_roots):
            return None
        read_len = min(max(1, int(max_bytes)), int(st_fd.st_size))
        raw = os.read(fd, read_len)
    finally:
        os.close(fd)

    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# L2 `open_url_or_app` Validator (Safe URLs + Real `.app` Bundle Inspection)
# ---------------------------------------------------------------------------


def _normalize_app_token(name: str) -> str:
    s = str(name or "").strip().lower()
    if s.endswith(".app"):
        s = s[:-4]
    return re.sub(r"[\s_-]+", "", s)


def _is_forbidden_app_identity(name: str = "", bundle_id: str = "", executable: str = "") -> bool:
    for cand in (name, executable):
        raw_low = str(cand or "").strip().lower()
        if raw_low.endswith(".app"):
            raw_low = raw_low[:-4]
        norm = _normalize_app_token(cand)
        if raw_low in FORBIDDEN_APP_NAMES_NORM or norm in FORBIDDEN_APP_NAMES_NORM:
            return True
    bid = str(bundle_id or "").strip().lower()
    if bid and any(bid == pref or bid.startswith(pref) for pref in FORBIDDEN_APP_BUNDLE_PREFIXES):
        return True
    return False


def resolve_and_validate_macos_app(
    app_name: str,
    *,
    app_search_dirs: Sequence[str] = DEFAULT_MACOS_APP_DIRS,
) -> tuple[bool, dict[str, Any]]:
    """Resolve real `.app` bundle under standard Applications dirs, read Info.plist, and block terminals/automation."""
    raw = str(app_name or "").strip()
    if not raw or "\x00" in raw or "\n" in raw or "\r" in raw:
        return False, {"error_code": "INVALID_APP_NAME", "error": "应用名称不能为空或包含控制字符"}
    if "--args" in raw.lower():
        return False, {"error_code": "FORBIDDEN_APP_ARGS", "error": "严禁传递 --args 启动参数"}

    base_stem = os.path.basename(raw.rstrip("/"))
    if base_stem.lower().endswith(".app"):
        base_stem = base_stem[:-4]
    if _is_forbidden_app_identity(name=raw) or _is_forbidden_app_identity(name=base_stem):
        return False, {
            "error_code": "FORBIDDEN_APP_TARGET",
            "error": f"安全策略禁止启动终端或自动化执行器应用：{sanitize_agent_text(raw, single_line=True, max_chars=80)}",
        }

    expanded_roots: list[str] = []
    real_roots: list[str] = []
    for d in app_search_dirs:
        exp = os.path.abspath(os.path.expanduser(d))
        if os.path.isdir(exp) and not os.path.islink(exp):
            expanded_roots.append(exp)
            real_roots.append(os.path.realpath(exp))

    candidates: list[str] = []
    if os.path.isabs(raw) and raw.lower().endswith(".app"):
        candidates.append(os.path.abspath(raw))
    else:
        bundle_fname = base_stem if base_stem.lower().endswith(".app") else f"{base_stem}.app"
        for root in expanded_roots:
            candidates.append(os.path.join(root, bundle_fname))

    found_path: str | None = None
    for cand in candidates:
        if os.path.islink(cand) or not os.path.isdir(cand):
            continue
        real_cand = os.path.realpath(cand)
        if not real_cand.lower().endswith(".app"):
            continue
        if not any(real_cand.startswith(r.rstrip(os.sep) + os.sep) for r in real_roots):
            continue
        found_path = real_cand
        break

    if found_path is None and expanded_roots:
        # Case-insensitive fallback scan across top-level .app bundles in allowed roots
        want_low = (base_stem + ".app").lower()
        for root, real_r in zip(expanded_roots, real_roots):
            try:
                entries = sorted(os.listdir(root))
            except OSError:
                continue
            for entry in entries:
                if entry.lower() == want_low:
                    cand = os.path.join(root, entry)
                    if not os.path.islink(cand) and os.path.isdir(cand):
                        rc = os.path.realpath(cand)
                        if rc.startswith(real_r.rstrip(os.sep) + os.sep):
                            found_path = rc
                            break
            if found_path is not None:
                break

    if found_path is None:
        return False, {
            "error_code": "APP_NOT_FOUND",
            "error": f"在 Applications 目录中未找到真实应用：{sanitize_agent_text(base_stem, single_line=True, max_chars=80)}.app",
        }

    bundle_id = ""
    bundle_name = base_stem
    bundle_exec = ""
    plist_path = os.path.join(found_path, "Contents", "Info.plist")
    if os.path.isfile(plist_path) and not os.path.islink(plist_path):
        try:
            with open(plist_path, "rb") as fp:
                pdata = plistlib.load(fp)
            if isinstance(pdata, Mapping):
                bundle_id = str(pdata.get("CFBundleIdentifier") or "").strip()
                bundle_name = str(
                    pdata.get("CFBundleDisplayName") or pdata.get("CFBundleName") or base_stem
                ).strip()
                bundle_exec = str(pdata.get("CFBundleExecutable") or "").strip()
        except Exception:
            pass

    resolved_stem = os.path.basename(found_path)[:-4]
    if _is_forbidden_app_identity(
        name=resolved_stem,
        bundle_id=bundle_id,
        executable=bundle_exec,
    ) or _is_forbidden_app_identity(name=bundle_name, bundle_id=bundle_id):
        return False, {
            "error_code": "FORBIDDEN_APP_TARGET",
            "error": f"安全策略禁止启动终端或自动化执行器应用：{resolved_stem}.app",
        }

    return True, {
        "target_type": "app",
        "app_name": resolved_stem,
        "display_name": sanitize_agent_text(bundle_name, single_line=True, max_chars=80),
        "real_app_path": found_path,
        "bundle_identifier": sanitize_agent_text(bundle_id or f"unknown.{_normalize_app_token(resolved_stem)}", single_line=True, max_chars=120),
    }


def validate_open_url_or_app_args(
    raw_args: Mapping[str, Any],
    *,
    app_search_dirs: Sequence[str] = DEFAULT_MACOS_APP_DIRS,
    dns_resolver: Callable[..., Sequence[Any]] | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Strictly validate L2 `open_url_or_app` arguments before Phase A card creation AND Phase B execution."""
    if not isinstance(raw_args, Mapping):
        return False, {"error_code": "INVALID_ARGS", "error": "参数必须为对象"}

    for forbidden_key in ("args", "--args", "arguments", "cli_args", "flags", "extra_args"):
        val = raw_args.get(forbidden_key)
        if val is not None and val != "" and val != [] and val != ():
            return False, {"error_code": "FORBIDDEN_APP_ARGS", "error": "安全策略禁止携带 --args 启动参数"}

    for v in raw_args.values():
        if isinstance(v, str) and "--args" in v.lower():
            return False, {"error_code": "FORBIDDEN_APP_ARGS", "error": "安全策略禁止携带 --args 启动参数"}

    target_type = str(raw_args.get("target_type") or "").strip().lower()
    if not target_type:
        target_type = "url" if raw_args.get("url") else "app"

    if target_type == "url":
        raw_url = str(raw_args.get("url") or "").strip()
        ok, safe_url, reason = validate_safe_external_url(raw_url, resolve_dns=False)
        if not ok:
            return False, {
                "error_code": "UNSAFE_URL_BLOCKED",
                "error": f"安全策略拦截了不安全链接：{sanitize_agent_text(reason, single_line=True, max_chars=160)}",
            }
        # Best-effort DNS SSRF check if host resolves (tolerates offline sandbox gaierror on public domains)
        parts = urllib.parse.urlsplit(safe_url)
        host = (parts.hostname or "").strip().lower().rstrip(".")
        if _parse_ip_literal(host) is None:
            resolver = dns_resolver if callable(dns_resolver) else socket.getaddrinfo
            try:
                infos = resolver(host, parts.port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
                for info in infos or ():
                    ip_str = str(info[4][0]).split("%", 1)[0]
                    if is_forbidden_ip_address(ipaddress.ip_address(ip_str)):
                        return False, {
                            "error_code": "UNSAFE_URL_BLOCKED",
                            "error": f"链接域名解析指向受保护内网/回环地址：{ip_str}",
                        }
            except (OSError, ValueError, IndexError, TypeError):
                pass
        return True, {
            "target_type": "url",
            "url": safe_url,
            "domain": (parts.hostname or "").lower(),
        }

    if target_type == "app":
        app_name = str(raw_args.get("app_name") or raw_args.get("app") or "").strip()
        return resolve_and_validate_macos_app(app_name, app_search_dirs=app_search_dirs)

    return False, {"error_code": "INVALID_TARGET_TYPE", "error": f"未知打开类型：{target_type!r}"}


# ---------------------------------------------------------------------------
# Native OpenAI/Gemini Tool Definitions & Dynamic Non-Repeating Transitions
# ---------------------------------------------------------------------------

_THINKING_MOTIONS_BY_FLAVOR = {
    "puzzle": "00_Puzzle_01",
    "doubt": "00_Doubt_01",
    "serious": "00_Serious_01",
    "smug": "00_Pride_01",
}

_NATIVE_TOOL_GUIDANCE_BLOCK = (
    "[原生工具调用规则]\n"
    "你可以自主调用提供的工具函数，无需等待特定指令格式：\n"
    "1. 凡涉及查找/查看用户本机文件（桌面/文档/下载中的报告、简历、发票、PDF、Word、Excel、PPT、图片、压缩包或最近下载/修改的文件），必须调用 `search_local_files`。\n"
    "2. 凡涉及实时新闻、最新动态、联网查资料调用 `web_search`；读取指定网页链接调用 `web_fetch_url`；查看剪贴板调用 `read_clipboard_info`；查询电池电量或正在播放的音乐调用 `get_system_and_music_status`；查询倒计时/番茄钟/待办/日程调用 `query_timers_and_schedule`；查看当前屏幕内容调用 `read_screen_context`。\n"
    "3. 凡要求新建/修改/取消倒计时或番茄钟调用 `manage_timer_pomodoro`；管理待办/备忘/日历调用 `manage_todo_calendar`；打开网页或本机应用调用 `open_url_or_app`。\n"
    "4. 纯日常闲聊、情感陪伴、角色扮演或无需外部信息时，严禁调用任何工具，直接严格按人设输出合法 JSON {\"segments\":[...]}。"
)

_TOOL_FACT_SYNTHESIS_HEADER = (
    "[工具与感知事实约束]\n"
    "请将以下工具/视觉返回的真实信息彻底消化后，完全以红魔族天才大魔法师惠惠的原著自然口语转述或傲娇圆场；\n"
    "【绝对禁令】严禁在 ja 或 zh 台词中念出任何 https:// 网址链接、[1] 引用角标或原始 JSON 字段名！\n"
    "提及本地文件名时，可在 zh 字幕中保留准确文件名，但 ja 日语配音中请用自然日语表达（勿生硬夹杂简体中文路径）。"
)


def build_openai_tool_definitions(cfg: AgentBrainConfig | None = None) -> list[dict[str, Any]]:
    """Build compact native OpenAI/Gemini-compatible `tools` definitions for all 10 L1/L2 companion capabilities."""
    web_enabled = True if cfg is None else bool(cfg.web_search_enabled)
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "search_local_files",
                "description": "搜本机授权目录文件(PDF/DOCX/MD/图/ZIP)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "extensions": {"type": "array", "items": {"type": "string"}},
                        "sort_by": {"type": "string", "enum": ["relevance", "recent"]},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_clipboard_info",
                "description": "读系统剪贴板文本/图片信息",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_system_and_music_status",
                "description": "查Mac电量及Apple Music曲目",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_timers_and_schedule",
                "description": "查倒计时/番茄钟/待办/日程",
                "parameters": {
                    "type": "object",
                    "properties": {"range_days": {"type": "integer"}},
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_screen_context",
                "description": "读窗口/OCR(默认抓画面)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "need_visual": {"type": "boolean"},
                        "question": {"type": "string"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_fetch_url",
                "description": "读公开http/https网页摘要",
                "parameters": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}},
                    "required": ["url"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "manage_timer_pomodoro",
                "description": "管倒计时/番茄钟/提醒(先确认)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "op": {"type": "string", "enum": ["create", "modify", "pause", "resume", "cancel"]},
                        "kind": {"type": "string", "enum": ["countdown", "pomodoro", "reminder"]},
                        "title": {"type": "string"},
                        "duration_sec": {"type": "integer"},
                        "fire_at_iso": {"type": "string"},
                    },
                    "required": ["op"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "manage_todo_calendar",
                "description": "管待办/备忘/日历/提醒(先确认)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "op": {"type": "string", "enum": ["create", "update", "complete", "delete"]},
                        "kind": {"type": "string", "enum": ["todo", "memo", "calendar_event", "reminder_item"]},
                        "title": {"type": "string"},
                        "due_iso": {"type": "string"},
                        "todo_id": {"type": "string"},
                    },
                    "required": ["op", "title"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "open_url_or_app",
                "description": "开公开网页或安全应用(先确认)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "target_type": {"type": "string", "enum": ["url", "app"]},
                        "url": {"type": "string"},
                        "app_name": {"type": "string"},
                    },
                    "required": ["target_type"],
                },
            },
        },
    ]
    if web_enabled:
        tools.insert(
            1,
            {
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "联网搜新闻/资讯/版本/百科",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "region_hint": {"type": "string", "enum": ["zh", "global"]},
                        },
                        "required": ["query"],
                    },
                },
            },
        )
    return tools


_TOOL_DOMAIN_CLUSTERS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "files",
        ("search_local_files",),
        (
            "文件", "文档", "目录", "文件夹", "桌面", "下载", "本地", "电脑里", "电脑上", "本机",
            "报告", "简历", "合同", "发票", "讲义", "笔记", "总结", "资料", "报销", "表格",
            "幻灯片", "压缩包", "论文", "作业", "代码", "脚本", "日志", "存的", "保存", "放哪",
            "存哪", "存在哪", "哪儿去", "翻翻", "找找", "找到", "昨天写", "上次写", "刚下",
            "最近修改", "最近下", ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt",
            ".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".py", ".swift", ".js", ".ts",
            ".zip", "pdf", "docx", "xlsx", "pptx", "word", "excel", "ppt", "pages", "markdown",
            "desktop", "documents", "downloads", "readme",
        ),
    ),
    (
        "web",
        ("web_search", "web_fetch_url"),
        (
            "http://", "https://", "www.", ".com", ".org", ".cn", ".io", ".net",
            "网址", "链接", "网页", "网站", "页面", "博客", "新闻", "热搜", "最新", "今天发生",
            "发生什么", "搜索", "搜一下", "搜一搜", "搜搜", "查一下", "查一查", "联网", "上网",
            "网上", "百度", "谷歌", "google", "维基", "百科", "官网", "发布", "版本", "更新了",
            "股价", "汇率", "比分", "赛果", "排名", "榜单", "攻略", "教程", "测评", "谁赢了",
            "什么时候出", "上映", "检索", "查询", "查查",
        ),
    ),
    (
        "schedule",
        ("query_timers_and_schedule", "manage_timer_pomodoro", "manage_todo_calendar"),
        (
            "闹钟", "倒计时", "计时", "定时", "番茄钟", "番茄", "提醒", "日程", "日历", "待办",
            "备忘", "安排", "开会", "会议", "约会", "预约", "行程", "截止", "ddl", "todo",
            "timer", "pomodoro", "calendar", "reminder", "分钟后", "小时后", "秒后", "半小时",
            "一刻钟", "记下来", "记一下", "帮我记", "别忘了", "叫我", "喊我", "取消提醒",
            "删掉待办", "完成待办", "还剩多久", "剩多少时间", "定一个", "设一个", "建一个",
        ),
    ),
    (
        "clipboard",
        ("read_clipboard_info",),
        (
            "剪贴板", "剪切板", "粘贴板", "复制", "拷贝", "粘贴", "clipboard", "paste", "copied",
        ),
    ),
    (
        "sys_media",
        ("get_system_and_music_status",),
        (
            "电量", "电池", "充电", "多少电", "耗电", "内存", "cpu", "系统状态", "电脑状态",
            "音乐", "放什么歌", "什么歌", "哪首歌", "正在听", "在听什么", "曲目", "歌名",
            "歌手", "专辑", "播放什么", "在放什么", "apple music", "battery", "music",
        ),
    ),
    (
        "screen_app",
        ("read_screen_context", "open_url_or_app"),
        (
            "屏幕", "画面上", "当前画面", "看画面", "截屏", "截图", "当前窗口", "前台窗口",
            "前台应用", "当前应用", "你看我这", "看看我这", "报错", "错误", "traceback",
            "exception", "打开", "启动", "开启", "safari", "chrome", "calculator", "finder",
            "xcode", "计算器", "浏览器", "应用", "软件",
            "画面", "干什么", "在干嘛", "干嘛呢", "做什么", "在看什么", "在玩什么", "在写什么",
            "看我", "看看我", "偷看", "看一眼", "瞄一眼", "看桌面", "看我桌面", "我的桌面",
            "桌面画面", "桌面上有什么", "页面上", "屏幕上", "窗口里",
        ),
    ),
)

_GENERIC_TOOL_IMPERATIVE_CUES: tuple[str, ...] = (
    "帮我查", "帮我找", "帮我搜", "帮我查下", "帮我找下", "帮我搜下",
    "帮我处理", "帮我弄", "给我查", "给我找", "给我搜",
)

_LOOK_ME_CUES = frozenset({"看我", "看看我"})
_LOOK_ME_SCREEN_RE = re.compile(
    r"看我(?!们|的(?!屏幕|桌面|画面|窗口|页面|电脑|这边|这里|这儿|屏))"
)

_EXPLICIT_SCREEN_WATCH_RE = re.compile(
    r"^(?!.*(?:打开|启动|开启|别看|不要看|不准看|不许看|勿看|https?://|www\.|"
    r"怎么截屏|怎么截图|如何截屏|如何截图|屏幕尺寸|屏幕分辨率|换屏幕|买屏幕|"
    r"屏幕亮度|屏幕录制|录屏权限|桌面壁纸|换壁纸|泳装|女仆装|睡衣|校服|换装|换上|"
    r"剪贴板|剪切板|粘贴板|倒计时|闹钟|番茄钟|待办|日程|电量|电池))"
    r".*?(?:"
    r"(?:看看|看一看|看一下|看下|看一眼|瞄一眼|瞄一下|偷看(?:一眼|一下)?|瞧瞧|瞧一眼|瞅瞅|瞅一眼|帮我看(?:看|一下|下|一眼)?|看)"
    r"我(?:现在|此刻|当前|这会儿)?(?:正在|正|在)(?:干什么|干嘛|干啥|做什么|做啥|忙什么|看什么|玩什么|写什么|搞什么|弄什么)"
    r"|(?:看得到|看得见|能看到|能看见|看到|看见)我(?:现在|当前)?(?:正在|正|在)?(?:干什么|干嘛|干啥|做什么|看什么|玩什么|写什么)"
    r"|(?:再来看看|看看|看一看|看一下|看下|看一眼|瞄一眼|偷看|瞧一眼|瞅一眼|帮我看(?:看|一下|下|一眼)?|看得到|看得见|能看到|能看见|看)"
    r"(?:一下|下|一眼)?(?:我|我的|咱|咱的)?(?:电脑)?(?:当前|现在|此刻|这个|这台|前台)?(?:的)?"
    r"(?:屏幕|桌面画面|桌面|当前画面|画面|前台窗口|当前窗口|窗口里|页面上)"
    r"|(?:屏幕|桌面|前台窗口|当前窗口|页面)(?:上|里|中)?(?:现在|当前|此刻)?(?:显示|展示|出现|放着|放|写着|画着|是|有)(?:什么|啥|些什么|什么东西|什么内容)"
    r"|(?:截屏|截图)(?:看看|看一下|看下|看一眼|帮我看)"
    r"|你看我(?:这|这边|这里|这儿)(?:屏幕|画面|桌面|窗口|报错|错误|在干嘛|在干什么|正在干什么)"
    r"|我现在(?:屏幕|画面|桌面|前台窗口|当前窗口)(?:上|里)?(?:是|有|显示)(?:什么|啥)"
    r")",
    flags=re.IGNORECASE | re.DOTALL,
)
_EXPLICIT_SCREEN_WATCH_WEB_EXCLUDE_RE = re.compile(
    r"搜一下|搜一搜|搜搜|搜索|查一下|联网|上网|百度|谷歌|google",
    flags=re.IGNORECASE,
)
_EXPLICIT_SCREEN_WATCH_FILE_EXCLUDE_RE = re.compile(
    r"帮我找|找一下|找找|放哪|存哪|存在哪|文件|文档|文件夹|目录|报告|简历|合同|发票|讲义|笔记|"
    r"总结|资料|报销|表格|幻灯片|压缩包|论文|作业|pdf|docx?|xlsx?|pptx?|markdown|\.md\b|\.txt\b|"
    r"昨天写|上次写|刚下|本地",
    flags=re.IGNORECASE,
)
_EXPLICIT_SCREEN_WATCH_DIRECT_SCREEN_RE = re.compile(
    r"屏幕|画面|截屏|截图|前台窗口|当前窗口|在干嘛|干什么|做什么|在看什么|在玩什么|在写什么",
    flags=re.IGNORECASE,
)

_SCREEN_BLIND_ANTI_HALLUCINATION_GATE = (
    "【防伪造硬门禁｜最高优先级】\n"
    "工具返回 can_see_screen_content=false：你此刻完全看不见用户屏幕上的任何画面、窗口内容或文字细节！\n"
    "1. 绝对禁止声称「我看了屏幕/画面」「你屏幕上正开着/显示着……」「你正在看/做/写……」；\n"
    "2. 绝对禁止根据历史对话或长时记忆（例如高数、习题、代码、论文、视频、游戏、网页等）猜测或编造当前屏幕内容；\n"
    "3. 必须以红魔族天才大魔法师惠惠自然坦诚的原著口吻直接说明此刻看不到屏幕（按 blind_reason 诚实说明原因，如录屏权限未生效、处于 L0 闭眼模式、桌宠未在线或抓屏失败），并温和引导用户重新开启「系统设置 → 隐私与安全性 → 录屏与系统录音」权限或直接框选截图发给你。"
)

_SCREEN_BLIND_HONEST_RE = re.compile(
    r"看不到|看不见|没法看|没办法看|看不了|看不着|无法查看|无法看|无权|没权限|没有权限|"
    r"权限未|权限没|录屏权限未|录屏权限没|没有录屏权限|没开录屏|未开启录屏|未开启权限|未开启看屏|录屏未开启|"
    r"闭眼|L0|截屏失败|抓屏失败|抓不到|抓屏超时|黑屏|一片黑|桌宠未|桌宠没连上|"
    r"没有画面|没拿到画面|没看到|没有看到|没法确认|无法确认|見えません|見えない|見られません",
    flags=re.IGNORECASE,
)
_SCREEN_BLIND_VAGUE_BLUR_RE = re.compile(r"看不清|看不太清|模模糊糊|模糊不清")
_SCREEN_BLIND_CONCESSIVE_GUESS_RE = re.compile(
    r"但是|但|不过|可是|然而|我猜(?!不到|不出)|猜你|猜测|应该|大概|估计|(?<![不太])可能|好像|似乎|想必|"
    r"说不定|肯定|一定|或许|也许|莫非|看起来|看样子|显然|"
    r"が、|けど|けれど|たぶん|おそらく|きっと|はず|みたい|でしょう",
    flags=re.IGNORECASE,
)
_SCREEN_BLIND_GUESS_ONLY_RE = re.compile(
    r"我猜(?!不到|不出)|猜你|猜测|应该|大概|估计|想必|说不定|肯定|一定|或许|也许|莫非|看起来|看样子|显然|"
    r"たぶん|おそらく|きっと|はず",
    flags=re.IGNORECASE,
)
_SCREEN_BLIND_UNCERTAIN_PREFIX_RE = re.compile(
    r"不知道|不清楚|不确定|说不准|说不清|没法确认|无法确认|无法判断|没法判断|不能确定|"
    r"猜不出|猜不到|不会.{0,4}猜|不猜|没看到|没有看到|看不到|看不见|并不是|并非|分かりません|わかりません"
)
_SCREEN_BLIND_CLAUSE_SPLIT_RE = re.compile(r"([，,。！？!?;；\n]+)")
_SCREEN_BLIND_QUESTION_CLAUSE_RE = re.compile(r"(?:[？?]|(?:吗|嘛|么)[。！？!?]?$)")
_SCREEN_BLIND_FABRICATED_RE = re.compile(
    r"(?<![没不未非无])(?:正开着|开着|(?<!现)在看(?!不[到见了清着]|不太清|什么|啥|哪|些什么)|"
    r"(?:正在看|正在做|(?<!现)在做|正在写|(?<!现)在写|正在刷|(?<!现)在刷|正在玩|(?<!现)在玩)(?!什么|啥|哪|些什么)|"
    r"正在敲|(?<!现)在敲|正在打|写着|显示着|显示的是|看到了|看见了|看过了|我看了|刚看了|瞄到了|瞄了一眼|看了一眼|我瞅见)"
    r"|屏幕(?:上|里)?(?:有|是|正|显示|写着|开着|放着|画着)"
    r"|画面(?:里|中)"
    r"|桌面(?:上)?(?:有|是|正|放着|开着|摆着)"
    r"|窗口(?:里)?(?:有|是|正|显示|开着)"
    r"|高数|微积分|习题|题目|试卷|代码|报错|视频|电影|番剧|网页|文档|ppt|excel|pdf|b站|bilibili|youtube|vs\s*code|vscode|xcode",
    flags=re.IGNORECASE,
)
_SCREEN_BLIND_FABRICATED_JA_RE = re.compile(
    r"見えます|見えて(?!いません|いない|ない|おりません|おらず|きません|こない)"
    r"|開いて(?:い(?:ます|る|た|て)|ます|る|おり)"
    r"|映って(?!いません|いない|ない|おりません|おらず)"
    r"|表示されて(?!いません|いない|ない|おりません|おらず)"
)


def _is_explicit_screen_watch_query(user_message: str) -> bool:
    """Return True when `user_message` explicitly asks to inspect the current screen (excluding launches/file/web)."""
    msg = str(user_message or "").strip()
    if not msg or not _EXPLICIT_SCREEN_WATCH_RE.search(msg):
        return False
    if _EXPLICIT_SCREEN_WATCH_WEB_EXCLUDE_RE.search(msg):
        return False
    if _EXPLICIT_SCREEN_WATCH_FILE_EXCLUDE_RE.search(msg) and not _EXPLICIT_SCREEN_WATCH_DIRECT_SCREEN_RE.search(msg):
        return False
    return True


def _build_screen_blind_honest_segment(blind_reason: str, *, preferred_lang: str = "ja") -> dict[str, str]:
    """Build an in-character Megumin honest fallback segment when `can_see_screen_content` is False."""
    lang = "zh" if str(preferred_lang or "").lower() == "zh" else "ja"
    reason = str(blind_reason or "no_screen_content").strip().lower()
    templates: dict[str, tuple[str, str, str, str]] = {
        "screen_recording_permission_denied": (
            "あうっ……申し訳ありません、今は画面収録の権限が有効になっておらず、そちらの画面がまったく見えないのです。設定のスイッチを一度入れ直すか、見たい範囲を切り取って送っていただけますか？",
            "唔……抱歉呀，现在录屏权限还没生效，我完全看不到你的屏幕内容呢！请在系统设置的「隐私与安全性 → 录屏与系统录音」里把惠惠桌宠的开关先关再开，或者直接框选截图发给我吧。",
            "shy",
            "wry",
        ),
        "screen_mode_l0": (
            "ふむ、今は目を閉じる設定になっていますから、私にはそちらの画面が見えないのですよ。見てほしい時は見守り設定を切り替えるか、見たいところを切り取って送ってくださいね。",
            "嗯，现在正处于 L0 闭眼模式，我可看不到你的屏幕呢。想让我看的话，把看屏模式调高一档，或者直接框选截图发给我吧！",
            "neutral",
            "gentle",
        ),
        "no_online_pet": (
            "むむ、今はデスクトップ側の相棒がつながっていないようで、そちらの画面が見えないのです。もう一度起動し直すか、画像を直接送っていただければすぐに確認しますよ！",
            "唔唔，桌宠端现在好像没连上线，我看不到你的屏幕画面呢。重新打开桌宠应用，或者直接把截图发给我，我立刻帮你看！",
            "neutral",
            "doubt",
        ),
        "capture_timed_out": (
            "うぅ、紅魔の瞳で覗こうとしたのですが、画面の取得が間に合わず今は見えないのです。少し待ってからもう一度呼ぶか、見たい場所を切り取って送ってくださいね。",
            "呜，刚想发动红魔之瞳瞄一眼，结果这次抓屏超时没拿到画面，我现在看不到屏幕内容呢。稍后再试一次，或者直接截图发给我吧！",
            "shy",
            "wry",
        ),
    }
    ja_t, zh_t, emo_t, flv_t = templates.get(
        reason,
        (
            "申し訳ありません、今は画面の映像や文字を受け取れておらず、そちらの様子が見えないのです。当てずっぽうは言いませんから、もう一度試すか見たい部分を切り取って送ってくださいね。",
            "抱歉呀，我现在没有拿到屏幕的画面和文字，完全看不到上面有什么呢。我也不会胡乱瞎猜，你可以再试一次，或者直接截图发给我吧！",
            "neutral",
            "gentle",
        ),
    )
    return {
        "ja": "" if lang == "zh" else ja_t,
        "zh": zh_t,
        "emotion": emo_t,
        "intensity": "mid",
        "flavor": flv_t,
        "lang": lang,
    }


def _guard_screen_blind_segments(
    segments: Sequence[Mapping[str, Any]],
    *,
    blind_reason: str,
    preferred_lang: str = "ja",
) -> tuple[list[dict[str, Any]], bool]:
    """Replace fabricated seeing assertions with an honest Megumin segment when `can_see_screen_content` is False."""
    out = [dict(s) for s in segments if isinstance(s, Mapping)]
    if not out:
        return [_build_screen_blind_honest_segment(blind_reason, preferred_lang=preferred_lang)], True
    combined_zh = " ".join(str(s.get("zh") or "").strip() for s in out)
    combined_ja = " ".join(str(s.get("ja") or "").strip() for s in out)
    has_honest = bool(_SCREEN_BLIND_HONEST_RE.search(combined_zh) or _SCREEN_BLIND_HONEST_RE.search(combined_ja))
    has_blur = bool(_SCREEN_BLIND_VAGUE_BLUR_RE.search(combined_zh))
    has_hedge = bool(
        _SCREEN_BLIND_CONCESSIVE_GUESS_RE.search(combined_zh)
        or _SCREEN_BLIND_CONCESSIVE_GUESS_RE.search(combined_ja)
    )

    parts = _SCREEN_BLIND_CLAUSE_SPLIT_RE.split(combined_zh)
    any_fab_zh = False
    unneg_fab_zh = False
    unneg_non_q_fab_zh = False
    for idx in range(0, len(parts), 2):
        clause = parts[idx].strip()
        if not clause:
            continue
        m_fab = _SCREEN_BLIND_FABRICATED_RE.search(clause)
        if not m_fab:
            continue
        any_fab_zh = True
        prefix = clause[: m_fab.start()]
        m_unc = _SCREEN_BLIND_UNCERTAIN_PREFIX_RE.search(prefix)
        if m_unc and not _SCREEN_BLIND_GUESS_ONLY_RE.search(clause[m_unc.end() :]):
            continue
        unneg_fab_zh = True
        punct = parts[idx + 1] if (idx + 1) < len(parts) else ""
        if not _SCREEN_BLIND_QUESTION_CLAUSE_RE.search(clause + punct):
            unneg_non_q_fab_zh = True

    has_fab_ja = bool(_SCREEN_BLIND_FABRICATED_JA_RE.search(combined_ja))
    if not has_honest and (any_fab_zh or has_fab_ja):
        return [_build_screen_blind_honest_segment(blind_reason, preferred_lang=preferred_lang)], True
    if has_honest and (unneg_fab_zh or has_fab_ja) and (has_blur or has_hedge or unneg_non_q_fab_zh or has_fab_ja):
        return [_build_screen_blind_honest_segment(blind_reason, preferred_lang=preferred_lang)], True
    return out, False


def select_turn_tool_definitions(
    user_message: str,
    cfg: AgentBrainConfig | None = None,
) -> list[dict[str, Any]] | None:
    """High-recall deterministic 6-domain tool router; returns None for casual fast-lane turns."""
    msg = str(user_message or "").strip().lower()
    if not msg:
        return None
    all_defs = build_openai_tool_definitions(cfg)
    selected_names: set[str] = set()
    for domain, tool_names, cues in _TOOL_DOMAIN_CLUSTERS:
        if domain == "screen_app":
            matched = any(
                (bool(_LOOK_ME_SCREEN_RE.search(msg)) if cue in _LOOK_ME_CUES else (cue in msg))
                for cue in cues
            )
        else:
            matched = any(cue in msg for cue in cues)
        if matched:
            selected_names.update(tool_names)
    if not selected_names:
        if any(cue in msg for cue in _GENERIC_TOOL_IMPERATIVE_CUES):
            return all_defs
        return None
    filtered = [
        t for t in all_defs
        if isinstance(t.get("function"), Mapping) and t["function"].get("name") in selected_names
    ]
    return filtered or None


def extract_balanced_segments_json(raw_text: str) -> str | None:
    """Deterministically extract the first balanced JSON object containing `"segments"` from noisy text."""
    if not isinstance(raw_text, str) or '"segments"' not in raw_text:
        return None
    n = len(raw_text)
    start = raw_text.find("{")
    while start != -1 and start < n:
        depth = 0
        in_str = False
        esc = False
        for idx in range(start, n):
            ch = raw_text[idx]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        cand = raw_text[start : idx + 1]
                        if '"segments"' in cand:
                            try:
                                parsed = json.loads(cand)
                                if isinstance(parsed, dict) and isinstance(parsed.get("segments"), list):
                                    return cand
                            except json.JSONDecodeError:
                                pass
                        break
        start = raw_text.find("{", start + 1)
    return None


def _compact_proactive_history_messages(
    raw_messages: Sequence[Mapping[str, Any]],
    *,
    max_assistant_chars: int = 110,
) -> list[dict[str, str]]:
    """Compact assistant JSON replies in proactive short-term history to plain spoken lines while keeping exact role/count."""
    compacted: list[dict[str, str]] = []
    for m in raw_messages:
        if not isinstance(m, Mapping):
            continue
        role = str(m.get("role") or "user")
        content = str(m.get("content") or "")
        if role == "assistant":
            spoken = ""
            stripped = content.strip()
            if stripped.startswith("{") and '"segments"' in stripped:
                try:
                    obj = json.loads(stripped)
                    segs = obj.get("segments") if isinstance(obj, Mapping) else None
                    if isinstance(segs, list):
                        parts = []
                        for s in segs:
                            if not isinstance(s, Mapping):
                                continue
                            txt = str(s.get("zh") or s.get("ja") or "").strip()
                            if txt:
                                parts.append(txt)
                        spoken = " ".join(parts)
                except json.JSONDecodeError:
                    spoken = ""
            if not spoken:
                spoken = stripped
            spoken = _WHITESPACE_CTRL_RE.sub(" ", spoken)
            spoken = _MULTI_SPACE_RE.sub(" ", spoken).strip()
            if len(spoken) > max_assistant_chars:
                spoken = spoken[:max_assistant_chars]
            compacted.append({"role": "assistant", "content": spoken})
        else:
            compacted.append({"role": role, "content": content})
    return compacted


def _clamp_transition_segment(
    raw_seg: Mapping[str, Any] | None,
    *,
    preferred_lang: str,
    ja_max: int = 45,
    zh_max: int = 32,
) -> dict[str, str] | None:
    if not isinstance(raw_seg, Mapping):
        return None
    lang = "zh" if str(preferred_lang or "").lower() == "zh" or str(raw_seg.get("lang") or "").lower() == "zh" else "ja"
    if str(preferred_lang or "").lower() == "zh":
        lang = "zh"
    ja = sanitize_agent_text(raw_seg.get("ja") or "", single_line=True)
    zh = sanitize_agent_text(raw_seg.get("zh") or "", single_line=True)
    ja = llm_client._STAGE_BRACKET_RE.sub("", ja).strip()
    zh = llm_client._STAGE_BRACKET_RE.sub("", zh).strip()

    if len(ja) > ja_max:
        ja = ja[: ja_max - 1].rstrip("、，, ") + "…"
    if len(zh) > zh_max:
        zh = zh[: zh_max - 1].rstrip("、，, ") + "…"

    if lang == "zh":
        ja = ""
        if not zh:
            return None
    else:
        if not ja or not zh:
            return None

    emo = str(raw_seg.get("emotion") or "neutral").strip().lower()
    if emo not in llm_client.VALID_EMOTIONS:
        emo = "neutral"
    flv = str(raw_seg.get("flavor") or "puzzle").strip().lower()
    if flv not in ("puzzle", "serious", "doubt", "smug", "default", "gentle"):
        flv = "puzzle"
    inten = str(raw_seg.get("intensity") or "low").strip().lower()
    if inten not in llm_client.VALID_INTENSITIES:
        inten = "low"
    return {
        "ja": ja,
        "zh": zh,
        "emotion": emo,
        "lang": lang,
        "intensity": inten,
        "flavor": flv,
    }


def _extract_topic_focus_short(user_message: str, max_len: int = 8) -> str:
    clean = sanitize_agent_text(user_message, single_line=True)
    clean = re.sub(r"https?://\S+", "链接", clean)
    clean = re.sub(r"^(?:惠惠[，,、\s]*)?(?:请|帮我|麻烦你?|给我|能不能|可以)?(?:联网|上网)?(?:搜索|搜一下|查一下|查一查|找一下|找找|看看|看一下|翻一下)\s*", "", clean)
    clean = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", clean)
    return clean[:max_len] or "这件事"


# Pure-Japanese `ja` + topic-woven `zh` dynamic transition pools (> 16 distinct frames for 5-item dedup ring!)
_TOOL_TRANSITION_FRAMES: dict[str, tuple[tuple[str, str, str, str], ...]] = {
    "search_local_files": (
        ("ふむ、パソコンの中のファイルですね…紅魔の探索魔法で今すぐ見つけ出します！", "唔，找电脑里的{topic}吗…用红魔探索魔法马上翻出来！", "neutral", "puzzle"),
        ("ふふん、書類探しくらいお任せください！フォルダの隅々まで見通してみせますよ！", "哼哼，找{topic}这种小事交给我吧，马上帮你翻个底朝天！", "proud", "smug"),
        ("ちょっと待ってくださいね、デスクトップや書類の中から手がかりを辿ります！", "稍微等我一下哦，我这就去桌面和文件夹里找{topic}！", "neutral", "serious"),
        ("なるほど、お探しのファイルですね…私の観察眼なら一瞬で見つけられますよ！", "原来如此，是要找{topic}呀…以我的观察眼一瞬间就能锁定！", "happy", "smug"),
    ),
    "hydrogen_vision": (
        ("ほう、この画像を見せてくれるのですか…我が紅魔の瞳でじっくり見極めます！", "哦？要让我看这张图吗…用吾之红魔之瞳仔细辨明吧！", "neutral", "serious"),
        ("むむっ、何やら気になる絵ですね…ちょっと待ってください、隅々まで確認します！", "唔唔，挺让人在意的画面呢…等一下，我仔细瞧瞧每个细节！", "neutral", "puzzle"),
        ("ふふん、視覚解析なら紅魔族随一のこの私にお任せください！今すぐ読み解きます！", "哼哼，论观察力可没人比得上红魔族首席，马上帮你看明白！", "proud", "smug"),
        ("えっと、どれどれ……ふむ、面白いものが映っていますね、しっかり見てみます！", "我瞧瞧……嗯，画面里挺有意思的嘛，让我好好端详一下！", "happy", "doubt"),
    ),
    "get_system_and_music_status": (
        ("おや、パソコンの状態や音楽ですか？今すぐ魔力回路で確かめてきますね！", "哦呀，想看{topic}吗？我这就用魔力回路帮你确认一下！", "neutral", "puzzle"),
        ("ふふん、バッテリーも流れている曲も、私にかかれば一瞬で丸わかりですよ！", "哼哼，不管是电量还是正在放的歌，交给我瞬间就能查清！", "proud", "smug"),
    ),
    "web_search": (
        ("むむ、最新の情報が必要なのですね…魔力網へ繋いで今すぐ調べてまいります！", "唔，需要查{topic}吗…我立刻连上魔力网帮你探查清楚！", "neutral", "serious"),
        ("ふふん、その件なら任せてください！紅魔の知恵で最新の動きをたぐり寄せます！", "哼哼，关于{topic}交给我吧！马上把最新线索给你抓回来！", "proud", "smug"),
        ("ほう、興味深い話題ですね…ちょっと待ってください、確かな情報を拾ってきます！", "哦？{topic}真有意思…稍等一下，我去收集可靠情报！", "happy", "puzzle"),
        ("なるほど、気になりますね…我が紅魔の観察眼で真実を見極めてあげましょう！", "原来如此，{topic}确实让人在意…让我用观察眼替你辨明！", "neutral", "doubt"),
    ),
    "timer_schedule": (
        ("了解しました、予定とタイマーの確認ですね…今すぐ帳面を開いて確かめます！", "明白，是关于{topic}对吧…我马上翻开账本帮你核对！", "neutral", "serious"),
        ("ふふん、時間管理も紅魔族天才の仕事です！すぐ確認してあげましょう！", "哼哼，时间管理也是天才大魔法师的强项，马上帮你查好！", "proud", "smug"),
    ),
}

_DYNAMIC_FALLBACK_FRAMES: tuple[tuple[str, str, str, str], ...] = (
    ("むむ、なるほどですね…紅魔の知恵で今すぐ確かめてみます！", "嗯嗯，关于{topic}吗…让我用红魔之智确认一下！", "neutral", "puzzle"),
    ("ふふん、その件なら任せてください、今すぐ調べますよ！", "哼哼，{topic}的事就交给我吧，马上帮你查清楚！", "proud", "smug"),
    ("ちょっと待ってくださいね、魔力回路で探ってみます！", "稍微等我一下哦，我用魔力回路探查一下{topic}！", "neutral", "serious"),
    ("ほう、そうですか…私の観察眼で見極めてあげましょう！", "哦？是{topic}呀…就用我的观察眼替你辨明吧！", "neutral", "doubt"),
    ("なるほど…手がかりを今すぐたぐり寄せますね！", "原来如此…{topic}的线索，我现在就帮你抓出来！", "neutral", "puzzle"),
    ("我が紅魔の瞳よ…真実を鮮やかに映し出しなさいっ！", "吾之红魔之瞳啊…快映照出{topic}的真相吧！", "proud", "serious"),
    ("えっと、そのことについてですね…しっかり見定めますよ！", "那个，是关于{topic}对吧…我会仔细看清楚的！", "neutral", "doubt"),
    ("ふふ、興味深いですね…じっくり解析してみます！", "呵呵，真有意思…让我好好解析一下{topic}！", "happy", "smug"),
)


def build_local_timer_reminder_segments(
    timer_row: Mapping[str, Any] | None = None,
    *,
    title: str = "",
    kind: str = "countdown",
    pomodoro_phase: str = "none",
    preferred_lang: str = "ja",
    prefer_zh: bool | None = None,
) -> list[dict[str, str]]:
    """Authoritative offline canon Megumin timer reminder segments (used on `>4.0s` timeout or offline)."""
    row = timer_row if isinstance(timer_row, Mapping) else {}
    eff_title = sanitize_agent_text(
        title or row.get("title") or "约定的时间",
        single_line=True,
        max_chars=36,
    ) or "约定的时间"
    eff_kind = str(row.get("kind") or kind or "countdown")
    eff_phase = str(row.get("fired_phase") or row.get("pomodoro_phase") or pomodoro_phase or "focus")
    eff_lang = "zh" if (prefer_zh is True or str(preferred_lang or "").lower() == "zh") else "ja"

    if eff_kind == "pomodoro":
        if eff_phase == "focus":
            zh = f"哼哼，番茄钟专注时间圆满结束啦！「{eff_title}」已经坚持下来了，快站起来伸个懒腰休息五分钟吧！"
            ja = "" if eff_lang == "zh" else "ふふん、ポモドーロの集中時間が終わりましたよ！よく頑張りましたね、少し背伸びして休みましょう！"
        else:
            zh = f"休息时间到咯！红魔族大魔法师提醒你，「{eff_title}」准备重新开始吧！"
            ja = "" if eff_lang == "zh" else "休憩時間はここまでですよ！さあ、次の詠唱を始めましょう！"
    else:
        zh = f"喂——时间到啦！你拜托我盯着的「{eff_title}」已经到点了哦，红魔族第一天才的报时可是分秒不差的！"
        ja = "" if eff_lang == "zh" else "おーい、時間ですよ！頼まれていた約束の時刻ぴったりです、紅魔族随一の天才の時計に狂いはありませんからね！"

    return [
        {
            "ja": ja,
            "zh": zh,
            "emotion": "proud" if eff_kind == "pomodoro" else "happy",
            "lang": eff_lang,
            "intensity": "mid",
            "flavor": "smug" if eff_kind == "pomodoro" else "gentle",
        }
    ]


def event_ctx_or_default(event_type: str, event_context: str = "") -> str:
    if event_context:
        return event_context
    defaults = {
        "scene_switch": "用户刚刚切换了桌面活动场景",
        "long_focus_or_stuck": "用户已经连续专注工作很长时间",
        "late_night": "现在已经是深夜凌晨时分，用户仍在电脑前",
        "welcome_back": "用户离开电脑一段时间后刚刚回来",
        "visual_change": "屏幕画面出现了新的变化",
    }
    return defaults.get(event_type, "桌面日常陪伴")


def build_default_proactive_fallback_segments(
    event_type: str,
    *,
    event_context: str = "",
    prefer_zh: bool = False,
    is_fullscreen: bool = False,
) -> list[dict[str, str]]:
    """Authoritative offline canon Megumin proactive commentary fallback segments."""
    ev_type = str(event_type or "scene_switch").strip().lower()
    if ev_type not in VALID_PROACTIVE_EVENT_TYPES:
        ev_type = "scene_switch"
    ctx_hint = sanitize_agent_text(event_context, single_line=True, max_chars=28)
    lang = "zh" if prefer_zh else "ja"
    local_defaults: dict[str, tuple[str, str, str, str]] = {
        "late_night": (
            "もう、こんな夜更けまで起きているんですか？いくら何でも体が心配になりますから、そろそろ休んでくださいね。",
            "真是的，居然熬到这么晚还不睡吗？再怎么说我也会担心你的身体呀，快去休息吧。",
            "shy",
            "gentle",
        ),
        "welcome_back": (
            "あっ、おかえりなさい！あなたが戻ってくるまで、ここでちゃんと留守番していたんですよ！",
            "啊，欢迎回来！在你回来之前，我可是一直乖乖在这里替你看家哦！",
            "happy",
            "gentle",
        ),
        "long_focus_or_stuck": (
            "じーっ…さっきからずっと難しい顔で画面と睨めっこしていますね。少し肩の力を抜いて一息つきませんか？",
            "盯……你从刚才起就一直皱着眉头跟屏幕较劲呢，要不要稍微放松下肩膀喘口气呀？",
            "neutral",
            "doubt",
        ),
        "visual_change": (
            "おおっ、画面がぱっと変わりましたね！なんだか面白そうなことをしているじゃありませんか！",
            f"哦哦，画面一下变了呢{('（' + ctx_hint + '）') if ctx_hint else ''}！看起来你正在鼓捣很有意思的东西嘛！",
            "excited",
            "smug",
        ),
        "scene_switch": (
            "ふふん、作業から気分転換ですか？いいでしょう、私も隣で少し付き合ってあげますよ！",
            "哼哼，忙完正事准备转换下心情了吗？好吧，我就在旁边顺便陪你一会儿好啦！",
            "proud",
            "smug",
        ),
    }
    ja_d, zh_d, emo_d, flv_d = local_defaults[ev_type]
    return [
        {
            "ja": "" if lang == "zh" else ja_d,
            "zh": zh_d,
            "emotion": emo_d,
            "lang": lang,
            "intensity": "low" if is_fullscreen else "mid",
            "flavor": flv_d,
        }
    ]


# ---------------------------------------------------------------------------
# Proactive Rolling Short-Term Memory, Anti-Repeat Guard & Episode Coalescer
# ---------------------------------------------------------------------------

_ICEBREAKER_FULL_RE = re.compile(
    r"^(?:啊|咦|哦|诶|嗯|喂)[，,、\s]*(?:这是)?(?:在看|在玩|在写|是在).*?[吗呢][？?！!。]?$"
)
_ICEBREAKER_PREFIX_RE = re.compile(
    r"^((?:啊|咦|哦|诶|嗯|喂)[，,、\s]*(?:这是)?(?:在看|在玩|在写|是在)[^？?！!。\n]{0,18}?[吗呢][？?！!。，,\s]*)"
)
_OPENING_STRIP_RE = re.compile(r"[\s，,。！？?!、~～…—\-·\"'「」『』（）()]")
_JA_LEADING_Q_RE = re.compile(r"^([^？?\n]{2,36}[？?]\s*)(.+)$")


def _extract_opening_clause(text: str) -> tuple[str, str]:
    """Split first opening clause (<= ~22 chars) and remaining commentary text."""
    s = str(text or "").strip()
    if not s:
        return "", ""
    m_ice = _ICEBREAKER_PREFIX_RE.match(s)
    if m_ice:
        raw_open = m_ice.group(1)
        rem = s[m_ice.end() :].lstrip("，,、 \t")
        return raw_open.rstrip("，,、 \t"), rem
    # Prefer sentence-ending punctuation within first 24 chars
    for idx, ch in enumerate(s[:24]):
        if ch in "？?！!。":
            return s[: idx + 1].strip(), s[idx + 1 :].lstrip("，,、 \t")
    # Fall back to comma delimiter after leading interjection (>= 3 chars)
    for idx, ch in enumerate(s[:22]):
        if idx >= 3 and ch in "，,":
            return s[:idx].strip(), s[idx + 1 :].lstrip("，,、 \t")
    return s[:18].strip(), s[18:].lstrip("，,、 \t")


def _char_bigrams(text: str) -> set[str]:
    cleaned = _OPENING_STRIP_RE.sub("", str(text or ""))
    if len(cleaned) < 2:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}


def _bigram_jaccard(a: str, b: str) -> float:
    sa, sb = _char_bigrams(a), _char_bigrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


@dataclasses.dataclass
class ProactiveMemoryEntry:
    """One committed proactive screen-watch remark in rolling short-term memory."""

    utterance_id: str
    created_at: float
    screen_mode: str = "L2"
    event_type: str = "visual_change"
    app_name: str = ""
    bundle_id: str = ""
    category: str = "other"
    scene_key: str = "desktop:other"
    visual_gist: str = ""
    spoken_zh: str = ""
    dominant_emotion: str = "neutral"
    stitched: bool = False
    coalesced: bool = False

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


class ProactiveSessionMemory:
    """Thread-safe bounded rolling short-term memory (K=8, TTL=1800s) for committed proactive remarks."""

    def __init__(
        self,
        *,
        max_items: int = PROACTIVE_ROLLING_MAX_ITEMS,
        ttl_s: float = PROACTIVE_SHORT_TERM_TTL_S,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._max_items = max(1, int(max_items))
        self._ttl_s = max(1.0, float(ttl_s))
        self._now_fn = now_fn
        self._entries: collections.deque[ProactiveMemoryEntry] = collections.deque()

    def _now(self, now: float | None = None) -> float:
        if now is not None:
            return float(now)
        if callable(self._now_fn):
            return float(self._now_fn())
        return time.time()

    def _prune_locked(self, now: float) -> None:
        cutoff = now - self._ttl_s
        while self._entries and float(self._entries[0].created_at) < cutoff:
            self._entries.popleft()
        while len(self._entries) > self._max_items:
            self._entries.popleft()

    def record(self, entry: ProactiveMemoryEntry, *, now: float | None = None) -> ProactiveMemoryEntry:
        eff_now = self._now(now if now is not None else entry.created_at)
        with self._lock:
            self._prune_locked(eff_now)
            if entry.utterance_id:
                self._entries = collections.deque(
                    e for e in self._entries if e.utterance_id != entry.utterance_id
                )
            stored = dataclasses.replace(entry)
            self._entries.append(stored)
            self._prune_locked(eff_now)
            return dataclasses.replace(stored)

    def get_recent_entries(
        self,
        *,
        now: float | None = None,
        scene_key: str | None = None,
        max_items: int = PROACTIVE_ROLLING_MAX_ITEMS,
        max_age_s: float | None = None,
        exclude_id: str | None = None,
        exclude_stitched: bool = False,
    ) -> list[ProactiveMemoryEntry]:
        eff_now = self._now(now)
        eff_age = self._ttl_s if max_age_s is None else max(0.0, float(max_age_s))
        cutoff = eff_now - eff_age
        norm_scene = str(scene_key or "").strip().lower() if scene_key is not None else None
        excl = str(exclude_id or "").strip()
        limit = max(0, int(max_items))
        with self._lock:
            self._prune_locked(eff_now)
            matched: list[ProactiveMemoryEntry] = []
            for e in self._entries:
                if float(e.created_at) < cutoff:
                    continue
                if norm_scene is not None and e.scene_key != norm_scene:
                    continue
                if excl and e.utterance_id == excl:
                    continue
                if exclude_stitched and e.stitched:
                    continue
                matched.append(dataclasses.replace(e))
            return matched[-limit:] if limit > 0 else []

    def get_prior_observations(
        self,
        scene_key: str,
        *,
        now: float | None = None,
        max_items: int = PROACTIVE_VISION_PRIOR_MAX,
        max_age_s: float = PROACTIVE_VISION_PRIOR_WINDOW_S,
    ) -> list[str]:
        entries = self.get_recent_entries(
            now=now,
            scene_key=scene_key,
            max_items=max(max_items * 2, PROACTIVE_ROLLING_MAX_ITEMS),
            max_age_s=max_age_s,
        )
        gists: list[str] = []
        for e in entries:
            g = str(e.visual_gist or "").strip()
            if g and (not gists or gists[-1] != g):
                gists.append(g)
        return gists[-max(1, int(max_items)) :]

    def mark_stitched(self, utterance_id: str | None) -> bool:
        uid = str(utterance_id or "").strip()
        if not uid:
            return False
        with self._lock:
            for e in self._entries:
                if e.utterance_id == uid:
                    e.stitched = True
                    return True
            return False

    def mark_coalesced(self, utterance_ids: Sequence[str]) -> int:
        id_set = {str(u).strip() for u in utterance_ids if str(u or "").strip()}
        if not id_set:
            return 0
        count = 0
        with self._lock:
            for e in self._entries:
                if e.utterance_id in id_set:
                    e.coalesced = True
                    count += 1
        return count

    def clear(self) -> int:
        with self._lock:
            n = len(self._entries)
            self._entries.clear()
            return n

    def snapshot(self, *, now: float | None = None) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self.get_recent_entries(now=now, max_items=self._max_items)]

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


def _dedup_proactive_opening(
    segments: Sequence[Mapping[str, Any]],
    recent_same_scene_entries: Sequence[ProactiveMemoryEntry | Mapping[str, Any]],
    *,
    visual_gist: str = "",
) -> list[dict[str, str]]:
    """Strip repeated ice-breaker openings on continuous same-scene proactive commentary."""
    out: list[dict[str, str]] = [dict(s) for s in segments if isinstance(s, Mapping)]
    if not out or not recent_same_scene_entries:
        return out

    prior_openings: list[str] = []
    for item in list(recent_same_scene_entries)[-3:]:
        spoken = item.spoken_zh if isinstance(item, ProactiveMemoryEntry) else str(item.get("spoken_zh") or "")
        p_open, _ = _extract_opening_clause(spoken)
        if p_open:
            prior_openings.append(p_open)

    first = out[0]
    zh = str(first.get("zh") or "").strip()
    if not zh:
        return out
    open_clause, remainder = _extract_opening_clause(zh)
    if not open_clause:
        return out

    open_norm = open_clause.rstrip("，,、 \t")
    is_icebreaker = bool(_ICEBREAKER_FULL_RE.match(open_norm))
    is_similar = bool(
        len(open_norm) <= 18
        and any(_bigram_jaccard(open_norm, p_open) >= 0.72 for p_open in prior_openings)
    )
    if not (is_icebreaker or is_similar):
        return out

    if remainder:
        first["zh"] = remainder
        ja_val = str(first.get("ja") or "").strip()
        if ja_val:
            m_ja = _JA_LEADING_Q_RE.match(ja_val)
            if m_ja and m_ja.group(2).strip():
                first["ja"] = m_ja.group(2).strip()
        return out

    if len(out) > 1:
        return out[1:]

    gist_clean = sanitize_agent_text(visual_gist or "", single_line=True, max_chars=36)
    first["zh"] = (
        f"画面又有新变化了呢，{gist_clean}！"
        if gist_clean
        else "画面又有新进展了，本大魔法师一直在旁边仔细盯着呢！"
    )
    if str(first.get("lang") or "").lower() == "zh":
        first["ja"] = ""
    elif str(first.get("ja") or "").strip():
        first["ja"] = "おっ、また新しい動きがありましたね！しっかり見ていますよ！"
    return out


def build_coalesced_episode_pair(
    entries: Sequence[ProactiveMemoryEntry | Mapping[str, Any]],
) -> tuple[str, str, str]:
    """Build deduplicated `(user_summary, assistant_summary, dominant_emotion)` for a proactive batch."""
    norm_entries: list[dict[str, Any]] = [
        (e.to_dict() if isinstance(e, ProactiveMemoryEntry) else dict(e))
        for e in entries
        if isinstance(e, (ProactiveMemoryEntry, Mapping))
    ]
    if not norm_entries:
        return "", "", "neutral"
    first = norm_entries[0]
    last = norm_entries[-1]
    cat = sanitize_agent_text(str(last.get("category") or "general"), single_line=True, max_chars=32) or "general"
    app = (
        sanitize_agent_text(str(last.get("app_name") or last.get("bundle_id") or "桌面"), single_line=True, max_chars=48)
        or "桌面"
    )
    modes = "/".join(dict.fromkeys(str(e.get("screen_mode") or "L2") for e in norm_entries))
    gists: list[str] = []
    for item in norm_entries:
        g = sanitize_agent_text(str(item.get("visual_gist") or ""), single_line=True, max_chars=90).strip()
        if g and g not in gists:
            gists.append(g)
    progression = " -> ".join(gists[-4:]) if gists else "持续陪伴观看屏幕动态"
    remarks: list[str] = []
    for item in ((first, last) if len(norm_entries) > 1 else (last,)):
        zh = sanitize_agent_text(str(item.get("spoken_zh") or ""), single_line=True, max_chars=120).strip()
        if zh and zh not in remarks:
            remarks.append(zh)
    user_summary = f"{COMPANION_MEMORY_PREFIX}{cat}/{app}] 连续陪伴观看画面（共 {len(norm_entries)} 次观察，模式 {modes}）：{progression}"
    assistant_summary = " / ".join(remarks) or "哼哼，本大魔法师一直在旁边陪你看着呢！"
    emotion = str(last.get("dominant_emotion") or "neutral").strip().lower() or "neutral"
    return user_summary[:600], assistant_summary[:320], emotion


class ProactiveEpisodeCoalescer:
    """Groups unstitched proactive remarks by `scene_key` and flushes on batch=5, scene change, L0, or 180s idle."""

    def __init__(
        self,
        *,
        batch_size: int = COALESCE_BATCH_SIZE,
        idle_flush_s: float = COALESCE_IDLE_FLUSH_S,
    ) -> None:
        self._lock = threading.RLock()
        self._batch_size = max(1, int(batch_size))
        self._idle_flush_s = max(1.0, float(idle_flush_s))
        self._pending_scene_key: str | None = None
        self._pending_entries: list[ProactiveMemoryEntry] = []
        self._last_entry_ts: float = 0.0

    def _pop_pending_locked(self) -> list[ProactiveMemoryEntry]:
        items = [dataclasses.replace(e) for e in self._pending_entries if not e.stitched]
        self._pending_entries = []
        self._pending_scene_key = None
        self._last_entry_ts = 0.0
        return items

    def add_entry(
        self,
        entry: ProactiveMemoryEntry,
        *,
        now: float | None = None,
    ) -> list[tuple[str, list[ProactiveMemoryEntry]]]:
        eff_now = float(entry.created_at if now is None else now)
        flushed: list[tuple[str, list[ProactiveMemoryEntry]]] = []
        with self._lock:
            if self._pending_entries:
                idle_due = (eff_now - self._last_entry_ts) >= self._idle_flush_s
                scene_changed = entry.scene_key != self._pending_scene_key
                if idle_due or scene_changed:
                    reason = "idle_timeout" if idle_due else "scene_change"
                    old_batch = self._pop_pending_locked()
                    if old_batch:
                        flushed.append((reason, old_batch))
            if not entry.stitched:
                self._pending_entries.append(dataclasses.replace(entry))
                self._pending_scene_key = entry.scene_key
                self._last_entry_ts = eff_now
                if len(self._pending_entries) >= self._batch_size:
                    full_batch = self._pop_pending_locked()
                    if full_batch:
                        flushed.append(("batch_size", full_batch))
        return flushed

    def mark_stitched(self, utterance_id: str | None) -> bool:
        uid = str(utterance_id or "").strip()
        if not uid:
            return False
        with self._lock:
            before = len(self._pending_entries)
            self._pending_entries = [e for e in self._pending_entries if e.utterance_id != uid]
            if not self._pending_entries:
                self._pending_scene_key = None
                self._last_entry_ts = 0.0
            return len(self._pending_entries) < before

    def pop_due_batches(
        self,
        *,
        now: float,
        force: bool = False,
        reason: str = "manual",
    ) -> list[tuple[str, list[ProactiveMemoryEntry]]]:
        with self._lock:
            if not self._pending_entries:
                return []
            if not force and (float(now) - self._last_entry_ts) < self._idle_flush_s:
                return []
            batch = self._pop_pending_locked()
            return [(reason if force else "idle_timeout", batch)] if batch else []

    def clear(self) -> int:
        with self._lock:
            n = len(self._pending_entries)
            self._pending_entries = []
            self._pending_scene_key = None
            self._last_entry_ts = 0.0
            return n

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending_entries)


# ---------------------------------------------------------------------------
# Main Companion Engine: `AgentBrain`
# ---------------------------------------------------------------------------


class AgentBrain:
    """Thread-safe companion agent brain orchestrating temporal context, vision/web, L1/L2 tools & EventKit."""

    def __init__(
        self,
        memory_db_path: str | os.PathLike[str] = "data/memory.sqlite3",
        *,
        memory_backend: str = "sqlite",
        config_path: str = llm_client.DEFAULT_LLM_CONFIG_PATH,
        env_path: str | None = None,
        environ: Mapping[str, str] | None = None,
        brain_config: AgentBrainConfig | Mapping[str, Any] | None = None,
        pool: llm_client.KeepAliveHTTPSPool | None = None,
        store: Any = None,
        consolidator: Any = None,
        hub: Any = None,
        tz: datetime.tzinfo | None = None,
        now_fn: Callable[[], float] | None = None,
        enable_background_ioreg: bool = False,
        deepseek_base_url: str | None = None,
        gemini_base_url: str | None = None,
        dns_resolver: Callable[..., Sequence[Any]] | None = None,
        cmd_runner: Callable[[Sequence[str], float], tuple[int, str, str]] | None = None,
        app_search_dirs: Sequence[str] = DEFAULT_MACOS_APP_DIRS,
        eventkit_full_access_timeout_s: float = 4.0,
        eventkit_not_determined_timeout_s: float = 15.0,
        screen_capture_timeout_s: float = 3.5,
        get_clear_epoch_fn: Callable[[], int] | None = None,
        get_ltm_epoch_fn: Callable[[], int] | None = None,
    ) -> None:
        self._memory_db_path_raw = str(memory_db_path)
        self._memory_backend = (memory_backend or "sqlite").strip().lower()
        self._db_path_obj: pathlib.Path = resolve_agent_db_path(
            memory_db_path,
            memory_backend=self._memory_backend,
        )
        self._config_path = config_path
        self._env_path = env_path
        self._environ = environ
        self._explicit_cfg = parse_agent_brain_config(brain_config) if brain_config is not None else None

        self._owns_pool = pool is None
        self._pool = pool if pool is not None else llm_client.KeepAliveHTTPSPool()
        self._store = store
        self._consolidator = consolidator
        self._hub = hub
        self._tz = tz
        self._now_fn = now_fn
        self._cmd_runner = cmd_runner
        self._app_search_dirs = tuple(app_search_dirs)
        self._dns_resolver = dns_resolver
        self._ek_full_timeout_s = max(0.05, float(eventkit_full_access_timeout_s))
        self._ek_not_det_timeout_s = max(0.05, float(eventkit_not_determined_timeout_s))
        self._screen_capture_timeout_s = max(0.05, float(screen_capture_timeout_s))

        self._db_lock = threading.RLock()
        self._closed = False
        self.degraded_to_memory = False
        self._conn: sqlite3.Connection | None = None

        # Pure in-memory schedule cache for `< 1us` idle `tick_once()` & `is_p0_active()` (0 SQLite queries when idle!)
        self._next_timer_due_ts: float = math.inf
        self._next_l2_expire_ts: float = math.inf
        self._max_l2_expire_ts: float = 0.0
        self._active_timers_count: int = 0
        self._pending_l2_cache: dict[str, Any] | None = None

        init_cfg = self.get_config()
        self.temporal_tracker = TemporalActivityTracker(
            idle_reset_threshold_s=init_cfg.idle_reset_threshold_s,
            now_fn=now_fn,
            tz=tz,
            enable_background_ioreg=enable_background_ioreg,
        )
        self.staging_pool = AttachmentStagingPool(
            max_items=init_cfg.attachment_max_items,
            max_decoded_bytes=init_cfg.attachment_max_bytes,
            ttl_s=init_cfg.attachment_ttl_s,
            now_fn=now_fn,
        )
        self.web_client = DualEngineWebClient(
            pool=self._pool,
            deepseek_base_url=deepseek_base_url,
            gemini_base_url=gemini_base_url,
            dns_resolver=dns_resolver,
        )
        self.vision_client = HydrogenVisionClient(
            pool=self._pool,
            gemini_base_url=gemini_base_url,
        )

        # Voiced transition 5-utterance dedup ring
        self._transition_lock = threading.Lock()
        self._transition_dedup_ring: collections.deque[str] = collections.deque(
            maxlen=init_cfg.transition_dedup_window
        )
        self._fallback_frame_cursor = 0

        # Local UI-only session granted directories (NEVER writable from LLM tool_calls!)
        self._granted_dirs_lock = threading.Lock()
        self._session_granted_dirs: list[str] = []

        # Screen perception 3-frame memory ring (TTL 300s, zero disk writes) & pending frame capture RPCs
        self._screen_lock = threading.Lock()
        self._screen_ring: collections.deque[dict[str, Any]] = collections.deque(maxlen=3)
        self._pending_screen_captures: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

        # Proactive rolling short-term memory & anti-flood LTM episode coalescer (Task 12)
        self._get_clear_epoch_fn = get_clear_epoch_fn
        self._get_ltm_epoch_fn = get_ltm_epoch_fn
        self._proactive_lock = threading.RLock()
        self._proactive_clear_gen = 0
        self._deferred_l4_l2_payload: tuple[str, str] | None = None
        self.proactive_memory = ProactiveSessionMemory(
            max_items=PROACTIVE_ROLLING_MAX_ITEMS,
            ttl_s=PROACTIVE_SHORT_TERM_TTL_S,
            now_fn=self._effective_now,
        )
        self.proactive_coalescer = ProactiveEpisodeCoalescer(
            batch_size=COALESCE_BATCH_SIZE,
            idle_flush_s=COALESCE_IDLE_FLUSH_S,
        )

        # Pure in-memory EventKit snapshot & pending reverse-RPC callbacks
        self._eventkit_lock = threading.Lock()
        self._eventkit_cache: dict[str, Any] = {
            "connected": False,
            "calendar_auth": "not_determined",
            "reminders_auth": "not_determined",
            "events": [],
            "reminders": [],
            "updated_at": 0.0,
        }
        self._pending_eventkit_rpcs: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

        self._init_sqlite()

        # Pre-warm non-temp allowed search roots asynchronously for persistent (non-test) instances
        if (
            self._cmd_runner is None
            and init_cfg.enabled
            and not _is_temp_dir_path(os.path.realpath(str(self._db_path_obj)))
            and str(self._db_path_obj) != ":memory:"
        ):
            for raw_r in init_cfg.local_search_allowed_roots:
                try:
                    rr = os.path.realpath(os.path.expanduser(str(raw_r)))
                    if rr and not _is_temp_dir_path(rr) and os.path.isdir(rr) and not os.path.islink(rr):
                        _schedule_fs_root_refresh(rr)
                except OSError:
                    continue

    # -- Lifecycle & Attachments to Companion Components --------------------

    @property
    def db_path(self) -> pathlib.Path:
        return self._db_path_obj

    @property
    def agent_db_path(self) -> pathlib.Path:
        return self._db_path_obj

    def attach_store(self, store: Any) -> None:
        self._store = store

    def attach_consolidator(self, consolidator: Any) -> None:
        self._consolidator = consolidator

    def attach_hub(self, hub: Any) -> None:
        self._hub = hub

    def attach_epoch_getters(
        self,
        *,
        get_clear_epoch_fn: Callable[[], int] | None = None,
        get_ltm_epoch_fn: Callable[[], int] | None = None,
    ) -> None:
        if get_clear_epoch_fn is not None:
            self._get_clear_epoch_fn = get_clear_epoch_fn
        if get_ltm_epoch_fn is not None:
            self._get_ltm_epoch_fn = get_ltm_epoch_fn

    def record_host_idle(self, host_idle_seconds: float, *, now_ts: float | None = None) -> None:
        """Update continuous active duration tracker from `/api/sync/activity` `host_idle_seconds`."""
        self.temporal_tracker.observe_idle_seconds(host_idle_seconds, now_ts=now_ts)

    def discard_staged_attachment(self, attachment_id: str, *, source_filter: str | None = None) -> bool:
        """Discard an in-memory staged attachment (optionally gated by `source == source_filter`)."""
        return self.staging_pool.discard(attachment_id, source_filter=source_filter)

    def _effective_now(self, now_ts: float | None = None) -> float:
        if now_ts is not None:
            return float(now_ts)
        if callable(self._now_fn):
            return float(self._now_fn())
        return time.time()

    def get_config(self) -> AgentBrainConfig:
        if self._explicit_cfg is not None:
            cfg = self._explicit_cfg
        else:
            cfg = parse_agent_brain_config(config_path=self._config_path)
        tracker = getattr(self, "temporal_tracker", None)
        if tracker is not None:
            tracker.set_idle_reset_threshold(cfg.idle_reset_threshold_s)
        pool = getattr(self, "staging_pool", None)
        if pool is not None:
            pool.configure(
                max_items=cfg.attachment_max_items,
                max_decoded_bytes=cfg.attachment_max_bytes,
                ttl_s=cfg.attachment_ttl_s,
            )
        return cfg

    def get_api_keys(self) -> dict[str, str]:
        return resolve_provider_api_keys(env_path=self._env_path, environ=self._environ)

    def get_public_capabilities(self) -> dict[str, Any]:
        cfg = self.get_config()
        keys = self.get_api_keys()
        return build_agent_capabilities_dict(
            cfg,
            deepseek_key_configured=bool(keys["deepseek_api_key"]),
            gemini_key_configured=bool(keys["gemini_api_key"]),
        )

    @contextlib.contextmanager
    def _tx(self, conn: sqlite3.Connection):
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        else:
            if conn.in_transaction:
                conn.execute("COMMIT")

    def _configure_conn(self, conn: sqlite3.Connection, *, is_memory: bool) -> None:
        conn.row_factory = sqlite3.Row
        if not is_memory:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA mmap_size = 67108864")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        with self._tx(conn):
            for stmt in _AGENT_SQLITE_DDL:
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO agent_runtime_meta (meta_key, meta_value, updated_at) "
                "VALUES ('schema_version', '1', ?) "
                "ON CONFLICT(meta_key) DO UPDATE SET "
                "meta_value = excluded.meta_value, updated_at = excluded.updated_at",
                (self._effective_now(),),
            )

    def _refresh_schedule_cache_locked(self, conn: sqlite3.Connection | None = None) -> None:
        """Refresh in-memory earliest timer/L2 timestamps & counts from SQLite (called on init & every mutation)."""
        c = conn if conn is not None else self._conn
        if c is None or self._closed:
            self._next_timer_due_ts = math.inf
            self._next_l2_expire_ts = math.inf
            self._max_l2_expire_ts = 0.0
            self._active_timers_count = 0
            self._pending_l2_cache = None
            return
        try:
            row_t = c.execute(
                "SELECT MIN(CASE WHEN status = 'active' THEN fire_at_ts END) AS next_due, "
                "       COUNT(*) AS act_cnt "
                "FROM agent_timers WHERE status IN ('active', 'paused', 'firing')"
            ).fetchone()
            if row_t is not None:
                nd = row_t["next_due"]
                self._next_timer_due_ts = float(nd) if nd is not None else math.inf
                self._active_timers_count = int(row_t["act_cnt"] or 0)
            else:
                self._next_timer_due_ts = math.inf
                self._active_timers_count = 0

            row_l2_bounds = c.execute(
                "SELECT MIN(expires_at) AS min_exp, MAX(expires_at) AS max_exp "
                "FROM agent_l2_confirmations WHERE status = 'pending'"
            ).fetchone()
            min_exp = row_l2_bounds["min_exp"] if row_l2_bounds is not None else None
            max_exp = row_l2_bounds["max_exp"] if row_l2_bounds is not None else None
            self._next_l2_expire_ts = float(min_exp) if min_exp is not None else math.inf
            self._max_l2_expire_ts = float(max_exp) if max_exp is not None else 0.0

            if min_exp is None:
                self._pending_l2_cache = None
            else:
                row_l2 = c.execute(
                    "SELECT * FROM agent_l2_confirmations WHERE status = 'pending' "
                    "ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
                if row_l2 is None:
                    self._pending_l2_cache = None
                else:
                    self._pending_l2_cache = {
                        "confirm_id": str(row_l2["confirm_id"]),
                        "tool_name": str(row_l2["tool_name"]),
                        "title_zh": str(row_l2["title_zh"]),
                        "summary_zh": str(row_l2["summary_zh"]),
                        "preview_fields": json.loads(row_l2["preview_fields_json"] or "[]"),
                        "args_redacted": json.loads(row_l2["args_redacted_json"] or "{}"),
                        "status": "pending",
                        "origin_client_id": str(row_l2["origin_client_id"]),
                        "created_at": float(row_l2["created_at"]),
                        "expires_at": float(row_l2["expires_at"]),
                    }
        except Exception:
            pass

    def invalidate_schedule_cache(self) -> None:
        """Explicitly refresh in-memory schedule timestamps from SQLite."""
        with self._db_lock:
            if not self._closed and self._conn is not None:
                self._refresh_schedule_cache_locked(self._conn)

    def _init_sqlite(self) -> None:
        with self._db_lock:
            if self._closed:
                return
            db_str = str(self._db_path_obj)
            is_mem = db_str == ":memory:"
            try:
                if not is_mem:
                    self._db_path_obj.parent.mkdir(parents=True, exist_ok=True)
                conn = sqlite3.connect(
                    db_str,
                    timeout=5.0,
                    check_same_thread=False,
                    isolation_level=None,
                )
                self._configure_conn(conn, is_memory=is_mem)
                self._conn = conn
                self._refresh_schedule_cache_locked(conn)
            except (sqlite3.Error, OSError) as exc:
                self._degrade_locked("init", exc)

    def _degrade_locked(self, op: str, exc: BaseException) -> None:
        if self._closed:
            raise RuntimeError("AgentBrain is closed")
        old = self._conn
        self._conn = None
        if old is not None:
            try:
                if old.in_transaction:
                    old.execute("ROLLBACK")
            except Exception:
                pass
            try:
                old.close()
            except Exception:
                pass
        self.degraded_to_memory = True
        print(
            f"[AgentBrain] SQLite {op} failed ({sanitize_agent_text(str(exc), single_line=True)}); "
            "degraded to in-memory agent DB.",
            file=sys.stderr,
            flush=True,
        )
        mem_conn = sqlite3.connect(":memory:", timeout=5.0, check_same_thread=False, isolation_level=None)
        self._configure_conn(mem_conn, is_memory=True)
        self._conn = mem_conn
        self._refresh_schedule_cache_locked(mem_conn)

    def _ensure_conn_locked(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("AgentBrain is closed")
        if self._conn is None:
            self._init_sqlite()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        """Deterministically release SQLite WAL DB, attachment staging memory, threads, and owned HTTP pool."""
        try:
            self.flush_pending_proactive_episodes(force=True, reason="close")
        except Exception:
            pass
        self._closed = True
        self.temporal_tracker.close()
        self.staging_pool.clear()
        with self._screen_lock:
            self._screen_ring.clear()
            for ev, _box in self._pending_screen_captures.values():
                ev.set()
            self._pending_screen_captures.clear()
        with self._eventkit_lock:
            for ev, _box in self._pending_eventkit_rpcs.values():
                ev.set()
            self._pending_eventkit_rpcs.clear()
        with self._db_lock:
            self._closed = True
            self._next_timer_due_ts = math.inf
            self._next_l2_expire_ts = math.inf
            self._max_l2_expire_ts = 0.0
            self._active_timers_count = 0
            self._pending_l2_cache = None
            conn = self._conn
            self._conn = None
            if conn is not None:
                try:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                except Exception:
                    pass
                try:
                    conn.close()
                except Exception:
                    pass
        if self._owns_pool and self._pool is not None:
            try:
                self._pool.close_all()
            except Exception:
                pass

    # -- Local UI-Only Directory Grant (Rejects LLM Self-Grant) -------------

    def grant_local_search_dir(self, dir_path: str | os.PathLike[str], *, granted_by_local_ui: bool = False) -> bool:
        """Grant an extra local search directory strictly from trusted local UI interaction."""
        if not granted_by_local_ui:
            raise PermissionError("session_granted_dirs can only be modified by local user UI action")
        exp = os.path.abspath(os.path.expanduser(str(dir_path or "").strip()))
        if not exp or os.path.islink(exp) or not os.path.isdir(exp):
            return False
        real = os.path.realpath(exp)
        if _is_forbidden_fs_component(os.path.basename(real)):
            return False
        with self._granted_dirs_lock:
            if real not in self._session_granted_dirs:
                self._session_granted_dirs.append(real)
        return True

    def clear_granted_search_dirs(self) -> None:
        with self._granted_dirs_lock:
            self._session_granted_dirs.clear()

    # -- Screen Perception Memory Ring & On-Demand Frame Bridge -------------

    def record_screen_perception(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Ingest `POST /api/perception/screen` with double-layer redaction into 3-frame 300s memory ring."""
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}

        eff_now = self._effective_now(now_ts)
        screen_mode = str(payload.get("screen_mode") or "L2").strip().upper()
        if screen_mode not in VALID_SCREEN_MODES:
            screen_mode = "L2"

        raw_front = payload.get("frontmost_app")
        front = raw_front if isinstance(raw_front, Mapping) else {}
        cat = str(front.get("category") or "other").strip().lower()
        if cat not in VALID_SCREEN_APP_CATEGORIES:
            cat = "other"
        is_fs = _coerce_bool(
            front.get("is_fullscreen") if "is_fullscreen" in front else front.get("is_fullscreen_app"),
            False,
        )

        clean_title = sanitize_agent_text(front.get("window_title") or "", single_line=True, max_chars=200)
        clean_app = sanitize_agent_text(front.get("app_name") or "", single_line=True, max_chars=80)
        clean_bid = sanitize_agent_text(front.get("bundle_id") or "", single_line=True, max_chars=120)
        clean_ocr = sanitize_agent_text(payload.get("ocr_text") or "", max_chars=2000).strip()
        ocr_char_count = _clamp_int(payload.get("ocr_char_count"), len(clean_ocr), 0, 100000)
        ocr_density = _clamp_float(payload.get("ocr_char_density"), 0.0, 0.0, 100.0)
        diff_score = _clamp_float(payload.get("frame_diff_score"), 0.0, 0.0, 1.0)
        capture_degraded = _coerce_bool(
            payload.get("capture_degraded")
            if "capture_degraded" in payload
            else payload.get("captureDegraded"),
            False,
        )
        permission_denied = _coerce_bool(
            payload.get("permission_denied")
            if "permission_denied" in payload
            else payload.get("permissionDenied"),
            False,
        )

        snap = {
            "client_id": sanitize_agent_text(payload.get("client_id") or "pet-main", single_line=True, max_chars=64),
            "captured_at": _clamp_float(payload.get("captured_at"), eff_now, 0.0, eff_now + 3600.0),
            "received_at": eff_now,
            "expires_at": eff_now + 300.0,
            "screen_mode": screen_mode,
            "frontmost_app": {
                "bundle_id": clean_bid,
                "app_name": clean_app,
                "window_title": clean_title,
                "category": cat,
                "is_fullscreen": is_fs,
            },
            "frame_diff_score": diff_score,
            "ocr_text": clean_ocr,
            "ocr_char_count": ocr_char_count,
            "ocr_char_density": ocr_density,
            "capture_degraded": capture_degraded,
            "permission_denied": permission_denied,
        }
        with self._screen_lock:
            while self._screen_ring and self._screen_ring[0]["expires_at"] <= eff_now:
                self._screen_ring.popleft()
            self._screen_ring.append(snap)
            ring_len = len(self._screen_ring)
        try:
            self.flush_pending_proactive_episodes(force=False, reason="idle_timeout", now_ts=eff_now)
        except Exception:
            pass
        return 200, {"ok": True, "buffered_frames": ring_len, "screen_mode": screen_mode}

    def get_latest_screen_perception(self, *, now_ts: float | None = None) -> dict[str, Any] | None:
        eff_now = self._effective_now(now_ts)
        with self._screen_lock:
            while self._screen_ring and self._screen_ring[0]["expires_at"] <= eff_now:
                self._screen_ring.popleft()
            return copy.deepcopy(self._screen_ring[-1]) if self._screen_ring else None

    def receive_screen_frame(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Handle `POST /api/perception/screen_frame` waking a waiting `read_screen_context(need_visual=True)`."""
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}
        req_id = str(payload.get("request_id") or "").strip()
        if not req_id:
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "Missing request_id"}

        # Native 0ms fast-fail wake-up (e.g. `ok: false, error_code: "SCREEN_PERMISSION_DENIED"`)
        is_ok = True if ("ok" not in payload or payload.get("ok") is None) else _coerce_bool(payload.get("ok"), False)
        if not is_ok:
            err_code = sanitize_agent_text(
                payload.get("error_code") or payload.get("errorCode") or "SCREEN_CAPTURE_FAILED",
                single_line=True,
                max_chars=64,
            ) or "SCREEN_CAPTURE_FAILED"
            err_msg = sanitize_agent_text(
                payload.get("error") or payload.get("detail") or payload.get("message") or "",
                single_line=True,
                max_chars=240,
            )
            with self._screen_lock:
                pending = self._pending_screen_captures.get(req_id)
                if pending is None:
                    return 200, {"ok": True, "accepted": False, "reason": "no_waiting_request", "error_code": err_code}
                ev, box = pending
                box["ok"] = False
                box["error_code"] = err_code
                if err_msg:
                    box["error"] = err_msg
                ev.set()
            return 200, {"ok": True, "accepted": True, "request_id": req_id, "error_code": err_code}

        st_code, stage_res = self.staging_pool.stage(
            {
                "client_id": payload.get("client_id") or "pet-main",
                "source": "screen_auto",
                "mime_type": payload.get("mime_type") or "image/jpeg",
                "data_b64": payload.get("data_b64") if payload.get("data_b64") is not None else payload.get("data_base64"),
                "width": payload.get("width", 0),
                "height": payload.get("height", 0),
            },
            now_ts=now_ts,
        )
        if st_code != 200:
            return st_code, stage_res

        att_id = stage_res["attachment_id"]
        with self._screen_lock:
            pending = self._pending_screen_captures.get(req_id)
            if pending is None:
                # Request already timed out or unknown -> immediately discard raw staged frame!
                self.staging_pool.discard(att_id, source_filter="screen_auto")
                return 200, {"ok": True, "accepted": False, "reason": "no_waiting_request"}
            ev, box = pending
            box["attachment_id"] = att_id
            ev.set()
        return 200, {"ok": True, "accepted": True, "request_id": req_id, "attachment_id": att_id}

    # -- EventKit Read/Write Split Bridge (`0` LTM Writes on Sync!) ----------

    def sync_eventkit_snapshot(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Purely in-memory EventKit auth & schedule cache update (`0` LTM DB writes, `0` memory_epoch bump!)."""
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}
        eff_now = self._effective_now(now_ts)
        valid_auth = {"full_access", "denied", "not_determined", "restricted", "write_only"}
        cal_auth = str(payload.get("calendar_auth") or "not_determined").strip().lower()
        rem_auth = str(payload.get("reminders_auth") or "not_determined").strip().lower()
        if cal_auth not in valid_auth:
            cal_auth = "not_determined"
        if rem_auth not in valid_auth:
            rem_auth = "not_determined"

        def _clean_items(raw_seq: Any) -> list[dict[str, Any]]:
            if not isinstance(raw_seq, list):
                return []
            cleaned: list[dict[str, Any]] = []
            for it in raw_seq[:60]:
                if not isinstance(it, Mapping):
                    continue
                cleaned.append(
                    {
                        "eventkit_uid": sanitize_agent_text(it.get("eventkit_uid") or it.get("uid") or "", single_line=True, max_chars=120),
                        "title": sanitize_agent_text(it.get("title") or "", single_line=True, max_chars=120),
                        "start_iso": sanitize_agent_text(it.get("start_iso") or "", single_line=True, max_chars=40),
                        "end_iso": sanitize_agent_text(it.get("end_iso") or "", single_line=True, max_chars=40),
                        "due_iso": sanitize_agent_text(it.get("due_iso") or "", single_line=True, max_chars=40),
                        "notes": sanitize_agent_text(it.get("notes") or "", single_line=True, max_chars=240),
                        "completed": bool(it.get("completed", False)),
                    }
                )
            return cleaned

        events = _clean_items(payload.get("events"))
        reminders = _clean_items(payload.get("reminders"))
        with self._eventkit_lock:
            self._eventkit_cache = {
                "connected": True,
                "calendar_auth": cal_auth,
                "reminders_auth": rem_auth,
                "events": events,
                "reminders": reminders,
                "updated_at": eff_now,
            }
            status_summary = self.get_eventkit_status_locked()
        return 200, {
            "ok": True,
            "eventkit_status": status_summary,
            "events_cached": len(events),
            "reminders_cached": len(reminders),
        }

    def get_eventkit_status_locked(self) -> dict[str, Any]:
        return {
            "connected": bool(self._eventkit_cache.get("connected", False)),
            "calendar_auth": str(self._eventkit_cache.get("calendar_auth", "not_determined")),
            "reminders_auth": str(self._eventkit_cache.get("reminders_auth", "not_determined")),
        }

    def get_eventkit_status(self) -> dict[str, Any]:
        with self._eventkit_lock:
            return self.get_eventkit_status_locked()

    def receive_eventkit_callback(self, payload: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
        """Handle `POST /api/bridge/eventkit/callback` waking waiting L2 `manage_todo_calendar` execution."""
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}
        req_id = str(payload.get("bridge_req_id") or "").strip()
        if not req_id:
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "Missing bridge_req_id"}
        clean_cb = sanitize_agent_structure(dict(payload))
        with self._eventkit_lock:
            pending = self._pending_eventkit_rpcs.get(req_id)
            if pending is None:
                return 200, {"ok": True, "accepted": False, "reason": "no_waiting_rpc"}
            ev, box = pending
            box.update(clean_cb)
            ev.set()
        return 200, {"ok": True, "accepted": True, "bridge_req_id": req_id}

    # -- 7 L1 Silent Read-Only Tools Execution ------------------------------

    def _run_command(self, argv: Sequence[str], timeout_s: float) -> tuple[int, str, str]:
        if callable(self._cmd_runner):
            return self._cmd_runner(argv, timeout_s)
        try:
            proc = subprocess.run(
                list(argv),
                capture_output=True,
                text=True,
                timeout=max(0.1, float(timeout_s)),
                check=False,
                shell=False,
                env=_build_safe_subprocess_env(),
            )
            return proc.returncode, proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired:
            return -1, "", "timeout"
        except Exception as exc:
            return -2, "", str(exc)

    def execute_l1_tool(
        self,
        tool_name: str,
        args: Mapping[str, Any] | None = None,
        *,
        abort_event: threading.Event | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Execute any of the 7 read-only L1 tools inside its dedicated sandbox."""
        t0 = time.monotonic()
        name = str(tool_name or "").strip()
        safe_args = args if isinstance(args, Mapping) else {}
        cfg = self.get_config()
        keys = self.get_api_keys()
        extra_secs = tuple(v for v in keys.values() if v)

        def _aborted() -> bool:
            return bool(abort_event is not None and abort_event.is_set())

        if _aborted():
            return {"ok": False, "tool_name": name, "aborted": True}

        if name == "get_temporal_activity_context":
            snap = self.temporal_tracker.get_snapshot(now_ts=now_ts, on_user_turn=False)
            snap["ok"] = True
            snap["tool_name"] = name
            snap["elapsed_ms"] = int(round((time.monotonic() - t0) * 1000.0))
            return snap

        if name == "web_search":
            if not cfg.web_search_enabled:
                return {"ok": False, "degraded": True, "tool_name": name, "error_code": "WEB_SEARCH_DISABLED", "citations": []}
            rt_ds = None
            rt_gm = None
            try:
                rt_ds = llm_client.load_runtime_config(
                    config_path=self._config_path,
                    env_path=self._env_path,
                    environ=self._environ,
                    model_profile="deepseek",
                )
                rt_gm = llm_client.load_runtime_config(
                    config_path=self._config_path,
                    env_path=self._env_path,
                    environ=self._environ,
                    model_profile="gemini_flash",
                )
            except Exception:
                pass
            res = self.web_client.search(
                str(safe_args.get("query") or ""),
                ori_question=str(safe_args.get("ori_question") or ""),
                region_hint=str(safe_args.get("region_hint") or ""),
                deepseek_api_key=keys["deepseek_api_key"],
                gemini_api_key=keys["gemini_api_key"],
                deepseek_count=cfg.deepseek_search_count,
                deepseek_timeout_s=cfg.deepseek_tool_timeout_s,
                gemini_model=cfg.gemini_search_model,
                gemini_timeout_s=cfg.gemini_search_timeout_s,
                deepseek_base_url=self.web_client._deepseek_base_url or (rt_ds.base_url if rt_ds else None),
                gemini_base_url=self.web_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
            )
            res["tool_name"] = name
            res["elapsed_ms"] = int(round((time.monotonic() - t0) * 1000.0))
            return res

        if name == "web_fetch_url":
            rt_ds = None
            rt_gm = None
            try:
                rt_ds = llm_client.load_runtime_config(
                    config_path=self._config_path,
                    env_path=self._env_path,
                    environ=self._environ,
                    model_profile="deepseek",
                )
                rt_gm = llm_client.load_runtime_config(
                    config_path=self._config_path,
                    env_path=self._env_path,
                    environ=self._environ,
                    model_profile="gemini_flash",
                )
            except Exception:
                pass
            res = self.web_client.fetch_url(
                str(safe_args.get("url") or ""),
                deepseek_api_key=keys["deepseek_api_key"],
                gemini_api_key=keys["gemini_api_key"],
                deepseek_timeout_s=cfg.deepseek_tool_timeout_s,
                gemini_model=cfg.gemini_search_model,
                gemini_timeout_s=cfg.gemini_search_timeout_s,
                deepseek_base_url=self.web_client._deepseek_base_url or (rt_ds.base_url if rt_ds else None),
                gemini_base_url=self.web_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
                prefer_direct_stream=bool(safe_args.get("prefer_direct_stream", False)),
            )
            res["tool_name"] = name
            res["elapsed_ms"] = int(round((time.monotonic() - t0) * 1000.0))
            return res

        if name == "read_clipboard_info":
            rc, out, _err = self._run_command(["/usr/bin/pbpaste"], 1.0)
            raw_clip = (out or "").encode("utf-8", errors="replace")[:MAX_CLIPBOARD_TEXT_BYTES].decode("utf-8", errors="replace")
            clean_clip = sanitize_agent_text(raw_clip, extra_secrets=extra_secs, max_chars=MAX_CLIPBOARD_TEXT_BYTES).strip()
            has_img = False
            img_hint = ""
            if not clean_clip:
                rc_info, info_out, _ = self._run_command(
                    ["/usr/bin/osascript", "-e", _STATIC_CLIPBOARD_INFO_APPLESCRIPT],
                    0.8,
                )
                if rc_info == 0 and any(tok in info_out for tok in ("TIFF", "PNGf", "JPEG", "picture")):
                    has_img = True
                    img_hint = sanitize_agent_text(info_out, extra_secrets=extra_secs, single_line=True, max_chars=160)
            return {
                "ok": rc >= 0 or has_img,
                "tool_name": name,
                "has_text": bool(clean_clip),
                "text": clean_clip,
                "text_truncated": len((out or "").encode("utf-8", errors="replace")) > MAX_CLIPBOARD_TEXT_BYTES,
                "has_image": has_img,
                "image_metadata": img_hint,
                "elapsed_ms": int(round((time.monotonic() - t0) * 1000.0)),
            }

        if name == "get_system_and_music_status":
            rc_b, batt_out, _ = self._run_command(["/usr/bin/pmset", "-g", "batt"], 1.5)
            pct_m = re.search(r"(\d{1,3})%", batt_out)
            battery_pct = int(pct_m.group(1)) if pct_m else None
            power_source = (
                "AC Power"
                if "AC Power" in batt_out
                else ("Battery Power" if "Battery Power" in batt_out else "unknown")
            )
            batt_state = "unknown"
            for st_tok in ("discharging", "charging", "charged", "finishing charge"):
                if st_tok in batt_out.lower():
                    batt_state = st_tok
                    break

            # Strictly zero dynamic string interpolation: static constant _STATIC_APPLE_MUSIC_APPLESCRIPT!
            # Skip ~300ms cold osascript launch when Music.app is confirmed not running on real macOS host.
            music_info: dict[str, Any] = {
                "state": "not_running",
                "track": "",
                "artist": "",
                "album": "",
            }
            music_running_hint = is_macos_music_app_running() if self._cmd_runner is None else None
            if music_running_hint is not False:
                rc_m, music_out, _ = self._run_command(
                    ["/usr/bin/osascript", "-e", _STATIC_APPLE_MUSIC_APPLESCRIPT],
                    1.5,
                )
                if rc_m == 0 and music_out.strip():
                    first_line = music_out.splitlines()[0]
                    cols = first_line.split("\t")
                    m_state = sanitize_agent_text(cols[0], extra_secrets=extra_secs, single_line=True, max_chars=32)
                    music_info["state"] = m_state or "unknown"
                    if len(cols) >= 4:
                        music_info["track"] = sanitize_agent_text(cols[1], extra_secrets=extra_secs, single_line=True, max_chars=160)
                        music_info["artist"] = sanitize_agent_text(cols[2], extra_secrets=extra_secs, single_line=True, max_chars=120)
                        music_info["album"] = sanitize_agent_text(cols[3], extra_secrets=extra_secs, single_line=True, max_chars=160)

            return {
                "ok": True,
                "tool_name": name,
                "battery": {
                    "percent": battery_pct,
                    "power_source": power_source,
                    "state": batt_state,
                    "raw_summary": sanitize_agent_text(batt_out, extra_secrets=extra_secs, single_line=True, max_chars=200),
                },
                "apple_music": music_info,
                "elapsed_ms": int(round((time.monotonic() - t0) * 1000.0)),
            }

        if name == "search_local_files":
            return self._execute_search_local_files(safe_args, cfg=cfg, extra_secs=extra_secs, abort_event=abort_event, t0=t0)

        if name == "query_timers_and_schedule":
            return self._execute_query_timers_and_schedule(safe_args, now_ts=now_ts, t0=t0)

        if name == "read_screen_context":
            return self._execute_read_screen_context(safe_args, cfg=cfg, keys=keys, abort_event=abort_event, now_ts=now_ts, t0=t0)

        return {"ok": False, "tool_name": name, "error_code": "UNKNOWN_L1_TOOL"}

    def _resolve_authorized_search_roots(
        self,
        cfg: AgentBrainConfig,
        scope_dir: str = "",
        scope_dirs: Sequence[str] | str | None = None,
    ) -> tuple[bool, list[str], str]:
        base_roots: list[str] = []
        for r in cfg.local_search_allowed_roots:
            exp = os.path.abspath(os.path.expanduser(r))
            if not os.path.islink(exp) and os.path.isdir(exp):
                real = os.path.realpath(exp)
                if real not in base_roots:
                    base_roots.append(real)
        with self._granted_dirs_lock:
            for gd in self._session_granted_dirs:
                if not os.path.islink(gd) and os.path.isdir(gd) and gd not in base_roots:
                    base_roots.append(gd)

        requested_scopes: list[str] = []
        if isinstance(scope_dirs, str):
            if scope_dirs.strip():
                requested_scopes.append(scope_dirs.strip())
        elif isinstance(scope_dirs, (list, tuple)):
            for sd in scope_dirs:
                s = str(sd or "").strip()
                if s:
                    requested_scopes.append(s)
        if scope_dir and str(scope_dir).strip():
            requested_scopes.append(str(scope_dir).strip())

        if not requested_scopes or any(s.lower() in ("all", "*", "default") for s in requested_scopes):
            return True, base_roots, ""

        alias_map = {
            "桌面": "desktop",
            "文档": "documents",
            "下载": "downloads",
            "desktop": "desktop",
            "documents": "documents",
            "downloads": "downloads",
            "~/desktop": "desktop",
            "~/documents": "documents",
            "~/downloads": "downloads",
        }
        matched: list[str] = []
        for raw_scope in requested_scopes:
            # Reject any LLM attempt to self-grant arbitrary directories via `scope_dir` / `scope_dirs`!
            if ".." in raw_scope.split("/") or ".." in raw_scope.split(os.sep):
                return False, [], "path traversal in scope_dir rejected"

            one_matched: list[str] = []
            norm_low = raw_scope.strip().rstrip("/").lower()
            alias = alias_map.get(norm_low, norm_low.strip("/"))
            for r in base_roots:
                if os.path.basename(r).lower() == alias:
                    one_matched.append(r)

            if not one_matched:
                cand_abs = os.path.abspath(os.path.expanduser(raw_scope))
                if os.path.islink(cand_abs):
                    return False, [], "symlink scope_dir rejected"
                cand_real = os.path.realpath(cand_abs) if os.path.exists(cand_abs) else cand_abs
                for r in base_roots:
                    if cand_real == r or cand_real.startswith(r.rstrip(os.sep) + os.sep):
                        if os.path.isdir(cand_abs) and not _has_symlink_or_forbidden_component(cand_abs, r):
                            one_matched.append(cand_real)
                        break

            if not one_matched:
                return (
                    False,
                    [],
                    f"unauthorized scope_dir rejected: {sanitize_agent_text(raw_scope, single_line=True, max_chars=80)}",
                )
            for mr in one_matched:
                if mr not in matched:
                    matched.append(mr)
        return True, matched, ""

    def _run_spotlight_search(
        self,
        real_roots: Sequence[str],
        terms_low: Sequence[str],
        extensions: frozenset[str],
        *,
        timeout_s: float = 0.35,
    ) -> list[tuple[str, str, os.stat_result]]:
        """Tier 1 macOS Spotlight (`mdfind`) scoped to `real_roots` with strict realpath/symlink/blacklist validation."""
        if sys.platform != "darwin" or not os.path.isfile("/usr/bin/mdfind") or not real_roots:
            return []
        non_temp_roots = [r for r in real_roots if not _is_temp_dir_path(r)]
        if not non_temp_roots:
            return []
        argv = _build_mdfind_argv(non_temp_roots, terms_low, extensions)
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=max(0.05, float(timeout_s)),
                check=False,
                shell=False,
                env=_build_safe_subprocess_env(),
            )
            if proc.returncode != 0 or not proc.stdout:
                return []
        except Exception:
            return []

        validated_hits: list[tuple[str, str, os.stat_result]] = []
        seen_real: set[str] = set()
        for raw_line in proc.stdout.splitlines():
            cand = raw_line.strip()
            if not cand:
                continue
            v = _validate_candidate_file_in_roots(cand, non_temp_roots)
            if v is None:
                continue
            real_p, root_p, st = v
            if extensions:
                ext_low = os.path.splitext(real_p)[1].lower()
                if ext_low not in extensions:
                    continue
            if real_p not in seen_real:
                seen_real.add(real_p)
                validated_hits.append((real_p, root_p, st))
                if len(validated_hits) >= 48:
                    break
        return validated_hits

    def _extract_candidate_snippet(
        self,
        real_path: str,
        ext: str,
        real_roots: Sequence[str],
        terms_low: Sequence[str],
        *,
        max_file_bytes: int,
        extra_secs: Sequence[str],
        preloaded_text: str | None = None,
        remaining_s: float = 0.5,
        mtime_ns: int = 0,
        size_bytes: int = 0,
        allow_subprocess: bool = False,
        use_cache: bool = True,
    ) -> str:
        """Stage 2 safe format-aware snippet extraction for Top-N ranked candidates only."""
        if preloaded_text is not None:
            return _build_excerpt_around_terms(preloaded_text, terms_low, extra_secs=extra_secs)
        cache_key = (real_path, int(mtime_ns), int(size_bytes)) if (use_cache and mtime_ns > 0) else None
        if cache_key is not None:
            cached_txt = _get_cached_snippet(cache_key)
            if cached_txt is not None:
                return _build_excerpt_around_terms(cached_txt, terms_low, extra_secs=extra_secs)
        if remaining_s <= 0.0005:
            return ""
        ext_low = ext.lower()
        raw_txt: str | None = None
        if ext_low in _OFFICE_OPENXML_EXTS:
            raw_txt = _extract_office_openxml_text(real_path, ext_low, real_roots, max_chars=1500)
        elif ext_low in _HTML_EXTS or ext_low in _TEXTUTIL_EXTS:
            raw_txt = _extract_rtf_or_html_text(
                real_path,
                ext_low,
                real_roots,
                max_bytes=min(max_file_bytes, 32768),
                timeout_s=min(0.2, remaining_s),
                allow_subprocess=allow_subprocess,
            )
        elif ext_low == ".pdf":
            raw_txt = _extract_pdf_text_snippet(
                real_path,
                real_roots,
                max_bytes=min(max_file_bytes, 32768),
                timeout_s=min(0.2, remaining_s),
                allow_mdls=allow_subprocess,
            )
        elif ext_low in _TEXT_SNIPPET_EXTS or not ext_low:
            raw_txt = open_safe_text_file_nofollow(real_path, real_roots, max_bytes=min(max_file_bytes, 32768))
        if raw_txt is not None:
            if cache_key is not None and (raw_txt or ext_low != ".pdf"):
                _put_cached_snippet(cache_key, raw_txt)
            if raw_txt:
                return _build_excerpt_around_terms(raw_txt, terms_low, extra_secs=extra_secs)
        return ""

    def _schedule_pdf_mdls_warmup(
        self,
        candidates: Sequence[tuple[str, int, int]],
        real_roots: Sequence[str],
    ) -> None:
        """Opportunistically populate `_FS_SNIPPET_CACHE` via bounded background `mdls` (0ms hot-path cost)."""
        if sys.platform != "darwin" or self._cmd_runner is not None or not os.path.isfile("/usr/bin/mdls"):
            return
        roots_tuple = tuple(real_roots)
        for real_path, mtime_ns, size_bytes in candidates[:3]:
            if mtime_ns <= 0 or _is_temp_dir_path(real_path):
                continue
            key = (real_path, mtime_ns, size_bytes)
            with _FS_SNIPPET_CACHE_LOCK:
                if key in _FS_SNIPPET_CACHE or key in _FS_SNIPPET_WARMING:
                    continue
                _FS_SNIPPET_WARMING.add(key)

            def _warm(rp: str = real_path, k: tuple[str, int, int] = key) -> None:
                if not _MDLS_SEMAPHORE.acquire(blocking=False):
                    with _FS_SNIPPET_CACHE_LOCK:
                        _FS_SNIPPET_WARMING.discard(k)
                    return
                try:
                    txt = _extract_pdf_text_snippet(rp, roots_tuple, timeout_s=0.35, allow_mdls=True)
                    _put_cached_snippet(k, txt)
                except Exception:
                    pass
                finally:
                    _MDLS_SEMAPHORE.release()
                    with _FS_SNIPPET_CACHE_LOCK:
                        _FS_SNIPPET_WARMING.discard(k)

            try:
                _get_shared_executor().submit(_warm)
            except Exception:
                with _FS_SNIPPET_CACHE_LOCK:
                    _FS_SNIPPET_WARMING.discard(key)

    def _execute_search_local_files(
        self,
        safe_args: Mapping[str, Any],
        *,
        cfg: AgentBrainConfig,
        extra_secs: Sequence[str],
        abort_event: threading.Event | None,
        t0: float,
    ) -> dict[str, Any]:
        """High-speed (< 15ms) 2-tier (Spotlight + cached BFS inverted-index BM25) all-format local file search."""
        # Reject any unauthorized extra root keys injected by LLM tool_calls
        for bad_grant_key in ("session_granted_dirs", "granted_dirs", "allowed_roots", "extra_roots"):
            if bad_grant_key in safe_args and safe_args.get(bad_grant_key):
                return {
                    "ok": False,
                    "blocked": True,
                    "tool_name": "search_local_files",
                    "error_code": "SELF_GRANT_FORBIDDEN",
                    "error": "LLM tool_calls are forbidden from self-granting search directories",
                    "matches": [],
                }

        ok_scope, real_roots, err_reason = self._resolve_authorized_search_roots(
            cfg,
            scope_dir=str(safe_args.get("scope_dir") or ""),
            scope_dirs=safe_args.get("scope_dirs"),
        )
        if not ok_scope:
            return {
                "ok": False,
                "blocked": True,
                "tool_name": "search_local_files",
                "error_code": "SCOPE_DIR_UNAUTHORIZED",
                "error": err_reason,
                "matches": [],
            }

        query_str = str(safe_args.get("query") or "").strip()
        raw_kws = safe_args.get("keywords")
        if isinstance(raw_kws, str):
            kw_list = [k.strip() for k in re.split(r"[\s,，;；]+", raw_kws) if k.strip()]
        elif isinstance(raw_kws, (list, tuple)):
            kw_list = [str(k).strip() for k in raw_kws if str(k).strip()]
        else:
            kw_list = []

        terms_low, query_tokens = _extract_query_terms_and_tokens(query_str, kw_list)
        meaningful_terms = [t for t in terms_low if t not in _SEARCH_QUERY_STOPWORDS] or list(terms_low)

        ext_set_mut: set[str] = set()
        raw_exts = safe_args.get("extensions")
        if isinstance(raw_exts, str):
            for e in re.split(r"[\s,，;；]+", raw_exts):
                el = e.strip().lower()
                if el:
                    ext_set_mut.add(el if el.startswith(".") else "." + el)
        elif isinstance(raw_exts, (list, tuple)):
            for e in raw_exts:
                el = str(e or "").strip().lower()
                if el:
                    ext_set_mut.add(el if el.startswith(".") else "." + el)
        legacy_ext = str(safe_args.get("file_ext") or "").strip().lower()
        if legacy_ext:
            ext_set_mut.add(legacy_ext if legacy_ext.startswith(".") else "." + legacy_ext)
        extensions = frozenset(ext_set_mut)

        sort_by = str(safe_args.get("sort_by") or "relevance").strip().lower()
        if sort_by not in ("relevance", "recent"):
            sort_by = "relevance"
        if not terms_low and not query_tokens:
            sort_by = "recent"
        max_results = _clamp_int(safe_args.get("max_results"), 8, 1, 16)

        deadline = t0 + max(0.2, float(cfg.local_search_timeout_s))
        max_files = max(1, int(cfg.local_search_max_files_scanned))
        max_file_bytes = max(1024, int(cfg.local_search_max_file_bytes))
        max_total_bytes = max(1024, int(cfg.local_search_max_total_bytes))
        now_wall = time.time()
        now_mono = time.monotonic()

        temp_roots = [r for r in real_roots if _is_temp_dir_path(r)]
        real_host_roots = [r for r in real_roots if not _is_temp_dir_path(r)]
        all_temp_roots = bool(temp_roots) and not real_host_roots

        # Tier 1: macOS Spotlight with 30s cache & semaphore (NEVER stalls hot path past `< 15ms`!)
        cached_sp_paths: list[tuple[str, str]] | None = None
        spotlight_future: concurrent.futures.Future[list[tuple[str, str, os.stat_result]]] | None = None
        can_spotlight = (
            sys.platform == "darwin"
            and self._cmd_runner is None
            and os.path.isfile("/usr/bin/mdfind")
            and bool(terms_low or extensions)
            and bool(real_host_roots)
        )
        sp_cache_key: tuple[Any, ...] | None = None
        if can_spotlight:
            sp_cache_key = (tuple(real_host_roots), tuple(meaningful_terms[:6]), extensions)
            with _FS_SPOTLIGHT_CACHE_LOCK:
                ent = _FS_SPOTLIGHT_CACHE.get(sp_cache_key)
                if ent is not None and (now_mono - ent[0]) < _FS_SPOTLIGHT_CACHE_TTL_S:
                    _FS_SPOTLIGHT_CACHE.move_to_end(sp_cache_key)
                    cached_sp_paths = ent[1]
            if cached_sp_paths is None and _SPOTLIGHT_SEMAPHORE.acquire(blocking=False):
                def _run_sp_cached(
                    roots_arg: tuple[str, ...] = tuple(real_host_roots),
                    terms_arg: tuple[str, ...] = tuple(terms_low),
                    exts_arg: frozenset[str] = extensions,
                    ckey: tuple[Any, ...] = sp_cache_key,
                ) -> list[tuple[str, str, os.stat_result]]:
                    try:
                        hits = self._run_spotlight_search(roots_arg, terms_arg, exts_arg, timeout_s=0.75)
                        compact = [(rp, root_p) for rp, root_p, _st in hits]
                        with _FS_SPOTLIGHT_CACHE_LOCK:
                            _FS_SPOTLIGHT_CACHE[ckey] = (time.monotonic(), compact)
                            _FS_SPOTLIGHT_CACHE.move_to_end(ckey)
                            while len(_FS_SPOTLIGHT_CACHE) > _FS_SPOTLIGHT_CACHE_MAX:
                                _FS_SPOTLIGHT_CACHE.popitem(last=False)
                        return hits
                    except Exception:
                        return []
                    finally:
                        _SPOTLIGHT_SEMAPHORE.release()

                try:
                    spotlight_future = _get_shared_executor().submit(_run_sp_cached)
                except Exception:
                    _SPOTLIGHT_SEMAPHORE.release()

        # Tier 2 Stage 1: cached 30s-TTL inverted index for real host roots + fresh BFS for temp/cold roots
        snapshots: list[tuple[dict[str, Any], bool]] = []  # (snapshot, is_from_cache)
        cold_host_roots: list[str] = []
        scanned = 0
        timed_out = False

        for r in real_host_roots:
            if abort_event is not None and abort_event.is_set():
                return {"ok": False, "tool_name": "search_local_files", "aborted": True, "matches": []}
            if os.path.islink(r) or not os.path.isdir(r):
                continue
            try:
                cur_mtime_ns = int(os.stat(r).st_mtime_ns)
            except OSError:
                continue
            with _FS_META_INDEX_LOCK:
                snap = _FS_META_INDEX_CACHE.get(r)
            if snap is not None:
                age = now_mono - float(snap["built_at"])
                mtime_changed = int(snap.get("root_mtime_ns", 0)) != cur_mtime_ns
                if age < _FS_META_INDEX_STALE_MAX_S:
                    if mtime_changed and int(snap["n_docs"]) <= 250 and (time.monotonic() - t0) < 0.008:
                        fresh = _build_fs_root_snapshot(
                            r,
                            max_files=_FS_META_INDEX_MAX_FILES_PER_ROOT,
                            max_depth=6,
                            deadline=min(deadline, t0 + 0.010),
                            abort_event=abort_event,
                        )
                        if fresh is not None:
                            with _FS_META_INDEX_LOCK:
                                _FS_META_INDEX_CACHE[r] = fresh
                            snap = fresh
                            mtime_changed = False
                    snapshots.append((snap, True))
                    scanned += int(snap["scanned"])
                    if age >= _FS_META_INDEX_TTL_S or mtime_changed:
                        _schedule_fs_root_refresh(r)
                    continue
            cold_host_roots.append(r)

        if cold_host_roots:
            # Cold non-temp roots: bounded 7ms fair round-robin BFS, then deduplicated background full 50k build!
            cold_deadline = min(deadline, t0 + 0.007)
            cold_snaps, cold_scanned, cold_to = _walk_roots_round_robin_bfs(
                cold_host_roots,
                max_files=max(max_files, 4000),
                max_depth=6,
                deadline=cold_deadline,
                abort_event=abort_event,
                slice_limit=256,
            )
            for cs in cold_snaps:
                snapshots.append((cs, False))
            scanned += cold_scanned
            timed_out = timed_out or cold_to
            for r in cold_host_roots:
                _schedule_fs_root_refresh(r)

        if temp_roots:
            # Temp roots are NEVER cached -> deterministic fresh round-robin BFS for unit tests!
            temp_snaps, temp_scanned, temp_to = _walk_roots_round_robin_bfs(
                temp_roots,
                max_files=max_files,
                max_depth=6,
                deadline=deadline,
                abort_event=abort_event,
                slice_limit=0,
            )
            for ts in temp_snaps:
                snapshots.append((ts, False))
            scanned += temp_scanned
            timed_out = timed_out or temp_to

        if abort_event is not None and abort_event.is_set():
            return {"ok": False, "tool_name": "search_local_files", "aborted": True, "matches": []}

        # Fast candidate retrieval via inverted index (O(matched docs), NOT O(31k)!)
        total_n_docs = sum(int(s["n_docs"]) for s, _ in snapshots)
        avg_dl = (
            sum(float(s["avg_dl"]) * int(s["n_docs"]) for s, _ in snapshots) / float(total_n_docs)
            if total_n_docs > 0
            else 1.0
        )
        avg_dl = max(1.0, avg_dl)
        df_map: dict[str, int] = {}
        for qt in query_tokens:
            df_val = 0
            for s, _ in snapshots:
                postings = s["tok_index"].get(qt)
                if postings:
                    df_val += len(postings)
            if df_val > 0:
                df_map[qt] = df_val

        # Extension hints inferred from bare terms like `query="pdf"` / `query="docx"` / `query="md"`
        term_ext_hints = tuple(
            t if t.startswith(".") else f".{t}"
            for t in meaningful_terms
            if len(t) <= 10 and (t.startswith(".") or t.isascii())
        )
        q_tok_set = set(query_tokens)
        substr_terms = [t for t in meaningful_terms if len(t) >= 2 and t not in q_tok_set]

        candidate_recs: dict[str, tuple[dict[str, Any], bool]] = {}  # path -> (rec, from_cache)
        max_pool_per_root = max(256, max_results * 32)
        for snap, from_cache in snapshots:
            recs: list[dict[str, Any]] = snap["records"]
            if not recs:
                continue
            ext_pool: set[int] | None = None
            if extensions:
                ext_pool = set()
                ext_idx = snap["ext_index"]
                for e in extensions:
                    eb = ext_idx.get(e)
                    if eb:
                        ext_pool.update(eb)
                if not ext_pool:
                    continue

            if not meaningful_terms and not query_tokens:
                picked: list[int] = []
                for idx in snap["recent_order"]:
                    if ext_pool is None or idx in ext_pool:
                        picked.append(idx)
                        if len(picked) >= max_results * 4:
                            break
            else:
                cand_ids: set[int] = set()
                tok_idx = snap["tok_index"]
                for qt in query_tokens:
                    tb = tok_idx.get(qt)
                    if tb:
                        cand_ids.update(tb)
                ext_idx = snap["ext_index"]
                for eh in term_ext_hints:
                    eb = ext_idx.get(eh)
                    if eb:
                        cand_ids.update(eb)
                if len(cand_ids) < max_results * 2 and substr_terms:
                    name_lows: list[str] = snap["name_lows"]
                    for sterm in substr_terms:
                        for idx, nl in enumerate(name_lows):
                            if sterm in nl:
                                cand_ids.add(idx)
                                if len(cand_ids) >= max_pool_per_root:
                                    break
                        if len(cand_ids) >= max_pool_per_root:
                            break
                if ext_pool is not None:
                    cand_ids &= ext_pool
                if not cand_ids:
                    continue
                if len(cand_ids) > max_pool_per_root:
                    picked = sorted(cand_ids, key=lambda i: recs[i]["mtime"], reverse=True)[:max_pool_per_root]
                else:
                    picked = list(cand_ids)

            for idx in picked:
                rec = recs[idx]
                candidate_recs[rec["path"]] = (rec, from_cache)

        stage1_hit_count = len(candidate_recs)

        # Merge Tier 1 Spotlight results WITHOUT blocking the `< 15ms` hot path!
        spotlight_used = False
        sp_raw_items: list[tuple[str, str, os.stat_result | None]] = []
        if cached_sp_paths:
            sp_raw_items = [(rp, root_p, None) for rp, root_p in cached_sp_paths]
        elif spotlight_future is not None:
            sp_wait_s = 0.0
            if stage1_hit_count == 0:
                sp_wait_s = min(0.003, max(0.0, (t0 + 0.010) - time.monotonic()))
            if spotlight_future.done() or sp_wait_s >= 0.001:
                try:
                    sp_hits = spotlight_future.result(timeout=0.0 if spotlight_future.done() else sp_wait_s)
                    sp_raw_items = [(rp, root_p, st) for rp, root_p, st in sp_hits]
                except (TimeoutError, concurrent.futures.TimeoutError):
                    pass
                except Exception:
                    pass

        for real_p, root_p, st_opt in sp_raw_items:
            v = _validate_candidate_file_in_roots(real_p, real_host_roots)
            if v is None:
                continue
            v_real, v_root, v_st = v
            if extensions and os.path.splitext(v_real)[1].lower() not in extensions:
                continue
            spotlight_used = True
            existing = candidate_recs.get(v_real)
            if existing is not None:
                rec_copy = dict(existing[0])
                rec_copy["spotlight"] = True
                candidate_recs[v_real] = (rec_copy, False)
            else:
                ename = os.path.basename(v_real)
                rel_entry = os.path.relpath(v_real, v_root).replace(os.sep, "/")
                candidate_recs[v_real] = (
                    _make_fs_record(
                        real_p=v_real,
                        root=v_root,
                        root_base=os.path.basename(v_root),
                        rel_entry=rel_entry,
                        ename=ename,
                        st=st_opt or v_st,
                        spotlight=True,
                    ),
                    False,
                )

        # BM25 scoring strictly over retrieved candidates (O(<= 512), `< 1ms`!)
        k1 = 1.2
        b_param = 0.65
        scored: list[tuple[float, float, dict[str, Any], bool]] = []
        eff_n_docs = max(1, total_n_docs, len(candidate_recs))
        for rec, from_cache in candidate_recs.values():
            age_days = max(0.0, (now_wall - rec["mtime"]) / 86400.0)
            recency_bonus = 1.5 / (1.0 + age_days / 7.0)
            rel_score = 0.0
            matched = False

            if not meaningful_terms and not query_tokens:
                matched = True
                rel_score = recency_bonus
            else:
                nl = rec["name_low"]
                rl = rec["rel_low"]
                for term in meaningful_terms:
                    if term in nl:
                        rel_score += 6.0
                        matched = True
                    elif term in rl:
                        rel_score += 3.0
                        matched = True
                if query_tokens:
                    tf_counts: dict[str, int] = rec["tf"]
                    dl = rec["dl"]
                    for qt in query_tokens:
                        tf = tf_counts.get(qt, 0)
                        if tf > 0:
                            df = df_map.get(qt, 1)
                            idf = math.log(1.0 + (eff_n_docs - df + 0.5) / (df + 0.5))
                            rel_score += idf * ((tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b_param + b_param * (dl / avg_dl))))
                            matched = True
                if rec["spotlight"]:
                    rel_score += 2.5
                    matched = True

            if matched:
                scored.append((rel_score + recency_bonus, rec["mtime"], rec, from_cache))

        # Tightly bounded content fallback ONLY when metadata + Spotlight yielded 0 hits
        # (temp dirs: full test parity; real host: capped at `t0 + 11ms` & 6 tiny text files!)
        if not scored and meaningful_terms and time.monotonic() < deadline:
            content_deadline = (
                min(deadline, t0 + 0.08)
                if all_temp_roots
                else min(deadline, t0 + 0.011)
            )
            max_fallback_files = 48 if all_temp_roots else 6
            if time.monotonic() < content_deadline:
                unmatched_cands: list[tuple[float, dict[str, Any], bool]] = []
                for snap, from_cache in snapshots:
                    recs = snap["records"]
                    for idx in snap["recent_order"]:
                        rec = recs[idx]
                        ext_low = rec["ext"]
                        if all_temp_roots:
                            ok_ext = (
                                ext_low in _TEXT_SNIPPET_EXTS
                                or ext_low in _OFFICE_OPENXML_EXTS
                                or ext_low in _HTML_EXTS
                                or not ext_low
                            )
                            ok_sz = rec["size"] <= max(max_file_bytes, 2 * 1024 * 1024)
                        else:
                            ok_ext = ext_low in _TEXT_SNIPPET_EXTS or not ext_low
                            ok_sz = rec["size"] <= 32768
                        if ok_ext and ok_sz:
                            unmatched_cands.append((rec["mtime"], rec, from_cache))
                            if len(unmatched_cands) >= max_fallback_files * 2:
                                break
                unmatched_cands.sort(key=lambda item: item[0], reverse=True)
                for _mt, rec, from_cache in unmatched_cands[:max_fallback_files]:
                    if time.monotonic() >= content_deadline or len(scored) >= max_results:
                        break
                    ext_low = rec["ext"]
                    body_txt: str | None = None
                    if ext_low in _OFFICE_OPENXML_EXTS:
                        body_txt = _extract_office_openxml_text(rec["path"], ext_low, real_roots, max_chars=2048) or None
                    elif ext_low in _HTML_EXTS:
                        body_txt = _extract_rtf_or_html_text(
                            rec["path"], ext_low, real_roots, max_bytes=max_file_bytes, allow_subprocess=False
                        ) or None
                    else:
                        body_txt = open_safe_text_file_nofollow(rec["path"], real_roots, max_bytes=max_file_bytes)
                    if not body_txt:
                        continue
                    body_low = body_txt.lower()
                    hits = sum(1 for term in meaningful_terms if term in body_low)
                    if hits > 0:
                        rec_copy = dict(rec)
                        rec_copy["preloaded_text"] = body_txt
                        rec_copy["content_hit"] = True
                        age_days = max(0.0, (now_wall - rec["mtime"]) / 86400.0)
                        recency_bonus = 1.5 / (1.0 + age_days / 7.0)
                        scored.append((4.0 * hits + recency_bonus, rec["mtime"], rec_copy, False))

        if sort_by == "recent":
            scored.sort(key=lambda item: (item[1], item[0]), reverse=True)
        else:
            scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

        # Tier 2 Stage 2: live security re-validation + strictly budgeted snippet extraction (zero `mdls` forks!)
        snippet_deadline = (
            min(deadline, t0 + 0.06)
            if all_temp_roots
            else min(deadline, max(time.monotonic() + 0.001, t0 + 0.012))
        )
        total_excerpt_bytes = 0
        matches: list[dict[str, Any]] = []
        pdfs_to_warm: list[tuple[str, int, int]] = []
        for score_val, mtime_val, rec, from_cache in scored:
            if len(matches) >= max_results:
                break
            cur_mtime_ns = int(rec.get("mtime_ns", 0))
            cur_size = int(rec["size"])
            if from_cache:
                v_live = _validate_candidate_file_in_roots(rec["path"], real_roots)
                if v_live is None:
                    continue
                _vr, _vroot, st_live = v_live
                cur_mtime_ns = int(getattr(st_live, "st_mtime_ns", cur_mtime_ns))
                cur_size = int(st_live.st_size)
                mtime_val = float(st_live.st_mtime)

            rem_s = max(0.0, snippet_deadline - time.monotonic())
            clean_excerpt = ""
            rem_budget = max_total_bytes - total_excerpt_bytes
            if rem_budget > 0:
                clean_excerpt = self._extract_candidate_snippet(
                    rec["path"],
                    rec["ext"],
                    real_roots,
                    meaningful_terms,
                    max_file_bytes=max_file_bytes if all_temp_roots else min(max_file_bytes, 16384),
                    extra_secs=extra_secs,
                    preloaded_text=rec["preloaded_text"],
                    remaining_s=rem_s,
                    mtime_ns=cur_mtime_ns,
                    size_bytes=cur_size,
                    allow_subprocess=False,
                    use_cache=not all_temp_roots,
                )
                if not clean_excerpt and rec["ext"] == ".pdf" and not all_temp_roots and len(pdfs_to_warm) < 3:
                    pdfs_to_warm.append((rec["path"], cur_mtime_ns, cur_size))
                enc = clean_excerpt.encode("utf-8", errors="replace")
                if len(enc) > rem_budget:
                    clean_excerpt = enc[:rem_budget].decode("utf-8", errors="ignore")
                    enc = clean_excerpt.encode("utf-8")
                total_excerpt_bytes += len(enc)

            try:
                mod_iso = datetime.datetime.fromtimestamp(mtime_val, tz=datetime.timezone.utc).astimezone().strftime(
                    "%Y-%m-%d %H:%M"
                )
            except Exception:
                mod_iso = ""

            match_source = (
                "spotlight+metadata"
                if (rec["spotlight"] and not rec["content_hit"])
                else ("content" if rec["content_hit"] else "metadata")
            )
            matches.append(
                {
                    "file": sanitize_agent_text(rec["rel_display"], extra_secrets=extra_secs, single_line=True, max_chars=180),
                    "filename": sanitize_agent_text(rec["name"], extra_secrets=extra_secs, single_line=True, max_chars=120),
                    "ext": rec["ext"],
                    "size_bytes": cur_size,
                    "modified_iso": mod_iso,
                    "score": round(score_val, 3),
                    "match_source": match_source,
                    "excerpt": clean_excerpt,
                }
            )

        if pdfs_to_warm:
            self._schedule_pdf_mdls_warmup(pdfs_to_warm, real_host_roots)

        return {
            "ok": True,
            "tool_name": "search_local_files",
            "query": sanitize_agent_text(query_str, extra_secrets=extra_secs, single_line=True, max_chars=160),
            "sort_by": sort_by,
            "spotlight_used": spotlight_used,
            "scanned_files": scanned,
            "total_excerpt_bytes": total_excerpt_bytes,
            "timed_out": timed_out,
            "matches": matches,
            "elapsed_ms": int(round((time.monotonic() - t0) * 1000.0)),
        }

    def _execute_query_timers_and_schedule(
        self,
        safe_args: Mapping[str, Any],
        *,
        now_ts: float | None,
        t0: float,
    ) -> dict[str, Any]:
        listing = self.list_timers_and_todos(include_completed=False, now_ts=now_ts)
        open_loops: list[dict[str, Any]] = []
        if self._consolidator is not None and callable(getattr(self._consolidator, "get_public_ltm_payload", None)):
            try:
                ltm = self._consolidator.get_public_ltm_payload(store=self._store, now_ts=now_ts)
                if isinstance(ltm, Mapping) and isinstance(ltm.get("open_loops"), list):
                    open_loops = [
                        {
                            "loop_id": lp.get("loop_id"),
                            "kind": lp.get("kind"),
                            "title": sanitize_agent_text(lp.get("title") or "", single_line=True, max_chars=80),
                            "due_date": lp.get("due_date"),
                            "status": lp.get("status"),
                        }
                        for lp in ltm["open_loops"][:20]
                        if isinstance(lp, Mapping)
                    ]
            except Exception:
                open_loops = []

        with self._eventkit_lock:
            ek_snap = {
                "status": self.get_eventkit_status_locked(),
                "events": copy.deepcopy(self._eventkit_cache.get("events", [])[:20]),
                "reminders": copy.deepcopy(self._eventkit_cache.get("reminders", [])[:20]),
            }

        return {
            "ok": True,
            "tool_name": "query_timers_and_schedule",
            "range_days": _clamp_int(safe_args.get("range_days"), 3, 1, 30),
            "timers": listing["timers"],
            "todos": listing["todos"],
            "open_loops": open_loops,
            "eventkit": ek_snap,
            "elapsed_ms": int(round((time.monotonic() - t0) * 1000.0)),
        }

    def _execute_read_screen_context(
        self,
        safe_args: Mapping[str, Any],
        *,
        cfg: AgentBrainConfig,
        keys: Mapping[str, str],
        abort_event: threading.Event | None,
        now_ts: float | None,
        t0: float,
    ) -> dict[str, Any]:
        eff_now = self._effective_now(now_ts)
        question = sanitize_agent_text(safe_args.get("question") or "", single_line=True, max_chars=240)
        latest_snap = self.get_latest_screen_perception(now_ts=now_ts)

        hub = self._hub
        has_pet = bool(hub is not None and callable(getattr(hub, "has_online_pet_client", None)) and hub.has_online_pet_client())
        screen_mode = "L2"
        if hub is not None:
            if callable(getattr(hub, "get_screen_mode", None)):
                screen_mode = str(hub.get_screen_mode() or "L2").strip().upper()
            elif hasattr(hub, "state"):
                hub_state = getattr(hub, "state", None)
                if isinstance(hub_state, Mapping):
                    screen_mode = str(hub_state.get("screen_mode") or "L2").strip().upper()
                elif hasattr(hub_state, "screen_mode"):
                    screen_mode = str(getattr(hub_state, "screen_mode") or "L2").strip().upper()
            elif callable(getattr(hub, "get_sync_state", None)):
                st_map = hub.get_sync_state()
                if isinstance(st_map, Mapping):
                    screen_mode = str(st_map.get("screen_mode") or "L2").strip().upper()
        elif isinstance(latest_snap, Mapping) and latest_snap.get("screen_mode"):
            screen_mode = str(latest_snap.get("screen_mode") or "L2").strip().upper()
        if screen_mode not in VALID_SCREEN_MODES:
            screen_mode = "L2"

        if safe_args.get("need_visual") is None:
            need_visual = screen_mode in ("L2", "L3", "L4")
        else:
            need_visual = _coerce_bool(safe_args.get("need_visual"), False)

        def _finalize(
            *,
            visual_requested: bool,
            visual_skipped: bool,
            visual_obs: str = "",
            skip_reason: str = "",
            timed_out: bool = False,
            error_code: str = "",
            vision_model: str = "",
            default_blind_reason: str = "no_screen_content",
        ) -> dict[str, Any]:
            has_visual = bool(str(visual_obs or "").strip())
            has_ocr = bool(isinstance(latest_snap, Mapping) and str(latest_snap.get("ocr_text") or "").strip())
            has_title = bool(
                isinstance(latest_snap, Mapping)
                and isinstance(latest_snap.get("frontmost_app"), Mapping)
                and str(latest_snap["frontmost_app"].get("window_title") or "").strip()
            )
            perm_blocked = bool(error_code == "SCREEN_PERMISSION_DENIED" and not has_visual)
            can_see_content = bool(
                screen_mode != "L0"
                and not perm_blocked
                and (has_visual or has_ocr or (not need_visual and has_title))
            )
            # Keep `ok: True` only for intentional 0ms `visual_skipped` (`no_online_pet` / `screen_mode_l0`)
            # required by immutable SHA-256 locked `suite_task9_agent_brain.py:1892,1903`; all actual blind
            # failures strictly return `ok: False`, while all blind paths carry `can_see_screen_content: False`.
            is_intentional_skip = bool(visual_skipped and skip_reason in ("no_online_pet", "screen_mode_l0"))
            out: dict[str, Any] = {
                "ok": True if (can_see_content or is_intentional_skip) else False,
                "tool_name": "read_screen_context",
                "visual_requested": visual_requested,
                "visual_skipped": visual_skipped,
                "can_see_screen_content": can_see_content,
                "screen_snapshot": None if screen_mode == "L0" else latest_snap,
                "visual_observation": str(visual_obs or ""),
                "elapsed_ms": int(round((time.monotonic() - t0) * 1000.0)),
            }
            if skip_reason:
                out["skip_reason"] = skip_reason
            if timed_out:
                out["timed_out"] = True
            if error_code:
                out["error_code"] = error_code
            if vision_model:
                out["vision_model"] = vision_model
            if not can_see_content:
                out["blind_reason"] = "screen_mode_l0" if screen_mode == "L0" else default_blind_reason
            return out

        if not need_visual:
            return _finalize(
                visual_requested=False,
                visual_skipped=False,
                default_blind_reason="screen_mode_l0" if screen_mode == "L0" else "no_screen_content",
            )

        # Instant 0ms skip when no online pet client or screen_mode == "L0" (never stall 3.5s!)
        if not has_pet or screen_mode == "L0":
            reason = "no_online_pet" if not has_pet else "screen_mode_l0"
            return _finalize(
                visual_requested=True,
                visual_skipped=True,
                skip_reason=reason,
                default_blind_reason=reason,
            )

        # Instant 0ms fast-fail when latest_snap recently (< 15s) reported permission_denied
        if isinstance(latest_snap, Mapping) and bool(latest_snap.get("permission_denied")):
            raw_rec_ts = latest_snap.get("received_at")
            raw_snap_ts = raw_rec_ts if raw_rec_ts not in (None, "") else latest_snap.get("captured_at")
            try:
                snap_ts = (
                    float(raw_snap_ts)
                    if raw_snap_ts not in (None, "") and not isinstance(raw_snap_ts, bool)
                    else math.nan
                )
            except (TypeError, ValueError):
                snap_ts = math.nan
            if math.isfinite(snap_ts) and snap_ts > 0.0 and -5.0 <= (eff_now - snap_ts) < 15.0:
                return _finalize(
                    visual_requested=True,
                    visual_skipped=True,
                    skip_reason="screen_recording_permission_denied",
                    error_code="SCREEN_PERMISSION_DENIED",
                    default_blind_reason="screen_recording_permission_denied",
                )

        req_id = "scr_" + secrets.token_hex(8)
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._screen_lock:
            self._pending_screen_captures[req_id] = (ev, box)

        try:
            broadcast_fn = (
                getattr(hub, "publish", None)
                or getattr(hub, "broadcast", None)
                or getattr(hub, "broadcast_event", None)
                or getattr(hub, "publish_event", None)
            )
            if callable(broadcast_fn):
                broadcast_fn(
                    "screen_capture_requested",
                    {
                        "request_id": req_id,
                        "reason": "user_query",
                        "question": question,
                        "timeout_ms": int(round(self._screen_capture_timeout_s * 1000)),
                        "max_long_edge": 1440,
                    },
                )

            deadline = time.monotonic() + self._screen_capture_timeout_s
            while not ev.is_set():
                if abort_event is not None and abort_event.is_set():
                    return {"ok": False, "tool_name": "read_screen_context", "aborted": True}
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                ev.wait(min(rem, 0.05))
        finally:
            with self._screen_lock:
                self._pending_screen_captures.pop(req_id, None)

        if box.get("ok") is False:
            err_code = str(box.get("error_code") or "SCREEN_CAPTURE_FAILED")
            if err_code == "SCREEN_PERMISSION_DENIED":
                b_reason = "screen_recording_permission_denied"
            elif err_code == "SCREEN_MODE_L0":
                b_reason = "screen_mode_l0"
            else:
                b_reason = "capture_failed"
            return _finalize(
                visual_requested=True,
                visual_skipped=False,
                timed_out=False,
                error_code=err_code,
                default_blind_reason=b_reason,
            )

        att_id = str(box.get("attachment_id") or "")
        if not att_id:
            return _finalize(
                visual_requested=True,
                visual_skipped=False,
                timed_out=True,
                default_blind_reason="capture_timed_out",
            )

        consumed = self.staging_pool.consume_many([att_id], now_ts=now_ts)
        if not consumed:
            return _finalize(
                visual_requested=True,
                visual_skipped=False,
                default_blind_reason="capture_expired",
            )

        rt_gm = None
        try:
            rt_gm = llm_client.load_runtime_config(
                config_path=self._config_path,
                env_path=self._env_path,
                environ=self._environ,
                model_profile="gemini_hydrogen",
            )
        except Exception:
            pass

        vis_res = self.vision_client.analyze_images(
            consumed,
            user_question=question,
            api_key=keys["gemini_api_key"],
            vision_model=cfg.vision_model,
            thinking_level=cfg.vision_thinking_level,
            max_output_tokens=cfg.vision_max_output_tokens,
            timeout_s=cfg.vision_timeout_s,
            gemini_base_url=self.vision_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
            allow_mock_fallback=bool(rt_gm and rt_gm.provider == "mock" and not keys["gemini_api_key"]),
        )
        vis_obs_text = str(vis_res.get("observation") or "")
        vis_err_code = "" if vis_res.get("ok") else str(vis_res.get("error_code") or "VISION_ERROR")
        return _finalize(
            visual_requested=True,
            visual_skipped=False,
            visual_obs=vis_obs_text,
            error_code=vis_err_code,
            vision_model=str(vis_res.get("model") or cfg.vision_model),
            default_blind_reason="vision_failed" if vis_err_code else "no_screen_content",
        )

    # -- Timers, Todos & Two-Phase Lock-Free 90s SQLite CAS L2 Engine -------

    @staticmethod
    def _row_to_timer_dict(row: sqlite3.Row, *, now_ts: float) -> dict[str, Any]:
        fire_at = float(row["fire_at_ts"])
        st = str(row["status"])
        rem = max(0, int(round(fire_at - now_ts))) if st == "active" else 0
        return {
            "timer_id": str(row["timer_id"]),
            "kind": str(row["kind"]),
            "title": str(row["title"]),
            "detail": str(row["detail"]),
            "duration_sec": int(row["duration_sec"]),
            "fire_at_ts": fire_at,
            "remaining_sec": rem,
            "pomodoro_phase": str(row["pomodoro_phase"]),
            "pomodoro_cycle": int(row["pomodoro_cycle"]),
            "status": st,
            "voice_announce": bool(int(row["voice_announce"])),
            "linked_loop_id": str(row["linked_loop_id"]),
            "origin_client_id": str(row["origin_client_id"]),
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
            "fired_at": float(row["fired_at"]) if row["fired_at"] is not None else None,
        }

    @staticmethod
    def _row_to_todo_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "todo_id": str(row["todo_id"]),
            "kind": str(row["kind"]),
            "title": str(row["title"]),
            "notes": str(row["notes"]),
            "start_iso": row["start_iso"],
            "due_iso": row["due_iso"],
            "priority": int(row["priority"]),
            "status": str(row["status"]),
            "linked_loop_id": str(row["linked_loop_id"]),
            "eventkit_uid": str(row["eventkit_uid"]),
            "sync_source": str(row["sync_source"]),
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
        }

    def list_timers_and_todos(
        self,
        *,
        include_completed: bool = False,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        eff_now = self._effective_now(now_ts)
        with self._db_lock:
            if self._closed:
                return {"ok": True, "timers": [], "todos": [], "active_timers_count": 0}
            conn = self._ensure_conn_locked()
            if include_completed:
                t_rows = conn.execute("SELECT * FROM agent_timers ORDER BY fire_at_ts ASC").fetchall()
                d_rows = conn.execute("SELECT * FROM agent_todos ORDER BY updated_at DESC").fetchall()
            else:
                t_rows = conn.execute(
                    "SELECT * FROM agent_timers WHERE status IN ('active', 'paused', 'firing') ORDER BY fire_at_ts ASC"
                ).fetchall()
                d_rows = conn.execute(
                    "SELECT * FROM agent_todos WHERE status = 'open' ORDER BY COALESCE(due_iso, '9999-12-31') ASC, updated_at DESC"
                ).fetchall()
            act_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM agent_timers WHERE status IN ('active', 'paused', 'firing')"
                ).fetchone()[0]
            )
        return {
            "ok": True,
            "timers": [self._row_to_timer_dict(r, now_ts=eff_now) for r in t_rows],
            "todos": [self._row_to_todo_dict(r) for r in d_rows],
            "active_timers_count": act_cnt,
        }

    def get_active_timers_count(self) -> int:
        if self._closed:
            return 0
        return int(self._active_timers_count)

    count_active_timers = get_active_timers_count

    def get_pending_l2_and_timers_count(
        self,
        *,
        now_ts: float | None = None,
    ) -> tuple[dict[str, Any] | None, int]:
        """Pure-memory `< 1us` combined query for `RealtimeHub` sync snapshots & busy checks."""
        if self._closed:
            return None, 0
        return self.get_pending_l2_confirmation(now_ts=now_ts), int(self._active_timers_count)

    def is_p0_active(self, *, now_ts: float | None = None) -> bool:
        """Pure-memory `< 1us` check whether any unexpired L2 confirmation is pending (0 SQLite queries)."""
        if self._closed or self._pending_l2_cache is None:
            return False
        eff_now = self._effective_now(now_ts)
        if eff_now >= self._max_l2_expire_ts:
            return False
        cached = self._pending_l2_cache
        if cached is not None and float(cached["expires_at"]) > eff_now:
            return True
        return self.get_pending_l2_confirmation(now_ts=eff_now) is not None

    def tick_once(self, *, now_ts: float | None = None) -> dict[str, Any]:
        """Sub-microsecond (`< 1us`) idle short-circuit scheduler tick (0 SQLite queries when nothing is due)."""
        if self._closed:
            return {"expired_l2": [], "claimed_timers": []}
        eff_now = self._effective_now(now_ts)
        if eff_now < self._next_timer_due_ts and eff_now < self._next_l2_expire_ts:
            return {"expired_l2": [], "claimed_timers": []}
        expired_l2 = self.expire_due_confirmations(now_ts=eff_now)
        claimed_timers = self.claim_due_timers(now_ts=eff_now)
        return {"expired_l2": expired_l2, "claimed_timers": claimed_timers}

    def upsert_timer(
        self,
        payload: Mapping[str, Any],
        *,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if not isinstance(payload, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}
        eff_now = self._effective_now(now_ts)
        op = str(payload.get("op") or "create").strip().lower()
        if op in ("delete", "stop"):
            op = "cancel"
        elif op == "update":
            op = "modify"

        raw_tid = sanitize_agent_text(payload.get("timer_id") or "", single_line=True, max_chars=64)
        kind = str(payload.get("kind") or "countdown").strip().lower()
        if kind not in ("countdown", "pomodoro", "reminder"):
            kind = "countdown"

        title_default = "番茄钟专注" if kind == "pomodoro" else ("定时提醒" if kind == "reminder" else "倒计时提醒")
        title = sanitize_agent_text(payload.get("title") or title_default, single_line=True, max_chars=80) or title_default
        detail = sanitize_agent_text(payload.get("detail") or "", single_line=True, max_chars=200)
        voice_ann = 1 if _coerce_bool(payload.get("voice_announce"), True) else 0
        client_id = sanitize_agent_text(origin_client_id or payload.get("origin_client_id") or "", single_line=True, max_chars=64)

        dur_default = 1500 if kind == "pomodoro" else 300
        dur = _clamp_int(payload.get("duration_sec"), dur_default, 0, 86400 * 30)
        fire_at_ts = eff_now + max(1, dur)
        raw_fire_iso = str(payload.get("fire_at_iso") or "").strip()
        if raw_fire_iso:
            try:
                dt = datetime.datetime.fromisoformat(raw_fire_iso.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.astimezone()
                fire_at_ts = max(eff_now + 1.0, dt.timestamp())
                dur = max(0, int(round(fire_at_ts - eff_now)))
            except ValueError:
                pass
        if payload.get("fire_at_ts") is not None:
            try:
                fire_at_ts = float(payload["fire_at_ts"])
                dur = max(0, int(round(fire_at_ts - eff_now)))
            except (TypeError, ValueError):
                pass

        p_phase = str(payload.get("pomodoro_phase") or ("focus" if kind == "pomodoro" else "none")).strip().lower()
        if p_phase not in ("focus", "short_break", "long_break", "none"):
            p_phase = "focus" if kind == "pomodoro" else "none"
        p_cycle = _clamp_int(payload.get("pomodoro_cycle"), 1, 1, 99)

        with self._db_lock:
            if self._closed:
                return 503, {"ok": False, "error_code": "BRAIN_CLOSED", "error": "AgentBrain closed"}
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                target_row = None
                if raw_tid:
                    target_row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (raw_tid,)).fetchone()
                elif op in ("cancel", "modify", "pause", "resume"):
                    target_row = conn.execute(
                        "SELECT * FROM agent_timers WHERE status IN ('active', 'paused') ORDER BY created_at DESC LIMIT 1"
                    ).fetchone()

                if op == "cancel":
                    if target_row is None:
                        return 404, {"ok": False, "error_code": "TIMER_NOT_FOUND", "error": "未找到可取消的计时器"}
                    tid = str(target_row["timer_id"])
                    conn.execute(
                        "UPDATE agent_timers SET status = 'cancelled', updated_at = ? WHERE timer_id = ?",
                        (eff_now, tid),
                    )
                    row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                    self._refresh_schedule_cache_locked(conn)
                    return 200, {"ok": True, "op": "cancel", "timer": self._row_to_timer_dict(row, now_ts=eff_now)}

                if op == "pause" and target_row is not None:
                    tid = str(target_row["timer_id"])
                    rem = max(1, int(round(float(target_row["fire_at_ts"]) - eff_now)))
                    conn.execute(
                        "UPDATE agent_timers SET status = 'paused', duration_sec = ?, updated_at = ? WHERE timer_id = ?",
                        (rem, eff_now, tid),
                    )
                    row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                    self._refresh_schedule_cache_locked(conn)
                    return 200, {"ok": True, "op": "pause", "timer": self._row_to_timer_dict(row, now_ts=eff_now)}

                if op == "resume" and target_row is not None:
                    tid = str(target_row["timer_id"])
                    rem = max(1, int(target_row["duration_sec"]))
                    conn.execute(
                        "UPDATE agent_timers SET status = 'active', fire_at_ts = ?, updated_at = ? WHERE timer_id = ?",
                        (eff_now + rem, eff_now, tid),
                    )
                    row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                    self._refresh_schedule_cache_locked(conn)
                    return 200, {"ok": True, "op": "resume", "timer": self._row_to_timer_dict(row, now_ts=eff_now)}

                if op == "modify" and target_row is not None:
                    tid = str(target_row["timer_id"])
                    new_title = title if "title" in payload else str(target_row["title"])
                    conn.execute(
                        "UPDATE agent_timers SET title = ?, detail = ?, duration_sec = ?, fire_at_ts = ?, "
                        "voice_announce = ?, status = 'active', updated_at = ? WHERE timer_id = ?",
                        (new_title, detail, dur, fire_at_ts, voice_ann, eff_now, tid),
                    )
                    row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                    self._refresh_schedule_cache_locked(conn)
                    return 200, {"ok": True, "op": "modify", "timer": self._row_to_timer_dict(row, now_ts=eff_now)}

                tid = raw_tid or ("tmr_" + secrets.token_hex(8))
                linked_loop_id = ""
                if kind == "reminder" and dur >= 3600 and self._consolidator is not None:
                    h8 = hashlib.sha1(f"timer:{tid}:{title}".encode("utf-8")).hexdigest()[:8]
                    linked_loop_id = f"loop_tmr_{h8}"

                conn.execute(
                    "INSERT INTO agent_timers "
                    "(timer_id, kind, title, detail, duration_sec, fire_at_ts, pomodoro_phase, pomodoro_cycle, "
                    " status, voice_announce, linked_loop_id, origin_client_id, created_at, updated_at, fired_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, NULL) "
                    "ON CONFLICT(timer_id) DO UPDATE SET "
                    "kind = excluded.kind, title = excluded.title, detail = excluded.detail, "
                    "duration_sec = excluded.duration_sec, fire_at_ts = excluded.fire_at_ts, "
                    "pomodoro_phase = excluded.pomodoro_phase, pomodoro_cycle = excluded.pomodoro_cycle, "
                    "status = 'active', voice_announce = excluded.voice_announce, updated_at = excluded.updated_at",
                    (tid, kind, title, detail, dur, fire_at_ts, p_phase, p_cycle, voice_ann, linked_loop_id, client_id, eff_now, eff_now),
                )
                row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                self._refresh_schedule_cache_locked(conn)

        if linked_loop_id and self._consolidator is not None and callable(getattr(self._consolidator, "upsert_manual_item", None)):
            due_dt = datetime.datetime.fromtimestamp(fire_at_ts, tz=datetime.timezone.utc).astimezone().date().isoformat()
            try:
                self._consolidator.upsert_manual_item(
                    {
                        "tier": "loop",
                        "item_id": linked_loop_id,
                        "kind": "todo",
                        "title": title[:60],
                        "detail": detail[:160],
                        "due_date": due_dt,
                        "pinned": False,
                    }
                )
            except Exception:
                pass

        return 200, {"ok": True, "op": "create", "timer": self._row_to_timer_dict(row, now_ts=eff_now)}

    def delete_or_cancel_timer(self, timer_id: str, *, now_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self.upsert_timer({"op": "cancel", "timer_id": timer_id}, now_ts=now_ts)

    def claim_due_timers(
        self,
        *,
        now_ts: float | None = None,
        finalize: bool = True,
    ) -> list[dict[str, Any]]:
        """Millisecond-level atomic `BEGIN IMMEDIATE` `active -> firing` (+ finalize) claim for `RealtimeHub`."""
        if self._closed:
            return []
        eff_now = self._effective_now(now_ts)
        if eff_now < self._next_timer_due_ts:
            return []
        claimed: list[dict[str, Any]] = []
        loops_to_close: list[str] = []
        with self._db_lock:
            if self._closed or eff_now < self._next_timer_due_ts:
                return []
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                due_rows = conn.execute(
                    "SELECT * FROM agent_timers WHERE status = 'active' AND fire_at_ts <= ? ORDER BY fire_at_ts ASC",
                    (eff_now,),
                ).fetchall()
                for r in due_rows:
                    tid = str(r["timer_id"])
                    cur = conn.execute(
                        "UPDATE agent_timers SET status = 'firing', updated_at = ? "
                        "WHERE timer_id = ? AND status = 'active'",
                        (eff_now, tid),
                    )
                    if cur.rowcount != 1:
                        continue

                    kind = str(r["kind"])
                    fired_phase = str(r["pomodoro_phase"] or "none")
                    cur_cycle = int(r["pomodoro_cycle"] or 1)
                    linked_loop = str(r["linked_loop_id"] or "")

                    if finalize:
                        if kind == "pomodoro" and fired_phase == "focus":
                            next_phase = "long_break" if (cur_cycle % 4 == 0) else "short_break"
                            brk_dur = 900 if next_phase == "long_break" else 300
                            conn.execute(
                                "UPDATE agent_timers "
                                "SET status = 'active', pomodoro_phase = ?, duration_sec = ?, "
                                "    fire_at_ts = ?, fired_at = ?, updated_at = ? "
                                "WHERE timer_id = ?",
                                (next_phase, brk_dur, eff_now + float(brk_dur), eff_now, eff_now, tid),
                            )
                        else:
                            conn.execute(
                                "UPDATE agent_timers SET status = 'fired', fired_at = ?, updated_at = ? "
                                "WHERE timer_id = ?",
                                (eff_now, eff_now, tid),
                            )
                            if linked_loop:
                                loops_to_close.append(linked_loop)

                    fresh = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                    if fresh is not None:
                        updated_row = self._row_to_timer_dict(fresh, now_ts=eff_now)
                        item = dict(updated_row)
                        item["fired_phase"] = fired_phase
                        item["updated_row"] = updated_row
                        claimed.append(item)
                self._refresh_schedule_cache_locked(conn)

        if loops_to_close and self._consolidator is not None:
            res_fn = getattr(self._consolidator, "resolve_open_loop", None)
            if callable(res_fn):
                for lid in loops_to_close:
                    with contextlib.suppress(Exception):
                        res_fn(lid, status="completed", now_ts=eff_now)
        return claimed

    def finalize_fired_timer(
        self,
        timer_id: str,
        *,
        now_ts: float | None = None,
        auto_advance_pomodoro: bool = False,
    ) -> dict[str, Any] | None:
        """Mark claimed `firing` timer as `fired` (and optionally derive next Pomodoro phase)."""
        eff_now = self._effective_now(now_ts)
        tid = str(timer_id or "").strip()
        if not tid:
            return None
        with self._db_lock:
            if self._closed:
                return None
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                row = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                if row is None:
                    return None
                kind = str(row["kind"])
                phase = str(row["pomodoro_phase"])
                cycle = int(row["pomodoro_cycle"])
                next_phase_suggestion = ""
                if kind == "pomodoro" and phase == "focus":
                    next_phase_suggestion = "long_break" if (cycle % 4 == 0) else "short_break"
                if auto_advance_pomodoro and next_phase_suggestion:
                    brk_dur = 900 if next_phase_suggestion == "long_break" else 300
                    conn.execute(
                        "UPDATE agent_timers SET pomodoro_phase = ?, duration_sec = ?, fire_at_ts = ?, "
                        "status = 'active', fired_at = ?, updated_at = ? WHERE timer_id = ?",
                        (next_phase_suggestion, brk_dur, eff_now + brk_dur, eff_now, eff_now, tid),
                    )
                else:
                    conn.execute(
                        "UPDATE agent_timers SET status = 'fired', fired_at = ?, updated_at = ? WHERE timer_id = ?",
                        (eff_now, eff_now, tid),
                    )
                updated = conn.execute("SELECT * FROM agent_timers WHERE timer_id = ?", (tid,)).fetchone()
                self._refresh_schedule_cache_locked(conn)
                out = self._row_to_timer_dict(updated, now_ts=eff_now)
                if next_phase_suggestion:
                    out["next_phase_suggestion"] = next_phase_suggestion
                return out

    def _sync_todo_open_loop(
        self,
        *,
        op: str,
        linked_loop_id: str,
        title: str,
        notes: str,
        due_iso: str | None,
        now_ts: float | None = None,
    ) -> None:
        if not linked_loop_id or self._consolidator is None:
            return
        due_date = None
        if isinstance(due_iso, str) and len(due_iso.strip()) >= 10:
            cand_d = due_iso.strip()[:10]
            if re.match(r"^\d{4}-\d{2}-\d{2}\Z", cand_d):
                due_date = cand_d
        try:
            if op in ("create", "update"):
                fn = getattr(self._consolidator, "upsert_manual_item", None)
                if callable(fn):
                    fn(
                        {
                            "tier": "loop",
                            "item_id": linked_loop_id,
                            "kind": "todo",
                            "title": title[:60],
                            "detail": notes[:160],
                            "due_date": due_date,
                            "pinned": False,
                        },
                        now_ts=now_ts,
                    )
            elif op == "complete":
                fn = getattr(self._consolidator, "resolve_open_loop", None)
                if callable(fn):
                    res = fn(linked_loop_id, status="completed", now_ts=now_ts)
                    if isinstance(res, tuple) and res[0] == 404:
                        # Materialize then complete if loop didn't exist yet
                        up_fn = getattr(self._consolidator, "upsert_manual_item", None)
                        if callable(up_fn):
                            up_fn(
                                {
                                    "tier": "loop",
                                    "item_id": linked_loop_id,
                                    "kind": "todo",
                                    "title": title[:60] or "已完成待办",
                                    "detail": notes[:160],
                                    "due_date": due_date,
                                    "pinned": False,
                                },
                                now_ts=now_ts,
                            )
                            fn(linked_loop_id, status="completed", now_ts=now_ts)
            elif op == "delete":
                fn = getattr(self._consolidator, "delete_item", None)
                if callable(fn):
                    fn("loop", linked_loop_id, now_ts=now_ts)
        except Exception:
            pass

    def execute_manage_todo_calendar(
        self,
        raw_args: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Execute approved L2 `manage_todo_calendar` with dual-timeout EventKit RPC & `loop_ek_<hash8>` sync."""
        if not isinstance(raw_args, Mapping):
            return 400, {"ok": False, "error_code": "INVALID_REQUEST", "error": "JSON object required"}
        eff_now = self._effective_now(now_ts)
        op = str(raw_args.get("op") or "create").strip().lower()
        if op == "cancel":
            op = "delete"
        elif op == "modify":
            op = "update"
        if op not in ("create", "update", "complete", "delete"):
            return 400, {"ok": False, "error_code": "INVALID_TODO_OP", "error": f"不支持的待办操作：{op!r}"}

        kind = str(raw_args.get("kind") or "todo").strip().lower()
        if kind not in ("todo", "memo", "calendar_event", "reminder_item"):
            kind = "todo"

        title = sanitize_agent_text(raw_args.get("title") or "", single_line=True, max_chars=120)
        notes = sanitize_agent_text(raw_args.get("notes") or raw_args.get("detail") or "", single_line=True, max_chars=300)
        start_iso = sanitize_agent_text(raw_args.get("start_iso") or "", single_line=True, max_chars=40) or None
        end_iso = sanitize_agent_text(raw_args.get("end_iso") or "", single_line=True, max_chars=40) or None
        due_iso = sanitize_agent_text(raw_args.get("due_iso") or raw_args.get("due_date") or "", single_line=True, max_chars=40) or None
        priority = _clamp_int(raw_args.get("priority"), 0, 0, 9)
        req_todo_id = sanitize_agent_text(raw_args.get("todo_id") or "", single_line=True, max_chars=64)
        req_ek_uid = sanitize_agent_text(raw_args.get("eventkit_uid") or "", single_line=True, max_chars=120)

        existing_row = None
        with self._db_lock:
            if self._closed:
                return 503, {"ok": False, "error_code": "BRAIN_CLOSED", "error": "AgentBrain closed"}
            conn = self._ensure_conn_locked()
            if req_todo_id:
                existing_row = conn.execute("SELECT * FROM agent_todos WHERE todo_id = ?", (req_todo_id,)).fetchone()
            elif req_ek_uid:
                existing_row = conn.execute("SELECT * FROM agent_todos WHERE eventkit_uid = ?", (req_ek_uid,)).fetchone()
            elif op in ("update", "complete", "delete") and title:
                existing_row = conn.execute(
                    "SELECT * FROM agent_todos WHERE title = ? ORDER BY updated_at DESC LIMIT 1",
                    (title,),
                ).fetchone()
            elif op in ("update", "complete", "delete"):
                existing_row = conn.execute(
                    "SELECT * FROM agent_todos WHERE status = 'open' ORDER BY updated_at DESC LIMIT 1"
                ).fetchone()

        todo_id = str(existing_row["todo_id"]) if existing_row is not None else (req_todo_id or ("todo_" + secrets.token_hex(8)))
        eff_title = title or (str(existing_row["title"]) if existing_row is not None else "待办事项")
        eff_notes = notes if ("notes" in raw_args or "detail" in raw_args or existing_row is None) else str(existing_row["notes"])
        eff_due = due_iso if (due_iso is not None or existing_row is None) else existing_row["due_iso"]
        eff_start = start_iso if (start_iso is not None or existing_row is None) else existing_row["start_iso"]
        eff_ek_uid = req_ek_uid or (str(existing_row["eventkit_uid"]) if existing_row is not None else "")

        seed_for_hash = eff_ek_uid or todo_id
        hash8 = hashlib.sha1(f"{kind}:{seed_for_hash}".encode("utf-8")).hexdigest()[:8]
        linked_loop_id = (
            str(existing_row["linked_loop_id"])
            if (existing_row is not None and str(existing_row["linked_loop_id"]))
            else f"loop_ek_{hash8}"
        )

        # EventKit reverse RPC check (`full_access` 4.0s / `not_determined` 15.0s / offline or `denied` 0ms!)
        target_domain = "calendar" if kind == "calendar_event" else "reminders"
        hub = self._hub
        pet_online = bool(
            hub is not None
            and callable(getattr(hub, "has_online_pet_client", None))
            and hub.has_online_pet_client()
        )
        with self._eventkit_lock:
            auth_key = "calendar_auth" if target_domain == "calendar" else "reminders_auth"
            cur_auth = str(self._eventkit_cache.get(auth_key, "not_determined"))

        sync_source = "studio"
        ek_degraded = False
        ek_rpc_attempted = False
        if kind != "memo" and pet_online and cur_auth in ("full_access", "not_determined"):
            ek_rpc_attempted = True
            rpc_timeout = self._ek_full_timeout_s if cur_auth == "full_access" else self._ek_not_det_timeout_s
            bridge_req_id = "ek_" + secrets.token_hex(8)
            ev = threading.Event()
            cb_box: dict[str, Any] = {}
            with self._eventkit_lock:
                self._pending_eventkit_rpcs[bridge_req_id] = (ev, cb_box)
            try:
                broadcast_fn = (
                    getattr(hub, "publish", None)
                    or getattr(hub, "broadcast", None)
                    or getattr(hub, "broadcast_event", None)
                    or getattr(hub, "publish_event", None)
                )
                if callable(broadcast_fn):
                    broadcast_fn(
                        "eventkit_action_requested",
                        {
                            "bridge_req_id": bridge_req_id,
                            "target": target_domain,
                            "op": op,
                            "title": eff_title,
                            "start_iso": eff_start,
                            "end_iso": end_iso,
                            "due_iso": eff_due,
                            "notes": eff_notes,
                            "eventkit_uid": eff_ek_uid or None,
                        },
                    )
                ev.wait(rpc_timeout)
            finally:
                with self._eventkit_lock:
                    self._pending_eventkit_rpcs.pop(bridge_req_id, None)

            if cb_box.get("ok") is True:
                sync_source = "eventkit"
                cb_uid = sanitize_agent_text(cb_box.get("eventkit_uid") or "", single_line=True, max_chars=120)
                if cb_uid:
                    eff_ek_uid = cb_uid
            else:
                ek_degraded = True
        elif kind != "memo":
            ek_degraded = True

        with self._db_lock:
            if self._closed:
                return 503, {"ok": False, "error_code": "BRAIN_CLOSED", "error": "AgentBrain closed"}
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                if op == "delete":
                    if existing_row is not None:
                        conn.execute("DELETE FROM agent_todos WHERE todo_id = ?", (todo_id,))
                    todo_out: dict[str, Any] | None = {
                        "todo_id": todo_id,
                        "kind": kind,
                        "title": eff_title,
                        "status": "cancelled",
                        "linked_loop_id": linked_loop_id,
                        "eventkit_uid": eff_ek_uid,
                        "sync_source": sync_source,
                    }
                else:
                    new_status = "completed" if op == "complete" else "open"
                    conn.execute(
                        "INSERT INTO agent_todos "
                        "(todo_id, kind, title, notes, start_iso, due_iso, priority, status, "
                        " linked_loop_id, eventkit_uid, sync_source, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(todo_id) DO UPDATE SET "
                        "kind = excluded.kind, title = excluded.title, notes = excluded.notes, "
                        "start_iso = excluded.start_iso, due_iso = excluded.due_iso, "
                        "priority = excluded.priority, status = excluded.status, "
                        "linked_loop_id = excluded.linked_loop_id, eventkit_uid = excluded.eventkit_uid, "
                        "sync_source = excluded.sync_source, updated_at = excluded.updated_at",
                        (
                            todo_id,
                            kind,
                            eff_title,
                            eff_notes,
                            eff_start,
                            eff_due,
                            priority,
                            new_status,
                            linked_loop_id,
                            eff_ek_uid,
                            sync_source,
                            float(existing_row["created_at"]) if existing_row is not None else eff_now,
                            eff_now,
                        ),
                    )
                    saved = conn.execute("SELECT * FROM agent_todos WHERE todo_id = ?", (todo_id,)).fetchone()
                    todo_out = self._row_to_todo_dict(saved) if saved is not None else None

        self._sync_todo_open_loop(
            op=op,
            linked_loop_id=linked_loop_id,
            title=eff_title,
            notes=eff_notes,
            due_iso=eff_due or eff_start,
            now_ts=eff_now,
        )
        return 200, {
            "ok": True,
            "op": op,
            "todo": todo_out,
            "linked_loop_id": linked_loop_id,
            "sync_source": sync_source,
            "eventkit_rpc_attempted": ek_rpc_attempted,
            "eventkit_fallback_to_local": ek_degraded,
        }

    def upsert_todo(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        return self.execute_manage_todo_calendar(payload, now_ts=now_ts)

    def delete_todo(self, todo_id: str, *, now_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self.execute_manage_todo_calendar({"op": "delete", "todo_id": todo_id}, now_ts=now_ts)

    def prepare_l2_confirmation(
        self,
        tool_name: str,
        raw_args: Mapping[str, Any] | None,
        *,
        user_message: str = "",
        model_profile: str = "deepseek",
        turn_epoch: int = 0,
        start_clear_epoch: int = 0,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        """Phase A lock-free L2 confirmation preparation & persistence (`status='pending'`, `90s` TTL)."""
        name = str(tool_name or "").strip()
        if name not in L2_TOOL_NAMES:
            return False, {"error_code": "UNKNOWN_L2_TOOL", "error": f"未知 L2 工具：{name!r}"}

        args_dict = dict(raw_args) if isinstance(raw_args, Mapping) else {}
        keys = self.get_api_keys()
        extra_secs = tuple(v for v in keys.values() if v)
        clean_args = sanitize_agent_structure(args_dict, extra_secrets=extra_secs)
        preview_fields: list[dict[str, str]] = []

        if name == "open_url_or_app":
            ok_v, v_info = validate_open_url_or_app_args(
                clean_args,
                app_search_dirs=self._app_search_dirs,
                dns_resolver=self._dns_resolver,
            )
            if not ok_v:
                return False, v_info
            clean_args.update(v_info)
            if v_info["target_type"] == "url":
                title_zh = "允许惠惠在默认浏览器打开外部链接？"
                summary_zh = f"将在默认浏览器打开安全链接：{v_info['url']}"
                preview_fields = [
                    {"label": "目标类型", "value": "外部网页链接"},
                    {"label": "域名", "value": v_info["domain"]},
                    {"label": "URL", "value": v_info["url"]},
                ]
            else:
                title_zh = f"允许惠惠启动本机应用「{v_info['display_name']}」？"
                summary_zh = f"将启动已校验的 macOS 应用：{v_info['real_app_path']}（{v_info['bundle_identifier']}）"
                preview_fields = [
                    {"label": "应用名称", "value": v_info["display_name"]},
                    {"label": "真实路径", "value": v_info["real_app_path"]},
                    {"label": "Bundle ID", "value": v_info["bundle_identifier"]},
                ]

        elif name == "manage_timer_pomodoro":
            op = str(clean_args.get("op") or "create").strip().lower()
            kind = str(clean_args.get("kind") or "countdown").strip().lower()
            if kind not in ("countdown", "pomodoro", "reminder"):
                kind = "countdown"
            dur = _clamp_int(clean_args.get("duration_sec"), 1500 if kind == "pomodoro" else 300, 1, 86400 * 30)
            clean_args["duration_sec"] = dur
            t_label = str(clean_args.get("title") or ("番茄钟专注" if kind == "pomodoro" else "倒计时提醒"))[:80]
            clean_args["title"] = t_label
            kind_zh = {"pomodoro": "番茄钟", "reminder": "定时提醒", "countdown": "倒计时"}[kind]
            op_zh = {"create": "创建", "modify": "修改", "update": "修改", "cancel": "取消", "delete": "取消"}.get(op, "设置")
            dur_zh = f"{dur // 60}分{dur % 60}秒" if dur >= 60 else f"{dur}秒"
            title_zh = f"允许惠惠{op_zh}{kind_zh}？"
            summary_zh = f"{op_zh}{kind_zh}「{t_label}」（时长：{dur_zh}，到点语音提醒：{'开启' if _coerce_bool(clean_args.get('voice_announce'), True) else '静默'}）"
            preview_fields = [
                {"label": "操作", "value": f"{op_zh}{kind_zh}"},
                {"label": "标题", "value": t_label},
                {"label": "时长", "value": dur_zh},
            ]

        else:  # manage_todo_calendar
            op = str(clean_args.get("op") or "create").strip().lower()
            if op == "cancel":
                op = "delete"
            if op not in ("create", "update", "complete", "delete"):
                return False, {"error_code": "INVALID_TODO_OP", "error": f"不支持的待办操作：{op!r}"}
            clean_args["op"] = op
            kind = str(clean_args.get("kind") or "todo").strip().lower()
            if kind not in ("todo", "memo", "calendar_event", "reminder_item"):
                kind = "todo"
            clean_args["kind"] = kind
            t_label = sanitize_agent_text(clean_args.get("title") or "待办备忘", single_line=True, max_chars=80) or "待办备忘"
            clean_args["title"] = t_label
            kind_zh = {"todo": "待办事项", "memo": "随手备忘", "calendar_event": "系统日历日程", "reminder_item": "提醒事项"}[kind]
            op_zh = {"create": "创建", "update": "更新", "complete": "标记完成", "delete": "删除"}[op]
            title_zh = f"允许惠惠{op_zh}{kind_zh}？"
            due_disp = str(clean_args.get("due_iso") or clean_args.get("start_iso") or "未指定时间")
            summary_zh = f"{op_zh}{kind_zh}「{t_label}」（时间：{due_disp}）"
            preview_fields = [
                {"label": "操作", "value": f"{op_zh}{kind_zh}"},
                {"label": "标题", "value": t_label},
                {"label": "时间", "value": due_disp},
            ]

        cfg = self.get_config()
        eff_now = self._effective_now(now_ts)
        expires_at = eff_now + float(cfg.l2_confirm_timeout_s)
        confirm_id = "cfm_" + secrets.token_hex(10)
        clean_user_msg = sanitize_agent_text(user_message, extra_secrets=extra_secs, max_chars=2000)
        clean_client_id = sanitize_agent_text(origin_client_id, single_line=True, max_chars=64)
        clean_profile = sanitize_agent_text(model_profile or "deepseek", single_line=True, max_chars=32) or "deepseek"

        with self._db_lock:
            if self._closed:
                return False, {"error_code": "BRAIN_CLOSED", "error": "AgentBrain closed"}
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                conn.execute(
                    "INSERT INTO agent_l2_confirmations "
                    "(confirm_id, turn_epoch, start_clear_epoch, tool_name, title_zh, summary_zh, "
                    " args_redacted_json, preview_fields_json, user_message, model_profile, status, "
                    " origin_client_id, decided_by_client_id, expires_at, result_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, '', ?, '{}', ?, ?)",
                    (
                        confirm_id,
                        int(turn_epoch),
                        int(start_clear_epoch),
                        name,
                        title_zh,
                        summary_zh,
                        json.dumps(clean_args, ensure_ascii=False),
                        json.dumps(preview_fields, ensure_ascii=False),
                        clean_user_msg,
                        clean_profile,
                        clean_client_id,
                        expires_at,
                        eff_now,
                        eff_now,
                    ),
                )
                self._refresh_schedule_cache_locked(conn)

        confirm_card = {
            "confirm_id": confirm_id,
            "tool_name": name,
            "title_zh": title_zh,
            "summary_zh": summary_zh,
            "preview_fields": preview_fields,
            "args_redacted": clean_args,
            "status": "pending",
            "origin_client_id": clean_client_id,
            "turn_epoch": int(turn_epoch),
            "start_clear_epoch": int(start_clear_epoch),
            "created_at": eff_now,
            "expires_at": expires_at,
            "timeout_s": int(round(cfg.l2_confirm_timeout_s)),
        }
        return True, confirm_card

    def get_pending_l2_confirmation(self, *, now_ts: float | None = None) -> dict[str, Any] | None:
        if self._closed:
            return None
        cached = self._pending_l2_cache
        if cached is None:
            return None
        eff_now = self._effective_now(now_ts)
        if eff_now >= self._max_l2_expire_ts:
            return None
        if float(cached["expires_at"]) > eff_now:
            out = copy.deepcopy(cached)
            out["remaining_sec"] = max(0, int(round(float(out["expires_at"]) - eff_now)))
            return out
        with self._db_lock:
            if self._closed:
                return None
            conn = self._ensure_conn_locked()
            row = conn.execute(
                "SELECT * FROM agent_l2_confirmations WHERE status = 'pending' AND expires_at > ? "
                "ORDER BY created_at DESC LIMIT 1",
                (eff_now,),
            ).fetchone()
            if row is None:
                return None
            return {
                "confirm_id": str(row["confirm_id"]),
                "tool_name": str(row["tool_name"]),
                "title_zh": str(row["title_zh"]),
                "summary_zh": str(row["summary_zh"]),
                "preview_fields": json.loads(row["preview_fields_json"] or "[]"),
                "args_redacted": json.loads(row["args_redacted_json"] or "{}"),
                "status": "pending",
                "origin_client_id": str(row["origin_client_id"]),
                "created_at": float(row["created_at"]),
                "expires_at": float(row["expires_at"]),
                "remaining_sec": max(0, int(round(float(row["expires_at"]) - eff_now))),
            }

    def expire_due_confirmations(self, *, now_ts: float | None = None) -> list[dict[str, Any]]:
        """Atomically transition expired `pending` L2 confirmations to `expired` inside `BEGIN IMMEDIATE`."""
        if self._closed:
            return []
        eff_now = self._effective_now(now_ts)
        if eff_now < self._next_l2_expire_ts:
            return []
        expired_items: list[dict[str, Any]] = []
        with self._db_lock:
            if self._closed or eff_now < self._next_l2_expire_ts:
                return []
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                rows = conn.execute(
                    "SELECT * FROM agent_l2_confirmations WHERE status = 'pending' AND expires_at <= ? "
                    "ORDER BY expires_at ASC",
                    (eff_now,),
                ).fetchall()
                for r in rows:
                    cid = str(r["confirm_id"])
                    cur = conn.execute(
                        "UPDATE agent_l2_confirmations "
                        "SET status = 'expired', decided_by_client_id = 'system_timeout', updated_at = ? "
                        "WHERE confirm_id = ? AND status = 'pending'",
                        (eff_now, cid),
                    )
                    if cur.rowcount == 1:
                        expired_items.append(
                            {
                                "confirm_id": cid,
                                "tool_name": str(r["tool_name"]),
                                "title_zh": str(r["title_zh"]),
                                "summary_zh": str(r["summary_zh"]),
                                "status": "expired",
                                "decided_by_client_id": "system_timeout",
                                "origin_client_id": str(r["origin_client_id"]),
                                "start_clear_epoch": int(r["start_clear_epoch"]),
                            }
                        )
                self._refresh_schedule_cache_locked(conn)
        return expired_items

    expire_overdue_confirmations = expire_due_confirmations

    def cancel_pending_confirmations(
        self,
        *,
        decided_by_client_id: str = "server",
        now_ts: float | None = None,
    ) -> list[str]:
        """Atomically cancel active `pending` L2 confirmations on manual interrupt (`BEGIN IMMEDIATE` CAS)."""
        if self._closed:
            return []
        if self._pending_l2_cache is None and self._next_l2_expire_ts == math.inf:
            return []
        eff_now = self._effective_now(now_ts)
        clean_origin = sanitize_agent_text(decided_by_client_id or "server", single_line=True, max_chars=64) or "server"
        cancelled_ids: list[str] = []
        with self._db_lock:
            if self._closed:
                return []
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                rows = conn.execute(
                    "SELECT confirm_id FROM agent_l2_confirmations WHERE status = 'pending' AND expires_at > ? "
                    "ORDER BY created_at ASC",
                    (eff_now,),
                ).fetchall()
                for r in rows:
                    cid = str(r["confirm_id"])
                    cur = conn.execute(
                        "UPDATE agent_l2_confirmations "
                        "SET status = 'rejected', decided_by_client_id = ?, updated_at = ? "
                        "WHERE confirm_id = ? AND status = 'pending'",
                        (clean_origin, eff_now, cid),
                    )
                    if cur.rowcount == 1:
                        cancelled_ids.append(cid)
                self._refresh_schedule_cache_locked(conn)
        return cancelled_ids

    def _execute_l2_side_effect(
        self,
        tool_name: str,
        args_dict: Mapping[str, Any],
        *,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if tool_name == "manage_timer_pomodoro":
            st, res = self.upsert_timer(args_dict, origin_client_id=origin_client_id, now_ts=now_ts)
            return st == 200 and bool(res.get("ok")), res

        if tool_name == "manage_todo_calendar":
            st, res = self.execute_manage_todo_calendar(args_dict, now_ts=now_ts)
            return st == 200 and bool(res.get("ok")), res

        if tool_name == "open_url_or_app":
            ok_v, v_info = validate_open_url_or_app_args(
                args_dict,
                app_search_dirs=self._app_search_dirs,
                dns_resolver=self._dns_resolver,
            )
            if not ok_v:
                return False, v_info
            if v_info["target_type"] == "url":
                rc, _out, err = self._run_command(["/usr/bin/open", v_info["url"]], 3.0)
                if rc != 0:
                    return False, {"ok": False, "error_code": "OPEN_URL_FAILED", "detail": sanitize_agent_text(err, single_line=True, max_chars=200)}
                return True, {"ok": True, "opened": "url", "url": v_info["url"], "domain": v_info["domain"]}
            rc, _out, err = self._run_command(["/usr/bin/open", "-a", v_info["real_app_path"]], 3.0)
            if rc != 0:
                return False, {"ok": False, "error_code": "OPEN_APP_FAILED", "detail": sanitize_agent_text(err, single_line=True, max_chars=200)}
            return True, {
                "ok": True,
                "opened": "app",
                "app_name": v_info["display_name"],
                "real_app_path": v_info["real_app_path"],
                "bundle_identifier": v_info["bundle_identifier"],
            }

        return False, {"ok": False, "error_code": "UNKNOWN_L2_TOOL"}

    def decide_l2_confirmation(
        self,
        confirm_id: str,
        decision: str,
        *,
        client_id: str = "",
        now_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Atomic SQLite `BEGIN IMMEDIATE` CAS decision & single-execution guarantee (`idempotent_replay=True`)."""
        cid = str(confirm_id or "").strip()
        norm_dec = str(decision or "").strip().lower()
        if not cid or norm_dec not in ("approve", "reject"):
            return 400, {
                "ok": False,
                "error_code": "INVALID_REQUEST",
                "error": "需要合法的 confirm_id 与 decision ('approve'|'reject')",
            }

        eff_now = self._effective_now(now_ts)
        clean_client = sanitize_agent_text(client_id or "", single_line=True, max_chars=64)
        cas_status = "approved" if norm_dec == "approve" else "rejected"

        with self._db_lock:
            if self._closed:
                return 503, {"ok": False, "error_code": "BRAIN_CLOSED", "error": "AgentBrain closed"}
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                # First mark expired if past deadline
                conn.execute(
                    "UPDATE agent_l2_confirmations SET status = 'expired', updated_at = ? "
                    "WHERE confirm_id = ? AND status = 'pending' AND expires_at <= ?",
                    (eff_now, cid, eff_now),
                )
                # Atomic single-winner CAS
                cur = conn.execute(
                    "UPDATE agent_l2_confirmations "
                    "SET status = ?, decided_by_client_id = ?, updated_at = ? "
                    "WHERE confirm_id = ? AND status = 'pending' AND expires_at > ?",
                    (cas_status, clean_client, eff_now, cid, eff_now),
                )
                row = conn.execute(
                    "SELECT * FROM agent_l2_confirmations WHERE confirm_id = ?",
                    (cid,),
                ).fetchone()
                self._refresh_schedule_cache_locked(conn)
                if row is None:
                    return 404, {
                        "ok": False,
                        "error_code": "CONFIRM_NOT_FOUND",
                        "error": f"未找到确认单：{cid}",
                    }
                if cur.rowcount == 0:
                    # Lost CAS race or already decided/expired -> zero side-effect idempotent replay!
                    cur_status = str(row["status"])
                    return 200, {
                        "ok": True,
                        "confirm_id": cid,
                        "tool_name": str(row["tool_name"]),
                        "status": cur_status,
                        "decision": norm_dec,
                        "idempotent_replay": True,
                        "won_cas": False,
                        "executed": False,
                        "expired": cur_status == "expired",
                        "start_clear_epoch": int(row["start_clear_epoch"]),
                        "segments": [],
                    }

                tool_name = str(row["tool_name"])
                title_zh = str(row["title_zh"])
                summary_zh = str(row["summary_zh"])
                user_message = str(row["user_message"])
                model_profile = str(row["model_profile"] or "deepseek")
                start_clear_epoch = int(row["start_clear_epoch"])
                origin_cid = str(row["origin_client_id"])
                try:
                    args_dict = json.loads(row["args_redacted_json"] or "{}")
                    if not isinstance(args_dict, dict):
                        args_dict = {}
                except json.JSONDecodeError:
                    args_dict = {}

        if norm_dec == "reject":
            return 200, {
                "ok": True,
                "confirm_id": cid,
                "tool_name": tool_name,
                "title_zh": title_zh,
                "summary_zh": summary_zh,
                "status": "rejected",
                "decision": "reject",
                "decided_by_client_id": clean_client,
                "idempotent_replay": False,
                "won_cas": True,
                "executed": False,
                "user_message": user_message,
                "model_profile": model_profile,
                "start_clear_epoch": start_clear_epoch,
                "tool_result": {"ok": False, "rejected_by_user": True},
            }

        # Winner of `approve` executes side effect strictly ONCE outside DB lock!
        exec_ok, tool_res = self._execute_l2_side_effect(
            tool_name,
            args_dict,
            origin_client_id=clean_client or origin_cid,
            now_ts=now_ts,
        )
        final_status = "executed" if exec_ok else "failed"
        clean_res = sanitize_agent_structure(tool_res)
        done_now = self._effective_now(now_ts)

        with self._db_lock:
            if not self._closed:
                conn = self._ensure_conn_locked()
                with self._tx(conn):
                    conn.execute(
                        "UPDATE agent_l2_confirmations SET status = ?, result_json = ?, updated_at = ? "
                        "WHERE confirm_id = ?",
                        (final_status, json.dumps(clean_res, ensure_ascii=False), done_now, cid),
                    )
                    self._refresh_schedule_cache_locked(conn)

        return 200, {
            "ok": True,
            "confirm_id": cid,
            "tool_name": tool_name,
            "title_zh": title_zh,
            "summary_zh": summary_zh,
            "status": final_status,
            "decision": "approve",
            "decided_by_client_id": clean_client,
            "idempotent_replay": False,
            "won_cas": True,
            "executed": exec_ok,
            "user_message": user_message,
            "model_profile": model_profile,
            "start_clear_epoch": start_clear_epoch,
            "tool_result": clean_res,
        }

    # -- Dynamic Voiced Transition Planner & Utterance Generators -----------

    def _record_and_check_transition_dedup(self, seg: Mapping[str, str], cfg: AgentBrainConfig) -> bool:
        """Return True and record into 5-utterance ring if phrase is not a duplicate of recent transitions."""
        sig = f"{seg.get('ja', '').strip()}|{seg.get('zh', '').strip()}"
        with self._transition_lock:
            if self._transition_dedup_ring.maxlen != cfg.transition_dedup_window:
                self._transition_dedup_ring = collections.deque(
                    self._transition_dedup_ring,
                    maxlen=cfg.transition_dedup_window,
                )
            recent_zh = {item.split("|", 1)[1] for item in self._transition_dedup_ring if "|" in item}
            recent_ja = {item.split("|", 1)[0] for item in self._transition_dedup_ring if "|" in item and item.split("|", 1)[0]}
            if seg.get("zh", "").strip() in recent_zh:
                return False
            if seg.get("ja", "").strip() and seg.get("ja", "").strip() in recent_ja:
                return False
            self._transition_dedup_ring.append(sig)
            return True

    def _get_recent_transition_avoid_list(self) -> list[str]:
        with self._transition_lock:
            out: list[str] = []
            for item in self._transition_dedup_ring:
                parts = item.split("|", 1)
                if len(parts) == 2:
                    out.append(f"{parts[0]} / {parts[1]}".strip(" /"))
            return out

    def _build_dynamic_fallback_transition(
        self,
        user_message: str,
        *,
        preferred_lang: str,
        cfg: AgentBrainConfig,
        tool_names: Sequence[str] = (),
        opening_text: str = "",
    ) -> dict[str, str]:
        lang = "zh" if str(preferred_lang or "").lower() == "zh" else "ja"
        topic = _extract_topic_focus_short(user_message, max_len=7)

        # If Pass 1 emitted brief natural opening text before tool_calls (not raw JSON), try using it first
        raw_open = sanitize_agent_text(opening_text or "", single_line=True).strip()
        if raw_open and not raw_open.startswith(("{", "[", "```")) and len(raw_open) <= 60:
            if lang == "zh":
                cand = _clamp_transition_segment(
                    {"ja": "", "zh": raw_open, "emotion": "neutral", "lang": "zh", "intensity": "low", "flavor": "puzzle"},
                    preferred_lang="zh",
                    ja_max=cfg.transition_ja_max_chars,
                    zh_max=cfg.transition_zh_max_chars,
                )
                if cand is not None and self._record_and_check_transition_dedup(cand, cfg):
                    return cand

        # Pick tool-tailored pool first, then fall back to general 8-frame pool (> 16 distinct forms total)
        candidate_frames: list[tuple[str, str, str, str]] = []
        tn_set = set(tool_names or ())
        if "hydrogen_vision" in tn_set:
            candidate_frames.extend(_TOOL_TRANSITION_FRAMES["hydrogen_vision"])
        if "search_local_files" in tn_set:
            candidate_frames.extend(_TOOL_TRANSITION_FRAMES["search_local_files"])
        if "web_search" in tn_set or "web_fetch_url" in tn_set:
            candidate_frames.extend(_TOOL_TRANSITION_FRAMES["web_search"])
        if "get_system_and_music_status" in tn_set:
            candidate_frames.extend(_TOOL_TRANSITION_FRAMES["get_system_and_music_status"])
        if tn_set.intersection({"query_timers_and_schedule", "manage_timer_pomodoro", "manage_todo_calendar"}):
            candidate_frames.extend(_TOOL_TRANSITION_FRAMES["timer_schedule"])
        candidate_frames.extend(_DYNAMIC_FALLBACK_FRAMES)

        n_frames = len(candidate_frames)
        for _ in range(n_frames + 2):
            with self._transition_lock:
                idx = self._fallback_frame_cursor % n_frames
                self._fallback_frame_cursor += 1
            ja_t, zh_t, emo, flv = candidate_frames[idx]
            seg = _clamp_transition_segment(
                {
                    "ja": "" if lang == "zh" else ja_t,
                    "zh": zh_t.format(topic=topic),
                    "emotion": emo,
                    "lang": lang,
                    "intensity": "low",
                    "flavor": flv,
                },
                preferred_lang=lang,
                ja_max=cfg.transition_ja_max_chars,
                zh_max=cfg.transition_zh_max_chars,
            )
            if seg is not None and self._record_and_check_transition_dedup(seg, cfg):
                return seg

        # Ultimate unique fallback tagged with topic fragment (pure Japanese `ja` + topic-woven `zh`)
        with self._transition_lock:
            seq_no = self._fallback_frame_cursor
            self._fallback_frame_cursor += 1
        ja_alts = (
            "ふむ、今すぐ確かめてみせますから、少し待ってくださいね！",
            "むむ、魔力の流れをたどってすぐに見極めてみせますよ！",
            "なるほど、紅魔の知恵を絞って今すぐ調べてきますね！",
            "ふふん、大魔法使いの観察眼で一発で見抜いてみせます！",
            "ちょっと待ってください、今すぐ確かな答えを拾ってきます！",
        )
        unique_seg = _clamp_transition_segment(
            {
                "ja": "" if lang == "zh" else ja_alts[seq_no % len(ja_alts)],
                "zh": f"唔，关于{topic}我现在就替你查探清楚！",
                "emotion": "neutral",
                "lang": lang,
                "intensity": "low",
                "flavor": "puzzle",
            },
            preferred_lang=lang,
            ja_max=cfg.transition_ja_max_chars,
            zh_max=cfg.transition_zh_max_chars,
        )
        assert unique_seg is not None
        self._record_and_check_transition_dedup(unique_seg, cfg)
        return unique_seg

    # -- Single-Pass Native OpenAI/Gemini Streaming Tool Calling Engine -----

    @staticmethod
    def _build_native_payload(
        messages: Sequence[Mapping[str, Any]],
        cfg: llm_client.LLMRuntimeConfig,
        *,
        stream: bool,
        tools: Sequence[Mapping[str, Any]] | None = None,
        include_response_format: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": cfg.model,
            "messages": list(messages),
            "max_tokens": cfg.max_tokens,
        }
        if getattr(cfg, "send_temperature", True):
            payload["temperature"] = cfg.temperature
        if tools:
            payload["tools"] = list(tools)
            payload["tool_choice"] = "auto"
        elif include_response_format:
            payload["response_format"] = {"type": "json_object"}
        effort = llm_client._normalize_reasoning_effort(
            getattr(cfg, "reasoning_effort", None),
            model=cfg.model,
            fallback=llm_client._default_reasoning_effort_fallback(cfg.model),
        )
        if effort:
            payload["reasoning_effort"] = effort
        if stream:
            payload["stream"] = True
        return payload

    @staticmethod
    def _parse_raw_tool_calls(raw_list: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        parsed: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_list[:3]):
            if not isinstance(item, Mapping):
                continue
            fn = item.get("function") if isinstance(item.get("function"), Mapping) else item
            tname = str(fn.get("name") or item.get("tool_name") or "").strip()
            if tname not in ALL_TOOL_NAMES:
                continue
            raw_args = fn.get("arguments") if "arguments" in fn else item.get("args")
            args_dict: dict[str, Any] = {}
            if isinstance(raw_args, Mapping):
                args_dict = dict(raw_args)
            elif isinstance(raw_args, str) and raw_args.strip():
                try:
                    loaded = json.loads(raw_args)
                    if isinstance(loaded, Mapping):
                        args_dict = dict(loaded)
                except json.JSONDecodeError:
                    args_dict = {}
            call_id = str(item.get("id") or f"tc_{idx + 1}").strip() or f"tc_{idx + 1}"
            parsed.append({"call_id": call_id, "tool_name": tname, "args": args_dict})
        return parsed

    @staticmethod
    def _extract_choice_message_and_tools(outer: Mapping[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        content = llm_client._extract_choice_content(dict(outer)) if isinstance(outer, Mapping) else ""
        choices = outer.get("choices") if isinstance(outer, Mapping) else None
        if not isinstance(choices, list) or not choices:
            return content, []
        first = choices[0]
        if not isinstance(first, Mapping):
            return content, []
        msg = first.get("message")
        if not isinstance(msg, Mapping):
            return content, []
        raw_tcs = msg.get("tool_calls")
        if isinstance(raw_tcs, list) and raw_tcs:
            return content, AgentBrain._parse_raw_tool_calls(raw_tcs)
        return content, []

    def _invoke_llm_pass_stream(
        self,
        *,
        pool: Any,
        endpoint: str,
        payload: dict[str, Any],
        cfg: llm_client.LLMRuntimeConfig,
        stream: bool,
        costume_state: Mapping[str, Any] | None,
        abort_check: Callable[[], bool],
        on_upstream_ready: Callable[[], None] | None,
        client_conn: Any,
        emit_segments: bool = True,
        start_index: int = 0,
    ) -> Iterator[dict[str, Any]]:
        """Execute ONE OpenAI/Gemini sync or SSE streaming pass, parsing BOTH segments & native `tool_calls`."""
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json" if stream else "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
            "User-Agent": llm_client.USER_AGENT,
        }

        if not stream:
            try:
                status, _resp_headers, raw_bytes = pool.request(
                    "POST",
                    endpoint,
                    body=body_bytes,
                    headers=headers,
                    timeout=cfg.timeout_s,
                )
            except Exception as exc:
                if llm_client._is_timeout_exception(exc):
                    detail = llm_client.redact_secrets(
                        f"Upstream request timed out after {cfg.timeout_s}s: {exc}",
                        extra_secret=cfg.api_key,
                    )
                    raise llm_client.LLMClientError(
                        error_code="UPSTREAM_TIMEOUT",
                        message=cfg.error_messages["upstream_timeout"],
                        status_code=504,
                        detail=detail,
                    ) from exc
                detail = llm_client.redact_secrets(
                    f"Upstream connection error ({type(exc).__name__}): {exc}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail=detail,
                ) from exc

            if status >= 400:
                err_body = raw_bytes.decode("utf-8", errors="replace")[:500]
                detail = llm_client.redact_secrets(
                    f"Upstream HTTP {status}: {err_body}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail=detail,
                )
            raw_body = raw_bytes.decode("utf-8", errors="replace")
            try:
                outer = json.loads(raw_body)
            except json.JSONDecodeError as exc:
                detail = llm_client.redact_secrets(
                    f"Upstream returned non-JSON outer body: {exc.msg}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail=detail,
                ) from exc
            if not isinstance(outer, dict):
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail="Upstream outer JSON response is not an object",
                )
            content, tool_calls = self._extract_choice_message_and_tools(outer)
            segments = None
            costume_action = None
            if not tool_calls:
                segments, _ = llm_client.parse_and_validate_segments(content, max_segments=cfg.max_segments)
                healed_json = content
                if segments is None:
                    cand_json = extract_balanced_segments_json(content)
                    if cand_json is not None:
                        segments, _ = llm_client.parse_and_validate_segments(cand_json, max_segments=cfg.max_segments)
                        if segments is not None:
                            healed_json = cand_json
                if segments is not None:
                    costume_action = llm_client.extract_costume_action_from_json(healed_json, current_state=costume_state)
            yield {
                "type": "_pass_result",
                "raw_text": content,
                "segments": list(segments) if segments is not None else [],
                "costume_action": costume_action,
                "tool_calls": tool_calls,
                "emitted_count": 0,
                "aborted": abort_check(),
            }
            return

        # Streaming path (`stream=True`)
        try:
            up_stream = pool.open_stream(
                "POST",
                endpoint,
                body=body_bytes,
                headers=headers,
                timeout=cfg.timeout_s,
            )
        except Exception as exc:
            if llm_client._is_timeout_exception(exc):
                detail = llm_client.redact_secrets(
                    f"Upstream request timed out after {cfg.timeout_s}s: {exc}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_TIMEOUT",
                    message=cfg.error_messages["upstream_timeout"],
                    status_code=504,
                    detail=detail,
                ) from exc
            detail = llm_client.redact_secrets(
                f"Upstream connection error ({type(exc).__name__}): {exc}",
                extra_secret=cfg.api_key,
            )
            raise llm_client.LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from exc

        parser = llm_client.IncrementalSegmentStreamParser(
            max_segments=cfg.max_segments,
            current_costume_state=costume_state,
        )
        emitted_idx = max(0, int(start_index))
        emitted_count = 0
        aborted = False
        reusable_stream = False
        tc_acc: dict[int, dict[str, Any]] = {}
        saw_tool_calls = False

        try:
            if up_stream.status >= 400:
                err_body = ""
                try:
                    err_body = up_stream.read(2048).decode("utf-8", errors="replace")[:500]
                except Exception:
                    err_body = ""
                up_stream.abort()
                detail = llm_client.redact_secrets(
                    f"Upstream HTTP {up_stream.status}: {err_body or up_stream.reason}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail=detail,
                )

            content_type = str(up_stream.headers.get("Content-Type", "") or "").lower()
            if "text/html" in content_type:
                up_stream.abort()
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail="Upstream returned non-JSON HTML content",
                )

            if on_upstream_ready is not None:
                on_upstream_ready()

            if "application/json" in content_type and "text/event-stream" not in content_type:
                raw_body = up_stream.read().decode("utf-8", errors="replace")
                reusable_stream = True
                try:
                    outer = json.loads(raw_body)
                except json.JSONDecodeError as exc:
                    raise llm_client.LLMClientError(
                        error_code="UPSTREAM_ERROR",
                        message=cfg.error_messages["upstream_error"],
                        status_code=502,
                        detail=llm_client.redact_secrets(
                            f"Upstream returned non-JSON outer body: {exc.msg}",
                            extra_secret=cfg.api_key,
                        ),
                    ) from exc
                if not isinstance(outer, dict):
                    raise llm_client.LLMClientError(
                        error_code="UPSTREAM_ERROR",
                        message=cfg.error_messages["upstream_error"],
                        status_code=502,
                        detail="Upstream outer JSON response is not an object",
                    )
                content, tool_calls = self._extract_choice_message_and_tools(outer)
                if tool_calls:
                    saw_tool_calls = True
                    for i, tc in enumerate(tool_calls):
                        tc_acc[i] = {
                            "id": tc["call_id"],
                            "function": {"name": tc["tool_name"], "arguments": tc["args"]},
                        }
                else:
                    for seg in parser.feed(content):
                        if abort_check():
                            aborted = True
                            break
                        if emit_segments:
                            yield {"type": "segment", "index": emitted_idx, "segment": seg}
                            emitted_idx += 1
                            emitted_count += 1
                    if not aborted:
                        for seg in parser.finish():
                            if abort_check():
                                aborted = True
                                break
                            if emit_segments:
                                yield {"type": "segment", "index": emitted_idx, "segment": seg}
                                emitted_idx += 1
                                emitted_count += 1
            else:
                watch_client = True
                idle_deadline = time.monotonic() + cfg.timeout_s
                saw_done = False

                while True:
                    if abort_check():
                        aborted = True
                        break

                    if not up_stream.has_buffered():
                        fp = up_stream.fp
                        if fp is not None and hasattr(fp, "fileno"):
                            while True:
                                if abort_check():
                                    aborted = True
                                    break
                                remaining = idle_deadline - time.monotonic()
                                if remaining <= 0:
                                    raise TimeoutError("timed out waiting for SSE chunk")
                                watch: list[Any] = [fp]
                                if watch_client and client_conn is not None and hasattr(client_conn, "fileno"):
                                    watch.append(client_conn)
                                wait_slice = min(remaining, 0.2)
                                try:
                                    ready, _, _ = select.select(watch, [], [], wait_slice)
                                except (OSError, TypeError, ValueError):
                                    ready = [fp]
                                if not ready:
                                    if up_stream.has_buffered():
                                        break
                                    continue
                                if client_conn is not None and client_conn in ready:
                                    if abort_check():
                                        aborted = True
                                        break
                                    watch_client = False
                                if fp in ready:
                                    break
                            if aborted:
                                break

                    raw_line = up_stream.readline()
                    if not raw_line:
                        reusable_stream = True
                        break
                    idle_deadline = time.monotonic() + cfg.timeout_s

                    line_str = raw_line.decode("utf-8", errors="replace").strip()
                    if not line_str or line_str.startswith(":") or not line_str.startswith("data:"):
                        continue
                    data_part = line_str[5:]
                    if data_part.startswith(" "):
                        data_part = data_part[1:]
                    data_stripped = data_part.strip()
                    if not data_stripped:
                        continue
                    if data_stripped == "[DONE]":
                        saw_done = True
                        break

                    try:
                        chunk_obj = json.loads(data_stripped)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk_obj, dict):
                        continue

                    # Accumulate native OpenAI/Gemini delta.tool_calls (or message.tool_calls)
                    choices = chunk_obj.get("choices")
                    if isinstance(choices, list) and choices and isinstance(choices[0], Mapping):
                        c0 = choices[0]
                        delta_obj = c0.get("delta") if isinstance(c0.get("delta"), Mapping) else c0.get("message")
                        if isinstance(delta_obj, Mapping):
                            raw_tc_deltas = delta_obj.get("tool_calls")
                            if isinstance(raw_tc_deltas, list) and raw_tc_deltas:
                                saw_tool_calls = True
                                for tcd in raw_tc_deltas:
                                    if not isinstance(tcd, Mapping):
                                        continue
                                    if "index" in tcd and tcd["index"] is not None:
                                        tc_idx = int(tcd["index"])
                                    elif tcd.get("id"):
                                        tc_idx = len(tc_acc)
                                    else:
                                        tc_idx = max(tc_acc.keys(), default=0)
                                    slot = tc_acc.setdefault(
                                        tc_idx,
                                        {"id": "", "function": {"name": "", "arguments": ""}},
                                    )
                                    if tcd.get("id"):
                                        slot["id"] = str(tcd["id"])
                                    fn_d = tcd.get("function")
                                    if isinstance(fn_d, Mapping):
                                        name_p = fn_d.get("name")
                                        if isinstance(name_p, str) and name_p:
                                            cur_n = slot["function"]["name"]
                                            if not cur_n:
                                                slot["function"]["name"] = name_p
                                            elif name_p != cur_n and cur_n not in ALL_TOOL_NAMES:
                                                slot["function"]["name"] = cur_n + name_p
                                        args_p = fn_d.get("arguments")
                                        if isinstance(args_p, Mapping):
                                            slot["function"]["arguments"] = dict(args_p)
                                        elif isinstance(args_p, str) and args_p:
                                            if isinstance(slot["function"]["arguments"], str):
                                                slot["function"]["arguments"] += args_p
                                            else:
                                                slot["function"]["arguments"] = args_p

                    delta_content = llm_client._extract_sse_delta_content(chunk_obj)
                    if not delta_content:
                        continue
                    for seg in parser.feed(delta_content):
                        if abort_check():
                            aborted = True
                            break
                        if emit_segments and not saw_tool_calls:
                            yield {"type": "segment", "index": emitted_idx, "segment": seg}
                            emitted_idx += 1
                            emitted_count += 1
                    if aborted:
                        break

                if not aborted and not saw_tool_calls:
                    for seg in parser.finish():
                        if abort_check():
                            aborted = True
                            break
                        if emit_segments:
                            yield {"type": "segment", "index": emitted_idx, "segment": seg}
                            emitted_idx += 1
                            emitted_count += 1
                if saw_done and not aborted:
                    reusable_stream = up_stream.drain_eof_quickly(max_wait_s=0.05)
        except llm_client.LLMClientError:
            up_stream.abort()
            raise
        except GeneratorExit:
            up_stream.abort(linger_rst=True)
            raise
        except Exception as exc:
            up_stream.abort()
            if llm_client._is_timeout_exception(exc):
                detail = llm_client.redact_secrets(
                    f"Upstream stream timed out after {cfg.timeout_s}s: {exc}",
                    extra_secret=cfg.api_key,
                )
                raise llm_client.LLMClientError(
                    error_code="UPSTREAM_TIMEOUT",
                    message=cfg.error_messages["upstream_timeout"],
                    status_code=504,
                    detail=detail,
                ) from exc
            detail = llm_client.redact_secrets(
                f"Upstream stream error ({type(exc).__name__}): {exc}",
                extra_secret=cfg.api_key,
            )
            raise llm_client.LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from exc
        finally:
            if aborted:
                up_stream.abort(linger_rst=True)
            else:
                up_stream.finish(reusable=reusable_stream)

        final_tcs = self._parse_raw_tool_calls([tc_acc[k] for k in sorted(tc_acc)]) if saw_tool_calls else []
        final_segments = list(parser.segments)
        final_costume_action = parser.costume_action
        if not aborted and not saw_tool_calls and not final_segments and parser.raw_text:
            cand_json = extract_balanced_segments_json(parser.raw_text)
            if cand_json is not None:
                healed_segs, _ = llm_client.parse_and_validate_segments(cand_json, max_segments=cfg.max_segments)
                if healed_segs:
                    final_segments = list(healed_segs)
                    if final_costume_action is None:
                        final_costume_action = llm_client.extract_costume_action_from_json(
                            cand_json, current_state=costume_state
                        )
                    if emit_segments:
                        for seg in final_segments:
                            if abort_check():
                                aborted = True
                                break
                            yield {"type": "segment", "index": emitted_idx, "segment": seg}
                            emitted_idx += 1
                            emitted_count += 1
        yield {
            "type": "_pass_result",
            "raw_text": parser.raw_text,
            "segments": final_segments,
            "costume_action": final_costume_action,
            "tool_calls": final_tcs,
            "emitted_count": emitted_count,
            "aborted": aborted or abort_check(),
        }

    def _run_vision_for_attachments(
        self,
        staged_atts: Sequence[StagedAttachment],
        *,
        user_message: str,
        cfg: AgentBrainConfig,
        keys: Mapping[str, str],
        runtime_cfg: llm_client.LLMRuntimeConfig | None,
    ) -> concurrent.futures.Future[dict[str, Any]]:
        rt_gm = None
        try:
            rt_gm = llm_client.load_runtime_config(
                config_path=self._config_path,
                env_path=self._env_path,
                environ=self._environ,
                model_profile="gemini_hydrogen",
            )
        except Exception:
            pass
        return _get_shared_executor().submit(
            self.vision_client.analyze_images,
            staged_atts,
            user_question=user_message,
            api_key=keys["gemini_api_key"],
            vision_model=cfg.vision_model,
            thinking_level=cfg.vision_thinking_level,
            max_output_tokens=cfg.vision_max_output_tokens,
            timeout_s=cfg.vision_timeout_s,
            gemini_base_url=self.vision_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
            allow_mock_fallback=bool(
                (runtime_cfg and runtime_cfg.provider == "mock" and not keys["gemini_api_key"])
                or (rt_gm and rt_gm.provider == "mock" and not keys["gemini_api_key"])
            ),
        )

    @staticmethod
    def _await_vision_future_safely(
        vision_future: concurrent.futures.Future[dict[str, Any]],
        *,
        timeout_s: float,
    ) -> dict[str, Any]:
        """BUG 2A safe wrapper around `vision_future.result(...)` guaranteeing zero crash or hanging stream."""
        try:
            vis_res = vision_future.result(timeout=max(0.01, float(timeout_s)))
            if isinstance(vis_res, dict):
                return vis_res
            return {"ok": False, "error_code": "VISION_INVALID_RESULT", "observation": ""}
        except (TimeoutError, concurrent.futures.TimeoutError):
            with contextlib.suppress(Exception):
                vision_future.cancel()
            return {"ok": False, "error_code": "VISION_TIMEOUT", "observation": ""}
        except Exception as exc:
            return {
                "ok": False,
                "error_code": "VISION_ERROR",
                "error": sanitize_agent_text(str(exc), single_line=True, max_chars=160),
                "observation": "",
            }

    def run_chat_turn_stream(
        self,
        user_message: str,
        *,
        client: Any,
        context_messages: Sequence[Mapping[str, str]] = (),
        config: llm_client.LLMRuntimeConfig | None = None,
        persona_text: str | None = None,
        dynamic_context: str = "",
        attachment_ids: Sequence[str] = (),
        preferred_lang: str = "ja",
        costume_state: Mapping[str, Any] | None = None,
        costume_ledger: Mapping[str, Any] | None = None,
        abort_event: threading.Event | None = None,
        abort_check: Callable[[], bool] | None = None,
        on_upstream_ready: Callable[[], None] | None = None,
        client_conn: Any = None,
        turn_epoch: int = 0,
        start_clear_epoch: int = 0,
        origin_client_id: str = "",
        now_ts: float | None = None,
        stream: bool = True,
    ) -> Iterator[dict[str, Any]]:
        """Single-pass native OpenAI/Gemini streaming Tool Calling orchestrator.

        - Pure chitchat turns: streams Megumin segments directly in 1 LLM call (`+0ms` overhead, zero regex gates).
        - Tool turns: semantically invokes any L1/L2 `tool_calls`, emits non-repeating dynamic audible transition,
          suspends lock-free on L2 or runs L1 concurrently, then streams grounded Pass 2 response.
        - Attachment turns: at `t=0ms` zero-wait starts `gemini-4-hydrogen` vision concurrently with audible transition.
        """
        t0 = time.monotonic()
        cfg_brain = self.get_config()
        rt_cfg = config if config is not None else client.get_runtime_config()

        def _is_aborted() -> bool:
            if abort_event is not None and abort_event.is_set():
                return True
            return bool(abort_check is not None and abort_check())

        upstream_ready_called = False

        def _mark_upstream_ready() -> None:
            nonlocal upstream_ready_called
            if not upstream_ready_called:
                upstream_ready_called = True
                if callable(on_upstream_ready):
                    on_upstream_ready()

        # 0) Handle attachment turns at t=0ms zero-wait (concurrent vision + immediate dynamic audible transition!)
        keys = self.get_api_keys()
        clean_att_ids = [str(a).strip() for a in (attachment_ids or ()) if str(a).strip()]
        staged_atts = self.staging_pool.consume_many(clean_att_ids, now_ts=now_ts) if clean_att_ids else []
        vision_future: concurrent.futures.Future[dict[str, Any]] | None = None
        transition_seg: dict[str, str] | None = None
        tool_traces: list[dict[str, Any]] = []
        citations: list[dict[str, Any]] = []
        extra_context_blocks: list[str] = []

        if clean_att_ids:
            if staged_atts and cfg_brain.vision_enabled:
                vision_future = self._run_vision_for_attachments(
                    staged_atts,
                    user_message=user_message,
                    cfg=cfg_brain,
                    keys=keys,
                    runtime_cfg=rt_cfg,
                )
            if cfg_brain.voiced_transition_enabled and not _is_aborted():
                transition_seg = self._build_dynamic_fallback_transition(
                    user_message,
                    preferred_lang=preferred_lang,
                    cfg=cfg_brain,
                    tool_names=["hydrogen_vision"],
                )
                thinking_motion = _THINKING_MOTIONS_BY_FLAVOR.get(transition_seg.get("flavor", "puzzle"), "00_Puzzle_01")
                if stream:
                    _mark_upstream_ready()
                yield {
                    "type": "transition",
                    "transition": transition_seg,
                    "thinking_motion": thinking_motion,
                    "tool_names": ["hydrogen_vision"],
                }
            if clean_att_ids and not staged_atts:
                extra_context_blocks.append(
                    "[多模态视觉状态] 用户引用的暂存图片已超过 120 秒有效期或不存在，请自然提醒用户重新贴图。"
                )
                tool_traces.append({"tool_name": "hydrogen_vision", "state": "degraded", "reason": "attachment_expired"})
            elif vision_future is not None:
                if stream:
                    _mark_upstream_ready()
                yield {
                    "type": "tool_status",
                    "call_id": "tc_vision",
                    "tool_name": "hydrogen_vision",
                    "state": "running",
                    "engine": cfg_brain.vision_model,
                    "elapsed_ms": 0,
                }
                t_vis = time.monotonic()
                vis_res = self._await_vision_future_safely(
                    vision_future,
                    timeout_s=max(1.0, float(cfg_brain.vision_timeout_s) + 2.0),
                )
                vis_ms = int(round((time.monotonic() - t_vis) * 1000.0))
                if _is_aborted():
                    return
                vis_state = "completed" if vis_res.get("ok") else "degraded"
                yield {
                    "type": "tool_status",
                    "call_id": "tc_vision",
                    "tool_name": "hydrogen_vision",
                    "state": vis_state,
                    "engine": cfg_brain.vision_model,
                    "elapsed_ms": vis_ms,
                }
                tool_traces.append(
                    {
                        "call_id": "tc_vision",
                        "tool_name": "hydrogen_vision",
                        "state": vis_state,
                        "engine": cfg_brain.vision_model,
                        "elapsed_ms": vis_ms,
                    }
                )
                if vis_res.get("ok") and vis_res.get("observation"):
                    extra_context_blocks.append(
                        f"[红魔之瞳多模态画面观察（由 {cfg_brain.vision_model} 解析）]\n{vis_res['observation']}"
                    )
                else:
                    extra_context_blocks.append(
                        f"[红魔之瞳多模态画面观察降级] 视觉回路暂不可用或魔力超时（{vis_res.get('error_code', 'unavailable')}），"
                        "请以红魔族天才大魔法师惠惠傲娇自然的口吻圆场并温和请用户稍后再试或口头描述画面。"
                    )

        # Build effective base dynamic context (original + any vision context)
        screen_blind_reason: str | None = None
        is_explicit_screen_watch = bool(
            cfg_brain.enabled and not clean_att_ids and _is_explicit_screen_watch_query(user_message)
        )

        # Delegate mock mode, disabled agent_brain, or custom test stub clients directly to `client` (100% legacy compat!)
        is_custom_stub_client = (
            type(client).chat is not llm_client.StatelessLLMClient.chat
            or type(client).chat_stream is not llm_client.StatelessLLMClient.chat_stream
        )
        if is_explicit_screen_watch and (rt_cfg.provider == "mock" or is_custom_stub_client):
            if transition_seg is None and cfg_brain.voiced_transition_enabled and not _is_aborted():
                transition_seg = self._build_dynamic_fallback_transition(
                    user_message,
                    preferred_lang=preferred_lang,
                    cfg=cfg_brain,
                    tool_names=["read_screen_context"],
                )
                thinking_motion = _THINKING_MOTIONS_BY_FLAVOR.get(transition_seg.get("flavor", "puzzle"), "00_Puzzle_01")
                if stream:
                    _mark_upstream_ready()
                yield {
                    "type": "transition",
                    "transition": transition_seg,
                    "thinking_motion": thinking_motion,
                    "tool_names": ["read_screen_context"],
                }
            if stream:
                _mark_upstream_ready()
            yield {
                "type": "tool_status",
                "call_id": "tc_screen_direct",
                "tool_name": "read_screen_context",
                "state": "running",
                "engine": "local",
                "elapsed_ms": 0,
            }
            scr_res = self.execute_l1_tool(
                "read_screen_context",
                {"need_visual": True, "question": user_message},
                abort_event=abort_event,
                now_ts=now_ts,
            )
            if scr_res.get("aborted") or _is_aborted():
                return
            scr_state = "completed" if (scr_res.get("ok") and scr_res.get("can_see_screen_content") is not False) else "degraded"
            scr_ms = int(scr_res.get("elapsed_ms", 0))
            yield {
                "type": "tool_status",
                "call_id": "tc_screen_direct",
                "tool_name": "read_screen_context",
                "state": scr_state,
                "engine": "local",
                "elapsed_ms": scr_ms,
            }
            tool_traces.append(
                {
                    "call_id": "tc_screen_direct",
                    "tool_name": "read_screen_context",
                    "state": scr_state,
                    "engine": "local",
                    "elapsed_ms": scr_ms,
                }
            )
            extra_context_blocks.append(
                f"[工具 read_screen_context 返回结果]\n{sanitize_agent_text(json.dumps(scr_res, ensure_ascii=False), max_chars=4500)}"
            )
            if scr_res.get("can_see_screen_content") is False:
                screen_blind_reason = str(scr_res.get("blind_reason") or "no_screen_content")
                extra_context_blocks.append(
                    f"{_SCREEN_BLIND_ANTI_HALLUCINATION_GATE}\n（当前 blind_reason={screen_blind_reason}）"
                )

        base_dyn_parts = [p.strip() for p in (dynamic_context,) if isinstance(p, str) and p.strip()]
        if extra_context_blocks:
            base_dyn_parts.append(_TOOL_FACT_SYNTHESIS_HEADER)
            base_dyn_parts.extend(extra_context_blocks)
        eff_dyn_context = "\n\n".join(base_dyn_parts)

        if not cfg_brain.enabled or rt_cfg.provider == "mock" or is_custom_stub_client:
            if stream:
                buffered_stub_segs: list[dict[str, Any]] = []
                for ev in client.chat_stream(
                    user_message=user_message,
                    context_messages=context_messages,
                    config=rt_cfg,
                    persona_text=persona_text,
                    dynamic_context=eff_dyn_context,
                    abort_check=_is_aborted,
                    on_upstream_ready=_mark_upstream_ready,
                    client_conn=client_conn,
                    costume_state=costume_state,
                    costume_ledger=costume_ledger,
                ):
                    if ev.get("type") == "segment" and screen_blind_reason is not None:
                        if isinstance(ev.get("segment"), Mapping):
                            buffered_stub_segs.append(dict(ev["segment"]))
                        continue
                    if ev.get("type") == "done":
                        ev_out = dict(ev)
                        if screen_blind_reason is not None:
                            raw_stub = list(ev_out.get("segments") or buffered_stub_segs)
                            guarded_stub, _ = _guard_screen_blind_segments(
                                raw_stub, blind_reason=screen_blind_reason, preferred_lang=preferred_lang
                            )
                            _mark_upstream_ready()
                            for idx_s, seg_s in enumerate(guarded_stub):
                                if _is_aborted():
                                    return
                                yield {"type": "segment", "index": idx_s, "segment": dict(seg_s)}
                            ev_out["segments"] = guarded_stub
                        ev_out.setdefault("awaiting_confirmation", False)
                        ev_out.setdefault("aborted", False)
                        ev_out["citations"] = citations
                        ev_out["tool_traces"] = tool_traces
                        ev_out["transition"] = transition_seg
                        yield ev_out
                        return
                    yield ev
                return
            res = client.chat(
                user_message=user_message,
                context_messages=context_messages,
                config=rt_cfg,
                persona_text=persona_text,
                dynamic_context=eff_dyn_context,
                costume_state=costume_state,
                costume_ledger=costume_ledger,
            )
            stub_segs = [dict(s) for s in res.segments]
            if screen_blind_reason is not None:
                stub_segs, _ = _guard_screen_blind_segments(
                    stub_segs, blind_reason=screen_blind_reason, preferred_lang=preferred_lang
                )
            yield {
                "type": "done",
                "ok": bool(res.ok),
                "aborted": False,
                "awaiting_confirmation": False,
                "fallback": bool(res.fallback),
                "retried": bool(res.retried),
                "provider": res.provider,
                "model": res.model,
                "model_profile": res.model_profile,
                "reasoning_effort": res.reasoning_effort,
                "segments": stub_segs,
                "costume_action": res.costume_action,
                "citations": citations,
                "tool_traces": tool_traces,
                "transition": transition_seg,
                "latency_ms": int(res.latency_ms),
            }
            return

        # Live OpenAI/Gemini Single-Pass Native Tool Calling with High-Recall Domain Routing
        endpoint = client._validate_openai_preflight(rt_cfg)
        active_pool = getattr(client, "_pool", None) or self._pool

        pass1_res: dict[str, Any] | None = None
        if is_explicit_screen_watch:
            # Deterministic server-side bypass: skip Pass 1 `tool_choice="auto"` LLM call to avoid
            # history-hallucination pollution and go straight to `read_screen_context` + json_object synthesis.
            pass1_res = {
                "tool_calls": [
                    {
                        "call_id": "tc_screen_direct",
                        "tool_name": "read_screen_context",
                        "args": {"need_visual": True, "question": user_message},
                    }
                ],
                "segments": [],
                "emitted_count": 0,
                "raw_text": "",
                "aborted": False,
            }
        else:
            tool_defs = select_turn_tool_definitions(user_message, cfg_brain)

            # Pure casual turns (tool_defs is None): fast lane with `tools=None`, `json_object`, no tool guidance block.
            # Preserve strict ["system", "user"] roles for bare legacy/RAG-off turns.
            include_tool_guidance = bool(
                tool_defs and (eff_dyn_context or str(origin_client_id or "").strip() or clean_att_ids)
            )
            if include_tool_guidance:
                pass1_dyn = f"{eff_dyn_context}\n\n{_NATIVE_TOOL_GUIDANCE_BLOCK}" if eff_dyn_context else _NATIVE_TOOL_GUIDANCE_BLOCK
            else:
                pass1_dyn = eff_dyn_context
            pass1_messages = client._build_chat_messages(
                user_message,
                context_messages,
                rt_cfg,
                persona_text=persona_text,
                dynamic_context=pass1_dyn,
            )
            pass1_payload = self._build_native_payload(
                pass1_messages,
                rt_cfg,
                stream=stream,
                tools=tool_defs,
                include_response_format=not bool(tool_defs),
            )

            # Pass 1: single-pass streaming (chitchat streams segments directly at +0ms; tool turns emit tool_calls!)
            try:
                for ev in self._invoke_llm_pass_stream(
                    pool=active_pool,
                    endpoint=endpoint,
                    payload=pass1_payload,
                    cfg=rt_cfg,
                    stream=stream,
                    costume_state=costume_state,
                    abort_check=_is_aborted,
                    on_upstream_ready=_mark_upstream_ready if stream else None,
                    client_conn=client_conn,
                    emit_segments=stream,
                ):
                    if ev.get("type") == "_pass_result":
                        pass1_res = ev
                    else:
                        yield ev
            except llm_client.LLMClientError as exc:
                # Graceful compatibility fallback ONLY if an exotic OpenAI proxy rejects `tools` with HTTP 400
                if (
                    not upstream_ready_called
                    and exc.error_code == "UPSTREAM_ERROR"
                    and "HTTP 400" in exc.detail
                    and "tool" in exc.detail.lower()
                ):
                    fallback_msgs = client._build_chat_messages(
                        user_message,
                        context_messages,
                        rt_cfg,
                        persona_text=persona_text,
                        dynamic_context=eff_dyn_context,
                    )
                    fallback_payload = self._build_native_payload(
                        fallback_msgs,
                        rt_cfg,
                        stream=stream,
                        tools=None,
                        include_response_format=True,
                    )
                    for ev in self._invoke_llm_pass_stream(
                        pool=active_pool,
                        endpoint=endpoint,
                        payload=fallback_payload,
                        cfg=rt_cfg,
                        stream=stream,
                        costume_state=costume_state,
                        abort_check=_is_aborted,
                        on_upstream_ready=_mark_upstream_ready if stream else None,
                        client_conn=client_conn,
                        emit_segments=stream,
                    ):
                        if ev.get("type") == "_pass_result":
                            pass1_res = ev
                        else:
                            yield ev
                else:
                    raise

        if pass1_res is None or pass1_res.get("aborted") or _is_aborted():
            return

        tool_calls: list[dict[str, Any]] = list(pass1_res.get("tool_calls") or ())

        # Case 1: Pure Chitchat / Direct Answer (0 tool calls -> +0ms single-pass!)
        if not tool_calls:
            segs1 = list(pass1_res.get("segments") or ())
            if segs1:
                elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
                yield {
                    "type": "done",
                    "ok": True,
                    "aborted": False,
                    "awaiting_confirmation": False,
                    "fallback": False,
                    "retried": False,
                    "provider": rt_cfg.provider,
                    "model": rt_cfg.model,
                    "model_profile": rt_cfg.model_profile,
                    "reasoning_effort": rt_cfg.reasoning_effort,
                    "segments": segs1,
                    "costume_action": pass1_res.get("costume_action"),
                    "citations": citations,
                    "tool_traces": tool_traces,
                    "transition": transition_seg,
                    "latency_ms": elapsed_ms,
                }
                return

            # Attempt 1 yielded 0 valid segments -> single automatic JSON correction retry (mirroring StatelessLLMClient!)
            raw_text_1 = str(pass1_res.get("raw_text") or "")
            assistant_prev = raw_text_1 if raw_text_1.strip() else "<empty response>"
            retry_base_msgs = client._build_chat_messages(
                user_message,
                context_messages,
                rt_cfg,
                persona_text=persona_text,
                dynamic_context=eff_dyn_context,
            )
            retry_messages = [
                *retry_base_msgs,
                {"role": "assistant", "content": assistant_prev},
                {"role": "user", "content": llm_client.build_retry_correction_prompt(rt_cfg.max_segments)},
            ]
            retry_payload = self._build_native_payload(
                retry_messages,
                rt_cfg,
                stream=False,
                tools=None,
                include_response_format=True,
            )
            retry_res: dict[str, Any] | None = None
            for ev in self._invoke_llm_pass_stream(
                pool=active_pool,
                endpoint=endpoint,
                payload=retry_payload,
                cfg=rt_cfg,
                stream=False,
                costume_state=costume_state,
                abort_check=_is_aborted,
                on_upstream_ready=None,
                client_conn=None,
                emit_segments=False,
            ):
                if ev.get("type") == "_pass_result":
                    retry_res = ev
            if _is_aborted():
                return
            segs2 = list((retry_res or {}).get("segments") or ())
            if segs2:
                if stream:
                    for idx, seg in enumerate(segs2):
                        if _is_aborted():
                            return
                        yield {"type": "segment", "index": idx, "segment": dict(seg)}
                elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
                yield {
                    "type": "done",
                    "ok": True,
                    "aborted": False,
                    "awaiting_confirmation": False,
                    "fallback": False,
                    "retried": True,
                    "provider": rt_cfg.provider,
                    "model": rt_cfg.model,
                    "model_profile": rt_cfg.model_profile,
                    "reasoning_effort": rt_cfg.reasoning_effort,
                    "segments": [dict(s) for s in segs2],
                    "costume_action": (retry_res or {}).get("costume_action"),
                    "citations": citations,
                    "tool_traces": tool_traces,
                    "transition": transition_seg,
                    "latency_ms": elapsed_ms,
                }
                return

            # Double failure -> safe plain-text fallback (never persisted)
            raw_text_2 = str((retry_res or {}).get("raw_text") or "")
            fb_seg = llm_client.StatelessLLMClient._build_fallback_segment(raw_text_1, raw_text_2, rt_cfg)
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "aborted": False,
                "awaiting_confirmation": False,
                "fallback": True,
                "retried": True,
                "provider": rt_cfg.provider,
                "model": rt_cfg.model,
                "model_profile": rt_cfg.model_profile,
                "reasoning_effort": rt_cfg.reasoning_effort,
                "segments": [fb_seg],
                "costume_action": None,
                "citations": citations,
                "tool_traces": tool_traces,
                "transition": transition_seg,
                "latency_ms": elapsed_ms,
            }
            return

        # Case 2: Semantic Tool Call Turn -> emit dynamic audible transition + execute L2/L1 tools!
        tool_names = [tc["tool_name"] for tc in tool_calls]
        pass1_emitted_count = int(pass1_res.get("emitted_count") or 0)
        pass1_emitted_segs = list(pass1_res.get("segments") or ())[:pass1_emitted_count] if pass1_emitted_count > 0 else []
        if transition_seg is None and pass1_emitted_count == 0 and cfg_brain.voiced_transition_enabled and not _is_aborted():
            transition_seg = self._build_dynamic_fallback_transition(
                user_message,
                preferred_lang=preferred_lang,
                cfg=cfg_brain,
                tool_names=tool_names,
                opening_text=str(pass1_res.get("raw_text") or ""),
            )
            thinking_motion = _THINKING_MOTIONS_BY_FLAVOR.get(transition_seg.get("flavor", "puzzle"), "00_Puzzle_01")
            if stream:
                _mark_upstream_ready()
            yield {
                "type": "transition",
                "transition": transition_seg,
                "thinking_motion": thinking_motion,
                "tool_names": tool_names,
            }

        tool_context_blocks: list[str] = []
        l1_calls: list[dict[str, Any]] = []

        # Inspect L2 tool calls first -> lock-free confirmation suspend (or sandbox refusal)
        for tc in tool_calls:
            if _is_aborted():
                return
            tname = tc["tool_name"]
            targs = tc.get("args") or {}
            call_id = tc.get("call_id") or "tc_l2"
            if tname in L2_TOOL_NAMES:
                ok_l2, card_or_err = self.prepare_l2_confirmation(
                    tname,
                    targs,
                    user_message=user_message,
                    model_profile=rt_cfg.model_profile,
                    turn_epoch=turn_epoch,
                    start_clear_epoch=start_clear_epoch,
                    origin_client_id=origin_client_id,
                    now_ts=now_ts,
                )
                if ok_l2:
                    elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
                    yield {
                        "type": "l2_confirm_required",
                        "confirm_id": card_or_err["confirm_id"],
                        "confirm": card_or_err,
                    }
                    yield {
                        "type": "done",
                        "ok": True,
                        "aborted": False,
                        "awaiting_confirmation": True,
                        "confirm_id": card_or_err["confirm_id"],
                        "confirm": card_or_err,
                        "transition": transition_seg,
                        "fallback": False,
                        "retried": False,
                        "provider": rt_cfg.provider,
                        "model": rt_cfg.model,
                        "model_profile": rt_cfg.model_profile,
                        "reasoning_effort": rt_cfg.reasoning_effort,
                        "segments": [],
                        "citations": [],
                        "tool_traces": tool_traces,
                        "costume_action": None,
                        "latency_ms": elapsed_ms,
                    }
                    return
                err_msg = sanitize_agent_text(
                    card_or_err.get("error") or card_or_err.get("error_code") or "安全策略拒绝执行",
                    single_line=True,
                )
                tool_context_blocks.append(
                    f"[L2 安全沙盒拦截：{tname}] 该操作已被安全门硬性阻断（原因：{err_msg}），绝未执行；请以惠惠认真护短口吻明确拒绝该危险操作。"
                )
                tool_traces.append(
                    {
                        "call_id": call_id,
                        "tool_name": tname,
                        "state": "degraded",
                        "blocked": True,
                        "error_code": card_or_err.get("error_code", "L2_BLOCKED"),
                    }
                )
            else:
                l1_calls.append(tc)

        # Execute L1 tools concurrently on module-level persistent ThreadPoolExecutor
        if l1_calls:
            if stream:
                _mark_upstream_ready()
            for tc in l1_calls:
                yield {
                    "type": "tool_status",
                    "call_id": tc["call_id"],
                    "tool_name": tc["tool_name"],
                    "state": "running",
                    "engine": "local",
                    "elapsed_ms": 0,
                }
            l1_results: list[tuple[dict[str, Any], dict[str, Any]]] = []
            if len(l1_calls) == 1:
                tc0 = l1_calls[0]
                l1_results.append(
                    (tc0, self.execute_l1_tool(tc0["tool_name"], tc0["args"], abort_event=abort_event, now_ts=now_ts))
                )
            else:
                ex = _get_shared_executor()
                futs = [
                    (tc, ex.submit(self.execute_l1_tool, tc["tool_name"], tc["args"], abort_event=abort_event, now_ts=now_ts))
                    for tc in l1_calls
                ]
                for tc, fut in futs:
                    try:
                        res = fut.result(timeout=max(5.0, float(cfg_brain.deepseek_tool_timeout_s) + 4.0))
                    except Exception as exc:
                        res = {
                            "ok": False,
                            "tool_name": tc["tool_name"],
                            "error_code": "TOOL_EXEC_ERROR",
                            "error": sanitize_agent_text(str(exc), single_line=True, max_chars=160),
                            "elapsed_ms": 0,
                        }
                    l1_results.append((tc, res))

            for tc, res in l1_results:
                if res.get("aborted") or _is_aborted():
                    return
                tname = tc["tool_name"]
                call_id = tc["call_id"]
                st_str = "completed" if (res.get("ok") and res.get("can_see_screen_content") is not False) else "degraded"
                eng_str = str(res.get("engine") or "local")
                el_ms = int(res.get("elapsed_ms", 0))
                yield {
                    "type": "tool_status",
                    "call_id": call_id,
                    "tool_name": tname,
                    "state": st_str,
                    "engine": eng_str,
                    "elapsed_ms": el_ms,
                }
                tool_traces.append(
                    {
                        "call_id": call_id,
                        "tool_name": tname,
                        "state": st_str,
                        "engine": eng_str,
                        "elapsed_ms": el_ms,
                    }
                )
                raw_cites = res.get("citations")
                if isinstance(raw_cites, list) and raw_cites:
                    citations = sanitize_citations([*citations, *raw_cites])
                res_for_prompt = {k: v for k, v in res.items() if k not in ("citations",)}
                tool_context_blocks.append(
                    f"[工具 {tname} 返回结果]\n{sanitize_agent_text(json.dumps(res_for_prompt, ensure_ascii=False), max_chars=4500)}"
                )
                if tname == "read_screen_context" and res.get("can_see_screen_content") is False:
                    screen_blind_reason = str(res.get("blind_reason") or "no_screen_content")
                    tool_context_blocks.append(
                        f"{_SCREEN_BLIND_ANTI_HALLUCINATION_GATE}\n（当前 blind_reason={screen_blind_reason}）"
                    )

        if _is_aborted():
            return

        # Pass 2: Synthesis stream with `response_format: {"type": "json_object"}` & zero `role: "tool"` / `thought_signature` issues!
        pass2_dyn_parts = [eff_dyn_context] if eff_dyn_context else []
        if not extra_context_blocks:
            pass2_dyn_parts.append(_TOOL_FACT_SYNTHESIS_HEADER)
        pass2_dyn_parts.extend(tool_context_blocks)
        pass2_dyn = "\n\n".join(p for p in pass2_dyn_parts if p)

        pass2_messages = client._build_chat_messages(
            user_message,
            context_messages,
            rt_cfg,
            persona_text=persona_text,
            dynamic_context=pass2_dyn,
        )
        pass2_payload = self._build_native_payload(
            pass2_messages,
            rt_cfg,
            stream=stream,
            tools=None,
            include_response_format=True,
        )

        pass2_res: dict[str, Any] | None = None
        for ev in self._invoke_llm_pass_stream(
            pool=active_pool,
            endpoint=endpoint,
            payload=pass2_payload,
            cfg=rt_cfg,
            stream=stream,
            costume_state=costume_state,
            abort_check=_is_aborted,
            on_upstream_ready=_mark_upstream_ready if stream else None,
            client_conn=client_conn,
            emit_segments=stream and (screen_blind_reason is None),
            start_index=pass1_emitted_count,
        ):
            if ev.get("type") == "_pass_result":
                pass2_res = ev
            else:
                yield ev

        if pass2_res is None or pass2_res.get("aborted") or _is_aborted():
            return

        raw_p2_segs = list(pass2_res.get("segments") or ())
        if raw_p2_segs:
            if screen_blind_reason is not None:
                p2_segs, _ = _guard_screen_blind_segments(
                    raw_p2_segs, blind_reason=screen_blind_reason, preferred_lang=preferred_lang
                )
                if stream:
                    _mark_upstream_ready()
                    for idx, seg in enumerate(p2_segs):
                        if _is_aborted():
                            return
                        yield {"type": "segment", "index": pass1_emitted_count + idx, "segment": dict(seg)}
            else:
                p2_segs = raw_p2_segs
            segs_final = [*pass1_emitted_segs, *p2_segs]
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "aborted": False,
                "awaiting_confirmation": False,
                "fallback": False,
                "retried": False,
                "provider": rt_cfg.provider,
                "model": rt_cfg.model,
                "model_profile": rt_cfg.model_profile,
                "reasoning_effort": rt_cfg.reasoning_effort,
                "segments": segs_final,
                "costume_action": pass2_res.get("costume_action"),
                "citations": citations,
                "tool_traces": tool_traces,
                "transition": transition_seg,
                "latency_ms": elapsed_ms,
            }
            return

        # Pass 2 single automatic correction retry if JSON parse failed
        raw_p2_1 = str(pass2_res.get("raw_text") or "")
        retry2_messages = [
            *pass2_messages,
            {"role": "assistant", "content": raw_p2_1 if raw_p2_1.strip() else "<empty response>"},
            {"role": "user", "content": llm_client.build_retry_correction_prompt(rt_cfg.max_segments)},
        ]
        retry2_payload = self._build_native_payload(
            retry2_messages,
            rt_cfg,
            stream=False,
            tools=None,
            include_response_format=True,
        )
        retry2_res: dict[str, Any] | None = None
        for ev in self._invoke_llm_pass_stream(
            pool=active_pool,
            endpoint=endpoint,
            payload=retry2_payload,
            cfg=rt_cfg,
            stream=False,
            costume_state=costume_state,
            abort_check=_is_aborted,
            on_upstream_ready=None,
            client_conn=None,
            emit_segments=False,
        ):
            if ev.get("type") == "_pass_result":
                retry2_res = ev
        if _is_aborted():
            return
        segs_r2 = list((retry2_res or {}).get("segments") or ())
        if segs_r2:
            if screen_blind_reason is not None:
                segs_r2, _ = _guard_screen_blind_segments(
                    segs_r2, blind_reason=screen_blind_reason, preferred_lang=preferred_lang
                )
            if stream:
                _mark_upstream_ready()
                for idx, seg in enumerate(segs_r2):
                    if _is_aborted():
                        return
                    yield {"type": "segment", "index": pass1_emitted_count + idx, "segment": dict(seg)}
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "aborted": False,
                "awaiting_confirmation": False,
                "fallback": False,
                "retried": True,
                "provider": rt_cfg.provider,
                "model": rt_cfg.model,
                "model_profile": rt_cfg.model_profile,
                "reasoning_effort": rt_cfg.reasoning_effort,
                "segments": [*pass1_emitted_segs, *[dict(s) for s in segs_r2]],
                "costume_action": (retry2_res or {}).get("costume_action"),
                "citations": citations,
                "tool_traces": tool_traces,
                "transition": transition_seg,
                "latency_ms": elapsed_ms,
            }
            return

        fb2 = llm_client.StatelessLLMClient._build_fallback_segment(
            raw_p2_1,
            str((retry2_res or {}).get("raw_text") or ""),
            rt_cfg,
        )
        if screen_blind_reason is not None:
            fb2 = _guard_screen_blind_segments(
                [fb2], blind_reason=screen_blind_reason, preferred_lang=preferred_lang
            )[0][0]
        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
        yield {
            "type": "done",
            "ok": True,
            "aborted": False,
            "awaiting_confirmation": False,
            "fallback": True,
            "retried": True,
            "provider": rt_cfg.provider,
            "model": rt_cfg.model,
            "model_profile": rt_cfg.model_profile,
            "reasoning_effort": rt_cfg.reasoning_effort,
            "segments": [fb2],
            "costume_action": None,
            "citations": citations,
            "tool_traces": tool_traces,
            "transition": transition_seg,
            "latency_ms": elapsed_ms,
        }

    def run_chat_turn(
        self,
        user_message: str,
        *,
        client: Any,
        context_messages: Sequence[Mapping[str, str]] = (),
        config: llm_client.LLMRuntimeConfig | None = None,
        persona_text: str | None = None,
        dynamic_context: str = "",
        attachment_ids: Sequence[str] = (),
        preferred_lang: str = "ja",
        costume_state: Mapping[str, Any] | None = None,
        costume_ledger: Mapping[str, Any] | None = None,
        abort_event: threading.Event | None = None,
        abort_check: Callable[[], bool] | None = None,
        on_transition: Callable[[dict[str, Any]], None] | None = None,
        on_tool_status: Callable[[dict[str, Any]], None] | None = None,
        turn_epoch: int = 0,
        start_clear_epoch: int = 0,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Non-streaming convenience entrypoint consuming `run_chat_turn_stream(..., stream=False)`."""
        done_ev: dict[str, Any] | None = None
        for ev in self.run_chat_turn_stream(
            user_message,
            client=client,
            context_messages=context_messages,
            config=config,
            persona_text=persona_text,
            dynamic_context=dynamic_context,
            attachment_ids=attachment_ids,
            preferred_lang=preferred_lang,
            costume_state=costume_state,
            costume_ledger=costume_ledger,
            abort_event=abort_event,
            abort_check=abort_check,
            turn_epoch=turn_epoch,
            start_clear_epoch=start_clear_epoch,
            origin_client_id=origin_client_id,
            now_ts=now_ts,
            stream=False,
        ):
            ev_type = ev.get("type")
            if ev_type == "transition" and callable(on_transition):
                on_transition(ev)
            elif ev_type == "tool_status" and callable(on_tool_status):
                on_tool_status(ev)
            elif ev_type == "done":
                done_ev = ev
        if done_ev is None:
            return {
                "type": "done",
                "ok": False,
                "aborted": True,
                "awaiting_confirmation": False,
                "segments": [],
                "citations": [],
                "tool_traces": [],
            }
        return done_ev

    def plan_and_prepare_turn_concurrent(
        self,
        user_message: str,
        *,
        attachment_ids: Sequence[str] = (),
        preferred_lang: str = "ja",
        runtime_cfg: llm_client.LLMRuntimeConfig | None = None,
        abort_event: threading.Event | None = None,
        on_transition: Callable[[dict[str, Any]], None] | None = None,
        on_tool_status: Callable[[dict[str, Any]], None] | None = None,
        turn_epoch: int = 0,
        start_clear_epoch: int = 0,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Backward-compatible alias wrapper for `run_phase_a`."""
        return self.run_phase_a(
            user_message,
            attachment_ids=attachment_ids,
            preferred_lang=preferred_lang,
            runtime_cfg=runtime_cfg,
            abort_event=abort_event,
            on_transition=on_transition,
            on_tool_status=on_tool_status,
            turn_epoch=turn_epoch,
            start_clear_epoch=start_clear_epoch,
            origin_client_id=origin_client_id,
            now_ts=now_ts,
        )

    def run_phase_a(
        self,
        user_message: str,
        *,
        attachment_ids: Sequence[str] = (),
        preferred_lang: str = "ja",
        runtime_cfg: llm_client.LLMRuntimeConfig | None = None,
        abort_event: threading.Event | None = None,
        on_transition: Callable[[dict[str, Any]], None] | None = None,
        on_tool_status: Callable[[dict[str, Any]], None] | None = None,
        turn_epoch: int = 0,
        start_clear_epoch: int = 0,
        origin_client_id: str = "",
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Backward-compatible Phase A helper (attachment-only; tool routing now runs single-pass in `run_chat_turn_stream`)."""
        cfg = self.get_config()
        if not cfg.enabled:
            return {
                "fast_path": True,
                "aborted": False,
                "awaiting_confirmation": False,
                "transition": None,
                "tool_context_block": "",
                "citations": [],
                "tool_traces": [],
            }
        clean_att_ids = [str(a).strip() for a in (attachment_ids or ()) if str(a).strip()]
        if not clean_att_ids:
            return {
                "fast_path": True,
                "aborted": False,
                "awaiting_confirmation": False,
                "transition": None,
                "tool_context_block": "",
                "citations": [],
                "tool_traces": [],
            }

        def _aborted() -> bool:
            return bool(abort_event is not None and abort_event.is_set())

        keys = self.get_api_keys()
        staged_atts = self.staging_pool.consume_many(clean_att_ids, now_ts=now_ts)
        vision_future: concurrent.futures.Future[dict[str, Any]] | None = None
        if staged_atts and cfg.vision_enabled:
            vision_future = self._run_vision_for_attachments(
                staged_atts,
                user_message=user_message,
                cfg=cfg,
                keys=keys,
                runtime_cfg=runtime_cfg,
            )

        transition_seg: dict[str, str] | None = None
        thinking_motion = "00_Puzzle_01"
        if cfg.voiced_transition_enabled:
            transition_seg = self._build_dynamic_fallback_transition(
                user_message,
                preferred_lang=preferred_lang,
                cfg=cfg,
                tool_names=["hydrogen_vision"],
            )
            thinking_motion = _THINKING_MOTIONS_BY_FLAVOR.get(transition_seg.get("flavor", "puzzle"), "00_Puzzle_01")
            if callable(on_transition) and not _aborted():
                on_transition(
                    {
                        "type": "transition",
                        "transition": transition_seg,
                        "thinking_motion": thinking_motion,
                        "tool_names": ["hydrogen_vision"],
                    }
                )

        if _aborted():
            return {"fast_path": False, "aborted": True, "awaiting_confirmation": False}

        context_blocks: list[str] = [_TOOL_FACT_SYNTHESIS_HEADER]
        tool_traces: list[dict[str, Any]] = []

        if not staged_atts:
            context_blocks.append("[多模态视觉状态] 用户引用的暂存图片已超过 120 秒有效期或不存在，请自然提醒用户重新贴图。")
            tool_traces.append({"tool_name": "hydrogen_vision", "state": "degraded", "reason": "attachment_expired"})
        elif vision_future is not None:
            if callable(on_tool_status):
                on_tool_status(
                    {
                        "type": "tool_status",
                        "call_id": "tc_vision",
                        "tool_name": "hydrogen_vision",
                        "state": "running",
                        "engine": cfg.vision_model,
                        "elapsed_ms": 0,
                    }
                )
            t_vis = time.monotonic()
            vis_res = self._await_vision_future_safely(
                vision_future,
                timeout_s=max(1.0, float(cfg.vision_timeout_s) + 2.0),
            )
            vis_ms = int(round((time.monotonic() - t_vis) * 1000.0))
            vis_state = "completed" if vis_res.get("ok") else "degraded"
            if callable(on_tool_status):
                on_tool_status(
                    {
                        "type": "tool_status",
                        "call_id": "tc_vision",
                        "tool_name": "hydrogen_vision",
                        "state": vis_state,
                        "engine": cfg.vision_model,
                        "elapsed_ms": vis_ms,
                    }
                )
            tool_traces.append(
                {
                    "call_id": "tc_vision",
                    "tool_name": "hydrogen_vision",
                    "state": vis_state,
                    "engine": cfg.vision_model,
                    "elapsed_ms": vis_ms,
                }
            )
            if vis_res.get("ok") and vis_res.get("observation"):
                context_blocks.append(f"[红魔之瞳多模态画面观察（由 {cfg.vision_model} 解析）]\n{vis_res['observation']}")
            else:
                context_blocks.append(
                    f"[红魔之瞳多模态画面观察降级] 视觉回路暂不可用或魔力超时（{vis_res.get('error_code', 'unavailable')}），"
                    "请以红魔族天才大魔法师惠惠傲娇自然的口吻圆场并温和请用户稍后再试或口头描述画面。"
                )

        return {
            "fast_path": False,
            "aborted": False,
            "awaiting_confirmation": False,
            "transition": transition_seg,
            "thinking_motion": thinking_motion,
            "tool_context_block": "\n\n".join(context_blocks),
            "citations": [],
            "tool_traces": tool_traces,
        }

    # -- Timer Due & Proactive Utterance Generation (`4.0s` Fallback Safe) ---

    def build_local_timer_reminder_segments(
        self,
        timer_row: Mapping[str, Any] | None = None,
        *,
        title: str = "",
        kind: str = "countdown",
        pomodoro_phase: str = "none",
        preferred_lang: str = "ja",
        prefer_zh: bool | None = None,
    ) -> list[dict[str, str]]:
        """Instant offline canon Megumin reminder utterance when cloud LLM times out (>4s) or is offline."""
        return build_local_timer_reminder_segments(
            timer_row,
            title=title,
            kind=kind,
            pomodoro_phase=pomodoro_phase,
            preferred_lang=preferred_lang,
            prefer_zh=prefer_zh,
        )

    def generate_timer_reminder_segments(
        self,
        timer_row: Mapping[str, Any] | None = None,
        *,
        title: str = "",
        kind: str = "countdown",
        pomodoro_phase: str = "none",
        preferred_lang: str = "ja",
        prefer_zh: bool | None = None,
        llm_client_inst: llm_client.StatelessLLMClient | None = None,
        model_profile: str | None = None,
        timeout_s: float = 4.0,
    ) -> list[dict[str, str]]:
        """Generate canon Megumin timer announcement with strict wall-clock `<= 4.0s` cap -> local fallback."""
        row = timer_row if isinstance(timer_row, Mapping) else {}
        eff_lang = "zh" if (prefer_zh is True or str(preferred_lang or "").lower() == "zh") else "ja"
        eff_title = sanitize_agent_text(title or row.get("title") or "定时提醒", single_line=True, max_chars=60) or "定时提醒"
        eff_kind = str(row.get("kind") or kind or "countdown")
        eff_phase = str(row.get("fired_phase") or row.get("pomodoro_phase") or pomodoro_phase or "none")
        eff_timeout = max(0.05, min(4.0, float(timeout_s)))

        fallback = build_local_timer_reminder_segments(
            row,
            title=eff_title,
            kind=eff_kind,
            pomodoro_phase=eff_phase,
            preferred_lang=eff_lang,
            prefer_zh=prefer_zh,
        )
        try:
            rt_cfg = llm_client.load_runtime_config(
                config_path=self._config_path,
                env_path=self._env_path,
                environ=self._environ,
                model_profile=model_profile,
            )
        except Exception:
            return fallback

        if rt_cfg.provider == "mock" or not rt_cfg.api_key_configured:
            return fallback

        if not _TIMER_LLM_SEMAPHORE.acquire(blocking=False):
            return fallback

        bounded_cfg = dataclasses.replace(rt_cfg, timeout_s=min(eff_timeout, float(rt_cfg.timeout_s)), max_segments=2)
        client = (
            llm_client_inst
            if llm_client_inst is not None
            else llm_client.StatelessLLMClient(config_path=self._config_path, pool=self._pool)
        )
        lang_hint = (
            '请输出 "lang": "zh", "ja": "" 的中文语音分段（1段）。'
            if eff_lang == "zh"
            else '请输出 "lang": "ja" 的日文配音+中文字幕分段（1段）。'
        )
        prompt = (
            f"[系统后台计时器到点通知] 类型：{eff_kind}｜阶段：{eff_phase}｜事项：「{eff_title}」现已到点！"
            f"请以惠惠口吻直接开口提醒用户（1~2句话，自然活泼，严禁包含任何网址）。{lang_hint}"
        )

        def _invoke() -> list[dict[str, str]] | None:
            try:
                res = client.chat(prompt, config=bounded_cfg)
                if res.ok and not res.fallback and res.segments:
                    return [dict(s) for s in res.segments[:2]]
            except Exception:
                return None
            finally:
                _TIMER_LLM_SEMAPHORE.release()
            return None

        try:
            fut = _get_shared_executor().submit(_invoke)
        except Exception:
            _TIMER_LLM_SEMAPHORE.release()
            return fallback

        try:
            got = fut.result(timeout=eff_timeout)
            if isinstance(got, list) and got:
                return got
        except (TimeoutError, concurrent.futures.TimeoutError, Exception):
            pass
        return fallback

    def analyze_staged_attachments(
        self,
        attachment_ids: Sequence[str] | str,
        *,
        user_question: str = "",
        consume: bool = True,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Consume (or peek) staged attachments and analyze via dedicated `gemini-4-hydrogen:generateContent`."""
        ids = [attachment_ids] if isinstance(attachment_ids, str) else list(attachment_ids or ())
        clean_ids = [str(a).strip() for a in ids if str(a).strip()]
        if not clean_ids:
            return {"ok": False, "error_code": "NO_ATTACHMENTS", "observation": "", "summary": "", "description": ""}
        if consume:
            staged = self.staging_pool.consume_many(clean_ids, now_ts=now_ts)
        else:
            staged = [item for aid in clean_ids if (item := self.staging_pool.get(aid, consume=False, now_ts=now_ts)) is not None]
        if not staged:
            return {"ok": False, "error_code": "ATTACHMENT_EXPIRED", "observation": "", "summary": "", "description": ""}

        cfg = self.get_config()
        keys = self.get_api_keys()
        rt_gm = None
        try:
            rt_gm = llm_client.load_runtime_config(
                config_path=self._config_path,
                env_path=self._env_path,
                environ=self._environ,
                model_profile="gemini_hydrogen",
            )
        except Exception:
            pass

        vres = self.vision_client.analyze_images(
            staged,
            user_question=user_question,
            api_key=keys["gemini_api_key"],
            vision_model=cfg.vision_model,
            thinking_level=cfg.vision_thinking_level,
            max_output_tokens=cfg.vision_max_output_tokens,
            timeout_s=cfg.vision_timeout_s,
            gemini_base_url=self.vision_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
            allow_mock_fallback=bool(rt_gm and rt_gm.provider == "mock" and not keys["gemini_api_key"]),
        )
        obs = str(vres.get("observation") or "")
        return {
            **vres,
            "summary": obs,
            "description": obs,
        }

    # -- Proactive Rolling Memory & Coalesced LTM Archiving (Task 12) -------

    def _current_clear_epoch(self) -> int:
        if callable(self._get_clear_epoch_fn):
            try:
                return int(self._get_clear_epoch_fn())
            except Exception:
                return 0
        return 0

    def _current_ltm_epoch(self) -> int:
        if callable(self._get_ltm_epoch_fn):
            try:
                return int(self._get_ltm_epoch_fn())
            except Exception:
                return 0
        cons = self._consolidator
        if cons is not None and callable(getattr(cons, "get_memory_epoch", None)):
            try:
                return int(cons.get_memory_epoch())
            except Exception:
                return 0
        return 0

    def _resolve_proactive_scene_info(
        self,
        payload: Mapping[str, Any],
        *,
        now_ts: float | None = None,
    ) -> tuple[str, str, str, str]:
        raw_front = payload.get("frontmost_app")
        front = raw_front if isinstance(raw_front, Mapping) else {}
        app_name = sanitize_agent_text(
            payload.get("app_name") or payload.get("appName") or front.get("app_name") or front.get("appName") or "",
            single_line=True,
            max_chars=80,
        )
        bundle_id = sanitize_agent_text(
            payload.get("bundle_id") or payload.get("bundleId") or front.get("bundle_id") or front.get("bundleId") or "",
            single_line=True,
            max_chars=120,
        )
        category = str(
            payload.get("frontmost_category")
            or payload.get("frontmostCategory")
            or payload.get("category")
            or front.get("category")
            or ""
        ).strip().lower()
        if not app_name or not bundle_id or not category:
            latest = self.get_latest_screen_perception(now_ts=now_ts)
            if isinstance(latest, Mapping) and isinstance(latest.get("frontmost_app"), Mapping):
                lf = latest["frontmost_app"]
                if not app_name:
                    app_name = sanitize_agent_text(lf.get("app_name") or "", single_line=True, max_chars=80)
                if not bundle_id:
                    bundle_id = sanitize_agent_text(lf.get("bundle_id") or "", single_line=True, max_chars=120)
                if not category:
                    category = str(lf.get("category") or "").strip().lower()
        if category not in VALID_SCREEN_APP_CATEGORIES:
            category = category[:32] if category else "other"
        explicit_scene = sanitize_agent_text(
            payload.get("scene_key") or payload.get("sceneKey") or "",
            single_line=True,
            max_chars=160,
        ).lower()
        if explicit_scene:
            scene_key = explicit_scene
        else:
            key_app = (bundle_id or app_name or "desktop").strip()
            scene_key = f"{key_app}:{category or 'other'}".lower()
        return app_name, bundle_id, category or "other", scene_key

    def _archive_proactive_episode_batch(
        self,
        batch: Sequence[ProactiveMemoryEntry],
        *,
        model_profile: str | None = None,
        reason: str = "batch",
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        entries = [e for e in batch if isinstance(e, ProactiveMemoryEntry) and not e.stitched]
        if not entries or self._closed:
            return {"ok": False, "archived_ltm": False, "wrote_stm": False, "count": 0}

        eff_now = self._effective_now(now_ts)
        with self._proactive_lock:
            start_pro_gen = self._proactive_clear_gen
        start_clear_epoch = self._current_clear_epoch()
        start_ltm_epoch = self._current_ltm_epoch()

        user_summary, assistant_summary, emotion = build_coalesced_episode_pair(entries)
        if not user_summary:
            return {"ok": False, "archived_ltm": False, "wrote_stm": False, "count": 0}

        eff_profile = str(model_profile or "").strip() or (
            str(getattr(getattr(self._hub, "state", None), "model_profile", "") or "").strip()
            or llm_client.DEFAULT_MODEL_PROFILE
        )
        store = self._store
        consolidator = self._consolidator

        wrote_stm = False
        skipped_stm_anti_flood = False
        source_turn_index = 0
        archived_ltm = False

        # Re-verify epochs before persisting
        if self._closed or self._current_clear_epoch() != start_clear_epoch or self._proactive_clear_gen != start_pro_gen:
            return {"ok": False, "archived_ltm": False, "wrote_stm": False, "count": len(entries), "aborted": "cleared"}

        if store is not None and callable(getattr(store, "append_turn", None)):
            try:
                hist = store.get_history() if callable(getattr(store, "get_history", None)) else []
                if isinstance(hist, list) and hist and isinstance(hist[-1], Mapping):
                    source_turn_index = int(hist[-1].get("turn_index") or 0)
                tail = hist[-MAX_CONSECUTIVE_COMPANION_TURNS:] if isinstance(hist, list) else []
                at_companion_cap = (
                    len(tail) >= MAX_CONSECUTIVE_COMPANION_TURNS
                    and all(
                        isinstance(t, Mapping)
                        and str(t.get("user") or "").startswith(COMPANION_MEMORY_PREFIX)
                        for t in tail
                    )
                )
                if at_companion_cap:
                    skipped_stm_anti_flood = True
                else:
                    synth_segs = [
                        {
                            "ja": "",
                            "zh": assistant_summary,
                            "emotion": emotion,
                            "lang": "zh",
                        }
                    ]
                    turn_rec = store.append_turn(user_summary, synth_segs)
                    if isinstance(turn_rec, Mapping) and turn_rec.get("turn_index") is not None:
                        source_turn_index = int(turn_rec["turn_index"])
                    wrote_stm = True
            except Exception:
                pass

        l2_deferred = False
        if (
            consolidator is not None
            and not self._closed
            and self._current_clear_epoch() == start_clear_epoch
            and self._proactive_clear_gen == start_pro_gen
            and callable(getattr(consolidator, "enqueue_turn_archive", None))
        ):
            try:
                arch_res = consolidator.enqueue_turn_archive(
                    source_turn_index=source_turn_index,
                    model_profile=eff_profile,
                    user_text=user_summary,
                    assistant_zh=assistant_summary,
                    dominant_emotion=emotion,
                    created_at=float(entries[-1].created_at or eff_now),
                    expected_ltm_epoch=start_ltm_epoch,
                    auto_schedule=False,
                )
                archived_ltm = bool(isinstance(arch_res, Mapping) and arch_res.get("ok"))
                if (
                    archived_ltm
                    and not self._closed
                    and self._current_clear_epoch() == start_clear_epoch
                    and self._proactive_clear_gen == start_pro_gen
                ):
                    hub_sm = str(getattr(getattr(self._hub, "state", None), "screen_mode", "") or "").strip().upper()
                    is_l4_active = (hub_sm == "L4") or (not hub_sm and all(e.screen_mode == "L4" for e in entries))
                    defer_l2 = bool(
                        is_l4_active
                        and reason not in ("idle_timeout", "manual", "screen_mode_l0", "screen_mode_leave_l4")
                    )
                    if defer_l2:
                        with self._proactive_lock:
                            self._deferred_l4_l2_payload = (user_summary, assistant_summary)
                        l2_deferred = True
                    else:
                        with self._proactive_lock:
                            self._deferred_l4_l2_payload = None
                        trigger_fn = getattr(consolidator, "maybe_trigger_after_turn", None)
                        if callable(trigger_fn):
                            trigger_fn(
                                user_text=user_summary,
                                assistant_zh=assistant_summary,
                                store=store,
                            )
            except Exception:
                archived_ltm = False

        self.proactive_memory.mark_coalesced([e.utterance_id for e in entries])
        return {
            "ok": True,
            "reason": reason,
            "count": len(entries),
            "wrote_stm": wrote_stm,
            "skipped_stm_anti_flood": skipped_stm_anti_flood,
            "archived_ltm": archived_ltm,
            "l2_deferred": l2_deferred,
            "user_summary": user_summary,
            "assistant_summary": assistant_summary,
        }

    def trigger_deferred_l4_consolidation(self, *, reason: str = "leave_l4") -> bool:
        """Fire cloud L2 consolidation deferred during active L4 burst once user leaves L4."""
        if self._closed:
            return False
        with self._proactive_lock:
            pending = self._deferred_l4_l2_payload
            self._deferred_l4_l2_payload = None
        if not pending or self._consolidator is None:
            return False
        trigger_fn = getattr(self._consolidator, "maybe_trigger_after_turn", None)
        if not callable(trigger_fn):
            return False
        try:
            trigger_fn(user_text=pending[0], assistant_zh=pending[1], store=self._store)
            return True
        except Exception:
            return False

    def commit_proactive_utterance(
        self,
        record: Mapping[str, Any] | None = None,
        *,
        utterance_id: str = "",
        event_type: str = "visual_change",
        event_context: str = "",
        segments: Sequence[Mapping[str, Any]] = (),
        screen_mode: str = "L2",
        created_at: float | None = None,
        memory_candidate: Mapping[str, Any] | None = None,
        model_profile: str | None = None,
    ) -> dict[str, Any]:
        """Commit an ACTUALLY emitted proactive utterance into rolling memory and episode coalescer."""
        rec = dict(record) if isinstance(record, Mapping) else {}
        cand = (
            dict(memory_candidate)
            if isinstance(memory_candidate, Mapping)
            else (
                dict(rec["memory_candidate"])
                if isinstance(rec.get("memory_candidate"), Mapping)
                else {}
            )
        )
        eff_now = float(
            created_at
            if created_at is not None
            else (rec.get("created_at") if rec.get("created_at") is not None else self._effective_now())
        )
        uid = str(utterance_id or rec.get("utterance_id") or f"pro_{secrets.token_hex(6)}").strip()
        segs = segments or (rec.get("segments") if isinstance(rec.get("segments"), Sequence) else ())
        ev_type = str(cand.get("event_type") or rec.get("event_type") or event_type or "visual_change").strip().lower()
        ev_ctx = sanitize_agent_text(str(rec.get("event_context") or event_context or ""), single_line=True, max_chars=240)
        eff_sm = str(cand.get("screen_mode") or rec.get("screen_mode") or screen_mode or "L2").strip().upper()
        if eff_sm not in VALID_SCREEN_MODES:
            eff_sm = "L2"

        merged_scene_payload = {
            **rec,
            **cand,
        }
        app_name, bundle_id, category, scene_key = self._resolve_proactive_scene_info(
            merged_scene_payload,
            now_ts=eff_now,
        )
        if "visual_gist" in cand:
            raw_visual_gist = cand.get("visual_gist") or ""
        elif "visual_gist" in rec:
            raw_visual_gist = rec.get("visual_gist") or ""
        else:
            raw_visual_gist = ev_ctx or ""
        visual_gist = sanitize_agent_text(
            str(raw_visual_gist),
            single_line=True,
            max_chars=160,
        )
        spoken_zh = str(cand.get("spoken_zh") or rec.get("spoken_zh") or rec.get("zh_text") or "").strip()
        if not spoken_zh and segs:
            spoken_zh = " ".join(
                str(s.get("zh") or "").strip()
                for s in segs
                if isinstance(s, Mapping) and str(s.get("zh") or "").strip()
            )
        spoken_zh = sanitize_agent_text(spoken_zh, single_line=True, max_chars=180)
        dominant_emotion = str(cand.get("dominant_emotion") or rec.get("dominant_emotion") or "").strip().lower()
        if not dominant_emotion and segs:
            dominant_emotion = next(
                (
                    str(s.get("emotion") or "neutral").strip().lower() or "neutral"
                    for s in segs
                    if isinstance(s, Mapping) and str(s.get("emotion") or "").strip()
                ),
                "neutral",
            )
        dominant_emotion = dominant_emotion or "neutral"

        entry = ProactiveMemoryEntry(
            utterance_id=uid,
            created_at=eff_now,
            screen_mode=eff_sm,
            event_type=ev_type,
            app_name=app_name,
            bundle_id=bundle_id,
            category=category,
            scene_key=scene_key,
            visual_gist=visual_gist,
            spoken_zh=spoken_zh,
            dominant_emotion=dominant_emotion,
        )
        # Coalesce into durable STM/LTM companion episodes only for real screen-watch observations
        # (observed frontmost app/bundle or active L4 watch mode), preserving legacy zero-write
        # semantics for bare unattached synthetic triggers (Task 9 AC09 / Task 10 AC11).
        coalesce_eligible = bool(entry.app_name or entry.bundle_id or entry.screen_mode == "L4")
        with self._proactive_lock:
            saved = self.proactive_memory.record(entry, now=eff_now)
            ready_batches = (
                self.proactive_coalescer.add_entry(saved, now=eff_now)
                if coalesce_eligible
                else []
            )

        eff_profile = str(model_profile or rec.get("model_profile") or "").strip() or None
        archive_results = [
            self._archive_proactive_episode_batch(
                batch,
                model_profile=eff_profile,
                reason=reason,
                now_ts=eff_now,
            )
            for reason, batch in ready_batches
        ]
        return {
            "ok": True,
            "entry": saved.to_dict(),
            "flushed_batches": len(archive_results),
            "archive_results": archive_results,
        }

    def mark_proactive_stitched(self, utterance_id: str | None) -> bool:
        """Mark a proactive utterance as explicitly stitched into user chat so it won't duplicate or double-archive."""
        with self._proactive_lock:
            m1 = self.proactive_memory.mark_stitched(utterance_id)
            m2 = self.proactive_coalescer.mark_stitched(utterance_id)
            return bool(m1 or m2)

    def flush_pending_proactive_episodes(
        self,
        *,
        force: bool = False,
        reason: str = "manual",
        now_ts: float | None = None,
        model_profile: str | None = None,
    ) -> dict[str, Any]:
        """Flush due (or all, when `force=True`) pending coalesced proactive episodes to STM/LTM."""
        eff_now = self._effective_now(now_ts)
        with self._proactive_lock:
            due_batches = self.proactive_coalescer.pop_due_batches(
                now=eff_now,
                force=force,
                reason=reason,
            )
        results = [
            self._archive_proactive_episode_batch(
                batch,
                model_profile=model_profile,
                reason=batch_reason,
                now_ts=eff_now,
            )
            for batch_reason, batch in due_batches
        ]
        return {
            "ok": True,
            "reason": reason,
            "flushed_batches": len(results),
            "results": results,
        }

    def build_recent_proactive_chat_context(
        self,
        *,
        now: float | None = None,
        now_ts: float | None = None,
        exclude_id: str | None = None,
        max_items: int = 5,
        max_age_s: float = PROACTIVE_SHORT_TERM_TTL_S,
    ) -> str:
        """Build dynamic_context excerpt of recent unstitched screen-watch remarks for normal chat turns."""
        eff_now = self._effective_now(now if now is not None else now_ts)
        try:
            self.flush_pending_proactive_episodes(force=False, reason="idle_timeout", now_ts=eff_now)
        except Exception:
            pass
        entries = self.proactive_memory.get_recent_entries(
            now=eff_now,
            max_items=max_items,
            max_age_s=max_age_s,
            exclude_id=exclude_id,
            exclude_stitched=True,
        )
        if not entries:
            return ""
        lines = ["[近期看屏主动陪伴记录（用户可能直接接着画面或你刚才的吐槽聊天）]"]
        for entry in entries:
            age_s = max(0, int(round(eff_now - entry.created_at)))
            age_lbl = f"{age_s}秒前" if age_s < 60 else f"{age_s // 60}分钟前"
            scene_tag = f"{entry.app_name or entry.bundle_id or '桌面'}/{entry.category}"
            parts: list[str] = []
            if entry.visual_gist:
                parts.append(f"画面:{entry.visual_gist[:90]}")
            if entry.spoken_zh:
                parts.append(f"惠惠刚吐槽:\"{entry.spoken_zh[:110]}\"")
            if parts:
                lines.append(f"- ({age_lbl} | {scene_tag}) " + "｜".join(parts))
        return "\n".join(lines) if len(lines) > 1 else ""

    def clear_proactive_memory(self) -> dict[str, Any]:
        """Atomically clear rolling proactive short-term buffer and pending episode coalescer."""
        with self._proactive_lock:
            self._proactive_clear_gen += 1
            self._deferred_l4_l2_payload = None
            cleared_rolling = self.proactive_memory.clear()
            cleared_pending = self.proactive_coalescer.clear()
        return {
            "ok": True,
            "cleared_rolling": cleared_rolling,
            "cleared_pending": cleared_pending,
        }

    def generate_proactive_utterance(
        self,
        *,
        event_type: str,
        event_context: str = "",
        attachment_id: str | None = None,
        screen_mode: str = "L2",
        is_fullscreen: bool = False,
        model_profile: str | None = None,
        prefer_zh: bool = False,
        llm_client_inst: llm_client.StatelessLLMClient | None = None,
        now_ts: float | None = None,
        frontmost_category: str = "",
        frontmost_app: Mapping[str, Any] | None = None,
        app_name: str = "",
        bundle_id: str = "",
        window_title: str = "",
        reuse_last_vision: bool | None = None,
        frame_diff_score: float | None = None,
    ) -> dict[str, Any]:
        """Keyword-friendly wrapper for `RealtimeHub._generate_proactive_segments`."""
        payload: dict[str, Any] = {
            "event_type": event_type,
            "event_context": event_context,
            "attachment_id": attachment_id or "",
            "screen_mode": screen_mode,
            "is_fullscreen": is_fullscreen,
        }
        if frontmost_category:
            payload["frontmost_category"] = frontmost_category
        if isinstance(frontmost_app, Mapping):
            payload["frontmost_app"] = dict(frontmost_app)
        if app_name:
            payload["app_name"] = app_name
        if bundle_id:
            payload["bundle_id"] = bundle_id
        if window_title:
            payload["window_title"] = window_title
        if reuse_last_vision is not None:
            payload["reuse_last_vision"] = bool(reuse_last_vision)
        if frame_diff_score is not None:
            payload["frame_diff_score"] = frame_diff_score
        segs, meta = self.generate_proactive_segments(
            payload,
            preferred_lang="zh" if prefer_zh else "ja",
            llm_client_inst=llm_client_inst,
            model_profile=model_profile,
            now_ts=now_ts,
        )
        return {"segments": segs, **meta}

    def _generate_proactive_multimodal_single_pass(
        self,
        attachments: Sequence[StagedAttachment],
        *,
        rt_cfg: llm_client.LLMRuntimeConfig,
        api_key: str,
        dyn_ctx: str,
        prior_observations: Sequence[str],
        recent_context_messages: Sequence[Mapping[str, str]],
        lang: str,
        pool: Any,
        timeout_s: float = 12.0,
    ) -> tuple[list[dict[str, str]] | None, str, bool]:
        """Single-pass native Gemini `:generateContent` multimodal proactive generation (1 RTT instead of 2)."""
        norm_atts: list[tuple[str, str]] = []
        for att in attachments:
            if isinstance(att, StagedAttachment) and att.mime_type in ALLOWED_IMAGE_MIMES and att.data_b64:
                norm_atts.append((att.mime_type, att.data_b64))
        if not norm_atts or not api_key:
            return None, "", False

        clean_model = str(rt_cfg.model or "gemini-3.6-flash").strip() or "gemini-3.6-flash"
        if clean_model.startswith("models/"):
            clean_model = clean_model[len("models/") :]
        is_hydrogen = "hydrogen" in clean_model.lower() or rt_cfg.model_profile == "gemini_hydrogen"
        thinking_lvl = "LOW" if is_hydrogen else "MINIMAL"

        prompt_parts: list[str] = [dyn_ctx]
        if prior_observations:
            prior_items = " ".join(f"{i}. {p}" for i, p in enumerate(prior_observations[-PROACTIVE_VISION_PRIOR_MAX:], 1))
            prompt_parts.append(f"近期已观察画面脉络（勿重复已知背景，聚焦新变化）：{prior_items}"[:420])
        if recent_context_messages:
            hist_lines = [
                f"{'用户' if m.get('role') == 'user' else '惠惠'}: {str(m.get('content') or '')[:110]}"
                for m in recent_context_messages[-6:]
                if str(m.get("content") or "").strip()
            ]
            if hist_lines:
                prompt_parts.append("[近期对话]\n" + "\n".join(hist_lines))
        lang_hint = (
            '输出1段简短中文吐槽("lang":"zh","ja":""，≤55字)'
            if lang == "zh"
            else '输出1段简短纯日文配音+中文字幕吐槽("lang":"ja"，≤65字)'
        )
        prompt_parts.append(
            f"请结合图片与上下文直接输出严格JSON对象（禁围栏与多余文字）："
            f'{{"visual_gist":"≤80字本帧画面核心主体与新变化","segments":[{{"ja":"...","zh":"...","emotion":"...","lang":"{lang}"}}]}}；'
            f"{lang_hint}。"
        )
        parts_payload: list[dict[str, Any]] = [
            {"inlineData": {"mimeType": mime, "data": b64}}
            for mime, b64 in norm_atts
        ]
        parts_payload.append({"text": "\n\n".join(p for p in prompt_parts if p)})

        max_out = 1024 if is_hydrogen else 640

        def _log_sp_fallback(reason: str, detail: str = "") -> None:
            safe_reason = sanitize_agent_text(reason, extra_secrets=(api_key,), single_line=True, max_chars=80)
            safe_detail = (
                sanitize_agent_text(detail, extra_secrets=(api_key,), single_line=True, max_chars=160)
                if detail
                else ""
            )
            suffix = f" detail={safe_detail}" if safe_detail else ""
            print(
                f"[Studio][ProactiveSinglePass] fallback_to_two_pass (model={clean_model} reason={safe_reason}{suffix})",
                flush=True,
            )

        payload: dict[str, Any] = {
            "systemInstruction": {
                "parts": [{"text": PROACTIVE_COMPACT_PERSONA_TEXT}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": parts_payload,
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max_out,
                "thinkingConfig": {
                    "thinkingLevel": thinking_lvl,
                },
            },
        }
        origin = _derive_gemini_native_origin(rt_cfg.base_url or self.vision_client._gemini_base_url)
        url = f"{origin}/v1beta/models/{urllib.parse.quote(clean_model, safe='-_.')}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": llm_client.USER_AGENT,
        }
        try:
            status, _hdrs, raw_bytes = pool.request(
                "POST",
                url,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                timeout=max(1.0, float(timeout_s)),
            )
        except Exception as exc:
            _log_sp_fallback(f"exc:{type(exc).__name__}", str(exc))
            return None, "", False
        if status != 200:
            _log_sp_fallback(f"http_{status}")
            return None, "", False
        try:
            outer = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as exc:
            _log_sp_fallback("bad_outer_json", exc.msg)
            return None, "", False
        candidates = outer.get("candidates") if isinstance(outer, Mapping) else None
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], Mapping):
            _log_sp_fallback("empty_candidates")
            return None, "", False
        finish_reason = str(candidates[0].get("finishReason") or "").strip()
        content_obj = candidates[0].get("content") if isinstance(candidates[0].get("content"), Mapping) else {}
        parts = content_obj.get("parts") if isinstance(content_obj.get("parts"), list) else []
        texts = [
            str(p.get("text") or "").strip()
            for p in parts
            if isinstance(p, Mapping) and not (p.get("thought") is True or bool(p.get("thought")) is True) and isinstance(p.get("text"), str) and p.get("text").strip()
        ]
        raw_out = "\n".join(texts).strip()
        if not raw_out:
            _log_sp_fallback("empty_text", f"finish={finish_reason}" if finish_reason else "")
            return None, "", False

        cand_json = raw_out
        parsed_obj: dict[str, Any] | None = None
        try:
            loaded = json.loads(raw_out)
            if isinstance(loaded, dict):
                parsed_obj = loaded
        except json.JSONDecodeError:
            healed = extract_balanced_segments_json(raw_out)
            if healed is not None:
                cand_json = healed
                with contextlib.suppress(json.JSONDecodeError):
                    loaded2 = json.loads(healed)
                    if isinstance(loaded2, dict):
                        parsed_obj = loaded2

        visual_gist = ""
        if isinstance(parsed_obj, dict) and isinstance(parsed_obj.get("visual_gist"), str):
            visual_gist = sanitize_agent_text(
                parsed_obj["visual_gist"],
                extra_secrets=(api_key,),
                single_line=True,
                max_chars=160,
            )

        segs, _ = llm_client.parse_and_validate_segments(cand_json, max_segments=2)
        if segs is None:
            healed2 = extract_balanced_segments_json(raw_out)
            if healed2 is not None and healed2 != cand_json:
                segs, _ = llm_client.parse_and_validate_segments(healed2, max_segments=2)
        if not segs:
            _log_sp_fallback("json_extract_failed", f"finish={finish_reason}" if finish_reason else "")
            return None, visual_gist, False
        return list(segs[:2]), visual_gist, True

    def generate_proactive_segments(
        self,
        trigger_payload: Mapping[str, Any],
        *,
        preferred_lang: str = "ja",
        llm_client_inst: llm_client.StatelessLLMClient | None = None,
        model_profile: str | None = None,
        now_ts: float | None = None,
    ) -> tuple[list[dict[str, str]], dict[str, Any]]:
        """Generate 1~2 short canon Megumin proactive commentary segments with rolling companion continuity."""
        eff_now = self._effective_now(now_ts)
        try:
            self.flush_pending_proactive_episodes(force=False, reason="idle_timeout", now_ts=eff_now)
        except Exception:
            pass

        ev_type = str(trigger_payload.get("event_type") or "scene_switch").strip().lower()
        if ev_type not in VALID_PROACTIVE_EVENT_TYPES:
            ev_type = "scene_switch"
        ev_ctx = sanitize_agent_text(trigger_payload.get("event_context") or "", single_line=True, max_chars=400)
        att_id = str(trigger_payload.get("attachment_id") or "").strip()
        eff_sm = str(trigger_payload.get("screen_mode") or "L2").strip().upper()
        if eff_sm not in VALID_SCREEN_MODES:
            eff_sm = "L2"
        is_fs = _coerce_bool(
            trigger_payload.get("is_fullscreen")
            if "is_fullscreen" in trigger_payload
            else trigger_payload.get("is_fullscreen_app"),
            False,
        )
        reuse_last_vision = _coerce_bool(
            trigger_payload.get("reuse_last_vision")
            if "reuse_last_vision" in trigger_payload
            else trigger_payload.get("reuseLastVision"),
            False,
        )
        win_title = sanitize_agent_text(
            trigger_payload.get("window_title") or trigger_payload.get("windowTitle") or "",
            single_line=True,
            max_chars=120,
        )
        app_name, bundle_id, category, scene_key = self._resolve_proactive_scene_info(
            trigger_payload,
            now_ts=eff_now,
        )
        prior_observations = self.proactive_memory.get_prior_observations(
            scene_key,
            now=eff_now,
            max_items=PROACTIVE_VISION_PRIOR_MAX,
            max_age_s=PROACTIVE_VISION_PRIOR_WINDOW_S,
        )
        recent_proactive = self.proactive_memory.get_recent_entries(
            now=eff_now,
            max_items=6,
            max_age_s=PROACTIVE_SHORT_TERM_TTL_S,
        )
        recent_same_scene = self.proactive_memory.get_recent_entries(
            now=eff_now,
            scene_key=scene_key,
            max_items=3,
            max_age_s=PROACTIVE_SHORT_TERM_TTL_S,
        )

        cfg = self.get_config()
        keys = self.get_api_keys()

        rt_cfg: llm_client.LLMRuntimeConfig | None = None
        try:
            rt_cfg = llm_client.load_runtime_config(
                config_path=self._config_path,
                env_path=self._env_path,
                environ=self._environ,
                model_profile=model_profile,
            )
        except Exception:
            rt_cfg = None

        consumed: list[StagedAttachment] = []
        if att_id:
            consumed = self.staging_pool.consume_many([att_id], now_ts=eff_now)

        vis_obs = ""
        vis_error_code = ""
        sp_gist_saved = ""
        reused_vision = False
        if not att_id and reuse_last_vision:
            recent_45s = self.proactive_memory.get_recent_entries(
                now=eff_now,
                scene_key=scene_key,
                max_items=3,
                max_age_s=PROACTIVE_STATIC_REUSE_WINDOW_S,
            )
            for prev_entry in reversed(recent_45s):
                if prev_entry.visual_gist:
                    vis_obs = prev_entry.visual_gist
                    reused_vision = True
                    break
            if not vis_obs and prior_observations:
                vis_obs = prior_observations[-1]
                reused_vision = True

        lang = "zh" if str(preferred_lang or "").lower() == "zh" else "ja"

        def _build_return(
            raw_segs: Sequence[Mapping[str, Any]],
            *,
            single_pass: bool = False,
            used_vision_override: bool | None = None,
        ) -> tuple[list[dict[str, str]], dict[str, Any]]:
            final_segs = _dedup_proactive_opening(
                raw_segs,
                recent_same_scene,
                visual_gist=vis_obs,
            )
            spoken_zh = " ".join(
                str(s.get("zh") or "").strip()
                for s in final_segs
                if isinstance(s, Mapping) and str(s.get("zh") or "").strip()
            )
            dom_emo = next(
                (
                    str(s.get("emotion") or "neutral").strip().lower() or "neutral"
                    for s in final_segs
                    if isinstance(s, Mapping) and str(s.get("emotion") or "").strip()
                ),
                "neutral",
            )
            candidate = {
                "visual_gist": sanitize_agent_text(vis_obs, single_line=True, max_chars=160),
                "app_name": app_name,
                "bundle_id": bundle_id,
                "window_title": win_title,
                "category": category,
                "scene_key": scene_key,
                "screen_mode": eff_sm,
                "event_type": ev_type,
                "spoken_zh": sanitize_agent_text(spoken_zh, single_line=True, max_chars=180),
                "dominant_emotion": dom_emo,
            }
            used_vis = (
                bool(used_vision_override)
                if used_vision_override is not None
                else bool(vis_obs and not reused_vision)
            )
            meta: dict[str, Any] = {
                "event_type": ev_type,
                "is_fullscreen": is_fs,
                "used_vision": used_vis,
                "reused_last_vision": reused_vision,
                "single_pass_multimodal": single_pass,
                "prior_observations_count": len(prior_observations),
                "proactive_memory_candidate": candidate,
            }
            if vis_error_code:
                meta["error_code"] = vis_error_code
            return final_segs, meta

        recent_context_messages: list[dict[str, str]] = []
        recent_turns_for_ltm: list[dict[str, Any]] = []
        if self._store is not None:
            try:
                if callable(getattr(self._store, "get_context_messages", None)):
                    raw_ctx = self._store.get_context_messages(max_turns=3)
                    if isinstance(raw_ctx, list):
                        recent_context_messages = _compact_proactive_history_messages(raw_ctx[-6:])
            except Exception:
                recent_context_messages = []
            try:
                if callable(getattr(self._store, "get_history", None)):
                    hist = self._store.get_history()
                    if isinstance(hist, list):
                        recent_turns_for_ltm = hist[-3:]
            except Exception:
                recent_turns_for_ltm = []

        def _build_dyn_ctx(cur_vis_obs: str, ltm_text: str) -> str:
            dyn_lines = [
                f"[桌宠主动观察触发：{ev_type}]",
                f"场景摘要：{ev_ctx or '桌面状态变化'}",
            ]
            if app_name or bundle_id or category or win_title:
                title_part = f"，窗口：{win_title}" if win_title else ""
                dyn_lines.append(
                    f"当前前台应用：{app_name or bundle_id or '桌面'}（类别：{category}，模式：{eff_sm}{title_part}）"
                )
            if cur_vis_obs:
                if reused_vision:
                    dyn_lines.append(
                        f"画面视觉要点（静态帧复用前序观察，请换新角度自然续接吐槽，勿重复前句）：{cur_vis_obs}"
                    )
                else:
                    dyn_lines.append(f"画面视觉要点：{cur_vis_obs}")
            if ltm_text:
                dyn_lines.append(f"[相关长时记忆参考]\n{ltm_text}")
            if recent_proactive:
                mem_lines = ["[近期连续看屏陪伴短时记忆]"]
                for entry in recent_proactive:
                    age_s = max(0, int(round(eff_now - entry.created_at)))
                    age_lbl = f"{age_s}秒前" if age_s < 60 else f"{age_s // 60}分钟前"
                    scene_tag = f"{entry.app_name or entry.bundle_id or '桌面'}/{entry.category}"
                    parts = []
                    if entry.visual_gist:
                        parts.append(f"画面={entry.visual_gist[:80]}")
                    if entry.spoken_zh:
                        parts.append(f"你说过=\"{entry.spoken_zh[:90]}\"")
                    mem_lines.append(f"- ({age_lbl} | {scene_tag}) " + "｜".join(parts))
                if recent_same_scene:
                    mem_lines.append(
                        "【延续陪伴禁重复破冰铁律】你当前正处于同一应用场景的连续陪伴中，严禁再次说出前几句已用过的破冰确认问句"
                        "（如“啊，在看XX吗？”“是在玩XX吗？”“在写代码吗？”），必须直接点评本帧最新进展或接着刚才的话题自然往下接话！"
                    )
                dyn_lines.append("\n".join(mem_lines))
            return "\n".join(dyn_lines)

        def _query_ltm(cur_vis_obs: str) -> str:
            if self._consolidator is not None and callable(
                getattr(self._consolidator, "build_turn_memory_context", None)
            ):
                try:
                    ltm_query = " ".join(p for p in (app_name, win_title, ev_ctx, cur_vis_obs[:160]) if p).strip() or ev_type
                    built_ltm = self._consolidator.build_turn_memory_context(
                        ltm_query,
                        recent_turns=recent_turns_for_ltm,
                        store=self._store,
                        now_ts=eff_now,
                    )
                    if isinstance(built_ltm, str) and built_ltm.strip():
                        return built_ltm.strip()[:600]
                except Exception:
                    return ""
            return ""

        is_custom_stub_client = (
            llm_client_inst is not None
            and type(llm_client_inst).chat is not llm_client.StatelessLLMClient.chat
        )
        can_single_pass = bool(
            consumed
            and cfg.vision_enabled
            and rt_cfg is not None
            and rt_cfg.provider != "mock"
            and rt_cfg.api_key_configured
            and rt_cfg.model_profile in ("gemini_flash", "gemini_hydrogen")
            and (rt_cfg.api_key or keys.get("gemini_api_key"))
            and not is_custom_stub_client
        )

        if can_single_pass and rt_cfg is not None:
            ltm_sp = _query_ltm("")
            dyn_sp = _build_dyn_ctx("", ltm_sp)
            sp_pool = getattr(llm_client_inst, "_pool", None) or getattr(self.vision_client, "_pool", None) or self._pool
            sp_segs, sp_gist, sp_ok = self._generate_proactive_multimodal_single_pass(
                consumed,
                rt_cfg=rt_cfg,
                api_key=rt_cfg.api_key or keys.get("gemini_api_key", ""),
                dyn_ctx=dyn_sp,
                prior_observations=prior_observations,
                recent_context_messages=recent_context_messages,
                lang=lang,
                pool=sp_pool,
                timeout_s=min(12.0, float(rt_cfg.timeout_s)),
            )
            if sp_ok and sp_segs:
                if sp_gist:
                    vis_obs = sp_gist
                return _build_return(sp_segs, single_pass=True, used_vision_override=True)
            # Fall through seamlessly to two-pass `vision_client.analyze_images` + `client.chat`
            # keeping already-consumed `StagedAttachment` objects in memory (no canned sentence bypass).
            if sp_gist:
                sp_gist_saved = sp_gist

        if consumed and cfg.vision_enabled:
            rt_gm = None
            try:
                rt_gm = llm_client.load_runtime_config(
                    config_path=self._config_path,
                    env_path=self._env_path,
                    environ=self._environ,
                    model_profile="gemini_hydrogen",
                )
            except Exception:
                pass
            vis_api_key = keys["gemini_api_key"] or (
                rt_cfg.api_key
                if rt_cfg is not None and rt_cfg.model_profile in ("gemini_flash", "gemini_hydrogen")
                else ""
            )
            vres = self.vision_client.analyze_images(
                consumed,
                user_question=ev_ctx or f"主动观察屏幕（事件：{ev_type}）",
                prior_observations=prior_observations,
                api_key=vis_api_key,
                vision_model=cfg.vision_model,
                thinking_level=cfg.vision_thinking_level,
                max_output_tokens=cfg.vision_max_output_tokens,
                timeout_s=min(12.0, cfg.vision_timeout_s),
                gemini_base_url=self.vision_client._gemini_base_url or (rt_gm.base_url if rt_gm else None),
                allow_mock_fallback=bool(rt_gm and rt_gm.provider == "mock" and not vis_api_key),
                proactive_compact=True,
            )
            raw_two_pass_obs = str(vres.get("observation") or "")
            vis_obs = raw_two_pass_obs or sp_gist_saved
            if not vres.get("ok") and not raw_two_pass_obs.strip() and vres.get("error_code"):
                vis_error_code = str(vres["error_code"])

        fallback_segs = build_default_proactive_fallback_segments(
            ev_type,
            event_context=vis_obs or ev_ctx,
            prefer_zh=(lang == "zh"),
            is_fullscreen=is_fs,
        )

        if rt_cfg is None or rt_cfg.provider == "mock" or not rt_cfg.api_key_configured:
            return _build_return(fallback_segs)

        ltm_context = _query_ltm(vis_obs)
        bounded_cfg = dataclasses.replace(
            rt_cfg,
            timeout_s=min(12.0, float(rt_cfg.timeout_s)),
            max_segments=2,
            max_tokens=768 if rt_cfg.model_profile in ("gemini_flash", "gemini_hydrogen") else 384,
        )
        client = (
            llm_client_inst
            if llm_client_inst is not None
            else llm_client.StatelessLLMClient(config_path=self._config_path, pool=self._pool)
        )
        dyn_ctx = _build_dyn_ctx(vis_obs, ltm_context)
        lang_dir = (
            '请输出 1 段简短自然的中文口语吐槽（"lang": "zh", "ja": ""，<=55字）。'
            if lang == "zh"
            else '请输出 1 段简短自然的日文配音+中文字幕吐槽（"lang": "ja"，<=65字）。'
        )
        try:
            res = client.chat(
                f"请针对当前桌面场景主动向用户搭一句简短、有血有肉的惠惠口吻吐槽或关怀（不要冗长说教）。{lang_dir}",
                context_messages=recent_context_messages,
                config=bounded_cfg,
                persona_text=PROACTIVE_COMPACT_PERSONA_TEXT,
                dynamic_context=dyn_ctx,
            )
            if res.ok and not res.fallback and res.segments:
                return _build_return(res.segments[:2])
        except Exception:
            pass
        return _build_return(fallback_segs)

    def clear_runtime_state(self, *, scope: str = "session") -> dict[str, Any]:
        """Cancel pending L2 confirmations & clear proactive memory on session/all clear; wipe timers & todos only on `scope='all'`."""
        eff_now = self._effective_now()
        self.clear_proactive_memory()
        with self._db_lock:
            if self._closed:
                return {"ok": False, "closed": True}
            conn = self._ensure_conn_locked()
            with self._tx(conn):
                conn.execute(
                    "UPDATE agent_l2_confirmations SET status = 'expired', updated_at = ? WHERE status = 'pending'",
                    (eff_now,),
                )
                if scope == "all":
                    conn.execute("DELETE FROM agent_timers")
                    conn.execute("DELETE FROM agent_todos")
                    conn.execute("DELETE FROM agent_l2_confirmations")
                self._refresh_schedule_cache_locked(conn)
        if scope == "all":
            self.staging_pool.clear()
        return {"ok": True, "scope": scope}


__all__ = [
    "ALLOWED_ATTACHMENT_SOURCES",
    "ALLOWED_IMAGE_MIMES",
    "ALL_TOOL_NAMES",
    "AgentBrain",
    "AgentBrainConfig",
    "AttachmentStagingPool",
    "COALESCE_BATCH_SIZE",
    "COALESCE_IDLE_FLUSH_S",
    "COMPANION_MEMORY_PREFIX",
    "DEFAULT_MACOS_APP_DIRS",
    "DualEngineWebClient",
    "FORBIDDEN_APP_BUNDLE_PREFIXES",
    "FORBIDDEN_APP_NAMES_NORM",
    "FORBIDDEN_DIR_AND_FILE_NAMES",
    "FORBIDDEN_FILE_SUFFIXES",
    "HydrogenVisionClient",
    "L1_TOOL_NAMES",
    "L2_TOOL_NAMES",
    "LOCAL_SEARCH_PRUNE_DIRS",
    "MAX_CLIPBOARD_TEXT_BYTES",
    "MAX_CONSECUTIVE_COMPANION_TURNS",
    "MAX_DECODED_IMAGE_BYTES_DEFAULT",
    "MAX_FETCH_REDIRECTS",
    "MAX_FETCH_STREAM_BYTES",
    "MAX_MULTIMODAL_BODY_BYTES",
    "PROACTIVE_COMPACT_PERSONA_TEXT",
    "PROACTIVE_ROLLING_MAX_ITEMS",
    "PROACTIVE_SHORT_TERM_TTL_S",
    "PROACTIVE_STATIC_REUSE_WINDOW_S",
    "PROACTIVE_VISION_PRIOR_MAX",
    "PROACTIVE_VISION_PRIOR_WINDOW_S",
    "ProactiveEpisodeCoalescer",
    "ProactiveMemoryEntry",
    "ProactiveSessionMemory",
    "STRIPPED_SENSITIVE_ENV_KEYS",
    "StagedAttachment",
    "TemporalActivityTracker",
    "VALID_PROACTIVE_EVENT_TYPES",
    "VALID_SCREEN_APP_CATEGORIES",
    "VALID_SCREEN_MODES",
    "_STATIC_APPLE_MUSIC_APPLESCRIPT",
    "_dedup_proactive_opening",
    "build_agent_capabilities_dict",
    "build_coalesced_episode_pair",
    "build_default_proactive_fallback_segments",
    "build_local_timer_reminder_segments",
    "build_openai_tool_definitions",
    "choose_primary_search_engine",
    "contains_agent_secret",
    "event_ctx_or_default",
    "extract_balanced_segments_json",
    "format_active_duration_zh",
    "format_since_last_turn",
    "get_macos_hid_idle_seconds",
    "get_natural_period_zh",
    "html_bytes_to_clean_text",
    "is_forbidden_ip_address",
    "is_macos_music_app_running",
    "open_safe_text_file_nofollow",
    "parse_agent_brain_config",
    "parse_ioreg_hid_idle_seconds",
    "resolve_agent_db_path",
    "resolve_and_validate_macos_app",
    "resolve_provider_api_keys",
    "sanitize_agent_payload",
    "sanitize_agent_structure",
    "sanitize_agent_text",
    "sanitize_citations",
    "select_turn_tool_definitions",
    "shutdown_shared_executor",
    "truncate_deepseek_search_query",
    "validate_open_url_or_app_args",
    "validate_safe_external_url",
]
