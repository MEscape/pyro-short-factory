import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from pyro_studio.assets.textures import save_paper
from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.graphics import hyperframes
from pyro_studio.graphics.components import CATALOG, Ctx, render_cue
from pyro_studio.graphics.compose import build_project


def _assets(tmp_path: Path) -> dict[str, AssetRef]:
    save_paper(tmp_path / "bg.png", 108, 192)
    Image.new("RGBA", (400, 200), (200, 30, 30, 255)).save(tmp_path / "p.png")
    return {
        "bg": AssetRef(path=str(tmp_path / "bg.png")),
        "prod": AssetRef(path=str(tmp_path / "p.png"), credit_text="Bild: Shop"),
    }


def _plan(tmp_path: Path, **overrides: object) -> ScenePlan:
    cues = (
        Cue(id="a", component="product", start_s=0.0, end_s=3.0, params={"image": "prod"}),
        Cue(id="b", component="spec_line", start_s=1.0, end_s=3.0, params={"text": "30 <mm>"}),
    )
    data: dict[str, object] = {
        "duration_s": 3.0,
        "background": "bg",
        "assets": _assets(tmp_path),
        "cues": cues,
    }
    return ScenePlan.model_validate({**data, **overrides})


def test_cue_must_end_after_it_starts() -> None:
    with pytest.raises(ValidationError, match="end_s"):
        Cue(id="x", component="cta", start_s=2.0, end_s=1.0)


def test_plan_rejects_duplicate_ids_late_cues_and_missing_background(tmp_path: Path) -> None:
    dup = (
        Cue(id="a", component="cta", start_s=0, end_s=1),
        Cue(id="a", component="cta", start_s=1, end_s=2),
    )
    with pytest.raises(ValidationError, match="unique"):
        _plan(tmp_path, cues=dup)
    late = (Cue(id="a", component="cta", start_s=0, end_s=9),)
    with pytest.raises(ValidationError, match="end after"):
        _plan(tmp_path, cues=late)
    with pytest.raises(ValidationError, match="background"):
        _plan(tmp_path, background="nope")


def test_catalog_has_the_planned_components() -> None:
    assert {
        "product",
        "kicker",
        "spec_line",
        "badge",
        "price_tag",
        "pictogram",
        "cta",
        "footage",
    } <= set(CATALOG)


def test_unknown_component_and_unknown_params_are_rejected() -> None:
    ctx = Ctx(sizes={})
    with pytest.raises(ValueError, match="unknown component"):
        render_cue(Cue(id="x", component="sparkle", start_s=0, end_s=1), ctx)
    with pytest.raises(ValidationError):
        render_cue(
            Cue(id="x", component="cta", start_s=0, end_s=1, params={"text": "?", "bogus": 1}), ctx
        )
    with pytest.raises(ValueError, match="unknown pictogram"):
        render_cue(
            Cue(id="x", component="pictogram", start_s=0, end_s=1, params={"kind": "zzz"}), ctx
        )


def test_build_project_writes_composition_with_assets_credit_and_escaping(tmp_path: Path) -> None:
    gsap = tmp_path / "gsap.js"
    gsap.write_text("// stub")
    plan = _plan(tmp_path, punches=(1.5,))
    out = build_project(plan, tmp_path / "proj", gsap_js=gsap)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'data-composition-id="root"' in index
    assert 'data-duration="3.000"' in index
    assert "30 &lt;mm&gt;" in index  # user text is escaped
    assert "Bild: Shop" in index  # credit shown while the credited asset is on screen
    assert (out / "assets" / "prod.png").exists()
    assert "window.__timelines" in index
    assert 'tl.set("#flash"' in index  # flash is set, not fromTo, so it never washes out frame 0


def test_cue_with_asset_missing_from_plan_fails(tmp_path: Path) -> None:
    gsap = tmp_path / "gsap.js"
    gsap.write_text("//")
    bad = (Cue(id="a", component="product", start_s=0, end_s=1, params={"image": "ghost"}),)
    with pytest.raises(KeyError):
        build_project(_plan(tmp_path, cues=bad), tmp_path / "proj", gsap_js=gsap)


@pytest.mark.slow
def test_real_render_produces_vertical_video(tmp_path: Path) -> None:
    try:
        renderer = hyperframes.locate()
    except hyperframes.RendererError:
        pytest.skip("HyperFrames is not installed")
    out = build_project(_plan(tmp_path), tmp_path / "proj", gsap_js=renderer.gsap)
    video = hyperframes.render(out, tmp_path / "out.mp4", quality="draft")
    probe = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=width,height:format=duration",
                "-of",
                "json",
                str(video),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert (probe["streams"][0]["width"], probe["streams"][0]["height"]) == (1080, 1920)
    assert abs(float(probe["format"]["duration"]) - 3.0) < 0.1


def test_product_is_painted_under_stickers_whatever_the_cue_order(tmp_path: Path) -> None:
    gsap = tmp_path / "gsap.js"
    gsap.write_text("//")
    cues = (
        Cue(id="price", component="price_tag", start_s=0, end_s=2, params={"text": "1 €"}),
        Cue(id="prod", component="product", start_s=0, end_s=2, params={"image": "prod"}),
        Cue(id="foot", component="kicker", start_s=0, end_s=2, params={"text": "x"}),
    )
    index = (
        build_project(_plan(tmp_path, cues=cues), tmp_path / "proj", gsap_js=gsap) / "index.html"
    ).read_text(encoding="utf-8")
    assert index.index('id="prod"') < index.index('id="price"') < index.index('id="foot"')
