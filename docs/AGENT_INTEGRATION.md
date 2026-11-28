# Agent integration

How coding agents (Claude Code through the Agent SDK, Codex, others) work with Pyro Studio. None of them is required to run the application.

## Interfaces

**MCP server** (`python -m pyro_studio.mcp_server <projects> [drafts] [library]`): the controlled development and operator interface. Twelve tools:

| Tool | What it does |
|---|---|
| `list_projects`, `inspect_project`, `read_plan`, `search_assets` | read the story, plan, assets with credit and licence |
| `list_components` | built-in and library components with JSON schemas of their parameters |
| `snapshot` | rendered frames of the last built scene as small JPEGs (about 75 to 110 KB) |
| `run_qc` | quality control of a built Short |
| `story_edit`, `undo` | reversible remove or reorder of existing speech; a reason is required; no wholesale rewrite |
| `list_drafts`, `validate_draft`, `preview_draft` | create a new graphic as a JSON template and look at it |

Project names, draft names and plan names are validated; an agent cannot leave the projects or drafts folder, read other files, run commands, or see credentials. Verified over stdio with a real MCP client (`scripts_dev/mcp_smoke.py`): traversal attempts are refused with a readable message.

**Why MCP:** it is the interface both Claude Code and Codex already speak, the tools are small and validated, and a coding agent can look at pictures through it. A plain REST API would need a custom client in every agent.

## In-app Claude agent

`agents/claude_agent.py` uses the official `claude-agent-sdk` (Python, bundled Claude Code binary 2.1.332 runs on this machine).

- **Authentication:** `ANTHROPIC_API_KEY`, or OpenRouter's Anthropic-compatible endpoint with an OpenRouter key. A consumer Claude subscription login is deliberately not used for a third-party application; the SDK documents API keys and the cloud providers (Bedrock, Vertex, Foundry) as its authentication.
- **Sandbox** (`agents/sandbox.py`): a temporary workspace with `drafts/` (read and write JSON, 12 KB max) and `examples/` (read only). Allowed: `Read`, `Write`, `Edit`, `Glob`, `Grep` inside the workspace and the Pyro MCP tools. Refused: Bash, web, sub-agents, other paths, `.env`, keys, databases. Each decision goes to `audit.jsonl` without contents. `setting_sources=[]` keeps the user's own Claude Code settings, hooks and MCP servers out.
- **Safe creation:** the agent writes a declarative template (`graphics/templates.py`), not code. HTML may not contain scripts, links, event handlers or urls; JS lines must be plain `tl.` or `gsap.set(` calls without browser globals; numbers come from a small interpreter. A person promotes a draft to the approved library (`promote_draft`, named approver, audited).
- **Visual loop:** `preview_draft` renders the draft on the paper background and returns a frame the agent can look at, then edit and render again.
- **Limits:** `max_budget_usd` 0.50 and `max_turns` 25 by default.

**Verified live** (`scripts_dev/agent_live.py`, 2026-11-28, Claude Sonnet 5.5 via OpenRouter): asked for a new ribbon banner, the agent listed components, wrote `ember_ribbon.json`, validated, previewed, edited four times, validated and previewed again, then summarised. 14 turns, $0.071. All 11 audited calls were allowed and inside the workspace. I reviewed the frame: a clean orange ribbon in the house style (it floats near the corner rather than anchoring to it).

## Codex

`agents/codex_agent.py` builds `codex exec --sandbox workspace-write --skip-git-repo-check --ephemeral -C <workspace>` with the same MCP server registered through `-c` overrides. It uses the person's own Codex login. **Not verified live**: only the command and failure handling are unit tested. Treat it as untested until run once.

## Choosing an agent

`agents/port.py` declares each agent's real capabilities (inspect, edit story, create component, review, code). `choose(task, available, preference)` picks by task wording ("create", "animate" go to an agent that can create components; "review", "check" to a reviewer) and never forces an agent that is not configured. `available_agents()` lists only what is configured. Pyro AI, the built-in pipeline (`make`, `chat`, `review`), is always available and needs no agent.

## Development workflow

`CLAUDE.md` and `AGENTS.md` give both tools the same rules. Use git worktrees or branches when two agents work in parallel; do not share a worktree.

## Open

- No UI for choosing an agent yet; the selection logic and adapters exist.
- A person must run `promote_draft` (no command-line wrapper yet).
- Draft components are not yet usable from the planner automatically; they render when a cue names them.
