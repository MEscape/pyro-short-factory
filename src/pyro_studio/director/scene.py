"""Scene-level rendering and the preview tiers.

`render_scene` renders ONE shot with its graphics (picture only, a second or two of work) so an edit
can be checked without rendering the whole Short. The preview tiers: `stills` (one frame per shot, no
video render), `proxy` (the finished Short at 540 x 960 and low bitrate), `final`. Source proxies
make talking-head shots decode fast (all-intra-friendly H.264 of the HEVC recording).
"""

import subprocess
from pathlib import Path

from PIL import Image

from pyro_studio.director.execute import FX_SKIN, Context, Resolved, _caption_words, _pieces_for
from pyro_studio.director.plan import DirectorPlan, Shot, Visual
from pyro_studio.graphics import hyperframes, overlay
from pyro_studio.graphics.overlay import SkinCue
from pyro_studio.render.assemble import lay_overlay
from pyro_studio.render.shots import render_shot


def shot_cues(shot: Shot, resolved: Resolved | None, *, offset: float = 0.0) -> list[SkinCue]:
    """Overlay cues of one shot, on a timeline that starts `offset` seconds before the shot."""
    t0 = shot.start_s - offset
    cues = []
    if shot.visual.kind == "fx_card":
        cues.append(SkinCue(f"{shot.id}_fx", FX_SKIN.get(shot.visual.query or "sparks", "sc_fx_sparks"), t0, shot.duration_s, stage="o"))
    if shot.visual.kind == "logo_card" and resolved is not None:
        cues.append(SkinCue(f"{shot.id}_logo", "mesc_logo", t0, shot.duration_s, content={"x": 540, "y": 760, "size": 620}, images=(str(resolved.path),)))  # fmt: skip
    for n, g in enumerate(shot.graphics):
        cues.append(SkinCue(f"{shot.id}_g{n}", g.skin, t0 + g.at_s, max(0.3, min(g.duration_s, shot.duration_s - g.at_s)), content=g.content, scene=g.scene, stage=g.stage))
    if resolved is not None and resolved.credit:
        cues.append(SkinCue(f"{shot.id}_credit", "mesc_credit", t0, shot.duration_s, content={"text": resolved.credit}))
    return cues


def render_scene(plan: DirectorPlan, ctx: Context, shot_id: str, out: Path) -> Path:
    """One shot with its graphics and the captions of its words, without sound."""
    shot = next((s for s in plan.shots if s.id == shot_id), None)
    if shot is None:
        raise KeyError(shot_id)
    r = None if shot.visual.kind in {"speaker", "fx_card", "text_card"} else ctx.resolver.resolve(shot.visual, shot.duration_s)
    if r is None and shot.visual.kind not in {"speaker", "fx_card", "text_card"}:
        shot = shot.model_copy(update={"visual": Visual(kind="fx_card", query="sparks")})
    clip = render_shot(_pieces_for(ctx, shot, r, 0.0)[0][0], ctx.workdir / "shots")
    cues = shot_cues(shot, r, offset=shot.start_s)
    if ctx.captions:
        words = [w for w in _caption_words(ctx) if shot.start_s <= w[1] < shot.end_s]
        cues.append(SkinCue("captions", "mesc_caption", 0.0, shot.duration_s, content={"words": [[w[0], w[1] - shot.start_s, w[2] - shot.start_s, w[3]] for w in words], **ctx.caption_style}))
    project = overlay.build(cues, ctx.workdir / f"scene_{shot.id}", gsap_js=hyperframes.locate().gsap, total_s=shot.duration_s)
    layer = ctx.workdir / f"scene_{shot.id}.webm"
    hyperframes.render(project, layer, fmt="webm", fps=30, quality="draft")
    silent = ctx.workdir / f"scene_{shot.id}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={shot.duration_s:.3f}", str(silent)], check=True)
    return lay_overlay(clip, layer, silent, out)


def make_proxy(video: Path, out: Path, *, height: int = 960) -> Path:
    """The proxy tier: the finished Short at half size and low bitrate for fast review."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"scale=-2:{height}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "96k", str(out)], check=True)
    return out


def source_proxy(source: Path, cache: Path) -> Path:
    """An edit-friendly H.264 copy of a recording (short GOP: fast seeking); the original is untouched."""
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{source.stem}_{source.stat().st_size}.edit.mp4"
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", "8", "-c:a", "aac", "-b:a", "160k", str(out)], check=True)
    return out


def stills(plan: DirectorPlan, ctx: Context, out: Path) -> Path:
    """The stills tier: one frame per shot (picture only, no graphics) as a contact sheet."""
    frames = []
    for shot in plan.shots:
        r = None if shot.visual.kind in {"speaker", "fx_card", "text_card"} else ctx.resolver.resolve(shot.visual, shot.duration_s)
        spec = _pieces_for(ctx, shot, r, 0.0)[0][0]
        if spec.kind == "still":
            frames.append(Image.open(spec.src).convert("RGB").resize((180, 320)))
            continue
        png = ctx.workdir / "stills" / f"{shot.id}.png"
        png.parent.mkdir(exist_ok=True)
        clip = render_shot(spec, ctx.workdir / "shots")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{min(0.4, spec.duration_s / 2):.2f}", "-i", str(clip), "-frames:v", "1", "-vf", "scale=180:320", str(png)], check=True)
        frames.append(Image.open(png).convert("RGB"))
    cols = min(8, len(frames))
    sheet = Image.new("RGB", (cols * 180, -(-len(frames) // cols) * 320), "black")
    for i, f in enumerate(frames):
        sheet.paste(f, ((i % cols) * 180, (i // cols) * 320))
    sheet.save(out, quality=80)
    return out
