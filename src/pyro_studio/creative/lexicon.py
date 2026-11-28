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


# canonical display name -> spoken or recognised spellings; source: discounto.de and kaufda.de
# listings of the ALDI SUED youth fireworks range (WECO), checked 2026-11-28
PRODUCTS: dict[str, tuple[str, ...]] = {
    "Pyro-Superstars": ("pyro superstars", "pyro superstar", "pyrosuperstars"),
    "Pyro Kiste": ("pyro kiste", "pyrokiste", "pyro-kiste"),
    "Dicke Brummer XXL": ("dicke brummer", "dicken brummer", "dicke brrrummer"),
}


def find_product(normalised_text: str) -> list[tuple[str, int, int]]:
    """(canonical name, start, end) of every known product mentioned, in order of appearance."""
    hits = []
    for name, aliases in PRODUCTS.items():
        pattern = "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
        match = re.search(rf"\b(?:{pattern})\b", normalised_text)
        if match:
            hits.append((name, match.start(), match.end()))
    return sorted(hits, key=lambda h: h[1])
