"""Run the pinned HyperFrames renderer (Apache-2.0; GSAP no-charge licence) as a subprocess.

The renderer is installed once by media-house (`scripts/setup_hyperframes.py`). Pyro Studio only
reads that install: set PYRO_HYPERFRAMES_DIR to use another location. Rendering is local; the
renderer's anonymous telemetry is switched off at install time (`hyperframes telemetry disable`).
"""

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class RendererError(RuntimeError):
    pass


@dataclass(frozen=True)
class Renderer:
    root: Path

    @property
    def cli(self) -> Path:
        return self.root / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"

    @property
    def gsap(self) -> Path:
        return self.root / "node_modules" / "gsap" / "dist" / "gsap.min.js"


def locate() -> Renderer:
    configured = os.environ.get("PYRO_HYPERFRAMES_DIR")
    local = os.environ.get("LOCALAPPDATA")
    if configured:
        root = Path(configured)
    elif local:
        root = Path(local) / "media-house" / "Cache" / "motion_graphics" / "hyperframes"
    else:
        raise RendererError("set PYRO_HYPERFRAMES_DIR to a HyperFrames install")
    renderer = Renderer(root)
    if not renderer.cli.exists() or not renderer.gsap.exists():
        raise RendererError(
            f"HyperFrames not found in {root}; run media-house `scripts/setup_hyperframes.py` once"
        )
    if shutil.which("node") is None:
        raise RendererError("node is not on PATH")
    return renderer


def _env(renderer: Renderer) -> dict[str, str]:
    home = renderer.root / "home"
    return {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "NODE_OPTIONS": "--use-system-ca",
    }


def render(
    project: Path,
    out: Path,
    *,
    quality: str = "looks",
    timeout_s: int = 1800,
    fmt: str = "mp4",
    fps: int | None = None,
    workers: int = 8,
) -> Path:
    """Render a project. `fmt="webm"` keeps the alpha channel (the graphics layer)."""
    renderer = locate()
    cmd = [
        "node",
        str(renderer.cli),
        "render",
        str(project),
        "-o",
        str(out),
        "-q",
        quality,
        "--format",
        fmt,
        "--workers",
        str(workers),
        "--quiet",
    ]
    if fps:
        cmd += ["--fps", str(fps)]
    try:
        done = subprocess.run(
            cmd, capture_output=True, text=True, check=False, env=_env(renderer), timeout=timeout_s
        )
    except subprocess.TimeoutExpired as error:
        raise RendererError(f"render exceeded {timeout_s}s") from error
    if done.returncode != 0 or not out.exists():
        raise RendererError((done.stderr or done.stdout).strip()[-800:])
    return out


def snapshot(project: Path, times_s: list[float], out_dir: Path) -> list[Path]:
    """PNG frames at exact times, for checking the picture without a full render."""
    renderer = locate()
    at = ",".join(f"{t:.2f}" for t in times_s)
    cmd = [
        "node",
        str(renderer.cli),
        "snapshot",
        str(project),
        "--at",
        at,
        "--no-end",
        "-o",
        str(out_dir),
    ]
    done = subprocess.run(
        cmd, capture_output=True, text=True, check=False, env=_env(renderer), timeout=600
    )
    if done.returncode != 0:
        raise RendererError((done.stderr or done.stdout).strip()[-800:])
    return sorted(out_dir.glob("*.png"))
