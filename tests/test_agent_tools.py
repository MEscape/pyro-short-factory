import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.agent_tools import ToolError, Workspace
from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.mcp_server import create_server
from pyro_studio.project.models import Asset
from pyro_studio.project.store import ProjectStore
from tests.test_planner import make_script_project


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    project = make_script_project(["Der Pack kostet 16 Euro.", "Aber jetzt los."])
    project.assets.append(
        Asset(
            id="ast_1",
            kind="image",
            path="x.jpg",
            sha256="0",
            origin="third_party",
            source_url="https://shop/x",
            creator="Roeder Feuerwerk",
            credit_text="Bild: Roeder Feuerwerk",
        )
    )
    ProjectStore(tmp_path / "demo").save(project)
    plan = ScenePlan(
        duration_s=5,
        background="bg",
        assets={"bg": AssetRef(path="b.png")},
        cues=(
            Cue(
                id="price",
                component="price_tag",
                start_s=1,
                end_s=3,
                params={"text": "16 €"},
                reason="spoken",
            ),
            Cue(id="cap_0", component="caption", start_s=0, end_s=1, params={"words": ["x"]}),
        ),
    )
    (tmp_path / "demo" / "short.plan.json").write_text(
        json.dumps({"plan": plan.model_dump(mode="json"), "notes": ["n"], "words": []})
    )
    return Workspace(tmp_path)


@pytest.mark.parametrize(
    "bad", ["..", "../x", "a/b", "a\b", "", "x" * 80, "demo/..", r"C:\Windows"]
)
def test_project_names_cannot_leave_the_projects_folder(workspace: Workspace, bad: str) -> None:
    with pytest.raises(ToolError):
        workspace.inspect_project(bad)


def test_unknown_project_and_unknown_plan_are_refused(workspace: Workspace) -> None:
    with pytest.raises(ToolError, match="no project"):
        workspace.inspect_project("nope")
    with pytest.raises(ToolError, match="does not exist"):
        workspace.read_plan("demo", "missing")
    with pytest.raises(ToolError, match="file name without extension"):
        workspace.read_plan("demo", "../short")


def test_inspect_plan_and_assets(workspace: Workspace) -> None:
    info = workspace.inspect_project("demo")
    assert [s["text"].split()[0] for s in info["story"]] == ["Der", "Aber"]
    assert info["assets"][0]["credit"] == "Bild: Roeder Feuerwerk"
    assert "path" not in info["assets"][0]
    plan = workspace.read_plan("demo")
    assert [c["id"] for c in plan["cues"]] == ["price"]
    assert plan["caption_count"] == 1
    assert workspace.search_assets("demo", "roeder")[0]["id"] == "ast_1"
    assert workspace.search_assets("demo", "nothing") == []
    with pytest.raises(ToolError):
        workspace.search_assets("demo", "  ")


def test_components_come_with_parameter_schemas(workspace: Workspace) -> None:
    components = {c["name"]: c for c in workspace.list_components()}
    assert "price_tag" in components
    assert "text" in components["price_tag"]["parameters"]["properties"]


def test_story_edit_is_reversible_attributed_and_limited(workspace: Workspace) -> None:
    first = workspace.inspect_project("demo")["story"][0]["id"]
    after = workspace.story_edit(
        "demo", {"type": "remove_segment", "segment_id": first}, "cut the filler"
    )
    assert len(after["story"]) == 1
    assert after["undo_available"] == 2
    restored = workspace.undo("demo")
    assert len(restored["story"]) == 2
    log = (Path(workspace.root) / "demo" / "ops.jsonl").read_text()
    assert '"actor": "agent"' in log
    assert "cut the filler" in log


def test_agents_cannot_replace_the_whole_story_or_edit_without_a_reason(
    workspace: Workspace,
) -> None:
    with pytest.raises(ToolError, match="may only use"):
        workspace.story_edit("demo", {"type": "set_story", "segments": []}, "x")
    with pytest.raises(ToolError, match="reason"):
        workspace.story_edit("demo", {"type": "remove_segment", "segment_id": "x"}, "  ")
    with pytest.raises(ToolError, match="unknown segment"):
        workspace.story_edit("demo", {"type": "remove_segment", "segment_id": "seg_nope"}, "why")


def test_snapshot_limits_and_missing_build(workspace: Workspace) -> None:
    with pytest.raises(ToolError, match="1 to 6"):
        workspace.snapshot("demo", [])
    with pytest.raises(ToolError, match="1 to 6"):
        workspace.snapshot("demo", [0.0] * 7)
    with pytest.raises(ToolError, match="no built scene"):
        workspace.snapshot("demo", [1.0])


def test_mcp_server_exposes_exactly_the_narrow_tools_and_answers(workspace: Workspace) -> None:
    server = create_server(workspace.root)

    async def run() -> tuple[set[str], Any]:
        tools = await server.list_tools()
        result = await server.call_tool("inspect_project", {"name": "demo"})
        return {t.name for t in tools}, result

    names, result = asyncio.run(run())
    assert names == {
        "list_projects",
        "inspect_project",
        "read_plan",
        "search_assets",
        "list_components",
        "snapshot",
        "run_qc",
        "story_edit",
        "undo",
        "read_director_plan",
        "plan_edit",
        "render_scene_preview",
        "graphics_catalogue",
        "list_drafts",
        "validate_draft",
        "preview_draft",
    }
    assert "Der Pack" in str(result)


