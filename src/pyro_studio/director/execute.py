"""Execute a DirectorPlan: resolve pictures, render every shot, join with transitions, lay the
graphics, mix the sound. Deterministic, cached per shot and per graphics layer.
"""

import hashlib
import json
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pyro_studio.assets.cutout import CutoutError, white_to_alpha
from pyro_studio.audio import sfx_library, synth
from pyro_studio.audio.mix import FootageAudio, SfxHit, mix
from pyro_studio.creative.lexicon import display_spelling
from pyro_studio.director.beats import PAD_US, timeline_to_source_s
from pyro_studio.director.plan import CAMERA_ZOOM, DirectorPlan, Shot, Visual
from pyro_studio.graphics import hyperframes, overlay
from pyro_studio.graphics.overlay import SkinCue
from pyro_studio.orchestrator import Job, JobContext, Orchestrator
from pyro_studio.project.models import Project
from pyro_studio.render import vfx
from pyro_studio.render.assemble import Piece, head_for, join, lay_overlay
from pyro_studio.render.background import glow_card, grid_background
from pyro_studio.render.cut import cut_list, render_voice
from pyro_studio.render.face import FaceBox
from pyro_studio.render.shots import ShotSpec, render_shot

Log = Callable[[str], None]
FPS = "30000/1001"
FX_SKIN = {"sparks": "sc_fx_sparks", "speed lines": "sc_fx_speed_lines", "firework": "sc_fx_firework",
           "shockwave": "sc_fx_shockwave", "glint": "sc_fx_glint", "smoke": "sc_fx_smoke"}  # fmt: skip
SFX_GAIN = {"whoosh": -12.0, "swipe": -14.0, "wipe": -14.0, "impact": -9.0, "riser": -14.0, "build": -16.0,
            "reveal": -14.0, "shine": -13.0, "sparkle": -15.0, "emphasis": -13.0, "click": -18.0,
            "tick": -17.0, "pop": -14.0, "ambience": -24.0}  # fmt: skip
TRANSITION_SFX = {"whip": "whoosh", "whip_right": "whoosh", "slide_up": "whoosh", "wipe": "wipe",
                  "zoom": "impact", "flash": "impact", "radial": "swipe", "iris": "swipe", "pixel": "swipe",
                  "blur": "swipe", "slice": "swipe", "squeeze": "swipe", "fade": "", "dissolve": "", "dip": "", "cut": ""}  # fmt: skip
MIN_SFX_GAP_S = 0.3
GENERATED_SKINS = {"sc_flowchart", "sc_venn", "sc_blueprint", "sc_iso_blocks", "sc_blob_morph"}


@dataclass(frozen=True)
class Resolved:
    path: Path
    kind: str  # image | video
    credit: str | None = None
    asset_id: str | None = None
    start_s: float = 0.0
    with_sound: bool = False
    open_licence: bool = True  # False: credited third-party material of any licence (TD-12)


class Resolver(Protocol):
    def resolve(self, visual: Visual, duration_s: float) -> Resolved | None: ...


@dataclass
class Context:
    project: Project
    workdir: Path
    speed: float
    face: FaceBox
    resolver: Resolver
    tokens: list  # timeline tokens (for captions)
    music: Path | None = None
    quality: str = "looks"
    captions: bool = True
    caption_style: dict = field(default_factory=lambda: {"y": 1330})  # from project.captions_config
    music_gain_db: float = -10.0
    stabilise: bool = False  # optional picture stabilisation of the talking head (deshake)
    fps: str = FPS  # follows the recording: 30000/1001 for NTSC 29.97, 25 for PAL, 30, 24, 60
    emphasis: set[str] = field(default_factory=set)
    log: Log = print


@dataclass(frozen=True)
class Rendered:
    video: Path
    duration_s: float
    shots: list[dict]
    cues: list[SkinCue]
    sfx: list[dict]
    soundtrack: Path


def _range_bounds(ctx: Context) -> list[float]:
    """Moments of the finished Short where two ranges of the recording join (the source jumps)."""
    out, t = [], 0.0
    for _, a, b in cut_list(ctx.project, pad_us=PAD_US)[:-1]:
        t += (b - a) / 1e6 / ctx.speed
        out.append(t)
    return out


def _digest(*parts: object) -> str:
    return hashlib.sha1(
        json.dumps(parts, default=str, sort_keys=True).encode(), usedforsecurity=False
    ).hexdigest()[:14]


