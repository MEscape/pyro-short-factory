"""Planner for list videos: a retailer offer with several products, each with a price.

Example speech: "Ab dem 3. Dezember ... Aldi Süd ... Auf Platz 3 das Pyro Superstars für 8,99 Euro
... Welchen Artikel würdet ihr euch holen?". Items are found by their names in the product
lexicon, so only products whose spelling is verified get a card. A product without an image gets a
text card instead of an invented picture.
"""

import re
from dataclasses import dataclass

from PIL import Image

from pyro_studio.creative.lexicon import find_product
from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.creative.planner import (
    Sfx,
    ShortPlan,
    _Text,
    _tokens,
    caption_cues,
)
from pyro_studio.project.models import Project
from pyro_studio.render.cut import cut_list

PRICE = re.compile(r"(\d+(?:[.,]\d+)?) euro")
MONTHS = {
    "januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
    "oktober", "november", "dezember",
}  # fmt: skip


@dataclass(frozen=True)
class OfferInputs:
    background: AssetRef
    items: dict[str, AssetRef]  # canonical product name -> image; missing names get a text card
    retailer: str | None = None  # shown as a text chip, never as a logo


def _fit_width(path: str, *, max_w: float = 940, max_h: float = 640) -> float:
    """Card width that keeps a tall box out of the caption zone (unknown size: full width)."""
    try:
        with Image.open(path) as image:
            width, height = image.size
    except OSError:
        return max_w
    return round(min(max_w, max_h * width / height), 1)


def has_offer_list(project: Project, *, pad_us: int = 90_000) -> bool:
    text = _Text(_tokens(project, cut_list(project, pad_us=pad_us)))
    return len(find_product(text.text)) >= 2


def plan_offer_list(
    project: Project,
    inputs: OfferInputs,
    *,
    pad_us: int = 90_000,
    speed: float = 1.0,
    captions: bool = True,
) -> ShortPlan:
    ranges = cut_list(project, pad_us=pad_us)
    voice_end = sum(e - s for _, s, e in ranges) / 1e6 / speed
    text = _Text(_tokens(project, ranges, speed))
    total = round(voice_end + 0.9, 2)
    notes: list[str] = []
    cues: list[Cue] = []
    sfx: list[Sfx] = []
    punches: list[float] = []

    def at(char_pos: int) -> float:
        return text.tokens[max(0, text.text[:char_pos].count(" "))].start_s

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

    hits = find_product(text.text)
    first_item = at(hits[0][1]) if hits else total
    question_at = None
    last_seg = sorted(project.story, key=lambda s: s.order)[-1]
    words = {w.id: w for t in project.transcripts for w in t.words}
    if words[last_seg.word_ids[-1]].text.strip().endswith("?"):
        question_at = next((t.start_s for t in text.tokens if t.segment == last_seg.order), None)

    date = re.search(r"ab dem (\d{1,2}) (\w+)", text.text)
    if date and date.group(2) in MONTHS and first_item > 1.2:
        start = at(date.start())
        end = first_item - 0.15
        add(
            "date",
            "calendar",
            max(0.1, start),
            end,
            {"month": date.group(2).capitalize(), "day": date.group(1), "cy": 930, "size": 540},
            f"sale start '{date.group(0)}' spoken",
            "pop",
        )
        if inputs.retailer:
            add(
                "retailer",
                "kicker",
                max(0.1, start),
                end,
                {"text": inputs.retailer, "y": 215, "color": "#0a4ea3"},
                "retailer named in the speech",
                "whoosh",
            )
        punches.append(round(max(0.1, start), 2))

    info_end = (question_at - 0.05) if question_at else total
    for n, (name, start_pos, _) in enumerate(hits):
        t0 = at(start_pos) - 0.15
        t1 = (at(hits[n + 1][1]) - 0.15) if n + 1 < len(hits) else info_end
        price = PRICE.search(text.text, start_pos)
        rank = None
        for m in re.finditer(r"platz (\d)", text.text[:start_pos]):
            if start_pos - m.end() < 40:
                rank = m.group(1)
        key = f"item{n}"
        add(
            f"name{n}",
            "kicker",
            t0,
            t1,
            {"text": name, "y": 215},
            f"{name} named at {t0 + 0.15:.1f}s",
            "whoosh",
        )
        if name in inputs.items:
            add(
                f"product{n}",
                "product",
                t0,
                t1,
                {
                    "image": key,
                    "cx": 540,
                    "cy": 1000,
                    "width": _fit_width(inputs.items[name].path),
                    "moves": [
                        {"t": round(t0 + 1.6, 2), "cx": 540, "cy": 985, "scale": 1.04, "rot": 1.5}
                    ],
                },
                f"image of {name}",
            )
        else:
            notes.append(f"no verified image for {name}: text card instead")
            add(
                f"product{n}",
                "spec_line",
                t0,
                t1,
                {"text": name, "y": 760, "size": 110},
                f"text card for {name}",
            )
        if rank:
            add(
                f"rank{n}",
                "badge",
                t0 + 0.1,
                t1,
                {"text": f"#{rank}", "cx": 175, "cy": 470, "size": 230, "color": "#15151a"},
                f"'platz {rank}' spoken",
                "pop",
            )
        if price:
            amount = price.group(1).replace(".", ",")
            ptime = at(price.start())
            add(
                f"price{n}",
                "price_tag",
                ptime - 0.1,
                t1,
                {"text": f"{amount} €", "cx": 850, "cy": 1250, "size": 330},
                f"price spoken at {ptime:.1f}s",
                "stamp",
            )
            punches.append(round(ptime, 2))
        else:
            notes.append(f"no price spoken for {name}")

    if question_at is not None:
        add(
            "question",
            "pictogram",
            question_at,
            total,
            {"kind": "question", "cy": 700, "size": 460},
            "closing question",
            "pop",
        )
        add(
            "cta",
            "cta",
            question_at + 0.3,
            total,
            {"text": "Deine Wahl?", "y": 1040},
            "comment prompt",
        )
    if captions:
        for cap_id, start, end, params in caption_cues(text.tokens, until_s=info_end):
            add(cap_id, "caption", start, end, params, "spoken words")

    if not hits:
        raise ValueError("no known product was named in the speech")
    assets = {"paper": inputs.background}
    assets.update(
        {
            f"item{n}": inputs.items[name]
            for n, (name, _, _) in enumerate(hits)
            if name in inputs.items
        }
    )
    scene = ScenePlan(
        duration_s=total,
        background="paper",
        assets=assets,
        cues=tuple(cues),
        punches=tuple(punches),
    )
    return ShortPlan(
        scene=scene,
        sfx=tuple(sorted(sfx, key=lambda s: s.at_s)),
        payoff_at_s=None,
        notes=tuple(notes),
    )
