import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from pyro_studio.audio import music_library, sfx_library
from pyro_studio.creative.planner import Token
from pyro_studio.director import llm
from pyro_studio.director.plan import DirectorPlan, GraphicSpec, Shot, Visual, fact_violations
from pyro_studio.director.repair import enforce_max_shot
from pyro_studio.director.rules import DirectorInputs, plan_rules, split_shots
from pyro_studio.graphics import overlay
from pyro_studio.quality import rhythm
from pyro_studio.render.assemble import Piece, join
from pyro_studio.render.shots import ShotSpec, render_shot


def _tokens(text: str, step: float = 0.3) -> list[Token]:
    out, t = [], 0.1
    for w in text.split():
        out.append(Token(w.lower().strip(".,"), t, t + step * 0.9, w))
        t += step
    return out


TEXT = (
    "Ab dem dritten Dezember gibt es bei Aldi Süd endlich wieder Jugendfeuerwerk zu kaufen. "
    "Auf Platz 3 das Pyro Superstars für 8,99 Euro. Welchen Artikel würdet ihr euch holen"
)


def test_shots_cover_the_speech_and_stay_short() -> None:
    tokens = _tokens(TEXT)
    end = tokens[-1].end_s + 0.3
    spans = split_shots(tokens, end)
    assert spans[0][0] == 0.0 and spans[-1][1] == end
    assert all(b - a <= 2.1 for a, b, _ in spans)
    assert all(spans[i][1] == spans[i + 1][0] for i in range(len(spans) - 1))


def test_rules_plan_is_valid_dense_and_grounded() -> None:
    tokens = _tokens(TEXT)
    plan = plan_rules(DirectorInputs(tokens, tokens[-1].end_s + 0.3, {"Pyro-Superstars": "ast_1"}))
    assert isinstance(plan, DirectorPlan)
    assert len(plan.shots) / plan.duration_s >= 0.6
    assert any(s.visual.kind == "speaker" for s in plan.shots)
    prices = [
        g.content.get("price") for s in plan.shots for g in s.graphics if g.skin == "price_swing"
    ]
    assert prices == ["8,99 €"]
    assert fact_violations(plan, " ".join(t.text for t in tokens)) == []


def test_numbers_that_were_not_spoken_are_flagged() -> None:
    plan = DirectorPlan(
        duration_s=2.0,
        shots=[
            Shot(
                id="s0", start_s=0, end_s=2.0, visual=Visual(kind="text_card"),
                graphics=[GraphicSpec(skin="mesc_number", duration_s=1, content={"value": 99, "x": 5})],
            )
        ],
    )  # fmt: skip
    assert fact_violations(plan, "es kostet acht euro")[0].endswith("which was not spoken")
    assert fact_violations(plan, "es kostet 99 euro") == []


def test_plan_must_be_contiguous() -> None:
    with pytest.raises(ValueError, match="starts at"):
        DirectorPlan(
            duration_s=3.0,
            shots=[
                Shot(id="a", start_s=0, end_s=1, visual=Visual(kind="speaker")),
                Shot(id="b", start_s=1.5, end_s=3, visual=Visual(kind="speaker")),
            ],
        )


def test_long_shots_are_split_into_match_cuts() -> None:
    plan = DirectorPlan(
        duration_s=5.0, shots=[Shot(id="s0", start_s=0, end_s=5.0, visual=Visual(kind="speaker"))]
    )
    out = enforce_max_shot(plan)
    assert len(out.shots) >= 3 and max(s.duration_s for s in out.shots) <= 2.2
    assert {s.camera for s in out.shots} >= {"punch"}


def test_llm_answer_is_repaired_not_trusted() -> None:
    tokens = _tokens("Das ist der Hammer für 16 Euro")
    answer = llm.LlmPlan.model_validate(
        {
            "music_mood": "hype",
            "shots": [
                {"first": 0, "last": 2, "visual": {"kind": "stock_video", "query": "fireworks"}, "camera": "push_in",
                 "transition": "wormhole", "graphics": [{"skin": "mesc_headline", "text": "Hammer"}, {"skin": "evil_skin"}]},
                {"first": 3, "last": 99, "visual": {"kind": "product_image", "label": "Unknown"},
                 "graphics": [{"skin": "price_swing", "price": "99 EUR"}]},
            ],
        }
    )  # fmt: skip
    plan, notes = llm.build_plan(
        answer, tokens, tokens[-1].end_s + 0.3, {}, "das ist der hammer für 16 euro"
    )
    assert plan.shots[0].transition_in == "cut"
    assert plan.shots[1].visual.kind == "text_card"  # no picture for that product
    assert not plan.shots[1].graphics  # the price 99 was never spoken
    assert any("evil_skin" in n for n in notes)
    assert plan.shots[-1].end_s == pytest.approx(plan.duration_s, abs=0.01)


