"""Render-review-improve loop on a real clip:
python scripts_dev/run_loop.py <raw.mp4> <project_dir> <out.mp4> <evidence_dir> [rounds] [--no-llm]"""

import sys
import time
from pathlib import Path

from pyro_studio.ai.session import make_router
from pyro_studio.assets.library import Library
from pyro_studio.assets.recognise import check_asset
from pyro_studio.director import loop
from pyro_studio.director.pipeline import ProjectResolver, prepare
from pyro_studio.director.resolve import LibraryResolver

raw, proj, out, evidence = (Path(a) for a in sys.argv[1:5])
rounds = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() else 3
t = time.time()
prep = prepare(raw, proj)
router = make_router(proj, prep.project.id, budget_usd=4.0)
resolver = LibraryResolver(
    Library(), ProjectResolver(prep.project), checker=lambda p, q: check_asset(router, p, q)
)
results = loop.improve(
    prep, raw, out, proj / "build2", evidence, resolver=resolver,
    router=None if "--no-llm" in sys.argv else router, rounds=rounds,
)  # fmt: skip
print("loop done", round(time.time() - t), "s; rounds", len(results), "spent", router.ledger.spent(prep.project.id))
for r in results:
    print(r.index, r.plan_source, r.report.to_dict(), None if r.review is None else (r.review.verdict, round(r.review.average, 1)))
print(resolver.log)
