"""SBV2 gateway, native-rate audio and style contracts, with isolated loopback peers."""
import http.client
import importlib
import io
import json
import os
import pathlib
import queue
import socket
import sys
import tempfile
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

TESTS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

import server
from test_task5_streaming_and_zero_desync import JSC_AUDIO_PREAMBLE, _js_lit, _run_jsc


class Gateway(server.StudioHandler):
    def log_message(self, *args):
        pass


class Worker(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def respond(self, value, status=200):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        if isinstance(value, bytes):
            self.send_header("Content-Type", "audio/wav")
            self.send_header("X-Sample-Rate", str(self.server.sr))
            self.send_header("X-Backend", self.server.model)
            if self.server.sr == 44100:
                self.send_header("X-SBV2-Style", "Angry_Fierce")
                self.send_header("X-SBV2-Style-Weight", "1.0")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.probes += 1
        self.respond({"model": self.server.model, "variant": "e100", "sr": self.server.sr,
                      "loaded": self.server.mode != "loading", "ok": True})
        if self.server.mode == "idle-expiry":
            self.close_connection = True

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.posts.append((self.path, data, self.client_address))
        sr = self.server.sr
        mode = self.server.mode
        if mode == "loading":
            self.respond({"error": "warming"}, 503)
            return
        if self.path == "/synth":
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setparams((1, 2, sr, 0, "NONE", ""))
                wav.writeframes(b"\x00\x00" * 512)
            self.respond(buf.getvalue())
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        if sr == 44100:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()

        def emit(event):
            raw = json.dumps(event).encode() + b"\n"
            if sr == 44100:
                raw = b"%X\r\n" % len(raw) + raw + b"\r\n"
            self.wfile.write(raw)
            self.wfile.flush()

        if mode == "error":
            emit({"type": "error", "error": "failed before audio"})
        else:
            emit({"type": "chunk", "index": 1, "samples": 1, "sr": sr, "pcm16_b64": "AAA="})
            if mode == "paused":
                self.connection.settimeout(2)
                try:
                    if not self.connection.recv(1):
                        self.server.aborted.set()
                except ConnectionResetError:
                    self.server.aborted.set()
                self.close_connection = True
                return
            if mode == "cut":
                self.close_connection = True
                return
            emit({"type": "done", "chunks": 1, "sr": sr})
        if sr == 44100:
            self.wfile.write(b"0\r\n\r\n")


class Routes(unittest.TestCase):
    def launch(self, handler, sr=None):
        service = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        service.sr = sr
        service.model = "megumin_jp" if sr == 44100 else "mlx"
        service.posts = []
        service.probes = 0
        service.mode = "ok"
        service.aborted = threading.Event()
        thread = threading.Thread(target=service.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(service.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(service.shutdown)
        return service

    def setUp(self):
        self.sbv = self.launch(Worker, 44100)
        self.qwen = self.launch(Worker, 24000)
        self.gateway = self.launch(Gateway)
        self.gateway.realtime_hub = SimpleNamespace(
            validate_tts_lease=lambda client_id, lease_epoch: (str(lease_epoch) == "7", None))
        pool = server._LocalKeepAlivePool()
        self.enterContext(mock.patch.object(server, "_LOCAL_QWEN_POOL", pool))
        self.enterContext(mock.patch.object(server, "_QWEN_HEALTH_CACHE", {}))
        self.enterContext(mock.patch.dict(server.WORKER_STATE, port=self.qwen.server_port))
        self.enterContext(mock.patch.dict(server.SBV2_STATE, port=self.sbv.server_port))
        self.addCleanup(pool.close_all)

    def request(self, lang="ja", stream=False, **kwargs):
        conn = http.client.HTTPConnection(*self.gateway.server_address, timeout=3)
        try:
            path = "/api/synth/qwen" + ("/stream" if stream else "")
            payload = {"text": "我が名はめぐみん！", "lang": lang, **kwargs}
            conn.request("POST", path, json.dumps(payload).encode(), {"Content-Type": "application/json"})
            resp = conn.getresponse()
            return resp.status, resp.headers, resp.read()
        finally:
            conn.close()

    def test_japanese_both_routes_reuse_connection_and_strip_lease(self):
        for lang in ("ja", "jp", "Japanese"):
            for stream in (True, False):
                style = dict(emotion="angry", flavor="fierce", intensity="high")
                status, headers, data = self.request(lang, stream, client_id="pet", lease_epoch=7, **style)
                self.assertEqual(status, 200)
                path, body, _ = self.sbv.posts[-1]
                self.assertEqual(path, "/synth_stream" if stream else "/synth")
                self.assertFalse({"client_id", "lease_epoch"} & body.keys())
                self.assertEqual({k: body[k] for k in style}, style)
                if stream:
                    events = list(map(json.loads, data.splitlines()))
                    self.assertEqual([x["type"] for x in events], ["chunk", "done"])
                    self.assertEqual(events[0]["sr"], 44100)
                else:
                    self.assertEqual(headers["X-SBV2-Style"], "Angry_Fierce")
                    self.assertEqual(headers["X-SBV2-Style-Weight"], "1.0")
                    self.assertIn("X-SBV2-Style", headers["Access-Control-Expose-Headers"])
                    with wave.open(io.BytesIO(data)) as wav:
                        self.assertEqual(wav.getframerate(), 44100)
        self.assertEqual(len({item[2] for item in self.sbv.posts}), 1)
        self.assertEqual(self.sbv.probes, 1)
        self.assertFalse(self.qwen.posts)

    def test_chinese_and_stale_leases_never_probe_sbv2(self):
        for stream in (True, False):
            status, _, data = self.request("ja", stream, client_id="pet", lease_epoch=6)
            self.assertEqual(status, 409)
            self.assertEqual(json.loads(data)["error_code"], "AUDIO_LEASE_STALE")
            for lang in ("zh", "Chinese"):
                self.assertEqual(self.request(lang, stream)[0], 200)
        self.assertEqual(len(self.qwen.posts), 4)
        self.assertFalse(self.sbv.posts)
        self.assertEqual(self.sbv.probes, 0)

    def test_gateway_preserves_japanese_overrides_on_both_routes(self):
        settings = dict(style_weight=1.13, length_scale=1.04, sdp_ratio=0.33,
                        noise_scale=0.61, noise_scale_w=0.79, use_marine=False)
        for stream in (False, True):
            self.assertEqual(self.request(stream=stream, **settings)[0], 200)
            payload = self.sbv.posts[-1][1]
            self.assertEqual({k: payload[k] for k in settings}, settings)
        self.assertFalse(self.qwen.posts)

    def test_warmup_error_unreachable_and_online_recovery(self):
        self.sbv.mode = "loading"
        for stream in (True, False):
            self.assertEqual(self.request(stream=stream)[0], 200)
        self.sbv.mode = "error"
        self.assertEqual(self.request(stream=True)[0], 200)
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            with mock.patch.dict(server.SBV2_STATE, port=unused.getsockname()[1]):
                for stream in (True, False):
                    self.assertEqual(self.request(stream=stream)[0], 200)
        self.assertEqual(len(self.qwen.posts), 5)
        self.sbv.mode = "ok"
        self.assertEqual(self.request()[1]["X-Sample-Rate"], "44100")
        self.assertEqual(len(self.qwen.posts), 5)

    def test_unrelated_listener_never_receives_dialogue(self):
        self.sbv.model = "unrelated"
        self.assertEqual(self.request()[1]["X-Sample-Rate"], "24000")
        self.assertFalse(self.sbv.posts)

    def test_abort_while_waiting_for_next_chunk_and_status_during_inference(self):
        self.sbv.mode = "paused"
        conn = http.client.HTTPConnection(*self.gateway.server_address, timeout=2)
        try:
            conn.request("POST", "/api/synth/qwen/stream", b'{"lang":"ja","text":"demo"}')
            resp = conn.getresponse()
            self.assertEqual(json.loads(resp.readline())["sr"], 44100)
            status = http.client.HTTPConnection(*self.gateway.server_address, timeout=1)
            try:
                status.request("GET", "/api/status")
                meta = json.loads(status.getresponse().read())
                self.assertEqual(meta["studio"], "ok")
                self.assertTrue(meta["sbv2"]["loaded"])
                self.assertEqual(meta["qwen"]["model"], "mlx")
            finally:
                status.close()
            resp.close()
        finally:
            conn.close()
        self.assertTrue(self.sbv.aborted.wait(0.25))
        self.assertFalse(self.qwen.posts)

    def test_no_second_voice_after_partial_stream(self):
        self.sbv.mode = "cut"
        status, _, data = self.request(stream=True)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["type"], "chunk")
        self.assertFalse(self.qwen.posts)

    def test_recovery_after_entire_prefetch_pool_expires(self):
        self.sbv.mode = "idle-expiry"
        for _ in range(4):
            conn = http.client.HTTPConnection(*self.sbv.server_address, timeout=1)
            conn.request("GET", "/health")
            with conn.getresponse() as health:
                self.assertEqual(json.loads(health.read())["sr"], 44100)
            conn._sbv2_verified = True
            self.assertEqual(conn.sock.recv(1, socket.MSG_PEEK), b"")
            server._LOCAL_QWEN_POOL._checkin(*self.sbv.server_address, conn)
        self.sbv.mode = "ok"
        status, _, data = self.request(stream=True)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data.splitlines()[0])["sr"], 44100)
        self.assertEqual(len(self.sbv.posts), 1)
        self.assertFalse(self.qwen.posts)


