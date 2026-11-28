"""Dev runner: python scripts_dev/run_director.py <raw.mp4> <project_dir> <out.mp4> [round]"""

import sys
import time
from pathlib import Path

from pyro_studio.ai.session import make_router
from pyro_studio.assets.library import Library
from pyro_studio.assets.recognise import check_asset
from pyro_studio.director.pipeline import ProjectResolver, direct, prepare
from pyro_studio.director.resolve import LibraryResolver

raw, proj, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
t = time.time()
prep = prepare(raw, proj)
router = make_router(proj, prep.project.id, budget_usd=3.0)
plan, rendered = direct(
    prep,
    out,
    proj / "build2",
    resolver=LibraryResolver(
        Library(),
        ProjectResolver(prep.project),
        checker=lambda path, q: check_asset(router, path, q),
    ),
)
print("done", round(time.time() - t, 1), "s", rendered.duration_s, "s;", len(plan.shots), "shots")
print(plan.notes)
