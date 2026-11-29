"""Legitimate sources for stock footage and pictures, each file recorded with licence and creator.

Keyless: Wikimedia Commons (CC0, CC BY, CC BY-SA, public domain), the Internet Archive (items with
a Creative Commons or public-domain licence URL), YouTube videos the uploader published under CC BY
(through yt-dlp, which reports the licence). With a key in the environment: Pexels
(`PEXELS_API_KEY`) and Pixabay (`PIXABAY_API_KEY`), both free licences that allow use without
attribution (credit is still recorded). A credit is not a licence: only clips whose licence the
source states are accepted. Terms: commons.wikimedia.org/wiki/Commons:Reuse, archive.org/about/terms,
pexels.com/license, pixabay.com/service/license-summary.
"""

import html
import json
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import truststore

UA = {"User-Agent": "PyroStudio/0.1 (local editing tool; contact via repository)"}
OPEN_LICENCES = re.compile(r"^(cc0|cc[ -]by|public domain|pd|creative commons)", re.IGNORECASE)


@dataclass(frozen=True)
class Candidate:
    provider: str
    title: str
    url: str  # file to download
    page: str  # human page (source_url)
    creator: str
    license: str
    license_url: str = ""
    kind: str = "video"
    duration_s: float | None = None
    tags: tuple[str, ...] = ()


def _get(url: str, *, timeout: int = 40) -> bytes:
    truststore.inject_into_ssl()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:  # noqa: S310
        return r.read()


def _json(url: str) -> dict:
    return json.loads(_get(url))  # type: ignore[no-any-return]


