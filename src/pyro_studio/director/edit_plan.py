"""Edit plans: a timestamp plan written by the owner becomes validated, reversible operations.

Lines look like `0:03 Aldi Logo`, `bei 8s Preis 8,99`, `12.5 Video Feuerwerk Nacht`, `ab 15 Zoom`,
`20s Übergang whip`, `22 entfernen`. The first number on a line is the time in the finished Short.
Graphics may only carry numbers that were spoken (the plan is refused otherwise, with the reason),
like everything else in the project. A free-text brief (what to show and what to avoid) is handed to
the director as constraints (`brief_constraints`).
"""

import re
from dataclasses import dataclass

from pyro_studio.creative.lexicon import find_retailer
from pyro_studio.director.plan import CAMERA_ZOOM, GraphicSpec, Visual, fact_violations
from pyro_studio.director.plan import Transition as TransitionName
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops
from pyro_studio.project.models import Project

TIME = re.compile(r"^\s*(?:bei|ab|at|um)?\s*(?:(\d+):(\d{2})(?:[.,](\d+))?|(\d+(?:[.,]\d+)?)\s*(?:s|sek\w*|sec)?)\s+(.*)$", re.IGNORECASE)
TRANSITIONS = {"whip", "zoom", "flash", "pixel", "iris", "slice", "blur", "wipe", "fade", "dip", "radial", "squeeze"}


@dataclass(frozen=True)
class PlanLine:
    text: str
    at_s: float | None
    op: ops.AnyOp | None
    message: str


def _seconds(m: re.Match[str]) -> float:
    if m.group(1) is not None:
        frac = float(f"0.{m.group(3)}") if m.group(3) else 0.0
        return int(m.group(1)) * 60 + int(m.group(2)) + frac
    return float(m.group(4).replace(",", "."))


def _shot_at(project: Project, t: float) -> str | None:
    plan = project.director_plan
    return next((s.id for s in plan.shots if s.start_s <= t < s.end_s), None) if plan else None


def _line_op(project: Project, shot_id: str, t: float, rest: str) -> tuple[ops.AnyOp | None, str]:
    low = rest.lower()
    plan = project.director_plan
    assert plan is not None
    shot = next(s for s in plan.shots if s.id == shot_id)
    if re.search(r"\b(entfern\w*|lösch\w*|remove|delete)\b", low):
        return plan_ops.RemoveShot(shot_id=shot_id), "scene removed"
    if "logo" in low:
        name = find_retailer(low) or re.sub(r"(?i)\blogo\b", "", rest).strip().title()
        return plan_ops.AssignAsset(shot_id=shot_id, visual=Visual(kind="logo_card", label=name, query=f"{name} logo")), f"logo of {name}"
    m = re.search(r"(?:preis|price)\s*(\d+(?:[.,]\d+)?)", low)
    if m:
        value = m.group(1).replace(".", ",")
        return plan_ops.AddGraphic(shot_id=shot_id, graphic=GraphicSpec(skin="price_swing", at_s=max(t - shot.start_s, 0.0), duration_s=1.6, stage="price", content={"price": f"{value} €"}, sfx="shine")), f"price tag {value}"
    m = re.search(r"(?:übergang|transition|schnitt)\s+(\w+)", low) or re.search(rf"\b({'|'.join(sorted(TRANSITIONS - {'zoom'}))})\b", low)
    if m and m.group(1) in TRANSITIONS:
        return plan_ops.ChangeTransition(shot_id=shot_id, transition=m.group(1), length_s=0.18), f"transition {m.group(1)}"  # type: ignore[arg-type]
    m = re.search(r"\b(zoom|punch|push|pull|drift|static)\w*", low)
    if m:
        cam = {"zoom": "push_in", "push": "push_in", "pull": "pull_out"}.get(m.group(1), m.group(1))
        if cam in CAMERA_ZOOM:
            return plan_ops.SetShot(shot=shot.model_copy(update={"camera": cam})), f"camera {cam}"
    m = re.search(r"\b(?:b-?roll|video|stock|footage|clip)\s+(.+)$", rest, re.IGNORECASE)
    if m:
        return plan_ops.AssignAsset(shot_id=shot_id, visual=Visual(kind="stock_video", query=m.group(1).strip())), f"footage '{m.group(1).strip()}'"
    if re.search(r"\b(sprecher|speaker|talking|gesicht)\b", low):
        return plan_ops.AssignAsset(shot_id=shot_id, visual=Visual(kind="speaker")), "speaker"
    m = re.search(r"\b(?:text|titel|headline|überschrift)\s+(.+)$", rest, re.IGNORECASE)
    if m:
        return plan_ops.AddGraphic(shot_id=shot_id, graphic=GraphicSpec(skin="mesc_headline", at_s=max(t - shot.start_s, 0.0), duration_s=1.4, content={"headline": m.group(1).strip().upper(), "y": 300, "size": 150}, sfx="pop")), f"headline '{m.group(1).strip()}'"
    return None, "not understood"


def parse_plan(project: Project, text: str, spoken_text: str = "") -> list[PlanLine]:
    """Interpret every line; lines that cannot be applied say why. Nothing is applied here."""
    out: list[PlanLine] = []
    for raw in text.splitlines():
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        m = TIME.match(raw)
        if m is None:
            out.append(PlanLine(raw, None, None, "no time found at the start of the line"))
            continue
        t, rest = _seconds(m), m.group(5)
        sid = _shot_at(project, t)
        if sid is None:
            out.append(PlanLine(raw, t, None, f"no shot at {t:.1f}s"))
            continue
        op, message = _line_op(project, sid, t, rest)
        if isinstance(op, plan_ops.AddGraphic) and spoken_text:
            from pyro_studio.director.plan import DirectorPlan, Shot

            probe = DirectorPlan(duration_s=1.0, shots=[Shot(id="p", start_s=0, end_s=1.0, visual=Visual(kind="text_card"), graphics=[op.graphic])])
            bad = fact_violations(probe, spoken_text)
            if bad:
                op, message = None, "refused: that number was not spoken in the recording"
        out.append(PlanLine(raw, t, op, message))
    return out


def apply_plan(project: Project, lines: list[PlanLine], *, actor: str = "user") -> Project:
    """Apply the understood lines as one undoable group (a person's plan: manual overrides)."""
    group = f"plan_{abs(hash(tuple(line.text for line in lines))) % 10**8}"
    current = project
    for line in lines:
        if line.op is not None:
            current = ops.apply(current, line.op, actor=actor, reason=f"edit plan: {line.text.strip()}", group=group)
    return current


def brief_constraints(brief: str) -> dict[str, list[str]]:
    """Rule-based reading of a free-text brief: what to avoid and what must appear."""
    avoid, require = [], []
    for sentence in re.split(r"[.;\n]", brief):
        low = sentence.lower().strip()
        for kind in ("meme", "stock", "musik", "music", "zoom", "logo", "preis", "text"):
            if kind in low and re.search(r"\b(kein\w*|ohne|nicht|no|without|avoid|vermeide\w*)\b", low):
                avoid.append(kind)
            elif kind in low and re.search(r"\b(zeige?|mit|immer|must|always|show|bei jedem)\b", low):
                require.append(kind)
    return {"avoid": sorted(set(avoid)), "require": sorted(set(require))}


_ = TransitionName
