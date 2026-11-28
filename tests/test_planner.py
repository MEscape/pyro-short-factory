import itertools

import pytest

from pyro_studio.creative.plan import AssetRef
from pyro_studio.creative.planner import Payoff, PlanInputs, drop_outro_segments, plan_short
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project, Source, Transcript, Word
from pyro_studio.speech.segmenter import plan_story

SCRIPT = [
    (
        "Das hier ist der lauteste Singleshot in Deutschland und das beste ist, "
        "du brauchst dafür nicht mal einen Schein."
    ),
    "Der Hammer ist ein F2 Feuerwerksartikel und darf an Silvester ab 18 Jahren verkauft werden.",
    "Jedes der vier 30 mm Rohre enthält satte 25 g NEM gefüllt mit Titansalut.",
    "Der vierer Pack kostet etwa 16 Euro.",
    "Aber jetzt genug der Fakten so klingt der Hammershot.",
    "Vielen Dank.",
]


def make_script_project(script: list[str] = SCRIPT) -> Project:
    words, t = [], 0.0
    for sentence in script:
        for token in sentence.split():
            words.append(
                Word(
                    id=f"w{len(words):05d}",
                    text=token,
                    start_us=round(t * 1e6),
                    end_us=round((t + 0.3) * 1e6),
                )
            )
            t += 0.35
        t += 0.9  # pause between sentences
    transcript = Transcript(
        source_id="src_1", language="de", engine="test", ran_on="local", words=tuple(words)
    )
    project = Project(
        title="t",
        sources=[
            Source(id="src_1", path="x.mp4", sha256="0" * 64, duration_us=round((t + 5) * 1e6))
        ],
        transcripts=[transcript],
    )
    return ops.apply(project, ops.SetStory(segments=plan_story(transcript)), actor="system")


def inputs(with_payoff: bool = True) -> PlanInputs:
    return PlanInputs(
        background=AssetRef(path="bg.png"),
        product=AssetRef(path="p.png", credit_text="Bild: Shop"),
        payoff=Payoff("payoff", 16.5, 8.0) if with_payoff else None,
        payoff_asset=AssetRef(path="v.mp4", credit_text="Quelle: PyroNord", kind="video")
        if with_payoff
        else None,
    )


def cue(plan, cue_id):
    return next(c for c in plan.scene.cues if c.id == cue_id)


def test_outro_is_found_from_its_own_words() -> None:
    p = make_script_project()
    gone = drop_outro_segments(p)
    assert len(gone) == 1
    last = sorted(p.story, key=lambda s: s.order)[-1]
    assert gone == [last.id]


def test_facts_become_graphics_triggered_by_the_words_that_state_them() -> None:
    p = make_script_project()
    p = ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0]))
    plan = plan_short(p, inputs())
    assert cue(plan, "kicker").params["text"] == "Lautester Singleshot"
    assert cue(plan, "no_license").params["label"] == "Kein Schein nötig"
    assert cue(plan, "badge_f2").params["text"] == "F2"
    assert cue(plan, "badge_age").params["text"] == "ab 18"
    specs = [c for c in plan.scene.cues if c.component == "spec_line"]
    assert [c.params["text"] for c in specs] == ["30 mm", "25 g NEM", "Titansalut"]
    assert [c.params["y"] for c in specs] == sorted(c.params["y"] for c in specs)
    assert cue(plan, "price").params["text"] == "~16 €"
    assert cue(plan, "price").params["sub"] == "4er Pack"
    starts = [c.start_s for c in specs]
    assert starts == sorted(starts)


def test_payoff_starts_after_the_spoken_phrase_and_defines_length() -> None:
    p = make_script_project()
    p = ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0]))
    plan = plan_short(p, inputs())
    assert plan.payoff_at_s is not None
    assert plan.scene.duration_s == pytest.approx(plan.payoff_at_s + 8.0)
    assert cue(plan, "product").end_s <= plan.payoff_at_s
    assert cue(plan, "payoff").params["media_start"] == 16.5
    names = {(s.name) for s in plan.sfx}
    assert {"riser", "impact", "whoosh", "stamp", "tick", "pop"} <= names
    riser = next(s for s in plan.sfx if s.name == "riser")
    assert riser.at_s < plan.payoff_at_s


def test_spoken_outro_would_otherwise_extend_the_short() -> None:
    p = make_script_project()
    with_outro = plan_short(p, inputs(with_payoff=False))
    without = plan_short(
        ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0])),
        inputs(with_payoff=False),
    )
    assert with_outro.scene.duration_s > without.scene.duration_s


