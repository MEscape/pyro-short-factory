"""The 13 steps of the master prompt on generated footage and generated assets, offline.

Speech recognition is replaced by a fixed transcript (the engine is tested on its own); everything
else is the real code: ingest, analysis, enhancement, story edit, director, assets, graphics, VFX,
sound, transitions, render with the real HyperFrames renderer, QC, correction by language, undo,
version history and the Resolve export. Slow: renders real video.
"""

import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from pyro_studio.audio.mix import mix
from pyro_studio.creative import plan_actions
from pyro_studio.creative.chat_edit import Proposal, apply_proposal
from pyro_studio.director import pipeline
from pyro_studio.director.edit_plan import apply_plan, parse_plan
from pyro_studio.director.plan import Effect
from pyro_studio.director.repair import enforce_max_shot
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops, versions
from pyro_studio.project.models import Asset, Source, Transcript, Word
from pyro_studio.project.store import ProjectStore, sha256_of
from pyro_studio.quality import pixel_qc, rhythm
from pyro_studio.render.cut import render_voice
from pyro_studio.resolve_export import export_fcpxml, validate_fcpxml
from pyro_studio.speech.segmenter import plan_story

pytestmark = pytest.mark.slow

SPEECH = (
    "Das hier ist der lauteste Hammer in Deutschland. aeh Entschuldigung. "
    "Auf Platz 2 der Gaoo Hammer fuer 16 Euro. Jedes Rohr hat 30 mm Kaliber. "
    "Welchen Artikel wuerdet ihr euch holen"
)


def _generate_footage(folder: Path) -> tuple[Path, list[Word]]:
    """A 1280x720 'talking head' (test pattern) with a tone burst under every word."""
    words, t = [], 0.4
    for i, text in enumerate(SPEECH.split()):
        dur = 0.38 if len(text) > 3 else 0.22
        words.append(Word(id=f"w{i:04d}", text=text, start_us=round(t * 1e6), end_us=round((t + dur) * 1e6)))
        t += dur + (0.45 if text.endswith(".") else 0.06)
    total = t + 0.6
    gate = "+".join(f"between(t\\,{w.start_us / 1e6:.2f}\\,{w.end_us / 1e6:.2f})" for w in words)
    raw = folder / "raw.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30000/1001:d={total:.2f}",
         "-f", "lavfi", "-i", f"sine=frequency=180:sample_rate=48000:duration={total:.2f}", "-af", f"volume='0.3*({gate})':eval=frame",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(raw)],
        check=True,
    )  # fmt: skip
    return raw, words


def _generate_assets(folder: Path) -> tuple[Path, Path]:
    img = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 60, 860, 540), 40, fill=(200, 40, 40, 255), outline=(255, 255, 255, 255), width=12)
    d.text((300, 280), "GENERATED PRODUCT", fill="white")
    product = folder / "product.png"
    img.save(product)
    clip = folder / "stock.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=720x1280:r=30000/1001", "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
    return product, clip


