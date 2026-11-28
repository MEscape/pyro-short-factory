from pathlib import Path
from typing import Any

import pytest

from pyro_studio.creative import pipeline
from pyro_studio.creative.build import BuildError
from pyro_studio.creative.lexicon import PRODUCT_IMAGES, find_product, find_retailer
from pyro_studio.project.models import Asset, Project, Transcript, Word
from pyro_studio.project.store import ProjectStore


def test_every_product_with_a_name_has_a_verified_photo_source() -> None:
    assert set(PRODUCT_IMAGES) >= {
        "Pyro-Superstars",
        "Pyro Kiste",
        "Dicke Brummer XXL",
        "Gaoo Hammer",
    }
    for url, page, creator in PRODUCT_IMAGES.values():
        assert url.startswith("https://") and page.startswith("https://") and creator
        assert "�" not in creator


def test_products_and_retailers_are_found_in_normalised_speech() -> None:
    assert [n for n, _, _ in find_product("das ist der gau hammer und kostet")] == ["Gaoo Hammer"]
    assert find_retailer("bei aldi süd gibt es") == "Aldi Süd"
    assert find_retailer("bei aldi nord") == "Aldi Nord"
    assert find_retailer("nichts hier") is None


def _asset(url: str, creator: str, path: Path) -> Asset:
    return Asset(
        id="ast_1",
        kind="image",
        path=str(path),
        sha256="0",
        origin="third_party",
        source_url=url,
        creator=creator,
        credit_text=f"Bild: {creator}",
    )


def test_product_photo_is_fetched_once_and_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_fetch(
        url: str, dest: Path, *, creator: str, source_url: str | None = None, **_: Any
    ) -> Asset:
        calls.append(url)
        file = tmp_path / "img.jpg"
        file.write_bytes(b"x")
        return _asset(source_url or url, creator, file)

    monkeypatch.setattr(pipeline, "fetch_image", fake_fetch)
    project = Project(title="t")
    first = pipeline.ensure_product_image(project, "Gaoo Hammer", tmp_path)
    again = pipeline.ensure_product_image(project, "Gaoo Hammer", tmp_path)
    assert first is again
    assert len(calls) == 1
    assert len(project.assets) == 1


def test_unknown_product_has_no_photo_source(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="no verified photo source"):
        pipeline.ensure_product_image(Project(title="t"), "Mystery Rocket", tmp_path)


def test_make_short_runs_every_step_once_and_resumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "raw.mp4"
    raw.write_bytes(b"video")
    words = tuple(
        Word(id=f"w{i}", text=t, start_us=i * 400_000, end_us=i * 400_000 + 300_000)
        for i, t in enumerate(["der", "Gaoo", "Hammer", "kostet", "16", "Euro"])
    )
    steps: list[str] = []

    monkeypatch.setattr(pipeline, "_duration_us", lambda _: 10_000_000)
    monkeypatch.setattr(pipeline, "extract_audio", lambda video, out: steps.append("audio") or out)
    monkeypatch.setattr(
        pipeline,
        "transcribe",
        lambda audio, sid: (
            steps.append("stt")
            or Transcript(source_id=sid, language="de", engine="t", ran_on="x", words=words)
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "ensure_product_image",
        lambda project, name, dest: steps.append(f"image:{name}") or _asset("u", "c", raw),
    )
    built: dict[str, Any] = {}

    def fake_build(project: Project, workdir: Path, out: Path, **kwargs: Any) -> object:
        steps.append("build")
        built.update(kwargs)
        return type("R", (), {"project": project})()

    monkeypatch.setattr(pipeline, "build_short", fake_build)
    folder = tmp_path / "proj"
    pipeline.make_short(raw, folder, tmp_path / "o.mp4", log=lambda _: None)
    assert steps == ["audio", "stt", "image:Gaoo Hammer", "build"]
    assert built["product_asset"] == "ast_1"
    assert built["voice_speed"] == 1.1
    steps.clear()
    pipeline.make_short(raw, folder, tmp_path / "o.mp4", log=lambda _: None)
    assert "stt" not in steps  # transcript is kept in the project, not paid for twice
    assert ProjectStore(folder).load().story
