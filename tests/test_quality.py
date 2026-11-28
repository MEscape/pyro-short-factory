import subprocess
from pathlib import Path

from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.project.models import Asset, Project
from pyro_studio.quality.checks import (
    check_video,
    claim_findings,
    layout_findings,
    licence_findings,
)


def _plan(*cues: Cue, duration: float = 4.0) -> ScenePlan:
    return ScenePlan(
        duration_s=duration, background="bg", assets={"bg": AssetRef(path="bg.png")}, cues=cues
    )


def _video(path: Path, *, size: str = "1080x1920", seconds: int = 4, loud: bool = True) -> Path:
    audio = "sine=frequency=300:sample_rate=48000"
    af = "loudnorm=I=-14:TP=-1.5:LRA=9" if loud else "volume=-40dB"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={size}:rate=30",
            "-f",
            "lavfi",
            "-i",
            audio,
            "-af",
            af,
            "-t",
            str(seconds),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
    )
    return path


def test_overlapping_text_graphics_are_an_error() -> None:
    a = Cue(id="a", component="spec_line", start_s=0, end_s=3, params={"text": "30 mm", "y": 1000})
    b = Cue(
        id="b", component="spec_line", start_s=1, end_s=3, params={"text": "25 g NEM", "y": 1040}
    )
    found = layout_findings(_plan(a, b))
    assert any(f.code == "graphics_overlap" and f.severity == "error" for f in found)


def test_stacked_lines_and_sequential_cues_do_not_overlap() -> None:
    a = Cue(id="a", component="spec_line", start_s=0, end_s=3, params={"text": "30 mm", "y": 1050})
    b = Cue(
        id="b", component="spec_line", start_s=1, end_s=3, params={"text": "25 g NEM", "y": 1190}
    )
    c = Cue(id="c", component="spec_line", start_s=3.2, end_s=4, params={"text": "x", "y": 1050})
    assert layout_findings(_plan(a, b, c)) == []


def test_graphic_in_platform_overlay_zone_is_flagged() -> None:
    low = Cue(
        id="a",
        component="price_tag",
        start_s=0,
        end_s=2,
        params={"text": "1 €", "cy": 1800, "size": 300},
    )
    assert any(f.code == "outside_safe_area" for f in layout_findings(_plan(low)))


def test_number_on_screen_must_be_spoken_nearby() -> None:
    cue = Cue(id="p", component="price_tag", start_s=5.0, end_s=7.0, params={"text": "~16 €"})
    spoken_ok = [("etwa", 4.8, 5.0), ("16", 5.1, 5.3), ("euro", 5.3, 5.6)]
    assert claim_findings(_plan(cue, duration=8), Project(title="t"), spoken_ok) == []
    wrong = [("etwa", 4.8, 5.0), ("18", 5.1, 5.3)]
    found = claim_findings(_plan(cue, duration=8), Project(title="t"), wrong)
    assert [f.code for f in found] == ["unsupported_claim"]
    far = [("16", 20.0, 20.2)]
    assert claim_findings(_plan(cue, duration=8), Project(title="t"), far)


def test_third_party_footage_without_open_licence_is_flagged_not_blocked() -> None:
    project = Project(
        title="t",
        assets=[
            Asset(
                id="a",
                kind="footage",
                path="x",
                sha256="0",
                origin="third_party",
                source_url="https://example.com/v",
                creator="PyroNord",
                credit_text="Quelle: PyroNord",
            )
        ],
    )
    found = licence_findings(project)
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert "Quelle: PyroNord" in found[0].message


def test_good_video_passes_and_bad_video_fails(tmp_path: Path) -> None:
    cue = Cue(id="a", component="cta", start_s=0, end_s=3, params={"text": "?"})
    plan = _plan(cue)
    good = check_video(_video(tmp_path / "ok.mp4"), plan, Project(title="t"), [])
    assert good.ok, good.to_json()
    wrong_size = check_video(
        _video(tmp_path / "small.mp4", size="640x360"), plan, Project(title="t"), []
    )
    assert not wrong_size.ok
    assert any(f.code == "wrong_size" for f in wrong_size.findings)
    quiet = check_video(_video(tmp_path / "quiet.mp4", loud=False), plan, Project(title="t"), [])
    assert any(f.code == "loudness" for f in quiet.findings)
    short = check_video(_video(tmp_path / "s.mp4", seconds=2), plan, Project(title="t"), [])
    assert any(f.code == "duration" for f in short.findings)
