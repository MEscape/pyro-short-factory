"""Deterministic director: a fast, dense shot list from the words alone (also the fallback and the
base the language-model director is checked against).

Shots follow the speech: a new picture about every 1.2 s, cut just before the word it illustrates.
What is shown comes from what is said: products and retailers by name, prices and numbers as
spoken, firework words as footage, everything else alternates between the speaker and designed
cards, so the picture never sits still. Nothing is added from outside knowledge.
"""

import random
import re
from dataclasses import dataclass, field

from pyro_studio.creative.lexicon import PRODUCT_IMAGES, find_product, find_retailer
from pyro_studio.creative.planner import Token
from pyro_studio.director.plan import (
    DirectorPlan,
    GraphicSpec,
    SfxSpec,
    Shot,
    Transition,
    Visual,
)  # fmt: skip

TARGET_S, MIN_S, MAX_S = 1.25, 0.8, 1.9
SPEAKER_SHARE = 0.34
FIREWORK = {
    "feuerwerk", "silvester", "böller", "raketen", "rakete", "batterie", "verbund", "knallt",
    "knall", "laut", "lauteste", "lauter", "schuss", "salut", "jugendfeuerwerk", "gezündet",
    "zünden", "single", "singleshot", "hammer", "explodiert", "brummer", "kiste",
}  # fmt: skip
MONEY = {
    "euro",
    "preis",
    "kostet",
    "günstig",
    "billig",
    "sparen",
    "geld",
    "angebot",
    "teuer",
    "gerade",
}
SHOP = {"kaufen", "verkauft", "laden", "markt", "discounter", "regal", "holen", "schein"}
STOP = {
    "und", "der", "die", "das", "den", "dem", "ein", "eine", "einen", "ist", "sind", "für", "mit",
    "von", "bei", "auf", "zu", "im", "in", "es", "ihr", "du", "ich", "wir", "nicht", "mal", "nur",
    "aber", "auch", "dann", "jetzt", "gibt", "wieder", "diese", "dieser", "euch", "sich", "wie",
    "als", "an", "so", "noch", "ab", "dass", "damit", "oder", "wenn", "was", "hier", "dafür",
}  # fmt: skip
PRICE = re.compile(r"(\d+(?:,\d+)?)\s*(?:euro|€)")
RANK = re.compile(r"platz\s*(\d+)")
UNIT = re.compile(r"(\d+(?:,\d+)?)\s*(mm|schuss|schüsse|g|gramm|sekunden|meter|prozent|%)")
TRANSITIONS: list[Transition] = [
    "whip",
    "zoom",
    "flash",
    "whip_right",
    "pixel",
    "iris",
    "slice",
    "blur",
]


@dataclass(frozen=True)
class DirectorInputs:
    tokens: list[Token]
    duration_s: float
    product_assets: dict[str, str] = field(default_factory=dict)  # product name -> asset id
    retailer: str | None = None
    seed: int = 7


def split_shots(tokens: list[Token], duration_s: float) -> list[tuple[float, float, list[Token]]]:
    """(start, end, words) of each shot; cuts fall just before the next word."""
    groups: list[list[Token]] = [[]]
    for i, tok in enumerate(tokens):
        if (
            groups[-1]
            and tok.end_s - groups[-1][0].start_s > MAX_S
            and groups[-1][-1].end_s - groups[-1][0].start_s >= MIN_S
        ):
            groups.append([])
        groups[-1].append(tok)
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        length = tok.end_s - groups[-1][0].start_s
        sentence_end = (tok.raw or "").endswith((".", "!", "?"))
        if nxt and (length >= TARGET_S or (sentence_end and length >= MIN_S) or length >= MAX_S):
            groups.append([])
    if not groups[-1]:
        groups.pop()
    bounds: list[tuple[float, float, list[Token]]] = []
    for g in groups:
        if g:
            bounds.append((g[0].start_s, g[-1].end_s, g))
    out: list[tuple[float, float, list[Token]]] = []
    for k, (s, e, g) in enumerate(bounds):
        start = 0.0 if k == 0 else max(out[-1][0] + 0.3, s - 0.04)
        out.append((start, e, g))
    shots: list[tuple[float, float, list[Token]]] = []
    for k, (s, _, g) in enumerate(out):
        end = out[k + 1][0] if k + 1 < len(out) else duration_s
        shots.append((s, end, g))
    if (
        len(shots) > 1 and shots[-1][1] - shots[-1][0] < 0.5
    ):  # a sliver at the end joins the last shot
        last = shots.pop()
        shots[-1] = (shots[-1][0], last[1], shots[-1][2] + last[2])
    return shots


