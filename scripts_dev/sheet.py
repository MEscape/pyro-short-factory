"""Contact sheet of a video: python scripts_dev/sheet.py video out.jpg [cols] [n] [start] [end]."""

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw


def duration(video: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return float(out.strip())


def sheet(
    video: str, out: str, cols: int = 8, n: int = 24, start: float = 0, end: float = 0, w: int = 180
) -> None:
    end = end or duration(video)
    h = round(w * 16 / 9)
    times = [start + (end - start) * (i + 0.5) / n for i in range(n)]
    rows = -(-n // cols)
    img = Image.new("RGB", (cols * w, rows * h), "black")
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(times):
            f = Path(tmp) / f"{i}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-ss",
                    f"{t:.3f}",
                    "-i",
                    video,
                    "-frames:v",
                    "1",
                    "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
                    str(f),
                ],
                check=True,
            )
            tile = Image.open(f)
            ImageDraw.Draw(tile).text((4, 4), f"{t:.1f}", fill="yellow")
            img.paste(tile, ((i % cols) * w, (i // cols) * h))
    img.save(out, quality=82)


if __name__ == "__main__":
    a = sys.argv
    sheet(
        a[1],
        a[2],
        int(a[3]) if len(a) > 3 else 8,
        int(a[4]) if len(a) > 4 else 24,
        float(a[5]) if len(a) > 5 else 0,
        float(a[6]) if len(a) > 6 else 0,
    )
