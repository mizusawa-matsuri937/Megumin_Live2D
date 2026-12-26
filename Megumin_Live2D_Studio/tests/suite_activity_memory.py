"""Activity retrieval and cancellation tests using ephemeral stores and synthetic frames."""
import json
import pathlib
import tempfile
import unittest

from suite_l3_play import configure_deepseek, direct_request, sequence
from suite_task13_perf_token_and_l4_voice import _IsolatedApp, _RecordingPool, _invoke_json


class ActivityMemoryTests(unittest.TestCase):
    def studio(self, profile="deepseek"):
        self.now = 1_900_000_000.0
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        response = {"visual_gist": "六边形木片", "segments": [
            {"lang": "zh", "ja": "", "zh": "这块可以翻过来吗？", "emotion": "neutral"}
        ]}
        pool = _RecordingPool(vision_responder=lambda *_: json.dumps(response),
                              raw_chat_responder=lambda *_: json.dumps(response))
        app = _IsolatedApp(pathlib.Path(temp.name), pool=pool, default_model_profile=profile, now_fn=lambda: self.now)
        self.addCleanup(app.close)
        configure_deepseek(app)
        app.realtime_hub.update_sync_state({"screen_mode": "L3", "model_profile": profile})
        return app, pool

    def observe(self, brain, app, title, gist, speech):
        self.now += 25
        return brain.commit_proactive_utterance(dict(
            utterance_id=str(self.now), created_at=self.now, app_name=app, window_title=title,
            category="other", visual_gist=gist, spoken_zh=speech, screen_mode="L3",
        ))

    def test_resume_within_fixed_capacity_and_corrected_chat(self):
        for profile in ("gemini_flash", "deepseek"):
            with self.subTest(profile=profile):
                app, pool = self.studio(profile)
                brain = app.agent_brain
                self.observe(brain, "Viewer", "试制品", "拼板中央有一枚树叶徽章", "是比赛的奖品吗？")
                app.memory_store.append_turn("这是我给朋友做的拼板。", [
                    {"lang": "zh", "ja": "", "zh": "原来要送人！", "emotion": "happy"}
                ])
                for _ in range(10):
                    self.observe(brain, "Editor", "模式一", "仓库库存清单", "还没清点完呀。")
                self.assertEqual(len(brain.proactive_memory), 8)
                self.assertIn("树叶徽章", brain.build_recent_proactive_chat_context(user_text="那枚徽章呢？"))
                self.assertNotIn("试制品", str(brain.proactive_memory.snapshot()))
                images, raw = sequence(4)
                _, attachment = _invoke_json(app, "POST", "/api/attachments/stage", raw)
                _, result = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "event_type": "visual_change", "app_name": "Other", "window_title": "试制品",
                    "attachment_id": attachment["attachment_id"], "screen_mode": "L3",
                })
                self.assertTrue(result["accepted"])
                packet, _ = direct_request(self, pool, profile, images)
                generation = json.dumps(packet, ensure_ascii=False)
                self.assertEqual(generation.count("树叶徽章"), 1)
                self.assertEqual(generation.count("比赛的奖品"), 1)
                self.assertEqual(generation.count("给朋友做的拼板"), 1)
                self.assertNotIn("仓库库存清单", generation)
                self.assertNotIn("桌面陪伴记忆:", generation)
                self.now += 1801
                self.assertEqual(brain.build_recent_proactive_chat_context(user_text="徽章"), "")

    def test_return_does_not_evict_its_own_background(self):
        app, _ = self.studio()
        brain = app.agent_brain
        self.observe(brain, "A", "Primary", "缆车终点通往北坡", "有点高。")
        for _ in range(9):
            self.observe(brain, "B", "Temporary", "临时草稿", "继续吧。")
        self.observe(brain, "A", "Primary", "一条空中索道", "到啦。")
        context = brain.build_recent_proactive_chat_context(user_text="然后呢？")
        self.assertIn("北坡", context)
        self.assertIn("索道", context)
        self.assertNotIn("临时草稿", context)
        self.assertEqual(len(brain.proactive_memory), 8)
        latest_id = brain.proactive_memory.snapshot()[-1]["utterance_id"]
        self.assertTrue(brain.mark_proactive_stitched(latest_id))
        for target in (latest_id, None):
            follow = brain.build_recent_proactive_chat_context(user_text="然后呢？", exclude_id=target)
            self.assertIn("北坡", follow)
            self.assertIn("索道", follow)
            self.assertNotIn("临时草稿", follow)
            if target:
                self.assertNotIn("到啦。", follow)

    def test_targeted_reply_preserves_observation_and_one_spoken_copy(self):
        app, pool = self.studio("gemini_flash")
        _, stage = _invoke_json(app, "POST", "/api/attachments/stage", sequence(4)[1])
        _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
            "event_type": "visual_change", "screen_mode": "L3", "attachment_id": stage["attachment_id"],
        })
        status, _ = _invoke_json(app, "POST", "/api/chat", {
            "message": "发生了什么？", "proactive_reply_to_id": reply["utterance_id"],
        })
        self.assertEqual(status, 200)
        packet = json.dumps(pool.chat_calls[-1]["payload"]["messages"], ensure_ascii=False)
        self.assertEqual(packet.count("六边形木片"), 1)
        self.assertEqual(packet.count(reply["segments"][0]["zh"]), 1)

    def test_clear_during_archive_read_cannot_repopulate_either_store(self):
        from unittest import mock
        app, _ = self.studio()
        brain = app.agent_brain
        self.observe(brain, "A", "A", "一枚树叶", "绿色的！")
        def clear():
            brain.clear_proactive_memory()
            return []
        with mock.patch.object(brain._store, "get_history", side_effect=clear), \
                mock.patch.object(brain._store, "append_turn") as append, \
                mock.patch.object(brain._consolidator, "enqueue_turn_archive") as archive:
            result = brain.flush_pending_proactive_episodes(force=True)
            self.assertEqual(result["results"][0]["aborted"], "cleared")
            append.assert_not_called()
            archive.assert_not_called()

    def test_distinct_windows_missing_titles_and_static_reuse(self):
        app, _ = self.studio()
        brain = app.agent_brain
        self.observe(brain, "Notebook", "春", "矢车菊", "开花了。")
        self.observe(brain, "Notebook", "夏", "丝瓜", "好长！")
        payload = dict(event_type="visual_change", app_name="Notebook", screen_mode="L3", reuse_last_vision=True)
        for title in ("春", "", "秋"):
            _, meta = brain.generate_proactive_segments({**payload, "window_title": title}, llm_client_inst=app.llm_client)
            self.assertFalse(meta["reused_last_vision"])
        _, meta = brain.generate_proactive_segments({**payload, "window_title": "夏"}, llm_client_inst=app.llm_client)
        self.assertTrue(meta["reused_last_vision"])
        self.assertEqual(meta["proactive_memory_candidate"]["visual_gist"], "")
        self.now += 46
        _, meta = brain.generate_proactive_segments({**payload, "window_title": "夏"}, llm_client_inst=app.llm_client)
        self.assertFalse(meta["reused_last_vision"])
        entries = brain.proactive_memory.related_entries(
            now=self.now, max_items=3, max_age_s=1800, scene_key="notebook:other", window_title="春", query="")
        self.assertEqual([e.visual_gist for e in entries], ["矢车菊"])
        entries = brain.proactive_memory.related_entries(
            now=self.now, max_items=3, max_age_s=1800, scene_key="new:other", window_title="", query="丝瓜开花")
        self.assertEqual([e.visual_gist for e in entries], ["丝瓜"])

    def test_consecutive_static_remarks_keep_original_expiry_and_stop_on_missing_observation(self):
        app, pool = self.studio()
        brain = app.agent_brain
        self.observe(brain, "Lab", "Meter", "表针停在蓝区", "稳住了。")
        payload = dict(event_type="visual_change", app_name="Lab", window_title="Meter",
                       screen_mode="L3", reuse_last_vision=True)
        def reuse():
            return brain.generate_proactive_segments(payload, llm_client_inst=app.llm_client)
        for _ in range(10):
            self.now += 4
            segs, meta = reuse()
            self.assertTrue(meta["reused_last_vision"])
            self.assertIn("表针停在蓝区", json.dumps(pool.chat_calls[-1]["payload"], ensure_ascii=False))
            self.assertFalse(meta["proactive_memory_candidate"]["visual_gist"])
            brain.commit_proactive_utterance(segments=segs, memory_candidate=meta["proactive_memory_candidate"])
        self.now += 6
        self.assertFalse(reuse()[1]["reused_last_vision"])
        self.observe(brain, "Lab", "Meter", "表针停在黄区", "咦？")
        self.observe(brain, "Lab", "Meter", "", "没有看到。")
        self.assertFalse(reuse()[1]["reused_last_vision"])
        self.assertFalse(pool.vision_calls)
        self.assertNotIn("data:image/", json.dumps(pool.chat_calls))

    def test_inflight_abort_before_publish(self):
        app, _ = self.studio()
        brain, hub = app.agent_brain, app.realtime_hub
        def drop(action):
            def generate(_):
                self.now += 1
                action()
                return [{"lang": "zh", "ja": "", "zh": "未发布草稿", "emotion": "neutral"}]
            hub.update_sync_state({"screen_mode": "L3"})
            self.now += 1
            _, result = hub.handle_proactive_trigger(
                {"event_type": "visual_change", "screen_mode": "L3", "captured_at": self.now},
                generate_fn=generate)
            self.assertFalse(result["accepted"])
            self.assertFalse(hub._active_proactive_contexts)
            self.assertEqual(len(brain.proactive_memory), 0)
            self.assertFalse(brain.proactive_coalescer.pending_count())
        drop(lambda: hub.interrupt_active_turns())
        drop(lambda: hub.update_sync_state({"screen_mode": "L0"}))
        drop(brain.clear_proactive_memory)
        drop(lambda: brain.record_screen_perception({"permission_denied": True}))
        drop(lambda: brain.record_screen_perception({"invalidated": True}))

    def test_out_of_order_notices_and_stale_candidates(self):
        app, pool = self.studio()
        brain = app.agent_brain
        _, meta = brain.generate_proactive_segments({"event_type": "visual_change"}, llm_client_inst=app.llm_client)
        brain.clear_proactive_memory()
        self.assertFalse(brain.commit_proactive_utterance(memory_candidate=meta["proactive_memory_candidate"])["ok"])
        self.assertFalse(len(brain.proactive_memory))
        first = self.now
        self.now += 2
        brain.record_screen_perception({"captured_at": self.now, "ocr_text": "新窗口"})
        brain.record_screen_perception({"captured_at": first + 1, "invalidated": True})
        brain.record_screen_perception({"captured_at": first, "ocr_text": "旧窗口"})
        self.assertEqual(brain.get_latest_screen_perception()["ocr_text"], "新窗口")
        baseline_calls = len(pool.chat_calls)
        for mode, captured in (("L3", first), ("L1", self.now), ("L0", self.now)):
            app.realtime_hub.update_sync_state({"screen_mode": mode})
            _, raw = sequence(3)
            _, attachment = _invoke_json(app, "POST", "/api/attachments/stage", raw)
            _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                "event_type": "visual_change", "screen_mode": "L3", "attachment_id": attachment["attachment_id"],
                "captured_at": captured,
            })
            self.assertFalse(reply["accepted"])
            self.assertTrue(reply["discarded_attachment"])
        self.assertFalse(pool.vision_calls)
        self.assertEqual(len(pool.chat_calls), baseline_calls)

    def test_pure_repeated_question_is_not_replaced_or_invented_as_sight(self):
        app, pool = self.studio()
        question = {"lang": "zh", "ja": "", "zh": "啊，在看足球吗？", "emotion": "neutral"}
        pool._raw_chat_responder = lambda *_: json.dumps({"segments": [question]})
        for _ in range(2):
            self.now += 25
            _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                "event_type": "scene_switch", "app_name": "Window", "event_context": "测例背景",
            })
            self.assertEqual(reply["segments"][0]["zh"], question["zh"])
        records = app.agent_brain.proactive_memory.snapshot()
        self.assertEqual([r["spoken_zh"] for r in records], [question["zh"]] * 2)
        self.assertTrue(all(not r["visual_gist"] for r in records))

    def test_local_ocr_can_recover_a_renamed_activity_without_copying_ocr(self):
        for profile in ("gemini_flash", "deepseek"):
            with self.subTest(profile=profile):
                app, pool = self.studio(profile)
                self.observe(app.agent_brain, "Atlas", "Tab A", "双子星星图中出现陨石", "这颗真亮。")
                self.now += 25
                app.agent_brain.record_screen_perception({
                    "screen_mode": "L3", "frontmost_app": {"app_name": "Reader", "window_title": "Tab B"},
                    "ocr_text": "双子星 LOCAL_ONLY_217",
                })
                images, raw = sequence()
                _, att = _invoke_json(app, "POST", "/api/attachments/stage", raw)
                _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "event_type": "visual_change", "app_name": "Reader", "window_title": "Tab B",
                    "attachment_id": att["attachment_id"], "screen_mode": "L3",
                })
                self.assertTrue(reply["accepted"])
                packet, _ = direct_request(self, pool, profile, images)
                request = json.dumps(packet, ensure_ascii=False)
                self.assertEqual(request.count("陨石"), 1)
                self.assertNotIn("LOCAL_ONLY_217", request)

    def test_revoke_during_vision_prevents_later_chat_or_fallback(self):
        for profile in ("deepseek", "gemini_flash"):
            with self.subTest(profile=profile):
                app, pool = self.studio(profile)
                def revoke(*_):
                    self.now += 1
                    app.agent_brain.record_screen_perception({"invalidated": True})
                    return "已过期的结果"
                pool._vision_responder = pool._raw_chat_responder = revoke
                images, raw = sequence()
                _, att = _invoke_json(app, "POST", "/api/attachments/stage", raw)
                _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "event_type": "visual_change", "app_name": "Reader", "captured_at": self.now,
                    "attachment_id": att["attachment_id"], "screen_mode": "L3",
                })
                self.assertFalse(reply["accepted"])
                direct_request(self, pool, profile, images)
                self.assertFalse(len(app.agent_brain.proactive_memory))
