"""Read-only checks of the local color report and the prior measurement convention."""
import importlib.util
import json

import numpy as np

import lighting as light


def main():
    anchors = np.array([[0, 0, 0], [255, 255, 255], [255, 0, 0]])
    np.testing.assert_allclose(light.lab(anchors),
                               [[0, 0, 0], [100, 0, 0], [53.2408, 80.0925, 67.2032]], atol=.0002)
    constant = np.full((887, 566, 3), 180, dtype=np.uint8)
    plain = light.front_stats(constant)
    assert plain["ankle_valley_p50_p90"] == [0, 0]
    assert all(g["width_eq_px"] == 0 for g in plain["clefts"])
    constant[770:785, 252] = 90
    assert light.front_stats(constant)["clefts"][0]["width_eq_px"] == .5

    summary = json.loads((light.HERE / "metrics.json").read_text())
    groups = summary["measurements"]
    optional = [name for name in groups if name not in {"F01", "R1", *light.TESTS, "r1match", "R2"}]
    computed = light.measure(optional, require_final="R2" in groups)
    assert json.loads(json.dumps(computed, allow_nan=False)) == summary
    assert (light.HERE / "measurements.md").read_text() == light.markdown(computed)

    spec = importlib.util.spec_from_file_location(
        "prior_tone", light.R1 / "team/08-art/inspect_tone.py")
    prior = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    reference = light.load_image(light.F01)
    for v, x in light.OFFSETS.items():
        assert np.array_equal(reference[:, x:x+566], light.load_image(light.R1 / "input" / (v + ".png")))
    for name, measurement in groups.items():
        path = light.R1 / ("input/front.png" if name == "F01" else measurement["records"]["front"]["path"])
        old = prior.evaluate(path)
        new = measurement["front"]
        for k in ("ankle_valley_p50_p90", "hallux_root_valley_p50_p90", "toe_pad_p10_p50"):
            np.testing.assert_allclose(old[k], new[k], atol=.0051)
        for a, b in zip(old["clefts"], new["clefts"], strict=True):
            assert a["dark_equivalent_px"] == b["width_eq_px"]
        assert abs(old["instep_centre_mean"] - measurement["patches"]["instep"]["Y_mean"]) < .0051
    print(f"PASS · {len(groups)} 组正面与 R1 旧测法相符，三张参考裁幅逐值一致，"
          f"{5*(len(groups)-1)} 张渲染图的摘要、相机和统计已复核。")


if __name__ == "__main__":
    main()
