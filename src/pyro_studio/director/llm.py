"""The language-model director: Claude reads the transcript and a few frames of the raw footage and
writes the shot list as JSON; deterministic code turns it into a validated DirectorPlan.

The model chooses WHAT belongs on screen and why, and what does not. It never writes spoken text
and never adds product facts: numbers on screen are checked against the transcript, and every
graphic uses a skin of the catalogue with known parameters. If the answer is unusable the rules
director's plan stays (with the reason noted), so a model outage never blocks a Short.
"""

import json
from pathlib import Path
from typing import Annotated, Any, get_args

from pydantic import BaseModel, BeforeValidator, Field

from pyro_studio.ai.router import Router
from pyro_studio.ai.session import frame_part
from pyro_studio.creative.planner import Token
from pyro_studio.director.plan import (
    CAMERA_ZOOM,
    DirectorPlan,
    Effect,
    GraphicSpec,
    Shot,
    Transition,
    Visual,
    VisualKind,
    fact_violations,
)  # fmt: skip
from pyro_studio.director.rules import MAX_S, TRANSITIONS
from pyro_studio.graphics.overlay import known_skins

MIN_SHOT_S = 0.6
SKINS_FOR_LLM = {
    "mesc_headline": "big italic headline with glow; fields: text (spoken words only), position top|middle|lower, highlight [words]",
    "mesc_number": "big counting number; fields: value (spoken number), label (spoken unit word), decimals",
    "mesc_arrow": "white arrow; fields: target product|center|left|right, angle 0-360 (0 right, 90 down)",
    "mesc_circle": "red hand-drawn ring; fields: target product|center|price",
    "price_swing": "yellow price tag swinging in; fields: price (as spoken, like '8,99 EUR'), text (product name)",
    "sc_stat": "clean stat card (scene: label, value)",
    "sc_fx_firework": "generated firework burst overlay (no fields)",
    "sc_fx_sparks": "generated sparks overlay (no fields)",
    "sc_fx_shockwave": "shockwave ring overlay (no fields)",
    "sc_fx_glint": "light glint overlay (no fields)",
    "sc_fx_speed_lines": "speed lines overlay (no fields)",
}
TARGETS = {
    "arrow": (800, 860, 140),
    "center": (540, 960, 135),
    "left": (300, 960, 40),
    "right": (780, 960, 140),
}
ZONES_Y = {"top": 260, "middle": 700, "lower": 1100}
SYSTEM = f"""You are the creative director of German fireworks YouTube Shorts for the channel MESC, in the
rhythm and quality of the PyroStop Shorts: a new picture about every 1.2 seconds, hard cuts matched to the
words with a few smooth transitions, B-roll and product shots between the speaker, bold MESC graphics
(dark blue grid, white italic headlines with glow, yellow price tags, white arrows, red circles).
You get the spoken words with indexes and times, what products and retailers were detected, which pictures
exist, and a few frames of the raw recording (speaker, gestures). Decide for every stretch what to show.
Rules:
- Cover ALL words with consecutive shots of 0.7 to {MAX_S} seconds. Never hold a picture longer.
- Visual kinds: speaker (the person, only where his face or gesture adds something: hook, reactions, the closing question), product_image (label = a detected product name), logo_card (label = detected retailer), stock_video (query = 2 to 5 English words that describe a literal, clean scene, no text on screen), text_card (headline on the grid), fx_card (generated sparks or speed lines on the grid; query = sparks|speed lines|firework).
- project_footage lists clips supplied for THIS Short (asset id and description, for example the product being fired): use one as kind payoff (asset_id = its id) where the speech reaches the demonstration or the sound of the product; its own sound plays.
- Show products and retailers only when they are named in that stretch. Think about what does NOT belong: no generic filler, no clip about something else, no logo of a retailer nobody mentioned. List what you deliberately leave out in "avoid".
- Graphics may only contain words and numbers that were SPOKEN (copy them), never invented facts, prices or specs. Skins: {json.dumps(SKINS_FOR_LLM)}.
- Targets the review will check: at least 4 different transition kinds, at least 25 % of the time real footage (stock_video, product_video), the speaker at most 35 %, never two headlines at the same position in a shot, no more than 3 graphics per shot, a price tag only together with the product it belongs to.
- Effects (VFX, optional, at most 2 per shot, tasteful): glow (product cards), light_leak, grain, and blur_region or mosaic ONLY for something that must not be recognisable (a face of a bystander, a licence plate) with box [x, y, w, h] as fractions and track true when it moves. Put them in the shot's "effects" list.
- Camera: {sorted(CAMERA_ZOOM)}; transition into a shot: cut (most), {", ".join(TRANSITIONS)}; give a transition only where it feels motivated (a change of subject, a hit).
- music_mood: one of sleepless, atmospheric, driving, hype, chill, epic.
Be compact: "reason" and "intent" at most 10 words each, no empty graphic fields, omit fields that keep their default. Answer with JSON only: {{"concept": str, "music_mood": str, "avoid": [str], "shots": [{{"first": word index, "last": word index, "visual": {{"kind": ..., "label": str, "query": str}}, "camera": str, "transition": str, "graphics": [{{"skin": str, "text": str, "value": number|null, "price": str, "position": str, "target": str, "angle": number, "at": seconds after shot start, "dur": seconds}}], "intent": str, "reason": str}}]}}"""


