"""Rhythm repair of a plan.

`enforce_max_shot`: no picture is held longer than the limit; a long shot is split into punch-in
match cuts (same picture, alternating camera), which is how editors keep a talking beat alive.
`align_to_beats`: cuts move to the nearest beat of the music when that is within a few frames, so
picture and music hit together; speech stays in sync because the shift is at most `tolerance_s`.
"""

from pyro_studio.director.plan import DirectorPlan, Shot

MAX_SHOT_S = 2.2
PART_S = 1.5
MIN_SHOT_S = 0.6


def enforce_max_shot(plan: DirectorPlan, max_s: float = MAX_SHOT_S) -> DirectorPlan:
    out: list[Shot] = []
    parts_made = 0
    for shot in plan.shots:
        if shot.duration_s <= max_s or shot.visual.kind == "payoff":
            out.append(shot)
            continue
        n = max(2, round(shot.duration_s / PART_S))
        step = shot.duration_s / n
        for k in range(n):
            part = shot.model_copy(deep=True)
            part.id = f"{shot.id}{'abcdefgh'[k]}"
            part.start_s = round(shot.start_s + k * step, 3)
            part.end_s = shot.end_s if k == n - 1 else round(shot.start_s + (k + 1) * step, 3)
            part.camera = shot.camera if k == 0 else ("punch" if k % 2 else "pull_out")
            if k:
                part.transition_in, part.transition_s, part.graphics, part.sfx = "cut", 0.0, [], []
                part.reason = f"split from {shot.id}: the picture changes framing, not standing still"
                parts_made += 1
            out.append(part)
    plan.shots = out
    if parts_made:
        plan.notes.append(f"{parts_made} extra match cuts from shots longer than {max_s}s")
    return plan


def align_to_beats(plan: DirectorPlan, beats: list[float], tolerance_s: float = 0.09) -> DirectorPlan:
    """Move each shot boundary to the nearest beat within `tolerance_s`; returns the plan."""
    if not beats:
        return plan
    moved = 0
    for i in range(1, len(plan.shots)):
        prev, cur = plan.shots[i - 1], plan.shots[i]
        nearest = min(beats, key=lambda b: abs(b - cur.start_s))
        if nearest == cur.start_s or abs(nearest - cur.start_s) > tolerance_s:
            continue
        if nearest - prev.start_s < MIN_SHOT_S or cur.end_s - nearest < MIN_SHOT_S:
            continue
        prev.end_s = cur.start_s = round(nearest, 3)
        moved += 1
    if moved:
        plan.notes.append(f"{moved} cuts aligned to the beat of the music")
    return plan
