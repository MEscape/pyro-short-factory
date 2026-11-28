"""Run the model benchmark: python scripts_dev/benchmark.py  (writes docs/AI_BENCHMARK.json and .md)"""

import dataclasses
import json
from pathlib import Path

from pyro_studio.ai import benchmark
from pyro_studio.ai.registry import load_registry
from pyro_studio.ai.session import load_keys

load_keys()
root = Path(".")
registry = load_registry()
results = benchmark.run(registry, benchmark.cases(root), root / "library" / "bench_ledger.db")
Path("docs/AI_BENCHMARK.json").write_text(json.dumps([dataclasses.asdict(r) for r in results], indent=1), encoding="utf-8")
Path("docs/AI_BENCHMARK.md").write_text("# Model benchmark on fixed Pyro cases\n\n" + benchmark.to_markdown(results) + "\n", encoding="utf-8")
print(benchmark.to_markdown(results))
print("total usd", round(sum(r.usd for r in results), 4))