def test_refusals_reach_the_agent_with_our_message(workspace: Workspace) -> None:
    server = create_server(workspace.root)

    async def run() -> str:
        try:
            await server.call_tool("inspect_project", {"name": "../x"})
        except Exception as error:  # noqa: BLE001
            return str(error)
        return ""

    assert "letters, digits" in asyncio.run(run())


def test_frames_are_returned_as_small_jpegs(tmp_path: Path) -> None:
    from PIL import Image as PilImage

    from pyro_studio.mcp_server import small_jpeg

    frame = tmp_path / "f.png"
    PilImage.new("RGB", (1080, 1920), (200, 100, 50)).save(frame)
    image = small_jpeg(frame)
    assert image._format == "jpeg"
    assert len(image.data or b"") < 50_000


GOOD_DRAFT = {
    "name": "ember_chip",
    "description": "Small orange chip with a short word, used by the tests.",
    "params": {"word": {"type": "string", "default": "Hot"}},
    "html": '<div [[attrs]] style="position:absolute;left:300px;top:800px;background:#ff5a1f;color:#fff">[[word]]</div>',
    "js": ['tl.to("#[[node]]",{opacity:1,duration:0.3},[[start]]);'],
}


@pytest.fixture
def drafts(workspace: Workspace, tmp_path: Path) -> Workspace:
    folder = tmp_path / "drafts"
    folder.mkdir()
    (folder / "ember_chip.json").write_text(json.dumps(GOOD_DRAFT))
    (folder / "bad_chip.json").write_text(
        json.dumps({**GOOD_DRAFT, "name": "bad_chip", "html": "<script>x</script>[[attrs]]"})
    )
    return Workspace(workspace.root, folder)


def test_drafts_are_listed_validated_and_bad_ones_explain_themselves(drafts: Workspace) -> None:
    assert drafts.list_drafts() == ["bad_chip.json", "ember_chip.json"]
    ok = drafts.validate_draft("ember_chip.json")
    assert ok["ok"]
    assert "word" in ok["parameters"]["properties"]
    with pytest.raises(ToolError, match="scripts"):
        drafts.validate_draft("bad_chip.json")


@pytest.mark.parametrize(
    "bad", ["../x.json", "a/b.json", "Ember.json", "ember_chip.txt", "x.json", "ember_chip.json/.."]
)
def test_draft_names_cannot_leave_the_drafts_folder(drafts: Workspace, bad: str) -> None:
    with pytest.raises(ToolError):
        drafts.validate_draft(bad)


def test_without_a_drafts_folder_nothing_is_available(workspace: Workspace) -> None:
    assert workspace.list_drafts() == []
    with pytest.raises(ToolError, match="no drafts folder"):
        workspace.validate_draft("ember_chip.json")


def test_preview_time_is_limited(drafts: Workspace) -> None:
    with pytest.raises(ToolError, match=r"between 0 and 2.6"):
        drafts.preview_draft("ember_chip.json", {}, 9.0)


@pytest.mark.slow
def test_preview_renders_a_real_frame_of_a_draft(drafts: Workspace) -> None:
    png = drafts.preview_draft("ember_chip.json", {"word": "Boom"}, 1.2)
    from PIL import Image as PilImage

    with PilImage.open(png) as image:
        assert image.size == (1080, 1920)


def test_agents_edit_the_plan_but_not_what_a_person_set(workspace: Workspace) -> None:
    from pyro_studio.director.plan import DirectorPlan, Shot, Visual
    from pyro_studio.project import operations as ops
    from pyro_studio.project import plan_ops

    store, project = workspace._load("demo")
    plan = DirectorPlan(duration_s=4.0, shots=[Shot(id=f"s{i}", start_s=i * 2.0, end_s=i * 2.0 + 2.0, visual=Visual(kind="speaker")) for i in range(2)])
    project = ops.apply(project, plan_ops.SetPlan(plan=plan), actor="system")
    project = ops.apply(project, plan_ops.AssignAsset(shot_id="s1", visual=Visual(kind="text_card")), actor="user")
    store.save(project)
    assert workspace.read_director_plan("demo")["locked_by_hand"] == ["shot:s1"]
    out = workspace.plan_edit("demo", {"type": "assign_asset", "shot_id": "s0", "visual": {"kind": "fx_card", "query": "sparks"}}, "variety")
    assert out["shots"][0]["visual"]["kind"] == "fx_card"
    with pytest.raises(ToolError, match="set by hand"):
        workspace.plan_edit("demo", {"type": "remove_shot", "shot_id": "s1"}, "tidy")
    with pytest.raises(ToolError, match="agents may only use"):
        workspace.plan_edit("demo", {"type": "set_plan", "plan": None}, "wipe")
    assert any(e["id"] == "price_tag" for e in workspace.graphics_catalogue())
