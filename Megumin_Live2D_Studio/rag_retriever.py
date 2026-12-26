"""Pure-stdlib light RAG retriever for Megumin Live2D Studio (L2 layer).

Implements:
- Unified CJK/kana/fullwidth + ASCII token estimator (`estimate_tokens`)
- Lock-free immutable `_RagIndexSnapshot` with `(st_mtime_ns, st_size)` hot reload
- Silent degradation returning empty `RagResult()` on missing/corrupt knowledge JSON
- Pure small-talk / greeting (with vocative stripping) / pure command short-circuit
- Stage 1: Cross-translation entity alias longest-first matching (with guaranteed
  recall for up to 3 direct entities) + precise 1-turn decayed (0.45) pronoun
  carryover (strictly separating user vs bot-only entities & blocking topic switches)
- Stage 2: Pure-stdlib keyword + CJK 2-gram BM25 weighted scoring with Domain Anchor
  Gate (>= 3 non-overlapping 2-grams AND total >= 5.5 for 2-gram-only candidates)
- Stage 3: Conflict-free 2-turn red-eye cooldown gate (`excited` and `angry` +
  `flavor == "fierce"`), JP/colloquial & Tier-4 `forbidden_quotes` anti-omniscient
  guard, 3-entity FS reservation, arc-preserving (`first + mid + last`) compaction,
  L1->L2 voice language sync, and strict `<= token_budget` packing (omitting
  `_L2_HEADER` when no lore/few-shot lines are present for monotonic guard retention)
- White-box observability: `RagResult.trace`, `retriever.explain()`, and `--explain` CLI
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import re
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

STUDIO_DIR = os.path.dirname(os.path.abspath(__file__))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client  # noqa: E402

try:
    import memory_store as _memory_store  # noqa: E402
except Exception:  # pragma: no cover
    _memory_store = None  # type: ignore[assignment]

_CJK_RE = re.compile(r"[\u2e80-\u9fff\u3040-\u30ff\u3000-\u303f\uff00-\uffef]")

_ACK_SPLIT_RE = re.compile(r"[\s，,。！？!?、~～…·.]+")
_VOCATIVE_PREFIX_RE = re.compile(r"^(?:惠惠|めぐみん)[\s，,、！!。…~～]*")
_VOCATIVE_SUFFIX_RE = re.compile(r"[\s，,、！!。…~～]*(?:惠惠|めぐみん)$")

_PURE_ACK_SET = frozenset(
    {
        "嗯",
        "嗯嗯",
        "哦",
        "噢",
        "好",
        "好的",
        "好呀",
        "行",
        "哈哈",
        "哈哈哈",
        "呵呵",
        "嘿嘿",
        "收到",
        "收到谢谢",
        "谢谢",
        "多谢",
        "ok",
        "okay",
        "明白",
        "知道了",
        # Daily greetings
        "早",
        "早安",
        "早安呀",
        "早上好",
        "早上好呀",
        "下午好",
        "下午好呀",
        "晚上好",
        "晚上好呀",
        "晚安",
        "晚安呀",
        "你好",
        "你好呀",
        "嗨",
        "哈喽",
        "hello",
        "hi",
        "再见",
        "拜拜",
        "おはよう",
        "おはようございます",
        "こんにちは",
        "こんばんは",
        "おやすみ",
        "陪我聊聊天",
        "聊聊天",
        "聊会儿天",
    }
)

_PURE_ADDR_CMD_RE = re.compile(
    r"^(?:(?:惠惠|めぐみん)[\s，,、]*)?"
    r"(?:以后|平时|从现在起|今后)?"
    r"(?:请|你可以|你就|直接)?"
    r"(?:叫我|称呼我为|称呼我)[^，。！？,!?\n]{1,16}[。！？!?]?$"
)

# Explicit topic switch phrases MUST block 1-turn pronoun carryover
_TOPIC_SWITCH_RE = re.compile(
    r"其他话题|换个话题|换话题|聊点别的|说点别的|聊别的|不聊这个|跳过这个|换个主题"
)

# Precise referential pronoun regex:
# - Rejects non-referential words (为什么/怎么样/怎么了/继续/接着/那个/当时)
# - Guards standalone "他" against 其他/吉他/维他/利他/排他/他人/他乡/他们
# - Guards "它" against "它们" and "那个人" against "那个人体/人物/人才/人格/人生/人情/人类/人数"
_PRONOUN_CARRYOVER_RE = re.compile(
    r"(?<![其吉维利排])他(?![人乡们])"
    r"|(?<!其)她(?![们])"
    r"|它(?!们)"
    r"|那个人(?![体物才格生情类数])"
    r"|那位|那孩子|那只|那家伙|那只猫|那只黑猫|他们|她们|你们"
)

# Real-world new subject preceding a pronoun blocks cross-turn canon carryover
_REAL_WORLD_SUBJECT_RE = re.compile(
    r"我(?:的)?(?:妈|妈妈|爸|爸爸|父母|爸妈|同事|女同事|男同事|同学|室友|朋友|老板|领导|老师|妹妹|弟弟|哥哥|姐姐|猫|狗|电脑|手机|显示器)|快递员|外卖员"
)

# Elliptical narrative continuation allowed when prev_user_entities is non-empty
_ELLIPTICAL_FOLLOWUP_RE = re.compile(
    r"^(?:那|那么)?(?:后来|接着再|再多讲|重逢)"
)

# Contextualized homonym unblocking: recover canon entities only when co-occurring
# with canon/2nd-person cues and NEVER when self-possessed ("我家小黑/我爸妈/我妹妹").
_VOCATIVE_STRIP_FOR_HOMONYM_RE = re.compile(r"^(?:惠惠|めぐみん)[\s，,、！!。…~～]+")
_CANON_HOMONYM_CUE_RE = re.compile(
    r"你家|你家里|你们家|你怀里|你肩上|你的|惠惠的|惠惠家|红魔|老家|翅膀|喷火|十字疤|十字|魔兽|使魔|抓大鸟|大鸟|帽子|法杖|爆裂"
)
_SELF_POSS_BEFORE_RE = re.compile(r"我(?:的|家里?|那[个只位]?)?$")
_SECOND_POSS_BEFORE_RE = re.compile(r"(?:你|你们|惠惠)(?:的|家里?|老家|那[个只位]?)?$")
_CONTEXTUAL_HOMONYM_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("entity:chomusuke", re.compile(r"小黑猫|黑猫|小黑(?!狗)")),
    ("entity:komekko", re.compile(r"小妹妹|妹妹")),
    ("entity:parents", re.compile(r"爸妈|父母|双亲|老爹|老妈")),
)

# Concrete specific pronouns that are allowed to promote bot-only incidental mentions
_SPECIFIC_BOT_PRONOUN_RE = re.compile(
    r"那只黑猫|那只猫|那只|那孩子|那个人|那位|那家伙|它"
)

# Fallback voice-lang intent detector (used only if memory_store.detect_voice_lang_intent is unavailable)
_FALLBACK_NEG_RE = re.compile(r"(?:别|不要|不用|不必|别再|不要再)\s*(?:用|说|讲|换|切|改)?")
_FALLBACK_QUESTION_RE = re.compile(r"(?:你会|你能|会不会|能不能|懂不懂)[^\n]{0,6}(?:中文|普通话|汉语|日语|日文)")
_FALLBACK_TRANSLATE_RE = re.compile(r"(?:翻译|怎么说|怎么读|怎么写|教我|写了一|写了半天|写论文|看了一)")
_FALLBACK_ZH_CMD_RE = re.compile(
    r"(?:^|[，,。！？!?\s])(?:(?:惠惠|めぐみん)[，,、\s]*)?(?:请|以后|接下来|从现在起|默认|给我|跟我|直接|换成|切到|改成|用|说|讲)+[^\n，。！？!?]{0,6}(?:中文|普通话|汉语|国语)"
)
_FALLBACK_JA_CMD_RE = re.compile(
    r"(?:^|[，,。！？!?\s])(?:(?:惠惠|めぐみん)[，,、\s]*)?(?:请|以后|接下来|从现在起|默认|给我|跟我|直接|换回?|切回?|换成|改成|恢复|用回?|说回?|讲回?)+[^\n，。！？!?]{0,6}(?:日语|日文)"
)

_EXPLOSION_COOLDOWN_TRIGGERS = (
    "爆裂",
    "咏唱",
    "施法",
    "一发",
    "荒野",
    "红眼",
    "红瞳",
    "兴奋",
    "威慑",
    "底线",
    "冷厉",
    "瞪",
    "fierce",
    "explosion",
    "エクスプロージョン",
)

_ANTI_OMNISCIENT_TRIGGERS = (
    "巴尼尔",
    "面具恶魔",
    "恶魔公爵",
    "戴面具的恶魔",
    "看穿一切的恶魔",
    "消灭吾辈",
    "我を滅ぼしてみせよ",
    "バニル",
    "烟花",
    "火药",
    "炸药",
    "花火",
    "火薬",
    "ダイナマイト",
)

COOLDOWN_GUARD_TEXT = (
    "【红眼冷却门控】近两轮已触发红瞳发光，本轮除非用户要求当场施放爆裂魔法，"
    '否则严禁输出 "excited" 或 "fierce"，请改用 "proud" / "serious" / "happy" / "neutral"。'
)

ANTI_OMNISCIENT_GUARD_TEXT = (
    "【反上帝视角死线】惠惠当时绝不在场，严禁亲口引用、复述或顺口认领巴尼尔私下对维兹所言："
    "「消灭吾辈至少得学会爆裂魔法」！"
)

_COOLDOWN_CONFLICT_GUARD_RE = re.compile(
    r"[，,；;]?[^，,；;。\n]*(?:精准点亮|须点亮|必须点亮|点亮\s*1\s*次)[^，,；;。\n]*excited[^，,；;。\n]*",
    flags=re.IGNORECASE,
)

_L2_HEADER = (
    '[原著参考] 下列中文设定仅供语义参考；若本轮输出日语("lang":"ja")，'
    '严禁照抄任何简体中文字词进 "ja"，须全部译为纯日文假名与日文汉字。'
)

_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]+")
# Require leading letter so pure numbers ("14", "02", "05") are never extracted as tokens
_ASCII_WORD_RE = re.compile(r"[a-z][a-z0-9_]{1,}")
_CN_STOPCHARS_RE = re.compile(
    r"[的了是在我你他她它吗呢吧呀啊哦喔嘛着过和与跟把被让给向从到就也都很挺太更最这那什么怎么哪]+"
)
_STOP_2GRAMS = frozenset(
    {
        "后来",
        "怎样",
        "时候",
        "这样",
        "那样",
        "东西",
        "事情",
        "因为",
        "所以",
        "但是",
        "不过",
        "如果",
        "觉得",
        "知道",
        "可以",
        "应该",
        "还是",
        "或者",
        "已经",
        "一直",
        "平时",
        "最近",
        "今天",
        "明天",
        "昨天",
        "现在",
        "以前",
        "以后",
        "大家",
        "别人",
        "自己",
        "我们",
        "你们",
        "他们",
        "她们",
        "这里",
        "那里",
        "一下",
        "一点",
        "一个",
        "一些",
        "一起",
        "非常",
        "特别",
        "真的",
        "实在",
        "完全",
        "肯定",
        "一定",
        "居然",
        "竟然",
        "其实",
        "反正",
        "关系",
        "聊聊",
        "随便",
        # Colloquial fillers preventing accidental prose collisions
        "会不",
        "不会",
        "待会",
        "会儿",
        "要去",
        "打算",
        "迷上",
        "重新",
        "一遍",
        "刚才",
        "准备",
        "帮我",
        "想要",
        "想去",
        "想买",
        "推荐",
        "一部",
        "一只",
        "有只",
        "看到",
        "路边",
        "买个",
    }
)


def _redact(text: str) -> str:
    return llm_client.redact_secrets(str(text))


def _resolve_studio_path(raw_path: str) -> str:
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return STUDIO_DIR
    if os.path.isabs(cleaned):
        return cleaned
    prefix = "Megumin_Live2D_Studio/"
    if cleaned.startswith(prefix):
        cleaned = cleaned[len(prefix) :]
    return os.path.abspath(os.path.join(STUDIO_DIR, cleaned))


def estimate_tokens(text: str) -> int:
    """Unified conservative CJK/kana/fullwidth + ASCII token estimator shared by L0/L1/L2."""
    if not isinstance(text, str) or not text:
        return 0
    cjk_count = len(_CJK_RE.findall(text))
    other_count = len(text) - cjk_count
    return int(math.ceil(cjk_count * 0.75 + other_count * 0.32))


def _detect_explicit_voice_lang_intent(text: str) -> str | None:
    """Delegate to memory_store.detect_voice_lang_intent when available, else fallback."""
    if _memory_store is not None:
        fn = getattr(_memory_store, "detect_voice_lang_intent", None)
        if callable(fn):
            return fn(text)
    if not isinstance(text, str) or not text.strip():
        return None
    s = text.strip()
    if _FALLBACK_QUESTION_RE.search(s) or _FALLBACK_TRANSLATE_RE.search(s):
        return None
    # Evaluate clause by clause, taking the LAST valid non-negated imperative command
    last_intent: str | None = None
    for clause in re.split(r"[，,。！？!?\n]+", s):
        c = clause.strip()
        if not c or _FALLBACK_NEG_RE.search(c):
            continue
        m_ja = _FALLBACK_JA_CMD_RE.search(c)
        m_zh = _FALLBACK_ZH_CMD_RE.search(c)
        if m_ja and m_zh:
            last_intent = "ja" if m_ja.start() >= m_zh.start() else "zh"
        elif m_ja:
            last_intent = "ja"
        elif m_zh:
            last_intent = "zh"
    return last_intent


def _extract_2grams_with_positions(text: str) -> list[tuple[int, str]]:
    """Extract (char_offset, token) for CJK/kana 2-grams within non-stopchar spans + ASCII words."""
    if not text:
        return []
    lower = text.lower()
    out: list[tuple[int, str]] = []
    for run_m in _CJK_SEQ_RE.finditer(lower):
        run = run_m.group(0)
        run_start = run_m.start()
        cursor = 0
        for stop_m in _CN_STOPCHARS_RE.finditer(run):
            span = run[cursor : stop_m.start()]
            if len(span) >= 2:
                for i in range(len(span) - 1):
                    bg = span[i : i + 2]
                    if bg not in _STOP_2GRAMS:
                        out.append((run_start + cursor + i, bg))
            cursor = stop_m.end()
        tail = run[cursor:]
        if len(tail) >= 2:
            for i in range(len(tail) - 1):
                bg = tail[i : i + 2]
                if bg not in _STOP_2GRAMS:
                    out.append((run_start + cursor + i, bg))
    for w_m in _ASCII_WORD_RE.finditer(lower):
        out.append((w_m.start(), w_m.group(0)))
    return out


def _extract_2grams(text: str) -> list[str]:
    """Extract CJK/kana 2-grams within contiguous non-stopchar spans + ASCII words."""
    return [tok for _, tok in _extract_2grams_with_positions(text)]


def _count_non_overlapping_2grams(
    query_pos_terms: Sequence[tuple[int, str]],
    doc_term_set: frozenset[str],
) -> tuple[int, list[str]]:
    """Count maximum non-overlapping content 2-gram hits in query matching a document."""
    matched: list[tuple[int, str]] = [
        (pos, tok) for pos, tok in query_pos_terms if tok in doc_term_set
    ]
    if not matched:
        return 0, []
    matched.sort(key=lambda x: (x[0], -len(x[1])))
    count = 0
    used_until = -1
    chosen: list[str] = []
    for pos, tok in matched:
        if pos >= used_until:
            count += 1
            used_until = pos + len(tok)
            chosen.append(tok)
    return count, chosen


@dataclass(frozen=True)
class RagResult:
    lore_chunks: list[dict[str, Any]] = field(default_factory=list)
    fewshot_samples: list[dict[str, Any]] = field(default_factory=list)
    guards: list[str] = field(default_factory=list)
    cooldown_active: bool = False
    estimated_tokens: int = 0
    context_block: str = ""
    trace: dict[str, Any] = field(default_factory=dict)

    def format_context_block(self) -> str:
        return self.context_block


@dataclass(frozen=True)
class _BM25Index:
    postings: dict[str, tuple[tuple[str, int], ...]]
    doc_lengths: dict[str, int]
    doc_term_sets: dict[str, frozenset[str]]
    avgdl: float
    idf: dict[str, float]
    vocab: tuple[str, ...]
    doc_count: int

    def score_query_terms(
        self,
        query_terms: Sequence[str],
        k1: float = 1.5,
        b: float = 0.75,
    ) -> dict[str, float]:
        if not query_terms or self.doc_count == 0 or self.avgdl <= 0.0:
            return {}
        scores: dict[str, float] = {}
        seen_terms = set(query_terms)
        for term in seen_terms:
            post = self.postings.get(term)
            if not post:
                continue
            idf = self.idf.get(term, 0.0)
            if idf <= 0.0:
                continue
            for doc_id, tf in post:
                dl = self.doc_lengths.get(doc_id, 1)
                denom = tf + k1 * (1.0 - b + b * (dl / self.avgdl))
                scores[doc_id] = scores.get(doc_id, 0.0) + idf * (tf * (k1 + 1.0)) / denom
        return scores


def _build_bm25_index(doc_terms: Mapping[str, Sequence[str]]) -> _BM25Index:
    n_docs = len(doc_terms)
    if n_docs == 0:
        return _BM25Index(
            postings={},
            doc_lengths={},
            doc_term_sets={},
            avgdl=0.0,
            idf={},
            vocab=(),
            doc_count=0,
        )

    tmp_postings: dict[str, list[tuple[str, int]]] = collections.defaultdict(list)
    doc_lengths: dict[str, int] = {}
    doc_term_sets: dict[str, frozenset[str]] = {}
    total_len = 0

    for doc_id, terms in doc_terms.items():
        clean_terms = [t for t in terms if t]
        dl = len(clean_terms)
        doc_lengths[doc_id] = max(dl, 1)
        doc_term_sets[doc_id] = frozenset(clean_terms)
        total_len += max(dl, 1)
        tf_map = collections.Counter(clean_terms)
        for term, tf in tf_map.items():
            tmp_postings[term].append((doc_id, tf))

    avgdl = total_len / float(n_docs)
    postings: dict[str, tuple[tuple[str, int], ...]] = {}
    idf: dict[str, float] = {}
    for term, plist in tmp_postings.items():
        df = len(plist)
        postings[term] = tuple(plist)
        idf[term] = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

    vocab = tuple(sorted(postings.keys(), key=lambda x: (-len(x), x)))
    return _BM25Index(
        postings=postings,
        doc_lengths=doc_lengths,
        doc_term_sets=doc_term_sets,
        avgdl=avgdl,
        idf=idf,
        vocab=vocab,
        doc_count=n_docs,
    )


@dataclass(frozen=True)
class _RagIndexSnapshot:
    lore_sig: tuple[str, int, int, int]
    fewshot_sig: tuple[str, int, int, int]
    chunks_by_id: dict[str, dict[str, Any]]
    chunks: tuple[dict[str, Any], ...]
    alias_pairs: tuple[tuple[str, str], ...]
    alias_lookup: dict[str, str]
    alias_regex: re.Pattern[str] | None
    samples: tuple[dict[str, Any], ...]
    samples_by_id: dict[str, dict[str, Any]]
    lore_alias_bm25: _BM25Index
    lore_kw_bm25: _BM25Index
    lore_2gram_bm25: _BM25Index
    fs_kw_bm25: _BM25Index
    fs_2gram_bm25: _BM25Index


_MD_FENCE_MULTILINE_RE = re.compile(
    r"^```[a-zA-Z0-9_-]*[ \t]*\r?\n([\s\S]*?)\r?\n?```$"
)
_MD_FENCE_INLINE_RE = re.compile(
    r"^```(?:[a-zA-Z0-9_-]+[ \t]+)?([\s\S]*?)```$"
)


def _strip_markdown_fences(raw_text: str) -> str:
    """Strip optional outer Markdown code fences (e.g. ```json ... ```) before JSON parsing."""
    if not isinstance(raw_text, str):
        return ""
    cleaned = raw_text.strip()
    m = _MD_FENCE_MULTILINE_RE.match(cleaned)
    if m:
        return m.group(1).strip()
    m_inline = _MD_FENCE_INLINE_RE.match(cleaned)
    if m_inline:
        return m_inline.group(1).strip()
    return cleaned


def _is_red_eye_segment(seg: Mapping[str, Any]) -> bool:
    """Return True when a dialogue segment activates crimson eye glow (`excited` or `angry+fierce`)."""
    emo = str(seg.get("emotion") or "").strip().lower()
    if emo == "excited":
        return True
    flv = str(seg.get("flavor") or "").strip().lower()
    return emo == "angry" and flv == "fierce"


def _sample_has_red_eye(sample: Mapping[str, Any]) -> bool:
    """Return True if a Few-Shot sample contains any red-eye segment (`excited` or `angry+fierce`)."""
    if bool(sample.get("has_excited")):
        return True
    emotions = sample.get("emotions")
    if isinstance(emotions, Sequence) and not isinstance(emotions, (str, bytes)):
        if any(str(e or "").strip().lower() == "excited" for e in emotions):
            return True
    raw_json = sample.get("assistant_json")
    if isinstance(raw_json, str) and raw_json.strip():
        try:
            obj = json.loads(_strip_markdown_fences(raw_json))
            if isinstance(obj, dict) and isinstance(obj.get("segments"), list):
                if any(
                    isinstance(seg, Mapping) and _is_red_eye_segment(seg)
                    for seg in obj["segments"]
                ):
                    return True
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    return False


def _build_snapshot(
    lore_data: dict[str, Any],
    fs_data: dict[str, Any],
    lore_sig: tuple[str, int, int, int],
    fewshot_sig: tuple[str, int, int, int],
) -> _RagIndexSnapshot:
    raw_chunks = lore_data.get("chunks")
    raw_samples = fs_data.get("samples")
    if not isinstance(raw_chunks, list) or not isinstance(raw_samples, list):
        raise ValueError("Invalid knowledge JSON schema: missing chunks/samples list")

    chunks_list: list[dict[str, Any]] = []
    chunks_by_id: dict[str, dict[str, Any]] = {}
    for item in raw_chunks:
        if not isinstance(item, dict):
            raise ValueError("Invalid lore chunk entry")
        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            raise ValueError("Lore chunk missing string id")
        chunks_list.append(item)
        chunks_by_id[cid] = item

    samples_list: list[dict[str, Any]] = []
    samples_by_id: dict[str, dict[str, Any]] = {}
    for item in raw_samples:
        if not isinstance(item, dict):
            raise ValueError("Invalid fewshot sample entry")
        sid = item.get("id")
        if not isinstance(sid, str) or not sid.strip():
            raise ValueError("Fewshot sample missing string id")
        sample_entry = dict(item)
        sample_entry["has_red_eye"] = _sample_has_red_eye(sample_entry)
        samples_list.append(sample_entry)
        samples_by_id[sid] = sample_entry

    alias_lookup: dict[str, str] = {}
    raw_alias_map = lore_data.get("alias_map")
    if isinstance(raw_alias_map, dict):
        for alias, target_id in raw_alias_map.items():
            if (
                isinstance(alias, str)
                and isinstance(target_id, str)
                and len(alias.strip()) >= 2
                and target_id in chunks_by_id
            ):
                alias_lookup[alias.strip().lower()] = target_id

    for chunk in chunks_list:
        if chunk.get("kind") == "entity":
            cid = chunk["id"]
            for alias in chunk.get("aliases", ()):
                if isinstance(alias, str) and len(alias.strip()) >= 2:
                    key = alias.strip().lower()
                    if key not in alias_lookup:
                        alias_lookup[key] = cid

    sorted_alias_keys = sorted(alias_lookup.keys(), key=lambda x: (-len(x), x))
    alias_pairs = tuple((a, alias_lookup[a]) for a in sorted_alias_keys)
    alias_regex = (
        re.compile("|".join(re.escape(a) for a in sorted_alias_keys))
        if sorted_alias_keys
        else None
    )

    lore_alias_docs: dict[str, list[str]] = {}
    lore_kw_docs: dict[str, list[str]] = {}
    lore_2gram_docs: dict[str, list[str]] = {}
    for chunk in chunks_list:
        cid = chunk["id"]
        aliases_lower = [
            a.strip().lower()
            for a in chunk.get("aliases", ())
            if isinstance(a, str) and len(a.strip()) >= 2
        ]
        kws_lower = [
            k.strip().lower()
            for k in chunk.get("keywords", ())
            if isinstance(k, str) and len(k.strip()) >= 2
        ]
        lore_alias_docs[cid] = aliases_lower
        lore_kw_docs[cid] = kws_lower
        text_for_2gram = " ".join(
            [
                str(chunk.get("title", "")),
                " ".join(aliases_lower),
                " ".join(kws_lower),
                str(chunk.get("canon_summary", "")),
            ]
        )
        lore_2gram_docs[cid] = _extract_2grams(text_for_2gram)

    fs_kw_docs: dict[str, list[str]] = {}
    fs_2gram_docs: dict[str, list[str]] = {}
    for sample in samples_list:
        sid = sample["id"]
        tags_and_kws = [
            t.strip().lower()
            for t in (*sample.get("tags", ()), *sample.get("keywords", ()))
            if isinstance(t, str) and len(t.strip()) >= 2
        ]
        fs_kw_docs[sid] = tags_and_kws
        text_for_2gram = " ".join(
            [
                str(sample.get("title", "")),
                " ".join(str(t) for t in sample.get("tags", ())),
                str(sample.get("user_example", "")),
            ]
        )
        fs_2gram_docs[sid] = _extract_2grams(text_for_2gram)

    return _RagIndexSnapshot(
        lore_sig=lore_sig,
        fewshot_sig=fewshot_sig,
        chunks_by_id=chunks_by_id,
        chunks=tuple(chunks_list),
        alias_pairs=alias_pairs,
        alias_lookup=alias_lookup,
        alias_regex=alias_regex,
        samples=tuple(samples_list),
        samples_by_id=samples_by_id,
        lore_alias_bm25=_build_bm25_index(lore_alias_docs),
        lore_kw_bm25=_build_bm25_index(lore_kw_docs),
        lore_2gram_bm25=_build_bm25_index(lore_2gram_docs),
        fs_kw_bm25=_build_bm25_index(fs_kw_docs),
        fs_2gram_bm25=_build_bm25_index(fs_2gram_docs),
    )


def _sanitize_guard_for_cooldown(guard_text: str) -> str:
    """Eliminate contradictory 'light excited' directives during 2-turn cooldown."""
    if not guard_text:
        return ""
    cleaned = _COOLDOWN_CONFLICT_GUARD_RE.sub(
        "；当前处于红眼冷却期，改用 proud/angry 表达气势且严禁输出 excited",
        guard_text,
    )
    return re.sub(r"[；;]{2,}", "；", cleaned).strip()


def _render_context_block(
    guards: Sequence[str],
    lore_lines: Sequence[str],
    fs_lines: Sequence[str],
    *,
    include_header: bool = True,
) -> str:
    if not guards and not lore_lines and not fs_lines:
        return ""
    sections: list[str] = []
    if include_header:
        sections.append(_L2_HEADER)
    if guards:
        sections.append("【核心守卫】")
        sections.extend(f"- {g}" for g in guards)
    if lore_lines:
        sections.append("【原著记忆切片】")
        sections.extend(lore_lines)
    if fs_lines:
        sections.append("【参考风格示例】")
        sections.extend(fs_lines)
    return "\n".join(sections)


def _format_lore_card(
    chunk: Mapping[str, Any],
    *,
    include_guard: bool = True,
    max_summary_chars: int | None = None,
    cooldown_active: bool = False,
) -> str:
    cid = str(chunk.get("id", ""))
    title = str(chunk.get("title", "")).strip()
    summary = str(chunk.get("canon_summary", "")).strip()
    if max_summary_chars is not None and len(summary) > max_summary_chars:
        summary = summary[: max(12, max_summary_chars - 1)].rstrip("，、；： ") + "…"
    guard = str(chunk.get("anti_ooc_guard", "")).strip()
    if cooldown_active and guard:
        guard = _sanitize_guard_for_cooldown(guard)
    if include_guard and guard:
        return f"- [{cid}] {title}：{summary}（防OOC：{guard}）"
    return f"- [{cid}] {title}：{summary}"


def _downgrade_segment_for_cooldown(seg: Mapping[str, Any]) -> dict[str, Any]:
    """Downgrade red-eye emotions/flavors in Few-Shot samples during 2-turn cooldown.

    - Any `emotion == "excited"` -> `"proud"`
    - For ANY emotion, uniformly downgrade `"flavor": "fierce"` -> `"serious"`
      and `"flavor": "chant"` -> `"smug"`.
    """
    seg_copy = dict(seg)
    emo = str(seg_copy.get("emotion") or "").strip().lower()
    flv = str(seg_copy.get("flavor") or "").strip().lower()
    if emo == "excited":
        seg_copy["emotion"] = "proud"
    if flv == "fierce":
        seg_copy["flavor"] = "serious"
    elif flv == "chant":
        seg_copy["flavor"] = "smug"
    return seg_copy


def _compact_fewshot_variants(
    sample: Mapping[str, Any],
    zh_voice_mode: bool,
    *,
    cooldown_active: bool = False,
) -> list[str]:
    """Generate progressively more compact, arc-preserving Few-Shot variants.

    - Preserves opening + middle + closing arc (`[segs[0], segs[n//2], segs[-1]]`,
      then `[segs[0], segs[-1]]`, then `[segs[0]]`) instead of head-only truncation.
    - During `cooldown_active`, downgrades any `"emotion": "excited"` -> `"proud"`
      (plus `"flavor": "chant"` -> `"smug"`) and `"angry" + "fierce"` ->
      `"angry" + "serious"` inside serialized JSON so injected examples never
      contradict the cooldown guard.
    """
    sid = str(sample.get("id", ""))
    title = str(sample.get("title", "")).strip()
    user_ex = str(sample.get("user_example", "")).strip()
    assistant_json = str(sample.get("assistant_json", "")).strip()

    parsed_segs: list[dict[str, Any]] = []
    try:
        obj = json.loads(_strip_markdown_fences(assistant_json))
        if isinstance(obj, dict) and isinstance(obj.get("segments"), list):
            for s in obj["segments"]:
                if isinstance(s, dict):
                    seg_copy = _downgrade_segment_for_cooldown(s) if cooldown_active else dict(s)
                    parsed_segs.append(seg_copy)
    except (json.JSONDecodeError, TypeError, ValueError):
        parsed_segs = []

    effective_json = (
        json.dumps({"segments": parsed_segs}, ensure_ascii=False, separators=(",", ":"))
        if parsed_segs
        else assistant_json
    )

    if zh_voice_mode:
        zh_parts = [str(s.get("zh", "")).strip() for s in parsed_segs if str(s.get("zh", "")).strip()]
        variants: list[str] = []
        if zh_parts:
            slices: list[list[str]] = [zh_parts]
            if len(zh_parts) > 2:
                slices.append([zh_parts[0], zh_parts[-1]])
            if len(zh_parts) > 1:
                slices.append([zh_parts[0]])
            for part_list in slices:
                excerpt = " / ".join(part_list)
                line = (
                    f'- [{sid}] {title}（仅参考角色口吻与情绪，本轮保持中文口语 lang:"zh", ja:""）：'
                    f"{excerpt}"
                )
                if line not in variants:
                    variants.append(line)
        return variants

    variants = [
        f"- [{sid}] {title}\n  User: {user_ex}\n  Assistant: {effective_json}",
        f"- [{sid}] {title}\n  Assistant: {effective_json}",
    ]
    n = len(parsed_segs)
    if n > 3:
        arc3 = [parsed_segs[0], parsed_segs[n // 2], parsed_segs[-1]]
        sub3 = json.dumps({"segments": arc3}, ensure_ascii=False, separators=(",", ":"))
        variants.append(f"- [{sid}] {title}（节选）\n  Assistant: {sub3}")
    if n > 2:
        arc2 = [parsed_segs[0], parsed_segs[-1]]
        sub2 = json.dumps({"segments": arc2}, ensure_ascii=False, separators=(",", ":"))
        variants.append(f"- [{sid}] {title}（节选）\n  Assistant: {sub2}")
    if n > 1:
        sub1 = json.dumps({"segments": [parsed_segs[0]]}, ensure_ascii=False, separators=(",", ":"))
        variants.append(f"- [{sid}] {title}（节选）\n  Assistant: {sub1}")
    return variants


class MeguminRagRetriever:
    """Thread-safe pure-stdlib RAG retriever with lock-free immutable snapshot hot reload."""

    def __init__(
        self,
        lore_path: str = "data/knowledge/lore_chunks.json",
        fewshot_path: str = "data/knowledge/fewshot_bank.json",
        min_score: float = 2.2,
    ) -> None:
        self.lore_path = _resolve_studio_path(lore_path)
        self.fewshot_path = _resolve_studio_path(fewshot_path)
        self.min_score = float(min_score)
        self.min_fewshot_score = 2.6
        self.prose_anchor_min_2grams = 3
        self.prose_anchor_min_score = 5.5
        self._reload_lock = threading.Lock()
        self._snapshot: _RagIndexSnapshot | None = None
        self._last_error_key: str | None = None
        self.available: bool = False
        self._ensure_latest_snapshot()

    def _warn_once(self, error_key: str, message: str) -> None:
        if self._last_error_key != error_key:
            self._last_error_key = error_key
            print(_redact(f"[MeguminRagRetriever] {message}"), file=sys.stderr)

    def _stat_pair(
        self,
    ) -> tuple[tuple[str, int, int, int], tuple[str, int, int, int]] | None:
        try:
            lore_real = os.path.realpath(self.lore_path)
            fs_real = os.path.realpath(self.fewshot_path)
            st_l = os.stat(lore_real)
            st_f = os.stat(fs_real)
            return (
                (lore_real, st_l.st_mtime_ns, st_l.st_size, st_l.st_ino),
                (fs_real, st_f.st_mtime_ns, st_f.st_size, st_f.st_ino),
            )
        except OSError as exc:
            self._snapshot = None
            self.available = False
            self._warn_once(
                f"stat:{self.lore_path}:{self.fewshot_path}",
                f"Knowledge files unavailable, degrading silently to empty RAG: {exc}",
            )
            return None

    def _ensure_latest_snapshot(self) -> _RagIndexSnapshot | None:
        sigs = self._stat_pair()
        if sigs is None:
            return None
        lore_sig, fs_sig = sigs

        snap = self._snapshot
        if snap is not None and snap.lore_sig == lore_sig and snap.fewshot_sig == fs_sig:
            return snap

        with self._reload_lock:
            sigs = self._stat_pair()
            if sigs is None:
                return None
            lore_sig, fs_sig = sigs
            snap = self._snapshot
            if snap is not None and snap.lore_sig == lore_sig and snap.fewshot_sig == fs_sig:
                return snap

            try:
                def _load_json_raw(p: str) -> Any:
                    with open(p, "r", encoding="utf-8") as fh:
                        return json.load(fh)

                lore_data, _ = llm_client.STAT_MTIME_CACHE.get_or_load(
                    self.lore_path, _load_json_raw, namespace="rag_lore"
                )
                fs_data, _ = llm_client.STAT_MTIME_CACHE.get_or_load(
                    self.fewshot_path, _load_json_raw, namespace="rag_fewshot"
                )
                if not isinstance(lore_data, dict) or not isinstance(fs_data, dict):
                    raise ValueError("Knowledge JSON root must be an object")
                new_snap = _build_snapshot(lore_data, fs_data, lore_sig, fs_sig)
            except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
                self._snapshot = None
                self.available = False
                self._warn_once(
                    f"load:{lore_sig}:{fs_sig}",
                    f"Failed to load knowledge index, degrading silently to empty RAG: {exc}",
                )
                return None

            self._snapshot = new_snap
            self.available = True
            self._last_error_key = None
            return new_snap

    @staticmethod
    def _is_pure_small_talk(user_msg: str) -> bool:
        stripped = (user_msg or "").strip()
        if not stripped:
            return True
        # Strip optional leading/trailing vocative ("惠惠" / "めぐみん")
        de_voc = _VOCATIVE_PREFIX_RE.sub("", stripped).strip()
        de_voc = _VOCATIVE_SUFFIX_RE.sub("", de_voc).strip()
        if not de_voc:
            return True
        parts = [p.lower() for p in _ACK_SPLIT_RE.split(de_voc) if p]
        if not parts:
            return True
        return all(p in _PURE_ACK_SET for p in parts)

    @staticmethod
    def _scan_entity_aliases(snap: _RagIndexSnapshot, text: str) -> list[str]:
        if not text or snap.alias_regex is None:
            return []
        found: list[str] = []
        seen: set[str] = set()
        for m in snap.alias_regex.finditer(text.lower()):
            eid = snap.alias_lookup.get(m.group(0))
            if eid and eid not in seen:
                seen.add(eid)
                found.append(eid)
        return found

    @staticmethod
    def _scan_contextual_homonyms(snap: _RagIndexSnapshot, text: str) -> list[str]:
        if not text:
            return []
        de_voc = _VOCATIVE_STRIP_FOR_HOMONYM_RE.sub("", text.strip())
        has_canon_cue = bool(_CANON_HOMONYM_CUE_RE.search(de_voc))
        found: list[str] = []
        for eid, pat in _CONTEXTUAL_HOMONYM_RULES:
            if eid not in snap.chunks_by_id:
                continue
            for m in pat.finditer(de_voc):
                prefix = de_voc[max(0, m.start() - 6) : m.start()]
                if _SELF_POSS_BEFORE_RE.search(prefix):
                    continue
                if has_canon_cue or _SECOND_POSS_BEFORE_RE.search(prefix):
                    found.append(eid)
                    break
        return found

    @staticmethod
    def _detect_cooldown(recent_turns: Sequence[Mapping[str, Any]]) -> bool:
        if not recent_turns:
            return False
        for turn in list(recent_turns)[-2:]:
            if not isinstance(turn, Mapping):
                continue
            segs = turn.get("segments")
            if isinstance(segs, Sequence) and not isinstance(segs, (str, bytes)):
                for seg in segs:
                    if isinstance(seg, Mapping) and _is_red_eye_segment(seg):
                        return True
        return False

    @staticmethod
    def sanitize_fewshot_json_for_cooldown(
        assistant_json: str, cooldown_active: bool = False
    ) -> str:
        if not cooldown_active:
            return assistant_json
        if not isinstance(assistant_json, str):
            return assistant_json
        cleaned = _strip_markdown_fences(assistant_json)
        try:
            obj = json.loads(cleaned)
        except (json.JSONDecodeError, TypeError, ValueError):
            return assistant_json
        if not isinstance(obj, dict) or not isinstance(obj.get("segments"), list):
            return assistant_json
        segs = [
            _downgrade_segment_for_cooldown(s)
            for s in obj["segments"]
            if isinstance(s, dict)
        ]
        return json.dumps({"segments": segs}, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _detect_zh_voice_mode(
        user_msg: str,
        recent_turns: Sequence[Mapping[str, Any]],
        default_voice_lang: str = "ja",
    ) -> bool:
        """3-step voice language mode sync:
        1) Current turn explicit intent via detect_voice_lang_intent(user_msg)
        2) Previous turn LAST segment `segs[-1]["lang"]`
        3) L1 `default_voice_lang == "zh"`
        """
        intent = _detect_explicit_voice_lang_intent(user_msg)
        if intent == "ja":
            return False
        if intent == "zh":
            return True
        if recent_turns:
            last = recent_turns[-1]
            if isinstance(last, Mapping):
                segs = last.get("segments")
                if isinstance(segs, Sequence) and not isinstance(segs, (str, bytes)) and segs:
                    last_seg = segs[-1]
                    if isinstance(last_seg, Mapping):
                        raw_lang = str(last_seg.get("lang", "")).strip().lower()
                        if raw_lang in ("ja", "zh"):
                            return raw_lang == "zh"
        return str(default_voice_lang or "ja").strip().lower() == "zh"

    def retrieve(
        self,
        user_msg: str,
        recent_turns: Sequence[Mapping[str, Any]] = (),
        token_budget: int = 750,
        default_voice_lang: str = "ja",
        *,
        facts_only: bool = False,
    ) -> RagResult:
        """Use facts_only for chat. Full cards and examples remain available for corpus review."""
        t0 = time.monotonic()
        norm_default_lang = "zh" if str(default_voice_lang or "ja").strip().lower() == "zh" else "ja"

        def _make_empty(
            gate_reason: str,
            *,
            cooldown_active: bool = False,
            zh_mode: bool = False,
            top_lore_trace: list[dict[str, Any]] | None = None,
            top_fs_trace: list[dict[str, Any]] | None = None,
            trim_notes: list[str] | None = None,
        ) -> RagResult:
            return RagResult(
                cooldown_active=cooldown_active,
                trace={
                    "gate_reason": gate_reason,
                    "direct_entities": [],
                    "carryover_entities": [],
                    "top_lore_candidates": top_lore_trace or [],
                    "top_fewshot_candidates": top_fs_trace or [],
                    "selected_lore_ids": [],
                    "selected_fewshot_ids": [],
                    "cooldown_active": cooldown_active,
                    "zh_voice_mode": zh_mode,
                    "default_voice_lang": norm_default_lang,
                    "token_budget": int(token_budget),
                    "estimated_tokens": 0,
                    "trim_notes": trim_notes or [],
                    "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 3),
                },
            )

        if not isinstance(user_msg, str) or token_budget <= 0:
            return _make_empty("invalid_input")

        if self._is_pure_small_talk(user_msg):
            return _make_empty("pure_ack_short_circuit")

        snap = self._ensure_latest_snapshot()
        if snap is None:
            return _make_empty("index_unavailable")

        query = user_msg.strip()
        query_lower = query.lower()
        cooldown_active = self._detect_cooldown(recent_turns)
        zh_voice_mode = self._detect_zh_voice_mode(query, recent_turns, norm_default_lang)

        # ---------------- Stage 1: Alias Normalization & Precise 1-Turn Carryover ----------------
        direct_entity_ids = self._scan_entity_aliases(snap, query)
        for ctx_eid in self._scan_contextual_homonyms(snap, query):
            if ctx_eid not in direct_entity_ids:
                direct_entity_ids.append(ctx_eid)
        guaranteed_entity_ids = direct_entity_ids[:3]
        direct_set = set(direct_entity_ids)

        matched_lore_aliases = [t for t in snap.lore_alias_bm25.vocab if t in query_lower]
        matched_lore_kws = [t for t in snap.lore_kw_bm25.vocab if t in query_lower]
        explicit_lang_cmd = _detect_explicit_voice_lang_intent(query)

        lore_s1_direct: dict[str, float] = {}
        lore_s1_carryover: dict[str, float] = {}
        fs_stage1: dict[str, float] = {}

        for eid in direct_entity_ids:
            lore_s1_direct[eid] = lore_s1_direct.get(eid, 0.0) + 6.0

        carryover_entity_ids: list[str] = []
        topic_switched = bool(_TOPIC_SWITCH_RE.search(query))
        m_pron = _PRONOUN_CARRYOVER_RE.search(query)
        has_canon_in_query = bool(direct_entity_ids or matched_lore_aliases or matched_lore_kws)
        pronoun_blocked_by_rw_subject = bool(
            m_pron
            and not has_canon_in_query
            and _REAL_WORLD_SUBJECT_RE.search(query[: m_pron.start()])
        )
        is_pronoun_carry = bool(m_pron and not pronoun_blocked_by_rw_subject)
        is_elliptical_carry = bool(
            not is_pronoun_carry
            and not direct_entity_ids
            and not _REAL_WORLD_SUBJECT_RE.search(query)
            and _ELLIPTICAL_FOLLOWUP_RE.search(query)
        )

        if recent_turns and not topic_switched and (is_pronoun_carry or is_elliptical_carry):
            last_turn = recent_turns[-1]
            if isinstance(last_turn, Mapping):
                last_user = str(last_turn.get("user") or "")
                last_seg_texts: list[str] = []
                segs = last_turn.get("segments")
                if isinstance(segs, Sequence) and not isinstance(segs, (str, bytes)):
                    for seg in segs:
                        if isinstance(seg, Mapping):
                            zh_part = str(seg.get("zh") or "")
                            ja_part = str(seg.get("ja") or "")
                            if zh_part:
                                last_seg_texts.append(zh_part)
                            if ja_part:
                                last_seg_texts.append(ja_part)
                prev_user_entities = self._scan_entity_aliases(snap, last_user)
                for ctx_eid in self._scan_contextual_homonyms(snap, last_user):
                    if ctx_eid not in prev_user_entities:
                        prev_user_entities.append(ctx_eid)
                prev_bot_entities = self._scan_entity_aliases(snap, " ".join(last_seg_texts))
                prev_bot_only = [e for e in prev_bot_entities if e not in prev_user_entities]

                for eid in prev_user_entities:
                    if eid not in direct_set and eid not in carryover_entity_ids:
                        carryover_entity_ids.append(eid)
                        lore_s1_carryover[eid] = lore_s1_carryover.get(eid, 0.0) + 6.0 * 0.45

                if is_pronoun_carry and not direct_entity_ids:
                    has_specific_bot_pronoun = bool(_SPECIFIC_BOT_PRONOUN_RE.search(query))
                    for eid in prev_bot_only:
                        if has_specific_bot_pronoun and not prev_user_entities:
                            if eid not in carryover_entity_ids:
                                carryover_entity_ids.append(eid)
                                lore_s1_carryover[eid] = lore_s1_carryover.get(eid, 0.0) + 6.0 * 0.45
                        else:
                            # Heavily attenuate incidental bot-only mentions below min_score
                            lore_s1_carryover[eid] = lore_s1_carryover.get(eid, 0.0) + 6.0 * 0.15

        # ---------------- Stage 2: Keyword + CJK 2-gram BM25 + Domain Anchor Gate ----------------
        query_pos_2grams = _extract_2grams_with_positions(query)
        query_2grams = [tok for _, tok in query_pos_2grams]

        bm25_alias = snap.lore_alias_bm25.score_query_terms(matched_lore_aliases)
        bm25_kw = snap.lore_kw_bm25.score_query_terms(matched_lore_kws)
        bm25_2gram = snap.lore_2gram_bm25.score_query_terms(query_2grams)

        # For weak elliptical continuations (without an explicit pronoun or direct entity),
        # drop stale carryover if current turn independently anchors a strong new topic.
        carryover_set = set(carryover_entity_ids)
        if carryover_entity_ids and not is_pronoun_carry and not direct_entity_ids:
            max_new_topic_score = 0.0
            for chunk in snap.chunks:
                cid = chunk["id"]
                if cid in carryover_set:
                    continue
                sa = bm25_alias.get(cid, 0.0)
                sk = bm25_kw.get(cid, 0.0)
                if sa > 0.0 or sk > 0.0:
                    sg = bm25_2gram.get(cid, 0.0)
                    sc_new = 3.0 * sa + 2.0 * sk + 0.8 * sg + 0.05 * float(chunk.get("priority", 0))
                    if sc_new > max_new_topic_score:
                        max_new_topic_score = sc_new
            if max_new_topic_score >= 6.5 and not _SPECIFIC_BOT_PRONOUN_RE.search(query):
                carryover_entity_ids = []
                carryover_set = set()
                lore_s1_carryover.clear()

        lore_scores: dict[str, float] = {}
        lore_candidate_traces: list[dict[str, Any]] = []
        matched_alias_set = set(matched_lore_aliases)
        matched_kw_set = set(matched_lore_kws)

        for chunk in snap.chunks:
            cid = chunk["id"]
            s1_d = lore_s1_direct.get(cid, 0.0)
            s1_c = lore_s1_carryover.get(cid, 0.0)
            s1 = s1_d + s1_c
            sa = bm25_alias.get(cid, 0.0)
            sk = bm25_kw.get(cid, 0.0)
            sg = bm25_2gram.get(cid, 0.0)
            if s1 <= 0.0 and sa <= 0.0 and sk <= 0.0 and sg <= 0.0:
                continue

            prio = float(chunk.get("priority", 0))
            total = s1 + 3.0 * sa + 2.0 * sk + 0.8 * sg + 0.05 * prio
            non_overlap_2g, chosen_2g = _count_non_overlapping_2grams(
                query_pos_2grams,
                snap.lore_2gram_bm25.doc_term_sets.get(cid, frozenset()),
            )
            has_strong_anchor = (s1 > 0.0) or (sa > 0.0) or (sk > 0.0)
            passed_anchor_gate = has_strong_anchor or (
                non_overlap_2g >= self.prose_anchor_min_2grams
                and total >= self.prose_anchor_min_score
            )
            if passed_anchor_gate and total >= self.min_score:
                lore_scores[cid] = total

            matched_terms = sorted(
                (snap.lore_alias_bm25.doc_term_sets.get(cid, frozenset()) & matched_alias_set)
                | (snap.lore_kw_bm25.doc_term_sets.get(cid, frozenset()) & matched_kw_set)
            )
            if not matched_terms:
                matched_terms = chosen_2g[:6]
            lore_candidate_traces.append(
                {
                    "id": cid,
                    "kind": chunk.get("kind", ""),
                    "total": round(total, 3),
                    "s1_direct": round(s1_d, 3),
                    "s1_carryover": round(s1_c, 3),
                    "bm25_alias": round(3.0 * sa, 3),
                    "bm25_kw": round(2.0 * sk, 3),
                    "bm25_2gram": round(0.8 * sg, 3),
                    "non_overlap_2grams": non_overlap_2g,
                    "passed_anchor_gate": passed_anchor_gate,
                    "matched_terms": matched_terms,
                }
            )

        lore_candidate_traces.sort(key=lambda x: (-x["total"], x["id"]))
        top_lore_trace = lore_candidate_traces[:5]

        ranked_lore = sorted(lore_scores.items(), key=lambda kv: (-kv[1], kv[0]))
        if facts_only:
            # Scene cards contain prescribed reactions even in canon_summary.
            # Use the existing relevance ranking, but never pack scripts or acting directions.
            selected = []
            lines = []
            ranked_ids = [cid for cid, _ in ranked_lore]
            for cid in dict.fromkeys(guaranteed_entity_ids + carryover_entity_ids + ranked_ids):
                chunk = snap.chunks_by_id[cid]
                if chunk["kind"] == "scene" or not chunk.get("golden_window_safe"):
                    continue
                line = _format_lore_card(chunk, include_guard=False)
                candidate = _render_context_block([], lines + [line], [])
                if estimate_tokens(candidate) <= token_budget:
                    lines.append(line)
                    selected.append(chunk)
                if len(selected) == 3:  # Same card budget as entity lookup.
                    break
            block = _render_context_block([], lines, [])
            if not block:
                return _make_empty("no_lore", zh_mode=zh_voice_mode, top_lore_trace=top_lore_trace)
            tokens = estimate_tokens(block)
            return RagResult(
                lore_chunks=selected,
                context_block=block,
                estimated_tokens=tokens,
                trace={
                    "gate_reason": "hit",
                    "direct_entities": direct_entity_ids,
                    "carryover_entities": carryover_entity_ids,
                    "selected_lore_ids": [c["id"] for c in selected],
                    "zh_voice_mode": zh_voice_mode,
                    "estimated_tokens": tokens,
                    "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 3),
                },
            )
        top_lore_score = ranked_lore[0][1] if ranked_lore else 0.0

        anti_omniscient_by_text = any(tok in query_lower for tok in _ANTI_OMNISCIENT_TRIGGERS)
        cooldown_by_text = cooldown_active and any(
            tok in query_lower for tok in _EXPLOSION_COOLDOWN_TRIGGERS
        )

        # Stage 1 -> Few-Shot entity linkage
        for sample in snap.samples:
            sid = sample["id"]
            linked = sample.get("linked_chunks") or ()
            for lid in linked:
                if lid in direct_set:
                    fs_stage1[sid] = fs_stage1.get(sid, 0.0) + 2.5
                elif lid in carryover_set:
                    fs_stage1[sid] = fs_stage1.get(sid, 0.0) + 2.5 * 0.45

        # Score Few-Shot samples (with Domain Anchor Gate + Orphan Few-Shot Backdoor Gate)
        matched_fs_kws = [t for t in snap.fs_kw_bm25.vocab if t in query_lower]
        matched_fs_kw_set = set(matched_fs_kws)
        fs_bm25_kw = snap.fs_kw_bm25.score_query_terms(matched_fs_kws)
        fs_bm25_2gram = snap.fs_2gram_bm25.score_query_terms(query_2grams)

        top_lore_ids = {cid for cid, sc in ranked_lore[:3] if sc >= self.min_score} | set(
            guaranteed_entity_ids
        )

        fs_scores: dict[str, float] = {}
        fs_orphan_eligible: dict[str, bool] = {}
        fs_candidate_traces: list[dict[str, Any]] = []
        for sample in snap.samples:
            sid = sample["id"]
            s1 = fs_stage1.get(sid, 0.0)
            f_kw = 2.0 * fs_bm25_kw.get(sid, 0.0)
            f_2g = 0.8 * fs_bm25_2gram.get(sid, 0.0)
            s_bm25 = f_kw + f_2g
            if s1 <= 0.0 and s_bm25 <= 0.0:
                continue
            no_2g_fs, _ = _count_non_overlapping_2grams(
                query_pos_2grams,
                snap.fs_2gram_bm25.doc_term_sets.get(sid, frozenset()),
            )
            fs_doc_matched_kws = sorted(
                snap.fs_kw_bm25.doc_term_sets.get(sid, frozenset()) & matched_fs_kw_set,
                key=lambda x: (-len(x), x),
            )
            independent_fs_kws: list[str] = []
            for kw in fs_doc_matched_kws:
                if not any(kw in longer for longer in independent_fs_kws):
                    independent_fs_kws.append(kw)
            fs_matched_kw_count = len(independent_fs_kws)

            has_fs_anchor = (s1 > 0.0) or (f_kw > 0.0)
            link_hits = sum(1 for lid in (sample.get("linked_chunks") or ()) if lid in top_lore_ids)
            link_boost = min(3.0, 1.5 * link_hits) if (s1 > 0.0 or s_bm25 > 0.0) else 0.0
            total_fs = s1 + s_bm25 + link_boost
            passed_fs_anchor = has_fs_anchor or (
                no_2g_fs >= self.prose_anchor_min_2grams and total_fs >= self.prose_anchor_min_score
            )
            sample_has_red_eye = bool(sample.get("has_red_eye", sample.get("has_excited")))
            penalized = False
            if cooldown_active and sample_has_red_eye:
                total_fs *= 0.3
                penalized = True
            allow_orphan = (s1 > 0.0) or (fs_matched_kw_count >= 2 and total_fs >= 5.5)
            fs_orphan_eligible[sid] = allow_orphan
            if passed_fs_anchor and total_fs >= self.min_fewshot_score:
                fs_scores[sid] = total_fs
            fs_candidate_traces.append(
                {
                    "id": sid,
                    "total": round(total_fs, 3),
                    "s1": round(s1, 3),
                    "bm25_kw": round(f_kw, 3),
                    "bm25_2gram": round(f_2g, 3),
                    "link_boost": round(link_boost, 3),
                    "non_overlap_2grams": no_2g_fs,
                    "matched_kw_count": fs_matched_kw_count,
                    "orphan_eligible": allow_orphan,
                    "passed_anchor_gate": passed_fs_anchor,
                    "has_excited": bool(sample.get("has_excited")),
                    "has_red_eye": sample_has_red_eye,
                    "cooldown_penalized": penalized,
                }
            )

        fs_candidate_traces.sort(key=lambda x: (-x["total"], x["id"]))
        top_fs_trace = fs_candidate_traces[:5]

        # Close empty-lore orphan Few-Shot backdoor: when Lore does not pass min_score
        # (and no direct/carryover entity matched), reject single-keyword orphan Few-Shot hits.
        lore_cleared = (
            top_lore_score >= self.min_score
            or bool(guaranteed_entity_ids)
            or bool(carryover_entity_ids)
        )
        if not lore_cleared:
            fs_scores = {
                sid: sc
                for sid, sc in fs_scores.items()
                if fs_orphan_eligible.get(sid, False)
            }

        ranked_fs = sorted(
            ((sid, sc) for sid, sc in fs_scores.items() if sc >= self.min_fewshot_score),
            key=lambda kv: (-kv[1], kv[0]),
        )
        top_fs_score = ranked_fs[0][1] if ranked_fs else 0.0

        # Zero-noise hard gate & pure command short-circuit (runs AFTER carryover & critical guards)
        if (
            top_lore_score < self.min_score
            and top_fs_score < self.min_fewshot_score
            and not guaranteed_entity_ids
            and not carryover_entity_ids
            and not anti_omniscient_by_text
            and not cooldown_by_text
        ):
            is_pure_cmd = bool(
                _PURE_ADDR_CMD_RE.match(query)
                or (explicit_lang_cmd is not None and len(query) <= 24)
            )
            return _make_empty(
                "pure_command_short_circuit" if is_pure_cmd else "below_threshold",
                cooldown_active=cooldown_active,
                zh_mode=zh_voice_mode,
                top_lore_trace=top_lore_trace,
                top_fs_trace=top_fs_trace,
            )

        # ---------------- Stage 3: Guards & 4-Tier Greedy Budget Packing ----------------
        trim_notes: list[str] = []
        tier2_ids: list[str] = []
        for eid in guaranteed_entity_ids:
            if eid in snap.chunks_by_id and eid not in tier2_ids:
                tier2_ids.append(eid)
        if carryover_entity_ids:
            slots_left = max(0, 3 - len(tier2_ids))
            for eid in carryover_entity_ids[: min(2, slots_left)]:
                if eid in snap.chunks_by_id and eid not in tier2_ids:
                    tier2_ids.append(eid)
        if ranked_lore and ranked_lore[0][1] >= self.min_score:
            top_id = ranked_lore[0][0]
            if top_id not in tier2_ids:
                tier2_ids.append(top_id)

        candidate_guards: list[str] = []
        has_forbidden_quote_hit = anti_omniscient_by_text or any(
            bool(snap.chunks_by_id[cid].get("forbidden_quotes"))
            for cid in tier2_ids
            if cid in snap.chunks_by_id
        )
        if has_forbidden_quote_hit:
            candidate_guards.append(ANTI_OMNISCIENT_GUARD_TEXT)

        if cooldown_active and (tier2_ids or ranked_fs or cooldown_by_text):
            candidate_guards.append(COOLDOWN_GUARD_TEXT)

        guard_source_ids = list(tier2_ids[:2])
        if anti_omniscient_by_text:
            for high_risk_id in ("entity:vanir", "scene:05"):
                if high_risk_id in snap.chunks_by_id and high_risk_id not in guard_source_ids:
                    if (
                        high_risk_id == "entity:vanir"
                        and any(
                            k in query_lower
                            for k in ("巴尼尔", "面具恶魔", "恶魔公爵", "戴面具的恶魔", "看穿一切的恶魔", "消灭吾辈", "我を滅ぼしてみせよ", "バニル")
                        )
                    ) or (
                        high_risk_id == "scene:05"
                        and any(k in query_lower for k in ("烟花", "火药", "炸药", "花火", "火薬", "ダイナマイト"))
                    ):
                        guard_source_ids.append(high_risk_id)

        for cid in guard_source_ids:
            chunk = snap.chunks_by_id.get(cid)
            if not chunk:
                continue
            g_txt = str(chunk.get("anti_ooc_guard", "")).strip()
            if cooldown_active and g_txt:
                sanitized_g = _sanitize_guard_for_cooldown(g_txt)
                if sanitized_g != g_txt:
                    trim_notes.append(f"cooldown_sanitized_guard:{cid}")
                g_txt = sanitized_g
            if g_txt and g_txt not in candidate_guards:
                candidate_guards.append(g_txt)

        selected_guards: list[str] = []
        selected_lore: list[dict[str, Any]] = []
        selected_lore_ids: set[str] = set()
        selected_lore_lines: list[str] = []
        selected_fs: list[dict[str, Any]] = []
        selected_fs_lines: list[str] = []

        def _use_header(l_lines: Sequence[str], f_lines: Sequence[str]) -> bool:
            if not l_lines and not f_lines:
                return False
            return True

        def _fits(g_list: Sequence[str], l_lines: Sequence[str], f_lines: Sequence[str]) -> bool:
            blk = _render_context_block(
                g_list,
                l_lines,
                f_lines,
                include_header=_use_header(l_lines, f_lines),
            )
            return estimate_tokens(blk) <= token_budget

        # Tier 1: Critical Guards
        for idx_g, g in enumerate(candidate_guards):
            if idx_g >= 2 and token_budget <= 320 and len(selected_guards) >= 1:
                break
            if _fits(selected_guards + [g], selected_lore_lines, selected_fs_lines):
                selected_guards.append(g)

        selected_guard_set = set(selected_guards)

        # Tier 2: Direct Entity Guaranteed Recall (up to 3) + Top-1 Core Lore
        # When >= 3 Tier-2 chunks compete with a high-scoring Few-Shot (e.g. FS-26),
        # compact 2nd/3rd entity cards so Tier 3 preserves budget for the Few-Shot!
        compact_secondary_for_fs = len(tier2_ids) >= 3 and bool(ranked_fs) and token_budget >= 450
        if compact_secondary_for_fs:
            trim_notes.append("compact_tier2_for_fs")

        for t2_idx, cid in enumerate(tier2_ids):
            chunk = snap.chunks_by_id.get(cid)
            if not chunk or cid in selected_lore_ids:
                continue
            raw_g = str(chunk.get("anti_ooc_guard", "")).strip()
            eff_g = _sanitize_guard_for_cooldown(raw_g) if cooldown_active else raw_g
            inc_guard = eff_g not in selected_guard_set

            if compact_secondary_for_fs and t2_idx >= 1:
                candidates = [
                    _format_lore_card(chunk, include_guard=False, max_summary_chars=60, cooldown_active=cooldown_active),
                    _format_lore_card(chunk, include_guard=False, max_summary_chars=36, cooldown_active=cooldown_active),
                ]
            else:
                candidates = [
                    _format_lore_card(chunk, include_guard=inc_guard, cooldown_active=cooldown_active),
                    _format_lore_card(chunk, include_guard=False, cooldown_active=cooldown_active),
                    _format_lore_card(chunk, include_guard=False, max_summary_chars=90, cooldown_active=cooldown_active),
                    _format_lore_card(chunk, include_guard=False, max_summary_chars=48, cooldown_active=cooldown_active),
                ]
            for line in candidates:
                if _fits(selected_guards, selected_lore_lines + [line], selected_fs_lines):
                    selected_lore.append(chunk)
                    selected_lore_ids.add(cid)
                    selected_lore_lines.append(line)
                    break

        # Tier 3: Top-1 High-Scoring Few-Shot (with arc-preserving compaction & cooldown downgrade)
        if ranked_fs:
            top_fs_id = ranked_fs[0][0]
            sample = snap.samples_by_id[top_fs_id]
            variants = _compact_fewshot_variants(
                sample,
                zh_voice_mode=zh_voice_mode,
                cooldown_active=cooldown_active,
            )
            for v_idx, variant in enumerate(variants):
                if _fits(selected_guards, selected_lore_lines, selected_fs_lines + [variant]):
                    selected_fs.append(sample)
                    selected_fs_lines.append(variant)
                    if cooldown_active and bool(
                        sample.get("has_red_eye", sample.get("has_excited"))
                    ):
                        trim_notes.append(f"cooldown_downgraded_fs_red_eye:{top_fs_id}")
                    if v_idx >= 1:
                        trim_notes.append(f"fs_compact_level_{v_idx}:{top_fs_id}")
                    break

        # Tier 4: Optional Complementary Lore Card (prefer different kind, suppress weak noise)
        # Also backfills ANTI_OMNISCIENT_GUARD_TEXT if a Tier-4 chunk carries forbidden_quotes!
        present_kinds = {c.get("kind") for c in selected_lore}
        comp_min_score = max(self.min_score, 0.35 * top_lore_score)
        comp_candidates = [
            (cid, sc)
            for cid, sc in ranked_lore
            if sc >= comp_min_score and cid not in selected_lore_ids
        ]
        comp_ordered = [
            item for item in comp_candidates if snap.chunks_by_id[item[0]].get("kind") not in present_kinds
        ] + [
            item for item in comp_candidates if snap.chunks_by_id[item[0]].get("kind") in present_kinds
        ]
        for cid, _ in comp_ordered:
            chunk = snap.chunks_by_id[cid]
            needs_fq_backfill = bool(chunk.get("forbidden_quotes")) and (
                ANTI_OMNISCIENT_GUARD_TEXT not in selected_guards
            )
            raw_g = str(chunk.get("anti_ooc_guard", "")).strip()
            eff_g = _sanitize_guard_for_cooldown(raw_g) if cooldown_active else raw_g
            inc_guard = eff_g not in selected_guard_set

            trial_guards = (
                [ANTI_OMNISCIENT_GUARD_TEXT] + selected_guards
                if needs_fq_backfill
                else list(selected_guards)
            )
            trial_lines = [
                _format_lore_card(chunk, include_guard=inc_guard, cooldown_active=cooldown_active),
                _format_lore_card(chunk, include_guard=False, cooldown_active=cooldown_active),
                _format_lore_card(chunk, include_guard=False, max_summary_chars=60, cooldown_active=cooldown_active),
            ]
            placed = False
            for line in trial_lines:
                if _fits(trial_guards, selected_lore_lines + [line], selected_fs_lines):
                    if needs_fq_backfill:
                        selected_guards = trial_guards
                        selected_guard_set.add(ANTI_OMNISCIENT_GUARD_TEXT)
                        trim_notes.append(f"tier4_backfilled_anti_omniscient:{cid}")
                    selected_lore.append(chunk)
                    selected_lore_ids.add(cid)
                    selected_lore_lines.append(line)
                    placed = True
                    break
            if placed:
                break

        include_header = _use_header(selected_lore_lines, selected_fs_lines)
        if not include_header and selected_guards:
            trim_notes.append("omitted_l2_header_tight_budget")

        context_block = _render_context_block(
            selected_guards,
            selected_lore_lines,
            selected_fs_lines,
            include_header=include_header,
        )
        est = estimate_tokens(context_block)
        if est > token_budget:
            return _make_empty(
                "budget_overflow_guard",
                cooldown_active=cooldown_active,
                zh_mode=zh_voice_mode,
                top_lore_trace=top_lore_trace,
                top_fs_trace=top_fs_trace,
                trim_notes=trim_notes + ["hard_budget_fallback"],
            )

        trace = {
            "gate_reason": "hit" if context_block else "empty_after_budget",
            "direct_entities": list(direct_entity_ids),
            "carryover_entities": list(carryover_entity_ids),
            "top_lore_candidates": top_lore_trace,
            "top_fewshot_candidates": top_fs_trace,
            "selected_lore_ids": [c["id"] for c in selected_lore],
            "selected_fewshot_ids": [s["id"] for s in selected_fs],
            "cooldown_active": cooldown_active,
            "zh_voice_mode": zh_voice_mode,
            "default_voice_lang": norm_default_lang,
            "token_budget": int(token_budget),
            "estimated_tokens": est,
            "trim_notes": trim_notes,
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 3),
        }

        return RagResult(
            lore_chunks=selected_lore,
            fewshot_samples=selected_fs,
            guards=selected_guards,
            cooldown_active=cooldown_active,
            estimated_tokens=est,
            context_block=context_block,
            trace=trace,
        )

    def explain(
        self,
        user_msg: str,
        recent_turns: Sequence[Mapping[str, Any]] = (),
        token_budget: int = 750,
        default_voice_lang: str = "ja",
    ) -> dict[str, Any]:
        """Return a JSON-serializable white-box trace & injection breakdown for debugging/API preview."""
        res = self.retrieve(
            user_msg,
            recent_turns=recent_turns,
            token_budget=token_budget,
            default_voice_lang=default_voice_lang,
        )
        return {
            "ok": True,
            "query": _redact(user_msg),
            "available": self.available,
            "gate_reason": res.trace.get("gate_reason", ""),
            "cooldown_active": res.cooldown_active,
            "zh_voice_mode": bool(res.trace.get("zh_voice_mode", False)),
            "default_voice_lang": str(default_voice_lang),
            "token_budget": int(token_budget),
            "estimated_tokens": res.estimated_tokens,
            "lore_chunks": [
                {"id": c.get("id"), "kind": c.get("kind"), "title": c.get("title")}
                for c in res.lore_chunks
            ],
            "fewshot_samples": [
                {
                    "id": s.get("id"),
                    "title": s.get("title"),
                    "has_excited": bool(s.get("has_excited")),
                    "has_red_eye": bool(s.get("has_red_eye", s.get("has_excited"))),
                }
                for s in res.fewshot_samples
            ],
            "guards": list(res.guards),
            "trace": dict(res.trace),
            "context_block": res.context_block,
        }


def _format_cli_table(exp: Mapping[str, Any]) -> str:
    tr = exp.get("trace") or {}
    lines = [
        f"Query: {exp.get('query', '')}",
        f"Gate: {exp.get('gate_reason', '')} | Cooldown: {exp.get('cooldown_active')} | "
        f"ZH Mode: {exp.get('zh_voice_mode')} (default={exp.get('default_voice_lang')}) | "
        f"Tokens: {exp.get('estimated_tokens')}/{exp.get('token_budget')} | "
        f"Elapsed: {tr.get('elapsed_ms', 0)} ms",
        f"Direct Entities: {tr.get('direct_entities', [])} | Carryover: {tr.get('carryover_entities', [])}",
        f"Selected Lore: {tr.get('selected_lore_ids', [])} | Selected Few-Shot: {tr.get('selected_fewshot_ids', [])}",
        f"Trim Notes: {tr.get('trim_notes', [])}",
        "Top Lore Candidates:",
    ]
    for cand in tr.get("top_lore_candidates", ()):
        lines.append(
            f"  - {cand['id']:24s} total={cand['total']:5.2f} "
            f"(s1_d={cand['s1_direct']:.2f}, s1_c={cand['s1_carryover']:.2f}, "
            f"a={cand['bm25_alias']:.2f}, kw={cand['bm25_kw']:.2f}, 2g={cand['bm25_2gram']:.2f}, "
            f"no2g={cand['non_overlap_2grams']}, anchor={cand['passed_anchor_gate']}) "
            f"terms={cand['matched_terms']}"
        )
    lines.append("Top Few-Shot Candidates:")
    for cand in tr.get("top_fewshot_candidates", ()):
        lines.append(
            f"  - {cand['id']:6s} total={cand['total']:5.2f} "
            f"(s1={cand['s1']:.2f}, kw={cand['bm25_kw']:.2f}, 2g={cand['bm25_2gram']:.2f}, "
            f"link={cand['link_boost']:.2f}, exc={cand['has_excited']}, "
            f"red={cand.get('has_red_eye', cand['has_excited'])}, pen={cand['cooldown_penalized']})"
        )
    lines.append("--- Injected Context Block ---")
    lines.append(str(exp.get("context_block", "")) or "(empty - 0 tokens injected)")
    return "\n".join(lines)


def _cli_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="White-box CLI debugger for MeguminRagRetriever")
    parser.add_argument("--explain", required=True, help="User query string to explain")
    parser.add_argument("--prev", default="", help="Optional previous user query for 1-turn carryover")
    parser.add_argument("--excited", action="store_true", help="Simulate previous turn containing excited emotion")
    parser.add_argument("--fierce", action="store_true", help="Simulate previous turn containing angry+fierce red-eye deterrence")
    parser.add_argument("--lang", choices=("ja", "zh"), default="ja", help="Default L1 voice language")
    parser.add_argument("--budget", type=int, default=750, help="Token budget ceiling")
    parser.add_argument("--json", action="store_true", help="Output structured JSON (default)")
    parser.add_argument("--table", action="store_true", help="Output human-readable table instead of JSON")
    parser.add_argument("--lore-path", default="data/knowledge/lore_chunks.json")
    parser.add_argument("--fewshot-path", default="data/knowledge/fewshot_bank.json")
    args = parser.parse_args(argv)

    recent_turns: list[dict[str, Any]] = []
    if args.prev or args.excited or args.fierce:
        synth_segs: list[dict[str, Any]] = []
        if args.excited:
            synth_segs.append(
                {
                    "ja": "" if args.lang == "zh" else "エクスプロージョン！",
                    "zh": "Explosion！",
                    "emotion": "excited",
                    "lang": args.lang,
                }
            )
        if args.fierce:
            synth_segs.append(
                {
                    "ja": "" if args.lang == "zh" else "そこまでにしなさい！",
                    "zh": "适可而止吧！",
                    "emotion": "angry",
                    "intensity": "high",
                    "flavor": "fierce",
                    "lang": args.lang,
                }
            )
        if not synth_segs:
            synth_segs.append(
                {
                    "ja": "" if args.lang == "zh" else "承知しました。",
                    "zh": "明白了。",
                    "emotion": "neutral",
                    "lang": args.lang,
                }
            )
        default_prev = "来一发爆裂魔法" if args.excited else "触碰底线威慑"
        recent_turns.append(
            {
                "user": args.prev or default_prev,
                "segments": synth_segs,
            }
        )

    retriever = MeguminRagRetriever(lore_path=args.lore_path, fewshot_path=args.fewshot_path)
    exp = retriever.explain(
        args.explain,
        recent_turns=recent_turns,
        token_budget=args.budget,
        default_voice_lang=args.lang,
    )
    if args.table and not args.json:
        print(_format_cli_table(exp))
    else:
        print(json.dumps(exp, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
