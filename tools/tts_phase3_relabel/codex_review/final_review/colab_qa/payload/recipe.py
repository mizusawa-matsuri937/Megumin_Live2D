"""Shared manifest, split, sampling and optimizer-step policy. No GPU dependencies."""
from collections import Counter, defaultdict
from math import ceil, cos, pi
import random

PROMPTS = {
    "neutral": "Calm, steady, natural conversational tone.",
    "serious": "Calm, serious, and focused tone.",
    "gentle": "Warm, gentle, and reassuring soft voice.",
    "happy": "Cheerful, bright, and lively tone.",
    "proud": "Confident, smug, and boastful tone.",
    "angry": "Sharp, indignant, and angry tone.",
    "sulk": "Pouty, annoyed, and complaining tone.",
    "fierce": "Low, sharp, stern, and intimidating tone.",
    "sad": "Soft, downcast, and sad tone.",
    "shy": "Shy, hesitant, and slightly flustered soft voice.",
    "surprised": "Startled, surprised, and quick-paced tone.",
    "excited": "Very excited, dramatic, and energetic shouting tone.",
    "exhausted": "Exhausted, weak, breathy, and slow voice.",
}

def counts(rows):
    c = Counter(r["instruct"] for r in rows)
    assert len(set(PROMPTS.values())) == 13 and not (c.keys() - set(PROMPTS.values()))
    return {p: c[p] for p in PROMPTS.values()}

def split(rows, seed=42, target=30, max_mult=3):
    """Never hold out the shared reference, fragments or repeated utterances."""
    if target < 0 or max_mult < 0:
        raise ValueError("Sampling limits must be nonnegative")
    rng = random.Random(seed)
    sampler = random.Random(seed+1)
    groups = defaultdict(list)
    text_freq = Counter(r["text"] for r in rows)
    assert len({r["uid"] for r in rows}) == len({r["audio"] for r in rows}) == len(rows)
    for row in sorted(rows, key=lambda r: r["uid"]):
        groups[row["instruct"]].append(row)
    train, val, sampled = [], [], []
    sizes = counts(rows)
    quotas = {p: 2 if n >= 30 else int(n >= 10) for p, n in sizes.items()}
    # Fill any shortfall on the historical strict profile, largest strata first.
    for prompt in sorted(sizes, key=sizes.get, reverse=True):
        if sum(quotas.values()) >= 13:
            break
        if sizes[prompt] >= 7:
            quotas[prompt] = min(2, quotas[prompt] + 13 - sum(quotas.values()))
    for prompt, n in quotas.items():
        bucket = groups[prompt]
        eligible = [r for r in bucket if r["audio"] != r["ref_audio"]
                    and r["uid"].count("_") == 1 and text_freq[r["text"]] == 1]
        chosen = rng.sample(eligible, n)
        val.extend(chosen)
        rest = [r for r in bucket if r not in chosen]
        train.extend(rest)
        sampled.extend(rest)
        extra = min(target, len(rest)*max_mult) - len(rest)
        while extra > 0:
            repeat = sampler.sample(rest, min(extra, len(rest)))
            sampled.extend(repeat)
            extra -= len(repeat)
    assert len(train) + len(val) == len(rows) and 13 <= len(val) <= 20
    assert not {r["uid"] for r in val}.intersection(r["uid"] for r in sampled)
    assert not {r["text"] for r in val}.intersection(r["text"] for r in sampled)
    assert set(r["uid"] for r in sampled) == set(r["uid"] for r in train)
    return train, val, sampled

def schedule(step, total, warmup_ratio, floor):
    """One-based index of the update about to be applied."""
    assert 1 <= step <= total and 0 <= warmup_ratio < 1 and 0 <= floor <= 1
    warmup = min(ceil(total * warmup_ratio), total - 1)
    if step <= warmup:
        return step / warmup
    peak = max(1, warmup)
    progress = (step - peak) / max(1, total - peak)
    return floor + (1 - floor) * (1 + cos(pi * progress)) / 2
