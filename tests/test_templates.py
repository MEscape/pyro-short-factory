import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.graphics.components import LIBRARY_RENDERERS, Ctx, render_cue
from pyro_studio.graphics.compose import build_project
from pyro_studio.graphics.templates import (
    TemplateComponent,
    TemplateError,
    TemplateSpec,
    load_template,
    register_library,
)

GOOD: dict[str, Any] = {
    "name": "mini_card",
    "description": "A tiny card with one value, used by the tests.",
    "params": {
        "value": {"type": "string", "default": "1"},
        "cx": {"type": "number", "default": 500, "min": 0, "max": 1080},
    },
    "html": '<div [[attrs]] style="position:absolute;left:0;top:0">[[value]]</div>',
    "js": [
        'gsap.set("#[[node]]",{x:[[=cx-100]],opacity:0});',
        'tl.to("#[[node]]",{opacity:1,duration:0.3},[[start]]);',
    ],
}


def spec(**changes: Any) -> TemplateSpec:
    return TemplateSpec.model_validate({**GOOD, **changes})


def test_shipped_library_loads_and_renders() -> None:
    names = register_library(Path("library/components"))
    assert "stat_card" in names
    cue = Cue(
        id="c1",
        component="stat_card",
        start_s=1.0,
        end_s=3.0,
        params={"value": "30 mm", "label": "Kaliber", "cx": 400},
    )
    fragment = render_cue(cue, Ctx(sizes={}))
    assert 'id="c1"' in fragment.html
    assert "30 mm" in fragment.html
    assert "x:140.000" in fragment.js  # cx 400 - width 520 / 2
    assert "tl.to" in fragment.js
    LIBRARY_RENDERERS.pop("stat_card", None)


def test_expressions_and_specials_are_evaluated() -> None:
    comp = TemplateComponent(spec())
    cue = Cue(id="x", component="mini_card", start_s=2.0, end_s=4.0, params={"cx": 300})
    out = comp.render(cue, Ctx(sizes={}))
    assert "x:200.000" in out.js
    assert "},2.000);" in out.js
    assert 'data-duration="2.000"' in out.html


def test_user_text_is_escaped() -> None:
    out = TemplateComponent(spec()).render(
        Cue(id="x", component="m", start_s=0, end_s=1, params={"value": "<b>&"}), Ctx(sizes={})
    )
    assert "&lt;b&gt;&amp;" in out.html


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"html": "<script>alert(1)</script>[[attrs]]"}, "scripts"),
        ({"html": '<div [[attrs]] onclick="x()">'}, "scripts"),
        ({"html": '<div [[attrs]] style="background:url(x.png)">'}, "scripts"),
        ({"html": '<a [[attrs]] href="https://evil.example">x</a>'}, "scripts"),
        ({"html": "<div>no attrs</div>"}, "attrs"),
        ({"js": ['fetch("x");']}, "tl. or gsap.set"),
        ({"js": ['tl.to("#[[node]]",{x:window.innerWidth},0);']}, "not allowed"),
        ({"js": ['tl.to("#[[node]]",{x:eval("1")},0);']}, "not allowed"),
        ({"js": []}, "animation line"),
        ({"js": ['tl.to("#[[node]]",{x:[[=__import__("os")]]},0);']}, "not allowed"),
        ({"js": ['tl.to("#[[node]]",{x:[[=open("f")]]},0);']}, "expression"),
        ({"js": ['tl.to("#[[node]]",{x:[[=value]]},0);']}, "expression"),
        ({"js": ['tl.to("#[[node]]",{opacity:[[missing]]},0);']}, "unknown placeholder"),
        ({"name": "price_tag"}, "built-in"),
        ({"name": "Bad Name"}, "lower case"),
        (
            {
                "params": {
                    "value": {"type": "string", "default": "1"},
                    "cx": {"type": "number", "default": 5},
                    "c": {"type": "color", "default": "red"},
                }
            },
            "colour",
        ),
    ],
)
def test_unsafe_or_invalid_templates_are_rejected_with_a_helpful_message(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(TemplateError, match=message):
        TemplateComponent(spec(**changes))


def test_bad_parameters_are_reported_not_ignored() -> None:
    comp = TemplateComponent(spec())
    with pytest.raises(TemplateError, match="bad parameters"):
        comp.render(
            Cue(id="x", component="m", start_s=0, end_s=1, params={"cx": 9999}), Ctx(sizes={})
        )
    with pytest.raises(TemplateError, match="bad parameters"):
        comp.render(
            Cue(id="x", component="m", start_s=0, end_s=1, params={"nope": 1}), Ctx(sizes={})
        )


def test_a_broken_file_names_itself_and_loads_nothing(tmp_path: Path) -> None:
    (tmp_path / "ok.json").write_text(json.dumps(GOOD))
    (tmp_path / "bad.json").write_text("{not json")
    with pytest.raises(TemplateError, match=r"bad\.json"):
        register_library(tmp_path)
    assert "mini_card" not in LIBRARY_RENDERERS
    assert load_template(tmp_path / "ok.json").spec.name == "mini_card"


def test_a_plan_can_use_a_library_component_end_to_end(tmp_path: Path) -> None:
    from pyro_studio.assets.textures import save_paper

    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "mini.json").write_text(json.dumps(GOOD))
    register_library(tmp_path / "lib")
    try:
        save_paper(tmp_path / "bg.png", 108, 192)
        gsap = tmp_path / "gsap.js"
        gsap.write_text("//")
        plan = ScenePlan(
            duration_s=3,
            background="bg",
            assets={"bg": AssetRef(path=str(tmp_path / "bg.png"))},
            cues=(
                Cue(
                    id="card", component="mini_card", start_s=0.5, end_s=2.5, params={"value": "Hi"}
                ),
            ),
        )
        index = (build_project(plan, tmp_path / "p", gsap_js=gsap) / "index.html").read_text(
            encoding="utf-8"
        )
        assert 'id="card"' in index
        assert ">Hi<" in index
    finally:
        LIBRARY_RENDERERS.pop("mini_card", None)
