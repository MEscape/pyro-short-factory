import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from pyro_studio.audio import synth
from pyro_studio.audio.mix import DUCK, FootageAudio, SfxHit, build_filter, mix, mux
from pyro_studio.project import operations as ops
from pyro_studio.render.cut import cut_list, render_voice, to_output_s
from pyro_studio.speech.segmenter import plan_story
from tests.helpers import make_project


def _loudness(path: Path) -> dict[str, float]:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    summary = done.stderr[done.stderr.rindex("Summary:") :]
    return {
        k: float(v) for k, v in re.findall(r"^\s+(I|LRA|Peak):\s+(-?[\d.]+)", summary, re.MULTILINE)
    }


def _tone(path: Path, seconds: float, hz: float, level: float) -> Path:
    t = np.arange(int(seconds * synth.SR)) / synth.SR
    return synth.write_wav(path, np.sin(2 * np.pi * hz * t) * level)


def test_output_time_mapping_skips_cut_material() -> None:
    p = make_project(duration_s=3.3)
    p = ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0])))
    ranges = cut_list(p, pad_us=100_000)  # [0, 1.0] and [1.9, 3.3]
    assert to_output_s(ranges, "src_1", 500_000) == 0.5
    assert to_output_s(ranges, "src_1", 1_400_000) is None
    assert abs((to_output_s(ranges, "src_1", 2_000_000) or 0) - 1.1) < 1e-9


def test_filter_graph_has_ducking_footage_and_loudness() -> None:
    graph = build_filter(
        [SfxHit(Path("a.wav"), 1.0)],
        [FootageAudio(Path("f.mp4"), 8.0, 0.0, 4.0)],
        12.0,
        music_gain_db=-17,
    )
    assert "sidechaincompress" in graph
    assert "between(t,8.000,12.000)" in graph
    assert "adelay=1000|1000" in graph
    assert "loudnorm=I=-14.0" in graph


def test_mix_hits_loudness_target_and_peak_limit(tmp_path: Path) -> None:
    voice = _tone(tmp_path / "voice.wav", 2.0, 300, 0.4)  # speech only in the first two seconds
    music = synth.write_wav(tmp_path / "music.wav", synth.music_bed(6.0))
    pop = synth.render_effect("pop", tmp_path / "pop.wav")
    out = mix(voice, music, [SfxHit(pop, 3.0)], [], 6.0, tmp_path / "mix.wav")
    levels = _loudness(out)
    assert abs(levels["I"] - (-14.0)) < 1.5
    assert levels["Peak"] <= -0.5


def test_render_voice_is_shorter_than_source_and_mono(tmp_path: Path) -> None:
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
            "color=c=black:s=64x64:r=25",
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
    out = render_voice(p, tmp_path / "voice.wav")
    probe = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=channels:format=duration",
                "-of",
                "json",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert probe["streams"][0]["channels"] == 1
    expected = sum(e - s for _, s, e in cut_list(p)) / 1e6
    assert abs(float(probe["format"]["duration"]) - expected) < 0.1


def test_mux_keeps_video_stream_and_adds_aac(tmp_path: Path) -> None:
    video = tmp_path / "v.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:r=25:d=2",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    out = mux(video, _tone(tmp_path / "a.wav", 2.0, 440, 0.3), tmp_path / "o.mp4")
    names = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "csv=p=0",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert names == ["h264", "aac"]


def test_music_is_ducked_while_speech_plays(tmp_path: Path) -> None:
    music = synth.write_wav(tmp_path / "m.wav", synth.music_bed(6.0))
    voice = _tone(tmp_path / "v.wav", 2.0, 300, 0.5)
    out = tmp_path / "duck.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(music),
            "-i",
            str(voice),
            "-filter_complex",
            f"[1:a]apad,atrim=0:6,aformat=channel_layouts=stereo[v];[0:a][v]{DUCK}[o]",
            "-map",
            "[o]",
            str(out),
        ],
        check=True,
    )
    with wave.open(str(out)) as handle:
        raw = (
            np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
            .reshape(-1, 2)
            .astype(float)
        )
    sr = synth.SR
    ducked = np.sqrt((raw[sr // 2 : sr * 2] ** 2).mean())
    free = np.sqrt((raw[sr * 4 : sr * 5 + sr // 2] ** 2).mean())
    assert ducked < 0.75 * free


def test_voice_speed_shortens_speech_without_changing_pitch_length_math(tmp_path: Path) -> None:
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
            "color=c=black:s=64x64:r=25",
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
    normal = render_voice(p, tmp_path / "n.wav")
    fast = render_voice(p, tmp_path / "f.wav", speed=1.25)

    def length(path: Path) -> float:
        with wave.open(str(path)) as handle:
            return handle.getnframes() / handle.getframerate()

    assert abs(length(fast) - length(normal) / 1.25) < 0.08


def test_loud_footage_cannot_push_the_mix_into_clipping(tmp_path: Path) -> None:
    voice = _tone(tmp_path / "voice.wav", 3.0, 300, 0.3)
    music = synth.write_wav(tmp_path / "music.wav", synth.music_bed(5.0))
    hot = tmp_path / "hot.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:r=25",
            "-f",
            "lavfi",
            "-i",
            "anoisesrc=color=white:amplitude=1.0:sample_rate=48000",
            "-t",
            "3",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(hot),
        ],
        check=True,
    )
    out = mix(
        voice,
        music,
        [SfxHit(synth.render_effect("impact", tmp_path / "i.wav"), 3.0, 0.0)],
        [FootageAudio(hot, 3.0, 0.0, 2.0, gain_db=0.0)],
        5.0,
        tmp_path / "m.wav",
    )
    with wave.open(str(out)) as handle:
        peak = (
            np.abs(np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")).max() / 32768
        )
    assert peak <= 0.80
    video = tmp_path / "v.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:r=25:d=5",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    assert _loudness(mux(video, out, tmp_path / "o.mp4"))["Peak"] <= -0.8
