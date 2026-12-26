"""Exercise gateway voice routing and all supervised styles on real local workers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import time

from bench_sbv2_jp import request, TEXTS


CASES = [
    ("neutral", "default", "Neutral", "カズマ、私はめぐみんです。"),
    ("neutral", "serious", "Serious", "紅魔族の名にかけて、約束します。"),
    ("happy", "default", "Happy", "ゆんゆん、会えて嬉しいです！"),
    ("proud", "default", "Proud", "我が名はめぐみん！"),
    ("angry", "default", "Angry", "アクア、いい加減にしてください！"),
    ("angry", "sulk", "Angry_Sulk", "もう、カズマのばか。"),
    ("angry", "fierce", "Angry_Fierce", "爆裂魔法を甘く見るな！"),
    ("sad", "default", "Sad", "ちょむすけ、どこに行ったの？"),
    ("sad", "exhausted", "Exhausted", "もう、一歩も動けません。"),
    ("shy", "default", "Shy", "そんなに見つめないでください。"),
    ("surprised", "default", "Surprised", "えっ、ダクネスがここに！？"),
    ("excited", "default", "Excited", "蒼穹に響け、エクスプロージョン！"),
    ("happy", "gentle", "Gentle", "深紅の夕焼けがきれいですね。"),
]


def health(port, path="/health"):
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path)
        with conn.getresponse() as response:
            assert response.status == 200
            return json.load(response)
    finally:
        conn.close()


def run(args):
    args.out.mkdir(parents=True, exist_ok=False)
    worker = health(args.worker)
    assert worker["ok"] and worker["loaded"] and not worker["loading"]
    assert worker["variant"] == "e100" and worker["sr"] == 44100
    assert all(k in worker for k in ("model", "load_time_s", "backend", "rss_mb", "styles", "error"))
    assert list(worker["styles"]) == [row[2] for row in CASES]
    status = health(args.gateway, "/api/status")
    assert status["sbv2"]["variant"] == "e100" and status["qwen"]["loaded"]
    assert status["qwen"]["precision"] == "8bit"
    print(json.dumps(worker, ensure_ascii=False))
    rows = []
    for emo, flavor, style, text in CASES:
        weights = []
        for level in ("low", "mid", "high"):
            sample = args.out / f"{style}-{level}.wav"
            result = request(args.gateway, True, 44100, text, False,
                             emotion=emo, flavor=flavor, intensity=level, save=sample)
            assert result["style"] == style and result["clipped"] == 0, result
            rows.append(dict(emotion=emo, flavor=flavor, intensity=level, **result))
            weights.append(float(result["weight"]))
        print(style, weights, [r["peak"] for r in rows[-3:]], flush=True)
        assert weights == sorted(weights)
        if style != "Neutral":
            assert weights[0] < weights[-1]
    (args.out / "styles.json").write_text(json.dumps(rows, indent=2))
    routes = []
    for lang in ("jp", "Japanese", "zh", "Chinese"):
        for stream in (True, False):
            cn = lang in ("zh", "Chinese")
            txt = "我是惠惠，今天也请多指教。" if cn else TEXTS["short"]
            data = request(args.gateway, True, 24000 if cn else 44100, txt, stream,
                           lang=lang, save=args.out / f"{lang}-{stream}.wav")
            if cn:
                assert "mlx" in data["backend"].lower() and "8" in data["backend"]
            routes.append(dict(lang=lang, stream=stream, **data))
            print(lang, stream, data["backend"], data["sr"], flush=True)
    (args.out / "routes.json").write_text(json.dumps(routes, indent=2))
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(request, args.worker, False, 44100, TEXTS["long"], False)
        probes = []
        while not future.done():
            time.sleep(0.01)
            start = time.perf_counter()
            assert health(args.worker)["loaded"]
            probes.append(time.perf_counter() - start)
        synthesis = future.result()
    assert probes and max(probes) < synthesis["wall"]
    print("Concurrent health", len(probes), max(probes), "synthesis", synthesis["wall"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=int, default=18762)
    parser.add_argument("--gateway", type=int, default=8791)
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
