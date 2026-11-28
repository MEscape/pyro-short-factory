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
    "Gaoo Hammer": (
        "gau hammer",
        "gao hammer",
        "gaoo hammer",
        "hammershot",
        "hammer shot",
        "hammer",
    ),
}

# Verified product photos: name -> (image URL, product page, whom to credit).
# Hammer: shop.roeder-feuerwerk.de. ALDI SUED range: discounto.de listing of the WECO items.
_DISCOUNTO = "https://www.discounto.de/Aktuelle-Angebote/WECO/Angebot-Gruppe:Feuerwerk/"
_DISCOUNTO_IMG = "https://src.discounto.de/pics/Angebote/2026/11/24/"
PRODUCT_IMAGES: dict[str, tuple[str, str, str]] = {
    "Pyro-Superstars": (
        _DISCOUNTO_IMG + "99fa623a1a9986158a76dec62a8e0af8/WECO-Pyro-Superstars_detail.webp",
        _DISCOUNTO, "discounto.de (WECO)"),
    "Pyro Kiste": (
        _DISCOUNTO_IMG + "b53569846f21d4b385cf31dc1fb33119/WECO-Pyro-Kiste_detail.webp",
        _DISCOUNTO, "discounto.de (WECO)"),
    "Dicke Brummer XXL": (
        _DISCOUNTO_IMG + "67bd04a59a783564c1ae7982c1c3c40d/WECO-Dicke-Brummer-XXL_detail.webp",
        _DISCOUNTO, "discounto.de (WECO)"),
    "Gaoo Hammer": (
        "https://shop.roeder-feuerwerk.de/media/de/cd/7e/1792748197/hammer-single-shots-salut-bombenrohr_1.jpg",
        "https://shop.roeder-feuerwerk.de/bombenrohre-hammer-single-shots-feuerwerkskoerper-2390.html",
        "Roeder Feuerwerk"),
}  # fmt: skip

# retailers are shown as a text chip only, never as a logo
RETAILERS: dict[str, tuple[str, ...]] = {
    "Aldi Süd": ("aldi süd", "aldi sued"),
    "Aldi Nord": ("aldi nord",),
    "Lidl": ("lidl",),
    "Kaufland": ("kaufland",),
    "Rewe": ("rewe",),
    "Edeka": ("edeka",),
    "Netto": ("netto",),
}


def find_retailer(normalised_text: str) -> str | None:
    for name, aliases in RETAILERS.items():
        if any(re.search(rf"\b{re.escape(a)}\b", normalised_text) for a in aliases):
            return name
    return None


def find_product(normalised_text: str) -> list[tuple[str, int, int]]:
    """(canonical name, start, end) of every known product mentioned, in order of appearance."""
    hits = []
    for name, aliases in PRODUCTS.items():
        pattern = "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
        match = re.search(rf"\b(?:{pattern})\b", normalised_text)
        if match:
            hits.append((name, match.start(), match.end()))
    return sorted(hits, key=lambda h: h[1])
