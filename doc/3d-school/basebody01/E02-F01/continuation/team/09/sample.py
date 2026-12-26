"""Exercise the offline UI in an isolated temporary tree before R2 is rendered.

Only the seven R1 relights are current. The R2 slots deliberately link to R1 PNGs.
No sample model, render, screenshot or page is published to the delivery directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import bundle


def exercise(staging, options):
    before, here = bundle.ROOT, bundle.HERE
    try:
        root = staging / "continuation"
        target = root / "team/09"
        target.mkdir(parents=True)
        for name in ("input", "review"):
            (staging / name).symlink_to(bundle.R1 / name, target_is_directory=True)
        (root / "review").mkdir()
        for tag in bundle.R1_PASSES:
            (root / "review" / tag).symlink_to(bundle.R1 / "review" / tag, target_is_directory=True)
        (root / "review/r1match").symlink_to(before / "review/r1match", target_is_directory=True)

        # Local test data only. No Blender model is read. Use an explicitly dummy source
        # identifier for the R2 slots so cross-ledger validation is exercised too.
        test_id = hashlib.sha256(b"interaction test only, R1 PNG aliases").hexdigest()
        (root / "records").mkdir()
        (root / "records/model.json").write_text(json.dumps(dict(sample=True, sha256=test_id)))
        frames = [dict(f, source_sha256=test_id, sample=True) for f in
                  map(json.loads, (bundle.R1 / "records/frames.jsonl").read_text().splitlines())
                  if f["path"].split("/")[1] in bundle.R1_PASSES]
        frames.extend(f for f in map(json.loads, (before / "records/frames.jsonl").read_text().splitlines())
                      if f["path"].startswith("review/r1match/"))
        ledger = root / "records/frames.jsonl"

        def update(rows):
            ledger.write_text("".join(json.dumps(row)+"\n" for row in rows))

        bundle.ROOT = root
        shots = bundle.catalogue()
        sizes = bundle.measure(shots)
        update(frames)
        audit = bundle.checked_frames(shots, sizes)
        assert audit["png"] == 278 and audit["cycles_png"] == 275
        assert len({s["camera"] for s in shots}) == 53

        def require_rejection(change, expected):
            update(frames + [dict(frames[0], **change)])
            try:
                bundle.checked_frames(shots, sizes)
            except ValueError as error:
                if expected not in str(error):
                    raise
            else:
                raise AssertionError(change)

        require_rejection(dict(scale=1), "相机变换不一致")
        require_rejection(dict(source_sha256=bundle.R1_SHA), "源文件摘要不匹配")
        require_rejection(dict(sha256=""), "渲染图摘要")
        require_rejection(dict(engine="OTHER"), "画幅或引擎不符")
        update(frames)
        baseline = bundle.reference_stats(bundle.R1 / "team/01-reference/final.json", bundle.R1_SHA)
        thumbs = bundle.thumbnails(shots)
        page = bundle.pack(shots, sizes, thumbs, stats=baseline, baseline=baseline)
        page = page.replace("E02-F01 R2", "交互样本 R1")
        (root / "index.html").write_text(page)
        meta = dict(sample=True, html_sha256=hashlib.sha256(page.encode()).hexdigest())
        (target / "verified.json").write_text(json.dumps(meta))
        print(f"仅交互样本，{len(shots)} 项，{len(sizes)} 个图像路径，{len(thumbs)} 幅缩略图。4 项异常拦截通过。",
              flush=True)
        if options.chrome:
            shutil.copyfile(here / "smoke.mjs", target / "smoke.mjs")
            cmd = ["node", str(target / "smoke.mjs")]
            if options.inspect:
                cmd.append("--screenshots")
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                report = json.loads((target / "chrome.json").read_text())
                assert report["sample"]
                report["warning"] = "仅交互测试。R2 使用 R1 原图与测量占位，正式页面验收另见 chrome.json。"
                (here / "interaction-sample.json").write_text(json.dumps(report, ensure_ascii=False, indent=1)+"\n")
                print(f"Chrome 交互样本通过，{report['images']}。")
            finally:
                if options.inspect:
                    print(f"临时截图 {target}", flush=True)
                    input("按回车关闭临时样本。")
    finally:
        bundle.ROOT = before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", action="store_true", help="run the disposable headless browser")
    parser.add_argument("--inspect", action="store_true", help="keep temporary screenshots until Enter")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="interaction-", dir=bundle.HERE) as folder:
        exercise(Path(folder), options)
