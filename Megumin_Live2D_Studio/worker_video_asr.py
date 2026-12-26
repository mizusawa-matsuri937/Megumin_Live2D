#!/usr/bin/env python3
"""Loopback-only, independent Video ASR worker for Megumin Live2D Studio.

Runs in its own process (default 127.0.0.1:18763, via .venv_qwen/bin/python)
so STT/VAD inference never shares Metal locks with :18761 Qwen3-TTS or :18762 SBV2.
Features:
- Lazy model loading on first non-silent /transcribe (VIDEO_ASR_PRELOAD=0 default)
- Idle auto-unload with gc.collect() + mlx.core.clear_cache()
- Single worker thread with bounded latest-only queue
- Three-layer anti-BGM hallucination defense (VAD gate, model params, post-filter)
"""

import array
import base64
import binascii
import collections
import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
import math
import os
import queue
import re
import resource
import signal
import socket
import sys
import threading
import time
import unicodedata
import urllib.parse

DEFAULT_PORT = 18763
DEFAULT_MODEL = "mlx-community/SenseVoiceSmall"
DEFAULT_VAD_MODEL = "mlx-community/silero-vad"
DEFAULT_IDLE_UNLOAD_S = 300.0
DEFAULT_MAX_QUEUE = 2
DEFAULT_LANGUAGE = "auto"
ASR_PROTOCOL = 2
MAX_JOB_MS = 5000

MAX_BODY_BYTES = 512 * 1024
TARGET_SR = 16000
MIN_SAMPLE_RATE = 8000
MAX_SAMPLE_RATE = 48000
MAX_AUDIO_DURATION_S = 16.5

PREGATE_MIN_DURATION_S = 0.25
PREGATE_MIN_RMS = 0.004
# Lower-level candidates need both a speech-like envelope and a positive neural VAD.
QUIET_MIN_RMS = 0.001
QUIET_TARGET_RMS = 0.02
QUIET_MAX_GAIN = 16.0
VAD_MIN_SPEECH_S = 0.22
VAD_TRIM_PAD_S = 0.15

ALLOWED_HOST_RE = re.compile(
    r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?", re.I
)
ALLOWED_TRANSCRIBE_CONTENT_TYPES = frozenset(
    {"application/json", "application/octet-stream", "audio/pcm", "audio/l16"}
)
_CONTENT_LENGTH_RE = re.compile(r"\d+")
_SPECIAL_TAG_RE = re.compile(r"<\|[^|>]{1,40}\|>")
_REPEAT_CHAR_RE = re.compile(r"(\S)\1{4,}")
_REPEAT_SUBSTR_RE = re.compile(r"(.{2,10})\1{2,}")
_MUSIC_AND_EDGE_RE = re.compile(r"^[\s♪♫♬♩🎵🎶~～〜…·•]+|[\s♪♫♬♩🎵🎶~～〜…·•]+$")
_NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_ZERO_WIDTH_CHARS = frozenset(
    {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"}
)

# Unmistakable outro, subtitle-group, and broadcast-caption hallucinations
# checked via normalized substring matching (compact for CJK/JA/KO, spaced for EN/KO).
_SUBSTRING_HALLUCINATIONS_COMPACT = (
    # Chinese
    "感谢观看",
    "感谢收看",
    "谢谢观看",
    "谢谢收看",
    "感谢大家观看",
    "感谢大家的观看",
    "感谢您的观看",
    "感谢收听",
    "谢谢收听",
    "请订阅",
    "订阅频道",
    "欢迎订阅",
    "记得订阅",
    "请不吝点赞",
    "点赞订阅",
    "点赞关注",
    "一键三连",
    "关注我的频道",
    "订阅我的频道",
    "别忘了订阅",
    "别忘了点赞",
    "字幕由",
    "字幕制作",
    "字幕提供",
    "字幕校对",
    "未经作者授权禁止转载",
    "未完待续",
    "下集预告",
    "全剧终",
    "优优独播剧场",
    # Japanese
    "ご視聴ありがとうございました",
    "ご視聴ありがとう",
    "ご視聴いただきありがとうございます",
    "ご視聴頂きありがとうございます",
    "視聴ありがとうございました",
    "ご覧いただきありがとうございました",
    "ご覧いただきありがとうございます",
    "チャンネル登録",
    "高評価",
    "字幕作成",
    "字幕制作",
    "字幕提供",
    "日本語字幕",
    "次回予告",
    # Korean
    "mbc뉴스",
    "sbs뉴스",
    "kbs뉴스",
    "시청해주셔서감사합니다",
    "구독과좋아요",
    "구독좋아요",
    "자막제공",
    "자막제작",
    "한글자막",
)

_SUBSTRING_HALLUCINATIONS_SPACED = (
    "thank you for watching",
    "thanks for watching",
    "thank you very much for watching",
    "thanks so much for watching",
    "thank you for listening",
    "thanks for listening",
    "please subscribe",
    "subscribe to my channel",
    "subscribe to our channel",
    "like and subscribe",
    "don't forget to subscribe",
    "dont forget to subscribe",
    "see you in the next video",
    "subtitles by",
    "captions by",
    "subtitled by",
    "transcribed by",
    "translated by",
    "amara.org",
    "amara org",
    "closed captions",
    "mbc 뉴스",
    "sbs 뉴스",
    "kbs 뉴스",
    "시청해주셔서 감사합니다",
    "시청해 주셔서 감사합니다",
    "구독과 좋아요",
)

# Exact-match-only boilerplate phrases (so genuine dialogue containing these words survives).
_EXACT_HALLUCINATIONS_COMPACT = frozenset(
    {
        "おわり",
        "おしまい",
        "つづく",
        "完",
        "thankyou",
        "thanks",
        "bye",
        "byebye",
        "music",
        "applause",
        "laughter",
        "silence",
        "bgm",
        "end",
    }
)

# Single meaningless filler tokens that commonly leak from background noise/music.
_FILLER_TOKENS = frozenset(
    {
        "the",
        "you",
        "uh",
        "um",
        "ah",
        "oh",
        "eh",
        "er",
        "hm",
        "hmm",
        "mm",
        "mmm",
        "a",
        "i",
        "그",
        "어",
        "아",
        "음",
        "응",
        "あ",
        "ん",
        "え",
        "お",
        "う",
        "嗯",
        "啊",
        "呃",
        "哦",
        "噢",
        "额",
        "哎",
        "唉",
    }
)


def _try_import(module_name):
    try:
        return importlib.import_module(module_name)
    except Exception:
        return None


def rss_mb():
    """Return current process resident memory in MiB (falls back if psutil is absent)."""
    psutil = _try_import("psutil")
    if psutil is not None:
        try:
            return round(psutil.Process().memory_info().rss / 1048576.0, 1)
        except Exception:
            pass
    try:
        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes; Linux reports KiB.
        divisor = 1048576.0 if sys.platform == "darwin" else 1024.0
        return round(usage / divisor, 1)
    except Exception:
        return 0.0


def _is_vad_disabled(vad_model_name):
    return str(vad_model_name or "").strip().lower() in (
        "",
        "off",
        "none",
        "0",
        "false",
        "disabled",
    )


def detect_model_kind(model_name, model=None):
    """Detect STT model family ('sensevoice' | 'whisper' | 'generic')."""
    probes = []
    if model is not None:
        cls = type(model)
        probes.append(getattr(cls, "__name__", ""))
        probes.append(getattr(cls, "__module__", ""))
        cfg = getattr(model, "config", None)
        if cfg is not None:
            probes.append(str(getattr(cfg, "model_type", "") or ""))
            if isinstance(cfg, dict):
                probes.append(str(cfg.get("model_type", "") or ""))
    probes.append(str(model_name or ""))

    for text in probes:
        low = text.lower()
        if "sensevoice" in low or "sense_voice" in low or "sense-voice" in low:
            return "sensevoice"
        if "whisper" in low:
            return "whisper"
    return "generic"


def pcm16_bytes_to_float32(pcm_bytes):
    """Decode signed 16-bit little-endian mono PCM bytes to float32 in [-1.0, 1.0]."""
    if not isinstance(pcm_bytes, (bytes, bytearray, memoryview)):
        raise ValueError("pcm_bytes must be bytes-like")
    if len(pcm_bytes) % 2 != 0:
        raise ValueError("pcm16 byte length must be even")
    np = _try_import("numpy")
    if np is not None:
        if len(pcm_bytes) == 0:
            return np.zeros((0,), dtype=np.float32)
        return np.frombuffer(pcm_bytes, dtype="<i2").astype(np.float32) / 32768.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes)
    if sys.byteorder != "little":
        samples.byteswap()
    return array.array("f", (s / 32768.0 for s in samples))


