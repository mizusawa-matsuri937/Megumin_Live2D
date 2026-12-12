"""Thread-safe short-term + long-term (L1) conversation memory store for Megumin Live2D Studio.

100% Python standard library implementation providing:
- Unified conservative token estimator `estimate_tokens()` shared across L0/L1/L2
- Base polymorphic `MemoryStore` with in-memory sliding window (preserving legacy 4-key
  `{"ja", "zh", "emotion", "lang"}` segments and normalized 6-key choreography segments with
  optional `"intensity"` and `"flavor"`), monotonic `_turn_seq`, `_clear_generation`,
  long-term profile facts, explosion score history, and `<= 350` token L1 assembly
- `SQLiteMemoryStore(MemoryStore)` backed by stdlib `sqlite3` (WAL mode, `busy_timeout=5000`,
  `RLock` serialization, chronological restart recovery, monotonic `source_turn_id` guard,
  atomic `expected_clear_gen` gating, and automatic rollback/close degradation to in-memory)
- Pure-stdlib deterministic rule extractor `extract_memory_updates()` with secret filtering
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
from typing import Any, Mapping, Sequence

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))

VALID_FACT_CATEGORIES = frozenset(
    {"address_name", "voice_lang", "preference", "schedule", "milestone"}
)
MAX_PREFERENCE_FACTS = 10
MAX_EXPLOSION_SCORES = 20

_CJK_RE = re.compile(r"[\u2e80-\u9fff\u3040-\u30ff\u3000-\u303f\uff00-\uffef]")

_LOCAL_SECRET_RE = re.compile(
    r"(?:(?i:(?<![A-Za-z0-9_])Bearer\s+)|(?<![A-Za-z0-9_])sk-)[A-Za-z0-9._-]+"
    r"|(?i:(?<![A-Za-z0-9_])(?:DEEPSEEK_API_KEY|LLM_API_KEY|OPENAI_API_KEY|api_key)\s*[:=]\s*['\"]?)[^\s'\",;&，。！？]+"
)

# Voice language switch patterns (design.md §3.3 + Module B + OOS hardening)
_VOICE_LANG_ZH_RE = re.compile(
    r"(?:(?:请|以后|接下来|从现在起|默认)?(?:直接)?(?:用|说|讲|换成|切到|改成)\s*(?:中文|普通话|汉语|国语)"
    r"|(?:请|以后|接下来|从现在起|默认)?(?:直接)?(?:中文|普通话|汉语|国语)(?:聊(?:天)?|对话|交流))"
)
_VOICE_LANG_JA_RE = re.compile(
    r"(?:(?:请|以后|接下来|从现在起|默认)?(?:用回?|说回?|讲回?|换回?|切回?|改回?|换成|改成|恢复)\s*(?:日语|日文)"
    r"|(?:请|以后|接下来|从现在起|默认)?(?:日语|日文)(?:聊(?:天)?|对话|交流))"
)
_CLAUSE_SPLIT_RE = re.compile(r"[，,。！？!?\n；;]+")
_VOICE_NEGATED_PREFIX_RE = re.compile(
    r"(?:别|不要|不用|不必|不想|不需要|不许|不可|不能|勿|莫|没必要|无须|无需)"
    r"(?:再|一直|老是|老|总是|总|继续|直接|跟我|对我|给我|向我|在这里|在这|这儿)?\s*$"
)
_VOICE_CAPABILITY_PREFIX_RE = re.compile(
    r"(?:会不会|(?<!不)会|能不能|能否|可不可以|懂不懂|擅长)\s*$"
)
_VOICE_TASK_SUFFIX_RE = re.compile(
    r"^\s*(?:翻译|译|怎么说|怎么讲|怎么念|怎么读|怎么写|怎么表达|怎么称呼|"
    r"叫什么|是什么|是什么意思|解释一下|解释|写|打字|记笔记|做笔记|搜|查|背|考|学|念|"
    r"讲课|授课|发言|演讲|开会|唱(?:歌)?|(?:聊|说|讲|发|回)过)"
)
_VOICE_NARRATION_SUBJECT_RE = re.compile(
    r"(?:我们?|他们?|她们?|老师|老板|同事|朋友|爸妈|客户|别人)"
)
_VOICE_MEGUMIN_DIRECTED_RE = re.compile(
    r"(?:你|惠惠|めぐみん|跟我|陪我|对我|和我|听你)"
)

# Symmetrical 4-quote + unquoted address_name extraction (boundary + optional imperative cue)
_ADDRESS_NAME_RE = re.compile(
    r"(?:^|(?<=[\s，,。！？!?\n；;：:])|(?<=但)|(?<=不过)|(?<=但是)|(?<=而))"
    r"(?:(?:请|以后|平时|直接|你就|你可以|你以后|你平时|你直接|你|惠惠|从今以后|从现在起|今后|往后|就|麻烦你)\s*){0,3}"
    r"(?:叫我|称呼我为|称呼我)\s*"
    r"(?:「([^「」\s]{1,14})」|“([^“”\s]{1,14})”|\"([^\"\s]{1,14})\"|'([^'\s]{1,14})'"
    r"|([^\s，。！？,!?；;「」“”\"'（）()]{1,24}))"
)
_ADDRESS_TRAILING_PARTICLES_RE = re.compile(
    r"(?:吧|呀|啊|哦|喔|啦|呢|嘛|就行|就好|即可|好啦|好了)+$"
)
_ADDRESS_NAME_BLACKLIST = frozenset({"", "为", "什么", "谁", "笨蛋", "和真"})
_ADDRESS_INTERROGATIVE_OR_COMPLEMENT_RE = re.compile(
    r"^(?:干嘛?|干什么|干啥|做什么|搞什么|有事|有什么事|何事|一下|一声|起床|起来)|[吗呢？?]$"
)
_ADDRESS_VERB_PHRASE_RE = re.compile(
    r"(?:加班|早点|帮忙|回家|吃饭|看电影|一起去|去看|去玩|去吃|去买|去喝|"
    r"起床|睡觉|开会|上班|下班|做作业|写作业|买咖啡|买东西|写代码|干活|做事|"
    r"过去|过来|出来|出去|回来)"
)
_MAX_UNQUOTED_ADDRESS_CHARS = 8

# Preference / schedule / milestone / explosion score patterns (design.md §3.3 + Module B + OOS)
_PREFERENCE_RE = re.compile(
    r"(?:顺便)?(?:记住)?我((?:平时|深夜|晚上|早上|最|超|特别|很){0,2})"
    r"(喜欢(?:吃|喝|玩|看)?|爱(?:吃|喝|玩|看)|偏好|讨厌|不爱(?:吃|喝)|忌口|不吃)\s*"
    r"([^，。！？,!?；;\n]{1,22})"
)
_PREFERENCE_IDIOM_OBJ_RE = re.compile(
    r"^(?:这套|那套|你这套|你那套|这一套|那一套|你这一套|你那一套|你|他|她|它|这|那)"
)
_SCHEDULE_RE = re.compile(
    r"我(?:每天|一般|平时|通常)([^，。！？,!?；;\n]{2,22}(?:起床|睡觉|下班|熬夜|休息))"
)
_MILESTONE_RE = re.compile(
    r"我?((?:明天|后天|下周|这周|最近)(?:有|要|准备)[^，。！？,!?；;\n]{2,24})"
)
_EXPLOSION_TOPIC_KEYWORDS = (
    "爆裂",
    "咏唱",
    "エクスプロージョン",
    "这发",
    "那发",
    "这一发",
    "那一发",
)
_NON_EXPLOSION_SCORE_CONTEXT_RE = re.compile(
    r"(?:考试|期末|期中|老师|豆瓣|电影|影评|测验|作业|试卷|成绩|数学|语文|英语|物理|化学|"
    r"信誉分|信用分|驾照|扣分|扣了|篮球|足球|排位|上分|外卖|差评|好评)"
)
_EXPLOSION_SCORE_RE = re.compile(
    r"(?:打|给|评|算你|这发|那发|这一发|那一发|爆裂(?:魔法)?)[^0-9\n]{0,10}(\d{1,3})\s*分"
    r"(?!钟|之一|享|析|裂|身|寸|钱|店|部|成|手|辨|明|配|贝|秒)"
)
_BARE_EXPLOSION_SCORE_RE = re.compile(
    r"(?:^|[，,。！？!?\s])(?:满分\s*)?(\d{2,3})\s*分"
    r"(?!钟|之一|享|析|裂|身|寸|钱|店|部|成|手|辨|明|配|贝|秒)"
)

_L1_SWITCH_JA_DIRECTIVE = (
    '- 【本轮语言切换指令】用户要求立即切回日语配音：本轮每段必须输出 "lang": "ja"，'
    '且 "ja" 必须填满 30~95 字非空纯日文口语台词（严禁沿用历史消息中的空串 "ja": ""）！'
)
_L1_SWITCH_ZH_DIRECTIVE = (
    '- 【本轮语言切换指令】用户要求切换为中文语音：本轮请输出 "lang": "zh", "ja": ""，'
    '且 "zh" 为单段<=85字自然洁净中文口语。'
)
_L1_PERSISTED_ZH_PREF_LINE = (
    '- 默认语音偏好：用户偏好惠惠直接用中文语音交流'
    '（默认输出 "lang": "zh", "ja": ""，单段<=85字洁净口语，直到用户要求换回日语）。'
)

_SQLITE_DDL = (
    """
    CREATE TABLE IF NOT EXISTS schema_meta (
        meta_key   TEXT PRIMARY KEY,
        meta_value TEXT NOT NULL,
        updated_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dialogue_turns (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        turn_index    INTEGER NOT NULL,
        user_text     TEXT    NOT NULL,
        assistant_raw TEXT    NOT NULL,
        segments_json TEXT    NOT NULL,
        created_at    REAL    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_dialogue_turns_id
        ON dialogue_turns (id DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS user_profile_facts (
        fact_key       TEXT    PRIMARY KEY,
        category       TEXT    NOT NULL CHECK (category IN (
                           'address_name',
                           'voice_lang',
                           'preference',
                           'schedule',
                           'milestone'
                       )),
        fact_value     TEXT    NOT NULL,
        salience       REAL    NOT NULL DEFAULT 1.0,
        source_turn_id INTEGER,
        updated_at     REAL    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_profile_cat_updated
        ON user_profile_facts (category, updated_at DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS explosion_scores (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        score            INTEGER NOT NULL CHECK (score BETWEEN 0 AND 999),
        note             TEXT    NOT NULL DEFAULT '',
        source_user_text TEXT    NOT NULL DEFAULT '',
        created_at       REAL    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_explosion_scores_created
        ON explosion_scores (created_at DESC)
    """,
)


def estimate_tokens(text: str) -> int:
    """Unified conservative CJK/kana/fullwidth + ASCII token estimator shared by L0/L1/L2."""
    if not text:
        return 0
    s = text if isinstance(text, str) else str(text)
    cjk_count = len(_CJK_RE.findall(s))
    other_count = len(s) - cjk_count
    return int(math.ceil(cjk_count * 0.75 + other_count * 0.32))


_VALID_EMOTIONS = frozenset(
    {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
)
_VALID_INTENSITIES = frozenset({"low", "mid", "high"})
_VALID_FLAVORS = frozenset(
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


def _normalize_lang(raw_lang: Any) -> str:
    if isinstance(raw_lang, str) and raw_lang.strip().lower() == "zh":
        return "zh"
    return "ja"


def _normalize_emotion_fallback(raw_emotion: Any) -> str:
    key = raw_emotion.strip().lower() if isinstance(raw_emotion, str) else ""
    return key if key in _VALID_EMOTIONS else "neutral"


def _normalize_flavor_fallback(raw_flavor: Any) -> str:
    if isinstance(raw_flavor, str):
        key = raw_flavor.strip().lower()
        if key in _VALID_FLAVORS:
            return key
    return "default"


def _normalize_intensity_fallback(
    raw_intensity: Any,
    emotion: str = "neutral",
    flavor: str = "default",
) -> str:
    if isinstance(raw_intensity, str):
        key = raw_intensity.strip().lower()
        if key in _VALID_INTENSITIES:
            return key
    norm_emo = _normalize_emotion_fallback(emotion)
    norm_flv = _normalize_flavor_fallback(flavor)
    if norm_emo == "neutral" and norm_flv == "default":
        return "low"
    return "mid"


def _resolve_segment_choreography(seg: Mapping[str, Any]) -> dict[str, str]:
    """Delegate to llm_client.resolve_segment_choreography without top-level circular imports."""
    try:
        import llm_client as _lc

        fn = getattr(_lc, "resolve_segment_choreography", None)
        if callable(fn):
            return fn(seg)
    except Exception:
        pass
    try:
        from . import llm_client as _lc_rel

        fn_rel = getattr(_lc_rel, "resolve_segment_choreography", None)
        if callable(fn_rel):
            return fn_rel(seg)
    except Exception:
        pass
    emotion = _normalize_emotion_fallback(seg.get("emotion"))
    lang = _normalize_lang(seg.get("lang"))
    flavor = _normalize_flavor_fallback(seg.get("flavor"))
    intensity = _normalize_intensity_fallback(
        seg.get("intensity"), emotion=emotion, flavor=flavor
    )
    raw_ja = seg.get("ja", "")
    raw_zh = seg.get("zh", "")
    return {
        "ja": "" if raw_ja is None else str(raw_ja),
        "zh": "" if raw_zh is None else str(raw_zh),
        "emotion": emotion,
        "lang": lang,
        "intensity": intensity,
        "flavor": flavor,
    }


def _resolve_db_path(raw_path: str) -> str:
    cleaned = (raw_path or "data/memory.sqlite3").strip()
    if cleaned == ":memory:":
        return ":memory:"
    if os.path.isabs(cleaned):
        return cleaned
    prefix = "Megumin_Live2D_Studio/"
    if cleaned.startswith(prefix):
        cleaned = cleaned[len(prefix) :]
    return os.path.abspath(os.path.join(STUDIO_DIR, cleaned))


def _looks_like_secret(text: str) -> bool:
    if not isinstance(text, str) or not text:
        return False
    if _LOCAL_SECRET_RE.search(text):
        return True
    try:
        import llm_client as _lc

        pat = getattr(_lc, "_SECRET_REDACT_RE", None)
        if pat is not None and pat.search(text):
            return True
    except Exception:
        pass
    return False


def _redact_for_log(text: str) -> str:
    s = text if isinstance(text, str) else str(text)
    s = _LOCAL_SECRET_RE.sub("[REDACTED]", s)
    try:
        import llm_client as _lc

        fn = getattr(_lc, "redact_secrets", None)
        if callable(fn):
            s = fn(s)
    except Exception:
        pass
    return s


def detect_voice_lang_intent(user_text: str) -> str | None:
    """Detect whether the current user message gives a valid imperative to switch to 'zh' or 'ja'.

    Rejects negated commands ("别说中文"), capability questions ("你会说中文吗"),
    translation/teaching tasks ("用中文翻译一下", "用日语怎么说"), and 1st/3rd-person
    narration ("我今天用中文写了一下午论文"). When a sentence negates one language and
    commands the other ("别用日语了，换成中文吧"), the last valid imperative wins.
    """
    if not isinstance(user_text, str) or not user_text.strip():
        return None

    last_intent: str | None = None
    for raw_clause in _CLAUSE_SPLIT_RE.split(user_text):
        clause = raw_clause.strip()
        if not clause:
            continue
        valid_hits: list[tuple[int, str]] = []
        for lang, pat in (("ja", _VOICE_LANG_JA_RE), ("zh", _VOICE_LANG_ZH_RE)):
            for m in pat.finditer(clause):
                prefix = clause[: m.start()]
                suffix = clause[m.end() :]
                if _VOICE_NEGATED_PREFIX_RE.search(prefix):
                    continue
                if _VOICE_CAPABILITY_PREFIX_RE.search(prefix):
                    continue
                if _VOICE_TASK_SUFFIX_RE.search(suffix):
                    continue
                if _VOICE_NARRATION_SUBJECT_RE.search(prefix) and not _VOICE_MEGUMIN_DIRECTED_RE.search(clause):
                    continue
                valid_hits.append((m.end(), lang))
        if valid_hits:
            valid_hits.sort(key=lambda item: item[0])
            last_intent = valid_hits[-1][1]
    return last_intent


_detect_voice_lang_intent = detect_voice_lang_intent


def _fact_rank_score(fact: Mapping[str, Any], now: float) -> float:
    salience = float(fact.get("salience", 1.0))
    updated_at = float(fact.get("updated_at", now))
    age_days = max(0.0, (now - updated_at) / 86400.0)
    return salience * (0.95 ** age_days)


def extract_memory_updates(
    user_text: str,
    segments: Sequence[Mapping[str, Any]] = (),
    prev_segments: Sequence[Mapping[str, Any]] = (),
    *,
    source_turn_id: int | None = None,
) -> dict[str, Any]:
    """Pure-stdlib deterministic rule extractor for L1 profile facts & explosion scores.

    Filters secret-like values so credentials are never persisted into long-term memory.
    """
    facts: list[dict[str, Any]] = []
    explosion_scores: list[dict[str, Any]] = []
    if not isinstance(user_text, str) or not user_text.strip():
        return {
            "facts": facts,
            "explosion_scores": explosion_scores,
            "source_turn_id": source_turn_id,
        }

    text = user_text.strip()

    # 1. Default voice language preference
    lang_intent = detect_voice_lang_intent(text)
    if lang_intent in ("ja", "zh"):
        facts.append(
            {
                "fact_key": "user:voice_lang",
                "fact_value": lang_intent,
                "category": "voice_lang",
                "salience": 1.6,
                "source_turn_id": source_turn_id,
            }
        )

    # 2. User address name (last valid imperative match; symmetrical 4-quote + unquoted <=8 chars)
    chosen_address: str | None = None
    for addr_match in _ADDRESS_NAME_RE.finditer(text):
        prefix_before = text[: addr_match.start()]
        if _VOICE_NEGATED_PREFIX_RE.search(prefix_before):
            continue
        # Skip interrogative clauses ending with ? or ？
        tail_after = text[addr_match.end() :]
        m_delim = _CLAUSE_SPLIT_RE.search(tail_after)
        delim_str = m_delim.group(0) if m_delim else ""
        if "?" in delim_str or "？" in delim_str:
            continue

        quoted_val = next((g for g in addr_match.groups()[:4] if g is not None), None)
        if quoted_val is not None:
            candidate_name = quoted_val.strip()
        else:
            raw_unquoted = (addr_match.group(5) or "").strip()
            if _ADDRESS_INTERROGATIVE_OR_COMPLEMENT_RE.search(raw_unquoted):
                continue
            candidate_name = _ADDRESS_TRAILING_PARTICLES_RE.sub("", raw_unquoted).strip()
            if len(candidate_name) > _MAX_UNQUOTED_ADDRESS_CHARS:
                continue
            if _ADDRESS_INTERROGATIVE_OR_COMPLEMENT_RE.search(candidate_name):
                continue
            if _ADDRESS_VERB_PHRASE_RE.search(candidate_name):
                continue
        if (
            candidate_name
            and candidate_name not in _ADDRESS_NAME_BLACKLIST
            and not _looks_like_secret(candidate_name)
        ):
            chosen_address = candidate_name

    if chosen_address:
        facts.append(
            {
                "fact_key": "user:address_name",
                "fact_value": chosen_address,
                "category": "address_name",
                "salience": 1.5,
                "source_turn_id": source_turn_id,
            }
        )

    # 3. Preferences / dislikes / dietary habits
    seen_pref_keys: set[str] = set()
    for m_pref in _PREFERENCE_RE.finditer(text):
        modifier = (m_pref.group(1) or "").strip()
        verb = (m_pref.group(2) or "").strip()
        obj = (m_pref.group(3) or "").strip()
        if not obj or _looks_like_secret(obj):
            continue
        if _PREFERENCE_IDIOM_OBJ_RE.search(obj):
            continue
        pref_val = f"{modifier}{verb}{obj}".strip()
        if not pref_val or _looks_like_secret(pref_val):
            continue
        pref_key = f"pref:{pref_val[:32]}"
        if pref_key in seen_pref_keys:
            continue
        seen_pref_keys.add(pref_key)
        facts.append(
            {
                "fact_key": pref_key,
                "fact_value": pref_val,
                "category": "preference",
                "salience": 1.2,
                "source_turn_id": source_turn_id,
            }
        )

    # 4. Schedule habits
    for m_sched in _SCHEDULE_RE.finditer(text):
        sched_val = (m_sched.group(1) or "").strip()
        if sched_val and not _looks_like_secret(sched_val):
            facts.append(
                {
                    "fact_key": f"sched:{sched_val[:28]}",
                    "fact_value": sched_val,
                    "category": "schedule",
                    "salience": 1.1,
                    "source_turn_id": source_turn_id,
                }
            )

    # 5. Upcoming milestones / events
    for m_mile in _MILESTONE_RE.finditer(text):
        mile_val = (m_mile.group(1) or "").strip()
        if mile_val and not _looks_like_secret(mile_val):
            facts.append(
                {
                    "fact_key": f"mile:{mile_val[:28]}",
                    "fact_value": mile_val,
                    "category": "milestone",
                    "salience": 1.1,
                    "source_turn_id": source_turn_id,
                }
            )

    # 6. Explosion score history (0..999)
    has_explosion_topic = any(kw in text for kw in _EXPLOSION_TOPIC_KEYWORDS)
    has_prev_excited = any(
        isinstance(seg, Mapping) and seg.get("emotion") == "excited"
        for seg in prev_segments
    )
    has_non_explosion_ctx = bool(_NON_EXPLOSION_SCORE_CONTEXT_RE.search(text))
    if (
        (has_explosion_topic or has_prev_excited)
        and not has_non_explosion_ctx
        and not _looks_like_secret(text)
    ):
        score_match = _EXPLOSION_SCORE_RE.search(text)
        if score_match is None and has_prev_excited:
            score_match = _BARE_EXPLOSION_SCORE_RE.search(text)
        if score_match:
            try:
                score_val = int(score_match.group(1))
            except (TypeError, ValueError):
                score_val = -1
            if 0 <= score_val <= 999:
                snippet = _redact_for_log(score_match.group(0).strip())[:48]
                explosion_scores.append(
                    {
                        "score": score_val,
                        "note": snippet,
                        "source_user_text": _redact_for_log(text)[:120],
                    }
                )

    return {
        "facts": facts,
        "explosion_scores": explosion_scores,
        "source_turn_id": source_turn_id,
    }


@dataclasses.dataclass(frozen=True)
class MemoryProfileSnapshot:
    backend: str  # "sqlite" | "memory" | "sqlite_degraded_memory"
    degraded: bool
    turn_count: int
    max_turns: int
    default_voice_lang: str  # "ja" | "zh"
    facts: list[dict[str, Any]]
    explosion_scores: list[dict[str, Any]]
    l1_token_estimate: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "backend": self.backend,
            "degraded": self.degraded,
            "turn_count": self.turn_count,
            "max_turns": self.max_turns,
            "default_voice_lang": self.default_voice_lang,
            "facts": [dict(f) for f in self.facts],
            "explosion_scores": [dict(s) for s in self.explosion_scores],
            "l1_token_estimate": self.l1_token_estimate,
        }


class MemoryStore:
    """Thread-safe sliding window + in-memory L1 profile store.

    Provides the full polymorphic L1 interface shared with `SQLiteMemoryStore` so
    `LLM_MEMORY_BACKEND="memory"` and SQLite degradation paths behave identically.
    """

    def __init__(self, max_turns: int = 10) -> None:
        self._max_turns = max(1, int(max_turns))
        self._lock = threading.RLock()
        self._turns: list[dict[str, Any]] = []
        self._turn_seq: int = 0
        self._clear_generation: int = 0
        self._facts: dict[str, dict[str, Any]] = {}
        self._explosion_scores: list[dict[str, Any]] = []
        self._score_seq: int = 0
        self.degraded_to_memory: bool = False

    @property
    def max_turns(self) -> int:
        return self._max_turns

    @property
    def backend_name(self) -> str:
        return "memory"

    def get_clear_generation(self) -> int:
        with self._lock:
            return self._clear_generation

    @staticmethod
    def _clean_segments(
        normalized_segments: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, str]]:
        cleaned: list[dict[str, str]] = []
        for seg in normalized_segments:
            if not isinstance(seg, Mapping):
                continue
            resolved = _resolve_segment_choreography(seg)
            if "intensity" in seg or "flavor" in seg:
                cleaned.append(resolved)
            else:
                cleaned.append(
                    {
                        "ja": resolved["ja"],
                        "zh": resolved["zh"],
                        "emotion": resolved["emotion"],
                        "lang": resolved["lang"],
                    }
                )
        return cleaned

    def append_turn(
        self,
        user_text: str,
        normalized_segments: Sequence[Mapping[str, Any]],
        max_turns: int | None = None,
    ) -> dict[str, Any]:
        """Append one completed turn (preserving 4-key legacy or 6-key choreography) and enforce window size."""
        clean_segments = self._clean_segments(normalized_segments)
        assistant_raw = json.dumps({"segments": clean_segments}, ensure_ascii=False)
        now = time.time()
        with self._lock:
            self._turn_seq += 1
            record: dict[str, Any] = {
                "turn_index": self._turn_seq,
                "user": str(user_text),
                "assistant_raw": assistant_raw,
                "segments": clean_segments,
                "timestamp": now,
            }
            self._turns.append(record)
            limit = self._max_turns if max_turns is None else max(1, int(max_turns))
            if len(self._turns) > limit:
                self._turns = self._turns[-limit:]
            return self._clone_record(record)

    def get_context_messages(
        self, max_turns: int | None = None
    ) -> list[dict[str, str]]:
        """Return up to `max_turns` recent turns as OpenAI chat messages."""
        with self._lock:
            limit = self._max_turns if max_turns is None else max(0, int(max_turns))
            if limit <= 0 or not self._turns:
                return []
            window = self._turns[-limit:]
            messages: list[dict[str, str]] = []
            for turn in window:
                messages.append({"role": "user", "content": turn["user"]})
                messages.append({"role": "assistant", "content": turn["assistant_raw"]})
            return messages

    def get_history(self) -> list[dict[str, Any]]:
        """Return a deep-copied chronological snapshot of stored dialogue turns."""
        with self._lock:
            return [self._clone_record(turn) for turn in self._turns]

    def _default_voice_lang_locked(self) -> str:
        vf = self._facts.get("user:voice_lang")
        if vf and str(vf.get("fact_value", "")).strip().lower() == "zh":
            return "zh"
        return "ja"

    def get_default_voice_lang(self) -> str:
        with self._lock:
            return self._default_voice_lang_locked()

    def _upsert_fact_memory_locked(
        self,
        fact_key: str,
        fact_value: str,
        category: str,
        salience: float,
        source_turn_id: int | None,
        now: float,
    ) -> tuple[bool, list[str]]:
        key = str(fact_key).strip()
        val = str(fact_value).strip()
        if not key or not val or _looks_like_secret(key) or _looks_like_secret(val):
            return False, []
        cat = category if category in VALID_FACT_CATEGORIES else "preference"
        sal = float(salience)
        tid = int(source_turn_id) if source_turn_id is not None else None

        existing = self._facts.get(key)
        if existing is not None and tid is not None:
            prev_tid = existing.get("source_turn_id")
            if prev_tid is not None and tid < int(prev_tid):
                return False, []

        if tid is not None and tid > self._turn_seq:
            self._turn_seq = tid

        self._facts[key] = {
            "fact_key": key,
            "category": cat,
            "fact_value": val,
            "salience": sal,
            "source_turn_id": (
                tid
                if tid is not None
                else (existing.get("source_turn_id") if existing is not None else None)
            ),
            "updated_at": now,
        }

        evicted_keys: list[str] = []
        if cat == "preference":
            pref_items = [
                f for f in self._facts.values() if f["category"] == "preference"
            ]
            if len(pref_items) > MAX_PREFERENCE_FACTS:
                pref_items.sort(
                    key=lambda f: (
                        1 if f["fact_key"] == key else 0,
                        _fact_rank_score(f, now),
                        float(f["updated_at"]),
                    ),
                    reverse=True,
                )
                for victim in pref_items[MAX_PREFERENCE_FACTS:]:
                    vkey = victim["fact_key"]
                    self._facts.pop(vkey, None)
                    evicted_keys.append(vkey)

        return True, evicted_keys

    def upsert_fact(
        self,
        fact_key: str,
        fact_value: str,
        category: str = "preference",
        salience: float = 1.0,
        source_turn_id: int | None = None,
    ) -> bool:
        now = time.time()
        with self._lock:
            ok, _ = self._upsert_fact_memory_locked(
                fact_key, fact_value, category, salience, source_turn_id, now
            )
            return ok

    def _record_score_memory_locked(
        self,
        score: int,
        note: str,
        source_user_text: str,
        now: float,
        row_id: int | None = None,
    ) -> dict[str, Any]:
        score_int = max(0, min(999, int(score)))
        clean_note = _redact_for_log(str(note or "").strip())[:48]
        clean_src = _redact_for_log(str(source_user_text or "").strip())[:120]
        if row_id is None:
            self._score_seq += 1
            eff_id = self._score_seq
        else:
            eff_id = int(row_id)
            if eff_id > self._score_seq:
                self._score_seq = eff_id
        entry = {
            "id": eff_id,
            "score": score_int,
            "note": clean_note,
            "source_user_text": clean_src,
            "created_at": now,
        }
        self._explosion_scores.insert(0, entry)
        if len(self._explosion_scores) > MAX_EXPLOSION_SCORES:
            self._explosion_scores = self._explosion_scores[:MAX_EXPLOSION_SCORES]
        return dict(entry)

    def record_explosion_score(
        self,
        score: int,
        note: str = "",
        source_user_text: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            return self._record_score_memory_locked(
                score, note, source_user_text, now
            )

    def apply_extracted_updates(
        self,
        updates: Mapping[str, Any],
        expected_clear_gen: int | None = None,
        source_turn_id: int | None = None,
    ) -> bool:
        if not isinstance(updates, Mapping):
            return False
        now = time.time()
        with self._lock:
            if (
                expected_clear_gen is not None
                and int(expected_clear_gen) != self._clear_generation
            ):
                return False
            eff_turn_id = (
                source_turn_id
                if source_turn_id is not None
                else updates.get("source_turn_id")
            )
            for item in updates.get("facts") or ():
                if not isinstance(item, Mapping):
                    continue
                self._upsert_fact_memory_locked(
                    fact_key=str(item.get("fact_key", "")),
                    fact_value=str(item.get("fact_value", "")),
                    category=str(item.get("category", "preference")),
                    salience=float(item.get("salience", 1.0)),
                    source_turn_id=(
                        item.get("source_turn_id")
                        if item.get("source_turn_id") is not None
                        else eff_turn_id
                    ),
                    now=now,
                )
            for sc in updates.get("explosion_scores") or ():
                if not isinstance(sc, Mapping):
                    continue
                self._record_score_memory_locked(
                    score=int(sc.get("score", 0)),
                    note=str(sc.get("note", "")),
                    source_user_text=str(sc.get("source_user_text", "")),
                    now=now,
                )
            return True

    def get_long_term_context(
        self,
        token_budget: int = 350,
        current_user_msg: str = "",
    ) -> str:
        """Assemble L1 long-term profile block strictly within `token_budget` tokens.

        When `current_user_msg` requests switching back to Japanese, immediately suppresses
        stale persisted `voice_lang == "zh"` and injects a top-priority Japanese switch-back
        directive so the model does not emit empty `"ja": ""`.
        """
        budget = int(token_budget)
        if budget <= 0:
            return ""
        now = time.time()
        current_intent = detect_voice_lang_intent(current_user_msg)

        with self._lock:
            stored_voice_lang = self._default_voice_lang_locked()
            addr_fact = self._facts.get("user:address_name")
            other_facts = [
                dict(f)
                for k, f in self._facts.items()
                if k not in ("user:voice_lang", "user:address_name")
            ]
            scores_copy = [dict(s) for s in self._explosion_scores]

        candidate_lines: list[str] = []

        # Priority 1: Current-turn language switch directive or persisted Chinese preference
        if current_intent == "ja":
            candidate_lines.append(_L1_SWITCH_JA_DIRECTIVE)
        elif current_intent == "zh":
            candidate_lines.append(_L1_SWITCH_ZH_DIRECTIVE)
        elif stored_voice_lang == "zh":
            candidate_lines.append(_L1_PERSISTED_ZH_PREF_LINE)

        # Priority 2: User address name
        if addr_fact and str(addr_fact.get("fact_value", "")).strip():
            candidate_lines.append(
                f"- 用户称呼：{str(addr_fact['fact_value']).strip()}"
            )

        # Priority 3: Recent 3 explosion scores + historical max
        if scores_copy:
            recent_3 = scores_copy[:3]
            best_score = max(int(s["score"]) for s in scores_copy)
            parts: list[str] = []
            for s in recent_3:
                note = str(s.get("note", "")).strip()
                if note:
                    parts.append(f"{int(s['score'])}分({note[:18]})")
                else:
                    parts.append(f"{int(s['score'])}分")
            candidate_lines.append(
                f"- 近期爆裂打分：{'、'.join(parts)}；历史最高{best_score}分"
            )

        # Priority 4: Remaining facts ranked by salience * (0.95 ** age_days)
        other_facts.sort(
            key=lambda f: (
                _fact_rank_score(f, now),
                float(f.get("updated_at", 0.0)),
                str(f.get("fact_key", "")),
            ),
            reverse=True,
        )
        cat_labels = {
            "preference": "偏好",
            "schedule": "作息",
            "milestone": "近期事项",
        }
        for f in other_facts:
            lbl = cat_labels.get(str(f.get("category", "")), "记忆")
            val = str(f.get("fact_value", "")).strip()
            if val:
                candidate_lines.append(f"- {lbl}：{val}")

        if not candidate_lines:
            return ""

        header = "【用户长期画像与记忆】"
        selected: list[str] = []
        for line in candidate_lines:
            trial = "\n".join([header, *selected, line])
            if estimate_tokens(trial) <= budget:
                selected.append(line)
            elif not selected:
                # Try fitting without header if budget is extremely small
                if estimate_tokens(line) <= budget:
                    return line
                break

        if not selected:
            return ""
        return "\n".join([header, *selected])

    def get_profile_snapshot(self) -> MemoryProfileSnapshot:
        with self._lock:
            facts_list = [
                {
                    "fact_key": f["fact_key"],
                    "category": f["category"],
                    "fact_value": f["fact_value"],
                    "salience": f["salience"],
                    "source_turn_id": f["source_turn_id"],
                    "updated_at": f["updated_at"],
                }
                for f in sorted(
                    self._facts.values(),
                    key=lambda x: (-float(x["updated_at"]), str(x["fact_key"])),
                )
            ]
            scores_list = [dict(s) for s in self._explosion_scores]
            l1_est = estimate_tokens(self.get_long_term_context(token_budget=350))
            return MemoryProfileSnapshot(
                backend=self.backend_name,
                degraded=self.degraded_to_memory,
                turn_count=len(self._turns),
                max_turns=self._max_turns,
                default_voice_lang=self._default_voice_lang_locked(),
                facts=facts_list,
                explosion_scores=scores_list,
                l1_token_estimate=l1_est,
            )

    def clear_by_scope(self, scope: str = "session") -> dict[str, Any]:
        if scope not in ("session", "all"):
            raise ValueError(f"Invalid clear scope: {scope!r}")
        with self._lock:
            cleared_turns = len(self._turns)
            self._turns.clear()
            if scope == "all":
                cleared_facts = len(self._facts)
                cleared_scores = len(self._explosion_scores)
                self._facts.clear()
                self._explosion_scores.clear()
                self._turn_seq = 0
                self._clear_generation += 1
            else:
                cleared_facts = 0
                cleared_scores = 0
            return {
                "ok": True,
                "scope": scope,
                "cleared_turns": cleared_turns,
                "cleared_facts": cleared_facts,
                "cleared_scores": cleared_scores,
                "turn_count": 0,
            }

    def clear(self, include_long_term: bool = False) -> int:
        """Clear dialogue turns (and optionally L1 long-term memory); return cleared turn count."""
        res = self.clear_by_scope("all" if include_long_term else "session")
        return int(res["cleared_turns"])

    def close(self) -> None:
        return None

    def __len__(self) -> int:
        with self._lock:
            return len(self._turns)

    @staticmethod
    def _clone_record(record: dict[str, Any]) -> dict[str, Any]:
        return {
            "turn_index": record["turn_index"],
            "user": record["user"],
            "assistant_raw": record["assistant_raw"],
            "segments": [dict(seg) for seg in record["segments"]],
            "timestamp": record["timestamp"],
        }


class SQLiteMemoryStore(MemoryStore):
    """SQLite WAL-backed long-term + sliding-window memory store with graceful memory fallback."""

    def __init__(
        self,
        db_path: str = "data/memory.sqlite3",
        max_turns: int = 10,
    ) -> None:
        super().__init__(max_turns=max_turns)
        self._db_path = _resolve_db_path(db_path)
        self._conn: sqlite3.Connection | None = None
        self._init_sqlite()

    @property
    def db_path(self) -> str:
        return self._db_path

    @property
    def backend_name(self) -> str:
        return "sqlite_degraded_memory" if self.degraded_to_memory else "sqlite"

    def _degrade_locked(self, op: str, exc: BaseException) -> None:
        conn = self._conn
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass
            self._conn = None
        self.degraded_to_memory = True
        print(
            f"[MemoryStore] SQLite {op} failed ({_redact_for_log(str(exc))}); "
            "degraded to in-memory store.",
            file=sys.stderr,
            flush=True,
        )

    def _init_sqlite(self) -> None:
        with self._lock:
            try:
                if self._db_path != ":memory:":
                    parent_dir = os.path.dirname(self._db_path)
                    if parent_dir:
                        os.makedirs(parent_dir, exist_ok=True)
                conn = sqlite3.connect(
                    self._db_path,
                    timeout=5.0,
                    check_same_thread=False,
                )
                conn.row_factory = sqlite3.Row
                self._conn = conn

                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("PRAGMA synchronous = NORMAL")
                conn.execute("PRAGMA foreign_keys = ON")
                conn.execute("PRAGMA busy_timeout = 5000")

                with conn:
                    for stmt in _SQLITE_DDL:
                        conn.execute(stmt)
                    conn.execute(
                        "INSERT INTO schema_meta (meta_key, meta_value, updated_at) "
                        "VALUES ('schema_version', '1', ?) "
                        "ON CONFLICT(meta_key) DO UPDATE SET "
                        "meta_value = excluded.meta_value, updated_at = excluded.updated_at",
                        (time.time(),),
                    )

                self._hydrate_locked(conn)
            except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
                self._degrade_locked("init", exc)

    def _hydrate_locked(self, conn: sqlite3.Connection) -> None:
        # 1) Chronological ASC recovery of the latest `max_turns` turns
        rows_turns = conn.execute(
            "SELECT id, turn_index, user_text, assistant_raw, segments_json, created_at "
            "FROM ("
            "  SELECT id, turn_index, user_text, assistant_raw, segments_json, created_at "
            "  FROM dialogue_turns ORDER BY id DESC LIMIT ?"
            ") ORDER BY id ASC",
            (self._max_turns,),
        ).fetchall()

        restored_turns: list[dict[str, Any]] = []
        for r in rows_turns:
            raw_segs: list[dict[str, Any]] = []
            try:
                parsed = json.loads(r["segments_json"])
                if isinstance(parsed, list):
                    raw_segs = parsed
            except (TypeError, ValueError, json.JSONDecodeError):
                try:
                    fallback_obj = json.loads(r["assistant_raw"])
                    if isinstance(fallback_obj, dict) and isinstance(
                        fallback_obj.get("segments"), list
                    ):
                        raw_segs = fallback_obj["segments"]
                except Exception:
                    raw_segs = []
            clean_segs = self._clean_segments(raw_segs)
            assistant_raw = json.dumps({"segments": clean_segs}, ensure_ascii=False)
            restored_turns.append(
                {
                    "turn_index": int(r["turn_index"]),
                    "user": str(r["user_text"]),
                    "assistant_raw": assistant_raw,
                    "segments": clean_segs,
                    "timestamp": float(r["created_at"]),
                }
            )

        # 2) Hydrate L1 profile facts
        rows_facts = conn.execute(
            "SELECT fact_key, category, fact_value, salience, source_turn_id, updated_at "
            "FROM user_profile_facts"
        ).fetchall()
        restored_facts: dict[str, dict[str, Any]] = {}
        for r in rows_facts:
            fkey = str(r["fact_key"])
            restored_facts[fkey] = {
                "fact_key": fkey,
                "category": str(r["category"]),
                "fact_value": str(r["fact_value"]),
                "salience": float(r["salience"]),
                "source_turn_id": (
                    int(r["source_turn_id"])
                    if r["source_turn_id"] is not None
                    else None
                ),
                "updated_at": float(r["updated_at"]),
            }

        # 3) Hydrate explosion scores (newest first, up to 20)
        rows_scores = conn.execute(
            "SELECT id, score, note, source_user_text, created_at "
            "FROM explosion_scores ORDER BY created_at DESC, id DESC LIMIT ?",
            (MAX_EXPLOSION_SCORES,),
        ).fetchall()
        restored_scores = [
            {
                "id": int(r["id"]),
                "score": int(r["score"]),
                "note": str(r["note"]),
                "source_user_text": str(r["source_user_text"]),
                "created_at": float(r["created_at"]),
            }
            for r in rows_scores
        ]
        restored_score_seq = max(
            (int(s["id"]) for s in restored_scores), default=0
        )

        # 4) Monotonic _turn_seq across restarts and scope="session" clears
        max_turn_row = conn.execute(
            "SELECT COALESCE(MAX(turn_index), 0) AS m FROM dialogue_turns"
        ).fetchone()
        max_fact_row = conn.execute(
            "SELECT COALESCE(MAX(source_turn_id), 0) AS m FROM user_profile_facts"
        ).fetchone()
        max_turn_idx = int(max_turn_row["m"]) if max_turn_row is not None else 0
        max_fact_tid = int(max_fact_row["m"]) if max_fact_row is not None else 0
        restored_turn_seq = max(max_turn_idx, max_fact_tid, 0)

        # Commit atomically to memory mirror only after all rows parsed cleanly
        self._turns = restored_turns
        self._facts = restored_facts
        self._explosion_scores = restored_scores
        self._score_seq = restored_score_seq
        self._turn_seq = restored_turn_seq

    @staticmethod
    def _upsert_fact_sql(
        conn: sqlite3.Connection,
        fact_key: str,
        category: str,
        fact_value: str,
        salience: float,
        source_turn_id: int | None,
        updated_at: float,
    ) -> None:
        conn.execute(
            "INSERT INTO user_profile_facts "
            "(fact_key, category, fact_value, salience, source_turn_id, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(fact_key) DO UPDATE SET "
            "category = excluded.category, "
            "fact_value = excluded.fact_value, "
            "salience = excluded.salience, "
            "source_turn_id = COALESCE(excluded.source_turn_id, user_profile_facts.source_turn_id), "
            "updated_at = excluded.updated_at "
            "WHERE excluded.source_turn_id IS NULL "
            "   OR user_profile_facts.source_turn_id IS NULL "
            "   OR excluded.source_turn_id >= user_profile_facts.source_turn_id",
            (fact_key, category, fact_value, salience, source_turn_id, updated_at),
        )

    def append_turn(
        self,
        user_text: str,
        normalized_segments: Sequence[Mapping[str, Any]],
        max_turns: int | None = None,
    ) -> dict[str, Any]:
        clean_segments = self._clean_segments(normalized_segments)
        assistant_raw = json.dumps({"segments": clean_segments}, ensure_ascii=False)
        segments_json = json.dumps(clean_segments, ensure_ascii=False)
        now = time.time()
        with self._lock:
            self._turn_seq += 1
            turn_idx = self._turn_seq
            record: dict[str, Any] = {
                "turn_index": turn_idx,
                "user": str(user_text),
                "assistant_raw": assistant_raw,
                "segments": clean_segments,
                "timestamp": now,
            }
            self._turns.append(record)
            limit = self._max_turns if max_turns is None else max(1, int(max_turns))
            if len(self._turns) > limit:
                self._turns = self._turns[-limit:]

            if self._conn is not None:
                try:
                    keep_rows = max(self._max_turns, limit, 50)
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO dialogue_turns "
                            "(turn_index, user_text, assistant_raw, segments_json, created_at) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (turn_idx, str(user_text), assistant_raw, segments_json, now),
                        )
                        self._conn.execute(
                            "DELETE FROM dialogue_turns WHERE id NOT IN "
                            "(SELECT id FROM dialogue_turns ORDER BY id DESC LIMIT ?)",
                            (keep_rows,),
                        )
                except (sqlite3.Error, OSError) as exc:
                    self._degrade_locked("append_turn", exc)

            return self._clone_record(record)

    def upsert_fact(
        self,
        fact_key: str,
        fact_value: str,
        category: str = "preference",
        salience: float = 1.0,
        source_turn_id: int | None = None,
    ) -> bool:
        now = time.time()
        with self._lock:
            ok, evicted_keys = self._upsert_fact_memory_locked(
                fact_key, fact_value, category, salience, source_turn_id, now
            )
            if not ok:
                return False
            stored = self._facts[str(fact_key).strip()]
            if self._conn is not None:
                try:
                    with self._conn:
                        self._upsert_fact_sql(
                            self._conn,
                            stored["fact_key"],
                            stored["category"],
                            stored["fact_value"],
                            stored["salience"],
                            stored["source_turn_id"],
                            stored["updated_at"],
                        )
                        if evicted_keys:
                            self._conn.executemany(
                                "DELETE FROM user_profile_facts WHERE fact_key = ?",
                                [(k,) for k in evicted_keys],
                            )
                except (sqlite3.Error, OSError) as exc:
                    self._degrade_locked("upsert_fact", exc)
            return True

    def record_explosion_score(
        self,
        score: int,
        note: str = "",
        source_user_text: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        score_int = max(0, min(999, int(score)))
        clean_note = _redact_for_log(str(note or "").strip())[:48]
        clean_src = _redact_for_log(str(source_user_text or "").strip())[:120]
        with self._lock:
            row_id: int | None = None
            if self._conn is not None:
                try:
                    with self._conn:
                        cur = self._conn.execute(
                            "INSERT INTO explosion_scores "
                            "(score, note, source_user_text, created_at) "
                            "VALUES (?, ?, ?, ?)",
                            (score_int, clean_note, clean_src, now),
                        )
                        row_id = int(cur.lastrowid) if cur.lastrowid is not None else None
                        self._conn.execute(
                            "DELETE FROM explosion_scores WHERE id NOT IN "
                            "(SELECT id FROM explosion_scores ORDER BY created_at DESC, id DESC LIMIT ?)",
                            (MAX_EXPLOSION_SCORES,),
                        )
                except (sqlite3.Error, OSError) as exc:
                    self._degrade_locked("record_explosion_score", exc)
                    row_id = None
            return self._record_score_memory_locked(
                score_int, clean_note, clean_src, now, row_id=row_id
            )

    def apply_extracted_updates(
        self,
        updates: Mapping[str, Any],
        expected_clear_gen: int | None = None,
        source_turn_id: int | None = None,
    ) -> bool:
        if not isinstance(updates, Mapping):
            return False
        now = time.time()
        with self._lock:
            if (
                expected_clear_gen is not None
                and int(expected_clear_gen) != self._clear_generation
            ):
                return False

            eff_turn_id = (
                source_turn_id
                if source_turn_id is not None
                else updates.get("source_turn_id")
            )

            applied_facts: list[dict[str, Any]] = []
            all_evicted: list[str] = []
            for item in updates.get("facts") or ():
                if not isinstance(item, Mapping):
                    continue
                fkey = str(item.get("fact_key", "")).strip()
                item_tid = (
                    item.get("source_turn_id")
                    if item.get("source_turn_id") is not None
                    else eff_turn_id
                )
                ok, evicted = self._upsert_fact_memory_locked(
                    fact_key=fkey,
                    fact_value=str(item.get("fact_value", "")),
                    category=str(item.get("category", "preference")),
                    salience=float(item.get("salience", 1.0)),
                    source_turn_id=item_tid,
                    now=now,
                )
                if ok and fkey in self._facts:
                    applied_facts.append(dict(self._facts[fkey]))
                all_evicted.extend(evicted)

            score_specs: list[tuple[int, str, str]] = []
            for sc in updates.get("explosion_scores") or ():
                if not isinstance(sc, Mapping):
                    continue
                s_val = max(0, min(999, int(sc.get("score", 0))))
                s_note = _redact_for_log(str(sc.get("note", "")).strip())[:48]
                s_src = _redact_for_log(str(sc.get("source_user_text", "")).strip())[:120]
                score_specs.append((s_val, s_note, s_src))

            inserted_ids: list[int | None] = [None] * len(score_specs)
            if self._conn is not None and (applied_facts or all_evicted or score_specs):
                try:
                    with self._conn:
                        for af in applied_facts:
                            self._upsert_fact_sql(
                                self._conn,
                                af["fact_key"],
                                af["category"],
                                af["fact_value"],
                                af["salience"],
                                af["source_turn_id"],
                                af["updated_at"],
                            )
                        if all_evicted:
                            self._conn.executemany(
                                "DELETE FROM user_profile_facts WHERE fact_key = ?",
                                [(k,) for k in all_evicted],
                            )
                        for idx, (s_val, s_note, s_src) in enumerate(score_specs):
                            cur = self._conn.execute(
                                "INSERT INTO explosion_scores "
                                "(score, note, source_user_text, created_at) "
                                "VALUES (?, ?, ?, ?)",
                                (s_val, s_note, s_src, now),
                            )
                            inserted_ids[idx] = (
                                int(cur.lastrowid) if cur.lastrowid is not None else None
                            )
                        if score_specs:
                            self._conn.execute(
                                "DELETE FROM explosion_scores WHERE id NOT IN "
                                "(SELECT id FROM explosion_scores ORDER BY created_at DESC, id DESC LIMIT ?)",
                                (MAX_EXPLOSION_SCORES,),
                            )
                except (sqlite3.Error, OSError) as exc:
                    self._degrade_locked("apply_extracted_updates", exc)
                    inserted_ids = [None] * len(score_specs)

            for (s_val, s_note, s_src), rid in zip(score_specs, inserted_ids):
                self._record_score_memory_locked(
                    s_val, s_note, s_src, now, row_id=rid
                )
            return True

    def clear_by_scope(self, scope: str = "session") -> dict[str, Any]:
        if scope not in ("session", "all"):
            raise ValueError(f"Invalid clear scope: {scope!r}")
        with self._lock:
            res = super().clear_by_scope(scope)
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute("DELETE FROM dialogue_turns")
                        if scope == "all":
                            self._conn.execute("DELETE FROM user_profile_facts")
                            self._conn.execute("DELETE FROM explosion_scores")
                except (sqlite3.Error, OSError) as exc:
                    self._degrade_locked("clear_by_scope", exc)
            return res

    def close(self) -> None:
        with self._lock:
            conn = self._conn
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
                self._conn = None
