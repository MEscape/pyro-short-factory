import numpy as np

from pyro_studio.quality import pixel_qc as qc


def test_black_and_frozen_stretches_are_found() -> None:
    rng = np.random.default_rng(0)
    frames = rng.integers(60, 200, (40, qc.H, qc.W), dtype=np.uint8)
    frames[10:16] = 2  # 6 frames at 4 fps = 1.5 s black
    frames[25:35] = frames[25]  # frozen for 2.5 s
    assert qc.black_runs(frames, 4.0) == [(2.5, 4.0)]
    runs = qc.frozen_runs(frames, 4.0)
    assert (6.25, 8.5) in runs  # the black stretch is constant too, so it also counts as frozen
    assert qc.black_runs(frames[20:30], 4.0) == []


def test_text_touching_the_edge_is_flagged() -> None:
    alpha = np.zeros((3, qc.H, qc.W), dtype=np.uint8)
    alpha[0, 100:140, 40:200] = 255  # inside
    alpha[1, 100:140, 0:120] = 255  # cut off at the left edge
    alpha[2, -6:, 20:100] = 255  # at the bottom edge
    assert qc.edge_touching(alpha) == [1, 2]


def test_bright_caption_band_is_flagged() -> None:
    luma = np.full((2, qc.H, qc.W), 40, dtype=np.uint8)
    luma[1, int(0.69 * qc.H) : int(0.78 * qc.H), :] = 250
    assert qc.caption_on_bright(luma) == [1]


def test_plan_findings_catch_clutter_overuse_and_repeats() -> None:
    gfx = [{"skin": f"s{i}", "start_s": 1.0, "duration_s": 1.0} for i in range(6)]
    record = {
        "duration_s": 5.0,
        "graphics": gfx,
        "sfx": [{"at_s": i * 0.3, "name": "pop_a"} for i in range(12)],
        "shots": [
            {"start_s": 0, "end_s": 2, "kind": "speaker", "transition": "cut", "asset": None},
            {"start_s": 2, "end_s": 3, "kind": "stock_video", "transition": "whip", "asset": "a1"},
            {"start_s": 3, "end_s": 4, "kind": "stock_video", "transition": "cut", "asset": "a1"},
            {"start_s": 4, "end_s": 5, "kind": "stock_video", "transition": "cut", "asset": "a1"},
        ],
    }
    kinds = {f.kind for f in qc.plan_findings(record)}
    assert {"clutter", "sfx_overuse", "repeat"} <= kinds
