import http.client
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SAMPLES_DIR = "/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Samples_Local_8bit"
ROOT = "/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live_Playground"
WEB_PORT = int(os.environ.get("PLAYGROUND_PORT", "8766"))
QWEN_PORT = 18761

WORKERS = {}


def get_hw_info():
    try:
        cpu = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        mem = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
        return {"cpu": cpu, "mem_gb": round(mem / (1024 ** 3))}
    except Exception:
        return {"cpu": "Apple Silicon", "mem_gb": 24}


HW_INFO = get_hw_info()


def start_workers():
    qwen_py = os.path.join(ROOT, ".venv_qwen", "bin", "python")
    log_dir = os.path.join(ROOT, "logs")
    os.makedirs(log_dir, exist_ok=True)

    env_q = os.environ.copy()
    env_q["QWEN_PORT"] = str(QWEN_PORT)
    env_q["QWEN_PRECISION"] = os.environ.get("QWEN_PRECISION", "8bit")
    env_q["PRELOAD"] = os.environ.get("PRELOAD_QWEN", "1")
    WORKERS["qwen"] = subprocess.Popen(
        [qwen_py, "-u", os.path.join(ROOT, "worker_qwen.py")],
        cwd=ROOT,
        env=env_q,
        stdout=open(os.path.join(log_dir, "worker_qwen.log"), "w"),
        stderr=subprocess.STDOUT,
    )
    print(f"[Gateway] Spawned worker_qwen (pid={WORKERS['qwen'].pid}, :{QWEN_PORT})", flush=True)


def stop_workers(*_args):
    for _, proc in list(WORKERS.items()):
        if proc and proc.poll() is None:
            proc.terminate()
    time.sleep(0.5)
    for _, proc in list(WORKERS.items()):
        if proc and proc.poll() is None:
            proc.kill()
    sys.exit(0)


def fetch_health(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2.5) as r:
            d = json.loads(r.read().decode("utf-8"))
            d["reachable"] = True
            return d
    except Exception as e:
        return {"reachable": False, "loaded": False, "loading": False, "error": str(e)}


class GatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[Gateway] {fmt % args}", flush=True)

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(ROOT, "index.html"), "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path == "/samples":
            self.send_response(302)
            self.send_header("Location", "/samples/")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return
        if self.path.startswith("/samples/"):
            rel = self.path[len("/samples"):].lstrip("/") or "index.html"
            rel = os.path.basename(rel)
            fpath = os.path.join(SAMPLES_DIR, rel)
            if os.path.isfile(fpath):
                ctype = "audio/wav" if rel.endswith(".wav") else ("application/json; charset=utf-8" if rel.endswith(".json") else "text/html; charset=utf-8")
                with open(fpath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)
                return
            self._send_json(404, {"error": "sample not found"})
            return
        if self.path == "/api/status":
            self._send_json(200, {
                "hardware": HW_INFO,
                "qwen": fetch_health(QWEN_PORT),
            })
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else b"{}"

        if self.path == "/api/qwen/precision":
            req = urllib.request.Request(
                f"http://127.0.0.1:{QWEN_PORT}/precision",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    raw = r.read()
                    self.send_response(r.status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == "/api/synth/qwen/stream":
            conn = http.client.HTTPConnection("127.0.0.1", QWEN_PORT, timeout=300)
            try:
                conn.request("POST", "/synth_stream", body=body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.getheader("Content-Type", "application/x-ndjson; charset=utf-8"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Connection", "close")
                self.end_headers()
                while True:
                    line = resp.readline()
                    if not line:
                        break
                    self.wfile.write(line)
                    self.wfile.flush()
            except BrokenPipeError:
                pass
            except Exception as e:
                self._send_json(502, {"error": f"stream proxy error: {e}"})
            finally:
                conn.close()
            return

        if self.path in ("/api/engine/qwen/load", "/api/engine/qwen/unload"):
            action = self.path.rsplit("/", 1)[-1]
            req = urllib.request.Request(
                f"http://127.0.0.1:{QWEN_PORT}/{action}",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    raw = r.read()
                    self.send_response(r.status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == "/api/synth/qwen":
            req = urllib.request.Request(
                f"http://127.0.0.1:{QWEN_PORT}/synth",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    raw = r.read()
                    self.send_response(r.status)
                    self.send_header("Content-Type", r.headers.get("Content-Type", "audio/wav"))
                    for hk in ("X-Gen-Time", "X-Audio-Duration", "X-RTF", "X-Sample-Rate", "X-RSS-MB", "X-Backend"):
                        hv = r.headers.get(hk)
                        if hv is not None:
                            self.send_header(hk, hv)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
            except urllib.error.HTTPError as e:
                raw = e.read()
                self.send_response(e.code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)
            except Exception as e:
                self._send_json(502, {"error": f"qwen worker unavailable: {e}"})
            return

        self._send_json(404, {"error": "not found"})


if __name__ == "__main__":
    signal.signal(signal.SIGINT, stop_workers)
    signal.signal(signal.SIGTERM, stop_workers)
    start_workers()
    print(f"[Gateway] Megumin Qwen3-TTS Local Playground running at http://127.0.0.1:{WEB_PORT}/", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", WEB_PORT), GatewayHandler).serve_forever()
    finally:
        stop_workers()
