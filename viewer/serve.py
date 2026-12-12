#!/usr/bin/env python3
"""Local web server for Megumin Live2D Motion & Expression Studio."""

import argparse
import http.server
import json
import os
import socketserver
import urllib.parse

VIEWER_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = os.path.dirname(VIEWER_DIR)
CLASSIFIED_DIR = os.path.join(WORKSPACE_DIR, 'classified')
MEGUMIN_DIR = os.path.join(CLASSIFIED_DIR, 'Megumin')

CATEGORY_LABELS = {
    '01_Standard_Variants': '常服与变体',
    '02_Casual_Seasonal': '日常与季节',
    '03_Event_Limited': '活动与限定',
    '04_Other_Source_FullBody': '其他来源全身',
}

MODEL_LABELS = {
    'Megumin_School_Outfit': '红魔校服（爆炎皮靴版）',
    'Megumin_Standard': '标准冒险者常服',
    'Megumin_No_Hat_or_Cape': '无帽无披风常服',
    'Megumin_Standard_Eyepatch': '左眼红十字眼罩常服',
    'Megumin_Standard_BeastEars_Variant': '毛绒兽耳常服',
    'Megumin_Winter_Outfit': '白色毛绒斗篷冬装',
    'Megumin_Swimsuit': '红色泳装',
    'Megumin_Pajamas': '粉色睡衣',
    'Megumin_Bath': '粉色浴巾/温泉装',
    'Megumin_Maid_Matching_Pose': '哥特女仆装',
    'Megumin_New_Year_Kimono': '新年樱花和服',
    'Megumin_Evening_Dress_Star_Show': '酒红晚礼服',
    'Megumin_Cafe_Worker': '咖啡店侍者装',
    'Megumin_Legendary_Adventurer': '传说冒险者礼装',
    'Megumin_Kouma_FullBody_c001': '全身红魔装 (c001)',
}

MOTION_LABELS = {
    '00_Wait_01': ('待机呼吸', '自然待机循环'),
    '00_Happy_01': ('开心 01', '轻快喜悦'),
    '00_Happy_02': ('开心 02', '大幅欢呼开心'),
    '00_Excite_01': ('兴奋激动 01', '元气满满/激动'),
    '00_Excite_02': ('兴奋激动 02', '兽耳专属兴奋'),
    '00_Pride_01': ('骄傲自满', '红魔族经典得意'),
    '00_Appeal_01': ('展示自我', '摆姿势自我介绍'),
    '00_Skill_01': ('爆炎咏唱 01', '含红瞳发光特效'),
    '00_Skill_02': ('爆炎咏唱 02', '蓄力施法动作'),
    '00_Anger_01': ('生气 01', '轻度不满'),
    '00_Anger_02': ('生气 02', '气鼓鼓/带眼泪'),
    '00_Anger_03': ('生气 03', '急促爆发怒气'),
    '00_Cry_01': ('哭泣', '飙泪委屈'),
    '00_Sad_01': ('难过失落', '低头沮丧'),
    '00_Shame_01': ('害羞脸红', '红晕羞怯'),
    '00_Surprise_01': ('惊讶吓一跳', '睁大眼惊愕'),
    '00_Doubt_01': ('怀疑质疑', '斜眼审视'),
    '00_Puzzle_01': ('困惑歪头', '思考疑惑'),
    '00_Serious_01': ('认真严肃', '正经备战表情'),
    '00_Upset_01': ('慌张动摇', '手足无措'),
    '20_Expression_Smile_01': ('表情·微笑', '切换微笑神态'),
    '20_Expression_Anger_01': ('表情·生气', '切换愤怒神态'),
    '20_Expression_Sad_01': ('表情·难过', '切换失落神态'),
    '20_Expression_Shame_01': ('表情·害羞', '多重脸红害羞'),
    '20_Expression_Serious_01': ('表情·认真', '切换严肃神态'),
    '20_Expression_Puzzle_01': ('表情·困惑 01', '疑惑神态 A'),
    '20_Expression_Puzzle_02': ('表情·困惑 02', '疑惑神态 B'),
    '20_Expression_Upset_01': ('表情·慌张冷汗', '带冷汗特效'),
    '20_Expression_Eye_01': ('特效·红瞳发光', '驱动 PARAM_LIGHT 爆炎红光'),
    'bound': ('弹跳（空动作）', '0 curves 占位文件'),
    'bound_double': ('二连跳（空动作）', '0 curves 占位文件'),
    'bound_down': ('下蹲（空动作）', '0 curves 占位文件'),
    '102_めぐみん': ('限定特殊姿势', '晚礼服专属 0.1s 姿势'),
    '00_nomal': ('表情·常态', 'c001 默认表情'),
    '01_angry': ('表情·生气', 'c001 生气'),
    '02_fun': ('表情·开心', 'c001 开心'),
    '03_surprised': ('表情·惊讶', 'c001 惊讶'),
    '04_sad': ('表情·难过', 'c001 难过'),
    '05_sleep': ('表情·困倦闭眼', 'c001 闭眼'),
    '06_tojime': ('表情·紧闭双眼', 'c001 闭眼'),
    '07_tere': ('表情·害羞', 'c001 害羞'),
    'I_idling_motion_01': ('待机动作', 'c001 待机'),
    'I_fun_motion_01': ('开心动作', 'c001 开心'),
    'I_angry_motion_01': ('生气动作', 'c001 生气'),
    'I_f_sad__motion_01': ('难过动作', 'c001 难过'),
    'I_f_surprised_motion_01': ('惊讶动作', 'c001 惊讶'),
    'I_repeat_motion_01': ('循环动作', 'c001 循环'),
}


