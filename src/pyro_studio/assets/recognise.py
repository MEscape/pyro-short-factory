"""Asset recognition through the vision route: what is in a clip or picture, does it fit the
request, is it free of text overlays and watermarks. Results are stored as tags and a
description; a manual correction by a person always wins (`Library.recognise`)."""

import subprocess
from pathlib import Path

from pydantic import BaseModel

from pyro_studio.ai.router import Router
from pyro_studio.ai.session import frame_part, image_part

SYSTEM = (
    "You judge stock pictures and clips for a German fireworks YouTube Short. You see up to three "
    "frames of one asset and a request. Answer with JSON only: "
    '{"matches": bool (does it show what the request asks for), "has_text_overlay": bool (large '
    'captions, slides, screen text, logos of other channels), "watermark": bool, "quality": 1-5 '
    '(sharp, well exposed, vertical-friendly), "subject": short English noun phrase, "tags": up to '
    '8 lowercase English words, "description": one sentence}.'
)


class AssetCheck(BaseModel):
    matches: bool
    has_text_overlay: bool = False
    watermark: bool = False
    quality: int = 3
    subject: str = ""
    tags: list[str] = []
    description: str = ""

    @property
    def usable(self) -> bool:
        return (
            self.matches and not self.has_text_overlay and not self.watermark and self.quality >= 2
        )


def _duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def check_asset(router: Router, path: Path, request: str, *, is_video: bool = True) -> AssetCheck:
    if is_video:
        from pyro_studio.assets.stock import best_start

        start = best_start(path, 3.0)  # the most active seconds, not a dark gap between bursts
        parts = [frame_part(path, start + t, width=320) for t in (0.4, 1.4, 2.4)]
    else:
        parts = [image_part(path, width=400)]
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": [{"type": "text", "text": f"Request: {request}"}, *parts]},
    ]
    return router.complete("asset_check", messages, AssetCheck).value
