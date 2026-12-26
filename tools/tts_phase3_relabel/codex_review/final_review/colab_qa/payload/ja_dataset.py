"""Single-speaker specialisation of the pinned TTSDataset, appended by setup_training."""
import random
from pathlib import Path


class JapaneseDataset(TTSDataset):
    def __init__(self, rows, processor, config, dropout=0.0, seed=42):
        super().__init__(rows, processor, config)
        if not 0 <= dropout <= 1:
            raise ValueError("empty_instruct_prob must be in [0,1]")
        self.dropout = dropout
        self.rng = random.Random(seed)
        refs = {r["ref_audio"] for r in rows}
        if len(refs) != 1 or Path(next(iter(refs))).name != "NEW_218.wav":
            raise ValueError("Use the shared NEW_218.wav reference")
        self.ref_path = next(iter(refs))
        self._ref_mel = None
        assert config.talker_config.codec_language_id["japanese"] == 2058

    def reference_mel(self):
        if self._ref_mel is None:
            wav, sr = self._load_audio_to_np(self.ref_path)
            self._ref_mel = self.extract_mels(wav, sr)
        return self._ref_mel

    def __getitem__(self, idx):
        row = self.data_list[idx]
        assert row["language"] == "Japanese" and row["speaker"] == "megumin"
        instr = row.get("instruct")
        if self.dropout and self.rng.random() < self.dropout:
            instr = ""
        instruction = (self._tokenize_texts(self._build_instruct_text(instr))
                       if instr else torch.empty((1, 0), dtype=torch.long))
        # Keep the three assistant role tokens separate from the optional user turn.
        text_ids = self._tokenize_texts(self._build_assistant_text(row["text"]))[:, :-5]
        codes = torch.as_tensor(row["audio_codes"], dtype=torch.long)
        assert codes.ndim == 2 and codes.size(1) == 16 and codes.size(0) > 0
        return dict(instruction=instruction, text_ids=text_ids, audio_codes=codes)

    def collate_fn(self, batch):
        # Right padding supports different instruction lengths, including zero, per row.
        cfg, tc = self.config, self.config.talker_config
        lengths = [r["instruction"].numel()+9+r["text_ids"].numel()+len(r["audio_codes"]) for r in batch]
        shape = (len(batch), max(lengths))
        text = torch.zeros(shape, dtype=torch.long)
        codec = torch.zeros_like(text)
        labels = torch.full_like(text, -100)
        codes = torch.zeros((*shape, 16), dtype=torch.long)
        codec_on = torch.zeros(shape, dtype=torch.bool)
        frames = torch.zeros_like(codec_on)
        attention = torch.arange(shape[1])[None, :] < torch.tensor(lengths)[:, None]
        for i, r in enumerate(batch):
            instr, ids, audio = r["instruction"][0], r["text_ids"][0], r["audio_codes"]
            n = len(instr)
            end = n + 9 + len(ids) - 3
            start = end + 2
            stop = start + len(audio)
            assert stop + 1 == lengths[i]
            text[i, :n] = instr
            text[i, n:n+3] = ids[:3]
            text[i, n+3:n+8] = cfg.tts_pad_token_id
            text[i, n+8] = cfg.tts_bos_token_id
            text[i, n+9:end] = ids[3:]
            text[i, end] = cfg.tts_eos_token_id
            text[i, end+1:stop+1] = cfg.tts_pad_token_id
            # User and role have no codec embedding. Speaker is replaced with the fixed vector.
            codec[i, n+3:n+8] = torch.tensor([tc.codec_think_id, tc.codec_think_bos_id,
                                               2058, tc.codec_think_eos_id, 3000])
            codec[i, n+8:end+1] = tc.codec_pad_id
            codec[i, end+1] = tc.codec_bos_id
            codec[i, start:stop] = audio[:, 0]
            codec[i, stop] = tc.codec_eos_token_id
            codec_on[i, n+3:stop+1] = True
            codes[i, start:stop] = audio
            frames[i, start:stop] = True
            labels[i, start:stop+1] = codec[i, start:stop+1]
        return dict(text=text, codec=codec, codec_on=codec_on, codes=codes, frames=frames,
                    labels=labels, attention=attention.long(), speaker=(codec == 3000) & ~frames)
