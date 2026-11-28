import threading
import time
from pathlib import Path

import pytest

from pyro_studio.orchestrator import Job, JobContext, Orchestrator


def test_dependencies_results_and_parallelism(tmp_path: Path) -> None:
    started: list[float] = []

    def slow(name: str):  # type: ignore[no-untyped-def]
        def fn(ctx: JobContext) -> str:
            started.append(time.monotonic())
            time.sleep(0.3)
            return name

        return fn

    jobs = [
        Job("a", slow("A")),
        Job("b", slow("B")),
        Job("c", lambda ctx: ctx.results["a"] + ctx.results["b"], deps=("a", "b")),
    ]
    t0 = time.monotonic()
    report = Orchestrator(tmp_path / "s.json", max_workers=2, log=lambda m: None).run(jobs)
    assert report.ok and report.result("c") == "AB"
    assert time.monotonic() - t0 < 0.85  # a and b ran side by side
    assert abs(started[0] - started[1]) < 0.15


def test_retries_then_failure_blocks_dependents() -> None:
    calls = {"n": 0}

    def flaky(ctx: JobContext) -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("temporary")
        return "ok"

    def broken(ctx: JobContext) -> str:
        raise ValueError("always")

    report = Orchestrator(log=lambda m: None).run(
        [
            Job("flaky", flaky, retries=2, backoff_s=0.01),
            Job("broken", broken, retries=1, backoff_s=0.01),
            Job("after", lambda c: "x", deps=("broken",)),
            Job("independent", lambda c: "y", deps=("flaky",)),
        ]
    )
    assert report.result("flaky") == "ok" and report.states["flaky"].attempts == 3
    assert report.states["broken"].status == "failed" and "always" in report.states["broken"].error
    assert report.states["after"].status == "blocked" and report.result("independent") == "y"


def test_recovery_skips_finished_jobs_and_reruns_interrupted(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    runs: list[str] = []

    def make(ctx: JobContext) -> str:
        runs.append("make")
        out.write_text("x")
        return str(out)

    def then(ctx: JobContext) -> str:
        runs.append("then")
        if len(runs) < 3:
            raise RuntimeError("crash")
        return "done"

    jobs = [
        Job("make", make, verify=lambda r: Path(r).exists()),
        Job("then", then, deps=("make",), retries=0),
    ]
    orch = Orchestrator(tmp_path / "s.json", log=lambda m: None)
    assert not orch.run(jobs).ok and runs == ["make", "then"]
    report = Orchestrator(tmp_path / "s.json", log=lambda m: None).run(jobs)
    assert report.ok and runs == ["make", "then", "then"]  # make was not repeated
    out.unlink()  # a stored result whose file vanished is not trusted
    Orchestrator(tmp_path / "s.json", log=lambda m: None).run(jobs)
    assert runs.count("make") == 2


def test_cancel_stops_pending_jobs() -> None:
    orch = Orchestrator(max_workers=1, log=lambda m: None)

    def first(ctx: JobContext) -> str:
        orch.cancel()
        return "1"

    report = orch.run([Job("first", first), Job("second", lambda c: "2", deps=("first",))])
    assert report.states["first"].status == "done" and report.states["second"].status == "cancelled"
    event = threading.Event()
    event.set()


def test_cycles_and_unknown_dependencies_are_refused() -> None:
    with pytest.raises(ValueError, match="cycle"):
        Orchestrator().run([Job("a", lambda c: 1, deps=("b",)), Job("b", lambda c: 1, deps=("a",))])
    with pytest.raises(ValueError, match="unknown"):
        Orchestrator().run([Job("a", lambda c: 1, deps=("zzz",))])
