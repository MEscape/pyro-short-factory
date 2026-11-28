"""Version history with revert, backups and autosave of the project folder.

A version is a full copy of `project.json` named by a counter and a label. Reverting loads the
copy, writes it as the current project and records the revert as a new version, so no state is ever
lost. `backup` keeps the last few copies before an overwrite; `autosave` is called on a timer by the
studio and only writes when the project changed since the last save.
"""

import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore, migrate

KEEP_BACKUPS = 10


@dataclass(frozen=True)
class Version:
    number: int
    label: str
    at: str
    path: Path
    revision: str


def _dir(store: ProjectStore) -> Path:
    d = store.folder / "versions"
    d.mkdir(exist_ok=True)
    return d


def list_versions(store: ProjectStore) -> list[Version]:
    out = []
    for p in sorted(_dir(store).glob("v*.json")):
        meta = json.loads(p.read_text(encoding="utf-8"))["_version"]
        out.append(Version(meta["number"], meta["label"], meta["at"], p, meta["revision"]))
    return out


def snapshot(store: ProjectStore, project: Project, label: str) -> Version:
    """Store the current state as a numbered version."""
    existing = list_versions(store)
    number = (existing[-1].number + 1) if existing else 1
    at = datetime.now(UTC).isoformat(timespec="seconds")
    doc = json.loads(project.model_dump_json())
    doc["_version"] = {"number": number, "label": label, "at": at, "revision": project.revision()}
    path = _dir(store) / f"v{number:04d}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return Version(number, label, at, path, project.revision())


def revert(store: ProjectStore, number: int) -> Project:
    """Make version `number` the current project; the state before is kept as a new version."""
    target = next((v for v in list_versions(store) if v.number == number), None)
    if target is None:
        raise KeyError(f"no version {number}")
    current = store.load()
    snapshot(store, current, f"before revert to v{number}")
    doc = json.loads(target.path.read_text(encoding="utf-8"))
    doc.pop("_version", None)
    project = Project.model_validate(migrate(doc))
    store.save(project)
    snapshot(store, project, f"revert to v{number}")
    return project


def backup(store: ProjectStore) -> Path | None:
    """Copy the current project.json before it is overwritten; keeps the newest few."""
    if not store.file.exists():
        return None
    d = store.folder / "backup"
    d.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    target = d / f"project.{stamp}.json"
    shutil.copyfile(store.file, target)
    for old in sorted(d.glob("project.*.json"))[:-KEEP_BACKUPS]:
        old.unlink()
    return target


def autosave(store: ProjectStore, project: Project, *, last_revision: str | None) -> str:
    """Write the project if its state changed since `last_revision`; returns the new revision."""
    key = project.model_dump_json()
    revision = json.dumps(hash(key))
    if revision != last_revision:
        backup(store)
        store.save(project)
    return revision
