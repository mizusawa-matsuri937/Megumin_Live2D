"""WP-4 test suite for Step 2: L3 video audio caption assist & episode beats memory.

All tests run with isolated temporary databases, fake/in-memory workers, and zero
touching of formal SQLite files or live ports. Static imports remain 100% stdlib +
whitelisted core modules to satisfy repo-wide AST whitelist checks.
"""
from __future__ import annotations

import array
import ast
import base64
import importlib
import json
import math
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest import mock

STUDIO_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = STUDIO_DIR.parent
TESTS_DIR = Path(__file__).resolve().parent
if str(STUDIO_DIR) not in sys.path:
    sys.path.insert(0, str(STUDIO_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import server
from suite_activity_memory import ActivityMemoryTests as _ActivityFixture
from suite_l3_play import sequence
from suite_task13_perf_token_and_l4_voice import _invoke_json

worker_asr = importlib.import_module("worker_video_asr")
activity_memory = importlib.import_module("activity_memory")
agent_brain = importlib.import_module("agent_brain")
_studio_fixture = _ActivityFixture.studio
del _ActivityFixture


def _make_pcm16_bytes(samples: list[float]) -> bytes:
    arr = array.array(
        "h",
        (max(-32768, min(32767, int(round(s * 32767.0)))) for s in samples),
    )
    if sys.byteorder != "little":
        arr.byteswap()
    return arr.tobytes()


def _make_speech_like_pcm16(duration_s: float = 1.6, sr: int = 16000) -> bytes:
    """Synthetic speech-like modulated multi-harmonic wave (passes RMS/ZCR/modulation gate)."""
    n = int(duration_s * sr)
    samples = []
    for i in range(n):
        t = i / sr
        # Syllable envelope (~4 Hz modulation with pauses)
        syllable = max(0.0, math.sin(2.0 * math.pi * 3.5 * t)) ** 1.5
        # Formant-like harmonics (~220Hz + 680Hz + 1450Hz)
        carrier = (
            0.45 * math.sin(2.0 * math.pi * 220.0 * t)
            + 0.30 * math.sin(2.0 * math.pi * 680.0 * t)
            + 0.15 * math.sin(2.0 * math.pi * 1450.0 * t)
        )
        samples.append(0.35 * syllable * carrier)
    return _make_pcm16_bytes(samples)


def _make_constant_tone_pcm16(duration_s: float = 1.5, sr: int = 16000, freq: float = 440.0) -> bytes:
    n = int(duration_s * sr)
    return _make_pcm16_bytes([0.25 * math.sin(2.0 * math.pi * freq * i / sr) for i in range(n)])


def _make_silence_pcm16(duration_s: float = 1.5, sr: int = 16000) -> bytes:
    return b"\x00\x00" * int(duration_s * sr)


def _send_raw_asr_http(worker, raw_request: bytes) -> tuple[int, dict, dict]:
    """Invoke worker_video_asr.Handler in memory over socketpair (no TCP bind required)."""
    srv_sock, cli_sock = socket.socketpair()
    fake_server = type("FakeServer", (), {"worker": worker, "server_name": "127.0.0.1", "server_port": 18763})()

    def _serve():
        try:
            worker_asr.Handler(srv_sock, ("127.0.0.1", 55555), fake_server)
        finally:
            try:
                srv_sock.close()
            except OSError:
                pass

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    try:
        cli_sock.sendall(raw_request)
        try:
            cli_sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        chunks = []
        cli_sock.settimeout(5.0)
        while True:
            data = cli_sock.recv(65536)
            if not data:
                break
            chunks.append(data)
    finally:
        cli_sock.close()
        t.join(timeout=5.0)

    raw = b"".join(chunks)
    head_bytes, _, body_bytes = raw.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1", errors="replace").split("\r\n")
    status_code = int(head_lines[0].split(" ", 2)[1])
    headers = {}
    for line in head_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    body = json.loads(body_bytes.decode("utf-8")) if body_bytes.strip() else {}
    return status_code, headers, body


class _FakeSenseVoiceModel:
    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def generate(self, audio, *, language="auto", use_itn=True, **kwargs):
        self.calls.append({"len": len(audio), "language": language, "use_itn": use_itn})
        return self.responder(audio, language)


class _FakeWhisperModel:
    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def generate(self, audio, **kwargs):
        self.calls.append(dict(kwargs))
        return self.responder(audio, kwargs)


class _FakeSileroVAD:
    def __init__(self, timestamps):
        self.timestamps = timestamps
        self.calls = 0

    def get_speech_timestamps(self, audio, **kwargs):
        self.calls += 1
        if callable(self.timestamps):
            return self.timestamps(audio, kwargs)
        return list(self.timestamps)


class TestWorkerVideoASR(unittest.TestCase):
    def test_http_security_host_chunked_body_cap_and_content_type(self):
        worker = worker_asr.ASRWorker(
            model_name="fake-sensevoice",
            vad_model_name="off",
            preload=False,
            idle_unload_s=0.0,
            stt_loader=lambda _: _FakeSenseVoiceModel(
                lambda _a, _l: {"text": "莉娜快躲开！", "language": "zh", "segments": [{"event": "Speech"}]}
            ),
        )
        self.addCleanup(worker.shutdown)

        # 1. Valid /health on loopback Host
        st, _, body = _send_raw_asr_http(worker, b"GET /health HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n\r\n")
        self.assertEqual(st, 200)
        self.assertEqual(body["service"], "video_asr")
        self.assertFalse(body["loaded"])

        # 2. Non-loopback Host rejected with 403
        st, _, _ = _send_raw_asr_http(worker, b"GET /health HTTP/1.1\r\nHost: evil.example:18763\r\n\r\n")
        self.assertEqual(st, 403)

        # 3. Transfer-Encoding: chunked rejected with 413
        req_chunked = (
            b"POST /transcribe HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n"
            b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n"
        )
        st, _, _ = _send_raw_asr_http(worker, req_chunked)
        self.assertEqual(st, 413)

        # 4. Content-Length > 512 KiB rejected with 413
        req_big = (
            f"POST /transcribe HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n"
            f"Content-Type: application/json\r\nContent-Length: {worker_asr.MAX_BODY_BYTES + 1}\r\n\r\n"
        ).encode("ascii")
        st, _, _ = _send_raw_asr_http(worker, req_big)
        self.assertEqual(st, 413)

        # 5. Unsupported Content-Type rejected with 415
        req_ct = (
            b"POST /transcribe HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n"
            b"Content-Type: text/plain\r\nContent-Length: 4\r\n\r\ntest"
        )
        st, _, _ = _send_raw_asr_http(worker, req_ct)
        self.assertEqual(st, 415)

        # 6. Invalid base64 / odd PCM rejected with 400
        bad_payload = json.dumps({"pcm16_b64": base64.b64encode(b"\x01\x02\x03").decode()}).encode()
        req_bad = (
            f"POST /transcribe HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(bad_payload)}\r\n\r\n"
        ).encode("ascii") + bad_payload
        st, _, _ = _send_raw_asr_http(worker, req_bad)
        self.assertEqual(st, 400)

        # 7. Valid JSON transcribe succeeds and lazy-loads model
        pcm = _make_speech_like_pcm16(1.6)
        ok_payload = json.dumps({"pcm16_b64": base64.b64encode(pcm).decode(), "sample_rate": 16000}).encode()
        req_ok = (
            f"POST /transcribe HTTP/1.1\r\nHost: 127.0.0.1:18763\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(ok_payload)}\r\n\r\n"
        ).encode("ascii") + ok_payload
        st, _, body = _send_raw_asr_http(worker, req_ok)
        self.assertEqual(st, 200)
        self.assertTrue(body["ok"])
        self.assertTrue(body["speech"])
        self.assertEqual(body["text"], "莉娜快躲开！")

        # 8. Raw audio/pcm upload also succeeds
        req_raw = (
            f"POST /transcribe?sample_rate=16000&language=auto HTTP/1.1\r\nHost: localhost:18763\r\n"
            f"Content-Type: audio/pcm\r\nContent-Length: {len(pcm)}\r\n\r\n"
        ).encode("ascii") + pcm
        st, _, body = _send_raw_asr_http(worker, req_raw)
        self.assertEqual(st, 200)
        self.assertEqual(body["text"], "莉娜快躲开！")

    def test_anti_bgm_hallucination_three_layers(self):
        # Layer 1a: Silence skips without even loading STT
        loads = {"count": 0}

        def _counting_loader(_):
            loads["count"] += 1
            return _FakeSenseVoiceModel(
                lambda _a, _l: {"text": "不该调用", "language": "zh", "segments": [{"event": "Speech"}]}
            )

        w_sil = worker_asr.ASRWorker(
            model_name="fake-sensevoice", vad_model_name="off", preload=False, idle_unload_s=0.0,
            stt_loader=_counting_loader,
        )
        self.addCleanup(w_sil.shutdown)
        st, body = w_sil.transcribe_sync(_make_silence_pcm16(1.5))
        self.assertEqual(st, 200)
        self.assertFalse(body["speech"])
        self.assertEqual(body["dropped_reason"], "silence")
        self.assertEqual(loads["count"], 0)

        # Layer 1b: Constant unmodulated tone rejected by energy gate
        st, body = w_sil.transcribe_sync(_make_constant_tone_pcm16(1.5))
        self.assertEqual(st, 200)
        self.assertFalse(body["speech"])
        self.assertEqual(body["dropped_reason"], "vad_no_speech")
        self.assertEqual(loads["count"], 0)

        # Layer 1c: Neural Silero VAD returning [] skips STT completely
        stt_calls = {"n": 0}

        def _stt_responder(_a, _l):
            stt_calls["n"] += 1
            return {"text": "幻觉台词", "language": "ja", "segments": [{"event": "Speech"}]}

        w_vad = worker_asr.ASRWorker(
            model_name="fake-sensevoice",
            vad_model_name="fake-silero",
            preload=False,
            idle_unload_s=0.0,
            stt_loader=lambda _: _FakeSenseVoiceModel(_stt_responder),
            vad_loader=lambda _: _FakeSileroVAD([]),
        )
        self.addCleanup(w_vad.shutdown)
        st, body = w_vad.transcribe_sync(_make_speech_like_pcm16(1.6))
        self.assertEqual(st, 200)
        self.assertFalse(body["speech"])
        self.assertEqual(body["dropped_reason"], "vad_no_speech")
        self.assertEqual(stt_calls["n"], 0)

        # Layer 2: Whisper anti-hallucination parameters enforced & low-confidence dropped
        wh_model = _FakeWhisperModel(
            lambda _a, _kw: {
                "text": "何か幻覚",
                "language": "ja",
                "segments": [{"no_speech_prob": 0.85, "avg_logprob": -1.3, "compression_ratio": 1.1}],
            }
        )
        w_wh = worker_asr.ASRWorker(
            model_name="mlx-community/whisper-large-v3-turbo",
            vad_model_name="off",
            preload=False,
            idle_unload_s=0.0,
            stt_loader=lambda _: wh_model,
        )
        self.addCleanup(w_wh.shutdown)
        st, body = w_wh.transcribe_sync(_make_speech_like_pcm16(1.6))
        self.assertEqual(st, 200)
        self.assertFalse(body["speech"])
        self.assertEqual(body["dropped_reason"], "no_speech")
        self.assertEqual(len(wh_model.calls), 1)
        self.assertFalse(wh_model.calls[0]["condition_on_previous_text"])
        self.assertEqual(wh_model.calls[0]["temperature"], 0.0)
        self.assertEqual(wh_model.calls[0]["no_speech_threshold"], 0.6)

        # Layer 3: Post-filter drops outro/subtitle-group/repetition/fillers while keeping real dialogue
        for bad in (
            "感谢观看，请不吝点赞订阅！",
            "ご視聴ありがとうございました！チャンネル登録お願いします",
            "Thank you for watching! Please subscribe",
            "Subtitles by Amara.org",
            "啊啊啊啊啊啊",
            "好的好的好的好的",
            "♪♪♪",
            "The.",
            "그.",
        ):
            cleaned, reason = worker_asr.filter_asr_hallucination(bad)
            self.assertEqual(cleaned, "", f"Should drop hallucination: {bad!r}")
            self.assertIsNotNone(reason)

        for good in (
            "莉娜，快躲开魔兽的攻击！",
            "ちょっと待ってください！我が爆裂魔法を！",
            "原来背后主使真的是团长！",
        ):
            cleaned, reason = worker_asr.filter_asr_hallucination(good)
            self.assertEqual(cleaned, good)
            self.assertIsNone(reason)

    def test_idle_auto_unload_and_bounded_latest_only_queue(self):
        cleared = {"mlx": 0}
        fake_mlx = type("FakeMLX", (), {"clear_cache": staticmethod(lambda: cleared.__setitem__("mlx", cleared["mlx"] + 1))})()

        gate = threading.Event()
        entered = threading.Event()
        seq = {"n": 0}

        def _slow_responder(_a, _l):
            seq["n"] += 1
            if seq["n"] == 1:
                entered.set()
                gate.wait(timeout=3.0)
            return {"text": f"第{seq['n']}段有效对白", "language": "zh", "segments": [{"event": "Speech"}]}

        with mock.patch.dict(sys.modules, {"mlx.core": fake_mlx}):
            w = worker_asr.ASRWorker(
                model_name="fake-sensevoice",
                vad_model_name="off",
                preload=False,
                idle_unload_s=0.15,
                max_queue=2,
                stt_loader=lambda _: _FakeSenseVoiceModel(_slow_responder),
            )
            self.addCleanup(w.shutdown)

            pcm = _make_speech_like_pcm16(1.4)
            results = {}

            def _call(idx):
                results[idx] = w.transcribe_sync(pcm)

            t0 = threading.Thread(target=_call, args=(0,), daemon=True)
            t0.start()
            self.assertTrue(entered.wait(timeout=2.0))

            # Enqueue 3 more while #0 is running -> oldest pending (#1) must be superseded when #3 arrives
            threads = []
            for idx in (1, 2, 3):
                th = threading.Thread(target=_call, args=(idx,), daemon=True)
                th.start()
                threads.append(th)
                time.sleep(0.03)

            gate.set()
            t0.join(timeout=3.0)
            for th in threads:
                th.join(timeout=3.0)

            self.assertEqual(results[1][1]["dropped_reason"], "queue_superseded")
            self.assertTrue(results[3][1]["speech"])
            self.assertTrue(w.health()["loaded"])

            # Wait for idle auto-unload (0.15s)
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline and w.health()["loaded"]:
                time.sleep(0.05)
            self.assertFalse(w.health()["loaded"])
            self.assertGreaterEqual(cleared["mlx"], 1)


class TestServerVideoASRHosting(unittest.TestCase):
    def test_server_env_stripping_collision_guard_and_status_exposure(self):
        orig_state = dict(server.VIDEO_ASR_STATE)
        orig_qwen = dict(server.WORKER_STATE)
        orig_sbv2 = dict(server.SBV2_STATE)
        try:
            server.VIDEO_ASR_STATE.update(port=None, proc=None, spawned_by_us=False, log_fp=None)
            server.WORKER_STATE["port"] = 18761
            server.SBV2_STATE["port"] = 18762

            # Port collision with Qwen or SBV2 is rejected
            server.ensure_video_asr_worker(18761, autostart=True)
            self.assertIsNone(server.VIDEO_ASR_STATE["port"])
            server.ensure_video_asr_worker(18762, autostart=True)
            self.assertIsNone(server.VIDEO_ASR_STATE["port"])

            # Spawn strips all 6 LLM API key env vars
            captured_env = {}

            class _DummyProc:
                pid = 424242

                def poll(self):
                    return None

                def terminate(self):
                    self._terminated = True

                def wait(self, timeout=None):
                    return 0

            dummy_proc = _DummyProc()

            def _fake_popen(cmd, *, cwd=None, env=None, stdout=None, stderr=None):
                captured_env.update(env or {})
                return dummy_proc

            secret_env = {k: f"dummy_secret_{i}" for i, k in enumerate(server._WORKER_STRIPPED_ENV_KEYS)}
            with (
                mock.patch.dict(os.environ, secret_env, clear=False),
                mock.patch.object(server, "fetch_video_asr_health", return_value={"reachable": False, "loaded": False, "loading": False}),
                mock.patch.object(os, "access", return_value=True),
                mock.patch.object(os.path, "isfile", return_value=True),
                mock.patch.object(server.subprocess, "Popen", side_effect=_fake_popen),
            ):
                server.ensure_video_asr_worker(18763, autostart=True)

            self.assertEqual(server.VIDEO_ASR_STATE["port"], 18763)
            self.assertTrue(server.VIDEO_ASR_STATE["spawned_by_us"])
            for stripped_key in server._WORKER_STRIPPED_ENV_KEYS:
                self.assertNotIn(stripped_key, captured_env)
            self.assertEqual(captured_env["VIDEO_ASR_PRELOAD"], "0")

            # Owned worker gets stopped cleanly
            server._stop_owned_worker(server.VIDEO_ASR_STATE)
            self.assertFalse(server.VIDEO_ASR_STATE["spawned_by_us"])
            self.assertTrue(getattr(dummy_proc, "_terminated", False))

            # /api/status exposes video_asr field
            app, _ = _studio_fixture(self)
            st, status_body = _invoke_json(app, "GET", "/api/status", None)
            self.assertEqual(st, 200)
            self.assertIn("video_asr", status_body)
            self.assertIn("reachable", status_body["video_asr"])
        finally:
            server.VIDEO_ASR_STATE.clear()
            server.VIDEO_ASR_STATE.update(orig_state)
            server.WORKER_STATE.clear()
            server.WORKER_STATE.update(orig_qwen)
            server.SBV2_STATE.clear()
            server.SBV2_STATE.update(orig_sbv2)


class TestL3VideoAudioBackendFusionAndMemory(unittest.TestCase):
    def setUp(self):
        self.app, self.pool = _studio_fixture(self)
        self.brain = self.app.agent_brain

    def _stage_video_frame(self):
        _, staged = _invoke_json(self.app, "POST", "/api/attachments/stage", dict(sequence(3)[1], client_id="pet-main"))
        return staged["attachment_id"]

    def _trigger(self, *, screen_mode="L3", category="video", title="星穹剑语 第2集", captions=None, obj=None):
        self.now += 1
        self.pool._raw_chat_responder = lambda *_: json.dumps(
            obj or {"segments": [], "visual_gist": "主角看向远方"}, ensure_ascii=False
        )
        att_id = self._stage_video_frame()
        req = {
            "attachment_id": att_id,
            "screen_mode": screen_mode,
            "event_type": "visual_change",
            "frontmost_category": category,
            "app_name": "IINA" if category == "video" else "WeChat",
            "bundle_id": "com.colliderli.iina" if category == "video" else "com.tencent.xinWeChat",
            "window_title": title,
            "captured_at": self.now,
        }
        if captions is not None:
            req.update(client_id="pet-main", observation_id=str(uuid.uuid4()),
                       audio_scope=str(uuid.uuid4()), caption_version=1,
                       permission_denied=False, capture_degraded=False)
            req["audio_captions"] = captions
        st, ans = _invoke_json(self.app, "POST", "/api/proactive/trigger", req)
        self.assertEqual(st, 200)
        return ans, self.pool.chat_calls[-1]["payload"]

    def test_scope_hard_gate_and_prompt_not_user_speech(self):
        # L3 + video accepts audio_captions and marks as non-user speech
        _, payload_video = self._trigger(
            screen_mode="L3",
            category="video",
            captions=[
                {"seconds_ago": 1.1, "text": "快用护盾挡住！"},
                {"seconds_ago": 6.2, "text": "前面有魔力反应！"},
            ],
        )
        dumped = json.dumps(payload_video, ensure_ascii=False)
        self.assertIn("近期视频语音转写，可能有识别误差，非用户发言", dumped)
        self.assertIn("[-6.2s] 前面有魔力反应！", dumped)
        self.assertIn("[-1.1s] 快用护盾挡住！", dumped)
        self.assertLess(dumped.index("[-6.2s]"), dumped.index("[-1.1s]"))
        self.assertIn("不是用户在和你说话", dumped)

        # Non-video category (chat) MUST completely ignore audio_captions
        _, payload_chat = self._trigger(
            screen_mode="L3",
            category="chat",
            title="私聊窗口",
            captions=[{"seconds_ago": 1.0, "text": "绝不该进入模型的微信语音"}],
        )
        dumped_chat = json.dumps(payload_chat, ensure_ascii=False)
        self.assertNotIn("绝不该进入模型的微信语音", dumped_chat)
        self.assertNotIn("近期视频语音转写", dumped_chat)

        # Non-L3 mode (L2) MUST completely ignore audio_captions
        _, payload_l2 = self._trigger(
            screen_mode="L2",
            category="video",
            captions=[{"seconds_ago": 1.0, "text": "绝不该进入L2的音频字幕"}],
        )
        dumped_l2 = json.dumps(payload_l2, ensure_ascii=False)
        self.assertNotIn("绝不该进入L2的音频字幕", dumped_l2)

    def test_privacy_filtering_and_zero_sqlite_persistence(self):
        unique_dialogue = "独一无二的视频对白标记_AUDIO_CAPTION_94827"
        secret_path = "/Users/example/Desktop/private_owner_notes.txt"
        secret_bearer = "Bearer super_secret_token_value_dummy_fixture"
        _, payload = self._trigger(
            screen_mode="L3",
            category="video",
            captions=[
                {"seconds_ago": 4.0, "text": f"路径泄露 {secret_path}"},
                {"seconds_ago": 3.0, "text": f"凭据泄露 {secret_bearer}"},
                {"seconds_ago": 1.0, "text": unique_dialogue},
            ],
            obj={
                "segments": [{"lang": "zh", "ja": "", "zh": "哇，这段反转太燃了！", "emotion": "excited"}],
                "visual_gist": "光柱冲天",
                "continuity": {"topic": "星穹剑语", "notes": {"石桥": "反击发生的地点"}},
            },
        )
        dumped = json.dumps(payload, ensure_ascii=False)
        self.assertIn(unique_dialogue, dumped)
        self.assertNotIn(secret_path, dumped)
        self.assertNotIn("super_secret_token_value", dumped)

        # Flush coalescer and scan ALL 4 isolated SQLite DBs + WALs + in-memory snapshots
        self.brain.flush_pending_proactive_episodes(force=True)
        for mem_text in (
            json.dumps(self.brain.proactive_memory.snapshot(), ensure_ascii=False),
            json.dumps(self.app.memory_store.get_history(), ensure_ascii=False),
            json.dumps(self.brain.get_latest_screen_perception(now_ts=self.now) or {}, ensure_ascii=False),
        ):
            self.assertNotIn(unique_dialogue, mem_text)
            self.assertNotIn(secret_path, mem_text)

        data_dir = Path(self.app.memory_store.db_path).parent
        for db_file in data_dir.glob("*.sqlite3*"):
            raw_bytes = db_file.read_bytes()
            self.assertNotIn(unique_dialogue.encode("utf-8"), raw_bytes, f"Transcript leaked into {db_file.name}")
            self.assertNotIn(b"private_owner", raw_bytes, f"Path leaked into {db_file.name}")

    def test_subtitle_free_audio_character_name_recalls_portrait_with_cooldown(self):
        # Seed activity_library with a stored character portrait for "莉娜"
        fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
        self.brain.activity_library.save(
            {"topic": "星穹剑语", "notes": {"莉娜": "红发剑士，右颊有小创可贴"}},
            self.now,
            {activity_memory.key("莉娜"): fake_jpeg},
        )

        # Bind current window to "星穹剑语" (no character name in title, empty OCR!)
        self.now += 1
        self.brain.commit_silent_observation(
            {
                "generation": self.brain._proactive_clear_gen,
                "app_name": "IINA",
                "bundle_id": "com.colliderli.iina",
                "frontmost_category": "video",
                "screen_mode": "L3",
                "window_title": "第2集 无字幕生肉",
                "visual_gist": "角色走进昏暗遗迹",
                "continuity": {"topic": "星穹剑语", "notes": {"遗迹": "城北的古老石门"}},
            },
            now_ts=self.now,
        )
        # Explicitly ensure OCR is empty for this window
        self.brain.record_screen_perception(
            {
                "screen_mode": "L3",
                "frontmost_app": {
                    "app_name": "IINA",
                    "bundle_id": "com.colliderli.iina",
                    "window_title": "第2集 无字幕生肉",
                    "category": "video",
                },
                "ocr_text": "",
            }
        )

        # Trigger with ZERO subtitles, ONLY audio caption mentioning "莉娜"
        _, payload_r1 = self._trigger(
            screen_mode="L3",
            category="video",
            title="第2集 无字幕生肉",
            captions=[{"seconds_ago": 1.2, "text": "莉娜！小心头顶掉下来的落石！"}],
        )
        dumped_r1 = json.dumps(payload_r1, ensure_ascii=False)
        self.assertIn("历史角色参考", dumped_r1)
        self.assertIn("莉娜", dumped_r1)
        self.assertIn(base64.b64encode(fake_jpeg).decode("ascii"), dumped_r1)

        # Immediately next round (within 3-round / 90s cooldown): portrait NOT re-sent redundantly
        _, payload_r2 = self._trigger(
            screen_mode="L3",
            category="video",
            title="第2集 无字幕生肉",
            captions=[{"seconds_ago": 0.8, "text": "莉娜没事吧？"}],
        )
        dumped_r2 = json.dumps(payload_r2, ensure_ascii=False)
        self.assertNotIn("历史角色参考", dumped_r2)

    def test_episode_beats_timeline_bounded_render_and_cleanup(self):
        mem = activity_memory.ActivityMemory()
        now = 1000.0
        entry_cls = type("Entry", (), {})

        def _rec(gist, notes=None, *, topic="星穹剑语", window=("iina", "ep1"), ts=0.0):
            e = entry_cls()
            e.screen_mode = "L3"
            e.created_at = ts
            e.window = window
            e.visual_gist = gist
            e.activity_key = ""
            mem.record({"topic": topic, "notes": notes or {}}, e)

        _rec("主角在港口领取委托", {"莉娜": "红发剑士"}, ts=now)
        # Adjacent duplicate gist should be deduplicated; private path gist skipped
        _rec("主角在港口领取委托", ts=now + 1)
        _rec("打开了 /Users/example/secret.txt", ts=now + 2)
        for i in range(1, 11):
            _rec(f"第{i}幕：队伍穿过迷雾森林遭遇第{i}波伏兵", ts=now + 10 + i)

        card = mem.find(now=now + 30, title="星穹剑语")
        self.assertIsNotNone(card)
        self.assertLessEqual(len(card.beats), activity_memory.MAX_BEATS)
        self.assertEqual(len(card.beats), 8)
        self.assertTrue(all(len(b) <= activity_memory.MAX_BEAT_CHARS for b in card.beats))
        self.assertTrue(all("secret" not in b for b in card.beats))

        rendered = card.render("莉娜")
        self.assertLessEqual(len(rendered), activity_memory.MAX_CONTEXT)
        self.assertIn("莉娜：红发剑士", rendered)
        self.assertIn("本集进展：", rendered)
        self.assertIn("第10幕", rendered)
        self.assertIn("第9幕", rendered)

        # Topic switch on same window isolates beats per topic
        _rec("新番开场雨夜车站", {"阿明": "伞下少年"}, topic="雨夜列车", window=("iina", "ep1"), ts=now + 40)
        card2 = mem.find(now=now + 41, title="雨夜列车")
        self.assertIn("雨夜车站", " ".join(card2.beats))
        self.assertNotIn("迷雾森林", " ".join(card2.beats))

        # 6-hour idle expiry clears beats with Activity
        mem._expire(now + activity_memory.IDLE_TTL + 100)
        self.assertFalse(mem.activities)


class TestStep2HardInvariants(unittest.TestCase):
    def test_realtime_hub_lines_info_plist_no_mic_and_ast_whitelist(self):
        hub_lines = len((STUDIO_DIR / "realtime_hub.py").read_text(encoding="utf-8").splitlines())
        self.assertEqual(hub_lines, 796)
        self.assertLess(hub_lines, 800)

        plist_text = (REPO_ROOT / "Megumin_Desktop_Pet/Resources/Info.plist").read_text(encoding="utf-8")
        self.assertNotIn("NSMicrophoneUsageDescription", plist_text)
        self.assertIn("NSScreenCaptureUsageDescription", plist_text)

        allowed = (
            set(sys.stdlib_module_names)
            | {"Megumin_Live2D_Studio", "server", "llm_client", "memory_store", "rag_retriever", "build_knowledge"}
            | {p.stem for p in TESTS_DIR.glob("*.py")}
        )
        for path in (
            STUDIO_DIR / "worker_video_asr.py",
            STUDIO_DIR / "server.py",
            STUDIO_DIR / "proactive_dispatch.py",
            STUDIO_DIR / "agent_brain.py",
            STUDIO_DIR / "activity_memory.py",
            TESTS_DIR / "suite_l3_video_audio.py",
        ):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, allowed, f"Disallowed static import {top!r} in {path.name}")
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    self.assertIn(top, allowed, f"Disallowed static from-import {top!r} in {path.name}")


if __name__ == "__main__":
    unittest.main()
