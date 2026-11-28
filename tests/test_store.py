import json
from pathlib import Path

import pytest

from pyro_studio.project import operations as ops
from pyro_studio.project.store import ProjectFormatError, ProjectStore
from pyro_studio.speech.segmenter import plan_story
from tests.helpers import make_project


def test_roundtrip_keeps_structure_and_history(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "p")
    base = make_project()
    p = ops.apply(base, ops.SetStory(segments=plan_story(base.transcripts[0])))
    first = sorted(p.story, key=lambda s: s.order)[0]
    p = ops.apply(p, ops.RemoveSegment(segment_id=first.id))
    store.save(p)
    assert store.load() == p
    assert len((tmp_path / "p" / "ops.jsonl").read_text().splitlines()) == 2


def test_log_is_append_only_and_not_duplicated(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path)
    p = make_project()
    p = ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0])))
    store.save(p)
    store.save(p)
    assert len((tmp_path / "ops.jsonl").read_text().splitlines()) == 1


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path)
    store.create("t")
    raw = json.loads(store.file.read_text())
    raw["schema_version"] = 99
    store.file.write_text(json.dumps(raw))
    with pytest.raises(ProjectFormatError, match="newer"):
        store.load()


def test_create_refuses_to_overwrite(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path)
    store.create("t")
    with pytest.raises(FileExistsError):
        store.create("t")