_CARD_LOCK = threading.Lock()  # shots render in parallel and may share a ground or a cut-out file


def _card(ctx: Context, shot: Shot, resolved: Resolved | None) -> Path:
    """A still of the grid ground, with the picture on it when the visual has one."""
    with _CARD_LOCK:
        return _card_unlocked(ctx, shot, resolved)


def _card_unlocked(ctx: Context, shot: Shot, resolved: Resolved | None) -> Path:
    seed = int(_digest(shot.id)[:6], 16) % 997
    bg = grid_background(
        ctx.workdir / "cards" / f"bg_{seed}.png", seed=seed, hue=1.0 if seed % 5 == 0 else 0.0
    )
    kind = shot.visual.kind
    if (
        resolved is None
        or resolved.kind != "image"
        or kind in {"fx_card", "text_card", "logo_card"}
    ):
        return bg
    picture = resolved.path
    box = (50, 300, 1030, 1330)
    if kind == "product_image":
        try:
            picture = white_to_alpha(
                resolved.path,
                ctx.workdir / "cards" / f"cut_{resolved.path.stem}.png",
                min_width=1100,
            )
        except CutoutError:
            pass
    if kind == "flyer":
        box = (70, 180, 1010, 1500)
    return glow_card(
        bg, picture, ctx.workdir / "cards" / f"card_{shot.id}_{_digest(str(picture))}.png", box=box
    )


def _pieces_for(
    ctx: Context, shot: Shot, resolved: Resolved | None, head: float
) -> list[tuple[ShotSpec, float, float]]:
    """(spec, planned_seconds, extra head) of the clips that make up one shot."""
    z0, z1 = CAMERA_ZOOM[shot.camera]
    kind = shot.visual.kind
    if kind == "speaker":
        ranges = cut_list(ctx.project, pad_us=PAD_US)
        source = next(s for s in ctx.project.sources if s.id == ranges[0][0])
        bounds = [b for b in _range_bounds(ctx) if shot.start_s + 0.12 < b < shot.end_s - 0.12]
        cuts = [shot.start_s, *bounds, shot.end_s]
        out = []
        for k, (a, b) in enumerate(zip(cuts, cuts[1:], strict=False)):
            h = head if k == 0 else 0.0
            _, src_t = timeline_to_source_s(ranges, ctx.speed, a - h)
            zz = (
                z0 + (z1 - z0) * (a - shot.start_s) / shot.duration_s,
                z0 + (z1 - z0) * (b - shot.start_s) / shot.duration_s,
            )
            spec = ShotSpec("speaker", b - a + h, source.path, src_t, fx=ctx.face.cx, fy=ctx.face.cy, z0=zz[0], z1=zz[1],
                            speed=ctx.speed, grade="speaker", fps=ctx.fps, extra={"stabilise": "1"} if ctx.stabilise else {})  # fmt: skip
            out.append((spec, b - a, h))
        return out
    dur = shot.duration_s + head
    if (
        resolved is not None
        and resolved.kind == "video"
        and kind in {"stock_video", "product_video", "payoff", "meme"}
    ):
        spec = ShotSpec(
            "video",
            dur,
            str(resolved.path),
            resolved.start_s,
            fx=0.5,
            fy=0.5,
            z0=z0,
            z1=z1,
            grade="footage",
            fps=ctx.fps,
        )
    else:
        spec = ShotSpec("still", dur, str(_card(ctx, shot, resolved)), z0=z0, z1=z1, fps=ctx.fps)
    return [(spec, shot.duration_s, head)]


def _sfx_events(plan: DirectorPlan, picker: sfx_library.Picker) -> list[dict]:
    raw: list[tuple[float, str]] = []
    for shot in plan.shots:
        if shot.transition_in != "cut":
            cat = TRANSITION_SFX.get(shot.transition_in, "")
            if cat:
                raw.append((shot.start_s - shot.transition_s, cat))
        for s in shot.sfx:
            raw.append((shot.start_s + s.at_s, s.name))
        for g in shot.graphics:
            if g.sfx:
                raw.append((shot.start_s + g.at_s, g.sfx))
    events: list[dict] = []
    last = -9.0
    for at, name in sorted(raw):
        if at - last < MIN_SFX_GAP_S:
            continue
        sname, path = picker.pick(name)
        cat = sfx_library.BY_NAME[sname].category
        events.append(
            {
                "name": sname,
                "category": cat,
                "at_s": round(max(at, 0.0), 3),
                "gain_db": SFX_GAIN.get(cat, -14.0),
                "path": str(path),
            }
        )
        last = at
    return events


