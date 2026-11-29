"""Missing assets, failed render jobs, version recovery, caching: the unhappy paths."""

import json
from pathlib import Path

from PIL import Image

from pyro_studio.ai.ledger import Ledger
from pyro_studio.assets.library import LibAsset, Library, hamming, perceptual_hash
from pyro_studio.director.pipeline import ProjectResolver
from pyro_studio.director.plan import Visual
from pyro_studio.director.resolve import LibraryResolver
from pyro_studio.project.models import Asset, Project
from pyro_studio.visibility import where_it_ran


def test_a_missing_asset_is_not_resolved_and_offline_never_fetches(tmp_path: Path) -> None:
    project = Project(title="x", assets=[Asset(id="a1", kind="image", path=str(tmp_path / "gone.png"), sha256="0" * 64, origin="user")])
    resolver = LibraryResolver(Library(tmp_path / "lib"), ProjectResolver(project), online=False)
    assert resolver.resolve(Visual(kind="product_image", asset_id="a1"), 1.0) is None  # file vanished
    assert resolver.resolve(Visual(kind="stock_video", query="fireworks"), 1.0) is None  # nothing local, offline
    assert resolver.resolve(Visual(kind="logo_card", label="Lidl"), 1.0) is None


def test_library_finds_duplicates_and_keeps_manual_corrections(tmp_path: Path) -> None:
    lib = Library(tmp_path / "lib")
    img = tmp_path / "a.png"
    Image.effect_mandelbrot((64, 64), (-3, -2.5, 2, 2.5), 100).convert("RGB").save(img)
    big = tmp_path / "b.png"
    Image.open(img).resize((256, 256)).save(big)  # the same picture, another size
    first = lib.add(LibAsset(id="x1", kind="image", path=str(img), sha256="a" * 64, title="mandel", tags=("fractal",)))
    again = lib.add(LibAsset(id="x2", kind="image", path=str(big), sha256="b" * 64, title="mandel big"))
    assert again.id == first.id and hamming(perceptual_hash(img) or "0", perceptual_hash(big) or "0") <= 3
    lib.set_manual("x1", tags=["my", "tags"])
    assert lib.recognise("x1", ["ai", "guess"], "ignored").tags == ("my", "tags")  # a person's correction wins
    assert [a.id for a in lib.search("tags")] == ["x1"]


def test_where_it_ran_shows_local_cloud_and_network(tmp_path: Path) -> None:
    (tmp_path / "project.json").write_text(json.dumps({
        "transcripts": [{"engine": "whisper-large-v3", "ran_on": "groq"}],
        "assets": [{"id": "a", "label": "Gaoo Hammer", "origin": "third_party", "source_url": "https://shop.example/x"}],
    }), encoding="utf-8")  # fmt: skip
    Ledger(tmp_path / "ai_ledger.db").record(project="p", task="director_plan", model="m/x", tokens_in=1, tokens_out=1, usd=0.05, latency_ms=10, ok=True, error=None)
    steps = {(s.name, s.where) for s in where_it_ran(tmp_path)}
    assert ("speech recognition", "cloud") in steps and ("model: director_plan", "cloud") in steps
    assert ("asset Gaoo Hammer", "network") in steps and ("speech enhancement", "local") in steps


def test_baked_in_black_bars_are_cropped_away(tmp_path: Path) -> None:
    import subprocess

    from pyro_studio.assets import stock

    barred = tmp_path / "barred.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=3", "-vf", "pad=640:1136:0:388:black", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(barred)], check=True)
    cropped = stock.autocrop(barred)
    assert cropped != barred and cropped.exists()
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height", "-of", "csv=p=0", str(cropped)], capture_output=True, text=True, check=True)
    assert int(out.stdout.strip()) < 400  # the bars are gone
    clean = tmp_path / "clean.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clean)], check=True)
    assert stock.autocrop(clean) == clean


def test_licences_open_or_credited_only(tmp_path: Path) -> None:
    from pyro_studio.assets.fetch import openly_licensed
    from pyro_studio.assets.providers import STANDARD_LICENCE
    from pyro_studio.quality.pixel_qc import plan_findings

    assert all(openly_licensed(x) for x in ("CC BY-SA 4.0", "Creative Commons Attribution license (reuse allowed)", "Public domain", "Pexels License", "CC0"))
    assert not openly_licensed(STANDARD_LICENCE) and not openly_licensed(None)
    record = {"duration_s": 4.0, "graphics": [], "sfx": [],
              "shots": [{"id": "s0", "start_s": 0, "end_s": 2, "kind": "speaker", "transition": "cut", "asset": None},
                        {"id": "s1", "start_s": 2, "end_s": 4, "kind": "meme", "transition": "cut", "asset": "a", "credit": "Quelle: X", "open_licence": False}]}  # fmt: skip
    assert [f.kind for f in plan_findings(record)] == ["licence"]


def test_an_unreadable_clip_is_rejected_not_fatal(tmp_path: Path) -> None:
    lib = Library(tmp_path / "lib")
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    lib.add(LibAsset(id="v1", kind="video", path=str(bad), sha256="c" * 64, title="broken fireworks", tags=("fireworks",), duration_s=5.0))

    def checker(path: Path, query: str):  # type: ignore[no-untyped-def]
        raise RuntimeError("cannot read")

    resolver = LibraryResolver(lib, ProjectResolver(Project(title="x")), online=False, checker=checker)
    assert resolver.resolve(Visual(kind="stock_video", query="fireworks"), 1.0) is None
    assert "rejected" in lib.get("v1").tags  # type: ignore[union-attr]