def test_rhythm_metrics_from_a_record() -> None:
    record = {
        "duration_s": 10.0,
        "shots": [
            {"start_s": i * 1.25, "end_s": (i + 1) * 1.25, "kind": "speaker" if i % 4 == 0 else "stock_video",
             "transition": ["cut", "whip", "zoom", "flash", "pixel", "cut", "cut", "cut"][i]}
            for i in range(8)
        ],
        "graphics": [{"skin": "mesc_headline", "start_s": i * 1.25 + 0.6} for i in range(8)],
    }  # fmt: skip
    report = rhythm.from_record(record)
    assert report.shot_changes_per_s == 0.7 and report.transition_kinds == 4
    assert report.visual_events_per_s == 1.5 and report.longest_still_s <= 0.7
    assert report.failures() == []
    record["shots"] = record["shots"][:1]
    assert any("shot changes" in f for f in rhythm.from_record(record).failures())


def test_overlay_html_has_one_function_per_skin_and_hidden_cues(tmp_path: Path) -> None:
    gsap = tmp_path / "gsap.min.js"
    gsap.write_text("//")
    cues = [
        overlay.SkinCue("a", "mesc_headline", 0.5, 1.0, content={"headline": "HI"}),
        overlay.SkinCue("b", "mesc_headline", 2.0, 1.0, content={"headline": "YO"}),
        overlay.SkinCue("c", "mesc_flash", 3.0, 0.3),
    ]
    out = overlay.build(cues, tmp_path / "p", gsap_js=gsap, total_s=4.0)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert html.count("function run_mesc_headline") == 1 and "function run_mesc_flash" in html
    assert html.count('visibility:"hidden"') >= 3 and 'data-duration="4.000"' in html
    with pytest.raises(ValueError, match="unknown skins"):
        overlay.build([overlay.SkinCue("x", "nope", 0, 1)], tmp_path / "q", gsap_js=gsap, total_s=1)


def test_sfx_catalogue_rotates_variants(tmp_path: Path) -> None:
    picker = sfx_library.Picker(tmp_path)
    first, second = picker.pick("whoosh")[0], picker.pick("whoosh")[0]
    assert first != second
    assert set(sfx_library.CATEGORIES) >= {
        "whoosh",
        "swipe",
        "impact",
        "riser",
        "reveal",
        "shine",
        "sparkle",
        "pop",
        "tick",
        "click",
        "ambience",
        "build",
        "wipe",
        "emphasis",
    }
    assert all((tmp_path / f"{s.name}.wav").stat().st_size > 1000 for s in sfx_library.CATALOG)


def test_music_analysis_finds_tempo_and_picks_by_mood(tmp_path: Path) -> None:
    sr, bpm = 48_000, 120
    y = np.zeros(sr * 24, dtype=np.float32)
    for k in range(int(24 * bpm / 60)):
        i = int(k * 60 / bpm * sr)
        y[i : i + 2000] += np.sin(2 * np.pi * 90 * np.arange(2000) / sr).astype(
            np.float32
        ) * np.exp(-np.arange(2000) / 500)
    wav = tmp_path / "beat.wav"
    from pyro_studio.audio.synth import write_wav

    write_wav(wav, y)
    info = music_library.analyse(wav)
    assert abs(float(info["bpm"]) - 120) < 8 or abs(float(info["bpm"]) - 60) < 5
    a = music_library.Track("a", "A", str(wav), ["hype"], "x", "u", "l", bpm=140)
    b = music_library.Track("b", "B", str(wav), ["chill"], "x", "u", "l", bpm=90)
    assert music_library.pick([a, b], "hype club").id == "a"
    assert music_library.pick([a, b], "chill").id == "b"
    bed = music_library.prepare_bed(a, 5.0, tmp_path / "bed.wav")
    assert bed.stat().st_size > 5 * 48_000 * 2