def _caption_words(ctx: Context) -> list[list]:
    out = []
    for t in ctx.tokens:
        shown = display_spelling((t.raw or t.text).strip())
        plain = t.text
        emph = int(plain.replace(",", "").isdigit() or plain in ctx.emphasis or "€" in shown)
        out.append([shown.strip(".,!?;:"), round(t.start_s, 3), round(t.end_s, 3), emph])
    return out


class RenderFailedError(RuntimeError):
    pass


def _exists(result: object) -> bool:
    return isinstance(result, str) and Path(result).exists()


def render_plan(
    plan: DirectorPlan, ctx: Context, out: Path, *, orchestrator: Orchestrator | None = None
) -> Rendered:
    """Resolve pictures, then run the render as a job graph: every shot, the graphics layer and the
    soundtrack in parallel, then the join, then the final composite. Finished jobs are reused when a
    run is repeated (same plan, same inputs) or resumed after a crash."""
    log, work = ctx.log, ctx.workdir
    work.mkdir(parents=True, exist_ok=True)
    cache = work / "shots"
    resolved: dict[str, Resolved | None] = {}
    for shot in plan.shots:
        if shot.visual.kind in {"speaker", "fx_card", "text_card"}:
            resolved[shot.id] = None
        else:
            resolved[shot.id] = ctx.resolver.resolve(shot.visual, shot.duration_s)
            if resolved[shot.id] is None:
                log(f"  {shot.id}: no {shot.visual.kind} found, falling back to a card")
                shot.visual = Visual(kind="fx_card", query="sparks", label=shot.visual.label)
    info: list[dict] = []
    cues: list[SkinCue] = []
    jobs: list[Job] = []
    shot_ids: list[str] = []
    for k, shot in enumerate(plan.shots):
        head = head_for(shot.transition_in, shot.transition_s or None) if k > 0 else 0.0
        head = min(head, shot.duration_s * 0.5)
        r = resolved[shot.id]
        jid = f"shot:{k:02d}:{_digest(shot.model_dump(), str(r), head)}"
        shot_ids.append(jid)

        def shot_job(
            _: JobContext, shot: Shot = shot, r: Resolved | None = r, head: float = head
        ) -> list:
            out_parts = []
            for j, (spec, planned, h) in enumerate(_pieces_for(ctx, shot, r, head)):
                path = render_shot(spec, cache)
                if shot.effects:
                    ground = grid_background(work / "cards" / "vfx_ground.png", seed=3)
                    path = vfx.apply_effects(path, shot.effects, work / "vfx", ground=ground)
                first = j == 0
                out_parts.append(
                    [
                        str(path),
                        planned,
                        shot.transition_in if first else "cut",
                        h if first else 0.0,
                    ]
                )
            return out_parts

        jobs.append(
            Job(jid, shot_job, retries=1, verify=lambda res: all(Path(x[0]).exists() for x in res))
        )
        if shot.visual.kind == "fx_card":
            skin = FX_SKIN.get(shot.visual.query or "sparks", "sc_fx_sparks")
            cues.append(SkinCue(f"{shot.id}_fx", skin, shot.start_s, shot.duration_s, stage="o"))
        if shot.visual.kind == "logo_card" and r is not None:
            cues.append(
                SkinCue(f"{shot.id}_logo", "mesc_logo", shot.start_s, shot.duration_s, content={"x": 540, "y": 760, "size": 620}, images=(str(r.path),))
            )  # fmt: skip
        for n, g in enumerate(shot.graphics):
            start = shot.start_s + g.at_s
            dur = max(0.3, min(g.duration_s, plan.duration_s - start))
            cues.append(
                SkinCue(
                    f"{shot.id}_g{n}",
                    g.skin,
                    start,
                    dur,
                    content=g.content,
                    scene=g.scene,
                    stage=g.stage,
                )
            )
        if any(g.skin in GENERATED_SKINS for g in shot.graphics) and not (r is not None and r.credit):
            # a generated diagram or illustration is labelled as such (brief, part 10)
            cues.append(SkinCue(f"{shot.id}_generated", "mesc_credit", shot.start_s, shot.duration_s, content={"text": "Grafik: erzeugt (Pyro Studio)"}))
        if r is not None and r.credit:
            cues.append(
                SkinCue(
                    f"{shot.id}_credit",
                    "mesc_credit",
                    shot.start_s,
                    shot.duration_s,
                    content={"text": r.credit},
                )
            )
        info.append({"id": shot.id, "start_s": shot.start_s, "end_s": shot.end_s, "kind": shot.visual.kind, "camera": shot.camera,
                     "transition": shot.transition_in, "transition_s": shot.transition_s, "graphics": [g.skin for g in shot.graphics],
                     "effects": [e.kind for e in shot.effects], "asset": r.asset_id if r else None, "open_licence": r.open_licence if r else True, "credit": r.credit if r else None,
                     "intent": shot.intent})  # fmt: skip
    if ctx.captions:
        cues.append(
            SkinCue(
                "captions",
                "mesc_caption",
                0.0,
                plan.duration_s,
                content={"words": _caption_words(ctx), **ctx.caption_style},
            )
        )
    okey = _digest([c.__dict__ for c in cues], plan.duration_s)
    overlay_file = work / "cache" / f"overlay_{okey}.webm"

    def overlay_job(_: JobContext) -> str:
        if not overlay_file.exists():
            log(f"graphics: rendering {len(cues)} graphics (one transparent layer)")
            project = overlay.build(
                cues,
                work / "overlay_project",
                gsap_js=hyperframes.locate().gsap,
                total_s=plan.duration_s,
            )
            overlay_file.parent.mkdir(exist_ok=True)
            hyperframes.render(
                project,
                overlay_file,
                fmt="webm",
                fps=30,
                quality="draft" if ctx.quality == "draft" else "looks",
            )
        return str(overlay_file)

    events: list[dict] = []

    def audio_job(_: JobContext) -> str:
        events.extend(_sfx_events(plan, sfx_library.Picker(work / "sfx")))
        voice = render_voice(ctx.project, work / "voice.wav", pad_us=PAD_US, speed=ctx.speed)
        music = ctx.music or synth.write_wav(
            work / "music.wav", synth.music_bed(plan.duration_s + 1.0)
        )
        footage = [
            FootageAudio(Path(rr.path), s.start_s, rr.start_s, s.duration_s)
            for s in plan.shots
            if (rr := resolved.get(s.id)) is not None and rr.with_sound and rr.kind == "video"
        ]
        hits = [SfxHit(Path(e["path"]), e["at_s"], e["gain_db"]) for e in events]
        return str(mix(voice, music, hits, footage, plan.duration_s, work / "soundtrack.wav", music_gain_db=ctx.music_gain_db))

    def join_job(ctx_: JobContext) -> str:
        pieces = [
            Piece(Path(p), planned, tr, h)
            for jid in shot_ids
            for p, planned, tr, h in ctx_.results[jid]
        ]
        log(f"picture: joining {len(pieces)} clips")
        return str(join(pieces, work / "base.mp4", fps=ctx.fps))

    def final_job(ctx_: JobContext) -> str:
        return str(
            lay_overlay(
                Path(ctx_.results[join_id]),
                Path(ctx_.results[ov_id]),
                Path(ctx_.results[audio_id]),
                out,
            )
        )

    join_id = f"join:{_digest(shot_ids)}"
    ov_id, audio_id = (
        f"overlay:{okey}",
        f"audio:{_digest([s.model_dump() for s in plan.shots], str(ctx.music))}",
    )
    final_id = f"final:{_digest(join_id, ov_id, audio_id)}"
    jobs += [
        Job(ov_id, overlay_job, retries=1, verify=_exists),
        Job(audio_id, audio_job, retries=1, verify=_exists),
        Job(join_id, join_job, deps=tuple(shot_ids), retries=1, verify=_exists),
        Job(final_id, final_job, deps=(join_id, ov_id, audio_id), retries=1),
    ]
    orch = orchestrator or Orchestrator(
        work / "jobs.json", max_workers=4, log=lambda m: log("  " + m)
    )
    report = orch.run(jobs)
    if not report.ok:
        bad = {
            k: report.states[k].error or report.states[k].status
            for k in report.of("failed") + report.of("blocked")
        }
        raise RenderFailedError(f"render jobs failed: {bad}")
    if (
        not events
    ):  # the audio job was skipped on a resumed run: rebuild the event list for the record
        events.extend(_sfx_events(plan, sfx_library.Picker(work / "sfx")))
    return Rendered(out, plan.duration_s, info, cues, events, Path(report.result(audio_id)))


def probe_duration(path: Path) -> float:
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                          capture_output=True, text=True, check=True)  # fmt: skip
    return float(done.stdout.strip())
