# Environment

What an agent working in this repo needs before its first command, on Windows or on Linux (WSL). Pasted
into every brief; the lead keeps it short and is its only writer, and an agent that finds something new
reports it.

- Every command is `uv run ...`. On Windows `python` is not on PATH (a Store alias intercepts it); on Linux
  it may be, but it is not the project's environment. Run `uv sync` once in a new worktree.
- The checks are lefthook's (`lefthook.yml`): a commit runs format, lint and pyright, a push runs pytest, and
  `uv run lefthook run ci` runs all four, as CI does on every PR. Its exit code is the verdict, not a grep of
  its output; the summary marks the failed check. One test: `uv run pytest tests/<file>.py::<name>`.
- The hooks install on a clone's first `uv run lefthook ...` (or `uv run lefthook install`) and every worktree
  shares them. Never skip them (`--no-verify`, `LEFTHOOK=0`); fix what they report.
- Some tests skip by platform, and any other skip is a fault. Windows: "6 skipped" on an account without
  Developer Mode, the symlink tests (Windows refuses symlinks without it) and the three Desktop contract
  tests; "3 skipped" on the CI job, whose account may make symlinks. Linux: "7 skipped", the three junction
  tests, the case-insensitive path test and the contract tests, all Windows-only.
- The Desktop contract tests (`tests/test_desktop_windows.py`) change the real wallpaper and put it back. They
  run only on Windows with `WALLPAPI_DESKTOP_CONTRACT=1`; set it only when the brief asks.
- Write and edit files with the harness's file tools, never shell heredocs: quotes inside them break the shell
  on Windows. On Linux a throwaway script piped to `uv run python -` as a heredoc works.
- Lines stop at 110 columns. `ruff format` wraps code but not docstrings, comments or long strings, so wrap
  those by hand; `uv run ruff check <file>` after each write finds them before the hook does.
- Text files are LF in the working tree (`.gitattributes`); the vendored files in `web/static/` are left as
  fetched, byte for byte.
- The smoke test is `tests/test_web_routes.py::test_every_page_boots_on_the_shell_and_tiles_come_from_the_cache`
  and runs with the rest of pytest. A real boot (`uv run python -m wallpapi`) calls Wallhaven and downloads
  an 85 MB model, so run one only when the brief asks, with its own `WALLPAPI_HOME` and `WALLPAPI_PORT`.
- A change to the draw's cost is timed, before and after, with `scripts/bench_draw.py`: on the base commit
  `uv run python scripts/bench_draw.py --json <scratch>/before.json`, then on the branch the same with
  `--json <scratch>/after.json --baseline <scratch>/before.json`, whose table goes in the PR. Add
  `--sizes 1000 10000 50000` for 50k, which needs about 7 GB free.
- Do not upgrade a tool while other agents are running; if one changes, say so and restart the agents.
