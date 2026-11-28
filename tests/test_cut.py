import json
import subprocess
from pathlib import Path

from pyro_studio.project import operations as ops
from pyro_studio.render.cut import cut_list, render_cut
from pyro_studio.speech.segmenter import plan_story
from tests.helpers import make_project


def test_cut_list_pads_clamps_and_keeps_gap() -> None:
    p = make_project(duration_s=3.3)
    p = ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0])))
    assert cut_list(p, pad_us=100_000) == [("src_1", 0, 1_000_000), ("src_1", 1_900_000, 3_300_000)]


def test_touching_ranges_merge() -> None:
    p = make_project()
    p = ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0], pause_us=50_000)))
    assert len(p.story) == 2
    assert cut_list(p, pad_us=600_000) == [("src_1", 0, 3_800_000)]


def test_render_removes_the_pause(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x360:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000",
            "-t",
            "4",
            "-pix_fmt",
            "yuv420p",
            str(src),
        ],
        check=True,
    )
    p = make_project(duration_s=4.0, path=str(src))
    p = ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0])))
    out = render_cut(p, tmp_path / "out.mp4", vertical=True)
    probe = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,width,height:format=duration",
                "-of",
                "json",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    streams = {s["codec_type"]: s for s in probe["streams"]}
    assert (streams["video"]["width"], streams["video"]["height"]) == (1080, 1920)
    assert "audio" in streams
    expected = sum(e - s for _, s, e in cut_list(p)) / 1e6
    duration = float(probe["format"]["duration"])
    assert abs(duration - expected) < 0.15
    assert duration < 3.0
