"""Product knowledge layer with provenance.

Every fact about a product carries where it came from: `spoken` (said in the recording), `label`
(read from the packaging picture), `external_source` (a web page, with its URL and the quoted
passage), or `ai_interpretation` (a model's guess, never shown on screen without approval). Facts of
different provenance that disagree are surfaced as conflicts; a person resolves them and the choice
sticks (`manual` facts win). Stored in SQLite so it is shared across projects; searchable by name.
"""

import json
import re
import sqlite3
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Provenance = Literal["spoken", "label", "external_source", "ai_interpretation", "manual"]
FIELDS = ("price", "shots", "caliber_mm", "duration_s", "nem_g", "category", "effect", "retailer", "manufacturer", "performance")
TRUST = {"manual": 5, "spoken": 4, "label": 3, "external_source": 2, "ai_interpretation": 1}
DEFAULT_DB = Path(__file__).resolve().parents[2] / "library" / "knowledge.db"

SCHEMA = """CREATE TABLE IF NOT EXISTS facts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
  provenance TEXT NOT NULL, source_url TEXT, quote TEXT, confidence REAL, at TEXT, chosen INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS facts_pf ON facts(product, field);"""


@dataclass(frozen=True)
class Fact:
    id: int
    product: str
    field: str
    value: str
    provenance: str
    source_url: str | None
    quote: str | None
    confidence: float
    at: str
    chosen: bool


class Knowledge:
    def __init__(self, path: Path = DEFAULT_DB) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    @staticmethod
    def _fact(r: sqlite3.Row) -> Fact:
        return Fact(r["id"], r["product"], r["field"], r["value"], r["provenance"], r["source_url"], r["quote"], r["confidence"] or 0.0, r["at"], bool(r["chosen"]))

    def add(self, product: str, field: str, value: str, provenance: Provenance, *, source_url: str | None = None, quote: str | None = None, confidence: float = 0.8) -> Fact:
        if field not in FIELDS:
            raise ValueError(f"unknown field {field!r}; known: {', '.join(FIELDS)}")
        if provenance == "external_source" and not (source_url and quote):
            raise ValueError("an external fact needs the source URL and the quoted passage")
        cur = self.db.execute(
            "INSERT INTO facts(product, field, value, provenance, source_url, quote, confidence, at) VALUES(?,?,?,?,?,?,?,?)",
            (product, field, value, provenance, source_url, quote, confidence, datetime.now(UTC).isoformat(timespec="seconds")),
        )  # fmt: skip
        self.db.commit()
        return self._fact(self.db.execute("SELECT * FROM facts WHERE id=?", (cur.lastrowid,)).fetchone())

    def facts(self, product: str, field: str | None = None) -> list[Fact]:
        sql, args = "SELECT * FROM facts WHERE product=?", [product]
        if field:
            sql, args = sql + " AND field=?", [*args, field]
        return [self._fact(r) for r in self.db.execute(sql + " ORDER BY id", args)]

    def conflicts(self, product: str) -> dict[str, list[Fact]]:
        """Fields where at least two facts disagree and no person has chosen yet."""
        out: dict[str, list[Fact]] = {}
        for field in FIELDS:
            fs = self.facts(product, field)
            if fs and not any(f.chosen for f in fs) and len({f.value.strip().lower() for f in fs}) > 1:
                out[field] = fs
        return out

    def choose(self, fact_id: int) -> None:
        """A person picks the fact to use; it wins over every other fact of that field."""
        row = self.db.execute("SELECT product, field FROM facts WHERE id=?", (fact_id,)).fetchone()
        if row is None:
            raise KeyError(fact_id)
        self.db.execute("UPDATE facts SET chosen=0 WHERE product=? AND field=?", (row["product"], row["field"]))
        self.db.execute("UPDATE facts SET chosen=1 WHERE id=?", (fact_id,))
        self.db.commit()

    def remove(self, fact_id: int) -> None:
        self.db.execute("DELETE FROM facts WHERE id=?", (fact_id,))
        self.db.commit()

    def best(self, product: str, field: str) -> Fact | None:
        """The fact to show: the chosen one, else the most trusted provenance, then the newest."""
        fs = self.facts(product, field)
        chosen = [f for f in fs if f.chosen]
        pool = chosen or fs
        return max(pool, key=lambda f: (TRUST[f.provenance], f.id), default=None)

    def showable(self, product: str, field: str) -> Fact | None:
        """Like `best`, but an AI interpretation is never returned without a person's choice."""
        f = self.best(product, field)
        return None if f is not None and f.provenance == "ai_interpretation" and not f.chosen else f

    def close(self) -> None:
        self.db.close()