def _colour_clip(path: Path, colour: str, seconds: float) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s=1080x1920:r=30000/1001:d={seconds}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        check=True,
    )  # fmt: skip
    return path


def _duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout)


def test_join_keeps_planned_length_with_transitions(tmp_path: Path) -> None:
    a = _colour_clip(tmp_path / "a.mp4", "red", 1.0)
    b = _colour_clip(tmp_path / "b.mp4", "green", 1.0 + 0.2)  # carries a 0.2 s head for the whip
    c = _colour_clip(tmp_path / "c.mp4", "blue", 1.0)
    out = join([Piece(a, 1.0), Piece(b, 1.0, "whip", 0.2), Piece(c, 1.0)], tmp_path / "o.mp4")
    assert abs(_duration(out) - 3.0) < 0.1


def test_render_shot_is_cached_and_framed(tmp_path: Path) -> None:
    src = tmp_path / "wide.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=s=1920x1080:r=30000/1001:d=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(src),
        ],
        check=True,
    )
    spec = ShotSpec("speaker", 1.0, str(src), 0.2, fx=0.5, fy=0.4, z0=1.0, z1=1.1, grade="speaker")
    first = render_shot(spec, tmp_path / "cache")
    stamp = first.stat().st_mtime_ns
    assert render_shot(spec, tmp_path / "cache") == first and first.stat().st_mtime_ns == stamp
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(first),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == (1080, 1920) and abs(_duration(first) - 1.0) < 0.1


def test_frame_rate_follows_the_recording(tmp_path: Path) -> None:
    from pyro_studio.director.pipeline import source_fps

    for rate, expected in (("25", "25"), ("30000/1001", "30000/1001"), ("24", "24")):
        clip = tmp_path / f"c{rate.replace('/', '_')}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s=64x64:r={rate}:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
        assert source_fps(clip) == expected


def test_stabilisation_is_optional_and_part_of_the_cache_key(tmp_path: Path) -> None:
    src = tmp_path / "w.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
    plain = ShotSpec("speaker", 0.6, str(src), 0.1, fps="25")
    steady = ShotSpec("speaker", 0.6, str(src), 0.1, fps="25", extra={"stabilise": "1"})
    a, b = render_shot(plain, tmp_path / "c"), render_shot(steady, tmp_path / "c")
    assert a != b and b.stat().st_size > 1000


def test_brief_constraints_remove_what_the_owner_does_not_want() -> None:
    from pyro_studio.director.edit_plan import brief_constraints
    from pyro_studio.director.repair import apply_constraints

    plan = DirectorPlan(
        duration_s=4.0,
        shots=[
            Shot(id="a", start_s=0, end_s=2, visual=Visual(kind="meme", query="x"), camera="push_in",
                 graphics=[GraphicSpec(skin="price_swing", duration_s=1, content={"price": "1 €"})]),
            Shot(id="b", start_s=2, end_s=4, visual=Visual(kind="stock_video", query="y"), transition_in="zoom", transition_s=0.2),
        ],
    )  # fmt: skip
    out = apply_constraints(plan, brief_constraints("Keine Memes, ohne Zoom, ohne Preis")["avoid"])
    assert out.shots[0].visual.kind == "fx_card" and out.shots[0].camera == "static" and not out.shots[0].graphics
    assert out.shots[1].transition_in == "cut" and "meme" in out.avoid


def test_light_accents_lift_the_visual_event_rate() -> None:
    from pyro_studio.director.repair import ensure_events

    shots = [Shot(id=f"s{i}", start_s=i * 1.5, end_s=(i + 1) * 1.5, visual=Visual(kind="stock_video", query="x")) for i in range(6)]
    plan = DirectorPlan(duration_s=9.0, shots=shots)
    out = ensure_events(plan, min_per_s=1.0)
    skins = [g.skin for s in out.shots for g in s.graphics]
    assert len(skins) >= 4 and set(skins) <= {"sc_fx_glint", "sc_fx_shockwave"}
    from pyro_studio.quality.rhythm import from_record

    record = {"duration_s": 9.0, "shots": [{"start_s": s.start_s, "end_s": s.end_s, "kind": s.visual.kind, "transition": "cut"} for s in out.shots],
              "graphics": [{"skin": g.skin, "start_s": s.start_s + g.at_s, "duration_s": g.duration_s} for s in out.shots for g in s.graphics]}  # fmt: skip
    assert from_record(record).visual_events_per_s >= 1.0


