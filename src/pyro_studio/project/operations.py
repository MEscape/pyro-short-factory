"""Validated, reversible operations on the project story.

Every operation returns a new Project. Its inverse is always a SetStory that restores the
previous segment list, so undo never depends on re-deriving state. The speech rule runs after
every operation: a segment may only reference existing transcript words, its range must match
those words, and a word may be used once.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from pyro_studio.project.models import OpRecord, Project, StorySegment, new_id


class OperationError(ValueError):
    """The operation is invalid and was not applied."""


class _Op(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SetStory(_Op):
    type: Literal["set_story"] = "set_story"
    segments: tuple[StorySegment, ...]


class RemoveSegment(_Op):
    type: Literal["remove_segment"] = "remove_segment"
    segment_id: str


class ReorderSegment(_Op):
    type: Literal["reorder_segment"] = "reorder_segment"
    segment_id: str
    new_index: int = Field(ge=0)


class SetSettings(_Op):
    """Build settings that change how the Short is made; reversible like a story edit."""

    type: Literal["set_settings"] = "set_settings"
    voice_speed: float = Field(ge=0.9, le=1.4)
    captions: bool


AnyOp = SetStory | RemoveSegment | ReorderSegment | SetSettings
Operation = Annotated[AnyOp, Field(discriminator="type")]
_adapter: TypeAdapter[Operation] = TypeAdapter(Operation)


def parse_operation(data: dict[str, object]) -> AnyOp:
    return _adapter.validate_python(data)


def validate_speech_rule(project: Project, story: tuple[StorySegment, ...]) -> None:
    used: set[str] = set()
    orders = sorted(s.order for s in story)
    if orders != list(range(len(story))):
        raise OperationError("segment order values must be 0..n-1 without gaps")
    for seg in story:
        transcript = project.transcript_for(seg.source_id)
        if transcript is None:
            raise OperationError(f"segment {seg.id}: no transcript for source {seg.source_id}")
        words = {w.id: w for w in transcript.words}
        missing = [w for w in seg.word_ids if w not in words]
        if missing:
            raise OperationError(f"segment {seg.id}: unknown word ids {missing[:3]}")
        again = used.intersection(seg.word_ids)
        if again:
            raise OperationError(
                f"segment {seg.id}: word already used elsewhere: {sorted(again)[:3]}"
            )
        used.update(seg.word_ids)
        first, last = words[seg.word_ids[0]], words[seg.word_ids[-1]]
        if (seg.source_range.start_us, seg.source_range.end_us) != (first.start_us, last.end_us):
            raise OperationError(f"segment {seg.id}: source_range does not match its words")


def _renumber(story: list[StorySegment]) -> tuple[StorySegment, ...]:
    return tuple(s.model_copy(update={"order": i}) for i, s in enumerate(story))


def _ordered(project: Project) -> list[StorySegment]:
    return sorted(project.story, key=lambda s: s.order)


def _result_story(
    project: Project, op: SetStory | RemoveSegment | ReorderSegment
) -> tuple[StorySegment, ...]:
    current = _ordered(project)
    if isinstance(op, SetStory):
        return op.segments
    index = next((i for i, s in enumerate(current) if s.id == op.segment_id), None)
    if index is None:
        raise OperationError(f"unknown segment {op.segment_id}")
    if isinstance(op, RemoveSegment):
        del current[index]
        return _renumber(current)
    if op.new_index >= len(current):
        raise OperationError(f"new_index {op.new_index} out of range")
    current.insert(op.new_index, current.pop(index))
    return _renumber(current)


def _step(project: Project, op: AnyOp) -> Project:
    """The state after `op`, validated; history is handled by the callers."""
    if isinstance(op, SetSettings):
        return project.model_copy(update={"voice_speed": op.voice_speed, "captions": op.captions})
    story = _result_story(project, op)
    validate_speech_rule(project, story)
    return project.model_copy(update={"story": list(story)})


def _inverse(project: Project, op: AnyOp) -> AnyOp:
    if isinstance(op, SetSettings):
        return SetSettings(voice_speed=project.voice_speed, captions=project.captions)
    return SetStory(segments=tuple(_ordered(project)))


def apply(
    project: Project, op: AnyOp, *, actor: str = "user", reason: str = "", group: str | None = None
) -> Project:
    after = _step(project, op)
    record = OpRecord(
        op_id=new_id("op"),
        op=op.model_dump(mode="json"),
        inverse=_inverse(project, op).model_dump(mode="json"),
        actor=actor,
        reason=reason,
        group=group,
    )
    return after.model_copy(update={"history": [*project.history, record], "redo": []})


def undo(project: Project) -> Project:
    """Undo the last operation, or the whole group of operations that were made together."""
    if not project.history:
        raise OperationError("nothing to undo")
    current = project
    group = project.history[-1].group
    while current.history and (group is None or current.history[-1].group == group):
        record = current.history[-1]
        after = _step(current, parse_operation(record.inverse))
        current = after.model_copy(
            update={"history": current.history[:-1], "redo": [*current.redo, record]}
        )
        if group is None:
            break
    return current


def redo(project: Project) -> Project:
    """Redo the last undone operation, or its whole group."""
    if not project.redo:
        raise OperationError("nothing to redo")
    current = project
    group = project.redo[-1].group
    while current.redo and (group is None or current.redo[-1].group == group):
        record = current.redo[-1]
        after = _step(current, parse_operation(record.op))
        current = after.model_copy(
            update={"history": [*current.history, record], "redo": current.redo[:-1]}
        )
        if group is None:
            break
    return current
