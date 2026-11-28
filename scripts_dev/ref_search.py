"""List reference Shorts: python scripts_dev/ref_search.py <search query | channel shorts url> [n]."""

import sys

import truststore
import yt_dlp

truststore.inject_into_ssl()
q, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 15
url = q if q.startswith("http") else f"ytsearch{n}:{q}"
with yt_dlp.YoutubeDL(
    {"quiet": True, "extract_flat": True, "no_warnings": True, "playlistend": n}
) as y:
    info = y.extract_info(url, download=False)
for e in info["entries"]:
    print(e.get("id"), e.get("duration"), e.get("view_count"), "|", (e.get("title") or "")[:70])
