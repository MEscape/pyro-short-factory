import pytest

from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project, StorySegment, TimeRange
from pyro_studio.speech.segmenter import plan_story
from tests.helpers import make_project


def planned() -> Project:
    p = make_project()
    return ops.apply(p, ops.SetStory(segments=plan_story(p.transcripts[0])), actor="system")


def test_plan_splits_at_pause() -> None:
    assert [len(s.word_ids) for s in planned().story] == [3, 3]


def test_remove_then_undo_redo_restores_exactly() -> None:
    p = planned()
    first = sorted(p.story, key=lambda s: s.order)[0]
    removed = ops.apply(p, ops.RemoveSegment(segment_id=first.id))
    assert len(removed.story) == 1
    assert removed.story[0].order == 0
    assert ops.undo(removed).story == p.story
    assert ops.redo(ops.undo(removed)).story == removed.story


def test_reorder_keeps_all_words_and_is_reversible() -> None:
    p = planned()
    last = sorted(p.story, key=lambda s: s.order)[1]
    moved = ops.apply(p, ops.ReorderSegment(segment_id=last.id, new_index=0))
    assert sorted(moved.story, key=lambda s: s.order)[0].id == last.id
    assert ops.undo(moved).story == p.story


def test_new_operation_clears_redo() -> None:
    p = planned()
    a = sorted(p.story, key=lambda s: s.order)[0]
    undone = ops.undo(ops.apply(p, ops.RemoveSegment(segment_id=a.id)))
    assert undone.redo
    assert not ops.apply(undone, ops.RemoveSegment(segment_id=a.id)).redo


def test_speech_rule_rejects_invented_words() -> None:
    fake = StorySegment(
        id="seg_x",
        source_id="src_1",
        word_ids=("w99999",),
        source_range=TimeRange(start_us=0, end_us=1),
        order=0,
    )
    with pytest.raises(ops.OperationError, match="unknown word ids"):
        ops.apply(make_project(), ops.SetStory(segments=(fake,)))


def test_speech_rule_rejects_range_that_does_not_match_words() -> None:
    seg = StorySegment(
        id="seg_x",
        source_id="src_1",
        word_ids=("w00000", "w00001"),
        source_range=TimeRange(start_us=0, end_us=5_000_000),
        order=0,
    )
    with pytest.raises(ops.OperationError, match="source_range"):
        ops.apply(make_project(), ops.SetStory(segments=(seg,)))


def test_speech_rule_rejects_reused_words() -> None:
    p = make_project()
    w = p.transcripts[0].words[0]
    rng = TimeRange(start_us=w.start_us, end_us=w.end_us)
    segs = tuple(
        StorySegment(
            id=f"seg_{i}", source_id="src_1", word_ids=("w00000",), source_range=rng, order=i
        )
        for i in range(2)
    )
    with pytest.raises(ops.OperationError, match="already used"):
        ops.apply(p, ops.SetStory(segments=segs))


def test_failed_operation_leaves_project_unchanged() -> None:
    p = planned()
    with pytest.raises(ops.OperationError, match="unknown segment"):
        ops.apply(p, ops.RemoveSegment(segment_id="nope"))
    assert len(p.history) == 1
