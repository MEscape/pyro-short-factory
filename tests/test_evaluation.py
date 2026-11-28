from typing import Any

import pytest

from pyro_studio.quality.evaluation import measure


def saved(
    cues: list[dict[str, Any]], words: list[list[Any]], duration: float = 10.0
) -> dict[str, Any]:
    return {"plan": {"duration_s": duration, "cues": cues}, "words": words}


def cue(cid: str, component: str, start: float, end: float, **params: Any) -> dict[str, Any]:
    return {"id": cid, "component": component, "start_s": start, "end_s": end, "params": params}


WORDS = [
    ["kostet", 1.0, 1.3],
    ["16", 1.4, 1.6],
    ["euro", 1.6, 1.9],
    ["laut", 3.0, 3.3],
    ["25", 4.0, 4.2],
]


def test_every_spoken_number_shown_and_nothing_invented_scores_one() -> None:
    m = measure(
        saved(
            [
                cue("p", "price_tag", 1.0, 3.0, text="16 €"),
                cue("s", "spec_line", 3.9, 6.0, text="25 g"),
            ],
            WORDS,
        )
    )
    assert (m.fact_recall, m.fact_precision) == (1.0, 1.0)


def test_a_missing_and_an_invented_number_lower_recall_and_precision() -> None:
    m = measure(
        saved(
            [
                cue("p", "price_tag", 1.0, 3.0, text="16 €"),
                cue("x", "spec_line", 3.9, 6.0, text="30 mm"),
            ],
            WORDS,
        )
    )
    assert m.fact_recall == 0.5  # 25 was said but never shown
    assert m.fact_precision == 0.5  # 30 is shown but was never said


def test_decimal_numbers_match_with_comma_or_point() -> None:
    m = measure(saved([cue("p", "price_tag", 1.0, 3.0, text="8,99 €")], [["8.99", 1.0, 1.4]]))
    assert m.fact_recall == 1.0


def test_caption_coverage_counts_words_inside_caption_windows() -> None:
    m = measure(saved([cue("c", "caption", 0.9, 2.0, words=["x"])], WORDS))
    assert m.caption_coverage == pytest.approx(3 / 5)


def test_pacing_metrics() -> None:
    cues = [
        cue("a", "kicker", 0.0, 2.0, text="x"),
        cue("b", "badge", 2.0, 4.0, text="F2"),
        cue("c", "caption", 2.5, 3.0, words=["x"]),
    ]
    m = measure(saved(cues, [], duration=10.0))
    assert m.graphics_per_second == 0.2
    assert m.longest_still_s == 7.5  # from the last start at 2.5 s to the end
    assert (m.graphics, m.captions) == (2, 1)


def test_cost_per_minute() -> None:
    m = measure(saved([cue("a", "kicker", 0, 1, text="x")], [], duration=30.0), usd=0.05)
    assert m.usd_per_minute == 0.1


def test_nothing_to_check_is_not_penalised() -> None:
    m = measure(saved([cue("a", "kicker", 0, 1, text="x")], []))
    assert (m.fact_recall, m.fact_precision, m.caption_coverage) == (1.0, 1.0, 1.0)


def test_a_plan_saved_without_words_reports_unknown_not_zero() -> None:
    m = measure(
        {"plan": {"duration_s": 10.0, "cues": [cue("p", "price_tag", 1.0, 3.0, text="16 €")]}}
    )
    assert (m.fact_recall, m.fact_precision, m.caption_coverage) == (None, None, None)
