"""MCP server for coding agents. Start it with `python -m pyro_studio.mcp_server <projects folder>`.

It exposes the narrow tools of `agent_tools.Workspace` and nothing else: no shell, no file access,
no environment, no network. Rendered frames come back as small JPEGs so an agent can look at its
work without spending its context on 2 MB images.
"""

import functools
import io
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError as McpToolError
from PIL import Image as PilImage

from pyro_studio.agent_tools import ToolError, Workspace
from pyro_studio.graphics.templates import register_library

INSTRUCTIONS = (
    "Pyro Studio builds explanatory fireworks Shorts. Inspect a project, read its plan, look at "
    "frames with snapshot, run run_qc, and make reversible story edits. Judge graphics by looking "
    "at frames, not by reading parameters. Spoken text is never invented: story edits only reorder "
    "or remove existing speech."
)
FRAME_SIZE = (540, 960)


def _guard[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Show the agent our own refusal message instead of a generic server error."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except ToolError as error:
            raise McpToolError(str(error)) from error

    return wrapper


def small_jpeg(path: Path) -> Image:
    with PilImage.open(path) as frame:
        buffer = io.BytesIO()
        frame.convert("RGB").resize(FRAME_SIZE, PilImage.Resampling.LANCZOS).save(
            buffer, "JPEG", quality=82
        )
    return Image(data=buffer.getvalue(), format="jpeg")


def create_server(root: Path, drafts: Path | None = None, library: Path | None = None) -> MCPServer:
    if library is not None and library.exists():
        register_library(library)
    workspace = Workspace(root, drafts)
    server = MCPServer("pyro-studio", instructions=INSTRUCTIONS)

    @server.tool()
    @_guard
    def list_projects() -> list[str]:
        """Names of the projects in the projects folder."""
        return workspace.list_projects()

    @server.tool()
    @_guard
    def inspect_project(name: str) -> dict[str, Any]:
        """Story segments with their text and times, assets with credit and licence, undo depth."""
        return workspace.inspect_project(name)

    @server.tool()
    @_guard
    def read_plan(name: str, built: str = "short") -> dict[str, Any]:
        """The graphics cues of a built Short with times, parameters and the reason for each."""
        return workspace.read_plan(name, built)

    @server.tool()
    @_guard
    def search_assets(name: str, query: str) -> list[dict[str, Any]]:
        """Assets whose id, kind, creator, credit or source contains the query."""
        return workspace.search_assets(name, query)

    @server.tool()
    @_guard
    def list_components() -> list[dict[str, Any]]:
        """The animated graphics components with the JSON schema of their parameters."""
        return workspace.list_components()

    @server.tool()
    @_guard
    def snapshot(name: str, times_s: list[float]) -> list[Image]:
        """Rendered frames (1 to 6) of the last built scene at the given seconds, as JPEG."""
        return [small_jpeg(p) for p in workspace.snapshot(name, times_s)]

    @server.tool()
    @_guard
    def list_drafts() -> list[str]:
        """Component drafts (JSON files) the agent has written in its drafts folder."""
        return workspace.list_drafts()

    @server.tool()
    @_guard
    def validate_draft(filename: str) -> dict[str, Any]:
        """Check a draft component and return its parameter schema, or say what to fix."""
        return workspace.validate_draft(filename)

    @server.tool()
    @_guard
    def preview_draft(filename: str, params: dict[str, Any], at_s: float = 1.2) -> Image:
        """Render a draft component on the paper background and return one frame (JPEG)."""
        return small_jpeg(workspace.preview_draft(filename, params, at_s))

    @server.tool()
    @_guard
    def run_qc(name: str, built: str = "short") -> dict[str, Any]:
        """Quality control of a built Short: size, loudness, overlaps, claims, licences."""
        return workspace.run_qc(name, built)

    @server.tool()
    @_guard
    def story_edit(name: str, operation: dict[str, Any], reason: str) -> dict[str, Any]:
        """Remove or reorder an existing speech segment. Reversible with undo.

        operation is {"type": "remove_segment", "segment_id": id} or
        {"type": "reorder_segment", "segment_id": id, "new_index": n}.
        """
        return workspace.story_edit(name, operation, reason)

    @server.tool()
    @_guard
    def read_director_plan(name: str) -> dict[str, Any]:
        """The shot list of a project: pictures, cameras, transitions, graphics, what a person locked."""
        return workspace.read_director_plan(name)

    @server.tool()
    @_guard
    def plan_edit(name: str, operation: dict[str, Any], reason: str) -> dict[str, Any]:
        """A reversible scene operation: split_shot, remove_shot, reorder_shot, assign_asset, add_graphic,
        modify_graphic, remove_graphic, add_sfx, add_vfx, change_transition (see the plan_ops schema).
        Refused on anything a person set by hand. Numbers on screen must have been spoken."""
        return workspace.plan_edit(name, operation, reason)

    @server.tool()
    @_guard
    def render_scene_preview(name: str, shot_id: str, at_s: float = 0.6) -> Image:
        """Render one scene (picture and graphics, draft quality, about 20 s) and look at a frame of it."""
        return small_jpeg(workspace.render_scene_preview(name, shot_id, at_s))

    @server.tool()
    @_guard
    def graphics_catalogue() -> list[dict[str, Any]]:
        """Every graphic type with its skin and parameters; use the skin and params in add_graphic."""
        return workspace.graphics_catalogue()

    @server.tool()
    @_guard
    def undo(name: str) -> dict[str, Any]:
        """Undo the last story edit."""
        return workspace.undo(name)

    return server


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not 1 <= len(args) <= 3:
        print(
            "usage: python -m pyro_studio.mcp_server <projects> [drafts] [library]", file=sys.stderr
        )
        return 2
    drafts = Path(args[1]) if len(args) > 1 else None
    library = Path(args[2]) if len(args) > 2 else None
    create_server(Path(args[0]), drafts, library).run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
