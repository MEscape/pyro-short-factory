"""Central orchestrator: a graph of jobs with dependencies, parallel execution of independent jobs,
retries with backoff, cancellation, persisted state and recovery.

A job returns a JSON-serialisable result (usually file paths). State lives in a JSON file next to the
work, written after every change. When a run is repeated (after a crash, a cancel or an edit), jobs
that finished and whose `verify` still holds are skipped, interrupted ones run again, and jobs that
depend on a failed job are marked `blocked` instead of running on broken input.
"""

import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PENDING, RUNNING, DONE, FAILED, BLOCKED, CANCELLED = (
    "pending", "running", "done", "failed", "blocked", "cancelled",
)  # fmt: skip


class Cancelled(Exception):  # noqa: N818 - a signal, not an error
    """Raised inside a job (or by the runner) when the run was cancelled."""


@dataclass
class Job:
    id: str
    fn: Callable[["JobContext"], Any]
    deps: tuple[str, ...] = ()
    retries: int = 1  # extra attempts after the first
    backoff_s: float = 0.5
    verify: Callable[[Any], bool] | None = None  # is a stored result still valid (files exist)?
    label: str = ""


@dataclass
class JobContext:
    job: Job
    results: dict[str, Any]  # results of finished jobs, by id
    cancel: threading.Event
    attempt: int = 1
    log: Callable[[str], None] = print

    def check_cancelled(self) -> None:
        if self.cancel.is_set():
            raise Cancelled(self.job.id)


@dataclass
class JobState:
    status: str = PENDING
    attempts: int = 0
    error: str = ""
    result: Any = None
    started: float = 0.0
    seconds: float = 0.0


@dataclass
class RunReport:
    states: dict[str, JobState] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(s.status == DONE for s in self.states.values())

    def of(self, status: str) -> list[str]:
        return [k for k, s in self.states.items() if s.status == status]

    def result(self, job_id: str) -> Any:
        return self.states[job_id].result


class Orchestrator:
    def __init__(
        self,
        state_file: Path | None = None,
        *,
        max_workers: int = 4,
        log: Callable[[str], None] = print,
    ) -> None:
        self.state_file, self.max_workers, self.log = state_file, max_workers, log
        self.cancel_event = threading.Event()
        self._lock = threading.Lock()

    def cancel(self) -> None:
        self.cancel_event.set()

    def _load(self) -> dict[str, JobState]:
        if self.state_file is None or not self.state_file.exists():
            return {}
        raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        return {k: JobState(**v) for k, v in raw.items()}

    def _save(self, states: dict[str, JobState]) -> None:
        if self.state_file is None:
            return
        with self._lock:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({k: vars(v) for k, v in states.items()}, default=str, indent=1),
                encoding="utf-8",
            )
            tmp.replace(self.state_file)

    @staticmethod
    def _check_graph(jobs: list[Job]) -> None:
        ids = {j.id for j in jobs}
        if len(ids) != len(jobs):
            raise ValueError("job ids must be unique")
        for j in jobs:
            missing = set(j.deps) - ids
            if missing:
                raise ValueError(f"{j.id} depends on unknown jobs {sorted(missing)}")
        seen: set[str] = set()
        by_id = {j.id: j for j in jobs}

        def visit(i: str, path: tuple[str, ...]) -> None:
            if i in path:
                raise ValueError(f"dependency cycle: {' -> '.join((*path, i))}")
            if i in seen:
                return
            for d in by_id[i].deps:
                visit(d, (*path, i))
            seen.add(i)

        for j in jobs:
            visit(j.id, ())

    def run(self, jobs: list[Job]) -> RunReport:
        self._check_graph(jobs)
        by_id = {j.id: j for j in jobs}
        old = self._load()
        states: dict[str, JobState] = {}
        for j in jobs:
            prev = old.get(j.id)
            reuse = (
                prev is not None
                and prev.status == DONE
                and (j.verify is None or j.verify(prev.result))
            )
            states[j.id] = prev if reuse and prev is not None else JobState()
        results = {k: s.result for k, s in states.items() if s.status == DONE}
        self._save(states)
        running: dict[Future[Any], str] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            while True:
                for j in jobs:
                    st = states[j.id]
                    if st.status != PENDING:
                        continue
                    dep_states = [states[d].status for d in j.deps]
                    if any(s in {FAILED, BLOCKED, CANCELLED} for s in dep_states):
                        st.status, st.error = BLOCKED, "a job it depends on did not finish"
                        self._save(states)
                    elif all(s == DONE for s in dep_states):
                        if self.cancel_event.is_set():
                            st.status = CANCELLED
                            continue
                        st.status, st.started = RUNNING, time.monotonic()
                        self._save(states)
                        running[pool.submit(self._execute, j, results, states)] = j.id
                if not running:
                    if (
                        any(s.status == PENDING for s in states.values())
                        and not self.cancel_event.is_set()
                    ):
                        continue
                    break
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for f in finished:
                    jid = running.pop(f)
                    st = states[jid]
                    try:
                        results[jid] = st.result = f.result()
                        st.status = DONE
                    except Cancelled:
                        st.status = CANCELLED
                    except Exception as error:  # noqa: BLE001 - recorded, dependents are blocked
                        st.status, st.error = FAILED, f"{type(error).__name__}: {str(error)[:300]}"
                    st.seconds = round(time.monotonic() - st.started, 2)
                    self._save(states)
                    self.log(
                        f"job {jid}: {st.status} ({st.seconds}s){' ' + st.error if st.error else ''}"
                    )
        for j in jobs:
            if states[j.id].status in {PENDING, RUNNING}:
                states[j.id].status = CANCELLED
        self._save(states)
        del by_id
        return RunReport(states)

    def _execute(self, job: Job, results: dict[str, Any], states: dict[str, JobState]) -> Any:
        last: Exception | None = None
        for attempt in range(1, job.retries + 2):
            states[job.id].attempts = attempt
            ctx = JobContext(job, dict(results), self.cancel_event, attempt, self.log)
            try:
                ctx.check_cancelled()
                return job.fn(ctx)
            except Cancelled:
                raise
            except Exception as error:  # noqa: BLE001
                last = error
                if attempt <= job.retries:
                    time.sleep(job.backoff_s * attempt)
        assert last is not None
        raise last
