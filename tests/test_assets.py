import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from pyro_studio.assets.fetch import credit_text, openly_licensed
from pyro_studio.project.models import Asset
from pyro_studio.render.credit import credit_filter


def test_credit_text_strips_handle_and_localizes() -> None:
    assert credit_text("@PyroNord") == "Quelle: PyroNord"
    assert credit_text("PyroNord", language="en") == "Source: PyroNord"


def test_openly_licensed_only_for_creative_commons() -> None:
    assert openly_licensed("Creative Commons Attribution license (reuse allowed)")
    assert not openly_licensed(None)
    assert not openly_licensed("Standard YouTube License")


def test_third_party_asset_requires_source_and_credit() -> None:
    with pytest.raises(ValidationError, match="credit_text"):
        Asset(id="a", kind="footage", path="x", sha256="0", origin="third_party")
    ok = Asset(
        id="a",
        kind="footage",
        path="x",
        sha256="0",
        origin="third_party",
        source_url="https://example.com/v",
        credit_text="Quelle: X",
    )
    assert ok.credit_text == "Quelle: X"


def test_credit_filter_escapes_special_characters() -> None:
    f = credit_filter("Quelle: A'B 100%", 1.0, 3.5)
    assert "A\\'B" in f
    assert "100\\%" in f
    assert "Quelle\\:" in f


def test_credit_filter_renders_in_ffmpeg(tmp_path: Path) -> None:
    out = tmp_path / "c.mp4"
    done = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=1080x1920:d=2",
            "-vf",
            credit_filter("Quelle: PyroNord", 0.5, 1.5),
            "-pix_fmt",
            "yuv420p",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert out.stat().st_size > 0


def test_fetch_image_rejects_broken_creator_name(tmp_path: Path) -> None:
    from pyro_studio.assets.fetch import FetchError, fetch_image

    with pytest.raises(FetchError, match="broken characters"):
        fetch_image("https://example.com/a.jpg", tmp_path, creator="R�der")
