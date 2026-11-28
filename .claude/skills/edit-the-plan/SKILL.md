---
name: edit-the-plan
description: Change a Short by editing the director plan through validated, reversible operations. Use for any request like split, remove, reorder, change the picture, add a graphic, sound, effect, transition, captions or music.
---

# Edit the plan, never the render

The director plan (`director/plan.py`, stored in `project.director_plan`) is the single source of truth for scenes, graphics, sounds, effects and transitions.

- Change it only through `project/operations.py` with the plan operations of `project/plan_ops.py` (`SplitShot`, `RemoveShot`, `ReorderShot`, `AssignAsset`, `AddGraphic`, `ModifyGraphic`, `RemoveGraphic`, `AddSfx`, `AddVfx`, `ChangeTransition`, `SetShot`, `SetPlan`) plus `SetCaptions` and `SetMusic`. Each has an inverse; `undo` and `redo` work on groups.
- Use `actor="user"` for what a person asked, `"claude"`, `"chat"` or `"director"` for AI. An AI actor is refused (`OverrideLockedError`) on anything a person set by hand.
- Plain-language requests and timestamp plans: `creative/plan_actions.py`, `creative/chat_edit.py`, `director/edit_plan.py`.
- Numbers on screen must be spoken: `fact_violations` checks it. Do not add facts; product facts need a source (`knowledge.py`).
- Check one scene without a full render: `director/scene.py: render_scene`.
