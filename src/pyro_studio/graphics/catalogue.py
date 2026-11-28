"""The graphics catalogue: every graphic type of the brief, mapped to a skin with its parameters.

Each entry names the skin that draws it, the parameters a person or an agent may change (with a
description), and an example whose texts are marked as sample data. `to_cue` turns an entry plus
overrides into a cue of the overlay; `save_preset` and `duplicate` keep adjusted variants for reuse
across projects. Previews are rendered by `scripts_dev/catalogue_preview.py` (HyperFrames snapshots).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from pyro_studio.graphics.overlay import SkinCue, known_skins

PRESET_FILE = Path(__file__).resolve().parents[3] / "library" / "graphics_presets.json"


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    category: str
    skin: str
    stage: str  # full | side | band | o (where the skin draws)
    example: dict  # P.content for top-level skins, P.content.scene for sc_* parts
    params: dict[str, str] = field(default_factory=dict)
    duration_s: float = 2.0

    @property
    def is_scene(self) -> bool:
        return self.skin.startswith("sc_")


def _e(id_, name, category, skin, stage, example, params=None, duration=2.2) -> Entry:  # type: ignore[no-untyped-def]
    return Entry(id_, name, category, skin, stage, example, params or {}, duration)


ENTRIES: tuple[Entry, ...] = (
    _e(
        "price_tag",
        "Price tag",
        "price",
        "price_swing",
        "full",
        {"price": "9,99 €", "headline": "BEISPIEL"},
        {"price": "price as spoken", "headline": "product name"},
    ),
    _e(
        "price_comparison",
        "Price comparison",
        "price",
        "sc_versus",
        "full",
        {
            "title": "PREISVERGLEICH",
            "left": {"name": "A", "price": "9,99 €"},
            "right": {"name": "B", "price": "14,99 €"},
            "rows": [{"label": "Preis", "left": "9,99 €", "right": "14,99 €", "win": "left"}],
        },
        {
            "left": "{name, sub, price}",
            "right": "{name, sub, price}",
            "rows": "[{label, left, right, win}]",
        },
        3.0,
    ),
    _e(
        "product_vs_product",
        "Product versus product",
        "compare",
        "sc_versus",
        "full",
        {
            "title": "VERSUS",
            "left": {"name": "A"},
            "right": {"name": "B"},
            "rows": [{"label": "Schuss", "left": "25", "right": "49", "win": "right"}],
        },
        {"rows": "[{label, left, right, win}]"},
        3.0,
    ),
    _e(
        "price_ladder",
        "Products by price",
        "price",
        "sc_price_ladder",
        "side",
        {
            "title": "PREIS",
            "rungs": [
                {"name": "A", "price": "4,99 €"},
                {"name": "B", "price": "8,99 €", "current": True},
                {"name": "C", "price": "16,99 €"},
            ],
        },
        {"rungs": "[{name, price, current}]"},
        3.0,
    ),
    _e(
        "statistic",
        "Statistic",
        "numbers",
        "sc_stat",
        "side",
        {"label": "BEISPIEL", "value": 87, "unit": "%"},
        {
            "label": "what is measured",
            "value": "number",
            "unit": "unit",
            "compare": "[{label, value}]",
        },
    ),
    _e(
        "bar_chart",
        "Bar chart",
        "numbers",
        "sc_bars",
        "side",
        {
            "title": "BEISPIEL",
            "unit": "€",
            "bars": [
                {"label": "A", "value": 5},
                {"label": "B", "value": 9, "current": True},
                {"label": "C", "value": 17},
            ],
        },
        {"bars": "[{label, value, current}]"},
        3.0,
    ),
    _e(
        "donut",
        "Share of a whole",
        "numbers",
        "sc_donut",
        "side",
        {
            "title": "BEISPIEL",
            "slices": [{"label": "A", "value": 60, "current": True}, {"label": "B", "value": 40}],
        },
        {"slices": "[{label, value, current}]"},
        3.0,
    ),
    _e(
        "line_chart",
        "Series over time",
        "numbers",
        "sc_line_chart",
        "side",
        {
            "title": "BEISPIEL",
            "unit": "€",
            "points": [
                {"label": "2023", "value": 8},
                {"label": "2024", "value": 11},
                {"label": "2025", "value": 14},
            ],
        },
        {"points": "[{label, value}]"},
        3.0,
    ),
    _e(
        "shot_count",
        "Shot count",
        "numbers",
        "mesc_number",
        "full",
        {"value": 25, "label": "SCHUSS", "unit": ""},
        {"value": "number", "label": "unit word"},
    ),
    _e(
        "caliber",
        "Caliber",
        "numbers",
        "mesc_number",
        "full",
        {"value": 30, "label": "MM KALIBER", "unit": ""},
        {"value": "mm", "label": "caption"},
    ),
    _e(
        "duration",
        "Effect duration",
        "numbers",
        "sc_stopwatch",
        "side",
        {"seconds": 45, "label": "BEISPIEL"},
        {"seconds": "duration", "label": "caption", "compare": "{label, seconds}"},
        3.0,
    ),
    _e(
        "effect_description",
        "Effect description",
        "info",
        "sc_spec_card",
        "side",
        {"title": "BEISPIEL", "eyebrow": "EFFEKT", "rows": [["Farbe", "rot"], ["Höhe", "40 m"]]},
        {"title": "name", "rows": "[[label, value]]"},
        3.0,
    ),
    _e(
        "info_card",
        "Info card",
        "info",
        "sc_spec_card",
        "side",
        {"title": "BEISPIEL", "chip": "INFO", "rows": [["Punkt 1", "Wert"], ["Punkt 2", "Wert"]]},
        {"rows": "[[label, value]]"},
        3.0,
    ),
    _e(
        "rank_card",
        "Ranking position",
        "ranking",
        "sc_rank",
        "side",
        {"index": 2, "total": 3, "name": "BEISPIEL", "label": "Platz"},
        {"index": "1-based", "total": "n", "name": "title"},
        2.5,
    ),
    _e(
        "top_list",
        "Top list / winners",
        "ranking",
        "sc_leaderboard",
        "full",
        {
            "title": "TOP",
            "categories": [
                {"label": "Preis", "winner": "A", "value": "4,99 €"},
                {"label": "Lautstärke", "winner": "B", "value": "laut"},
            ],
        },
        {"categories": "[{label, winner, value}]"},
        3.5,
    ),
    _e(
        "arrow",
        "Arrow",
        "callout",
        "mesc_arrow",
        "full",
        {"x": 760, "y": 800, "angle": 140, "len": 330},
        {
            "x": "tip x",
            "y": "tip y",
            "angle": "0 right, 90 down",
            "len": "length",
            "color": "css colour",
        },
    ),
    _e(
        "circle",
        "Red circle",
        "callout",
        "mesc_circle",
        "full",
        {"x": 540, "y": 900, "r": 190},
        {"x": "centre x", "y": "centre y", "r": "radius"},
    ),
    _e(
        "marker",
        "Marker swipe on a phrase",
        "callout",
        "sc_marker_swipe",
        "band",
        {"text": "Dieser Satz ist wichtig", "mark": "wichtig"},
        {"text": "spoken sentence", "mark": "phrase inside it"},
    ),
    _e(
        "stamp",
        "Stamp",
        "callout",
        "sc_stamp",
        "side",
        {"text": "BEISPIEL", "sub": ""},
        {"text": "short rule", "sub": "line below"},
    ),
    _e(
        "progress_bar",
        "Progress bar",
        "progress",
        "sc_loading_bar",
        "band",
        {"label": "BEISPIEL", "values": [30, 70, 100], "done": "fertig"},
        {"label": "what loads", "values": "[percent]"},
        3.0,
    ),
    _e(
        "step_counter",
        "Step counter",
        "progress",
        "sc_step_counter",
        "band",
        {"index": 2, "total": 5, "label": "Schritt"},
        {"index": "current", "total": "n"},
        2.5,
    ),
    _e(
        "timeline",
        "Timeline",
        "timeline",
        "timeline_ribbon",
        "full",
        {"rows": [["08.12.", "Start"], ["24.12.", "Mitte"], ["31.12.", "Silvester"]]},
        {"rows": "[[date, label]]"},
        3.0,
    ),
    _e(
        "step_tracker",
        "Step tracker",
        "timeline",
        "sc_step_tracker",
        "band",
        {"steps": ["Kaufen", "Aufbauen", "Zünden"], "current": 2},
        {"steps": "[label]", "current": "1-based"},
        3.0,
    ),
    _e(
        "flowchart",
        "Flowchart",
        "diagram",
        "sc_flowchart",
        "full",
        {
            "title": "ABLAUF",
            "steps": ["Schritt 1", "Schritt 2"],
            "question": "Bedingung?",
            "branches": [{"label": "Ja", "text": "A"}, {"label": "Nein", "text": "B"}],
        },
        {"steps": "[text]", "question": "text", "branches": "[{label, text}]"},
        4.0,
    ),
    _e(
        "venn",
        "Venn diagram",
        "diagram",
        "sc_venn",
        "side",
        {"sets": [{"label": "A"}, {"label": "B"}], "overlap": "BEIDES"},
        {"sets": "[{label}]", "overlap": "text"},
        3.0,
    ),
    _e(
        "chapter_title",
        "Chapter title",
        "section",
        "sc_title",
        "full",
        {"title": "KAPITEL", "sub": "Beispiel"},
        {"title": "text", "sub": "line below"},
        2.5,
    ),
    _e(
        "stack_headline",
        "Stack headline",
        "section",
        "sc_stack_headline",
        "full",
        {"text": "GROSSE ÜBERSCHRIFT", "accent": "GROSSE"},
        {"text": "headline", "accent": "word"},
        2.5,
    ),
    _e(
        "headline",
        "MESC headline",
        "section",
        "mesc_headline",
        "full",
        {"headline": "LAUT", "y": 700, "size": 220},
        {"headline": "text", "highlight": "[words]", "y": "top px"},
    ),
    _e(
        "swipe_transition",
        "Swipe transition",
        "section",
        "sc_trans_swipe",
        "o",
        {},
        {"direction": "left|right"},
        1.0,
    ),
    _e("radial_transition", "Radial transition", "section", "sc_trans_radial", "o", {}, {}, 1.2),
    _e(
        "end_screen",
        "End screen",
        "end",
        "sc_end_screen",
        "full",
        {"cards": ["Video 1", "Video 2"], "title": "DANKE", "subscribe": "ABONNIEREN"},
        {"cards": "[label]", "title": "text", "subscribe": "label"},
        3.0,
    ),
    _e(
        "subscribe",
        "Subscribe call to action",
        "end",
        "sc_subscribe_cta",
        "band",
        {"label": "ABONNIEREN", "channel": "MESC"},
        {"label": "text", "channel": "name"},
        3.0,
    ),
    _e(
        "logo_card",
        "Retailer logo card",
        "brand",
        "mesc_logo",
        "full",
        {"x": 540, "y": 760, "size": 560},
        {"x": "centre x", "y": "centre y", "size": "card width", "bg": "css colour"},
    ),
    _e(
        "emphasis_flash",
        "Emphasis flash",
        "emphasis",
        "mesc_flash",
        "o",
        {},
        {"color": "css colour"},
        0.5,
    ),
    _e("shockwave", "Shockwave", "emphasis", "sc_fx_shockwave", "o", {}, {}, 1.2),
    _e("glint", "Light glint", "emphasis", "sc_fx_glint", "o", {}, {}, 1.2),
    _e(
        "firework",
        "Firework burst",
        "particles",
        "sc_fx_firework",
        "o",
        {},
        {"shells": "1..6", "style": "peony|willow|crackle"},
        2.5,
    ),
    _e(
        "sparks",
        "Sparks",
        "particles",
        "sc_fx_sparks",
        "o",
        {},
        {"mode": "burst|fountain", "amount": "0..1"},
        2.0,
    ),
    _e("speed_lines", "Speed lines", "particles", "sc_fx_speed_lines", "o", {}, {}, 1.5),
)
BY_ID = {e.id: e for e in ENTRIES}
CATEGORIES = tuple(dict.fromkeys(e.category for e in ENTRIES))


def to_cue(
    entry: Entry | str,
    start_s: float,
    duration_s: float | None = None,
    overrides: dict | None = None,
    cue_id: str | None = None,
) -> SkinCue:
    """A cue of the overlay for `entry` with the example parameters, changed by `overrides`."""
    e = BY_ID[entry] if isinstance(entry, str) else entry
    data = {**e.example, **(overrides or {})}
    return SkinCue(
        cue_id or f"{e.id}_{start_s:.2f}", e.skin, start_s, duration_s or e.duration_s,
        content={} if e.is_scene else data, scene=data if e.is_scene else {}, stage=e.stage,
    )  # fmt: skip


def check() -> list[str]:
    """Problems of the catalogue itself: unknown skins, duplicate ids."""
    problems = [f"{e.id}: unknown skin {e.skin}" for e in ENTRIES if e.skin not in known_skins()]
    problems += [
        f"duplicate id {i}"
        for i in {e.id for e in ENTRIES if sum(x.id == e.id for x in ENTRIES) > 1}
    ]
    return problems


def load_presets(path: Path = PRESET_FILE) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_preset(entry_id: str, name: str, params: dict, path: Path = PRESET_FILE) -> str:
    """Store adjusted parameters of an entry under `name`; usable in every project."""
    if entry_id not in BY_ID:
        raise KeyError(entry_id)
    presets = load_presets(path)
    key = f"{entry_id}/{name}"
    presets[key] = {"entry": entry_id, "params": params}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(presets, ensure_ascii=False, indent=1), encoding="utf-8")
    return key


def duplicate(
    key: str, new_name: str, changes: dict | None = None, path: Path = PRESET_FILE
) -> str:
    presets = load_presets(path)
    base = presets[key]
    return save_preset(base["entry"], new_name, {**base["params"], **(changes or {})}, path)
