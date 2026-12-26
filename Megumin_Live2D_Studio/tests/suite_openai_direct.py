"""OpenAI Responses at the desktop HTTP boundary. Fake devices, credentials, network and DBs."""
import itertools
import json
import unittest
from unittest import mock

import suite_gemini_screen as device_fixture
from suite_deepseek_vision import ANSWER, GIST, SEGMENTS
from suite_l3_play import sequence
from suite_task13_perf_token_and_l4_voice import _invoke_json, _invoke_ndjson
import llm_client


MODELS = {"openai_luna": "gpt-6-luna", "openai_terra": "gpt-6.1-terra", "openai_chat": "chat-latest"}
FAKE = "isolated-openai-fixture"
FRAME = device_fixture.FRAME


def reply(text=ANSWER, *, stream=False, tool=False):
    """Native Responses envelopes, including a split SSE function call or text."""
    if tool:
        item = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "status": "completed",
                "name": "read_screen_context", "arguments": '{"need_visual":true}'}
        field, value = "function_call_arguments", item["arguments"]
        start = dict(item, arguments="", status="in_progress")
    else:
        item = {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}]}
        field, value = "output_text", text
        start = dict(item, content=[], status="in_progress")
    response = {"id": "resp_1", "object": "response", "status": "completed", "output": [item],
                "usage": {"input_tokens": 73, "input_tokens_details": {"cached_tokens": 7, "cache_write_tokens": 9},
                          "output_tokens": 20, "total_tokens": 93}}
    if not stream:
        return response
    events = [{"type": "response.output_item.added", "output_index": 0, "item": start}]
    for part in (value[:11], value[11:]):
        events.append({"type": f"response.{field}.delta", "item_id": item["id"],
                       "output_index": 0, "content_index": 0, "delta": part})
    events.extend([{"type": "response.output_item.done", "output_index": 0, "item": item},
                   {"type": "response.completed", "response": response}])
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()


