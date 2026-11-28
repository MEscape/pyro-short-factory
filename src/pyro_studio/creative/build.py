"""Build a finished Short: cut speech, planned graphics, picture, mixed sound and QC report."""

import contextlib
import json
from dataclasses import dataclass
from pathlib import Path

from pyro_studio.assets.cutout import CutoutError, white_to_alpha
from pyro_studio.assets.textures import save_paper
from pyro_studio.audio import synth
from pyro_studio.audio.mix import FootageAudio, SfxHit, mix, mux
from pyro_studio.creative.offer_planner import OfferInputs, has_offer_list, plan_offer_list
from pyro_studio.creative.plan import AssetRef
from pyro_studio.creative.planner import (
    Payoff,
    PlanInputs,
    ShortPlan,
    drop_outro_segments,
    plan_short,
    spoken_words,
)
from pyro_studio.graphics import hyperframes
from pyro_studio.graphics.compose import build_project
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Asset, Project
from pyro_studio.quality.checks import QcReport, check_video
from pyro_studio.render.cut import render_voice

PAD_US = 90_000  # silence kept around each spoken segment (about 0.18 s between sentences)


class BuildError(RuntimeError):
    pass


@dataclass(frozen=True)
class BuildResult:
    project: Project
    plan: ShortPlan
    video: Path
    report: QcReport


def _asset(project: Project, asset_id: str) -> Asset:
    found = next((a for a in project.assets if a.id == asset_id), None)
    if found is None:
        raise BuildError(f"unknown asset {asset_id}; known: {[a.id for a in project.assets]}")
    return found


def build_short(
    project: Project,
    workdir: Path,
    out: Path,
    *,
    product_asset: str | None = None,
    item_assets: dict[str, str] | None = None,
    retailer: str | None = None,
    payoff_asset: str | None = None,
    payoff_start_s: float = 17.2,
    payoff_seconds: float = 8.6,
    quality: str = "looks",
    voice_speed: float | None = None,
    captions: bool | None = None,
) -> BuildResult:
    workdir.mkdir(parents=True, exist_ok=True)
    voice_speed = project.voice_speed if voice_speed is None else voice_speed
    captions = project.captions if captions is None else captions
    if not project.story:
        raise BuildError("the project has no story yet: run transcribe and plan first")
    for seg_id in drop_outro_segments(project):  # logged and reversible like any edit
        project = ops.apply(
            project,
            ops.RemoveSegment(segment_id=seg_id),
            actor="system",
            reason="closing thank-you cut",
        )

    background = save_paper(workdir / "paper.png")
    payoff = payoff_clip = None
    if has_offer_list(project, pad_us=PAD_US):
        items = {}
        for name, asset_id in (item_assets or {}).items():
            asset = _asset(project, asset_id)
            path = Path(asset.path)
            with contextlib.suppress(CutoutError):
                path = white_to_alpha(path, workdir / f"item_{asset_id}.png", min_width=1100)
            items[name] = AssetRef(path=str(path), credit_text=asset.credit_text)
        plan = plan_offer_list(
            project,
            OfferInputs(AssetRef(path=str(background)), items, retailer),
            pad_us=PAD_US,
            speed=voice_speed,
            captions=captions,
        )
    else:
        if product_asset is None:
            raise BuildError("this speech names one product: pass its photo as product_asset")
        product = _asset(project, product_asset)
        product_png = Path(product.path)
        with contextlib.suppress(CutoutError):  # a cut-out or a busy background: use as supplied
            product_png = white_to_alpha(Path(product.path), workdir / "product_cutout.png")
        if payoff_asset:
            clip = _asset(project, payoff_asset)
            payoff = Payoff("payoff", payoff_start_s, payoff_seconds)
            payoff_clip = AssetRef(path=clip.path, credit_text=clip.credit_text, kind="video")
        inputs = PlanInputs(
            background=AssetRef(path=str(background)),
            product=AssetRef(path=str(product_png), credit_text=product.credit_text),
            payoff=payoff,
            payoff_asset=payoff_clip,
        )
        plan = plan_short(project, inputs, pad_us=PAD_US, speed=voice_speed, captions=captions)
    duration = plan.scene.duration_s

    voice = render_voice(project, workdir / "voice.wav", pad_us=PAD_US, speed=voice_speed)
    music = synth.write_wav(workdir / "music.wav", synth.music_bed(duration + 1.0))
    hits = []
    for sfx in plan.sfx:
        path = workdir / "sfx" / f"{sfx.name}.wav"
        if not path.exists():
            synth.render_effect(sfx.name, path)
        hits.append(SfxHit(path, sfx.at_s, sfx.gain_db))
    footage = []
    if payoff and payoff_clip and plan.payoff_at_s is not None:
        footage.append(
            FootageAudio(
                Path(payoff_clip.path),
                plan.payoff_at_s,
                payoff.media_start_s,
                duration - plan.payoff_at_s,
            )
        )
    soundtrack = mix(voice, music, hits, footage, duration, workdir / "soundtrack.wav")

    renderer = hyperframes.locate()
    scene_dir = build_project(plan.scene, workdir / "scene", gsap_js=renderer.gsap)
    silent = hyperframes.render(scene_dir, workdir / "picture.mp4", quality=quality)
    video = mux(silent, soundtrack, out)
    spoken = spoken_words(project, pad_us=PAD_US, speed=voice_speed)
    report = check_video(video, plan.scene, project, spoken)
    out.with_suffix(".plan.json").write_text(
        json.dumps(
            {
                "revision": project.revision(),
                "plan": plan.scene.model_dump(mode="json"),
                "notes": plan.notes,
                "spoken": " ".join(word for word, _, _ in spoken),
                "words": [[w, round(s, 3), round(e, 3)] for w, s, e in spoken],
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    out.with_suffix(".qc.json").write_text(report.to_json(), encoding="utf-8")
    return BuildResult(project, plan, video, report)
