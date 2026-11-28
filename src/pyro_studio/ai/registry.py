"""Model registry: which model answers which task, from configuration instead of code.

`config/model_routes.json` maps a task to an ordered list of candidates; prices and capabilities
come from `config/openrouter_models.json`, a snapshot written by `scripts_dev/refresh_models.py`.
A route that names an unknown model, or a model that lacks a needed capability, is a load error.
"""

import json
from dataclasses import dataclass
from pathlib import Path


class RegistryError(ValueError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    usd_in_per_m: float
    usd_out_per_m: float
    context: int
    vision: bool
    json_mode: bool
    tools: bool

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.usd_in_per_m + tokens_out * self.usd_out_per_m) / 1_000_000


@dataclass(frozen=True)
class Route:
    task: str
    candidates: tuple[ModelSpec, ...]
    needs: tuple[str, ...]
    max_output_tokens: int
    temperature: float


@dataclass(frozen=True)
class Registry:
    routes: dict[str, Route]
    project_budget_usd: float

    def route(self, task: str) -> Route:
        if task not in self.routes:
            raise RegistryError(f"unknown task {task!r}; configured: {sorted(self.routes)}")
        return self.routes[task]


def load_registry(
    routes_path: Path = Path("config/model_routes.json"),
    snapshot_path: Path = Path("config/openrouter_models.json"),
) -> Registry:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    config = json.loads(routes_path.read_text(encoding="utf-8"))
    routes: dict[str, Route] = {}
    for task, entry in config["tasks"].items():
        specs = []
        for model_id in entry["candidates"]:
            raw = snapshot.get(model_id)
            if raw is None:
                raise RegistryError(f"{task}: {model_id} is not in the model snapshot")
            spec = ModelSpec(
                model_id,
                raw["in"],
                raw["out"],
                raw["ctx"],
                raw["vision"],
                raw["json"],
                raw["tools"],
            )
            for need in entry.get("needs", []):
                if not {"vision": spec.vision, "json": spec.json_mode, "tools": spec.tools}[need]:
                    raise RegistryError(f"{task}: {model_id} lacks the needed capability '{need}'")
            specs.append(spec)
        if not specs:
            raise RegistryError(f"{task}: no candidates")
        routes[task] = Route(
            task,
            tuple(specs),
            tuple(entry.get("needs", [])),
            int(entry["max_output_tokens"]),
            float(entry["temperature"]),
        )
    return Registry(routes, float(config["project_budget_usd"]))
