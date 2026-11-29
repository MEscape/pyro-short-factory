"""Benchmark case for the story_plan route: a request to drop the first sentence must become exactly
that one action on the right segment."""

from pyro_studio.ai.benchmark import Case
from pyro_studio.creative import chat_edit
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project, Source, Transcript, Word
from pyro_studio.speech.segmenter import plan_story

SENTENCES = ("Hallo ihr da draussen.", "Das hier ist der lauteste Hammer.", "Er kostet 16 Euro.")


def story_case() -> list[Case]:
    words: list[Word] = []
    t = 0.0
    for sentence in SENTENCES:
        for w in sentence.split():
            words.append(Word(id=f"w{len(words):03d}", text=w, start_us=round(t * 1e6), end_us=round((t + 0.3) * 1e6)))
            t += 0.32
        t += 1.0
    project = Project(
        title="bench",
        sources=[Source(id="src_1", path="x.mp4", sha256="0" * 64, duration_us=round((t + 1) * 1e6))],
        transcripts=[Transcript(source_id="src_1", language="de", engine="t", ran_on="local", words=tuple(words))],
    )
    project = ops.apply(project, ops.SetStory(segments=tuple(plan_story(project.transcripts[0]))))
    ordered = sorted(project.story, key=lambda s: s.order)
    first = ordered[0].id
    text = {w.id: w.text for w in words}
    story = "\n".join(f"{s.order}. {s.id}: {' '.join(text[w] for w in s.word_ids)}" for s in ordered)
    brief = f"Story:\n{story}\n\nSettings: {{}}\n\nRequest: Entferne den ersten Satz."

    def score(p: chat_edit.Proposal) -> float:
        removes = [a for a in p.actions if a.type == "remove_segment"]
        right = len(removes) == 1 and removes[0].segment_id == first  # type: ignore[union-attr]
        return (len(p.actions) == 1) * 0.4 + right * 0.6

    messages = [{"role": "system", "content": chat_edit.SYSTEM}, {"role": "user", "content": brief}]
    return [Case("story_plan", "drop the first sentence", messages, chat_edit.Proposal, score)]
