import base64
import gc
import io
import json
import os
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mlx.core as mx
import numpy as np
import psutil
import soundfile as sf

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from mlx_audio.tts.utils import load_model

MODELS_DIR = "/Users/aqua_night/codex_project/Megumin_Live2D/models"
PRECISION_MAP = {
    "8bit": ("qwen3_tts_megumin_ep4_8bit", "Apple MLX 8-bit (无损极速 · 推荐)"),
    "6bit": ("qwen3_tts_megumin_ep4_6bit", "Apple MLX 6-bit (极限提速)"),
    "bf16": ("qwen3_tts_megumin_ep4_custom", "Apple MLX BF16 (原版精度)"),
}

PORT = int(os.environ.get("QWEN_PORT", "18761"))
LOCK = threading.Lock()
PROC = psutil.Process(os.getpid())

STATE = {
    "model": None,
    "precision": os.environ.get("QWEN_PRECISION", "8bit"),
    "loaded": False,
    "loading": False,
    "load_time_s": None,
    "error": None,
}


def rss_mb():
    rss = PROC.memory_info().rss / (1024 * 1024)
    try:
        mlx_mem = mx.get_active_memory() / (1024 * 1024)
    except Exception:
        mlx_mem = 0.0
    return round(max(rss, mlx_mem), 1)


def backend_label():
    return PRECISION_MAP.get(STATE["precision"], PRECISION_MAP["8bit"])[1]


def ensure_loaded(precision=None, warmup=True):
    target_prec = precision or STATE["precision"]
    if target_prec not in PRECISION_MAP:
        target_prec = "8bit"

    if STATE["model"] is not None and STATE["precision"] != target_prec:
        unload_model()

    if STATE["model"] is None:
        STATE["loading"] = True
        STATE["error"] = None
        STATE["precision"] = target_prec
        rel_dir, label = PRECISION_MAP[target_prec]
        mpath = os.path.join(MODELS_DIR, rel_dir)
        t0 = time.perf_counter()
        try:
            print(f"[LocalQwenMLX] Loading {mpath} ({label})...", flush=True)
            m = load_model(mpath)
            if warmup:
                mx.random.seed(42)
                _ = list(
                    m.generate_custom_voice(
                        text="你好。",
                        speaker="megumin",
                        language="Chinese",
                        max_tokens=20,
                        temperature=0.7,
                        top_p=0.85,
                    )
                )
            STATE["model"] = m
            STATE["loaded"] = True
            STATE["load_time_s"] = round(time.perf_counter() - t0, 2)
            print(f"[LocalQwenMLX] Ready ({target_prec}, warmed) in {STATE['load_time_s']}s | mem={rss_mb()} MB", flush=True)
        except Exception as e:
            STATE["error"] = str(e)
            traceback.print_exc()
            raise
        finally:
            STATE["loading"] = False
    return STATE["model"]


