import pytest

from pyro_studio.creative.lexicon import find_product
from pyro_studio.creative.offer_planner import OfferInputs, has_offer_list, plan_offer_list
from pyro_studio.creative.plan import AssetRef
from tests.test_planner import make_script_project

ALDI = [
    "Ab dem 3. Dezember gibt es bei Aldi Süd endlich wieder Jugendfeuerwerk zu kaufen.",
    "Auf Platz 3 das Pyro Superstars für 8,99 Euro.",
    "Auf Platz 2 die Pyrokiste für 4,99 Euro.",
    "Und mein persönliches Highlight die dicken Brummer für gerade mal 1,99 Euro.",
    "Aber jetzt seid ihr dran. Welchen Artikel würdet ihr euch holen?",
]


def _inputs(*names: str, retailer: str | None = "Aldi Süd") -> OfferInputs:
    return OfferInputs(
        AssetRef(path="bg.png"),
        {n: AssetRef(path="p.png", credit_text="Bild: Shop") for n in names},
        retailer,
    )


def cue(plan, cue_id):
    return next(c for c in plan.scene.cues if c.id == cue_id)


def test_products_are_found_by_name_in_speaking_order() -> None:
    names = [
        n
        for n, _, _ in find_product(
            "auf platz 2 die pyrokiste und das pyro superstars und dicken brummer"
        )
    ]
    assert names == ["Pyro Kiste", "Pyro-Superstars", "Dicke Brummer XXL"]


def test_offer_list_is_detected_only_with_two_products() -> None:
    assert has_offer_list(make_script_project(ALDI))
    assert not has_offer_list(make_script_project(["Die Pyrokiste kostet 4,99 Euro."]))


def test_offer_plan_has_date_items_ranks_prices_and_question() -> None:
    p = make_script_project(ALDI)
    plan = plan_offer_list(p, _inputs("Pyro-Superstars", "Pyro Kiste", "Dicke Brummer XXL"))
    date = cue(plan, "date")
    assert (date.params["month"], date.params["day"]) == ("Dezember", "3")
    assert [cue(plan, f"name{i}").params["text"] for i in range(3)] == [
        "Pyro-Superstars", "Pyro Kiste", "Dicke Brummer XXL",
    ]  # fmt: skip
    assert [cue(plan, f"price{i}").params["text"] for i in range(3)] == [
        "8,99 €",
        "4,99 €",
        "1,99 €",
    ]
    assert cue(plan, "rank0").params["text"] == "#3"
    assert cue(plan, "rank1").params["text"] == "#2"
    assert not [c for c in plan.scene.cues if c.id == "rank2"]  # "mein Highlight" is not a rank
    assert cue(plan, "retailer").params["text"] == "Aldi Süd"
    assert cue(plan, "question").component == "pictogram"
    assert date.end_s <= cue(plan, "name0").start_s
    starts = [cue(plan, f"name{i}").start_s for i in range(3)]
    assert starts == sorted(starts)
    assert cue(plan, "product0").component == "product"
    assert plan.notes == ()


def test_product_without_a_verified_image_gets_a_text_card_and_a_note() -> None:
    plan = plan_offer_list(make_script_project(ALDI), _inputs("Pyro-Superstars"))
    assert cue(plan, "product1").component == "spec_line"
    assert cue(plan, "product1").params["text"] == "Pyro Kiste"
    assert any("no verified image for Pyro Kiste" in n for n in plan.notes)
    assert "item1" not in plan.scene.assets


def test_blocks_do_not_overlap_in_time_and_prices_follow_their_names() -> None:
    plan = plan_offer_list(
        make_script_project(ALDI), _inputs("Pyro-Superstars", "Pyro Kiste", "Dicke Brummer XXL")
    )
    for i in range(2):
        assert cue(plan, f"name{i}").end_s <= cue(plan, f"name{i + 1}").start_s + 0.001
    for i in range(3):
        assert cue(plan, f"price{i}").start_s >= cue(plan, f"name{i}").start_s


def test_speech_without_known_products_is_an_error() -> None:
    with pytest.raises(ValueError, match="no known product"):
        plan_offer_list(make_script_project(["Hallo zusammen."]), _inputs())


def test_tall_product_images_get_a_narrower_card(tmp_path) -> None:
    from PIL import Image

    from pyro_studio.creative.offer_planner import _fit_width

    wide, tall = tmp_path / "w.png", tmp_path / "t.png"
    Image.new("RGB", (900, 300)).save(wide)
    Image.new("RGB", (500, 520)).save(tall)
    assert _fit_width(str(wide)) == 940
    assert _fit_width(str(tall)) < 640
    assert _fit_width(str(tmp_path / "missing.png")) == 940
