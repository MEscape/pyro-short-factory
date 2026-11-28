import sys
from pathlib import Path

from pyro_studio.project.store import ProjectStore

p = ProjectStore(Path(sys.argv[1])).load()
w = {x.id: x for t in p.transcripts for x in t.words}
print(
    p.title,
    "sources",
    [(s.path, s.duration_us / 1e6) for s in p.sources],
    "assets",
    len(p.assets),
    "voice_speed",
    p.voice_speed,
)
for s in sorted(p.story, key=lambda s: s.order):
    print(
        f"{s.order:2d} {s.source_range.start_us / 1e6:6.1f}-{s.source_range.end_us / 1e6:6.1f} {s.role:7s}",
        " ".join(w[i].text for i in s.word_ids),
    )
print("assets:", [(a.kind, a.credit_text, a.path.split("\\")[-1]) for a in p.assets])
