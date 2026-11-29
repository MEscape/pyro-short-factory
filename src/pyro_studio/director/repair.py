"""Rhythm repair of a plan.

`enforce_max_shot`: no picture is held longer than the limit; a long shot is split into punch-in
match cuts (same picture, alternating camera), which is how editors keep a talking beat alive.
`align_to_beats`: cuts move to the nearest beat of the music when that is within a few frames, so
picture and music hit together; speech stays in sync because the shift is at most `tolerance_s`.
"""

from pyro_studio.director.plan import DirectorPlan, Shot, Visual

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
                part.reason = (
                    f"split from {shot.id}: the picture changes framing, not standing still"
                )
                parts_made += 1
            out.append(part)
    plan.shots = out
    if parts_made:
        plan.notes.append(f"{parts_made} extra match cuts from shots longer than {max_s}s")
    return plan


def align_to_beats(
    plan: DirectorPlan, beats: list[float], tolerance_s: float = 0.09
) -> DirectorPlan:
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


VARIETY = ("whip", "zoom", "flash", "whip_right", "pixel", "iris", "slice", "blur")
FOOTAGE_KINDS = {"stock_video", "product_video", "payoff", "meme"}
FOOTAGE_QUERIES = (
    "fireworks display",
    "new year fireworks",
    "fireworks night sky",
    "firework rocket launch",
)


def ensure_variety(plan: DirectorPlan, kinds: int = 4, max_share: float = 0.45) -> DirectorPlan:
    """At least `kinds` different transitions, placed where the picture changes subject first."""
    used = {s.transition_in for s in plan.shots[1:] if s.transition_in != "cut"}
    cap = int(len(plan.shots) * max_share)
    candidates = [
        s
        for i, s in enumerate(plan.shots)
        if i > 0
        and s.transition_in == "cut"
        and s.visual.kind != plan.shots[i - 1].visual.kind
        and s.duration_s >= 0.8
    ]
    free = [t for t in VARIETY if t not in used]
    made = 0
    while (
        len(used) < kinds
        and candidates
        and free
        and len([s for s in plan.shots[1:] if s.transition_in != "cut"]) < cap
    ):
        shot, kind = candidates.pop(len(candidates) // 2 if len(used) % 2 else 0), free.pop(0)
        shot.transition_in = kind  # type: ignore[assignment]
        shot.transition_s = {"flash": 0.14, "zoom": 0.22, "pixel": 0.2}.get(kind, 0.16)
        used.add(kind)
        made += 1
    if made:
        plan.notes.append(f"{made} transitions added for variety")
    return plan


def ensure_footage(plan: DirectorPlan, min_share: float = 0.22) -> DirectorPlan:
    """Cards that carry no fact turn into footage until real footage fills `min_share` of the time."""
    total = plan.duration_s
    share = sum(s.duration_s for s in plan.shots if s.visual.kind in FOOTAGE_KINDS) / total
    swapped = 0
    for shot in plan.shots:
        if share >= min_share:
            break
        if shot.visual.kind == "fx_card" or (shot.visual.kind == "text_card" and not shot.graphics):
            shot.visual = Visual(
                kind="stock_video", query=FOOTAGE_QUERIES[swapped % len(FOOTAGE_QUERIES)]
            )
            share += shot.duration_s / total
            swapped += 1
    if swapped:
        plan.notes.append(f"{swapped} cards replaced by footage")
    return plan


def apply_constraints(plan: DirectorPlan, avoid: list[str]) -> DirectorPlan:
    """Honour a brief's "do not show" list: memes, stock, logos, zoom, price tags, text."""
    changed = 0
    for shot in plan.shots:
        kind = shot.visual.kind
        if ("meme" in avoid and kind == "meme") or ("stock" in avoid and kind == "stock_video") or ("logo" in avoid and kind == "logo_card"):
            shot.visual = Visual(kind="fx_card", query="sparks")
            changed += 1
        if "zoom" in avoid and (shot.camera != "static" or shot.transition_in == "zoom"):
            shot.camera = "static"
            if shot.transition_in == "zoom":
                shot.transition_in, shot.transition_s = "cut", 0.0
            changed += 1
        keep = [g for g in shot.graphics if not (("preis" in avoid or "price" in avoid) and g.skin == "price_swing") and not ("text" in avoid and g.skin == "mesc_headline")]
        if len(keep) != len(shot.graphics):
            shot.graphics, changed = keep, changed + 1
    if changed:
        plan.avoid = sorted({*plan.avoid, *avoid})
        plan.notes.append(f"{changed} changes to honour the brief: avoid {', '.join(avoid)}")
    return plan


def ensure_events(plan: DirectorPlan, min_per_s: float = 1.3) -> DirectorPlan:
    """Visual events per second (cuts plus graphic entrances) up to the target: a light glint or a
    shockwave on shots that have no graphic yet, at the middle of the shot, with a soft sparkle."""
    from pyro_studio.director.plan import GraphicSpec, SfxSpec

    def events() -> int:
        return len(plan.shots) - 1 + sum(len([g for g in s.graphics if g.skin not in {"mesc_caption", "mesc_credit"}]) for s in plan.shots)

    added = 0
    # first pass: shots without any graphic that are not the speaker; second pass: any shot of 1.1 s or more
    for strict in (True, False):
        for shot in plan.shots[1:]:
            if events() / plan.duration_s >= min_per_s:
                break
            if strict and (shot.graphics or shot.duration_s < 0.9 or shot.visual.kind == "speaker"):
                continue
            if not strict and (shot.duration_s < 1.1 or any(g.skin.startswith("sc_fx_") for g in shot.graphics)):
                continue
            skin = "sc_fx_glint" if added % 2 == 0 else "sc_fx_shockwave"
            shot.graphics.append(GraphicSpec(skin=skin, at_s=round(shot.duration_s * (0.45 if strict else 0.7), 3), duration_s=0.7, stage="o"))
            shot.sfx.append(SfxSpec(name="sparkle", at_s=round(shot.duration_s * (0.45 if strict else 0.7), 3), gain_db=-15.0))
            added += 1
    return _finish_accents(plan, added, min_per_s)


def _finish_accents(plan: DirectorPlan, added: int, min_per_s: float) -> DirectorPlan:
    if added:
        plan.notes.append(f"{added} light accents added to reach {min_per_s} visual events per second")
    return plan



LEAD_IN = ("klingt", "hört", "hoert", "schau", "seht", "sieh", "zeige", "so sieht", "sound")


def ensure_payoff(plan: DirectorPlan, footage: dict[str, str], spoken_text: str, hold_s: float = 3.0) -> DirectorPlan:
    """When the speech leads into a demonstration ("so klingt ...") and the project has supplied footage,
    the footage closes the Short with its own sound for `hold_s` seconds after the last word."""
    if not footage or any(s.visual.kind == "payoff" for s in plan.shots):
        return plan
    if not any(w in spoken_text.lower() for w in LEAD_IN):
        return plan
    asset_id = next(iter(footage))
    start = plan.duration_s
    plan.duration_s = round(start + hold_s, 3)
    last = plan.shots[-1]
    plan.shots.append(
        Shot(id=f"s{len(plan.shots):02d}payoff", start_s=start, end_s=plan.duration_s, visual=Visual(kind="payoff", asset_id=asset_id),
             camera="static", transition_in="flash", transition_s=0.14, intent="payoff",
             reason=f"the speech leads into the demonstration; the supplied footage plays with its own sound after {last.id}")  # fmt: skip
    )
    plan.notes.append(f"payoff footage {asset_id} appended for {hold_s}s")
    return plan
