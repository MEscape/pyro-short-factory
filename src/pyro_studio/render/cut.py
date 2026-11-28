"""Cut list and FFmpeg render of the story: the voice track and an optional 9:16 picture."""

import subprocess
from pathlib import Path

from pyro_studio.project.models import Project

FADE_S = 0.012  # short fades at every join avoid clicks

# Speech enhancement, kept natural: rumble out, steady noise reduced by 12 dB (never more, it
# makes voices watery), clicks and clipping repaired, a little mud out and presence in, sibilance
# tamed, one gentle compressor for an even level. Loudness is set by the final mix.
SPEECH_CHAIN = (
    "highpass=f=80,afftdn=nr=12:nf=-30:tn=1,adeclick,adeclip,"
    "equalizer=f=220:t=q:w=1.2:g=-2,equalizer=f=3200:t=q:w=1.0:g=2,"
    "deesser=i=0.35:f=0.5,"
    "acompressor=threshold=-21dB:ratio=2.5:attack=12:release=180:makeup=2"
)


class RenderError(RuntimeError):
    pass


def cut_list(project: Project, *, pad_us: int = 60_000) -> list[tuple[str, int, int]]:
    """Ordered (source_id, start_us, end_us) ranges: padded, clamped, touching ranges merged."""
    durations = {s.id: s.duration_us for s in project.sources}
    ranges: list[tuple[str, int, int]] = []
    for seg in sorted(project.story, key=lambda s: s.order):
        start = max(0, seg.source_range.start_us - pad_us)
        end = min(durations[seg.source_id], seg.source_range.end_us + pad_us)
        if (
            ranges
            and ranges[-1][0] == seg.source_id
            and start <= ranges[-1][2]
            and start >= ranges[-1][1]
        ):
            ranges[-1] = (seg.source_id, ranges[-1][1], max(end, ranges[-1][2]))
        else:
            ranges.append((seg.source_id, start, end))
    return ranges


def to_output_s(ranges: list[tuple[str, int, int]], source_id: str, source_us: int) -> float | None:
    """Where a moment of the source lands in the cut, or None if that moment was cut away."""
    elapsed = 0
    for sid, start, end in ranges:
        if sid == source_id and start <= source_us <= end:
            return (elapsed + source_us - start) / 1e6
        elapsed += end - start
    return None


def render_voice(
    project: Project, out: Path, *, pad_us: int = 60_000, speed: float = 1.0, enhance: bool = True
) -> Path:
    """The cut speech as a 48 kHz mono WAV (audio only, so fast), levelled to -16 LUFS.

    `speed` > 1 speeds the speech up without changing its pitch; 1.1 tightens slow delivery.
    """
    ranges = cut_list(project, pad_us=pad_us)
    if not ranges or len({r[0] for r in ranges}) != 1:
        raise RenderError("need a story from exactly one source")
    source = next(s for s in project.sources if s.id == ranges[0][0])
    parts, labels = [], []
    for i, (_, start, end) in enumerate(ranges):
        a, b = start / 1e6, end / 1e6
        fade_out = max(0.0, b - a - FADE_S)
        parts.append(
            f"[0:a]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={FADE_S},afade=t=out:st={fade_out:.6f}:d={FADE_S}[a{i}]"
        )
        labels.append(f"[a{i}]")
    tempo = f"atempo={speed:.4f}," if abs(speed - 1.0) > 1e-6 else ""
    parts.append(
        f"{''.join(labels)}concat=n={len(ranges)}:v=0:a=1,{tempo}"
        f"{SPEECH_CHAIN if enhance else 'highpass=f=80'},"
        "loudnorm=I=-16:TP=-1.5:LRA=9,aresample=48000,aformat=channel_layouts=mono[a]"
    )
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        source.path,
        "-filter_complex",
        ";".join(parts),
        "-map",
        "[a]",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RenderError(done.stderr.strip()[-600:])
    return out


def render_cut(
    project: Project, out: Path, *, vertical: bool = False, pad_us: int = 60_000
) -> Path:
    ranges = cut_list(project, pad_us=pad_us)
    if not ranges:
        raise RenderError("story is empty")
    if len({r[0] for r in ranges}) != 1:
        raise RenderError("one source per render is supported for now")
    source = next(s for s in project.sources if s.id == ranges[0][0])
    parts, labels = [], []
    for i, (_, start, end) in enumerate(ranges):
        a, b = start / 1e6, end / 1e6
        fade_out = max(0.0, (b - a) - FADE_S)
        parts.append(f"[0:v]trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(
            f"[0:a]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={FADE_S},afade=t=out:st={fade_out:.6f}:d={FADE_S}[a{i}]"
        )
        labels.append(f"[v{i}][a{i}]")
    tail = ",crop=ih*9/16:ih,scale=1080:1920,setsar=1" if vertical else ""
    parts.append(f"{''.join(labels)}concat=n={len(ranges)}:v=1:a=1[vc][ac]")
    parts.append(f"[vc]null{tail}[vout]" if tail else "[vc]null[vout]")
    parts.append("[ac]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        source.path,
        "-filter_complex",
        ";".join(parts),
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(out),
    ]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RenderError(done.stderr.strip()[-600:])
    return out
