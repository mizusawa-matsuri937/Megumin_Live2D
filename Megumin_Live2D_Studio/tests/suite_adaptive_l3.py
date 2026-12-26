"""L3 black-box checks against local provider doubles and isolated Studio stores."""
import base64
import contextlib
import io
import json
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from suite_deepseek_vision import SEGMENTS
from suite_gemini_screen import PROFILES
from suite_openai_direct import MODELS, reply
from suite_task13_perf_token_and_l4_voice import _FakePooledStream, _IsolatedApp, _RecordingPool, _invoke_json
from suite_l3_stream import packets
from suite_l3_play import sequence
import llm_client

PROVIDERS = {"deepseek": "deepseek-flash", **PROFILES, **MODELS}
GIST = "有三只风筝从屋顶飞过"


class AdaptiveObservation(unittest.TestCase):
    @contextlib.contextmanager
    def session(self, profile, answer):
        """Only retain request packets in the fake network, never the running pet."""
        def respond(_body, idx, *_):
            text = json.dumps(answer(idx), ensure_ascii=False)
            return reply(text) if profile in MODELS else text

        pool = _RecordingPool(vision_responder=respond, raw_chat_responder=respond)
        with tempfile.TemporaryDirectory() as tmp:
            app = _IsolatedApp(pathlib.Path(tmp), pool=pool, deepseek_model="deepseek-flash")
            try:
                with app.env_file.open("a", encoding="utf-8") as f:
                    f.write("OPENAI_API_KEY=dummy-offline-test-key\n")
                self.assertEqual(app.realtime_hub.update_sync_state(
                    {"screen_mode": "L3", "model_profile": profile})[0], 200)
                yield app
            finally:
                app.close()

    def submit(self, app, count, *, seed=1, after_stage=None):
        # The header and tail match Studio's in-memory JPEG checks.
        data = [b"\xff\xd8\xff" + bytes(range(seed + i, seed + i + 60)) + b"\xff\xd9" for i in range(count)]
        images = [base64.b64encode(item).decode() for item in data]
        payload = dict(source="screen_auto", mime_type="image/jpeg", data_b64=images[-1])
        if count > 1:
            payload["preceding_frames"] = [
                dict(data_b64=image, seconds_ago=(count - idx - 1) * 0.45)
                for idx, image in enumerate(images[:-1])
            ]
        log = io.StringIO()
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            captured = time.time() - 0.01
            code, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
            self.assertEqual(code, 200)
            if after_stage:
                after_stage(app)
            code, result = _invoke_json(app, "POST", "/api/proactive/trigger", {
                "attachment_id": staged["attachment_id"], "screen_mode": "L3", "event_type": "visual_change",
                "captured_at": captured, "app_name": "Canvas", "window_title": "Exhibition",
            })
            self.assertEqual(code, 200)
        self.assertEqual(app.agent_brain.staging_pool.count(), 0)
        public = json.dumps([staged, result, app.agent_brain.proactive_memory.snapshot(),
                             app.memory_store.get_history(), list(app.realtime_hub._replay_ring)]) + log.getvalue()
        for image in images:
            self.assertNotIn(image, public)
        # Check both Base64 and decoded bytes in all isolated files, including SQLite WAL.
        for path in app.td.rglob("*"):
            if path.is_file():
                buf = path.read_bytes()
                for raw, encoded in zip(data, images):
                    self.assertFalse(raw in buf or encoded.encode() in buf, path.name)
        return result, images

    def check_calls(self, app, profile, batches):
        pool = app.pool
        self.assertFalse(pool.ltm_calls)
        calls = pool.vision_calls + pool.chat_calls
        self.assertEqual(len(calls), len(batches))
        model = PROVIDERS[profile]
        for call, images in zip(calls, batches):
            if profile in PROFILES:
                self.assertTrue(call["url"].endswith(f"/{model}:generateContent"))
            else:
                self.assertEqual(call["payload"]["model"], model)
                self.assertEqual(call["url"], "https://api.openai.com/v1/responses" if profile in MODELS
                                 else "https://api.deepseek.com/v1/chat/completions")
            text = json.dumps(call["payload"])
            indices = [text.index(image) for image in images]
            self.assertEqual(indices, sorted(indices))
            for batch in batches:
                for image in batch:
                    self.assertEqual(text.count(image), int(image in images))
        return calls

    def test_one_frame_silence_then_two_frame_followup_and_speech(self):
        responses = [
            dict(visual_gist=GIST, segments=[], next_look_s=2.75),
            dict(visual_gist="风筝越过了小路", segments=[]),
            dict(visual_gist="风筝飞远了", segments=SEGMENTS, next_look_s=6.5),
        ]
        for profile in PROVIDERS:
            with self.subTest(profile=profile), self.session(profile, lambda i: responses[i - 1]) as app:
                hub = app.realtime_hub
                batches = []
                for idx, count in enumerate((1, 2, 5)):
                    result, images = self.submit(app, count, seed=10 * idx)
                    batches.append(images)
                    calls = self.check_calls(app, profile, batches)
                    if idx < 2:
                        self.assertFalse(result["accepted"])
                        self.assertEqual(result["skip_reason"], "observed")
                        self.assertNotIn("utterance_id", result)
                        self.assertFalse(hub._active_proactive_contexts)
                        self.assertFalse(any(ev["type"] == "proactive_utterance" for ev in hub._replay_ring))
                        self.assertFalse(app.memory_store.get_history())
                        self.assertNotIn(GIST, json.dumps(result, ensure_ascii=False))
                    else:
                        self.assertTrue(result["accepted"])
                        self.assertEqual(result["segments"], SEGMENTS)
                        self.assertIsNotNone(hub.peek_proactive_context(result["utterance_id"]))
                    if "next_look_s" in responses[idx]:
                        self.assertEqual(result["next_look_s"], responses[idx]["next_look_s"])
                    if idx:
                        self.assertIn(responses[idx - 1]["visual_gist"],
                                      json.dumps(calls[-1]["payload"], ensure_ascii=False))

    def test_stale_before_dispatch_drops_all_frames(self):
        for change in ("L0", "L1", "window", "model", "clear"):
            def cancel(app):
                if change == "window":
                    app.agent_brain.invalidate_screen()
                elif change == "model":
                    app.realtime_hub.update_sync_state({"model_profile": "gemini_helium"})
                elif change == "clear":
                    app.agent_brain.clear_proactive_memory()
                else:
                    app.realtime_hub.update_sync_state({"screen_mode": change})
                self.assertEqual(app.agent_brain.staging_pool.count(), 0)

            with self.subTest(change=change), self.session("openai_luna", lambda _: {}) as app:
                result, _ = self.submit(app, 5, after_stage=cancel)
                self.assertFalse(result["accepted"])
                self.check_calls(app, "openai_luna", [])
                self.assertFalse(app.agent_brain.proactive_memory.snapshot())

    def test_auto_image_purge_preserves_unrelated_chat_upload(self):
        with self.session("gemini_flash", lambda _: {}) as app:
            for source in ("screen_auto", "paste"):
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                    "source": source, "mime_type": "image/jpeg",
                    "data_b64": base64.b64encode(b"\xff\xd8\xff" + source.encode() * 8 + b"\xff\xd9").decode(),
                })
                self.assertEqual(status, 200)
            app.agent_brain.invalidate_screen()
            self.assertEqual(app.agent_brain.staging_pool.count(), 1)
            self.assertEqual(app.agent_brain.staging_pool.get(staged["attachment_id"]).source, "paste")

    def test_change_during_inference_cannot_publish_or_commit(self):
        for change in ("model", "window", "L0", "clear", "user"):
            for segments in (SEGMENTS, []):
                def response(_):
                    if change == "model":
                        app.realtime_hub.update_sync_state({"model_profile": "gemini_flash"})
                    elif change == "window":
                        app.agent_brain.invalidate_screen()
                    elif change == "L0":
                        app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                    elif change == "clear":
                        app.agent_brain.clear_proactive_memory()
                    elif change == "user":
                        app.chat_epoch += 1
                    return dict(visual_gist=GIST, segments=segments, next_look_s=3.25)

                with self.subTest(change=change, speaking=bool(segments)), self.session("deepseek", response) as app:
                    result, images = self.submit(app, 4)
                    self.check_calls(app, "deepseek", [images])
                    self.assertFalse(result["accepted"])
                    self.assertNotEqual(result.get("skip_reason"), "observed")
                    self.assertNotIn("next_look_s", result)
                    self.assertFalse(app.agent_brain.proactive_memory.snapshot())
                    self.assertFalse(app.realtime_hub._active_proactive_contexts)

    def test_streamed_silence_survives_transport_and_bad_timing_hint(self):
        for (profile, model), hint in zip(PROVIDERS.items(), (False, -1, "3.0", float("inf"), None, 0), strict=True):
            with self.subTest(profile=profile), self.session(profile, lambda _: {}) as app:
                pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
                app.llm_client._pool = pool
                text = json.dumps(dict(visual_gist=GIST, segments=[], next_look_s=hint), ensure_ascii=False)
                url, _, first, last = packets(model, text)
                pool.open_stream.return_value = _FakePooledStream(first + last)
                result, images = self.submit(app, 2)
                self.assertFalse(result["accepted"])
                self.assertEqual(result["skip_reason"], "observed")
                self.assertNotIn("next_look_s", result)
                self.assertNotIn("utterance_id", result)
                pool.request.assert_not_called()
                pool.open_stream.assert_called_once()
                call = pool.open_stream.call_args
                self.assertEqual(call.args[1], url.replace(":generateContent", ":streamGenerateContent?alt=sse"))
                body = call.kwargs["body"].decode()
                if profile not in PROFILES:
                    self.assertEqual(json.loads(body)["model"], model)
                for img in images:
                    self.assertEqual(body.count(img), 1)
                self.assertEqual(app.agent_brain.proactive_memory.snapshot()[-1]["visual_gist"], GIST)

    def test_late_or_cancelled_frame_never_uploads(self):
        with self.session("openai_luna", lambda _: {}) as app:
            for overrides in ({"discard_only": True}, {"model_profile": "openai_chat"}, {"event_type": "invalid"}):
                code, staged = _invoke_json(app, "POST", "/api/attachments/stage", sequence()[1])
                self.assertEqual(code, 200)
                code, answer = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "event_type": "visual_change", "screen_mode": "L3",
                    "attachment_id": staged["attachment_id"], **overrides})
                self.assertEqual(code, 400 if overrides.get("event_type") else 200)
                self.assertFalse(answer.get("accepted"))
                self.assertEqual(app.agent_brain.staging_pool.count(), 0)
            self.check_calls(app, "openai_luna", [])

    def test_concurrent_dispatch_does_not_replace_or_queue_the_first(self):
        nested = []

        def response(index):
            self.assertEqual(index, 1)
            for mode in ("L3", " l3 ", "L4"):
                code, staged = _invoke_json(app, "POST", "/api/attachments/stage", sequence()[1])
                self.assertEqual(code, 200)
                code, answer = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "event_type": "visual_change", "screen_mode": mode, "attachment_id": staged["attachment_id"]})
                nested.append((code, answer.get("accepted"), answer.get("discarded_attachment")))
            return dict(visual_gist=GIST, segments=SEGMENTS)

        with self.session("deepseek", response) as app:
            result, images = self.submit(app, 3)
            self.assertEqual(nested, [(200, False, True)] * 3)
            self.assertTrue(result["accepted"])
            self.check_calls(app, "deepseek", [images])

    def test_preview_only_for_opted_in_owner_cancel_on_broken_stream(self):
        # Upgraded for Step 1 early-publish streaming:
        # - complete 2-segment stream publishes stream_start -> stream_append -> stream_done
        # - stream cut after segment 0 closes cleanly with stream_done (no double speech)
        # - stream cut before segment 0 closes publishes zero utterances and zero memory
        for case in ("complete", "cut_after_first", "cut_before_first"):
            with self.subTest(case=case), self.session("openai_luna", lambda _: {}) as app:
                hub = app.realtime_hub
                _, owner, _ = hub.subscribe("pet-main", "pet")
                _, other, _ = hub.subscribe("studio-other", "studio")
                owner.l3_prefetch = other.l3_prefetch = True
                hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
                pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
                app.llm_client._pool = pool
                _, _, first, tail = packets("gpt-6-luna")
                if case == "complete":
                    wire = first + tail
                elif case == "cut_after_first":
                    wire = first
                else:
                    wire = first[: max(1, len(first) // 2)]
                pool.open_stream.return_value = _FakePooledStream(wire)
                result, _ = self.submit(app, 2)
                def utterances(events):
                    return [e["payload"] for e in events if e["type"] == "proactive_utterance"]
                packets_seen = utterances(owner.queue.queue)
                if case == "complete":
                    self.assertTrue(result["accepted"])
                    expected_phases = ["stream_start", "stream_append", "stream_done"]
                    self.assertEqual([e.get("phase") for e in packets_seen], expected_phases)
                    self.assertEqual(len({e["utterance_id"] for e in packets_seen}), 1)
                    for events in (other.queue.queue, hub._replay_ring):
                        self.assertEqual([e.get("phase") for e in utterances(events)], expected_phases)
                elif case == "cut_after_first":
                    self.assertTrue(result["accepted"])
                    self.assertEqual(result.get("error_code"), "VISION_NET_ERROR")
                    expected_phases = ["stream_start", "stream_done"]
                    self.assertEqual([e.get("phase") for e in packets_seen], expected_phases)
                    self.assertEqual(len({e["utterance_id"] for e in packets_seen}), 1)
                    for events in (other.queue.queue, hub._replay_ring):
                        self.assertEqual([e.get("phase") for e in utterances(events)], expected_phases)
                else:
                    self.assertFalse(result["accepted"])
                    self.assertEqual(packets_seen, [])
                    for events in (other.queue.queue, hub._replay_ring):
                        self.assertEqual(utterances(events), [])
                    self.assertFalse(app.agent_brain.proactive_memory.snapshot())

    def test_l3_own_speech_keeps_busy_without_post_user_quiet_time(self):
        with self.session("openai_luna", lambda _: dict(segments=SEGMENTS, visual_gist=GIST)) as app:
            hub = app.realtime_hub
            hub.subscribe("pet-main", "pet")
            result, _ = self.submit(app, 2)
            self.assertTrue(result["should_speak"])
            def audio(playing):
                hub.update_activity(dict(client_id="pet-main", audio_playing=playing))
                return hub.check_p2_busy_reason(screen_mode="L3")
            for _ in range(2):
                self.assertEqual(audio(True), "busy")
                self.assertIsNone(audio(False))
            turn = hub.begin_p0_turn(client_id="pet-main")
            hub.end_p0_turn(turn)
            self.assertEqual(audio(True), "busy")
            self.assertEqual(audio(False), "busy")

    def test_provider_failure_stays_silent_on_selected_model(self):
        def fail(_):
            raise TimeoutError("isolated network timeout")

        for profile in PROVIDERS:
            with self.subTest(profile=profile), self.session(profile, fail) as app:
                result, images = self.submit(app, 3)
                self.assertFalse(result["accepted"])
                self.assertNotEqual(result.get("skip_reason"), "observed")
                self.assertNotIn("next_look_s", result)
                self.assertFalse(app.agent_brain.proactive_memory.snapshot())
                self.check_calls(app, profile, [images])


if __name__ == "__main__":
    unittest.main()
