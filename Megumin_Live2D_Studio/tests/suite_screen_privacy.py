"""On-demand capture races and redaction through the real in-process HTTP handlers."""
import contextlib
import io
import itertools
import json
import unittest
from unittest import mock

import suite_deepseek_vision as fixture
from suite_l3_play import sequence
from suite_task13_perf_token_and_l4_voice import _FakePooledStream, _invoke_json, _invoke_ndjson


FRAMES = sequence(2)[0]
PROFILES = ("gemini_flash", "gemini_helium", "deepseek")


class ScreenPrivacy(unittest.TestCase):
    def device(self, profile, *, respond=None, revoke=False):
        studio = fixture.DeepSeekVision()
        self.addCleanup(studio.doCleanups)
        app, pool = studio.setup_app("L3", profile=profile, respond=respond)
        hub = app.realtime_hub
        self.assertTrue(hub.subscribe("pet-main", "pet")[0])
        publish = hub.publish
        receipts = []

        def publish_and_reply(kind, payload=None, **kw):
            event = publish(kind, payload, **kw)
            if kind == "screen_capture_requested":
                # Both callbacks arrive before the waiting thread can consume either.
                for data in FRAMES:
                    status, reply = _invoke_json(app, "POST", "/api/perception/screen_frame", {
                        "request_id": payload["request_id"], "client_id": "pet-main",
                        "data_b64": data, "mime_type": "image/jpeg",
                    })
                    receipts.append((status, reply.get("accepted")))
                if revoke:
                    hub.update_sync_state({"screen_mode": "L0"})
            return event

        hub.publish = publish_and_reply
        return app, pool, receipts

    def chat(self, app, profile, stream):
        payload = {"message": "看看我的屏幕", "model_profile": profile, "client_id": "pet-main"}
        if stream:
            return _invoke_ndjson(app, "/api/chat/stream", payload)
        status, response = _invoke_json(app, "POST", "/api/chat", payload)
        return status, [response]

    def check_cleanup(self, app, pool, receipts):
        self.assertEqual(receipts, [(200, True), (200, False)])
        self.assertFalse(app.agent_brain._pending_screen_captures)
        self.assertEqual(app.agent_brain.staging_pool.count(), 0)
        self.assertFalse(pool.vision_calls)
        self.assertFalse(FRAMES[1] in json.dumps(pool.chat_calls), "duplicate frame was forwarded")
        replay = json.dumps(list(app.realtime_hub._replay_ring))
        self.assertFalse(any(frame in replay for frame in FRAMES), "raw frame in SSE replay")

    def test_revoke_after_frame_acceptance_before_consumption(self):
        app, pool, receipts = self.device("gemini_flash", revoke=True)
        result = app.agent_brain.execute_l1_tool("read_screen_context", {"need_visual": True})
        self.assertFalse(result.get("can_see_screen_content"))
        self.assertFalse(pool.chat_calls)
        self.check_cleanup(app, pool, receipts)

    def test_inflight_revocation_terminates_http_without_commit(self):
        for profile, stream in itertools.product(PROFILES, (False, True)):
            with self.subTest(profile=profile, stream=stream):
                def revoke(*_):
                    app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                    return fixture.ANSWER

                app, pool, receipts = self.device(profile, respond=revoke)
                status, events = self.chat(app, profile, stream)
                self.assertEqual(status, 200)
                terminal = [item for item in events if not stream or item["type"] == "done"]
                self.assertEqual(len(terminal), 1)
                self.assertEqual(events[-1], terminal[0])
                self.assertTrue(terminal[0]["aborted"])
                self.assertFalse(terminal[0]["ok"])
                self.assertFalse(any(item.get("segment") or item.get("segments") for item in events))
                self.assertEqual(len(pool.chat_calls), 1)
                self.assertEqual(json.dumps(pool.chat_calls).count(FRAMES[0]), 1)
                self.assertNotIn(FRAMES[0], json.dumps(events))
                self.assertFalse(app.memory_store.get_history())
                self.check_cleanup(app, pool, receipts)

    def test_image_error_echo_never_reaches_client_history_or_logs(self):
        for profile, stream, exception in itertools.product(PROFILES, (False, True), (False, True)):
            with self.subTest(profile=profile, stream=stream, exception=exception):
                app, pool, receipts = self.device(profile)
                sent = []
                marker = "private-screen-echo"

                def reject(*args, body, **kw):
                    packet = json.loads(body)
                    sent.append(packet)
                    parts = packet["messages"][-1]["content"]
                    image = next(p["image_url"]["url"] for p in parts if p["type"] == "image_url")
                    echo = marker + " " + image
                    if exception:
                        raise ConnectionError(echo)
                    return _FakePooledStream(echo.encode(), status=422) if stream else (422, {}, echo.encode())

                log = io.StringIO()
                method = "open_stream" if stream else "request"
                with mock.patch.object(pool, method, side_effect=reject), \
                        contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                    status, events = self.chat(app, profile, stream)
                self.assertEqual(status, 200 if stream else 502)
                if stream:
                    self.assertEqual(events[-1]["type"], "error")
                self.assertEqual(events[-1]["error_code"], "UPSTREAM_ERROR")
                self.assertEqual(len(sent), 1)
                self.assertEqual(sent[0]["model"], app.llm_client.get_runtime_config(profile).model)
                self.assertEqual(json.dumps(sent).count(FRAMES[0]), 1)
                self.assertNotIn(FRAMES[1], json.dumps(sent))
                self.assertFalse(app.memory_store.get_history())
                exposed = log.getvalue() + json.dumps([events, list(app.realtime_hub._replay_ring)])
                self.assertFalse(any(value in exposed for value in (marker, *FRAMES, "data:image/")),
                                 "upstream image error escaped the provider boundary")
                self.check_cleanup(app, pool, receipts)


if __name__ == "__main__":
    unittest.main()
