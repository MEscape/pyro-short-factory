"""Turn a word-timed transcript into story segments without changing or adding any words."""

from pyro_studio.project.models import StorySegment, TimeRange, Transcript, new_id

SENTENCE_END = (".", "?", "!")


def plan_story(
    transcript: Transcript,
    *,
    pause_us: int = 450_000,
    reason: str = "split at pause or sentence end",
) -> tuple[StorySegment, ...]:
    """Split at pauses longer than `pause_us` and after sentence-ending punctuation."""
    groups: list[list[int]] = []
    current: list[int] = []
    for i, word in enumerate(transcript.words):
        if current:
            gap = word.start_us - transcript.words[current[-1]].end_us
            if gap > pause_us or transcript.words[current[-1]].text.rstrip().endswith(SENTENCE_END):
                groups.append(current)
                current = []
        current.append(i)
    if current:
        groups.append(current)
    segments = []
    for order, idx in enumerate(groups):
        first, last = transcript.words[idx[0]], transcript.words[idx[-1]]
        segments.append(
            StorySegment(
                id=new_id("seg"),
                source_id=transcript.source_id,
                word_ids=tuple(transcript.words[i].id for i in idx),
                source_range=TimeRange(start_us=first.start_us, end_us=last.end_us),
                order=order,
                reason=reason,
            )
        )
    return tuple(segments)
