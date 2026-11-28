"""Plain-language edit actions on the director plan (all of the structured operations).

A request such as "show the Aldi logo at 3 seconds, make the cut at 8 s a whip, captions higher,
no music with vocals" becomes these actions; each converts to a validated, reversible operation of
`project/operations.py`. Times are seconds on the finished Short; `shot` is a shot id or a time.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from pyro_studio.director.plan import (
    CAMERA_ZOOM,
    Effect,
    GraphicSpec,
    SfxSpec,
    Transition,
    Visual,
    VisualKind,
)
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops
from pyro_studio.project.models import Project


class _A(BaseModel):
    shot: str | float  # shot id like "s03", or a time in seconds that lies inside the shot


class SplitAt(_A):
    type: Literal["split_scene"]
    at_s: float


class RemoveScene(_A):
    type: Literal["remove_scene"]


class MoveScene(_A):
    type: Literal["move_scene"]
    new_index: int = Field(ge=0)


class ShowVisual(_A):
    type: Literal["assign_asset"]
    kind: VisualKind
    label: str = ""
    query: str = ""
    asset_id: str | None = None


class AddGraphicAction(_A):
    type: Literal["add_graphic"]
    skin: str
    at_s: float = 0.05
    duration_s: float = 1.2
    content: dict[str, Any] = {}


class ModifyGraphicAction(_A):
    type: Literal["modify_graphic"]
    index: int = 0
    patch: dict[str, Any]


class RemoveGraphicAction(_A):
    type: Literal["remove_graphic"]
    index: int = 0


class AddSound(_A):
    type: Literal["add_sfx"]
    name: str
    at_s: float = 0.0
    gain_db: float = -9.0


class AddEffect(_A):
    type: Literal["add_vfx"]
    effect: Effect


class SetTransition(_A):
    type: Literal["change_transition"]
    transition: Transition
    length_s: float = 0.16


class SetCamera(_A):
    type: Literal["set_camera"]
    camera: str


class CaptionSettings(BaseModel):
    type: Literal["caption_settings"]
    patch: dict[str, Any]


class MusicSettings(BaseModel):
    type: Literal["music"]
    track_id: str | None = None
    mood: str | None = None
    gain_db: float | None = None


PlanAction = Annotated[
    SplitAt | RemoveScene | MoveScene | ShowVisual | AddGraphicAction | ModifyGraphicAction
    | RemoveGraphicAction | AddSound | AddEffect | SetTransition | SetCamera | CaptionSettings
    | MusicSettings,
    Field(discriminator="type"),
]  # fmt: skip

ACTION_HELP = (
    '{"type": "split_scene", "shot": id|seconds, "at_s": seconds}, {"type": "remove_scene", "shot": ...}, '
    '{"type": "move_scene", "shot": ..., "new_index": int}, {"type": "assign_asset", "shot": ..., "kind": '
    'speaker|product_image|flyer|logo_card|stock_video|product_video|meme|fx_card|text_card, "label": str, '
    '"query": str}, {"type": "add_graphic", "shot": ..., "skin": str, "content": {...}}, {"type": '
    '"modify_graphic", "shot": ..., "index": int, "patch": {...}}, {"type": "remove_graphic", "shot": ..., '
    '"index": int}, {"type": "add_sfx", "shot": ..., "name": category or name}, {"type": "add_vfx", "shot": '
    '..., "effect": {"kind": blur_region|mosaic|glow|bg_remove|green_screen|light_leak|grain, "box": [x,y,w,h], '
    '"track": bool}}, {"type": "change_transition", "shot": ..., "transition": str, "length_s": float}, '
    '{"type": "set_camera", "shot": ..., "camera": static|push_in|pull_out|punch|drift}, {"type": '
    '"caption_settings", "patch": {y, size, enabled, emphasis_color, max_words}}, {"type": "music", "mood": str}'
)


class PlanActionError(ValueError):
    pass


def resolve_shot(project: Project, ref: str | float) -> str:
    plan = project.director_plan
    if plan is None:
        raise PlanActionError("the project has no director plan yet")
    if isinstance(ref, str) and any(s.id == ref for s in plan.shots):
        return ref
    try:
        t = float(ref)
    except (TypeError, ValueError) as error:
        raise PlanActionError(f"unknown shot {ref!r}") from error
    for s in plan.shots:
        if s.start_s <= t < s.end_s:
            return s.id
    raise PlanActionError(f"no shot at {t} s")


def to_op(project: Project, action: PlanAction) -> ops.AnyOp:
    if isinstance(action, CaptionSettings):
        return ops.SetCaptions(patch=action.patch)
    if isinstance(action, MusicSettings):
        return ops.SetMusic(
            track_id=action.track_id, mood=action.mood, gain_db=action.gain_db, user_chosen=True
        )
    sid = resolve_shot(project, action.shot)
    if isinstance(action, SplitAt):
        return plan_ops.SplitShot(shot_id=sid, at_s=action.at_s)
    if isinstance(action, RemoveScene):
        return plan_ops.RemoveShot(shot_id=sid)
    if isinstance(action, MoveScene):
        return plan_ops.ReorderShot(shot_id=sid, new_index=action.new_index)
    if isinstance(action, ShowVisual):
        return plan_ops.AssignAsset(
            shot_id=sid,
            visual=Visual(
                kind=action.kind,
                label=action.label,
                query=action.query or None,
                asset_id=action.asset_id,
            ),
        )
    if isinstance(action, AddGraphicAction):
        return plan_ops.AddGraphic(
            shot_id=sid,
            graphic=GraphicSpec(
                skin=action.skin,
                at_s=action.at_s,
                duration_s=action.duration_s,
                content=action.content,
            ),
        )
    if isinstance(action, ModifyGraphicAction):
        return plan_ops.ModifyGraphic(shot_id=sid, index=action.index, patch=action.patch)
    if isinstance(action, RemoveGraphicAction):
        return plan_ops.RemoveGraphic(shot_id=sid, index=action.index)
    if isinstance(action, AddSound):
        return plan_ops.AddSfx(
            shot_id=sid, sfx=SfxSpec(name=action.name, at_s=action.at_s, gain_db=action.gain_db)
        )
    if isinstance(action, AddEffect):
        return plan_ops.AddVfx(shot_id=sid, effect=action.effect)
    if isinstance(action, SetTransition):
        return plan_ops.ChangeTransition(
            shot_id=sid, transition=action.transition, length_s=action.length_s
        )
    if action.camera not in CAMERA_ZOOM:
        raise PlanActionError(f"unknown camera {action.camera!r}")
    shot = next(
        s for s in (project.director_plan.shots if project.director_plan else []) if s.id == sid
    )
    return plan_ops.SetShot(shot=shot.model_copy(update={"camera": action.camera}))  # type: ignore[arg-type]


def plan_summary(project: Project) -> str:
    plan = project.director_plan
    if plan is None:
        return ""
    return "\n".join(
        f"{s.id} {s.start_s:.1f}-{s.end_s:.1f}s {s.visual.kind} {s.visual.label or s.visual.query or ''} | "
        f"{s.transition_in} | graphics: {', '.join(g.skin for g in s.graphics) or '-'}"
        for s in plan.shots
    )
