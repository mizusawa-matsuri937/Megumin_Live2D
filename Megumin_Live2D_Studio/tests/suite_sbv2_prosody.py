"""Speech-only Japanese rules plus a real offline Open JTalk/JP-Extra integration test."""
import csv
import importlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

STUDIO = Path(__file__).resolve().parents[1]
VENV = STUDIO / ".venv_sbv2"
sys.path.insert(0, str(STUDIO.parent / "Megumin_SBV2_JP"))
prosody = importlib.import_module("sbv2_prosody")


class TextRules(unittest.TestCase):
    def test_punctuation(self):
        clean = prosody.preprocess_japanese_text
        for dots in ("…", "……", "………", "...", "......", "・・・"):
            with self.subTest(dots=dots):
                self.assertEqual(clean("「" + dots + "そうですね"), "そうですね")
                self.assertEqual(clean("待って" + dots + "ください"), "待って、ください")
                self.assertEqual(clean("そう" + dots + "。"), "そう。")
                self.assertEqual(clean("そう" + dots + "？"), "そう?")
                self.assertEqual(clean("そう" + dots + "！"), "そう!")
                self.assertEqual(clean("そう" + dots + "、あれ"), "そう、あれ")
        for tilde in "～〜~":
            self.assertEqual(clean("コーヒーですね" + tilde), "コーヒーですね")
            self.assertEqual(clean("3" + tilde + "5人"), "3から5人")
        self.assertEqual(clean("3.14円"), "3.14円")
        self.assertEqual(clean("……￥500"), "¥500")

    def test_speech_presence(self):
        for raw in ("", "　", "「……！？｣", "……～……", "ー", "🎵✨", "、…？。", "..."):
            self.assertFalse(prosody.has_speech(raw))
            self.assertEqual(prosody.preprocess_japanese_text(raw), "")
        for raw in ("①", "㍻", "ﾒｸﾞﾐﾝ", "はあ", "３", "ＯＫ"):
            self.assertTrue(prosody.has_speech(raw))
            self.assertTrue(prosody.preprocess_japanese_text(raw))

    def test_first_person_and_compounds(self):
        clean = prosody.preprocess_japanese_text
        for particle in ("は", "を", "に", "の", "こそ"):
            for context in ("", "聞け、", "その時も", "今こそ"):
                self.assertEqual(clean(context + "我" + particle), context + "われ" + particle)
            for prefix in ("怪", "自", "無", "忘", "大"):
                word = prefix + "我" + particle
                self.assertEqual(clean(word), word)
        unchanged = "我が名は、我が力と我々の誇り、我らに任せよ。"
        self.assertEqual(clean(unchanged), unchanged)

    def test_dictionary_coverage_and_accent(self):
        with (STUDIO / "dict_data/megumin.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        by_word = {row[0]: row for row in rows}
        self.assertEqual(len(rows), len(by_word))
        self.assertTrue((set(prosody.READINGS) - {"蒼穹", "深紅"}) <= set(by_word))
        for row in rows:
            self.assertEqual(len(row), 15)
            self.assertEqual(row[12], prosody.READINGS[row[0]])
            nucleus, size = map(int, row[13].split("/"))
            self.assertTrue(0 <= nucleus <= size and size > 0)
        self.assertEqual(by_word["めぐみん"][4:6], ["名詞", "固有名詞"])
        self.assertEqual(by_word["ゆんゆん"][13], "1/4")
        self.assertEqual(by_word["紅魔の里"][12], "コウマノサト")
        self.assertEqual(by_word["お頭"][12], "オカシラ")

    def test_protected_nucleus_and_boundary(self):
        nodes = [dict(string=s, chain_flag=c, acc=a, mora_size=m) for s, c, a, m in (
            ("今", -1, 1, 2), ("ゆんゆん", 0, 1, 4), ("の", 1, 0, 1),
            ("話", 0, 3, 3), ("です", 1, 1, 2))]
        changed = [dict(n, chain_flag=1, acc=0) for n in nodes]
        protected = prosody._protect_phrases(nodes, changed)
        self.assertEqual(protected[1:3], nodes[1:3])
        self.assertEqual(protected[3]["chain_flag"], 0)
        self.assertEqual(protected[3]["acc"], 0)

    @unittest.skipUnless((VENV / "bin/python").is_file() and (VENV / "bert").is_dir(),
                         "Local SBV2 assets required")
    def test_offline_frontend(self):
        # The gateway test interpreter deliberately has no torch or pyopenjtalk.
        proc = subprocess.run([str(VENV / "bin/python"), "-B", __file__, "--offline"],
                              env=dict(os.environ, HF_HUB_OFFLINE="1", SBV2_USE_MARINE="0"),
                              capture_output=True, text=True, timeout=90)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-2000:])
        self.assertNotIn("First mora should not be short pause", proc.stdout + proc.stderr)


