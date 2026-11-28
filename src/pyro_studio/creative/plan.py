"""Scene plan: what appears on screen when. Structured and validated; rendering derives from it."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Cue(_Model):
    """One graphic on screen from `start_s` to `end_s` (seconds in the finished Short)."""

    id: str
    component: str
    start_s: float = Field(ge=0)
    end_s: float
    params: dict[str, Any] = Field(default_factory=dict)
    sound: str | None = None  # sound-effect name played at start_s
    reason: str = ""  # why the creative director chose it, shown to the user

    @model_validator(mode="after")
    def _ordered(self) -> "Cue":
        if self.end_s <= self.start_s:
            raise ValueError(f"cue {self.id}: end_s must be after start_s")
        return self


class AssetRef(_Model):
    path: str
    credit_text: str | None = None  # shown while the asset is on screen
    kind: str = "image"  # image | video


class ScenePlan(_Model):
    duration_s: float = Field(gt=0)
    background: str  # key into `assets`
    assets: dict[str, AssetRef]
    cues: tuple[Cue, ...]
    punches: tuple[float, ...] = ()  # moments of a small camera punch (impacts, hard cuts)

    @model_validator(mode="after")
    def _consistent(self) -> "ScenePlan":
        if self.background not in self.assets:
            raise ValueError(f"background asset {self.background!r} is not in assets")
        ids = [c.id for c in self.cues]
        if len(ids) != len(set(ids)):
            raise ValueError("cue ids must be unique")
        late = [c.id for c in self.cues if c.end_s > self.duration_s + 1e-6]
        if late:
            raise ValueError(f"cues end after the Short: {late}")
        return self
