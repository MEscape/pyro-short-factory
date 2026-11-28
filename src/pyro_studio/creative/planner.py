"""Rule-based creative director for product explainers: spoken facts become timed graphics.

Every graphic that shows a fact is triggered by the words that state it, so the number on screen
is the number the creator said. Nothing is added from outside knowledge. A language-model
director can produce the same ScenePlan later; this one is deterministic and testable.
"""

import bisect
import re
from dataclasses import dataclass, field

from pyro_studio.creative.lexicon import display_spelling
from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.project.models import Project
from pyro_studio.render.cut import cut_list, to_output_s

ARTICLE_ENDING = {"der": "r", "die": "", "das": "s"}
OUTRO = re.compile(r"^(vielen dank|danke|tsch(ü|u)ss|bis (zum )?(nächsten|bald))")
SPEC_ZONE_Y = (1050, 1190, 1330)


@dataclass(frozen=True)
class Sfx:
    name: str
    at_s: float
    gain_db: float = -6.0


@dataclass(frozen=True)
class Payoff:
    asset_key: str
    media_start_s: float
    duration_s: float


@dataclass(frozen=True)
class PlanInputs:
    background: AssetRef
    product: AssetRef
    payoff: Payoff | None = None
    payoff_asset: AssetRef | None = None


@dataclass(frozen=True)
class ShortPlan:
    scene: ScenePlan
    sfx: tuple[Sfx, ...]
    payoff_at_s: float | None
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Token:
    text: str
    start_s: float
    end_s: float
    raw: str = ""
    segment: int = -1


def _norm(word: str) -> str:
    # only the word edges: the comma inside "8,99" belongs to the number
    return re.sub(r"^[.,!?;:\"“”„]+|[.,!?;:\"“”„]+$", "", word.lower()).strip()


def _tokens(
    project: Project, ranges: list[tuple[str, int, int]], speed: float = 1.0
) -> list[Token]:
    out: list[Token] = []
    segment_of = {word_id: seg.order for seg in project.story for word_id in seg.word_ids}
    for transcript in project.transcripts:
        for w in transcript.words:
            start = to_output_s(ranges, transcript.source_id, w.start_us)
            end = to_output_s(ranges, transcript.source_id, w.end_us)
            if start is not None and end is not None:
                out.append(
                    Token(
                        _norm(w.text),
                        start / speed,
                        end / speed,
                        w.text.strip(),
                        segment_of.get(w.id, -1),
                    )
                )
    return sorted(out, key=lambda t: t.start_s)