def check_offline():
    engine = importlib.import_module("sbv2_engine")
    assert engine.prepare_dictionary() == prosody.READINGS
    jt = importlib.import_module("pyopenjtalk")
    nlp = importlib.import_module("style_bert_vits2.nlp")
    g2p = importlib.import_module("style_bert_vits2.nlp.japanese.g2p")
    jp = importlib.import_module("style_bert_vits2.constants").Languages.JP
    tokenizer = nlp.bert_models.load_tokenizer(jp, str(engine.BERT))

    for text, word, expected in [
        ("知らないんです", "ん", 1), ("できるんですよ", "ん", 1),
        ("行ったんですか", "ん", 1), ("いつもみたいな", "みたい", 1),
        ("何という", "いう", 1), ("なんという", "いう", 1),
        ("紅魔族随一", "随一", 0), ("そう、みたいな", "みたい", 0),
    ]:
        before = jt.run_frontend(text)
        after = prosody.adjust_njd(before)
        assert next(n["chain_flag"] for n in after if n["string"] == word) == expected
        if word == "随一":
            assert before[0]["acc"] == 6 and after[0]["acc"] == 3
        for a, b in zip(before, after, strict=True):
            assert all(a[k] == b[k] for k in a if k not in ("chain_flag", "acc"))
        norm, phones, tones, counts = prosody.frontend("……" + text + "……。")
        assert norm == text.replace("、", ",") + "."
        raw_phones, raw_tones, raw_counts = g2p.g2p(norm)
        assert raw_tones == prosody._label_tones(jt.make_label(jt.run_frontend(norm)), phones)
        assert phones == raw_phones and counts == raw_counts
        japanese = "".join(g2p.text_to_sep_kata(norm, raise_yomi_error=False)[0])
        assert len(tokenizer(japanese)["input_ids"]) == len(counts)
        assert len(phones) == sum(counts) == len(tones)
    text = "ゆんゆんと二人で出かけるのが、そんなに珍しいんですか？"
    reference = prosody.frontend(text)
    with mock.patch.dict(os.environ, SBV2_USE_MARINE="1"), mock.patch.object(
            prosody, "_predict", side_effect=ImportError) as predict:
        diagnostics = {}
        assert prosody.frontend(text, use_marine=False, diagnostics=diagnostics) == reference
        predict.assert_not_called()
        assert diagnostics["marine_ms"] == 0
        assert prosody.frontend(text, diagnostics=diagnostics) == reference
        assert not diagnostics["marine_used"] and diagnostics["marine_error"] == "ImportError"
    if prosody._MARINE.joinpath("model.pth").is_file() and importlib.util.find_spec("marine"):
        d = {}
        norm, phones, tones, counts = prosody.frontend(text, use_marine=True, diagnostics=d)
        assert d["marine_used"] and d["marine_ms"] > 0 and d["marine_error"] is None
        assert d["marine_cpu_ms"] > 0 and d["rule_hl"] == "".join("LH"[v] for v in reference[2])
        assert d["changed_phones"] == [i for i, v in enumerate(tones) if v != reference[2][i]]
        assert (norm, phones, counts) == (reference[0], reference[1], reference[3])
        assert tones[:7] == reference[2][:7] and len(d["hl"]) == len(phones)


if __name__ == "__main__":
    if "--offline" in sys.argv:
        check_offline()
    else:
        unittest.main()