def extract_expression_snapshot(motion_data):
    """Extract parameter target values from a motion3.json (middle/end values) for live overlay mixing."""
    params = {}
    for c in motion_data.get('Curves', []):
        if c.get('Target') != 'Parameter':
            continue
        segs = c.get('Segments', [])
        if len(segs) < 2:
            continue
        # Collect (t, v) keypoints
        pts = [(segs[0], segs[1])]
        i = 2
        while i < len(segs):
            st = segs[i]
            if st in (0, 2, 3) and i + 2 < len(segs):
                pts.append((segs[i + 1], segs[i + 2]))
                i += 3
            elif st == 1 and i + 6 < len(segs):
                pts.append((segs[i + 5], segs[i + 6]))
                i += 7
            else:
                break
        # Use max-abs or final keypoint (for PARAM_LIGHT, peak value shows the glow clearly)
        cid = c.get('Id')
        if cid == 'PARAM_LIGHT':
            val = max((v for _, v in pts), key=lambda x: abs(x))
        else:
            val = pts[-1][1]
        params[cid] = round(float(val), 4)
    return params


def scan_catalog():
    models = []
    if not os.path.isdir(MEGUMIN_DIR):
        return models
    for dirpath, _, filenames in sorted(os.walk(MEGUMIN_DIR)):
        for fn in sorted(filenames):
            if not fn.endswith('.model3.json'):
                continue
            rel_dir = os.path.relpath(dirpath, CLASSIFIED_DIR).replace('\\', '/')
            parts = rel_dir.split('/')
            cat_key = parts[1] if len(parts) > 1 else ''
            model_id = os.path.basename(dirpath)
            m3_path = os.path.join(dirpath, fn)
            try:
                with open(m3_path, 'r', encoding='utf-8') as f:
                    m3 = json.load(f)
            except Exception:
                continue

            fr = m3.get('FileReferences', {})
            expressions = []
            for idx, exp in enumerate(fr.get('Expressions', []) or []):
                ef = exp.get('File')
                ename = exp.get('Name') or (os.path.splitext(os.path.basename(ef))[0] if ef else f'exp_{idx}')
                expressions.append({'index': idx, 'name': ename, 'file': ef})

            motions = []
            for grp_name, mlist in (fr.get('Motions', {}) or {}).items():
                for idx, entry in enumerate(mlist):
                    mf = entry.get('File', '')
                    stem = os.path.basename(mf).replace('.motion3.json', '')
                    full_mf = os.path.join(dirpath, mf)
                    dur = 0.0
                    loop = False
                    curve_count = 0
                    overlay_params = None
                    if os.path.isfile(full_mf):
                        try:
                            with open(full_mf, 'r', encoding='utf-8') as f:
                                md = json.load(f)
                            meta = md.get('Meta', {})
                            dur = float(meta.get('Duration', 0))
                            loop = bool(meta.get('Loop', False))
                            curve_count = int(meta.get('CurveCount', len(md.get('Curves', []))))
                            if stem.startswith('20_Expression_') or (stem[:2].isdigit() and not stem.startswith('00_') and '_' in stem) or stem in ('00_nomal', '01_angry', '02_fun', '03_surprised', '04_sad', '05_sleep', '06_tojime', '07_tere'):
                                overlay_params = extract_expression_snapshot(md)
                        except Exception:
                            pass

                    if curve_count == 0:
                        kind = 'empty'
                    elif overlay_params is not None:
                        kind = 'expression_motion'
                    else:
                        kind = 'body'

                    zh_name, desc = MOTION_LABELS.get(stem, (stem, ''))
                    motions.append({
                        'group': grp_name,
                        'index': idx,
                        'stem': stem,
                        'file': mf,
                        'label': zh_name,
                        'desc': desc,
                        'duration': round(dur, 2),
                        'loop': loop,
                        'curveCount': curve_count,
                        'kind': kind,
                        'overlayParams': overlay_params,
                    })

            models.append({
                'id': model_id,
                'label': MODEL_LABELS.get(model_id, model_id),
                'category': cat_key,
                'categoryLabel': CATEGORY_LABELS.get(cat_key, cat_key),
                'model3RelPath': rel_dir + '/' + fn,
                'texturesCount': len(fr.get('Textures', []) or []),
                'hasPhysics': bool(fr.get('Physics')),
                'hasPose': bool(fr.get('Pose')),
                'expressions': expressions,
                'motions': motions,
            })

    # Put Megumin_School_Outfit first as default
    models.sort(key=lambda m: (0 if m['id'] == 'Megumin_School_Outfit' else 1, m['category'], m['id']))
    return models


class StudioHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_bytes(self, code, content_type, data):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ('/', '/index.html'):
            index_path = os.path.join(VIEWER_DIR, 'index.html')
            with open(index_path, 'rb') as f:
                self.send_bytes(200, 'text/html; charset=utf-8', f.read())
            return

        if path == '/api/catalog':
            payload = json.dumps({'models': scan_catalog()}, ensure_ascii=False).encode('utf-8')
            self.send_bytes(200, 'application/json; charset=utf-8', payload)
            return

        if path.startswith('/models/'):
            rel = urllib.parse.unquote(path[len('/models/'):])
            safe_path = os.path.normpath(os.path.join(CLASSIFIED_DIR, rel))
            if not safe_path.startswith(os.path.normpath(CLASSIFIED_DIR) + os.sep) or not os.path.isfile(safe_path):
                self.send_bytes(404, 'text/plain; charset=utf-8', b'Not Found')
                return
            ext = os.path.splitext(safe_path)[1].lower()
            ctype = {
                '.json': 'application/json; charset=utf-8',
                '.png': 'image/png',
                '.jpg': 'image/jpeg',
                '.moc3': 'application/octet-stream',
                '.wav': 'audio/wav',
                '.mp3': 'audio/mpeg',
            }.get(ext, 'application/octet-stream')
            with open(safe_path, 'rb') as f:
                self.send_bytes(200, ctype, f.read())
            return

        self.send_bytes(404, 'text/plain; charset=utf-8', b'Not Found')


class ReusableTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description='Megumin Live2D Preview Studio Server')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8788)
    args = parser.parse_args()

    with ReusableTCPServer((args.host, args.port), StudioHandler) as httpd:
        print(f'Megumin Live2D Studio running at http://{args.host}:{args.port}/', flush=True)
        httpd.serve_forever()


if __name__ == '__main__':
    main()
