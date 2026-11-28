"""Render a few skins into one overlay and look at snapshots: python scripts_dev/overlay_try.py"""

import json
import sys
import time
from pathlib import Path

from pyro_studio.graphics import hyperframes, overlay
from pyro_studio.graphics.overlay import SkinCue

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
specs = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
cues = [SkinCue(**{**s, "images": tuple(s.get("images", []))}) for s in specs]
total = max(c.start_s + c.duration_s for c in cues)
r = hyperframes.locate()
proj = overlay.build(cues, out / "proj", gsap_js=r.gsap, total_s=total)
times = [c.start_s + min(c.duration_s * 0.6, 1.2) for c in cues]
t0 = time.time()
snaps = hyperframes.snapshot(proj, times, out / "snaps")
print("snapshots", len(snaps), round(time.time() - t0, 1), "s")
if "--video" in sys.argv:
    t0 = time.time()
    hyperframes.render(proj, out / "overlay.webm", fmt="webm", fps=30)
    print(
        "webm", round(time.time() - t0, 1), "s", (out / "overlay.webm").stat().st_size // 1024, "KB"
    )
