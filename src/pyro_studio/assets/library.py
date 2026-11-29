"""Shared, persistent asset library (SQLite with FTS5) used by every project.

Holds stock footage, memes, logos, product pictures, music and sound effects with their source,
creator and licence. Search is full text over title, tags and description. Duplicates are found
by content hash (exact) and a small perceptual hash (same picture, other size). A tag set by a
person (`manual=1`) is never replaced by recognition or by a later import.
"""

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "library" / "assets"

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
  phash TEXT, title TEXT, tags TEXT, description TEXT, source_url TEXT, creator TEXT, license TEXT,
  license_url TEXT, origin TEXT, credit_text TEXT, duration_s REAL, width INTEGER, height INTEGER,
  has_audio INTEGER DEFAULT 0, manual INTEGER DEFAULT 0, note TEXT, added_at TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS assets_fts USING fts5(id UNINDEXED, title, tags, description);
"""


@dataclass(frozen=True)
class LibAsset:
    id: str
    kind: str  # video | image | audio | logo | music | sfx
    path: str
    sha256: str
    title: str = ""
    tags: tuple[str, ...] = ()
    description: str = ""
    source_url: str | None = None
    creator: str | None = None
    license: str | None = None
    license_url: str | None = None
    origin: str = "third_party"
    credit_text: str | None = None
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    has_audio: bool = False
    manual: bool = False
    note: str = ""
    phash: str | None = None
    extra: dict[str, str] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def perceptual_hash(path: Path) -> str | None:
    """8x8 average hash of an image (64 bits as hex); None when the file is not an image."""
    try:
        with Image.open(path) as im:
            small = im.convert("L").resize((8, 8), Image.Resampling.BILINEAR)
    except OSError:
        return None
    px = list(small.tobytes())
    avg = sum(px) / 64
    return f"{sum(1 << i for i, v in enumerate(px) if v >= avg):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


class Library:
    def __init__(self, root: Path | None = None) -> None:
        root = root or Path(os.environ.get("PYRO_LIBRARY") or DEFAULT_ROOT)
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.files = root / "files"
        self.files.mkdir(exist_ok=True)
        self.db = sqlite3.connect(root / "assets.db", timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    @staticmethod
    def _row(r: sqlite3.Row) -> LibAsset:
        return LibAsset(
            id=r["id"], kind=r["kind"], path=r["path"], sha256=r["sha256"], title=r["title"] or "",
            tags=tuple(t for t in (r["tags"] or "").split(",") if t), description=r["description"] or "",
            source_url=r["source_url"], creator=r["creator"], license=r["license"], license_url=r["license_url"],
            origin=r["origin"] or "third_party", credit_text=r["credit_text"], duration_s=r["duration_s"],
            width=r["width"], height=r["height"], has_audio=bool(r["has_audio"]), manual=bool(r["manual"]),
            note=r["note"] or "", phash=r["phash"],
        )  # fmt: skip

    def get(self, asset_id: str) -> LibAsset | None:
        r = self.db.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
        return self._row(r) if r else None

    def find_duplicate(
        self, sha: str, phash: str | None = None, *, max_distance: int = 3
    ) -> LibAsset | None:
        r = self.db.execute("SELECT * FROM assets WHERE sha256=?", (sha,)).fetchone()
        if r:
            return self._row(r)
        if phash:
            for row in self.db.execute(
                "SELECT * FROM assets WHERE phash IS NOT NULL AND kind IN ('image','logo')"
            ):
                if hamming(row["phash"], phash) <= max_distance:
                    return self._row(row)
        return None

    def add(self, asset: LibAsset) -> LibAsset:
        """Insert; a duplicate (same bytes or same picture) returns the existing asset instead."""
        phash = asset.phash or (
            perceptual_hash(Path(asset.path)) if asset.kind in {"image", "logo"} else None
        )
        dup = self.find_duplicate(asset.sha256, phash)
        if dup is not None:
            return dup
        self.db.execute(
            "INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (asset.id, asset.kind, asset.path, asset.sha256, phash, asset.title, ",".join(asset.tags), asset.description,
             asset.source_url, asset.creator, asset.license, asset.license_url, asset.origin, asset.credit_text,
             asset.duration_s, asset.width, asset.height, int(asset.has_audio), int(asset.manual), asset.note,
             datetime.now(UTC).isoformat(timespec="seconds")),
        )  # fmt: skip
        self.db.execute(
            "INSERT INTO assets_fts VALUES(?,?,?,?)",
            (asset.id, asset.title, " ".join(asset.tags), asset.description),
        )
        self.db.commit()
        return asset

    def _reindex(self, a: LibAsset) -> None:
        self.db.execute("DELETE FROM assets_fts WHERE id=?", (a.id,))
        self.db.execute(
            "INSERT INTO assets_fts VALUES(?,?,?,?)",
            (a.id, a.title, " ".join(a.tags), a.description),
        )

    def set_manual(
        self,
        asset_id: str,
        *,
        tags: list[str] | None = None,
        title: str | None = None,
        note: str | None = None,
    ) -> LibAsset:
        """A person's correction: stored with manual=1 and never overwritten by recognition."""
        a = self.get(asset_id)
        if a is None:
            raise KeyError(asset_id)
        self.db.execute(
            "UPDATE assets SET tags=?, title=?, note=?, manual=1 WHERE id=?",
            (",".join(tags) if tags is not None else ",".join(a.tags), title if title is not None else a.title, note if note is not None else a.note, asset_id),
        )  # fmt: skip
        updated = self.get(asset_id)
        assert updated is not None
        self._reindex(updated)
        self.db.commit()
        return updated

    def recognise(self, asset_id: str, tags: list[str], description: str) -> LibAsset:
        """Apply recognition output; ignored when a person has already corrected the asset."""
        a = self.get(asset_id)
        if a is None:
            raise KeyError(asset_id)
        if a.manual:
            return a
        merged = list(dict.fromkeys([*a.tags, *tags]))
        self.db.execute(
            "UPDATE assets SET tags=?, description=? WHERE id=?",
            (",".join(merged), description or a.description, asset_id),
        )
        updated = self.get(asset_id)
        assert updated is not None
        self._reindex(updated)
        self.db.commit()
        return updated

    def search(self, query: str, kinds: tuple[str, ...] = (), limit: int = 10) -> list[LibAsset]:
        words = [
            w
            for w in "".join(c if c.isalnum() else " " for c in query.lower()).split()
            if len(w) > 1
        ]
        if not words:
            return []
        fts = " OR ".join(f'"{w}"' for w in words)
        sql = "SELECT a.* FROM assets_fts f JOIN assets a ON a.id=f.id WHERE assets_fts MATCH ?"
        args: list[object] = [fts]
        if kinds:
            sql += f" AND a.kind IN ({','.join('?' * len(kinds))})"
            args += list(kinds)
        sql += " ORDER BY rank LIMIT ?"
        args.append(limit)
        return [self._row(r) for r in self.db.execute(sql, args)]

    def all(self, kind: str | None = None) -> list[LibAsset]:
        sql, args = (
            ("SELECT * FROM assets WHERE kind=?", (kind,)) if kind else ("SELECT * FROM assets", ())
        )
        return [self._row(r) for r in self.db.execute(sql, args)]

    def export_catalogue(self, path: Path) -> None:
        """Provenance list for credits and review: every file with source, creator and licence."""
        rows = [{k: v for k, v in a.__dict__.items() if k != "extra"} for a in self.all()]
        path.write_text(
            json.dumps(rows, ensure_ascii=False, indent=1, default=list), encoding="utf-8"
        )
