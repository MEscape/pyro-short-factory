"""Run the Codex adapter once on a harmless task in the sandbox and show the result."""
import asyncio
from pathlib import Path

from pyro_studio.agents.codex_agent import CodexAgent
from pyro_studio.agents.sandbox import Sandbox

library = Path("library/components")
box = Sandbox.create(library)
agent = CodexAgent(box, Path("projects"), library, timeout_s=240)
result = asyncio.run(agent.run("List the example component files you can see in examples/ and reply with their count only."))
print("OK" if result.ok else "FAILED", "|", result.text[:200])
print("DRAFTS:", sorted(p.name for p in box.drafts.iterdir()))
