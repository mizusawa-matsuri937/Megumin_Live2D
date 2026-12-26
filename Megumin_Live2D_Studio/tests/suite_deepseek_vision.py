"""Isolated chat and proactive transport contracts, using synthetic frames and stub providers."""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from suite_l3_play import configure_deepseek, direct_request, sequence
from suite_task13_perf_token_and_l4_voice import _IsolatedApp, _RecordingPool, _invoke_handler, _invoke_json, _invoke_ndjson
import llm_client


GIST = "纸飞机绕过钟楼，落在桥边。"
SEGMENTS = [{"lang": "ja", "ja": "届きましたね。", "zh": "飞到了呢。", "emotion": "happy"}]
ANSWER = json.dumps({"visual_gist": GIST, "segments": SEGMENTS}, ensure_ascii=False)


class DeepSeekVision(unittest.TestCase):
    def setup_app(self, mode="L3", *, profile="deepseek", model="deepseek-flash", respond=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        pool = _RecordingPool(
            raw_chat_responder=respond or (lambda *_: ANSWER),
            vision_responder=lambda *_: ANSWER,
        )
        app = _IsolatedApp(pathlib.Path(temp.name), pool=pool, default_model_profile=profile)
        self.addCleanup(app.close)
        configure_deepseek(app, model)
        self.assertEqual(app.llm_client.get_runtime_config(model_profile="deepseek").model, model)
        status, _ = _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": mode, "model_profile": profile})
        self.assertEqual(status, 200)
        return app, pool

    def studio(self, mode="L3", *, profile="deepseek", model="deepseek-flash", respond=None):
        app, pool = self.setup_app(mode, profile=profile, model=model, respond=respond)
        images, payload = sequence(5 if mode == "L3" else 1)
        if mode == "L4":
            payload.pop("preceding_frames")
        status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
        self.assertEqual(status, 200)
        trigger = {"screen_mode": mode, "attachment_id": staged["attachment_id"], "event_type": "visual_change"}

        def run():
            out = app.agent_brain.generate_proactive_segments(
                trigger, llm_client_inst=app.llm_client, model_profile=profile,
            )
            self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
            return out

        return app, pool, images, run

    def check_images(self, pool, images, *, call_idx=0):
        self.assertEqual(len(pool.vision_calls), 0, "unexpected Gemini request")
        call = pool.chat_calls[call_idx]
        self.assertEqual(call["url"], "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(call["payload"]["model"], "deepseek-flash")
        user = call["payload"]["messages"][-1]
        self.assertEqual(user["role"], "user")
        parts = user["content"]
        self.assertIsInstance(parts, list)
        indices = [i for i, part in enumerate(parts) if part["type"] == "image_url"]
        self.assertEqual([parts[i]["image_url"]["url"] for i in indices],
                         ["data:image/jpeg;base64," + data for data in images])
        if len(images) > 1:
            self.assertGreater(indices[0], 0)
            for idx, age in zip(indices, (20, 15, 10, 5, 0), strict=True):
                self.assertEqual(parts[idx-1]["type"], "text")
                self.assertIn(f"{age:.1f}秒前" if age else "现在", parts[idx-1]["text"])
                if age:
                    self.assertEqual(parts[idx]["image_url"]["detail"], "low")
        self.assertNotIn("detail", parts[indices[-1]]["image_url"])
        for data in images:
            self.assertEqual(json.dumps(pool.chat_calls).count(data), 1)

    def chat(self, app, *, stream, text, attachments=()):
        payload = {"message": text, "attachment_ids": list(attachments), "model_profile": "deepseek",
                   "client_id": "pet-main"}
        if stream:
            status, events = _invoke_ndjson(app, "/api/chat/stream", payload)
            self.assertEqual(status, 200)
            self.assertEqual(sum(e["type"] == "done" for e in events), 1)
            done = next(e for e in events if e["type"] == "done")
            self.assertEqual([e["segment"] for e in events if e["type"] == "segment"], done["segments"])
        else:
            status, done = _invoke_json(app, "POST", "/api/chat", payload)
            self.assertEqual(status, 200)
        self.assertTrue(app.wait_for_extractions(2))
        self.assertFalse(done.get("fallback"))
        return done

    def test_pasted_image_direct_sync_and_stream(self):
        for stream in (False, True):
            with self.subTest(stream=stream):
                app, pool = self.setup_app("L0")
                images, _ = sequence(1)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                    "source": "paste", "mime_type": "image/jpeg", "data_b64": images[0],
                })
                self.assertEqual(status, 200)
                text = "这里面有什么？"
                done = self.chat(app, stream=stream, text=text, attachments=[staged["attachment_id"]])
                self.check_images(pool, images)
                self.assertEqual(len(pool.chat_calls), 1)
                self.assertEqual(pool.chat_calls[0]["stream"], stream)
                self.assertTrue(any(text in p.get("text", "") for p in pool.chat_calls[0]["payload"]["messages"][-1]["content"]))
                self.assertEqual(done["segments"], SEGMENTS)
                self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
                self.assertNotIn(images[0], json.dumps([app.memory_store.get_history(), done]))

    def test_screen_requests_use_selected_model_and_respect_permissions(self):
        def request_screen(_payload, idx, stream):
            if idx > 1:
                return ANSWER
            call = {"index": 0, "id": "s1", "type": "function",
                    "function": {"name": "read_screen_context", "arguments": '{"need_visual":true}'}}
            choice = {"delta" if stream else "message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}
            packet = {"choices": [choice]}
            return f"data: {json.dumps(packet)}\n\ndata: [DONE]\n\n".encode() if stream else packet

        for mode, explicit, allowed in (("L0", True, False), ("L1", False, False), ("L1", True, True),
                                        ("L2", True, True), ("L2", False, True)):
            for stream in (False, True):
                with self.subTest(mode=mode, explicit=explicit, stream=stream):
                    app, pool = self.setup_app(mode, respond=None if explicit else request_screen)
                    hub = app.realtime_hub
                    self.assertTrue(hub.subscribe("pet-main", "pet")[0])
                    publish = hub.publish
                    captures = []
                    images, _ = sequence(1)

                    def fake_device(event_type, payload=None, **kwargs):
                        if event_type == "screen_capture_requested":
                            captures.append(payload)
                            status, response = _invoke_json(app, "POST", "/api/perception/screen_frame", {
                                "client_id": "pet-main", "request_id": payload["request_id"],
                                "mime_type": "image/jpeg", "data_b64": images[0],
                            })
                            self.assertEqual((status, response.get("accepted")), (200, True))
                        return publish(event_type, payload, **kwargs)

                    with mock.patch.object(hub, "publish", side_effect=fake_device):
                        done = self.chat(app, stream=stream, text="看我的屏幕" if explicit else "落哪儿了？")
                    self.assertEqual(len(captures), int(allowed))
                    self.assertEqual(len(pool.vision_calls), 0)
                    if allowed:
                        self.assertEqual(captures[0]["reason"], "user_query" if explicit else "assistant_query")
                        self.assertEqual(len(pool.chat_calls), 1 if explicit else 2)
                        self.check_images(pool, images, call_idx=-1)
                        self.assertEqual(pool.chat_calls[-1]["stream"], stream)
                        self.assertEqual(done["segments"], SEGMENTS)
                        self.assertNotIn(images[0], json.dumps([app.memory_store.get_history(), done]))
                    else:
                        self.assertNotIn("data:image/", json.dumps(pool.chat_calls))

    def test_l3_and_l4_one_visual_request(self):
        for mode in ("L3", "L4"):
            with self.subTest(mode=mode):
                _, pool, images, run = self.studio(mode)
                segs, meta = run()
                self.check_images(pool, images)
                self.assertEqual(len(pool.chat_calls), 1)
                self.assertTrue(meta["single_pass_multimodal"])
                self.assertTrue(meta["used_vision"])
                self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], GIST)
                self.assertEqual(segs, SEGMENTS)
                self.assertNotIn(images[-1], json.dumps(meta))

    def test_optional_tool_uses_text_only_after_visual_choice(self):
        choice = json.dumps({"visual_gist": GIST, "tool_call": {"name": "web_search", "args": {"query": "纸翼 升力"}}})
        app, pool, images, run = self.studio(respond=lambda _, i, _s: choice if i == 1 else ANSWER)
        with mock.patch.object(app.agent_brain, "execute_l1_tool", return_value={
            "ok": True, "tool_name": "web_search", "summary_text": "模拟资料甲",
        }) as execute:
            segs, meta = run()
        self.check_images(pool, images)
        self.assertEqual(len(pool.chat_calls), 2)
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(execute.call_args.args[0], "web_search")
        followup = pool.chat_calls[1]["payload"]
        self.assertEqual(followup["model"], "deepseek-flash")
        evidence = json.dumps(followup["messages"], ensure_ascii=False)
        self.assertIn(GIST, evidence)
        self.assertIn("模拟资料甲", evidence)
        self.assertNotIn("data:image/", evidence)
        self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], GIST)
        self.assertEqual(segs, SEGMENTS)

    def test_visual_failure_never_reuploads_to_another_provider(self):
        def timeout(*_):
            raise TimeoutError("stub")

        for profile in ("deepseek", "gemini_flash", "gemini_helium"):
            for mode in ("L3", "L4"):
                for failure, code in ((timeout, "VISION_NET_ERROR"), (lambda *_: "invalid JSON", "VISION_UNAVAILABLE")):
                    with self.subTest(profile=profile, mode=mode, code=code):
                        app, pool, images, run = self.studio(mode, profile=profile, respond=failure)
                        pool._vision_responder = failure
                        segs, meta = run()
                        direct_request(self, pool, profile, images)
                        if profile == "deepseek":
                            self.check_images(pool, images)
                        self.assertFalse(segs)
                        self.assertEqual(meta.get("error_code"), code)
                        self.assertFalse(meta.get("used_vision"))
                        self.assertNotIn("proactive_memory_candidate", meta)
                        self.assertFalse(app.agent_brain.proactive_memory.snapshot())

    def test_valid_observation_with_bad_segments_only_needs_text_synthesis(self):
        broken = json.dumps({"visual_gist": GIST, "segments": [{"zh": None}]}, ensure_ascii=False)
        for profile, model in (("gemini_flash", "gemini-3.8-flash"), ("gemini_helium", "gemini-helium"),
                               ("deepseek", "deepseek-flash")):
            with self.subTest(profile=profile):
                def respond(payload, *_):
                    return broken if isinstance(payload["messages"][-1]["content"], list) else ANSWER
                _, pool, images, run = self.studio(profile=profile, respond=respond)
                pool._vision_responder = lambda *_: broken
                segs, meta = run()
                self.assertEqual(segs, SEGMENTS)
                self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], GIST)
                self.assertEqual(len(pool.chat_calls) + len(pool.vision_calls), 2)
                if profile == "deepseek":
                    self.check_images(pool, images)
                else:
                    self.assertEqual(len(pool.vision_calls), 1)
                    self.assertTrue(pool.vision_calls[0]["url"].endswith(f"/{model}:generateContent"))
                    parts = pool.vision_calls[0]["payload"]["contents"][0]["parts"]
                    self.assertEqual([p["inlineData"]["data"] for p in parts if "inlineData" in p], images)
                followup = pool.chat_calls[-1]["payload"]
                self.assertEqual(followup["model"], model)
                last = json.dumps(followup, ensure_ascii=False)
                self.assertIn(GIST, last)
                self.assertNotIn("data:image/", last)
                for data in images:
                    self.assertNotIn(data, last)

    def test_failed_new_capture_invalidates_prior_static_reference_without_committing(self):
        app, pool, _, fail = self.studio("L4", respond=lambda *_: "invalid JSON")
        brain = app.agent_brain
        brain.commit_proactive_utterance(memory_candidate={"screen_mode": "L4", "visual_gist": GIST})
        before = brain.proactive_memory.snapshot()
        self.assertTrue(brain.proactive_memory.reusable_observation(brain._effective_now()))
        self.assertEqual(fail()[0], [])
        self.assertEqual(brain.proactive_memory.snapshot(), before)
        pool._raw_chat_responder = lambda *_: ANSWER
        _, meta = brain.generate_proactive_segments(
            dict(screen_mode="L4", event_type="visual_change", reuse_last_vision=True),
            llm_client_inst=app.llm_client, model_profile="deepseek")
        self.assertFalse(meta["reused_last_vision"])
        self.assertFalse(meta["used_vision"])

    def test_usage_counts_stream_once_even_if_report_repeated(self):
        def stream(payload, *_):
            self.assertTrue(payload["stream_options"]["include_usage"])
            text = {"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]}
            report = {"choices": [], "usage": {"prompt_tokens": 23, "total_tokens": 41,
                      "prompt_cache_hit_tokens": 7, "extra": "private-test"}}
            partial = {"choices": [], "usage": {"prompt_tokens": 23, "total_tokens": 24}}
            return ("".join("data: " + json.dumps(x) + "\n\n" for x in (text, partial, report, report))
                    + "data: [DONE]\n\n").encode()
        with mock.patch.object(llm_client.ModelCall, "_counts", {}):
            app, pool = self.setup_app("L0", respond=stream)
            self.chat(app, stream=True, text="private-test")
            status, headers, raw = _invoke_handler(app, "GET", "/api/llm/usage")
            response = json.loads(raw)
            self.assertEqual(status, 200)
            self.assertNotIn("access-control-allow-origin", headers)
            self.assertNotIn("private-test", json.dumps(response))
            row = response["by_source"]["chat/deepseek-flash"]
            self.assertEqual((row["attempts"], row["reported"], row["total_tokens"]), (1, 1, 41))
            self.assertEqual((row["cached_input_tokens"], row["input_tokens"], row["images"]), (7, 23, 0))
            self.assertEqual(len(pool.chat_calls), 1)

    def test_gemini_usage_and_unsuccessful_deepseek_attempt(self):
        def timed_out(*_):
            raise TimeoutError("private-test")
        def gemini(*_):
            envelope = {"candidates": [{"content": {"parts": [{"text": ANSWER}]}}],
                        "usageMetadata": {"promptTokenCount": 212, "totalTokenCount": 301,
                            "promptTokensDetails": [{"modality": "IMAGE", "tokenCount": 101}]}}
            return 200, {}, json.dumps(envelope).encode()
        with mock.patch.object(llm_client.ModelCall, "_counts", {}):
            _, pool, images, run = self.studio(profile="gemini_flash")
            pool._vision_responder = gemini
            run()
            app, _, _, fail = self.studio(respond=timed_out)
            fail()
            _, response = _invoke_json(app, "GET", "/api/llm/usage")
            self.assertFalse(any(x in json.dumps(response) for x in [*images, "private-test", GIST]))
            row = response["by_source"]["l3/gemini-3.8-flash"]
            self.assertEqual((row["images"], row["image_input_tokens"], row["total_tokens"]), (5, 101, 301))
            row = response["by_source"]["l3/deepseek-flash"]
            self.assertEqual((row["attempts"], row["reported"]), (1, 0))
            self.assertNotIn("total_tokens", row)

    def test_gemini_uses_selected_native_model(self):
        for profile in ("gemini_flash", "gemini_helium"):
            with self.subTest(profile=profile):
                _, pool, images, run = self.studio(profile=profile)
                segs, meta = run()
                _, parts = direct_request(self, pool, profile, images)
                levels = [p.get("mediaResolution", {}).get("level") for p in parts if "inlineData" in p]
                self.assertEqual(levels, ["MEDIA_RESOLUTION_LOW"] * 4 + [None])
                self.assertTrue(meta["single_pass_multimodal"])
                self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], GIST)
                self.assertEqual(segs, SEGMENTS)

    def test_text_only_profile_must_not_delegate_images(self):
        for mode in ("L3", "L4"):
            with self.subTest(mode=mode):
                app, pool, _, run = self.studio(mode, model="deepseek-chat")
                segs, meta = run()
                self.assertEqual(len(pool.vision_calls), 0)
                self.assertEqual(len(pool.chat_calls), 0)
                self.assertFalse(segs)
                self.assertEqual(meta.get("error_code"), "VISION_UNAVAILABLE")
                self.assertFalse(meta.get("used_vision"))
                self.assertNotIn("proactive_memory_candidate", meta)
                self.assertFalse(app.agent_brain.proactive_memory.snapshot())

    def test_text_only_chat_neither_captures_nor_forwards_paste(self):
        for stream in (False, True):
            for paste in (False, True):
                with self.subTest(stream=stream, paste=paste):
                    app, pool = self.setup_app("L2", model="deepseek-chat")
                    hub = app.realtime_hub
                    self.assertTrue(hub.subscribe("pet-main", "pet")[0])
                    images, _ = sequence(1)
                    attachments = []
                    if paste:
                        _, staged = _invoke_json(app, "POST", "/api/attachments/stage", {
                            "source": "paste", "mime_type": "image/jpeg", "data_b64": images[0],
                        })
                        attachments.append(staged["attachment_id"])
                    with mock.patch.object(hub, "publish", wraps=hub.publish) as publish:
                        done = self.chat(app, stream=stream, attachments=attachments,
                                         text="图片里有什么？" if paste else "看我的屏幕")
                    self.assertNotIn("screen_capture_requested", [c.args[0] for c in publish.call_args_list])
                    self.assertEqual(len(pool.vision_calls), 0)
                    self.assertEqual(len(pool.chat_calls), 1)
                    request = pool.chat_calls[0]["payload"]
                    self.assertEqual(request["model"], "deepseek-chat")
                    self.assertNotIn("data:image/", json.dumps(request))
                    self.assertNotIn(images[0], json.dumps([request, done, app.memory_store.get_history()]))
                    if paste:
                        self.assertIsNone(app.agent_brain.staging_pool.get(attachments[0]))
                    else:
                        self.assertIn("VISION_UNAVAILABLE", json.dumps(request))


if __name__ == "__main__":
    unittest.main()
