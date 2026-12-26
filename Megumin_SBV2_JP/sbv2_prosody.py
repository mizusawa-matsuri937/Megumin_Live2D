"""Speech-only Japanese normalization and JP-Extra accent adjustments.

The worker can import the text helpers without loading Torch or Open JTalk.
The dedicated Engine must install its dictionary and tokenizer before frontend().
"""
import csv
from functools import lru_cache
import os
from pathlib import Path
import re
import sys
import time
import unicodedata

_STUDIO = Path(__file__).resolve().parents[1] / "Megumin_Live2D_Studio"
_MARINE = _STUDIO / ".venv_sbv2" / "marine" / "v0.0.2"
_SPEECH = re.compile(r"[ぁ-ゖァ-ヺ一-鿿㐀-䶿A-Za-z0-9Α-ω]")
# Exclude kanji compounds (怪我、自我、無我 etc.) and leave 我が/我々/我ら alone.
_WARE = re.compile(r"(?<![一-鿿㐀-䶿々])我(?=は|を|に|の|こそ)")
_DOTS = re.compile(r"(?:[.…．‥]{2,}|[…‥]|[・·]{3,})\s*([。！？!?]?)")
READINGS = {
    "紅魔族": "コウマゾク", "爆裂魔法": "バクレツマホー", "めぐみん": "メグミン",
    "ちょむすけ": "チョムスケ", "エクスプロージョン": "エクスプロージョン",
    "ゆんゆん": "ユンユン", "カズマ": "カズマ", "アクア": "アクア",
    "ダクネス": "ダクネス", "蒼穹": "ソーキュー", "深紅": "シンク",
    "こめっこ": "コメッコ", "ウォルバク": "ウォルバク", "バニル": "バニル",
    "ウィズ": "ウィズ", "アイリス": "アイリス", "クリス": "クリス", "アクセル": "アクセル",
    "紅魔": "コウマ", "紅魔の里": "コウマノサト", "アークウィザード": "アークウィザード",
    "ちゅんちゅん丸": "チュンチュンマル", "お頭": "オカシラ", "頭目": "トーモク",
    "副首領": "フクシュリョー", "魔王軍": "マオーグン", "魔道具": "マドーグ",
    "一日一爆": "イチニチイッパク", "明後日": "アサッテ", "何だか": "ナンダカ",
    "何とか": "ナントカ", "何時も": "イツモ", "有り難う": "アリガトー", "御免なさい": "ゴメンナサイ",
}


def has_speech(text: str) -> bool:
    return bool(_SPEECH.search(unicodedata.normalize("NFKC", text)))


def preprocess_japanese_text(text: str) -> str:
    """Give a hesitation one breath, keep question/exclamation and genuine ー."""
    text = text.strip()
    text = re.sub(r"(?<=\d)[～〜~]+(?=\d)", "から", text)
    text = re.sub(r"[～〜~]+", "", text)
    text = _DOTS.sub(lambda m: m[1] or ("、" if m.end() < len(text) else "。"), text)
    text = re.sub(r"[、,，]+(?=[、,，。！？!?])", "", text)
    # Match the worker's content test even for compatibility forms (①, ㍻).
    text = unicodedata.normalize("NFKC", text)
    start = _SPEECH.search(text)
    if not start:
        return ""
    offset = start.start()
    if offset and text[offset - 1] in "$¥£€" and text[offset].isdigit():
        offset -= 1
    return _WARE.sub("われ", text[offset:])


@lru_cache(maxsize=1)
def _dictionary():
    with (_STUDIO / "dict_data" / "megumin.csv").open(encoding="utf-8", newline="") as f:
        return {row[0]: row for row in csv.reader(f)}


def verify_dictionary() -> dict[str, str]:
    import pyopenjtalk as jt

    readings = {word: jt.g2p(word, kana=True) for word in READINGS}
    if readings != READINGS:
        raise ValueError("Open JTalk pronunciation check failed: " +
                         ", ".join(k for k, v in readings.items() if v != READINGS[k]))
    for word, row in _dictionary().items():
        features = jt.run_frontend(word)
        if len(features) != 1:
            raise ValueError(f"Open JTalk split dictionary entry: {word}")
        node = features[0]
        if (node["string"] != word or [node["pos"], node["pos_group1"]] != row[4:6]
                or f"{node['acc']}/{node['mora_size']}" != row[13]):
            raise ValueError(f"Open JTalk dictionary POS/accent mismatch: {word}")
    return readings


def adjust_njd(features: list[dict]) -> list[dict]:
    """Retain token and mora boundaries. Edit accent phrases only."""
    nodes = [n.copy() for n in features]
    words = [n["string"] for n in nodes]
    for i, node in enumerate(nodes):
        if not i or not nodes[i - 1]["mora_size"]:
            continue
        prev, word = words[i - 1:i + 1]
        after = words[i + 1] if i + 1 < len(words) else ""
        if (prev, word) == ("紅魔族", "随一"):
            # NJD moved the nucleus from mora 3 to 6 while forming a 9-mora compound.
            nodes[i - 1]["acc"] = 3
            node.update(chain_flag=0, acc=1)
        elif (word == "ん" and after == "です" and node["pos"] == "名詞"
              or word == "みたい" and after == "な" and node["pos"] == "名詞"):
            node["chain_flag"] = 1
            nodes[i + 1]["chain_flag"] = 1
        elif prev in ("何と", "なんと") and word == "いう":
            node["chain_flag"] = 1
    return nodes


