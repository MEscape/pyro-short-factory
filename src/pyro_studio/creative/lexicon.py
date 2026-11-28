"""Spelling of brand and product names on screen.

Speech-to-text hears names, it does not know them. Each entry below was checked against shop
pages (source noted), and only the display text is corrected; the transcript stays as heard.
"""

import re

# display spelling -> spellings the recogniser produced; source: manufacturer and shop pages
BRANDS: dict[str, tuple[str, ...]] = {
    "Gaoo": ("gau", "gao", "gaoo", "gaou", "gaul"),  # Gaoo Feuerwerk, shop.roeder-feuerwerk.de
}

_LOOKUP = {alias: brand for brand, aliases in BRANDS.items() for alias in aliases}
_WORD = re.compile(r"[\wäöüß]+", re.IGNORECASE)


def display_spelling(word: str) -> str:
    """`word` as it should appear on screen: known brand aliases replaced, punctuation kept."""
    match = _WORD.search(word)
    if match is None:
        return word
    brand = _LOOKUP.get(match.group(0).lower())
    return word if brand is None else word[: match.start()] + brand + word[match.end() :]