def _strip(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def wikimedia(query: str, kind: str = "video", limit: int = 12) -> list[Candidate]:
    ftype = "video" if kind == "video" else "bitmap"
    params = {"action": "query", "generator": "search", "gsrsearch": f"{query} filetype:{ftype}", "gsrnamespace": "6",
              "gsrlimit": str(limit), "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size|mediatype", "format": "json"}  # fmt: skip
    data = _json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params))
    out = []
    for page in (data.get("query", {}).get("pages", {}) or {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        lic = _strip(meta.get("LicenseShortName", {}).get("value", ""))
        if not OPEN_LICENCES.match(lic) or not info.get("url"):
            continue
        out.append(Candidate(
            "wikimedia", _strip(page.get("title", "")).removeprefix("File:"), info["url"],
            info.get("descriptionurl", ""), _strip(meta.get("Artist", {}).get("value", "")) or "unknown", lic,
            _strip(meta.get("LicenseUrl", {}).get("value", "")), kind,
            tags=tuple(query.lower().split())))  # fmt: skip
    return out


def archive_org(query: str, limit: int = 8) -> list[Candidate]:
    q = f"({query}) AND mediatype:movies AND (licenseurl:*creativecommons* OR licenseurl:*publicdomain*)"
    params = {
        "q": q,
        "fl[]": ["identifier", "title", "creator", "licenseurl"],
        "rows": str(limit),
        "output": "json",
    }
    data = _json(
        "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params, doseq=True)
    )
    out = []
    for doc in data.get("response", {}).get("docs", []):
        ident = doc["identifier"]
        meta = _json(f"https://archive.org/metadata/{ident}")
        files = [
            f
            for f in meta.get("files", [])
            if f.get("name", "").lower().endswith((".mp4", ".webm"))
            and 0 < int(f.get("size", 0)) < 80_000_000
        ]
        if not files:
            continue
        files.sort(key=lambda f: int(f["size"]))
        lic = doc.get("licenseurl", "")
        name = "Public domain" if "publicdomain" in lic or "zero" in lic else "Creative Commons"
        creator = doc.get("creator", "unknown")
        out.append(Candidate("archive.org", str(doc.get("title", ident)), f"https://archive.org/download/{ident}/{urllib.parse.quote(files[-1]['name'])}",
                             f"https://archive.org/details/{ident}", creator if isinstance(creator, str) else ", ".join(creator), name, lic,
                             tags=tuple(query.lower().split())))  # fmt: skip
    return out


def pexels(query: str, limit: int = 8) -> list[Candidate]:
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    truststore.inject_into_ssl()
    req = urllib.request.Request(
        "https://api.pexels.com/videos/search?"
        + urllib.parse.urlencode({"query": query, "per_page": limit, "orientation": "portrait"}),
        headers={**UA, "Authorization": key},
    )
    with urllib.request.urlopen(req, timeout=40) as r:  # noqa: S310
        data = json.loads(r.read())
    out = []
    for v in data.get("videos", []):
        files = sorted(
            (
                f
                for f in v["video_files"]
                if f.get("width", 0) <= 1080 and f.get("file_type") == "video/mp4"
            ),
            key=lambda f: f["width"],
        )
        if files:
            out.append(Candidate("pexels", f"pexels {v['id']}", files[-1]["link"], v["url"], v.get("user", {}).get("name", "Pexels"), "Pexels License",
                                 "https://www.pexels.com/license/", duration_s=v.get("duration"), tags=tuple(query.lower().split())))  # fmt: skip
    return out


def pixabay(query: str, limit: int = 8) -> list[Candidate]:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    data = _json(
        "https://pixabay.com/api/videos/?"
        + urllib.parse.urlencode({"key": key, "q": query, "per_page": limit})
    )
    out = []
    for v in data.get("hits", []):
        size = v["videos"].get("medium") or v["videos"].get("small")
        if size and size.get("url"):
            out.append(Candidate("pixabay", f"pixabay {v['id']}", size["url"], v["pageURL"], v.get("user", "Pixabay"), "Pixabay Content License",
                                 "https://pixabay.com/service/license-summary/", duration_s=v.get("duration"), tags=tuple(query.lower().split())))  # fmt: skip
    return out


def youtube_cc(query: str, limit: int = 8, max_duration_s: int = 180) -> list[Candidate]:
    """YouTube results whose uploader chose the CC BY licence (reported by yt-dlp)."""
    import yt_dlp

    truststore.inject_into_ssl()
    out = []
    with yt_dlp.YoutubeDL(
        {"quiet": True, "no_warnings": True, "skip_download": True, "noprogress": True}
    ) as ydl:
        flat = yt_dlp.YoutubeDL(
            {"quiet": True, "extract_flat": True, "no_warnings": True}
        ).extract_info(f"ytsearch{limit * 3}:{query} creative commons", download=False)
        for e in flat.get("entries", []):
            if len(out) >= limit:
                break
            try:
                info = ydl.extract_info(e["url"], download=False)
            except yt_dlp.utils.YoutubeDLError:
                continue
            lic = info.get("license") or ""
            if (
                not lic.lower().startswith("creative commons")
                or (info.get("duration") or 0) > max_duration_s
            ):
                continue
            out.append(Candidate("youtube-cc", info.get("title", ""), info["webpage_url"], info["webpage_url"], info.get("uploader") or info.get("channel") or "unknown",
                                 lic, "https://creativecommons.org/licenses/by/3.0/", duration_s=info.get("duration"), tags=tuple(query.lower().split())))  # fmt: skip
    return out


def _score(c: Candidate, query: str) -> int:
    words = [w for w in query.lower().split() if len(w) > 2]
    title = c.title.lower()
    return sum(w in title for w in words) * 2 + (1 if c.provider in {"pexels", "pixabay"} else 0)


def search_all(query: str, kind: str = "video", *, youtube: bool = True) -> list[Candidate]:
    """Candidates from every keyless provider plus keyed ones that are configured, best title match
    first; one provider's outage never stops the others. YouTube CC BY joins when few are found."""
    found: list[Candidate] = []
    for fn in (
        pexels,
        pixabay,
        lambda q: wikimedia(q, kind),
        archive_org if kind == "video" else (lambda q: []),
    ):
        try:
            found += fn(query)
        except Exception:  # noqa: BLE001 - a provider outage must not stop the others
            continue
    if youtube and kind == "video" and len([c for c in found if _score(c, query) > 0]) < 3:
        try:
            found += youtube_cc(query, limit=4)
        except Exception:  # noqa: BLE001
            pass
    ranked = sorted(found, key=lambda c: -_score(c, query))
    relevant = [c for c in ranked if _score(c, query) > 0]
    return relevant or ranked[:2]


def download(c: Candidate, dest: Path) -> Path:
    """Download the candidate's file into `dest` (YouTube through yt-dlp, the rest by HTTP)."""
    dest.mkdir(parents=True, exist_ok=True)
    if c.provider in {"youtube-cc", "youtube-credited"}:
        from pyro_studio.assets.fetch import _download

        return _download(c.url, dest)[1]
    suffix = Path(urllib.parse.urlparse(c.url).path).suffix or ".mp4"
    path = dest / (re.sub(r"[^\w.-]+", "_", f"{c.provider}_{c.title}")[:80] + suffix)
    path.write_bytes(_get(c.url, timeout=120))
    return path


STANDARD_LICENCE = "YouTube standard licence (not open)"


def youtube_credited(query: str, limit: int = 4, max_duration_s: int = 90) -> list[Candidate]:
    """Short YouTube clips of any licence, for memes and product videos of others (TD-12): fetched with
    creator and source, shown with a visible credit, marked as not openly licensed so the owner decides
    knowingly (the quality report warns). Only used when the owner's brief or the director asks for a meme."""
    import yt_dlp

    truststore.inject_into_ssl()
    out = []
    flat = yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "no_warnings": True}).extract_info(f"ytsearch{limit * 2}:{query}", download=False)
    for e in flat.get("entries", []):
        if len(out) >= limit:
            break
        dur = e.get("duration") or 0
        if dur and dur > max_duration_s:
            continue
        lic = STANDARD_LICENCE
        out.append(Candidate("youtube-credited", e.get("title", ""), e["url"], e["url"], e.get("uploader") or e.get("channel") or "unknown", lic, "", duration_s=dur or None, tags=tuple(query.lower().split())))  # fmt: skip
    return out
