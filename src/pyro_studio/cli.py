"""Command line for the headless pipeline: ingest, transcribe, plan, edit, fetch, render."""

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from pyro_studio.ai.client import AiError
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import RegistryError, load_registry
from pyro_studio.ai.router import BudgetExceededError, Router
from pyro_studio.assets.fetch import FetchError, fetch_footage, fetch_image, openly_licensed
from pyro_studio.creative.build import BuildError, build_short
from pyro_studio.creative.chat_edit import apply_proposal, propose
from pyro_studio.creative.pipeline import make_short
from pyro_studio.creative.plan import ScenePlan
from pyro_studio.creative.review import review_plan
from pyro_studio.project import operations as ops
from pyro_studio.project.models import new_id
from pyro_studio.project.store import ProjectStore, make_source
from pyro_studio.quality.evaluation import evaluate
from pyro_studio.render.cut import RenderError, render_cut
from pyro_studio.speech.groq_stt import SpeechError, extract_audio, transcribe
from pyro_studio.speech.segmenter import plan_story


def _duration_us(video: Path) -> int:
    done = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    return round(float(json.loads(done.stdout)["format"]["duration"]) * 1_000_000)


def _parse_items(pairs: list[str]) -> dict[str, str]:
    """`NAME=ASSET_ID` pairs from --item, for example 'Pyro Kiste=ast_1'."""
    items: dict[str, str] = {}
    for pair in pairs:
        name, sep, asset_id = pair.partition("=")
        if not sep or not name.strip() or not asset_id.strip():
            raise BuildError(f"--item expects NAME=ASSET_ID, got {pair!r}")
        items[name.strip()] = asset_id.strip()
    return items


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pyro-studio")
    p.add_argument("--project", type=Path, required=True, help="project folder")
    sub = p.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("new")
    new.add_argument("title")
    sub.add_parser("add-source").add_argument("video", type=Path)
    sub.add_parser("transcribe")
    plan = sub.add_parser("plan")
    plan.add_argument("--pause-ms", type=int, default=450)
    sub.add_parser("show")
    rm = sub.add_parser("remove")
    rm.add_argument("segment_id")
    mv = sub.add_parser("move")
    mv.add_argument("segment_id")
    mv.add_argument("index", type=int)
    sub.add_parser("undo")
    sub.add_parser("redo")
    fetch = sub.add_parser(
        "fetch-footage", help="download third-party footage and credit its creator"
    )
    fetch.add_argument("url")
    image = sub.add_parser(
        "fetch-image", help="download a product photo and record who it belongs to"
    )
    image.add_argument("url")
    image.add_argument("--creator", required=True, help="who to credit, for example a shop name")
    image.add_argument("--source-url", help="the product page")
    build = sub.add_parser("build-short", help="graphics, sound and render from the planned story")
    build.add_argument("out", type=Path)
    build.add_argument("--product", help="asset id of the product photo (single-product speech)")
    build.add_argument(
        "--item",
        action="append",
        default=[],
        metavar="NAME=ASSET_ID",
        help="product image for a list video",
    )
    build.add_argument("--retailer", help="text chip naming the retailer, for example 'Aldi Süd'")
    build.add_argument("--payoff", help="asset id of the footage shown at the end")
    build.add_argument("--payoff-start", type=float, default=17.2)
    build.add_argument("--payoff-seconds", type=float, default=8.6)
    build.add_argument("--voice-speed", type=float, default=None, help="1.1 tightens slow delivery")
    build.add_argument("--no-captions", action="store_true", help="hide the spoken-word captions")
    build.add_argument("--quality", default="looks", choices=["draft", "looks", "standard", "high"])
    direct = sub.add_parser("direct", help="directed Short: plan, render, review, improve (MESC look)")
    direct.add_argument("raw", type=Path)
    direct.add_argument("out", type=Path)
    direct.add_argument("--rounds", type=int, default=3)
    direct.add_argument("--brief", default="", help="what to show and avoid, in plain language")
    direct.add_argument("--no-llm", action="store_true", help="rules director only, no model cost")
    direct.add_argument("--evidence", type=Path, default=None, help="folder for per-round metrics and sheets")
    direct.add_argument("--budget", type=float, default=3.0, help="model budget in USD for this project")
    make = sub.add_parser("make", help="raw recording to finished Short in one go")
    make.add_argument("raw", type=Path)
    make.add_argument("out", type=Path)
    make.add_argument("--payoff-url", help="third-party clip shown at the end, credited")
    make.add_argument("--payoff-start", type=float, default=17.2)
    make.add_argument("--payoff-seconds", type=float, default=8.6)
    make.add_argument(
        "--voice-speed", type=float, default=None, help="default: the project's setting"
    )
    make.add_argument("--no-captions", action="store_true")
    make.add_argument("--quality", default="looks", choices=["draft", "looks", "standard", "high"])
    chat = sub.add_parser("chat", help="change the edit with a plain-language request")
    chat.add_argument("request")
    chat.add_argument(
        "--dry-run", action="store_true", help="show the proposal without applying it"
    )
    evaluate = sub.add_parser(
        "evaluate", help="measure a built Short: facts, captions, pacing, cost"
    )
    evaluate.add_argument("built", type=Path, help="the video written by build-short or make")
    review = sub.add_parser("review", help="independent model review of a built Short's plan")
    review.add_argument("built", type=Path, help="the video written by build-short")
    sub.add_parser("ai-usage", help="what the models cost so far in this project")
    render = sub.add_parser("render")
    render.add_argument("out", type=Path)
    render.add_argument("--vertical", action="store_true")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = ProjectStore(args.project)
    try:
        if args.cmd == "direct":
            from pyro_studio.ai.session import make_router
            from pyro_studio.assets.library import Library
            from pyro_studio.assets.recognise import check_asset
            from pyro_studio.director import loop
            from pyro_studio.director.pipeline import ProjectResolver, prepare
            from pyro_studio.director.resolve import LibraryResolver

            prep = prepare(args.raw, args.project)
            router = make_router(args.project, prep.project.id, budget_usd=args.budget)
            resolver = LibraryResolver(
                Library(), ProjectResolver(prep.project), checker=lambda p, q: check_asset(router, p, q)
            )
            rounds = loop.improve(
                prep, args.raw, args.out, args.project / "build", args.evidence or args.project / "evidence",
                resolver=resolver, router=None if args.no_llm else router, rounds=args.rounds, brief=args.brief,
            )  # fmt: skip
            last = rounds[-1]
            print(f"{args.out}: {last.report.to_dict()}")
            return 0 if not last.report.failures() else 2
        if args.cmd == "make":
            result = make_short(
                args.raw,
                args.project,
                args.out,
                payoff_url=args.payoff_url,
                payoff_start_s=args.payoff_start,
                payoff_seconds=args.payoff_seconds,
                voice_speed=args.voice_speed,
                quality=args.quality,
                captions=False if args.no_captions else None,
            )
            for finding in result.report.findings:
                print(f"[{finding.severity}] {finding.code}: {finding.message}")
            print(f"{result.video} ({'QC ok' if result.report.ok else 'QC FAILED'})")
            return 0 if result.report.ok else 2
        if args.cmd == "new":
            store.create(args.title)
            print(f"created {args.project}")
            return 0
        project = store.load()
        if args.cmd == "add-source":
            sid = new_id("src")
            project.sources.append(make_source(sid, args.video, _duration_us(args.video)))
            print(f"source {sid}")
        elif args.cmd == "transcribe":
            source = project.sources[0]
            with tempfile.TemporaryDirectory() as tmp:
                audio = extract_audio(Path(source.path), Path(tmp) / "speech.mp3")
                transcript = transcribe(audio, source.id)
            project.transcripts = [transcript]
            print(f"{len(transcript.words)} words via {transcript.engine} ({transcript.ran_on})")
        elif args.cmd == "plan":
            transcript = project.transcripts[0]
            project = ops.apply(
                project,
                ops.SetStory(segments=plan_story(transcript, pause_us=args.pause_ms * 1000)),
                actor="system",
                reason="initial split at pauses",
            )
        elif args.cmd == "remove":
            project = ops.apply(project, ops.RemoveSegment(segment_id=args.segment_id))
        elif args.cmd == "move":
            project = ops.apply(
                project, ops.ReorderSegment(segment_id=args.segment_id, new_index=args.index)
            )
        elif args.cmd == "undo":
            project = ops.undo(project)
        elif args.cmd == "redo":
            project = ops.redo(project)
        elif args.cmd == "fetch-footage":
            asset = fetch_footage(args.url, args.project / "assets")
            project.assets.append(asset)
            note = (
                ""
                if openly_licensed(asset.license)
                else "  (licence not open: you decide if you may use it)"
            )
            print(f"{asset.id}: {asset.credit_text} <- {asset.source_url}{note}")
        elif args.cmd == "fetch-image":
            asset = fetch_image(
                args.url, args.project / "assets", creator=args.creator, source_url=args.source_url
            )
            project.assets.append(asset)
            print(f"{asset.id}: {asset.credit_text} <- {asset.source_url}")
        elif args.cmd == "build-short":
            result = build_short(
                project,
                args.project / "build",
                args.out,
                product_asset=args.product,
                item_assets=_parse_items(args.item),
                retailer=args.retailer,
                payoff_asset=args.payoff,
                payoff_start_s=args.payoff_start,
                payoff_seconds=args.payoff_seconds,
                quality=args.quality,
                voice_speed=args.voice_speed,
                captions=False if args.no_captions else None,
            )
            project = result.project
            for cue in result.plan.scene.cues:
                print(f"{cue.start_s:6.2f}-{cue.end_s:6.2f} {cue.component:10s} {cue.reason}")
            for finding in result.report.findings:
                print(f"[{finding.severity}] {finding.code}: {finding.message}")
            print(f"{result.video} ({'QC ok' if result.report.ok else 'QC FAILED'})")
        elif args.cmd == "chat":
            router = Router(
                load_registry(), Ledger(args.project / "ai_ledger.db"), project=project.id
            )
            proposal = propose(router, project, args.request)
            print(proposal.explanation)
            if not proposal.actions:
                print("(no changes)")
            elif args.dry_run:
                for action in proposal.actions:
                    print(f"would: {action.model_dump_json()}")
                print("(dry run: nothing applied)")
            else:
                project, applied = apply_proposal(project, proposal)
                for line in applied:
                    print(f"done: {line}")
                print("undo reverts the whole request in one step")
        elif args.cmd == "evaluate":
            metrics = evaluate(args.project, args.built.stem, project_id=project.id)
            for key, value in vars(metrics).items():
                print(f"{key:20s} {value}")
        elif args.cmd == "review":
            saved = json.loads(args.built.with_suffix(".plan.json").read_text(encoding="utf-8"))
            router = Router(
                load_registry(), Ledger(args.project / "ai_ledger.db"), project=project.id
            )
            answer = review_plan(router, ScenePlan.model_validate(saved["plan"]), saved["spoken"])
            print(f"{answer.value.verdict}: {answer.value.summary}")
            for issue in answer.value.issues:
                print(
                    f"[{issue.severity}] {issue.cue_id or '-'}: {issue.problem} -> {issue.suggestion}"
                )
            print(f"({answer.model}, ${answer.usd:.4f}, ${router.remaining():.2f} left)")
        elif args.cmd == "ai-usage":
            ledger = Ledger(args.project / "ai_ledger.db")
            for use in ledger.by_model(project.id):
                print(
                    f"{use.model:40s} {use.calls:3d} calls {use.tokens_in:7d} in {use.tokens_out:6d} out ${use.usd:.4f}"
                )
            print(f"total ${ledger.spent(project.id):.4f}")
        elif args.cmd == "render":
            print(render_cut(project, args.out, vertical=args.vertical))
        if args.cmd in {"show", "plan"} or args.cmd in {"remove", "move", "undo", "redo"}:
            transcript_words = {w.id: w.text for t in project.transcripts for w in t.words}
            for seg in sorted(project.story, key=lambda s: s.order):
                text = " ".join(transcript_words[w] for w in seg.word_ids)
                start, end = seg.source_range.start_us / 1e6, seg.source_range.end_us / 1e6
                print(f"{seg.order:2d} {seg.id} [{start:6.2f}-{end:6.2f}] {text}")
        if args.cmd not in {"show", "review", "ai-usage", "evaluate"} and not (
            args.cmd == "chat" and args.dry_run
        ):
            store.save(project)
        return 0
    except (
        ops.OperationError,
        SpeechError,
        RenderError,
        FetchError,
        BuildError,
        AiError,
        BudgetExceededError,
        RegistryError,
        FileNotFoundError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