def _text(default: str = "") -> Any:
    return BeforeValidator(lambda v: default if v is None else v)


Str = Annotated[str, _text("")]  # a model may answer null for an empty text field
Seconds = Annotated[float, BeforeValidator(lambda v: 0.0 if v is None else v)]


def _effects(v: Any) -> list[Any]:
    """Effects as a list of dicts; a bare name like "glow" means {"kind": "glow"}."""
    return [] if v is None else [{"kind": e} if isinstance(e, str) else e for e in v]


class _Visual(BaseModel):
    kind: str
    label: Str = ""
    query: Str = ""
    asset_id: Str = ""  # a project footage asset (payoff / product_video) from `project_footage`


class _Graphic(BaseModel):
    skin: str
    text: Str = ""
    value: float | None = None
    price: Str = ""
    position: Annotated[str, _text("top")] = "top"
    target: Annotated[str, _text("arrow")] = "arrow"
    angle: float | None = None
    highlight: Annotated[list[str], BeforeValidator(lambda v: [] if v is None else v)] = Field(default_factory=list)
    at: Annotated[float, BeforeValidator(lambda v: 0.05 if v is None else v)] = 0.05
    dur: Annotated[float, BeforeValidator(lambda v: 1.2 if v is None else v)] = 1.2


class _Shot(BaseModel):
    first: int
    last: int
    visual: _Visual
    camera: Annotated[str, _text("static")] = "static"
    transition: Annotated[str, _text("cut")] = "cut"
    graphics: Annotated[list[_Graphic], BeforeValidator(lambda v: [] if v is None else v)] = Field(default_factory=list)
    effects: Annotated[list[dict[str, Any]], BeforeValidator(_effects)] = Field(default_factory=list)
    intent: Str = ""
    reason: Str = ""


class LlmPlan(BaseModel):
    concept: Str = ""
    music_mood: Annotated[str, _text("driving")] = "driving"
    avoid: Annotated[list[str], BeforeValidator(lambda v: [] if v is None else v)] = Field(default_factory=list)
    shots: list[_Shot]


def _content(g: _Graphic) -> tuple[dict[str, Any], str]:
    """(content dict, stage) of a graphic in the parameters its skin expects."""
    if g.skin == "mesc_headline":
        return {
            "headline": g.text.upper(),
            "y": ZONES_Y.get(g.position, 260),
            "size": 150,
            "highlight": g.highlight,
        }, "full"
    if g.skin == "mesc_number":
        return {
            "value": g.value or 0,
            "label": g.text,
            "unit": "",
            "decimals": 1 if g.value and g.value % 1 else 0,
            "y": 640,
        }, "full"
    if g.skin == "mesc_arrow":
        x, y, a = TARGETS.get(g.target, TARGETS["arrow"])
        return {"x": x, "y": y, "angle": g.angle if g.angle is not None else a, "len": 330}, "full"
    if g.skin == "mesc_circle":
        x, y = {"product": (540, 800), "price": (760, 1000), "center": (540, 960)}.get(
            g.target, (540, 900)
        )
        return {"x": x, "y": y, "r": 190}, "full"
    if g.skin == "price_swing":
        return {"price": g.price, "headline": g.text.upper()}, "price"
    if g.skin == "sc_stat":
        return {}, "side"
    return {}, "o"