class OpenAIDirect(unittest.TestCase):
    def test_global_provider_cannot_reroute_existing_credentials(self):
        # A global OpenAI override must not send a different provider's key or images to OpenAI.
        app, _ = self.device("openai_luna")
        env = dict(app.llm_client.environ, LLM_PROVIDER="openai")
        for profile in ("deepseek", "gemini_flash", "gemini_helium"):
            with self.subTest(profile=profile):
                expected = app.llm_client.get_runtime_config(profile)
                current = llm_client.load_runtime_config(
                    config_path=str(app.cfg_path), env_path=str(app.env_file),
                    environ=env, model_profile=profile)
                self.assertEqual((current.endpoint, current.provider), (expected.endpoint, expected.provider))
                self.assertTrue(current.api_key == expected.api_key and current.api_key != FAKE)

    def device(self, profile, *, respond=None, key=True):
        fixture = device_fixture.GeminiScreen()
        self.addCleanup(fixture.doCleanups)
        app, captures = fixture.device(profile, respond=respond or (lambda _, i, s: reply(stream=s)))
        if key:
            with app.env_file.open("a", encoding="utf-8") as f:
                f.write(f"OPENAI_API_KEY={FAKE}\n")
        for method in ("request", "open_stream"):
            transport = getattr(app.pool, method)
            setattr(app.pool, method, mock.Mock(wraps=transport))
        # Retain the fixture's working DeepSeek and Gemini credentials to expose fallbacks.
        self.assertEqual(app.llm_client.get_runtime_config().model_profile, "deepseek")
        status, public = _invoke_json(app, "GET", "/api/llm/config")
        self.assertEqual((status, public["agent_capabilities"]["vision_model"]), (200, MODELS[profile]))
        self.assertIs(public["agent_capabilities"]["vision_api_key_configured"], key)
        self.assertNotIn(FAKE, json.dumps(public))
        return app, captures

    def check_route(self, app, profile, images, *, count=1):
        self.assertFalse(app.pool.vision_calls)
        self.assertFalse(app.pool.ltm_calls)
        calls = app.pool.chat_calls
        self.assertEqual(len(calls), count)
        for transport in (app.pool.request, app.pool.open_stream):
            for request in transport.call_args_list:
                self.assertEqual(request.kwargs["headers"].get("Authorization"), "Bearer " + FAKE)
        for call in calls:
            self.assertEqual(call["url"], "https://api.openai.com/v1/responses")
            body = call["payload"]
            self.assertEqual(body["model"], MODELS[profile])
            self.assertEqual(body["reasoning"]["effort"], "medium" if profile == "openai_chat" else "none")
            self.assertIs(body["store"], False)
            self.assertEqual(body.get("stream", False), call["stream"])
            self.assertNotIn("messages", body)
            self.assertNotIn(FAKE, json.dumps(body))
        parts = [p for c in calls for msg in c["payload"]["input"] if isinstance(msg.get("content"), list)
                 for p in msg["content"]]
        actual = [p for p in parts if p["type"] == "input_image"]
        if actual and profile != "openai_chat":
            self.assertEqual(calls[0 if count == 1 or len(actual) > 1 else -1]["payload"]["prompt_cache_options"],
                             {"mode": "explicit"})
        self.assertEqual([p["image_url"] for p in actual], ["data:image/jpeg;base64," + b for b in images])
        if len(images) > 1:
            self.assertTrue(all(p.get("detail") == "low" for p in actual[:-1]))
            self.assertNotEqual(actual[-1].get("detail"), "low")
        self.assertTrue(app.wait_for_extractions(2))
        exposed = json.dumps([app.memory_store.get_history(), list(app.realtime_hub._replay_ring),
                              app.agent_brain.proactive_memory.snapshot()])
        self.assertEqual(app.agent_brain.staging_pool.count(), 0)
        for data in images:
            self.assertEqual(json.dumps(calls).count(data), 1)
            self.assertNotIn(data, exposed)

    def test_current_selection_in_chat_paste_and_native_screen_tool(self):
        for profile, stream, source in itertools.product(MODELS, (False, True), ("explicit", "auto", "paste")):
            with self.subTest(profile=profile, stream=stream, source=source):
                def respond(_, i, streaming):
                    return reply(stream=streaming, tool=source == "auto" and i == 1)

                app, captures = self.device(profile, respond=respond)
                body = {"client_id": "pet-main", "message": "看我的屏幕" if source == "explicit" else "落在哪儿了？"}
                if source == "paste":
                    app.realtime_hub.update_sync_state({"screen_mode": "L0"})
                    status, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                        "source": "paste", "mime_type": "image/jpeg", "data_b64": FRAME})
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
                self.assertNotIn(FRAME, json.dumps(events))
                self.assertEqual(captures, {"explicit": ["user_query"], "auto": ["assistant_query"], "paste": []}[source])
                self.check_route(app, profile, [FRAME], count=2 if source == "auto" else 1)
                first = app.pool.chat_calls[0]
                self.assertEqual(first["stream"], stream)
                if source == "auto":
                    self.assertIn("read_screen_context", [t["name"] for t in first["payload"]["tools"]])
                    self.assertNotIn(FRAME, json.dumps(first))

    def test_l3_single_pass_and_usage(self):
        for profile, model in MODELS.items():
            with self.subTest(profile=profile), mock.patch.object(llm_client.ModelCall, "_counts", {}):
                app, _ = self.device(profile)
                images, payload = sequence(5)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                self.assertEqual(status, 200)
                status, result = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "client_id": "pet-main", "screen_mode": "L3", "event_type": "visual_change",
                    "attachment_id": staged["attachment_id"], "voice_override": "allow_voice"})
                self.assertEqual((status, result.get("segments")), (200, SEGMENTS))
                self.assertEqual(app.agent_brain.proactive_memory.snapshot()[-1]["visual_gist"], GIST)
                self.check_route(app, profile, images)
                _, usage = _invoke_json(app, "GET", "/api/llm/usage")
                row = usage["by_source"]["l3/" + model]
                self.assertEqual((row["attempts"], row["reported"], row["images"]), (1, 1, 5))
                self.assertEqual(row["cache_write_input_tokens"], 9)
                self.assertEqual((row["input_tokens"], row["cached_input_tokens"], row["total_tokens"]), (73, 7, 93))

    def test_failed_l3_never_forwards_to_other_models(self):
        for profile, failure in itertools.product(MODELS, ("timeout", "empty", "invalid", "missing_key")):
            with self.subTest(profile=profile, failure=failure):
                def fail(*_):
                    if failure == "timeout":
                        raise TimeoutError("isolated")
                    return reply("" if failure == "empty" else "{invalid")

                app, _ = self.device(profile, respond=fail, key=failure != "missing_key")
                images, payload = sequence(5)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                self.assertEqual(status, 200)
                segments, meta = app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L3", "attachment_id": staged["attachment_id"]},
                    llm_client_inst=app.llm_client, model_profile=profile)
                self.assertFalse(segments)
                self.assertFalse(meta.get("used_vision"))
                self.assertEqual(meta.get("error_code"), "VISION_NET_ERROR" if failure == "timeout" else "VISION_UNAVAILABLE")
                self.assertFalse(app.agent_brain.proactive_memory.snapshot())
                if failure == "missing_key":
                    self.check_route(app, profile, [], count=0)
                else:
                    self.check_route(app, profile, images)

    def test_l3_valid_gist_with_unusable_segments_continues_without_images(self):
        for profile in MODELS:
            with self.subTest(profile=profile):
                def respond(_, i, stream):
                    text = json.dumps({"visual_gist": GIST, "segments": [{"zh": None}]}) if i == 1 else ANSWER
                    return reply(text, stream=stream)

                app, _ = self.device(profile, respond=respond)
                images, payload = sequence(3)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                self.assertEqual(status, 200)
                segs, meta = app.agent_brain.generate_proactive_segments(
                    {"event_type": "visual_change", "screen_mode": "L3", "attachment_id": staged["attachment_id"]},
                    llm_client_inst=app.llm_client, model_profile=profile)
                self.assertEqual(segs, SEGMENTS)
                self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], GIST)
                self.check_route(app, profile, images, count=2)
                second = json.dumps(app.pool.chat_calls[1]["payload"], ensure_ascii=False)
                self.assertIn(GIST, second)
                self.assertNotIn("data:image/", second)

    def test_missing_key_no_chat_fallback(self):
        for profile in MODELS:
            with self.subTest(profile=profile):
                app, captures = self.device(profile, key=False)
                status, error = _invoke_json(app, "POST", "/api/chat", {"message": "看我的屏幕"})
                self.assertEqual((status, error.get("error_code")), (503, "MISSING_API_KEY"))
                self.assertIn("OPENAI_API_KEY", json.dumps(error))
                self.assertFalse(captures)
                self.check_route(app, profile, [], count=0)

    def test_voice_setting_and_current_switch_reach_model(self):
        for profile in MODELS:
            app, _ = self.device(profile)
            for setting, question, expected in (
                ("ja", "要出门了。", "ja"), ("zh", "还有多久？", "zh"),
                ("ja", "换成中文吧。", "zh"), ("zh", "切回日语。", "ja"),
            ):
                with self.subTest(profile=profile, setting=setting, question=question):
                    app.realtime_hub.update_sync_state({"voice_lang_mode": setting})
                    status, _ = _invoke_json(app, "POST", "/api/chat", {"message": question})
                    self.assertEqual(status, 200)
                    messages = app.pool.chat_calls[-1]["payload"]["input"]
                    self.assertIn("lang=" + expected, messages[0]["content"])
                    self.assertIn(question, messages[-1]["content"])

    def test_incomplete_function_call_never_captures(self):
        for profile, stream in itertools.product(MODELS, (False, True)):
            with self.subTest(profile=profile, stream=stream):
                def truncated(_, i, streaming):
                    if not streaming:
                        return dict(reply(tool=True), status="incomplete")
                    data = reply(stream=True, tool=True)
                    return data.split(b"event: response.completed")[0]

                app, captures = self.device(profile, respond=truncated)
                body = {"message": "落在哪儿了？"}
                if stream:
                    _, events = _invoke_ndjson(app, "/api/chat/stream", body)
                    error = events[-1]
                else:
                    _, error = _invoke_json(app, "POST", "/api/chat", body)
                self.assertEqual(error.get("error_code"), "UPSTREAM_ERROR")
                self.assertFalse(captures)
                self.assertFalse(app.memory_store.get_history())
                self.check_route(app, profile, [])

    def test_standalone_observation_follows_changed_profile(self):
        app, _ = self.device("openai_luna", respond=lambda *_: reply(GIST))
        for profile, model in MODELS.items():
            with self.subTest(profile=profile):
                self.assertEqual(app.realtime_hub.update_sync_state({"model_profile": profile})[0], 200)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                    "source": "paste", "mime_type": "image/jpeg", "data_b64": FRAME})
                self.assertEqual(status, 200)
                result = app.agent_brain.analyze_staged_attachments(staged["attachment_id"])
                self.assertEqual((result.get("model"), result["observation"]), (model, GIST))
                self.check_route(app, profile, [FRAME])
                app.pool.chat_calls.clear()


if __name__ == "__main__":
    unittest.main()