def unload_model():
    if STATE["model"] is not None:
        STATE["model"] = None
        STATE["loaded"] = False
        gc.collect()
        try:
            mx.clear_cache()
        except Exception:
            pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[LocalQwenMLX] {fmt % args}", flush=True)

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {
                "ok": True,
                "model": f"qwen3_sft_ep4_{STATE['precision']}",
                "precision": STATE["precision"],
                "loaded": STATE["loaded"],
                "loading": STATE["loading"],
                "load_time_s": STATE["load_time_s"],
                "backend": backend_label(),
                "rss_mb": rss_mb(),
                "sr": 24000,
                "error": STATE["error"],
            })
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            req = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except Exception:
            req = {}

        if self.path == "/load":
            try:
                with LOCK:
                    ensure_loaded(req.get("precision"))
                self._send_json(200, {
                    "ok": True,
                    "precision": STATE["precision"],
                    "load_time_s": STATE["load_time_s"],
                    "rss_mb": rss_mb(),
                })
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == "/precision":
            prec = req.get("precision", "8bit")
            if prec not in PRECISION_MAP:
                self._send_json(400, {"error": f"Unknown precision: {prec}"})
                return
            try:
                with LOCK:
                    ensure_loaded(prec)
                self._send_json(200, {
                    "ok": True,
                    "precision": STATE["precision"],
                    "backend": backend_label(),
                    "load_time_s": STATE["load_time_s"],
                    "rss_mb": rss_mb(),
                })
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == "/unload":
            with LOCK:
                unload_model()
            self._send_json(200, {"ok": True, "rss_mb": rss_mb()})
            return

        if self.path == "/synth_stream":
            self._handle_stream(req)
            return

        if self.path == "/synth":
            self._handle_full(req)
            return

        self._send_json(404, {"error": "not found"})

    def _parse_req(self, req):
        text = (req.get("text") or "").strip()
        lang_in = (req.get("lang") or "zh").lower()
        language = "Japanese" if lang_in in ("ja", "jp", "japanese") else "Chinese"
        max_tokens = max(80, min(600, int(req.get("max_new_tokens") or 360)))
        temperature = float(req.get("temperature") or 0.7)
        top_p = float(req.get("top_p") or 0.85)
        seed = int(req.get("seed") if req.get("seed") is not None else 42)
        prec = req.get("precision") or STATE["precision"]
        interval = float(req.get("streaming_interval") or 0.5)
        interval = max(0.25, min(2.0, interval))
        return text, language, max_tokens, temperature, top_p, seed, prec, interval

    def _handle_full(self, req):
        try:
            text, language, max_tokens, temperature, top_p, seed, prec, _ = self._parse_req(req)
            if not text:
                self._send_json(400, {"error": "请输入要合成的文本"})
                return

            with LOCK:
                model = ensure_loaded(prec)
                t1 = time.perf_counter()
                mx.random.seed(seed)
                np.random.seed(seed)
                results = list(
                    model.generate_custom_voice(
                        text=text,
                        speaker="megumin",
                        language=language,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        top_p=top_p,
                    )
                )
                wav = np.concatenate([np.array(r.audio, dtype=np.float32).reshape(-1) for r in results])
                sr = int(getattr(results[0], "sample_rate", 24000)) if results else 24000
                gen_s = time.perf_counter() - t1

            dur_s = len(wav) / float(sr)
            rtf = gen_s / max(0.01, dur_s)

            buf = io.BytesIO()
            sf.write(buf, wav, sr, format="WAV", subtype="PCM_16")
            raw = buf.getvalue()

            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Gen-Time", f"{gen_s:.2f}")
            self.send_header("X-Audio-Duration", f"{dur_s:.2f}")
            self.send_header("X-RTF", f"{rtf:.3f}")
            self.send_header("X-Sample-Rate", str(sr))
            self.send_header("X-RSS-MB", f"{rss_mb():.1f}")
            self.send_header("X-Backend", f"Apple MLX {STATE['precision']}")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
        except Exception as e:
            traceback.print_exc()
            self._send_json(500, {"error": str(e)})

    def _handle_stream(self, req):
        try:
            text, language, max_tokens, temperature, top_p, seed, prec, interval = self._parse_req(req)
            if not text:
                self._send_json(400, {"error": "请输入要合成的文本"})
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()

            def emit(obj):
                line = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
                self.wfile.write(line)
                self.wfile.flush()

            with LOCK:
                model = ensure_loaded(prec)
                t0 = time.perf_counter()
                mx.random.seed(seed)
                np.random.seed(seed)

                ttfa = None
                total_samples = 0
                sr = 24000
                chunk_idx = 0

                for r in model.generate_custom_voice(
                    text=text,
                    speaker="megumin",
                    language=language,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    top_p=top_p,
                    stream=True,
                    streaming_interval=interval,
                ):
                    audio_f32 = np.array(r.audio, dtype=np.float32).reshape(-1)
                    if audio_f32.size == 0:
                        continue
                    sr = int(getattr(r, "sample_rate", 24000))
                    now = time.perf_counter() - t0
                    if ttfa is None:
                        ttfa = now
                    pcm16 = np.clip(audio_f32, -1.0, 1.0)
                    pcm16 = (pcm16 * 32767.0).astype("<i2")
                    b64 = base64.b64encode(pcm16.tobytes()).decode("ascii")
                    total_samples += audio_f32.size
                    chunk_idx += 1
                    emit({
                        "type": "chunk",
                        "index": chunk_idx,
                        "sr": sr,
                        "samples": int(audio_f32.size),
                        "elapsed_s": round(now, 3),
                        "ttfa_s": round(ttfa, 3),
                        "pcm16_b64": b64,
                    })

                gen_s = time.perf_counter() - t0
                dur_s = total_samples / float(sr)
                rtf = gen_s / max(0.01, dur_s)
                emit({
                    "type": "done",
                    "sr": sr,
                    "chunks": chunk_idx,
                    "ttfa_s": round(ttfa or gen_s, 3),
                    "gen_time_s": round(gen_s, 2),
                    "duration_s": round(dur_s, 2),
                    "rtf": round(rtf, 3),
                    "rss_mb": rss_mb(),
                    "backend": backend_label(),
                })
        except BrokenPipeError:
            pass
        except Exception as e:
            traceback.print_exc()
            try:
                err_line = (json.dumps({"type": "error", "error": str(e)}, ensure_ascii=False) + "\n").encode("utf-8")
                self.wfile.write(err_line)
                self.wfile.flush()
            except Exception:
                pass


if __name__ == "__main__":
    if os.environ.get("PRELOAD", "1") == "1":
        with LOCK:
            ensure_loaded(STATE["precision"], warmup=True)
    print(f"[LocalQwenMLX] Listening on http://127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
