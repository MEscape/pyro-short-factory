import subprocess
from pathlib import Path

from pyro_studio.director import analyse
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project, Source, Transcript, Word
from pyro_studio.speech.segmenter import plan_story


def _project(sentences: list[str]) -> Project:
    words, t = [], 0.0
    for s in sentences:
        for w in s.split():
            words.append(Word(id=f"w{len(words):04d}", text=w, start_us=round(t * 1e6), end_us=round((t + 0.3) * 1e6)))
            t += 0.32
        t += 1.0  # a pause ends the sentence for the story splitter
    p = Project(title="x", sources=[Source(id="src_1", path="x.mp4", sha256="0" * 64, duration_us=round((t + 1) * 1e6))],
                transcripts=[Transcript(source_id="src_1", language="de", engine="t", ran_on="local", words=tuple(words))])  # fmt: skip
    return ops.apply(p, ops.SetStory(segments=tuple(plan_story(p.transcripts[0]))))


def test_retakes_fillers_and_hook_are_found() -> None:
    p = _project(["Also das ist aeh der Hammer.", "Das ist der Hammer für 16 Euro.", "Und dann kommt noch der lauteste Schuss in Deutschland."])
    assert len(analyse.filler_word_ids(p)) == 1
    segs = sorted(p.story, key=lambda s: s.order)
    assert analyse.repeated_segments(p) == [(segs[0].id, segs[1].id)]
    reasons = [s["why"] for s in analyse.suggest_story_ops(p)]
    assert any("repeated" in r for r in reasons) and any("hook" in r for r in reasons)
    remove = next(s for s in analyse.suggest_story_ops(p) if '"remove_segment"' in s["op"])
    after = ops.apply(p, ops.parse_operation(__import__("json").loads(remove["op"])))
    assert len(after.story) == 2  # applying a suggestion goes through the normal, reversible operation


def test_footage_analysis_measures_format_loudness_silence_and_motion(tmp_path: Path) -> None:
    video = tmp_path / "v.mp4"
    gate = "0.3*between(t\\,0\\,1.5)+0.3*between(t\\,3\\,4.5)"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=5", "-f", "lavfi", "-i", "sine=frequency=200:sample_rate=48000:duration=5",
         "-af", f"volume='{gate}':eval=frame", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(video)],
        check=True,
    )  # fmt: skip
    a = analyse.analyse_footage(video)
    assert (a.width, a.height, a.fps) == (640, 360, 25.0) and a.has_audio and a.lufs is not None
    assert any(s[0] > 1.0 and s[1] < 3.2 for s in a.silences)
    assert a.to_json().startswith("{")


def test_story_coherence_is_asked_with_the_kept_sentences() -> None:
    from pyro_studio.director.coherence import StoryCheck, StoryIssue, check_story

    seen: list[str] = []

    class Stub:
        def complete(self, task, messages, schema):  # type: ignore[no-untyped-def]
            seen.append(messages[1]["content"])

            class A:
                value = StoryCheck(coherent=False, issues=[StoryIssue(segment_id="x", kind="missing_context", problem="er: wer?")])

            return A()

    p = _project(["Er kostet nur 16 Euro.", "Der Hammer ist laut."])
    out = check_story(Stub(), p)  # type: ignore[arg-type]
    assert not out.coherent and out.issues[0].kind == "missing_context" and "Er kostet" in seen[0]
