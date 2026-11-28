"""Run the in-app Claude agent once on a real task and show what happened."""

import asyncio
import sys
from pathlib import Path

from pyro_studio.agents.claude_agent import ClaudeCreativeAgent
from pyro_studio.agents.sandbox import Sandbox

model, task = sys.argv[1], sys.argv[2]
library = Path("library/components")
box = Sandbox.create(library)
agent = ClaudeCreativeAgent(
    box, Path("projects"), library, model=model, max_budget_usd=0.30, max_turns=20
)
result = asyncio.run(agent.run(task))
print("OK" if result.ok else "FAILED", f"turns={result.turns} usd={result.usd}")
print("SUMMARY:", result.text[:700])
print("WORKSPACE:", box.root)
print("DRAFTS:", sorted(p.name for p in box.drafts.iterdir()))
print("AUDIT:")
for line in box.audit_log.read_text(encoding="utf-8").splitlines():
    print("  ", line[:170])
