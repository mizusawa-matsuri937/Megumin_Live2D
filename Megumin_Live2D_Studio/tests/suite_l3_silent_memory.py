"""L3 observations can inform later turns, without becoming assistant speech."""
import json
import unittest
from unittest import mock

import suite_activity_memory as activity


class SilentMemory(unittest.TestCase):
    def setUp(self):
        self.app, self.pool = activity.ActivityMemoryTests.studio(self)
        self.brain = self.app.agent_brain

    def candidate(self, gist, **fields):
        return {
            "generation": self.brain._proactive_clear_gen,
            "screen_mode": "L3", "app_name": "Canvas", "category": "other",
            "window_title": "private-window-token", "visual_gist": gist,
            **fields,
        }

    def observe(self, gist, **fields):
        self.now += 1
        result = self.brain.commit_silent_observation(self.candidate(gist, **fields), now_ts=self.now)
        self.assertTrue(result["ok"])
        return result["entry"]

    def test_unspoken_evidence_only_no_audio_target_no_archive(self):
        hub = self.app.realtime_hub
        events = list(hub._replay_ring)
        with mock.patch.object(self.app.memory_consolidator, "enqueue_turn_archive") as archive:
            for i in range(10):
                entry = self.observe(f"格子 {i} Bearer secretstring", spoken_zh="未发布",
                                     data_b64="untrusted-pixels", utterance_id="not-a-reply")
                self.assertFalse(entry["utterance_id"] or entry["spoken_zh"])
            self.assertFalse(self.brain.proactive_coalescer.pending_count())
            self.assertFalse(self.brain.flush_pending_proactive_episodes(force=True)["flushed_batches"])
            archive.assert_not_called()
        self.assertEqual(self.app.memory_store.get_history(), [])
        self.assertEqual(list(hub._replay_ring), events)
        self.assertFalse(hub.peek_proactive_context("not-a-reply"))
        self.assertFalse(self.brain.mark_proactive_stitched(""))
        self.assertFalse(self.pool.vision_calls or self.pool.chat_calls)
        records = self.brain.proactive_memory.snapshot()
        self.assertEqual(len(records), 8)
        context = self.brain.build_recent_proactive_chat_context(user_text="格子？")
        self.assertIn("格子 9", context)
        for text in ("惠惠说", "未发布", "secretstring", "private-window-token", "untrusted-pixels"):
            self.assertNotIn(text, context + json.dumps(records, ensure_ascii=False))

    def test_activity_return_preserves_speech_and_observations_separately(self):
        self.brain.commit_proactive_utterance(
            utterance_id="real", memory_candidate=self.candidate("", spoken_zh="我选右边。"),
        )
        self.observe("两扇门")
        for _ in range(12):
            self.observe("两扇门")
        self.observe("草稿", window_title="other")
        other = self.brain.build_recent_proactive_chat_context(exclude_id="")
        self.assertIn("草稿", other)
        self.assertNotIn("两扇门", other)
        self.observe("右边的门打开")
        memory = self.brain.proactive_memory
        self.assertEqual(memory.get_prior_observations("canvas:other"), ["两扇门", "草稿", "右边的门打开"])
        context = self.brain.build_recent_proactive_chat_context()
        self.assertIn("两扇门", context)
        self.assertIn("右边的门打开", context)
        self.assertNotIn("草稿", context)
        self.assertEqual(context.count("我选右边。"), 1)
        self.assertNotIn("我选右边。", self.brain.build_recent_proactive_chat_context(exclude_id="real"))
        self.assertIsNone(memory.reusable_observation(self.now))

    def test_clear_expiry_and_ineligible_observations(self):
        self.observe("山脊")
        draft = self.candidate("河谷")
        self.assertEqual(self.brain.clear_proactive_memory()["cleared_rolling"], 1)
        self.assertFalse(self.brain.commit_silent_observation(draft)["ok"])
        for value in (self.candidate("  "), self.candidate("沙地", reused_last_vision=True),
                      self.candidate("塔", screen_mode="L0"), self.candidate(["invalid"])):
            self.assertFalse(self.brain.commit_silent_observation(value)["ok"])
        self.assertEqual(len(self.brain.proactive_memory), 0)
        self.observe("风塔")
        self.now += 1801
        self.assertEqual(self.brain.build_recent_proactive_chat_context(), "")
        self.assertEqual(len(self.brain.proactive_memory), 0)
