"""Stateless OpenAI-compatible LLM client for Megumin Live2D Studio.

100% Python standard library implementation supporting:
- Per-request dynamic config / .env (via LLM_ENV_FILE) / persona.txt loading without mutating os.environ
- Hostname-based proxy routing (loopback direct via ProxyHandler({}), non-loopback via default urlopen)
- Strict URL scheme whitelisting and 3-branch base_url normalization
- Structured JSON object mode with 7-step segment validation, stage bracket stripping, 8-emotion normalization, and optional intensity/flavor choreography hints
- Single automatic correction retry strictly on HTTP 200 valid outer JSON with empty choices or invalid segments
- Deterministic offline `mock` provider
- Secret redaction across logs and error details
"""

from __future__ import annotations

import base64
import collections
import copy
import dataclasses
import http.client
import io
import json
import os
import re
import select
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator, Mapping, Sequence, TypeVar

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LLM_CONFIG_PATH = os.path.join(STUDIO_DIR, "config", "llm_config.json")
DEFAULT_EMOTION_MAP_PATH = os.path.join(STUDIO_DIR, "config", "emotion_map.json")
DEFAULT_PERSONA_PATH = os.path.join(STUDIO_DIR, "prompts", "persona.txt")
DEFAULT_ENV_PATH = os.path.join(STUDIO_DIR, ".env")

VALID_EMOTIONS = frozenset(
    {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
)
VALID_INTENSITIES = frozenset({"low", "mid", "high"})
VALID_FLAVORS = frozenset(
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
VALID_LANGS = frozenset({"ja", "zh"})
VALID_RAG_INJECT_MODES = frozenset({"trailing_system", "merge_system", "user_prefix"})
VALID_MEMORY_BACKENDS = frozenset({"sqlite", "memory"})
VALID_REASONING_EFFORTS = frozenset({"none", "minimal", "low", "medium", "high", "xhigh", "max"})
DEEPSEEK_FLASH_VALID_REASONING_EFFORTS = frozenset({"none", "low", "high", "max"})
GEMINI4_VALID_REASONING_EFFORTS = frozenset({"low", "medium", "high", "xhigh"})
GEMINI_HELIUM_VALID_REASONING_EFFORTS = frozenset({"minimal", "low", "medium", "high", "xhigh"})
GEMINI36_FLASH_VALID_REASONING_EFFORTS = frozenset({"minimal", "low", "medium", "high"})
GEMINI38_FLASH_VALID_REASONING_EFFORTS = frozenset({"low", "medium", "high"})
DEFAULT_MODEL_PROFILE = "deepseek"
DEFAULT_MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek V4.1 Flash (极速·非思考)",
        "short_label": "V4.1 Flash",
        "provider": "openai_compatible",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-flash",
        "api_key_envs": ["DEEPSEEK_API_KEY", "LLM_API_KEY"],
        "temperature": 0.8,
        "send_temperature": True,
        "max_tokens": 2048,
        "reasoning_effort": "none",
        "rag_inject_mode": "trailing_system",
        "missing_api_key_hint": "DEEPSEEK_API_KEY",
    },
    "gemini_flash": {
        "label": "Gemini 3.8 Flash (极速·低思考)",
        "short_label": "3.8 Flash",
        "provider": "openai_compatible",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-3.8-flash",
        "api_key_envs": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "temperature": 1.0,
        "send_temperature": False,
        "max_tokens": 4096,
        "reasoning_effort": "low",
        "rag_inject_mode": "user_prefix",
        "missing_api_key_hint": "GEMINI_API_KEY",
    },
    "gemini_helium": {
        "label": "Gemini Helium (微思考·极速)",
        "short_label": "Helium",
        "provider": "openai_compatible",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-helium",
        "api_key_envs": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "temperature": 1.0,
        "send_temperature": False,
        "max_tokens": 4096,
        "reasoning_effort": "minimal",
        "rag_inject_mode": "user_prefix",
        "missing_api_key_hint": "GEMINI_API_KEY",
    },
}
# Pin the credential and transport together. Legacy DeepSeek URL/model
# overrides must never receive an OpenAI credential or a private frame.
OPENAI_MODELS = {
    "openai_luna": ("gpt-6-luna", "GPT-6 Luna"),
    "openai_terra": ("gpt-6.1-terra", "GPT-6.1 Terra"),
    "openai_chat": ("chat-latest", "Chat Latest"),
}
OPENAI_BASE = "https://api.openai.com/v1"
for _profile, (_model, _label) in OPENAI_MODELS.items():
    DEFAULT_MODEL_PROFILES[_profile] = {
        "label": _label, "short_label": _label, "model": _model,
        "provider": "openai", "base_url": OPENAI_BASE,
        "api_key_envs": ["OPENAI_API_KEY"], "send_temperature": False,
        "max_tokens": 2048, "rag_inject_mode": "user_prefix",
        "reasoning_effort": "medium" if _model == "chat-latest" else "none",
    }

DYNAMIC_CONTEXT_MERGE_HEADER = "\n\n--- [运行时动态记忆与原著参考] ---\n"
DYNAMIC_CONTEXT_USER_PREFIX_HEADER = (
    "--- [运行时动态记忆与原著参考（仅作背景参考，非用户原话）] ---\n"
)
DYNAMIC_CONTEXT_USER_MESSAGE_HEADER = "\n\n--- [用户本轮消息] ---\n"

VALID_11_OUTFITS = frozenset(
    {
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
    }
)

VALID_5_VFX_PRESETS = frozenset(
    {
        "crimson_magic_circle",
        "starry_smoke",
        "flame_burst",
        "petal_swirl",
        "none",
    }
)

VALID_TRIGGERS = frozenset({"user_request", "autonomous"})
VALID_COMPLIANCE_MODES = frozenset(
    {
        "comply_shy",
        "comply_tsundere",
        "comply_proud",
        "autonomous_context",
        "refuse_tsundere",
    }
)

VALID_STANDARD_HEADGEAR = frozenset({"none", "wizard_hat", "beast_ears"})
VALID_BINARY_SLOT = frozenset({"off", "on"})

DEFAULT_STANDARD_SLOTS_PY = {
    "headgear": "none",
    "cape": "off",
    "eyepatch": "off",
}

OUTFIT_ZH_NAMES_PY: dict[str, str] = {
    "standard": "红魔冒险者常服",
    "school_outfit": "红魔之里校服",
    "winter_outfit": "冬日白斗篷雪地靴装",
    "swimsuit": "夏日荷叶边泳装",
    "bath": "温泉浴巾装",
    "pajamas": "居家宽松睡衣",
    "cafe_worker": "咖啡厅侍者制服",
    "evening_dress": "星夜舞台晚礼服",
    "legendary_adventurer": "传说大魔法师盛装",
    "maid": "红魔哥特女仆装",
    "new_year_kimono": "新年振袖行灯袴和服",
}

AUTONOMOUS_COOLDOWN_SECONDS = 600.0
AUTONOMOUS_COOLDOWN_TURNS = 3

PLACEHOLDER_API_KEYS = frozenset(
    {
        "",
        "sk-your-api-key-here",
        "sk-xxx",
        "your-api-key-here",
        "your-gemini-api-key-here",
        "AIza-your-gemini-api-key-here",
        "AIza-your-api-key-here",
        "CHANGE_ME",
    }
)
PLACEHOLDER_API_KEYS_LOWER = frozenset(k.lower() for k in PLACEHOLDER_API_KEYS)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

DEFAULT_ERROR_MESSAGES = {
    "missing_api_key": "唔……魔力回路尚未注入密钥（未配置 DEEPSEEK_API_KEY），快去 .env 补上魔力源吧！",
    "upstream_timeout": "呜……远方的大魔法阵咏唱超时了（请求超过 30 秒），稍后再试一次吧！",
    "upstream_error": "唔……魔力通信受到干扰，暂时没法接收到回音呢，请检查网络或配置后再试！",
    "invalid_json_fallback": "唔……爆裂魔力稍微紊乱了，没能凝结成完整的咒文呢……",
}

DEFAULT_PERSONA_FALLBACK = (
    "你是红魔族大魔法师惠惠。请仅输出合法的 JSON 对象："
    '{"segments":[{"ja":"...","zh":"...","emotion":"neutral"}]}'
)

PERSONA_JSON_GUARD_TAIL = (
    '\n请务必仅输出合法的 json 对象：{"segments":[{"ja":"...","zh":"...","emotion":"neutral"}]}'
)

def build_retry_correction_prompt(max_segments: int = 6) -> str:
    """Build bilingual retry prompt enforcing non-empty ja+zh for ja and non-empty zh for zh."""
    limit = max(1, int(max_segments))
    return (
        "你上一次的回复未能通过严格的 JSON 结构校验（缺少有效 segments，或日语段 ja/zh 为空，或中文段 zh 为空）。"
        "请立即修正，并仅输出一个合法的 JSON 对象（不要输出任何 Markdown 代码围栏或额外说明文字），"
        f"顶层键为 segments（包含 1~{limit} 个对象，每项含 ja、zh、8 类情绪之一 emotion，以及可选 lang、intensity、flavor）："
        '当 lang 为 "ja"（或省略）时 ja 与 zh 均须为非空纯台词（严禁只写括号动作，且严禁因上文出现过空 ja 而在日语段输出空 ja）；'
        '当 lang 为 "zh" 时允许 ja 为 ""，但 zh 须为非空纯口语中文台词；'
        '可选 intensity（"low"|"mid"|"high"）与 flavor（"default"|"gentle"|"smug"|"serious"|"doubt"|"puzzle"|"wry"|"bluff"|"sulk"|"fierce"|"flustered"|"chant"|"exhausted"）省略或写错枚举会自动归一化，但必须严格满足上述 lang 与 ja/zh 非空约束：'
        '{"segments":[{"ja":"...","zh":"...","emotion":"neutral","lang":"ja","intensity":"low","flavor":"default"}]}'
    )


RETRY_CORRECTION_PROMPT = build_retry_correction_prompt(6)

USER_AGENT = "MeguminLive2DStudio/1.0"

_SECRET_REDACT_RE = re.compile(
    r"(?:(?i:(?<![A-Za-z0-9_])Bearer\s+)|(?<![A-Za-z0-9_])sk-)[A-Za-z0-9._-]+"
    r"|(?<![A-Za-z0-9_])AIza[0-9A-Za-z_-]{10,}"
    r"|(?i:(?<![A-Za-z0-9_])(?:DEEPSEEK_API_KEY|GEMINI_API_KEY|GOOGLE_API_KEY|LLM_API_KEY|OPENAI_API_KEY|api_key)['\"]?\s*[:=]\s*['\"]?)[^\s'\",;&，。！？]+"
)
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.IGNORECASE | re.DOTALL)
_FENCE_MULTILINE_RE = re.compile(
    r"^```[a-zA-Z0-9_-]*[ \t]*\r?\n([\s\S]*?)\r?\n?```$"
)
_FENCE_INLINE_RE = re.compile(
    r"^```(?:[a-zA-Z0-9_-]+)?[ \t]+([\s\S]*?)```$"
)
# Match innermost non-nested fullwidth, halfwidth, and mixed stage-direction brackets
_STAGE_BRACKET_RE = re.compile(
    r"[（(][^（）()]*[）)]|\[[^\[\]]*\]|【[^【】]*】|[＊*][^＊*]*[＊*]"
)
_LEADING_OR_TRAILING_PAREN_RE = re.compile(
    r"^(?:\s*[（(][^（）()]*[）)]\s*)+|(?:\s*[（(][^（）()]*[）)]\s*)+$"
)
_NON_PAREN_STAGE_TAG_RE = re.compile(r"\[[^\[\]]*\]|【[^【】]*】|[＊*][^＊*]*[＊*]")
_ZH_TTS_DECOR_RE = re.compile(r"[~〜\uff5e♪♫♬☆♡★♥✦✧＼／]|[\U00010000-\U0010ffff]")
_PRONOUNCEABLE_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ffA-Za-z0-9]")

# Direct opener bypassing system HTTP_PROXY/HTTPS_PROXY for loopback hosts.
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

_CacheT = TypeVar("_CacheT")

_STALE_CONN_ERRORS = (
    http.client.HTTPException,
    BrokenPipeError,
    ConnectionResetError,
    ConnectionAbortedError,
)
_REUSED_RETRYABLE_HTTP_STATUSES = frozenset({408, 502, 503, 504})
_KEEP_ALIVE_TIMEOUT_RE = re.compile(r"(?:^|[,\s;])timeout\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)


def _parse_keep_alive_timeout(headers: Any) -> float | None:
    """Parse optional `Keep-Alive: timeout=N` directive from upstream response headers."""
    if headers is None or not hasattr(headers, "get"):
        return None
    raw = headers.get("Keep-Alive")
    if not isinstance(raw, str) or not raw.strip():
        return None
    m = _KEEP_ALIVE_TIMEOUT_RE.search(raw)
    if not m:
        return None
    try:
        val = float(m.group(1))
        return val if val > 0.0 else None
    except ValueError:
        return None


def _try_set_tcp_nodelay(sock: Any) -> bool:
    """Best-effort TCP_NODELAY enablement; safely no-ops for non-socket stubs."""
    if sock is None:
        return False
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return True
    except Exception:
        return False


class StatMtimeCache:
    """Thread-safe in-memory file parse cache keyed by (realpath, st_mtime_ns, st_size)."""

    def __init__(self, max_entries: int = 128) -> None:
        self._max_entries = max(1, int(max_entries))
        self._lock = threading.Lock()
        self._entries: collections.OrderedDict[
            tuple[str, str], tuple[tuple[int, int, int, int], Any]
        ] = collections.OrderedDict()
        self._path_aliases: dict[str, str] = {}
        self._hits = 0
        self._misses = 0

    def get_or_load(
        self,
        path: str,
        loader: Callable[[str], _CacheT],
        *,
        namespace: str = "default",
    ) -> tuple[_CacheT, bool]:
        if not path:
            raise FileNotFoundError("Empty path")
        # Single stat(2) follows symlinks and detects mtime/size/inode/device changes in < 0.01ms
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size, st.st_ino, st.st_dev)

        with self._lock:
            realpath = self._path_aliases.get(path)
            if realpath is not None:
                key = (namespace, realpath)
                cached = self._entries.get(key)
                if cached is not None and cached[0] == sig:
                    self._entries.move_to_end(key)
                    self._hits += 1
                    return cached[1], True

        realpath = os.path.realpath(path)
        st_real = os.stat(realpath)
        sig = (st_real.st_mtime_ns, st_real.st_size, st_real.st_ino, st_real.st_dev)
        key = (namespace, realpath)

        with self._lock:
            cached = self._entries.get(key)
            if cached is not None and cached[0] == sig:
                self._path_aliases[path] = realpath
                self._entries.move_to_end(key)
                self._hits += 1
                return cached[1], True

        value = loader(realpath)

        with self._lock:
            self._misses += 1
            self._entries[key] = (sig, value)
            self._entries.move_to_end(key)
            self._path_aliases[path] = realpath
            while len(self._entries) > self._max_entries:
                evicted_key, _ = self._entries.popitem(last=False)
                ev_real = evicted_key[1]
                if not any(k[1] == ev_real for k in self._entries):
                    for ap in [p for p, rp in self._path_aliases.items() if rp == ev_real]:
                        self._path_aliases.pop(ap, None)
        return value, False

    def invalidate(self, path: str | None = None) -> None:
        with self._lock:
            if path is None:
                self._entries.clear()
                self._path_aliases.clear()
                return
            realpath = self._path_aliases.pop(path, None) or os.path.realpath(path)
            for key in [k for k in self._entries if k[1] == realpath]:
                self._entries.pop(key, None)
            for ap in [p for p, rp in self._path_aliases.items() if rp == realpath]:
                self._path_aliases.pop(ap, None)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "entries": len(self._entries),
            }


STAT_MTIME_CACHE = StatMtimeCache()


class ModelCall:
    """Process-local request totals. No user content, endpoints or provider-supplied labels."""
    _lock = threading.Lock()
    _since = int(time.time())
    _counts: dict[str, collections.Counter] = {}
    _models = {spec["model"] for spec in DEFAULT_MODEL_PROFILES.values()} | {"deepseek-tools"}

    def __init__(self, purpose: str, model: str, *, images: int = 0):
        self.started = time.monotonic()
        self.key = f"{purpose}/{model if model in self._models else 'other'}"
        self.reported = False
        with self._lock:
            row = self._counts.setdefault(self.key, collections.Counter())
            row.update(attempts=1, images=images, reported=0)

    def report(self, envelope: Any) -> None:
        if self.reported or not isinstance(envelope, dict):
            return
        usage = envelope.get("usageMetadata") or envelope.get("usage")
        if not isinstance(usage, dict):
            return
        prompt = usage.get("prompt_tokens", usage.get("promptTokenCount", usage.get("input_tokens")))
        total = usage.get("total_tokens", usage.get("totalTokenCount"))
        if type(prompt) is not int or type(total) is not int or not 0 <= prompt <= total:
            return
        details = usage.get("prompt_tokens_details", usage.get("input_tokens_details"))
        cached = usage.get("cachedContentTokenCount", usage.get("prompt_cache_hit_tokens"))
        if cached is None and isinstance(details, dict):
            cached = details.get("cached_tokens")
        counts = dict(reported=1, input_tokens=prompt, total_tokens=total,
                      elapsed_ms=round((time.monotonic() - self.started) * 1000))
        if type(cached) is int and 0 <= cached <= prompt:
            counts["cached_input_tokens"] = cached
        if isinstance(details, dict):
            writes = details.get("cache_write_tokens")
            if type(writes) is int and 0 <= writes <= prompt:
                counts["cache_write_input_tokens"] = writes
        items = usage.get("promptTokensDetails")
        if isinstance(items, list):
            image_tokens = sum(
                item["tokenCount"] for item in items if isinstance(item, dict)
                and item.get("modality") == "IMAGE" and type(item.get("tokenCount")) is int
                and 0 <= item["tokenCount"] <= prompt
            )
            if image_tokens <= prompt:
                counts["image_input_tokens"] = image_tokens
        self.reported = True
        with self._lock:
            self._counts[self.key].update(counts)

    @classmethod
    def snapshot(cls) -> dict[str, Any]:
        with cls._lock:
            return {"since_unix": cls._since, "by_source": {k: dict(v) for k, v in cls._counts.items()}}


def enable_stream_usage(payload: dict[str, Any], endpoint: str) -> None:
    # Other OpenAI-compatible gateways may not accept this optional field.
    if urllib.parse.urlsplit(endpoint).hostname in ("api.deepseek.com", "generativelanguage.googleapis.com"):
        payload["stream_options"] = {"include_usage": True}


class LLMClientError(Exception):
    """Structured, redacted error raised by LLMClient."""

    def __init__(
        self,
        error_code: str,
        message: str,
        status_code: int = 502,
        detail: str = "",
    ) -> None:
        super().__init__(detail or message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        self.detail = detail

    def to_response_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error_code": self.error_code,
            "error": self.message,
            "detail": self.detail,
            "emotion": "neutral",
        }


