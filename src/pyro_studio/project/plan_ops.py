"""Structured, reversible edits of the director plan.

Each operation computes the next plan from the current one; its inverse is always `SetPlan` with
the previous plan, so undo never re-derives anything. Operations by a person are remembered in the
history; an operation by an AI actor on something a person already set is refused (manual
overrides win), see `targets` and `operations.apply`.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pyro_studio.director.plan import (
    DirectorPlan,
    Effect,
    GraphicSpec,
    SfxSpec,
    Shot,
    Transition,
    Visual,
)


class PlanOpError(ValueError):
    pass


class _P(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SetPlan(_P):
    type: Literal["set_plan"] = "set_plan"
    plan: DirectorPlan | None


class SplitShot(_P):
    type: Literal["split_shot"] = "split_shot"
    shot_id: str
    at_s: float


class RemoveShot(_P):
    type: Literal["remove_shot"] = "remove_shot"
    shot_id: str


class ReorderShot(_P):
    type: Literal["reorder_shot"] = "reorder_shot"
    shot_id: str
    new_index: int = Field(ge=0)


class AssignAsset(_P):
    type: Literal["assign_asset"] = "assign_asset"
    shot_id: str
    visual: Visual


class SetShot(_P):
    """Replace one shot (also how a regenerated scene is applied)."""

    type: Literal["set_shot"] = "set_shot"
    shot: Shot


class AddGraphic(_P):
    type: Literal["add_graphic"] = "add_graphic"
    shot_id: str
    graphic: GraphicSpec


class ModifyGraphic(_P):
    """Change timing, content or animation parameters of one graphic."""

    type: Literal["modify_graphic"] = "modify_graphic"
    shot_id: str
    index: int = Field(ge=0)
    patch: dict[str, Any]


class RemoveGraphic(_P):
    type: Literal["remove_graphic"] = "remove_graphic"
    shot_id: str
    index: int = Field(ge=0)


class AddSfx(_P):
    type: Literal["add_sfx"] = "add_sfx"
    shot_id: str
    sfx: SfxSpec


class AddVfx(_P):
    type: Literal["add_vfx"] = "add_vfx"
    shot_id: str
    effect: Effect


class ChangeTransition(_P):
    type: Literal["change_transition"] = "change_transition"
    shot_id: str
    transition: Transition
    length_s: float = Field(default=0.16, ge=0, le=0.6)


class MoveCut(_P):
    """Move the cut at the START of a shot (the end of the previous one), as a timeline drag does."""

    type: Literal["move_cut"] = "move_cut"
    shot_id: str
    at_s: float


PlanOp = (
    SetPlan
    | SplitShot
    | RemoveShot
    | ReorderShot
    | AssignAsset
    | SetShot
    | AddGraphic
    | ModifyGraphic
    | RemoveGraphic
    | AddSfx
    | AddVfx
    | ChangeTransition
    | MoveCut
)


def _find(plan: DirectorPlan, shot_id: str) -> int:
    for i, s in enumerate(plan.shots):
        if s.id == shot_id:
            return i
    raise PlanOpError(f"unknown shot {shot_id}")


def _rebuild(plan: DirectorPlan, shots: list[Shot]) -> DirectorPlan:
    data = plan.model_dump()
    data["shots"] = [s.model_dump() for s in shots]
    return DirectorPlan.model_validate(data)


def _retime(shots: list[Shot], duration: float) -> list[Shot]:
    """Make shots contiguous again after one was removed or reordered (lengths are scaled)."""
    out, t = [], 0.0
    lengths = [s.duration_s for s in shots]
    scale = duration / sum(lengths)
    for s, n in zip(shots, lengths, strict=True):
        end = t + n * scale
        out.append(s.model_copy(update={"start_s": round(t, 3), "end_s": round(end, 3)}))
        t = end
    out[-1] = out[-1].model_copy(update={"end_s": duration})
    return out


def plan_after(plan: DirectorPlan | None, op: PlanOp) -> DirectorPlan | None:
    if isinstance(op, SetPlan):
        return op.plan
    if plan is None:
        raise PlanOpError("the project has no director plan yet")
    shots = [s.model_copy(deep=True) for s in plan.shots]
    if isinstance(op, SplitShot):
        i = _find(plan, op.shot_id)
        s = shots[i]
        if not s.start_s + 0.3 <= op.at_s <= s.end_s - 0.3:
            raise PlanOpError("a shot can only be split at least 0.3 s from its ends")
        first = s.model_copy(update={"end_s": op.at_s, "id": f"{s.id}a"}, deep=True)
        second = s.model_copy(
            update={
                "start_s": op.at_s,
                "id": f"{s.id}b",
                "transition_in": "cut",
                "transition_s": 0.0,
                "graphics": [],
                "sfx": [],
            },
            deep=True,
        )
        shots[i : i + 1] = [first, second]
        return _rebuild(plan, shots)
    if isinstance(op, RemoveShot):
        i = _find(plan, op.shot_id)
        if len(shots) == 1:
            raise PlanOpError("the last shot cannot be removed")
        del shots[i]
        return _rebuild(plan, _retime(shots, plan.duration_s))
    if isinstance(op, ReorderShot):
        i = _find(plan, op.shot_id)
        if op.new_index >= len(shots):
            raise PlanOpError("new_index out of range")
        shots.insert(op.new_index, shots.pop(i))
        return _rebuild(plan, _retime(shots, plan.duration_s))
    if isinstance(op, MoveCut):
        i = _find(plan, op.shot_id)
        if i == 0:
            raise PlanOpError("the first shot has no cut to move")
        if not (shots[i - 1].start_s + 0.3 <= op.at_s <= shots[i].end_s - 0.3):
            raise PlanOpError("a cut must keep both shots at least 0.3 s long")
        shots[i - 1].end_s = shots[i].start_s = round(op.at_s, 3)
        return _rebuild(plan, shots)
    i = _find(plan, op.shot.id if isinstance(op, SetShot) else op.shot_id)
    s = shots[i]
    if isinstance(op, AssignAsset):
        s.visual = op.visual
    elif isinstance(op, SetShot):
        if (op.shot.start_s, op.shot.end_s) != (s.start_s, s.end_s):
            raise PlanOpError("a replacement shot must keep the times of the shot it replaces")
        shots[i] = op.shot
    elif isinstance(op, AddGraphic):
        s.graphics.append(op.graphic)
    elif isinstance(op, ModifyGraphic):
        if op.index >= len(s.graphics):
            raise PlanOpError(f"shot {s.id} has no graphic {op.index}")
        data = s.graphics[op.index].model_dump()
        for key, value in op.patch.items():
            if key not in data:
                raise PlanOpError(f"unknown graphic field {key!r}")
            merge = isinstance(value, dict) and isinstance(data[key], dict)
            data[key] = {**data[key], **value} if merge else value
        s.graphics[op.index] = GraphicSpec.model_validate(data)
    elif isinstance(op, RemoveGraphic):
        if op.index >= len(s.graphics):
            raise PlanOpError(f"shot {s.id} has no graphic {op.index}")
        del s.graphics[op.index]
    elif isinstance(op, AddSfx):
        s.sfx.append(op.sfx)
    elif isinstance(op, AddVfx):
        s.effects.append(op.effect)
    elif isinstance(op, ChangeTransition):
        if i == 0 and op.transition != "cut":
            raise PlanOpError("the first shot has no transition")
        s.transition_in = op.transition
        s.transition_s = 0.0 if op.transition == "cut" else op.length_s
    return _rebuild(plan, shots)


def target_of(op: PlanOp) -> str:
    """What an operation touches: `plan` or `shot:<id>` (the unit manual overrides protect)."""
    if isinstance(op, SetPlan):
        return "plan"
    if isinstance(op, SetShot):
        return f"shot:{op.shot.id}"
    return f"shot:{op.shot_id}"
