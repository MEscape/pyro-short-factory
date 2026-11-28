# Pyro Studio: agent instructions

The instructions for every coding agent (Claude Code, Codex) are in [CLAUDE.md](CLAUDE.md); they apply unchanged. Short version:

- Python 3.13, uv, `uv run python -m pytest` and `uv run ruff check .` must pass before a commit.
- Commit messages follow commitlint; keep body lines at most 100 characters.
- The project model is the source of truth; AI changes go through validated, reversible operations.
- Never invent speech or product facts; keep creator credit and source for third-party material.
- Look at rendered frames when you change graphics; do not trust the code alone.
- Do not run two agents in the same worktree.
