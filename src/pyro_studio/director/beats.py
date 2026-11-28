"""Speech on the finished timeline: words, phrases, and the way back to the recording."""

from dataclasses import dataclass

from pyro_studio.creative.planner import Token, _tokens
from pyro_studio.project.models import Project
from pyro_studio.render.cut import cut_list

PAD_US = 90_000
PHRASE_GAP_S = 0.22
PHRASE_MAX_WORDS = 7


@dataclass(frozen=True)
class Phrase:
    index: int
    tokens: tuple[Token, ...]

    @property
    def start_s(self) -> float:
        return self.tokens[0].start_s

    @property
    def end_s(self) -> float:
        return self.tokens[-1].end_s

    @property
    def text(self) -> str:
        return " ".join(t.raw or t.text for t in self.tokens)


def timeline_tokens(project: Project, *, speed: float, pad_us: int = PAD_US) -> list[Token]:
    return _tokens(project, cut_list(project, pad_us=pad_us), speed)


def phrases(tokens: list[Token]) -> list[Phrase]:
    """Words grouped at pauses, sentence ends and after seven words."""
    out: list[list[Token]] = []
    cur: list[Token] = []
    for tok in tokens:
        if cur and (
            tok.start_s - cur[-1].end_s > PHRASE_GAP_S
            or len(cur) >= PHRASE_MAX_WORDS
            or (cur[-1].raw or "").endswith((".", "!", "?", ","))
        ):
            out.append(cur)
            cur = []
        cur.append(tok)
    if cur:
        out.append(cur)
    return [Phrase(i, tuple(p)) for i, p in enumerate(out)]


def timeline_to_source_s(
    ranges: list[tuple[str, int, int]], speed: float, t_out: float
) -> tuple[str, float]:
    """(source id, seconds in the recording) of a moment of the finished Short."""
    p = t_out * speed * 1_000_000
    elapsed = 0.0
    for sid, start, end in ranges:
        span = end - start
        if p <= elapsed + span:
            return sid, (start + max(0.0, p - elapsed)) / 1e6
        elapsed += span
    sid, _, end = ranges[-1]
    return sid, end / 1e6