def _key_word(words: list[Token]) -> str | None:
    cands = [t for t in words if t.text not in STOP and len(t.text) >= 4 and not t.text.isdigit()]
    return max(cands, key=lambda t: len(t.text)).raw.strip(".,!?;:") if cands else None


def _g(skin: str, dur: float, content: dict | None = None, *, at: float = 0.05, sfx: str | None = None,
       stage: str = "full", assets: list[str] | None = None, scene: dict | None = None) -> GraphicSpec:  # fmt: skip
    return GraphicSpec(skin=skin, at_s=at, duration_s=max(0.3, dur), content=content or {}, scene=scene or {},
                       stage=stage, asset_ids=assets or [], sfx=sfx)  # fmt: skip


def plan_rules(inp: DirectorInputs) -> DirectorPlan:
    rnd = random.Random(inp.seed)
    spans = split_shots(inp.tokens, inp.duration_s)
    shots: list[Shot] = []
    speaker_time = 0.0
    last_product: str | None = None
    cycle = rnd.sample(TRANSITIONS, len(TRANSITIONS))
    avoided: list[str] = []
    for i, (start, end, words) in enumerate(spans):
        text = " ".join(t.text for t in words)
        raw_text = " ".join(t.raw or t.text for t in words)
        dur = end - start
        gdur = min(dur - 0.05, 1.7)
        graphics: list[GraphicSpec] = []
        sfx: list[SfxSpec] = []
        product = find_product(text)
        retailer = find_retailer(text)
        price, rank, unit = PRICE.search(text), RANK.search(text), UNIT.search(text)
        key = _key_word(words)
        fw = any(t.text in FIREWORK for t in words)
        intent = reason = ""
        if i == 0:
            visual = Visual(kind="speaker")
            intent, reason = "hook", "the Short opens on the speaker so the voice has a face"
            camera = "punch"
            if key:
                graphics.append(
                    _g(
                        "mesc_headline",
                        gdur,
                        {"headline": key.upper(), "y": 300, "size": 150},
                        sfx="pop",
                    )
                )
        elif retailer:
            visual = Visual(kind="logo_card", query=f"{retailer} logo", label=retailer)
            intent, reason, camera = (
                "retailer named",
                f"{retailer} is spoken: show its logo card",
                "push_in",
            )
        elif product and product[0][0] in inp.product_assets:
            name = product[0][0]
            last_product = name
            visual = Visual(kind="product_image", asset_id=inp.product_assets[name], label=name)
            camera, intent, reason = (
                "push_in",
                "product named",
                f"{name} is spoken: show the product",
            )
            graphics.append(
                _g(
                    "mesc_headline",
                    gdur,
                    {"headline": name.upper().replace(" ", "\n", 1), "y": 220, "size": 120},
                    sfx="pop",
                )
            )
            graphics.append(
                _g(
                    "mesc_arrow",
                    min(gdur, 1.2),
                    {"x": 800, "y": 860, "angle": 140, "len": 330},
                    at=0.3,
                    sfx="pop",
                )
            )
            if rank:
                graphics.append(
                    _g(
                        "mesc_headline",
                        gdur,
                        {
                            "headline": f"PLATZ {rank.group(1)}",
                            "y": 1180,
                            "size": 190,
                            "highlight": ["PLATZ"],
                        },
                        at=0.2,
                        sfx="impact",
                    )
                )
        elif price:
            visual = (
                Visual(
                    kind="product_image",
                    asset_id=inp.product_assets[last_product],
                    label=last_product,
                )
                if last_product and last_product in inp.product_assets
                else Visual(kind="fx_card", query="sparks")
            )
            camera, intent, reason = (
                "push_in",
                "price spoken",
                "the price is shown as a tag while it is said",
            )
            graphics.append(
                _g(
                    "price_swing",
                    min(dur + 0.4, 2.0),
                    {"price": f"{price.group(1)} €", "headline": ""},
                    at=0.1,
                    sfx="shine",
                    stage="price",
                )
            )
        elif rank:
            visual = Visual(kind="text_card")
            camera, intent, reason = "drift", "rank spoken", "the rank is set big"
            graphics.append(
                _g(
                    "mesc_headline",
                    gdur,
                    {
                        "headline": f"PLATZ {rank.group(1)}",
                        "y": 700,
                        "size": 260,
                        "highlight": ["PLATZ"],
                    },
                    sfx="impact",
                )
            )
        elif unit:
            visual = Visual(kind="fx_card", query="speed lines")
            camera, intent, reason = (
                "push_in",
                "measure spoken",
                "the measure counts up as it is said",
            )
            graphics.append(
                _g(
                    "mesc_number",
                    gdur,
                    {
                        "value": float(unit.group(1).replace(",", ".")),
                        "unit": "",
                        "label": unit.group(2),
                        "decimals": 1 if "," in unit.group(1) else 0,
                        "y": 640,
                    },
                    sfx="tick",
                )
            )
        elif fw and rnd.random() < 0.8:
            visual = Visual(kind="stock_video", query="fireworks night sky")
            camera, intent, reason = (
                "static",
                "firework word spoken",
                "footage of fireworks while they are mentioned",
            )
            if key:
                graphics.append(
                    _g(
                        "mesc_headline",
                        gdur,
                        {"headline": key.upper(), "y": 300, "size": 140},
                        sfx="pop",
                    )
                )
        elif any(t.text in MONEY for t in words):
            visual = Visual(kind="stock_video", query="euro money cash")
            camera, intent, reason = (
                "static",
                "money word spoken",
                "money footage while price or money is mentioned",
            )
        elif any(t.text in SHOP for t in words) and rnd.random() < 0.7:
            visual = Visual(kind="stock_video", query="supermarket shopping")
            camera, intent, reason = (
                "static",
                "shopping word spoken",
                "supermarket footage for buying",
            )
        else:
            speaker_ok = (
                speaker_time / max(end, 1.0) < SPEAKER_SHARE and shots[-1].visual.kind != "speaker"
            )
            if i == len(spans) - 1 or (speaker_ok and rnd.random() < 0.6):
                visual = Visual(kind="speaker")
                camera = rnd.choice(["push_in", "punch", "pull_out"])
                intent, reason = "speaker beat", "the speaker punctuates the explanation"
                if key and len(key) >= 6 and rnd.random() < 0.45:
                    graphics.append(
                        _g(
                            "mesc_headline",
                            gdur,
                            {"headline": key.upper(), "y": 300, "size": 140},
                            sfx="pop",
                        )
                    )
            elif rnd.random() < 0.7:
                visual = Visual(
                    kind="stock_video",
                    query=rnd.choice(["fireworks night sky", "new year fireworks", "fireworks"]),
                )
                camera, intent, reason = (
                    "static",
                    "b-roll",
                    "firework footage keeps the picture moving between facts",
                )
                if key:
                    graphics.append(
                        _g(
                            "mesc_headline",
                            gdur,
                            {"headline": key.upper(), "y": 300, "size": 140},
                            sfx="pop",
                        )
                    )
            else:
                visual = Visual(
                    kind="fx_card", query=rnd.choice(["sparks", "speed lines", "firework"])
                )
                camera, intent, reason = (
                    "push_in",
                    "emphasis card",
                    "a designed card on the grid carries the key word",
                )
                if key:
                    graphics.append(
                        _g(
                            "mesc_headline",
                            gdur,
                            {"headline": key.upper(), "y": 700, "size": 190},
                            sfx="impact",
                        )
                    )
        if visual.kind == "speaker":
            speaker_time += dur
        transition: Transition = "cut"
        t_len = 0.0
        if i > 0 and i % 2 == 1:
            transition = cycle[(i // 2) % len(cycle)]
            t_len = {"cut": 0.0, "flash": 0.14, "zoom": 0.22, "pixel": 0.2}.get(transition, 0.16)
        shots.append(
            Shot(
                id=f"s{i:02d}",
                start_s=round(start, 3),
                end_s=round(end, 3),
                visual=visual,
                camera=camera,
                transition_in=transition,
                transition_s=min(t_len, dur * 0.4),
                graphics=graphics,
                sfx=sfx,
                intent=intent,
                reason=reason,
            )  # fmt: skip
        )
        _ = raw_text
    if inp.retailer is None:
        avoided.append("no retailer logo: none was spoken")
    return DirectorPlan(
        source="rules", duration_s=inp.duration_s, shots=shots, music_mood="driving", music_query="driving hype",
        avoid=avoided, notes=[f"{len(shots)} shots, speaker share {speaker_time / inp.duration_s:.0%}"],
    )  # fmt: skip


def known_products(text: str) -> list[str]:
    return [n for n, _, _ in find_product(text) if n in PRODUCT_IMAGES]
