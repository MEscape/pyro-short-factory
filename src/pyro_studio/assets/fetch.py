"""Download third-party footage from a URL and record who made it.

A credit is not a licence. The asset stores the creator, the source URL and the licence the
platform reports, and the quality report flags anything that is not openly licensed so the
creator of the Short decides knowingly.
"""

import hashlib
import shutil
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import truststore
import yt_dlp

from pyro_studio.project.models import Asset, new_id
from pyro_studio.project.store import sha256_of

# Best H.264 up to 1080 x 1920 (vertical Shorts are 1080 wide, 1920 tall), then any single MP4.
FORMAT = "bv*[ext=mp4][vcodec^=avc1][height<=1920]+ba[ext=m4a]/b[ext=mp4][height<=1920]/b"


class FetchError(RuntimeError):
    pass


def credit_text(creator: str, *, language: str = "de", label: str | None = None) -> str:
    prefix = label or {"de": "Quelle", "en": "Source"}.get(language, "Source")
    return f"{prefix}: {creator.strip().lstrip('@')}"


def openly_licensed(license_name: str | None) -> bool:
    return bool(
        license_name
        and license_name.lower().startswith(("creative commons", "cc", "public domain", "pexels", "pixabay"))
    )


def _download(url: str, dest: Path) -> tuple[dict[str, Any], Path]:
    options: dict[str, Any] = {
        "outtmpl": str(dest / "%(id)s.%(ext)s"),
        "format": FORMAT,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
        "nopart": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        try:
            info = ydl.extract_info(url, download=True)
        except yt_dlp.utils.YoutubeDLError as error:
            # Windows can refuse the final rename; the merged temp file is complete.
            info = ydl.extract_info(url, download=False)
            temp = dest / f"{info['id']}.temp.mp4"
            if not temp.exists():
                raise FetchError(f"download failed: {str(error)[:300]}") from error
            final = dest / f"{info['id']}.mp4"
            shutil.copyfile(temp, final)
            temp.unlink()
            return info, final
    path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
    if not path.exists():
        raise FetchError(f"expected file missing: {path.name}")
    return info, path


def fetch_footage(url: str, dest: Path, *, language: str = "de") -> Asset:
    """Download `url` into `dest` and return a third_party Asset with creator credit."""
    truststore.inject_into_ssl()
    dest.mkdir(parents=True, exist_ok=True)
    info, path = _download(url, dest)
    creator = info.get("uploader") or info.get("channel")
    if not creator:
        raise FetchError("the platform reported no creator; add one by hand before using this clip")
    return Asset(
        id=new_id("ast"),
        kind="footage",
        path=str(path.resolve()),
        sha256=sha256_of(path),
        origin="third_party",
        source_url=str(info.get("webpage_url") or url),
        creator=str(creator),
        license=info.get("license"),
        credit_text=credit_text(str(creator), language=language),
        retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )


def fetch_image(
    url: str, dest: Path, *, creator: str, source_url: str | None = None, label: str = "Bild"
) -> Asset:
    """Download one image (for example a product photo) and record who it belongs to."""
    if "�" in creator:
        raise FetchError("the creator name has broken characters; check the terminal encoding")
    truststore.inject_into_ssl()
    request = urllib.request.Request(  # noqa: S310 - the caller passes an http(s) URL
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36"
        },
    )
    if urllib.parse.urlparse(url).scheme not in {"http", "https"}:
        raise FetchError("only http and https URLs are supported")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            data = response.read()
    except OSError as error:
        raise FetchError(f"download failed: {type(error).__name__}") from error
    if data[:3] == bytes([0xFF, 0xD8, 0xFF]):
        suffix = ".jpg"
    elif data[:4] == bytes([0x89]) + b"PNG":
        suffix = ".png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        suffix = ".webp"
    else:
        raise FetchError("the URL did not return a JPEG, PNG or WebP image")
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / f"{hashlib.sha256(data).hexdigest()[:16]}{suffix}"
    path.write_bytes(data)
    return Asset(
        id=new_id("ast"),
        kind="image",
        path=str(path.resolve()),
        sha256=sha256_of(path),
        origin="third_party",
        source_url=source_url or url,
        creator=creator,
        credit_text=credit_text(creator, label=label),
        retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