def test_the_thirteen_steps(tmp_path: Path) -> None:
    from pyro_studio.audio.synth import music_bed, write_wav

    # 1 upload raw video and assets, create the project
    raw, words = _generate_footage(tmp_path)
    product, stock = _generate_assets(tmp_path)
    store = ProjectStore(tmp_path / "proj")
    project = store.create("e2e")
    total_us = round(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(raw)], capture_output=True, text=True, check=True).stdout) * 1e6)
    project.sources.append(Source(id="src_main", path=str(raw), sha256=sha256_of(raw), duration_us=total_us))
    p_asset = Asset(id="ast_product", kind="image", path=str(product), sha256=sha256_of(product), origin="user", label="Gaoo Hammer")
    s_asset = Asset(id="ast_stock", kind="footage", path=str(stock), sha256=sha256_of(stock), origin="third_party", source_url="https://example.org/stock", creator="Test Creator", license="CC0", credit_text="Quelle: Test Creator (CC0)")
    project.assets += [p_asset, s_asset]
    # 2 the optional brief is read; 3 analysis of video and audio
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(raw)], capture_output=True, text=True, check=True).stdout)
    assert probe["streams"][0]["width"] == 1280
    # 4 transcript with word timestamps
    project.transcripts = [Transcript(source_id="src_main", language="de", engine="fixture", ran_on="local", words=tuple(words))]
    project = ops.apply(project, ops.SetStory(segments=tuple(plan_story(project.transcripts[0]))), actor="system", reason="split at pauses")
    # 6 remove the mistake ("aeh Entschuldigung.")
    mistake = next(s for s in project.story if "aeh" in " ".join(w.text for t in project.transcripts for w in t.words if w.id in s.word_ids))
    project = ops.apply(project, ops.RemoveSegment(segment_id=mistake.id), actor="system", reason="a retake: removed")
    store.save(project)
    # 5 speech enhancement
    voice = render_voice(project, tmp_path / "voice.wav", pad_us=pipeline.PAD_US, speed=project.voice_speed, enhance=True)
    assert voice.stat().st_size > 10_000
    # 7 and 8: story, hook, director plan; products recognised from the speech, assets assigned
    prep = pipeline.Prepared(store, project, {"Gaoo Hammer": p_asset.id}, None)
    plan, tokens = pipeline.plan_for(prep, project.voice_speed)
    plan = enforce_max_shot(plan)
    assert plan.shots[0].visual.kind == "speaker" and any(s.visual.kind == "product_image" for s in plan.shots)
    project = ops.apply(project, plan_ops.SetPlan(plan=plan), actor="director", reason="rules director")
    # 9 graphics and captions are in the plan (price tag, rank) and in the render; 10 VFX through an operation
    target = next(s for s in project.director_plan.shots if s.visual.kind == "product_image")  # type: ignore[union-attr]
    project = ops.apply(project, plan_ops.AddVfx(shot_id=target.id, effect=Effect(kind="glow", strength=0.5)), actor="user")
    stock_shot = project.director_plan.shots[2]  # type: ignore[union-attr]
    project = ops.apply(project, plan_ops.AssignAsset(shot_id=stock_shot.id, visual=plan_ops.Visual(kind="stock_video", asset_id=s_asset.id)), actor="user")
    # 11 sound: music bed (user supplied here), sound effects from the plan, transitions
    music = write_wav(tmp_path / "bed.wav", music_bed(plan.duration_s + 1.0))
    # 12 render with the real renderer, then quality control
    out = tmp_path / "short.mp4"
    _, rendered = pipeline.direct(pipeline.Prepared(store, project, prep.product_assets, None), out, tmp_path / "work", plan=project.director_plan, music=music, quality="draft", log=lambda m: None)
    assert out.stat().st_size > 100_000
    report = rhythm.evaluate(out.with_suffix(".render.json"), out)
    assert report.shots >= 6 and report.transition_kinds >= 1 and report.pixel_cuts_per_s is not None
    findings = pixel_qc.analyse(out, out.with_suffix(".render.json"), tmp_path / "work")
    assert not [f for f in findings if f.severity == "high" and f.kind in {"black_frames", "speech_masking"}], findings
    assert any(e["category"] in {"whoosh", "impact", "swipe", "pop", "shine", "tick"} for e in rendered.sfx)
    # 13 review and correct: a timestamp plan, a plain-language action, undo, versions, export
    snap = versions.snapshot(store, project, "before corrections")
    lines = parse_plan(project, "1 zoom\n3 Text Laut", spoken_text=" ".join(t.text for t in tokens))
    project = apply_plan(project, lines)
    proposal = Proposal(explanation="captions higher", actions=[plan_actions.CaptionSettings(type="caption_settings", patch={"y": 1200})])
    project, applied = apply_proposal(project, proposal)
    assert project.captions_config.y == 1200 and applied
    undone = ops.undo(project)
    assert undone.captions_config.y == 1330
    store.save(project)
    assert versions.revert(store, snap.number).director_plan is not None
    media = {s.id: out for s in plan.shots} | {f"{s.id}#in": s.start_s for s in plan.shots} | {"overlay": next((tmp_path / "work" / "cache").glob("overlay_*.webm")), "soundtrack": tmp_path / "work" / "soundtrack.wav"}
    fcp = export_fcpxml(plan.model_dump(mode="json"), json.loads(out.with_suffix(".render.json").read_text(encoding="utf-8")), media, tmp_path / "short.fcpxml")
    assert validate_fcpxml(fcp, len(plan.shots), plan.duration_s) == []
    _ = mix


def test_an_agent_can_render_one_scene_and_look_at_it(tmp_path: Path) -> None:
    from pyro_studio.agent_tools import Workspace
    from pyro_studio.director.plan import DirectorPlan, Shot, Visual

    raw, words = _generate_footage(tmp_path)
    store = ProjectStore(tmp_path / "ws" / "demo")
    project = store.create("demo")
    total_us = round(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(raw)], capture_output=True, text=True, check=True).stdout) * 1e6)
    project.sources.append(Source(id="src_main", path=str(raw), sha256=sha256_of(raw), duration_us=total_us))
    project.transcripts = [Transcript(source_id="src_main", language="de", engine="fixture", ran_on="local", words=tuple(words))]
    project = ops.apply(project, ops.SetStory(segments=tuple(plan_story(project.transcripts[0]))), actor="system")
    plan = DirectorPlan(duration_s=4.0, shots=[Shot(id="s0", start_s=0, end_s=2, visual=Visual(kind="speaker")), Shot(id="s1", start_s=2, end_s=4, visual=Visual(kind="fx_card", query="sparks"))])
    project = ops.apply(project, plan_ops.SetPlan(plan=plan), actor="system")
    store.save(project)
    frame = Workspace(tmp_path / "ws").render_scene_preview("demo", "s1", 0.8)
    with Image.open(frame) as im:
        assert im.size == (1080, 1920)
