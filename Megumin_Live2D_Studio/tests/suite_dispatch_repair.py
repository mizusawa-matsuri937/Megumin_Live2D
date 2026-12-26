"""Offline L3 scope, publication and real HTTP parser counterexamples."""
import http.client
import importlib
import os
import socket
import threading
import time
import types
import unittest
import uuid
from unittest.mock import Mock, patch

import llm_client
from suite_l3_play import sequence
from suite_l3_stream import packets
from suite_task13_perf_token_and_l4_voice import _invoke_json


stream = importlib.import_module("l3_stream")
hub_module = importlib.import_module("realtime_hub")
brain_module = importlib.import_module("agent_brain")


class DispatchRepair(unittest.TestCase):
    def setUp(self):
        self.commits = []
        self.perception = []
        self.brain = types.SimpleNamespace(
            staging_pool=brain_module.AttachmentStagingPool(),
            video_caption_guard=brain_module.AgentBrain.video_caption_guard,
            record_screen_perception=self.perception.append,
        )
        self.hub = hub_module.RealtimeHub(
            config_path="/dev/null", agent_brain=self.brain, start_timer_daemon=False,
            on_proactive_emitted=self.commits.append,
        )
        self.addCleanup(self.hub.close)
        self.hub.state.screen_mode = "L3"
        self.hub.subscribe("pet-main", "pet")
        self.req = dict(
            screen_mode="L3", captured_at=self.hub._now(), client_id="pet-main", frontmost_category="video",
            event_type="visual_change", bundle_id="com.colliderli.iina",
            observation_id=str(uuid.uuid4()), audio_scope=str(uuid.uuid4()), caption_version=1,
            permission_denied=False, capture_degraded=False,
            audio_captions=[dict(text="Synthetic cue", seconds_ago=1)],
            inline_frame=sequence(2)[1],
        )

    def packets(self):
        return [frame["payload"] for frame in self.hub._replay_ring
                if frame["type"] == "proactive_utterance"]

    def test_current_hub_and_frame_scope_must_agree(self):
        for mode, kwargs in (
            ("L0", {}), ("L1", {}), ("L2", {}), ("L4", {"inline_frame": None}),
            ("L3", {"inline_frame": None}), ("L3", {"capture_degraded": None}),
            ("L3", {"audio_scope": "invalid"}), ("L3", {"caption_version": True}),
            ("L3", {"bundle_id": "com.example.unknown"}),
            ("L3", {"client_id": "other"}), ("L3", {"frontmost_category": "chat"}),
            ("L3", {"inline_frame": dict(sequence(2)[1], client_id="other")}),
            ("L3", {"frontmost_app": {"category": "video", "bundle_id": "other"}}),
            ("L3", {"attachment_id": "missing", "inline_frame": None}),
            ("L3", {}),
        ):
            with self.subTest(mode=mode, fields=list(kwargs)):
                self.hub.state.screen_mode = mode
                seen = []
                self.hub.handle_proactive_trigger(
                    {**self.req, "observation_id": str(uuid.uuid4()), "audio_scope": str(uuid.uuid4()), **kwargs}, generate_fn=lambda c: seen.extend(c.get("audio_captions", []))
                )
                self.assertEqual(len(seen), int(mode == "L3" and not kwargs))

    def test_no_observation_replay_or_scope_rebinding(self):
        called = Mock(return_value=[{"zh": "ok"}])
        for case in ["replay", "change_title", "toggle_mode"]:
            with self.subTest(case=case):
                req = dict(self.req, audio_scope=str(uuid.uuid4()), observation_id=str(uuid.uuid4()))
                called.reset_mock()
                self.hub.handle_proactive_trigger(req, generate_fn=called)
                if case == "change_title":
                    req.update(observation_id=str(uuid.uuid4()), window_title="next")
                if case == "toggle_mode":
                    self.hub.update_sync_state({"screen_mode": "L2"})
                    self.hub.update_sync_state({"screen_mode": "L3"})
                    req.update(observation_id=str(uuid.uuid4()))
                body = self.hub.handle_proactive_trigger(req, generate_fn=called)[1]
                called.assert_called_once()
                self.assertEqual(body["outcome"], "cancelled")

    def test_snapshot_age_includes_local_delay(self):
        for lag in (0, 3, 31, -10, float("nan"), float("inf"), None):
            with self.subTest(delay=lag):
                seen = []
                req = dict(self.req, observation_id=str(uuid.uuid4()),
                           captured_at=None if lag is None else self.hub._now() - lag,
                           audio_captions=[dict(text="Synthetic cue", seconds_ago=14)])
                self.hub.handle_proactive_trigger(req, generate_fn=lambda c: seen.extend(c.get("audio_captions", [])))
                self.assertEqual(len(seen), int(lag == 0))

    def test_empty_ocr_cannot_erase_denial(self):
        for flag in ("permission_denied", "capture_degraded"):
            req = dict(self.req, inline_frame=None, ocr_text="", **{flag: True})
            called = Mock()
            self.hub.handle_proactive_trigger(req, generate_fn=called)
            self.assertTrue(self.perception[-1][flag])
            called.assert_not_called()

    def test_revoked_scope_must_not_send_even_when_queued(self):
        scope = self.req["audio_scope"]
        self.assertTrue(self.hub.handle_proactive_trigger(dict(invalidate_scope=scope))[1]["ok"])
        called = Mock()
        body = self.hub.handle_proactive_trigger(dict(self.req, audio_scope=scope.upper()), generate_fn=called)[1]
        called.assert_not_called()
        self.assertEqual(body["outcome"], "cancelled")
        self.assertEqual(self.packets(), [])

    def change_window(self):
        app = types.SimpleNamespace(
            realtime_hub=types.SimpleNamespace(invalidate_l3_scope=self.hub.invalidate_l3_scope),
            agent_brain=types.SimpleNamespace(record_screen_perception=lambda _: (200, {"ok": True})))
        status, _ = _invoke_json(app, "POST", "/api/perception/screen", {
            "client_id": "pet-main", "screen_mode": "L3", "invalidated": True,
            "invalidate_scope": self.req["audio_scope"], "window_changed": True,
        })
        self.assertEqual(status, 200)

    def test_window_change_ends_generation_but_allows_only_audible_segment(self):
        def generate(**kw):
            kw["on_segment"]({"zh": "first"}, 0)
            self.change_window()
            self.assertTrue(kw["abort_check"]())
            kw["on_segment"]({"zh": "late"}, 1)
            return {"aborted": True}
        self.brain.generate_proactive_utterance = generate
        result = self.hub.handle_proactive_trigger(self.req)[1]
        self.assertEqual(result["outcome"], "cancelled")
        self.assertEqual([p["phase"] for p in self.packets()], ["stream_start", "cancel"])
        self.assertIs(self.packets()[-1].get("finish_current"), True)
        self.assertNotIn(result["utterance_id"], self.hub._l3.live)
        self.assertFalse(self.commits)
        self.hub.begin_p0_turn(client_id="other")
        self.assertEqual(len(self.packets()), 3)
        self.assertFalse(self.packets()[-1].get("finish_current"))

    def test_window_change_after_done_drops_old_context(self):
        def generate(**kw):
            kw["on_segment"]({"zh": "first"}, 0)
            return {"segments": [{"zh": "first"}]}
        self.brain.generate_proactive_utterance = generate
        body = self.hub.handle_proactive_trigger(self.req)[1]
        self.change_window()
        self.change_window()
        self.assertEqual([p["phase"] for p in self.packets()], ["stream_start", "stream_done", "cancel"])
        self.assertTrue(self.packets()[-1].get("finish_current"))
        self.assertIsNone(self.hub.peek_proactive_context(body["utterance_id"]))
        # The device started before the switch, but the heartbeat arrived afterwards.
        self.hub.update_activity({"client_id": "pet-main", "audio_playing": True})
        self.assertIn("pet-main", self.hub._l3.playing)
        self.hub.update_activity({"client_id": "pet-main", "audio_playing": False})
        self.assertIsNone(self.hub._l3.finishing)
        self.assertIsNone(self.hub.check_p2_busy_reason(now=self.hub._now()+2.2))

    def test_stop_after_first_does_not_close_normally_or_stitch(self):
        def generate(**kw):
            kw["on_segment"]({"zh": "first"}, 0)
            self.assertFalse(kw["abort_check"]())
            self.hub.interrupt_active_turns(client_id="other")
            self.assertTrue(kw["abort_check"]())
            kw["on_segment"]({"zh": "late"}, 1)
            return {"aborted": True}

        self.brain.generate_proactive_utterance = generate
        body = self.hub.handle_proactive_trigger(self.req)[1]
        self.assertEqual(body["outcome"], "cancelled")
        self.assertEqual([p["phase"] for p in self.packets()], ["stream_start", "cancel"])
        self.assertEqual({p["utterance_id"] for p in self.packets()}, {body["utterance_id"]})
        self.assertIsNone(self.hub.peek_proactive_context(body["utterance_id"]))
        self.assertEqual(self.commits, [])

    def test_lease_preemption_cancels_real_speech_but_not_a_silent_bubble(self):
        self.hub.subscribe("other", "studio")
        for muted in (False, True):
            with self.subTest(muted=muted):
                self.hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
                self.hub.update_sync_state({"global_muted": muted})
                cancelled = []

                def generate(**kw):
                    kw["on_segment"]({"zh": "first"}, 0)
                    self.hub.update_lease(client_id="other", client_kind="studio", action="acquire")
                    cancelled.append(kw["abort_check"]())
                    kw["on_segment"]({"zh": "next"}, 1)
                    return {"aborted": cancelled[-1]}

                self.brain.generate_proactive_utterance = generate
                req = dict(self.req, observation_id=str(uuid.uuid4()))
                body = self.hub.handle_proactive_trigger(req)[1]
                packets = [p for p in self.packets() if p["utterance_id"] == body["utterance_id"]]
                self.assertEqual(cancelled, [not muted])
                self.assertEqual(body["outcome"], "published" if muted else "cancelled")
                self.assertEqual([p["phase"] for p in packets],
                                 ["stream_start", "stream_append", "stream_done"] if muted
                                 else ["stream_start", "cancel"])
                self.assertEqual(len(self.commits), int(muted))

    def test_playback_stop_uses_onset_source_after_settings_or_lease_change(self):
        self.hub.subscribe("other", "studio")
        clock = [1000.]
        self.hub._time_fn = lambda: clock[0]
        for cause in ("lease", "mode", "model", "user"):
            with self.subTest(cause=cause):
                self.hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
                req = dict(self.req, observation_id=str(uuid.uuid4()), audio_scope=str(uuid.uuid4()),
                           captured_at=clock[0])
                body = self.hub.handle_proactive_trigger(req, generate_fn=lambda _: [{"zh": "line"}])[1]
                self.assertEqual(body["audio_target_client_id"], "pet-main")
                self.hub.update_activity(dict(client_id="pet-main", audio_playing=True))
                if cause == "lease":
                    self.hub.update_lease(client_id="other", client_kind="studio", action="acquire")
                elif cause == "mode":
                    self.hub.update_sync_state({"screen_mode": "L0"})
                    self.hub.update_sync_state({"screen_mode": "L3"})
                elif cause == "model":
                    self.hub.update_sync_state({"model_profile": "gemini_flash"})
                else:
                    self.hub.end_p0_turn(self.hub.begin_p0_turn(client_id="pet-main"))
                self.hub.update_activity(dict(client_id="pet-main", audio_playing=True))
                self.hub.update_activity(dict(client_id="pet-main", audio_playing=False))
                delays = [self.hub.check_p2_busy_reason(now=clock[0]+v) for v in (2.2, 11.9, 12.1)]
                self.assertEqual(delays, ["busy", "busy", None] if cause == "user" else [None]*3)
                clock[0] += 15

    def test_tail_timeout_closes_once_without_replay_or_duplicate(self):
        def generate(**kw):
            kw["on_segment"]({"zh": "first"}, 0)
            kw["on_segment"]({"zh": "first"}, 0)
            return {"error_code": "VISION_NET_ERROR", "failure_reason": "timeout"}

        self.brain.generate_proactive_utterance = generate
        body = self.hub.handle_proactive_trigger(self.req)[1]
        self.assertTrue(body["accepted"])
        self.assertEqual(body["outcome"], "tail_timeout")
        self.assertEqual(body["observation_id"], self.req["observation_id"])
        self.assertGreaterEqual(body["first_segment_ms"], 0)
        self.assertEqual([p["phase"] for p in self.packets()], ["stream_start", "stream_done"])
        self.assertEqual(len(self.commits), 1)
        _, _, frames = self.hub.subscribe("pet-main", "pet", last_event_id=0)
        self.assertFalse([f for f in frames if f["type"] == "proactive_utterance"])
        self.hub.invalidate_l3_scope(self.req["audio_scope"])
        self.assertEqual([p["phase"] for p in self.packets()], ["stream_start", "stream_done", "cancel"])
        self.assertFalse(self.packets()[-1].get("finish_current"))
        self.assertIsNone(self.hub.peek_proactive_context(body["utterance_id"]))


