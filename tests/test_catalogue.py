from pathlib import Path

from pyro_studio.graphics import catalogue


def test_catalogue_covers_the_brief_and_every_skin_exists() -> None:
    assert catalogue.check() == []
    need = {"price_comparison", "product_vs_product", "statistic", "shot_count", "caliber", "duration",
            "effect_description", "top_list", "info_card", "arrow", "circle", "progress_bar", "timeline",
            "flowchart", "chapter_title", "end_screen", "emphasis_flash", "rank_card"}  # fmt: skip
    assert need <= set(catalogue.BY_ID)
    assert {
        "price",
        "numbers",
        "callout",
        "progress",
        "diagram",
        "section",
        "end",
        "emphasis",
    } <= set(catalogue.CATEGORIES)


def test_cue_uses_example_parameters_and_overrides() -> None:
    cue = catalogue.to_cue("statistic", 1.0, overrides={"value": 99})
    assert cue.scene["value"] == 99 and cue.scene["label"] == "BEISPIEL" and cue.skin == "sc_stat"
    arrow = catalogue.to_cue("arrow", 0.0, overrides={"angle": 10})
    assert arrow.content["angle"] == 10 and arrow.scene == {}


def test_presets_are_saved_duplicated_and_reused(tmp_path: Path) -> None:
    file = tmp_path / "presets.json"
    key = catalogue.save_preset("price_tag", "big", {"price": "1 €"}, file)
    dup = catalogue.duplicate(key, "small", {"headline": "X"}, file)
    presets = catalogue.load_presets(file)
    assert (
        presets[dup]["params"] == {"price": "1 €", "headline": "X"}
        and presets[dup]["entry"] == "price_tag"
    )