def test_no_payoff_phrase_means_clip_is_not_placed_and_says_so() -> None:
    p = make_script_project(["Der vierer Pack kostet etwa 16 Euro."])
    plan = plan_short(p, inputs())
    assert plan.payoff_at_s is None
    assert any("not placed" in n for n in plan.notes)
    assert "payoff" not in plan.scene.assets


def test_nothing_to_show_is_an_error() -> None:
    with pytest.raises(ValueError, match="triggered"):
        plan_short(
            make_script_project(["Hallo zusammen heute geht es um nichts Besonderes."]),
            PlanInputs(background=AssetRef(path="b.png"), product=AssetRef(path="p.png")),
        )


def test_product_gets_idle_drift_moves_that_never_collide_with_planned_moves() -> None:
    p = make_script_project()
    p = ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0]))
    plan = plan_short(p, inputs())
    moves = cue(plan, "product").params["moves"]
    times = [m["t"] for m in moves]
    assert times == sorted(times)
    assert len(moves) >= 3
    assert all(b - a >= 0.85 for a, b in itertools.pairwise(times))


def test_voice_speed_scales_the_whole_timeline() -> None:
    p = make_script_project()
    p = ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0]))
    normal, fast = plan_short(p, inputs()), plan_short(p, inputs(), speed=1.25)
    # the sticker leads its word by a fixed 0.1 s that speed does not scale
    word_normal = cue(normal, "price").start_s + 0.1
    assert cue(fast, "price").start_s + 0.1 == pytest.approx(word_normal / 1.25, abs=0.01)
    assert fast.payoff_at_s is not None and normal.payoff_at_s is not None
    assert fast.payoff_at_s < normal.payoff_at_s


def _plan_with_captions(captions: bool = True):
    p = make_script_project()
    p = ops.apply(p, ops.RemoveSegment(segment_id=drop_outro_segments(p)[0]))
    return plan_short(p, inputs(), captions=captions)


def test_captions_follow_the_speech_in_short_chunks_with_one_emphasis() -> None:
    plan = _plan_with_captions()
    caps = [c for c in plan.scene.cues if c.component == "caption"]
    assert len(caps) > 10
    assert all(len(c.params["words"]) <= 3 for c in caps)
    assert all(len(c.params["emphasis"]) <= 1 for c in caps)
    starts = [c.start_s for c in caps]
    assert starts == sorted(starts)
    assert all(
        a.end_s <= b.start_s + 0.08 for a, b in itertools.pairwise(caps)
    )  # chunks do not stack up
    flat = " ".join(w for c in caps for w in c.params["words"])
    assert "Schein" in flat
    assert "30" in flat
    emphasised = {c.params["words"][c.params["emphasis"][0]] for c in caps if c.params["emphasis"]}
    assert {"30", "16", "Schein"} <= emphasised


def test_captions_stop_before_the_payoff_and_can_be_switched_off() -> None:
    plan = _plan_with_captions()
    assert plan.payoff_at_s is not None
    assert all(
        c.end_s <= plan.payoff_at_s + 0.01 for c in plan.scene.cues if c.component == "caption"
    )
    assert not [
        c for c in _plan_with_captions(captions=False).scene.cues if c.component == "caption"
    ]


def test_a_caption_never_spans_two_story_segments() -> None:
    p = make_script_project(
        ["Der Pack kostet 16 Euro", "Aber jetzt los"]
    )  # no punctuation, short pause
    caps = [
        c for c in plan_short(p, inputs(with_payoff=False)).scene.cues if c.component == "caption"
    ]
    texts = [" ".join(c.params["words"]) for c in caps]
    assert not any("Euro Aber" in t or "16 Euro Aber" in t for t in texts), texts


def test_captions_show_the_verified_brand_spelling() -> None:
    p = make_script_project(["Der GAU Hammer kostet etwa 16 Euro"])
    caps = [
        c for c in plan_short(p, inputs(with_payoff=False)).scene.cues if c.component == "caption"
    ]
    shown = " ".join(w for c in caps for w in c.params["words"])
    assert "Gaoo" in shown
    assert "GAU" not in shown


def test_decimal_prices_survive_normalisation() -> None:
    from pyro_studio.creative.planner import _norm

    assert _norm("8,99") == "8,99"
    assert _norm("Euro.") == "euro"
    assert _norm("„laut“,") == "laut"
    assert _norm("3.") == "3"