def build_plan(
    llm: LlmPlan,
    tokens: list[Token],
    duration_s: float,
    product_assets: dict[str, str],
    spoken: str,
    footage_ids: set[str] | None = None,
) -> tuple[DirectorPlan, list[str]]:
    """Validate and complete the model's answer. Returns (plan, notes about what was repaired)."""
    notes: list[str] = []
    n = len(tokens)
    spans: list[tuple[int, int, _Shot]] = []
    cursor = 0
    for shot in sorted(llm.shots, key=lambda s: s.first):
        first, last = max(shot.first, cursor), min(shot.last, n - 1)
        if first > last or first >= n:
            notes.append(
                f"dropped shot over words {shot.first}-{shot.last}: out of range or overlapping"
            )
            continue
        if first > cursor:  # a gap in the answer: extend the previous shot over it, or start at 0
            if spans:
                spans[-1] = (spans[-1][0], first - 1, spans[-1][2])
            else:
                first = 0
        spans.append((first, last, shot))
        cursor = last + 1
    if not spans:
        raise ValueError("the answer holds no usable shot")
    if cursor < n:
        spans[-1] = (spans[-1][0], n - 1, spans[-1][2])
        notes.append("last shot extended to the final word")
    shots: list[Shot] = []
    for k, (first, last, s) in enumerate(spans):
        start = 0.0 if k == 0 else max(shots[-1].start_s + MIN_SHOT_S, tokens[first].start_s - 0.04)
        end = (
            duration_s
            if k == len(spans) - 1
            else max(start + MIN_SHOT_S, tokens[spans[k + 1][0]].start_s - 0.04)
        )
        kind = s.visual.kind if s.visual.kind in get_args(VisualKind) else "fx_card"
        if kind != s.visual.kind:
            notes.append(f"shot {k}: unknown visual {s.visual.kind!r} replaced by fx_card")
        asset_id = None
        label = s.visual.label
        if kind == "product_image":
            match = next(
                (
                    name
                    for name in product_assets
                    if name.lower() == label.lower() or label.lower() in name.lower()
                ),
                None,
            )
            if match is None:
                notes.append(f"shot {k}: no picture for product {label!r}, replaced by a text card")
                kind, label = "text_card", label
            else:
                asset_id = product_assets[match]
        wanted = s.visual.asset_id if s.visual.asset_id in (footage_ids or set()) else s.visual.query  # a model may put the id in `query`
        if kind in {"payoff", "product_video"} and wanted in (footage_ids or set()):
            asset_id = wanted
        elif kind in {"payoff", "product_video"}:
            kind = "stock_video" if s.visual.query else "fx_card"
        if kind == "stock_video" and not s.visual.query:
            kind = "fx_card"
        graphics = []
        for g in s.graphics:
            if g.skin not in SKINS_FOR_LLM or g.skin not in known_skins():
                notes.append(f"shot {k}: unknown skin {g.skin!r} dropped")
                continue
            content, stage = _content(g)
            at = min(max(g.at, 0.0), max(end - start - 0.3, 0.0))
            graphics.append(GraphicSpec(skin=g.skin, at_s=round(at, 3), duration_s=round(max(0.3, min(g.dur, end - start - at)), 3), content=content, stage=stage,
                                        sfx={"mesc_headline": "pop", "price_swing": "shine", "mesc_number": "tick", "mesc_arrow": "pop"}.get(g.skin)))  # fmt: skip
        effects = []
        for e in s.effects[:2]:
            try:
                effects.append(Effect(kind=e.get("kind", ""), box=tuple(e.get("box", (0.3, 0.3, 0.4, 0.2))), track=bool(e.get("track", False)), strength=float(e.get("strength", 0.5))))
            except (ValueError, TypeError):
                notes.append(f"shot {k}: effect {e!r} dropped")
        seen_y: set[int] = set()
        for g in graphics:
            y = g.content.get("y")
            if g.skin == "mesc_headline" and y is not None:
                while y in seen_y:
                    y += 420
                g.content["y"] = min(y, 1180)
                seen_y.add(g.content["y"])
        trans: Transition = s.transition if s.transition in TRANSITIONS else "cut"  # type: ignore[assignment]
        if trans != s.transition and s.transition not in {"cut", ""}:
            notes.append(f"shot {k}: unknown transition {s.transition!r} replaced by cut")
        camera = s.camera if s.camera in CAMERA_ZOOM else "static"
        shots.append(Shot(id=f"s{k:02d}", start_s=round(start, 3), end_s=round(end, 3), visual=Visual(kind=kind, asset_id=asset_id, query=s.visual.query or None, label=label),  # type: ignore[arg-type]
                          camera=camera, transition_in=trans if k else "cut", transition_s={"flash": 0.14, "zoom": 0.22, "pixel": 0.2}.get(trans, 0.16) if trans != "cut" and k else 0.0,  # type: ignore[arg-type]
                          graphics=graphics, effects=effects, intent=s.intent, reason=s.reason))  # fmt: skip
    plan = DirectorPlan(
        source="llm",
        duration_s=duration_s,
        shots=shots,
        music_mood=llm.music_mood,
        music_query=llm.music_mood,
        avoid=llm.avoid,
        notes=[llm.concept, *notes],
    )
    bad = fact_violations(plan, spoken)
    for (
        shot
    ) in plan.shots:  # drop graphics that show unspoken numbers instead of failing the whole plan
        before = len(shot.graphics)
        shot.graphics = [
            g for g in shot.graphics if not any(shot.id in b and g.skin in b for b in bad)
        ]
        if len(shot.graphics) != before:
            plan.notes.append(f"{shot.id}: graphic dropped, it showed a number that was not spoken")
    return plan, notes


