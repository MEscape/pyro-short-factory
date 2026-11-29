"""Story coherence check by a model: does the kept speech make sense on its own?

The model reads the kept sentences in order and reports missing context (a pronoun with no referent,
an opening that answers a question nobody asked), repeats, jumps and an unsupported claim. It only
reports; a person or the chat editor decides. Findings feed the quality report as `story` issues.
"""

import json
from typing import Literal

from pydantic import BaseModel

from pyro_studio.ai.router import Router
from pyro_studio.project.models import Project

SYSTEM = (
    "You check the story of a German YouTube Short about fireworks. You get the kept sentences in order. "
    'Answer JSON only: {"coherent": bool, "issues": [{"segment_id": str, "kind": "missing_context" | '
    '"repeat" | "jump" | "unsupported_claim", "problem": str}]}. At most 5 issues. Judge only what the '
    "sentences say; never suggest new content or new facts."
)


class StoryIssue(BaseModel):
    segment_id: str = ""
    kind: Literal["missing_context", "repeat", "jump", "unsupported_claim"] = "jump"
    problem: str


class StoryCheck(BaseModel):
    coherent: bool
    issues: list[StoryIssue] = []


def check_story(router: Router, project: Project) -> StoryCheck:
    words = {w.id: w.text for t in project.transcripts for w in t.words}
    story = [{"id": s.id, "text": " ".join(words[w] for w in s.word_ids)} for s in sorted(project.story, key=lambda s: s.order)]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(story, ensure_ascii=False)}]
    return router.complete("story_plan", messages, StoryCheck).value
