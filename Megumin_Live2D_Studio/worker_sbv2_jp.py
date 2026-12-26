"""Loopback-only, Japanese Style-Bert-VITS2 worker. Run with .venv_sbv2/bin/python."""

import base64
import gc
import heapq
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import io
import json
import os
from pathlib import Path
import queue
import re
import select
import socket
import sys
import threading
import time
import wave

ENGINE_DIR = str(Path(__file__).resolve().parents[1] / "Megumin_SBV2_JP")
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

SR = 44100
STYLES = ("Neutral", "Serious", "Happy", "Proud", "Angry", "Angry_Sulk", "Angry_Fierce",
          "Sad", "Exhausted", "Shy", "Surprised", "Excited", "Gentle")
BASE = {name.lower(): name for name in
        ("Neutral", "Happy", "Proud", "Angry", "Sad", "Shy", "Surprised", "Excited")}
FLAVORS = {
    "fierce": "Angry_Fierce", "sulk": "Angry_Sulk", "exhausted": "Exhausted",
    "gentle": "Gentle", "serious": "Serious", "chant": "Excited",
    "smug": "Proud", "bluff": "Proud", "wry": "Gentle", "doubt": "Serious",
    "puzzle": "Surprised", "flustered": "Shy",
}
WEIGHTS = {
    "Neutral": (1.0, 1.0, 1.0),  # Equal to the center vector at all intensities.
    "Serious": (0.80, 1.0, 1.18),
    "Happy": (0.80, 1.0, 1.20),
    "Proud": (0.80, 1.0, 1.20),
    "Angry": (0.80, 1.0, 1.22),
    "Angry_Sulk": (0.80, 1.0, 1.18),
    "Angry_Fierce": (0.80, 1.0, 1.20),
    "Sad": (0.80, 1.0, 1.18),
    "Exhausted": (0.85, 1.05, 1.20),
    "Shy": (0.80, 1.0, 1.20),
    "Surprised": (0.80, 1.0, 1.20),
    "Excited": (0.85, 1.0, 1.20),
    "Gentle": (0.75, 1.0, 1.15),
}


def _prosody(length_scale, sdp_ratio=0.35, noise_scale=0.6, noise_scale_w=0.8):
    return dict(length_scale=length_scale, sdp_ratio=sdp_ratio,
                noise_scale=noise_scale, noise_scale_w=noise_scale_w)


# Starting points for listening tests. Length scales apply to predicted
# phoneme durations before rounding, not to the final PCM playback rate.
PROSODY = {
    "Neutral": _prosody(1.00),
    "Serious": _prosody(1.00, 0.32),
    "Happy": _prosody(1.00),
    "Proud": _prosody(1.06),
    "Angry": _prosody(1.00, 0.30),
    "Angry_Sulk": _prosody(1.04),
    "Angry_Fierce": _prosody(1.03, 0.30),
    "Sad": _prosody(1.09),
    "Exhausted": _prosody(1.12),
    "Shy": _prosody(1.10),
    "Surprised": _prosody(1.03, 0.32),
    "Excited": _prosody(1.06),
    "Gentle": _prosody(1.00),
}
TUNING_LIMITS = {
    "length_scale": (0.75, 1.4), "sdp_ratio": (0, 1),
    "noise_scale": (0, 1.2), "noise_scale_w": (0, 1.5), "style_weight": (0, 1.5),
}
SENTENCE_END = re.compile(r"(?:[。！？!?]+[」』）]*|\r?\n)+")
MIN_CLAUSE = 6
COMFORT_LIMIT = 65
HARD_LIMIT = 100
VARIANT = os.getenv("SBV2_MODEL_VARIANT", "e100").lower()
BACKEND = os.getenv("SBV2_BACKEND", "onnx-mlx")
THREADS = int(os.getenv("SBV2_THREADS", "8"))
LABEL = f"SBV2 JP-Extra {VARIANT} {BACKEND}"


def resolve_style(emotion="neutral", flavor="", intensity="mid"):
    base = BASE.get(str(emotion).lower(), "Neutral")
    flavor = str(flavor).lower()
    style = FLAVORS.get(flavor, base)
    level = {"low": 0, "mid": 1, "high": 2}.get(str(intensity).lower(), 1)
    weights = WEIGHTS[style]
    if flavor in ("bluff", "wry", "doubt", "puzzle"):
        weights = (0.65, 0.82, 1.0)
    return style, weights[level]


