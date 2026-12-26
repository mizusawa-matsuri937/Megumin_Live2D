"""Offline ASR lifecycle, false-positive, transport identity and privacy checks."""
import base64
import contextlib
import io
import json
import os
import sys
import threading
import types
import unittest
from unittest import mock

from suite_l3_video_audio import (
    _FakeSenseVoiceModel, _make_speech_like_pcm16, _send_raw_asr_http, worker_asr,
)
from suite_task13_perf_token_and_l4_voice import _invoke_handler, _invoke_json
import server


class ASRRepair(unittest.TestCase):
    def worker(self, **kwargs):
        self.model = _FakeSenseVoiceModel(lambda *_: {"text": "本集完全没有提到安娜。"})
        worker = worker_asr.ASRWorker(**{
            "model_name": "fake-sensevoice", "vad_model_name": "off",
            "preload": False, "stt_loader": lambda _: self.model,
            "rss_fn": lambda: 0, **kwargs,
        })
        self.addCleanup(worker.shutdown)
        return worker

    def test_filter_requires_outro_or_dominant_loop(self):
        for sample in ("本集完全没有提到安娜。", "没有中文字幕也能听懂。",
                       "快跑，快跑，快跑，炸弹要爆了！", "他从字幕组离开了。", "别去！"):
            self.assertEqual(worker_asr.filter_asr_hallucination(sample), (sample, None))
        for noise in ("本集完。", "中文字幕", "双语字幕", "试验字幕组出品", "下集预告",
                      "谢谢观看！", "快跑，快跑，快跑！", "哈哈哈哈哈哈哈。"):
            self.assertTrue(worker_asr.filter_asr_hallucination(noise)[1])

    def test_default_language_deadline_and_worker_identity(self):
        w = self.worker(language="zh")
        st, _, health = _send_raw_asr_http(w, b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertEqual(st, 200)
        self.assertEqual((health["protocol"], health["port"], health["pid"]), (2, 18763, os.getpid()))
        self.assertFalse(health["ready"])
        self.assertTrue(health["instance_id"])
        pcm = base64.b64encode(_make_speech_like_pcm16()).decode()
        for ms in (True, 0, 5001, 4999):
            packet = json.dumps(dict(pcm16_b64=pcm, timeout_ms=ms)).encode()
            req = (b"POST /transcribe HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n"
                   + f"Content-Length: {len(packet)}\r\n\r\n".encode() + packet)
            status, _, body = _send_raw_asr_http(w, req)
            self.assertEqual(status, 200 if ms == 4999 else 400)
        self.assertTrue(body["speech"])
        self.assertEqual([x["language"] for x in self.model.calls], ["zh"])
        self.assertTrue(w.health()["ready"])
        self.assertIsNotNone(w.health()["last_success_ago_s"])
        w.transcribe_sync(b"\0\0" * 16000)
        self.assertEqual(w.health()["dropped_reason"], "silence")

    def test_inference_503_health_recovery_and_idle_frame(self):
        w = self.worker(vad_model_name="fake", vad_loader=mock.Mock(side_effect=ValueError))
        pcm = _make_speech_like_pcm16()
        self.model.responder = mock.Mock(side_effect=RuntimeError("fake-failure-marker"))
        self.assertEqual(w.transcribe_sync(pcm)[0], 503)
        health = w.health()
        self.assertFalse(health["ok"])
        self.assertFalse(health["ready"])
        self.assertEqual(health["error"], "RuntimeError")
        self.assertNotIn("fake-failure-marker", str(health))
        self.model.responder = lambda *_: {"text": "恢复识别有效"}
        self.assertTrue(w.transcribe_sync(pcm)[1]["speech"])
        health = w.health()
        self.assertTrue(health["ready"])
        self.assertEqual(health["last_error"], "RuntimeError")
        self.assertTrue(health["vad_degraded"])
        self.assertEqual(health["vad_active"], "energy")
        self.assertNotIn("恢复识别有效", str(health))
        # A completed follow-up job is the barrier before frame inspection.
        w.load_sync()
        frame = sys._current_frames()[w._thread.ident]
        while frame and frame.f_code.co_name != "_run_loop":
            frame = frame.f_back
        self.assertIsNotNone(frame)
        self.assertIsNone(frame.f_locals.get("body"))

    def test_cold_load_and_queued_job_expire_before_inference(self):
        clock = [0.]
        entered = threading.Event()
        release = threading.Event()

        def cold(_):
            entered.set()
            release.wait(3.)
            return self.model

        worker = self.worker(now_fn=lambda: clock[0], stt_loader=cold)
        results = []
        pcm = _make_speech_like_pcm16()
        threads = [threading.Thread(target=lambda: results.append(worker.transcribe_sync(pcm)))
                   for _ in range(2)]
        threads[0].start()
        self.assertTrue(entered.wait(1.))
        threads[1].start()
        with worker._cond:
            self.assertTrue(worker._cond.wait_for(lambda: bool(worker._queue), 1.))
        clock[0] = 6.
        release.set()
        for th in threads:
            th.join(2.)
        self.assertEqual([b["dropped_reason"] for _, b in results], ["expired", "expired"])
        self.assertEqual(self.model.calls, [])
        self.assertTrue(worker.transcribe_sync(pcm)[1]["speech"])


class ASRIdentityRepair(unittest.TestCase):
    def setUp(self):
        self.child = mock.Mock(pid=12345)
        self.child.poll.return_value = None
        self.hello = dict(service="video_asr", protocol=2, instance_id="a" * 32, port=48992,
                          pid=12345, loaded=False, loading=False, ready=False)
        self.enterContext(mock.patch.dict(server.VIDEO_ASR_STATE, dict(
            proc=self.child, port=48992, instance_id="a" * 32, spawned_by_us=True,
            log_fp=None, started=0., restarts=0,
        )))
        self.conn = self.enterContext(mock.patch.object(server.http.client, "HTTPConnection"))
        self.resp = self.conn.return_value.getresponse.return_value.__enter__.return_value
        self.resp.status = 200

    def test_fail_closed_foreign_port_version_pid_and_instance(self):
        path = "/api/video-asr/identity"
        for changed in ({"protocol": 1}, {"pid": 99}, {"instance_id": "b"*32}, {"port": 48993}, {}):
            self.resp.read.return_value = json.dumps({**self.hello, **changed}).encode()
            st, body = _invoke_json(None, "GET", path)
            self.assertEqual(st, 503 if changed else 200)
            self.assertNotIn("loaded", body)
        self.assertEqual(body["instance_id"], self.hello["instance_id"])
        self.assertEqual(_invoke_handler(None, "GET", path, headers={"Origin": "https://example.net"})[0], 403)
        server.VIDEO_ASR_STATE["spawned_by_us"] = False
        self.assertEqual(_invoke_json(None, "GET", path)[0], 503)
        self.child.terminate.assert_not_called()
        self.assertFalse(server._is_video_asr_worker({"service": "video_asr"}))

    def test_redirect_and_conflict_no_spawn(self):
        self.resp.status = 302
        self.assertIsNone(server._video_asr_identity())
        self.conn.return_value.request.assert_called_once()
        self.conn.reset_mock()
        server.VIDEO_ASR_STATE.update(spawned_by_us=False, proc=None)
        with mock.patch.object(server.subprocess, "Popen") as spawn:
            server.ensure_video_asr_worker(48992)
            spawn.assert_not_called()
        self.conn.assert_called_once()
        self.conn.return_value.request.assert_not_called()
        self.assertIsNone(server._video_asr_identity())

    def test_owned_restart_bounded(self):
        self.child.poll.return_value = 1
        with (mock.patch.object(server.time, "monotonic", return_value=.5) as clock,
              mock.patch.object(server, "_spawn_video_asr_worker") as spawn):
            self.assertIsNone(server._video_asr_identity())
            spawn.assert_not_called()
            clock.return_value = 1.2
            self.assertIsNone(server._video_asr_identity())
            spawn.assert_called_once_with(48992, autostart=True)
            server.VIDEO_ASR_STATE.update(proc=self.child, spawned_by_us=True, restarts=3)
            clock.return_value = 100.
            self.assertIsNone(server._video_asr_identity())
            self.assertEqual(spawn.call_count, 1)
            self.child.terminate.assert_not_called()

    def test_scope_invalidation_does_not_require_new_screen(self):
        handle = mock.Mock(return_value=True)
        app = types.SimpleNamespace(realtime_hub=types.SimpleNamespace(invalidate_l3_scope=handle))
        status, body = _invoke_json(app, "POST", "/api/perception/screen", {"invalidate_scope": "test"})
        self.assertEqual(status, 200)
        self.assertTrue(body["invalidated"])
        handle.assert_called_once_with("test")
        handle.return_value = False
        status, body = _invoke_json(app, "POST", "/api/perception/screen", {"invalidate_scope": ""})
        self.assertEqual(status, 400)
        self.assertFalse(body["invalidated"])

    def test_no_raw_content_in_dispatch_log(self):
        marker = "sensitive-test-value"
        hub = types.SimpleNamespace(handle_proactive_trigger=lambda _: (200, {
            "accepted": True, "outcome": "tail_timeout", "caption_count": 1,
            "observation_id": marker, "audio_target_client_id": marker, "event_seq": marker,
            "first_segment_ms": 94, "utterance_id": marker, "should_speak": True,
        }))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            _invoke_json(types.SimpleNamespace(realtime_hub=hub), "POST", "/api/proactive/trigger",
                         {"screen_mode": "L3", "audio_captions": [{"text": marker}]})
        self.assertIn("outcome=tail_timeout", output.getvalue())
        self.assertIn("first_segment_ms=94", output.getvalue())
        self.assertNotIn(marker, output.getvalue())