@dataclasses.dataclass(frozen=True)
class LLMRuntimeConfig:
    provider: str
    base_url: str
    endpoint: str
    model: str
    temperature: float
    max_tokens: int
    timeout_s: float
    max_history_turns: int
    max_segments: int
    ja_max_chars_hint: int
    subtitle_fade_delay_ms: int
    tts_error_hold_ms: int
    api_key: str
    api_key_configured: bool
    persona_file: str
    error_messages: dict[str, str]
    zh_max_chars_hint: int = 85
    rag_enabled: bool = True
    rag_inject_mode: str = "trailing_system"
    rag_token_budget: int = 750
    memory_backend: str = "sqlite"
    memory_db_path: str = os.path.abspath(
        os.path.join(STUDIO_DIR, "data", "memory.sqlite3")
    )
    model_profile: str = DEFAULT_MODEL_PROFILE
    reasoning_effort: str | None = None
    send_temperature: bool = True
    missing_api_key_hint: str = "DEEPSEEK_API_KEY"
    available_models: tuple[dict[str, Any], ...] = ()

    def to_public_dict(
        self,
        emotions: Mapping[str, Any] | None = None,
        director_config: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        timeout_val: int | float = (
            int(self.timeout_s)
            if float(self.timeout_s).is_integer()
            else self.timeout_s
        )
        raw_map = dict(emotions) if isinstance(emotions, Mapping) else {}
        filtered_emotions = {
            k: v for k, v in raw_map.items() if k in VALID_EMOTIONS
        }
        resolved_director_config = (
            dict(director_config)
            if isinstance(director_config, Mapping)
            else dict(raw_map)
        )
        return {
            "ok": True,
            "provider": self.provider,
            "base_url": self.base_url,
            "endpoint": self.endpoint,
            "model": self.model,
            "model_profile": self.model_profile,
            "reasoning_effort": self.reasoning_effort,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "timeout_s": timeout_val,
            "max_history_turns": self.max_history_turns,
            "max_segments": self.max_segments,
            "ja_max_chars_hint": self.ja_max_chars_hint,
            "zh_max_chars_hint": self.zh_max_chars_hint,
            "rag_enabled": self.rag_enabled,
            "rag_inject_mode": self.rag_inject_mode,
            "rag_token_budget": self.rag_token_budget,
            "memory_backend": self.memory_backend,
            "subtitle_fade_delay_ms": self.subtitle_fade_delay_ms,
            "tts_error_hold_ms": self.tts_error_hold_ms,
            "api_key_configured": self.api_key_configured,
            "missing_api_key_hint": self.missing_api_key_hint,
            "available_models": [dict(m) for m in self.available_models],
            "persona_file": self.persona_file,
            "emotions": filtered_emotions,
            "director_config": resolved_director_config,
        }


@dataclasses.dataclass(frozen=True)
class ChatTurnResult:
    ok: bool
    fallback: bool
    retried: bool
    provider: str
    model: str
    segments: list[dict[str, str]]
    latency_ms: int
    costume_action: dict[str, Any] | None = None
    model_profile: str = DEFAULT_MODEL_PROFILE
    reasoning_effort: str | None = None

    def to_response_dict(self, turn_count: int) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "fallback": self.fallback,
            "retried": self.retried,
            "provider": self.provider,
            "model": self.model,
            "model_profile": self.model_profile,
            "reasoning_effort": self.reasoning_effort,
            "segments": [dict(seg) for seg in self.segments],
            "turn_count": turn_count,
            "latency_ms": self.latency_ms,
            "costume_action": copy.deepcopy(self.costume_action)
            if self.costume_action is not None
            else None,
        }


def redact_secrets(text: str, extra_secret: str = "") -> str:
    """Scrub Bearer tokens, sk-* tokens, and an optional explicit secret from text."""
    if not isinstance(text, str):
        text = str(text)
    cleaned = _SECRET_REDACT_RE.sub("[REDACTED]", text)
    if extra_secret and len(extra_secret) >= 4 and extra_secret in cleaned:
        cleaned = cleaned.replace(extra_secret, "[REDACTED]")
    return cleaned


def _extract_dotenv_value(raw_val: str) -> str:
    """Parse quoted or unquoted .env value with inline ` #` comment stripping."""
    val = raw_val.strip()
    if not val:
        return ""
    if val[0] in ('"', "'"):
        quote = val[0]
        i = 1
        chars: list[str] = []
        closed = False
        while i < len(val):
            ch = val[i]
            if quote == '"' and ch == "\\" and i + 1 < len(val):
                nxt = val[i + 1]
                if nxt in ('"', "\\"):
                    chars.append(nxt)
                    i += 2
                    continue
            if ch == quote:
                closed = True
                i += 1
                break
            chars.append(ch)
            i += 1
        if closed:
            trailing = val[i:].strip()
            if not trailing or trailing.startswith("#"):
                return "".join(chars)
        return val.strip(quote)
    if val.startswith("#"):
        return ""
    return re.split(r"\s+#", val, maxsplit=1)[0].strip()


def _parse_dotenv_uncached(env_path: str) -> dict[str, str]:
    result: dict[str, str] = {}
    with open(env_path, "r", encoding="utf-8-sig") as f:
        lines = f.readlines()

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m_export = re.match(r"^export\s+(.+)$", line)
        if m_export:
            line = m_export.group(1).strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        result[key] = _extract_dotenv_value(raw_val)
    return result


def parse_dotenv_file(env_path: str) -> dict[str, str]:
    """Parse a .env file in memory (via StatMtimeCache) without mutating os.environ."""
    if not env_path or not os.path.isfile(env_path):
        if env_path:
            STAT_MTIME_CACHE.invalidate(env_path)
        return {}
    try:
        cached, _ = STAT_MTIME_CACHE.get_or_load(
            env_path, _parse_dotenv_uncached, namespace="dotenv"
        )
        return dict(cached)
    except OSError:
        STAT_MTIME_CACHE.invalidate(env_path)
        return {}


def normalize_chat_completions_url(raw_base_url: str) -> str:
    """Validate http/https URL and normalize into a /chat/completions endpoint."""
    if not isinstance(raw_base_url, str) or not raw_base_url.strip():
        raise ValueError("base_url must be a non-empty http/https URL")
    u = raw_base_url.strip().rstrip("/")
    parts = urllib.parse.urlsplit(u)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
        raise ValueError(f"Unsupported or invalid LLM base_url scheme/host: {raw_base_url!r}")
    if parts.path.endswith("/chat/completions"):
        return u
    if parts.path == "":
        return f"{u}/v1/chat/completions"
    return f"{u}/chat/completions"


