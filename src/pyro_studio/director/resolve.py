"""Resolve a visual of the plan to a file: project asset, shared library, or a fresh legal fetch."""

import time
from collections.abc import Callable
from pathlib import Path

from pyro_studio.assets import stock
from pyro_studio.assets.fetch import openly_licensed
from pyro_studio.assets.library import LibAsset, Library
from pyro_studio.assets.recognise import AssetCheck
from pyro_studio.director.execute import Resolved, Resolver
from pyro_studio.director.plan import Visual

SEARCH_BUDGET_S = 150.0
VIDEO_KINDS = {
    "stock_video": ("video",),
    "product_video": ("video",),
    "meme": ("video", "image"),
    "payoff": ("video",),
}


Checker = Callable[[Path, str], AssetCheck]


class LibraryResolver:
    """Project assets first, then the shared library, then the providers (network)."""

    def __init__(
        self,
        library: Library,
        project_resolver: Resolver,
        *,
        online: bool = True,
        checker: Checker | None = None,
    ) -> None:
        self.lib, self.project, self.online, self.checker = (
            library,
            project_resolver,
            online,
            checker,
        )
        self.used: list[str] = []
        self.log: list[str] = []

    def _resolved(self, a: LibAsset, duration_s: float) -> Resolved:
        kind = "video" if a.kind == "video" else "image"
        start = 0.0
        if kind == "video" and a.duration_s and a.duration_s > duration_s + 0.5:
            start = stock.best_start(Path(a.path), duration_s)
        credit = stock.short_credit(a.credit_text) if a.origin == "third_party" else None
        path = stock.autocrop(Path(a.path)) if kind == "video" else Path(a.path)
        return Resolved(path, kind, credit, a.id, start, open_licence=openly_licensed(a.license))

    def resolve(self, visual: Visual, duration_s: float) -> Resolved | None:
        found = self.project.resolve(visual, duration_s)
        if found is not None:
            return found
        if visual.kind == "logo_card":
            name = visual.label or (visual.query or "").removesuffix(" logo")
            hits = self.lib.search(f"{name} logo", kinds=("logo",), limit=1)
            asset = hits[0] if hits else (stock.fetch_logo(name, self.lib) if self.online else None)
            return self._resolved(asset, duration_s) if asset else None
        kinds = VIDEO_KINDS.get(visual.kind)
        if kinds is None or not visual.query:
            return None
        asset = self._from_library(visual.query, kinds)
        skip: set[str] = set()
        words = visual.query.split()
        deadline = time.monotonic() + SEARCH_BUDGET_S  # a visual that cannot be found fast falls back to a card
        for query in dict.fromkeys([visual.query, " ".join(words[:2]), words[0]]):
            for _ in range(5 if asset is None and self.online else 0):
                if time.monotonic() > deadline:
                    break
                fetched = stock.fetch_video(query, self.lib, skip=skip, allow_standard=visual.kind in {"meme", "product_video"})
                if fetched is None:
                    break
                skip.add(fetched.source_url or "")
                if self._verified(fetched, visual.query) and fetched.id not in self.used:
                    asset = fetched
                    break
            if asset is not None:
                break
        if asset is None:  # every clip of this query is used up: reuse one, never a rejected one
            again = [
                h
                for h in self.lib.search(visual.query, kinds=kinds, limit=8)
                if "rejected" not in h.tags
            ]
            asset = again[len(self.used) % len(again)] if again else None
        if asset is None:
            return None
        self.used.append(asset.id)
        return self._resolved(asset, duration_s)

    def _from_library(self, query: str, kinds: tuple[str, ...]) -> LibAsset | None:
        for h in self.lib.search(query, kinds=kinds, limit=8):
            if h.id not in self.used and "rejected" not in h.tags and self._verified(h, query):
                return h
        return None

    def _verified(self, a: LibAsset, query: str) -> bool:
        """Vision check once per asset (stored as tag `checked` or `rejected`); True if usable."""
        if self.checker is None or a.manual:
            return "rejected" not in a.tags
        if "rejected" in a.tags:
            return False
        try:
            green = stock.green_fraction(Path(a.path))  # also for clips checked before this rule existed
        except Exception:  # noqa: BLE001 - unreadable file: rejected below with the same reason
            green = 0.0
        if green > 0.35:
            self.lib.recognise(a.id, ["rejected", "greenscreen"], "a chroma-key clip is not B-roll")
            self.log.append(f"rejected {a.title}: green screen")
            return False
        if "checked" in a.tags:
            return True
        try:
            verdict = self.checker(Path(a.path), query)
        except Exception as error:  # noqa: BLE001 - an unreadable clip or a model outage must not stop the Short
            self.lib.recognise(a.id, ["rejected"], f"could not be checked: {type(error).__name__}")
            self.log.append(f"rejected {a.title}: could not be checked ({type(error).__name__})")
            return False
        if verdict.usable:
            self.lib.recognise(
                a.id, ["checked", *verdict.tags, verdict.subject], verdict.description
            )
            return True
        self.lib.recognise(a.id, ["rejected"], f"rejected for '{query}': {verdict.description}")
        self.log.append(
            f"rejected {a.title} for {query!r}: text={verdict.has_text_overlay} matches={verdict.matches} q={verdict.quality}"
        )
        return False
