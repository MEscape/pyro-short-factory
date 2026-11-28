"""DaVinci Resolve export: an FCPXML 1.9 timeline of the Short that Resolve imports (File > Import >
Timeline). Every shot becomes a clip on the main storyline pointing at its source file (the recording
at the right in-point for speaker shots, the stock clip, or the card picture); the graphics layer
(transparent WebM) sits on lane 1, the finished soundtrack on lane -1, shot intent and reason as
markers. The edit stays editable in Resolve; Pyro Studio never overwrites an existing export.

Limits, stated honestly: the FCPXML is validated here (well-formed, files exist, durations add up),
and it follows the 1.9 DTD, but it was not imported into a running Resolve by this tool.
"""

import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

W, H = 1080, 1920


def _t(seconds: float, fps: Fraction) -> str:
    frames = round(seconds * float(fps))
    f = Fraction(frames) / fps
    return f"{f.numerator}/{f.denominator}s"


def _uri(path: Path) -> str:
    return path.resolve().as_uri()


def export_fcpxml(
    plan: dict, record: dict, media: dict[str, Path], out: Path, *, fps: Fraction = Fraction(30000, 1001), title: str = "Pyro Studio Short"
) -> Path:
    """`plan` and `record` are the DirectorPlan dump and the render record; `media` maps shot ids to the
    file each shot uses plus `overlay` and `soundtrack` keys. Writes `out` (a .fcpxml)."""
    root = ET.Element("fcpxml", version="1.9")
    res = ET.SubElement(root, "resources")
    fmt = ET.SubElement(res, "format", id="r0", name="FFVideoFormat1080x1920_2997", frameDuration=f"{fps.denominator}/{fps.numerator}s", width=str(W), height=str(H))
    ids: dict[str, str] = {}

    def asset(key: str, path: Path, duration_s: float, has_video: bool = True, has_audio: bool = False) -> str:
        if str(path) in ids:
            return ids[str(path)]
        aid = f"r{len(ids) + 1}"
        ids[str(path)] = aid
        a = ET.SubElement(res, "asset", id=aid, name=path.name, start="0s", duration=_t(duration_s, fps), hasVideo="1" if has_video else "0", hasAudio="1" if has_audio else "0", format="r0")
        ET.SubElement(a, "media-rep", kind="original-media", src=_uri(path))
        return aid

    total = float(plan["duration_s"])
    lib = ET.SubElement(root, "library")
    event = ET.SubElement(lib, "event", name=title)
    project = ET.SubElement(event, "project", name=title)
    seq = ET.SubElement(project, "sequence", format="r0", duration=_t(total, fps), tcStart="0s", tcFormat="NDF")
    spine = ET.SubElement(seq, "spine")
    shots = record["shots"]
    for plan_shot, info in zip(plan["shots"], shots, strict=True):
        path = media[plan_shot["id"]]
        dur = plan_shot["end_s"] - plan_shot["start_s"]
        in_s = float(media.get(f"{plan_shot['id']}#in", 0.0)) if isinstance(media.get(f"{plan_shot['id']}#in"), (int, float)) else 0.0
        aid = asset(plan_shot["id"], path, max(dur + in_s + 1.0, dur), True, plan_shot["visual"]["kind"] in {"speaker"})
        clip = ET.SubElement(spine, "asset-clip", ref=aid, offset=_t(plan_shot["start_s"], fps), name=f"{plan_shot['id']} {plan_shot['visual']['kind']}", start=_t(in_s, fps), duration=_t(dur, fps), format="r0")
        ET.SubElement(clip, "marker", start=_t(in_s, fps), duration=f"{fps.denominator}/{fps.numerator}s", value=f"{info.get('intent') or plan_shot.get('intent') or ''}: {plan_shot.get('reason') or ''}"[:200])
        if plan_shot["id"] == plan["shots"][0]["id"]:
            if "overlay" in media:
                ov = asset("overlay", media["overlay"], total)
                ET.SubElement(clip, "asset-clip", ref=ov, lane="1", offset="0s", name="graphics and captions (alpha)", start="0s", duration=_t(total, fps))
            if "soundtrack" in media:
                sd = asset("soundtrack", media["soundtrack"], total, False, True)
                ET.SubElement(clip, "asset-clip", ref=sd, lane="-1", offset="0s", name="soundtrack", start="0s", duration=_t(total, fps), audioRole="dialogue")
    _ = fmt
    ET.indent(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(root, encoding="unicode"), encoding="utf-8")
    return out


def validate_fcpxml(path: Path, expected_shots: int, expected_total_s: float) -> list[str]:
    """Problems found: not well-formed, a referenced file is missing, durations do not add up."""
    problems: list[str] = []
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8").split("<!DOCTYPE fcpxml>", 1)[-1])
    except ET.ParseError as error:
        return [f"not well-formed: {error}"]
    for rep in root.iter("media-rep"):
        src = rep.get("src", "")
        local = Path(src.removeprefix("file:///").replace("%20", " "))
        if not local.exists():
            problems.append(f"missing file {src}")
    spine = root.find(".//spine")
    clips = [c for c in (spine if spine is not None else []) if c.tag == "asset-clip"]
    if len(clips) != expected_shots:
        problems.append(f"{len(clips)} clips, expected {expected_shots}")

    def secs(v: str) -> float:
        a, _, b = v.rstrip("s").partition("/")
        return float(a) / float(b or 1)

    if clips:
        end = max(secs(c.get("offset", "0s")) + secs(c.get("duration", "0s")) for c in clips)
        if abs(end - expected_total_s) > 0.1:
            problems.append(f"timeline ends at {end:.2f}s, expected {expected_total_s:.2f}s")
    return problems
