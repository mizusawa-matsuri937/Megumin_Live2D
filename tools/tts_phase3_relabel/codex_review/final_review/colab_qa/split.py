"""Split the two reviewed 24 kHz mono sources at quiet PCM samples."""
import hashlib
import json
from pathlib import Path
import wave

HERE = Path(__file__).resolve().parent
WAVS = HERE.parents[4] / 'Megumin_Dataset_Verified' / 'colab_bundle' / 'wavs_24k'
CLIPS = HERE / 'clips'

# Each end is exclusive. The silence around each cut belongs to both adjacent
# phrases in the sense that each retains its own half without sample overlap.
PLAN = {
    'NEW_016': (
        'df530dcac5bf14650acae7741256f45e470adacc2fc2e96f7b7f490ff489fd0a',
        [
            (43425, '勝利のポーズを！', 'excited', 'high', '高声喊出胜利口号，末尾「を」清楚有力。'),
            (82944, 'ポーズを……', 'sad', 'low', '隔了长停顿后重复「ポーズを」，音高和力度都降下来，尾音无力地拖长。'),
        ],
    ),
    'NEW_608': (
        '4438c15e7da0bfcdb597ee5bcd98d4486bf771bb7a97dbf6622f1e09d5966b92',
        [
            (48120, 'あれ！あっ！', 'excited', 'high', '开头突发的高声惊呼，急吸气后又短促地叫了一声。'),
            (102600, 'こんなボロボロになるまで、', 'sad', 'mid', '转为低声带哭腔，念到「まで」后气息颤动、逐渐减弱。'),
            (159744, 'どうして黙っていたのですか！', 'excited', 'high', '「どうして」重新拔高，短停后更大声地急切追问，直到句尾。'),
        ],
    ),
}


def read_pcm(path):
    with wave.open(str(path), 'rb') as audio:
        return audio.getparams(), audio.readframes(audio.getnframes())


def main():
    trans = {r['uid']: r for r in map(json.loads, (HERE / 'trans4.jsonl').read_text(encoding='utf-8').splitlines())}
    CLIPS.mkdir(exist_ok=True)
    rows = []
    for source, (digest, parts) in PLAN.items():
        params, pcm = read_pcm(WAVS / f'{source}.wav')
        if params[:4] != (1, 2, 24000, parts[-1][0]) or hashlib.sha256(pcm).hexdigest() != digest:
            raise ValueError(f'{source}: source changed, review boundaries again')
        if ''.join(part[1] for part in parts) != trans[source]['text']:
            raise ValueError(f'{source}: transcript mismatch')
        start = 0
        restored = bytearray()
        for i, (end, line, emotion, intensity, reason) in enumerate(parts):
            uid = f'{source}_{chr(97 + i)}'
            if end <= start or (start and any(pcm[2 * start - 2:2 * start + 2])):
                raise ValueError(f'{uid}: invalid cut or nonzero boundary')
            path = CLIPS / f'{uid}.wav'
            with wave.open(str(path), 'wb') as out:
                out.setparams(params._replace(nframes=end - start))
                out.writeframes(pcm[2 * start:2 * end])
            stored, data = read_pcm(path)
            if stored != params._replace(nframes=end - start) or len(data) != 2 * (end - start):
                raise ValueError(f'{uid}: wrong WAV format or length')
            restored.extend(data)
            rows.append(dict(uid=uid, source=source, start_sample=start, end_sample=end,
                             text=line, emotion=emotion, intensity=intensity,
                             reason=reason, uncertain=trans[source]['uncertain']))
            start = end
        if restored != pcm:
            raise ValueError(f'{source}: PCM mismatch after recombination')
        print(f'{source}: verified {len(parts)} clips, {params.nframes} samples')
    (HERE / 'segments.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


if __name__ == '__main__':
    main()
