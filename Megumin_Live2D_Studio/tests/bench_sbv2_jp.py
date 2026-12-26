"""Measure both workers and the Studio gateway with the same inputs.

Example: python3 tests/bench_sbv2_jp.py --port 18762 --sr 44100 --out /tmp/run
Use --gateway for Studio. Do not run against an active conversation or lease.
"""
import argparse
from array import array
import base64
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import statistics
import sys
from threading import Event
from time import perf_counter
import wave

TEXTS = {
    "short": "我が名はめぐみん！",
    "medium": "我は紅魔族随一の魔法使い、めぐみんだ！",
    "long": "カズマ、見ていてください！今日こそ、あの山の向こうまで届く最高の爆裂魔法をお見せしましょう！",
}
ALTERNATE = {
    "short": "今日は晴れですね。",
    "medium": "ちょむすけ、そろそろ家に帰りましょう。",
    "long": "あの丘から見える空はとてもきれいですから、明日の朝は少し早く起きて一緒に散歩に出かけませんか",
}


def request(port, gateway, sr, text, stream, *, lang="ja", emotion="neutral",
            flavor="", intensity="mid", sent=None, save=None):
    payload = dict(lang=lang, text=text, emotion=emotion, flavor=flavor,
                   intensity=intensity, streaming_interval=0.32, temperature=0.7,
                   top_p=0.85, seed=42, max_new_tokens=360)
    endpoint = ("/api/synth/qwen" + ("/stream" if stream else "")
                if gateway else "/synth_stream" if stream else "/synth")
    conn = HTTPConnection("127.0.0.1", port, timeout=45)
    pcm = bytearray()
    first = None
    done = None
    n = 0
    boundaries = []
    arrivals = []
    body = json.dumps(payload).encode()
    start = perf_counter()
    try:
        conn.request("POST", endpoint, body, {"Content-Type": "application/json"})
        if sent is not None:
            sent.set()
        with conn.getresponse() as res:
            if res.status != 200:
                raise RuntimeError(f"{endpoint} HTTP {res.status}")
            if stream:
                assert "application/x-ndjson" in res.headers["Content-Type"]
                for line in res:
                    msg = json.loads(line)
                    if msg["type"] == "done":
                        done = msg
                        break
                    assert msg["type"] == "chunk" and msg["sr"] == sr, msg["type"]
                    chunk = base64.b64decode(msg["pcm16_b64"], validate=True)
                    n += 1
                    assert msg["index"] == n and len(chunk) == 2 * msg["samples"] > 0
                    assert all(k in msg for k in ("elapsed_s", "ttfa_s"))
                    if first is None and any(chunk):
                        first = perf_counter() - start
                    arrivals.append((len(pcm)//2, perf_counter()-start))
                    if pcm:
                        boundaries.append(len(pcm) // 2)
                    pcm.extend(chunk)
                end = perf_counter()
                assert done and done["sr"] == sr and done["chunks"] == n and first
                backend = done["backend"]
            else:
                assert "audio/wav" in res.headers["Content-Type"]
                raw = res.read()
                end = perf_counter()
                with wave.open(io.BytesIO(raw), "rb") as wav:
                    assert wav.getframerate() == sr and wav.getnchannels() == 1
                    assert wav.getsampwidth() == 2
                    pcm.extend(wav.readframes(wav.getnframes()))
                backend = res.getheader("X-Backend")
                if sr == 44100:
                    for key in ("Gen-Time", "Audio-Duration", "RTF", "Sample-Rate", "RSS-MB",
                                "Backend", "SBV2-Style", "SBV2-Style-Weight"):
                        assert res.getheader("X-" + key), key
            style = res.getheader("X-SBV2-Style")
            weight = res.getheader("X-SBV2-Style-Weight")
    finally:
        conn.close()
    if save:
        with wave.open(str(save), "wb") as wav:
            wav.setparams((1, 2, sr, 0, "NONE", "not compressed"))
            wav.writeframes(pcm)
    samples = array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    duration = len(samples) / sr
    peak = max(map(abs, samples))
    assert peak > 64
    onset = next(i for i, x in enumerate(samples) if abs(x) >= 64)
    arrival = max((t for pos, t in arrivals if pos <= onset), default=end-start)
    delay = max((t - first - pos / sr for pos, t in arrivals), default=0)
    return dict(ttfa=first, wall=end-start, audio=duration, rtf=(end-start)/duration,
                sr=sr, chunks=n, backend=backend, style=style, weight=weight,
                onset_s=onset/sr, first_voiced_chunk_s=arrival,
                min_buffer_s=max(0, delay), arrivals=arrivals,
                peak=peak, clipped=sum(abs(x) >= 32767 for x in samples),
                boundary_jump=max((abs(samples[i]-samples[i-1]) for i in boundaries), default=0),
                worker_ttfa=done.get("ttfa_s") if done else None,
                start=start, end=end)


def run(args):
    phrases = ALTERNATE if args.alternate else TEXTS
    args.out.mkdir(parents=True, exist_ok=True)
    output = args.out / "measurements.jsonl"
    if output.exists():
        raise FileExistsError(output)
    common = args.port, args.gateway, args.sr
    records = []

    def commit(name, data):
        records.append(dict(name=name, **data))
        with output.open("a") as f:
            print(json.dumps(records[-1], ensure_ascii=False), file=f, flush=True)
        print(name, *(f"{k}={data[k]:.4f}" for k in ("ttfa", "rtf", "wall", "audio")
                      if data.get(k) is not None), flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(args.repeat):
            for name, text in phrases.items():
                for stream in (True, False):
                    mode = name + ("_stream" if stream else "_wav")
                    save = args.out / (mode + ".wav") if i == 0 else None
                    commit(mode, request(*common, text, stream, save=save))
            sent = Event()
            head = pool.submit(request, *common, phrases["short"], True, sent=sent)
            if not sent.wait(3):
                raise TimeoutError("head did not start")
            tail = [pool.submit(request, *common, phrases[k], False) for k in ("medium", "long")]
            parts = [head.result()] + [f.result() for f in tail]
            wall = max(p["end"] for p in parts) - parts[0]["start"]
            duration = sum(p["audio"] for p in parts)
            commit("prefetch", dict(ttfa=parts[0]["ttfa"], wall=wall, audio=duration,
                                    rtf=wall/duration, parts=parts))
    for name in dict.fromkeys(r["name"] for r in records):
        rows = [r for r in records if r["name"] == name]
        print(name, "median", *(f"{k}={statistics.median(r[k] for r in rows):.4f}"
                                for k in ("ttfa", "rtf") if rows[0][k] is not None))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--sr", type=int, required=True, choices=(24000, 44100))
    parser.add_argument("--gateway", action="store_true")
    parser.add_argument("--alternate", action="store_true", help="Independent unseen utterances")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