class Startup(unittest.TestCase):
    def test_external_not_terminated_owned_one_preloaded_and_stopped_once(self):
        state = {"port": None, "spawned_by_us": False, "proc": None, "log_fp": None}
        with (tempfile.TemporaryDirectory() as td,
              mock.patch.object(server, "STUDIO_DIR", td),
              mock.patch.object(server, "SBV2_STATE", state),
              mock.patch.object(server, "WORKER_STATE", {"port": 18761, "spawned_by_us": False}),
              mock.patch.object(server, "fetch_sbv2_health") as health,
              mock.patch.object(server.subprocess, "Popen") as launch,
              mock.patch.dict(os.environ, SBV2_MODEL_VARIANT="e40", LLM_ENV_FILE="private")):
            health.return_value = {"reachable": True, "variant": "e100"}
            server.ensure_sbv2_worker(18762)
            server.stop_spawned_worker()
            launch.assert_not_called()
            health.return_value = {"reachable": False}
            with mock.patch.object(os, "access", return_value=True), mock.patch.object(os.path, "isfile", return_value=True):
                server.ensure_sbv2_worker(18762)
            env = launch.call_args.kwargs["env"]
            self.assertFalse(set(server._WORKER_STRIPPED_ENV_KEYS) & env.keys())
            self.assertEqual((env["PRELOAD"], env["SBV2_MODEL_VARIANT"]), ("1", "e40"))
            launch.return_value.poll.return_value = None
            server.stop_spawned_worker()
            server.stop_spawned_worker()
            launch.return_value.terminate.assert_called_once()
            launch.return_value.kill.assert_not_called()


