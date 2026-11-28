from pyro_studio.director.edit_plan import apply_plan, brief_constraints, parse_plan
from pyro_studio.director.plan import DirectorPlan, Shot, Visual
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops
from tests.helpers import make_project


def _project():  # type: ignore[no-untyped-def]
    plan = DirectorPlan(
        duration_s=9.0,
        shots=[Shot(id=f"s{i}", start_s=i * 3.0, end_s=(i + 1) * 3.0, visual=Visual(kind="speaker")) for i in range(3)],
    )
    return ops.apply(make_project(), plan_ops.SetPlan(plan=plan), actor="system")


def test_timestamp_plan_becomes_reversible_operations() -> None:
    project = _project()
    text = """
# plan
0:04 Aldi Logo zeigen
bei 7s Preis 16
ab 1.5 Video Feuerwerk Nacht
8 Übergang whip
2 zoom
"""
    lines = parse_plan(project, text, spoken_text="der vierer pack kostet etwa 16 euro")
    assert [bool(line.op) for line in lines] == [True, True, True, True, True]
    done = apply_plan(project, lines)
    shots = done.director_plan.shots  # type: ignore[union-attr]
    assert shots[1].visual.kind == "logo_card" and "Aldi" in shots[1].visual.label
    assert (shots[0].visual.query == "Feuerwerk Nacht" and shots[0].camera == "static") or shots[0].camera == "push_in"
    assert shots[2].graphics[0].content["price"] == "16 €" and shots[2].transition_in == "whip"
    assert ops.undo(done).director_plan == project.director_plan  # the whole plan is one undo step
    assert ops.manual_overrides(done) >= {"shot:s1", "shot:s2"}


def test_unspoken_numbers_and_unknown_lines_are_refused_with_a_reason() -> None:
    project = _project()
    lines = parse_plan(project, "7s Preis 99\nirgendwas\n99 Logo Lidl", spoken_text="kostet 16 euro")
    assert [line.op for line in lines] == [None, None, None]
    assert "not spoken" in lines[0].message and "no time" in lines[1].message and "no shot" in lines[2].message


def test_brief_constraints() -> None:
    c = brief_constraints("Keine Memes. Zeige bei jedem Produkt den Preis. Ohne Zoom")
    assert c == {"avoid": ["meme", "zoom"], "require": ["preis"]}
