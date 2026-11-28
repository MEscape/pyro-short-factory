"""Project folder: `project.json` snapshot (atomic write) plus an append-only `ops.jsonl`."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pyro_studio.project.models import SCHEMA_VERSION, Project, Source


# schema_version N -> function upgrading a raw document to N + 1
def _v1_to_v2(raw: dict[str, Any]) -> dict[str, Any]:
    """v2 adds the director plan, caption and music settings, render settings and AI decisions."""
    raw = dict(raw)
    raw.setdefault("director_plan", None)
    raw.setdefault("captions_config", {"enabled": bool(raw.get("captions", True))})
    raw.setdefault("music", {})
    raw.setdefault("render_settings", {})
    raw.setdefault("ai_decisions", [])
    return raw


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {1: _v1_to_v2}


class ProjectFormatError(ValueError):
    """The project file cannot be read by this version of the application."""


def migrate(raw: dict[str, Any]) -> dict[str, Any]:
    version = raw.get("schema_version")
    if not isinstance(version, int):
        raise ProjectFormatError("project file has no integer schema_version")
    if version > SCHEMA_VERSION:
        raise ProjectFormatError(
            f"project schema {version} is newer than supported {SCHEMA_VERSION}; update the app"
        )
    while version < SCHEMA_VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise ProjectFormatError(f"no migration from schema {version}")
        raw = step(raw)
        version += 1
        raw["schema_version"] = version
    return raw


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def make_source(source_id: str, path: Path, duration_us: int) -> Source:
    return Source(
        id=source_id, path=str(path.resolve()), sha256=sha256_of(path), duration_us=duration_us
    )


class ProjectStore:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.file = folder / "project.json"
        self.log = folder / "ops.jsonl"

    def create(self, title: str) -> Project:
        if self.file.exists():
            raise FileExistsError(self.file)
        self.folder.mkdir(parents=True, exist_ok=True)
        project = Project(title=title)
        self.save(project)
        return project

    def load(self) -> Project:
        raw = json.loads(self.file.read_text(encoding="utf-8"))
        return Project.model_validate(migrate(raw))

    def save(self, project: Project) -> None:
        """Write the snapshot atomically and append operations that are new to the log."""
        self.folder.mkdir(parents=True, exist_ok=True)
        known = self._logged_ids()
        with self.log.open("a", encoding="utf-8") as handle:
            for record in project.history:
                if record.op_id not in known:
                    handle.write(
                        json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n"
                    )
        tmp = self.file.with_suffix(".json.tmp")
        tmp.write_text(project.model_dump_json(indent=1), encoding="utf-8")
        tmp.replace(self.file)

    def _logged_ids(self) -> set[str]:
        if not self.log.exists():
            return set()
        return {
            json.loads(line)["op_id"]
            for line in self.log.read_text(encoding="utf-8").splitlines()
            if line
        }
