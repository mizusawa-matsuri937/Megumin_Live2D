"""Selected Gemini models handle chat, pasted images and proactive frames. All devices and providers are fake."""
import itertools
import json
import pathlib
import tempfile
import unittest

from suite_deepseek_vision import ANSWER, SEGMENTS
from suite_l3_play import sequence
from suite_task13_perf_token_and_l4_voice import _IsolatedApp, _RecordingPool, _invoke_json, _invoke_ndjson


PROFILES = {"gemini_flash": "gemini-3.8-flash", "gemini_helium": "gemini-helium"}
FRAME = sequence(1)[0][0]
TEXT = "看我的屏幕"


def request_frame(_, idx, stream):
    if idx > 1:
        return ANSWER
    call = {"index": 0, "id": "frame", "type": "function",
            "function": {"name": "read_screen_context", "arguments": '{"need_visual":true}'}}
    packet = {"choices": [{"delta" if stream else "message": {"tool_calls": [call]},
                           "finish_reason": "tool_calls"}]}
    return f"data: {json.dumps(packet)}\n\ndata: [DONE]\n\n".encode() if stream else packet


class GeminiScreen(unittest.TestCase):
    def device(self, profile, *, respond=None, deny=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pool = _RecordingPool(raw_chat_responder=respond or (lambda *_: ANSWER))
        app = _IsolatedApp(pathlib.Path(tmp.name), pool=pool, default_model_profile="deepseek")
        self.addCleanup(app.close)
        hub = app.realtime_hub
        self.assertEqual(hub.update_sync_state({"screen_mode": "L3", "model_profile": profile})[0], 200)
        self.assertTrue(hub.subscribe("pet-main", "pet")[0])
        publish, frames = hub.publish, []

        def device_event(kind, payload=None, **kwargs):
            if kind == "screen_capture_requested":
                response = ({"ok": False, "error_code": "SCREEN_PERMISSION_DENIED"} if deny else
                            {"mime_type": "image/jpeg", "data_b64": FRAME})
                status, result = _invoke_json(app, "POST", "/api/perception/screen_frame", {
                    **response, "client_id": "pet-main", "request_id": payload["request_id"],
                })
                self.assertEqual((status, result.get("accepted")), (200, True))
                frames.append(payload["reason"])
            return publish(kind, payload, **kwargs)

        hub.publish = device_event
        return app, frames

    def test_one_upload_selected_model_and_no_persistence(self):
        for profile, stream, source in itertools.product(PROFILES, (True, False), ("explicit", "auto", "paste")):
            with self.subTest(profile=profile, stream=stream, source=source):
                app, frames = self.device(profile, respond=request_frame if source == "auto" else None)
                body = {"client_id": "pet-main", "model_profile": profile,
                        "message": TEXT if source == "explicit" else "往哪飞了？"}
                if source == "paste":
                    app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                    status, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                        "source": "paste", "mime_type": "image/jpeg", "data_b64": FRAME,
                    })
                    self.assertEqual(status, 200)
                    body["attachment_ids"] = [staged["attachment_id"]]
                if stream:
                    status, events = _invoke_ndjson(app, "/api/chat/stream", body)
                    self.assertEqual([e["segment"] for e in events if e["type"] == "segment"], SEGMENTS)
                    done, = (e for e in events if e["type"] == "done")
                else:
                    status, done = _invoke_json(app, "POST", "/api/chat", body)
                    events = [done]
                self.assertEqual((status, done["segments"]), (200, SEGMENTS))
                if source == "paste":
                    self.assertFalse(frames)
                    self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
                else:
                    self.assertEqual(frames, ["user_query" if source == "explicit" else "assistant_query"])
                self.assertEqual(len(app.pool.vision_calls), 0)
                calls = app.pool.chat_calls
                self.assertEqual(len(calls), 2 if source == "auto" else 1)
                for call in calls:
                    self.assertEqual(call["url"], "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
                    self.assertEqual((call["payload"]["model"], call["stream"]), (PROFILES[profile], stream))
                self.assertEqual(json.dumps(calls).count(FRAME), 1)
                parts = calls[-1]["payload"]["messages"][-1]["content"]
                self.assertEqual([p["image_url"]["url"] for p in parts if p["type"] == "image_url"],
                                 ["data:image/jpeg;base64," + FRAME])
                self.assertTrue(any(body["message"] in p.get("text", "") for p in parts))
                self.assertTrue(app.wait_for_extractions(2))
                self.assertNotIn(FRAME, json.dumps([events, app.memory_store.get_history(), list(app.realtime_hub._replay_ring)]))

    def test_missing_request_profile_follows_current_pet_selection(self):
        for profile, model in PROFILES.items():
            with self.subTest(profile=profile):
                app, frames = self.device(profile)
                # Use a different selection from the file's default.
                self.assertEqual(app.llm_client.get_runtime_config().model_profile, "deepseek")
                status, cfg = _invoke_json(app, "GET", "/api/llm/config")
                self.assertEqual((status, cfg["agent_capabilities"]["vision_model"]), (200, model))
                status, done = _invoke_json(app, "POST", "/api/chat", {
                    "client_id": "pet-main", "message": TEXT,
                })
                self.assertEqual((status, done["segments"]), (200, SEGMENTS))
                self.assertEqual(frames, ["user_query"])
                self.assertFalse(app.pool.vision_calls)
                self.assertEqual([c["payload"]["model"] for c in app.pool.chat_calls], [model])

    def test_l3_failure_never_reuploads_or_changes_model(self):
        failures = {
            "server": (500, {}, b"{}"), "empty_body": (200, {}, b""),
            "invalid_envelope": (200, {}, b"{broken"), "empty_text": "", "invalid_content": "{broken",
        }
        for profile, failure in itertools.product(PROFILES, failures):
            with self.subTest(profile=profile, failure=failure):
                app, frames = self.device(profile)
                app.pool._vision_responder = lambda *_: failures[failure]
                images, payload = sequence(5)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                self.assertEqual(status, 200)
                segs, meta = app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L3", "attachment_id": staged["attachment_id"]},
                    llm_client_inst=app.llm_client, model_profile=profile,
                )
                self.assertEqual(len(app.pool.vision_calls), 1)
                first = app.pool.vision_calls[0]
                self.assertIn("/models/" + PROFILES[profile] + ":generateContent", first["url"])
                parts = first["payload"]["contents"][0]["parts"]
                self.assertEqual([p["inlineData"]["data"] for p in parts if "inlineData" in p], images)
                self.assertFalse(frames)
                self.assertFalse(meta.get("used_vision"))
                self.assertFalse(meta.get("proactive_memory_candidate", {}).get("visual_gist"))
                self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
                self.assertFalse(app.pool.chat_calls)
                self.assertEqual(meta["error_code"], "VISION_UNAVAILABLE")
                for image in images:
                    self.assertNotIn(image, json.dumps([segs, meta, app.pool.chat_calls, app.memory_store.get_history()]))

    def test_permission_denied_and_user_veto(self):
        for profile, veto in itertools.product(PROFILES, (True, False)):
            with self.subTest(profile=profile, veto=veto):
                app, frames = self.device(profile, deny=True)
                text = "别看我的屏幕" if veto else TEXT
                status, done = _invoke_json(app, "POST", "/api/chat", {"message": text, "model_profile": profile})
                self.assertEqual(status, 200)
                self.assertEqual(frames, [] if veto else ["user_query"])
                self.assertEqual(len(app.pool.vision_calls), 0)
                self.assertNotIn("data:image/", json.dumps(app.pool.chat_calls))
                if not veto:
                    self.assertEqual(done["tool_traces"][0]["state"], "degraded")
                    self.assertIn("screen_recording_permission_denied", json.dumps(app.pool.chat_calls))

    def test_cached_denial_never_reuses_ocr_or_requests_capture(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                app, frames = self.device(profile, deny=True)
                status, _ = _invoke_json(app, "POST", "/api/perception/screen", {
                    "screen_mode": "L3", "client_id": "pet-main", "permission_denied": True,
                    "ocr_text": "stale-ocr-marker", "frontmost_app": {"window_title": "stale-title-marker"},
                })
                self.assertEqual(status, 200)
                status, done = _invoke_json(app, "POST", "/api/chat", {"message": TEXT, "model_profile": profile})
                self.assertEqual(status, 200)
                self.assertFalse(frames)
                self.assertEqual(len(app.pool.vision_calls), 0)
                self.assertEqual(done["tool_traces"][0]["state"], "degraded")
                sent = json.dumps(app.pool.chat_calls)
                self.assertIn("screen_recording_permission_denied", sent)
                self.assertNotIn("stale-ocr-marker", sent)
                self.assertNotIn("stale-title-marker", sent)

    def test_l0_invalidates_pending_and_inflight_capture(self):
        for profile, stream, inflight in itertools.product(PROFILES, (True, False), (True, False)):
            with self.subTest(profile=profile, stream=stream, inflight=inflight):
                def close_screen(*_):
                    app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                    return ANSWER

                app, frames = self.device(profile, respond=close_screen)
                turn = app.agent_brain.run_chat_turn_stream(
                    TEXT, client=app.llm_client, config=app.llm_client.get_runtime_config(profile), stream=stream,
                )
                events = []
                for event in turn:
                    events.append(event)
                    if not inflight and event["type"] == "tool_status" and event["state"] == "completed":
                        close_screen()
                self.assertEqual(frames, ["user_query"])
                self.assertEqual(app.realtime_hub.state.screen_mode, "L0")
                self.assertEqual(len(app.pool.vision_calls), 0)
                self.assertEqual(len(app.pool.chat_calls), int(inflight))
                self.assertFalse(any(e.get("segment") or e.get("segments") for e in events))
                self.assertNotIn(FRAME, json.dumps(events))


if __name__ == "__main__":
    unittest.main()