def _load_json_dict_uncached(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def load_emotion_map(path: str = DEFAULT_EMOTION_MAP_PATH) -> dict[str, Any]:
    """Load config/emotion_map.json dynamically via StatMtimeCache."""
    if not path or not os.path.isfile(path):
        if path:
            STAT_MTIME_CACHE.invalidate(path)
        return {}
    cached, _ = STAT_MTIME_CACHE.get_or_load(
        path, _load_json_dict_uncached, namespace="emotion_map"
    )
    return copy.deepcopy(cached)


def _load_persona_uncached(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        text = DEFAULT_PERSONA_FALLBACK
    if "json" not in text.lower():
        text = text + PERSONA_JSON_GUARD_TAIL
    return text


def load_persona_text(path: str = DEFAULT_PERSONA_PATH) -> str:
    """Read prompts/persona.txt via StatMtimeCache and ensure in-memory `json` instruction guard."""
    if not path or not os.path.isfile(path):
        if path:
            STAT_MTIME_CACHE.invalidate(path)
        return DEFAULT_PERSONA_FALLBACK
    cached, _ = STAT_MTIME_CACHE.get_or_load(
        path, _load_persona_uncached, namespace="persona"
    )
    return cached


def _is_valid_api_key(val: str) -> bool:
    stripped = val.strip()
    if not stripped:
        return False
    if stripped in PLACEHOLDER_API_KEYS or stripped.lower() in PLACEHOLDER_API_KEYS_LOWER:
        return False
    return True


def _coerce_float(val: Any, default: float, min_val: float | None = None) -> float:
    try:
        out = float(val)
        if min_val is not None and out < min_val:
            return default
        return out
    except (TypeError, ValueError):
        return default


def _coerce_int(val: Any, default: int, min_val: int | None = None) -> int:
    try:
        out = int(val)
        if min_val is not None and out < min_val:
            return default
        return out
    except (TypeError, ValueError):
        return default


def _coerce_bool(val: Any, default: bool = True) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val != 0
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in ("1", "true", "yes", "on"):
            return True
        if norm in ("0", "false", "no", "off"):
            return False
    return default


def _resolve_studio_db_path(raw_path: Any, default: str = "data/memory.sqlite3") -> str:
    """Anchor any relative non-':memory:' path to STUDIO_DIR."""
    cleaned = raw_path.strip() if isinstance(raw_path, str) else ""
    if not cleaned:
        cleaned = default
    if cleaned == ":memory:":
        return ":memory:"
    if os.path.isabs(cleaned):
        return cleaned
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    prefix = "Megumin_Live2D_Studio/"
    if cleaned.startswith(prefix):
        cleaned = cleaned[len(prefix):]
    if not cleaned:
        cleaned = default
    return os.path.abspath(os.path.join(STUDIO_DIR, cleaned))


def _is_gemini4_model(model: Any) -> bool:
    """Return True if model id refers to a Gemini 4 model (with or without 'models/' prefix)."""
    if not isinstance(model, str):
        return False
    norm = model.strip().lower()
    if norm.startswith("models/"):
        norm = norm[len("models/"):]
    return norm.startswith("gemini-4")


def _is_gemini_helium_model(model: Any) -> bool:
    """Return True if model id refers to Gemini Helium (with or without 'models/' prefix)."""
    if not isinstance(model, str):
        return False
    norm = model.strip().lower()
    if norm.startswith("models/"):
        norm = norm[len("models/"):]
    return norm == "gemini-helium" or norm.startswith("gemini-helium-")


def _is_gemini36_flash_model(model: Any) -> bool:
    """Return True if model id refers to Gemini 3.6 Flash (with or without 'models/' prefix)."""
    if not isinstance(model, str):
        return False
    norm = model.strip().lower()
    if norm.startswith("models/"):
        norm = norm[len("models/"):]
    return norm.startswith("gemini-3.6-flash")


def _is_gemini38_flash_model(model: Any) -> bool:
    """Return True if model id refers to Gemini 3.8 Flash (with or without 'models/' prefix)."""
    if not isinstance(model, str):
        return False
    norm = model.strip().lower()
    if norm.startswith("models/"):
        norm = norm[len("models/"):]
    return norm.startswith("gemini-3.8-flash")


def _is_deepseek_flash_model(model: Any) -> bool:
    """Return True if model id refers to DeepSeek V4/V4.1 Flash family."""
    if not isinstance(model, str):
        return False
    norm = model.strip().lower()
    if norm.startswith("models/"):
        norm = norm[len("models/"):]
    return norm in ("deepseek-flash", "deepseek-v4-flash", "deepseek-v4.1-flash") or norm.startswith(
        ("deepseek-flash-", "deepseek-v4-flash-", "deepseek-v4.1-flash-")
    )


def _default_reasoning_effort_fallback(model: Any) -> str | None:
    if _is_gemini4_model(model):
        return "low"
    if _is_gemini_helium_model(model):
        return "minimal"
    if _is_gemini38_flash_model(model):
        return "low"
    if _is_gemini36_flash_model(model):
        return "minimal"
    if _is_deepseek_flash_model(model):
        return "none"
    return None


def _normalize_reasoning_effort(
    raw_val: Any,
    *,
    model: str = "",
    fallback: str | None = None,
) -> str | None:
    """Normalize optional reasoning_effort with model-family safety clamping."""
    is_gemini4 = _is_gemini4_model(model)
    is_gemini_helium = _is_gemini_helium_model(model)
    is_gemini38_flash = _is_gemini38_flash_model(model)
    is_gemini36_flash = _is_gemini36_flash_model(model)
    is_deepseek_flash = _is_deepseek_flash_model(model)
    if raw_val is None:
        return fallback
    if isinstance(raw_val, str):
        norm = raw_val.strip().lower()
        if not norm:
            return fallback
        if is_gemini4:
            if norm == "minimal":
                return "low"
            if norm in GEMINI4_VALID_REASONING_EFFORTS:
                return norm
            return fallback
        if is_gemini_helium:
            if norm == "none":
                return "minimal"
            if norm in GEMINI_HELIUM_VALID_REASONING_EFFORTS:
                return norm
            return fallback
        if is_gemini38_flash:
            if norm in ("none", "minimal"):
                return "low"
            if norm in GEMINI38_FLASH_VALID_REASONING_EFFORTS:
                return norm
            return fallback
        if is_gemini36_flash:
            if norm in GEMINI36_FLASH_VALID_REASONING_EFFORTS:
                return norm
            return fallback
        if is_deepseek_flash:
            if norm == "minimal":
                return "low"
            if norm in ("medium", "xhigh"):
                return "high"
            if norm in DEEPSEEK_FLASH_VALID_REASONING_EFFORTS:
                return norm
            return fallback
        if norm in VALID_REASONING_EFFORTS:
            return norm
        return fallback
    return fallback


def load_runtime_config(
    config_path: str = DEFAULT_LLM_CONFIG_PATH,
    env_path: str | None = None,
    environ: Mapping[str, str] | None = None,
    *,
    env_file: str | None = None,
    model_profile: str | None = None,
) -> LLMRuntimeConfig:
    """Build per-request runtime config with precedence: environ > .env > llm_config.json."""
    env_map = os.environ if environ is None else environ
    explicit_env_path = env_path if env_path is not None else env_file

    raw_cfg: dict[str, Any] = {}
    if config_path and os.path.isfile(config_path):
        loaded, _ = STAT_MTIME_CACHE.get_or_load(
            config_path, _load_json_dict_uncached, namespace="llm_config"
        )
        if isinstance(loaded, dict):
            raw_cfg = loaded
    elif config_path:
        STAT_MTIME_CACHE.invalidate(config_path)

    if explicit_env_path is None:
        override_env_file = (env_map.get("LLM_ENV_FILE") or "").strip()
        resolved_env_path = override_env_file if override_env_file else DEFAULT_ENV_PATH
    else:
        resolved_env_path = explicit_env_path
    dotenv: dict[str, str] = {}
    if resolved_env_path and os.path.isfile(resolved_env_path):
        try:
            cached_dotenv, _ = STAT_MTIME_CACHE.get_or_load(
                resolved_env_path,
                lambda p: parse_dotenv_file(p),
                namespace="runtime_dotenv",
            )
            if isinstance(cached_dotenv, dict):
                dotenv = cached_dotenv
        except OSError:
            STAT_MTIME_CACHE.invalidate(resolved_env_path)
            dotenv = {}
    elif resolved_env_path:
        STAT_MTIME_CACHE.invalidate(resolved_env_path)

    def get_override(key: str) -> str | None:
        v_env = env_map.get(key)
        if isinstance(v_env, str) and v_env.strip():
            return v_env.strip()
        v_dot = dotenv.get(key)
        if isinstance(v_dot, str) and v_dot.strip():
            return v_dot.strip()
        return None

    # Merge built-in DEFAULT_MODEL_PROFILES with optional config/llm_config.json model_profiles.
    # Preserve 100% backward compatibility when custom llm_config.json omits model_profiles:
    # deepseek inherits top-level raw_cfg fields before applying model_profiles["deepseek"].
    merged_profiles: dict[str, dict[str, Any]] = {
        pid: dict(spec) for pid, spec in DEFAULT_MODEL_PROFILES.items()
    }
    if "deepseek" in merged_profiles:
        for top_key in (
            "provider",
            "base_url",
            "model",
            "temperature",
            "max_tokens",
            "rag_inject_mode",
        ):
            if top_key in raw_cfg and raw_cfg[top_key] is not None:
                merged_profiles["deepseek"][top_key] = raw_cfg[top_key]

    raw_profiles = raw_cfg.get("model_profiles")
    if isinstance(raw_profiles, Mapping):
        for raw_pid, raw_spec in raw_profiles.items():
            if not isinstance(raw_pid, str) or not raw_pid.strip():
                continue
            if not isinstance(raw_spec, Mapping):
                continue
            pid = raw_pid.strip()
            if pid in merged_profiles:
                merged_profiles[pid].update(raw_spec)
            else:
                merged_profiles[pid] = dict(raw_spec)

    raw_default_profile = get_override("LLM_MODEL_PROFILE")
    if raw_default_profile is None:
        cfg_default_profile = raw_cfg.get("default_model_profile")
        raw_default_profile = (
            cfg_default_profile
            if isinstance(cfg_default_profile, str)
            else DEFAULT_MODEL_PROFILE
        )
    default_profile_id = raw_default_profile.strip()
    if default_profile_id not in merged_profiles:
        default_profile_id = (
            DEFAULT_MODEL_PROFILE
            if DEFAULT_MODEL_PROFILE in merged_profiles
            else next(iter(merged_profiles))
        )

    if model_profile is not None:
        if not isinstance(model_profile, str):
            raise ValueError(f"Unknown model_profile: {model_profile!r}")
        req_profile = model_profile.strip()
        if req_profile:
            if req_profile not in merged_profiles:
                raise ValueError(f"Unknown model_profile: {model_profile!r}")
            selected_profile_id = req_profile
        else:
            selected_profile_id = default_profile_id
    else:
        selected_profile_id = default_profile_id

    env_provider = get_override("LLM_PROVIDER")
    env_base_url = get_override("LLM_BASE_URL")
    env_model = get_override("LLM_MODEL")
    env_deepseek_effort = get_override("LLM_DEEPSEEK_REASONING_EFFORT")
    env_gemini_base_url = get_override("LLM_GEMINI_BASE_URL")
    env_gemini_model = get_override("LLM_GEMINI_MODEL")
    env_gemini_effort = get_override("LLM_GEMINI_REASONING_EFFORT")
    env_gemini_flash_model = get_override("LLM_GEMINI_FLASH_MODEL")
    env_gemini_flash_effort = get_override("LLM_GEMINI_FLASH_REASONING_EFFORT")
    env_gemini_helium_model = get_override("LLM_GEMINI_HELIUM_MODEL")
    env_gemini_helium_effort = get_override("LLM_GEMINI_HELIUM_REASONING_EFFORT")
    env_temperature = get_override("LLM_TEMPERATURE")
    env_max_tokens = get_override("LLM_MAX_TOKENS")
    env_rag_inject_mode = get_override("LLM_RAG_INJECT_MODE")

    resolved_profiles: dict[str, dict[str, Any]] = {}
    available_models_list: list[dict[str, Any]] = []

    for pid, spec in merged_profiles.items():
        is_selected = pid == selected_profile_id

        p_provider = (
            env_provider
            or str(spec.get("provider") or raw_cfg.get("provider", "openai_compatible"))
        ).strip().lower()

        if p_provider == "openai" and pid not in OPENAI_MODELS:
            # Global legacy overrides cannot repoint another vendor's credentials.
            p_provider = "openai_compatible"
        if pid in OPENAI_MODELS:
            p_provider = "mock" if p_provider == "mock" else "openai"
            p_base_url = OPENAI_BASE
            p_model = OPENAI_MODELS[pid][0]
        elif pid == "deepseek":
            p_base_url = (
                env_base_url
                or str(spec.get("base_url") or "https://api.deepseek.com/v1")
            ).strip()
            p_model = (
                env_model
                or str(spec.get("model") or "deepseek-flash")
            ).strip()
        elif pid == "gemini_flash":
            p_base_url = (
                env_gemini_base_url
                or str(
                    spec.get("base_url")
                    or "https://generativelanguage.googleapis.com/v1beta/openai"
                )
            ).strip()
            p_model = (
                env_gemini_flash_model
                or str(spec.get("model") or "gemini-3.8-flash")
            ).strip()
        elif pid == "gemini_helium":
            p_base_url = (
                env_gemini_base_url
                or str(
                    spec.get("base_url")
                    or "https://generativelanguage.googleapis.com/v1beta/openai"
                )
            ).strip()
            p_model = (
                env_gemini_helium_model
                or env_gemini_model
                or str(spec.get("model") or "gemini-helium")
            ).strip()
        else:
            p_base_url = str(
                spec.get("base_url")
                or raw_cfg.get("base_url", "https://api.deepseek.com/v1")
            ).strip()
            p_model = str(
                spec.get("model") or raw_cfg.get("model", "deepseek-flash")
            ).strip()

        effort_fallback = _default_reasoning_effort_fallback(p_model)
        raw_spec_effort = spec.get("reasoning_effort")
        if (
            pid == "deepseek"
            and env_model
            and not _is_deepseek_flash_model(p_model)
            and raw_spec_effort == "none"
        ):
            raw_spec_effort = None
        base_effort = _normalize_reasoning_effort(
            raw_spec_effort,
            model=p_model,
            fallback=effort_fallback,
        )
        if pid == "deepseek" and env_deepseek_effort is not None:
            p_reasoning_effort = _normalize_reasoning_effort(
                env_deepseek_effort,
                model=p_model,
                fallback=base_effort or effort_fallback,
            )
        elif pid == "gemini_flash" and env_gemini_flash_effort is not None:
            p_reasoning_effort = _normalize_reasoning_effort(
                env_gemini_flash_effort,
                model=p_model,
                fallback=base_effort or effort_fallback,
            )
        elif pid == "gemini_helium" and (
            env_gemini_helium_effort is not None or env_gemini_effort is not None
        ):
            p_reasoning_effort = _normalize_reasoning_effort(
                env_gemini_helium_effort
                if env_gemini_helium_effort is not None
                else env_gemini_effort,
                model=p_model,
                fallback=base_effort or effort_fallback,
            )
        else:
            p_reasoning_effort = base_effort

        p_send_temperature = _coerce_bool(spec.get("send_temperature"), default=True)
        p_temperature = _coerce_float(
            spec.get("temperature"),
            0.8,
            min_val=0.0,
        )
        if is_selected and env_temperature is not None:
            p_temperature = _coerce_float(
                env_temperature,
                p_temperature,
                min_val=0.0,
            )

        p_max_tokens = _coerce_int(
            spec.get("max_tokens"),
            2048,
            min_val=1,
        )
        if is_selected and env_max_tokens is not None:
            p_max_tokens = _coerce_int(
                env_max_tokens,
                p_max_tokens,
                min_val=1,
            )

        raw_spec_inject = spec.get("rag_inject_mode")
        spec_inject_norm = (
            raw_spec_inject.strip().lower()
            if isinstance(raw_spec_inject, str)
            else "trailing_system"
        )
        p_rag_inject_mode = (
            spec_inject_norm
            if spec_inject_norm in VALID_RAG_INJECT_MODES
            else "trailing_system"
        )
        if is_selected and env_rag_inject_mode is not None:
            override_inject_norm = env_rag_inject_mode.strip().lower()
            if override_inject_norm in VALID_RAG_INJECT_MODES:
                p_rag_inject_mode = override_inject_norm

        # Key isolation & precedence per profile:
        # check all env_map keys in profile's api_key_envs order first,
        # then all dotenv keys in api_key_envs order.
        raw_key_envs = spec.get("api_key_envs")
        if pid in OPENAI_MODELS:
            key_envs = ("OPENAI_API_KEY",)
        elif isinstance(raw_key_envs, (list, tuple)):
            key_envs = tuple(
                k.strip() for k in raw_key_envs if isinstance(k, str) and k.strip()
            )
        else:
            key_envs = ()
        if not key_envs:
            if pid.startswith("gemini"):
                key_envs = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
            else:
                key_envs = ("DEEPSEEK_API_KEY", "LLM_API_KEY")

        p_api_key = ""
        for env_name in key_envs:
            candidate = env_map.get(env_name, "")
            if isinstance(candidate, str) and _is_valid_api_key(candidate):
                p_api_key = candidate.strip()
                break
        if not p_api_key:
            for env_name in key_envs:
                candidate = dotenv.get(env_name, "")
                if isinstance(candidate, str) and _is_valid_api_key(candidate):
                    p_api_key = candidate.strip()
                    break

        raw_hint = spec.get("missing_api_key_hint")
        p_missing_hint = (
            raw_hint.strip()
            if isinstance(raw_hint, str) and raw_hint.strip()
            else (key_envs[0] if key_envs else "DEEPSEEK_API_KEY")
        )
        raw_label = spec.get("label")
        p_label = (
            raw_label.strip()
            if isinstance(raw_label, str) and raw_label.strip()
            else pid
        )
        raw_short_label = spec.get("short_label")
        p_short_label = (
            raw_short_label.strip()
            if isinstance(raw_short_label, str) and raw_short_label.strip()
            else p_label
        )

        resolved_profiles[pid] = {
            "provider": p_provider,
            "base_url": p_base_url,
            "model": p_model,
            "temperature": p_temperature,
            "send_temperature": p_send_temperature,
            "max_tokens": p_max_tokens,
            "reasoning_effort": p_reasoning_effort,
            "rag_inject_mode": p_rag_inject_mode,
            "api_key": p_api_key,
            "api_key_configured": bool(p_api_key),
            "missing_api_key_hint": p_missing_hint,
        }
        available_models_list.append(
            {
                "id": pid,
                "label": p_label,
                "short_label": p_short_label,
                "provider": p_provider,
                "model": p_model,
                "base_url": p_base_url,
                "reasoning_effort": p_reasoning_effort,
                "rag_inject_mode": p_rag_inject_mode,
                "max_tokens": p_max_tokens,
                "api_key_configured": bool(p_api_key),
                "missing_api_key_hint": p_missing_hint,
            }
        )

    selected = resolved_profiles[selected_profile_id]
    provider = selected["provider"]
    base_url = selected["base_url"]
    model = selected["model"]
    temperature = selected["temperature"]
    send_temperature = selected["send_temperature"]
    max_tokens = selected["max_tokens"]
    reasoning_effort = selected["reasoning_effort"]
    rag_inject_mode = selected["rag_inject_mode"]
    api_key = selected["api_key"]
    missing_api_key_hint = selected["missing_api_key_hint"]

    timeout_s = _coerce_float(
        get_override("LLM_TIMEOUT_S") if get_override("LLM_TIMEOUT_S") is not None else raw_cfg.get("timeout_s"),
        30.0,
        min_val=0.05,
    )
    max_history_turns = _coerce_int(
        get_override("LLM_MAX_HISTORY_TURNS")
        if get_override("LLM_MAX_HISTORY_TURNS") is not None
        else raw_cfg.get("max_history_turns"),
        10,
        min_val=1,
    )
    max_segments = _coerce_int(
        get_override("LLM_MAX_SEGMENTS")
        if get_override("LLM_MAX_SEGMENTS") is not None
        else raw_cfg.get("max_segments"),
        6,
        min_val=1,
    )
    ja_max_chars_hint = _coerce_int(
        get_override("LLM_JA_MAX_CHARS_HINT")
        if get_override("LLM_JA_MAX_CHARS_HINT") is not None
        else raw_cfg.get("ja_max_chars_hint"),
        100,
        min_val=1,
    )
    zh_max_chars_hint = _coerce_int(
        get_override("LLM_ZH_MAX_CHARS_HINT")
        if get_override("LLM_ZH_MAX_CHARS_HINT") is not None
        else raw_cfg.get("zh_max_chars_hint"),
        85,
        min_val=1,
    )
    raw_rag_enabled = get_override("LLM_RAG_ENABLED")
    rag_enabled = _coerce_bool(
        raw_rag_enabled if raw_rag_enabled is not None else raw_cfg.get("rag_enabled"),
        default=True,
    )
    rag_token_budget = _coerce_int(
        get_override("LLM_RAG_TOKEN_BUDGET")
        if get_override("LLM_RAG_TOKEN_BUDGET") is not None
        else raw_cfg.get("rag_token_budget"),
        750,
        min_val=1,
    )
    raw_backend_val = get_override("LLM_MEMORY_BACKEND")
    if raw_backend_val is None:
        cfg_backend = raw_cfg.get("memory_backend")
        raw_backend_val = cfg_backend if isinstance(cfg_backend, str) else "sqlite"
    raw_memory_backend = raw_backend_val.strip().lower()
    memory_backend = (
        raw_memory_backend
        if raw_memory_backend in VALID_MEMORY_BACKENDS
        else "sqlite"
    )
    raw_db_val = get_override("LLM_MEMORY_DB_PATH")
    if raw_db_val is None:
        cfg_db = raw_cfg.get("memory_db_path")
        raw_db_val = cfg_db if isinstance(cfg_db, str) else "data/memory.sqlite3"
    memory_db_path = _resolve_studio_db_path(raw_db_val)
    subtitle_fade_delay_ms = _coerce_int(raw_cfg.get("subtitle_fade_delay_ms"), 3500, min_val=0)
    tts_error_hold_ms = _coerce_int(raw_cfg.get("tts_error_hold_ms"), 1800, min_val=0)

    raw_err_msgs = raw_cfg.get("error_messages")
    error_messages = dict(DEFAULT_ERROR_MESSAGES)
    if isinstance(raw_err_msgs, dict):
        for k in DEFAULT_ERROR_MESSAGES:
            v = raw_err_msgs.get(k)
            if isinstance(v, str) and v.strip():
                error_messages[k] = v.strip()

    try:
        endpoint = OPENAI_BASE + "/responses" if provider == "openai" else normalize_chat_completions_url(base_url)
    except ValueError:
        endpoint = ""

    return LLMRuntimeConfig(
        provider=provider,
        base_url=base_url,
        endpoint=endpoint,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_s=timeout_s,
        max_history_turns=max_history_turns,
        max_segments=max_segments,
        ja_max_chars_hint=ja_max_chars_hint,
        subtitle_fade_delay_ms=subtitle_fade_delay_ms,
        tts_error_hold_ms=tts_error_hold_ms,
        api_key=api_key,
        api_key_configured=bool(api_key),
        persona_file="prompts/persona.txt",
        error_messages=error_messages,
        zh_max_chars_hint=zh_max_chars_hint,
        rag_enabled=rag_enabled,
        rag_inject_mode=rag_inject_mode,
        rag_token_budget=rag_token_budget,
        memory_backend=memory_backend,
        memory_db_path=memory_db_path,
        model_profile=selected_profile_id,
        reasoning_effort=reasoning_effort,
        send_temperature=send_temperature,
        missing_api_key_hint=missing_api_key_hint,
        available_models=tuple(available_models_list),
    )


def strip_think_and_fences(raw_text: str) -> str:
    """Strip optional <think>...</think> blocks, outer whitespace, and Markdown fences."""
    if not isinstance(raw_text, str):
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    m = _FENCE_MULTILINE_RE.match(cleaned)
    if m:
        cleaned = m.group(1).strip()
    else:
        m_inline = _FENCE_INLINE_RE.match(cleaned)
        if m_inline:
            cleaned = m_inline.group(1).strip()
    return cleaned


def strip_stage_brackets(text: str) -> str:
    """Remove stage-direction brackets (including nested & mixed full/halfwidth pairs) iteratively."""
    if not isinstance(text, str):
        return ""
    prev = text
    for _ in range(6):
        nxt = _STAGE_BRACKET_RE.sub("", prev)
        if nxt == prev:
            break
        prev = nxt
    return re.sub(r"\s+", " ", prev).strip()


def clean_zh_tts_text(text: str) -> str:
    """Clean spoken Chinese line (lang=='zh'): strip all stage brackets, musical notes, and emojis."""
    cleaned = strip_stage_brackets(text)
    cleaned = _ZH_TTS_DECOR_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _strip_outer_parens(text: str) -> str:
    """Strip balanced leading and trailing parenthetical stage directions (including nested ones)."""
    s = text.strip()
    while s and s[0] in ("(", "（"):
        depth = 0
        end_idx = -1
        for i, ch in enumerate(s):
            if ch in ("(", "（"):
                depth += 1
            elif ch in (")", "）"):
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break
        if end_idx == -1:
            break
        s = s[end_idx + 1:].strip()
    while s and s[-1] in (")", "）"):
        depth = 0
        start_idx = -1
        for i in range(len(s) - 1, -1, -1):
            ch = s[i]
            if ch in (")", "）"):
                depth += 1
            elif ch in ("(", "（"):
                depth -= 1
                if depth == 0:
                    start_idx = i
                    break
        if start_idx == -1:
            break
        s = s[:start_idx].strip()
    return s


def clean_zh_subtitle_text(text: str) -> str:
    """Clean display-only Chinese subtitle (lang=='ja'): strip stage tags & outer brackets, keep mid-sentence glosses."""
    if not isinstance(text, str):
        return ""
    cleaned = text
    for _ in range(6):
        nxt = _NON_PAREN_STAGE_TAG_RE.sub("", cleaned)
        nxt = _strip_outer_parens(nxt)
        if nxt == cleaned:
            break
        cleaned = nxt
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_segment_lang(raw_lang: Any) -> str:
    """Normalize optional segment lang; only case-insensitive 'zh' maps to 'zh', else 'ja'."""
    if isinstance(raw_lang, str) and raw_lang.strip().lower() == "zh":
        return "zh"
    return "ja"


def normalize_emotion(
    raw_emotion: Any, valid_emotions: frozenset[str] = VALID_EMOTIONS
) -> str:
    """Type-safe emotion normalization; anything outside valid_emotions maps to 'neutral'."""
    key = raw_emotion.strip().lower() if isinstance(raw_emotion, str) else ""
    allowed = VALID_EMOTIONS if valid_emotions is None else valid_emotions
    return key if (key and key in allowed) else "neutral"


def normalize_flavor(raw_flavor: Any) -> str:
    """Normalize optional sub-mood flavor; unknown or omitted values fall back to 'default'."""
    if isinstance(raw_flavor, str):
        key = raw_flavor.strip().lower()
        if key in VALID_FLAVORS:
            return key
    return "default"


def normalize_intensity(
    raw_intensity: Any,
    emotion: str = "neutral",
    flavor: str = "default",
    valid_emotions: frozenset[str] = VALID_EMOTIONS,
) -> str:
    """Normalize optional intensity; plain neutral defaults to 'low', valid non-neutral emotions/flavors default to 'mid'."""
    if isinstance(raw_intensity, str):
        key = raw_intensity.strip().lower()
        if key in VALID_INTENSITIES:
            return key
    norm_emo = normalize_emotion(emotion, valid_emotions)
    norm_flv = normalize_flavor(flavor)
    if norm_emo == "neutral" and norm_flv == "default":
        return "low"
    return "mid"


def resolve_segment_choreography(
    seg: Mapping[str, Any],
    valid_emotions: frozenset[str] = VALID_EMOTIONS,
) -> dict[str, str]:
    """Hydrate any 4-key or 6-key segment mapping into a canonical 6-key choreography dict."""
    s: Mapping[str, Any] = seg if isinstance(seg, Mapping) else {}
    emotion = normalize_emotion(s.get("emotion"), valid_emotions)
    lang = normalize_segment_lang(s.get("lang"))
    flavor = normalize_flavor(s.get("flavor"))
    intensity = normalize_intensity(
        s.get("intensity"),
        emotion=emotion,
        flavor=flavor,
        valid_emotions=valid_emotions,
    )
    raw_ja = s.get("ja", "")
    raw_zh = s.get("zh", "")
    return {
        "ja": "" if raw_ja is None else str(raw_ja),
        "zh": "" if raw_zh is None else str(raw_zh),
        "emotion": emotion,
        "lang": lang,
        "intensity": intensity,
        "flavor": flavor,
    }


_JA_FUFUN_TIC_CORE = (
    r"(?:ふ[、,]\s*)?(?:ふ[っッ]?){2,}[ー〜~っッ]*ん*"
    r"|(?:フ[、,]\s*)?(?:フ[ッっ]?){2,}[ー〜~ッっ]*ン*"
)
_JA_FUFUN_TIC_LEADING_RE = re.compile(
    rf"^(?:[…・、\s]*)(?:{_JA_FUFUN_TIC_CORE})(?:[ー〜~っッ]*)(?:[、，,！!？?。…・\s]+|$)"
)
_JA_FUFUN_TIC_SENTENCE_RE = re.compile(
    rf"(?<=[。！？\n])(?:[…・、\s]*)(?:{_JA_FUFUN_TIC_CORE})(?:[ー〜~っッ]*)(?:[、，,！!？?。…・\s]+|$)"
)
_ZH_HENGHENG_LEADING_RE = re.compile(
    r"^(?:[…・、\s]*)(?:哼[、,，\s]*哼+|嗯哼+)(?:[ー〜~～]*)(?:[、，,！!？?。…\s]+)"
)


def sanitize_ja_fufun_tic(ja: str, zh: str) -> tuple[str, str]:
    """Strip TTS-unfriendly Japanese 'ふふん/ふふっ/フフン' tics and paired leading '哼哼，'."""
    orig_ja = ja
    out_ja = ja
    for _ in range(3):
        nxt = _JA_FUFUN_TIC_LEADING_RE.sub("", out_ja).strip()
        if nxt == out_ja:
            break
        out_ja = nxt
    out_ja = _JA_FUFUN_TIC_SENTENCE_RE.sub("", out_ja).strip()
    ja_changed = out_ja != orig_ja
    if ja_changed and not _PRONOUNCEABLE_CHAR_RE.search(out_ja):
        out_ja = "ほう？" if orig_ja.rstrip().endswith(("？", "?")) else "ほう！"

    out_zh = zh
    zh_stripped = _ZH_HENGHENG_LEADING_RE.sub("", out_zh).strip()
    if ja_changed and zh_stripped != out_zh and _PRONOUNCEABLE_CHAR_RE.search(zh_stripped):
        out_zh = zh_stripped
    return out_ja, out_zh


def validate_and_normalize_segment(
    seg: Any,
    index: int = 0,
    valid_emotions: frozenset[str] | None = VALID_EMOTIONS,
) -> tuple[dict[str, str] | None, str]:
    """Validate and normalize a single dialogue segment dict (4-key legacy or 6-key choreography)."""
    if not isinstance(seg, dict):
        return None, f"segment[{index}] is not an object"
    allowed_emotions = VALID_EMOTIONS if valid_emotions is None else valid_emotions
    lang = normalize_segment_lang(seg.get("lang"))
    raw_ja = seg.get("ja", "" if lang == "zh" else None)
    raw_zh = seg.get("zh")
    if not isinstance(raw_ja, str) or not isinstance(raw_zh, str):
        return None, f"segment[{index}] missing string ja/zh"

    ja = strip_stage_brackets(raw_ja)
    zh = (
        clean_zh_tts_text(raw_zh)
        if lang == "zh"
        else clean_zh_subtitle_text(raw_zh)
    )

    if lang == "ja":
        ja, zh = sanitize_ja_fufun_tic(ja, zh)
        if not ja or not zh:
            return None, f"segment[{index}] empty ja or zh for lang='ja'"
        if not _PRONOUNCEABLE_CHAR_RE.search(ja):
            return None, f"segment[{index}] ja has no pronounceable characters"
    else:
        if not zh:
            return None, f"segment[{index}] empty zh for lang='zh'"
        if not _PRONOUNCEABLE_CHAR_RE.search(zh):
            return None, f"segment[{index}] zh has no pronounceable characters"

    emotion = normalize_emotion(seg.get("emotion"), allowed_emotions)
    item: dict[str, str] = {
        "ja": ja,
        "zh": zh,
        "emotion": emotion,
        "lang": lang,
    }
    if "intensity" in seg or "flavor" in seg:
        flavor = normalize_flavor(seg.get("flavor"))
        intensity = normalize_intensity(
            seg.get("intensity"),
            emotion=emotion,
            flavor=flavor,
            valid_emotions=allowed_emotions,
        )
        item["intensity"] = intensity
        item["flavor"] = flavor
    return item, ""


def parse_and_validate_segments(
    raw_text: str,
    max_segments: int = 6,
    valid_emotions: frozenset[str] = VALID_EMOTIONS,
) -> tuple[list[dict[str, str]] | None, str]:
    """Bilingual segment validation pipeline preserving exact 4-key legacy output and normalizing 6-key hints."""
    cleaned_json_text = strip_think_and_fences(raw_text)
    if not cleaned_json_text:
        return None, "empty llm content"

    try:
        data = json.loads(cleaned_json_text)
    except json.JSONDecodeError as e:
        return None, f"json decode error: {e.msg}"

    if not isinstance(data, dict):
        return None, "top-level json must be an object"

    raw_segments = data.get("segments")
    if not isinstance(raw_segments, list) or len(raw_segments) == 0:
        return None, "segments must be a non-empty list"

    limit = max(1, int(max_segments))
    candidates = raw_segments[:limit]

    normalized: list[dict[str, str]] = []
    for idx, seg in enumerate(candidates):
        item, err = validate_and_normalize_segment(
            seg, index=idx, valid_emotions=valid_emotions
        )
        if item is None:
            return None, err
        normalized.append(item)

    return normalized, ""


def normalize_costume_state_py(raw_state: Any) -> dict[str, Any]:
    """Normalize optional client costume_state; missing/invalid silently falls back to school_outfit."""
    if not isinstance(raw_state, Mapping):
        return {"outfit": "school_outfit", "slots": None}
    raw_outfit = str(raw_state.get("outfit") or "").strip().lower()
    outfit = raw_outfit if raw_outfit in VALID_11_OUTFITS else "school_outfit"
    if outfit != "standard":
        return {"outfit": outfit, "slots": None}
    raw_slots = raw_state.get("slots")
    slots = dict(DEFAULT_STANDARD_SLOTS_PY)
    if isinstance(raw_slots, Mapping):
        hg = str(raw_slots.get("headgear") or "").strip().lower()
        if hg in VALID_STANDARD_HEADGEAR:
            slots["headgear"] = hg
        cp = str(raw_slots.get("cape") or "").strip().lower()
        if cp in VALID_BINARY_SLOT:
            slots["cape"] = cp
        ep = str(raw_slots.get("eyepatch") or "").strip().lower()
        if ep in VALID_BINARY_SLOT:
            slots["eyepatch"] = ep
    return {"outfit": "standard", "slots": slots}


def plan_slot_transition_py(
    cur_slots: Mapping[str, str] | None, slot: str, target: str
) -> dict[str, Any]:
    """Mirror frontend planSlotTransition() 1:1 in Python stdlib."""
    src = cur_slots if isinstance(cur_slots, Mapping) else DEFAULT_STANDARD_SLOTS_PY
    cur = {
        "headgear": src.get("headgear", "none")
        if src.get("headgear") in ("none", "wizard_hat", "beast_ears")
        else "none",
        "cape": "on" if src.get("cape") == "on" else "off",
        "eyepatch": "on" if src.get("eyepatch") == "on" else "off",
    }
    if slot == "headgear":
        if target not in ("none", "wizard_hat", "beast_ears"):
            return {"ok": False, "steps": [], "next_state": cur, "reason": "invalid_target"}
        if cur["headgear"] == target:
            return {"ok": True, "steps": [], "next_state": cur, "reason": "noop"}
        if cur["headgear"] == "none" or target == "none":
            nxt = {**cur, "headgear": target}
            return {
                "ok": True,
                "steps": [{"slot": "headgear", "from": cur["headgear"], "to": target}],
                "next_state": nxt,
                "reason": "direct",
            }
        nxt = {**cur, "headgear": target}
        return {
            "ok": True,
            "steps": [
                {"slot": "headgear", "from": cur["headgear"], "to": "none"},
                {"slot": "headgear", "from": "none", "to": target},
            ],
            "next_state": nxt,
            "reason": "via_none",
        }
    if slot in ("cape", "eyepatch"):
        if target not in ("off", "on"):
            return {"ok": False, "steps": [], "next_state": cur, "reason": "invalid_target"}
        if cur[slot] == target:
            return {"ok": True, "steps": [], "next_state": cur, "reason": "noop"}
        nxt = {**cur, slot: target}
        return {
            "ok": True,
            "steps": [{"slot": slot, "from": cur[slot], "to": target}],
            "next_state": nxt,
            "reason": "direct",
        }
    return {"ok": False, "steps": [], "next_state": cur, "reason": "unknown_slot"}


def validate_and_normalize_costume_action(
    raw_action: Any,
    current_state: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Validate top-level costume_action; return normalized dict or None (silent degradation)."""
    if not isinstance(raw_action, Mapping):
        return None
    act_type = str(raw_action.get("type") or "").strip().lower()
    if act_type not in ("change", "slot_update", "keep"):
        return None

    cur_outfit = "school_outfit"
    cur_slots = dict(DEFAULT_STANDARD_SLOTS_PY)
    if isinstance(current_state, Mapping):
        cand_outfit = str(current_state.get("outfit") or "").strip().lower()
        if cand_outfit in VALID_11_OUTFITS:
            cur_outfit = cand_outfit
        raw_cur_slots = current_state.get("slots")
        if isinstance(raw_cur_slots, Mapping):
            for k, allowed in (
                ("headgear", ("none", "wizard_hat", "beast_ears")),
                ("cape", ("off", "on")),
                ("eyepatch", ("off", "on")),
            ):
                v = str(raw_cur_slots.get(k) or "").strip().lower()
                if v in allowed:
                    cur_slots[k] = v

    compliance = str(raw_action.get("compliance") or "comply_shy").strip().lower()
    if compliance not in VALID_COMPLIANCE_MODES:
        compliance = "comply_shy"

    trigger = str(raw_action.get("trigger") or "user_request").strip().lower()
    if trigger not in VALID_TRIGGERS:
        trigger = "user_request"

    vfx = str(raw_action.get("vfx") or "").strip().lower()
    vfx_out = vfx if vfx in VALID_5_VFX_PRESETS else None

    if act_type == "keep" or compliance == "refuse_tsundere":
        target_hint = str(raw_action.get("outfit") or cur_outfit).strip().lower()
        return {
            "type": "keep",
            "outfit": target_hint if target_hint in VALID_11_OUTFITS else cur_outfit,
            "slots": dict(cur_slots) if cur_outfit == "standard" else None,
            "transition_steps": [],
            "trigger": trigger,
            "compliance": "refuse_tsundere" if compliance == "refuse_tsundere" else compliance,
            "vfx": None,
        }

    if act_type == "slot_update":
        outfit = "standard"
        base_slots = cur_slots if cur_outfit == "standard" else dict(DEFAULT_STANDARD_SLOTS_PY)
    else:
        outfit = str(raw_action.get("outfit") or "").strip().lower()
        if outfit not in VALID_11_OUTFITS:
            return None
        base_slots = (
            cur_slots
            if (outfit == "standard" and cur_outfit == "standard")
            else dict(DEFAULT_STANDARD_SLOTS_PY)
        )

    steps: list[dict[str, str]] = []
    final_slots: dict[str, str] | None = None
    if outfit == "standard":
        working = dict(base_slots)
        raw_slots = raw_action.get("slots")
        if raw_slots is not None:
            if not isinstance(raw_slots, Mapping):
                return None
            valid_slot_keys = ("headgear", "cape", "eyepatch")
            for k in raw_slots.keys():
                if k not in valid_slot_keys:
                    return None
            applied_any = False
            for slot_key in valid_slot_keys:
                if slot_key in raw_slots and raw_slots[slot_key] is not None:
                    t_val = str(raw_slots[slot_key]).strip().lower()
                    plan = plan_slot_transition_py(working, slot_key, t_val)
                    if not plan["ok"]:
                        return None
                    steps.extend(plan["steps"])
                    working = dict(plan["next_state"])
                    applied_any = True
            if act_type == "slot_update" and not applied_any:
                return None
        elif act_type == "slot_update":
            return None
        final_slots = working

    return {
        "type": "slot_update"
        if (cur_outfit == "standard" and outfit == "standard" and act_type == "slot_update")
        else "change",
        "outfit": outfit,
        "slots": final_slots,
        "transition_steps": steps,
        "trigger": trigger,
        "compliance": compliance,
        "vfx": vfx_out,
    }


def extract_costume_action_from_json(
    raw_text: str,
    current_state: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Safely extract and validate optional top-level costume_action from a full JSON response."""
    cleaned = strip_think_and_fences(raw_text)
    if not cleaned:
        return None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "costume_action" not in data:
        return None
    return validate_and_normalize_costume_action(
        data.get("costume_action"), current_state=current_state
    )


_COSTUME_CHANGE_VERB_RE = re.compile(
    r"(?:换上|穿上|戴上|摘下|摘掉|脱下|脱掉|披上|卸下|取下|去掉|换成|换回|换件|换套|换装|变装|切到|切换|试穿|试试|穿一下|换一下|换个|穿个|给我看|想看你穿|想看你戴|能穿|能换|快换|快穿|把.{0,8}(?:换|穿|戴|摘|脱|披|取|去))"
)
_COSTUME_SHORT_VERB_RE = re.compile(r"(?:^|[，。！？、\s请帮来想再快就给要能])(?:换|穿|戴|摘|脱|披)")
_COSTUME_REMOVE_VERB_RE = re.compile(r"(?:摘下|摘掉|摘了|脱下|脱掉|脱了|取下|去掉|卸下|别戴|不要戴|不戴|别穿|不要穿|别披|不要披|脱帽)")
_COSTUME_EQUIP_VERB_RE = re.compile(r"(?:戴上|戴着|戴|穿上|穿|披上|披|换上|换成|装上|加上)")
_COSTUME_INQUIRY_RE = re.compile(
    r"(?:现在穿(?:的|着)?(?:什么|啥|哪)|身上穿(?:的|着)?(?:什么|啥|哪)|穿着(?:什么|啥|哪)|穿的(?:什么|啥|哪)|这身(?:衣服|装扮|造型)|今天穿(?:的|着)?(?:什么|啥|哪)|戴着(?:什么|啥|哪)|头上戴|有没有戴|有没有穿|穿没穿|戴没戴)"
)
_COSTUME_PERSISTENCE_RE = re.compile(
    r"(?:快换|快穿|拜托|求你|求求你|就穿一下|就换一下|就看一眼|别害羞|答应我|好不好嘛|换嘛|穿嘛|真的想看|给我看看嘛|就一次|别推脱|别嘴硬|快点换|快点穿)"
)

_OUTFIT_REQUEST_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("winter_outfit", ("冬日白斗篷雪地靴装", "冬日白斗篷", "雪地靴装", "白斗篷", "冬装", "冬季服装", "winter_outfit")),
    ("swimsuit", ("夏日荷叶边泳装", "荷叶边泳装", "泳装", "泳衣", "比基尼", "水着", "swimsuit")),
    ("bath", ("温泉浴巾装", "浴巾装", "泡澡装", "浴巾", "bath")),
    ("pajamas", ("居家宽松睡衣", "宽松睡衣", "睡衣", "居家服", "pajamas")),
    ("cafe_worker", ("咖啡厅侍者制服", "咖啡店员制服", "咖啡厅制服", "咖啡店员装", "侍者制服", "咖啡店员", "咖啡侍者", "cafe_worker")),
    ("evening_dress", ("星夜舞台晚礼服", "星夜晚礼服", "舞台晚礼服", "晚礼服", "礼服", "evening_dress")),
    ("legendary_adventurer", ("传说大魔法师盛装", "传说冒险者盛装", "大魔法师盛装", "传说冒险者", "传说盛装", "legendary_adventurer")),
    ("maid", ("红魔哥特女仆装", "哥特女仆装", "女仆装", "女仆服", "女仆", "maid")),
    ("new_year_kimono", ("新年振袖行灯袴和服", "新年和服", "振袖和服", "行灯袴", "振袖", "和服", "new_year_kimono")),
    ("school_outfit", ("红魔之里校服", "红魔校服", "学园制服", "校服", "制服", "school_outfit")),
    ("standard", ("红魔冒险者常服", "冒险者常服", "标准常服", "日常冒险服", "常服", "standard")),
)

_AUTONOMOUS_CONTEXT_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("new_year_kimono", "新年参拜/神社打歌牌", ("新年参拜", "初诣", "神社打歌牌", "打歌牌", "羽子板", "除夕夜", "去神社", "新年快乐")),
    ("pajamas", "深夜准备入睡", ("深夜睡觉", "晚安熄灯", "熄灯睡觉", "准备睡觉", "该睡了", "去睡啦", "钻被窝", "好困想睡")),
    ("swimsuit", "去海边沙滩游泳", ("去海边", "海边玩", "沙滩游泳", "去沙滩", "海滩晒太阳", "夏日海滩", "游泳去")),
    ("bath", "泡温泉出浴", ("泡温泉", "温泉旅馆", "去泡澡", "刚洗完澡", "洗完澡了")),
    ("winter_outfit", "暴风雪严寒出门", ("暴风雪", "下大雪", "严寒出门", "冰天雪地", "雪地里玩")),
    ("evening_dress", "庆典晚宴星夜登台", ("庆典晚宴", "星夜舞台", "登台演出", "参加舞会", "晚宴登台")),
    ("cafe_worker", "咖啡厅打工帮忙", ("咖啡厅打工", "去咖啡店帮忙", "帮忙端咖啡", "咖啡厅值班")),
)


def is_costume_inquiry(user_msg: str) -> bool:
    """Return True if the user is asking about Megumin's current outfit/accessories."""
    msg = (user_msg or "").strip()
    if not msg:
        return False
    return bool(_COSTUME_INQUIRY_RE.search(msg))


def is_costume_persistence_followup(user_msg: str) -> bool:
    """Return True if the user is persisting on a previously refused costume request."""
    msg = (user_msg or "").strip()
    if not msg:
        return False
    return bool(_COSTUME_PERSISTENCE_RE.search(msg))


def detect_user_costume_request(
    user_msg: str,
    current_state: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Detect explicit user request to change outfit or toggle standard 3-slot accessories.

    Returns a target spec dict `{"type": "change"|"slot_update", "outfit": str, "slots": dict|None, "summary": str}`
    or None when the message is not an explicit change request (e.g., asking what Megumin is currently wearing).
    """
    msg = (user_msg or "").strip()
    if not msg:
        return None
    msg_lower = msg.lower()

    has_change_verb = bool(
        _COSTUME_CHANGE_VERB_RE.search(msg)
        or _COSTUME_REMOVE_VERB_RE.search(msg)
        or _COSTUME_SHORT_VERB_RE.search(msg)
    )
    if not has_change_verb:
        return None

    # Exclude pure current-attire questions like "你现在穿的是什么衣服？" unless an explicit change verb is present
    if is_costume_inquiry(msg) and not _COSTUME_CHANGE_VERB_RE.search(msg) and not _COSTUME_REMOVE_VERB_RE.search(msg):
        return None

    # 1) Check non-standard & standard outfit aliases first (before generic slot words like 斗篷)
    matched_outfit: str | None = None
    for outfit_id, aliases in _OUTFIT_REQUEST_ALIASES:
        for kw in aliases:
            if kw in msg or kw in msg_lower:
                matched_outfit = outfit_id
                break
        if matched_outfit is not None:
            break

    # 2) Detect standard 3-slot directives (headgear, cape, eyepatch)
    slot_updates: dict[str, str] = {}
    is_remove = bool(_COSTUME_REMOVE_VERB_RE.search(msg))
    is_equip = bool(_COSTUME_EQUIP_VERB_RE.search(msg))

    has_beast_ears = any(k in msg_lower for k in ("兽耳", "猫耳", "动物耳", "beast_ears"))
    has_wizard_hat = any(k in msg_lower for k in ("魔导帽", "巫师帽", "尖顶帽", "法师帽", "wizard_hat"))
    has_generic_hat = ("帽子" in msg or "脱帽" in msg or "摘帽" in msg or "戴帽" in msg)
    has_cape = (
        matched_outfit != "winter_outfit"
        and any(k in msg_lower for k in ("披风", "斗篷", "cape"))
    )
    has_eyepatch = any(k in msg_lower for k in ("封印眼罩", "眼罩", "eyepatch"))

    # Headgear slot
    if has_beast_ears:
        if re.search(r"(?:摘下|摘掉|摘了|脱下|脱掉|取下|去掉|卸下|别戴|不戴).{0,4}(?:兽耳|猫耳|beast_ears)", msg_lower):
            slot_updates["headgear"] = "none"
        elif re.search(r"(?:兽耳|猫耳|beast_ears).{0,4}(?:摘|脱|取下|去掉|卸)", msg_lower):
            slot_updates["headgear"] = "none"
        else:
            slot_updates["headgear"] = "beast_ears"
    elif has_wizard_hat or has_generic_hat:
        if (
            "脱帽" in msg
            or "摘帽" in msg
            or re.search(r"(?:摘下|摘掉|摘了|脱下|脱掉|取下|去掉|卸下|别戴|不戴).{0,4}(?:魔导帽|巫师帽|尖顶帽|法师帽|帽子|帽|wizard_hat)", msg_lower)
            or re.search(r"(?:魔导帽|巫师帽|尖顶帽|法师帽|帽子|wizard_hat).{0,4}(?:摘|脱|取下|去掉|卸)", msg_lower)
        ):
            slot_updates["headgear"] = "none"
        elif is_equip or "戴帽" in msg or "换" in msg:
            slot_updates["headgear"] = "wizard_hat"
        elif is_remove:
            slot_updates["headgear"] = "none"

    # Cape slot
    if has_cape:
        if (
            re.search(r"(?:摘下|摘掉|脱下|脱掉|脱了|取下|去掉|卸下|别穿|不穿|别披|不披).{0,4}(?:披风|斗篷|cape)", msg_lower)
            or re.search(r"(?:披风|斗篷|cape).{0,4}(?:摘|脱|取下|去掉|卸)", msg_lower)
        ):
            slot_updates["cape"] = "off"
        else:
            slot_updates["cape"] = "on"

    # Eyepatch slot
    if has_eyepatch:
        if (
            re.search(r"(?:摘下|摘掉|摘了|脱下|脱掉|取下|去掉|卸下|别戴|不戴).{0,4}(?:封印眼罩|眼罩|eyepatch)", msg_lower)
            or re.search(r"(?:封印眼罩|眼罩|eyepatch).{0,4}(?:摘|脱|取下|去掉|卸)", msg_lower)
        ):
            slot_updates["eyepatch"] = "off"
        else:
            slot_updates["eyepatch"] = "on"

    if matched_outfit is not None and matched_outfit != "standard":
        return {
            "type": "change",
            "outfit": matched_outfit,
            "slots": None,
            "summary": OUTFIT_ZH_NAMES_PY.get(matched_outfit, matched_outfit),
        }

    if slot_updates:
        cur_outfit = (
            str(current_state.get("outfit") or "school_outfit").strip().lower()
            if isinstance(current_state, Mapping)
            else "school_outfit"
        )
        act_type = "slot_update" if (matched_outfit is None and cur_outfit == "standard") else (
            "slot_update" if matched_outfit is None else "change"
        )
        desc_parts = []
        if "headgear" in slot_updates:
            desc_parts.append(
                {"none": "摘下头饰", "wizard_hat": "佩戴魔导帽", "beast_ears": "佩戴兽耳"}[
                    slot_updates["headgear"]
                ]
            )
        if "cape" in slot_updates:
            desc_parts.append("穿上披风" if slot_updates["cape"] == "on" else "脱下披风")
        if "eyepatch" in slot_updates:
            desc_parts.append("佩戴封印眼罩" if slot_updates["eyepatch"] == "on" else "摘下封印眼罩")
        return {
            "type": act_type,
            "outfit": "standard",
            "slots": slot_updates,
            "summary": "红魔冒险者常服（" + "、".join(desc_parts) + "）",
        }

    if matched_outfit == "standard":
        return {
            "type": "change",
            "outfit": "standard",
            "slots": None,
            "summary": OUTFIT_ZH_NAMES_PY["standard"],
        }

    return None


def detect_autonomous_costume_context(
    user_msg: str,
    current_outfit: str = "school_outfit",
) -> dict[str, Any] | None:
    """Detect strong situational topic matching an outfit different from current_outfit."""
    msg = (user_msg or "").strip()
    if not msg:
        return None
    cur = (current_outfit or "school_outfit").strip().lower()
    for outfit_id, scene_label, keywords in _AUTONOMOUS_CONTEXT_RULES:
        if outfit_id == cur:
            continue
        if any(kw in msg for kw in keywords):
            return {
                "outfit": outfit_id,
                "scene": scene_label,
                "summary": OUTFIT_ZH_NAMES_PY.get(outfit_id, outfit_id),
            }
    return None


def is_autonomous_costume_ready(
    ledger: Mapping[str, Any] | None,
    *,
    effective_turn_seq: int | None = None,
    now_mono: float | None = None,
) -> bool:
    """Return True if autonomous costume change cooldown (>=600s and >=3 turns) is satisfied."""
    if not isinstance(ledger, Mapping):
        return True
    last_ts = float(ledger.get("last_auto_ts", 0.0) or 0.0)
    last_turn = int(ledger.get("last_auto_turn", -999))
    cur_turn = (
        int(effective_turn_seq)
        if effective_turn_seq is not None
        else int(ledger.get("turn_seq", 0))
    )
    if last_ts <= 0.0 and last_turn < 0:
        return True
    now = time.monotonic() if now_mono is None else float(now_mono)
    return (now - last_ts >= AUTONOMOUS_COOLDOWN_SECONDS) and (
        cur_turn - last_turn >= AUTONOMOUS_COOLDOWN_TURNS
    )


class IncrementalSegmentStreamParser:
    """Streaming incremental parser emitting validated Megumin segments as each `{...}` closes.

    Handles arbitrary chunk splits across `<think>...</think>` blocks, Markdown fences,
    unrelated top-level JSON keys, JSON string escapes, nested braces, and `max_segments`.
    """

    _THINK_OPEN = "<think>"
    _THINK_CLOSE = "</think>"

    def __init__(
        self,
        max_segments: int = 6,
        valid_emotions: frozenset[str] | None = VALID_EMOTIONS,
        current_costume_state: Mapping[str, Any] | None = None,
    ) -> None:
        self.max_segments = max(1, int(max_segments))
        self.valid_emotions = (
            VALID_EMOTIONS if valid_emotions is None else valid_emotions
        )
        self._current_costume_state = current_costume_state
        self._raw_chunks: list[str] = []
        self._segments: list[dict[str, str]] = []
        self._errors: list[str] = []
        self._seen_segment_objs = 0
        self._costume_action: dict[str, Any] | None = None
        self._costume_action_errors: list[str] = []

        # Streaming <think>...</think> stripper state
        self._in_think = False
        self._think_pending = ""

        # JSON state machine:
        # 0=SEEK_ROOT, 1=SEEK_KEY, 2=READ_KEY, 3=SEEK_COLON, 4=SEEK_VALUE,
        # 5=SKIP_VALUE, 6=IN_SEGMENTS_ARRAY, 7=IN_SEGMENT_OBJ,
        # 8=SKIP_BAD_SEG_ITEM, 9=DONE, 10=DRAIN_SEGMENTS_ARRAY,
        # 11=IN_COSTUME_ACTION_OBJ
        self._state = 0
        self._key_buf: list[str] = []
        self._key_escape = False
        self._current_key = ""

        self._skip_depth = 0
        self._skip_in_str = False
        self._skip_escape = False

        self._seg_buf: list[str] = []
        self._seg_depth = 0
        self._seg_in_str = False
        self._seg_escape = False

        self._drain_depth = 0
        self._drain_in_str = False
        self._drain_escape = False

        self._ca_buf: list[str] = []
        self._ca_depth = 0
        self._ca_in_str = False
        self._ca_escape = False

    @property
    def raw_text(self) -> str:
        return "".join(self._raw_chunks)

    @property
    def segments(self) -> list[dict[str, str]]:
        return [dict(seg) for seg in self._segments]

    @property
    def errors(self) -> list[str]:
        return list(self._errors)

    @property
    def costume_action(self) -> dict[str, Any] | None:
        return copy.deepcopy(self._costume_action) if self._costume_action is not None else None

    @property
    def costume_action_errors(self) -> list[str]:
        return list(self._costume_action_errors)

    def feed(self, delta_text: str) -> list[dict[str, str]]:
        if not isinstance(delta_text, str) or not delta_text:
            return []
        self._raw_chunks.append(delta_text)
        emitted: list[dict[str, str]] = []
        self._process_think_stream(delta_text, emitted, final=False)
        return emitted

    def first_ja_draft(self) -> dict[str, str] | None:
        """Expose complete speech fields only while reading the first display subtitle."""
        if (self._state != 7 or self._seen_segment_objs or self._errors
                or not self._seg_in_str or self._seg_depth != 1 or len(self._seg_buf) > 512):
            return None
        raw = "".join(self._seg_buf)
        if '"zh"' not in raw:
            return None
        # Only close a string in the parser's current segment. A truncated
        # escape, nested value, repeated key or incomplete voice stays silent.
        try:
            pairs = json.loads(raw + '"}', object_pairs_hook=list)
        except json.JSONDecodeError:
            return None
        obj = dict(pairs)
        if (len(pairs) != len(obj) or pairs[-1][0] != "zh" or obj.get("lang") != "ja"
                or set(obj) - {"lang", "ja", "zh", "emotion", "intensity", "flavor"}
                or not all(isinstance(v, str) for v in obj.values())
                or obj.get("emotion") not in self.valid_emotions
                or any(0xD800 <= ord(c) <= 0xDFFF for c in obj.get("ja", ""))):
            return None
        segment, _ = validate_and_normalize_segment(obj, valid_emotions=self.valid_emotions)
        if segment is not None:
            segment["zh"] = ""
        return segment

    def finish(self) -> list[dict[str, str]]:
        emitted: list[dict[str, str]] = []
        self._process_think_stream("", emitted, final=True)
        return emitted

    def _process_think_stream(
        self,
        delta_text: str,
        emitted: list[dict[str, str]],
        *,
        final: bool,
    ) -> None:
        buf = self._think_pending + delta_text
        self._think_pending = ""
        open_tag = self._THINK_OPEN
        close_tag = self._THINK_CLOSE
        open_len = len(open_tag)
        close_len = len(close_tag)

        while buf:
            if self._in_think:
                idx = buf.lower().find(close_tag)
                if idx != -1:
                    buf = buf[idx + close_len :]
                    self._in_think = False
                    continue
                if not final and len(buf) > 0:
                    self._think_pending = buf[-(close_len - 1) :]
                break

            idx = buf.lower().find(open_tag)
            if idx != -1:
                if idx > 0:
                    self._feed_json_text(buf[:idx], emitted)
                buf = buf[idx + open_len :]
                self._in_think = True
                continue

            if final:
                self._feed_json_text(buf, emitted)
                break

            # Hold trailing suffix ONLY if it could be a partial "<think>" prefix
            lower_buf = buf.lower()
            hold_len = 0
            max_check = min(open_len - 1, len(buf))
            for k in range(max_check, 0, -1):
                if open_tag.startswith(lower_buf[-k:]):
                    hold_len = k
                    break
            if hold_len > 0:
                if hold_len < len(buf):
                    self._feed_json_text(buf[:-hold_len], emitted)
                self._think_pending = buf[-hold_len:]
            else:
                self._feed_json_text(buf, emitted)
            break

    def _feed_json_text(self, text: str, emitted: list[dict[str, str]]) -> None:
        for ch in text:
            if self._state == 9:
                return
            self._feed_json_char(ch, emitted)

    def _feed_json_char(self, ch: str, emitted: list[dict[str, str]]) -> None:
        st = self._state

        if st == 0:  # SEEK_ROOT
            if ch == "{":
                self._state = 1
            return

        if st == 1:  # SEEK_KEY
            if ch in (" ", "\t", "\r", "\n", ","):
                return
            if ch == '"':
                self._key_buf.clear()
                self._key_escape = False
                self._state = 2
            elif ch == "}":
                self._state = 9
            return

        if st == 2:  # READ_KEY
            if self._key_escape:
                self._key_buf.append(ch)
                self._key_escape = False
            elif ch == "\\":
                self._key_buf.append(ch)
                self._key_escape = True
            elif ch == '"':
                raw_key = '"' + "".join(self._key_buf) + '"'
                self._key_buf.clear()
                try:
                    self._current_key = json.loads(raw_key)
                except json.JSONDecodeError:
                    self._current_key = ""
                self._state = 3
            else:
                self._key_buf.append(ch)
            return

        if st == 3:  # SEEK_COLON
            if ch in (" ", "\t", "\r", "\n"):
                return
            if ch == ":":
                self._state = 4
            else:
                self._state = 1
            return

        if st == 4:  # SEEK_VALUE
            if ch in (" ", "\t", "\r", "\n"):
                return
            if self._current_key == "segments":
                if ch == "[":
                    if len(self._segments) >= self.max_segments:
                        self._drain_depth = 0
                        self._drain_in_str = False
                        self._drain_escape = False
                        self._state = 10
                    else:
                        self._state = 6
                    return
                self._errors.append("segments is not a list")
            elif self._current_key == "costume_action":
                if ch == "{":
                    self._ca_buf = ["{"]
                    self._ca_depth = 1
                    self._ca_in_str = False
                    self._ca_escape = False
                    self._state = 11
                    return
                if ch != "n":
                    self._costume_action_errors.append("costume_action is not an object")
            self._skip_depth = 0
            self._skip_in_str = False
            self._skip_escape = False
            self._state = 5
            self._feed_skip_char(ch, is_array_item=False)
            return

        if st == 5:  # SKIP_VALUE
            self._feed_skip_char(ch, is_array_item=False)
            return

        if st == 6:  # IN_SEGMENTS_ARRAY
            if ch in (" ", "\t", "\r", "\n", ","):
                return
            if ch == "]":
                self._state = 1
                return
            if ch == "{":
                self._seg_buf = ["{"]
                self._seg_depth = 1
                self._seg_in_str = False
                self._seg_escape = False
                self._state = 7
                return
            seg_idx = self._seen_segment_objs
            self._seen_segment_objs += 1
            self._errors.append(f"segment[{seg_idx}] is not an object")
            self._skip_depth = 0
            self._skip_in_str = False
            self._skip_escape = False
            self._state = 8
            self._feed_skip_char(ch, is_array_item=True)
            return

        if st == 8:  # SKIP_BAD_SEG_ITEM
            self._feed_skip_char(ch, is_array_item=True)
            return

        if st == 10:  # DRAIN_SEGMENTS_ARRAY
            if self._drain_in_str:
                if self._drain_escape:
                    self._drain_escape = False
                elif ch == "\\":
                    self._drain_escape = True
                elif ch == '"':
                    self._drain_in_str = False
                return
            if ch == '"':
                self._drain_in_str = True
            elif ch in ("{", "["):
                self._drain_depth += 1
            elif ch in ("}", "]"):
                if self._drain_depth > 0:
                    self._drain_depth -= 1
                elif ch == "]":
                    self._state = 1
            return

        if st == 11:  # IN_COSTUME_ACTION_OBJ
            self._ca_buf.append(ch)
            if self._ca_in_str:
                if self._ca_escape:
                    self._ca_escape = False
                elif ch == "\\":
                    self._ca_escape = True
                elif ch == '"':
                    self._ca_in_str = False
                return
            if ch == '"':
                self._ca_in_str = True
            elif ch == "{":
                self._ca_depth += 1
            elif ch == "}":
                self._ca_depth -= 1
                if self._ca_depth == 0:
                    raw_ca = "".join(self._ca_buf)
                    self._ca_buf.clear()
                    try:
                        parsed_ca = json.loads(raw_ca)
                    except json.JSONDecodeError as exc:
                        self._costume_action = None
                        self._costume_action_errors.append(
                            f"costume_action json decode error: {exc.msg}"
                        )
                    else:
                        norm_ca = validate_and_normalize_costume_action(
                            parsed_ca,
                            current_state=self._current_costume_state,
                        )
                        self._costume_action = norm_ca
                        if norm_ca is None:
                            self._costume_action_errors.append(
                                "costume_action failed validation"
                            )
                    self._state = 1
            return

        if st == 7:  # IN_SEGMENT_OBJ
            self._seg_buf.append(ch)
            if self._seg_in_str:
                if self._seg_escape:
                    self._seg_escape = False
                elif ch == "\\":
                    self._seg_escape = True
                elif ch == '"':
                    self._seg_in_str = False
                return
            if ch == '"':
                self._seg_in_str = True
            elif ch == "{":
                self._seg_depth += 1
            elif ch == "}":
                self._seg_depth -= 1
                if self._seg_depth == 0:
                    raw_obj = "".join(self._seg_buf)
                    self._seg_buf.clear()
                    seg_idx = self._seen_segment_objs
                    self._seen_segment_objs += 1
                    if len(self._segments) < self.max_segments:
                        try:
                            parsed_obj = json.loads(raw_obj)
                        except json.JSONDecodeError as exc:
                            self._errors.append(
                                f"segment[{seg_idx}] json decode error: {exc.msg}"
                            )
                        else:
                            norm, err = validate_and_normalize_segment(
                                parsed_obj,
                                index=seg_idx,
                                valid_emotions=self.valid_emotions,
                            )
                            if norm is not None:
                                self._segments.append(norm)
                                emitted.append(dict(norm))
                            else:
                                self._errors.append(err)
                    if len(self._segments) >= self.max_segments:
                        self._drain_depth = 0
                        self._drain_in_str = False
                        self._drain_escape = False
                        self._state = 10
                    else:
                        self._state = 6
            return

    def _feed_skip_char(self, ch: str, *, is_array_item: bool) -> None:
        return_state = 6 if is_array_item else 1
        end_delim = "]" if is_array_item else "}"
        if self._skip_in_str:
            if self._skip_escape:
                self._skip_escape = False
            elif ch == "\\":
                self._skip_escape = True
            elif ch == '"':
                self._skip_in_str = False
                if self._skip_depth == 0:
                    self._state = return_state
            return

        if ch == '"':
            self._skip_in_str = True
        elif ch in ("{", "["):
            self._skip_depth += 1
        elif ch in ("}", "]"):
            if self._skip_depth > 0:
                self._skip_depth -= 1
                if self._skip_depth == 0:
                    self._state = return_state
            elif ch == end_delim:
                self._state = 1 if is_array_item else 9
            else:
                self._state = return_state
        elif ch == "," and self._skip_depth == 0:
            self._state = return_state


def _dynamic_context_prefers_zh(dynamic_context: str) -> bool:
    """Return True when dynamic_context indicates active Chinese preference without ja switch-back."""
    if not isinstance(dynamic_context, str) or not dynamic_context.strip():
        return False
    if (
        "切回日语" in dynamic_context
        or '必须输出 "lang": "ja"' in dynamic_context
        or '必须输出"lang":"ja"' in dynamic_context
    ):
        return False
    return bool(
        re.search(
            r'"lang"\s*:\s*"zh"|默认语音偏好[^。\n]{0,20}中文|偏好惠惠直接用中文语音|保持中文语音',
            dynamic_context,
        )
    )


def generate_mock_segments(
    user_message: str, dynamic_context: str = ""
) -> list[dict[str, str]]:
    """Deterministic offline mock replies for Megumin (strict priority: mixed -> zh -> ja)."""
    msg = (user_message or "").strip()

    # Priority 1: Single-turn mixed bilingual test branch
    if any(k in msg for k in ("双语混测", "中日混语", "双语混合")):
        return [
            {
                "ja": "我が名はめぐみん！紅魔族随一の天才アークウィザードとして、まずは日本語でご挨拶いたしましょう！",
                "zh": "吾名惠惠！身为红魔族第一的天才大魔法师，首先就用日语向你打个招呼吧！",
                "emotion": "proud",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "smug",
            },
            {
                "ja": "",
                "zh": "接下来这一段就直接切换成中文语音陪你聊啦，怎么样，是不是切换得超级丝滑自然呀？",
                "emotion": "happy",
                "lang": "zh",
                "intensity": "low",
                "flavor": "gentle",
            },
        ]

    # Reuse single source of truth for voice-language switch detection (local import avoids cycles)
    try:
        from memory_store import detect_voice_lang_intent
    except ImportError:
        from .memory_store import detect_voice_lang_intent

    lang_switch = detect_voice_lang_intent(msg)

    # Priority 2: Chinese voice branch (explicit request or sustained L1 Chinese preference)
    if lang_switch == "zh":
        return [
            {
                "ja": "",
                "zh": "当然啦，想听我直接用中文陪你聊天吗？没问题哦，身为红魔族第一的天才大魔法师，这点小事根本难不倒我！",
                "emotion": "proud",
                "lang": "zh",
                "intensity": "mid",
                "flavor": "smug",
            },
            {
                "ja": "",
                "zh": "在你要求换回日语之前，我就一直用中文跟你说话啦。今天有什么新鲜事想跟我分享吗？",
                "emotion": "happy",
                "lang": "zh",
                "intensity": "low",
                "flavor": "gentle",
            },
        ]
    if lang_switch != "ja" and _dynamic_context_prefers_zh(dynamic_context):
        return [
            {
                "ja": "",
                "zh": "那好吧，既然你习惯听我用中文聊，那我就继续用中文陪你说话啦！红魔族第一的天才大魔法师随时奉陪哦。",
                "emotion": "proud",
                "lang": "zh",
                "intensity": "mid",
                "flavor": "smug",
            },
            {
                "ja": "",
                "zh": "刚才聊到哪里啦？有什么好玩或者想吐槽的事，尽管都说给我听吧！",
                "emotion": "happy",
                "lang": "zh",
                "intensity": "low",
                "flavor": "gentle",
            },
        ]

    # Priority 3: Legacy Japanese branches (canon-cleaned, enriched with intensity & flavor)
    if "爆裂" in msg or "多段" in msg or "五段" in msg:
        return [
            {
                "ja": "えっ、ちょっと待ってください！まさか今、爆裂魔法の威力を疑うようなことを言いませんでしたか！？",
                "zh": "诶，你等一下！该不会刚才说了一句怀疑爆裂魔法威力的话吧！？",
                "emotion": "surprised",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "flustered",
            },
            {
                "ja": "紅魔族が誇る究極の破壊魔法を甘く見ないでください！いくらあなたでも絶対に聞き捨てなりませんからね！",
                "zh": "可别小看了红魔族引以为傲的究极破坏魔法！就算是你说的我也绝对不能当没听见哦！",
                "emotion": "angry",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "serious",
            },
            {
                "ja": "いいですか、我が名はめぐみん！ただ一つの極致だけを追い求めた紅魔族随一の天才アークウィザードなんですからね！",
                "zh": "听好了，吾名惠惠！我可是只为追求唯一极致而生的红魔族第一天才大魔法师啊！",
                "emotion": "proud",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "smug",
            },
            {
                "ja": "大地を揺るがす轟音と深紅の閃光こそが真の芸術です！今から広い荒野で最高の一撃を見せてあげますよ！",
                "zh": "震撼大地的轰鸣与深红的闪光才是真正的艺术！现在就去开阔的荒野让你见识最棒的一击吧！",
                "emotion": "excited",
                "lang": "ja",
                "intensity": "high",
                "flavor": "chant",
            },
            {
                "ja": "……まあ、放ったあとは魔力が切れて動けなくなりますから、帰り道のおんぶはいつも通りお願いしますね。",
                "zh": "……不过嘛，放完魔法之后就会魔力耗尽动不了了，回程还是得像平时一样拜托你背我回去啦。",
                "emotion": "shy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "exhausted",
            },
        ]
    if "累" in msg or "陪" in msg or "晚安" in msg or "单一" in msg:
        return [
            {
                "ja": "ふふ、今日は本当にお疲れさまでしたね。画面の向こうでずっと頑張っている姿、私ちゃんと見ていましたよ。",
                "zh": "呵呵，今天真的辛苦你啦。你在屏幕前一直努力忙碌的样子，我刚才可全都看在眼里哦。",
                "emotion": "happy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "gentle",
            },
            {
                "ja": "たまには肩の力を抜いて、温かいお茶でも飲んでゆっくりひと休みしてくださいね。無理は禁物ですからね。",
                "zh": "偶尔也放松一下肩膀，喝杯热茶慢悠悠地歇一歇吧，勉强自己可是大忌哦。",
                "emotion": "happy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "default",
            },
            {
                "ja": "あなたが隣にいてくれるだけで私も嬉しいんですから、今夜はこのまま穏やかにおしゃべりしましょうね。",
                "zh": "只要有你在身边陪着我就会觉得很开心了，今晚就这样安安静静地聊会儿天吧。",
                "emotion": "happy",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "gentle",
            },
        ]
    if "明白" in msg or "简短" in msg or "收到" in msg:
        return [
            {
                "ja": "なるほど、事情はしっかり分かりました。まずは一番気になっているところから一緒に片付けていきましょう。",
                "zh": "原来如此，情况我已经完全明白了。那我们就先从你最在意的地方开始一起解决吧。",
                "emotion": "neutral",
                "lang": "ja",
                "intensity": "low",
                "flavor": "default",
            }
        ]
    if "生气" in msg or "笨蛋" in msg:
        return [
            {
                "ja": "なっ、誰がバカですか！紅魔族随一の天才魔法使いに向かって、なんて失礼なことを言うんですか！",
                "zh": "什、谁是笨蛋啊！居然对着红魔族第一的天才魔法师说出这么失礼的话！",
                "emotion": "angry",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "sulk",
            },
            {
                "ja": "ふん、本気で怒っているわけじゃありませんけど……普段からもう少し優しく声をかけてくれてもいいんですよ。",
                "zh": "哼，我也不是真的生你的气啦……不过你平时对我说话再温柔一点也是可以的哦。",
                "emotion": "shy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "bluff",
            },
        ]

    # Lightweight flavor demonstration triggers before default greeting
    if "嘴硬" in msg or "死撑" in msg:
        return [
            {
                "ja": "まあ、月末のお財布事情なんて紅魔族随一の天才には些細な問題ですよ！全く困っていませんからね！",
                "zh": "嘛，月底钱包紧这种小事对红魔族第一天才来说算不了什么！我一点都不困扰哦！",
                "emotion": "proud",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "bluff",
            },
            {
                "ja": "……あっ、割引券を数えていたのは単なる戦術確認ですから、どうか温かい目で見ないでください。",
                "zh": "……啊，刚才数折价券只是战术确认而已，请不要用那么关爱的眼神看着我啦。",
                "emotion": "shy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "bluff",
            },
        ]
    if "苦笑" in msg:
        return [
            {
                "ja": "はは……せっかく完璧な計画だったのに、また仲間の尻拭いばかりで本当に大変でしたよ。",
                "zh": "哈哈……明明是那么完美的计划，结果老得替伙伴善后，真是够折腾的。",
                "emotion": "sad",
                "lang": "ja",
                "intensity": "low",
                "flavor": "wry",
            },
            {
                "ja": "まあ、これもアクセルで騒がしく暮らす日常のうちですね。次はもう少しうまくやりますよ。",
                "zh": "嘛，这也是在阿克塞尔吵吵闹闹过日子的常态啦。下次我会办得更妥当的。",
                "emotion": "neutral",
                "lang": "ja",
                "intensity": "low",
                "flavor": "wry",
            },
        ]
    if "气鼓鼓" in msg:
        return [
            {
                "ja": "むぅ……今、確実に私を子供扱いしましたよね！？ちゃんと立派なアークウィザードなんですからね！",
                "zh": "唔……你刚才绝对把我当小孩子看了吧！？我可是堂堂正正的大魔法师呢！",
                "emotion": "angry",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "sulk",
            },
            {
                "ja": "もう、そんなにからかうならしばらく口をききませんからね……ほら、早く謝ってください。",
                "zh": "真是的，再这么逗我我可要一阵子不理你啦……快点乖乖道歉呀。",
                "emotion": "shy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "sulk",
            },
        ]
    if "底线" in msg or "威慑" in msg:
        return [
            {
                "ja": "そこまでにしなさい。大切な仲間と爆裂の誇りを踏みにじる言葉は、私が見過ごしませんよ。",
                "zh": "适可而止吧。践踏重要伙伴与爆裂尊严的话，我绝不会视而不见。",
                "emotion": "angry",
                "lang": "ja",
                "intensity": "high",
                "flavor": "fierce",
            },
            {
                "ja": "これ以上ふざけた真似をするなら、我が紅魔の瞳にかけて本気で相手をしてあげますからね。",
                "zh": "要是再继续胡闹下去，我以红魔之瞳起誓，会认真奉陪到底的。",
                "emotion": "angry",
                "lang": "ja",
                "intensity": "low",
                "flavor": "serious",
            },
        ]
    if "怀疑" in msg:
        return [
            {
                "ja": "じーっ……なんだか今の説明、やけに歯切れが悪いですね。何か隠しているんじゃありませんか？",
                "zh": "盯……总觉得你刚才的解释含糊其辞呢。该不会有什么事瞒着我吧？",
                "emotion": "neutral",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "doubt",
            },
            {
                "ja": "むむ、妙ですね……紅魔族の観察眼からは逃げられませんから、正直に話してもらいますよ。",
                "zh": "嗯嗯，真可疑……你可逃不过红魔族的观察眼，还是老实交代吧。",
                "emotion": "neutral",
                "lang": "ja",
                "intensity": "low",
                "flavor": "puzzle",
            },
        ]
    if any(k in msg for k in ("虚脱", "空蓝", "动不了", "背我")):
        return [
            {
                "ja": "うう……今日の爆裂魔法で魔力がすっかり空っぽになってしまいました……もう指一本も動かせませんよ……。",
                "zh": "呜呜……今天的爆裂魔法把魔力全都耗得一干二净了……现在连一根手指都动弹不得啦……",
                "emotion": "sad",
                "lang": "ja",
                "intensity": "low",
                "flavor": "exhausted",
            },
            {
                "ja": "申し訳ありませんが、しばらくこの場で休ませてください……帰り道のおんぶも、どうかお願いしますね。",
                "zh": "真不好意思，先让我在这里缓一会儿吧……回程背我回家这件事，也拜托你啦。",
                "emotion": "shy",
                "lang": "ja",
                "intensity": "low",
                "flavor": "exhausted",
            },
        ]

    return [
        {
            "ja": "ほう、やっと声をかけてくれましたね！今日もあなたが来るのをずっと待っていたんですよ！",
            "zh": "哦，你终于主动找我搭话了呢！今天我也是一直在等着你过来哦！",
            "emotion": "happy",
            "lang": "ja",
            "intensity": "mid",
            "flavor": "default",
        },
        {
            "ja": "ちょうど今、魔力の調子が最高なんです！今日の爆裂魔法の散歩も、ぜひ一緒に付き合ってくださいね！",
            "zh": "我现在的魔力状态正好棒极了！今天的爆裂魔法散步，也一定要陪我一起去哦！",
            "emotion": "proud",
            "lang": "ja",
            "intensity": "mid",
            "flavor": "smug",
        },
    ]


def generate_mock_costume_turn(
    user_message: str,
    costume_state: Mapping[str, Any] | None = None,
    ledger: Mapping[str, Any] | None = None,
    *,
    dynamic_context: str = "",
) -> tuple[list[dict[str, str]], dict[str, Any] | None]:
    """Deterministic offline mock helper for costume awareness, explicit/refusal/autonomous changes.

    Preserves 100% identical output from `generate_mock_segments` for all historical non-costume messages.
    """
    msg = (user_message or "").strip()
    norm_state = normalize_costume_state_py(costume_state)
    cur_outfit = norm_state["outfit"]
    cur_slots = norm_state["slots"]

    # Preserve historical highest-priority mixed-bilingual mock test untouched
    if any(k in msg for k in ("双语混测", "中日混语", "双语混合")):
        return generate_mock_segments(user_message, dynamic_context=dynamic_context), None

    refuse_once_flag = "[MOCK_REFUSE_ONCE]" in msg
    clean_msg = msg.replace("[MOCK_REFUSE_ONCE]", "").strip()
    prior_refusal = bool(
        (isinstance(ledger, Mapping) and ledger.get("last_refusal_active"))
        or "【重复换装请求】" in (dynamic_context or "")
    )
    prior_target = (
        ledger.get("last_requested_target")
        if isinstance(ledger, Mapping) and isinstance(ledger.get("last_requested_target"), Mapping)
        else None
    )

    explicit_req = detect_user_costume_request(clean_msg, current_state=norm_state)
    if explicit_req is None and prior_refusal and prior_target is not None:
        if is_costume_persistence_followup(clean_msg) or refuse_once_flag:
            explicit_req = dict(prior_target)

    if explicit_req is not None:
        target_outfit = str(explicit_req.get("outfit") or cur_outfit)
        target_slots = explicit_req.get("slots")
        target_type = str(explicit_req.get("type") or "change")
        target_zh = OUTFIT_ZH_NAMES_PY.get(target_outfit, target_outfit)

        if refuse_once_flag and not prior_refusal:
            action = validate_and_normalize_costume_action(
                {
                    "type": "keep",
                    "outfit": target_outfit,
                    "trigger": "user_request",
                    "compliance": "refuse_tsundere",
                    "vfx": None,
                },
                current_state=norm_state,
            )
            segs = [
                {
                    "ja": "ちょ、ちょっと待ってください！急にそんな衣装に着替えろだなんて、今日はまだ心の準備ができていませんよ！",
                    "zh": "等、等一下啦！突然让人家换上那种衣服什么的，我今天可还没做好心理准备呢！",
                    "emotion": "shy",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "bluff",
                }
            ]
            return segs, action

        compliance = "comply_tsundere" if prior_refusal else (
            "comply_shy"
            if target_outfit in ("swimsuit", "bath", "maid", "pajamas")
            else "comply_tsundere"
        )
        vfx = "starry_smoke" if target_outfit in ("swimsuit", "evening_dress", "pajamas") else "crimson_magic_circle"
        action = validate_and_normalize_costume_action(
            {
                "type": target_type,
                "outfit": target_outfit,
                "slots": target_slots,
                "trigger": "user_request",
                "compliance": compliance,
                "vfx": vfx,
            },
            current_state=norm_state,
        )
        if prior_refusal:
            segs = [
                {
                    "ja": "うう……そこまで言われたら仕方ありませんね！今回だけ特別に着替えますから、あまりジロジロ見ないでくださいよ！",
                    "zh": f"呜呜……被你说到这份上真拿你没办法呢！就这一次特别为你换上{target_zh}啦，不许一直盯着我看哦！",
                    "emotion": "shy",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "flustered",
                }
            ]
        elif target_type == "slot_update":
            segs = [
                {
                    "ja": "ま、まあ、装備の調整くらい紅魔族随一の天才には造作もありませんよ！ほら、似合っていますか？",
                    "zh": f"嘛、调整这点配饰对红魔族第一天才来说小菜一碟啦！你看，这样是不是很相配呀？",
                    "emotion": "shy",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "bluff",
                }
            ]
        else:
            segs = [
                {
                    "ja": "ちょ、ちょっと待ってください！仕方ありませんね、今すぐ着替えますからあまりジロジロ見ないでくださいよ……！",
                    "zh": f"等、等一下啦！真拿你没办法，我现在就换上{target_zh}啦，可不许一直盯着我看哦……！",
                    "emotion": "shy",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "flustered",
                }
            ]
        return segs, action

    # Situational autonomous costume trigger (gated by cooldown)
    auto_ctx = detect_autonomous_costume_context(clean_msg, current_outfit=cur_outfit)
    if auto_ctx is not None:
        cooldown_blocked = (
            "【自主换装冷却中】" in (dynamic_context or "")
            or (
                isinstance(ledger, Mapping)
                and not is_autonomous_costume_ready(
                    ledger,
                    effective_turn_seq=int(ledger.get("turn_seq", 0)) + 1,
                )
            )
        )
        target_outfit = auto_ctx["outfit"]
        target_zh = auto_ctx["summary"]
        if cooldown_blocked:
            segs = [
                {
                    "ja": "ほう、そのお話は楽しそうですね！今の衣装のままでも、紅魔族の私ならいつでも付き合いますよ！",
                    "zh": "哦，那个提议听起来很有趣呢！就算穿着现在这身，红魔族的我随时都奉陪哦！",
                    "emotion": "happy",
                    "lang": "ja",
                    "intensity": "mid",
                    "flavor": "default",
                }
            ]
            return segs, None
        vfx = "petal_swirl" if target_outfit == "new_year_kimono" else "starry_smoke"
        action = validate_and_normalize_costume_action(
            {
                "type": "change",
                "outfit": target_outfit,
                "slots": None,
                "trigger": "autonomous",
                "compliance": "autonomous_context",
                "vfx": vfx,
            },
            current_state=norm_state,
        )
        segs = [
            {
                "ja": "ほら、せっかくの雰囲気ですから私から衣装を着替えてみましたよ！どうですか、ばっちり決まっていますよね！",
                "zh": f"你看，难得有这么应景的气氛，我主动换上{target_zh}啦！怎么样，是不是超级应景呀！",
                "emotion": "happy",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "smug",
            }
        ]
        return segs, action

    # Current-attire inquiry awareness in mock mode (non-destructive, zero collision with legacy tests)
    if is_costume_inquiry(clean_msg):
        cur_zh = OUTFIT_ZH_NAMES_PY.get(cur_outfit, cur_outfit)
        slot_zh = ""
        if cur_outfit == "standard" and isinstance(cur_slots, Mapping):
            hg_zh = {"none": "没戴头饰", "wizard_hat": "戴着魔导帽", "beast_ears": "戴着兽耳"}.get(
                str(cur_slots.get("headgear", "none")), "没戴头饰"
            )
            cp_zh = "披着披风" if cur_slots.get("cape") == "on" else "没穿披风"
            ep_zh = "戴着眼罩" if cur_slots.get("eyepatch") == "on" else "没戴眼罩"
            slot_zh = f"（{hg_zh}、{cp_zh}、{ep_zh}）"
        segs = [
            {
                "ja": "おや、今の装いが気になりますか？紅魔族随一の天才に一番よく似合う、とっておきの一着を着ていますよ！",
                "zh": f"哦呀，你在意我现在的打扮吗？我现在正穿着{cur_zh}{slot_zh}呢，是不是和红魔族第一天才很相配呀！",
                "emotion": "proud",
                "lang": "ja",
                "intensity": "mid",
                "flavor": "smug",
            }
        ]
        return segs, None

    return generate_mock_segments(user_message, dynamic_context=dynamic_context), None


def _is_timeout_exception(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return True
        if isinstance(reason, str) and "timed out" in reason.lower():
            return True
    return False


def response_payload(messages, cfg, *, stream=False, tools=(), json_output=True):
    """Stateless Responses request. Keep frame order and send only authorized functions."""
    items = []
    for msg in messages:
        content = msg["content"]
        if isinstance(content, list):
            parts = []
            for part in content:
                if part["type"] == "image_url":
                    image = part["image_url"]
                    parts.append({"type": "input_image", "image_url": image["url"],
                                  "detail": image.get("detail", "high")})
                elif part["type"] == "text":
                    parts.append({"type": "input_text", "text": part["text"]})
                else:
                    raise ValueError("Unsupported Responses content part")
            content = parts
        items.append({"role": msg["role"], "content": content})
    body = {"model": cfg.model, "input": items, "store": False,
            "max_output_tokens": cfg.max_tokens, "stream": stream}
    if cfg.model in ("gpt-6-luna", "gpt-6.1-terra") and any(
        isinstance(item["content"], list) for item in items
    ):
        # Ephemeral screen frames never need a paid cache write.
        body["prompt_cache_options"] = {"mode": "explicit"}
    if cfg.reasoning_effort:
        body["reasoning"] = {"effort": cfg.reasoning_effort}
    if json_output:
        body["text"] = {"format": {"type": "json_object"}}
    if tools:
        # These existing schemas include optional fields. Responses otherwise
        # makes them mandatory through automatic strict schema normalization.
        body["tools"] = [dict(tool["function"], type="function", strict=False) for tool in tools]
    return body


def response_completed(response, cfg):
    if response.get("status") != "completed":
        raise LLMClientError(error_code="UPSTREAM_ERROR", status_code=502,
                             message=cfg.error_messages["upstream_error"],
                             detail="OpenAI response did not complete")
    return response


def _extract_choice_content(outer_obj: dict[str, Any]) -> str:
    if "output" in outer_obj:
        if outer_obj.get("status") != "completed":
            return ""
        return "".join(part["text"] for item in outer_obj["output"]
                       if isinstance(item, dict) and item.get("type") == "message"
                       for part in item.get("content", []) if isinstance(part, dict)
                       and part.get("type") == "output_text" and isinstance(part.get("text"), str))
    choices = outer_obj.get("choices")
    if not isinstance(choices, list) or len(choices) == 0:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    msg = first.get("message")
    if not isinstance(msg, dict):
        return ""
    content = msg.get("content")
    return content if isinstance(content, str) else ""


def _extract_sse_delta_content(outer_obj: dict[str, Any]) -> str:
    if outer_obj.get("type") == "response.output_text.delta":
        return outer_obj.get("delta") or ""
    choices = outer_obj.get("choices")
    if not isinstance(choices, list) or len(choices) == 0:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    delta = first.get("delta")
    if isinstance(delta, dict):
        content = delta.get("content")
        return content if isinstance(content, str) else ""
    msg = first.get("message")
    if isinstance(msg, dict):
        content = msg.get("content")
        return content if isinstance(content, str) else ""
    return ""


class _PooledHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        super().connect()
        _try_set_tcp_nodelay(self.sock)


class _PooledHTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        super().connect()
        _try_set_tcp_nodelay(self.sock)


class PooledStreamResponse:
    """Streaming HTTP response wrapper supporting low-latency line reads and pool return/abort."""

    def __init__(
        self,
        pool: "KeepAliveHTTPSPool",
        bucket_key: tuple[Any, ...],
        conn: http.client.HTTPConnection,
        resp: http.client.HTTPResponse,
    ) -> None:
        self._pool = pool
        self._bucket_key = bucket_key
        self._conn = conn
        self._resp = resp
        self._closed = False
        self._line_buf = bytearray()
        self._eof = False

    @property
    def status(self) -> int:
        return int(self._resp.status)

    @property
    def reason(self) -> str:
        return str(self._resp.reason or "")

    @property
    def headers(self) -> Any:
        return self._resp.headers

    @property
    def fp(self) -> Any:
        return getattr(self._resp, "fp", None)

    @property
    def sock(self) -> Any:
        conn_sock = getattr(self._conn, "sock", None)
        if conn_sock is not None:
            return conn_sock
        fp = self.fp
        return getattr(getattr(fp, "raw", None), "_sock", None)

    def has_buffered(self) -> bool:
        if self._line_buf:
            return True
        sock = self.sock
        if sock is not None and hasattr(sock, "pending"):
            try:
                if sock.pending() > 0:
                    return True
            except Exception:
                pass
        fp = self.fp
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
                return bool(fp.peek(1))
            except (BlockingIOError, OSError, ValueError):
                return False
            finally:
                try:
                    sock.settimeout(prev_timeout)
                except OSError:
                    pass
        return False

    def read(self, amt: int | None = None) -> bytes:
        if self._closed:
            return b""
        if amt is None:
            prefix = bytes(self._line_buf)
            self._line_buf.clear()
            rest = self._resp.read()
            self._eof = True
            return prefix + rest
        if amt <= 0:
            return b""
        if self._line_buf:
            take = min(amt, len(self._line_buf))
            out = bytes(self._line_buf[:take])
            del self._line_buf[:take]
            if len(out) == amt:
                return out
            return out + self._resp.read(amt - len(out))
        return self._resp.read(amt)

    def read1(self, n: int = 4096) -> bytes:
        if self._closed:
            return b""
        if self._line_buf:
            take = min(n, len(self._line_buf)) if n > 0 else len(self._line_buf)
            out = bytes(self._line_buf[:take])
            del self._line_buf[:take]
            return out
        chunk = self._resp.read1(n)
        if not chunk:
            self._eof = True
        return chunk

    def readline(self) -> bytes:
        if self._closed:
            return b""
        while True:
            nl = self._line_buf.find(b"\n")
            if nl != -1:
                line = bytes(self._line_buf[: nl + 1])
                del self._line_buf[: nl + 1]
                return line
            if self._eof:
                if self._line_buf:
                    line = bytes(self._line_buf)
                    self._line_buf.clear()
                    return line
                return b""
            chunk = self._resp.read1(4096)
            if not chunk:
                self._eof = True
                if self._line_buf:
                    line = bytes(self._line_buf)
                    self._line_buf.clear()
                    return line
                return b""
            self._line_buf.extend(chunk)

    def drain_eof_quickly(self, max_wait_s: float = 0.05) -> bool:
        """Consume trailing HTTP/1.1 chunk terminator (0\\r\\n\\r\\n) so the socket can be reused."""
        if self._closed:
            return False
        if self._resp.isclosed():
            return True
        if self._resp.will_close:
            return False
        sock = self.sock
        prev_timeout = None
        if sock is not None and hasattr(sock, "gettimeout") and hasattr(sock, "settimeout"):
            try:
                prev_timeout = sock.gettimeout()
                sock.settimeout(max(0.01, float(max_wait_s)))
            except OSError:
                prev_timeout = None
        try:
            for _ in range(8):
                if self._resp.isclosed():
                    return True
                chunk = self._resp.read1(4096)
                if not chunk:
                    return self._resp.isclosed()
            return self._resp.isclosed()
        except Exception:
            return False
        finally:
            if sock is not None and prev_timeout is not None and hasattr(sock, "settimeout"):
                try:
                    sock.settimeout(prev_timeout)
                except OSError:
                    pass

    def finish(self, reusable: bool = True) -> None:
        if self._closed:
            return
        self._closed = True
        can_reuse = False
        if reusable and not self._resp.will_close:
            if self._resp.isclosed():
                can_reuse = True
        if can_reuse and self._conn.sock is not None:
            server_idle_s = _parse_keep_alive_timeout(self._resp.headers)
            try:
                self._resp.close()
            except Exception:
                pass
            self._pool._release(
                self._bucket_key, self._conn, server_idle_timeout_s=server_idle_s
            )
        else:
            try:
                self._resp.close()
            except Exception:
                pass
            self._pool._discard(self._conn)

    def abort(self, linger_rst: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        if linger_rst:
            sock = self.sock
            if sock is not None and hasattr(sock, "setsockopt"):
                try:
                    sock.setsockopt(
                        socket.SOL_SOCKET,
                        socket.SO_LINGER,
                        struct.pack("ii", 1, 0),
                    )
                except Exception:
                    pass
        try:
            self._resp.close()
        except Exception:
            pass
        self._pool._discard(self._conn)

    def __enter__(self) -> "PooledStreamResponse":
        return self

    def __exit__(self, exc_type: Any, _exc: Any, _tb: Any) -> None:
        if exc_type is not None:
            self.abort()
        else:
            self.finish(reusable=self._resp.isclosed() and not self._resp.will_close)


class KeepAliveHTTPSPool:
    """Thread-safe stdlib HTTP/HTTPS keep-alive connection pool with proxy & stale-socket recovery."""

    def __init__(
        self,
        idle_timeout_s: float = 60.0,
        max_per_bucket: int = 4,
        max_total: int = 16,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self._idle_timeout_s = max(0.1, float(idle_timeout_s))
        self._max_per_bucket = max(1, int(max_per_bucket))
        self._max_total = max(1, int(max_total))
        self._ssl_context = ssl_context
        self._lock = threading.Lock()
        self._buckets: dict[
            tuple[Any, ...], collections.deque[tuple[http.client.HTTPConnection, float]]
        ] = {}
        self._created = 0
        self._reused = 0
        self._stale_retries = 0

    def _get_ssl_context(self) -> ssl.SSLContext:
        ctx = self._ssl_context
        if ctx is not None:
            return ctx
        with self._lock:
            if self._ssl_context is None:
                self._ssl_context = ssl.create_default_context()
            return self._ssl_context

    @staticmethod
    def _close_conn_quiet(conn: http.client.HTTPConnection | None) -> None:
        if conn is None:
            return
        try:
            conn.close()
        except Exception:
            pass

    @staticmethod
    def _is_conn_alive(conn: http.client.HTTPConnection) -> bool:
        sock = getattr(conn, "sock", None)
        if sock is None:
            return False
        conn_state = getattr(conn, "_HTTPConnection__state", http.client._CS_IDLE)
        if conn_state != http.client._CS_IDLE:
            return False
        prev_resp = getattr(conn, "_HTTPConnection__response", None)
        if prev_resp is not None and hasattr(prev_resp, "isclosed") and not prev_resp.isclosed():
            return False
        if hasattr(sock, "pending"):
            try:
                if sock.pending() > 0:
                    return False
            except Exception:
                return False
        try:
            r, _, x = select.select([sock], [], [sock], 0)
            if sock in r or sock in x:
                return False
        except (OSError, ValueError, TypeError):
            return False
        return True

    def _resolve_route(
        self, url: str
    ) -> tuple[tuple[Any, ...], str, dict[str, str], tuple[str, str, int, tuple[str, str, int, str | None] | None]]:
        parts = urllib.parse.urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower()
        if scheme not in ("http", "https") or not host:
            raise ValueError(f"Unsupported or invalid URL: {url!r}")
        port = parts.port or (443 if scheme == "https" else 80)
        origin_target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        default_port = 443 if scheme == "https" else 80
        host_fmt = f"[{host}]" if ":" in host else host
        host_hdr = host_fmt if port == default_port else f"{host_fmt}:{port}"

        proxy_key: tuple[str, str, int, str | None] | None = None
        if host not in LOOPBACK_HOSTS:
            try:
                bypassed = bool(urllib.request.proxy_bypass(host))
            except Exception:
                bypassed = False
            if not bypassed:
                proxies = urllib.request.getproxies()
                raw_proxy = proxies.get(scheme) or proxies.get("all") or ""
                if isinstance(raw_proxy, str) and raw_proxy.strip():
                    p_str = raw_proxy.strip()
                    if "://" not in p_str:
                        p_str = f"http://{p_str}"
                    p_parts = urllib.parse.urlsplit(p_str)
                    p_scheme = p_parts.scheme.lower()
                    p_host = (p_parts.hostname or "").lower()
                    p_port = p_parts.port or (443 if p_scheme == "https" else 80)
                    if p_scheme not in ("http", "https") or not p_host:
                        raise ValueError(f"Unsupported proxy URL scheme: {p_scheme!r}")
                    proxy_auth: str | None = None
                    if p_parts.username is not None or p_parts.password is not None:
                        user = urllib.parse.unquote(p_parts.username or "")
                        pwd = urllib.parse.unquote(p_parts.password or "")
                        token = base64.b64encode(f"{user}:{pwd}".encode("utf-8")).decode("ascii")
                        proxy_auth = f"Basic {token}"
                    proxy_key = (p_scheme, p_host, p_port, proxy_auth)

        bucket_key = (scheme, host, port, proxy_key)
        extra_headers: dict[str, str] = {"Host": host_hdr}
        if proxy_key is None:
            req_target = origin_target
        elif scheme == "http":
            req_target = f"http://{host_hdr}{origin_target}"
            extra_headers["Proxy-Connection"] = "keep-alive"
            if proxy_key[3]:
                extra_headers["Proxy-Authorization"] = proxy_key[3]
        else:
            req_target = origin_target
        return bucket_key, req_target, extra_headers, (scheme, host, port, proxy_key)

    def _create_conn(
        self,
        route_info: tuple[str, str, int, tuple[str, str, int, str | None] | None],
        timeout: float,
    ) -> http.client.HTTPConnection:
        scheme, host, port, proxy_key = route_info
        if proxy_key is None:
            if scheme == "https":
                conn: http.client.HTTPConnection = _PooledHTTPSConnection(
                    host, port, timeout=timeout, context=self._get_ssl_context()
                )
            else:
                conn = _PooledHTTPConnection(host, port, timeout=timeout)
        else:
            _p_scheme, p_host, p_port, proxy_auth = proxy_key
            if scheme == "https":
                conn = _PooledHTTPSConnection(
                    p_host, p_port, timeout=timeout, context=self._get_ssl_context()
                )
                tunnel_headers = {"Proxy-Authorization": proxy_auth} if proxy_auth else None
                conn.set_tunnel(host, port, headers=tunnel_headers)
            else:
                conn = _PooledHTTPConnection(p_host, p_port, timeout=timeout)
        with self._lock:
            self._created += 1
        return conn

    def _acquire(
        self,
        bucket_key: tuple[Any, ...],
        route_info: tuple[str, str, int, tuple[str, str, int, str | None] | None],
        timeout: float,
    ) -> tuple[http.client.HTTPConnection, bool]:
        now = time.monotonic()
        stale_conns: list[http.client.HTTPConnection] = []
        chosen: http.client.HTTPConnection | None = None

        with self._lock:
            dq = self._buckets.get(bucket_key)
            if dq:
                while dq:
                    cand, expires_at = dq.pop()
                    if now >= expires_at or not self._is_conn_alive(cand):
                        stale_conns.append(cand)
                        continue
                    chosen = cand
                    break
                if not dq:
                    self._buckets.pop(bucket_key, None)

        for dead in stale_conns:
            self._close_conn_quiet(dead)

        if chosen is not None:
            chosen.timeout = timeout
            if chosen.sock is not None and hasattr(chosen.sock, "settimeout"):
                try:
                    chosen.sock.settimeout(timeout)
                except OSError:
                    self._close_conn_quiet(chosen)
                    return self._create_conn(route_info, timeout), False
            with self._lock:
                self._reused += 1
            return chosen, True

        return self._create_conn(route_info, timeout), False

    def _evict_expired_locked(self, now: float) -> list[http.client.HTTPConnection]:
        to_close: list[http.client.HTTPConnection] = []
        empty_keys: list[tuple[Any, ...]] = []
        for bkey, dq in self._buckets.items():
            kept: collections.deque[tuple[http.client.HTTPConnection, float]] = collections.deque()
            for conn, expires_at in dq:
                if now >= expires_at:
                    to_close.append(conn)
                else:
                    kept.append((conn, expires_at))
            if kept:
                self._buckets[bkey] = kept
            else:
                empty_keys.append(bkey)
        for bkey in empty_keys:
            self._buckets.pop(bkey, None)
        return to_close

    def _total_idle_locked(self) -> int:
        return sum(len(dq) for dq in self._buckets.values())

    def _release(
        self,
        bucket_key: tuple[Any, ...],
        conn: http.client.HTTPConnection,
        *,
        server_idle_timeout_s: float | None = None,
    ) -> None:
        if not self._is_conn_alive(conn):
            self._close_conn_quiet(conn)
            return
        now = time.monotonic()
        effective_ttl = self._idle_timeout_s
        if server_idle_timeout_s is not None:
            guarded_srv_ttl = max(0.5, float(server_idle_timeout_s) - 2.0)
            effective_ttl = min(effective_ttl, guarded_srv_ttl)
        expires_at = now + effective_ttl
        to_close: list[http.client.HTTPConnection] = []
        with self._lock:
            to_close.extend(self._evict_expired_locked(now))
            dq = self._buckets.setdefault(bucket_key, collections.deque())
            while len(dq) >= self._max_per_bucket:
                old_conn, _ = dq.popleft()
                to_close.append(old_conn)
            dq.append((conn, expires_at))
            while self._total_idle_locked() > self._max_total:
                oldest_key = None
                oldest_exp = float("inf")
                for bk, bdq in self._buckets.items():
                    if bdq and bdq[0][1] < oldest_exp:
                        oldest_exp = bdq[0][1]
                        oldest_key = bk
                if oldest_key is None:
                    break
                ev_conn, _ = self._buckets[oldest_key].popleft()
                to_close.append(ev_conn)
                if not self._buckets[oldest_key]:
                    self._buckets.pop(oldest_key, None)
        for dead in to_close:
            self._close_conn_quiet(dead)

    def _discard(self, conn: http.client.HTTPConnection) -> None:
        self._close_conn_quiet(conn)

    def open_stream(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
        request_guard: Any = None,
    ) -> PooledStreamResponse:
        bucket_key, req_target, extra_headers, route_info = self._resolve_route(url)
        send_headers: dict[str, str] = {}
        seen_lower: set[str] = set()
        if headers:
            for k, v in headers.items():
                kl = str(k).lower()
                if kl == "connection":
                    continue
                send_headers[str(k)] = str(v)
                seen_lower.add(kl)
        for ek, ev in extra_headers.items():
            if ek.lower() not in seen_lower:
                send_headers[ek] = ev
                seen_lower.add(ek.lower())
        send_headers["Connection"] = "keep-alive"

        conn, was_reused = self._acquire(bucket_key, route_info, timeout)
        for attempt in range(2):
            try:
                # L3 owns this connection exclusively until its guard disarms.
                # Recheck consent after DNS/TLS and never replay a possibly sent POST.
                if request_guard is not None:
                    request_guard.prepare(conn)
                conn.request(method, req_target, body=body, headers=send_headers)
                resp = conn.getresponse()
                if (
                    request_guard is None
                    and attempt == 0
                    and was_reused
                    and resp.status in _REUSED_RETRYABLE_HTTP_STATUSES
                ):
                    try:
                        resp.close()
                    except Exception:
                        pass
                    self._close_conn_quiet(conn)
                    with self._lock:
                        self._stale_retries += 1
                    conn = self._create_conn(route_info, timeout)
                    was_reused = False
                    continue
                return PooledStreamResponse(self, bucket_key, conn, resp)
            except Exception as exc:
                self._close_conn_quiet(conn)
                is_stale_err = isinstance(exc, _STALE_CONN_ERRORS) or (
                    isinstance(exc, OSError) and not _is_timeout_exception(exc)
                )
                if request_guard is None and attempt == 0 and was_reused and is_stale_err:
                    with self._lock:
                        self._stale_retries += 1
                    conn = self._create_conn(route_info, timeout)
                    was_reused = False
                    continue
                raise
        raise RuntimeError("Unreachable KeepAliveHTTPSPool retry loop exit")

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        stream = self.open_stream(
            method, url, body=body, headers=headers, timeout=timeout
        )
        try:
            raw = stream.read()
            status = stream.status
            hdrs = dict(stream.headers.items())
            stream.finish(reusable=True)
            return status, hdrs, raw
        except Exception:
            stream.abort()
            raise

    def close_all(self) -> None:
        to_close: list[http.client.HTTPConnection] = []
        with self._lock:
            for dq in self._buckets.values():
                for conn, _ in dq:
                    to_close.append(conn)
            self._buckets.clear()
        for conn in to_close:
            self._close_conn_quiet(conn)

    def stats(self) -> dict[str, int]:
        now = time.monotonic()
        to_close: list[http.client.HTTPConnection] = []
        with self._lock:
            to_close.extend(self._evict_expired_locked(now))
            idle = self._total_idle_locked()
            snap = {
                "created": self._created,
                "reused": self._reused,
                "stale_retries": self._stale_retries,
                "idle": idle,
            }
        for dead in to_close:
            self._close_conn_quiet(dead)
        return snap


class _PooledUrllibResponse:
    """Minimal file-like response returned by _PooledTransportHandler via OpenerDirector.open."""

    def __init__(self, status: int, headers: Mapping[str, str], body: bytes) -> None:
        self.status = status
        self.code = status
        self.headers = dict(headers)
        self._buf = io.BytesIO(body)

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def close(self) -> None:
        self._buf.close()

    def __enter__(self) -> "_PooledUrllibResponse":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()


class _PooledTransportHandler(urllib.request.BaseHandler):
    """Routes OpenerDirector.open calls onto KeepAliveHTTPSPool while preserving spy/timeout hooks."""

    def __init__(self, pool: KeepAliveHTTPSPool) -> None:
        self._pool = pool

    def _do_pooled_open(self, req: urllib.request.Request) -> _PooledUrllibResponse:
        timeout = getattr(req, "timeout", 30.0)
        if timeout is None or timeout is socket._GLOBAL_DEFAULT_TIMEOUT:
            timeout = 30.0
        headers = dict(req.header_items())
        body = req.data if isinstance(req.data, (bytes, bytearray)) else None
        status, resp_headers, raw_body = self._pool.request(
            req.get_method(),
            req.full_url,
            body=bytes(body) if body is not None else None,
            headers=headers,
            timeout=float(timeout),
        )
        if status >= 400:
            raise urllib.error.HTTPError(
                req.full_url,
                status,
                http.client.responses.get(status, "Error"),
                resp_headers,  # type: ignore[arg-type]
                io.BytesIO(raw_body),
            )
        return _PooledUrllibResponse(status, resp_headers, raw_body)

    def http_open(self, req: urllib.request.Request) -> _PooledUrllibResponse:
        return self._do_pooled_open(req)

    def https_open(self, req: urllib.request.Request) -> _PooledUrllibResponse:
        return self._do_pooled_open(req)


class StatelessLLMClient:
    """Stateless OpenAI-compatible client with single-retry JSON correction, streaming, and pooled keep-alive."""

    def __init__(
        self,
        config_path: str = DEFAULT_LLM_CONFIG_PATH,
        emotion_map_path: str = DEFAULT_EMOTION_MAP_PATH,
        persona_path: str = DEFAULT_PERSONA_PATH,
        pool: KeepAliveHTTPSPool | None = None,
    ) -> None:
        self.config_path = config_path
        self.emotion_map_path = emotion_map_path
        self.persona_path = persona_path
        self._pool = pool if pool is not None else KeepAliveHTTPSPool()
        self._opener = urllib.request.OpenerDirector()
        self._opener.add_handler(_PooledTransportHandler(self._pool))

    def close(self) -> None:
        """Close all idle sockets held by this client's connection pool."""
        self._pool.close_all()

    def get_runtime_config(
        self, model_profile: str | None = None
    ) -> LLMRuntimeConfig:
        return load_runtime_config(
            config_path=self.config_path,
            model_profile=model_profile,
        )

    def get_public_config(
        self, model_profile: str | None = None
    ) -> dict[str, Any]:
        cfg = (
            self.get_runtime_config()
            if model_profile is None
            else self.get_runtime_config(model_profile=model_profile)
        )
        raw_emotion_map = load_emotion_map(self.emotion_map_path)
        return cfg.to_public_dict(
            emotions=raw_emotion_map,
            director_config=raw_emotion_map,
        )

    def _build_chat_messages(
        self,
        user_message: str,
        context_messages: Sequence[Mapping[str, str]],
        cfg: LLMRuntimeConfig,
        persona_text: str | None = None,
        dynamic_context: str = "",
    ) -> list[dict[str, str]]:
        effective_persona = (
            persona_text
            if persona_text is not None
            else load_persona_text(self.persona_path)
        )
        if "json" not in effective_persona.lower():
            effective_persona = effective_persona + PERSONA_JSON_GUARD_TAIL

        dyn_ctx = dynamic_context.strip() if isinstance(dynamic_context, str) else ""
        inject_mode = (
            cfg.rag_inject_mode
            if cfg.rag_inject_mode in VALID_RAG_INJECT_MODES
            else "trailing_system"
        )
        history_msgs = [
            {"role": str(m["role"]), "content": str(m["content"])}
            for m in context_messages
        ]

        if dyn_ctx and inject_mode == "merge_system":
            return [
                {
                    "role": "system",
                    "content": effective_persona + DYNAMIC_CONTEXT_MERGE_HEADER + dyn_ctx,
                },
                *history_msgs,
                {"role": "user", "content": user_message},
            ]
        if dyn_ctx and inject_mode == "user_prefix":
            wrapped_user = (
                DYNAMIC_CONTEXT_USER_PREFIX_HEADER
                + dyn_ctx
                + DYNAMIC_CONTEXT_USER_MESSAGE_HEADER
                + user_message
            )
            return [
                {"role": "system", "content": effective_persona},
                *history_msgs,
                {"role": "user", "content": wrapped_user},
            ]
        base_messages: list[dict[str, str]] = [
            {"role": "system", "content": effective_persona},
            *history_msgs,
        ]
        if dyn_ctx:
            base_messages.append({"role": "system", "content": dyn_ctx})
        base_messages.append({"role": "user", "content": user_message})
        return base_messages

    @staticmethod
    def _build_openai_request_payload(
        messages: Sequence[Mapping[str, str]],
        cfg: LLMRuntimeConfig,
        *,
        stream: bool = False,
    ) -> dict[str, Any]:
        if cfg.provider == "openai":
            return response_payload(messages, cfg, stream=stream)
        payload: dict[str, Any] = {
            "model": cfg.model,
            "messages": list(messages),
        }
        if getattr(cfg, "send_temperature", True):
            payload["temperature"] = cfg.temperature
        payload["max_tokens"] = cfg.max_tokens
        payload["response_format"] = {"type": "json_object"}
        effort = _normalize_reasoning_effort(
            getattr(cfg, "reasoning_effort", None),
            model=cfg.model,
            fallback=_default_reasoning_effort_fallback(cfg.model),
        )
        if effort:
            payload["reasoning_effort"] = effort
        if stream:
            payload["stream"] = True
            enable_stream_usage(payload, cfg.endpoint)
        return payload

    @staticmethod
    def _build_fallback_segment(
        raw_text_1: str, raw_text_2: str, cfg: LLMRuntimeConfig
    ) -> dict[str, str]:
        candidate = (
            strip_think_and_fences(raw_text_2)
            if raw_text_2.strip()
            else strip_think_and_fences(raw_text_1)
        )
        cleaned_zh = re.sub(r"\s+", " ", candidate).strip()
        cleaned_zh = redact_secrets(cleaned_zh, extra_secret=cfg.api_key)
        if cleaned_zh and not cleaned_zh.startswith(("{", "[")) and '"segments"' not in cleaned_zh:
            fallback_zh = cleaned_zh[:240]
        else:
            fallback_zh = cfg.error_messages["invalid_json_fallback"]
        return {"ja": "", "zh": fallback_zh, "emotion": "neutral", "lang": "zh"}

    def _validate_openai_preflight(self, cfg: LLMRuntimeConfig) -> str:
        if cfg.provider not in ("openai_compatible", "openai"):
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=f"Unsupported LLM provider: {cfg.provider!r}",
            )
        if not cfg.api_key_configured:
            key_hint = (
                (getattr(cfg, "missing_api_key_hint", None) or "DEEPSEEK_API_KEY").strip()
                or "DEEPSEEK_API_KEY"
            )
            base_missing_msg = cfg.error_messages.get(
                "missing_api_key", DEFAULT_ERROR_MESSAGES["missing_api_key"]
            )
            if key_hint == "DEEPSEEK_API_KEY":
                missing_msg = base_missing_msg
            elif "DEEPSEEK_API_KEY" in base_missing_msg:
                missing_msg = base_missing_msg.replace("DEEPSEEK_API_KEY", key_hint)
            elif key_hint in base_missing_msg:
                missing_msg = base_missing_msg
            else:
                missing_msg = f"{base_missing_msg}（未配置 {key_hint}）"
            raise LLMClientError(
                error_code="MISSING_API_KEY",
                message=missing_msg,
                status_code=503,
                detail=f"{key_hint} is not configured for provider={cfg.provider}",
            )
        if cfg.provider == "openai":
            return OPENAI_BASE + "/responses"
        try:
            return normalize_chat_completions_url(cfg.base_url)
        except ValueError as e:
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=redact_secrets(str(e), extra_secret=cfg.api_key),
            ) from e

    def _call_openai_compatible(
        self,
        endpoint: str,
        payload: dict[str, Any],
        cfg: LLMRuntimeConfig,
    ) -> str:
        """Perform one HTTP POST to /chat/completions via pooled OpenerDirector and return raw content.

        Raises LLMClientError (never retried) on timeout, network error, HTTP 4xx/5xx,
        or non-JSON outer response body.
        """
        parsed = urllib.parse.urlsplit(endpoint)
        scheme = parsed.scheme.lower()
        hostname = (parsed.hostname or "").lower()
        if scheme not in ("http", "https") or not hostname:
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=f"Invalid LLM endpoint URL: {endpoint!r}",
            )

        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
            "User-Agent": USER_AGENT,
        }
        req = urllib.request.Request(
            endpoint,
            data=body_bytes,
            headers=headers,
            method="POST",
        )

        call = ModelCall("chat", cfg.model)
        try:
            with self._opener.open(req, timeout=cfg.timeout_s) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                err_body = ""
            detail = redact_secrets(
                f"Upstream HTTP {e.code}: {err_body or e.reason}",
                extra_secret=cfg.api_key,
            )
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from e
        except Exception as e:
            if _is_timeout_exception(e):
                detail = redact_secrets(
                    f"Upstream request timed out after {cfg.timeout_s}s: {e}",
                    extra_secret=cfg.api_key,
                )
                raise LLMClientError(
                    error_code="UPSTREAM_TIMEOUT",
                    message=cfg.error_messages["upstream_timeout"],
                    status_code=504,
                    detail=detail,
                ) from e
            detail = redact_secrets(
                f"Upstream connection error ({type(e).__name__}): {e}",
                extra_secret=cfg.api_key,
            )
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from e

        try:
            outer = json.loads(raw_body)
        except json.JSONDecodeError as e:
            detail = redact_secrets(
                f"Upstream returned non-JSON outer body: {e.msg}",
                extra_secret=cfg.api_key,
            )
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from e

        if not isinstance(outer, dict):
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail="Upstream outer JSON response is not an object",
            )

        call.report(outer)
        if cfg.provider == "openai":
            response_completed(outer, cfg)
        return _extract_choice_content(outer)

    def chat(
        self,
        user_message: str,
        context_messages: Sequence[Mapping[str, str]] = (),
        config: LLMRuntimeConfig | None = None,
        persona_text: str | None = None,
        dynamic_context: str = "",
        costume_state: Mapping[str, Any] | None = None,
        costume_ledger: Mapping[str, Any] | None = None,
        model_profile: str | None = None,
    ) -> ChatTurnResult:
        """Execute one chat turn and return validated segments or safe fallback."""
        t0 = time.monotonic()
        if config is not None:
            cfg = config
        elif model_profile is not None:
            cfg = self.get_runtime_config(model_profile=model_profile)
        else:
            cfg = self.get_runtime_config()

        if cfg.provider == "mock":
            segments, costume_action = generate_mock_costume_turn(
                user_message,
                costume_state=costume_state,
                ledger=costume_ledger,
                dynamic_context=dynamic_context,
            )
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            return ChatTurnResult(
                ok=True,
                fallback=False,
                retried=False,
                provider="mock",
                model="mock-megumin",
                segments=segments,
                latency_ms=elapsed_ms,
                costume_action=costume_action,
                model_profile=cfg.model_profile,
                reasoning_effort=cfg.reasoning_effort,
            )

        endpoint = self._validate_openai_preflight(cfg)
        base_messages = self._build_chat_messages(
            user_message,
            context_messages,
            cfg,
            persona_text=persona_text,
            dynamic_context=dynamic_context,
        )

        payload = self._build_openai_request_payload(
            base_messages, cfg, stream=False
        )

        # Attempt 1
        raw_text_1 = self._call_openai_compatible(endpoint, payload, cfg)
        segments_1, _ = parse_and_validate_segments(
            raw_text_1, max_segments=cfg.max_segments
        )
        if segments_1 is not None:
            costume_action_1 = extract_costume_action_from_json(
                raw_text_1, current_state=costume_state
            )
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            return ChatTurnResult(
                ok=True,
                fallback=False,
                retried=False,
                provider=cfg.provider,
                model=cfg.model,
                segments=segments_1,
                latency_ms=elapsed_ms,
                costume_action=costume_action_1,
                model_profile=cfg.model_profile,
                reasoning_effort=cfg.reasoning_effort,
            )

        # Attempt 2 (at most 1 correction retry on HTTP 200 valid outer JSON with empty choices / invalid segments)
        assistant_prev = raw_text_1 if raw_text_1.strip() else "<empty response>"
        retry_messages = [
            *base_messages,
            {"role": "assistant", "content": assistant_prev},
            {"role": "user", "content": build_retry_correction_prompt(cfg.max_segments)},
        ]
        retry_payload = self._build_openai_request_payload(
            retry_messages, cfg, stream=False
        )
        raw_text_2 = self._call_openai_compatible(endpoint, retry_payload, cfg)
        segments_2, _ = parse_and_validate_segments(
            raw_text_2, max_segments=cfg.max_segments
        )
        if segments_2 is not None:
            costume_action_2 = extract_costume_action_from_json(
                raw_text_2, current_state=costume_state
            )
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            return ChatTurnResult(
                ok=True,
                fallback=False,
                retried=True,
                provider=cfg.provider,
                model=cfg.model,
                segments=segments_2,
                latency_ms=elapsed_ms,
                costume_action=costume_action_2,
                model_profile=cfg.model_profile,
                reasoning_effort=cfg.reasoning_effort,
            )

        # Double failure -> safe plain-text fallback (never stored in MemoryStore)
        fallback_seg = self._build_fallback_segment(raw_text_1, raw_text_2, cfg)
        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
        return ChatTurnResult(
            ok=True,
            fallback=True,
            retried=True,
            provider=cfg.provider,
            model=cfg.model,
            segments=[fallback_seg],
            latency_ms=elapsed_ms,
            costume_action=None,
            model_profile=cfg.model_profile,
            reasoning_effort=cfg.reasoning_effort,
        )

    def chat_stream(
        self,
        user_message: str,
        context_messages: Sequence[Mapping[str, str]] = (),
        config: LLMRuntimeConfig | None = None,
        persona_text: str | None = None,
        dynamic_context: str = "",
        abort_check: Callable[[], bool] | None = None,
        on_upstream_ready: Callable[[], None] | None = None,
        client_conn: Any = None,
        costume_state: Mapping[str, Any] | None = None,
        costume_ledger: Mapping[str, Any] | None = None,
        model_profile: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Stream validated segments incrementally as `segment` events followed by terminal `done`.

        Raises LLMClientError on preflight/upstream HTTP/network/timeout failures.
        On abort (`abort_check()` returning True or generator closed early), immediately closes
        the upstream socket without returning it to the connection pool.
        """
        t0 = time.monotonic()
        if config is not None:
            cfg = config
        elif model_profile is not None:
            cfg = self.get_runtime_config(model_profile=model_profile)
        else:
            cfg = self.get_runtime_config()

        def _is_aborted() -> bool:
            return bool(abort_check is not None and abort_check())

        if cfg.provider == "mock":
            if on_upstream_ready is not None:
                on_upstream_ready()
            raw_segments, costume_action = generate_mock_costume_turn(
                user_message,
                costume_state=costume_state,
                ledger=costume_ledger,
                dynamic_context=dynamic_context,
            )
            segments = raw_segments[: cfg.max_segments]
            for idx, seg in enumerate(segments):
                if _is_aborted():
                    return
                yield {"type": "segment", "index": idx, "segment": dict(seg)}
            if _is_aborted():
                return
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "fallback": False,
                "retried": False,
                "provider": "mock",
                "model": "mock-megumin",
                "model_profile": cfg.model_profile,
                "reasoning_effort": cfg.reasoning_effort,
                "segments": [dict(seg) for seg in segments],
                "costume_action": costume_action,
                "latency_ms": elapsed_ms,
            }
            return

        endpoint = self._validate_openai_preflight(cfg)
        base_messages = self._build_chat_messages(
            user_message,
            context_messages,
            cfg,
            persona_text=persona_text,
            dynamic_context=dynamic_context,
        )
        stream_payload = self._build_openai_request_payload(
            base_messages, cfg, stream=True
        )
        body_bytes = json.dumps(stream_payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json",
            "Authorization": f"Bearer {cfg.api_key}",
            "User-Agent": USER_AGENT,
        }

        call = ModelCall("chat", cfg.model)
        stream_usage = None
        try:
            stream = self._pool.open_stream(
                "POST",
                endpoint,
                body=body_bytes,
                headers=headers,
                timeout=cfg.timeout_s,
            )
        except Exception as e:
            if _is_timeout_exception(e):
                detail = redact_secrets(
                    f"Upstream request timed out after {cfg.timeout_s}s: {e}",
                    extra_secret=cfg.api_key,
                )
                raise LLMClientError(
                    error_code="UPSTREAM_TIMEOUT",
                    message=cfg.error_messages["upstream_timeout"],
                    status_code=504,
                    detail=detail,
                ) from e
            detail = redact_secrets(
                f"Upstream connection error ({type(e).__name__}): {e}",
                extra_secret=cfg.api_key,
            )
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from e

        parser = IncrementalSegmentStreamParser(
            max_segments=cfg.max_segments,
            current_costume_state=costume_state,
        )
        emitted_idx = 0
        aborted = False
        reusable_stream = False

        try:
            if stream.status >= 400:
                err_body = ""
                try:
                    err_body = stream.read(2048).decode("utf-8", errors="replace")[:500]
                except Exception:
                    err_body = ""
                stream.abort()
                detail = redact_secrets(
                    f"Upstream HTTP {stream.status}: {err_body or stream.reason}",
                    extra_secret=cfg.api_key,
                )
                raise LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail=detail,
                )

            content_type = str(stream.headers.get("Content-Type", "") or "").lower()
            if "text/html" in content_type:
                stream.abort()
                raise LLMClientError(
                    error_code="UPSTREAM_ERROR",
                    message=cfg.error_messages["upstream_error"],
                    status_code=502,
                    detail="Upstream returned non-JSON HTML content",
                )

            if on_upstream_ready is not None:
                on_upstream_ready()

            if "application/json" in content_type and "text/event-stream" not in content_type:
                raw_body = stream.read().decode("utf-8", errors="replace")
                reusable_stream = True
                try:
                    outer = json.loads(raw_body)
                    call.report(outer)
                except json.JSONDecodeError as e:
                    raise LLMClientError(
                        error_code="UPSTREAM_ERROR",
                        message=cfg.error_messages["upstream_error"],
                        status_code=502,
                        detail=redact_secrets(
                            f"Upstream returned non-JSON outer body: {e.msg}",
                            extra_secret=cfg.api_key,
                        ),
                    ) from e
                if not isinstance(outer, dict):
                    raise LLMClientError(
                        error_code="UPSTREAM_ERROR",
                        message=cfg.error_messages["upstream_error"],
                        status_code=502,
                        detail="Upstream outer JSON response is not an object",
                    )
                if cfg.provider == "openai":
                    response_completed(outer, cfg)
                content = _extract_choice_content(outer)
                for seg in parser.feed(content):
                    if _is_aborted():
                        aborted = True
                        break
                    yield {"type": "segment", "index": emitted_idx, "segment": seg}
                    emitted_idx += 1
                if not aborted:
                    for seg in parser.finish():
                        if _is_aborted():
                            aborted = True
                            break
                        yield {"type": "segment", "index": emitted_idx, "segment": seg}
                        emitted_idx += 1
            else:
                watch_client = True
                idle_deadline = time.monotonic() + cfg.timeout_s
                saw_done = False

                while True:
                    if _is_aborted():
                        aborted = True
                        break

                    if not stream.has_buffered():
                        fp = stream.fp
                        if fp is not None and hasattr(fp, "fileno"):
                            while True:
                                if _is_aborted():
                                    aborted = True
                                    break
                                remaining = idle_deadline - time.monotonic()
                                if remaining <= 0:
                                    raise TimeoutError("timed out waiting for SSE chunk")
                                watch: list[Any] = [fp]
                                if (
                                    watch_client
                                    and client_conn is not None
                                    and hasattr(client_conn, "fileno")
                                ):
                                    watch.append(client_conn)
                                wait_slice = min(remaining, 0.2) if (abort_check is not None) else remaining
                                try:
                                    ready, _, _ = select.select(watch, [], [], wait_slice)
                                except (OSError, TypeError, ValueError):
                                    ready = [fp]
                                if not ready:
                                    if stream.has_buffered():
                                        break
                                    continue
                                if client_conn is not None and client_conn in ready:
                                    if _is_aborted():
                                        aborted = True
                                        break
                                    watch_client = False
                                if fp in ready:
                                    break
                            if aborted:
                                break

                    raw_line = stream.readline()
                    if not raw_line:
                        reusable_stream = True
                        break
                    idle_deadline = time.monotonic() + cfg.timeout_s

                    line_str = raw_line.decode("utf-8", errors="replace").strip()
                    if not line_str or line_str.startswith(":"):
                        continue
                    if not line_str.startswith("data:"):
                        continue
                    data_part = line_str[5:]
                    if data_part.startswith(" "):
                        data_part = data_part[1:]
                    data_stripped = data_part.strip()
                    if not data_stripped:
                        continue
                    if data_stripped == "[DONE]":
                        saw_done = cfg.provider != "openai"
                        break

                    try:
                        chunk_obj = json.loads(data_stripped)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk_obj, dict):
                        continue
                    if cfg.provider == "openai":
                        kind = chunk_obj.get("type")
                        if kind in ("response.completed", "response.failed", "response.incomplete", "error"):
                            response = chunk_obj.get("response") or {}
                            call.report(response)
                            response_completed(response, cfg)
                            saw_done = True
                            break
                    if isinstance(chunk_obj.get("usage"), dict) and chunk_obj["usage"]:
                        stream_usage = chunk_obj["usage"]
                    delta_content = _extract_sse_delta_content(chunk_obj)
                    if not delta_content:
                        continue
                    for seg in parser.feed(delta_content):
                        if _is_aborted():
                            aborted = True
                            break
                        yield {"type": "segment", "index": emitted_idx, "segment": seg}
                        emitted_idx += 1
                    if aborted:
                        break

                if cfg.provider == "openai" and not aborted and not saw_done:
                    response_completed({}, cfg)
                if not aborted:
                    for seg in parser.finish():
                        if _is_aborted():
                            aborted = True
                            break
                        yield {"type": "segment", "index": emitted_idx, "segment": seg}
                        emitted_idx += 1
                    if saw_done and not aborted:
                        reusable_stream = stream.drain_eof_quickly(max_wait_s=0.05)
        except LLMClientError:
            stream.abort()
            raise
        except GeneratorExit:
            stream.abort(linger_rst=True)
            raise
        except Exception as e:
            stream.abort()
            if _is_timeout_exception(e):
                detail = redact_secrets(
                    f"Upstream stream timed out after {cfg.timeout_s}s: {e}",
                    extra_secret=cfg.api_key,
                )
                raise LLMClientError(
                    error_code="UPSTREAM_TIMEOUT",
                    message=cfg.error_messages["upstream_timeout"],
                    status_code=504,
                    detail=detail,
                ) from e
            detail = redact_secrets(
                f"Upstream stream error ({type(e).__name__}): {e}",
                extra_secret=cfg.api_key,
            )
            raise LLMClientError(
                error_code="UPSTREAM_ERROR",
                message=cfg.error_messages["upstream_error"],
                status_code=502,
                detail=detail,
            ) from e
        finally:
            if stream_usage:
                call.report({"usage": stream_usage})
            if aborted:
                stream.abort(linger_rst=True)
            else:
                stream.finish(reusable=reusable_stream)

        if aborted or _is_aborted():
            return

        # Attempt 1 succeeded with >= 1 valid segment -> final result is the emitted valid prefix
        if parser.segments:
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "fallback": False,
                "retried": False,
                "provider": cfg.provider,
                "model": cfg.model,
                "model_profile": cfg.model_profile,
                "reasoning_effort": cfg.reasoning_effort,
                "segments": parser.segments,
                "costume_action": parser.costume_action,
                "latency_ms": elapsed_ms,
            }
            return

        # Attempt 1 yielded 0 valid segments -> single automatic correction retry (same semantics as chat())
        raw_text_1 = parser.raw_text
        assistant_prev = raw_text_1 if raw_text_1.strip() else "<empty response>"
        retry_messages = [
            *base_messages,
            {"role": "assistant", "content": assistant_prev},
            {"role": "user", "content": build_retry_correction_prompt(cfg.max_segments)},
        ]
        retry_payload = self._build_openai_request_payload(
            retry_messages, cfg, stream=False
        )
        raw_text_2 = self._call_openai_compatible(endpoint, retry_payload, cfg)
        if _is_aborted():
            return

        segments_2, _ = parse_and_validate_segments(
            raw_text_2, max_segments=cfg.max_segments
        )
        if segments_2 is not None:
            costume_action_2 = extract_costume_action_from_json(
                raw_text_2, current_state=costume_state
            )
            for idx, seg in enumerate(segments_2):
                if _is_aborted():
                    return
                yield {"type": "segment", "index": idx, "segment": dict(seg)}
            if _is_aborted():
                return
            elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
            yield {
                "type": "done",
                "ok": True,
                "fallback": False,
                "retried": True,
                "provider": cfg.provider,
                "model": cfg.model,
                "model_profile": cfg.model_profile,
                "reasoning_effort": cfg.reasoning_effort,
                "segments": [dict(seg) for seg in segments_2],
                "costume_action": costume_action_2,
                "latency_ms": elapsed_ms,
            }
            return

        # Double failure -> emit NO segment event; emit ONLY done with fallback=True & fallback zh text
        fallback_seg = self._build_fallback_segment(raw_text_1, raw_text_2, cfg)
        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
        yield {
            "type": "done",
            "ok": True,
            "fallback": True,
            "retried": True,
            "provider": cfg.provider,
            "model": cfg.model,
            "model_profile": cfg.model_profile,
            "reasoning_effort": cfg.reasoning_effort,
            "segments": [fallback_seg],
            "costume_action": None,
            "latency_ms": elapsed_ms,
        }
