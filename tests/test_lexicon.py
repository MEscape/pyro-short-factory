import pytest

from pyro_studio.creative.lexicon import display_spelling


@pytest.mark.parametrize(
    ("heard", "shown"),
    [
        ("GAU", "Gaoo"),
        ("gao", "Gaoo"),
        ("GAU,", "Gaoo,"),
        ("Hammer", "Hammer"),
        ("Gauner", "Gauner"),
        ("16", "16"),
    ],
)
def test_brand_aliases_are_corrected_and_other_words_untouched(heard: str, shown: str) -> None:
    assert display_spelling(heard) == shown
