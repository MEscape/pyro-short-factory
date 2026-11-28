"""One command from a raw recording to a finished Short.

Steps that are already done are skipped, so a failed run can be repeated without paying twice
for speech recognition or downloads. Product photos are fetched for products whose spelling and
photo source are in the lexicon; anything else needs an explicit asset.
"""

import tempfile
from collections.abc import Callable
from pathlib import Path

from pyro_studio.assets.fetch import fetch_footage, fetch_image
from pyro_studio.creative.build import BuildError, BuildResult, build_short
from pyro_studio.creative.lexicon import PRODUCT_IMAGES, find_product, find_retailer
from pyro_studio.creative.offer_planner import has_offer_list
from pyro_studio.creative.planner import _norm
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Asset, Project
from pyro_studio.project.store import ProjectStore, make_source
from pyro_studio.render.cut import cut_list
from pyro_studio.speech.groq_stt import extract_audio, transcribe
from pyro_studio.speech.segmenter import plan_story

Log = Callable[[str], None]


def _duration_us(video: Path) -> int:
    import json
    import subprocess

    done = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    return round(float(json.loads(done.stdout)["format"]["duration"]) * 1_000_000)


def _spoken(project: Project) -> str:
    words = [_norm(w.text) for t in project.transcripts for w in t.words]
    return " ".join(words)


def _asset_for(project: Project, source_url: str, image_url: str) -> Asset | None:
    return next(
        (
            a
            for a in project.assets
            if a.source_url in {source_url, image_url} and a.kind == "image"
        ),
        None,
    )


def ensure_product_image(project: Project, name: str, dest: Path) -> Asset:
    if name not in PRODUCT_IMAGES:
        raise BuildError(
            f"no verified photo source for {name!r}; add it to the lexicon or pass an asset"
        )
    image_url, page, creator = PRODUCT_IMAGES[name]
    existing = _asset_for(project, page, image_url)
    if existing is not None and existing.creator == creator and Path(existing.path).exists():
        return existing
    asset = fetch_image(image_url, dest, creator=creator, source_url=page)
    project.assets.append(asset)
    return asset


def make_short(
    raw_video: Path,
    project_dir: Path,
    out: Path,
    *,
    payoff_url: str | None = None,
    payoff_start_s: float = 17.2,
    payoff_seconds: float = 8.6,
    voice_speed: float | None = None,
    quality: str = "looks",
    captions: bool | None = None,
    log: Log = print,
) -> BuildResult:
    store = ProjectStore(project_dir)
    project = store.load() if store.file.exists() else store.create(raw_video.stem)
    # explicit arguments win; otherwise the project remembers earlier edits (chat, studio)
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
        segments = plan_story(project.transcripts[0])
        project = ops.apply(
            project, ops.SetStory(segments=segments), actor="system", reason="initial split"
        )
        store.save(project)

    text = _spoken(project)
    products = find_product(text)
    retailer = find_retailer(text)
    items: dict[str, str] = {}
    product_asset: str | None = None
    if has_offer_list(project):
        log(f"format: list video ({', '.join(n for n, _, _ in products)})")
        for name, _, _ in products:
            if name in PRODUCT_IMAGES:
                log(f"image: {name}")
                items[name] = ensure_product_image(project, name, project_dir / "assets").id
    elif products:
        name = products[0][0]
        log(f"format: single product ({name})")
        product_asset = ensure_product_image(project, name, project_dir / "assets").id
    else:
        raise BuildError(
            "no known product is named in the speech; use build-short with explicit assets"
        )
    payoff_asset = None
    if payoff_url and product_asset:
        known = next((a for a in project.assets if a.source_url == payoff_url), None)
        if known is None:
            log("footage: downloading the payoff clip with creator credit")
            known = fetch_footage(payoff_url, project_dir / "assets")
            project.assets.append(known)
        payoff_asset = known.id
    store.save(project)
    voice_speed = project.voice_speed if voice_speed is None else voice_speed
    captions = project.captions if captions is None else captions

    log(f"build: {len(cut_list(project))} cuts, voice x{voice_speed}, quality {quality}")
    result = build_short(
        project,
        project_dir / "build",
        out,
        product_asset=product_asset,
        item_assets=items or None,
        retailer=retailer,
        payoff_asset=payoff_asset,
        payoff_start_s=payoff_start_s,
        payoff_seconds=payoff_seconds,
        quality=quality,
        voice_speed=voice_speed,
        captions=captions,
    )
    store.save(result.project)
    return result
