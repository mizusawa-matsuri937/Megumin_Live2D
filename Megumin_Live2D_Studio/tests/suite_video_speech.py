"""Long English speech has a small alphabet even without repetition."""
import unittest

from suite_l3_video_audio import worker_asr


class NaturalDialogue(unittest.TestCase):
    def test_english_character_diversity_does_not_limit_sentence_length(self):
        text = ("The driver said that we could take the early train instead of the night bus "
                "because the station is near the hotel and we still have time.")
        self.assertEqual(worker_asr.filter_asr_hallucination(text, language="en"), (text, None))
        self.assertEqual(worker_asr.filter_asr_hallucination(text), (text, None))

    def test_loops_and_outros_remain_filtered(self):
        for text in ("let me know " * 15, "and then it happened again " * 10,
                     "Thank you for watching! Please subscribe", "ha" * 35, "好的" * 18):
            with self.subTest(length=len(text)):
                result, reason = worker_asr.filter_asr_hallucination(text)
                self.assertEqual(result, "")
                self.assertIsNotNone(reason)

class QuietDialogue(unittest.TestCase):
    def test_quiet_speech_requires_both_gates(self):
        import array
        from suite_l3_video_audio import (
            _FakeSileroVAD, _FakeSenseVoiceModel, _make_speech_like_pcm16, _make_constant_tone_pcm16,
        )
        def scale(b, gain=0.03):
            a = array.array('h', b)
            return array.array('h', (round(x * gain) for x in a)).tobytes()
        quiet = scale(_make_speech_like_pcm16(1.6))
        self.assertLess(worker_asr.compute_rms_zcr(quiet)[0], worker_asr.PREGATE_MIN_RMS)
        for active, expected in (('positive', True), ('negative', False), ('off', False), ('degraded', False)):
            def load_vad(_):
                if active == 'degraded':
                    raise RuntimeError('unavailable')
                spans = [{"start": 0, "end": 1.4}] if active == 'positive' else []
                return _FakeSileroVAD(spans)
            model = _FakeSenseVoiceModel(lambda *_: {"text":"Take the train.", "language":"en"})
            w = worker_asr.ASRWorker(model_name='fake-sensevoice', vad_model_name=active,
                                     stt_loader=lambda _: model, vad_loader=load_vad, preload=False)
            try:
                for flat in [bytes(32000), scale(_make_constant_tone_pcm16(), 0.012), scale(_make_speech_like_pcm16(1.6), 0.012)]:
                    self.assertFalse(w.transcribe_sync(flat)[1]['speech'])
                self.assertEqual(w.transcribe_sync(quiet)[1]['speech'], expected, active)
            finally:
                w.shutdown()

    def test_neural_intervals_cannot_invent_voice_duration(self):
        spans = worker_asr._speech_intervals([
            {"start": 30, "end": 31}, {"start": -2, "end": -1},
            {"start": 0, "end": float("inf")}, {"start": 1, "end": 0.5},
            {"start": 0.14, "end": 0.26}, {"start": 0.1, "end": 0.23},
        ], 2)
        self.assertEqual(spans, [(0.1, 0.26)])
        self.assertLess(sum(end-start for start,end in spans), worker_asr.VAD_MIN_SPEECH_S)
        self.assertEqual(worker_asr._speech_intervals([{"start": 0.3, "end": 2.1}], 2), [(0.3, 2)])
