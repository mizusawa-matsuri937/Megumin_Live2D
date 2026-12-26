"""Offline H02 input-slot verification. Does not call any service."""
import hashlib
import json
from pathlib import Path
from PIL import Image

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/'stageC2-2'
selection={'front':'v03','left':'v02','back':'v04','right':'v05'}
observations={
    'front':'右手手背。腕在上，从画面左至右依次为小指、无名指、中指、食指、拇指。甲面可见。',
    'left':'拇指在近侧，拇甲朝观察者，手背朝画左、指腹朝画右。长指相互遮挡。',
    'back':'右手掌心。腕在上，拇指在画左，小指在画右。可见指腹和掌垫。',
    'right':'小指在近侧，拇指在远侧，手背朝画右、指腹朝画左。长指相互遮挡。'
}

def measure():
    def record(name):
        return json.loads((SOURCE/'records'/(name+'.json')).read_text())
    proposed=record('manifest')['proposed_inputs']['H02']
    selected=record('shortlist')['H02']
    sha_map={q.split('  ',1)[1]:q.split('  ',1)[0] for q in (SOURCE/'records'/'delivery.sha256').read_text().splitlines()}
    assert record('plan')['proposed']['views']==list(selection)
    assert list(proposed)==list(selection)
    checks={}
    for slot,version in selection.items():
        rel=f'H02/{slot}/{version}.png'
        path=SOURCE/rel
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        assert selected[slot]==version and proposed[slot]['file']==rel
        assert proposed[slot]['sha256']==digest==sha_map[rel]
        with Image.open(path) as image:
            assert image.format=='PNG' and list(image.size)==proposed[slot]['pixels']==[1024,1536]
            image.verify()
        checks[slot]=dict(file=rel,sha256=digest,match=True,visual=observations[slot])
    return dict(selection='H02',slot_order=list(selection),checks=checks,
                caveat='方向与手性由逐图审阅确认。脚本复核文件身份，单幅图不能确定精确相机外参。')
if __name__=='__main__':
    data=json.dumps(measure(),ensure_ascii=False,indent=2)+'\n'
    output=HERE/'input_check.json'
    if output.exists():
        assert data==output.read_text()
    else:
        output.write_text(data)
    print('H02 verified',list(selection))

