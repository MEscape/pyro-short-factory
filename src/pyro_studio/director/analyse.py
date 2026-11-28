"""Footage analyst and story tools: what the raw recording contains, and which edits it suggests.

Measured, not guessed: format and frame rate, loudness, silences, motion per second (gestures show as
peaks in the frame difference), where the face sits, speaking pace, filler words, repeated phrases
and restarts (retakes), sentences that depend on a missing context, and the strongest statement as a
hook candidate. Suggestions are returned as operations for the story; nothing is applied silently.
"""

import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from pyro_studio.creative.planner import _norm
from pyro_studio.project.models import Project, StorySegment
from pyro_studio.render.face import detect_face

FILLERS = {"äh", "ähm", "aeh", "ehm", "hm", "öh", "also", "halt", "sozusagen"}
STRONG = re.compile(r"\b(lauteste|beste|größte|groesste|krasseste|günstigste|guenstigste|teuerste|nie|noch nie|unglaublich|\d+\s*(euro|schuss|mm|g))\b", re.IGNORECASE)
DEPENDENT_START = re.compile(r"^(aber|und|also|denn|deshalb|dann|das|dies|er|sie|es)\b", re.IGNORECASE)


@dataclass
class FootageAnalysis:
    width: int
    height: int
    fps: float
    duration_s: float
    has_audio: bool
    lufs: float | None
    peak_db: float | None
    silences: list[tuple[float, float]] = field(default_factory=list)
    gesture_peaks_s: list[float] = field(default_factory=list)
    face: dict[str, float] = field(default_factory=dict)
    words_per_minute: float = 0.0
    fillers: list[str] = field(default_factory=list)  # word ids
    repeats: list[tuple[str, str]] = field(default_factory=list)  # (first segment id, repeating segment id)
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)


def _run(args: list[str]) -> str:
    done = subprocess.run(args, capture_output=True, text=True)
    return done.stdout + done.stderr


def motion_peaks(video: Path, fps: float = 5.0, top: float = 1.5) -> list[float]:
    """Seconds where the picture moves much more than usual (hands, leaning in): gesture candidates."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale=96:54,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 54, 96).astype(np.int16)
    if len(frames) < 3:
        return []
    energy = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    limit = energy.mean() + top * energy.std()
    peaks = [i for i in range(1, len(energy) - 1) if energy[i] > limit and energy[i] >= energy[i - 1] and energy[i] >= energy[i + 1]]
    return [round((i + 1) / fps, 2) for i in peaks]


def analyse_footage(video: Path, project: Project | None = None) -> FootageAnalysis:
    probe = json.loads(_run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]).split("\n", 0)[0] or "{}")
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    num, den = v["r_frame_rate"].split("/")
    duration = float(probe["format"]["duration"])
    has_audio = any(s["codec_type"] == "audio" for s in probe["streams"])
    lufs = peak = None
    silences: list[tuple[float, float]] = []
    if has_audio:
        err = _run(["ffmpeg", "-i", str(video), "-af", "ebur128=peak=true,silencedetect=n=-38dB:d=0.4", "-vn", "-f", "null", "-"])
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
        lufs = float(m[-1]) if m else None
        p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
        peak = float(p[-1]) if p else None
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
        silences = [(a, b) for a, b in zip(starts, ends, strict=False)]
    face = detect_face(video, 0.0, min(duration, 40.0))
    a = FootageAnalysis(int(v["width"]), int(v["height"]), round(int(num) / int(den), 3), round(duration, 2), has_audio, lufs, peak, silences, motion_peaks(video),
                        {"cx": round(float(face.cx), 3), "cy": round(float(face.cy), 3), "size": round(float(face.size), 3), "found": float(face.found), "sampled": float(face.sampled)})  # fmt: skip
    if project is not None:
        words = [w for t in project.transcripts for w in t.words]
        if words:
            span = (words[-1].end_us - words[0].start_us) / 6e7
            a.words_per_minute = round(len(words) / max(span, 1e-6), 1)
        a.fillers = filler_word_ids(project)
        a.repeats = repeated_segments(project)
    if a.lufs is not None and a.lufs < -24:
        a.notes.append("quiet recording: the speech level is raised in the mix")
    if peak is not None and peak > -0.5:
        a.notes.append("peaks near 0 dBFS: declip and limiter matter")
    if a.face["found"] < 0.5 * max(a.face["sampled"], 1):
        a.notes.append("face found in less than half of the samples: framing may miss the speaker")
    return a


def _text(project: Project, seg: StorySegment) -> str:
    words = {w.id: w.text for t in project.transcripts for w in t.words}
    return " ".join(words[w] for w in seg.word_ids)


def filler_word_ids(project: Project) -> list[str]:
    return [w.id for t in project.transcripts for w in t.words if _norm(w.text) in FILLERS and _norm(w.text) not in {"also", "halt"}]


def repeated_segments(project: Project, min_words: int = 4) -> list[tuple[str, str]]:
    """Pairs (earlier, later) of segments that say nearly the same: the later one is a retake."""
    out = []
    segs = sorted(project.story, key=lambda s: s.order)
    sets = []
    for s in segs:
        toks = [t for t in (_norm(w) for w in _text(project, s).split()) if t not in FILLERS]
        sets.append({tuple(toks[i : i + min_words]) for i in range(max(len(toks) - min_words + 1, 0))})
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if sets[i] & sets[j]:
                out.append((segs[i].id, segs[j].id))
    return out


def suggest_story_ops(project: Project) -> list[dict[str, str]]:
    """Suggestions with reasons: drop retakes (keep the later take), flag dependent openings, name the hook."""
    from pyro_studio.project import operations as ops

    out: list[dict[str, str]] = []
    for first, later in repeated_segments(project):
        out.append({"op": ops.RemoveSegment(segment_id=first).model_dump_json(), "why": f"segment {first} is repeated by {later}: keep the later take"})
    segs = sorted(project.story, key=lambda s: s.order)
    if segs and DEPENDENT_START.match(_text(project, segs[0])):
        out.append({"op": "", "why": f"the Short opens with a sentence that needs earlier context: {_text(project, segs[0])[:50]!r}"})
    strong = [s for s in segs if STRONG.search(_text(project, s))]
    if strong and strong[0].id != segs[0].id:
        out.append({"op": ops.ReorderSegment(segment_id=strong[0].id, new_index=0).model_dump_json(), "why": f"the strongest statement ({_text(project, strong[0])[:50]!r}) could open the Short as the hook"})
    return out
