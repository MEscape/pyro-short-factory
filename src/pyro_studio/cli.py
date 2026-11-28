"""Command line for the headless pipeline: ingest, transcribe, plan, edit, fetch, render."""

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from pyro_studio.assets.fetch import FetchError, fetch_footage, openly_licensed
from pyro_studio.project import operations as ops
from pyro_studio.project.models import new_id
from pyro_studio.project.store import ProjectStore, make_source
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
    render = sub.add_parser("render")
    render.add_argument("out", type=Path)
    render.add_argument("--vertical", action="store_true")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = ProjectStore(args.project)
    try:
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
        elif args.cmd == "render":
            print(render_cut(project, args.out, vertical=args.vertical))
        if args.cmd in {"show", "plan"} or args.cmd in {"remove", "move", "undo", "redo"}:
            transcript_words = {w.id: w.text for t in project.transcripts for w in t.words}
            for seg in sorted(project.story, key=lambda s: s.order):
                text = " ".join(transcript_words[w] for w in seg.word_ids)
                start, end = seg.source_range.start_us / 1e6, seg.source_range.end_us / 1e6
                print(f"{seg.order:2d} {seg.id} [{start:6.2f}-{end:6.2f}] {text}")
        if args.cmd != "show":
            store.save(project)
        return 0
    except (ops.OperationError, SpeechError, RenderError, FetchError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
