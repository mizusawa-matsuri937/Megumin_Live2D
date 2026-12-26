"""Continuity beyond recent frames. Synthetic data and isolated databases only."""
import importlib
import json
import unittest
from unittest import mock

from suite_activity_memory import ActivityMemoryTests as _Fixture
from suite_archive_perf import isolated
from suite_l3_play import sequence
from suite_task13_perf_token_and_l4_voice import _invoke_json

activity = importlib.import_module("activity_memory")
fixture = _Fixture.studio
del _Fixture


class Continuity(unittest.TestCase):
    def setUp(self):
        self.app, self.pool = fixture(self)
        self.brain = self.app.agent_brain

    def delta(self, title, notes, *, topic="石桥旅社", gist="出门", silent=True):
        self.now += 1
        candidate = dict(generation=self.brain._proactive_clear_gen, app_name="View", screen_mode="L3",
                         window_title=title, visual_gist=gist, continuity={"topic": topic, "notes": notes})
        if silent:
            return self.brain.commit_silent_observation(candidate, now_ts=self.now)
        return self.brain.commit_proactive_utterance(
            memory_candidate=candidate, utterance_id=str(self.now), created_at=self.now,
            segments=[dict(lang="zh", ja="", zh="我猜是厨师。", emotion="neutral")])

    def trigger(self, title, obj):
        self.now += 1
        self.pool._raw_chat_responder = lambda *_: json.dumps(obj, ensure_ascii=False)
        _, staged = _invoke_json(self.app, "POST", "/api/attachments/stage", sequence(3)[1])
        initial = len(self.pool.chat_calls)
        status, answer = _invoke_json(self.app, "POST", "/api/proactive/trigger", dict(
            attachment_id=staged["attachment_id"], screen_mode="L3", event_type="visual_change",
            app_name="View", window_title=title, captured_at=self.now))
        self.assertEqual(status, 200)
        self.assertEqual(len(self.pool.chat_calls), initial + 1)
        self.assertFalse(self.pool.vision_calls)
        self.assertEqual(answer.get("skip_reason"), "observed")
        self.assertNotIn("continuity", answer)
        return json.dumps(self.pool.chat_calls[-1]["payload"], ensure_ascii=False)

    def test_silent_cross_chapter_retrieval_and_chat_even_without_an_update(self):
        self.trigger("石桥旅社 • 01", dict(segments=[], visual_gist="两人告别",
                     continuity=dict(topic="石桥旅社", notes={"阿柠":"左眼有泪痣，约好周末还琴","琴盒":"放在衣柜底"})))
        for i in range(70):
            self.now += 60
            self.delta("工作草稿", {}, topic="涂鸦", gist=f"枝叶{i}")
        self.assertEqual(len(self.brain.proactive_memory), 8)
        self.assertFalse(self.app.memory_store.get_history())
        self.assertFalse(self.brain.proactive_coalescer.pending_count())
        prompt = self.trigger("石桥旅社 • 04", dict(segments=[], visual_gist="一张侧脸"))
        for fact in ("阿柠", "泪痣", "衣柜底"):
            self.assertEqual(prompt.count(fact), 1)
        self.assertNotIn("枝叶", prompt)
        context = self.brain.build_recent_proactive_chat_context(user_text="之前放哪了来着？")
        self.assertIn("衣柜底", context)
        self.assertNotIn("惠惠说", context)
        self.assertNotIn("continuity", str(self.brain.proactive_memory.snapshot()))
        self.assertNotIn("衣柜底", self.trigger("另一个新标题", dict(segments=[], visual_gist="一片湖")))

    def test_same_name_different_works_update_and_user_correction(self):
        self.delta("石桥旅社 1", {"阿柠":"橙衣导游"})
        self.delta("石桥旅社 2", {"阿柠":"蓝帽店主"})
        self.delta("船舶史", {"阿柠":"红色拖船"}, topic="船舶史")
        for text in ["石桥旅社的阿柠其实是店长的妹妹。", "晚好", "听我说", "在吗", "休息一下"]:
            self.app.memory_store.append_turn(text, [dict(ja="", zh="我猜是厨师。", lang="zh", emotion="happy")])
        text = self.trigger("石桥旅社 8", dict(segments=[], visual_gist="背影"))
        self.assertIn("蓝帽店主", text)
        self.assertIn("店长的妹妹", text)
        for wrong in ("厨师", "橙衣导游", "红色拖船", "休息一下"):
            self.assertNotIn(wrong, text)
        context = self.brain.build_recent_proactive_chat_context(user_text="船舶史的阿柠呢？")
        self.assertIn("红色拖船", context)
        self.assertNotIn("蓝帽店主", context)

    def test_ocr_used_only_as_local_retrieval_key(self):
        self.delta("旧名字", {"徽记":"灰绿花纹"})
        self.brain.record_screen_perception(dict(screen_mode="L3", frontmost_app={
            "app_name":"View","window_title":"新标题"}, ocr_text="石桥旅社 LOCAL_ONLY_885"))
        msg = self.trigger("新标题", dict(segments=[], visual_gist="走廊"))
        self.assertIn("灰绿花纹", msg)
        self.assertNotIn("LOCAL_ONLY", msg)

    def test_same_window_distinct_works_and_targeted_reply(self):
        self.delta("相同窗口", {"米洛":"拿橡木盾的守卫"}, topic="林地", silent=False)
        older = str(self.now)
        self.delta("相同窗口", {"米洛":"提灯的信使"}, topic="海上", gist="明灯")
        recent = self.brain.build_recent_proactive_chat_context(user_text="米洛呢？")
        self.assertIn("信使", recent)
        self.assertNotIn("守卫", recent)
        reply = self.brain.build_recent_proactive_chat_context(user_text="他是谁？", exclude_id=older)
        self.assertIn("守卫", reply)
        self.assertNotIn("信使", reply)
        self.assertNotIn("厨师", reply)
        self.now += 1900
        self.assertFalse(self.brain.build_recent_proactive_chat_context(user_text="米洛"))
        self.assertIn("守卫", self.brain.build_recent_proactive_chat_context(user_text="拿橡木盾的是谁"))

    def test_recurring_subject_survives_many_one_off_events(self):
        self.delta("旅社", {"火羽":"银色外套、耳朵有缺口"})
        for i in range(activity.MAX_NOTES + 8):
            self.delta("旅社", {str(i)+"扇窗":"普通的窗户旁边有一条路"}, gist="火羽走向远方")
        self.assertIn("耳朵有缺口", self.brain.build_recent_proactive_chat_context(user_text="还记得吗？"))

    def test_clear_expiry_and_stale_candidate(self):
        self.delta("内容", {"蓝灯":"桥下水道"})
        self.now += activity.IDLE_TTL + 1
        self.brain.activity_memory._expire(self.now)
        self.assertFalse(self.brain.activity_memory.activities)
        self.assertFalse(self.brain.build_recent_proactive_chat_context(user_text=""))
        self.assertIn("桥下水道", self.brain.build_recent_proactive_chat_context(user_text="石桥旅社"))
        self.delta("内容", {"蓝灯":"桥下水道"})
        prior = self.brain._proactive_clear_gen
        self.brain.clear_runtime_state(scope="session")
        self.assertFalse(self.brain.commit_silent_observation(dict(generation=prior, screen_mode="L3",
            visual_gist="草稿", continuity={"topic":"石桥旅社", "notes":{"蓝灯":"旧值"}}))["ok"])
        self.assertFalse(self.brain.activity_memory.activities)
        ctx = self.brain.build_recent_proactive_chat_context(user_text="石桥旅社")
        self.assertIn("桥下水道", ctx)
        self.assertNotIn("旧值", ctx)
        self.brain.clear_runtime_state(scope="all")
        self.assertFalse(self.brain.build_recent_proactive_chat_context(user_text="石桥旅社"))

    def test_private_fields_and_rolling_limits(self):
        self.delta("标签", {"stolen":"data:image/jpeg;base64,"+"X"*100, "tmp":"/Users/never",
                         "token":"Bearer dummy-isolated-test-value", "正常":"袖口金边", "bad": ["untrusted"]})
        ctx = self.brain.build_recent_proactive_chat_context(user_text="石桥旅社")
        self.assertIn("袖口金边", ctx)
        for bad in ("data:image", "Users", "Bearer", "untrusted"):
            self.assertNotIn(bad, ctx)
        for i in range(activity.MAX_NOTES + 6):
            self.delta("标签", {str(i)+"号":"在花园里散步"*12})
        card = self.brain.activity_memory.find(now=self.now, query="石桥旅社", chat=True)
        self.assertLessEqual(len(card.notes), activity.MAX_NOTES)
        rendered = card.render("15号在哪里")
        self.assertIn("15号", rendered)
        self.assertLessEqual(len(rendered), activity.MAX_CONTEXT)
        for i in range(activity.MAX_ACTIVITIES + 4):
            self.delta(str(i), {"代号":"青铜"}, topic="工坊"+str(i))
        self.assertLessEqual(len(self.brain.activity_memory.activities), activity.MAX_ACTIVITIES)

    def test_only_published_delta_reaches_coalescer(self):
        self.delta("石桥旅社 1", {"密室":"无声线索"})
        self.delta("石桥旅社 1", {"指针":"公开线索"}, silent=False)
        with mock.patch.object(self.app.memory_consolidator, "enqueue_turn_archive") as archive:
            self.brain.flush_pending_proactive_episodes(force=True)
        user = archive.call_args.kwargs["user_text"]
        self.assertIn("公开线索", user)
        self.assertNotIn("无声线索", user)
        self.assertNotIn("石桥旅社 1", user)

    def test_declined_capture_allows_recall_but_blocks_live_claims(self):
        guard = importlib.import_module("agent_brain")._guard_screen_blind_segments
        historical = [dict(ja="", zh="上个月一起看到的风车是蓝的。", lang="zh")]
        self.assertEqual(guard(historical, blind_reason="user_declined"), (historical, False))
        for text in ("我看到了你的屏幕。", "我现在看见的标题很有趣。", "屏幕上有一座塔。",
                     "过去看到的风车是蓝的，现在看到的是白色。"):
            self.assertTrue(guard([dict(zh=text)], blind_reason="user_declined")[1])

    def test_episode_lookup_uses_subject_not_generic_app(self):
        with isolated(1) as db:
            ctx = db.build_turn_memory_context("Viewer", activity_query="观星小组 望远镜 星团")
            self.assertIn("观测笔记", ctx)
            self.assertNotIn("观测笔记", db.build_turn_memory_context("Viewer"))
