"""Face-aware framing of a talking-head recording (OpenCV Haar cascade, local, no model download).

Returns where the speaker's face sits in the source so a 9:16 crop can follow it. Sampling one
frame per second is enough for a seated speaker; positions are medians, so a gesture in front of
the face does not move the crop.
"""

import statistics
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class FaceBox:
    cx: float  # centre as a fraction of the frame width
    cy: float  # centre as a fraction of the frame height
    size: float  # face height as a fraction of the frame height
    found: int  # number of frames with a face
    sampled: int


def _frames(video: Path, start_s: float, end_s: float, every_s: float, tmp: Path) -> list[Path]:
    rate = 1.0 / every_s
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", f"{start_s:.2f}", "-t", f"{end_s - start_s:.2f}",
         "-i", str(video), "-vf", f"fps={rate:.4f},scale=640:-2", str(tmp / "f%04d.jpg")],
        check=True,
    )  # fmt: skip
    return sorted(tmp.glob("f*.jpg"))


def detect_face(
    video: Path, start_s: float = 0.0, end_s: float | None = None, every_s: float = 1.0
) -> FaceBox:
    """Median face position over `[start_s, end_s]` of the recording; centred guess if none found."""
    cascade = cv2.CascadeClassifier(
        str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
    )
    boxes: list[tuple[float, float, float]] = []
    with tempfile.TemporaryDirectory() as tmp:
        end = end_s if end_s is not None else start_s + 30
        frames = _frames(video, start_s, end, every_s, Path(tmp))
        for path in frames:
            image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            h, w = image.shape
            found = cascade.detectMultiScale(image, 1.1, 5, minSize=(int(h * 0.08), int(h * 0.08)))
            if len(found):
                x, y, fw, fh = max(found, key=lambda b: b[2] * b[3])
                boxes.append(((x + fw / 2) / w, (y + fh / 2) / h, fh / h))
    if not boxes:
        return FaceBox(0.5, 0.4, 0.2, 0, len(frames))
    return FaceBox(
        statistics.median(b[0] for b in boxes),
        statistics.median(b[1] for b in boxes),
        statistics.median(b[2] for b in boxes),
        len(boxes),
        len(frames),
    )
