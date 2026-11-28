"""Where did the work run? Local versus cloud, shown to the owner for every step of a project.

Local: ffmpeg, HyperFrames, OpenCV, enhancement, music analysis, rendering. Cloud: speech recognition
(the audio leaves the machine), every model call of the ledger (text and frames go to OpenRouter),
and fetches of stock footage, logos and product pages (only a search phrase or a URL leaves).
"""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

LOCAL_STEPS = (
    "probe and loudness analysis", "face detection and framing", "speech enhancement", "music analysis and mix",
    "graphics and captions (HyperFrames)", "picture, transitions and effects (ffmpeg)", "quality control",
)  # fmt: skip


@dataclass(frozen=True)
class Step:
    name: str
    where: str  # local | cloud | network
    detail: str


def where_it_ran(project_dir: Path) -> list[Step]:
    steps = [Step(n, "local", "this computer") for n in LOCAL_STEPS]
    doc = project_dir / "project.json"
    if doc.exists():
        project = json.loads(doc.read_text(encoding="utf-8"))
        for t in project.get("transcripts", []):
            steps.append(Step("speech recognition", "local" if t["ran_on"] == "local" else "cloud", f"{t['engine']} on {t['ran_on']}: the audio was sent" if t["ran_on"] != "local" else t["engine"]))
        for a in project.get("assets", []):
            if a.get("origin") == "third_party":
                steps.append(Step(f"asset {a.get('label') or a['id']}", "network", f"fetched from {a.get('source_url')}"))
    ledger = project_dir / "ai_ledger.db"
    if ledger.exists():
        db = sqlite3.connect(ledger)
        for task, model, n, usd in db.execute("SELECT task, model, COUNT(*), SUM(usd) FROM calls WHERE ok=1 GROUP BY task, model"):
            steps.append(Step(f"model: {task}", "cloud", f"{model}, {n} calls, {usd:.3f} USD"))
        db.close()
    return steps
