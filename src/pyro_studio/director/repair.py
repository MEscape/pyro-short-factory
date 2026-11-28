"""Rhythm repair: no picture is held longer than the limit; a long shot is split into punch-in
match cuts (same picture, alternating camera), which is how editors keep a talking beat alive."""

from pyro_studio.director.plan import DirectorPlan, Shot

MAX_SHOT_S = 2.2
PART_S = 1.5


def enforce_max_shot(plan: DirectorPlan, max_s: float = MAX_SHOT_S) -> DirectorPlan:
    out: list[Shot] = []
    for shot in plan.shots:
        if shot.duration_s <= max_s or shot.visual.kind == "payoff":
            out.append(shot)
            continue
        n = max(2, round(shot.duration_s / PART_S))
        step = shot.duration_s / n
        for k in range(n):
            a, b = shot.start_s + k * step, shot.start_s + (k + 1) * step
            part = shot.model_copy(deep=True)
            part.id, part.start_s, part.end_s = (
                f"{shot.id}{'abcdefgh'[k]}",
                round(a, 3),
                round(b if k < n - 1 else shot.end_s, 3),
            )
            part.camera = shot.camera if k == 0 else ("punch" if k % 2 else "pull_out")
            if k:
                part.transition_in, part.transition_s, part.graphics, part.sfx = "cut", 0.0, [], []
                part.reason = (
                    f"split from {shot.id}: the picture changes framing instead of staying still"
                )
            else:
                part.graphics = [g for g in shot.graphics]
            out.append(part)
    plan.shots = out
    plan.notes.append(
        f"{len(out) - len(plan.shots) if False else sum(1 for s in out if s.id[-1].isalpha() and s.id[-2].isdigit())} parts from shots longer than {max_s}s"
    )
    return plan