class WorkerRequests(unittest.TestCase):
    """Exercise the production HTTP parser and response path without loading Metal."""

    def setUp(self):
        worker = importlib.import_module("worker_sbv2_jp")
        self.jobs = []

        def submit(path, job):
            self.jobs.append((path, job))
            output = queue.SimpleQueue()
            output.put(b"\x01\x00" * 512)
            output.put(None)
            return output, threading.Event()

        self.enterContext(mock.patch.object(worker, "rss_mb", return_value=0))
        self.service = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), worker.Handler))
        self.service.worker = SimpleNamespace(state=dict(loading=False, error=None), submit=submit)
        thread = threading.Thread(target=self.service.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.service.shutdown)
        self.conn = http.client.HTTPConnection(*self.service.server_address, timeout=3)
        self.addCleanup(self.conn.close)

    def post(self, path, **fields):
        req = dict(text="今日こそ、あの山の向こうまで届く爆裂魔法をお見せします！帰りのおんぶは……お願いしますよ。")
        req.update(fields)
        self.conn.request("POST", path, json.dumps(req).encode(), {"Content-Type": "application/json"})
        with self.conn.getresponse() as resp:
            data = resp.read()
            if resp.status != 200:
                self.assertEqual(json.loads(data), {"error": "invalid synthesis request"})
            elif path == "/synth":
                with wave.open(io.BytesIO(data)) as wav:
                    self.assertEqual(wav.getparams()[:4], (1, 2, 44100, 512))
            else:
                chunk, done = map(json.loads, data.splitlines())
                self.assertEqual((chunk["sr"], chunk["samples"], done["type"]), (44100, 512, "done"))
            return resp.status, resp.headers

    def test_stream_and_wav_enqueue_identical_jobs_except_delivery_mode(self):
        params = dict(length_scale=1.07, sdp_ratio=0.45, noise_scale=0.56, noise_scale_w=0.68)
        for path in ("/synth_stream", "/synth"):
            status, headers = self.post(path, emotion="sad", flavor="exhausted", intensity="high",
                                        seed=17, style_weight=1.09, use_marine=True, **params)
            self.assertEqual(status, 200)
            self.assertEqual(headers["X-SBV2-Style-Weight"], "1.09")
            self.assertEqual(self.jobs[-1], (path, dict(
                clauses=["今日こそ、あの山の向こうまで届く爆裂魔法をお見せします！", "帰りのおんぶは……お願いしますよ。"],
                stream=path == "/synth_stream", style="Exhausted", weight=1.09, seed=17,
                use_marine=True, **params)))
        # A tuned request cannot leak overrides to the following legacy request.
        self.assertEqual(self.post("/synth", emotion="sad", flavor="exhausted")[0], 200)
        job = self.jobs[-1][1]
        self.assertIsNone(job["use_marine"])
        self.assertEqual((job["style"], job["weight"], job["seed"]), ("Exhausted", 1.05, 42))
        defaults = importlib.import_module("worker_sbv2_jp").PROSODY["Exhausted"]
        self.assertEqual({k: job[k] for k in defaults}, defaults)

    def test_invalid_requests_never_enter_inference(self):
        for path in ("/synth_stream", "/synth"):
            for fields in (dict(text="…… ～〜~...！？\n「」"), dict(text="あ" * 1001),
                           dict(text=None), dict(use_marine=1), dict(style_weight=False),
                           dict(noise_scale_w=1.51), dict(length_scale="1.1"), dict(sdp_ratio=-0.1),
                           dict(noise_scale=float("nan"))):
                with self.subTest(path=path, fields=fields):
                    self.assertEqual(self.post(path, **fields)[0], 400)
        self.assertEqual(self.jobs, [])

    def test_override_limits_and_types(self):
        build = importlib.import_module("worker_sbv2_jp").synthesis_job
        for name, low, high in (("length_scale", 0.75, 1.4), ("sdp_ratio", 0, 1),
                                ("noise_scale", 0, 1.2), ("noise_scale_w", 0, 1.5),
                                ("style_weight", 0, 1.5)):
            for value in (low, high):
                job = build({"text": "あ", name: value}, stream=False)
                self.assertEqual(job["weight" if name == "style_weight" else name], value)
            for value in (low - 0.001, high + 0.001, False, True, None, "1", [], {},
                          float("nan"), float("inf"), -float("inf")):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    build({"text": "あ", name: value}, stream=True)
        for value in ("true", 1, 0, None, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build(dict(text="あ", use_marine=value), stream=False)
        job = build(dict(text="あ", use_marine=False, seed=-1), stream=False)
        self.assertIs(job["use_marine"], False)
        self.assertEqual(job["seed"], (1 << 63) - 1)


class Audio(unittest.TestCase):
    def test_all_thirteen_styles(self):
        worker = importlib.import_module("worker_sbv2_jp")
        cases = [
            ("neutral", "default", "Neutral"), ("neutral", "serious", "Serious"),
            ("happy", "default", "Happy"), ("proud", "default", "Proud"),
            ("angry", "default", "Angry"), ("angry", "sulk", "Angry_Sulk"),
            ("angry", "fierce", "Angry_Fierce"), ("sad", "default", "Sad"),
            ("sad", "exhausted", "Exhausted"), ("shy", "default", "Shy"),
            ("surprised", "default", "Surprised"), ("excited", "default", "Excited"),
            ("happy", "gentle", "Gentle"),
        ]
        self.assertEqual(worker.STYLES, tuple(expected for _, _, expected in cases))
        self.assertEqual(set(worker.STYLES), set(worker.PROSODY))
        self.assertEqual(set(worker.STYLES), set(worker.WEIGHTS))
        cases += [
            ("neutral", "chant", "Excited"), ("neutral", "smug", "Proud"),
            ("neutral", "bluff", "Proud"), ("neutral", "wry", "Gentle"),
            ("neutral", "doubt", "Serious"), ("neutral", "puzzle", "Surprised"),
            ("neutral", "flustered", "Shy"),
        ]
        for emotion, flavor, expected in cases:
            weights = []
            for level in ("low", "mid", "high"):
                style, weight = worker.resolve_style(emotion, flavor, level)
                self.assertEqual(style, expected)
                weights.append(weight)
            self.assertEqual(weights, sorted(weights))
            self.assertLessEqual(weights[-1], 1.22)
            params = worker.PROSODY[expected]
            self.assertEqual(set(params), {"length_scale", "sdp_ratio", "noise_scale", "noise_scale_w"})
            for key, value in params.items():
                low, high = worker.TUNING_LIMITS[key]
                self.assertTrue(low <= value <= high)
            if expected != "Neutral":
                self.assertLess(weights[0], weights[-1])
            else:
                self.assertEqual(weights, [1.0] * 3)

    def test_stream_clause_boundaries(self):
        split = importlib.import_module("worker_sbv2_jp").split_clauses
        short = "何ですか？はい！"
        self.assertEqual(split(short), [short])
        long = "我が名はめぐみん！紅魔族随一の天才魔法使いにして、最高の爆裂魔法をお見せしましょう！"
        self.assertEqual(split(long), ["我が名はめぐみん！", "紅魔族随一の天才魔法使いにして、最高の爆裂魔法をお見せしましょう！"])
        for text in ("……分かりました、今日はもう少しだけ、あなたの隣で静かに待っていますね。",
                     "カズマ、帰りのおんぶは……お願いします、約束してくれましたよね～",
                     "まさか…そんな...本当に、そうだったんですか？"):
            self.assertEqual(split(text), [text])
        clauses = ["「どういうことですか！？」", "それは大変ですね。", "帰りましょう\n", "また明日会いましょう!"]
        self.assertEqual(split("".join(clauses)), clauses)
        for text in ("えっ！どういうことですか？", "もう無理ですよ。はい！"):
            self.assertEqual(split(text), [text])
        self.assertEqual(split("あいうえお！かきくけこ？"), ["あいうえお！", "かきくけこ？"])
        self.assertEqual(split("……！\n？～"), [])

    def test_soft_comma_fallback_and_hard_limit(self):
        split = importlib.import_module("worker_sbv2_jp").split_clauses
        first = "あ" * 9 + "、" + "い" * 22 + "、"
        last = "う" * 32
        self.assertEqual(split(first + last), [first + last])
        self.assertEqual(split(first + last + "え"), [first, last + "え"])
        self.assertEqual(split(first + last + "え。"), [first + last + "え。"])
        self.assertEqual(split("あ" * 100), ["あ" * 100])
        for text in ("あ" * 101, "あ" * 50 + "……" + "い" * 50, "う、" * 500, "あ" * 1000):
            parts = split(text)
            self.assertEqual("".join(parts), text)
            self.assertTrue(all(6 <= len(p) <= 100 for p in parts))
            self.assertFalse(any(p.endswith("…") or p.startswith("…") for p in parts))

    def test_rate_payload_and_native_style_dsp(self):
        script = JSC_AUDIO_PREAMBLE + r"""
import { MeguminTTSAudioBus, encodeWavBufferFromInt16, computeSpliceRampSamples } from __BUS__;
import { MeguminLipSyncEngine } from __LIP__;
import { buildBilingualTtsPayload } from __CTRL__;
import { processFullWavDynamics, AudioDynamicsSession } from __AD__;
function check(ok, label) { if (!ok) throw new Error(label); }
const style = { emotion: 'angry', flavor: 'fierce', intensity: 'high', dynamicAudioEnabled: true };
const text = '爆裂魔法！';
const ja = buildBilingualTtsPayload({}, { text, lang: 'ja' }, style);
const zh = buildBilingualTtsPayload({}, { text, lang: 'zh' }, style);
check(ja.flavor === 'fierce' && ja.emotion === 'angry' && ja.intensity === 'high', 'dialogue style');
check(!('flavor' in zh) && !('emotion' in zh) && !('intensity' in zh), 'Chinese wire changed');
const ctx = new InstrumentedAudioContext({ sampleRate: 48000 });
const lip = new MeguminLipSyncEngine();
await lip.init(ctx);
const bus = new MeguminTTSAudioBus({ lipSyncEngine: lip, dynamicAudioEnabled: true });
bus.audioCtx = ctx;
bus.ensureAudioReady = async () => ({ audioCtx: ctx });
const pcm = makeSineInt16(4410, 44100, 440, 8000);
const data = encodeWavBufferFromInt16([pcm], 44100);
const requests = [];
globalThis.fetch = async (url, opts) => {
  requests.push(JSON.parse(opts.body));
  return url.endsWith('/stream') ? makeNdjsonResponse([
    ...[1, 2].map(index => ({ msg: { type: 'chunk', index, sr: 44100, samples: pcm.length, pcm16_b64: int16ToB64(pcm) }})),
    { msg: { type: 'done', sr: 44100, chunks: 2, duration_s: 0.2 } },
  ]) : { ok: true, headers: { get: () => null }, arrayBuffer: async () => data };
};
const opts = { ...style, isDialogue: true, enableTimeStretch: true, skipReplayWav: true };
const out = await bus.speakStream({ text, lang: 'jp' }, opts);
check(out.sr === 44100 && out.duration_s === 0.2, 'stream duration');
const [first, second] = ctx.startedSources;
check(ctx.startedSources.length === 2 && first.buffer.sampleRate === 44100, 'native source count/rate');
check(Math.abs(first.startedAt - ctx.currentTime - 0.024) < 1e-6, 'JP initial lead');
check(Math.abs(second.startedAt - first.startedAt - 0.1) < 1e-7, 'gap at splice');
check(first.outputs[0] === lip.getVoiceSourceBus(), 'lip source');
const pref = await bus.synthesizeWav(ja, { ...opts, preferBinaryWav: true });
check(pref.meta.sr === 44100 && pref.audioBuffer.sampleRate === 44100, 'WAV source rate');
check(pref.audioBuffer.duration === 0.1 && pref.dynamicsTelemetry.speedRate === 1, 'WAV speed');
check(pref.dynamicsEqProfile.bypassed && pref.dynamicsProfile.emotionOffsetDb === 0, 'double EQ/gain');
bus.stop({ resetEngine: true });
await bus.speakFull({ lang: 'Japanese', text }, style);
check(requests.length === 3 && requests.every(p =>
  p.emotion === 'angry' && p.flavor === 'fierce' && p.intensity === 'high'), 'wire metadata');
const session = new AudioDynamicsSession({ ...style, sampleRate: 44100 });
session.setDynamicAudioEnabled(true);
check(session.getEffectiveSpeedRate() === 1 && session.getEffectiveEqProfile().bypassed, 'live toggle');
check(computeSpliceRampSamples(24000) === 48 && computeSpliceRampSamples(44100) === 88, 'HTML5 ramp');
const legacy = processFullWavDynamics(pcm, { ...style, sampleRate: 24000 });
check(legacy.profile.emotionOffsetDb > 0 && legacy.telemetry.speedRate > 1, '24k DSP changed');
// A fast SBV2 worker can get >30 s ahead of the device clock in long direct dubbing.
const longChunk = int16ToB64(makeSineInt16(44100, 44100, 240, 8000));
const before = ctx.startedSources.length;
globalThis.fetch = async () => makeNdjsonResponse([
  ...Array.from({ length: 32 }, (_, i) => ({
    onBeforeEmit: () => { ctx.currentTime += 0.001; },
    msg: { type: 'chunk', index: i + 1, sr: 44100, samples: 44100, pcm16_b64: longChunk },
  })),
  { msg: { type: 'done', sr: 44100, chunks: 32, duration_s: 32 } },
]);
await bus.speakStream(ja, { skipReplayWav: true });
const scheduled = ctx.startedSources.slice(before);
check(scheduled.length === 32, 'long source count');
for (let i = 1; i < scheduled.length; i++) {
  check(Math.abs(scheduled[i].startedAt - scheduled[i - 1].startedAt - 1) < 1e-6,
        'overlap at long block ' + i);
}
bus.stop({ resetEngine: true });
print('SBV2_NATIVE_OK');
"""
        outcome = _run_jsc(script, {"__BUS__": _js_lit("tts-audio-bus.js"),
                                    "__LIP__": _js_lit("lipsync-engine.js"),
                                    "__CTRL__": _js_lit("dialogue-controller.js"),
                                    "__AD__": _js_lit("audio-dynamics.js")})
        self.assertIn("SBV2_NATIVE_OK", outcome.stdout)


if __name__ == "__main__":
    unittest.main()
