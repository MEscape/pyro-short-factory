"""Fetch stock footage and retailer logos into the shared library, with licence and credit rules.

Every file keeps provider, source page, creator and licence (TD-12). Videos are normalised once
(H.264, at most 1080 px, at most 25 s, no audio) so any later shot can use them directly. Logos are
rasters from Wikimedia Commons (public-domain text logos); the trademark stays with its owner.
"""

import re
import subprocess
import urllib.parse
import uuid
from pathlib import Path

from pyro_studio.assets import providers
from pyro_studio.assets.library import LibAsset, Library, sha256_file

MAX_SECONDS = 25


def credit_for(creator: str, license_name: str) -> str:
    who = re.sub(r"\s+", " ", creator).strip()[:34] or "unbekannt"
    lic = re.sub(r"(?i)^creative commons attribution license.*", "CC BY", license_name.strip())
    return f"Quelle: {who} ({lic})"[:70]


def short_credit(text: str | None) -> str | None:
    """A credit that fits on one line of the picture, with the licence in its short form."""
    if not text:
        return text
    text = re.sub(r"(?i)creative commons attribution license \(reuse allowed\)", "CC BY", text)
    text = re.sub(r"(?i)creative commons attribution[- ]sharealike", "CC BY-SA", text)
    return text if len(text) <= 62 else text[:59].rstrip() + "..."


def _probe(path: Path) -> tuple[float, int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                          "-of", "csv=p=0:s=,", str(path)], capture_output=True, text=True, check=True).stdout.split()  # fmt: skip
    w, h = out[0].split(",")[:2]
    return float(out[1]), int(w), int(h)


def best_start(path: Path, window_s: float) -> float:
    """Start of the most active (brightest on average) window; fireworks are the bright part."""
    err = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=2,scale=160:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
                          "-f", "null", "-"], capture_output=True, text=True).stdout  # fmt: skip
    vals = [float(v) for v in re.findall(r"YAVG=([\d.]+)", err)]
    n = int(window_s * 2)
    if len(vals) <= n:
        return 0.0
    sums = [sum(vals[i : i + n]) for i in range(len(vals) - n)]
    return max(range(len(sums)), key=sums.__getitem__) / 2


def autocrop(path: Path) -> Path:
    """Stock clips sometimes carry baked-in black bars (a landscape clip in a vertical frame, or the
    reverse). Detect them and return a cropped copy beside the original; the original stays."""
    err = subprocess.run(["ffmpeg", "-ss", "0.5", "-t", "4", "-i", str(path), "-vf", "cropdetect=24:2:0", "-f", "null", "-"], capture_output=True, text=True).stderr
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", err)
    if not found:
        return path
    w, h, x, y = (int(v) for v in found[-1])
    _, full_w, full_h = _probe(path)
    if w * h > 0.92 * full_w * full_h or w < 160 or h < 160:
        return path
    out = path.with_name(f"{path.stem}_crop.mp4")
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vf", f"crop={w - w % 2}:{h - h % 2}:{x}:{y}", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)], check=True, capture_output=True)
    return out


def normalise_video(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", str(MAX_SECONDS), "-an", "-vf", "scale='min(1080,iw)':-2,fps=30000/1001",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", str(dest)], check=True, capture_output=True)  # fmt: skip
    return dest


def fetch_video(query: str, lib: Library, *, skip: set[str] | None = None, allow_standard: bool = False) -> LibAsset | None:
    """Search the providers for `query`, download the first usable clip, store it in the library."""
    skip = skip or set()
    candidates = providers.search_all(query, "video")
    if allow_standard:
        try:
            candidates += providers.youtube_credited(query)
        except Exception:  # noqa: BLE001 - a search outage must not stop the Short
            pass
    for c in candidates:
        if c.page in skip:
            continue
        try:
            raw = providers.download(c, lib.root / "download")
            name = f"{uuid.uuid4().hex[:12]}.mp4"
            out = normalise_video(raw, lib.files / name)
            dur, w, h = _probe(out)
        except Exception:  # noqa: BLE001 - one broken download must not stop the search
            continue
        asset = LibAsset(
            id=f"lib_{uuid.uuid4().hex[:10]}", kind="video", path=str(out), sha256=sha256_file(out), title=c.title,
            tags=tuple(dict.fromkeys([*c.tags, c.provider])), description=f"{c.title} ({c.provider})", source_url=c.page,
            creator=c.creator, license=c.license, license_url=c.license_url, credit_text=credit_for(c.creator, c.license),
            duration_s=dur, width=w, height=h, extra={"provider": c.provider, "origin_url": c.url})  # fmt: skip
        return lib.add(asset)
    return None


def fetch_logo(name: str, lib: Library) -> LibAsset | None:
    """Raster logo of a retailer from Wikimedia Commons (searches drawings first, then bitmaps)."""
    for ftype in ("drawing", "bitmap"):
        params = {"action": "query", "generator": "search", "gsrsearch": f"{name} logo filetype:{ftype}", "gsrnamespace": "6", "gsrlimit": "8",
                  "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": "900", "format": "json"}  # fmt: skip
        data = providers._json(
            "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
        )
        pages = sorted(
            (data.get("query", {}).get("pages", {}) or {}).values(),
            key=lambda p: p.get("index", 99),
        )
        first = name.split()[0].lower()
        for page in pages:
            title = page.get("title", "")
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            lic = providers._strip(meta.get("LicenseShortName", {}).get("value", ""))
            if (
                first not in title.lower()
                or not providers.OPEN_LICENCES.match(lic)
                or not info.get("thumburl")
            ):
                continue
            raw = lib.root / "download" / f"logo_{uuid.uuid4().hex[:8]}.png"
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_bytes(providers._get(info["thumburl"]))
            asset = LibAsset(
                id=f"lib_{uuid.uuid4().hex[:10]}", kind="logo", path=str(raw), sha256=sha256_file(raw), title=title.removeprefix("File:"),
                tags=(name.lower(), "logo", *name.lower().split()), description=f"{name} logo (trademark of its owner)",
                source_url=info.get("descriptionurl"), creator=providers._strip(meta.get("Artist", {}).get("value", "")) or "unknown",
                license=lic, license_url=providers._strip(meta.get("LicenseUrl", {}).get("value", "")),
                credit_text=None, note="logo shown to name the retailer; trademark remains with its owner")  # fmt: skip
            return lib.add(asset)
    return None


def green_fraction(path: Path, samples: int = 3) -> float:
    """Share of strongly green pixels in a few frames: a chroma-key clip is not B-roll."""
    import numpy as np

    dur = _probe(path)[0] or 1.0
    best = 0.0
    for k in range(samples):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * (k + 0.5) / samples:.2f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=96:96", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(raw) < 96 * 96 * 3:
            continue
        px = np.frombuffer(raw[: 96 * 96 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int16)
        green = (px[:, 1] > 100) & (px[:, 1] > px[:, 0] * 1.4) & (px[:, 1] > px[:, 2] * 1.4)
        best = max(best, float(green.mean()))
    return best
