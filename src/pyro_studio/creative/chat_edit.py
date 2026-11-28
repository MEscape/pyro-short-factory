"""Natural-language editing: a request becomes validated, reversible actions.

The model only proposes. Nothing is applied until each action passes the same validation as a
manual edit, and every change goes through the operation log, so it can be undone. A proposal is
applied completely or not at all.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from pyro_studio.ai.router import Router
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project, new_id

SYSTEM = (
    "You turn an editing request for a German YouTube Short into actions. You get the story as a "
    "numbered list of speech segments (id, text) and the current settings. Answer with JSON only: "
    '{"explanation": str, "actions": [...]}. Allowed actions: '
    '{"type": "remove_segment", "segment_id": id}, '
    '{"type": "move_segment", "segment_id": id, "new_index": int}, '
    '{"type": "set_voice_speed", "value": number between 0.9 and 1.4}, '
    '{"type": "set_captions", "value": true or false}. '
    "Use only segment ids from the list. Never invent or rewrite speech: you may only remove or "
    "reorder what was said. If the request cannot be done with these actions, return no actions and "
    "say why in the explanation."
)


class RemoveSegment(BaseModel):
    type: Literal["remove_segment"]
    segment_id: str


class MoveSegment(BaseModel):
    type: Literal["move_segment"]
    segment_id: str
    new_index: int = Field(ge=0)


class SetVoiceSpeed(BaseModel):
    type: Literal["set_voice_speed"]
    value: float = Field(ge=0.9, le=1.4)


class SetCaptions(BaseModel):
    type: Literal["set_captions"]
    value: bool


Action = Annotated[
    RemoveSegment | MoveSegment | SetVoiceSpeed | SetCaptions, Field(discriminator="type")
]


class Proposal(BaseModel):
    explanation: str
    actions: list[Action] = []


def _story_text(project: Project) -> str:
    words = {w.id: w.text for t in project.transcripts for w in t.words}
    return "\n".join(
        f"{s.order}. {s.id}: {' '.join(words[w] for w in s.word_ids)}"
        for s in sorted(project.story, key=lambda s: s.order)
    )


def propose(router: Router, project: Project, request: str) -> Proposal:
    settings = (
        f'{{"voice_speed": {project.voice_speed}, "captions": {str(project.captions).lower()}}}'
    )
    brief = f"Story:\n{_story_text(project)}\n\nSettings: {settings}\n\nRequest: {request}"
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": brief}]
    return router.complete("story_plan", messages, Proposal).value


def apply_proposal(project: Project, proposal: Proposal) -> tuple[Project, list[str]]:
    """Apply every action in order. A rejected action raises and the caller keeps its project."""
    current, applied = project, []
    why = proposal.explanation[:200]
    group = new_id("grp")
    for action in proposal.actions:
        if isinstance(action, RemoveSegment):
            current = ops.apply(
                current,
                ops.RemoveSegment(segment_id=action.segment_id),
                actor="chat",
                reason=why,
                group=group,
            )
            applied.append(f"removed segment {action.segment_id}")
        elif isinstance(action, MoveSegment):
            move = ops.ReorderSegment(segment_id=action.segment_id, new_index=action.new_index)
            current = ops.apply(current, move, actor="chat", reason=why, group=group)
            applied.append(f"moved segment {action.segment_id} to position {action.new_index}")
        elif isinstance(action, SetVoiceSpeed):
            setting = ops.SetSettings(voice_speed=action.value, captions=current.captions)
            current = ops.apply(current, setting, actor="chat", reason=why, group=group)
            applied.append(f"voice speed {action.value}")
        else:
            setting = ops.SetSettings(voice_speed=current.voice_speed, captions=action.value)
            current = ops.apply(current, setting, actor="chat", reason=why, group=group)
            applied.append(f"captions {'on' if action.value else 'off'}")
    return current, applied