SPOKEN_PATTERNS = {
    "price": re.compile(r"(\d+(?:,\d+)?)\s*(?:euro|€)", re.IGNORECASE),
    "shots": re.compile(r"(\d+)\s*(?:schuss|schüsse)", re.IGNORECASE),
    "caliber_mm": re.compile(r"(\d+)\s*(?:mm|millimeter)", re.IGNORECASE),
    "nem_g": re.compile(r"(\d+(?:,\d+)?)\s*(?:g|gramm)\s*nem", re.IGNORECASE),
    "duration_s": re.compile(r"(\d+)\s*sekunden", re.IGNORECASE),
}


def spoken_facts(product: str, sentence: str, kb: Knowledge) -> list[Fact]:
    """Facts a sentence states about `product`, stored with provenance `spoken` and the sentence."""
    return [kb.add(product, f, m.group(1), "spoken", quote=sentence.strip(), confidence=0.95) for f, p in SPOKEN_PATTERNS.items() if (m := p.search(sentence))]


class _Extract(BaseModel):
    facts: list[dict[str, str]] = []


def page_text(url: str, fetch: Callable[[str], bytes] | None = None) -> str:
    def get(u: str) -> bytes:
        import truststore

        truststore.inject_into_ssl()
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 PyroStudio"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read()  # type: ignore[no-any-return]

    html = (fetch or get)(url).decode("utf-8", "replace")
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def research(kb: Knowledge, product: str, url: str, router: object, fetch: Callable[[str], bytes] | None = None) -> list[Fact]:
    """Extract facts about `product` from one web page with a model, keeping only those whose quoted
    passage really appears in the page text (no invented facts), recorded with the URL."""
    text = page_text(url, fetch)[:12000]
    prompt = (
        f"From the page text, extract facts about the product '{product}' only. Fields: {', '.join(FIELDS)}. "
        'Answer JSON: {"facts": [{"field": ..., "value": ..., "quote": exact words copied from the text}]}. '
        "Only facts that are stated; never guess."
    )
    answer = router.complete("extract_metadata", [{"role": "system", "content": prompt}, {"role": "user", "content": text}], _Extract)  # type: ignore[attr-defined]
    stored = []
    flat = text.lower()
    for item in answer.value.facts:
        quote, field, value = item.get("quote", ""), item.get("field", ""), item.get("value", "")
        if field in FIELDS and value and quote and quote.lower() in flat:
            stored.append(kb.add(product, field, value, "external_source", source_url=url, quote=quote, confidence=0.7))
    return stored


def as_json(facts: list[Fact]) -> str:
    return json.dumps([f.__dict__ for f in facts], ensure_ascii=False, indent=1)


class _Label(BaseModel):
    facts: list[dict[str, str]] = []


def read_label(kb: Knowledge, product: str, image: Path, router: object) -> list[Fact]:
    """Facts printed on a packaging picture (shots, caliber, NEM, duration), read by a vision model and
    stored with provenance `label`. Only what is printed; the picture path is the source."""
    from pyro_studio.ai.session import image_part

    prompt = (
        f"Read the printed text of this firework packaging ('{product}'). Fields: {', '.join(FIELDS)}. "
        'Answer JSON {"facts": [{"field": ..., "value": ..., "quote": the printed words}]}. Only what is printed; never guess.'
    )
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": [{"type": "text", "text": "Packaging:"}, image_part(image, width=900)]}]
    answer = router.complete("classify_asset", messages, _Label)  # type: ignore[attr-defined]
    stored = []
    for item in answer.value.facts:
        field, value, quote = item.get("field", ""), item.get("value", ""), item.get("quote", "")
        if field in FIELDS and value and quote:
            stored.append(kb.add(product, field, value, "label", source_url=str(image), quote=quote, confidence=0.7))
    return stored
