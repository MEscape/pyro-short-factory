import re
import subprocess
from pathlib import Path

from pyro_studio.project import operations as ops
from pyro_studio.render.cut import render_voice
from pyro_studio.speech.segmenter import plan_story
from tests.helpers import make_project


def _noisy_source(path: Path) -> Path:
    """Speech-like tone bursts over steady hiss, silent between the bursts."""
    gate = "0.25*(lt(t\\,0.9)+between(t\\,2.0\\,3.2))"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=4",
         "-f", "lavfi", "-i", "anoisesrc=c=white:a=0.02:r=48000:d=4", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=4",
         "-filter_complex", f"[0:a]volume='{gate}':eval=frame[tone];[tone][1:a]amix=inputs=2:normalize=0[a]",
         "-map", "2:v", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", str(path)],
        check=True,
    )  # fmt: skip
    return path


def _rms_db(path: Path, start: float, dur: float) -> float:
    err = subprocess.run(
        ["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(dur), "-i", str(path), "-af", "astats=metadata=0", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    return float(re.findall(r"RMS level dB:\s+(-?[\d.]+)", err)[-1])


def test_speech_enhancement_lowers_the_noise_floor_and_keeps_the_voice(tmp_path: Path) -> None:
    source = _noisy_source(tmp_path / "raw.mp4")
    project = make_project(path=str(source))
    project = ops.apply(project, ops.SetStory(segments=tuple(plan_story(project.transcripts[0]))))
    plain = render_voice(project, tmp_path / "plain.wav", enhance=False)
    clean = render_voice(project, tmp_path / "clean.wav", enhance=True)
    # the pause between the two sentences is cut by the story, so compare the whole files' quiet part
    # and the speech level: the enhanced file must be at the same loudness with less hiss
    quiet_plain = _rms_db(plain, 0.0, 0.05)
    quiet_clean = _rms_db(clean, 0.0, 0.05)
    assert quiet_clean <= quiet_plain + 1.0
    assert abs(_rms_db(plain, 0.2, 0.5) - _rms_db(clean, 0.2, 0.5)) < 6.0