class _Text:
    """The kept words as one string, with a way back from a regex match to the word."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.offsets: list[int] = []
        pos = 0
        parts = []
        for t in tokens:
            self.offsets.append(pos)
            parts.append(t.text)
            pos += len(t.text) + 1
        self.text = " ".join(parts)

    def find(self, pattern: str) -> list[tuple[re.Match[str], Token, Token]]:
        hits = []
        for m in re.finditer(pattern, self.text):
            first = bisect.bisect_right(self.offsets, m.start()) - 1
            last = bisect.bisect_right(self.offsets, max(m.end() - 1, m.start())) - 1
            hits.append((m, self.tokens[first], self.tokens[last]))
        return hits


def spoken_words(
    project: Project, *, pad_us: int = 90_000, speed: float = 1.0
) -> list[tuple[str, float, float]]:
    """(word, start_s, end_s) of every kept word on the finished timeline."""
    ranges = cut_list(project, pad_us=pad_us)
    return [(t.text, t.start_s, t.end_s) for t in _tokens(project, ranges, speed)]


def drop_outro_segments(project: Project) -> list[str]:
    """Ids of trailing segments that only thank the viewer, found from their own words."""
    words = {w.id: w.text for t in project.transcripts for w in t.words}
    ordered = sorted(project.story, key=lambda s: s.order)
    drop: list[str] = []
    for seg in reversed(ordered):
        text = _norm(" ".join(words[w] for w in seg.word_ids))
        if OUTRO.match(text):
            drop.append(seg.id)
        else:
            break
    return drop


EMPHASIS_WORDS = {
    "schein",
    "f2",
    "hammer",
    "titansalut",
    "euro",
    "silvester",
    "singleshot",
    "laut",
    "lauteste",
}


def _emphasis_index(chunk: list[Token]) -> tuple[int, ...]:
    """At most one emphasised word per chunk: a number, then a superlative, then a key noun."""
    for test in (
        lambda t: any(c.isdigit() for c in t.text),
        lambda t: len(t.text) > 6 and t.text.endswith("ste"),
        lambda t: t.text in EMPHASIS_WORDS,
    ):
        for i, token in enumerate(chunk):
            if test(token):
                return (i,)
    return ()


def caption_chunks(tokens: list[Token], *, until_s: float) -> list[list[Token]]:
    """Group words into chunks of at most three words that break at pauses and sentence ends."""
    chunks: list[list[Token]] = []
    current: list[Token] = []
    for token in tokens:
        if token.start_s >= until_s:
            break
        if current:
            gap = token.start_s - current[-1].end_s
            long_line = sum(len(t.raw) + 1 for t in [*current, token]) > 26
            if (
                len(current) >= 3
                or gap > 0.35
                or long_line
                or token.segment != current[-1].segment  # a new phrase starts a new caption
                or current[-1].raw.endswith((".", "?", "!"))
            ):
                chunks.append(current)
                current = []
        current.append(token)
    if current:
        chunks.append(current)
    return chunks


def caption_cues(
    tokens: list[Token], *, until_s: float
) -> list[tuple[str, float, float, dict[str, object]]]:
    """(cue id, start, end, params) for each caption chunk; chunks never run past `until_s`."""
    chunks = caption_chunks(tokens, until_s=until_s)
    cues: list[tuple[str, float, float, dict[str, object]]] = []
    for n, chunk in enumerate(chunks):
        start = max(0.0, chunk[0].start_s - 0.04)
        nxt = chunks[n + 1][0].start_s - 0.04 if n + 1 < len(chunks) else chunk[-1].end_s + 0.4
        words = tuple(display_spelling(t.raw.rstrip(".,;:")) for t in chunk)
        cues.append(
            (
                f"cap_{n}",
                start,
                min(max(nxt, start + 0.3), until_s),
                {"words": words, "emphasis": _emphasis_index(chunk)},
            )
        )
    return cues


def _price(match: re.Match[str]) -> str:
    amount = match.group(2).replace(".", ",")
    return f"{'~' if match.group(1) else ''}{amount} €"


def _idle_drift(moves: list[dict[str, float]], start: float, end: float) -> list[dict[str, float]]:
    """Small push-ins and tilts so the product never sits dead still for long."""
    drift: list[dict[str, float]] = []
    t, flip = start + 1.2, 1
    while t < end:
        if all(abs(t - m["t"]) > 0.9 for m in moves):
            base = next(
                (m for m in sorted(moves, key=lambda m: m["t"], reverse=True) if m["t"] < t), None
            )
            cx, cy, scale = (base["cx"], base["cy"], base["scale"]) if base else (540.0, 860.0, 1.0)
            drift.append(
                {
                    "t": round(t, 2),
                    "cx": cx,
                    "cy": cy,
                    "scale": round(scale * (1.035 if flip > 0 else 1.0), 3),
                    "rot": 1.6 * flip,
                }
            )
            flip = -flip
        t += 2.4
    return drift


def plan_short(
    project: Project,
    inputs: PlanInputs,
    *,
    pad_us: int = 90_000,
    speed: float = 1.0,
    captions: bool = True,
) -> ShortPlan:
    ranges = cut_list(project, pad_us=pad_us)
    voice_end = sum(e - s for _, s, e in ranges) / 1e6 / speed
    text = _Text(_tokens(project, ranges, speed))
    notes: list[str] = []
    cues: list[Cue] = []
    sfx: list[Sfx] = []
    punches: list[float] = []

    payoff_hits = text.find(r"so klingt")
    payoff_at: float | None = None
    if inputs.payoff and payoff_hits:
        spoken_end = max(
            (t.end_s for t in text.tokens if t.start_s >= payoff_hits[0][1].start_s),
            default=voice_end,
        )
        payoff_at = round(spoken_end + 0.2, 2)
        total = payoff_at + inputs.payoff.duration_s
    else:
        total = voice_end + 1.2
        if inputs.payoff:
            notes.append("payoff clip given but no 'so klingt' phrase was spoken: clip not placed")
    info_end = (payoff_at - 0.05) if payoff_at else total

    def add(
        cue_id: str,
        component: str,
        start: float,
        end: float,
        params: dict[str, object],
        reason: str,
        sound: str | None = None,
    ) -> None:
        cues.append(
            Cue(
                id=cue_id,
                component=component,
                start_s=round(start, 3),
                end_s=round(min(end, total), 3),
                params=params,
                sound=sound,
                reason=reason,
            )
        )
        if sound:
            sfx.append(Sfx(sound, round(start, 3)))

    # hook: "der lauteste Singleshot" -> orange headline
    hook = text.find(r"(?:(der|die|das) )?(\w+ste) (\w+)")
    hook = [
        h
        for h in hook
        if h[0].group(2) in {"lauteste", "beste", "größte", "stärkste", "günstigste", "krasseste"}
    ]
    hook_end = 3.4
    if hook:
        m, first, _ = hook[0]
        ending = ARTICLE_ENDING.get(m.group(1) or "", "")
        title = f"{m.group(2).capitalize()}{ending} {m.group(3).capitalize()}"
        add(
            "kicker",
            "kicker",
            max(0.05, first.start_s - 0.1),
            hook_end,
            {"text": title, "y": 215},
            f"superlative claim spoken at {first.start_s:.1f}s",
            "whoosh",
        )
    else:
        notes.append("no superlative claim found in the speech: no headline")

    product_end = info_end
    spec_y = iter(SPEC_ZONE_Y)
    first_spec: float | None = None
    for hit in text.find(r"schein")[:1]:
        add(
            "no_license",
            "pictogram",
            hit[1].start_s - 0.05,
            hit[1].start_s + 2.0,
            {"kind": "no_license", "label": "Kein Schein nötig", "cy": 1060, "size": 400},
            f"'{hit[1].text}' spoken at {hit[1].start_s:.1f}s",
            "pop",
        )
    for hit in text.find(r"\bf2\b")[:1]:
        add(
            "badge_f2",
            "badge",
            hit[1].start_s - 0.05,
            hit[1].start_s + 2.6,
            {"text": "F2", "cx": 205, "cy": 300, "size": 270},
            "category F2 spoken",
            "pop",
        )
        punches.append(round(hit[1].start_s, 2))
    for hit in text.find(r"ab (\d{2}) jahren")[:1]:
        add(
            "badge_age",
            "badge",
            hit[1].start_s - 0.7,
            hit[1].start_s + 1.9,
            {
                "text": f"ab {hit[0].group(1)}",
                "cx": 875,
                "cy": 300,
                "size": 270,
                "color": "#15151a",
            },
            "age limit spoken",
            "pop",
        )

    specs: list[tuple[float, str, str]] = []
    for pattern, fmt, why in (
        (r"(\d+) ?mm", "{0} mm", "caliber"),
        (r"(\d+) ?g nem", "{0} g NEM", "net explosive mass"),
        (r"(titansalut)", "Titansalut", "effect"),
    ):
        for m, first, _ in text.find(pattern)[:1]:
            label = fmt.format(*m.groups()) if "{" in fmt else fmt
            specs.append((first.start_s, label, why))
    for start, label, why in sorted(specs):
        y = next(spec_y, SPEC_ZONE_Y[-1])
        first_spec = start if first_spec is None else first_spec
        add(
            f"spec_{len(cues)}",
            "spec_line",
            start - 0.05,
            info_end,
            {"text": label, "y": y, "size": 112},
            f"{why} stated at {start:.1f}s",
            "tick",
        )

    for m, first, _ in text.find(r"(etwa |ca |circa |rund )?(\d+(?:[.,]\d+)?) euro")[:1]:
        pack = text.find(r"(vierer|dreier|zweier|\d+er) pack")
        sub = ""
        if pack:
            kind = pack[0][0].group(1)
            sub = {"vierer": "4er Pack", "dreier": "3er Pack", "zweier": "2er Pack"}.get(
                kind, f"{kind.capitalize()} Pack"
            )
        add(
            "price",
            "price_tag",
            first.start_s - 0.1,
            info_end,
            {"text": _price(m), "sub": sub, "cx": 800, "cy": 370, "size": 330},
            f"price spoken at {first.start_s:.1f}s",
            "stamp",
        )
        punches.append(round(first.start_s, 2))

    question = sorted(project.story, key=lambda s: s.order)
    words = {w.id: w for t in project.transcripts for w in t.words}
    if question and words[question[-1].word_ids[-1]].text.strip().endswith("?"):
        last_seg = question[-1]
        start = (
            to_output_s(ranges, last_seg.source_id, last_seg.source_range.start_us) or voice_end - 2
        )
        add(
            "question",
            "pictogram",
            start,
            total,
            {"kind": "question", "cy": 640, "size": 420},
            "closing question",
            "pop",
        )
        add("cta", "cta", start + 0.3, total, {"text": "Deine Wahl?", "y": 960}, "comment prompt")

    if not cues:
        raise ValueError("nothing in the speech triggered a graphic")

    if captions:
        for cap_id, start, end, params in caption_cues(text.tokens, until_s=info_end):
            add(cap_id, "caption", start, end, params, "spoken words")

    # product stays up through the facts; it moves up and shrinks when spec lines start
    moves: list[dict[str, float]] = []
    if first_spec is not None:
        moves.append(
            {"t": round(first_spec - 0.3, 2), "cx": 540, "cy": 600, "scale": 0.78, "rot": -2}
        )
    moves += _idle_drift(moves, 1.2, product_end - 0.6)
    add(
        "product",
        "product",
        0.15,
        product_end,
        {"image": "product", "cy": 860, "width": 900, "moves": sorted(moves, key=lambda m: m["t"])},
        "product shown for the whole explanation",
    )

    assets = {"paper": inputs.background, "product": inputs.product}
    if inputs.payoff and inputs.payoff_asset and payoff_at is not None:
        assets["payoff"] = inputs.payoff_asset
        cues.append(
            Cue(
                id="payoff",
                component="footage",
                start_s=payoff_at,
                end_s=round(total, 3),
                params={"video": "payoff", "media_start": inputs.payoff.media_start_s},
                reason="'so klingt' spoken: show the real shot",
            )
        )
        sfx.append(Sfx("riser", round(max(0.0, payoff_at - 1.1), 3), -8.0))
        sfx.append(Sfx("impact", payoff_at, -5.0))
        punches.append(payoff_at)
    scene = ScenePlan(
        duration_s=round(total, 3),
        background="paper",
        assets=assets,
        cues=tuple(cues),
        punches=tuple(punches),
    )
    return ShortPlan(
        scene=scene,
        sfx=tuple(sorted(sfx, key=lambda s: s.at_s)),
        payoff_at_s=payoff_at,
        notes=tuple(notes),
    )
