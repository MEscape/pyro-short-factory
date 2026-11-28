import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.agents.sandbox import Sandbox, SandboxError, promote_draft
from tests.test_agent_tools import GOOD_DRAFT


@pytest.fixture
def box(tmp_path: Path):
    library = tmp_path / "lib"
    library.mkdir()
    (library / "stat_card.json").write_text(json.dumps({**GOOD_DRAFT, "name": "stat_card"}))
    sandbox = Sandbox.create(library, tmp_path)
    yield sandbox
    sandbox.cleanup()


def test_workspace_has_drafts_examples_and_instructions(box: Sandbox) -> None:
    assert box.drafts.is_dir()
    assert (box.root / "examples" / "stat_card.json").exists()
    assert "validate_draft" in (box.root / "README.md").read_text()


@pytest.mark.parametrize(
    ("tool", "args", "allowed"),
    [
        ("mcp__pyro__inspect_project", {"name": "demo"}, True),
        ("mcp__pyro__preview_draft", {"filename": "x.json"}, True),
        ("Read", {"file_path": "examples/stat_card.json"}, True),
        ("Read", {"file_path": "README.md"}, True),
        ("Write", {"file_path": "drafts/ember_chip.json", "content": "{}"}, True),
        ("Edit", {"file_path": "drafts/ember_chip.json", "new_string": "x"}, True),
        ("Glob", {"pattern": "drafts/*.json"}, True),
        ("Bash", {"command": "dir"}, False),
        ("WebFetch", {"url": "https://example.com"}, False),
        ("WebSearch", {"query": "x"}, False),
        ("Task", {"prompt": "x"}, False),
        ("mcp__other__thing", {}, False),
        ("Read", {"file_path": "../secret.txt"}, False),
        ("Read", {"file_path": "C:/Windows/System32/drivers/etc/hosts"}, False),
        ("Read", {"file_path": "/etc/passwd"}, False),
        ("Read", {"file_path": "drafts/../../x"}, False),
        ("Read", {"file_path": "drafts/.env"}, False),
        ("Read", {"file_path": "drafts/server.key"}, False),
        ("Read", {"file_path": "ai_ledger.db"}, False),
        ("Write", {"file_path": "examples/stat_card.json", "content": "{}"}, False),
        ("Write", {"file_path": "README.md", "content": "x"}, False),
        ("Write", {"file_path": "drafts/run.py", "content": "import os"}, False),
        ("Write", {"file_path": "drafts/big.json", "content": "x" * 20_000}, False),
        ("Glob", {"pattern": "../**"}, False),
        ("Grep", {"pattern": "/etc/*", "path": "."}, False),
    ],
)
def test_tool_decisions(box: Sandbox, tool: str, args: dict[str, Any], allowed: bool) -> None:
    decision, reason = box.decide(tool, args)
    assert decision is allowed, reason


def test_callback_returns_sdk_results_and_audits_without_content(box: Sandbox) -> None:
    from claude_agent_sdk.types import PermissionResultAllow, PermissionResultDeny

    callback = box.permission_callback()

    async def run() -> tuple[Any, Any]:
        ok = await callback(
            "Write", {"file_path": "drafts/a_chip.json", "content": "SECRET-DRAFT-TEXT"}, None
        )
        no = await callback("Bash", {"command": "type .env"}, None)
        return ok, no

    ok, no = asyncio.run(run())
    assert isinstance(ok, PermissionResultAllow)
    assert isinstance(no, PermissionResultDeny)
    assert "not available" in no.message
    log = box.audit_log.read_text()
    assert '"tool": "Bash"' in log
    assert '"allowed": false' in log
    assert "SECRET-DRAFT-TEXT" not in log
    assert box.decisions == [("Write", True), ("Bash", False)]


def test_promotion_needs_an_approver_a_valid_draft_and_a_new_name(
    box: Sandbox, tmp_path: Path
) -> None:
    library = tmp_path / "approved"
    (box.drafts / "ember_chip.json").write_text(json.dumps(GOOD_DRAFT))
    (box.drafts / "bad_chip.json").write_text(
        json.dumps({**GOOD_DRAFT, "name": "bad_chip", "html": "<script>x</script>[[attrs]]"})
    )
    with pytest.raises(SandboxError, match="approves"):
        promote_draft(box, "ember_chip.json", library, approved_by=" ")
    with pytest.raises(SandboxError, match="invalid"):
        promote_draft(box, "bad_chip.json", library, approved_by="Marvin")
    with pytest.raises(SandboxError, match="not a draft"):
        promote_draft(box, "../README.md", library, approved_by="Marvin")
    target = promote_draft(box, "ember_chip.json", library, approved_by="Marvin")
    assert target == library / "ember_chip.json"
    with pytest.raises(SandboxError, match="already exists"):
        promote_draft(box, "ember_chip.json", library, approved_by="Marvin")
    assert '"approved_by": "Marvin"' in box.audit_log.read_text()


def test_cleanup_removes_the_workspace(box: Sandbox) -> None:
    root = box.root
    box.cleanup()
    assert not root.exists()
