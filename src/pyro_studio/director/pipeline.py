"""Raw recording to finished Short through the director: prepare, plan, render, check.

`prepare` is the same grounding as the older `make_short` (hash and probe, transcribe, split the
story, fetch the verified photos of named products); `direct` plans and renders.
"""

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pyro_studio.assets.fetch import fetch_image
from pyro_studio.audio import music_library
from pyro_studio.creative.lexicon import PRODUCT_IMAGES, find_product, find_retailer
from pyro_studio.creative.planner import _norm, drop_outro_segments
from pyro_studio.director.beats import PAD_US, timeline_tokens
from pyro_studio.director.execute import Context, Rendered, Resolved, Resolver, render_plan
from pyro_studio.director.plan import DirectorPlan, Visual, fact_violations
from pyro_studio.director.repair import align_to_beats
from pyro_studio.director.rules import DirectorInputs, plan_rules
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore, make_source
from pyro_studio.render.cut import cut_list
from pyro_studio.render.face import detect_face
from pyro_studio.speech.groq_stt import extract_audio, transcribe
from pyro_studio.speech.segmenter import plan_story

Log = Callable[[str], None]
TAIL_S = 0.35


@dataclass(frozen=True)
class Prepared:
    store: ProjectStore
    project: Project
    product_assets: dict[str, str]
    retailer: str | None


class ProjectResolver:
    """Resolves visuals that name a project asset; others fall through to `next_`."""

    def __init__(self, project: Project, next_: Resolver | None = None) -> None:
        self.project, self.next_ = project, next_

    def resolve(self, visual: Visual, duration_s: float) -> Resolved | None:
        if visual.asset_id:
            a = next((x for x in self.project.assets if x.id == visual.asset_id), None)
            if a is not None and Path(a.path).exists():
                kind = "video" if a.kind == "footage" else "image"
                start = 0.0
                if kind == "video":
                    from pyro_studio.assets.stock import best_start

                    start = best_start(Path(a.path), duration_s)
                return Resolved(
                    Path(a.path), kind, a.credit_text if a.origin == "third_party" else None, a.id, start,
                    with_sound=visual.kind == "payoff",
                )  # fmt: skip
        return self.next_.resolve(visual, duration_s) if self.next_ else None


def _duration_us(video: Path) -> int:
    import subprocess

    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video)],
                          capture_output=True, text=True, check=True)  # fmt: skip
    return round(float(json.loads(done.stdout)["format"]["duration"]) * 1_000_000)


def prepare(raw_video: Path, project_dir: Path, log: Log = print) -> Prepared:
    store = ProjectStore(project_dir)
    project = store.load() if store.file.exists() else store.create(raw_video.stem)
    if not project.sources:
        log("source: hashing and probing the recording")
        project.sources.append(make_source("src_main", raw_video, _duration_us(raw_video)))
        store.save(project)
    source = project.sources[0]
    if not project.transcripts:
        log("speech: transcribing in the cloud (Groq Whisper, word timestamps)")
        with tempfile.TemporaryDirectory() as tmp:
            audio = extract_audio(Path(source.path), Path(tmp) / "speech.mp3")
            project.transcripts = [transcribe(audio, source.id)]
        store.save(project)
    if not project.story:
        log("story: splitting the speech at pauses")
        project = ops.apply(
            project,
            ops.SetStory(segments=plan_story(project.transcripts[0])),
            actor="system",
            reason="initial split",
        )
        store.save(project)
    for seg_id in drop_outro_segments(project):
        project = ops.apply(
            project,
            ops.RemoveSegment(segment_id=seg_id),
            actor="system",
            reason="closing thank-you cut",
        )
    text = " ".join(_norm(w.text) for t in project.transcripts for w in t.words)
    product_assets: dict[str, str] = {}
    for name, _, _ in find_product(text):
        if name in PRODUCT_IMAGES:
            url, page, creator = PRODUCT_IMAGES[name]
            known = next(
                (
                    a
                    for a in project.assets
                    if a.label == name and a.kind == "image" and Path(a.path).exists()
                ),
                None,
            )
            if known is None:
                log(f"image: {name}")
                known = fetch_image(
                    url, project_dir / "assets", creator=creator, source_url=page
                ).model_copy(update={"label": name})
                project.assets.append(known)
            product_assets[name] = known.id
    store.save(project)
    return Prepared(store, project, product_assets, find_retailer(text))


def caption_style(project: Project) -> dict:
    """The caption settings of the project as parameters of the caption skin."""
    c = project.captions_config
    return {"y": c.y, "size": c.size, "max_words": c.max_words, "color": c.emphasis_color, "uppercase": c.uppercase}


