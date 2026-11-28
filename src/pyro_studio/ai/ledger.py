"""Usage ledger in SQLite: which task used which model for how many tokens and dollars.

It stores no prompts and no answers, only counts, so it is safe to keep and to share.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, project TEXT NOT NULL, task TEXT NOT NULL,
    model TEXT NOT NULL, tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL, usd REAL NOT NULL,
    latency_ms INTEGER NOT NULL, ok INTEGER NOT NULL, error TEXT
)
"""


@dataclass(frozen=True)
class ModelUsage:
    model: str
    calls: int
    tokens_in: int
    tokens_out: int
    usd: float


class Ledger:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)  # one writer at a time: SQLite serialises
        self._db.execute(SCHEMA)
        self._db.commit()

    def record(
        self,
        *,
        project: str,
        task: str,
        model: str,
        tokens_in: int,
        tokens_out: int,
        usd: float,
        latency_ms: int,
        ok: bool,
        error: str | None = None,
    ) -> None:
        self._db.execute(
            "INSERT INTO calls (at, project, task, model, tokens_in, tokens_out, usd, latency_ms, ok, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(timespec="seconds"),
                project,
                task,
                model,
                tokens_in,
                tokens_out,
                usd,
                latency_ms,
                int(ok),
                (error or "")[:200] or None,
            ),
        )
        self._db.commit()

    def spent(self, project: str) -> float:
        row = self._db.execute(
            "SELECT COALESCE(SUM(usd), 0) FROM calls WHERE project = ?", (project,)
        ).fetchone()
        return float(row[0])

    def by_model(self, project: str) -> list[ModelUsage]:
        rows = self._db.execute(
            "SELECT model, COUNT(*), SUM(tokens_in), SUM(tokens_out), SUM(usd) FROM calls WHERE project = ?"
            " GROUP BY model ORDER BY SUM(usd) DESC",
            (project,),
        ).fetchall()
        return [ModelUsage(m, int(c), int(i), int(o), float(u)) for m, c, i, o, u in rows]

    def close(self) -> None:
        self._db.close()
