"""DirectorPlan: the structured, validated result of the creative direction of one Short.

The plan says, for every stretch of the timeline, what is shown (intent), which picture, which
camera move, which transition, which graphics and sounds, and why. It never carries spoken text
of its own: graphics may only show facts that were spoken (`fact_violations`). Deterministic code
renders the plan; a plan is plain data, so it can be stored, diffed, reverted and reviewed.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VisualKind = Literal[
    "speaker", "product_image", "flyer", "logo_card", "stock_video", "product_video",
    "meme", "fx_card", "text_card", "payoff",
]  # fmt: skip
Camera = Literal["static", "push_in", "pull_out", "punch", "drift"]
Transition = Literal[
    "cut", "fade", "whip", "whip_right", "slide_up", "zoom", "radial", "iris", "pixel", "wipe",
    "blur", "flash", "dip", "squeeze", "slice",
]  # fmt: skip

CAMERA_ZOOM = {
    "static": (1.0, 1.0),
    "push_in": (1.0, 1.10),
    "pull_out": (1.10, 1.0),
    "punch": (1.18, 1.04),
    "drift": (1.04, 1.0),
}
VIDEO_KINDS = {"stock_video", "product_video", "payoff", "meme"}
MAX_STILL_S = 2.5  # reference Shorts never hold one picture longer (docs/REFERENCE_ANALYSIS.md)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Visual(_M):
    kind: VisualKind
    asset_id: str | None = None  # an asset of the project or of the shared library
    query: str | None = None  # what to look for when no asset is given yet
    label: str = ""  # product or retailer name for cards


class GraphicSpec(_M):
    skin: str
    at_s: float = Field(default=0.0, ge=0)  # seconds after the start of the shot
    duration_s: float = Field(gt=0)
    content: dict[str, Any] = Field(default_factory=dict)
    scene: dict[str, Any] = Field(default_factory=dict)
    stage: str = "full"
    asset_ids: list[str] = Field(default_factory=list)
    sfx: str | None = None  # sound effect played when the graphic enters


class SfxSpec(_M):
    name: str
    at_s: float = Field(default=0.0, ge=0)
    gain_db: float = -9.0


class Effect(_M):
    """A picture effect on one shot (VFX): selective blur or mosaic of a box, glow, cut-out."""

    kind: Literal[
        "blur_region", "mosaic", "glow", "bg_remove", "green_screen", "light_leak", "grain"
    ]
    box: tuple[float, float, float, float] = (0.3, 0.3, 0.4, 0.2)  # x, y, w, h as fractions
    track: bool = False  # follow the object inside the box (OpenCV tracker)
    strength: float = Field(default=0.6, ge=0, le=1)
    params: dict[str, Any] = Field(default_factory=dict)


class Shot(_M):
    id: str
    start_s: float = Field(ge=0)
    end_s: float
    visual: Visual
    camera: Camera = "static"
    transition_in: Transition = "cut"
    transition_s: float = Field(default=0.0, ge=0, le=0.6)
    graphics: list[GraphicSpec] = Field(default_factory=list)
    sfx: list[SfxSpec] = Field(default_factory=list)
    effects: list[Effect] = Field(default_factory=list)
    intent: str = ""
    reason: str = ""

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    @model_validator(mode="after")
    def _ordered(self) -> "Shot":
        if self.end_s <= self.start_s:
            raise ValueError(f"shot {self.id}: end_s must be after start_s")
        return self


class DirectorPlan(_M):
    version: int = 1
    source: Literal["rules", "llm", "manual"] = "rules"
    duration_s: float = Field(gt=0)
    shots: list[Shot]
    music_mood: str = "driving"
    music_query: str = ""
    avoid: list[str] = Field(default_factory=list)  # what the director decided NOT to show
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _contiguous(self) -> "DirectorPlan":
        ids = [s.id for s in self.shots]
        if len(ids) != len(set(ids)):
            raise ValueError("shot ids must be unique")
        t = 0.0
        for s in self.shots:
            if abs(s.start_s - t) > 0.02:
                raise ValueError(
                    f"shot {s.id} starts at {s.start_s:.2f} but the previous ends at {t:.2f}"
                )
            t = s.end_s
        if abs(t - self.duration_s) > 0.05:
            raise ValueError(f"shots end at {t:.2f}, the Short lasts {self.duration_s:.2f}")
        return self


LAYOUT_KEYS = {
    "x",
    "y",
    "r",
    "len",
    "angle",
    "size",
    "color",
    "decimals",
    "bg",
    "beats",
    "variant",
    "side",
}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[str]:
    return {re.sub(r",0+$", "", n.replace(".", ",")).rstrip(",") for n in _NUMBER.findall(text)}  # "25.0" is 25


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() if k not in LAYOUT_KEYS for s in _strings(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _strings(v)]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [str(value)]
    return []


def fact_violations(
    plan: DirectorPlan, spoken_text: str, known: set[str] | None = None
) -> list[str]:
    """Numbers shown by graphics that were not spoken (nor given by a recorded source in `known`)."""
    allowed = _numbers(spoken_text) | (known or set())
    problems = []
    for shot in plan.shots:
        for g in shot.graphics:
            if g.skin in {"mesc_caption"}:
                continue
            shown = _numbers(" ".join(_strings(g.content) + _strings(g.scene)))
            for n in sorted(shown - allowed):
                problems.append(f"{shot.id}/{g.skin}: shows {n}, which was not spoken")
    return problems
