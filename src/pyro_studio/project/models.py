"""Versioned project document: the single source of truth for one Short.

Time is stored as integer microseconds in the source file. Every speech segment keeps the
transcript word ids it was built from, so no spoken text can exist without a source range.
"""

import hashlib
import secrets
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pyro_studio.director.plan import DirectorPlan

SCHEMA_VERSION = 2

SegmentRole = Literal["hook", "context", "item", "payoff", "cta", "other"]


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TimeRange(Frozen):
    start_us: int = Field(ge=0)
    end_us: int

    @model_validator(mode="after")
    def _ordered(self) -> "TimeRange":
        if self.end_us <= self.start_us:
            raise ValueError(f"end_us {self.end_us} must be after start_us {self.start_us}")
        return self

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


class Word(Frozen):
    id: str
    text: str
    start_us: int = Field(ge=0)
    end_us: int


class Transcript(Frozen):
    source_id: str
    language: str
    engine: str
    ran_on: str  # "local" or the service name, so the user can see where audio went
    words: tuple[Word, ...]


class Source(Frozen):
    id: str
    path: str
    sha256: str
    duration_us: int = Field(gt=0)


AssetOrigin = Literal["user", "library", "third_party", "generated"]


class Asset(Frozen):
    """A picture, clip, sound or other material; third-party material keeps source and credit."""

    id: str
    kind: Literal["footage", "image", "audio", "other"]
    path: str
    sha256: str
    origin: AssetOrigin
    source_url: str | None = None
    creator: str | None = None
    license: str | None = None
    credit_text: str | None = None  # shown in a corner of the picture when the asset is on screen
    retrieved_at: str | None = None  # UTC, ISO 8601
    label: str | None = None  # what it shows, for example the product name

    @model_validator(mode="after")
    def _third_party_needs_credit(self) -> "Asset":
        if self.origin == "third_party" and not (self.source_url and self.credit_text):
            raise ValueError("third_party assets need source_url and credit_text")
        return self


class CaptionsConfig(BaseModel):
    """How spoken-word captions look; the render reads it, the editor and chat edit it."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    y: int = Field(default=1330, ge=0, le=1800)  # top of the caption block in the 1920 px frame
    size: int = Field(default=112, ge=40, le=200)
    emphasis_color: str = "#FFD500"
    uppercase: bool = True
    max_words: int = Field(default=3, ge=1, le=6)


class MusicChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_id: str | None = None  # a track of the music catalogue; None lets the director pick
    mood: str = "driving"
    gain_db: float = -10.0
    user_chosen: bool = False  # a manual choice is never replaced by the director


class RenderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fps: str = "30000/1001"  # follows the source; NTSC 29.97 for the supplied recordings
    quality: str = "looks"  # draft | looks | delivery
    grade: bool = True
    stabilise: bool = False
    preview_tier: str = "final"  # final | proxy | stills


class AiDecision(BaseModel):
    """What a model decided, kept so a person can see, approve or reject it."""

    id: str = Field(default_factory=lambda: new_id("dec"))
    task: str
    model: str
    summary: str
    approved: bool | None = None  # None = not looked at yet
    at: str = ""


class StorySegment(Frozen):
    id: str
    source_id: str
    word_ids: tuple[str, ...] = Field(min_length=1)
    source_range: TimeRange
    order: int = Field(ge=0)
    role: SegmentRole = "other"
    reason: str = ""


class OpRecord(Frozen):
    """One applied operation with the operation that reverses it."""

    op_id: str
    op: dict[str, Any]
    inverse: dict[str, Any]
    actor: str
    reason: str
    group: str | None = None  # operations of one request undo and redo together


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = SCHEMA_VERSION
    id: str = Field(default_factory=lambda: new_id("prj"))
    title: str
    sources: list[Source] = Field(default_factory=list)
    assets: list[Asset] = Field(default_factory=list)
    transcripts: list[Transcript] = Field(default_factory=list)
    story: list[StorySegment] = Field(default_factory=list)
    voice_speed: float = Field(default=1.1, ge=0.9, le=1.4)
    captions: bool = True
    director_plan: DirectorPlan | None = None  # the shot list: scenes, graphics, sounds, VFX
    captions_config: CaptionsConfig = Field(default_factory=CaptionsConfig)
    music: MusicChoice = Field(default_factory=MusicChoice)
    render_settings: RenderSettings = Field(default_factory=RenderSettings)
    ai_decisions: list[AiDecision] = Field(default_factory=list)
    history: list[OpRecord] = Field(default_factory=list)
    redo: list[OpRecord] = Field(default_factory=list)

    def revision(self) -> str:
        """Identity of the current edit state: the applied operations plus the build settings."""
        text = ",".join(r.op_id for r in self.history) + f"|{self.voice_speed}|{self.captions}"
        return hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()[:12]

    def transcript_for(self, source_id: str) -> Transcript | None:
        return next((t for t in self.transcripts if t.source_id == source_id), None)
