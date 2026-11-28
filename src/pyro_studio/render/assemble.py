"""Join shot clips into the picture track with hard cuts and ffmpeg transitions, then lay the graphics.

A transition of length d between shot A and shot B is an xfade over the last d seconds of A: B
must therefore have been rendered d seconds longer at its start (`head_s`). Cut positions on the
timeline stay exactly where the plan put them, so words, captions and sound effects stay in sync.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

# xfade names the director may use, by the transition kind it asks for.
XFADE = {
    "cut": None,
    "fade": "fade",
    "dissolve": "dissolve",
    "whip": "slideleft",
    "whip_right": "slideright",
    "slide_up": "slideup",
    "zoom": "zoomin",
    "radial": "radial",
    "iris": "circleopen",
    "pixel": "pixelize",
    "wipe": "wipeleft",
    "blur": "hblur",
    "flash": "fadewhite",
    "dip": "fadeblack",
    "squeeze": "squeezeh",
    "slice": "hlslice",
}
DEFAULT_LENGTH = {
    "cut": 0.0,
    "whip": 0.16,
    "whip_right": 0.16,
    "zoom": 0.22,
    "flash": 0.14,
    "pixel": 0.2,
}


class AssembleError(RuntimeError):
    pass


@dataclass(frozen=True)
class Piece:
    path: Path
    duration_s: float  # planned length on the timeline
    transition: str = "cut"  # how it comes in
    transition_s: float = 0.0  # length of that transition; the clip carries this much extra head


def head_for(kind: str, requested: float | None = None) -> float:
    if XFADE.get(kind) is None:
        return 0.0
    return requested if requested else DEFAULT_LENGTH.get(kind, 0.18)


def _run(cmd: list[str]) -> None:
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise AssembleError(done.stderr.strip()[-700:])


def join(pieces: list[Piece], out: Path, *, fps: str = "30000/1001") -> Path:
    """The picture track: pieces in order, transitions as xfade, one H.264 file without sound."""
    if not pieces:
        raise AssembleError("no pieces")
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for piece in pieces:
        cmd += ["-i", str(piece.path)]
    norm = f"fps={fps},settb=AVTB,setpts=PTS-STARTPTS"
    graph: list[str] = [f"[0:v]{norm}[n0]"]
    label, length = "n0", pieces[0].duration_s
    for i, piece in enumerate(pieces[1:], start=1):
        name, d = XFADE.get(piece.transition), piece.transition_s
        head = (
            f"trim=start={piece.transition_s:.4f},"
            if (name is None or d <= 0) and piece.transition_s > 0
            else ""
        )
        graph.append(f"[{i}:v]{head}{norm}[n{i}]")
        if name is None or d <= 0:
            graph.append(f"[{label}][n{i}]concat=n=2:v=1:a=0,{norm}[x{i}]")
        else:
            graph.append(
                f"[{label}][n{i}]xfade=transition={name}:duration={d:.4f}:offset={length - d:.4f},{norm}[x{i}]"
            )
        length += piece.duration_s
        label = f"x{i}"
    graph.append(f"[{label}]fps={fps},format=yuv420p[vout]")
    cmd += [
        "-filter_complex", ";".join(graph), "-map", "[vout]", "-an", "-c:v", "libx264",
        "-preset", "fast", "-crf", "15", "-r", fps, str(out),
    ]  # fmt: skip
    _run(cmd)
    return out


def lay_overlay(
    base: Path, overlay: Path | None, soundtrack: Path, out: Path, *, crf: int = 17
) -> Path:
    """Overlay (WebM with alpha) on the picture, add the sound, write the final MP4."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(base)]
    if overlay is not None:
        cmd += ["-c:v", "libvpx-vp9", "-i", str(overlay)]
    cmd += ["-i", str(soundtrack)]
    audio = 2 if overlay is not None else 1
    video = (
        "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
        if overlay is not None
        else "[0:v]null[v]"
    )
    cmd += [
        "-filter_complex", video, "-map", "[v]", "-map", f"{audio}:a", "-c:v", "libx264",
        "-preset", "medium", "-crf", str(crf), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest", str(out),
    ]  # fmt: skip
    _run(cmd)
    return out
