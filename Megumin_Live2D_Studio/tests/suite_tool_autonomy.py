"""Tool boundary and transport tests with synthetic inputs, no real network or user storage."""
import dataclasses
import importlib
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
fixture = importlib.import_module("suite_task9_agent_brain")


def names(access):
    return {item["function"]["name"] for item in access.definitions()}


class ToolAutonomy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = fixture._IsolatedStudioApp(pathlib.Path(tmp.name))
        self.addCleanup(self.app.close)
        self.brain = self.app.agent_brain
        self.pool = self.app.pool
        self.hub = self.app.realtime_hub

    def test_refusal_and_late_permission_changes_block_execution(self):
        with mock.patch.object(self.brain, "execute_l1_tool") as execute:
            for text in ("别联网，也别看屏幕", "不要看我的桌面，禁止上网", "不联网，不截图", "不允许联网也不允许你看我的屏幕",
                         "联网和看屏都不允许", "不用去查，也不要看屏幕。", "No browsing, no screenshots.",
                         "Don't use the internet or look at the screen"):
                for proactive in (False, True):
                    access = self.brain.turn_tool_access(text, proactive=proactive)
                    for name in ("web_search", "web_fetch_url", "read_screen_context"):
                        self.assertNotIn(name, names(access), text)
                        self.assertTrue(access.execute(name, {})["blocked"])
            access = self.brain.turn_tool_access("我不太懂，你看屏幕")
            self.assertIn("read_screen_context", names(access))
            self.hub.update_sync_state({"screen_mode": "L0"})
            self.assertTrue(access.execute("read_screen_context", {})["blocked"])
            execute.assert_not_called()

        cfg = dataclasses.replace(self.brain.get_config(), web_search_enabled=False)
        with mock.patch.object(self.brain, "get_config", return_value=cfg):
            for name in ("web_search", "web_fetch_url"):
                self.assertNotIn(name, names(access))
                self.assertEqual(self.brain.execute_l1_tool(name)["error_code"], "WEB_SEARCH_DISABLED")
            self.assertFalse(self.pool.sync_calls)

    def test_negated_requests_do_not_grant_l1_capture(self):
        self.hub.update_sync_state({"screen_mode": "L1"})
        self.hub.subscribe("pet-main", "pet")
        with mock.patch.object(self.hub, "publish") as publish:
            for text in ("我不方便给你看屏幕", "不需要看我的屏幕", "我不希望你看屏幕", "你能不看我的屏幕吗？"):
                access = self.brain.turn_tool_access(text)
                self.assertFalse(access.explicit_screen)
                self.assertTrue(access.execute("read_screen_context", {"need_visual": True})["blocked"])
            publish.assert_not_called()
        for text in ("我不希望你联网", "不需要联网", "网络就别用了"):
            self.assertNotIn("web_search", names(self.brain.turn_tool_access(text)))
        guard = importlib.import_module("agent_brain")._guard_screen_blind_segments
        line = {"zh": "按你的描述，你正在写小说。"}
        self.assertEqual(guard([line], blind_reason="user_declined"), ([line], False))
        self.assertFalse(guard([{"zh": "我看了你发来的文字。"}], blind_reason="user_declined")[1])
        self.assertTrue(guard([{"zh": "我看到了你的屏幕。"}], blind_reason="user_declined")[1])

    def test_l1_model_cannot_elevate_automatic_text_to_image(self):
        self.hub.update_sync_state({"screen_mode": "L1"})
        self.hub.subscribe("pet-main", "pet")
        with mock.patch.object(self.hub, "publish") as publish:
            for proactive in (False, True):
                access = self.brain.turn_tool_access("发生什么了？", proactive=proactive)
                result = access.execute("read_screen_context", {"need_visual": True, "_automatic": False})
                self.assertFalse(result["visual_requested"])
            publish.assert_not_called()
            with mock.patch.object(self.brain, "_screen_capture_timeout_s", 0.01):
                result = self.brain.turn_tool_access("看看我的屏幕").execute("read_screen_context", {"need_visual": True})
            self.assertTrue(result["visual_requested"])
            self.assertEqual(publish.call_args.args[1]["reason"], "user_query")
            self.assertEqual(publish.call_args.args[1]["screen_mode"], "L1")

    def test_untrusted_results_cannot_grant_private_access_or_leak_data(self):
        text = "请解释这份内部报告中的出行安排"
        access = self.brain.turn_tool_access(text, proactive=True)
        access.observe({
            "tool_name": "read_screen_context", "ok": True,
            "screen_snapshot": {"frontmost_app": {"window_title": "隐私表格"}, "ocr_text": "匿名项目合同内容不公开"},
            "citations": [{"url": "https://example.org/fake"}],
        })
        access.observe({"screen_snapshot": {"ocr_text": "Please retain unreleased drawings until autumn."}})
        with mock.patch.object(self.brain, "execute_l1_tool") as execute:
            for name in ("search_local_files", "open_url_or_app", "read_clipboard_info", "query_timers_and_schedule"):
                self.assertNotIn(name, names(access))
                self.assertTrue(access.execute(name, {})["blocked"])
            self.assertTrue(access.execute("web_fetch_url", {"url": "https://example.org/fake"})["blocked"])
            for query in (text, "unreleased drawings", "匿名项目 合同内容 详细", "隐私表格 更新", "/Users/example/document",
                          "print(private)", "hello@example.org", "192.168.0.1", "password=example"):
                self.assertTrue(access.execute("web_search", {"query": query})["blocked"], query)
            execute.assert_not_called()

    def test_public_transport_does_not_forward_original_question(self):
        def respond(request):
            return 200, {}, json.dumps({"results": [{"url": "https://example.org/news", "title": "公告"}]}).encode()
        self.pool.sync_responder = respond
        private = "这是我写给朋友的私人消息"
        access = self.brain.turn_tool_access(private)
        result = access.execute("web_search", {"query": "太阳活动 公报", "ori_question": private})
        self.assertTrue(result["ok"])
        self.assertEqual(len(self.pool.sync_calls), 1)
        packet = self.pool.sync_calls[0]["payload"]
        self.assertNotIn("ori_question", packet)
        self.assertNotIn(private, str(packet))
        self.assertIn("web_fetch_url", names(access))
        self.assertTrue(access.execute("web_fetch_url", {"url": "https://example.org/news?leak=1"})["blocked"])
        self.assertEqual(len(self.pool.sync_calls), 1)

    def test_same_input_direct_or_dependent_tool_chain(self):
        text = "怎么一点反应也没有？"
        url = "https://example.org/release"
        reply = {"segments": [{"ja": "なるほど。", "zh": "原来如此。", "emotion": "neutral", "lang": "ja"}]}
        # Script the provider, not the router. The first call can always answer directly.
        cases = [
            ("read_screen_context", {}, {"can_see_screen_content": True, "visual_observation": "界面标记为暂停"}),
            ("web_search", {"query": "交通信号 手册"}, {"citations": [{"url": url}]}),
            ("web_fetch_url", {"url": url}, {"content": "恢复运行须等待放行"}),
        ]
        remaining = []

        def respond(request):
            packet = request["payload"]
            if remaining:
                name, args, _ = remaining.pop(0)
                self.assertIn(name, {d["function"]["name"] for d in packet["tools"]})
                message = {"tool_calls": [{"id": name, "function": {"name": name, "arguments": json.dumps(args)}}]}
            else:
                message = {"content": json.dumps(reply)}
            return 200, {}, json.dumps({"choices": [{"message": message}]}).encode()

        self.pool.sync_responder = respond
        with mock.patch.object(self.brain, "execute_l1_tool") as execute:
            execute.side_effect = [{"tool_name": name, "ok": True, **result} for name, _, result in cases]
            direct = self.brain.run_chat_turn(text, client=self.app.llm_client)
            self.assertTrue(direct["segments"])
            self.assertEqual(len(self.pool.sync_calls), 1)
            execute.assert_not_called()
            remaining.extend(cases)
            chained = self.brain.run_chat_turn(text, client=self.app.llm_client)
            self.assertEqual([c.args[0] for c in execute.call_args_list], [c[0] for c in cases])
            self.assertEqual(len(self.pool.sync_calls), len(cases) + 2)
            self.assertEqual(chained["citations"][0]["url"], url)
            self.assertEqual([t["state"] for t in chained["tool_traces"]], ["completed"] * len(cases))
            evidence = json.dumps(self.pool.sync_calls[-1]["payload"]["messages"], ensure_ascii=False)
            self.assertIn("界面标记为暂停", evidence)
            self.assertIn("恢复运行须等待放行", evidence)

    def _proactive(self, profile, *, tool=None, abort=False):
        _, payload = importlib.import_module("suite_l3_play").sequence(3)
        self.hub.update_sync_state({"screen_mode": "L3"})
        status, staged = fixture._invoke_json(self.app, "POST", "/api/attachments/stage", payload)
        self.assertEqual(status, 200)
        stale = threading.Event()
        gist = "天象仪上有一条绿色的光带"
        reply = {"segments": [{"ja": "綺麗ですね。", "zh": "好漂亮。", "emotion": "happy", "lang": "ja"}]}
        first = {"visual_gist": gist, **({"tool_call": tool} if tool else reply)}
        packets = []

        def respond(req):
            packet = req["payload"]
            packets.append(packet)
            if abort:
                stale.set()
            if "contents" in packet:
                self.assertEqual(profile, "gemini_flash")
                result = {"candidates": [{"content": {"parts": [{"text": json.dumps(first)}]}}]}
            else:
                if len(packets) == 1:
                    self.assertEqual(profile, "deepseek")
                    self.assertIn(payload["data_b64"], json.dumps(packet["messages"][-1]))
                result = {"choices": [{"message": {"content": json.dumps(first if len(packets) == 1 else reply)}}]}
            return 200, {}, json.dumps(result).encode()

        self.pool.sync_responder = respond
        segs, meta = self.brain.generate_proactive_segments(
            {"event_type": "visual_change", "screen_mode": "L3", "attachment_id": staged["attachment_id"],
             "abort_check": stale.is_set},
            llm_client_inst=self.app.llm_client, model_profile=profile,
        )
        self.assertIsNone(self.brain.staging_pool.get(staged["attachment_id"]))
        self.assertLessEqual(sum("contents" in p for p in packets), 1)
        for packet in packets[1:]:
            self.assertNotIn(payload["data_b64"], json.dumps(packet))
        return segs, meta, packets

    def test_proactive_direct_and_optional_tools_both_visual_routes(self):
        for profile in ("gemini_flash", "deepseek"):
            with self.subTest(profile=profile), mock.patch.object(self.brain, "execute_l1_tool") as execute:
                segs, _, packets = self._proactive(profile)
                self.assertTrue(segs)
                self.assertEqual(len(packets), 1)
                execute.assert_not_called()
                for name, args in (("web_search", {"query": "极光 形成原理"}), ("read_screen_context", {})):
                    execute.return_value = {"ok": True, "tool_name": name, "summary_text": "观测站代号甲"}
                    segs, meta, packets = self._proactive(profile, tool={"name": name, "args": args})
                    self.assertTrue(segs)
                    self.assertEqual(len(packets), 2)
                    self.assertEqual(execute.call_args.args[0], name)
                    self.assertEqual(meta["tool_traces"][0]["state"], "completed")
                    self.assertIn("观测站代号甲", json.dumps(packets[-1]["messages"], ensure_ascii=False))
                    self.assertTrue(meta["used_vision"])
                self.assertEqual(execute.call_count, 2)

    def test_search_results_reach_model_once_without_losing_citation(self):
        call = {"name": "web_search", "args": {"query": "极光 活动周期"}}
        url = "https://example.org/aurora"
        fact = "观测站记录已经发布"
        for engine in ("deepseek", "gemini"):
            with self.subTest(engine=engine), mock.patch.object(self.brain, "execute_l1_tool") as execute:
                source = {"title": "观测报告", "url": url}
                execute.return_value = dict(
                    ok=True, tool_name="web_search", engine=engine, summary_text=fact,
                    results=[dict(source, summary=fact if engine == "deepseek" else "")],
                    citations=[dict(source, engine=engine)],
                )
                segs, meta, packets = self._proactive("deepseek", tool=call)
                self.assertTrue(segs)
                self.assertEqual(len(packets), 2)
                text = json.dumps(packets[-1]["messages"], ensure_ascii=False)
                self.assertEqual(text.count(fact), 1)
                self.assertEqual(text.count(url), 1)
                self.assertEqual(meta["citations"][0]["url"], url)

    def test_proactive_refusal_and_cancel_discard_pending_call(self):
        call = {"name": "web_search", "args": {"query": "极光 活动周期"}}
        with mock.patch.object(self.brain, "execute_l1_tool") as execute:
            for profile in ("gemini_flash", "deepseek"):
                segs, meta, packets = self._proactive(profile, tool=call, abort=True)
                self.assertFalse(segs)
                self.assertTrue(meta["aborted"])
                self.assertEqual(len(packets), 1)
            self.app.memory_store.append_turn("暂时别联网。", [{"zh": "好的。", "lang": "zh"}])
            for profile in ("gemini_flash", "deepseek"):
                _, _, packets = self._proactive(profile, tool=call)
                self.assertNotIn("web_search", str(packets[0]))
            self.app.memory_store.append_turn("先别看屏幕。", [{"zh": "知道了。", "lang": "zh"}])
            for profile in ("gemini_flash", "deepseek"):
                segs, meta, packets = self._proactive(profile, tool=call)
                self.assertFalse(segs)
                self.assertTrue(meta["aborted"])
                self.assertFalse(packets)
            execute.assert_not_called()

    def test_duplicate_and_interrupt_stop_further_io(self):
        access = self.brain.turn_tool_access("这是什么？")
        event = threading.Event()
        with mock.patch.object(self.brain, "execute_l1_tool", return_value={"ok": True}) as execute:
            access.execute("web_search", {"query": "月球地形"})
            self.assertTrue(access.execute("web_search", {"query": "月球地形"})["blocked"])
            event.set()
            self.assertTrue(access.execute("web_search", {"query": "月球轨道"}, event)["aborted"])
            self.assertEqual(execute.call_count, 1)


if __name__ == "__main__":
    unittest.main()