def resample_waveform(wav, src_sr, dst_sr=TARGET_SR):
    """Resample mono float32 waveform to dst_sr (prefers scipy.signal.resample_poly)."""
    n_in = len(wav)
    if src_sr == dst_sr or n_in == 0:
        return wav
    np = _try_import("numpy")
    if np is not None:
        arr = np.asarray(wav, dtype=np.float32)
        sig = _try_import("scipy.signal")
        if sig is not None and hasattr(sig, "resample_poly"):
            g = math.gcd(int(src_sr), int(dst_sr))
            up = int(dst_sr) // g
            down = int(src_sr) // g
            return sig.resample_poly(arr, up, down).astype(np.float32, copy=False)
        n_out = max(1, int(round(n_in * dst_sr / src_sr)))
        if n_in == 1:
            return np.full((n_out,), float(arr[0]), dtype=np.float32)
        x_old = np.linspace(0.0, 1.0, n_in, endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        return np.interp(x_new, x_old, arr).astype(np.float32)

    n_out = max(1, int(round(n_in * dst_sr / src_sr)))
    if n_in == 1:
        return array.array("f", [float(wav[0])] * n_out)
    out = array.array("f")
    scale = (n_in - 1) / max(1, n_out - 1)
    for i in range(n_out):
        pos = i * scale
        idx = int(pos)
        if idx >= n_in - 1:
            out.append(float(wav[-1]))
        else:
            frac = pos - idx
            out.append(float(wav[idx]) * (1.0 - frac) + float(wav[idx + 1]) * frac)
    return out


def _as_float_samples(samples):
    if isinstance(samples, (bytes, bytearray, memoryview)):
        return pcm16_bytes_to_float32(samples)
    return samples


def compute_rms_zcr(samples):
    """Compute (rms, zcr) for mono float32 samples (or signed int16 LE PCM bytes)."""
    wav = _as_float_samples(samples)
    n = len(wav)
    if n == 0:
        return 0.0, 0.0
    np = _try_import("numpy")
    if np is not None and isinstance(wav, np.ndarray):
        arr = wav.astype(np.float32, copy=False).reshape(-1)
        if arr.size == 0:
            return 0.0, 0.0
        rms = float(np.sqrt(np.mean(arr * arr)))
        if arr.size < 2:
            return rms, 0.0
        signs = arr >= 0.0
        crossings = int(np.count_nonzero(signs[1:] != signs[:-1]))
        return rms, float(crossings) / float(arr.size - 1)

    sq_sum = 0.0
    crossings = 0
    prev_nonneg = None
    for x in wav:
        fx = float(x)
        sq_sum += fx * fx
        nonneg = fx >= 0.0
        if prev_nonneg is not None and nonneg != prev_nonneg:
            crossings += 1
        prev_nonneg = nonneg
    rms = math.sqrt(sq_sum / n)
    zcr = (crossings / (n - 1)) if n >= 2 else 0.0
    return float(rms), float(zcr)


def has_energy_speech(samples, sample_rate=TARGET_SR):
    """Lightweight RMS + ZCR + envelope-modulation gate for speech vs silence/tones/noise."""
    wav = _as_float_samples(samples)
    n = len(wav)
    if n == 0 or sample_rate <= 0:
        return False
    duration_s = n / float(sample_rate)
    if duration_s < PREGATE_MIN_DURATION_S:
        return False
    overall_rms, _ = compute_rms_zcr(wav)
    if overall_rms < PREGATE_MIN_RMS:
        return False

    frame_len = max(1, int(round(sample_rate * 0.030)))
    num_frames = n // frame_len
    if num_frames < 4:
        return False

    frame_rms = []
    speech_frames = 0
    for idx in range(num_frames):
        start = idx * frame_len
        f_rms, f_zcr = compute_rms_zcr(wav[start : start + frame_len])
        frame_rms.append(f_rms)
        if f_rms > 0.008 and 0.01 <= f_zcr <= 0.35:
            speech_frames += 1

    active_duration_s = speech_frames * (frame_len / float(sample_rate))
    if active_duration_s < 0.18:
        return False

    mean_rms = sum(frame_rms) / len(frame_rms)
    if mean_rms <= 1e-9:
        return False
    var_rms = sum((r - mean_rms) ** 2 for r in frame_rms) / len(frame_rms)
    cv = math.sqrt(var_rms) / mean_rms
    # Pure sine tones (cv ~ 0.001) and flat static noise (cv ~ 0.03) fail modulation check;
    # speech syllables and modulated voice envelopes typically have cv >= 0.18.
    return cv >= 0.12


def _speech_intervals(timestamps, duration):
    """Return valid in-clip intervals, merging overlaps before applying the VAD minimum."""
    valid = []
    for ts in timestamps or ():
        if not isinstance(ts, dict):
            continue
        try:
            start, end = float(ts["start"]), float(ts["end"])
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        if math.isfinite(end) and 0 <= start < duration and end > start:
            valid.append((start, min(end, duration)))
    merged = []
    for start, end in sorted(valid):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _quiet_voice_candidate(wav, rms, sample_rate):
    """Bound gain on the local working buffer; reject flat tones and stationary noise."""
    if not QUIET_MIN_RMS <= rms < PREGATE_MIN_RMS:
        return None
    np = _try_import("numpy")
    if np is not None and isinstance(wav, np.ndarray):
        peak = float(np.max(np.abs(wav)))
        gain = min(QUIET_MAX_GAIN, QUIET_TARGET_RMS / rms, 0.95 / peak)
        scaled = wav * gain
    else:
        peak = max(map(abs, wav))
        gain = min(QUIET_MAX_GAIN, QUIET_TARGET_RMS / rms, 0.95 / peak)
        scaled = array.array("f", (x * gain for x in wav))
    return scaled if has_energy_speech(scaled, sample_rate) else None


def _clean_text(text):
    if not isinstance(text, str):
        return ""
    cleaned = _SPECIAL_TAG_RE.sub(" ", text)
    chars = []
    for ch in cleaned:
        if ch in _ZERO_WIDTH_CHARS:
            continue
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf"):
            if ch in ("\t", "\n", "\r"):
                chars.append(" ")
            continue
        chars.append(ch)
    cleaned = _WHITESPACE_RE.sub(" ", "".join(chars)).strip()
    cleaned = _MUSIC_AND_EDGE_RE.sub("", cleaned).strip()
    return cleaned


def _count_meaningful_chars(text):
    return sum(1 for ch in text if ch.isalnum())


def filter_asr_hallucination(text, *, language=None):
    """Layer-3 post-filter removing outro/subtitle-group hallucinations & repetition loops.

    Returns (cleaned_text, dropped_reason). When accepted, dropped_reason is None.
    """
    del language  # Reserved for future language-specific tuning.
    cleaned = _clean_text(text)
    if not cleaned:
        return "", "empty"

    meaningful_count = _count_meaningful_chars(cleaned)
    if meaningful_count == 0:
        return "", "punct_or_music_only"

    lower = cleaned.lower()
    norm_spaced = _WHITESPACE_RE.sub(
        " ", _NON_WORD_RE.sub(" ", lower).replace("_", " ")
    ).strip()
    norm_compact = norm_spaced.replace(" ", "")

    if not norm_compact:
        return "", "punct_or_music_only"

    # "本集完" is only an outro at a clause boundary. An unanchored
    # substring also erases "本集完全…". Subtitle *mentions* are dialogue.
    if (norm_compact in _EXACT_HALLUCINATIONS_COMPACT
            or re.search(r"(?:^|[^\w])本集完(?:$|[^\w])", lower)
            or re.fullmatch(r"(?:中英|中日)?(?:中文字幕|双语字幕|字幕组)", norm_compact)
            or re.fullmatch(r".{0,30}字幕组(?:出品|制作|提供|译制|翻译|呈现)?", norm_compact)):
        return "", "hallucination_phrase"

    for phrase in _SUBSTRING_HALLUCINATIONS_COMPACT:
        if phrase in norm_compact:
            return "", "hallucination_phrase"

    for phrase in _SUBSTRING_HALLUCINATIONS_SPACED:
        if phrase in lower or phrase in norm_spaced:
            return "", "hallucination_phrase"

    # Repeated urgent calls can precede significant information. Count
    # punctuation neither as a loop nor as meaningful remaining speech.
    for pattern in (_REPEAT_CHAR_RE, _REPEAT_SUBSTR_RE):
        for match in pattern.finditer(norm_compact):
            if len(norm_compact) - len(match[0]) < 3 or len(match[0]) >= 0.8 * len(norm_compact):
                return "", "repetition_loop"
    if len(norm_compact) >= 12 and len(set(norm_compact)) < 0.25 * len(norm_compact):
        # A long English utterance can exhaust the alphabet. Use token diversity
        # for space-separated Latin speech, keeping short and CJK loop guards.
        words = re.findall(r"[a-z]+", norm_spaced)
        if (len(words) < 8 or sum(map(len, words)) < len(norm_compact) * 0.75
                or len(set(words)) < max(5, len(words) * 0.4)):
            return "", "repetition_loop"

    if norm_compact in _FILLER_TOKENS or meaningful_count < 2:
        return "", "filler_only"

    return cleaned, None


def _seg_get(seg, key, default=None):
    if isinstance(seg, dict):
        return seg.get(key, default)
    return getattr(seg, key, default)


def _extract_stt_fields(res):
    if isinstance(res, dict):
        return (
            res.get("text") or "",
            res.get("segments") or [],
            res.get("language"),
        )
    return (
        getattr(res, "text", None) or "",
        getattr(res, "segments", None) or [],
        getattr(res, "language", None),
    )


def _cached_model_path(model_name):
    """Avoid remote revision probes on warm starts; allow first-time MLX setup."""
    if not os.path.exists(os.path.expanduser(model_name)):
        try:
            hub = importlib.import_module("huggingface_hub")
            path = hub.snapshot_download(repo_id=model_name, local_files_only=True)
            if os.path.isfile(os.path.join(path, "config.json")) and any(
                name.endswith(".safetensors") for name in os.listdir(path)
            ):
                return path
        except (ImportError, ValueError, OSError):
            pass
    return model_name


def _default_stt_loader(model_name):
    model = importlib.import_module("mlx_audio.stt").load(_cached_model_path(model_name))
    if (
        detect_model_kind(model_name, model) == "whisper"
        and getattr(model, "_processor", None) is None
    ):
        proc_repo = os.environ.get(
            "VIDEO_ASR_WHISPER_PROCESSOR", "openai/whisper-large-v3-turbo"
        )
        try:
            transformers_mod = importlib.import_module("transformers")
            model._processor = transformers_mod.WhisperProcessor.from_pretrained(
                proc_repo
            )
        except Exception:
            pass
    return model


def _default_vad_loader(vad_model_name):
    return importlib.import_module("mlx_audio.vad").load(_cached_model_path(vad_model_name))


def _clear_mlx_cache():
    mlx_core = sys.modules.get("mlx.core")
    if mlx_core is not None and hasattr(mlx_core, "clear_cache"):
        try:
            mlx_core.clear_cache()
        except Exception:
            pass


def _parse_bool_env(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_float_env(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return float(default)
    try:
        val = float(raw.strip())
        if not math.isfinite(val) or val < 0.0:
            return float(default)
        return val
    except ValueError:
        return float(default)


def _parse_int_env(name, default, minimum=1):
    raw = os.environ.get(name)
    if raw is None:
        return int(default)
    try:
        val = int(raw.strip())
        return val if val >= minimum else int(default)
    except ValueError:
        return int(default)


class _Job:
    __slots__ = ("kind", "payload", "reply", "enqueued_at")

    def __init__(self, kind, payload, enqueued_at):
        self.kind = kind
        self.payload = payload
        self.reply = queue.SimpleQueue()
        self.enqueued_at = enqueued_at


class ASRWorker:
    """Single-threaded STT/VAD worker with lazy load, latest-only queue, and idle auto-unload."""

    def __init__(
        self,
        model_name=None,
        vad_model_name=None,
        *,
        language=None,
        idle_unload_s=None,
        preload=None,
        max_queue=None,
        stt_loader=None,
        vad_loader=None,
        now_fn=time.monotonic,
        rss_fn=None,
    ):
        self.model_name = (
            model_name
            if model_name is not None
            else os.environ.get("VIDEO_ASR_MODEL", DEFAULT_MODEL)
        )
        raw_vad = (
            vad_model_name
            if vad_model_name is not None
            else os.environ.get("VIDEO_ASR_VAD_MODEL", DEFAULT_VAD_MODEL)
        )
        self._vad_disabled = _is_vad_disabled(raw_vad)
        self.vad_model_name = "off" if self._vad_disabled else str(raw_vad).strip()
        self.default_language = (
            language
            if language is not None
            else os.environ.get("VIDEO_ASR_LANGUAGE", DEFAULT_LANGUAGE)
        ) or DEFAULT_LANGUAGE
        self.idle_unload_s = (
            float(idle_unload_s)
            if idle_unload_s is not None
            else _parse_float_env("VIDEO_ASR_IDLE_UNLOAD_S", DEFAULT_IDLE_UNLOAD_S)
        )
        if not math.isfinite(self.idle_unload_s) or self.idle_unload_s < 0.0:
            self.idle_unload_s = DEFAULT_IDLE_UNLOAD_S
        self.max_queue = max(
            1,
            int(max_queue)
            if max_queue is not None
            else _parse_int_env("VIDEO_ASR_MAX_QUEUE", DEFAULT_MAX_QUEUE, minimum=1),
        )
        do_preload = (
            bool(preload)
            if preload is not None
            else _parse_bool_env("VIDEO_ASR_PRELOAD", False)
        )

        self._stt_loader = stt_loader or _default_stt_loader
        self._vad_loader = vad_loader or _default_vad_loader
        self.now_fn = now_fn
        self._rss_fn = rss_fn or rss_mb

        self.model_kind = detect_model_kind(self.model_name)
        self.stt_model = None
        self.vad_model = None

        self._cond = threading.Condition()
        self._queue = collections.deque()
        self._loaded = False
        self._loading = bool(do_preload)
        self._last_used_at = None
        self._error = None
        self._last_error = None
        self._last_success_at = None
        self._last_drop = None
        self.instance_id = os.environ.get("VIDEO_ASR_INSTANCE_ID") or os.urandom(16).hex()
        self._stop = False

        if do_preload:
            self._queue.append(_Job("load", {}, self.now_fn()))

        self._thread = threading.Thread(
            target=self._run_loop, name="video-asr-worker", daemon=True
        )
        self._thread.start()

    def health(self):
        with self._cond:
            loaded = self._loaded
            loading = self._loading
            last_used_at = self._last_used_at
            error = self._error
            model_kind = self.model_kind
            vad = "unloaded" if not loaded else ("silero" if self.vad_model is not None else "energy")
            last_success = self._last_success_at
            last_error = self._last_error
            last_drop = self._last_drop
        last_used_ago_s = (
            round(max(0.0, self.now_fn() - last_used_at), 3)
            if loaded and last_used_at is not None
            else None
        )
        return {
            "service": "video_asr",
            "protocol": ASR_PROTOCOL,
            "pid": os.getpid(),
            "instance_id": self.instance_id,
            "ok": error is None,
            "ready": loaded and not loading and error is None,
            "vad_active": vad,
            "vad_degraded": vad == "energy" and not self._vad_disabled,
            "last_success_ago_s": None if last_success is None else round(max(0., self.now_fn() - last_success), 3),
            "last_error": last_error,
            "dropped_reason": last_drop,
            "model": self.model_name,
            "model_kind": model_kind,
            "vad_model": self.vad_model_name,
            "loaded": loaded,
            "loading": loading,
            "idle_unload_s": self.idle_unload_s,
            "last_used_ago_s": last_used_ago_s,
            "rss_mb": self._rss_fn(),
            "error": error,
        }

    def _enqueue(self, kind, payload):
        job = _Job(kind, payload, self.now_fn())
        dropped = []
        with self._cond:
            if self._stop:
                return None, {"ok": False, "error": "worker shutting down"}
            if kind == "transcribe":
                pending = [idx for idx, j in enumerate(self._queue) if j.kind == "transcribe"]
                while len(pending) >= self.max_queue:
                    drop_idx = pending.pop(0)
                    old_job = self._queue[drop_idx]
                    del self._queue[drop_idx]
                    dropped.append(old_job)
                    pending = [i - 1 if i > drop_idx else i for i in pending]
            self._queue.append(job)
            self._cond.notify()
        for old_job in dropped:
            old_job.reply.put(
                (
                    200,
                    {
                        "ok": True,
                        "text": "",
                        "speech": False,
                        "language": None,
                        "elapsed_ms": 0.0,
                        "dropped_reason": "queue_superseded",
                    },
                )
            )
        return job, None

    def load_sync(self):
        job, err = self._enqueue("load", {})
        if err is not None:
            return 503, err
        return job.reply.get()

    def unload_sync(self):
        job, err = self._enqueue("unload", {})
        if err is not None:
            return 200, {"ok": True, "loaded": False}
        return job.reply.get()

    def transcribe_sync(self, pcm_bytes, *, sample_rate=TARGET_SR, language=None, timeout_ms=MAX_JOB_MS):
        status, body = self._submit_transcribe(pcm_bytes, sample_rate, language, timeout_ms)
        with self._cond:
            self._last_drop = body.get("dropped_reason")
            if body.get("speech"):
                self._last_success_at = self.now_fn()
        return status, body

    def _submit_transcribe(self, pcm_bytes, sample_rate, language, timeout_ms):
        deadline = self.now_fn() + min(timeout_ms, MAX_JOB_MS) / 1000.0
        t0 = time.perf_counter()
        num_samples = len(pcm_bytes) // 2
        duration_s = num_samples / float(sample_rate)
        if duration_s < PREGATE_MIN_DURATION_S:
            return 200, {
                "ok": True,
                "text": "",
                "speech": False,
                "language": None,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "dropped_reason": "silence",
            }
        wav = pcm16_bytes_to_float32(pcm_bytes)
        rms, _ = compute_rms_zcr(wav)
        quiet = rms < PREGATE_MIN_RMS
        if quiet and not self._vad_disabled:
            wav = _quiet_voice_candidate(wav, rms, sample_rate)
        if quiet and (wav is None or self._vad_disabled):
            return 200, {
                "ok": True,
                "text": "",
                "speech": False,
                "language": None,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "dropped_reason": "silence",
            }
        if self._vad_disabled:
            wav_16k = resample_waveform(wav, sample_rate, TARGET_SR)
            if not has_energy_speech(wav_16k, TARGET_SR):
                return 200, {
                    "ok": True,
                    "text": "",
                    "speech": False,
                    "language": None,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "dropped_reason": "vad_no_speech",
                }
            payload = {
                "wav_16k": wav_16k,
                "sample_rate": TARGET_SR,
                "language": language or self.default_language,
                "started": t0,
            }
        else:
            payload = {
                "wav": wav,
                "sample_rate": sample_rate,
                "language": language or self.default_language,
                "started": t0,
            }
        payload["requires_neural_vad"] = quiet
        payload["deadline"] = deadline
        job, err = self._enqueue("transcribe", payload)
        if err is not None:
            return 503, err
        try:
            return job.reply.get(timeout=max(0., deadline - self.now_fn()))
        except queue.Empty:
            with self._cond:
                if job in self._queue:
                    self._queue.remove(job)
                    job.payload.clear()
            return self._expired(t0)

    @staticmethod
    def _expired(started):
        return 200, {
            "ok": True, "text": "", "speech": False, "language": None,
            "elapsed_ms": round((time.perf_counter() - started) * 1000., 2),
            "dropped_reason": "expired",
        }

    def shutdown(self, timeout=5.0):
        pending = []
        with self._cond:
            self._stop = True
            while self._queue:
                pending.append(self._queue.popleft())
            self._cond.notify_all()
        for job in pending:
            job.reply.put((503, {"ok": False, "error": "worker shutting down"}))
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=timeout)

    def _load_models(self):
        if self.stt_model is not None:
            with self._cond:
                self._loaded = True
                self._loading = False
                if self._last_used_at is None:
                    self._last_used_at = self.now_fn()
            return

        started = time.perf_counter()
        with self._cond:
            self._loading = True
            self._error = None

        try:
            model = self._stt_loader(self.model_name)
            kind = detect_model_kind(self.model_name, model)
            vad_model = None
            if not self._vad_disabled:
                try:
                    vad_model = self._vad_loader(self.vad_model_name)
                except Exception as vad_exc:
                    print(
                        f"[video_asr] VAD load fallback to energy gate ({type(vad_exc).__name__})",
                        file=sys.stderr,
                        flush=True,
                    )
                    vad_model = None
            gc.collect()
            self.stt_model = model
            self.vad_model = vad_model
            now = self.now_fn()
            with self._cond:
                self.model_kind = kind
                self._loaded = True
                self._loading = False
                self._error = None
                self._last_used_at = now
            elapsed = round(time.perf_counter() - started, 3)
            print(
                f"[video_asr] ready kind={kind} "
                f"vad={'silero' if vad_model is not None else 'energy'} ({elapsed}s)",
                flush=True,
            )
        except Exception as exc:
            with self._cond:
                self._loaded = False
                self._loading = False
                self._error = type(exc).__name__
            print(
                f"[video_asr] load failed: {type(exc).__name__}",
                file=sys.stderr,
                flush=True,
            )
            raise

    def _unload_models(self, *, reason="request"):
        had_models = self.stt_model is not None or self.vad_model is not None
        self.stt_model = None
        self.vad_model = None
        if had_models:
            gc.collect()
            _clear_mlx_cache()
        with self._cond:
            was_loaded = self._loaded
            self._loaded = False
            self._loading = False
            self._last_used_at = None
            if reason != "error":
                self._error = None
        if had_models or was_loaded:
            print(f"[video_asr] unloaded (reason={reason})", flush=True)

    def _run_stt(self, wav_16k, lang):
        kind = self.model_kind
        if kind == "sensevoice":
            res = self.stt_model.generate(
                wav_16k, language=lang or "auto", use_itn=True
            )
            raw_text, segments, detected_lang = _extract_stt_fields(res)
            seg = segments[0] if segments else {}
            event = _seg_get(seg, "event")
            if detected_lang is None:
                detected_lang = _seg_get(seg, "language")
            if str(detected_lang or "").strip().lower() == "nospeech":
                return "", None, "no_speech"
            if str(event or "").strip().upper() == "BGM":
                if _count_meaningful_chars(_clean_text(raw_text)) < 3:
                    return "", None, "bgm_only"
            return raw_text, detected_lang, None

        if kind == "whisper":
            kwargs = {
                "condition_on_previous_text": False,
                "temperature": 0.0,
                "no_speech_threshold": 0.6,
                "compression_ratio_threshold": 2.2,
                "logprob_threshold": -1.0,
                "return_timestamps": False,
            }
            if lang and str(lang).strip().lower() != "auto":
                kwargs["language"] = str(lang).strip()
            res = self.stt_model.generate(wav_16k, **kwargs)
            raw_text, segments, detected_lang = _extract_stt_fields(res)
            for seg in segments:
                nsp = _seg_get(seg, "no_speech_prob")
                alp = _seg_get(seg, "avg_logprob")
                cr = _seg_get(seg, "compression_ratio")
                if (
                    nsp is not None
                    and alp is not None
                    and float(nsp) > 0.65
                    and float(alp) < -0.8
                ):
                    return "", None, "no_speech"
                if alp is not None and float(alp) < -1.15:
                    return "", None, "no_speech"
                if cr is not None and float(cr) > 2.2:
                    return "", None, "no_speech"
            return raw_text, detected_lang, None

        # Generic mlx_audio STT fallback.
        try:
            if lang and str(lang).strip().lower() != "auto":
                res = self.stt_model.generate(wav_16k, language=str(lang).strip())
            else:
                res = self.stt_model.generate(wav_16k)
        except TypeError:
            res = self.stt_model.generate(wav_16k)
        raw_text, _segments, detected_lang = _extract_stt_fields(res)
        return raw_text, detected_lang, None

    def _handle_transcribe(self, payload):
        started = payload["started"]
        if self._stop or self.now_fn() >= payload["deadline"]:
            return self._expired(started)
        self._load_models()
        if self._stop or self.now_fn() >= payload["deadline"]:
            return self._expired(started)
        with self._cond:
            self._last_used_at = self.now_fn()

        wav_16k = payload.get("wav_16k")
        if wav_16k is None:
            wav_16k = resample_waveform(
                payload["wav"], payload["sample_rate"], TARGET_SR
            )

        dur_s = len(wav_16k) / float(TARGET_SR)
        if dur_s < PREGATE_MIN_DURATION_S:
            return 200, {
                "ok": True,
                "text": "",
                "speech": False,
                "language": None,
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "dropped_reason": "silence",
            }

        wav_for_stt = wav_16k
        if self.vad_model is not None:
            timestamps = self.vad_model.get_speech_timestamps(
                wav_16k,
                sample_rate=TARGET_SR,
                threshold=0.45,
                min_speech_duration_ms=250,
                return_seconds=True,
            )
            spans = _speech_intervals(timestamps, dur_s)
            total_speech_s = sum(end - start for start, end in spans)
            if total_speech_s < VAD_MIN_SPEECH_S:
                with self._cond:
                    self._last_used_at = self.now_fn()
                return 200, {
                    "ok": True,
                    "text": "",
                    "speech": False,
                    "language": None,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                    "dropped_reason": "vad_no_speech",
                }
            first_start, last_end = spans[0][0], spans[-1][1]
            s_idx = max(0, int(math.floor((first_start - VAD_TRIM_PAD_S) * TARGET_SR)))
            e_idx = min(
                len(wav_16k), int(math.ceil((last_end + VAD_TRIM_PAD_S) * TARGET_SR))
            )
            wav_for_stt = wav_16k[s_idx:e_idx]
        else:
            if payload.get("requires_neural_vad") or not has_energy_speech(wav_16k, TARGET_SR):
                with self._cond:
                    self._last_used_at = self.now_fn()
                return 200, {
                    "ok": True,
                    "text": "",
                    "speech": False,
                    "language": None,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                    "dropped_reason": "vad_no_speech",
                }

        if self._stop or self.now_fn() >= payload["deadline"]:
            return self._expired(started)
        raw_text, detected_lang, model_drop = self._run_stt(
            wav_for_stt, payload.get("language", self.default_language)
        )
        with self._cond:
            self._last_used_at = self.now_fn()

        if self._stop or self.now_fn() >= payload["deadline"]:
            return self._expired(started)
        if model_drop is not None:
            return 200, {
                "ok": True,
                "text": "",
                "speech": False,
                "language": None,
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "dropped_reason": model_drop,
            }

        cleaned, filter_drop = filter_asr_hallucination(
            raw_text, language=detected_lang
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if filter_drop is not None or not cleaned:
            return 200, {
                "ok": True,
                "text": "",
                "speech": False,
                "language": None,
                "elapsed_ms": elapsed_ms,
                "dropped_reason": filter_drop or "empty",
            }
        return 200, {
            "ok": True,
            "text": cleaned,
            "speech": True,
            "language": detected_lang,
            "elapsed_ms": elapsed_ms,
            "dropped_reason": None,
        }

    def _run_loop(self):
        while True:
            job = None
            should_idle_unload = False
            with self._cond:
                while not self._stop:
                    if self._queue:
                        job = self._queue.popleft()
                        break
                    if (
                        self._loaded
                        and self.idle_unload_s > 0.0
                        and self._last_used_at is not None
                    ):
                        remaining = self.idle_unload_s - (
                            self.now_fn() - self._last_used_at
                        )
                        if remaining <= 0.0:
                            should_idle_unload = True
                            break
                        max_wait = 0.05 if self.idle_unload_s <= 1.0 else 1.0
                        self._cond.wait(timeout=min(remaining, max_wait))
                    else:
                        self._cond.wait(timeout=1.0)
                if self._stop and job is None:
                    break

            if should_idle_unload:
                self._unload_models(reason="idle")
                continue

            if job is None:
                continue

            try:
                if job.kind == "unload":
                    self._unload_models(reason="request")
                    job.reply.put((200, {"ok": True, "loaded": False}))
                elif job.kind == "load":
                    self._load_models()
                    job.reply.put((200, self.health()))
                elif job.kind == "transcribe":
                    status, body = self._handle_transcribe(job.payload)
                    job.reply.put((status, body))
                else:
                    job.reply.put((400, {"ok": False, "error": "unknown job"}))
            except Exception as exc:
                with self._cond:
                    self._error = self._last_error = type(exc).__name__
                # Clear an unusable model; the next authorized /load or
                # transcribe can recover without restarting a peer process.
                self._unload_models(reason="error")
                print(
                    f"[video_asr] {job.kind} failed: {type(exc).__name__}",
                    file=sys.stderr,
                    flush=True,
                )
                if job.kind == "load":
                    err_health = self.health()
                    err_health["ok"] = False
                    job.reply.put((503, err_health))
                else:
                    job.reply.put(
                        (503, {"ok": False, "error": f"video_asr {type(exc).__name__}"})
                    )
            finally:
                # This thread idles indefinitely between videos. Never retain
                # a waveform or the last decoded text in the waiting frame.
                job.payload.clear()
                body = job = None
        # Only the inference thread can release an in-use Metal model, even
        # if shutdown's bounded wait has already expired.
        self._unload_models(reason="shutdown")


Inference = ASRWorker


def _encode_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _validate_sample_rate(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("invalid sample_rate")
    if not (MIN_SAMPLE_RATE <= value <= MAX_SAMPLE_RATE):
        raise ValueError("sample_rate out of range")
    return value


def _validate_language(value, default_language):
    if value is None:
        return default_language
    if not isinstance(value, str):
        raise ValueError("invalid language")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 32:
        raise ValueError("invalid language")
    return cleaned


def parse_transcribe_request(content_type, raw_body, query_string, default_language, *, with_timeout=False):
    """Parse and validate /transcribe JSON or raw PCM payload."""
    timeout_ms = MAX_JOB_MS
    if content_type == "application/json":
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise ValueError("invalid json") from exc
        if not isinstance(payload, dict):
            raise ValueError("json body must be an object")
        timeout_ms = payload.get("timeout_ms", MAX_JOB_MS)
        if type(timeout_ms) is not int or not 1 <= timeout_ms <= MAX_JOB_MS:
            raise ValueError("invalid timeout")
        b64 = payload.get("pcm16_b64")
        if not isinstance(b64, str) or not b64.strip():
            raise ValueError("missing pcm16_b64")
        try:
            pcm_bytes = base64.b64decode(b64.strip(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("invalid base64") from exc
        sample_rate = _validate_sample_rate(payload.get("sample_rate", TARGET_SR))
        language = _validate_language(payload.get("language"), default_language)
    else:
        pcm_bytes = raw_body
        qs = urllib.parse.parse_qs(query_string, keep_blank_values=False)
        raw_sr = qs.get("sample_rate", [str(TARGET_SR)])[0]
        try:
            sr_int = int(raw_sr)
        except ValueError as exc:
            raise ValueError("invalid sample_rate query") from exc
        sample_rate = _validate_sample_rate(sr_int)
        raw_lang = qs.get("language", [None])[0]
        language = _validate_language(raw_lang, default_language)

    if not pcm_bytes or len(pcm_bytes) % 2 != 0:
        raise ValueError("invalid pcm16 length")
    duration_s = (len(pcm_bytes) // 2) / float(sample_rate)
    if duration_s <= 0.0 or duration_s > MAX_AUDIO_DURATION_S:
        raise ValueError("audio duration out of bounds")
    result = pcm_bytes, sample_rate, language
    return (*result, timeout_ms) if with_timeout else result


class VideoASRHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30
    disable_nagle_algorithm = True

    def setup(self):
        try:
            super().setup()
        except OSError:
            if not self.disable_nagle_algorithm:
                raise
            self.disable_nagle_algorithm = False
            super().setup()

    def handle(self):
        try:
            super().handle()
        except (
            ConnectionResetError,
            BrokenPipeError,
            ConnectionAbortedError,
            TimeoutError,
            socket.timeout,
        ):
            self.close_connection = True

    def log_message(self, *args):
        pass

    def send_json(self, status, obj):
        data = _encode_json(obj)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.wfile.flush()

    def _check_host(self):
        host = self.headers.get("Host")
        if not host or not ALLOWED_HOST_RE.fullmatch(host.strip()):
            self.close_connection = True
            self.send_json(403, {"ok": False, "error": "forbidden host"})
            return False
        return True

    def _drain_body(self, size):
        if size <= 0:
            return b""
        data = self.rfile.read(size)
        if len(data) != size:
            self.close_connection = True
        return data

    def do_GET(self):
        if not self._check_host():
            return
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/health":
            self.send_json(200, {**self.server.worker.health(), "port": self.server.server_port})
        else:
            self.send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self._check_host():
            return
        if self.headers.get("Transfer-Encoding") is not None:
            self.close_connection = True
            self.send_json(413, {"ok": False, "error": "chunked encoding not allowed"})
            return

        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            if path in ("/load", "/unload"):
                size = 0
            else:
                self.close_connection = True
                self.send_json(413, {"ok": False, "error": "invalid body size"})
                return
        else:
            stripped_len = raw_len.strip()
            if not _CONTENT_LENGTH_RE.fullmatch(stripped_len):
                self.close_connection = True
                self.send_json(413, {"ok": False, "error": "invalid body size"})
                return
            size = int(stripped_len)
            if size < 0 or size > MAX_BODY_BYTES:
                self.close_connection = True
                self.send_json(413, {"ok": False, "error": "invalid body size"})
                return

        if path not in ("/load", "/unload", "/transcribe"):
            if size > 0:
                self._drain_body(size)
            self.send_json(404, {"ok": False, "error": "not found"})
            return

        raw_ct = self.headers.get("Content-Type", "")
        content_type = raw_ct.split(";", 1)[0].strip().lower()

        if path == "/transcribe":
            if content_type not in ALLOWED_TRANSCRIBE_CONTENT_TYPES:
                if size > 0:
                    self._drain_body(size)
                self.send_json(415, {"ok": False, "error": "unsupported content type"})
                return
        else:
            if size > 0 and content_type != "application/json":
                self._drain_body(size)
                self.send_json(415, {"ok": False, "error": "unsupported content type"})
                return

        raw_body = self._drain_body(size) if size > 0 else b""
        if len(raw_body) != size:
            return

        worker = self.server.worker
        if path in ("/load", "/unload"):
            if size > 0:
                try:
                    req_obj = json.loads(raw_body.decode("utf-8"))
                    if not isinstance(req_obj, dict):
                        raise ValueError("not a dict")
                except Exception:
                    self.send_json(400, {"ok": False, "error": "invalid request"})
                    return
            if path == "/load":
                status, body = worker.load_sync()
            else:
                status, body = worker.unload_sync()
            self.send_json(status, body)
            return

        try:
            pcm_bytes, sample_rate, language, timeout_ms = parse_transcribe_request(
                content_type, raw_body, parsed.query, worker.default_language, with_timeout=True
            )
        except ValueError:
            self.send_json(400, {"ok": False, "error": "invalid audio request"})
            return

        status, body = worker.transcribe_sync(
            pcm_bytes, sample_rate=sample_rate, language=language, timeout_ms=timeout_ms
        )
        self.send_json(status, body)


def main():
    port = _parse_int_env("VIDEO_ASR_PORT", DEFAULT_PORT, minimum=1)
    if port > 65535:
        raise SystemExit("Invalid VIDEO_ASR_PORT")

    worker = ASRWorker()
    server = VideoASRHTTPServer(("127.0.0.1", port), Handler)
    server.worker = worker

    shutting_down = threading.Event()

    def _handle_signal(_signum, _frame):
        if shutting_down.is_set():
            return
        shutting_down.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    print(
        f"[video_asr] 127.0.0.1:{port} kind={worker.model_kind} "
        f"idle_unload_s={worker.idle_unload_s}",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
        worker.shutdown()


if __name__ == "__main__":
    main()
