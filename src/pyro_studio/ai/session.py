"""Shared setup for model calls: keys from media-house's .env (names only, values never printed),
a router with the ledger of the project, and frame extraction for vision prompts."""

import base64
import os
import subprocess
from pathlib import Path

from pyro_studio.ai.cache import AnswerCache
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import load_registry
from pyro_studio.ai.router import Router

ENV_FILE = Path(
    os.environ.get("PYRO_KEYS_ENV", Path(__file__).resolve().parents[4] / "media-house" / ".env")
)
ALIASES = {
    "MEDIA_HOUSE_SECRET_OPENROUTER_API_KEY": "OPENROUTER_API_KEY",
    "MEDIA_HOUSE_SECRET_GROQ_API_KEY": "GROQ_API_KEY",
    "MEDIA_HOUSE_SECRET_GEMINI_API_KEY": "GEMINI_API_KEY",
}


def load_keys(env_file: Path = ENV_FILE) -> list[str]:
    """Load missing keys from `env_file` into the process environment; returns the names set."""
    if not env_file.exists():
        return []
    set_names = []
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if name in ALIASES and value:
            for target in (name, ALIASES[name]):
                if not os.environ.get(target):
                    os.environ[target] = value
                    set_names.append(target)
    return set_names


def make_router(
    project_dir: Path, project_id: str, budget_usd: float | None = None, repo: Path = Path()
) -> Router:
    load_keys()
    registry = load_registry(
        repo / "config" / "model_routes.json", repo / "config" / "openrouter_models.json"
    )
    return Router(
        registry,
        Ledger(project_dir / "ai_ledger.db"),
        project=project_id,
        budget_usd=budget_usd,
        cache=AnswerCache(project_dir / "ai_cache.db"),
        debug_dir=project_dir / "ai_invalid",
    )


def frame_part(video: Path, at_s: float, *, width: int = 360) -> dict:
    """An image_url message part with one JPEG frame of `video` (small, so it costs little)."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{at_s:.2f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2", "-f", "mjpeg", "-q:v", "5", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return {
        "type": "image_url",
        "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(raw).decode()},
    }


def image_part(path: Path, *, width: int = 400) -> dict:
    from io import BytesIO

    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((width, width * 3))
        buf = BytesIO()
        im.save(buf, "JPEG", quality=75)
    return {
        "type": "image_url",
        "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()},
    }