def source_fps(video: Path) -> str:
    """The frame rate of the recording as ffmpeg's rational, when it is a standard one."""
    import subprocess

    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip()
    try:
        num, den = (int(x) for x in out.split("/"))
        value = num / den
    except (ValueError, ZeroDivisionError):
        return "30000/1001"
    standard = {23.976: "24000/1001", 24.0: "24", 25.0: "25", 29.97: "30000/1001", 30.0: "30", 50.0: "50", 59.94: "60000/1001", 60.0: "60"}
    nearest = min(standard, key=lambda k: abs(k - value))
    return standard[nearest] if abs(nearest - value) < 0.05 else "30"


def timeline_duration(project: Project, speed: float) -> float:
    return sum((b - a) for _, a, b in cut_list(project, pad_us=PAD_US)) / 1e6 / speed + TAIL_S


def plan_for(prep: Prepared, speed: float, *, seed: int = 7) -> tuple[DirectorPlan, list]:
    tokens = timeline_tokens(prep.project, speed=speed)
    duration = timeline_duration(prep.project, speed)
    plan = plan_rules(DirectorInputs(tokens, duration, prep.product_assets, prep.retailer, seed))
    return plan, tokens


def make_context(prep: Prepared, workdir: Path, tokens: list, resolver: Resolver | None = None, music: Path | None = None, quality: str = "looks", log: Log = print) -> Context:
    """Everything a render or a preview needs from the project: speaker framing, fps, settings."""
    speed = prep.project.voice_speed
    src = prep.project.sources[0]
    first = cut_list(prep.project, pad_us=PAD_US)[0]
    face = detect_face(Path(src.path), first[1] / 1e6, min(first[2] / 1e6, first[1] / 1e6 + 40))
    ctx = Context(
        prep.project, workdir, speed, face, resolver or ProjectResolver(prep.project), tokens, music, quality, log=log,
        fps=source_fps(Path(src.path)), music_gain_db=prep.project.music.gain_db,
        captions=prep.project.captions_config.enabled and prep.project.captions,
        caption_style=caption_style(prep.project), stabilise=prep.project.render_settings.stabilise,
    )  # fmt: skip
    from pyro_studio.creative.planner import EMPHASIS_WORDS

    ctx.emphasis = set(EMPHASIS_WORDS)
    return ctx


def direct(
    prep: Prepared, out: Path, workdir: Path, *, resolver: Resolver | None = None, plan: DirectorPlan | None = None,
    quality: str = "looks", log: Log = print, music: Path | None = None,
) -> tuple[DirectorPlan, Rendered]:  # fmt: skip
    speed = prep.project.voice_speed
    base_plan, tokens = plan_for(prep, speed)
    plan = plan or base_plan
    spoken = " ".join(t.text for t in tokens)
    problems = fact_violations(plan, spoken)
    if problems:
        raise ValueError("graphics show facts that were not spoken: " + "; ".join(problems))
    workdir.mkdir(parents=True, exist_ok=True)
    chosen = None
    if music is None:
        wpm = len(tokens) / max(plan.duration_s, 1) * 60
        tracks = music_library.load()
        wanted = prep.project.music.track_id
        chosen = next((t for t in tracks if t.id == wanted), None) if wanted else None
        chosen = chosen or music_library.pick(tracks, plan.music_mood, wpm)
        if chosen is not None:
            music = music_library.prepare_bed(
                chosen, plan.duration_s + 1.0, workdir / "music_bed.wav"
            )
            plan = align_to_beats(plan, music_library.beat_times(chosen, 0.0, plan.duration_s))
            log(
                f"music: {chosen.title} ({chosen.creator}, {chosen.bpm:.0f} BPM, {chosen.key}) for mood '{plan.music_mood}'"
            )
    ctx = make_context(prep, workdir, tokens, resolver, music, quality, log)
    rendered = render_plan(plan, ctx, out)
    record = {
        "duration_s": rendered.duration_s,
        "shots": rendered.shots,
        "graphics": [
            {"skin": c.skin, "start_s": round(c.start_s, 3), "duration_s": round(c.duration_s, 3)}
            for c in rendered.cues
        ],
        "sfx": [{k: v for k, v in e.items() if k != "path"} for e in rendered.sfx],
        "plan": plan.model_dump(mode="json"),
        "music": None
        if chosen is None
        else {
            "id": chosen.id,
            "title": chosen.title,
            "creator": chosen.creator,
            "source_url": chosen.source_url,
            "license": chosen.license,
            "bpm": chosen.bpm,
        },
    }
    out.with_suffix(".render.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return plan, rendered
