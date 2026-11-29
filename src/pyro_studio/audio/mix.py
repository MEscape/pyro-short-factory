"""Final audio mix: speech first, music ducked under it, sound effects on cues, footage sound
for the payoff, one loudness target for the whole Short."""

import subprocess
from dataclasses import dataclass
from pathlib import Path

TARGET_LUFS = -14.0  # what Shorts platforms normalise to; avoids being turned down
TRUE_PEAK = -1.0
# loudnorm alone can overshoot with loud footage, and AAC adds about 1 dB: leave headroom
LIMITER = "alimiter=limit=0.794:attack=2:release=40:level=disabled"
STEREO = "aresample=48000,aformat=channel_layouts=stereo"
# Measured on the real tracks (YungBrooke, about -11 LUFS): -10 dB and ratio 3 leave the music about 17 dB
# under the voice while speaking (audible, never masking) and let it swell back in pauses.
DUCK = "sidechaincompress=threshold=0.03:ratio=3:attack=20:release=600:makeup=1"


class MixError(RuntimeError):
    pass


@dataclass(frozen=True)
class SfxHit:
    path: Path
    at_s: float
    gain_db: float = -6.0


@dataclass(frozen=True)
class FootageAudio:
    path: Path
    at_s: float  # where it starts in the Short
    media_start_s: float
    duration_s: float
    gain_db: float = -3.0


def build_filter(
    sfx: list[SfxHit], footage: list[FootageAudio], duration_s: float, *, music_gain_db: float
) -> str:
    """Input order: 0 voice, 1 music, then one input per sfx hit, then one per footage clip."""
    d = f"{duration_s:.3f}"
    parts = [
        f"[0:a]{STEREO},apad,atrim=0:{d},asplit=2[vo][vsc]",
        f"[1:a]{STEREO},volume={music_gain_db}dB,apad,atrim=0:{d}[m0]",
        f"[m0][vsc]{DUCK}[md]",
    ]
    last, mixed = "md", ["[vo]"]
    for k, f in enumerate(
        footage
    ):  # the payoff clip's own sound leads: duck the music under it too
        end = f.at_s + f.duration_s
        parts.append(
            f"[{last}]volume=enable='between(t,{f.at_s:.3f},{end:.3f})':volume=0.25[md{k}]"
        )
        last = f"md{k}"
    mixed.append(f"[{last}]")
    for i, hit in enumerate(sfx):
        delay = round(hit.at_s * 1000)
        parts.append(f"[{2 + i}:a]{STEREO},volume={hit.gain_db}dB,adelay={delay}|{delay}[s{i}]")
        mixed.append(f"[s{i}]")
    for j, f in enumerate(footage):
        delay = round(f.at_s * 1000)
        parts.append(
            f"[{2 + len(sfx) + j}:a]atrim=start={f.media_start_s:.3f}:duration={f.duration_s:.3f},"
            f"asetpts=PTS-STARTPTS,{STEREO},volume={f.gain_db}dB,adelay={delay}|{delay}[f{j}]"
        )
        mixed.append(f"[f{j}]")
    parts.append(
        f"{''.join(mixed)}amix=inputs={len(mixed)}:normalize=0:duration=longest,"
        f"atrim=0:{d},loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA=9,{LIMITER}[out]"
    )
    return ";".join(parts)


def _run(cmd: list[str]) -> None:
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise MixError(done.stderr.strip()[-800:])


def mix(
    voice: Path,
    music: Path,
    sfx: list[SfxHit],
    footage: list[FootageAudio],
    duration_s: float,
    out: Path,
    *,
    music_gain_db: float = -10.0,
) -> Path:
    """Render a 48 kHz stereo WAV of the finished soundtrack."""
    graph = build_filter(sfx, footage, duration_s, music_gain_db=music_gain_db)
    inputs = [str(p) for p in (voice, music, *(h.path for h in sfx), *(f.path for f in footage))]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for path in inputs:
        cmd += ["-i", path]
    _run(
        [
            *cmd,
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            str(out),
        ]
    )
    return out


def mux(video: Path, audio: Path, out: Path) -> Path:
    _run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out),
        ]
    )
    return out
