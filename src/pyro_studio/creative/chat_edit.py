"""Natural-language editing: a request becomes validated, reversible actions.

The model only proposes. Nothing is applied until each action passes the same validation as a
manual edit, and every change goes through the operation log, so it can be undone. A proposal is
applied completely or not at all.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from pyro_studio.ai.router import Router
from pyro_studio.creative import plan_actions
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
    "When a scene list is given you may also use scene actions: " + plan_actions.ACTION_HELP + ". "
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
    RemoveSegment
    | MoveSegment
    | SetVoiceSpeed
    | SetCaptions
    | plan_actions.SplitAt
    | plan_actions.RemoveScene
    | plan_actions.MoveScene
    | plan_actions.ShowVisual
    | plan_actions.AddGraphicAction
    | plan_actions.ModifyGraphicAction
    | plan_actions.RemoveGraphicAction
    | plan_actions.AddSound
    | plan_actions.AddEffect
    | plan_actions.SetTransition
    | plan_actions.SetCamera
    | plan_actions.CaptionSettings
    | plan_actions.MusicSettings,
    Field(discriminator="type"),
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
    scenes = plan_actions.plan_summary(project)
    brief = f"Story:\n{_story_text(project)}\n\nSettings: {settings}\n\nRequest: {request}"
    if scenes:
        brief = f"Scenes:\n{scenes}\n\n{brief}"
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
        elif isinstance(action, SetCaptions):
            setting = ops.SetSettings(voice_speed=current.voice_speed, captions=action.value)
            current = ops.apply(current, setting, actor="chat", reason=why, group=group)
            applied.append(f"captions {'on' if action.value else 'off'}")
        else:
            try:
                op = plan_actions.to_op(current, action)
            except plan_actions.PlanActionError as error:
                raise ops.OperationError(str(error)) from error
            current = ops.apply(current, op, actor="chat", reason=why, group=group)
            applied.append(f"{action.type}: {why[:60]}")
    return current, applied


RESTRUCTURE_REQUEST = (
    "Improve the story for a Short: if a stronger statement than the first one exists (a superlative, a number, "
    "a surprise), move it to the front as the hook; remove a segment only if a later segment repeats it as a "
    "retake. Do not remove anything else. If the story is already fine, return no actions and say so."
)


def suggest_restructure(router: Router, project: Project) -> Proposal:
    """The model's proposal for hook and retakes; apply it with `apply_proposal` (one undo step)."""
    return propose(router, project, RESTRUCTURE_REQUEST)