@lru_cache(maxsize=1)
def _predictor():
    # Use a local directory explicitly: Predictor() otherwise downloads at runtime.
    if not all((_MARINE / name).is_file() for name in ("config.yaml", "model.pth", "vocab.pkl")):
        raise FileNotFoundError("marine v0.0.2 unavailable")
    import marine
    from marine.predict import Predictor
    predictor = Predictor(model_dir=str(_MARINE), device="cpu")
    if marine.__version__ == "0.0.6":
        # Both pack_corpus and predict encode surface IDs in uint8. Keep this
        # release's exact indexing without relying on implicit NumPy overflow.
        ids = predictor.feature_set.feature_to_id["surface"]
        predictor.feature_set.feature_to_id["surface"] = {k: v % 256 for k, v in ids.items()}
    return predictor


def _predict(nodes):
    from marine.utils.openjtalk_util import (
        convert_njd_feature_to_marine_feature, convert_open_jtalk_format_label,
    )
    from pyopenjtalk.utils import merge_njd_marine_features

    features = convert_njd_feature_to_marine_feature(nodes)
    predictor = _predictor()
    result = predictor.predict([features])
    # Marine can propose a break inside an NJD node. Discard these before
    # conversion, otherwise its converter truncates and shifts later nuclei.
    boundaries = predictor.feature_set.convert_nodes_to_feature(features)["morph_boundary"]
    breaks = result["accent_phrase_boundary"][0]
    result["accent_phrase_boundary"][0] = [
        flag if boundary else 0 for flag, boundary in zip(breaks, boundaries, strict=True)
    ]
    return merge_njd_marine_features(nodes, convert_open_jtalk_format_label(result, [boundaries]))


def _protect_phrases(nodes, predicted):
    # NJD stores the nucleus on the first node of a phrase. Preserve the whole
    # phrase containing a dictionary entry, plus the boundary on its right.
    protected = _dictionary()
    i = 0
    while i < len(nodes):
        end = i + 1
        while end < len(nodes) and nodes[end]["chain_flag"] == 1:
            end += 1
        if not nodes[i]["mora_size"] or any(n["string"] in protected for n in nodes[i:end]):
            predicted[i:end] = nodes[i:end]
            if end < len(nodes):
                predicted[end]["chain_flag"] = nodes[end]["chain_flag"]
        i = end
    return predicted


_LABEL = re.compile(r"-([^+]+)\+[^/]+/A:(-?\d+)\+(\d+)\+\d+/.+?/F:(\d+)_")


def _label_tones(labels, phones):
    """Translate full-context A (relative position) and F (phrase length) to H/L.

    A single-mora phrase is low in SBV2. Otherwise a first-mora nucleus
    starts high, all other phrases rise at mora two and fall after the nucleus.
    """
    from style_bert_vits2.nlp.symbols import PUNCTUATIONS

    pairs = []
    reset = True
    for label in labels:
        match = _LABEL.search(label)
        if not match:  # sil or pau
            reset = True
            continue
        phone, relative, pos, length = match.groups()
        relative, pos = int(relative), int(pos)
        # An occasional suffix is still attached across a pause in NJD.
        # JP-Extra resets to low there until the next phrase starts.
        if pos == 1:
            reset = False
        high = not reset and length != "1" and relative <= 0 and (pos > 1 or relative == 0)
        pairs.append(("q" if phone == "cl" else phone.lower() if phone in "AEIOU" else phone,
                      int(high)))
    spoken = [p for p in phones if p != "_" and p not in PUNCTUATIONS]
    if spoken != [p for p, _ in pairs]:
        raise ValueError("NJD phoneme alignment changed")
    accents = iter(v for _, v in pairs)
    return [0 if p == "_" or p in PUNCTUATIONS else next(accents) for p in phones]


def frontend(text: str, *, use_marine: bool | None = None, diagnostics: dict | None = None):
    import pyopenjtalk as jt
    from style_bert_vits2.nlp.japanese.normalizer import normalize_text
    from style_bert_vits2.nlp.japanese.g2p import g2p

    norm = normalize_text(preprocess_japanese_text(text)).lstrip(",.!?'-")
    if not norm:
        raise ValueError("No spoken Japanese text")
    # Keep upstream JP-Extra's punctuation, phone and word2ph decisions unchanged.
    phones, tones, counts = g2p(norm)
    original = jt.run_frontend(norm)
    nodes = adjust_njd(original)
    if nodes != original:
        tones = _label_tones(jt.make_label(nodes), phones)
    if use_marine is None:
        use_marine = os.getenv("SBV2_USE_MARINE", "0") == "1"
    used, elapsed, cpu_ms, error = False, 0.0, 0.0, None
    rule_tones = tones
    changed = []
    if use_marine:
        start = time.perf_counter()
        cpu_start = time.process_time()
        try:
            predicted = _protect_phrases(nodes, _predict(original))
            tones = _label_tones(jt.make_label(adjust_njd(predicted)), phones)
            used = True
        except Exception as exc:
            # Missing/unsupported optional package or predictor. Keep rule tones.
            error = type(exc).__name__
        cpu_ms = (time.process_time() - cpu_start) * 1000
        elapsed = (time.perf_counter() - start) * 1000
        changed = [i for i, (a, b) in enumerate(zip(rule_tones, tones, strict=True)) if a != b]
        if diagnostics is None:
            status = f"fallback={error}" if error else f"changed_phones={len(changed)}"
            print(f"[sbv2] marine {status} wall_ms={elapsed:.2f} cpu_ms={cpu_ms:.2f}",
                  file=sys.stderr, flush=True)
    if diagnostics is not None:
        diagnostics.update(marine_used=used, marine_ms=elapsed, marine_error=error,
                           marine_cpu_ms=cpu_ms, changed_phones=changed,
                           rule_hl="".join("LH"[t] for t in rule_tones),
                           hl="".join("LH"[t] for t in tones), kana=jt.g2p(norm, kana=True))
    return norm, phones, tones, counts
