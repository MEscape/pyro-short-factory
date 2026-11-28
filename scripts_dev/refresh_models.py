"""Write a compact snapshot of OpenRouter models and prices to config/openrouter_models.json."""

import json
from pathlib import Path
from urllib.request import Request, urlopen

import truststore

truststore.inject_into_ssl()
request = Request("https://openrouter.ai/api/v1/models", headers={"User-Agent": "pyro-studio/0.1"})
with urlopen(request, timeout=60) as response:  # noqa: S310
    data = json.load(response)["data"]


def per_million(model: dict, key: str) -> float:
    try:
        return round(float(model["pricing"][key]) * 1_000_000, 4)
    except (KeyError, TypeError, ValueError):
        return 0.0


snapshot = {}
for m in data:
    if m["id"].endswith(":batch") or ":free" in m["id"]:
        continue  # batch endpoints answer later; free ones are rate limited and log prompts
    params = m.get("supported_parameters") or []
    snapshot[m["id"]] = {
        "in": per_million(m, "prompt"),
        "out": per_million(m, "completion"),
        "ctx": m.get("context_length") or 0,
        "vision": "image" in m.get("architecture", {}).get("input_modalities", []),
        "json": "response_format" in params or "structured_outputs" in params,
        "tools": "tools" in params,
    }
out = Path("config/openrouter_models.json")
out.write_text(json.dumps(snapshot, indent=0, sort_keys=True), encoding="utf-8")
print(f"{len(snapshot)} models -> {out}")
