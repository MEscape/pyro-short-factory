from pathlib import Path

import pytest

from pyro_studio.creative.learning import Profile
from pyro_studio.knowledge import Knowledge, _Extract, research, spoken_facts


def test_spoken_facts_are_extracted_with_the_sentence(tmp_path: Path) -> None:
    kb = Knowledge(tmp_path / "k.db")
    got = spoken_facts("Gaoo Hammer", "Jedes der vier 30 mm Rohre enthält 25 g NEM und kostet 16 Euro", kb)
    assert {f.field: f.value for f in got} == {"caliber_mm": "30", "nem_g": "25", "price": "16"}
    assert all(f.provenance == "spoken" and "NEM" in (f.quote or "") for f in got)


def test_conflicts_are_surfaced_and_the_owner_choice_sticks(tmp_path: Path) -> None:
    kb = Knowledge(tmp_path / "k.db")
    spoken = kb.add("X", "price", "16", "spoken", quote="kostet 16 Euro")
    web = kb.add("X", "price", "17,99", "external_source", source_url="https://shop.example/x", quote="17,99 EUR")
    assert set(kb.conflicts("X")) == {"price"}
    assert kb.best("X", "price") == spoken  # spoken outranks a web page
    kb.choose(web.id)
    assert kb.conflicts("X") == {} and kb.best("X", "price").id == web.id  # type: ignore[union-attr]
    ai = kb.add("X", "effect", "red peony", "ai_interpretation")
    assert kb.showable("X", "effect") is None  # an AI guess is never shown unapproved
    kb.choose(ai.id)
    assert kb.showable("X", "effect") is not None


def test_external_facts_need_a_source_and_unknown_fields_fail(tmp_path: Path) -> None:
    kb = Knowledge(tmp_path / "k.db")
    with pytest.raises(ValueError, match="source URL"):
        kb.add("X", "price", "1", "external_source")
    with pytest.raises(ValueError, match="unknown field"):
        kb.add("X", "colour", "red", "spoken")


class _Router:
    def complete(self, task, messages, schema):  # type: ignore[no-untyped-def]
        class A:
            value = _Extract(facts=[
                {"field": "shots", "value": "25", "quote": "25 Schuss"},
                {"field": "price", "value": "5", "quote": "kostet nur 5 Euro"},  # not on the page: dropped
            ])  # fmt: skip

        return A()


def test_research_keeps_only_quotes_that_are_on_the_page(tmp_path: Path) -> None:
    kb = Knowledge(tmp_path / "k.db")
    html = b"<html><script>x=1</script><p>Die Batterie hat 25 Schuss und Effekte.</p></html>"
    got = research(kb, "Batterie", "https://shop.example/b", _Router(), fetch=lambda url: html)
    assert [(f.field, f.value, f.source_url) for f in got] == [("shots", "25", "https://shop.example/b")]


def test_learning_needs_approval_before_it_is_used(tmp_path: Path) -> None:
    profile = Profile(tmp_path / "p.json")
    e = profile.observe("transition:whip", "prefer", context="transition", evidence="approved plan 1")
    assert profile.active() == [] and profile.brief() == ""
    profile.observe("transition:whip", "prefer", context="transition")
    assert profile.entries[0].count == 2
    profile.approve(e.id)
    assert "prefer transition:whip" in profile.brief()
    avoid = profile.observe("visual:meme", "avoid", scope="project", project="p1")
    profile.approve(avoid.id)
    assert any(x.subject == "visual:meme" for x in profile.active(project="p1"))
    assert all(x.subject != "visual:meme" for x in profile.active(project="other"))
    profile.edit(avoid.id, scope="global")
    assert any(x.subject == "visual:meme" for x in Profile(tmp_path / "p.json").active(project="other"))
    profile.delete(e.id)
    assert len(Profile(tmp_path / "p.json").entries) == 1
    shots = [{"transition_in": "zoom", "visual": {"kind": "speaker"}}, {"transition_in": "cut", "visual": {"kind": "meme"}}]
    learned = profile.learn_from_plan_decision(shots, approved=False, project="p1")
    assert {x.subject for x in learned} == {"transition:zoom", "visual:speaker", "visual:meme"}
    assert all(x.status == "pending" for x in learned)


def test_label_facts_are_stored_with_label_provenance(tmp_path: Path) -> None:
    from PIL import Image

    from pyro_studio.knowledge import _Label, read_label

    class Stub:
        def complete(self, task, messages, schema):  # type: ignore[no-untyped-def]
            class A:
                value = _Label(facts=[{"field": "shots", "value": "49", "quote": "49 SHOTS"}, {"field": "colour", "value": "x", "quote": "y"}])  # fmt: skip

            return A()

    image = tmp_path / "box.png"
    Image.new("RGB", (80, 60), "red").save(image)
    kb = Knowledge(tmp_path / "k.db")
    got = read_label(kb, "Gold Salute", image, Stub())
    assert [(f.field, f.value, f.provenance) for f in got] == [("shots", "49", "label")] and got[0].source_url == str(image)