class WireRepair(unittest.TestCase):
    # L3_LONG_WIRE=1 reproduces the original 11.95-second delayed response.
    long_wire = os.environ.get("L3_LONG_WIRE") == "1"

    def setUp(self):
        self.pool = llm_client.KeepAliveHTTPSPool()
        self.addCleanup(self.pool.close_all)
        self.posts = []
        self.cancelled = threading.Event()

    def request(self, reply, timeout, callback=None):
        def connect(*_):
            client, peer = socket.socketpair()
            self.addCleanup(client.close)
            self.addCleanup(peer.close)
            client.settimeout(timeout)
            conn = http.client.HTTPConnection("invalid.example")
            conn.sock = client

            def serve():
                try:
                    if peer.recv(8192):
                        self.posts.append(time.monotonic())
                        reply(peer)
                except OSError:
                    pass

            listener = threading.Thread(target=serve, daemon=True)
            listener.start()
            self.addCleanup(listener.join, 1)
            return conn

        with patch.object(self.pool, "_acquire", side_effect=lambda *_: (connect(), True)), \
                patch.object(self.pool, "_create_conn", side_effect=connect):
            return stream.request(
                self.pool, "http://127.0.0.1:1/", {}, dict(input=[]), timeout, meter=Mock(),
                abort_check=self.cancelled.is_set, on_first_segment=callback, caption_count=1,
            )

    def test_reused_503_does_not_replay_post(self):
        def serve(peer):
            time.sleep(11.95 if self.long_wire else 0.08)
            peer.sendall(b"HTTP/1.1 503 Failure\r\nContent-Length: 0\r\n\r\n")

        start = time.monotonic()
        self.assertEqual(self.request(serve, 12 if self.long_wire else 1)[0], 503)
        self.assertLess(time.monotonic() - start, 12.5 if self.long_wire else 0.9)
        self.assertEqual(len(self.posts), 1)

    def test_partial_header_has_one_total_deadline(self):
        def serve(peer):
            time.sleep(11.95 if self.long_wire else 0.25)
            peer.sendall(b"HTTP/1.1 200 OK\r\n")

        start = time.monotonic()
        with self.assertRaises(TimeoutError):
            self.request(serve, 12 if self.long_wire else 0.4)
        self.assertLess(time.monotonic() - start, 12.5 if self.long_wire else 0.6)
        self.assertEqual(len(self.posts), 1)

    def test_abort_headers_json_chunk_header_and_crlf(self):
        for data in (
            b"HTTP/1.1 200 OK\r\n",
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{",
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3",
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r",
        ):
            with self.subTest(length=len(data)):
                self.cancelled.clear()

                def serve(peer):
                    peer.sendall(data)
                    time.sleep(0.05)
                    self.cancelled.set()

                start = time.monotonic()
                with self.assertRaises(ConnectionAbortedError):
                    self.request(serve, 2)
                self.assertLess(time.monotonic() - start, 0.5)
        self.assertEqual(len(self.posts), 4)

    def test_cancel_during_dial_cannot_send_late(self):
        gate = threading.Event()
        done = threading.Event()
        conn = Mock(sock=None)

        def connect():
            self.cancelled.set()
            gate.wait(1)
            done.set()

        conn.connect = connect
        try:
            with patch.object(self.pool, "_acquire", return_value=(conn, False)), \
                    self.assertRaises(ConnectionAbortedError):
                stream.request(self.pool, "http://127.0.0.1:1/", {}, {}, 2, meter=Mock(),
                               abort_check=self.cancelled.is_set)
        finally:
            gate.set()
        self.assertTrue(done.wait(1))
        conn.request.assert_not_called()

    def test_hanging_tail_retains_first_and_acknowledges_delivery(self):
        _, _, head, _ = packets("gpt-6-luna")
        first = []

        def serve(peer):
            peer.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                         + b"%x\r\n" % len(head) + head + b"\r\n")

        with stream.observation() as stats, self.assertRaises(TimeoutError):
            self.request(serve, 0.35, first.append)
        self.assertEqual(stats["caption_count"], 1)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(self.posts), 1)
