"""Download reference Shorts for analysis into references/shorts/ (git-ignored)."""

import sys
from pathlib import Path

import truststore
import yt_dlp

truststore.inject_into_ssl()
out = Path("references/shorts")
out.mkdir(parents=True, exist_ok=True)
opts = {
    "outtmpl": str(out / "%(id)s.%(ext)s"),
    "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
    "merge_output_format": "mp4",
    "quiet": True,
    "noprogress": True,
    "no_warnings": True,
    "nopart": True,
    "writeinfojson": True,
}
with yt_dlp.YoutubeDL(opts) as y:
    for i in sys.argv[1:]:
        try:
            y.download([i if i.startswith("http") else f"https://www.youtube.com/shorts/{i}"])
            print("ok", i)
        except Exception as e:
            print("fail", i, str(e)[:150])
