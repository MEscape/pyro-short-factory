---
name: windows-quirks
description: Working around this Windows machine's limits (blocked executables, TLS proxy, heredocs, commit hooks). Use before running tools or committing.
---

# Quirks

- Application control blocks some exes and DLLs: use `python -m pytest`, `python -m yt_dlp`; mypy cannot start. Do not work around the block and do not fetch remote executables.
- TLS inspection: `truststore` inside Python, `UV_SYSTEM_CERTS=1` for uv.
- Bash heredocs mangle backslashes and can drop edits: write files with the Write tool, edit with Python scripts that `assert s.count(old) == 1`, use PowerShell for arguments with umlauts.
- Python scripts from bash need `PYTHONUTF8=1 PYTHONIOENCODING=utf-8`; paths given to Python must be Windows style (`C:/...`), not `/c/...`.
- `pkill` does not exist: stop processes with PowerShell `Stop-Process`.
- Commits go through commitlint (header and body lines at most 100 characters). Run `ruff format`, `ruff check` and `python -m pytest` first; commit only your own files (`git commit -- paths`).
- Windows fonts may be used at render time only, never copied into the repo.
