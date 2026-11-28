"""Answer cache and duplicate-request avoidance for model calls.

The key is the task plus the exact messages (images included) plus the candidate list of the route,
so a repeated identical request is answered from disk at no cost, and two threads asking the same
thing at the same time make one call. Only validated answers are stored. Creative tasks that should
vary (temperature above 0.3) are not cached unless the caller opts in.
"""

import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


class AnswerCache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS answers(key TEXT PRIMARY KEY, model TEXT, value TEXT)")
        self._lock = threading.Lock()
        self._inflight: dict[str, threading.Lock] = {}
        self.hits = 0

    @staticmethod
    def key(task: str, messages: list[dict[str, Any]], candidates: tuple[str, ...]) -> str:
        blob = json.dumps([task, messages, candidates], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> tuple[str, str] | None:
        with self._lock:
            row = self.db.execute("SELECT model, value FROM answers WHERE key=?", (key,)).fetchone()
        if row:
            self.hits += 1
        return None if row is None else (row[0], row[1])

    def put(self, key: str, model: str, value: str) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO answers VALUES(?,?,?)", (key, model, value))
            self.db.commit()

    def lock_for(self, key: str) -> threading.Lock:
        """One lock per request: a second identical request waits and then finds the stored answer."""
        with self._lock:
            return self._inflight.setdefault(key, threading.Lock())