def test_director_effects_are_validated() -> None:
    answer = llm.LlmPlan.model_validate({
        "shots": [{"first": 0, "last": 5, "visual": {"kind": "stock_video", "query": "fireworks"},
                   "effects": [{"kind": "glow", "strength": 0.4}, {"kind": "blur_region", "box": [0.1, 0.1, 0.2, 0.2], "track": True}, {"kind": "explode"}]}],
    })  # fmt: skip
    tokens = _tokens("Das ist der Hammer für 16 Euro")
    plan, _ = llm.build_plan(answer, tokens, tokens[-1].end_s + 0.3, {}, "x")
    assert [e.kind for e in plan.shots[0].effects] == ["glow", "blur_region"] and plan.shots[0].effects[1].track


def test_payoff_footage_closes_the_short_when_the_speech_leads_into_it(tmp_path: Path) -> None:
    from pyro_studio.assets import stock
    from pyro_studio.director.repair import ensure_payoff

    plan = DirectorPlan(duration_s=4.0, shots=[Shot(id="s0", start_s=0, end_s=4, visual=Visual(kind="speaker"))])
    assert ensure_payoff(plan, {}, "so klingt der hammer").duration_s == 4.0  # nothing supplied
    assert ensure_payoff(plan, {"a1": "c"}, "das ist ein hammer").duration_s == 4.0  # no lead-in
    out = ensure_payoff(plan, {"a1": "c"}, "so klingt der hammer")
    assert out.shots[-1].visual.kind == "payoff" and out.shots[-1].visual.asset_id == "a1" and out.duration_s == 7.0
    DirectorPlan.model_validate(out.model_dump())  # still contiguous
    green = tmp_path / "g.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x00C800:s=160x90:d=2", "-pix_fmt", "yuv420p", str(green)], check=True)
    plain = tmp_path / "p.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=2", "-pix_fmt", "yuv420p", str(plain)], check=True)
    assert stock.green_fraction(green) > 0.9 and stock.green_fraction(plain) < 0.2


def test_a_whole_number_shown_as_a_float_counts_as_spoken() -> None:
    plan = DirectorPlan(duration_s=2.0, shots=[Shot(id="s", start_s=0, end_s=2, visual=Visual(kind="text_card"),
                                                    graphics=[GraphicSpec(skin="mesc_number", duration_s=1, content={"value": 25.0})])])  # fmt: skip
    assert fact_violations(plan, "jedes rohr hat 25 g nem") == []
    assert fact_violations(plan, "jedes rohr hat 26 g nem")


def test_null_fields_in_the_model_answer_do_not_invalidate_it() -> None:
    answer = llm.LlmPlan.model_validate({
        "concept": None, "music_mood": None, "avoid": None,
        "shots": [{"first": 0, "last": 3, "visual": {"kind": "speaker", "label": None, "query": None, "asset_id": None},
                   "camera": None, "transition": None, "graphics": [{"skin": "mesc_headline", "text": "X", "at": None, "dur": None, "highlight": None}],
                   "effects": None, "intent": None, "reason": None}],
    })  # fmt: skip
    assert answer.shots[0].graphics[0].dur == 1.2 and answer.music_mood == "driving"


def test_effects_as_bare_names_and_footage_id_in_the_query_are_understood() -> None:
    answer = llm.LlmPlan.model_validate({"shots": [
        {"first": 0, "last": 5, "visual": {"kind": "payoff", "query": "ast_1"}, "effects": ["glow"]}]})  # fmt: skip
    tokens = _tokens("Das ist der Hammer für 16 Euro")
    plan, _ = llm.build_plan(answer, tokens, tokens[-1].end_s + 0.3, {}, "x", {"ast_1"})
    assert plan.shots[0].visual.kind == "payoff" and plan.shots[0].visual.asset_id == "ast_1"
    assert [e.kind for e in plan.shots[0].effects] == ["glow"]