def _bounded(sentence, *, unterminated=False):
    """Allow one soft split in a long unfinished sentence, then enforce the hard cap."""
    size = len(sentence)
    if size <= (COMFORT_LIMIT if unterminated else HARD_LIMIT):
        yield sentence
        return
    commas = (i + 1 for i, c in enumerate(sentence)
              if c == "、" and MIN_CLAUSE <= i + 1 <= size - MIN_CLAUSE)
    cut = min(commas, key=lambda i: abs(2 * i - size), default=None)
    if cut is None:
        if size <= HARD_LIMIT:
            yield sentence
            return
        # Balance both sides and keep ellipses with the surrounding words.
        safe = (i for i in range(MIN_CLAUSE, size - MIN_CLAUSE + 1)
                if sentence[i - 1] not in "…." and sentence[i] not in "….、")
        cut = min(safe, key=lambda i: abs(2 * i - size), default=size // 2)
    yield from _bounded(sentence[:cut])
    yield from _bounded(sentence[cut:])


def split_clauses(text):
    """Keep raw punctuation for the engine's pause logic, in both delivery modes."""
    has_speech = importlib.import_module("sbv2_prosody").has_speech
    parts = []
    start = 0
    ends = [(m.end(), False) for m in SENTENCE_END.finditer(text)]
    ends.append((len(text), True))
    for end, unterminated in ends:
        if end == start:
            continue
        for part in _bounded(text[start:end], unterminated=unterminated):
            if not has_speech(part):
                continue
            if (parts and len(parts[-1]) + len(part) <= HARD_LIMIT
                    and min(len(parts[-1].strip()), len(part.strip())) < MIN_CLAUSE):
                parts[-1] += part
            else:
                parts.append(part)
        start = end
    return parts


def synthesis_job(req, *, stream):
    text = req.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1000:
        raise ValueError("invalid text")
    clauses = split_clauses(text.strip())
    if not clauses:
        raise ValueError("no spoken content")
    style, weight = resolve_style(req.get("emotion"), req.get("flavor"), req.get("intensity"))
    params = dict(PROSODY[style], style_weight=weight)
    for name, (low, high) in TUNING_LIMITS.items():
        if name in req:
            value = req[name]
            # Reject booleans, numeric strings and non-finite JSON extensions.
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError("invalid tuning value")
            params[name] = float(value)
    if "use_marine" in req and not isinstance(req["use_marine"], bool):
        raise ValueError("invalid marine flag")
    seed = int(req["seed"]) % (1 << 63) if req.get("seed") is not None else 42
    return dict(clauses=clauses, style=style, weight=params.pop("style_weight"),
                stream=stream, seed=seed, use_marine=req.get("use_marine"), **params)


def rss_mb():
    # macOS ru_maxrss is a high-water mark. Use the current resident size here.
    return round(importlib.import_module("psutil").Process().memory_info().rss / 1048576, 1)


class Inference:
    """One owning thread for Open JTalk, Metal and both models. Health never queues."""
    def __init__(self, preload):
        self.jobs = []
        self.sequence = 0
        self.batch = 0
        self.submission = threading.Condition()
        self.engine = None
        self.state = dict(loaded=False, loading=preload, error=None, load_time_s=0.0)
        if preload:
            self.submit("/load", {})
        threading.Thread(target=self.run, name="sbv2", daemon=True).start()

    def health(self):
        return dict(self.state, ok=True, model="megumin_jp", variant=VARIANT,
                    backend=LABEL, rss_mb=rss_mb(), sr=SR, styles=STYLES)

    def submit(self, path, request):
        cancelled = threading.Event()
        output = queue.SimpleQueue()
        # Prefer simultaneous first streams over speculative WAVs, never
        # overtake a lifecycle operation or let unload jump an earlier WAV.
        with self.submission:
            if len(self.jobs) >= 64:
                raise queue.Full
            priority = {"/synth_stream": 0, "/synth": 1}.get(path, 2)
            self.sequence += 1
            # Separate client connections can arrive slightly out of order.
            # Grace applies only to a WAV at the head of an idle queue.
            ready_at = time.monotonic() + (0.005 if priority == 1 else 0)
            heapq.heappush(self.jobs, (self.batch, priority, self.sequence, ready_at,
                                       path, request, output, cancelled))
            if priority == 2:
                self.batch += 1
            self.submission.notify()
        return output, cancelled

    def next_job(self):
        with self.submission:
            while True:
                self.submission.wait_for(lambda: self.jobs)
                delay = self.jobs[0][3] - time.monotonic()
                if delay <= 0:
                    return heapq.heappop(self.jobs)[4:]
                self.submission.wait(delay)

    def load(self):
        if self.engine is not None:
            return
        started = time.perf_counter()
        self.state.update(loading=True, error=None)
        try:
            engine_cls = importlib.import_module("sbv2_engine").Engine
            engine = engine_cls(VARIANT, BACKEND, STYLES, THREADS)
            for text in ("おはようございます。", "今日はいい天気ですね。一緒にお散歩に行きましょう。"):
                for _ in engine.pcm([text], "Neutral", 1.0, 42, True):
                    pass
            gc.collect()
            self.engine = engine
            self.state.update(loaded=True, loading=False,
                              load_time_s=round(time.perf_counter() - started, 3))
            print(f"[sbv2] {LABEL} ready ({self.state['load_time_s']} s)", flush=True)
        except Exception as exc:
            self.state.update(loaded=False, loading=False, error=type(exc).__name__)
            print(f"[sbv2] load failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            raise

    def run(self):
        while True:
            path, request, output, cancelled = self.next_job()
            try:
                if cancelled.is_set():
                    continue
                if path == "/unload":
                    self.engine = None
                    gc.collect()
                    if "mlx.core" in sys.modules:
                        sys.modules["mlx.core"].clear_cache()
                    self.state.update(loaded=False, loading=False, error=None, load_time_s=0.0)
                else:
                    self.load()
                    if path != "/load":
                        for data in self.engine.pcm(**request, cancelled=cancelled.is_set):
                            if cancelled.is_set():
                                break
                            output.put(data)
            except Exception as exc:
                # Do not expose text, filesystem paths or a traceback over HTTP.
                print(f"[sbv2] {path} failed: {type(exc).__name__}", file=sys.stderr, flush=True)
                output.put({"error": f"SBV2 {type(exc).__name__}"})
            finally:
                output.put(None)
                # next_job() can block indefinitely. Drop the previous line,
                # its PCM and any unconsumed queue entries before waiting.
                request = data = output = cancelled = None


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30
    disable_nagle_algorithm = True

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            # A keep-alive client may go away between two requests.
            self.close_connection = True

    def log_message(self, *args):
        pass

    def send_json(self, status, obj):
        data = encode(obj)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, self.server.worker.health())
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get("Transfer-Encoding") or not 0 <= size <= 65536:
                self.close_connection = True
                self.send_json(413, {"error": "invalid body size"})
                return
            req = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(req, dict):
                raise ValueError()
            if self.path not in ("/load", "/unload", "/synth", "/synth_stream"):
                self.send_json(404, {"error": "not found"})
                return
            started = time.perf_counter()
            job = {}
            worker = self.server.worker
            if self.path.startswith("/synth"):
                job = synthesis_job(req, stream=self.path == "/synth_stream")
                if worker.state["loading"] or worker.state["error"]:
                    self.send_json(503, {"error": "SBV2 not ready"})
                    return
        except (TypeError, ValueError, OverflowError):
            self.send_json(400, {"error": "invalid synthesis request"})
            return
        try:
            output, cancelled = worker.submit(self.path, job)
        except queue.Full:
            self.send_json(503, {"error": "SBV2 busy"})
            return
        try:
            self.respond(output, job, started)
        except OSError:
            self.close_connection = True
        finally:
            cancelled.set()

    def emit(self, event):
        line = encode(event) + b"\n"
        self.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
        self.wfile.flush()

    def audio_headers(self, job):
        self.send_response(200)
        self.send_header("X-Sample-Rate", str(SR))
        self.send_header("X-Backend", LABEL)
        self.send_header("X-SBV2-Style", job["style"])
        self.send_header("X-SBV2-Style-Weight", str(job["weight"]))
        self.send_header("Cache-Control", "no-store")

    def respond(self, output, job, started):
        body = bytearray()
        index = samples = 0
        ttfa = None
        while True:
            if select.select([self.connection], [], [], 0)[0]:
                if not self.connection.recv(1, socket.MSG_PEEK):
                    self.close_connection = True
                    return
            try:
                data = output.get(timeout=0.02)
            except queue.Empty:
                continue
            if isinstance(data, dict):
                if index:
                    self.emit(dict(data, type="error"))
                    self.wfile.write(b"0\r\n\r\n")
                else:
                    self.send_json(503, data)
                return
            if data is None:
                break
            if not job["stream"]:
                body.extend(data)
                continue
            if not index:
                self.audio_headers(job)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
            for start in range(0, len(data), 16384):
                raw = data[start:start + 16384]
                elapsed = round(time.perf_counter() - started, 6)
                if ttfa is None:
                    ttfa = elapsed
                index += 1
                samples += len(raw) // 2
                self.emit(dict(type="chunk", index=index, sr=SR, samples=len(raw) // 2,
                               elapsed_s=elapsed, ttfa_s=ttfa,
                               pcm16_b64=base64.b64encode(raw).decode("ascii")))
        if not job:
            self.send_json(200, self.server.worker.health())
            return
        duration = (samples or len(body) // 2) / SR
        elapsed = time.perf_counter() - started
        if duration <= 0:
            self.send_json(503, {"error": "no audio"})
            return
        if index:
            self.emit(dict(type="done", sr=SR, chunks=index, ttfa_s=ttfa,
                           gen_time_s=round(elapsed, 6), duration_s=round(duration, 6),
                           rtf=round(elapsed / duration, 6), rss_mb=rss_mb(), backend=LABEL))
            self.wfile.write(b"0\r\n\r\n")
            return
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, SR, 0, "NONE", "not compressed"))
            wav.writeframes(body)
        self.audio_headers(job)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(buffer.tell()))
        self.send_header("X-Gen-Time", f"{elapsed:.6f}")
        self.send_header("X-Audio-Duration", f"{duration:.6f}")
        self.send_header("X-RTF", f"{elapsed / duration:.6f}")
        self.send_header("X-RSS-MB", str(rss_mb()))
        self.end_headers()
        self.wfile.write(buffer.getbuffer())


def main():
    if VARIANT not in ("e100", "e40") or not 1 <= THREADS <= 12:
        raise SystemExit("Invalid SBV2_MODEL_VARIANT or SBV2_THREADS")
    port = int(os.getenv("SBV2_PORT", "18762"))
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.worker = Inference(os.getenv("PRELOAD", "1") == "1")
        print(f"[sbv2] 127.0.0.1:{port} {LABEL}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()