def _frames(raw: Path, timeline_times: list[float], source_times: list[float]) -> list[dict]:
    parts: list[dict] = []
    for tl_t, src_t in zip(timeline_times, source_times, strict=True):
        parts.append(
            {"type": "text", "text": f"frame of the raw recording at output time {tl_t:.1f}s:"}
        )
        parts.append(frame_part(raw, src_t, width=300))
    return parts


def direct_with_llm(
    router: Router, tokens: list[Token], duration_s: float, product_assets: dict[str, str], retailer: str | None,
    raw: Path | None = None, frame_times: list[tuple[float, float]] | None = None,
    previous: DirectorPlan | None = None, feedback: str = "", assets_note: str = "",
    footage: dict[str, str] | None = None,
) -> tuple[DirectorPlan, str]:  # fmt: skip
    words = [f"{i}:{t.raw or t.text}@{t.start_s:.2f}" for i, t in enumerate(tokens)]
    brief: dict[str, Any] = {
        "duration_s": round(duration_s, 2),
        "words": " ".join(words),
        "products_detected_with_pictures": sorted(product_assets),
        "retailer_detected": retailer,
        "notes": assets_note,
        "project_footage": footage or {},
    }
    if previous is not None:
        brief["previous_plan"] = [
            {
                "shot": s.id,
                "t": [s.start_s, s.end_s],
                "visual": s.visual.kind,
                "label": s.visual.label or s.visual.query,
                "graphics": [g.skin for g in s.graphics],
            }
            for s in previous.shots
        ]
        brief["reviewer_feedback_to_fix"] = feedback
    user: list[dict] = [{"type": "text", "text": json.dumps(brief, ensure_ascii=False)}]
    if raw is not None and frame_times:
        user += _frames(raw, [a for a, _ in frame_times], [b for _, b in frame_times])
    answer = router.complete(
        "director_plan",
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        LlmPlan,
    )
    spoken = " ".join(t.text for t in tokens)
    plan, _ = build_plan(answer.value, tokens, duration_s, product_assets, spoken, set(footage or {}))
    return plan, answer.model
