"""Offline protocol coverage without putting demonstration dialogue in the live prompt."""

import json

import llm_client


def protocol_replies():
    # Existing mock provider covers short, sustained, mixed, bilingual and costume turns.
    for request in ("简短", "陪陪我", "多段", "空蓝", "早安", "说中文", "换成冬装"):
        segments, action = llm_client.generate_mock_costume_turn(request)
        reply = {"segments": segments}
        if action is not None:
            reply["costume_action"] = action
        yield json.dumps(reply, ensure_ascii=False)


def check_protocol(test, persona):
    for field in ("segments", "lang", "ja", "zh", "emotion", "intensity", "flavor"):
        test.assertIn(field, persona)
    for enum in (llm_client.VALID_EMOTIONS, llm_client.VALID_INTENSITIES, llm_client.VALID_FLAVORS):
        for value in enum:
            test.assertIn(value, persona)
    # Changing the performance must leave both short and long lines intact.
    for emotion in llm_client.VALID_EMOTIONS:
        for ja, zh in (("本当に？", "真的吗？"), ("さっきの話、もう少し聞いてもいいですか。", "刚才的事，能再说说吗？")):
            line = dict(ja=ja, zh=zh, lang="ja", emotion=emotion)
            parsed, error = llm_client.parse_and_validate_segments(json.dumps({"segments": [line, line]}))
            test.assertEqual(error, "")
            test.assertEqual(parsed, [line, line])
